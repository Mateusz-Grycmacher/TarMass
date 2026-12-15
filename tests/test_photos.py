"""The photos of a folder and their json files (project/photos.py)"""
import json
import os

import cv2
import numpy as np
import pytest
from PIL import Image

from project import photos as ph


def photo(path, size=(40, 80), value=0):
    ok, data = cv2.imencode(path.suffix, np.full((*size, 3), value, np.uint8))
    assert ok
    path.write_bytes(data.tobytes())
    return path


def labels(path, owner, **fields):
    path.write_text(json.dumps({"path": str(owner), "annotations": [], "inference": {}, **fields}))
    return path


def test_every_extension_in_any_case_by_name(tmp_path):
    for name in ("b.TIFF", "a.JPG", "c.tif", "d.jpeg", "e.PNG"):
        photo(tmp_path / name)
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "._a.JPG").write_text("x")  # macOS leaves these on shared disks
    (tmp_path / "folder.jpg").mkdir()
    assert [p.name for p in ph.list_photos(tmp_path)] == ["a.JPG", "b.TIFF", "c.tif", "d.jpeg", "e.PNG"]


def test_read_image_with_polish_letters(tmp_path):
    folder = tmp_path / "zdjęcia łódź"
    folder.mkdir()
    assert ph.read_image(photo(folder / "próbka ż.png", value=7))[0, 0].tolist() == [7, 7, 7]


@pytest.mark.parametrize("content", [b"", b"not an image", None])
def test_damaged_photo_is_named_in_the_error(tmp_path, content):
    path = tmp_path / "bad.jpg"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ph.PhotoError, match="bad.jpg"):
        ph.read_image(path)


@pytest.mark.parametrize("extension", ["jpg", "png", "tif"])
def test_exif_orientation_is_applied(tmp_path, extension):
    exif = Image.Exif()
    exif[274] = 6  # turned by 90 degrees
    Image.fromarray(np.zeros((40, 80, 3), np.uint8)).save(tmp_path / f"a.{extension}", exif=exif)
    assert ph.read_image(tmp_path / f"a.{extension}").shape == (80, 40, 3)


def test_photos_of_one_name_have_their_own_json(tmp_path):
    jpg, png = photo(tmp_path / "a.jpg"), photo(tmp_path / "a.png")
    out = tmp_path / "out"
    out.mkdir()
    assert ph.labels_path(jpg, out) == out / "a.json"
    labels(out / "a.json", jpg)
    assert ph.labels_path(png, out) == out / "a.png.json" and ph.labels_path(jpg, out) == out / "a.json"
    labels(out / "a.png.json", png)
    assert ph.labels_path(png, out) == out / "a.png.json" and ph.labels_path(jpg, out) == out / "a.json"
    jpg.unlink()
    assert ph.labels_path(png, out) == out / "a.png.json"


def test_json_is_found_after_the_folder_is_moved_or_the_photo_converted(tmp_path):
    img = photo(tmp_path / "a.jpg")
    path = labels(tmp_path / "a.json", "C:\\badania\\Łódź\\a.jpg")
    assert ph.labels_path(img, tmp_path) == path
    labels(path, "/old/folder/a.tif")
    assert ph.labels_path(img, tmp_path) == path


def test_photos_of_one_name_from_two_folders(tmp_path):
    first, second, out = tmp_path / "1", tmp_path / "2", tmp_path / "out"
    for folder in (first, second, out):
        folder.mkdir()
    a, b = photo(first / "a.png"), photo(second / "a.png", size=(50, 90))
    labels(out / "a.json", a)
    assert ph.labels_path(b, out) == out / "a.png.json"
    (second / "a.png").write_bytes(a.read_bytes())  # a copy of the first one: the same photo
    assert ph.labels_path(b, out) == out / "a.json"


def test_interrupted_write_keeps_the_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "a.json"
    ph.write_json(path, {"a": 1})

    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(os, "fsync", broken)
    with pytest.raises(OSError):
        ph.write_json(path, {"a": 2})
    assert json.loads(path.read_text()) == {"a": 1} and [p.name for p in tmp_path.iterdir()] == ["a.json"]


@pytest.mark.parametrize("data, protected", [
    ({"inference": {}, "annotations": []}, False),
    ({"inference": {}, "annotations": [], "edited": True}, True),
    ({"inference": {}, "annotations": [], "reviewed": True}, True),
    ({"inference": {}, "annotations": [{"identification": {"answers": []}}]}, True),
    ({"annotations": []}, True),  # version 1.2.0 lost 'inference' when it saved corrections
])
def test_what_is_protected(tmp_path, data, protected):
    (tmp_path / "a.json").write_text(json.dumps(data))
    assert ph.is_protected(tmp_path / "a.json") is protected


def test_missing_and_broken_json_are_not_protected(tmp_path):
    (tmp_path / "b.json").write_text("{broken")
    assert not ph.is_protected(tmp_path / "a.json") and not ph.is_protected(tmp_path / "b.json")


def test_backups_of_two_runs_do_not_mix(tmp_path):
    source = labels(tmp_path / "a.json", "a.jpg")
    first = ph.Backup(tmp_path)
    assert not first.folder.exists()  # only when there is something to keep
    first.add(source)
    second = ph.Backup(tmp_path)
    second.add(source)
    assert first.folder != second.folder and (second.folder / "a.json").read_text() == source.read_text()
