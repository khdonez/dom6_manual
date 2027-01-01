"""Build the reference pages: items, spells, rituals, nations and launch options."""
import html
import json
import re
import unicodedata
from pathlib import Path
from collections import Counter, defaultdict

import config
import gametext
import refconfig as RC
import updates
from weapons import Weapons

esc = html.escape
SPRITES = json.loads((Path(__file__).parent / "sprites.json").read_text("utf-8"))  # made by sprites.py
INDEP = json.loads((Path(__file__).parent / "independents.json").read_text("utf-8"))  # made by independents.py
GODS = json.loads((Path(__file__).parent / "pretenders.json").read_text("utf-8"))  # made by pretenders.py
AGES = {1: "Early Age", 2: "Middle Age", 3: "Late Age"}
SPELLS = ("Battlefield Spells", "Summoning Rituals", "Global Enchantments", "Other Rituals")
KEYS = [(re.compile(p.replace("{n}", r"[+\-]?\d+%?(?:/\d+)?") + r"\s*"), full, url) for p, full, url in RC.KEYS]


def icon(name, alt=""):
    return f'<img class="ic" src="assets/icons/{name}.png" alt="{alt}">'


class Ref:
    def __init__(self, B, chapters, nations, launch, printed_index):
        """B is the build module (shared helpers)."""
        self.B, self.chapters, self.nations, self.launch = B, chapters, nations, launch
        self.entries, self.secs, self.files = [], [], []     # spells+items, sections, (file, title)
        self.used = defaultdict(set)
        self.unknown = Counter()
        self.no_text = set()
        self.weapons = Weapons()
        self.prepare()
        self.check_index(printed_index)

    # ------------------------------------------------------------ structure
    def sec(self, title, level, file, page, parent=None, uid=None):
        i = self.uid(file, uid or self.B.slug(title))
        s = dict(title=title, level=level, page=page, blocks=[], parents=(parent["parents"] + [parent]) if parent else [], file=file, id=i, url=f"{file}#{i}")
        s["path"] = [p["title"] for p in s["parents"]] + [title]
        self.secs.append(s)
        return s

    def uid(self, file, i):
        base, k = i, 2
        while i in self.used[file]:
            i, k = f"{base}-{k}", k + 1
        self.used[file].add(i)
        return i

    def prepare(self):
        by_name = {}
        for n in self.nations:
            n["name"], n["epithet"] = n["title"].split(", ", 1)
            n["file"] = f"nation-{('ea', 'ma', 'la')[n['age'] - 1]}-{self.B.slug(n['name'])}.html"
            n["magic"] = []
            by_name[n["name"], n["age"]] = n
        if len(by_name) != len(self.nations):
            self.B.fail("two nations share a name and age")
        self.by_name = by_name
        self.by_nation = defaultdict(list)
        for n in self.nations:
            self.by_nation[n["name"]].append(n)
        self.used["nations.html"].update(self.B.slug(k) for k in self.by_nation)
        for c in self.chapters:
            f = self.B.slug(c["title"]) + ".html"
            c["file"] = f
            top = c["sec"] = self.sec(c["title"], 1, f, c["page"])
            group, nat = {}, None
            for t in c["tables"]:
                if c["title"] == "Path Boosters":
                    t["sec"] = top
                    continue
                if c["title"] == "Magic Items":
                    m = re.fullmatch(r"(.*?): (.*?) \(Construction level (\d)\)", t["title"])
                    g = group.get(m.group(1)) or group.setdefault(m.group(1), self.sec(m.group(1), 2, f, t["page"], top))
                    t["sec"] = self.sec(f"{m.group(2)} (Construction level {m.group(3)})", 3, f, t["page"], g, self.B.slug(m.group(1)) + "-" + m.group(3))
                    t["level"] = m.group(3)
                else:
                    m = re.fullmatch(r"National (?:Spells|Rituals): (.*) \(age (\d)\)", t["title"])
                    if m:
                        if not nat:
                            nf = f.replace(".html", "-national.html") if c["title"] == "Summoning Rituals" else f
                            c["national_file"] = nf
                            nat = self.sec("National spells" if "Battle" in c["title"] else "National rituals", 2, nf, t["page"], top)
                        key = (m.group(1), int(m.group(2)))
                        if key not in by_name:
                            self.B.fail(f"p{t['page']}: spells for unknown nation {key}")
                        t["nation"] = by_name[key]
                        t["sec"] = self.sec(f"{key[0]} ({AGES[key[1]]})", 3, nf, t["page"], nat)
                    else:
                        t["sec"] = self.sec(t["title"], 2, f, t["page"], top)
                for r in t["rows"]:
                    item = c["title"] == "Magic Items"
                    name = r["cells"][0 if item else 1]
                    s = t["sec"]
                    e = dict(title=name, file=s["file"], page=r["page"], path=s["path"] + [name], parents=s["parents"] + [s], kind=c["title"], row=r, table=t, item=item)
                    e["id"] = self.uid(s["file"], self.B.slug(name))
                    e["url"] = f"{s['file']}#{e['id']}"
                    e["text"] = self.summary(e)
                    e["upd"] = updates.MAGIC.get(name.replace("’", "'"))
                    if e["upd"]:
                        e["text"] += updates.text(e["upd"])
                    r["entry"] = e
                    e["game"] = {} if item else self.game_text(e)
                    e["text"] += "".join(". " + e["game"][k].rstrip(".") for k in ("desc", "effect") if e["game"].get(k))
                    self.entries.append(e)
                    if t.get("nation"):
                        t["nation"]["magic"].append(e)
        self.names = {}
        for e in sorted(self.entries, key=lambda e: bool(e["table"].get("nation"))):  # general spells win over national copies
            self.names.setdefault(e["title"], e)
        self.national = {(e["title"], e["table"]["nation"]["file"]): e for e in self.entries if e["table"].get("nation")}

    def hub(self, name):
        """The nation's row in the nation index."""
        return "nations.html#" + self.B.slug(name)

    def hub_rows(self):
        return [[k, "Nation, all its ages", self.hub(k), ". ".join(f"{AGES[n['age']]}: {n['epithet']}" for n in v) + ".", 0]
                for k, v in self.by_nation.items() if len(v) > 1]

    def summary(self, e):
        r, cols = e["row"], e["table"]["cols"]
        if e["item"]:
            bits = [f"{r['cells'][1]}, Construction {e['table']['level']}"] + [f"{k} {v}" for k, v in zip(cols[2:-1], r["cells"][2:-1]) if v]
            return ", ".join(bits) + (". " + r["cells"][-1] if r["cells"][-1] else "")
        fat = r["cells"][3]
        s = f"{r['cells'][0]}, {r['cells'][2]}, " + (f"fatigue {fat}" if cols[3] == "Fat" else f"cost {fat}") + (", " + r["cells"][-1] if r["cells"][-1] else "")
        s += "".join(f". {u['name']}: {u['stats']}" for u in r["units"])
        return s + "".join(". " + r[k] for k in ("effect", "desc") if r[k])

    def game_text(self, e):
        """The game's own text, where the manual has none."""
        r, k = e["row"], gametext.key(e["title"])
        g = {x: d[k] for x, d in (("desc", gametext.DESC), ("effect", gametext.DETAILS)) if not r[x] and k in d}
        if not r["desc"] and "desc" not in g:
            self.no_text.add(e["title"])
        if e["kind"] == "Battlefield Spells":
            g["plain"] = gametext.plain(e["table"]["cols"], r["cells"], bool(r["units"]))
        return g

    def check_index(self, printed):
        """The manual's own index lists every spell and item; ours must match it."""
        want = {n: {int(x) for x in re.findall(r"\d+", p)} for n, magic, p in printed if magic}
        got = defaultdict(set)
        for e in self.entries:
            got[e["title"]].add((e["table"]["page"] - 1, e["page"]))
        if set(want) != set(got):
            self.B.fail(f"spells/items differ from the printed index: {sorted(set(want) ^ set(got))[:10]}")
        # The printed index is loose: it gives a page somewhere between the table's start and the row itself.
        far = [n for n in want if any(not any(a <= p <= b + 1 for a, b in got[n]) for p in want[n])
               or any(not any(a <= p <= b + 1 for p in want[n]) for a, b in got[n])]
        if far:
            self.B.fail(f"pages differ from the printed index: {[(n, want[n], got[n]) for n in far[:10]]}")
        self.index_size = len(want)

    # ------------------------------------------------------------ cells
    def lookup(self, name, nation=None):
        return (nation and self.national.get((name, nation["file"]))) or self.names.get(name)

    def key(self, part, nation=None, mounts=None):
        m = re.fullmatch(r"(spell|casts): (.*)", part)
        if m:
            e = self.lookup(m.group(2))
            return f'{m.group(1)}: <a href="{e["url"]}">{esc(m.group(2), False)}</a>' if e else esc(part, False)
        m = re.fullmatch(r"Mount: (.*)", part)
        if m and mounts and m.group(1) in mounts:
            return f'Mount: <a href="#{mounts[m.group(1)]}">{esc(m.group(1), False)}</a>'
        m = re.fullmatch(r"Mag: (\S+)", part)
        if m:
            return "Mag: " + self.path(m.group(1))
        for rx, full, url in KEYS:
            if rx.fullmatch(part):
                if url:
                    k = f' data-k="{esc(full)}"' if full else ""
                    return f'<a class="k"{k} href="{url}">{esc(part, False)}</a>'
                return f'<abbr title="{esc(full)}">{esc(part, False)}</abbr>' if full else esc(part, False)
        self.unknown[re.sub(r"\d+", "#", part)] += 1
        return esc(part, False)

    def sprite(self, key, most=96):
        if key not in SPRITES:
            self.B.fail(f"no sprite for {key!r}; run sprites.py")
        if not SPRITES[key]:
            return ""
        i, w, h, *unsure = SPRITES[key]
        k = min(1, most / max(w, h))
        t = ' title="Another version of this unit looks different; the manual doesn’t say which"' if unsure else ""
        return f'<img class="sp" loading="lazy" src="assets/sprites/{i}.png" width="{round(w * k)}" height="{round(h * k)}" alt=""{t}>'

    def path(self, p):
        bits = re.findall(r"([FAWESDNGBH?])(\d+)", p)
        if "".join(a + b for a, b in bits) != p or not p:
            return esc(p, False)
        icons = "".join(f'<span class="nw">{icon(a, RC.PATHS[a]) if a != "?" else "?"}{b}</span>' for a, b in bits)
        return f'<abbr class="mp" data-w="{p}" title="{", ".join(RC.PATHS[a] + " " + b for a, b in bits)}"><span class="xref">{icons}</span></abbr>'

    def stats(self, s, unit, nation=None):
        """A summoned creature: its basic stats as a strip of heatmap cells, then abilities and weapons."""
        head, sep, wpn = s.partition("Wpn: ")
        mount = ""
        if sep:
            w = re.split(r", (?=Mount: |Corider: )", wpn)
            wpn, mount = w[0], [self.key(x, nation) for x in w[1:]]
        parts = [p for p in re.split(r", ", head) if p]
        kv = [p.rsplit(" ", 1) for p in parts[:len(STATS)]]
        if [k for k, _ in kv] != STATS:
            self.B.fail(f"stats of a summoned creature not understood: {s}")
        cells = "".join(f'<span class="{"e" if k == "Enc" else "h"}{self.heat(k, v)}" data-l="{k}"><small class="xref">{k}</small>{esc(v)}</span>' for k, v in kv)
        cells = f'<span class="xref"><small>Size</small>{self.weapons.size(unit)}</span>' + cells
        rest = [", ".join(self.key(p, nation) for p in parts[len(STATS):])] if parts[len(STATS):] else []
        if wpn:
            rest.append(f'<span data-l="Wpn"><b class="xref">Weapons:</b> {self.weapons.html(wpn, unit, esc, self.B.slug)}</span>')
        elif sep:
            rest.append('<span data-l="Wpn"></span>')
        return f'<div class="st">{cells}</div>' + " <i>·</i> ".join(rest + (mount or []))

    # ------------------------------------------------------------ unit charts
    def parse_units(self):
        """Split every unit's stat line into columns, and rank each stat among all recruitable units of all nations."""
        pool = defaultdict(list)
        for n in self.nations:
            for t in n["tables"]:
                for r in t["rows"]:
                    if len(r["units"]) != 1:
                        self.B.fail(f"{n['title']}: {r['cells'][0]} has {len(r['units'])} stat lines")
                    head, _, wpn = r["units"][0]["stats"].partition("Wpn: ")
                    parts = [p for p in head.split(", ") if p]
                    r["stats"] = [p.rsplit(" ", 1) for p in parts[:len(STATS)]]
                    if [k for k, _ in r["stats"]] != STATS or not all(re.fullmatch(r"-?\d+", v) for _, v in r["stats"]):
                        self.B.fail(f"{n['title']}: stats of {r['cells'][0]} not understood: {head}")
                    r["magic"] = next((p[5:] for p in parts if p.startswith("Mag: ")), None)  # the manual leaves one blank
                    r["abilities"] = [p for p in parts[len(STATS):] if not p.startswith("Mag: ")]
                    w = re.split(r", (?=Mount: |Corider: )", wpn)
                    r["weapons"], r["mount"] = w[0], w[1:]
                    m = re.fullmatch(r"Gold (\S+), Res (\S+), Rec (\d+)\s*(.*)", r["cells"][1])
                    if r["cells"][1] and not m:
                        self.B.fail(f"{n['title']}: cost of {r['cells'][0]} not understood: {r['cells'][1]}")
                    r["cost"], r["note"] = (m.groups()[:3], m.group(4)) if m else (("", "", ""), "")
                    if "mount" not in t["title"]:
                        for k, v in r["stats"]:
                            pool[k].append(int(v))
        self.rank = {}  # stat -> value -> share of units below it, counting half of those equal to it
        for k, vs in pool.items():
            c, below = Counter(vs), 0
            self.rank[k] = {}
            for v in sorted(c):
                self.rank[k][v] = (below + c[v] / 2) / len(vs)
                below += c[v]
        self.below = {k: {v: round(100 * sum(x < v for x in vs) / len(vs)) for v in set(vs)} for k, vs in pool.items()}

    def heat(self, k, v):
        """Colour step 0-6."""
        rank = self.rank[k]
        near = min(rank, key=lambda x: abs(x - int(v)))  # a mount can have a value no unit has
        return min(6, int(rank[near] * 7))

    def unit_id(self, r, n):
        """The Inspector's number of a unit."""
        return r["raw"]["id"] if "raw" in r else SPRITES["|".join([n["title"], *r["cells"][:2], r["units"][0]["stats"]])][0]

    def cells(self, r, n, magic):
        out = [f'<td class="n" data-l="{k}">{esc(v)}</td>' if v else "<td></td>" for k, v in zip(COSTS, r["cost"])]
        out.append(f'<td class="n xref">{self.weapons.size(self.unit_id(r, n))}</td>')  # xref: not in the manual
        out += [f'<td class="{"e" if k == "Enc" else "h"}{self.heat(k, v)}" data-l="{k}">{v}</td>' for k, v in r["stats"]]
        if magic:
            out.append(f'<td data-l="Mag">{self.path(r["magic"])}</td>' if r["magic"] is not None else "<td></td>")
        return "".join(out)

    def unit_head(self, first, magic):
        full = {a: m for a, m, _ in LEGEND}
        return ('<thead class="xref"><tr>' + first + "".join(f'<th class="n" title="{full[k]}">{icon(k) + "<br>" if k != "Size" else ""}{k}</th>' for k in COSTS + ["Size"] + STATS)
                + ('<th title="Magic paths">Magic</th>' if magic else "") + "</tr></thead>")

    def unit_table(self, t, n, mounts):
        magic = any(r["magic"] for r in t["rows"])
        out = ['<div class="tw heat"><table class="ref units">', self.unit_head('<th class="no"></th><th>Name</th>', magic), "<tbody>"]
        for r in t["rows"]:
            key = "|".join([n["title"], *r["cells"][:2], r["units"][0]["stats"]])
            out.append(f'<tr id="{r["id"]}"><td class="spr" rowspan="2">{self.sprite(key)}</td><td><b>{esc(r["cells"][0], False)}</b></td>{self.cells(r, n, magic)}</tr>')
            d = [esc(r["note"], False)] if r["note"] else []
            if r.get("where"):
                d.append(r["where"])
            if r["abilities"]:
                d.append(", ".join(self.key(p, n, mounts) for p in r["abilities"]))
            if r["weapons"]:
                d.append(f'<span data-l="Wpn"><b class="xref">Weapons:</b> {self.weapons.html(r["weapons"], self.unit_id(r, n), esc, self.B.slug)}</span>')
            d += [self.key(p, n, mounts) for p in r["mount"]]
            out.append(f'<tr class="u"><td colspan="{2 + len(COSTS) + len(STATS) + magic}"><div>{" <i>·</i> ".join(d)}</div></td></tr>')
        return "".join(out) + "</tbody></table></div>"

    def scale(self):
        sw = lambda c: "".join(f'<i class="{c}{i}"></i>' for i in range(7))
        return (f'<p class="xref legend scale">Low <span class="sw">{sw("h")}</span> High <span>Encumbrance: Low <span class="sw">{sw("e")}</span> High (worse)</span>'
                "<span>Colours rank each stat against every recruitable unit of all nations and ages.</span></p>")

    def independents(self):
        """The independent units, shaped like a nation so the same tables can show them."""
        n = self.indep = dict(title="Independent Units", name="Independent", file="independents.html", age=0, tables=[])
        types = {t["nr"]: t for t in INDEP["types"]}
        ids = {}
        for kind, title in (("commanders", "Commanders"), ("units", "Units"), ("mounts", "Mounts")):
            rows = []
            for u in INDEP[kind]:
                key = str(u["id"])
                SPRITES["|".join([n["title"], u["name"], "", key])] = u["sprite"]
                r = dict(cells=[u["name"], ""], units=[dict(stats=key)], stats=[(k, str(u["stats"][k])) for k in STATS], magic=u["magic"] or None,
                         abilities=u["abilities"], weapons=u["weapons"], mount=[], note="", id=self.uid(n["file"], self.B.slug(u["name"])),
                         cost=("", "", "") if kind == "mounts" else (str(u["Gold"]), str(u["Res"]), str(u["Rec"] or "")))
                r["note"] = "; ".join(x[0].upper() + x[1:] if i == 0 else x for i, x in enumerate(u["notes"]))
                if u["mount"]:
                    r["mount"].append("Mount: " + next(m["name"] for m in INDEP["mounts"] if m["id"] == u["mount"]))
                if u["corider"]:
                    r["mount"].append("Corider: " + u["corider"])
                r["raw"], ids[kind, u["id"]] = u, r["id"]
                if kind != "mounts":
                    names = [types[i] for i in u["types"]]
                    r["where"] = "Population: " + (", ".join(f'<a href="#type-{t["nr"]}">{esc(t["name"], False)} ({t["nr"]})</a>' for t in names) if len(names) < 7
                                                   else f'<a href="#population-types">{len(names)} types</a>')
                rows.append(r)
            n["tables"].append(dict(title=title, rows=rows))
        n["ids"] = ids

    def independents_page(self, write):
        n, f = self.indep, self.indep["file"]
        top = self.sec(n["title"], 1, f, 243)
        n["text"] = ("Units and commanders you can recruit in provinces taken from independents, such as Woodsmen, Hoburgs, Amazons and Tritons. Not in the manual.")
        h = lambda s: self.B.heading(s, src=False)
        out = [h(top), "<p>What you can recruit in a province you took from independents, whatever your nation. It depends on the province’s population type.</p>",
               '<p class="note">None of this is in the manual. Who belongs to which population type was read from the installed game on 2026-12-28; names of the types are from the '
               f'<a class="pdf" href="{self.B.PDF_REL}dom6mapman.pdf#page=7">Map Making Manual</a>. Costs and stats are worked out from the community Dom6 Inspector’s data, by rules checked against '
               "the manual’s own units. Protection can be 1 off for creatures with natural armor. Rec (recruitment points) is shown only when the manual gives it for the same unit. "
               "Magic sites and events can offer other units, which are not listed here.</p>"]
        ts = self.sec("Population types", 2, f, 243, top)
        link = lambda kind, i: next(f'<a href="#{r["id"]}">{esc(r["cells"][0], False)}</a>' for t in n["tables"] for r in t["rows"] if t["title"].lower() == kind and r["raw"]["id"] == i)
        out.append(h(ts) + '<div class="tw"><table class="ref"><thead><tr><th>No.</th><th>Population</th><th>Units</th><th>Commanders</th></tr></thead><tbody>')
        for t in INDEP["types"]:
            out.append(f'<tr id="type-{t["nr"]}"><td>{t["nr"]}</td><td><b>{esc(t["name"], False)}</b></td>' + "".join(
                f'<td>{", ".join(link(k, i) for i in t[k]) or "none"}</td>' for k in ("units", "commanders")) + "</tr>")
        out.append("</tbody></table></div>")
        mounts = {r["cells"][0]: r["id"] for r in reversed(n["tables"][2]["rows"])}
        out.append('<p class="legend">Stats: ' + ", ".join(f'<a class="k" data-k="{m}" href="{u}">{a}</a>' for a, m, u in LEGEND) + '. <a href="compare-units.html">Compare all units</a></p>' + self.scale())
        for t in n["tables"]:
            t["sec"] = self.sec(t["title"], 2, f, 243, top)
            out += [h(t["sec"]), self.unit_table(t, n, mounts)]
        write(f, n["title"], "".join(out))

    def compare_page(self, write):
        s = self.sec("Compare All Units", 1, "compare-units.html", 243)
        rows = []
        for n in self.nations + [self.indep]:
            for t in n["tables"]:
                if "mount" in t["title"].lower():
                    continue
                cmd = "commander" in t["title"].lower()
                for r in t["rows"]:
                    x = " ".join([r["cells"][0], n["title"], r["note"], ", ".join(r["abilities"] + [r["weapons"]] + r["mount"])]).lower()
                    rows.append(f'<tr data-a="{n["age"]}" data-t="{"c" if cmd else "u"}" data-x="{esc(x)}"><td class="spr">{self.sprite("|".join([n["title"], *r["cells"][:2], r["units"][0]["stats"]]), 40)}</td><td><a href="{n["file"]}#{r["id"]}">{esc(r["cells"][0], False)}</a></td>'
                                f'<td><a href="{n["file"]}">{esc(n["name"], False)}</a></td><td>{("Any", "EA", "MA", "LA")[n["age"]]}</td><td>{"Cmdr" if cmd else "Unit"}</td>{self.cells(r, n, True)}</tr>')
        opt = lambda xs: "".join(f'<option value="{v}">{k}</option>' for v, k in xs)
        write(s["file"], s["title"], self.B.heading(s, src=False)
              + '<p>Every recruitable commander and unit in the manual, plus the <a href="independents.html">independent units</a>, which it leaves out. Click a column to sort. Costs and stats of the nations’ units are the manual’s; patches may have changed some. Sizes are from the community <a href="https://github.com/larzm42/dom6inspector">Dom6 Inspector</a>, as the manual doesn’t list them.</p>'
              + '<div class="filters"><input id="uf" type="search" placeholder="Unit, nation, ability or weapon" aria-label="Filter units" autocomplete="off">'
              + f'<select id="ua" aria-label="Age">{opt([("", "All ages")] + list(AGES.items()))}</select>'
              + f'<select id="ut" aria-label="Type">{opt([("", "Commanders and units"), ("c", "Commanders"), ("u", "Units")])}</select><span id="uc" role="status">{len(rows)} shown</span></div>'
              + self.scale() + '<div class="tw heat"><table class="ref units all" id="all">'
              + self.unit_head('<th class="no"></th><th>Name</th><th>Nation</th><th>Age</th><th>Type</th>', True) + "<tbody>" + "".join(rows) + "</tbody></table></div>")

    def pretenders_page(self, write):
        from sprites import norm
        f = "pretenders.html"
        s = self.sec("Compare Pretenders", 1, f, 243)
        ours = {(norm(n["name"]), n["age"]): n for n in self.nations}
        nations = {}  # Inspector's number -> name, age, page
        for i, (key, age, name) in GODS["nations"].items():
            n = ours.pop((key, age), None)
            nations[i] = (n["name"], age, n["file"]) if n else (name, age, updates.W + "#new-zemaitia" if name == "Zemaitia" else self.B.fail(f"pretenders of unknown nation {name}, age {age}"))
        if ours:
            self.B.fail(f"nations without pretenders: {list(ours)}")
        order = sorted(nations, key=lambda i: (nations[i][1], unicodedata.normalize("NFKD", nations[i][0])))
        full, short = {a: m for a, m, _ in LEGEND}, ("", "EA", "MA", "LA")
        rows, self.god_rows = [], []
        for g in GODS["pretenders"]:
            i, mine = self.uid(f, self.B.slug(g["name"])), [n for n in order if n in g["nations"]]
            SPRITES[f"pretender|{g['id']}"] = g["sprite"]
            cells = f'<td class="n">{"" if g["cost"] is None else g["cost"]}</td><td class="n">{g["dom"]}</td><td class="n">{g["path"]}</td><td class="n">{self.weapons.size(g["id"])}</td>' + "".join(
                f'<td class="{"e" if k == "Enc" else "h"}{self.heat(k, g["stats"][k])}" data-l="{k}">{g["stats"][k]}</td>' for k in STATS)
            d = ["; ".join(x[0].upper() + x[1:] for x in g["notes"])] if g["notes"] else []
            d.append(", ".join(self.key(p) for p in g["abilities"]))
            if g["weapons"]:
                d.append(f'<b>Weapons:</b> {self.weapons.html(g["weapons"], g["id"], esc, self.B.slug)}')
            links = ", ".join(f'<a href="{nations[n][2]}">{esc(nations[n][0], False)}</a> {short[nations[n][1]]}' + (f' (−{g["cheap"][n]} points)' if n in g["cheap"] else "") for n in mine)
            who = f"{len(mine)} nations" if len(mine) > 1 else "1 nation"
            who = f"<details><summary>{who}</summary>{links}</details>" if len(mine) > 4 else f"<b>Nations:</b> {links}"
            x = " ".join([g["name"], *g["notes"], ", ".join(g["abilities"]), g["weapons"]]).lower()
            rows.append(f'<tr id="{i}" data-a="{" ".join(str(a) for a in sorted({nations[n][1] for n in mine}))}" data-t="{" ".join(mine)}" data-x="{esc(x)}"><td class="spr" rowspan="2">{self.sprite(f"pretender|{g['id']}")}</td>'
                        f'<td><b>{esc(g["name"], False)}</b></td>{cells}<td data-l="Mag">{self.path(g["magic"])}</td></tr>'
                        f'<tr class="u"><td colspan="{6 + len(STATS)}"><div>{" <i>·</i> ".join(d)}<br>{who}</div></td></tr>')
            self.god_rows.append([g["name"], "Pretender", f"{f}#{i}", (f"Cost {g['cost']} points, " if g["cost"] is not None else "") + f"Dominion {g['dom']}, new path {g['path']} points, Size {self.weapons.size(g['id'])}" + (f", Mag: {g['magic']}" if g["magic"] else "") + ", " + ", ".join(
                [f"{k} {v}" for k, v in g["stats"].items()] + g["abilities"]) + (f", Wpn: {g['weapons']}" if g["weapons"] else ""), 2])
        ages = "".join(f'<option value="{a}">{name}</option>' for a, name in AGES.items())
        pick = "".join(f'<optgroup label="{name}">' + "".join(f'<option value="{i}">{esc(nations[i][0])} ({short[a]})</option>' for i in order if nations[i][1] == a) + "</optgroup>" for a, name in AGES.items())
        write(f, s["title"], self.B.heading(s, src=False)
              + '<p>Every pretender chassis and the nations that can pick it. Click a column to sort. The rules are in <a href="the-pretender.html">The Pretender</a>.</p>'
              + '<p class="note">Not from the manual: from the community <a href="https://github.com/larzm42/dom6inspector">Dom6 Inspector</a>, read 2026-12-30, when its unit data was for patch 6.37. Cost is in design points and only shown where the data has a fixed one; the game works out the rest, so check those there. '
              + '“−20 points” marks nations that get it cheaper. Stats are before bonuses from magic levels, and map move and protection are worked out, so they can be slightly off.</p>'
              + '<div class="filters"><input id="uf" type="search" placeholder="Pretender, ability or weapon" aria-label="Filter pretenders" autocomplete="off">'
              + f'<select id="ua" aria-label="Age"><option value="">All ages</option>{ages}</select><select id="ut" aria-label="Nation"><option value="">All nations</option>{pick}</select>'
              + f'<span id="uc" role="status">{len(rows)} shown</span></div>' + self.scale()
              + '<div class="tw heat"><table class="ref units" id="all"><thead><tr><th class="no"></th><th>Name</th><th class="n" title="Design points for the chassis, where known">Cost</th><th class="n" title="Starting dominion strength">Dom</th><th class="n" title="Design points for a new magic path">Path</th><th class="n" title="' + full["Size"] + '">Size</th>'
              + "".join(f'<th class="n" title="{full[k]}">{icon(k)}<br>{k}</th>' for k in STATS) + '<th title="Starting magic paths">Magic</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")

    def weapons_page(self, write):
        s = self.sec("Weapons", 1, "weapons.html", 243)
        body, self.weapon_rows = self.weapons.page(esc)
        write(s["file"], s["title"], self.B.heading(s, src=False) + body)

    # ------------------------------------------------------------ tables
    def spell_table(self, t, L):
        cols, nation = t["cols"], t.get("nation")
        n = len(cols)
        out = ['<div class="tw pin"><table class="ref"><thead><tr>' + "".join(
            f'<th title="{RC.COLUMNS[c]}">{c}</th>' if c in RC.COLUMNS else f"<th>{c}</th>" for c in cols) + "</tr></thead><tbody>"]
        for r in t["rows"]:
            e = r["entry"]
            tds = []
            for c, v in zip(cols, r["cells"]):
                if c == "Path":
                    v = self.path(v)
                elif c in ("Special", "Special properties"):
                    v = ", ".join(self.key(p, nation) for p in re.split(r", ", v)) if v else ""
                elif c in ("Name", "Spell Name", "Ritual Name"):
                    v = f"<b>{esc(v, False)}</b>"
                elif c == "Cost" and v.isdigit() and r["cells"][cols.index("Path")][:1] in "FAWESDNGB":
                    v += " " + icon("g" + r["cells"][cols.index("Path")][0], "gems" if r["cells"][cols.index("Path")][0] != "B" else "blood slaves")
                else:
                    v = esc(v, False)
                tds.append(f"<td>{v}</td>")
            out.append(f'<tr id="{e["id"]}">{"".join(tds)}</tr>')
            for u in r["units"]:
                out.append(f'<tr class="u"><td class="spr">{self.sprite(u["name"] + "|" + u["stats"])}</td><td>{esc(u["name"], False)}</td><td colspan="{n - 2}">{self.stats(u["stats"], SPRITES[u["name"] + "|" + u["stats"]][0], nation)}</td></tr>')
            if r["desc"] or r["effect"]:
                L.start(e)
                fx = f'<div class="fx">{L.link(r["effect"])}</div>' if r["effect"] else ""  # linked first: it has the rules
                out.append(f'<tr class="d"><td></td><td colspan="{n - 1}">{L.link(r["desc"])}{fx}</td></tr>')
            if any(e["game"].values()):
                L.start(e)
                g = e["game"]
                fx = f'<div class="fx">{L.link(g["effect"])}</div>' if g.get("effect") else ""
                pw = f'<div class="pw"><b>In plain words:</b> {esc(g["plain"], False)}</div>' if g.get("plain") else ""
                out.append(f'<tr class="d xref"><td></td><td colspan="{n - 1}">{L.link(g.get("desc", ""))}{fx}{pw}</td></tr>')
            if e["upd"]:
                out.append(updates.row(e["upd"], n))
        return "".join(out) + "</tbody></table></div>"

    def key_box(self, b):
        rows = "".join("<tr>" + "".join(f"<td>{esc(self.B.plain(c), False)}</td>" for c in r) + "</tr>" for h, r in b["grid"] if not h)
        head = "".join("<tr>" + "".join(f"<th>{esc(self.B.plain(c), False)}</th>" for c in r) + "</tr>" for h, r in b["grid"] if h)
        cap = b.get("caption") or "Key to abbreviations"
        extra = "" if b.get("caption") else ' class="xref"'
        op = " open" if b.get("caption") else ""
        return f'<details class="key"{op}><summary><span{extra}>{esc(cap)}</span></summary><div class="tw"><table><thead>{head}</thead><tbody>{rows}</tbody></table></div></details>'

    def heading(self, s, trail=""):
        return self.B.heading(s, trail)

    # ------------------------------------------------------------ pages
    def chapter_pages(self, L, write):
        self.parse_units()  # sets the colour scale
        for c in self.chapters:
            files = [c["file"]] + ([c["national_file"]] if c.get("national_file", c["file"]) != c["file"] else [])
            for f in files:
                out = []
                top = c["sec"]
                L.start(top)
                if f == c["file"]:
                    out.append(self.heading(top))
                    out += [self.B.render_block(b, L) for b in c["intro"]]
                    if c["title"] in updates.CHAPTERS:
                        out.append(updates.render(updates.CHAPTERS[c["title"]]))
                    out += [self.key_box(k) for k in c["key"]]
                    out.append(self.kids(top, c, f))
                else:
                    out.append(f'<p class="kids"><a href="{c["file"]}">← {esc(c["title"])}</a></p>')
                if any(r["units"] for t in c["tables"] if t["sec"]["file"] == f for r in t["rows"]):
                    out.append(self.scale())
                if c["title"] in gametext.NOTES:
                    out.append(f'<p class="note xref">{gametext.NOTES[c["title"]]}</p>')
                done = set()
                for t in c["tables"]:
                    s = t["sec"]
                    if s["file"] != f:
                        continue
                    for p in s["parents"][1:] + ([s] if s["level"] > 1 else []):
                        if p["id"] not in done:
                            done.add(p["id"])
                            cls = ' class="retitled"' if "National" in "".join(p["path"]) or c["title"] == "Magic Items" else ""
                            out.append(f"<div{cls}>{self.heading(p)}</div>")
                            if p["title"].startswith("National"):
                                out.append(self.nation_jump(c))
                    if t.get("nation"):
                        out.append(f'<p class="xref"><a href="{t["nation"]["file"]}">{esc(t["nation"]["title"])}</a></p>')
                    out.append(self.boosters(t) if c["title"] == "Path Boosters" else self.spell_table(t, L))
                write(f, c["title"] + (" – National" if f != c["file"] else ""), "".join(out))

    def kids(self, top, c, f):
        k = [s for s in self.secs if s["level"] == 2 and s["parents"][-1] is top]
        return "" if len(k) < 2 else '<p class="kids"><b>In this chapter:</b> ' + " · ".join(f'<a href="{s["url"]}">{esc(s["title"])}</a>' for s in k) + "</p>"

    def nation_jump(self, c):
        out = []
        for a in AGES:
            k = [t for t in c["tables"] if t.get("nation") and t["nation"]["age"] == a]
            if k:
                out.append(f'<p class="kids"><b>{AGES[a]}:</b> ' + " · ".join(f'<a href="{t["sec"]["url"]}">{esc(t["nation"]["name"])}</a>' for t in k) + "</p>")
        return "".join(out)

    def boosters(self, t):
        caps = ["Path Boosting Magic Items", "Path Boosting Magic Artifacts"]
        cap = f"<caption>{caps[self.chapters[1]['tables'].index(t)]}</caption>"
        out = [f'<div class="tw"><table class="ref">{cap}<thead><tr>' + "".join(f'<th title="{RC.COLUMNS.get(c, c)}">{c}</th>' for c in t["cols"]) + "</tr></thead><tbody>"]
        for r in t["rows"]:
            tds = []
            for c, v in zip(t["cols"], r["cells"]):
                if c == "Name":
                    e = self.names.get(v)
                    v = f'<a href="{e["url"]}">{esc(v, False)}</a>' if e else esc(v, False)
                elif c == "Requires":
                    v = self.path(v)
                tds.append(f"<td>{v}</td>")
            out.append("<tr>" + "".join(tds) + "</tr>")
        return "".join(out) + "</tbody></table></div>"

    def nation_pages(self, L, write, origins):
        for i, n in enumerate(self.nations):
            f = n["file"]
            s = n["sec"] = self.sec(n["title"], 1, f, n["page"])
            L.start(s)
            out = [self.heading(s, AGES[n["age"]])]
            out.append(f'<img class="flag" src="assets/img/{n["flag"]}" width="96" height="96" alt="Flag of {esc(n["name"])}">')
            out += [self.B.render_block(b, L, lore=True) for b in n["intro"]]
            see = []
            if origins.get(n["name"]):
                o = origins[n["name"]]
                see.append(f'<a href="{o["url"]}">History: {esc(o["title"])}</a>')
            see += [f'<a href="{m["file"]}">{esc(m["title"])} ({AGES[m["age"]]})</a>' for m in self.by_nation[n["name"]] if m is not n]
            if see:
                out.append('<p class="kids xref"><b>See also:</b> ' + " · ".join(see) + "</p>")
            out.append('<div class="box"><dl class="facts">' + "".join(f"<dt>{esc(k)}:</dt><dd>{L.link(v)}</dd>" if k else f"<dd>{L.link(v)}</dd>" for k, v in n["facts"]) + "</dl></div>")
            if (n["name"], n["age"]) in updates.NATIONS:
                out.append(updates.render(updates.NATIONS[n["name"], n["age"]]))
            n["units"] = []
            for t in n["tables"]:
                short = t["title"].split(", ")[-1]
                ts = self.sec(short[0].upper() + short[1:], 2, f, t["page"], s)
                t["sec"] = ts
                for r in t["rows"]:
                    r["id"] = self.uid(f, self.B.slug(r["cells"][0]))
                    n["units"].append((r, ts))
            mounts = {r["cells"][0]: r["id"] for t in n["tables"] if "mount" in t["title"] for r in t["rows"]}
            if n["tables"]:
                out.append('<p class="xref legend">Stats: ' + ", ".join(f'<a class="k" data-k="{m}" href="{u}">{a}</a>' for a, m, u in LEGEND) + '. <a href="compare-units.html">Compare all units</a></p>' + self.scale())
            for t in n["tables"]:
                out.append(f'<div class="retitled">{self.heading(t["sec"])}</div>')
                out.append(self.unit_table(t, n, mounts))
            if n["magic"]:
                ms = self.sec("National spells and rituals", 2, f, n["page"], s)
                out.append(f'<div class="xref">{self.B.heading(ms, src=False)}<div class="tw"><table class="ref"><thead><tr><th>Name</th><th>School</th><th>Path</th><th>Type</th><th>Summons</th></tr></thead><tbody>')
                for e in n["magic"]:
                    c = e["row"]["cells"]
                    out.append(f'<tr><td><a href="{e["url"]}">{esc(e["title"], False)}</a></td><td>{c[0]}</td><td>{self.path(c[2])}</td>'
                               f'<td>{KIND[e["kind"]]}</td><td>{esc(", ".join(u["name"] for u in e["row"]["units"]), False)}</td></tr>')
                out.append("</tbody></table></div></div>")
            pn = [f'<a href="{self.nations[i-1]["file"]}">← {esc(self.nations[i-1]["name"])}</a>' if i else "", "<span></span>",
                  f'<a href="{self.nations[i+1]["file"]}">{esc(self.nations[i+1]["name"])} →</a>' if i + 1 < len(self.nations) else ""]
            out.append(f'<div class="pn">{"".join(pn)}</div>')
            write(f, f"{n['title']} ({AGES[n['age']]})", "".join(out))
        self.independents()
        self.compare_page(write)
        self.independents_page(write)
        s = self.sec("Nation Index", 1, "nations.html", 241)
        hist = lambda n, t: f'<a class="hist" href="{origins[n]["url"]}">{t}</a>' if n in origins else ""
        out = [self.heading(s), f'<p>Each nation links to its units, spells and magic. <a href="#by-name">Nations by name</a> lists every age of a nation side by side. <a href="compare-units.html">Compare all units</a> puts every nation’s units in one table. <a href="independents.html">Independent units</a> lists what you can recruit in provinces you conquer.</p>'
                                f'<p>Not in the manual: <a href="{updates.W}#new-zemaitia">Zemaitia (Late Age)</a>, added in patch 6.30.</p>']
        for a, name in AGES.items():
            h = self.sec(name + "s", 2, "nations.html", 241 if a < 3 else 242, s)
            out.append(self.heading(h) + '<ul class="flags">')
            out += [f'<li><a href="{n["file"]}"><img loading="lazy" src="assets/img/{n["flag"]}" width="40" height="40" alt="">'
                    f'<span><b>{esc(n["name"])}</b>, {esc(n["epithet"])}</span></a>{hist(n["name"], "History")}</li>' for n in self.nations if n["age"] == a]
            out.append("</ul>")
        out.append(self.B.heading(self.sec("Nations by name", 2, "nations.html", 241, s, "by-name"), src=False))
        out.append('<div class="tw"><table class="ref byname"><thead><tr><th>Nation</th>' + "".join(f"<th>{a}</th>" for a in AGES.values()) + "<th>History</th></tr></thead><tbody>")
        plain = lambda k: unicodedata.normalize("NFKD", k).lower()
        for k in sorted(self.by_nation, key=plain):
            ages = {n["age"]: f'<a href="{n["file"]}">{esc(n["epithet"])}</a>' for n in self.by_nation[k]}
            out.append(f'<tr id="{self.B.slug(k)}"><td><b>{esc(k)}</b></td>' + "".join(f"<td>{ages.get(a, '')}</td>" for a in AGES)
                       + f'<td>{hist(k, "History")}</td></tr>')
        out.append("</tbody></table></div>")
        write("nations.html", "Nation Index", "".join(out))

    def launch_page(self, L, write):
        f, B = "launch-options.html", self.B
        top = self.sec("Launch Options", 1, f, 430)
        out, sub = [self.heading(top)], None
        from extract import to_blocks
        out.append(updates.render(updates.RULES["Launch Options"]))
        out += [B.render_block(b, L) for b in to_blocks([l for l in self.launch if not l["box"]], [(1, "Launch Options", 430)])[1:]]
        rows = []

        def flush():
            if rows:
                out.append('<div class="tw"><table class="ref opts"><thead class="xref"><tr><th>Option</th><th>What it does</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")
                rows.clear()
        texts = []
        for l in (l for l in self.launch if l["box"]):
            m = re.fullmatch(r"\s*\*{3,}\s*(.*?)\s*\*{3,}\s*", l["text"])
            if m:
                flush()
                out.append(self.heading(self.sec(m.group(1), 2, f, l["page"], top)))
                continue
            m = re.fullmatch(r"\s*((?:-\w+\s+)?(?:--\w+)?(?: ?(?:[A-Z]{1,3}\b))*)\s+(.*)", l["text"])
            if not m or not m.group(1).strip():
                B.fail(f"p{l['page']}: launch option not understood: {l['text']!r}")
            opt = re.sub(r"\s+", " ", m.group(1)).strip()
            rows.append(f"<tr><td><code>{esc(opt)}</code></td><td>{esc(m.group(2), False)}</td></tr>")
            texts.append(f"{opt} {m.group(2)}")
        flush()
        self.launch_text = ". ".join(texts)
        write(f, "Launch Options", "".join(out))

    # ------------------------------------------------------------ index data
    def index_rows(self):
        """[title, trail, url, text, kind] for the search box and previews."""
        rows = []
        for s in self.secs:
            text = {"launch-options.html": self.launch_text if s["level"] == 1 else ""}.get(s["file"], "")
            if s["file"] == "compare-units.html":
                text = "Every recruitable commander and unit of all nations, and the independents, in one sortable table."
            if s["file"] == "weapons.html":
                text = "Damage, attack, defence, length, range and effects of every weapon used by a unit, in one sortable table. Not in the manual."
            if s["file"] == "pretenders.html":
                text = "Every pretender chassis in one sortable table: dominion strength, new path cost, magic, stats and which nations can pick it. Not in the manual."
            if s["file"] == self.indep["file"] and s["level"] == 1:
                text = self.indep["text"]
            if s["level"] == 1 and not text:
                n = next((n for n in self.nations if n["file"] == s["file"]), None)
                c = next((c for c in self.chapters if c["file"] == s["file"]), None)
                if n:
                    text = " ".join(f"{k}: {v}." for k, v in n["facts"]) + " " + " ".join(self.B.block_text(b) for b in n["intro"])
                    if (n["name"], n["age"]) in updates.NATIONS:
                        text += updates.text(updates.NATIONS[n["name"], n["age"]])
                elif c:
                    text = " ".join(self.B.block_text(b) for b in c["intro"])
            n = next((n for n in self.nations if n["file"] == s["file"]), None)
            trail = AGES[n["age"]] if n and s["level"] == 1 else " › ".join(s["path"][:-1])
            if s["level"] == 1 or s["file"].startswith("nation-") is False:
                rows.append([s["title"], trail, s["url"], text, 0])
        rows += [[e["title"], " › ".join(e["path"][:-1]), e["url"], e["text"], 1] for e in self.entries]
        for n in self.nations:
            for r, ts in n["units"]:
                rows.append([r["cells"][0], f"{n['name']} ({AGES[n['age']]}) › {ts['title']}", f"{n['file']}#{r['id']}",
                             ". ".join([r["cells"][1]] * bool(r["cells"][1]) + [f"Size {self.weapons.size(self.unit_id(r, n))}"] + [u["stats"] for u in r["units"]]), 2])
        names = {t["nr"]: t["name"] for t in INDEP["types"]}
        for t in self.indep["tables"]:
            for r in t["rows"]:
                u = r["raw"]
                text = [", ".join(f"{k} {v}" for k, v in zip(COSTS, r["cost"]) if v)] * bool(r["cost"][0])
                text.append(", ".join([f"Size {self.weapons.size(u['id'])}"] + [f"{k} {v}" for k, v in r["stats"]] + r["abilities"] + ([f"Mag: {r['magic']}"] if r["magic"] else []) + [f"Wpn: {r['weapons']}"] + r["mount"]))
                if "types" in u:
                    text.append("Population: " + ("; ".join(names[i] for i in u["types"]) if len(u["types"]) < 7 else f"{len(u['types'])} types"))
                rows.append([r["cells"][0], f"Independent › {t['title']}", f"{self.indep['file']}#{r['id']}", ". ".join(text), 2])
        return rows + self.god_rows + self.weapon_rows


KIND = {"Battlefield Spells": "Battle spell", "Summoning Rituals": "Summoning ritual", "Global Enchantments": "Global enchantment", "Other Rituals": "Ritual"}
COSTS = ["Gold", "Res", "Rec"]
STATS = ["HP", "Prot", "MR", "Mor", "Str", "Att", "Def", "Prec", "Enc", "CS", "MM"]
LEGEND = [("Gold", "Gold cost", RC.U + "recruitment-costs"), ("Size", "Size, from the Dom6 Inspector, not the manual", RC.U + "size"), ("HP", "Hit points", RC.U + "hit-points"), ("Prot", "Protection", RC.U + "protection"), ("MR", "Magic resistance", RC.U + "magic-resistance"),
          ("Mor", "Morale", RC.U + "basic-attributes-morale"), ("Str", "Strength", RC.U + "strength"), ("Att", "Attack", RC.U + "attack"),
          ("Def", "Defence", RC.U + "defense"), ("Prec", "Precision", RC.U + "precision"), ("Enc", "Encumbrance", RC.U + "encumbrance"),
          ("CS", "Combat speed", RC.U + "combat-speed"), ("MM", "Map move", RC.U + "map-move"), ("Res", "Resource cost", RC.U + "recruitment-costs"),
          ("Rec", "Recruitment points", RC.U + "recruitment-costs"), ("Wpn", "Weapons", RC.C + "weapon-types")]
