"""Catálogo de temas, variantes claro/oscuro y tokens QSS para MazKey v2."""

from dataclasses import dataclass
from typing import Any, Dict, Tuple

RGBA = Tuple[int, int, int, int]


@dataclass(frozen=True)
class ThemePalette:
    """Define los colores y superficies de un tema en una variante (dark o light)."""

    name: str
    variant: str  # "dark" | "light"
    window_bg: str
    panel_bg: str
    group_tint: str
    border: str
    border_subtle: str
    text_primary: str
    text_secondary: str
    accent: str
    accent_text: str
    label_border: str = "none"
    aurora_enabled: bool = False
    aurora_primary: str = "rgba(56, 132, 255, 0.08)"
    aurora_secondary: str = "rgba(249, 216, 1, 0.06)"

    def to_tokens(self) -> Dict[str, Any]:
        """Devuelve un diccionario plano de tokens semánticos."""
        return {
            "name": self.name,
            "variant": self.variant,
            "bg_primary": self.window_bg,
            "bg_secondary": self.panel_bg,
            "group_tint": self.group_tint,
            "border": self.border,
            "border_subtle": self.border_subtle,
            "text_primary": self.text_primary,
            "text_secondary": self.text_secondary,
            "accent": self.accent,
            "accent_text": self.accent_text,
            "label_border": self.label_border,
            "aurora_enabled": self.aurora_enabled,
            "aurora_primary": self.aurora_primary,
            "aurora_secondary": self.aurora_secondary,
        }


#ABOUT_FIXED_PALETTE: Dict[str, str] = {
#    "bg_primary": "#141518",
#    "bg_card": "#1B1D21",
#    "border_group": "rgba(249, 216, 1, 55)",
#    "accent": "#F9D801",
#    "text_primary": "#F4F4F5",
#    "text_muted": "#A1A1AA",
#}


THEME_PRESETS: Dict[str, Dict[str, ThemePalette]] = {
    "mazhuka_studio": {
        "dark": ThemePalette(
            name="Mazhuka Studio",
            variant="dark",
            window_bg="#141518",
            panel_bg="#1E2128",
            group_tint="#262A34",
            border="#F9D801",
            border_subtle="#3B4150",
            text_primary="#F4F4F5",
            text_secondary="#CBD5E1",
            accent="#F9D801",
            accent_text="#141518",
            aurora_enabled=True,
            aurora_primary="rgba(249, 216, 1, 0.12)",
            aurora_secondary="rgba(56, 132, 255, 0.08)",
        ),
        "light": ThemePalette(
            name="Mazhuka Studio",
            variant="light",
            window_bg="#F3F2EC",
            panel_bg="#FFFDF5",
            group_tint="#F7F3E3",
            border="#C9A200",
            border_subtle="#D6CFC2",
            text_primary="#141518",
            text_secondary="#475569",
            accent="#D4B400",
            accent_text="#141518",
            aurora_enabled=False,
        ),
    },
    "studio_slate": {
        "dark": ThemePalette(
            name="Studio Slate",
            variant="dark",
            window_bg="#0B1324",
            panel_bg="#162238",
            group_tint="#1E3050",
            border="#3884FF",
            border_subtle="#334E78",
            text_primary="#F8FAFC",
            text_secondary="#93C5FD",
            accent="#3884FF",
            accent_text="#FFFFFF",
            aurora_enabled=True,
            aurora_primary="rgba(56, 132, 255, 0.14)",
            aurora_secondary="rgba(148, 163, 184, 0.08)",
        ),
        "light": ThemePalette(
            name="Studio Slate",
            variant="light",
            window_bg="#EBF2FA",
            panel_bg="#F8FAFC",
            group_tint="#DCE7F7",
            border="#2563EB",
            border_subtle="#B6C8E3",
            text_primary="#0F172A",
            text_secondary="#334155",
            accent="#2563EB",
            accent_text="#FFFFFF",
            aurora_enabled=False,
        ),
    },
    "oled_pitch": {
        "dark": ThemePalette(
            name="OLED Pitch",
            variant="dark",
            window_bg="#000000",
            panel_bg="#09090B",
            group_tint="#141418",
            border="#71717A",
            border_subtle="#27272A",
            text_primary="#FAFAFA",
            text_secondary="#A1A1AA",
            accent="#E4E4E7",
            accent_text="#09090B",
            aurora_enabled=False,
        ),
        "light": ThemePalette(
            name="OLED Pitch",
            variant="light",
            window_bg="#FFFFFF",
            panel_bg="#F4F4F5",
            group_tint="#E4E4E7",
            border="#52525B",
            border_subtle="#D4D4D8",
            text_primary="#09090B",
            text_secondary="#3F3F46",
            accent="#18181B",
            accent_text="#FAFAFA",
            aurora_enabled=False,
        ),
    },
    "high_contrast": {
        "dark": ThemePalette(
            name="High Contrast",
            variant="dark",
            window_bg="#000000",
            panel_bg="#0A0A0A",
            group_tint="#18181B",
            border="#FACC15",
            border_subtle="#FACC15",
            text_primary="#FFFFFF",
            text_secondary="#FEF08A",
            accent="#FACC15",
            accent_text="#000000",
            aurora_enabled=False,
        ),
        "light": ThemePalette(
            name="High Contrast",
            variant="light",
            window_bg="#FFFFFF",
            panel_bg="#FFFFFF",
            group_tint="#FEF9C3",
            border="#000000",
            border_subtle="#000000",
            text_primary="#000000",
            text_secondary="#111827",
            accent="#000000",
            accent_text="#FFFFFF",
            aurora_enabled=False,
        ),
    },
}

