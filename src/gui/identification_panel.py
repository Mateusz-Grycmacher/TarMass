"""Panel that walks the identification key for one tardigrade: its photos (the animal and the close-ups of its claws,
mouth or eggs), the current question, the candidates with the evidence, and the list of all traits with the answers
given so far. The key decides only from the answered traits; the class predicted by the detector is not used."""
from pathlib import Path

from PyQt5 import QtGui
from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QFrame, QGraphicsPixmapItem, QGraphicsScene,
                             QGraphicsView, QHBoxLayout, QHeaderView, QLabel, QListView, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStyledItemDelegate,
                             QStyleOptionViewItem, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from gui import theme
from gui.utils import read_pixmap
from project.photos import PHOTO_EXTENSIONS, PhotoError
from project.specimens import guess_view, relative_file
from species_key import VIEWS, KeyEngine

CONFIDENCES = (("Sure", 1.0), ("Probably", 0.8), ("Not sure", 0.5))
TRAIT_STATE = Qt.UserRole + 1  # of a row of the traits: "answered", "suggested", "skipped", "blocked" or "open"


class ZoomView(QGraphicsView):
    """The photo of the animal; the wheel zooms, dragging moves it."""
    def __init__(self, pixmap, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.item = QGraphicsPixmapItem(pixmap)
        self.item.setTransformationMode(Qt.SmoothTransformation)
        self.scene().addItem(self.item)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
        self.fitted = False  # the whole photo is shown: not zoomed by the person

    def set_pixmap(self, pixmap):
        """Another photo, shown whole"""
        self.item.setPixmap(pixmap)
        self.scene().setSceneRect(self.item.boundingRect())
        self.fitted = False
        if self.isVisible():
            self.fit()

    def fit(self):
        self.fitInView(self.item, Qt.KeepAspectRatio)
        self.fitted = True

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fitted:
            self.fit()

    def wheelEvent(self, event):
        self.fitted = False
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        self.scale(factor, factor)


def _card(parent=None):
    frame = QFrame(parent)
    frame.setProperty("card", True)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)
    return frame, layout


def _label(text="", role=None, wrap=True):
    label = QLabel(text)
    label.setWordWrap(wrap)
    if role:
        label.setProperty("role", role)
    return label


