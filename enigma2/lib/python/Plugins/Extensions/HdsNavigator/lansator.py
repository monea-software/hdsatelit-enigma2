# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# lansator.py: startup, handover of screen and remote control, and shutdown of the web browser (/usr/bin/hds-navigator,
# separate hds-navigator package, WPE WebKit). Nothing here runs at receiver boot: the module is imported only
# at the first call, and the browser process lives only as long as it is open.
#
# Protocol with the launcher (hds-navigator.c): commands on standard input, one per line; "HDS-NAV ..." lines on output.
# Page texts and user-typed text pass only into base64 and are not written to the log (not even addresses).
#
# Screen handover:
#   1. launcher starts with --hidden: draws in memory, enigma2 shows the progress screen;
#   2. at "PRIMA-PAGINA": eRCInput.lock(), fbClass.lock(), then "show" (launcher grabs /dev/input/event* and writes
#      to /dev/fb0);
#   3. enigma2 window over the browser (keyboard, prompts, browser menu): "hide", wait for
#      "HIDDEN" (launcher released remote), then unlock both and redraw; finally lock again and
#      "show";
#   4. on close: "exit", then SIGTERM and SIGKILL on the process group if it does not exit; locks are released at
#      the end of the process (or immediately, if it crashed). While a page movie holds the tuner decoder (NAV11,
#      listener.laDecodorTinut), signals wait first for its release (OPRIRE_FILM_S, decodorEliberat). With screen
# margins set by the user, once the lock on fb0 is applied, the graphic layer goes full-screen, and upon releasing
# the lock, the margins are restored (Navigator._osdFull, 0.7.8).
# Keys reaching enigma2 while the browser is on screen (remote control from web interface, emulator keyboard)
# are captured with a global key hook and sent to the launcher ("key <code_> <1|0|2>").
#
# Launcher layer: over the page, the launcher draws the selection border itself (--border, "Border on selection" setting)
# and the help texts at the bottom (TEXTE_STRAT, translated here and provided with --text key=base64), because enigma2
# cannot draw while the browser has the screen. Writing: OK on a text field or TEXT opens the enigma2 keyboard.
# The pointer (mouse from arrows): BLUE or the browser menu start and stop it ("POINTER 1|0" line). Border style (0.2.7):
# the color, shape, thickness, and pulse chosen by the user are passed at startup as
# --border-color/-shape/-thickness/-pulse, only those differing from factory defaults (with factory settings the command line
# is the previous one), and while the browser is open with the command "border <0|1> <color> <shape> <thickness>
# <pulse>" (schimbaChenar: after Navigator Settings in the browser menu and after the /browser web page); response "BORDER ...".
#
# Without a framebuffer screen (SDL emulator: fbClass.getInstance() is None) no lock is applied; the
# launcher draws in memory, and all keys pass through the hook above.
#
# MOD_HBBTV (channel's HbbTV application, started at RED by Components/HdsHbbtvPornire.py): the launcher starts with
# --hbbtv (transparent background, User-Agent with HbbTV part, keys as in HbbTV) and without --input, therefore
# without EVIOCGRAB; enigma2 does not set eRCInput.lock, only the lock on fb0, and keys are shared by the listener
# (HdsHbbtvPornire), not the hook here. Windows requested by the page (alert, confirm, <select>, authentication) are
# refused: nothing opens over the application. Zoom and font settings do not apply (applications are made on
# 1280x720). With hbbtv["user"] the launcher drops to that user without root after opening /dev/fb0 (--user). HbbTV
# layer: the launcher puts OIPF objects (hds-hbbtv.js) into the page and says "HBBTV layer 1"; then the
# first page remains hidden (application starts hidden, ETSI TS 102 796 ch. 6.2.2.4) until the listener requests resume()
# at Application.show(). "HBBTV <command> ..." lines (page requests) go to the listener (laHbbtv); state to the page goes
# via hbbtvParte (held by the launcher for subsequent documents) and hbbtvEv (an event); startup state (small parts)
# comes with stare_hbbtv and goes on the command line (--hbbtv-part). The layer script is the one in this package
# (CALE_HBBTV_JS, --hbbtv-js), when it exists; otherwise the browser's. From hds-navigator 0.6.0:
# visible(yes) hides the page from WebKit (automatically started and not yet seen application does not draw);
# yield() stops immediately (opresteAcum) such an application when another browser wants the spot. The video window is
# moved by the listener (HdsHbbtvPornire), not the launcher.
#
# MOD_CAM (0.2.8): when the cam interface requests username and password before the first page and the
# screen responds automatically with data from the receiver (intrare_cam.py), continuaIncarcarea() leaves the browser hidden until the
# first page (progress screen remains), instead of resume(), which would give it the screen before it has anything to show.
#
# ERROR LOG (JURNAL_ERORI, /home/root/logs/hds-navigator.log): on a crash, the last lines of error
# output and last HDS-NAV states, cleaned (curata_rand, stare_scurta), with exit code and reason;
# rotated in .1 over JURNAL_OCTETI_MAX. Visible in System Logs (TV and web).
#
# MOD_APLICATIE (0.7.5, "Applications" menu, Components/HdsAplicatii.py): a full-screen shortcut (YouTube for TV and
# others). The page sees LATIME_CSS (1280) of dots full-screen, without margins, without border, without zoom, and without
# minimum fonts (TV sites are made on 1280x720). The launcher does NOT receive --input, so it does not grab the remote
# control, and enigma2 does not set eRCInput.lock (only the lock on fb0): all keys pass through the hook above and the
# application map (HdsAplicatii.tastaPentruNavigator): Back arrives as Escape, colors and MENU do not reach the browser,
# volume remains at enigma2, EXIT returns one step. The agent (--agent full or --agent-added) and key script (--script) come from
# the shortcut (application["arguments"]); the program can be another engine (application["program"], for example
# /usr/bin/hds-chromium, with the same protocol). The profile is the application's (dosar_date), separate from the browser's.
#
# MOUSE (0.7.7): a mouse plugged into the receiver remains the enigma2's even while the browser has the screen (faraMouse:
# the launcher does not grab simple mice; eRCInput lets mouse events pass even with the lock on, lib/driver/rc.cpp),
# and Components/HdsMouseUsb.py gives them to the screen (HdsNavigatorEcran.hdsMouseMiscare / hdsGestMouse), which
# sends them here (Navigator.mouse): movement starts the launcher pointer (arrow drawn by it, like on BLUE) and moves
# it ("pointer-to"), left click = press and release there ("key 352 1/0", click in page), wheel = UP/DOWN arrows
# (page navigation, pointer stopped), right click = Back. The pointer started by the mouse stops itself after MOUSE_ASCUNDE_MS
# without mouse and at the first arrow of the remote, so that arrows work on selection again. Clicks from the web panel
# (/api/mouse) follow the same path. Commands exist in the launcher from 0.4.0, so it works with the current binary
# too. In HbbTV mode the mouse is not sent (HbbTV applications are used with keys).
#
# The module does not import enigma2 at loading: everything related to enigma2 passes through Environment, replaced during PC tests.

import base64
import codecs
import collections
import json
import os
from Components.HdsResursePC import pePC
import re
import signal
import threading
import time

CALE_LANSATOR = "/usr/bin/hds-navigator"


def decodorChromium(program):
	# The package writes this marker only after installing the native decoder renderer.
	return program == "/usr/bin/hds-chromium" and os.path.isfile("/usr/lib/hdsatelit-browser/DECODOR-PLACA")
# libjpeg-turbo, on which WebKit is built; ldconfig (run by package install scripts, e.g., during opkg update)
# can link libjpeg.so.62 to the manufacturer's libjpeg9b.so (same SONAME, different version), and the browser
# crashes on the first JPEG image (HbbTV on SAT.1 Gold). enigma2.sh restores the link at every
# interface startup; here it is also set before every browser launch, for the time between an update and reboot.
DOSAR_BIBLIOTECI = "/usr/lib"
LEGATURA_JPEG = "libjpeg.so.62"


def jpegBun(dosar=DOSAR_BIBLIOTECI):
	"""Links libjpeg.so.62 to libjpeg-turbo (libjpeg.so.62.<x>, real file), if it points elsewhere. True when it
	changed something; does not throw."""
	try:
		legatura = os.path.join(dosar, LEGATURA_JPEG)
		if not os.path.islink(legatura):
			return False
		bun = None
		for nume in sorted(os.listdir(dosar)):
			cale = os.path.join(dosar, nume)
			if nume.startswith(LEGATURA_JPEG + ".") and os.path.isfile(cale) and not os.path.islink(cale):
				bun = nume
		if bun is None or os.readlink(legatura) == bun:
			return False
		nou = legatura + ".hds-nou"
		if os.path.lexists(nou):
			os.unlink(nou)
		os.symlink(bun, nou)
		os.replace(nou, legatura)
		_jurnal("libjpeg.so.62 pus inapoi pe %s" % bun)
		return True
	except Exception as e:
		_jurnal("libjpeg.so.62: %s" % e.__class__.__name__)
		return False


# YTV0412A (AS435, Vu+ Solo4K 0.8.0, YouTube for TV stuck at "Chargement"): the page chose VP9 because WebKit knows it through
# the processor decoder, but the board does not have VP9 and processor decoding crashes. Codecs that the board decoder does
# not take are found from the dvbvideosink sink caps template (string built with #ifdef for each board, the same one where
# the hdsdvb quirk of WebKit stops decodebin3), not from a list of models: on built packages (04.12.2026) VP9 is missing on
# Vu+ Solo4K, Vu+ Duo2 and ZGEMMA H8.2H Plus (and on Vu+ Solo SE, according to OE-Alliance), AV1 on all. The list reaches
# the page as window.hdsCodecuriFaraPlaca, via the --script script (put by hds-navigator before
# hds-video-fallback.js), and hds-video-fallback.js refuses them on YouTube pages. Missing sink or template not found: None,
# nothing changed.
CALE_SINK_VIDEO = "/usr/lib/gstreamer-1.0/libgstdvbvideosink.so"
SABLON_SINK = b"video/mpeg, mpegversion"        # start of dvbvideosink caps template
CODECURI_PAGINA = (("vp9", b"video/x-vp9"), ("av1", b"video/x-av1"))
CALE_SCRIPT_PAGINA = "/tmp/hds-navigator-script.js"
_codecuri_placa = {}


def _capsUHD(caps):
	"""Both dimensions must belong to the same hardware sink structure."""
	if caps.strip().split(b",", 1)[0].strip() not in (b"video/x-vp9", b"video/x-av1"):
		return False
	for axis, target in ((b"width", 3840), (b"height", 2160)):
		m = re.search(rb",\s*" + axis + rb"\s*=\s*(?:\(int\)\s*)?(?:\[\s*(\d{1,10})\s*,\s*(\d{1,10})\s*\]|(\d{1,10}))\s*(?:,|$)", caps)
		if not m or not int(m[1] or m[3]) <= target <= int(m[2] or m[3]):
			return False
	return True


def _profilPlaca(cale=None):
	"""Cache the missing codecs and UHD input dimensions from the installed model's sink."""
	cale = cale or CALE_SINK_VIDEO
	try:
		st = os.stat(cale)
		cheie = (cale, st.st_size, int(st.st_mtime))
		if cheie not in _codecuri_placa:
			with open(cale, "rb") as f:
				date = f.read()
			sabloane = []
			i = date.find(SABLON_SINK)
			while i >= 0:
				j = date.find(b"\0", i)
				j = len(date) if j < 0 else j
				sabloane.append(date[i:j])
				i = date.find(SABLON_SINK, j)
			fara = [nume for nume, caps in CODECURI_PAGINA if not any(caps in s for s in sabloane)] if sabloane else None
			_codecuri_placa.clear()
			_codecuri_placa[cheie] = fara, any(_capsUHD(c) for s in sabloane for c in s.split(b";"))
		return _codecuri_placa[cheie]
	except (IOError, OSError) as e:
		if os.path.exists(cale):
			_jurnal("codecurile placii: %s" % e.__class__.__name__)
		return None, False


def codecuriFaraPlaca(cale=None):
	return _profilPlaca(cale)[0]


def _paginaYouTube(nav):
	"""Legacy TV launches provide a decoder and the URL but no application id."""
	from urllib.parse import urlsplit
	try:
		u = urlsplit(getattr(nav, "adresa", ""))
		return (u.scheme == "https" and u.hostname in ("youtube.com", "www.youtube.com")
			and u.path.rstrip("/") == "/tv" and u.port in (None, 443) and u.username is None)
	except ValueError:
		return False


def _youtubeUHD(nav):
	"""Use the same profile for the injected script and its WebKit process."""
	if not hasattr(nav, "_youtube_uhd"):
		from Components import HdsDecodorWeb
		from Components.HdsRezolutieTv import iesire4K
		nav._youtube_uhd = (HdsDecodorWeb.socket_valid(_text(nav.aplicatie.get("decodor")))
			and _profilPlaca()[1] and iesire4K())
	return nav._youtube_uhd


def scriptCodecuri(fara, script_aplicatie=""):
	"""--script text: line with refused YouTube codecs, then the app script (key map)."""
	return "window.hdsCodecuriFaraPlaca = %s;\n%s" % (json.dumps(list(fara)), script_aplicatie or "")


PREFIX = "HDS-NAV "
PARTI_LINIE = ("app", "canal", "config", "programe", "taste")   # HbbTV state parts put on the command line

# Navigator error log: at a crash (crash, timeouts, freezing, memory, page not loaded) the last lines of the
# error output are written (stderr: WebKit, GLib, HDS-NAV error lines) and the last HDS-NAV states, with the
# exit code and reason. Before, error output was discarded and the code reached only /dev/console (SAT.1 Gold
# diagnosis requested manual retries). Each line passes through curata_rand (no addresses, keys, emails,
# long strings, IPs); the page address is never written. The file stays in the log folder, so System Logs
# show it on TV and in the web interface; at most JURNAL_OCTETI_MAX, then it moves to <name>.1 (only one
# old one), at most JURNAL_PE_PORNIRE blocks from a enigma2 startup (internal memory).
JURNAL_ERORI = "/home/root/logs/hds-navigator.log"
JURNAL_OCTETI_MAX = 32 * 1024
JURNAL_RANDURI_ERORI = 40
JURNAL_RANDURI_STARI = 20
JURNAL_PE_PORNIRE = 30
_jurnal_scrise = [0]
# Page errors in HbbTV mode (0.7.5; HbbTV TVP "Loading", forum 1148, support 937119): lines "hds-navigator: page:
# ..." (JavaScript exceptions, rejected promises, console.error, scripts that failed to load) are written to the error log
# even when the application continues or closes normally (EXIT), not just on an error-based shutdown: at ERORI_PAGINA_DUPA_MS
# after the first unwritten error (lines arriving at once enter the same block), without a block limit while the application
# is running, plus those remaining at closing. This way, support sees them while the application is
# still on screen. The block also states the application (scheme, host, and start address path, without parameters).
PREFIX_EROARE_PAGINA = "hds-navigator: pagina: "
ERORI_PAGINA_DUPA_MS = 3000
# Bursts are written in batches of JURNAL_RANDURI_ERORI, including their middle.
# Page error blocks have their own count, separate from JURNAL_PE_PORNIRE (the crash budget remains untouched). HBT2
# (0.8.0): the count no longer stops writing (until 0.7.9: at most 12 blocks from enigma2 startup, after which the page log
# would go silent until the interface restarted, even in the middle of support); log size is maintained by rotation
# (JURNAL_OCTETI_MAX), with writing at a fixed interval as long as messages arrive.
_jurnal_pagina_scrise = [0]

