# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAdresa.py: human-typed address self-corrects (ADR0512A, 05.12.2026).
#
# Why: in AS446 support (04.12.2026) a user had four "http//" addresses (missing ":") in /etc/enigma2/estalker/e-portals.txt.
# EStalker (processfiles.py) only treats lines starting exactly with "http://" or "https://" as addresses, so it skipped them, and
# the MACs below them reached the previous portal; one stopped responding and the screen hung for ~160 s. Eduard (05.12, 00:19):
# "even if it doesn't write http, slashes, or dots; even if the user just writes the address, the receiver should perform the
# correction automatically internally".
#
# correct(text): a single function for everything the user writes. Repairs the scheme prefix ("http//", "http:/", "http:",
# "http;//", "http:\\", "htp://", "hhtp://", "HTTP://", "https//", "http://http//", spaces around it) and adds http:// in front of
# a host written without a scheme ("host:port/c", "www.host", an IP address). The rest of the address remains as the user wrote it:
# host is not lowercased, path does not receive /c/, port is not invented, u:p@host remains (only moved to the correct form).
# https remains https. It is idempotent: a good address comes out unchanged. Anything that does not look like a host (a name, a
# MAC in any form, a file path, another scheme: rtsp, udp, hds:) remains exactly as is.
#
# Where it applies:
#   - our fields (the same functions for TV and web page): M3U lists, Xtream account and Stalker portal (HdsIptvClient._verificaDate
#     and _baze, hence also sources saved previously with „http//”), XMLTV guide (HdsIptvClient.verificaOptiuni),
#     manually entered DVB-I addresses (HdsDvbISetari.adaugaUrl), list text or file (HdsIptvTransfer). pentruCamp():
#     incorrectly written scheme is always repaired (an „http” host does not exist); http:// is added only when the
#     current check would reject what the user wrote. What was received so far remains unchanged (Xtream and Stalker
#     without scheme try https first: HdsIptvClient._baze).
#   - foreign plugin files (FILES): the watchdog (pornestePaznic, from mytest.py) reads them on its own thread every few
#     seconds, only when they have changed (size, date, inode) and have remained unchanged for one cycle; PluginDescriptor.open
#     (Plugins/Plugin.py) verifies them even before the plugin opens (laDeschidere), so that an FTP edit made a moment ago is
#     caught. Only lines that are entirely an address are corrected (with " #name" at the end, as in EStalker); MACs remain on
#     their lines, under their portal; empty lines and "#" comments remain untouched. The plugin remains unchanged. Before
#     writing: a copy of the old file is kept next to it (<name>.before-correction), at most one per day; writing is atomic
#     (temporary + fsync + os.replace, with file permissions); in the interface log a line with the file, line number and host
#     (without path and parameters: account and password might be there). EStalker: format
#     is verified in its source (processfiles.py), so "host:port/c" without a scheme also gets http://. XStreamity, Bouquet
#     Maker Xtream, XKlass, JediMakerXtream: format (one address per line, "#" = comment) is not verified in their source, so
#     only incorrectly written schemes are fixed.
#
# Warning (AS446): if a corrected address belongs to a portal that no longer responds, its MACs return to it and EStalker might
# hold the main thread again while trying it (AS441 line in TODO: screen message when a foreign plugin holds the main thread).
# The correction remains: MACs now stay under the user-written portal, not another one.
#
# The file imports nothing from enigma2: PC tests (test_adr0512a_adrese_080.py) use it as is.

import os
import re
import threading
import time

ETICHETA = "[HdsAdresa]"

# third-party plugin files: plugin folder (Plugins/Extensions/<name>) -> [(path, http:// and without scheme)]
FISIERE = {
	"EStalker": [("/etc/enigma2/estalker/e-portals.txt", True)],
	"XStreamity": [("/etc/enigma2/xstreamity/playlists.txt", False)],
	"BouquetMakerXtream": [("/etc/enigma2/bouquetmakerxtream/playlists.txt", False)],
	"XKlass": [("/etc/enigma2/xklass/playlists.txt", False)],
	"JediMakerXtream": [("/etc/enigma2/jediplaylists/playlists.txt", False)],
}
SUFIX_COPIE = ".inainte-de-corectare"
PAUZA_S = 5               # one watcher cycle: a few stat() calls on small files
MAX_OCTETI = 1024 * 1024  # a larger file is not a user-written list: untouched

