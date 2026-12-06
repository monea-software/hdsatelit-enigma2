# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAdresa.py: adresa scrisa de om se corecteaza singura (ADR0512A, 05.12.2026).
#
# De ce: in asistenta AS446 (04.12.2026) un om avea in /etc/enigma2/estalker/e-portals.txt patru adrese scrise „http//”
# (fara „:”). EStalker (processfiles.py) ia drept adresa numai randurile care incep exact cu „http://” sau „https://”, deci
# le sarea, iar MAC-urile de sub ele ajungeau la portalul de dinainte; unul nu mai raspundea si ecranul statea ~160 s.
# Eduard (05.12, 00:19): „chiar daca nu scrie nici http, nici bari, nici puncte; omul chiar daca scrie doar adresa, sa faca
# receptorul corectia automat intern”.
#
# corecteaza(text): o singura functie pentru tot ce scrie omul. Repara prefixul schemei („http//”, „http:/”, „http:”,
# „http;//”, „http:\\”, „htp://”, „hhtp://”, „HTTP://”, „https//”, „http://http//”, spatii in jurul lui) si pune http:// in
# fata unei gazde scrise fara schema („gazda:port/c”, „www.gazda”, o adresa IP). Restul adresei ramane cum l-a scris omul:
# gazda nu trece la litere mici, calea nu primeste /c/, portul nu se inventeaza, u:p@gazda ramane (se muta numai in forma
# corecta). https ramane https. E idempotenta: o adresa buna iese neschimbata. Ce nu seamana a gazda (un nume, un MAC in
# orice forma, o cale de fisier, alta schema: rtsp, udp, hds:) ramane exact cum e.
#
# Unde se aplica:
#   - campurile noastre (aceleasi functii pentru televizor si pagina web): listele M3U, contul Xtream si portalul Stalker
#     (HdsIptvClient._verificaDate si _baze, deci si sursele salvate inainte cu „http//”), ghidul XMLTV
#     (HdsIptvClient.verificaOptiuni), adresele DVB-I puse de mana (HdsDvbISetari.adaugaUrl), textul sau fisierul cu liste
#     (HdsIptvTransfer). pentruCamp(): schema scrisa gresit se repara mereu (o gazda „http” nu exista); http:// se pune
#     numai cand verificarea de acum ar refuza ce a scris omul. Ce era primit pana acum ramane neschimbat (Xtream si Stalker
#     fara schema incearca intai https: HdsIptvClient._baze).
#   - fisierele pluginurilor straine (FISIERE): paznicul (pornestePaznic, din mytest.py) le citeste pe un fir al lui la
#     cateva secunde, numai cand s-au schimbat (marime, data, inod) si au stat neschimbate o tura; PluginDescriptor.deschide
#     (Plugins/Plugin.py) le verifica si chiar inainte de deschiderea pluginului (laDeschidere), ca o editare prin FTP facuta
#     acum o clipa sa fie prinsa. Se corecteaza numai randurile care sunt in intregime o adresa (cu „ #nume” la coada, ca in
#     EStalker); MAC-urile raman pe randurile lor, sub portalul lor; randurile goale si comentariile „#” raman neatinse.
#     Pluginul ramane neschimbat. Inainte de scriere: copia fisierului vechi langa el (<nume>.inainte-de-corectare), cel mult
#     una pe zi; scrierea e atomica (temporar + fsync + os.replace, cu drepturile fisierului); in jurnalul interfetei un rand
#     cu fisierul, randul si gazda (fara cale si parametri: acolo pot fi contul si parola).
#     EStalker: formatul e verificat in sursa lui (processfiles.py), deci si „gazda:port/c” fara schema primeste http://.
#     XStreamity, Bouquet Maker Xtream, XKlass, JediMakerXtream: formatul (o adresa pe rand, „#” = comentariu) nu e verificat
#     in sursa lor, deci numai schema scrisa gresit.
#
# Atentie (AS446): daca o adresa corectata e a unui portal care nu mai raspunde, MAC-urile ei se intorc la el si EStalker
# poate tine iar firul principal cat il incearca (randul AS441 din TODO: mesajul pe ecran cand un plugin strain tine firul
# principal). Corectia ramane: MAC-urile stau acum sub portalul scris de om, nu sub altul.
#
# Fisierul nu importa nimic din enigma2: probele de pe PC (test_adr0512a_adrese_080.py) il folosesc ca atare.

