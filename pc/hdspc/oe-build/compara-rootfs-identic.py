"""Compara doua rootfs.tar.bz2 ale ACELUIASI model intrare cu intrare: felul, drepturile, proprietarul, tinta
legaturii, marimea si SHA-256 al continutului (fara ora). Tipareste intrarile care difera sau lipsesc. Pentru doua
modele diferite (V20 fata de V30) e compara-rootfs-modele.py, care stie fisierele de nume.
Facut in lotul imagine-060-v30 faza 2 (24.10.2026): constructia finala fata de proba (singura diferenta asteptata:
etc/fake-hwclock.data, ora constructiei).

Folosire: py -3.12 -I compara-rootfs-identic.py <rootfs A.tar.bz2> <rootfs B.tar.bz2>"""
import hashlib
import sys
import tarfile


def citeste(cale):
    r = {}
    with tarfile.open(cale, "r:bz2") as t:
        for m in t:
            s = None
            if m.isfile():
                h = hashlib.sha256()
                f = t.extractfile(m)
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
                s = h.hexdigest()
            r[m.name.lstrip("./")] = (m.type, m.mode, m.uid, m.gid, m.linkname, m.size if m.isfile() else 0, s)
    return r


a, b = citeste(sys.argv[1]), citeste(sys.argv[2])
dif = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
print("intrari: %d / %d; egale %d; diferite %d" % (len(a), len(b), len(set(a) & set(b)) - sum(1 for k in dif if k in a and k in b), len(dif)))
for k in dif:
    print("  %s\n    A: %s\n    B: %s" % (k, a.get(k), b.get(k)))
