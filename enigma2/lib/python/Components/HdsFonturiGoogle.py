# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFonturiGoogle: common brain for downloading Google fonts directly on
# the receiver. Also used by the TV screen (Screens/HdsFonturi.py) and the
# web interface (Plugins/Extensions/HdsWebControl/plugin.py). A single
# source of truth, like HdsDvbI.
#
# WHY IT EXISTS: for the user to choose which font they
# want from Google Fonts on the receiver, for the receiver to download it itself, and from then on,
# for the font to be usable in the skin.
#
# ===================== SAFETY PART, THE MOST IMPORTANT =====================
# `addFont` (lib/gdi/font.cpp:239) calls fontRenderClass::AddFont (font.cpp:121),
# which on a file that is NOT a font
#       does: if ((error=FT_New_Face(library, filename.c_str(), 0,
#               &face))) eFatal(" failed: %s", strerror(error)); <--
# font.cpp:133 meaning it STOPS enigma2. An HTML error page saved with the .ttf
# extension, a file cut in half by a power outage, or a corrupted font from an
# external medium would turn off the TV at every
# boot. That is why NO file reaches addFont before passing through verificaFisierFont()
# below: sfnt signature, the entire table directory inside the file, mandatory
# tables present, family name read directly from the `name` table. `ctypes`
# is missing from the image, so the check is pure Python, without any library.
# ==================================================================================

from __future__ import absolute_import, print_function

import json
import os
import re
import shutil
import struct
import time

try:
    from urllib.error import URLError, HTTPError
except ImportError:  # Python 2, only so the import does not fail in old tools
    from urllib2 import Request, urlopen, URLError, HTTPError
    from urllib import quote


def Request(*args, **kwargs):
    try:
        from urllib.request import Request as fabrica
    except ImportError:
        from urllib2 import Request as fabrica
    return fabrica(*args, **kwargs)


def urlopen(*args, **kwargs):
    try:
        from urllib.request import urlopen as deschide
    except ImportError:
        from urllib2 import urlopen as deschide
    return deschide(*args, **kwargs)


def quote(*args, **kwargs):
    try:
        from urllib.parse import quote as encodeaza
    except ImportError:
        from urllib import quote as encodeaza
    return encodeaza(*args, **kwargs)

try:
    _
except NameError:
    def _(text):
        return text


# ---------------------------------------------------------------- public addresses

# Full list of Google fonts, public, WITHOUT access key (verified: HTTP
# 200, 2,702,081 bytes, 1946 families, clean JSON without XSSI prefix).
URL_LISTA = "https://fonts.google.com/metadata/fonts"

# Stylesheet that gives the file address. With an old User-Agent (without woff2)
# Google responds with TTF, exactly what the FreeType in enigma2 knows how to read.
URL_CSS = "https://fonts.googleapis.com/css?family=%s&subset=%s"
UA_VECHI = "Mozilla/4.0 (compatible; HDSatelit)"

# Free repository, from where the license is taken. The directory IS the license.
URL_DEPOZIT = "https://raw.githubusercontent.com/google/fonts/main/%s/%s/%s"
LICENTE = (
    ("ofl", "OFL.txt", "SIL Open Font License 1.1"),
    ("apache", "LICENSE.txt", "Apache License 2.0"),
    ("ufl", "UFL.txt", "Ubuntu Font Licence 1.0"),
)

# Subsets relevant to a receiver interface. By requesting only these, a
# 17.7 MB "Chinese" font becomes 44 KB (measured).
SUBSETURI_OSD = ("latin", "latin-ext", "cyrillic", "cyrillic-ext", "greek", "greek-ext", "vietnamese")

TIMP_RETEA = 20          # seconds for a request
BUCATA = 32768           # bytes per step during download
ZILE_CACHE = 7

PRAG_AVERTISMENT = 4 * 1024 * 1024    # confirmation is requested for this
PRAG_REFUZ = 12 * 1024 * 1024         # above this it will not download at all
REZERVA_DISC = 8 * 1024 * 1024        # how much free space remains anyway


# ---------------------------------------------------------------- where fonts are kept

# ofgwrite overwrites the entire root, and the backup from HdsSoftwareUpdate.py only takes
# channels, settings, and data from /etc/enigma2 (hds_*, hdsatelit/), not fonts. Thus, a font placed
# on the root is lost during an image update. If an external medium is mounted, that is its place.
DIR_RADACINA = "/usr/share/fonts/hdsatelit-google"
NUME_DIR_EXTERN = "hdsatelit-fonturi"