# invisible characters and edge spaces (BOM, non-breaking space, zero-width space)
_INVIZIBILE = "\ufeff\u200b\u200c\u200d\u2060\xa0"
# scheme: letters close to http (htp, hhtp, htttp, httpp, ttp, htpt, hptt) and maybe s; separator has at least one
# ':', ';', '/' or '\'; '.' and ',' only near a slash
_SCHEMA = re.compile(r"(?i)(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)(?P<s>s{0,2})(?P<sep>[\s:;,.\uff1a/\\\uff0f]*)")
_SEP_TARE = re.compile(r"[:;\uff1a/\\\uff0f]")
_BARA = re.compile(r"[/\\\uff0f]")
_ALTA_SCHEMA = re.compile(r"(?i)^[a-z][a-z0-9+.-]{0,23}://")
# other schemes written without // („udp:@239.1.1.1:1234”, „hds:italia-internet”): remain as they are
_ALTE_SCHEME = frozenset(("rtsp", "rtsps", "rtmp", "rtmps", "rtmpt", "rtmpe", "rtp", "udp", "tcp", "mms", "mmsh", "mmst",
	"srt", "rist", "ftp", "ftps", "sftp", "file", "smb", "nfs", "hds", "dvb", "satip", "ws", "wss", "data", "mailto",
	"javascript", "about", "acestream", "magnet", "plugin", "service"))
# a MAC in any form (like HdsIptvTransfer._MAC): is never a host
_MAC = re.compile(r"(?:[0-9a-fA-F]{2}(?:[:.-][0-9a-fA-F]{2}){5}|[0-9a-fA-F]{4}(?:\.[0-9a-fA-F]{4}){2}|[0-9a-fA-F]{12})")
_ETICHETA_GAZDA = re.compile(r"(?u)^[^\W_](?:[\w-]{0,62}[^\W_])?$")
_IPV4 = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
_IPV6 = re.compile(r"^\[[0-9A-Fa-f:.]{2,45}\]$")
_TLD = re.compile(r"(?iu)^(?:[^\W\d_]{2,63}|xn--[a-z0-9-]{1,59})$")
# file extensions: „lista.txt” or „epg.xml” without scheme, port, and path are not a host
_EXTENSII = frozenset(("txt", "xml", "json", "gz", "xz", "bz2", "zip", "tar", "conf", "cfg", "ini", "log", "bak", "ipk",
	"pkl", "py", "pyc", "pyo", "sh", "htm", "html", "php", "jpg", "jpeg", "png", "gif", "svg", "mp4", "mkv", "avi", "ts",
	"mp3", "srt", "sub", "epg", "m3u", "m3u8"))


def _curat(text):
	return text.strip().strip(_INVIZIBILE).strip()


def _fara_ghilimele(text):
	if len(text) >= 2 and (text[0], text[-1]) in (('"', '"'), ("'", "'"), ("<", ">"), ("\u201e", "\u201d"),
			("\u201c", "\u201d"), ("\xab", "\xbb")):
		return _curat(text[1:-1])
	return text


def _gazda(autoritate, cu_schema, are_cale):
	"""True when the authority (without spaces) is a host: [u:p@]host[:port]. Without scheme it must look like an internet host:
	IP address, name with dot and letter extension, localhost, or a name with port."""
	if not autoritate or any(c.isspace() for c in autoritate):
		return False
	gp = autoritate.rpartition("@")[2]
	if not gp:
		return False
	port = None
	if gp.startswith("["):
		gazda, _, rest = gp.partition("]")
		gazda += "]"
		if rest:
			if not rest.startswith(":") or not rest[1:].isdigit() or len(rest) > 6:
				return False
			port = rest[1:]
		return bool(_IPV6.match(gazda))
	if ":" in gp:
		gazda, port = gp.rsplit(":", 1)
		if len(port) > 5 or (port and not port.isdigit()):
			return False
	else:
		gazda = gp
	gazda = gazda[:-1] if gazda.endswith(".") else gazda
	if not gazda or _MAC.fullmatch(gazda):
		return False
	etichete = gazda.split(".")
	if not all(_ETICHETA_GAZDA.match(e) for e in etichete):
		return False
	if _IPV4.match(gazda):
		return all(int(x) <= 255 for x in etichete)
	if len(etichete) == 1:
		if gazda.isdigit():
			return False
		return cu_schema or bool(port) or gazda.lower() == "localhost"
	if all(e.isdigit() for e in etichete):
		return False
	if cu_schema:
		return True
	tld = etichete[-1]
	if not _TLD.match(tld):
		return False
	return bool(port) or are_cale or tld.lower() not in _EXTENSII


