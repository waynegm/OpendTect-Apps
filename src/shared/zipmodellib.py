#
# Copyright (C) 2026 Wayne Mogg All rights reserved.
# This file may be used under the terms of the GNU GENERAL PUBLIC LICENSE Version 3 License
#
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import Self, final, override

import torch


class SeisTransform(ABC):
    @abstractmethod
    def __call__(self, in_tensor: torch.Tensor) -> torch.Tensor:
        """Transform the input transform in_tensor -> out_tensor

        Parameters
        ----------
        in_tensor : torch.Tensor
            input data tensor. For 3D it has shape of [batchsz, channels, inline, crossline, z].
            For 2D it has shape [batchsz, channels, traces, z].

        Returns
        -------
        out_tensor: torch.Tensor
                output data tensor after the transform is applied to in_tensor. Returns a tensor
                with the same dimensions and batchsz as in_tensor.

        Raises
        ------
        NotImplementedError: If the subclass has not overridden this method.

        """
        raise NotImplementedError(f"Subclass {self.__class__.__name__} must implement this method.")

    @abstractmethod
    @override
    def __repr__(self) -> str:
        """Return a string summarising the transform."""
        raise NotImplementedError(f"Subclass {self.__class__.__name__} must implement this method.")

    @abstractmethod
    @override
    def __str__(self) -> str:
        """Return a user readable string describing the transform."""
        raise NotImplementedError(f"Subclass {self.__class__.__name__} must implement this method.")

    def is_noop(self) -> bool:
        """Based on the process parameters returns if the process causes no change to the input"""
        return False

class InvertableSeisTransform(ABC):
    @abstractmethod
    def invert(self, in_tensor: torch.Tensor) -> torch.Tensor:
        """Reverse a transform."""
        raise NotImplementedError(f"Subclass {self.__class__.__name__} must implement this method.")

class Compose:
    def __init__(self,
            transforms: Sequence[SeisTransform]|SeisTransform|None=None,

    ):
        if transforms is None:
            self._transforms: list[SeisTransform] = []
        elif isinstance(transforms,Callable):
            self._transforms = [transforms]
        else:
            self._transforms = [transform for transform in transforms if not transform.is_noop()]

    @override
    def __str__(self) ->str :
        return '->'.join([transform.__str__() for transform in self._transforms])

    def add(self, transform: SeisTransform) -> Self:
        if not transform.is_noop():
            self._transforms.append(transform)
        return self

    def insert_at(self, pos: int, transform: SeisTransform) -> Self:
        if not transform.is_noop():
            self._transforms.insert(pos, transform)
        return self

    def __call__(self, in_tensor: torch.Tensor) -> torch.Tensor:
        out_tensor = in_tensor.clone().detach()
        for transform in self._transforms:
            out_tensor = transform(out_tensor)
        return out_tensor

class NanFill3D(SeisTransform):
    """Replace NaNs"""
    def __init__(self, replace: float=0.0):
        self._replace: float = replace

    @override
    def __repr__(self):
        cls = self.__class__.__name__
        return f'{cls}({self._replace})'

    @override
    def __str__(self):
        return f"Replace NaN's with {self._replace}"

    @override
    def __call__(self, in_tensor: torch.Tensor) -> torch.Tensor:
        return torch.nan_to_num(in_tensor, nan=self._replace, out=in_tensor)

class MinMaxScaler3D(SeisTransform, InvertableSeisTransform):
    """Linear normalization to/from the range [min_val, max_val]"""
    def __init__(self, minval: float=0.0, maxval: float=1.0):
        self._min: float = minval
        self._max: float = maxval

    @override
    def __repr__(self):
        cls = self.__class__.__name__
        return f'{cls}({self._min}, {self._max})'

    @override
    def __str__(self):
        return f"Min-Max scaling to {self._min} - {self._max}"

    @override
    def __call__(self, in_tensor: torch.Tensor) -> torch.Tensor:
        self._in_min: torch.Tensor = in_tensor.amin(dim=(2,3,4), keepdim=True)
        self._in_max: torch.Tensor = in_tensor.amax(dim=(2,3,4), keepdim=True)
        in_tensor = (in_tensor-self._in_min)/(self._in_max-self._in_min+1e-8)*(self._max-self._min)+self._min
        return in_tensor

    @override
    def invert(self, in_tensor: torch.Tensor) -> torch.Tensor:
        in_tensor = (self._in_max-self._in_min)*(in_tensor-self._min)/(self._max-self._min)+self._in_min
        return in_tensor

    @override
    def is_noop(self) ->bool :
        return self._min==self._max

