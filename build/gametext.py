"""Spell descriptions from the installed game, and battle spell stats in plain words.

The manual has no text for battle spells and summoning rituals; the game does.
`python3 gametext.py` reads the text from the game's program file into
gametext.json. It follows the program's own table of name, text, name, text...,
because identical texts are stored only once and so can't be paired by position.
Which units a battle spell affects comes from the spell records in the same file.
"""
import json
import re
import struct
from pathlib import Path

FILE = Path(__file__).parent / "gametext.json"
GAME = Path.home() / "Library/Application Support/Steam/steamapps/common/Dominions6/dom6_mac"
BASE = 0x100000000  # where the program is loaded in memory


def read_table(path=GAME):
    b = path.read_bytes()
    if b[:4] != b"\xcf\xfa\xed\xfe":
        raise SystemExit("the game's program file is not in the expected format")
    at = b.find(b"\0:Fireball\0") + 1
    refs = [m.start() for m in re.finditer(re.escape(struct.pack("<Q", BASE + at)), b) if m.start() % 8 == 0]
    if not at or len(refs) != 1:
        raise SystemExit("spell text table not found in the game")

    def get(o):
        v = struct.unpack_from("<Q", b, o)[0] - BASE
        if not 0 < v < len(b) or b[v - 1] != 0:
            return None
        s = b[v:b.index(b"\0", v)]
        try:
            return s.decode("utf8")
        except UnicodeDecodeError:
            return None
    o = refs[0]
    while get(o - 8) is not None:
        o -= 8
    out = []
    while (s := get(o)) is not None:
        out.append(s)
        o += 8
    return out


def parse(table):
    desc, details, waiting, cur = {}, {}, [], None
    for s in table:
        if re.match(r":\S", s):
            name = s[1:].strip()
            cur = (details, name[8:]) if name.startswith("details ") else (desc, name)
            waiting.append(cur)
            continue
        s = s.strip()
        if not s or s == ":" or not cur:
            continue
        typo = re.fullmatch(r"details Mist(Precision.*?):Winds", s)  # a slip in the game's own table
        if typo:
            details["Mist"], waiting, cur = typo.group(1), [], None
        elif waiting:
            for d, name in waiting:  # names in a row share the text that follows
                d.setdefault(name, s)
            waiting = []
        elif cur[0] is desc:
            details.setdefault(cur[1], s)  # a second text without its own heading
    return {"desc": desc, "details": details}


# Who a spell can affect: bits in the spell's own record, as the game's spell screen reads them.
FLAGS = {"friends": 1 << 22, "enemies": 1 << 18, "sacred": 1 << 15, "undead_demons": 1 << 3, "magic": 1 << 4, "breathers": 1 << 16,
         "UndIm": 1 << 19, "DemonIm": 1 << 28, "InanimIm": 1 << 29, "MindIm": 1 << 17, "SpiIm": 1 << 2, "FlyIm": 1 << 46}
# Morale effects and their limits, from the spell screen's wording ("Courage %d (max +1 morale bonus)").
MORALE = {17: "courage", 4: "fear", 97: "frighten"}
SUMMONS = {1, 21, 37, 38, 43, 68, 81, 89, 93, 137}  # summoning, and battlefield enchantments: their flags say nothing about targets


def read_spells(path=GAME):
    """{name: {"flags": [...], "morale": ...}} of the battle spells, from the game's spell records."""
    size, b = 280, path.read_bytes()
    known = {216: b"Sermon of Courage\0", 217: b"Smite Demon\0", 242: b"Fanaticism\0"}
    bases = [m.start() - 216 * size for m in re.finditer(known[216], b)]
    bases = [o for o in bases if all(b.startswith(n, o + i * size) for i, n in known.items())]
    if len(bases) != 1:
        raise SystemExit("spell records not found in the game; the format may have changed in an update")
    out, o = {}, bases[0] + size
    while (name := b[o:b.index(b"\0", o)].decode("utf8", "replace")) != "end":
        if not 0 < len(name) <= 36:
            raise SystemExit("the end of the spell records was not found in the game")
        school, effect, mask = b[o + 36], *struct.unpack_from("<H", b, o + 46), *struct.unpack_from("<Q", b, o + 80)
        at, o = o, o + size
        if school > 7 or effect >= 10000:  # 255: not castable, 10000 and up: rituals
            continue
        fact = {"flags": [] if effect in SUMMONS else [k for k, v in FLAGS.items() if mask & v]}
        if effect in MORALE:
            fact["morale"] = [MORALE[effect], struct.unpack_from("<q", b, at + 56)[0]]
        if out.setdefault(name, fact) != fact:
            raise SystemExit(f"two versions of {name} affect different units")
    return out


def key(name):
    return name.replace("’", "'").lower()


DATA = json.loads(FILE.read_text("utf-8")) if FILE.exists() else {"desc": {}, "details": {}}
DESC, DETAILS, SPELLS = ({key(k): v for k, v in DATA.get(x, {}).items()} for x in ("desc", "details", "spells"))

