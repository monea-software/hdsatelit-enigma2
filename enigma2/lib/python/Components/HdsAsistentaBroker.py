# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaBroker.py: running an operation from the Assistance catalog (Components/HdsAsistentaCatalog.py). The request
# has already been verified (signature and argument patterns) by HdsAsistenta.py; here only the requested operation is run and
# the response is returned, filtered and capped.
#
# Every session allows full control. Access data remains masked on the receiver.
# Reads keep only the exceptions of nodes that can hang the driver or kernel.
# Commands use the existing mechanism, with separate arguments and no shell.
# Assistance does not offer flash operations or direct writing to boot partitions.
#
# Each op in the catalog has a function here (TABLE); a test requires the two lists to coincide. The top part
# imports nothing from enigma2: functions that need the receiver (capture, message, decoder memory, settings)
# receive paths and tools via arguments, and the tests on the PC provide their own.

import os
import re
import subprocess
import sys
import threading
import json

from Components.HdsInventarDescriptorilor import Inventar

try:
	_
except NameError:
	from gettext import gettext as _

from Components.HdsAsistentaControl import mascheazaParole, MascaValoriCitate, mascheazaMac
from Components.HdsProcFundal import nodOprit

RASPUNS_MAX = 16 * 1024 * 1024      # Large text also uses existing chunked reading. tail
# of a larger file: slightly below the cap, so the start line and asterisks don't cut the end (_taie)
COADA_MAX = RASPUNS_MAX - 16 * 1024
CAPTURA_MAX = 2 * 1024 * 1024       # a capture (small JPEG from 0.6.15; PNG before) is capped separately
# from control ops: only at level B (user left "Full control" checked)
CONTROL = ("taste", "text", "zap", "reporneste", "setare-scrie", "instaleaza", "dezinstaleaza", "repara-actualizarea",
	"repara-buchetele", "comanda", "scrie", "jurnal-modul")
TERMEN_S = 20                       # while waiting for an external
MAX_RANDURI_JURNAL = 1000000

CALE_JURNALE = "/home/root/logs"
IMAGE_VERSION = "/etc/image-version"
_INVENTAR_FD = Inventar()
_FD_CONTEXT = threading.local()


def _eroareFD(e, operatie=None):
	_INVENTAR_FD.eroare(e, operatie or getattr(_FD_CONTEXT, "operatie", "broker"), _jurnal)


def _cereInventarFD(ctx, op, faza):
	_INVENTAR_FD.cere(op, faza, _mascaTintaFD, _jurnal, ctx.get("stop"))


def _mascaTintaFD(tinta):
	# Adapter for parameter names from symlink, with the same PRL1 policy.
	# In particular, the PIN is not a full config line in an FD target.
	from Components.HdsAsistentaControl import cheieSecreta
	from urllib.parse import unquote
	def parametru(m):
		return m.group(1) + m.group(2) + "=" + ("***" if cheieSecreta(unquote(m.group(2))) else m.group(3))
	tinta = re.sub(r"(^|[/;])([^/=?&;#]+)=([^/?&;#]*)", parametru, tinta)
	# In a query value, / and ? can belong to the secret itself. Encoded
	# delimiters are recognized without decoding or rewriting public data.
	codat = r"%(?:25){0,3}"
	cap = re.compile(r"(?i)(?=([?&]|" + codat + r"3f|" + codat + r"26)((?:(?!" +
		codat + r"3d)[^=&#;?])+)(=|" + codat + r"3d))")
	def nivel(delimitator):
		return (len(delimitator) - 3) // 2 + 1 if delimitator.startswith("%") else 0
	intervale = []
	# Lookahead also sees the query nested in a public redirect= parameter.
	for m in cap.finditer(tinta):
		cheie = m.group(2)
		for i in range(4):
			cheie = unquote(cheie)
		if cheieSecreta(cheie):
			inceput = m.end(3)
			# A %26 in a normal query value is part of the password, not a
			# separator. In a fully encoded URL, the separator has the level
			# of ? and = delimiters, and an & in the password is encoded deeper.
			adancime = min(nivel(m.group(1)), nivel(m.group(3)))
			final = r"[&#]"
			if adancime:
				final += r"|%%(?:25){%d}(?:26|23)" % (adancime - 1)
			capat = re.search(final, tinta[inceput:], flags=re.I)
			intervale.append((inceput, inceput + capat.start() if capat else len(tinta)))
	pozitie, bucati = 0, []
	for inceput, capat in intervale:
		if inceput >= pozitie:
			bucati.extend((tinta[pozitie:inceput], "***"))
		pozitie = max(pozitie, capat)
	bucati.append(tinta[pozitie:])
	tinta = "".join(bucati)
	return mascheaza(tinta)


def _curataProces(p, grup=False):
	"""Only when no reader holds the process streams anymore."""
	try:
		if grup:
			import signal
			_semnalGrup(p.pid, getattr(signal, "SIGKILL", 9))
		if p.poll() is None:
			p.kill()
		p.wait(timeout=5)
	except Exception:
		pass
	finally:
		for nume in ("stdout", "stderr", "stdin"):
			f = getattr(p, nume, None)
			if f is not None:
				try:
					f.close()
				except Exception:
					pass

def _jurnal(text):
	print("[HdsAsistentaBroker] %s" % text)


class Rezultat(object):
	"""Response of an operation: text (filtered) or bytes (capture), plus cod_iesire and a type label."""

	def __init__(self, cod_iesire=0, text=None, octeti=None, tip="text"):
		self.cod_iesire = int(cod_iesire)
		self.text = text
		self.octeti = octeti
		self.tip = tip

	def marime(self):
		if self.octeti is not None:
			return len(self.octeti)
		return len((self.text or "").encode("utf-8", "replace"))


# ---------------------------------------------------------------- filters and ceilings






# A player log can use CR alone. Grep may highlight part of the marker or URL.
_MSP_PLAYER_MARKER = re.compile(r"\bPlayerApp::processStart\b", re.I)
_MSP_PLAYER_ANSI = re.compile(r"\x1b\[[0-9;:]*[mK]")
_MSP_PLAYER_RAND = re.compile(r"(?:^|(?<=\r))[^\r\n]*(?:" + _MSP_PLAYER_MARKER.pattern + r"|\x1b\[)[^\r\n]*", re.I | re.M)
_MSP_PLAYER_JSON = re.compile(r'"(?:[^"\\]|\\.)*"')


def _expresiiPlayer():
	forme, hlsr = [], []
	for nivel in range(4):
		cod = "%" + "25" * nivel
		for slash in ("/", cod + "2f"):
			sep = re.escape(slash)
			colon = r"(?::|" + cod + "3a)" if slash == "/" else re.escape(cod + "3a")
			# %2f is a separator only at the address level; %252f in the password remains in the value.
			stop = r"[\s?#\"'<>|\\]" if slash == "/" else r"[\s\"'<>|\\]"
			capete = sep + "|" + stop
			if slash != "/":
				capete += "|" + cod + r"(?:3f|23|26)"
			segment = r"(?:(?!" + capete + r").)+"
			# Only the public route of the image proxy is excepted; an account on localhost remains secret.
			local = r"(?!(?:127\.0\.0\.1|localhost)(?::|" + cod + r"3a)8897" + sep + "tv" + sep + ")"
			inceput = r"\bhttps?" + colon + sep + sep + local + segment + sep
			prefix = r"(?:(?:live|movie|series|timeshifts?|catchup|hls)" + sep + r")?"
			forme.append(re.compile("(" + inceput + prefix + segment + sep + ")(" + segment + ")", re.I))
			hlsr.append(re.compile("(" + inceput + "hlsr" + sep + ")(" + segment + ")(" + sep + segment + sep + ")(" + segment + ")", re.I))
	return tuple(forme), tuple(hlsr)


_MSP_PLAYER_CONTURI, _MSP_PLAYER_HLSR = _expresiiPlayer()
def _parametriPlayer():
	forme = []
	for cod in ("", "%", "%25", "%2525", "%252525"):
		sep = r"[?&;]" if not cod else cod + r"(?:3f|26|3b)"
		asignare = r"(?:=|%(?:25){0,3}3d)"
		capat = r"[&#;]" if not cod else r"(?:[&#;]|" + cod + r"(?:26|23|3b))"
		cheie = r"(?:(?!" + asignare + "|" + capat + r")[^\s\"'<>])+"
		valoare = r"(?:(?!" + capat + r")[^\s\"'<>])*"
		forme.append(re.compile("(" + sep + ")(" + cheie + ")(" + asignare + ")(" + valoare + ")", re.I))
	return tuple(forme)


_MSP_PLAYER_QUERY = _parametriPlayer()
_MSP_PLAYER_CHEIE = re.compile(r"(?i)^(?:password|passwd|passphrase|pass|pwd|pin[0-9]*|(?:[\w.-]*[_.-])?(?:token|key|secret)|authorization|auth)$")


def _queryPlayer(m):
	from urllib.parse import unquote
	cheie = m.group(2)
	for _nivel in range(4):
		nou = unquote(cheie)
		if nou == cheie:
			break
		cheie = nou
	if _MSP_PLAYER_CHEIE.fullmatch(cheie):
		# Old rules with password= must not swallow a public field after %26.
		asignare = m.group(1)[:-2] + "3d" if m.group(1).startswith("%") and m.group(3) == "=" else m.group(3)
		return m.group(1) + m.group(2) + asignare + "***"
	return m.group()


def _textPlayer(text):
	if "\x1b[" not in text and "playerapp::processstart" not in text.lower():
		return text
	def rand(m):
		linie = m.group()
		if "\x1b[" in linie:
			# Remove terminal formatting only from player lines in the assistance copy.
			linie = _MSP_PLAYER_ANSI.sub("", linie)
			if not (_MSP_PLAYER_MARKER.search(linie) or _MSP_PLAYER_MARKER.search(m.group())):
				return m.group()
		initial = linie
		for forma in _MSP_PLAYER_HLSR:
			linie = forma.sub(lambda p: p.group(1) + "***" + p.group(3) + "***", linie)
		for forma in _MSP_PLAYER_CONTURI:
			linie = forma.sub(lambda p: p.group(1) + "***", linie)
		for forma in _MSP_PLAYER_QUERY:
			linie = forma.sub(_queryPlayer, linie)
		return linie if linie != initial else m.group()
	return _MSP_PLAYER_RAND.sub(rand, text)


def _mascheazaPlayer(text):
	"""Only the copy for support; undoes JSON quoting, not address encoding."""
	def citat(m):
		if "\\" not in m.group():
			return m.group()
		import json
		try:
			valoare = json.loads(m.group())
		except ValueError:
			return m.group()
		nou = _textPlayer(valoare)
		return json.dumps(nou, ensure_ascii=False) if nou != valoare else m.group()
	# The marker can also be written with \u; we try quoted strings before the text gate.
	if "\\" in text:
		text = _MSP_PLAYER_JSON.sub(citat, text)
	return _textPlayer(text)


# OSCam debug logs use username 'value', unlike settings and URL parameters.
# Stop at the closing quote or line end, even if the command output was cut.
_OSCAM_USERNAME = re.compile(r"(?i)(?<![\w.-])(username[ \t]+')(?:[^'\\\r\n]|\\[^\r\n]?)*")


def mascheaza(text, fisier_portal=False):
	"""Output to the team: passwords and settings with tokens, keys or PINs become ***.
	In 0.7.8 and 0.7.9 everything left in clear text (RULE 0); put back in 0.8.0 (Eduard, 24.11.2026 11:39).
	Access module rows, hosts, ports and receiver MACs remain; IPTV portal MACs become 00:1A:79:**:**:**
	(MSM0512A, HdsAsistentaControl.mascheazaMac). Pass here any text
	response of any operation (run). fisier_portal: the text belongs to a portal file (_PORTAL_FILES),
	so all its MACs, except the receiver's, are portal ones."""
	text = text or ""
	if fisier_portal:
		text = mascheazaMac(text, fisier_portal=True)
	text = faraCheiTraducere(faraParolaLocala(mascheazaParole(_mascheazaPlayer(text))))
	return _OSCAM_USERNAME.sub(r"\1***", text)


# MSM0512A: IPTV portal files (EStalker, AJPanel > IPTV, other Stalker plugins): any MAC in them, except those of the
# receiver, is a portal one, and without another sign in the content (op reads and commands by the path or command
# requested, via _cuMacPortal in TABLE; op writes by the file path)
_FISIERE_PORTAL = re.compile(r"(?i)stalker|e-portals|portal\.config|portals?\.(?:txt|json)")


def _cuMacPortal(functie):
	"""MSM0512A: op reads and op commands on a portal file (_FISIERE_PORTAL in the requested path or command):
	all MACs of the response, except those of the receiver, are hidden as portal MACs. mask (run) comes after."""
	def op(ctx, args):
		rez = functie(ctx, args)
		if rez.text and args and _FISIERE_PORTAL.search(str(args[0])):
			rez.text = mascheazaMac(rez.text, fisier_portal=True)
		return rez
	op.__name__, op.__doc__ = functie.__name__, functie.__doc__
	return op


# a masked read MAC (00:1A:79:**:**:**) and written back would put asterisks over the user's MAC (op writes)
_MAC_MASCAT = re.compile(rb"(?i)\*\*(?::|-|%3a)\*\*(?::|-|%3a)\*\*")


# Files that are passwords themselves, without a label to extract the value from: home password (hdsatelit-ssh), VPN name and
# password, .netrc, chap-secrets. Their content does not leave, neither with op read, nor with op command (Eduard, 24.11.2026
# 11:58: "passwords should no longer reach us"). The rest of the path remains to be read.
_FISIERE_PAROLE = re.compile(r"(?i)hdsatelit-ssh/parola(?![\w-])|\.netrc\b|(?:chap|pap)-secrets|"
	r"(?:^|[/\s\"'])(?:auth|userpass|credentials|login)(?:[._-][\w.-]*)?\.(?:txt|pass|conf|up)\b|/auth-user-pass\b")
TEXT_FISIER_PAROLE = "(fisier cu parole: continutul nu pleaca de pe receptor)"     # for the team, like other responses
CALE_PAROLA_LOCALA = "/etc/hdsatelit-ssh/parola"
_PAROLE_BANALE = frozenset(("root", "admin", "pass", "password", "parola", "1234", "12345", "123456", "enigma2", "hdsatelit"))


def faraParolaLocala(text):
	"""Home password set by the user, wherever it appears without a label. A short or common one (root, 1234) is removed only when it is the
	whole line: otherwise logs would be ruined."""
	try:
		with open(CALE_PAROLA_LOCALA, encoding="utf-8", errors="replace") as f:
			parola = f.read(300).strip("\r\n")
	except OSError:
		return text
	if not parola.strip() or parola not in text:
		return text
	if len(parola) >= 6 and parola.lower() not in _PAROLE_BANALE:
		return text.replace(parola, "***")
	return "\n".join("***" if r.strip() == parola else r for r in text.split("\n"))


# The last key list read in full: a read from this thread while the GUI thread rereads the file gives an empty
# CheiInCurs (in_lucru), and the keys must stay hidden meanwhile.
_ULTIMELE_CHEI = [()]


def _cheiTraducere():
	"""The translation API keys saved on this receiver, longest first. Read from the key store already loaded by the
	translation module (no import, no new store, cached by the store; from another thread it only copies the memory,
	without disk or timers); () when there is none."""
	modul = sys.modules.get("Components.HdsTraducereSubtitrari")
	magazin = getattr(modul, "_CHEI", (None,))
	magazin = magazin[0] if isinstance(magazin, list) and magazin else None
	if magazin is None:
		return _ULTIMELE_CHEI[0]
	try:
		toate = magazin.citeste_toate()
		if toate is None or getattr(toate, "in_lucru", False):
			return _ULTIMELE_CHEI[0]
		valori = set()
		for grup in toate.values():
			for v in (grup if isinstance(grup, (list, tuple)) else (grup,)):
				if isinstance(v, str) and v.strip():
					v = v.strip()
					valori.add(v)
					if v.lower().startswith("bearer ") and v[7:].strip():
						valori.add(v[7:].strip())
	except Exception:
		return _ULTIMELE_CHEI[0]
	_ULTIMELE_CHEI[0] = tuple(sorted(valori, key=len, reverse=True))
	return _ULTIMELE_CHEI[0]


def faraCheiTraducere(text):
	"""Rule 0 (coordinator, 17.12.2026 21:58): the translation pages and screens show the saved API keys in clear
	(chei_valori, acum.cheie, the probe and the error texts); the copy for the team hides them by value, whatever the
	field or the key shape (Gemini, DeepL, Azure, NVIDIA and Cloudflare keys have no prefix). A short value is hidden
	only when it is a whole quoted string or a whole line, so ordinary text is not cut."""
	if not text:
		return text
	for cheie in _cheiTraducere():
		if cheie not in text:
			continue
		if len(cheie) >= 8:
			text = text.replace(cheie, "***")
		else:
			text = text.replace('"' + cheie + '"', '"***"')
			text = "\n".join("***" if r.strip() == cheie else r for r in text.split("\n"))
	return text


