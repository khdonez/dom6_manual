"""Turn the rules chapters of dom6manual.pdf into a list of structured blocks.

The PDF is very regular: text is stored in reading order, floats (wide tables,
images, lore boxes) come after the page number, each table/box line has its own
background rectangle, and headings match the PDF outline.
"""
import io
import re
from concurrent.futures import ProcessPoolExecutor

import pdfplumber
from pdfminer.pdftypes import resolve1
from PIL import Image

import config

AMBIGUOUS = []  # column breaks where the PDF doesn't show whether a paragraph ended
PITCH = 14.25
BOX = {(.9, .9): "gray", (.78, .9): "rowA", (.85, .98): "rowB", (.39, .78): "head",
       (.33, .47): "dark", (.84, .88): "formula"}


def clean(s):
    return re.sub(r"\s+", " ", s).strip()


def read_outline(pdf_path):
    out = []
    with pdfplumber.open(pdf_path) as d:
        ids = {p.page_obj.pageid: i + 1 for i, p in enumerate(d.pages)}
        for lvl, title, dest, act, _ in d.doc.get_outlines():
            x = resolve1(dest) or resolve1(resolve1(act)["D"])
            try:
                title = title.encode("latin-1").decode("utf-8")
            except UnicodeError:
                pass
            out.append((lvl, clean(title), ids[x[0].objid]))
    return out


def _page(args):
    """Return (page, body lines, float lines, images) for one page range."""
    path, a, b, img_dir = args
    res = []
    with pdfplumber.open(path) as d:
        for n in range(a, b):
            p = d.pages[n - 1]
            rects = [(r["x0"], r["top"], r["x1"], r["bottom"],
                      BOX.get((int(r["non_stroking_color"][0] * 100) / 100, int(r["non_stroking_color"][2] * 100) / 100), "?"),
                      tuple(round(v, 2) for v in r["non_stroking_color"]))
                     for r in p.rects]
            images = []
            for k, m in enumerate(p.images):
                st, name = m["stream"], f"p{n}-{k}.jpg"
                if "DCT" in str(st.attrs.get("Filter")):
                    data = st.rawdata
                    if st.decipher:
                        data = st.decipher(st.objid, st.genno, data)
                    im = Image.open(io.BytesIO(data)).convert("RGB")
                else:
                    im = Image.frombytes("RGB", m["srcsize"], st.get_data())
                if "SMask" in st.attrs and n > 98:  # nation flags have transparent backgrounds
                    mask = resolve1(st.attrs["SMask"])
                    im.putalpha(Image.frombytes("L", im.size, mask.get_data()))
                    name = name.replace(".jpg", ".png")
                    if im.width > 128 or m["x1"] - m["x0"] < 40:
                        continue  # small copies in the nation index
                    im.save(f"{img_dir}/{name}")
                else:
                    im.save(f"{img_dir}/{name}", quality=88)
                images.append(dict(x0=m["x0"], top=m["top"], x1=m["x1"], bottom=m["bottom"],
                                   src=name, w=im.width, h=im.height, caption=""))
            # contiguous characters -> runs
            runs, last = [], None
            for c in p.chars:
                style = (c["fontname"], round(c["size"], 1), c["non_stroking_color"])
                if last and abs(c["top"] - last["top"]) < .5 and abs(c["x0"] - last["x1"]) < .8:
                    seg = runs[-1]["segs"]
                    if runs[-1]["style"] == style:
                        seg[-1][0] += c["text"]
                    else:
                        seg.append([c["text"], "Bold" in c["fontname"]])
                        runs[-1]["style"] = style
                    runs[-1]["x1"] = c["x1"]
                    runs[-1]["chars"].append((c["text"], c["x0"], c["x1"]))
                else:
                    runs.append(dict(segs=[[c["text"], "Bold" in c["fontname"]]], x0=c["x0"], x1=c["x1"],
                                     top=c["top"], bottom=c["bottom"], style=style, first=style,
                                     chars=[(c["text"], c["x0"], c["x1"])]))
                last = c
            lines, floats, target = [], [], None
            target = lines
            for r in runs:
                text = "".join(s[0] for s in r["segs"])
                if not text.strip():
                    continue
                if r["top"] > 744 and text.strip() == str(n):
                    target = floats
                    continue
                cy, cx = (r["top"] + r["bottom"]) / 2, r["x0"] + 1
                box = next((q for q in reversed(rects) if q[0] <= cx <= q[2] and q[1] <= cy <= q[3]), None)
                col = r["first"][2]
                rgb = tuple(round(v, 1) for v in col) if col else (0, 0, 0)
                size = r["first"][1]
                img = next((m for m in images if m["x0"] <= cx <= m["x1"] and m["top"] <= cy <= m["bottom"]), None)
                kind = "text"
                if img and (not box or box[4] == "?"):
                    img["caption"] = clean(img["caption"] + " " + text)
                    continue
                if rgb == (0.0, 0.4, 0.7):
                    kind = "heading"
                elif rgb == (0.0, 0.2, 0.5):
                    kind = "title" if "Italic" in r["first"][0] else "caption"
                # right edge available to this line, for detecting forced breaks
                if box:
                    right = box[2] - 2
                else:
                    right = 301 if r["x0"] < 305 else 560
                    for m in images:
                        if m["top"] - 6 < cy < m["bottom"] + 6 and m["x0"] > r["x0"]:
                            right = min(right, m["x0"] - 9)
                word = 0
                for t, x0, x1 in r["chars"]:
                    if t == " ":
                        break
                    word = x1 - r["x0"]
                target.append(dict(page=n, kind=kind, x0=r["x0"], x1=r["x1"], top=r["top"], size=size,
                                   segs=r["segs"], text=text, box=box, right=right, word=word, rgb=rgb))
            res.append((n, lines, floats, images))
            p.close()
    return res


