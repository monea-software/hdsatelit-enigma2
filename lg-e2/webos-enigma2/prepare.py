# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""Adapts, in a staging folder, the few files of the system of Enigma2 (sistem.tar.gz of the Android application) that differ on webOS. The archive is never changed.

prepare.py STAGE RETEA.PY TUNER.SO   (STAGE holds the files of NEEDED, taken from the archive; run once on fresh files)"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree

PLUGIN = "usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAndroid/"
OLDFILM = "usr/lib/gstreamer-1.0/libgsthdsoldfilm.so"
NEEDED = ("etc/enigma2/settings", "etc/image-version", "usr/lib/enigma.info", PLUGIN + "plugin.py", "usr/lib/enigma2/python/Components/HdsBaraPornire.py", "usr/lib/enigma2/python/Components/HdsDateFundal.py",
    "usr/lib/enigma2/python/Components/PluginComponent.py", "usr/lib/enigma2/python/Components/HdsIptvSubtitrari.py", "usr/lib/enigma2/python/Components/HdsCautaSetari.py", "usr/lib/enigma2/python/Navigation.py",
    "usr/share/backdrop.mvi", "usr/share/enigma2/hds-bara-pornire/en.texte") + (WAIT := ("usr/lib/enigma2/python/Components/HdsFilmAvans.py", "usr/lib/enigma2/python/Screens/HdsPregatireTraducere.py")) + (SKIN := ("usr/share/enigma2/HDSatelit/skin.xml",)) + (MENU := ("usr/share/enigma2/menu.xml",))
CHANGED = ("etc/enigma2/settings", "etc/image-version", "usr/lib/enigma.info", PLUGIN + "plugin.py", PLUGIN + "retea.py", PLUGIN + "webos.py", PLUGIN + "lgtuner.py", PLUGIN + "captions.py", "usr/lib/enigma2/python/Navigation.py", "usr/lib/hds/tuner.so", "usr/lib/hds/webos.so", "usr/lib/hds/ecran.so", "usr/bin/aplay", OLDFILM,
    "usr/lib/python3.14/site-packages/sitecustomize.py", "usr/lib/enigma2/python/Components/HdsDateFundal.py", "usr/lib/enigma2/python/Components/PluginComponent.py", "usr/lib/enigma2/python/Components/HdsIptvSubtitrari.py", "usr/lib/enigma2/python/Components/HdsCautaSetari.py",
    "usr/lib/enigma2/python/Components/HdsFilmAsteapta.py") + WAIT + SKIN + MENU + (LANGUAGE := ("usr/lib/enigma2/python/Screens/LanguageSelection.py", "usr/lib/enigma2/python/Components/Converter/HdsLanguageGrid.py")) + (FONT := ("usr/share/fonts/DejaVuSansMono-Bold.ttf",))
BUNDLE = "usr/lib/hds/start.bin"
PY = "usr/lib/enigma2/python/"
ONLY_SOURCE = tuple(PY + n for n in ("Components/HdsSubtitrariFilm.py", "Components/HdsPisteLimbi.py", "Screens/HdsFilmeSeriale.py", "Screens/AudioSelection.py",
    "Plugins/Extensions/LegalOnlineTV/plugin.py", "Plugins/Extensions/LegalOnlineTV/pagini.py", "Plugins/Extensions/LegalOnlineTV/lista.py",
    "Plugins/Extensions/LegalOnlineTV/__init__.py")) + tuple(PLUGIN + n for n in ("telecomanda.py", "mut.py", "ascunse.py", "__init__.py"))        # not compiled in the archive
COMPILED = tuple(n + "c" for n in ONLY_SOURCE + tuple(PLUGIN + n for n in ("plugin.py", "retea.py", "webos.py", "lgtuner.py", "captions.py")) + (PY + "Navigation.py", PY + "Components/HdsDateFundal.py", PY + "Components/PluginComponent.py", PY + "Components/HdsIptvSubtitrari.py", PY + "Components/HdsCautaSetari.py", PY + "Components/HdsFilmAsteapta.py", "usr/lib/python3.14/site-packages/sitecustomize.py",) + WAIT + LANGUAGE)
SUBTITLES = "7926fc44278a58f3328a4ea77ad79f806fe68671ea40371a8248aa8ac473dc24"		# lib/python/Components/HdsIptvSubtitrari.py of the image (commit d69b79920, for 0.8.3)
SUBTITLES_082 = "cc6c1c2562cd8151226b35d258349f60e7bb332114b5bdf6a0fb07a5e5570e1d"		# the one of 0.8.2, which it replaces
NETWORK = "d46424a4b1abcec891f23b9eaf0b306176973b8dc30ca122298c52330dba28fc"


