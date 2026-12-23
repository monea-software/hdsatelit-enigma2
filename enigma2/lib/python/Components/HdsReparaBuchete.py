# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Index recovery without reimport; reading and copies run on thread."""
import builtins
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time
import weakref
from urllib.parse import unquote, quote_from_bytes

try:
    from Components import HdsBucheteOrfane as O
except ImportError:
    import HdsBucheteOrfane as O

_ZAVOR = threading.Lock()
_LUCRU = None
_ULTIM = None
_INCERCAT = 0.0
_REIA_REFERINTE = False
_CEAS = None
_CALLBACK = None
_IMPORT = None
_EROARE = ""
_MESAJ_ESEC = None
_NEVERIFICAT = object()
_LISTE = {}
_CONFIG_ALEGERE = None
_ALEGERI = 0
_MESAJ_VIZIBILITATE = ""
_CONTEXT_VIZIBILITATE = None

# HDS data of repair AS894, 11.12.2026: 69/71 (identities), 69
# (PMT 8B5), 82-84 (PAT/PMT 32DB), 76/112 (the six positions).
# 330D/330E are distinct variants and are not part of this declaration.
_BUCHETE_REFERINTE = (
    "userbouquet.novaler4k_hotbird13.0-01.tv",
    "userbouquet.novaler4k_uhdTV.tv",
)
_REFERINTE_VECHI = (
    ("AS894:69,71,76", "1:0:20:BC5:20D0:13E:820000:0:0:0:", "1:0:20:8B5:1F4:FC:820000:0:0:0:"),
    ("AS894:69,71,82-84,112", "1:0:1:1171:2AF8:13E:820000:0:0:0:", "1:0:1F:32DB:190:13E:820000:0:0:0:"),
    ("AS894:69,71,82-84,112", "1:0:1:117A:2AF8:13E:820000:0:0:0:", "1:0:1F:32DB:190:13E:820000:0:0:0:"),
)


def _(text):
    return getattr(builtins, "_", lambda s: s)(text)


def _mesaj_indexuri(rez=None):
    rez = _ULTIM if rez is None else rez
    if not rez:
        return ""
    nume = rez.get("puse", [])
    if nume:
        lista = ", ".join((O.forma_numelui(n) if any(0xDC80 <= ord(c) <= 0xDCFF for c in n) else n)[:100]
                          for n in nume[:5])
        if len(nume) > 5:
            lista += _(" și încă %d") % (len(nume) - 5)
        if len(nume) == 1:
            text = _("Am găsit un buchet care lipsea din listă și l-am pus la loc: %s") % lista
        else:
            text = _("Am găsit %d buchete care lipseau din listă și le-am pus la loc: %s") % (len(nume), lista)
        if rez.get("curatate"):
            text += " " + _("Am curățat și descrierile rămase fără buchet.")
        return text
    if rez.get("curatate"):
        return _("Am curățat descrierile rămase fără buchet în lista de canale.")
    return ""


def mesaj(rez=None):
    text = _mesaj_indexuri(rez)
    rezultat = _ULTIM if rez is None else rez
    if rezultat and rezultat.get("lista_restaurata"):
        return _("Am pus la loc lista de canale.")
    if rezultat and rezultat.get("reconciliate"):
        text = " ".join(t for t in (text, _("Am actualizat %d referințe vechi din lista de canale.") %
                                      len(rezultat["reconciliate"])) if t)
    if rezultat and rezultat.get("nume_rupte"):
        text = " ".join(t for t in (text, _("Am reparat %d nume de canale scrise pe mai multe rânduri în lista de servicii.") %
                                      rezultat["nume_rupte"]) if t)
    vizibilitate = _MESAJ_VIZIBILITATE if _CONFIG_ALEGERE is not None and _CONFIG_ALEGERE.value else ""
    mesaje = [text]
    if rezultat and rezultat.get("fara_fisier"):
        mesaje.append(_("Am scos din listă trimiterile către buchetele care lipsesc."))
    if rezultat and rezultat.get("favorite_refacute"):
        mesaje.append(_("Am creat din nou lista de favorite, fără canale."))
    mesaje.append(vizibilitate)
    return " ".join(t for t in mesaje if t)


def _alegere_schimbata(element):
    global _ALEGERI
    _ALEGERI += 1


def _instantaneu_vizibilitate():
    """Only values in memory, on UI; no settings file read here."""
    global _CONFIG_ALEGERE, _ALEGERI
    try:
        from Components.config import config, ConfigText
    except ImportError:
        return None  # PC tools can use the recovery engine separately.
    alegere = config.usage.multibouquet
    stare = getattr(config.usage, "hds_buchete_verificate", None)
    if stare is None:
        stare = config.usage.hds_buchete_verificate = ConfigText(default="", fixed_size=False)
    if _CONFIG_ALEGERE is not alegere:
        _CONFIG_ALEGERE, _ALEGERI = alegere, 0
        alegere.addNotifier(_alegere_schimbata, initial_call=False)
    return alegere, stare, stare.value, _ALEGERI


def _aplica_vizibilitate(rez, instantaneu):
    """Publish to UI; fingerprint and setting are saved together, on the worker."""
    global _MESAJ_VIZIBILITATE
    if instantaneu is None:
        return False
    alegere, stare, veche, alegeri = instantaneu
    if stare.value != veche:
        return False
    try:
        vazute = json.loads(veche or "{}")
        if not isinstance(vazute, dict):
            vazute = {}
    except ValueError:
        vazute = {}
    noi = {tip: d for tip, d in rez.get("vizibilitate", {}).items()
           if d["numar"] >= 2 and vazute.get(tip) != d["amprenta"]}
    if not noi:
        return False
    # A choice made while the disk was working has priority for this generation as well.
    activat = not alegere.value and alegeri == _ALEGERI
    if activat:
        alegere.value = True
        alegere.save()
    vazute.update({tip: d["amprenta"] for tip, d in noi.items()})
    stare.value = json.dumps(vazute, sort_keys=True)
    stare.save()
    from Components.config import configfile
    configfile.saveInBackground()
    if activat:
        texte = []
        if "tv" in noi:
            texte.append(_("Am activat lista buchetelor: %d buchete TV cu canale erau ascunse.") % noi["tv"]["numar"])
        if "radio" in noi:
            texte.append(_("Am activat lista buchetelor: %d buchete radio cu posturi erau ascunse.") % noi["radio"]["numar"])
        _MESAJ_VIZIBILITATE = " ".join(texte)
    return activat


def _referinta_serviciu(rand):
    # Match the two prefixes read by eDVBDB::loadBouquet.
    if rand.startswith("#SERVICE "):
        return rand[9:]
    if rand.startswith("#SERVICE: "):
        return rand[10:]
    return ""


def _vizibilitate(noi, citeste, director, locuri):
    """Count populated roots per medium on the worker, ignoring markers and empty lists."""
    def are_servicii(radacina):
        coada, vazute = [radacina], set()
        while coada:
            nume = coada.pop()
            if nume in vazute:
                continue
            vazute.add(nume)
            text = citeste(nume)
            for rand in text.splitlines():
                ref = _referinta_serviciu(rand)
                if not ref:
                    continue
                parti = ref.split(":", 10)
                try:
                    if len(parti) == 11 and int(parti[0]) > 0 and not int(parti[1]) & (1 | 64 | 256):
                        int(parti[2], 16)
                        return True
                except ValueError:
                    pass
            coada.extend(n for n in _trimiteri(text) if n not in vazute
                         and n.endswith("." + radacina.rsplit(".", 1)[-1]))
        return False
    rez = {}
    for tip in ("tv", "radio"):
        index = "bouquets." + tip
        valide = []
        for nume in _trimiteri(noi[index]):
            if (nume not in valide and nume.endswith("." + tip) and not _generat(nume, locuri)
                    and are_servicii(nume)):
                valide.append(nume)
        # Replacing with the same bytes is a new import. A menu choice does not
        # rewrite the index, so we do not cancel it on reopening or after restart.
        date = repr((_semn(os.path.join(director, index)), valide)).encode("utf-8", "surrogateescape")
        rez[tip] = {"numar": len(valide), "amprenta": hashlib.sha256(date).hexdigest()}
    return rez