@final
class ZScoreClipScaler3D(SeisTransform, InvertableSeisTransform):
    """Linear nomralization to/from the range +/- standard deviations"""
    def __init__(self, minval: float=-1.0, maxval: float=1.0, stddevs: float=4.0,
                 doclip: bool=True, usezeros: bool=False):
        self._min = minval
        self._max = maxval
        self._stddevs: float = stddevs
        self._doclip: bool = doclip
        self._usezeros: bool = usezeros
        self._mean: torch.Tensor
        self._std: torch.Tensor
        if usezeros:
            self._scaler = self._scale_clipped if doclip else self._scale
        else:
            self._scaler = self._scale_exc_clipped if doclip else self._scale_exc

    def _scale(self, in_tensor: torch.Tensor) -> torch.Tensor:
        spatial_dims: tuple[int,int,int] = (2, 3, 4)
        mean = in_tensor.mean(dim=spatial_dims, keepdim=True)
        std = in_tensor.std(dim=spatial_dims, keepdim=True, unbiased=False)
        std = torch.clamp(std, min=1e-8)*self._stddevs
        in_tensor = (in_tensor - mean) / std
        return in_tensor

    def _scale_clipped(self, in_tensor: torch.Tensor) -> torch.Tensor:
        _ = torch.clamp(self._scale(in_tensor), min=-1, max=1, out=in_tensor)
        return in_tensor

    def _scale_exc(self, in_tensor: torch.Tensor) -> torch.Tensor:
        spatial_dims: tuple[int,int,int] = (2, 3, 4)
        mask: torch.Tensor = (in_tensor != 0).float()
        valid_counts = mask.sum(dim=spatial_dims, keepdim=True)
        valid_counts_clamped = torch.clamp(valid_counts, min=1)
        self._mean = (in_tensor * mask).sum(dim=spatial_dims, keepdim=True) / valid_counts_clamped
        squared_diff = ((in_tensor - self._mean) * mask) ** 2
        variance = squared_diff.sum(dim=spatial_dims, keepdim=True) / valid_counts_clamped
        std = torch.sqrt(variance)
        self._std = torch.clamp(std, min=1e-8) * self._stddevs
        in_tensor = (in_tensor - self._mean) / self._std
        in_tensor = in_tensor * mask
        return in_tensor

    def _scale_exc_clipped(self, in_tensor: torch.Tensor) -> torch.Tensor:
        _ = torch.clamp(self._scale_exc(in_tensor), min=-1, max=1, out=in_tensor)
        return in_tensor

    @override
    def __repr__(self):
        cls = self.__class__.__name__
        return f'{cls}({self._stddevs}, {self._doclip}, {self._usezeros})'

    @override
    def __str__(self):
        clipstr: str = 'clipped' if self._doclip else 'unclipped'
        zerostr: str = '' if self._usezeros else ', ignoring zeros'
        return f'ZScoreClip scaling to +/-{self._stddevs} standard deviations{zerostr} and {clipstr}'

    @override
    def __call__(self, in_tensor: torch.Tensor) -> torch.Tensor:
        in_tensor = self._scaler(in_tensor)

        return in_tensor

    @override
    def invert(self, in_tensor: torch.Tensor) -> torch.Tensor:
        in_tensor = in_tensor * self._std + self._mean
        return in_tensor

    @override
    def is_noop(self) ->bool :
            return self._stddevs<=0.0 or self._min==self._max

class GeomScaling3D(SeisTransform, InvertableSeisTransform):
    """Apply and remove geometric scaling"""
    def __init__(self, chunksz: tuple[int,int,int],
                 inl_scale: float=1.0,
                 crl_scale: float=1.0,
                 z_scale: float=1.0,
                 align: int=16,
                 mode: str='bicubic'
    ):
        self._in_chunksz: tuple[int,int,int] = chunksz
        self._scales: tuple[float,float,float] = (inl_scale, crl_scale, z_scale)
        self._align: int = align
        self._mode: str = mode
        self._chunksz: tuple[int,int,int] = self._compute_effective_shape()

    def _compute_effective_shape(self) -> tuple[int,int,int]:
        """Compute the rescaled tensor shape taking into account size constraints"""
        sizes: list[int] = []
        for sz, scl in zip(self._in_chunksz, self._scales):
            sizes.append(max(self._align, int(round(sz*scl)//self._align)*self._align))
        return (sizes[0], sizes[1], sizes[2])

    @override
    def __repr__(self):
        cls = self.__class__.__name__
        return f'{cls}({self._in_chunksz}, {self._scales[0]}, {self._scales[1]}, {self._scales[2]})'

    @override
    def __str__(self):
        return f"Geometric scaling from {self._in_chunksz} to {self._chunksz}"

    @override
    def __call__(self, in_tensor: torch.Tensor) -> torch.Tensor:
        return torch.nn.functional.interpolate(
                in_tensor,
                self._chunksz,
                mode = self._mode,
                align_corners=True
        )

    @override
    def invert(self, in_tensor: torch.Tensor) -> torch.Tensor:
        return torch.nn.functional.interpolate(
                in_tensor,
                self._in_chunksz,
                mode = self._mode,
                align_corners=True
        )

    @override
    def is_noop(self) ->bool :
            return (all(scale==1.0 for scale in self._scales) and
                    all(sz%self._align==0 for sz in self._in_chunksz))
