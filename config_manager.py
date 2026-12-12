import copy
import json
from pathlib import Path
from typing import Any, Dict


DEFAULT_CONFIG: Dict[str, Any] = {
    "general": {
        "language": "system",  # "system", "es-ES", "en-US", "de-DE" o código de paquete en locales/
        "settings_theme": "system",  # "system" | "light" | "dark"
        "shortcut_filter_enabled": False,
        "ignore_keys": {
            "ctrl": False,
            "shift": False,
            "alt": False,
            "win": False,
            "fn": False,
        },
        "history_enabled": True,
        "history_orientation": "vertical",  # "vertical" | "horizontal"
        "history_count": 4,                 # entero entre 1 y 5
        "toggle_shortcut": "Shift+F12",
        "pause_on_fullscreen": False,
        "excluded_processes": [],
    },
    "appearance": {
        "x": 30,
        "y": -1,  # -1 = automático justo por encima de la barra de tareas según resolución
        "monitor_index": 0,
        "duration_sec": 2.0,
        "animation_style": "fade",  # "fade" | "zoom" | "slide"
        "animation_speed": 0.25,    # 0.0 a 1.0 (porcentaje de 1 s; mayor = más lento)
        "global_opacity": 1.0,      # 0.2 a 1.0
    },
    "keyboard": {
        "key_style": "pbt",      # "pbt" | "laptop" | "low_profile" | "simple" | "master_key"
        "color_preset": "default_dark",
        "gradient_direction": "vertical",  # "horizontal" | "vertical" | "diagonal"
        "gradient_inverted": False,
        "text": {
            "font_size": 24,
            "variant": "contracted",  # "full" | "contracted" | "icons_only"
            "color": [244, 244, 245, 255],  # RGBA (0-255)
        },
        "layout": {
            "show_icons": True,
            "repeat_count": True,
        },
        "colors": {
            "highlight_modifiers": True,
            "gradient_enabled": False,
            "normal_primary": [39, 39, 42, 255],
            "normal_secondary": [24, 24, 27, 255],
            "modifier_primary": [30, 58, 138, 255],
            "modifier_secondary": [23, 37, 84, 255],
        },
        "border": {
            "enabled": True,
            "width": 2.0,
            "radius": 18.0,  # Afecta a esquinas de tecla y contenedor de fondo
            "color": [113, 113, 122, 255],
            "modifier_color": [96, 165, 250, 255],
        },
        "background": {
            "enabled": True,
            "color": [9, 9, 11, 140],
        },
    },
    "mouse": {
        "cursor_highlight": {
            "show_clicks": True,
            "radius": 45,
            "color": [249, 216, 1, 220],
            "transparency": 0.78,  # 0.0 (0% transparente) a 1.0 (100% transparente) en reposo
            "always_visible": True,
        },
        "button_indicator": {
            "show_indicator": True,
            "keep_indicator": False,
            "show_drag": True,
            "left_click_color": [239, 0, 0, 245],
            "middle_click_color": [255, 127, 23, 245],
            "right_click_color": [18, 122, 233, 245],
            "wheel_color": [132, 204, 22, 245],
            "drag_color": [244, 114, 182, 245],
            "click_color": [239, 68, 68, 245],
        },
    },
}

STYLE_PRESETS: Dict[str, Dict[str, Any]] = {
    "pbt": {
        "colors": {
            "gradient_enabled": True,
            "normal_primary": [52, 52, 58, 255],
            "normal_secondary": [24, 24, 27, 255],
        },
        "border": {"enabled": True, "width": 3.0, "radius": 9.0},
    },
    "low_profile": {
        "colors": {
            "gradient_enabled": False,
            "normal_primary": [45, 45, 50, 255],
            "normal_secondary": [28, 28, 32, 255],
        },
        "border": {"enabled": True, "width": 2.0, "radius": 7.0},
    },
    "laptop": {
        "colors": {
            "gradient_enabled": False,
            "normal_primary": [39, 39, 42, 255],
            "normal_secondary": [30, 30, 34, 255],
        },
        "border": {"enabled": True, "width": 1.5, "radius": 6.0},
    },
    "simple": {
        "colors": {
            "gradient_enabled": False,
            "normal_primary": [39, 39, 42, 245],
            "normal_secondary": [24, 24, 27, 245],
        },
        "border": {"enabled": True, "width": 1.0, "radius": 10.0},
    },
    "master_key": {
        "colors": {
            "gradient_enabled": True,
            "normal_primary": [56, 62, 72, 255],
            "normal_secondary": [24, 27, 33, 255],
        },
        "border": {
            "enabled": True,
            "width": 2.0,
            "radius": 14.0,
        },
    },
}

