#!/bin/bash
# Verificarile de dupa constructia 0.6.0, pe pachetele din deploy (numai citire in hds060), dupa verifica-pachete-050.sh
# (aceleasi verificari ale lui 0.4.0 si 0.5.0; versiunile 0.6.0: enigma2-hdsatelit 0.6.0, paznicul r7, hds-navigator
# 0.7.0-r2 si blocul 0.6.0: pachetele de sistem venite pe .122 prin actualizarile 0.5.3-0.5.9 cu exact versiunile de
# pe .122, glibc neschimbat fata de 0.5.0 (glibc 2.42 la 8a2ca6bb e AMANAT), fara meta-video in imagine). Ce era la 0.5.0:
# (aceleasi verificari, plus blocul 0.5.0: hdsatelit-jurnal, busybox-syslog .hds2, paznicul r6, avahi .hds2, procps .hds1;
# lotul strat-050: hdsatelit-ipv6 0.1.0-r0, odhcp6c .hds1 (poarta IPv6), libdvbcsa din comiterea b84e790a;
# lotul dash-050: gstreamer1.0-plugins-bad-dash cu usr/lib/gstreamer-1.0/libgstdash.so in deploy, iar in manifest el si
# bibliotecile lui libgstadaptivedemux-1.0-0, libgsturidownloader-1.0-0, libgstisoff-1.0-0, langa adaptivedemux2;
# lotul hls-050: gstreamer1.0-plugins-bad-hls cu usr/lib/gstreamer-1.0/libgsthls.so in deploy, iar in manifest el,
# aceleasi doua biblioteci, libcrypto3 si mpegtsdemux):
#   - jurnalul configure al lui enigma2-hdsatelit: boxtype u57 ... yes;
#   - pachetul enigma2-hdsatelit 0.4.0 pe masina u57, cu comiterea imaginii (primele 10 semne, din SURSA-050.txt);
#     strings pe usr/bin/enigma2 din pachet ([hdsdemux] 3, not fully sent 1, PES header 1, hds-poza-radio-pts >= 1,
#     egalizatorul HdsEgalizator >= 1, sursa http locala [eHdsFluxHttp] >= 1, noua in 0.2.0, alegerea fluxului multistream
#     „multistream %s, DVB API” >= 1, noua in 0.2.1, citirea din nou a demuxului unei inregistrari „reading again”
#     >= 1, noua in 0.2.3; jurnalul widgetului de teletext "[eHdsTeletextWidget] pagina %d compusa in %d ms" >= 1,
#     nou in 0.2.9; din 0.3.0 calea cauzei opririlor "/tmp/hds-cadere.motiv" >= 1 si jurnalul semnalului "[bsod] semnalul
#     %d, PC in %s, LR in %s, placa 2D in lucru: %s" >= 1, main/bsod.cpp, si pistele fara decodor in SWIG
#     "iServiceInformation_ENUMS_sPisteNecunoscute" >= 1); etc/image-version = version=0040 urmat de 12 cifre (16, cum
#     le scrie Makefile.am-ul imaginii si cum le cer cititorii versiunii din imagine);
#   - pachetul Hds (DAB+ si DVB-T2) in enigma2-hdsatelit: Hds/DabT2/t2/bin/t2mi_decap (ELF ARM, executabil), fara sursa .c;
#     fara Plugins/SystemPlugins/HdsComun, HdsDab, HdsT2mi; niciun pachet ipk al lor in deploy-ul hds050;
#   - 0.2.9 in enigma2-hdsatelit (FILES:${PN} cu ${datadir}/enigma2 si ${datadir}/fonts): baza de canale de pornire
#     usr/share/enigma2/hds-baza-pornire.jsonl.gz si fonturile interfetei cu licentele lor in usr/share/fonts;
#   - 0.3.0 in enigma2-hdsatelit (fara module noi): usr/bin/enigma2.sh cu cauza opririlor (hds-cadere.motiv si
#     "; cauza:"), enigma.py si Components/HdsEcranNegru cu sPisteNecunoscute, Components/HdsAnalizaFlux cu pistele
#     numite de nucleu, HdsWebControl/plugin cu _REGISTRU_PAGINI si ruta cautare-actualizeaza-sari (.py sau .pyc);
#     in pachetul skinului (hdsatelit-skin) culoarea fixa hdsRadioBack in <colors> din skin.xml si in paleta.py a
#     pluginului HdsSkinSetari; R1 (reparatia teletextului de dupa probele 0.2.9): in usr/bin/enigma2
#     "[eHdsTeletextWidget] pagina %d primita din nou, neschimbata: nu se recompune" >= 1, HdsTeletextCopie cu HD oprit
#     din fabrica, Tools/Directories cu isMount pe calea reala;
#     .debug-ul lui t2mi_decap in enigma2-hdsatelit-dbg (FILES dbg din reteta);
#   - din 0.4.0 (C9) pachetul separat al pluginului de descarcare a subtitrarilor nu mai e in deploy (codul lui e din
#     0.3.2 in Components/HdsSubtitrariInternet); enigma2-hdsatelit nu are Plugins/Extensions/HdsSubtitleDownloader;
#     pluginul nu e in manifestul imaginii;
#   - manifestul: hdsatelit-ssh, hdsatelit-nume-local, avahi-utils, bootlogo 0.5.0, modelele OCR numai cele 8 (+ lista),
#     paznicul hdsatelit-watchdog 0.1.0-r4 (0.2.3: nivelul 5, decodorul fara memorie, si semnul opririi; 0.2.5:
#     stivele nucleului inainte de repornirea dura si pragul lung cat ruleaza scanarea detaliata de noapte);
#     navigatorul web din 0.2.6 (cele 21 de pachete noi fata de 0.2.5, cu hds-navigator 0.6.0 din 0.2.8 (0.5.0 in 0.2.7) si
#     libwpewebkit-2.0-1 2.54.0; niciun alt pachet cu wpe, epoxy, woff2 sau navigator in nume), libfreetype6 (cerut de
#     lansator din 0.2.7), hdsatelit-noduri 0.1.1 (nou in 0.2.7: drepturile nodurilor din /dev; 0.1.1 in 0.2.8, cu regula
#     udev), fara decodor AAC nou (faad, fdk-aac; din 0.4.0 gstreamer1.0-libav si libav* au voie, peste FFmpeg-ul
#     nostru), fara telnet/inetd, fara oscam;
#   - 0.4.0 (lotul imagine-050): niciun ipk libdvdcss*, libaacs*, libbluray* in deploy (A4); libavcodec62 cu "libavcodec
#     license: LGPL version 2.1 or later", nonfree numai ca nume de optiune in sirul de configurare, cu ultima
#     --disable-nonfree, bibliotecile libav*/libsw* fara NEEDED spre libssl, libcrypto, librtmp, libxml2, libbluray,
#     libx264, libx265, libfreetype, libdav1d, libsrt (B2); libdvdread8 fara dvdcss (B5); in manifest hdsatelit-feed,
#     fara ffmpeg, libsoup-2.4, modulul WireGuard din afara nucleului si openresolv;
#   - avertismentele din jurnalele celor trei pasi; randul pazei ssh din log.do_rootfs si al marcajului de model.
# Rulare (WSL): bash verifica-pachete-050.sh   (jurnalele constructiei: HDS_JURNALE, implicit langa imagine)
. "$(cd "$(dirname "$0")" && pwd)/model-060.sh"
# alt model (HDS_MODEL): dosarul hds060<sufix>, stratul meta-local-060<sufix>, imaginea hdsatelit-0.6.0-<model>
T=$HOME/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA/tmp
IPK=$T/deploy/ipk
J=${HDS_JURNALE:-$HDS_RADACINA/copii-receptor-161/imagine-060$HDS_SUF/jurnale}
SI=$(sed -n 's/^hdsatelit-image (SRCREV, ramura [^)]*): \([0-9a-f]\{40\}\)$/\1/p' "$HOME/oe/build-enviroment/meta-local-060$HDS_SUF/SURSA-060.txt" 2>/dev/null)
C10=${SI:0:10}
L=/tmp/verifica-pachete-060.$$
rm -rf "$L"; mkdir -p "$L"
n=0; nep() { n=$((n + 1)); echo "   NEPOTRIVIRE: $*"; }
[ -n "$C10" ] || nep "nu pot citi comiterea imaginii din meta-local-060$HDS_SUF/SURSA-060.txt"
echo "=== comiterea imaginii (SURSA-060.txt): ${SI:-?}"
echo "=== jurnalul configure"
C=$(ls "$T"/work/$HDS_MASINA-oe-linux-gnueabi/enigma2-hdsatelit/*/temp/log.do_configure 2>/dev/null)
echo "   $C"
grep 'checking whether boxtype' $C | sed 's/^/   /'
grep -q "checking whether boxtype $HDS_MASINA uses the HiSilicon still picture path\.\.\. yes" $C || nep "configure fara boxtype $HDS_MASINA ... yes"
grep -E 'configure: (WARNING|error)' $C | sed 's/^/   configure: /'
echo "=== pachetele enigma2-hdsatelit din deploy"
ls "$IPK"/*/enigma2-hdsatelit_* "$IPK"/*/enigma2-hdsatelit-dbg_* "$IPK"/*/enigma2-plugin-extensions-hdssubtitledownloader_* 2>/dev/null | sed "s#^$IPK/#   #"
# versiunea pe model (model-060.sh: HDS_VERSIUNE; 0.6.0 la V20, V30, V40; lotul imagine-060-v10: V10 0.6.6)
E=$(ls "$IPK"/$HDS_MASINA/enigma2-hdsatelit_$HDS_VERSIUNE+git0+$C10-*_$HDS_MASINA.ipk 2>/dev/null | head -1)
[ -n "$E" ] || nep "lipseste enigma2-hdsatelit_$HDS_VERSIUNE+git0+$C10-*_$HDS_MASINA.ipk"
alt=$(ls "$IPK"/cortexa15hf-neon-vfpv4/enigma2-hdsatelit_* 2>/dev/null | wc -l)
echo "   enigma2-hdsatelit pe arhitectura procesorului (trebuie 0 in hds060): $alt"
[ "$alt" = 0 ] || nep "enigma2-hdsatelit si pe cortexa15hf in deploy-ul hds060"
# C9 (0.4.0): pachetul separat al pluginului de descarcare nu se mai face (codul lui e in enigma2-hdsatelit din 0.3.2)
P=$(ls "$IPK"/*/enigma2-plugin-extensions-hdssubtitledownloader_*.ipk 2>/dev/null | head -1)
[ -z "$P" ] || nep "pachetul separat al pluginului de descarcare e inca in deploy: $(basename "$P") (C9)"
D=$(ls "$IPK"/$HDS_MASINA/enigma2-hdsatelit-dbg_$HDS_VERSIUNE+git0+$C10-*_$HDS_MASINA.ipk 2>/dev/null | head -1)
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
  grep -qx "Architecture: $HDS_MASINA" "$L/e2/control/control" || nep "enigma2-hdsatelit nu e Architecture: $HDS_MASINA"
  B=$L/e2/data/usr/bin/enigma2
  if [ -f "$B" ]; then
    echo "   strings pe usr/bin/enigma2 din pachet ($(stat -c %s "$B") octeti):"
    strings -a "$B" > "$L/sir.txt"
    for s in '[hdsdemux]' 'not fully sent' 'PES header %s' 'hds-poza-radio-pts' 'HdsEgalizator' '[eHdsFluxHttp]' \
             'multistream %s, DVB API' 'reading again' '[eHdsTeletextWidget] pagina %d compusa in %d ms' \
             '/tmp/hds-cadere.motiv' '[bsod] semnalul %d, PC in %s, LR in %s, placa 2D in lucru: %s' \
             'iServiceInformation_ENUMS_sPisteNecunoscute' \
             '[eHdsTeletextWidget] pagina %d primita din nou, neschimbata: nu se recompune'; do
      k=$(grep -cF -- "$s" "$L/sir.txt"); echo "     $s: $k"
      case "$s" in
        '[hdsdemux]') [ "$k" = 3 ] || nep "[hdsdemux] de $k ori (astept 3)" ;;
        'hds-poza-radio-pts'|'HdsEgalizator'|'[eHdsFluxHttp]'|'multistream %s, DVB API'|'reading again'|'[eHdsTeletextWidget] pagina %d compusa in %d ms'|'/tmp/hds-cadere.motiv'|\
        '[bsod] semnalul %d, PC in %s, LR in %s, placa 2D in lucru: %s'|'iServiceInformation_ENUMS_sPisteNecunoscute'|\
        '[eHdsTeletextWidget] pagina %d primita din nou, neschimbata: nu se recompune')
          [ "$k" -ge 1 ] || nep "$s de $k ori (astept >= 1)" ;;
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
  # ca in Makefile.am: 0<major><minor><revizie> cu o cifra pe parte (16 cifre in tot), sau cu doua cifre pe fiecare parte
  # cand una are doua (0.6.11 -> 0000611, 19 cifre in tot; lotul versiuni-peste-9)
  if printf '%s' "$HDS_VERSIUNE" | grep -Eqx '[0-9]\.[0-9]\.[0-9]'; then VNR=0$(printf '%s' "$HDS_VERSIUNE" | tr -d .)
  else VNR=0$(printf '%s' "$HDS_VERSIUNE" | awk -F. '{ printf "%02d%02d%02d", $1, $2, $3 }'); fi
  printf '%s' "$iv" | grep -Eqx "version=${VNR}[0-9]{12}" ||
    nep "etc/image-version din pachet nu e version=$VNR urmat de 12 cifre (ca in Makefile.am): $iv"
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
  # 0.2.9: baza de canale de pornire (baza-pornire) si fonturile interfetei cu licentele lor (ecrane-vechi-2), in pachet
  for f in usr/share/enigma2/hds-baza-pornire.jsonl.gz usr/share/fonts/AtkinsonHyperlegible-Regular.ttf \
           usr/share/fonts/AtkinsonHyperlegible-Bold.ttf usr/share/fonts/AtkinsonHyperlegible-OFL.txt \
           usr/share/fonts/Barlow-Regular.ttf usr/share/fonts/Barlow-Bold.ttf usr/share/fonts/BarlowSemiCondensed-Regular.ttf \
           usr/share/fonts/Barlow-OFL.txt usr/share/fonts/PT_Sans-Web-Regular.ttf usr/share/fonts/PT_Sans-Web-Bold.ttf \
           usr/share/fonts/PT_Sans-Narrow-Web-Regular.ttf usr/share/fonts/PT_Sans-OFL.txt; do
    [ -s "$L/e2/data/$f" ] || nep "lipseste $f din enigma2-hdsatelit (0.2.9)"
  done
  echo "   0.2.9: baza de pornire $(stat -c %s "$L/e2/data/usr/share/enigma2/hds-baza-pornire.jsonl.gz" 2>/dev/null || echo LIPSESTE) octeti; fonturile noi in usr/share/fonts: $(ls "$L/e2/data/usr/share/fonts" 2>/dev/null | grep -cE '^(AtkinsonHyperlegible|Barlow|PT_Sans)')"
  # 0.3.0: cauza opririlor in enigma2.sh (marunte-030), pistele fara decodor numite de nucleu in SWIG si in modulele
  # ecranului negru (codecuri-030), registrul paginilor web si ruta de sarit peste satelit (marunte-030); un modul se
  # cauta in .py sau .pyc
  for x in 'usr/bin/enigma2.sh:hds-cadere.motiv' 'usr/bin/enigma2.sh:; cauza:' \
           'usr/lib/enigma2/python/enigma:sPisteNecunoscute' \
           'usr/lib/enigma2/python/Components/HdsEcranNegru:sPisteNecunoscute' \
           'usr/lib/enigma2/python/Components/HdsAnalizaFlux:video_necunoscut_din_nucleu' \
           'usr/lib/enigma2/python/Plugins/Extensions/HdsWebControl/plugin:_REGISTRU_PAGINI' \
           'usr/lib/enigma2/python/Plugins/Extensions/HdsWebControl/plugin:cautare-actualizeaza-sari' \
           'usr/lib/enigma2/python/Components/HdsTeletextCopie:s.hd = ConfigYesNo(default=False)' \
           'usr/lib/enigma2/python/Tools/Directories:os_path.ismount(os_path.realpath(path))'; do
    f=$L/e2/data/${x%%:*}; s=${x#*:}; g=
    for c in "$f" "$f.py" "$f.pyc"; do [ -f "$c" ] && grep -aqF -- "$s" "$c" && g=$c; done
    echo "   0.3.0: ${x%%:*} cu $s: ${g:+DA}${g:-LIPSESTE}"
    [ -n "$g" ] || nep "enigma2-hdsatelit: ${x%%:*} (.py/.pyc) fara $s (0.3.0)"
  done
fi
if [ -n "$D" ]; then
  desfa "$D" "$L/dbg" || nep "nu pot desface $D"
  nd=$(find "$L/dbg/data" -path '*Hds/DabT2/t2/bin/.debug/t2mi_decap' | wc -l)
  echo "   enigma2-hdsatelit-dbg: .debug al lui t2mi_decap: $nd"
  [ "$nd" = 1 ] || nep "enigma2-hdsatelit-dbg fara Hds/DabT2/t2/bin/.debug/t2mi_decap"
else
  echo "   enigma2-hdsatelit-dbg $HDS_VERSIUNE lipseste din deploy (de stiut, nu e in imagine)"
fi
# 0.3.0: pachetul skinului (hdsatelit-skin): culoarea fixa hdsRadioBack in <colors> din skin.xml si in paleta.py
K=$(ls -t "$IPK"/*/hdsatelit-skin_*.ipk 2>/dev/null | head -1)
echo "=== pachetul skinului: ${K:-LIPSESTE}"
if [ -n "$K" ]; then
  desfa "$K" "$L/sk" || nep "nu pot desface $K"
  SX=$L/sk/data/usr/share/enigma2/HDSatelit/skin.xml
  PL=$L/sk/data/usr/lib/enigma2/python/Plugins/Extensions/HdsSkinSetari/paleta.py
  sed -n '/<colors>/,/<\/colors>/p' "$SX" 2>/dev/null | grep -q '<color name="hdsRadioBack"' && a=DA || a=LIPSESTE
  grep -q '"hdsRadioBack"' "$PL" 2>/dev/null && b=DA || b=LIPSESTE
  echo "   0.3.0: hdsRadioBack in <colors> din skin.xml: $a; in paleta.py: $b"
  [ "$a" = DA ] || nep "hdsatelit-skin: skin.xml fara culoarea hdsRadioBack in <colors> (0.3.0)"
  [ "$b" = DA ] || nep "hdsatelit-skin: paleta.py fara rolul hdsRadioBack (0.3.0)"
else
  nep "lipseste pachetul hdsatelit-skin din deploy"
fi
M=$(ls -t "$T"/deploy/images/$HDS_MASINA/hdsatelit-$HDS_VERSIUNE-$HDS_MODEL-*.manifest 2>/dev/null | head -1)
echo "=== manifestul imaginii: ${M:-LIPSESTE}"
# lotul imagine-060-sf8008: un model legat de o actualizare publicata care aduce pachete de sistem (model-060.sh:
# HDS_ACTUALIZARE; 0.6.7: hdsatelit-watchdog 0.1.0-r8, hds-navigator 0.7.0-r3) le are cu versiunea din stare.json-ul ei,
# nu cu cea a lui 0.6.0 de pe .122
VER_WD=0.1.0-r7; VER_NAV=0.7.0-r2
# hdsatelit-jurnal: r0 (0.5.0) sau r1 (revizia r2 pe Octagon); revizia r4: si PR-ul pachetului actualizarii (0.6.11: r2,
# raportul pornirii ratate)
JUR_GLOB='[01]'
if [ -n "${HDS_ACTUALIZARE:-}" ]; then
  STA=${HDS_FEED_060:-$HDS_RADACINA/copii-receptor-161/feed-060}/actualizare-$HDS_ACTUALIZARE/stare.json
  ver_act() { python3 -c 'import json,sys; print(next((p["versiune"] for p in json.load(open(sys.argv[1])).get("pachete") or [] if p.get("nume") == sys.argv[2]), ""))' "$STA" "$1" 2>/dev/null; }
  v=$(ver_act hdsatelit-watchdog); [ -n "$v" ] && VER_WD=$v
  v=$(ver_act hds-navigator); [ -n "$v" ] && VER_NAV=$v
  v=$(ver_act hdsatelit-jurnal); case "$v" in 0.1.0-r[2-9]) JUR_GLOB="[01${v##*-r}]" ;; esac
  echo "   versiunile asteptate (actualizarea $HDS_ACTUALIZARE): hdsatelit-watchdog $VER_WD, hds-navigator $VER_NAV"
