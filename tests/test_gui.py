"""The application window, offscreen (needs PyQt5 with QtWebEngine)."""
import json
import os
import sys
import types
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
pytest.importorskip("PyQt5.QtWebEngineWidgets")
try:
    import report.report  # noqa: F401
except ImportError:  # the report needs fpdf2, not the window
    sys.modules["report.report"] = types.SimpleNamespace(generate_report=lambda *args: None)
try:
    import estimate_biomass  # noqa: F401
except ImportError:  # the models (torch, ultralytics) are not needed for the window
    sys.modules["estimate_biomass"] = types.SimpleNamespace(run_inference=lambda *args: None,
                                                            run_calc_mass=lambda *args: None)

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt5.QtWidgets import QApplication, QFileDialog, QStyleOptionGraphicsItem  # noqa: E402


@pytest.fixture(scope="module")
def window():
    cv2 = pytest.importorskip("cv2")
    os.chdir(os.path.join(os.path.dirname(__file__), "..", "src"))  # the app is started from src/
    import run_gui_app
    app = QApplication.instance() or QApplication(sys.argv)
    w = run_gui_app.MainWindow()
    yield w, run_gui_app, cv2
    w.close()
    app.processEvents()


def test_models(window):
    w, *_ = window
    names = [w.detectionComboBox.itemText(i) for i in range(w.detectionComboBox.count())]
    assert [w.models_names[n] for n in names] == ["yolo", "yolo_hrnet", "yolo_dinov2"]


def test_nothing_to_save_before_an_image_is_opened(window):
    w, *_ = window
    w.next_image()
    w.previous_image()
    w.save_points()


def test_correction_tool_uses_the_save_directory(window, tmp_path, monkeypatch):
    w, _, cv2 = window
    img_dir, out_dir = tmp_path / "images", tmp_path / "out"
    img_dir.mkdir()
    out_dir.mkdir()
    for k in range(2):
        cv2.imwrite(str(img_dir / f"{k}.jpg"), np.zeros((300, 400, 3), dtype=np.uint8))
        scale = {"scale_bbox": [10, 10, 110, 20], "scale_value": 200.0} if k else {"scale_bbox": [], "scale_value": 0.0}
        ann = {"label": 1, "bbox": [50, 50, 150, 100], "keypoints": [[60 + 20 * i, 75] for i in range(5)] + [[110, 60], [110, 90]]}
        (out_dir / f"{k}.json").write_text(json.dumps({"path": str(img_dir / f"{k}.jpg"), **scale, "annotations": [ann]}))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(img_dir)))
    w.select_folder_in()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(out_dir)))
    w.select_folder_out()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    w.select_folder_in()  # cancelled: the directories stay
    assert w._folder_path_in == img_dir and w._folder_path_out == out_dir and len(w.images_paths) == 2
    from gui.utils import TardigradeItem
    for row in range(2):  # the first one without a scale
        w.imagesListWidget.setCurrentRow(row)
        w.open_image()
        assert sum(isinstance(i, TardigradeItem) for i in w.scene.items()) == 1
        w.save_points()
        saved = json.loads((out_dir / f"{row}.json").read_text())
        assert len(saved["annotations"]) == 1 and "scale_value" in saved and "scale_bbox" in saved
    assert not list(img_dir.glob("*.json"))


def test_worker_error_frees_the_buttons(window, monkeypatch):
    w, run_gui_app, _ = window

    def fail(*args):
        raise RuntimeError("weights not found")
    monkeypatch.setattr(run_gui_app, "run_inference", fail)
    w.stop_flag = False
    w.inference_worker(lambda: False)
    assert w.stop_flag and not w.stop_proc_threads_flag


def test_every_class_has_a_colour(window):
    w, *_ = window
    from gui.theme import PALETTES
    assert all(set(palette) == set(w.category_names.values()) for palette in PALETTES.values())
    assert all(len(set(palette.values())) == len(palette) for palette in PALETTES.values())


def test_names_in_the_lists_are_known(window):
    w, *_ = window
    for box, names in ((w.scaleComboBox, w.scale_methods), (w.interpolationComboBox, w.interpolation_methods),
                       (w.detectionComboBox, w.models_names)):
        assert [box.itemText(i) for i in range(box.count())] == list(names)
    from gui.utils import InstanceWindow
    dialog = InstanceWindow(str(w.find_file_dir("src/gui/instance_window.ui")))
    box = dialog.comboBox
    assert {box.itemText(i) for i in range(box.count())} == set(w.category_names)
    assert w.spline_interpolation_algorithm == "quadratic" and w.scale_method == "classifier"


def test_buttons_and_progress_follow_the_work(window):
    w, *_ = window
    w.set_running("Measuring")
    assert not w.calculateButton.isEnabled() and w.stopButton.isEnabled()
    w.textbox_print_msg("[2/5] Mass calculated: a.jpg\n")
    assert (w.progress_bar.value(), w.progress_bar.maximum()) == (2, 5)
    w.calc_mass_worker(lambda: False)  # ends, with an error or not
    QApplication.processEvents()
    assert w.calculateButton.isEnabled() and not w.stopButton.isEnabled() and w.status_label.text() == "Ready"


def test_label_change_recolours_the_object(window):
    w, *_ = window
    rect = w.create_tardigrade("eutar_bla", [10, 10, 60, 60], [[20 + 5 * i, 30] for i in range(7)], 1)
    label = rect.data(1).get_label()
    w.recolour(label, "heter_ech")
    colour = w.colours["heter_ech"].lower()
    assert rect.pen().color().name() == colour and label.defaultTextColor().name() == colour
    assert all(pt.childItems()[0].brush().color().name() == colour for pt in rect.data(1).get_keypoints())


