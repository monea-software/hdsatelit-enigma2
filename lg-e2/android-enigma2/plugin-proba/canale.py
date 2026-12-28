# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The channels of a new installation: a television without a tuner has nothing to scan. The first list opens with DW, in the language of the television where it has such a channel (Sistem.caTelevizorul); after the first window, on a thread, the free
official channels of the television's country come under it. Nothing is chosen here by hand: the list is our own package "Legal Online TV Channels" (official streams, no account,
no DRM, checked every two days; its copy is in the application), the country is the one the image knows, and only what answers from this television now is put in, by the
image's own check (Components/HdsDvbIIncercare: a dead address, a refused country and DRM stay out). Once: afterwards the list is the person's."""
import hashlib
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

LISTA = "/usr/lib/enigma2/python/Plugins/Extensions/LegalOnlineTV/lista-fara-streamlink.tv"
BUCHET = "/etc/enigma2/userbouquet.favourites.tv"
TOATE = "/etc/enigma2/userbouquet.legal_online_tv.tv"		# the second list: all the countries, as the package gives it
STARE = "/etc/enigma2/hdsandroid-canale.json"
CEL_MULT, PUTINE = 60, 10		# so few channels of its own: the country that has the same language gives its own too (Moldova, Austria, Luxembourg)
FIRE, TERMEN_S, REINCERCARI_S = 8, 6, (30, 120, 600, 1800)
# the names of the countries in the package (English) for the codes of the image; the Arab countries have one list together
TARI = {"ROU": "Romania", "MDA": "Moldova", "DEU": "Germany", "AUT": "Austria", "ITA": "Italy", "ESP": "Spain", "FRA": "France", "CHE": "Switzerland", "GBR": "United Kingdom",
	"USA": "USA", "NLD": "Netherlands", "BEL": "Belgium", "DNK": "Denmark", "NOR": "Norway", "SWE": "Sweden", "HUN": "Hungary", "PRT": "Portugal", "MCO": "Monaco", "MLT": "Malta",
	"TUR": "Turkey", "SRB": "Serbia", "MKD": "North Macedonia", "MNE": "Montenegro", "HRV": "Croatia", "SVN": "Slovenia", "BGR": "Bulgaria", "CZE": "Czechia", "SVK": "Slovakia",
	"CYP": "Cyprus", "UKR": "Ukraine", "CHN": "China", "SGP": "Singapore", "NGA": "Nigeria", "EST": "Estonia", "COL": "Colombia", "CAN": "Canada", "LUX": "Luxembourg",
	"GRC": "Greece", "FIN": "Finland", "VEN": "Venezuela", "POL": "Poland", "FRO": "Faroe Islands", "ALB": "Albania", "ARM": "Armenia", "IND": "India", "KOR": "South Korea",
	"XKX": "Kosovo", "BIH": "Bosnia and Herzegovina", "RUS": "Russia", "IRL": "Ireland", "AUS": "Australia", "BRA": "Brazil", "LVA": "Latvia", "LTU": "Lithuania", "GEO": "Georgia"}
TARI.update(dict.fromkeys("ARE BHR DZA EGY IRQ JOR KWT LBN LBY MAR MRT OMN PSE QAT SAU SDN SYR TUN YEM".split(), "Arabic"))
LIMBI = {"ro": "Romania", "de": "Germany", "it": "Italy", "es": "Spain", "fr": "France", "en": "United Kingdom", "nl": "Netherlands", "da": "Denmark", "no": "Norway", "hu": "Hungary",
	"pt": "Portugal", "tr": "Turkey", "sr": "Serbia", "hr": "Croatia", "sl": "Slovenia", "bg": "Bulgaria", "cs": "Czechia", "sk": "Slovakia", "uk": "Ukraine", "ar": "Arabic",
	"zh": "China", "et": "Estonia", "el": "Greece", "fi": "Finland", "pl": "Poland", "sq": "Albania", "ru": "Russia"}
_TITLU, _CANAL = re.compile(r"#SERVICE 1:64:(?:[^:]*:){8}[^:]*:(.*)"), re.compile(r"#SERVICE (\d+:0:\d+:(?:[0-9A-Fa-f]+:){7})([^:]+):(.*)")


def citeste(cale=LISTA):
	"""{country: [(the row of the bouquet, address, name)]} in the order of the package"""
	r, tara = {}, None
	with open(cale, encoding="utf-8", errors="replace") as f:
		for l in f:
			l = l.strip()
			m = _TITLU.match(l)
			if m:
				tara = m[1].strip()
				r.setdefault(tara, [])
				continue
			m = _CANAL.match(l)
			if m and tara:
				r[tara].append((l, m[2].replace("%3a", ":").replace("%3A", ":"), m[3].strip()))
	return r


def pagina(url):
	"""channels whose official page gives the address only when it is asked (LegalOnlineTV/pagini.py): the address now, None when it gives none; False: not such a page"""
	try:
		from Plugins.Extensions.LegalOnlineTV import pagini
	except ImportError:
		return False
	return pagini.adresa(url) if pagini.pagina(url) else False


def merge(canal):
	"""does it play from here, now? What asks for another program (YouTube, Streamlink) is not put in by itself."""
	from Components import HdsDvbIIncercare as I
	url = canal[1]
	if not re.search(r"\.(m3u8|mpd|ts)(\?|#|$)", url):
		url = pagina(url)
	return bool(url) and I.incearca(url.split("#")[0], TERMEN_S)[0] == I.MERGE


def alege(liste, tara, limba, incearca=merge):
	"""the channels that work, of the country and, when it has few or none, of the country that speaks the television's language; None: the package has none for them"""
	grupe = [g for g in (TARI.get(tara), "Altre emittenti Internet" if tara == "ITA" else None) if g in liste]
	if sum(len(liste[g]) for g in grupe) < PUTINE and LIMBI.get(limba) in liste and LIMBI[limba] not in grupe:
		grupe.append(LIMBI[limba])
	if not grupe:
		return None
	bune = []
	with ThreadPoolExecutor(FIRE, thread_name_prefix="canale") as p:
		for g in grupe:
			c = liste[g]
			for k in range(0, len(c), 2 * FIRE):		# only as many as are needed
				if len(bune) >= CEL_MULT:
					return bune[:CEL_MULT]
				bune += [x for x, da in zip(c[k:k + 2 * FIRE], p.map(incearca, c[k:k + 2 * FIRE])) if da]
	return bune[:CEL_MULT]