fi
if [ -n "$M" ]; then
  grep -E '^(enigma2-hdsatelit|enigma2-plugin-extensions-hdssubtitledownloader|hdsatelit-ssh|hdsatelit-nume-local|avahi-utils|avahi-daemon|hdsatelit-bootlogo|hdsatelit-watchdog|hds-ocr[^ ]*) ' "$M" | sed 's/^/   /'
  grep -q '^enigma2-plugin-extensions-hdssubtitledownloader ' "$M" && nep "pluginul de descarcare e in manifestul imaginii"
  for p in hdsatelit-ssh hdsatelit-nume-local avahi-utils enigma2-hdsatelit hds-ocr hds-ocr-modele hds-ocr-modele-lista; do
    grep -q "^$p " "$M" || nep "$p lipseste din manifest"
  done
  awk '$1=="enigma2-hdsatelit" {print $2, $3}' "$M" | grep -qF "$HDS_MASINA $HDS_VERSIUNE+git0+$C10" || nep "enigma2-hdsatelit din manifest nu e $HDS_MASINA $HDS_VERSIUNE+git0+$C10"
  awk '$1=="hdsatelit-bootlogo" {print $3}' "$M" | grep -q '^0\.5\.0' || nep "hdsatelit-bootlogo din manifest nu e 0.5.0"
  # paznicul r4 (0.2.5): stivele nucleului (sysrq 'w') in /home/root/logs/hds-blocaj-*.txt inainte de repornirea dura si
  # pragul lung cat ruleaza scanarea detaliata de noapte; de la r3 (0.2.3): nivelul 5 (decodorul fara memorie) si
  # semnul opririi cerute de paznic
  # r5 (0.5.0): maparea esuata a lui showiframe; r6 (lotul cod-0425): firul de redare care se trezeste
  # r7 (0.6.0, lotul memorie-0509, pe .122 din 0.5.9): memoria pozelor dupa standby
  awk -v v="$VER_WD" '$1=="hdsatelit-watchdog" && $3==v {g=1} END {exit !g}' "$M" || nep "hdsatelit-watchdog din manifest nu e $VER_WD (0.1.0-r7: ca pe .122, din 0.5.9)"
  # lotul strat-050: IPv6 oprit din fabrica (hdsatelit-ipv6 si poarta lui odhcp6c, PR .hds1) si libdvbcsa (redenumit
  # dupa biblioteca: libdvbcsa1), cu sursa fixata la b84e790a
  echo "   strat-050: $(grep -E '^(hdsatelit-ipv6|odhcp6c|libdvbcsa[0-9]*) ' "$M" | tr '\n' ';')"
  awk '$1=="hdsatelit-ipv6" {print $2, $3}' "$M" | grep -qx 'all 0\.1\.0-r0' || nep "hdsatelit-ipv6 din manifest nu e all 0.1.0-r0 (IPv6 oprit din fabrica)"
  awk '$1=="odhcp6c" {print $3}' "$M" | grep -q '\.hds1$' || nep "odhcp6c din manifest nu e .hds1 (poarta semnului /etc/hds-ipv6-pornit)"
  awk '$1 ~ /^libdvbcsa[0-9]*$/ {print $3}' "$M" | grep -q '+b84e790a' || nep "libdvbcsa din manifest lipseste sau nu e din comiterea b84e790a"
  om=$(awk '$1 ~ /^hds-ocr-modele-/ && $1 != "hds-ocr-modele-lista" {sub("hds-ocr-modele-","",$1); print $1}' "$M" | sort | tr '\n' ' ')
  echo "   modelele OCR din manifest: $om"
  [ "$om" = "ces deu fra hun ita pol ron spa " ] || nep "modelele OCR din manifest nu sunt exact cele 8: $om"
  # din 0.4.0 gstreamer1.0-libav si bibliotecile libav* au voie (FFmpeg-ul nostru); programul ffmpeg nu (blocul 0.4.0)
  interzise=$(grep -iE '^[^ ]*(faad|fdk-aac|oscam|softcam|telnetd|inetd|hdscomun|hdsdab|hdst2mi)[^ ]* ' "$M" | awk '{print $1}' | tr '\n' ' ')
  echo "   pachete interzise in manifest (AAC, oscam, telnet, inetd, pluginurile vechi): ${interzise:-niciunul}"
  [ -z "$interzise" ] || nep "pachete interzise in manifest: $interzise"
  # navigatorul web (0.2.6, etapele N1 si H2): cele 21 de pachete noi fata de 0.2.5 (numele din pkgdata, lotul n1-n2),
  # hds-navigator 0.6.0 (0.2.8: h4-h6; 0.5.0 in 0.2.7 cu navigator-3 si H3; utilizatorul hdsnav) si WPE 2.54.0; nimic
  # altceva cu wpe, epoxy,
  # woff2 sau navigator in nume
  NAV="hds-navigator libwpewebkit-2.0-1 libicudata77 libicuuc77 libicui18n77 libepoxy0 woff2 brotli libsoup libwebp libxkbcommon0 libx11-compose-data libxslt libnghttp2-14 libgcrypt libgpg-error libharfbuzz-icu0 ttf-dejavu-sans ttf-dejavu-serif ttf-dejavu-common fontconfig-utils"
  lipsa_nav=; for p in $NAV; do grep -q "^$p " "$M" || lipsa_nav="$lipsa_nav $p"; done
  echo "   navigatorul web: $(echo $NAV | wc -w) pachete cerute, lipsa:${lipsa_nav:- niciunul}"
  [ -z "$lipsa_nav" ] || nep "pachetele navigatorului lipsesc din manifest:$lipsa_nav"
  # 0.4.0: 0.6.0 sau 0.7.0 (B7, daca lotul intra pana la constructie)
  # 0.6.0: 0.7.0-r2 (lotul hbbtv-20 si ard-0507, pe .122 din 0.5.4)
  awk -v v="$VER_NAV" '$1=="hds-navigator" && $3==v {g=1} END {exit !g}' "$M" || nep "hds-navigator din manifest nu e $VER_NAV (0.7.0-r2: ca pe .122)"
  awk '$1=="libwpewebkit-2.0-1" {print $3}' "$M" | grep -q '^2\.54\.0' || nep "libwpewebkit-2.0-1 din manifest nu e 2.54.0"
  alte_nav=$(grep -iE '^[^ ]*(wpe|epoxy|woff2|navigator)[^ ]* ' "$M" | awk '{print $1}' | grep -vxE 'hds-navigator|libwpewebkit-2\.0-1|libepoxy0|woff2' | tr '\n' ' ')
  [ -z "$alte_nav" ] || nep "pachete neasteptate ale navigatorului in manifest: $alte_nav"
  # 0.2.7: libfreetype6 (lansatorul deseneaza textele de ajutor cu FreeType, navigator-3; era deja in imagine, al lui
  # enigma2) si pachetul nou hdsatelit-noduri (allarch, lotul hbbtv-receptor-027); 0.2.8: hdsatelit-noduri 0.1.1 (regula
  # udev pentru /dev/mali, marunte-028); forma randului din manifest dovedita la 0.2.7: "hdsatelit-noduri all 0.1.0-r0"
  echo "   0.2.8: $(grep -E '^(hds-navigator|hdsatelit-noduri|libfreetype6) ' "$M" | tr '\n' ';')"
  grep -q '^libfreetype6 ' "$M" || nep "libfreetype6 lipseste din manifest (lansatorul il cere)"
  awk '$1=="hdsatelit-noduri" {print $2, $3}' "$M" | grep -q '^all 0\.1\.1' || nep "hdsatelit-noduri din manifest nu e all 0.1.1"
  echo "   pachete in manifest: $(grep -c . "$M")"
  ls -la "$T"/deploy/images/$HDS_MASINA/hdsatelit-$HDS_VERSIUNE-$HDS_MODEL-* | sed "s#^#   #"
