"""What changed in the game after the manual was written.

Sources: Illwinter's patch notes on Steam (6.01-6.40, read 2026-12-28; links in
patches.json) and the help text inside the installed game, marked GAME.
The manual's own text is never changed. Bug fixes, AI and modding changes are left out.

RULES: section or term name (as in config.py) -> [(patch, HTML)]
MAGIC: spell or item name -> [(patch, HTML)], shown under every copy of it
NATIONS: (name, age) -> [(patch, HTML)]
"""
import html
import json
import re
from pathlib import Path

PATCHES = json.loads((Path(__file__).parent / "patches.json").read_text("utf-8"))
GAME = "in-game text"
LATEST = list(PATCHES)[-1]
W = "whats-new.html"

RULES = {
    "The Interface/Throne settings": [
        ("6.27", "The maximum number of thrones is now 30 of level 1, 20 of level 2 and 10 of level 3."),
        ("6.24, 6.27, 6.35", "Eleven thrones were added: three, then seven, then The Throne of Violence.")],
    "Disciple games": [("6.34", "A disciple game can now have up to 20 teams (was 15).")],
    "The Map/Province Defense": [("6.36", "Right-click to raise or lower province defense by 10.")],
    "Province attributes/Population": [("6.23", "Caves, except cave forests, have 20% less population. Cave systems have more ordinary caves and fewer special ones.")],
    "Province attributes/Income": [("6.30", "Income can no longer be traced through impassable borders.")],
    "Bless Effects": [
        ("6.08", "Heroism gives +35% XP, not +50%. Fear and Dread no longer stack with each other."),
        ("6.23", "Fear and Dread cost more than the manual says; the notes don’t give the new costs. Friendly units are now immune to Unholy Weapons. "
                 "Vampiric Weapons now drains a little even if the target was killed."),
        ("6.31", "A player can now have up to 59 bless effects (was 39).")],
    "Special abilities/Regeneration": [("6.31", "Regeneration now follows the exact percentage, with no more HP brackets. 11 HP is no longer much better than 10.")],
    "Special abilities/Fear": [("6.23", "Fear is weaker: it can lower morale by at most the value of the fear effect (or 10 at most).")],
    "General rules governing movement": [
        ("6.30", "Mounted commanders get +2 map move."),
        ("6.36", "A mount that can swim is now enough to cross rivers.")],
    "Special damage/Poison damage": [("6.30", "Poison now also lowers precision.")],
    "Combat/Clouds": [("6.27", "Mindless units are immune to sleep clouds, and undreaming units are now taken into account.")],
    "Combat/Weather": [("6.25", "Spells that affect the whole battlefield can no longer be cast indoors, except holy spells.")],
    "Multiple weapons": [("6.23", "Spellcasters no longer pay extra fatigue for carrying several weapons.")],
    "Long lasting battles and Twilight": [
        ("6.25", "Twilight now removes enchantments from mounts too."),
        ("6.30", "True sight and darkvision now cancel Twilight’s −2 precision.")],
    "Turn resolution sequence/Conscription": [("6.24", "Conscription now depends on the Order scale.")],
    "Become Prophet": [("6.30", "Gods and prophets never fail the morale roll to retreat.")],
    "Magic item treasury": [("6.27", "Press Ctrl+A in the treasury to sort magic items automatically.")],
    "Unit Inventories/Magic gem inventory": [("6.30", "Hover over a commander and press Alt plus a letter to give them a gem (Alt+F for fire). Alt+Backspace takes one away.")],
    "Launch Options": [
        (GAME, "The game lists these options, which the manual doesn’t have: <code>--nouwthrones</code> no thrones under water (6.29) · "
               "<code>--forcereqap X</code> change the ascension points needed in an ongoing game · <code>--forcecattrn X</code> change when the cataclysm starts in an ongoing game · "
               "<code>--warnend</code>, <code>--nowarnend</code>, <code>--alwayswarn</code> warnings on end turn · "
               "<code>--saferows X</code> rows left alone at the end when sorting items · <code>--caveblueprint XXX</code>, <code>--caveblueacc X</code> image to use for random caves, and how closely to follow it · "
               "<code>--dbgfile</code> debug output to log.txt."),
        (GAME, "<code>--indepstr</code> now goes from 0 to 20 (was 0 to 9), and <code>--enablemod</code> takes folder/file, such as <code>mymod/mymod.dm</code>.")],
}