THEMES = THEME_PRESETS


def resolve_theme(preset_key: str, mode: str = "dark") -> ThemePalette:
    """Devuelve la paleta resuelta para el preset y modo ('dark' o 'light')."""
    preset = THEME_PRESETS.get(preset_key) or THEME_PRESETS["mazhuka_studio"]
    normalized_mode = "light" if mode == "light" else "dark"
    return preset.get(normalized_mode, preset["dark"])


def get_theme_tokens(preset_key: str, mode: str = "dark") -> Dict[str, Any]:
    """Devuelve los tokens semánticos resueltos para el preset y modo."""
    return resolve_theme(preset_key, mode).to_tokens()


def build_settings_qss(palette: ThemePalette) -> str:
    """Genera el QSS base para la ventana de ajustes sin bordes en etiquetas de opción."""
    is_light = palette.variant == "light"
    input_bg = "#FFFFFF" if is_light else "#0E1117"
    popup_bg = "#FFFFFF" if is_light else "#181C24"
    chk_bg = "#FFFFFF" if is_light else "#0E1117"
    chk_border = "#334155" if is_light else "#94A3B8"

    return f"""
    QWidget#SettingsRoot {{
        background-color: {palette.window_bg};
        color: {palette.text_primary};
        font-size: 10.5pt;
    }}
    QLabel[optionLabel="true"] {{
        border: {palette.label_border};
        background: transparent;
        color: {palette.text_primary};
        font-size: 10.5pt;
    }}
    QFrame#ContentPanel QLabel[scrub_target="true"],
    QLabel[scrub_target="true"] {{
        padding-bottom: 2px;
        border-bottom: 1px dashed {palette.accent};
        color: {palette.text_primary};
    }}
    QFrame#ContentPanel QLabel[scrub_target="true"]:hover,
    QLabel[scrub_target="true"]:hover {{
        color: {palette.accent};
        border-bottom: 1px solid {palette.accent};
    }}
    QCheckBox {{
        color: {palette.text_primary};
        background: transparent;
        font-size: 10.5pt;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1.5px solid {chk_border};
        background-color: {chk_bg};
    }}
    QCheckBox::indicator:checked {{
        border-color: {palette.accent};
        background-color: {palette.accent};
    }}
    QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
        color: {palette.text_primary};
        background-color: {input_bg};
        border: 1px solid {palette.border_subtle};
        border-radius: 6px;
        padding: 5px 8px;
        font-size: 10.5pt;
    }}
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
        border-color: {palette.accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {popup_bg};
        color: {palette.text_primary};
        border: 1px solid {palette.border};
        selection-background-color: {palette.accent};
        selection-color: {palette.accent_text};
    }}
    ScrubSpinBox[scrubbing="true"],
    ScrubDoubleSpinBox[scrubbing="true"],
    NumericScrubControl[scrubbing="true"],
    CompactNumericLineEdit[scrubbing="true"] {{
        border: 1.5px solid {palette.accent};
        border-radius: 6px;
    }}
    QFrame[groupCard="true"] {{
        background-color: {palette.group_tint};
        border: 1px solid {palette.border_subtle};
        border-radius: 8px;
    }}
    QPushButton[accent="true"] {{
        background-color: {palette.accent};
        color: {palette.accent_text};
        border: none;
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 10.5pt;
        font-weight: 600;
    }}
    """