else
  nep "manifestul imaginii 0.6.0 lipseste"
fi
# ---- 0.4.0 (lotul imagine-050; inventar.md A2, A4, A5, B2, B5, C2, C9). Constantele de mai jos se schimba usor, dupa
# ce le confirma coordonatorul.
# A4: bibliotecile de decriptare a discurilor nu se construiesc deloc (SKIP_RECIPE in hdsatelit.conf): niciun ipk al lor
INTERZISE_040_IPK='libdvdcss|libaacs|libbluray'
# B2: FFmpeg-ul imaginii, din COD1 (27.11.2026) cel al OE-A intreg (GPLv3, OpenSSL 3, fara nonfree): pachetul lui
# libavcodec si licenta scrisa in el
AVCODEC_040=libavcodec62
LICENTA_040='libavcodec license: '
# bibliotecile pe care nu are voie sa le ceara nicio biblioteca libav*/libsw* (NEEDED), dupa numele de dinaintea lui .so
# din COD1 numai libbluray ramane interzis (SKIP_RECIPE in hdsatelit.conf); restul le are si OE-A
NEEDED_INTERZISE_040='libbluray'
# B5: libdvdread fara incarcarea bibliotecii de decriptare (peticul din recipes-local/libdvdread)
DVDREAD_040=libdvdread8
# in manifest: cerute (feedul public, A2) si interzise (programul ffmpeg ramane numai in deploy, libsoup 2.4 scos, modulul
# WireGuard din afara nucleului si openresolv; pluginul de descarcare e cerut lipsa mai sus); manifestul are numele
# adevarat al pachetului, deci modulul si cu versiunea nucleului (kernel-module-wireguard-4.4.35)
MANIFEST_CERUTE_040='hdsatelit-feed'
MANIFEST_INTERZISE_040='ffmpeg libsoup-2.4 kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module openresolv'
# lotul imagine-060-v10: nucleul primului Viper 4K (linux-amiko, masina viper4k) nu are WireGuard inauntru, deci acolo
# modulul din afara nucleului e CERUT (BAD_RECOMMENDATIONS:remove:viper4k in reteta imaginii), nu interzis.
# Lotul imagine-060-sf8008: la fel pe sf8008 (nucleul linux-octagon, fara WireGuard); acolo oem-info e interzis
# (BAD_RECOMMENDATIONS:append:sf8008: imaginea nu are /usr/lib/enigma.info, pe care scriptul l-ar rescrie la pornire)
if [ "$HDS_MASINA" = viper4k ]; then
  MANIFEST_CERUTE_040='hdsatelit-feed kernel-module-wireguard-4.4.35'
  MANIFEST_INTERZISE_040='ffmpeg libsoup-2.4 wireguard-module openresolv'
