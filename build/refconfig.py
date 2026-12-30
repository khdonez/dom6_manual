"""Abbreviations used in the reference tables: pattern -> (meaning, link target or None).

Patterns must match a whole comma-separated entry. {n} means a number.
"""
U, C, M, G, B, P, D = "units.html#", "combat.html#", "movement.html#", "magic.html#", "the-basics.html#", "the-pretender.html#", "dominion.html#"
MV = M + "general-rules-governing-movement"
WT, AF, UW, PH = C + "weapon-types", C + "combat-afflictions", C + "underwater-effects", G + "the-paths-of-magical-power"

COLUMNS = {"Att": "Attack", "Def": "Defence", "Dmg": "Damage", "Len": "Length", "Prot": "Protection", "Enc": "Encumbrance", "Prec": "Precision",
           "Fat": "Fatigue", "Rng": "Range", "AoE": "Area of effect", "Pre": "Precision", "NoE": "Number of effects", "Cost": "Gems required",
           "Path": "Magic path and level needed", "F": "Fire", "A": "Air", "W": "Water", "E": "Earth", "S": "Astral", "D": "Death", "N": "Nature",
           "G": "Glamour", "B": "Blood", "H": "Holy", "School": "School of magic and research level", "Requires": "Path needed to forge", "Research": "Construction level needed"}
PATHS = {"F": "Fire", "A": "Air", "W": "Water", "E": "Earth", "S": "Astral", "D": "Death", "N": "Nature", "G": "Glamour", "B": "Blood", "H": "Holy", "?": "random"}

