#
# Copyright (C) 2026 Wayne Mogg All rights reserved.
# This file may be used under the terms of the GNU GENERAL PUBLIC LICENSE Version 3 License
#

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import torch

from odbind.seismic3d import Seismic3D
from odbind.survey import Survey

from utils.zipmodelhelpers import ZipModelInfoReader, is_seisimg2img

from shared.uijobqueue import uiJobQueue
from shared.uiodbind import (
    ChunkMergeMode,
    MultiSeismic3DInputSelGrp,
    MultiSeismic3DOutputSelGrp,
    Range3DSelGrp,
    SurveySel,
)
from shared.uitools import (
    uiDynamicParamsWidget,
    uiFileSel,
    uiLabelledLineEdit,
    uiSpinBoxRowWidget,
)
from zipmodel_runner.utils.zipmodeltask import ZipModelTask, ZipModelTaskPars, get_sample_spacings


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Zipmodel Runner")

        self.filesel = uiFileSel(
            label="ZipModel",
            filter="Zipmodels (*.zip)",
            caption="Select a ZipModel...",
            mode=QFileDialog.FileMode.ExistingFile
        )
        self.filesel.textChanged.connect(self.on_zipmodel_select)

        self.surveysel = SurveySel()
        self.inputgrp = MultiSeismic3DInputSelGrp(self.surveysel)
        self.outputgrp = MultiSeismic3DOutputSelGrp(self.surveysel)
        self.rangegrp = Range3DSelGrp(self.surveysel, title="Process Range")
        self.velocity = uiLabelledLineEdit(label="Velocity")
        self.velocity.setVisible(False)
        self._velocity_factor: float | None = None

        self.paramgrp = QGroupBox("Parameters")
        self.param_layout = QVBoxLayout()
        self.paramgrp.setLayout(self.param_layout)
        self.make_params()

        layout = QVBoxLayout()
        columns = QHBoxLayout()
        left_column = QVBoxLayout()
        left_column.addWidget(self.filesel)
        left_column.addWidget(self.paramgrp)
        left_column.addStretch()
        right_column = QVBoxLayout()
        right_column.addWidget(self.surveysel)
        right_column.addWidget(self.inputgrp)
        right_column.addWidget(self.outputgrp)
        right_column.addWidget(self.rangegrp)
        right_column.addWidget(self.velocity)
        columns.addLayout(left_column)
        columns.addLayout(right_column)
        layout.addLayout(columns)


        buttongrp = QHBoxLayout()
        self.add_button = QPushButton("Add")
        self.add_button.setEnabled(False)
        self.add_button.clicked.connect(self.on_add_button_clicked)
        self.start_button = QPushButton("Start")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.on_start_button_clicked)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.on_stop_button_clicked)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.on_delete_button_clicked)
        buttongrp.addWidget(self.add_button)
        buttongrp.addWidget(self.start_button)
        buttongrp.addWidget(self.stop_button)
        buttongrp.addWidget(self.delete_button)
        layout.addLayout(buttongrp)

        self.jobqueue = uiJobQueue(1)
        layout.addWidget(self.jobqueue)

        central_widget = QWidget()
        central_widget.setLayout(layout)
        self.setCentralWidget(central_widget)

        self.surveysel.currentTextChanged.connect(self.update_velocity_field)
        self.inputgrp.inputsChanged.connect(self.update_velocity_field)
        self.surveysel.currentTextChanged.connect(self.update_sample_spacings)
        self.inputgrp.inputsChanged.connect(self.update_sample_spacings)
        self.velocity.textChanged.connect(self.update_sample_spacings)
        self.update_velocity_field()

    def _get_velocity_mps(self) -> float | None:
        if self.velocity.isHidden():
            return None
        velocity_user = self._get_velocity_user_value()
        if velocity_user is None or velocity_user <= 0 or self._velocity_factor is None:
            return None
        return velocity_user * self._velocity_factor

    def update_sample_spacings(self, _text: str = ""):
        if not hasattr(self, 'modelinfo'):
            return
        params = self.modelinfo.get("parameters", {})
        if not isinstance(params, dict) or "sample_spacings" not in params:
            return
        survey_name = self.surveysel.currentText()
        inputs = self.inputgrp.get_inputs()
        if not survey_name or not inputs or not all(inputs):
            return
        try:
            survey = Survey(survey_name)
            vol = Seismic3D(survey, inputs[0])
            spacings = get_sample_spacings(survey, vol, self._get_velocity_mps())
        except Exception:
            return
        text = ','.join(f"{val:.6g}" for val in spacings)
        self.extra_params.set_values({"sample_spacings": text})

    def update_velocity_field(self, _text: str = ""):
        survey_name = self.surveysel.currentText()
        inputs = self.inputgrp.get_inputs()
        if not survey_name or not inputs or not all(inputs):
            self.velocity.setVisible(False)
            return
        try:
            survey = Survey(survey_name)
            info = survey.info()
            factor = float(info["velocity_unit_si_factor"])
            unit = str(info["velocity_unit"])
            zistime = all(Seismic3D(survey, name).zistime for name in inputs)
        except Exception:
            self.velocity.setVisible(False)
            return
        if not zistime or factor <= 0:
            self.velocity.setVisible(False)
            return
        old_factor = self._velocity_factor
        self._velocity_factor = factor
        if old_factor is not None and old_factor != factor:
            self.velocity.clear()
        min_user = 1000.0 / factor
        max_user = 7000.0 / factor
        validator = QDoubleValidator(min_user, max_user, 3, self.velocity.input)
        validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        self.velocity.input.setValidator(validator)
        self.velocity.input.setPlaceholderText(f"{min_user:g} - {max_user:g}")
        self.velocity.label.setText(f"Velocity ({unit})")
        self.velocity.label.adjustSize()
        self.velocity.setVisible(True)

    def _get_velocity_user_value(self) -> float | None:
        text = self.velocity.text().strip()
        if not text:
            return None
        value, ok = QLocale().toDouble(text)
        if not ok:
            return None
        return value

    def on_delete_button_clicked(self):
        self.jobqueue.delete_selected()
        if self.jobqueue.size()==0:
            self.delete_button.setEnabled(False)
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(False)

    def on_add_button_clicked(self):
        if not self.fillpars():
            return
        job = ZipModelTask(self.jobqueue.rowCount(),self.pars)
        self.jobqueue.add_job(job)
        if self.jobqueue.size()==1:
            self.delete_button.setEnabled(False)
            self.stop_button.setEnabled(False)
        else:
            self.delete_button.setEnabled(True)
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)


    def on_start_button_clicked(self):
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)

    def on_stop_button_clicked(self):
        pass

    def on_zipmodel_select(self):
        try:
            if hasattr(self, 'worker') and self.worker is not None and self.worker.isRunning():
                self.worker = None
        except RuntimeError:
            self.worker = None

        self.add_button.setEnabled(False)
        self.extra_params.clear()
        self.filesel.button.setEnabled(False)
        zipmodel_path = self.filesel.path()
        self.worker = ZipModelInfoReader(zipmodel_path)
        self.worker.info_loaded.connect(self.on_modelinfo_loaded)
        self.worker.error_occurred.connect(self.on_error)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.finished.connect(lambda: self.filesel.button.setEnabled(True))
        self.worker.start()

    def on_error(self, errormsg:str):
        self.extra_params.clear()
        _ = QMessageBox.critical(self, "Error", errormsg)

    def on_modelinfo_loaded(self, modelinfo):
        if not is_seisimg2img(modelinfo):
            _ = QMessageBox.critical(self, "Error", f"Unsupported learning type: {modelinfo.learn_type}")
            return

        self.modelinfo = modelinfo
        self.inputgrp.update_inputs(modelinfo["input_names"])
        self.outputgrp.update_outputs(modelinfo["output_names"])
        self.update_params(modelinfo)
        self.add_button.setEnabled(True)

    def get_final_range(self):
        selrange = self.rangegrp.get_ranges()
        datarange = self.inputgrp.get_common_range()
        ranges = []
        for selrng, datarng in zip(selrange, datarange):
            rng = list(datarng)
            rng[0] = max(rng[0], selrng[0])
            rng[1] = min(rng[1], selrng[1])
            ranges.append(rng)
        return ranges

    def get_work_shape(self, ranges, first_input: str) -> tuple[int, int, int]:
        inlrg, crlrg, zrg = ranges
        niln = int((inlrg[1] - inlrg[0]) / inlrg[2]) + 1 if inlrg[1] >= inlrg[0] else 0
        ncrl = int((crlrg[1] - crlrg[0]) / crlrg[2]) + 1 if crlrg[1] >= crlrg[0] else 0
        survey = Survey(self.surveysel.currentText())
        seis = Seismic3D(survey, first_input)
        zstart = seis.z_index(zrg[0])
        zstop = seis.z_index(zrg[1])
        nz = zstop - zstart + 1 if zstart >= 0 and zstop >= zstart else 0
        return (niln, ncrl, nz)

    def get_chunk_size(self, requested: tuple[int, ...],
                       work_shape: tuple[int, ...],
                       multiple: int) -> tuple[int, ...]:
        chunks: list[int] = []
        for req, size in zip(requested, work_shape):
            req = max(1, int(req))
            size = max(1, int(size))
            if req > size:
                chunk = ((size + multiple - 1) // multiple) * multiple
            else:
                chunk = req
                if multiple > 1 and chunk >= multiple:
                    chunk = (chunk // multiple) * multiple
            chunks.append(chunk)
        return tuple(chunks)

    def fillpars(self) -> bool:
        inputs = self.inputgrp.get_inputs()
        if not inputs or not all(inputs):
            _ = QMessageBox.warning(self, "Missing Inputs", "All inputs must be assigned before adding a run.")
            return False
        outputs = self.outputgrp.get_outputs()
        if not outputs or not all(outputs):
            _ = QMessageBox.warning(self, "Missing Outputs", "All outputs must be assigned before adding a run.")
            return False
        translators = self.outputgrp.get_translators()
        if not translators or not all(translators):
            _ = QMessageBox.warning(self, "Missing Output Format", "All outputs must have a valid format before adding a run.")
            return False
        velocity_mps: float | None = None
        if not self.velocity.isHidden():
            velocity_user = self._get_velocity_user_value()
            if velocity_user is None or velocity_user <= 0:
                _ = QMessageBox.warning(self, "Invalid Velocity", "Enter a positive velocity value.")
                return False
            if self._velocity_factor is None:
                _ = QMessageBox.warning(self, "Invalid Velocity", "Velocity is not available for this survey.")
                return False
            velocity_mps = velocity_user * self._velocity_factor
            if velocity_mps < 1000.0 - 1e-6 or velocity_mps > 7000.0 + 1e-6:
                _ = QMessageBox.warning(self, "Invalid Velocity", "Velocity must be between 1000 and 7000 m/s equivalent.")
                return False
        inlrg, crlrg, zrg = self.get_final_range()
        ranges = (inlrg, crlrg, zrg)
        work_shape = self.get_work_shape(ranges, inputs[0])
        if any(size <= 0 for size in work_shape):
            _ = QMessageBox.warning(self, "Invalid Process Range", "The Process Range does not intersect the input volume.")
            return False
        size_hint = self.modelinfo.get("size_hint", [])
        chunk_multiple = int(size_hint[1]) if len(size_hint) > 1 and size_hint[1] else 1
        chunk_multiple = max(1, chunk_multiple)
        requested_chunk_size = self.chunksz.get_values()
        chunk_size = self.get_chunk_size(requested_chunk_size, work_shape, chunk_multiple)
        if chunk_size != requested_chunk_size:
            self.chunksz.set_values(chunk_size)
        self.pars = ZipModelTaskPars(
            name=self.modelinfo["model_name"],
            model_path=self.filesel.path(),
            survey_name=self.surveysel.currentText(),
            input_volume_names=inputs,
            output_volume_names=outputs,
            inline_range=inlrg,
            crossline_range=crlrg,
            z_range=zrg,
            batch_size=self.batchsz.get_values()[0],
            chunk_size=chunk_size,
            overlap=self.overlap.get_values(),
            merge_mode=self.mergemode.currentIndex(),
            property_names=self.modelinfo["output_names"],
            formats=translators,
            chunk_multiple=chunk_multiple,
            parameters=self.extra_params.get_values(),
            velocity=velocity_mps,
        )
        return True

    def make_params(self):
        self.param_layout.setContentsMargins(5, 5, 5, 5)
        toplayout = QHBoxLayout()
        toplayout.setSpacing(30)
        self.batchsz = uiSpinBoxRowWidget(prefix=[""], label="Batch Size", withsym=False)
        self.batchsz.set_range(-1, 1, 8, 1)
        toplayout.addWidget(self.batchsz, 0, Qt.AlignmentFlag.AlignTop)
        self.mergemode = ChunkMergeMode()
        toplayout.addWidget(self.mergemode, 1, Qt.AlignmentFlag.AlignTop)
        self.param_layout.addLayout(toplayout)
        self.chunksz = uiSpinBoxRowWidget(label="Model Chunk Size")
        self.chunksz.set_range(-1, 1, 1024, 16)
        self.param_layout.addWidget(self.chunksz)
        self.overlap = uiSpinBoxRowWidget(label="Overlap %")
        self.overlap.set_range(-1, 0, 60, 1)
        self.overlap.set_values((10,10,10,))
        self.param_layout.addWidget(self.overlap)
        self.extra_params = uiDynamicParamsWidget()
        self.param_layout.addWidget(self.extra_params)
        self.param_layout.addStretch()

    def update_params(self, modelinfo):
        self.mergemode.initui()
        size_hint = modelinfo.get("size_hint", [])
        if size_hint and size_hint[0]:
            hint = int(size_hint[0])
            chunksz = [hint, hint, hint]
        else:
            input_shape = modelinfo.get("input_shape", [])
            chunksz = [int(sz) if sz else 64 for sz in input_shape[2:5]]
            chunksz += [64] * (3 - len(chunksz))
        self.chunksz.set_values(tuple(chunksz))
        params = modelinfo.get("parameters", {})
        self.extra_params.set_parameters(params)
        self.update_sample_spacings()