fi
if [ "$HDS_MASINA" = sf8008 ]; then
  MANIFEST_CERUTE_040='hdsatelit-feed kernel-module-wireguard-4.4.35'
  MANIFEST_INTERZISE_040='ffmpeg libsoup-2.4 wireguard-module openresolv oem-info'
fi
# lotul imagine-060-sf8008m: pe sf8008m la fel ca pe sf8008 (nucleul fara WireGuard; oem-info nu e recomandat acolo,
# dar ramane interzis, ca imaginea sa nu aiba niciodata /usr/lib/enigma.info rescris la pornire); Bluetooth (bluez,
# bluealsa) nu intra pe nicio masina
if [ "$HDS_MASINA" = sf8008m ]; then
  MANIFEST_CERUTE_040='hdsatelit-feed kernel-module-wireguard-4.4.35'
  MANIFEST_INTERZISE_040='ffmpeg libsoup-2.4 wireguard-module openresolv oem-info bluez5 bluealsa'
fi
echo "=== 0.4.0: pachetele din deploy si din manifest"
x=$(find "$IPK" -name '*.ipk' 2>/dev/null | sed "s#^$IPK/##" | grep -E "(^|/)($INTERZISE_040_IPK)" | tr '\n' ' ')
echo "   ipk-uri libdvdcss, libaacs, libbluray in deploy (trebuie niciunul): ${x:-niciunul}"
[ -z "$x" ] || nep "ipk-uri de decriptare a discurilor in deploy (A4): $x"
# libavcodec: licenta LGPL si nimic nonfree; sirul de configurare (avcodec_configuration) poate avea numele optiunii
# (--enable-nonfree al stratului comun, apoi --disable-nonfree al nostru): acolo conteaza numai ultima
A=$(ls "$IPK"/*/${AVCODEC_040}_*.ipk 2>/dev/null | head -1)
echo "   $AVCODEC_040: ${A:-LIPSESTE}"
if [ -n "$A" ]; then
  desfa "$A" "$L/avc" || nep "nu pot desface $A"
  f=$(find "$L/avc/data" -name 'libavcodec.so.*' -type f 2>/dev/null | head -1)
  if [ -n "$f" ]; then
    strings -a "$f" > "$L/avc.txt"
    grep -F 'libavcodec license:' "$L/avc.txt" | head -2 | sed 's/^/     /'
    grep -qF "$LICENTA_040" "$L/avc.txt" || nep "$AVCODEC_040: fara \"$LICENTA_040\" (B2)"
    while IFS= read -r r; do
      u=$(printf '%s\n' "$r" | grep -oiE -- '--(enable|disable)-nonfree' | tail -1)
      # din COD1 FFmpeg-ul e ca la OE-A, cu --enable-nonfree (openssl): numai se scrie in jurnal
      echo "     sirul de configurare: ultima optiune ${u:-fara}"
    done < <(grep -i 'nonfree' "$L/avc.txt")
  else
    nep "$AVCODEC_040 fara usr/lib/libavcodec.so.*"
  fi
else
  nep "lipseste $AVCODEC_040 din deploy (FFmpeg-ul nostru, B2)"
fi
na=0
for p in $(ls "$IPK"/*/*.ipk 2>/dev/null | grep -E '/lib(av(codec|format|util|filter|device)|sw(resample|scale))[0-9]+_[^/]*\.ipk$'); do
  # desfa() scrie in variabilele f si d (fara local): aici alte nume
  b=$(basename "$p"); dn=$L/nd/${b%%_*}
  desfa "$p" "$dn" || { nep "nu pot desface $b"; continue; }
  for fl in $(find "$dn/data" -name 'lib*.so.*' -type f 2>/dev/null); do
    na=$((na + 1))
    nd=" $(readelf -d "$fl" 2>/dev/null | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | tr '\n' ' ')"
    echo "     NEEDED $(basename "$fl"):$nd"
    for s in $NEEDED_INTERZISE_040; do
      case "$nd" in *" $s.so"*) nep "$(basename "$fl") cere $s (B2: FFmpeg-ul nostru nu are voie)" ;; esac
    done
  done
