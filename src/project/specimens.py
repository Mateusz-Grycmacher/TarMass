"""Animals identified with the key. An animal is a group of photos a person put together (the whole animal and close-ups
of its claws, mouth or eggs), or a tardigrade of one photo with the results of the detection. The groups are in
identification/specimens.json of the results folder; the answers about a detected tardigrade stay in the json of its
photo, where the measurement reads them. No Qt here."""
import csv
import io
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from project.photos import labels_path, list_photos, read_json, write_json, write_text

TAXON_STATUS = "experimental"  # written next to each taxon: no taxonomist has checked the key yet
FOLDER = "identification"  # in the results folder: not next to the json files of the photos, all of which are measured
SCHEMA_VERSION = 1
# parts of file names that tell what a photo shows (ids of species_key.VIEWS); the person can change it
VIEW_NAMES = {"claws": ("claw",), "mouth": ("mouth", "bucc", "pharyn"), "eggs": ("egg",)}


class SpecimensError(Exception):
    """The saved animals cannot be read or changed"""


@dataclass
class Specimen:
    """A group of photos of one animal.
    folder: the files of the photos in `record` are relative to it, so that the folder can be moved
    record: species_key.KeyEngine.to_record with the photos: {"file", "view"}"""
    name: str
    folder: str
    record: dict
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass
class DetectedTardigrade:
    """The identification of a tardigrade in the json of its photo"""
    photo: Path
    labels: Path
    index: int
    bbox: list
    record: dict

    @property
    def name(self):
        return f"{self.photo.name}, tardigrade {self.index + 1}"


def guess_view(path):
    name = Path(path).stem.lower()
    return next((view for view, words in VIEW_NAMES.items() if any(w in name for w in words)), "whole")


def relative_file(path, folder):
    """The path as it is saved: relative to the folder when the photo is in it"""
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path.relative_to(folder).as_posix() if path.is_relative_to(folder) else str(path)


# ---------------------------------------------------------------- groups of photos
def new_specimen(name, files, folder):
    files = list(dict.fromkeys(Path(f).resolve() for f in files))
    photos = [{"file": relative_file(f, folder), "view": guess_view(f)} for f in files]
    return Specimen(name, str(folder), {"answers": [], "skipped": [], "result": None, "photos": photos})


def free_name(specimens):
    names, n = {s.name for s in specimens}, 1
    while f"Animal {n}" in names:
        n += 1
    return f"Animal {n}"


def photos_folder(specimen, photos_dir=None):
    """Where the photos are: the saved folder, or the chosen folder of the photos when none is in the saved one and all
    are there (the folder was moved, or the results come from another computer). A part is not enough: photos of other
    animals can have the same names"""
    folder = Path(specimen.folder)
    files = [p["file"] for p in specimen.record.get("photos", []) if not Path(p["file"]).is_absolute()]
    if photos_dir is not None and files and not any((folder / f).is_file() for f in files) \
            and all((Path(photos_dir) / f).is_file() for f in files):
        return Path(photos_dir)
    return folder


def specimen_files(specimen, photos_dir=None):
    folder = photos_folder(specimen, photos_dir)
    return [folder / p["file"] for p in specimen.record.get("photos", [])]


def folder_groups(folder):
    """The animals of a folder: one when there are photos in it, else one for each subfolder with photos.
    :return: list - (name, files)"""
    folder = Path(folder)
    photos = list_photos(folder)
    if photos:
        return [(folder.name, photos)]
    subfolders = sorted((p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")),
                        key=lambda p: p.name.lower())
    return [(p.name, photos) for p in subfolders if (photos := list_photos(p))]


def specimens_path(results_dir):
    return Path(results_dir) / FOLDER / "specimens.json"


def load_specimens(results_dir):
    path = specimens_path(results_dir)
    if not path.exists():
        return []
    try:
        data = read_json(path)
        if data["schema_version"] > SCHEMA_VERSION:
            raise SpecimensError(f"{path} was written by a newer version of TarMass")
        return [Specimen(name=s["name"], folder=s["folder"], record=dict(s["identification"]), id=s["id"])
                for s in data["specimens"]]
    except (OSError, ValueError, KeyError, TypeError) as e:  # never replaced with an empty list: it has the answers
        raise SpecimensError(f"{path} cannot be read: {e!r}") from e


def save_specimens(results_dir, specimens):
    path = specimens_path(results_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, {"schema_version": SCHEMA_VERSION,
                      "specimens": [{"id": s.id, "name": s.name, "folder": s.folder, "identification": s.record}
                                    for s in specimens]})


# ---------------------------------------------------------------- detected tardigrades
def detected_tardigrades(photos, results_dir):
    """The identified tardigrades in the json files of the photos"""
    out = []
    for photo in photos:
        labels = labels_path(photo, results_dir)
        try:
            annotations = read_json(labels)["annotations"] if labels.is_file() else []
            out += [DetectedTardigrade(photo, labels, i, a["bbox"], a["identification"])
                    for i, a in enumerate(annotations) if a.get("identification")]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # a broken json is reported by the measurement and the correction tool
    return out


def save_detected(tardigrade, record):
    """Writes the identification (None: removes it) to the json of the photo"""
    try:
        data = read_json(tardigrade.labels)
        annotation = data["annotations"][tardigrade.index]
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        raise SpecimensError(f"{tardigrade.labels} cannot be read: {e!r}") from e
    if annotation["bbox"] != tardigrade.bbox:  # e.g. detected again in the meantime
        raise SpecimensError(f"The tardigrades of {tardigrade.photo.name} have changed; open the animal again")
    if record:
        annotation["identification"] = record
    else:
        annotation.pop("identification", None)
    write_json(tardigrade.labels, data)
    tardigrade.record = record


# ---------------------------------------------------------------- results
def result_text(record):
    """The result in a few words, for the lists"""
    record = record or {}
    result = record.get("result")
    if result:
        return f"{result['rank']} {result['name']}"
    answers = len(record.get("answers", []))
    return f"{answers} answer{'s' if answers > 1 else ''}, no common taxon yet" if answers else "not identified"


def export_table(results_dir, animals):
    """identification/identifications.csv with a row per animal; returns its path"""
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["animal", "taxon", "taxon_rank", "candidates", "answers", "photos", "detected_on", "tardigrade",
                     "key_version", "taxon_status"])
    for animal in animals:
        record = animal.record or {}
        result = record.get("result") or {}
        candidates = "; ".join(f"{c['name']} {c['share']:.0%}" for c in record.get("candidates", []))
        detected = isinstance(animal, DetectedTardigrade)
        writer.writerow([animal.name, result.get("name", ""), result.get("rank", ""),
                         candidates if record.get("answers") else "", len(record.get("answers", [])),
                         "; ".join(p["file"] for p in record.get("photos", [])),
                         animal.photo.name if detected else "", animal.index + 1 if detected else "",
                         record.get("key_version", ""), TAXON_STATUS if result else ""])
    path = specimens_path(results_dir).with_name("identifications.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, "﻿" + text.getvalue())  # the mark makes Excel read the letters of the names as UTF-8
    return path
