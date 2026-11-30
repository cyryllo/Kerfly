#!/bin/sh
# Build kerfly_<version>_amd64.deb for Debian, Ubuntu, Mint and the like: the
# same program as the AppImage (its Python and Qt inside, made by
# PyInstaller), installed in /opt/kerfly with the command kerfly, the
# applications menu entry, the icons, the .kerfly file type and the udev rule
# for the K40's USB board (no "Allow USB access" needed).
#
#   packaging/linux/build-deb.sh
#
# Uses build/pyinstaller/dist/Kerfly when build-appimage.sh made it before
# (the release workflow), else runs PyInstaller (PYTHON, default
# .venv/bin/python). Needs dpkg-deb. Build it on Ubuntu 22.04 (the release
# workflow does): the package then runs on Ubuntu 22.04 and newer, Mint 21
# and newer, Debian 12 and newer. Published in https://deb.cyryllo.pl after a
# release (DEVELOPMENT.md).
#
# Copyright (C) 2026 Kerfly contributors
# Licensed under the GNU General Public License v3 or later. See LICENSE.
set -eu
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-.venv/bin/python}"
VERSION="$("$PYTHON" -c 'import kerfly; print(kerfly.__version__)')"
# Debian orders 2.0.0~rc1 before 2.0.0 (a "~" sorts first); 2.0.0rc1 would come after it
DEBVERSION="$(echo "$VERSION" | sed -E 's/^([0-9.]+)([a-z].*)$/\1~\2/')"
APP=build/pyinstaller/dist/Kerfly
if [ ! -x "$APP/Kerfly" ]; then
    "$PYTHON" -m PyInstaller packaging/kerfly.spec --noconfirm --distpath build/pyinstaller/dist \
        --workpath build/pyinstaller/work
fi

PKG="build/deb/kerfly_${DEBVERSION}_amd64"
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/opt" "$PKG/usr/bin" "$PKG/usr/share/applications" "$PKG/usr/lib/udev/rules.d" \
    "$PKG/usr/share/mime/packages" "$PKG/usr/share/doc/kerfly" "$PKG/usr/share/icons/hicolor/scalable/apps"
cp -a "$APP" "$PKG/opt/kerfly"
ln -s ../../opt/kerfly/Kerfly "$PKG/usr/bin/kerfly"
cp packaging/linux/kerfly.desktop "$PKG/usr/share/applications/kerfly.desktop"
cp packaging/linux/kerfly-mime.xml "$PKG/usr/share/mime/packages/kerfly.xml"
cp packaging/linux/99-kerfly-k40.rules "$PKG/usr/lib/udev/rules.d/99-kerfly-k40.rules"
cp kerfly/gui/icons/kerfly.svg "$PKG/usr/share/icons/hicolor/scalable/apps/kerfly.svg"
"$PYTHON" - "$PKG/usr/share/icons/hicolor" <<'PY'
import os, sys
from PIL import Image
icon = Image.open("kerfly/gui/icons/kerfly.png").convert("RGBA")
for size in (16, 24, 32, 48, 64, 128, 256):
    folder = os.path.join(sys.argv[1], "%dx%d" % (size, size), "apps")
    os.makedirs(folder, exist_ok=True)
    icon.resize((size, size), Image.LANCZOS).save(os.path.join(folder, "kerfly.png"))
PY
cat > "$PKG/usr/share/doc/kerfly/copyright" <<EOF
Kerfly $VERSION: control software for K40 and GRBL laser cutters.
https://github.com/cyryllo/Kerfly

Copyright (C) 2026 Kerfly contributors. Based on K40 Whisperer by Scorch
(scorchworks.com). Licensed under the GNU General Public License v3 or later:
/usr/share/common-licenses/GPL-3. The libraries inside /opt/kerfly and their
licences: /opt/kerfly/_internal/licenses and THIRD-PARTY-NOTICES.md in the
source.
EOF

# the udev rule works at once (the laser plugged in later gets it by itself); errors are ignored
# where udev does not run (containers, chroots)
cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ] && command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules >/dev/null 2>&1 || true
    udevadm trigger --subsystem-match=usb --attr-match=idVendor=1a86 >/dev/null 2>&1 || true
fi
exit 0
EOF
cat > "$PKG/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] && command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 0755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"

# the menu, the file types and the icons are taken in by the system's own
# triggers (desktop-file-utils, shared-mime-info, hicolor-icon-theme)
SIZE="$(du -sk "$PKG" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<EOF
Package: kerfly
Version: $DEBVERSION
Architecture: amd64
Maintainer: Cyryl Sochacki <https://github.com/cyryllo/Kerfly/issues>
Installed-Size: $SIZE
Depends: libc6 (>= 2.35), libegl1, libgl1, libfontconfig1, libdbus-1-3, libxkbcommon0, libxkbcommon-x11-0,
 libxcb-cursor0, libusb-1.0-0, libglib2.0-0 | libglib2.0-0t64
Recommends: fonts-dejavu-core | fonts-noto-core
Suggests: inkscape
Section: graphics
Priority: optional
Homepage: https://cyryllo.github.io/Kerfly/
Description: control software for K40 and GRBL laser cutters
 Kerfly drives K40 laser cutters (Lihuiyu board over USB) and lasers with a
 GRBL board: draw a design or open an SVG, DXF, G-code or picture, lay it out
 on the bed (also nested by the parts' outlines), set each layer's speed and
 power and engrave or cut it straight from the window. Generators for boxes,
 living hinges, fills, text on a path and more. A fork of K40 Whisperer.
EOF

mkdir -p dist
OUT="dist/kerfly_${DEBVERSION}_amd64.deb"
dpkg-deb --root-owner-group --build "$PKG" "$OUT"
echo "Written: $OUT"