done
echo "   biblioteci libav*/libsw* citite: $na"
[ "$na" -gt 0 ] || nep "nicio biblioteca libav*/libsw* in deploy (B2)"
R8=$(ls "$IPK"/*/${DVDREAD_040}_*.ipk 2>/dev/null | head -1)
echo "   $DVDREAD_040: ${R8:-LIPSESTE}"
if [ -n "$R8" ]; then
  desfa "$R8" "$L/dvdr" || nep "nu pot desface $R8"
  f=$(find "$L/dvdr/data" -name 'libdvdread.so.8*' -type f 2>/dev/null | head -1)
  if [ -n "$f" ]; then
    k=$(strings -a "$f" | grep -ci 'dvdcss'); echo "     siruri cu dvdcss: $k (trebuie 0)"
    [ "$k" = 0 ] || nep "$DVDREAD_040: $k siruri cu dvdcss (B5: libdvdread ar incarca biblioteca de decriptare)"
  else
    nep "$DVDREAD_040 fara usr/lib/libdvdread.so.8*"
  fi
else
  nep "lipseste $DVDREAD_040 din deploy (B5)"
fi
if [ -n "$M" ]; then
  echo "   0.4.0 in manifest:"
  grep -E '^(gstreamer1\.0-libav|gstreamer1\.0-plugins-(ugly-asf|ugly-dvdsub|bad-mpegpsdemux|bad-mpegtsdemux|bad-opusparse|bad-videoparsersbad)|libdvd|libdreamdvd|fuse-exfat|exfatprogs|exfat-|openvpn|wireguard-tools|kernel-module-tun|hdsatelit-feed|libav|libsw|python3-cryptography|libssl3|libexpat1|libpng16-16|ntfs-3g|dropbear|avahi-daemon|libsoup)' "$M" | sed 's/^/     /'
  for p in $MANIFEST_CERUTE_040; do
    grep -q "^$p " "$M" || nep "$p lipseste din manifest (0.4.0)"
  done
  for p in $MANIFEST_INTERZISE_040; do
    grep -q "^$p " "$M" && nep "$p e in manifestul imaginii (0.4.0: nu are voie)"
  done
fi
# ---- 0.5.0 (lotul imagine-050): jurnalul sistemului (hdsatelit-jurnal, busybox-syslog .hds2) si schimbarile stratului
# lasate la 0.4.x pentru imaginea urmatoare (avahi .hds2, procps .hds1)
echo "=== 0.5.0: hdsatelit-jurnal si busybox-syslog"
HJ=$(ls "$IPK"/all/hdsatelit-jurnal_0.1.0-r${JUR_GLOB}_all.ipk 2>/dev/null | head -1)
if [ -n "$HJ" ]; then
  desfa "$HJ" "$L/hj" || nep "nu pot desface $HJ"
  for f in etc/init.d/hds-jurnal etc/modprobe.d/hds-rtl8188fu.conf usr/sbin/hds-wifi-jurnal; do
    [ -f "$L/hj/data/$f" ] && echo "   hdsatelit-jurnal: $f" || nep "hdsatelit-jurnal fara $f"
  done
  [ -x "$L/hj/data/etc/init.d/hds-jurnal" ] || nep "hds-jurnal nu e executabil"
  [ -x "$L/hj/data/usr/sbin/hds-wifi-jurnal" ] || nep "hds-wifi-jurnal nu e executabil"
  grep -qx 'install rtl8188fu /sbin/modprobe --ignore-install rtl8188fu $CMDLINE_OPTS && /usr/sbin/hds-wifi-jurnal' \
    "$L/hj/data/etc/modprobe.d/hds-rtl8188fu.conf" || nep "hds-rtl8188fu.conf fara randul install"
  grep -E '^(Package|Version|Architecture|Depends):' "$L/hj/control/control" | sed 's/^/     /'
  grep -q 'update-rc.d' "$L/hj/control/postinst" 2>/dev/null || nep "hdsatelit-jurnal fara postinst cu update-rc.d"
else
  nep "lipseste hdsatelit-jurnal_0.1.0-r${JUR_GLOB}_all.ipk din deploy"
fi
BS=$(ls "$IPK"/*/busybox-syslog_*hds2*.ipk 2>/dev/null | head -1)
if [ -n "$BS" ]; then
  desfa "$BS" "$L/bs" || nep "nu pot desface $BS"
  C=$L/bs/data/etc/syslog-startup.conf
  grep -E '^(LOGFILE|ROTATESIZE|ROTATEGENS)=' "$C" | sed 's/^/     /'
  grep -q '^ROTATESIZE=1024[[:space:]]' "$C" || nep "syslog-startup.conf din busybox-syslog fara ROTATESIZE=1024"
  grep -q '^ROTATEGENS=4[[:space:]]' "$C" || nep "syslog-startup.conf din busybox-syslog fara ROTATEGENS=4"
  grep -q '^LOGFILE=/home/root/logs/messages[[:space:]]' "$C" || nep "syslog-startup.conf nu scrie in /home/root/logs/messages"