def _imparte(rest):
	"""rest -> (authority, tail from the first / ? # onwards, untouched). From the authority only spaces near : . @ [ ]
	leave („host.example : 80”); a space between two letters („a b”) remains, so the host does not pass: two words
	are not glued into a guessed name."""
	m = re.match(r"[^/?#]*", rest)
	autoritate = re.sub(r"\s*([:.@\[\]])\s*", r"\1", m.group(0)).strip()
	return autoritate, rest[m.end():]


def _analiza(text, adauga_schema=True):
	"""-> (corrected address, type) or (None, None) when there is nothing to correct; type: "scheme" (wrongly written prefix)
	or "no scheme" (http:// put in front)."""
	if not isinstance(text, str):
		return None, None
	s = _fara_ghilimele(_curat(text))
	if not s or len(s) > 8192 or _MAC.fullmatch(s):
		return None, None
	m = _SCHEMA.match(s)
	if m:
		sep = m.group("sep")
		rest = s[m.end():]
		tare = bool(_SEP_TARE.search(sep)) and (not re.search(r"[.,]", sep) or bool(_BARA.search(sep)))
		if not tare and not (sep == "" and rest.lower().startswith("www.")):
			m = None
	if m is None:
		if not adauga_schema or s.startswith(("/", "~", ".")) and not s.startswith("//"):
			return None, None
		if _ALTA_SCHEMA.match(s) or (":" in s and s.split(":", 1)[0].lower() in _ALTE_SCHEME):
			return None, None
		rest = s[2:] if s.startswith("//") and not s.startswith("///") else s
		autoritate, coada = _imparte(rest)
		# without scheme, „name@host” without password is an email address, not an account
		if "@" in autoritate and ":" not in autoritate.rpartition("@")[0]:
			return None, None
		if not _gazda(autoritate, False, bool(coada.strip("/"))):
			return None, None
		return "http://" + autoritate + coada, "fara schema"
	https = bool(m.group("s"))
	inverse = "\\" in m.group("sep")
	# scheme written twice („http://http//host”): the last one remains
	for _ in range(3):
		m2 = _SCHEMA.match(rest)
		if not m2 or not _BARA.search(m2.group("sep")) or not _SEP_TARE.search(m2.group("sep")):
			break
		https = bool(m2.group("s"))
		inverse = inverse or "\\" in m2.group("sep")
		rest = rest[m2.end():]
	if inverse:
		cale, semn, interogare = rest.partition("?")
		rest = cale.replace("\\", "/") + semn + interogare
	autoritate, coada = _imparte(rest)
	if not _gazda(autoritate, True, bool(coada.strip("/"))):
		return None, None
	nou = ("https://" if https else "http://") + autoritate + coada
	return nou, "schema"


def corecteaza(text, adauga_schema=True):
	"""User-written address -> good address; what cannot be guessed comes out unchanged. adauga_schema=False: only the incorrectly written scheme
	is repaired, a host without scheme remains without one."""
	nou, _fel = _analiza(text, adauga_schema)
	if nou is None:
		return text
	return nou


def schemaGresita(text):
	"""True when text starts with an http scheme written differently than „http://” or „https://”."""
	nou, fel = _analiza(text, False)
	return fel == "schema" and nou != _fara_ghilimele(_curat(text))


def pentruCamp(text, bun):
	"""One of our fields: what the user wrote, corrected only when helpful. bun(text) is the current field check (true when it
	accepts it). Incorrectly written scheme is always repaired; http:// in front and spaces, only when the check would reject what
	the user wrote. The correction is adopted only if it passes the check; otherwise the user text (and previous error) remains."""
	if not isinstance(text, str):
		return text
	nou = corecteaza(text)
	if nou == text or not bun(nou):
		return text
	if schemaGresita(text) or not bun(text):
		return nou
	return text


