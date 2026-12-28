"""Fuente única de versión para MazKey v2."""

from dataclasses import dataclass


@dataclass(frozen=True)
class VersionInfo:
    """Representa los componentes semánticos de versión de la aplicación."""

    major: int = 2
    minor: int = 0
    patch: int = 0
    prerelease: str = "alfa"  # "alfa", "beta" o "" para release

    @property
    def core(self) -> str:
        """Devuelve la versión numérica corta (p. ej. '2.0.0')."""
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def full(self) -> str:
        """Devuelve la versión completa con prerrelease (p. ej. '2.0.0-alfa')."""
        return f"{self.core}-{self.prerelease}" if self.prerelease else self.core

    @property
    def display_about(self) -> str:
        """Texto visible en la pestaña 'Acerca de'."""
        return f"Versión {self.full}" if self.prerelease else f"Versión {self.core}"

    @property
    def footer_badge(self) -> str:
        """Etiqueta compacta para el pie de la ventana."""
        return f"MazKey v{self.core}"


VERSION = VersionInfo()
APP_VERSION = VERSION.full
APP_VERSION_SHORT = VERSION.core