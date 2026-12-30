#!/usr/bin/env python3
"""Work out the independent units. Run once, or after a game update; build.py only reads independents.json.

Which units belong to which population type is read from the installed game: a table of 42 numbers per type, units,
then -2, commanders, then -1. Names of the types are from the map making manual. Stats, weapons and sprites come from
the community Dom6 Inspector, and are worked out the way the manual prints them. The script checks its own rules
against every nation's units in the manual, and stops if they stop fitting.
"""
import json
import re
import struct
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

import sprites
from sprites import SPRITES, Units, fetch, num, ROSTERS

HERE = Path(__file__).resolve().parent
EXE = sprites.GAME.parent
WIDTH, FIRST_TYPE = 42, 25
TYPES = """Barbarians|Horse Tribe|Militia, Archers, Hvy Inf|Militia, Archers, Hvy Inf|Militia, Archers, Hvy Inf|Militia, Longbow, Knight|Tritons|Lt Inf, Hvy Inf, X-Bow
Lt Inf, Hvy Inf, X-Bow|Raptors|Slingers|Lizards|Woodsmen|Hoburg|Militia, Archers, Lt Inf|Amazon, Crystal|Amazon, Garnet|Amazon, Jade|Amazon, Onyx|Troglodytes|Tritons, Shark Knights
Amber Clan Tritons|X-Bow, Hvy Cavalry|Militia, Lt Inf, Hvy Inf|Militia, Lt Inf, Hvy Inf|Militia, Lt Inf, Hvy Inf|Militia, Lt Cav, Hvy Cav|Militia, Lt Cav, Hvy Cav|Militia, Lt Cav, Hvy Cav
Hvy Inf, Hvy Cavalry|Hvy Inf, Hvy Cavalry|Hvy Inf, Hvy Cavalry|Shamblers|Lt Inf, Hvy Inf, X-Bow|Militia, Lt Inf, Archers|Militia, Lt Inf, Archers|Vaettir, Trolls|Tribals, Deer|Tritons|Tritons
Ichtyids|Vaettir|Vaettir, Dwarven Smith|Slingers, Hvy Inf, Elephants|Asmeg|Vaettir, Svartalf|Trolls|Mermen|Tritons, Triton Knights|Lt Inf, Lt Cav, Cataphracts|Hoburg, LA|Hoburg, EA|Atavi Apes
Tribals, Wolf|Tribals, Bear|Tribals, Lion|Pale Ones|Tribals, Jaguar|Tribals, Toad|Cavemen|Kappa|Bakemono|Bakemono|Ko-Oni|Fir Bolg|Turtle Tribe Tritons|Shark Tribe Tritons|Shark Tribe, Shark Riders
Zotz|Lava-born|Ichtyids with Shaman|Bone Tribe|Merrow|Kulullu|Bronze Hoplites|Bronze Hvy Inf|Bronze Hvy Cav, Hvy Inf|Bronze Hvy Spear|Cynocephalians|Bekrydes|Wet Ones|Nexus""".replace("\n", "|").split("|")
STATS = ["HP", "Prot", "MR", "Mor", "Str", "Att", "Def", "Prec", "Enc", "CS", "MM"]
PATHS = "FAWESDNGBH"
trunc = lambda a, b: int(a / b)


def read_types():
    """The game's own table, found by the Woodsmen: units 125 and 126, commander 105."""
    d = (EXE / "dom6_amd64").read_bytes()
    key = struct.pack("<5i", 125, 126, -2, 105, -1)
    at = d.find(key)
    if at < 0 or d.find(key, at + 1) >= 0:
        raise SystemExit("population types not found in the game")
    start, out = at - 4 * WIDTH * (37 - FIRST_TYPE), []
    for k, name in enumerate(TYPES):
        row = struct.unpack_from(f"<{WIDTH}i", d, start + 4 * WIDTH * k)
        row = row[:row.index(-1)]
        cut = row.index(-2)
        out.append(dict(nr=FIRST_TYPE + k, name=name, units=list(row[:cut]), commanders=list(row[cut + 1:])))
    return out


