"""Formas, degradados y anclajes proporcionales para el layout del ratón en MazKey v2."""

from dataclasses import dataclass
import math
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QLinearGradient,
    QPainterPath,
    QPainterPathStroker,
    QPolygonF,
    QRadialGradient,
)

RGBA = Tuple[int, int, int, int]

MOUSE_SHAPES: List[str] = [
    "circle",
    "square_0",
    "square_45",
    "rounded_square",
]

MOUSE_VARIANTS: List[str] = [
    "solid",
    "gradient",
    "alpha_ring",
    "inner_gradient",
    "outer_gradient",
    "alpha_fill",
]

DRAG_INDICATOR_MODES: List[str] = [
    "ring_arrow",
    "trail",
    "both",
]


@dataclass(frozen=True)
class MouseAnchor:
    """Punto de anclaje en píxeles para un indicador de ratón."""

    name: str
    offset: QPointF
    radius_scale: float = 0.22
    angle_deg: float = 0.0
    outward_offset: float = 0.0


def clamp_rgba(values: Optional[Sequence[int]], fallback: RGBA) -> RGBA:
    """Normaliza una secuencia RGBA a 4 enteros en el rango [0, 255]."""
    if not values or len(values) < 3:
        return fallback
    r = max(0, min(255, int(values[0])))
    g = max(0, min(255, int(values[1])))
    b = max(0, min(255, int(values[2])))
    a = max(0, min(255, int(values[3]))) if len(values) >= 4 else fallback[3]
    return (r, g, b, a)


def resolve_mouse_shape(shape: Optional[str]) -> str:
    """Normaliza la forma solicitada o devuelve 'circle' como respaldo."""
    key = (shape or "circle").strip().lower()
    return key if key in MOUSE_SHAPES else "circle"


def resolve_mouse_variant(variant: Optional[str]) -> str:
    """Normaliza la variante visual solicitada o devuelve 'solid' como respaldo."""
    key = (variant or "solid").strip().lower()
    return key if key in MOUSE_VARIANTS else "solid"


def resolve_drag_mode(mode: Optional[str]) -> str:
    """Normaliza el modo de visualización de arrastre ('ring_arrow' | 'trail' | 'both')."""
    key = (mode or "both").strip().lower()
    if key in ("directional", "arrow", "ring"):
        return "ring_arrow"
    if key in ("estela", "trace"):
        return "trail"
    return key if key in DRAG_INDICATOR_MODES else "both"


def rgba_to_qcolor(rgba: RGBA, alpha_multiplier: float = 1.0) -> QColor:
    """Convierte una tupla RGBA en QColor aplicando un multiplicador de alfa opcional."""
    r, g, b, a = clamp_rgba(rgba, (56, 189, 248, 220))
    scaled_a = max(0, min(255, int(round(a * max(0.0, min(1.0, alpha_multiplier))))))
    return QColor(r, g, b, scaled_a)


def build_shape_path(
    center: QPointF,
    radius: float,
    shape: str = "circle",
    corner_radius_ratio: float = 0.22,
) -> QPainterPath:
    """Construye un QPainterPath centrado para la forma solicitada del layout de ratón."""
    radius = max(4.0, float(radius))
    resolved = resolve_mouse_shape(shape)
    path = QPainterPath()

    if resolved == "square_0":
        side = radius * 1.85
        rect = QRectF(center.x() - side / 2.0, center.y() - side / 2.0, side, side)
        path.addRect(rect)
        return path

    if resolved == "square_45":
        half = radius * 1.32
        poly = QPolygonF([
            QPointF(center.x(), center.y() - half),
            QPointF(center.x() + half, center.y()),
            QPointF(center.x(), center.y() + half),
            QPointF(center.x() - half, center.y()),
        ])
        path.addPolygon(poly)
        path.closeSubpath()
        return path

    if resolved == "rounded_square":
        side = radius * 1.9
        rect = QRectF(center.x() - side / 2.0, center.y() - side / 2.0, side, side)
        r_corner = max(2.0, min(side * 0.45, side * corner_radius_ratio))
        path.addRoundedRect(rect, r_corner, r_corner)
        return path

    rect = QRectF(center.x() - radius, center.y() - radius, radius * 2.0, radius * 2.0)
    path.addEllipse(rect)
    return path


