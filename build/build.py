#!/usr/bin/env python3
"""Build the hyperlinked Dominions 6 manual.  Usage: python3 build.py"""
import html
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import config
import notes
import refconfig
import updates
from extract import clean, extract
from refbuild import AGES, Ref
from reference import read_reference

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
PDF = SITE.parent / "docs/manuals/dom6manual.pdf"
PDF_REL = "../docs/manuals/"
FIRST, LAST = 6, 98
esc = html.escape


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s.replace("'", "")).strip("-")


def plain(segs):
    return clean("".join(s[0] for s in segs or []))


def fail(msg):
    raise SystemExit("BUILD ERROR: " + msg)


# ---------------------------------------------------------------- structure
def make_sections(body):
    """Flat list of sections, each with path, id, file and blocks."""
    secs, stack = [], []
    for b in body:
        if b["t"] == "h":
            stack = [s for s in stack if s["level"] < b["level"]]
            s = dict(title=b["title"], level=b["level"], page=b["page"], blocks=[], parents=list(stack))
            s["path"] = [p["title"] for p in stack] + [b["title"]]
            stack.append(s)
            secs.append(s)
        else:
            secs[-1]["blocks"].append(b)
    count = Counter(slug(s["title"]) for s in secs)
    used = set()
    for s in secs:
        s["file"] = slug(s["path"][0]) + ".html"
        i = slug(s["title"])
        if count[i] > 1 and len(s["path"]) > 1:
            i = slug(s["path"][-2]) + "-" + i
        while i in used:
            i += "-2"
        used.add(i)
        s["id"], s["url"] = i, f"{s['file']}#{i}"
    return secs


def place_floats(secs, floats):
    def end_of(b):
        """Default: the section the reader is in at that spot on the page."""
        best = secs[0]
        for s in secs:
            if s["page"] < b["page"] or (s["page"] == b["page"] and b["top"] > 300):
                best = s
        return best

    for f in floats:
        if f["t"] == "img":
            f["caption"] = config.CAPTIONS.get(f["key"], f["caption"])
        where = config.PLACE.get(f["key"])
        if not where:
            end_of(f)["blocks"].append(f)
        elif where[0] == "~":
            hits = [(s, i) for s in secs for i, b in enumerate(s["blocks"]) if b["t"] == "p" and where[1:] in plain(b["segs"]).replace("’", "'")]
            if len(hits) != 1:
                fail(f"PLACE {f['key']}: {len(hits)} paragraphs contain {where[1:]!r}")
            s, i = hits[0]
            while i + 1 < len(s["blocks"]) and "key" in s["blocks"][i + 1]:
                i += 1
            s["blocks"].insert(i + 1, f)
        elif where[0] == "^":
            find(secs, where[1:])["blocks"].insert(0, f)
        else:
            find(secs, where)["blocks"].append(f)


def find(items, name):
    """Resolve a target name; sections win over terms, chapters over subsections."""
    want = [name] if any(t["path"][-1] == name for t in items) else name.split("/")
    hits = [t for t in items if t["path"][-1] == want[-1] and is_subpath(want, t["path"])]
    if len(hits) > 1:
        hits = [t for t in hits if "sec" not in t] or hits
    if len(hits) > 1 and len(want) == 1:
        hits = [t for t in hits if len(t["path"]) == 1] or hits
    if len(hits) == 1:
        return hits[0]
    raise LookupError(f"target {name!r} " + ("not found" if not hits else "is ambiguous: " + "; ".join("/".join(t["path"]) for t in hits)))


def is_subpath(want, path):
    it = iter(path)
    return all(any(w == p for p in it) for w in want)


def term_name(raw):
    s = re.sub(r"^\d+\.\s*|^\([^)]*\)\s*|\*$", "", raw).strip()
    return s


