"""The 'Identification' tab: a person says which photos show one animal, and answers the key about it. The answers are
saved at once. A tardigrade of the 'Correction' tab can be identified here too; its answers stay in the json of its
photo (project/specimens.py)."""
import logging
from dataclasses import dataclass

from PyQt5 import QtGui
from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
                             QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSplitter,
                             QStackedWidget, QVBoxLayout, QWidget)

from gui.identification_panel import IdentificationPanel, ZoomView, _card, _label
from gui.utils import TardigradeItem, crop_box, read_pixmap
from project.photos import PhotoError
from project.specimens import (DetectedTardigrade, SpecimensError, detected_tardigrades, export_table, folder_groups,
                               free_name, load_specimens, new_specimen, photos_folder, result_text, save_detected,
                               save_specimens, specimen_files)

THUMBNAIL = QSize(72, 54)
EXPERIMENTAL = ("Experimental: the key is incomplete and has not been checked by a taxonomist, so the result can be wrong. "
                "Check it against the sources.")
NO_ANIMAL = "Select photos of one animal on the left and click New animal."


@dataclass
class OpenedTardigrade:
    """A tardigrade of the photo opened in the 'Correction' tab: its answers go through the item of the scene, because
    the correction tool writes the json of this photo from the scene"""
    photo: object
    index: int
    item: TardigradeItem

    @property
    def record(self):
        return self.item.data(0).get("identification")

    @property
    def name(self):
        return f"{self.photo.name}, tardigrade {self.index + 1}"


def animal_key(animal):
    """The same animal after the lists were read again"""
    return getattr(animal, "id", None) or (str(animal.photo), animal.index)


