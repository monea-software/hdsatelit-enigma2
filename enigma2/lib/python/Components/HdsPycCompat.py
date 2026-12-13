# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Adaptarea automata a bytecode-ului extern, fara lucru lent pe firul interfetei.

Sursele recuperate raman langa bytecode, cu amprente pentru actualizari. Importul
real, pe firul interfetei, este ultima verificare; nu executam pluginul in proba
si nu raportam succesul doar fiindca textul s-a compilat.
"""
import ast
import hashlib
import importlib
from importlib import machinery, util
import json
import os
import queue
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time

DECOMPILATOR = "/usr/bin/hds-pycdc"
# In interpretorul inglobat, sys.executable poate fi enigma2. Lansatorul
# trebuie sa porneasca Python, nu inca o interfata Enigma2.
PYTHON = "/usr/bin/python3" if os.name == "posix" else sys.executable
MAX_FISIER = 2 * 1024 * 1024
MAX_FISIERE = 256
MAX_TOTAL = 16 * 1024 * 1024
TIMP_DECOMPILARE = 20
REINCERCARE = 300
RADACINA = ""
_lucrari = {}
_rezultate = queue.Queue()
_coada = queue.Queue()
_zavor = threading.Lock()
_fir = None
_timer = None
_session = None
# PRF0212D: trezirea firului interfetei de catre lucrator (un capat de pipe + eSocketNotifier), in locul ceasului de 1 s
_trezire = None             # (citire, scriere, notificatorul)
_plugins = None
_motorInfo = (None, None)


def _t(text):
    try:
        return _(text)
    except NameError:
        return text


class AdaptareInCurs(ImportError):
    hdsPyc = True

    def __init__(self, cale, nume=None):
        super().__init__(_t("Se adaptează pluginul pentru această imagine."), name=nume, path=cale)


class OriginalNedisponibil(ImportError):
    hdsPycRecuperat = True

    def __init__(self, cale, versiune, motiv):
        super().__init__(motiv, path=cale)
        self.versiune, self.motiv = versiune, motiv


def suma(date):
    return hashlib.sha256(date).hexdigest()


def amprentaMotor():
    """SHA memorat pana la schimbarea executabilului; nu citeste pluginul."""
    global _motorInfo
    try:
        cale = os.path.realpath(DECOMPILATOR)
        date = os.stat(cale)
        if not stat.S_ISREG(date.st_mode) or date.st_size > 64 * 1024 * 1024:
            return None
        def semn(info):
            return (cale, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        cheie = semn(date)
        memorat = _motorInfo
        if memorat[0] == cheie:
            return memorat[1]
        digest, total = hashlib.sha256(), 0
        with open(cale, 'rb') as stream:
            while True:
                parte = stream.read(131072)
                if not parte:
                    break
                total += len(parte)
                if total > 64 * 1024 * 1024:
                    return None
                digest.update(parte)
        if semn(os.stat(cale)) != cheie:
            return None
        valoare = digest.hexdigest()
        _motorInfo = (cheie, valoare)
        return valoare
    except (OSError, TypeError, ValueError):
        return None


def citeste(cale):
    with open(cale, "rb") as f:
        date = f.read(MAX_FISIER + 1)
    if len(date) > MAX_FISIER:
        raise ValueError("bytecode/source too large: " + os.path.basename(cale))
    return date


def strain(cale):
    try:
        with open(cale, "rb") as f:
            cap = f.read(4)
        from Components.HdsAltPython import versiuneMagic
        return cap != util.MAGIC_NUMBER and len(cap) == 4 and cap[2:] == b"\r\n" and versiuneMagic(int.from_bytes(cap[:2], "little")) in ((3, 8), (3, 9), (3, 10), (3, 11), (3, 12), (3, 13))
    except (OSError, ValueError):
        return False


def sursa(cale):
    dosar, nume = os.path.split(cale)
    if os.path.basename(dosar) == "__pycache__":
        return os.path.join(os.path.dirname(dosar), nume.split(".cpython-", 1)[0] + ".py")
    return cale[:-1]


def refuzProvizoriu(eroare):
    """Versiunea citita din antet, pentru o functie proprie disponibila intre timp."""
    if not isinstance(eroare, AdaptareInCurs):
        return None
    cale = getattr(eroare, "path", None)
    if not isinstance(cale, str) or not strain(cale):
        return None
    from Components.HdsAltPython import AltPython, textVersiune, versiuneMagic
    with open(cale, "rb") as f:
        versiune = versiuneMagic(int.from_bytes(f.read(2), "little"))
    return AltPython(cale, textVersiune(versiune), getattr(eroare, "name", None))


def _motivOriginal(eroare):
    nume = getattr(eroare, "name", None)
    if isinstance(eroare, ModuleNotFoundError) and isinstance(nume, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,180}", nume):
        return _t("Lipsește modulul %s.") % nume
    if type(eroare) is ImportError:
        gasit = re.search(r"cannot import name ['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]", str(eroare))
        if gasit:
            return _t("Lipsește numele %s.") % gasit[1]
    return _t("Intrarea originală a eșuat (%s).") % type(eroare).__name__


def refuzRecuperat(cale, eroare):
    """Numai sursa generata neschimbata care apare chiar in stiva importului."""
    if not isinstance(cale, str) or not os.path.isabs(cale):
        return None
    root, candidat, vazute = os.path.realpath(cale), None, set()
    cadru = eroare.__traceback__
    try:
        while cadru is not None:
            fisier = os.path.realpath(cadru.tb_frame.f_code.co_filename)
            cadru = cadru.tb_next
            if fisier in vazute or not fisier.endswith('.py') or not fisier.startswith(root + os.sep):
                continue
            vazute.add(fisier)
            meta = _stareSursa(fisier)
            intrare = os.path.dirname(fisier) == root and os.path.basename(fisier) in ('plugin.py', '__init__.py')
            if not meta:
                if intrare and os.path.basename(fisier) == 'plugin.py':
                    return None
                continue
            if meta.get('metoda') not in ('source', 'bytecode') or suma(citeste(fisier)) != meta.get('sursa'):
                return None
            originale = [fisier + 'c', fisier + 'o']
            if isinstance(meta.get('cale'), str):
                originale.append(meta['cale'])
            original = None
            for nume in originale:
                nume = os.path.realpath(nume)
                if nume.startswith(root + os.sep) and sursa(nume) == fisier and strain(nume) and suma(citeste(nume)) == meta.get('bytecode'):
                    original = nume
                    break
            if original is None:
                return None
            if intrare:
                candidat = original
        if candidat is not None:
            from Components.HdsAltPython import textVersiune, versiuneMagic
            with open(candidat, 'rb') as f:
                versiune = textVersiune(versiuneMagic(int.from_bytes(f.read(2), 'little')))
            return OriginalNedisponibil(candidat, versiune, _motivOriginal(eroare))
    except (OSError, ValueError, TypeError):
        return None
    return None


def _dosar(cale):
    """Granita pluginului, sau dosarul convertorului/randatorului extern."""
    cale = os.path.realpath(cale)
    parti = cale.replace("\\", "/").split("/")
    for i, p in enumerate(parti):
        if p == "Plugins" and len(parti) > i + 3:
            return os.path.normpath("/".join(parti[:i + 3]))
        if p == "Components" and len(parti) > i + 2 and parti[i + 1] in ("Converter", "Renderer"):
            return os.path.normpath("/".join(parti[:i + 2]))
    return None


def _extern(nume):
    return nume.startswith(("Plugins.", "Components.Converter.", "Components.Renderer."))


# PRF0312A (03.12.2026): pe ZGEMMA H8.2H Plus paznicul prindea firul principal la facerea ecranelor in "_path_stat <-
# HdsPycCompat find_spec" (8 din 18 priviri): pentru fiecare import Plugins.*, Converter.*, Renderer.* cautatorul facea o
# cautare PathFinder in plus si un stat al marcajului .hds-pyc.json, iar pentru numele care nu exista inca 4 stat si 2
# listdir. Acum lista fiecarui dosar se tine in memorie (verificata dupa mtime cel mult o data pe PAS_LISTARE_S, stearsa la
# scrierea unui marcaj): cand primul dosar care are modulul il are ca sursa .py fara marcaj (cazul obisnuit), sau cand
# niciun dosar nu are nimic de adaptat pentru el, cautatorul raspunde None pe loc, ca inainte, fara apeluri de sistem.
PAS_LISTARE_S = 1.0
_LISTARI = {}


def _listare(dosar, verifica=False):
    memorie = sys.modules.get("Tools.HdsCautareTema")
    if memorie is not None:
        return memorie.retine("pyc-listare", (dosar, verifica), _listareDirect, dosar, verifica)
    return _listareDirect(dosar, verifica)


def _listareDirect(dosar, verifica=False):
    acum = time.monotonic()
    v = _LISTARI.get(dosar)
    if not verifica and v is not None and acum - v[0] < PAS_LISTARE_S:
        return v[2]
    mt = None
    if not verifica:
        try:
            info = os.stat(dosar)
            mt = info.st_mtime_ns
        except OSError:
            _LISTARI[dosar] = (acum, None, None)
            return None
        if v is not None and v[1] == mt:
            _LISTARI[dosar] = (acum, mt, v[2])
            return v[2]
    # Un bytecode poate aparea imediat, inclusiv cu acelasi mtime al
    # directorului. In afara fotografiei ecranului citim cache-ul proaspat.
    try:
        # PathFinder a citit deja acelasi director. Pe POSIX numele lui sunt
        # neschimbate; refolosim lista numai pentru exact acelasi mtime.
        # Windows normalizeaza sufixele, deci acolo citim numele originale.
        cautator = sys.path_importer_cache.get(dosar)
        if (not verifica and os.name == 'posix' and type(cautator) is machinery.FileFinder
                and mt is not None and getattr(cautator, '_path_mtime', None) == info.st_mtime):
            nume = frozenset(cautator._path_cache)
        else:
            nume = frozenset(os.listdir(dosar))
    except OSError:
        nume = None
    _LISTARI[dosar] = (acum, mt, nume)
    return nume


def _nimicDeAdaptat(fullname, path):
    """Adevarat cand cautarea de mai jos ar da sigur None: primul dosar din path care are modulul il are ca sursa .py (sau
    pachet cu __init__.py) fara marcajul .hds-pyc.json, ori niciun dosar n-are nici sursa, nici bytecode, nici __pycache__."""
    simplu = fullname.rsplit(".", 1)[-1]
    for dosar in path:
        if not isinstance(dosar, str):
            return False
        lista = _listare(dosar)
        if lista is None:
            continue
        if simplu in lista:
            sub = _listare(os.path.join(dosar, simplu))
            if sub is None:
                return False
            if any("__init__" + ext in sub for ext in machinery.EXTENSION_SUFFIXES):
                return True
            if "__init__.py" in sub:
                return "__init__.py.hds-pyc.json" not in sub
            if _areBytecode(sub, "__init__", os.path.join(dosar, simplu)):
                return False
        if any(simplu + ext in lista for ext in machinery.EXTENSION_SUFFIXES):
            return True
        if simplu + ".py" in lista:
            return simplu + ".py.hds-pyc.json" not in lista
        if _areBytecode(lista, simplu, dosar):
            return False
    return True


def _areBytecode(lista, simplu, dosar):
    if simplu + ".pyc" in lista or simplu + ".pyo" in lista:
        return True
    if "__pycache__" not in lista:
        return False
    cache = _listare(os.path.join(dosar, "__pycache__"), True)
    if cache is None:
        return True
    # Numai formele recunoscute de _candidati pot necesita adaptarea. Un cache
    # al altui modul nu cere nici o cautare PathFinder in plus, nici scanare.
    return any(simplu + ".cpython-3%d%s.pyc" % (v, opt) in cache
        for v in (8, 9, 10, 11, 12, 13) for opt in ("", ".opt-1", ".opt-2"))


def _stareSursa(cale):
    try:
        with open(cale + ".hds-pyc.json", encoding="utf-8") as f:
            date = json.loads(f.read(65536))
        return date if isinstance(date, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def actuala(cale):
    """O sursa a utilizatorului are intaietate; una generata urmareste .pyc nou."""
    py = sursa(cale)
    if not os.path.isfile(py):
        return False
    st = _stareSursa(py)
    if not st:
        return True
    try:
        # Sursa editata ulterior nu se suprascrie.
        if suma(citeste(py)) != st.get("sursa"):
            return True
        if suma(citeste(cale)) != st.get("bytecode"):
            return False
        if st.get('metoda') == 'bytecode' and isinstance(st.get('lipsesc'), list) and st['lipsesc']:
            motor = amprentaMotor()
            if motor and motor != st.get('motor'):
                return False
        return True
    except (OSError, ValueError):
        return True


def _scrie(cale, date):
    fd, tmp = tempfile.mkstemp(prefix=".hds-pyc-", dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(date)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, cale)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def verificaText(date, cale):
    """compile() foloseste chiar Python-ul imaginii, fara importuri cu efecte."""
    compile(date, cale, "exec", dont_inherit=True)
    return date


def lipsa(modul, functie):
    text = _t("Funcția %s din %s nu a putut fi adaptată.") % (functie, modul)
    print("[HdsPycCompat] " + text)
    raise RuntimeError(text)


def partiRecuperate(text, cale):
    """Un marker al motorului opreste numai functia afectata, cu numele exact.

    La nivel de modul/clasa nu ascundem instructiuni pierdute sub un succes.
    """
    arbore = ast.parse(text, filename=cale)
    if not arbore.body:
        raise ValueError("no recovered module instructions")
    markeri = [i for i, r in enumerate(text.splitlines(), 1) if re.match(r"\s*# UNIMPLEMENTED:", r)]
    probleme, lipsesc = [], []
    for rand in markeri:
        functii = [n for n in ast.walk(arbore) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno < rand <= n.end_lineno]
        probleme.append((rand, min(functii, key=lambda n: n.end_lineno - n.lineno) if functii else None))
    # Unele apeluri pierdute de motor sunt emise drept None(...), fara marker.
    # Argumentele initiale/decoratorii nu sunt corpul functiei: la nivel de
    # modul trebuie refuzati, iar intr-o functie exterioara o opresc pe aceasta.
    parinti = {copil: parinte for parinte in ast.walk(arbore) for copil in ast.iter_child_nodes(parinte)}
    for apel in ast.walk(arbore):
        if not isinstance(apel, ast.Call) or not isinstance(apel.func, ast.Constant):
            continue
        curent, functie = apel, None
        while curent in parinti:
            parinte = parinti[curent]
            if isinstance(parinte, (ast.FunctionDef, ast.AsyncFunctionDef)) and curent in parinte.body:
                functie = parinte
                break
            curent = parinte
        probleme.append((apel.lineno, functie))
    for rand, functie in probleme:
        if functie is None:
            raise ValueError("unrecovered module/class instruction at line %d" % rand)
        calificare, curent = [functie.name], functie
        while curent in parinti:
            curent = parinti[curent]
            if isinstance(curent, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                calificare.append(curent.name)
        nume = ".".join(reversed(calificare))
        lipsesc.append(nume)
        functie.body = ast.parse("from Components.HdsPycCompat import lipsa\nlipsa(__name__, %r)" % nume).body
    if lipsesc:
        ast.fix_missing_locations(arbore)
        text = ast.unparse(arbore) + "\n"
    return verificaText(text.encode("utf-8"), cale), sorted(set(lipsesc))


def decompileaza(cale):
    """Proces separat cu timp, memorie si iesire limitate. Niciun shell."""
    # Limitele se aplica numai copilului, printr-un mic lansator Python; nu
    # folosim preexec_fn intr-un proces Enigma2 cu mai multe fire.
    lansator = ("import os,resource,sys; "
        "resource.setrlimit(resource.RLIMIT_AS,(268435456,268435456)); "
        "resource.setrlimit(resource.RLIMIT_CPU,(15,15)); "
        "resource.setrlimit(resource.RLIMIT_FSIZE,(2097152,2097152)); "
        "os.execv(sys.argv[1],sys.argv[1:])")
    cmd = [PYTHON, "-I", "-c", lansator, DECOMPILATOR, cale] if os.name == "posix" else [DECOMPILATOR, cale]
    with tempfile.TemporaryFile() as iesire, tempfile.TemporaryFile() as erori:
        proces = subprocess.Popen(cmd, stdout=iesire, stderr=erori, close_fds=True)
        try:
            cod = proces.wait(timeout=TIMP_DECOMPILARE)
        except BaseException:
            proces.kill()
            proces.wait()
            raise
        iesire.seek(0)
        date = iesire.read(MAX_FISIER + 1)
        erori.seek(0)
        diagnostic = erori.read(4096).decode("utf-8", "replace")
    if cod or not date.strip() or len(date) > MAX_FISIER:
        raise ValueError("decompiler exit %s: %s" % (cod, diagnostic[:300]))
    return partiRecuperate(date.decode("utf-8"), sursa(cale))


def inventar(dosar):
    rezultat, total = [], 0
    for curent, directoare, fisiere in os.walk(dosar, followlinks=False):
        directoare[:] = sorted(d for d in directoare if not d.startswith(".") and not os.path.islink(os.path.join(curent, d)))
        for nume in sorted(fisiere):
            cale = os.path.join(curent, nume)
            if not nume.endswith((".pyc", ".pyo")) or os.path.islink(cale) or not strain(cale) or actuala(cale):
                continue
            total += os.path.getsize(cale)
            if len(rezultat) >= MAX_FISIERE or total > MAX_TOTAL:
                raise ValueError("plugin bytecode budget")
            rezultat.append(cale)
    return rezultat


def adapteaza(dosar):
    """Lucrator pur pentru PC si imagine; nicio functie din plugin executata."""
    from Components import HdsPycSurse
    cai = inventar(dosar)
    initiale = {c: suma(citeste(c)) for c in cai}
    relative = {c: os.path.relpath(sursa(c), dosar).replace(os.sep, "/") for c in cai}
    originale = HdsPycSurse.recupereaza(dosar, set(relative.values()), RADACINA) if cai else {}
    rezultat = {"dosar": dosar, "scrise": [], "lipsesc": [], "erori": [],
        "semne": {c: (os.stat(c).st_size, os.stat(c).st_mtime_ns) for c in cai}}
    for cale in cai:
        try:
            rel = relative[cale]
            lipsesc = []
            motor = None
            if rel in originale:
                try:
                    date = verificaText(originale[rel], sursa(cale))
                    metoda = "source"
                except (SyntaxError, ValueError):
                    motor = amprentaMotor()
                    date, lipsesc = decompileaza(cale)
                    metoda = "bytecode"
            else:
                motor = amprentaMotor()
                date, lipsesc = decompileaza(cale)
                metoda = "bytecode"
            if suma(citeste(cale)) != initiale[cale]:
                raise ValueError("bytecode changed during recovery")
            if actuala(cale):
                continue
            py = sursa(cale)
            # Marcajul se scrie primul: la o intrerupere nu ramane o sursa
            # generata luata drept sursa originala dupa urmatorul update.
            meta = {"bytecode": initiale[cale], "sursa": suma(date), "cale": cale, "metoda": metoda, "lipsesc": lipsesc}
            if metoda == 'bytecode':
                meta['motor'] = motor
            _scrie(py + ".hds-pyc.json", json.dumps(meta, ensure_ascii=True).encode("utf-8"))
            _scrie(py, date)
            _LISTARI.pop(os.path.dirname(py), None)
            rezultat["scrise"].append(rel)
            rezultat["lipsesc"].extend(rel + ":" + n for n in lipsesc)
        except Exception as exc:
            rezultat["erori"].append(relative[cale] + ": " + str(exc)[:350])
    return rezultat


def cere(cale):
    global _fir
    dosar = _dosar(cale)
    if not dosar:
        return
    st = os.stat(cale)
    semn = (cale, st.st_size, st.st_mtime_ns)
    motor = amprentaMotor()
    with _zavor:
        vechi = _lucrari.get(dosar)
        neschimbat = vechi and vechi.get('motor', motor) == motor and (vechi.get("semn") == semn or vechi.get("semne", {}).get(cale) == semn[1:])
        if vechi and (vechi["stare"] == "lucru" or (neschimbat and time.monotonic() - vechi["timp"] < REINCERCARE)):
            return
        _lucrari[dosar] = {"stare": "lucru", "timp": time.monotonic(), "semn": semn, "motor": motor}
        _coada.put(dosar)
        if _fir is None or not _fir.is_alive():
            _fir = threading.Thread(target=_lucreaza, name="hds-pyc", daemon=True)
            _fir.start()


def _lucreaza():
    while True:
        try:
            dosar = _coada.get_nowait()
        except queue.Empty:
            # Un singur lucrator pe sesiune; coada poate primi in acelasi
            # moment cu iesirea, de aceea decizia se ia sub acelasi zavor.
            with _zavor:
                if _coada.empty():
                    global _fir
                    _fir = None
                    return
            continue
        try:
            rezultat = adapteaza(dosar)
        except Exception as exc:
            rezultat = {"dosar": dosar, "scrise": [], "lipsesc": [], "erori": [str(exc)[:350]]}
        with _zavor:
            _lucrari[dosar] = dict(rezultat, stare="pregatit", timp=time.monotonic(), semn=_lucrari[dosar].get("semn"))
        _rezultate.put(rezultat)
        _trezeste()


def textStare(dosar):
    st = _lucrari.get(os.path.realpath(dosar), {})
    if st.get("stare") == "lucru":
        return _t("Se adaptează pluginul pentru această imagine.")
    if st.get("erori"):
        return _t("Adaptare incompletă: %s") % st["erori"][0].replace("\n", " ")[:180]
    if st.get("lipsesc"):
        return _t("Plugin adaptat; funcții indisponibile: %s") % ", ".join(st["lipsesc"])[:180]
    if st.get("stare") == "gata":
        return _t("Plugin adaptat pentru această imagine.")
    return ""


def _mesaj(text):
    print("[HdsPycCompat] " + text)
    try:
        from Components import HdsModuleLipsa
        HdsModuleLipsa._mesaj(text)
    except Exception:
        pass


def pompa():
    """Numai firul interfetei importa si activeaza descriptorii recuperati."""
    if _plugins is None:
        return
    rezultate = []
    while True:
        try:
            rezultate.append(_rezultate.get_nowait())
        except queue.Empty:
            break
    if not rezultate:
        return
    importlib.invalidate_caches()
    from Tools.Directories import resolveFilename, SCOPE_PLUGINS
    try:
        _plugins.readPluginList(getattr(_plugins, "hdsPycDirector", None) or resolveFilename(SCOPE_PLUGINS))
    except Exception as exc:
        for r in rezultate:
            _lucrari[r["dosar"]].update(stare="eroare", erori=[str(exc)[:350]])
            _mesaj(os.path.basename(r["dosar"]) + ": " + textStare(r["dosar"]))
        return
    erori = {os.path.realpath(e["path"]): e for e in _plugins.erori.values()}
    amanate = {os.path.realpath(p): p for p in _plugins.amanate}
    for r in rezultate:
        dosar = r["dosar"]
        st = _lucrari[dosar]
        if st["stare"] == "lucru":
            # Intre recuperare si recitire a venit o alta versiune a
            # pachetului. Rezultatul vechi nu schimba lucrarea noua.
            continue
        if dosar in erori:
            st["erori"] = r["erori"] + [erori[dosar].get("mesaj", "import")]
            st["stare"] = "eroare"
        elif any(getattr(p, "hdsAlternativaProprie", False) and p.path and os.path.realpath(p.path) == dosar for p in _plugins.pluginList):
            motiv = next((getattr(p, "hdsPycUltimaEroare", None) for p in _plugins.pluginList
                if getattr(p, "hdsAlternativaProprie", False) and p.path and os.path.realpath(p.path) == dosar and getattr(p, "hdsPycUltimaEroare", None)), None)
            st.update(stare="eroare", erori=r["erori"] or [
                motiv or _t("Intrarea originală nu a putut fi adaptată. Funcția imaginii rămâne disponibilă.")])
        elif r["scrise"]:
            try:
                _plugins.activeazaAcum([amanate.get(dosar, dosar)], _session)
                st["stare"] = "gata"
            except Exception as exc:
                st.update(stare="eroare", erori=[str(exc)[:350]])
        else:
            st["stare"] = "eroare"
        # Descrierea este citita de aceleasi inventare pe ecran si in web.
        if st["stare"] == "gata":
            for p in _plugins.pluginList:
                if p.path and os.path.realpath(p.path) == dosar:
                    descriere = getattr(p, "description", "") or ""
                    mesaj = textStare(dosar)
                    if mesaj not in descriere:
                        p.description = (descriere + "\n" + mesaj).strip()
        _mesaj(os.path.basename(dosar) + ": " + (textStare(dosar) or _t("Adaptarea pluginului a eșuat.")))
        for detaliu in r["erori"] + r["lipsesc"]:
            print("[HdsPycCompat] %s: %s" % (dosar, detaliu))


def _trezeste():
    """Pe firul lucratorului, dupa fiecare rezultat: un octet in pipe trezeste firul interfetei (pompa)."""
    t = _trezire
    if t is not None:
        try:
            os.write(t[1], b"x")
        except OSError:
            pass                # pipe plin: firul interfetei are deja de citit


def _laTrezire(_ce=None):
    t = _trezire
    if t is not None:
        try:
            while os.read(t[0], 4096):
                pass
        except OSError:
            pass
    pompa()


def porneste(session):
    """PRF0212D (02.12.2026, Eduard 11:17: mai rapida decat oricare alta imagine): pompa nu mai ruleaza la fiecare
    secunda cat merge interfata (o trezire a buclei enigma2 in repaus), ci cand lucratorul are un rezultat: el scrie un
    octet intr-un pipe, iar un eSocketNotifier pe celalalt capat cheama pompa pe firul interfetei. O data, la 1 s dupa
    pornire, pompa ruleaza oricum (rezultatele venite inaintea pipe-ului), ca primul pas al ceasului de dinainte. Fara
    pipe (nu se poate face), ceasul de 1 s, ca inainte."""
    global _timer, _session, _trezire
    _session = session
    if _timer is None:
        from enigma import eTimer
        _timer = eTimer()
        _timer.callback.append(pompa)
        if _trezire is None:
            r = w = None
            try:
                from enigma import eSocketNotifier
                r, w = os.pipe()
                os.set_blocking(r, False)
                os.set_blocking(w, False)
                n = eSocketNotifier(r, 1)     # POLLIN
                n.callback.append(_laTrezire)
                _trezire = (r, w, n)
            except Exception as exc:
                print("[HdsPycCompat] trezirea prin pipe nu merge (%r): ceasul de 1 s" % (exc,))
                _trezire = None
                for fd in (r, w):
                    if fd is not None:
                        try:
                            os.close(fd)
                        except OSError:
                            pass
        if _trezire is not None:
            _timer.start(1000, True)
        else:
            _timer.start(1000, False)


def dupaCitire(plugins, directory=None):
    global _plugins
    _plugins = plugins
    if directory is not None:
        plugins.hdsPycDirector = directory


def _candidati(nume, path):
    simplu = nume.rsplit(".", 1)[-1]
    for dosar in path:
        for baza, pachet in ((os.path.join(dosar, simplu, "__init__"), True), (os.path.join(dosar, simplu), False)):
            for ext in (".pyc", ".pyo"):
                yield baza + ext, pachet
            cache = os.path.join(os.path.dirname(baza), "__pycache__")
            # JRZ0112C c0c6eb8a: aceleasi versiuni ca strain() (3.8-3.13); numai 3.11/3.12 lasa ModuleNotFoundError
            # pentru un submodul adus doar ca __pycache__/<nume>.cpython-310.pyc.
            try:
                for n in sorted(_listare(cache, True) or ()):
                    if re.fullmatch(re.escape(os.path.basename(baza)) + r"\.cpython-3(?:8|9|10|11|12|13)(?:\.opt-[12])?\.pyc", n):
                        yield os.path.join(cache, n), pachet
            except OSError:
                pass


class Cautator:
    hdsPycCompat = True

    def invalidate_caches(self):
        _LISTARI.clear()
        memorie = sys.modules.get("Tools.HdsCautareTema")
        if memorie is not None:
            memorie.invalideaza()

    def find_spec(self, fullname, path=None, target=None):
        if path is None or not _extern(fullname):
            return None
        try:
            if _nimicDeAdaptat(fullname, path):
                return None
        except Exception:
            pass
        existent = machinery.PathFinder.find_spec(fullname, path, target)
        if existent and isinstance(existent.loader, machinery.ExtensionFileLoader):
            return None
        if existent and isinstance(existent.loader, machinery.SourceFileLoader) and not os.path.isfile(existent.origin + ".hds-pyc.json"):
            return None
        if existent and isinstance(existent.loader, machinery.SourcelessFileLoader) and not strain(existent.origin):
            return None
        for cale, pachet in _candidati(fullname, path):
            if not os.path.isfile(cale):
                continue
            if not strain(cale):
                # O actualizare poate aduce deja bytecode pentru Python-ul
                # imaginii. Sursa generata din versiunea veche nu-l umbreste.
                if existent and isinstance(existent.loader, machinery.SourceFileLoader) and sursa(cale) == existent.origin and not actuala(cale):
                    loader = machinery.SourcelessFileLoader(fullname, cale)
                    return util.spec_from_file_location(fullname, cale, loader=loader,
                        submodule_search_locations=[os.path.dirname(sursa(cale))] if pachet else None)
                continue
            if actuala(cale):
                # Python prefera singur .py; inclusiv pentru un cache strain.
                return util.spec_from_file_location(fullname, sursa(cale), submodule_search_locations=[os.path.dirname(sursa(cale))] if pachet else None)
            if fullname.rpartition(".")[0] in ("Components.Converter", "Components.Renderer"):
                # Contractul implementat de imagine ramane disponibil imediat.
                # Numele necunoscute merg in continuare la adaptarea bytecode-ului.
                from Components import Converter
                cautator = getattr(Converter, "NumeOea", None)
                if cautator is not None:
                    rezerva = cautator.find_spec(fullname)
                    if rezerva is not None:
                        return rezerva
            cere(cale)
            raise AdaptareInCurs(cale, fullname)
        return None


def instaleaza():
    if any(getattr(f, "hdsPycCompat", False) for f in sys.meta_path):
        return
    sys.meta_path.insert(0, Cautator())
    original = machinery.SourcelessFileLoader.get_code

    def get_code(loader, fullname):
        cale = loader.path
        if _dosar(cale) and strain(cale):
            if actuala(cale):
                return machinery.SourceFileLoader(fullname, sursa(cale)).get_code(fullname)
            cere(cale)
            raise AdaptareInCurs(cale, fullname)
        return original(loader, fullname)

    machinery.SourcelessFileLoader.get_code = get_code
