"""Combinaciones de color (presets) y utilidades RGBA/HEX para teclas en MazKey v2."""

from dataclasses import dataclass
import copy
from typing import Any, Dict, List, Optional, Tuple, Union

from PySide6.QtGui import QColor

RGBA = Tuple[int, int, int, int]


@dataclass(frozen=True)
class ColorComboPreset:
    """Define una combinación cromática completa para teclas normales y modificadoras."""

    name: str
    normal_primary: RGBA
    normal_secondary: RGBA
    modifier_primary: RGBA
    modifier_secondary: RGBA
    border_color: RGBA
    modifier_border_color: RGBA
    text_color: RGBA

    def to_dict(self) -> Dict[str, List[int]]:
        """Convierte el preset al formato de listas RGBA esperado por config_manager."""
        return {
            "normal_primary": list(self.normal_primary),
            "normal_secondary": list(self.normal_secondary),
            "modifier_primary": list(self.modifier_primary),
            "modifier_secondary": list(self.modifier_secondary),
            "border_color": list(self.border_color),
            "modifier_border_color": list(self.modifier_border_color),
            "text_color": list(self.text_color),
        }


def clamp_rgba(values: Any, fallback: RGBA) -> RGBA:
    """Normaliza una secuencia de 3 o 4 enteros a una tupla RGBA en [0, 255]."""
    if not isinstance(values, (list, tuple)) or len(values) < 3:
        return fallback
    r = max(0, min(255, int(values[0])))
    g = max(0, min(255, int(values[1])))
    b = max(0, min(255, int(values[2])))
    a = max(0, min(255, int(values[3]))) if len(values) >= 4 else fallback[3]
    return (r, g, b, a)


def rgba_to_hex(rgba: RGBA, include_alpha: bool = False) -> str:
    """Convierte una tupla RGBA a formato HTML (#RRGGBB o #RRGGBBAA)."""
    r, g, b, a = clamp_rgba(rgba, (244, 244, 245, 255))
    if include_alpha:
        return f"#{r:02X}{g:02X}{b:02X}{a:02X}"
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_rgba(hex_str: str, alpha: int = 255, fallback: RGBA = (244, 244, 245, 255)) -> RGBA:
    """Convierte una cadena HTML (#RGB, #RRGGBB o #RRGGBBAA) a tupla RGBA."""
    if not isinstance(hex_str, str):
        return fallback
    cleaned = hex_str.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) == 6:
        try:
            r = int(cleaned[0:2], 16)
            g = int(cleaned[2:4], 16)
            b = int(cleaned[4:6], 16)
            a = max(0, min(255, int(alpha)))
            return (r, g, b, a)
        except ValueError:
            return fallback
    if len(cleaned) == 8:
        try:
            r = int(cleaned[0:2], 16)
            g = int(cleaned[2:4], 16)
            b = int(cleaned[4:6], 16)
            a = int(cleaned[6:8], 16)
            return (r, g, b, a)
        except ValueError:
            return fallback
    return fallback

def _rgba_to_hex_rgb(rgba: list[int] | tuple[int, ...]) -> str:
    r, g, b = int(rgba[0]), int(rgba[1]), int(rgba[2])
    return f"#{r:02X}{g:02X}{b:02X}"


def _hex_rgb_to_rgba(hex_text: str, current_alpha: int = 255) -> list[int]:
    cleaned = (hex_text or "").strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError("Formato esperado #RRGGBB")
    col = QColor(f"#{cleaned}")
    if not col.isValid():
        raise ValueError("Color hexadecimal inválido")
    alpha = max(0, min(255, int(current_alpha)))
    return [col.red(), col.green(), col.blue(), alpha]


def rgba_to_qcolor(rgba: RGBA, alpha_multiplier: float = 1.0) -> QColor:
    """Convierte una tupla RGBA en QColor aplicando un multiplicador opcional de opacidad."""
    r, g, b, a = clamp_rgba(rgba, (244, 244, 245, 255))
    factor = max(0.0, min(1.0, float(alpha_multiplier)))
    return QColor(r, g, b, max(0, min(255, int(round(a * factor)))))


