#!/bin/bash
# Verificarile de dupa constructia 0.2.5, pe pachetele din deploy (numai citire in hds025), dupa verifica-pachete-024.sh:
#   - jurnalul configure al lui enigma2-hdsatelit: boxtype u57 ... yes;
#   - pachetul enigma2-hdsatelit 0.2.5 pe masina u57, cu comiterea imaginii (primele 10 semne, din SURSA-025.txt);
#     strings pe usr/bin/enigma2 din pachet ([hdsdemux] 3, not fully sent 1, PES header 1, hds-poza-radio-pts >= 1,
#     egalizatorul HdsEgalizator >= 1, sursa http locala [eHdsFluxHttp] >= 1, noua in 0.2.0, alegerea fluxului multistream
#     „multistream %s, DVB API” >= 1, noua in 0.2.1, citirea din nou a demuxului unei inregistrari „reading again”
#     >= 1, noua in 0.2.3); etc/image-version = version=0025 urmat de 12 cifre (16, cum
#     le scrie Makefile.am-ul imaginii si cum le cer cititorii versiunii din imagine);
#   - pachetul Hds (DAB+ si DVB-T2) in enigma2-hdsatelit: Hds/DabT2/t2/bin/t2mi_decap (ELF ARM, executabil), fara sursa .c;
#     fara Plugins/SystemPlugins/HdsComun, HdsDab, HdsT2mi; niciun pachet ipk al lor in deploy-ul hds025;
#     .debug-ul lui t2mi_decap in enigma2-hdsatelit-dbg (FILES dbg din reteta);
#   - pachetul separat al pluginului de descarcare a subtitrarilor: exista, are fisierele pluginului, iar pachetul
#     enigma2-hdsatelit nu le are; nu e in manifestul imaginii;
#   - manifestul: hdsatelit-ssh, hdsatelit-nume-local, avahi-utils, bootlogo 0.5.0, modelele OCR numai cele 8 (+ lista),
#     paznicul hdsatelit-watchdog 0.1.0-r4 (0.2.3: nivelul 5, decodorul fara memorie, si semnul opririi; 0.2.5:
#     stivele nucleului inainte de repornirea dura si pragul lung cat ruleaza scanarea detaliata de noapte);
#     fara navigator (hds-navigator, wpewebkit, libwpe, libepoxy, woff2), fara decodor AAC nou (faad, fdk-aac,
#     gstreamer1.0-libav, libav*/ffmpeg), fara telnet/inetd, fara oscam;
#   - avertismentele din jurnalele celor trei pasi; randul pazei ssh din log.do_rootfs si al marcajului de model.
# Rulare (WSL): bash verifica-pachete-025.sh   (jurnalele constructiei: HDS_JURNALE, implicit langa imagine)
T=$HOME/oe/build-enviroment/builds/hds025/u57/tmp
IPK=$T/deploy/ipk
J=${HDS_JURNALE:-$HDS_RADACINA/copii-receptor-161/imagine-025/jurnale}
SI=$(sed -n 's/^hdsatelit-image (SRCREV, ramura [^)]*): \([0-9a-f]\{40\}\)$/\1/p' "$HOME/oe/build-enviroment/meta-local-025/SURSA-025.txt" 2>/dev/null)
C10=${SI:0:10}
L=/tmp/verifica-pachete-025.$$
rm -rf "$L"; mkdir -p "$L"
n=0; nep() { n=$((n + 1)); echo "   NEPOTRIVIRE: $*"; }
[ -n "$C10" ] || nep "nu pot citi comiterea imaginii din meta-local-025/SURSA-025.txt"
echo "=== comiterea imaginii (SURSA-025.txt): ${SI:-?}"
echo "=== jurnalul configure"
C=$(ls "$T"/work/u57-oe-linux-gnueabi/enigma2-hdsatelit/*/temp/log.do_configure 2>/dev/null)
echo "   $C"
grep 'checking whether boxtype' $C | sed 's/^/   /'
grep -q 'checking whether boxtype u57 uses the HiSilicon still picture path\.\.\. yes' $C || nep "configure fara boxtype u57 ... yes"
grep -E 'configure: (WARNING|error)' $C | sed 's/^/   configure: /'
echo "=== pachetele enigma2-hdsatelit din deploy"
ls "$IPK"/*/enigma2-hdsatelit_* "$IPK"/*/enigma2-hdsatelit-dbg_* "$IPK"/*/enigma2-plugin-extensions-hdssubtitledownloader_* 2>/dev/null | sed "s#^$IPK/#   #"
E=$(ls "$IPK"/u57/enigma2-hdsatelit_0.2.5+git0+$C10-*_u57.ipk 2>/dev/null | head -1)
[ -n "$E" ] || nep "lipseste enigma2-hdsatelit_0.2.5+git0+$C10-*_u57.ipk"
alt=$(ls "$IPK"/cortexa15hf-neon-vfpv4/enigma2-hdsatelit_* 2>/dev/null | wc -l)
echo "   enigma2-hdsatelit pe arhitectura procesorului (trebuie 0 in hds025): $alt"
[ "$alt" = 0 ] || nep "enigma2-hdsatelit si pe cortexa15hf in deploy-ul hds025"
P=$(ls "$IPK"/u57/enigma2-plugin-extensions-hdssubtitledownloader_0.2.5+git0+$C10-*_u57.ipk 2>/dev/null | head -1)
[ -n "$P" ] || nep "lipseste pachetul separat enigma2-plugin-extensions-hdssubtitledownloader 0.2.5 (u57)"
D=$(ls "$IPK"/u57/enigma2-hdsatelit-dbg_0.2.5+git0+$C10-*_u57.ipk 2>/dev/null | head -1)
vechi=$(find "$IPK" \( -iname '*hdscomun*' -o -iname '*hdsdab*' -o -iname '*hdst2mi*' \) 2>/dev/null | sed "s#^$IPK/##" | tr '\n' ' ')
echo "   pachete ale pluginurilor vechi HdsComun/HdsDab/HdsT2mi in deploy (trebuie niciunul): ${vechi:-niciunul}"
[ -z "$vechi" ] || nep "pachete ale pluginurilor vechi in deploy: $vechi"
desfa() {   # $1 ipk, $2 dosar: control si data
  mkdir -p "$2" && ( cd "$2" && ar x "$1" ) || return 1
  for f in "$2"/control.tar.* "$2"/data.tar.*; do
    # data.tar.zst: fara zstd in WSL; tarfile din Python 3.14 il citeste singur (r:*)
    d="$2/$(basename "$f" | cut -d. -f1)"; mkdir -p "$d"
    python3 -c "import sys,tarfile; tarfile.open(sys.argv[1]).extractall(sys.argv[2], filter='tar')" "$f" "$d" || return 1
  done
}
if [ -n "$E" ]; then
  desfa "$E" "$L/e2" || nep "nu pot desface $E"
  echo "   control enigma2-hdsatelit:"; grep -E '^(Package|Version|Architecture):' "$L/e2/control/control" | sed 's/^/     /'
  grep -q '^Architecture: u57$' "$L/e2/control/control" || nep "enigma2-hdsatelit nu e Architecture: u57"
  B=$L/e2/data/usr/bin/enigma2
  if [ -f "$B" ]; then
    echo "   strings pe usr/bin/enigma2 din pachet ($(stat -c %s "$B") octeti):"
    strings -a "$B" > "$L/sir.txt"
    for s in '[hdsdemux]' 'not fully sent' 'PES header %s' 'hds-poza-radio-pts' 'HdsEgalizator' '[eHdsFluxHttp]' \
             'multistream %s, DVB API' 'reading again'; do
      k=$(grep -cF -- "$s" "$L/sir.txt"); echo "     $s: $k"
      case "$s" in
        '[hdsdemux]') [ "$k" = 3 ] || nep "[hdsdemux] de $k ori (astept 3)" ;;
        'hds-poza-radio-pts'|'HdsEgalizator'|'[eHdsFluxHttp]'|'multistream %s, DVB API'|'reading again') [ "$k" -ge 1 ] || nep "$s de $k ori (astept >= 1)" ;;
        *) [ "$k" = 1 ] || nep "$s de $k ori (astept 1)" ;;
      esac
    done
  else
    nep "usr/bin/enigma2 lipseste din pachet"
  fi
  ne=$(find "$L/e2/data" -path '*Plugins/Extensions/HdsSubtitleDownloader*' | wc -l)
  echo "   fisiere HdsSubtitleDownloader in enigma2-hdsatelit (trebuie 0): $ne"
  [ "$ne" = 0 ] || nep "enigma2-hdsatelit are si fisierele pluginului de descarcare"
  iv=$(head -1 "$L/e2/data/etc/image-version" 2>/dev/null); echo "   etc/image-version din pachet: $iv"
  printf '%s' "$iv" | grep -Eqx 'version=0025[0-9]{12}' ||
    nep "etc/image-version din pachet nu e version=0025 urmat de 12 cifre (16, ca in Makefile.am): $iv"
  H=$L/e2/data/usr/lib/enigma2/python/Hds
  nh=$(find "$H" -type f 2>/dev/null | wc -l)
  echo "   pachetul Hds in enigma2-hdsatelit: $nh fisiere"
  [ "$nh" -gt 0 ] || nep "enigma2-hdsatelit nu are usr/lib/enigma2/python/Hds"
  X=$H/DabT2/t2/bin/t2mi_decap
  if [ -f "$X" ]; then
    echo "   t2mi_decap: $(readelf -h "$X" | sed -n 's/^ *Machine: *//p'), drepturi $(stat -c %a "$X"), $(stat -c %s "$X") octeti"
    readelf -h "$X" | grep -q 'Machine: *ARM$' || nep "t2mi_decap nu e un ELF pentru ARM"
    [ -x "$X" ] || nep "t2mi_decap nu e executabil"
  else
    nep "lipseste Hds/DabT2/t2/bin/t2mi_decap din pachet"
  fi
  nc=$(find "$H" -name '*.c' 2>/dev/null | wc -l); echo "   surse .c in Hds (trebuie 0): $nc"
  [ "$nc" = 0 ] || nep "surse .c in pachetul Hds"
  nv=$(find "$L/e2/data" \( -path '*Plugins/SystemPlugins/HdsComun*' -o -path '*Plugins/SystemPlugins/HdsDab*' -o -path '*Plugins/SystemPlugins/HdsT2mi*' \) | wc -l)
  echo "   fisiere ale pluginurilor vechi HdsComun/HdsDab/HdsT2mi in enigma2-hdsatelit (trebuie 0): $nv"
  [ "$nv" = 0 ] || nep "enigma2-hdsatelit are inca pluginurile vechi HdsComun/HdsDab/HdsT2mi"
