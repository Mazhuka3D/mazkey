import os
import sys
import threading
from queue import Queue
from typing import Optional

from pynput import keyboard, mouse

ISO_LEVEL3_SHIFT_VKS = {
    65027,  # XK_ISO_Level3_Shift en X11
    65406,  # XK_Mode_switch en X11
}

ALT_GR_LABELS = ("Alt", "AltGr")

WIN_NUMPAD_VK_MAP = {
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

X11_NUMPAD_VK_MAP = {
    0xFF8D: "Enter",  # XK_KP_Enter
    0xFFAA: "*",      # XK_KP_Multiply
    0xFFAB: "+",      # XK_KP_Add
    0xFFAD: "-",      # XK_KP_Subtract
    0xFFAE: ".",      # XK_KP_Decimal
    0xFFAF: "/",      # XK_KP_Divide
    0xFFB0: "0",      # XK_KP_0
    0xFFB1: "1",      # XK_KP_1
    0xFFB2: "2",      # XK_KP_2
    0xFFB3: "3",      # XK_KP_3
    0xFFB4: "4",      # XK_KP_4
    0xFFB5: "5",      # XK_KP_5
    0xFFB6: "6",      # XK_KP_6
    0xFFB7: "7",      # XK_KP_7
    0xFFB8: "8",      # XK_KP_8
    0xFFB9: "9",      # XK_KP_9
}


class InputCapture:
    def __init__(self, event_queue: Queue, alt_gr_label: str = "AltGr"):
        self.event_queue = event_queue
        self.alt_gr_label = alt_gr_label
        self._lock = threading.Lock()
        self.active_modifiers: set[str] = set()
        self.last_label: Optional[str] = None
        self.kb_listener: Optional[keyboard.Listener] = None
        self.mouse_listener: Optional[mouse.Listener] = None

    def _vk_to_char(self, vk: int) -> Optional[str]:
        """Convierte virtual key codes según la plataforma cuando key.char no es útil."""
        if sys.platform == "win32":
            if vk in WIN_NUMPAD_VK_MAP:
                return WIN_NUMPAD_VK_MAP[vk]
            if 65 <= vk <= 90 or 48 <= vk <= 57:  # A-Z, 0-9
                return chr(vk)
            return None

        # En Linux/X11 pynput suele reportar KeySym en vk
        if vk in X11_NUMPAD_VK_MAP:
            return X11_NUMPAD_VK_MAP[vk]
        if 65 <= vk <= 90 or 97 <= vk <= 122:
            return chr(vk).upper()
        if 48 <= vk <= 57:
            return chr(vk)
        return None

    def _is_alt_gr(self, key) -> bool:
        """Detecta AltGr tanto en Windows como en sesiones Linux/X11."""
        if key == keyboard.Key.alt_gr:
            return True

        name = (getattr(key, "name", "") or "").lower()
        if "alt_gr" in name or "altgr" in name or "level3" in name:
            return True

        vk = getattr(key, "vk", None)
        if isinstance(vk, int) and vk in ISO_LEVEL3_SHIFT_VKS:
            return True

        return False

    def _normalize_key(self, key) -> Optional[str]:
        # AltGr antes de Alt genérico para no perderlo en X11
        if self._is_alt_gr(key):
            return self.alt_gr_label

        # Modificadores comunes
        if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r, keyboard.Key.ctrl):
            return "Ctrl"
        if key in (keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r):
            return "Shift"
        if key in (keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt):
            return "Alt"
        if key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):
            return "Win" if sys.platform == "win32" else "Super"

        # Si es un KeyCode numérico conocido (ej. con NumLock apagado o en X11), priorizar el mapeo numérico
        vk = getattr(key, "vk", None)
        if not isinstance(key, keyboard.Key) and isinstance(vk, int):
            if sys.platform == "win32" and vk in WIN_NUMPAD_VK_MAP:
                return WIN_NUMPAD_VK_MAP[vk]
            if not sys.platform.startswith("win") and vk in X11_NUMPAD_VK_MAP:
                return X11_NUMPAD_VK_MAP[vk]

        # Teclas especiales legibles
        if isinstance(key, keyboard.Key):
            special_map = {
                keyboard.Key.space: "Space",
                keyboard.Key.enter: "Enter",
                keyboard.Key.tab: "Tab",
                keyboard.Key.esc: "Esc",
                keyboard.Key.backspace: "Backspace",
                keyboard.Key.delete: "Del",
                keyboard.Key.up: "↑",
                keyboard.Key.down: "↓",
                keyboard.Key.left: "←",
                keyboard.Key.right: "→",
            }
            if key in special_map:
                return special_map[key]
            name = getattr(key, "name", None)
            return name.replace("_", " ").capitalize() if name else str(key)

        # Caracteres imprimibles normales
        char = getattr(key, "char", None)
        if isinstance(char, str) and char and char.isprintable():
            return char.upper()

        # Fallback por virtual key code
        if isinstance(vk, int):
            mapped = self._vk_to_char(vk)
            if mapped:
                return mapped

        return None

    def _is_modifier_label(self, label: str) -> bool:
        return label in ("Ctrl", "Shift", "Alt", "AltGr", "Win", "Super", self.alt_gr_label)

    def _format_button(self, button: mouse.Button) -> str:
        button_names = {
            mouse.Button.left: "Clic Izquierdo",
            mouse.Button.right: "Clic Derecho",
            mouse.Button.middle: "Clic Central",
        }
        if button in button_names:
            return button_names[button]

        name = getattr(button, "name", None)
        if name:
            return f"Botón {name.replace('_', ' ').capitalize()}"
        return str(button)

    def _on_press(self, key) -> None:
        label = self._normalize_key(key)
        if not label:
            return

        with self._lock:
            if self._is_modifier_label(label):
                self.active_modifiers.add(label)
                combo = " + ".join(sorted(self.active_modifiers))
            else:
                mods = sorted(self.active_modifiers)
                combo = " + ".join(mods + [label]) if mods else label

            # Evita inundar la cola si se mantiene pulsada exactamente la misma combinación
            if combo != self.last_label:
                self.last_label = combo
                self.event_queue.put(("key", combo))

    def _on_release(self, key) -> None:
        label = self._normalize_key(key)
        with self._lock:
            if label and self._is_modifier_label(label):
                self.active_modifiers.discard(label)
            self.last_label = None

    def _on_click(self, x, y, button, pressed) -> None:
        if not pressed:
            return

        btn_label = self._format_button(button)
        with self._lock:
            mods = sorted(self.active_modifiers)
        display = " + ".join(mods + [btn_label]) if mods else btn_label
        self.event_queue.put(("mouse", display))

    def start(self) -> None:
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            raise RuntimeError(
                "No se detectó DISPLAY en el entorno Linux; pynput requiere una sesión X11 activa."
            )

        self.stop()

        self.kb_listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self.mouse_listener = mouse.Listener(on_click=self._on_click)
        self.kb_listener.start()
        self.mouse_listener.start()

    def stop(self) -> None:
        kb = self.kb_listener
        ms = self.mouse_listener
        self.kb_listener = None
        self.mouse_listener = None

        if kb is not None:
            kb.stop()
        if ms is not None:
            ms.stop()

        with self._lock:
            self.active_modifiers.clear()
            self.last_label = None