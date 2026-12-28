"""Acordeones exclusivos y grupos colapsables para las pestañas de MazKey v2."""

from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.themes import ThemePalette, resolve_theme


class AccordionSection(QWidget):
    """Sección individual plegable con cabecera, widget opcional y soporte de bloqueo por dependencia."""

    toggled = Signal(str, bool)  # (section_id, expanded)

    def __init__(
        self,
        section_id: str,
        title: str,
        expanded: bool = False,
        enabled_by_toggle: bool = True,
        palette: Optional[ThemePalette] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inicializa la sección de acordeón y su contenedor interno."""
        super().__init__(parent)
        self.section_id = section_id
        self._title = title
        self._expanded = bool(expanded)
        self._condition_enabled = bool(enabled_by_toggle)
        self._palette = palette or resolve_theme("mazhuka_studio", "dark")
        self._header_widget: Optional[QWidget] = None

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.header_frame = QFrame(self)
        self.header_frame.setProperty("accordionHeader", True)
        self.header_frame.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._header_layout = QHBoxLayout(self.header_frame)
        self._header_layout.setContentsMargins(4, 2, 10, 2)
        self._header_layout.setSpacing(8)

        self.header_btn = QPushButton(self.header_frame)
        self.header_btn.setCheckable(True)
        self.header_btn.setChecked(self._expanded)
        self.header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.header_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.header_btn.clicked.connect(self._on_header_clicked)
        self._header_layout.addWidget(self.header_btn, 1)

        self.body_frame = QFrame(self)
        self.body_frame.setProperty("groupCard", True)
        self.body_frame.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self.body_layout = QVBoxLayout(self.body_frame)
        self.body_layout.setContentsMargins(10, 10, 10, 10)
        self.body_layout.setSpacing(8)

        root_layout.addWidget(self.header_frame)
        root_layout.addWidget(self.body_frame)

        self._sync_header_text()
        self._sync_visibility_and_state()
        self.apply_palette(self._palette)

    def set_header_widget(self, widget: Optional[QWidget]) -> None:
        """Coloca o sustituye un control (p. ej. ToggleSwitch) en la cabecera sin bloquearlo."""
        if self._header_widget is not None:
            self._header_layout.removeWidget(self._header_widget)
            self._header_widget.setParent(None)
            self._header_widget = None

        if widget is not None:
            widget.setParent(self.header_frame)
            widget.setEnabled(True)
            self._header_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
            self._header_widget = widget

        self.apply_palette(self._palette)

    def header_widget(self) -> Optional[QWidget]:
        """Devuelve el widget actualmente montado en la cabecera, si existe."""
        return self._header_widget

    def _sync_header_text(self) -> None:
        """Actualiza el prefijo direccional según el estado expandido."""
        arrow = "▾" if self._expanded else "▸"
        self.header_btn.setText(f"{arrow}  {self._title}")

    def set_title(self, title: str) -> None:
        """Actualiza el título de la cabecera conservando la flecha de estado."""
        self._title = str(title)
        self._sync_header_text()

    def _sync_visibility_and_state(self) -> None:
        """Aplica visibilidad del cuerpo y bloqueo solo al cuerpo dependiente."""
        self.body_frame.setVisible(self._expanded)
        # La cabecera siempre permite plegar/desplegar y usar el interruptor de cabecera.
        self.header_btn.setEnabled(True)
        if self._header_widget is not None:
            self._header_widget.setEnabled(True)
        self.body_frame.setEnabled(self._condition_enabled and self._expanded)

    def is_expanded(self) -> bool:
        """Devuelve si la sección está actualmente desplegada."""
        return self._expanded

    def set_expanded(self, expanded: bool, emit_signal: bool = True) -> None:
        """Expande o colapsa la sección y sincroniza su cabecera."""
        new_state = bool(expanded)
        changed = new_state != self._expanded
        self._expanded = new_state
        self.header_btn.setChecked(self._expanded)
        self._sync_header_text()
        self._sync_visibility_and_state()
        if emit_signal and changed:
            self.toggled.emit(self.section_id, self._expanded)

    def set_condition_enabled(self, enabled: bool, collapse_when_disabled: bool = False) -> None:
        """Activa o bloquea el contenido dependiente sin deshabilitar la cabecera ni su switch."""
        self._condition_enabled = bool(enabled)
        if not self._condition_enabled and collapse_when_disabled:
            self.set_expanded(False, emit_signal=True)
        else:
            self._sync_visibility_and_state()
        self.apply_palette(self._palette)

    def add_widget(self, widget: QWidget) -> None:
        """Añade un control o fila al interior del acordeón."""
        self.body_layout.addWidget(widget)

    def add_layout(self, layout) -> None:
        """Añade un sub-layout al interior del acordeón."""
        self.body_layout.addLayout(layout)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Aplica colores de cabecera y cuerpo respetando el estado condicionado."""
        self._palette = palette
        active = self._condition_enabled
        bg = palette.group_tint if self._expanded else palette.panel_bg
        border = palette.accent if (self._expanded and active) else palette.border_subtle
        fg = palette.text_primary if active else palette.text_secondary
        is_light = palette.variant == "light"
        disabled_bg = "#E2E8F0" if is_light else "#1E293B"
        disabled_fg = "#64748B" if is_light else "#94A3B8"

        bottom_radius = "0px" if self._expanded else "8px"
        self.header_frame.setStyleSheet(
            f"""
            QFrame[accordionHeader="true"] {{
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                border-bottom-left-radius: {bottom_radius};
                border-bottom-right-radius: {bottom_radius};
                border: 1px solid {border};
                background-color: {bg};
            }}
            """
        )
        self.header_btn.setStyleSheet(
            f"""
            QPushButton {{
                text-align: left;
                padding: 8px 6px;
                border: none;
                background: transparent;
                color: {fg};
                font-weight: 600;
            }}
            QPushButton:hover {{
                color: {palette.text_primary};
            }}
            QPushButton:disabled {{
                background-color: {disabled_bg};
                color: {disabled_fg};
            }}
            """
        )
        self.body_frame.setStyleSheet(
            f"""
            QFrame[groupCard="true"] {{
                background-color: {palette.group_tint};
                border: 1px solid {palette.border_subtle};
                border-top: none;
                border-bottom-left-radius: 8px;
                border-bottom-right-radius: 8px;
            }}
            """
        )

        if self._header_widget is not None and hasattr(self._header_widget, "apply_palette"):
            self._header_widget.apply_palette(palette)

    def _on_header_clicked(self, checked: bool) -> None:
        """Responde al clic del usuario sobre la cabecera."""
        self.set_expanded(checked, emit_signal=True)

class AccordionGroup(QWidget):
    """Contenedor de acordeones con cierre exclusivo entre hermanos y persistencia de estado."""

    states_changed = Signal(dict)

    def __init__(
        self,
        exclusive: bool = True,
        palette: Optional[ThemePalette] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inicializa el grupo de acordeones."""
        super().__init__(parent)
        self.exclusive = bool(exclusive)
        self._palette = palette or resolve_theme("mazhuka_studio", "dark")
        self._sections: List[AccordionSection] = []
        self._syncing = False

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

    def add_section(self, section: AccordionSection) -> AccordionSection:
        """Registra una sección en el grupo y conecta su cierre exclusivo."""
        section.apply_palette(self._palette)
        section.toggled.connect(self._on_section_toggled)
        self._sections.append(section)
        self._layout.addWidget(section)
        return section

    def get_section(self, section_id: str) -> Optional[AccordionSection]:
        """Busca una sección por su identificador."""
        for sec in self._sections:
            if sec.section_id == section_id:
                return sec
        return None

    def export_states(self) -> Dict[str, bool]:
        """Devuelve un diccionario {section_id: expanded} para guardar en config['ui']['accordions']."""
        return {sec.section_id: sec.is_expanded() for sec in self._sections}

    def apply_states(self, states: Dict[str, bool]) -> None:
        """Restaura estados guardados respetando exclusividad si está activa."""
        if not isinstance(states, dict):
            return
        self._syncing = True
        try:
            expanded_applied = False
            for sec in self._sections:
                if sec.section_id not in states:
                    continue
                desired = bool(states[sec.section_id])
                if self.exclusive and desired:
                    if expanded_applied:
                        desired = False
                    else:
                        expanded_applied = True
                sec.set_expanded(desired, emit_signal=False)
        finally:
            self._syncing = False

    def apply_palette(self, palette: ThemePalette) -> None:
        """Propaga la paleta a todas las secciones registradas."""
        self._palette = palette
        for sec in self._sections:
            sec.apply_palette(palette)

    def _on_section_toggled(self, section_id: str, expanded: bool) -> None:
        """Colapsa hermanos cuando el grupo es exclusivo y notifica cambios."""
        if self._syncing:
            return
        if self.exclusive and expanded:
            self._syncing = True
            try:
                for sec in self._sections:
                    if sec.section_id != section_id and sec.is_expanded():
                        sec.set_expanded(False, emit_signal=False)
            finally:
                self._syncing = False
        self.states_changed.emit(self.export_states())