COLOR_COMBO_PRESETS: Dict[str, ColorComboPreset] = {
    "Mazhuka": ColorComboPreset(
        name="Mazhuka",
        normal_primary=(64, 64, 64, 240),
        normal_secondary=(33, 33, 33, 245),
        modifier_primary=(56, 132, 255, 250),
        modifier_secondary=(0, 0, 0, 250),
        border_color=(68, 68, 68, 255),
        modifier_border_color=(57, 57, 57, 255),
        text_color=(249, 216, 1, 200),
    ),
    "Charcoal": ColorComboPreset(
        name="Charcoal",
        normal_primary=(39, 39, 42, 240),
        normal_secondary=(24, 24, 27, 245),
        modifier_primary=(63, 63, 70, 250),
        modifier_secondary=(39, 39, 42, 250),
        border_color=(113, 113, 122, 255),
        modifier_border_color=(161, 161, 170, 255),
        text_color=(244, 244, 245, 255),
    ),
    "Bumblebee": ColorComboPreset(
        name="Bumblebee",
        normal_primary=(234, 179, 8, 240),
        normal_secondary=(24, 24, 27, 245),
        modifier_primary=(250, 204, 21, 250),
        modifier_secondary=(39, 39, 42, 250),
        border_color=(24, 24, 27, 255),
        modifier_border_color=(254, 240, 138, 255),
        text_color=(24, 24, 27, 255),
    ),
    "Silver": ColorComboPreset(
        name="Silver",
        normal_primary=(161, 161, 170, 240),
        normal_secondary=(113, 113, 122, 240),
        modifier_primary=(212, 212, 216, 250),
        modifier_secondary=(161, 161, 170, 250),
        border_color=(228, 228, 231, 255),
        modifier_border_color=(250, 250, 250, 255),
        text_color=(24, 24, 27, 255),
    ),
    "Stone": ColorComboPreset(
        name="Stone",
        normal_primary=(120, 113, 108, 240),
        normal_secondary=(87, 83, 78, 240),
        modifier_primary=(168, 162, 158, 250),
        modifier_secondary=(120, 113, 108, 250),
        border_color=(214, 211, 209, 255),
        modifier_border_color=(245, 245, 244, 255),
        text_color=(250, 250, 249, 255),
    ),
    "Cyber": ColorComboPreset(
        name="Cyber",
        normal_primary=(15, 23, 42, 240),
        normal_secondary=(8, 47, 73, 240),
        modifier_primary=(14, 116, 144, 250),
        modifier_secondary=(22, 78, 99, 250),
        border_color=(34, 211, 238, 255),
        modifier_border_color=(232, 121, 249, 255),
        text_color=(224, 242, 254, 255),
    ),
    "Blue": ColorComboPreset(
        name="Blue",
        normal_primary=(30, 58, 138, 240),
        normal_secondary=(23, 37, 84, 240),
        modifier_primary=(37, 99, 235, 250),
        modifier_secondary=(29, 78, 216, 250),
        border_color=(147, 197, 253, 255),
        modifier_border_color=(191, 219, 254, 255),
        text_color=(239, 246, 255, 255),
    ),
    "Yellow": ColorComboPreset(
        name="Yellow",
        normal_primary=(161, 98, 7, 240),
        normal_secondary=(113, 63, 18, 240),
        modifier_primary=(202, 138, 4, 250),
        modifier_secondary=(161, 98, 7, 250),
        border_color=(253, 224, 71, 255),
        modifier_border_color=(254, 240, 138, 255),
        text_color=(254, 252, 232, 255),
    ),
    "Green": ColorComboPreset(
        name="Green",
        normal_primary=(20, 83, 45, 240),
        normal_secondary=(5, 46, 22, 240),
        modifier_primary=(22, 163, 74, 250),
        modifier_secondary=(21, 128, 61, 250),
        border_color=(134, 239, 172, 255),
        modifier_border_color=(187, 247, 208, 255),
        text_color=(240, 253, 244, 255),
    ),
    "Pink": ColorComboPreset(
        name="Pink",
        normal_primary=(131, 24, 67, 240),
        normal_secondary=(80, 7, 36, 240),
        modifier_primary=(219, 39, 119, 250),
        modifier_secondary=(157, 23, 77, 250),
        border_color=(249, 168, 212, 255),
        modifier_border_color=(251, 207, 232, 255),
        text_color=(253, 242, 248, 255),
    ),
    "Red": ColorComboPreset(
        name="Red",
        normal_primary=(127, 29, 29, 240),
        normal_secondary=(69, 10, 10, 240),
        modifier_primary=(220, 38, 38, 250),
        modifier_secondary=(153, 27, 27, 250),
        border_color=(252, 165, 165, 255),
        modifier_border_color=(254, 202, 202, 255),
        text_color=(254, 242, 242, 255),
    ),
    "Pansy": ColorComboPreset(
        name="Pansy",
        normal_primary=(88, 28, 135, 240),
        normal_secondary=(59, 7, 100, 240),
        modifier_primary=(147, 51, 234, 250),
        modifier_secondary=(107, 33, 168, 250),
        border_color=(216, 180, 254, 255),
        modifier_border_color=(233, 213, 255, 255),
        text_color=(250, 245, 255, 255),
    ),
    "Eclipse": ColorComboPreset(
        name="Eclipse",
        normal_primary=(30, 27, 75, 240),
        normal_secondary=(15, 23, 42, 240),
        modifier_primary=(79, 70, 229, 250),
        modifier_secondary=(49, 46, 129, 250),
        border_color=(165, 180, 252, 255),
        modifier_border_color=(199, 210, 254, 255),
        text_color=(238, 242, 255, 255),
    ),
}

