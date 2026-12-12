import sys
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from event_model import VisualEvent
from key_renderer import KeyRenderer

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPen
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
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config_manager import COLOR_PRESETS, STYLE_PRESETS, ConfigManager
from i18n_manager import I18nManager
from key_renderer import rgba_to_qcolor

APP_VERSION = "1.2.0-beta"
DISCORD_INVITE_URL = "https://discord.gg/KaQ8VeV4zz"
GITHUB_WEB_URL = "[https://mazhuka3d.github.io/mazkey/](https://mazhuka3d.github.io/mazkey/)"
YOUTUBE_CHANNEL_URL = "[https://www.youtube.com/@Mazkey-oficial](https://www.youtube.com/@Mazkey-oficial)"

def _detect_system_dark() -> bool:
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


class ScrubSpinBox(QSpinBox):
    """Permite arrastrar en cualquier punto del cuadro (Shift = precisión fina) y editar al clic simple."""

    value_scrubbed = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None, fine_step: int = 1):
        super().__init__(parent)
        self.fine_step = max(1, fine_step)
        self._potential_drag = False
        self._dragging = False
        self._press_x = 0
        self._last_x = 0
        self._accum = 0.0
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        if self.lineEdit():
            self.lineEdit().setCursor(Qt.CursorShape.SizeHorCursor)
            self.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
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

    def _handle_press(self, gx: int) -> None:
        self._potential_drag = True
        self._dragging = False
        self._press_x = gx
        self._last_x = gx
        self._accum = 0.0

    def _handle_move(self, gx: int, modifiers: Qt.KeyboardModifier) -> bool:
        if not self._potential_drag:
            return False
        if not self._dragging and abs(gx - self._press_x) >= 4:
            self._dragging = True
            self._last_x = gx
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
        self._potential_drag = False
        self._dragging = False
        self._accum = 0.0


class ScrubDoubleSpinBox(QDoubleSpinBox):
    """Permite arrastrar en cualquier punto del cuadro (Shift = precisión fina) y editar al clic simple."""

    value_scrubbed = Signal(float)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        normal_delta_per_px: float = 0.025,
        fine_delta_per_px: float = 0.0025,
    ):
        super().__init__(parent)
        self.normal_delta_per_px = normal_delta_per_px
        self.fine_delta_per_px = fine_delta_per_px
        self._potential_drag = False
        self._dragging = False
        self._press_x = 0
        self._last_x = 0
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        if self.lineEdit():
            self.lineEdit().setCursor(Qt.CursorShape.SizeHorCursor)
            self.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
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

    def _handle_press(self, gx: int) -> None:
        self._potential_drag = True
        self._dragging = False
        self._press_x = gx
        self._last_x = gx

    def _handle_move(self, gx: int, modifiers: Qt.KeyboardModifier) -> bool:
        if not self._potential_drag:
            return False
        if not self._dragging and abs(gx - self._press_x) >= 4:
            self._dragging = True
            self._last_x = gx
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
        self._potential_drag = False
        self._dragging = False