def add_segs(dst, segs, sep):
    """Append styled segments, joining wrapped lines sensibly."""
    if dst and sep == " ":
        tail = dst[-1][0]
        if re.search(r"\w[-—–/]$", tail):
            sep = ""
    if dst and sep:
        dst[-1][0] += sep
    for t, b in segs:
        if dst and dst[-1][1] == b:
            dst[-1][0] += t
        else:
            dst.append([t, b])


def fits(prev, nxt):
    return prev["x1"] + 2.5 + nxt["word"] < prev["right"] - 2


def to_blocks(lines, headings):
    """headings: list of outline entries, consumed in order (or None for floats)."""
    blocks, prev, title, partial = [], None, None, ""

    def last(kind):
        return blocks[-1] if blocks and blocks[-1]["t"] == kind else None

    i = 0
    while i < len(lines):
        ln = lines[i]
        i += 1
        k = ln["box"][4] if ln["box"] else None
        new_col = prev and (prev["page"] != ln["page"] or ln["top"] < prev["top"] - 1)
        base = dict(page=ln["page"], top=ln["top"])
        if ln["kind"] == "heading":
            partial = clean(partial + " " + ln["text"])
            want = headings[0]
            if partial == want[1]:
                headings.pop(0)
                blocks.append(dict(t="h", level=want[0], title=partial, **base))
                partial = ""
            elif not want[1].startswith(partial):
                raise SystemExit(f"heading mismatch p{ln['page']}: {partial!r} vs outline {want}")
        elif ln["kind"] == "title":
            title = clean(ln["text"])
        elif ln["kind"] == "caption":
            tgt = last("table")
            if tgt:
                tgt["caption"] = clean(tgt.get("caption", "") + " " + ln["text"])
            else:
                print("  orphan caption", ln["page"], ln["text"])
        elif k == "gray":
            b = last("list")
            if not b or title:
                b = dict(t="list", items=[], title=title, **base)
                title = None
                blocks.append(b)
            off = ln["x0"] - ln["box"][0]
            txt = ln["text"].strip()
            same_row = prev and abs(prev["top"] - ln["top"]) < 1 and prev["page"] == ln["page"]
            if txt.startswith("*") and off < 6:
                segs = [list(s) for s in ln["segs"]]
                segs[0][0] = segs[0][0].lstrip("* ")
                b["items"].append(dict(k="li", segs=[s for s in segs if s[0]], page=ln["page"]))
            elif b["items"] and same_row:
                add_segs(b["items"][-1]["segs"], ln["segs"], "" if not b["items"][-1]["segs"] else " ")
            elif off < 6 and ln["segs"][0][1]:
                b["items"].append(dict(k="dt", segs=[list(s) for s in ln["segs"]], page=ln["page"]))
            elif b["items"] and b["items"][-1]["k"] != "dt":
                add_segs(b["items"][-1]["segs"], ln["segs"], "\n" if b["items"][-1]["k"] != "li" and fits(prev, ln) else " ")
            else:
                b["items"].append(dict(k="dd" if b["items"] else "p", segs=[list(s) for s in ln["segs"]], page=ln["page"]))
        elif k == "dark":
            b = last("lore")
            if not b or (prev and ln["segs"][0][1] and not new_col):
                blocks.append(dict(t="lore", title=clean(ln["text"]), segs=[], **base))
            else:
                add_segs(b["segs"], ln["segs"], "\n" if b["segs"] and fits(prev, ln) else " " if b["segs"] else "")
        elif k == "formula":
            b = last("formula")
            if not b or title:
                blocks.append(dict(t="formula", segs=[list(s) for s in ln["segs"]], title=title, **base))
                title = None
            else:
                same_row = abs(prev["top"] - ln["top"]) < 1
                add_segs(b["segs"], ln["segs"], " " if same_row or not fits(prev, ln) else "\n")
        elif k in ("rowA", "rowB", "head"):
            b = last("table")
            touching = b and prev and prev["box"] and (new_col or abs(ln["box"][1] - prev["box"][3]) < 1 or ln["box"][1] == prev["box"][1])
            if not touching or title or (k == "head" and b["last"] != "head"):
                b = dict(t="table", rows=[], title=title, last=None, x=ln["box"][0], **base)
                title = None
                blocks.append(b)
            if b["last"] != k:
                b["rows"].append(dict(head=k == "head", cells={}))
                b["last"] = k
            cells = b["rows"][-1]["cells"]
            x = round(ln["x0"] - ln["box"][0])
            if x in cells:
                add_segs(cells[x], ln["segs"], " ")
            else:
                cells[x] = [list(s) for s in ln["segs"]]
        else:
            if k:
                print("  unknown box", ln["page"], ln["text"][:50])
            b = last("p")
            if b and prev and not prev["box"]:
                if abs(prev["top"] - ln["top"]) < 1 and prev["page"] == ln["page"]:
                    add_segs(b["segs"], ln["segs"], " ")
                    prev = ln
                    continue
                ended = re.search(r"[.!?:)\"”]\s*$", prev["text"])
                if new_col:
                    joined = not ended or ln["text"][0].islower() or not fits(prev, ln)
                    if joined and not ln["text"][0].islower():
                        AMBIGUOUS.append((ln["page"], prev["text"][-70:], ln["text"][:70]))
                        joined = not any(ln["text"].startswith(x) for x in config.NEW_PARAGRAPH)
                else:
                    joined = ln["top"] - prev["top"] < PITCH + 3
                if joined:
                    brk = not new_col and ln["text"][0].isupper() and fits(prev, ln)
                    add_segs(b["segs"], ln["segs"], "\n" if brk else " ")
                    prev = ln
                    continue
            blocks.append(dict(t="p", segs=[list(s) for s in ln["segs"]], **base))
        prev = ln
    return blocks


