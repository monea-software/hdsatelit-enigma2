"""Blocul „petice” al pachetului enigma2-hdsatelit pentru ultima punte 0.7.x spre baza 0.8.0 (HD Satelit).

Pachetele enigma2-hdsatelit publicate pe feedurile 0.7.0-0.7.8 cu versiunea 0.8.0+git58+09d0464f69+hot1+treapta1+... sunt
cele construite din reteta (data.tar si debian-binary neschimbate), cu control.tar refacut de acest fisier: in preinst si
postinst se adauga, dupa primul rand, blocul PREINST/POSTINST de mai jos. Preinst pastreaza in /home/root/hds-petice/
fisierele .py/.js/.xml/.json schimbate de mana fata de versiunea instalata (numai pentru versiunile din tabel: hot1 si
A3), iar postinst le pune la loc daca fisierul din pachetul nou e acelasi cu cel peste care s-a facut schimbarea.

The enigma2-hdsatelit packages of the last 0.7.x bridge are the ones built from the recipe, with control.tar rebuilt by
this file: the PREINST/POSTINST blocks below are added after the first line of preinst/postinst. They keep files changed by
hand on the receiver (versions hot1 and A3 only) across the update when the new package ships the same file.

Folosire / usage (Python 3.14, sau zstd in PATH):
  python3 petice_control.py <ipk-punte> <ipk-hot1> <ipk-a3> <ipk-iesire>
"""
import gzip
import hashlib
import io
import subprocess
import sys
import tarfile
from pathlib import Path

HOT1 = '0.8.0+git58+09d0464f69+hot1-r6'
A3 = '0.8.0+git58+09d0464f69-r6'
SUFIXE = ('.py', '.js', '.xml', '.json')
PREFIX = 'usr/lib/enigma2/python/'
TERMINATOR = 'HDS_PETICE_TABEL'

JURNAL = '''jurnal() { mkdir -p /home/root/logs; echo "$(date '+%Y-%m-%d %H:%M:%S') [petice punte] $*" >> /home/root/logs/hds-actualizari.log; }'''

PREINST = r'''# HDS petice punte (PNT0512A) inceput: peticele de mana de peste hot1/A3 raman peste actualizare
if [ -z "$D" ] && [ "$1" = upgrade ]; then
( set +e
JURNAL
V="$2"
if [ -z "$V" ] && [ -f /var/lib/opkg/status ]; then
	V=$(awk '/^Package: enigma2-hdsatelit$/ {f=1; next} f && /^Version: / {print $2; exit} /^$/ {f=0}' /var/lib/opkg/status)
fi
case "$V" in
	"HOT1"|"A3") ;;
	*) jurnal "versiunea veche '$V' nu e in tabel: nu pastrez nimic"; exit 0 ;;
esac
command -v md5sum > /dev/null 2>&1 || { jurnal "md5sum lipseste: nu pastrez nimic"; exit 0; }
B=/home/root/hds-petice
P="$B/$V"
L="/tmp/hds-petice-tabel.$$"
mkdir -p "$P" || { jurnal "nu pot face $P: nu pastrez nimic"; exit 0; }
rm -f "$P/lista.nou" "$B/.de-pus"
awk -F "$(printf '\t')" -v v="$V" -v a3="A3" -v pr="PREFIX" '
	$1 == "H" { h[$3] = $2; next }
	$1 == "A" { a[$3] = $2; next }
	END {
		for (p in h) { m = h[p]; if (v == a3 && (p in a)) m = a[p]; if (m != "-") { q = p; sub(/^@\//, pr, q); print m " " q } }
		if (v == a3) for (p in a) if (!(p in h) && a[p] != "-") { q = p; sub(/^@\//, pr, q); print a[p] " " q }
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
# HDS petice punte (PNT0512A) sfarsit
'''

POSTINST = r'''# HDS petice punte (PNT0512A) inceput: pune la loc peticele copiate de preinst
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
# HDS petice punte (PNT0512A) sfarsit
'''


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fisiere(ipk):
    out = {}
    with tar_ipk(ipk, 'data.tar') as t:
        for m in t:
            if m.isfile() and m.name.endswith(SUFIXE):
                cale = m.name.removeprefix('./')
                assert not any(ch in cale for ch in '\t\n\r\\'), cale
                out[cale] = hashlib.md5(t.extractfile(m).read()).hexdigest()
    return out


def scurt(cale):
    return '@/' + cale[len(PREFIX):] if cale.startswith(PREFIX) else cale


def tabel(hot, a3):
    randuri = ['H\t%s\t%s' % (hot[c], scurt(c)) for c in sorted(hot)]
    for c in sorted(set(hot) | set(a3)):
        if hot.get(c) != a3.get(c):
            randuri.append('A\t%s\t%s' % (a3.get(c, '-'), scurt(c)))
    assert TERMINATOR not in '\n'.join(randuri)
    return '\n'.join(randuri)