def test_next_opens_the_first_photo_first(window, tmp_path, monkeypatch):
    w, _, cv2 = window
    for k in range(2):
        cv2.imwrite(str(tmp_path / f"{k}.jpg"), np.zeros((30, 40, 3), dtype=np.uint8))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    w.select_folder_in()
    w.next_image()
    assert w.current_image == 0 and not w.first_image and w.photosCountLabel.text() == "1 / 2"
    w.next_image()
    assert w.photosCountLabel.text() == "2 / 2"


def test_scale_pixels(window, tmp_path, monkeypatch):
    w, _, cv2 = window
    for k in range(2):
        cv2.imwrite(str(tmp_path / f"{k}.jpg"), np.zeros((300, 400, 3), dtype=np.uint8))
        bbox = [10.5, 10, 110.5, 20] if k else []  # the first photo without a scale
        (tmp_path / f"{k}.json").write_text(json.dumps({"path": str(tmp_path / f"{k}.jpg"), "scale_bbox": bbox,
                                                        "scale_value": 200.0 if k else 0.0, "annotations": []}))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    w.select_folder_in()
    w.select_folder_out()

    def saved(k):
        w.save_points()
        data = json.loads((tmp_path / f"{k}.json").read_text())
        x1, y1, x2, y2 = data["scale_bbox"] or [0, 0, 0, 0]
        return data["scale_value"], max(x2 - x1, y2 - y1)

    w.next_image()
    assert w.scalePixelsSpinBox.value() == 0 and saved(0)[1] == 0
    w.scaleSpinBox.setValue(500)
    w.scalePixelsSpinBox.setValue(120)
    assert saved(0) == (500, pytest.approx(120))
    w.scaleSpinBox.setValue(0.25)
    w.scaleUnitComboBox.setCurrentText("mm")
    assert saved(0)[0] == pytest.approx(250)
    w.next_image()
    assert w.scaleUnitComboBox.currentText() == "µm" and w.scaleSpinBox.value() == 200
    assert w.scalePixelsSpinBox.value() == 100 and saved(1) == (200, pytest.approx(100))  # opening changes nothing
    w.scalePixelsSpinBox.setValue(6)  # shorter than the height of the box
    assert saved(1)[1] == pytest.approx(6)
    w.scalePixelsSpinBox.setValue(0)
    assert saved(1)[1] == 0 and w.scale_item() is None


def test_number_box_takes_a_point_and_a_comma(window):
    from gui.utils import NumberSpinBox
    box = NumberSpinBox()
    box.setDecimals(4)
    box.setMaximum(1000)
    for text in ("0.5", "0,5"):
        box.setValue(0)
        assert box.validate(text, 3)[0] == 2
        assert box.valueFromText(text) == 0.5
    box.setValue(500)
    assert box.text() == "500"


def test_classes_of_the_window_are_the_annotation_classes(window):
    w, *_ = window
    import keypoints_detector.config as cfg
    from gui.theme import CLASS_COLOURS
    names = list(w.category_names.values())
    assert names[:-1] == cfg.ANNOTATION_CLASSES[1:] and names[-1] == "scale"
    assert all(name in CLASS_COLOURS for name in names)