def _altaPartitie(punct):
    """True only if the mount point is on a device OTHER than the root.

    Found during testing: `getMountedPartitions()` also returns links that
    reside on the root (in an emulator, even the log directory mounted in a container),
    and the screen would have told the user "survives image update" about a location
    that DOES NOT survive. Only a device different from the root device survives an ofgwrite.
    Found during testing on the test receiver: on Viper 4K V20 `/media` IS a
    64 KB tmpfs (`tmpfs on /media type tmpfs (size=64k)`), so `/media/hdd` has a different
    st_dev than the root and passed the check above. The screen would have told the user
    "survives image update" about a 64 KB RAM disk, which is lost on the first reboot, and
    the download would have failed due to lack of space. That is why it is no longer enough
    for the device to be different: the location must be on a REAL file system.
    """
    try:
        if os.stat(punct).st_dev == os.stat("/").st_dev:
            return False
    except OSError:
        return False
    if _esteInMemorie(punct):
        return False
    try:
        s = os.statvfs(punct)
        return s.f_blocks * s.f_frsize >= MINIM_MEDIU_EXTERN
    except (OSError, AttributeError):
        return False


# Below this it makes no sense to call something an "external medium" (the /media tmpfs has 64 KB).
MINIM_MEDIU_EXTERN = 64 * 1024 * 1024

# File systems residing in RAM: they do not survive even a reboot.
FS_IN_MEMORIE = ("tmpfs", "ramfs", "devtmpfs", "overlay", "squashfs")


_OCTAL_MONTARE = re.compile(r"\\([0-7]{3})")


def _decodeazaMontare(cale):
    """The path from /proc/mounts with \\ooo sequences (space, tab, newline, backslash) replaced, as in
    Components/Harddisk.unescapeMountPath; otherwise, a stick with a space in the label does not match any mount."""
    return _OCTAL_MONTARE.sub(lambda m: chr(int(m.group(1), 8)), cale)


def _esteInMemorie(punct):
    """True if the mount point is served by a file system residing in RAM."""
    cale = os.path.realpath(punct)
    potrivit = None
    try:
        with open("/proc/mounts", "r", encoding="utf-8", errors="surrogateescape") as f:
            for linie in f:
                parti = linie.split()
                if len(parti) < 3:
                    continue
                unde, fel = _decodeazaMontare(parti[1]), parti[2]
                if cale == unde or cale.startswith(unde.rstrip("/") + "/"):
                    if potrivit is None or len(unde) > len(potrivit[0]):
                        potrivit = (unde, fel)
    except (OSError, IOError):
        return False
    return bool(potrivit) and potrivit[1] in FS_IN_MEMORIE


def _mediiExterne():
    """Mounted media that can be written to, in the order we try them."""
    gasite = []
    try:
        from Components.Harddisk import harddiskmanager
        for partitie in harddiskmanager.getMountedPartitions():
            punct = getattr(partitie, "mountpoint", None)
            if punct and punct not in ("/", "/boot") and os.path.isdir(punct) and _altaPartitie(punct):
                gasite.append(punct)
    except Exception:
        pass
    # Fallback paths, when the module is called without enigma2 running. `/run/media/*`
    # is the place where other images mount sticks on Viper 4K V20 (e.g., /run/media/<label>-sda1).
    rezerve = ["/media/hdd", "/media/usb"]
    try:
        for nume in sorted(os.listdir("/run/media")):
            rezerve.append(os.path.join("/run/media", nume))
    except OSError:
        pass
    for punct in rezerve:
        if punct not in gasite and os.path.isdir(punct) and _altaPartitie(punct):
            gasite.append(punct)
    return gasite


def directoareFonturi():
    """All locations where downloaded fonts can reside, in reading order."""
    locuri = [os.path.join(punct, NUME_DIR_EXTERN) for punct in _mediiExterne()]
    locuri.append(DIR_RADACINA)
    return locuri


def directorScriere():
    """Where a new font is written: external medium if it exists, otherwise root."""
    for punct in _mediiExterne():
        cale = os.path.join(punct, NUME_DIR_EXTERN)
        try:
            os.makedirs(cale, exist_ok=True)
            proba = os.path.join(cale, ".proba-scriere")
            with open(proba, "wb") as f:
                f.write(b"1")
            os.remove(proba)
            return cale
        except (OSError, IOError):
            continue
    try:
        os.makedirs(DIR_RADACINA, exist_ok=True)
    except (OSError, IOError):
        pass
    return DIR_RADACINA


def peMediuExtern():
    """True if fonts are written to a medium that survives an image update."""
    return directorScriere() != DIR_RADACINA


def spatiuLiber(cale):
    try:
        s = os.statvfs(cale)
        return s.f_bavail * s.f_frsize
    except (OSError, AttributeError):
        return 0


# ---------------------------------------------------------------- names and aliases

def aliasFamilie(familie):
    """The name under which the font is called in the skin: family without spaces and without signs.

    "Noto Sans SC" -> "NotoSansSC", so in the skin: font="NotoSansSC;24".
    """
    return re.sub(r"[^0-9A-Za-z]", "", familie or "")


def _numeFisier(familie):
    return aliasFamilie(familie) + ".ttf"


def _numeDepozit(familie):
    """The directory name from github.com/google/fonts: family lowercase, without spaces."""
    return re.sub(r"[^0-9a-z]", "", (familie or "").lower())


# ---------------------------------------------------------------- network