class IdentificationTab(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window_ = window  # the folders, the opened photo
        self.panel = None  # with the key, loaded when the tab is opened
        self.specimens = []  # groups of photos
        self.animals = []  # all in the list: the groups and the detected tardigrades
        self.thumbnails = {}  # path -> QIcon, None: cannot be read
        self.waiting = []  # rows of the photos without a thumbnail yet
        self.broken = ""  # why specimens.json cannot be read: then no group is saved over it
        self.thumbnail_timer = QTimer(self)
        self.thumbnail_timer.timeout.connect(self.load_thumbnail)
        self.build()

    # --- layout

    def build(self):
        self.pages = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 10)
        layout.addWidget(self.pages)

        folders_card, f = _card()
        self.foldersLabel = _label(role="heading")
        f.addWidget(self.foldersLabel)
        f.addWidget(_label("The photos are read from the folder of the photos; the answers are saved in the folder of "
                           "the results. They are the same folders as in Analysis.", "hint"))
        row = QHBoxLayout()
        self.photosFolderButton = QPushButton("Choose photos…")
        self.resultsFolderButton = QPushButton("Choose results folder…")
        row.addWidget(self.photosFolderButton)
        row.addWidget(self.resultsFolderButton)
        row.addStretch(1)
        f.addLayout(row)
        folders_page = QWidget()
        page_layout = QVBoxLayout(folders_page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(folders_card)
        page_layout.addStretch(1)
        self.pages.addWidget(folders_page)

        lists = QSplitter(Qt.Vertical)
        lists.setChildrenCollapsible(False)
        photos_card, p = _card()
        p.addWidget(_label("Photos", "heading"))
        self.photosList = QListWidget()
        self.photosList.setIconSize(THUMBNAIL)
        self.photosList.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.photosList.setTextElideMode(Qt.ElideMiddle)
        self.photosList.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.photosList.setToolTip("Select the photos of one animal (Ctrl or Shift); double click shows a photo large")
        p.addWidget(self.photosList, 1)
        self.newButton = QPushButton("New animal")
        self.newButton.setProperty("role", "primary")
        self.newButton.setToolTip("The selected photos show one animal")
        p.addWidget(self.newButton)
        row = QHBoxLayout()
        self.addButton = QPushButton("Add to animal")
        self.addButton.setToolTip("Add the selected photos to the animal opened on the right")
        self.folderButton = QPushButton("From folder…")
        self.folderButton.setToolTip("All photos of a folder show one animal, or each of its subfolders one")
        row.addWidget(self.addButton)
        row.addWidget(self.folderButton)
        p.addLayout(row)
        lists.addWidget(photos_card)

        animals_card, a = _card()
        a.addWidget(_label("Animals", "heading"))
        self.animalsList = QListWidget()
        self.animalsList.setTextElideMode(Qt.ElideMiddle)
        self.animalsList.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        a.addWidget(self.animalsList, 1)
        row = QHBoxLayout()
        self.renameButton = QPushButton("Rename")
        self.deleteButton = QPushButton("Delete")
        self.deleteButton.setProperty("role", "danger")
        self.deleteButton.setToolTip("Remove the animal and its answers; the photos stay")
        self.exportButton = QPushButton("Export")
        self.exportButton.setToolTip("Write all animals to identifications.csv in the results folder")
        for button in (self.renameButton, self.deleteButton, self.exportButton):
            row.addWidget(button)
        a.addLayout(row)
        lists.addWidget(animals_card)
        lists.setSizes([400, 260])
        lists.setMinimumWidth(250)

        self.scroll = QScrollArea()  # a small screen is lower than the panel
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.messageLabel = _label(role="hint")
        self.messageLabel.hide()
        right_layout.addWidget(self.messageLabel)
        right_layout.addWidget(self.scroll, 1)

        work_page = QSplitter(Qt.Horizontal)
        work_page.setChildrenCollapsible(False)
        work_page.addWidget(lists)
        work_page.addWidget(right)
        work_page.setStretchFactor(0, 0)
        work_page.setStretchFactor(1, 1)
        work_page.setSizes([270, 980])
        self.pages.addWidget(work_page)

        self.photosFolderButton.clicked.connect(self.window_.select_folder_in)
        self.resultsFolderButton.clicked.connect(self.window_.select_folder_out)
        self.photosList.itemSelectionChanged.connect(self.update_buttons)
        self.photosList.itemDoubleClicked.connect(self.show_large)
        self.animalsList.currentRowChanged.connect(self.open_animal)
        self.newButton.clicked.connect(self.create_animal)
        self.addButton.clicked.connect(self.add_to_animal)
        self.folderButton.clicked.connect(self.create_from_folder)
        self.renameButton.clicked.connect(self.rename_animal)
        self.deleteButton.clicked.connect(self.delete_animal)
        self.exportButton.clicked.connect(self.export)

    def load_panel(self):
        """The key is read when the tab is opened for the first time"""
        if self.panel is not None:
            return True
        try:
            from species_key import load_key
            from species_key.model import DATA_DIR
            self.panel = IdentificationPanel(load_key(), images_dir=DATA_DIR / "images",
                                             icons_dir=self.window_.tabler_dir)
        except Exception as e:
            logging.exception("The identification key could not be loaded")
            self.foldersLabel.setText(f"The identification key could not be loaded: {e}")
            return False
        self.panel.clear(NO_ANIMAL)
        self.panel.changed.connect(self.keep_answers)
        self.scroll.setMinimumWidth(self.panel.minimumSizeHint().width() + 16)  # 16: the scroll bar
        self.scroll.setWidget(self.panel)
        return True

    # --- what is shown

    @property
    def photos_dir(self):
        return self.window_._folder_path_in

    @property
    def results_dir(self):
        return self.window_._folder_path_out

    def current(self):
        row = self.animalsList.currentRow()
        return self.animals[row] if 0 <= row < len(self.animals) else None

    def reload(self, open_key=None):
        """Reads the folders again: the tab was opened, or a folder was changed.
        :param open_key: animal_key of the animal to open; None: the one that was opened"""
        if not self.load_panel():
            self.pages.setCurrentIndex(0)
            return
        folders = {"photos": self.photos_dir, "results": self.results_dir}
        missing = [name for name, folder in folders.items() if folder is None]
        if missing:
            self.foldersLabel.setText(f"Choose the folder of the {' and of the '.join(missing)} first.")
            self.photosFolderButton.setEnabled(self.photos_dir is None)
            self.resultsFolderButton.setEnabled(self.results_dir is None)
            self.specimens, self.animals = [], []
            self.animalsList.clear()
            self.panel.clear(NO_ANIMAL)
            self.pages.setCurrentIndex(0)
            return
        self.pages.setCurrentIndex(1)
        if open_key is None and self.current() is not None:
            open_key = animal_key(self.current())
        self.broken = ""
        try:
            self.specimens = load_specimens(self.results_dir)
        except SpecimensError as e:
            self.specimens = []
            self.broken = f"{e}. New animals cannot be saved until the file is repaired or moved away."
        self.show_message(self.broken)
        self.show_animals(open_key)

    def show_message(self, text):
        self.messageLabel.setText(text)
        self.messageLabel.setVisible(bool(text))

    def show_animals(self, open_key=None):
        """Fills the list: the groups of photos, then the identified tardigrades of the photos"""
        opened = self.window_.opened_photo()
        detected = []
        if opened is not None:
            detected += [OpenedTardigrade(opened, item.data(0)["value"], item)
                         for item in self.window_.tardigrade_items()
                         if item.data(0).get("identification") or (str(opened), item.data(0)["value"]) == open_key]
        detected += detected_tardigrades([p for p in self.window_.images_paths if p != opened], self.results_dir)
        self.animals = self.specimens + sorted(detected, key=lambda t: (t.photo.name.lower(), t.index))
        self.animalsList.blockSignals(True)
        self.animalsList.clear()
        for animal in self.animals:
            self.animalsList.addItem(self.animal_text(animal))
            self.animalsList.item(self.animalsList.count() - 1).setToolTip(animal.name)
        keys = [animal_key(a) for a in self.animals]
        row = keys.index(open_key) if open_key in keys else (0 if keys else -1)
        self.animalsList.setCurrentRow(row)
        self.animalsList.blockSignals(False)
        self.show_photos()
        self.open_animal(row)

    @staticmethod
    def animal_text(animal):
        return f"{animal.name}\n{result_text(animal.record)}"

    def show_photos(self):
        """The photos of the folder, each with the animals it belongs to"""
        belongs = {}
        for specimen in self.specimens:
            for file in specimen_files(specimen, self.photos_dir):
                belongs.setdefault(str(file), []).append(specimen.name)
        photos = self.window_.images_paths
        shown = [self.photosList.item(i).data(Qt.UserRole) for i in range(self.photosList.count())]
        if shown != [str(photo) for photo in photos]:
            self.photosList.clear()
            for photo in photos:
                item = QListWidgetItem(photo.name)
                item.setData(Qt.UserRole, str(photo))
                item.setToolTip(str(photo))
                blank = QtGui.QPixmap(THUMBNAIL)
                blank.fill(Qt.transparent)
                item.setIcon(QtGui.QIcon(blank))  # the rows keep their height when the thumbnail comes
                self.photosList.addItem(item)
            self.waiting = list(range(len(photos)))
            self.thumbnail_timer.start(0)
        for i, photo in enumerate(photos):
            names = ", ".join(belongs.get(str(photo), []))
            self.photosList.item(i).setText(f"{photo.name}\n{names}" if names else photo.name)
        self.update_buttons()

    def load_thumbnail(self):
        """One photo at a time, between the events: a folder of large photos does not stop the window"""
        if not self.waiting or not self.isVisible():
            self.thumbnail_timer.stop()
            return
        item = self.photosList.item(self.waiting.pop(0))
        path = item.data(Qt.UserRole)
        if path not in self.thumbnails:
            try:
                self.thumbnails[path] = QtGui.QIcon(read_pixmap(path).scaled(THUMBNAIL * 2, Qt.KeepAspectRatio,
                                                                             Qt.SmoothTransformation))
            except PhotoError:
                self.thumbnails[path] = None
        if self.thumbnails[path] is not None:
            item.setIcon(self.thumbnails[path])
        else:
            item.setToolTip(f"{path} cannot be read")

    def showEvent(self, event):
        super().showEvent(event)
        if self.waiting:
            self.thumbnail_timer.start(0)

    def update_buttons(self):
        selected = bool(self.photosList.selectedItems())
        animal = self.current()
        self.newButton.setEnabled(selected and not self.broken)
        self.newButton.setText(f"New animal from {len(self.photosList.selectedItems())} photo(s)" if selected
                               else "New animal")
        self.addButton.setEnabled(selected and animal is not None)
        self.folderButton.setEnabled(not self.broken)
        self.renameButton.setEnabled(animal in self.specimens)
        self.deleteButton.setEnabled(animal is not None)
        self.exportButton.setEnabled(bool(self.animals))

    def show_large(self, item):
        try:
            pixmap = read_pixmap(item.data(Qt.UserRole))
        except PhotoError as e:
            QMessageBox.warning(self, "Photo", str(e))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(item.toolTip())
        dialog.resize(900, 650)
        layout = QVBoxLayout(dialog)
        layout.addWidget(ZoomView(pixmap))
        dialog.exec()

    # --- the opened animal

    def open_animal(self, row):
        self.update_buttons()
        if not 0 <= row < len(self.animals):
            self.panel.clear(NO_ANIMAL)
            return
        animal = self.animals[row]
        if animal in self.specimens:
            folder = photos_folder(animal, self.photos_dir)
            self.panel.open_record(animal.record, folder, title=animal.name)
            animal.folder = str(folder)  # saved with the next answer
            return
        title = animal.name
        if isinstance(animal, OpenedTardigrade):
            pixmap = self.window_.tardigrade_crop(animal.item)
            if not self.window_.auto_save:
                title += " (Autosave is off: press Ctrl+S to save the answers)"
        else:
            try:
                pixmap = crop_box(read_pixmap(animal.photo), animal.bbox)
            except PhotoError as e:
                self.panel.clear(str(e))
                return
        self.panel.open_record(animal.record, animal.photo.parent, pixmap, title)

    def keep_answers(self):
        """Connected to the changes of the panel: saves them at once"""
        animal, record = self.current(), self.panel.record()
        if animal is None:
            return
        try:
            if isinstance(animal, OpenedTardigrade):
                self.window_.keep_identification(animal.item, record)
            elif isinstance(animal, DetectedTardigrade):
                save_detected(animal, record)
            else:
                animal.record = record
                save_specimens(self.results_dir, self.specimens)
        except (OSError, SpecimensError) as e:
            QMessageBox.warning(self, "Identification", f"The answers could not be saved: {e}")
            return
        self.animalsList.currentItem().setText(self.animal_text(animal))
        if animal in self.specimens:
            self.show_photos()

    # --- actions

    def save_groups(self, specimens):
        """Saves the changed list of the groups; False: not saved, the previous list stays"""
        try:
            save_specimens(self.results_dir, specimens)
        except OSError as e:
            QMessageBox.warning(self, "Identification", f"The animals could not be saved: {e}")
            return False
        self.specimens = specimens
        return True

    def selected_photos(self):
        rows = sorted(self.photosList.row(i) for i in self.photosList.selectedItems())
        return [self.photosList.item(r).data(Qt.UserRole) for r in rows]

    def create_animal(self):
        """Connected to 'New animal': the selected photos are one animal"""
        files = self.selected_photos()
        if files and not self.broken:
            specimen = new_specimen(free_name(self.specimens), files, self.photos_dir)
            if self.save_groups(self.specimens + [specimen]):
                self.photosList.clearSelection()
                self.show_animals(specimen.id)

    def add_to_animal(self):
        if self.current() is not None:
            self.panel.add_photos(self.selected_photos())
            self.photosList.clearSelection()

    def create_from_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Photos of one animal, or a folder for each animal",
                                                  self.window_.dialog_dir(self.photos_dir), QFileDialog.ShowDirsOnly)
        if not folder:
            return
        try:
            groups = folder_groups(folder)
        except OSError as e:
            QMessageBox.warning(self, "From folder", f"The folder cannot be read: {e}")
            return
        if not groups:
            QMessageBox.information(self, "From folder", "There are no photos in this folder nor in its subfolders.")
            return
        if len(groups) == 1:
            question = f"Make one animal from the {len(groups[0][1])} photo(s) of “{groups[0][0]}”?"
        else:
            question = f"Make {len(groups)} animals, one from the photos of each subfolder?"
        if QMessageBox.question(self, "From folder", question) != QMessageBox.Yes:
            return
        new = [new_specimen(name, files, folder) for name, files in groups]
        if self.save_groups(self.specimens + new):
            self.show_animals(new[0].id)

    def rename_animal(self):
        animal = self.current()
        if animal not in self.specimens:
            return
        name, accepted = QInputDialog.getText(self, "Rename", "Name of the animal:", text=animal.name)
        if accepted and name.strip():
            before, animal.name = animal.name, name.strip()
            if not self.save_groups(self.specimens):
                animal.name = before
            self.show_animals(animal.id)

    def delete_animal(self):
        animal = self.current()
        if animal is None:
            return
        if QMessageBox.question(self, "Delete", f"Delete the identification of “{animal.name}”? The photos stay."
                                ) != QMessageBox.Yes:
            return
        try:
            if isinstance(animal, OpenedTardigrade):
                self.window_.keep_identification(animal.item, None)
            elif isinstance(animal, DetectedTardigrade):
                save_detected(animal, None)
            elif not self.save_groups([s for s in self.specimens if s is not animal]):
                return
        except (OSError, SpecimensError) as e:
            QMessageBox.warning(self, "Delete", str(e))
            return
        self.show_animals()

    def export(self):
        try:
            path = export_table(self.results_dir, self.animals)
        except OSError as e:  # e.g. the table is opened in Excel
            QMessageBox.warning(self, "Export", f"The table could not be written: {e}")
            return
        QMessageBox.information(self, "Export", f"{len(self.animals)} animal(s) written to:\n{path}")

    def open_tardigrade(self, photo, item):
        """'Identify' in the 'Correction' tab: the selected tardigrade"""
        self.reload((str(photo), item.data(0)["value"]))