def build_indicator_path(
    anchor: MouseAnchor,
    base_radius: float,
    shape: str = "circle",
) -> QPainterPath:
    """Construye el trazado de un indicador sobresaliente acoplado a la forma del aro."""
    r = max(2.0, float(base_radius) * float(anchor.radius_scale))
    resolved = resolve_mouse_shape(shape)
    path = QPainterPath()

    if resolved == "square_45":
        half = r * 0.92
        poly = QPolygonF([
            QPointF(anchor.offset.x(), anchor.offset.y() - half),
            QPointF(anchor.offset.x() + half, anchor.offset.y()),
            QPointF(anchor.offset.x(), anchor.offset.y() + half),
            QPointF(anchor.offset.x() - half, anchor.offset.y()),
        ])
        path.addPolygon(poly)
        path.closeSubpath()
        return path

    if resolved in ("square_0", "rounded_square"):
        rect = QRectF(anchor.offset.x() - r, anchor.offset.y() - r, r * 2.0, r * 2.0)
        corner = r * (0.15 if resolved == "square_0" else 0.45)
        path.addRoundedRect(rect, corner, corner)
        return path

    rect = QRectF(anchor.offset.x() - r, anchor.offset.y() - r, r * 2.0, r * 2.0)
    path.addEllipse(rect)
    return path


def compute_mouse_anchors(center: QPointF, radius: float, shape: str = "circle") -> Dict[str, MouseAnchor]:
    """Calcula anclajes proporcionales para botones, rueda y arrastre según forma y radio."""
    r = max(4.0, float(radius))
    resolved = resolve_mouse_shape(shape)
    spread = r * (0.95 if resolved == "square_45" else 0.85)
    outward = r * 0.14
    angle_rad = math.radians(35.0)

    left_pos = QPointF(
        center.x() - math.cos(angle_rad) * spread - outward * 0.5,
        center.y() - math.sin(angle_rad) * 0.35 * r,
    )
    right_pos = QPointF(
        center.x() + math.cos(angle_rad) * spread + outward * 0.5,
        center.y() - math.sin(angle_rad) * 0.35 * r,
    )
    middle_pos = QPointF(center.x(), center.y() - r * 0.82 - outward * 0.4)
    drag_pos = QPointF(center.x(), center.y() + r * 0.92 + outward * 0.4)

    return {
        "left": MouseAnchor("left", left_pos, radius_scale=0.24, angle_deg=-35.0, outward_offset=outward),
        "right": MouseAnchor("right", right_pos, radius_scale=0.24, angle_deg=35.0, outward_offset=outward),
        "middle": MouseAnchor("middle", middle_pos, radius_scale=0.20, angle_deg=0.0, outward_offset=outward),
        "wheel": MouseAnchor("wheel", middle_pos, radius_scale=0.26, angle_deg=0.0, outward_offset=outward),
        "drag": MouseAnchor("drag", drag_pos, radius_scale=0.22, angle_deg=180.0, outward_offset=outward),
    }

def _stroke_segment_path(
    base_path: QPainterPath,
    start_pct: float,
    end_pct: float,
    outward_px: float,
    stroke_width: float,
) -> QPainterPath:
    """Extrae un tramo del perímetro, lo desplaza levemente hacia fuera y le da grosor."""
    length = base_path.length()
    if length <= 1.0:
        return QPainterPath()

    steps = 12
    eps = min(0.01, 0.5 / max(1.0, length))
    pts: List[QPointF] = []

    for i in range(steps + 1):
        frac = start_pct + (end_pct - start_pct) * (i / steps)
        pct = max(0.0, min(1.0, frac))
        pt = base_path.pointAtPercent(pct)

        p_prev = base_path.pointAtPercent(max(0.0, pct - eps))
        p_next = base_path.pointAtPercent(min(1.0, pct + eps))
        tx = p_next.x() - p_prev.x()
        ty = p_next.y() - p_prev.y()
        mag = math.hypot(tx, ty)

        if mag > 1e-6:
            tx /= mag
            ty /= mag
            # Normal perpendicular a la tangente
            nx, ny = -ty, tx
        else:
            angle_rad = math.radians(base_path.angleAtPercent(pct))
            nx, ny = -math.sin(angle_rad), -math.cos(angle_rad)

        pts.append(QPointF(pt.x() + nx * outward_px, pt.y() + ny * outward_px))

    sub = QPainterPath()
    sub.moveTo(pts[0])
    for pt in pts[1:]:
        sub.lineTo(pt)

    stroker = QPainterPathStroker()
    stroker.setWidth(stroke_width)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(sub)