def searched(old, image):
    """the search of 0.8.2 with the tables of names of the image's Components/HdsCautaSetari.py"""
    tables = [re.search(r"(?ms)^%s = \{.*?^\}\n" % n, image)[0] for n in ("TITLURI_CAUTATE", "NUME_IN_ECRANE")] + [re.search(r"(?ms)^def _numeCautate\(.*?\n(?=\n)", image)[0]]
    old = one(old, "\n_EXTRA = {}", "\n# from the image, see its HdsCautaSetari.py\n" + "\n".join(tables) + "\n_EXTRA = {}")
    old = one(old, "variante=titluri, drumuri=drumuri, alte=alte + NUME", "variante=titluri + _numeCautate(ident), drumuri=drumuri, alte=alte + NUME")
    old = one(old, "variante=variante(msgid), drumuri=drumuri, alte=alte,", "variante=variante(msgid) + _numeCautate(ident), drumuri=drumuri, alte=alte,")
    compile(old, "HdsCautaSetari.py", "exec")
    return old


def one(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def waits(python, piece):
    """A film stands for a moment before a line whose voice or translation is not ready (at its start, after a jump), so the voice always begins with its line: the module of
    the image for 0.8.3, and what calls it, until the archive has them"""
    if (python / "Components/HdsFilmAsteapta.py").exists() and "def _asteapta(" in (python / "Components/HdsFilmAvans.py").read_text(encoding="utf-8"):
        return
    write(python / "Components/HdsFilmAsteapta.py", piece.read_text(encoding="utf-8").replace("\r\n", "\n"))
    f = python / "Components/HdsFilmAvans.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    s = one(s, "\tdef opresteLucrul(self):\n", """\tdef _asteapta(self, service, poz):
\t\t"a line whose translation or voice is not ready holds the film for a moment, right before it"
\t\tfrom Components import HdsFilmAsteapta as A
\t\tnegata = A.replicaNegata(self.depozit, poz, self.traducere, self.voce) if A.dorita() else None
\t\tif negata is not None or A.sta(self.owner):
\t\t\tA.pentru(self.owner).pas(service, poz, negata)

\tdef opresteLucrul(self):
\t\toprire = getattr(self.owner, "hdsOprire", None)
\t\tif oprire is not None:
\t\t\toprire.inchide()
""")
    write(f, one(s, "\t\tself.poz = poz\n\t\tif self.voce is None:\n\t\t\treturn PAS_RAR_MS\n", "\t\tself.poz = poz\n\t\tself._asteapta(service, poz)\n\t\tif self.voce is None:\n\t\t\treturn PAS_MS\n"))
    f = python / "Screens/HdsPregatireTraducere.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    write(f, one(s, '_("Preg\u0103tesc traducerea\u2026 %d s") % s', '__import__("Plugins.SystemPlugins.HdsAndroid.webos", fromlist=["prepares"]).prepares(_("Preg\u0103tesc traducerea\u2026 %d s")) % s'))


def write(path, text):
    path.write_bytes(text.encode("utf-8"))


def compiled(root, archive):
    """our files and the few that the archive has only as sources: see compile_pyc.py; then what a start needs, in one file: see bundle.py"""
    here, root = Path(__file__).resolve().parent, root.resolve()
    linux = (lambda p: "/mnt/%s/%s" % (p.drive[0].lower(), p.as_posix()[3:])) if sys.platform == "win32" else str
    start = (["wsl.exe", "--"] if sys.platform == "win32" else []) + ["python3"]
    subprocess.run(start + [linux(here / "compile_pyc.py"), linux(root)] + [f[:-1] for f in COMPILED], check=True)
    subprocess.run(start + [linux(here / "bundle.py"), linux(root), linux(archive.resolve()), "/dev/shm/lgw-root"], check=True)


def numbered(text, number, built):
    """The number that a person sees is the one of the application, the same as that of the image it belongs to; which build it is stays inside, as the time it was made."""
    m = re.search(r"(?m)^version=(\d{4})\d{12}$", text)
    major, minor, patch = number.split(".")
    if m:        # etc/image-version
        for key, value in (("version", "0%s%s%s%s" % (major, minor, patch, built[:12])), ("imageversion", number), ("imagebuild", built[:8]), ("date", built)):
            text, n = re.subn(r"(?m)^%s=.*$" % key, key + "=" + value, text)
            assert n == 1, key
        return text
    for key, value in (("imgversion", number), ("imageversion", number), ("compiledate", built[:8])):        # usr/lib/enigma.info
        text, n = re.subn(r"(?m)^%s=.*$" % key, "%s='%s'" % (key, value), text)
        assert n == 1, key
    return text


def prepare(source, root, network, tuner, archive):
    here = Path(__file__).resolve().parent
    number, built = json.loads((here / "web/appinfo.json").read_text(encoding="utf-8"))["version"], time.strftime("%Y%m%d%H%M%S")
    versions = {n: numbered((source / n).read_text(encoding="utf-8"), number, built) for n in ("etc/image-version", "usr/lib/enigma.info")}
    for f in NEEDED + ONLY_SOURCE:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / f, root / f)
    # Everything a person sees before choosing a language is in English.
    defaults = {"config.osd.language": "en_EN", "config.hdsatelit.cautaSetariAnuntat": "True",
        "config.hdsatelit.jurnal.ultimaVazuta": re.search(r"(?m)^version=(\d+)", versions["etc/image-version"])[1]}        # the news of the receivers are not shown by themselves
    f = root / "etc/enigma2/settings"
    lines = [l for l in f.read_text(encoding="utf-8").splitlines() if l.partition("=")[0] not in defaults]
    write(f, "".join(l + "\n" for l in lines + [k + "=" + v for k, v in defaults.items()]))
    f = root / "usr/lib/enigma.info"
    write(f, re.sub(r"(?m)^displaybrand=.*$", "displaybrand='LG'", versions["usr/lib/enigma.info"]))
    # the name that the information screen, the web page and the reports show
    f = root / "etc/image-version"
    write(f, versions["etc/image-version"].rstrip() + "\nmachine_brand=LG\nmachine_name=webOS TV\n")
    f = root / PLUGIN / "plugin.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    # webOS needs no lock for multicast; the search of the receivers may begin before the socket is there
    s = one(s, "retea.leaga(session, lambda t: leaga.legatura.spune(t))", "retea.leaga(session, None)")
    s = one(s, "\tspune(\"SESSION\")", "\tspune(\"SESSION\")\n\tfrom . import webos\n\twebos.window(session, spune)")
    # what comes at its own speed (a tuner) and what can be read ahead (a film) are played differently
    s = one(s, '\t\tif "://" not in cale:\n', '\t\tif "://" not in cale or webos.own(cale):\n\t\t\tspune(webos.kind(cale))\n')
    s = one(s, "\tdef citit(c):", "\tdef citit(c):\n\t\tif c[:1] == [\"TVERROR\"]:\n\t\t\tr = nav.currentlyPlayingServiceReference\n\t\t\tif are[0] is not None and r and webos.second(r.toString()):\n\t\t\t\tstopService()\n\t\t\t\tspune(\"KIND file\")\n\t\t\t\treda(r, False, True)\n\t\t\telse:\n\t\t\t\twebos.failed(c[1:])\n\t\t\treturn\n\t\tif c in ([\"QUIT\"], [\"BACKGROUND\", \"1\"]) and webos.leave(c[0] == \"QUIT\"):\n\t\t\treturn\n\t\tif c == [\"BACKGROUND\", \"0\"]:\n\t\t\twebos.returned()")
    s = one(s, "\tnav = session.nav\n", "\tfrom . import webos\n\tnav = session.nav\n")
    s = one(s, "\t\t\tspune(\"INTERFACE %d\"", "\t\t\twebos.visible[0] = True\n\t\t\tspune(\"INTERFACE %d\"")
    start = s.index("\treturn [PluginDescriptor(", s.index("def Plugins("))
    write(f, s[:start] + "\treturn [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=leaga)]\n")
    assert hashlib.sha256(network.read_bytes()).hexdigest() == NETWORK
    shutil.copyfile(network, root / PLUGIN / "retea.py")
    for n in ("webos.py", "lgtuner.py", "captions.py"):
        write(root / PLUGIN / n, (here / n).read_text(encoding="utf-8"))
    (root / "usr/lib/hds").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tuner, root / "usr/lib/hds/tuner.so")
    for n in ("webos.so", "ecran.so"):
        shutil.copyfile(tuner.with_name(n), root / "usr/lib/hds" / n)
    (root / "usr/bin").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tuner.with_name("aplay"), root / "usr/bin/aplay")
    (root / OLDFILM).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tuner.with_name("libgsthdsoldfilm.so"), root / OLDFILM)
    (root / "usr/lib/python3.14/site-packages").mkdir(parents=True, exist_ok=True)
    write(root / "usr/lib/python3.14/site-packages/sitecustomize.py", (here / "sitecustomize.py").read_text(encoding="utf-8"))
    # the check of all the files of the image waits for the end of the start, as was meant: the gate said "open" while its guard had not started yet
    f = root / PY / "Components/HdsDateFundal.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    s = one(s, "def asteaptaPornirea(secunde=PORNIRE_MAX_S):", "def asteaptaPornirea(secunde=PORNIRE_MAX_S, inainteDePaza=False):")
    write(f, one(s, "\tif not _stare[\"pornita\"]:\n\t\treturn True\n\treturn _poarta.wait(secunde)", "\tif not _stare[\"pornita\"] and not inainteDePaza:\n\t\treturn True\n\treturn _poarta.wait(secunde)"))
    f = root / PY / "Components/PluginComponent.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    write(f, one(s, "\t\t\t\tHdsDateFundal.asteaptaPornirea()\n", "\t\t\t\tHdsDateFundal.asteaptaPornirea(inainteDePaza=True)\n"))
    # the reader of the subtitles in HLS lists: the repaired one of the image, until the archive has it
    f, new = root / PY / "Components/HdsIptvSubtitrari.py", tuner.with_name("HdsIptvSubtitrari.py").read_bytes().replace(b"\r\n", b"\n")
    was = hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert hashlib.sha256(new).hexdigest() == SUBTITLES and was in (SUBTITLES, SUBTITLES_082), "HdsIptvSubtitrari.py: another version, compare them"
    f.write_bytes(new)
    # "Search in menu" finds the names that stand inside a screen (Emby, Kodi, Unicable): the table is that of the image, until the archive has it
    f = root / PY / "Components/HdsCautaSetari.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "_numeCautate" not in s:
        write(f, searched(s, tuner.with_name("HdsCautaSetari.py").read_text(encoding="utf-8")))
    waits(root / PY, tuner.with_name("HdsFilmAsteapta.py"))
    # all the languages on one screen, each with its own name: the screen of the image for 0.8.3 (branch lmb2812a, 1590a4e28), until the archive has it
    for n in LANGUAGE + FONT:
        (root / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(here / "pieces/language" / Path(n).name, root / n)
    # BLUE opens there the installed language packages of a receiver; here all the languages are inside the application
    f = root / LANGUAGE[0]
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    write(f, one(one(s, 'self["key_blue"] = Label(_("Limbi instalate"))', 'self["key_blue"] = Label("")'), '\t\t\t"blue": self.limbiInstalate,\n', ""))
    f, screen = root / SKIN[0], r'(?ms)^[ \t]*<screen name="LanguageSelection".*?</screen>\n'
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert len(re.findall(screen, s)) == 1
    write(f, re.sub(screen, lambda m: (here / "pieces/language/LanguageSelection.xml").read_text(encoding="utf-8").replace("\r\n", "\n"), s))
    # the voice (webos.py, DUBBING): its rows are not in the menus while it is not surely heard
    f = root / MENU[0]
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    if not re.search(r"(?m)^DUBBING = True", (here / "webos.py").read_text(encoding="utf-8")):
        for entry in ("hds_dublaj", "hds_cititor"):
            s, n = re.subn(r'(?ms)^[ \t]*<item [^>]*entryID="%s"[^>]*>.*?</item>\n' % entry, "", s)
            assert n == 1, entry
    ElementTree.fromstring(s)
    write(f, s)
    # a channel of the internet that Enigma2 plays itself may pass through the relay of the image too: captions.py decides
    f = root / PY / "Navigation.py"
    s = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    old = 'cale.startswith(("http://", "https://")) and ("/live/" in cale'        # 0.8.2
    write(f, one(s, old, old.replace('("/live/"', '(playref.type == 4097 or "/live/"')) if old in s
        else one(s, 'if vorbire or playref.type != 5001 and (', 'if vorbire or playref.type == 4097 or playref.type != 5001 and ('))        # 0.8.3
    compiled(root, archive)
    for n in ("plugin.py", "retea.py", "webos.py", "lgtuner.py", "captions.py"):
        compile((root / PLUGIN / n).read_text(encoding="utf-8"), n, "exec")
