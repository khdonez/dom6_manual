#!/usr/bin/env python3
"""Fetch unit sprites and cut icons. Run once, or after a manual or game update; build.py only reads the results.

Icons come from the installed game. Sprites, and which sprite belongs to which unit, come from the community
Dom6 Inspector (github.com/larzm42/dom6inspector). Writes assets/icons, assets/sprites and sprites.json.
"""
import csv
import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ICONS, SPRITES = HERE.parent / "assets/icons", HERE.parent / "assets/sprites"
GAME = Path.home() / "Library/Application Support/Steam/steamapps/common/Dominions6/data"
REPO = "https://raw.githubusercontent.com/larzm42/dom6inspector/HEAD/"
RES = dict(HP=0, Prot=383, MR=384, Mor=385, Str=386, Att=387, Def=388, Prec=389, CS=390, MM=391, Enc=392,
           F=401, A=402, W=403, E=404, S=405, D=406, N=407, G=408, B=409, H=410,
           gF=414, gA=415, gW=416, gE=417, gS=418, gD=419, gN=420, gG=421, gB=422, Rec=152)
MISC = dict(Gold=160, Res=161)
STATS = {"MR": "mr", "Mor": "mor", "Str": "str", "Att": "att", "Prec": "prec", "HP": "hp"}
ROSTERS = [a + b for a in ("fort", "nonfort", "coast") for b in ("_leader_types_by_nation", "_troop_types_by_nation")]
PICK = {"Nazca, Kingdom of the Sun|Bearer": "3586"}  # same stats as 3585, but only 3586 has the printed MS and CR +5
num = lambda x: int(x or 0)


def image(d, i):
    """Image i of a version 4 .trs file: runs of (skip, count, 16-bit pixels); 255 means a 3-byte number follows."""
    w, h, p = d[12 + 12 * i], d[13 + 12 * i], struct.unpack(">I", d[20 + 12 * i:24 + 12 * i])[0]
    runs, p, k = struct.unpack(">I", d[p:p + 4])[0], p + 4, 0
    im = Image.new("RGBA", (w, h))
    px = im.load()

    def number():
        nonlocal p
        v, p = d[p], p + 1
        if v == 255:
            v, p = int.from_bytes(d[p:p + 3], "big"), p + 3
        return v
    for _ in range(runs):
        k += number()
        for _ in range(number()):
            v = d[p] << 8 | d[p + 1]
            px[k % w, k // w] = ((v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31, 255)
            p, k = p + 2, k + 1
    return im.crop(im.getbbox())


def icons():
    ICONS.mkdir(exist_ok=True)
    for f, names in (("res", RES), ("misc", MISC)):
        d = (GAME / f"{f}.trs").read_bytes()
        for n, i in names.items():
            image(d, i).save(ICONS / f"{n}.png")


def norm(s):
    s = re.sub(r"\s*\(?x\d+\+?\)?\S*$", "", s)
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())


class Units:
    def __init__(self, folder):
        rd = lambda f: list(csv.DictReader(open(folder / f"{f}.csv", encoding="utf-8", errors="replace"), delimiter="\t"))
        self.units, self.wpn, self.arm = ({r["id"]: r for r in rd(f)} for f in ("BaseU", "weapons", "armors"))
        self.zones, self.own, self.names, self.eff = defaultdict(dict), defaultdict(set), defaultdict(list), {}
        for r in rd("protections_by_armor"):
            self.zones[r["armor_number"]][r["zone_number"]] = int(r["protection"])
        for f in ROSTERS:
            for r in rd(f):
                self.own[r["nation_number"]].add(r["monster_number"])
        self.nations = {(norm(r["name"]), r["era"]): r["id"] for r in rd("nations")}
        for i, r in self.units.items():
            self.names[norm(r["name"])].append(i)

    def effective(self, i):
        """Stats with equipment on, as the manual prints them."""
        if i not in self.eff:
            u = self.units[i]
            a = [self.arm[u[f"armor{k}"]] for k in range(1, 5) if u.get(f"armor{k}") in self.arm]
            w = [self.wpn[u[f"wpn{k}"]] for k in range(1, 8) if u.get(f"wpn{k}") in self.wpn]
            z = Counter()
            for x in a:
                z.update({k: v for k, v in self.zones[x["id"]].items() if k != "5"})
            n = num(u["prot"])
            prot = sum(n + z[k] - n * z[k] / 40 for k in "1234") / 4
            self.eff[i] = dict({k: num(u[v]) for k, v in STATS.items()}, Def=num(u["def"]) + sum(num(x["def"]) for x in a + w),
                               Enc=num(u["enc"]) + sum(num(x["enc"]) for x in a), Prot=prot,
                               Res=(num(u["rcost"]) + sum(num(x["rcost"]) for x in a + w)) * (num(u["ressize"]) or 3) // 3,
                               wpn=Counter(norm(x["name"]) for x in w))
        return self.eff[i]

    def match(self, name, stats, own=(), res=None):
        """Best unit numbers for a line of the manual (several if they can't be told apart)."""
        st = {k: int(v) for k, v in (x.rsplit(" ", 1) for x in stats.split(", ")[:11])}
        wpn = Counter(norm(x) for x in re.split(r", (?=Mount: |Corider: )", stats.partition("Wpn: ")[2])[0].split(", ") if x)

        def distance(i):
            e = self.effective(i)
            d = sum(min(4, abs(st[k] - e[k])) for k in [*STATS, "Def", "Enc"]) + min(4, abs(st["Prot"] - e["Prot"]) / 2)
            d += 3 * sum(((wpn - e["wpn"]) + (e["wpn"] - wpn)).values())
            return round(d + (min(4, abs(res - e["Res"])) if res else 0) + (4 if own and i not in own else 0), 2)
        ds = {i: distance(i) for i in self.names.get(norm(name), [])}
        return [i for i in ds if ds[i] == min(ds.values())], min(ds.values(), default=0)