NEW_LIST = f'<a href="{W}#new-spells-and-rituals">What’s new</a>'
CHAPTERS = {
    "Magic Items": [("6.25", f'New item: <a href="{W}#new-item">Pillar of Truths</a>.'), ("6.23", "Many artifacts became cheaper for certain nations; the notes don’t say which.")],
    "Battlefield Spells": [("6.23, 6.24", f"New spells: Featherweight Army and Army of Immaculate Mounts. See {NEW_LIST}.")],
    "Summoning Rituals": [("6.30–6.38", f"New rituals for moose, gnus, brine bulls, a Lauma, fay archers and unseelie fay. See {NEW_LIST}.")],
    "Other Rituals": [("6.30", f"New ritual: Awaken the Dreamwild. See {NEW_LIST}.")],
}

MAGIC = {
    # numbers and rules that differ from the manual
    "Carrion Fortress": [("6.23", "Costs 45, not 35.")],
    "Contact Sea Trolls": [("6.38", "Cheaper than shown here; the notes don’t give the new cost.")],
    "Summon Winter Wolves": [("6.38", "Cheaper than shown here; the notes don’t give the new cost.")],
    "Summon Shikome": [("6.38", "Summons 7, not 10.")],
    "Celestial Rainbow": [(GAME, "Gold: about 1000 each month, not 500.")],
    "Crumble": [(GAME, "Wall damage is 400, +50 for each extra Earth level (was 300, +25)."), ("6.31", "The damage is now non-magical.")],
    "Stygian Paths": [(GAME, "A stealthy unit’s chance of being attacked now depends on its stealth value, not a flat 20%.")],
    "Lost Land": [(GAME, "Besieged units can still flee, but with extra difficulty."), ("6.36", "The gift of water breathing ability can now protect against it.")],
    "Gifts from Heaven": [("6.24", "Casting time is now 125%.")],
    "Creeping Doom": [("6.31", "Can now be cast underwater.")],
    "True Sight": [("6.38", "Can now be cast underwater.")],
    "Gift of True Sight": [("6.38", "Can now be cast underwater.")],
    "Apostasy": [("6.24", "Shorter range, and it can’t target mounts.")],
    "Geas": [("6.24", "Can’t target mounts.")],
    "Invisibility": [("6.24", "No longer stacks with blur or displacement.")],
    "Displace Body": [("6.24", "No longer stacks with invisibility.")],
    "Gift of Displacement": [("6.24", "No longer stacks with invisibility.")],
    "Legion's Demise": [("6.23", "Works more slowly.")],
    "Fists of Iron": [("6.23", "Counts as an iron weapon.")],
    "Strength of Gaia": [("6.23", "Now gives spiritform beings strength as well as the magic boost.")],
    "Rain of Stones": [("6.23", "Shields now work against it.")],
    "Lacerating Winds": [("6.33", "Now deals slash/blunt damage.")],
    "Mirror Image": [("6.38", "Can no longer negate damage from a fire shield.")],
    "Summon Animals": [("6.24", "Brings more fitting animals when cast in caves.")],
    "Ritual of Rebirth": [("6.24", "No longer works on spiritform beings."), ("6.34", "Also removes most afflictions.")],
    "Vengeance of the Dead": [("6.24", "No longer affects units that never sleep.")],
    "Dreams of R'lyeh": [("6.24", "No longer affects units that never sleep."), ("6.30", "Sleep resistance now protects partially.")],
    "Lichcraft": [("6.27", "Now removes any Twiceborn enchantment.")],
    "Haunted Forest": [("6.27", "No longer affects plants. Dead commanders now rise as commander manikins.")],
    "Utterdark": [("6.27", "Has more shade attacks.")],
    "Arcane Decree": [("6.23", "Now prevents hostile globals even when there are free slots."), ("6.30", "Can completely block Astral Disruption.")],
    "Astral Disruption": [("6.30", "Arcane Decree can block it completely."), ("6.34", "Domes may protect against it.")],
    "Dome of Arcane Warding": [(GAME, "Blocks 50% of spells from outside, including friendly ones. The game doesn’t mention the horror protection given here.")],
    "Iron Walls": [("6.31", "Lasts at least 6 months.")],
    "Enchanted Walls": [("6.31", "Lasts at least 6 months.")],
    "Gale Gate": [("6.24", "The hurricanes are harder to control.")],
    "Sea of Ice": [("6.30", "No longer hinders use of the Nexus gate.")],
    "Perpetual Storm": [("6.36", "No longer raises move costs in caves or underwater.")],
    "Carrion Reanimation": [("6.34", "Creates as many commanders as needed.")],
    "Summon Fay Folk": [(GAME, "In a forest with Cold +1 or more, Unseelie Folk arrive instead.")],
    "Summon Fay Footfolk": [(GAME, "In a forest with Cold +1 or more, Unseelie Soldiers arrive instead.")],
    "Summon Fay Knights": [(GAME, "In a forest with Cold +1 or more, Unseelie Knights arrive instead.")],
    "Summon Fay Prince": [(GAME, "In a forest with Cold +1 or more, an Unseelie Prince arrives instead.")],
    "Armor of Twisting Thorns": [("6.21", "Can’t be used by inanimate or undead beings.")],
    "Igor Könhelm's Tome": [("6.30", "Now grants the corpse stitcher ability.")],
    "The Magic Lamp": [("6.24", "The jinn now has Glamour magic instead of Astral.")],
}

