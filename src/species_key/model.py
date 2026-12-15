"""Identification key as data: characters (traits) with their states, taxa with the states they show, and sources.

The key is multi-access (a taxon x trait matrix, like DELTA or Lucid keys): there is no fixed order of questions,
so the engine (engine.py) can ask about whichever trait best separates the remaining taxa and can be observed.
"""
from dataclasses import dataclass, field
from pathlib import Path

import yaml

RANKS = ("class", "order", "superfamily", "family", "subfamily", "genus")
DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_KEY = DATA_DIR / "tardigrada_genera.yaml"
# What a photo can show; a trait lists the views it is seen on.
VIEWS = {"whole": "Whole animal", "claws": "Claws", "mouth": "Mouth and pharynx", "eggs": "Eggs"}
# Licences under which an image may be shipped with the key: open ones, or drawn or photographed by the project.
IMAGE_LICENCES = ("CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "own")


class KeyFileError(ValueError):
    """The key file is inconsistent (unknown trait, state, source or rank)."""


@dataclass(frozen=True)
class Source:
    id: str
    citation: str
    url: str
    licence: str
    use: str = ""


@dataclass(frozen=True)
class Observation:
    """Where and how a trait is seen: the region of the body, the magnification, the effort (cost >= 1) and the photos
    that can show it (ids of VIEWS)."""
    region: str
    magnification: str
    cost: float = 1.0
    views: tuple = ("whole",)


@dataclass(frozen=True)
class Image:
    """A drawing or photo of a trait state, stored in data/images, with its author and licence."""
    file: str
    credit: str
    licence: str


@dataclass(frozen=True)
class Trait:
    id: str
    name: str
    question: str
    states: dict  # state id -> description
    observation: Observation
    requires: dict = field(default_factory=dict)  # trait id -> states one of which must hold to ask this trait
    images: dict = field(default_factory=dict)  # state id -> tuple of Image
    note: str = ""
    help: str = ""  # what the structure is and what it is mixed up with


@dataclass(frozen=True)
class Taxon:
    id: str
    name: str
    rank: str
    lineage: dict  # rank -> name, the taxon itself included
    traits: dict  # trait id -> frozenset of states the taxon can show; a trait not listed is unknown
    sources: tuple
    note: str = ""
    records: int = 0  # occurrences in GBIF: how often the taxon is found


@dataclass(frozen=True)
class Key:
    name: str
    version: str
    scope: str
    sources: dict
    traits: dict
    taxa: dict

    def taxa_in(self, rank, name):
        """Ids of the taxa that belong to the taxon `name` of `rank` (e.g. class Eutardigrada)."""
        return [t.id for t in self.taxa.values() if t.lineage.get(rank) == name]


def _states(value):
    return frozenset([value] if isinstance(value, str) else value)


def _images(tid, states, data, images_dir):
    out = {}
    for state, items in data.items():
        if state not in states:
            raise KeyFileError(f"trait {tid}: images of an unknown state {state}")
        images = tuple(Image(**i) for i in items)
        for i in images:
            if i.licence not in IMAGE_LICENCES:
                raise KeyFileError(f"trait {tid}: image {i.file} has the licence {i.licence!r}, "
                                   f"not one of {IMAGE_LICENCES}")
            if not i.credit:
                raise KeyFileError(f"trait {tid}: image {i.file} has no credit")
            if images_dir is not None and not (images_dir / i.file).is_file():
                raise KeyFileError(f"trait {tid}: image {i.file} not found in {images_dir}")
        out[state] = images
    return out


def parse_key(data, images_dir=None):
    """A Key from the parsed yaml; every reference is checked (image files too, when images_dir is given)."""
    sources = {s["id"]: Source(**s) for s in data["sources"]}
    traits = {}
    for tid, t in data["traits"].items():
        observation = Observation(**{**t["observation"], "views": tuple(t["observation"].get("views", ("whole",)))})
        if not observation.views or set(observation.views) - VIEWS.keys():
            raise KeyFileError(f"trait {tid}: unknown views {observation.views}, not of {tuple(VIEWS)}")
        traits[tid] = Trait(id=tid, name=t["name"], question=t["question"], states=dict(t["states"]),
                            observation=observation,
                            requires={k: _states(v) for k, v in t.get("requires", {}).items()},
                            images=_images(tid, t["states"], t.get("images", {}), images_dir),
                            note=t.get("note", ""), help=t.get("help", ""))
    for t in traits.values():
        for rid, states in t.requires.items():
            if rid not in traits:
                raise KeyFileError(f"trait {t.id} requires an unknown trait {rid}")
            if not states <= traits[rid].states.keys():
                unknown = set(states - traits[rid].states.keys())
                raise KeyFileError(f"trait {t.id} requires unknown states {unknown} of {rid}")
    taxa = {}
    for xid, x in data["taxa"].items():
        if x["rank"] not in RANKS:
            raise KeyFileError(f"taxon {xid}: unknown rank {x['rank']}")
        lineage = dict(x.get("lineage", {}))
        lineage[x["rank"]] = x["name"]
        if set(lineage) - set(RANKS):
            raise KeyFileError(f"taxon {xid}: unknown ranks {set(lineage) - set(RANKS)}")
        values = {}
        for tid, v in x.get("traits", {}).items():
            if tid not in traits:
                raise KeyFileError(f"taxon {xid}: unknown trait {tid}")
            states = _states(v)
            if not states or not states <= traits[tid].states.keys():
                raise KeyFileError(f"taxon {xid}: unknown states {set(states - traits[tid].states.keys())} of {tid}")
            values[tid] = states
        for sid in x["sources"]:
            if sid not in sources:
                raise KeyFileError(f"taxon {xid}: unknown source {sid}")
        records = x.get("records", 0)
        if not isinstance(records, int) or records < 0:
            raise KeyFileError(f"taxon {xid}: records must be a number of occurrences, not {records!r}")
        taxa[xid] = Taxon(id=xid, name=x["name"], rank=x["rank"], lineage=lineage, traits=values,
                          sources=tuple(x["sources"]), note=x.get("note", ""), records=records)
    return Key(name=data["name"], version=str(data["version"]), scope=data["scope"], sources=sources,
               traits=traits, taxa=taxa)


def load_key(path=DEFAULT_KEY):
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        return parse_key(yaml.safe_load(f), images_dir=path.parent / "images")
