#
# Copyright (C) 2026 Wayne Mogg All rights reserved.
# This file may be used under the terms of the GNU GENERAL PUBLIC LICENSE Version 3 License
#

import os
import sys
from collections import namedtuple
from importlib.util import find_spec

from odbind.seismic3d import MergeMode, Seismic3D
from odbind.survey import Survey
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from shared.uitools import uiLabelledComboBox, uiLabelledLineEdit, uiSpinBoxRowWidget

Shape = namedtuple('Shape', ['ninl', 'ncrl', 'nz'])
Sampling = namedtuple('Sampling', ['inlrg', 'crlrg', 'zrg'])

class SurveySel(uiLabelledComboBox):
    def __init__(self, label:str="Survey", above:bool=True, parent: QWidget|None=None):
        super().__init__(label=label, above=above, parent=parent)
        self.addItems(Survey.names())
        self.setCurrentIndex(0)

class Seismic3DSel(uiLabelledComboBox):
    def __init__(self, label:str="Input Volume", above:bool=True, parent: QWidget|None=None):
        super().__init__(label=label, above=above, parent=parent)

    def setSurvey(self, text:str):
        _ = self.blockSignals(True)
        self.clear()
        self.addItems(Seismic3D.names(Survey(text)))
        self.setCurrentIndex(0)
        _ = self.blockSignals(False)

class MultiSeismic3DInputSelGrp(QGroupBox):
    inputsChanged: Signal = Signal()

    def __init__(self, surveysel: SurveySel, title:str="Input Volumes", parent: QWidget|None=None):
        super().__init__(title, parent=parent)
        self._surveysel: SurveySel = surveysel
        self._layout: QVBoxLayout = QVBoxLayout()
        self._layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(self._layout)
        self.update_inputs()

    def _on_input_changed(self, _text: str = ""):
        self.inputsChanged.emit()

    def update_inputs(self, names: list[str] | None = None):
        names = names or ['Input']
        while self._layout.count() > len(names):
            layout_item = self._layout.takeAt(self._layout.count()-1)
            widget = layout_item.widget()
            if widget:
                if isinstance(widget, Seismic3DSel):
                    try:
                        _ = self._surveysel.currentTextChanged.disconnect(widget.setSurvey)
                    except RuntimeError:
                        pass
                    try:
                        _ = widget.currentTextChanged.disconnect(self._on_input_changed)
                    except RuntimeError:
                        pass
                widget.deleteLater()

        while self._layout.count()<len(names):
            entry = Seismic3DSel()
            _ = self._surveysel.currentTextChanged.connect(entry.setSurvey)
            _ = entry.currentTextChanged.connect(self._on_input_changed)
            entry.setSurvey(self._surveysel.currentText())
            self._layout.addWidget(entry)

        for idx, name in enumerate(names):
            layout_item = self._layout.itemAt(idx)
            widget = layout_item.widget()
            if isinstance(widget, Seismic3DSel):
                widget.label.setText(name)
                widget.label.adjustSize()
        self.inputsChanged.emit()

    def get_inputs(self) -> list[str]:
        inputs: list[str] = []
        for idx in range(self._layout.count()):
            layout_item = self._layout.itemAt(idx)
            widget = layout_item.widget()
            if isinstance(widget, Seismic3DSel):
                inputs.append(widget.currentText())
        return inputs

    def get_common_range(self) -> Sampling:
        survey = Survey(self._surveysel.currentText())
        ranges = [survey.inlrange,survey.crlrange,survey.zrange]
        for input in self.get_inputs():
            seis = Seismic3D(survey, input)
            sampling = seis.ranges
            for seisrng, rng in zip(sampling,ranges):
                rng[0] = max(rng[0], seisrng[0])
                rng[1] = min(rng[1], seisrng[1])
        return Sampling(*ranges)

