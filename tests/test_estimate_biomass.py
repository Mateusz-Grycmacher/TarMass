import json
import queue
from argparse import Namespace

import numpy as np
import pandas as pd
import pytest

import estimate_biomass as eb
from keypoints_detector.morphometry import biomass

# a straight tardigrade 200 px long and 40 px wide; the scale bar is 100 px = 50 um, so 1 px = 0.5 um
AXIS = [[100 + 50 * i, 100] for i in range(5)]
KPTS = AXIS + [[220, 80], [220, 120]]
SCALE = {"um": 50.0, "bbox": [0, 0, 100, 10]}


def predicted(label):
    return {"bboxes": np.array([[90, 70, 310, 130]], dtype=float), "keypoints": np.array([KPTS], dtype=float),
            "labels": np.array([label])}


@pytest.mark.parametrize("label, heter", [(1, False), (2, True), (3, False), (4, True), (5, True)])
def test_calculate_mass(label, heter):
    df, _ = eb.calculate_mass(predicted(label), SCALE, "x.jpg")
    assert df["length"].iloc[0] == pytest.approx(100) and df["width"].iloc[0] == pytest.approx(20)
    assert df["biomass"].iloc[0] == pytest.approx(float(biomass(100.0, 20.0, heter)))


def test_calculate_mass_without_scale():
    q = queue.Queue()
    df, _ = eb.calculate_mass(predicted(1), {"um": 0.0, "bbox": []}, "x.jpg", queue=q)
    assert df.empty and "Empty scale bbox" in q.get()


def test_object_without_width_is_skipped():
    p = predicted(1)
    p["keypoints"][0, 6] = p["keypoints"][0, 5]
    df, _ = eb.calculate_mass(p, SCALE, "x.jpg")
    assert df.empty


def test_fit_spline_falls_back_to_the_box():
    q = queue.Queue()
    pts = eb.fit_spline([0, 0, 10, 20], np.zeros((7, 2)), 7, q)  # all keypoints at one place: no spline
    assert pts.tolist() == [[0, 0], [10, 20]] and "Bspline error" in q.get()


def test_run_calc_mass(tmp_path):
    ok = {"path": "/x/a.jpg", "scale_value": 50.0, "scale_bbox": [0, 0, 100, 10],
          "annotations": [{"label": 1, "bbox": [90, 70, 310, 130], "keypoints": KPTS}]}
    (tmp_path / "a.json").write_text(json.dumps(ok))
    (tmp_path / "b.json").write_text(json.dumps({"path": "/x/b.jpg", "annotations": ok["annotations"]}))  # no scale
    (tmp_path / "c.json").write_text("{broken")
    q = queue.Queue()
    eb.run_calc_mass(Namespace(output_dir=tmp_path), q, lambda: False)
    messages = [q.get() for _ in range(q.qsize())]
    results = pd.read_csv(tmp_path / "results.csv")
    assert list(results["img_path"]) == ["/x/a.jpg"] and results["length"].iloc[0] == pytest.approx(100)
    assert any("Skipping" in m for m in messages) and messages[-1].startswith("Mass calculation finished")


def test_identified_taxon_goes_to_the_results():
    p = predicted(1)
    p["identifications"] = [{"answers": [], "result": {"rank": "family", "name": "Macrobiotidae"}}]
    df, _ = eb.calculate_mass(p, SCALE, "x.jpg")
    assert df["taxon"].iloc[0] == "Macrobiotidae" and df["taxon_rank"].iloc[0] == "family"
    assert df["taxon_status"].iloc[0] == "experimental"
    df, _ = eb.calculate_mass(predicted(1), SCALE, "x.jpg")  # not identified
    assert df["taxon"].iloc[0] == "" and df["taxon_rank"].iloc[0] == ""
    assert eb.identified_taxon({"answers": [], "result": None}) == {"taxon": "", "taxon_rank": "", "taxon_status": ""}


@pytest.fixture
def detection(tmp_path, monkeypatch):
    """run_inference with a model that finds one tardigrade, in a folder with the photos a.jpg, a.png and b.TIF"""
    import cv2
    in_dir, out_dir = tmp_path / "in", tmp_path / "out"
    in_dir.mkdir()
    for name in ("a.jpg", "a.png", "b.TIF"):
        (in_dir / name).write_bytes(cv2.imencode(name[-4:].lower(), np.zeros((50, 60, 3), np.uint8))[1].tobytes())
    found = {"labels": np.array([6]), "bboxes": np.array([[90, 70, 310, 130]], float),
             "keypoints": np.array([KPTS], float), "scores": np.array([0.9])}
    monkeypatch.setattr(eb, "load_yolo", lambda: None)
    monkeypatch.setattr(eb, "predict_yolo", lambda model, img: found)

    def run(**options):
        q = queue.Queue()
        eb.run_inference(Namespace(input_dir=in_dir, output_dir=out_dir), q, lambda: False, "yolo", SCALE, **options)
        return "".join(q.get() for _ in range(q.qsize()))
    run.in_dir, run.out_dir = in_dir, out_dir
    return run


def test_detection_writes_a_json_for_every_photo(detection):
    detection()
    owners = {p.name: json.loads(p.read_text())["path"].split("/")[-1].split("\\")[-1]
              for p in detection.out_dir.glob("*.json")}
    assert owners == {"a.json": "a.jpg", "a.png.json": "a.png", "b.json": "b.TIF"}


def test_detection_again_keeps_the_corrections(detection):
    detection()
    path = detection.out_dir / "a.json"
    corrected = {**json.loads(path.read_text()), "annotations": [], "edited": True}
    path.write_text(json.dumps(corrected))
    messages = detection()
    assert json.loads(path.read_text()) == corrected and "1 corrected or reviewed photo(s) kept" in messages
    assert not (detection.out_dir / "backup").exists()

    messages = detection(redetect=True)
    assert len(json.loads(path.read_text())["annotations"]) == 1 and "replaced corrections" in messages
    copies = list((detection.out_dir / "backup").glob("*/*.json"))  # only of the corrected photo
    assert [c.name for c in copies] == ["a.json"] and json.loads(copies[0].read_text()) == corrected


def test_correction_made_during_the_detection_is_kept(detection, monkeypatch):
    detection()
    path = detection.out_dir / "b.json"
    original = eb.predict_yolo

    def correct_meanwhile(model, img):
        path.write_text(json.dumps({**json.loads(path.read_text()), "annotations": [], "edited": True}))
        return original(model, img)
    monkeypatch.setattr(eb, "predict_yolo", correct_meanwhile)
    assert "Corrections kept" in detection()
    assert json.loads(path.read_text())["annotations"] == []


def test_nothing_to_detect_does_not_load_the_model(detection, monkeypatch):
    detection()
    for path in detection.out_dir.glob("*.json"):
        path.write_text(json.dumps({**json.loads(path.read_text()), "reviewed": True}))
    monkeypatch.setattr(eb, "load_yolo", lambda: pytest.fail("loaded"))
    assert "No photos to detect" in detection()


def test_damaged_photo_does_not_stop_the_detection(detection):
    (detection.in_dir / "a.jpg").write_bytes(b"damaged")
    messages = detection()
    assert "a.jpg cannot be read" in messages and "Traceback" not in messages
    assert len(list(detection.out_dir.glob("*.json"))) == 2 and messages.rstrip().endswith("Inference finished.")
