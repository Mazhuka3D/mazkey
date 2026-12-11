import json
import locale
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


class I18nManager:
    """Gestiona la carga de paquetes de idioma JSON y la traducción de cadenas."""

    def __init__(self, locales_dir: Optional[Path] = None, default_lang: str = "system"):
        self.locales_dir: Path = self._resolve_locales_dir(locales_dir)
        self.current_lang: str = default_lang or "system"
        self._translations: Dict[str, Dict[str, Any]] = {}
        self._available_languages: List[Dict[str, str]] = []
        self.reload_locales()

    def _resolve_locales_dir(self, given_dir: Optional[Path]) -> Path:
        if given_dir is not None:
            return Path(given_dir)

        here = Path(__file__).resolve().parent
        candidates = [
            here / "locales",
            here.parent / "locales",
            Path.cwd() / "locales",
        ]
        for path in candidates:
            if path.exists() and path.is_dir():
                return path
        return here / "locales"

    def system_language(self) -> str:
        """Detecta el idioma del sistema operativo (p. ej. 'es-ES', 'en-US', 'de-DE')."""
        if sys.platform == "win32":
            try:
                import ctypes

                lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
                win_locale = locale.windows_locale.get(lang_id)
                if win_locale:
                    return win_locale.replace("_", "-")
            except Exception:
                pass

        for env_var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
            val = os.environ.get(env_var, "").strip()
            if val:
                clean = val.split(".", 1)[0].split(":", 1)[0].replace("_", "-")
                if clean and clean.lower() not in ("c", "posix"):
                    return clean

        try:
            sys_loc = locale.getlocale()[0]
            if sys_loc:
                return str(sys_loc).replace("_", "-")
        except Exception:
            pass

        return "es"

    def reload_locales(self) -> None:
        """Carga o recarga todos los archivos *.json de la carpeta de idiomas."""
        self._translations.clear()
        self._available_languages.clear()

        if not self.locales_dir.exists():
            return

        seen_files = set()
        for json_path in sorted(self.locales_dir.glob("*.json")):
            if json_path.name.lower() in seen_files:
                continue
            stem = json_path.stem.strip()
            if not stem:
                continue
            try:
                data = json.loads(json_path.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue

            seen_files.add(json_path.name.lower())

            full_code = stem.replace("_", "-").lower()
            base_code = full_code.split("-", 1)[0]

            self._translations[full_code] = data
            if base_code and base_code not in self._translations:
                self._translations[base_code] = data

            raw_meta = data.get("_meta") if isinstance(data.get("_meta"), dict) else data.get("meta")
            meta = raw_meta if isinstance(raw_meta, dict) else {}

            display_name = (
                meta.get("name")
                or meta.get("language")
                or meta.get("label")
                or data.get("name")
            )
            if not display_name or not str(display_name).strip():
                display_name = stem

            self._available_languages.append(
                {
                    "code": stem,
                    "name": str(display_name).strip(),
                    "file": json_path.name,
                }
            )

    def get_available_languages(self) -> List[Dict[str, str]]:
        """Devuelve la lista de idiomas disponibles encontrados en locales."""
        return list(self._available_languages)

    def set_language(self, lang_code: str) -> None:
        """Establece el idioma activo ('system' o código como 'es-ES', 'en-US', 'de-DE')."""
        self.current_lang = (lang_code or "system").strip() or "system"

    def _lookup_nested(self, data: Dict[str, Any], dotted_key: str) -> Any:
        cur: Any = data
        for part in dotted_key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return None
        return cur

    def t(self, key: str, default: Optional[str] = None) -> str:
        """Traduce una clave con puntos buscando código exacto, base y respaldos."""
        raw_lang = self.current_lang
        if not raw_lang or str(raw_lang).strip().lower() == "system":
            raw_lang = self.system_language()

        exact = str(raw_lang).strip().replace("_", "-").lower()
        base = exact.split("-", 1)[0] if exact else ""

        candidates = [c for c in (exact, base, "en", "es") if c]
        visited = set()

        for code in candidates:
            if code in visited:
                continue
            visited.add(code)
            data = self._translations.get(code)
            if isinstance(data, dict):
                found = self._lookup_nested(data, key)
                if isinstance(found, str) and found.strip():
                    return found

        return default if default is not None else key