# addresses in free text (pasted list, list file): only wrongly written scheme, at the beginning of a word or after a label
# (portal=, Portal:); not in parameters of another address (?u=http//...) and not with backslash (\/ is good in a JSON) An
# address that already starts with http:// or https:// (lowercase) doesn't match at all, except for the scheme written twice: a
# list of 5,7 MB with 80.000 of addresses used to pass through Python for each (2 s on PC), now only the expression (C).
_IN_TEXT = re.compile(r"(?i)(?<![^\s\"'<>(\[{,;|=:])"
	r"(?!(?-i:https?://)(?!(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)s{0,2}[:;\uff1a/\uff0f]))"
	r"(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)s{0,2}[:;\uff1a/\uff0f][^\s\"'<>]*")


MAX_IN_TEXT = 256 * 1024   # pasted text or source list; a large channel list (#EXTM3U, MB) comes from the provider


def corecteazaInText(text):
	"""Text pasted by the user or a list file: each address with incorrectly written scheme, corrected on the spot; the rest of the
	text remains character by character. A channel list (#EXTM3U) or text larger than MAX_IN_TEXT remains as is: addresses there are
	written by the provider, and scanning the entire text would cost seconds on the receiver."""
	if not isinstance(text, str) or len(text) > MAX_IN_TEXT or "tp" not in text.lower():
		return text
	if text.lstrip("\ufeff \t\r\n")[:7].upper() == "#EXTM3U":
		return text

	def inlocuieste(m):
		cuvant = m.group(0)
		s, i = m.string, m.start()
		if i and s[i - 1] in "=:":
			# „portal=http//...” or „Portal:http//...” yes; „...?u=http//...” (parameter of another address) no
			j = max(s.rfind(c, 0, i) for c in " \t\r\n") + 1
			if any(c in s[j:i] for c in "/?&.@"):
				return cuvant
		nou, fel = _analiza(cuvant, False)
		if fel != "schema" or "\\" in cuvant.split("//", 1)[0]:
			return cuvant
		return nou
	return _IN_TEXT.sub(inlocuieste, text)


# ------------------------------------------------------------------ foreign plugin files

def corecteazaRanduri(text, adauga_schema=True):
	"""Third-party plugin file, line by line. Only lines that are entirely an address (with „ #name” at the tail)
	are corrected; MACs, empty lines, and „#” comments remain exactly as they are, in their place. BOM mark at the beginning
	(Notepad) is removed when the first line is an address: the plugin would not recognize
	it. -> (new text, [(line number, host)])"""
	corecturi = []
	randuri = text.splitlines(True)
	for i, rand in enumerate(randuri):
		corp = rand.rstrip("\r\n")
		capat = rand[len(corp):]
		s = _curat(corp)
		if not s or s.startswith("#"):
			continue
		adresa, semn, coada = s.partition(" #")
		adresa = _curat(adresa)
		if _MAC.fullmatch(adresa):
			continue
		nou, fel = _analiza(adresa, adauga_schema)
		bom = i == 0 and corp.startswith("\ufeff")
		if nou is None or nou == adresa:
			if bom and adresa.startswith(("http://", "https://")):
				randuri[i] = corp[1:] + capat
				corecturi.append((i + 1, _numeGazda(adresa)))
			continue
		randuri[i] = nou + semn + coada + capat
		corecturi.append((i + 1, _numeGazda(nou)))
	return "".join(randuri), corecturi


def _numeGazda(adresa):
	"""host only, for log: without account, password, path, and parameters"""
	rest = adresa.split("://", 1)[-1]
	gp = re.match(r"[^/?#]*", rest).group(0).rpartition("@")[2]
	return gp.rsplit(":", 1)[0] if not gp.startswith("[") else gp.partition("]")[0] + "]"


_lacat = threading.Lock()
_corectate = {}   # path -> file signature after the last completed check
_vazute = {}      # path -> signature seen in the previous cycle (watcher waits one cycle without change)
_fir = None


def _semn(st):
	return (st.st_mtime_ns, st.st_size, st.st_ino)


def _azi(t):
	return time.strftime("%Y%m%d", time.localtime(t))


