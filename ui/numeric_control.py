from typing import Optional, Union
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QSlider, QWidget

Number = Union[int, float]


class HybridNumericControl(QWidget):
    """Control numérico híbrido: slider + casillero compacto + scrub con Shift."""

    value_changed = Signal(object)
    value_scrubbed = Signal(object)
    editing_finished = Signal(object)
    interaction_active_changed = Signal(bool)

    def __init__(
        self,
        minimum: Number,
        maximum: Number,
        value: Number,
        *,
        is_float: bool = False,
        decimals: int = 2,
        step: Number = 1,
        fine_step: Optional[Number] = None,
        show_slider: bool = True,
        show_value_label: bool = False,
        suffix: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.is_float = bool(is_float)
        self.decimals = max(0, int(decimals))
        self.minimum = float(minimum) if self.is_float else int(minimum)
        self.maximum = float(maximum) if self.is_float else int(maximum)
        self.step = float(step) if self.is_float else max(1, int(step))
        self.fine_step = (
            float(fine_step)
            if (self.is_float and fine_step is not None)
            else (max(1, int(fine_step)) if fine_step is not None else None)
        )
        self.suffix = suffix

        self._value: Number = self._clamp(value)
        self._syncing = False
        self._potential_drag = False
        self._dragging = False
        self._press_x = 0
        self._last_x = 0
        self._accum = 0.0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.slider: Optional[QSlider] = None
        self._slider_scale = (10 ** self.decimals) if self.is_float else 1
        if show_slider:
            self.slider = QSlider(Qt.Orientation.Horizontal, self)
            self.slider.setRange(
                int(round(self.minimum * self._slider_scale)),
                int(round(self.maximum * self._slider_scale)),
            )
            self.slider.sliderPressed.connect(self._on_slider_pressed)
            self.slider.sliderReleased.connect(self._on_slider_released)
            self.slider.valueChanged.connect(self._on_slider_changed)
            layout.addWidget(self.slider, 1)

        self.input = QLineEdit(self)
        self.input.setFixedWidth(84 if self.is_float else 72)
        self.input.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.input.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.input.installEventFilter(self)
        self.input.editingFinished.connect(self._on_text_committed)
        layout.addWidget(self.input)

        self.value_label: Optional[QLabel] = None
        if show_value_label:
            self.value_label = QLabel(self)
            self.value_label.setMinimumWidth(42)
            layout.addWidget(self.value_label)

        self.set_value(self._value, emit=False)

    def _clamp(self, raw: Number) -> Number:
        if self.is_float:
            val = max(float(self.minimum), min(float(self.maximum), float(raw)))
            return round(val, self.decimals)
        return max(int(self.minimum), min(int(self.maximum), int(round(float(raw)))))

    def value(self) -> Number:
        return self._value

    def set_value(self, raw: Number, *, emit: bool = False) -> None:
        clamped = self._clamp(raw)
        changed = clamped != self._value
        self._value = clamped

        self._syncing = True
        try:
            if not self.input.hasFocus():
                txt = f"{clamped:.{self.decimals}f}" if self.is_float else str(int(clamped))
                if self.suffix:
                    txt = f"{txt}{self.suffix}"
                self.input.setText(txt)
            if self.slider is not None:
                self.slider.setValue(int(round(float(clamped) * self._slider_scale)))
            if self.value_label is not None:
                lbl = f"{clamped:.{self.decimals}f}" if self.is_float else str(int(clamped))
                self.value_label.setText(f"{lbl}{self.suffix}")
        finally:
            self._syncing = False

        if emit and changed:
            self.value_changed.emit(self._value)