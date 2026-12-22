#
# Copyright (C) 2026 Wayne Mogg All rights reserved.
# This file may be used under the terms of the GNU GENERAL PUBLIC LICENSE Version 3 License
#

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from odbind.seismic3d import MergeMode, Seismic3D
from odbind.survey import Survey
from PySide6.QtCore import Slot

from shared.uijobqueue import JobPars, JobTask
from utils.zipmodelhelpers import import_zipmodel


def _is_default_spacings(value: Any) -> bool:
    """Return True when sample_spacings is unset or the modelinfo default."""
    if value is None:
        return True
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return True
        parts = [
            part.strip()
            for part in text.replace(';', ',').replace(' ', ',').split(',')
            if part.strip()
        ]
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        return False
    try:
        values = [float(part) for part in parts]
    except (TypeError, ValueError):
        return False
    return len(values) == 3 and all(abs(val - 1.0) < 1e-12 for val in values)


def _distance_unit_to_m(unit: Any) -> float:
    return 0.3048 if str(unit).strip().lower() in ('ft', 'feet', 'foot') else 1.0


def get_sample_spacings(survey: Survey, inputvol: Seismic3D,
                        velocity_mps: float | None) -> tuple[float, float, float]:
    """Return the (inline, crossline, z) sample spacings in metres."""
    info = survey.info()
    xy_to_m = _distance_unit_to_m(info.get('xyunit', 'm'))
    d_inl, d_crl = inputvol.bin_steps()
    d_inl *= xy_to_m
    d_crl *= xy_to_m

    z_step = float(inputvol.ranges.zrg[2])
    if inputvol.zistime:
        if velocity_mps is None or velocity_mps <= 0:
            raise ValueError("A positive velocity is required to determine Z sample spacing for time volumes.")
        z_unit = str(info.get('zunit', 'ms')).strip().lower()
        if z_unit == 's':
            z_step_ms = z_step * 1000.0
        elif z_unit == 'us':
            z_step_ms = z_step / 1000.0
        else:
            z_step_ms = z_step
        # Two-way travel time to depth: dz = v * dt / 2
        d_z = velocity_mps * z_step_ms / 2000.0
    else:
        z_to_m = _distance_unit_to_m(info.get('zunit', 'm'))
        d_z = z_step * z_to_m

    spacings = (float(d_inl), float(d_crl), float(d_z))
    if any(not math.isfinite(val) or val <= 0.0 for val in spacings):
        raise ValueError(f"Invalid sample spacings determined from input volume: {spacings}")
    return spacings


@dataclass(slots=True)
class ZipModelTaskPars(JobPars):
    model_path: str
    survey_name: str
    input_volume_names: list[str]
    output_volume_names: list[str]
    inline_range: tuple[int,int]
    crossline_range: tuple[int,int]
    z_range: tuple[float,float]
    batch_size: int
    chunk_size: tuple[int,int,int]
    overlap: tuple[int,int,int]
    merge_mode: int
    property_names: str
    formats: list[str]
    chunk_multiple: int = 1
    parameters: dict[str, Any] = field(default_factory=dict)
    velocity: float | None = None