else
  nep "lipseste busybox-syslog_*hds2*.ipk din deploy (rotirea jurnalului, 0.5.0)"
fi
# lotul dash-050: dashdemux clasic (canalele DVB-I .mpd; playbin v2 din servicemp3 nu poate folosi dashdemux2)
echo "=== 0.5.0: gstreamer1.0-plugins-bad-dash (dashdemux)"
GD=$(ls "$IPK"/*/gstreamer1.0-plugins-bad-dash_1.28.*_*.ipk 2>/dev/null | head -1)
if [ -n "$GD" ]; then
  echo "   $(basename "$GD")"
  desfa "$GD" "$L/gd" || nep "nu pot desface $GD"
  if [ -f "$L/gd/data/usr/lib/gstreamer-1.0/libgstdash.so" ]; then
    echo "   usr/lib/gstreamer-1.0/libgstdash.so"
  else
    nep "gstreamer1.0-plugins-bad-dash fara usr/lib/gstreamer-1.0/libgstdash.so"
  fi
  grep -E '^(Package|Version|Depends):' "$L/gd/control/control" | cut -c1-200 | sed 's/^/     /'
else
  nep "lipseste gstreamer1.0-plugins-bad-dash_1.28.*.ipk din deploy (dashdemux, lotul dash-050)"
fi
if [ -n "$M" ]; then
  for p in gstreamer1.0-plugins-bad-dash libgstadaptivedemux-1.0-0 libgsturidownloader-1.0-0 libgstisoff-1.0-0 libxml2 \
           gstreamer1.0-plugins-good-adaptivedemux2 gstreamer1.0-plugins-good-soup gstreamer1.0-plugins-good-isomp4; do
    v=$(awk -v p="$p" '$1==p {print $3}' "$M")
    [ -n "$v" ] && echo "     $p $v" || nep "$p lipseste din manifest (dashdemux, lotul dash-050)"
  done
fi
# lotul hls-050: hlsdemux clasic (canalele DVB-I si fluxurile IPTV .m3u8; playbin v2 nu poate folosi hlsdemux2). Foloseste
# aceleasi biblioteci ca dash, plus libcrypto3 (segmentele cifrate AES-128); segmentele TS trec prin tsdemux (mpegtsdemux)
echo "=== 0.5.0: gstreamer1.0-plugins-bad-hls (hlsdemux)"
GH=$(ls "$IPK"/*/gstreamer1.0-plugins-bad-hls_1.28.*_*.ipk 2>/dev/null | head -1)
if [ -n "$GH" ]; then
  echo "   $(basename "$GH")"
  desfa "$GH" "$L/gh" || nep "nu pot desface $GH"
  if [ -f "$L/gh/data/usr/lib/gstreamer-1.0/libgsthls.so" ]; then
    echo "   usr/lib/gstreamer-1.0/libgsthls.so"
  else
    nep "gstreamer1.0-plugins-bad-hls fara usr/lib/gstreamer-1.0/libgsthls.so"
  fi
  grep -E '^(Package|Version|Depends):' "$L/gh/control/control" | cut -c1-200 | sed 's/^/     /'
