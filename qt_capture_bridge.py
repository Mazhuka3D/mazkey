import ctypes
from ctypes import wintypes
import math
import re
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple
from pynput import keyboard, mouse
from PySide6.QtCore import QObject, Signal

from event_model import EventAggregator, VisualEvent
from i18n_manager import I18nManager

# En QtCaptureBridge:
# Cuando pause_on_fullscreen está activo y _is_foreground_fullscreen() es True:
# oculta o pausa la emisión y notifica al controlador para ocultar los overlays.

ISO_LEVEL3_SHIFT_VKS = {
    65027,  # XK_ISO_Level3_Shift en X11
    65406,  # XK_Mode_switch en X11
}

# Constantes Win32 para teclas Windows izquierda y derecha
_VK_LWIN = 0x5B
_VK_RWIN = 0x5C

WIN_NUMPAD_VK_MAP: Dict[int, str] = {
    0x60: "0",
    0x61: "1",
    0x62: "2",
    0x63: "3",
    0x64: "4",
    0x65: "5",
    0x66: "6",
    0x67: "7",
    0x68: "8",
    0x69: "9",
    0x6A: "*",
    0x6B: "+",
    0x6D: "-",
    0x6E: ".",
    0x6F: "/",
}

X11_NUMPAD_VK_MAP: Dict[int, str] = {
    0xFF8D: "Enter",
    0xFFAA: "*",
    0xFFAB: "+",
    0xFFAD: "-",
    0xFFAE: ".",
    0xFFAF: "/",
    0xFFB0: "0",
    0xFFB1: "1",
    0xFFB2: "2",
    0xFFB3: "3",
    0xFFB4: "4",
    0xFFB5: "5",
    0xFFB6: "6",
    0xFFB7: "7",
    0xFFB8: "8",
    0xFFB9: "9",
}

LAYOUT_ALTGR_VK_MAPS: Dict[str, Dict[int, str]] = {
    "es": {
        65105: "{",   # XK_dead_acute -> { con AltGr en teclado ES
        231: "}",     # tecla ç -> } con AltGr en teclado ES
        65104: "[",   # XK_dead_grave -> [ con AltGr en teclado ES
        43: "]",      # tecla + -> ] con AltGr en teclado ES
        49: "|",      # tecla 1 -> | con AltGr en teclado ES
        50: "@",      # tecla 2 -> @ con AltGr en teclado ES
        51: "#",      # tecla 3 -> # con AltGr en teclado ES
        52: "~",      # tecla 4 -> ~ con AltGr en teclado ES
        53: "½",      # tecla 5 -> ½ con AltGr en teclado ES (Linux)
        54: "¬",      # tecla 6 -> ¬ con AltGr en teclado ES
        101: "€",     # tecla E -> € con AltGr en teclado ES
        186: "\\",    # tecla º -> \ con AltGr en teclado ES
    },
    # Plantillas listas para completar con vk verificados en X11:
    # Para analizar cambiar distribución con setxkbmap <codigo> (por ejemplo setxkbmap latam)
    "latam": {
        # 113: "@",   # ejemplo: tecla q (vk=113) -> @ en algunos layouts latam
    },
    "de": {
        # 113: "@",   # ejemplo: tecla q (vk=113) -> @ en QWERTZ alemán
        # 101: "€",   # tecla e (vk=101) -> € en QWERTZ alemán
    },
    "fr": {
        # 101: "€",   # tecla e (vk=101) -> € en AZERTY francés
    },
    "pt": {
        # 101: "€",   # tecla e (vk=101) -> € en teclado portugués
    },
    "gb": {
        # 101: "€",   # tecla e (vk=101) -> € en teclado UK
    },
}


