from collections import deque
import math
import sys
import time
from typing import Deque, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QCursor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from key_renderer import rgba_to_qcolor
from render.mouse_layouts import (
    build_button_segments,
    build_mouse_brush,
    build_shape_path,
    clamp_rgba,
    compute_drag_ring_indicator,
    resolve_drag_mode,
    resolve_mouse_shape,
    resolve_mouse_variant,
)


class CursorOverlay(QWidget):
    """Ventana transparente y click-through centrada alrededor del cursor."""

    def __init__(self, mouse_cfg: dict, global_opacity: float = 1.0):
        super().__init__()
        self.mouse_cfg = mouse_cfg
        self.global_opacity = global_opacity
        self.appearance_cfg: dict = {}

        self.cursor_pos: Optional[Tuple[int, int]] = None
        self.active_button: Optional[str] = None     # "left" | "right" | "middle"
        self.active_scroll: Optional[str] = None     # "up" | "down"
        self.is_dragging: bool = False
        self.pulse_progress: float = 0.0
        self._scroll_held: bool = False
        self._closing: bool = False
        self._preview_idle_transparency: bool = False

        self._drag_trail: Deque[Tuple[float, float, float]] = deque(maxlen=18)
        self._drag_vector: Tuple[float, float] = (0.0, 0.0)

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

        self._scroll_stop_timer = QTimer(self)
        self._scroll_stop_timer.setSingleShot(True)
        self._scroll_stop_timer.setInterval(180)
        self._scroll_stop_timer.timeout.connect(self._on_scroll_stopped)

    def shutdown(self) -> None:
        self._closing = True
        self._anim_timer.stop()
        self._scroll_stop_timer.stop()
        self._drag_trail.clear()
        self.hide()

    def update_config(
        self,
        mouse_cfg: dict,
        global_opacity: float,
        preview_idle: bool = False,
        appearance_cfg: Optional[dict] = None,
    ) -> None:
        self.mouse_cfg = mouse_cfg
        self.global_opacity = global_opacity
        if appearance_cfg is not None:
            self.appearance_cfg = dict(appearance_cfg)
        elif not hasattr(self, "appearance_cfg"):
            self.appearance_cfg = {}
        self._preview_idle_transparency = bool(preview_idle)

        if self._preview_idle_transparency:
            self.active_button = None
            self.active_scroll = None
            self.is_dragging = False
            self.pulse_progress = 0.0
            self._drag_trail.clear()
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
        prev_pos = self.cursor_pos
        self.cursor_pos = pos
        was_dragging = self.is_dragging
        self.is_dragging = dragging

        now = time.monotonic()
        if dragging:
            if not was_dragging:
                self._drag_trail.clear()
                self._drag_vector = (0.0, 0.0)
            if prev_pos is not None:
                dx = float(pos[0] - prev_pos[0])
                dy = float(pos[1] - prev_pos[1])
                if (dx * dx + dy * dy) > 1.0:
                    vx, vy = self._drag_vector
                    self._drag_vector = (vx * 0.55 + dx * 0.45, vy * 0.55 + dy * 0.45)
            self._drag_trail.append((float(pos[0]), float(pos[1]), now))
        elif was_dragging:
            self._drag_trail.clear()
            self._drag_vector = (0.0, 0.0)

        show_clicks = bool(self.mouse_cfg.get("cursor_highlight", {}).get("show_clicks", True))

        if pressed and button:
            self.active_button = button
            self.pulse_progress = 1.0 if show_clicks else 0.0
        elif not pressed and button == self.active_button:
            self.active_button = None

        if scroll_dir:
            self.active_scroll = scroll_dir
            self._scroll_held = True
            self.pulse_progress = 0.5 if show_clicks else 0.0
            self._scroll_stop_timer.start()

        self._move_to_cursor()
        self._refresh_visibility()
        self.update()

    def _move_to_cursor(self) -> None:
        if not self.cursor_pos:
            return
        radius = int(self.mouse_cfg.get("cursor_highlight", {}).get("radius", 24))
        bi_cfg = self.mouse_cfg.get("button_indicator", {})
        drag_mode = resolve_drag_mode(bi_cfg.get("drag_mode", "both"))

        show_indicator = bool(bi_cfg.get("show_indicator", True))
        show_drag = bool(bi_cfg.get("show_drag", True)) and show_indicator
        show_drag_trail = bool(bi_cfg.get("show_drag_trail", True)) and show_indicator

        trail_pad = 140 if (self.is_dragging and show_drag_trail) else 0
        arrow_pad = 24 if (self.is_dragging and show_drag) else 0
        pad = max(48, int(radius * 0.75)) + trail_pad + arrow_pad
        size = (radius + pad) * 2
        self.resize(size, size)
        x, y = self.cursor_pos
        self.move(x - size // 2, y - size // 2)

    def _refresh_visibility(self) -> None:
        if self._closing or not self.isEnabled():
            return
        
        ch_cfg = self.mouse_cfg.get("cursor_highlight", {})
        bi_cfg = self.mouse_cfg.get("button_indicator", {})

        ch_enabled = bool(ch_cfg.get("enabled", True))
        ring_enabled = ch_enabled and bool(ch_cfg.get("ring_enabled", True))
        show_clicks = bool(ch_cfg.get("show_clicks", True)) and ring_enabled
        always_visible = bool(ch_cfg.get("always_visible", False)) and ring_enabled

        raw_show_indicator = bool(bi_cfg.get("show_indicator", True))
        show_indicator = ch_enabled and raw_show_indicator
        keep_indicator = bool(bi_cfg.get("keep_indicator", False)) and show_indicator
        show_drag = bool(bi_cfg.get("show_drag", True)) and show_indicator
        show_drag_trail = bool(bi_cfg.get("show_drag_trail", True)) and show_indicator



        raw_action = (
            self.active_button is not None
            or self.active_scroll is not None
            or self.is_dragging
            or self.pulse_progress > 0.02
        )
        has_mouse_action = False if self._preview_idle_transparency else raw_action

        indicator_visible = show_indicator and (keep_indicator or has_mouse_action)
        highlight_visible = ch_enabled and (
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

        if self._drag_trail:
            now = time.monotonic()
            before = len(self._drag_trail)
            while self._drag_trail and (now - self._drag_trail[0][2]) > 0.28:
                self._drag_trail.popleft()
            if len(self._drag_trail) != before:
                changed = True

        if changed:
            self._refresh_visibility()
            self.update()

    def _draw_wheel_arrow(
        self, painter: QPainter, tip: QPointF, direction: str, color: QColor
    ) -> None:
        """Dibuja ambas flechas en la misma zona superior, evitando invadir el aro."""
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

        span = 11.0
        head_len = 5.5
        half_w = 4.5

        if direction == "up":
            # Punta arriba, mástil hacia abajo (dentro del radio superior)
            tail = QPointF(tip.x(), tip.y() + span)
            head = QPolygonF([
                tip,
                QPointF(tip.x() - half_w, tip.y() + head_len),
                QPointF(tip.x() + half_w, tip.y() + head_len),
            ])
        else:
            # Misma franja vertical que 'up', pero punta apuntando hacia abajo
            top_y = tip.y()
            bottom_y = tip.y() + span
            tail = QPointF(tip.x(), top_y)
            down_tip = QPointF(tip.x(), bottom_y)
            head = QPolygonF([
                down_tip,
                QPointF(down_tip.x() - half_w, down_tip.y() - head_len),
                QPointF(down_tip.x() + half_w, down_tip.y() - head_len),
            ])
            painter.drawLine(tail, down_tip)
            painter.drawPolygon(head)
            painter.restore()
            return

        painter.drawLine(tail, tip)
        painter.drawPolygon(head)
        painter.restore()

    def _draw_drag_trail(self, painter: QPainter, color: QColor) -> None:
        """Dibuja la estela de arrastre en coordenadas locales de la ventana."""
        if len(self._drag_trail) < 2:
            return
        now = time.monotonic()
        pts = list(self._drag_trail)
        for i in range(1, len(pts)):
            x0, y0, _ = pts[i - 1]
            x1, y1, ts1 = pts[i]
            age_ratio = max(0.0, min(1.0, 1.0 - (now - ts1) / 0.28))
            frac = (i / len(pts)) * age_ratio
            if frac <= 0.02:
                continue
            seg_col = QColor(color)
            seg_col.setAlpha(int(color.alpha() * frac * 0.75))
            pen = QPen(seg_col, max(2.0, 8.0 * frac), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(
                QPointF(x0 - self.x(), y0 - self.y()),
                QPointF(x1 - self.x(), y1 - self.y()),
            )

    def _draw_drag_ring_arrow(
        self, painter: QPainter, center: QPointF, radius: float, shape: str, color: QColor
    ) -> None:
        """Dibuja únicamente el triángulo exterior direccional alrededor del perímetro."""
        dx, dy = self._drag_vector
        pos, angle = compute_drag_ring_indicator(center, radius, shape, dx, dy)
        painter.save()
        painter.translate(pos)
        painter.rotate(math.degrees(angle))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        arrow = QPolygonF([
            QPointF(10.0, 0.0),
            QPointF(-5.0, -5.5),
            QPointF(-2.5, 0.0),
            QPointF(-5.0, 5.5),
        ])
        painter.drawPolygon(arrow)
        painter.restore()

    def paintEvent(self, event) -> None:
        ch_cfg = self.mouse_cfg.get("cursor_highlight", {})
        bi_cfg = self.mouse_cfg.get("button_indicator", {})

        ch_enabled = bool(ch_cfg.get("enabled", True))
        ring_enabled = ch_enabled and bool(ch_cfg.get("ring_enabled", True))
        show_clicks = bool(ch_cfg.get("show_clicks", True)) and ring_enabled
        always_visible = bool(ch_cfg.get("always_visible", False)) and ring_enabled

        raw_show_indicator = bool(bi_cfg.get("show_indicator", True))
        show_indicator = ch_enabled and raw_show_indicator
        keep_indicator = bool(bi_cfg.get("keep_indicator", False)) and show_indicator
        show_drag = bool(bi_cfg.get("show_drag", True)) and show_indicator
        show_drag_trail = bool(bi_cfg.get("show_drag_trail", True)) and show_indicator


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
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            idle_transparency = max(0.0, min(1.0, float(ch_cfg.get("transparency", 0.78))))
            idle_alpha = 1.0 - idle_transparency
            base_alpha = 1.0 if has_mouse_action else idle_alpha
            painter.setOpacity(max(0.0, min(1.0, base_alpha * self.global_opacity)))

            center = QPointF(self.width() / 2.0, self.height() / 2.0)
            base_radius = float(ch_cfg.get("radius", 24))
            app_cfg = getattr(self, "appearance_cfg", {}) or {}
            shape = resolve_mouse_shape(
                app_cfg.get("mouse_layout_shape")
                or ch_cfg.get("shape")
                or bi_cfg.get("shape")
                or "circle"
            )
            variant = resolve_mouse_variant(
                app_cfg.get("mouse_layout_variant")
                or ch_cfg.get("variant")
                or bi_cfg.get("variant")
                or "none"
            )

            ring_rgba = clamp_rgba(ch_cfg.get("color"), (56, 189, 248, 220))
            ring_color = rgba_to_qcolor(ring_rgba)

            left_click_col = rgba_to_qcolor(clamp_rgba(bi_cfg.get("left_click_color"), (239, 68, 68, 245)))
            mid_click_col = rgba_to_qcolor(clamp_rgba(bi_cfg.get("middle_click_color"), (249, 115, 22, 245)))
            right_click_col = rgba_to_qcolor(clamp_rgba(bi_cfg.get("right_click_color"), (14, 165, 233, 245)))
            wheel_color = rgba_to_qcolor(clamp_rgba(bi_cfg.get("wheel_color"), (132, 204, 22, 245)))
            drag_color = rgba_to_qcolor(clamp_rgba(bi_cfg.get("drag_color"), (244, 114, 182, 245)))

            if show_drag_trail and self.is_dragging:
                self._draw_drag_trail(painter, drag_color)

            effective_pulse = self.pulse_progress if show_clicks else 0.0
            scale = 1.0 - 0.22 * math.sin(effective_pulse * math.pi)
            r = base_radius * scale

            shape_path = build_shape_path(center, r, shape=shape)
            if ring_enabled and (
                always_visible
                or self._preview_idle_transparency
                or (bool(ch_cfg.get("show_clicks", True)) and has_mouse_action)
            ):
                if variant == "inner_gradient":
                    painter.save()
                    painter.setClipPath(shape_path)

                    # Radio efectivo para que el degradado cubra esquinas y diagonales del layout
                    if shape == "circle":
                        grad_radius = r * 1.05
                    elif shape in ("square_0", "rounded_square"):
                        grad_radius = r * 1.38
                    else:  # square_45 / rounded_diamond
                        grad_radius = r * 1.42

                    # Corte interior circular con caída suave hasta alpha = 0
                    inner_stop = 0.40  # ~40% del radio: centro transparente, borde interior difuminado
                    grad = QRadialGradient(center, grad_radius)

                    c_transparent = QColor(ring_color)
                    c_transparent.setAlpha(0)

                    c_mid = QColor(ring_color)
                    c_mid.setAlpha(max(12, int(ring_color.alpha() * 0.22)))

                    c_edge = QColor(ring_color)
                    c_edge.setAlpha(max(35, int(ring_color.alpha() * 0.62)))

                    grad.setColorAt(0.0, c_transparent)
                    grad.setColorAt(inner_stop, c_transparent)
                    grad.setColorAt(inner_stop + (1.0 - inner_stop) * 0.45, c_mid)
                    grad.setColorAt(1.0, c_edge)

                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(grad))
                    painter.drawRect(shape_path.boundingRect().adjusted(-12, -12, 12, 12))
                    painter.restore()

                    # Contorno principal del layout
                    painter.setPen(QPen(ring_color, 3.0))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(shape_path)

                elif variant == "outer_gradient":
                    stroker = QPainterPathStroker()
                    stroker.setWidth(max(8.0, r * 0.34))
                    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    halo_outer = stroker.createStroke(shape_path).subtracted(shape_path)

                    painter.save()
                    painter.setClipPath(halo_outer)

                    grad_radius = max(4.0, r * 1.45)
                    grad = QRadialGradient(center, grad_radius)
                    c_start = QColor(ring_color)
                    c_start.setAlpha(max(25, int(ring_color.alpha() * 0.48)))
                    c_end = QColor(ring_color)
                    c_end.setAlpha(0)

                    # Ajuste aproximado de paradas para que caiga hacia el borde exterior
                    grad.setColorAt(0.65, c_start)
                    grad.setColorAt(1.0, c_end)

                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(grad))
                    painter.drawRect(halo_outer.boundingRect().adjusted(-16, -16, 16, 16))
                    painter.restore()

                    painter.setPen(QPen(ring_color, 3.0))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(shape_path)

                elif variant == "dual_gradient":
                    stroker = QPainterPathStroker()
                    stroker.setWidth(max(6.0, r * 0.22))
                    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    halo_path = stroker.createStroke(shape_path)

                    halo_color = QColor(ring_color)
                    halo_color.setAlpha(max(20, int(ring_color.alpha() * 0.30)))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(halo_color)
                    painter.drawPath(halo_path)

                    painter.setPen(QPen(ring_color, 3.0))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(shape_path)
                else:
                    painter.setPen(QPen(ring_color, 3.0))
                    if variant in ("solid", "none"):
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                    else:
                        painter.setBrush(build_mouse_brush(center, r, ring_rgba, variant=variant))
                    painter.drawPath(shape_path)

            if show_indicator and (keep_indicator or has_mouse_action):
                left_active = self.active_button == "left"
                right_active = self.active_button == "right"
                mid_active = self.active_button == "middle"

                if shape == "circle":
                    out_r = r + 3.0
                    arc_rect = QRectF(center.x() - out_r, center.y() - out_r, out_r * 2, out_r * 2)

                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(
                        QPen(
                            left_click_col if left_active else ring_color,
                            7.0 if left_active else 4.0,
                            Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap,
                        )
                    )
                    painter.drawArc(arc_rect, 118 * 16, 42 * 16)

                    painter.setPen(
                        QPen(
                            mid_click_col if mid_active else ring_color,
                            6.0 if mid_active else 3.0,
                            Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap,
                        )
                    )
                    painter.drawArc(arc_rect, 70 * 16, 40 * 16)

                    painter.setPen(
                        QPen(
                            right_click_col if right_active else ring_color,
                            7.0 if right_active else 4.0,
                            Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap,
                        )
                    )
                    painter.drawArc(arc_rect, 20 * 16, 42 * 16)
                else:
                    segments = build_button_segments(center, r, shape=shape, active_button=self.active_button)
                    color_map = {
                        "left": left_click_col,
                        "middle": mid_click_col,
                        "right": right_click_col,
                    }
                    for btn_key in ("left", "middle", "right"):
                        seg_path: Optional[QPainterPath] = segments.get(btn_key)
                        if seg_path is None or seg_path.isEmpty():
                            continue
                        col = color_map[btn_key] if self.active_button == btn_key else ring_color
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(col)
                        painter.drawPath(seg_path)

            if show_indicator and self.active_scroll in ("up", "down"):
                self._draw_wheel_arrow(
                    painter,
                    QPointF(center.x(), center.y() - r * 0.65),
                    self.active_scroll,
                    wheel_color,
                )

            if show_drag and self.is_dragging:
                self._draw_drag_ring_arrow(painter, center, r, shape, drag_color)
        finally:
            painter.end()