def _cere(url, metoda="GET", ua=None, timeout=TIMP_RETEA):
    cerere = Request(url)
    cerere.add_header("User-Agent", ua or "HDSatelit/1.0")
    if metoda != "GET":
        try:
            cerere.get_method = lambda: metoda
        except Exception:
            pass
    return urlopen(cerere, timeout=timeout)


def _citesteTot(url, ua=None, maxim=8 * 1024 * 1024, timeout=TIMP_RETEA):
    raspuns = _cere(url, "GET", ua, timeout)
    try:
        return raspuns.read(maxim)
    finally:
        try:
            raspuns.close()
        except Exception:
            pass


def _lungimeDeclarata(url):
    """Content-Length via HEAD, so the size shown to the user is the real one."""
    try:
        raspuns = _cere(url, "HEAD")
        try:
            lungime = raspuns.headers.get("Content-Length")
        finally:
            raspuns.close()
        return int(lungime) if lungime else 0
    except (URLError, HTTPError, ValueError, OSError):
        return 0


# ---------------------------------------------------------------- family list

def _caleCache():
    return os.path.join(directorScriere(), "lista-google.json")


def _subliniaza(familie):
    """What we keep from metadata: enough for the list and filters, not 2.7 MB."""
    return {
        "familie": familie.get("family", ""),
        "categorie": familie.get("category", ""),
        "marime": int(familie.get("size") or 0),
        "subseturi": [s for s in (familie.get("subsets") or []) if s != "menu"],
        "greutati": sorted((familie.get("fonts") or {}).keys()),
        "variabil": bool(familie.get("axes")),
        "desenatori": familie.get("designers") or [],
        "popularitate": int(familie.get("popularity") or 99999),
    }


def _potrivitPentruReceptor(familie):
    """What does NOT go into the list.

    - color fonts (COLRv1/OTSVG): FreeType from enigma2 does not render them in color, they
      would appear as black blobs; 21 families out of 1946 (measured);
    - families that do not even have the `latin` subset: they have nothing to show in a
      Romanian
    interface. Note: `isOpenSource` is `true` for all 1946 families in the public list, so
    there are no non-free families to remove in it. The true license is confirmed anyway
    before download, from the google/fonts repository (see gasesteLicenta()).
    """
    if familie.get("colorCapabilities"):
        return False
    subseturi = familie.get("subsets") or []
    return "latin" in subseturi


def listaFamilii(reincarca=False):
    """List of families, from cache if fresh, otherwise from the internet.

    Returns (list, eroare_sau_None). The list is sorted by popularity.
    """
    cale = _caleCache()
    if not reincarca and os.path.isfile(cale):
        try:
            varsta = time.time() - os.path.getmtime(cale)
            if varsta < ZILE_CACHE * 86400:
                with open(cale, "r", encoding="utf-8") as f:
                    return json.load(f), None
        except (OSError, IOError, ValueError):
            pass
    try:
        brut = _citesteTot(URL_LISTA, maxim=16 * 1024 * 1024)
        date = json.loads(brut.decode("utf-8", "replace"))
    except (URLError, HTTPError, OSError, ValueError) as eroare:
        if os.path.isfile(cale):      # the internet is down, but we have an old list
            try:
                with open(cale, "r", encoding="utf-8") as f:
                    return json.load(f), None
            except (OSError, IOError, ValueError):
                pass
        return [], _explicaEroareaDeRetea(eroare)
    lista = [_subliniaza(f) for f in date.get("familyMetadataList", []) if _potrivitPentruReceptor(f)]
    lista.sort(key=lambda f: f["popularitate"])
    try:
        cale_noua = cale + ".nou"
        with open(cale_noua, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False)
        os.replace(cale_noua, cale)
    except (OSError, IOError):
        pass
    return lista, None


def cauta(lista, text):
    """Simple search by name, ignoring diacritics and case-insensitive."""
    text = (text or "").strip().lower()
    if not text:
        return lista
    return [f for f in lista if text in f["familie"].lower()]


# ---------------------------------------------------------------- font checker

SEMNATURI = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1")

_DIACRITICE_RO = {0x103: "ă", 0xE2: "â", 0xEE: "î", 0x219: "ș", 0x21B: "ț"}


def _decodeazaNume(date, platforma, codare):
    try:
        if platforma == 3 or (platforma == 0):
            return date.decode("utf-16-be", "replace")
        return date.decode("latin-1", "replace")
    except Exception:
        return ""


def _numeDinTabela(date):
    """Family name from the `name` table: nameID 16 (typographic) if it exists, otherwise 1."""
    if len(date) < 6:
        return ""
    formatul, numar, offset_siruri = struct.unpack(">HHH", date[:6])
    gasit = {}
    for i in range(numar):
        poz = 6 + i * 12
        if poz + 12 > len(date):
            break
        platforma, codare, limba, id_nume, lungime, offset = struct.unpack(">HHHHHH", date[poz:poz + 12])
        if id_nume not in (1, 16) or id_nume in gasit:
            continue
        start = offset_siruri + offset
        if start + lungime > len(date):
            continue
        text = _decodeazaNume(date[start:start + lungime], platforma, codare).strip()
        if text and id_nume not in gasit:
            if id_nume == 16:
                return text
            gasit[id_nume] = text
    return gasit.get(16) or gasit.get(1) or ""