def _semn(cale):
    try:
        s = os.lstat(cale)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(s.st_mode):
        raise OSError("fisierul nu este obisnuit")
    return s.st_mtime_ns, s.st_ctime_ns, s.st_size, s.st_ino


def _citeste(cale):
    with open(cale, "rb") as f:
        return f.read()


# ---------------------------------------------------------------- channel list files brought to UTF-8 (BQI1912A)
# Lists made on other images or by PC editors can carry Latin-1 / cp1252 bytes (forum, shark79: "Allg\xe4u TV",
# "Peer TV S\xfcdtirol" in a userbouquet from an OpenATV settings copy). Plugins that read the lists as strict UTF-8
# (JediEPGXtream) fail on them. The image rewrites only the rows that are not UTF-8: valid UTF-8 stays byte for byte,
# line ends stay, a leading BOM is dropped. A bouquet file whose name is not UTF-8 is renamed together with its index
# row. Runs at boot and when the list opens (repara, worker process), after an import, a settings restore and when a
# foreign program rewrote the list (bouquet guard). Only files changed since the last check are read: their signatures
# are kept outside the list folder (FISIER_UTF8 for the receiver's list, in memory for any other folder), so a check with
# nothing to convert writes nothing next to the list.
FISIER_UTF8 = "/var/lib/hdsatelit/liste-utf8.json"
_STARI_UTF8 = {}
_NUME_UTF8 = (
    re.compile(r"^(?:bouquets\.(?:tv|radio)|(?:userbouquet|subbouquet|alternatives)\..+\.(?:tv|radio)"
               r"|lamedb5?|blacklist|whitelist)\Z", re.S))
_FROM_OCTETI = re.compile(rb'FROM BOUQUET "([^"]*)"')
_BOM = b"\xef\xbb\xbf"
_MAX_UTF8 = 64 * 1024 * 1024


def _octet_vechi(o, c1=False):
    if c1 and 0x80 <= o <= 0x9f:
        # lamedb: DVB control codes (0x86/0x87 emphasis, 0x8a line break) stay the C1 characters enigma2 itself writes
        return chr(o)
    try:
        return bytes((o,)).decode("cp1252")
    except UnicodeDecodeError:
        # 0x81 0x8d 0x8f 0x90 0x9d are not in cp1252: Latin-1 (never U+0085, which cp1252 maps to an ellipsis)
        return chr(o)


def _bucata_utf8(b, c1=False):
    """Bytes -> UTF-8 bytes: valid UTF-8 sequences kept, every other byte read as cp1252 (Latin-1 for the five holes,
    and for 0x80-0x9f when `c1`)."""
    rez, i = [], 0
    while i < len(b):
        try:
            rez.append(b[i:].decode("utf-8"))
            break
        except UnicodeDecodeError as e:
            rez.append(b[i:i + e.start].decode("utf-8"))
            rez.append("".join(_octet_vechi(o, c1) for o in b[i + e.start:i + e.end]))
            i += e.end
    return "".join(rez).encode("utf-8")


def _e_utf8(b):
    try:
        b.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def text_in_utf8(date, director=None, redenumite=None, c1=False):
    """Bytes of a list file -> (new bytes, renamed) or (None, {}) when nothing changes. Only rows that are not UTF-8
    change. In a FROM BOUQUET "name" row the file name is converted only when `director` is given and the file can be
    renamed there (or already was, `redenumite`): otherwise the row keeps its bytes so it still reaches its file."""
    redenumite = {} if redenumite is None else redenumite
    schimbat = date.startswith(_BOM)
    if schimbat:
        date = date[len(_BOM):]
    if _e_utf8(date):
        return (date, {}) if schimbat else (None, {})
    randuri = date.split(b"\n")
    for k, rand in enumerate(randuri):
        if _e_utf8(rand):
            continue
        parti, poz = [], 0
        for m in _FROM_OCTETI.finditer(rand):
            parti.append(_bucata_utf8(rand[poz:m.start(1)], c1))
            vechi = m.group(1)
            nou = vechi if _e_utf8(vechi) else _bucata_utf8(vechi)
            if nou != vechi and redenumite.get(vechi) != nou and not (
                    director is not None and _redenumeste_buchet(director, vechi, nou)):
                nou = vechi
            if nou != vechi:
                redenumite[vechi] = nou
            parti.append(nou)
            poz = m.end(1)
        parti.append(_bucata_utf8(rand[poz:], c1))
        randuri[k] = b"".join(parti)
    nou = b"\n".join(randuri)
    return (nou, redenumite) if nou != date or schimbat else (None, {})


def _redenumeste_buchet(director, vechi, nou):
    """Renames a bouquet file whose name is not UTF-8 to its UTF-8 name (bytes paths). True when the UTF-8 name
    is there afterwards and the old one is gone."""
    d = os.fsencode(director)
    if b"/" in vechi or b"/" in nou or b"\\" in vechi or b"\\" in nou:
        return False
    sursa, tinta = os.path.join(d, vechi), os.path.join(d, nou)
    try:
        if os.path.lexists(tinta):
            return not os.path.lexists(sursa)
        if os.path.islink(sursa) or not os.path.isfile(sursa):
            return False
        os.rename(sursa, tinta)
        return True
    except (OSError, ValueError):
        return False


def _semn_utf8(cale):
    s = os.lstat(cale)
    return [s.st_mtime_ns, s.st_size, s.st_ino]


def liste_in_utf8(director=O.DIRECTOR, toate=False):
    """Brings the channel list files of `director` to UTF-8 (text_in_utf8), only the ones changed since the last
    check unless `toate`. Returns the names written (renamed bouquet files under their new name). Never raises."""
    try:
        pe_disc = os.path.abspath(director) == os.path.abspath(O.DIRECTOR)
        if pe_disc:
            try:
                with open(FISIER_UTF8, "r", encoding="utf-8") as f:
                    stare = json.loads(f.read(1024 * 1024))
                if not isinstance(stare, dict):
                    stare = {}
            except (OSError, ValueError):
                stare = {}
        else:
            stare = _STARI_UTF8.get(os.path.abspath(director), {})
        nume = sorted(n for n in os.listdir(director) if _NUME_UTF8.match(n))
        # indexes last: their FROM BOUQUET rows rename files that are then checked under the new name next time
        nume.sort(key=lambda n: n.startswith("bouquets."))
        noua, scrise, redenumite = {}, [], {}
        for n in nume:
            cale = os.path.join(director, n)
            try:
                if os.path.islink(cale) or not os.path.isfile(cale):
                    continue
                semn = _semn_utf8(cale)
                if not toate and stare.get(n) == semn:
                    noua[n] = semn
                    continue
                if semn[1] > _MAX_UTF8:
                    continue
                date = _citeste(cale)
                nou = text_in_utf8(date, director if n.startswith("bouquets.") else None, redenumite,
                                   c1=n.startswith("lamedb"))[0]
                if nou is not None:
                    if _semn_utf8(cale) != semn:
                        continue
                    _atomic(cale, nou, stat.S_IMODE(os.lstat(cale).st_mode), asteptat=_semn(cale))
                    scrise.append(n)
                noua[n] = _semn_utf8(cale)
            except (OSError, IOError):
                continue
        for vechi, nou in redenumite.items():
            n = os.fsdecode(nou)
            if n not in scrise:
                scrise.append(n)
        if noua != stare:
            if pe_disc:
                try:
                    os.makedirs(os.path.dirname(FISIER_UTF8), exist_ok=True)
                    _atomic(FISIER_UTF8, json.dumps(noua, sort_keys=True).encode("ascii"))
                except (OSError, IOError):
                    pass
            else:
                _STARI_UTF8[os.path.abspath(director)] = noua
        # stderr: in the worker process stdout carries only the JSON result (HdsProcesLent.ruleaza)
        if scrise:
            sys.stderr.write("[HdsReparaBuchete] liste aduse in UTF-8: %s\n" % _nume_jurnal(scrise))
        return scrise
    except Exception as e:
        sys.stderr.write("[HdsReparaBuchete] liste in UTF-8: %s\n" % e.__class__.__name__)
        return []


