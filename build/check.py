#!/usr/bin/env python3
"""Verify the built site: every link resolves, no duplicate ids, no manual text lost."""
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

import pdfplumber

SITE = Path(__file__).resolve().parent.parent
PDF = SITE.parent / "docs/manuals/dom6manual.pdf"
SKIP = {"trail", "anchor", "src", "kids", "pn", "wiki", "xref", "retitled", "upd"}
PAGES = [n for n in range(6, 434) if n not in (241, 242)]  # not the nation index (re-made) or the printed index (replaced by A-Z)

# Table titles that became headings, reworded. The build checks each one itself.
RETITLED = re.compile(r"(?m)^(National (Spells|Rituals): .* \(age \d\)|.*, (recruitable commanders|recruitable units|mount stats)|[A-Z][a-z ]+: .*\(Construction level \d\))$")


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.refs, self.text, self.stack, self.bad = [], [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        for k in ("href", "src"):
            if k in a:
                self.refs.append(a[k])
        if "data-w" in a:  # magic paths, now icons
            self.text.append(f" {a['data-w']} ")
        if "data-l" in a:  # a stat's label, now a column heading, once per value
            self.text.append(f" {a['data-l']} ")
        if tag not in ("meta", "link", "img", "input", "br"):
            if tag == "a" and any(t == "a" for t, _ in self.stack):
                self.bad.append("nested link " + a.get("href", ""))
            self.stack.append((tag, set(a.get("class", "").split())))
        else:
            self.text.append(" ")

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            self.bad.append(f"mismatched </{tag}> at {self.getpos()}")
        else:
            self.stack.pop()
        if tag not in ("a", "strong", "b"):
            self.text.append(" ")

    def handle_data(self, d):
        if any(t == "main" for t, _ in self.stack) and not any(c & SKIP for _, c in self.stack):
            self.text.append(d)


def words(s):
    return Counter(re.findall(r"[^\W_]+", s))


def pdf_text(r):
    out = []
    with pdfplumber.open(PDF) as d:
        for n in r:
            p, last = d.pages[n - 1], None
            for c in p.chars:
                if last and n > 98 and abs(c["top"] - last["top"]) > .5:
                    out.append("\n")
                elif last and (abs(c["top"] - last["top"]) > .5 or abs(c["x0"] - last["x1"]) > .8):
                    out.append(" ")
                out.append(c["text"])
                last = c
            out.append("\n")
            p.close()
    return RETITLED.sub("", "".join(out))


def main():
    pages, errs = {}, []
    for f in SITE.glob("*.html"):
        p = P()
        p.feed(f.read_text("utf-8"))
        pages[f.name] = p
        errs += [f"{f.name}: {b}" for b in p.bad]
        errs += [f"{f.name}: duplicate id {i}" for i, n in Counter(p.ids).items() if n > 1]
    n = 0
    for name, p in pages.items():
        for r in p.refs:
            n += 1
            if r.startswith(("https://illwiki.com/", "https://steamstore-a.akamaihd.net/news/externalpost/", "https://github.com/larzm42/dom6inspector")):
                continue
            path, _, frag = r.partition("#")
            tgt = path or name
            if not (SITE / tgt).exists():
                errs.append(f"{name}: missing file {r}")
            elif frag and tgt in pages and frag not in pages[tgt].ids:
                errs.append(f"{name}: missing anchor {r}")
    with ProcessPoolExecutor(6) as ex:
        src = words("".join(ex.map(pdf_text, [PAGES[i:i + 16] for i in range(0, len(PAGES), 16)])))
    got = words(" ".join("".join(p.text) for f, p in pages.items() if f not in ("index.html", "terms.html", "nations.html", "compare-units.html", "independents.html", "pretenders.html", "weapons.html", "whats-new.html")))
    for i in PAGES:
        src[str(i)] -= 1  # printed page numbers
    print(f"{n} links checked, {len(pages)} pages, {sum(src.values())} words in PDF")
    print("missing from site:", dict(src - got) or "nothing")
    print("extra in site:", dict(got - src) or "nothing")
    print("\n".join(errs) or "no link or markup errors")
    sys.exit(bool(errs))


if __name__ == "__main__":
    main()