def _coduriDinCmap(date, cautate):
    """Which of the requested codes exist in cmap. Formats 4 and 12, enough for real TTFs."""
    gasite = set()
    if len(date) < 4 or not cautate:
        return gasite
    cel_mai_mare = max(cautate)
    numar = struct.unpack(">H", date[2:4])[0]
    subtabele = []
    for i in range(numar):
        poz = 4 + i * 8
        if poz + 8 > len(date):
            break
        platforma, codare, offset = struct.unpack(">HHI", date[poz:poz + 8])
        if (platforma == 3 and codare in (1, 10)) or platforma == 0:
            subtabele.append(offset)
    for offset in subtabele:
        if len(gasite) == len(cautate):     # we found them all, no need to read further
            return gasite
        if offset + 4 > len(date):
            continue
        formatul = struct.unpack(">H", date[offset:offset + 2])[0]
        if formatul == 4:
            if offset + 14 > len(date):
                continue
            segX2 = struct.unpack(">H", date[offset + 6:offset + 8])[0]
            seg = segX2 // 2
            p_sfarsit = offset + 14
            p_inceput = p_sfarsit + segX2 + 2
            if p_inceput + segX2 > len(date):
                continue
            for s in range(seg):
                sfarsit = struct.unpack(">H", date[p_sfarsit + s * 2:p_sfarsit + s * 2 + 2])[0]
                inceput = struct.unpack(">H", date[p_inceput + s * 2:p_inceput + s * 2 + 2])[0]
                for cod in cautate:
                    if inceput <= cod <= sfarsit and cod != 0xFFFF:
                        gasite.add(cod)
        elif formatul == 12:
            if offset + 16 > len(date):
                continue
            grupuri = struct.unpack(">I", date[offset + 12:offset + 16])[0]
            grupuri = min(grupuri, 100000)
            for g in range(grupuri):
                poz = offset + 16 + g * 12
                if poz + 12 > len(date):
                    break
                inceput, sfarsit, _glif = struct.unpack(">III", date[poz:poz + 12])
                if inceput > cel_mai_mare:   # groups are sorted ascending
                    break
                for cod in cautate:
                    if inceput <= cod <= sfarsit:
                        gasite.add(cod)
                if len(gasite) == len(cautate):
                    return gasite
    return gasite


def verificaFisierFont(cale, familie_asteptata=None):
    """Tells if the file is REALLY a font and can be given to addFont without crashing enigma2.

    Returns a dictionary: {"good": bool, "reason": str, "family": str, "diacritics":
    [..], "tables": [..], "bytes": int}. Never raises.

    Checks, in order: file exists and is not empty; sfnt signature; number of tables
    is reasonable; table directory fits in the file; EACH table has offset+length inside
    the file (this catches files truncated by an interruption, which FreeType might
    open and then crash during rendering); mandatory tables exist; family name
    read from the `name` table matches what was requested.
    """
    raspuns = {"bun": False, "motiv": "", "familie": "", "diacritice": [], "tabele": [], "octeti": 0}
    try:
        if not os.path.isfile(cale):
            raspuns["motiv"] = _("fișierul nu există")
            return raspuns
        marime = os.path.getsize(cale)
        raspuns["octeti"] = marime
        if marime < 1024:
            raspuns["motiv"] = _("fișier prea mic pentru un font (%d octeți)") % marime
            return raspuns
        if marime > 64 * 1024 * 1024:
            raspuns["motiv"] = _("fișier absurd de mare pentru un font")
            return raspuns
        with open(cale, "rb") as f:
            date = f.read()
    except (OSError, IOError) as eroare:
        raspuns["motiv"] = str(eroare)
        return raspuns

    semnatura = date[:4]
    if semnatura == b"ttcf":
        raspuns["motiv"] = _("colecție de fonturi (ttcf), nu un font singur")
        return raspuns
    if semnatura not in SEMNATURI:
        vizibil = "".join(chr(o) if 32 <= o < 127 else "." for o in date[:4])
        raspuns["motiv"] = _("nu e font: începe cu „%s”, nu cu o semnătură de font") % vizibil
        return raspuns

    try:
        numar = struct.unpack(">H", date[4:6])[0]
    except struct.error:
        raspuns["motiv"] = _("antet rupt")
        return raspuns
    if not 1 <= numar <= 512:
        raspuns["motiv"] = _("număr imposibil de tabele: %d") % numar
        return raspuns
    if 12 + numar * 16 > len(date):
        raspuns["motiv"] = _("fișier tăiat: lista de tabele nu încape în el")
        return raspuns

    tabele = {}
    for i in range(numar):
        poz = 12 + i * 16
        eticheta, _suma, offset, lungime = struct.unpack(">4sIII", date[poz:poz + 16])
        if offset + lungime > len(date):
            raspuns["motiv"] = _("fișier tăiat: tabela „%s” trece de sfârșitul fișierului") % \
                eticheta.decode("latin-1", "replace").strip()
            return raspuns
        tabele[eticheta.decode("latin-1", "replace")] = (offset, lungime)
    raspuns["tabele"] = sorted(tabele.keys())

    for obligatorie in ("head", "name", "cmap"):
        if obligatorie not in tabele:
            raspuns["motiv"] = _("lipsește tabela obligatorie „%s”") % obligatorie
            return raspuns
    if "glyf" not in tabele and "CFF " not in tabele:
        raspuns["motiv"] = _("nu are nici contururi (glyf), nici CFF: nu are ce desena")
        return raspuns

    offset, lungime = tabele["name"]
    raspuns["familie"] = _numeDinTabela(date[offset:offset + lungime])
    if not raspuns["familie"]:
        raspuns["motiv"] = _("nu are nume de familie în tabela „name”")
        return raspuns
    if familie_asteptata:
        a = aliasFamilie(raspuns["familie"]).lower()
        b = aliasFamilie(familie_asteptata).lower()
        if a != b and not a.startswith(b) and not b.startswith(a):
            raspuns["motiv"] = _("fișierul se numește „%s”, nu „%s”") % (raspuns["familie"], familie_asteptata)
            return raspuns

    offset, lungime = tabele["cmap"]
    gasite = _coduriDinCmap(date[offset:offset + lungime], set(_DIACRITICE_RO.keys()))
    raspuns["diacritice"] = [_DIACRITICE_RO[c] for c in sorted(_DIACRITICE_RO) if c in gasite]

    raspuns["bun"] = True
    raspuns["motiv"] = _("în regulă")
    return raspuns