else
  nep "lipseste gstreamer1.0-plugins-bad-hls_1.28.*.ipk din deploy (hlsdemux, lotul hls-050)"
fi
if [ -n "$M" ]; then
  for p in gstreamer1.0-plugins-bad-hls libgstadaptivedemux-1.0-0 libgsturidownloader-1.0-0 libcrypto3 \
           gstreamer1.0-plugins-bad-mpegtsdemux gstreamer1.0-plugins-good-adaptivedemux2; do
    v=$(awk -v p="$p" '$1==p {print $3}' "$M")
    [ -n "$v" ] && echo "     $p $v" || nep "$p lipseste din manifest (hlsdemux, lotul hls-050)"
  done
fi
if [ -n "$M" ]; then
  grep -E '^(hdsatelit-jurnal|busybox-syslog|busybox|kmod|avahi-daemon|procps-sysctl|hdsatelit-watchdog|tuxbox-common|aio-grab|volatile-media|wpa-supplicant) ' "$M" | sed 's/^/     /'
  awk '$1=="hdsatelit-jurnal" {print $2, $3}' "$M" | grep -qx "all 0\.1\.0-r$JUR_GLOB" || nep "hdsatelit-jurnal din manifest nu e all 0.1.0-r$JUR_GLOB"
  awk '$1=="busybox-syslog" {print $3}' "$M" | grep -q '\.hds2$' || nep "busybox-syslog din manifest nu e .hds2"
  awk '$1=="avahi-daemon" {print $3}' "$M" | grep -q '\.hds2$' || nep "avahi-daemon din manifest nu e .hds2 (configurarea stransa)"
  awk '$1=="procps-sysctl" {print $3}' "$M" | grep -q '\.hds1$' || nep "procps-sysctl din manifest nu e .hds1 (kernel.sysrq = 0)"
  grep -q '^kmod ' "$M" || nep "kmod lipseste din manifest (/sbin/modprobe pentru randul install)"
  grep -qiE '^[^ ]*recupereaza' "$M" && nep "modulul de recuperare e in manifest (nu intra in 0.6.0 fara proba)"