def _nume_jurnal(nume):
    return ", ".join(s.encode("utf-8", "backslashreplace").decode("utf-8") for s in nume[:20])


def reincarca_utf8(scrise):
    """After liste_in_utf8 wrote files, on the enigma2 thread: enigma2 keeps the names it read in memory and would
    write the old bytes back on its next save, so the service list (lamedb) and the bouquets are reloaded."""
    if not scrise:
        return
    print("[HdsReparaBuchete] liste aduse in UTF-8, reincarcate: %s" % _nume_jurnal(scrise))
    try:
        from enigma import eDVBDB
    except ImportError:
        return
    try:
        if any(n in ("lamedb", "lamedb5") for n in scrise):
            eDVBDB.getInstance().reloadServicelist()
        eDVBDB.getInstance().reloadBouquets()
        _reface_lista()
    except Exception as e:
        print("[HdsReparaBuchete] reincarcarea dupa UTF-8: %s" % e.__class__.__name__)


def _identitate_ref(ref):
    """All fields of a DVB reference without path; no isolated name or SID."""
    campuri = ref.split(":")
    if len(campuri) != 11 or campuri[-1] or any(
            not c or any(x not in "0123456789abcdefABCDEF" for x in c) for c in campuri[:-1]):
        return None
    return tuple(int(c, 16) for c in campuri[:-1])


def _plan_referinte(citeste, nume_disc):
    """Exclusive plan for HDS declaration; lamedb confirms local availability.

    PAT/PMT proof is the one in the declaration, not the presence of the name in
    lamedb. A list without old declared entries does not trigger database reading.
    """
    reguli = {}
    for sursa, vechi, nou in _REFERINTE_VECHI:
        ident, tinta = _identitate_ref(vechi), _identitate_ref(nou)
        if not sursa or ident is None or tinta is None or ident in reguli:
            raise OSError("declaratie de reconciliere ambigua")
        reguli[ident] = (sursa, nou, tinta)
    plan, texte = [], {}
    for nume in _BUCHETE_REFERINTE:
        if nume not in nume_disc:
            continue
        randuri = citeste(nume).splitlines(True)
        vazute = set()
        for poz, rand in enumerate(randuri):
            if not rand.startswith("#SERVICE "):
                continue
            ident = _identitate_ref(rand[9:].rstrip("\r\n"))
            if ident not in reguli:
                continue
            if ident in vazute:
                raise OSError("pozitia referintei vechi este ambigua")
            vazute.add(ident)
            sursa, nou, tinta = reguli[ident]
            plan.append({"fisier": nume, "rand": poz + 1, "vechi": rand[9:].rstrip("\r\n"),
                         "nou": nou, "provenienta": sursa})
        texte[nume] = randuri
    if not plan:
        return {}, []
    from Components import HdsEditorCanaleDate as D
    text_db = citeste("lamedb")
    db = D.citeste_lamedb(text_db)
    # Production kernel reads 3/4 format. A neighboring lamedb5 does not replace it.
    if db.versiune not in (3, 4):
        raise OSError("baza locala nu are formatul de productie")
    randuri_db = text_db.replace("\r", "").split("\n")
    inceput = randuri_db.index("services") + 1
    sfarsit = randuri_db.index("end", inceput)
    chei = {}
    for rand in randuri_db[inceput:sfarsit:3]:
        parti = rand.split(":")
        try:
            k = tuple(int(c, 16) for c in parti[:4]) + (int(parti[4]),)
        except (ValueError, IndexError):
            continue
        chei[k] = chei.get(k, 0) + 1
    acceptate = []
    for pas in plan:
        ident = _identitate_ref(pas["nou"])
        tip, sid, tsid, onid, ns = ident[2:7]
        k = sid, ns, tsid, onid, tip
        if chei.get(k, 0) > 1:
            raise OSError("identitate locala ambigua")
        if k not in db.servicii or (ns, tsid, onid) not in db.transpondere:
            continue
        randuri = texte[pas["fisier"]]
        poz = pas["rand"] - 1
        vechi = randuri[poz]
        randuri[poz] = "#SERVICE " + pas["nou"] + vechi[len(vechi.rstrip("\r\n")):]
        acceptate.append(pas)
    schimbate = {}
    for nume in _BUCHETE_REFERINTE:
        if not any(p["fisier"] == nume for p in acceptate):
            continue
        brut = citeste(nume).encode("utf-8", "surrogateescape")
        nou = "".join(texte[nume]).encode("utf-8", "surrogateescape")
        schimbate[nume] = nou
        for pas in acceptate:
            if pas["fisier"] == nume:
                pas["sha256_inainte"] = hashlib.sha256(brut).hexdigest()
                pas["sha256_dupa"] = hashlib.sha256(nou).hexdigest()
    return schimbate, acceptate


def plan_referinte(director=O.DIRECTOR):
    """Inspectable plan without writes; application recalculates and reverifies the snapshot."""
    semne, date = {}, {}
    def citeste(nume):
        if nume not in date:
            cale = os.path.join(director, nume)
            semne[nume] = _semn(cale)
            date[nume] = _citeste(cale)
        return date[nume].decode("utf-8", "surrogateescape")
    _, plan = _plan_referinte(citeste, set(os.listdir(director)))
    if any(_semn(os.path.join(director, n)) != s for n, s in semne.items()):
        raise OSError("lista s-a schimbat")
    return plan