_RE_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_RE_ADRESA = re.compile(r"(?i)\b[a-z][a-z0-9+.-]{1,15}://\S*")
_RE_ADRESA_FARA_BARE = re.compile(r"(?i)\b(?:data|blob|javascript|about):\S+")
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RE_CHEIE = re.compile(r"(?i)\b(token|apikey|api_key|key|pass\w*|parola|secret\w*|auth\w*|cookie\w*|session\w*|sid|jwt)"
	r"(\s*[=:]\s*)\S+")
_RE_PAROLA = re.compile(r"(?i)\b(pass\w*|parola)(\s*[=:]\s*)\S+")
_RE_PURTATOR = re.compile(r"(?i)\bbearer\s+\S+")
_RE_SIR = re.compile(r"[A-Za-z0-9+/_=-]{24,}")
_RE_IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_RE_FEL = re.compile(r"^[A-Z][A-Z0-9-]{0,23}$")
_RE_ARG = re.compile(r"^(?:-?[0-9]{1,7}|[a-z][a-z0-9-]{0,23})$")


def curata_rand(rand, maxim=None):
	"""PRL1 before logging and truncation: passwords, PINs, keys, and hidden
	tokens; host, port, HTTP code, user, MAC, and email remain for diagnosis."""
	from Components.HdsAsistentaControl import mascheazaParole
	r = mascheazaParole(rand if isinstance(rand, str) else str(rand))
	r = _RE_CONTROL.sub(" ", r).strip()
	return r if maxim is None else r[:maxim]


def aplicatie_scurta(adresa, maxim=120):
	"""Scheme, host, and path of the app address, without user, password, port, parameters, and anchor (for log):
	AIT address is public (comes in broadcast), but parameters can carry tokens. "-" for anything else."""
	try:
		from urllib.parse import urlsplit
		u = urlsplit(str(adresa or ""))
		if u.scheme not in ("http", "https", "dvb") or not u.hostname:
			return "-"
		return _RE_CONTROL.sub(" ", "%s://%s%s" % (u.scheme, u.hostname, u.path or "/"))[:maxim]
	except Exception:
		return "-"


def textAsistenta(n=None, acum=None):
	"""Line for screen text from support (op "screen"): browser is a separate process, over enigma2, so the
	screen stack shows only what is below it (InfoBar). Empty when no browser is open."""
	n = activ() if n is None else n
	if n is None or n.stare == OPRIT:
		return ""
	durata = int((acum if acum is not None else time.time()) - n._pornit_la) if n._pornit_la else 0
	jurnale = "/home/root/logs/hds-interfata.log"
	if os.path.isfile(JURNAL_ERORI):
		jurnale += "; erorile paginii: " + JURNAL_ERORI
	text = ("Navigator deschis peste ecran: mod=%s, stare=%s, de %d s, aplicatia=%s, desen=%s, pid=%s; jurnal: %s"
		% (n.mod, n.stare, max(0, durata), aplicatie_scurta(n.adresa) if n.mod == MOD_HBBTV else "-", n.desen or "-",
		n._pid or "-", jurnale))
	frame = _cadruYouTube(n)
	if frame:
		text += "\n[YouTube web] videoWidth=%d videoHeight=%d quality=%s" % frame
	return text


def _cadruYouTube(n):
	"""Only recent observations from the visible TV app can describe the current frame."""
	sample = getattr(n, "_cadru_youtube", None)
	if sample and n.stare == ARATAT and time.monotonic() - sample[0] <= 12:
		return sample[1]


def semnVideoYouTube():
	"""Called on the GUI thread. Never infer decoder ownership from the channel or output mode."""
	n = activ()
	frame = _cadruYouTube(n)
	if frame and n._filmTinut() and n is activ() and frame == _cadruYouTube(n):
		return (id(n), n._pid, n._film_youtube, frame)


def stare_scurta(rand):
	"""An HDS-NAV line (no prefix) for the log: type and only arguments that are numbers or small words
	(web-process, cpu, layer ...); base64 (page text, addresses) and anything else become "*"."""
	cuv = rand.split(" ")
	fel = cuv[0] if _RE_FEL.match(cuv[0]) else "?"
	return " ".join([fel] + [a if _RE_ARG.match(a) else "*" for a in cuv[1:9]])


def scrie_jurnal_rotit(cale, bloc, maxim=JURNAL_OCTETI_MAX):
	"""Adds block to the end of path log; when it would exceed max bytes, the log so far moves to
	<path>.1 (the old one is lost). No symbolic links (O_NOFOLLOW), new file with 0600 permissions, folder must
	exist. False on any error (does not throw)."""
	date = bloc.encode("utf-8", "replace")[:maxim]
	try:
		if not os.path.isdir(os.path.dirname(cale)) or os.path.islink(cale):
			return False
		if os.path.isfile(cale) and os.path.getsize(cale) + len(date) > maxim:
			os.replace(cale, cale + ".1")
		fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
		try:
			os.write(fd, date)
		finally:
			os.close(fd)
		return True
	except (IOError, OSError):
		return False


TERMEN_PORNIRE_S = 20      # from process start until "STARTED"
def _termenIncarcare(cale="/proc/meminfo"):
	"""30 s; 60 s on receivers with under 512 MB of RAM. H8.2H Plus (334 MB, canary 0.8.2, 22.12.2026): the first page after a
	cold start came in 28.1 s once, and the next time the browser was closed at 30 s although it was still loading."""
	try:
		with open(cale) as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					return 60 if int(rand.split()[1]) < 512 * 1024 else 30
	except (IOError, OSError, ValueError, IndexError):
		pass
	return 30


TERMEN_INCARCARE_S = _termenIncarcare()     # without any progress forward for this long (from "STARTED" or from the last
                            # greater "PROGRESS") until the first page is drawn (0.7.7, HB4: on Solo SE heavy pages
                            # took >30s from start with progress still climbing)
TERMEN_VIU_S = 10           # without any line for this long: browser is hung.
# On slow receiver (JavaScript on interpreter: ARM without NEON, ZGEMMA H8.2H Plus; 2 cores, load ~10) the browser,
# started with low priority, was silent for >10s while ZDF drew its bar after RED and was stopped as "hung" (27.11.2026,
# .129: "no sign of life 10s" at 18s after VK_RED, ZDF bar never appeared). There the timeout is longer.
TERMEN_VIU_LENT_S = 30
_viu_s = []


def termen_viu_s(cpuinfo="/proc/cpuinfo"):
	"""TERMEN_VIU_S, or TERMEN_VIU_LENT_S on an ARM without NEON (Features with vfp and without neon/asimd); read once."""
	if not _viu_s:
		lent = False
		try:
			with open(cpuinfo) as f:
				for rand in f:
					if rand.lower().startswith("features"):
						s = rand.split(":", 1)[-1].split()
						lent = "vfp" in s and "neon" not in s and "asimd" not in s
						break
		except (IOError, OSError, ValueError):
			lent = False
		_viu_s.append(TERMEN_VIU_LENT_S if lent else TERMEN_VIU_S)
	return _viu_s[0]
TASTE_IESIRE = (174, 158, 172)   # EXIT, Back, the house key: held this long they close the page or the application, whatever it does
TINERE_IESIRE_MS = 1500
TERMEN_CADRU_S = 20         # with the screen given to it, the program has to draw something in this time
TERMEN_ASCUNS_MS = 2000     # waiting for "HIDDEN" before taking the screen back anyway
OPRIRE_SIGTERM_S = 3
OPRIRE_SIGKILL_S = 2
# NAV11 (0.8.0, AS262, Vu+ Solo SE with YouTube TV): as long as a page movie holds the board decoder (listener.laDecodorTinut),
# shutdown sends no signal until confirmation arrives that the movie has returned the decoder ("ready" or connection closed,
# decodorEliberat), at most OPRIRE_FILM_S after "exit"; then SIGTERM, and SIGKILL only after OPRIRE_SIGKILL_FILM_S. A web process
# killed with the movie on the decoder no longer does VIDEO_STOP: on Broadcom MIPS it led to an Oops in the driver and
# a receiver reboot (on the busy receiver 100 %, the clean exit did not happen in 3 + 2 s). Without movie: 3 s and 2 s.
OPRIRE_FILM_S = 10
OPRIRE_SIGKILL_FILM_S = 8
# NAV10 (0.8.0, swap and browser on low-end receivers): threshold is calculated with swap
# (MemAvailable + SwapFree, Mediu.memorie_cu_swap_kb; HdsSwap handles it automatically on a stick for receivers under 768 MB).
# Below the threshold, the browser starts anyway; the user receives a one-time notification for the stick (HdsSwap.textStick).
# The web process limit (--memorie-mb) remains calculated only from real memory, so WebKit clears its memory before swapping.
MEMORIE_MINIMA_KB = 150 * 1024
# HbbTV mode on a 1920 screen: page rendered at 1280x720 and scaled by the launcher on copy (--marire-la-copiere,
# hds-navigator 0.6.0) for fast key response. WebKit rendering directly at 1.5 scale is clearer and displays correctly
# on the receiver, but key response is 30-50% slower (measured on SUPER RTL and ARD): it is only enabled by the
# "Clear HbbTV" setting (hbbtv["marire_copiere"] = False, from Components/HdsHbbtvPornire), disabled by default.
HBBTV_MARIRE_LA_COPIERE = True
# HbbTV layer (OIPF objects, hds-hbbtv.js) in this package, passed to the browser with --hbbtv-js (option is
# in hds-navigator, like --hbbtv-parte): a fix for the layer reaches the receiver via an enigma2 package
# update, without a new browser. Without the file, the browser uses its own (/usr/share/hds-navigator).
CALE_HBBTV_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hds-hbbtv.js")
CALE_YOUTUBE_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "youtube-tv.js")
LATIME_CSS = 1280           # HbbTV mode: page sees 1280 CSS points in width (1.5 scale on a 1920 screen).
# Regular pages and the module's web interface (0.7.4, NB; Eduard 12.11.2026: "no padding at the edges... not
# like on PC"): page stays within the HD Satelit theme margins (its screens start at 72,40 and are 1776x1000
# at 1920x1080; the launcher writes nothing in the margins, where our dark window remains) and sees PC width:
# 1.25 screen points per CSS point at 1920, so ~1421 CSS points in the margins (full screen would be 1536,
# like a laptop with 1920x1080 and 125% Windows scaling). Before: 1280 full screen (1.5 scale), so letters
# were larger, but wide pages (module tables) shrank or broke differently than on PC.
MARGINE_X_1080, MARGINE_Y_1080 = 72, 40
SCARA_PAGINA_1080 = 1.25
# GL rendering (0.7.4, NB): on Mali-450 (SF8008, V20, Ustym), the web process crashes with GL in WebKit 2.54, and the launcher
# restarts itself on the CPU ("REZERVA procesor proces-web-cazut"): an extra start, with high CPU usage while the channel
# is being decrypted. After the first crash, until the interface restarts, browsers (and HbbTV) start directly with --cpu.
_gl_cazut = [False]
# 0.7.6 (HB3): GL crash before the first page (Mali-450: web process crashes immediately, before any frame) or GL
# without any frame remains stored even after interface restart, in the file below, with the browser
# fingerprint (size and date of /usr/bin/hds-navigator): until now, after every restart, the first application
# (e.g., HbbTV on RED) started on GL again, crashed, and restarted on the CPU. A new browser (different fingerprint)
# tries GL again, once. A crash after the first page (a specific page) remains only until restart, as before.
FISIER_GL_CAZUT = "/etc/enigma2/hds-navigator-gl-cazut"


def amprenta_navigator(cale=None):
	"""Browser fingerprint ("size date"), or "" when missing."""
	try:
		st = os.stat(cale or CALE_LANSATOR)
	except OSError:
		return ""
	return "%d %d" % (st.st_size, int(st.st_mtime))


def gl_cazut_pe_disc(fisier=None, cale=None):
	"""True when GL crashed before the first page with this browser (same fingerprint), at a previous startup."""
	a = amprenta_navigator(cale)
	if not a:
		return False
	try:
		with open(fisier or FISIER_GL_CAZUT) as f:
			return f.read().strip() == a
	except (IOError, OSError):
		return False


def noteaza_gl_cazut(fisier=None, cale=None):
	"""Writes the browser fingerprint to FISIER_GL_CAZUT (via a temporary file, so a shutdown doesn't leave it half-written)."""
	a = amprenta_navigator(cale)
	if not a:
		return False
	fisier = fisier or FISIER_GL_CAZUT
	try:
		with open(fisier + ".tmp", "w") as f:
			f.write(a + "\n")
		os.rename(fisier + ".tmp", fisier)
		return True
	except (IOError, OSError) as e:
		_jurnal("caderea GL nu s-a putut tine minte: %s" % e)
		return False


TEXT_MAXIM = 4096
PRIORITATE_TASTE = -0x7FFFFFFF

MOD_CAM = "cam"
MOD_OBISNUIT = "obisnuit"
MOD_HBBTV = "hbbtv"
MOD_APLICATIE = "aplicatie"
# Volume rows of engines grabbing the remote control (HDS-NAV KEY ...): volume is changed by enigma2.
TASTE_VOLUM = ("volum-sus", "volum-jos", "mut")

# states
OPRIT = "oprit"
PORNIRE = "pornire"          # process starts
INCARCARE = "incarcare"      # started, loading first page
ARATAT = "aratat"            # browser has the screen and remote control
ASCUNS = "ascuns"            # an enigma2 window is over the browser
OPRIRE = "oprire"

# windows requested by the page (not browser keys)
FERESTRE_PAGINA = ("tastatura", "adresa", "autentificare", "dialog", "alegere", "asistenta", "video")

# enigma2 flags for keys (eActionMap): press, release, repeat, long, ASCII
_VALOARE_TASTA = {0: 1, 1: 0, 2: 2}

# mouse (see header): key codes sent to the launcher and how long the indicator stays on without mouse, how
# long the mouse pointer stays without mouse, so it doesn't cover the movie during a reading pause
MOUSE_ASCUNDE_MS = 8000
MOUSE_ROTITA_MAXIM = 3      # at most this many pointers per rotation (as in Components/HdsMouseEcran, TASTE_ROTITA)
_KEY_OK, _KEY_UP, _KEY_DOWN, _KEY_LEFT, _KEY_RIGHT, _KEY_BACK = 352, 103, 108, 105, 106, 158
_KEY_CHANNELUP, _KEY_CHANNELDOWN = 402, 403
_SAGETI = (_KEY_UP, _KEY_DOWN, _KEY_LEFT, _KEY_RIGHT)