class MultiSeismic3DOutputSelGrp(QGroupBox):
    def __init__(self, surveysel: SurveySel, title:str="Output Volumes", parent: QWidget|None = None):
        super().__init__(title, parent)
        self._surveysel: SurveySel = surveysel
        self._layout: QVBoxLayout = QVBoxLayout()
        self._layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(self._layout)
        self.update_outputs()

    def update_outputs(self, names: list[str] | None = None):
        names = names or ['Output']
        while self._layout.count() > len(names):
            layout_item = self._layout.takeAt(self._layout.count()-1)
            widget = layout_item.widget()
            if widget:
                if isinstance(widget, ODObjectSel):
                    try:
                        _ = self._surveysel.currentTextChanged.disconnect(widget.setSurvey)
                    except RuntimeError:
                        pass
                widget.deleteLater()

        while self._layout.count()<len(names):
            entry = ODObjectSel(translatorgrp="Seismic Data")
            _ = self._surveysel.currentTextChanged.connect(entry.setSurvey)
            entry.setSurvey(self._surveysel.currentText())
            self._layout.addWidget(entry)

        for idx, name in enumerate(names):
            layout_item = self._layout.itemAt(idx)
            widget = layout_item.widget()
            if isinstance(widget, ODObjectSel):
                widget.label.setText(name)
                widget.label.adjustSize()

    def get_outputs(self) -> list[str]:
        outputs: list[str] = []
        for idx in range(self._layout.count()):
            layout_item = self._layout.itemAt(idx)
            widget = layout_item.widget()
            if isinstance(widget, ODObjectSel):
                outputs.append(widget.text())
        return outputs

    def get_translators(self) -> list[str]:
        transls: list[str] = []
        for idx in range(self._layout.count()):
            layout_item = self._layout.itemAt(idx)
            widget = layout_item.widget()
            if isinstance(widget, ODObjectSel):
                transls.append(widget.chosen_translator())
        return transls

class Range3DSelGrp(QGroupBox):
    rangeChanged: Signal = Signal(Sampling)

    def __init__(self, surveysel: SurveySel, title: str="Process Range", withstep: bool=False,
                 stepsnap:bool=False, parent: QWidget|None=None):
        super().__init__(title, parent=parent)
        self._surveysel: SurveySel = surveysel
        self._ranges: list[uiSpinBoxRowWidget] = []
        self._layout: QVBoxLayout = QVBoxLayout()
        self.setLayout(self._layout)
        self._layout.setContentsMargins(5, 5, 5, 5)
        self._withstep: bool = withstep
        self._stepsnap: bool = stepsnap
        self.make_ui()
        _ = self._surveysel.currentTextChanged.connect(self._on_survey_changed)
        self._on_survey_changed(surveysel.currentText())

    def _on_survey_changed(self, surveynm: str):
        survey = Survey(surveynm)
        sampling = Sampling(survey.inlrange,survey.crlrange,survey.zrange)
        self.set_world_range(sampling)
        self.set_ranges(sampling)

    def _on_range_change(self):
        for range in self._ranges:
            values = range.get_values()
            if values[1] < values[0]:
                _ = range.blockSignals(True)
                range.set_values((values[0], values[0]))
                _ = range.blockSignals(False)
        self.rangeChanged.emit(self.get_ranges())

    def set_world_range(self, ranges: Sampling):
        for idx, rng in enumerate(self._ranges):
            for ridx in range(3 if self._withstep else 2):
                rng.set_range(ridx, *ranges[idx])

    def make_ui(self):
        for name in ("Inlines", "Crosslines", "Z"):
            if self._withstep:
                range = uiSpinBoxRowWidget(label=name, above=False, withsym=False, prefix=("start", "stop", "step"))
            else:
                range = uiSpinBoxRowWidget(label=name, above=False, withsym=False, prefix=("start", "stop"))
            _ = range.valuesChanged.connect(self._on_range_change)
            self._ranges.append(range)
            self._layout.addWidget(range)

    def set_ranges(self, ranges: Sampling):
        for range, newrng in zip(self._ranges, ranges):
            if self._withstep:
                range.set_values(newrng)
            else:
                range.set_values(newrng[:2])

    def get_ranges(self) -> Sampling:
        return Sampling(self._ranges[0].get_values(), self._ranges[1].get_values(), self._ranges[2].get_values())

class ChunkMergeMode(uiLabelledComboBox):
    def __init__(self, label:str="Merge Mode", above:bool=True, parent: QWidget|None=None):
        super().__init__(label=label, above=above, parent=parent)

    def initui(self):
        self.clear()
        modes: list[str] = [mode.name for mode in MergeMode]
        self.addItems(modes)
        self.setCurrentIndex(MergeMode.Blend)

