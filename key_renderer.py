from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

from event_model import VisualEvent


def rgba_to_qcolor(rgba: List[int]) -> QColor:
    r, g, b = int(rgba[0]), int(rgba[1]), int(rgba[2])
    a = int(rgba[3]) if len(rgba) > 3 else 255
    return QColor(
        max(0, min(255, r)),
        max(0, min(255, g)),
        max(0, min(255, b)),
        max(0, min(255, a)),
    )


def _safe_radius(rect: QRectF, desired_radius: float) -> float:
    max_allowed = max(0.0, min(rect.width(), rect.height()) / 2.0)
    return max(0.0, min(float(desired_radius), max_allowed))


def _safe_font(family: str, size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    pt = max(8, int(size))
    f = QFont(family, pt, weight)
    if f.pointSize() <= 0:
        f.setPointSize(pt)
    return f


def _blend_color(base: QColor, target: QColor, ratio: float) -> QColor:
    t = max(0.0, min(1.0, float(ratio)))
    return QColor(
        int(round(base.red() + (target.red() - base.red()) * t)),
        int(round(base.green() + (target.green() - base.green()) * t)),
        int(round(base.blue() + (target.blue() - base.blue()) * t)),
        base.alpha(),
    )


class KeyRenderer:
    """Dibuja una representación gráfica de tecla o acción de ratón según la configuración."""

    def __init__(self, keyboard_cfg: dict):
        self.cfg = keyboard_cfg or {}

    def update_config(self, keyboard_cfg: dict) -> None:
        self.cfg = keyboard_cfg or {}

    def _kb_cfg(self) -> dict:
        if isinstance(self.cfg.get("keyboard"), dict):
            return self.cfg["keyboard"]
        return self.cfg

    def _display_text(self, event: VisualEvent) -> Tuple[str, str]:
        kb = self._kb_cfg()
        layout_cfg = kb.get("layout", {})
        text_cfg = kb.get("text", {})
        show_icons = bool(layout_cfg.get("show_icons", True))
        variant = text_cfg.get("variant", "contracted")

        icon = event.icon if (show_icons and event.icon) else ""

        if variant == "icons_only":
            if icon:
                return icon, ""
            return "", event.label_contracted

        if variant == "full":
            return icon, event.label_full

        return icon, event.label_contracted

    def measure_size(self, event: VisualEvent) -> Tuple[int, int]:
        kb = self._kb_cfg()
        style = kb.get("key_style", "simple")
        text_cfg = kb.get("text", {})
        base_size = max(10, int(text_cfg.get("font_size", 32)))
        icon, text = self._display_text(event)

        font = _safe_font("Segoe UI", base_size)
        metrics = QFontMetrics(font)
        content_w = metrics.horizontalAdvance(text or icon or "?")

        if style == "simple":
            w = max(72, content_w + 36)
            h = max(56, int(base_size * 1.65))
        elif style == "laptop":
            w = max(92, content_w + 42)
            h = max(70, int(base_size * 2.0))
        elif style == "low_profile":
            w = max(88, content_w + 40)
            h = max(80, int(base_size * 2.25))
        elif style == "master_key":
            h = max(102, int(base_size * 2.35))
            w = max(h, int(content_w + 64))
        else:  # "pbt"
            w = max(92, content_w + 46)
            h = max(94, int(base_size * 2.55))

        bg_cfg = kb.get("background", {})
        if bg_cfg.get("enabled", False):
            w += 16
            h += 16

        return int(w), int(h)

    def measure_keycap_width(self, event: VisualEvent, target_height: Optional[float] = None) -> float:
        w, h = self.measure_size(event)
        if target_height and h > 0:
            return float(w) * (float(target_height) / float(h))
        return float(w)

    def draw_keycap(self, painter: QPainter, rect: QRectF, event: VisualEvent) -> None:
        self.paint(painter, rect, event)

    def _fit_font_size(self, text: str, max_width: float, desired_size: int) -> int:
        desired_size = max(10, int(desired_size))
        if len(text) <= 1:
            return desired_size

        size = desired_size
        while size > 10:
            font = _safe_font("Segoe UI", size, QFont.Weight.Bold)
            if QFontMetrics(font).horizontalAdvance(text) <= max_width:
                return size
            size -= 1
        return 10

    def _build_gradient(self, rect: QRectF, c1: QColor, c2: QColor) -> QLinearGradient:
        kb = self._kb_cfg()
        direction = kb.get("gradient_direction", "vertical")
        inverted = bool(kb.get("gradient_inverted", False))

        if direction == "horizontal":
            start, end = rect.topLeft(), rect.topRight()
        elif direction == "diagonal":
            start, end = rect.topLeft(), rect.bottomRight()
        else:
            start, end = rect.topLeft(), rect.bottomLeft()

        if inverted:
            start, end = end, start

        grad = QLinearGradient(start, end)
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)
        return grad

    def paint(self, painter: QPainter, rect: QRectF, event: VisualEvent) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        kb = self._kb_cfg()
        style = kb.get("key_style", "simple")
        colors_cfg = kb.get("colors", {})
        border_cfg = kb.get("border", {})
        bg_cfg = kb.get("background", {})
        text_cfg = kb.get("text", {})
        layout_cfg = kb.get("layout", {})

        radius = float(border_cfg.get("radius", 8.0))
        border_enabled = bool(border_cfg.get("enabled", True))
        border_width = float(border_cfg.get("width", 2.0)) if border_enabled else 0.0

        is_mod = bool(event.is_modifier_only or event.modifiers)
        highlight_mods = bool(colors_cfg.get("highlight_modifiers", True))
        use_mod_style = is_mod and highlight_mods

        primary_color = rgba_to_qcolor(
            colors_cfg.get("modifier_primary", [30, 58, 138, 255])
            if use_mod_style
            else colors_cfg.get("normal_primary", [39, 39, 42, 255])
        )
        secondary_color = rgba_to_qcolor(
            colors_cfg.get("modifier_secondary", [23, 37, 84, 255])
            if use_mod_style
            else colors_cfg.get("normal_secondary", [24, 24, 27, 255])
        )
        stroke_color = rgba_to_qcolor(
            border_cfg.get("modifier_color", [96, 165, 250, 255])
            if use_mod_style
            else border_cfg.get("color", [113, 113, 122, 255])
        )
        text_color = rgba_to_qcolor(text_cfg.get("color", [244, 244, 245, 255]))

        work_rect = QRectF(rect)

        if bg_cfg.get("enabled", False):
            bg_color = rgba_to_qcolor(bg_cfg.get("color", [9, 9, 11, 140]))
            bg_r = _safe_radius(work_rect, radius + 4.0)
            bg_path = QPainterPath()
            bg_path.addRoundedRect(work_rect, bg_r, bg_r)
            painter.fillPath(bg_path, bg_color)
            work_rect.adjust(8, 8, -8, -8)

        key_rect = QRectF(work_rect)

        if style == "simple":
            r_simple = _safe_radius(key_rect, radius)
            path = QPainterPath()
            path.addRoundedRect(key_rect, r_simple, r_simple)
            if colors_cfg.get("gradient_enabled", False):
                painter.fillPath(path, self._build_gradient(key_rect, primary_color.lighter(115), secondary_color))
            else:
                painter.fillPath(path, primary_color)
            if border_enabled and border_width > 0:
                painter.setPen(QPen(stroke_color, border_width))
                painter.drawPath(path)

        elif style == "pbt":
            depth = 13.0
            inset_x = 7.0
            r_base = _safe_radius(key_rect, radius)
            base_path = QPainterPath()
            base_path.addRoundedRect(key_rect, r_base, r_base)
            painter.fillPath(base_path, secondary_color)

            top_rect = QRectF(
                key_rect.x() + inset_x,
                key_rect.y(),
                max(20.0, key_rect.width() - inset_x * 2),
                max(20.0, key_rect.height() - depth),
            )
            r_top = _safe_radius(top_rect, radius * 0.75)
            top_path = QPainterPath()
            top_path.addRoundedRect(top_rect, r_top, r_top)

            if colors_cfg.get("gradient_enabled", False):
                painter.fillPath(top_path, self._build_gradient(top_rect, primary_color.lighter(118), secondary_color))
            else:
                painter.fillPath(top_path, primary_color)

            if border_enabled and border_width > 0:
                painter.setPen(QPen(stroke_color, border_width))
                painter.drawPath(top_path)

            key_rect = top_rect

        elif style == "low_profile":
            depth = 7.0
            inset_x = 4.0
            r_base = _safe_radius(key_rect, radius)
            base_path = QPainterPath()
            base_path.addRoundedRect(key_rect, r_base, r_base)
            painter.fillPath(base_path, secondary_color)

            top_rect = QRectF(
                key_rect.x() + inset_x,
                key_rect.y(),
                max(20.0, key_rect.width() - inset_x * 2),
                max(20.0, key_rect.height() - depth),
            )
            r_top = _safe_radius(top_rect, radius * 0.85)
            top_path = QPainterPath()
            top_path.addRoundedRect(top_rect, r_top, r_top)

            if colors_cfg.get("gradient_enabled", False):
                painter.fillPath(top_path, self._build_gradient(top_rect, primary_color.lighter(112), secondary_color))
            else:
                painter.fillPath(top_path, primary_color)

            if border_enabled and border_width > 0:
                painter.setPen(QPen(stroke_color, border_width))
                painter.drawPath(top_path)

            key_rect = top_rect

        elif style == "master_key":
            silver_bright = QColor(232, 238, 246, 255)
            silver_mid = QColor(135, 145, 160, 255)
            well_dark = QColor(16, 19, 24, 255)

            min_side = min(key_rect.width(), key_rect.height())

            # 1. Marco exterior metálico con reflejo superior-izquierdo marcado
            outer_rect = QRectF(key_rect).adjusted(2.0, 2.0, -2.0, -2.0)
            r_outer = _safe_radius(outer_rect, max(14.0, min_side * 0.23))
            outer_path = QPainterPath()
            outer_path.addRoundedRect(outer_rect, r_outer, r_outer)

            outer_grad = QLinearGradient(outer_rect.topLeft(), outer_rect.bottomRight())
            outer_grad.setColorAt(0.0, _blend_color(primary_color, silver_bright, 0.72))
            outer_grad.setColorAt(0.35, _blend_color(primary_color, silver_mid, 0.45))
            outer_grad.setColorAt(0.75, _blend_color(secondary_color, well_dark, 0.65))
            outer_grad.setColorAt(1.0, _blend_color(secondary_color, well_dark, 0.88))
            painter.fillPath(outer_path, outer_grad)

            if border_enabled and border_width > 0:
                outer_edge = QLinearGradient(outer_rect.topLeft(), outer_rect.bottomRight())
                outer_edge.setColorAt(0.0, QColor(255, 255, 255, 145))
                outer_edge.setColorAt(0.5, QColor(148, 163, 184, 80))
                outer_edge.setColorAt(1.0, QColor(15, 23, 42, 160))
                painter.setPen(QPen(outer_edge, max(1.2, border_width * 0.9)))
                painter.drawPath(outer_path)

            # 2. Canal biselado intermedio uniforme en X e Y aunque la tecla se ensanche
            bezel_pad = max(10.0, min_side * 0.13)
            bezel_rect = outer_rect.adjusted(bezel_pad, bezel_pad, -bezel_pad, -bezel_pad)
            r_bezel = _safe_radius(bezel_rect, max(10.0, r_outer * 0.72))
            bezel_path = QPainterPath()
            bezel_path.addRoundedRect(bezel_rect, r_bezel, r_bezel)

            bezel_grad = QLinearGradient(bezel_rect.topLeft(), bezel_rect.bottomRight())
            bezel_grad.setColorAt(0.0, _blend_color(secondary_color, well_dark, 0.82))
            bezel_grad.setColorAt(0.5, _blend_color(primary_color, silver_mid, 0.32))
            bezel_grad.setColorAt(1.0, _blend_color(stroke_color, silver_bright, 0.68))
            painter.fillPath(bezel_path, bezel_grad)

            if border_enabled and border_width > 0:
                rim_grad = QLinearGradient(bezel_rect.topLeft(), bezel_rect.bottomRight())
                rim_grad.setColorAt(0.0, _blend_color(stroke_color, silver_bright, 0.8))
                rim_grad.setColorAt(1.0, QColor(100, 116, 139, 175))
                painter.setPen(QPen(rim_grad, max(1.8, border_width)))
                painter.drawPath(bezel_path)

            # 3. Superficie superior hundida con sombra interna y brillo sutil
            cap_pad = max(5.0, min(bezel_rect.width(), bezel_rect.height()) * 0.065)
            top_rect = bezel_rect.adjusted(cap_pad, cap_pad, -cap_pad, -cap_pad)
            r_top = _safe_radius(top_rect, max(7.0, r_bezel * 0.78))
            top_path = QPainterPath()
            top_path.addRoundedRect(top_rect, r_top, r_top)

            top_grad = QLinearGradient(top_rect.topLeft(), top_rect.bottomRight())
            top_grad.setColorAt(0.0, _blend_color(primary_color, well_dark, 0.22))
            top_grad.setColorAt(1.0, _blend_color(secondary_color, well_dark, 0.52))
            painter.fillPath(top_path, top_grad)

            painter.save()
            painter.setClipPath(top_path)
            painter.setPen(QPen(QColor(0, 0, 0, 195), 4.5))
            painter.drawPath(top_path.translated(-1.0, -1.5))
            painter.setPen(QPen(QColor(255, 255, 255, 48), 1.6))
            painter.drawPath(top_path.translated(1.0, 1.5))
            painter.restore()

            key_rect = top_rect

        else:  # "laptop"
            depth = 3.5
            r_base = _safe_radius(key_rect, radius)
            base_path = QPainterPath()
            base_path.addRoundedRect(key_rect, r_base, r_base)
            painter.fillPath(base_path, secondary_color)

            top_rect = QRectF(
                key_rect.x() + 1.5,
                key_rect.y(),
                max(20.0, key_rect.width() - 3.0),
                max(20.0, key_rect.height() - depth),
            )
            r_top = _safe_radius(top_rect, radius)
            top_path = QPainterPath()
            top_path.addRoundedRect(top_rect, r_top, r_top)

            if colors_cfg.get("gradient_enabled", False):
                painter.fillPath(top_path, self._build_gradient(top_rect, primary_color.lighter(110), secondary_color))
            else:
                painter.fillPath(top_path, primary_color)

            if border_enabled and border_width > 0:
                painter.setPen(QPen(stroke_color, border_width))
                painter.drawPath(top_path)

            key_rect = top_rect

        icon, text = self._display_text(event)
        desired_size = max(10, int(text_cfg.get("font_size", 32)))
        painter.setPen(text_color)

        if icon and text:
            icon_font = _safe_font("Segoe UI Symbol", max(14, int(desired_size * 0.65)), QFont.Weight.Bold)
            painter.setFont(icon_font)
            icon_rect = QRectF(key_rect.x(), key_rect.y() + 4, key_rect.width(), key_rect.height() * 0.45)
            painter.drawText(icon_rect, Qt.AlignmentFlag.AlignCenter, icon)

            fitted_size = self._fit_font_size(text, key_rect.width() - 14, max(12, int(desired_size * 0.55)))
            txt_font = _safe_font("Segoe UI", fitted_size, QFont.Weight.Bold)
            painter.setFont(txt_font)
            txt_rect = QRectF(
                key_rect.x(),
                key_rect.y() + key_rect.height() * 0.44,
                key_rect.width(),
                key_rect.height() * 0.5,
            )
            painter.drawText(txt_rect, Qt.AlignmentFlag.AlignCenter, text)
        else:
            content = icon or text or ""
            fitted_size = self._fit_font_size(content, key_rect.width() - 14, desired_size)
            font = _safe_font("Segoe UI", fitted_size, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(key_rect, Qt.AlignmentFlag.AlignCenter, content)

        rep_count = max(
            int(getattr(event, "repeat_count", 0) or 0),
            int(getattr(event, "count", 0) or 0),
        )
        if layout_cfg.get("repeat_count", True) and rep_count >= 2:
            badge_radius = 11.0
            center = QPointF(rect.right() - badge_radius - 2, rect.top() + badge_radius + 2)
            badge_rect = QRectF(
                center.x() - badge_radius,
                center.y() - badge_radius,
                badge_radius * 2,
                badge_radius * 2,
            )
            painter.setPen(QPen(QColor(24, 24, 27, 230), 1.5))
            painter.setBrush(QColor(250, 204, 21, 245))
            painter.drawEllipse(badge_rect)

            painter.setPen(QColor(24, 24, 27, 255))
            painter.setFont(_safe_font("Segoe UI", 9, QFont.Weight.Bold))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, str(rep_count))