def faraMouse(cai, fel=None):
	"""Input devices given to the launcher (--intrare), excluding simple mice (REL_X, REL_Y and BTN_LEFT, without keyboard:
	Components/InputDevice.felDupaTaste): the launcher does not grab them (EVIOCGRAB), so the mouse remains with enigma2,
	which sends it to the browser (header, MOUSE-UL). A device that cannot be read remains in the list, as before; a keyboard
	with a touchpad remains with the launcher (its keys work in the page)."""
	if fel is None:
		fel = _felDispozitiv
	return [c for c in cai if fel(c) != "mouse"]


def _felDispozitiv(cale):
	try:
		from Components.InputDevice import felDupaTaste
	except ImportError:
		return None
	try:
		fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)
	except OSError:
		return None
	try:
		return felDupaTaste(fd)
	except Exception:
		return None
	finally:
		os.close(fd)

_activ = [None]
_evacuare_pagina = [None]


def activ():
	"""Currently open browser (only one), or None."""
	n = _activ[0]
	return n if n is not None and n.stare != OPRIT else None


def cedeaza():
	"""Slot for another browser (regular browser, CAM interface, data deletion): an HbbTV application started automatically
	and not yet visible (Components/HdsHbbtvPornire.Controlor.cedeaza) stops immediately. -> browser
	opened after (None: slot is free)."""
	n = activ()
	if n is not None and n.mod == MOD_HBBTV:
		f = getattr(n.a, "cedeaza", None)
		if f is not None:
			try:
				f()
			except Exception as e:
				_jurnal("cedarea locului: %s" % e)
	return activ()


def _text(valoare):
	"""Text only (enigma2 windows return text or None; anything else means empty)."""
	return valoare if isinstance(valoare, str) else ""


def b64(text):
	if not text:
		return "-"
	return base64.b64encode(text.encode("utf-8")).decode("ascii")


def jsonB64(valoare):
	"""JSON (ASCII only) in base64: HbbTV state to launcher; does not break a line and is not written to the log."""
	return base64.b64encode(json.dumps(valoare, ensure_ascii=True, separators=(",", ":")).encode("ascii")).decode("ascii")


def din_b64(text):
	if not text or text == "-":
		return ""
	try:
		return base64.b64decode(text.encode("ascii"), validate=True).decode("utf-8", "replace")
	except (ValueError, TypeError, UnicodeError):
		return ""


def _jurnal(text):
	print("[HdsNavigator] %s" % text)


def tastaAplicatie(harta, cod):
	"""Application mode: what links to the `code` key (Components/HdsAplicatii.tastaPentruNavigator)."""
	try:
		from Components.HdsAplicatii import tastaPentruNavigator
	except ImportError:
		return "navigator", cod
	return tastaPentruNavigator(harta, cod)


def _campMeminfo(nume, cale="/proc/meminfo"):
	"""A field from /proc/meminfo in kB (e.g., "SwapFree"), 0 when missing or unreadable."""
	try:
		with open(cale) as f:
			for rand in f:
				if rand.startswith(nume + ":"):
					return int(rand.split()[1])
	except (IOError, OSError, ValueError, IndexError):
		pass
	return 0


_meminfoLacat = threading.Lock()
_meminfoCitit = {}
_meminfoOcupat = False


def meminfoFundal(cale="/proc/meminfo"):
	"""A single common reading for RAM and swap; last snapshot, None at start."""
	global _meminfoOcupat
	acum = time.monotonic()
	with _meminfoLacat:
		vechi = _meminfoCitit.get(cale)
		if vechi is not None and 0 <= acum - vechi[0] < 1.0:
			return vechi[1]
		if _meminfoOcupat:
			return vechi[1] if vechi is not None else None
		_meminfoOcupat = True
	def lucru():
		global _meminfoOcupat
		date = {}
		try:
			with open(cale) as f:
				for rand in f.read(65536).splitlines():
					cheie, sep, valoare = rand.partition(":")
					if sep and cheie in ("MemAvailable", "SwapFree", "SwapTotal", "MemTotal", "CmaTotal"):
						try:
							date[cheie] = int(valoare.split()[0])
						except (ValueError, IndexError):
							pass
		except (IOError, OSError):
			pass
		with _meminfoLacat:
			if cale not in _meminfoCitit and len(_meminfoCitit) >= 4:
				_meminfoCitit.pop(next(iter(_meminfoCitit)))
			_meminfoCitit[cale] = (time.monotonic(), date)
			_meminfoOcupat = False
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		with _meminfoLacat:
			_meminfoOcupat = False
	return vechi[1] if vechi is not None else None


def swapLiberKb(cale="/proc/meminfo"):
	"""NAV10: SwapFree in kB (0 without swap)."""
	return _campMeminfo("SwapFree", cale)


def swapTotalKb(cale="/proc/meminfo"):
	"""NAV10: SwapTotal in kB (0 without swap)."""
	return _campMeminfo("SwapTotal", cale)


_anunt_memorie = [False]


def anuntaMemoriePutina():
	"""NAV10: memory (with swap) below threshold at browser or HbbTV startup: browser starts anyway, and the user is notified
	once at interface startup that a stick provides swap memory to the receiver (Components.HdsSwap.anuntaStick)."""
	if pePC():
		return
	if _anunt_memorie[0]:
		return
	mem = meminfoFundal()
	if mem is None:
		return
	if mem.get("SwapTotal", 0) > 0:
		# swap is already on: an extra stick wouldn't change anything, so no notification.
		_jurnal("memorie putina, dar swap-ul e pornit: fara anunt")
		return
	_anunt_memorie[0] = True
	try:
		from Components import HdsSwap
		HdsSwap.anuntaStick()
	except Exception as e:
		_jurnal("anuntul pentru stick: %s" % e)


def memoriePentruPornire(mediu):
	"""Memory seen by startup thresholds: with swap when the Environment knows (memorie_cu_swap_kb), otherwise as before."""
	f = getattr(mediu, "memorie_cu_swap_kb", None) or getattr(mediu, "memorie_libera_kb", None)
	try:
		return f() if f is not None else None
	except Exception:
		return None


def cereInstalareaNavigatorului():
	"""NAV10: hds-navigator is missing (Vu+ Solo SE on NAND, where it doesn't fit in the image): installation from the feed
	starts now, without further questions, in internal memory or on an ext4 stick (HdsLimbaRestaurare.navigatorAutomat, same path
	as at startup). A previous final refusal (no space, missing from feed) is not repeated at every channel: HbbTV automatic
	startup passes here at every zap. True when installation is running (started now or earlier)."""
	try:
		from Components import HdsLimbaRestaurare
	except ImportError:
		return False
	try:
		return bool(HdsLimbaRestaurare.navigatorInLucru() or HdsLimbaRestaurare.navigatorAutomat(grabeste=True))
	except Exception as e:
		_jurnal("instalarea navigatorului: %s" % e)
		return False


def textLipsa():
	"""CAN2112B: "lipsa" on an image that keeps the browser for the stick says where the user puts it."""
	try:
		from Components import HdsLimbaRestaurare
		if HdsLimbaRestaurare.navigatorDinCompletari():
			from Components import HdsCompletariAutomate
			return HdsCompletariAutomate.textAlege()
	except ImportError:
		pass
	return ""