fi
if [ -n "$D" ]; then
  desfa "$D" "$L/dbg" || nep "nu pot desface $D"
  nd=$(find "$L/dbg/data" -path '*Hds/DabT2/t2/bin/.debug/t2mi_decap' | wc -l)
  echo "   enigma2-hdsatelit-dbg: .debug al lui t2mi_decap: $nd"
  [ "$nd" = 1 ] || nep "enigma2-hdsatelit-dbg fara Hds/DabT2/t2/bin/.debug/t2mi_decap"
else
  echo "   enigma2-hdsatelit-dbg 0.2.5 lipseste din deploy (de stiut, nu e in imagine)"
fi
if [ -n "$P" ]; then
  desfa "$P" "$L/pl" || nep "nu pot desface $P"
  echo "   control pluginul de descarcare:"; grep -E '^(Package|Version|Architecture|Depends):' "$L/pl/control/control" | sed 's/^/     /'
  np=$(find "$L/pl/data" -type f | wc -l); echo "   fisiere in pachetul pluginului: $np"
  [ "$np" -ge 13 ] || nep "pachetul pluginului are numai $np fisiere (astept cele 13 din Makefile.am)"
fi
M=$(ls -t "$T"/deploy/images/u57/hdsatelit-0.2.5-viper4kv20-*.manifest 2>/dev/null | head -1)
echo "=== manifestul imaginii: ${M:-LIPSESTE}"
if [ -n "$M" ]; then
  grep -E '^(enigma2-hdsatelit|enigma2-plugin-extensions-hdssubtitledownloader|hdsatelit-ssh|hdsatelit-nume-local|avahi-utils|avahi-daemon|hdsatelit-bootlogo|hdsatelit-watchdog|hds-ocr[^ ]*) ' "$M" | sed 's/^/   /'
  grep -q '^enigma2-plugin-extensions-hdssubtitledownloader ' "$M" && nep "pluginul de descarcare e in manifestul imaginii"
  for p in hdsatelit-ssh hdsatelit-nume-local avahi-utils enigma2-hdsatelit hds-ocr hds-ocr-modele hds-ocr-modele-lista; do
    grep -q "^$p " "$M" || nep "$p lipseste din manifest"
  done
  awk '$1=="enigma2-hdsatelit" {print $2, $3}' "$M" | grep -q "^u57 0\.2\.5+git0+$C10" || nep "enigma2-hdsatelit din manifest nu e u57 0.2.5+git0+$C10"
  awk '$1=="hdsatelit-bootlogo" {print $3}' "$M" | grep -q '^0\.5\.0' || nep "hdsatelit-bootlogo din manifest nu e 0.5.0"
  # paznicul r4 (0.2.5): stivele nucleului (sysrq 'w') in /home/root/logs/hds-blocaj-*.txt inainte de repornirea dura si
  # pragul lung cat ruleaza scanarea detaliata de noapte; de la r3 (0.2.3): nivelul 5 (decodorul fara memorie) si
  # semnul opririi cerute de paznic
  awk '$1=="hdsatelit-watchdog" {print $3}' "$M" | grep -qx '0\.1\.0-r4' || nep "hdsatelit-watchdog din manifest nu e 0.1.0-r4"
  om=$(awk '$1 ~ /^hds-ocr-modele-/ && $1 != "hds-ocr-modele-lista" {sub("hds-ocr-modele-","",$1); print $1}' "$M" | sort | tr '\n' ' ')
  echo "   modelele OCR din manifest: $om"
  [ "$om" = "ces deu fra hun ita pol ron spa " ] || nep "modelele OCR din manifest nu sunt exact cele 8: $om"
  interzise=$(grep -iE '^[^ ]*(hds-navigator|wpewebkit|wpe-|libwpe|libepoxy|woff2|faad|fdk-aac|gstreamer1.0-libav|libav(codec|format|util|filter|device|resample)|ffmpeg|oscam|softcam|telnetd|inetd|hdscomun|hdsdab|hdst2mi)[^ ]* ' "$M" | awk '{print $1}' | tr '\n' ' ')
  echo "   pachete interzise in manifest (navigator, libepoxy, woff2, AAC, libav/ffmpeg, oscam, telnet, inetd, pluginurile vechi): ${interzise:-niciunul}"
  [ -z "$interzise" ] || nep "pachete interzise in manifest: $interzise"
  echo "   pachete in manifest: $(grep -c . "$M")"
  ls -la "$T"/deploy/images/u57/hdsatelit-0.2.5-viper4kv20-* | sed "s#^#   #"