def make_terms(secs):
    """Defined terms (bold entries in boxes) and bless effects become targets."""
    terms, used = [], {s["id"] for s in secs}

    def add(name, sec, page, text, prefix=""):
        i = prefix + slug(name)
        if i in used:
            i = sec["id"] + "-" + slug(name)
        k = 2
        while i in used:
            i = f"{sec['id']}-{slug(name)}-{k}"
            k += 1
        used.add(i)
        t = dict(title=name, id=i, file=sec["file"], url=f"{sec['file']}#{i}", path=sec["path"] + [name],
                 sec=sec, page=page, text=text)
        terms.append(t)
        return t

    for s in secs:
        for b in s["blocks"]:
            if b["t"] == "list":
                for n, it in enumerate(b["items"]):
                    if it["k"] == "dt" and term_name(plain(it["segs"])) != "None":
                        dd = []
                        for x in b["items"][n + 1:]:
                            if x["k"] == "dt":
                                break
                            dd.append(plain(x["segs"]))
                        it["term"] = add(term_name(plain(it["segs"])), s, it["page"], " ".join(dd))
            elif b["t"] == "table" and s["title"] == "Bless Effects":
                b["row_terms"] = {}
                for n, (_, row) in enumerate(b["grid"]):
                    name = re.sub(r"\s*\*$", "", plain(row[1]))
                    b["row_terms"][n] = add(name, s, b["page"], f"Bless effect. Requires {plain(row[0])}."
                                            + (" Incarnate only." if any(x[1] for x in row[1]) else "")
                                            + (" Passive." if plain(row[1]).endswith("*") else ""), "bless-")
    return terms


# ---------------------------------------------------------------- linking
ERA = r"(early|mid(?:dle)?|late)(?: |-)?(?:age|era)"
ERAS = {"e": 1, "m": 2, "l": 3}


