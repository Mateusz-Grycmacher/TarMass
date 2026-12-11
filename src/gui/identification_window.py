"""Window that walks the identification key for one tardigrade: the photo of the animal, the current question, the
candidates with the evidence, and the answers given so far. The key decides only from the answered traits; the class
predicted by the detector is not used."""
from PyQt5 import QtGui
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFrame, QGraphicsPixmapItem,
                             QGraphicsScene, QGraphicsView, QHBoxLayout, QHeaderView, QLabel, QListWidget,
                             QListWidgetItem, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from species_key import KeyEngine

CONFIDENCES = (("Sure", 1.0), ("Probably", 0.8), ("Not sure", 0.5))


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
        self.fitted = False

    def showEvent(self, event):
        super().showEvent(event)
        if not self.fitted:
            self.fitInView(self.item, Qt.KeepAspectRatio)
            self.fitted = True

    def wheelEvent(self, event):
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


class IdentificationWindow(QDialog):
    def __init__(self, key, pixmap, record=None, title="Tardigrade", images_dir=None, parent=None):
        super().__init__(parent)
        self.key = key
        self.images_dir = images_dir
        self.engine, self.problems = KeyEngine.from_record(key, record)
        self.setWindowTitle(f"Identify: {title}")
        self.resize(1180, 760)
        self.build(pixmap)
        self.refresh()

    # --- layout

    def build(self, pixmap):
        splitter = QSplitter(Qt.Horizontal, self)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.view = ZoomView(pixmap)
        self.view.setMinimumSize(QSize(320, 260))
        left_layout.addWidget(self.view, 3)
        answers_card, answers_layout = _card()
        answers_layout.addWidget(_label("Answers", "heading"))
        self.answersList = QListWidget()
        answers_layout.addWidget(self.answersList)
        buttons = QHBoxLayout()
        self.undoButton = QPushButton("Undo")
        self.undoButton.setToolTip("Take back the last answer or skip")
        self.restartButton = QPushButton("Start again")
        self.restartButton.setProperty("role", "danger")
        buttons.addWidget(self.undoButton)
        buttons.addWidget(self.restartButton)
        buttons.addStretch(1)
        answers_layout.addLayout(buttons)
        left_layout.addWidget(answers_card, 2)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        question_card, q = _card()
        header = QHBoxLayout()
        header.addWidget(_label("Trait", "hint", wrap=False))
        self.traitComboBox = QComboBox()
        self.traitComboBox.setToolTip("The suggested trait comes first; any other trait can be answered too")
        header.addWidget(self.traitComboBox, 1)
        q.addLayout(header)
        self.questionLabel = _label(role="heading")
        q.addWidget(self.questionLabel)
        self.observationLabel = _label(role="hint")
        q.addWidget(self.observationLabel)
        self.statesList = QListWidget()
        self.statesList.setIconSize(QSize(72, 72))
        self.statesList.setSelectionMode(QAbstractItemView.NoSelection)
        self.statesList.setWordWrap(True)
        q.addWidget(self.statesList, 1)
        q.addWidget(_label("Tick every state the animal may show; tick two when you cannot decide between them.",
                           "hint"))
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
        right_layout.addWidget(question_card, 3)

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
        r.addWidget(self.candidatesTable, 2)
        self.evidenceLabel = _label(role="hint")
        self.evidenceLabel.setTextFormat(Qt.RichText)
        r.addWidget(self.evidenceLabel, 1)
        right_layout.addWidget(result_card, 3)
        sources = "; ".join(s.citation.split(")")[0] + ")" for s in self.key.sources.values())
        right_layout.addWidget(_label(f"Key: {self.key.name} {self.key.version}. Sources: {sources}. "
                                      "Check the result against the sources.", "hint"))
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        self.buttonBox = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.addWidget(splitter, 1)
        if self.problems:
            layout.addWidget(_label("The key has changed since this identification was saved; some answers were "
                                    "left out: " + "; ".join(self.problems), "hint"))
        layout.addWidget(self.buttonBox)

        self.traitComboBox.currentIndexChanged.connect(self.show_trait)
        self.answerButton.clicked.connect(self.answer)
        self.skipButton.clicked.connect(self.skip)
        self.undoButton.clicked.connect(self.undo)
        self.restartButton.clicked.connect(self.restart)
        self.candidatesTable.itemSelectionChanged.connect(self.show_evidence)
        self.statesList.itemChanged.connect(self.update_answer_button)
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)

    # --- state shown

    def open_traits(self):
        """Traits not answered nor skipped: the suggested ones first (best first), then the rest by name."""
        suggested = [q.trait for q in self.engine.questions()]
        rest = sorted((t for t in self.key.traits.values()
                       if t not in suggested and t.id not in self.engine.skipped and not self.engine.answered(t.id)),
                      key=lambda t: t.name)
        return suggested, rest

    def refresh(self):
        suggested, rest = self.open_traits()
        self.traitComboBox.blockSignals(True)
        self.traitComboBox.clear()
        for i, trait in enumerate(suggested):
            self.traitComboBox.addItem(f"{trait.name} (suggested)" if i == 0 else trait.name, trait.id)
        if suggested and rest:
            self.traitComboBox.insertSeparator(self.traitComboBox.count())
        for trait in rest:
            self.traitComboBox.addItem(trait.name, trait.id)
        self.traitComboBox.setCurrentIndex(0 if self.traitComboBox.count() else -1)
        self.traitComboBox.blockSignals(False)
        self.show_trait()
        self.show_answers()
        self.show_candidates()

    def current_trait(self):
        tid = self.traitComboBox.currentData()
        return self.key.traits.get(tid) if tid else None

    def show_trait(self):
        trait = self.current_trait()
        self.statesList.clear()
        if trait is None:
            self.questionLabel.setText("All traits are answered or skipped.")
            self.observationLabel.setText("")
            self.update_answer_button()
            return
        suggested = bool(self.engine.questions()) and self.engine.questions()[0].trait is trait
        self.questionLabel.setText(trait.question)
        hint = f"Look at: {trait.observation.region}, {trait.observation.magnification}."
        if trait.note:
            hint += f" Note: {trait.note}."
        if not self.engine.questions():
            hint += " No trait separates the candidates any more; answers only add evidence."
        elif not suggested:
            hint += " Not the suggested trait."
        self.observationLabel.setText(hint)
        self.statesList.blockSignals(True)
        for sid, description in trait.states.items():
            item = QListWidgetItem(f"{sid.replace('_', ' ')}: {description}")
            item.setData(Qt.UserRole, sid)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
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

    def show_answers(self):
        self.answersList.clear()
        names = {value: name for name, value in CONFIDENCES}
        for a in self.engine.answers:
            if a.trait:
                trait = self.key.traits[a.trait]
                states = " or ".join(s.replace("_", " ") for s in sorted(a.states))
                text = f"{trait.name}: {states}"
            else:
                text = f"{a.rank.capitalize()}: {a.name}"
            self.answersList.addItem(f"{text}  ({names.get(a.confidence, f'{a.confidence:.0%}')})")
        for tid in sorted(self.engine.skipped):
            self.answersList.addItem(f"{self.key.traits[tid].name}: cannot see")
        self.update_answer_button()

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
        if trait is None or not states:
            return
        self.engine.apply(trait.id, states, confidence=self.confidenceComboBox.currentData())
        self.confidenceComboBox.setCurrentIndex(0)
        self.refresh()

    def skip(self):
        trait = self.current_trait()
        if trait is not None:
            self.engine.skip(trait.id)
            self.refresh()

    def undo(self):
        if self.engine.undo():
            self.refresh()

    def restart(self):
        self.engine = KeyEngine(self.key)
        self.problems = []
        self.refresh()

    def record(self):
        """The identification to save with the tardigrade, or None when nothing was answered."""
        if not self.engine.answers and not self.engine.skipped:
            return None
        return self.engine.to_record()