def test_class_label_is_black_or_white_on_the_colour_of_the_class(window):
    w, *_ = window
    from gui.theme import halo_colour
    from gui.utils import LabelItem
    rect = w.create_tardigrade("heter_ech", [10, 10, 60, 60], [[20 + 5 * i, 30] for i in range(7)], 1)
    label = rect.data(1).get_label()
    assert isinstance(label, LabelItem)
    image = QImage(200, 60, QImage.Format_RGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    label.paint(painter, QStyleOptionGraphicsItem())
    painter.end()
    box = label.boundingRect()
    colour = w.colours["heter_ech"]
    assert image.pixelColor(3, int(box.height() / 2)).name() == colour.lower()
    text = halo_colour(colour).name()  # black on the bright red
    assert any(image.pixelColor(x, int(box.height() / 2)).name() == text for x in range(int(box.width())))


def test_logo_in_the_menu_bar(window):
    w, *_ = window
    assert w.menuBar().cornerWidget(Qt.TopLeftCorner) is w.logo and not w.logo.pixmap().isNull()


def test_skeleton_prior_box_only_for_top_down_models_and_passed_to_the_inference(window, monkeypatch):
    w, run_gui_app, _ = window
    for name, model in w.models_names.items():
        w.detectionComboBox.setCurrentText(name)
        assert w.structuredBox.isHidden() == (model not in ("yolo_hrnet", "yolo_dinov2"))
    w.detectionComboBox.setCurrentText("YOLO26 + HRNet")
    assert w.structuredBox.isChecked() and w.structured_decoding
    calls = []
    monkeypatch.setattr(run_gui_app, "run_inference", lambda *args: calls.append(args))
    w.structuredBox.setChecked(False)
    w.stop_flag = False
    w.inference_worker(lambda: False)
    assert calls[0][3] == "yolo_hrnet" and calls[0][6] is False and calls[0][7] is False
    w.structuredBox.setChecked(True)
    w.detectionComboBox.setCurrentIndex(0)


def drawing_started(w, monkeypatch):
    """'Add object' and the first click: the new tardigrade follows the mouse."""
    from PyQt5.QtCore import QEvent, QPoint, QPointF
    from PyQt5.QtGui import QMouseEvent
    click = QMouseEvent(QEvent.MouseButtonPress, QPointF(QPoint(60, 60)), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    w.window = types.SimpleNamespace(comboBox=types.SimpleNamespace(currentText=lambda: "Eutardigrada"))
    w.create_instance_flag, w.follow_mouse_flag = True, False
    w.eventFilter(w.graphicsView.viewport(), click)
    assert w.follow_mouse_flag and w.memory_item is not None


def mouse_move(w):
    from PyQt5.QtCore import QEvent, QPoint, QPointF
    from PyQt5.QtGui import QMouseEvent
    move = QMouseEvent(QEvent.MouseMove, QPointF(QPoint(90, 80)), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    w.eventFilter(w.graphicsView.viewport(), move)


@pytest.mark.parametrize("interrupt", ["next image", "delete"])
def test_drawing_interrupted_by_another_image_or_delete(window, tmp_path, monkeypatch, interrupt):
    w, _, cv2 = window
    img_dir = tmp_path / "images"
    img_dir.mkdir()
    for k in range(2):
        cv2.imwrite(str(img_dir / f"{k}.jpg"), np.zeros((300, 400, 3), dtype=np.uint8))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(img_dir)))
    w.select_folder_in()
    w.select_folder_out()
    w.imagesListWidget.setCurrentRow(0)
    w.open_image()
    drawing_started(w, monkeypatch)
    import gc
    if interrupt == "next image":
        w.next_image()
        gc.collect()  # the scene of the previous image and its objects are gone
    else:
        w.memory_item.get_rectangle().setSelected(True)
        w.delete_selected()
    mouse_move(w)  # was: RuntimeError: wrapped C/C++ object of type QGraphicsRectItem has been deleted
    assert not w.follow_mouse_flag and not w.create_instance_flag and w.memory_item is None


def test_outline_contrasts_with_the_colour():
    from gui.theme import PALETTES, halo_colour
    from PyQt5.QtGui import QColor
    for palette in PALETTES.values():
        for colour in palette.values():
            assert abs(halo_colour(colour).lightnessF() - QColor(colour).lightnessF()) >= 0.4


def test_palette_choice_recolours_the_photo(window, tmp_path, monkeypatch):
    w, _, cv2 = window
    from gui.theme import PALETTES
    from gui.utils import TardigradeItem
    img_dir = tmp_path / "images"
    img_dir.mkdir()
    for k in range(2):
        cv2.imwrite(str(img_dir / f"{k}.jpg"), np.zeros((300, 400, 3), np.uint8))
        ann = {"label": 3, "bbox": [50, 50, 150, 100],
               "keypoints": [[60 + 20 * i, 75] for i in range(5)] + [[110, 60], [110, 90]]}
        (img_dir / f"{k}.json").write_text(json.dumps({"path": str(img_dir / f"{k}.jpg"), "scale_bbox": [10, 10, 110, 20],
                                                       "scale_value": 200.0, "annotations": [ann]}))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(img_dir)))
    w.select_folder_in()
    w.select_folder_out()
    assert [w.colourComboBox.itemText(i) for i in range(w.colourComboBox.count())] == list(PALETTES)
    assert w.colourComboBox.currentText() == "Bright" and w.colours is PALETTES["Bright"]
    w.imagesListWidget.setCurrentRow(0)
    w.open_image()
    try:
        for name in PALETTES:
            w.colourComboBox.setCurrentText(name)
            tard = next(i for i in w.scene.items() if isinstance(i, TardigradeItem))
            colour = PALETTES[name][tard.get_label().toPlainText()].lower()
            assert tard.get_rectangle().pen().color().name() == colour
            assert all(pt.childItems()[0].brush().color().name() == colour for pt in tard.get_keypoints())
            assert w.scale_item().pen().color().name() == PALETTES[name]["scale"].lower()
            assert PALETTES[name]["eutar_tra"].lower() in w.legend.text().lower()
        w.next_image()  # the chosen palette stays for the other photos
        tard = next(i for i in w.scene.items() if isinstance(i, TardigradeItem))
        assert tard.get_rectangle().pen().color().name() == PALETTES[name]["eutar_tra"].lower()
    finally:
        w.colourComboBox.setCurrentText("Bright")


def test_objects_are_drawn_in_two_colours(window):
    """Every line and keypoint has the colour of its class and black or white, seen on any photo."""
    w, *_ = window
    rect = w.create_tardigrade("eutar_tra", [20, 20, 180, 60], [[40 + 25 * i, 40] for i in range(5)] + [[120, 28], [120, 52]], 1)
    tard = rect.data(1)
    colour = w.colours["eutar_tra"].lower()
    for background in (Qt.white, Qt.black):
        image = QImage(200, 80, QImage.Format_RGB32)
        image.fill(background)
        painter = QPainter(image)
        rect.paint(painter, QStyleOptionGraphicsItem())
        tard.get_keypoints()[0].childItems()[0].paint(painter, QStyleOptionGraphicsItem())
        painter.end()
        top = {image.pixelColor(x, 20).name() for x in range(25, 175)}
        assert colour in top and len(top - {colour, QColor(background).name()}) <= 3  # its colour and black or white
        assert {"#000000", colour} <= top or {"#ffffff", colour} <= top
        ring = [image.pixelColor(int(40 + dx), 40).lightness() for dx in (-4, -3, -2, 2, 3, 4)]
        assert min(ring) < 40 or max(ring) > 215  # black or white around the keypoint


def widest(widget, depth=0):
    """The widest children, for the message of a failed test"""
    from PyQt5.QtWidgets import QWidget
    rows = []
    for child in widget.findChildren(QWidget):
        if child.isVisibleTo(widget):
            rows.append((child.minimumSizeHint().width(), child.width(), type(child).__name__, child.objectName(),
                         getattr(child, "text", lambda: "")()[:40] if callable(getattr(child, "text", None)) else ""))
    return f"font {widget.font().family()} {widget.font().pointSizeF()}; " + "; ".join(map(str, sorted(rows)[-40:]))


def test_window_fits_a_small_screen(window):
    w, *_ = window
    w.tabWidget.setCurrentWidget(w.identificationTab)  # with its panel loaded
    assert "experimental" in w.tabWidget.tabText(w.tabWidget.currentIndex())
    assert w.minimumSizeHint().width() <= 1280, widest(w)  # the default width of the window
    assert w.minimumSizeHint().height() <= 690  # 90 % of a screen of 768 px
    w.tabWidget.setCurrentWidget(w.controlTab)


