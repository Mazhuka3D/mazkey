"""Catálogo y evaluación de animaciones para overlays de teclado y ratón en MazKey v2."""

from dataclasses import dataclass
import math
from typing import Callable, Dict, List, Tuple


@dataclass(frozen=True)
class AnimationFrame:
    """Transformación visual calculada para un instante de la animación."""

    opacity: float = 1.0
    scale: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    blur_radius: float = 0.0


def clamp01(value: float) -> float:
    """Limita un valor numérico al rango [0.0, 1.0]."""
    return max(0.0, min(1.0, float(value)))


def ease_out_cubic(t: float) -> float:
    """Curva de desaceleración cúbica suave."""
    t = clamp01(t)
    return 1.0 - ((1.0 - t) ** 3)


def ease_in_cubic(t: float) -> float:
    """Curva de aceleración cúbica para salidas."""
    t = clamp01(t)
    return t ** 3


def smoothstep(t: float) -> float:
    """Interpolación hermítica suave entre 0 y 1."""
    t = clamp01(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out_bounce(t: float) -> float:
    """Curva con rebote amortiguado al final de la transición."""
    t = clamp01(t)
    n1 = 7.5625
    d1 = 2.75

    if t < 1.0 / d1:
        return n1 * t * t
    if t < 2.0 / d1:
        t -= 1.5 / d1
        return n1 * t * t + 0.75
    if t < 2.5 / d1:
        t -= 2.25 / d1
        return n1 * t * t + 0.9375
    t -= 2.625 / d1
    return n1 * t * t + 0.984375


def ease_out_elastic(t: float) -> float:
    """Sobre-escala rápida con oscilación suave antes de asentarse en 1.0."""
    t = clamp01(t)
    if t == 0.0 or t == 1.0:
        return t
    c4 = (2.0 * math.pi) / 3.0
    return (2.0 ** (-10.0 * t)) * math.sin((t * 10.0 - 0.75) * c4) + 1.0


def _eval_fade(phase: str, p: float) -> AnimationFrame:
    """Evalúa transición de opacidad pura."""
    if phase == "enter":
        return AnimationFrame(opacity=ease_out_cubic(p))
    if phase == "exit":
        return AnimationFrame(opacity=1.0 - ease_in_cubic(p))
    return AnimationFrame(opacity=1.0)


def _eval_zoom(phase: str, p: float) -> AnimationFrame:
    """Evalúa transición con escalado progresivo y fade."""
    if phase == "enter":
        e = ease_out_cubic(p)
        return AnimationFrame(opacity=e, scale=0.86 + 0.14 * e)
    if phase == "exit":
        e = ease_in_cubic(p)
        return AnimationFrame(opacity=1.0 - e, scale=1.0 - 0.10 * e)
    return AnimationFrame(opacity=1.0, scale=1.0)


def _eval_slide(phase: str, p: float) -> AnimationFrame:
    """Evalúa desplazamiento vertical suave con fade."""
    slide_px = 18.0
    if phase == "enter":
        e = ease_out_cubic(p)
        return AnimationFrame(opacity=e, offset_y=(1.0 - e) * slide_px)
    if phase == "exit":
        e = ease_in_cubic(p)
        return AnimationFrame(opacity=1.0 - e, offset_y=e * (slide_px * 0.65))
    return AnimationFrame(opacity=1.0, offset_y=0.0)


def _eval_bounce(phase: str, p: float) -> AnimationFrame:
    """Evalúa entrada con rebote amortiguado y salida limpia."""
    if phase == "enter":
        b = ease_out_bounce(p)
        op = clamp01(p * 2.2)
        return AnimationFrame(opacity=op, scale=0.90 + 0.10 * b, offset_y=(1.0 - b) * -10.0)
    if phase == "exit":
        e = ease_in_cubic(p)
        return AnimationFrame(opacity=1.0 - e, scale=1.0 - 0.08 * e)
    return AnimationFrame(opacity=1.0, scale=1.0)


def _eval_elastic(phase: str, p: float) -> AnimationFrame:
    """Evalúa entrada elástica con oscilación contenida."""
    if phase == "enter":
        el = ease_out_elastic(p)
        op = clamp01(p * 2.5)
        return AnimationFrame(opacity=op, scale=0.75 + 0.25 * el)
    if phase == "exit":
        e = ease_in_cubic(p)
        return AnimationFrame(opacity=1.0 - e, scale=1.0 - 0.12 * e)
    return AnimationFrame(opacity=1.0, scale=1.0)


def _eval_blur(phase: str, p: float) -> AnimationFrame:
    """Evalúa desenfoque en transiciones manteniendo nitidez en reposo/lectura."""
    max_blur = 8.0
    if phase == "enter":
        e = smoothstep(p)
        return AnimationFrame(opacity=e, blur_radius=(1.0 - e) * max_blur)
    if phase == "exit":
        e = smoothstep(p)
        return AnimationFrame(opacity=1.0 - e, blur_radius=e * max_blur)
    return AnimationFrame(opacity=1.0, blur_radius=0.0)


AnimationEvaluator = Callable[[str, float], AnimationFrame]

ANIMATION_EVALUATORS: Dict[str, AnimationEvaluator] = {
    "fade": _eval_fade,
    "zoom": _eval_zoom,
    "slide": _eval_slide,
    "bounce": _eval_bounce,
    "elastic": _eval_elastic,
    "blur": _eval_blur,
}

ANIMATION_STYLES: List[str] = list(ANIMATION_EVALUATORS.keys())

ANIMATION_LABELS: Dict[str, Tuple[str, str]] = {
    "fade": ("Desvanecer (Fade)", "Fade"),
    "zoom": ("Zoom", "Zoom"),
    "slide": ("Deslizar (Slide)", "Slide"),
    "bounce": ("Rebote (Bounce)", "Bounce"),
    "elastic": ("Elástico (Elastic)", "Elastic"),
    "blur": ("Desenfoque (Blur)", "Blur"),
}


def resolve_animation_style(style: str) -> str:
    """Normaliza el nombre de animación o devuelve 'fade' como respaldo seguro."""
    key = (style or "").strip().lower()
    return key if key in ANIMATION_EVALUATORS else "fade"


def duration_from_speed(speed: float, min_sec: float = 0.08, max_sec: float = 1.0) -> float:
    """Convierte animation_speed (0.0..1.0) en duración de transición en segundos."""
    s = clamp01(speed)
    return min_sec + (max_sec - min_sec) * s


def transition_durations(speed: float, total_duration_sec: float) -> Tuple[float, float]:
    """Devuelve (enter_sec, exit_sec) acotados a la duración total del evento."""
    total = max(0.2, float(total_duration_sec))
    enter_sec = max(0.06, min(total * 0.45, duration_from_speed(speed, min_sec=0.08, max_sec=0.55)))
    exit_sec = max(0.08, min(0.45, total * 0.35))
    return enter_sec, exit_sec


def evaluate_animation(
    style: str,
    phase: str = "hold",
    progress: float = 1.0,
    speed: float = 0.25,
) -> AnimationFrame:
    """Calcula el frame de animación para el estilo, fase ('enter', 'hold', 'exit') y progreso."""
    _ = speed  # Reservado para futuras modulaciones por velocidad
    resolved_style = resolve_animation_style(style)
    evaluator = ANIMATION_EVALUATORS[resolved_style]
    norm_phase = (phase or "hold").strip().lower()
    if norm_phase not in ("enter", "hold", "exit"):
        norm_phase = "hold"
    p = clamp01(progress)
    return evaluator(norm_phase, p)