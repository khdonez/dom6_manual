"""Parse the reference section (pp. 99-433) and the printed index (pp. 434-449).

These pages are generated tables. Every table row sits on its own coloured
strip, so the strip colour says what a line is: title, header, data, creature
stats or description.
"""
import re
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from extract import _page, clean, finish_table, read_outline, to_blocks

HEAD, UNIT, WHITE, FACT = (.13, .13, .13), (.87, .8, .8), (1.0, 1.0, 1.0), (.84, .84, .88)
DATA = {(.88, .88, .88), (.89, .89, .89), (.97, .97, .97), (.87, .87, .87)}
PURPLE = (.39, .39, .78)


def pages(pdf, a, b, img):
    jobs = [(pdf, n, min(n + 12, b + 1), img) for n in range(a, b + 1, 12)]
    with ProcessPoolExecutor(6) as ex:
        return [p for chunk in ex.map(_page, jobs) for p in chunk]


def visual_lines(lines):
    """Merge the cells that share one printed line."""
    out = []
    for l in lines:
        fill = l["box"][5] if l["box"] else None
        if out and out[-1]["page"] == l["page"] and abs(out[-1]["top"] - l["top"]) < 1 and out[-1]["boxed"] == bool(fill):
            out[-1]["cells"].append((l["x0"], l["text"].strip(), l["rgb"]))
            out[-1]["cells"].sort(key=lambda c: c[0])
        else:
            out.append(dict(page=l["page"], top=l["top"], fill=fill, boxed=bool(fill), cells=[(l["x0"], l["text"].strip(), l["rgb"])]))
    return out


def join(a, b):
    return clean(a + ("" if re.search(r"\w[-–/]$", a) else " ") + b) if a else clean(b)


def parse(lines):
    """Yield tables: title, columns and rows (with creature stats / descriptions)."""
    tables, t, row = [], None, None
    vl = visual_lines(lines)
    for i, l in enumerate(vl):
        f, cells = l["fill"], l["cells"]
        if f == FACT or (f is None and not row):
            raise SystemExit(f"p{l['page']}: unexpected plain text {cells}")
        if f == HEAD or (f == PURPLE and len(cells) > 1):
            if not t or t["cols"] or t["rows"]:
                t = dict(title=None, page=l["page"], cols=None, rows=[])
                tables.append(t)
            t["cols"], t["xs"], row = [c[1] for c in cells], [c[0] for c in cells], None
        elif f and f not in DATA and f not in (UNIT, WHITE):
            t = dict(title=clean(" ".join(c[1] for c in cells)), page=l["page"], cols=None, xs=None, rows=[], color=f)
            tables.append(t)
            row = None
        elif f == UNIT:
            if len(cells) > 2:
                raise SystemExit(f"p{l['page']}: odd stats line {cells}")
            stat = cells[-1][1]
            name = cells[0][1] if len(cells) == 2 else ""
            if stat.startswith("HP "):
                row["units"].append(dict(name=name, stats=stat, page=l["page"], x=cells[-1][0]))
            elif len(cells) == 1 and cells[0][0] < row["units"][-1]["x"] - 5:
                row["units"][-1]["name"] = join(row["units"][-1]["name"], stat)
            else:
                u = row["units"][-1]
                u["name"], u["stats"] = join(u["name"], name), join(u["stats"], stat)
        elif f is None or f == WHITE:
            for _, text, rgb in cells:
                k = "effect" if rgb == (0.0, 0.0, 1.0) else "desc"
                row[k] = join(row[k], text)
        else:
            vals = {}
            for x, text, _ in cells:
                if t["xs"]:
                    k = max(j for j, cx in enumerate(t["xs"]) if cx <= x + 2)
                else:
                    k = 0 if x == cells[0][0] and x < 60 else 1
                vals[k] = join(vals.get(k, ""), text)
            cols = t["cols"]
            if not cols:
                new = 0 in vals
            elif "Path" in cols:
                new = 0 in vals and cols.index("Path") in vals
            else:
                new = cols.index("Name") in vals and "Requires" in cols and cols.index("Requires") in vals
            if new:
                row = dict(page=l["page"], cells=[""] * (len(cols) if cols else 2), units=[], desc="", effect="")
                t["rows"].append(row)
            for k, v in vals.items():
                row["cells"][k] = join(row["cells"][k], v)
    return tables