def _is_win_key_physically_down() -> bool:
    """En Windows, comprueba si alguna tecla Win está realmente pulsada."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        left_down = bool(user32.GetAsyncKeyState(_VK_LWIN) & 0x8000)
        right_down = bool(user32.GetAsyncKeyState(_VK_RWIN) & 0x8000)
        return left_down or right_down
    except Exception:
        return False


def detect_keyboard_layout() -> str:
    """Detecta el código de distribución de teclado (ej. 'es', 'us', 'de', 'fr') en Linux o Windows."""
    if sys.platform != "win32":
        try:
            res = subprocess.run(
                ["setxkbmap", "-query"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if res.returncode == 0 and res.stdout:
                match = re.search(r"^\s*layout:\s*([^\s,]+)", res.stdout, flags=re.MULTILINE)
                if match:
                    return match.group(1).strip().lower()
        except Exception:
            pass
        return ""

    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        tid = user32.GetWindowThreadProcessId(hwnd, None) if hwnd else 0
        hkl = user32.GetKeyboardLayout(tid)
        lang_id = hkl & 0xFFFF
        primary_lang = lang_id & 0x3FF

        win_lang_map = {
            0x0A: "es",  # Español
            0x09: "en",  # Inglés
            0x07: "de",  # Alemán
            0x0C: "fr",  # Francés
            0x10: "it",  # Italiano
            0x16: "pt",  # Portugués
        }
        return win_lang_map.get(primary_lang, "")
    except Exception:
        return ""


class QtCaptureBridge(QObject):
    key_or_action_event = Signal(object)  # Emite VisualEvent para el KeyOverlayWindow
    cursor_event = Signal(object, object, bool, object, bool)  # pos, button, pressed, scroll_dir, dragging
    toggle_overlay_requested = Signal()

    def __init__(self, config: dict, i18n: I18nManager):
        super().__init__()
        self.config = config
        self.i18n = i18n
        self.aggregator = EventAggregator()
        self.keyboard_layout: str = detect_keyboard_layout()
        self._last_layout_check_ts: float = time.monotonic()
        self._layout_check_interval_sec: float = 1.5

        self.active_modifiers: List[str] = []
        self.last_key_sig: Optional[Tuple] = None

        self.mouse_down_pos: Optional[Tuple[int, int]] = None
        self.mouse_down_button: Optional[str] = None
        self.is_dragging: bool = False
        self.drag_emitted_for_gesture: bool = False

        self.kb_listener: Optional[keyboard.Listener] = None
        self.mouse_listener: Optional[mouse.Listener] = None

    def _clear_stuck_modifiers(self) -> None:
        """Limpia modificadores y firmas de repetición que puedan quedar tras Win+L."""
        self.active_modifiers.clear()
        self.last_key_sig = None

    def _sync_win_modifier_state(self) -> None:
        """En Windows, elimina 'Win' si el sistema indica que ya no está pulsada."""
        if sys.platform != "win32":
            return
        if not _is_win_key_physically_down():
            changed = False
            for win_label in ("Win", "Super", "Cmd", "Meta"):
                if win_label in self.active_modifiers:
                    self.active_modifiers.remove(win_label)
                    changed = True
            if changed:
                self.last_key_sig = None

    def _is_lock_shortcut_key(self, key) -> bool:
        """Detecta la tecla 'L' usada en combinaciones de bloqueo tipo Win+L."""
        char_val = getattr(key, "char", None)
        if isinstance(char_val, str) and char_val.lower() == "l":
            return True
        vk = getattr(key, "vk", None)
        if isinstance(vk, int) and vk == 76:  # 'L'
            return True
        key_str = str(key).lower()
        return key_str.endswith("'l'") or "vk=76" in key_str

    def _refresh_keyboard_layout_if_needed(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_layout_check_ts) < self._layout_check_interval_sec:
            return
        self._last_layout_check_ts = now
        detected = detect_keyboard_layout()
        if detected and detected != self.keyboard_layout:
            self.keyboard_layout = detected

    def _get_foreground_process_name(self) -> str:
        """Devuelve el nombre del ejecutable (p. ej. 'blender.exe') de la ventana activa en Windows."""
        if sys.platform != "win32":
            return ""
        try:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32

            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return ""

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if not h_proc:
                return ""

            try:
                buf_len = wintypes.DWORD(1024)
                buf = ctypes.create_unicode_buffer(1024)
                if kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(buf_len)):
                    full_path = buf.value
                    return full_path.rsplit("\\", 1)[-1].strip().lower()
            finally:
                kernel32.CloseHandle(h_proc)
        except Exception:
            return ""
        return ""

    def _is_foreground_process_excluded(self) -> bool:
        """Comprueba si el proceso de la ventana activa está en la lista de excluidos."""
        raw_list = self.config.get("general", {}).get("excluded_processes", [])
        if not raw_list:
            return False

        excluded = {
            str(item).strip().lower()
            for item in raw_list
            if str(item).strip()
        }
        if not excluded:
            return False

        active_exe = self._get_foreground_process_name()
        if not active_exe:
            return False

        if active_exe in excluded:
            return True

        # Permitir coincidencia aunque el usuario omita '.exe'
        active_stem = active_exe[:-4] if active_exe.endswith(".exe") else active_exe
        excluded_stems = {
            name[:-4] if name.endswith(".exe") else name
            for name in excluded
        }
        return active_stem in excluded_stems

    def _is_foreground_fullscreen(self) -> bool:
        """Devuelve True si la ventana activa ocupa la pantalla completa de su monitor."""
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.windll.user32

            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return False

            # Ignorar escritorio y shell principal de Windows
            desktop_hwnd = user32.GetDesktopWindow()
            shell_hwnd = user32.GetShellWindow()
            if hwnd in (desktop_hwnd, shell_hwnd):
                return False

            # Ignorar ventanas no visibles o minimizadas
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return False

            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return False

            # Monitor al que pertenece la ventana (MONITOR_DEFAULTTONEAREST = 2)
            hmon = user32.MonitorFromWindow(hwnd, 2)
            if not hmon:
                return False

            class MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                return False

            tol = 2  # Pequeña tolerancia en píxeles por bordes o escalado
            mon = mi.rcMonitor
            same_width = abs((rect.right - rect.left) - (mon.right - mon.left)) <= tol
            same_height = abs((rect.bottom - rect.top) - (mon.bottom - mon.top)) <= tol
            covers_top_left = (rect.left <= mon.left + tol) and (rect.top <= mon.top + tol)

            return bool(same_width and same_height and covers_top_left)
        except Exception:
            return False

    def _should_ignore_event(self) -> bool:
        """Indica si se debe omitir el evento por proceso excluido o pantalla completa."""
        if self._is_foreground_process_excluded():
            return True
        if bool(self.config.get("general", {}).get("pause_on_fullscreen", False)):
            if self._is_foreground_fullscreen():
                return True
        return False

    def update_config(self, config: dict) -> None:
        self.config = config
        self._clear_stuck_modifiers()
        self._refresh_keyboard_layout_if_needed(force=True)
        detected = detect_keyboard_layout()
        if detected:
            self.keyboard_layout = detected

    def _mouse_events_enabled(self) -> bool:
        mouse_cfg = self.config.get("mouse", {})
        if not isinstance(mouse_cfg, dict):
            return True
        return bool(mouse_cfg.get("mouse_events_enabled", True))

    def _mod_order(self) -> List[str]:
        return ["Ctrl", "Shift", "Alt", "AltGr", "Win", "Fn"]

    def _add_modifier(self, mod: str) -> None:
        if mod not in self.active_modifiers:
            self.active_modifiers.append(mod)
            self.active_modifiers.sort(
                key=lambda m: self._mod_order().index(m) if m in self._mod_order() else 99
            )

    def _remove_modifier(self, mod: str) -> None:
        if mod in self.active_modifiers:
            self.active_modifiers.remove(mod)

    def _is_alt_gr(self, key) -> bool:
        """Detecta AltGr en Windows y en Linux/X11 (incluyendo vk=65027 / 65406)."""
        if key == keyboard.Key.alt_gr:
            return True

        name = (getattr(key, "name", "") or "").lower()
        if "alt_gr" in name or "altgr" in name or "level3" in name:
            return True

        vk = getattr(key, "vk", None)
        if isinstance(vk, int) and vk in ISO_LEVEL3_SHIFT_VKS:
            return True

        return False

    def _normalize_key(self, key) -> Optional[dict]:
        """Devuelve un diccionario con info normalizada de la tecla o None."""
        # AltGr antes de Alt genérico para soportarlo en Windows y en Linux/X11
        if self._is_alt_gr(key):
            alt_gr_text = self.i18n.t("keys.alt_gr")
            if alt_gr_text == "keys.alt_gr":
                alt_gr_text = "AltGr"
            return {"id": "altgr", "full": alt_gr_text, "short": "AltGr", "icon": "⌥", "is_mod": True}

        # Modificadores
        if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r, keyboard.Key.ctrl):
            return {"id": "ctrl", "full": self.i18n.t("keys.ctrl"), "short": "Ctrl", "icon": "⌃", "is_mod": True}
        if key in (keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r):
            return {"id": "shift", "full": self.i18n.t("keys.shift"), "short": "Shift", "icon": "⇧", "is_mod": True}
        if key in (keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt):
            return {"id": "alt", "full": self.i18n.t("keys.alt"), "short": "Alt", "icon": "⌥", "is_mod": True}
        if key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):
            return {"id": "win", "full": self.i18n.t("keys.win"), "short": "Win", "icon": "❖", "is_mod": True}

        # Teclas especiales
        if isinstance(key, keyboard.Key):
            special = {
                keyboard.Key.space: ("space", self.i18n.t("keys.space"), "Space", "␣"),
                keyboard.Key.enter: ("enter", "Enter", "Enter", "↵"),
                keyboard.Key.tab: ("tab", "Tab", "Tab", "⇥"),
                keyboard.Key.esc: ("esc", "Escape", "Esc", "⎋"),
                keyboard.Key.backspace: ("backspace", "Backspace", "Bksp", "⌫"),
                keyboard.Key.delete: ("delete", "Delete", "Del", "⌦"),
                keyboard.Key.up: ("up", "Up", "↑", "↑"),
                keyboard.Key.down: ("down", "Down", "↓", "↓"),
                keyboard.Key.left: ("left", "Left", "←", "←"),
                keyboard.Key.right: ("right", "Right", "→", "→"),
            }
            if key in special:
                kid, full, short, icon = special[key]
                return {"id": kid, "full": full, "short": short, "icon": icon, "is_mod": False}

            name = getattr(key, "name", str(key))
            return {"id": name.lower(), "full": name.capitalize(), "short": name.capitalize(), "icon": "", "is_mod": False}

        # En Linux/X11, con AltGr activo consultamos el mapa del layout detectado si existe
        if sys.platform != "win32" and "AltGr" in self.active_modifiers:
            layout_map = LAYOUT_ALTGR_VK_MAPS.get(self.keyboard_layout, {})
            vk = getattr(key, "vk", None)
            if isinstance(vk, int) and vk in layout_map:
                mapped_sym = layout_map[vk]
                return {
                    "id": mapped_sym.lower(),
                    "full": mapped_sym,
                    "short": mapped_sym,
                    "icon": "",
                    "is_mod": False,
                }

        # Caracteres imprimibles
        vk = getattr(key, "vk", None)
        if not isinstance(key, keyboard.Key) and isinstance(vk, int):
            numpad_map = WIN_NUMPAD_VK_MAP if sys.platform == "win32" else X11_NUMPAD_VK_MAP
            if vk in numpad_map:
                ch = numpad_map[vk]
                return {"id": ch.lower(), "full": ch, "short": ch, "icon": "", "is_mod": False}

        if hasattr(key, "char") and key.char and key.char.isprintable():
            ch = key.char.upper()
            return {"id": ch.lower(), "full": ch, "short": ch, "icon": "", "is_mod": False}

        # Fallback por virtual key code (ej. Ctrl+Z en Windows o KeySym ASCII en X11)
        vk = getattr(key, "vk", None)
        if isinstance(vk, int):
            if 65 <= vk <= 90:
                ch = chr(vk)
                return {"id": ch.lower(), "full": ch, "short": ch, "icon": "", "is_mod": False}
            if sys.platform != "win32" and 97 <= vk <= 122:
                ch = chr(vk).upper()
                return {"id": ch.lower(), "full": ch, "short": ch, "icon": "", "is_mod": False}
            if 48 <= vk <= 57:
                ch = chr(vk)
                return {"id": ch, "full": ch, "short": ch, "icon": "", "is_mod": False}

        return None

    def _is_ignored_modifier(self, mod_short: str) -> bool:
        ignore_cfg = self.config.get("general", {}).get("ignore_keys", {})
        mapping = {
            "Ctrl": "ctrl",
            "Shift": "shift",
            "Alt": "alt",
            "AltGr": "alt",
            "Win": "win",
            "Fn": "fn",
        }
        cfg_key = mapping.get(mod_short)
        return bool(cfg_key and ignore_cfg.get(cfg_key, False))

    def _get_effective_modifiers(self) -> List[str]:
        self._sync_win_modifier_state()
        mods = [m for m in self.active_modifiers if not self._is_ignored_modifier(m)]
        # En Windows, AltGr suele generar Ctrl sintético; si AltGr está activo, evitamos mostrar Ctrl
        if sys.platform == "win32" and "AltGr" in mods and "Ctrl" in mods:
            mods = [m for m in mods if m != "Ctrl"]
        return mods

    def _check_toggle_shortcut(self, key_info: dict) -> bool:
        shortcut_str = self.config.get("general", {}).get("toggle_shortcut", "Shift+F12")
        parts = [p.strip().lower() for p in shortcut_str.split("+") if p.strip()]
        if not parts:
            return False

        mod_aliases = {
            "control": "ctrl",
            "maj": "shift",
            "maiusc": "shift",
            "super": "win",
            "meta": "win",
        }
        target_key = parts[-1]
        required_mods = {mod_aliases.get(p, p) for p in parts[:-1]}
        current_mods = {mod_aliases.get(str(m).lower(), str(m).lower()) for m in self.active_modifiers}

        if key_info["id"].lower() == target_key and current_mods == required_mods:
            self.toggle_overlay_requested.emit()
            return True
        return False

    def _on_key_press(self, key) -> None:
        self._refresh_keyboard_layout_if_needed()
        self._sync_win_modifier_state()

        # Al pulsar Win+L para bloquear sesión, limpiamos modificadores antes del bloqueo
        if self._is_lock_shortcut_key(key) and (
            "Win" in self.active_modifiers or _is_win_key_physically_down()
        ):
            self._clear_stuck_modifiers()
            return

        info = self._normalize_key(key)
        if not info:
            return

        if self._should_ignore_event():
            return

        if info["is_mod"]:
            self._add_modifier(info["short"])

        if self._check_toggle_shortcut(info):
            return

        if self._is_foreground_process_excluded():
            return

        general = self.config.get("general", {})
        shortcut_filter = bool(general.get("shortcut_filter_enabled", False))

        mods_for_combo = self._get_effective_modifiers()
        if info["is_mod"] and self._is_ignored_modifier(info["short"]):
            return

        has_combo = len(mods_for_combo) > 0 and not info["is_mod"]
        if shortcut_filter and not has_combo:
            return

        if info["is_mod"]:
            ev = VisualEvent(
                kind="key",
                label_full=info["full"],
                label_contracted=info["short"],
                icon=info["icon"],
                modifiers=mods_for_combo if mods_for_combo else [info["short"]],
                is_modifier_only=True,
            )
            # Evitar repetir continuamente al mantener pulsado un modificador solo
            sig = ("mod", tuple(ev.modifiers), ev.label_contracted)
            if sig == self.last_key_sig:
                return
            self.last_key_sig = sig
        else:
            prefix = " + ".join(mods_for_combo)
            full_label = f"{prefix} + {info['full']}" if prefix else info["full"]
            short_label = f"{prefix} + {info['short']}" if prefix else info["short"]
            ev = VisualEvent(
                kind="key",
                label_full=full_label,
                label_contracted=short_label,
                icon=info["icon"],
                modifiers=list(mods_for_combo),
                is_modifier_only=False,
            )

        processed = self.aggregator.process(ev)
        self.key_or_action_event.emit(processed)

    def _on_key_release(self, key) -> None:
        info = self._normalize_key(key)
        if info and info["is_mod"]:
            self._remove_modifier(info["short"])
        self._sync_win_modifier_state()
        self.last_key_sig = None

    def _button_to_name(self, button: mouse.Button) -> str:
        if button == mouse.Button.left:
            return "left"
        if button == mouse.Button.right:
            return "right"
        if button == mouse.Button.middle:
            return "middle"
        return "left"

    def _on_mouse_move(self, x: int, y: int) -> None:
        self._sync_win_modifier_state()
        if self._should_ignore_event():
            return

        if self._is_foreground_process_excluded():
            return

        pos = (int(x), int(y))
        if self.mouse_down_pos is not None and not self.is_dragging:
            dist = math.hypot(pos[0] - self.mouse_down_pos[0], pos[1] - self.mouse_down_pos[1])
            if dist >= 6.0:
                self.is_dragging = True
                if not self.drag_emitted_for_gesture and self._mouse_events_enabled():
                    self.drag_emitted_for_gesture = True
                    mods = self._get_effective_modifiers()
                    prefix = " + ".join(mods)
                    drag_txt = self.i18n.t("keys.drag")
                    ev = VisualEvent(
                        kind="mouse_drag",
                        label_full=f"{prefix} + {drag_txt}" if prefix else drag_txt,
                        label_contracted=f"{prefix} + Drag" if prefix else "Drag",
                        icon="⤢",
                        modifiers=mods,
                        pos=pos,
                        button=self.mouse_down_button,
                    )
                    self.key_or_action_event.emit(self.aggregator.process(ev))

        self.cursor_event.emit(pos, self.mouse_down_button, self.mouse_down_button is not None, None, self.is_dragging)

    def _on_mouse_click(self, x: int, y: int, button: mouse.Button, pressed: bool) -> None:
        self._sync_win_modifier_state()
        if self._should_ignore_event():
            return

        if self._is_foreground_process_excluded():
            return

        pos = (int(x), int(y))
        btn_name = self._button_to_name(button)

        if pressed:
            self.mouse_down_pos = pos
            self.mouse_down_button = btn_name
            self.is_dragging = False
            self.drag_emitted_for_gesture = False

            if self._mouse_events_enabled():
                btn_meta = {
                    "left": (self.i18n.t("keys.left_click"), "Left", "◧"),
                    "right": (self.i18n.t("keys.right_click"), "Right", "◨"),
                    "middle": (self.i18n.t("keys.middle_click"), "Middle", "◉"),
                }
                full_btn, short_btn, btn_icon = btn_meta.get(btn_name, ("Click", "Click", "🖱"))
                mods = self._get_effective_modifiers()
                prefix = " + ".join(mods)

                ev = VisualEvent(
                    kind="mouse_click",
                    label_full=f"{prefix} + {full_btn}" if prefix else full_btn,
                    label_contracted=f"{prefix} + {short_btn}" if prefix else short_btn,
                    icon=btn_icon,
                    modifiers=mods,
                    pos=pos,
                    button=btn_name,
                )
                self.key_or_action_event.emit(self.aggregator.process(ev))
        else:
            self.mouse_down_pos = None
            self.mouse_down_button = None
            self.is_dragging = False
            self.drag_emitted_for_gesture = False

        self.cursor_event.emit(pos, btn_name, pressed, None, False)

    def _on_mouse_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        self._sync_win_modifier_state()
        if self._should_ignore_event():
            return

        if self._is_foreground_process_excluded():
            return

        pos = (int(x), int(y))
        direction = "up" if dy > 0 else "down"
        icon = "↑" if direction == "up" else "↓"
        label = f"Scroll {icon}"

        if self._mouse_events_enabled():
            ev = VisualEvent(
                kind="mouse_scroll",
                label_full=label,
                label_contracted=label,
                icon=icon,
                modifiers=self._get_effective_modifiers(),
                pos=pos,
                scroll_dir=direction,
            )
            self.key_or_action_event.emit(self.aggregator.process(ev))
        self.cursor_event.emit(pos, self.mouse_down_button, self.mouse_down_button is not None, direction, self.is_dragging)

    def start(self) -> None:
        self._clear_stuck_modifiers()
        self.kb_listener = keyboard.Listener(on_press=self._on_key_press, on_release=self._on_key_release)
        self.mouse_listener = mouse.Listener(
            on_move=self._on_mouse_move,
            on_click=self._on_mouse_click,
            on_scroll=self._on_mouse_scroll,
        )
        self.kb_listener.start()
        self.mouse_listener.start()

    def stop(self) -> None:
        self._clear_stuck_modifiers()
        if self.kb_listener:
            self.kb_listener.stop()
        if self.mouse_listener:
            self.mouse_listener.stop()