def _taie(text, limita=RASPUNS_MAX):
	octeti = (text or "").encode("utf-8", "replace")
	if len(octeti) <= limita:
		return text or ""
	return octeti[:limita].decode("utf-8", "ignore") + "\n... (raspuns taiat la %d octeti)" % limita


def _citeste(cale, maxim=RASPUNS_MAX, lista=False):
	try:
		with open(cale, "rb") as f:
			date = f.read(maxim + 1)
		if lista:
			from Components.HdsListeText import text_lista
			return text_lista(date)
		return date.decode("utf-8", "replace")
	except Exception as e:
		_eroareFD(e)
		return "(nu se poate citi %s: %s)" % (os.path.basename(cale), type(e).__name__)


def _citesteCoada(cale, maxim=RASPUNS_MAX):
	"""The last `maximum` bytes of a regular file (without the first line, cut, when the file is larger)."""
	try:
		marime = os.path.getsize(cale)
		cod, date, eroare = _citesteBucati(cale, max(0, marime - maxim), maxim, TERMEN_CITIRE_S, mascat=True)
		if eroare:
			return "(nu se poate citi %s: %s)" % (os.path.basename(cale), eroare)
		text = date.decode("utf-8", "replace")
		if marime > maxim:
			text = text.split("\n", 1)[-1]
		return text
	except Exception as e:
		return "(nu se poate citi %s: %s)" % (os.path.basename(cale), type(e).__name__)


BUCATA_CITIRE = 16384     # while requesting a file read (a 16 KiB read from /proc/bus/nim_sockets works on Vu+ 4K)


def _citesteBucati(cale, de_la=0, maxim=RASPUNS_MAX, termen=10, mascat=False):
	"""Bytes of a file from `de_la`, at most `maxim`, read in Python with BUCATA_CITIRE reads, on a thread with timeout
	(a non-responsive disk does not hold the session). -> (code, bytes, error): code 0 good, 1 error (bytes up to that point
	remain: a driver that errors on the second read still leaves the text of the first), 124 after timeout.
	Support 636002 (Vu+ Ultimo 4K, 14.11.2026): head on /proc/bus/nim_sockets gives Input/output error, while reading
	the same file from Python (tuner op) works."""
	import threading
	stare = {"bucati": [], "eroare": None, "gata": False}
	operatie_fd = getattr(_FD_CONTEXT, "operatie", "broker")

	def lucru():
		_FD_CONTEXT.operatie = operatie_fd
		try:
			if mascat:
				# The prefix is traversed without being kept: only the quoted context passes between lines.
				# Otherwise the first requested line can continue a password started much higher up.
				context = MascaValoriCitate()
				with open(cale, "rb") as f:
					inceput = 0
					pana = de_la + maxim
					randuri, curate = [], []
					capat = 0
					while capat < pana:
						if stare.get("anulat"):
							return
						rand = f.readline()
						if not rand:
							break
						curat = context.aplica(rand.decode("utf-8", "replace")).encode("utf-8", "replace")
						if capat + len(rand) > de_la:
							if not randuri:
								inceput = capat
							randuri.append(rand)
							curate.append(curat)
						capat += len(rand)
					stare["randuri"] = randuri
					stare["curate"] = curate
					stare["inceput"] = inceput
				stare["gata"] = True
				return
			fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
			try:
				ramas = maxim
				if de_la:
					try:
						os.lseek(fd, de_la, os.SEEK_SET)
					except OSError:
						# files in /proc without seeking: previous bytes are read and discarded
						sari = de_la
						while sari > 0:
							b = os.read(fd, min(BUCATA_CITIRE, sari))
							if not b:
								break
							sari -= len(b)
				while ramas > 0:
					b = os.read(fd, min(BUCATA_CITIRE, ramas))
					if not b:
						break
					stare["bucati"].append(b)
					ramas -= len(b)
			finally:
				os.close(fd)
		except Exception as e:
			_eroareFD(e)
			stare["eroare"] = "%s: %s" % (type(e).__name__, getattr(e, "strerror", None) or e)
		stare["gata"] = True

	fir = threading.Thread(target=lucru, name="hds-asistenta-citire")
	fir.daemon = True
	try:
		fir.start()
	except Exception as e:
		_eroareFD(e)
		return 1, b"", type(e).__name__
	fir.join(termen)
	if mascat and stare["gata"] and not stare["eroare"]:
		# The deadline is for the disk read, not for filtering the already read text.
		randuri = stare.get("randuri", [])
		inceput = stare.get("inceput", de_la)
		pana = de_la + maxim
		for rand, citat in zip(randuri, stare.get("curate", [])):
			curat = mascheaza(citat.decode("utf-8", "replace")).encode("utf-8", "replace")
			# Spaces preserve the position of the next line after a password shortened to ***.
			if curat != rand:
				final = b"\n" if rand.endswith(b"\n") else b""
				n = len(rand) - len(final)
				curat = curat.rstrip(b"\n")[:n].ljust(n, b" ") + final
			stare["bucati"].append(curat[max(0, de_la - inceput):pana - inceput])
			inceput += len(rand)

	octeti = b"".join(stare["bucati"])
	if not stare["gata"]:
		stare["anulat"] = True
		return 124, octeti, "termen"
	return (1 if stare["eroare"] else 0), octeti, stare["eroare"]


def _prioritate(argv):
	import sys
	profil = getattr(sys.modules.get("Components.HdsPaznic"), "memoriePutina", lambda: False)
	if not profil():
		return argv
	import shutil
	prefix = []
	if shutil.which("nice"):
		prefix += ["nice", "-n", "19"]
	if shutil.which("ionice"):
		prefix += ["ionice", "-c", "3"]
	return prefix + list(argv)


