#!/usr/bin/env python3
"""Weapon stats and unit sizes. Run once, or after a game update; build.py only reads weapons.json.

The manual gives stats only for magic items, and no sizes. These come from the community Dom6 Inspector, by the rules its unit pages use
(MWpn.js) and the modding manual, in the words the manual uses for magic weapons. Lengths: a weapon with a range can't be used in melee, so has none;
units of size 6+ get +1 if the length is 1 or more (the game's own help text), except with intrinsic weapons; never below 0.
"""
import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = HERE / "weapons.json"
PAGE = "weapons.html"
SOURCE = "https://github.com/larzm42/dom6inspector"
ALWAYS = {"Pike", "Halberd", "Glaive", "Trident", "Flail", "Whip", "Net"}  # in the short table however few units have them

# bits of modifiers_mask
STR, TWO, INTRINSIC, NOREPEL, HALF, THIRD, MUNDANE = 1, 1 << 1, 1 << 27, 1 << 37, 1 << 58, 1 << 62, 1 << 21
TYPES = {1 << 40: "Slash", 1 << 38: "Pierce", 1 << 39: "Blunt", 1 << 5: "Fire", 1 << 9: "Cold", 1 << 11: "Shock", 1 << 41: "Acid", 1 << 13: "Poison"}
FLAGS = {1 << 6: "AP", 1 << 7: "AN", 1 << 12: "MR negates", 1 << 24: "MR negates easily", 1 << 44: "MR negates, hard to resist", 1 << 61: "MR halves damage",
         1 << 42: "size or strength negates", 1 << 20: "defence roll negates", 1 << 14: "ignores shields", 1 << 31: "damage bonus on first attack", 1 << 8: "soul slaying",
         1 << 34: "false damage", 1 << 55: "internal damage", 1 << 3: "only affects undead and demons", 1 << 15: "only affects sacred units", 1 << 4: "only affects magic beings",
         1 << 18: "only affects enemies", 1 << 17: "mindless are immune", 1 << 19: "undead are immune", 1 << 28: "demons are immune", 1 << 29: "inanimates are immune",
         1 << 23: "usable underwater", 1 << 33: "can also be used in melee", NOREPEL: "can’t repel", 1 << 45: "can’t be repelled"}
# effect number -> (what the Dmg column says, note)
EFFECTS = {2: ("{}", ""), 3: ("{} fatigue", ""), 4: ("", "Fear {}"), 7: ("{} poison", ""), 24: ("{}", "double damage to undead and demons"), 25: ("{}", "triple damage to undead and demons"),
           28: ("", "enslaves"), 46: ("{} fatigue", ""), 66: ("", "paralysis {}"), 67: ("", "weakness {}"), 73: ("{}", "double damage to magic beings"), 74: ("{}", "raises those it kills as undead"),
           96: ("{}", "only affects inanimates"), 97: ("", "Fear {}"), 99: ("", "petrifies"), 103: ("{}", "life drain"), 104: ("{}", "partial life drain"), 107: ("{}", "double damage to demons"),
           109: ("{}", "max 1 dmg"), 120: ("", "swallows"), 121: ("", "swallows targets up to half its size"), 122: ("{}", "swallows smaller targets"), 123: ("{}", "damages armor"),
           128: ("", "stuns"), 134: ("{}", "jumps to nearby targets"), 139: ("{} poison", "max 1 dmg"), 146: ("", "leaves a cloud")}
# attributes, some only known by comparing with what the manual prints for magic weapons
ATTRIBUTES = {"911": "On hit: Fire ({} AP)", "913": "On hit: Shock ({} AN)", "912": "On hit: Cold ({})", "933": "On hit: {} AN to undead and demons", "935": "+2 attack against shields",
              "942": "only when mounted", "943": "only when dismounted", "931": "{}% chance of being used"}
IGNORED = {"1", "163", "266", "268", "302", "482", "611", "617", "657", "900", "937", "938"}  # materials and details of how the game draws or resolves it