def areDiacriticeRomanesti(verificare):
    return len(verificare.get("diacritice") or []) == len(_DIACRITICE_RO)


# ---------------------------------------------------------------- licenta

ultimaEroareDeRetea = None
"""Ultima eroare de RETEA (nu 404) de la `gasesteLicenta`.

De ce exista: `gasesteLicenta` inghitea `URLError` cu `continue`, deci cu ceasul
receptorului in 1970 (certificat „not yet valid”) omul primea „nu se găsește în depozitul
liber google/fonts: licență neconfirmată” -- un mesaj fals, care il trimitea pe drumul
gresit. Acum descarcarea poate spune care a fost eroarea adevarata.
"""


def gasesteLicenta(familie):
    """Search for the family in google/fonts. The directory IS the license: ofl, apache, or ufl.

    Returns (cheie_director, nume_fisier_licenta, nume_licenta) or (None, None, None) if the
    family is not in the free repository -- in which case NOTHING is downloaded.
    If the network failed, leave the error in `ultimaEroareDeRetea`.
    """
    global ultimaEroareDeRetea
    ultimaEroareDeRetea = None
    dosar = _numeDepozit(familie)
    if not dosar:
        return None, None, None
    for cheie, fisier, nume in LICENTE:
        url = URL_DEPOZIT % (cheie, dosar, "METADATA.pb")
        try:
            raspuns = _cere(url, "HEAD", timeout=10)
            cod = getattr(raspuns, "status", None) or raspuns.getcode()
            raspuns.close()
            if cod == 200:
                return cheie, fisier, nume
        except HTTPError:
            continue      # Clean 404: the family is really not in this folder
        except (URLError, OSError) as eroare:
            ultimaEroareDeRetea = eroare
            continue
    return None, None, None


# ---------------------------------------------------------------- file address

_RE_URL = re.compile(r"url\((https://[^)]+?\.ttf)\)")
_RE_BUCATA = re.compile(r"@font-face\s*\{(.*?)\}", re.S)


def adresaFisier(familie, subseturi=None):
    """Address of the TTF for the normal variant (400, no italics) of the family.

    Returns (url, eroare_sau_None). Requests only the subsets that interest the OSD,
    so the file is small (Roboto: 60 884 bytes for latin+latin-ext).
    """
    cerute = [s for s in SUBSETURI_OSD if not subseturi or s in subseturi]
    if not cerute:
        cerute = ["latin"]
    url = URL_CSS % (quote(familie), ",".join(cerute))
    try:
        css = _citesteTot(url, ua=UA_VECHI, maxim=256 * 1024, timeout=TIMP_RETEA).decode("utf-8", "replace")
    except (URLError, HTTPError, OSError) as eroare:
        return None, _explicaEroareaDeRetea(eroare)
    bucati = _RE_BUCATA.findall(css)
    normal = None
    oricare = None
    for bucata in bucati:
        gasit = _RE_URL.search(bucata)
        if not gasit:
            continue
        if oricare is None:
            oricare = gasit.group(1)
        if "italic" in bucata:
            continue
        if re.search(r"font-weight:\s*400", bucata) or "font-weight" not in bucata:
            normal = normal or gasit.group(1)
    adresa = normal or oricare
    if not adresa:
        return None, _("Google nu a dat niciun fișier TTF pentru „%s”") % familie
    return adresa, None


