#!/bin/bash
# HSE1312A: pune HD Satelit Editor (programul nostru de liste de canale, C++/Qt 6) in HD Satelit Linux.
# Despacheteaza AppImage-ul editorului (construit de CI-ul depozitului hdsatelit-editor) in <pachet>/editor, face comanda
# <pachet>/bin/hdsatelit-editor si intrarea de meniu <pachet>/hdsatelit-editor.desktop (fa_deb.sh le pune in /usr).
# Folosire: bash adauga_editor.sh <dosarul pachetului: .../opt/hdsatelit> [HDSatelitEditor-*-x86_64.AppImage]
#   (implicit HDS_EDITOR_APPIMAGE). Lipsa AppImage-ului = avertisment, pachetul iese fara editor.
set -eu
A=${1:?dosarul pachetului (.../opt/hdsatelit)}
AI=${2:-${HDS_EDITOR_APPIMAGE:-}}
if [ -z "$AI" ] || [ ! -f "$AI" ]; then echo "AVERTISMENT: HD Satelit Editor lipseste (HDS_EDITOR_APPIMAGE); pachetul iese fara el"; exit 0; fi
T=$(mktemp -d)
cp "$AI" "$T/e.AppImage"; chmod +x "$T/e.AppImage"
# --appimage-extract nu ruleaza programul: numai despacheteaza squashfs-ul (merge si fara FUSE)
(cd "$T" && ./e.AppImage --appimage-extract > /dev/null)
rm -rf "$A/editor"; mv "$T/squashfs-root" "$A/editor"; rm -rf "$T"
# PCP1312A 15.12: --appimage-extract lasa unele dosare 700 (editor/usr/bin): dupa instalarea ca root, omul nu putea porni editorul
chmod -R a+rX "$A/editor"
mkdir -p "$A/bin"
cat > "$A/bin/hdsatelit-editor" <<'EOT'
#!/bin/sh
# HD Satelit Editor (liste de canale Enigma2), inclus in HD Satelit Linux
D=$(dirname "$(readlink -f "$0")")/../editor
export APPDIR="$D"
exec "$D/AppRun" "$@"
EOT
chmod +x "$A/bin/hdsatelit-editor"
cat > "$A/hdsatelit-editor.desktop" <<'EOT'
[Desktop Entry]
Type=Application
Name=HD Satelit Editor
Comment=Editorul listelor de canale pentru receptoare Enigma2
Exec=hdsatelit-editor %F
Icon=hdsatelit
Terminal=false
Categories=AudioVideo;TV;Utility;
EOT
mkdir -p "$A/licente/hdsatelit-editor"
S=${HDS_EDITOR_SURSA:-$HDS_RADACINA/hdsatelit-editor}
for f in LICENSE COPYING COPYING.GPL3; do cp "$S/$f" "$A/licente/hdsatelit-editor/" 2>/dev/null || true; done
echo "HD Satelit Editor: GPL-2.0-or-later (binarul legat cu Qt 6: GPL-3.0). Sursa: https://github.com/dragonlexus/hdsatelit-editor-sursa (tag v0.1.0)" > "$A/licente/hdsatelit-editor/SURSA.txt"
ls "$A/licente/hdsatelit-editor/LICENSE" > /dev/null 2>&1 || echo "AVERTISMENT: licenta editorului lipseste (HDS_EDITOR_SURSA)"
echo "HD Satelit Editor: $(basename "$AI") $(sha256sum "$AI" | cut -d' ' -f1) -> $A/editor"