def _scrieAtomic(cale, octeti, st=None):
	tmp = os.path.join(os.path.dirname(cale), "." + os.path.basename(cale) + ".hds-tmp")
	try:
		with open(tmp, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		if st is not None:
			os.chmod(tmp, st.st_mode & 0o7777)
			try:
				os.chown(tmp, st.st_uid, st.st_gid)
			except (OSError, AttributeError):
				pass
		os.replace(tmp, cale)
	except BaseException:
		try:
			os.unlink(tmp)
		except OSError:
			pass
		raise


def _copie(cale, octeti, st, acum):
	"""copy of the old file next to it, at most one per day; -> copy path"""
	copie = cale + SUFIX_COPIE
	try:
		if _azi(os.stat(copie).st_mtime) == _azi(acum):
			return copie
	except OSError:
		pass
	_scrieAtomic(copie, octeti, st)
	try:
		os.utime(copie, (acum, acum))
	except OSError:
		pass
	return copie


def verificaFisier(cale, adauga_schema=True, asteapta=False, jurnal=print, acum=None):
	"""Corrects the file when it has changed since the last check. asteapta=True (watcher): only after a cycle in which the
	file has no longer changed (whoever writes it has finished). -> number of corrected lines."""
	with _lacat:
		try:
			st = os.stat(cale)
		except OSError:
			_corectate.pop(cale, None)
			_vazute.pop(cale, None)
			return 0
		semn = _semn(st)
		if _corectate.get(cale) == semn:
			return 0
		# a link (for example to a disk file, edited from the PC) remains a link: the file it points to is written
		real = os.path.realpath(cale)
		if asteapta and _vazute.get(cale) != semn:
			_vazute[cale] = semn
			return 0
		_vazute[cale] = semn
		if st.st_size > MAX_OCTETI:
			_corectate[cale] = semn
			return 0
		try:
			with open(real, "rb") as f:
				vechi = f.read(MAX_OCTETI + 1)
		except OSError:
			return 0
		if len(vechi) != st.st_size:
			return 0              # written right now: next cycle
		try:
			nou, corecturi = corecteazaRanduri(vechi.decode("utf-8", "surrogateescape"), adauga_schema)
		except Exception as e:
			# a mistake of ours on a specific file: only once, not every cycle
			jurnal("%s %s: %s: %s" % (ETICHETA, cale, type(e).__name__, e))
			_corectate[cale] = semn
			return 0
		if not corecturi:
			_corectate[cale] = semn
			return 0
		try:
			if _semn(os.stat(real)) != semn:
				return 0          # changed right now: next cycle
			acum = time.time() if acum is None else acum
			copie = _copie(real, vechi, st, acum)
			_scrieAtomic(real, nou.encode("utf-8", "surrogateescape"), st)
			_corectate[cale] = _vazute[cale] = _semn(os.stat(cale))
		except OSError as e:
			jurnal("%s %s: nu am putut scrie corectura: %s" % (ETICHETA, cale, e))
			_corectate[cale] = semn
			return 0
	jurnal("%s %s: am corectat %d %s (%s); copia de dinainte: %s" % (ETICHETA, cale, len(corecturi),
		"adresa scrisa gresit" if len(corecturi) == 1 else "adrese scrise gresit",
		", ".join("randul %d %s" % c for c in corecturi), copie))
	return len(corecturi)


def verificaToate(asteapta=True, fisiere=None):
	n = 0
	for perechi in (FISIERE if fisiere is None else fisiere).values():
		for cale, adauga_schema in perechi:
			try:
				n += verificaFisier(cale, adauga_schema, asteapta=asteapta)
			except Exception as e:
				print("%s %s: %s" % (ETICHETA, cale, e))
	return n


def laDeschidere(cale_plugin):
	"""Right before opening a plugin with an address file (Plugins/Plugin.py, PluginDescriptor.deschide): a
	stat() and, only if the file has changed, correction. For other plugins does nothing."""
	perechi = FISIERE.get(os.path.basename((cale_plugin or "").rstrip("/")))
	if perechi:
		verificaToate(asteapta=False, fisiere={"": perechi})


def _bucla():
	verificaToate(asteapta=False)     # at startup, on the spot
	while True:
		time.sleep(PAUZA_S)
		verificaToate(asteapta=True)


def pornestePaznic():
	"""From mytest.py, at interface startup: watcher thread (once), with the first check right at startup. Main
	thread waits for nothing."""
	global _fir
	if _fir is not None:
		return
	_fir = threading.Thread(target=_bucla, name="HdsAdresa", daemon=True)
	_fir.start()
