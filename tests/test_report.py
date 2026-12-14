"""PDF report: generate_report on synthetic results (results.csv, per-image json and images)."""
import queue
from collections import namedtuple

import cv2
import numpy as np
import pandas as pd
import pytest
import ujson

pytest.importorskip("fpdf")
from report.report import free_corner, generate_report  # noqa: E402

Args = namedtuple("args", ["input_dir", "output_dir"])


def drain(q):
    out = []
    while not q.empty():
        out.append(q.get())
    return "".join(out)


@pytest.fixture
def icon(tmp_path):
    path = tmp_path / "icon.png"
    cv2.imwrite(str(path), np.full((32, 32, 3), 200, np.uint8))
    return path


def make_dataset(tmp_path, with_json=True, scale_of=lambda k: [500, 350, 590, 390]):
    in_dir, out_dir = tmp_path / "in", tmp_path / "out"
    in_dir.mkdir()
    out_dir.mkdir()
    rows = []
    rng = np.random.default_rng(0)
    for k in range(2):
        img_path = in_dir / f"img{k}.jpg"
        cv2.imwrite(str(img_path), np.full((400, 600, 3), 128, np.uint8))
        annotations = []
        for i in range(3):
            x = 50 + 150 * i
            pts = [[x + 10 * j, 100 + 5 * j] for j in range(5)] + [[x + 20, 95], [x + 20, 115]]
            annotations.append({"bbox": [x - 5, 90, x + 55, 130], "label": 1 + i % 3, "keypoints": pts})
            rows.append({"img_path": str(img_path), "id": i, "class": ["eutar_bla", "heter_ech", "eutar_tra"][i],
                         "length": 200 + rng.normal(0, 20), "width": 50 + rng.normal(0, 5),
                         "biomass": 0.3 + rng.normal(0, 0.05), "fitted_points": str(pts[:5])})
        if with_json:
            with (out_dir / f"img{k}.json").open("w") as f:
                ujson.dump({"scale_value": 100, "scale_bbox": scale_of(k), "annotations": annotations,
                            "inference": {"version": "1.1.0", "model": "yolo_hrnet", "skeleton_prior": True,
                                          "scale_method": "classifier"}}, f)
    pd.DataFrame(rows).to_csv(out_dir / "results.csv", index=False)
    return Args(in_dir, out_dir)


def test_report_generated(tmp_path, icon):
    args = make_dataset(tmp_path)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    report = args.output_dir / "report"
    pdf = report / "BiomassReport.pdf"
    assert pdf.is_file() and pdf.read_bytes().startswith(b"%PDF")
    assert sorted(p.name for p in (report / "images").iterdir()) == ["img0_results.jpg", "img1_results.jpg"]
    summary = pd.read_csv(report / "summary_per_photo.csv")
    assert list(summary["photo"]) == ["img0.jpg", "img1.jpg"] and list(summary["measured"]) == [3, 3]
    assert summary["biomass_ug"].sum() == pytest.approx(pd.read_csv(args.output_dir / "results.csv")["biomass"].sum())
    assert "Report generated" in drain(q)


def test_photo_without_scale_is_listed(tmp_path, icon):
    # its tardigrades are not in results.csv (the measurement skips the photo)
    args = make_dataset(tmp_path, scale_of=lambda k: [500, 350, 590, 390] if k == 0 else [])
    results = pd.read_csv(args.output_dir / "results.csv")
    results[results["img_path"].str.endswith("img0.jpg")].to_csv(args.output_dir / "results.csv", index=False)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    summary = pd.read_csv(args.output_dir / "report/summary_per_photo.csv")
    assert summary["scale_um"].isna().tolist() == [False, True] and list(summary["measured"]) == [3, 0]
    assert "[Error!]" not in drain(q)


def test_report_of_one_tardigrade_and_results_of_an_older_version(tmp_path, icon):
    args = make_dataset(tmp_path)
    results = pd.read_csv(args.output_dir / "results.csv").iloc[:1]
    results[["img_path", "id", "class", "length", "width", "biomass", "fitted_points"]].to_csv(
        args.output_dir / "results.csv", index=False)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    assert (args.output_dir / "report/BiomassReport.pdf").is_file() and "Report generated" in drain(q)


def test_report_regenerated_over_old_one(tmp_path, icon):
    args = make_dataset(tmp_path)
    generate_report(args, icon, queue.Queue(), lambda: False)
    (args.output_dir / "report" / "stale.txt").write_text("x")
    generate_report(args, icon, queue.Queue(), lambda: False)
    assert not (args.output_dir / "report" / "stale.txt").exists()


def test_missing_json_is_skipped(tmp_path, icon):
    args = make_dataset(tmp_path, with_json=False)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    msgs = drain(q)
    assert "Report generated" in msgs and msgs.count("Skipping") == 2


@pytest.mark.parametrize("content", [None, "", "img_path,id,class,length,width,biomass,fitted_points\n"])
def test_no_results(tmp_path, icon, content):
    args = Args(tmp_path / "in", tmp_path / "out")
    args.input_dir.mkdir()
    args.output_dir.mkdir()
    if content is not None:
        (args.output_dir / "results.csv").write_text(content)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    assert "No measurements" in drain(q)
    assert not (args.output_dir / "report" / "BiomassReport.pdf").exists()


