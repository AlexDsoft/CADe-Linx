#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.2.0~beta.1}"
MODE="${2:-beta}"
ARCH="all"

case "$MODE" in
  beta)
    PKG_NAME="cade-linx-beta"
    APP_TITLE="CADe Linx 2.2 Beta"
    BIN_NAME="cade-linx-beta"
    INSTALL_DIR="/usr/share/cade-linx-beta"
    ICON_NAME="cade-linx-beta"
    DESKTOP_NAME="cade-linx-beta"
    REGISTER_MIME=0
    DESC_SUFFIX=" (edición beta instalable en paralelo con CADe Linx estable)"
    ;;
  stable)
    PKG_NAME="cade-linx"
    APP_TITLE="CADe Linx"
    BIN_NAME="cade-linx"
    INSTALL_DIR="/usr/share/cade-linx"
    ICON_NAME="cade-linx"
    DESKTOP_NAME="cade-linx"
    REGISTER_MIME=1
    DESC_SUFFIX=""
    ;;
  *)
    echo "Modo inválido: '$MODE'. Usa 'beta' o 'stable'." >&2
    exit 1
    ;;
esac

BUILD_DIR="$(mktemp -d)"
PKG_DIR="${BUILD_DIR}/${PKG_NAME}_${VERSION}_${ARCH}"

trap 'rm -rf "$BUILD_DIR"' EXIT

mkdir -p \
  "$PKG_DIR/DEBIAN" \
  "$PKG_DIR/usr/bin" \
  "$PKG_DIR${INSTALL_DIR}" \
  "$PKG_DIR/usr/share/applications" \
  "$PKG_DIR/usr/share/icons/hicolor/scalable/apps"

# Copiar código fuente y recursos de la aplicación
cp main.py app_version.py icon.svg cadelinx.svg LICENSE README.md requirements.txt "$PKG_DIR${INSTALL_DIR}/"
for dir in canvas components engine ui; do
  cp -r "$dir" "$PKG_DIR${INSTALL_DIR}/"
done
find "$PKG_DIR${INSTALL_DIR}" -type d -name "__pycache__" -exec rm -rf {} +

# Ejecutable en /usr/bin
cat <<BIN > "$PKG_DIR/usr/bin/${BIN_NAME}"
#!/bin/sh
export CADELINX_APP_NAME="${APP_TITLE}"
export CADELINX_DESKTOP_ID="${DESKTOP_NAME}"
exec python3 "${INSTALL_DIR}/main.py" "\$@"
BIN
chmod 0755 "$PKG_DIR/usr/bin/${BIN_NAME}"

# Icono de la aplicación
cp icon.svg "$PKG_DIR/usr/share/icons/hicolor/scalable/apps/${ICON_NAME}.svg"

# Lanzador del menú de aplicaciones
cat <<DESKTOP > "$PKG_DIR/usr/share/applications/${DESKTOP_NAME}.desktop"
[Desktop Entry]
Type=Application
Name=${APP_TITLE}
Comment=Simulador de Automatismos Eléctricos
Exec=${BIN_NAME} %f
Icon=${ICON_NAME}
Terminal=false
Categories=Education;Engineering;Electronics;
DESKTOP

# Registro MIME solo en modo estable (evita quitarle *.cade a la v1 durante la beta)
if [ "$REGISTER_MIME" -eq 1 ]; then
  mkdir -p \
    "$PKG_DIR/usr/share/mime/packages" \
    "$PKG_DIR/usr/share/icons/hicolor/scalable/mimetypes"

  cp icon.svg "$PKG_DIR/usr/share/icons/hicolor/scalable/mimetypes/application-x-cadelinx.svg"

  cat <<'MIME' > "$PKG_DIR/usr/share/mime/packages/cade-linx.xml"
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-cadelinx">
    <comment>Esquema de CADe Linx</comment>
    <glob pattern="*.cade"/>
    <icon name="application-x-cadelinx"/>
  </mime-type>
</mime-info>
MIME

  echo "MimeType=application/x-cadelinx;" >> "$PKG_DIR/usr/share/applications/${DESKTOP_NAME}.desktop"
fi

INSTALLED_SIZE=$(du -sk "$PKG_DIR/usr" | cut -f1)

# Metadatos del paquete Debian
cat <<CONTROL > "$PKG_DIR/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: electronics
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.10), python3-pyqt6, python3-pyqt6.qtsvg, xdg-utils, shared-mime-info, desktop-file-utils
Installed-Size: ${INSTALLED_SIZE}
Maintainer: Aleixandre Berlanga <alexdsoft@users.noreply.github.com>
Description: Simulador de Automatismos Eléctricos${DESC_SUFFIX}
 CADe Linx es un simulador libre de esquemas y automatismos eléctricos
 desarrollado en Python y PyQt6, con soporte para simulación en tiempo real,
 exportación a PDF y apertura directa de proyectos .cade.
CONTROL

# Scripts post-instalación y desinstalación
cat <<'POSTINST' > "$PKG_DIR/DEBIAN/postinst"
#!/bin/sh
set -e
update-mime-database /usr/share/mime >/dev/null 2>&1 || true
update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
exit 0
POSTINST

cat <<'POSTRM' > "$PKG_DIR/DEBIAN/postrm"
#!/bin/sh
set -e
update-mime-database /usr/share/mime >/dev/null 2>&1 || true
update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
exit 0
POSTRM

chmod 0755 "$PKG_DIR/DEBIAN" "$PKG_DIR/DEBIAN/postinst" "$PKG_DIR/DEBIAN/postrm"

mkdir -p dist
dpkg-deb --build --root-owner-group "$PKG_DIR" "dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
echo "Paquete generado (${MODE}) en: dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