class ZipModelTask(JobTask):
    def __init__(self, row: int, pars: ZipModelTaskPars):
        super().__init__(row, pars)

    @Slot()
    def run(self):
        thezipmodel = None
        result = ""
        try:
            if not isinstance(self.pars, ZipModelTaskPars ):
                return
            ZipModel = import_zipmodel(self.pars.model_path)
            survey = Survey(self.pars.survey_name)  # pyright: ignore[reportUnknownVariableType]
            Seismic3D.use_xarray = False
            inputvols = [Seismic3D(survey, volume_name) for volume_name in self.pars.input_volume_names]  # pyright: ignore[reportUnknownVariableType]
            zistime = inputvols[0].zistime  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]

            params: dict[str, Any] = dict(self.pars.parameters) if self.pars.parameters else {}
            if params.get('aspect_align', False) and _is_default_spacings(params.get('sample_spacings')):
                params['sample_spacings'] = get_sample_spacings(survey, inputvols[0], self.pars.velocity)
            thezipmodel = ZipModel(params)  # pyright: ignore[reportUnknownVariableType]

            target_chunk_shape = tuple(int(sz) for sz in self.pars.chunk_size)
            multiple = max(1, int(self.pars.chunk_multiple))
            get_input_chunksz = getattr(thezipmodel, 'get_input_chunksz', None)
            if callable(get_input_chunksz):
                chunk_shape = tuple(int(sz) for sz in get_input_chunksz(target_chunk_shape))
                if len(chunk_shape) != 3 or any(sz <= 0 for sz in chunk_shape):
                    raise ValueError(f"Model returned an invalid input chunk shape: {chunk_shape}")
                padded_shape = chunk_shape
            else:
                # Older ZipModels expect target-sized chunks, padded to the alignment multiple by the runner.
                chunk_shape = target_chunk_shape
                padded_shape = tuple(((sz + multiple - 1) // multiple) * multiple for sz in chunk_shape)

            chunksets = []
            for inputvol in inputvols:
                chunk = inputvol.chunk
                chunk.set_chunkpars(
                    volume=(self.pars.inline_range, self.pars.crossline_range, self.pars.z_range),
                    chunkshape=chunk_shape,
                    overlap=self.pars.overlap,
                    mergemode=MergeMode(self.pars.merge_mode)
                )
                chunksets.append(chunk[:])
            numchunks = len(inputvols[0].chunk)
            outputvols = [Seismic3D.create(
                                            survey,
                                            volume_name,
                                            self.pars.inline_range,
                                            self.pars.crossline_range,
                                            self.pars.z_range,
                                            components=[property_name],
                                            fmt=format,
                                            zistime=zistime,
                                            overwrite=True
            ) for volume_name, property_name, format in zip(self.pars.output_volume_names, self.pars.property_names, self.pars.formats)]
            batchsz = self.pars.batch_size
            numin = len(self.pars.input_volume_names)
            with thezipmodel as zm:
                for idx in range(0, numchunks, batchsz):
                    numbatch = min(batchsz,numchunks-idx)
                    model_input = np.empty((numbatch, numin, *padded_shape), dtype=np.float32)
                    nanarray = np.empty((numbatch, numin, *chunk_shape), dtype=np.bool)
                    infos = []
                    chunk_shapes = []
                    for bidx in range(numbatch):
                        infos.append([])
                        chunk_shapes.append([])
                        for cidx in range(numin):
                            data, info = next(chunksets[cidx])
                            infos[bidx].append(info)
                            chunk_data = np.nan_to_num(data[0])
                            shape = chunk_data.shape
                            chunk_shapes[bidx].append(shape)
                            nanarray[bidx, cidx, :shape[0], :shape[1], :shape[2]] = np.isnan(data[0])
                            pad_width = tuple((0, max(0, p - a)) for p, a in zip(padded_shape, shape))
                            if any(pad[1] > 0 for pad in pad_width):
                                chunk_data = np.pad(chunk_data, pad_width, mode='edge')
                            model_input[bidx,cidx,:,:,:] = chunk_data
                    if self.do_stop:
                        break
                    prediction = zm.predict(model_input)
                    for bidx in range(numbatch):
                        newinfo = infos[bidx][0]
                        for cidx, outputvol in enumerate(outputvols):
                            newinfo['comp'] = self.pars.property_names[cidx]
                            shape = chunk_shapes[bidx][cidx]
                            pred = prediction[bidx, cidx, :shape[0], :shape[1], :shape[2]]
                            pred[nanarray[bidx, cidx, :shape[0], :shape[1], :shape[2]]] = np.nan
                            outputvol.chunk[:] = ([pred], newinfo)
                    self.signals.progress.emit(self.row, round((idx+numbatch)/numchunks*100), "Running")
            self.signals.progress.emit(self.row, 0, "Saving")
            for idx, outputvol in enumerate(outputvols):
                outputvol.close()
                self.signals.progress.emit(self.row, round((idx+1)/len(outputvols)*100), "Saving")
            result = f"Completed at {time.strftime('%X')}"
        except Exception as e:
            result = f"Error: {e}"
        finally:
            if thezipmodel is not None:
                thezipmodel.cleanup()
            self.signals.finished.emit(self.row, result)