def test_manual_page_from_the_disk_or_online(tmp_path):
    from gui.help_window import ONLINE, manual_url
    (tmp_path / "correcting.html").write_text("<html></html>")
    url = manual_url("correcting", "the-scale", [tmp_path / "missing", tmp_path])
    assert url.isLocalFile() and Path(url.toLocalFile()) == tmp_path / "correcting.html" and url.fragment() == "the-scale"
    assert manual_url("models", dirs=[tmp_path]).toString() == ONLINE + "models.md"  # not built


def test_every_page_of_the_manual_is_in_its_navigation():
    yaml = pytest.importorskip("yaml")
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    config = yaml.safe_load((root / "mkdocs.yml").read_text().replace("!!python", "#"))
    nav = {page for item in config["nav"] for page in item.values()}
    assert nav == {p.name for p in (root / "docs/manual").glob("*.md")}
    for page in ("quick-start", "correcting"):  # opened by F1
        assert f"{page}.md" in nav


def test_f1_opens_the_page_of_the_bookmark(window, monkeypatch):
    w, *_ = window
    pages = []
    monkeypatch.setattr(w.help_window, "open", lambda page="index", anchor="": pages.append(page))
    for tab in (w.controlTab, w.correctionToolTab, w.identificationTab):
        w.tabWidget.setCurrentWidget(tab)
        w.open_context_help()
    w.open_help()
    assert pages == ["quick-start", "correcting", "identifying", "index"]
    w.tabWidget.setCurrentWidget(w.controlTab)


def test_folder_dialogs_open_in_the_chosen_folder_or_the_users_folder(window, tmp_path):
    """Never in the current directory, which is the folder of the program when the app is installed"""
    w, _, _ = window
    from pathlib import Path
    assert w.dialog_dir(tmp_path, None) == str(tmp_path)
    assert w.dialog_dir(None, tmp_path) == str(tmp_path)
    assert w.dialog_dir(tmp_path / "removed", None) != str(tmp_path / "removed")
    start = Path(w.dialog_dir(None, None))
    assert start.is_dir() and start != Path.cwd()


def test_splash_screen_before_the_main_window():
    from gui.splash import create_app, icon_path, show_splash
    app = create_app()
    assert create_app() is app  # created once
    splash = show_splash(app, "1.1.0")
    assert splash.isVisible() and icon_path().name == "tarmass_icon.png"
    splash.close()
    # as in packaging/tarmass_entry.py: the app is not kept by the caller, and the splash screen must survive it
    import gc
    from PyQt5 import sip
    splash = show_splash(create_app(), "1.1.0")
    gc.collect()
    assert not sip.isdeleted(splash) and splash.isVisible()
    splash.close()


def identification_panel(record=None):
    from PyQt5.QtGui import QPixmap
    from gui.identification_panel import IdentificationPanel
    from species_key import load_key
    pixmap = QPixmap(200, 100)
    pixmap.fill(QColor("white"))
    panel = IdentificationPanel(load_key())
    panel.open_record(record, pixmap=pixmap)
    return panel


def tick(window, *states):
    for i in range(window.statesList.count()):
        item = window.statesList.item(i)
        item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in states else Qt.Unchecked)


def answered_traits(panel):
    """Traits with a tick in the list"""
    from gui.identification_panel import TRAIT_STATE
    rows = (panel.traitsList.item(i) for i in range(panel.traitsList.count()))
    return [row.data(Qt.UserRole) for row in rows if row.data(TRAIT_STATE) == "answered"]


def test_identification_panel_walks_the_key(window):
    win = identification_panel()
    assert win.traitsList.currentItem().text().endswith("\nsuggested")
    assert not win.answerButton.isEnabled() and not win.undoButton.isEnabled()
    assert win.candidatesTable.rowCount() == len(win.key.taxa)
    assert win.record() is None  # nothing answered

    trait = win.current_trait().id
    win.skip()  # the suggested trait cannot be seen
    assert "cannot see" in win.trait_item(trait).text() and win.current_trait().id != trait
    win.undo()
    assert win.current_trait().id == trait and not answered_traits(win)

    win.choose_trait("claws")
    tick(win, "none")
    assert win.answerButton.isEnabled()
    win.answer()
    names = {win.candidatesTable.item(r, 0).text() for r in range(win.candidatesTable.rowCount())}
    assert {"Apodibius", "Necopinatum"} <= names and "Milnesium" not in names
    assert win.trait_item("claws").text() == "Claws on the legs\nnone" and answered_traits(win) == ["claws"]
    assert win.current_trait() is None  # only two clawless genera are left, told apart by their mouth parts

    win.choose_trait("ventral_lamina")
    tick(win, "present")
    win.confidenceComboBox.setCurrentIndex(1)  # probably
    win.answer()
    assert win.resultLabel.text().startswith(("Result:", "So far:"))
    assert win.candidatesTable.item(0, 0).text() == "Apodibius"
    assert "Apodibius" in win.evidenceLabel.text()
    record = win.record()
    assert [a["trait"] for a in record["answers"]] == ["claws", "ventral_lamina"]
    assert record["answers"][1]["confidence"] == 0.8

    again = identification_panel(record)  # reopened: the answers are back
    assert answered_traits(again) == ["claws", "ventral_lamina"] and again.record() == record
    assert again.trait_item("ventral_lamina").text().endswith("\npresent (probably)")
    again.restart()
    assert again.record() is None and not answered_traits(again)


