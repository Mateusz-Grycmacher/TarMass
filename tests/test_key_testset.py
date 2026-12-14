"""The test set of the key (species_key/testset.py)"""
import json

import numpy as np
import pytest

from project.specimens import load_specimens, save_specimens, specimen_files
from species_key import VIEWS, KeyEngine, load_key
from species_key import testset as ts

LINEAGES = {
    "Macrobiotus": {"class": "Eutardigrada", "family": "Macrobiotidae", "genus": "Macrobiotus"},
    "Halobiotus": {"class": "Eutardigrada", "family": "Halobiotidae", "genus": "Halobiotus"},
    "Echiniscus": {"class": "Heterotardigrada", "family": "Echiniscidae", "genus": "Echiniscus"},
    "Batillipes": {"class": "Heterotardigrada", "family": "Batillipedidae", "genus": "Batillipes"},
}


@pytest.fixture(scope="module")
def key():
    return load_key()


@pytest.fixture
def datasets(tmp_path):
    taxa = {"annotate_eutar": ["Macrobiotus", "Macrobiotus hufelandi", "Macrobiotus", "Halobiotus", "Parachela"],
            "annotate_heter": ["Echiniscus testudo", "Batillipes"]}
    for name, names in taxa.items():
        (tmp_path / name).mkdir()
        images, annotations = [], []
        for i, taxon in enumerate(names):
            (tmp_path / name / f"{taxon}_{i}.JPG").write_bytes(b"photo")
            # the first two Macrobiotus are two photos of one observation
            images.append({"id": i, "file_name": f"{taxon}_{i}.JPG", "taxon": taxon, "source_page": f"{name}/{max(i, 1)}"})
            for size in (10, 30):
                annotations.append({"image_id": i, "bbox": [5, 5, size, size], "keypoints": [7, 8, 2] * 7})
        (tmp_path / name / "annotations.json").write_text(json.dumps({"images": images, "annotations": annotations}))
    return tmp_path


def test_build(datasets, tmp_path):
    out = tmp_path / "key_test"
    truth = ts.build(out, LINEAGES, 4, datasets)
    assert sorted(t["lineage"]["genus"] for t in truth.values()) == ["Echiniscus", "Halobiotus", "Macrobiotus", "Macrobiotus"]
    for name in truth:  # nothing in the folder of the photos tells the taxon
        text = (out / "photos" / f"{name}.json").read_text()
        annotation, = json.loads(text)["annotations"]
        assert annotation["bbox"] == [5, 5, 35, 35] and annotation["keypoints"] == [[7, 8]] * 7
        assert annotation["label"] == ts.PLACEHOLDER_LABEL and not any(genus in text for genus in LINEAGES)
    with pytest.raises(SystemExit):
        ts.build(out, LINEAGES, 4, datasets)
    assert len(ts.select([{"file_name": str(i), "taxon": "Halobiotus"} for i in range(9)], LINEAGES, 4)) == 4


def record(key, *answers):
    engine = KeyEngine(key)
    for trait, state in answers:
        engine.apply(trait, state)
    return engine.to_record()


def test_judge(key):
    plates = record(key, ("dorsal_plates", "present"))
    right = ts.judge(key, plates, LINEAGES["Echiniscus"])
    assert right["outcome"] == "right" and right["result"] == ("family", "Echiniscidae") and right["kept"]
    wrong = ts.judge(key, plates, LINEAGES["Macrobiotus"])
    assert wrong["outcome"] == "wrong" and wrong["contradicting"] == ["dorsal_plates"] and wrong["kept"] is False
    unknown = ts.judge(key, record(key, ("cephalic_cirri", "absent")), LINEAGES["Halobiotus"])
    assert unknown["outcome"] == "right" and unknown["result"][0] == "class" and unknown["in_key"] is False


def test_evaluate(key, datasets, tmp_path):
    out = tmp_path / "key_test"
    truth = ts.build(out, LINEAGES, 4, datasets)
    name = next(n for n, t in truth.items() if t["lineage"]["genus"] == "Echiniscus")
    path = out / "photos" / f"{name}.json"
    data = json.loads(path.read_text())
    data["annotations"][0]["identification"] = record(key, ("dorsal_plates", "present"))
    path.write_text(json.dumps(data))
    rows, total = ts.evaluate(key, out)
    assert list(rows) == [name] and total == 4
    assert "identified: 1 of 4 animals" in ts.summary(rows, total) and "right: 1 (family 1)" in ts.summary(rows, total)


def test_closeups(key, tmp_path):
    import cv2
    import yaml
    listing = yaml.safe_load(ts.CLOSEUPS.read_text(encoding="utf-8"))
    for item in listing["sets"]:
        assert item["photos"][0]["view"] == "whole" and listing["articles"][item["article"]]["license"] == "CC BY 4.0"
        for photo in item["photos"]:
            x1, y1, x2, y2 = photo["box"]
            assert photo["view"] in VIEWS and 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1

    genera = {ts.genus_of(item["taxon"]) for item in listing["sets"]}
    lineages = {g: {"class": "Eutardigrada", "genus": g} for g in genera}
    out = tmp_path / "key_closeups"
    truth = ts.build_closeups(out, lineages, listing, fetch=lambda *_: np.zeros((400, 600, 3), np.uint8))
    assert len(truth) == len(listing["sets"])
    animals = load_specimens(out / "results")  # as the app reads them
    assert [a.name for a in animals] == list(truth)
    assert not any(genus in (out / ts.CLOSEUP_GROUPS).read_text() for genus in genera)  # nothing tells the taxon
    for animal in animals:
        assert len(animal.record["photos"]) == len(truth[animal.id]["photos"])
        assert all(cv2.imread(str(f)) is not None for f in specimen_files(animal))
    assert not ts.evaluate(key, out)[0]  # no answers yet
    animals[0].record.update(record(key, ("cephalic_cirri", "absent")))
    save_specimens(out / "results", animals)
    rows, _ = ts.evaluate(key, out)
    assert rows[animals[0].id]["outcome"] == "right"
    with pytest.raises(SystemExit):
        ts.build_closeups(out, lineages, listing)
