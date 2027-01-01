"""Gestión de configuración, presets y migración de esquema para MazKey v2."""

import copy
import json
import os
from pathlib import Path
from typing import Any, Dict

CONFIG_SCHEMA_VERSION = 2

try:
    from render.color_combos import COLOR_PRESETS  # type: ignore
except ImportError:
    COLOR_PRESETS: Dict[str, Dict[str, Any]] = {
        "Mazhuka": {
            "normal_primary": [64, 64, 64, 240],
            "normal_secondary": [33, 33, 33, 245],
            "modifier_primary": [56, 132, 255, 250],
            "modifier_secondary": [0, 0, 0, 250],
            "border_color": [68, 68, 68, 255],
            "modifier_border_color": [57, 57, 57, 255],
            "text_color": [249, 216, 1, 200],
        },
    }

try:
    from render.key_presets import STYLE_PRESETS  # type: ignore
except ImportError:
    STYLE_PRESETS: Dict[str, Dict[str, Any]] = {
        "simple": {
            "colors": {
                "gradient_enabled": False,
                "normal_primary": [39, 39, 42, 245],
                "normal_secondary": [24, 24, 27, 245],
            },
            "border": {"enabled": True, "width": 1.0, "radius": 10.0},
        },
    }

DEFAULT_CONFIG: Dict[str, Any] = {
    "schema_version": CONFIG_SCHEMA_VERSION,
    "migrated_from": None,
    "general": {
        "language": "system",  # "system", "es-ES", "en-US", "de-DE" o código en locales/
        "settings_theme": "light",  # "system" | "light" | "dark"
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
        "y": -1,  # -1 = automático justo por encima de la barra de tareas
        "monitor_index": 0,
        "duration_sec": 2.0,
        "animation_style": "fade",  # "fade" | "zoom" | "slide"
        "animation_speed": 0.25,    # 0.0 a 1.0
        "global_opacity": 1.0,      # 0.2 a 1.0
    },
    "keyboard": {
        "key_style": "pbt",      # "pbt" | "laptop" | "low_profile" | "simple" | "master_key"
        "color_preset": "Mazhuka",
        "gradient_direction": "vertical",  # "horizontal" | "vertical" | "diagonal"
        "gradient_inverted": False,
        "text": {
            "font_size": 24,
            "variant": "contracted",  # "full" | "contracted" | "icons_only"
            "color": [249, 216, 1, 200],
        },
        "layout": {
            "show_icons": True,
            "repeat_count": True,
        },
        "colors": {
            "highlight_modifiers": True,
            "gradient_enabled": False,
            "normal_primary": [64, 64, 64, 240],
            "normal_secondary": [33, 33, 33, 245],
            "modifier_primary": [56, 132, 255, 250],
            "modifier_secondary": [0, 0, 0, 250],
        },
        "border": {
            "enabled": True,
            "width": 2.0,
            "radius": 18.0,
            "color": [68, 68, 68, 255],
            "modifier_color": [57, 57, 57, 255],
        },
        "background": {
            "enabled": True,
            "color": [9, 9, 11, 140],
        },
    },
    "mouse": {
        "mouse_events_enabled": True,
        "cursor_highlight": {
            "enabled": True,
            "show_clicks": True,
            "radius": 45,
            "color": [249, 216, 1, 220],
            "transparency": 0.78,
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
    "ui": {
        "window_theme_preset": "mazhuka_studio",
        "accordions": {},
    },
}


def _is_strict_int(value: Any) -> bool:
    """Devuelve True solo para enteros reales (excluyendo bool)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _safe_int(value: Any, default: int) -> int:
    """Convierte un valor a int de forma segura sin lanzar excepciones."""
    if isinstance(value, bool) or value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float) -> float:
    """Convierte un valor a float de forma segura sin lanzar excepciones."""
    if isinstance(value, bool) or value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _deep_merge(defaults: Dict[str, Any], overrides: Dict[str, Any]) -> Dict[str, Any]:
    """Combina valores por defecto con la configuración cargada preservando claves nuevas."""
    result = copy.deepcopy(defaults)
    for key, value in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _migrate_config_dict(raw_cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Migra un diccionario heredado (1.2.0-beta o anterior) al esquema v2."""
    migrated = copy.deepcopy(raw_cfg)
    raw_version = migrated.get("schema_version")

    if not _is_strict_int(raw_version) or raw_version < CONFIG_SCHEMA_VERSION:
        prev_from = raw_cfg.get("migrated_from")
        migrated["migrated_from"] = str(prev_from) if prev_from else "1.2.0-beta"
        migrated["schema_version"] = CONFIG_SCHEMA_VERSION
        if not isinstance(migrated.get("ui"), dict):
            migrated["ui"] = copy.deepcopy(DEFAULT_CONFIG["ui"])
        else:
            migrated["ui"].setdefault("window_theme_preset", DEFAULT_CONFIG["ui"]["window_theme_preset"])
            if not isinstance(migrated["ui"].get("accordions"), dict):
                migrated["ui"]["accordions"] = {}

    return migrated


def _clamp_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Valida y acota los rangos permitidos de configuración en memoria."""
    general = cfg.setdefault("general", copy.deepcopy(DEFAULT_CONFIG["general"]))
    if not isinstance(general, dict):
        general = copy.deepcopy(DEFAULT_CONFIG["general"])
        cfg["general"] = general

    if general.get("settings_theme") not in ("system", "light", "dark"):
        general["settings_theme"] = "system"

    hist_count = _safe_int(general.get("history_count", 4), 4)
    general["history_count"] = max(1, min(5, hist_count))

    if general.get("history_orientation") not in ("vertical", "horizontal"):
        general["history_orientation"] = "vertical"

    if not isinstance(general.get("ignore_keys"), dict):
        general["ignore_keys"] = copy.deepcopy(DEFAULT_CONFIG["general"]["ignore_keys"])

    if not isinstance(general.get("excluded_processes"), list):
        general["excluded_processes"] = []

    appearance = cfg.setdefault("appearance", copy.deepcopy(DEFAULT_CONFIG["appearance"]))
    if not isinstance(appearance, dict):
        appearance = copy.deepcopy(DEFAULT_CONFIG["appearance"]["animation_style"])
        cfg["appearance"] = appearance

    appearance["x"] = _safe_int(appearance.get("x", 30), 30)
    raw_y = _safe_int(appearance.get("y", -1), -1)
    appearance["y"] = -1 if raw_y < 0 else raw_y
    appearance["monitor_index"] = max(0, _safe_int(appearance.get("monitor_index", 0), 0))

    duration = _safe_float(appearance.get("duration_sec", 2.0), 2.0)
    appearance["duration_sec"] = max(0.2, min(30.0, duration))

    speed = _safe_float(appearance.get("animation_speed", 0.25), 0.25)
    appearance["animation_speed"] = max(0.0, min(1.0, speed))

    opacity = _safe_float(appearance.get("global_opacity", 1.0), 1.0)
    appearance["global_opacity"] = max(0.2, min(1.0, opacity))

    # Modificar en _clamp_config() dentro de appearance:
    if appearance.get("animation_style") not in (
        "fade",
        "zoom",
        "slide",
        "bounce",
        "elastic",
        "blur",
    ):
        appearance["animation_style"] = "fade"

    keyboard = cfg.setdefault("keyboard", copy.deepcopy(DEFAULT_CONFIG["keyboard"]))
    if not isinstance(keyboard, dict):
        keyboard = copy.deepcopy(DEFAULT_CONFIG["keyboard"])
        cfg["keyboard"] = keyboard

    if keyboard.get("key_style") not in ("pbt", "laptop", "low_profile", "simple", "master_key"):
        keyboard["key_style"] = "simple"

    preset_name = keyboard.get("color_preset")
    if not isinstance(preset_name, str) or not preset_name.strip():
        keyboard["color_preset"] = DEFAULT_CONFIG["keyboard"]["color_preset"]

    if keyboard.get("gradient_direction") not in ("horizontal", "vertical", "diagonal"):
        keyboard["gradient_direction"] = "vertical"

    keyboard["gradient_inverted"] = bool(keyboard.get("gradient_inverted", False))

    text_cfg = keyboard.setdefault("text", copy.deepcopy(DEFAULT_CONFIG["keyboard"]["text"]))
    if not isinstance(text_cfg, dict):
        text_cfg = copy.deepcopy(DEFAULT_CONFIG["keyboard"]["text"])
        keyboard["text"] = text_cfg
    text_cfg["font_size"] = max(12, min(96, _safe_int(text_cfg.get("font_size", 24), 24)))
    if text_cfg.get("variant") not in ("full", "contracted", "icons_only"):
        text_cfg["variant"] = "contracted"

    border_cfg = keyboard.setdefault("border", copy.deepcopy(DEFAULT_CONFIG["keyboard"]["border"]))
    if not isinstance(border_cfg, dict):
        border_cfg = copy.deepcopy(DEFAULT_CONFIG["keyboard"]["border"])
        keyboard["border"] = border_cfg
    border_cfg["width"] = max(0.0, min(12.0, _safe_float(border_cfg.get("width", 2.0), 2.0)))
    border_cfg["radius"] = max(0.0, min(40.0, _safe_float(border_cfg.get("radius", 8.0), 8.0)))

    mouse_cfg = cfg.setdefault("mouse", copy.deepcopy(DEFAULT_CONFIG["mouse"]))
    if not isinstance(mouse_cfg, dict):
        mouse_cfg = copy.deepcopy(DEFAULT_CONFIG["mouse"])
        cfg["mouse"] = mouse_cfg

    mouse_cfg["mouse_events_enabled"] = bool(mouse_cfg.get("mouse_events_enabled", True))

    ch_cfg = mouse_cfg.setdefault("cursor_highlight", copy.deepcopy(DEFAULT_CONFIG["mouse"]["cursor_highlight"]))
    if not isinstance(ch_cfg, dict):
        ch_cfg = copy.deepcopy(DEFAULT_CONFIG["mouse"]["cursor_highlight"])
        mouse_cfg["cursor_highlight"] = ch_cfg
    ch_cfg["enabled"] = bool(ch_cfg.get("enabled", True))
    ch_cfg["radius"] = max(8, min(120, _safe_int(ch_cfg.get("radius", 45), 45)))
    raw_transp = _safe_float(ch_cfg.get("transparency", 0.78), 0.78)
    ch_cfg["transparency"] = max(0.0, min(1.0, raw_transp))

    mouse_events = mouse_cfg.get("mouse_events")
    if mouse_events is not None and not isinstance(mouse_events, dict):
        mouse_cfg["mouse_events"] = {}

    ui_cfg = cfg.setdefault("ui", copy.deepcopy(DEFAULT_CONFIG["ui"]))
    if not isinstance(ui_cfg, dict):
        ui_cfg = copy.deepcopy(DEFAULT_CONFIG["ui"])
        cfg["ui"] = ui_cfg

    preset = ui_cfg.get("window_theme_preset")
    if not isinstance(preset, str) or not preset.strip():
        ui_cfg["window_theme_preset"] = DEFAULT_CONFIG["ui"]["window_theme_preset"]

    if not isinstance(ui_cfg.get("accordions"), dict):
        ui_cfg["accordions"] = {}

    return cfg


class ConfigManager:
    """Gestiona carga, migración, validación y guardado atómico de config.json."""

    def __init__(self, config_path: Path = Path("config.json")):
        """Inicializa el gestor y carga o migra la configuración desde disco."""
        self.config_path = Path(config_path)
        self.config: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> Dict[str, Any]:
        """Carga config.json, migra esquemas previos si aplica y normaliza rangos."""
        existed = self.config_path.exists()
        migrated_from_legacy = False

        if existed:
            try:
                with self.config_path.open("r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    migrated_from_legacy = not _is_strict_int(loaded.get("schema_version"))
                    migrated = _migrate_config_dict(loaded)
                    self.config = _deep_merge(DEFAULT_CONFIG, migrated)
            except (json.JSONDecodeError, OSError):
                self.config = copy.deepcopy(DEFAULT_CONFIG)
                migrated_from_legacy = True
        else:
            self.config = copy.deepcopy(DEFAULT_CONFIG)

        _clamp_config(self.config)
        if not existed or migrated_from_legacy:
            self.save()
        return self.config

    def save(self) -> None:
        """Guarda la configuración validada en disco mediante reemplazo atómico."""
        _clamp_config(self.config)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.config_path.with_suffix(f"{self.config_path.suffix}.tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, self.config_path)

    def reset_tab(self, tab_name: str, save_immediately: bool = True) -> bool:
        """Restablece una sección concreta ('general', 'appearance', 'keyboard', 'mouse', 'ui')."""
        if tab_name not in DEFAULT_CONFIG or tab_name in ("schema_version", "migrated_from"):
            return False
        self.config[tab_name] = copy.deepcopy(DEFAULT_CONFIG[tab_name])
        if save_immediately:
            self.save()
        return True

    def reset_all(self, save_immediately: bool = True) -> None:
        """Restablece toda la configuración a los valores por defecto del esquema v2."""
        self.config = copy.deepcopy(DEFAULT_CONFIG)
        if save_immediately:
            self.save()