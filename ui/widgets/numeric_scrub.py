"""Control numérico híbrido reutilizable (casillero compacto + arrastre + pulsadores + slider)."""

from typing import Optional

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QWidget,
)


class _LabelScrubFilter(QObject):
    """Reenvía el arrastre horizontal sobre una etiqueta al CompactNumericLineEdit asociado."""

    def __init__(self, target: "CompactNumericLineEdit") -> None:
        super().__init__(target)
        self._target = target

    def _forward_mouse_event(self, event: QMouseEvent) -> None:
        local_pos = self._target.mapFromGlobal(event.globalPosition())
        forwarded = QMouseEvent(
            event.type(),
            local_pos,
            event.globalPosition(),
            event.button(),
            event.buttons(),
            event.modifiers(),
        )
        if event.type() == QEvent.Type.MouseButtonPress:
            self._target.mousePressEvent(forwarded)
        elif event.type() == QEvent.Type.MouseMove:
            self._target.mouseMoveEvent(forwarded)
        elif event.type() == QEvent.Type.MouseButtonRelease:
            self._target.mouseReleaseEvent(forwarded)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton:
                self._forward_mouse_event(event)
                return True
        elif etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
            if self._target.is_scrubbing():
                self._forward_mouse_event(event)
                return True
        elif etype == QEvent.Type.MouseButtonRelease and isinstance(event, QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton and self._target.is_scrubbing():
                self._forward_mouse_event(event)
                return True
        return super().eventFilter(watched, event)


class CompactNumericLineEdit(QLineEdit):
    """Campo numérico compacto sin menú contextual y con arrastre horizontal (+ Shift)."""

    scrub_started = Signal()
    scrub_finished = Signal()
    value_committed = Signal(float)

    def __init__(
        self,
        minimum: float = 0.0,
        maximum: float = 100.0,
        step: float = 1.0,
        decimals: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Configura límites, paso, decimales y política sin menú contextual."""
        super().__init__(parent)
        self._min = float(minimum)
        self._max = float(maximum)
        self._step = max(0.0001, float(step))
        self._decimals = max(0, int(decimals))

        self._dragging = False
        self._moved = False
        self._drag_start_x = 0.0
        self._drag_start_val = 0.0
        self._current_val = self._clamp(self._min)

        self.setFixedWidth(64 if self._decimals == 0 else 72)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setProperty("scrubbing", False)
        self.set_value(self._current_val, emit_signal=False)

        self.editingFinished.connect(self._on_editing_finished)

    def is_scrubbing(self) -> bool:
        """Indica si hay un arrastre de scrub activo."""
        return self._dragging

    def _clamp(self, val: float) -> float:
        """Limita el valor al rango [minimum, maximum] y redondea según decimales."""
        clamped = max(self._min, min(self._max, float(val)))
        if self._decimals == 0:
            return float(round(clamped))
        return round(clamped, self._decimals)

    def _format_value(self, val: float) -> str:
        """Formatea el número para mostrarlo en el casillero."""
        if self._decimals == 0:
            return str(int(round(val)))
        return f"{val:.{self._decimals}f}"

    def value(self) -> float:
        """Devuelve el valor numérico actual validado."""
        return self._current_val

    def set_value(self, val: float, emit_signal: bool = True) -> None:
        """Actualiza el valor interno y el texto visible sin reabrir el menú."""
        new_val = self._clamp(val)
        changed = abs(new_val - self._current_val) > 1e-9
        self._current_val = new_val
        self.setText(self._format_value(new_val))
        if emit_signal and changed:
            self.value_committed.emit(self._current_val)

    def set_range(self, minimum: float, maximum: float, step: Optional[float] = None) -> None:
        """Actualiza el rango permitido y opcionalmente el incremento base."""
        self._min = float(minimum)
        self._max = float(maximum)
        if step is not None and step > 0:
            self._step = float(step)
        self.set_value(self._current_val, emit_signal=False)

    def _on_editing_finished(self) -> None:
        """Parsea el texto escrito por el usuario y normaliza si hay entrada inválida."""
        raw = self.text().strip().replace(",", ".")
        try:
            parsed = float(raw)
        except ValueError:
            parsed = self._current_val
        self.set_value(parsed, emit_signal=True)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Inicia arrastre numérico con botón izquierdo; bloquea menús contextuales."""
        if event.button() == Qt.MouseButton.LeftButton:
            pos: QPointF = event.position()
            self._dragging = True
            self._moved = False
            self._drag_start_x = pos.x()
            self._drag_start_val = self._current_val
            self.setProperty("scrubbing", True)
            refresh_widget_style(self)
            self.scrub_started.emit()
            event.accept()
            return
        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Ajusta el valor en función del desplazamiento horizontal (Shift = precisión fina)."""
        if not self._dragging:
            super().mouseMoveEvent(event)
            return

        delta_x = event.position().x() - self._drag_start_x
        if abs(delta_x) >= 3.0:
            self._moved = True

        fine_factor = 0.1 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 1.0
        px_per_step = 8.0
        steps = delta_x / px_per_step
        new_val = self._drag_start_val + steps * self._step * fine_factor
        self.set_value(new_val, emit_signal=True)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Finaliza el arrastre; si fue clic simple sin mover, habilita edición directa."""
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            was_moved = self._moved
            self._dragging = False
            self._moved = False
            self.setProperty("scrubbing", False)
            refresh_widget_style(self)
            self.scrub_finished.emit()
            if not was_moved:
                self.setFocus(Qt.FocusReason.MouseFocusReason)
                self.selectAll()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def refresh_widget_style(widget: QWidget) -> None:
    """Reaplica el estilo QSS tras cambiar propiedades dinámicas."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class NumericScrubControl(QWidget):
    """Control compuesto: pulsadores con hit-box amplia, casillero compacto y slider opcional."""

    value_changed = Signal(float)
    scrub_state_changed = Signal(bool)

    def __init__(
        self,
        minimum: float = 0.0,
        maximum: float = 100.0,
        step: float = 1.0,
        decimals: int = 0,
        with_slider: bool = False,
        tooltip: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        """Construye el control híbrido y conecta sincronización bidireccional."""
        super().__init__(parent)
        self._decimals = max(0, int(decimals))
        self._scale = 10 ** self._decimals if self._decimals > 0 else 1
        self._syncing = False

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setProperty("scrubbing", False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.btn_dec = QPushButton("−", self)
        self.btn_dec.setFixedSize(26, 26)
        self.btn_dec.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.btn_dec.setAutoRepeat(True)
        self.btn_dec.setAutoRepeatDelay(300)
        self.btn_dec.setAutoRepeatInterval(75)

        self.input_box = CompactNumericLineEdit(
            minimum=minimum,
            maximum=maximum,
            step=step,
            decimals=self._decimals,
            parent=self,
        )
        self._label_filter = _LabelScrubFilter(self.input_box)

        self.btn_inc = QPushButton("+", self)
        self.btn_inc.setFixedSize(26, 26)
        self.btn_inc.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.btn_inc.setAutoRepeat(True)
        self.btn_inc.setAutoRepeatDelay(300)
        self.btn_inc.setAutoRepeatInterval(75)

        layout.addWidget(self.btn_dec)
        layout.addWidget(self.input_box)
        layout.addWidget(self.btn_inc)

        self.slider: Optional[QSlider] = None
        if with_slider:
            self.slider = QSlider(Qt.Orientation.Horizontal, self)
            self.slider.setMinimumWidth(96)
            self.slider.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self._configure_slider_range(minimum, maximum)
            layout.addWidget(self.slider, stretch=1)
            self.slider.valueChanged.connect(self._on_slider_changed)

        self.btn_dec.clicked.connect(self._step_down)
        self.btn_inc.clicked.connect(self._step_up)
        self.input_box.value_committed.connect(self._on_input_changed)
        self.input_box.scrub_started.connect(self._on_scrub_started)
        self.input_box.scrub_finished.connect(self._on_scrub_finished)

        if tooltip:
            self.set_tooltip(tooltip)

    def attach_scrub_label(self, label: QLabel) -> None:
        """Vincula una etiqueta del grid para hacer scrub horizontal y mostrar señal visual."""
        label.setProperty("scrub_target", True)
        label.setCursor(Qt.CursorShape.SizeHorCursor)
        label.setToolTip(
            label.toolTip() or "Arrastra en horizontal para ajustar (Shift = fino)"
        )
        label.installEventFilter(self._label_filter)
        refresh_widget_style(label)

    def _on_scrub_started(self) -> None:
        self.setProperty("scrubbing", True)
        refresh_widget_style(self)
        self.scrub_state_changed.emit(True)

    def _on_scrub_finished(self) -> None:
        self.setProperty("scrubbing", False)
        refresh_widget_style(self)
        self.scrub_state_changed.emit(False)

    def _configure_slider_range(self, minimum: float, maximum: float) -> None:
        """Adapta el rango entero del QSlider a la escala decimal configurada."""
        if self.slider is None:
            return
        self.slider.setRange(
            int(round(minimum * self._scale)),
            int(round(maximum * self._scale)),
        )

    def set_tooltip(self, text: str) -> None:
        """Aplica el mismo tooltip a todos los subcontroles para evitar huecos de ayuda."""
        self.setToolTip(text)
        self.btn_dec.setToolTip(text)
        self.input_box.setToolTip(text)
        self.btn_inc.setToolTip(text)
        if self.slider is not None:
            self.slider.setToolTip(text)

    def value(self) -> float:
        """Devuelve el valor actual del control."""
        return self.input_box.value()

    def set_value(self, val: float) -> None:
        """Sincroniza casillero y slider sin disparar bucles."""
        if self._syncing:
            return
        self._syncing = True
        try:
            self.input_box.set_value(val, emit_signal=False)
            if self.slider is not None:
                self.slider.setValue(int(round(self.input_box.value() * self._scale)))
        finally:
            self._syncing = False

    def _step_down(self) -> None:
        """Decrementa el valor un paso base."""
        self._on_input_changed(self.input_box.value() - self.input_box._step)

    def _step_up(self) -> None:
        """Incrementa el valor un paso base."""
        self._on_input_changed(self.input_box.value() + self.input_box._step)

    def _on_input_changed(self, val: float) -> None:
        """Propaga cambios desde el casillero hacia el slider y el exterior."""
        if self._syncing:
            return
        self._syncing = True
        try:
            self.input_box.set_value(val, emit_signal=False)
            current = self.input_box.value()
            if self.slider is not None:
                self.slider.setValue(int(round(current * self._scale)))
            self.value_changed.emit(current)
        finally:
            self._syncing = False

    def _on_slider_changed(self, raw_val: int) -> None:
        """Propaga cambios desde el slider hacia el casillero y el exterior."""
        if self._syncing:
            return
        self._syncing = True
        try:
            scaled = raw_val / self._scale
            self.input_box.set_value(scaled, emit_signal=False)
            self.value_changed.emit(self.input_box.value())
        finally:
            self._syncing = False