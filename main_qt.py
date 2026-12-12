from pathlib import Path
import signal
import sys
import os
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from config_manager import ConfigManager
from cursor_overlay import CursorOverlay
from event_model import VisualEvent
from i18n_manager import I18nManager
from overlay_qt import KeyOverlayWindow
from qt_capture_bridge import QtCaptureBridge
from settings_window import SettingsWindow


def _get_user_data_dir() -> Path:
    """Devuelve la carpeta escribible de configuración del usuario."""
    if getattr(sys, "frozen", False):
        if sys.platform.startswith("win"):
            base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
            return Path(base) / "Mazkey"
        xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        return Path(xdg) / "Mazkey"
    return _get_app_dir()


def _get_resource_dir() -> Path:
    """Devuelve la carpeta de recursos (incluye sys._MEIPASS si está empaquetado)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def _get_app_dir() -> Path:
    """Devuelve el directorio base donde reside el ejecutable o el script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _render_key_pixmap(size: int) -> QPixmap:
    """Dibuja la tecla oscura con borde sutil y la letra 'M' amarilla."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    outer_pad = max(1.0, size * 0.04)
    inner_pad = max(3.0, size * 0.13)
    outer_radius = size * 0.24
    inner_radius = size * 0.18

    # Cuerpo exterior de la tecla
    outer_rect = QRectF(outer_pad, outer_pad, size - 2 * outer_pad, size - 2 * outer_pad)
    painter.setPen(QPen(QColor("#52565B"), max(1.0, size * 0.035)))
    painter.setBrush(QColor("#383B3F"))
    painter.drawRoundedRect(outer_rect, outer_radius, outer_radius)

    # Capuchón interior ligeramente más oscuro
    inner_rect = QRectF(inner_pad, inner_pad, size - 2 * inner_pad, size - 2 * inner_pad)
    painter.setPen(QPen(QColor("#232528"), max(1.0, size * 0.02)))
    painter.setBrush(QColor("#2E3135"))
    painter.drawRoundedRect(inner_rect, inner_radius, inner_radius)

    # Letra "M" amarilla en el centro
    font = QFont()
    font.setBold(True)
    font.setPixelSize(max(10, int(round(size * 0.48))))
    painter.setFont(font)
    painter.setPen(QColor("#F7D400"))
    painter.drawText(inner_rect, Qt.AlignmentFlag.AlignCenter, "M")

    painter.end()
    return pixmap


def _load_app_icon(app: QApplication) -> QIcon:
    """Construye el QIcon de Mazkey en varios tamaños a partir de la tecla dibujada."""
    fallback = app.style().standardIcon(app.style().StandardPixmap.SP_ComputerIcon)
    try:
        icon = QIcon()
        for px_size in (16, 24, 32, 48, 64, 128):
            pm = _render_key_pixmap(px_size)
            if not pm.isNull():
                icon.addPixmap(pm)
        if not icon.isNull():
            return icon
    except Exception:
        pass
    return fallback


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    resource_dir = _get_resource_dir()
    app_dir = _get_app_dir()

    app_icon = _load_app_icon(app)
    app.setWindowIcon(app_icon)

    data_dir = _get_user_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = data_dir / "config.json"
    cfg_mgr = ConfigManager(cfg_path)
    cfg = cfg_mgr.config if isinstance(cfg_mgr.config, dict) else {}

    general_cfg = cfg.setdefault("general", {})
    general_cfg.setdefault("toggle_shortcut", "Shift+F12")
    general_cfg.setdefault("language", "system")

    appearance_cfg = cfg.setdefault("appearance", {})
    appearance_cfg.setdefault("global_opacity", 1.0)
    appearance_cfg.setdefault("y", -1)

    mouse_cfg = cfg.setdefault("mouse", {})

    locales_dir = resource_dir / "locales"
    if not locales_dir.exists():
        locales_dir = app_dir / "locales"

    i18n = I18nManager(locales_dir=locales_dir)
    i18n.set_language(general_cfg.get("language", "system"))

    key_overlay = KeyOverlayWindow(cfg, i18n)
    if int(appearance_cfg.get("y", -1)) < 0:
        appearance_cfg["y"] = int(key_overlay.resolve_bottom_left_y(cfg))
        key_overlay.apply_config(cfg)

    cursor_overlay = CursorOverlay(
        mouse_cfg,
        global_opacity=float(appearance_cfg.get("global_opacity", 1.0)),
    )

    settings_win = SettingsWindow(cfg_mgr, i18n)
    settings_win.setWindowIcon(app_icon)
    settings_win.set_overlay_window(key_overlay)

    # Arranca en segundo plano sin mostrar settings_win inicialmente
    state = {"paused": False, "cleaning": False}
    action_settings: QAction | None = None
    tray_toggle_action: QAction | None = None
    action_quit: QAction | None = None

    def _sync_tray_texts() -> None:
        if action_settings is not None:
            action_settings.setText(i18n.t("tray.settings", default="Configuración..."))
        if tray_toggle_action is not None:
            if state["paused"]:
                tray_toggle_action.setText(i18n.t("tray.resume", default="Reanudar captura"))
            else:
                tray_toggle_action.setText(i18n.t("tray.pause", default="Pausar captura"))
        if action_quit is not None:
            action_quit.setText(i18n.t("tray.quit", default="Salir"))

    def _on_config_updated(updated_cfg: dict) -> None:
        if not isinstance(updated_cfg, dict):
            return
        upd_gen = updated_cfg.get("general", {})
        upd_app = updated_cfg.get("appearance", {})
        upd_mouse = updated_cfg.get("mouse", {})

        i18n.set_language(upd_gen.get("language", "system"))
        _sync_tray_texts()

        key_overlay.apply_config(updated_cfg)
        cursor_overlay.update_config(
            upd_mouse,
            global_opacity=float(upd_app.get("global_opacity", 1.0)),
            preview_idle=getattr(settings_win, "_adjusting_cursor_transparency", False),
        )
        bridge.update_config(updated_cfg)

    settings_win.config_changed.connect(_on_config_updated)

    sample_ev = VisualEvent(
        kind="key",
        label_full="Shift + A",
        label_contracted="Shift + A",
        icon="⇧",
        modifiers=["Shift"],
        is_modifier_only=False,
    )
    settings_win.preview_active_changed.connect(
        lambda active: key_overlay.set_preview_pinned(active, sample_ev)
    )

    def _on_overlay_resolved_y(resolved_y: int) -> None:
        cfg.setdefault("appearance", {})["y"] = int(resolved_y)
        settings_win.set_resolved_y_from_overlay(int(resolved_y))

    key_overlay.resolved_y_changed.connect(_on_overlay_resolved_y)

    def _on_event(ev):
        if not state["paused"]:
            key_overlay.push_event(ev)

    def _on_cursor(pos, button, pressed, scroll_dir, dragging):
        if state["paused"]:
            cursor_overlay.hide()
            return
        if getattr(settings_win, "_adjusting_cursor_transparency", False):
            cursor_overlay.on_mouse_event(
                pos,
                button=None,
                pressed=False,
                scroll_dir=None,
                dragging=False,
            )
            return
        cursor_overlay.on_mouse_event(pos, button, pressed, scroll_dir, dragging)

    def _toggle_capture():
        state["paused"] = not state["paused"]
        if state["paused"]:
            key_overlay.hide()
            cursor_overlay.hide()
        else:
            cursor_overlay._refresh_visibility()
            if getattr(key_overlay, "events", None) or getattr(key_overlay, "preview_pinned", False):
                key_overlay.show()
        _sync_tray_texts()

    def _open_settings() -> None:
        settings_win.show()
        settings_win.raise_()
        settings_win.activateWindow()

    bridge = QtCaptureBridge(cfg, i18n)
    bridge.key_or_action_event.connect(_on_event)
    bridge.cursor_event.connect(_on_cursor)
    bridge.toggle_overlay_requested.connect(_toggle_capture)

    tray: QSystemTrayIcon | None = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(app)
        tray.setIcon(app_icon)
        tray.setToolTip("Mazkey")

        tray_menu = QMenu()

        action_settings = QAction(i18n.t("tray.settings", default="Configuración..."), tray_menu)
        action_settings.triggered.connect(_open_settings)
        tray_menu.addAction(action_settings)

        tray_toggle_action = QAction(i18n.t("tray.pause", default="Pausar captura"), tray_menu)
        tray_toggle_action.triggered.connect(_toggle_capture)
        tray_menu.addAction(tray_toggle_action)

        tray_menu.addSeparator()

        action_quit = QAction(i18n.t("tray.quit", default="Salir"), tray_menu)

        def _cleanup_and_quit(*_):
            if state["cleaning"]:
                return
            state["cleaning"] = True
            try:
                sig_pump.stop()
            except Exception:
                pass
            if tray is not None:
                try:
                    tray.hide()
                except Exception:
                    pass
            try:
                bridge.stop()
            except Exception:
                pass
            try:
                key_overlay.shutdown()
            except Exception:
                pass
            try:
                cursor_overlay.shutdown()
            except Exception:
                pass
            app.quit()

        action_quit.triggered.connect(_cleanup_and_quit)
        tray_menu.addAction(action_quit)
        tray_menu.aboutToShow.connect(_sync_tray_texts)
        _sync_tray_texts()

        def _on_tray_activated(reason: QSystemTrayIcon.ActivationReason) -> None:
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
                _open_settings()

        tray.activated.connect(_on_tray_activated)
        tray.setContextMenu(tray_menu)
        tray.show()
    else:
        def _cleanup_and_quit(*_):
            if state["cleaning"]:
                return
            state["cleaning"] = True
            try:
                sig_pump.stop()
            except Exception:
                pass
            try:
                bridge.stop()
            except Exception:
                pass
            try:
                key_overlay.shutdown()
            except Exception:
                pass
            try:
                cursor_overlay.shutdown()
            except Exception:
                pass
            app.quit()

    signal.signal(signal.SIGINT, _cleanup_and_quit)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _cleanup_and_quit)

    # Permite que el bucle de Qt atienda señales de Python periódicamente
    sig_pump = QTimer()
    sig_pump.timeout.connect(lambda: None)
    sig_pump.start(100)

    app.aboutToQuit.connect(_cleanup_and_quit)

    bridge.start()
    try:
        return app.exec()
    except KeyboardInterrupt:
        _cleanup_and_quit()
        return 0
    finally:
        _cleanup_and_quit()


if __name__ == "__main__":
    sys.exit(main())