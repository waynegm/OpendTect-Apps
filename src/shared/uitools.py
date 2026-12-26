#
# Copyright (C) 2026 Wayne Mogg All rights reserved.
# This file may be used under the terms of the GNU GENERAL PUBLIC LICENSE Version 3 License
#

from decimal import Decimal, InvalidOperation
from typing import Any

from PySide6.QtCore import Qt, Signal, SignalInstance
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class uiLabelledLineEdit(QWidget):
    """A labelled textbox"""

    def __init__(self,
            label: str="LineEdit",
            above: bool=True,
            parent: QWidget|None=None):
        super().__init__(parent)
        if above:
            layout = QVBoxLayout(self)
        else:
            layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.input: QLineEdit = QLineEdit()
        self.label: QLabel = QLabel(label)
        self.label.setBuddy(self.input)
        layout.addWidget(self.label)
        layout.addWidget(self.input, 1)

        self.textChanged: SignalInstance = self.input.textChanged

    def text(self) -> str:
        return self.input.text()

    def setText(self, text: str):
        self.input.setText(text)

    def clear(self):
        self.input.clear()

    def blockSignals(self, block: bool) -> bool:
        _ = self.input.blockSignals(block)
        return super().blockSignals(block)


class uiLabelledComboBox(QWidget):
    """A labelled combobox"""

    def __init__(self,
            label: str="ComboBox",
            above: bool=True,
            parent: QWidget|None=None):
        super().__init__(parent)
        if above:
            layout = QVBoxLayout(self)
        else:
            layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.input: QComboBox = QComboBox()
        self.input.setMaxVisibleItems(10)
        self.input.setStyleSheet("QComboBox { combobox-popup: 0; }")
        self.input.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.label: QLabel = QLabel(label)
        self.label.setBuddy(self.input)
        layout.addWidget(self.label)
        layout.addWidget(self.input, 1)

        self.currentIndexChanged: SignalInstance = self.input.currentIndexChanged
        self.currentTextChanged: SignalInstance = self.input.currentTextChanged

    def addItem(self, text: str, userData: str|None=None):
        self.input.addItem(text, userData)

    def addItems(self, texts: list[str]):
        self.input.addItems(texts)

    def clear(self):
        self.input.clear()

    def currentText(self) -> str:
        return self.input.currentText()

    def currentIndex(self) -> int:
        return self.input.currentIndex()

    def setCurrentIndex(self, index: int):
        self.input.setCurrentIndex(index)

    def setCurrentText(self, text: str):
        self.setCurrentIndex(self.input.findText(text))

    def setLabelWidth(self, width: int):
        self.label.setFixedWidth(width)

    def blockSignals(self, block: bool) -> bool:
        _ = self.input.blockSignals(block)
        return super().blockSignals(block)

class uiFileSel(QWidget):
    """A file selection widget"""

    def __init__(self,
            label: str="FileSel",
            above: bool=True,
            start:str=".",
            filter:str="All files (*)",
            caption:str="",
            mode:QFileDialog.FileMode=QFileDialog.FileMode.AnyFile,
            parent: QWidget|None=None):
        super().__init__(parent)
        self.mode: QFileDialog.FileMode = mode
        self.start: str = start
        self.filter: str = filter
        if caption:
            self.defcaption: str = caption
        else:
            self.defcaption = "Select a Folder..." if self.mode==QFileDialog.FileMode.Directory else "Select a File..."
        self.caption: str = self.defcaption

        self.input: QLineEdit = QLineEdit()
        self.input.setPlaceholderText(self.caption)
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
        self.textChanged: SignalInstance = self.input.textChanged


    def show_dialog(self):
        if self.mode==QFileDialog.FileMode.Directory:
            thepath = QFileDialog.getExistingDirectory(
                self,
                caption = self.caption,
                dir = self.start,
                options = QFileDialog.Option.ShowDirsOnly
            )
        elif self.mode==QFileDialog.FileMode.ExistingFile:
            thepath, _ = QFileDialog.getOpenFileName(
                self,
                caption = self.caption,
                dir = self.start,
                filter = self.filter
            )
        elif self.mode==QFileDialog.FileMode.AnyFile:
            thepath, _ = QFileDialog.getSaveFileName(
                self,
                caption = self.caption,
                dir = self.start,
                filter = self.filter
            )
        else:
            _ = QMessageBox.critical(
                    self,
                    "Error: ⚠️ Unsupported FileMode",
                    "This widget can only be used to select a single folder or file"
                )
            return
        if thepath:
            self.input.setText(thepath)

    def path(self) -> str:
        thepath = self.input.text()
        if thepath==self.defcaption:
            return ""
        else:
            return thepath