MARKATA = [("6.24", "Markatas cost 4 gold, not 5.")]
NATIONS = {
    ("Asphodel", 2): [("6.23", 'Free spawns from dominion come about 15% more slowly. <a href="other-rituals.html#carrion-fortress">Carrion Fortress</a> costs 45, not 35.')],
    ("Machaka", 1): [("6.24", "Lion Warriors cost more."), ("6.35", "New unit: Gnu Clan Cavalry. New summon: Herd of Gnus.")],
    ("Machaka", 2): [("6.35", "New summon: Herd of Gnus. Anansi and Sorcerers have +1 MR.")],
    ("Ind", 2): [("6.24", "Mustering heathens is more effective, and can now bring commanders and shamans.")],
    ("Kailasa", 1): MARKATA + [("6.24", "Holy troops are cheaper.")],
    ("Lanka", 1): MARKATA, ("Bandar Log", 2): MARKATA, ("Patala", 3): MARKATA,
    ("C'tis", 1): [("6.23", "C’tis got a new unit, C’tissian Medium Infantry. The notes don’t say in which age.")],
    ("C'tis", 2): [("6.23", "C’tis got a new unit, C’tissian Medium Infantry. The notes don’t say in which age.")],
    ("C'tis", 3): [("6.23", "Keeper of the Tombs is slow to recruit. C’tis also got a new unit, C’tissian Medium Infantry; the notes don’t say in which age.")],
    ("T'ien Ch'i", 2): [("6.24", "Conscription now depends on the Order scale.")],
    ("Andramania", 3): [("6.24", "Conscription now depends on the Order scale.")],
    ("Mekone", 1): [("6.24", "No longer gets Shield of Gleaming Gold cheaper.")],
    ("R'lyeh", 1): [("6.24", "Polypal Mothers can also cast the Aboleth-only rituals.")],
    ("Na'Ba", 2): [("6.27", "Hermit Sahirs have some fire resistance.")],
    ("Nidavangr", 2): [("6.32", "Has its own longdead units.")],
    ("Phaeacia", 2): [("6.33", "Some commanders have encumbrance 3 instead of 4.")],
    ("Ragha", 3): [("6.34", "Turan Shahs ride a sacred steed.")],
    ("Nazca", 2): [("6.34", "Mallquis can go underwater, but take damage every month.")],
    ("Muspelheim", 1): [("6.34", "Underwater forts no longer get giants in their defence.")],
}