class Mediu(object):
	"""Link with enigma2 and the system; replaced during PC tests."""

	def youtube_mips(self):
		"""New profile only on MIPS and with a launcher that recognizes it."""
		import platform
		if not platform.machine().lower().startswith("mips"):
			return False
		from Components.HdsAplicatii import optiuniProgram
		return "youtube-mips" in optiuniProgram(CALE_LANSATOR)

	def container(self):
		from enigma import eConsoleAppContainer
		return eConsoleAppContainer()

	def ceas_nou(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def fb(self):
		try:
			from enigma import fbClass
			return fbClass.getInstance()
		except Exception:
			return None

	def rc(self):
		try:
			from enigma import eRCInput
			return eRCInput.getInstance()
		except Exception:
			return None

	def volum(self, fel):
		"""enigma2 volume (Components/VolumeControl): volume-up, volume-down, mute. enigma2 volume window is not visible while
		the lock on fb0 is set; the bar is drawn by the browser (Navigator.laVolum, VLY0)."""
		try:
			from Components.VolumeControl import VolumeControl
			v = VolumeControl.instance
			if v is None:
				return
			{"volum-sus": v.volUp, "volum-jos": v.volDown, "mut": v.volMute}[fel]()
		except Exception as e:
			_jurnal("volum: %s" % e.__class__.__name__)

	def asculta_volum(self, functie, da):
		"""VLY0: function(level, mute, ms) called after every VOL+/VOL-/MUTE (Components/VolumeControl.ascultatori)."""
		try:
			from Components.VolumeControl import VolumeControl
			lista = VolumeControl.ascultatori
		except Exception as e:
			_jurnal("volum: %s" % e.__class__.__name__)
			return
		if da and functie not in lista:
			lista.append(functie)
		elif not da and functie in lista:
			lista.remove(functie)

	def harta_taste(self):
		from enigma import eActionMap
		return eActionMap.getInstance()

	def marime_ecran(self):
		from enigma import getDesktop
		s = getDesktop(0).size()
		return s.width(), s.height()

	# driver folder for screen margins; None = the one in Components/HdsMargini (PC tests provide another).
	CALE_FB = None

	def margini_ecran(self):
		"""Screen margins chosen by the user (Components/HdsMargini: top, right, bottom, left, in screen pixels);
		{} without module or on error."""
		try:
			from Components import HdsMargini
			latime, inaltime = self.marime_ecran()
			return HdsMargini.citeste(latime, inaltime)
		except Exception as e:
			_jurnal("marginile ecranului: %s" % e)
			return {}

	def osd_pe_tot_ecranul(self, da):
		"""yes=True: graphic layer full screen (/proc/stb/fb/dst_* = 0 0 720 576); yes=False: user margins restored.
		True if written to driver (Components/HdsMargini.aplica)."""
		try:
			from Components import HdsMargini
			latime, inaltime = self.marime_ecran()
			margini = HdsMargini.implicite() if da else self.margini_ecran()
			return HdsMargini.aplica(margini, latime, inaltime, cale=self.CALE_FB or HdsMargini.CALE_FB)
		except Exception as e:
			_jurnal("marginile ecranului: %s" % e)
			return False

	def taste_prin_interfata(self):
		"""the remote of an Android box: few keys, none of its own for the browser menu (Components/HdsControlere.py)"""
		try:
			from boxbranding import getMachineBuild
			from Components.HdsControlere import TELECOMANDA_CU_INAPOI
			return getMachineBuild() in TELECOMANDA_CU_INAPOI
		except Exception:
			return False

	def intrari(self):
		try:
			cai = sorted(os.path.join("/dev/input", n) for n in os.listdir("/dev/input") if n.startswith("event"))
		except OSError:
			return []
		return faraMouse(cai)

	def memorie_libera_kb(self):
		mem = meminfoFundal()
		return mem.get("MemAvailable") if mem is not None else None

	def memorie_normala_kb(self):
		mem = meminfoFundal() or {}
		total = mem.get("MemTotal")
		return max(0, total - mem.get("CmaTotal", 0)) if total is not None else None

	def memorie_cu_swap_kb(self):
		"""MemAvailable and SwapFree from the same snapshot; None until first reading."""
		ram = self.memorie_libera_kb()
		return None if ram is None else ram + self.swap_liber_kb()

	def swap_liber_kb(self):
		return (meminfoFundal() or {}).get("SwapFree", 0)

	def anunta_memorie_putina(self):
		anuntaMemoriePutina()

	def asistenta_activa(self):
		# without the assistant module (other image, PC tests) there is no one to see the screen.
		try:
			from Components.HdsAsistentaControl import asistentaActiva
		except ImportError:
			return False
		return asistentaActiva()

	def interfata_locala(self, adresa):
		from Components.HdsAsistentaControl import interfataLocalaBlocata
		return interfataLocalaBlocata(adresa, verifica_chiar_oprita=True)

	def refuza_secret(self, session):
		try:
			from Components.HdsAsistentaControl import cereOprirePentruSecret
		except ImportError:
			return False
		return cereOprirePentruSecret(session)

	def exista(self, cale):
		return os.path.exists(cale)

	def script_pagina(self, script_aplicatie=None, youtube=False, youtube_auto=True, youtube_uhd=False):
		"""Codec script, application script, and YouTube cycle, with optional timed retry. Without
		codecs to refuse and without YouTube addition, the application script remains."""
		fara = codecuriFaraPlaca()
		if not fara and not youtube:
			return None
		text = ""
		try:
			if script_aplicatie:
				with open(script_aplicatie, encoding="utf-8") as f:
					text = f.read()
			if youtube:
				if youtube_uhd:
					text += "\nwindow.__hdsYouTubeUHD = true;"
				text += "\nwindow.__hdsYouTubeAutoReluare = %s;" % ("true" if youtube_auto else "false")
				with open(CALE_YOUTUBE_JS, encoding="utf-8") as f:
					text += "\n" + f.read()
			with open(CALE_SCRIPT_PAGINA, "w", encoding="utf-8") as f:
				f.write(scriptCodecuri(fara or [], text))
		except (IOError, OSError, ValueError) as e:
			_jurnal("scriptul paginii: %s" % e.__class__.__name__)
			return None
		return CALE_SCRIPT_PAGINA

	def semnal(self, pid, sig):
		try:
			os.kill(pid, sig)
		except OSError:
			pass

	def culege(self, pid):
		"""short waitpid after SIGKILL, so the process doesn't remain a zombie."""
		for _i in range(20):
			try:
				if os.waitpid(pid, os.WNOHANG)[0]:
					return
			except OSError:
				return
			time.sleep(0.01)

	def limba(self):
		try:
			from Components.Language import language
			return (language.getLanguage() or "ro")[:2]
		except Exception:
			return "ro"

	def jurnal_erori(self, bloc):
		"""A block in the error log (JURNAL_ERORI, rotated), at most JURNAL_PE_PORNIRE since enigma2 startup."""
		if _jurnal_scrise[0] >= JURNAL_PE_PORNIRE:
			return False
		_jurnal_scrise[0] += 1
		return scrie_jurnal_rotit(JURNAL_ERORI, bloc)

	def jurnal_erori_pagina(self, bloc):
		"""A block with page errors (HbbTV module) in the same log, with its counter, without taking from the crash
		budget (JURNAL_PE_PORNIRE) and without a cap since enigma2 startup (HBT2)."""
		_jurnal_pagina_scrise[0] += 1
		return scrie_jurnal_rotit(JURNAL_ERORI, bloc)

	def prefix_retea(self, mod):
		"""Startup prefix when the user started VPN only for the browser and HbbTV (Components/HdsVpn.py: ip
		netns exec <VPN namespace>); [] when VPN is off, in another mode, or missing from the image (without VPN
		programs, SystemInfo["HdsVpn"], the module doesn't even load): startup so far. CAM interface (MOD_CAM)
		is on the receiver (127.0.0.1), so it always remains outside."""
		if mod == MOD_CAM:
			return []
		try:
			from Components.SystemInfo import SystemInfo
			if not SystemInfo.get("HdsVpn"):
				return []
			from Components import HdsVpn
			return list(HdsVpn.prefixNavigator())
		except Exception as e:
			_jurnal("VPN: %s" % e.__class__.__name__)
			return []


class Ascultator(object):
	"""What the screen learns from the browser. Methods are called on the enigma2 thread."""

	def laPas(self, pas, procent):
		"""step: 'startup' or 'loading'; percent: of page loading (-1 if none)."""

	def poateArata(self):
		"""Called at the first page, before the lock: False stops the browser (screen is no longer free)."""
		return True

	def laAratat(self):
		"""Browser has the screen."""

	def laInchidereSigura(self):
		"""The exit key was held: the program is being closed, Enigma2 takes the screen back."""

	def laEcranInapoi(self):
		"""Enigma2 has the screen again (after unlock): screen is redrawn."""

	def laCerere(self, fel, date):
		"""A window to open over the browser (browser is already hidden): keyboard, address, authentication,
		dialog, choice, menu, exit, favorites, close. After it, the screen calls reia()."""

	def laFavorit(self, adresa, titlu):
		"""Response to ceresFavorit()."""

	def laOprit(self, motiv):
		"""Process finished. reason: None (closed by us), or an error code (see TEXTE_EROARE)."""

	def laDecodorTinut(self):
		"""NAV11, optional (searched with getattr): True while a page movie holds the board decoder
		(HdsDecodorWeb loan). Then shutdown waits for release (Navigator.decodorEliberat) before any signal."""
		return False

	def laPrimaPaginaAscunsa(self):
		"""HbbTV module with JS layer: first page is ready, but remains hidden (no lock) until reia()."""

	def laHbbtv(self, comanda, argumente):
		"""HbbTV module: a line "HBBTV <command> <arguments>" (JS layer or page requests, see hds-hbbtv.js)."""

	def laIncarcare(self):
		"""A new page starts loading after the first page (line "INCARCARE"), while the browser is on screen
		or hidden: e.g., HbbTV application continues after a key (HdsHbbtvPornire, tracked RED)."""


def N_(text):
	return text


# error texts, by code (shown by screen, translated with textEroare)
TEXTE_EROARE = {
	"lipsa": N_("Navigatorul lipsește din această imagine."),
	# NAV10: same text as in Applications (HdsAplicatii.TEXT_NAVIGATOR_PORNIT), already translated
	"se-instaleaza": N_("Se instalează navigatorul web. Durează câteva minute; un mesaj îți spune când e gata."),
	"memorie": N_("Memoria liberă a receptorului nu ajunge pentru navigator."),
	"pornire": N_("Navigatorul nu a pornit."),
	"fara-imagine": N_("Navigatorul nu a putut porni."),
	"termen-pornire": N_("Navigatorul nu a pornit în %d de secunde."),
	"termen-incarcare": N_("Pagina nu s-a încărcat în %d de secunde."),
	"blocat": N_("Navigatorul nu mai răspunde și a fost oprit."),
	"cazut": N_("Navigatorul s-a oprit singur."),
	"memorie-pagina": N_("Pagina a folosit prea multă memorie și navigatorul a fost oprit."),
	"retea": N_("Pagina nu s-a deschis: legătura în rețea nu merge."),
	"dns": N_("Pagina nu s-a deschis: adresa nu mai există pe internet."),
	"politica": N_("Pagina nu s-a deschis."),
	"certificat": N_("Certificatul interfeței nu a fost primit."),
	"alta": N_("Pagina nu s-a deschis."),
}


# launcher layer texts (drawn by it at the bottom of the screen)
TEXTE_STRAT = {
	"ajutor-pagina": N_("ALBASTRU: pointer. Săgeți: mișcare. OK: clic. TEXT: tastatură. EXIT: închide."),
	"scrie": N_("OK sau TEXT: scrie"),
	"fara-camp": N_("Niciun câmp de scris pe ecran"),
	"indicator": N_("Indicator: săgețile îl mișcă, OK face clic, ALBASTRU revine la selecție"),
	"scrie-indicator": N_("TEXT: scrie"),
}


def _traducere(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# Border style: launcher words (hds-navigator.c, CULORI_NUME ...), which are also setting values
# (setari.CULORI_CHENAR ...); the first is the factory default. Pulse off starts as "off", otherwise speed.
CHENAR_CULORI = ("galben", "alb", "verde", "albastru", "portocaliu", "rosu", "auto")
CHENAR_FORME = ("dreptunghi", "rotunjit", "subliniere", "fundal")
CHENAR_GROSIMI = ("normal", "subtire", "gros")
CHENAR_VITEZE = ("normal", "lent", "rapid")


def stilChenar(setari):
	"""(on, color, shape, thickness, pulse) from browser settings; a missing or unknown value is the factory
	default (border on, yellow, rectangle, normal, normal pulse)."""
	s = setari or {}

	def ales(cheie, voie):
		v = str(s.get(cheie, voie[0]))
		return v if v in voie else voie[0]
	puls = "oprit" if s.get("chenar_puls", True) is False else ales("chenar_viteza", CHENAR_VITEZE)
	return (s.get("chenar", True) is not False, ales("chenar_culoare", CHENAR_CULORI), ales("chenar_forma", CHENAR_FORME),
		ales("chenar_grosime", CHENAR_GROSIMI), puls)


def argumenteChenar(setari):
	"""Style options for the launcher, only those differing from factory."""
	_pornit, culoare, forma, grosime, puls = stilChenar(setari)
	a = []
	for optiune, valoare, fabrica in (("--chenar-culoare", culoare, CHENAR_CULORI[0]), ("--chenar-forma", forma, CHENAR_FORME[0]),
			("--chenar-grosime", grosime, CHENAR_GROSIMI[0]), ("--chenar-puls", puls, CHENAR_VITEZE[0])):
		if valoare != fabrica:
			a += [optiune, valoare]
	return a


def rezumatTimpi(timpi, desen=""):
	"""A line for the log: for each type of TIME, count, median, and maximum (ms)."""
	parti = []
	for fel in sorted(timpi):
		v = sorted(timpi[fel])
		if v:
			if fel == "tasta-fara-cadru":
				parti.append("%s: %d" % (fel, len(v)))
			else:
				parti.append("%s: %d, mediana %d ms, cel mai mult %d ms" % (fel, len(v), v[len(v) // 2], v[-1]))
	return "raspunsul la taste (desen %s): %s" % (desen or "?", "; ".join(parti) if parti else "nicio tasta masurata")


def textEroare(motiv, traducere=None):
	"""Error text, translated (translation = enigma2 _ function; without it, the Romanian text)."""
	t = traducere or (lambda s: s)
	sablon = TEXTE_EROARE.get(motiv) or TEXTE_EROARE["alta"]
	if motiv == "termen-pornire":
		return t(sablon) % TERMEN_PORNIRE_S
	if motiv == "termen-incarcare":
		return t(sablon) % TERMEN_INCARCARE_S
	return t(sablon)


class Navigator(object):
	"""An open browser: MOD_CAM mode (single host, nothing on disk), MOD_OBISNUIT (any address, profile),
	or MOD_HBBTV (channel's HbbTV application; hbbtv = {"agent": HbbTV part of User-Agent, "user":
	username without root, or empty})."""

	def __init__(self, ascultator, mod, adresa, mediu=None, setari=None, cam=None, dosar_date=None, dosar_cache=None,
			hbbtv=None, stare_hbbtv=None, aplicatie=None):
		self.a = ascultator
		self.mod = mod
		self.adresa = adresa
		self.m = mediu or Mediu()
		self.setari = setari            # {"zoom", "font_minim", "draw", "border", "chenar_culoare" ...}; None = defaults
		self.cam = cam or {}            # CAM mode: {"host", "port", "schema"}
		self.hbbtv = hbbtv or {}        # HbbTV mode: {"agent", "user", "marire_copiere" (only when off)}
		self.stare_hbbtv = stare_hbbtv or {}   # HbbTV mode: parts of startup state (app, channel, config,
		# ...) application mode: {"program": engine path, "arguments": [agent, script], "keys": key map}
		self.aplicatie = aplicatie or {}
		self.strat_hbbtv = None         # JS layer in page: None (unknown yet), True, False
		self.dosar_date = dosar_date
		self.dosar_cache = dosar_cache
		self.stare = OPRIT
		self._volum_stiut = None    # VLY0: program knows "volume" command (None: unknown yet, False: old browser)
		self._volum_trimis = False  # "volume" sent and no response yet
		self.desen = ""
		self.rezerva = ""
		self._prima_venita = False      # FIRST-PAGE arrived (a GL crash after it is not remembered on disk)
		self.camp = "niciunul"
		self.cu_indicator = False
		self._zona = None           # page on enigma2 screen (x, y, width, height), from arguments(); for mouse
		self._mouse_indicator = False   # indicator turned on by mouse (stops itself); False when user turned it on
		self.marire = 0
		self.progres = -1
		self.timpi = {}             # lines "TIME type ms": key response, summarized in log at shutdown
		self._erori = collections.deque(maxlen=JURNAL_RANDURI_ERORI)   # error output, cleaned (error log)
		self._erori_pagina = []     # HbbTV mode: page errors arrived and not yet written (ERORI_PAGINA_DUPA_MS)
		self._blocuri_pagina = 0    # how many blocks with page errors were written while the application runs
		self._erori_pagina_programat = False   # a fixed flush deadline is active for queued messages
		self._stari = collections.deque(maxlen=JURNAL_RANDURI_STARI)   # last HDS-NAV lines, shortened
		self.eroare_incarcare = None
		self.acces_site = None
		self._cadru_youtube = None
		self._film_youtube = 0
		self._c = None
		self._pid = None
		self._video_pagina = None
		self._mostre_youtube = 0
		self._limita_memorie_mb = 0
		self._paza_memorie = None
		self._tampon = ""
		self._tampon_err = ""
		self._decodoare = {}        # UTF-8 decoder on pipe (output and errors come as bytes, see _text)
		self._masca_erori = None
		self._fb_blocat = False
		self._rc_blocat = False
		self._cadru_spus = False    # the browser says it has drawn; _cadru_aratat = something has reached the screen
		self._cadru_aratat = False
		self._osd_plin = False      # graphic layer placed full screen over user margins (_osdPlin)
		self._taste_legate = False
		self._oprit_de_noi = False
		self._dupa_ascuns = None
		self._coada = []            # windows requested by the page while another enigma2 window was open
		self._asteptat = None       # response requested by us while browser is hidden (current address)
		self._aratat_anuntat = False
		self._motiv = None
		self._capabilitati = set()
		self._pornit_la = None
		self._ceas_pornire = self.m.ceas_nou(self._termenPornire)
		self._ceas_incarcare = self.m.ceas_nou(self._termenIncarcare)
		self._ceas_viu = self.m.ceas_nou(self._termenViu)
		self._ceas_memorie = self.m.ceas_nou(self._verificaMemorie)
		self._ceas_ascuns = self.m.ceas_nou(self._termenAscuns)
		self._ceas_oprire = self.m.ceas_nou(self._treaptaOprire)
		self._ceas_erori_pagina = self.m.ceas_nou(self._scrieEroriPagina)
		self._ceas_mouse = self.m.ceas_nou(self._mouseGata)
		self._ceas_tinere = self.m.ceas_nou(self.inchideSigur)
		self._ceas_cadru = self.m.ceas_nou(self._termenCadru)
		self._treapta = 0
		self._astept_film = False   # NAV11: shutdown waits for movie to return decoder (decodorEliberat)
		self._iesire_dupa_film = False
		self.fortat_cu_film = False  # NAV11: SIGKILL while movie held decoder (read by screen in laOprit)
		self._paze = set()
		self._paza_pornire = False
		self._peInterfataLocala = self.mod == MOD_CAM

	# ------------------------------------------------------------ boot

	def argumente(self):
		"""Launcher arguments (without program)."""
		latime, inaltime = self.m.marime_ecran()
		hbbtv = self.mod == MOD_HBBTV
		aplicatie = self.mod == MOD_APLICATIE
		youtube_mips = False
		if aplicatie and self.aplicatie.get("id") == "youtube" and self.program() == CALE_LANSATOR:
			pagina_tv = _paginaYouTube(self)
			verifica = getattr(self.m, "youtube_mips", None)
			youtube_mips = pagina_tv and (latime, inaltime) in ((1920, 1080), (1280, 720)) and bool(verifica and verifica())
		margini = []
		self._zona = (0, 0, latime, inaltime)
		if hbbtv or aplicatie:
			latime_css = latime // 2 if youtube_mips else LATIME_CSS
			scara = latime / float(latime_css)
		else:
			# inside theme margins, with PC width (see MARGINE_X_1080, SCARA_PAGINA_1080)
			k = latime / 1920.0
			mx = int(round(MARGINE_X_1080 * k))
			my = int(round(MARGINE_Y_1080 * inaltime / 1080.0))
			# 0.7.8 (CRM): while browser holds the screen, graphic layer is full screen (_osdPlin); page remains within
			# user-chosen screen margins when they are larger than theme margins
			mo = self._marginiOm()
			mx = max(mx, int(mo.get("stanga", 0)), int(mo.get("dreapta", 0)))
			my = max(my, int(mo.get("sus", 0)), int(mo.get("jos", 0)))
			latime, inaltime = latime - 2 * mx, inaltime - 2 * my
			latime_css = int(round(latime / (SCARA_PAGINA_1080 * k)))
			scara = latime / float(latime_css)
			margini = ["--margine-x", str(mx), "--margine-y", str(my)]
			self._zona = (mx, my, latime, inaltime)
		inaltime_css = int(round(inaltime / scara))
		a = ["--latime", str(latime_css), "--inaltime", str(inaltime_css), "--scara", "%.4f" % scara,
			"--ascuns", "--limba", self.m.limba()] + margini
		if not pePC():
			a += ["--oom", "1000"]
		if youtube_mips:
			a += ["--youtube-mips", "--marire-la-copiere"]
		if self.m.fb() is not None and self.m.exista("/dev/fb0"):
			a += ["--fb", "/dev/fb0"]
			# in HbbTV and application modes, remote remains with enigma2: no input devices, so no EVIOCGRAB
			for i in [] if (hbbtv or aplicatie or self._tastePrinInterfata()) else self.m.intrari():
				a += ["--intrare", i]
		s = self.setari or {}
		if hbbtv and s.get("hbbtv_cadre_reduse", False) and self.program() == CALE_LANSATOR:
			a.append("--hbbtv-cadre-reduse")
		if s.get("bara_fara_animatie", True) and self.program() == CALE_LANSATOR:
			a.append("--bara-fara-animatie")
		if s.get("spatial_ecran", False) and not hbbtv and not aplicatie and self.program() == CALE_LANSATOR:
			a.append("--spatial-ecran")
		if not _gl_cazut[0] and gl_cazut_pe_disc():
			_gl_cazut[0] = True             # crashed before first page at a previous startup (FISIER_GL_CAZUT)
			_jurnal("desenul pe procesor: GL a cazut la o pornire de dinainte (%s)" % FISIER_GL_CAZUT)
		if s.get("desen") == "procesor" or _gl_cazut[0]:
			a.append("--cpu")
		if not hbbtv and not aplicatie and s.get("chenar", True) is not False:
			a.append("--chenar")  # border on selection, drawn by launcher (in HbbTV mode it is drawn by the application)
			a += argumenteChenar(s)
		if not hbbtv:
			for cheie in sorted(TEXTE_STRAT):
				if cheie == "ajutor-pagina" and not (aplicatie and self.aplicatie.get("taste") == "pagina"):
					continue
				a += ["--text", "%s=%s" % (cheie, b64(_traducere(TEXTE_STRAT[cheie])))]
		font = str(s.get("font_minim", "14"))
		if font.isdigit() and int(font) > 0 and not hbbtv and not aplicatie:
			a += ["--font-minim", font]
		marire = str(s.get("marire", "auto"))
		if hbbtv or aplicatie:
			pass
		elif marire == "auto":
			a.append("--marire-auto")
		elif marire.isdigit():
			a += ["--marire", "%.2f" % (int(marire) / 100.0)]
		mem = self.m.memorie_libera_kb()
		if mem and not pePC():
			normala = getattr(self.m, "memorie_normala_kb", lambda: None)()
			minim = min(150, max(1, int(normala / 1024 * 0.25))) if normala else 150
			self._limita_memorie_mb = max(minim, min(400, int(mem / 1024 * 0.6)))
			if normala:
				self._limita_memorie_mb = min(self._limita_memorie_mb, max(1, int(normala / 1024 * 0.6)))
			a += ["--memorie-mb", str(self._limita_memorie_mb)]
		if self.mod == MOD_CAM:
			gazda = self.cam.get("gazda") or "127.0.0.1"
			port = int(self.cam.get("port") or 0)
			a += ["--efemer", "--numai-gazda", "%s:%d" % (gazda, port)]
			if self.cam.get("schema") == "https":
				a += ["--certificat-local", str(port), "--gazda-certificat", gazda]
		else:
			if hbbtv:
				a.append("--hbbtv")
				# scaling on copy: HBBTV_MARIRE_LA_COPIERE, except when "Clear HbbTV" setting turns it off.
				# Launcher does it only at 1.5 scale; otherwise ignores it with a WARNING.
				if self.hbbtv.get("marire_copiere", HBBTV_MARIRE_LA_COPIERE) and abs(scara - 1.5) < 0.001:
					a.append("--marire-la-copiere")
				agent = _text(self.hbbtv.get("agent"))
				if agent and not any(ch in agent for ch in "\r\n"):
					a += ["--agent-adaugat", agent]
				utilizator = _text(self.hbbtv.get("utilizator"))
				if utilizator and utilizator.isalnum():
					a += ["--utilizator", utilizator]
				if self.m.exista(CALE_HBBTV_JS):
					a += ["--hbbtv-js", CALE_HBBTV_JS]
				for cheie in PARTI_LINIE:
					if cheie in self.stare_hbbtv:
						a += ["--hbbtv-parte", "%s=%s" % (cheie, jsonB64(self.stare_hbbtv[cheie]))]
			if aplicatie:
				for x in self.aplicatie.get("argumente") or []:
					x = _text(x)
					if x and not any(ch in x for ch in "\r\n"):
						a.append(x)
				# YTS0 (0.8.0, ozgurc67, Vu+ Solo SE): on boards with rendering on CPU (without usable EGL), page is
				# rendered at 1280x720 and launcher scales it on copy, like HbbTV (YouTube held a full core at 1920x1080);
				# hds-navigator does it only with rendering on CPU, with GL it changes nothing. Not for hds-chromium.
				if abs(scara - 1.5) < 0.001 and self.program() == CALE_LANSATOR:
					a.append("--marire-la-copiere")
			if self.dosar_date:
				a += ["--date", self.dosar_date]
			if self.dosar_cache:
				a += ["--cache", self.dosar_cache]
			if s.get("cache_disc", False) and self.program() == CALE_LANSATOR:
				a.append("--cache-sur-disc")
			if not hbbtv and self.program() == CALE_LANSATOR:
				self._scriptPagina(a)
		a.append(self.adresa)
		return a

	def _scriptPagina(self, a):
		"""A single --script: board codecs, application script, and YouTube option. HbbTV
		and other engines do not pass through here."""
		f = getattr(self.m, "script_pagina", None)
		tv = self.mod == MOD_APLICATIE and self.aplicatie.get("decodor") and _paginaYouTube(self)
		youtube = self.mod == MOD_APLICATIE and (self.aplicatie.get("id") == "youtube" or tv)
		if f is None:
			return
		i = a.index("--script") if "--script" in a[:-1] else -1
		script = a[i + 1] if i >= 0 else None
		if youtube:
			auto = bool((self.setari or {}).get("youtube_reluare_derulare", True))
			cale = f(script, youtube=True, youtube_auto=auto, youtube_uhd=bool(tv and _youtubeUHD(self)))
		else:
			cale = f(script)
		if not cale:
			return
		if i >= 0:
			a[i + 1] = cale
		else:
			a += ["--script", cale]

	def porneste(self, _verificat=False):
		"""Starts the process. False (and laOprit with reason) if not possible. An HbbTV application started automatically and not
		yet visible yields the slot to another browser (cedeaza). Assistant does not stop startup (nor does access module mode):
		team does not see the screen while browser is open."""
		if _evacuare_pagina[0] is not None:
			_evacuare_pagina[0]()
		if activ() is not None and activ() is not self and self.mod != MOD_HBBTV:
			cedeaza()
		if activ() is not None and activ() is not self:
			_jurnal("un navigator e deja deschis")
			return False
		if not self.m.exista(self.program()):
			# NAV10: image browser is missing (Solo SE on NAND): installs now, and user is notified.
			if self.program() == CALE_LANSATOR and cereInstalareaNavigatorului():
				return self._nuAPornit("se-instaleaza")
			return self._nuAPornit("lipsa")
		jpegBun()
		mem = memoriePentruPornire(self.m)
		if not pePC() and mem is not None and mem < MEMORIE_MINIMA_KB:
			# NAV10: no longer refused; starts anyway, with notification for stick.
			_jurnal("memorie %d kB (cu swap), sub prag: porneste oricum" % mem)
			getattr(self.m, "anunta_memorie_putina", anuntaMemoriePutina)()
		argv = self.argumente()
		c = self.m.container()
		c.stdoutAvail.append(self._date)
		c.stderrAvail.append(self._dateErr)
		c.appClosed.append(self._inchis)
		self._c = c
		self.stare = PORNIRE
		_activ[0] = self
		self._pornit_la = time.time()
		# program, then argv[0] and arguments: without command interpreter. With VPN started only for browser and HbbTV,
		# ip netns exec comes in front (same process, so group shutdown remains the same); otherwise nothing.
		prefix = self.m.prefix_retea(self.mod) if hasattr(self.m, "prefix_retea") else []
		# <video> on board (HVA-075): hdsdvb quirk environment and loan server path, via /usr/bin/env, in front of VPN
		# prefix (exec after exec: same process, environment passes forward)
		comanda = self._prefixDecodor() + list(prefix) + [self.program()] + list(argv)
		if prefix:
			_jurnal("prin VPN (namespace de retea)")
		if c.execute(comanda[0], *comanda) != 0:
			self._desprinde()
			self.stare = OPRIT
			_activ[0] = None
			return self._nuAPornit("pornire")
		try:
			self._pid = c.getPID()
		except Exception:
			self._pid = None
		_jurnal("pornit (mod %s, pid %s)" % (self.mod, self._pid))
		self._pornestePazaMemorie()
		self._ascultaVolum(True)
		self._ceas_pornire.start(TERMEN_PORNIRE_S * 1000, True)
		self._ceas_viu.start(termen_viu_s() * 1000, True)
		self.a.laPas("pornire", -1)
		return True

	def program(self):
		"""Started program: hds-navigator, except application mode with another engine (aplicatie["program"])."""
		if self.mod == MOD_APLICATIE and self.aplicatie.get("program"):
			return self.aplicatie["program"]
		return CALE_LANSATOR

	def _prefixDecodor(self):
		"""With the loan server (HbbTV mode: hbbtv["decoder"]; application mode on the image navigator, e.g., YouTube
		for TV: application["decoder"]): ["/usr/bin/env", "HDS_DECODOR=...", ...]. Without it, with the WebKit with video
		OR when the response is not yet known (None: search from enigma2 startup is still running): board sinks removed
		from the process register (HdsDecodorWeb.mediu_fara_placa; on a WebKit without video it changes nothing).
		Otherwise []."""
		cale = ""
		if self.mod != MOD_HBBTV:
			aplicatie = getattr(self, "aplicatie", None) or {}
			program = aplicatie.get("program", CALE_LANSATOR)
			if self.mod == MOD_APLICATIE and program != CALE_LANSATOR:
				if not decodorChromium(program):
					return []
				from Components import HdsDecodorWeb
				# Share only the validated socket, without WebKit-specific environment switches.
				return HdsDecodorWeb.mediu_navigator(_text(aplicatie.get("decodor")))[:2]
			if self.mod in (MOD_APLICATIE, MOD_OBISNUIT):
				cale = _text(aplicatie.get("decodor"))
		else:
			cale = _text(self.hbbtv.get("decodor"))
		try:
			from Components import HdsDecodorWeb
		except ImportError:
			return []
		if cale:
			if self.mod == MOD_APLICATIE and _paginaYouTube(self) and _youtubeUHD(self):
				return HdsDecodorWeb.mediu_navigator(cale, youtube_uhd=True)
			return HdsDecodorWeb.mediu_navigator(cale, hbbtv=self.mod == MOD_HBBTV)
		if HdsDecodorWeb.webkit_cu_video(numai_stiut=True) is not False:
			return HdsDecodorWeb.mediu_fara_placa()
		return []

	def _nuAPornit(self, motiv):
		self._motiv = motiv
		self.a.laOprit(motiv)
		return False

	# ------------------------------------------------------------ comenzi

	def _scrie(self, rand):
		if self._c is not None and self.stare != OPRIT:
			self._c.write(rand + "\n")

	def anuntAsistenta(self, text):
		if self.stare != ARATAT or self._c is None or "anunt-asistenta" not in self._capabilitati:
			return False
		try:
			self._scrie("anunt-asistenta " + b64(text))
		except (IOError, RuntimeError):
			_jurnal("mesajul asistentei asteapta: procesul paginii nu mai primeste comenzi")
			return False
		return True

	def url(self, adresa):
		adresa = _text(adresa)
		if adresa and not any(ch in adresa for ch in "\r\n"):
			def verificat(blocat):
				if blocat:
					self._anuntaPaza()
				else:
					self._scrie("url " + adresa)
			self._pazaAdresa(adresa, verificat)

	def _pazaAdresa(self, adresa, gata, verifica_chiar_oprita=False):
		"""No address is blocked while support is running, nor is the web interface of the access modules: the team cannot see the screen
		while the browser is open (capture is refused), and the page text is not sent."""
		gata(False)

	def _asistentaActiva(self):
		functie = getattr(self.m, "asistenta_activa", None)
		return bool(functie is not None and functie())

	def refuzaSecret(self, session=None):
		functie = getattr(self.m, "refuza_secret", None)
		return bool(functie is not None and functie(session))

	def _anuntaPaza(self):
		if not self._aratat_anuntat:
			self._motiv = "asistenta"
			self.opreste()
			return
		self._cere("asistenta", {})

	def inapoi(self):
		self._scrie("inapoi")

	def inainte(self):
		self._scrie("inainte")

	def reincarca(self):
		self._scrie("reincarca")

	def marirePas(self, pas):
		self._scrie("marire-pas %d" % pas)

	def enter(self):
		self._scrie("enter")

	def textInCamp(self, text):
		"""Text (from the web interface) enters the active field of the page, at the cursor. False if the browser is not on
		screen."""
		if self.stare not in (ARATAT, ASCUNS) or not text:
			return False
		if self.camp == "parola":
			if self.refuzaSecret(getattr(self.a, "session", None)):
				return False
		self._scrie("text64 " + b64(text[:TEXT_MAXIM]))
		return True

	def valoareCamp(self, text):
		self._scrie("valoare64 " + b64(_text(text)[:TEXT_MAXIM]))

	def autentificare(self, utilizator, parola):
		if not isinstance(utilizator, str):
			self._scrie("autentificare-anulata")
		else:
			self._scrie("autentificare %s %s" % (b64(utilizator), b64(_text(parola))))

	def dialog(self, da, text=None):
		if isinstance(text, str) and da:
			self._scrie("dialog 1 " + b64(text))
		else:
			self._scrie("dialog %d" % (1 if da else 0))

	def alegere(self, index):
		self._scrie("alegere %d" % (index if index is not None else -1))

	def ceresFavorit(self):
		self._scrie("favorit?")

	def ceresAdresa(self):
		"""Current address, for the address bar: comes as an "address" request (even while the browser is hidden)."""
		self._asteptat = "adresa"
		self._scrie("adresa?")

	def tasta(self, cod, valoare):
		self._scrie("tasta %d %d" % (cod, valoare))

	def hbbtvParte(self, cheie, valoare):
		"""Part of the HbbTV state towards the page (and kept by the launcher for subsequent documents)."""
		if self.mod == MOD_HBBTV:
			self._scrie("hbbtv-parte %s %s" % (cheie, jsonB64(valoare)))

	def hbbtvEv(self, valoare):
		"""An HbbTV event towards the current page."""
		if self.mod == MOD_HBBTV:
			self._scrie("hbbtv-ev %s" % jsonB64(valoare))

	def vizibil(self, da):
		"""HbbTV mode: page visible or not for WebKit (the application started automatically and not yet seen does
		not draw); the launcher responds "VISIBLE 0|1"."""
		if self.mod == MOD_HBBTV:
			self._scrie("vizibil %d" % (1 if da else 0))

	def indicator(self, activ=None):
		"""Pointer (mouse from arrows): on, off, or toggled (None)."""
		self._scrie("indicator" if activ is None else "indicator %d" % (1 if activ else 0))

	# ------------------------------------------------------------ mouse (header, MOUSE)

	def peEcran(self):
		"""The page is visible and the mouse works (not in HbbTV mode)."""
		return self.stare == ARATAT and self.mod != MOD_HBBTV

	def _punctPagina(self, x, y):
		"""enigma2 screen pixels -> launcher page pixels (no margins), in page."""
		zx, zy, zl, zi = self._zona or ((0, 0) + tuple(self.m.marime_ecran()))
		return (min(max(int(x) - zx, 0), max(zl - 1, 0)), min(max(int(y) - zy, 0), max(zi - 1, 0)))

	def _mouseIndicator(self, x, y):
		if not self._mouse_indicator and not self.cu_indicator:
			self._scrie("indicator 1 mouse")
			self._mouse_indicator = True
		self._scrie("indicator-la %d %d" % self._punctPagina(x, y))
		if self._mouse_indicator:
			self._ceas_mouse.start(MOUSE_ASCUNDE_MS, True)

	def _mouseOpreste(self):
		self._ceas_mouse.stop()
		if self._mouse_indicator:
			self._mouse_indicator = False
			if self.stare in (ARATAT, ASCUNS):
				self._scrie("indicator 0")
				self.cu_indicator = False   # "POINTER 0" state comes later; a movement until then restarts it.

	def _mouseGata(self):
		self._mouseOpreste()

	def _tastaScurta(self, cod):
		self._scrie("tasta %d 1" % cod)
		self._scrie("tasta %d 0" % cod)

	def mouse(self, fel, x=None, y=None, pasi=0):
		"""Mouse in page; x, y in enigma2 screen pixels. type: "move" (arrow there), "click" (arrow there, then click
		in page), "wheel" (steps > 0 = down: DOWN arrows, < 0 = UP; with indicator turned on by user, a page with CH-/CH+),
		"back" (Back: in applications via application map, in navigator previous page). True if navigator took
		it; False when it doesn't have the screen (then mouse remains the enigma2's)."""
		if not self.peEcran():
			return False
		if fel in ("misca", "clic"):
			if x is None or y is None:
				return False
			self._mouseIndicator(x, y)
			if fel == "clic":
				self._tastaScurta(_KEY_OK)
			return True
		if fel == "rotita":
			pasi = int(pasi or 0)
			if not pasi:
				return True
			if self.cu_indicator and not self._mouse_indicator:
				self._tastaScurta(_KEY_CHANNELDOWN if pasi > 0 else _KEY_CHANNELUP)
				return True
			self._mouseOpreste()
			for _i in range(min(abs(pasi), MOUSE_ROTITA_MAXIM)):
				self._tastaScurta(_KEY_DOWN if pasi > 0 else _KEY_UP)
			return True
		if fel == "inapoi":
			cod = _KEY_BACK
			if self.mod == MOD_APLICATIE:
				cale, cod = tastaAplicatie(self.aplicatie.get("taste"), cod)
				if cale != "navigator":
					return True
			self._tastaScurta(cod)
			return True
		return False

	def scrie(self):
		"""Like the TEXT key: keyboard for the focused field or for the first field on the screen."""
		self._scrie("scrie")

	def schimbaChenar(self, setari):
		"""Border and its style, changed by user while navigator is open: launcher redraws it on the spot (while hidden,
		at 'show'). settings: as at startup ({"border", "chenar_culoare", ...}). In HbbTV mode there is no border.
		False if nothing was sent."""
		self.setari = dict(self.setari or {})
		self.setari.update(setari or {})
		if self.mod == MOD_HBBTV or self.stare in (OPRIT, OPRIRE):
			return False
		pornit, culoare, forma, grosime, puls = stilChenar(self.setari)
		self._scrie("chenar %d %s %s %s %s" % (1 if pornit else 0, culoare, forma, grosime, puls))
		return True

	# ------------------------------------------------------------ process exit

	def _text(self, date, teava):
		"""Bytes from a pipe ("output" or "errors") as UTF-8 text. eConsoleAppContainer gives bytes; with a decoder on the
		pipe, a character split between two reads comes out whole, and its half does not stick to the other pipe."""
		if not isinstance(date, (bytes, bytearray)):
			return date
		d = self._decodoare.get(teava)
		if d is None:
			d = self._decodoare[teava] = codecs.getincrementaldecoder("utf-8")("replace")
		return d.decode(date)

	def _date(self, text):
		self._tampon = self._randuri(self._tampon + self._text(text, "iesire"))

	def _dateErr(self, text):
		# Error output (WebKit, GLib, HDS-NAV error lines): whole lines, cleaned, remain in _errors
		# for the error log (written only at a crash shutdown); HDS-NAV lines are treated as output.
		tampon = self._tampon_err + self._text(text, "erori")
		for rand in tampon.split("\n")[:-1]:
			if rand.strip():
				curat = self._curataEroare(rand + "\n").rstrip("\r\n")
				self._erori.append(curat)
				if self.mod == MOD_HBBTV and rand.startswith(PREFIX_EROARE_PAGINA):
					self._erori_pagina.append(curat[len(PREFIX_EROARE_PAGINA):])
					# We write the burst in batches, without losing lines between the first and last error.
					if len(self._erori_pagina) >= JURNAL_RANDURI_ERORI:
						self._ceas_erori_pagina.stop()
						self._scrieEroriPagina()
					if self._erori_pagina and not self._erori_pagina_programat:
						# Fixed deadline from the first queued message: continuous logs cannot postpone the flush.
						self._erori_pagina_programat = True
						self._ceas_erori_pagina.start(ERORI_PAGINA_DUPA_MS, True)
		self._tampon_err = self._randuri(tampon)

	def _curataEroare(self, rand):
		if self._masca_erori is None:
			from Components.HdsAsistentaControl import MascaValoriCitate
			self._masca_erori = MascaValoriCitate()
		return curata_rand(self._masca_erori.aplica(rand))

	def _cadruDinPagina(self, request):
		"""Keep neither page text nor arbitrary labels from a web message."""
		w, h, q = request.get("w"), request.get("h"), request.get("q")
		if self.mod != MOD_APLICATIE or self.aplicatie.get("id") not in (None, "youtube") or not all(
				type(x) is int and 0 < x <= 16384 for x in (w, h)):
			self._cadru_youtube = None
			return
		if not self._cadru_youtube:
			from urllib.parse import urlsplit
			page = urlsplit(self.adresa)
			if (page.scheme != "https" or page.hostname not in ("www.youtube.com", "youtube.com")
					or page.path.rstrip("/") != "/tv" or page.username is not None or page.port not in (None, 443)):
				return
			self._film_youtube += 1
		if q not in ("auto", "tiny", "small", "medium", "large", "hd720", "hd1080", "hd1440",
				"hd2160", "hd2880", "highres"):
			q = "?"
		self._cadru_youtube = (time.monotonic(), (w, h, q))

	def _randuri(self, tampon):
		if isinstance(tampon, bytes):
			tampon = tampon.decode("utf-8", "replace")
		*gata, rest = tampon.split("\n")
		for rand in gata:
			rand = rand.rstrip("\r")
			if rand.startswith(PREFIX):
				try:
					self._rand(rand[len(PREFIX):])
				except Exception as e:
					_jurnal("rand netratat (%s)" % e.__class__.__name__)
		return rest[-65536:]

	def _rand(self, rand):
		if self.stare in (PORNIRE, INCARCARE, ARATAT, ASCUNS):
			self._ceas_viu.start(termen_viu_s() * 1000, True)
		cuv = rand.split(" ")
		fel = cuv[0]
		# Even already installed launchers called any crash JIT. We keep the observed fact.
		if fel == "JIT-CADERE" and len(cuv) == 2 and cuv[1] in ("procesor", "gl"):
			rand = "PROCES-WEB-OPRIT 0 " + cuv[1]
			cuv, fel = rand.split(" "), "PROCES-WEB-OPRIT"
		elif fel == "JIT-REZERVA" and len(cuv) == 3 and cuv[1] in ("caderi", "caderi-rapida"):
			rand = "PROCES-WEB-CADERI %s %s" % ("rapida" if cuv[1] == "caderi-rapida" else "baza", cuv[2])
			cuv, fel = rand.split(" "), "PROCES-WEB-CADERI"
		if fel == "ACCES-SITE":
			if len(cuv) == 4 and cuv[1].isdigit() and 100 <= int(cuv[1]) <= 599 and \
					cuv[2] in ("site", "cloudflare", "bitninja") and cuv[3] in ("0", "1"):
				self.acces_site = {"http": int(cuv[1]), "serviciu": cuv[2], "verificare": cuv[3] == "1"}
				_jurnal("acces site: HTTP %s, %s, verificare=%s" % tuple(cuv[1:]))
			return
		if fel == "ASISTENTA" and len(cuv) == 3 and cuv[1].isdigit():
			identificator = cuv[1]
			adresa = din_b64(cuv[2])

			def verificat(blocat):
				self._scrie("asistenta %s %d" % (identificator, 0 if blocat else 1))
				if blocat:
					self._anuntaPaza()

			self._pazaAdresa(adresa, verificat, verifica_chiar_oprita=True)
			return  # address does not enter the state history either
		if fel not in ("VIU", "TIMP", "INDICATOR-LA") and not rand.startswith("HBBTV tradu "):
			self._stari.append(stare_scurta(rand))      # translation requests do not fill the state history
		if fel == "VIU":
			return
		if fel == "PROCES-WEB-OPRIT" and len(cuv) == 3 and cuv[1].isdigit() and cuv[2] in ("procesor", "gl"):
			# web-process-terminated does not expose the WPE process signal. Browser code 3 does not replace it.
			_jurnal("procesul web oprit: motiv=%s, desen=%s, semnal=necunoscut" % (cuv[1], cuv[2]))
			return
		if fel == "PORNIT":
			self._ceas_pornire.stop()
			if self.stare == PORNIRE:
				self.stare = INCARCARE
				self._ceas_incarcare.start(TERMEN_INCARCARE_S * 1000, True)
				_jurnal("porneste in %.1f s" % (time.time() - (self._pornit_la or time.time())))
				self.a.laPas("incarcare", -1)
			return
		if fel == "DESEN":
			self.desen = " ".join(cuv[1:])[:40]
			_jurnal("desen: %s" % self.desen)
			return
		if fel == "REZERVA":
			self.rezerva = " ".join(cuv[1:])[:60]
			_jurnal("rezerva: %s" % self.rezerva)
			if "proces-web-cazut" in cuv or "fara-cadre" in cuv:
				_gl_cazut[0] = True
				# before the first page (or without any frame): GL does not work on this board, remembered on disk
				if ("fara-cadre" in cuv or not self._prima_venita) and self.program() == CALE_LANSATOR:
					noteaza_gl_cazut()
			return
		if fel == "REPORNIRE":
			_jurnal("repornire pe procesor")
			return
		if fel == "CAPABILITATI":
			self._capabilitati.update(cuv[1:])
			if "inapoi-pas" in cuv and self.mod != MOD_HBBTV:
				from Components.HdsAplicatii import exitInapoi
				self._scrie("exit-inapoi %d" % bool(exitInapoi()))
			return
		if fel in ("COMPUNERE", "MARGINI", "PRIORITATE"):
			# 0.7.4: composition on the graphics board (texturemapper), page margins, lower priority on the processor
			_jurnal("%s: %s" % (fel.lower(), " ".join(cuv[1:3])[:30]))
			return
		if fel == "PAN":
			# NOV0212A (0.8.0): "PAN gives <reason>" at startup and "PAN ready <requests> <errors>" at exit (or "PAN stopped
			# N"), only on the screen driver that shows the page only after FBIOPAN_DISPLAY (Novaler Multibox)
			_jurnal("pan: %s" % " ".join(cuv[1:4])[:40])
			return
		if fel == "PROGRES" and len(cuv) > 1 and cuv[1].isdigit():
			p = int(cuv[1])
			if self.stare == INCARCARE:
				if p > self.progres:
					self._ceas_incarcare.start(TERMEN_INCARCARE_S * 1000, True)   # the timer runs from the last step before
				self.a.laPas("incarcare", p)
			self.progres = p
			return
		if fel in ("PRIMUL-CADRU", "PRIMA-PAGINA-DEVREME") and len(cuv) > 2:
			# hds-navigator r12: first frame after page engagement / page shown before loading finishes
			self._cadru_spus = True
			_jurnal("%s dupa %s ms, progres %s%%" % ("primul cadru" if fel == "PRIMUL-CADRU" else "prima pagina devreme",
				cuv[1][:8], cuv[2][:4]))
			return
		if fel == "PRIMA-PAGINA":
			self._primaPagina()
			return
		if fel == "INCARCARE":
			self._cadru_youtube = None
			if self._video_pagina is not None:
				self._video_pagina.close()
			self.acces_site = None
			if self.stare in (ARATAT, ASCUNS):
				f = getattr(self.a, "laIncarcare", None)
				if f is not None:
					f()
			return
		if fel == "EROARE-INCARCARE":
			self.eroare_incarcare = cuv[1] if len(cuv) > 1 else "alta"
			_jurnal("pagina nu s-a incarcat (%s)" % self.eroare_incarcare)
			if self.stare == INCARCARE and self.mod in (MOD_CAM, MOD_HBBTV):
				self._motiv = self.eroare_incarcare if self.eroare_incarcare in TEXTE_EROARE else "alta"
				self.opreste()
			elif self.mod == MOD_HBBTV and self.stare in (ARATAT, ASCUNS):
				# an application started from another (createApplication) did not load
				self.a.laHbbtv("eroare-incarcare", [self.eroare_incarcare])
			return
		if fel == "RESURSA-EROARE" and len(cuv) == 5:
			if cuv[1] in ("http", "dns", "retea", "politica", "alta") and cuv[2].isdigit():
				# The native process sends no URL, path, query or server error text.
				_jurnal("resursa HbbTV refuzata: %s cod=%s gazda=%s tip=%s" % tuple(cuv[1:5]))
			return
		if fel == "HBBTV" and len(cuv) > 1:
			if cuv[1] == "strat":
				self.strat_hbbtv = len(cuv) > 2 and cuv[2] == "1"
				_jurnal("stratul HbbTV: %s" % ("da" if self.strat_hbbtv else "lipseste"))
			if self.mod == MOD_HBBTV:
				self.a.laHbbtv(cuv[1][:20], cuv[2:10])
			return
		if fel == "EROARE" and len(cuv) > 1 and cuv[1] == "certificat":
			_jurnal("certificatul nu a fost primit")
			if self.stare == INCARCARE and self.mod == MOD_CAM:
				self._motiv = "certificat"
				self.opreste()
			return
		if fel == "VOLUM":
			self._volum_stiut = True
			self._volum_trimis = False
			return
		if fel == "EROARE" and len(cuv) > 1 and cuv[1] == "comanda" and self._volum_trimis:
			# old browser (or other engine) does not know "volume": it is no longer sent until closing
			self._volum_stiut = False
			self._volum_trimis = False
			_jurnal("bara de volum: navigatorul nu o stie")
			return
		if fel == "EROARE":
			self._motiv = "memorie-pagina" if len(cuv) > 1 and cuv[1] == "memorie" else self._motiv
			_jurnal("eroare: %s" % " ".join(cuv[1:3]))
			return
		if fel == "REPAUS":
			self._repaus = len(cuv) == 2 and cuv[1] == "1"
			self._cadru_youtube = None
			return
		if fel == "ARATAT":
			return
		if fel == "ASCUNS":
			self._ceas_ascuns.stop()
			self._dupaAscundere()
			return
		if fel == "CAMP" and len(cuv) > 1:
			self.camp = cuv[1][:16]
			return
		if fel == "INDICATOR" and len(cuv) > 1:
			self.cu_indicator = cuv[1] == "1"
			if not self.cu_indicator:
				self._mouse_indicator = False
				self._ceas_mouse.stop()
			return
		if fel == "INDICATOR-LA":
			return
		if fel == "CHENAR":
			_jurnal("chenar: %s" % " ".join(cuv[1:6])[:60])
			return
		if fel == "TIMP" and len(cuv) > 2 and cuv[2].isdigit():
			lista = self.timpi.setdefault(cuv[1][:20], [])
			if len(lista) < 5000:
				lista.append(int(cuv[2]))
			return
		if fel == "TIMP":
			if cuv[1:] == ["tasta-fara-cadru"]:
				lista = self.timpi.setdefault("tasta-fara-cadru", [])
				if len(lista) < 5000:
					lista.append(0)
			return
		if fel == "MARIRE-LA-COPIERE":
			_jurnal("MARIRE-LA-COPIERE %s" % " ".join(cuv[1:3])[:30])
			return
		if fel == "MARIRE" and len(cuv) > 1 and cuv[1].isdigit():
			self.marire = int(cuv[1])
			return
		if fel == "BLOCAT":
			_jurnal("adresa spre alta gazda oprita")
			return
		if fel == "AVERTISMENT":
			# e.g., "grab 16": remote control could not be grabbed (EVIOCGRAB), keys do not reach the page
			_jurnal("avertisment: %s" % " ".join(cuv[1:3])[:60])
			return
		if fel == "SCRIS":
			_jurnal("TEXT: niciun camp de scris pe ecran")
			return
		if fel == "TASTA" and len(cuv) > 1 and cuv[1] in TASTE_VOLUM:
			self.m.volum(cuv[1])
			return
		if fel == "TASTA" and len(cuv) > 1:
			if cuv[1] in ("iesire", "inchide"):
				_jurnal("cerere iesire: tasta %s" % cuv[1])
			self._cere(cuv[1], {})
			return
		if fel == "IESIRE":
			for sursa in ("comanda-stdin", "stdin-inchis", "semnal", "timp", "proces-web", "memorie"):
				if "sursa=" + sursa in cuv[1:]:
					_jurnal("iesire proces: %s" % sursa)
					break
			return
		if fel == "CERERE" and len(cuv) > 1:
			self._cerere(cuv[1], cuv[2:])
			return
		if fel == "FAVORIT":
			self.a.laFavorit(din_b64(cuv[1] if len(cuv) > 1 else ""), din_b64(cuv[2] if len(cuv) > 2 else ""))
			return

	def _masuraYouTube(self, data):
		"""Accept only bounded measurements, never page text or media URLs."""
		if (self.mod != MOD_APLICATIE or self._mostre_youtube >= 24 or not _paginaYouTube(self)
				or not isinstance(data, str) or len(data) > 200):
			return
		level = r"(?:hd(?:720|1080|1440|2160|2880|4320)|highres|large|medium|small|tiny|auto|unknown|-)"
		if not (re.fullmatch(r"video=[0-9]{1,5}x[0-9]{1,5} ui=[0-9]{1,5}x[0-9]{1,5} screen=[0-9]{1,5}x[0-9]{1,5}"
				+ r" t=[0-9]{1,9} quality=" + level
				+ r" levels=" + level + r"(?:," + level + r"){0,11}", data)
				or re.fullmatch(r"vp9 (?:1080|2160) mse=[01?] supported=[01?] smooth=[01?] power=[01?]", data)):
			return
		self._mostre_youtube += 1
		board = self._filmTinut()
		size = "-"
		if board:
			try:
				axes = []
				for name in ("xres", "yres"):
					with open("/proc/stb/vmpeg/0/" + name) as f:
						axes.append(int(f.read(16).strip(), 16))
				size = "%dx%d" % tuple(axes)
			except (OSError, ValueError):
				pass
		_jurnal("YouTube %s decodor=%d vmpeg=%s" % (data, board, size))

	def _cerere(self, fel, arg):
		if fel == "tastatura":
			_jurnal("cerere tastatura (%s)" % (arg[0] if arg else "text")[:16])
			self._cere("tastatura", {"fel": arg[0] if arg else "text", "valoare": din_b64(arg[1] if len(arg) > 1 else "")})
		elif fel == "adresa":
			self._cere("adresa", {"adresa": din_b64(arg[0] if arg else "")})
		elif fel == "video-pagina" and len(arg) == 2 and arg[0].isdigit():
			try:
				request = json.loads(din_b64(arg[1]))
				if not isinstance(request, dict) or request.get("action") == "youtube-stats":
					self._scrie("video-releu %s %s" % (arg[0], jsonB64({})))
					if isinstance(request, dict):
						self._masuraYouTube(request.get("data"))
					return
				if request.get("action") == "youtube-frame":
					self._cadruDinPagina(request)
					self._scrie("video-releu %s %s" % (arg[0], jsonB64({})))
					return
				if self._video_pagina is None:
					from Components.HdsWebVideoRelay import BrowserRelay
					from twisted.internet import reactor
					self._video_pagina = BrowserRelay(reactor.callFromThread)
				def answer(data):
					if data.get('url') and data.get('height') == 576:
						data['message'] = _('Memoria disponibilă este redusă. Redarea prin procesor a fost aleasă automat la %dp.') % 576
					self._scrie("video-releu %s %s" % (arg[0], jsonB64(data)))
				action = request.get('action')
				if action == 'prepare':
					self._video_pagina.prepare(request.get('url'), answer)
				elif action == 'status':
					data = self._video_pagina.status()
					if data.get('code'):
						text = _('Imaginea acestui canal este prea mare pentru memoria receptorului și nu poate fi decodată de procesor.') if data.get('memory') else _('Decodarea imaginii prin procesor s-a oprit pe acest canal.')
						data['message'] = text
					answer(data)
				elif action == 'close':
					self._video_pagina.close()
					answer({})
				else:
					answer({})
			except (ValueError, TypeError, ImportError):
				self._scrie("video-releu %s %s" % (arg[0], jsonB64({})))
		elif fel == "video":
			url = din_b64(arg[0] if arg else "")
			if isinstance(url, str) and len(url) <= 16384 and url.startswith(("https://", "http://")) and not any(c in url for c in "\r\n"):
				self._cere("video", {"adresa": url})
		elif fel == "autentificare":
			self._cere("autentificare", {"gazda": din_b64(arg[0] if arg else ""), "din_nou": len(arg) > 1 and arg[1] == "1"})
		elif fel == "dialog":
			self._cere("dialog", {"fel": arg[0] if arg else "alerta", "mesaj": din_b64(arg[1] if len(arg) > 1 else ""),
				"implicit": din_b64(arg[2] if len(arg) > 2 else "")})
		elif fel == "alegere":
			try:
				date = json.loads(din_b64(arg[0] if arg else ""))
				optiuni = [(str(o[0]), bool(o[1]), bool(o[2])) for o in date.get("optiuni", [])]
				ales = int(date.get("ales", -1))
			except (ValueError, TypeError, IndexError, AttributeError):
				optiuni, ales = [], -1
			self._cere("alegere", {"optiuni": optiuni, "ales": ales})

	# ------------------------------------------------------------ screen and remote control

	def _primaPagina(self):
		self._prima_venita = True
		self._ceas_incarcare.stop()
		if self.stare == INCARCARE and self.mod == MOD_HBBTV and self.strat_hbbtv:
			# HbbTV application starts hidden: the screen takes it only at Application.show() (listener calls resume())
			self.stare = ASCUNS
			_jurnal("prima pagina dupa %.1f s (ascunsa)" % (time.time() - (self._pornit_la or time.time())))
			self.a.laPrimaPaginaAscunsa()
			return
		if self.stare == INCARCARE:
			if not self.a.poateArata():
				_jurnal("ecranul nu e liber; navigatorul se opreste")
				self.opreste()
				return
			self._blocheaza()
			self.stare = ARATAT
			self._scrie("arata")
			self._legaTaste(True)
			self._aratat_anuntat = True
			self.a.laAratat()
			_jurnal("prima pagina dupa %.1f s" % (time.time() - (self._pornit_la or time.time())))
		elif self.stare == ARATAT:
			# launcher restarted itself on the processor (--hidden again): the screen is still its own
			self._scrie("arata")

	def _tastePrinInterfata(self):
		"""RBX2212A: on an Android box the browser does not take the remote for itself, as the TV applications do not: every key passes through
		_tastaEnigma, so the house key and Back held close the page also when the browser does not answer any more."""
		f = getattr(self.m, "taste_prin_interfata", None)
		return bool(f is not None and f())

	def _blocheaza(self):
		rc = self.m.rc()
		fb = self.m.fb()
		if fb is None:
			return  # emulator (SDL): no locks, keys pass through the link
		if rc is not None and not self._rc_blocat and self.mod not in (MOD_HBBTV, MOD_APLICATIE) and not self._tastePrinInterfata():
			rc.lock()
			self._rc_blocat = True
		if not self._fb_blocat:
			fb.lock()
			self._fb_blocat = True
			if not self._cadru_aratat and self.mod != MOD_HBBTV:
				self._ceas_cadru.start(TERMEN_CADRU_S * 1000, True)
		self._osdPlin(True)

	def _osdPlin(self, da):
		"""0.7.8 (CRM, 1304 forum): with screen margins set (Interface and aspect > Screen margins) the graphic
		layer is shrunk in the driver (/proc/stb/fb/dst_*), and the channel, which runs underneath the navigator, was
		visible on the edges around the page and applications; in HbbTV the movie window (calculated full-screen) no longer
		matched the hole in the page. As long as the navigator holds the screen, the layer is full-screen; at any return
		(a enigma2 window over the navigator, EXIT, shutdown, crash: _unlock) user margins are restored, before enigma2
		redraws. Without margins (factory default) nothing is written, as before."""
		if da == self._osd_plin:
			return
		if da and not any(self._marginiOm().values()):
			return
		scris = getattr(self.m, "osd_pe_tot_ecranul", lambda da: False)(da)
		self._osd_plin = bool(da and scris)
		_jurnal("stratul grafic %s" % ("pe tot ecranul" if self._osd_plin else "in marginile ecranului"))

	def _marginiOm(self):
		"""Screen margins chosen by the user ({} without framebuffer type screen, as in emulator, or without them in environment)."""
		citeste = getattr(self.m, "margini_ecran", None)
		if citeste is None or self.m.fb() is None:
			return {}
		return citeste() or {}

	def _termenCadru(self):
		"""The program has had the screen for a while: has it drawn anything? Only a screen that counts the pictures can tell
		(fbClass.hdsCadre, -1 on the others: there the first frame said by the browser counts)."""
		if self.stare != ARATAT or self._cadru_aratat:
			return
		cadre = getattr(self.m.fb(), "hdsCadre", lambda: -1)()
		if cadre > 0 or (cadre < 0 and (self._cadru_spus or self.program() != CALE_LANSATOR)):
			self._cadru_aratat = True
			return
		_jurnal("nicio imagine in %d s" % TERMEN_CADRU_S)
		self._motiv = "fara-imagine"
		self.opreste()

	def inchideSigur(self):
		"""Back (or EXIT, or the house key) held: the screen and the remote are ours again at once, then the program is stopped, by force if
		it does not answer."""
		if self.stare not in (ARATAT, ASCUNS, INCARCARE):
			return
		_jurnal("tasta de iesire tinuta: inchid")
		self.a.laInchidereSigura()
		self._legaTaste(False)
		self.stare = ASCUNS
		self._scrie("ascunde")
		self._deblocheaza()
		self.opreste()
		if self.stare == OPRIRE and not self._astept_film:
			# whoever holds the key does not wait the usual 5 s: a page still loading keeps its processes alive a while after the browser
			self._treapta = 2
			self._ceas_oprire.start(700, True)

	def _deblocheaza(self):
		self._ceas_cadru.stop()
		if self._rc_blocat:
			rc = self.m.rc()
			if rc is not None:
				rc.unlock()
			self._rc_blocat = False
		self._osdPlin(False)
		if self._fb_blocat:
			fb = self.m.fb()
			if fb is not None:
				fb.unlock()
			self._fb_blocat = False
			self.a.laEcranInapoi()

	def _legaTaste(self, da):
		if da == self._taste_legate or self.mod == MOD_HBBTV:
			return  # in HbbTV mode, keys are shared by the listener (Components/HdsHbbtvPornire.py)
		try:
			h = self.m.harta_taste()
			if da:
				h.bindAction("", PRIORITATE_TASTE, self._tastaEnigma)
			else:
				h.unbindAction("", self._tastaEnigma)
			self._taste_legate = da
		except Exception as e:
			_jurnal("legarea tastelor: %s" % e)

	def _ascultaVolum(self, da):
		"""VLY0: as long as the process lives, the new volume reaches the navigator (laVolum); not in HbbTV mode (launcher layer
		is not drawn there)."""
		if self.mod == MOD_HBBTV:
			return
		f = getattr(self.m, "asculta_volum", None)
		if f is not None:
			f(self.laVolum, da)

	def laVolum(self, nivel, mut, ms):
		"""VLY0: after VOL+/VOL-/MUTE while navigator has the screen (SHOWN state, lock on fb0 hides enigma2 volume
		window), navigator draws the bar itself: "volume <0-100> <0|1> <ms>"."""
		if self.stare != ARATAT or self._volum_stiut is False:
			return
		try:
			nivel = max(0, min(100, int(nivel)))
			ms = int(ms)
		except (TypeError, ValueError):
			return
		self._volum_trimis = self._volum_stiut is None
		self._scrie("volum %d %d %d" % (nivel, 1 if mut else 0, ms))

	def _tastaEnigma(self, cod, flag):
		"""Any key reaching enigma2 while the navigator is on screen goes to the navigator (not to the screens underneath it)."""
		if self.stare != ARATAT:
			return 0
		if cod in TASTE_IESIRE:
			if flag == 0:
				self._ceas_tinere.start(TINERE_IESIRE_MS, True)
			elif flag == 1:
				self._ceas_tinere.stop()
			if cod == 172:          # the house key closes the page, or the application, at a short press too
				if flag == 1:
					self._cere("iesire", {})
				return 1
		if self._mouse_indicator and cod in _SAGETI and flag == 0:
			self._mouseOpreste()      # remote control arrows work on selection again, not on mouse arrow
		if cod in (174, 158, 405, 412):
			# This runs from the C key callback, where an uncaught error stops enigma2. The folder of this plugin copied by hand
			# from another version may ask for a function the installed image does not have: then the factory choice counts.
			try:
				from Components.HdsAplicatii import exitInapoi
				inapoi = exitInapoi()
			except ImportError as e:
				_jurnal("EXIT: %s" % e)
				inapoi = True
			if cod == 174 and not inapoi:
				if flag == 0:
					self._cere("iesire", {})
				return 1
			# Same press/release pair for EXIT and Back, at each step. TV
			# application receives Escape; regular page uses WPE history.
			cod = 158
			if flag not in (0, 1):
				return 1
		if self.mod == MOD_APLICATIE:
			if cod == 401 and self.aplicatie.get("taste") == "tv":
				try:
					from Components.HdsAplicatii import indicatorTv
					cu_indicator = indicatorTv()
				except ImportError as e:
					_jurnal("indicator: %s" % e)
					cu_indicator = False
				if cu_indicator and self.program() == CALE_LANSATOR:
					if flag == 0:
						self.indicator()
					return 1
			fel, cod_nou = tastaAplicatie(self.aplicatie.get("taste"), cod)
			if fel == "enigma2":
				return 0      # volume and muted sound remain at enigma2
			if fel == "oprita":
				return 1
			cod = cod_nou
		valoare = _VALOARE_TASTA.get(flag)
		if valoare is not None:
			self.tasta(cod, valoare)
		return 1

	def _cere(self, fel, date):
		if self.mod == MOD_HBBTV:
			self._refuzaHbbtv(fel)
			return
		if self.stare == ARATAT:
			self.ascunde(lambda: self.a.laCerere(fel, date))
		elif self.stare == INCARCARE and fel in FERESTRE_PAGINA:
			# page requests something before the first page (e.g., CAM interface password): browser is still hidden
			# and without locks, so the window opens directly; after it, resume() gives it the screen
			self._ceas_incarcare.stop()
			self.stare = ASCUNS
			self.a.laCerere(fel, date)
		elif self.stare == ASCUNS:
			if fel == self._asteptat:
				self._asteptat = None
				self.a.laCerere(fel, date)
			elif fel in FERESTRE_PAGINA:
				# a window requested by the page while another is open: comes after it, not over it
				self._coada.append((fel, date))
			else:
				_jurnal("cererea %s nu se deschide: e deschisa alta fereastra" % fel[:16])
		else:
			_jurnal("cererea %s nu se deschide in starea %s" % (fel[:16], self.stare))

	def _refuzaHbbtv(self, fel):
		"""HbbTV mode: no enigma2 window over the application. alert/confirm/prompt close as refused, list of a
		<select> without choice, authentication is canceled; the rest (keyboard, menu) is not requested in this mode."""
		_jurnal("modul HbbTV: fereastra %s refuzata" % fel)
		if fel == "dialog":
			self._scrie("dialog 0")
		elif fel == "alegere":
			self._scrie("alegere -1")
		elif fel == "autentificare":
			self._scrie("autentificare-anulata")

	def ascunde(self, apoi=None):
		"""Enigma2 takes the screen back (for a window over the navigator); `apoi` after it has it."""
		if self.stare != ARATAT:
			if apoi is not None and self.stare == ASCUNS:
				apoi()
			return
		self.stare = ASCUNS
		self._legaTaste(False)
		self._dupa_ascuns = apoi
		self._scrie("ascunde")
		self._ceas_ascuns.start(TERMEN_ASCUNS_MS, True)

	def _termenAscuns(self):
		_jurnal("ASCUNS nu a venit la timp")
		self._dupaAscundere()

	def _dupaAscundere(self):
		apoi, self._dupa_ascuns = self._dupa_ascuns, None
		if self.stare != ASCUNS:
			return
		self._deblocheaza()
		if apoi is not None:
			apoi()

	def continuaIncarcarea(self):
		"""After a page request that came before the first page, which was answered without any window on the screen
		(entering the CAM interface with data from the receiver): the browser remains hidden, without
		locks, and waits for the first page, with the loading timer started again; the progress screen remains. In any other
		state (page was already on screen, another window waiting in line), like resume()."""
		if self.stare == ASCUNS and not self._aratat_anuntat and not self._coada and self.mod == MOD_CAM:
			self.stare = INCARCARE
			self._ceas_incarcare.start(TERMEN_INCARCARE_S * 1000, True)
			return
		self.reia()

	def reia(self):
		"""Navigator receives the screen and remote control again (after enigma2 window); if the page requested another window
		in the meantime, it comes first."""
		if self.stare != ASCUNS:
			return
		if self._coada:
			fel, date = self._coada.pop(0)
			self.a.laCerere(fel, date)
			return
		self._blocheaza()
		self.stare = ARATAT
		self._scrie("arata")
		self._legaTaste(True)
		if not self._aratat_anuntat:
			self._aratat_anuntat = True
			self.a.laAratat()

	# ------------------------------------------------------------ termene

	def _termenPornire(self):
		if self.stare == PORNIRE:
			_jurnal("termenul de pornire a trecut")
			self._motiv = "termen-pornire"
			self.opreste()

	def _termenIncarcare(self):
		if self.stare == INCARCARE:
			_jurnal("termenul de incarcare a trecut")
			self._motiv = self.eroare_incarcare if self.eroare_incarcare in TEXTE_EROARE else "termen-incarcare"
			self.opreste()

	def _termenViu(self):
		if self.stare in (PORNIRE, INCARCARE, ARATAT, ASCUNS):
			_jurnal("fara semn de viata %d s" % termen_viu_s())
			self._motiv = "blocat"
			if self._filmTinut():
				# NAV11: even a blocked navigator is not killed on the spot with the movie on the decoder: staged shutdown, waiting
				# for release (OPRIRE_FILM_S), then SIGTERM and SIGKILL
				self.opreste()
				return
			self._omoara()

	def _pornestePazaMemorie(self):
		if pePC():
			return
		self._oprestePazaMemorie()
		if self.program() != CALE_LANSATOR or not self._pid or not self._limita_memorie_mb:
			return
		try:
			from .memorie import Paza
			paza = Paza(self._pid, self._limita_memorie_mb)
			if paza.porneste():
				self._paza_memorie = paza
				self._ceas_memorie.start(1000, False)
		except Exception as e:
			_jurnal("paza memoriei paginii: %s" % type(e).__name__)

	def _oprestePazaMemorie(self):
		self._ceas_memorie.stop()
		paza, self._paza_memorie = self._paza_memorie, None
		if paza is not None:
			paza.opreste()

	def _verificaMemorie(self):
		paza = self._paza_memorie
		if self.stare in (OPRIT, OPRIRE) or paza is None or paza.depasire is None:
			return
		pid, kib, limita = paza.depasire
		_jurnal("pagina depaseste memoria: pid=%d rss+swap=%d KiB limita=%d KiB (3 citiri)" % (pid, kib, limita))
		self._motiv = "memorie-pagina"
		self.opreste()

	# ------------------------------------------------------------ stop

	def opreste(self):
		"""Shutdown requested by us: "exit", then SIGTERM, then SIGKILL on the group."""
		self._oprestePazaMemorie()
		self._paza_pornire = False
		for ceas in self._paze:
			ceas.stop()
		self._paze.clear()
		if self.stare in (OPRIT, OPRIRE):
			return
		from sys import _getframe
		apelant = _getframe(1)
		_jurnal("cerere iesire: imagine %s:%d %s" % (os.path.basename(apelant.f_code.co_filename),
			apelant.f_lineno or 0, apelant.f_code.co_name))
		del apelant
		if self._motiv is None:
			self._oprit_de_noi = True
		self._legaTaste(False)
		self._ceas_tinere.stop()
		self._ceas_cadru.stop()
		self._ceas_pornire.stop()
		self._ceas_incarcare.stop()
		self._ceas_ascuns.stop()
		self.stare = OPRIRE
		if self.mod == MOD_HBBTV:
			# layer cleared on the spot ("hide" clears what the browser drew), not just after WebKit shutdown: channel
			# image, put before on the whole screen by listener (HdsHbbtvPornire.close), is seen immediately
			self._scrie_mereu("ascunde")
		self._treapta = 1
		self._astept_film = False
		self._iesire_dupa_film = False
		if self._filmTinut():
			# NAV11: page movie is on the board decoder: no signal until it returns it (decodorEliberat)
			self._astept_film = True
			f = getattr(self.a, "laDecodorOpreste", None)
			if f is not None:
				try:
					self._iesire_dupa_film = bool(f())
				except Exception as e:
					_jurnal("cererea opririi filmului: %s" % e)
			if not self._iesire_dupa_film:
				self._scrie_mereu("iesire")
			_jurnal("filmul tine decodorul: astept sa-l elibereze (cel mult %d s)" % OPRIRE_FILM_S)
			self._ceas_oprire.start(OPRIRE_FILM_S * 1000, True)
			return
		self._scrie_mereu("iesire")
		self._ceas_oprire.start(OPRIRE_SIGTERM_S * 1000, True)

	def _filmTinut(self):
		"""NAV11: listener.laDecodorTinut() (optional; HbbTV and cam interface don't have it) -> bool."""
		f = getattr(self.a, "laDecodorTinut", None)
		if f is None:
			return False
		try:
			return bool(f())
		except Exception as e:
			_jurnal("decodorul tinut: %s" % e)
			return False

	def decodorEliberat(self):
		"""NAV11: screen announces that the movie has returned the decoder (laDecodorGata). If shutdown was waiting for it, from
		here the usual stages (3 s until SIGTERM): the process usually exits on its own, and a signal no longer hits the board."""
		self._cadru_youtube = None
		if self.stare != OPRIRE or not self._astept_film:
			return
		self._astept_film = False
		if self._iesire_dupa_film:
			self._iesire_dupa_film = False
			self._scrie_mereu("iesire")
		_jurnal("decodorul eliberat de film; iesirea continua")
		self._ceas_oprire.start(OPRIRE_SIGTERM_S * 1000, True)

	def opresteAcum(self):
		"""Immediate shutdown (SIGKILL on group, no waiting): HbbTV application started automatically and unseen, when someone
		else wants the spot (yields). laOprit comes before the function returns."""
		if self.stare == OPRIT:
			return
		if self._motiv is None:
			self._oprit_de_noi = True
		if self._c is not None:
			self._omoara()
		else:
			self._inchis(-9)

	def _scrie_mereu(self, rand):
		if self._c is not None:
			try:
				self._c.write(rand + "\n")
			except Exception:
				pass

	def _treaptaOprire(self):
		if self.stare != OPRIRE:
			return
		if self._iesire_dupa_film:
			self._iesire_dupa_film = False
			self._scrie_mereu("iesire")
			_jurnal("oprirea filmului fara confirmare; cer iesirea navigatorului inaintea semnalelor")
			self._ceas_oprire.start(OPRIRE_FILM_S * 1000, True)
			return
		if self._treapta == 1 and self._pid:
			self._astept_film = False
			film = self._filmTinut()
			if film:
				_jurnal("nu a iesit si filmul tine inca decodorul dupa %d s; SIGTERM, SIGKILL abia peste %d s" %
					(OPRIRE_FILM_S, OPRIRE_SIGKILL_FILM_S))
			else:
				_jurnal("nu a iesit la comanda; SIGTERM")
			self.m.semnal(self._pid, signal.SIGTERM)
			self._treapta = 2
			self._ceas_oprire.start((OPRIRE_SIGKILL_FILM_S if film else OPRIRE_SIGKILL_S) * 1000, True)
		else:
			self._omoara()

	def _omoara(self):
		"""SIGKILL on the whole group (eConsoleAppContainer.kill); after kill() appClosed no longer comes, so the end is
		done here."""
		if self._c is None:
			return
		# NAV11: SIGKILL with movie on decoder (web process no longer does VIDEO_STOP): screen starts the channel only
		# after releasing the devices (fortat_cu_film, read in laOprit)
		self._astept_film = False
		self.fortat_cu_film = self._filmTinut()
		_jurnal("oprit fortat" + (" cu filmul pe decodor" if self.fortat_cu_film else ""))
		pid = self._pid
		try:
			self._c.kill()
		except Exception:
			pass
		if pid:
			self.m.culege(pid)
		self._inchis(-9)

	def _desprinde(self):
		if self._video_pagina is not None:
			self._video_pagina.close()
		c = self._c
		if c is None:
			return
		for lista, f in ((c.stdoutAvail, self._date), (c.stderrAvail, self._dateErr), (c.appClosed, self._inchis)):
			try:
				lista.remove(f)
			except ValueError:
				pass

	def _inchis(self, cod):
		if self.stare == OPRIT:
			return
		self._oprestePazaMemorie()
		for ceas in self._paze:
			ceas.stop()
		self._paze.clear()
		for t in (self._ceas_pornire, self._ceas_incarcare, self._ceas_viu, self._ceas_ascuns, self._ceas_oprire,
				self._ceas_erori_pagina, self._ceas_mouse):
			t.stop()
		self._mouse_indicator = False
		self._legaTaste(False)
		self._ascultaVolum(False)
		self._desprinde()
		self._c = None
		self.stare = OPRIT
		if _activ[0] is self:
			_activ[0] = None
		self._deblocheaza()
		motiv = None if self._oprit_de_noi and self._motiv is None else (self._motiv or "cazut")
		semnal = -cod if isinstance(cod, int) and cod < 0 else (cod - 128 if isinstance(cod, int) and 128 < cod < 193 else None)
		diagnostic = ", semnal_navigator=%d" % semnal if semnal is not None else ""
		_jurnal("s-a terminat (cod %s%s%s)" % (cod, ", " + motiv if motiv else "", diagnostic))
		_jurnal(rezumatTimpi(self.timpi, self.desen))
		if motiv is not None:
			self._scrieJurnalErori(cod, motiv)
		else:
			# normal shutdown (EXIT, other application, zap): page errors left unwritten
			self._scrieEroriPagina(cod=cod)
		self.a.laOprit(motiv)

	def _scrieEroriPagina(self, cod=None):
		"""HbbTV mode: page errors received and not yet written, a block in the error log (time, application, state
		or exit code, lines). Called by clock (while application runs) and at normal closing. Does not throw."""
		try:
			self._erori_pagina_programat = False
			if not self._erori_pagina:
				return
			randuri, self._erori_pagina = self._erori_pagina, []
			if cod is None:
				self._blocuri_pagina += 1
			f = getattr(self.m, "jurnal_erori_pagina", None) or getattr(self.m, "jurnal_erori", None)
			if f is None:
				return
			cand = "inchisa cod=%s" % cod if cod is not None else "deschisa stare=%s" % self.stare
			cap = "%s navigator mod=%s erori-pagina aplicatia=%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.mod,
				aplicatie_scurta(self.adresa), cand)
			f("\n".join([cap] + ["  pagina: " + r for r in randuri]) + "\n")
		except Exception as e:
			_jurnal("erorile paginii: %s" % e.__class__.__name__)

	def _scrieJurnalErori(self, cod, motiv):
		"""Shutdown with error: a block in the error log (Mediu.jurnal_erori): time, mode, reason, exit code,
		drawing, how long it lived, free memory, last HDS-NAV states and last lines from error output. Without page
		address. Does not throw."""
		try:
			rest = self._tampon_err.strip()
			if rest:
				self._erori.append(self._curataEroare(rest))
				self._tampon_err = ""
			f = getattr(self.m, "jurnal_erori", None)
			if f is None:
				return
			memorie = getattr(self.m, "memorie_libera_kb", lambda: None)()
			durata = time.time() - self._pornit_la if self._pornit_la else 0.0
			randuri = ["%s navigator mod=%s motiv=%s cod=%s desen=%s rezerva=%s durata=%.1f s memorie_libera=%s kB" % (
				time.strftime("%Y-%m-%d %H:%M:%S"), self.mod, motiv, cod, curata_rand(self.desen or "-", 40),
				curata_rand(self.rezerva or "-", 60), durata, memorie if memorie is not None else "?")]
			randuri += ["  stare: " + s for s in self._stari]
			randuri += ["  erori: " + e for e in self._erori] or ["  erori: (nimic pe iesirea de erori)"]
			self._erori_pagina = []
			f("\n".join(randuri) + "\n")
		except Exception as e:
			_jurnal("jurnalul erorilor: %s" % e.__class__.__name__)

	def stareWeb(self):
		"""For web interface: no addresses and no texts."""
		return {"stare": self.stare, "mod": self.mod, "desen": self.desen, "rezerva": self.rezerva,
			"camp": self.camp, "marire": self.marire, "indicator": self.cu_indicator, "acces_site": self.acces_site}


def textAccesSite(acces):
	if not acces:
		return ""
	code = acces.get("http", 0)
	if acces.get("verificare"):
		return _traducere("Site-ul cere o verificare în pagina deschisă (HTTP %d).") % code
	if code in (403, 429):
		return _traducere("Serverul site-ului refuză sau limitează accesul (HTTP %d). Rezultatul este păstrat pentru Asistență.") % code
	return _traducere("Răspunsul serverului: HTTP %d.") % code