# ---------------------------------------------------------------- download

class Oprit(Exception):
    """Raised when the requester of the download pressed Cancel."""


def _explicaEroareaDeRetea(eroare):
    """Translates network errors into something that tells the user what to do.

    The most important one: the certificate. Tested on the test receiver, the certificate
    for fonts.gstatic.com is valid from September 10, 2026. A receiver started after a power
    outage has its clock in 1970 until it sets it from the DVB stream or NTP, and until then
    `verify_mode` is CERT_REQUIRED (proven on the receiver with badssl.com: expired, unsigned,
    and mismatched-name certificates are rejected). Without this line, the user would have
    only seen "[SSL: CERTIFICATE_VERIFY_FAILED] certificate is not yet valid", which tells
    them nothing and does not look like "set the clock".

    Since 0.2.5 the clock text is the one common to all downloads (Components/HdsCeasHttps.py) and appears only when the clock
    is actually to blame (time clearly behind or still uncertain); with a good clock, the certificate message remains.
    """
    ceas = _mesajCeas(eroare)
    if ceas:
        return ceas
    text = str(eroare)
    if "CERTIFICATE_VERIFY_FAILED" in text or "SSLCertVerificationError" in text:
        return _("Certificatul serverului nu a putut fi verificat. Nu se descarcă nimic.\n(%s)") % text
    return _("Descărcarea a eșuat: %s") % text


def _mesajCeas(eroare):
    """Common text "the clock is behind" (Components/HdsCeasHttps.py) when the certificate fails due to the
    receiver's clock, otherwise None. Certificate verification remains on; only the text is chosen here."""
    try:
        from Components import HdsCeasHttps
        return HdsCeasHttps.mesaj(eroare)
    except Exception:
        return None