def test_stop_flag(tmp_path, icon):
    args = make_dataset(tmp_path)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: True)
    assert "Processing stopped" in drain(q)
    assert not list((args.output_dir / "report" / "images").iterdir())


def test_panel_goes_to_the_free_corner():
    # a tardigrade in the top left corner: the panel goes to the top right one
    assert free_corner((1000, 800), [(0, 0, 300, 200)], (250, 150)) == (750, 0)
    assert free_corner((1000, 800), [], (250, 150)) == (0, 0)


def test_report_of_a_folder_with_polish_letters(tmp_path, icon):
    folder = tmp_path / "zdjęcia łódź"
    folder.mkdir()
    args = make_dataset(folder)
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    assert (args.output_dir / "report/BiomassReport.pdf").stat().st_size > 1000
    assert "[Error!]" not in drain(q)


def test_report_lists_the_identified_taxa(tmp_path, icon, monkeypatch):
    from report import pdf as report_pdf
    args = make_dataset(tmp_path)
    df = pd.read_csv(args.output_dir / "results.csv")
    df["taxon"], df["taxon_rank"] = ["Macrobiotidae", "", "Milnesium", "Macrobiotidae", "", ""], \
        ["family", "", "genus", "family", "", ""]
    df.to_csv(args.output_dir / "results.csv", index=False)
    tables = []
    original = report_pdf.ReportPDF.table
    monkeypatch.setattr(report_pdf.ReportPDF, "table",
                        lambda self, header, rows, *a, **k: (tables.append((header, rows)), original(self, header, rows, *a, **k))[1])
    generate_report(args, icon, queue.Queue(), lambda: False)
    taxa = next(rows for header, rows in tables if header[0] == "taxon")
    assert [r[:2] for r in taxa] == [["Macrobiotidae (family)", 2], ["Milnesium (genus)", 1]]


def test_report_without_identifications_has_no_taxa_table(tmp_path, icon, monkeypatch):
    from report import pdf as report_pdf
    args = make_dataset(tmp_path)  # results.csv of an older version: no taxon columns
    headings = []
    original = report_pdf.ReportPDF.heading
    monkeypatch.setattr(report_pdf.ReportPDF, "heading", lambda self, text: (headings.append(text), original(self, text))[1])
    generate_report(args, icon, queue.Queue(), lambda: False)
    assert "Per group" in headings and not any("taxa" in h for h in headings)


def report_of(args, icon):
    q = queue.Queue()
    generate_report(args, icon, q, lambda: False)
    return drain(q), pd.read_csv(args.output_dir / "report/summary_per_photo.csv")


def test_measurements_are_found_after_the_folder_is_moved(tmp_path, icon):
    args = make_dataset(tmp_path)
    moved = tmp_path / "moved"
    args.input_dir.rename(moved)
    _, summary = report_of(Args(moved, args.output_dir), icon)
    assert list(summary["measured"]) == [3, 3]


def test_photo_of_the_same_name_in_another_folder_has_no_measurements(tmp_path, icon):
    args = make_dataset(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    cv2.imwrite(str(other / "img0.jpg"), np.zeros((300, 500, 3), np.uint8))
    _, summary = report_of(Args(other, args.output_dir), icon)
    assert list(summary["measured"]) == [0]


def test_warning_when_a_photo_was_corrected_after_the_measurement(tmp_path, icon, monkeypatch):
    import os
    from report import pdf as report_pdf
    args = make_dataset(tmp_path)
    measured = (args.output_dir / "results.csv").stat().st_mtime
    for k in range(2):
        os.utime(args.output_dir / f"img{k}.json", (measured - 5, measured - 5))
    assert "after 'Measure'" not in report_of(args, icon)[0]
    os.utime(args.output_dir / "img1.json", (measured + 5, measured + 5))
    texts = []
    original = report_pdf.ReportPDF.multi_cell
    monkeypatch.setattr(report_pdf.ReportPDF, "multi_cell",
                        lambda self, w, h, text, *a, **k: (texts.append(text), original(self, w, h, text, *a, **k))[1])
    assert "1 photo(s) were corrected or detected again after 'Measure'" in report_of(args, icon)[0]
    assert any("out of date: img1" in text for text in texts)


def test_report_of_a_turned_photo_and_of_two_photos_of_one_name(tmp_path, icon):
    from PIL import Image
    args = make_dataset(tmp_path)
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (600, 400)).save(args.input_dir / "img0.jpg", exif=exif)  # shown 400 x 600
    Image.new("RGB", (600, 400)).save(args.input_dir / "img0.png")
    js = ujson.load((args.output_dir / "img0.json").open())
    for name, target in (("img0.jpg", "img0.json"), ("img0.png", "img0.png.json")):
        (args.output_dir / target).write_text(ujson.dumps({**js, "path": str(args.input_dir / name)}))
    report_of(args, icon)
    images = args.output_dir / "report/images"
    assert Image.open(images / "img0_results.jpg").size == (400, 600)
    assert Image.open(images / "img0.png_results.jpg").size == (600, 400)