class uiPrefixSpinBox(QSpinBox):
    """Custom spin box that enforces a read-only text prefix."""
    def __init__(self, prefix_text: str, parent: QWidget|None = None):
        super().__init__(parent)
        if prefix_text:
            self.setPrefix(f"{prefix_text}: ")

class uiPrefixDoubleSpinBox(QDoubleSpinBox):
    """Custom double spin box that enforces a read-only text prefix."""
    def __init__(self, prefix_text: str, parent: QWidget|None = None):
        super().__init__(parent)
        if prefix_text:
            self.setPrefix(f"{prefix_text}: ")

class uiSpinBoxRowWidget(QWidget):
    """A row of spinboxes with labels inside the input box."""

    valuesChanged: Signal = Signal(tuple)

    def __init__(self,
            prefix: tuple[str, ...] = ("inl", "crl", "z"),
            label: str = "SpinBoxes",
            above: bool=True,
            withsym: bool=True,
            parent: QWidget|None = None):
        super().__init__(parent)
        self._is_syncing: bool = False
        self.withsym: bool = withsym

        self.label: QLabel = QLabel(label)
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

        layout.setSpacing(15)
        self.spinners: list[uiPrefixSpinBox] = []
        for idx, nm in enumerate(prefix):
            spinbox = uiPrefixSpinBox(nm)
            self.spinners.append(spinbox)
            layout.addWidget(spinbox)
            _ = spinbox.valueChanged.connect(lambda val, theidx=idx: self.value_changedcb(theidx,val))
        self.label.setBuddy(self.spinners[0])

        if self.withsym:
            self.symmetric: QCheckBox = QCheckBox("Symmetric")
            _ = self.symmetric.toggled.connect(self.symmetry_cb)
            layout.addWidget(self.symmetric)

    def numbox(self):
        return len(self.spinners)

    def set_range(self, index: int, min_val: int, max_val: int, step_val: int):
        """Helper to modify ranges and step increments of spin boxes."""
        if index<0:
            for sb in self.spinners:
                sb.setRange(min_val, max_val)
                sb.setSingleStep(step_val)
        elif 0 <= index < len(self.spinners):
            sb = self.spinners[index]
            sb.setRange(min_val, max_val)
            sb.setSingleStep(step_val)

    def set_values(self, values: tuple[int, ...]):
        for sb, val in zip(self.spinners, values) :
            _ = sb.blockSignals(True)
            if self.withsym and self.symmetric.isChecked():
                sb.setValue(values[0])
            else:
                sb.setValue(val)
            _ =sb.blockSignals(False)
        self.valuesChanged.emit(self.get_values())

    def get_values(self):
        return tuple([sb.value() for sb in self.spinners])

    def value_changedcb(self, idx: int, val: int):
        if self._is_syncing:
            return
        if self.withsym and self.symmetric.isChecked():
            self._is_syncing = True
            for i, sb in enumerate(self.spinners):
                if i != idx:
                    sb.setValue(val)
            self._is_syncing = False
        self.valuesChanged.emit(self.get_values())

    def symmetry_cb(self, checked: bool):
        if checked:
            val = self.spinners[0].value()
            self.set_values(tuple([val for _ in self.spinners]))