import os
import re
import threading
import time

ETICHETA = "[HdsAdresa]"

# fisierele pluginurilor straine: dosarul pluginului (Plugins/Extensions/<nume>) -> [(cale, http:// si fara schema)]
FISIERE = {
	"EStalker": [("/etc/enigma2/estalker/e-portals.txt", True)],
	"XStreamity": [("/etc/enigma2/xstreamity/playlists.txt", False)],
	"BouquetMakerXtream": [("/etc/enigma2/bouquetmakerxtream/playlists.txt", False)],
	"XKlass": [("/etc/enigma2/xklass/playlists.txt", False)],
	"JediMakerXtream": [("/etc/enigma2/jediplaylists/playlists.txt", False)],
}
SUFIX_COPIE = ".inainte-de-corectare"
PAUZA_S = 5               # o tura a paznicului: cativa stat() pe fisiere mici
MAX_OCTETI = 1024 * 1024  # un fisier mai mare nu e o lista scrisa de om: nu se atinge

# semnele care nu se vad si spatiile de la capete (BOM, spatiu fara rupere, latime zero)
_INVIZIBILE = "\ufeff\u200b\u200c\u200d\u2060\xa0"
# schema: litere apropiate de http (htp, hhtp, htttp, httpp, ttp, htpt, hptt) si poate s; despartitorul are cel putin un
# ':', ';', '/' sau '\'; '.' si ',' numai langa o bara
_SCHEMA = re.compile(r"(?i)(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)(?P<s>s{0,2})(?P<sep>[\s:;,.\uff1a/\\\uff0f]*)")
_SEP_TARE = re.compile(r"[:;\uff1a/\\\uff0f]")
_BARA = re.compile(r"[/\\\uff0f]")
_ALTA_SCHEMA = re.compile(r"(?i)^[a-z][a-z0-9+.-]{0,23}://")
# alte scheme scrise fara // („udp:@239.1.1.1:1234”, „hds:italia-internet”): raman cum sunt
_ALTE_SCHEME = frozenset(("rtsp", "rtsps", "rtmp", "rtmps", "rtmpt", "rtmpe", "rtp", "udp", "tcp", "mms", "mmsh", "mmst",
	"srt", "rist", "ftp", "ftps", "sftp", "file", "smb", "nfs", "hds", "dvb", "satip", "ws", "wss", "data", "mailto",
	"javascript", "about", "acestream", "magnet", "plugin", "service"))
# un MAC in orice forma (ca HdsIptvTransfer._MAC): nu e niciodata o gazda
_MAC = re.compile(r"(?:[0-9a-fA-F]{2}(?:[:.-][0-9a-fA-F]{2}){5}|[0-9a-fA-F]{4}(?:\.[0-9a-fA-F]{4}){2}|[0-9a-fA-F]{12})")
_ETICHETA_GAZDA = re.compile(r"(?u)^[^\W_](?:[\w-]{0,62}[^\W_])?$")
_IPV4 = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
_IPV6 = re.compile(r"^\[[0-9A-Fa-f:.]{2,45}\]$")
_TLD = re.compile(r"(?iu)^(?:[^\W\d_]{2,63}|xn--[a-z0-9-]{1,59})$")
# terminatii de fisier: „lista.txt” sau „epg.xml” fara schema, port si cale nu sunt o gazda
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
	"""True cand autoritatea (fara spatii) e o gazda: [u:p@]gazda[:port]. Fara schema trebuie sa semene a gazda de internet:
	adresa IP, nume cu punct si terminatie de litere, localhost, sau un nume cu port."""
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
	"""rest -> (autoritatea, coada de la prima / ? # incolo, neatinsa). Din autoritate pleaca numai spatiile de langa
	: . @ [ ] („gazda.example : 80”); un spatiu intre doua litere („a b”) ramane, deci gazda nu trece: nu se lipesc
	doua cuvinte intr-un nume ghicit."""
	m = re.match(r"[^/?#]*", rest)
	autoritate = re.sub(r"\s*([:.@\[\]])\s*", r"\1", m.group(0)).strip()
	return autoritate, rest[m.end():]


