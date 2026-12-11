import math
import sys
from typing import Optional, Tuple
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from key_renderer import rgba_to_qcolor


class CursorOverlay(QWidget):
    """Ventana transparente y click-through centrada alrededor del cursor."""

    def __init__(self, mouse_cfg: dict, global_opacity: float = 1.0):
        super().__init__()
        self.mouse_cfg = mouse_cfg
        self.global_opacity = global_opacity

        self.cursor_pos: Optional[Tuple[int, int]] = None
        self.active_button: Optional[str] = None     # "left" | "right" | "middle"
        self.active_scroll: Optional[str] = None     # "up" | "down"
        self.is_dragging: bool = False
        self.pulse_progress: float = 0.0
        self._scroll_held: bool = False
        self._closing: bool = False
        self._preview_idle_transparency: bool = False

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        if sys.platform.startswith("linux"):
            flags |= Qt.WindowType.X11BypassWindowManagerHint

        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._step_animation)
        self._anim_timer.start(16)

        # Temporizador para detectar cuando se detiene la rueda del ratón
        self._scroll_stop_timer = QTimer(self)
        self._scroll_stop_timer.setSingleShot(True)
        self._scroll_stop_timer.setInterval(180)
        self._scroll_stop_timer.timeout.connect(self._on_scroll_stopped)

    def shutdown(self) -> None:
        self._closing = True
        self._anim_timer.stop()
        self._scroll_stop_timer.stop()
        self.hide()

    def update_config(
        self,
        mouse_cfg: dict,
        global_opacity: float,
        preview_idle: bool = False,
    ) -> None:
        self.mouse_cfg = mouse_cfg
        self.global_opacity = global_opacity
        self._preview_idle_transparency = bool(preview_idle)

        if self._preview_idle_transparency:
            self.active_button = None
            self.active_scroll = None
            self.is_dragging = False
            self.pulse_progress = 0.0
            if self.cursor_pos is None:
                from PySide6.QtGui import QCursor

                pos = QCursor.pos()
                self.cursor_pos = (pos.x(), pos.y())
                self._move_to_cursor()
        elif not bool(self.mouse_cfg.get("cursor_highlight", {}).get("show_clicks", True)):
            self.pulse_progress = 0.0

        self._refresh_visibility()
        self.update()

    def _on_scroll_stopped(self) -> None:
        if self._closing:
            return
        self._scroll_held = False
        self.active_scroll = None
        self._refresh_visibility()
        self.update()

    def on_mouse_event(
        self,
        pos: Tuple[int, int],
        button: Optional[str] = None,
        pressed: bool = False,
        scroll_dir: Optional[str] = None,
        dragging: bool = False,
    ) -> None:
        if self._closing:
            return
        self.cursor_pos = pos
        self.is_dragging = dragging

        show_clicks = bool(self.mouse_cfg.get("cursor_highlight", {}).get("show_clicks", True))

        if pressed and button:
            self.active_button = button
            if show_clicks:
                self.pulse_progress = 1.0
            else:
                self.pulse_progress = 0.0
        elif not pressed and button == self.active_button:
            self.active_button = None

        if scroll_dir:
            self.active_scroll = scroll_dir
            self._scroll_held = True
            if show_clicks:
                # Mantiene el aro contraído de forma estable mientras rueda sin parpadear
                self.pulse_progress = 0.5
            else:
                self.pulse_progress = 0.0
            self._scroll_stop_timer.start()

        self._move_to_cursor()
        self._refresh_visibility()
        self.update()

    def _move_to_cursor(self) -> None:
        if not self.cursor_pos:
            return
        radius = int(self.mouse_cfg.get("cursor_highlight", {}).get("radius", 24))
        pad = 42
        size = (radius + pad) * 2
        self.resize(size, size)
        x, y = self.cursor_pos
        self.move(x - size // 2, y - size // 2)

    def _refresh_visibility(self) -> None:
        if self._closing or not self.isEnabled():
            return
        ch_cfg = self.mouse_cfg.get("cursor_highlight", {})
        bi_cfg = self.mouse_cfg.get("button_indicator", {})

        show_indicator = bool(bi_cfg.get("show_indicator", True))
        keep_indicator = bool(bi_cfg.get("keep_indicator", False)) and show_indicator

        raw_action = (
            self.active_button is not None
            or self.active_scroll is not None
            or self.is_dragging
            or self.pulse_progress > 0.02
        )
        has_mouse_action = False if self._preview_idle_transparency else raw_action

        indicator_visible = show_indicator and (keep_indicator or has_mouse_action)
        highlight_visible = (
            bool(ch_cfg.get("always_visible", False))
            or self._preview_idle_transparency
            or (bool(ch_cfg.get("show_clicks", True)) and has_mouse_action)
        )

        should_show = bool(
            self.cursor_pos is not None and (indicator_visible or highlight_visible)
        )

        if should_show and not self.isVisible():
            self.show()
        elif not should_show and self.isVisible():
            self.hide()

    def _step_animation(self) -> None:
        if self._closing:
            return
        changed = False

        if not bool(self.mouse_cfg.get("cursor_highlight", {}).get("show_clicks", True)):
            if self.pulse_progress > 0.0:
                self.pulse_progress = 0.0
                changed = True
        elif not self._scroll_held and self.pulse_progress > 0.0:
            self.pulse_progress = max(0.0, self.pulse_progress - 0.08)
            changed = True

        if changed:
            self._refresh_visibility()
            self.update()

    def _draw_wheel_arrow(
        self, painter: QPainter, tip: QPointF, direction: str, color: QColor
    ) -> None:
        """Dibuja una flecha clara hacia arriba o hacia abajo."""
        painter.save()
        painter.setPen(
            QPen(
                color,
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(color)
        if direction == "up":
            tail = QPointF(tip.x(), tip.y() + 11.0)
            head = QPolygonF([
                tip,
                QPointF(tip.x() - 4.5, tip.y() + 5.5),
                QPointF(tip.x() + 4.5, tip.y() + 5.5),
            ])
        else:
            tail = QPointF(tip.x(), tip.y() - 11.0)
            head = QPolygonF([
                tip,
                QPointF(tip.x() - 4.5, tip.y() - 5.5),
                QPointF(tip.x() + 4.5, tip.y() - 5.5),
            ])
        painter.drawLine(tail, tip)
        painter.drawPolygon(head)
        painter.restore()

    def paintEvent(self, event) -> None:
        if self._closing:
            return

        ch_cfg = self.mouse_cfg.get("cursor_highlight", {})
        bi_cfg = self.mouse_cfg.get("button_indicator", {})

        show_clicks = bool(ch_cfg.get("show_clicks", True))
        always_visible = bool(ch_cfg.get("always_visible", False))
        show_indicator = bool(bi_cfg.get("show_indicator", True))
        keep_indicator = bool(bi_cfg.get("keep_indicator", False)) and show_indicator
        show_drag = bool(bi_cfg.get("show_drag", True)) and show_indicator

        raw_action = (
            self.active_button is not None
            or self.active_scroll is not None
            or self.is_dragging
            or (show_clicks and self.pulse_progress > 0.02)
        )
        has_mouse_action = False if self._preview_idle_transparency else raw_action

        if (
            not self._preview_idle_transparency
            and not show_indicator
            and not always_visible
            and not (show_clicks and has_mouse_action)
        ):
            return

        painter = QPainter(self)
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        idle_transparency = max(0.0, min(1.0, float(ch_cfg.get("transparency", 0.78))))
        idle_alpha = 1.0 - idle_transparency
        base_alpha = 1.0 if has_mouse_action else idle_alpha
        painter.setOpacity(max(0.0, min(1.0, base_alpha * self.global_opacity)))

        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        base_radius = float(ch_cfg.get("radius", 24))
        ring_color = rgba_to_qcolor(ch_cfg.get("color", [56, 189, 248, 220]))

        left_click_col = rgba_to_qcolor(bi_cfg.get("left_click_color", [239, 68, 68, 245]))
        mid_click_col = rgba_to_qcolor(bi_cfg.get("middle_click_color", [249, 115, 22, 245]))
        right_click_col = rgba_to_qcolor(bi_cfg.get("right_click_color", [14, 165, 233, 245]))
        wheel_color = rgba_to_qcolor(bi_cfg.get("wheel_color", [132, 204, 22, 245]))
        drag_color = rgba_to_qcolor(bi_cfg.get("drag_color", [244, 114, 182, 245]))

        effective_pulse = self.pulse_progress if show_clicks else 0.0
        scale = 1.0 - 0.22 * math.sin(effective_pulse * math.pi)
        r = base_radius * scale

        if always_visible or self._preview_idle_transparency or (show_clicks and has_mouse_action):
            painter.setPen(QPen(ring_color, 3.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, r, r)

        if show_indicator and (keep_indicator or has_mouse_action):
            out_r = r + 3.0
            arc_rect = QRectF(center.x() - out_r, center.y() - out_r, out_r * 2, out_r * 2)

            left_active = self.active_button == "left"
            right_active = self.active_button == "right"
            mid_active = self.active_button == "middle"

            left_color = left_click_col if left_active else ring_color
            left_w = 7.0 if left_active else 4.0
            painter.setPen(QPen(left_color, left_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(arc_rect, 118 * 16, 42 * 16)

            mid_color = mid_click_col if mid_active else ring_color
            mid_w = 6.0 if mid_active else 3.0
            painter.setPen(QPen(mid_color, mid_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(arc_rect, 70 * 16, 40 * 16)

            right_color = right_click_col if right_active else ring_color
            right_w = 7.0 if right_active else 4.0
            painter.setPen(QPen(right_color, right_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(arc_rect, 20 * 16, 42 * 16)

        if show_indicator and self.active_scroll == "up":
            self._draw_wheel_arrow(
                painter,
                QPointF(center.x(), center.y() - r * 0.65),
                "up",
                wheel_color,
            )
        elif show_indicator and self.active_scroll == "down":
            self._draw_wheel_arrow(
                painter,
                QPointF(center.x(), center.y() + r * 0.65),
                "down",
                wheel_color,
            )

        if show_drag and self.is_dragging:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(drag_color)

            left_tri = QPolygonF([
                QPointF(center.x() - r - 15, center.y()),
                QPointF(center.x() - r - 4, center.y() - 6),
                QPointF(center.x() - r - 4, center.y() + 6),
            ])
            right_tri = QPolygonF([
                QPointF(center.x() + r + 15, center.y()),
                QPointF(center.x() + r + 4, center.y() - 6),
                QPointF(center.x() + r + 4, center.y() + 6),
            ])
            painter.drawPolygon(left_tri)
            painter.drawPolygon(right_tri)