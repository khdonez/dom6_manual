#!/usr/bin/env python3
"""List the pretender chassis each nation can pick. Run once, or after a game update; build.py only reads pretenders.json.

Everything comes from the community Dom6 Inspector. Who can pick whom follows its MNation.js: every pretender of the
nation's home realms, plus the ones added for the nation, minus the ones taken away. The realms are
read from the unit file: the Inspector's own realms.csv stopped in January 2024 and lacks the pretenders of 6.30 and 6.34. Stats are worked out as in
independents.py. A fixed gold cost is also the cost in design points (modding manual, #gcost). Most pretenders have about
10000 instead, which means the game works it out; those get no cost here.
"""
import csv
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from PIL import Image

from independents import Calc, manual_lines, sprites_json, PATHS
from sprites import ROSTERS, SPRITES, fetch, norm, num

HERE = Path(__file__).resolve().parent
FILE = HERE / "pretenders.json"
REALM, CHEAP = "289", {"314": 20, "315": 40}  # nation attributes: home realm, pretender costs this many points less
NOT_A_GOD = {"134"}  # a Royal Guard; the Inspector skips it too
SCALES = dict(moreorder=("Order", "Turmoil"), moreprod=("Productivity", "Sloth"), moreheat=("Heat", "Cold"), moregrowth=("Growth", "Death"),
              moreluck=("Luck", "Misfortune"), moremagic=("Magic", "Drain"))
FLAGS = dict(immobile="Immobile", teleport="Teleporter", ethereal="Eth", spiritform="Spi", float="Float", immortal="Immortal", domimmortal="Immortal in own dominion",
             slashres="SlR", bluntres="BlR", pierceres="PiR", stormimmune="Storm Immunity", unteleportable="Can’t be teleported", petrify="Petrify Attackers")
VALUES = dict(fear="Fear {}", awe="Awe {:+d}", animalawe="Animal Awe {:+d}", cold="Chill {}", fireshield="Fire Shield {}", poisoncloud="Poison Cloud {}", invulnerable="Invulnerability {}",
              stormpower="Storm Power {}", supplybonus="Supply {:+d}", incunrest="Unrest {:+d} per month", popkill="Kills {} population per month",
              autohealer="Healing {}", autodishealer="Disease Healing {}")


def special(U, u):
    """What matters for a god and Calc.abilities leaves out."""
    out = [f"Size {num(u['size'])}"] + [t for k, t in FLAGS.items() if num(u.get(k))] + [t.format(num(u[k])) for k, t in VALUES.items() if num(u.get(k))]
    if num(u["magicboostALL"]):
        out.append(f"All magic paths {num(u['magicboostALL']):+d}")
    out += [f"{dict(zip(PATHS, 'Fire Air Water Earth Astral Death Nature Glamour Blood'.split()))[p]} magic {num(u['magicboost' + p]):+d}" for p in PATHS if num(u.get("magicboost" + p))]
    return out


def notes(U, u):
    out = [f"{SCALES[k][num(u[k]) < 0]} scale limit +{abs(num(u[k]))}" for k in SCALES if num(u[k])]
    if num(u["minprison"]):
        out.append({1: "can’t start awake", 2: "must start imprisoned"}[num(u["minprison"])])
    if num(u["triplegod"]):
        out.append("one god in three bodies")
    if u["shapechange"] in U.units:
        out.append("changes shape: " + U.units[u["shapechange"]]["name"])
    return out


def main(cache):
    cache.mkdir(parents=True, exist_ok=True)
    own = ("attributes_by_nation", "pretender_types_by_nation", "unpretender_types_by_nation")
    fetch([f"gamedata/{f}.csv" for f in ("BaseU", "weapons", "armors", "protections_by_armor", "nations", *ROSTERS, *own)], cache)
    rd = lambda f: list(csv.DictReader(open(cache / f"{f}.csv", encoding="utf-8", errors="replace"), delimiter="\t"))
    attrs, added, removed = map(rd, own)
    U = Calc(cache)
    U.learn(list(manual_lines(U, sprites_json())))

    members, home, plus, minus, cheap = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set), {}
    for i, u in U.units.items():
        for k in ("realm1", "realm2", "realm3"):
            if num(u[k]):
                members[u[k]].add(i)
    for r in attrs:
        if r["attribute"] == REALM:
            home[r["nation_number"]].add(r["raw_value"])
        elif r["attribute"] in CHEAP:
            cheap[r["raw_value"], r["nation_number"]] = CHEAP[r["attribute"]]
    for rows, d in ((added, plus), (removed, minus)):
        for r in rows:
            d[r["nation_number"]].add(r["monster_number"])

    nations, who = {}, defaultdict(list)
    for n in rd("nations"):
        if n["era"] not in ("1", "2", "3"):
            continue
        i = n["id"]
        gods = set().union(plus[i], *(members[r] for r in home[i])) - minus[i] - NOT_A_GOD
        if not gods:
            raise SystemExit(f"no pretenders for {n['name']}, age {n['era']}")
        nations[i] = [norm(n["name"]), int(n["era"]), n["name"]]
        for g in gods:
            who[g].append(i)

    out, parts, guess = [], [], []
    for g in sorted(who, key=lambda g: (U.units[g]["name"], int(g))):
        u = U.units[g]
        if not num(u["startdom"]):  # the second and third body of a trinity, which can't be picked
            if not num(u["triplegod"]):
                raise SystemExit(f"{u['name']} ({g}) has no dominion strength")
            parts.append(g)
            continue
        guess += [u["name"]] * any(a["id"] not in U.slow for a in U.armor(u))
        out.append(dict(id=int(g), name=u["name"], cost=num(u["basecost"]) if num(u["basecost"]) < 5000 else None, dom=num(u["startdom"]), path=num(u["pathcost"]) or 10, magic=U.magic(u), stats=U.stats(u),
                        abilities=special(U, u) + U.abilities(u, True) + U.extra(u), weapons=", ".join(w["name"] for w in U.weapons(u)), notes=notes(U, u),
                        nations=who[g], cheap={n: cheap[g, n] for n in who[g] if (g, n) in cheap}))
    file = lambda i: f"{i:04d}_1.png"
    fetch([f"images/sprites/{file(r['id'])}" for r in out], cache)
    for r in out:
        im = Image.open(cache / file(r["id"])).convert("RGBA")
        im = im.crop(im.getbbox()) if im.getbbox() else im
        if not (SPRITES / f"{r['id']}.png").exists():
            im.save(SPRITES / f"{r['id']}.png", optimize=True)
        r["sprite"] = [r["id"], *im.size]
    FILE.write_text(json.dumps(dict(nations=nations, pretenders=out), ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(out), "pretenders for", len(nations), "nations; left out as parts of a trinity:", ", ".join(parts))
    print(sum(r["cost"] is not None for r in out), "with a fixed cost")
    print("armor of unknown weight, map move may be too high:", ", ".join(guess) or "none")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "dom6inspector")