UNSEELIE = "The unseelie are fay of the frozen forests, and resist cold."
# name, patch, kind, what the game's own text says
NEW_MAGIC = [
    ("Featherweight Army", "6.23", "Battle spell", "All soldiers on the battlefield can float a few inches above the ground."),
    ("Army of Immaculate Mounts", "6.24", "Battle spell", "All friendly animal mounts on the battlefield get +2 defense skill, +2 morale and +2 magic resistance."),
    ("Awaken the Dreamwild", "6.30", "Ritual", "Awakens strange magic in a forest: Magic scale +2, Order scale −2, and other rituals that summon Fay Folk bring 3 more."),
    ("Herd of Moose", "6.30", "Summoning ritual", "Summons a herd of moose."),
    ("Summon Lauma", "6.30", "Summoning ritual", "A ritual dance attracts a Lauma, a fay being of Zemaitia’s woodlands. Three or more Laumas dancing together make it rain."),
    ("Summon Fay Archers", "6.34", "Summoning ritual", "Summons archers wreathed in illusions. In a forest with Cold +1 or more, Unseelie Archers arrive instead."),
    ("Summon Unseelie Folk", "6.34", "Summoning ritual", "Summons a group of Unseelie Fay Folk, who are vulnerable to iron. Only in forests with Cold +1 or more."),
    ("Summon Unseelie Soldiers", "6.34", "Summoning ritual", "Summons warriors in crystal and ice armor that hardens in cold lands. " + UNSEELIE),
    ("Summon Unseelie Archers", "6.34", "Summoning ritual", "Summons archers in frost-covered vests that harden in cold lands. " + UNSEELIE),
    ("Summon Unseelie Knights", "6.34", "Summoning ritual", "Summons a few knights on fay horses. " + UNSEELIE),
    ("Summon Unseelie Prince", "6.34", "Summoning ritual", "Summons an Unseelie Prince, a mighty warrior and mage wreathed in icy winds and illusions."),
    ("Herd of Gnus", "6.35", "Summoning ritual", 'Summons a herd of gnus. For Machaka, <a href="nation-ea-machaka.html">Early</a> and <a href="nation-ma-machaka.html">Middle Age</a>.'),
    ("Summon Brine Bulls", "6.38", "Summoning ritual", "Summons several Brine Bulls, elementals of the raging sea. Only in an underwater province."),
]
ITEM = ("Pillar of Truths", "6.25", "Magic item", "While the pillar is present, all units on the battlefield see through illusions and withstand magic better. "
        "Swung in battle, it paralyzes enemies.")