class Calc(Units):
    def __init__(self, folder):
        super().__init__(folder)
        self.slow = {}  # armor -> map move it costs, see learn()

    def armor(self, u):
        return [self.arm[u[f"armor{k}"]] for k in range(1, 5) if u.get(f"armor{k}") in self.arm]

    def weapons(self, u):
        return [self.wpn[u[f"wpn{k}"]] for k in range(1, 8) if u.get(f"wpn{k}") in self.wpn]

    def randoms(self, u):
        out = []
        for k in range(1, 5):
            if num(u.get(f"rand{k}")):
                m = num(u[f"mask{k}"])
                out.append((num(u[f"rand{k}"]), num(u[f"nbr{k}"]) or 1, num(u[f"link{k}"]) or 1, "".join(p for b, p in enumerate(PATHS) if m >> (7 + b) & 1)))
        return out

    def base_move(self, u):
        mm = num(u["mapmove"])
        return {1: 8, 2: 14, 3: 26 if num(u["flying"]) else 20, 4: 32}.get(mm, mm)

    def learn(self, lines):
        """Map move lost to each armor. The data doesn't give it, so find the numbers that fit the most lines of the manual."""
        rows = [(self.base_move(u) + 2 - want["MM"], [a["id"] for a in self.armor(u)]) for u, want, _ in lines if num(u["mapmove"])]
        by = defaultdict(list)
        for row in rows:
            for a in row[1]:
                by[a].append(row)
        self.slow = dict.fromkeys(by, 0)
        for _ in range(6):
            for a in by:
                self.slow[a] = max((0, 2, 4, 6), key=lambda q: (sum(x == sum(q if b == a else self.slow[b] for b in ids) for x, ids in by[a]), -q))

    def prot(self, u):
        """Head, arms and legs count once and the body twice; each is rounded first."""
        n, z = num(u["prot"]), Counter()
        for a in self.armor(u):
            z.update({k: v for k, v in self.zones[a["id"]].items() if k != "5"})
        part = {k: int(n + z[k] - n * z[k] / 40 + .5) for k in "1234"}
        return (part["1"] + 2 * part["2"] + part["3"] + part["4"]) // 5

    # gold: the Inspector's MUnit.goldCost
    def half_levels(self, u, best):
        lv = [2 * num(u[p]) for p in PATHS]
        for chance, count, link, paths in self.randoms(u):
            for _ in range(count):
                c = 100 * link if chance == 100 else chance
                if c <= 24 or paths == "FAWESDNG" or not paths:
                    continue
                i = (max if best else min)((PATHS.index(p) for p in paths), key=lambda i: (lv[i], -i if best else i))
                lv[i] += (c + 25) // 50
        return lv

    def one_cost(self, u, cmd, best=False):
        while 0 < num(u.get("shapechange")) < int(u["id"]):
            u = self.units[u["shapechange"]]
        if num(u["basecost"]) < 5000:
            return num(u["basecost"])
        cost, holy = num(u["basecost"]) - 10000, 0
        if cmd:
            ldr = 10
            if num(u["leader"]):
                ldr = {10: 15, 50: 30, 100: 60, 150: 100, 200: 150}.get(num(u["leader"]), 30) + max(num(u["inspirational"]), -2) * 10
            if num(u.get("sailingshipsize")):
                ldr += ldr // 2
            lv = self.half_levels(u, best)
            magic, top = 0, max(range(9), key=lambda i: (lv[i], -i))
            if lv[top]:
                p1, p2 = [0, 15] + [30 * k for k in range(1, 11)], [0, 10] + [20 * k for k in range(1, 11)]
                magic = sum((p1 if i == top else p2)[min(lv[i], 11)] for i in range(9))
                magic += magic * num(u.get("forgebonus")) // 100 + max(num(u["researchbonus"]), -1) * 5
            holy = [0, 10, 20, 30, 40, 60, 100, 100, 140, 160][min(lv[9], 9)]
            spy = 40 * (num(u["assassin"]) > 0) + 40 * (num(u["spy"]) > 0) + 60 * (num(u["seduce"]) > 0)
            a = sorted([ldr, magic, holy, spy], reverse=True)
            cost += a[0] + sum(trunc(x, 2) for x in a[1:])
            if num(u["autohealer"]):
                cost += min((num(u["autohealer"]) + 2) * 10, 60)
            if num(u["autodishealer"]):
                cost += min((num(u["autodishealer"]) + 3) * 5, 30)
            if num(u["stealthy"]) >= 40:
                cost += 5
        if num(u["mounted"]):
            cost += 10
        if num(u["holy"]) or holy:
            cost = trunc(cost * 130, 100)
        if num(u["rt"]) == 2 or 4 <= num(u["rpcost"]) <= 6:
            cost = trunc(cost * 90, 100)
        return max(trunc(cost * 140, 100) if cmd else cost, 0)

    def gold(self, u, cmd):
        g = self.one_cost(u, cmd)
        if cmd:
            g = (g + 3 * self.one_cost(u, cmd, True)) // 4
        if num(u["nofriders"]) > 1:
            g += self.one_cost(self.units.get(u["coridermnr"], u), False) * (num(u["nofriders"]) - 1)
        if num(u["mountmnr"]) > 0:
            g += self.one_cost(self.units[u["mountmnr"]], False) + num(u.get("mountgoldcost"))
        return g // 5 * 5 if cmd or g > 30 else g

    def resources(self, u):
        """Without the mount's armor, as in the manual."""
        return int((num(u["rcost"]) or 1) + sum(num(x["rcost"]) for x in self.armor(u) + self.weapons(u)) * (num(u["ressize"]) or 3) / 3)

    def stats(self, u):
        a, e = self.armor(u), self.effective(u["id"])
        mounted = num(u["mountmnr"]) > 0
        enc = sum(num(x["enc"]) for x in a)
        mm = self.base_move(u)
        return dict(HP=num(u["hp"]), Prot=self.prot(u), MR=e["MR"], Mor=e["Mor"], Str=e["Str"], Att=e["Att"], Def=e["Def"] + 3 * mounted, Prec=e["Prec"],
                    Enc=num(u["enc"]) + ((enc + 1) // 2 if mounted else enc), CS=max(num(u["ap"]) - (0 if mounted else enc), 2),
                    MM=mm and mm + 2 - sum(self.slow.get(x["id"], 0) for x in a))

    def abilities(self, u, cmd):
        """In the manual's words where it has them."""
        g, out = lambda k: num(u.get(k)), []
        flag = lambda k, t: g(k) and out.append(t)
        for k, t in (("forestsurvival", "FS"), ("mountainsurvival", "MS"), ("swampsurvival", "SS"), ("wastesurvival", "WS"), ("holy", "Sacr"), ("demon", "Demon"), ("undead", "Und"),
                     ("magicbeing", "Magic"), ("inanimate", "Inanim"), ("mind", "Mind"), ("flying", "Fly"), ("aquatic", "Aqua"), ("amphibian", "Amph"), ("pooramphibian", "PAmph"),
                     ("glamour", "Glamour"), ("neednoteat", "NNEat"), ("heal", "Recup"), ("spiritsight", "SpSi"), ("trample", "Trample")):
            flag(k, t)
        for k, t in (("coldres", "CR"), ("fireres", "FR"), ("shockres", "SR"), ("poisonres", "PR"), ("acidres", "Acid Res"), ("berserk", "Berserker"),
                     ("inspirational", "Inspirational"), ("pillagebonus", "Pillage"), ("siegebonus", "Siege Strength"), ("researchbonus", "Research")):
            flag(k, f"{t} {g(k):+d}")
        for k, t in (("stealthy", "Stealth"), ("darkvision", "DV"), ("ambidextrous", "Ambidex"), ("skilledrider", "Rider"), ("heat", "Heat"), ("patrolbonus", "Patrol"), ("douse", "Blood Searcher"),
                     ("mastersmith", "Master Smith"), ("nobadevents", "Fortune Teller"), ("chaospower", "Chaos Power")):
            flag(k, f"{t} {g(k)}")
        flag("regeneration", f"Regen {g('regeneration')}%")
        if cmd:
            lv = {p: g(p) for p in PATHS}
            for t, v in (("Ldr", g("leader") + 10 * lv["F"]), ("UndLdr", g("undeadleader") + 50 * lv["D"] + 10 * lv["B"]),
                         ("MagLdr", g("magicleader") + 20 * lv["S"] + 10 * sum(lv[p] for p in "FAWENGB"))):
                if v:
                    out.append(f"{t} {v}")
        return out

    def extra(self, u):
        """Useful, but not something the manual's tables list."""
        return [t for k, t in (("undisciplined", "Undisciplined"), ("coldblood", "Cold-blooded"), ("swimming", "Can swim"), ("snowmove", "Snow move"), ("bodyguard", "Bodyguard")) if num(u.get(k))]

    def magic(self, u):
        return "".join(f"{p}{num(u[p])}" for p in PATHS if num(u[p]))


def manual_lines(U, found):
    """Units of the manual whose number is certain: (Inspector's unit, printed values, is a commander)."""
    for key, v in found.items():
        p = key.split("|")
        if len(p) != 4 or len(v) > 3:
            continue
        head = p[3].partition("Wpn: ")[0]
        parts = [x for x in head.split(", ") if x]
        want = {k: int(x) for k, x in (y.rsplit(" ", 1) for y in parts[:11])}
        m = re.match(r"Gold (\d+), Res (\d+), Rec (\d+)", p[2])
        if m:
            want.update(Gold=int(m[1]), Res=int(m[2]), Rec=int(m[3]))
        want["abilities"] = [x for x in parts[11:] if not x.startswith("Mag:")]
        want["magic"] = next((x[5:] for x in parts if x.startswith("Mag: ")), "")
        yield U.units[str(v[0])], want, any(x.startswith("Ldr ") for x in parts) or want.get("Rec") == 1


def verify(U, lines):
    """Compare each rule with what the manual prints."""
    good, total, bad = Counter(), Counter(), defaultdict(list)
    word = lambda x: re.sub(r"[ +-]*\d+%?$", "", x)
    ours = {word(x) for u, _, _ in lines for x in U.abilities(u, True)}
    for u, want, cmd in lines:
        got = dict(U.stats(u), Gold=U.gold(u, cmd), Res=U.resources(u), abilities=sorted(U.abilities(u, cmd)))
        want = dict(want, abilities=sorted(x for x in want["abilities"] if word(x) in ours))
        for k in got:
            if k in want:
                total[k] += 1
                good[k] += want[k] == got[k]
                if want[k] != got[k]:
                    bad[k].append((u["name"], u["id"], want[k], got[k]) if k != "abilities" else
                                  (u["name"], u["id"], "manual", sorted(set(want[k]) - set(got[k])), "ours", sorted(set(got[k]) - set(want[k]))))
    return good, total, bad


def main(cache):
    cache.mkdir(parents=True, exist_ok=True)
    fetch([f"gamedata/{f}.csv" for f in ("BaseU", "weapons", "armors", "protections_by_armor", "nations", *ROSTERS)], cache)
    U, types = Calc(cache), read_types()
    lines = list(manual_lines(U, sprites_json()))
    U.learn(lines)
    good, total, bad = verify(U, lines)
    print("agreement with the manual's units:", ", ".join(f"{k} {good[k] / total[k]:.1%}" for k in total))
    if "-v" in sys.argv:
        for k in bad:
            print("\n" + k, len(bad[k]), *bad[k][:22], sep="\n  ")
    if min(good[k] / total[k] for k in total if k != "abilities") < .85:
        raise SystemExit("the rules no longer fit the manual; run with -v")
    write(U, types, lines, cache)


NAMES = dict(zip(PATHS, "Fire Air Water Earth Astral Death Nature Glamour Blood Holy".split()))
NO_PICTURE = {1001, 1002}  # Asmeg and Asmeg Jarl: the Inspector has none
WORDS = {"Lt": "Light", "Hvy": "Heavy", "Inf": "Infantry", "Cav": "Cavalry", "X-Bow": "Crossbow", "LA": "Late Age", "EA": "Early Age"}


def entry(U, nr, cmd, printed):
    """printed: the manual's lines for the same unit, if a nation has it too. They win where they all agree."""
    u = U.units[str(nr)]
    r = dict(id=nr, name=u["name"], stats=U.stats(u), Gold=U.gold(u, cmd), Res=U.resources(u), Rec=None, notes=[])
    same = lambda k: printed and len({w.get(k) for w in printed}) == 1 and printed[0].get(k) is not None
    for k in STATS:
        if same(k):
            r["stats"][k] = printed[0][k]
    for k in ("Gold", "Res", "Rec"):
        if same(k):
            r[k] = printed[0][k]
    rnd, sure = U.randoms(u), 0
    for chance, count, link, paths in rnd:
        names = [NAMES[p] for p in paths]
        which = ", ".join(names[:-1]) + " or " + names[-1] if len(names) > 1 else names[0]
        for _ in range(count):
            r["notes"].append(f"always +{link} in {which}" if chance == 100 else f"{chance}% chance of +{link} in {which}")
            sure += link * (chance == 100)
    r["magic"] = U.magic(u) + (f"?{sure}" if sure else "")
    r["abilities"] = U.abilities(u, cmd) + U.extra(u)
    r["weapons"] = ", ".join(w["name"] for w in U.weapons(u))
    mounted = num(u["mountmnr"]) > 0
    r["mount"] = int(u["mountmnr"]) if mounted else None
    r["corider"] = U.units[u["coridermnr"]]["name"] if num(u["coridermnr"]) > 0 else None
    return r


def write(U, types, lines, cache):
    printed = defaultdict(list)
    for u, want, cmd in lines:
        printed[int(u["id"]), cmd].append(want)
    # not in any nation, so its weight can't be learned: taken from the mail hauberks, equally encumbering
    U.slow.setdefault("196", U.slow["12"])
    estimated = {"196"}
    out = dict(types=[dict(t, name=re.sub(r"[A-Z][\w-]*", lambda m: WORDS.get(m[0], m[0]), t["name"])) for t in types])
    for kind, cmd in (("units", False), ("commanders", True)):
        ids = list(dict.fromkeys(i for t in types for i in t[kind]))
        out[kind] = [entry(U, i, cmd, printed[i, cmd]) for i in ids]
        for r in out[kind]:
            r["types"] = [t["nr"] for t in types if r["id"] in t[kind]]
            if estimated & {a["id"] for a in U.armor(U.units[str(r["id"])])}:
                r["notes"].append("map move is an estimate")
    out["mounts"] = [entry(U, i, False, printed[i, False]) for i in sorted({r["mount"] for k in ("units", "commanders") for r in out[k] if r["mount"]})]
    file = lambda i: f"{i:04d}_1.png"
    every = [r for k in ("units", "commanders", "mounts") for r in out[k]]
    fetch([f"images/sprites/{file(i)}" for i in sorted({r["id"] for r in every} - NO_PICTURE)], cache)
    for r in every:
        r["sprite"] = None
        if r["id"] in NO_PICTURE:
            continue
        im = Image.open(cache / file(r["id"])).convert("RGBA")
        im = im.crop(im.getbbox()) if im.getbbox() else im
        im.save(SPRITES / f"{r['id']}.png", optimize=True)
        r["sprite"] = [r["id"], *im.size]
    (HERE / "independents.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(types), "population types,", len(out["units"]), "units,", len(out["commanders"]), "commanders,", len(out["mounts"]), "mounts;",
          sum(r["Rec"] is not None for r in out["units"]), "units with recruitment points from the manual")


def sprites_json():
    return json.loads((HERE / "sprites.json").read_text("utf-8"))


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "-v"]
    main(Path(a[0]) if a else Path(tempfile.gettempdir()) / "dom6inspector")