def finish_table(b):
    """Resolve column offsets into aligned cells; promote header/captions."""
    xs = sorted({x for r in b["rows"] for x in r["cells"]})
    cols = []
    for x in xs:
        if not cols or x - cols[-1] > 3:
            cols.append(x)
    grid = []
    for r in b["rows"]:
        row = [None] * len(cols)
        for x, segs in r["cells"].items():
            row[max(i for i, c in enumerate(cols) if c <= x + 1)] = segs
        grid.append((r["head"], row))
    n = len(cols)
    if grid and grid[0][0] and n > 1 and sum(c is not None for c in grid[0][1]) == 1:
        cap = clean("".join(s[0] for s in grid.pop(0)[1][0]))
        b["title"] = b.get("title") or cap
    if grid and not grid[0][0] and n > 1 and len(grid) > 1:
        if all(c and all(s[1] or not s[0].strip() for s in c) for c in grid[0][1]):
            grid[0] = (True, grid[0][1])
    b["grid"], b["ncols"] = grid, n
    del b["rows"], b["last"]


def extract(pdf_path, first, last_page, img_dir):
    outline = read_outline(pdf_path)
    jobs = [(pdf_path, a, min(a + 10, last_page + 1), img_dir) for a in range(first, last_page + 1, 10)]
    with ProcessPoolExecutor(4) as ex:
        pages = [p for chunk in ex.map(_page, jobs) for p in chunk]
    heads = [o for o in outline if first <= o[2] <= last_page]
    body = to_blocks([l for p in pages for l in p[1]], heads)
    if heads:
        raise SystemExit(f"unmatched headings: {heads[:5]}")
    floats = []
    for n, _, fl, images in pages:
        fb = to_blocks(fl, [])
        fb += [dict(t="img", page=n, top=m["top"], **{k: m[k] for k in ("src", "w", "h", "caption")},
                    width=m["x1"] - m["x0"]) for m in images]
        fb.sort(key=lambda b: b["top"])
        for i, b in enumerate(fb):
            b["key"] = f"{n}:{i}"
            floats.append(b)
    for b in body + floats:
        if b["t"] == "table":
            finish_table(b)
    return outline, body, floats, pages
