# MazKey

Visualizador de pulsaciones de teclado y acciones de ratón pensado para **grabación de contenidos** y **streaming**, con personalización en tiempo real y bajo consumo[cite: 1].

> **Estado del proyecto:** En desarrollo activo. El código base se comparte entre sistemas y el proceso de compilación y empaquetado para **Windows** y **Linux Mint (X11)** está en curso[cite: 1].

---

## Características principales

* **Interfaz de configuración por pestañas:** *General*, *Apariencia*, *Teclado*, *Ratón* y *Acerca de*.
* **Teclado:** estilos de tecla configurables (*Simple*, *Portátil / Laptop*, *Bajo Perfil / Low Profile*, *PBT* y *Master key*), ajuste de tamaño, variantes de texto o iconos, contador de repeticiones, resaltado de modificadoras, gradientes, bordes y fondo.
* **Ratón:** resaltado de cursor (con opción de mantenerlo siempre visible o mostrar clics), tamaño y color del aro, e indicador de botones, rueda y arrastre con colores personalizables.
* **Apariencia y comportamiento:** historial configurable (vertical u horizontal y cantidad), atajo de teclado para alternar la visibilidad de MazKey, pausa en ventana a pantalla completa, lista de procesos excluidos (por ejemplo, gestores de contraseñas como KeePass, 1Password, Bitwarden o Dashlane), opacidad global y animaciones (*Fade*, *Zoom*, *Slide*).
* **Multiidioma:** soporte mediante archivos de localización en `locales/` (incluyendo `es-ES`, `en-US` y `de-DE`).

---

## Estructura del proyecto (en evolución)

```text
mazkey/
├── locales/            # Archivos de traducción (es-ES.json, en-US.json, de-DE.json...)
├── packaging/
│   └── windows/
│       └── Mazkey.iss  # Script de Inno Setup para el instalador de Windows
├── Mazkey.spec         # Configuración de PyInstaller (Windows y Linux X11)
├── main_qt.py          # Punto de entrada de la aplicación
├── LICENSE             # Texto completo de la licencia GPLv3
└── README.md
```

---

## Configuración y rutas de datos

En modo empaquetado, **MazKey** guarda la configuración del usuario (`config.json`) fuera del directorio de instalación para evitar problemas de permisos:

* **Windows:** `%APPDATA%\Mazkey\config.json`
* **Linux:** `$XDG_CONFIG_HOME/Mazkey/config.json` (o `~/.config/Mazkey/config.json` si `XDG_CONFIG_HOME` no está definido)

> **Nota sobre Linux:** En sesiones gráficas **X11/Xorg** (habitual en Linux Mint) encaja directamente con los submódulos X11 configurados en `Mazkey.spec`; en **Wayland**, la captura global de entrada puede requerir sesión X11.

---

## Compilación y empaquetado

* **PyInstaller:** se utiliza `Mazkey.spec` para generar el paquete de la aplicación.
* **Instalador de Windows:** generado mediante Inno Setup (`Mazkey.iss`).

*(Las instrucciones detalladas de entorno y compilación se completarán cuando se cierren los ajustes finales en ambos sistemas)*.

---

## Licencia

**MazKey** se distribuye de forma **libre y gratuita** bajo la licencia **GNU General Public License v3.0 (GPLv3)**.

* **Licencia del proyecto:** Puedes consultar el texto íntegro de la **GPLv3** en el archivo [`LICENSE`](LICENSE) en la raíz del repositorio. Esto garantiza la libertad de usar, estudiar, modificar y redistribuir el software conforme a los términos de la licencia.
* **Componentes de terceros:** Este proyecto emplea librerías y herramientas de terceros (como Qt/PySide6 y `pynput`), cada una sujeta a sus propias licencias y condiciones.