"""Build Arcane's original, procedural glTF assets. See README.md for the MCP workflow."""

from pathlib import Path

from courts import courtyard
from creatures import bastion, brood, hound, skitter, wing
from forge import forge
from grove import garden
from harbor import harbor
from portal import portal
from relics import pad
from sanctum import heart, sanctum, shards
from salvo import cinder, dart, rime, scorch
from towers import POWER, tower
from wardens import admiral, wyrm

# Keep the original filenames for scenes that already reference these assets.
STATIC = {
    "arena": courtyard,
    "harbor": harbor,
    "forge": forge,
    "decor": garden,
    "pad": pad,
    "portal": portal,
    "sanctum": sanctum,
    "heart": heart,
    "shards": shards,
    "cinder": cinder,
    "scorch": scorch,
    "rime": rime,
    "needle": dart,
    "icicle": lambda path: dart(path, ice=True),
}
CREATURES = {
    "admiral": admiral,
    "wyrm": wyrm,
    "slime": skitter,
    "brood": brood,
    "hatchling": lambda path: brood(path, young=True),
    "goblin": hound,
    "bat": wing,
    "golem": bastion,
    "king": lambda path: bastion(path, king=True),
}
TIERS = [kind + suffix for kind in POWER for suffix in ("", "-2", "-3", "-focus")]


def build(name):
    """Write one model beside this file. Builders start from an empty scene."""
    path = str(Path(__file__).with_name(name + ".glb"))
    if name in TIERS:
        kind, _, level = name.partition("-")
        if level == "focus":
            tower(path, kind, 3, focused=True)
        else:
            tower(path, kind, int(level or 1))
    elif name in STATIC:
        STATIC[name](path)
    else:
        CREATURES[name](path)