class uiDoubleSpinBoxRowWidget(QWidget):
    """A row of double spinboxes with labels inside the input box."""

    valuesChanged: Signal = Signal(tuple)

    def __init__(self,
            prefix: tuple[str, ...] = ("inl", "crl", "z"),
            label: str = "DoubleSpinBoxes",
            above: bool=True,
            withsym: bool=True,
            parent: QWidget|None = None):
        super().__init__(parent)
        self._is_syncing: bool = False
        self.withsym: bool = withsym

        self.label: QLabel = QLabel(label)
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

        layout.setSpacing(15)
        self.spinners: list[uiPrefixDoubleSpinBox] = []
        for idx, nm in enumerate(prefix):
            spinbox = uiPrefixDoubleSpinBox(nm)
            self.spinners.append(spinbox)
            layout.addWidget(spinbox)
            _ = spinbox.valueChanged.connect(lambda val, theidx=idx: self.value_changedcb(theidx,val))
        self.label.setBuddy(self.spinners[0])

        if self.withsym:
            self.symmetric: QCheckBox = QCheckBox("Symmetric")
            _ = self.symmetric.toggled.connect(self.symmetry_cb)
            layout.addWidget(self.symmetric)

    def numbox(self):
        return len(self.spinners)

    def set_range(self, index: int, min_val: float, max_val: float, step_val: float):
        """Helper to modify ranges and step increments of spin boxes."""
        if index<0:
            for sb in self.spinners:
                sb.setRange(min_val, max_val)
                sb.setSingleStep(step_val)
        elif 0 <= index < len(self.spinners):
            sb = self.spinners[index]
            sb.setRange(min_val, max_val)
            sb.setSingleStep(step_val)

    def set_decimals(self, index: int, decimals: int):
        """Helper to modify the number of displayed decimals of spin boxes."""
        if index<0:
            for sb in self.spinners:
                sb.setDecimals(decimals)
        elif 0 <= index < len(self.spinners):
            self.spinners[index].setDecimals(decimals)

    def set_values(self, values: tuple[float, ...]):
        for sb, val in zip(self.spinners, values) :
            _ = sb.blockSignals(True)
            if self.withsym and self.symmetric.isChecked():
                sb.setValue(values[0])
            else:
                sb.setValue(val)
            _ =sb.blockSignals(False)
        self.valuesChanged.emit(self.get_values())

    def get_values(self):
        return tuple([sb.value() for sb in self.spinners])

    def value_changedcb(self, idx: int, val: float):
        if self._is_syncing:
            return
        if self.withsym and self.symmetric.isChecked():
            self._is_syncing = True
            for i, sb in enumerate(self.spinners):
                if i != idx:
                    sb.setValue(val)
            self._is_syncing = False
        self.valuesChanged.emit(self.get_values())

    def symmetry_cb(self, checked: bool):
        if checked:
            val = self.spinners[0].value()
            self.set_values(tuple([val for _ in self.spinners]))


def _decimal_places(value: Any) -> int:
    """Return the number of decimal places represented by a numeric value or string."""
    if value is None or isinstance(value, bool):
        return 0
    try:
        exponent = Decimal(str(value).strip()).as_tuple().exponent
    except (InvalidOperation, TypeError, ValueError):
        return 0
    return max(0, -exponent) if isinstance(exponent, int) else 0


