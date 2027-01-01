"""Ventana de configuración de MazKey v2 (sin marco, temas, traducciones y previsualización)."""

import sys
import math
import os
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSignalBlocker, Qt, QUrl, Signal, QSize
from PySide6.QtGui import QColor, QDesktopServices, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QGuiApplication, QPolygonF, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from config_manager import ConfigManager

try:
    from config_manager import COLOR_PRESETS, STYLE_PRESETS
except ImportError:
    COLOR_PRESETS = {
        "Mazhuka": {
            "normal_primary": [64, 64, 64, 240],
            "normal_secondary": [33, 33, 33, 245],
            "modifier_primary": [30, 58, 138, 255],
            "modifier_secondary": [23, 37, 84, 255],
            "border_color": [68, 68, 68, 255],
            "modifier_border_color": [96, 165, 250, 255],
            "text_color": [249, 216, 1, 255],
        }
    }
    STYLE_PRESETS = {}

from event_model import VisualEvent
from i18n_manager import I18nManager
from key_renderer import KeyRenderer, rgba_to_qcolor

try:
    from version import APP_VERSION, APP_VERSION_SHORT
except ImportError:
    APP_VERSION = "2.0.0-alfa"
    APP_VERSION_SHORT = "2.0.0"

try:
    from ui.themes import (
        THEME_PRESETS,
        build_settings_qss,
        resolve_theme,
    )
except ImportError:
    THEME_PRESETS = {
        "mazhuka_studio": None,
        "studio_slate": None,
        "oled_pitch": None,
        "high_contrast": None,
    }
    build_settings_qss = None
    resolve_theme = None

WINDOW_THEME_LABELS = {
    "mazhuka_studio": "Mazhuka Studio",
    "studio_slate": "Studio Slate",
    "oled_pitch": "OLED Pitch",
    "high_contrast": "High Contrast",
}

try:
    from ui.widgets.numeric_scrub import NumericScrubControl, refresh_widget_style
except ImportError:
    NumericScrubControl = None

    def refresh_widget_style(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

try:
    from ui.widgets.accordion import AccordionGroup, AccordionSection
except ImportError:
    AccordionGroup = None
    AccordionSection = None

try:
    from ui.widgets.toggle_switch import LabeledToggleSwitch, ToggleSwitch
except ImportError:
    ToggleSwitch = None
    LabeledToggleSwitch = None

try:
    from render.key_presets import resolve_key_preset
except ImportError:
    resolve_key_preset = None

from render.color_combos import COLOR_PRESETS, _rgba_to_hex_rgb, _hex_rgb_to_rgba

try:
    from ui.widgets.key_style_strip import KeyStyleStripWidget
except ImportError:
    KeyStyleStripWidget = None

DISCORD_INVITE_URL = "https://discord.gg/KaQ8VeV4zz"
GITHUB_WEB_URL = "https://mazhuka3d.github.io/mazkey/"
YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@Mazkey-oficial"


def _detect_system_dark() -> bool:
    """Detecta si el sistema operativo está configurado en modo oscuro."""
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return int(val) == 0
        except Exception:
            return True
    return True


def _ensure_spin_arrow_svgs(color_hex: str) -> tuple[str, str]:
    """Crea (o actualiza) dos SVG limpios de flecha arriba/abajo para QSpinBox."""
    import os
    import tempfile

    safe_col = color_hex.replace("#", "").strip() or "EAEAEA"
    tmp_dir = tempfile.gettempdir()
    up_path = os.path.join(tmp_dir, f"mazkey_spin_up_{safe_col}.svg")
    down_path = os.path.join(tmp_dir, f"mazkey_spin_down_{safe_col}.svg")

    if not os.path.exists(up_path):
        with open(up_path, "w", encoding="utf-8") as f:
            f.write(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                f'<polygon points="5,2 9,8 1,8" fill="{color_hex}"/></svg>'
            )
    if not os.path.exists(down_path):
        with open(down_path, "w", encoding="utf-8") as f:
            f.write(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                f'<polygon points="1,2 9,2 5,8" fill="{color_hex}"/></svg>'
            )

    return up_path.replace("\\", "/"), down_path.replace("\\", "/")

def _load_tinted_svg_icon(svg_path: str, color_hex: str, size: int = 18) -> QIcon:
    """Carga un SVG y lo tiñe al color especificado para adaptarse al tema activo."""
    if not os.path.exists(svg_path):
        return QIcon()
    base_icon = QIcon(svg_path)
    pixmap = base_icon.pixmap(QSize(size, size))
    if pixmap.isNull():
        return QIcon()
    tinted = QPixmap(pixmap.size())
    tinted.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tinted)
    try:
        painter.drawPixmap(0, 0, pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(tinted.rect(), QColor(color_hex))
    finally:
        painter.end()
    return QIcon(tinted)

# ---------------- Controles numéricos con arrastre ----------------
class ScrubSpinBox(QSpinBox):
    """Permite arrastrar en cualquier punto del cuadro (Shift = precisión fina) y editar al clic simple."""

    value_scrubbed = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None, fine_step: int = 1):
        """Inicializa el spinbox numérico con soporte de arrastre horizontal."""
        super().__init__(parent)
        self.fine_step = max(1, fine_step)
        self._potential_drag = False
        self._dragging = False
        self._press_x = 0
        self._last_x = 0
        self._accum = 0.0
        self.setProperty("scrubbing", False)
        if self.lineEdit():
            self.lineEdit().setCursor(Qt.CursorShape.SizeHorCursor)
            self.lineEdit().installEventFilter(self)
        self._saved_keep_indicator: Optional[bool] = None


    def mouseMoveEvent(self, event) -> None:
        if self.lineEdit() and self.lineEdit().geometry().contains(event.position().toPoint()):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.unsetCursor()
        super().leaveEvent(event)

    def eventFilter(self, obj, event) -> bool:
        """Intercepta eventos del editor interno para distinguir clic de arrastre."""
        if obj is self.lineEdit():
            et = event.type()
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._handle_press(int(event.globalPosition().x()))
                return True
            if et == QEvent.Type.MouseMove and (event.buttons() & Qt.MouseButton.LeftButton):
                if self._handle_move(int(event.globalPosition().x()), event.modifiers()):
                    return True
            if et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                was_dragging = self._dragging
                self._handle_release()
                if not was_dragging and self.lineEdit():
                    self.lineEdit().setFocus()
                    self.lineEdit().selectAll()
                return True
        return super().eventFilter(obj, event)

    def _set_scrubbing_active(self, active: bool) -> None:
        if bool(self.property("scrubbing")) != active:
            self.setProperty("scrubbing", active)
            refresh_widget_style(self)

    def _handle_press(self, gx: int) -> None:
        """Registra la posición inicial de un posible arrastre."""
        self._potential_drag = True
        self._dragging = False
        self._press_x = gx
        self._last_x = gx
        self._accum = 0.0

    def _handle_move(self, gx: int, modifiers: Qt.KeyboardModifier) -> bool:
        """Actualiza el valor proporcionalmente al desplazamiento horizontal."""
        if not self._potential_drag:
            return False
        if not self._dragging and abs(gx - self._press_x) >= 4:
            self._dragging = True
            self._last_x = gx
            self._set_scrubbing_active(True)
        if not self._dragging:
            return True

        dx = gx - self._last_x
        self._last_x = gx
        shift_held = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        px_per_unit = 16.0 if shift_held else 5.0
        self._accum += dx / px_per_unit

        steps = int(self._accum)
        if steps != 0:
            self._accum -= steps
            unit = self.fine_step if shift_held else self.singleStep()
            new_val = max(self.minimum(), min(self.maximum(), self.value() + steps * unit))
            if new_val != self.value():
                self.setValue(new_val)
                self.value_scrubbed.emit(new_val)
        return True

    def _handle_release(self) -> None:
        """Limpia el estado de arrastre al soltar el botón."""
        self._potential_drag = False
        self._dragging = False
        self._accum = 0.0
        self._set_scrubbing_active(False)


class ScrubDoubleSpinBox(QDoubleSpinBox):
    """Permite arrastrar en cualquier punto del cuadro (Shift = precisión fina) y editar al clic simple."""

    value_scrubbed = Signal(float)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        normal_delta_per_px: float = 0.025,
        fine_delta_per_px: float = 0.0025,
    ):
        """Inicializa el spinbox decimal con tasas de arrastre normal y fina."""
        super().__init__(parent)
        self.normal_delta_per_px = normal_delta_per_px
        self.fine_delta_per_px = fine_delta_per_px
        self._potential_drag = False
        self._dragging = False
        self._press_x = 0
        self._last_x = 0
        self.setProperty("scrubbing", False)
        if self.lineEdit():
            self.lineEdit().setCursor(Qt.CursorShape.SizeHorCursor)
            self.lineEdit().installEventFilter(self)

    def mouseMoveEvent(self, event) -> None:
        if self.lineEdit() and self.lineEdit().geometry().contains(event.position().toPoint()):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.unsetCursor()
        super().leaveEvent(event)

    def eventFilter(self, obj, event) -> bool:
        """Intercepta eventos del editor interno para distinguir clic de arrastre."""
        if obj is self.lineEdit():
            et = event.type()
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._handle_press(int(event.globalPosition().x()))
                return True
            if et == QEvent.Type.MouseMove and (event.buttons() & Qt.MouseButton.LeftButton):
                if self._handle_move(int(event.globalPosition().x()), event.modifiers()):
                    return True
            if et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                was_dragging = self._dragging
                self._handle_release()
                if not was_dragging and self.lineEdit():
                    self.lineEdit().setFocus()
                    self.lineEdit().selectAll()
                return True
        return super().eventFilter(obj, event)

    def _set_scrubbing_active(self, active: bool) -> None:
        if bool(self.property("scrubbing")) != active:
            self.setProperty("scrubbing", active)
            refresh_widget_style(self)

    def _handle_press(self, gx: int) -> None:
        """Registra la posición inicial del arrastre decimal."""
        self._potential_drag = True
        self._dragging = False
        self._press_x = gx
        self._last_x = gx

    def _handle_move(self, gx: int, modifiers: Qt.KeyboardModifier) -> bool:
        """Ajusta el valor decimal según el desplazamiento horizontal y Shift."""
        if not self._potential_drag:
            return False
        if not self._dragging and abs(gx - self._press_x) >= 4:
            self._dragging = True
            self._last_x = gx
            self._set_scrubbing_active(True)
        if not self._dragging:
            return True

        dx = gx - self._last_x
        self._last_x = gx
        shift_held = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        rate = self.fine_delta_per_px if shift_held else self.normal_delta_per_px
        new_val = max(self.minimum(), min(self.maximum(), self.value() + dx * rate))
        new_val = round(new_val, self.decimals())
        if new_val != self.value():
            self.setValue(new_val)
            self.value_scrubbed.emit(new_val)
        return True

    def _handle_release(self) -> None:
        """Finaliza el estado de arrastre decimal."""
        self._potential_drag = False
        self._dragging = False
        self._set_scrubbing_active(False)


# ---------------- Captura de atajos y controles gráficos ----------------
class ShortcutCaptureEdit(QLineEdit):
    """Captura combinaciones de teclas o una tecla individual con feedback visual de foco."""

    shortcut_captured = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None, i18n: Optional[I18nManager] = None):
        """Configura el campo de captura de atajos."""
        super().__init__(parent)
        self._i18n = i18n
        self._saved_shortcut: str = ""
        self._dark_theme: bool = True
        self.setFont(QFont("Segoe UI", 10.5))
        self.setReadOnly(True)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.refresh_texts()
        self._apply_focus_style(False)

    def _idle_placeholder(self) -> str:
        if self._i18n is not None:
            return self._i18n.t(
                "general.shortcut_placeholder",
                default="Haz clic aquí para asignar atajo...",
            )
        return "Haz clic aquí para asignar atajo..."

    def _listening_placeholder(self) -> str:
        if self._i18n is not None:
            return self._i18n.t(
                "general.shortcut_listening",
                default="Pulsa una tecla o combinación...",
            )
        return "Pulsa una tecla o combinación..."

    def refresh_texts(self) -> None:
        if self.hasFocus():
            self.setPlaceholderText(self._listening_placeholder())
        else:
            self.setPlaceholderText(self._idle_placeholder())

    def setText(self, text: str) -> None:
        self._saved_shortcut = text
        super().setText(text)

    def set_panel_theme(self, dark: bool) -> None:
        self._dark_theme = dark
        self._apply_focus_style(self.hasFocus())

    def _apply_focus_style(self, focused: bool) -> None:
        if self._dark_theme:
            fg = "#F8FAFC"
            bg = "#1E293B" if focused else "#0F172A"
            border = "2px solid #3B82F6" if focused else "1px solid rgba(255, 255, 255, 45)"
        else:
            fg = "#0F172A"
            bg = "#EFF6FF" if focused else "#FFFFFF"
            border = "2px solid #2563EB" if focused else "1px solid rgba(15, 23, 42, 42)"

        self.setStyleSheet(
            f"QLineEdit {{ color: {fg}; background-color: {bg}; border: {border}; font-size: 10.5pt; "
            f"border-radius: 6px; padding: 5px 8px; font-weight: {'700' if focused else '600'}; }}"
        )

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self._apply_focus_style(True)
        super().setText("")
        self.setPlaceholderText(self._listening_placeholder())

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._apply_focus_style(False)
        super().setText(self._saved_shortcut)
        self.setPlaceholderText(self._idle_placeholder())

    def _format_key_name(self, key: int, text: str) -> str:
        key_val = int(key)
        f1_val = int(Qt.Key.Key_F1)
        f24_val = int(Qt.Key.Key_F24)

        if f1_val <= key_val <= f24_val:
            return f"F{key_val - f1_val + 1}"

        special_map = {
            int(Qt.Key.Key_Escape): "Esc",
            int(Qt.Key.Key_Tab): "Tab",
            int(Qt.Key.Key_Return): "Enter",
            int(Qt.Key.Key_Enter): "Enter",
            int(Qt.Key.Key_Space): "Space",
            int(Qt.Key.Key_Backspace): "Backspace",
            int(Qt.Key.Key_Delete): "Delete",
            int(Qt.Key.Key_Insert): "Insert",
            int(Qt.Key.Key_Home): "Home",
            int(Qt.Key.Key_End): "End",
            int(Qt.Key.Key_PageUp): "PageUp",
            int(Qt.Key.Key_PageDown): "PageDown",
            int(Qt.Key.Key_Up): "Up",
            int(Qt.Key.Key_Down): "Down",
            int(Qt.Key.Key_Left): "Left",
            int(Qt.Key.Key_Right): "Right",
            int(Qt.Key.Key_Pause): "Pause",
            int(Qt.Key.Key_Print): "PrintScreen",
        }
        if key_val in special_map:
            return special_map[key_val]

        clean = (text or "").strip().upper()
        if clean and clean.isprintable():
            return clean

        try:
            qt_key = Qt.Key(key_val)
            return qt_key.name.replace("Key_", "") if hasattr(qt_key, "name") else ""
        except ValueError:
            return ""

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_AltGr,
            Qt.Key.Key_Meta,
            Qt.Key.Key_Super_L,
            Qt.Key.Key_Super_R,
        ):
            event.accept()
            return

        parts: List[str] = []
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.KeyboardModifier.MetaModifier:
            parts.append("Win")

        main_key = self._format_key_name(key, event.text())
        if main_key:
            parts.append(main_key)

        if parts:
            combo = "+".join(parts)
            self.setText(combo)
            self.shortcut_captured.emit(combo)
            self.clearFocus()

        event.accept()


class GradientDirectionButton(QPushButton):
    """Botón de dirección de gradiente con degradado real y acento corporativo."""

    def __init__(self, mode: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.mode = mode  # "horizontal" | "vertical" | "diagonal"
        self._inverted: bool = False
        self._accent_hex: str = "#F9D801"
        self._dark: bool = True
        self.setCheckable(True)
        self.setFixedSize(48, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_gradient_state(
        self,
        inverted: bool,
        accent_hex: Optional[str] = None,
        dark: Optional[bool] = None,
    ) -> None:
        self._inverted = bool(inverted)
        if accent_hex:
            self._accent_hex = accent_hex
        if dark is not None:
            self._dark = bool(dark)
        self.update()

    def _endpoints(self, rect: QRectF) -> tuple[QPointF, QPointF]:
        if self.mode == "vertical":
            start = QPointF(rect.center().x(), rect.top())
            end = QPointF(rect.center().x(), rect.bottom())
        elif self.mode == "diagonal":
            start = rect.topLeft()
            end = rect.bottomRight()
        else:  # "horizontal"
            start = QPointF(rect.left(), rect.center().y())
            end = QPointF(rect.right(), rect.center().y())

        if self._inverted:
            return end, start
        return start, end

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
            start, end = self._endpoints(rect)

            grad = QLinearGradient(start, end)
            base_col = QColor(self._accent_hex)
            if not base_col.isValid():
                base_col = QColor("#F9D801")
            c_start = QColor(base_col)
            c_start.setAlpha(235 if self.isChecked() else 145)
            c_end = QColor(15, 23, 42, 220) if self._dark else QColor(226, 232, 240, 230)
            grad.setColorAt(0.0, c_start)
            grad.setColorAt(1.0, c_end)

            painter.setBrush(grad)
            border_col = QColor(base_col) if self.isChecked() else QColor(148, 163, 184, 130)
            painter.setPen(QPen(border_col, 1.8 if self.isChecked() else 1.0))
            painter.drawRoundedRect(rect, 6.0, 6.0)
        finally:
            painter.end()


class ColorButton(QPushButton):
    """Casillero de color que muestra #RRGGBB preservando el canal alfa internamente."""

    color_changed = Signal(list)

    def __init__(self, rgba: List[int], parent: Optional[QWidget] = None, opaque_dialog: bool = True):
        super().__init__(parent)
        self._rgba = list(rgba[:4]) if len(rgba) >= 4 else [255, 255, 255, 255]
        self._opaque_dialog = opaque_dialog
        self._panel_dark = True
        self.setMinimumHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._pick_color)

    def rgba(self) -> List[int]:
        return list(self._rgba)

    def set_rgba(self, rgba: List[int]) -> None:
        self._rgba = list(rgba[:4]) if len(rgba) >= 4 else [255, 255, 255, 255]
        self.update()

    def set_panel_theme(self, dark: bool) -> None:
        self._panel_dark = dark
        self.update()

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            r, g, b, a = self._rgba
            rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)

            base_panel = QColor(30, 41, 59, 255) if self._panel_dark else QColor(241, 245, 249, 255)
            path = QPainterPath()
            path.addRoundedRect(rect, 7.0, 7.0)

            painter.fillPath(path, base_panel)
            painter.fillPath(path, QColor(r, g, b, a))

            border_col = QColor(148, 163, 184, 210) if self.isEnabled() else QColor(100, 116, 139, 110)
            painter.setPen(QPen(border_col, 1.4))
            painter.drawPath(path)

            alpha_f = max(0.0, min(1.0, a / 255.0))
            bg_ref = 30.0 if self._panel_dark else 241.0
            eff_r = r * alpha_f + bg_ref * (1.0 - alpha_f)
            eff_g = g * alpha_f + bg_ref * (1.0 - alpha_f)
            eff_b = b * alpha_f + bg_ref * (1.0 - alpha_f)
            luminance = 0.299 * eff_r + 0.587 * eff_g + 0.114 * eff_b

            fg = QColor("#0F172A") if luminance > 145.0 else QColor("#F8FAFC")
            halo = QColor(255, 255, 255, 190) if fg.red() < 50 else QColor(15, 23, 42, 190)

            label = _rgba_to_hex_rgb(self._rgba)
            f = QFont("Segoe UI", 10, QFont.Weight.Bold)
            painter.setFont(f)

            painter.setPen(halo)
            painter.drawText(rect.adjusted(1.0, 1.0, 1.0, 1.0), Qt.AlignmentFlag.AlignCenter, label)
            painter.setPen(fg)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        finally:
            painter.end()

    def _pick_color(self) -> None:
        initial = rgba_to_qcolor(self._rgba)
        dlg = QColorDialog(initial, self)
        dlg.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel, True)
        if self._opaque_dialog:
            dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            dlg.setStyleSheet(
                "QColorDialog, QWidget { background-color: #1E293B; color: #F8FAFC; font-size: 11pt; }"
                "QPushButton { background-color: #334155; color: #F8FAFC; border: 1px solid #64748B; "
                "border-radius: 6px; padding: 5px 12px; }"
                "QSpinBox, QLineEdit { background-color: #0F172A; color: #F8FAFC; border: 1px solid #475569; }"
            )
        if dlg.exec() == QColorDialog.DialogCode.Accepted:
            c = dlg.currentColor()
            self._rgba = [c.red(), c.green(), c.blue(), c.alpha()]
            self.update()
            self.color_changed.emit(list(self._rgba))