COLOR_PRESETS: Dict[str, Dict[str, Any]] = {
    "Silver": {
        "normal_primary": [161, 161, 170, 240],
        "normal_secondary": [113, 113, 122, 240],
        "modifier_primary": [212, 212, 216, 250],
        "modifier_secondary": [161, 161, 170, 250],
        "border_color": [228, 228, 231, 255],
        "modifier_border_color": [250, 250, 250, 255],
        "text_color": [24, 24, 27, 255],
    },
    "Stone": {
        "normal_primary": [120, 113, 108, 240],
        "normal_secondary": [87, 83, 78, 240],
        "modifier_primary": [168, 162, 158, 250],
        "modifier_secondary": [120, 113, 108, 250],
        "border_color": [214, 211, 209, 255],
        "modifier_border_color": [245, 245, 244, 255],
        "text_color": [250, 250, 249, 255],
    },
    "Cyber": {
        "normal_primary": [15, 23, 42, 240],
        "normal_secondary": [8, 47, 73, 240],
        "modifier_primary": [14, 116, 144, 250],
        "modifier_secondary": [22, 78, 99, 250],
        "border_color": [34, 211, 238, 255],
        "modifier_border_color": [232, 121, 249, 255],
        "text_color": [224, 242, 254, 255],
    },
    "Blue": {
        "normal_primary": [30, 58, 138, 240],
        "normal_secondary": [23, 37, 84, 240],
        "modifier_primary": [37, 99, 235, 250],
        "modifier_secondary": [29, 78, 216, 250],
        "border_color": [147, 197, 253, 255],
        "modifier_border_color": [191, 219, 254, 255],
        "text_color": [239, 246, 255, 255],
    },
    "Yellow": {
        "normal_primary": [161, 98, 7, 240],
        "normal_secondary": [113, 63, 18, 240],
        "modifier_primary": [202, 138, 4, 250],
        "modifier_secondary": [161, 98, 7, 250],
        "border_color": [253, 224, 71, 255],
        "modifier_border_color": [254, 240, 138, 255],
        "text_color": [254, 252, 232, 255],
    },
    "Green": {
        "normal_primary": [20, 83, 45, 240],
        "normal_secondary": [5, 46, 22, 240],
        "modifier_primary": [22, 163, 74, 250],
        "modifier_secondary": [21, 128, 61, 250],
        "border_color": [134, 239, 172, 255],
        "modifier_border_color": [187, 247, 208, 255],
        "text_color": [240, 253, 244, 255],
    },
    "Pink": {
        "normal_primary": [131, 24, 67, 240],
        "normal_secondary": [80, 7, 36, 240],
        "modifier_primary": [219, 39, 119, 250],
        "modifier_secondary": [157, 23, 77, 250],
        "border_color": [249, 168, 212, 255],
        "modifier_border_color": [251, 207, 232, 255],
        "text_color": [253, 242, 248, 255],
    },
    "Red": {
        "normal_primary": [127, 29, 29, 240],
        "normal_secondary": [69, 10, 10, 240],
        "modifier_primary": [220, 38, 38, 250],
        "modifier_secondary": [153, 27, 27, 250],
        "border_color": [252, 165, 165, 255],
        "modifier_border_color": [254, 202, 202, 255],
        "text_color": [254, 242, 242, 255],
    },
    "Pansy": {
        "normal_primary": [88, 28, 135, 240],
        "normal_secondary": [59, 7, 100, 240],
        "modifier_primary": [147, 51, 234, 250],
        "modifier_secondary": [107, 33, 168, 250],
        "border_color": [216, 180, 254, 255],
        "modifier_border_color": [233, 213, 255, 255],
        "text_color": [250, 245, 255, 255],
    },
    "Eclipse": {
        "normal_primary": [30, 27, 75, 240],
        "normal_secondary": [15, 23, 42, 240],
        "modifier_primary": [79, 70, 229, 250],
        "modifier_secondary": [49, 46, 129, 250],
        "border_color": [165, 180, 252, 255],
        "modifier_border_color": [199, 210, 254, 255],
        "text_color": [238, 242, 255, 255],
    },
    "Bumblebee": {
        "normal_primary": [234, 179, 8, 240],
        "normal_secondary": [24, 24, 27, 245],
        "modifier_primary": [250, 204, 21, 250],
        "modifier_secondary": [39, 39, 42, 250],
        "border_color": [24, 24, 27, 255],
        "modifier_border_color": [254, 240, 138, 255],
        "text_color": [24, 24, 27, 255],
    },
    "Charcoal": {
        "normal_primary": [39, 39, 42, 240],
        "normal_secondary": [24, 24, 27, 245],
        "modifier_primary": [63, 63, 70, 250],
        "modifier_secondary": [39, 39, 42, 250],
        "border_color": [113, 113, 122, 255],
        "modifier_border_color": [161, 161, 170, 255],
        "text_color": [244, 244, 245, 255],
    },
    "Mazhuka": {
        "normal_primary": [64, 64, 64, 240],
        "normal_secondary": [33, 33, 33, 245],
        "modifier_primary": [56, 132, 255, 250],
        "modifier_secondary": [0, 0, 0, 250],
        "border_color": [68, 68, 68, 255],
        "modifier_border_color": [57, 57, 57, 255],
        "text_color": [249, 216, 1, 255],
    },
}