class ODObjectSel(QWidget):
    def __init__(self,
            translatorgrp: str="Seismic Data",
            label:str="Object",
            above:bool=True,
            parent: QWidget|None=None):
        super().__init__(parent)
        self.translatorgrp: str = translatorgrp
        keys = Survey.translkeys(translatorgrp, False)
        self.translator: str = keys[0] if keys else ""
        self.above: bool = above
        self.input: QComboBox = QComboBox()
        self.input.setEditable(True)
        self.input.setDuplicatesEnabled(False)
        self.input.setInsertPolicy(QComboBox.InsertPolicy.InsertAtCurrent)
        self.input.setPlaceholderText("Type or select...")
        self.input.setMaxVisibleItems(10)
        self.input.setStyleSheet("QComboBox { combobox-popup: 0; }")
        self.input.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.button: QPushButton = QPushButton("Select")
        _ = self.button.clicked.connect(self.show_dialog)
        self.label: QLabel = QLabel(label)
        self.label.setBuddy(self.input)
        if above:
            labelled_layout = QVBoxLayout(self)
            layout = QHBoxLayout()
        else:
            labelled_layout = QHBoxLayout(self)
            layout = labelled_layout
        labelled_layout.setContentsMargins(0, 0, 0, 0)
        labelled_layout.addWidget(self.label)
        if above:
            labelled_layout.addLayout(layout)
        else:
            layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.input, 1)
        layout.addWidget(self.button)

        self.buttonClicked = self.button.clicked
        self.textChanged = self.input.currentTextChanged

    def setSurvey(self, survey_name: str):
        self.survey = survey_name
        self.input.clear()

    def show_dialog(self):
        caption = "Select output " + self.translatorgrp
        dlg = ODObjectSelDlg(self.survey, self.translatorgrp, caption=caption, parent=self)
        dlg.clear()
        dlg.addItems(Survey(self.survey).get_object_names(self.translatorgrp))
        _ = dlg.exec()
        if dlg.result()==QDialog.DialogCode.Accepted:
            if self.input.findText(dlg.text())==-1:
                self.input.addItem(dlg.text())
            self.input.setCurrentText(dlg.text())
            self.translator = dlg.chosen_translator()

    def text(self) -> str:
        return self.input.currentText()

    def chosen_translator(self) -> str:
        return self.translator

class ODObjectSelDlg(QDialog):
    def __init__(self,
        survey: str,
        trgrpnm: str,
        label:str="Object",
        above:bool=True,
        caption: str="Select an Object",
        parent: QWidget|None = None):
        super().__init__(parent)
        self.setWindowTitle(caption)
        self.object_list: QListWidget = QListWidget()
        sp = self.object_list.sizePolicy()
        sp.setVerticalPolicy(QSizePolicy.Policy.Expanding)
        self.object_list.setSizePolicy(sp)
        self.translator: uiLabelledComboBox = uiLabelledComboBox(label="Write to", above=False)
        self.translator.addItems(Survey.translkeys(trgrpnm, False))
        self.object_name: uiLabelledLineEdit = uiLabelledLineEdit(label="Name", above=False)
        main_layout = QVBoxLayout()
        form_layout = QFormLayout()
        form_layout.addRow("", self.object_list)
        form_layout.addRow(self.translator.label, self.translator.input)
        form_layout.addRow(self.object_name.label, self.object_name.input)
        main_layout.addLayout(form_layout)
        main_layout.addStretch()
        main_layout.addWidget(self.translator)
        main_layout.addWidget(self.object_name)
        _ = self.object_list.currentTextChanged.connect(self.object_name.setText)

        button_layout: QHBoxLayout = QHBoxLayout()
        self.ok_button: QPushButton = QPushButton("OK")
        self.cancel_button: QPushButton = QPushButton("Cancel")
        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        main_layout.addLayout(button_layout)
        _ = self.ok_button.clicked.connect(self.accept)
        _ = self.cancel_button.clicked.connect(self.reject)

        self.setLayout(main_layout)
        self.textChanged = self.object_name.textChanged

    def clear(self):
        self.object_list.clear()

    def addItems(self, items: list[str]):
        self.object_list.addItems(items)

    def text(self) -> str:
        return self.object_name.text()

    def chosen_translator(self) -> str:
        return self.translator.currentText()

def odbind_found() -> bool:
    if find_spec("odbind") is None:
        seldir = QFileDialog.getExistingDirectory(
            None,
            caption="Select the OpendTect Pro installation root",
            dir="",
            options=QFileDialog.Option.ShowDirsOnly
        )
        if seldir:
            odpython_path = os.path.join(seldir, "bin", "python")
            if os.path.exists(odpython_path) and odpython_path not in sys.path:
                sys.path.insert(0, odpython_path)
    return find_spec("odbind") is not None
