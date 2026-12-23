# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Sports today: today's matches, races and galas from the already received guide, with channel and time, without internet.

- Channels: TV ones from all user lists (bouquets from bouquets.tv), without separators, at most MAX_CANALE.
- Events: from eEPGCache, from now until midnight (but at least ORE_MINIM hours ahead, so that in the evening one can also see the
  night), requested in batches.
- What is sports: everything on a sports channel (by name) and, on other channels, shows with a sports word in the title
  (football, league, tennis, Formula 1, handball...). DVB genre is not in our guide, so by name and words.
- The same show on multiple channels (HD, SD, other operator) appears once, with the other channels next to it.
- "Live" after words in the title or in the short text (live, direct, en vivo, (L)).
Screen: Screens/HdsSportAzi.py; web page: /sports-today (sport_azi_web.py)."""
import re
import time
from functools import lru_cache

MAX_CANALE = 1500
LOT = 80
ORE_MINIM = 6
MAX_RANDURI = 400

_CANAL_SPORT = re.compile(r"(?i)(sport|eurosport|\bespn|\bdazn|setanta|\bbein\b|eleven|\barena\s*(sport|fight|\d)|"
	r"\bmatch!|\bpremier\s*sports|\bmotor\s*vision|\bmotorvision|\bextreme\s*sports|\bgolf\b|\btennis\b|\bnba\s*tv|"
	r"\bnfl\s*network|\bchelsea\s*tv|\bmutv\b|\blfc\s*tv|\bfightbox|\bfight\s*sports|\bsportdigital|\bsportklub|"
	r"\bss\s*\d|\btring\s*sport|\btvp\s*sport|\bpolsat\s*sport|\bnova\s*sport|\bcosmote\s*sport|\bcanal\+\s*sport|"
	r"\bsky\s*sport|\brmc\s*sport|\bdigi\s*sport|\bprima\s*sport|\blook\s*sport|\borange\s*sport)")
_CUVINTE_SPORT = re.compile(r"(?i)\b(fotbal|football|fu(ss|ß)ball|soccer|calcio|futbol|f[uú]tbol|pi[lł]ka\s+no[zż]na|"
	r"liga\s+(1|2|i|ii|a|campionilor)|ligue\s+1|bundesliga|serie\s+a|la\s+liga|premier\s+league|superliga|ekstraklasa|"
	r"eredivisie|champions\s+league|nations\s+league|europa\s+league|conference\s+league|uefa|fifa|cupa\s+\w+|"
	r"world\s+cup|coupe\s+de|copa\s+del?|dfb-pokal|coppa\s+italia|puchar|"
	r"meci|meciul|partido|partita|derby|derbi|"
	r"tenis|tennis|atp|wta|roland\s+garros|wimbledon|us\s+open|australian\s+open|"
	r"formula\s*1|formel\s*1|f1|motogp|moto\s*gp|grand\s+prix|marele\s+premiu|nascar|indycar|wrc|raliu|rally|dakar|"
	r"baschet|basketball|basket|nba|euroleague|handbal|handball|hochei|hockey|nhl|volei|volleyball|rugby|nfl|"
	r"box(?=\s*:)|gala\s+de\s+box|box\s+profesionist|boxing|boxe|ufc|mma|kickbox|snooker|darts|ciclism|cycling|tour\s+de\s+france|giro\s+d|vuelta|"
	r"atletism|athletics|leichtathletik|schi|ski|biatlon|biathlon|s[aă]rituri|patinaj|skating|"
	r"golf|waterpolo|nata[tț]ie|swimming|olimpic|olympic|olimpiad|campionat|championship|meisterschaft|"
	r"weltmeisterschaft|mondial|euro\s+20\d\d)\b")
_DIRECT = re.compile(r"(?i)(\blive\b|\bin\s+direct\b|\bîn\s+direct\b|\bdirect\b|\bdirekt\b|\ben\s+vivo\b|\bdiretta\b|"
	r"\bna\s+żywo\b|\bna\s+zywo\b|\blive:|\(l\)|\(live\)|\(d\))")
_FARA = re.compile(r"(?i)\b(stiri|știri|news|nachrichten|telejurnal|jurnal|reclam|teleshopping|meteo|wetter)\b")


@lru_cache(maxsize=512)
def esteCanalSport(nume):
	return bool(_CANAL_SPORT.search(nume or ""))


def esteSport(titlu, scurt=u"", canal=u""):
	"""Is the show sports? On sports channels everything (except news and commercials); on others, by title."""
	titlu = titlu or u""
	if not titlu.strip():
		return False
	if esteCanalSport(canal):
		return not _FARA.search(titlu)
	if _FARA.search(titlu):
		return False
	return bool(_CUVINTE_SPORT.search(titlu))


def inDirect(titlu, scurt=u""):
	return bool(_DIRECT.search(titlu or u"") or _DIRECT.search((scurt or u"")[:120]))


def sfarsitZi(acum):
	"""Midnight today, but at least ORE_MINIM hours from now."""
	t = time.localtime(acum)
	miezul = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 23, 59, 59, 0, 0, -1)) + 1
	return int(max(miezul, acum + ORE_MINIM * 3600))


def _cheieTitlu(titlu):
	return re.sub(r"[^0-9a-z]+", u" ", (titlu or u"").lower()).strip()


def alege(evenimente, acum, sfarsit=None):
	"""events: [(ref, channel, id, start, duration, title, short)] -> sports rows, in time order. Each
	row: {ref, channel, id, start, duration, title, short, now, live, others}."""
	sfarsit = sfarsit or sfarsitZi(acum)
	unice = {}
	for ref, canal, eid, inceput, durata, titlu, scurt in evenimente:
		if not titlu or inceput is None or durata is None:
			continue
		if inceput + durata <= acum or inceput >= sfarsit:
			continue
		if not esteSport(titlu, scurt, canal):
			continue
		k = (_cheieTitlu(titlu), int(inceput) // 300)
		if k in unice:
			if canal and canal not in unice[k]["alte"] and canal != unice[k]["canal"]:
				unice[k]["alte"].append(canal)
			continue
		unice[k] = {"ref": ref, "canal": canal or u"", "id": eid, "inceput": int(inceput), "durata": int(durata),
			"titlu": titlu, "scurt": scurt or u"", "acum": inceput <= acum, "direct": inDirect(titlu, scurt), "alte": []}
	randuri = sorted(unice.values(), key=lambda r: (r["inceput"], not r["direct"], r["canal"].lower()))
	return randuri[:MAX_RANDURI]


def canaleTv():
	"""[(ref, name)] from all the user's TV lists, without duplicates and separators."""
	pasi = _canaleTvPasi()
	while True:
		try:
			next(pasi)
		except StopIteration as gata:
			return gata.value