def _analiza(text, adauga_schema=True):
	"""-> (adresa corectata, fel) sau (None, None) cand nu e de corectat; fel: "schema" (prefixul scris gresit) sau
	"fara schema" (http:// pus in fata)."""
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
		# fara schema, „nume@gazda” fara parola e o adresa de e-mail, nu un cont
		if "@" in autoritate and ":" not in autoritate.rpartition("@")[0]:
			return None, None
		if not _gazda(autoritate, False, bool(coada.strip("/"))):
			return None, None
		return "http://" + autoritate + coada, "fara schema"
	https = bool(m.group("s"))
	inverse = "\\" in m.group("sep")
	# schema scrisa de doua ori („http://http//gazda”): ramane ultima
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
	"""Adresa scrisa de om -> adresa buna; ce nu se poate ghici iese neschimbat. adauga_schema=False: numai schema scrisa
	gresit se repara, o gazda fara schema ramane fara."""
	nou, _fel = _analiza(text, adauga_schema)
	if nou is None:
		return text
	return nou


def schemaGresita(text):
	"""True cand textul incepe cu o schema http scrisa altfel decat „http://” sau „https://”."""
	nou, fel = _analiza(text, False)
	return fel == "schema" and nou != _fara_ghilimele(_curat(text))


def pentruCamp(text, bun):
	"""Un camp al nostru: ce a scris omul, corectat numai cand ajuta. bun(text) e verificarea de acum a campului (adevarat
	cand il primeste). Schema scrisa gresit se repara mereu; http:// in fata si spatiile, numai cand verificarea ar refuza
	ce a scris omul. Corectura se ia numai daca trece verificarea; altfel ramane textul omului (si eroarea de pana acum)."""
	if not isinstance(text, str):
		return text
	nou = corecteaza(text)
	if nou == text or not bun(nou):
		return text
	if schemaGresita(text) or not bun(text):
		return nou
	return text


# adresele din text liber (lista lipita, fisierul cu liste): numai schema scrisa gresit, la inceputul unui cuvant sau dupa o
# eticheta (portal=, Portal:); nu in parametrii altei adrese (?u=http//...) si nu cu bara inversa (\/ e buna intr-un JSON)
# O adresa care incepe deja cu http:// sau https:// (litere mici) nu se potriveste deloc, in afara de schema scrisa de doua
# ori: o lista de 5,7 MB cu 80.000 de adrese trecea altfel prin Python la fiecare (2 s pe PC), acum numai expresia (C).
_IN_TEXT = re.compile(r"(?i)(?<![^\s\"'<>(\[{,;|=:])"
	r"(?!(?-i:https?://)(?!(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)s{0,2}[:;\uff1a/\uff0f]))"
	r"(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)s{0,2}[:;\uff1a/\uff0f][^\s\"'<>]*")


MAX_IN_TEXT = 256 * 1024   # textul lipit sau o lista de surse; o lista de canale mare (#EXTM3U, MB) vine de la furnizor


