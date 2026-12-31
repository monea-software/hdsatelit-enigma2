# Ruleaza verifica-rootfs-0xx.py NESCHIMBAT, dar mult mai repede (din 04.10.2026, constructia 0.2.0).
# De ce: verifica-rootfs deschide rootfs.tar.bz2 cu tarfile 'r:bz2' si citeste fisierele in ordine intamplatoare
# (multimi Python); fiecare citire inapoi reia decomprimarea bz2 de la inceputul arhivei. La 0.1.8 si 0.1.9 a durat
# ~50 min; la 0.2.0, cu PC-ul incarcat de alte sesiuni, peste 2 ore (si a fost oprit de limita uneltei).
# Ce face: inlocuieste numai tarfile.open(<cale>, 'r:bz2') al scriptului verificat cu arhiva desfacuta o data in
# memorie ('r:' pe BytesIO): aceiasi membri si aceiasi octeti, deci aceleasi verificari si acelasi text; scrie la
# inceput md5-ul arhivei citite. Orice alt tarfile.open trece neschimbat. Nu scrie nimic.
# Memoria: arhiva desfacuta (~0,5 GB la 0.2.0) sta in RAM cat ruleaza.
# Rulare (WSL), cu aceleasi argumente ca scriptul verificat:
#   python3 -u verifica-rootfs-rapid.py verifica-rootfs-020.py <rootfs.tar.bz2> --sha <sha> --termeni-kit <fisier>
# La 0.2.0: ~30 s, text identic (diff) cu rularea obisnuita pe toate randurile la care ajunsese aceea.
# Repararea curata (pentru versiunea urmatoare) e in verifica-rootfs insusi: arhiva citita o data in memorie.
import bz2
import hashlib
import io
import runpy
import sys
import tarfile

_orig = tarfile.open


def _open(name=None, mode='r', *a, **k):
    if mode == 'r:bz2' and isinstance(name, str) and not a and not k:
        with open(name, 'rb') as f:
            brut = f.read()
        print('== (rapid) %s: md5 %s, desfacut in memorie' % (name, hashlib.md5(brut).hexdigest()), flush=True)
        return _orig(fileobj=io.BytesIO(bz2.decompress(brut)), mode='r:')
    return _orig(name, mode, *a, **k)


if len(sys.argv) < 2:
    sys.exit('folosire: verifica-rootfs-rapid.py <verifica-rootfs-0xx.py> <argumentele lui>')
tarfile.open = _open
script = sys.argv[1]
sys.argv = sys.argv[1:]
runpy.run_path(script, run_name='__main__')
