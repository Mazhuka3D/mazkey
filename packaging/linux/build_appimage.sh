#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-}"
if [[ -z "${VERSION}" ]]; then
  echo "Uso: $0 <version>  (ejemplo: $0 1.2.0-beta)"
  exit 1
fi

APP_NAME="MazKey"
ARCH="x86_64"
REPO_OWNER="Mazhuka3D"
REPO_NAME="mazkey"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
APPDIR="${REPO_ROOT}/packaging/linux/AppImage/${APP_NAME}.AppDir"
DESKTOP_FILE="${APPDIR}/mazkey.desktop"
OUT_DIR="${REPO_ROOT}/release"
APPIMAGE_NAME="${APP_NAME}-${VERSION}-${ARCH}.AppImage"
APPIMAGE_PATH="${OUT_DIR}/${APPIMAGE_NAME}"
ZSYNC_PATH="${APPIMAGE_PATH}.zsync"
UPDATE_INFO="gh-releases-zsync|${REPO_OWNER}|${REPO_NAME}|latest|${APP_NAME}-*-${ARCH}.AppImage.zsync"

if [[ ! -d "${APPDIR}" ]]; then
  echo "Error: no se encuentra ${APPDIR}"
  exit 1
fi
if [[ ! -f "${DESKTOP_FILE}" ]]; then
  echo "Error: no se encuentra ${DESKTOP_FILE}"
  exit 1
fi

if command -v appimagetool >/dev/null 2>&1; then
  APPIMAGETOOL="appimagetool"
elif [[ -x "${HOME}/.local/bin/appimagetool" ]]; then
  APPIMAGETOOL="${HOME}/.local/bin/appimagetool"
elif [[ -x "${SCRIPT_DIR}/appimagetool-${ARCH}.AppImage" ]]; then
  APPIMAGETOOL="${SCRIPT_DIR}/appimagetool-${ARCH}.AppImage"
elif [[ -x "${REPO_ROOT}/appimagetool-${ARCH}.AppImage" ]]; then
  APPIMAGETOOL="${REPO_ROOT}/appimagetool-${ARCH}.AppImage"
else
  echo "Error: no se encuentra appimagetool"
  exit 1
fi

if ! command -v zsyncmake >/dev/null 2>&1; then
  echo "Error: falta zsyncmake (instala 'zsync')"
  exit 1
fi

mkdir -p "${OUT_DIR}"

set_desktop_key() {
  local key="$1"
  local value="$2"
  if grep -q "^${key}=" "${DESKTOP_FILE}"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "${DESKTOP_FILE}"
  else
    printf "%s=%s\n" "${key}" "${value}" >> "${DESKTOP_FILE}"
  fi
}

set_desktop_key "X-AppImage-Name" "${APP_NAME}"
set_desktop_key "X-AppImage-Version" "${VERSION}"
set_desktop_key "X-AppImage-Arch" "${ARCH}"
set_desktop_key "X-AppImage-Homepage" "https://github.com/${REPO_OWNER}/${REPO_NAME}"
set_desktop_key "X-AppImage-UpdateURL" "https://github.com/${REPO_OWNER}/${REPO_NAME}"

ARCH="${ARCH}" "${APPIMAGETOOL}" -u "${UPDATE_INFO}" "${APPDIR}" "${APPIMAGE_PATH}"
zsyncmake -u "${APPIMAGE_NAME}" -o "${ZSYNC_PATH}" "${APPIMAGE_PATH}"

echo "Generados:"
echo "  - ${APPIMAGE_PATH}"
echo "  - ${ZSYNC_PATH}"