def _deep_merge(defaults: Dict[str, Any], overrides: Dict[str, Any]) -> Dict[str, Any]:
    """Combina defaults con overrides preservando claves nuevas del esquema."""
    result = copy.deepcopy(defaults)
    for key, value in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _clamp_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Normaliza rangos válidos para evitar valores fuera de límites."""
    general = cfg["general"]
    if general.get("settings_theme") not in ("system", "light", "dark"):
        general["settings_theme"] = "system"

    hist_count = int(general.get("history_count", 4))
    general["history_count"] = max(1, min(5, hist_count))

    if general.get("history_orientation") not in ("vertical", "horizontal"):
        general["history_orientation"] = "vertical"

    appearance = cfg["appearance"]
    raw_y = int(appearance.get("y", -1))
    appearance["y"] = -1 if raw_y < 0 else raw_y

    speed = float(appearance.get("animation_speed", 0.25))
    appearance["animation_speed"] = max(0.0, min(1.0, speed))

    opacity = float(appearance.get("global_opacity", 1.0))
    appearance["global_opacity"] = max(0.2, min(1.0, opacity))

    if appearance.get("animation_style") not in ("fade", "zoom", "slide"):
        appearance["animation_style"] = "fade"

    keyboard = cfg["keyboard"]
    if keyboard.get("key_style") not in ("pbt", "laptop", "low_profile", "simple", "master_key"):
        keyboard["key_style"] = "simple"

    if keyboard.get("gradient_direction") not in ("horizontal", "vertical", "diagonal"):
        keyboard["gradient_direction"] = "vertical"

    keyboard["gradient_inverted"] = bool(keyboard.get("gradient_inverted", False))

    if keyboard["text"].get("variant") not in ("full", "contracted", "icons_only"):
        keyboard["text"]["variant"] = "contracted"

    keyboard["border"]["width"] = max(0.0, float(keyboard["border"].get("width", 2.0)))
    keyboard["border"]["radius"] = max(0.0, float(keyboard["border"].get("radius", 8.0)))

    ch_cfg = cfg.get("mouse", {}).get("cursor_highlight", {})
    raw_transp = float(ch_cfg.get("transparency", 0.78))
    ch_cfg["transparency"] = max(0.0, min(1.0, raw_transp))

    return cfg


class ConfigManager:
    def __init__(self, config_path: Path = Path("config.json")):
        self.config_path = config_path
        self.config: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> Dict[str, Any]:
        if self.config_path.exists():
            try:
                with self.config_path.open("r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    self.config = _deep_merge(DEFAULT_CONFIG, loaded)
            except (json.JSONDecodeError, OSError):
                self.config = copy.deepcopy(DEFAULT_CONFIG)
        else:
            self.config = copy.deepcopy(DEFAULT_CONFIG)

        _clamp_config(self.config)
        return self.config

    def save(self) -> None:
        _clamp_config(self.config)
        with self.config_path.open("w", encoding="utf-8") as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)

    def reset_tab(self, tab_name: str, save_immediately: bool = True) -> bool:
        """Revierte exclusivamente la pestaña indicada ('general', 'appearance', 'keyboard', 'mouse')."""
        if tab_name not in DEFAULT_CONFIG:
            return False
        self.config[tab_name] = copy.deepcopy(DEFAULT_CONFIG[tab_name])
        if save_immediately:
            self.save()
        return True

    def reset_all(self, save_immediately: bool = True) -> None:
        self.config = copy.deepcopy(DEFAULT_CONFIG)
        if save_immediately:
            self.save()