class Linker:
    def __init__(self, secs, terms, ref):
        self.secs, self.targets, self.ref = secs, secs + terms, ref
        taken = {t["title"].split(" (")[0].lower() for t in self.targets}
        self.names = {n: e for n, e in ref.names.items() if n.lower() not in taken and (" " in n or n in refconfig.ONE_WORD)}
        self.names.update({n["title"]: dict(url=n["file"], title=n["title"], nation=n) for n in ref.nations})
        self.by_page = defaultdict(list)
        for s in secs:
            self.by_page[s["page"]].append(s)
        nations = {s["title"] for s in secs if s["path"][0] == "The Origins of Nations"}
        self.rules, self.sources, parts = [], [], []
        errors = []
        for name, phrases in config.LINKS.items():
            try:
                t = find(self.targets, name)
            except LookupError as e:
                errors.append(str(e))
                continue
            for ph in phrases:
                cs = ph.startswith("=")
                self.rules.append((t, t["title"] in nations and t["path"][0] == "The Origins of Nations"))
                self.sources.append(ph[1:] if cs else f"(?i:{ph})")
                parts.append((len(re.sub(r"\(.*?\)\??|\\.", "", ph)), len(self.rules) - 1, ph[1:] if cs else f"(?i:{ph})"))
        for n in ref.by_nation:  # nations no phrase covers
            if n != "Man" and not any(nat and re.fullmatch(rx, n) for (_, nat), rx in zip(self.rules, self.sources)):
                self.rules.append((None, True))
                self.sources.append(re.escape(n))
                parts.append((len(n), len(self.rules) - 1, re.escape(n)))
        # the nation each phrase means, for phrases that aren't the name itself (Ulmish, MA Man)
        self.nation_of = [next((n for n in ref.by_nation if re.fullmatch(rx, n)), "Man" if "Man" in rx else t and t["title"]) if nat else None
                          for (t, nat), rx in zip(self.rules, self.sources)]
        if errors:
            fail("in config.LINKS\n  " + "\n  ".join(errors))
        parts.sort(key=lambda p: -p[0])
        self.rx = re.compile(r"(?<![\w-])(?<!\w[’'])(?:" + "|".join(f"(?P<r{n}>{p})" for _, n, p in parts) + r")(?![\w])")
        # a phrase listed in config.LINKS beats a spell of the same name (e.g. Mirror Image)
        self.names = {n: e for n, e in self.names.items() if not any(re.fullmatch(rx, n) for rx in self.sources)}
        alt = "|".join(re.escape(n).replace("'", "['’]") for n in sorted(self.names, key=len, reverse=True))
        self.name_rx = re.compile(r"(?<![\w'’-])(?:" + alt + r")(?![\w-])")
        self.page_rx = re.compile(r"(\bpages?|\bp\.)\s+(<<-1|\d+)")
        self.count, self.page_refs = Counter(), []
        self.era, self.hubs = None, []  # age given by a list heading; links that couldn't be pinned to one age
        self.seen = set()

    def start(self, sec):
        self.sec, self.seen = sec, {sec["url"]} | {p["url"] for p in sec["parents"]}
        self.era, self.recent = None, {}

    def nation_url(self, name, text, a, b, own):
        """The page of the nation a mention means, or its row in the nation index if the text doesn't say which age."""
        ages = {n["age"]: n for n in self.ref.by_nation[name]}
        before, after = text[:a], text[b:]
        m = (re.match(r"(EA|MA|LA) ", text[a:b]) or re.search(r"\b(EA|MA|LA) $", before) or re.search(rf"(?i)\b{ERA} $", before)
             or re.match(rf"(?i)(?:, [^,()]+)? \({ERA}\)", after) or re.match(rf"(?i) in the {ERA}", after))
        age = ERAS[m.group(1)[0].lower()] if m else None
        if not age:
            age = next((k for k, n in ages.items() if re.match(r"(?:,| -) " + re.escape(n["epithet"]), after)), None)
        if age:
            self.recent[name] = age
        elif re.match(r" \(all eras\)", after):
            self.recent.pop(name, None)
        else:
            age = self.recent.get(name) or self.era or (own and own["age"])
        if age in ages or len(ages) == 1:
            return ages.get(age, next(iter(ages.values())))["file"]
        self.hubs.append((self.sec["title"], text[max(0, a - 40):b + 30]))
        return self.ref.hub(name)

    def page_target(self, num, before):
        if num == "<<-1":
            return find(self.secs, "Long lasting battles and Twilight")
        n = int(num)
        if (self.sec["page"], n) in config.PAGE_FIX:
            return find(self.secs, config.PAGE_FIX[self.sec["page"], n])
        for (p, m), name in config.PAGE_FIX.items():
            if m == n and abs(self.sec["page"] - p) <= 1:
                return find(self.secs, name)
        if n > LAST or n < FIRST:
            return None
        stems = lambda x: {w[:6] for w in re.findall(r"[a-z]{4,}", x.lower())}
        words = stems(before[-70:])
        # sections that start on the page, plus the one running into it
        cands = self.by_page[n] or [max((s for s in self.secs if s["page"] < n), key=lambda s: s["page"])]
        score = lambda s: len(words & stems(s["title"])) / (1 + len(s["title"].split()))
        return max(cands, key=lambda s: (score(s), -s["level"]))

    def link(self, text, here=None, lore=False):
        """Escape text and add links."""
        out, pos = [], 0
        spans = []
        for m in self.page_rx.finditer(text):
            t = self.page_target(m.group(2), text[:m.start()])
            if t:
                self.page_refs.append((self.sec["page"], m.group(0), t["title"], text[max(0, m.start() - 40):m.start()]))
                label = f"page {t['page']}" if m.group(2) == "<<-1" else m.group(0)
                spans.append((m.start(), m.end(), t["url"], label))
            else:
                spans.append((m.start(), m.end(), f"{PDF_REL}dom6manual.pdf#page={m.group(2)}", m.group(0)))
        for m in re.finditer(r"Modding Manual", text):
            spans.append((m.start(), m.end(), PDF_REL + "dom6modman.pdf", m.group(0)))
        nat_only = lore or self.sec["title"] in config.NATIONS_ONLY
        nation_page = next((n for n in self.ref.nations if n["file"] == self.sec["file"]), None) or self.sec.get("table", {}).get("nation")
        for m in self.name_rx.finditer(text):
            name = m.group(0).replace("’", "'")
            t = (nation_page and self.ref.national.get((name, nation_page["file"]))) or self.names[name]
            if name == self.sec["title"] or t["url"] in self.seen or t["url"] == self.sec["file"]:
                continue
            if (nat_only and "id" in t) or any(a < m.end() and m.start() < b for a, b, *_ in spans):
                continue
            self.seen.add(t["url"])
            if "nation" in t:
                self.recent[t["nation"]["name"]] = t["nation"]["age"]
            self.count["names"] += 1
            spans.append((m.start(), m.end(), t["url"], m.group(0)))
        for m in self.rx.finditer(text):
            t, nation = self.rules[int(m.lastgroup[1:])]
            if any(a < m.end() and m.start() < b for a, b, *_ in spans):
                continue
            if nation:
                url = self.nation_url(self.nation_of[int(m.lastgroup[1:])] or fail(f"no nation for {m.group(0)}"), text, m.start(), m.end(), nation_page)
            else:
                url = t["url"]
            if (nat_only and not nation) or url in self.seen or url == self.sec["file"] or (t is here and not nation):
                continue
            self.seen.add(url)
            self.count[t["url"] if t else "other nations"] += 1
            spans.append((m.start(), m.end(), url, m.group(0)))
        for a, b, url, label in sorted(spans):
            cls = ' class="pdf"' if ".pdf" in url else ""
            out += [esc(text[pos:a], False), f'<a{cls} href="{url}">{esc(label, False)}</a>']
            pos = b
        out.append(esc(text[pos:], False))
        return "".join(out).replace("\n", "<br>")

    def segs(self, segs, here=None, lore=False):
        # Collapse whitespace but keep forced line breaks.
        r = []
        for t, b in segs:
            t = re.sub(r"[ \t]+", " ", t)
            if t:
                h = self.link(t, here, lore)
                r.append(f"<strong>{h}</strong>" if b and t.strip() else h)
        return "".join(r).strip()


