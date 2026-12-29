#!/usr/bin/env python3
"""Verifica transportul SmallBox vusolose, fara extragere ori executare.

Forma (08.11.2026): imageversion in radacina zipului si un singur dosar-frunza smallbox/vusolose/ cu
kernel_cfe_auto.bin si rootfs.tar.bz2 (managerul de imagini cere doua fisiere cunoscute in acelasi dosar);
fara rootfs.ubi si fara alte fisiere."""
import argparse
import pathlib
import re
import tarfile
import zipfile


def verifica(cale):
    potr = re.fullmatch(r"hdsatelit-([0-9]+\.[0-9]+\.[0-9]+)-vusolose-([0-9]{8})_multiboot.zip", cale.name)
    if not potr:
        raise ValueError("numele nu este o arhiva vusolose _multiboot.zip")
    prefix = "smallbox/vusolose/"
    with zipfile.ZipFile(cale) as arhiva:
        asteptat = ["imageversion", prefix + "kernel_cfe_auto.bin", prefix + "rootfs.tar.bz2"]
        if sorted(arhiva.namelist()) != asteptat:
            raise ValueError("transportul trebuie sa aiba numai imageversion, kernel_cfe_auto.bin si rootfs.tar.bz2")
        versiune = "hdsatelit-%s.%s" % potr.groups()
        if arhiva.read("imageversion").decode("ascii").strip() != versiune:
            raise ValueError("imageversion nu corespunde numelui arhivei")
        nucleu = arhiva.read(prefix + "kernel_cfe_auto.bin")
        if len(nucleu) < 1024 * 1024 or nucleu[:2] != b"\x1f\x8b":
            raise ValueError("kernel_cfe_auto.bin nu este un nucleu comprimat gzip")
        with arhiva.open(prefix + "rootfs.tar.bz2") as fisier:
            with tarfile.open(fileobj=fisier, mode="r|bz2") as sistem:
                marcaj = None
                for membru in sistem:
                    if membru.name.removeprefix("./") == "etc/hdsatelit-model":
                        if not membru.isfile() or membru.size > 16384:
                            raise ValueError("marcajul modelului nu este un fisier mic")
                        marcaj = sistem.extractfile(membru).read().decode("utf-8")
                        break
                if marcaj is None:
                    raise ValueError("lipseste etc/hdsatelit-model")
                reguli = dict(rand.split("=", 1) for rand in marcaj.splitlines()
                              if rand and not rand.startswith("#") and "=" in rand)
                for cheie, valoare in (("machinebuild", "vusolose"), ("stocare", "nand"),
                                       ("varianta", "usb"), ("version", potr[1])):
                    if reguli.get(cheie) != valoare:
                        raise ValueError("marcaj nepotrivit: " + cheie)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=pathlib.Path)
    args = parser.parse_args()
    try:
        verifica(args.zip)
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as eroare:
        parser.exit(1, "RAU: %s\n" % eroare)
    print("BUN: vusolose USB, un dosar-frunza cu nucleu si rootfs.tar.bz2, marcaj potrivit")