def test_identification_with_photos_of_the_same_animal(window, tmp_path, monkeypatch):
    _, _, cv2 = window
    from PyQt5.QtGui import QPixmap
    from PyQt5.QtWidgets import QMessageBox
    from gui.identification_panel import IdentificationPanel
    from species_key import load_key
    folder, outside = tmp_path / "photos", tmp_path / "elsewhere"
    (folder / "closeups").mkdir(parents=True)
    outside.mkdir()
    for path in (folder / "closeups/a_claws.jpg", outside / "pharynx.png", folder / "closeups/b.jpg"):
        cv2.imwrite(str(path), np.full((60, 90, 3), 128, dtype=np.uint8))
    (folder / "broken.jpg").write_text("not an image")

    def open_window(record=None):
        panel = IdentificationPanel(load_key())
        panel.open_record(record, folder, QPixmap(200, 100))
        return panel

    def suggested(w):
        return {q.trait.id for q in w.engine.questions(w.views())}

    win = open_window()
    assert win.photosList.count() == 1 and not win.removePhotoButton.isEnabled()
    assert "furca" not in suggested(win)  # not visible on a photo of the whole animal
    win.choose_trait("furca")
    assert "None of the photos" in win.observationLabel.text() and win.helpLabel.text()
    win.skip()
    assert "furca" in win.engine.skipped and "cannot see" in win.trait_item("furca").text()

    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: warnings.append(a[2])))
    files = [str(folder / "closeups/a_claws.jpg"), str(outside / "pharynx.png"), str(folder / "broken.jpg")]
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (files, "")))
    win.choose_photos()
    win.choose_photos()  # the same photos are not added twice
    assert win.photosList.count() == 3 and "broken.jpg" in warnings[0]
    assert win.views() == {"whole", "claws", "mouth"}
    assert "furca" not in win.engine.skipped and "furca" in suggested(win)  # asked again: the mouth is visible now

    win.photosList.setCurrentRow(0)
    win.choose_trait("furca")
    assert win.photosList.currentRow() == 2  # turned to the photo of the mouth
    assert win.view.item.pixmap().width() == 90

    win.add_photos([str(folder / "closeups/b.jpg")])
    assert win.viewComboBox.currentData() == "whole"
    win.viewComboBox.setCurrentIndex(win.viewComboBox.findData("eggs"))
    win.change_view()
    assert win.photos[3]["view"] == "eggs" and win.photosList.currentRow() == 3

    record = json.loads(json.dumps(win.record()))
    assert [p["file"] for p in record["photos"]] == ["closeups/a_claws.jpg", str((outside / "pharynx.png").resolve()),
                                                     "closeups/b.jpg"]
    (outside / "pharynx.png").unlink()
    again = open_window(record)
    assert again.photosList.item(2).text() == "Not found" and "mouth" not in again.views()
    assert again.record()["photos"] == record["photos"]  # a photo that is not found is kept
    again.photosList.setCurrentRow(3)
    again.remove_photo()
    assert again.photosList.count() == 3 and (folder / "closeups/b.jpg").exists()


def test_answer_can_be_changed(window):
    win = identification_panel()

    def choose(trait):
        win.traitsList.setCurrentItem(win.trait_item(trait))  # as a click does

    def order():
        return [win.traitsList.item(i).data(Qt.UserRole) for i in range(win.traitsList.count())]

    at_start = order()
    for trait, state in (("claws", "all_legs"), ("claw_kind", "double"), ("claw_symmetry", "symmetric")):
        choose(trait)
        assert win.answerButton.text() == "Answer" and not win.checked_states()
        tick(win, state)
        win.answer()
    assert "ramazzottius" not in {t.id for t in win.engine.candidates()}

    assert order() == at_start  # an answered trait stays in its place
    choose("claw_symmetry")
    choose("claws")
    assert win.checked_states() == ["all_legs"]
    choose("claw_symmetry")  # chosen again
    assert win.traitsList.currentItem().text() == "Arrangement of the double claws\nsymmetric"
    assert win.answerButton.text() == "Change answer" and win.checked_states() == ["symmetric"]
    tick(win, "asymmetric")
    win.confidenceComboBox.setCurrentIndex(1)  # probably
    win.answer()
    assert "ramazzottius" in {t.id for t in win.engine.candidates()}
    assert [a["trait"] for a in win.record()["answers"]] == ["claws", "claw_kind", "claw_symmetry"]
    assert win.record()["answers"][2]["states"] == ["asymmetric"]
    assert win.answerButton.text() == "Answer" and win.confidenceComboBox.currentIndex() == 0

    choose("claw_symmetry")
    assert win.current_trait().id == "claw_symmetry" and win.confidenceComboBox.currentIndex() == 1

    choose("claw_kind")
    tick(win, "simple")
    win.answer()
    assert [a.trait for a in win.engine.answers] == ["claws", "claw_kind"]  # simple claws have no such arrangement
    assert not win.problemsLabel.isHidden() and "Arrangement" in win.problemsLabel.label.text()
    win.undo()
    assert len(win.engine.answers) == 3 and win.problemsLabel.isHidden()


def test_rows_of_the_traits_hold_their_text(window):
    win = identification_panel()
    win.resize(1000, 700)
    win.show()
    QApplication.processEvents()
    rows = [win.traitsList.visualItemRect(win.traitsList.item(i)) for i in range(win.traitsList.count())]
    assert all(a.bottom() < b.top() for a, b in zip(rows, rows[1:]))  # no row over the next one
    line = win.traitsList.fontMetrics().height()
    for i, rect in enumerate(rows):
        text = win.traitsList.item(i).text()
        assert rect.height() >= line * (text.count("\n") + 1), text
        assert rect.height() <= line * 6, (text, rect.width(), rect.height(), line, win.traitsList.font().family())
    win.hide()


