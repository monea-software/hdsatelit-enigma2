"""Blocul „petice” al pachetului enigma2-hdsatelit pentru Novaler Multibox (multibox, multiboxse, multiboxpro), feedul 0.8.0 a19.

NOV0512A (05.12.2026). Lectia zilei („o reinstalare a pachetului enigma2-hdsatelit sterge peticele puse de mana”): pachetul
0.8.0+git59+pf1+64fc9a5223-r6 (e03891e4b + parseFont cu scala implicita) rescrie fisierele E2. In preinst si postinst se pune,
dupa primul rand (set -e), acelasi bloc ca la ultima punte 0.7.x (PNT0512A/petice_control.py), aici pentru cele doua versiuni
Novaler publicate:
  - BAZA = 0.8.0+git59+e03891e4b1-r6 (alfa 20261205): tabelul md5 intreg (randuri H);
  - VECHE = 0.8.0+git59+8247533bad-r6 (alfa 20261204 si Actualizarea 5 pe Novaler): numai fisierele care difera de BAZA (randuri A).
preinst (upgrade, versiunea veche din "$2" sau din /var/lib/opkg/status): numai pentru aceste doua versiuni, copiaza in
/home/root/hds-petice/<versiunea veche>/ orice fisier .py/.js/.xml/.json al pachetului care pe disc difera (md5) de fisierul
versiunii instalate; postinst il pune la loc numai daca fisierul din pachetul nou e chiar cel peste care s-a facut peticul (la .py
sterge .pyc-ul alaturat si __pycache__-ul lui); altfel lasa fisierul nou si pastreaza copia. skin.py schimbat de mana (peticul
parseFont al asistentelor) nu se pune la loc: pachetul nou are alt skin.py, cu aceeasi reparatie. Jurnal:
/home/root/logs/hds-actualizari.log. O greseala a blocului nu opreste actualizarea (subshell cu set +e si `|| true`).

Functiile de lucru cu IPK (ar, tar, md5, reimpachetarea controlului) sunt cele din PNT0512A/petice_control.py.
"""
import hashlib
import sys
from pathlib import Path

AICI = Path(__file__).resolve().parent
sys.path.insert(0, str(AICI.parent / 'PNT0512A'))
from petice_control import (SUFIXE, PREFIX, sha, fisiere, scurt, ar_membri, ar_scrie, tar_ipk,  # noqa: E402,F401
                            control_versiune)

BAZA = '0.8.0+git59+e03891e4b1-r6'
VECHE = '0.8.0+git59+8247533bad-r6'
TERMINATOR = 'HDS_PETICE_TABEL'
SEMN = 'HDS petice NOV0512A'

JURNAL = '''jurnal() { mkdir -p /home/root/logs; echo "$(date '+%Y-%m-%d %H:%M:%S') [petice parseFont] $*" >> /home/root/logs/hds-actualizari.log; }'''

PREINST = r'''# SEMN inceput: peticele de mana de peste enigma2 Novaler raman peste actualizare
if [ -z "$D" ] && [ "$1" = upgrade ]; then
( set +e
JURNAL
V="$2"
if [ -z "$V" ] && [ -f /var/lib/opkg/status ]; then
	V=$(awk '/^Package: enigma2-hdsatelit$/ {f=1; next} f && /^Version: / {print $2; exit} /^$/ {f=0}' /var/lib/opkg/status)
fi
case "$V" in
	"V_BAZA"|"V_VECHE") ;;
	*) jurnal "versiunea veche '$V' nu e in tabel: nu pastrez nimic"; exit 0 ;;
esac
command -v md5sum > /dev/null 2>&1 || { jurnal "md5sum lipseste: nu pastrez nimic"; exit 0; }
B=/home/root/hds-petice
P="$B/$V"
L="/tmp/hds-petice-tabel.$$"
mkdir -p "$P" || { jurnal "nu pot face $P: nu pastrez nimic"; exit 0; }
rm -f "$P/lista.nou" "$B/.de-pus"
awk -F "$(printf '\t')" -v v="$V" -v vv="V_VECHE" -v pr="PREFIX" '
	$1 == "H" { h[$3] = $2; next }
	$1 == "A" { a[$3] = $2; next }
	END {
		for (p in h) { m = h[p]; if (v == vv && (p in a)) m = a[p]; if (m != "-") { q = p; sub(/^@\//, pr, q); print m " " q } }
		if (v == vv) for (p in a) if (!(p in h) && a[p] != "-") { q = p; sub(/^@\//, pr, q); print a[p] " " q }
	}' > "$L" << 'TERMINATOR'
TABEL
TERMINATOR
n=0
while read -r m c; do
	[ -f "/$c" ] || continue
	s=$(md5sum "/$c" 2> /dev/null | cut -d' ' -f1)
	[ -n "$s" ] && [ "$s" != "$m" ] || continue
	if mkdir -p "$P/$(dirname "$c")" && cp -p "/$c" "$P/$c"; then
		echo "$m $c" >> "$P/lista.nou"
		n=$((n + 1))
	else
		jurnal "nu am putut copia /$c"
	fi
done < "$L"
rm -f "$L"
if [ "$n" -gt 0 ] && mv -f "$P/lista.nou" "$P/lista"; then
	echo "$P" > "$B/.de-pus"
	jurnal "$n fisiere schimbate fata de $V, copiate in $P"
else
	jurnal "niciun fisier schimbat fata de $V"
fi
) || true
fi
# SEMN sfarsit
'''

