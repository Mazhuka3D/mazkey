import sys
import time
from collections import deque
from typing import Deque, Optional, Tuple

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from event_model import VisualEvent
from i18n_manager import I18nManager
from key_renderer import KeyRenderer, rgba_to_qcolor
from render.animations import AnimationFrame, evaluate_animation, transition_durations


class KeyOverlayWindow(QWidget):
    """Ventana transparente sin foco para mostrar teclas, atajos e historial."""

    resolved_y_changed = Signal(int)

    def __init__(
        self,
        config: dict,
        i18n: Optional[I18nManager] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.config = config
        self.i18n = i18n or I18nManager()
        self.renderer = KeyRenderer(config)

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        if sys.platform.startswith("linux"):
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        self.setWindowFlags(flags)

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self.enabled: bool = True
        self.paused_by_fullscreen: bool = False
        self.preview_pinned: bool = False
        self._preview_sample: Optional[VisualEvent] = None
        self.events: Deque[Tuple[VisualEvent, float, float]] = deque(maxlen=12)

        # Estado de transición suave (fade out -> cambio de orientación -> fade in)
        self._orient_transition_phase: str = "none"  # "none" | "fade_out" | "fade_in"
        self._pending_config: Optional[dict] = None
        self._transition_factor: float = 1.0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start()

        self._apply_geometry_and_opacity()

    def _history_limit(self) -> int:
        gen_cfg = self.config.get("general", {})
        if not bool(gen_cfg.get("history_enabled", True)):
            return 1
        return max(1, min(5, int(gen_cfg.get("history_count", 4))))

    def _reference_key_size(self) -> Tuple[float, float]:
        sample_ev = VisualEvent(
            kind="key",
            label_full="Ctrl + Shift + Space",
            label_contracted="Ctrl + Shift + Space",
            icon="␣",
            modifiers=["Ctrl", "Shift"],
            is_modifier_only=False,
        )
        raw_w, raw_h = self.renderer.measure_size(sample_ev)
        return float(max(84, raw_w)), float(max(56, raw_h))

    def _target_screen(self):
        screens = QApplication.screens()
        mon_idx = int(self.config.get("appearance", {}).get("monitor_index", 0))
        if screens and 0 <= mon_idx < len(screens):
            return screens[mon_idx]
        return QApplication.primaryScreen()

    def _target_screen_geometry(self) -> QRect:
        screen = self._target_screen()
        return screen.geometry() if screen else QRect(0, 0, 1920, 1080)

    def _default_rel_y(self, cap_h: float, margin: int = 12) -> int:
        """Calcula la posición Y relativa justo por encima de la barra de tareas."""
        screen = self._target_screen()
        mon_rect = self._target_screen_geometry()
        if screen is not None:
            avail = screen.availableGeometry()
            bottom_offset = (avail.bottom() - mon_rect.top()) - int(cap_h) - margin - 8
            return max(8, bottom_offset)
        return max(8, mon_rect.height() - int(cap_h) - margin - 56)

    def _commit_config_now(self, config: dict) -> None:
        self.config = config
        self.renderer.update_config(config)

        max_keep = self._history_limit()
        while len(self.events) > max_keep:
            self.events.popleft()

        self._apply_geometry_and_opacity()

        if self.enabled and not self.paused_by_fullscreen and self.events:
            now = time.monotonic()
            self.events = deque(
                [(ev, created_ts, max(last_touch_ts, now)) for ev, created_ts, last_touch_ts in self.events],
                maxlen=self.events.maxlen,
            )
            self._show_if_needed()

        self.update()

    def apply_config(self, config: dict) -> None:
        self.update_config(config)

    def update_config(self, config: dict) -> None:
        prev_orientation = str(
            self.config.get("general", {}).get("history_orientation", "vertical")
        ).lower()
        new_orientation = str(
            config.get("general", {}).get("history_orientation", "vertical")
        ).lower()
        orientation_changed = prev_orientation != new_orientation

        has_content = bool(self.events or self.preview_pinned)
        if orientation_changed and self.isVisible() and has_content and self.enabled and not self.paused_by_fullscreen:
            self._pending_config = config
            self._orient_transition_phase = "fade_out"
            return

        self._orient_transition_phase = "none"
        self._pending_config = None
        self._transition_factor = 1.0
        self._commit_config_now(config)

    def resolve_bottom_left_y(self, config: Optional[dict] = None) -> int:
        """Devuelve la coordenada Y relativa real ligeramente separada encima de la barra de tareas."""
        cfg = config or self.config
        screens = QApplication.screens()
        mon_idx = int(cfg.get("appearance", {}).get("monitor_index", 0))
        screen = screens[mon_idx] if (screens and 0 <= mon_idx < len(screens)) else QApplication.primaryScreen()
        mon_rect = screen.geometry() if screen else QRect(0, 0, 1920, 1080)

        _, cap_h = self._reference_key_size()
        margin = 12
        bottom_gap = 10
        if screen is not None:
            avail = screen.availableGeometry()
            y_val = (avail.bottom() - mon_rect.top()) - int(cap_h) - margin - 8 - bottom_gap
            return max(8, int(y_val))
        return max(8, int(mon_rect.height() - int(cap_h) - margin - 56 - bottom_gap))

    def commit_reset_appearance_with_fade(self, config: dict) -> int:
        """Calcula Y inferior izquierda, aplica fade out/in y devuelve la Y real."""
        app_cfg = config.setdefault("appearance", {})
        resolved_y = self.resolve_bottom_left_y(config)
        app_cfg["y"] = int(resolved_y)

        has_content = bool(self.events or self.preview_pinned)
        if self.isVisible() and has_content and self.enabled and not self.paused_by_fullscreen:
            self._pending_config = config
            self._orient_transition_phase = "fade_out"
        else:
            self._orient_transition_phase = "none"
            self._pending_config = None
            self._transition_factor = 1.0
            self._commit_config_now(config)

        self.resolved_y_changed.emit(int(resolved_y))
        return int(resolved_y)

    def current_key_screen_rect(self) -> QRect:
        """Devuelve el QRect global real de la última tecla mostrada (o del slot de referencia)."""
        gen_cfg = self.config.get("general", {})
        orientation = str(gen_cfg.get("history_orientation", "vertical")).lower()
        spacing = 10
        margin = 12

        if self.events:
            ev, _, _ = self.events[-1]
            raw_w, raw_h = self.renderer.measure_size(ev)
            cap_w = float(min(raw_w, max(84, self.width() - margin * 2)))
            cap_h = float(min(raw_h, max(56, self.height() - margin * 2)))
        else:
            cap_w, cap_h = self._reference_key_size()

        if orientation == "horizontal":
            cx = float(margin)
            cy = float(margin)
            if len(self.events) > 1:
                items = list(self.events)[-self._history_limit():]
                for item_ev, _, _ in items[:-1]:
                    iw, ih = self.renderer.measure_size(item_ev)
                    iw = float(min(iw, max(84, self.width() - margin * 2)))
                    ih = float(min(ih, max(56, self.height() - margin * 2)))
                    if cx > float(margin) and cx + iw > self.width() - margin:
                        cx = float(margin)
                        cy += ih + spacing
                    cx += iw + spacing
            if cx > float(margin) and cx + cap_w > self.width() - margin:
                cx = float(margin)
                cy += cap_h + spacing
            slot_x = self.x() + int(cx)
            slot_y = self.y() + int(cy)
        else:
            latest_slot_y = float(self.height() - margin) - cap_h
            slot_x = self.x() + margin
            slot_y = self.y() + int(round(latest_slot_y))

        return QRect(slot_x, slot_y, int(cap_w), int(cap_h))

    def set_preview_pinned(self, pinned: bool, sample_event: Optional[VisualEvent] = None) -> None:
        """Fija o libera una tecla de muestra mientras se ajusta la configuración."""
        self.preview_pinned = bool(pinned)
        if sample_event is not None:
            self._preview_sample = sample_event

        if self.preview_pinned:
            if not self.enabled or self.paused_by_fullscreen:
                return
            now = time.monotonic()
            if not self.events:
                ev = self._preview_sample or VisualEvent(
                    kind="key",
                    label_full="Ctrl + Shift + A",
                    label_contracted="Ctrl + Shift + A",
                    icon="⇧",
                    modifiers=["Ctrl", "Shift"],
                    is_modifier_only=False,
                )
                count_val = max(1, int(getattr(ev, "repeat_count", 1) or getattr(ev, "count", 1) or 1))
                ev.count = count_val
                ev.repeat_count = count_val
                self.events.append((ev, now, now))
            self._apply_geometry_and_opacity()
            self._show_if_needed()
            self.update()
        else:
            self._tick()

    def show_preview_event(self, force: bool = False) -> None:
        """Muestra o mantiene una tecla de muestra para previsualizar cambios de estilo en vivo."""
        if not self.enabled or self.paused_by_fullscreen:
            return
        now = time.monotonic()
        if not self.events:
            sample = VisualEvent(
                kind="key",
                label_full="Ctrl + Shift + A",
                label_contracted="Ctrl + Shift + A",
                icon="⇧",
                modifiers=["Ctrl", "Shift"],
                is_modifier_only=False,
            )
            sample.count = 2
            sample.repeat_count = 2
            self.events.append((sample, now, now))
        elif force:
            ev, created_ts, _ = self.events[-1]
            self.events[-1] = (ev, created_ts, now)

        self._show_if_needed()
        self.update()

    def set_enabled_state(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        self._sync_visibility()

    def set_fullscreen_paused(self, paused: bool) -> None:
        self.paused_by_fullscreen = bool(paused)
        self._sync_visibility()

    def _sync_visibility(self) -> None:
        if not self.enabled or self.paused_by_fullscreen:
            self._orient_transition_phase = "none"
            self._pending_config = None
            self._transition_factor = 1.0
            self.hide()
        else:
            self._apply_geometry_and_opacity()
            if (self.events or self.preview_pinned) and not self.isVisible():
                self.show()

    def push_event(self, ev: VisualEvent) -> None:
        if not self.enabled or self.paused_by_fullscreen:
            return
        now = time.monotonic()
        max_keep = self._history_limit()

        if self.events:
            last_ev, created_ts, _ = self.events[-1]
            if (
                last_ev.label_contracted == ev.label_contracted
                and last_ev.label_full == ev.label_full
                and last_ev.icon == ev.icon
            ):
                new_count = (
                    max(
                        int(getattr(last_ev, "count", 1) or 1),
                        int(getattr(last_ev, "repeat_count", 1) or 1),
                    )
                    + 1
                )
                last_ev.count = new_count
                last_ev.repeat_count = new_count
                self.events[-1] = (last_ev, created_ts, now)
                self._show_if_needed()
                self.update()
                return

        init_count = max(1, int(getattr(ev, "repeat_count", 1) or getattr(ev, "count", 1) or 1))
        ev.count = init_count
        ev.repeat_count = init_count

        self.events.append((ev, now, now))
        while len(self.events) > max_keep:
            self.events.popleft()

        self._apply_geometry_and_opacity()
        self._show_if_needed()
        self.update()

    def _show_if_needed(self) -> None:
        if self.enabled and not self.paused_by_fullscreen and not self.isVisible():
            self._apply_geometry_and_opacity()
            self.show()

    def _apply_geometry_and_opacity(self) -> None:
        gen_cfg = self.config.get("general", {})
        app_cfg = self.config.get("appearance", {})

        mon_rect = self._target_screen_geometry()
        cap_w, cap_h = self._reference_key_size()
        spacing = 10
        margin = 12
        pad = margin * 2

        rel_x = int(app_cfg.get("x", 30))
        raw_y = app_cfg.get("y", -1)
        if raw_y is None or int(raw_y) < 0:
            rel_y = self.resolve_bottom_left_y(self.config)
            app_cfg["y"] = int(rel_y)
        else:
            rel_y = int(raw_y)

        max_rows = self._history_limit()
        orientation = str(gen_cfg.get("history_orientation", "vertical")).lower()

        max_avail_w = max(320, mon_rect.width() - 24)
        max_avail_h = max(96, mon_rect.height() - 24)

        abs_x = mon_rect.x() + rel_x
        base_y = mon_rect.y() + rel_y

        bottom_pad = 2
        if orientation != "horizontal":
            single_row_h = int(cap_h) + pad
            max_base_y = mon_rect.bottom() - bottom_pad - single_row_h
            if base_y > max_base_y:
                base_y = max(mon_rect.top() + bottom_pad, max_base_y)

        if orientation == "horizontal":
            desired_w = int(cap_w * max_rows + spacing * max(0, max_rows - 1) + pad)
            width = min(max_avail_w, max(320, desired_w))
            cols_per_row = max(1, (width - pad + spacing) // max(1, int(cap_w + spacing)))
            num_rows = max(1, (max_rows + cols_per_row - 1) // cols_per_row)
            desired_h = int(num_rows * cap_h + max(0, num_rows - 1) * spacing + pad)
            height = min(max_avail_h, max(96, desired_h))
            abs_y = base_y
        else:
            width = min(max_avail_w, max(280, int(cap_w + pad)))
            desired_h = int(max_rows * cap_h + max(0, max_rows - 1) * spacing + pad)
            height = min(max_avail_h, max(96, desired_h))
            abs_y = base_y + int(cap_h) - height + pad

        if abs_x + width > mon_rect.right() - bottom_pad:
            abs_x = max(mon_rect.left() + bottom_pad, mon_rect.right() - width - bottom_pad)
        if abs_x < mon_rect.left() + bottom_pad:
            abs_x = mon_rect.left() + bottom_pad

        if abs_y < mon_rect.top() + bottom_pad:
            abs_y = mon_rect.top() + bottom_pad

        self.setGeometry(abs_x, abs_y, width, height)

        base_opacity = max(0.2, min(1.0, float(app_cfg.get("global_opacity", 1.0))))
        effective_opacity = max(0.01, base_opacity * self._transition_factor)
        self.setWindowOpacity(effective_opacity)

    def _advance_orientation_transition(self) -> None:
        if self._orient_transition_phase == "fade_out":
            self._transition_factor = max(0.0, self._transition_factor - 0.16)
            base_opacity = max(0.2, min(1.0, float(self.config.get("appearance", {}).get("global_opacity", 1.0))))
            self.setWindowOpacity(max(0.01, base_opacity * self._transition_factor))
            if self._transition_factor <= 0.02:
                pending = self._pending_config
                self._pending_config = None
                self._orient_transition_phase = "fade_in"
                if pending is not None:
                    self._commit_config_now(pending)
        elif self._orient_transition_phase == "fade_in":
            self._transition_factor = min(1.0, self._transition_factor + 0.14)
            base_opacity = max(0.2, min(1.0, float(self.config.get("appearance", {}).get("global_opacity", 1.0))))
            self.setWindowOpacity(max(0.01, base_opacity * self._transition_factor))
            if self._transition_factor >= 0.999:
                self._transition_factor = 1.0
                self._orient_transition_phase = "none"
                self.setWindowOpacity(base_opacity)

    def _tick(self) -> None:
        if not self.enabled or self.paused_by_fullscreen:
            if self.isVisible():
                self.hide()
            return

        if self._orient_transition_phase != "none":
            self._advance_orientation_transition()

        if not self.events:
            if self.preview_pinned:
                self.set_preview_pinned(True)
            elif self.isVisible():
                self._orient_transition_phase = "none"
                self._transition_factor = 1.0
                self.hide()
            return

        now = time.monotonic()
        duration = float(self.config.get("appearance", {}).get("duration_sec", 2.0))
        changed = False

        min_keep = 1 if self.preview_pinned else 0
        while len(self.events) > min_keep:
            _, _, last_touch = self.events[0]
            if (now - last_touch) >= duration:
                self.events.popleft()
                changed = True
            else:
                break

        if self.preview_pinned and len(self.events) == 1:
            ev, created_ts, _ = self.events[-1]
            self.events[-1] = (ev, created_ts, now)

        if not self.events:
            if self.isVisible():
                self._orient_transition_phase = "none"
                self._transition_factor = 1.0
                self.hide()
            return

        if changed or self.isVisible() or self._orient_transition_phase != "none":
            self.update()

    def _item_frame(self, created_ts: float, last_touch_ts: float, now: float) -> AnimationFrame:
        """Evalúa el frame de animación usando el catálogo de render.animations."""
        app_cfg = self.config.get("appearance", {})
        duration = max(0.2, float(app_cfg.get("duration_sec", 2.0)))
        speed = max(0.0, min(1.0, float(app_cfg.get("animation_speed", 0.25))))
        style = str(app_cfg.get("animation_style", "fade"))

        enter_sec, exit_sec = transition_durations(speed, duration)
        elapsed_since_create = max(0.0, now - created_ts)
        elapsed_idle = max(0.0, now - last_touch_ts)

        if elapsed_idle >= duration - exit_sec and not self.preview_pinned:
            exit_p = (elapsed_idle - (duration - exit_sec)) / max(0.01, exit_sec)
            return evaluate_animation(style, phase="exit", progress=exit_p, speed=speed)

        if elapsed_since_create < enter_sec:
            enter_p = elapsed_since_create / max(0.01, enter_sec)
            return evaluate_animation(style, phase="enter", progress=enter_p, speed=speed)

        return evaluate_animation(style, phase="hold", progress=1.0, speed=speed)

    def _paint_key_item(
        self,
        painter: QPainter,
        rect: QRectF,
        ev: VisualEvent,
        frame: AnimationFrame,
    ) -> None:
        """Dibuja un ítem de teclado aplicando opacidad, escala, desplazamiento y desenfoque."""
        if frame.opacity <= 0.01:
            return

        painter.save()
        painter.setOpacity(frame.opacity)

        cx = rect.x() + frame.offset_x
        cy = rect.y() + frame.offset_y
        w = rect.width()
        h = rect.height()

        if frame.scale != 1.0:
            center = QPoint(int(cx + w / 2.0), int(cy + h / 2.0))
            painter.translate(center)
            painter.scale(frame.scale, frame.scale)
            painter.translate(-center)

        target_rect = QRectF(cx, cy, w, h)

        if frame.blur_radius > 0.2:
            iw = max(1, int(round(w)))
            ih = max(1, int(round(h)))
            pm = QPixmap(iw, ih)
            pm.fill(Qt.GlobalColor.transparent)

            pm_painter = QPainter(pm)
            pm_painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pm_painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            self.renderer.paint(pm_painter, QRectF(0.0, 0.0, float(iw), float(ih)), ev)
            pm_painter.end()

            # Factor suave según blur_radius (0..8 px -> 1.0..0.35 de escala)
            ratio = max(0.35, 1.0 - (min(8.0, frame.blur_radius) / 12.0))
            small = pm.scaled(
                max(1, int(round(iw * ratio))),
                max(1, int(round(ih * ratio))),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            blurred = small.scaled(
                iw,
                ih,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(target_rect.toRect(), blurred)
        else:
            self.renderer.paint(painter, target_rect, ev)

        painter.restore()

    def paintEvent(self, event) -> None:
        if not self.enabled or self.paused_by_fullscreen or not self.events:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        now = time.monotonic()
        gen_cfg = self.config.get("general", {})
        kb_cfg = self.config.get("keyboard", {})

        history_enabled = bool(gen_cfg.get("history_enabled", True))
        max_keep = self._history_limit()
        orientation = str(gen_cfg.get("history_orientation", "vertical")).lower()

        items = list(self.events)[-max_keep:] if history_enabled else [self.events[-1]]
        spacing = 10
        margin = 12

        clamped_sizes = [
            (
                float(min(raw_w, max(84, self.width() - margin * 2))),
                float(min(raw_h, max(56, self.height() - margin * 2))),
            )
            for ev, _, _ in items
            for raw_w, raw_h in [self.renderer.measure_size(ev)]
        ]

        if orientation == "horizontal":
            if bool(kb_cfg.get("background", {}).get("enabled", False)) and clamped_sizes:
                box_w = sum(w for w, _ in clamped_sizes) + spacing * max(0, len(clamped_sizes) - 1) + margin * 2
                box_h = max(h for _, h in clamped_sizes) + margin * 2
                bg_col = rgba_to_qcolor(kb_cfg.get("background", {}).get("color", [9, 9, 11, 140]))
                radius = float(kb_cfg.get("border", {}).get("radius", 8.0))
                bg_path = QPainterPath()
                bg_path.addRoundedRect(
                    QRectF(2.0, 2.0, min(self.width() - 4.0, float(box_w)), min(self.height() - 4.0, float(box_h))),
                    radius,
                    radius,
                )
                painter.fillPath(bg_path, bg_col)

            cursor_x = float(margin)
            cursor_y = float(margin)

            for (ev, created_ts, last_touch_ts), (cap_w, cap_h) in zip(items, clamped_sizes):
                frame = self._item_frame(created_ts, last_touch_ts, now)
                if frame.opacity <= 0.01:
                    continue

                if cursor_x > float(margin) and cursor_x + cap_w > self.width() - margin:
                    cursor_x = float(margin)
                    cursor_y += cap_h + spacing

                rect = QRectF(cursor_x, cursor_y, cap_w, cap_h)
                self._paint_key_item(painter, rect, ev, frame)

                cursor_x += cap_w + spacing
        else:
            stack_h = sum(h for _, h in clamped_sizes) + spacing * max(0, len(clamped_sizes) - 1)
            stack_bottom = float(self.height() - margin)
            stack_top = max(float(margin), stack_bottom - stack_h)

            if bool(kb_cfg.get("background", {}).get("enabled", False)) and clamped_sizes:
                box_w = max(w for w, _ in clamped_sizes) + margin * 2
                box_h = stack_h + margin * 2
                bg_top = max(2.0, stack_top - float(margin))
                bg_h = min(float(self.height()) - bg_top - 2.0, float(box_h))
                bg_col = rgba_to_qcolor(kb_cfg.get("background", {}).get("color", [9, 9, 11, 140]))
                radius = float(kb_cfg.get("border", {}).get("radius", 8.0))
                bg_path = QPainterPath()
                bg_path.addRoundedRect(
                    QRectF(2.0, bg_top, min(float(self.width()) - 4.0, float(box_w)), bg_h),
                    radius,
                    radius,
                )
                painter.fillPath(bg_path, bg_col)

            cursor_bottom = stack_bottom
            for (ev, created_ts, last_touch_ts), (cap_w, cap_h) in reversed(list(zip(items, clamped_sizes))):
                top_y = cursor_bottom - cap_h

                frame = self._item_frame(created_ts, last_touch_ts, now)
                if frame.opacity > 0.01:
                    rect = QRectF(float(margin), top_y, cap_w, cap_h)
                    self._paint_key_item(painter, rect, ev, frame)

                cursor_bottom = top_y - spacing

    def shutdown(self) -> None:
        """Detiene temporizadores y oculta el overlay al cerrar la aplicación."""
        if hasattr(self, "_anim_timer") and self._anim_timer.isActive():
            self._anim_timer.stop()
        self.hide()


class CursorOverlayWindow(QWidget):
    """Ventana transparente sin foco para resaltar el cursor, clics, rueda y arrastre."""

    def __init__(
        self,
        config: dict,
        i18n: Optional[I18nManager] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.config = config
        self.i18n = i18n or I18nManager()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self.enabled: bool = True
        self.paused_by_fullscreen: bool = False
        self.cursor_pos: Optional[Tuple[int, int]] = None
        self.active_button: Optional[str] = None
        self.button_pressed: bool = False
        self.scroll_dir: Optional[str] = None
        self.is_dragging: bool = False
        self._last_activity_ts: float = 0.0

        self._decay_timer = QTimer(self)
        self._decay_timer.setInterval(30)
        self._decay_timer.timeout.connect(self._tick)
        self._decay_timer.start()

        self._fit_virtual_desktop()

    def apply_config(self, config: dict) -> None:
        self.update_config(config)

    def update_config(self, config: dict) -> None:
        self.config = config
        opacity = float(self.config.get("appearance", {}).get("global_opacity", 1.0))
        self.setWindowOpacity(max(0.2, min(1.0, opacity)))
        self._sync_visibility()
        self.update()

    def set_enabled_state(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        self._sync_visibility()

    def set_fullscreen_paused(self, paused: bool) -> None:
        self.paused_by_fullscreen = bool(paused)
        self._sync_visibility()

    def _sync_visibility(self) -> None:
        if not self.enabled or self.paused_by_fullscreen:
            self.hide()
            return
        always_vis = bool(self.config.get("mouse", {}).get("cursor_highlight", {}).get("always_visible", False))
        keep_ind = bool(self.config.get("mouse", {}).get("button_indicator", {}).get("keep_indicator", False))
        if always_vis or keep_ind or self.cursor_pos is not None:
            self._fit_virtual_desktop()
            if not self.isVisible():
                self.show()

    def _fit_virtual_desktop(self) -> None:
        screens = QApplication.screens()
        if not screens:
            return
        min_x = min(s.geometry().x() for s in screens)
        min_y = min(s.geometry().y() for s in screens)
        max_x = max(s.geometry().x() + s.geometry().width() for s in screens)
        max_y = max(s.geometry().y() + s.geometry().height() for s in screens)
        self.setGeometry(min_x, min_y, max(1, max_x - min_x), max(1, max_y - min_y))

    def update_cursor_state(
        self,
        pos: Optional[Tuple[int, int]],
        button: Optional[str],
        pressed: bool,
        scroll_dir: Optional[str],
        dragging: bool,
    ) -> None:
        if not self.enabled or self.paused_by_fullscreen:
            return
        if pos is not None:
            self.cursor_pos = (int(pos[0]), int(pos[1]))
        self.active_button = button
        self.button_pressed = bool(pressed)
        self.scroll_dir = scroll_dir
        self.is_dragging = bool(dragging)
        self._last_activity_ts = time.monotonic()

        self._fit_virtual_desktop()
        if not self.isVisible():
            self.show()
        self.update()

    def _tick(self) -> None:
        if not self.enabled or self.paused_by_fullscreen:
            if self.isVisible():
                self.hide()
            return

        ms_cfg = self.config.get("mouse", {})
        always_vis = bool(ms_cfg.get("cursor_highlight", {}).get("always_visible", False))
        keep_ind = bool(ms_cfg.get("button_indicator", {}).get("keep_indicator", False))

        if always_vis or keep_ind:
            if not self.isVisible():
                self._fit_virtual_desktop()
                self.show()
            return

        if self._last_activity_ts > 0.0 and (time.monotonic() - self._last_activity_ts) > 0.45 and not self.button_pressed:
            self.scroll_dir = None
            self.is_dragging = False
            if self.isVisible():
                self.hide()

    def paintEvent(self, event) -> None:
        if not self.enabled or self.paused_by_fullscreen or self.cursor_pos is None:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        local_x = float(self.cursor_pos[0] - self.x())
        local_y = float(self.cursor_pos[1] - self.y())

        ms_cfg = self.config.get("mouse", {})
        ch_cfg = ms_cfg.get("cursor_highlight", {})
        bi_cfg = ms_cfg.get("button_indicator", {})

        show_clicks = bool(ch_cfg.get("show_clicks", True))
        always_visible = bool(ch_cfg.get("always_visible", False))
        radius = float(ch_cfg.get("radius", 24))
        ring_color = rgba_to_qcolor(ch_cfg.get("color", [56, 189, 248, 220]))

        if always_visible or (show_clicks and (self.button_pressed or self.is_dragging)):
            pen_w = 3.5 if (self.button_pressed or self.is_dragging) else 2.2
            painter.setPen(QPen(ring_color, pen_w))
            if self.button_pressed or self.is_dragging:
                fill = QColor(ring_color)
                fill.setAlpha(max(35, int(ring_color.alpha() * 0.25)))
                painter.setBrush(fill)
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPoint(int(local_x), int(local_y)), int(radius), int(radius))

        show_ind = bool(bi_cfg.get("show_indicator", True))
        keep_ind = bool(bi_cfg.get("keep_indicator", False))
        show_drag = bool(bi_cfg.get("show_drag", True))

        if show_ind and (keep_ind or self.button_pressed or self.scroll_dir or (show_drag and self.is_dragging)):
            if self.is_dragging and show_drag:
                col = rgba_to_qcolor(bi_cfg.get("drag_color", [244, 114, 182, 245]))
                badge_text = "DRAG"
            elif self.scroll_dir:
                col = rgba_to_qcolor(bi_cfg.get("wheel_color", [132, 204, 22, 245]))
                badge_text = "↑" if self.scroll_dir == "up" else "↓"
            elif self.active_button == "middle":
                col = rgba_to_qcolor(bi_cfg.get("middle_click_color", [249, 115, 22, 245]))
                badge_text = "M"
            elif self.active_button == "right":
                col = rgba_to_qcolor(bi_cfg.get("right_click_color", [14, 165, 233, 245]))
                badge_text = "R"
            else:
                col = rgba_to_qcolor(bi_cfg.get("left_click_color", [239, 68, 68, 245]))
                badge_text = "L"

            pill_w = 38.0
            pill_h = 22.0
            pill_rect = QRectF(local_x + radius * 0.65, local_y - pill_h - radius * 0.45, pill_w, pill_h)
            pill_path = QPainterPath()
            pill_path.addRoundedRect(pill_rect, 7.0, 7.0)

            painter.fillPath(pill_path, col)
            painter.setPen(QPen(QColor(255, 255, 255, 210), 1.2))
            painter.drawPath(pill_path)

            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, badge_text)

    def shutdown(self) -> None:
        """Detiene temporizadores y oculta el overlay al cerrar la aplicación."""
        if hasattr(self, "_decay_timer") and self._decay_timer.isActive():
            self._decay_timer.stop()
        self.hide()