def adauga(bune, cale=BUCHET):
	"""under what is already in the first list, without what is there; -> how many"""
	with open(cale, encoding="utf-8", errors="replace") as f:
		vechi = f.read()
	are = {m[2] for m in map(_CANAL.match, vechi.splitlines()) if m}
	rand = [x for x in [(b[0], b[2]) for b in bune] if _CANAL.match(x[0])[2] not in are]
	if rand:
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write(vechi.rstrip("\n") + "\n" + "".join("%s\n#DESCRIPTION %s\n" % x for x in rand))
		os.replace(cale + ".nou", cale)
	return len(rand)


def suma(cale):
	with open(cale, "rb") as f:
		return hashlib.md5(f.read()).hexdigest()


def numeste(nume, tara, cale=TOATE):
	"""the list with all the countries, and the countries in it, in the language of the menus; the regions of Italy keep their names"""
	cod = {v: k for k, v in TARI.items() if v != "Arabic"}
	with open(cale, encoding="utf-8", errors="replace") as f:
		l = f.read().splitlines()
	for k, x in enumerate(l):
		m = _TITLU.match(x)
		if x.startswith("#NAME "):
			l[k] = "#NAME " + nume
		elif m:
			n = m[1].strip()
			n = tara(cod[n]) if n in cod else n
			l[k] = x[:m.start(1)] + n
			if k + 1 < len(l) and l[k + 1].startswith("#DESCRIPTION "):
				l[k + 1] = "#DESCRIPTION " + n
	with open(cale + ".nou", "w", encoding="utf-8") as f:
		f.write("\n".join(l) + "\n")
	os.replace(cale + ".nou", cale)