POSTINST = r'''# SEMN inceput: pune la loc peticele copiate de preinst
if [ -z "$D" ] && [ -f /home/root/hds-petice/.de-pus ]; then
( set +e
JURNAL
P=$(cat /home/root/hds-petice/.de-pus)
rm -f /home/root/hds-petice/.de-pus
[ -n "$P" ] && [ -f "$P/lista" ] || exit 0
command -v md5sum > /dev/null 2>&1 || { jurnal "md5sum lipseste: peticele raman numai in $P"; exit 0; }
pus=0
nepus=0
while read -r m c; do
	s=
	[ -f "/$c" ] && s=$(md5sum "/$c" 2> /dev/null | cut -d' ' -f1)
	if [ -n "$s" ] && [ "$s" = "$m" ]; then
		if cp -p "$P/$c" "/$c"; then
			case "$c" in
				*.py)
					rm -f "/${c}c"
					rm -f "$(dirname "/$c")/__pycache__/$(basename "$c" .py)".*.pyc
					;;
			esac
			pus=$((pus + 1))
			jurnal "pus la loc: /$c"
		else
			nepus=$((nepus + 1))
			jurnal "NU pus la loc (copierea a cazut): /$c; copia ramane in $P/$c"
		fi
	else
		nepus=$((nepus + 1))
		jurnal "NU pus la loc (fisierul e altul in versiunea noua): /$c; copia ramane in $P/$c"
	fi
done < "$P/lista"
jurnal "gata: $pus puse la loc, $nepus ramase numai in $P"
) || true
fi
# SEMN sfarsit
'''


