# Dominions 6 manual, hyperlinked

Open `index.html` in a browser. No server needed.

Rebuild after replacing `docs/manuals/dom6manual.pdf`:

    cd site/build
    python3 build.py    # needs pdfplumber and Pillow
    python3 check.py    # verifies links and that no manual text was lost

Page numbers (FIRST/LAST in `build.py`, and the keys in `config.py`) follow the
449-page PDF, so review them if a new edition shifts pages.

- `build/config.py`: link phrases, picture placement and captions, page-reference fixes
- `build/extract.py`: PDF to structured blocks
- `build/reference.py`, `build/refbuild.py`: items, spells, rituals and nations (stops if they don't match the manual's printed index)
- Nation names link to the nation page for the age the text means, or to the "Nations by name" table in `nations.html` if it does not say (`nation_url` in `build/build.py`)
- Unit charts: `parse_units` in `build/refbuild.py` splits each stat line into columns and sets the colours (share of all recruitable units with a lower value). `compare-units.html` puts every unit in one table.
- `build/sprites.py`, `build/sprites.json`: icons cut from the installed game, unit sprites and unit numbers from the community Dom6 Inspector (fetched 2026-12-28). `python3 sprites.py` fetches them again; only needed after a new manual or game version. The script lists units whose exact version is unclear.
- `build/independents.py`, `build/independents.json`: the Independent units page, which is not from the manual. Population types come from the installed game, stats and sprites from the Dom6 Inspector (both read 2026-12-28). Run `python3 independents.py` again after a game update, and after `sprites.py`; add `-v` to list where its rules differ from the manual
- `build/weapons.py`, `build/weapons.json`: weapon stats, for the Weapons page and the previews when you hover over a weapon; weapon lengths, also in the table under Repel; and unit sizes, for the Size column. Not from the manual: from the Dom6 Inspector (read 2026-12-30). It lists effects nobody has decoded, which the page leaves out. Run `python3 weapons.py` again after a game update
- `build/pretenders.py`, `build/pretenders.json`: the Compare pretenders page, which is not from the manual. From the Dom6 Inspector (read 2026-12-30), which has design point costs for only some of them. Run `python3 pretenders.py` again after a game update, and after `sprites.py`
- `build/refconfig.py`: what each table abbreviation means and links to
- `build/notes.py`, `build/wiki_bless.json`: the "Wiki note" boxes, taken from illwiki.com on 2026-12-28; and the "custom calculation" boxes (`CALCS`), which are our own
- `build/gametext.py`, `build/gametext.json`: descriptions and exact effects of spells, from the installed game (read 2026-12-31), shown where the manual has none; which units each battle spell affects and the limits on morale changes (read 2027-01-01); and the "In plain words" lines, which are our own reading of the stats. Run `python3 gametext.py` again after a game update
- `build/updates.py`, `build/patches.json`: the "Changed since the manual" boxes and the What's new page, from Illwinter's Steam patch notes 6.01-6.40 and the installed game's help text (read 2026-12-28)
- `build/build.py`: blocks to HTML (overwrites the `.html` files and `assets/data.js`)
- `assets/style.css`, `assets/app.js`: look and behavior; edit directly

Contains Illwinter's copyrighted text and art. For personal use.