# Compatibilidad con importaciones antiguas desde config_manager / settings_window / overlay_qt
COLOR_PRESETS: Dict[str, Dict[str, List[int]]] = {
    name: preset.to_dict() for name, preset in COLOR_COMBO_PRESETS.items()
}
COLOR_COMBOS: Dict[str, ColorComboPreset] = COLOR_COMBO_PRESETS
COLOR_PRESET_NAMES: List[str] = list(COLOR_COMBO_PRESETS.keys())


def resolve_color_preset(name: Optional[Union[str, ColorComboPreset]]) -> ColorComboPreset:
    """Busca un preset por nombre (sin distinguir mayúsculas) o devuelve Mazhuka."""
    if isinstance(name, ColorComboPreset):
        return name
    if not name:
        return COLOR_COMBO_PRESETS["Mazhuka"]
    target = name.strip().lower()
    for key, preset in COLOR_COMBO_PRESETS.items():
        if key.lower() == target:
            return preset
    return COLOR_COMBO_PRESETS["Mazhuka"]


def apply_color_preset_to_keyboard_cfg(
    keyboard_cfg: Dict[str, Any],
    preset_name: Union[str, ColorComboPreset],
) -> Dict[str, Any]:
    """Devuelve una copia de keyboard_cfg aplicando la combinación de color indicada."""
    preset = resolve_color_preset(preset_name)
    updated = copy.deepcopy(keyboard_cfg if isinstance(keyboard_cfg, dict) else {})

    updated["color_preset"] = preset.name

    colors = updated.setdefault("colors", {})
    colors["normal_primary"] = list(preset.normal_primary)
    colors["normal_secondary"] = list(preset.normal_secondary)
    colors["modifier_primary"] = list(preset.modifier_primary)
    colors["modifier_secondary"] = list(preset.modifier_secondary)

    border = updated.setdefault("border", {})
    border["color"] = list(preset.border_color)
    border["modifier_color"] = list(preset.modifier_border_color)

    text = updated.setdefault("text", {})
    text["color"] = list(preset.text_color)

    return updated