else
  nep "manifestul imaginii 0.2.5 lipseste"
fi
echo "=== avertismentele din jurnalele constructiei"
for f in "$J"/build-1-enigma2.log "$J"/build-2-ocr-fonturi.log "$J"/build-3-imagine.log; do
  [ -f "$f" ] || { echo "   $(basename "$f"): lipseste"; continue; }
  echo "   $(basename "$f"): $(grep -c '^WARNING' "$f") WARNING, $(grep -c '^ERROR' "$f") ERROR"
  grep -E '^(WARNING|ERROR)' "$f" | cut -c1-220 | sed 's/^/     /'
  grep -E '^(WARNING|ERROR).*(QA Issue|do_package_qa)' "$f" | grep -q . && nep "avertisment QA in $(basename "$f")"
done
echo "=== jurnalele imaginii: paza ssh (do_rootfs) si marcajul de model (do_image)"
LR=$(ls -t "$T"/work/*/hdsatelit-image/*/temp/log.do_rootfs 2>/dev/null | head -1)
echo "   ${LR:-LIPSESTE}"
if [ -n "$LR" ] && grep -q 'NOTE: paza ssh: DROPBEAR_EXTRA_ARGS=' "$LR"; then
  grep -o 'paza ssh: .*' "$LR" | tail -n 1 | sed 's/^/   /'
else
  nep "log.do_rootfs fara randul paza ssh"
fi
LI=$(ls -t "$T"/work/*/hdsatelit-image/*/temp/log.do_image_dinobotemmcmultiboot 2>/dev/null | head -1)
if [ -n "$LI" ]; then grep -o 'paza de model: .*' "$LI" | tail -n 1 | cut -c1-200 | sed 's/^/   /'; else echo "   log.do_image_dinobotemmcmultiboot lipseste"; fi
rm -rf "$L"
echo "=== nepotriviri: $n"
[ "$n" = 0 ]