# ---------------------------------------------------------------- rendering
def render_block(b, L, lore=False):
    t = b["t"]
    if t == "p":
        s = L.segs(b["segs"], lore=lore)
        m = re.match(r"(Example|Note|Important|Beware):", plain(b["segs"]))
        return f'<p class="note">{s}</p>' if m else f"<p>{s}</p>"
    if t == "formula":
        cap = f'<div class="cap">{esc(b["title"])}</div>' if b.get("title") else ""
        lines = plain([[x[0].replace("\n", "\x00"), 0] for x in b["segs"]]).split("\x00")
        if lines[0].startswith("*"):
            return cap + "<ul>" + "".join(f"<li>{L.link(x.lstrip('* '))}</li>" for x in lines) + "</ul>"
        return f'<div class="formula">{cap}' + "".join(f"<div>{L.link(x)}</div>" for x in lines) + "</div>"
    if t == "lore":
        is_lore = "lore" in b["title"].lower()  # the other dark box is a rules example
        return (f'<aside class="lore"><h5>{esc(b["title"])}</h5>'
                f'<p>{L.segs(b["segs"], lore=is_lore)}</p></aside>')
    if t == "img":
        c = f"<figcaption>{esc(b['caption'])}</figcaption>" if b["caption"] else ""
        alt = esc(b["caption"] or "Illustration", True)
        return (f'<figure style="max-width:{b["w"]}px"><a class="zoom" href="assets/img/{b["src"]}"><img loading="lazy" src="assets/img/{b["src"]}" '
                f'width="{b["w"]}" height="{b["h"]}" alt="{alt}"></a>{c}</figure>')
    if t == "table":
        cap = " — ".join(x for x in (b.get("title"), b.get("caption")) if x)
        out = [f'<div class="tw"><table>', f"<caption>{esc(cap)}</caption>" if cap else ""]
        head = [r for h, r in b["grid"] if h]
        if head:
            out.append("<thead>" + "".join("<tr>" + "".join(f"<th>{esc(plain(c))}</th>" for c in r) + "</tr>" for r in head) + "</thead>")
        out.append("<tbody>")
        for n, (h, r) in enumerate(b["grid"]):
            if h:
                continue
            term = b.get("row_terms", {}).get(n)
            attr = f' id="{term["id"]}"' if term else ""
            if b["ncols"] > 1 and r[0] and not any(r[1:]):
                out.append(f'<tr{attr}><td colspan="{b["ncols"]}">{L.segs(r[0])}</td></tr>')
            else:
                out.append(f"<tr{attr}>" + "".join(f"<td>{L.segs(c) if c else ''}</td>" for c in r) + "</tr>")
        return "".join(out) + "</tbody></table></div>"
    if t == "list":
        out, mode = [], None
        if b.get("title"):
            out.append(f'<div class="cap">{esc(b["title"])}</div>')
        here = None
        for it in b["items"]:
            m = {"li": "ul", "dt": "dl", "dd": "dl", "p": "p"}[it["k"]]
            if m == "ul" and mode == "dl":
                pass
            if m != mode:
                out.append(f"</{mode}>" if mode in ("ul", "dl") else "")
                out.append(f"<{m}>" if m != "p" else "")
                mode = m
            if it["k"] == "dt":
                here = it.get("term")
                m = re.fullmatch(rf"(?i){ERA}:?", plain(it["segs"]).strip())
                L.era = ERAS[m.group(1)[0].lower()] if m else None
                attr = f' id="{here["id"]}"' if here else ""
                out.append(f"<dt{attr}>{esc(plain(it['segs']))}</dt>")
            elif it["k"] == "dd":
                out.append(f"<dd>{L.segs(it['segs'], here)}</dd>")
            elif it["k"] == "li":
                out.append(f"<li>{L.segs(it['segs'])}</li>")
            else:
                out.append(f"<p>{L.segs(it['segs'])}</p>")
        out.append(f"</{mode}>" if mode in ("ul", "dl") else "")
        return f'<div class="box">{"".join(out)}</div>'
    fail(f"unknown block {t}")