def fetch(paths, folder):
    """Download files not already there."""
    todo = [p for p in paths if not (folder / Path(p).name).exists()]
    for k in range(0, len(todo), 300):
        args = [x for p in todo[k:k + 300] for x in ("-o", str(folder / Path(p).name), REPO + p)]
        subprocess.run(["curl", "-sfL", "--retry", "3", "--parallel", "--parallel-max", "20", *args], check=True)


def main(cache):
    import build
    from reference import read_reference
    cache.mkdir(parents=True, exist_ok=True)
    icons()
    fetch([f"gamedata/{f}.csv" for f in ("BaseU", "weapons", "armors", "protections_by_armor", "nations", *ROSTERS)], cache)
    U = Units(cache)
    chapters, nations, *_ = read_reference(str(build.PDF), tempfile.mkdtemp())
    found, missing, far = {}, [], []
    for n in nations:
        own = U.own[U.nations[norm(n["title"].split(", ")[0]), str(n["age"])]]
        for t in n["tables"]:
            for r in t["rows"]:
                name, cost, stats = r["cells"][0], r["cells"][1], r["units"][0]["stats"]
                m = re.search(r"Res (\d+)", cost)
                found[f"{n['title']}|{name}|{cost}|{stats}"] = U.match(name, stats, own if "mount" not in t["title"] and "only be recruited in the capital" not in cost else (), int(m[1]) if m else None)
    for c in chapters:
        for t in c["tables"]:
            for r in t["rows"]:
                for u in r["units"]:
                    found[f"{u['name']}|{u['stats']}"] = U.match(u["name"], u["stats"])
    for key in found:
        if (i := PICK.get("|".join(key.split("|")[:2]))):
            found[key] = [i], found[key][1]
    ids = sorted({i for v, _ in found.values() for i in v}, key=int)
    file = lambda i: f"{int(i):04d}_1.png"
    fetch([f"images/sprites/{file(i)}" for i in ids], cache)
    pic = {i: hashlib.md5(Image.open(cache / file(i)).convert("RGBA").tobytes()).hexdigest() for i in ids}
    SPRITES.mkdir(exist_ok=True)
    out, unsure, sure = {}, [], set(found)
    for key, (v, d) in found.items():
        if not v:
            missing.append(key)
            continue
        if len({pic[i] for i in v}) > 1:
            unsure.append((key, v))
            sure.discard(key)
        if d >= 8:
            far.append((d, key, v[0]))
        im = Image.open(cache / file(v[0])).convert("RGBA")
        im = im.crop(im.getbbox()) if im.getbbox() else im
        im.save(SPRITES / f"{v[0]}.png", optimize=True)
        out[key] = [int(v[0]), *im.size] + ([] if key in sure else [1])  # 1: another version looks different
    (HERE / "sprites.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(found), "lines,", len(out), "with a sprite,", len(set(v[0] for v in out.values())), "sprites")
    print(len(missing), "without:", missing)
    print(len(unsure), "can't be told apart and look different:", *unsure, sep="\n  ")
    print(len(far), "weak matches:", *sorted(far, reverse=True)[:40], sep="\n  ")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "dom6inspector")