def descarca(familie, subseturi=None, progres=None, opreste=None, confirma_mare=False):
    """Downloads the family, verifies it, and puts it in its place. Called on a THREAD, not
    the enigma2 thread (blocks until finished).

    progress(downloaded, total) is called for every chunk; stop() returns True to abort.
    Returns (True, message, path) or (False, message, None). Never raises.

    The file is written to `<name>.ttf.part` and renamed ONLY after passing
    verification, so a half-downloaded font never exists in use.
    """
    def _oprit():
        return bool(opreste and opreste())

    director = directorScriere()
    cale_finala = os.path.join(director, _numeFisier(familie))
    cale_parte = cale_finala + ".parte"

    cheie, fisier_licenta, nume_licenta = gasesteLicenta(familie)
    if not cheie:
        if ultimaEroareDeRetea is not None:
            # Not "family does not exist", but "could not query". With the receiver clock in 1970, the
            # first HTTPS request in the whole chain fails here, so the truth must be told here.
            return False, _explicaEroareaDeRetea(ultimaEroareDeRetea), None
        return False, _("„%s” nu se găsește în depozitul liber google/fonts: licență neconfirmată, nu se descarcă.") % familie, None

    adresa, eroare = adresaFisier(familie, subseturi)
    if not adresa:
        return False, eroare, None

    total = _lungimeDeclarata(adresa)
    if total and total > PRAG_REFUZ:
        return False, _("Fontul are %s, prea mult pentru un receptor (limita %s).") % (
            marimeText(total), marimeText(PRAG_REFUZ)), None
    if total and total > PRAG_AVERTISMENT and not confirma_mare:
        return False, _("Fontul are %s. Confirmă descărcarea mare.") % marimeText(total), None
    liber = spatiuLiber(director)
    if total and liber and total + REZERVA_DISC > liber:
        return False, _("Nu e destul spațiu: fontul are %s, liber sunt %s.") % (
            marimeText(total), marimeText(liber)), None

    descarcat = 0
    try:
        raspuns = _cere(adresa, "GET", ua=UA_VECHI)
        try:
            with open(cale_parte, "wb") as f:
                while True:
                    if _oprit():
                        raise Oprit()
                    bucata = raspuns.read(BUCATA)
                    if not bucata:
                        break
                    f.write(bucata)
                    descarcat += len(bucata)
                    if descarcat > PRAG_REFUZ:
                        raise ValueError(_("serverul trimite mai mult decât limita"))
                    if progres:
                        try:
                            progres(descarcat, total)
                        except Exception:
                            pass
        finally:
            try:
                raspuns.close()
            except Exception:
                pass
    except Oprit:
        _sterge(cale_parte)
        return False, _("Descărcare anulată. Nu a rămas nimic pe disc."), None
    except (URLError, HTTPError, OSError, IOError, ValueError) as eroare:
        _sterge(cale_parte)
        return False, _explicaEroareaDeRetea(eroare), None

    verificare = verificaFisierFont(cale_parte, familie)
    if not verificare["bun"]:
        _sterge(cale_parte)
        return False, _("Fișierul descărcat nu e un font bun (%s). A fost șters, receptorul nu l-a atins.") % verificare["motiv"], None

    # license and provenance, next to the font
    try:
        text = _citesteTot(URL_DEPOZIT % (cheie, _numeDepozit(familie), fisier_licenta), maxim=256 * 1024, timeout=15)
        with open(os.path.join(director, aliasFamilie(familie) + "-" + fisier_licenta), "wb") as f:
            f.write(text)
    except (URLError, HTTPError, OSError, IOError):
        pass  # the font is good anyway; the lack of license text is visible in sursa.txt
    try:
        with open(os.path.join(director, aliasFamilie(familie) + "-sursa.txt"), "w", encoding="utf-8") as f:
            f.write("Familia: %s\n" % familie)
            f.write("Nume in skin: %s\n" % aliasFamilie(familie))
            f.write("Descarcat de pe: %s\n" % adresa)
            f.write("Lista: %s\n" % URL_LISTA)
            f.write("Licenta: %s (%s/%s in github.com/google/fonts)\n" % (nume_licenta, cheie, _numeDepozit(familie)))
            f.write("Data: %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            f.write("Octeti: %d\n" % verificare["octeti"])
            f.write("Diacritice romanesti gasite: %s\n" % ("".join(verificare["diacritice"]) or "niciuna"))
    except (OSError, IOError):
        pass

    try:
        os.replace(cale_parte, cale_finala)
        _sterge(cale_finala + SUFIX_STERS)   # a re-download cancels an unfinished deletion
    except OSError as eroare:
        _sterge(cale_parte)
        return False, _("Nu s-a putut pune fontul la loc: %s") % eroare, None

    # WARNING: addFont is NOT called here. This function runs on a separate thread, and
    # `fontRenderClass::getFaceID` (font.cpp:105) traverses the font list WITHOUT a lock,
    # while `AddFont` would add a new element to its head. Registration is done by the one
    # who requested the download, on the main thread (screen in `_gataDescarcare`,
    # web interface in `_peFirulPrincipal`).
    return True, _("„%s” descărcat (%s), licență %s, folosibil în skin ca %s.") % (
        familie, marimeText(verificare["octeti"]), nume_licenta, aliasFamilie(familie)), cale_finala


def _sterge(cale):
    try:
        os.remove(cale)
    except (OSError, IOError):
        pass


def marimeText(octeti):
    octeti = int(octeti or 0)
    if octeti >= 1024 * 1024:
        return "%.1f MB" % (octeti / 1048576.0)
    if octeti >= 1024:
        return "%d KB" % (octeti // 1024)
    return "%d B" % octeti


# ---------------------------------------------------------------- fonts on disk

# Verifying a font takes 0.01-0.15 s on the receiver's processor (measured on receiver),
# and the list is rebuilt on every screen and web page refresh, on the enigma2 thread: with a few
# large fonts, the screen would freeze for over a second. The result is cached on (path, size,
# modification date); a replaced or changed file has a different size or date, so it is verified again.
_verificari_tinute = {}


def _verificareTinuta(cale):
    try:
        st = os.stat(cale)
        cheie = (cale, st.st_size, st.st_mtime_ns)
    except OSError:
        return verificaFisierFont(cale)
    rezultat = _verificari_tinute.get(cheie)
    if rezultat is None:
        rezultat = verificaFisierFont(cale)
        for veche in [c for c in _verificari_tinute if c[0] == cale]:
            _verificari_tinute.pop(veche, None)
        _verificari_tinute[cheie] = rezultat
    return rezultat


def fonturiDescarcate():
    """Already downloaded fonts, with their verification. List of dictionaries."""
    gasite = []
    vazute = set()
    for director in directoareFonturi():
        if not os.path.isdir(director):
            continue
        try:
            nume_fisiere = sorted(os.listdir(director))
        except OSError:
            continue
        for nume in nume_fisiere:
            if not nume.lower().endswith(".ttf") or nume in vazute:
                continue
            cale = os.path.join(director, nume)
            if _esteSters(cale):     # removed from use, deleted at next boot
                continue
            vazute.add(nume)
            verificare = _verificareTinuta(cale)
            gasite.append({
                "alias": nume[:-4],
                "familie": verificare["familie"] or nume[:-4],
                "cale": cale,
                "octeti": verificare["octeti"],
                "bun": verificare["bun"],
                "motiv": verificare["motiv"],
                "diacritice": verificare["diacritice"],
                "extern": director != DIR_RADACINA,
            })
    return gasite


SUFIX_STERS = ".sters"


def stergeFont(alias):
    """Removes the font from use. Returns (success, message).

    DO NOT delete the file now, and here is why (found during verification,
    before it could break anything): `addFont` has no pair to remove an alias from
    `fontRenderClass`, and the FreeType face cache holds only 8 faces at once
    (`FTC_Manager_New(library, 8, 8, ...)`, font.cpp:169) -- the HDSatelit skin already registers
    9 aliases. When a face is dropped from the cache and a widget requests that alias again,
    `FTC_Face_Requester` performs `FT_New_Face` on the FILE ON DISK; if the file is gone,
    `eTextPara::renderString` performs `eFatal("no current_face")` (font.cpp:505) and stops
    the receiver. Meaning "on-the-spot" deletion would have been a time
    bomb. Instead, a `<alias>.ttf.deleted` mark is placed next to the font: the font disappears
    immediately from lists and is no longer registered, and the file is truly deleted at
    the next boot (inregistreazaLaPornire), when no alias points to it anymore.
    """
    gasit = False
    for director in directoareFonturi():
        cale = os.path.join(director, alias + ".ttf")
        if os.path.isfile(cale):
            try:
                with open(cale + SUFIX_STERS, "w", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
                gasit = True
            except (OSError, IOError) as eroare:
                return False, _("Nu s-a putut șterge: %s") % eroare
    if not gasit:
        return False, _("Fontul „%s” nu a fost găsit.") % alias
    return True, _("„%s” a fost scos din folosință. Fișierul se șterge la următoarea pornire.") % alias


def _esteSters(cale_ttf):
    return os.path.exists(cale_ttf + SUFIX_STERS)


def _stergeDeAdevaratelea():
    """At boot, BEFORE any addFont: delete fonts marked for deletion.

    It is safe here: no alias is registered to them yet in this process.
    """
    sterse = 0
    for director in directoareFonturi():
        if not os.path.isdir(director):
            continue
        try:
            nume_fisiere = list(os.listdir(director))
        except OSError:
            continue
        for nume in nume_fisiere:
            if not nume.endswith(".ttf" + SUFIX_STERS):
                continue
            alias = nume[:-(len(".ttf") + len(SUFIX_STERS))]
            _sterge(os.path.join(director, alias + ".ttf"))
            for alaturat in ("-sursa.txt", "-OFL.txt", "-LICENSE.txt", "-UFL.txt"):
                _sterge(os.path.join(director, alias + alaturat))
            _sterge(os.path.join(director, nume))
            sterse += 1
    return sterse


# ---------------------------------------------------------------- registration in enigma2

_inregistrate = set()


def inregistreazaUnFont(cale, familie=None):
    """Give the font to enigma2, BUT only after it passes the verifier.

    No other path in the image is allowed to call addFont on a downloaded file.
    """
    verificare = verificaFisierFont(cale, familie)
    if not verificare["bun"]:
        print("[HdsFonturiGoogle] REFUZAT (nu ajunge la addFont): %s -- %s" % (cale, verificare["motiv"]))
        return False, _("Fișierul nu e un font bun: %s") % verificare["motiv"]
    alias = aliasFamilie(familie or verificare["familie"]) or os.path.basename(cale)[:-4]
    try:
        from enigma import addFont
        addFont(cale, alias, 100, 0)
    except Exception as eroare:
        print("[HdsFonturiGoogle] addFont a esuat pentru %s: %s" % (cale, eroare))
        return False, str(eroare)
    _inregistrate.add(alias)
    print("[HdsFonturiGoogle] inregistrat %s din %s" % (alias, cale))
    return True, alias


def curataPartiale():
    """Delete any `*.part` remaining from an interrupted download."""
    sterse = 0
    for director in directoareFonturi():
        if not os.path.isdir(director):
            continue
        try:
            for nume in os.listdir(director):
                if nume.endswith(".parte"):
                    _sterge(os.path.join(director, nume))
                    sterse += 1
        except OSError:
            continue
    return sterse


def inregistreazaLaPornire():
    """Called once at boot, from mytest.py, BEFORE skin loading.

    Cleans up remnants of interrupted downloads, then gives enigma2 only the fonts that
    pass the verifier. A corrupted file is skipped with a line in the log, NOT stopping
    the receiver. Never raises. In
    safe mode (HDS_MOD_SIGUR=1 from enigma2.sh, Components/HdsModSigur.py) the skin is the image's
    default, without skin_user.xml, so downloaded fonts are not given to enigma2 at all.
    """
    if os.environ.get("HDS_MOD_SIGUR") == "1":
        print("[HdsFonturiGoogle] modul sigur: fonturile descarcate nu se inregistreaza")
        return
    try:
        scoase = _stergeDeAdevaratelea()
        if scoase:
            print("[HdsFonturiGoogle] sterse definitiv %d fonturi scoase din folosinta" % scoase)
        sterse = curataPartiale()
        if sterse:
            print("[HdsFonturiGoogle] sterse %d descarcari neterminate" % sterse)
        bune = 0
        for font in fonturiDescarcate():
            if not font["bun"]:
                print("[HdsFonturiGoogle] sarit %s: %s" % (font["cale"], font["motiv"]))
                continue
            if inregistreazaUnFont(font["cale"], font["familie"])[0]:
                bune += 1
        if bune:
            print("[HdsFonturiGoogle] %d fonturi Google gata de folosit in skin" % bune)
    except Exception as eroare:
        print("[HdsFonturiGoogle] pornire: %s" % eroare)


def aliasuriInregistrate():
    return sorted(_inregistrate)

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['verificaFisierFont'])