def test_traits_that_do_not_apply_cannot_be_answered(window):
    win = identification_panel()

    def entry(trait):
        item = win.trait_item(trait)
        return item.text(), bool(item.flags() & Qt.ItemIsEnabled)

    assert entry("accessory_points") == ("Accessory points of the claws\nfirst answer: Claw type", False)
    before = win.current_trait()
    win.choose_trait("accessory_points")
    assert win.current_trait() is before
    win.engine.apply("claws", "all_legs")
    win.engine.apply("claw_kind", "simple", confidence=0.8)
    win.refresh()
    assert entry("claw_symmetry") == ("Arrangement of the double claws\ndoes not apply: Kind of claws", False)
    assert entry("macroplacoids")[1]


def test_identification_says_which_photo_is_missing(window):
    win = identification_panel()
    while (q := win.engine.next_question(win.views())) is not None:
        win.engine.skip(q.trait.id)
    win.refresh()
    assert win.current_trait() is None and not win.skipButton.isEnabled()
    assert "close-up would help" in win.observationLabel.text()


def test_identification_of_an_older_key_is_reported(window):
    win = identification_panel({"answers": [{"trait": "wings", "states": ["present"]}], "skipped": []})
    assert win.problems and win.record() is None


@pytest.fixture
def animals(window, tmp_path, monkeypatch):
    """The Identification tab with 4 photos; 2.jpg has two detected tardigrades. Yields the window, the tab, the folders"""
    w, _, cv2 = window
    photos, results = tmp_path / "photos", tmp_path / "results"
    photos.mkdir()
    results.mkdir()
    for name in ("0_claws.jpg", "1_mouth.jpg", "2.jpg", "3.jpg"):
        cv2.imwrite(str(photos / name), np.full((300, 400, 3), 128, dtype=np.uint8))
    ann = {"label": 1, "keypoints": [[60 + 20 * i, 75] for i in range(5)] + [[110, 60], [110, 90]], "score": 0.9}
    (results / "2.json").write_text(json.dumps({
        "path": str(photos / "2.jpg"), "scale_bbox": [], "scale_value": 0.0, "inference": {},
        "annotations": [{**ann, "bbox": [50, 50, 150, 100]}, {**ann, "bbox": [50, 150, 250, 200]}]}))
    for folder, select in ((photos, w.select_folder_in), (results, w.select_folder_out)):
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, f=folder, **k: str(f)))
        select()
    w.tabWidget.setCurrentWidget(w.identificationTab)
    yield w, w.identification, photos, results
    w.autosaveBox.setChecked(True)
    w.tabWidget.setCurrentWidget(w.controlTab)


def make_animal(tab, *rows):
    tab.photosList.clearSelection()
    for row in rows:
        tab.photosList.item(row).setSelected(True)
    tab.create_animal()


def answer(tab, trait, *states):
    tab.panel.choose_trait(trait)
    tick(tab.panel, *states)
    tab.panel.answer()


def test_animal_from_several_photos(animals):
    w, tab, photos, results = animals
    assert tab.pages.currentIndex() == 1 and tab.photosList.count() == 4
    assert not tab.newButton.isEnabled() and not tab.panel.isEnabled()
    make_animal(tab, 3, 0, 1)
    assert tab.animalsList.count() == 1 and tab.panel.isEnabled()
    assert [p["view"] for p in tab.panel.photos] == ["claws", "mouth", "whole"]
    assert "Animal 1" in tab.photosList.item(0).text() and "Animal 1" not in tab.photosList.item(2).text()
    answer(tab, "cephalic_cirri", "absent")
    assert "class Eutardigrada" in tab.animalsList.item(0).text()

    make_animal(tab, 2)  # another animal has its own answers
    assert tab.animalsList.currentRow() == 1 and not answered_traits(tab.panel)
    answer(tab, "dorsal_plates", "present")
    tab.animalsList.setCurrentRow(0)
    assert "absent" in tab.panel.trait_item("cephalic_cirri").text()
    tab.photosList.item(2).setSelected(True)
    tab.add_to_animal()
    assert len(tab.panel.photos) == 4 and tab.photosList.item(2).text().endswith("Animal 1, Animal 2")
    for _ in range(5):
        tab.panel.remove_photo()
    assert len(tab.panel.photos) == 1  # the last photo stays

    saved = json.loads((results / "identification/specimens.json").read_text())["specimens"]
    assert [s["identification"]["result"]["name"] for s in saved] == ["Eutardigrada", "Echiniscidae"]
    w.tabWidget.setCurrentWidget(w.controlTab)
    w.tabWidget.setCurrentWidget(w.identificationTab)  # read again
    assert tab.animalsList.count() == 2 and answered_traits(tab.panel) == ["cephalic_cirri"]


def test_identification_panel_fits_in_the_tab(animals):
    w, tab, photos, results = animals
    size = w.size()
    w.show()
    make_animal(tab, 0, 1, 2, 3)
    answer(tab, "claws", "all_legs")  # with the longer button "Change answer"
    answer(tab, "claw_kind", "double")
    for width, height in ((1280, 800), (1297, 691)):
        w.resize(width, height)
        for trait in tab.panel.key.traits:
            tab.panel.choose_trait(trait)
            QApplication.processEvents()
            if tab.panel.width() > tab.scroll.viewport().width():  # something is cut off on the right
                pytest.fail(f"{trait}: {tab.panel.width()} > {tab.scroll.viewport().width()}; {widest(tab.panel)}", pytrace=False)
    w.hide()
    w.resize(size)


def test_animals_are_renamed_deleted_and_exported(animals, monkeypatch):
    from PyQt5.QtWidgets import QInputDialog, QMessageBox
    w, tab, photos, results = animals
    make_animal(tab, 0)
    make_animal(tab, 1)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Żółty", True)))
    tab.rename_animal()
    assert tab.animalsList.item(1).text().startswith("Żółty")
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a: None))
    tab.export()
    assert "Żółty" in (results / "identification/identifications.csv").read_text(encoding="utf-8-sig")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.No))
    tab.delete_animal()
    assert tab.animalsList.count() == 2
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.Yes))
    tab.delete_animal()
    assert tab.animalsList.count() == 1 and len(list(photos.iterdir())) == 4

    (photos / "a").mkdir()
    (photos / "0_claws.jpg").rename(photos / "a/x.jpg")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(photos / "a")))
    tab.create_from_folder()
    assert tab.current().name == "a" and tab.panel.photos[0]["pixmap"] is not None


