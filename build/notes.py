"""Wiki notes: short additions from illwiki.com, shown in marked boxes.

The manual's own text is never changed. To add a note, add an entry here:
section name (as in config.py) -> (HTML, wiki page). Read on 2026-12-28.
CALCS holds our own calculations, marked as such.
"""
import json
from pathlib import Path

WIKI = "https://illwiki.com/"
BLESS = {n: (req, inc, eff) for n, req, inc, eff in json.loads((Path(__file__).parent / "wiki_bless.json").read_text("utf-8"))}
# manual name -> wiki name, where they differ
BLESS_ALIAS = {"Defense Skill": "Defence Skill", "Slow Weapons": "Slowing Weapons", "Strength of the Flesh": "Strength of the Blood"}


def table(head, rows):
    return ('<div class="tw"><table><thead><tr>' + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table></div>")


NOTES = {
    "General rules governing movement": (
        "<p><b>Mountain passes: the wiki disagrees.</b> The manual says they open only at Heat 1 or more on both sides. "
        "The wiki says they close only when either side is at Cold 1 or more, so neutral provinces would be passable. "
        "The game’s own help adds that units with mountain survival can cross even when it is cold. Check the move arrow in the game.</p>", "map-movement"),
    "The Map/Province Defense": (
        "<p><b>Cheaper levels.</b> When a nation has an affinity with a province’s people, each level costs 2 gold less (minimum 1). "
        "Green text on the defense screen marks these provinces.</p>"
        "<p><b>Who shows up.</b> Without a fort, levels 1–19 add local troops and level 20 onward also adds your nation’s troops. "
        "With a fort, all of them are your nation’s troops where possible.</p>"
        "<p><b>Bad events.</b> Higher levels stop some of them, but the wiki contradicts itself on which: it gives 4, 10 and 20 in one place, 6 and 11 in another.</p>",
        "game-mechanics/province-defence"),
    "The Map/Magic Sites": (
        "<p><b>How sites are placed</b> (from player testing, not official). Each province gets 8 rolls. The first roll’s chance is the game’s site frequency "
        "plus the terrain modifier below. Each later roll has 75% of the previous chance.</p>"
        + table(["Terrain", "Modifier"], [["Many sites", "+25"], ["Throne", "+20, added to other terrain"], ["Waste", "+20"], ["Cave", "+15"], ["Underwater highland", "+15"],
                                          ["Forest, mountains, kelp forest, deep sea", "+10"], ["Highland", "+5"], ["Plains, sea", "0"], ["Farm", "−20 (never below 5)"]])
        + "<p>Each site found is common (rarity 0) 75% of the time, rarity 1 22.5% and rarity 2 2.5%.</p>", "magic-sites"),
    "Province attributes/Population": (
        "<p><b>Growth also depends on terrain and crowding.</b> Monthly growth by terrain:</p>"
        + table(["Terrain", "Growth"], [["Farm", "+0.4%"], ["Cave forest, kelp forest", "+0.2%"], ["Plains", "0"],
                                        ["Forest, highlands, cave, drip cave, flooded cave, sea", "−0.2%"], ["Swamp, deep sea, gorge", "−0.4%"], ["Waste, crystal cave", "−0.6%"],
                                        ["Next to a river", "+0.2% more"], ["Next to mountains", "−0.1% more"]])
        + "<p>Each province size has an ideal population: 5,000 for small, 10,000 standard, 15,000 large and 25,000 for a capital. "
        "Growth drops 0.2% for every extra half of that amount above it, and rises the same way below it.</p>", "province-attributes"),
    "Melee combat/Repel": (
        "<p><b>The repel penalty stacks.</b> It is the same counter as harassment: each successful repel adds 1, and so does each incoming strike. "
        "Each point gives −1 to both defence and later repel rolls, and the counter shrinks over time. The manual gives −2 for repelling instead.</p>", "repel"),
    "Horror Marking": (
        "<p><b>Horror marks</b> fade by 10% per turn (rounded up) while the unit is dead, but one always remains. Mindless units can’t be marked.</p>", "horror-mark"),
    "Orders/Blood Hunt": (
        "<p><b>Population lost</b> per successful hunt is 10 × ((slaves found + 4) / 5, rounded down).</p>", "blood-hunting"),
    "Using magic gems in combat": (
        "<p>A mage can use any friendly blood slave within 8 squares, not only the ones they carry. "
        "Using gems can raise a mage’s level by only one for the purpose of casting a spell; any more only reduce fatigue. "
        "A mage can’t spend more gems in a turn than their current level in that path.</p>", "combat-magic"),
    "Types of spells/Battle Magic/Interrupts": (
        "<p>The moment a spell takes effect varies: half the casting time, plus or minus up to 15% of a round (from player testing). "
        "Spells timed to follow another mage’s spell can therefore go off too early.</p>", "combat-magic"),
    "The Awakening": (
        "<p><b>Timing</b> (from player testing). Each turn the game rolls a die and the pretender wakes if the result is lower than the turn number. "
        "The roll is 9 + d4 when dormant and 27 + d20 when imprisoned. For disciples it is 4 + d4 and 13 + d20. All of these dice are open-ended.</p>", "pretenders"),
}


def deviation(dist, prec):
    """Squares a missile can deviate, by the manual's two formulas (p. 65)."""
    prec = prec + max(0, prec - 10)  # above 10 counts double
    if dist <= prec / 2 - 2:
        return "none"
    return f"{int(dist * 1.25 / prec * 10 + .5) / 10:.1f}"


# Our own explanations and calculations, from neither the manual nor the wiki:
# section name -> (title, HTML)
CALCS = {
    "Missile combat": (
        "Range and deviation",
        "<p><b>Range and deviation are separate.</b> A weapon’s range is only how far it can shoot. Precision/2 – 2 is how close the target must be "
        "for the shot not to deviate, which is far shorter: 3 squares at Precision 10. So nearly all shots within range deviate, "
        "and by more the farther away the target is. The distance that counts is the one to the target, not the weapon’s maximum range.</p>"
        "<p>Deviation in squares, calculated from the manual’s formulas:</p>"
        + table(["Distance to target", "Precision 8", "Precision 10", "Precision 12 (counts as 14)"],
                [[label] + [deviation(d, p) for p in (8, 10, 12)] for d, label in (
                    (2, "2"), (3, "3"), (5, "5"), (10, "10"), (20, "20"), (30, "30 (Sling maximum)"), (35, "35 (Short Bow maximum)"),
                    (40, "40 (Crossbow maximum)"), (45, "45 (Long Bow maximum)"))])
        + "<p>We read these as roughly the outer limit, since the manual says most shots land nearer the middle of the spread. "
        "Maximum ranges are from the <a href=\"https://github.com/larzm42/dom6inspector\">Dom6 Inspector</a>, which also shows a missile weapon’s attack bonus "
        "as precision (Crossbow +2, Sling and Javelin −2). Adding that bonus to the unit’s Precision before using the table is our assumption. None of this was tested in the game.</p>"),
}


def bless_note(terms):
    """Compare the manual's bless table with the wiki's; return note + previews."""
    rows, diffs, used = [], [], set()
    for t in terms:
        name = t["title"].split(" (")[0].replace("’", "'")
        w = BLESS_ALIAS.get(name, name)
        if w not in BLESS:
            raise SystemExit(f"BUILD ERROR: no wiki entry for bless {name!r}")
        used.add(w)
        req, inc, eff = BLESS[w]
        man = t["text"].split("Requires ")[1].split(".")[0]
        differs = man.replace("’", "'") != req
        if differs:
            diffs.append((name, man, req))
        t["text"] += f" Wiki: {eff}" + (f" (wiki says it requires {req})" if differs else "")
        rows.append([f'<a href="#{t["id"]}">{name}</a>', f"<b>{req}</b> (manual: {man})" if differs else req, eff])
    if set(BLESS) - used:
        raise SystemExit(f"BUILD ERROR: wiki blesses not in manual: {set(BLESS) - used}")
    body = (f"<p><b>The wiki lists different costs for {len(diffs)} blesses.</b> " + "; ".join(f"{n}: {r} (manual: {m})" for n, m, r in diffs)
            + '. It also gives Heroism as +35% XP, not +50%. The <a href="' + WIKI + 'patchnotes">patch notes</a> confirm Heroism (6.08) and say Fear and Dread became '
            "more expensive (6.23). The wiki still lists Dread at the manual’s cost, so check the pretender design screen for current costs.</p>"
            "<details><summary>What every bless does, with values</summary>" + table(["Bless", "Requires", "Effect"], rows) + "</details>")
    return body, "bless", diffs


def render(html, page):
    return f'<aside class="wiki"><h5>Wiki note <a href="{WIKI}{page}">illwiki.com/{page}</a></h5>{html}</aside>'


def render_calc(title, html):
    return f'<aside class="wiki"><h5>{title} (custom calculation, not in the manual)</h5>{html}</aside>'