def main(cache):
    import csv
    from sprites import ROSTERS, Units, fetch, norm, num
    cache.mkdir(parents=True, exist_ok=True)
    fetch([f"gamedata/{f}.csv" for f in ("BaseU", "weapons", "armors", "protections_by_armor", "nations", "effects_weapons", "attributes_by_weapon", "special_damage_types", *ROSTERS)], cache)
    U = Units(cache)
    rd = lambda f: list(csv.DictReader(open(cache / f"{f}.csv", encoding="utf-8", errors="replace"), delimiter="\t"))
    eff = {r["record_id"]: r for r in rd("effects_weapons")}
    afflictions = {r["bit_value"]: r["bit_name"].split(" (")[0] for r in rd("special_damage_types") if "<" not in r["bit_name"]}
    attrs, odd = defaultdict(list), defaultdict(list)
    for r in rd("attributes_by_weapon"):
        attrs[r["weapon_number"]].append((r["attribute"], r["raw_value"]))

    def info(w, extra=False):
        """What the site shows of a weapon, or of an extra effect, which the game stores as another weapon."""
        e = eff[w["effect_record_id"]]
        m, n, arg, base, ammo = num(e["modifiers_mask"]), num(e["effect_number"]), num(e["raw_argument"]), num(e["range_base"]), num(w["ammo"])
        ranged = bool(base or num(e["range_strength_divisor"]))
        d = dict(name=w["name"], len=None if ranged else num(w["len"]), intrinsic=bool(m & INTRINSIC), norepel=bool(m & NOREPEL), att=num(w["att"]), res=num(w["rcost"]),
                 types=[t for b, t in TYPES.items() if m & b], area=num(e["area_base"]))
        d["def"] = num(w["def"])
        dmg, note = EFFECTS.get(n, ("", ""))
        if n == 11:  # an affliction; the data lacks the rarer ones, which the weapon's own name tells
            note = "" if afflictions.get(str(arg), "").lower() in ("", w["name"].lower()) else afflictions[str(arg)].lower()
        elif n not in EFFECTS:
            odd[f"effect {n}"].append(w["name"])
        d["dmg"] = dmg.format(arg)
        d["str"] = "" if not dmg else "50%" if m & HALF else "33%" if m & THIRD else "" if not m & STR else "125%" if m & TWO and not ranged else "100%"
        notes = [x for x in (note.format(arg), *(t for b, t in FLAGS.items() if m & b)) if x]
        if extra:
            d["notes"] = notes
            return d
        d["range"], d["ammo"] = "", ""
        attacks = num(w["nratt"])
        if attacks > 1:
            notes.insert(0, f"{attacks} attacks")
        elif attacks < 0:
            notes.insert(0, f"every {('2nd', '3rd')[-attacks - 2]} round")
        if ranged:
            div = num(e["range_strength_divisor"])
            d["range"] = str(base) if base else "Str" if div == 1 else f"Str/{div}"
            d["ammo"] = str(ammo or 12) if ammo < 1000 else ""
        elif 0 < ammo < 1000:
            notes.append("one use per battle" if ammo == 1 else f"{ammo} uses per battle")
        if ammo > 1000:
            notes.append(f"{ammo - 1000} fatigue per use")
        for a, v in attrs[w["id"]]:
            if a == "930":
                notes.append("can also be used in melee" if v == "100" else f"{v}% chance of being used in melee")
            elif a in ATTRIBUTES:
                notes.append(ATTRIBUTES[a].format(v))
            elif a not in IGNORED:
                odd[f"attribute {a}"].append(w["name"])
        if m & TWO:
            notes.append("two-handed")
        if m & INTRINSIC:
            notes.append("intrinsic")
        if not m & MUNDANE:
            notes.append("magic")
        seen, k, always = {w["id"]}, w, None
        while True:  # an effect can have another
            i = next((k[c] for c in ("secondaryeffectalways", "secondaryeffect") if k[c] in U.wpn and k[c] not in seen), None)
            if not i:
                break
            when = "On dmg" if k["secondaryeffectalways"] != i else "On strike" if num(eff[U.wpn[i]["effect_record_id"]]["area_base"]) else "On hit"
            k = U.wpn[i]
            seen.add(i)
            x = info(k, True)
            what = [x["dmg"] and x["dmg"] + (f" + {x['str']} of strength" if x["str"] else ""), *(t.lower() for t in x["types"] if t.lower() not in x["dmg"]), *x["notes"], x["area"] and f"area {x['area']}"]
            what = ", ".join(t for t in what if t)
            notes.append(f"{when}: {x['name']}" + (f" ({what})" if what else ""))
        d["notes"] = list(dict.fromkeys(notes))
        return d
    names = defaultdict(list)
    for i, w in U.wpn.items():
        if norm(w["name"]):
            names[norm(w["name"])].append(i)
    units = {}  # only where the name alone doesn't tell
    for i, u in U.units.items():
        own = {norm(U.wpn[w]["name"]): w for w in (u.get(f"wpn{k}") for k in range(1, 8)) if w in U.wpn}
        own = {n: w for n, w in own.items() if len(names.get(n, [])) > 1}
        if own:
            units[i] = own
    weapons = {i: info(w) for i, w in U.wpn.items()}
    sizes = {i: num(u["size"]) for i, u in U.units.items()}
    FILE.write_text(json.dumps(dict(weapons=weapons, names=names, units=units, sizes=sizes), ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(weapons), "weapons,", sum(len(v) > 1 for v in names.values()), "names that depend on the unit,", len(sizes), "unit sizes")
    print("not explained:", *(f"{k}: {', '.join(sorted(set(v)))}" for k, v in odd.items()), sep="\n  ")


class Weapons:
    def __init__(self):
        from sprites import norm
        d = json.loads(FILE.read_text("utf-8"))
        self.norm, self.names, self.units, self.sizes, self.all = norm, d["names"], d["units"], d["sizes"], d["weapons"]
        self.used, self.unknown, self.unlinked = defaultdict(set), set(), set()  # (name, length, intrinsic, can't repel) -> units
        self.rows, self.ids = {}, defaultdict(int)  # stats -> id on the weapons page

    def size(self, unit):
        return self.sizes[str(unit)]

    def anchor(self, w, slug):
        """Id of a weapon on the weapons page; versions with the same stats share one."""
        key = json.dumps(w)
        if key not in self.rows:
            s = slug(w["name"])
            self.ids[s] += 1
            self.rows[key] = s + (f"-{self.ids[s]}" if self.ids[s] > 1 else "")
        return self.rows[key]

    def html(self, weapons, unit, esc, slug):
        """A unit's weapons, linked to their stats."""
        out = []
        for name in weapons.split(", "):
            n, h = self.norm(name), esc(name, False)
            own = self.units.get(str(unit), {})
            kinds = [self.all[i] for i in ([own[n]] if n in own else self.names.get(n, []))]
            plain = re.sub(r"\s*\(?x\d+\+?\)?$", "", name)
            kinds = [w for w in kinds if w["name"] == plain] or kinds
            core = {json.dumps([w[k] for k in ("dmg", "str", "types", "att", "def", "len", "range", "area")] + [x for x in w["notes"] if x not in ("intrinsic", "magic")]) for w in kinds}
            if name and len(core) == 1:  # the unit's own version, or versions that are practically the same
                w = kinds[0]
                longer = self.size(unit) >= 6 and (w["len"] or 0) >= 1 and not w["intrinsic"]  # app.js adds it to the preview
                h = f'<a class="k" href="{PAGE}#{self.anchor(w, slug)}"' + (f' data-len="{w["len"] + 1}"' if longer else "") + f">{h}</a>"
            elif name:
                self.unlinked.add(name)
            if name and (not kinds or len({w["len"] is not None and (max(w["len"], 0), w["norepel"]) for w in kinds}) > 1):
                self.unknown.add(name)
            elif name and kinds[0]["len"] is not None:
                w = kinds[0]
                self.used[plain, max(w["len"], 0), w["intrinsic"], w["norepel"]].add(unit)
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
        return (f'<aside class="wiki" id="weapon-length"><h5>Weapon length <a href="{SOURCE}">from the Dom6 Inspector, not the manual</a></h5>'
                "<p>The most common melee weapons. Units of size 6 or more get +1 with weapons of length 1 or more, except intrinsic ones. "
                "Hover over a weapon on the unit pages to see its length, and what the +1 makes it for that unit. "
                f'Missile weapons have none, as they can’t be used in melee. <a href="{PAGE}">Weapons</a> has all other stats, and <a href="magic-items.html">Magic Items</a> the magic ones.</p>'
                + t(12) + star + "<details><summary>Every melee weapon used by a unit on this site</summary>" + t(1) + "</details></aside>",
                " Weapon length: " + ", ".join(f"{n} {v}" for (n, v, *_), us in sorted(self.used.items(), key=lambda x: (-x[0][1], x[0][0])) if len(us) >= 12 or n in ALWAYS))

    def page(self, esc):
        """The weapons page (HTML after the heading, search rows). Call after every unit and pretender has been rendered."""
        trs, index = [], []
        signed = lambda v: f"{v:+d}" if v else "0"
        for w, i in sorted(((json.loads(k), i) for k, i in self.rows.items()), key=lambda x: (x[0]["name"].lower(), len(x[1]), x[1])):
            ranged, length = w["len"] is None, "" if w["len"] is None else max(w["len"], 0)
            aim = "always hits" if w["att"] >= 100 else ""
            notes = [aim] * bool(aim) + w["notes"]
            cells = [w["dmg"], w["str"], "" if aim else signed(w["att"]), signed(w["def"]), length, w["range"], w["ammo"], w["area"] or "", w["res"]]
            x = " ".join([w["name"], *w["types"], *notes]).lower()
            trs.append(f'<tr id="{i}" data-a="{" ".join(w["types"])}" data-t="{"missile" if ranged else "melee"}" data-x="{esc(x)}"><td><b>{esc(w["name"], False)}</b></td>'
                       + "".join(f'<td class="n">{v}</td>' for v in cells[:2]) + f'<td>{", ".join(w["types"])}</td>' + "".join(f'<td class="n">{v}</td>' for v in cells[2:])
                       + f"<td>{esc(', '.join(notes), False)}</td></tr>")
            strength = {"": "", "100%": " + strength", "125%": " + 125% of strength", "50%": " + half strength", "33%": " + a third of strength"}[w["str"]]
            text = [f"Damage {w['dmg']}{strength}" + (f" ({', '.join(w['types']).lower()})" if w["types"] else "")] if w["dmg"] else []
            text += [] if aim else [f"{'precision' if ranged else 'attack'} {signed(w['att'])}"]
            text += [f"defence {signed(w['def'])}"] * bool(w["def"] or not ranged) + [f"length {length}"] * (not ranged) + [f"range {w['range']}"] * ranged + [f"ammo {w['ammo']}"] * bool(w["ammo"])
            text += [f"area {w['area']}"] * bool(w["area"]) + [f"resources {w['res']}"] * bool(w["res"])
            text = ", ".join(text) + ". " + ", ".join(notes)
            index.append([w["name"], "Weapon", f"{PAGE}#{i}", text[0].upper() + text[1:] + "." * bool(notes), 2])
        head = [("Dmg", "Damage, before strength is added"), ("Str", "How much of the wielder’s strength is added to the damage"), ("Type", ""), ("Att", "Attack, or precision for missile weapons"), ("Def", "Defence"),
                ("Len", "Length"), ("Rng", "Range; Str is the wielder’s strength"), ("Ammo", "Shots per battle"), ("Area", "Squares affected"), ("Res", "Resource cost"), ("Notes", "")]
        options = "".join(f'<option value="{t}">{t}</option>' for t in TYPES.values())
        return ('<p>Every weapon used by a unit, summoned creature or pretender on this site. Click a column to sort. '
                'Magic weapons you can forge are in <a href="magic-items.html">Magic Items</a>; the rules are under <a href="combat.html#weapon-types">Weapon types</a>.</p>'
                f'<p class="note">Not from the manual: from the community <a href="{SOURCE}">Dom6 Inspector</a>, read 2026-12-30, when its unit data was for patch 6.37. '
                "Length is before the +1 that units of size 6 or more get. A few rare effects are only named, or left out, because the data doesn’t explain them. "
                "AP halves armor and AN ignores it. “On dmg” effects need the hit to do damage, “On hit” ones only a hit, and “On strike” ones happen even on a miss.</p>"
                '<div class="filters"><input id="uf" type="search" placeholder="Weapon or effect" aria-label="Filter weapons" autocomplete="off">'
                f'<select id="ua" aria-label="Damage type"><option value="">All damage types</option>{options}</select>'
                '<select id="ut" aria-label="Kind"><option value="">Melee and missile</option><option value="melee">Melee</option><option value="missile">Missile</option></select>'
                f'<span id="uc" role="status">{len(trs)} shown</span></div>'
                '<div class="tw heat"><table class="ref units wpns" id="all"><thead><tr><th>Name</th>'
                + "".join(f'<th{"" if h in ("Type", "Notes") else " class=n"}{f""" title="{t}" """.rstrip() if t else ""}>{h}</th>' for h, t in head) + "</tr></thead><tbody>" + "".join(trs) + "</tbody></table></div>", index)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "dom6inspector")
