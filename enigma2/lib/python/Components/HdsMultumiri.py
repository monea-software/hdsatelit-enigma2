# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsMultumiri: thank you row for all beta testers, at the bottom of "About image" (Screens/Information.py,
HdsAbout.populate; web page /information/about takes the same text).

Names come from the server (https://stb.hdsatelit.com/forum/testeri.json, public list of testers), already in order:
most tester XP first, at equal XP whoever registered earlier. The image takes only the "name" field, in the order
received (no custom sorting), so a new tester appears without a new image. Only names chosen by testers on the
site and forum; the server sends nothing else.

The total (MUL1412A): the public list also has the testers who chose no name (field "total" of the server, for example 759, of
which 51 with a name). The copy keeps "total", and below the row of names comes "And N more beta testers who chose not to show
their name." (N = total - names shown; lista_cu_total, text_fara_nume), so the list does not look shorter than it is. A copy
without "total" (from before) does not show the row.

Two copies, same format {"v": 1, "updated": <unix, from server>, "names": [...], "total": N}:
  - in image: ${datadir}/enigma2/multumiri-testeri.json (data/multumiri-testeri.json, rebuilt at each version
    by multumiri_versiune.py --despre), for the receiver without internet;
  - on receiver: /etc/enigma2/hds-multumiri.json, written atomically by actualizeaza(). The copy with the newer "updated"
    is shown; in case of a tie, the one on
the receiver. actualizeaza() requests the list at most once a day (receiver copy older than a day, calculated from
its write time, and no attempt in the last day since interface start); a bad response or lack of network changes
nothing. porneste() calls it on a separate thread when "About image" is opened (on TV or web); the screen shows what
it has, and a new list is seen at the next opening. Without the receiver copy folder (on PC) it requests nothing.

Names are cleaned: no control or format characters (direction, zero-width), spaces joined into one (otherwise the
table would split the row into label/value), at most LUNGIME_MAX signs (a longer one is shortened with a typographic
"...", so the tester remains on the list), at most NUME_MAX names.

Blue, like on page /testeri/ of the site: beta testers who sent their own receiver to HD Satelit (field
"receptor_trimis": true in testeri.json, set by the team in forum moderation) have their names as a label, blue text on
white background (same background on dark theme), and below the row is the legend (LEGEND), with the same label as an example
(bucati_legenda), only when there is at least one. The copy receives the "sent" key (their names, cleaned
like the rest, only those in "name"); without any, the key is missing, so old copies remain valid. lista() gives the names
and the blue ones from the same copy; bucati_albastre() gives the table on the TV and the web page the row
in pieces [(text, blue)] and the legend, to draw them colored (the enigma2 text has no color codes).

Manufacturers who help us: producatori() reads the list from the image (data/multumiri-producatori.json) and
gives the companies with reasons; HdsAbout.populate puts them in the "Thanks" section, before the testers row.

Contributors (whoever sends us code, fixes, plugins or graphics used in the image is listed as a contributor, on the site and in
the image): contributori(language) gives [(name, contribution, in receiver language)], below
manufacturers, like the Contributors section on the /dezvoltatori/ page of the site. Same list from two copies, as with
testers: ${datadir}/enigma2/contributori.json (data/contributori.json, rebuilt at each version by
multumiri_versiune.py --despre from image-site/data/contributori.json) and /etc/enigma2/hds-contributori.json, fetched once a day
from https://stb.hdsatelit.com/contributori.json (written by fa_situl.py), so a new contributor or one removed at his request is
seen without a new image. Format: {"v": 1, "updated": "YYYY-MM-DD HH:MM", "contributors": [{"name", "date", "what": {language:
text}}]}; the copy with the newer "updated" is shown (in case of a tie the one on the receiver), so a shorter list also passes;
an empty list is fine (section does not appear). The "what" text comes from the file in the receiver's language, otherwise
in English, otherwise in Romanian; names are not translated.

Clean module (no enigma on load): tests on PC in test_multumiri_testeri_0621.py,
test_testeri_albastri_0611.py, test_multumiri_producatori_mu_074.py and test_ctb_contributori_077.py.
"""

import json
import os
import re
import threading
import time

NUME_IMAGINE = "multumiri-testeri.json"
CALE_IMAGINE = None                       # None: ${datadir}/enigma2/multumiri-testeri.json; tests set another path
CALE_RECEPTOR = "/etc/enigma2/hds-multumiri.json"
URL = "https://stb.hdsatelit.com/forum/testeri.json"
TIMP = 10.0                               # seconds, for connection and each read
MARIME_MAX = 2 * 1024 * 1024              # bytes of the response and of a copy
NUME_MAX = 1000
LUNGIME_MAX = 40
ZI = 24 * 3600

NOU = "nou"
SARIT = "sarit"
EROARE = "eroare"

# control characters (C0, C1) and formatting (text direction, zero-width, line and paragraph separators)
_ASCUNSE = re.compile(u"[\x00-\x1f\x7f-\x9f­؜᠎​-‏ -‮⁠-⁯﻿￹-￻]")
_STARE = {"incercare": None, "incercare_contributori": None, "fir": None}


def N_(text):
	"""Marker for xgettext (--keyword=N_): text is translated at use."""
	return text


TEXT = N_("Mulțumim tuturor beta testerilor care au participat la realizarea imaginii HD Satelit: %s.")
LEGENDA = N_("Cu albastru: beta testerii care și-au trimis propriul receptor la HD Satelit, pentru probe și pentru "
	"îmbunătățirea imaginii E2 HD Satelit.")
# the row below the names (MUL1412A): how many testers are on the list without a chosen name (total - names shown)
TEXT_FARA_NUME = N_("Și încă %d beta testeri care au ales să nu-și arate numele.")
TOTAL_MAX = 10000000


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsMultumiri] %s" % text)


def cale_imagine():
	"""Copy included with the image: ${datadir}/enigma2/multumiri-testeri.json."""
	if CALE_IMAGINE:
		return CALE_IMAGINE
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/enigma2/" + NUME_IMAGINE)
	except Exception:
		return "/usr/share/enigma2/" + NUME_IMAGINE


# ---------------------------------------------------------------- names

def curat(nume):
	"""A clean name, or "" (not a string or nothing remains of it)."""
	if not isinstance(nume, str):
		return ""
	nume = " ".join(_ASCUNSE.sub(" ", nume).split())
	if len(nume) > LUNGIME_MAX:
		nume = nume[:LUNGIME_MAX - 1].rstrip() + u"…"
	return nume


def curata(lista):
	"""Cleaned names, in the order received, at most NUME_MAX; those that remain nothing are skipped, and a name that
	appears a second time (same person with forum account and receiver account, MLT0812A) remains only the first time."""
	rez = []
	vazute = set()
	for n in lista if isinstance(lista, list) else []:
		n = curat(n)
		if n and n.lower() not in vazute:
			vazute.add(n.lower())
			rez.append(n)
			if len(rez) >= NUME_MAX:
				break
	return rez


def _actualizat(valoare, rezerva=0):
	if isinstance(valoare, bool) or not isinstance(valoare, (int, float)) or valoare <= 0:
		return int(rezerva)
	return int(valoare)


def _total(valoare, rezerva=0):
	"""A number of testers: an integer (not bool) between 0 and TOTAL_MAX; otherwise `rezerva`."""
	if isinstance(valoare, bool) or not isinstance(valoare, int) or not 0 <= valoare <= TOTAL_MAX:
		return int(rezerva)
	return valoare


def _albastri(lista, nume):
	"""Cleaned blue names, only those that are also in `nume`, without duplicates, in the order from `nume`."""
	ale = set(curata(lista))
	return [n for i, n in enumerate(nume) if n in ale and n not in nume[:i]]


def copie_din_raspuns(corp, acum=None):
	"""Server response (bytes) -> bytes of the copy {"v": 1, "updated", "names"[, "sent"]}, or None: bad response (too
	large, broken JSON, missing "testers" list, no names). "sent" = names of testers with "receptor_trimis":
	true (only true), only when there is at least one. Also used by the tool that makes the copy in the image."""
	if not isinstance(corp, bytes) or len(corp) > MARIME_MAX:
		return None
	try:
		d = json.loads(corp.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None
	if not isinstance(d, dict) or not isinstance(d.get("testeri"), list):
		return None
	testeri = [t for t in d["testeri"] if isinstance(t, dict)]
	nume = curata([t.get("nume") for t in testeri])
	if not nume:
		return None
	copie = {"v": 1, "actualizat": _actualizat(d.get("actualizat"), time.time() if acum is None else acum),
		"nume": nume}
	# "total": all the testers of the public list, also those without a chosen name (field "total" of the server, otherwise how many
	# entries the list has), without the repeated names (one person with two accounts is shown once, so is not counted as
	# nameless either); never less than the names
	toate = [n for n in (curat(t.get("nume")) for t in testeri) if n]
	dubluri = len(toate) - len(set(n.lower() for n in toate))
	total = _total(d.get("total"), len(testeri))
	copie["total"] = max(total - dubluri, len(nume))
	trimis = _albastri([t.get("nume") for t in testeri if t.get("receptor_trimis") is True], nume)
	if trimis:
		copie["trimis"] = trimis
	return (json.dumps(copie, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def _citeste_copie(cale):
	"""(updated, names, sent) from a copy, or None (missing, broken, no names); sent = [] when
	key is missing (copies from before blue)."""
	try:
		with open(cale, "rb") as f:
			date = f.read(MARIME_MAX + 1)
		if len(date) > MARIME_MAX:
			return None
		d = json.loads(date.decode("utf-8"))
	except (IOError, OSError, ValueError, UnicodeDecodeError):
		return None
	if not isinstance(d, dict) or d.get("v") != 1:
		return None
	nume = curata(d.get("nume"))
	if not nume:
		return None
	trimis = d.get("trimis")
	# "total" missing (copies from before MUL1412A) = only the names, so the row of the nameless ones does not appear
	total = max(_total(d.get("total"), len(nume)), len(nume))
	return _actualizat(d.get("actualizat")), nume, _albastri(trimis if isinstance(trimis, list) else [], nume), total


def _copia():
	"""(updated, names, sent, total) of the copy to show: the one on the receiver, otherwise the one in the image (and the one in
	the image when it is newer, after a new version on a receiver without internet), otherwise None."""
	receptor = _citeste_copie(CALE_RECEPTOR)
	imagine = _citeste_copie(cale_imagine())
	if receptor and (not imagine or receptor[0] >= imagine[0]):
		return receptor
	return imagine


def lista():
	"""(name, sent) to show, from the same copy (_copia), otherwise ([], [])."""
	copie = _copia()
	return (copie[1], copie[2]) if copie else ([], [])


def lista_cu_total():
	"""(name, sent, nameless) from the same copy (_copia): nameless = total - names shown, how many testers are on the
	public list without a chosen name; otherwise ([], [], 0)."""
	copie = _copia()
	if not copie:
		return [], [], 0
	return copie[1], copie[2], max(0, copie[3] - len(copie[1]))


def text_fara_nume(fara_nume, traducere=None):
	"""The translated TEXT_FARA_NUME; "" when N is not a positive integer (the row does not appear). A translation with any % other
	than a single %d is replaced by the Romanian sentence."""
	if isinstance(fara_nume, bool) or not isinstance(fara_nume, int) or fara_nume <= 0:
		return ""
	try:
		tradus = (traducere or _t)(TEXT_FARA_NUME)
	except Exception:
		tradus = TEXT_FARA_NUME
	if not isinstance(tradus, str) or tradus.count("%") != 1 or tradus.count("%d") != 1:
		tradus = TEXT_FARA_NUME
	return tradus % fara_nume


def nume():
	"""Name to show (list()), excluding the blue ones."""
	return lista()[0]


def _sablon(traducere=None):
	"""Translated phrase, if it has a single %s and no other %; otherwise the Romanian one."""
	try:
		tradus = (traducere or _t)(TEXT)
	except Exception:
		tradus = TEXT
	if not isinstance(tradus, str) or tradus.count("%") != 1 or tradus.count("%s") != 1:
		return TEXT
	return tradus


def text(lista=None, traducere=None):
	"""Translated phrase with names joined by ", "; if no names, "" (row does not appear)."""
	lista = nume() if lista is None else lista
	if not lista:
		return ""
	insiruire = ", ".join(lista)
	try:
		return (traducere or _t)(TEXT) % insiruire
	except (TypeError, ValueError):
		return TEXT % insiruire


def legenda(trimis, traducere=None):
	"""Legend below the row, translated; "" when there are no blue names (legend does not appear)."""
	if not trimis:
		return ""
	try:
		rez = (traducere or _t)(LEGENDA)
	except Exception:
		rez = LEGENDA
	return rez if isinstance(rez, str) and rez else LEGENDA


def segmente(lista, trimis, traducere=None):
	"""The thank you row in pieces [(text, blue)], glued back = text(list): the names from `trimis` are blue, the rest
	(phrase, commas) are not. Neighboring pieces of the same type are joined; without any name, []."""
	if not lista:
		return []
	inainte, dupa = _sablon(traducere).split("%s")
	albastri = set(trimis or [])
	rez = []

	def pune(bucata, albastru):
		if not bucata:
			return
		if rez and rez[-1][1] == albastru:
			rez[-1] = (rez[-1][0] + bucata, albastru)
		else:
			rez.append((bucata, albastru))

	pune(inainte, False)
	for i, n in enumerate(lista):
		if i:
			pune(", ", False)
		pune(n, n in albastri)
	pune(dupa, False)
	return rez


def bucati_albastre(traducere=None):
	"""For the TV table (Screens/Information.py) and the /information/about web page: {text: pieces} with the
	credits row and legend, each as written by populate() (without " • "), and its pieces [(text, blue)]; {} when
	there are no blue names (nothing to color). The row matches only if the text is the same, so a copy changed in the
	meantime does not color anything incorrectly."""
	lista_nume, trimis = lista()
	if not lista_nume or not trimis:
		return {}
	rand = text(lista_nume, traducere)
	bucati = segmente(lista_nume, trimis, traducere)
	if "".join(b for b, _a in bucati) != rand:
		# a translation with a different % than %s: the row remains, but without blue.
		return {}
	leg = legenda(trimis, traducere)
	return {rand: bucati, leg: bucati_legenda(leg)}


def bucati_legenda(leg):
	"""Legend in pieces: what stands before the colon ("In blue") is the example-label, like the name in the row (blue
	text on white background), the rest is plain text, without the leading space (the label has its own margin).
	Without a colon, the whole legend is a label."""
	inainte, sep, dupa = leg.partition(":")
	if not sep or not inainte.strip() or not dupa.strip():
		return [(leg, True)]
	return [(inainte.strip(), True), (dupa.strip(), False)]


# ---------------------------------------------------------------- manufacturers who help us

# The "Credits" section in "About image": firms that help us, each with a short reason. The list is in the image, in
# ${datadir}/enigma2/multumiri-producatori.json (data/multumiri-producatori.json), simple data:
# {"v": 1, "manufacturers": [{"name", "logo", "unicable", "receivers"}]}; a help field has a date (YYYY-MM-DD) or
# remains empty. When a manufacturer's receivers arrive, the date is written in its "receivers" field,
# nothing else. Only firm names (brand and firm), no person names; names are not translated, reasons are.
NUME_PRODUCATORI = "multumiri-producatori.json"
CALE_PRODUCATORI = None                   # None: ${datadir}/enigma2/multumiri-producatori.json; tests set another path
PRODUCATORI_MAX = 50
TITLU_MULTUMIRI = N_("Mulțumiri")
SUBTITLU_PRODUCATORI = N_("Producători care ne ajută")
SUBTITLU_TESTERI = N_("Beta testeri")
# field from file -> reason shown, in this order
MOTIVE = (
	("sigla", N_("acordul pentru siglă în ecranele de pornire")),
	("unicable", N_("datele convertoarelor Unicable")),
	("receptoare", N_("receptoarele trimise pentru probe")),
)


def cale_producatori():
	"""List from the image: ${datadir}/enigma2/multumiri-producatori.json."""
	if CALE_PRODUCATORI:
		return CALE_PRODUCATORI
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/enigma2/" + NUME_PRODUCATORI)
	except Exception:
		return "/usr/share/enigma2/" + NUME_PRODUCATORI


def _are(valoare):
	"""A help field is completed: a string with something in it (date) or true."""
	return valoare is True or (isinstance(valoare, str) and bool(valoare.strip()))


def producatori(traducere=None):
	"""[(name, reasons)] from the list in the image, in the order from the file: reasons translated, joined by ", ". Entries without a name
	or without any completed field are skipped; missing, broken, or differently formatted list yields [] (section does not appear)."""
	try:
		with open(cale_producatori(), "rb") as f:
			date = f.read(MARIME_MAX + 1)
		if len(date) > MARIME_MAX:
			return []
		d = json.loads(date.decode("utf-8"))
	except (IOError, OSError, ValueError, UnicodeDecodeError):
		return []
	if not isinstance(d, dict) or d.get("v") != 1 or not isinstance(d.get("producatori"), list):
		return []
	tr = traducere or _t
	rez = []
	for p in d["producatori"]:
		if not isinstance(p, dict):
			continue
		nume = curat(p.get("nume"))
		motive = []
		for camp, motiv in MOTIVE:
			if _are(p.get(camp)):
				try:
					motive.append(tr(motiv) or motiv)
				except Exception:
					motive.append(motiv)
		if nume and motive:
			rez.append((nume, ", ".join(motive)))
			if len(rez) >= PRODUCATORI_MAX:
				break
	return rez


# ---------------------------------------------------------------- open source taken from others

# Open source projects from which the image took code, data, or ideas (cited in their files, with license and commit), in
# "About image", "Credits" section, under manufacturers; the /information/about web page shows the same text. Names are not
# translated, what we took is. Rule (12.11.2026): a batch that cites a new source in files adds a short row here.
SUBTITLU_SURSE = N_("Cod deschis folosit în imagine")
SURSE = (
	("OE-Alliance", N_("componentele și convertoarele cerute de teme și pluginuri, ecranul Common Interface")),
	("VU+ (open-vuplus)", N_("ora trimisă modulului CI, sfârșitul redării din fișier, plăcile Vu+")),
	("DimitarCC (e2-boxlogos)", N_("siglele receptoarelor din teme (BoxLogo)")),
	("VDR", N_("forma răspunsului cu ora pentru modulul CI")),
	("Material Symbols (Google)", N_("desenele fontului de pictograme")),
	("fissix", N_("traducerea pluginurilor scrise pentru Python 2")),
	("oZeta", N_("forma convertorului ReceiverInfo")),
	("polywasm (Evan Wallace)", N_("WebAssembly pentru aplicațiile HbbTV pe receptoarele care nu-l au")),
	# authors of plugins built by us from their source for the external feed (recipes in
	# meta-external-plugins cite the repository, author, and license; the package has the license and source next to it)
	("Taapat", N_("pluginul YouTube din feedul nostru")),
	("Anders Holst", N_("pluginul MovieCut din feedul nostru")),
	("Maros Ondrasek (mx3L)", N_("pluginul SubsSupport din feedul nostru")),
	("Coolman, betonme, Swiss-MAD", N_("pluginul Enhanced Movie Center din feedul nostru")),
	("KiddaC", N_("pluginurile XStreamity și Jedi EPG XStream din feedul nostru")),
	("Lululla", N_("pluginurile Command Center, TV Garden, freearhey, Smart TV Channel List, RSS Reader, Filmon și mmPicons din feedul nostru")),
	("mMark", N_("piconurile și temele pe care le descarcă mmPicons")),
	("dorinelu (DG Labs), pQu4k3r", N_("pluginul KidsSafe Bouquets din feedul nostru")),
	("VicTuS59", N_("pluginul GT IPTV Player Pro din feedul nostru")),
)


def surse(traducere=None):
	"""[(project, what we took, translated)], in the order from SOURCES."""
	tr = traducere or _t
	rez = []
	for nume, ce in SURSE:
		try:
			rez.append((nume, tr(ce) or ce))
		except Exception:
			rez.append((nume, ce))
	return rez


def subtitluSurse(traducere=None):
	try:
		return (traducere or _t)(SUBTITLU_SURSE) or SUBTITLU_SURSE
	except Exception:
		return SUBTITLU_SURSE


def subtitluContributori(traducere=None):
	try:
		return (traducere or _t)(SUBTITLU_CONTRIBUTORI) or SUBTITLU_CONTRIBUTORI
	except Exception:
		return SUBTITLU_CONTRIBUTORI


# ---------------------------------------------------------------- contributors (people who sent us something)

NUME_CONTRIBUTORI = "contributori.json"
CALE_CONTRIBUTORI = None                  # None: ${datadir}/enigma2/contributori.json; tests set another path
CALE_CONTRIBUTORI_RECEPTOR = "/etc/enigma2/hds-contributori.json"
URL_CONTRIBUTORI = "https://stb.hdsatelit.com/contributori.json"
MARIME_MAX_CONTRIBUTORI = 256 * 1024
CONTRIBUTORI_MAX = 200
CE_MAX = 400                              # the signs of the "what" text in a language
LIMBI_MAX = 40
SUBTITLU_CONTRIBUTORI = N_("Contributori")
_ACTUALIZAT_CONTRIBUTORI = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
_DATA_ZI = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_COD_LIMBA = re.compile(r"^[a-z]{2,3}(_[A-Z]{2})?$")


def cale_contributori():
	"""Copy arrived with the image: ${datadir}/enigma2/contributori.json."""
	if CALE_CONTRIBUTORI:
		return CALE_CONTRIBUTORI
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/enigma2/" + NUME_CONTRIBUTORI)
	except Exception:
		return "/usr/share/enigma2/" + NUME_CONTRIBUTORI


def curat_text(text, maxim=CE_MAX):
	"""A clean text (without hidden signs, spaces joined), at most `maximum` signs (a longer one is shortened with "..."),
	or "" (not a string or nothing remains of it)."""
	if not isinstance(text, str):
		return ""
	text = " ".join(_ASCUNSE.sub(" ", text).split())
	if len(text) > maxim:
		text = text[:maxim - 1].rstrip() + u"…"
	return text


def curat_nume_contributor(nume):
	"""Name as for testers (clean), without ":" (in the table the name is a label, and ": " would split the row in two)."""
	return curat(" ".join(nume.replace(":", " ").split()) if isinstance(nume, str) else nume)


def contributori_din_raspuns(corp):
	"""Bytes of a list (server response or site file) -> bytes of the clean copy {"v": 1, "updated", "contributors":
	[{"name", "date"?, "what"}]}, or None: too large, broken JSON, other format, "updated" missing or wrong. Entries without
	a name or without any "what" text are skipped; an empty list is fine (someone asked to be removed). Internal fields
	(e.g., "_about") do not pass. Also used by the tool that makes the copy in the image."""
	if not isinstance(corp, bytes) or len(corp) > MARIME_MAX_CONTRIBUTORI:
		return None
	try:
		d = json.loads(corp.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None
	if not isinstance(d, dict) or d.get("v") != 1 or not isinstance(d.get("contributori"), list):
		return None
	actualizat = d.get("actualizat")
	if not isinstance(actualizat, str) or not _ACTUALIZAT_CONTRIBUTORI.match(actualizat):
		return None
	lista = []
	for c in d["contributori"]:
		if not isinstance(c, dict) or not isinstance(c.get("ce"), dict):
			continue
		nume = curat_nume_contributor(c.get("nume"))
		ce = {}
		for limba, text in c["ce"].items():
			text = curat_text(text)
			if isinstance(limba, str) and _COD_LIMBA.match(limba) and text and len(ce) < LIMBI_MAX:
				ce[limba] = text
		if not nume or not ce:
			continue
		intrare = {"nume": nume}
		if isinstance(c.get("data"), str) and _DATA_ZI.match(c["data"]):
			intrare["data"] = c["data"]
		intrare["ce"] = ce
		lista.append(intrare)
		if len(lista) >= CONTRIBUTORI_MAX:
			break
	copie = {"v": 1, "actualizat": actualizat, "contributori": lista}
	return (json.dumps(copie, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def _citeste_contributori(cale):
	"""(updated, clean list) from a copy, or None (missing, broken, other format)."""
	try:
		with open(cale, "rb") as f:
			date = f.read(MARIME_MAX_CONTRIBUTORI + 1)
	except (IOError, OSError):
		return None
	octeti = contributori_din_raspuns(date)
	if octeti is None:
		return None
	d = json.loads(octeti.decode("utf-8"))
	return d["actualizat"], d["contributori"]


def lista_contributori():
	"""Entries to show: the copy on the receiver, otherwise the one in the image (and the one in the image when it is newer, after a new
	version on a receiver without internet), otherwise []."""
	receptor = _citeste_contributori(CALE_CONTRIBUTORI_RECEPTOR)
	imagine = _citeste_contributori(cale_contributori())
	if receptor and (not imagine or receptor[0] >= imagine[0]):
		return receptor[1]
	return imagine[1] if imagine else []


def _text_in_limba(ce, limba):
	"""The "what" text in the receiver's language (ro_RO, then ro), otherwise in English, otherwise in Romanian, otherwise the first one."""
	limba = limba if isinstance(limba, str) else ""
	for cheie in (limba, limba.split("_")[0].lower(), "en", "ro"):
		if cheie and ce.get(cheie):
			return ce[cheie]
	return next(iter(ce.values()), "")


def contributori(limba=None):
	"""[(name, what they brought)] in the order from the list; `limba` = receiver language (language.getLanguage(), for example "pl_PL"),
	given by the screen so the module remains enigma-free; without it, English."""
	return [(c["nume"], _text_in_limba(c["ce"], limba)) for c in lista_contributori()]


def titluri(traducere=None):
	"""(section title, producers subtitle, testers subtitle), translated."""
	tr = traducere or _t
	rez = []
	for text in (TITLU_MULTUMIRI, SUBTITLU_PRODUCATORI, SUBTITLU_TESTERI):
		try:
			rez.append(tr(text) or text)
		except Exception:
			rez.append(text)
	return tuple(rez)


# ---------------------------------------------------------------- update from server

def _citeste_url(url, timp, limita):
	from urllib.request import Request, urlopen
	cerere = Request(url, headers={"User-Agent": "hdsatelit-receptor/1", "Accept-Encoding": "identity",
		"Accept": "application/json"})
	r = urlopen(cerere, timeout=timp)
	try:
		lung = r.headers.get("Content-Length")
		if lung and lung.isdigit() and int(lung) > limita:
			raise ValueError("prea mare (%s octeti)" % lung)
		date = r.read(limita + 1)
	finally:
		r.close()
	if len(date) > limita:
		raise ValueError("prea mare (peste %d octeti)" % limita)
	return date


def _scrie_atomic(cale, octeti):
	"""Temporary file next to the good one, fsync, os.replace; a crash leaves the old copy untouched."""
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except BaseException:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _e_timpul(cale, cheie, acum=None):
	"""Is the list requested now? Only on the receiver (copy folder `cale` exists), at most one attempt per day from interface
	startup (_STATE[key]), and only when the copy on the receiver is missing, is older than a day, or has a time in the future
	(clock set only after writing)."""
	acum = time.time() if acum is None else acum
	if not os.path.isdir(os.path.dirname(cale) or "."):
		return False
	ultima = _STARE.get(cheie)
	if ultima is not None and 0 <= acum - ultima < ZI:
		return False
	try:
		varsta = acum - os.path.getmtime(cale)
	except OSError:
		return True
	return not 0 <= varsta < ZI


def e_timpul(acum=None):
	"""Tester list (_e_time on the copy on receiver CALE_RECEPTOR)."""
	return _e_timpul(CALE_RECEPTOR, "incercare", acum)


def e_timpul_contributori(acum=None):
	"""Contributor list (_e_time on CALE_CONTRIBUTORI_RECEPTOR, with its separate attempt)."""
	return _e_timpul(CALE_CONTRIBUTORI_RECEPTOR, "incercare_contributori", acum)


def actualizeaza(acum=None, citeste_url=None):
	"""List from the server, written atomically to the copy on the receiver when it is good. Blocking (separate
	thread). -> (state, message): NEW (written), SKIPPED (not time yet), or ERROR (nothing changed)."""
	acum = time.time() if acum is None else acum
	if not e_timpul(acum):
		return SARIT, "nu e timpul"
	_STARE["incercare"] = acum
	try:
		corp = (citeste_url or _citeste_url)(URL, TIMP, MARIME_MAX)
	except Exception as e:
		return EROARE, "%s: %s" % (type(e).__name__, e)
	octeti = copie_din_raspuns(corp, acum)
	if octeti is None:
		return EROARE, "raspuns respins"
	try:
		_scrie_atomic(CALE_RECEPTOR, octeti)
	except (IOError, OSError) as e:
		return EROARE, "scriere: %s" % e
	copie = json.loads(octeti.decode("utf-8"))
	return NOU, "%d nume din %d" % (len(copie["nume"]), copie["total"])


def actualizeaza_contributori(acum=None, citeste_url=None):
	"""Contributors list from the server, written atomically to the copy on the receiver when it is good (and empty). Blocking
	(separate thread), independent of the testers list. -> (state, message): NEW, SKIPPED, or ERROR (nothing changed)."""
	acum = time.time() if acum is None else acum
	if not e_timpul_contributori(acum):
		return SARIT, "nu e timpul"
	_STARE["incercare_contributori"] = acum
	try:
		corp = (citeste_url or _citeste_url)(URL_CONTRIBUTORI, TIMP, MARIME_MAX_CONTRIBUTORI)
	except Exception as e:
		return EROARE, "%s: %s" % (type(e).__name__, e)
	octeti = contributori_din_raspuns(corp)
	if octeti is None:
		return EROARE, "raspuns respins"
	try:
		_scrie_atomic(CALE_CONTRIBUTORI_RECEPTOR, octeti)
	except (IOError, OSError) as e:
		return EROARE, "scriere: %s" % e
	return NOU, "%d contributori" % len(json.loads(octeti.decode("utf-8"))["contributori"])


def _lucreaza():
	# testers, then contributors; a crash on one does not stop the other
	try:
		stare, mesaj = actualizeaza()
	except Exception as e:
		stare, mesaj = EROARE, "%s: %s" % (type(e).__name__, e)
	if stare != SARIT:
		_jurnal("%s (%s)" % (stare, mesaj))
	try:
		stare, mesaj = actualizeaza_contributori()
	except Exception as e:
		stare, mesaj = EROARE, "%s: %s" % (type(e).__name__, e)
	if stare != SARIT:
		_jurnal("contributori: %s (%s)" % (stare, mesaj))


def _fir_daemon(functie):
	t = threading.Thread(target=functie, name="hds-multumiri")
	t.daemon = True
	t.start()
	return t


def porneste(fir=None):
	"""From "About image" (screen and web page): update on a separate thread, when it is time for the testers
	list or for the contributors one and one is not already running. -> True if it started."""
	vechi = _STARE["fir"]
	if vechi is not None and vechi.is_alive():
		return False
	if not e_timpul() and not e_timpul_contributori():
		return False
	_STARE["fir"] = (fir or _fir_daemon)(_lucreaza)
	return True