def scrie_starea(s, cale=STARE):
	with open(cale + ".nou", "w", encoding="utf-8") as f:
		json.dump(s, f)
	os.replace(cale + ".nou", cale)


def la_zi(lista=LISTA, toate=TOATE, stare=STARE, boteaza=lambda: None):
	"""A new version of the application brings a newer package, but the lists are the person's: the one with all the countries is replaced only when the person has changed
	nothing in it since we gave it. -> True when it was."""
	with open(stare, encoding="utf-8") as f:
		s = json.load(f)
	noua = suma(lista)
	if s.get("lista") == noua or not os.path.exists(toate):
		return False
	da = s.get("toate") == suma(toate)
	if da:
		with open(lista, "rb") as f, open(toate + ".nou", "wb") as g:
			g.write(f.read())
		os.replace(toate + ".nou", toate)
		boteaza()
	s.update(lista=noua, toate=suma(toate) if da else None)
	scrie_starea(s, stare)
	return da


def tara_si_limba():
	from Components.HdsDvbISetari import taraReceptorului
	from Components.Language import language
	from Components.HdsListeCabluTerestru import ALFA3
	return taraReceptorului() or ALFA3.get(os.environ.get("HDS_TARA", "").upper(), ""), (language.getLanguage() or "")[:2]


def porneste():
	"""on the thread of Enigma2, once the first window is there"""
	if not os.path.exists(LISTA):
		return
	from twisted.internet import reactor
	# Start the bouquet reader before the first OK on IPTV, including when the network is down.
	from Components import HdsIptvSurse
	HdsIptvSurse.pornesteMemoriaOm()

	def boteaza():
		from Components.HdsDvbISetari import numeTara
		if os.path.exists(TOATE):
			numeste(_("Canale de pe internet, după țară"), numeTara)
	if os.path.exists(STARE):
		if la_zi(boteaza=boteaza):
			from enigma import eDVBDB
			eDVBDB.getInstance().reloadBouquets()
		return

	def gata(n, tara):
		"""back on the thread of Enigma2"""
		try:
			boteaza()
		except Exception as e:
			print("[HdsAndroid] the names of the countries: %r" % (e,))
		scrie_starea({"ora": int(time.time()), "tara": tara, "canale": n, "lista": suma(LISTA), "toate": suma(TOATE) if os.path.exists(TOATE) else None})
		print("[HdsAndroid] the first list: %d channels for %s added" % (n, tara or "an unknown country"))
		from enigma import eDVBDB
		eDVBDB.getInstance().reloadBouquets()
		if not n:		# a country with nothing: DW, and the list of all the countries is the next one
			return
		from Screens.InfoBar import InfoBar
		lista = getattr(InfoBar.instance, "servicelist", None)
		if lista is not None:		# the list was made at the start, with one channel
			lista.setRoot(lista.getRoot())
			lista.setCurrentSelection(lista.session.nav.getCurrentlyPlayingServiceOrGroup())
		from Screens.MessageBox import MessageBox
		from Tools import Notifications
		Notifications.AddPopup(_("Am încărcat %d canale.%s") % (n, ""), MessageBox.TYPE_INFO, 6, "HdsAndroidCanale")

	def lucreaza(incercarea):
		tara = limba = ""
		try:
			t = time.time()
			tara, limba = tara_si_limba()
			bune = alege(citeste(), tara, limba)
			print("[HdsAndroid] the free channels for %s, %s: %s answer, %.1f s" % (tara, limba, "none known, 0" if bune is None else len(bune), time.time() - t))
			if bune or bune is None:
				reactor.callFromThread(gata, adauga(bune or []), tara)
				return
			if incercarea >= len(REINCERCARI_S):		# after all the tries only DW stays; the next start asks again
				return
		except Exception as e:
			print("[HdsAndroid] the free channels: %r" % (e,))
			if incercarea >= len(REINCERCARI_S):
				return
		reactor.callFromThread(reactor.callLater, REINCERCARI_S[incercarea], fir, incercarea + 1)		# no internet yet

	def fir(incercarea=0):
		threading.Thread(target=lucreaza, args=(incercarea,), name="canale", daemon=True).start()
	fir()