fi
# ---- 0.6.0: pachetele de sistem venite pe .122 prin actualizarile 0.5.3-0.5.9 (construieste-pachete.sh --sistem), acum
# in imagine, cu exact versiunile din `opkg list-installed` de pe .122 (23.10.2026); glibc neschimbat fata de 0.5.0
# (glibc 2.42 la 8a2ca6bb e AMANAT pentru imaginea urmatoare)
SISTEM_060='curl=8.23.0-r0 libcurl4=8.23.0-r0 libglib-2.0-0=1:2.88.4-r0 libgnutls30=3.8.13-r0 libtasn1-6=4.21.0-r0
libavcodec62=8.0.3-r0.hds1 libavfilter11=8.0.3-r0.hds1 libavformat62=8.0.3-r0.hds1 libavutil60=8.0.3-r0.hds1
libswresample6=8.0.3-r0.hds1 libswscale9=8.0.3-r0.hds1 openssh-sftp-server=10.6p1-r0 hds-navigator=0.7.0-r2
hdsatelit-watchdog=0.1.0-r7 libc6=2.42+git0+e34453cd6a-r0'
echo "=== 0.6.0: pachetele de sistem ale actualizarilor 0.5.x, cu versiunile de pe .122"
if [ -n "$M" ]; then
  for pv in $SISTEM_060; do
    p=${pv%%=*}; v=${pv#*=}; g=$(awk -v p="$p" '$1==p {print $3}' "$M")
    # lotul imagine-060-sf8008: la un model legat de o actualizare care aduce pachetul (0.6.7: paznicul r8,
    # navigatorul r3), versiunea asteptata e a actualizarii (stare.json), nu cea de pe .122
    sursa=.122; va=
    [ -n "${HDS_ACTUALIZARE:-}" ] && va=$(ver_act "$p")
    [ -n "$va" ] && { v=$va; sursa="actualizarea $HDS_ACTUALIZARE"; }
    if [ "$g" = "$v" ]; then echo "   $p $g$( [ "$sursa" != .122 ] && echo " ($sursa)")"; else nep "$p din manifest e ${g:-lipsa}, pe $sursa e $v"; fi
  done
  gl=$(grep -E '^(libc6|glibc)[^ ]* ' "$M" | grep -c '8a2ca6bb')
  [ "$gl" = 0 ] && echo "   glibc: fara 8a2ca6bb (AMANAT)" || nep "glibc 8a2ca6bb in manifest (AMANAT pentru imaginea urmatoare)"
fi
mv=$(grep -c 'meta-video' "$HOME/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA/conf/bblayers.conf" 2>/dev/null)
[ "$mv" = 0 ] && echo "   meta-video: nu e in bblayers.conf" || nep "meta-video in bblayers.conf din hds060"
echo "=== avertismentele din jurnalele constructiei"
for f in "$J"/build-1-enigma2.log "$J"/build-2-ocr-fonturi-jurnal.log "$J"/build-3-imagine.log; do
  [ -f "$f" ] || { echo "   $(basename "$f"): lipseste"; continue; }
  echo "   $(basename "$f"): $(grep -c '^WARNING' "$f") WARNING, $(grep -c '^ERROR' "$f") ERROR"
  grep -E '^(WARNING|ERROR)' "$f" | cut -c1-220 | sed 's/^/     /'
  # singurul avertisment QA stiut, cand nucleul se construieste din nou (lotul imagine-060-v40: masina u571; pe u57
  # nucleul vine din sstate si nu-l mai arata): "Fuzz detected" la block2mtd.patch din reteta linux-dinobot a stratului
  # OE-Alliance (acelasi petic si aceeasi arhiva a nucleului pe toate masinile dinobot); trece numai daca peticul cu fuzz
  # din bloc e block2mtd.patch si niciun altul
  qa=$(grep -E '^(WARNING|ERROR).*(QA Issue|do_package_qa)' "$f")
  if [ -n "$qa" ]; then
    fz=$(awk '/^WARNING: linux-dinobot-4\.4\.35-[0-9]+ do_patch: QA Issue: Fuzz detected:$/ {b=1; next}
      b && /^(NOTE|WARNING|ERROR):/ {b=0} b && /^Applying patch / {p=$3} b && /with fuzz/ {print p}' "$f" | sort -u | tr '\n' ' ')
    alte=$(printf '%s\n' "$qa" | grep -vE '^WARNING: linux-dinobot-4\.4\.35-[0-9]+ do_patch: QA Issue: Fuzz detected:$')
    if [ -z "$alte" ] && [ "$fz" = "block2mtd.patch " ]; then
      echo "     explicat: fuzz numai la block2mtd.patch al nucleului (reteta OE-Alliance linux-dinobot, aceeasi pe u57; nucleul construit din nou)"
    else
      nep "avertisment QA in $(basename "$f")$( [ -n "$fz" ] && echo " (petice cu fuzz: $fz)")"
    fi
  fi
done
echo "=== jurnalele imaginii: paza ssh (do_rootfs) si marcajul de model (do_image)"
LR=$(ls -t "$T"/work/*/hdsatelit-image/*/temp/log.do_rootfs 2>/dev/null | head -1)
echo "   ${LR:-LIPSESTE}"
if [ -n "$LR" ] && grep -q 'NOTE: paza ssh: DROPBEAR_EXTRA_ARGS=' "$LR"; then
  grep -o 'paza ssh: .*' "$LR" | tail -n 1 | sed 's/^/   /'
else
  nep "log.do_rootfs fara randul paza ssh"
fi
# marcajul de model din zip (hds_marcaj_model_zip, la sfarsitul lui IMAGE_CMD al tipului de imagine al masinii:
# dinobotemmcmultiboot pe u57, dinobotemmc pe u571); fara randul lui zip-ul ar fi refuzat de actualizarea din meniu
LI=$(ls -t "$T"/work/*/hdsatelit-image/*/temp/log.do_image_$HDS_IMAGEFS 2>/dev/null | head -1)
if [ -n "$LI" ] && grep -q 'paza de model: e2/update/hdsatelit-model in ' "$LI"; then
  grep -o 'paza de model: .*' "$LI" | tail -n 1 | cut -c1-200 | sed 's/^/   /'
else
  nep "log.do_image_$HDS_IMAGEFS lipseste sau nu are randul marcajului de model (e2/update/hdsatelit-model in zip)"
fi
rm -rf "$L"
echo "=== nepotriviri: $n"
[ "$n" = 0 ]