def _canaleTvPasi():
	"""The same native snapshot, with break points between bouquets and reference batches."""
	from enigma import eServiceCenter, eServiceReference
	sc = eServiceCenter.getInstance()
	rez, vazute = [], set()
	radacina = sc.list(eServiceReference('1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet'))
	buchete = radacina.getContent("SN", True) if radacina else []
	yield
	for bref, bnume in buchete or []:
		lista = sc.list(eServiceReference(bref))
		randuri = (lista.getContent("SN", True) if lista else []) or []
		yield
		for n, (ref, nume) in enumerate(randuri):
			if n and n % 64 == 0:
				yield
			parti = ref.split(":")
			# flags: 1 = folder (bouquet), 64 = separator (and hidden or numbered ones: 320, 576, 832)
			steag = int(parti[1]) if len(parti) >= 10 and parti[1].isdigit() else 1
			if steag & 65 or ref in vazute:
				continue
			vazute.add(ref)
			rez.append((ref, nume or u""))
			if len(rez) >= MAX_CANALE:
				return rez
	return rez


def evenimente(canale, acum, sfarsit):
	"""From eEPGCache, in batches: [(ref, channel, id, start, duration, title, short)]."""
	from enigma import eEPGCache
	epg = eEPGCache.getInstance()
	nume = dict(canale)
	minute = max(1, int((sfarsit - acum) // 60))
	rez = []
	for i in range(0, len(canale), LOT):
		cerere = ["RIBDTS"] + [(ref, 0, int(acum), minute) for ref, n in canale[i:i + LOT]]
		for e in epg.lookupEvent(cerere) or []:
			if not e or len(e) < 6 or not e[4]:
				continue
			rez.append((e[0], nume.get(e[0], u""), e[1], e[2], e[3], e[4], e[5] or u""))
	return rez


def sportAzi(acum=None):
	"""On the enigma2 thread (eEPGCache): sports rows from now until the end of the day."""
	acum = int(acum or time.time())
	sfarsit = sfarsitZi(acum)
	return alege(evenimente(canaleTv(), acum, sfarsit), acum, sfarsit)


def cereSport(la_gata, acum=None):
	"""Native snapshot in batches on UI, filtering and sorting on the worker; TV/web cancellable."""
	acum = int(acum or time.time())
	sfarsit = sfarsitZi(acum)
	return _FotografieSport(acum, sfarsit, la_gata)


def _pasiSport(acum, sfarsit):
	canale = yield from _canaleTvPasi()
	date = []
	for i in range(0, max(1, len(canale)), LOT):
		date.extend(evenimente(canale[i:i + LOT], acum, sfarsit))
		yield
	return date


class _FotografieSport:
	def __init__(self, acum, sfarsit, la_gata):
		from enigma import eTimer
		self._acum, self._sfarsit = acum, sfarsit
		self._la_gata = la_gata
		self._pasi = _pasiSport(acum, sfarsit)
		self._lucrator = None
		self._oprit = False
		self._ceas = eTimer()
		self._ceas.callback.append(self._pas)
		self._ceas.start(1, True)

	def _pas(self):
		if self._oprit or self._pasi is None:
			return
		inceput = time.monotonic()
		try:
			for _ in range(128):
				next(self._pasi)
				if time.monotonic() - inceput >= 0.008:
					break
		except StopIteration as gata:
			self._pasi = None
			self._ceas.stop()
			try:
				from Components.HdsPazaModel import LucrareFundal
				date = gata.value
				self._lucrator = LucrareFundal(lambda: alege(date, self._acum, self._sfarsit), self._gata)
			except Exception as e:
				self._gata(None, type(e).__name__)
			return
		except Exception as e:
			self._gata(None, type(e).__name__)
			return
		self._ceas.start(1, True)

	def _gata(self, randuri, eroare):
		callback, self._la_gata = self._la_gata, None
		self._lucrator = None
		self._ceas.stop()
		self._pasi = None
		if not self._oprit and callback is not None:
			callback(randuri, eroare)

	def opreste(self):
		self._oprit = True
		self._la_gata = None
		self._ceas.stop()
		if self._pasi is not None:
			self._pasi.close()
			self._pasi = None
		if self._lucrator is not None:
			self._lucrator.opreste()
			self._lucrator = None


def ora(t):
	return time.strftime("%H:%M", time.localtime(t))


def textRand(r):
	"""Row from the list: time, sign, title, channel."""
	semn = _t("ACUM") if r["acum"] else ora(r["inceput"])
	direct = u"  " + _t("în direct") if r["direct"] else u""
	alte = (u"  +%d" % len(r["alte"])) if r["alte"] else u""
	return u"%s   %s%s   %s%s" % (semn, r["titlu"], direct, r["canal"], alte)


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text