def test_broken_file_of_the_animals_is_not_replaced(animals):
    w, tab, photos, results = animals
    path = results / "identification/specimens.json"
    path.parent.mkdir()
    path.write_text("{broken")
    tab.reload()
    assert "cannot be read" in tab.messageLabel.text()
    make_animal(tab, 0)
    assert not tab.newButton.isEnabled() and path.read_text() == "{broken"


def identify(w, value):
    from gui.utils import TardigradeItem
    w.tabWidget.setCurrentWidget(w.correctionToolTab)
    tard = next(i for i in w.scene.items() if isinstance(i, TardigradeItem) and i.data(0)["value"] == value)
    w.scene.clearSelection()
    tard.get_rectangle().setSelected(True)
    w.identify_selected()
    return tard


def open_photo(w, row):
    w.tabWidget.setCurrentWidget(w.correctionToolTab)
    w.imagesListWidget.setCurrentRow(row)
    w.open_image()


def taxa(path):
    return [(a.get("identification") or {}).get("result") for a in json.loads(path.read_text())["annotations"]]


def test_identify_a_detected_tardigrade(animals, monkeypatch):
    from PyQt5.QtWidgets import QMessageBox
    w, tab, photos, results = animals
    path = results / "2.json"
    open_photo(w, 2)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a: messages.append(a[2])))
    w.scene.clearSelection()
    w.identify_selected()
    assert "Select a tardigrade" in messages[0]

    tard = identify(w, 1)
    assert w.tabWidget.currentWidget() is w.identificationTab and "tardigrade 2" in tab.panel.titleLabel.text()
    assert tab.panel.view.item.pixmap().width() == 260  # the box (200 px) with 15 % on each side
    assert not tab.panel.removePhotoButton.isEnabled()
    answer(tab, "cephalic_cirri", "absent")
    assert taxa(path) == [None, {"rank": "class", "name": "Eutardigrada"}]
    assert tard.get_rectangle().toolTip().startswith("Identified:")
    assert not (results / "identification/specimens.json").exists()  # only in the json of the photo

    open_photo(w, 3)  # the photo is closed in the Correction tab: the answers go to its file
    w.tabWidget.setCurrentWidget(w.identificationTab)
    assert tab.animalsList.count() == 1
    tab.panel.undo()
    answer(tab, "dorsal_plates", "present")
    assert taxa(path)[1]["name"] == "Echiniscidae"
    data = json.loads(path.read_text())
    assert data["annotations"][1]["score"] == 0.9 and "inference" in data
    open_photo(w, 2)
    w.next_image()  # saving the photo in the Correction tab keeps them
    assert taxa(path)[1]["name"] == "Echiniscidae"


def test_identify_without_autosave(animals):
    w, tab, photos, results = animals
    w.autosaveBox.setChecked(False)
    open_photo(w, 2)
    identify(w, 0)
    answer(tab, "cephalic_cirri", "absent")
    assert "Autosave is off" in tab.panel.titleLabel.text() and taxa(results / "2.json") == [None, None]
    w.save_points()
    assert taxa(results / "2.json")[0]["name"] == "Eutardigrada"


def test_identification_tab_after_the_photos_are_detected_again(animals):
    """The opened photo gets a new scene: the answers must not go to the items of the old one"""
    w, tab, photos, results = animals
    open_photo(w, 2)
    identify(w, 0)
    w.reload_photo = True
    w.set_finished()
    answer(tab, "cephalic_cirri", "absent")
    assert taxa(results / "2.json")[0]["name"] == "Eutardigrada"


def test_identification_tab_needs_the_folders(window):
    w, *_ = window
    folders = w._folder_path_in, w._folder_path_out
    w._folder_path_in = w._folder_path_out = None
    w.tabWidget.setCurrentWidget(w.identificationTab)
    assert w.identification.pages.currentIndex() == 0
    assert "photos and of the results" in w.identification.foldersLabel.text()
    w._folder_path_in, w._folder_path_out = folders
    w.tabWidget.setCurrentWidget(w.controlTab)


def test_saving_keeps_the_fields_of_the_inference(window, tmp_path, monkeypatch):
    w, _, cv2 = window
    from gui.utils import TardigradeItem
    cv2.imwrite(str(tmp_path / "0.jpg"), np.zeros((300, 400, 3), dtype=np.uint8))
    ann = {"label": 1, "bbox": [50, 50, 150, 100], "keypoints": [[60 + 20 * i, 75] for i in range(5)] + [[110, 60], [110, 90]],
           "score": 0.91, "suspect": True}
    inference = {"version": "1.2.0", "model": "yolo_hrnet"}
    (tmp_path / "0.json").write_text(json.dumps({"path": str(tmp_path / "0.jpg"), "scale_bbox": [], "scale_value": 0.0,
                                                 "inference": inference, "annotations": [ann]}))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    w.select_folder_in()
    w.select_folder_out()
    w.next_image()
    w.save_points()
    saved = json.loads((tmp_path / "0.json").read_text())
    assert saved["inference"] == inference
    assert saved["annotations"][0]["score"] == 0.91 and saved["annotations"][0]["suspect"] is True

    tard = next(i for i in w.scene.items() if isinstance(i, TardigradeItem))
    tard.get_keypoints()[2].moveBy(5, 3)  # the skeleton corrected by hand
    w.save_points()
    saved = json.loads((tmp_path / "0.json").read_text())["annotations"][0]
    assert saved["score"] == 0.91 and "suspect" not in saved
    assert saved["keypoints"][2] == [105, 78]