class PositionPickerOverlay(QWidget):
    """Recuadro semitransparente arrastrable alineado exactamente con la tecla del overlay."""

    position_committed = Signal(int, int)
    position_preview = Signal(int, int)
    cancelled = Signal()

    def __init__(
        self,
        slot_rect: QRect,
        mon_rect: QRect,
        rel_x: int,
        rel_y: int,
        hint_text: str = "Arrastra y suelta (Esc = cancelar)",
    ):
        super().__init__()
        self._drag_offset: Optional[QPoint] = None
        self._mon_rect = mon_rect
        self._base_rel_x = int(rel_x)
        self._base_rel_y = int(rel_y)
        self._base_top_left = QPoint(slot_rect.x(), slot_rect.y())
        self._hint_text = hint_text

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setGeometry(slot_rect)

    def _current_rel_coords(self) -> tuple[int, int]:
        dx = self.x() - self._base_top_left.x()
        dy = self.y() - self._base_top_left.y()
        return self._base_rel_x + dx, self._base_rel_y + dy

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRect(1, 1, self.width() - 2, self.height() - 2)
        painter.setBrush(QColor(37, 99, 235, 130))
        painter.setPen(QPen(QColor(191, 219, 254, 245), 2, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(rect, 8, 8)

        rx, ry = self._current_rel_coords()
        painter.setPen(QColor(255, 255, 255, 250))
        font_pt = 8 if self.width() < 150 or self.height() < 75 else 9
        painter.setFont(QFont("Segoe UI", font_pt, QFont.Weight.Bold))
        painter.drawText(
            rect,
            Qt.AlignmentFlag.AlignCenter,
            f"{self._hint_text}\nX: {rx}  |  Y: {ry}",
        )

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self._drag_offset is not None:
                self.releaseMouse()
                self._drag_offset = None
            event.accept()
            self.hide()
            self.cancelled.emit()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.grabMouse()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            new_top_left = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_top_left)
            rx, ry = self._current_rel_coords()
            self.position_preview.emit(rx, ry)
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self.releaseMouse()
            self._drag_offset = None
            rx, ry = self._current_rel_coords()
            self.position_committed.emit(rx, ry)
            self.hide()


class TabNavButton(QPushButton):
    """Botón vertical de pestaña con icono grande arriba y etiqueta debajo."""

    def __init__(self, icon: str, text: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(84)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 6)
        lay.setSpacing(2)

        self.icon_lbl = QLabel(icon)
        self.icon_lbl.setFont(QFont("Segoe UI Symbol", 18))
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.text_lbl = QLabel(text)
        self.text_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        self.text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        lay.addWidget(self.icon_lbl)
        lay.addWidget(self.text_lbl)

    def set_label_text(self, text: str) -> None:
        self.text_lbl.setText(text)

    def apply_tab_theme(self, fg: str, muted: str, sel_bg: str, hover_bg: str, sel_fg: str = "#FFFFFF") -> None:
        icon_f = QFont("Segoe UI Symbol", 18)
        checked = self.isChecked()
        txt_f = QFont("Segoe UI", 11, QFont.Weight.Bold if checked else QFont.Weight.DemiBold)
        self.icon_lbl.setFont(icon_f)
        self.text_lbl.setFont(txt_f)

        icon_color = sel_fg if checked else fg
        txt_color = sel_fg if checked else muted
        txt_weight = 700 if checked else 600

        self.icon_lbl.setStyleSheet(
            f"background: transparent; border: none; color: {icon_color}; font-size: 18pt;"
        )
        self.text_lbl.setStyleSheet(
            f"background: transparent; border: none; color: {txt_color}; font-size: 11pt; font-weight: {txt_weight};"
        )
        self.setStyleSheet(
            f"TabNavButton {{ background: transparent; border: none; border-radius: 9px; color: {muted}; font-size: 11pt; }}"
            f"TabNavButton:hover:!checked {{ background-color: {hover_bg}; color: {fg}; }}"
            f"TabNavButton:checked {{ background-color: {sel_bg}; color: {sel_fg}; }}"
        )


class MazKeyLogoWidget(QWidget):
    """Logotipo fijo con tecla 'M' en estilo Master Key usando la combinación de color 'Mazhuka'."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(112, 112)

        pal = COLOR_PRESETS.get("Mazhuka") or next(iter(COLOR_PRESETS.values()), {})
        kb_cfg = {
            "key_style": "master_key",
            "text": {
                "font_size": 34,
                "variant": "contracted",
                "color": pal.get("text_color", [249, 216, 1, 255]),
            },
            "layout": {
                "show_icons": False,
                "repeat_count": False,
            },
            "colors": {
                "highlight_modifiers": False,
                "gradient_enabled": True,
                "normal_primary": pal.get("normal_primary", [64, 64, 64, 240]),
                "normal_secondary": pal.get("normal_secondary", [33, 33, 33, 245]),
            },
            "border": {
                "enabled": True,
                "width": 2.0,
                "radius": 14.0,
                "color": pal.get("border_color", [68, 68, 68, 255]),
            },
            "background": {
                "enabled": False,
            },
        }
        self._renderer = KeyRenderer({"keyboard": kb_cfg})
        self._event = VisualEvent(
            kind="key",
            label_full="M",
            label_contracted="M",
            icon="",
            modifiers=[],
            is_modifier_only=False,
        )

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = QRectF(4.0, 4.0, self.width() - 8.0, self.height() - 8.0)
        self._renderer.paint(painter, rect, self._event)


# ---------------- Ventana principal de configuración ----------------
class MouseIndicatorPreview(QWidget):
    """Vista previa en vivo del layout de ratón, botones, rueda y arrastre."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(175, 165)
        self.setMaximumHeight(205)
        self._shape: str = "circle"
        self._variant: str = "none"
        self._ring_color = QColor(56, 189, 248, 220)
        self._colors: Dict[str, QColor] = {
            "left": QColor(239, 68, 68, 245),
            "middle": QColor(249, 115, 22, 245),
            "right": QColor(14, 165, 233, 245),
            "wheel": QColor(132, 204, 22, 245),
            "drag": QColor(244, 114, 182, 245),
        }

    def set_state(
        self,
        *,
        shape: Optional[str] = None,
        variant: Optional[str] = None,
        ring_color: Optional[QColor] = None,
        colors: Optional[Dict[str, QColor]] = None,
    ) -> None:
        if shape:
            self._shape = shape
        if variant:
            self._variant = variant
        if ring_color is not None:
            self._ring_color = QColor(ring_color)
        if colors:
            for k, v in colors.items():
                self._colors[k] = QColor(v)
        self.update()

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = QRectF(self.rect()).adjusted(6, 6, -6, -6)
            painter.setPen(QPen(QColor(148, 163, 184, 110), 1.0))
            painter.setBrush(QColor(15, 23, 42, 48))
            painter.drawRoundedRect(rect, 9, 9)

            center = rect.center()
            radius = min(rect.width(), rect.height()) * 0.27

            try:
                from render.mouse_layouts import build_shape_path, compute_drag_ring_indicator
                path = build_shape_path(center, radius, shape=self._shape)
            except Exception:
                path = QPainterPath()
                path.addEllipse(center, radius, radius)
                compute_drag_ring_indicator = None

            if self._variant == "alpha_fill":
                fill = QColor(self._ring_color)
                fill.setAlpha(max(28, int(self._ring_color.alpha() * 0.25)))
                painter.setBrush(fill)
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(self._ring_color, 2.5))
            painter.drawPath(path)

            # Botones centrados en la parte superior (12 en punto)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            shape = self._shape

            if shape == "circle":
                out_r = radius + 3.0
                arc_rect = QRectF(center.x() - out_r, center.y() - out_r, out_r * 2.0, out_r * 2.0)
                arc_specs = (
                    ("left", 122, 26, 6.0),
                    ("middle", 78, 24, 5.0),
                    ("right", 32, 26, 6.0),
                )
                for key, start_deg, span_deg, width in arc_specs:
                    pen = QPen(
                        self._colors.get(key, self._ring_color),
                        width,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                    )
                    painter.setPen(pen)
                    painter.drawArc(arc_rect, start_deg * 16, span_deg * 16)
            else:
                offset_px = 6.5 if shape == "rounded_square" else 8.0
                try:
                    outer_path = build_shape_path(center, radius + offset_px, shape=shape)
                except Exception:
                    outer_path = path

                if outer_path.length() > 0:
                    samples = 240
                    pts = [outer_path.pointAtPercent(i / samples) for i in range(samples)]

                    def _draw_strip(points: list[QPointF], key: str, width: float) -> None:
                        if len(points) < 2:
                            return
                        sub = QPainterPath(points[0])
                        for pt in points[1:]:
                            sub.lineTo(pt)
                        pen = QPen(
                            self._colors.get(key, self._ring_color),
                            width,
                            Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap,
                        )
                        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                        painter.setPen(pen)
                        painter.drawPath(sub)

                    if shape == "rounded_square":
                        top_pts = [p for p in pts if p.y() <= center.y() - radius * 0.15]
                        mid_half = radius * 0.34
                        gap_x = radius * 0.14
                        side_max_x = radius * 1.05

                        mid_pts = sorted(
                            (p for p in top_pts if abs(p.x() - center.x()) <= mid_half),
                            key=lambda p: p.x(),
                        )
                        left_pts = sorted(
                            (
                                p
                                for p in top_pts
                                if -(side_max_x) <= (p.x() - center.x()) <= -(mid_half + gap_x)
                            ),
                            key=lambda p: p.y(),
                        )
                        right_pts = sorted(
                            (
                                p
                                for p in top_pts
                                if (mid_half + gap_x) <= (p.x() - center.x()) <= side_max_x
                            ),
                            key=lambda p: p.y(),
                        )

                        _draw_strip(left_pts, "left", 5.5)
                        _draw_strip(mid_pts, "middle", 5.0)
                        _draw_strip(right_pts, "right", 5.5)
                    else:
                        def _signed_angle_from_top(p: QPointF) -> float:
                            deg = math.degrees(math.atan2(p.y() - center.y(), p.x() - center.x()))
                            delta = (deg + 90.0 + 180.0) % 360.0 - 180.0
                            return delta

                        mid_half_deg = 22.0
                        gap_deg = 7.0
                        side_deg = 32.0

                        mid_pts = sorted(
                            (p for p in pts if abs(_signed_angle_from_top(p)) <= mid_half_deg),
                            key=_signed_angle_from_top,
                        )
                        left_pts = sorted(
                            (
                                p
                                for p in pts
                                if -(mid_half_deg + gap_deg + side_deg)
                                <= _signed_angle_from_top(p)
                                <= -(mid_half_deg + gap_deg)
                            ),
                            key=_signed_angle_from_top,
                        )
                        right_pts = sorted(
                            (
                                p
                                for p in pts
                                if (mid_half_deg + gap_deg)
                                <= _signed_angle_from_top(p)
                                <= (mid_half_deg + gap_deg + side_deg)
                            ),
                            key=_signed_angle_from_top,
                        )

                        _draw_strip(left_pts, "left", 5.5)
                        _draw_strip(mid_pts, "middle", 5.0)
                        _draw_strip(right_pts, "right", 5.5)

            # Rueda dentro de la forma con flecha hacia arriba
            wheel_col = self._colors.get("wheel", QColor(132, 204, 22, 245))
            tip = QPointF(center.x(), center.y() - radius * 0.56)
            tail = QPointF(center.x(), center.y() - radius * 0.14)
            painter.setPen(
                QPen(wheel_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            painter.setBrush(wheel_col)
            painter.drawLine(tail, tip)
            painter.drawPolygon(
                QPolygonF([
                    tip,
                    QPointF(tip.x() - 4.5, tip.y() + 6.0),
                    QPointF(tip.x() + 4.5, tip.y() + 6.0),
                ])
            )

            # Arrastre separado hacia fuera con flecha direccional
            drag_col = self._colors.get("drag", QColor(244, 114, 182, 245))
            dx, dy = 0.72, 0.69
            if compute_drag_ring_indicator is not None:
                drag_pos, angle = compute_drag_ring_indicator(center, radius, self._shape, dx, dy)
                ux = math.cos(angle)
                uy = math.sin(angle)
                drag_pos = QPointF(drag_pos.x() + ux * 6.0, drag_pos.y() + uy * 6.0)
            else:
                angle = math.atan2(dy, dx)
                drag_pos = QPointF(
                    center.x() + math.cos(angle) * (radius + 14.0),
                    center.y() + math.sin(angle) * (radius + 14.0),
                )
            painter.save()
            painter.translate(drag_pos)
            painter.rotate(math.degrees(angle))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(drag_col)
            painter.drawPolygon(
                QPolygonF([
                    QPointF(9.5, 0.0),
                    QPointF(-4.5, -4.8),
                    QPointF(-2.0, 0.0),
                    QPointF(-4.5, 4.8),
                ])
            )
            painter.restore()
        finally:
            painter.end()


class SettingsWindow(QWidget):
    """Ventana sin marco con transparencia ~88%, barra vertical de iconos y controles opacos."""

    config_changed = Signal(dict)
    preview_active_changed = Signal(bool)

    def __init__(self, cfg_mgr: ConfigManager, i18n: I18nManager, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.cfg_mgr = cfg_mgr
        self.i18n = i18n
        self._syncing_ui = False
        self._picker: Optional[PositionPickerOverlay] = None
        self._picker_orig_x: int = 0
        self._picker_orig_y: int = 0
        self._win_drag_offset: Optional[QPoint] = None
        self._normal_geometry: Optional[QRect] = None
        self._is_dark = True
        self._active_palette = resolve_theme("mazhuka_studio", "dark") if callable(resolve_theme) else None

        self.setObjectName("SettingsRoot")
        self.setFont(QFont("Segoe UI", 10.5))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(f"Mazkey — {APP_VERSION}")
        self.resize(870, 730)

        self._build_ui()
        self.load_from_config()

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 14.0, 14.0)

        if self._active_palette is not None:
            base_col = QColor(self._active_palette.window_bg)
            border_col = QColor(self._active_palette.border)
            fill = QColor(base_col.red(), base_col.green(), base_col.blue(), 228)
            border = QColor(border_col.red(), border_col.green(), border_col.blue(), 140)
        elif self._is_dark:
            fill = QColor(15, 23, 42, 224)
            border = QColor(255, 255, 255, 55)
        else:
            fill = QColor(241, 245, 249, 226)
            border = QColor(15, 23, 42, 48)

        painter.fillPath(path, fill)
        painter.setPen(QPen(border, 1.5))
        painter.drawPath(path)

    def _tr(self, key: str, es_fallback: str, en_fallback: str) -> str:
        lang_code = str(self.cfg_mgr.config.get("general", {}).get("language", "system")).lower()
        if lang_code == "system":
            sys_lang = str(self.i18n.system_language() if hasattr(self.i18n, "system_language") else "es").lower()
            fallback = en_fallback if sys_lang.startswith("en") else es_fallback
        else:
            fallback = en_fallback if lang_code.startswith("en") else es_fallback
        return self.i18n.t(key, default=fallback)

    def _about_label_text(self) -> str:
        return self._tr("tabs.about", "Acerca de", "About")

    def _refresh_community_icons(self, fg_hex: str) -> None:
            base_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "assets", "icons", "community"
            )
            mapping = (
                ("discord_btn", "discord.svg"),
                ("github_btn", "github.svg"),
                ("youtube_btn", "youtube.svg"),
            )
            for attr, filename in mapping:
                btn = getattr(self, attr, None)
                if btn is None:
                    continue
                icon = _load_tinted_svg_icon(os.path.join(base_dir, filename), fg_hex, size=28)
                btn.setIcon(icon)
                btn.setIconSize(QSize(28, 28))

    def _bind_scrub_label(self, label: QLabel, control: Any) -> None:
        """Activa el scrub desde la etiqueta si el control expone attach_scrub_label."""
        if control is not None and hasattr(control, "attach_scrub_label"):
            control.attach_scrub_label(label)

    def _create_toggle_row(
        self,
        label: str,
        tooltip: str = "",
        checked: bool = False,
        label_on_right: bool = False,
        parent: Optional[QWidget] = None,
    ) -> QWidget:
        """Crea un LabeledToggleSwitch si está disponible o un QCheckBox compatible."""
        palette = self._active_palette
        if LabeledToggleSwitch is not None:
            w = LabeledToggleSwitch(
                label=label,
                checked=checked,
                tooltip=tooltip,
                label_on_right=label_on_right,
                palette=palette,
                parent=parent,
            )
            return w
        if ToggleSwitch is not None:
            w = ToggleSwitch(checked=checked, tooltip=tooltip, palette=palette, parent=parent)
            return w
        cb = QCheckBox(label, parent)
        cb.setChecked(bool(checked))
        if tooltip:
            cb.setToolTip(tooltip)
        return cb

    def _create_switch_widget(
        self,
        checked: bool = False,
        tooltip: str = "",
        parent: Optional[QWidget] = None,
    ) -> QWidget:
        """Crea un ToggleSwitch puro (sin etiqueta) o un QCheckBox como alternativa."""
        if ToggleSwitch is not None:
            return ToggleSwitch(
                checked=checked,
                tooltip=tooltip,
                palette=self._active_palette,
                parent=parent,
            )
        cb = QCheckBox("", parent)
        cb.setChecked(bool(checked))
        if tooltip:
            cb.setToolTip(tooltip)
        return cb

    def _build_toggle_subsection(
        self,
        title: str,
        toggle: QWidget,
        content_widget: QWidget,
        parent: Optional[QWidget] = None,
    ) -> tuple[QFrame, QLabel]:
        """Construye un bloque plegable con un interruptor ON/OFF en la cabecera."""
        frame = QFrame(parent)
        frame.setProperty("subToggleCard", True)
        frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        v_lay = QVBoxLayout(frame)
        v_lay.setContentsMargins(0, 0, 0, 0)
        v_lay.setSpacing(0)

        header = QFrame(frame)
        header.setProperty("subToggleHeader", True)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(10, 7, 10, 7)
        h_lay.setSpacing(8)
        lbl = QLabel(title, header)
        lbl.setProperty("optionLabel", True)
        h_lay.addWidget(lbl)
        h_lay.addStretch(1)
        h_lay.addWidget(toggle)

        content_widget.setContentsMargins(10, 8, 10, 8)

        def _sync_visible(checked: bool) -> None:
            content_widget.setVisible(bool(checked))
            frame.updateGeometry()
            if getattr(self, "sec_colors_borders", None) is not None:
                self.sec_colors_borders.updateGeometry()

        toggle.toggled.connect(_sync_visible)
        content_widget.setVisible(toggle.isChecked())

        v_lay.addWidget(header)
        v_lay.addWidget(content_widget)
        return frame, lbl

    @staticmethod
    def _set_toggle_checked(
        widget: Any,
        checked: bool,
        emit_signal: bool = False,
        animate: bool = True,
    ) -> None:
        """Establece el estado de ToggleSwitch / LabeledToggleSwitch o QCheckBox."""
        state = bool(checked)
        if hasattr(widget, "switch") and hasattr(widget, "setChecked"):
            widget.setChecked(state, emit_signal=emit_signal, animate=animate)
        elif ToggleSwitch is not None and isinstance(widget, ToggleSwitch):
            widget.setChecked(state, emit_signal=emit_signal, animate=animate)
        elif isinstance(widget, QCheckBox):
            if not emit_signal:
                widget.blockSignals(True)
                try:
                    widget.setChecked(state)
                finally:
                    widget.blockSignals(False)
            else:
                widget.setChecked(state)
        else:
            widget.setChecked(state)

    @staticmethod
    def _set_toggle_text_and_tooltip(widget: Any, text: str, tooltip: str = "") -> None:
        """Actualiza etiqueta y tooltip en LabeledToggleSwitch, ToggleSwitch o QCheckBox."""
        if hasattr(widget, "label"):
            widget.label.setText(text)
            if tooltip and hasattr(widget, "set_tooltip"):
                widget.set_tooltip(tooltip)
            elif tooltip:
                widget.setToolTip(tooltip)
        elif ToggleSwitch is not None and isinstance(widget, ToggleSwitch):
            if tooltip and hasattr(widget, "set_tooltip"):
                widget.set_tooltip(tooltip)
            elif tooltip:
                widget.setToolTip(tooltip)
        else:
            if hasattr(widget, "setText"):
                widget.setText(text)
            if tooltip:
                widget.setToolTip(tooltip)

    def _excluded_procs_help_text(self) -> str:
        es_text = (
            "En este campo se escribe el nombre del ejecutable del programa (separados por comas "
            "si hay más de uno), tal como aparece en el Administrador de tareas de Windows:\n"
            "• Gestores de contraseñas: KeePass.exe, 1Password.exe, Bitwarden.exe, Dashlane.exe\n"
            "• Ventanas o apps concretas que no quieras mostrar: por ejemplo si escribes KeePass.exe, "
            "mientras la ventana activa pertenezca a KeePass.exe el overlay no mostrará las pulsaciones que escribas ahí."
        )
        en_text = (
            "In this field, write the name of the program executable (separated by commas if there is more than one), "
            "as it appears in the Windows Task Manager:\n"
            "• Password managers: KeePass.exe, 1Password.exe, Bitwarden.exe, Dashlane.exe\n"
            "• Specific windows or apps you do not want to display: for example, if you enter KeePass.exe, "
            "while the active window belongs to KeePass.exe the overlay will not show your keystrokes."
        )
        return self._tr("general.excluded_processes_help", es_text, en_text)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 10)
        outer.setSpacing(8)

        self.title_bar = QFrame()
        self.title_bar.setFixedHeight(38)
        self.title_bar.installEventFilter(self)
        tb_lay = QHBoxLayout(self.title_bar)
        tb_lay.setContentsMargins(8, 2, 4, 2)
        tb_lay.setSpacing(6)

        self.win_title_lbl = QLabel("Mazkey")
        self.win_title_lbl.setFont(QFont("Segoe UI", 10.5, QFont.Weight.Bold))
        self.win_title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("win_min_btn")
        self.min_btn.setFont(QFont("Segoe UI", 10.5, QFont.Weight.Bold))
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.setFixedSize(32, 28)
        self.min_btn.clicked.connect(self.showMinimized)

        self.max_btn = QPushButton("□")
        self.max_btn.setObjectName("win_max_btn")
        self.max_btn.setFont(QFont("Segoe UI", 10.5, QFont.Weight.Bold))
        self.max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.max_btn.setFixedSize(32, 28)
        self.max_btn.clicked.connect(self._toggle_maximize)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("win_close_btn")
        self.close_btn.setFont(QFont("Segoe UI", 10.5, QFont.Weight.Bold))
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFixedSize(32, 28)
        self.close_btn.clicked.connect(self.close)

        tb_lay.addWidget(self.win_title_lbl)
        tb_lay.addStretch(1)
        tb_lay.addWidget(self.min_btn)
        tb_lay.addWidget(self.max_btn)
        tb_lay.addWidget(self.close_btn)
        outer.addWidget(self.title_bar)

        body_lay = QHBoxLayout()
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(10)

        self.nav_panel = QFrame()
        self.nav_panel.setFixedWidth(124)
        nav_lay = QVBoxLayout(self.nav_panel)
        nav_lay.setContentsMargins(6, 8, 6, 8)
        nav_lay.setSpacing(6)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.tab_buttons: Dict[str, TabNavButton] = {}

        top_tabs = [
            ("general", "⚙", "General"),
            ("appearance", "◈", "Apariencia"),
            ("keyboard", "⌨", "Teclado"),
            ("mouse", "🖱", "Ratón"),
        ]
        for key, icon, label in top_tabs:
            btn = TabNavButton(icon, label)
            self.nav_group.addButton(btn)
            self.tab_buttons[key] = btn
            btn.clicked.connect(lambda _checked=False, k=key: self._select_tab(k))
            nav_lay.addWidget(btn)

        nav_lay.addStretch(1)

        self.separator = QFrame()
        self.separator.setObjectName("NavSeparator")
        self.separator.setFrameShape(QFrame.Shape.NoFrame)
        self.separator.setFixedHeight(3)
        nav_lay.addWidget(self.separator)

        self.about_btn = TabNavButton("ℹ", self._about_label_text())
        self.nav_group.addButton(self.about_btn)
        self.tab_buttons["about"] = self.about_btn
        self.about_btn.clicked.connect(lambda _checked=False: self._select_tab("about"))
        nav_lay.addWidget(self.about_btn)

        body_lay.addWidget(self.nav_panel)

        self.content_panel = QFrame()
        self.content_panel.setObjectName("ContentPanel")
        right_lay = QVBoxLayout(self.content_panel)
        right_lay.setContentsMargins(14, 12, 14, 12)
        right_lay.setSpacing(10)

        self.stack = QStackedWidget()
        self.page_map: Dict[str, int] = {
            "general": self.stack.addWidget(self._wrap_scroll(self._build_general_tab())),
            "appearance": self.stack.addWidget(self._wrap_scroll(self._build_appearance_tab())),
            "keyboard": self.stack.addWidget(self._wrap_scroll(self._build_keyboard_tab())),
            "mouse": self.stack.addWidget(self._wrap_scroll(self._build_mouse_tab())),
            "about": self.stack.addWidget(self._wrap_scroll(self._build_about_tab())),
        }
        right_lay.addWidget(self.stack, 1)

        footer_bar = QHBoxLayout()
        footer_bar.setSpacing(8)

        self.reset_all_btn = QPushButton("Restablecer todo")
        self.reset_all_btn.setFont(QFont("Segoe UI", 10.5, QFont.Weight.DemiBold))
        self.reset_all_btn.setObjectName("reset_all_btn")
        self.reset_all_btn.setToolTip("Restablece toda la configuración a los valores por defecto.")
        self.reset_all_btn.clicked.connect(self._on_reset_all_config)

        self.reset_tab_btn = QPushButton("Restablecer pestaña")
        self.reset_tab_btn.setFont(QFont("Segoe UI", 10.5, QFont.Weight.DemiBold))
        self.reset_tab_btn.setObjectName("reset_tab_btn")
        self.reset_tab_btn.clicked.connect(self._on_reset_current_tab)

        self.footer_version_lbl = QLabel(f"MazKey v{APP_VERSION_SHORT}")
        self.footer_version_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        self.footer_version_lbl.setObjectName("footer_version_lbl")

        footer_bar.addWidget(self.reset_all_btn)
        footer_bar.addWidget(self.reset_tab_btn)
        footer_bar.addStretch(1)
        footer_bar.addWidget(self.footer_version_lbl)
        right_lay.addLayout(footer_bar)

        body_lay.addWidget(self.content_panel, 1)
        outer.addLayout(body_lay, 1)

        self._select_tab("general")

    def eventFilter(self, obj, event) -> bool:
        if obj is self.title_bar and not self.isMaximized():
            et = event.type()
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._win_drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return True
            if et == QEvent.Type.MouseMove and self._win_drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                self.move(event.globalPosition().toPoint() - self._win_drag_offset)
                return True
            if et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self._win_drag_offset = None
                return True
        return super().eventFilter(obj, event)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
            if self._normal_geometry:
                self.setGeometry(self._normal_geometry)
            self.max_btn.setText("□")
        else:
            self._normal_geometry = self.geometry()
            self.showMaximized()
            self.max_btn.setText("❐")

    def _select_tab(self, tab_key: str) -> None:
        btn = self.tab_buttons.get(tab_key)
        if btn and not btn.isChecked():
            btn.setChecked(True)
        self.stack.setCurrentIndex(self.page_map[tab_key])
        is_about = tab_key == "about"
        self.reset_tab_btn.setVisible(not is_about)
        if hasattr(self, "reset_all_btn"):
            self.reset_all_btn.setVisible(not is_about)
        self._refresh_tab_buttons_theme()
        self._refresh_reset_tab_label(tab_key)

    def _refresh_tab_buttons_theme(self) -> None:
        if self._active_palette is not None:
            fg = self._active_palette.text_primary
            muted = self._active_palette.text_secondary
            sel_bg = self._active_palette.accent
            sel_fg = self._active_palette.accent_text
            hover_bg = "rgba(15, 23, 42, 22)" if not self._is_dark else "rgba(255, 255, 255, 24)"
        else:
            fg = "#F8FAFC" if self._is_dark else "#0F172A"
            muted = "#CBD5E1" if self._is_dark else "#334155"
            sel_bg = "rgba(59, 130, 246, 190)" if self._is_dark else "rgba(37, 99, 235, 195)"
            sel_fg = "#FFFFFF"
            hover_bg = "rgba(255, 255, 255, 22)" if self._is_dark else "rgba(15, 23, 42, 16)"

        for b in self.tab_buttons.values():
            b.apply_tab_theme(fg, muted, sel_bg, hover_bg, sel_fg)

    def _current_tab_key(self) -> str:
        idx = self.stack.currentIndex()
        for k, page_idx in self.page_map.items():
            if page_idx == idx:
                return k
        return "general"

    def _tab_display_name(self, tab_key: str) -> str:
        labels = {
            "general": self._tr("tabs.general", "General", "General"),
            "appearance": self._tr("tabs.appearance", "Apariencia", "Appearance"),
            "keyboard": self._tr("tabs.keyboard", "Teclado", "Keyboard"),
            "mouse": self._tr("tabs.mouse", "Ratón", "Mouse"),
            "about": self._about_label_text(),
        }
        return labels.get(tab_key, tab_key.capitalize())

    def _refresh_reset_tab_label(self, tab_key: Optional[str] = None) -> None:
        key = tab_key or self._current_tab_key()
        tab_name = self._tab_display_name(key)
        template = self._tr(
            "common.reset_tab_named",
            "Restablecer {tab}",
            "Reset {tab}",
        )
        self.reset_tab_btn.setText(template.format(tab=tab_name))
        self.reset_tab_btn.setToolTip(
            self._tr(
                "common.reset_tab_named_tooltip",
                "Restablece solo los ajustes de la pestaña {tab} a sus valores por defecto.",
                "Reset only the {tab} tab settings to their default values.",
            ).format(tab=tab_name)
        )

    def _configure_opaque_combos(self, popup_bg: str, popup_fg: str, sel_bg: str, sel_fg: str = "#FFFFFF") -> None:
        for combo in self.findChildren(QComboBox):
            combo.setFont(QFont("Segoe UI", 10.5))
            view = combo.view()
            if isinstance(view, QAbstractItemView):
                view.setFont(QFont("Segoe UI", 10.5))
                view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
                view.setAutoFillBackground(True)
                view.window().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
                view.setStyleSheet(
                    f"QAbstractItemView {{ background-color: {popup_bg}; color: {popup_fg}; font-size: 10.5pt; "
                    f"border: 1px solid #64748B; selection-background-color: {sel_bg}; "
                    f"selection-color: {sel_fg}; padding: 4px; }}"
                )

    def _apply_window_theme(self) -> None:
        """Único punto de reaplicación de tema: resuelve preset + modo sin alterar Acerca de."""
        mode = str(self.cfg_mgr.config.get("general", {}).get("settings_theme", "light")).lower()
        self._is_dark = mode == "dark"

        ui_cfg = self.cfg_mgr.config.get("ui", {})
        preset_key = str(ui_cfg.get("window_theme_preset", "mazhuka_studio"))
        v2_palette = (
            resolve_theme(preset_key, "dark" if self._is_dark else "light")
            if callable(resolve_theme)
            else None
        )
        self._active_palette = v2_palette

        for cb in self.findChildren(ColorButton):
            cb.set_panel_theme(self._is_dark)

        if hasattr(self, "toggle_shortcut_edit"):
            self.toggle_shortcut_edit.set_panel_theme(self._is_dark)

        if v2_palette is not None:
            panel_bg = v2_palette.panel_bg
            nav_bg = v2_palette.window_bg
            group_bg = v2_palette.group_tint
            border_col = v2_palette.border
            border_subtle = v2_palette.border_subtle
            fg = v2_palette.text_primary
            muted = v2_palette.text_secondary
            accent = v2_palette.accent
            accent_text = v2_palette.accent_text
            input_bg = "#FFFFFF" if not self._is_dark else "#0E1117"
            popup_bg = "#FFFFFF" if not self._is_dark else "#181C24"
            popup_fg = fg
            sel_bg = accent
            sel_fg = accent_text
            hover_bg = "rgba(15, 23, 42, 18)" if not self._is_dark else "rgba(255, 255, 255, 24)"
            groove_bg = "#CBD5E1" if not self._is_dark else "#334155"
            handle_bg = accent
            chk_bg = input_bg
            chk_border = "#334155" if not self._is_dark else "#94A3B8"
            chk_hover = accent
            chk_checked = accent
        elif self._is_dark:
            panel_bg = "rgba(30, 41, 59, 175)"
            nav_bg = "rgba(15, 23, 42, 185)"
            group_bg = "rgba(255, 255, 255, 16)"
            border_col = "rgba(255, 255, 255, 45)"
            border_subtle = border_col
            chk_border = "#94A3B8"
            chk_hover = "#E2E8F0"
            chk_bg = "#0F172A"
            chk_checked = "#3B82F6"
            fg = "#F8FAFC"
            muted = "#CBD5E1"
            input_bg = "#0F172A"
            hover_bg = "rgba(255, 255, 255, 22)"
            sel_bg = "rgba(59, 130, 246, 190)"
            sel_fg = "#FFFFFF"
            popup_bg = "#1E293B"
            popup_fg = "#F8FAFC"
            groove_bg = "#334155"
            handle_bg = "#3B82F6"
            accent = handle_bg
        else:
            panel_bg = "rgba(255, 255, 255, 215)"
            nav_bg = "rgba(226, 232, 240, 220)"
            group_bg = "rgba(241, 245, 249, 230)"
            border_col = "rgba(15, 23, 42, 55)"
            border_subtle = border_col
            chk_border = "#475569"
            chk_hover = "#1E293B"
            chk_bg = "#FFFFFF"
            chk_checked = "#2563EB"
            fg = "#0F172A"
            muted = "#334155"
            input_bg = "#FFFFFF"
            hover_bg = "rgba(15, 23, 42, 18)"
            sel_bg = "rgba(37, 99, 235, 195)"
            sel_fg = "#FFFFFF"
            popup_bg = "#FFFFFF"
            popup_fg = "#0F172A"
            groove_bg = "#CBD5E1"
            handle_bg = "#2563EB"
            accent = handle_bg

        self.nav_panel.setStyleSheet(
            f"QFrame {{ background-color: {nav_bg}; border-radius: 12px; border: 1px solid {border_col}; }}"
        )
        self.title_bar.setStyleSheet(
            f"""
            QFrame {{ background: transparent; border: none; }}
            QPushButton#win_min_btn, QPushButton#win_max_btn, QPushButton#win_close_btn {{
                color: {fg};
                background-color: transparent;
                border: 1px solid {border_subtle};
                border-radius: 6px;
                font-weight: 700;
                font-size: 10pt;
            }}
            QPushButton#win_min_btn:hover, QPushButton#win_max_btn:hover {{
                color: {fg};
                background-color: {hover_bg};
                border-color: {border_col};
            }}
            QPushButton#win_close_btn:hover {{
                color: #FFFFFF;
                background-color: #DC2626;
                border-color: #DC2626;
            }}
            """
        )
        self.win_title_lbl.setStyleSheet(
            f"color: {fg}; font-size: 10.5pt; font-weight: 700; background: transparent;"
        )
        self.separator.setStyleSheet(
            f"QFrame#NavSeparator {{ background-color: {border_subtle}; border: none; "
            f"border-left: 0px; border-right: 0px; min-height: 3px; max-height: 3px; "
            f"margin: 4px 8px; }}"
        )

        self._refresh_tab_buttons_theme()

        extra_qss = build_settings_qss(v2_palette) if (callable(build_settings_qss) and v2_palette is not None) else ""

        up_svg, down_svg = _ensure_spin_arrow_svgs(fg)

        self.setStyleSheet(
            f"""
            QFrame#ContentPanel {{ background-color: {panel_bg}; border-radius: 12px; border: 1px solid {border_col}; }}
            QFrame#ContentPanel QLabel {{ color: {fg}; font-size: 10.5pt; background: transparent; }}
            QFrame#ContentPanel QCheckBox {{ color: {fg}; font-size: 10.5pt; spacing: 8px; background: transparent; }}
            QFrame#ContentPanel QCheckBox::indicator {{
                width: 16px;
                height: 16px;
                border-radius: 4px;
                border: 1.5px solid {chk_border};
                background-color: {chk_bg};
            }}
            QFrame#ContentPanel QCheckBox::indicator:hover {{ border-color: {chk_hover}; }}
            QFrame#ContentPanel QCheckBox::indicator:checked {{ border-color: {chk_checked}; background-color: {chk_checked}; }}
            QFrame#ContentPanel QCheckBox::indicator:disabled {{ border-color: {border_subtle}; background-color: {chk_bg}; }}
            QFrame#ContentPanel QGroupBox {{
                color: {fg};
                font-size: 10.5pt;
                font-weight: 700;
                background-color: {group_bg};
                border: 1px solid {border_subtle};
                border-radius: 10px;
                margin-top: 12px;
                padding-top: 14px;
            }}
            QFrame#ContentPanel QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 6px; color: {fg}; }}

            QFrame#ContentPanel QFrame[subToggleCard="true"] {{
                background-color: {group_bg};
                border: 1px solid {border_col};
                border-radius: 8px;
            }}
            QFrame#ContentPanel QFrame[subToggleHeader="true"] {{
                background-color: {hover_bg};
                border: none;
                border-radius: 7px;
            }}

            QFrame#ContentPanel QComboBox,
            QFrame#ContentPanel QSpinBox,
            QFrame#ContentPanel QDoubleSpinBox,
            QFrame#ContentPanel QLineEdit {{
                color: {fg};
                font-size: 10.5pt;
                background-color: {input_bg};
                border: 1px solid {border_subtle};
                border-radius: 6px;
                padding: 5px 8px;
                min-height: 24px;
            }}
            QFrame#ContentPanel QSpinBox::up-button,
            QFrame#ContentPanel QDoubleSpinBox::up-button,
            QFrame#ContentPanel QSpinBox::down-button,
            QFrame#ContentPanel QDoubleSpinBox::down-button {{
                subcontrol-origin: border;
                width: 18px;
                border-left: 1px solid {border_subtle};
                background: transparent;
            }}
            QFrame#ContentPanel QSpinBox::up-button:hover,
            QFrame#ContentPanel QDoubleSpinBox::up-button:hover,
            QFrame#ContentPanel QSpinBox::down-button:hover,
            QFrame#ContentPanel QDoubleSpinBox::down-button:hover {{
                background: {hover_bg};
            }}
            QFrame#ContentPanel QSpinBox::up-arrow,
            QFrame#ContentPanel QDoubleSpinBox::up-arrow {{
                image: url("{up_svg}");
                width: 8px;
                height: 8px;
                border: none;
            }}
            QFrame#ContentPanel QSpinBox::down-arrow,
            QFrame#ContentPanel QDoubleSpinBox::down-arrow {{
                image: url("{down_svg}");
                width: 8px;
                height: 8px;
                border: none;
            }}
            QFrame#ContentPanel QSlider::groove:horizontal {{ height: 6px; background: {groove_bg}; border-radius: 3px; }}
            QFrame#ContentPanel QSlider::handle:horizontal {{
                background: {handle_bg};
                border: 1px solid {fg};
                width: 16px;
                height: 16px;
                margin: -5px 0;
                border-radius: 8px;
            }}
            QFrame#ContentPanel QPushButton,
            QFrame#ContentPanel QToolButton {{
                color: {fg};
                font-size: 10.5pt;
                background-color: {input_bg};
                border: 1px solid {border_subtle};
                border-radius: 7px;
                padding: 6px 12px;
                font-weight: 600;
            }}
            QFrame#ContentPanel QToolButton {{
                padding-top: 8px;
                padding-bottom: 6px;
            }}
            QFrame#ContentPanel QPushButton[dashedPicker="true"] {{
                background-color: {hover_bg};
                color: {fg};
                border: 1.5px dashed {accent};
                border-radius: 7px;
                padding: 6px 8px;
                line-height: 1.2;
            }}
            QFrame#ContentPanel QPushButton[dashedPicker="true"]:hover {{
                background-color: {input_bg};
                border-style: solid;
            }}
            QFrame#ContentPanel QPushButton[dashedPicker="true"]:pressed {{
                background-color: {sel_bg};
                color: {sel_fg};
                border-style: solid;
            }}
            QFrame#ContentPanel QPushButton#reset_tab_btn {{
                color: {fg};
                font-size: 10.5pt;
                background-color: {input_bg};
                border: 1px solid {border_subtle};
                border-radius: 7px;
                padding: 6px 12px;
                font-weight: 600;
            }}
            QFrame#ContentPanel QPushButton#reset_tab_btn:hover {{
                border-color: {border_col};
                background-color: {hover_bg};
            }}
            QFrame#ContentPanel QPushButton#reset_all_btn {{
                color: {fg};
                font-size: 10.5pt;
                background-color: {input_bg};
                border: 1px solid {border_subtle};
                border-radius: 7px;
                padding: 6px 12px;
                font-weight: 600;
            }}
            QFrame#ContentPanel QPushButton#reset_all_btn:hover {{
                color: #F59E0B;
                border-color: rgba(245, 158, 11, 175);
                background-color: rgba(245, 158, 11, 24);
            }}
            QFrame#ContentPanel QPushButton#reset_all_btn:pressed {{
                color: #FBBF24;
                border-color: rgba(245, 158, 11, 220);
                background-color: rgba(245, 158, 11, 42);
            }}
            QFrame#ContentPanel QLabel#footer_version_lbl {{ color: {muted}; font-size: 10pt; }}
            {extra_qss}
            """
        )

        if hasattr(self, "general_accordions") and self.general_accordions is not None and v2_palette is not None:
            self.general_accordions.apply_palette(v2_palette)

        if hasattr(self, "appearance_accordions") and self.appearance_accordions is not None and v2_palette is not None:
            self.appearance_accordions.apply_palette(v2_palette)

        if hasattr(self, "keyboard_accordions") and self.keyboard_accordions is not None and v2_palette is not None:
            self.keyboard_accordions.apply_palette(v2_palette)

        if hasattr(self, "mouse_accordions") and self.mouse_accordions is not None and v2_palette is not None:
            self.mouse_accordions.apply_palette(v2_palette)

        if v2_palette is not None:
            for sec_name in ("sec_key_layout", "sec_mouse_layout", "sec_cursor_highlight", "sec_button_indicator"):
                sec = getattr(self, sec_name, None)
                if sec is not None and hasattr(sec, "apply_palette"):
                    sec.apply_palette(v2_palette)
                    refresh_widget_style(sec)

        if v2_palette is not None:
            inverted = bool(getattr(self, "gradient_inverted_chk", None) and self.gradient_inverted_chk.isChecked())
            dark = bool(getattr(self, "_is_dark", True))
            for attr in ("btn_grad_h", "btn_grad_v", "btn_grad_d"):
                btn = getattr(self, attr, None)
                if btn is not None and hasattr(btn, "set_gradient_state"):
                    btn.set_gradient_state(inverted, accent_hex=v2_palette.accent, dark=dark)

        if hasattr(self, "sec_shortcut_filter") and self.sec_shortcut_filter is not None and v2_palette is not None:
            self.sec_shortcut_filter.apply_palette(v2_palette)

        if v2_palette is not None and ToggleSwitch is not None:
            for sw in self.findChildren(ToggleSwitch):
                sw.apply_palette(v2_palette)

        if getattr(self, "key_style_strip", None) is not None and v2_palette is not None:
            kb_colors = self.cfg_mgr.config.get("keyboard", {}).get("colors", {})
            kb_border = self.cfg_mgr.config.get("keyboard", {}).get("border", {})
            kb_text = self.cfg_mgr.config.get("keyboard", {}).get("text", {})
            self.key_style_strip.apply_theme(
                v2_palette,
                colors_cfg={
                    "normal_primary": self.norm_pri_btn.rgba() if hasattr(self, "norm_pri_btn") else kb_colors.get("normal_primary", [64, 64, 64, 240]),
                    "normal_secondary": self.norm_sec_btn.rgba() if hasattr(self, "norm_sec_btn") else kb_colors.get("normal_secondary", [33, 33, 33, 245]),
                    "border_color": self.border_color_btn.rgba() if hasattr(self, "border_color_btn") else kb_border.get("color", [113, 113, 122, 255]),
                    "text_color": self.text_color_btn.rgba() if hasattr(self, "text_color_btn") else kb_text.get("color", [244, 244, 245, 255]),
                },
                gradient_enabled=bool(self.gradient_chk.isChecked()) if hasattr(self, "gradient_chk") else bool(kb_colors.get("gradient_enabled", True)),
            )

        if hasattr(self, "excluded_procs_help_lbl"):
            self.excluded_procs_help_lbl.setStyleSheet(f"color: {muted}; font-size: 9.5pt; padding-top: 2px;")
        if hasattr(self, "cursor_transparency_val_lbl"):
            self.cursor_transparency_val_lbl.setStyleSheet(f"color: {fg}; font-size: 10pt; font-weight: 700;")

        if hasattr(self, "about_title_lbl"):
            self.about_title_lbl.setStyleSheet(
                "font-size: 28pt; font-weight: 800; "
                "background: transparent; border: none; margin-top: 0px;"
            )
        if hasattr(self, "about_ver_lbl"):
            self.about_ver_lbl.setStyleSheet(
                "font-size: 12pt; font-weight: 600; "
                "background: transparent; border: none;"
            )
        for lbl_attr in ("about_desc_lbl", "about_dev_lbl", "about_comm_lbl"):
            lbl = getattr(self, lbl_attr, None)
            if lbl is not None:
                lbl.setFrameShape(QFrame.Shape.NoFrame)

        for lbl_attr in ("about_desc_lbl", "about_dev_lbl", "about_comm_lbl"):
            lbl = getattr(self, lbl_attr, None)
            if lbl is not None:
                lbl.setFrameShape(QFrame.Shape.NoFrame)

        self._refresh_community_icons(fg)

        self._configure_opaque_combos(popup_bg, popup_fg, sel_bg, sel_fg)
        self._sync_mouse_preview()
        self.update()

    def _wrap_scroll(self, widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        widget.setStyleSheet("QWidget { background: transparent; }")
        scroll.setWidget(widget)
        return scroll

    def _populate_window_theme_combo(self) -> None:
        if not hasattr(self, "combo_window_theme"):
            return
        current_key = self.combo_window_theme.currentData() or "mazhuka_studio"
        self.combo_window_theme.blockSignals(True)
        try:
            self.combo_window_theme.clear()
            keys = (
                list(THEME_PRESETS.keys())
                if isinstance(THEME_PRESETS, dict) and THEME_PRESETS
                else list(WINDOW_THEME_LABELS.keys())
            )
            for key in keys:
                label = WINDOW_THEME_LABELS.get(key, key)
                self.combo_window_theme.addItem(label, key)
            idx = self.combo_window_theme.findData(current_key)
            self.combo_window_theme.setCurrentIndex(max(0, idx))
        finally:
            self.combo_window_theme.blockSignals(False)

    # ---------------- Pestañas ----------------
    def _build_general_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.general_accordions = AccordionGroup(exclusive=True, parent=w)

        sec_ui = AccordionSection("general.ui", "Interfaz y tema", expanded=True)
        ui_grid = QGridLayout()
        ui_grid.setContentsMargins(0, 0, 0, 0)
        ui_grid.setSpacing(8)

        self.lbl_lang = QLabel("Idioma:")
        self.lbl_lang.setProperty("optionLabel", True)
        self.lang_combo = QComboBox()
        self.lang_combo.currentIndexChanged.connect(self._on_any_change)

        self.lbl_theme = QLabel("Tema:")
        self.lbl_theme.setProperty("optionLabel", True)

        self.dark_theme_chk = self._create_toggle_row(
            label=self._tr("general.theme_dark", "Activar tema oscuro", "Enable dark theme"),
            tooltip=self._tr(
                "general.theme_toggle_tooltip",
                "Activa el tema oscuro (desactivado = tema claro).",
                "Enable dark theme (off = light theme).",
            ),
            checked=False,
            parent=w,
        )
        self.dark_theme_chk.toggled.connect(lambda _checked: self._on_any_change())

        self.lbl_window_theme = QLabel("Tema predefinido:")
        self.lbl_window_theme.setProperty("optionLabel", True)
        self.combo_window_theme = QComboBox()
        self._populate_window_theme_combo()
        self.combo_window_theme.currentIndexChanged.connect(self._on_any_change)

        ui_grid.addWidget(self.lbl_lang, 0, 0)
        ui_grid.addWidget(self.lang_combo, 0, 1)
        ui_grid.addWidget(self.lbl_theme, 1, 0)
        ui_grid.addWidget(self.dark_theme_chk, 1, 1)
        ui_grid.addWidget(self.lbl_window_theme, 2, 0)
        ui_grid.addWidget(self.combo_window_theme, 2, 1)
        sec_ui.add_layout(ui_grid)

        sec_shortcut = AccordionSection("general.shortcut", "Atajo de MazKey", expanded=False)
        sc_layout = QHBoxLayout()
        self.lbl_toggle_shortcut = QLabel("Atajo de teclado de Mazkey:")
        self.lbl_toggle_shortcut.setProperty("optionLabel", True)
        self.toggle_shortcut_edit = ShortcutCaptureEdit(i18n=self.i18n)
        self.toggle_shortcut_edit.shortcut_captured.connect(lambda _: self._on_any_change())
        sc_layout.addWidget(self.lbl_toggle_shortcut)
        sc_layout.addWidget(self.toggle_shortcut_edit, stretch=1)
        sec_shortcut.add_layout(sc_layout)

        sec_history = AccordionSection("general.history", "Historial en pantalla", expanded=False)
        self.history_enabled_chk = self._create_toggle_row(
            label=self._tr("general.show_history", "Mostrar Historial", "Show History"),
            tooltip=self._tr(
                "general.show_history_tooltip",
                "Muestra u oculta el historial reciente de pulsaciones.",
                "Show or hide recent keystroke history.",
            ),
            checked=bool(self.cfg_mgr.config.get("general", {}).get("history_enabled", True)),
            parent=sec_history.header_frame,
        )
        self.history_enabled_chk.toggled.connect(self._on_history_toggled)

        lbl = getattr(self.history_enabled_chk, "label", None)
        if lbl is not None:
            lbl.setVisible(False)

        header_switch = getattr(self.history_enabled_chk, "switch", self.history_enabled_chk)
        header_switch.setToolTip(self.history_enabled_chk.toolTip())
        sec_history.set_header_widget(header_switch)

        hist_grid = QGridLayout()
        hist_grid.setContentsMargins(0, 0, 0, 0)
        hist_grid.setSpacing(8)

        self.lbl_history_orient = QLabel("Disposición:")
        self.lbl_history_orient.setProperty("optionLabel", True)
        self.history_orient_combo = QComboBox()
        self.history_orient_combo.addItem("Vertical", "vertical")
        self.history_orient_combo.addItem("Horizontal", "horizontal")
        self.history_orient_combo.currentIndexChanged.connect(self._on_any_change)

        self.lbl_history_count = QLabel("Cantidad de historial (1-5):")
        self.lbl_history_count.setProperty("optionLabel", True)
        self.history_count_spin = ScrubSpinBox()
        self.history_count_spin.setRange(1, 5)
        self.history_count_spin.valueChanged.connect(self._on_any_change)
        self.history_count_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        hist_grid.addWidget(self.lbl_history_orient, 0, 0)
        hist_grid.addWidget(self.history_orient_combo, 0, 1)
        hist_grid.addWidget(self.lbl_history_count, 1, 0)
        hist_grid.addWidget(self.history_count_spin, 1, 1)
        sec_history.add_layout(hist_grid)

        sec_privacy = AccordionSection("general.privacy", "Captura y privacidad", expanded=False)

        self.pause_fullscreen_chk = self._create_toggle_row(
            label=self._tr("general.pause_fullscreen", "Pausar en ventana a pantalla completa", "Pause in fullscreen window"),
            tooltip=self._tr(
                "general.pause_fullscreen_tooltip",
                "Desactiva temporalmente la captura cuando hay una app en pantalla completa.",
                "Temporarily pause capture when an app is in fullscreen.",
            ),
            checked=bool(self.cfg_mgr.config.get("general", {}).get("pause_on_fullscreen", False)),
            parent=w,
        )
        self.pause_fullscreen_chk.toggled.connect(self._on_any_change)
        sec_privacy.add_widget(self.pause_fullscreen_chk)

        priv_grid = QGridLayout()
        priv_grid.setContentsMargins(0, 0, 0, 0)
        priv_grid.setSpacing(8)
        self.lbl_excluded_procs = QLabel("Procesos excluidos:")
        self.lbl_excluded_procs.setProperty("optionLabel", True)
        self.excluded_procs_edit = QLineEdit()
        self.excluded_procs_edit.setPlaceholderText("Ej. KeePass.exe, 1Password.exe, Bitwarden.exe")
        self.excluded_procs_edit.editingFinished.connect(self._on_any_change)

        self.excluded_procs_help_lbl = QLabel(self._excluded_procs_help_text())
        self.excluded_procs_help_lbl.setWordWrap(True)

        priv_grid.addWidget(self.lbl_excluded_procs, 0, 0)
        priv_grid.addWidget(self.excluded_procs_edit, 0, 1)
        priv_grid.addWidget(self.excluded_procs_help_lbl, 1, 0, 1, 2)
        sec_privacy.add_layout(priv_grid)

        for sec in (sec_ui, sec_shortcut, sec_history, sec_privacy):
            self.general_accordions.add_section(sec)
        self.general_accordions.states_changed.connect(self._on_accordions_changed)

        layout.addWidget(self.general_accordions)
        layout.addStretch(1)
        return w

    def _build_appearance_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # --- Monitor (fuera de acordeón, acotado a pantallas reales) ---
        mon_card = QFrame(w)
        mon_card.setProperty("groupCard", True)
        mon_grid = QGridLayout(mon_card)
        mon_grid.setContentsMargins(10, 8, 10, 8)
        mon_grid.setSpacing(6)

        self.monitor_combo = QComboBox()
        self.monitor_combo.addItem(
            self._tr("appearance.monitor_all", "0 — Todos los monitores", "0 — All monitors"),
            0,
        )
        screens = QGuiApplication.screens() if QGuiApplication.instance() else []
        for idx, scr in enumerate(screens, start=1):
            name = (scr.name() or "").strip()
            label = f"{idx} — {name}" if name else f"{idx}"
            self.monitor_combo.addItem(label, idx)
        self.monitor_combo.currentIndexChanged.connect(self._on_any_change)

        # Alias/compatibilidad si algún método lee monitor_spin o sincroniza el valor
        self.monitor_spin = ScrubSpinBox()
        self.monitor_spin.setRange(0, max(1, len(screens)))
        self.monitor_spin.hide()

        self.lbl_monitor = QLabel("Monitor:")
        mon_desc = QLabel(
            "Selecciona el monitor donde mostrar el layout de teclas (0 para todas las pantallas)."
        )
        mon_desc.setProperty("mutedText", True)
        mon_desc.setWordWrap(True)
        self.monitor_combo.setToolTip(mon_desc.text())

        mon_grid.addWidget(self.lbl_monitor, 0, 0)
        mon_grid.addWidget(self.monitor_combo, 0, 1)
        mon_grid.addWidget(mon_desc, 1, 0, 1, 2)
        layout.addWidget(mon_card)

        # --- Acordeones exclusivos de Apariencia ---
        self.appearance_accordions = AccordionGroup(exclusive=True, parent=w)

        # 1) Layout del Teclado
        self.sec_key_layout = AccordionSection(
            "appearance.key_layout",
            self._tr("appearance.key_layout", "Layout del Teclado", "Keyboard Layout"),
            expanded=True,
            palette=self._active_palette,
        )
        kl_card = QFrame(self.sec_key_layout.body_frame)
        kl_card.setProperty("groupCard", True)
        kl_grid = QGridLayout(kl_card)
        kl_grid.setContentsMargins(10, 8, 10, 8)
        kl_grid.setSpacing(8)

        self.pos_x_spin = ScrubSpinBox()
        self.pos_x_spin.setRange(-10000, 10000)
        self.pos_x_spin.setToolTip("Arrastra para ajustar (Shift = precisión fina). Clic simple para escribir.")
        self.pos_x_spin.valueChanged.connect(self._on_any_change)
        self.pos_x_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.pos_y_spin = ScrubSpinBox()
        self.pos_y_spin.setRange(-10000, 10000)
        self.pos_y_spin.setToolTip("Arrastra para ajustar (Shift = precisión fina). Clic simple para escribir.")
        self.pos_y_spin.valueChanged.connect(self._on_any_change)
        self.pos_y_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.pick_pos_btn = QPushButton("Arrastrar cuadro\nen pantalla...")
        self.pick_pos_btn.setFixedWidth(155)
        self.pick_pos_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.pick_pos_btn.setProperty("dashedPicker", True)
        self.pick_pos_btn.setToolTip("Muestra un recuadro en pantalla para elegir X e Y arrastrando.")
        self.pick_pos_btn.clicked.connect(self._start_position_picker)
        self.pick_pos_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        pos_row = QHBoxLayout()
        pos_row.setSpacing(8)
        xy_box = QVBoxLayout()
        xy_box.setSpacing(6)
        x_lay = QHBoxLayout()
        x_lay.addWidget(QLabel("X:"))
        x_lay.addWidget(self.pos_x_spin)
        y_lay = QHBoxLayout()
        y_lay.addWidget(QLabel("Y:"))
        y_lay.addWidget(self.pos_y_spin)
        xy_box.addLayout(x_lay)
        xy_box.addLayout(y_lay)
        pos_row.addLayout(xy_box, stretch=1)
        pos_row.addWidget(self.pick_pos_btn, 0)

        self.duration_spin = ScrubDoubleSpinBox()
        self.duration_spin.setRange(0.2, 30.0)
        self.duration_spin.setDecimals(2)
        self.duration_spin.setSingleStep(0.1)
        self.duration_spin.setToolTip("Tiempo que permanece visible cada pulsación en pantalla.")
        self.duration_spin.valueChanged.connect(self._on_any_change)
        self.duration_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.anim_style_combo = QComboBox()
        self.anim_style_combo.addItem("Desvanecer (Fade)", "fade")
        self.anim_style_combo.addItem("Zoom", "zoom")
        self.anim_style_combo.addItem("Deslizar (Slide)", "slide")
        self.anim_style_combo.addItem("Rebote (Bounce)", "bounce")
        self.anim_style_combo.addItem("Elástico (Elastic)", "elastic")
        self.anim_style_combo.addItem("Desenfoque (Blur)", "blur")
        self.anim_style_combo.currentIndexChanged.connect(self._on_any_change)

        self.anim_speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.anim_speed_slider.setRange(0, 1000)
        self.anim_speed_spin = ScrubDoubleSpinBox(normal_delta_per_px=0.01, fine_delta_per_px=0.001)
        self.anim_speed_spin.setRange(0.0, 1.0)
        self.anim_speed_spin.setDecimals(3)
        self.anim_speed_spin.setSingleStep(0.05)
        self.anim_speed_spin.setToolTip("Arrastra para ajustar (Shift = precisión fina). Clic simple para escribir.")

        def _sync_speed_from_slider(val: int) -> None:
            with QSignalBlocker(self.anim_speed_spin):
                self.anim_speed_spin.setValue(val / 1000.0)
            self._on_any_change()

        def _sync_speed_from_spin(val: float) -> None:
            with QSignalBlocker(self.anim_speed_slider):
                self.anim_speed_slider.setValue(round(val * 1000))
            self._on_any_change()

        self.anim_speed_slider.valueChanged.connect(_sync_speed_from_slider)
        self.anim_speed_spin.valueChanged.connect(_sync_speed_from_spin)
        self.anim_speed_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        speed_row = QHBoxLayout()
        speed_row.addWidget(self.anim_speed_slider, stretch=1)
        speed_row.addWidget(self.anim_speed_spin)

        self.lbl_pos = QLabel("Posición:")
        self.lbl_duration = QLabel("Duración (s):")
        self.lbl_anim = QLabel("Animación:")
        self.lbl_anim_speed = QLabel("Velocidad de Animación (0-1):")

        self._bind_scrub_label(self.lbl_duration, self.duration_spin)
        self._bind_scrub_label(self.lbl_anim_speed, self.anim_speed_spin)

        kl_grid.addWidget(self.lbl_pos, 0, 0, Qt.AlignmentFlag.AlignTop)
        kl_grid.addLayout(pos_row, 0, 1)
        kl_grid.addWidget(self.lbl_duration, 1, 0)
        kl_grid.addWidget(self.duration_spin, 1, 1)
        kl_grid.addWidget(self.lbl_anim, 2, 0)
        kl_grid.addWidget(self.anim_style_combo, 2, 1)
        kl_grid.addWidget(self.lbl_anim_speed, 3, 0)
        kl_grid.addLayout(speed_row, 3, 1)
        self.sec_key_layout.add_widget(kl_card)

        # 2) Layout del Ratón (formas + variantes de degradado/alfa)
        self.sec_mouse_layout = AccordionSection(
            "appearance.mouse_layout",
            self._tr("appearance.mouse_layout", "Layout del Ratón", "Mouse Layout"),
            expanded=False,
            palette=self._active_palette,
        )
        ml_card = QFrame(self.sec_mouse_layout.body_frame)
        ml_card.setProperty("groupCard", True)
        ml_grid = QGridLayout(ml_card)
        ml_grid.setContentsMargins(10, 8, 10, 8)
        ml_grid.setSpacing(8)

        self.mouse_shape_combo = QComboBox()
        self.mouse_shape_combo.addItem("Circular", "circle")
        self.mouse_shape_combo.addItem("Cuadrado romo", "rounded_square")
        self.mouse_shape_combo.addItem("Cuadrado romo (45°)", "rounded_diamond")
        self.mouse_shape_combo.currentIndexChanged.connect(self._on_any_change)

        self.mouse_variant_combo = QComboBox()
        self.mouse_variant_combo.addItem("Sin degradado", "none")
        self.mouse_variant_combo.addItem("Degradado interior", "inner_gradient")
        self.mouse_variant_combo.addItem("Degradado exterior", "outer_gradient")
        self.mouse_variant_combo.addItem("Degradado dual", "dual_gradient")
        self.mouse_variant_combo.addItem("Relleno", "alpha_fill")
        self.mouse_variant_combo.currentIndexChanged.connect(self._on_any_change)

        self.lbl_mouse_shape = QLabel("Estilo de layout:")
        self.lbl_mouse_variant = QLabel("Variante:")
        ml_grid.addWidget(self.lbl_mouse_shape, 0, 0)
        ml_grid.addWidget(self.mouse_shape_combo, 0, 1)
        ml_grid.addWidget(self.lbl_mouse_variant, 1, 0)
        ml_grid.addWidget(self.mouse_variant_combo, 1, 1)
        self.sec_mouse_layout.add_widget(ml_card)

        self.appearance_accordions.add_section(self.sec_key_layout)
        self.appearance_accordions.add_section(self.sec_mouse_layout)
        self.appearance_accordions.states_changed.connect(self._on_accordions_changed)
        layout.addWidget(self.appearance_accordions)

        # --- Opacidad Global (slider + casillero híbrido) ---
        op_card = QFrame(w)
        op_card.setProperty("groupCard", True)
        op_lay = QHBoxLayout(op_card)
        op_lay.setContentsMargins(10, 8, 10, 8)
        op_lay.setSpacing(8)

        self.lbl_opacity = QLabel("Opacidad global:")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(200, 1000)
        self.opacity_spin = ScrubDoubleSpinBox(normal_delta_per_px=0.01, fine_delta_per_px=0.002)
        self.opacity_spin.setRange(0.2, 1.0)
        self.opacity_spin.setDecimals(2)
        self.opacity_spin.setSingleStep(0.05)
        self.opacity_spin.setToolTip("Arrastra para ajustar (Shift = precisión fina). Clic simple para escribir.")

        def _sync_opacity_from_slider(val: int) -> None:
            with QSignalBlocker(self.opacity_spin):
                self.opacity_spin.setValue(val / 1000.0)
            self._on_any_change()

        def _sync_opacity_from_spin(val: float) -> None:
            with QSignalBlocker(self.opacity_slider):
                self.opacity_slider.setValue(round(val * 1000))
            self._on_any_change()

        self.opacity_slider.valueChanged.connect(_sync_opacity_from_slider)
        self.opacity_spin.valueChanged.connect(_sync_opacity_from_spin)
        self.opacity_spin.value_scrubbed.connect(lambda _: self._on_any_change())
        self._bind_scrub_label(self.lbl_opacity, self.opacity_spin)

        op_lay.addWidget(self.lbl_opacity)
        op_lay.addWidget(self.opacity_slider, stretch=1)
        op_lay.addWidget(self.opacity_spin)
        layout.addWidget(op_card)

        layout.addStretch(1)
        return w

    def _build_keyboard_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)

        filter_enabled = bool(
            self.cfg_mgr.config.get("general", {}).get("shortcut_filter_enabled", False)
        )
        self.sec_shortcut_filter = AccordionSection(
            "keyboard.shortcut_filter",
            self._tr("general.shortcut_filter", "Filtro de atajos de Teclado", "Keyboard shortcut filter"),
            expanded=False,
            enabled_by_toggle=filter_enabled,
            palette=self._active_palette,
        )

        filter_tooltip = self._tr(
            "general.shortcut_filter_tooltip",
            "Filtra las pulsaciones según la configuración de atajos.",
            "Filter keystrokes according to shortcut settings.",
        )

        if ToggleSwitch is not None:
            self.shortcut_filter_chk = ToggleSwitch(
                checked=filter_enabled,
                tooltip=filter_tooltip,
                palette=self._active_palette,
                parent=self.sec_shortcut_filter.header_frame,
            )
            sf_switch = self.shortcut_filter_chk
        else:
            self.shortcut_filter_chk = self._create_toggle_row(
                label="",
                tooltip=filter_tooltip,
                checked=filter_enabled,
                parent=self.sec_shortcut_filter.header_frame,
            )
            lbl_sf = getattr(self.shortcut_filter_chk, "label", None)
            if lbl_sf is not None:
                lbl_sf.setVisible(False)
            sf_switch = getattr(self.shortcut_filter_chk, "switch", self.shortcut_filter_chk)
            sf_switch.setParent(self.sec_shortcut_filter.header_frame)

        sf_switch.setToolTip(filter_tooltip)
        self.shortcut_filter_chk.toggled.connect(self._on_shortcut_filter_toggled)
        self.sec_shortcut_filter.set_header_widget(sf_switch)

        self.ignore_group = QGroupBox("Ignorar Teclas")
        ig_layout = QHBoxLayout(self.ignore_group)
        self.ignore_checks: Dict[str, Any] = {}
        for mod_key, mod_lbl in [
            ("ctrl", "Ctrl"),
            ("shift", "Shift"),
            ("alt", "Alt"),
            ("win", "Win"),
            ("fn", "Fn"),
        ]:
            if ToggleSwitch is not None:
                cb = ToggleSwitch(checked=False, palette=self._active_palette, parent=self.ignore_group)
                row = QWidget(self.ignore_group)
                rl = QHBoxLayout(row)
                rl.setContentsMargins(0, 0, 0, 0)
                rl.setSpacing(4)
                rl.addWidget(cb)
                lbl = QLabel(mod_lbl, row)
                lbl.setProperty("optionLabel", True)
                rl.addWidget(lbl)
                cb.toggled.connect(self._on_any_change)
                self.ignore_checks[mod_key] = cb
                ig_layout.addWidget(row)
            else:
                cb = QCheckBox(mod_lbl)
                cb.toggled.connect(self._on_any_change)
                self.ignore_checks[mod_key] = cb
                ig_layout.addWidget(cb)

        self.sec_shortcut_filter.add_widget(self.ignore_group)

        self.keyboard_accordions = AccordionGroup(exclusive=True, parent=w)

        self.sec_key_type = AccordionSection(
            "keyboard.key_type",
            self._tr("keyboard.key_type", "Tipo de Tecla", "Key Type"),
            expanded=True,
            palette=self._active_palette,
        )

        shape_frame = QFrame(self.sec_key_type.body_frame)
        shape_frame.setProperty("groupCard", True)
        shape_lay = QVBoxLayout(shape_frame)
        shape_lay.setContentsMargins(10, 8, 10, 8)
        shape_lay.setSpacing(6)

        self.lbl_key_shape = QLabel("Forma de tecla:")
        self.lbl_key_shape.setProperty("optionLabel", True)
        shape_lay.addWidget(self.lbl_key_shape)

        if KeyStyleStripWidget is not None:
            self.key_style_strip = KeyStyleStripWidget(self._active_palette, shape_frame)
            self.key_style_strip.style_changed.connect(self._on_key_style_changed)
            self.key_style_combo = None
            shape_lay.addWidget(self.key_style_strip)
        else:
            self.key_style_strip = None
            self.key_style_combo = QComboBox(shape_frame)
            self.key_style_combo.addItem("PBT", "pbt")
            self.key_style_combo.addItem("Portátil", "laptop")
            self.key_style_combo.addItem("Bajo Perfil", "low_profile")
            self.key_style_combo.addItem("Simple", "simple")
            self.key_style_combo.addItem("Master key", "master_key")
            self.key_style_combo.currentIndexChanged.connect(
                lambda _idx: self._on_key_style_changed(self.key_style_combo.currentData() or "simple")
            )
            shape_lay.addWidget(self.key_style_combo)

        self.sec_key_type.add_widget(shape_frame)

        combo_row = QHBoxLayout()
        combo_row.setSpacing(8)
        self.lbl_color_preset = QLabel("Combinación de color:")
        self.lbl_color_preset.setProperty("optionLabel", True)
        self.preset_combo = QComboBox(self.sec_key_type.body_frame)
        for preset_name in COLOR_PRESETS.keys():
            self.preset_combo.addItem(preset_name, preset_name)
        self.preset_combo.currentIndexChanged.connect(self._on_color_preset_selected)
        combo_row.addWidget(self.lbl_color_preset)
        combo_row.addWidget(self.preset_combo, 1)
        self.sec_key_type.add_layout(combo_row)

        # Acordeón 3: Color, Bordes y Fondo
        self.sec_colors_borders = AccordionSection(
            "keyboard.colors_borders_bg",
            self._tr("keyboard.colors_borders_bg", "Color, Bordes y Fondo", "Colors, Borders & Background"),
            expanded=False,
            palette=self._active_palette,
        )

        # 1. Gradiente (interruptor en cabecera que despliega/contrae opciones)
        self.gradient_chk = self._create_switch_widget(
            checked=False,
            tooltip=self._tr("keyboard.gradient", "Activar gradiente", "Enable gradient"),
            parent=self.sec_colors_borders.body_frame,
        )
        self.gradient_chk.toggled.connect(self._on_any_change)

        self.grad_content = QWidget()
        grad_top = QHBoxLayout(self.grad_content)
        grad_top.setContentsMargins(0, 2, 0, 0)
        grad_top.setSpacing(8)

        self.btn_grad_h = GradientDirectionButton("horizontal", self.grad_content)
        self.btn_grad_v = GradientDirectionButton("vertical", self.grad_content)
        self.btn_grad_d = GradientDirectionButton("diagonal", self.grad_content)
        self.btn_grad_h.setToolTip(self._tr("keyboard.grad_h", "Horizontal", "Horizontal"))
        self.btn_grad_v.setToolTip(self._tr("keyboard.grad_v", "Vertical", "Vertical"))
        self.btn_grad_d.setToolTip(self._tr("keyboard.grad_d", "Diagonal", "Diagonal"))
        for b in (self.btn_grad_h, self.btn_grad_v, self.btn_grad_d):
            b.clicked.connect(self._on_grad_dir_clicked)
            grad_top.addWidget(b)

        self.gradient_inverted_chk = QCheckBox(self._tr("keyboard.grad_inv", "Invertido", "Inverted"), self.grad_content)
        self.gradient_inverted_chk.stateChanged.connect(self._on_any_change)
        grad_top.addWidget(self.gradient_inverted_chk)
        grad_top.addStretch(1)

        grad_frame, self.lbl_grad_section = self._build_toggle_subsection(
            self._tr("keyboard.grad_section", "Gradiente", "Gradient"),
            self.gradient_chk,
            self.grad_content,
            parent=self.sec_colors_borders.body_frame,
        )
        self.sec_colors_borders.add_widget(grad_frame)

        # 2. Teclas (con sub-bloque plegable para "Resaltar teclas modificadoras")
        keys_frame = QFrame(self.sec_colors_borders.body_frame)
        keys_frame.setProperty("groupCard", True)
        keys_lay = QVBoxLayout(keys_frame)
        keys_lay.setContentsMargins(10, 8, 10, 8)
        keys_lay.setSpacing(8)

        self.lbl_keys_section = QLabel(self._tr("keyboard.keys_section", "Teclas", "Keys"))
        self.lbl_keys_section.setProperty("optionLabel", True)
        keys_lay.addWidget(self.lbl_keys_section)

        norm_grid = QGridLayout()
        norm_grid.setContentsMargins(0, 0, 0, 0)
        norm_grid.setSpacing(6)

        self.lbl_norm_pri = QLabel(self._tr("keyboard.norm_pri", "Normal primario:", "Normal primary:"))
        self.norm_pri_btn = ColorButton([64, 64, 64, 240], keys_frame)
        self.norm_pri_btn.color_changed.connect(lambda _: self._on_any_change())

        self.lbl_norm_sec = QLabel(self._tr("keyboard.norm_sec", "Normal secundario:", "Normal secondary:"))
        self.norm_sec_btn = ColorButton([33, 33, 33, 245], keys_frame)
        self.norm_sec_btn.color_changed.connect(lambda _: self._on_any_change())

        norm_grid.addWidget(self.lbl_norm_pri, 0, 0)
        norm_grid.addWidget(self.norm_pri_btn, 0, 1)
        norm_grid.addWidget(self.lbl_norm_sec, 0, 2)
        norm_grid.addWidget(self.norm_sec_btn, 0, 3)
        keys_lay.addLayout(norm_grid)

        self.highlight_mods_chk = self._create_switch_widget(
            checked=True,
            tooltip=self._tr("keyboard.highlight_modifiers", "Resaltar teclas Modificadoras", "Highlight Modifiers"),
            parent=keys_frame,
        )
        self.highlight_mods_chk.toggled.connect(self._on_any_change)

        self.mods_content = QWidget()
        mods_grid = QGridLayout(self.mods_content)
        mods_grid.setContentsMargins(0, 2, 0, 0)
        mods_grid.setSpacing(6)

        self.lbl_mod_pri = QLabel(self._tr("keyboard.mod_pri", "Mod. primario:", "Mod. primary:"))
        self.mod_pri_btn = ColorButton([30, 58, 138, 255], self.mods_content)
        self.mod_pri_btn.color_changed.connect(lambda _: self._on_any_change())

        self.lbl_mod_sec = QLabel(self._tr("keyboard.mod_sec", "Mod. secundario:", "Mod. secondary:"))
        self.mod_sec_btn = ColorButton([23, 37, 84, 255], self.mods_content)
        self.mod_sec_btn.color_changed.connect(lambda _: self._on_any_change())

        mods_grid.addWidget(self.lbl_mod_pri, 0, 0)
        mods_grid.addWidget(self.mod_pri_btn, 0, 1)
        mods_grid.addWidget(self.lbl_mod_sec, 0, 2)
        mods_grid.addWidget(self.mod_sec_btn, 0, 3)

        mods_frame, self.lbl_highlight_mods = self._build_toggle_subsection(
            self._tr("keyboard.highlight_modifiers", "Resaltar teclas Modificadoras", "Highlight Modifiers"),
            self.highlight_mods_chk,
            self.mods_content,
            parent=keys_frame,
        )
        keys_lay.addWidget(mods_frame)
        self.sec_colors_borders.add_widget(keys_frame)

        # 3. Borde (interruptor en cabecera que despliega/contrae opciones)
        self.border_enabled_chk = self._create_switch_widget(
            checked=True,
            tooltip=self._tr("keyboard.border_enabled", "Borde habilitado", "Border enabled"),
            parent=self.sec_colors_borders.body_frame,
        )
        self.border_enabled_chk.toggled.connect(self._on_any_change)

        self.border_content = QWidget()
        border_grid = QGridLayout(self.border_content)
        border_grid.setContentsMargins(0, 2, 0, 0)
        border_grid.setSpacing(6)

        self.lbl_border_w = QLabel(self._tr("keyboard.border_width", "Ancho:", "Width:"))
        self.border_width_spin = ScrubDoubleSpinBox(self.border_content, normal_delta_per_px=0.05, fine_delta_per_px=0.01)
        self.border_width_spin.setRange(0.0, 12.0)
        self.border_width_spin.setDecimals(1)
        self.border_width_spin.setSingleStep(0.5)
        self.border_width_spin.valueChanged.connect(self._on_any_change)
        self.border_width_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.lbl_border_r = QLabel(self._tr("keyboard.border_radius", "Radio:", "Radius:"))
        self.border_radius_spin = ScrubDoubleSpinBox(self.border_content, normal_delta_per_px=0.1, fine_delta_per_px=0.02)
        self.border_radius_spin.setRange(0.0, 48.0)
        self.border_radius_spin.setDecimals(1)
        self.border_radius_spin.setSingleStep(1.0)
        self.border_radius_spin.valueChanged.connect(self._on_any_change)
        self.border_radius_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self._bind_scrub_label(self.lbl_border_w, self.border_width_spin)
        self._bind_scrub_label(self.lbl_border_r, self.border_radius_spin)

        border_grid.addWidget(self.lbl_border_w, 0, 0)
        border_grid.addWidget(self.border_width_spin, 0, 1)
        border_grid.addWidget(self.lbl_border_r, 0, 2)
        border_grid.addWidget(self.border_radius_spin, 0, 3)

        self.lbl_border_col = QLabel(self._tr("keyboard.border_color", "Color borde:", "Border color:"))
        self.border_color_btn = ColorButton([68, 68, 68, 255], self.border_content)
        self.border_color_btn.color_changed.connect(lambda _: self._on_any_change())

        self.lbl_mod_border_col = QLabel(self._tr("keyboard.mod_border_color", "Borde mod.:", "Mod. border:"))
        self.mod_border_color_btn = ColorButton([96, 165, 250, 255], self.border_content)
        self.mod_border_color_btn.color_changed.connect(lambda _: self._on_any_change())

        border_grid.addWidget(self.lbl_border_col, 1, 0)
        border_grid.addWidget(self.border_color_btn, 1, 1)
        border_grid.addWidget(self.lbl_mod_border_col, 1, 2)
        border_grid.addWidget(self.mod_border_color_btn, 1, 3)

        border_frame, self.lbl_border_section = self._build_toggle_subsection(
            self._tr("keyboard.border_section", "Borde", "Border"),
            self.border_enabled_chk,
            self.border_content,
            parent=self.sec_colors_borders.body_frame,
        )
        self.sec_colors_borders.add_widget(border_frame)

        # 4. Fondo (interruptor en cabecera que despliega/contrae opciones)
        self.bg_enabled_chk = self._create_switch_widget(
            checked=False,
            tooltip=self._tr("keyboard.background_enabled", "Fondo habilitado", "Background enabled"),
            parent=self.sec_colors_borders.body_frame,
        )
        self.bg_enabled_chk.toggled.connect(self._on_any_change)

        self.bg_content = QWidget()
        bg_row = QHBoxLayout(self.bg_content)
        bg_row.setContentsMargins(0, 2, 0, 0)
        bg_row.setSpacing(8)
        self.bg_color_btn = ColorButton([0, 0, 0, 120], self.bg_content)
        self.bg_color_btn.color_changed.connect(lambda _: self._on_any_change())
        bg_row.addWidget(self.bg_color_btn, 1)

        bg_frame, self.lbl_bg_section = self._build_toggle_subsection(
            self._tr("keyboard.bg_section", "Color de fondo", "Background color"),
            self.bg_enabled_chk,
            self.bg_content,
            parent=self.sec_colors_borders.body_frame,
        )
        self.sec_colors_borders.add_widget(bg_frame)

        # Acordeón 4: Texto y Diseño
        self.sec_text_layout = AccordionSection(
            "keyboard.text_layout",
            self._tr("keyboard.text_layout", "Texto y Diseño", "Text & Layout"),
            expanded=False,
            palette=self._active_palette,
        )

        txt_card = QFrame(self.sec_text_layout.body_frame)
        txt_card.setProperty("groupCard", True)
        txt_grid = QGridLayout(txt_card)
        txt_grid.setContentsMargins(10, 8, 10, 8)
        txt_grid.setSpacing(8)

        self.font_size_spin = ScrubSpinBox()
        self.font_size_spin.setRange(12, 96)
        self.font_size_spin.valueChanged.connect(self._on_any_change)
        self.font_size_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.variant_combo = QComboBox()
        self.variant_combo.addItem("Texto Completo", "full")
        self.variant_combo.addItem("Texto Contraído", "contracted")
        self.variant_combo.addItem("Sólo Iconos", "icons_only")
        self.variant_combo.currentIndexChanged.connect(self._on_any_change)

        self.text_color_btn = ColorButton([244, 244, 245, 255])
        self.text_color_btn.color_changed.connect(lambda _: self._on_any_change())

        self.show_icons_chk = self._create_toggle_row("Icono", parent=txt_card)
        self.show_icons_chk.toggled.connect(self._on_any_change)

        self.repeat_count_chk = self._create_toggle_row("Cuenta de pulsaciones", parent=txt_card)
        self.repeat_count_chk.toggled.connect(self._on_any_change)

        self.lbl_font_size = QLabel("Tamaño:")
        self.lbl_variant = QLabel("Variante:")
        self.lbl_text_color = QLabel("Color del Texto:")
        self._bind_scrub_label(self.lbl_font_size, self.font_size_spin)

        txt_grid.addWidget(self.lbl_font_size, 0, 0)
        txt_grid.addWidget(self.font_size_spin, 0, 1)
        txt_grid.addWidget(self.lbl_variant, 1, 0)
        txt_grid.addWidget(self.variant_combo, 1, 1)
        txt_grid.addWidget(self.lbl_text_color, 2, 0)
        txt_grid.addWidget(self.text_color_btn, 2, 1)
        txt_grid.addWidget(self.show_icons_chk, 3, 0)
        txt_grid.addWidget(self.repeat_count_chk, 3, 1)

        self.sec_text_layout.add_widget(txt_card)

        self.keyboard_accordions.add_section(self.sec_key_type)
        self.keyboard_accordions.add_section(self.sec_colors_borders)
        self.keyboard_accordions.add_section(self.sec_text_layout)
        self.keyboard_accordions.states_changed.connect(self._on_accordions_changed)

        layout.addWidget(self.sec_shortcut_filter)
        layout.addWidget(self.keyboard_accordions)
        layout.addStretch(1)
        return w

    def _on_cursor_transparency_slider_changed(self, value: int) -> None:
        val = max(0.0, min(1.0, value / 100.0))
        self.cursor_transparency_val_lbl.setText(f"{val:.2f}")
        self._on_any_change()

    def _on_cursor_transparency_slider_pressed(self) -> None:
        self._adjusting_cursor_transparency = True
        self._on_any_change()

    def _on_cursor_transparency_slider_released(self) -> None:
        self._adjusting_cursor_transparency = False
        self._on_any_change()

    def set_resolved_y_from_overlay(self, y_val: int) -> None:
        self._syncing_ui = True
        try:
            self.pos_y_spin.setValue(int(y_val))
            self.cfg_mgr.config.setdefault("appearance", {})["y"] = int(y_val)
            self.cfg_mgr.save()
        finally:
            self._syncing_ui = False

    def _build_mouse_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Opción independiente: solo controla si se muestran teclas con eventos del ratón en el overlay
        events_enabled_init = bool(self.cfg_mgr.config.get("mouse", {}).get("mouse_events_enabled", True))
        events_card = QFrame(w)
        events_card.setProperty("groupCard", True)
        events_lay = QHBoxLayout(events_card)
        events_lay.setContentsMargins(10, 8, 10, 8)
        events_lay.setSpacing(8)
        self.lbl_mouse_events = QLabel(
            self._tr(
                "mouse.mouse_events_enabled",
                "Mostrar teclas con eventos del ratón",
                "Show mouse event keys",
            ),
            events_card,
        )
        self.lbl_mouse_events.setProperty("optionLabel", True)
        self.mouse_events_chk = self._create_switch_widget(checked=events_enabled_init, parent=events_card)
        self.mouse_events_chk.toggled.connect(self._on_any_change)
        events_lay.addWidget(self.lbl_mouse_events)
        events_lay.addStretch(1)
        events_lay.addWidget(self.mouse_events_chk)
        layout.addWidget(events_card)

        self.mouse_accordions = AccordionGroup(exclusive=True, parent=w)

        # 1) Opciones del aro (con interruptor ON/OFF en cabecera)
        ch_enabled_init = bool(
            self.cfg_mgr.config.get("mouse", {}).get("cursor_highlight", {}).get("enabled", True)
        )
        self.sec_cursor_highlight = AccordionSection(
            "mouse.cursor_highlight",
            self._tr("mouse.ring_options", "Opciones del aro", "Ring options"),
            expanded=True,
            enabled_by_toggle=ch_enabled_init,
            palette=self._active_palette,
        )
        ch_tooltip = self._tr(
            "mouse.cursor_highlight_tooltip",
            "Activa o desactiva el resaltado visual alrededor del cursor.",
            "Enable or disable cursor highlight around the pointer.",
        )
        self.cursor_highlight_enabled_chk = self._create_switch_widget(
            checked=ch_enabled_init,
            tooltip=ch_tooltip,
            parent=self.sec_cursor_highlight.header_frame,
        )
        self.cursor_highlight_enabled_chk.toggled.connect(self._on_cursor_highlight_toggled)
        self.sec_cursor_highlight.set_header_widget(self.cursor_highlight_enabled_chk)

        cur_card = QFrame(self.sec_cursor_highlight.body_frame)
        cur_card.setProperty("groupCard", True)
        cur_grid = QGridLayout(cur_card)
        cur_grid.setContentsMargins(10, 8, 10, 8)
        cur_grid.setSpacing(8)

        self.show_clicks_chk = self._create_switch_widget(checked=True, parent=cur_card)
        self.show_clicks_chk.toggled.connect(self._on_any_change)
        self.lbl_show_clicks = QLabel("Animación con clics", cur_card)
        self.lbl_show_clicks.setProperty("optionLabel", True)
        show_clicks_row = QHBoxLayout()
        show_clicks_row.setContentsMargins(0, 0, 0, 0)
        show_clicks_row.setSpacing(6)
        show_clicks_row.addWidget(self.show_clicks_chk)
        show_clicks_row.addWidget(self.lbl_show_clicks)
        show_clicks_row.addStretch(1)

        self.always_visible_chk = self._create_switch_widget(checked=False, parent=cur_card)
        self.always_visible_chk.toggled.connect(self._on_any_change)
        self.lbl_always_visible = QLabel("Siempre resaltado", cur_card)
        self.lbl_always_visible.setProperty("optionLabel", True)
        always_vis_row = QHBoxLayout()
        always_vis_row.setContentsMargins(0, 0, 0, 0)
        always_vis_row.setSpacing(6)
        always_vis_row.addWidget(self.always_visible_chk)
        always_vis_row.addWidget(self.lbl_always_visible)
        always_vis_row.addStretch(1)

        self.cursor_radius_spin = ScrubSpinBox()
        self.cursor_radius_spin.setRange(8, 120)
        self.cursor_radius_spin.valueChanged.connect(self._on_any_change)
        self.cursor_radius_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.cursor_color_btn = ColorButton([56, 189, 248, 220], cur_card)
        self.cursor_color_btn.color_changed.connect(lambda _: self._on_any_change())

        self._adjusting_cursor_transparency = False
        self.cursor_transparency_slider = QSlider(Qt.Orientation.Horizontal)
        self.cursor_transparency_slider.setRange(0, 100)
        self.cursor_transparency_slider.setSingleStep(1)
        self.cursor_transparency_slider.setPageStep(10)
        self.cursor_transparency_slider.setValue(78)
        self.cursor_transparency_slider.sliderPressed.connect(self._on_cursor_transparency_slider_pressed)
        self.cursor_transparency_slider.sliderReleased.connect(self._on_cursor_transparency_slider_released)
        self.cursor_transparency_slider.valueChanged.connect(self._on_cursor_transparency_slider_changed)

        self.cursor_transparency_val_lbl = QLabel("0.78")
        self.cursor_transparency_val_lbl.setMinimumWidth(38)
        self.cursor_transparency_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        transp_box = QHBoxLayout()
        transp_box.setContentsMargins(0, 0, 0, 0)
        transp_box.setSpacing(8)
        transp_box.addWidget(self.cursor_transparency_slider, 1)
        transp_box.addWidget(self.cursor_transparency_val_lbl)

        self.lbl_cur_size = QLabel("Tamaño (radio):")
        self.lbl_cur_color = QLabel("Color del aro:")
        self.lbl_cur_transparency = QLabel("Transparencia en reposo (0-1):")
        self._bind_scrub_label(self.lbl_cur_size, self.cursor_radius_spin)

        cur_grid.addLayout(show_clicks_row, 0, 0)
        cur_grid.addLayout(always_vis_row, 0, 1)
        cur_grid.addWidget(self.lbl_cur_size, 1, 0)
        cur_grid.addWidget(self.cursor_radius_spin, 1, 1)
        cur_grid.addWidget(self.lbl_cur_color, 2, 0)
        cur_grid.addWidget(self.cursor_color_btn, 2, 1)
        cur_grid.addWidget(self.lbl_cur_transparency, 3, 0)
        cur_grid.addLayout(transp_box, 3, 1)
        self.sec_cursor_highlight.add_widget(cur_card)

        # 2) Indicador de Botones, Rueda y Arrastre
        show_ind_initial = bool(
            self.cfg_mgr.config.get("mouse", {}).get("button_indicator", {}).get("show_indicator", True)
        )
        self.sec_button_indicator = AccordionSection(
            "mouse.button_indicator",
            self._tr(
                "mouse.button_indicator",
                "Indicador de Botones, Rueda y Arrastre",
                "Buttons, Wheel & Drag Indicator",
            ),
            expanded=show_ind_initial,
            enabled_by_toggle=show_ind_initial,
            palette=self._active_palette,
        )
        self.show_indicator_chk = self._create_switch_widget(
            checked=show_ind_initial,
            tooltip=self._tr(
                "mouse.show_indicator_tooltip",
                "Activa o desactiva los indicadores visuales de botones, rueda y arrastre.",
                "Enable or disable visual indicators for buttons, wheel and drag.",
            ),
            parent=self.sec_button_indicator.header_frame,
        )
        self.show_indicator_chk.toggled.connect(self._on_show_indicator_toggled)
        self.sec_button_indicator.set_header_widget(self.show_indicator_chk)

        ind_card = QFrame(self.sec_button_indicator.body_frame)
        ind_card.setProperty("groupCard", True)
        ind_vlay = QVBoxLayout(ind_card)
        ind_vlay.setContentsMargins(10, 8, 10, 8)
        ind_vlay.setSpacing(8)

        flags_row = QHBoxLayout()
        flags_row.setSpacing(12)
        self.keep_indicator_chk = self._create_switch_widget(checked=False, parent=ind_card)
        self.keep_indicator_chk.toggled.connect(self._on_any_change)
        self.lbl_keep_indicator = QLabel("Siempre resaltado", ind_card)
        self.lbl_keep_indicator.setProperty("optionLabel", True)
        flags_row.addWidget(self.keep_indicator_chk)
        flags_row.addWidget(self.lbl_keep_indicator)

        self.show_drag_chk = self._create_switch_widget(checked=True, parent=ind_card)
        self.show_drag_chk.toggled.connect(self._on_any_change)
        self.lbl_show_drag = QLabel("Mostrar acción de Arrastrar", ind_card)
        self.lbl_show_drag.setProperty("optionLabel", True)
        flags_row.addWidget(self.show_drag_chk)
        flags_row.addWidget(self.lbl_show_drag)

        self.show_drag_trail_chk = self._create_switch_widget(checked=True, parent=ind_card)
        self.show_drag_trail_chk.toggled.connect(self._on_any_change)
        self.lbl_show_drag_trail = QLabel("Estela", ind_card)
        self.lbl_show_drag_trail.setProperty("optionLabel", True)
        flags_row.addWidget(self.show_drag_trail_chk)
        flags_row.addWidget(self.lbl_show_drag_trail)
        flags_row.addStretch(1)
        ind_vlay.addLayout(flags_row)

        # Panel dividido: colores a la izquierda, vista previa en vivo a la derecha
        split_lay = QHBoxLayout()
        split_lay.setSpacing(12)

        colors_grid = QGridLayout()
        colors_grid.setContentsMargins(0, 0, 0, 0)
        colors_grid.setSpacing(6)

        self.left_click_color_btn = ColorButton([239, 68, 68, 245], ind_card)
        self.mid_click_color_btn = ColorButton([249, 115, 22, 245], ind_card)
        self.right_click_color_btn = ColorButton([14, 165, 233, 245], ind_card)
        self.wheel_color_btn = ColorButton([132, 204, 22, 245], ind_card)
        self.drag_color_btn = ColorButton([244, 114, 182, 245], ind_card)
        for b in (
            self.left_click_color_btn,
            self.mid_click_color_btn,
            self.right_click_color_btn,
            self.wheel_color_btn,
            self.drag_color_btn,
        ):
            b.color_changed.connect(lambda _: self._on_any_change())

        self.lbl_left_col = QLabel("Botón izquierdo:")
        self.lbl_mid_col = QLabel("Botón central:")
        self.lbl_right_col = QLabel("Botón derecho:")
        self.lbl_wheel_col = QLabel("Color de rueda:")
        self.lbl_drag_col = QLabel("Color al arrastrar:")

        rows = (
            (self.lbl_left_col, self.left_click_color_btn),
            (self.lbl_mid_col, self.mid_click_color_btn),
            (self.lbl_right_col, self.right_click_color_btn),
            (self.lbl_wheel_col, self.wheel_color_btn),
            (self.lbl_drag_col, self.drag_color_btn),
        )
        for r_idx, (lbl, btn) in enumerate(rows):
            colors_grid.addWidget(lbl, r_idx, 0)
            colors_grid.addWidget(btn, r_idx, 1)

        self.mouse_indicator_preview = MouseIndicatorPreview(ind_card)
        split_lay.addLayout(colors_grid, 1)
        split_lay.addWidget(self.mouse_indicator_preview, 0)
        ind_vlay.addLayout(split_lay)

        self.sec_button_indicator.add_widget(ind_card)

        # --- Grupo principal: Resaltar cursor (agrupa Opciones del aro + Indicador) ---
        self.cursor_group_card = QFrame(w)
        self.cursor_group_card.setProperty("subToggleCard", True)
        master_lay = QVBoxLayout(self.cursor_group_card)
        master_lay.setContentsMargins(0, 0, 0, 0)
        master_lay.setSpacing(0)

        master_header = QFrame(self.cursor_group_card)
        master_header.setProperty("subToggleHeader", True)
        mh_lay = QHBoxLayout(master_header)
        mh_lay.setContentsMargins(10, 8, 10, 8)
        mh_lay.setSpacing(8)

        self.lbl_cursor_master = QLabel(
            self._tr("mouse.cursor_highlight", "Resaltar cursor", "Cursor Highlight"),
            master_header,
        )
        self.lbl_cursor_master.setProperty("optionLabel", True)

        self.cursor_master_chk = self._create_switch_widget(
            checked=ch_enabled_init,
            tooltip=self._tr(
                "mouse.cursor_master_tooltip",
                "Enciende o apaga el layout visual completo del cursor y sus indicadores.",
                "Toggle the full visual cursor layout and indicators.",
            ),
            parent=master_header,
        )
        self.cursor_master_chk.toggled.connect(self._on_cursor_master_toggled)

        mh_lay.addWidget(self.lbl_cursor_master)
        mh_lay.addStretch(1)
        mh_lay.addWidget(self.cursor_master_chk)

        self.cursor_master_body = QWidget(self.cursor_group_card)
        mb_lay = QVBoxLayout(self.cursor_master_body)
        mb_lay.setContentsMargins(8, 8, 8, 8)
        mb_lay.setSpacing(8)

        self.mouse_accordions.add_section(self.sec_cursor_highlight)
        self.mouse_accordions.add_section(self.sec_button_indicator)
        self.mouse_accordions.states_changed.connect(self._on_accordions_changed)
        mb_lay.addWidget(self.mouse_accordions)

        master_lay.addWidget(master_header)
        master_lay.addWidget(self.cursor_master_body)


        layout.addWidget(self.cursor_group_card)
        layout.addStretch(1)
        return w

    def _build_about_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("AboutTab")
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        hero_box = QWidget()
        hero_lay = QVBoxLayout(hero_box)
        hero_lay.setContentsMargins(0, 6, 0, 4)
        hero_lay.setSpacing(6)
        hero_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.about_logo = MazKeyLogoWidget()
        self.about_title_lbl = QLabel("MazKey")
        self.about_title_lbl.setFont(QFont("Segoe UI", 28, QFont.Weight.ExtraBold))
        self.about_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.about_ver_lbl = QLabel(f"Versión {APP_VERSION}")
        self.about_ver_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self.about_ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.about_desc_lbl = QLabel("Visualizador de pulsaciones de teclado y acciones de ratón.")
        self.about_desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.about_desc_lbl.setWordWrap(True)

        hero_lay.addWidget(self.about_logo, 0, Qt.AlignmentFlag.AlignCenter)
        hero_lay.addWidget(self.about_title_lbl, 0, Qt.AlignmentFlag.AlignCenter)
        hero_lay.addWidget(self.about_ver_lbl, 0, Qt.AlignmentFlag.AlignCenter)
        hero_lay.addWidget(self.about_desc_lbl, 0, Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(hero_box)

        self.about_dev_grp = QGroupBox("Sobre el Desarrollador")
        self.about_dev_grp.setObjectName("AboutGroup")
        dev_lay = QVBoxLayout(self.about_dev_grp)
        self.about_dev_lbl = QLabel(
            "Creado con enfoque en fluidez visual, bajo consumo y personalización en tiempo real."
        )
        self.about_dev_lbl.setWordWrap(True)
        dev_lay.addWidget(self.about_dev_lbl)

        self.about_comm_grp = QGroupBox("Comunidad MazKey")
        self.about_comm_grp.setObjectName("AboutGroup")
        comm_lay = QVBoxLayout(self.about_comm_grp)
        self.about_comm_lbl = QLabel("Accede al universo MazKey:")
        self.about_comm_lbl.setWordWrap(True)

        comm_btns_lay = QHBoxLayout()
        comm_btns_lay.setSpacing(8)

        self.discord_btn = QToolButton()
        self.github_btn = QToolButton()
        self.youtube_btn = QToolButton()

        for btn, label in (
            (self.discord_btn, "Discord"),
            (self.github_btn, "GitHub"),
            (self.youtube_btn, "YouTube"),
        ):
            btn.setText(label)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setMinimumHeight(76)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.discord_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DISCORD_INVITE_URL)))
        self.github_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_WEB_URL)))
        self.youtube_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(YOUTUBE_CHANNEL_URL)))

        comm_btns_lay.addWidget(self.discord_btn, 1)
        comm_btns_lay.addWidget(self.github_btn, 1)
        comm_btns_lay.addWidget(self.youtube_btn, 1)

        comm_lay.addWidget(self.about_comm_lbl)
        comm_lay.addLayout(comm_btns_lay)

        layout.addWidget(self.about_dev_grp)
        layout.addWidget(self.about_comm_grp)
        layout.addStretch(1)
        return w

    def _populate_languages(self, current_lang: str) -> None:
        prev_sync = self._syncing_ui
        self._syncing_ui = True
        try:
            self.i18n.reload_locales()
            self.lang_combo.blockSignals(True)
            self.lang_combo.clear()
            self.lang_combo.addItem(
                self._tr("common.system_language", "Idioma del sistema", "System language"),
                "system",
            )
            for item in self.i18n.get_available_languages():
                label = item.get("name") or item.get("code")
                code = item.get("code")
                self.lang_combo.addItem(str(label), str(code))

            target = str(current_lang or "system").strip()
            idx = self.lang_combo.findData(
                target,
                int(Qt.ItemDataRole.UserRole),
                Qt.MatchFlag.MatchFixedString,
            )
            if idx < 0:
                target_lower = target.lower()
                for i in range(self.lang_combo.count()):
                    val = str(self.lang_combo.itemData(i) or "").strip().lower()
                    if val == target_lower:
                        idx = i
                        break
            self.lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.lang_combo.blockSignals(False)
            self._syncing_ui = prev_sync

    def _refresh_combo_texts(self, combo: QComboBox, items_tr: List[tuple]) -> None:
        combo.blockSignals(True)
        try:
            for idx, (key, es_txt, en_txt) in enumerate(items_tr):
                if idx < combo.count():
                    combo.setItemText(idx, self._tr(key, es_txt, en_txt))
        finally:
            combo.blockSignals(False)

    def _retranslate_ui(self) -> None:
        lang_cfg = self.lang_combo.currentData() or self.cfg_mgr.config.get("general", {}).get("language", "system")
        self._populate_languages(str(lang_cfg))

        self.tab_buttons["general"].set_label_text(self._tr("tabs.general", "General", "General"))
        self.tab_buttons["appearance"].set_label_text(self._tr("tabs.appearance", "Apariencia", "Appearance"))
        self.tab_buttons["keyboard"].set_label_text(self._tr("tabs.keyboard", "Teclado", "Keyboard"))
        self.tab_buttons["mouse"].set_label_text(self._tr("tabs.mouse", "Ratón", "Mouse"))
        self.about_btn.set_label_text(self._about_label_text())

        self._refresh_reset_tab_label()
        self.reset_all_btn.setText(
            self._tr("common.reset_all", "Restablecer todo", "Reset all")
        )
        self.reset_all_btn.setToolTip(
            self._tr(
                "common.reset_all_tooltip",
                "Restablece toda la configuración de MazKey a sus valores por defecto.",
                "Reset all MazKey settings to their default values.",
            )
        )

        self.lbl_lang.setText(self._tr("general.language", "Idioma:", "Language:"))
        self.lbl_theme.setText(self._tr("general.theme", "Activar modo Oscuro", "Enable Dark Mode"))
        if hasattr(self, "lbl_window_theme"):
            self.lbl_window_theme.setText(
                self._tr("general.window_theme_preset", "Tema predefinido:", "Window theme preset:")
            )
        self._set_toggle_text_and_tooltip(
            self.dark_theme_chk,
            self._tr("general.theme_dark", "Activar tema oscuro", "Enable dark theme"),
            self._tr(
                "general.theme_toggle_tooltip",
                "Activa el tema oscuro (desactivado = tema claro).",
                "Enable dark theme (off = light theme).",
            ),
        )
        self._set_toggle_text_and_tooltip(
            self.shortcut_filter_chk,
            self._tr("general.shortcut_filter", "Filtro de atajos de Teclado", "Keyboard shortcut filter"),
            self._tr(
                "general.shortcut_filter_tooltip",
                "Filtra las pulsaciones según la configuración de atajos.",
                "Filter keystrokes according to shortcut settings.",
            ),
        )
        self.ignore_group.setTitle(self._tr("general.ignore_keys", "Ignorar Teclas", "Ignore Keys"))
        self._set_toggle_text_and_tooltip(
            self.history_enabled_chk,
            self._tr("general.show_history", "Mostrar Historial", "Show History"),
            self._tr(
                "general.show_history_tooltip",
                "Muestra u oculta el historial reciente de pulsaciones.",
                "Show or hide recent keystroke history.",
            ),
        )
        self.lbl_history_orient.setText(self._tr("general.history_orientation", "Disposición:", "Orientation:"))
        self._refresh_combo_texts(
            self.history_orient_combo,
            [
                ("general.history_vertical", "Vertical", "Vertical"),
                ("general.history_horizontal", "Horizontal", "Horizontal"),
            ],
        )
        self.lbl_history_count.setText(
            self._tr("general.history_count", "Cantidad de historial (1-5):", "History count (1-5):")
        )
        self.lbl_toggle_shortcut.setText(
            self._tr("general.toggle_shortcut", "Atajo de teclado de Mazkey:", "Mazkey toggle shortcut:")
        )
        self.toggle_shortcut_edit.refresh_texts()
        self._set_toggle_text_and_tooltip(
            self.pause_fullscreen_chk,
            self._tr("general.pause_fullscreen", "Pausar en ventana a pantalla completa", "Pause in fullscreen window"),
            self._tr(
                "general.pause_fullscreen_tooltip",
                "Desactiva temporalmente la captura cuando hay una app en pantalla completa.",
                "Temporarily pause capture when an app is in fullscreen.",
            ),
        )
        self.lbl_excluded_procs.setText(
            self._tr("general.excluded_processes", "Procesos excluidos:", "Excluded processes:")
        )
        self.excluded_procs_edit.setPlaceholderText(
            self._tr(
                "general.excluded_processes_placeholder",
                "Ej. KeePass.exe, 1Password.exe, Bitwarden.exe",
                "e.g. KeePass.exe, 1Password.exe, Bitwarden.exe",
            )
        )
        self.excluded_procs_help_lbl.setText(self._excluded_procs_help_text())

        if hasattr(self, "general_accordions"):
            titles = {
                "general.ui": self._tr("general.accordion_ui", "Interfaz y tema", "Interface & theme"),
                "general.shortcut": self._tr("general.accordion_shortcut", "Atajo de MazKey", "MazKey shortcut"),
                "general.history": self._tr("general.accordion_history", "Historial en pantalla", "On-screen history"),
                "general.privacy": self._tr("general.accordion_privacy", "Captura y privacidad", "Capture & privacy"),
            }
            for sec_id, text in titles.items():
                sec = self.general_accordions.get_section(sec_id)
                if sec is not None:
                    if hasattr(sec, "set_title"):
                        sec.set_title(text)
                    else:
                        sec.header_btn.setText(f"{'▾' if sec.is_expanded() else '▸'}  {text}")

        if getattr(self, "sec_key_layout", None) is not None:
            self.sec_key_layout.set_title(
                self._tr("appearance.key_layout", "Layout del Teclado", "Keyboard Layout")
            )
        if getattr(self, "sec_mouse_layout", None) is not None:
            self.sec_mouse_layout.set_title(
                self._tr("appearance.mouse_layout", "Layout del Ratón", "Mouse Layout")
            )
        if getattr(self, "monitor_combo", None) is not None and self.monitor_combo.count() > 0:
            self.monitor_combo.setItemText(
                0,
                self._tr("appearance.monitor_all", "0 — Todos los monitores", "0 — All monitors"),
            )
        self.lbl_pos.setText(self._tr("appearance.position", "Posición:", "Position:"))
        pick_label = self._tr(
            "appearance.pick_position",
            "Arrastrar cuadro en pantalla...",
            "Drag box on screen...",
        )
        if "\n" not in pick_label and " " in pick_label:
            words = pick_label.split()
            mid = max(1, len(words) // 2)
            pick_label = " ".join(words[:mid]) + "\n" + " ".join(words[mid:])
        self.pick_pos_btn.setText(pick_label)

        self.lbl_monitor.setText(self._tr("appearance.monitor", "Monitor:", "Monitor:"))
        self.lbl_duration.setText(self._tr("appearance.duration", "Duración (s):", "Duration (s):"))
        self.lbl_anim.setText(self._tr("appearance.animation", "Animación:", "Animation:"))
        self._refresh_combo_texts(
            self.anim_style_combo,
            [
                ("appearance.anim_fade", "Desvanecer (Fade)", "Fade"),
                ("appearance.anim_zoom", "Zoom", "Zoom"),
                ("appearance.anim_slide", "Deslizar (Slide)", "Slide"),
                ("appearance.anim_bounce", "Rebote (Bounce)", "Bounce"),
                ("appearance.anim_elastic", "Elástico (Elastic)", "Elastic"),
                ("appearance.anim_blur", "Desenfoque (Blur)", "Blur"),
            ],
        )
        self.lbl_anim_speed.setText(
            self._tr("appearance.animation_speed", "Velocidad de Animación (0-1):", "Animation Speed (0-1):")
        )
        self.lbl_opacity.setText(self._tr("appearance.opacity", "Opacidad global:", "Global opacity:"))

        if hasattr(self, "sec_key_type") and self.sec_key_type is not None:
            self.sec_key_type.set_title(self._tr("keyboard.key_type", "Tipo de Tecla", "Key Type"))
        self.lbl_key_shape.setText(self._tr("keyboard.shape_short", "Forma de tecla:", "Key shape:"))

        if self.key_style_strip is not None:
            self.key_style_strip.set_labels(
                {
                    "pbt": self._tr("keyboard.shape_pbt", "PBT", "PBT"),
                    "laptop": self._tr("keyboard.shape_laptop", "Portátil", "Laptop"),
                    "low_profile": self._tr("keyboard.shape_low_profile", "Bajo Perfil", "Low Profile"),
                    "simple": self._tr("keyboard.shape_simple", "Simple", "Simple"),
                    "master_key": self._tr("keyboard.shape_master_key", "Master key", "Master key"),
                }
            )
        elif self.key_style_combo is not None:
            self._refresh_combo_texts(
                self.key_style_combo,
                [
                    ("keyboard.shape_pbt", "PBT", "PBT"),
                    ("keyboard.shape_laptop", "Portátil", "Laptop"),
                    ("keyboard.shape_low_profile", "Bajo Perfil", "Low Profile"),
                    ("keyboard.shape_simple", "Simple", "Simple"),
                    ("keyboard.shape_master_key", "Master key", "Master key"),
                ],
            )

        self.lbl_color_preset.setText(self._tr("keyboard.color_preset", "Combinación de color:", "Color preset:"))

        if getattr(self, "sec_text_layout", None) is not None:
            self.sec_text_layout.set_title(
                self._tr("keyboard.text_layout", "Texto y Diseño", "Text & Layout")
            )

        self.lbl_font_size.setText(self._tr("keyboard.font_size", "Tamaño:", "Size:"))
        self.lbl_variant.setText(self._tr("keyboard.variant", "Variante:", "Variant:"))
        self._refresh_combo_texts(
            self.variant_combo,
            [
                ("keyboard.variant_full", "Texto Completo", "Full Text"),
                ("keyboard.variant_contracted", "Texto Contraído", "Contracted Text"),
                ("keyboard.variant_icons_only", "Sólo Iconos", "Icons Only"),
            ],
        )
        self.lbl_text_color.setText(self._tr("keyboard.text_color", "Color del Texto:", "Text Color:"))
        self._set_toggle_text_and_tooltip(
            self.show_icons_chk,
            self._tr("keyboard.show_icons", "Icono", "Icon"),
        )
        self._set_toggle_text_and_tooltip(
            self.repeat_count_chk,
            self._tr("keyboard.repeat_count", "Cuenta de pulsaciones", "Repeat count"),
        )

        if hasattr(self, "sec_colors_borders") and self.sec_colors_borders is not None:
            self.sec_colors_borders.set_title(
                self._tr("keyboard.colors_borders_bg", "Color, Bordes y Fondo", "Colors, Borders & Background")
            )

        if getattr(self, "lbl_grad_section", None) is not None:
            self.lbl_grad_section.setText(self._tr("keyboard.grad_section", "Gradiente", "Gradient"))
        if getattr(self, "lbl_keys_section", None) is not None:
            self.lbl_keys_section.setText(self._tr("keyboard.keys_section", "Teclas", "Keys"))
        if getattr(self, "lbl_highlight_mods", None) is not None:
            self.lbl_highlight_mods.setText(
                self._tr("keyboard.highlight_modifiers", "Resaltar teclas Modificadoras", "Highlight Modifiers")
            )
        if getattr(self, "lbl_border_section", None) is not None:
            self.lbl_border_section.setText(self._tr("keyboard.border_section", "Borde", "Border"))
        if getattr(self, "lbl_bg_section", None) is not None:
            self.lbl_bg_section.setText(self._tr("keyboard.bg_section", "Color de fondo", "Background color"))

        self._set_toggle_text_and_tooltip(
            self.highlight_mods_chk,
            "",
            self._tr("keyboard.highlight_modifiers", "Resaltar teclas Modificadoras", "Highlight Modifiers"),
        )
        self._set_toggle_text_and_tooltip(
            self.gradient_chk,
            "",
            self._tr("keyboard.gradient", "Gradiente", "Gradient"),
        )
        self._set_toggle_text_and_tooltip(
            self.gradient_inverted_chk,
            self._tr("keyboard.gradient_inverted", "Invertido", "Inverted"),
        )
        if hasattr(self, "btn_grad_h"):
            self.btn_grad_h.setToolTip(self._tr("keyboard.grad_h", "Horizontal", "Horizontal"))
        if hasattr(self, "btn_grad_v"):
            self.btn_grad_v.setToolTip(self._tr("keyboard.grad_v", "Vertical", "Vertical"))
        if hasattr(self, "btn_grad_d"):
            self.btn_grad_d.setToolTip(self._tr("keyboard.grad_d", "Diagonal", "Diagonal"))

        if getattr(self, "lbl_norm_pri", None) is not None:
            self.lbl_norm_pri.setText(self._tr("keyboard.norm_pri", "Normal primario:", "Normal primary:"))
        if getattr(self, "lbl_norm_sec", None) is not None:
            self.lbl_norm_sec.setText(self._tr("keyboard.norm_sec", "Normal secundario:", "Normal secondary:"))
        if getattr(self, "lbl_mod_pri", None) is not None:
            self.lbl_mod_pri.setText(self._tr("keyboard.mod_pri", "Mod. primario:", "Mod. primary:"))
        if getattr(self, "lbl_mod_sec", None) is not None:
            self.lbl_mod_sec.setText(self._tr("keyboard.mod_sec", "Mod. secundario:", "Mod. secondary:"))
        if getattr(self, "lbl_border_col", None) is not None:
            self.lbl_border_col.setText(self._tr("keyboard.border_color", "Color borde:", "Border color:"))
        if getattr(self, "lbl_mod_border_col", None) is not None:
            self.lbl_mod_border_col.setText(self._tr("keyboard.mod_border_color", "Borde mod.:", "Mod. border:"))

        self._set_toggle_text_and_tooltip(
            self.border_enabled_chk,
            "",
            self._tr("keyboard.border_enabled", "Borde habilitado", "Border enabled"),
        )
        self.lbl_border_w.setText(self._tr("keyboard.border_width", "Ancho:", "Width:"))
        self.lbl_border_r.setText(self._tr("keyboard.border_radius", "Radio:", "Radius:"))
        self._set_toggle_text_and_tooltip(
            self.bg_enabled_chk,
            "",
            self._tr("keyboard.background_enabled", "Fondo habilitado", "Background enabled"),
        )

        if getattr(self, "lbl_mouse_events", None) is not None:
            self.lbl_mouse_events.setText(
                self._tr(
                    "mouse.mouse_events_enabled",
                    "Mostrar teclas con eventos del ratón",
                    "Show mouse event keys",
                )
            )
        if getattr(self, "lbl_cursor_master", None) is not None:
            self.lbl_cursor_master.setText(
                self._tr("mouse.cursor_highlight", "Resaltar cursor", "Cursor Highlight")
            )
        if getattr(self, "cursor_master_chk", None) is not None:
            self._set_toggle_text_and_tooltip(
                self.cursor_master_chk,
                "",
                self._tr(
                    "mouse.cursor_master_tooltip",
                    "Enciende o apaga el layout visual completo del cursor y sus indicadores.",
                    "Toggle the full visual cursor layout and indicators.",
                ),
            )

        if getattr(self, "sec_cursor_highlight", None) is not None:
            self.sec_cursor_highlight.set_title(
                self._tr("mouse.ring_options", "Opciones del aro", "Ring options")
            )
        if getattr(self, "lbl_show_clicks", None) is not None:
            self.lbl_show_clicks.setText(self._tr("mouse.show_clicks", "Animación con clics", "Show clicks"))
        if getattr(self, "lbl_always_visible", None) is not None:
            self.lbl_always_visible.setText(
                self._tr("mouse.always_visible", "Siempre resaltado", "Always visible")
            )

        self._set_toggle_text_and_tooltip(
            self.show_clicks_chk,
            self._tr("mouse.show_clicks", "Animación con clics", "Show clicks"),
        )
        self._set_toggle_text_and_tooltip(
            self.always_visible_chk,
            self._tr("mouse.always_visible", "Siempre resaltado", "Always visible"),
        )
        self.lbl_cur_size.setText(self._tr("mouse.cursor_radius", "Tamaño (radio):", "Size (radius):"))
        self.lbl_cur_color.setText(self._tr("mouse.cursor_color", "Color del aro:", "Ring color:"))
        self.lbl_cur_transparency.setText(
            self._tr("mouse.cursor_transparency", "Transparencia en reposo (0-1):", "Idle transparency (0-1):")
        )

        if getattr(self, "sec_button_indicator", None) is not None:
            self.sec_button_indicator.set_title(
                self._tr(
                    "mouse.button_indicator",
                    "Indicador de Botones, Rueda y Arrastre",
                    "Buttons, Wheel & Drag Indicator",
                )
            )
        self._set_toggle_text_and_tooltip(
            self.show_indicator_chk,
            "",
            self._tr(
                "mouse.show_indicator_tooltip",
                "Activa o desactiva los indicadores visuales de botones, rueda y arrastre.",
                "Enable or disable visual indicators for buttons, wheel and drag.",
            ),
        )
        if getattr(self, "lbl_keep_indicator", None) is not None:
            self.lbl_keep_indicator.setText(
                self._tr("mouse.keep_indicator", "Siempre resaltado", "Keep Indicator")
            )
        if getattr(self, "lbl_show_drag", None) is not None:
            self.lbl_show_drag.setText(self._tr("mouse.show_drag", "Mostrar acción de Arrastrar", "Drag"))

        self._set_toggle_text_and_tooltip(
            self.keep_indicator_chk,
            self._tr("mouse.keep_indicator", "Siempre resaltado", "Keep Indicator"),
        )
        self._set_toggle_text_and_tooltip(
            self.show_drag_chk,
            self._tr("mouse.show_drag", "Mostrar acción de Arrastrar", "Drag"),
        )
        self.lbl_left_col.setText(self._tr("mouse.left_click_color", "Botón izquierdo:", "Left button:"))
        self.lbl_mid_col.setText(self._tr("mouse.middle_click_color", "Botón central:", "Middle button:"))
        self.lbl_right_col.setText(self._tr("mouse.right_click_color", "Botón derecho:", "Right button:"))
        self.lbl_wheel_col.setText(self._tr("mouse.wheel_color", "Color de rueda:", "Wheel color:"))
        self.lbl_drag_col.setText(self._tr("mouse.drag_color", "Color al arrastrar:", "Drag color:"))

        self.about_ver_lbl.setText(f"{self._tr('about.version', 'Versión', 'Version')} {APP_VERSION}")
        self.about_desc_lbl.setText(
            self._tr(
                "about.description",
                "Visualizador de pulsaciones de teclado y acciones de ratón.",
                "Keystroke and mouse action visualizer.",
            )
        )
        self.about_dev_grp.setTitle(self._tr("about.from_dev", "Sobre el Desarrollador", "About the Developer"))
        self.about_dev_lbl.setText(
            self._tr(
                "about.dev_note",
                "Hola, soy Mazhuka y te presento Mazkey. Esta aplicación has sido creada con enfoque "
                "en fluidez visual, bajo consumo y personalización en tiempo real.\nPuedes encontrarme "
                "dando formación sobre el mundo del modelado 3d en YouTube, sólo tienes que "
                "buscarme 😉\nPara todo lo relacionado con Mazkey tienes más abajo un enlace "
                "a nuestra comunidad de Discord.",
                "Hello, I'm Mazhuka and I present to you Mazkey. This application has been created with "
                "a focus on visual fluidity, low consumption and real-time customization.\nYou can find me "
                "giving training on the world of 3D modeling on YouTube, just look for me 😉\n"
                "For everything related to Mazkey you have a link to our Discord community below.",
            )
        )
        self.about_comm_grp.setTitle(self._tr("about.community", "Comunidad MazKey", "MazKey Community"))
        self.about_comm_lbl.setText(
            self._tr("about.discord_prompt", "Accede al universo MazKey:", "Access the MazKey universe:")
        )
        self.discord_btn.setText(self._tr("about.open_discord", "Discord", "Discord"))
        self.github_btn.setText(self._tr("about.open_github", "GitHub", "GitHub"))
        self.youtube_btn.setText(self._tr("about.open_youtube", "YouTube", "YouTube"))

    def load_from_config(self) -> None:
        self._syncing_ui = True
        try:
            cfg = self.cfg_mgr.config
            gen = cfg["general"]
            app_cfg = cfg["appearance"]
            kb = cfg["keyboard"]
            ms = cfg["mouse"]

            self._populate_languages(gen.get("language", "system"))
            mode = str(gen.get("settings_theme", "light")).lower()
            self._set_toggle_checked(
                self.dark_theme_chk,
                mode == "dark",
                emit_signal=False,
                animate=False,
            )

            ui_cfg = cfg.get("ui", {})
            preset_key = str(ui_cfg.get("window_theme_preset", "mazhuka_studio"))
            w_idx = self.combo_window_theme.findData(preset_key)
            if w_idx < 0:
                w_idx = self.combo_window_theme.findText(preset_key)
            self.combo_window_theme.setCurrentIndex(max(0, w_idx))

            self._set_toggle_checked(
                self.shortcut_filter_chk,
                bool(gen.get("shortcut_filter_enabled", False)),
                emit_signal=False,
                animate=False,
            )
            ig = gen.get("ignore_keys", {})
            for k, cb in self.ignore_checks.items():
                self._set_toggle_checked(cb, bool(ig.get(k, False)), emit_signal=False, animate=False)

            self._set_toggle_checked(
                self.history_enabled_chk,
                bool(gen.get("history_enabled", True)),
                emit_signal=False,
                animate=False,
            )

            filter_enabled = bool(gen.get("shortcut_filter_enabled", False))
            if hasattr(self, "sec_shortcut_filter") and self.sec_shortcut_filter is not None:
                self.sec_shortcut_filter.set_condition_enabled(
                    filter_enabled, collapse_when_disabled=False
                )

            o_idx = self.history_orient_combo.findData(gen.get("history_orientation", "vertical"))
            self.history_orient_combo.setCurrentIndex(max(0, o_idx))
            self.history_count_spin.setValue(int(gen.get("history_count", 4)))
            self.toggle_shortcut_edit.setText(str(gen.get("toggle_shortcut", "Shift+F12")))
            self._set_toggle_checked(
                self.pause_fullscreen_chk,
                bool(gen.get("pause_on_fullscreen", False)),
                emit_signal=False,
                animate=False,
            )
            self.excluded_procs_edit.setText(", ".join(gen.get("excluded_processes", [])))

            self._sync_history_accordion_state(self.history_enabled_chk.isChecked())

            self.pos_x_spin.setValue(int(app_cfg.get("x", 30)))
            self.pos_y_spin.setValue(int(app_cfg.get("y", 900)))

            monitor_val = int(app_cfg.get("monitor_index", 0) or 0)
            m_idx = self.monitor_combo.findData(monitor_val)
            self.monitor_combo.setCurrentIndex(m_idx if m_idx >= 0 else 0)
            with QSignalBlocker(self.monitor_spin):
                self.monitor_spin.setValue(monitor_val)

            self.duration_spin.setValue(float(app_cfg.get("duration_sec", 2.0)))
            a_idx = self.anim_style_combo.findData(app_cfg.get("animation_style", "fade"))
            self.anim_style_combo.setCurrentIndex(max(0, a_idx))

            speed_val = max(0.0, min(1.0, float(app_cfg.get("animation_speed", 0.25))))
            with QSignalBlocker(self.anim_speed_slider), QSignalBlocker(self.anim_speed_spin):
                self.anim_speed_slider.setValue(round(speed_val * 1000))
                self.anim_speed_spin.setValue(speed_val)

            opacity_val = max(0.2, min(1.0, float(app_cfg.get("global_opacity", 1.0))))
            with QSignalBlocker(self.opacity_slider), QSignalBlocker(self.opacity_spin):
                self.opacity_slider.setValue(round(opacity_val * 1000))
                self.opacity_spin.setValue(opacity_val)

            shape_key = str(app_cfg.get("mouse_layout_shape", "circle"))
            sh_idx = self.mouse_shape_combo.findData(shape_key)
            self.mouse_shape_combo.setCurrentIndex(max(0, sh_idx))

            variant_key = str(app_cfg.get("mouse_layout_variant", "none"))
            var_idx = self.mouse_variant_combo.findData(variant_key)
            self.mouse_variant_combo.setCurrentIndex(max(0, var_idx))

            key_style = str(kb.get("key_style", "simple"))
            if self.key_style_strip is not None:
                self.key_style_strip.set_current_key(key_style, emit_signal=False)
            elif self.key_style_combo is not None:
                s_idx = self.key_style_combo.findData(key_style)
                self.key_style_combo.setCurrentIndex(max(0, s_idx))

            saved_preset = kb.get("color_preset")
            matched_preset = saved_preset if saved_preset in COLOR_PRESETS else None
            if matched_preset is None:
                cur_norm = self.norm_pri_btn.rgba()
                cur_txt = self.text_color_btn.rgba()
                for name, pal in COLOR_PRESETS.items():
                    if pal.get("normal_primary") == cur_norm and pal.get("text_color") == cur_txt:
                        matched_preset = name
                        break
            p_idx = self.preset_combo.findData(matched_preset or "Mazhuka")
            self.preset_combo.setCurrentIndex(max(0, p_idx))

            t_cfg = kb.get("text", {})
            self.font_size_spin.setValue(int(t_cfg.get("font_size", 32)))
            v_idx = self.variant_combo.findData(t_cfg.get("variant", "contracted"))
            self.variant_combo.setCurrentIndex(max(0, v_idx))
            self.text_color_btn.set_rgba(t_cfg.get("color", [244, 244, 245, 255]))

            l_cfg = kb.get("layout", {})
            self._set_toggle_checked(self.show_icons_chk, bool(l_cfg.get("show_icons", True)), emit_signal=False, animate=False)
            self._set_toggle_checked(self.repeat_count_chk, bool(l_cfg.get("repeat_count", True)), emit_signal=False, animate=False)

            c_cfg = kb.get("colors", {})
            self._set_toggle_checked(self.highlight_mods_chk, bool(c_cfg.get("highlight_modifiers", True)), emit_signal=False, animate=False)
            self._set_toggle_checked(self.gradient_chk, bool(c_cfg.get("gradient_enabled", False)), emit_signal=False, animate=False)

            g_dir = kb.get("gradient_direction", "vertical")
            self.btn_grad_h.setChecked(g_dir == "horizontal")
            self.btn_grad_v.setChecked(g_dir == "vertical")
            self.btn_grad_d.setChecked(g_dir == "diagonal")
            self._set_toggle_checked(self.gradient_inverted_chk, bool(kb.get("gradient_inverted", False)), emit_signal=False, animate=False)

            self.norm_pri_btn.set_rgba(c_cfg.get("normal_primary", [39, 39, 42, 255]))
            self.norm_sec_btn.set_rgba(c_cfg.get("normal_secondary", [24, 24, 27, 255]))
            self.mod_pri_btn.set_rgba(c_cfg.get("modifier_primary", [30, 58, 138, 255]))
            self.mod_sec_btn.set_rgba(c_cfg.get("modifier_secondary", [23, 37, 84, 255]))

            b_cfg = kb.get("border", {})
            self._set_toggle_checked(self.border_enabled_chk, bool(b_cfg.get("enabled", True)), emit_signal=False, animate=False)
            self.border_width_spin.setValue(float(b_cfg.get("width", 2.0)))
            self.border_radius_spin.setValue(float(b_cfg.get("radius", 8.0)))
            self.border_color_btn.set_rgba(b_cfg.get("color", [113, 113, 122, 255]))
            self.mod_border_color_btn.set_rgba(b_cfg.get("modifier_color", [96, 165, 250, 255]))

            bg_cfg = kb.get("background", {})
            self._set_toggle_checked(self.bg_enabled_chk, bool(bg_cfg.get("enabled", False)), emit_signal=False, animate=False)
            self.bg_color_btn.set_rgba(bg_cfg.get("color", [9, 9, 11, 140]))

            if hasattr(self, "mouse_events_chk"):
                self._set_toggle_checked(
                    self.mouse_events_chk,
                    bool(ms.get("mouse_events_enabled", True)),
                    emit_signal=False,
                    animate=False,
                )

            ch_cfg = ms.get("cursor_highlight", {})
            ch_enabled = bool(ch_cfg.get("enabled", True))
            ring_enabled = bool(ch_cfg.get("ring_enabled", True))
            if hasattr(self, "cursor_master_chk"):
                self._set_toggle_checked(
                    self.cursor_master_chk,
                    ch_enabled,
                    emit_signal=False,
                    animate=False,
                )
            if hasattr(self, "cursor_highlight_enabled_chk"):
                self._set_toggle_checked(
                    self.cursor_highlight_enabled_chk,
                    ring_enabled,
                    emit_signal=False,
                    animate=False,
                )
            if getattr(self, "sec_cursor_highlight", None) is not None:
                self.sec_cursor_highlight.set_condition_enabled(
                    ring_enabled and ch_enabled, collapse_when_disabled=True
                )

            self._set_toggle_checked(self.show_clicks_chk, bool(ch_cfg.get("show_clicks", True)), emit_signal=False, animate=False)
            self._set_toggle_checked(self.always_visible_chk, bool(ch_cfg.get("always_visible", False)), emit_signal=False, animate=False)
            self.cursor_radius_spin.setValue(int(ch_cfg.get("radius", 24)))
            self.cursor_color_btn.set_rgba(ch_cfg.get("color", [56, 189, 248, 220]))
            transp_val = max(0.0, min(1.0, float(ch_cfg.get("transparency", 0.78))))
            self.cursor_transparency_slider.blockSignals(True)
            self.cursor_transparency_slider.setValue(int(round(transp_val * 100)))
            self.cursor_transparency_slider.blockSignals(False)
            self.cursor_transparency_val_lbl.setText(f"{transp_val:.2f}")

            bi_cfg = ms.get("button_indicator", {})
            show_ind = bool(bi_cfg.get("show_indicator", True))
            keep_ind_cfg = bool(bi_cfg.get("keep_indicator", False))
            self._saved_keep_indicator = None if show_ind else keep_ind_cfg
            self._set_toggle_checked(self.show_indicator_chk, show_ind, emit_signal=False, animate=False)
            self._set_toggle_checked(
                self.keep_indicator_chk,
                keep_ind_cfg and show_ind,
                emit_signal=False,
                animate=False,
            )

            sec_ind = getattr(self, "sec_button_indicator", None)
            if sec_ind is not None:
                sec_ind.set_condition_enabled(show_ind, collapse_when_disabled=True)

            self._set_toggle_checked(self.show_drag_chk, bool(bi_cfg.get("show_drag", True)), emit_signal=False, animate=False)
            if hasattr(self, "show_drag_trail_chk"):
                self._set_toggle_checked(
                    self.show_drag_trail_chk,
                    bool(bi_cfg.get("show_drag_trail", True)),
                    emit_signal=False,
                    animate=False,
                )
            self.left_click_color_btn.set_rgba(bi_cfg.get("left_click_color", [239, 68, 68, 245]))
            self.mid_click_color_btn.set_rgba(bi_cfg.get("middle_click_color", [249, 115, 22, 245]))
            self.right_click_color_btn.set_rgba(bi_cfg.get("right_click_color", [14, 165, 233, 245]))
            self.wheel_color_btn.set_rgba(bi_cfg.get("wheel_color", [132, 204, 22, 245]))
            self.drag_color_btn.set_rgba(bi_cfg.get("drag_color", [244, 114, 182, 245]))

            self.i18n.set_language(gen.get("language", "system"))
            self._retranslate_ui()

            accordions_cfg = ui_cfg.get("accordions")
            if isinstance(accordions_cfg, dict):
                if hasattr(self, "general_accordions") and self.general_accordions is not None:
                    self.general_accordions.apply_states(accordions_cfg)
                if hasattr(self, "appearance_accordions") and self.appearance_accordions is not None:
                    self.appearance_accordions.apply_states(accordions_cfg)
                if hasattr(self, "keyboard_accordions") and self.keyboard_accordions is not None:
                    self.keyboard_accordions.apply_states(accordions_cfg)
                if hasattr(self, "mouse_accordions") and self.mouse_accordions is not None:
                    self.mouse_accordions.apply_states(accordions_cfg)

            self._update_dependent_states()
            self._apply_window_theme()
            if hasattr(self, "_sync_mouse_preview"):
                self._sync_mouse_preview()
        finally:
            self._syncing_ui = False

    def _update_dependent_states(self) -> None:
        self.ignore_group.setEnabled(self.shortcut_filter_chk.isChecked())
        hist_on = self.history_enabled_chk.isChecked()
        self.history_orient_combo.setEnabled(hist_on)
        self.history_count_spin.setEnabled(hist_on)

        # 1) "Mostrar teclas con eventos del ratón" NO afecta a cursor_group_card ni a mouse_accordions.
        master_toggle = getattr(self, "cursor_master_chk", None)
        master_on = bool(master_toggle.isChecked()) if master_toggle is not None else True

        master_body = getattr(self, "cursor_master_body", None)
        if master_body is not None:
            master_body.setEnabled(master_on)
            master_body.setVisible(master_on)
        if getattr(self, "mouse_accordions", None) is not None:
            self.mouse_accordions.setEnabled(master_on)
            self.mouse_accordions.setVisible(master_on)

        # 2) Subsección: Opciones del aro (solo gobierna el aro; nunca apaga el bloque 3)
        ch_toggle = getattr(self, "cursor_highlight_enabled_chk", None)
        ch_on = bool(ch_toggle.isChecked()) if ch_toggle is not None else True
        ring_on = ch_on and master_on
        sec_ch = getattr(self, "sec_cursor_highlight", None)
        if sec_ch is not None:
            sec_ch.set_condition_enabled(ring_on, collapse_when_disabled=True)
        for w_ctrl in (
            self.show_clicks_chk,
            self.always_visible_chk,
            self.cursor_radius_spin,
            self.cursor_color_btn,
            self.cursor_transparency_slider,
        ):
            if w_ctrl is not None:
                w_ctrl.setEnabled(ring_on)


        # 3) Subsección: Indicador de Botones, Rueda y Arrastre
        show_ind = self.show_indicator_chk.isChecked()
        ind_effective = show_ind and master_on
        sec_ind = getattr(self, "sec_button_indicator", None)
        if sec_ind is not None:
            sec_ind.set_condition_enabled(ind_effective, collapse_when_disabled=True)
        self.keep_indicator_chk.setEnabled(ind_effective)
        self.show_drag_chk.setEnabled(ind_effective)
        if hasattr(self, "show_drag_trail_chk"):
            self.show_drag_trail_chk.setEnabled(ind_effective)
        for btn in (
            self.left_click_color_btn,
            self.mid_click_color_btn,
            self.right_click_color_btn,
            self.wheel_color_btn,
            self.drag_color_btn,
        ):
            btn.setEnabled(ind_effective)
        if not show_ind:
            if self._saved_keep_indicator is None:
                self._saved_keep_indicator = self.keep_indicator_chk.isChecked()
            if self.keep_indicator_chk.isChecked():
                self._set_toggle_checked(self.keep_indicator_chk, False, emit_signal=False, animate=False)
        elif self._saved_keep_indicator is not None:
            restore_val = self._saved_keep_indicator
            self._saved_keep_indicator = None
            self._set_toggle_checked(self.keep_indicator_chk, restore_val, emit_signal=False, animate=False)

        # Teclado (sin cambios)
        grad_on = self.gradient_chk.isChecked()
        if hasattr(self, "grad_content"):
            self.grad_content.setVisible(grad_on)
        self.btn_grad_h.setEnabled(grad_on)
        self.btn_grad_v.setEnabled(grad_on)
        self.btn_grad_d.setEnabled(grad_on)
        self.gradient_inverted_chk.setEnabled(grad_on)

        mod_on = self.highlight_mods_chk.isChecked()
        if hasattr(self, "mods_content"):
            self.mods_content.setVisible(mod_on)
        self.mod_pri_btn.setEnabled(mod_on)
        self.mod_sec_btn.setEnabled(mod_on)

        b_on = self.border_enabled_chk.isChecked()
        if hasattr(self, "border_content"):
            self.border_content.setVisible(b_on)
        self.border_width_spin.setEnabled(b_on)
        self.border_radius_spin.setEnabled(b_on)
        self.border_color_btn.setEnabled(b_on)
        self.mod_border_color_btn.setEnabled(b_on and mod_on)

        bg_on = self.bg_enabled_chk.isChecked()
        if hasattr(self, "bg_content"):
            self.bg_content.setVisible(bg_on)
        self.bg_color_btn.setEnabled(bg_on)

    def _on_key_style_changed(self, style_key: Any = None) -> None:
        if self._syncing_ui:
            return
        if isinstance(style_key, int):
            key = self.key_style_combo.currentData() if self.key_style_combo is not None else "simple"
        else:
            key = str(style_key or (self.key_style_strip.current_key() if self.key_style_strip is not None else "simple"))

        border = None
        if callable(resolve_key_preset):
            border = resolve_key_preset(key).to_border_dict()
        else:
            preset = STYLE_PRESETS.get(key)
            border = preset.get("border") if isinstance(preset, dict) else None

        if isinstance(border, dict):
            self._syncing_ui = True
            try:
                if "enabled" in border:
                    self._set_toggle_checked(
                        self.border_enabled_chk, bool(border["enabled"]), emit_signal=False, animate=False
                    )
                if "width" in border:
                    self.border_width_spin.setValue(float(border["width"]))
                if "radius" in border:
                    self.border_radius_spin.setValue(float(border["radius"]))
            finally:
                self._syncing_ui = False
        self._on_any_change()

    def _on_color_preset_selected(self, _index: int) -> None:
        if self._syncing_ui:
            return
        name = self.preset_combo.currentData()
        pal = COLOR_PRESETS.get(name)
        if not pal:
            return
        self._syncing_ui = True
        self.norm_pri_btn.set_rgba(pal["normal_primary"])
        self.norm_sec_btn.set_rgba(pal["normal_secondary"])
        self.mod_pri_btn.set_rgba(pal["modifier_primary"])
        self.mod_sec_btn.set_rgba(pal["modifier_secondary"])
        self.border_color_btn.set_rgba(pal["border_color"])
        self.mod_border_color_btn.set_rgba(pal["modifier_border_color"])
        self.text_color_btn.set_rgba(pal["text_color"])
        self._syncing_ui = False
        self._on_any_change()

        inverted = bool(getattr(self, "gradient_inverted_chk", None) and self.gradient_inverted_chk.isChecked())
        accent = getattr(self._active_palette, "accent", "#F9D801") if self._active_palette else "#F9D801"
        dark = bool(getattr(self, "_is_dark", True))
        for attr in ("btn_grad_h", "btn_grad_v", "btn_grad_d"):
            btn = getattr(self, attr, None)
            if btn is not None and hasattr(btn, "set_gradient_state"):
                btn.set_gradient_state(inverted, accent_hex=accent, dark=dark)

    def _target_screen_geometry(self, monitor_index: int) -> QRect:
        screens = QApplication.screens()
        if screens and 0 <= monitor_index < len(screens):
            return screens[monitor_index].geometry()
        primary = QApplication.primaryScreen()
        return primary.geometry() if primary else QRect(0, 0, 1920, 1080)

    def _compute_overlay_slot_geometry(self) -> tuple[QRect, QRect, int, int]:
        cfg = self._collect_into_config()
        gen_cfg = cfg.get("general", {})
        app_cfg = cfg.get("appearance", {})

        mon_rect = self._target_screen_geometry(int(app_cfg.get("monitor_index", 0)))
        rel_x = int(app_cfg.get("x", 30))
        rel_y = int(app_cfg.get("y", 900))

        renderer = KeyRenderer(cfg)
        sample_ev = SimpleNamespace(
            kind="key",
            label_full="Ctrl + Shift + Space",
            label_contracted="Ctrl + Shift + Space",
            icon="␣",
            modifiers=["Ctrl", "Shift"],
            is_modifier_only=False,
        )
        raw_w, raw_h = renderer.measure_size(sample_ev)
        cap_w, cap_h = float(max(84, raw_w)), float(max(56, raw_h))

        max_rows = 1 if not bool(gen_cfg.get("history_enabled", True)) else max(
            1, min(5, int(gen_cfg.get("history_count", 4)))
        )
        orientation = str(gen_cfg.get("history_orientation", "vertical")).lower()
        spacing = 10
        margin = 12
        pad = margin * 2

        max_avail_w = max(320, mon_rect.width() - 24)
        max_avail_h = max(96, mon_rect.height() - 24)

        abs_x = mon_rect.x() + rel_x
        base_y = mon_rect.y() + rel_y

        bottom_pad = 2
        if orientation != "horizontal":
            single_row_h = int(cap_h) + pad
            max_base_y = mon_rect.bottom() - bottom_pad - single_row_h
            if base_y > max_base_y:
                base_y = max(mon_rect.top() + bottom_pad, max_base_y)

        if orientation == "horizontal":
            desired_w = int(cap_w * max_rows + spacing * max(0, max_rows - 1) + pad)
            width = min(max_avail_w, max(320, desired_w))
            cols_per_row = max(1, (width - pad + spacing) // max(1, int(cap_w + spacing)))
            num_rows = max(1, (max_rows + cols_per_row - 1) // cols_per_row)
            desired_h = int(num_rows * cap_h + max(0, num_rows - 1) * spacing + pad)
            height = min(max_avail_h, max(96, desired_h))
            abs_y = base_y
        else:
            width = min(max_avail_w, max(280, int(cap_w + pad)))
            desired_h = int(max_rows * cap_h + max(0, max_rows - 1) * spacing + pad)
            height = min(max_avail_h, max(96, desired_h))
            abs_y = base_y + int(cap_h) + margin - height

        if abs_x + width > mon_rect.right() - bottom_pad:
            abs_x = max(mon_rect.left() + bottom_pad, mon_rect.right() - width - bottom_pad)
        if abs_x < mon_rect.left() + bottom_pad:
            abs_x = mon_rect.left() + bottom_pad

        if abs_y < mon_rect.top() + bottom_pad:
            abs_y = mon_rect.top() + bottom_pad

        slot_w = int(min(cap_w, max(84, width - pad)))
        slot_h = int(min(cap_h, max(56, height - pad)))
        slot_x = abs_x + margin
        if orientation == "horizontal":
            slot_y = abs_y + margin
        else:
            latest_slot_y = float(height - margin) - cap_h
            slot_y = abs_y + int(latest_slot_y)

        effective_rel_x = abs_x - mon_rect.x()
        effective_rel_y = base_y - mon_rect.y()
        return QRect(slot_x, slot_y, slot_w, slot_h), mon_rect, effective_rel_x, effective_rel_y

    def set_overlay_window(self, overlay: Optional[QWidget]) -> None:
        self._overlay_window = overlay

    def _start_position_picker(self) -> None:
        if self._picker is not None:
            self._picker.close()

        self._picker_orig_x = int(self.pos_x_spin.value())
        self._picker_orig_y = int(self.pos_y_spin.value())

        overlay = getattr(self, "_overlay_window", None)
        margin = 12
        if overlay is not None and hasattr(overlay, "current_key_screen_rect"):
            slot_rect = overlay.current_key_screen_rect()
            mon_rect = (
                overlay._target_screen_geometry()
                if hasattr(overlay, "_target_screen_geometry")
                else self._target_screen_geometry(int(self.monitor_combo.currentData() or 0))
            )
            if str(self.history_orient_combo.currentData() or "vertical").lower() == "horizontal":
                base_x = overlay.x() + margin
                base_y = overlay.y() + margin
                slot_rect = QRect(base_x, base_y, slot_rect.width(), slot_rect.height())
                eff_rel_x = base_x - margin - mon_rect.x()
                eff_rel_y = base_y - margin - mon_rect.y()
            else:
                eff_rel_x = slot_rect.x() - margin - mon_rect.x()
                eff_rel_y = self._picker_orig_y
        else:
            slot_rect, mon_rect, eff_rel_x, eff_rel_y = self._compute_overlay_slot_geometry()

        hint = self._tr(
            "appearance.picker_hint",
            "Arrastra y suelta (Esc = cancelar)",
            "Drag and drop (Esc = cancel)",
        )
        self._picker = PositionPickerOverlay(
            slot_rect=slot_rect,
            mon_rect=mon_rect,
            rel_x=eff_rel_x,
            rel_y=eff_rel_y,
            hint_text=hint,
        )
        self._picker.position_preview.connect(self._on_picker_preview)
        self._picker.position_committed.connect(self._on_picker_committed)
        self._picker.cancelled.connect(self._on_picker_cancelled)
        self._picker.show()
        self._picker.raise_()
        self._picker.activateWindow()
        self._picker.setFocus()

    def _on_picker_preview(self, x: int, y: int) -> None:
        self._syncing_ui = True
        self.pos_x_spin.setValue(x)
        self.pos_y_spin.setValue(y)
        self._syncing_ui = False

    def _on_picker_committed(self, x: int, y: int) -> None:
        self._syncing_ui = True
        self.pos_x_spin.setValue(x)
        self.pos_y_spin.setValue(y)
        self._syncing_ui = False
        self._on_any_change()

    def _on_picker_cancelled(self) -> None:
        self._syncing_ui = True
        self.pos_x_spin.setValue(self._picker_orig_x)
        self.pos_y_spin.setValue(self._picker_orig_y)
        self._syncing_ui = False

    def _selected_gradient_direction(self) -> str:
        if self.btn_grad_h.isChecked():
            return "horizontal"
        if self.btn_grad_d.isChecked():
            return "diagonal"
        return "vertical"

    def _collect_into_config(self) -> Dict[str, Any]:
        cfg = self.cfg_mgr.config
        gen = cfg["general"]
        app_cfg = cfg["appearance"]
        kb = cfg["keyboard"]
        ms = cfg["mouse"]

        gen["language"] = self.lang_combo.currentData() or "system"
        gen["settings_theme"] = "dark" if self.dark_theme_chk.isChecked() else "light"
        gen["shortcut_filter_enabled"] = self.shortcut_filter_chk.isChecked()
        for k, cb in self.ignore_checks.items():
            gen["ignore_keys"][k] = cb.isChecked()

        gen["history_enabled"] = self.history_enabled_chk.isChecked()
        gen["history_orientation"] = self.history_orient_combo.currentData() or "vertical"
        gen["history_count"] = int(self.history_count_spin.value())
        gen["toggle_shortcut"] = self.toggle_shortcut_edit.text().strip() or "Shift+F12"
        gen["pause_on_fullscreen"] = self.pause_fullscreen_chk.isChecked()
        gen["excluded_processes"] = [
            p.strip() for p in self.excluded_procs_edit.text().split(",") if p.strip()
        ]

        ui_cfg = cfg.setdefault("ui", {})
        ui_cfg["window_theme_preset"] = (
            self.combo_window_theme.currentData()
            or self.combo_window_theme.currentText()
            or "mazhuka_studio"
        )

        mon_data = self.monitor_combo.currentData()
        monitor_val = int(mon_data) if mon_data is not None else 0
        with QSignalBlocker(self.monitor_spin):
            self.monitor_spin.setValue(monitor_val)

        app_cfg["x"] = int(self.pos_x_spin.value())
        app_cfg["y"] = int(self.pos_y_spin.value())
        app_cfg["monitor_index"] = monitor_val
        app_cfg["duration_sec"] = float(self.duration_spin.value())
        app_cfg["animation_style"] = self.anim_style_combo.currentData() or "fade"
        app_cfg["animation_speed"] = float(self.anim_speed_spin.value())
        app_cfg["global_opacity"] = float(self.opacity_spin.value())
        app_cfg["mouse_layout_shape"] = self.mouse_shape_combo.currentData() or "circle"
        app_cfg["mouse_layout_variant"] = self.mouse_variant_combo.currentData() or "none"

        if self.key_style_strip is not None:
            kb["key_style"] = self.key_style_strip.current_key()
        elif self.key_style_combo is not None:
            kb["key_style"] = self.key_style_combo.currentData() or "simple"
        else:
            kb["key_style"] = "simple"

        kb["color_preset"] = self.preset_combo.currentData() or "Mazhuka"
        kb["gradient_direction"] = self._selected_gradient_direction()
        kb["gradient_inverted"] = self.gradient_inverted_chk.isChecked()

        kb["text"]["font_size"] = int(self.font_size_spin.value())
        kb["text"]["variant"] = self.variant_combo.currentData() or "contracted"
        kb["text"]["color"] = self.text_color_btn.rgba()
        kb["layout"]["show_icons"] = self.show_icons_chk.isChecked()
        kb["layout"]["repeat_count"] = self.repeat_count_chk.isChecked()

        kb["colors"]["highlight_modifiers"] = self.highlight_mods_chk.isChecked()
        kb["colors"]["gradient_enabled"] = self.gradient_chk.isChecked()
        kb["colors"]["normal_primary"] = self.norm_pri_btn.rgba()
        kb["colors"]["normal_secondary"] = self.norm_sec_btn.rgba()
        kb["colors"]["modifier_primary"] = self.mod_pri_btn.rgba()
        kb["colors"]["modifier_secondary"] = self.mod_sec_btn.rgba()

        kb["border"]["enabled"] = self.border_enabled_chk.isChecked()
        kb["border"]["width"] = float(self.border_width_spin.value())
        kb["border"]["radius"] = float(self.border_radius_spin.value())
        kb["border"]["color"] = self.border_color_btn.rgba()
        kb["border"]["modifier_color"] = self.mod_border_color_btn.rgba()

        kb["background"]["enabled"] = self.bg_enabled_chk.isChecked()
        kb["background"]["color"] = self.bg_color_btn.rgba()

        ms["cursor_highlight"]["show_clicks"] = self.show_clicks_chk.isChecked()
        ms["cursor_highlight"]["always_visible"] = self.always_visible_chk.isChecked()
        ms["cursor_highlight"]["radius"] = int(self.cursor_radius_spin.value())
        ms["cursor_highlight"]["color"] = self.cursor_color_btn.rgba()
        ms["cursor_highlight"]["transparency"] = round(self.cursor_transparency_slider.value() / 100.0, 2)

        show_ind = self.show_indicator_chk.isChecked()
        ms["button_indicator"]["show_indicator"] = show_ind
        if show_ind:
            ms["button_indicator"]["keep_indicator"] = self.keep_indicator_chk.isChecked()
        elif self._saved_keep_indicator is not None:
            ms["button_indicator"]["keep_indicator"] = bool(self._saved_keep_indicator)
        ms["button_indicator"]["show_drag"] = self.show_drag_chk.isChecked()

        if hasattr(self, "show_drag_trail_chk"):
            ms["button_indicator"]["show_drag_trail"] = self.show_drag_trail_chk.isChecked()
        ms["button_indicator"]["left_click_color"] = self.left_click_color_btn.rgba()
        ms["button_indicator"]["middle_click_color"] = self.mid_click_color_btn.rgba()
        ms["button_indicator"]["right_click_color"] = self.right_click_color_btn.rgba()
        ms["button_indicator"]["wheel_color"] = self.wheel_color_btn.rgba()
        ms["button_indicator"]["drag_color"] = self.drag_color_btn.rgba()
        ms["mouse_events_enabled"] = self.mouse_events_chk.isChecked()
        ch_enabled = (
            self.cursor_master_chk.isChecked()
            if hasattr(self, "cursor_master_chk")
            else True
        )
        ring_enabled = (
            self.cursor_highlight_enabled_chk.isChecked()
            if hasattr(self, "cursor_highlight_enabled_chk")
            else True
        )
        ms["cursor_highlight"]["enabled"] = ch_enabled
        ms["cursor_highlight"]["ring_enabled"] = ring_enabled

        return cfg

    def _sync_history_accordion_state(self, enabled: bool) -> None:
        """Condiciona el acordeón de historial al estado de Mostrar Historial."""
        accordions = getattr(self, "general_accordions", None)
        if accordions is None:
            return
        sec = accordions.get_section("general.history")
        if sec is not None:
            sec.set_condition_enabled(bool(enabled), collapse_when_disabled=False)

    def _on_history_toggled(self, checked: bool) -> None:
        """Actualiza la dependencia del acordeón de historial y propaga el cambio."""
        self._sync_history_accordion_state(checked)
        self._on_any_change()

    def _on_shortcut_filter_toggled(self, checked: bool) -> None:
        """Habilita el contenido del filtro y despliega el acordeón si se activa."""
        if hasattr(self, "sec_shortcut_filter") and self.sec_shortcut_filter is not None:
            self.sec_shortcut_filter.set_condition_enabled(
                bool(checked), collapse_when_disabled=False
            )
            if checked and not self.sec_shortcut_filter.is_expanded():
                self.sec_shortcut_filter.set_expanded(True)
        self._update_dependent_states()
        self._on_any_change()

    def _on_show_indicator_toggled(self, checked: bool) -> None:
        """Contraer/inhabilitar o expandir/habilitar el acordeón del indicador de ratón."""
        sec = getattr(self, "sec_button_indicator", None)
        if sec is not None:
            sec.set_condition_enabled(bool(checked), collapse_when_disabled=True)
            if checked and not sec.is_expanded():
                sec.set_expanded(True)
        self._update_dependent_states()
        self._on_any_change()

    def _on_cursor_master_toggled(self, checked: bool) -> None:
        """Activa/desactiva el grupo visual de Resaltar cursor sin tocar mouse_events_enabled."""
        if self._syncing_ui:
            return
        self._update_dependent_states()
        self._on_any_change()

    def _on_cursor_highlight_toggled(self, checked: bool) -> None:
        sec = getattr(self, "sec_cursor_highlight", None)
        if sec is not None:
            sec.set_condition_enabled(bool(checked), collapse_when_disabled=True)
            if checked and not sec.is_expanded():
                sec.set_expanded(True)
        self._update_dependent_states()
        self._on_any_change()

    def _sync_mouse_preview(self) -> None:
        preview = getattr(self, "mouse_indicator_preview", None)
        if preview is None:
            return
        shape = self.mouse_shape_combo.currentData() if hasattr(self, "mouse_shape_combo") else "circle"
        variant = self.mouse_variant_combo.currentData() if hasattr(self, "mouse_variant_combo") else "none"
        ring_col = rgba_to_qcolor(self.cursor_color_btn.rgba()) if hasattr(self, "cursor_color_btn") else QColor(56, 189, 248, 220)
        preview.set_state(
            shape=str(shape or "circle"),
            variant=str(variant or "none"),
            ring_color=ring_col,
            colors={
                "left": rgba_to_qcolor(self.left_click_color_btn.rgba()),
                "middle": rgba_to_qcolor(self.mid_click_color_btn.rgba()),
                "right": rgba_to_qcolor(self.right_click_color_btn.rgba()),
                "wheel": rgba_to_qcolor(self.wheel_color_btn.rgba()),
                "drag": rgba_to_qcolor(self.drag_color_btn.rgba()),
            },
        )

    def _on_accordions_changed(self, states: Dict[str, bool]) -> None:
        """Persiste el estado abierto/cerrado de los acordeones en config['ui']['accordions']."""
        if self._syncing_ui:
            return
        ui_cfg = self.cfg_mgr.config.setdefault("ui", {})
        merged = dict(ui_cfg.get("accordions") or {})
        merged.update(states)
        ui_cfg["accordions"] = merged
        self.cfg_mgr.save()

    def _on_grad_dir_clicked(self) -> None:
        sender = self.sender()
        buttons = (
            getattr(self, "btn_grad_h", None),
            getattr(self, "btn_grad_v", None),
            getattr(self, "btn_grad_d", None),
        )
        for btn in buttons:
            if btn is None:
                continue
            btn.blockSignals(True)
            btn.setChecked(btn is sender)
            btn.blockSignals(False)

        inverted = bool(
            getattr(self, "gradient_inverted_chk", None)
            and self.gradient_inverted_chk.isChecked()
        )
        accent = (
            getattr(self._active_palette, "accent", "#F9D801")
            if getattr(self, "_active_palette", None)
            else "#F9D801"
        )
        dark = bool(getattr(self, "_is_dark", True))
        for btn in buttons:
            if btn is not None and hasattr(btn, "set_gradient_state"):
                btn.set_gradient_state(inverted, accent_hex=accent, dark=dark)

        self._on_any_change()

    def _on_any_change(self) -> None:
        if self._syncing_ui:
            return
        self._update_dependent_states()
        cfg = self._collect_into_config()
        self.cfg_mgr.save()
        self.i18n.set_language(cfg["general"].get("language", "system"))
        self._retranslate_ui()
        self._apply_window_theme()
        self.config_changed.emit(cfg)

    def _on_reset_current_tab(self) -> None:
        tab_key = self._current_tab_key()
        if tab_key == "about":
            return
        if self.cfg_mgr.reset_tab(tab_key, save_immediately=False):
            if tab_key == "appearance":
                overlay = getattr(self, "_overlay_window", None)
                if overlay is not None and hasattr(overlay, "commit_reset_appearance_with_fade"):
                    resolved_y = overlay.commit_reset_appearance_with_fade(self.cfg_mgr.config)
                    self.cfg_mgr.config["appearance"]["y"] = int(resolved_y)
                    self.cfg_mgr.save()
                    self.load_from_config()
                    self.i18n.set_language(self.cfg_mgr.config["general"].get("language", "system"))
                    self.config_changed.emit(self.cfg_mgr.config)
                    return

            self.cfg_mgr.save()
            self.load_from_config()
            self.i18n.set_language(self.cfg_mgr.config["general"].get("language", "system"))
            self.config_changed.emit(self.cfg_mgr.config)

    def _on_reset_all_config(self) -> None:
        title = self._tr("common.reset_all_title", "Restablecer configuración", "Reset settings")
        msg = self._tr(
            "common.reset_all_confirm",
            "¿Seguro que quieres revertir TODOS los ajustes a sus valores por defecto?\n"
            "Esta acción no se puede deshacer.",
            "Are you sure you want to revert ALL settings to their default values?\n"
            "This action cannot be undone.",
        )

        reply = QMessageBox.question(
            self,
            title,
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if hasattr(self.cfg_mgr, "reset_all") and callable(self.cfg_mgr.reset_all):
            self.cfg_mgr.reset_all(save_immediately=False)
        else:
            for tab_key in ("general", "appearance", "keyboard", "mouse"):
                if hasattr(self.cfg_mgr, "reset_tab"):
                    self.cfg_mgr.reset_tab(tab_key, save_immediately=False)

        self.cfg_mgr.save()
        self.load_from_config()
        self.i18n.set_language(self.cfg_mgr.config.get("general", {}).get("language", "system"))
        self.config_changed.emit(self.cfg_mgr.config)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.preview_active_changed.emit(True)

    def closeEvent(self, event) -> None:
        if self._picker is not None:
            self._picker.close()
        self.preview_active_changed.emit(False)
        super().closeEvent(event)
