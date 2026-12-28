"""Selector visual horizontal desplazable para preestablecidos de forma de tecla."""

from typing import Dict, List, Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QWidget,
)

from event_model import VisualEvent
from key_renderer import KeyRenderer
from render.key_presets import KEY_STYLE_KEYS, resolve_key_preset
from ui.themes import ThemePalette, resolve_theme

_SAMPLE_LABELS: Dict[str, str] = {
    "pbt": "G",
    "low_profile": "Alt",
    "laptop": "⇧",
    "simple": "K",
    "master_key": "M",
}


class _KeyStyleTile(QPushButton):
    def __init__(self, style_key: str, label: str, palette: ThemePalette, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.style_key = style_key
        self._label = label
        self._palette = palette
        self._selected = False
        self._colors_cfg: Dict[str, List[int]] = {}
        self._gradient_enabled = True

        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(96, 98)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self.setChecked(self._selected)
        self.update()

    def set_label(self, text: str) -> None:
        self._label = text
        self.update()

    def set_theme_context(
        self,
        palette: ThemePalette,
        colors_cfg: Optional[Dict[str, List[int]]] = None,
        gradient_enabled: bool = True,
    ) -> None:
        self._palette = palette
        if colors_cfg is not None:
            self._colors_cfg = dict(colors_cfg)
        self._gradient_enabled = bool(gradient_enabled)
        self.update()

    def paintEvent(self, event) -> None:
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        card_rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        card_path = QPainterPath()
        card_path.addRoundedRect(card_rect, 9.0, 9.0)

        card_bg = QColor(self._palette.group_tint if self._selected else self._palette.panel_bg)
        border_col = QColor(self._palette.accent if self._selected else self._palette.border_subtle)
        painter.fillPath(card_path, card_bg)
        painter.setPen(QPen(border_col, 2.0 if self._selected else 1.0))
        painter.drawPath(card_path)

        preset = resolve_key_preset(self.style_key)
        kb_cfg = {
            "key_style": self.style_key,
            "gradient_direction": "vertical",
            "gradient_inverted": False,
            "text": {
                "font_size": 18,
                "variant": "contracted",
                "color": self._colors_cfg.get("text_color", [244, 244, 245, 255]),
            },
            "layout": {"show_icons": False, "repeat_count": False},
            "colors": {
                "highlight_modifiers": False,
                "gradient_enabled": self._gradient_enabled,
                "normal_primary": self._colors_cfg.get("normal_primary", list(preset.normal_primary)),
                "normal_secondary": self._colors_cfg.get("normal_secondary", list(preset.normal_secondary)),
            },
            "border": {
                "enabled": preset.border_enabled,
                "width": preset.border_width,
                "radius": preset.border_radius,
                "color": self._colors_cfg.get("border_color", [113, 113, 122, 255]),
            },
            "background": {"enabled": False},
        }
        renderer = KeyRenderer({"keyboard": kb_cfg})
        sample_text = _SAMPLE_LABELS.get(self.style_key, "A")
        ev = VisualEvent(
            kind="key",
            label_full=sample_text,
            label_contracted=sample_text,
            icon="",
            modifiers=[],
            is_modifier_only=False,
        )
        preview_rect = QRectF(14.0, 8.0, self.width() - 28.0, 58.0)
        renderer.paint(painter, preview_rect, ev)

        painter.setPen(QColor(self._palette.accent if self._selected else self._palette.text_primary))
        font = QFont("Segoe UI", 9, QFont.Weight.Bold if self._selected else QFont.Weight.Medium)
        painter.setFont(font)
        lbl_rect = QRectF(4.0, 69.0, self.width() - 8.0, 24.0)
        painter.drawText(lbl_rect, Qt.AlignmentFlag.AlignCenter, self._label)
        painter.end()


class KeyStyleStripWidget(QWidget):
    """Fila horizontal desplazable con flechas para elegir la forma de tecla."""

    style_changed = Signal(str)

    def __init__(self, palette: Optional[ThemePalette] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._palette = palette or resolve_theme("mazhuka_studio", "dark")
        self._current_key = "simple"
        self._tiles: Dict[str, _KeyStyleTile] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        self.btn_left = QPushButton("‹")
        self.btn_left.setFixedSize(28, 98)
        self.btn_left.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_left.clicked.connect(lambda: self._scroll_by(-140))

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setFixedHeight(112)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(8)

        for key in KEY_STYLE_KEYS:
            preset = resolve_key_preset(key)
            tile = _KeyStyleTile(key, preset.display_name, self._palette, container)
            tile.clicked.connect(lambda _checked=False, k=key: self.set_current_key(k, emit_signal=True))
            row.addWidget(tile)
            self._tiles[key] = tile

        row.addStretch(1)
        self.scroll.setWidget(container)

        self.btn_right = QPushButton("›")
        self.btn_right.setFixedSize(28, 98)
        self.btn_right.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_right.clicked.connect(lambda: self._scroll_by(140))

        root.addWidget(self.btn_left)
        root.addWidget(self.scroll, 1)
        root.addWidget(self.btn_right)

        self.set_current_key(self._current_key, emit_signal=False)

    def _scroll_by(self, delta: int) -> None:
        bar = self.scroll.horizontalScrollBar()
        bar.setValue(bar.value() + delta)

    def current_key(self) -> str:
        return self._current_key

    def set_current_key(self, style_key: str, emit_signal: bool = False) -> None:
        resolved = resolve_key_preset(style_key).key
        changed = resolved != self._current_key
        self._current_key = resolved
        for k, tile in self._tiles.items():
            tile.set_selected(k == resolved)
        if emit_signal and changed:
            self.style_changed.emit(resolved)

    def set_labels(self, labels_by_key: Dict[str, str]) -> None:
        for k, tile in self._tiles.items():
            if k in labels_by_key:
                tile.set_label(labels_by_key[k])

    def apply_theme(
        self,
        palette: ThemePalette,
        colors_cfg: Optional[Dict[str, List[int]]] = None,
        gradient_enabled: bool = True,
    ) -> None:
        self._palette = palette
        for tile in self._tiles.values():
            tile.set_theme_context(palette, colors_cfg=colors_cfg, gradient_enabled=gradient_enabled)