def block_text(b):
    if "segs" in b:
        return plain([[x[0].replace("\n", " "), 0] for x in b["segs"]])
    if b["t"] == "list":
        return " ".join(plain(i["segs"]) for i in b["items"])
    if b["t"] == "table":
        return " ".join([b.get("title") or "", b.get("caption") or ""] + [plain(c) for _, r in b["grid"] for c in r if c])
    return b.get("caption", "")


def shorten(s, n):
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def heading(s, trail="", src=True):
    lv = s["level"]
    trail = f'<span class="trail">{esc(trail)}</span>' if trail else ""
    link = f'<a class="src" href="{PDF_REL}dom6manual.pdf#page={s["page"]}" title="Open this page in the PDF">p. {s["page"]}</a>' if src else ""
    return (f'<h{lv} id="{s["id"]}">{trail}{esc(s["title"])}<a class="anchor" href="#{s["id"]}" aria-label="Link to this section">#</a>'
            f'{link}</h{lv}>')


def nav(chapters, secs, current, ref):
    out = ['<nav id="side" aria-label="Contents"><a class="home" href="index.html">Dominions 6 Manual</a>',
           '<a class="az" href="terms.html">A–Z index</a>', '<a class="az" href="whats-new.html">What’s new since the manual</a>']
    for c in chapters:
        subs = [s for s in secs if s["file"] == c["file"] and 2 <= s["level"] <= 3]
        out.append(f'<details{" open" if c["file"] == current else ""}><summary>{esc(c["title"])}</summary><ul>')
        out.append(f'<li><a href="{c["file"]}">Start of chapter</a></li>')
        out += [f'<li class="l{s["level"]}"><a href="{s["url"]}">{esc(s["title"])}</a></li>' for s in subs]
        out.append("</ul></details>")
    out.append('<p class="navh">Reference</p>')
    for c in ref.chapters:
        subs = [s for s in ref.secs if s["level"] == 2 and s["parents"][-1] is c["sec"]]
        if not subs:
            out.append(f'<a class="solo" href="{c["file"]}">{esc(c["title"])}</a>')
            continue
        op = " open" if current and current in (c["file"], c.get("national_file")) else ""
        out.append(f'<details{op}><summary>{esc(c["title"])}</summary><ul><li><a href="{c["file"]}">Start of chapter</a></li>')
        out += [f'<li class="l2"><a href="{s["url"]}">{esc(s["title"])}</a></li>' for s in subs]
        out.append("</ul></details>")
    out.append('<p class="navh">Nations</p><a class="solo" href="nations.html">Nation index</a><a class="solo" href="independents.html">Independent units</a><a class="solo" href="compare-units.html">Compare all units</a><a class="solo" href="pretenders.html">Compare pretenders</a><a class="solo" href="weapons.html">Weapons</a>')
    for a, name in AGES.items():
        ns = [n for n in ref.nations if n["age"] == a]
        out.append(f'<details{" open" if any(n["file"] == current for n in ns) else ""}><summary>{name}</summary><ul>')
        out += [f'<li><a{" class=on" if n["file"] == current else ""} href="{n["file"]}">{esc(n["name"])}</a></li>' for n in ns]
        out.append("</ul></details>")
    out.append('<a class="solo" href="launch-options.html">Launch options</a>')
    return "".join(out) + "</nav>"


def page(title, side, main, wide=False):
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>{esc(title)}</title><link rel="stylesheet" href="assets/style.css">
<script>try{{document.documentElement.dataset.theme=localStorage.theme||""}}catch(e){{}}</script></head><body>
<header><button id="menu" aria-label="Toggle contents">☰</button>
<div id="sb"><input id="q" type="search" placeholder="Search the manual  ( / )" autocomplete="off" aria-label="Search the manual"><div id="results" hidden></div></div>
<button id="theme" aria-label="Switch light or dark theme">◐</button></header>
{side}<main{" class=wide" if wide else ""}>{main}</main><div id="pv" hidden></div>
<script src="assets/data.js"></script><script src="assets/app.js"></script></body></html>"""


def history(s):
    """Title of a section in the search and A-Z; marks a nation's origins as such."""
    return s["title"] + (" (history)" if s["path"][0] == "The Origins of Nations" and s["level"] > 1 else "")