# ---------------------------------------------------------------- stats in plain words
# The Dmg column is not an amount of damage for these: it is healing, a duration, a distance or a code.
NOT_DAMAGE = set(map(key, """Agony;Armor of Achilles;Astral Healing;Banish Demon;Bewitching Lights;Blink;Blood Heal;Bone Grinding;Break the Third Soul;Cloud of Death;
Cloud of Dreamless Slumber;Despair;Destruction;Elf Shot;Enfeeble;Fanaticism;Fascination;Freezing Mist;Frighten;Ghost Grip;Heal;Healing Light;Healing Touch;Holy Word;
Lightning Field;Maggots;Magic Duel;Meditation Sign;Mend the Dead;Mirror Image;Panic;Paralyze;Petrify;Poison Cloud;Poison Mist;Reinvigoration;Returning;Rhapsody of Life;
Sermon of Courage;Steal Breath;Stream of Life;Sulphur Haze;Time Stop;Torpor;Tune of Dancing Death;Vortex of Returning;Weakness""".replace("\n", "").split(";")))
GEMS = {"F": "fire gem", "A": "air gem", "W": "water gem", "E": "earth gem", "S": "astral pearl", "D": "death gem", "N": "nature gem", "G": "glamour gem", "B": "blood slave"}
IMMUNE = {"UndIm": "undead", "InanimIm": "inanimate", "MindIm": "mindless", "SpiIm": "spirit form", "AnimIm": "animal", "DemonIm": "demon", "FlyIm": "flying or floating"}


def only(flags):
    """'friendly sacred units', or nothing if the spell affects everyone."""
    kind = ("demons" if "UndIm" in flags else "undead" if "DemonIm" in flags else "undead and demons") if "undead_demons" in flags else \
        "magic beings" if "magic" in flags else ""
    words = ["friendly"] * ("friends" in flags) + ["enemy"] * ("enemies" in flags) + ["sacred"] * ("sacred" in flags) + [kind] * bool(kind)
    if not words and "breathers" not in flags:
        return ""
    return " ".join(words + ["units"] * (not kind)) + " that breathe air" * ("breathers" in flags)


def plain(cols, cells, summons):
    """One line that spells out the numbers and abbreviations of a battle spell."""
    v = dict(zip(cols, cells))
    name, special = key(v["Spell Name"]), [x for x in v["Special"].split(", ") if x]
    rng, aoe, noe, dmg = v["Rng"], v["AoE"], v["NoE"], v["Dmg"]
    fact = SPELLS.get(name, {})
    flags = set(fact.get("flags", []))
    morale, amount = fact.get("morale", ("", 0))  # the manual's Dmg column says 0 for some of these
    out = []
    if aoe == "BF":
        out.append("Covers the whole battlefield")
    elif not summons and "BE" not in special and name != "time stop":  # lasting enchantments list a range that means nothing
        if rng == aoe == "0":
            out.append("Cast on the caster")
        else:
            where = "one target" if aoe == "0" else "1 square" if aoe == "1" else f"{aoe} squares"
            out.append((f"Range {rng}, hits " if rng != "0" else "Around the caster, hits ") + where + (f", {noe} times per cast" if noe != "1" else ""))
    if out != ["Cast on the caster"] and only(flags):
        out.append("only affects " + only(flags))
    if morale == "courage":
        out.append(f"raises morale by {amount}, up to a maximum bonus of +1")
    elif morale:
        out.append(f"lowers morale (strength {amount}), down to a maximum penalty of {'-10' if morale == 'fear' else '-5'}")
    hurts = dmg != "0" and name not in NOT_DAMAGE and not morale
    armor = "ignores armor" if "AN" in special else "armor protects only half as well" if "AP" in special else ""
    if hurts:
        out.append(("kills outright" if dmg == "Death" else f"{dmg} damage") + (f", {armor}" if armor and dmg != "Death" else ""))
    for k, t in (("MR", "magic resistance can stop it"), ("MR-", "magic resistance stops it easily"), ("MR+", "hard to stop with magic resistance")):
        if k in special:
            out.append(t)
    immune = [t for x, t in IMMUNE.items() if (x in special or x in flags) and not ("undead_demons" in flags and x in ("UndIm", "DemonIm"))]
    if immune:
        out.append("no effect on " + (", ".join(immune[:-1]) + " or " if immune[1:] else "") + immune[-1] + " units")
    if "Anim" in special:
        out.append("only works on animals")
    if "Mun" in special:
        out.append("counts as non-magical")
    if "BE" in special:
        out.append("lasts while the caster stays on the battlefield")
    if "NUW" in special:
        out.append("can’t be cast underwater")
    if "UW" in special:
        out.append("can only be cast underwater")
    for x in special:
        m = re.fullmatch(r"Restriction (.*) God", x)
        if m:
            out.append("for gods with no path at level 4 or more" if m.group(1) == "Non-specialized" else f"only if {m.group(1)} is your god’s main path, at level 4 or more")
    gems = int(v["Fat"]) // 100 if v["Fat"].isdigit() else 0
    if gems and v["Path"][0] in GEMS:
        out.append(f"needs {gems} {GEMS[v['Path'][0]]}{'s' if gems > 1 else ''}")
    return "; ".join(out)[:1].upper() + "; ".join(out)[1:] + "." if out else ""


NOTES = {
    "Battlefield Spells": "The manual gives only the stats of these spells. The descriptions, and the blue lines with exact effects, are from the installed game (read 2026-12-31). "
                          "“In plain words” is our own reading of the stats; which units a spell affects, and the limits on morale changes, are from the installed game and describe the spell’s main effect. A + after a number means it grows with the caster’s level. "
                          "Where the Dmg column isn’t really damage, such as healing or how long a target is stunned, that line leaves the number out.",
    "Summoning Rituals": "The manual gives only the stats of these rituals. The descriptions, and any blue lines with exact effects, are from the installed game (read 2026-12-31).",
}

if __name__ == "__main__":
    d = parse(read_table())
    d["spells"] = read_spells()
    FILE.write_text(json.dumps(d, ensure_ascii=False, indent=0), "utf-8")
    print(len(d["desc"]), "descriptions,", len(d["details"]), "details,", len(d["spells"]), "battle spells")
