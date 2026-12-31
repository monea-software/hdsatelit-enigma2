W=/d/Programare/hdsatelit-image-pub2112a-pc; T=/d/Programare/hdsatelit-unelte-pub2112a-pc; B=/d/Programare/tools/win-build/pcp1312a; D=/d/Programare/tools/win-build/pcp1312a/dist; U=/ucrt64
# WIN1112C: asezarea cu versiuni/ (actualizarea singura, „Versiunile programului”, intoarcerea la precedent): codul programului in versiuni/<v>/, datele omului in radacina/
VER=${VERSIUNE:-0.8.2}
mkdir -p "$D/versiuni/$VER"
for x in bin python lib libexec licente tuner; do [ -e "$D/$x" ] && mv "$D/$x" "$D/versiuni/$VER/$x"; done
mv "$D/radacina/usr" "$D/versiuni/$VER/usr"
python \
  "$T/unelte/win/metadata_constructie.py" "$(cygpath -w "$W")" \
  "$(cygpath -w "$D/versiuni/$VER/usr/share/hdsatelit/windows-build.json")" --versiune "$VER" || exit 1
echo "$VER" > "$D/versiuni/curent.txt"
echo "asezare: versiuni/$VER + radacina (setari)"
# WIN1112H: THIRD-PARTY.txt in dosarul programului: bibliotecile terte din pachet, cu licentele lor (versiuni/<v>/licente/)
{
echo "HD Satelit Windows: software liber sub GNU GPL v2 (text: versiuni/$VER/licente/GPLv2-HD-Satelit.txt)."
echo "Sursa: https://github.com/monea-software/hdsatelit-enigma2"
echo
echo "Third-party libraries and their licences (the licence texts are in versiuni/$VER/licente/<package>/):"
sed 's/^mingw-w64-ucrt-x86_64-/  - /' "$D/versiuni/$VER/licente/.pachete"
echo "  - busybox-w32 (GPLv2; https://frippery.org/busybox/)"
echo "  - libdvbcsa 1.2.0 (GPL-2.0-or-later; licente/libdvbcsa/)"
[ -f "$D/HDSatelitEditor.exe" ] && echo "  - HD Satelit Editor (HDSatelitEditor.exe; GPL-2.0-or-later, binary with static Qt 6 under GPL-3.0; licente/hdsatelit-editor/; source: https://github.com/dragonlexus/hdsatelit-editor-sursa (tag v0.1.0))"
} > "$D/THIRD-PARTY.txt"

# The PC package manager shares Extensii with the receiver and web interface.
bash "$T/unelte/win/instaleaza_pluginuri.sh" "$W" "$D" "$VER" || exit 1

# A frozen local feed makes the same verified Windows plugins available before publication.
if [ -n "${HDS_WIN_FEED:-}" ]; then
  mkdir -p "$D/versiuni/$VER/usr/share/hds-windows-feed"
  cp -a "$HDS_WIN_FEED/." "$D/versiuni/$VER/usr/share/hds-windows-feed/" || exit 1
fi
# All image languages are local, removable IPK packages, including before publication.
mkdir -p "$D/versiuni/$VER/usr/share/fonts" "$D/licente"
cp "$T/unelte/win/resurse/fonturi/unifont-16.0.04.otf" \
  "$D/versiuni/$VER/usr/share/fonts/fallback.font" || exit 1
cp "$T/unelte/win/resurse/fonturi/COPYING" "$D/licente/GNU-Unifont-COPYING.txt" || exit 1
python \
  "$T/unelte/win/limbi_feed_windows.py" --image "$(cygpath -w "$W")" \
  --feed "$(cygpath -w "$D/versiuni/$VER/usr/share/hds-windows-feed")" \
  --msgfmt "$(cygpath -w /ucrt64/bin/msgfmt.exe)" --versiune "$VER" || exit 1

# Refresh a hardlink mirror even when an installer keeps the same product version.
PAYLOAD="$D/versiuni/$VER/usr"
(cd "$PAYLOAD" && find . -type f ! -name '.hds-constructie' -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1) > "$PAYLOAD/.hds-constructie"