def main():
    outline, body, floats, _ = extract(str(PDF), FIRST, LAST, str(SITE / "assets/img"))
    secs = make_sections(body)
    place_floats(secs, floats)
    terms = make_terms(secs)
    ref = Ref(sys.modules[__name__], *read_reference(str(PDF), str(SITE / "assets/img")))
    L = Linker(secs, terms, ref)
    bless = find(secs, "Bless Effects")
    bless_html, bless_page, diffs = notes.bless_note([t for t in terms if t["sec"] is bless])
    wiki = defaultdict(list, {bless["url"]: [(bless_html, bless_page)]})
    for n, v in notes.NOTES.items():
        t = find(secs + terms, n)
        wiki[t.get("sec", t)["url"]].append(v)  # a note on a boxed term goes under its section
    calcs = {find(secs, n)["url"]: v for n, v in notes.CALCS.items()}
    upd, places = {}, {"Rules that changed": [], "Spells and items that changed": [], "Nations that changed": []}
    for n, us in updates.RULES.items():
        if n == "Launch Options":
            places["Rules that changed"].append((n, "launch-options.html", us))
            continue
        t = find(secs + terms, n)
        upd[t.get("sec", t)["url"]] = upd.get(t.get("sec", t)["url"], []) + ([(v, f"<b>{t['title']}:</b> {h}") for v, h in us] if "sec" in t else us)
        places["Rules that changed"].append((t["title"], t["url"], us))
        if "sec" in t:
            t["text"] += updates.text(us)
    for n, us in updates.MAGIC.items():
        if n not in ref.names:
            fail(f"update for unknown spell or item {n!r}")
        places["Spells and items that changed"].append((n, ref.names[n]["url"], us))
    places["Spells and items that changed"].sort()
    for (n, a), us in updates.NATIONS.items():
        if (n, a) not in ref.by_name:
            fail(f"update for unknown nation {n}, {a}")
        places["Nations that changed"].append((f"{n} ({AGES[a]})", ref.by_name[n, a]["file"], us))
    for t in terms:
        if t["sec"] is bless and t["title"].split(" (")[0] in ("Heroism", "Fear", "Dread"):
            t["text"] += {"Heroism": " Since patch 6.08: +35% XP."}.get(t["title"].split(" (")[0], " Since patch 6.23: costs more.")
    origins = {}
    for n in ref.nations:
        for (t, nation), rx in zip(L.rules, L.sources):
            if t and nation and re.fullmatch(rx, n["name"]):
                origins[n["name"]] = t
        if n["name"] in config.ORIGINS:
            origins[n["name"]] = find(secs, config.ORIGINS[n["name"]])
    rosters = defaultdict(list)
    for n in ref.nations:
        if n["name"] in origins:
            rosters[origins[n["name"]]["url"]].append(n)
    chapters = [s for s in secs if s["level"] == 1]

    def write(file, title, body):
        (SITE / file).write_text(page(title + " – Dominions 6 Manual", nav(chapters, secs, file, ref), body, True), "utf-8")

    ref.chapter_pages(L, write)
    ref.nation_pages(L, write, origins)
    ref.launch_page(L, write)
    repel = find(secs, "Melee combat/Repel")
    length_html, length_text = ref.weapons.table(esc)  # needs the unit pages done first
    ref.pretenders_page(write)  # after the table, which is about recruitable units
    ref.weapons_page(write)  # after the pretenders, whose weapons it lists too
    print("weapons without a length:", ", ".join(sorted(ref.weapons.unknown)) or "none")
    print("weapons without stats:", ", ".join(sorted(ref.weapons.unlinked)) or "none")

    for ci, c in enumerate(chapters):
        out = []
        for s in (x for x in secs if x["file"] == c["file"]):
            L.start(s)
            lv = s["level"]
            out.append(f'<section class="s{lv}">' + heading(s, " › ".join(s["path"][1:-1])))
            out += [render_block(b, L) for b in s["blocks"]]
            if s["url"] in upd:
                out.append(updates.render(upd[s["url"]]))
            out += [notes.render(*w) for w in wiki.get(s["url"], [])]
            if s["url"] in calcs:
                out.append(notes.render_calc(*calcs[s["url"]]))
            if s is repel:
                out.append(length_html)
            if s["url"] in rosters:
                out.append('<p class="kids xref"><b>Units and spells:</b> ' + " · ".join(
                    f'<a href="{n["file"]}">{esc(n["title"])} ({AGES[n["age"]]})</a>' for n in rosters[s["url"]]) + "</p>")
            kids = [k for k in secs if k["parents"] and k["parents"][-1] is s]
            if len(kids) > 1 and lv <= 2:
                out.append('<p class="kids"><b>In this ' + ("chapter" if lv == 1 else "section") + ":</b> " + " · ".join(
                    f'<a href="#{k["id"]}">{esc(k["title"])}</a>' for k in kids) + "</p>")
            out.append("</section>")
        pn = []
        if ci:
            pn.append(f'<a href="{chapters[ci-1]["file"]}">← {esc(chapters[ci-1]["title"])}</a>')
        pn.append("<span></span>")
        if ci + 1 < len(chapters):
            pn.append(f'<a href="{chapters[ci+1]["file"]}">{esc(chapters[ci+1]["title"])} →</a>')
        out.append(f'<div class="pn">{"".join(pn)}</div>')
        (SITE / c["file"]).write_text(page(c["title"] + " – Dominions 6 Manual", nav(chapters, secs, c["file"], ref), "".join(out)), "utf-8")

    new_html, new_rows = updates.whats_new(slug, places)
    write(updates.W, "What’s new", new_html)

    # search + previews: [title, trail, url, text, kind, preview text if different]
    idx = []
    for s in secs:
        full = " ".join(block_text(b) for b in s["blocks"])
        text = " ".join(block_text(b) for b in s["blocks"] if b["t"] not in ("lore", "img"))
        if s["url"] in upd:
            full += updates.text(upd[s["url"]])
        if s is repel:
            full += length_text
        if not text:
            text = "Includes: " + ", ".join(k["title"] for k in secs if k["parents"] and k["parents"][-1] is s)
        idx.append([history(s), " › ".join(s["path"][:-1]), s["url"], full, 0] + ([shorten(text, 340)] if text != full else []))
    idx += [[t["title"], " › ".join(t["path"][:-1]), t["url"], t["text"], 1] for t in terms]
    idx += ref.index_rows() + ref.hub_rows() + new_rows
    for r in idx:
        if r[2].startswith("nation-") and r[4] == 0:
            r[2] = r[2].split("#")[0]
    (SITE / "assets/data.js").write_text("window.IDX=" + json.dumps(idx, ensure_ascii=False, separators=(",", ":")) + ";\nwindow.BELOW=" + json.dumps(ref.below, separators=(",", ":")) + ";\n", "utf-8")

    # A-Z
    groups = defaultdict(list)
    extra = [dict(title=n["title"], url=n["file"], path=[AGES[n["age"]], n["title"]]) for n in ref.nations]
    extra += [dict(title=e["title"], url=e["url"], path=[f"{e['kind']}, {e['table']['nation']['name']}" if e["table"].get("nation") else e["kind"], e["title"]])
              for e in ref.names.values()]
    extra.append(dict(title="Independent units", url="independents.html", path=["not in the manual", "Independent units"]))
    extra.append(dict(title="Weapons", url="weapons.html", path=["not in the manual", "Weapons"]))
    extra.append(dict(title="Compare pretenders", url="pretenders.html", path=["not in the manual", "Compare pretenders"]))
    extra += [dict(title=r[0], url=r[2], path=[r[1], r[0]]) for r in new_rows[1:]]
    extra += [dict(title=k, url=ref.hub(k), path=["all its ages", k]) for k, v in ref.by_nation.items() if len(v) > 1]
    for t in [dict(s, title=history(s)) for s in secs] + terms + extra:
        k = unicodedata.normalize("NFKD", t["title"])[0].upper()
        groups[k if k.isalpha() else "#"].append(t)
    az = ['<h1>A–Z index</h1><p class="letters">' + " ".join(f'<a href="#az-{slug(k) or "num"}">{k}</a>' for k in sorted(groups)) + "</p>"]
    for k in sorted(groups):
        az.append(f'<h2 id="az-{slug(k) or "num"}">{k}</h2><ul class="azl">')
        for t in sorted(groups[k], key=lambda t: t["title"].lower()):
            ctx = t["path"][-2] if len(t["path"]) > 1 else "Chapter"
            az.append(f'<li><a href="{t["url"]}">{esc(t["title"])}</a> <small>{esc(ctx)}</small></li>')
        az.append("</ul>")
    side = nav(chapters, secs, None, ref)
    (SITE / "terms.html").write_text(page("A–Z index – Dominions 6 Manual", side, "".join(az)), "utf-8")

    # home
    home = ['<h1>Dominions 6 Manual</h1><p>Hover a link to preview it. Press <kbd>/</kbd> to search. '
            'The page number beside each heading opens the same page in the original PDF.</p>'
            f'<p>The game has been patched since the manual was written. See <a href="{updates.W}">what’s new</a>, up to patch {updates.LATEST}.</p><div class="cards">']
    for c in chapters:
        subs = [s for s in secs if s["file"] == c["file"] and s["level"] == 2]
        home.append(f'<div class="card"><h2><a href="{c["file"]}">{esc(c["title"])}</a></h2><p>' + " · ".join(
            f'<a href="{s["url"]}">{esc(s["title"])}</a>' for s in subs) + "</p></div>")
    home.append('</div><h2>Reference</h2><div class="cards">')
    for c in ref.chapters:
        subs = [s for s in ref.secs if s["level"] == 2 and s["parents"][-1] is c["sec"]]
        home.append(f'<div class="card"><h2><a href="{c["file"]}">{esc(c["title"])}</a></h2><p>' + " · ".join(
            f'<a href="{s["url"]}">{esc(s["title"])}</a>' for s in subs) + "</p></div>")
    home.append('<div class="card"><h2><a href="launch-options.html">Launch Options</a></h2></div></div><h2><a href="nations.html">Nations</a></h2>')
    for a, name in AGES.items():
        home.append(f'<p class="kids"><b>{name}:</b> ' + " · ".join(f'<a href="{n["file"]}">{esc(n["name"])}</a>' for n in ref.nations if n["age"] == a) + "</p>")
    home.append('<p class="kids"><b>No nation:</b> <a href="independents.html">Independent units</a> you can recruit in conquered provinces (not in the manual)</p>')
    home.append('<p class="kids"><b>Your god:</b> <a href="pretenders.html">Compare pretenders</a> and see which nations can pick each one (not in the manual)</p>')
    home.append('<p class="kids"><b>Weapons:</b> <a href="weapons.html">Stats of every weapon</a> your units use (not in the manual)</p>')
    home.append('<h2>Other manuals</h2><ul class="azl">')
    home += [f'<li><a class="pdf" href="{PDF_REL}{f}">{n}</a></li>' for f, n in (
        ("dom6modman.pdf", "Modding Manual"), ("dom6eventman.pdf", "Event Modding Manual"), ("dom6mapman.pdf", "Map Making Manual"))]
    home.append("</ul>")
    (SITE / "index.html").write_text(page("Dominions 6 Manual", side, "".join(home)), "utf-8")

    print(f"{len(L.hubs)} mentions of a nation with no age given, linked to the nation index")
    unused = [n for n in config.LINKS if not L.count[find(L.targets, n)["url"]]]
    print(f"{len(chapters)} chapters, {len(secs)} sections, {len(terms)} terms, {sum(L.count.values())} automatic links, {len(L.page_refs)} page references")
    print("link targets never used:", ", ".join(unused) or "none")
    print(f"{len(ref.entries)} spells and items ({ref.index_size} names, all matching the printed index), {len(ref.nations)} nations, "
          f"{sum(len(n['units']) for n in ref.nations)} units, {L.count['names']} links to spells, items and nations by name")
    print("updates:", ", ".join(f"{len(p)} {g.lower()}" for g, p in places.items()))
    print("bless costs that differ from the wiki:", ", ".join(d[0] for d in diffs))
    print("nations without an origins section:", ", ".join(sorted({n["name"] for n in ref.nations} - set(origins))))
    print("spells without a description in the manual or the game:", ", ".join(sorted(ref.no_text)) or "none")
    print("abbreviations left as plain text:", ", ".join(f"{k} ({v})" for k, v in ref.unknown.most_common(25)))
    return L


if __name__ == "__main__":
    main()
