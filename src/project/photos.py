"""The photos of a folder and the json file with the results of each, used by the detection, the measurement, the report
and the correction tool, so that all of them find, read and write the same files. No Qt and no models here."""
import os
import re
import shutil
import time
from pathlib import Path

import cv2
import numpy as np
import ujson

PHOTO_EXTENSIONS = (".png", ".tif", ".tiff", ".jpg", ".jpeg")  # upper or lower case
BACKUP_DIR = "backup"  # in the results folder


class PhotoError(Exception):
    """A photo that cannot be read"""


def list_photos(folder):
    """The photos of a folder, by name"""
    return sorted((p for p in Path(folder).iterdir()
                   if p.suffix.lower() in PHOTO_EXTENSIONS and not p.name.startswith(".") and p.is_file()),
                  key=lambda p: (p.name.lower(), p.name))


def read_image(path):
    """The photo as a BGR array, turned as its EXIF orientation says. The file is read by Python, because cv2.imread
    cannot open a path with letters outside the system code page on Windows."""
    try:
        image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error) as e:
        raise PhotoError(f"The photo {path} cannot be read: {e}") from e
    if image is None:
        raise PhotoError(f"The photo {path} cannot be read: the file is damaged or not an image")
    return image


def photo_name(path):
    """The file name of a path saved on any system (a results folder may come from Windows)"""
    return re.split(r"[\\/]", str(path))[-1]


# ---------------------------------------------------------------- json of a photo
def write_text(path, text):
    """Writes a file as a whole: when the program is interrupted, the previous file stays"""
    path = Path(path)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, data):
    write_text(path, ujson.dumps(data))


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as f:
        return ujson.load(f)


def _read_labels(path):
    """The json of a photo as a dict, None when it is missing or broken"""
    try:
        data = read_json(path)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _is_another_photo(saved_path, photo):
    """The path saved in a json file is an existing photo other than this one. A path that no longer exists is this
    photo before its folder was moved or the photo was converted."""
    for other in {Path(saved_path), photo.parent / photo_name(saved_path)}:
        try:
            if other.is_file() and not (photo.is_file() and other.samefile(photo)):
                # the same name and size: a copy of the photo in another folder
                if other.name != photo.name or not photo.is_file() or other.stat().st_size != photo.stat().st_size:
                    return True
        except OSError:
            continue
    return False


def labels_path(photo, results_dir):
    """The json file of a photo in the results folder: <name>.json, or <name>.<extension>.json when <name>.json belongs
    to another photo (a.jpg and a.png in one folder)."""
    photo, results_dir = Path(photo), Path(results_dir)
    candidates = [results_dir / f"{photo.stem}.json", results_dir / f"{photo.name}.json"]
    while candidates[-1].exists():  # photos of the same name from several folders
        candidates.append(results_dir / f"{photo.name}.{len(candidates)}.json")
    free, renamed = None, None
    for path in candidates:
        if not path.exists():
            free = free or path
            continue
        saved = (_read_labels(path) or {}).get("path")
        if not saved:  # broken or without a path: known only by its name
            renamed = renamed or (path if path == candidates[0] else None)
        elif not _is_another_photo(saved, photo):
            if photo_name(saved) == photo.name:
                return path
            renamed = renamed or path
    return renamed or free


# ---------------------------------------------------------------- work of a person
def has_manual_work(data):
    """The json has something a person did: corrections, an identification or the 'Reviewed' mark. Without the field
    'inference' it may have: version 1.2.0 lost this field when it saved corrections, older versions had none."""
    return bool(data.get("edited") or data.get("reviewed") or "inference" not in data
                or any(a.get("identification") for a in data.get("annotations") or []))


def is_protected(path):
    """A new detection must not replace this json without asking"""
    data = _read_labels(path)
    return data is not None and has_manual_work(data)


def protected_photos(photos, results_dir):
    return [photo for photo in photos if is_protected(labels_path(photo, results_dir))]


class Backup:
    """Copies of the json files a run replaces, in backup/<date and time>/ of the results folder"""
    def __init__(self, results_dir):
        base = Path(results_dir) / BACKUP_DIR / time.strftime("%Y-%m-%d_%H%M%S")
        self.folder, n = base, 1
        while self.folder.exists():
            n += 1
            self.folder = base.with_name(f"{base.name}_{n}")

    def add(self, path):
        self.folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, self.folder / Path(path).name)


def changed_since(paths, results_path):
    """The json files changed after results.csv was written"""
    measured = Path(results_path).stat().st_mtime_ns
    return [path for path in paths if Path(path).stat().st_mtime_ns > measured]
