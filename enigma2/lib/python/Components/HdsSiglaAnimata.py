# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Sigla video, proces separat inaintea interfetei. Numai modele probate.

Nu importa enigma/PIL/Twisted si nu modifica daemonul video al placii.
Manifestul de constructie identifica exact modelul, cipul, playerul si proba.
Lipsa lui sau o proba incompleta pastreaza pornirea fixa existenta.
"""
import json
import os

MANIFEST = "/usr/share/hdsatelit/sigla-animata.json"
SETARE = "/etc/enigma2/hds-sigla-animata"
SOCKET = "/run/hds-sigla-animata/player.sock"
MAX_FILM = 2_000_000
MIN_LIBER = 8 * 1024 * 1024


def _t(text):
    try:
        return _(text)
    except NameError:
        return text


def _citeste(cale, limita=16384):
    try:
        with open(cale, "r") as f:
            return f.read(limita).strip()
    except OSError:
        return ""


def _cale(root, cale):
    return root + cale


def profil(root=""):
    """Nu deduce familia din arhitectura sau dintr-un nume de model izolat."""
    model = _citeste(_cale(root, "/proc/stb/info/boxtype"), 128)
    if not model:
        model = _citeste(_cale(root, "/proc/stb/info/model"), 128)
    chip = _citeste(_cale(root, "/proc/stb/info/chipset"), 128)
    try:
        m = json.loads(_citeste(_cale(root, MANIFEST)))
        if not isinstance(m, dict) or not isinstance(m.get("modele"), dict):
            return None
        p = m["modele"][model]
        if not isinstance(p, dict) or not chip or m.get("versiune") != 1 or p.get("chip") != chip:
            return None
        # Validarea include timpul pana la prima tasta, nu numai decodarea.
        proba = p.get("proba")
        if p.get("validat") is not True or not isinstance(proba, dict):
            return None
        if not all(proba.get(k) is True for k in ("redare", "bucla", "predare")):
            return None
        inainte, dupa = proba.get("prima_tasta_inainte_ms"), proba.get("prima_tasta_dupa_ms")
        if (type(inainte) not in (int, float) or type(dupa) not in (int, float)
                or not 0 < dupa <= inainte or not proba.get("referinta")):
            return None
        if p.get("familie") not in ("bcm", "hisi", "amlogic", "sh4"):
            return None
        if p.get("player") != "/usr/bin/exteplayer3":
            return None
        if p.get("film") not in ("/usr/share/bootvideo.mp4", "/usr/share/bootvideo.m2v"):
            return None
        player, film = _cale(root, p["player"]), _cale(root, p["film"])
        if not os.access(player, os.X_OK) or not 128 < os.path.getsize(film) < MAX_FILM:
            return None
        with open(film, "rb") as f:
            antet = f.read(12)
        if p["film"].endswith(".m2v"):
            if not antet.startswith(b"\x00\x00\x01\xb3"):
                return None
        elif antet[4:8] != b"ftyp":
            return None
        st = os.statvfs(os.path.dirname(film)) if hasattr(os, "statvfs") else None
        if st is not None and st.f_bavail * st.f_frsize < MIN_LIBER:
            return None
        return dict(p, model=model)
    except (ValueError, KeyError, TypeError, OSError):
        return None


def stare(root=""):
    p = profil(root)
    alegere = _citeste(_cale(root, SETARE), 8)
    activa = alegere == "da" if alegere in ("da", "nu") else p is not None
    return {"activa": activa, "disponibila": p is not None,
            "film": p["film"] if p else "", "implicita": p is not None,
            "message": _t("Se vede de la următoarea pornire.") if p else
            _t("Pe acest receptor se păstrează sigla fixă până la verificarea animației.")}


def seteaza(activa, root=""):
    if not isinstance(activa, bool):
        raise ValueError("alegere invalida")
    dest = _cale(root, SETARE)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    # O alegere intreaga sau cea anterioara, inclusiv dupa intreruperea curentului.
    import tempfile
    fd, temp = tempfile.mkstemp(prefix=".hds-sigla-", dir=os.path.dirname(dest))
    try:
        with os.fdopen(fd, "w") as f:
            f.write("da\n" if activa else "nu\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, dest)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return stare(root)


def comanda(p, root=""):
    # -i este bucla nativa: fara procese/decodoare noi la fiecare repetare.
    # Fisierul e local, fara audio; nu exista adrese sau argumente venite din web.
    return [_cale(root, p["player"]), _cale(root, p["film"]), "-i", "-p", "19"]


def _ocupat(root=""):
    """Lacatul de durata, nu un PID refolosibil sau un socket ramas dupa crash."""
    import fcntl
    dosar = os.path.dirname(_cale(root, SOCKET))
    try:
        with open(os.path.join(dosar, "lock"), "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return False
            except BlockingIOError:
                return True
    except FileNotFoundError:
        return False
    except OSError:
        # EIO/EMFILE/EACCES nu dovedesc eliberarea decodorului.
        return True


def vie(root=""):
    return os.path.exists(_cale(root, SOCKET)) and _ocupat(root)


def opreste(root="", termen=0.25):
    try:
        return _opreste(root, termen)
    except OSError:
        return not _ocupat(root)


def _opreste(root="", termen=0.25):
    """Predarea se incheie numai dupa iesirea procesului propriu al playerului.

    Fara PID salvat si fara killall: socketul nu poate omori un PID refolosit.
    Cand nu ruleaza animatia, niciun proces nou si nicio asteptare.
    """
    import fcntl
    import socket
    import time
    cale = _cale(root, SOCKET)
    dosar = os.path.dirname(cale)
    if not os.path.isdir(dosar) and not os.path.exists(_cale(root, MANIFEST)):
        return True
    os.makedirs(dosar, mode=0o700, exist_ok=True)
    limita = time.monotonic() + termen
    # Bariera scurta serializeaza check(gata), bind si Popen fata de predare.
    with open(os.path.join(dosar, "bariera"), "a") as gate:
        while True:
            try:
                fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= limita:
                    return False
                time.sleep(0.002)
        with open(os.path.join(dosar, "gata"), "w") as f:
            f.write("gata\n")
    if not _ocupat(root):
        return True
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(max(0.001, limita - time.monotonic()))
            s.connect(cale)
            s.sendall(b"stop\n")
            return s.recv(16) == b"gata\n"
    except OSError:
        return not _ocupat(root)


def _inchide_intrare(player):
    try:
        if player.stdin is not None:
            player.stdin.close()
    except OSError:
        pass


def _inchide_player(player):
    import subprocess
    if player.poll() is not None:
        _inchide_intrare(player)
        return True
    # Canalul de comenzi ramane deschis. /dev/null pe stdin ar tine select()
    # treaz continuu in player si ar consuma un nucleu in timpul pornirii.
    if player.stdin is not None and not getattr(player, "_hds_quit_cerut", False):
        player._hds_quit_cerut = True
        try:
            player.stdin.write(b"q\n")
            player.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            player.wait(timeout=0.08)
            _inchide_intrare(player)
            return True
        except subprocess.TimeoutExpired:
            pass
    # Playerul nativ foloseste fire, wrapperul instalat face exec. Popen tine
    # identitatea copilului; send_signal verifica iesirea, fara killall/PGID stale.
    player.terminate()
    try:
        player.wait(timeout=0.08)
    except subprocess.TimeoutExpired:
        player.kill()
        try:
            player.wait(timeout=0.08)
        except subprocess.TimeoutExpired:
            return False
    _inchide_intrare(player)
    return True


def asteaptaPredare(nav, fabrica_ceas=None, root=""):
    """Daca oprirea nu a confirmat, tastele merg, prima redare asteapta decodorul."""
    if opreste(root):
        return None
    if fabrica_ceas is None:
        from enigma import eTimer as fabrica_ceas
    ceas = fabrica_ceas()
    original = nav.playService
    cerere = []
    def amanat(*args, **kwargs):
        cerere[:] = [(args, kwargs)]
        return 0
    def verifica():
        if not opreste(root, termen=0.001):
            return
        ceas.stop()
        nav.playService = original
        if cerere:
            args, kwargs = cerere.pop()
            original(*args, **kwargs)
    nav.playService = amanat
    try:
        ceas.callback.append(verifica)
    except AttributeError:
        # Conexiunea trebuie tinuta pana la finalul predarii.
        nav._hds_sigla_conexiune = ceas.timeout.connect(verifica)
    nav._hds_sigla_ceas = ceas
    ceas.start(50, False)
    return ceas


def _copil_legat(parinte):
    """Numai in copilul single-threaded, intre fork si exec pe Linux."""
    import ctypes
    import signal
    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
        os._exit(126)
    if os.getppid() != parinte:
        os._exit(126)


def _rezerva(root, lock_fd):
    """Refoloseste utilitarul placii pentru cadrul fix, fara a-i opri daemonii."""
    import subprocess
    player = _cale(root, "/usr/bin/showiframe")
    film = _cale(root, "/usr/share/backdrop.mvi")
    if not os.path.isfile(film):
        film = _cale(root, "/usr/share/bootlogo.mvi")
    if os.access(player, os.X_OK) and os.path.isfile(film):
        parinte = os.getpid()
        p = subprocess.Popen([player, film], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            pass_fds=(lock_fd,), preexec_fn=lambda: _copil_legat(parinte))
        try:
            p.wait(timeout=0.3)
        except subprocess.TimeoutExpired:
            while not _inchide_player(p):
                p.wait()


def ruleaza(root="", durata_maxima=120):
    """Supervizor cu prioritate mica, iesire la predare/eroare/120 s, niciun restart."""
    import fcntl
    import signal
    import socket
    import subprocess
    import time
    p = profil(root)
    if not p or not stare(root)["activa"]:
        return 0
    cale = _cale(root, SOCKET)
    dosar = os.path.dirname(cale)
    os.makedirs(dosar, mode=0o700, exist_ok=True)
    # Lacatul ramane pana dupa iesirea playerului: doua init-uri nu iau decodorul simultan.
    with open(os.path.join(dosar, "lock"), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0
        gata = os.path.join(dosar, "gata")
        if os.path.exists(gata):
            return 0
        player = None
        oprire = [False]
        def semnal(*args):
            oprire[0] = True
        signal.signal(signal.SIGTERM, semnal)
        signal.signal(signal.SIGINT, semnal)
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                with open(os.path.join(dosar, "bariera"), "a") as gate:
                    fcntl.flock(gate, fcntl.LOCK_EX)
                    if os.path.exists(gata):
                        return 0
                    if os.path.lexists(cale):
                        os.unlink(cale)
                    s.bind(cale)
                    os.chmod(cale, 0o600)
                    s.listen(1)
                    s.settimeout(0.1)
                    parinte = os.getpid()
                    player = subprocess.Popen(comanda(p, root), stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        close_fds=True, start_new_session=True, pass_fds=(lock.fileno(),),
                        preexec_fn=lambda: _copil_legat(parinte))
                sfarsit = time.monotonic() + durata_maxima
                while not oprire[0] and time.monotonic() < sfarsit and player.poll() is None:
                    try:
                        conn, _ = s.accept()
                    except socket.timeout:
                        continue
                    with conn:
                        conn.settimeout(0.1)
                        try:
                            if conn.recv(16) == b"stop\n":
                                oprit = _inchide_player(player)
                                conn.sendall(b"gata\n" if oprit else b"ocupat\n")
                                break
                        except OSError:
                            pass
        except OSError as e:
            print("[hds-sigla-animata] rezerva fixa: %s" % e)
        finally:
            if player is not None:
                while not _inchide_player(player):
                    # Nu declara decodorul liber cat un copil blocat in driver exista.
                    time.sleep(0.05)
            with open(os.path.join(dosar, "bariera"), "a") as gate:
                fcntl.flock(gate, fcntl.LOCK_EX)
                if not os.path.exists(gata):
                    _rezerva(root, lock.fileno())
                with open(gata, "w") as f:
                    f.write("gata\n")
            if os.path.lexists(cale):
                os.unlink(cale)
    return 0


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["ruleaza"]:
        sys.exit(ruleaza())
    if sys.argv[1:] == ["opreste"]:
        sys.exit(0 if opreste() else 1)
    if sys.argv[1:] == ["vie"]:
        sys.exit(0 if vie() else 1)
    sys.exit(2)