def bloc(sablon, tab=''):
    text = sablon.replace('JURNAL', JURNAL).replace('"HOT1"|"A3"', '"%s"|"%s"' % (HOT1, A3))
    text = text.replace('-v a3="A3"', '-v a3="%s"' % A3).replace('-v pr="PREFIX"', '-v pr="%s"' % PREFIX)
    text = text.replace("<< 'TERMINATOR'", "<< '%s'" % TERMINATOR).replace('\nTABEL\nTERMINATOR\n', '\n%s\n%s\n' % (tab, TERMINATOR))
    assert 'HOT1' not in text and '\nTABEL\n' not in text and '"A3"' not in text
    return text


def ar_membri(raw):
    assert raw[:8] == b'!<arch>\n'
    i, out = 8, []
    while i < len(raw):
        antet = raw[i:i + 60]
        assert len(antet) == 60 and antet[58:] == b'`\n'
        marime = int(antet[48:58])
        out.append((antet, raw[i + 60:i + 60 + marime]))
        i += 60 + marime + (marime & 1)
    assert i == len(raw)
    return out


def ar_scrie(membri):
    out = bytearray(b'!<arch>\n')
    for antet, date in membri:
        antet = antet[:48] + str(len(date)).encode().ljust(10) + antet[58:]
        out += antet + date + (b'\n' if len(date) & 1 else b'')
    return bytes(out)


def insereaza(script, b):
    rand1, rest = script.split('\n', 1)
    assert rand1 == 'set -e', rand1
    assert 'HDS petice punte' not in script
    return rand1 + '\n' + b + rest


def reimpacheteaza(ipk, pre_bloc, post_bloc):
    membri = ar_membri(Path(ipk).read_bytes())
    assert [a[:16].decode().strip() for a, _ in membri] == ['debian-binary/', 'control.tar.gz/', 'data.tar.zst/']
    antet, ctl = membri[1]
    assert ctl[:2] == b'\x1f\x8b'
    gz_mtime = int.from_bytes(ctl[4:8], 'little')
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(ctl)), mode='r:') as t:
        fmt = t.format
        intrari = [(m, t.extractfile(m).read() if m.isfile() else None) for m in t]
    nume = [m.name for m, _ in intrari]
    assert {'./control', './preinst', './postinst'} <= set(nume), nume
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:', format=fmt) as t:
        for m, date in intrari:
            if m.name in ('./preinst', './postinst'):
                vechi = date.decode('utf-8')
                date = insereaza(vechi, pre_bloc if m.name == './preinst' else post_bloc).encode('utf-8')
                m.size = len(date)
            t.addfile(m, io.BytesIO(date) if date is not None else None)
    tar_nou = buf.getvalue()
    gz = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=gz, compresslevel=9, mtime=gz_mtime) as g:
        g.write(tar_nou)
    membri[1] = (antet, gz.getvalue())
    nou = ar_scrie(membri)
    # data.tar si debian-binary identice
    vechi_m = ar_membri(Path(ipk).read_bytes())
    noi_m = ar_membri(nou)
    assert vechi_m[0] == noi_m[0] and vechi_m[2] == noi_m[2]
    return nou


def membru_ar(raw, prefix):
    for antet, date in ar_membri(raw):
        if antet[:16].decode('ascii').strip().rstrip('/').startswith(prefix):
            return antet[:16].decode('ascii').strip().rstrip('/'), date
    raise AssertionError('membru lipsa: ' + prefix)


def tar_ipk(ipk, prefix):
    nume, raw = membru_ar(Path(ipk).read_bytes(), prefix)
    if nume.endswith('.zst'):
        try:
            import compression.zstd as zstd
            raw = zstd.decompress(raw)
        except ImportError:
            raw = subprocess.run(['zstd', '-d', '-q', '-c'], input=raw, capture_output=True, check=True).stdout
    return tarfile.open(fileobj=io.BytesIO(raw), mode='r:*')

def control_versiune(ipk):
    with tar_ipk(ipk, 'control.tar') as t:
        raw = t.extractfile(next(m for m in t if m.name.lstrip('./') == 'control')).read().decode()
    return next(r.split(': ', 1)[1] for r in raw.splitlines() if r.startswith('Version: '))


def main(argv):
    punte, hot1, a3, iesire = argv
    assert control_versiune(hot1) == HOT1 and control_versiune(a3) == A3
    tab = tabel(fisiere(hot1), fisiere(a3))
    nou = reimpacheteaza(punte, bloc(PREINST, tab), bloc(POSTINST))
    Path(iesire).write_bytes(nou)
    print(iesire, hashlib.sha256(nou).hexdigest())


if __name__ == '__main__':
    main(sys.argv[1:])
