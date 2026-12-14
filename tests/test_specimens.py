"""The identified animals in the results folder (project/specimens.py)"""
import csv
import json
import shutil

import pytest

from project import specimens as sp


@pytest.fixture
def photos(tmp_path):
    folder = tmp_path / "photos"
    for name in ("a_claws.jpg", "a_mouth.jpg", "b/1.JPG", "c/1.png", "c/2.png", "empty/notes.txt"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"photo")
    return folder


def test_round_trip_and_moved_folder(photos, tmp_path):
    results = tmp_path / "results"
    results.mkdir()
    assert sp.load_specimens(results) == []
    outside = tmp_path / "other.jpg"
    outside.write_bytes(b"photo")
    files = [photos / "a_claws.jpg", photos / "a_mouth.jpg", photos / "a_mouth.jpg", outside]
    animal = sp.new_specimen(sp.free_name([]), files, photos)
    assert [(p["file"], p["view"]) for p in animal.record["photos"]] == [
        ("a_claws.jpg", "claws"), ("a_mouth.jpg", "mouth"), (str(outside.resolve()), "whole")]
    sp.save_specimens(results, [animal])
    assert sp.load_specimens(results) == [animal] and sp.free_name([animal]) == "Animal 2"
    assert not list(results.glob("*.json"))  # the measurement reads every json of the results folder

    assert sp.photos_folder(animal, tmp_path) == photos
    moved = tmp_path / "moved"
    shutil.move(photos, moved)
    assert sp.photos_folder(animal, moved) == moved
    assert sp.specimen_files(animal, moved)[0] == moved / "a_claws.jpg"
    (moved / "a_mouth.jpg").unlink()
    assert sp.photos_folder(animal, moved) == photos  # one photo of the same name may be of another animal


@pytest.mark.parametrize("text", ["", "{", "[]", '{"schema_version": 1}', '{"schema_version": 99, "specimens": []}'])
def test_unreadable_file_is_an_error(tmp_path, text):
    path = sp.specimens_path(tmp_path)
    path.parent.mkdir()
    path.write_text(text)
    with pytest.raises(sp.SpecimensError):
        sp.load_specimens(tmp_path)


def test_folder_groups(photos):
    assert [(n, len(f)) for n, f in sp.folder_groups(photos)] == [("photos", 2)]
    for name in ("a_claws.jpg", "a_mouth.jpg"):
        (photos / name).unlink()
    assert [(n, len(f)) for n, f in sp.folder_groups(photos)] == [("b", 1), ("c", 2)]
    assert sp.folder_groups(photos / "empty") == []


def test_detected_tardigrades(photos, tmp_path):
    photo, labels = photos / "a_claws.jpg", tmp_path / "a_claws.json"
    record = {"answers": [1], "result": {"rank": "genus", "name": "Milnesium"}}
    labels.write_text(json.dumps({"path": str(photo), "annotations": [
        {"bbox": [0, 0, 1, 1]}, {"bbox": [0, 0, 9, 9], "identification": record}]}))
    (tmp_path / "a_mouth.json").write_text("{broken")
    found, = sp.detected_tardigrades(sorted(photos.glob("*.jpg")), tmp_path)
    assert (found.index, found.record, found.name) == (1, record, "a_claws.jpg, tardigrade 2")
    sp.save_detected(found, None)
    assert sp.detected_tardigrades([photo], tmp_path) == []
    labels.write_text(json.dumps({"annotations": [{"bbox": [0, 0, 9, 9]}]}))  # detected again
    with pytest.raises(sp.SpecimensError):
        sp.save_detected(found, record)


def test_export(photos, tmp_path):
    animal = sp.new_specimen("Żółty; 1", [photos / "a_claws.jpg"], photos)
    animal.record.update(answers=[1, 2], result={"rank": "genus", "name": "Milnesium"}, key_version="0.3.0",
                         candidates=[{"name": "Milnesium", "rank": "genus", "share": 0.9}])
    detected = sp.DetectedTardigrade(photos / "a_mouth.jpg", tmp_path / "x.json", 0, [], {"answers": [], "result": None})
    with open(sp.export_table(tmp_path, [animal, detected]), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["animal"] == "Żółty; 1" and rows[0]["taxon"] == "Milnesium" and rows[0]["candidates"] == "Milnesium 90%"
    assert rows[1]["detected_on"] == "a_mouth.jpg" and rows[1]["tardigrade"] == "1" and rows[1]["taxon"] == ""
    assert [r["taxon_status"] for r in rows] == ["experimental", ""]


def test_result_text():
    assert sp.result_text(None) == "not identified"
    assert sp.result_text({"answers": [1]}) == "1 answer, no common taxon yet"
    assert sp.result_text({"answers": [1], "result": {"rank": "genus", "name": "Milnesium"}}) == "genus Milnesium"