class ShortcutCaptureEdit(QLineEdit):
    """Captura combinaciones de teclas o una tecla individual con feedback visual de foco."""

    shortcut_captured = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None, i18n: Optional[I18nManager] = None):
        super().__init__(parent)
        self._i18n = i18n
        self._saved_shortcut: str = ""
        self._dark_theme: bool = True
        self.setFont(QFont("Segoe UI", 10))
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
    """Botón gráfico sin texto que dibuja la dirección del gradiente."""

    def __init__(self, mode: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.mode = mode  # "horizontal" | "vertical" | "diagonal"
        self.setCheckable(True)
        self.setFixedSize(48, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRect(1, 1, self.width() - 2, self.height() - 2)
        bg = QColor(59, 130, 246, 200) if self.isChecked() else QColor(100, 116, 139, 120)
        border = QColor(147, 197, 253, 250) if self.isChecked() else QColor(148, 163, 184, 160)

        painter.setBrush(bg)
        painter.setPen(QPen(border, 2.0))
        painter.drawRoundedRect(rect, 7, 7)

        painter.setPen(QPen(QColor(255, 255, 255, 250), 2.4))
        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self.mode == "horizontal":
            painter.drawLine(int(cx - 12), int(cy), int(cx + 12), int(cy))
        elif self.mode == "vertical":
            painter.drawLine(int(cx), int(cy - 10), int(cx), int(cy + 10))
        else:
            painter.drawLine(int(cx - 10), int(cy - 8), int(cx + 10), int(cy + 8))


class ColorButton(QPushButton):
    """Casillero de color RGBA con contraste de texto garantizado y selector opaco."""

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
        painter = QPainter(self)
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

        label = f"RGBA({r}, {g}, {b}, {a})"
        f = QFont("Segoe UI", 10, QFont.Weight.Bold)
        painter.setFont(f)

        painter.setPen(halo)
        painter.drawText(rect.adjusted(1.0, 1.0, 1.0, 1.0), Qt.AlignmentFlag.AlignCenter, label)
        painter.setPen(fg)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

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
        self.setMinimumHeight(76)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 6)
        lay.setSpacing(2)

        self.icon_lbl = QLabel(icon)
        self.icon_lbl.setFont(QFont("Segoe UI Symbol", 18))
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.text_lbl = QLabel(text)
        self.text_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        self.text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        lay.addWidget(self.icon_lbl)
        lay.addWidget(self.text_lbl)

    def set_label_text(self, text: str) -> None:
        self.text_lbl.setText(text)

    def apply_tab_theme(self, fg: str, muted: str, sel_bg: str, hover_bg: str) -> None:
        icon_f = QFont("Segoe UI Symbol", 18)
        txt_f = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        self.icon_lbl.setFont(icon_f)
        self.text_lbl.setFont(txt_f)

        checked = self.isChecked()
        icon_color = "#FFFFFF" if checked else fg
        txt_color = "#FFFFFF" if checked else muted

        self.icon_lbl.setStyleSheet(f"background: transparent; border: none; color: {icon_color}; font-size: 18pt;")
        self.text_lbl.setStyleSheet(f"background: transparent; border: none; color: {txt_color}; font-size: 9pt;")
        self.setStyleSheet(
            f"TabNavButton {{ background: transparent; border: none; border-radius: 9px; color: {muted}; font-size: 9pt; }}"
            f"TabNavButton:hover:!checked {{ background-color: {hover_bg}; color: {fg}; }}"
            f"TabNavButton:checked {{ background-color: {sel_bg}; color: #FFFFFF; }}"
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
                "color": pal.get("text_color", [244, 244, 245, 255]),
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
                "color": pal.get("border_color", [113, 113, 122, 255]),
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
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = QRectF(4.0, 4.0, self.width() - 8.0, self.height() - 8.0)
        self._renderer.paint(painter, rect, self._event)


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

        self.setFont(QFont("Segoe UI", 10))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("Mazkey")
        self.resize(870, 730)

        self._build_ui()
        self.load_from_config()
        self._apply_window_theme()

    def paintEvent(self, event) -> None:
        """Pinta el fondo translúcido al ~88% de opacidad sobre lo que haya detrás."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 14.0, 14.0)

        if self._is_dark:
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
        self.win_title_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.win_title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("win_min_btn")
        self.min_btn.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.setFixedSize(32, 28)
        self.min_btn.clicked.connect(self.showMinimized)

        self.max_btn = QPushButton("□")
        self.max_btn.setObjectName("win_max_btn")
        self.max_btn.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.max_btn.setFixedSize(32, 28)
        self.max_btn.clicked.connect(self._toggle_maximize)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("win_close_btn")
        self.close_btn.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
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
        self.nav_panel.setFixedWidth(104)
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
        self.separator.setFrameShape(QFrame.Shape.HLine)
        nav_lay.addWidget(self.separator)

        self.about_btn = TabNavButton("ℹ", self._about_label_text())
        self.nav_group.addButton(self.about_btn)
        self.tab_buttons["about"] = self.about_btn
        self.about_btn.clicked.connect(lambda _checked=False: self._select_tab("about"))
        nav_lay.addWidget(self.about_btn)

        body_lay.addWidget(self.nav_panel)

        self.content_panel = QFrame()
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
        self.scrub_hint_label = QLabel(
            "Arrastra en valores para ajustar (Shift = precisión fina); clic simple para escribir."
        )
        self.scrub_hint_label.setFont(QFont("Segoe UI", 10))
        self.scrub_hint_label.setObjectName("scrub_hint_label")
        self.reset_tab_btn = QPushButton("Revertir a valores por defecto")
        self.reset_tab_btn.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        self.reset_tab_btn.setObjectName("reset_tab_btn")
        self.reset_tab_btn.clicked.connect(self._on_reset_current_tab)

        footer_bar.addWidget(self.scrub_hint_label)
        footer_bar.addStretch(1)
        footer_bar.addWidget(self.reset_tab_btn)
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
        self.reset_tab_btn.setVisible(tab_key != "about")
        for b in self.tab_buttons.values():
            b.apply_tab_theme(
                "#F8FAFC" if self._is_dark else "#0F172A",
                "#CBD5E1" if self._is_dark else "#334155",
                "rgba(59, 130, 246, 190)" if self._is_dark else "rgba(37, 99, 235, 195)",
                "rgba(255, 255, 255, 22)" if self._is_dark else "rgba(15, 23, 42, 16)",
            )

    def _current_tab_key(self) -> str:
        idx = self.stack.currentIndex()
        for k, page_idx in self.page_map.items():
            if page_idx == idx:
                return k
        return "general"

    def _configure_opaque_combos(self, popup_bg: str, popup_fg: str, sel_bg: str) -> None:
        for combo in self.findChildren(QComboBox):
            combo.setFont(QFont("Segoe UI", 10))
            view = combo.view()
            if isinstance(view, QAbstractItemView):
                view.setFont(QFont("Segoe UI", 10))
                view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
                view.setAutoFillBackground(True)
                view.window().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
                view.setStyleSheet(
                    f"QAbstractItemView {{ background-color: {popup_bg}; color: {popup_fg}; font-size: 10.5pt; "
                    f"border: 1px solid #64748B; selection-background-color: {sel_bg}; "
                    f"selection-color: #FFFFFF; padding: 4px; }}"
                )

    def _apply_window_theme(self) -> None:
        mode = self.cfg_mgr.config.get("general", {}).get("settings_theme", "system")
        self._is_dark = _detect_system_dark() if mode == "system" else (mode == "dark")

        for cb in self.findChildren(ColorButton):
            cb.set_panel_theme(self._is_dark)

        if hasattr(self, "toggle_shortcut_edit"):
            self.toggle_shortcut_edit.set_panel_theme(self._is_dark)

        if self._is_dark:
            panel_bg = "rgba(30, 41, 59, 175)"
            nav_bg = "rgba(15, 23, 42, 185)"
            group_bg = "rgba(255, 255, 255, 16)"
            border_col = "rgba(255, 255, 255, 45)"
            chk_border = "#94A3B8"
            chk_hover = "#E2E8F0"
            chk_bg = "#0F172A"
            chk_checked = "#3B82F6"
            fg = "#F8FAFC"
            muted = "#CBD5E1"
            input_bg = "#0F172A"
            hover_bg = "rgba(255, 255, 255, 22)"
            sel_bg = "rgba(59, 130, 246, 190)"
            popup_bg = "#1E293B"
            popup_fg = "#F8FAFC"
            groove_bg = "#334155"
            handle_bg = "#3B82F6"
        else:
            panel_bg = "rgba(255, 255, 255, 175)"
            nav_bg = "rgba(226, 232, 240, 185)"
            group_bg = "rgba(255, 255, 255, 150)"
            border_col = "rgba(15, 23, 42, 42)"
            chk_border = "#475569"
            chk_hover = "#1E293B"
            chk_bg = "#FFFFFF"
            chk_checked = "#2563EB"
            fg = "#0F172A"
            muted = "#334155"
            input_bg = "#FFFFFF"
            hover_bg = "rgba(15, 23, 42, 16)"
            sel_bg = "rgba(37, 99, 235, 195)"
            popup_bg = "#FFFFFF"
            popup_fg = "#0F172A"
            groove_bg = "#CBD5E1"
            handle_bg = "#2563EB"

        self.nav_panel.setStyleSheet(
            f"QFrame {{ background-color: {nav_bg}; border-radius: 12px; border: 1px solid {border_col}; }}"
        )
        self.title_bar.setStyleSheet(
            f"""
            QFrame {{ background: transparent; border: none; }}
            QPushButton#win_min_btn, QPushButton#win_max_btn, QPushButton#win_close_btn {{
                color: {fg};
                background-color: transparent;
                border: 1px solid {border_col};
                border-radius: 6px;
                font-weight: 700;
                font-size: 10pt;
            }}
            QPushButton#win_min_btn:hover, QPushButton#win_max_btn:hover {{
                color: {fg};
                background-color: {hover_bg};
                border-color: #60A5FA;
            }}
            QPushButton#win_close_btn:hover {{
                color: #FFFFFF;
                background-color: #DC2626;
                border-color: #DC2626;
            }}
            """
        )
        self.win_title_lbl.setStyleSheet(
            f"color: {fg}; font-size: 10pt; font-weight: 700; background: transparent;"
        )
        self.separator.setStyleSheet(f"background-color: {border_col}; max-height: 1px; margin: 4px 6px;")

        for btn in self.tab_buttons.values():
            btn.apply_tab_theme(fg, muted, sel_bg, hover_bg)

        self.content_panel.setStyleSheet(
            f"""
            QFrame {{ background-color: {panel_bg}; border-radius: 12px; border: 1px solid {border_col}; }}
            QLabel {{ color: {fg}; font-size: 10.5pt; }}
            QCheckBox {{ color: {fg}; font-size: 10.5pt; spacing: 8px; }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
                border-radius: 4px;
                border: 1.5px solid {chk_border};
                background-color: {chk_bg};
            }}
            QCheckBox::indicator:hover {{
                border-color: {chk_hover};
            }}
            QCheckBox::indicator:checked {{
                border-color: {chk_checked};
                background-color: {chk_checked};
            }}
            QCheckBox::indicator:disabled {{
                border-color: {border_col};
                background-color: {chk_bg};
                opacity: 0.6;
            }}
            QGroupBox {{
                color: {fg};
                font-size: 10.5pt;
                font-weight: 700;
                background-color: {group_bg};
                border: 1px solid {border_col};
                border-radius: 10px;
                margin-top: 12px;
                padding-top: 14px;
            }}
            QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 6px; color: {fg}; }}
            QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
                color: {fg};
                font-size: 10.5pt;
                background-color: {input_bg};
                border: 1px solid {border_col};
                border-radius: 6px;
                padding: 5px 8px;
                min-height: 24px;
            }}
            QSlider::groove:horizontal {{
                height: 6px;
                background: {groove_bg};
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                background: {handle_bg};
                border: 1px solid {fg};
                width: 16px;
                height: 16px;
                margin: -5px 0;
                border-radius: 8px;
            }}
            QPushButton {{
                color: {fg};
                font-size: 10.5pt;
                background-color: {input_bg};
                border: 1px solid {border_col};
                border-radius: 7px;
                padding: 6px 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{ border-color: #60A5FA; background-color: {hover_bg}; }}
            QPushButton#reset_tab_btn {{
                color: {fg};
                font-size: 10pt;
                background-color: {input_bg};
                border: 1px solid {border_col};
                border-radius: 7px;
                padding: 6px 12px;
                font-weight: 600;
            }}
            QPushButton#reset_tab_btn:hover {{ border-color: #60A5FA; background-color: {hover_bg}; }}
            QLabel#scrub_hint_label {{
                color: {muted};
                font-size: 9.5pt;
            }}
            """
        )
        if hasattr(self, "excluded_procs_help_lbl"):
            self.excluded_procs_help_lbl.setStyleSheet(f"color: {muted}; font-size: 9.5pt; padding-top: 2px;")
        if hasattr(self, "cursor_transparency_val_lbl"):
            self.cursor_transparency_val_lbl.setStyleSheet(f"color: {fg}; font-size: 10pt; font-weight: 700;")
        if hasattr(self, "about_title_lbl"):
            self.about_title_lbl.setStyleSheet(
                f"color: {fg}; font-size: 28pt; font-weight: 800; background: transparent; margin-top: 6px;"
            )
        if hasattr(self, "about_ver_lbl"):
            self.about_ver_lbl.setStyleSheet(
                f"color: {fg}; font-size: 12pt; font-weight: 600; background: transparent;"
            )
        self._configure_opaque_combos(popup_bg, popup_fg, sel_bg)
        self.update()

    def _wrap_scroll(self, widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        widget.setStyleSheet("QWidget { background: transparent; }")
        scroll.setWidget(widget)
        return scroll

    # ---------------- Pestañas ----------------
    def _build_general_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)

        self.grp_general = QGroupBox("General")
        grid = QGridLayout(self.grp_general)

        self.lbl_lang = QLabel("Idioma:")
        self.lang_combo = QComboBox()
        self.lang_combo.currentIndexChanged.connect(self._on_any_change)

        self.lbl_theme = QLabel("Tema:")
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Sistema", "system")
        self.theme_combo.addItem("Claro", "light")
        self.theme_combo.addItem("Oscuro", "dark")
        self.theme_combo.currentIndexChanged.connect(self._on_any_change)

        self.shortcut_filter_chk = QCheckBox("Filtro de atajos de Teclado")
        self.shortcut_filter_chk.toggled.connect(self._on_any_change)

        self.ignore_group = QGroupBox("Ignorar Teclas")
        ig_layout = QHBoxLayout(self.ignore_group)
        self.ignore_checks: Dict[str, QCheckBox] = {}
        for mod_key, mod_lbl in [("ctrl", "Ctrl"), ("shift", "Shift"), ("alt", "Alt"), ("win", "Win"), ("fn", "Fn")]:
            cb = QCheckBox(mod_lbl)
            cb.toggled.connect(self._on_any_change)
            self.ignore_checks[mod_key] = cb
            ig_layout.addWidget(cb)

        self.history_enabled_chk = QCheckBox("Mostrar Historial")
        self.history_enabled_chk.toggled.connect(self._on_any_change)

        self.history_orient_combo = QComboBox()
        self.history_orient_combo.addItem("Vertical", "vertical")
        self.history_orient_combo.addItem("Horizontal", "horizontal")
        self.history_orient_combo.currentIndexChanged.connect(self._on_any_change)

        self.lbl_history_count = QLabel("Cantidad de historial (1-5):")
        self.history_count_spin = ScrubSpinBox()
        self.history_count_spin.setRange(1, 5)
        self.history_count_spin.valueChanged.connect(self._on_any_change)
        self.history_count_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.lbl_toggle_shortcut = QLabel("Atajo de teclado de Mazkey:")
        self.toggle_shortcut_edit = ShortcutCaptureEdit(i18n=self.i18n)
        self.toggle_shortcut_edit.shortcut_captured.connect(lambda _: self._on_any_change())

        self.pause_fullscreen_chk = QCheckBox("Pausar en ventana a pantalla completa")
        self.pause_fullscreen_chk.toggled.connect(self._on_any_change)

        self.lbl_excluded_procs = QLabel("Procesos excluidos:")
        self.excluded_procs_edit = QLineEdit()
        self.excluded_procs_edit.setPlaceholderText("Ej. KeePass.exe, 1Password.exe, Bitwarden.exe")
        self.excluded_procs_edit.editingFinished.connect(self._on_any_change)

        self.excluded_procs_help_lbl = QLabel(self._excluded_procs_help_text())
        self.excluded_procs_help_lbl.setWordWrap(True)

        r = 0
        grid.addWidget(self.lbl_lang, r, 0)
        grid.addWidget(self.lang_combo, r, 1)
        r += 1
        grid.addWidget(self.lbl_theme, r, 0)
        grid.addWidget(self.theme_combo, r, 1)
        r += 1
        grid.addWidget(self.shortcut_filter_chk, r, 0, 1, 2)
        r += 1
        grid.addWidget(self.ignore_group, r, 0, 1, 2)
        r += 1
        grid.addWidget(self.history_enabled_chk, r, 0)
        grid.addWidget(self.history_orient_combo, r, 1)
        r += 1
        grid.addWidget(self.lbl_history_count, r, 0)
        grid.addWidget(self.history_count_spin, r, 1)
        r += 1
        grid.addWidget(self.lbl_toggle_shortcut, r, 0)
        grid.addWidget(self.toggle_shortcut_edit, r, 1)
        r += 1
        grid.addWidget(self.pause_fullscreen_chk, r, 0, 1, 2)
        r += 1
        grid.addWidget(self.lbl_excluded_procs, r, 0)
        grid.addWidget(self.excluded_procs_edit, r, 1)
        r += 1
        grid.addWidget(self.excluded_procs_help_lbl, r, 0, 1, 2)

        layout.addWidget(self.grp_general)
        layout.addStretch(1)
        return w

    def _build_appearance_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)

        self.grp_appearance = QGroupBox("Apariencia")
        grid = QGridLayout(self.grp_appearance)

        self.pos_x_spin = ScrubSpinBox()
        self.pos_x_spin.setRange(-10000, 10000)
        self.pos_x_spin.valueChanged.connect(self._on_any_change)
        self.pos_x_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.pos_y_spin = ScrubSpinBox()
        self.pos_y_spin.setRange(-10000, 10000)
        self.pos_y_spin.valueChanged.connect(self._on_any_change)
        self.pos_y_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.pick_pos_btn = QPushButton("Arrastrar cuadro en pantalla...")
        self.pick_pos_btn.clicked.connect(self._start_position_picker)

        pos_container = QWidget()
        pos_vlay = QVBoxLayout(pos_container)
        pos_vlay.setContentsMargins(0, 0, 0, 0)
        pos_vlay.setSpacing(6)

        xy_row = QHBoxLayout()
        xy_row.setContentsMargins(0, 0, 0, 0)
        xy_row.addWidget(QLabel("X:"))
        xy_row.addWidget(self.pos_x_spin)
        xy_row.addWidget(QLabel("Y:"))
        xy_row.addWidget(self.pos_y_spin)

        pos_vlay.addLayout(xy_row)
        pos_vlay.addWidget(self.pick_pos_btn)

        self.monitor_spin = ScrubSpinBox()
        self.monitor_spin.setRange(0, 16)
        self.monitor_spin.valueChanged.connect(self._on_any_change)
        self.monitor_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.duration_spin = ScrubDoubleSpinBox()
        self.duration_spin.setRange(0.2, 30.0)
        self.duration_spin.setDecimals(2)
        self.duration_spin.setSingleStep(0.1)
        self.duration_spin.valueChanged.connect(self._on_any_change)
        self.duration_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.anim_style_combo = QComboBox()
        self.anim_style_combo.addItem("Desvanecer (Fade)", "fade")
        self.anim_style_combo.addItem("Zoom", "zoom")
        self.anim_style_combo.addItem("Deslizar (Slide)", "slide")
        self.anim_style_combo.currentIndexChanged.connect(self._on_any_change)

        self.anim_speed_spin = ScrubDoubleSpinBox(normal_delta_per_px=0.01, fine_delta_per_px=0.001)
        self.anim_speed_spin.setRange(0.0, 1.0)
        self.anim_speed_spin.setDecimals(3)
        self.anim_speed_spin.setSingleStep(0.05)
        self.anim_speed_spin.valueChanged.connect(self._on_any_change)
        self.anim_speed_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.opacity_spin = ScrubDoubleSpinBox(normal_delta_per_px=0.01, fine_delta_per_px=0.002)
        self.opacity_spin.setRange(0.2, 1.0)
        self.opacity_spin.setDecimals(2)
        self.opacity_spin.setSingleStep(0.05)
        self.opacity_spin.valueChanged.connect(self._on_any_change)
        self.opacity_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.lbl_pos = QLabel("Posición:")
        self.lbl_monitor = QLabel("Monitor:")
        self.lbl_duration = QLabel("Duración (s):")
        self.lbl_anim = QLabel("Animación:")
        self.lbl_anim_speed = QLabel("Velocidad de Animación (0-1):")
        self.lbl_opacity = QLabel("Opacidad global:")

        grid.addWidget(self.lbl_pos, 0, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(pos_container, 0, 1)
        grid.addWidget(self.lbl_monitor, 1, 0)
        grid.addWidget(self.monitor_spin, 1, 1)
        grid.addWidget(self.lbl_duration, 2, 0)
        grid.addWidget(self.duration_spin, 2, 1)
        grid.addWidget(self.lbl_anim, 3, 0)
        grid.addWidget(self.anim_style_combo, 3, 1)
        grid.addWidget(self.lbl_anim_speed, 4, 0)
        grid.addWidget(self.anim_speed_spin, 4, 1)
        grid.addWidget(self.lbl_opacity, 5, 0)
        grid.addWidget(self.opacity_spin, 5, 1)

        layout.addWidget(self.grp_appearance)
        layout.addStretch(1)
        return w

    def _build_keyboard_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)

        self.type_grp = QGroupBox("Tipo de Tecla")
        type_grid = QGridLayout(self.type_grp)

        self.key_style_combo = QComboBox()
        self.key_style_combo.addItem("PBT", "pbt")
        self.key_style_combo.addItem("Portátil", "laptop")
        self.key_style_combo.addItem("Bajo Perfil", "low_profile")
        self.key_style_combo.addItem("Simple", "simple")
        self.key_style_combo.addItem("Master key", "master_key")
        self.key_style_combo.currentIndexChanged.connect(self._on_key_style_changed)

        self.preset_combo = QComboBox()
        for preset_name in COLOR_PRESETS.keys():
            self.preset_combo.addItem(preset_name, preset_name)
        self.preset_combo.currentIndexChanged.connect(self._on_color_preset_selected)

        self.lbl_key_shape = QLabel("Preestablecido de forma:")
        self.lbl_color_preset = QLabel("Combinación de color:")
        type_grid.addWidget(self.lbl_key_shape, 0, 0)
        type_grid.addWidget(self.key_style_combo, 0, 1)
        type_grid.addWidget(self.lbl_color_preset, 1, 0)
        type_grid.addWidget(self.preset_combo, 1, 1)

        self.txt_grp = QGroupBox("Texto y Diseño")
        txt_grid = QGridLayout(self.txt_grp)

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

        self.show_icons_chk = QCheckBox("Icono")
        self.show_icons_chk.toggled.connect(self._on_any_change)

        self.repeat_count_chk = QCheckBox("Cuenta de pulsaciones")
        self.repeat_count_chk.toggled.connect(self._on_any_change)

        self.lbl_font_size = QLabel("Tamaño:")
        self.lbl_variant = QLabel("Variante:")
        self.lbl_text_color = QLabel("Color del Texto:")
        txt_grid.addWidget(self.lbl_font_size, 0, 0)
        txt_grid.addWidget(self.font_size_spin, 0, 1)
        txt_grid.addWidget(self.lbl_variant, 1, 0)
        txt_grid.addWidget(self.variant_combo, 1, 1)
        txt_grid.addWidget(self.lbl_text_color, 2, 0)
        txt_grid.addWidget(self.text_color_btn, 2, 1)
        txt_grid.addWidget(self.show_icons_chk, 3, 0)
        txt_grid.addWidget(self.repeat_count_chk, 3, 1)

        self.col_grp = QGroupBox("Color, Bordes y Fondo")
        col_grid = QGridLayout(self.col_grp)

        self.highlight_mods_chk = QCheckBox("Resaltar teclas Modificadoras")
        self.highlight_mods_chk.toggled.connect(self._on_any_change)

        self.gradient_chk = QCheckBox("Gradiente")
        self.gradient_chk.toggled.connect(self._on_any_change)

        self.grad_dir_group = QButtonGroup(self)
        self.grad_dir_group.setExclusive(True)
        self.btn_grad_h = GradientDirectionButton("horizontal")
        self.btn_grad_v = GradientDirectionButton("vertical")
        self.btn_grad_d = GradientDirectionButton("diagonal")
        for b in (self.btn_grad_h, self.btn_grad_v, self.btn_grad_d):
            self.grad_dir_group.addButton(b)
            b.clicked.connect(self._on_any_change)

        self.gradient_inverted_chk = QCheckBox("Invertido")
        self.gradient_inverted_chk.toggled.connect(self._on_any_change)

        grad_box = QHBoxLayout()
        grad_box.addWidget(self.btn_grad_h)
        grad_box.addWidget(self.btn_grad_v)
        grad_box.addWidget(self.btn_grad_d)
        grad_box.addWidget(self.gradient_inverted_chk)
        grad_box.addStretch(1)

        self.norm_pri_btn = ColorButton([39, 39, 42, 255])
        self.norm_sec_btn = ColorButton([24, 24, 27, 255])
        self.mod_pri_btn = ColorButton([30, 58, 138, 255])
        self.mod_sec_btn = ColorButton([23, 37, 84, 255])
        for b in (self.norm_pri_btn, self.norm_sec_btn, self.mod_pri_btn, self.mod_sec_btn):
            b.color_changed.connect(lambda _: self._on_any_change())

        self.border_enabled_chk = QCheckBox("Borde habilitado")
        self.border_enabled_chk.toggled.connect(self._on_any_change)

        self.border_width_spin = ScrubDoubleSpinBox(normal_delta_per_px=0.02, fine_delta_per_px=0.005)
        self.border_width_spin.setRange(0.0, 12.0)
        self.border_width_spin.setDecimals(1)
        self.border_width_spin.setSingleStep(0.5)
        self.border_width_spin.valueChanged.connect(self._on_any_change)
        self.border_width_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.border_radius_spin = ScrubDoubleSpinBox(normal_delta_per_px=0.1, fine_delta_per_px=0.02)
        self.border_radius_spin.setRange(0.0, 40.0)
        self.border_radius_spin.setDecimals(1)
        self.border_radius_spin.setSingleStep(1.0)
        self.border_radius_spin.valueChanged.connect(self._on_any_change)
        self.border_radius_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.border_color_btn = ColorButton([113, 113, 122, 255])
        self.mod_border_color_btn = ColorButton([96, 165, 250, 255])
        self.border_color_btn.color_changed.connect(lambda _: self._on_any_change())
        self.mod_border_color_btn.color_changed.connect(lambda _: self._on_any_change())

        self.bg_enabled_chk = QCheckBox("Fondo habilitado")
        self.bg_enabled_chk.toggled.connect(self._on_any_change)
        self.bg_color_btn = ColorButton([9, 9, 11, 140])
        self.bg_color_btn.color_changed.connect(lambda _: self._on_any_change())

        self.lbl_grad_dir = QLabel("Dirección del gradiente:")
        self.lbl_norm_col = QLabel("Color normal (primario / secundario):")
        self.lbl_mod_col = QLabel("Color modificadoras (primario / secundario):")
        self.lbl_border_w = QLabel("Ancho:")
        self.lbl_border_r = QLabel("Radio:")
        self.lbl_border_col = QLabel("Color borde (normal / modificadoras):")

        r = 0
        col_grid.addWidget(self.highlight_mods_chk, r, 0)
        col_grid.addWidget(self.gradient_chk, r, 1)
        r += 1
        col_grid.addWidget(self.lbl_grad_dir, r, 0)
        col_grid.addLayout(grad_box, r, 1)
        r += 1
        col_grid.addWidget(self.lbl_norm_col, r, 0)
        nb = QHBoxLayout()
        nb.addWidget(self.norm_pri_btn)
        nb.addWidget(self.norm_sec_btn)
        col_grid.addLayout(nb, r, 1)
        r += 1
        col_grid.addWidget(self.lbl_mod_col, r, 0)
        mb = QHBoxLayout()
        mb.addWidget(self.mod_pri_btn)
        mb.addWidget(self.mod_sec_btn)
        col_grid.addLayout(mb, r, 1)
        r += 1
        col_grid.addWidget(self.border_enabled_chk, r, 0)
        bw = QHBoxLayout()
        bw.addWidget(self.lbl_border_w)
        bw.addWidget(self.border_width_spin)
        bw.addWidget(self.lbl_border_r)
        bw.addWidget(self.border_radius_spin)
        col_grid.addLayout(bw, r, 1)
        r += 1
        col_grid.addWidget(self.lbl_border_col, r, 0)
        bb = QHBoxLayout()
        bb.addWidget(self.border_color_btn)
        bb.addWidget(self.mod_border_color_btn)
        col_grid.addLayout(bb, r, 1)
        r += 1
        col_grid.addWidget(self.bg_enabled_chk, r, 0)
        col_grid.addWidget(self.bg_color_btn, r, 1)

        layout.addWidget(self.type_grp)
        layout.addWidget(self.txt_grp)
        layout.addWidget(self.col_grp)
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

        self.cur_grp = QGroupBox("Resaltar Cursor")
        cur_grid = QGridLayout(self.cur_grp)

        self.show_clicks_chk = QCheckBox("Mostrar los clics")
        self.show_clicks_chk.toggled.connect(self._on_any_change)

        self.always_visible_chk = QCheckBox("Siempre resaltado")
        self.always_visible_chk.toggled.connect(self._on_any_change)

        self.cursor_radius_spin = ScrubSpinBox()
        self.cursor_radius_spin.setRange(8, 120)
        self.cursor_radius_spin.valueChanged.connect(self._on_any_change)
        self.cursor_radius_spin.value_scrubbed.connect(lambda _: self._on_any_change())

        self.cursor_color_btn = ColorButton([56, 189, 248, 220])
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

        cur_grid.addWidget(self.show_clicks_chk, 0, 0)
        cur_grid.addWidget(self.always_visible_chk, 0, 1)
        cur_grid.addWidget(self.lbl_cur_size, 1, 0)
        cur_grid.addWidget(self.cursor_radius_spin, 1, 1)
        cur_grid.addWidget(self.lbl_cur_color, 2, 0)
        cur_grid.addWidget(self.cursor_color_btn, 2, 1)
        cur_grid.addWidget(self.lbl_cur_transparency, 3, 0)
        cur_grid.addLayout(transp_box, 3, 1)

        self.ind_grp = QGroupBox("Indicador de Botones, Rueda y Arrastre")
        ind_grid = QGridLayout(self.ind_grp)

        self.show_indicator_chk = QCheckBox("Mostrar Indicador")
        self.show_indicator_chk.toggled.connect(self._on_any_change)

        self.keep_indicator_chk = QCheckBox("Mantener Indicador")
        self.keep_indicator_chk.toggled.connect(self._on_any_change)

        self.show_drag_chk = QCheckBox("Arrastrar")
        self.show_drag_chk.toggled.connect(self._on_any_change)

        self.left_click_color_btn = ColorButton([239, 68, 68, 245])
        self.mid_click_color_btn = ColorButton([249, 115, 22, 245])
        self.right_click_color_btn = ColorButton([14, 165, 233, 245])
        self.wheel_color_btn = ColorButton([132, 204, 22, 245])
        self.drag_color_btn = ColorButton([244, 114, 182, 245])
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

        ind_grid.addWidget(self.show_indicator_chk, 0, 0)
        ind_grid.addWidget(self.keep_indicator_chk, 0, 1)
        ind_grid.addWidget(self.show_drag_chk, 1, 0, 1, 2)
        ind_grid.addWidget(self.lbl_left_col, 2, 0)
        ind_grid.addWidget(self.left_click_color_btn, 2, 1)
        ind_grid.addWidget(self.lbl_mid_col, 3, 0)
        ind_grid.addWidget(self.mid_click_color_btn, 3, 1)
        ind_grid.addWidget(self.lbl_right_col, 4, 0)
        ind_grid.addWidget(self.right_click_color_btn, 4, 1)
        ind_grid.addWidget(self.lbl_wheel_col, 5, 0)
        ind_grid.addWidget(self.wheel_color_btn, 5, 1)
        ind_grid.addWidget(self.lbl_drag_col, 6, 0)
        ind_grid.addWidget(self.drag_color_btn, 6, 1)

        layout.addWidget(self.cur_grp)
        layout.addWidget(self.ind_grp)
        layout.addStretch(1)
        return w

    def _build_about_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(14)

        hero_box = QWidget()
        hero_lay = QVBoxLayout(hero_box)
        hero_lay.setContentsMargins(0, 18, 0, 14)
        hero_lay.setSpacing(14)
        hero_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.about_logo = MazKeyLogoWidget()
        self.about_title_lbl = QLabel("MazKey")
        self.about_title_lbl.setFont(QFont("Segoe UI", 28, QFont.Weight.ExtraBold))
        self.about_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.about_title_lbl.setStyleSheet(
            "font-size: 28pt; font-weight: 800; background: transparent; margin-top: 6px;"
        )

        self.about_ver_lbl = QLabel(f"Versión {APP_VERSION}")
        self.about_ver_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self.about_ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.about_ver_lbl.setStyleSheet("font-size: 12pt; font-weight: 600; background: transparent;")

        self.about_desc_lbl = QLabel("Visualizador de pulsaciones de teclado y acciones de ratón.")
        self.about_desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.about_desc_lbl.setWordWrap(True)

        hero_lay.addWidget(self.about_logo, 0, Qt.AlignmentFlag.AlignCenter)
        hero_lay.addWidget(self.about_title_lbl, 0, Qt.AlignmentFlag.AlignCenter)
        hero_lay.addWidget(self.about_ver_lbl, 0, Qt.AlignmentFlag.AlignCenter)
        hero_lay.addWidget(self.about_desc_lbl, 0, Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(hero_box)

        self.about_dev_grp = QGroupBox("Sobre el Desarrollador")
        dev_lay = QVBoxLayout(self.about_dev_grp)
        self.about_dev_lbl = QLabel(
            "Creado con enfoque en fluidez visual, bajo consumo y personalización en tiempo real."
        )
        self.about_dev_lbl.setWordWrap(True)
        dev_lay.addWidget(self.about_dev_lbl)

        self.about_comm_grp = QGroupBox("Comunidad MazKey")
        comm_lay = QVBoxLayout(self.about_comm_grp)
        self.about_comm_lbl = QLabel("Accede al universo MazKey:")
        self.about_comm_lbl.setWordWrap(True)

        comm_btns_lay = QHBoxLayout()
        comm_btns_lay.setSpacing(8)

        from PySide6.QtWidgets import QSizePolicy

        self.discord_btn = QPushButton("Discord")
        self.github_btn = QPushButton("GitHub")
        self.youtube_btn = QPushButton("YouTube")

        for btn in (self.discord_btn, self.github_btn, self.youtube_btn):
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.discord_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DISCORD_INVITE_URL)))
        self.github_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://mazhuka3d.github.io/mazkey/"))
        )
        self.youtube_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://www.youtube.com/@Mazkey-oficial"))
        )

        comm_btns_lay.addWidget(self.discord_btn, 1)
        comm_btns_lay.addWidget(self.github_btn, 1)
        comm_btns_lay.addWidget(self.youtube_btn, 1)

        comm_lay.addWidget(self.about_comm_lbl)
        comm_lay.addLayout(comm_btns_lay)

        layout.addWidget(self.about_dev_grp)
        layout.addWidget(self.about_comm_grp)
        layout.addStretch(1)
        return w

    # ---------------- Traducción, carga y guardado ----------------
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

        self.reset_tab_btn.setText(
            self._tr("common.reset_tab", "Revertir a valores por defecto", "Reset to defaults")
        )
        self.scrub_hint_label.setText(
            self._tr(
                "common.scrub_hint",
                "Arrastra en valores para ajustar (Shift = precisión fina); clic simple para escribir.",
                "Drag values to adjust (Shift = fine precision); click to type.",
            )
        )

        # General
        self.grp_general.setTitle(self._tr("tabs.general", "General", "General"))
        self.lbl_lang.setText(self._tr("general.language", "Idioma:", "Language:"))
        self.lbl_theme.setText(self._tr("general.theme", "Tema:", "Theme:"))
        self._refresh_combo_texts(
            self.theme_combo,
            [
                ("general.theme_system", "Sistema", "System"),
                ("general.theme_light", "Claro", "Light"),
                ("general.theme_dark", "Oscuro", "Dark"),
            ],
        )
        self.shortcut_filter_chk.setText(
            self._tr("general.shortcut_filter", "Filtro de atajos de Teclado", "Keyboard shortcut filter")
        )
        self.ignore_group.setTitle(self._tr("general.ignore_keys", "Ignorar Teclas", "Ignore Keys"))
        self.history_enabled_chk.setText(self._tr("general.show_history", "Mostrar Historial", "Show History"))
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
        self.pause_fullscreen_chk.setText(
            self._tr("general.pause_fullscreen", "Pausar en ventana a pantalla completa", "Pause in fullscreen window")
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

        # Apariencia
        self.grp_appearance.setTitle(self._tr("tabs.appearance", "Apariencia", "Appearance"))
        self.lbl_pos.setText(self._tr("appearance.position", "Posición:", "Position:"))
        self.pick_pos_btn.setText(
            self._tr("appearance.pick_position", "Arrastrar cuadro en pantalla...", "Drag box on screen...")
        )
        self.lbl_monitor.setText(self._tr("appearance.monitor", "Monitor:", "Monitor:"))
        self.lbl_duration.setText(self._tr("appearance.duration", "Duración (s):", "Duration (s):"))
        self.lbl_anim.setText(self._tr("appearance.animation", "Animación:", "Animation:"))
        self._refresh_combo_texts(
            self.anim_style_combo,
            [
                ("appearance.anim_fade", "Desvanecer (Fade)", "Fade"),
                ("appearance.anim_zoom", "Zoom", "Zoom"),
                ("appearance.anim_slide", "Deslizar (Slide)", "Slide"),
            ],
        )
        self.lbl_anim_speed.setText(
            self._tr("appearance.animation_speed", "Velocidad de Animación (0-1):", "Animation Speed (0-1):")
        )
        self.lbl_opacity.setText(self._tr("appearance.opacity", "Opacidad global:", "Global opacity:"))

        # Teclado
        self.type_grp.setTitle(self._tr("keyboard.key_type", "Tipo de Tecla", "Key Type"))
        self.lbl_key_shape.setText(self._tr("keyboard.shape_preset", "Preestablecido de forma:", "Shape preset:"))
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
        self.txt_grp.setTitle(self._tr("keyboard.text_layout", "Texto y Diseño", "Text & Layout"))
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
        self.show_icons_chk.setText(self._tr("keyboard.show_icons", "Icono", "Icon"))
        self.repeat_count_chk.setText(self._tr("keyboard.repeat_count", "Cuenta de pulsaciones", "Repeat count"))
        self.col_grp.setTitle(self._tr("keyboard.colors_borders_bg", "Color, Bordes y Fondo", "Colors, Borders & Background"))
        self.highlight_mods_chk.setText(
            self._tr("keyboard.highlight_modifiers", "Resaltar teclas Modificadoras", "Highlight Modifiers")
        )
        self.gradient_chk.setText(self._tr("keyboard.gradient", "Gradiente", "Gradient"))
        self.gradient_inverted_chk.setText(self._tr("keyboard.gradient_inverted", "Invertido", "Inverted"))
        self.lbl_grad_dir.setText(self._tr("keyboard.gradient_direction", "Dirección del gradiente:", "Gradient direction:"))
        self.lbl_norm_col.setText(
            self._tr("keyboard.normal_colors", "Color normal (primario / secundario):", "Normal color (primary / secondary):")
        )
        self.lbl_mod_col.setText(
            self._tr(
                "keyboard.modifier_colors",
                "Color modificadoras (primario / secundario):",
                "Modifiers color (primary / secondary):",
            )
        )
        self.border_enabled_chk.setText(self._tr("keyboard.border_enabled", "Borde habilitado", "Border enabled"))
        self.lbl_border_w.setText(self._tr("keyboard.border_width", "Ancho:", "Width:"))
        self.lbl_border_r.setText(self._tr("keyboard.border_radius", "Radio:", "Radius:"))
        self.lbl_border_col.setText(
            self._tr(
                "keyboard.border_colors",
                "Color borde (normal / modificadoras):",
                "Border color (normal / modifiers):",
            )
        )
        self.bg_enabled_chk.setText(self._tr("keyboard.background_enabled", "Fondo habilitado", "Background enabled"))

        # Ratón
        self.cur_grp.setTitle(self._tr("mouse.cursor_highlight", "Resaltar Cursor", "Cursor Highlight"))
        self.show_clicks_chk.setText(self._tr("mouse.show_clicks", "Mostrar los clics", "Show clicks"))
        self.always_visible_chk.setText(self._tr("mouse.always_visible", "Siempre resaltado", "Always visible"))
        self.lbl_cur_size.setText(self._tr("mouse.cursor_radius", "Tamaño (radio):", "Size (radius):"))
        self.lbl_cur_color.setText(self._tr("mouse.cursor_color", "Color del aro:", "Ring color:"))
        self.lbl_cur_transparency.setText(
            self._tr("mouse.cursor_transparency", "Transparencia en reposo (0-1):", "Idle transparency (0-1):")
        )
        self.ind_grp.setTitle(
            self._tr("mouse.button_indicator", "Indicador de Botones, Rueda y Arrastre", "Buttons, Wheel & Drag Indicator")
        )
        self.show_indicator_chk.setText(self._tr("mouse.show_indicator", "Mostrar Indicador", "Show Indicator"))
        self.keep_indicator_chk.setText(self._tr("mouse.keep_indicator", "Mantener Indicador", "Keep Indicator"))
        self.show_drag_chk.setText(self._tr("mouse.show_drag", "Arrastrar", "Drag"))
        self.lbl_left_col.setText(self._tr("mouse.left_click_color", "Botón izquierdo:", "Left button:"))
        self.lbl_mid_col.setText(self._tr("mouse.middle_click_color", "Botón central:", "Middle button:"))
        self.lbl_right_col.setText(self._tr("mouse.right_click_color", "Botón derecho:", "Right button:"))
        self.lbl_wheel_col.setText(self._tr("mouse.wheel_color", "Color de rueda:", "Wheel color:"))
        self.lbl_drag_col.setText(self._tr("mouse.drag_color", "Color al arrastrar:", "Drag color:"))

        # Acerca de
        self.about_ver_lbl.setText(
            f"{self._tr('about.version', 'Versión', 'Version')} {APP_VERSION}"
        )
        self.about_desc_lbl.setText(
            self._tr(
                "about.description",
                "Visualizador de pulsaciones de teclado y acciones de ratón.",
                "Keystroke and mouse action visualizer.",
            )
        )
        self.about_dev_grp.setTitle(
            self._tr("about.from_dev", "Sobre el Desarrollador", "About the Developer")
        )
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
        if hasattr(self, "github_btn"):
            self.github_btn.setText(self._tr("about.open_github", "GitHub", "GitHub"))
        if hasattr(self, "youtube_btn"):
            self.youtube_btn.setText(self._tr("about.open_youtube", "YouTube", "YouTube"))

    def load_from_config(self) -> None:
        self._syncing_ui = True
        cfg = self.cfg_mgr.config
        gen = cfg["general"]
        app_cfg = cfg["appearance"]
        kb = cfg["keyboard"]
        ms = cfg["mouse"]

        self._populate_languages(gen.get("language", "system"))
        t_idx = self.theme_combo.findData(gen.get("settings_theme", "system"))
        self.theme_combo.setCurrentIndex(max(0, t_idx))

        self.shortcut_filter_chk.setChecked(bool(gen.get("shortcut_filter_enabled", False)))
        ig = gen.get("ignore_keys", {})
        for k, cb in self.ignore_checks.items():
            cb.setChecked(bool(ig.get(k, False)))

        self.history_enabled_chk.setChecked(bool(gen.get("history_enabled", True)))
        o_idx = self.history_orient_combo.findData(gen.get("history_orientation", "vertical"))
        self.history_orient_combo.setCurrentIndex(max(0, o_idx))
        self.history_count_spin.setValue(int(gen.get("history_count", 4)))
        self.toggle_shortcut_edit.setText(str(gen.get("toggle_shortcut", "Shift+F12")))
        self.pause_fullscreen_chk.setChecked(bool(gen.get("pause_on_fullscreen", False)))
        self.excluded_procs_edit.setText(", ".join(gen.get("excluded_processes", [])))

        self.pos_x_spin.setValue(int(app_cfg.get("x", 30)))
        self.pos_y_spin.setValue(int(app_cfg.get("y", 900)))
        self.monitor_spin.setValue(int(app_cfg.get("monitor_index", 0)))
        self.duration_spin.setValue(float(app_cfg.get("duration_sec", 2.0)))
        a_idx = self.anim_style_combo.findData(app_cfg.get("animation_style", "fade"))
        self.anim_style_combo.setCurrentIndex(max(0, a_idx))
        self.anim_speed_spin.setValue(float(app_cfg.get("animation_speed", 0.25)))
        self.opacity_spin.setValue(float(app_cfg.get("global_opacity", 1.0)))

        s_idx = self.key_style_combo.findData(kb.get("key_style", "simple"))
        self.key_style_combo.setCurrentIndex(max(0, s_idx))
        p_idx = self.preset_combo.findData(kb.get("color_preset", "Cyber"))
        self.preset_combo.setCurrentIndex(max(0, p_idx))

        t_cfg = kb.get("text", {})
        self.font_size_spin.setValue(int(t_cfg.get("font_size", 32)))
        v_idx = self.variant_combo.findData(t_cfg.get("variant", "contracted"))
        self.variant_combo.setCurrentIndex(max(0, v_idx))
        self.text_color_btn.set_rgba(t_cfg.get("color", [244, 244, 245, 255]))

        l_cfg = kb.get("layout", {})
        self.show_icons_chk.setChecked(bool(l_cfg.get("show_icons", True)))
        self.repeat_count_chk.setChecked(bool(l_cfg.get("repeat_count", True)))

        c_cfg = kb.get("colors", {})
        self.highlight_mods_chk.setChecked(bool(c_cfg.get("highlight_modifiers", True)))
        self.gradient_chk.setChecked(bool(c_cfg.get("gradient_enabled", False)))

        g_dir = kb.get("gradient_direction", "vertical")
        self.btn_grad_h.setChecked(g_dir == "horizontal")
        self.btn_grad_v.setChecked(g_dir == "vertical")
        self.btn_grad_d.setChecked(g_dir == "diagonal")
        self.gradient_inverted_chk.setChecked(bool(kb.get("gradient_inverted", False)))

        self.norm_pri_btn.set_rgba(c_cfg.get("normal_primary", [39, 39, 42, 255]))
        self.norm_sec_btn.set_rgba(c_cfg.get("normal_secondary", [24, 24, 27, 255]))
        self.mod_pri_btn.set_rgba(c_cfg.get("modifier_primary", [30, 58, 138, 255]))
        self.mod_sec_btn.set_rgba(c_cfg.get("modifier_secondary", [23, 37, 84, 255]))

        b_cfg = kb.get("border", {})
        self.border_enabled_chk.setChecked(bool(b_cfg.get("enabled", True)))
        self.border_width_spin.setValue(float(b_cfg.get("width", 2.0)))
        self.border_radius_spin.setValue(float(b_cfg.get("radius", 8.0)))
        self.border_color_btn.set_rgba(b_cfg.get("color", [113, 113, 122, 255]))
        self.mod_border_color_btn.set_rgba(b_cfg.get("modifier_color", [96, 165, 250, 255]))

        bg_cfg = kb.get("background", {})
        self.bg_enabled_chk.setChecked(bool(bg_cfg.get("enabled", False)))
        self.bg_color_btn.set_rgba(bg_cfg.get("color", [9, 9, 11, 140]))

        ch_cfg = ms.get("cursor_highlight", {})
        self.show_clicks_chk.setChecked(bool(ch_cfg.get("show_clicks", True)))
        self.always_visible_chk.setChecked(bool(ch_cfg.get("always_visible", False)))
        self.cursor_radius_spin.setValue(int(ch_cfg.get("radius", 24)))
        self.cursor_color_btn.set_rgba(ch_cfg.get("color", [56, 189, 248, 220]))
        transp_val = max(0.0, min(1.0, float(ch_cfg.get("transparency", 0.78))))
        self.cursor_transparency_slider.blockSignals(True)
        self.cursor_transparency_slider.setValue(int(round(transp_val * 100)))
        self.cursor_transparency_slider.blockSignals(False)
        self.cursor_transparency_val_lbl.setText(f"{transp_val:.2f}")

        bi_cfg = ms.get("button_indicator", {})
        show_ind = bool(bi_cfg.get("show_indicator", True))
        self.show_indicator_chk.setChecked(show_ind)
        self.keep_indicator_chk.setChecked(bool(bi_cfg.get("keep_indicator", False)) and show_ind)
        self.show_drag_chk.setChecked(bool(bi_cfg.get("show_drag", True)))
        self.left_click_color_btn.set_rgba(bi_cfg.get("left_click_color", [239, 68, 68, 245]))
        self.mid_click_color_btn.set_rgba(bi_cfg.get("middle_click_color", [249, 115, 22, 245]))
        self.right_click_color_btn.set_rgba(bi_cfg.get("right_click_color", [14, 165, 233, 245]))
        self.wheel_color_btn.set_rgba(bi_cfg.get("wheel_color", [132, 204, 22, 245]))
        self.drag_color_btn.set_rgba(bi_cfg.get("drag_color", [244, 114, 182, 245]))

        self.i18n.set_language(gen.get("language", "system"))
        self._retranslate_ui()
        self._update_dependent_states()
        self._syncing_ui = False

    def _update_dependent_states(self) -> None:
        self.ignore_group.setEnabled(self.shortcut_filter_chk.isChecked())
        hist_on = self.history_enabled_chk.isChecked()
        self.history_orient_combo.setEnabled(hist_on)
        self.history_count_spin.setEnabled(hist_on)

        grad_on = self.gradient_chk.isChecked()
        self.btn_grad_h.setEnabled(grad_on)
        self.btn_grad_v.setEnabled(grad_on)
        self.btn_grad_d.setEnabled(grad_on)
        self.gradient_inverted_chk.setEnabled(grad_on)

        mod_on = self.highlight_mods_chk.isChecked()
        self.mod_pri_btn.setEnabled(mod_on)
        self.mod_sec_btn.setEnabled(mod_on)
        self.mod_border_color_btn.setEnabled(mod_on)

        b_on = self.border_enabled_chk.isChecked()
        self.border_width_spin.setEnabled(b_on)
        self.border_color_btn.setEnabled(b_on)
        self.mod_border_color_btn.setEnabled(b_on and mod_on)

        self.bg_color_btn.setEnabled(self.bg_enabled_chk.isChecked())

        show_ind = self.show_indicator_chk.isChecked()
        self.keep_indicator_chk.setEnabled(show_ind)
        if not show_ind and self.keep_indicator_chk.isChecked():
            self.keep_indicator_chk.setChecked(False)

    def _on_key_style_changed(self, _index: int) -> None:
        if self._syncing_ui:
            return
        style_key = self.key_style_combo.currentData()
        preset = STYLE_PRESETS.get(style_key)
        if preset and "border" in preset:
            self._syncing_ui = True
            b = preset["border"]
            if "enabled" in b:
                self.border_enabled_chk.setChecked(bool(b["enabled"]))
            if "width" in b:
                self.border_width_spin.setValue(float(b["width"]))
            if "radius" in b:
                self.border_radius_spin.setValue(float(b["radius"]))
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

    def _target_screen_geometry(self, monitor_index: int) -> QRect:
        screens = QApplication.screens()
        if screens and 0 <= monitor_index < len(screens):
            return screens[monitor_index].geometry()
        primary = QApplication.primaryScreen()
        return primary.geometry() if primary else QRect(0, 0, 1920, 1080)

    def _compute_overlay_slot_geometry(self) -> tuple[QRect, QRect, int, int]:
        """Calcula el QRect global de la tecla más reciente igual que en KeyOverlayWindow."""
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
                else self._target_screen_geometry(int(self.monitor_spin.value()))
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
        gen["settings_theme"] = self.theme_combo.currentData() or "system"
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

        app_cfg["x"] = int(self.pos_x_spin.value())
        app_cfg["y"] = int(self.pos_y_spin.value())
        app_cfg["monitor_index"] = int(self.monitor_spin.value())
        app_cfg["duration_sec"] = float(self.duration_spin.value())
        app_cfg["animation_style"] = self.anim_style_combo.currentData() or "fade"
        app_cfg["animation_speed"] = float(self.anim_speed_spin.value())
        app_cfg["global_opacity"] = float(self.opacity_spin.value())

        kb["key_style"] = self.key_style_combo.currentData() or "simple"
        kb["color_preset"] = self.preset_combo.currentData() or "Cyber"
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
        ms["button_indicator"]["keep_indicator"] = self.keep_indicator_chk.isChecked() and show_ind
        ms["button_indicator"]["show_drag"] = self.show_drag_chk.isChecked()
        ms["button_indicator"]["left_click_color"] = self.left_click_color_btn.rgba()
        ms["button_indicator"]["middle_click_color"] = self.mid_click_color_btn.rgba()
        ms["button_indicator"]["right_click_color"] = self.right_click_color_btn.rgba()
        ms["button_indicator"]["wheel_color"] = self.wheel_color_btn.rgba()
        ms["button_indicator"]["drag_color"] = self.drag_color_btn.rgba()

        return cfg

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
                    self._apply_window_theme()
                    self.i18n.set_language(self.cfg_mgr.config["general"].get("language", "system"))
                    self.config_changed.emit(self.cfg_mgr.config)
                    return

            self.cfg_mgr.save()
            self.load_from_config()
            self._apply_window_theme()
            self.i18n.set_language(self.cfg_mgr.config["general"].get("language", "system"))
            self.config_changed.emit(self.cfg_mgr.config)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.preview_active_changed.emit(True)

    def closeEvent(self, event) -> None:
        if self._picker is not None:
            self._picker.close()
        self.preview_active_changed.emit(False)
        super().closeEvent(event)