def _ruleaza(argv, termen=TERMEN_S, limita=RASPUNS_MAX):
	"""An external, with argument list (no shell), timeout and limit. -> (cod_iesire, text)."""
	if any("opkg" in a for a in argv):
		try:
			from Components import HdsPachete
			HdsPachete.termina_ramasa()      # COR2412A: before any opkg, also one that only reads
		except Exception as e:
			print("[HdsAsistentaBroker] lista opkg ramasa: %s" % type(e).__name__)
	try:
		p = subprocess.Popen(_prioritate(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
			stdin=subprocess.DEVNULL, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"})
	except Exception as e:
		_eroareFD(e)
		return 127, "(nu se poate porni %s: %s)" % (argv[0], type(e).__name__)
	try:
		try:
			iesire, _err = p.communicate(timeout=termen)
		except subprocess.TimeoutExpired:
			return 124, "(a trecut termenul de %d s)" % termen
		text = (iesire or b"")[:limita + 1].decode("utf-8", "replace")
		return p.returncode, text
	except Exception as e:
		_eroareFD(e)
		raise
	finally:
		_curataProces(p)


# ---------------------------------------------------------------- operations (level A)

def textActualizari(A=None):
	"""Already known photo, without seeking, credentials or feed migration."""
	if A is None:
		import sys
		A = sys.modules.get("Components.HdsActualizari")
	canal = _("indisponibil în această versiune")
	if callable(getattr(A, "testeri_pornit", None)):
		try:
			canal = _("pornit") if A.testeri_pornit() else _("oprit")
		except (OSError, ValueError, AttributeError):
			canal = _("necunoscut")
	elif callable(getattr(getattr(A, "P", None), "citeste_configurarea", None)):
		# Versions without the checkbox API still have effective opkg sources. Reading
		# the configuration does not open .netrc and does not request the feed.
		try:
			conf = A.P.citeste_configurarea(getattr(getattr(A, "actualizari", None), "radacina", "/"))
			pornit = any(re.match(r"^https?://stb\.hdsatelit\.com/feed/testeri/", adresa or "")
				for _nume, adresa in conf.surse)
			canal = _("pornit") if pornit else _("oprit")
		except (OSError, ValueError, AttributeError):
			canal = _("necunoscut")
	lucru = getattr(A, "actualizari", None)
	rez = dict(getattr(lucru, "rezultat", None) or {})
	if rez.get("stare") in (getattr(A, "LA_ZI", "la-zi"), getattr(A, "DISPONIBILA", "disponibila")) and rez.get("cautat_la"):
		import time
		# Reinstalls do not mean leftover packages.
		n = len({p["nume"] for p in rez.get("pachete", []) if isinstance(p, dict) and
			p.get("nume") and not p.get("reinstaleaza")})
		ora = time.strftime("%d.%m.%Y %H:%M", time.localtime(rez["cautat_la"]))
		return _("Canalul testerilor: %s; pachete în urmă la ultima căutare: %d (%s).") % (canal, n, ora)
	return _("Canalul testerilor: %s; pachete în urmă: necunoscute, caută actualizări.") % canal


def _ocupareRadacina(disc):
	"""Explain a full partition without attributing all shared blocks to this image."""
	# Match the percentage the support team sees, including rounding at 95%.
	if not re.search(r"(?:^|\s)(?:9[5-9]|100)%[ \t]+/[ \t]*$", disc, re.MULTILINE):
		return ""
	from Components.HdsStocare import subdosarRadacina
	info = _citeste("/proc/self/mountinfo", 128 * 1024)
	montari = [line.split() for line in info.splitlines() if " - " in line]
	puncte = {p[4] for p in montari if len(p) >= 10}
	if "/" not in puncte:
		return ""
	# No descent from / itself: it may expose a second mount of the entire
	# partition. Skip overmounts and bind mounts even on the same device.
	cai = [c for c in ("/home", "/etc", "/var", "/lib", "/usr") if not any(
		p == c or p.startswith(c + "/") for p in puncte)]
	date = {"rootsubdir": subdosarRadacina(info), "KiB": {}}
	if cai:
		cod, text = _ruleaza(["du", "-skx"] + cai, termen=2, limita=4096)
		date["du"] = cod
		# Never forward stderr, filenames or paths outside the fixed list.
		for rand in text.splitlines():
			c = rand.split()
			if len(c) == 2 and c[1] in cai and c[0].isdecimal():
				date["KiB"][c[1]] = int(c[0])
	return "rootfs: " + json.dumps(date, sort_keys=True)


def op_info(ctx, args):
	parti = []
	# first row: the image was built by someone else from our public source (the team sees whose build it helps with)
	try:
		from Components.About import about
		neoficiala = about.textConstructie(ctx.get("image_version", IMAGE_VERSION),
			ctx.get("reguli_model", "/etc/hdsatelit-model"))
		if neoficiala:
			parti.append("%s. %s" % neoficiala)
	except Exception:
		pass
	parti.append(textActualizari())
	ver = _citeste(ctx.get("image_version", IMAGE_VERSION), 4096).strip()
	if ver:
		parti.append("Imagine:\n" + ver)
	parti.append("Nucleu: " + _citeste("/proc/version", 1024).strip())
	parti.append("Uptime: " + _citeste("/proc/uptime", 128).strip())
	parti.append("Memorie:\n" + _citeste("/proc/meminfo", 4096).strip())
	cod, disc = _ruleaza(["df", "-h"], limita=16384)
	parti.append("Disc:\n" + disc.strip())
	try:
		parti.append(_ocupareRadacina(disc))
	except (OSError, ImportError, ValueError):
		pass
	parti.append("Temperaturi:\n" + _temperaturi(ctx))
	parti.append("Ceas:\n" + _ceas(ctx))
	parti.append(_("Descriptorii procesului (ultimul eșantion):") + "\n" +
		json.dumps(_INVENTAR_FD.raport(), ensure_ascii=True, sort_keys=True))
	# PZR0512A: video route guard no longer stays on the support screen (the user has nothing to do with it); the team finds it here
	try:
		from Components import HdsPazaRetea
		paza = HdsPazaRetea.pentru_echipa()
	except Exception:
		paza = ""
	if paza:
		parti.append("Paza retelei:\n" + paza)
	# what operations this receiver knows (the team's tool chooses by them, for example "conclusions" from 0.6.13)
	parti.append("Operatii asistenta: " + " ".join(sorted(TABEL)))
	return Rezultat(0, text="\n\n".join(p for p in parti if p))


def _stareCeas():
	"""Enigma2 clock state (Components.HdsCeas), only if the synchronizer is already started (mytest.py). Operations
	run on the support thread: nothing from C++ (no timers, no eDVBLocalTimeHandler), only what the synchronizer holds
	in Python (time state last seen on the enigma2 thread, stare_vazuta)."""
	from Components import HdsCeas as C
	s = C._unic[0]
	if s is None:
		return None
	cod = s.stare_vazuta
	return {"mod": s.mod(), "server": s.server(), "in_curs": s.proces is not None,
		"transponder_pornit": bool(s.dvb_pornit),
		"stare_ceas": C.NUME_STARI[cod] if isinstance(cod, int) and 0 <= cod < len(C.NUME_STARI) else "",
		"ultima": dict(s.ultima), "esecuri": s.esecuri, "salvat": C.citesteCeasSalvat(s.cale_ceas) or 0,
		"sigura_salvata": C.citesteCeasSalvat(s.cale_sigura) or 0,
		# third source, time via HTTPS from our server (from 0.7.6, CLK)
		"https": dict(getattr(s, "https", None) or {}), "https_in_curs": bool(getattr(s, "https_in_curs", False))}


def _ceas(ctx):
	"""Where the receiver gets the time (error 1265: a receiver without a battery clock had fallen hours behind): current UTC
	time, chosen source, state (saved, provisional, secure), last NTP attempt with reason, consecutive failures, saved time
	and NTP programs in the image. Reads only."""
	import time
	fmt = "%Y-%m-%d %H:%M:%S"
	randuri = ["Ora receptorului (UTC): " + time.strftime(fmt, time.gmtime())]
	try:
		s = (ctx.get("ceas") or _stareCeas)()
	except Exception as e:
		s = False
		randuri.append("Starea: necitita (%s)" % e.__class__.__name__)
	if s:
		u = s.get("ultima") or {}
		randuri.append("Sursa: %s, server %s; ora din transponder %s" % (s.get("mod", "?"), s.get("server", "?"),
			"pornita" if s.get("transponder_pornit") else "oprita"))
		randuri.append("Starea: %s%s" % (s.get("stare_ceas") or "?", ", sincronizare in curs" if s.get("in_curs") else ""))
		if u.get("rezultat") in ("reusit", "esuat"):
			randuri.append("Ultima incercare NTP: %s la %s UTC (%s, %s)%s" % (u["rezultat"],
				time.strftime(fmt, time.gmtime(u.get("ora") or 0)), u.get("server", ""), u.get("program", "") or "-",
				(": " + u["motiv"]) if u.get("motiv") else ""))
		else:
			randuri.append("Ultima incercare NTP: niciuna de la pornire")
		randuri.append("Esecuri NTP la rand: %s" % s.get("esecuri", "?"))
		hx = s.get("https") or {}
		if hx.get("rezultat") in ("reusit", "esuat"):
			randuri.append("Ora prin HTTPS (%s, sursa a treia, dupa NTP nereusit): %s la %s UTC%s%s" % (hx.get("server", ""),
				hx["rezultat"], time.strftime(fmt, time.gmtime(hx.get("ora") or 0)),
				(", ceasul mutat cu %.0f s" % (hx.get("pas_s") or 0.0)) if hx.get("mutat") else
				(", diferenta %.1f s, nemutat" % (hx.get("pas_s") or 0.0) if hx["rezultat"] == "reusit" else ""),
				(": %s (%s)" % (hx.get("motiv", ""), hx.get("detaliu", ""))) if hx["rezultat"] == "esuat" else ""))
		else:
			randuri.append("Ora prin HTTPS: %s" % ("in curs" if s.get("https_in_curs") else "neceruta (NTP a mers sau ora e sigura)"))
		for nume, cheie in (("Ora salvata (fake-hwclock)", "salvat"), ("Ultima ora sigura salvata", "sigura_salvata")):
			v = s.get(cheie) or 0
			randuri.append("%s: %s" % (nume, time.strftime(fmt, time.gmtime(v)) if v else "lipseste"))
	elif s is None:
		randuri.append("Starea: sincronizatorul nu e pornit")
	rad = ctx.get("radacina") or "/"
	programe = [c for c in ("/usr/bin/ntpdate", "/usr/sbin/ntpdate", "/usr/sbin/ntpd", "/usr/bin/ntpd", "/sbin/ntpd",
		"/bin/ntpd") if os.access(os.path.join(rad, c.lstrip("/")), os.X_OK)]
	randuri.append("Programe NTP: " + (" ".join(programe) or "niciunul"))
	return "\n".join(randuri)


def _temperaturi(ctx):
	baza = ctx.get("thermal", "/sys/class/thermal")
	randuri = []
	try:
		nume_zone = sorted(os.listdir(baza))
	except FileNotFoundError:
		nume_zone = []
	except OSError as e:
		nume_zone = []
		randuri.append("/sys/class/thermal: " + (_("(eroare de enumerare: %s)") % type(e).__name__))
	for nume in nume_zone:
		cale = os.path.join(baza, nume, "temp")
		rand = _temperaturaSenzor(cale, "/sys/class/thermal/%s/temp" % nume, "m°C", False)
		if rand is not None:
			randuri.append(rand)
	cale_fp = os.path.join(ctx.get("fp", "/proc/stb/fp"), "temp_sensor")
	rand = _temperaturaSenzor(cale_fp, "/proc/stb/fp/temp_sensor", "°C", True)
	if rand is not None:
		randuri.append(rand)
	return "\n".join(randuri) or "(fara senzori)"


def _temperaturaSenzor(cale, sursa, unitate, zecimale):
	"""ABI value and unit, without guessing the scale by the number size. An
	absent node is not a read sensor; other errors remain visible separately.
	"""
	try:
		with open(cale, "rb") as f:
			date = f.read(33)
	except FileNotFoundError:
		return None
	except OSError as e:
		return "%s: %s" % (sursa, _("(eroare de citire: %s)") % type(e).__name__)
	if len(date) > 32:
		valoare = _("(citire limitată la 32 de octeți; valoare neinterpretată)")
	elif not date.strip():
		valoare = _("(fișier gol)")
	else:
		text = date.decode("ascii", "replace").strip()
		tipar = r"[+-]?[0-9]+(?:\.[0-9]+)?" if zecimale else r"[+-]?[0-9]+"
		if re.fullmatch(tipar, text):
			valoare = "%s %s" % (text, unitate)
		else:
			valoare = _("(valoare invalidă)")
	return "%s: %s" % (sursa, valoare)


# Boot files of all OE-Alliance forms: STARTUP, STARTUP_<digits>, STARTUP_RECOVERY, STARTUP_ONCE and
# STARTUP_LINUX_<loc>_BOXMODE_<mode> (hdemmc, AX HD51; support 801539, darog69, 14.11.2026: op board shows only STARTUP)
STARTUP_NUME = re.compile(r"^STARTUP(_[A-Z0-9_]{1,40})?$")
MAX_ALTE_BOOT = 100


def _textStartup(cale):
	"""Text of a boot file, or None when it is not a regular file (link, folder) or cannot be read: only
	ASCII text of at most 4 KiB, otherwise "(other content, N bytes)". STARTUP files have no access data."""
	if os.path.islink(cale) or not os.path.isfile(cale):
		return None
	try:
		with open(cale, "rb") as f:
			date = f.read(4097)
	except (IOError, OSError):
		return None
	if len(date) > 4096 or not re.match(rb"^[\t\r\n -~]*$", date):
		return "(alt continut, %d octeti)" % len(date)
	return date.decode("ascii").strip()


def _textePornire(ctx):
	"""Texts of boot files (STARTUP_NUME) from the boot partition, to see the shape of the card locations without
	any human step, and below ONLY the names of the other entries in the folder (no content), to see the shape
	of any loader."""
	baza = ctx.get("boot", "/boot")
	randuri = []
	alte = []
	try:
		nume = sorted(os.listdir(baza))
	except OSError:
		return "(nu se poate citi)"
	for n in nume:
		text = _textStartup(os.path.join(baza, n)) if STARTUP_NUME.match(n) else None
		if text is None:
			alte.append(n)
		else:
			randuri.append("%s: %s" % (n, text))
	text = "\n".join(randuri) or "(niciun fisier)"
	if alte:
		text += "\nAlte fisiere pe /boot: " + " ".join(alte[:MAX_ALTE_BOOT])
		if len(alte) > MAX_ALTE_BOOT:
			text += " ... inca %d" % (len(alte) - MAX_ALTE_BOOT)
	return text


def op_placa(ctx, args):
	parti = [
		"Procesor:\n" + _citeste("/proc/cpuinfo", 16384).strip(),
		"Linia de comanda: " + _citeste("/proc/cmdline", 4096).strip(),
		"Partitii:\n" + _citeste("/proc/partitions", 8192).strip(),
		"UUID si tipul partitiilor (blkid):\n" + _textBlkid(ctx),
		"/dev/.newMB-uuid:\n" + _textNewMbUuid(ctx),
		"Fisierele de pornire:\n" + _textePornire(ctx),
		"Module:\n" + _citeste("/proc/modules", 32768).strip(),
	]
	return Rezultat(0, text="\n\n".join(parti))


# UUID -> disk link of disk slots (root=UUID=... from STARTUP, Components/HdsMultiBoot; Wlad, support 366732): without blkid and
# without /dev/.newMB-uuid (written by the common kernel initramfs, AS11 8342a0ff3) the team doesn't see which disk has
# the UUID from the command line nor if the booted kernel knows root=UUID (TODO 14.11 00:20). Read only, with deadline.
NEWMB_UUID = "/dev/.newMB-uuid"


def _textBlkid(ctx):
	ruleaza = ctx.get("ruleaza", _ruleaza)
	cod, text = ruleaza(["blkid"], termen=TERMEN_CITIRE_S, limita=16384)
	text = (text or "").strip()
	if cod == 124:
		return "(blkid nu a raspuns in %d s)" % TERMEN_CITIRE_S
	if cod != 0 and not text:
		return "(blkid nu e disponibil sau nu a gasit nicio partitie, cod %s)" % cod
	return text or "(blkid nu a gasit nicio partitie)"


def _textNewMbUuid(ctx):
	cale = ctx.get("newmb_uuid", NEWMB_UUID)
	if not os.path.lexists(cale):
		return "(nu exista: initramfs-ul nucleului pornit nu l-a scris)"
	text = _citeste(cale, 512).strip().replace("\x00", " ")
	return "exista: " + (text or "(gol)")


def op_pachete(ctx, args):
	cod, text = _ruleaza(["opkg", "list-installed"])
	return Rezultat(cod, text=text)


def op_retea(ctx, args):
	parti = []
	cod, rute = _ruleaza(["ip", "route"], limita=8192)
	parti.append("Rute:\n" + rute.strip())
	cod, adrese = _ruleaza(["ip", "-o", "addr"], limita=8192)
	parti.append("Adrese:\n" + adrese.strip())
	cod, wifi = _ruleaza(["iw", "dev"], limita=8192)
	if cod == 0 and wifi.strip():
		parti.append("Wi-Fi:\n" + wifi.strip())
	dns = []
	for rand in _citeste("/etc/resolv.conf", 4096).splitlines():
		if rand.strip().startswith("nameserver"):
			dns.append(rand.strip())
	parti.append("DNS:\n" + ("\n".join(dns) or "(niciunul)"))
	return Rezultat(0, text="\n\n".join(parti))


def op_tunere(ctx, args):
	# the entire file, with all fields written by the driver (Type, Name, Frontend_Device, I2C_Device, Mode, Has_Outputs,
	# Internally_Connectable...; some drivers, e.g., Vu+ 4K, write only the first three), with small reads, so a driver
	# that refuses large reads or a second read still gives the text (TODO line 14.11 17:41)
	cod, octeti, eroare = _citesteBucati(ctx.get("nim_sockets", "/proc/bus/nim_sockets"), 0, 65536, TERMEN_CITIRE_S)
	nim = octeti.decode("utf-8", "replace").strip()
	if eroare and not nim:
		nim = "(nu se poate citi nim_sockets: %s)" % eroare
	parti = ["Tunere:\n" + (nim or "(fara)")]
	stari = _stari_frontend(ctx)
	if stari:
		parti.append("Stare frontend:\n" + stari)
	# what other files each tuner has in /proc/stb/frontend (fbc_connect, fbc_link, mode...): names only, to be
	# read with "read" (some nodes are not read on all boards)
	numele = _numeFrontend(ctx)
	if numele:
		parti.append("/proc/stb/frontend (cu citeste):\n" + numele)
	# HiSilicon boards (V20, V30, V40, SF8008): port line from /proc/msp/tuner (i2c, the demodulator and tuner, with
	# their addresses; after it hds-blindscan recognizes the board) and names of other files, to be read with "read"
	msp = ctx.get("msp", "/proc/msp")
	if os.path.isfile(os.path.join(msp, "tuner")):
		parti.append("/proc/msp/tuner:\n" + _citeste(os.path.join(msp, "tuner"), 16384).strip())
	if os.path.isdir(msp):
		try:
			parti.append("/proc/msp (cu citeste): " + " ".join(sorted(os.listdir(msp))))
		except Exception:
			pass
	return Rezultat(0, text="\n\n".join(parti))


# ---------------------------------------------------------------- reading a file or folder (op "read") Assistant
# reading respects secret and IPTV account filtering in maskeaza(). Received paths
# passed the catalog pattern; here: realpath (symbolic links and ".." are resolved; in tests, the real location must
# remain in the test folder), then LOCURI_NESIGURE on the requested and real path (readings that hook the kernel).
# Only regular files (and those in /proc, /sys) and folders: a FIFO or a socket from /tmp would hold the session. The
# file is read via head (term and ceiling, like an external). ASP7 (RULE
# 0, 22.11.2026): root is "/" (the whole receiver); stopped location lists (RADACINI_USR, LOCURI_OPRITE,
# LOCURI_OPRITE_USR) were no longer used and were removed.
RADACINI_CITIRE = ("/",)
# where they lead on the receiver (OE: /var/log -> /var/volatile/log, /tmp -> /var/volatile/tmp)
RADACINI_REALE = RADACINI_CITIRE + ("/var/volatile/log", "/var/volatile/tmp")
# a path (or link target, or location after "..") outside the receiver root (in tests: outside the test folder);
# the target is not written
TEXT_IN_AFARA = "(in afara radacinii receptorului)"
# They hold no secrets, but are not read: raw memory and kernel streams that do not end (would hold the session until the
# deadline or read other processes' memory).
LOCURI_NESIGURE = re.compile(r"kcore|kmsg|pagemap|trace_pipe|(?:^|/)mem$")
TERMEN_CITIRE_S = 10
MAX_INTRARI_DOSAR = 1000000
TEXT_CITIRE_OPRITA = _("Nodul nu se citește: poate aștepta la nesfârșit.")
# files in /proc/stb that the rest of the image does not read (Components/HdsProcFundal.nodOprit): name yes, content no
TEXT_NOD_OPRIT = "(necitit: pe aceasta placa citirea poate opri nucleul sau poate astepta la nesfarsit)"


def _oprit(cale):
	"""Only nodes that might block reading remain stopped."""
	return bool(LOCURI_NESIGURE.search((cale or "").lower()))


def _hisilicon(ctx):
	"""The board has /proc/msp, as in Components/HdsSunet.py; probes return ctx["msp"] or ctx["radacina"]."""
	return os.path.isdir(ctx.get("msp") or ctx.get("radacina", "").rstrip("/") + "/proc/msp")


def _sub(cale, radacini):
	return any(cale == r or cale.startswith(r.rstrip("/") + "/") for r in radacini)


# The cached guide (Components/HdsEpgSalvare.CALE) is binary, 7-50 MB: instead of bytes, op read returns the guide
# languages for each channel (Components/HdsEpgDatLimbi.py; ticket 615583, 12.11.2026: guide only in Hungarian). Read-only,
# in a separate process with a timeout, so the interface and ticket support don't wait for a large file.
EPG_DAT = "/home/root/epg.dat"
TERMEN_EPG_S = 50          # under ASTEPTARE_IMPLICITA_S (60 s) of the team panel (tools/support/panou_client.py)


def _caleGhid(ctx):
	"""Where the guide is now: from 0.7.5 the location is chosen (memory or a stick/disk, Components/HdsEpgSalvare), and the actual
	path is in config.misc.epgcache_filename (EPS, TODO 13.11 21:40: with the guide on the stick the response was "does not exist").
	Probes return ctx["epg_cale"]; if no setting (or empty), EPG_DAT."""
	if "epg_cale" in ctx:
		cale = ctx.get("epg_cale")
	else:
		cale = None
		try:
			from Components.config import config
			cale = config.misc.epgcache_filename.value
		except Exception:
			cale = None
	cale = str(cale or "").strip()
	return cale if cale.startswith("/") else EPG_DAT


def _citesteEpgDat(ctx, radacina):
	"""Summary of languages from the cached guide (EPG_DAT or chosen location, _caleGhid); the actual path can be a link (on a
	disk), but it is still a standard epg.dat. The response states which file was read."""
	ghid = _caleGhid(ctx)
	plin = os.path.realpath(radacina + ghid)
	if os.path.basename(plin) != "epg.dat" or _oprit(plin):
		return Rezultat(1, text=TEXT_CITIRE_OPRITA)
	try:
		st = os.stat(plin)
	except Exception:
		return Rezultat(1, text="(nu exista: %s; ghidul nu a fost inca salvat)" % ghid)
	import stat as S
	if not S.S_ISREG(st.st_mode):
		return Rezultat(1, text="(nu e un fisier obisnuit: %s)" % ghid)
	python = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	program = ("import sys; sys.path.insert(0, %r); from Components.HdsEpgDatLimbi import main; "
		"sys.exit(main(sys.argv[1:]))" % python)
	ruleaza = ctx.get("ruleaza", _ruleaza)
	# Low priority: the interface does not sense the read; memory is capped by the process itself (HdsEpgDatLimbi.PLAFON_MEMORIE).
	argv = list(ctx.get("prioritate", ("nice", "-n", "19"))) + [ctx.get("python", "python3"), "-c", program, plin]
	cod, text = ruleaza(argv, termen=TERMEN_EPG_S)
	if cod == 124:
		return Rezultat(1, text="(%s nu s-a putut citi in %d s)" % (ghid, TERMEN_EPG_S))
	if ghid != EPG_DAT:
		text = "(ghidul e in locul ales: %s)\n%s" % (ghid, text)
	return Rezultat(cod, text=text)


def op_citeste(ctx, args):
	"""A file (content, at most RASPUNS_MAX) or a folder (list: type, size, name) under RADACINI_CITIRE;
	ctx["radacina"] moves everything into a test folder. EPG_DAT: guide languages, not bytes."""
	radacina = ctx.get("radacina", "").rstrip("/")
	cerut = "/" + (args[0] if args else "").strip("/")
	de_la = _deLa(args, 1)
	if cerut == EPG_DAT:
		return _citesteEpgDat(ctx, radacina)
	if _oprit(cerut):
		return Rezultat(1, text=TEXT_CITIRE_OPRITA)
	if not _sub(cerut, RADACINI_CITIRE):
		return Rezultat(1, text=TEXT_IN_AFARA)
	hisilicon = _hisilicon(ctx)
	if nodOprit(cerut, hisilicon):
		return Rezultat(1, text=TEXT_NOD_OPRIT)
	try:
		baza = os.path.realpath(radacina) if radacina else ""

		def _real(cale):
			plin = os.path.realpath(radacina + cale)
			if baza and not (plin == baza or plin.startswith(baza + os.sep)):
				return plin, None
			return plin, "/" + plin[len(baza):].replace(os.sep, "/").strip("/")
		real_plin, real = _real(cerut)
		# The requested root can itself be a link (e.g., logs moved to disk): its real location is allowed,
		# only for paths under it.
		_p, rad_real = _real([r for r in RADACINI_CITIRE if _sub(cerut, (r,))][0])
	except Exception:
		return Rezultat(1, text="(cale necunoscuta)")
	reale = RADACINI_REALE + ((rad_real,) if rad_real and rad_real != "/" else ())
	if real is not None and _oprit(real):
		return Rezultat(1, text=TEXT_CITIRE_OPRITA)
	if real is None or not _sub(real, reale):
		# A link from /etc/rcS.d to /usr/bin, a link to disk: not a password file (ticket 423813).
		return Rezultat(1, text=TEXT_IN_AFARA)
	# Following links and "..": still the same file.
	if nodOprit(real, hisilicon):
		return Rezultat(1, text=TEXT_NOD_OPRIT)
	try:
		st = os.stat(real_plin)
	except Exception:
		return Rezultat(1, text="(nu exista: %s)" % cerut)
	import stat as S
	if S.S_ISDIR(st.st_mode):
		return Rezultat(0, text=_dosar(real_plin, real, hisilicon))
	if not S.S_ISREG(st.st_mode):
		return Rezultat(1, text="(nu e un fisier obisnuit: %s)" % cerut)
	if de_la is not None:
		# "from byte" (AS16 rows, TODO 14.11 13:27 and 17:30): any chunk of a file larger than the cap.
		return _bucataDeLa(real_plin, cerut, de_la, st.st_size)
	ruleaza = ctx.get("ruleaza", _ruleaza)
	# A file larger than the cap (a growing log): the last MB, where current events are, not the first (ticket
	# 252913); files in /proc and /sys have size 0 and remain at the head.
	coada = st.st_size > RASPUNS_MAX
	if st.st_size > 0 and not _sub(real, ("/proc", "/sys")):
		inceput = max(0, st.st_size - COADA_MAX) if coada else 0
		cod, octeti, eroare = _citesteBucati(real_plin, inceput,
			COADA_MAX if coada else RASPUNS_MAX + 1, TERMEN_CITIRE_S, mascat=True)
		if eroare:
			return Rezultat(1, text="(%s: citirea s-a oprit: %s)" % (cerut, eroare))
		text = octeti.decode("utf-8", "replace").replace("\x00", " ")
		if coada:
			text = "(fisierul are %d octeti: se arata ultimii %d)\n%s" % (st.st_size, COADA_MAX, text.split("\n", 1)[-1])
		return Rezultat(cod, text=text)
	unealta = "tail" if coada else "head"
	cod, text = ruleaza([unealta, "-c", str(COADA_MAX if coada else RASPUNS_MAX + 1), real_plin],
		termen=TERMEN_CITIRE_S)
	if cod == 124:
		return Rezultat(1, text="(%s nu s-a putut citi in %d s)" % (cerut, TERMEN_CITIRE_S))
	if cod == 0 and not text and st.st_size > 0:
		# An empty external does not prove the file is empty. We retry via small reads with a timeout.
		cod2, octeti, eroare = _citesteBucati(real_plin, max(0, st.st_size - COADA_MAX) if coada else 0,
			COADA_MAX if coada else RASPUNS_MAX + 1, TERMEN_CITIRE_S)
		if cod2 == 0 and octeti:
			text = octeti.decode("utf-8", "replace")
		else:
			return Rezultat(1, text=_("Eroare de citire: fișierul anunțat ca nevid nu a dat date. Încearcă din nou."))
	if cod != 0 and st.st_size == 0 and _sub(real, ("/proc", "/sys")):
		# A driver that refuses head reading (Input/output error at /proc/bus/nim_sockets on Vu+ 4K, ticket 636002):
		# once more, with small Python reads, like op tuners; after a timeout (124) it is not tried again.
		cod2, octeti, eroare = _citesteBucati(real_plin, 0, RASPUNS_MAX + 1, TERMEN_CITIRE_S)
		if octeti or cod2 == 0:
			text = octeti.decode("utf-8", "replace")
			if eroare:
				text += "\n(citirea s-a oprit dupa %d octeti: %s)" % (len(octeti), eroare)
			cod = 0
	text = text.replace("\x00", " ")
	if coada and cod == 0:
		# The first row may be cut in half.
		text = "(fisierul are %d octeti: se arata ultimii %d)\n%s" % (st.st_size, COADA_MAX, text.split("\n", 1)[-1])
	return Rezultat(cod, text=text)


def _deLa(args, i):
	"""The "from byte" argument (digits, verified by catalog) at location i, or None when missing."""
	if len(args) > i and args[i] not in (None, ""):
		try:
			return max(0, int(args[i]))
		except (TypeError, ValueError):
			return None
	return None


def _capBucata(de_la, lungime, marime):
	"""The top row of a chunk read "from byte": which bytes they are and where the next request continues from."""
	sfarsit = de_la + lungime
	if sfarsit < marime:
		return "(fisierul are %d octeti: se arata octetii %d-%d; urmatorul: de la %d)" % (marime, de_la, sfarsit, sfarsit)
	return "(fisierul are %d octeti: se arata octetii %d-%d, pana la sfarsit)" % (marime, de_la, sfarsit)


def _bucataDeLa(real_plin, cerut, de_la, marime):
	"""Chunk of at most COADA_MAX bytes of a file, from byte de_la, with the top row (_chunkHead)."""
	if marime and de_la >= marime:
		return Rezultat(1, text="(fisierul are %d octeti: de la %d nu mai e nimic)" % (marime, de_la))
	cod, octeti, eroare = _citesteBucati(real_plin, de_la, COADA_MAX, TERMEN_CITIRE_S, mascat=True)
	if cod == 124 and not octeti:
		return Rezultat(1, text="(%s nu s-a putut citi in %d s)" % (cerut, TERMEN_CITIRE_S))
	text = octeti.decode("utf-8", "replace").replace("\x00", " ")
	if eroare:
		text += "\n(citirea s-a oprit dupa %d octeti: %s)" % (len(octeti), eroare)
	return Rezultat(0 if octeti else cod, text="%s\n%s" % (_capBucata(de_la, len(octeti), max(marime, de_la + len(octeti))),
		text))


def _dosar(real_plin, real, hisilicon=False):
	"""Folder list: d (directory), f (file, with size), l (link, without target: in /proc targets are open files,
	so also the user's movies), others with their type; stopped ones appear "(closed)"; access module ones appear
	like any other (Eduard, 12.11.2026 19:17)."""
	import stat as S
	try:
		nume = sorted(os.listdir(real_plin))
	except Exception as e:
		return "(nu se poate citi dosarul: %s)" % type(e).__name__
	randuri = []
	for n in nume[:MAX_INTRARI_DOSAR]:
		cale = real.rstrip("/") + "/" + n
		try:
			st = os.lstat(os.path.join(real_plin, n))
		except Exception:
			continue
		if S.S_ISDIR(st.st_mode):
			fel, marime, arata = "d", "-", n + "/"
		elif S.S_ISREG(st.st_mode):
			fel, marime, arata = "f", str(st.st_size), n
		elif S.S_ISLNK(st.st_mode):
			fel, marime, arata = "l", "-", n
		else:
			fel, marime, arata = "c" if S.S_ISCHR(st.st_mode) else ("p" if S.S_ISFIFO(st.st_mode) else "s"), "-", n
		if _oprit(cale):
			arata += "  (inchis)"
		elif not S.S_ISDIR(st.st_mode) and nodOprit(cale, hisilicon):
			arata += "  (necitit)"
		randuri.append("%s %10s  %s" % (fel, marime, arata))
	if len(nume) > MAX_INTRARI_DOSAR:
		randuri.append("... inca %d" % (len(nume) - MAX_INTRARI_DOSAR))
	return "%s:\n%s" % (real, "\n".join(randuri) or "(dosar gol)")


def _stari_frontend(ctx):
	baza = ctx.get("dvb", "/proc/stb/frontend")
	randuri = []
	try:
		for nume in sorted(os.listdir(baza)):
			cale = os.path.join(baza, nume)
			if os.path.isdir(cale):
				for sub in ("status", "ber", "snr", "signal_power"):
					c = os.path.join(cale, sub)
					if os.path.exists(c):
						randuri.append("%s/%s: %s" % (nume, sub, _citeste(c, 64).strip()))
	except Exception:
		pass
	return "\n".join(randuri)


def _numeFrontend(ctx):
	baza = ctx.get("dvb", "/proc/stb/frontend")
	randuri = []
	try:
		for nume in sorted(os.listdir(baza)):
			cale = os.path.join(baza, nume)
			if os.path.isdir(cale):
				randuri.append("%s: %s" % (nume, " ".join(sorted(os.listdir(cale)))))
	except Exception:
		pass
	return "\n".join(randuri[:64])


def op_decodor(ctx, args):
	baza = ctx.get("stb", "/proc/stb")
	tinte = ("avs", "audio", "video", "vmpeg", "sync", "stream")
	hisilicon = _hisilicon(ctx)
	randuri = []
	for rad, _dirs, fisiere in _umbla(baza):
		for f in fisiere:
			if any(t in rad or t in f for t in tinte):
				cale = os.path.join(rad, f)
				rel = cale[len(baza):].lstrip("/\\")
				# Name only: reading files from the list stops the kernel on some boards (Components/HdsProcFundal.nodOprit).
				val = "(necitit)" if nodOprit(rel, hisilicon) else _citeste(cale, 256).strip().replace("\n", " ")
				randuri.append("%s = %s" % (rel, val))
			if len(randuri) > 400:
				break
	return Rezultat(0, text="\n".join(randuri) or "(fara date de decodor)")


def _umbla(baza, adancime=3):
	baza = baza.rstrip("/")
	nivel_baza = baza.count("/")
	try:
		for rad, dirs, fisiere in os.walk(baza):
			if rad.count("/") - nivel_baza >= adancime:
				del dirs[:]
			yield rad, dirs, fisiere
	except Exception:
		return


def op_memorie(ctx, args):
	parti = ["Memorie:\n" + _citeste("/proc/meminfo", 4096).strip()]
	masura = ctx.get("memorie_driver")
	if masura is None:
		try:
			from Components import HdsMemorieDriver
			masura = HdsMemorieDriver.masoara()
		except Exception as e:
			masura = None
			parti.append("Memoria decodorului: (nu se poate masura: %s)" % type(e).__name__)
	if masura:
		parti.append("Memoria decodorului: " + str(masura))
	return Rezultat(0, text="\n\n".join(parti))


# The watchdog log (hds-watchdog.py, Components/HdsPaznic.CALE_JURNAL) stays in /home/root, not in the logs
# folder: op logs shows it in the list, and op log reads it by its name (and with "from byte"), like the others (ticket
# 430032, 15.11.2026: watchdog startups and exit requests could not be read; TODO 15.11 10:50, RFU). Only this file:
# the rest of /home/root remains outside.
JURNAL_PAZNIC = "hds-watchdog.log"


def _caleJurnalPaznic(ctx, baza):
	"""Watchdog log path: ctx["jurnal_paznic"] (probes); with the standard logs folder, HdsPaznic.CALE_JURNAL; with a
	test folder (ctx["jurnale"]), the file next to it, as on the receiver (/home/root/logs -> /home/root)."""
	if "jurnal_paznic" in ctx:
		return ctx["jurnal_paznic"]
	if baza == CALE_JURNALE:
		try:
			from Components.HdsPaznic import CALE_JURNAL
			return CALE_JURNAL
		except Exception:
			pass
	return os.path.join(os.path.dirname(baza.rstrip("/\\")), JURNAL_PAZNIC)


def _jurnalDinRam(text):
	"""The last rows of the interface log are in RAM (Tools/HdsJurnalInterfata.py): in the file before it is read."""
	if "logs" not in text and "hds-interfata" not in text:
		return
	try:
		from Tools.HdsJurnalInterfata import pe_disc
		pe_disc()
	except Exception:
		pass


def op_jurnale(ctx, args):
	baza = ctx.get("jurnale", CALE_JURNALE)
	_jurnalDinRam("logs")
	randuri = []
	try:
		nume_vazute = sorted(os.listdir(baza))
		for nume in nume_vazute:
			cale = os.path.join(baza, nume)
			if os.path.isfile(cale):
				randuri.append("%10d  %s" % (os.path.getsize(cale), nume))
	except Exception as e:
		return Rezultat(1, text="(nu se poate citi dosarul jurnalelor: %s)" % type(e).__name__)
	paznic = _caleJurnalPaznic(ctx, baza)
	if JURNAL_PAZNIC not in nume_vazute and os.path.isfile(paznic) and not os.path.islink(paznic):
		randuri.append("%10d  %s" % (os.path.getsize(paznic), JURNAL_PAZNIC))
	return Rezultat(0, text="\n".join(randuri) or "(niciun jurnal)")


# Logs written by the image (hds-*.log and their rotations, messages): when missing, "does not exist yet" (0.7.7, ticket
# 683170, TODO 16.11 00:10: seq 1 automatically requests hds-caderi.log, which is missing on a receiver without any crashes,
# and the response "(unknown log)" made the operator think they got the name wrong).
_JURNAL_IMAGINE = re.compile(r"^(?:hds-[a-z0-9-]+\.log|messages)(?:\.[0-9]{1,2})?$")


def _textJurnalLipsa(nume, cale):
	"""Response of op log when the file is unreadable: "does not exist yet" for a missing image log; "unknown" for
	another name (with the advice op logs, which gives the list) and when the name is something other than a file
	(a folder, a link to outside)."""
	if os.path.lexists(cale):
		return "(jurnal necunoscut)"
	if _JURNAL_IMAGINE.match(nume):
		return "(jurnalul nu exista inca: %s)" % nume
	return "(jurnal necunoscut: %s; op jurnale da lista)" % nume


def op_jurnal(ctx, args):
	nume = args[0]
	randuri = int(args[1]) if len(args) > 1 and args[1] else 500
	randuri = max(1, min(randuri, MAX_RANDURI_JURNAL))
	baza = ctx.get("jurnale", CALE_JURNALE)
	_jurnalDinRam(nume)
	# Only a file directly from the logs folder (realpath, no symbolic links to outside).
	cale = os.path.join(baza, nume)
	try:
		real = os.path.realpath(cale)
		if os.path.dirname(real) != os.path.realpath(baza) or not os.path.isfile(real):
			real = None
		if real is None and nume == JURNAL_PAZNIC:
			# Watchdog log, next to the logs folder (JURNAL_PAZNIC): only its file, no links.
			paznic = _caleJurnalPaznic(ctx, baza)
			if os.path.isfile(paznic) and not os.path.islink(paznic):
				real = os.path.realpath(paznic)
		if real is None:
			return Rezultat(1, text=_textJurnalLipsa(nume, cale))
	except Exception:
		return Rezultat(1, text="(jurnal necunoscut)")
	de_la = _deLa(args, 2)
	if de_la is not None:
		# "from byte" (row AS16): the first `randuri` rows from there (no number: all, at most
		# MAX_RANDURI_JURNAL), with the top row stating where the next request continues
		if not (len(args) > 1 and args[1]):
			randuri = MAX_RANDURI_JURNAL
		marime = os.path.getsize(real)
		rez = _bucataDeLa(real, nume, de_la, marime)
		if rez.cod_iesire != 0:
			return rez
		cap, _sep, text = rez.text.partition("\n")
		primele = text.split("\n")[:randuri]
		lungime = len("\n".join(primele).encode("utf-8", "replace"))
		if len(primele) < len(text.split("\n")):
			lungime += 1
			cap = _capBucata(de_la, lungime, marime)
		return Rezultat(0, text="%s\n%s" % (cap, "\n".join(primele)))
	# File tail, not the beginning (ticket 252913: hds-interfata.log is 1.5 MB on SF8008 and it was returning the middle).
	text = _citesteCoada(real, COADA_MAX)
	if not text and os.path.getsize(real) > 0:
		return Rezultat(1, text=_("Eroare de citire: jurnalul anunțat ca nevid nu a dat date. Încearcă din nou."))
	ultimele = text.splitlines()[-randuri:]
	return Rezultat(0, text="\n".join(ultimele))


def op_dmesg(ctx, args):
	randuri = int(args[0]) if args and args[0] else 500
	randuri = max(1, min(randuri, MAX_RANDURI_JURNAL))
	cod, text = _ruleaza(["dmesg"])
	return Rezultat(cod, text="\n".join(text.splitlines()[-randuri:]))


def op_procese(ctx, args):
	baza = ctx.get("proc", "/proc")
	randuri = []
	try:
		for nume in sorted(os.listdir(baza), key=lambda n: int(n) if n.isdigit() else 0):
			if not nume.isdigit():
				continue
			comm = _citeste(os.path.join(baza, nume, "comm"), 128).strip()
			if comm:
				randuri.append("%6s  %s" % (nume, comm))
	except Exception as e:
		return Rezultat(1, text="(nu se pot citi procesele: %s)" % type(e).__name__)
	return Rezultat(0, text="\n".join(randuri))


def op_setari(ctx, args):
	"""Complete settings for diagnostics, with access data masked before the response."""
	cale = ctx.get("settings", "/etc/enigma2/settings")
	text = _citeste(cale, RASPUNS_MAX)
	if len(text.encode("utf-8", "replace")) > RASPUNS_MAX:
		# At the cap, it cuts at the end of the last full row.
		text = text.rpartition("\n")[0]
	# Full rows, with the line ending "\n" (and files written with CRLF).
	text = "\n".join(text.splitlines())
	return Rezultat(0, text=mascheaza(text) or "(fisierul de setari e gol)")


def op_captura(ctx, args):
	"""Video with default OSD; osd requests menus, video requests the movie. Both cleaned locally."""
	if args not in ([], ["osd"], ["video"]):
		return Rezultat(1, text=_("Mod de captură invalid. Folosește captura fără argument, cu osd sau cu video."))
	faca = ctx.get("captura")
	if faca is None:
		return Rezultat(1, text="(captura nu e disponibila)")
	# Only the decoder plane contains the TV app's movie. Never capture the browser UI.
	# Explicit OSD and video requests keep their original semantics.
	video = ctx.get("video_youtube") if not args else None
	frame = video() if video else None
	if args == ["video"] or frame:
		octeti = faca(numai_video=True)
		if frame and video() != frame:
			return Rezultat(1, text="(captura nu s-a putut face acum)")
	else:
		octeti = faca(cu_imagine=False) if args else faca()
	if not octeti:
		return Rezultat(1, text="(captura nu s-a putut face acum)")
	if isinstance(octeti, str):
		# Tool refusal (interface not ready): its text.
		return Rezultat(1, text=octeti)
	from Components.HdsAsistentaControl import CapturaEchipa
	if not isinstance(octeti, CapturaEchipa):
		from Components.HdsCapturi import N_, _t
		return Rezultat(1, text=_t(N_("Captura pentru asistență nu a fost curățată local.")))
	if len(octeti) > CAPTURA_MAX:
		return Rezultat(1, text="(captura prea mare)")
	from Components.HdsCapturi import felPoza, N_, _t
	tip = felPoza(octeti)
	if not tip:
		return Rezultat(1, text=_t(N_("(captura nu este JPG sau PNG)")))
	return Rezultat(0, octeti=octeti, tip=tip)


def op_hbbtv(ctx, args):
	"""Application and key status, read via the enigma2 thread provider."""
	citeste = ctx.get("hbbtv")
	stare = citeste() if citeste is not None else None
	if stare is None:
		return Rezultat(1, text=_("Starea HbbTV nu este disponibilă acum."))
	return Rezultat(0, text=json.dumps(stare, ensure_ascii=False, sort_keys=True))


def op_ecran(ctx, args):
	"""Top screen text (stack, lists with selected row, settings, texts), so the team can navigate menus without pictures
	(Components/HdsAsistentaControl.textEcran), just like on the TV; text passes through the filter below."""
	citeste = ctx.get("ecran")
	if citeste is None:
		return Rezultat(1, text="(ecranul nu se poate citi)")
	text = citeste()
	if text is None:
		return Rezultat(1, text="(ecranul nu a raspuns la timp)")
	return Rezultat(0, text=text)


def op_taste_om(ctx, args):
	"""Copy from the Enigma2 ring, without touching widgets in the support thread."""
	from Components.HdsTaste import ultimele
	return Rezultat(0, text=json.dumps({"taste": ultimele()}, ensure_ascii=False))


def op_taste(ctx, args):
	"""Report dispatched keys. Screen text is available separately through op_ecran."""
	from Components import HdsAsistentaControl as C
	lista, greseli = C.imparteTaste(args[0])
	if greseli:
		return Rezultat(1, text="(taste necunoscute: %s)" % " ".join(greseli[:10]))
	if not lista:
		return Rezultat(1, text="(nicio tasta in cerere)")
	apasa = ctx.get("taste")
	if apasa is None:
		return Rezultat(1, text="(tastele nu se pot trimite)")
	rez = apasa(lista)
	if rez is None:
		return Rezultat(1, text="(receptorul nu a terminat tastele la timp)")
	cod, text = rez
	return Rezultat(cod, text=text)


def op_text(ctx, args):
	"""Text written in the open field (on-screen keyboard or setting row in text mode); refused on private
	screens and fields."""
	scrie = ctx.get("text")
	if scrie is None:
		return Rezultat(1, text="(textul nu se poate scrie)")
	rez = scrie(args[0])
	if rez is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	cod, text = rez
	return Rezultat(cod, text=text)


def op_mesaj(ctx, args):
	"""A message written on the TV screen; the user clearly sees it comes from HD Satelit. In standby (ticket AS351,
	02.12.2026: the response said "shown on screen" on a turned-off screen) the message waits for standby exit, and after
	the session ends, like in conclusions (Screens/HdsAsistentaSemn, MESAJELE IN STANDBY), and the response states it: ctx["mesaj"]
	then returns "standby"; any other response (None) = shown, as before."""
	arata = ctx.get("mesaj")
	text = args[0]
	if arata is None:
		return Rezultat(1, text="(mesajul nu se poate arata)")
	if arata(text) == "standby":
		return Rezultat(0, text="in standby, nevazut: mesajul e pastrat si se arata cand receptorul iese din standby "
			"(si dupa sfarsitul asistentei, ca la concluzii): " + text)
	return Rezultat(0, text="mesaj aratat pe ecran: " + text)


def rezultatIntrebareConfirmata(raspuns):
	"""Apply the normal output filters when a confirmed reply outlasts the worker."""
	cod, text = raspuns
	return Rezultat(cod, text=_taie(mascheaza(text)))


def op_intrebare(ctx, args):
	"""A question on the TV and in the support web page (0.7.7, TODO 16.11 01:10): TEXT, then variants ("Yes|No|Don't know", 2-4;
	without them No / Yes, with No selected) and seconds (30-300, default 180). From 0.7.8 "*" in variants also requests the
	user's written response ("*" alone: only that; "Yes|No|*": variants and "Write response"; while writing, at most 120 s extra).
	Waits for the user's response on the session thread (ctx["stop"] stops it) and gives it to the team: code 0 "response: Yes ..."
	or 'written response: "..."', code 1 when it didn't come (timeout, EXIT, support stop, standby). Screen handling is done
	by ctx["intrebare"] (Screens/HdsAsistentaSemn._intrebare)."""
	intreaba = ctx.get("intrebare")
	if intreaba is None:
		return Rezultat(1, text="(intrebarea nu se poate arata)")
	rez = intreaba(args[0], args[1] if len(args) > 1 else "", args[2] if len(args) > 2 else "", ctx.get("stop"))
	if not rez:
		return Rezultat(1, text="(receptorul nu a raspuns)")
	cod, text = rez
	return Rezultat(cod, text=text)


def op_concluzii(ctx, args):
	"""Team conclusions at the end of support (what we found and what we did): kept on the receiver and shown in a window
	that stays until OK, then once at the end of the session, with thanks. The response does not repeat the text."""
	pune = ctx.get("concluzii")
	if pune is None:
		return Rezultat(1, text="(concluziile nu se pot arata)")
	semne = pune(args[0])
	if not semne:
		return Rezultat(1, text="(concluzii goale)")
	return Rezultat(0, text="concluzii aratate pe ecran: %d semne" % int(semne))


def op_canal(ctx, args):
	"""Open channel: service, PIDs, transponder (frequency, polarization, rate), tuner and signal, as
	in Channel Information; and access module rows (mask hides only passwords)."""
	citeste = ctx.get("canal")
	if citeste is None:
		return Rezultat(1, text="(canalul nu se poate citi)")
	text = citeste()
	if text is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	return Rezultat(0, text=text)


def op_jurnal_modul(ctx, args):
	"""Single attempt on the request thread. Does not accept paths, modules, or remote commands."""
	from Components.HdsDiagnosticAcces import proba_jurnal
	cod, text = proba_jurnal(ctx["canal_ecm"], ctx["reporneste_ecm"], ctx["stop"])
	return Rezultat(cod, text=text)


def op_flux(ctx, args):
	"""Stream currently captured on the open channel tuner, from received tables (PAT, current SDT, current NIT), not from
	lamedb: TSID, ONID, network, orbital position from the delivery descriptor, first services (Components/HdsAsistentaFlux;
	TODO 14.11 19:42). Read-only: the user's channel does not change. Only the demux and reference come from the enigma2 thread
	(ctx["flux"]); filter reading (at most HdsAsistentaFlux.TERMEN_S) is done here, on the session thread. With
	arguments (POSITION FREQUENCY POL [RATE]; TODO 15.11 01:55): on a FREE tuner tuned to the requested transponder (ctx["flux_tp"],
	on the enigma2 thread), without changing the user's channel; the tuner is released after reading
	(ctx["flux_tp_elibereaza"]) and automatically, after HdsAsistentaFlux.PAZA_S. Without a free tuner: clear response, nothing changed."""
	from Components import HdsAsistentaFlux as F
	cerut, motiv = F.cerere_din_argumente(args)
	if motiv:
		return Rezultat(1, text=motiv)
	if cerut is not None:
		ia_tp = ctx.get("flux_tp")
		if ia_tp is None:
			return Rezultat(1, text="(fluxul pe un transponder ales nu se poate citi pe acest receptor)")
		param = ia_tp(cerut)
		try:
			if param is None:
				return Rezultat(1, text="(receptorul nu a raspuns la timp)")
			if param.get("eroare"):
				return Rezultat(1, text=param["eroare"])
			cod, text = F.citesteText(param, sursa=ctx.get("flux_sursa"), termen=ctx.get("flux_termen", F.TERMEN_S))
		finally:
			elibereaza = ctx.get("flux_tp_elibereaza")
			if elibereaza is not None:
				elibereaza()
		return Rezultat(cod, text=text)
	ia = ctx.get("flux")
	if ia is None:
		return Rezultat(1, text="(fluxul nu se poate citi pe acest receptor)")
	param = ia()
	if param is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	cod, text = F.citesteText(param, sursa=ctx.get("flux_sursa"), termen=ctx.get("flux_termen", F.TERMEN_S))
	return Rezultat(cod, text=text)


def op_transpondere(ctx, args):
	"""Transponders from the channel list (lamedb), only their section, possibly of a single satellite (namespace)."""
	from Components import HdsAsistentaControl as C
	cale = ctx.get("lamedb", "/etc/enigma2/lamedb")
	text = _citeste(cale, 8 * 1024 * 1024, lista=True)
	return Rezultat(0, text=C.transpondere(text, args[0] if args and args[0] else None))


def _cuControl(ctx, nume, *a):
	"""Run control tool `nume` from ctx (only at level B). -> Result."""
	f = ctx.get(nume)
	if f is None:
		return Rezultat(1, text="(%s nu se poate face pe acest receptor)" % nume)
	rez = f(*a)
	if rez is None:
		return Rezultat(1, text="(receptorul nu a raspuns la timp)")
	cod, text = rez
	return Rezultat(cod, text=text)


def referinta_din_buchete(ctx, referinta):
	"""PRT9 (0.8.0): an IPTV reference as the team sees it (line account *** after mask, in bouquets and channel output)
	becomes the real one from the receiver's bouquets, so op zap starts the channel without the full address (AS188,
	24.11.2026: agent bypassed via /api/zap). Without a unique pair it returns None; asterisks do not reach the player."""
	if "***" not in referinta:
		return referinta
	cautata = referinta.strip()
	# The part before the first *** is unchanged by masking: only rows that have it pass through mask (large bouquets).
	inceput = cautata.split("***", 1)[0]
	campuri = cautata.split(":", 10)
	identitate = ":".join(campuri[:10]) + ":" if len(campuri) == 11 else None
	exacte, dupa_id = set(), set()
	dosar = ctx.get("buchete") or os.path.dirname(ctx.get("lamedb", "/etc/enigma2/lamedb"))
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return None
	for n in nume:
		if not n.endswith((".tv", ".radio")):
			continue
		text = _citeste(os.path.join(dosar, n), 8 * 1024 * 1024)
		for rand in (text or "").splitlines():
			if not rand.startswith("#SERVICE "):
				continue
			adevarata = rand[len("#SERVICE "):].strip()
			if "***" in adevarata:
				continue
			if identitate and adevarata.startswith(identitate):
				dupa_id.add(adevarata)
			if inceput in rand and (mascheaza(adevarata).strip() == cautata or
					mascheaza(rand)[len("#SERVICE "):].strip() == cautata):
				exacte.add(adevarata)
	potriviri = exacte or dupa_id
	return next(iter(potriviri)) if len(potriviri) == 1 else None


def op_zap(ctx, args):
	"""Starts the channel with the given reference (as from the channel list); an IPTV reference with *** is taken from bouquets."""
	referinta = referinta_din_buchete(ctx, args[0])
	if referinta is None:
		return Rezultat(1, text=_("The masked channel reference was not found uniquely in the bouquets. No channel was changed."))
	return _cuControl(ctx, "zap", referinta)


def op_imagine_vie(ctx, args):
	secunde = int(args[0]) if args else 5
	dupa = int(args[1]) if len(args) > 1 else 0
	from Components.HdsAsistentaControl import imagineVieCuRezerva
	observa = ctx.get("imagine_vie")
	if observa is None:
		return _cuControl(ctx, "imagine_vie", secunde, dupa)
	return _cuControl({"imagine_vie": lambda s, d: imagineVieCuRezerva(observa, s, d)},
		"imagine_vie", secunde, dupa)


def op_reporneste(ctx, args):
	"""Restarts the interface or the entire receiver, with an on-screen announcement; the session continues after restart (its status
	file)."""
	return _cuControl(ctx, "reporneste", args[0])


def op_setare_scrie(ctx, args):
	"""A setting written directly (key and value as in the settings file), any config key (ASZ6, RULE 0), via the
	config object, with its effects."""
	return _cuControl(ctx, "setare", args[0], args[1] if len(args) > 1 else "")


TERMEN_OPKG_S = 300
TERMEN_PAS_OPKG_S = 120


def _treciPeRezerva(ctx, text):
	"""After an opkg update with an error code: if the external feed list from moneasoftware.com has failed, the source switches to
	the backup server (Components/HdsPluginuriExterne.dupa_update). True when it switched. Does not raise exceptions."""
	try:
		try:
			from Components import HdsPluginuriExterne as X
		except ImportError:  # probes on PC
			import HdsPluginuriExterne as X
		return bool(X.dupa_update((text or "").splitlines(), ctx.get("radacina", "/")))
	except Exception as e:
		print("[HdsAsistentaBroker] rezerva feedului extern: %r" % (e,))
		return False


# Keep opkg running past the response deadline. A temporary file avoids SIGPIPE
# if the interface exits, and a later call reaps the process.
_OPKG_LASATE = []
_IMAGINE_RAND = re.compile(r"^(?:Installing|Upgrading|Downgrading|Removing)\s+([A-Za-z0-9][A-Za-z0-9+._-]*)", re.M)
STATUS_OPKG = "/var/lib/opkg/status"


def _ruleazaOpkg(argv, termen=TERMEN_S, limita=RASPUNS_MAX):
	"""Like _run, for opkg: output to a temporary file (not pipe), opkg in its own session and no signal at timeout
	(then code 124 and output so far; process is collected at a subsequent call). -> (cod_iesire, text)."""
	import tempfile
	for p in list(_OPKG_LASATE):
		if p.poll() is not None:
			_OPKG_LASATE.remove(p)
	try:
		f = tempfile.TemporaryFile(prefix="hds-asistenta-opkg-")
	except OSError as e:
		_eroareFD(e)
		if getattr(e, "errno", None) in (24, 23):
			return 127, _("Nu sunt descriptori disponibili; inventarul anterior rămâne în jurnal.")
		# Even with no log space, we don't proceed to _run: it would halt opkg at term.
		f = None
	try:
		from Components import HdsPachete
		lista = HdsPachete.ListaOpkg(argv)      # COR2412A: opkg works on a list beside the good one
		comanda = lista.incepe()
	except Exception as e:
		print("[HdsAsistentaBroker] lista opkg alaturata: %s" % type(e).__name__)      # in place, as until now
		lista, comanda = None, argv
	try:
		try:
			p = subprocess.Popen(_prioritate(comanda), stdout=f if f is not None else subprocess.DEVNULL,
				stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
				env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}, start_new_session=True)
		except Exception as e:
			_eroareFD(e)
			if lista is not None:
				lista.incheie(None)
			return 127, "(nu se poate porni %s: %s)" % (argv[0], type(e).__name__)
		try:
			cod = p.wait(timeout=termen)
		except subprocess.TimeoutExpired:
			_OPKG_LASATE.append(p)
			cod = 124
			if lista is not None:
				HdsPachete.incheie_dupa(lista, p)
		else:
			if lista is not None:
				lista.incheie(cod)
		# pread does not move the position shared with opkg (which may still be writing, after timeout).
		if f is None:
			date = b"(opkg: iesire indisponibila, nu s-a putut crea fisierul temporar)"
		elif hasattr(os, "pread"):
			date = os.pread(f.fileno(), limita + 1, 0)
		else:
			f.seek(0)
			date = f.read(limita + 1)
		text = date.decode("utf-8", "replace")
	finally:
		if f is not None:
			f.close()
	if cod == 124:
		text += ("\n(opkg lucreaza inca dupa %d s; nu il opresc, ca pachetele sa nu ramana la jumatate. Urmareste cu op "
			"pachete si op jurnal hds-actualizari.log)" % termen)
	else:
		# 0.7.9 (BLD8): packages downloaded by opkg stay in /var/cache/opkg, in RAM; after a real installation they are deleted
		# (only when opkg has exited; at timeout opkg is still working and opens them one by one).
		try:
			from Components import HdsCuratenie
			HdsCuratenie.golesteCacheOpkgDupa(argv)
		except Exception:
			pass
	return cod, text


def _instalateImagine(ctx):
	"""Image packages installed now (enigma2-hdsatelit, hdsatelit-*), from opkg status."""
	rez, nume = set(), ""
	try:
		with open(ctx.get("opkg_status", STATUS_OPKG), "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("Package:"):
					nume = rand.split(":", 1)[1].strip()
				elif rand.startswith("Status:") and _alImaginii(nume):
					st = rand.split(":", 1)[1].split()
					if "not-installed" not in st and "config-files" not in st:
						rez.add(nume)
	except (IOError, OSError):
		pass
	return rez


def _alImaginii(nume):
	return nume == "enigma2-hdsatelit" or nume.startswith("hdsatelit-")


def imagineAtinsa(text, instalate):
	"""Installed image packages that an `opkg --noaction install` would change (Installing/Upgrading/Downgrading/Removing
	rows of opkg 0.10), in order, no repeats."""
	rez = []
	for nume in _IMAGINE_RAND.findall(text or ""):
		if _alImaginii(nume) and nume in instalate and nume not in rez:
			rez.append(nume)
	return rez


def _opkg(ctx, actiune, pachet):
	from Components import HdsAsistentaControl as C
	instalare = actiune in ("install", "reinstall")
	tipar = C.PACHET_INSTALARE if instalare else C.PACHET
	if not tipar.match(pachet or ""):
		return Rezultat(1, text="(nume de pachet nepermis)")
	# Only update and status can be stopped at the deadline.
	ruleaza = ctx.get("opkg", _ruleaza)
	lucreaza = ctx.get("opkg", _ruleazaOpkg)
	feeduri = C.feeduriNoastre(ctx.get("opkg_conf", "/etc/opkg"))
	liste = ctx.get("opkg_liste", "/var/lib/opkg/lists")
	jurnal = []
	if instalare:
		if not C.pachetInFeed(pachet, feeduri, liste):
			cod, text = ruleaza(["opkg"] + _argumenteUpdate(), termen=TERMEN_PAS_OPKG_S, limita=65536)
			jurnal.append("opkg update: cod %s" % cod)
			if cod != 0 and _treciPeRezerva(ctx, text):
				# moneasoftware.com does not respond: external plugin source switched to backup server (same source, same
				# name), so the list is downloaded again, from there (as in Extensions, HdsExtensiiLucru.treciPeRezerva).
				cod, text = ruleaza(["opkg"] + _argumenteUpdate(), termen=TERMEN_PAS_OPKG_S, limita=65536)
				jurnal.append("opkg update (serverul de rezerva): cod %s" % cod)
		if actiune == "reinstall":
			# FAQ1612A: a forced reinstall is checked once with --noaction before it runs.
			argv = ["opkg", "--force-reinstall", "install", pachet]
			ruleaza(["opkg", "--noaction"] + argv[1:], termen=TERMEN_PAS_OPKG_S, limita=65536)
		else:
			# FAB1612C: no plan is consumed here. Run install once and report that process's output.
			argv = ["opkg", "install", pachet]
	else:
		cod, stare = ruleaza(["opkg", "status", pachet], termen=30, limita=65536)
		if "Status:" not in stare or "not-installed" in stare:
			return Rezultat(1, text="(%s nu e instalat)" % pachet)
		argv = ["opkg", "remove", pachet]
	cod, text = lucreaza(argv, termen=TERMEN_OPKG_S, limita=256 * 1024)
	jurnal.append(text.strip())
	if instalare and cod not in (0, 124):
		cod, nota = rezultatInstalare(pachet, cod, text, ruleaza(["opkg", "status", pachet], termen=30, limita=65536)[1])
		if nota:
			jurnal.append(nota)
	return Rezultat(cod, text="\n".join(jurnal))


# OPK6 (AS94, ticket 064444, 21.11.2026): opkg install ServiceApp installed and configured the requested package, but returned 255
# because at the end it resumed the postinst of an old package, left unconfigured (enigma2-plugin-softcams-oscam-emu-pcsc-levi45:
# "ERROR OSCam install script not found"). The request was reported as failed. Now, when opkg returns a code other than 0, the
# result is decided by the status of the requested package (opkg status: "install ok installed"), and others' packages failed at
# configuration are stated separately, on a row, with their message. opkg output remains whole in the
# response. opkg 0.10 (libopkg) rows: pkg_run_script and opkg_configure.
_CAZUT_SCRIPT = re.compile(r'pkg_run_script: package "([^"]+)" (\S+) script returned status (-?\d+)')
_CAZUT_CONFIGURARE = re.compile(r"opkg_configure: (\S+?)\.postinst returned (-?\d+)")
_EROARE_SCRIPT = re.compile(r"^\s*(ERROR\b.*)$", re.M)
# OPK6 round 2: packages installed or updated by this very request (opkg 0.10 rows).
_PUSE_ACUM = re.compile(r"^(?:Installing|Upgrading) (\S+) ", re.M)


def instalatBine(stare):
	"""True when `opkg status <package>` output says "install ok installed" (or hold/user ok installed)."""
	for rand in (stare or "").splitlines():
		if rand.startswith("Status:"):
			cuvinte = rand.split(":", 1)[1].split()
			return len(cuvinte) == 3 and cuvinte[1] == "ok" and cuvinte[2] == "installed"
	return False


def pacheteCazute(text):
	"""[(package, reason)] failed at configuration in opkg output, in order, no repeats."""
	rez = []
	for m in _CAZUT_SCRIPT.finditer(text or ""):
		motiv = "%s cod %s" % (m.group(2), m.group(3))
		if m.group(1) not in [p for p, _m in rez]:
			rez.append((m.group(1), motiv))
	for m in _CAZUT_CONFIGURARE.finditer(text or ""):
		if m.group(1) not in [p for p, _m in rez]:
			rez.append((m.group(1), "postinst cod %s" % m.group(2)))
	return rez


def rezultatInstalare(pachet, cod, text, stare):
	"""(code, note) after an `opkg install package` with code `code` != 0: (0, note) when the requested package is installed and configured
	and only other packages failed; otherwise the code remains and the note says what failed."""
	cazute = pacheteCazute(text)
	mesaje = []
	for m in _EROARE_SCRIPT.findall(text or ""):
		m = m.strip()
		if m not in mesaje:
			mesaje.append(m)
	# "foreign" is only the package NOT put by this request (at AS94 Levi45, left unconfigured from long ago); a dependency put now and
	# failed at configuration leaves the requested plugin without it: installation remains failed.
	puse = set(_PUSE_ACUM.findall(text or "")) | {pachet}
	altele = [(p, m) for p, m in cazute if p not in puse]
	ale_cererii = [(p, m) for p, m in cazute if p in puse]
	parti = ", ".join("%s (%s)" % (p, m) for p, m in ale_cererii + altele)
	if mesaje:
		parti += ("; " if parti else "") + "mesaje: " + " | ".join(mesaje[:5])
	# Only when another package actually failed at configuration: a requested package already installed, whose update didn't work
	# (download failed), still has "install ok installed" and remains failed.
	if altele and not ale_cererii and instalatBine(stare):
		return 0, ("(%s e instalat si configurat; codul %d al lui opkg vine de la alte pachete, cazute la configurare: %s)"
			% (pachet, cod, parti))
	if parti:
		return cod, "(%s nu s-a instalat bine; cazute la configurare: %s)" % (pachet, parti)
	return cod, ""


def op_instaleaza(ctx, args):
	"""A package from the receiver's configured sources (opkg install); reinstall uses the same opkg process, without
	the generic command limit."""
	actiune = "reinstall" if len(args) > 1 and args[1] == "reinstaleaza" else "install"
	rez = _opkg(ctx, actiune, args[0])
	refresh = ctx.get("reincarca_pluginuri")
	if rez.cod_iesire == 0 and refresh is not None:
		try:
			refresh()
		except Exception as exc:
			# The install already succeeded even if the GUI is unavailable.
			_jurnal("plugin refresh: %s" % exc)
	return rez


def op_dezinstaleaza(ctx, args):
	"""An installed package (opkg remove)."""
	return _opkg(ctx, "remove", args[0])


def op_repara_actualizarea(ctx, args):
	"""Finish a half-completed update (0.7.5, JAK, TODO 13.11 11:20): quick menu update on the enigma2 thread
	(Screens/HdsAsistentaSemn._reparaActualizarea): signed search also targets remaining half-installed image packages
	(enigma2-hdsatelit, hdsatelit-*), which opkg receives with --force-reinstall; then interface restart. From
	0.7.8 (RPR8) it is "Repair image" (HdsActualizari.reparaImaginea): also image packages with deleted files, same
	version, from the signed feed. No opkg command issued by the team and nothing typed by a human."""
	return _cuControl(ctx, "repara_actualizarea")


def op_repara_buchetele(ctx, args):
	"""Same local recovery as at boot, only with full control."""
	return _cuControl(ctx, "repara_buchetele")


# ---------------------------------------------------------------- A shell command and writing a file (HIS1)
# Coordinator, 22.11.2026 (assistants 725736 and 582951): a Python fix is applied IN PLACE, in session, without a
# package from feed: op "command" runs a shell command on the receiver (with the required timeout, the entire
# output, stdout and stderr together, exit code), while op "write" puts a small file (content in base64, from
# a single request). The only safeguard kept (RULE 0, Eduard 21.11.2026: do not write to boot partitions and
# do not brick the receiver via assistant): flash image writing tools (ofgwrite and others) and raw writing to
# boot devices (eMMC, NAND, UBI) or to /boot. It's a safety net for mistakes, not a wall: the rest works.
# Writing a 512 MiB swap file to slow USB storage alone can take over a minute.
TERMEN_COMANDA_S = 120
# how much of the output is kept (the rest is counted; the response says how much there was): one third of the response,
# because upon decoding an invalid byte becomes U+FFFD (3 bytes) and the text must fit entirely.
IESIRE_COMANDA_MAX = (RASPUNS_MAX - 64 * 1024) // 3
CALE_SHELL = "/bin/sh"
PATH_COMANDA = "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin"
DOSAR_COPII = "/home/root/hds-asistenta-copii"
# at timeout: SIGTERM, then after so many seconds SIGKILL to the group.
ASTEPTARE_TERM_S = 2
# the working file of a write operation (next to target, unique name from mkstemp): .<name>.hds-nou-XXXX
PREFIX_NOU = ".hds-nou-"
_UNELTE_FLASH = re.compile(r"(?i)(?<![\w.-])(?:ofgwrite\w*|nandwrite|flash_erase(?:all)?|flashcp|mtd_debug|flash_unlock|"
	r"flash_lock|ubiformat|ubiupdatevol|ubirmvol|ubimkvol)(?![\w.-])")
# ASP7: only internal memory (mmcblk, mtd, ubi) and /dev/root; a /dev/disk/by-* link is resolved first (_faraLegaturi)
# and stops only when it leads to one of these (USB sticks and disks can be written).
_DISPOZITIV_PORNIRE = r"/dev/(?:mmcblk\d+(?:p\d+|boot\d+|rpmb)?|mtd\w*|ubi\w*|root)(?![\w.-])"
_LEGATURA_DISC = re.compile(r"/dev/disk/by-[^\s'\";&|]+")


def _faraLegaturi(text, realpath=None):
	"""The text with every /dev/disk/by-... replaced with the location it points to (os.path.realpath)."""
	realpath = realpath or os.path.realpath
	return _LEGATURA_DISC.sub(lambda m: realpath(m.group(0)), text)
_SCRIERE_BRUTA = re.compile(r"(?i)(?:\bof=\s*['\"]?|>\s*['\"]?)" + _DISPOZITIV_PORNIRE + r"|"
	r"(?<![\w.-])(?:mkfs\S*|mke2fs|mkswap|wipefs|blkdiscard|tune2fs|resize2fs|sgdisk|gdisk|cfdisk|fdisk|sfdisk|parted)"
	r"(?![\w.-])[^;&|\n]*" + _DISPOZITIV_PORNIRE)
# Match the entire command segment: -L changes the label and -l can accompany writes.
# FAM1612I (AS1033): also the forms assistants type: an environment prefix (LC_ALL=C), a loop or if body
# (do/then/else) and the listing saved to an ordinary file (> /tmp/x, >> /tmp/x). A redirect target under
# /dev (except /dev/null), /boot, or written with //, /./ or .. is never part of the read, so such a segment still reaches the write checks.
_REDIRECT_CITIRE = (r"(?:[ \t]*(?:2>(?:[ \t]*/dev/null|&1)|[12]?>>?[ \t]*(?:/dev/null(?![\w./-])|"
	r"(?![^\s;&|<>'\"]*(?:\.\.|//|/\./|dev/|boot(?![\w.-])))[^\s;&|<>'\"]+)))*")
_CITIRE_TUNE2FS = re.compile(r"(?:^|(?<=[;&|\n]))[ \t]*(?:(?:do|then|else)[ \t]+)?(?:[A-Za-z_]\w*=[^\s;&|<>]*[ \t]+)*"
	r"(?:(?:/usr)?/s?bin/)?tune2fs[ \t]+-l[ \t]+"
	r"(['\"]?)" + _DISPOZITIV_PORNIRE + r"\1" + _REDIRECT_CITIRE + r"[ \t]*(?=$|[;&|\n])")
_TABEL = re.compile(r"(?i)(?<![\w.-])(?:fdisk|sfdisk|parted|gdisk|sgdisk)(?![\w.-])")
# fdisk / sfdisk / parted only read with these flags (AS103: sfdisk -l on stick and disk).
_CITIRE_TABEL = re.compile(r"(?i)(?:^|\s)(?:-l|--list|-d|--dump|-s|--show-size|-J|--json|-V|--verify|print)(?:\s|$)")
_SCRIERE_BOOT = re.compile(r"(?:>\s*['\"]?/boot(?:/|\s|$|['\"]))|"
	r"(?<![\w.-])(?:cp|mv|rm|tee|install|ln|touch|truncate|rsync|tar|unzip|mkdir|rmdir|chmod|chown|sed\s+-i\S*)(?![\w.-])"
	r"[^;&|\n]*\s['\"]?/boot(?:/|\s|$|['\"])")


def _scriereBoot(text):
	"""Separate input files from write targets; copying a file out of /boot is a read."""
	import shlex
	def boot(value):
		return value == "/boot" or value.startswith("/boot/")
	if re.search(r">\s*['\"]?/boot(?:/|\s|$|['\"])", text):
		return True
	try:
		words = shlex.split(text)
	except ValueError:
		return bool(_SCRIERE_BOOT.search(text))
	commands = ("cp", "mv", "rm", "tee", "install", "ln", "touch", "truncate", "rsync", "tar", "unzip",
		"mkdir", "rmdir", "chmod", "chown", "sed")
	for index, word in enumerate(words):
		command = os.path.basename(word)
		if command not in commands:
			continue
		args = words[index + 1:]
		if command in ("cp", "install", "ln", "rsync"):
			for i, arg in enumerate(args):
				if command == "rsync" and arg.startswith(("--backup-dir=", "--temp-dir=")) and boot(arg.split("=", 1)[1]):
					return True
				if arg in ("-t", "--target-directory") and i + 1 < len(args):
					return boot(args[i + 1])
				if arg.startswith("--target-directory="):
					return boot(arg.split("=", 1)[1])
			operands = [x for x in args if not x.startswith("-")]
			return bool(operands and boot(operands[-1]))
		if command == "sed":
			return any(x.startswith("-i") or x.startswith("--in-place") for x in args) and any(boot(x) for x in args)
		if command == "tar":
			flags = "".join(x.lstrip("-") for x in args if x.startswith("-") and not x.startswith("--"))
			if args and not args[0].startswith(("-", "/")):
				flags += args[0]
			writing = any(c in flags for c in "cruA") or any(x in args for x in ("--create", "--append", "--update", "--concatenate"))
			extracting = "x" in flags or "--extract" in args or "--get" in args
			for i, arg in enumerate(args):
				if writing and re.match(r"^-?[a-zA-Z]*f/boot(?:/|$)", arg):
					return True
				if extracting and arg.startswith("-C") and boot(arg[2:]):
					return True
				if (writing and (arg == "--file" or (arg.startswith("-") or i == 0) and "f" in arg)) or \
						(extracting and arg in ("-C", "--directory")):
					if i + 1 < len(args) and boot(args[i + 1]):
						return True
				if writing and arg.startswith("--file=") or extracting and arg.startswith("--directory="):
					if boot(arg.split("=", 1)[1]):
						return True
			return False
		if command == "unzip":
			if any(x in args for x in ("-l", "-t", "-v", "-Z", "-p")):
				return False
			return any(arg == "-d" and i + 1 < len(args) and boot(args[i + 1]) or arg.startswith("-d") and boot(arg[2:])
				for i, arg in enumerate(args))
		# mv removes its source; these commands modify every named operand.
		return any(boot(arg) for arg in args)
	return False


# AVH0112A (assistance AS348, 01.12.2026): image writing tools are searched only in programs that actually start, not
# anywhere in the text. Previously, a read like `grep -n ofgwrite file` was refused just because it had the tool name
# in the text (AS348 had to remove the word from grep). Now the text is split, respecting quotes, into simple commands
# (after |, ||, &, &&, ;, newline, parentheses; # comments are skipped), and from each, the starting program is taken:
# after assignments (X=1), redirections (> f, 2>&1), shell words (if, then, do, !, {) and wrappers (nohup,
# setsid, exec, env, timeout N, nice, busybox, xargs, chroot DIR, flock F...), with the path removed (/usr/bin/ofgwrite
# = ofgwrite). It also searches in $(...) and `...` (and in double quotes), in strings given to sh/bash -c, su -c,
# flock -c, env -S and eval, and in the command after find -exec. The image writing stop remains ("let's not
# break the user's receiver"): when it cannot be known what starts (a program from a variable or substitution, a
# shell reading its commands from a file or input, a python/perl interpreter, `. file`) or the text cannot be read
# safely (unclosed quotes, too deep), it is judged by the full text, as before.
_RE_UNEALTA_FLASH = re.compile(r"(?i)(?:ofgwrite\w*|nandwrite|flash_erase(?:all)?|flashcp|mtd_debug|flash_unlock|"
	r"flash_lock|ubiformat|ubiupdatevol|ubirmvol|ubimkvol)\Z")
_RE_ATRIBUIRE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
_CUVINTE_SHELL = frozenset(("!", "{", "}", "then", "do", "else", "elif", "if", "while", "until"))
# wrappers: their options that require a value and how many arguments they have before the program (timeout DURATION, chroot DIR).
_INVELITORI = {
	"nohup": ((), 0), "setsid": ((), 0), "time": ((), 0), "exec": (("-a",), 0), "builtin": ((), 0),
	"busybox": ((), 0), "doas": (("-u", "-C"), 0), "unbuffer": ((), 0), "catchsegv": ((), 0), "command": ((), 0),
	"env": (("-u", "--unset", "-C", "--chdir", "-S", "--split-string"), 0),
	"nice": (("-n", "--adjustment"), 0),
	"ionice": (("-c", "--class", "-n", "--classdata"), 0),
	"timeout": (("-s", "--signal", "-k", "--kill-after"), 1),
	"xargs": (("-n", "-I", "-i", "-d", "-L", "-l", "-P", "-s", "-a", "-E", "-e", "--max-args", "--replace", "--delimiter",
		"--max-lines", "--max-procs", "--max-chars", "--arg-file", "--eof"), 0),
	"flock": (("-w", "--timeout", "-E", "--conflict-exit-code"), 1),
	"stdbuf": (("-i", "-o", "-e"), 0),
	"chroot": (("--userspec", "--groups"), 1),
	"taskset": ((), 1),
	"chrt": ((), 1),
	"strace": (("-o", "-e", "-p", "-s", "-u", "-E"), 0),
	"ltrace": (("-o", "-e", "-p", "-s", "-u"), 0),
	"sudo": (("-u", "-g", "-C", "-h", "-p"), 0),
}
# the string after these options is a command (sh -c "...", su -c "...", flock F -c "...", env -S "...")
_OPTIUNI_COMANDA = {"su": ("-c", "--command"), "flock": ("-c", "--command"), "env": ("-S", "--split-string")}
_SHELLURI = frozenset(("sh", "bash", "ash", "dash", "ksh", "zsh", "hush", "mksh"))
# programs whose code is not visible here: judged by the full text.
_OPACE = frozenset(("python", "python2", "python3", "perl", "lua", "node", ".", "source"))
# awk usually reads (`awk '/x/' file`); only a program that can start commands (system(), | getline, print | "...")
# is judged by its text.
_AWK = frozenset(("awk", "gawk", "mawk", "nawk"))
_RE_AWK_PORNESTE = re.compile(r"system\s*\(|\|")
_COD = "\0cod:"   # the text of an awk program that can start commands.
_ADANCIME_MAXIMA = 8
_NESTIUT = "\0?"   # a program for which it cannot be known what starts.


class _TextNesigur(Exception):
	"""The text cannot be safely split into commands (unclosed quotes, unclosed substitution, too deep)."""


def _sfarsitSubstitutie(text, i):
	"""The position of ) that closes the parenthesis from i (after $), with the quotes and parentheses inside."""
	adanc, j, n = 0, i, len(text)
	while j < n:
		c = text[j]
		if c == "\\":
			j += 2
			continue
		if c == "'":
			k = text.find("'", j + 1)
			if k < 0:
				raise _TextNesigur()
			j = k + 1
			continue
		if c == '"':
			j += 1
			while j < n and text[j] != '"':
				j += 2 if text[j] == "\\" else 1
			if j >= n:
				raise _TextNesigur()
			j += 1
			continue
		if c == "(":
			adanc += 1
		elif c == ")":
			adanc -= 1
			if adanc == 0:
				return j
		j += 1
	raise _TextNesigur()


def _comenziSimple(text):
	"""-> (commands, internals): commands = for each simple command, list of words [(text without quotes, dynamic)] (a
	redirection is a word starting with \\0); internals = texts from $(...) and `...`. Raises _TextNesigur."""
	comenzi, interioare = [], []
	stare = {"cuvinte": [], "cuvant": [], "dinamic": False, "are": False}

	def gata_cuvant():
		if stare["are"]:
			stare["cuvinte"].append(("".join(stare["cuvant"]), stare["dinamic"]))
		stare["cuvant"], stare["dinamic"], stare["are"] = [], False, False

	def gata_comanda():
		gata_cuvant()
		if stare["cuvinte"]:
			comenzi.append(stare["cuvinte"])
		stare["cuvinte"] = []

	def substitutie(j):
		"""$( or ` from j: the text inside goes into internals; -> the index after it."""
		if text[j] == "`":
			k = text.find("`", j + 1)
			if k < 0:
				raise _TextNesigur()
			interioare.append(text[j + 1:k])
		else:
			k = _sfarsitSubstitutie(text, j + 1)
			interioare.append(text[j + 2:k])
		stare["cuvant"].append("$")
		stare["dinamic"] = stare["are"] = True
		return k + 1

	i, n = 0, len(text)
	while i < n:
		c = text[i]
		if c == "\\":
			if i + 1 < n and text[i + 1] != "\n":
				stare["cuvant"].append(text[i + 1])
				stare["are"] = True
			i += 2
		elif c == "'":
			k = text.find("'", i + 1)
			if k < 0:
				raise _TextNesigur()
			stare["cuvant"].append(text[i + 1:k])
			stare["are"] = True
			i = k + 1
		elif c == '"':
			stare["are"] = True
			j = i + 1
			while True:
				if j >= n:
					raise _TextNesigur()
				d = text[j]
				if d == '"':
					break
				if d == "\\" and j + 1 < n:
					stare["cuvant"].append(text[j + 1])
					j += 2
				elif d == "`" or (d == "$" and j + 1 < n and text[j + 1] == "("):
					j = substitutie(j)
				else:
					if d == "$":
						stare["dinamic"] = True
					stare["cuvant"].append(d)
					j += 1
			i = j + 1
		elif c == "`" or (c == "$" and i + 1 < n and text[i + 1] == "("):
			i = substitutie(i)
		elif c == "$":
			stare["cuvant"].append(c)
			stare["dinamic"] = stare["are"] = True
			i += 1
		elif c == "#" and not stare["are"]:
			k = text.find("\n", i)
			i = n if k < 0 else k
		elif c in " \t\r":
			gata_cuvant()
			i += 1
		elif c in ";&|\n()":
			gata_comanda()
			i += 1
		elif c in "<>":
			# redirection: a stuck number (2>) is not a word; the sign is a separate word (\0...), the target is the next word.
			lipit = "".join(stare["cuvant"])
			if not (stare["are"] and lipit.isdigit() and not stare["dinamic"]):
				gata_cuvant()
			stare["cuvant"], stare["dinamic"], stare["are"] = [], False, False
			j = i
			while j < n and text[j] in "<>&":
				j += 1
			stare["cuvinte"].append(("\0" + text[i:j], False))
			i = j
		else:
			stare["cuvant"].append(c)
			stare["are"] = True
			i += 1
	gata_comanda()
	return comenzi, interioare


def _programe(cuvinte, adancime):
	"""Programs that start from a simple command, after wrappers: list of names; _NESTIUT when it cannot be known what
	starts. Strings given as a command (sh -c, su -c, flock -c, env -S, eval) and the command after find -exec are also
	read."""
	curate, sari = [], False
	for text, dinamic in cuvinte:
		if sari:
			sari = False
		elif text.startswith("\0"):
			sari = True
		else:
			curate.append((text, dinamic))
	rez = []
	while curate:
		text, dinamic = curate[0]
		rest = curate[1:]
		if _RE_ATRIBUIRE.match(text) or text in _CUVINTE_SHELL:
			curate = rest
			continue
		if text == "function":   # function name { ...; }: the name does not start anything.
			curate = rest[1:]
			continue
		if dinamic or not text or any(c.isspace() for c in text):
			rez.append(_NESTIUT)
			return rez
		baza = text.rsplit("/", 1)[-1]
		rez.append(baza)
		if baza == "trap":   # trap 'command' SIGNAL: command runs on signal
			argumente = [x for x, _d in rest if x not in ("--", "-p", "-l")]
			if argumente and argumente[0] != "-":
				rez.extend(_programeText(argumente[0], adancime + 1))
			return rez
		if baza == "alias":   # alias x='command': command runs when x is called.
			for x, _d in rest:
				if "=" in x:
					rez.extend(_programeText(x.split("=", 1)[1], adancime + 1))
			return rez
		if baza == "watch":   # watch [-n S] command...: like eval, the remaining words are the command.
			j = 0
			while j < len(rest) and rest[j][0].startswith("-"):
				j += 2 if rest[j][0] in ("-n", "--interval") else 1
			rez.extend(_programeText(" ".join(x for x, _d in rest[j:]), adancime + 1))
			return rez
		if baza in _AWK:
			j = 0
			while j < len(rest) and rest[j][0].startswith("-") and rest[j][0] != "-":
				if rest[j][0] in ("-f", "--file") or rest[j][0].startswith("-f"):
					rez.append(_NESTIUT)
					return rez
				j += 2 if rest[j][0] in ("-F", "-v", "--assign", "--field-separator") else 1
			if j < len(rest) and _RE_AWK_PORNESTE.search(rest[j][0]):
				rez.append(_COD + rest[j][0])
			return rez
		if baza == "command" and rest[:1] and rest[0][0] in ("-v", "-V"):
			return rez
		if baza in _SHELLURI:
			for k, (t, _d) in enumerate(rest):
				if t == "-c" or (t.startswith("-") and not t.startswith("--") and "c" in t[1:]):
					if k + 1 < len(rest):
						rez.extend(_programeText(rest[k + 1][0], adancime + 1))
						return rez
			rez.append(_NESTIUT)   # commands from file or input.
			return rez
		if baza in _OPACE:
			rez.append(_NESTIUT)
			return rez
		if baza == "eval":
			rez.extend(_programeText(" ".join(t for t, _d in rest), adancime + 1))
			return rez
		if baza in _OPTIUNI_COMANDA:
			for k, (t, _d) in enumerate(rest):
				if t in _OPTIUNI_COMANDA[baza] and k + 1 < len(rest):
					rez.extend(_programeText(rest[k + 1][0], adancime + 1))
				elif "=" in t and t.split("=", 1)[0] in _OPTIUNI_COMANDA[baza]:
					rez.extend(_programeText(t.split("=", 1)[1], adancime + 1))
		if baza == "find":
			for k, (t, _d) in enumerate(rest):
				if t in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(rest):
					rez.extend(_programe(rest[k + 1:], adancime))
			return rez
		if baza not in _INVELITORI:
			return rez
		# the wrapper: its options (with their values), assignments (env), the argument before the program, then the program.
		cu_valoare, argumente = _INVELITORI[baza]
		j = 0
		while j < len(rest) and rest[j][0].startswith("-") and rest[j][0] != "-":
			if rest[j][0] == "--":
				j += 1
				break
			j += 2 if rest[j][0] in cu_valoare else 1
		while baza == "env" and j < len(rest) and _RE_ATRIBUIRE.match(rest[j][0]):
			j += 1
		curate = rest[j + argumente:]
	return rez


def _programeText(text, adancime=0):
	"""All programs that start from the text, including those in $(...) and `...`. Raises _TextNesigur."""
	if adancime > _ADANCIME_MAXIMA:
		raise _TextNesigur()
	comenzi, interioare = _comenziSimple(text)
	rez = []
	for cuvinte in comenzi:
		rez.extend(_programe(cuvinte, adancime))
	for interior in interioare:
		rez.extend(_programeText(interior, adancime + 1))
	return rez


def _pornesteUneltaFlash(text):
	"""True when an image writing tool starts in the text (the program of each command). When it cannot be known
	what starts or the text cannot be read safely: by the full text, as before."""
	try:
		programe = _programeText(text)
	except _TextNesigur:
		return bool(_UNELTE_FLASH.search(text))
	if any(_RE_UNEALTA_FLASH.match(p) for p in programe if p != _NESTIUT and not p.startswith(_COD)):
		return True
	if any(p.startswith(_COD) and _UNELTE_FLASH.search(p) for p in programe):
		return True
	return _NESTIUT in programe and bool(_UNELTE_FLASH.search(text))


def _comandaOprita(comanda, realpath=None):
	"""The reason why a command is not run (flash or write to boot), or "" (almost any command)."""
	text = _faraLegaturi(comanda or "", realpath)
	if _pornesteUneltaFlash(text):
		return "scrierea imaginii in memoria flash nu se face prin asistenta"
	# Check the complete read before splitting at '&' in 2>&1. Only the guard's copy changes.
	if "tune2fs" in text:
		text = _CITIRE_TUNE2FS.sub("", text)
	for bucata in re.split(r"[;&|\n]", text):
		m = _SCRIERE_BRUTA.search(bucata)
		if m and not (_TABEL.search(m.group(0)) and _CITIRE_TABEL.search(bucata)):
			return "scrierea bruta pe dispozitivele de pornire nu se face prin asistenta"
		if _scriereBoot(bucata):
			return "scrierea in /boot (partitia de pornire) nu se face prin asistenta"
	return ""


class _Iesire(object):
	"""Command output: first IESIRE_COMANDA_MAX bytes in memory (for response), the rest only counted. The limit is one
	third of the response: upon decoding an invalid byte becomes U+FFFD (3 bytes), so the text still fits entirely in
	the response. After close() nothing is added (a remaining child might still write)."""

	def __init__(self):
		self.bucati = []
		self.pastrat = 0
		self.total = 0
		self.inchis = False
		self._lacat = threading.Lock()

	def adauga(self, b):
		with self._lacat:
			if self.inchis:
				return
			self.total += len(b)
			loc = IESIRE_COMANDA_MAX - self.pastrat
			if loc > 0:
				self.bucati.append(b[:loc])
				self.pastrat += min(loc, len(b))

	def inchide(self):
		with self._lacat:
			self.inchis = True
			return b"".join(self.bucati), self.total


def _ruleazaShell(comanda, termen, stop=None):
	"""The command text stays in a script, so that pgrep -f does not find its own shell."""
	import tempfile
	fd, cale = tempfile.mkstemp(prefix="hds-asistenta-", suffix=".sh")
	try:
		with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as script:
			script.write(comanda + "\n")
		return _ruleazaShellScript(cale, termen, stop)
	finally:
		os.unlink(cale)


def _ruleazaShellScript(cale, termen, stop=None):
	"""Command via /bin/sh -c, in a new process group. -> (cod_iesire, kept bytes, total bytes, a_trecut_termenul).
	Output (stdout and stderr together, in order of writing) is read on a thread until it closes (shell and all children
	keeping it open have finished) or until timeout / support stop, whichever comes first: a child started with &
	that writes later does not lose output while within timeout. At timeout the group receives SIGTERM, then after
	ASTEPTARE_TERM_S SIGKILL anyway (and children ignoring SIGTERM). A service left running is started with output
	redirected (x >/dev/null 2>&1 &): then the response leaves as soon as the shell exits. The main thread does not
	close the stream while the reader reads it, so it cannot hang on it."""
	import signal
	import time
	env = dict(os.environ)
	env.update({"PATH": PATH_COMANDA, "HOME": "/home/root"})
	cwd = "/home/root" if os.path.isdir("/home/root") else None
	argv = _prioritate([CALE_SHELL, cale])
	if stop is not None and stop.is_set():
		return 124, b"", 0, True
	p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
		stdin=subprocess.DEVNULL, env=env, cwd=cwd, start_new_session=True)
	iesire = _Iesire()
	gata = threading.Event()
	abandon = threading.Event()

	def citeste():
		try:
			# A detached descendant may keep the pipe open after the group is gone.
			# Only this reader owns the stream. poll also handles descriptors above 1023.
			poller = None
			if os.name == "posix":
				import select
				poller = select.poll()
				poller.register(p.stdout, select.POLLIN)
			while not abandon.is_set():
				try:
					if poller is not None and not poller.poll(200):
						continue
					b = p.stdout.read1(65536) if hasattr(p.stdout, "read1") else p.stdout.read(65536)
				except Exception:
					break
				if not b:
					break
				iesire.adauga(b)
		finally:
			try:
				p.stdout.close()
			finally:
				gata.set()

	try:
		fir = threading.Thread(target=citeste, name="hds-asistenta-comanda")
		fir.daemon = True
		fir.start()
	except Exception as e:
		_eroareFD(e)
		_curataProces(p, grup=True)
		raise
	sfarsit = time.monotonic() + termen
	trecut = False
	while not (gata.is_set() and p.poll() is not None):
		if time.monotonic() >= sfarsit or (stop is not None and stop.is_set()):
			trecut = True
			break
		gata.wait(0.2)
		if gata.is_set():
			try:
				p.wait(timeout=0.2)
			except subprocess.TimeoutExpired:
				pass
	if trecut:
		_semnalGrup(p.pid, signal.SIGTERM)
		limita = time.monotonic() + ASTEPTARE_TERM_S
		while time.monotonic() < limita and not (p.poll() is not None and gata.is_set()):
			# Once stdout closes the event stays set. Wait for the process instead of spinning.
			if gata.wait(0.1):
				try:
					p.wait(timeout=0.1)
				except subprocess.TimeoutExpired:
					pass
		# Always kill the remaining group, including children ignoring SIGTERM.
		_semnalGrup(p.pid, signal.SIGKILL)
		try:
			p.wait(timeout=5)
		except Exception:
			pass
		if not gata.wait(0.3):
			abandon.set()
			gata.wait(1)
	if gata.is_set():
		fir.join(1)
		try:
			p.stdout.close()
		except Exception:
			pass
	octeti, total = iesire.inchide()
	cod = 124 if trecut else p.returncode
	return cod, octeti, total, trecut


def _semnalGrup(pid, semnal):
	try:
		os.killpg(pid, semnal)
	except Exception:
		pass


def _inainteEditare(ctx, cale=None):
	try:
		from Components import HdsPersonalizari
		return HdsPersonalizari.inainte(ctx.get("radacina") or "/", cale)
	except Exception as error:
		print("[HdsPersonalizari] snapshot:", type(error).__name__)


def _dupaEditare(ctx, files):
	if files:
		try:
			from Components import HdsPersonalizari
			HdsPersonalizari.dupa(ctx.get("radacina") or "/", files)
		except Exception as error:
			print("[HdsPersonalizari] save:", type(error).__name__)


def op_comanda(ctx, args):
	"""A shell command on the receiver (/bin/sh -c), with the requested timeout (seconds; default TERMEN_COMANDA_S), output
	(stdout and stderr, up to IESIRE_COMANDA_MAX bytes; more: the response says how much it was) and exit code. At timeout,
	the command and its children stop, and what they wrote until then comes in the response."""
	import time
	comanda = args[0] if args else ""
	try:
		termen = int(args[1]) if len(args) > 1 and args[1] not in (None, "") else TERMEN_COMANDA_S
	except (TypeError, ValueError):
		termen = TERMEN_COMANDA_S
	motiv = _comandaOprita(comanda)
	if motiv:
		return Rezultat(1, text="(%s)" % motiv)
	_jurnalDinRam(comanda)
	inceput = time.monotonic()
	ruleaza = ctx.get("shell", _ruleazaShell)
	files = _inainteEditare(ctx)
	stop = ctx.get("stop")
	if stop is not None and stop.is_set():
		return Rezultat(124, text="(cod de iesire 124)")
	try:
		cod, octeti, total, trecut = ruleaza(comanda, termen, stop)
		if not cod:
			_dupaEditare(ctx, files)
	except Exception as e:
		_eroareFD(e)
		return Rezultat(127, text="(comanda nu a pornit: %s: %s)" % (type(e).__name__, e))
	durata = time.monotonic() - inceput
	cap = "(cod de iesire %s, %.1f s%s)" % (cod, durata, ", oprita la termenul de %d s" % termen if trecut else "")
	if total > len(octeti):
		# PRL0412A (04.12.2026, AS438): output cut at IESIRE_COMANDA_MAX stops at the last full row (or last space): an address
		# left endless (http%3a//host/<u>/<password>, no id) no longer has the shape the mask recognizes and the password
		# would leave in clear text
		capat = octeti.rfind(b"\n")
		if capat < 0:
			capat = max(octeti.rfind(b" "), octeti.rfind(b"\t"))
		octeti = octeti[:capat + 1] if capat >= 0 else b""
		cap += ("\n(iesirea are %d octeti: se arata primii %d; pentru restul, muta iesirea intr-un fisier, de pilda "
			"> /media/hdd/iesire.txt, si citeste-l cu citeste pe bucati)" % (total, len(octeti)))
	text = octeti.decode("utf-8", "replace").replace("\x00", " ")
	return Rezultat(cod, text="%s\n%s" % (cap, text))


def _peMontareaDePornire(real, montari):
	"""True when the real location is on the boot partition mounted elsewhere than /boot (eMMC: mmcblk*p1, STARTUP)."""
	try:
		with open(montari) as f:
			randuri = [r.split() for r in f.read().splitlines()]
	except Exception:
		return False
	cel_mai_lung = None
	for r in randuri:
		if len(r) < 2:
			continue
		dispozitiv, punct = r[0], r[1].replace("\\040", " ")
		if _sub(real, (punct,)) and (cel_mai_lung is None or len(punct) > len(cel_mai_lung[1])):
			cel_mai_lung = (dispozitiv, punct)
	if cel_mai_lung is None:
		return False
	dispozitiv, punct = cel_mai_lung
	if punct == "/":
		# the image root (on Dreambox actually mmcblk0p1) is not the boot partition.
		return False
	return punct == "/boot" or bool(re.match(r"^/dev/mmcblk\d+p1$|^/dev/mmcblk\d+boot\d+$|^/dev/mtdblock", dispozitiv))


def _caleScriere(ctx, cale):
	"""(full, real, reason): the disk location of the file to be written (ctx["root"] moves it to the test folder), its real
	path seen by the receiver (after links and "..") and the reason for refusal ("" when it can be written)."""
	radacina = ctx.get("radacina", "").rstrip("/")
	cerut = "/" + (cale or "").strip().lstrip("/")
	if cerut == "/" or cerut.endswith("/"):
		return None, cerut, "calea trebuie sa fie a unui fisier"
	plin = os.path.join(os.path.realpath(radacina + os.path.dirname(cerut)), os.path.basename(cerut))
	if os.path.islink(plin):
		plin = os.path.realpath(plin)
	baza = os.path.realpath(radacina) if radacina else ""
	real = plin[len(baza):] if baza and (plin == baza or plin.startswith(baza + os.sep)) else plin
	real = "/" + real.replace(os.sep, "/").strip("/")
	if _sub(real, ("/boot",)) or _sub(cerut, ("/boot",)):
		return plin, real, "in /boot nu se scrie prin asistenta (partitia de pornire)"
	if any(re.match(_DISPOZITIV_PORNIRE + r"$", c) for c in (cerut, real, _faraLegaturi(cerut, ctx.get("realpath")))):
		return plin, real, "pe dispozitivele de pornire nu se scrie prin asistenta (memoria interna, /dev/root)"
	if _peMontareaDePornire(real, ctx.get("montari", "/proc/mounts")):
		return plin, real, "fisierul e pe partitia de pornire (nu se scrie prin asistenta)"
	return plin, real, ""


def _scrieNou(cale, date):
	"""A new working file in its path folder, with data written and synced to disk (mkstemp: unique name
	.<name>.hds-nou-XXXX, never overwrites an existing file). -> its path; on error it deletes it."""
	import tempfile
	d, n = os.path.split(cale)
	fd, tmp = tempfile.mkstemp(prefix="." + n + PREFIX_NOU, dir=d)
	try:
		with os.fdopen(fd, "wb") as f:
			if isinstance(date, bytes):
				f.write(date)
			else:
				# an open file: copied in chunks (backup of a large file).
				while True:
					b = date.read(1024 * 1024)
					if not b:
						break
					f.write(b)
			f.flush()
			os.fsync(f.fileno())
	except BaseException:
		try:
			os.unlink(tmp)
		except Exception:
			pass
		raise
	return tmp


def _sha256(cale):
	"""sha256 of a file, read in 1 MB chunks (a large file does not fit entirely in memory)."""
	import hashlib
	h = hashlib.sha256()
	with open(cale, "rb") as f:
		while True:
			b = f.read(1024 * 1024)
			if not b:
				break
			h.update(b)
	return h.hexdigest()


def _copieDeSiguranta(ctx, plin, real):
	"""Copy of the previous file, once, in DOSAR_COPII + its path. The copy is made in a work file and is put
	in place only when complete, so an interrupted copy (full disk) does not leave a half-copied file taken
	as good. -> text for response. On error: OSError (writing no longer happens)."""
	import shutil
	radacina = ctx.get("radacina", "").rstrip("/")
	copie_real = ctx.get("copii", DOSAR_COPII).rstrip("/") + real
	copie_plin = radacina + copie_real
	if os.path.isfile(copie_plin):
		return copie_real + " (pastrata de la prima scriere)"
	os.makedirs(os.path.dirname(copie_plin), exist_ok=True)
	with open(plin, "rb") as sursa:
		tmp = _scrieNou(copie_plin, sursa)
	try:
		shutil.copystat(plin, tmp)
	except Exception:
		pass
	os.replace(tmp, copie_plin)
	return copie_real


def _sursaOpkg(cale):
	"""True for a file that opkg reads as sources: /etc/opkg/*.conf (RPA0612A)."""
	cale = (cale or "").replace("\\", "/")
	return cale.startswith("/etc/opkg/") and cale.endswith(".conf") and "/" not in cale[len("/etc/opkg/"):]


def op_scrie(ctx, args):
	"""Write a file on the receiver in a single request: args = path, content in base64 (at most 16384 signs, ~12
	KB; empty = empty file) and permissions (e.g. 755; not requested, remain of the old file, and a new one has 644).
	Data is written to an adjacent work file with a unique name and moved over the target (os.replace) only when
	complete on disk, so a program reading the file does not see a half, and an interrupted write leaves the old
	file. The previous file is copied once, whole, in DOSAR_COPII (its full path below), so the repair can be put
	back; without a good copy it is not written. Missing folders are created."""
	import base64
	import binascii
	import shutil
	cale = args[0] if args else ""
	try:
		date = base64.b64decode((args[1] if len(args) > 1 else "") or "", validate=True)
	except (binascii.Error, ValueError):
		return Rezultat(1, text="(continutul nu e base64 bun)")
	drept = args[2] if len(args) > 2 and args[2] else ""
	plin, real, motiv = _caleScriere(ctx, cale)
	if motiv:
		return Rezultat(1, text="(%s: %s)" % (motiv, real))
	if os.path.isdir(plin):
		return Rezultat(1, text="(e un dosar: %s)" % real)
	if real == "/etc/enigma2/oaweather_fav.dat":
		try:
			from Components.HdsAdaptariPluginuri import favoriteMeteoOcteti
			date = favoriteMeteoOcteti(date)
		except Exception as eroare:
			return Rezultat(1, text="(favorite meteo invalide: %s)" % type(eroare).__name__)
	if _sursaOpkg(real or cale):
		# RPA0612A (AS562): an opkg source file sent from Windows with CRLF would make opkg skip all its sources.
		date = date.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
	copie = ""
	try:
		os.makedirs(os.path.dirname(plin), exist_ok=True)
		exista = os.path.isfile(plin)
		if exista and (b"***" in date or _MAC_MASCAT.search(date)):
			# the team reads passwords as *** and portal MACs as **:**:** (masks): a file read, changed and written back
			# would put asterisks over the user's password or MAC. A file without them might have *** in it.
			with open(plin, "rb") as f:
				vechi = f.read(RASPUNS_MAX).decode("utf-8", "surrogateescape")
			if mascheaza(vechi, bool(_FISIERE_PORTAL.search(real or cale))) != vechi:
				return Rezultat(1, text="(nu am scris %s: textul are *** in locul unei parole sau al unui MAC din fisier; schimba "
					"numai randul, cu op comanda, de pilda sed -i)" % real)
		if exista:
			try:
				copie = _copieDeSiguranta(ctx, plin, real)
			except Exception as e:
				return Rezultat(1, text="(copia de siguranta a lui %s nu s-a putut face, deci nu am scris nimic: %s: %s)"
					% (real, type(e).__name__, getattr(e, "strerror", None) or e))
		files = _inainteEditare(ctx, real)
		nou = _scrieNou(plin, date)
		try:
			if exista:
				shutil.copymode(plin, nou)
			else:
				os.chmod(nou, 0o644)
			if drept:
				os.chmod(nou, int(drept, 8))
			os.replace(nou, plin)
			_dupaEditare(ctx, files)
		except BaseException:
			try:
				os.unlink(nou)
			except Exception:
				pass
			raise
		sha = _sha256(plin)
		marime = os.path.getsize(plin)
		mod_acum = oct(os.stat(plin).st_mode & 0o7777)[2:]
	except Exception as e:
		return Rezultat(1, text="(nu s-a putut scrie %s: %s: %s)" % (real, type(e).__name__,
			getattr(e, "strerror", None) or e))
	text = "scris %s: %d octeti (%s); drepturile %s, sha256 %s" % (
		real, marime, "inlocuit" if exista else "fisier nou", mod_acum, sha)
	if copie:
		text += "\ncopia de dinainte: %s" % copie
	return Rezultat(0, text=text)


def _nodTsmux(ctx, cale):
	# Only real nodes from the two proc directories, without symbolic links.
	rad = ctx.get("radacina", "").rstrip("/")
	plin = rad + cale
	if os.path.realpath(plin) != os.path.abspath(plin):
		raise ValueError(_("legătură nepermisă"))
	return os.path.abspath(plin)


def _textTsmux(cale):
	fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
	with os.fdopen(fd, "r", encoding="ascii", errors="replace") as f:
		return f.read(4096).strip()


def op_tsmux(ctx, args):
	"""Routing state and driver choices, without user files."""
	randuri = []
	for baza in ("/proc/stb/tsmux", "/proc/stb/frontend"):
		try:
			d = _nodTsmux(ctx, baza)
			dosare = [baza] if baza.endswith("tsmux") else [baza + "/" + n for n in sorted(os.listdir(d))
				if re.fullmatch(r"[0-9]{1,3}", n)][:32]
			for dosar in dosare:
				for nume in sorted(os.listdir(_nodTsmux(ctx, dosar)))[:256]:
					cale = dosar + "/" + nume
					if not re.fullmatch(r"[A-Za-z0-9_]+", nume) or nodOprit(cale, _hisilicon(ctx)):
						continue
					try:
						plin = _nodTsmux(ctx, cale)
						if os.path.isfile(plin):
							randuri.append(cale + " = " + _textTsmux(plin))
					except (OSError, ValueError):
						randuri.append(cale + " = " + _("(indisponibil)"))
		except (OSError, ValueError):
			randuri.append(baza + " = " + _("(indisponibil)"))
	return Rezultat(0, text="\n".join(randuri))


TABEL = {
	"tsmux": op_tsmux,
	"info": op_info,
	"placa": op_placa,
	"citeste": _cuMacPortal(op_citeste),
	"pachete": op_pachete,
	"retea": op_retea,
	"tunere": op_tunere,
	"decodor": op_decodor,
	"memorie": op_memorie,
	"jurnale": op_jurnale,
	"jurnal": op_jurnal,
	"dmesg": op_dmesg,
	"procese": op_procese,
	"setari": op_setari,
	"captura": op_captura,
	"mesaj": op_mesaj,
	"intrebare": op_intrebare,
	"concluzii": op_concluzii,
	"ecran": op_ecran,
	"hbbtv": op_hbbtv,
	"taste-om": op_taste_om,
	"taste": op_taste,
	"text": op_text,
	"canal": op_canal,
	"jurnal-modul": op_jurnal_modul,
	"flux": op_flux,
	"transpondere": op_transpondere,
	"zap": op_zap,
	"imagine-vie": op_imagine_vie,
	"reporneste": op_reporneste,
	"setare-scrie": op_setare_scrie,
	"instaleaza": op_instaleaza,
	"dezinstaleaza": op_dezinstaleaza,
	"repara-actualizarea": op_repara_actualizarea,
	"repara-buchetele": op_repara_buchetele,
	"comanda": _cuMacPortal(op_comanda),
	"scrie": op_scrie,
}


def ruleaza(op, args, ctx=None):
	"""Runs the `op` operation with `args` (already validated by catalog) and returns a Result, with text output filtered
	and capped. ctx: dictionary with paths and tools (tests on PC provide their own; on receiver, the defaults)."""
	ctx = ctx or {}
	functie = TABEL.get(op)
	if functie is None:
		return Rezultat(1, text="(operatie necunoscuta: %s)" % op)
	_FD_CONTEXT.operatie = op
	_cereInventarFD(ctx, op, "before")
	try:
		# MSK0212B: IPTV sources of the mask verified now, not after clock thinning (a source added a moment ago).
		from Components.HdsAsistentaControl import verificaSurseAcum
		verificaSurseAcum()
	except Exception:
		pass
	try:
		rez = functie(ctx, list(args or []))
	except Exception as e:
		_eroareFD(e)
		_jurnal("%s: %s" % (op, e))
		return Rezultat(1, text="(eroare la %s: %s)" % (op, type(e).__name__))
	finally:
		_cereInventarFD(ctx, op, "after")
	if rez.text is not None:
		# any text, and that of a response with another type: _send_response sends it when bytes are missing.
		if op in ("citeste", "comanda") and rez.text and _FISIERE_PAROLE.search(" ".join(str(a) for a in (args or ())[:1])):
			rez.text = TEXT_FISIER_PAROLE
		rez.text = _taie(mascheaza(rez.text))
	return rez


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]