def corecteazaInText(text):
	"""Textul lipit de om sau un fisier cu liste: fiecare adresa cu schema scrisa gresit, corectata pe loc; restul textului
	ramane caracter cu caracter. O lista de canale (#EXTM3U) sau un text mai mare de MAX_IN_TEXT ramane cum e: adresele de
	acolo le scrie furnizorul, iar trecerea prin tot textul ar costa secunde pe receptor."""
	if not isinstance(text, str) or len(text) > MAX_IN_TEXT or "tp" not in text.lower():
		return text
	if text.lstrip("\ufeff \t\r\n")[:7].upper() == "#EXTM3U":
		return text

	def inlocuieste(m):
		cuvant = m.group(0)
		s, i = m.string, m.start()
		if i and s[i - 1] in "=:":
			# „portal=http//...” sau „Portal:http//...” da; „...?u=http//...” (parametrul altei adrese) nu
			j = max(s.rfind(c, 0, i) for c in " \t\r\n") + 1
			if any(c in s[j:i] for c in "/?&.@"):
				return cuvant
		nou, fel = _analiza(cuvant, False)
		if fel != "schema" or "\\" in cuvant.split("//", 1)[0]:
			return cuvant
		return nou
	return _IN_TEXT.sub(inlocuieste, text)


# ------------------------------------------------------------------ fisierele pluginurilor straine

def corecteazaRanduri(text, adauga_schema=True):
	"""Fisierul unui plugin strain, rand cu rand. Se corecteaza numai randurile care sunt in intregime o adresa (cu
	„ #nume” la coada); MAC-urile, randurile goale si comentariile „#” raman exact cum sunt, la locul lor. Semnul BOM de la
	inceput (Notepad) se scoate cand primul rand e o adresa: pluginul nu l-ar recunoaste.
	-> (textul nou, [(numarul randului, gazda)])"""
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
	"""numai gazda, pentru jurnal: fara cont, parola, cale si parametri"""
	rest = adresa.split("://", 1)[-1]
	gp = re.match(r"[^/?#]*", rest).group(0).rpartition("@")[2]
	return gp.rsplit(":", 1)[0] if not gp.startswith("[") else gp.partition("]")[0] + "]"


_lacat = threading.Lock()
_corectate = {}   # cale -> semnul fisierului dupa ultima verificare terminata
_vazute = {}      # cale -> semnul vazut la tura de dinainte (paznicul asteapta o tura fara schimbare)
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
	"""copia fisierului vechi langa el, cel mult una pe zi; -> calea copiei"""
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
	"""Corecteaza fisierul cand s-a schimbat de la ultima verificare. asteapta=True (paznicul): numai dupa o tura in care
	fisierul n-a mai fost schimbat (cine il scrie a terminat). -> numarul randurilor corectate."""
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
		# o legatura (de pilda spre un fisier de pe disc, editat de pe PC) ramane legatura: se scrie fisierul spre care duce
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
			return 0              # se scrie chiar acum: tura urmatoare
		try:
			nou, corecturi = corecteazaRanduri(vechi.decode("utf-8", "surrogateescape"), adauga_schema)
		except Exception as e:
			# o greseala a noastra pe un fisier anume: o singura data, nu la fiecare tura
			jurnal("%s %s: %s: %s" % (ETICHETA, cale, type(e).__name__, e))
			_corectate[cale] = semn
			return 0
		if not corecturi:
			_corectate[cale] = semn
			return 0
		try:
			if _semn(os.stat(real)) != semn:
				return 0          # s-a schimbat chiar acum: tura urmatoare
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
	"""Chiar inainte de deschiderea unui plugin cu fisier de adrese (Plugins/Plugin.py, PluginDescriptor.deschide): un
	stat() si, numai daca fisierul s-a schimbat, corectura. Pentru celelalte pluginuri nu face nimic."""
	perechi = FISIERE.get(os.path.basename((cale_plugin or "").rstrip("/")))
	if perechi:
		verificaToate(asteapta=False, fisiere={"": perechi})


def _bucla():
	verificaToate(asteapta=False)     # la pornire, pe loc
	while True:
		time.sleep(PAUZA_S)
		verificaToate(asteapta=True)


def pornestePaznic():
	"""Din mytest.py, la pornirea interfetei: firul paznicului (o singura data), cu prima verificare chiar la pornire. Firul
	principal nu asteapta nimic."""
	global _fir
	if _fir is not None:
		return
	_fir = threading.Thread(target=_bucla, name="HdsAdresa", daemon=True)
	_fir.start()