class HelpText(QScrollArea):
    """A text as high as it needs, up to max_height; a longer one scrolls"""
    def __init__(self, max_height=110, role=None, parent=None):
        super().__init__(parent)
        self.max_height = max_height
        self.label = _label(role=role)
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setWidget(self.label)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self.setStyleSheet("QScrollArea, QLabel { background: transparent; }")

    def setText(self, text):
        self.label.setText(text)
        self.verticalScrollBar().setValue(0)
        self.fit()

    def text(self):
        return self.label.text()

    def fit(self):
        # a small window needs the room for the states and the candidates
        limit = self.max_height if self.window().height() >= 880 else round(self.max_height * 0.6)
        self.setFixedHeight(min(self.label.heightForWidth(self.viewport().width()) + 2, limit)
                            if self.text() else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class WrappedRows(QStyledItemDelegate):
    """Rows high enough for their wrapped text: Qt counts the lines without the padding of style.qss"""
    def sizeHint(self, option, index):
        option = QStyleOptionViewItem(option)  # Qt uses the same one for all rows
        option.rect.setWidth(option.rect.width() - 24)
        return super().sizeHint(option, index)


class IdentificationPanel(QWidget):
    changed = pyqtSignal()  # an answer, a skip or the photos: record() has something new to save

    def __init__(self, key, images_dir=None, icons_dir=None, parent=None):
        super().__init__(parent)
        self.key = key
        self.images_dir = images_dir
        icons_dir = Path(icons_dir or Path(__file__).parent / "tabler")
        empty = QtGui.QPixmap(64, 64)  # keeps the names of the traits in one column
        empty.fill(Qt.transparent)
        self.trait_icons = {"answered": theme.svg_icon(icons_dir / "check.svg", theme.SUCCESS),
                            "suggested": theme.svg_icon(icons_dir / "arrow-right.svg", theme.ACCENT),
                            "skipped": theme.svg_icon(icons_dir / "minus.svg", theme.DISABLED)}
        self.no_icon = QtGui.QIcon(empty)
        self.engine, self.problems = KeyEngine(key), []
        self.folder = None
        self.photos = []
        self.build()
        self.setEnabled(False)

    def open_record(self, record=None, folder=None, pixmap=None, title=""):
        """Shows an animal.
        :param record: dict - saved identification (record()), None: a new one
        :param folder: Path - the folder the files of the photos are relative to
        :param pixmap: QPixmap - the tardigrade cut out of the photo of the detection: the first photo, without a file
        """
        record = record or {}
        self.engine, self.problems = KeyEngine.from_record(self.key, record)
        self.folder = Path(folder) if folder else None
        self.photos = []
        if pixmap is not None:
            self.photos.append({"file": None, "view": self.known_view(record.get("view")), "pixmap": pixmap})
        for saved in record.get("photos", []):
            photo = {"file": saved["file"], "view": self.known_view(saved.get("view")), "pixmap": None}
            try:
                photo["pixmap"] = read_pixmap(self.photo_path(saved["file"]))
            except PhotoError:
                pass  # kept and shown as not found
            self.photos.append(photo)
        self.titleLabel.setText(title)
        self.problemsLabel.setText("The key has changed since this identification was saved; some answers were "
                                   "left out: " + "; ".join(self.problems))
        self.problemsLabel.setVisible(bool(self.problems))
        self.confidenceComboBox.setCurrentIndex(0)
        self.setEnabled(True)
        self.show_photos(0)
        self.refresh()

    def clear(self, hint=""):
        """No animal is opened"""
        self.open_record()
        self.view.set_pixmap(QtGui.QPixmap())
        self.titleLabel.setText(hint)
        self.setEnabled(False)

    @staticmethod
    def known_view(view):
        return view if view in VIEWS else "whole"

    # --- layout

    def build(self):
        splitter = QSplitter(Qt.Horizontal, self)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.view = ZoomView(QtGui.QPixmap())
        self.view.setMinimumSize(QSize(280, 200))  # 4 columns in 1280 px also with the wider fonts of Windows
        left_layout.addWidget(self.view, 5)
        self.photosList = QListWidget()
        self.photosList.setViewMode(QListView.IconMode)
        self.photosList.setFlow(QListView.LeftToRight)
        self.photosList.setWrapping(False)
        self.photosList.setMovement(QListView.Static)
        self.photosList.setIconSize(QSize(84, 60))
        self.photosList.setFixedHeight(116)
        self.photosList.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_layout.addWidget(self.photosList)
        photo_row = QHBoxLayout()
        photo_row.addWidget(_label("Shows", "hint", wrap=False))
        self.viewComboBox = QComboBox()
        for view, name in VIEWS.items():
            self.viewComboBox.addItem(name, view)
        self.viewComboBox.setToolTip("What this photo shows: only traits visible on the photos are suggested")
        photo_row.addWidget(self.viewComboBox, 1)
        left_layout.addLayout(photo_row)
        photo_row = QHBoxLayout()  # two rows: the window has four columns, so this one stays narrow
        self.addPhotosButton = QPushButton("Add photos")
        self.addPhotosButton.setToolTip("Other photos of the same animal, e.g. close-ups of the claws or the mouth")
        photo_row.addWidget(self.addPhotosButton)
        self.removePhotoButton = QPushButton("Remove")
        self.removePhotoButton.setToolTip("Take this photo off the list; the file stays")
        photo_row.addWidget(self.removePhotoButton)
        photo_row.addStretch(1)
        left_layout.addLayout(photo_row)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        question_card, q = _card()
        self.questionLabel = _label(role="heading")
        q.addWidget(self.questionLabel)
        self.observationLabel = _label(role="hint")
        q.addWidget(self.observationLabel)
        self.helpLabel = HelpText()
        q.addWidget(self.helpLabel)
        self.statesList = QListWidget()
        self.statesList.setIconSize(QSize(72, 72))
        self.statesList.setSelectionMode(QAbstractItemView.NoSelection)
        self.statesList.setWordWrap(True)
        self.statesList.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.statesList.setMinimumHeight(90)
        q.addWidget(self.statesList, 1)
        q.addWidget(_label("Tick two or more states when you cannot decide between them.", "hint"))
        answer_row = QHBoxLayout()
        self.confidenceComboBox = QComboBox()
        for name, value in CONFIDENCES:
            self.confidenceComboBox.addItem(name, value)
        self.confidenceComboBox.setToolTip("An unsure answer only lowers the taxa that disagree; a sure one removes "
                                           "them")
        answer_row.addWidget(self.confidenceComboBox)
        self.answerButton = QPushButton("Answer")
        self.answerButton.setProperty("role", "primary")
        self.skipButton = QPushButton("Cannot see")
        self.skipButton.setToolTip("The trait is not visible on this animal: it is not asked again")
        answer_row.addStretch(1)
        answer_row.addWidget(self.skipButton)
        answer_row.addWidget(self.answerButton)
        q.addLayout(answer_row)
        # a splitter keeps the least heights of the cards, and the person can give more room to one of them
        cards = QSplitter(Qt.Vertical)
        cards.setChildrenCollapsible(False)
        question_card.setMinimumHeight(350)
        cards.addWidget(question_card)
        right_layout.addWidget(cards, 1)

        result_card, r = _card()
        self.resultLabel = _label(role="heading")
        r.addWidget(self.resultLabel)
        self.candidatesTable = QTableWidget(0, 3)
        self.candidatesTable.setHorizontalHeaderLabels(["Taxon", "Family", "Share"])
        self.candidatesTable.verticalHeader().setVisible(False)
        self.candidatesTable.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.candidatesTable.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.candidatesTable.setSelectionMode(QAbstractItemView.SingleSelection)
        header_view = self.candidatesTable.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.candidatesTable.setMinimumHeight(64)
        r.addWidget(self.candidatesTable, 1)
        self.evidenceLabel = HelpText(role="hint")
        self.evidenceLabel.label.setTextFormat(Qt.RichText)
        r.addWidget(self.evidenceLabel)
        result_card.setMinimumHeight(172)
        cards.addWidget(result_card)
        cards.setSizes([500, 320])
        cards.setStretchFactor(0, 3)
        cards.setStretchFactor(1, 2)
        footer = _label(f"Experimental: check the result against the sources. Key: {self.key.name} {self.key.version}.", "hint")
        footer.setToolTip("\n".join(s.citation for s in self.key.sources.values()))
        right_layout.addWidget(footer)
        splitter.addWidget(right)

        traits_card, t = _card()
        self.traitsLabel = _label(role="heading")
        t.addWidget(self.traitsLabel)
        self.traitsList = QListWidget()
        self.traitsList.setItemDelegate(WrappedRows(self.traitsList))
        self.traitsList.setIconSize(QSize(16, 16))
        self.traitsList.setWordWrap(True)
        self.traitsList.setResizeMode(QListView.Adjust)
        self.traitsList.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.traitsList.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.traitsList.setToolTip("Click a trait to answer it or to change its answer")
        t.addWidget(self.traitsList, 1)
        buttons = QHBoxLayout()
        self.undoButton = QPushButton("Undo")
        self.undoButton.setToolTip("Take back the last answer or skip")
        self.restartButton = QPushButton("Start again")
        self.restartButton.setProperty("role", "danger")
        self.restartButton.setToolTip("Clear all answers of this animal")
        buttons.addWidget(self.undoButton)
        buttons.addWidget(self.restartButton)
        buttons.addStretch(1)
        t.addLayout(buttons)
        traits_card.setMinimumWidth(230)
        splitter.addWidget(traits_card)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([325, 390, 250])
        for column, stretch in enumerate((3, 3, 1)):
            splitter.setStretchFactor(column, stretch)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # not wrapped labels: with them the scroll area of the tab would give the panel more than its least height
        self.titleLabel = HelpText(max_height=40, role="heading")
        layout.addWidget(self.titleLabel)
        self.problemsLabel = HelpText(max_height=60, role="hint")
        layout.addWidget(self.problemsLabel)
        layout.addWidget(splitter, 1)

        self.photosList.currentRowChanged.connect(self.show_photo)
        self.viewComboBox.activated.connect(self.change_view)
        self.addPhotosButton.clicked.connect(self.choose_photos)
        self.removePhotoButton.clicked.connect(self.remove_photo)
        self.traitsList.currentRowChanged.connect(self.show_trait)
        self.answerButton.clicked.connect(self.answer)
        self.skipButton.clicked.connect(self.skip)
        self.undoButton.clicked.connect(self.undo)
        self.restartButton.clicked.connect(self.restart)
        self.candidatesTable.itemSelectionChanged.connect(self.show_evidence)
        self.statesList.itemChanged.connect(self.update_answer_button)

    # --- photos

    def photo_path(self, file):
        return self.folder / file if self.folder else Path(file)  # an absolute file stays as it is

    def views(self):
        """What can be seen on the photos"""
        return {photo["view"] for photo in self.photos if photo["pixmap"] is not None}

    def show_photos(self, row):
        self.photosList.blockSignals(True)
        self.photosList.clear()
        for photo in self.photos:
            found = photo["pixmap"] is not None
            item = QListWidgetItem(VIEWS[photo["view"]] if found else "Not found")
            if found:
                item.setIcon(QtGui.QIcon(photo["pixmap"].scaled(168, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
            item.setToolTip(photo["file"] or "The photo of the detection")
            self.photosList.addItem(item)
        self.photosList.setCurrentRow(row)
        self.photosList.blockSignals(False)
        self.show_photo(row)

    def show_photo(self, row):
        if not 0 <= row < len(self.photos):
            return
        photo = self.photos[row]
        self.view.set_pixmap(photo["pixmap"] or QtGui.QPixmap())
        self.viewComboBox.setCurrentIndex(self.viewComboBox.findData(photo["view"]))
        self.removePhotoButton.setEnabled(photo["file"] is not None and len(self.photos) > 1)

    def choose_photos(self):
        pattern = " ".join(f"*{e} *{e.upper()}" for e in PHOTO_EXTENSIONS)
        files, _ = QFileDialog.getOpenFileNames(self, "Add photos of the same animal", str(self.folder or ""),
                                                f"Photos ({pattern})")
        self.add_photos(files)

    def add_photos(self, files):
        present = {self.photo_path(p["file"]).resolve() for p in self.photos if p["file"]}
        problems, added = [], []
        for path in (Path(f).resolve() for f in files):
            if path in present:
                continue
            try:
                pixmap = read_pixmap(path)
            except PhotoError as e:
                problems.append(str(e))
                continue
            file = relative_file(path, self.folder) if self.folder else str(path)
            added.append({"file": file, "view": guess_view(path), "pixmap": pixmap})
            present.add(path)
        if added:
            self.photos += added
            self.engine.ask_again({photo["view"] for photo in added})
            self.refresh()
            self.show_photos(len(self.photos) - len(added))
            self.changed.emit()
        if problems:
            QMessageBox.warning(self, "Add photos", "\n".join(problems))

    def remove_photo(self):
        row = self.photosList.currentRow()
        if row >= 0 and self.photos[row]["file"] and len(self.photos) > 1:
            del self.photos[row]
            self.refresh()
            self.show_photos(max(0, row - 1))
            self.changed.emit()

    def change_view(self, _=None):
        row = self.photosList.currentRow()
        view = self.viewComboBox.currentData()
        if row >= 0 and self.photos[row]["view"] != view:
            self.photos[row]["view"] = view
            self.engine.ask_again({view})
            self.refresh()
            self.show_photos(row)
            self.changed.emit()

    def show_photo_of(self, trait):
        """Turns to a photo that can show the trait, unless the current one can"""
        views, row = trait.observation.views, self.photosList.currentRow()
        if 0 <= row < len(self.photos) and self.photos[row]["view"] in views:
            return
        for i, photo in enumerate(self.photos):
            if photo["view"] in views and photo["pixmap"] is not None:
                self.photosList.setCurrentRow(i)
                return

    # --- state shown

    def suggested_trait(self):
        """The best trait to answer now among those visible on the photos, or None"""
        question = self.engine.next_question(self.views())
        return question.trait if question else None

    def refresh(self):
        """All traits in the order of the key, under the part of the animal they are seen on. The order does not follow
        the answers, so a trait is always found in the same place; the suggested one is selected."""
        suggested = self.suggested_trait()
        scrolled = self.traitsList.verticalScrollBar().value()
        self.traitsList.blockSignals(True)
        self.traitsList.clear()
        for a in self.engine.answers:
            if not a.trait:  # a rank, in records made without the questions
                self.add_heading(f"{a.rank.capitalize()}: {a.name}")
        for view, view_name in VIEWS.items():
            traits = [t for t in self.key.traits.values() if t.observation.views[0] == view]
            if traits:
                self.add_heading(view_name)
            for trait in traits:
                self.add_trait(trait, suggested)
        self.traitsList.doItemsLayout()
        self.traitsList.verticalScrollBar().setValue(scrolled)
        self.traitsList.blockSignals(False)
        given = sum(bool(a.trait) for a in self.engine.answers)
        self.traitsLabel.setText(f"Traits: {given} answered")
        self.choose_trait(suggested.id if suggested else None)
        self.show_candidates()

    def add_heading(self, text):
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        font = self.traitsList.font()
        font.setBold(True)
        item.setFont(font)
        item.setForeground(QtGui.QColor(theme.ACCENT))
        self.traitsList.addItem(item)

    def add_trait(self, trait, suggested):
        given, required = self.engine.answered(trait.id), self.engine.unmet_requirement(trait.id)
        state, note = "open", ""
        if given:
            state, note = "answered", self.states_text(given)
            if given.confidence != 1:
                names = {value: name for name, value in CONFIDENCES}
                note += f" ({names.get(given.confidence, f'{given.confidence:.0%}').lower()})"
        elif required:
            name = self.key.traits[required].name
            state, note = "blocked", f"{'does not apply' if self.engine.answered(required) else 'first answer'}: {name}"
        elif trait.id in self.engine.skipped:
            state, note = "skipped", "cannot see"
        elif trait is suggested:
            state, note = "suggested", "suggested"
        item = QListWidgetItem(self.trait_icons.get(state, self.no_icon), trait.name + (f"\n{note}" if note else ""))
        item.setData(Qt.UserRole, trait.id)
        item.setData(TRAIT_STATE, state)
        if state == "blocked":
            item.setFlags(Qt.NoItemFlags)
            item.setForeground(QtGui.QColor(theme.DISABLED))
        elif state == "suggested":
            font = self.traitsList.font()
            font.setBold(True)
            item.setFont(font)
        self.traitsList.addItem(item)

    def trait_item(self, trait_id):
        items = (self.traitsList.item(i) for i in range(self.traitsList.count()))
        return next((item for item in items if item.data(Qt.UserRole) == trait_id), None) if trait_id else None

    def choose_trait(self, trait_id):
        """Selects the trait and shows its question; None: no trait, the panel says what is missing"""
        item = self.trait_item(trait_id)
        if item is not None and not item.flags() & Qt.ItemIsEnabled:
            return
        self.traitsList.blockSignals(True)
        self.traitsList.setCurrentItem(item)
        if item is not None:
            self.traitsList.scrollToItem(item)
        self.traitsList.blockSignals(False)
        self.show_trait()

    @staticmethod
    def states_text(answer):
        return " or ".join(s.replace("_", " ") for s in sorted(answer.states))

    def current_trait(self):
        item = self.traitsList.currentItem()
        return self.key.traits.get(item.data(Qt.UserRole)) if item else None

    def show_trait(self, _=None):
        trait = self.current_trait()
        self.statesList.clear()
        given = self.engine.answered(trait.id) if trait else None
        self.answerButton.setText("Change answer" if given else "Answer")
        confidence = self.confidenceComboBox.findData(given.confidence) if given else 0
        self.confidenceComboBox.setCurrentIndex(max(confidence, 0))
        questions = self.engine.questions()
        if trait is None:
            self.questionLabel.setText("These photos show no other trait that separates the candidates."
                                       if questions else "No trait separates the candidates any more.")
            missing = {view for q in questions for view in q.trait.observation.views} - self.views()
            names = ", ".join(name.lower() for view, name in VIEWS.items() if view in missing)
            self.observationLabel.setText(f"A close-up would help: {names}. Click Add photos, or choose any trait from "
                                          "the list." if names else "Any other trait can be chosen from the list.")
            self.helpLabel.setText("")
            self.update_answer_button()
            return
        self.questionLabel.setText(trait.question)
        hint = f"Look at: {trait.observation.region}, {trait.observation.magnification}."
        if trait.note:
            hint += f" Note: {trait.note}."
        if not set(trait.observation.views) & self.views():
            hint += " None of the photos shows this part closely."
        if given:
            hint += " Already answered: a new answer replaces it."
        elif not questions:
            hint += " No trait separates the candidates any more; answers only add evidence."
        elif trait is not self.suggested_trait():
            hint += " Not the suggested trait."
        self.observationLabel.setText(hint)
        self.helpLabel.setText(trait.help)
        self.show_photo_of(trait)
        self.statesList.blockSignals(True)
        for sid, description in trait.states.items():
            item = QListWidgetItem(f"{sid.replace('_', ' ')}: {description}")
            item.setData(Qt.UserRole, sid)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if given and sid in given.states else Qt.Unchecked)
            images = trait.images.get(sid, ())
            if images and self.images_dir is not None:
                item.setIcon(QtGui.QIcon(str(self.images_dir / images[0].file)))
                item.setToolTip("\n".join(f"{i.file}: {i.credit} ({i.licence})" for i in images))
            self.statesList.addItem(item)
        self.statesList.blockSignals(False)
        self.update_answer_button()

    def checked_states(self):
        return [self.statesList.item(i).data(Qt.UserRole) for i in range(self.statesList.count())
                if self.statesList.item(i).checkState() == Qt.Checked]

    def update_answer_button(self, *_):
        self.answerButton.setEnabled(bool(self.checked_states()))
        self.skipButton.setEnabled(self.current_trait() is not None)
        self.undoButton.setEnabled(bool(self.engine.answers or self.engine.skipped))
        self.restartButton.setEnabled(bool(self.engine.answers or self.engine.skipped))

    def show_candidates(self):
        ranking = self.engine.ranking()
        candidates = self.engine.candidates()
        conclusion = self.engine.conclusion()
        if conclusion and len(candidates) == 1:
            text = f"Result: {conclusion[0]} {conclusion[1]}"
        elif conclusion:
            text = f"So far: {conclusion[0]} {conclusion[1]}, {len(candidates)} candidates"
        else:
            text = f"{len(candidates)} candidates"
        self.resultLabel.setText(text)
        shown = [(t, s) for t, s in ranking if t in candidates]
        self.candidatesTable.setRowCount(len(shown))
        for row, (taxon, share) in enumerate(shown):
            name = taxon.name if taxon.rank == "genus" else f"{taxon.name} ({taxon.rank})"
            for col, value in enumerate((name, taxon.lineage.get("family", ""), f"{share:.0%}")):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, taxon.id)
                if taxon.note:
                    item.setToolTip(taxon.note)
                self.candidatesTable.setItem(row, col, item)
        if shown:
            self.candidatesTable.selectRow(0)
        self.show_evidence()

    def show_evidence(self):
        rows = self.candidatesTable.selectionModel().selectedRows()
        if not rows:
            self.evidenceLabel.setText("")
            return
        tid = self.candidatesTable.item(rows[0].row(), 0).data(Qt.UserRole)
        taxon = self.key.taxa[tid]
        lines = []
        for answer, known, agrees in self.engine.evidence(tid):
            if not answer.trait:
                continue
            trait = self.key.traits[answer.trait]
            if agrees is None:
                lines.append(f"? {trait.name}: not known for {taxon.name}")
            elif agrees:
                lines.append(f"&#10003; {trait.name}: agrees")
            else:
                shows = " or ".join(s.replace("_", " ") for s in sorted(known))
                lines.append(f"<b>&#10007; {trait.name}: {taxon.name} shows {shows}</b>")
        sources = ", ".join(self.key.sources[s].citation.split(")")[0] + ")" for s in taxon.sources)
        lineage = " > ".join(taxon.lineage[r] for r in ("class", "order", "superfamily", "family", "subfamily")
                             if r in taxon.lineage)
        text = f"<b>{taxon.name}</b>: {lineage}<br>" + ("<br>".join(lines) or "No answers yet.")
        if taxon.note:
            text += f"<br><i>{taxon.note}</i>"
        self.evidenceLabel.setText(text + f"<br>Sources: {sources}")

    # --- actions

    def answer(self):
        trait, states = self.current_trait(), self.checked_states()
        if trait is None or not states or self.engine.unmet_requirement(trait.id):
            return
        before = {a.trait for a in self.engine.answers}
        self.engine.apply(trait.id, states, confidence=self.confidenceComboBox.currentData())
        self.refresh()
        self.tell_taken_back(before)
        self.changed.emit()

    def tell_taken_back(self, before):
        """Names the answers that went away because they depended on the changed one
        :param before: set - traits answered before the change, without those the person took back on purpose
        """
        gone = before - {a.trait for a in self.engine.answers}
        self.problemsLabel.setText("Taken back, because they depended on the changed answer: "
                                   + ", ".join(sorted(self.key.traits[t].name for t in gone if t)))
        self.problemsLabel.setVisible(bool(gone))

    def skip(self):
        trait = self.current_trait()
        if trait is not None:
            before = {a.trait for a in self.engine.answers} - {trait.id}
            self.engine.skip(trait.id)
            self.refresh()
            self.tell_taken_back(before)
            self.changed.emit()

    def undo(self):
        if self.engine.undo():
            self.problemsLabel.setVisible(False)
            self.refresh()
            self.changed.emit()

    def restart(self):
        self.engine = KeyEngine(self.key)
        self.problems = []
        self.problemsLabel.setVisible(False)
        self.refresh()
        self.changed.emit()

    def record(self):
        """The identification to save with the tardigrade, or None when nothing was answered and no photo added."""
        photos = [{"file": photo["file"], "view": photo["view"]} for photo in self.photos if photo["file"]]
        if not self.engine.answers and not self.engine.skipped and not photos:
            return None
        record = self.engine.to_record()
        if self.photos and not self.photos[0]["file"]:
            record["view"] = self.photos[0]["view"]
        if photos:
            record["photos"] = photos
        return record