ABILITIES = [
    ("Praise", "6.25", "Ability", "Held by angel-like beings. In friendly dominion, the unit may raise dominion by 1 per month. The chance is 10% times the ability’s value, "
     "and dominion is never raised above that value."),
    ("Fay Royalty", "6.30", "Ability", "Extra Fay Folk arrive when this unit casts Summon Fay Folk."),
]
PRETENDERS = [
    ("Great Moose", "6.30", "New pretender", "A primal beast once worshiped as god of the forest."),
    ("Ghost Moose", "6.30", "New pretender", "The spirit of the Great Moose, slain by the previous Pantokrator."),
    ("Draugadrott", "6.34", "New pretender", "A dead lord of the Vanir. Can change into a flayed bull, losing some magic in that shape."),
    ("Buraq", "6.34", "New pretender", "A white horse-being with a swan’s wings, a peacock’s tail and a woman’s head."),
]
UNITS = [
    ("C’tissian Medium Infantry", "6.23", "C’tis", "Slightly better armored than the light infantry, with spears and shields."),
    ("Fay Archer, Unseelie Archer, Unseelie Folk", "6.34", "Summoned", "Arrive through the fay rituals above."),
    ("Gnu Clan Cavalry", "6.35", '<a href="nation-ea-machaka.html">Machaka (Early Age)</a>', "Spearmen on gnus, in scale armor of Rhino Clan design."),
]
ZEMAITIA = ("Zemaitia", "6.30", [
    "Zemaitia is a Late Age nation of Chudes and humans who hid in their forests after the Black Knights of Ulm conquered their heartland. In time the magic of the woods changed the conquerors, "
    "who became part of the nation. Now they emerge together, with antlered knights, to reclaim their lands."],
    [("Race", "Humans and Chudes. Partial cold resistance; prefers Cold scale +1."),
     ("Military", "Human medium infantry, Chud warriors, Skinshifters, sacred Sylvan Knights."),
     ("Magic", "Nature, Glamour, Earth, some skill in Air and Fire. Can summon beings of Rus."),
     ("Priests", "Weak.")])
MORE = [
    ("6.24", "Many archers that cost 10 gold now cost 8. The notes don’t say which, so check recruitment costs in the game."),
    ("6.24", "The Throne of Eternal Suffering also gives +2 morale to blessed units."),
    ("6.23", "Mounts that float are no longer held back by riders who don’t."),
    ("6.23", "Paralysis now follows the current unit sizes."),
    ("6.27", "Disease resistance can now protect against disease spells, including plague."),
    ("6.29", "Most rituals can no longer be traced across the border of the void."),
    ("6.30", "Being spiritform, not ethereal, is now what protects against bleeding, freezing and burning."),
    ("6.32", "Farstrike rituals now hit the largest enemy army in the province."),
    ("6.34", "Resisting an effect through size and strength now makes units of size 7 or more immune (was 6)."),
    ("6.35", "Commanders with teleport movement can leave besieged forts."),
    ("6.35", "Score graphs and the hidden parts of the map are revealed to everyone on victory."),
    ("6.38", "Cursed luck no longer affects inanimate beings and undead."),
]
UI = [
    ("6.27", "Ctrl+A sorts the magic item treasury."),
    ("6.29", "Commanders can be told to wait in allied territory."),
    ("6.29", "0 also copies and pastes orders everywhere."),
    ("6.30", "Alt plus a letter gives a commander a gem (Alt+F for fire); Alt+Backspace takes one away."),
    ("6.30", "X repeats the last bless effect when designing a pretender; Backspace removes it."),
    ("6.36", "Right-click raises or lowers province defense by 10."),
    ("6.36", "Up and Down swap research targets."),
    ("6.36", "Space clears the filter when choosing a spell."),
    ("6.36", "Touchscreen mode, in the settings."),
]


def patch(v):
    """Version label, linked to its Steam post when there is just one."""
    if v in PATCHES:
        return f'<a class="ver" href="{PATCHES[v][1]}" title="Patch notes, {PATCHES[v][0]}">{v}</a>'
    return f'<span class="ver">{v}</span>'


def items(us):
    return "".join(f"<li>{patch(v)} {h}</li>" for v, h in us)


def render(us):
    return f'<aside class="upd"><h5>Changed since the manual <a href="{W}">What’s new</a></h5><ul>{items(us)}</ul></aside>'


def text(us):
    """Plain text for previews and search."""
    return " Changed since the manual: " + " ".join(html.unescape(re.sub(r"<[^>]+>", "", f"({v}) {h}")) for v, h in us)


def row(us, n):
    return f'<tr class="d upd"><td></td><td colspan="{n - 1}"><b>Changed since the manual</b> <ul>{items(us)}</ul></td></tr>'


def table(head, rows):
    return ('<div class="tw"><table><thead><tr>' + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join((f'<tr id="{i}">' if i else "<tr>") + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for i, r in rows) + "</tbody></table></div>")