def build_button_segments(
    center: QPointF,
    radius: float,
    shape: str = "circle",
    active_button: Optional[str] = None,
) -> Dict[str, QPainterPath]:
    """Devuelve los trazados de segmentos sobresalientes para left, middle y right."""
    resolved = resolve_mouse_shape(shape)
    base_path = build_shape_path(center, radius, shape=resolved)
    outward = max(2.0, radius * 0.11)

    widths = {
        "left": 6.5 if active_button == "left" else 3.8,
        "middle": 5.8 if active_button == "middle" else 3.2,
        "right": 6.5 if active_button == "right" else 3.8,
    }

    if resolved == "square_45":
        ranges = {
            "left": (0.86, 0.965),
            "middle": (0.982, 0.018),
            "right": (0.035, 0.14),
        }
    elif resolved in ("square_0", "rounded_square"):
        ranges = {
            "left": (0.71, 0.805),
            "middle": (0.825, 0.915),
            "right": (0.935, 0.025),
        }
    else:
        ranges = {
            "left": (0.65, 0.725),
            "middle": (0.738, 0.762),
            "right": (0.775, 0.85),
        }

    segments: Dict[str, QPainterPath] = {}
    for key, (start_pct, end_pct) in ranges.items():
        if start_pct > end_pct:
            p1 = _stroke_segment_path(base_path, start_pct, 1.0, outward, widths[key])
            p2 = _stroke_segment_path(base_path, 0.0, end_pct, outward, widths[key])
            segments[key] = p1.united(p2)
        else:
            segments[key] = _stroke_segment_path(base_path, start_pct, end_pct, outward, widths[key])
    return segments


def compute_drag_ring_indicator(
    center: QPointF,
    radius: float,
    shape: str,
    dx: float,
    dy: float,
) -> Tuple[QPointF, float]:
    """Calcula posición exterior sobre el perímetro y ángulo (rad) para la flecha de arrastre."""
    resolved = resolve_mouse_shape(shape)
    angle = math.atan2(dy, dx) if (abs(dx) + abs(dy)) > 0.01 else 0.0
    outward = max(8.0, radius * 0.34)

    if resolved == "circle":
        pos = QPointF(
            center.x() + math.cos(angle) * (radius + outward),
            center.y() + math.sin(angle) * (radius + outward),
        )
        return pos, angle

    path = build_shape_path(center, radius + outward, shape=resolved)
    norm_angle = (angle + 2.0 * math.pi) % (2.0 * math.pi)
    pct = norm_angle / (2.0 * math.pi)
    return path.pointAtPercent(pct), angle


def build_mouse_brush(
    center: QPointF,
    radius: float,
    base_rgba: RGBA,
    variant: str = "solid",
    alpha_multiplier: float = 1.0,
) -> QBrush:
    """Genera el QBrush correspondiente a la variante visual del cuerpo del cursor."""
    primary = rgba_to_qcolor(base_rgba, alpha_multiplier)
    resolved = resolve_mouse_variant(variant)

    if resolved == "gradient":
        grad = QLinearGradient(
            QPointF(center.x() - radius, center.y() - radius),
            QPointF(center.x() + radius, center.y() + radius),
        )
        grad.setColorAt(0.0, primary.lighter(120))
        grad.setColorAt(1.0, primary.darker(130))
        return QBrush(grad)

    if resolved == "inner_gradient":
        grad = QRadialGradient(center, max(4.0, float(radius)))
        inner = QColor(primary)
        inner.setAlpha(max(20, int(primary.alpha() * 0.25)))
        grad.setColorAt(0.0, inner)
        grad.setColorAt(0.75, primary)
        grad.setColorAt(1.0, primary.lighter(115))
        return QBrush(grad)

    if resolved == "outer_gradient":
        grad = QRadialGradient(center, max(4.0, float(radius)))
        outer = QColor(primary)
        outer.setAlpha(max(15, int(primary.alpha() * 0.20)))
        grad.setColorAt(0.0, primary)
        grad.setColorAt(0.65, primary)
        grad.setColorAt(1.0, outer)
        return QBrush(grad)

    if resolved == "alpha_fill":
        translucent = QColor(primary)
        translucent.setAlpha(max(25, int(primary.alpha() * 0.40)))
        return QBrush(translucent, Qt.BrushStyle.SolidPattern)

    if resolved == "alpha_ring":
        grad = QConicalGradient(center, 0.0)
        edge = QColor(primary)
        edge.setAlpha(int(primary.alpha() * 0.35))
        grad.setColorAt(0.0, primary)
        grad.setColorAt(0.5, edge)
        grad.setColorAt(1.0, primary)
        return QBrush(grad)

    return QBrush(primary, Qt.BrushStyle.SolidPattern)