def _atomic(cale, date, mod=0o644, asteptat=_NEVERIFICAT):
    fd, nou = tempfile.mkstemp(prefix=".hds-buchete-", dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(date)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(nou, mod)
        inode_nou = _semn(nou)[-1]
        if asteptat is not _NEVERIFICAT and _semn(cale) != asteptat:
            raise OSError("index schimbat in timpul scrierii")
        if asteptat is None and os.path.basename(cale) in _FAVORITE:
            # Publish the complete file only if no other writer created it meanwhile.
            os.link(nou, cale)
            os.unlink(nou)
        else:
            os.replace(nou, cale)
        semn = _semn(cale)
        if semn is None or semn[-1] != inode_nou:
            raise OSError("fisier schimbat dupa inlocuire")
        return semn
    finally:
        if os.path.exists(nou):
            os.unlink(nou)


def repara(director=O.DIRECTOR, ocupat=None, doar_referinte=None, copie_in=None):
    """Limit live updates to the supplied bouquets, leaving indexes and visibility alone."""
    if not _ZAVOR.acquire(False):
        raise OSError("reparatia lucreaza deja")
    try:
        ocupat = ocupat or (lambda: False)
        # BQI1912A: list files brought to UTF-8 first, so the repair reads (and writes) the converted text;
        # a targeted pass (doar_referinte) leaves every other file alone
        utf8 = [] if doar_referinte is not None or ocupat() else liste_in_utf8(director)
        try:
            rez = _repara(director, ocupat, doar_referinte, copie_in)
        except Exception as e:
            if not utf8:
                raise
            # the converted files still need the reload on the enigma2 thread (preia): the repair refusal is logged only
            sys.stderr.write("[HdsReparaBuchete] reparatia dupa UTF-8: %s\n" % e.__class__.__name__)
            rez = {"puse": [], "curatate": 0, "copie": "", "schimbate": []}
        if utf8:
            rez["utf8"] = utf8
        return rez
    finally:
        _ZAVOR.release()


def _trimiteri(text):
    rez = []
    for rand in text.splitlines():
        nume = O._nume_rand(rand)
        if not nume:
            # The factory index can point directly to a filename without FROM BOUQUET.
            if ":userbouquet." not in rand:
                continue
            parti = _referinta_serviciu(rand).split(":", 10)
            try:
                if len(parti) != 11 or int(parti[0]) <= 0 or not int(parti[1]) & 4:
                    continue
            except ValueError:
                continue
            nume = parti[10]
        if "%" in nume:
            try:
                nume = unquote(nume, errors="surrogateescape")
            except UnicodeError:
                continue
        if _nume_disc_sigur(nume):
            rez.append(nume)
    return rez


def _nume_disc_sigur(nume):
    """Validates old bytes on disk as well, without replacing or losing them."""
    try:
        return (O._nume_sigur(O.forma_numelui(nume))
                and len(nume.encode("utf-8", "surrogateescape")) <= O.MAX_OCTETI_NUME)
    except UnicodeError:
        return False


def _nume_ref(nume):
    try:
        nume.encode("utf-8")
        return nume
    except UnicodeError:
        # The kernel decodes %xx into the original path bytes.
        return quote_from_bytes(nume.encode("utf-8", "surrogateescape"), safe="._- ")


def _stare_refuzuri(text):
    d = json.loads(text or "{}")
    if not isinstance(d, dict) or not isinstance(d.get("scoase", []), list):
        raise OSError("starea alegerilor nu se poate citi")
    return d


def plan_refuzuri(baza, noi, director):
    """Editor choices, calculated and written only on disk thread."""
    def vizibile(buchete):
        vazute, coada = set(), list(O.INDEXURI)
        while coada:
            n = coada.pop()
            if n in vazute:
                continue
            vazute.add(n)
            b = buchete.get(n)
            if b is not None:
                coada.extend(i.fisier for i in b.intrari if i.fisier)
        return vazute
    vechi, acum = vizibile(baza), vizibile(noi)
    if vechi == acum:
        return None
    cale = os.path.join(director, O.FISIER_STARE)
    try:
        _semn(cale)
        text = _citeste(cale).decode("utf-8")
    except FileNotFoundError:
        text = ""
    d = _stare_refuzuri(text)
    scoase = set(d.get("scoase", []))
    rezultat = (scoase | {n for n in vechi - acum if _nume_disc_sigur(n)}) - acum
    if rezultat == scoase:
        return None
    d["scoase"] = sorted(rezultat)
    return json.dumps(d, ensure_ascii=True, sort_keys=True).encode("ascii")


_FAVORITE = {"userbouquet.favourites.tv": b"#NAME Favourites (TV)\n",
             "userbouquet.favourites.radio": b"#NAME Favourites (Radio)\n"}


def _generat(nume, locuri=None):
    return O.e_propriu(nume, locuri) and nume not in _FAVORITE


def _rand_buchet(rand):
    # A service title can also contain the words FROM BOUQUET.
    parti = rand.removeprefix("#SERVICE").removeprefix(":").split(":", 10)
    if len(parti) != 11 or not parti[10].startswith('FROM BOUQUET "'):
        return False
    try:
        return bool(int(parti[1]) & 4)  # eServiceReference::canDescent
    except ValueError:
        return False


def _dezleaga(parinte, nume, director, sterge=False):
    """Native unlinking, with same choices as editor; only on disk thread."""
    if not _ZAVOR.acquire(False):
        raise OSError("lista este in lucru")
    try:
        semne, date = {}, {}
        def citeste(n):
            if n not in date:
                cale = os.path.join(director, n)
                semne[n] = _semn(cale)
                date[n] = _citeste(cale) if semne[n] is not None else b""
                if _semn(cale) != semne[n]:
                    raise OSError("lista s-a schimbat")
            return date[n].decode("utf-8", "surrogateescape")
        text = citeste(parinte)
        ramase, scos, descriere = [], False, False
        for rand in text.splitlines(True):
            if not scos and nume in _trimiteri(rand):
                scos, descriere = True, True
                continue
            if descriere and rand.startswith("#DESCRIPTION"):
                descriere = False
                continue
            descriere = False
            ramase.append(rand)
        if not scos:
            raise OSError("legatura nu mai exista")
        nou = "".join(ramase)
        def vizibile(inlocuire=None):
            vazute, coada = set(), list(O.INDEXURI)
            while coada:
                n = coada.pop()
                if n in vazute:
                    continue
                vazute.add(n)
                t = inlocuire if n == parinte and inlocuire is not None else citeste(n)
                coada.extend(_trimiteri(t))
            return vazute
        vechi, acum = vizibile(), vizibile(nou)
        # A common child, remaining visible through another link, does not become exclusive.
        stare = _stare_refuzuri(citeste(O.FISIER_STARE))
        scoase = set(stare.get("scoase", []))
        stare["scoase"] = sorted((scoase | {n for n in vechi - acum if _nume_disc_sigur(n)}) - acum)
        schimbate = {}
        refuz = json.dumps(stare, ensure_ascii=True, sort_keys=True).encode("ascii")
        if refuz != date[O.FISIER_STARE]:
            schimbate[O.FISIER_STARE] = refuz
        schimbate[parinte] = nou.encode("utf-8", "surrogateescape")
        # Native deletion of a bouquet has a copy and does not break another valid link.
        if sterge and nume not in acum:
            citeste(nume)
            schimbate[nume] = None
        def verifica():
            if any(_semn(os.path.join(director, n)) != s for n, s in semne.items()):
                raise OSError("lista s-a schimbat")
        copie = _scrie_schimbari(schimbate, date, semne, verifica, director)
        return {"puse": [], "curatate": 0, "schimbate": list(schimbate), "copie": copie, "dezlegat": nume}
    finally:
        _ZAVOR.release()


def _scrie_schimbari(schimbate, date, semne, verifica, director, revalideaza=None, copie_in=None):
    """Keep the incoming originals under the import backup, outside the full backup rotation."""
    verifica()
    if copie_in:
        copie = tempfile.mkdtemp(prefix="buchete-", dir=copie_in)
    else:
        copie = tempfile.mkdtemp(prefix="hds-backup-setari-" + time.strftime("%Y%m%d_%H%M%S") + "-buchete-", dir=director)
    for nume in schimbate:
        if semne[nume] is not None:
            with open(os.path.join(copie, nume), "xb") as f:
                f.write(date[nume])
                f.flush()
                os.fsync(f.fileno())
    verifica()
    scrise = []
    try:
        for nume, continut in schimbate.items():
            cale = os.path.join(director, nume)
            if _semn(cale) != semne[nume]:
                raise OSError("fisier schimbat in timpul scrierii")
            mod = stat.S_IMODE(os.stat(cale).st_mode) if semne[nume] is not None else 0o644
            if continut is None:
                if semne[nume] is not None:
                    os.unlink(cale)
                semn_scris = None
            else:
                semn_scris = _atomic(cale, continut, mod, asteptat=semne[nume])
            scrise.append((nume, mod, semn_scris))
            if _semn(cale) != semn_scris or (continut is not None and _citeste(cale) != continut):
                raise OSError("scrierea nu s-a confirmat")
        if revalideaza is not None:
            revalideaza({n: s for n, mod, s in scrise})
    except Exception:
        for nume, mod, semn_scris in reversed(scrise):
            cale = os.path.join(director, nume)
            if (_semn(cale) == semn_scris and
                    (schimbate[nume] is None or _citeste(cale) == schimbate[nume])):
                if semne[nume] is not None:
                    _atomic(cale, date[nume], mod, asteptat=semn_scris)
                elif semn_scris is not None:
                    os.unlink(cale)
        raise
    return copie


def _poate_nume_rupt(cale):
    """Quick raw look, outside the watched reads: True when lamedb has a CR or an empty row (a name split by CR/LF)."""
    try:
        with open(cale, "rb") as f:
            date = f.read()
    except (IOError, OSError):
        return False
    return b"\r" in date or b"\n\n" in date


def _repara_nume_lamedb(text):
    """lamedb text -> (text, number of service names healed). A name with CR/LF from the SDT is written by enigma2
    over several rows and shifts the following rows (AS1028, Viasat History HD: the T2-MI relay refused the whole
    file). The healing is the one of the T2-MI code (Hds/DabT2/lamedb.py repara_nume4), loaded only here."""
    if "\r" not in text and "\n\n" not in text:
        return text, 0
    try:
        from Hds.DabT2 import lamedb as L
    except ImportError:
        import sys
        radacina = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if radacina not in sys.path:
            sys.path.append(radacina)
        try:
            from Hds.DabT2 import lamedb as L
        except ImportError:
            return text, 0
    return L.repara_nume4(text)


TAIAT = "taiat"


def _index_stricat(text, exista, director):
    """BQI1912A (forum 588): True when a root index (bouquets.tv / bouquets.radio) looks lost or broken, the only case
    in which unlinked user bouquets are linked back: the file is missing or empty, has NUL bytes (power cut during a
    write), ends in a row cut in the middle (TAIAT: that row is dropped by the repair), or reaches no user bouquet that
    exists on disk (like the "empty" rule of HdsBucheteOrfane.cauta). A whole index is the choice of whoever wrote it,
    never undone here."""
    if not exista or not text.strip() or "\x00" in text:
        return True
    if not text.endswith("\n"):
        ultim = text.rsplit("\n", 1)[-1].rstrip("\r")
        if any(eticheta.startswith(ultim) and eticheta != ultim for eticheta in ("#SERVICE ", "#DESCRIPTION ", "#NAME ")):
            return TAIAT
        if ultim.startswith("#SERVICE "):
            parti = ultim[9:].split(":")
            # a reference with fewer than its 10 fields, or a bouquet row (flags 7) without its whole FROM BOUQUET "..."
            if len(parti) < 11 or (parti[1].strip() == "7" and not O._FROM.search(ultim)):
                return TAIAT
    locuri = O._locuri_extensii(director)
    for nume in _trimiteri(text):
        if (nume.startswith("userbouquet.") and not O.e_propriu(nume, locuri)
                and os.path.isfile(os.path.join(director, nume))):
            return False
    return True


def _repara(director, ocupat, doar_referinte=None, copie_in=None):
    if ocupat():
        raise OSError("lista este in lucru")
    semne, date, texte, noi = {}, {}, {}, {}
    def citeste(nume):
        if nume in date:
            return date[nume].decode("utf-8", "surrogateescape")
        cale = os.path.join(director, nume)
        semne[nume] = _semn(cale)
        date[nume] = _citeste(cale) if semne[nume] is not None else b""
        if semne[nume] != _semn(cale):
            raise OSError("lista s-a schimbat")
        return date[nume].decode("utf-8", "surrogateescape")
    if doar_referinte is not None:
        schimbate, plan = _plan_referinte(citeste, doar_referinte)
        return _aplica_plan(director, ocupat, semne, date, schimbate, plan, [], 0, copie_in=copie_in)
    curatate = 0
    nume_disc = sorted(os.listdir(director))
    pe_forma = {}
    for n in nume_disc:
        if _nume_disc_sigur(n) and not os.path.islink(os.path.join(director, n)):
            pe_forma.setdefault(O.forma_numelui(n), []).append(n)
    refuzuri = _stare_refuzuri(citeste(O.FISIER_STARE))
    excluse = {O.forma_numelui(n) for n in refuzuri.get("scoase", []) if isinstance(n, str)}
    texte = {index: citeste(index) for index in O.INDEXURI}
    # BQI1912A: unlinked bouquets are put back only into an index that looks broken; a whole index is the choice
    # of whoever wrote it (the user, an import, a restore, dreamboxEDIT/E-Channelizer/WinSCP).
    stricate = {index: _index_stricat(texte[index], semne.get(index) is not None, director) for index in O.INDEXURI}
    stricate = {index: fel for index, fel in stricate.items() if fel}
    referite = {n for text in texte.values() for n in _trimiteri(text)}
    locuri = O._locuri_extensii(director)
    favorite, lipsa = {}, set()
    impacate = []
    for index in O.INDEXURI:
        text = texte[index]
        ramase, serviciu, sari_descriere = [], False, False
        for rand in text.splitlines(True):
            if rand.startswith("#DESCRIPTION") and sari_descriere:
                sari_descriere = False
                continue
            sari_descriere = False
            brut = O._nume_rand(rand)
            # Only quoted links can be rewritten by the name repair below.
            n = next(iter(_trimiteri(rand)), None) if brut else None
            if n and _rand_buchet(rand) and not _generat(n, locuri) and _semn(os.path.join(director, n)) is None:
                # Track absence too, so a concurrent import invalidates the plan.
                semne[n] = None
                date[n] = b""
                candidati = pe_forma.get(O.forma_numelui(n), [])
                if n in _FAVORITE:
                    favorite[n] = _FAVORITE[n]
                elif len(candidati) == 1 and candidati[0] not in referite:
                    impacate.append(candidati[0])
                    referite.add(candidati[0])
                    rand = rand.replace('FROM BOUQUET "' + brut + '"', 'FROM BOUQUET "' + _nume_ref(candidati[0]) + '"', 1)
                elif not candidati:
                    lipsa.add(n)
                    sari_descriere = True
                    serviciu = False
                    continue

            if rand.startswith("#DESCRIPTION"):
                if not serviciu:
                    curatate += 1
                    continue
                serviciu = False
            elif rand.startswith("#NAME"):
                serviciu = False
            elif rand.startswith("#SERVICE"):
                serviciu = True
            elif rand.strip() and not rand.startswith("#"):
                serviciu = False
            ramase.append(rand)
        if stricate.get(index) == TAIAT and ramase and not ramase[-1].endswith("\n"):
            # the row cut by an interrupted write cannot be read by enigma2; the bouquets it pointed to come back below
            ramase.pop()
            curatate += 1
        noi[index] = "".join(ramase)
    # Already visible descendants are not duplicated in the root.
    legate, coada = set(), [f for t in noi.values() for f in _trimiteri(t)]
    while coada:
        nume = coada.pop()
        if nume in legate or not _nume_disc_sigur(nume):
            continue
        legate.add(nume)
        coada.extend(_trimiteri(citeste(nume)))
    puse = []
    for n in impacate:
        titluri = [r[6:].strip() for r in date[n].decode("utf-8", "replace").splitlines() if r.startswith("#NAME ")]
        puse.append(titluri[0] if titluri and titluri[0] else O.forma_numelui(n))
    candidati, copii = {}, set()
    for nume in nume_disc:
        if (nume in legate or not _nume_disc_sigur(nume) or _generat(nume, locuri)
                or O.forma_numelui(nume) in excluse or refuzuri.get("refuzat")
                or "bouquets." + nume.rsplit(".", 1)[-1] not in stricate):
            continue
        cale = os.path.join(director, nume)
        if os.path.islink(cale):
            continue
        text = citeste(nume)
        copii.update(_trimiteri(text))
        canale, titlu = False, O.forma_numelui(nume)
        for rand in text.splitlines():
            if rand.startswith("#NAME "):
                titlu = rand[6:].strip().encode("utf-8", "replace").decode("utf-8") or O.forma_numelui(nume)
            if rand.startswith("#SERVICE "):
                parti = rand[9:].split(":", 2)
                try:
                    canale = canale or (len(parti) == 3 and not int(parti[1]) & (1 | 64))
                except ValueError:
                    pass
        if canale:
            candidati[nume] = titlu
    # Roots before children; second part also covers cycles.
    ordine = [n for n in candidati if n not in copii] + list(candidati)
    for nume in ordine:
        if nume in legate:
            continue
        titlu = candidati[nume]
        coada = [nume]
        while coada:
            n = coada.pop()
            if n in legate or not _nume_disc_sigur(n):
                continue
            legate.add(n)
            coada.extend(_trimiteri(citeste(n)))
        index = "bouquets." + nume.rsplit(".", 1)[1]
        if not noi[index]:
            noi[index] = "#NAME Bouquets (%s)\n" % ("TV" if index.endswith("tv") else "Radio")
        if not noi[index].endswith("\n"):
            noi[index] += "\n"
        noi[index] += '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet\n#DESCRIPTION %s\n' % (
            1 if index.endswith("tv") else 2, _nume_ref(nume), titlu)
        puse.append(titlu)
    reconciliate, plan = _plan_referinte(citeste, nume_disc)
    schimbate = {n: t.encode("utf-8", "surrogateescape") for n, t in noi.items() if t != texte[n]}
    schimbate.update(favorite)
    schimbate.update(reconciliate)
    # service names split over several rows by CR/LF (AS1028) are put back on their row
    nume_rupte = 0
    # lamedb is read through citeste() (and watched for changes) only when a raw look finds a split row: a clean
    # lamedb saved by enigma2 meanwhile must not stop the bouquet repair
    if "lamedb" not in schimbate and ("lamedb" in date or _poate_nume_rupt(os.path.join(director, "lamedb"))):
        db_nou, nume_rupte = _repara_nume_lamedb(citeste("lamedb"))
        if nume_rupte:
            schimbate["lamedb"] = db_nou.encode("utf-8", "surrogateescape")
    return _aplica_plan(director, ocupat, semne, date, schimbate, plan, puse, curatate,
                        lambda: _vizibilitate(noi, citeste, director, locuri),
                        extra={"nume_rupte": nume_rupte, "fara_fisier": len(lipsa), "favorite_refacute": len(favorite)})


def _aplica_plan(director, ocupat, semne, date, schimbate, plan, puse, curatate, vizibilitate=None, copie_in=None,
                 extra=None):
    """Share snapshot validation, backups and rollback across full and targeted repairs."""
    rezultat = {"puse": puse, "curatate": curatate, "copie": "", "schimbate": list(schimbate)}
    if plan:
        rezultat["reconciliate"] = plan
    rezultat.update((k, v) for k, v in (extra or {}).items() if v)
    def verifica():
        if ocupat() or any(_semn(os.path.join(director, n)) != s for n, s in semne.items()):
            raise OSError("lista s-a schimbat; reparatia se reia la deschidere")
    if schimbate:
        existau = {n: semne[n] is not None for n in schimbate}
        confirmate = {}
        def revalideaza(scrise):
            if ocupat():
                raise OSError("lista este in lucru")
            for n, s in semne.items():
                cale = os.path.join(director, n)
                if n in schimbate:
                    if _semn(cale) != scrise[n] or _citeste(cale) != schimbate[n]:
                        raise OSError("lista scrisa s-a schimbat")
                elif _semn(cale) != s:
                    raise OSError("baza reparatiei s-a schimbat")
            confirmate.update(scrise)
        rezultat["copie"] = _scrie_schimbari(schimbate, date, semne, verifica, director,
                                           revalideaza=revalideaza if plan or (extra and (extra["fara_fisier"] or extra["favorite_refacute"])) else None, copie_in=copie_in)
        for n in schimbate:
            semne[n] = confirmate[n] if n in confirmate else _semn(os.path.join(director, n))
        if plan:
            rezultat["reconciliere_director"] = director
            rezultat["reconciliere_revenire"] = {
                n: {"semn": semne[n], "sha256": hashlib.sha256(schimbate[n]).hexdigest(),
                    "original": hashlib.sha256(date[n]).hexdigest()
                    if existau[n] else None}
                for n in schimbate}
    try:
        if vizibilitate is not None:
            rezultat["vizibilitate"] = vizibilitate()
        verifica()
    except Exception:
        if plan:
            _revino_referinte(rezultat, rezervat=True)
        raise
    return rezultat


def _revino_referinte(rez, rezervat=False):
    """Rollback on worker after reload refusal; foreign write has priority."""
    if not rezervat and not _ZAVOR.acquire(False):
        raise OSError("lista este in lucru")
    try:
        director = rez["reconciliere_director"]
        semne, date, schimbate = {}, {}, {}
        for n, dovada in rez["reconciliere_revenire"].items():
            cale = os.path.join(director, n)
            semne[n] = _semn(cale)
            date[n] = _citeste(cale)
            if semne[n] != tuple(dovada["semn"]) or hashlib.sha256(date[n]).hexdigest() != dovada["sha256"]:
                raise OSError("lista a fost schimbata dupa reconciliere")
            copie = os.path.join(rez["copie"], n)
            original = dovada["original"]
            if original is None:
                schimbate[n] = None
            else:
                _semn(copie)
                schimbate[n] = _citeste(copie)
                if hashlib.sha256(schimbate[n]).hexdigest() != original:
                    raise OSError("copia originala nu se confirma")
        def verifica():
            if any(_semn(os.path.join(director, n)) != s for n, s in semne.items()):
                raise OSError("lista s-a schimbat")
        copie = _scrie_schimbari(schimbate, date, semne, verifica, director)
        return {"puse": [], "curatate": 0, "schimbate": list(schimbate), "copie": copie,
                "revenire_referinte": True}
    finally:
        if not rezervat:
            _ZAVOR.release()



def lucreaza():
    """List reservation, including periodic disk check."""
    return _LUCRU is not None or O._PAZA.get("lucru") is not None


def _ocupat():
    import sys
    imp = sys.modules.get("Components.HdsImportSurse")
    return bool((imp is not None and imp.ocupat()) or _editor_ocupat())


def _editor_ocupat():
    import sys
    ed = sys.modules.get("Components.HdsEditorCanale")
    return bool((ed is not None and ed._ZAVOR["s"] is not None) or _editare_tv())


def _lista_tv():
    import sys
    m = sys.modules.get("Screens.InfoBar")
    bara = getattr(getattr(m, "InfoBar", None), "instance", None)
    return getattr(bara, "servicelist", None)


def inregistreaza_lista(lista):
    """Native TV/radio lists; main thread only, without retaining closed screens."""
    ident = id(lista)
    def scoate(ref=None):
        if ref is None or _LISTE.get(ident) is ref:
            _LISTE.pop(ident, None)
    _LISTE[ident] = weakref.ref(lista, scoate)
    lista.onClose.append(scoate)


def _liste_native():
    liste = [ref() for ref in tuple(_LISTE.values())]
    tv = _lista_tv()
    if tv is not None and all(tv is not lista for lista in liste):
        liste.append(tv)
    return [lista for lista in liste if lista is not None]


def _editare_tv():
    return any(getattr(lista, "movemode", False) or getattr(lista, "bouquet_mark_edit", 0)
               or getattr(lista, "mutableList", None) is not None for lista in _liste_native())


def _reface_lista(vizibile=False):
    import sys
    for nume in ("Components.HdsFavorite", "Plugins.Extensions.HdsWebControl.canale_web"):
        m = sys.modules.get(nume)
        if m is not None:
            m.uita()
    for lista in _liste_native():
        lista.bouquetNumOffsetCache = {}
        if vizibile and lista.hdsBucheteVizibile():
            continue
        root, cur = lista.getRoot(), lista.getCurrentSelection()
        if root is not None and root.valid():
            lista.setRoot(root)
            if cur is not None and cur.valid():
                lista.servicelist.setCurrent(cur)


# Only the UI touches NimManager and the notification queue. The list watcher
# and web repair worker share the same disk checks and import reservation.
_OFERTA_SAT = None
_CACHE_SAT = None
_ID_SAT = "hds_buchete_sateliti"


def sateliti_configurati():
    try:
        from Components.NimManager import nimmanager
        return tuple(sorted(p for p in nimmanager.getConfiguredSats() if 0 < p < 3600))
    except Exception:
        return ()


def _doar_sateliti_lipsa(text, configurati):
    gasit = False
    for rand in text.splitlines():
        if not rand.lstrip().startswith("#SERVICE"):
            continue
        if not rand.startswith("#SERVICE "):
            return False
        p = rand[9:].split(":", 10)
        try:
            if len(p) != 11 or p[0] != "1":
                return False
            flags = int(p[1])
            if flags & 64:
                continue
            if flags or p[10].strip() or not (0 < int(p[2], 16) <= 255):
                return False
            sid, tsid, onid, ns = (int(x, 16) for x in p[3:7])
            if any(int(x, 16) for x in p[7:10]):
                return False
            if not (0 < sid <= 65535 and 0 <= tsid <= 65535 and 0 <= onid <= 65535):
                return False
            pos = ns >> 16
            if not 0 < pos < 3600 or pos in configurati:
                return False
            gasit = True
        except ValueError:
            return False
    return gasit


def _plan_sateliti(director, configurati, aplica=None):
    global _CACHE_SAT
    if not configurati:
        if aplica is not None:
            raise OSError('no satellite configuration')
        return None
    semne, date, indexuri = {}, {}, {}
    locuri = O._locuri_extensii(director)
    for index in O.INDEXURI:
        cale = os.path.join(director, index)
        semne[index] = _semn(cale)
        date[index] = _citeste(cale) if semne[index] else b""
        indexuri[index] = date[index].decode("utf-8", "surrogateescape").splitlines(True)
    stare = os.path.join(director, O.FISIER_STARE)
    semne[O.FISIER_STARE] = _semn(stare)
    date[O.FISIER_STARE] = _citeste(stare) if semne[O.FISIER_STARE] else b""
    alegeri = _stare_refuzuri(date[O.FISIER_STARE].decode("utf-8"))
    candidati = {}
    for index, linii in indexuri.items():
        for i, rand in enumerate(linii):
            nume = _trimiteri(rand)
            if len(nume) != 1 or not rand.startswith("#SERVICE 1:"):
                continue
            n = nume[0]
            if O.e_propriu(n, locuri) or not n.endswith(index[len("bouquets"):]):
                continue
            flags = rand.split(":", 2)[1]
            if not flags.isdecimal() or int(flags) & (512 | 64 | 1) != 1:
                continue
            if n not in semne:
                semne[n] = _semn(os.path.join(director, n))
            if semne[n]:
                candidati.setdefault(n, []).append((index, i))

    def verifica():
        if any(_semn(os.path.join(director, n)) != s for n, s in semne.items()):
            raise OSError("the channel list changed")

    # Recheck file metadata each minute, but parse services only after a change.
    cheie = (director, configurati, semne)
    if aplica is None and _CACHE_SAT and _CACHE_SAT[0] == cheie:
        return _CACHE_SAT[1]
    eliminate = set()
    # Ignore unrelated edits and index rewrites when remembering a refusal.
    refuz = hashlib.sha256(repr(configurati).encode("ascii"))
    for n in sorted(candidati):
        continut = _citeste(os.path.join(director, n))
        if _doar_sateliti_lipsa(continut.decode("utf-8", "surrogateescape"), configurati):
            eliminate.add(n)
            refuz.update(os.fsencode(n))
            refuz.update(hashlib.sha256(continut).digest())
    verifica()
    ident = hashlib.sha256(repr((configurati, [(n, s) for n, s in semne.items()
                            if n != O.FISIER_STARE])).encode("utf-8", "surrogateescape")).hexdigest()
    oferta = None
    if eliminate and alegeri.get("refuz_sateliti") != refuz.hexdigest():
        oferta = {"id": ident, "numar": len(eliminate), "config": configurati}
    if aplica is None:
        _CACHE_SAT = (cheie, oferta)
        return oferta
    if not oferta or aplica[0] != ident:
        raise OSError("the satellite selection changed")
    schimbate = {}
    if aplica[1]:
        for n in eliminate:
            for index, i in candidati[n]:
                linii = indexuri[index]
                linii[i] = ""
                if i + 1 < len(linii) and linii[i + 1].startswith("#DESCRIPTION"):
                    linii[i + 1] = ""
        for index, linii in indexuri.items():
            nou = "".join(linii).encode("utf-8", "surrogateescape")
            if nou != date[index]:
                schimbate[index] = nou
        alegeri["scoase"] = sorted(set(alegeri.get("scoase", [])) | eliminate)
    else:
        alegeri["refuz_sateliti"] = refuz.hexdigest()
    schimbate[O.FISIER_STARE] = json.dumps(alegeri, sort_keys=True).encode("ascii")
    copie = _scrie_schimbari(schimbate, date, semne, verifica, director)
    return {"schimbate": list(schimbate) if aplica[1] else [], "dezlegat": True, "copie": copie}


def propunere_sateliti(director, configurati):
    try:
        return _plan_sateliti(director, configurati)
    except (OSError, ValueError) as e:
        O._jurnal("satellite bouquets: %s" % e)
        return None


def aplica_sateliti(director, configurati, ident, da):
    with _ZAVOR:
        return _plan_sateliti(director, configurati, (ident, da))


def intrebare_sateliti():
    if not _OFERTA_SAT:
        return None
    text = _("Ascunzi buchetele care au doar canale de pe sateliți neconfigurați?") + "\n" + (
        _("Buchete găsite: %d. Le poți adăuga din nou în editorul de canale.") % _OFERTA_SAT["numar"])
    return {"id": _OFERTA_SAT["id"], "text": text}


def arata_sateliti(oferta):
    global _OFERTA_SAT
    if oferta == _OFERTA_SAT:
        return
    from Tools.Notifications import AddNotificationWithIDCallback, RemovePopup
    from Screens.MessageBox import MessageBox
    veche, _OFERTA_SAT = _OFERTA_SAT, None
    if veche:
        RemovePopup(_ID_SAT)
    if not oferta or oferta["config"] != sateliti_configurati():
        return
    _OFERTA_SAT = oferta
    intrebare = intrebare_sateliti()
    def raspuns_tv(da=None):
        if _OFERTA_SAT == oferta and not raspuns_sateliti(oferta["id"], da is True):
            arata_sateliti(None)
            from Tools.Notifications import showWarning
            showWarning(_("Nu am putut confirma schimbarea listei. Încearcă din nou."))
    AddNotificationWithIDCallback(raspuns_tv, _ID_SAT, MessageBox, intrebare["text"],
                                  type=MessageBox.TYPE_YESNO, default=False)


def raspuns_sateliti(ident, da):
    if not _OFERTA_SAT or ident != _OFERTA_SAT["id"]:
        return False
    configurati = sateliti_configurati()
    if configurati != _OFERTA_SAT["config"]:
        arata_sateliti(None)
        return False
    def gata(rez):
        if rez is None:
            from Tools.Notifications import showWarning
            showWarning(mesaj_web())
    if not _porneste(lambda: aplica_sateliti(O.DIRECTOR, configurati, ident, da), gata,
                     eroare=_("Nu am putut confirma schimbarea listei. Încearcă din nou.")):
        return False
    arata_sateliti(None)
    return True


def cerere(director=O.DIRECTOR, la_gata=None):
    """Starts without waiting; result applies only on Enigma2 thread."""
    if la_gata is None and time.monotonic() - _INCERCAT < 2:
        return False
    def lucru():
        if os.name == 'posix' and director == O.DIRECTOR:
            from Tools.HdsProcesLent import ruleaza
            rez = ruleaza('Components.HdsReparaBuchete', {'director': director, 'fel': 'repara'}, timeout=None)
        else:
            rez = repara(director)
        if O._PAZA.get("pornire") == director:
            rez["oferta_lista"] = O.verifica_lista(director, pornire=True)
        return rez
    return _porneste(lucru, la_gata, vizibilitate=_instantaneu_vizibilitate())


def dupa_reincarcare():
    """An external editor can replace the bouquets without going through the importer."""
    global _REIA_REFERINTE
    if _LUCRU is not None:
        # Coalesce repeated uploads until the current snapshot has been consumed.
        _REIA_REFERINTE = True
        return True
    _REIA_REFERINTE = False
    director = O.DIRECTOR
    def lucru():
        if not any(os.path.isfile(os.path.join(director, n)) for n in _BUCHETE_REFERINTE):
            return {"schimbate": []}
        if os.name == 'posix':
            from Tools.HdsProcesLent import ruleaza
            return ruleaza('Components.HdsReparaBuchete', {'director': director, 'fel': 'referinte'}, timeout=None)
        return repara(director, doar_referinte=_BUCHETE_REFERINTE)
    return _porneste(lucru, None, doar_referinte=True)


def dezleaga(parinte, nume, la_gata, sterge=False, director=O.DIRECTOR):
    """Receives only names, not Enigma2 objects; reservation taken on main thread."""
    if (parinte not in O.INDEXURI and not _nume_disc_sigur(parinte)) or not _nume_disc_sigur(nume) or parinte == nume:
        return False
    def lucru():
        if os.name == 'posix' and director == O.DIRECTOR:
            from Tools.HdsProcesLent import ruleaza
            return ruleaza('Components.HdsReparaBuchete', {'director': director, 'fel': 'dezleaga',
                'parinte': parinte, 'nume': nume, 'sterge': sterge}, timeout=None)
        return _dezleaga(parinte, nume, director, sterge)
    return _porneste(lucru, la_gata,
                     eroare=_("Nu am putut confirma schimbarea listei. Încearcă din nou."))


def _porneste(functie, la_gata, eroare=None, vizibilitate=None, doar_referinte=False):
    global _LUCRU, _INCERCAT, _CEAS, _CALLBACK, _IMPORT, _EROARE, _MESAJ_ESEC
    global _CONTEXT_VIZIBILITATE
    if _LUCRU is not None or _ocupat():
        return False
    from enigma import eTimer
    import _thread
    from Components import HdsImportSurse
    if not HdsImportSurse.ocupa():
        return False
    _IMPORT = HdsImportSurse
    _EROARE = ""
    _MESAJ_ESEC = eroare
    _CALLBACK = la_gata
    _CONTEXT_VIZIBILITATE = vizibilitate
    if not doar_referinte:
        _INCERCAT = time.monotonic()
    _LUCRU = []
    cutie = _LUCRU
    configurati = sateliti_configurati() if vizibilitate is not None else ()
    def lucru():
        try:
            # Import and editor reservation remains until preia(). Enigma2
            # objects are verified exclusively in request/preia, on UI.
            rez = functie()
            if configurati and rez is not None:
                rez["sateliti"] = propunere_sateliti(O.DIRECTOR, configurati)
            cutie.append(rez)
        except Exception:
            cutie.append(None)
    _CEAS = None
    try:
        _CEAS = eTimer()
        _CEAS.callback.append(preia)
        _CEAS.start(100, False)
        _thread.start_new_thread(lucru, ())
    except Exception:
        if _CEAS is not None:
            _CEAS.stop()
        _LUCRU = None
        _IMPORT.elibereaza()
        _IMPORT = None
        _CALLBACK = None
        _CONTEXT_VIZIBILITATE = None
        _CEAS = None
        _EROARE = eroare or _("Lista nu s-a putut repara. Nu am șters niciun buchet.")
        _MESAJ_ESEC = None
        raise
    return True


def _cere_revenire(rez, callback):
    global _ULTIM
    _ULTIM = None
    try:
        return _porneste(lambda: _revino_referinte(rez), callback,
                         eroare=_("Lista nu s-a putut reîncărca. Copia este păstrată; verifică lista înainte de a reîncerca."))
    except Exception:
        return False


def preia():
    global _LUCRU, _ULTIM, _CALLBACK, _IMPORT, _EROARE, _MESAJ_ESEC
    global _CONTEXT_VIZIBILITATE
    if not _LUCRU or _editare_tv():
        return
    _CEAS.stop()
    rez, _LUCRU = _LUCRU[0], None
    if _IMPORT is not None:
        _IMPORT.elibereaza()
        _IMPORT = None
    callback, _CALLBACK = _CALLBACK, None
    _EROARE = (_MESAJ_ESEC or _("Lista nu s-a putut repara. Nu am șters niciun buchet.")) if rez is None else ""
    _MESAJ_ESEC = None
    instantaneu, _CONTEXT_VIZIBILITATE = _CONTEXT_VIZIBILITATE, None
    try:
        vizibile = _aplica_vizibilitate(rez, instantaneu) if rez is not None else False
    except Exception:
        if not rez or not rez.get("reconciliate"):
            raise
        if _cere_revenire(rez, callback):
            return
        _EROARE = _("Lista nu s-a putut reîncărca. Copia este păstrată; verifică lista înainte de a reîncerca.")
        if callback is not None:
            callback(None)
        return
    if rez and "sateliti" in rez:
        arata_sateliti(rez.pop("sateliti"))
    if rez and rez.get("utf8"):
        # BQI1912A: files rewritten in UTF-8 on the worker: enigma2 drops the old bytes it holds in memory
        reincarca_utf8(rez["utf8"])
    if rez and (rez["schimbate"] or vizibile):
        if rez["schimbate"]:
            _ULTIM = None if rez.get("dezlegat") else rez
        from enigma import eDVBDB
        try:
            if rez.get("lista_restaurata"):
                eDVBDB.getInstance().reloadServicelist()
            if rez["schimbate"]:
                eDVBDB.getInstance().reloadBouquets()
            _reface_lista(vizibile)
        except Exception:
            if rez.get("reconciliate"):
                if _cere_revenire(rez, callback):
                    return
            _EROARE = (_("Lista s-a scris pe disc, dar nu s-a putut reîncărca. Repornește interfața.")
                       if rez.get("dezlegat") else _("Lista s-a reparat pe disc, dar nu s-a putut reîncărca. Repornește interfața."))
        if rez.get("revenire_referinte"):
            _ULTIM = None
            if not _EROARE:
                _EROARE = _("Lista nu s-a putut reîncărca după actualizare. Am pus la loc lista anterioară.")
        try:
            from Tools.Notifications import AddNotification
            from Screens.MessageBox import MessageBox
            if not rez.get("dezlegat") and not (_EROARE and rez.get("lista_restaurata")):
                AddNotification(MessageBox, _EROARE or mesaj(rez),
                                type=MessageBox.TYPE_ERROR if _EROARE else MessageBox.TYPE_INFO, timeout=15)
        except Exception:
            pass
    if rez and "oferta_lista" in rez:
        O._PAZA.pop("pornire", None)
        O.intreaba_copie(rez.pop("oferta_lista"))
    if callback is not None:
        callback(None if _EROARE else rez)
    if _REIA_REFERINTE and _LUCRU is None:
        dupa_reincarcare()


def mesaj_web():
    return _EROARE or mesaj()


def stare_web():
    return {"result": not bool(_EROARE), "ocupat": _LUCRU is not None,
            "reparatie_buchete": mesaj_web(), **O.oferta_web()}


if __name__ == '__main__':
    import sys
    if sys.argv[1:] != ['--hds-proces']:
        raise SystemExit(2)
    cerere = json.loads(sys.stdin.buffer.read(32769))
    director = cerere['director']
    if cerere['fel'] == 'repara':
        rez = repara(director)
    elif cerere['fel'] == 'referinte':
        rez = repara(director, doar_referinte=_BUCHETE_REFERINTE)
    elif cerere['fel'] == 'dezleaga':
        parinte, nume = cerere['parinte'], cerere['nume']
        if (parinte not in O.INDEXURI and not _nume_disc_sigur(parinte)) or not _nume_disc_sigur(nume) or parinte == nume:
            raise SystemExit(2)
        rez = _dezleaga(parinte, nume, director, bool(cerere['sterge']))
    else:
        raise SystemExit(2)
    json.dump(rez, sys.stdout, ensure_ascii=True)