# Al doilea bloc al postinst (cerinta coordonatorului dupa AS492, 05.12 18:25): pe Novaler decodorul AC-3 / E-AC-3
# (libHA.AUDIO.MULTI.decode.so) il incarca procesul driverului placii numai la pornirea receptorului; maxytec-libs .hds2
# (libcrypto 1.0 fara stiva executabila, feedul 0.8.0 a18) nu ajuta pana la o repornire completa, iar meniul reporneste
# numai interfata. Daca decodorul exista, nu e incarcat de niciun proces (/proc/*/maps) si bibliotecile OpenSSL 1.0 din
# /usr/lib/hisilicon nu mai cer stiva executabila, blocul scrie semnul pe care il citeste deja codul meniului care ruleaza
# (HdsActualizari.SEMN_DRIVER_NOU, /etc/enigma2/hds-driver-nou.json, cu boot_id-ul de acum): dupa instalare meniul
# reporneste RECEPTORUL (numaratoarea „Receptorul se reporneste acum...”, sau intrebarea cand repornirea singura e oprita)
# si il cere din nou la fiecare pornire a interfetei pana la o repornire completa. Altfel nu face nimic.
SEMN_R = 'HDS repornire Dolby NOV0512A'
JURNAL_R = '''jurnal() { mkdir -p /home/root/logs; echo "$(date '+%Y-%m-%d %H:%M:%S') [repornire Dolby] $*" >> /home/root/logs/hds-actualizari.log; }'''
REPORNIRE = r'''# SEMN_R inceput: decodorul MULTI se incarca numai la pornirea receptorului
if [ -z "$D" ]; then
( set +e
JURNAL_R
M=/usr/lib/hisilicon/libHA.AUDIO.MULTI.decode.so
[ -f "$M" ] || exit 0
if grep -l -F libHA.AUDIO.MULTI.decode.so /proc/[0-9]*/maps > /dev/null 2>&1; then exit 0; fi
command -v python3 > /dev/null 2>&1 || exit 0
python3 - << 'HDS_STIVA_X' || { jurnal "decodorul MULTI nu e incarcat, dar OpenSSL 1.0 din /usr/lib/hisilicon cere inca stiva executabila: fara repornire"; exit 0; }
import struct, sys
def stiva_x(cale):
    try:
        with open(cale, 'rb') as f:
            h = f.read(52)
            if len(h) < 52 or h[:4] != b'\x7fELF' or h[4] != 1 or h[5] != 1:
                return False
            phoff, = struct.unpack_from('<I', h, 28)
            phentsize, phnum = struct.unpack_from('<HH', h, 42)
            f.seek(phoff)
            t = f.read(phentsize * phnum)
        for i in range(phnum):
            if struct.unpack_from('<I', t, i * phentsize)[0] == 0x6474e551:
                return bool(struct.unpack_from('<I', t, i * phentsize + 24)[0] & 1)
        return False
    except (IOError, OSError, struct.error):
        return False
sys.exit(1 if any(stiva_x('/usr/lib/hisilicon/' + n) for n in ('libcrypto.so.1.0.0', 'libssl.so.1.0.0')) else 0)
HDS_STIVA_X
B=$(cat /proc/sys/kernel/random/boot_id 2> /dev/null)
[ -n "$B" ] || exit 0
S=/etc/enigma2/hds-driver-nou.json
mkdir -p /etc/enigma2
if printf '{"boot_id": "%s", "pachete": ["maxytec-libs-3798mv200"], "ora": %s}\n' "$B" "$(date +%s)" > "$S.tmp" && mv -f "$S.tmp" "$S"; then
	jurnal "decodorul MULTI nu e incarcat la pornirea de acum: cer repornirea completa a receptorului ($S)"
fi
) || true
fi
# SEMN_R sfarsit
'''


def bloc_repornire():
    text = REPORNIRE.replace('SEMN_R', SEMN_R).replace('JURNAL_R', JURNAL_R)
    assert 'SEMN_R' not in text and 'JURNAL_R' not in text
    return text


def tabel(baza, veche):
    """baza, veche: {cale: md5} ale fisierelor .py/.js/.xml/.json din data.tar al celor doua versiuni"""
    randuri = ['H\t%s\t%s' % (baza[c], scurt(c)) for c in sorted(baza)]
    for c in sorted(set(baza) | set(veche)):
        if baza.get(c) != veche.get(c):
            randuri.append('A\t%s\t%s' % (veche.get(c, '-'), scurt(c)))
    assert TERMINATOR not in '\n'.join(randuri)
    return '\n'.join(randuri)


def bloc(sablon, tab=''):
    text = sablon.replace('SEMN', SEMN).replace('JURNAL', JURNAL)
    text = text.replace('"V_BAZA"|"V_VECHE"', '"%s"|"%s"' % (BAZA, VECHE))
    text = text.replace('-v vv="V_VECHE"', '-v vv="%s"' % VECHE).replace('-v pr="PREFIX"', '-v pr="%s"' % PREFIX)
    text = text.replace("<< 'TERMINATOR'", "<< '%s'" % TERMINATOR).replace('\nTABEL\nTERMINATOR\n', '\n%s\n%s\n' % (tab, TERMINATOR))
    assert 'V_BAZA' not in text and 'V_VECHE' not in text and '\nTABEL\n' not in text and 'SEMN ' not in text
    return text


def insereaza(script, b):
    rand1, rest = script.split('\n', 1)
    assert rand1 == 'set -e', rand1
    assert SEMN not in script and SEMN_R not in script and 'HDS petice punte' not in script
    return rand1 + '\n' + b + rest


def sha_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()
