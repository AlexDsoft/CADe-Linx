#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-1.0.0}"
PKG_NAME="cade-linx"
ARCH="all"
BUILD_DIR="$(mktemp -d)"
PKG_DIR="${BUILD_DIR}/${PKG_NAME}_${VERSION}_${ARCH}"

trap 'rm -rf "$BUILD_DIR"' EXIT

mkdir -p \
  "$PKG_DIR/DEBIAN" \
  "$PKG_DIR/usr/bin" \
  "$PKG_DIR/usr/share/cade-linx" \
  "$PKG_DIR/usr/share/applications" \
  "$PKG_DIR/usr/share/mime/packages" \
  "$PKG_DIR/usr/share/icons/hicolor/scalable/apps" \
  "$PKG_DIR/usr/share/icons/hicolor/scalable/mimetypes"

# Copiar código fuente y recursos de la aplicación
cp main.py icon.svg cadelinx.svg LICENSE README.md requirements.txt "$PKG_DIR/usr/share/cade-linx/"
for dir in canvas components engine ui; do
  cp -r "$dir" "$PKG_DIR/usr/share/cade-linx/"
done
find "$PKG_DIR/usr/share/cade-linx" -type d -name "__pycache__" -exec rm -rf {} +

# Ejecutable en /usr/bin
cat <<'BIN' > "$PKG_DIR/usr/bin/cade-linx"
#!/bin/sh
exec python3 /usr/share/cade-linx/main.py "$@"
BIN
chmod 0755 "$PKG_DIR/usr/bin/cade-linx"

# Iconos de aplicación y de archivos .cade
cp icon.svg "$PKG_DIR/usr/share/icons/hicolor/scalable/apps/cade-linx.svg"
cp icon.svg "$PKG_DIR/usr/share/icons/hicolor/scalable/mimetypes/application-x-cadelinx.svg"

# Registro MIME para archivos .cade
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

# Lanzador del menú de aplicaciones
cat <<'DESKTOP' > "$PKG_DIR/usr/share/applications/cade-linx.desktop"
[Desktop Entry]
Type=Application
Name=CADe Linx
Comment=Simulador de Automatismos Eléctricos
Exec=cade-linx %f
Icon=cade-linx
Terminal=false
MimeType=application/x-cadelinx;
Categories=Education;Engineering;Electronics;
DESKTOP

INSTALLED_SIZE=$(du -sk "$PKG_DIR/usr" | cut -f1)

# Metadatos del paquete Debian
cat <<CONTROL > "$PKG_DIR/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: electronics
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.8), python3-pyqt6, python3-pyqt6.qtsvg, xdg-utils, shared-mime-info, desktop-file-utils
Installed-Size: ${INSTALLED_SIZE}
Maintainer: Aleixandre Berlanga <alexdsoft@users.noreply.github.com>
Description: Simulador de Automatismos Eléctricos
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
echo "Paquete generado en: dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