def split_intro(lines):
    """Separate heading and running text from the tables that follow."""
    n = next(i for i, l in enumerate(lines) if l["box"])
    return lines[:n], lines[n:]


def key_tables(lines):
    """The boxed abbreviation keys printed at the top of some chapters."""
    lines = [l if not l["box"] else dict(l, box=l["box"][:4] + ({(.87, .87, .87): "rowA", (.97, .97, .97): "rowB"}.get(l["box"][5], l["box"][4]),) + l["box"][5:]) for l in lines]
    out = [x for x in to_blocks(lines, []) if x["t"] == "table"]
    for k in out:
        finish_table(k)
    return out


def read_index(pgs):
    """Printed index -> [name, is spell or item, "page, page"]."""
    out, cur = [], None
    for l in (l for p in pgs for l in p[1]):
        if l["box"] or l["kind"] == "heading":
            cur = None
            continue
        text = clean(l["text"])
        if cur and cur[2] and re.fullmatch(r"[\d, ]+", text):
            cur[2] = join(cur[2], text)
            continue
        m = re.match(r"(.*?)\s*((?:\d+, )*\d+,?)$", text)
        name, nums = (m.group(1), m.group(2)) if m else (text, "")
        if cur and not cur[2]:
            cur[0], cur[2] = join(cur[0], name), nums
        else:
            cur = [name, l["rgb"][2] > .5, nums]
            out.append(cur)
    return out


CHAPTERS = [("Magic Items", 99, 115), ("Path Boosters", 116, 117), ("Battlefield Spells", 118, 140), ("Summoning Rituals", 141, 207),
            ("Global Enchantments", 208, 216), ("Other Rituals", 217, 240)]


def read_reference(pdf, img):
    outline = read_outline(pdf)
    pgs = {p[0]: p for p in pages(pdf, 99, 449, img)}
    chapters = []
    for title, a, b in CHAPTERS:
        lines = [l for n in range(a, b + 1) for l in pgs[n][1]]
        plain, boxed = split_intro(lines)
        intro = to_blocks(plain, [(1, title, a)])[1:]
        key = key_tables(pgs[a][2])
        chapters.append(dict(title=title, page=a, intro=intro, key=key, tables=parse(boxed)))
    nations = []
    heads = [(t, p) for _, t, p in outline if 243 <= p <= 429]
    for i, (title, a) in enumerate(heads):
        b = heads[i + 1][1] - 1 if i + 1 < len(heads) else 429
        lines = [l for n in range(a, b + 1) for l in pgs[n][1]]
        plain, boxed = split_intro(lines)
        intro = to_blocks(plain, [(1, title, a)])[1:]
        facts = []
        for l in (x for x in boxed if x["box"][5] == FACT):
            m = re.match(r"([A-Z][A-Za-z &]+): (.*)", l["text"])
            if m and m.group(1) in ("Race", "Military", "Magic", "Priests", "Dominion", "Buildings", "Scales & Blesses"):
                facts.append([m.group(1), m.group(2)])
            elif facts:
                facts[-1][1] = join(facts[-1][1], l["text"])
            else:
                facts.append(["", l["text"]])
        flag = [m["src"] for m in pgs[a][3]]
        nations.append(dict(title=title, page=a, intro=intro, facts=facts, flag=flag[0], age=1 if a < 303 else 2 if a < 373 else 3,
                            tables=parse([x for x in boxed if x["box"][5] != FACT])))
    launch = [l for n in range(430, 434) for l in pgs[n][1]]
    return chapters, nations, launch, read_index([pgs[n] for n in range(434, 450)])


if __name__ == "__main__":
    pass
