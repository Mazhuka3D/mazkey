"""Presets geométricos y de superficie para el renderizado de teclas en MazKey v2."""

import copy
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

RGBA = Tuple[int, int, int, int]


@dataclass(frozen=True)
class KeyStylePreset:
    """Define los parámetros visuales base de un perfil de tecla."""

    key: str
    display_name: str
    gradient_enabled: bool
    normal_primary: RGBA
    normal_secondary: RGBA
    border_enabled: bool
    border_width: float
    border_radius: float
    padding_x_ratio: float = 0.28
    padding_y_ratio: float = 0.18
    bevel_strength: float = 0.0
    shadow_offset_y: float = 0.0

    def to_border_dict(self) -> Dict[str, Any]:
        """Devuelve únicamente los parámetros de borde para cambios de forma en caliente."""
        return {
            "enabled": bool(self.border_enabled),
            "width": float(self.border_width),
            "radius": float(self.border_radius),
        }

    def to_legacy_style_dict(self) -> Dict[str, Any]:
        """Convierte el preset al formato esperado por STYLE_PRESETS / config_manager."""
        return {
            "colors": {
                "gradient_enabled": self.gradient_enabled,
                "normal_primary": list(self.normal_primary),
                "normal_secondary": list(self.normal_secondary),
            },
            "border": self.to_border_dict(),
        }


KEY_STYLE_PRESETS: Dict[str, KeyStylePreset] = {
    "pbt": KeyStylePreset(
        key="pbt",
        display_name="PBT",
        gradient_enabled=True,
        normal_primary=(52, 52, 58, 255),
        normal_secondary=(24, 24, 27, 255),
        border_enabled=True,
        border_width=3.0,
        border_radius=9.0,
        padding_x_ratio=0.30,
        padding_y_ratio=0.20,
        bevel_strength=0.35,
        shadow_offset_y=2.0,
    ),
    "low_profile": KeyStylePreset(
        key="low_profile",
        display_name="Low Profile",
        gradient_enabled=False,
        normal_primary=(45, 45, 50, 255),
        normal_secondary=(28, 28, 32, 255),
        border_enabled=True,
        border_width=2.0,
        border_radius=7.0,
        padding_x_ratio=0.26,
        padding_y_ratio=0.16,
        bevel_strength=0.15,
        shadow_offset_y=1.0,
    ),
    "laptop": KeyStylePreset(
        key="laptop",
        display_name="Laptop",
        gradient_enabled=False,
        normal_primary=(39, 39, 42, 255),
        normal_secondary=(30, 30, 34, 255),
        border_enabled=True,
        border_width=1.5,
        border_radius=6.0,
        padding_x_ratio=0.24,
        padding_y_ratio=0.15,
        bevel_strength=0.05,
        shadow_offset_y=0.0,
    ),
    "simple": KeyStylePreset(
        key="simple",
        display_name="Simple",
        gradient_enabled=False,
        normal_primary=(39, 39, 42, 245),
        normal_secondary=(24, 24, 27, 245),
        border_enabled=True,
        border_width=1.0,
        border_radius=10.0,
        padding_x_ratio=0.28,
        padding_y_ratio=0.18,
        bevel_strength=0.0,
        shadow_offset_y=0.0,
    ),
    "master_key": KeyStylePreset(
        key="master_key",
        display_name="Master Key",
        gradient_enabled=True,
        normal_primary=(56, 62, 72, 255),
        normal_secondary=(24, 27, 33, 255),
        border_enabled=True,
        border_width=2.0,
        border_radius=14.0,
        padding_x_ratio=0.32,
        padding_y_ratio=0.20,
        bevel_strength=0.25,
        shadow_offset_y=2.0,
    ),
}

# Compatibilidad con importaciones antiguas desde config_manager / settings_window / overlay_qt
STYLE_PRESETS: Dict[str, Dict[str, Any]] = {
    key: preset.to_legacy_style_dict() for key, preset in KEY_STYLE_PRESETS.items()
}

KEY_STYLE_KEYS: List[str] = list(KEY_STYLE_PRESETS.keys())


def resolve_key_preset(style_key: str) -> KeyStylePreset:
    """Devuelve el preset de tecla correspondiente o 'simple' como respaldo seguro."""
    normalized = (style_key or "").strip().lower()
    return KEY_STYLE_PRESETS.get(normalized, KEY_STYLE_PRESETS["simple"])


def compute_key_metrics(preset: KeyStylePreset, font_size: int) -> Dict[str, float]:
    """Calcula márgenes y radios derivados a partir del preset y el tamaño de fuente."""
    fs = max(10.0, float(font_size))
    pad_x = max(8.0, fs * preset.padding_x_ratio)
    pad_y = max(5.0, fs * preset.padding_y_ratio)
    outer_radius = max(0.0, float(preset.border_radius))
    inner_radius = max(0.0, outer_radius - max(1.0, preset.border_width * 0.5))
    return {
        "pad_x": pad_x,
        "pad_y": pad_y,
        "outer_radius": outer_radius,
        "inner_radius": inner_radius,
        "border_width": max(0.0, float(preset.border_width)),
        "shadow_offset_y": max(0.0, float(preset.shadow_offset_y)),
    }


def apply_style_preset_to_keyboard_cfg(keyboard_cfg: Dict[str, Any], style_key: str) -> Dict[str, Any]:
    """Devuelve una copia de keyboard_cfg aplicando el preset geométrico indicado."""
    preset = resolve_key_preset(style_key)
    updated = copy.deepcopy(keyboard_cfg if isinstance(keyboard_cfg, dict) else {})

    updated["key_style"] = preset.key

    colors = updated.setdefault("colors", {})
    colors["gradient_enabled"] = preset.gradient_enabled
    colors["normal_primary"] = list(preset.normal_primary)
    colors["normal_secondary"] = list(preset.normal_secondary)

    border = updated.setdefault("border", {})
    border.update(preset.to_border_dict())

    return updated