"""Interruptores on/off reutilizables (ToggleSwitch y LabeledToggleSwitch) para MazKey v2."""

from typing import Optional

from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ui.themes import ThemePalette, resolve_theme


class ToggleSwitch(QWidget):
    """Interruptor deslizante on/off con animación suave y soporte de paleta."""

    toggled = Signal(bool)

    def __init__(
        self,
        checked: bool = False,
        tooltip: str = "",
        palette: Optional[ThemePalette] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inicializa el interruptor, su animación y los colores base."""
        super().__init__(parent)
        self._checked = bool(checked)
        self._thumb_progress = 1.0 if self._checked else 0.0
        self._palette = palette or resolve_theme("mazhuka_studio", "dark")

        self.setFixedSize(46, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._anim = QPropertyAnimation(self, b"thumb_progress", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        if tooltip:
            self.setToolTip(tooltip)

    def get_thumb_progress(self) -> float:
        """Devuelve la posición normalizada (0.0..1.0) del pulgar."""
        return self._thumb_progress

    def set_thumb_progress(self, value: float) -> None:
        """Actualiza la posición del pulgar y solicita repintado."""
        self._thumb_progress = max(0.0, min(1.0, float(value)))
        self.update()

    thumb_progress = Property(float, get_thumb_progress, set_thumb_progress)

    def isChecked(self) -> bool:
        """Devuelve el estado actual del interruptor."""
        return self._checked

    def setChecked(self, checked: bool, emit_signal: bool = False, animate: bool = True) -> None:
        """Establece el estado on/off y anima el desplazamiento si procede."""
        new_state = bool(checked)
        state_changed = new_state != self._checked
        self._checked = new_state
        target = 1.0 if self._checked else 0.0

        self._anim.stop()
        if animate and self.isVisible():
            self._anim.setStartValue(self._thumb_progress)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._thumb_progress = target
            self.update()

        if emit_signal and state_changed:
            self.toggled.emit(self._checked)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Aplica una paleta resuelta de ui/themes.py al interruptor."""
        self._palette = palette
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Alterna el estado al pulsar con botón izquierdo; ignora menú contextual."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked, emit_signal=True, animate=True)
            event.accept()
            return
        event.ignore()

    def keyPressEvent(self, event) -> None:
        """Permite alternar el estado con Espacio o Intro por accesibilidad."""
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.setChecked(not self._checked, emit_signal=True, animate=True)
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        """Dibuja la pista redondeada, el borde y el pulgar animado."""
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        radius = h / 2.0
        track_rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)

        off_track = QColor(self._palette.border_subtle if self._palette.variant == "dark" else self._palette.border)
        on_track = QColor(self._palette.accent)
        track_color = on_track if self._checked else off_track
        if not self.isEnabled():
            track_color.setAlpha(110)

        border_color = QColor(self._palette.accent if self._checked else self._palette.border)
        if self.hasFocus():
            border_color = QColor(self._palette.accent)

        painter.setPen(QPen(border_color, 1.2))
        painter.setBrush(track_color)
        painter.drawRoundedRect(track_rect, radius, radius)

        margin = 3.0
        diameter = h - 2.0 * margin
        travel = w - 2.0 * margin - diameter
        thumb_x = margin + travel * self._thumb_progress
        thumb_rect = QRectF(thumb_x, margin, diameter, diameter)

        thumb_color = QColor(self._palette.accent_text if self._checked else self._palette.text_primary)
        if not self.isEnabled():
            thumb_color.setAlpha(150)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(thumb_color)
        painter.drawEllipse(QPointF(thumb_rect.center()), diameter / 2.0, diameter / 2.0)
        painter.end()


class LabeledToggleSwitch(QWidget):
    """Fila compuesta con etiqueta sin borde (optionLabel) y ToggleSwitch sincronizado."""

    toggled = Signal(bool)

    def __init__(
        self,
        label: str = "",
        checked: bool = False,
        tooltip: str = "",
        label_on_right: bool = False,
        palette: Optional[ThemePalette] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Construye la fila etiqueta + interruptor con tooltip unificado."""
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.label = QLabel(label, self)
        self.label.setProperty("optionLabel", True)
        self.label.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self.switch = ToggleSwitch(checked=checked, tooltip=tooltip, palette=palette, parent=self)
        self.switch.toggled.connect(self.toggled.emit)

        if label_on_right:
            layout.addWidget(self.switch)
            layout.addWidget(self.label)
            layout.addStretch(1)
        else:
            layout.addWidget(self.label)
            layout.addStretch(1)
            layout.addWidget(self.switch)

        if tooltip:
            self.set_tooltip(tooltip)

    def set_tooltip(self, text: str) -> None:
        """Sincroniza el tooltip en etiqueta, interruptor y contenedor."""
        self.setToolTip(text)
        self.label.setToolTip(text)
        self.switch.setToolTip(text)

    def isChecked(self) -> bool:
        """Devuelve el estado actual del interruptor."""
        return self.switch.isChecked()

    def setChecked(self, checked: bool, emit_signal: bool = False, animate: bool = True) -> None:
        """Actualiza el estado del interruptor."""
        self.switch.setChecked(checked, emit_signal=emit_signal, animate=animate)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Propaga la paleta al interruptor."""
        self.switch.apply_palette(palette)