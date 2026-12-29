#!/bin/bash
# Export curat al skinului HDSatelit pentru build-ul 0.5.0 (dupa modelul lui exporta-skin-040.sh; aceleasi verificari).
# 0.2.9: exportul trebuie sa aiba ecranele noi ale loturilor 0.2.9 in skin.xml (HdsTeletext, HdsMarimeText,
# HdsMarginiEcran, HdsFontInterfata, HdsFonturi, HdsInformatiiTabel, HdsCalitateImagine) si pluginul HdsSkinSetari cu
# grila culorilor (grila.py, ecrane_culoare.py, lotul ecrane-vechi-2); altfel se opreste inainte de md5.txt.
# 0.3.0: si culoarea fixa hdsRadioBack (lotul marunte-030, fundalul ecranului radio) in blocul <colors> din skin.xml
# si in paleta.py a pluginului HdsSkinSetari (la alegerea unei palete, paleta rescrie <colors>: fara rolul ei, ecranul
# radio ar pierde fundalul); altfel se opreste inainte de md5.txt.
# Ia receptor/skin/src/usr din hdsatelit-unelte la o comitere FIXATA (git archive), nu din checkout-ul de lucru
# (acolo pot sta schimbari necomise ale altor sesiuni). Iesirea: ~/hds/skin-050/<sha-intreg>/usr, plus SHA.txt si
# md5.txt langa ea. oe-050.sh monteaza acest usr/ doar-citire ca /hds/skin si verifica md5.txt inainte de pornire;
# pregateste-imagine-050.sh compara skinul din rootfs cu md5.txt.
# core.autocrlf=false: git-ul de Windows are autocrlf=true, iar un export cu el ar pune CRLF in fisierele skinului.
# Folosire (in WSL): bash exporta-skin-050.sh <sha-hdsatelit-unelte>
set -eu
R=$HDS_RADACINA/hdsatelit-unelte
P=receptor/skin/src/usr
[ $# -eq 1 ] || { echo "folosire: $0 <sha-hdsatelit-unelte>"; exit 2; }
G=(git -c core.autocrlf=false -c safe.directory="$R" -C "$R")
SHA=$("${G[@]}" rev-parse --verify --quiet "$1^{commit}") || { echo "OPRIT: comiterea $1 nu exista in $R"; exit 1; }
D=$HOME/hds/skin-050/$SHA

if [ -e "$D" ]; then
  echo "exportul exista deja: $D; il verific"
  ( cd "$D" && md5sum -c --quiet md5.txt ) && echo "md5 bun, nimic de facut" && exit 0
  echo "OPRIT: $D exista, dar nu se potriveste cu md5.txt; nu scriu peste el"; exit 1
fi

N=$("${G[@]}" ls-tree -r --name-only "$SHA" -- "$P" | wc -l)
[ "$N" -gt 0 ] || { echo "OPRIT: $P nu exista la $SHA"; exit 1; }

T=$D.partial
rm -rf "$T"; mkdir -p "$T"
"${G[@]}" archive --format=tar "$SHA" -- "$P" | tar -x -C "$T" --strip-components=3
F=$(find "$T/usr" -type f | wc -l)
L=$(find "$T/usr" -type l | wc -l)
if [ $((F + L)) -ne "$N" ]; then echo "OPRIT: in git sunt $N intrari, in export $F fisiere + $L legaturi"; rm -rf "$T"; exit 1; fi
CR=$(grep -rlI $'\r' "$T/usr" | wc -l || true)
OS=$(find "$T/usr" -iname '*oscam*' | wc -l)
[ "$OS" -eq 0 ] || { echo "OPRIT: fisiere oscam in skin"; rm -rf "$T"; exit 1; }
# 0.2.9: pluginul HdsSkinSetari cu grila culorilor si ecranele noi din skinul canonic (comise inaintea exportului)
for f in lib/enigma2/python/Plugins/Extensions/HdsSkinSetari/grila.py lib/enigma2/python/Plugins/Extensions/HdsSkinSetari/ecrane_culoare.py; do
  [ -s "$T/usr/$f" ] || { echo "OPRIT: lipseste usr/$f din export (grila culorilor, 0.2.9)"; rm -rf "$T"; exit 1; }
done
for e in HdsTeletext HdsMarimeText HdsMarginiEcran HdsFontInterfata HdsFonturi HdsInformatiiTabel HdsCalitateImagine; do
  grep -q "<screen name=\"$e\"" "$T/usr/share/enigma2/HDSatelit/skin.xml" \
    || { echo "OPRIT: skin.xml din export fara ecranul $e (0.2.9)"; rm -rf "$T"; exit 1; }
done
echo "0.2.9: grila.py, ecrane_culoare.py si cele 7 ecrane noi in export"
# 0.3.0: culoarea fixa hdsRadioBack (marunte-030) in <colors> din skin.xml si rolul ei in paleta.py (comise impreuna)
SX=$T/usr/share/enigma2/HDSatelit/skin.xml
PL=$T/usr/lib/enigma2/python/Plugins/Extensions/HdsSkinSetari/paleta.py
sed -n '/<colors>/,/<\/colors>/p' "$SX" | grep -q '<color name="hdsRadioBack"' \
  || { echo "OPRIT: skin.xml din export fara culoarea hdsRadioBack in <colors> (0.3.0)"; rm -rf "$T"; exit 1; }
grep -q '"hdsRadioBack"' "$PL" \
  || { echo "OPRIT: paleta.py din export fara rolul hdsRadioBack (0.3.0)"; rm -rf "$T"; exit 1; }
echo "0.3.0: hdsRadioBack in <colors> din skin.xml si in paleta.py"
( cd "$T" && find usr -type f -print0 | sort -z | xargs -0 md5sum > md5.txt )
{
  echo "sursa: hdsatelit-unelte, $P"
  echo "comiterea: $SHA"
  echo "data comiterii: $("${G[@]}" show -s --format=%ci "$SHA")"
  echo "exportat: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "intrari: $N ($F fisiere, $L legaturi); fisiere text cu CR: $CR"
} > "$T/SHA.txt"
mv "$T" "$D"
cat "$D/SHA.txt"
echo "gata: $D/usr"
