# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Instalare externa HiSilicon. Nu pregateste discuri si nu scrie STARTUP.

Planul contine identitatea discului, perechea descrisa de STARTUP si arhiva.
IO poate fi injectat pentru probe exclusiv pe PC. Niciun numar de partitie
nu este calculat din numarul slotului. Niciun dispozitiv nu este ales implicit.
"""
import copy
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import tempfile
import threading
import zipfile
import zlib

try:
    from Components import HdsPornireStick as S
except ImportError:
    import HdsPornireStick as S

_ = S._
N_ = S.N_
MASINI = ("ustym4kpro", "sf8008")
BOOTOPTIONS = True
BLOC = 1024 * 1024
MAX_ARHIVA = 4 * 1024 ** 3
MAX_FISIERE = 200000
INTENTIE = "instalare-slot-extern"
PREGATIRE = N_("Pregătirea discului este separată și șterge datele. Instalarea cere deja două partiții externe: nucleu și sistem ext4. Cardul NTFS cu arhive rămâne sursă, nu este pregătit automat.")
REFUZ = N_("Slotul extern sau dispozitivul s-a schimbat ori nu este pregătit. Deschide din nou lista și alege ținta.")
ALEGE = N_("Alege explicit slotul extern și dispozitivul pentru instalare.")
ARHIVA = N_("Arhiva nu corespunde modelului sau nu conține un nucleu și un sistem valide.")
SPATIU = N_("Nu este spațiu suficient pentru imagine și copiile de revenire.")
ESUAT = N_("Instalarea a eșuat. Perechea țintă a fost pusă la loc; pornirea a rămas neschimbată.")
RECUPERARE = N_("Instalarea și revenirea au eșuat. Păstrează copiile de recuperare din %s și nu porni slotul țintă.")
GATA = N_("Imaginea este instalată în slotul extern %s. Pornirea a rămas neschimbată.")
TINTA = N_("Slotul extern %s pe %s (nucleu %s, sistem %s)")
FARA_REZOLVARE = N_("Nucleul din arhivă nu dovedește rezolvarea referinței UUID sau LABEL a slotului. Folosește o pereche pregătită cu o referință acceptată de acel nucleu.")
_scriere = threading.Lock()


def __getattr__(nume):
    if nume.isupper() or nume in ("_marimeText", "zipuri", "stareLucrare", "pornesteLucrare"):
        return getattr(S, nume)
    raise AttributeError(nume)


def _pm():
    return S._pm()


def disponibil(radacina=None):
    return S.model(radacina).get("machine") in MASINI


def _semn(date):
    return hashlib.sha256(json.dumps(date, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()


def _hash(cale):
    h = hashlib.sha256()
    with open(cale, "rb") as f:
        for b in iter(lambda: f.read(BLOC), b""):
            h.update(b)
    return h.hexdigest()


def _ioctlMarime(abi=None):
    return 0x80000000 | ((abi or struct.calcsize("P")) << 16) | 0x1272


class Refuz(ValueError):
    pass


class PastreazaDosar(Refuz):
    pass


class IO:
    """Citiri proaspete din proc/sysfs. Scrierile au numai doua descriptori exclusivi."""
    def __init__(self, radacina=None):
        self.radacina = radacina

    def cale(self, rel):
        return S._cale(self.radacina, rel)

    def citeste(self, rel):
        return S._text(self.cale(rel)).strip()

    def inventar(self):
        P = _pm()
        boot = P._dosarBootMontat(self.radacina)
        # Enumerarea nu monteaza nimic, nici macar partitia de pornire.
        startup = P.startupuri(boot, self.radacina) if boot else []
        discuri, partitii = {}, {}
        for rand in self.citeste("proc/partitions").splitlines():
            c = rand.split()
            if len(c) != 4 or not c[2].isdigit() or not re.fullmatch(r"(?:sd[a-z]+[0-9]*|mmcblk[0-9]+(?:p[0-9]+)?|nvme[0-9]+n[0-9]+(?:p[0-9]+)?)", c[3]):
                continue
            n = c[3]
            baza = "sys/class/block/" + n + "/"
            size = self.citeste(baza + "size")
            if not size.isdigit() or int(size) <= 0:
                continue
            d = {"dev": "/dev/" + n, "octeti": int(size) * 512,
                 "devno": self.citeste(baza + "dev"),
                 "sys": os.path.realpath(self.cale(baza))}
            if not re.fullmatch(r"[0-9]+:[0-9]+", d["devno"]):
                continue
            part = self.citeste(baza + "partition")
            if part:
                parent = os.path.basename(os.path.dirname(d["sys"]))
                start = self.citeste(baza + "start")
                if not part.isdigit() or not start.isdigit():
                    continue
                fs = S.blkid(n, self.radacina)
                d.update(disc=parent, numar=int(part), inceput=int(start) * 512,
                         fs={k: fs[k] for k in ("TYPE", "UUID", "LABEL", "PARTUUID", "BLOCK_SIZE") if k in fs})
                partitii[d["dev"]] = d
            else:
                ident = self.citeste(baza + "device/serial") or self.citeste(baza + "wwid")
                if not ident or not re.fullmatch(r"sd[a-z]+", n):
                    continue
                d.update(identitate=ident, disc=n,
                         nume=self.citeste(baza + "device/model"))
                discuri[n] = d
        cmdline = self.citeste("proc/cmdline")
        montari = S._montari(self.radacina)
        refs = list(P.parametri(cmdline).values()) + [m[0] for m in montari]
        aliases = {}
        for ref in refs:
            if not ref.startswith("/dev/"):
                continue
            try:
                st = os.stat(self.cale(ref))
                if not stat.S_ISBLK(st.st_mode):
                    continue
                devno = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
                gasite = [p for p, d in partitii.items() if d["devno"] == devno]
                if len(gasite) == 1:
                    aliases[ref] = gasite[0]
            except OSError:
                continue
        return {"masina": S.model(self.radacina).get("machine", ""),
                "discuri": discuri, "partitii": partitii,
                "startup": [(n, f, b.decode("ascii", "strict")) for n, f, b in startup],
                "cmdline": cmdline, "aliases": aliases, "montari": montari}

    def liber(self, dosar):
        return shutil.disk_usage(dosar).free

    def pregateste(self, arhiva, plan, dosar):
        """Produce un ext4 complet pe PC/discul de lucru, inaintea oricarei scrieri tinta."""
        kernel = os.path.join(dosar, "kernel.bin")
        tar = os.path.join(dosar, "rootfs.tar.bz2")
        with zipfile.ZipFile(arhiva) as z:
            for membru, cale in ((plan["arhiva"]["kernel"], kernel), (plan["arhiva"]["rootfs"], tar)):
                with z.open(membru) as src, open(cale, "wb") as dst:
                    shutil.copyfileobj(src, dst, BLOC)
        image = os.path.join(dosar, "rootfs.ext4")
        with open(image, "wb") as f:
            f.truncate(plan["rootfs"]["octeti"])
        fs = plan["rootfs"]["fs"]
        # Profil fix compatibil cu nucleul placii 4.4.35; nu preluam
        # facilitatile noi din mke2fs.conf al sistemului care pregateste imaginea.
        features = "none,has_journal,ext_attr,resize_inode,dir_index,filetype,extent,sparse_super,large_file,uninit_bg,dir_nlink,extra_isize"
        args = ["mkfs.ext4", "-F", "-q", "-b", fs.get("BLOCK_SIZE", "4096"), "-I", "256", "-m", "0",
                "-O", features, "-E", "lazy_itable_init=0,lazy_journal_init=0", "-U", fs["UUID"]]
        if fs.get("LABEL"):
            args += ["-L", fs["LABEL"]]
        subprocess.run(args + [image], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, timeout=600)
        root = os.path.join(dosar, "sistem")
        os.mkdir(root)
        # Se monteaza numai fisierul privat nou creat, niciodata partitia tinta.
        # Astfel sursa NTFS poate pastra imaginea ext4 si copiile de revenire.
        try:
            subprocess.run(["mount", "-t", "ext4", "-o", "loop,nodev,nosuid,noexec", image, root],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
        except BaseException:
            # Un mount intrerupt poate fi deja efectuat. Nu stergem un dosar
            # despre care nu avem confirmarea demontarii.
            raise PastreazaDosar(_(RECUPERARE) % dosar)
        try:
            subprocess.run(["tar", "-xjf", tar, "--numeric-owner", "-C", root], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)
        finally:
            try:
                subprocess.run(["umount", root], check=True, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, timeout=30)
            except BaseException:
                raise PastreazaDosar(_(RECUPERARE) % dosar)
        subprocess.run(["e2fsck", "-fn", image], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, timeout=600)
        return kernel, image

    def deschide(self, partitie):
        if self.radacina:
            raise Refuz(_(REFUZ))  # probele de scriere cer IO injectat, niciun fallback real
        fd = os.open(partitie["dev"], os.O_RDWR | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0))
        try:
            st = os.fstat(fd)
            if not stat.S_ISBLK(st.st_mode) or "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev)) != partitie["devno"]:
                raise Refuz(_(REFUZ))
            import fcntl
            size = struct.unpack("Q", fcntl.ioctl(fd, _ioctlMarime(), b"\0" * 8))[0]
            if size != partitie["octeti"]:
                raise Refuz(_(REFUZ))
            return os.fdopen(fd, "r+b", buffering=0)
        except BaseException:
            os.close(fd)
            raise


def _resolva(ref, inv):
    if ref.startswith("/dev/"):
        return ref if ref in inv["partitii"] else inv.get("aliases", {}).get(ref, "")
    for k in ("UUID", "LABEL", "PARTUUID"):
        if ref.startswith(k + "="):
            gasite = [p for p, d in inv["partitii"].items() if d["fs"].get(k) == ref[len(k) + 1:]]
            return gasite[0] if len(gasite) == 1 else ""
    return ""


def _pereche(text, inv):
    st = _pm().citesteStartup(text.encode("ascii"))
    if not st or st.get("repetate"):
        raise Refuz(_(REFUZ))
    p = st["p"]
    m = re.fullmatch(r"usb[0-9]+\.sda([1-9][0-9]*)", st["tinta"])
    if not m or p.get("rootfstype") != "ext4" or "rootsubdir" in p or "rootwait" not in st["argumente"].split():
        raise Refuz(_(REFUZ))
    k, r = _resolva(p.get("kernel", ""), inv), _resolva(p.get("root", ""), inv)
    if not k or not r or k == r or k not in inv["partitii"] or r not in inv["partitii"]:
        raise Refuz(_(REFUZ))
    kd, rd = inv["partitii"][k], inv["partitii"][r]
    if kd["disc"] != rd["disc"] or kd["numar"] != int(m.group(1)):
        raise Refuz(_(REFUZ))
    # usbN.sdaP este numele incarcatorului, nu numele sdX atribuit de Linux.
    # Nu schimbam comanda incarcatorului si nu deducem usbN din sdX.
    if kd["fs"].get("TYPE", "") not in ("",) or rd["fs"].get("TYPE") != "ext4":
        raise Refuz(_(REFUZ))
    if rd["fs"].get("BLOCK_SIZE", "4096") not in ("1024", "2048", "4096"):
        raise Refuz(_(REFUZ))
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", rd["fs"].get("UUID", "")):
        raise Refuz(_(REFUZ))
    if kd["disc"] not in inv["discuri"]:
        raise Refuz(_(REFUZ))
    # O pereche nu poate acoperi fizic si alta partitie a aceluiasi disc.
    for dev, other in inv["partitii"].items():
        if dev in (k, r) or other["disc"] != kd["disc"]:
            continue
        for d in (kd, rd):
            if max(d["inceput"], other["inceput"]) < min(d["inceput"] + d["octeti"], other["inceput"] + other["octeti"]):
                raise Refuz(_(REFUZ))
    end = inv["discuri"][kd["disc"]]["octeti"]
    for d in (kd, rd):
        if d["inceput"] <= 0 or d["octeti"] <= 0 or d["inceput"] + d["octeti"] > end:
            raise Refuz(_(REFUZ))
    if max(kd["inceput"], rd["inceput"]) < min(kd["inceput"] + kd["octeti"], rd["inceput"] + rd["octeti"]):
        raise Refuz(_(REFUZ))
    return k, r


def _tinte(inv):
    if inv["masina"] not in MASINI:
        return []
    # Fara dovada sistemului pornit nu se autorizeaza o scriere.
    cmd = _pm().parametri(inv["cmdline"])
    activ = {_resolva(cmd.get(k, ""), inv) for k in ("root", "kernel", "userdataroot")}
    if not cmd.get("root") or not cmd.get("kernel"):
        return []
    if any(not _resolva(cmd[k], inv) for k in ("root", "kernel")):
        return []
    montate = {_resolva(m[0], inv) for m in inv["montari"]}
    if any(m[0].startswith("/dev/") and not _resolva(m[0], inv) for m in inv["montari"]):
        return []
    rez = []
    for loc, fisier, text in inv["startup"]:
        if not loc.isdigit() or not 7 <= int(loc) <= 24:
            continue
        try:
            k, r = _pereche(text, inv)
            if {k, r} & (activ | montate):
                continue
            # Nicio partitie nu poate apartine si altui slot, inclusiv 1-4.
            conflict = False
            for n, _f, t in inv["startup"]:
                if n == loc:
                    continue
                st = _pm().citesteStartup(t.encode("ascii"))
                if st:
                    refs = {_resolva(st["p"].get(x, ""), inv) for x in ("kernel", "root", "userdataroot")}
                    if {k, r} & refs:
                        conflict = True
            if conflict:
                continue
            kd, rd = inv["partitii"][k], inv["partitii"][r]
            disc = inv["discuri"][kd["disc"]]
            tinta = {"loc": loc, "disc": disc["disc"], "identitate": _semn(inv)}
            rez.append(dict(tinta=tinta, kernel=copy.deepcopy(kd), rootfs=copy.deepcopy(rd),
                            dispozitiv=copy.deepcopy(disc), startup=text,
                            nume=_(TINTA) % (loc, disc["disc"], k, r)))
        except (Refuz, ValueError, KeyError):
            continue
    return rez


def locuri(radacina=None, monteaza=None, io=None):
    try:
        inv = (io or IO(radacina)).inventar()
        tinte = _tinte(inv)
    except (OSError, ValueError, KeyError):
        tinte = []
    return {"disponibil": disponibil(radacina) if io is None else True,
            "bootoptions": True, "tinte": [dict(t["tinta"], nume=t["nume"]) for t in tinte],
            "locuri": [], "discuri": [], "stick": None, "acum": "", "liber": ""}


def randuri(stare):
    return []


def nota(stare):
    return _(ALEGE) + " " + _(PREGATIRE)


def publice(stare):
    return dict(stare, result=True, nota=nota(stare), randuri=[], pe_flash=False,
                lucrare=S.stareLucrare())


def pregatesteStick(disc, **kwargs):
    return False, _(PREGATIRE)


def _arhiva(cale, masina):
    if not os.path.isfile(cale) or not 0 < os.path.getsize(cale) <= MAX_ARHIVA:
        raise Refuz(_(ARHIVA))
    with zipfile.ZipFile(cale) as z:
        nume = z.namelist()
        if len(nume) != len(set(nume)) or len(nume) > MAX_FISIERE:
            raise Refuz(_(ARHIVA))
        ks = [n for n in nume if n.endswith("/kernel.bin") and n.split("/")[-2] == masina]
        if len(ks) != 1:
            raise Refuz(_(ARHIVA))
        k = ks[0]
        r = k.rsplit("/", 1)[0] + "/rootfs.tar.bz2"
        if r not in nume or z.getinfo(k).file_size > 32 * BLOC:
            raise Refuz(_(ARHIVA))
        b = z.read(k)
        if len(b) < 64:
            raise Refuz(_(ARHIVA))
        magic, crc, _t, size, _load, _entry, dcrc = struct.unpack(">7I", b[:28])
        if (magic != 0x27051956 or size != len(b) - 64 or not size or
                zlib.crc32(b[:4] + b"\0" * 4 + b[8:64]) & 0xffffffff != crc or
                zlib.crc32(b[64:]) & 0xffffffff != dcrc or b[28:31] != b"\x05\x02\x02"):
            raise Refuz(_(ARHIVA))
        if z.getinfo(r).file_size > MAX_ARHIVA:
            raise Refuz(_(ARHIVA))
        total, intrari, legaturi, modele = 0, {}, set(), []
        with z.open(r) as src, tarfile.open(fileobj=src, mode="r|bz2") as tf:
            for m in tf:
                n = m.name
                while n.startswith("./"):
                    n = n[2:]
                if n in ("", ".") and m.isdir():
                    continue
                if (len(intrari) >= MAX_FISIERE or n.startswith("/") or
                        any(x in ("", ".", "..") for x in n.split("/")) or n in intrari or
                        not (m.isfile() or m.isdir() or m.issym() or m.islnk() or m.ischr() or m.isblk() or m.isfifo())):
                    raise Refuz(_(ARHIVA))
                if m.islnk():
                    link = m.linkname.removeprefix("./")
                    if link.startswith("/") or ".." in link.split("/"):
                        raise Refuz(_(ARHIVA))
                if m.issym() or m.islnk():
                    legaturi.add(n)
                intrari[n] = ("fisier" if m.isfile() else "hard" if m.islnk() else "link" if m.issym() else "alt", m.linkname, m.mode)
                total += m.size if m.isfile() else 0
                if total > MAX_ARHIVA:
                    raise Refuz(_(ARHIVA))
                if n in ("etc/hdsatelit-model", "etc/image-version") and m.isfile():
                    if m.size > 65536:
                        raise Refuz(_(ARHIVA))
                    date = tf.extractfile(m).read().decode("utf-8", "strict")
                    for rand in date.splitlines():
                        cheie, sep, val = rand.partition("=")
                        if sep and cheie.strip() in ("machine", "machinebuild", "box_type"):
                            modele.append(val.strip().strip('"\''))
            # Niciun membru nu poate fi extras printr-un director legatura.
            for n in intrari:
                parti = n.split("/")
                if any("/".join(parti[:i]) in legaturi for i in range(1, len(parti))):
                    raise Refuz(_(ARHIVA))
        def obisnuit(n, vazute=None):
            vazute = set() if vazute is None else vazute
            if n in vazute or len(vazute) > 32 or n not in intrari:
                return False
            vazute.add(n)
            fel, link, mod = intrari[n]
            if fel == "fisier":
                return bool(mod & 0o111)
            if fel not in ("link", "hard"):
                return False
            tinta = posixpath.normpath(link.lstrip("/") if link.startswith("/") or fel == "hard" else posixpath.join(posixpath.dirname(n), link))
            return not tinta.startswith("../") and obisnuit(tinta, vazute)
        if not obisnuit("sbin/init") or not modele or any(m != masina for m in modele):
            raise Refuz(_(ARHIVA))
    return {"sha256": _hash(cale), "kernel": k, "rootfs": r,
            "uuid": _pm()._initramfsCuSemn(b[64:]),
            "kernel_octeti": len(b), "sistem_octeti": total, "fisiere": len(intrari)}


def planInstalare(sursa, loc="", setari=False, radacina=None, io=None):
    """Aceeasi intrare TV/web. Returneaza date noi, fara niciun efect pe tinta."""
    io = io or IO(radacina)
    tinta = sursa.get("tinta")
    if (sursa.get("intentia") != INTENTIE or sursa.get("fel") != "zip" or setari or
            not isinstance(tinta, dict) or not loc or tinta.get("loc") != str(loc) or
            not tinta.get("disc") or not tinta.get("identitate")):
        raise Refuz(_(ALEGE))
    inv = io.inventar()
    tinte = [t for t in _tinte(inv) if t["tinta"] == tinta]
    if len(tinte) != 1:
        raise Refuz(_(REFUZ))
    plan = tinte[0]
    plan["arhiva"] = _arhiva(sursa.get("cale", ""), inv["masina"])
    rootref = _pm().citesteStartup(plan["startup"].encode("ascii"))["p"]["root"]
    if rootref.startswith("LABEL=") or rootref.startswith("UUID=") and not plan["arhiva"]["uuid"]:
        # LABEL este recunoscut in inventar, dar nu este rezolvat de nucleul
        # placii fara un initramfs care dovedeste explicit acea capabilitate.
        raise Refuz(_(FARA_REZOLVARE))
    if (plan["arhiva"]["kernel_octeti"] > plan["kernel"]["octeti"] or
            plan["arhiva"]["sistem_octeti"] + plan["arhiva"]["fisiere"] * 8192 + 32 * BLOC > plan["rootfs"]["octeti"]):
        raise Refuz(_(SPATIU))
    return copy.deepcopy(plan)


def _copie(src, dst, octeti):
    src.seek(0)
    dst.seek(0)
    ramas = octeti
    while ramas:
        b = src.read(min(BLOC, ramas))
        if not b:
            raise OSError("citire incompleta")
        v = memoryview(b)
        while v:
            n = dst.write(v)
            if not n:
                raise OSError("scriere incompleta")
            v = v[n:]
        ramas -= len(b)
    dst.flush()
    os.fsync(dst.fileno())


def instaleaza(sursa, loc="", setari=False, radacina=None, io=None, dosar_lucru=None):
    io = io or IO(radacina)
    if not _scriere.acquire(False):
        return False, _(S.OCUPAT)
    dosar, pastreaza, deschise, copii, modificate = None, False, [], [], []
    try:
        plan = planInstalare(sursa, loc, setari, radacina, io)
        baza = dosar_lucru or os.path.dirname(os.path.abspath(sursa["cale"]))
        necesar = (plan["kernel"]["octeti"] + 2 * plan["rootfs"]["octeti"] +
                   os.path.getsize(sursa["cale"]) + 2 * plan["arhiva"]["sistem_octeti"] + 128 * BLOC)
        if io.liber(baza) < necesar:
            raise Refuz(_(SPATIU))
        dosar = tempfile.mkdtemp(prefix="hds-slot-extern-", dir=baza)
        # Arhiva privata elimina inlocuirea sursei intre validare si extragere.
        arhiva = os.path.join(dosar, "imagine.zip")
        shutil.copyfile(sursa["cale"], arhiva)
        if _hash(arhiva) != plan["arhiva"]["sha256"]:
            raise Refuz(_(ARHIVA))
        kernel, root = io.pregateste(arhiva, plan, dosar)
        for p, image in ((plan["kernel"], kernel), (plan["rootfs"], root)):
            if not 0 < os.path.getsize(image) <= p["octeti"] or image == root and os.path.getsize(image) != p["octeti"]:
                raise Refuz(_(SPATIU))
        # Chiar inainte de deschidere: toate identitatile, FS, slotul activ,
        # schema si arhiva. Apoi din nou dupa copii, chiar inainte de scriere.
        if planInstalare(sursa, loc, setari, radacina, io) != plan:
            raise Refuz(_(REFUZ))
        for p in (plan["kernel"], plan["rootfs"]):
            f = io.deschide(p)
            deschise.append(f)
            cale = os.path.join(dosar, "copie-%d.bin" % len(copii))
            with open(cale, "w+b") as dst:
                _copie(f, dst, p["octeti"])
            copii.append(cale)
        if planInstalare(sursa, loc, setari, radacina, io) != plan:
            raise Refuz(_(REFUZ))
        inv_inainte = io.inventar()
        if _semn(inv_inainte) != plan["tinta"]["identitate"]:
            raise Refuz(_(REFUZ))
        jurnal = os.path.join(dosar, "revenire.json")
        with open(jurnal, "w", encoding="utf-8") as f:
            json.dump({"plan": plan, "copii": copii,
                       "sha256": [_hash(c) for c in copii]}, f, ensure_ascii=True)
            f.flush()
            os.fsync(f.fileno())
        # Sistemul intai; nucleul abia cand sistemul este complet.
        for i, image in ((1, root), (0, kernel)):
            if io.inventar() != inv_inainte:
                raise Refuz(_(REFUZ))
            modificate.append(i)
            with open(image, "rb") as src:
                _copie(src, deschise[i], os.path.getsize(image))
            with open(image, "rb") as src:
                deschise[i].seek(0)
                for b in iter(lambda: src.read(BLOC), b""):
                    if deschise[i].read(len(b)) != b:
                        raise OSError("verificare scriere")
        return True, _(GATA) % loc
    except BaseException as e:
        if modificate:
            try:
                # Nu scriem pe un dispozitiv nou dupa scoaterea celui initial.
                if io.inventar() != inv_inainte:
                    raise Refuz(_(REFUZ))
                for i in reversed(modificate):
                    with open(copii[i], "rb") as src:
                        _copie(src, deschise[i], os.path.getsize(copii[i]))
                    deschise[i].seek(0)
                    h = hashlib.sha256()
                    for b in iter(lambda: deschise[i].read(BLOC), b""):
                        h.update(b)
                    if h.hexdigest() != _hash(copii[i]):
                        raise OSError("verificare revenire")
            except Exception:
                pastreaza = True
                return False, _(RECUPERARE) % dosar
            return False, _(ESUAT)
        if isinstance(e, PastreazaDosar):
            pastreaza = True
        return False, str(e) if isinstance(e, Refuz) else _(ARHIVA)
    finally:
        try:
            for f in deschise:
                try:
                    f.close()
                except OSError:
                    pastreaza = True
            if dosar and not pastreaza:
                shutil.rmtree(dosar, ignore_errors=True)
        finally:
            _scriere.release()