def whats_new(slug, places):
    """Return (html, search rows). places: group -> [(title, url, updates)]"""
    first = PATCHES[LATEST][0]
    out = [f"""<h1 id="whats-new">What’s new since the manual</h1>
<p>The manual matches the game somewhere between patch 6.15 (May 2024) and 6.23 (December 2024): it includes items added in the first, but none of the additions looked for from the second onward.
This page covers what changed up to patch {LATEST} ({first}). The same notes appear in “Changed since the manual” boxes throughout the site.</p>
<p>Sources are Illwinter’s patch notes on Steam (the version numbers link to them) and the help text inside the game, marked “{GAME}”.
Neither gives paths, costs or unit stats for new things, so look those up in the game. Bug fixes, AI changes and modding commands are left out.</p>"""]
    rows, kids = [], []

    def h(title, level=2):
        i = slug(title)
        if level == 2:
            kids.append((title, i))
        out.append(f'<h{level} id="{i}">{title}<a class="anchor" href="#{i}" aria-label="Link to this section">#</a></h{level}>')

    def add(name, what):
        i = "new-" + slug(name)
        rows.append([name, "What’s new", f"{W}#{i}", html.unescape(re.sub(r"<[^>]+>", "", what)), 1])
        return i

    n, v, paras, facts = ZEMAITIA
    h("New nation")
    out.append(f'<h3 id="{add(n, " ".join(paras) + " " + " ".join(f"{a}: {b}" for a, b in facts))}">Zemaitia (Late Age) {patch(v)}</h3>' + "".join(f"<p>{x}</p>" for x in paras)
               + '<div class="box"><dl class="facts">' + "".join(f"<dt>{a}:</dt><dd>{b}</dd>" for a, b in facts) + "</dl></div>")
    h("New spells and rituals")
    out.append(table(["Name", "Patch", "Type", "What it does"], [(add(a, f"{k}. {t}"), [f"<b>{a}</b>", patch(b), k, t]) for a, b, k, t in NEW_MAGIC]))
    h("New item")
    a, b, k, t = ITEM
    out.append(table(["Name", "Patch", "What it does"], [(add(a, f"{k}. {t}"), [f"<b>{a}</b>", patch(b), t])]))
    h("New units and pretenders")
    out.append(table(["Name", "Patch", "Where", "Description"], [(add(a, t), [f"<b>{a}</b>", patch(b), w, t]) for a, b, w, t in UNITS]
                     + [(add(a, f"{k}. {t}"), [f"<b>{a}</b>", patch(b), "Pretender", t]) for a, b, k, t in PRETENDERS]))
    h("New abilities")
    out.append(table(["Name", "Patch", "What it does"], [(add(a, t), [f"<b>{a}</b>", patch(b), t]) for a, b, k, t in ABILITIES]))
    for g, ps in places.items():
        h(g)
        out.append(table(["Where", "What changed"], [(None, [f'<a href="{url}">{html.escape(t, False)}</a>', f'<ul class="ul">{items(us)}</ul>']) for t, url, us in ps]))
    h("Other changes")
    out.append(f'<ul class="ul">{items(MORE)}</ul>')
    h("Shortcuts and controls")
    out.append(f'<ul class="ul">{items(UI)}</ul>')
    h("All patch notes")
    out.append('<p class="kids">' + " · ".join(f"{patch(v)} <small>{d}</small>" for v, (d, _) in reversed(PATCHES.items())) + "</p><p>Some version numbers have no post on Steam.</p>")
    out.insert(1, '<p class="kids"><b>On this page:</b> ' + " · ".join(f'<a href="#{i}">{t}</a>' for t, i in kids) + "</p>")
    rows.insert(0, ["What’s new since the manual", "", f"{W}#whats-new", " ".join(re.sub(r"<[^>]+>", "", x) for _, x in MORE + UI), 0])
    return "".join(out), rows