KEYS = [
    # leadership and magic
    ("Ldr {n}", "Leadership", U + "leadership"), ("UndLdr {n}", "Undead leadership", U + "undead-leadership"), ("MagLdr {n}", "Magical leadership", U + "magical-leadership"),
    ("Leadership {n}", "", U + "leadership"), ("Undead Command {n}", "", U + "undead-leadership"), ("Magic Command {n}", "", U + "magical-leadership"),
    ("Inspirational {n}", "Morale bonus to led troops", C + "morale"), ("Research {n}|Magically Attuned Research|Mundane Researcher|Unhindered Researcher", "", G + "research"),
    ("TM {n}", "Task Master", None), ("(?:Fire|Air|Water|Earth|Astral|Death|Nature|Glamour|Blood|Elemental|Magic) Magic {n}|Magic {n}|Elemental {n}|Priest {n}", "Path level bonus", PH),
    # classes
    ("Sacr", "Sacred", P + "bless-effects"), ("Blessed", "", P + "bless-effects"), ("Magic", "Magic being", U + "magic-being"), ("Und", "Undead", U + "undead"),
    ("Mind", "Mindless", U + "mindless"), ("Demon", "", U + "demon"), ("Inanim", "Inanimate", U + "lifeless"), ("Spi", "Spirit form", U + "spiritform"),
    ("Illu", "Illusion", None), ("Eth", "Ethereal", U + "ethereal"), ("Glamour", "", U + "special-abilities-glamour"),
    # movement and senses
    ("FS", "Forest survival", MV), ("MS", "Mountain survival", MV), ("SS", "Swamp survival", MV), ("WS", "Waste survival", MV),
    ("Fly|Flying", "Flying", MV), ("Float", "Floating", MV), ("DV {n}", "Darkvision", MV), ("SpSi", "Spirit sight", None), ("TrSi", "True sight", None),
    ("Map Move {n}", "", U + "map-move"), ("Amph", "Amphibian", UW), ("PAmph", "Poor amphibian", UW), ("Aqua", "Aquatic", UW), ("Stealth(?: Boost)? {n}", "", M + "sneak"),
    ("Unseen|Invisibility", "", U + "invisibility"), ("Army Sail.*|Ship Size {n}", "Sailing", U + "sailing"),
    # resistances and health
    ("CR {n}", "Cold resistance", C + "cold-damage"), ("FR {n}", "Fire resistance", C + "fire-damage"), ("PR {n}", "Poison resistance", C + "poison-damage"),
    ("SR {n}", "Shock resistance", C + "shock-damage"), ("Acid Res {n}", "Acid resistance", C + "acid-damage"), ("MR {n}", "Magic resistance", U + "magic-resistance"),
    ("SlR", "Slash resistant", WT), ("PiR", "Pierce resistant", WT), ("BlR", "Blunt resistant", WT), ("Aff Res {n}", "Affliction resistance", AF),
    ("Recup", "Recuperation", U + "recuperation"), ("Regen {n}|Undead Regen {n}|Reconstruction {n}", "Regeneration", U + "regeneration"),
    ("Healing {n}", "Heals afflictions", AF), ("Disease Healing {n}|Diseased", "", AF), ("Reinvig {n}", "Reinvigoration", C + "melee-combat-fatigue"),
    ("HP {n}", "Hit points", U + "hit-points"), ("NNEat", "Need not eat", B + "supplies"), ("Supply {n}|False Supplies {n}", "", B + "supplies"),
    # combat
    ("Fear {n}", "", U + "fear"), ("(?:Sun |Animal )?Awe {n}", "", U + "awe"), ("Heat {n}", "Heat aura", U + "heat"), ("Chill {n}", "Chill aura", U + "chill"),
    ("Trample", "", U + "trample"), ("Berserker {n}|Instant Berserk", "", U + "berserker"), ("Ambidex {n}", "Ambidextrous", U + "ambidextrous"),
    ("Rider {n}", "Rider skill", C + "rider-skill"), ("Smart {n}", "Smart mount", C + "rerecruiting-mounted-units"), ("Storm Immunity|Storm Power {n}", "", C + "weather"),
    ("{n} attacks", "", C + "multiple-attacks"), ("AP", "Armor-piercing", WT), ("AN", "Armor-negating", WT), ("Penetration {n}", "", G + "battle-magic-mechanics"),
    ("Attack Skill {n}", "", U + "attack"), ("Defence Skill {n}", "", U + "defense"), ("Precision {n}", "", U + "precision"), ("Strength {n}", "", U + "strength"),
    ("Morale {n}", "", C + "morale"), ("Size {n}", "", U + "size"), ("Communion Master", "", G + "communions"), ("Partial life drain", "", C + "life-drain-damage"),
    ("Petrify Attacker.*", "", U + "petrification"), ("Horror Mark Attacker.*", "", U + "horror-marking"),
    # strategic
    ("Patrol {n}", "", M + "patrol"), ("Siege Strength {n}", "", C + "sieges"), ("Pillage {n}", "", M + "pillage"), ("Blood Searcher {n}", "", M + "blood-hunt"),
    ("Assassin|Patience {n}", "", M + "assassinate"), ("Scale Walls", "", M + "scale-walls"), ("Spy", "", M + "instill-uprising"), ("Seduction", "", M + "seduction"),
    ("Dream Seduction", "", M + "dream-seduction"), ("Inquisitor", "", D + "inquisitor-bonus"), ("Heretic {n}", "", D + "heretics"),
    ("Master Smith {n}|Forge Bonus {n}|No Forge Bonus", "", G + "magic-items"), ("Alchemy Bonus {n}", "", G + "alchemy"),
    ("(?:Mine )?Resource Bonus {n}", "", B + "resources"), ("Mason", "Builds better forts", B + "fortress-types"), ("Sacrifice Bonus {n}", "", M + "perform-blood-sacrifice"),
    ("(?:Divine|Ritual) Reanimation Bonus {n}", "", M + "reanimate"),
    # spell notes
    ("NUW", "Not castable underwater", UW), ("UW", "Only castable underwater", UW), ("MR", "Magic resistance negates", G + "battle-magic-mechanics"),
    ("MR-", "Magic resistance negates easily", G + "battle-magic-mechanics"), ("MR\\+", "Hard to resist with magic resistance", G + "battle-magic-mechanics"),
    ("UndIm", "Undead are immune", U + "undead"), ("InanimIm", "Inanimates are immune", U + "lifeless"), ("MindIm", "Mindless are immune", U + "mindless"),
    ("SpiIm", "Spirit forms are immune", U + "spiritform"), ("AnimIm", "Animals are immune", U + "animal"), ("Anim", "Animals only", U + "animal"),
    ("Mun", "Mundane: counts as non-magical", None), ("BE", "Battlefield enchantment: lasts while the caster is present", G + "battle-magic"),
    ("Anon", "Anonymous: the enemy won’t know who cast it", None), ("Lim", "Limited to one per target province", None), ("Detect", "Can target stealthy units", M + "sneak"),
    ("Restriction .* God", "Depends on your pretender’s magic", G + "magic-divine-magic"),
]

# One-word spell names that are safe to link in ordinary text. Longer names link automatically.
ONE_WORD = ["Haruspex", "Augury", "Auspex", "Twiceborn", "Reinvigoration", "Relief", "Teleport", "Wish"]
