#!/usr/bin/env python3
"""Weapon lengths. Run once, or after a game update; build.py only reads weapons.json.

The manual gives lengths only for magic items. These come from the community Dom6 Inspector, by the rules its unit pages use,
except that the +1 needs a length of 1 or more, as the game's own help text says:
a weapon with a range can't be used in melee, so has no length; units of size 6+ get +1, except with intrinsic weapons; never below 0.
"""
import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = HERE / "weapons.json"
ALWAYS = {"Pike", "Halberd", "Glaive", "Trident", "Flail", "Whip", "Net"}  # in the short table however few units have them
INTRINSIC, NOREPEL = 1 << 27, 1 << 37  # bits of modifiers_mask


def main(cache):
    import csv
    from sprites import ROSTERS, Units, fetch, norm, num
    cache.mkdir(parents=True, exist_ok=True)
    fetch([f"gamedata/{f}.csv" for f in ("BaseU", "weapons", "armors", "protections_by_armor", "nations", "effects_weapons", *ROSTERS)], cache)
    U = Units(cache)
    eff = {r["record_id"]: r for r in csv.DictReader(open(cache / "effects_weapons.csv", encoding="utf-8", errors="replace"), delimiter="\t")}

    def info(w):
        """[length, intrinsic, can't repel], or None for a missile weapon."""
        e = eff[w["effect_record_id"]]
        if num(e["range_base"]) or num(e["range_strength_divisor"]):
            return None
        m = num(e["modifiers_mask"])
        return [num(w["len"]), int(bool(m & INTRINSIC)), int(bool(m & NOREPEL))]
    kinds = defaultdict(list)
    for w in U.wpn.values():
        kinds[norm(w["name"])].append(info(w))
    names = {n: [x for i, x in enumerate(v) if x not in v[:i]] for n, v in kinds.items() if n}  # several: depends on the unit
    units = {}
    for i, u in U.units.items():
        own = {norm(w["name"]): info(w) for w in (U.wpn[u[f"wpn{k}"]] for k in range(1, 8) if u.get(f"wpn{k}") in U.wpn)}
        own = {n: v for n, v in own.items() if len(names.get(n, [])) > 1}
        if own:
            units[i] = own
    giants = [int(i) for i, u in U.units.items() if num(u["size"]) >= 6]
    FILE.write_text(json.dumps(dict(names=names, units=units, giants=giants), separators=(",", ":")), "utf-8")
    print(len(names), "weapon names,", sum(len(v) > 1 for v in names.values()), "that depend on the unit,", len(giants), "giants")


class Lengths:
    def __init__(self):
        from sprites import norm
        d = json.loads(FILE.read_text("utf-8"))
        self.norm, self.names, self.units, self.giants = norm, d["names"], d["units"], set(d["giants"])
        self.used, self.unknown = defaultdict(set), set()  # (name, length, intrinsic, can't repel) -> units

    def on(self, w, unit):
        """Length of weapon w in the hands of a unit."""
        return max(w[0] + (unit in self.giants and w[0] >= 1 and not w[1]), 0)

    def html(self, weapons, unit, esc):
        """A unit's weapons, each melee weapon followed by its length."""
        out = []
        for name in weapons.split(", "):
            n, h = self.norm(name), esc(name, False)
            own = self.units.get(str(unit), {})
            kinds = [own[n]] if n in own else self.names.get(n, [])
            if name and (not kinds or len({w and (self.on(w, unit), w[2]) for w in kinds}) > 1):
                self.unknown.add(name)
            elif name and kinds[0]:
                length, intrinsic, norepel = kinds[0]
                self.used[re.sub(r"\s*\(?x\d+\+?\)?$", "", name), max(length, 0), intrinsic, norepel].add(unit)
                v = self.on(kinds[0], unit)
                h += f' <small class="xref len" title="Weapon length {v}{", can’t repel" if norepel else ""}">{v}</small>'
            out.append(h)
        return ", ".join(out)

    def table(self, esc):
        """The box in the Repel section (HTML, plain text for search). Call after every unit has been rendered."""
        def rows(least):
            got = defaultdict(lambda: ([], []))
            for (name, length, intrinsic, norepel), us in self.used.items():
                if len(us) >= least or name in ALWAYS:
                    got[length][intrinsic].append(esc(name, False) + ("*" if norepel else ""))
            return "".join(f"<tr><td>{k}</td>" + "".join(f"<td>{', '.join(sorted(set(x)))}</td>" for x in got[k]) + "</tr>" for k in sorted(got, reverse=True))
        t = lambda least: ('<div class="tw"><table><thead><tr><th>Length</th><th>Weapons</th><th>Intrinsic (bites, claws, lances and so on)</th></tr></thead><tbody>'
                           + rows(least) + "</tbody></table></div>")
        star = "<p>* can’t be used to repel.</p>" if any(k[3] for k in self.used) else ""
        return ('<aside class="wiki" id="weapon-length"><h5>Weapon length <a href="https://github.com/larzm42/dom6inspector">from the Dom6 Inspector, not the manual</a></h5>'
                "<p>The most common melee weapons. Units of size 6 or more get +1 with weapons of length 1 or more, except intrinsic ones. "
                "The small number after each weapon on the unit pages is its length, with that +1 included. "
                'Missile weapons have none, as they can’t be used in melee. Magic weapons have a Len column in <a href="magic-items.html">Magic Items</a>.</p>'
                + t(12) + star + "<details><summary>Every melee weapon used by a unit on this site</summary>" + t(1) + "</details></aside>",
                " Weapon length: " + ", ".join(f"{n} {v}" for (n, v, *_), us in sorted(self.used.items(), key=lambda x: (-x[0][1], x[0][0])) if len(us) >= 12 or n in ALWAYS))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "dom6inspector")