class uiDynamicParamsWidget(QWidget):
    """A container widget that dynamically creates controls from a parameters specification."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._param_widgets: dict[str, tuple[str, QWidget]] = {}

    def clear(self):
        """Remove and delete all dynamically generated parameter widgets."""
        while self._layout.count() > 0:
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._param_widgets.clear()

    def set_parameters(self, params: dict[str, dict[str, Any]] | None):
        """Constructs widgets according to the parameters dictionary."""
        self.clear()
        if not params or not isinstance(params, dict):
            return

        for name, param_info in params.items():
            if not isinstance(param_info, dict):
                continue
            ptype = param_info.get("type", "text")
            label = param_info.get("label", name)
            help_text = param_info.get("help")
            default_val = param_info.get("value")
            prefix = param_info.get("prefix", "")
            if isinstance(prefix, (list, tuple)):
                prefix_tuple: tuple[str, ...] = tuple(str(p) for p in prefix) or ("",)
            else:
                prefix_tuple = (str(prefix or ""),)

            widget: QWidget | None = None

            if ptype == "option":
                widget = uiLabelledComboBox(label=label, above=True)
                values = param_info.get("values", [])
                if values:
                    widget.addItems([str(v) for v in values])
                if default_val is not None:
                    widget.setCurrentText(str(default_val))

            elif ptype == "number":
                values = param_info.get("values")
                withsym = isinstance(default_val, (list, tuple)) and len(default_val) >= 3
                widget = uiSpinBoxRowWidget(prefix=prefix_tuple, label=label, withsym=withsym, above=True)
                if values and len(values) >= 3:
                    widget.set_range(-1, int(values[0]), int(values[1]), int(values[2]))
                if default_val is not None:
                    default_vals = default_val if isinstance(default_val, (list, tuple)) else (default_val,)
                    widget.set_values(tuple(int(v) for v in default_vals))

            elif ptype == "float":
                values = param_info.get("values")
                withsym = isinstance(default_val, (list, tuple)) and len(default_val) >= 3
                widget = uiDoubleSpinBoxRowWidget(prefix=prefix_tuple, label=label, withsym=withsym, above=True)
                decimals = param_info.get("decimals")
                if decimals is not None:
                    try:
                        decimals = int(decimals)
                    except (TypeError, ValueError):
                        decimals = None
                if decimals is None:
                    hints: list[Any] = list(values) if isinstance(values, (list, tuple)) else []
                    if default_val is not None:
                        if isinstance(default_val, (list, tuple)):
                            hints.extend(default_val)
                        else:
                            hints.append(default_val)
                    decimals = max((_decimal_places(v) for v in hints), default=2)
                widget.set_decimals(-1, decimals)
                if values and len(values) >= 3:
                    widget.set_range(-1, float(values[0]), float(values[1]), float(values[2]))
                if default_val is not None:
                    default_vals = default_val if isinstance(default_val, (list, tuple)) else (default_val,)
                    widget.set_values(tuple(float(v) for v in default_vals))

            elif ptype == "text":
                widget = uiLabelledLineEdit(label=label, above=True)
                if default_val is not None:
                    widget.setText(str(default_val))

            elif ptype == "boolean":
                widget = QCheckBox(label)
                if default_val is not None:
                    widget.setChecked(bool(default_val))

            if widget is not None:
                if help_text:
                    widget.setToolTip(str(help_text))
                self._layout.addWidget(widget)
                self._param_widgets[name] = (ptype, widget)

    def get_values(self) -> dict[str, Any]:
        """Returns a dictionary containing the current values of all parameters."""
        values: dict[str, Any] = {}
        for name, (ptype, widget) in self._param_widgets.items():
            if ptype == "option":
                values[name] = widget.currentText()
            elif ptype == "number":
                vals = widget.get_values()
                if not vals:
                    values[name] = 0
                elif len(vals) == 1:
                    values[name] = vals[0]
                else:
                    values[name] = tuple(vals)
            elif ptype == "float":
                vals = widget.get_values()
                if not vals:
                    values[name] = 0.0
                elif len(vals) == 1:
                    values[name] = vals[0]
                else:
                    values[name] = tuple(vals)
            elif ptype == "text":
                values[name] = widget.text()
            elif ptype == "boolean":
                values[name] = widget.isChecked()
        return values

    def set_values(self, values: dict[str, Any]):
        """Sets the values of the parameter widgets."""
        for name, val in values.items():
            if name in self._param_widgets:
                ptype, widget = self._param_widgets[name]
                if ptype == "option":
                    widget.setCurrentText(str(val))
                elif ptype == "number":
                    if isinstance(val, (list, tuple)):
                        widget.set_values(tuple(int(v) for v in val))
                    else:
                        widget.set_values((int(val),))
                elif ptype == "float":
                    if isinstance(val, (list, tuple)):
                        widget.set_values(tuple(float(v) for v in val))
                    else:
                        widget.set_values((float(val),))
                elif ptype == "text":
                    widget.setText(str(val))
                elif ptype == "boolean":
                    widget.setChecked(bool(val))