ANNOTATION = {"label": 6, "bbox": [50, 50, 150, 100], "score": 0.9,
              "keypoints": [[60 + 20 * i, 75] for i in range(5)] + [[110, 60], [110, 90]]}


@pytest.fixture
def detected(window, tmp_path, monkeypatch):
    """Two photos with the results of a detection, the first one opened"""
    w, run_gui_app, cv2 = window
    for k in range(2):
        cv2.imwrite(str(tmp_path / f"{k}.jpg"), np.zeros((300, 400, 3), dtype=np.uint8))
        (tmp_path / f"{k}.json").write_text(json.dumps({
            "path": str(tmp_path / f"{k}.jpg"), "scale_bbox": [10, 10, 110, 20], "scale_value": 200.0,
            "inference": {"model": "yolo"}, "annotations": [ANNOTATION, {**ANNOTATION, "bbox": [160, 50, 260, 100]}]}))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    w.select_folder_in()
    w.select_folder_out()
    w.next_image()
    yield w, run_gui_app, tmp_path
    w.first_image = True  # nothing to save in the next test


def read(folder, name="0.json"):
    return json.loads((folder / name).read_text())


def test_looking_at_the_photos_does_not_write_them(detected):
    w, _, folder = detected
    before = [(p.read_text(), p.stat().st_mtime_ns) for p in sorted(folder.glob("*.json"))]
    w.next_image()
    w.previous_image()
    w.save_points()
    assert [(p.read_text(), p.stat().st_mtime_ns) for p in sorted(folder.glob("*.json"))] == before


def test_photo_without_results_gets_no_empty_json(detected):
    w, _, folder = detected
    (folder / "1.json").unlink()
    w.next_image()
    w.previous_image()
    assert not (folder / "1.json").exists()


def test_corrected_tardigrade_is_marked_and_the_order_stays(detected):
    from gui.utils import TardigradeItem
    w, _, folder = detected
    tard = next(i for i in w.scene.items() if isinstance(i, TardigradeItem) and i.data(0)["value"] == 1)
    tard.get_keypoints()[0].moveBy(0, 4)
    w.save_points()
    saved = read(folder)
    assert saved["edited"] is True and "reviewed" not in saved
    assert [a.get("edited", False) for a in saved["annotations"]] == [False, True]
    assert [a["bbox"][0] for a in saved["annotations"]] == [50, 160]


@pytest.mark.parametrize("change", ["delete", "scale"])
def test_other_corrections_mark_the_photo(detected, change):
    from gui.utils import TardigradeItem
    w, _, folder = detected
    if change == "delete":
        next(i for i in w.scene.items() if isinstance(i, TardigradeItem)).get_rectangle().setSelected(True)
        w.delete_selected()
    else:
        w.scaleSpinBox.setValue(100)
    w.save_points()
    assert read(folder)["edited"] is True and not any("edited" in a for a in read(folder)["annotations"])


def test_reviewed_photo(detected):
    w, _, folder = detected
    w.reviewedBox.setChecked(True)
    w.next_image()
    assert not w.reviewedBox.isChecked()
    assert read(folder)["reviewed"] is True and "edited" not in read(folder)
    w.previous_image()
    assert w.reviewedBox.isChecked()
    w.reviewedBox.setChecked(False)
    w.save_points()
    assert "reviewed" not in read(folder)


@pytest.mark.parametrize("answer, started", [(False, True), (True, True), (None, False)])
def test_detection_asks_about_the_corrected_photos(detected, monkeypatch, answer, started):
    w, run_gui_app, folder = detected
    asked, calls = [], []
    monkeypatch.setattr(w, "ask_redetect", lambda count: asked.append(count) or answer)
    monkeypatch.setattr(run_gui_app, "run_inference", lambda *args: calls.append(args[-1]))
    w.reviewedBox.setChecked(True)  # not saved yet
    w.start_inference()
    if started:
        w.inference_thread.join()
        QApplication.processEvents()
    assert asked == [1] and calls == ([answer] if started else []) and w.stop_flag


def test_detection_without_corrections_does_not_ask(detected, monkeypatch):
    w, run_gui_app, folder = detected
    monkeypatch.setattr(w, "ask_redetect", lambda count: pytest.fail("asked"))

    def detect(*args):  # new results of the opened photo
        data = read(folder)
        (folder / "0.json").write_text(json.dumps({**data, "annotations": data["annotations"][:1]}))
    monkeypatch.setattr(run_gui_app, "run_inference", detect)
    w.start_inference()
    w.inference_thread.join()
    QApplication.processEvents()
    assert len(w.scene_state()["tardigrades"]) == 1  # shown, and not replaced by the old ones
    w.save_points()
    assert len(read(folder)["annotations"]) == 1


def test_the_question_about_the_corrections(window, monkeypatch):
    from PyQt5.QtWidgets import QMessageBox
    w, *_ = window
    for text, answer in (("Keep corrections", False), ("Detect again", True), ("Cancel", None)):
        def click(box):
            assert box.defaultButton().text() == "Keep corrections"
            next(b for b in box.buttons() if b.text().replace("&", "") == text).click()
        monkeypatch.setattr(QMessageBox, "exec", click)
        assert w.ask_redetect(2) is answer


def test_photo_turned_by_exif_is_shown_as_detected(window, tmp_path, monkeypatch):
    from PIL import Image
    w, *_ = window
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (81, 40), (255, 0, 0)).save(tmp_path / "ż.png", exif=exif)
    pixmap = w.load_pixmap(tmp_path / "ż.png")
    assert (pixmap.width(), pixmap.height()) == (40, 81) and pixmap.toImage().pixelColor(5, 5).name() == "#ff0000"
    assert w.load_pixmap(tmp_path / "missing.png").isNull()
