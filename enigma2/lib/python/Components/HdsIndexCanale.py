# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Indexul canalelor pentru cautarea din lista de canale (Screens/HdsCautareCanale.py).

Ce se citeste, ca text (enigma2 din 2011 nu da din Python CAID-urile si cache-ul unui serviciu):
  - lamedb (/etc/enigma2/lamedb, formatul 3 sau 4 scris de eDVBDB::saveServicelist): tipul serviciului, numele,
    furnizorul, CAID-urile (C:xxxx, din descriptorul CA_identifier al SDT la scanare), cache-ul (c:TTvvvv; 00 = PID
    video, 05 = tipul video) si steagurile (f:2 = ascuns, f:400 = codat la cautare); transponderul da pozitia
    orbitala sau cablu / terestru;
  - buchetele cu fluxuri: DVB-T2 din satelit (HdsT2mi, http://127.0.0.1:8889/t2/...), DAB+ din satelit (HdsDab,
    http://127.0.0.1:8898/dab/..., referintele vechi pe 8888) si orice alt flux (internet, inclusiv HdsDvbI);
  - masuratorile facute cand un canal a rulat: rezolutia exacta si codecul, din grupa vd a bazei unice
    (Components/HdsBazaCanale.py), prin masuratori() mai jos; clasa Masuratori citeste fisierul de dinainte (migrarea);
  - pistele fiecarui canal (limbile, formatul si canalele sunetului, subtitrarile, teletextul, HbbTV) din baza lui
    Components/HdsPisteCanale.py (randurile „Are”, „Format sunet”, „Sunet”, „Piste sunet”, „Limbă sunet”,
    „Subtitrare”), date ca trasaturi prin Index.aplica_piste; pentru formatul sunetului, la un canal fara piste stiute,
    si PID-ul de sunet tinut in lamedb (c:01 MPEG, c:04 AC3).

Regulile filtrelor: un grup fara nicio optiune aleasa nu filtreaza; in acelasi grup optiunile
sunt alternative (SAU); intre grupuri conditiile se aduna (SI). Accesul (FTA / criptat) si sistemul de criptare sunt
doua grupuri, ca „criptat + Nagravision" sa dea doar canalele Nagravision (in acelasi grup ar fi dat SAU).
Randurile pistelor: un canal fara piste stiute nu intra la niciun filtru de piste (in afara de teletextul
dovedit de c:02 din lamedb si de formatul sunetului din lamedb); daca in „Are” e ales numai felul subtitrarii (DVB
si/sau teletext) si e aleasa si o limba in „Subtitrare”, limba se cauta doar in felul ales („Subtitrari DVB + Romana” =
subtitrare DVB in romana).
Serviciile fara nume in SDT (numele facut la scanare, „12271H SID 0x200”, lib/dvb/scan.cpp) stau la coada listei si se
arata cu furnizorul transponderului, cand un alt canal de pe acelasi transponder il are (Canal.nume_afisat).

Nimic din enigma nu se importa aici: modulul se incarca si pe PC, in teste
(test_cautare_canale.py).
"""
import json
from types import MappingProxyType
import threading
import _thread
import os
import re
import time
import unicodedata

try:
	from Tools import HdsRaspunsTaste as _RaspunsTaste
except ImportError:
	_RaspunsTaste = None

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

try:
	from Components import HdsFisierSigur as _S
except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
	import HdsFisierSigur as _S


def _(text):
	"""Traducerea imaginii (builtins._ pus de Components/Language.py); pe PC, in teste, textul asa cum e."""
	try:
		import builtins
		f = builtins.__dict__.get('_')
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


# ---------------------------------------------------------------- grupurile si optiunile

GRUPURI = ('tip', 'rez', 'acces', 'sistem', 'cod', 'poz', 'are', 'fsunet', 'msunet', 'psunet', 'lsunet', 'lsub')
# cate canale trec intre doua opriri ale lucrului in bucati (Index.aplica_treptat): pe PC sub 1 ms, pe receptor 5-15 ms
PAS_TREPTAT = 250
# A waiting step lets asynchronous callers return to their event loop.
ASTEPTARE_INDEX = object()
_GENERATIE_INDEX = 0


# Pauzele raman obligatorii si cand un ecran asteapta indexul.
PAS_LUCRU_S = 0.002
PAUZA_RAPORT = 0.5
PAUZA_MAX_S = 0.006
PAS_RITM = 8
FELIE_CAPTURA_S = 0.002


class Ritm(object):
	"""Lucru scurt pe fir, urmat de cedarea lacatului Python catre interfata."""
	def __init__(self, cu_pauze=None, dormi=None, ceas=None):
		self.cu_pauze = cu_pauze
		self.dormi = dormi or time.sleep
		self.ceas = ceas or time.monotonic
		self.pauze = 0.0
		self.n = 0
		self.t = self.ceas()

	def __call__(self):
		self.n += 1
		if self.n < PAS_RITM:
			return
		self.n = 0
		acum = self.ceas()
		try:
			from Tools.HdsFereastraZap import cedeaza
		except ImportError:
			pass
		else:
			pauza = cedeaza(self.cu_pauze, self.ceas, self.dormi)
			self.pauze += pauza
			self.t += pauza
			acum = self.ceas()
		lucru = acum - self.t
		buget = _RaspunsTaste.limita_s(PAS_LUCRU_S, .006, self.ceas) if _RaspunsTaste is not None else PAS_LUCRU_S
		if lucru < buget:
			return
		p = min(PAUZA_MAX_S, lucru * PAUZA_RAPORT)
		self.dormi(p)
		self.pauze += p
		self.t = self.ceas()


class _FelieCaptura:
	"""Margine temporala intre doua yield-uri, inclusiv pentru cititori lenti."""
	def __init__(self, pas):
		self.pas = pas
		self.n = 0
		self.inceput = time.monotonic()

	def gata(self):
		self.n += 1
		acum = time.monotonic()
		buget = _RaspunsTaste.limita_s(FELIE_CAPTURA_S, .006) if _RaspunsTaste is not None else FELIE_CAPTURA_S
		if self.n < self.pas and acum - self.inceput < buget:
			return False
		self.n = 0
		self.inceput = acum
		return True


def _cu_ritm(elemente, ritm):
	"""Elementele, cu ritm() chemat la fiecare; fara ritm, elementele asa cum sunt."""
	if ritm is None:
		return elemente
	return _cu_ritm_gen(elemente, ritm)


def _cu_ritm_gen(elemente, ritm):
	for x in elemente:
		ritm()
		yield x
# randurile pistelor (HdsPisteCanale): se arata de la o singura optiune (un canal fara piste stiute nu intra, deci si o
# optiune singura filtreaza); celelalte randuri cer cel putin doua
GRUPURI_PISTE = ('are', 'fsunet', 'msunet', 'psunet', 'lsunet', 'lsub')
# randurile sunetului (formatul, mono / stereo / multicanal, numarul pistelor); cele ale imaginii, ascunse cand se cauta
# numai posturi de radio (vezi numai_radio)
GRUPURI_SUNET = ('fsunet', 'msunet', 'psunet')
GRUPURI_IMAGINE = ('rez', 'cod')
TIPURI_NUMAI_RADIO = frozenset(('radio', 'dab'))
# filtrele pe doua coloane (ecranul de cautare si pagina /search): in stanga grupurile cu optiuni putine si scurte, in
# dreapta cele cu multe optiuni; un grup care nu e aici merge in dreapta
COLOANA_STANGA = ('tip', 'rez', 'acces', 'cod', 'msunet', 'psunet')
COLOANA_DREAPTA = ('sistem', 'poz', 'are', 'fsunet', 'lsunet', 'lsub')
# cautarea dupa piste (randurile de mai sus si "Actualizeaza pistele"): "netestat" punea semnul "(netestat)" pe
# televizor (indiciul randurilor pistelor, titlul alegerii de la MENU) si in web (/search). Probata pe receptor:
# "Actualizeaza pistele" (2 transpondere, 3 canale citite) si filtrele pistelor (formatul sunetului, limba sunetului,
# limba subtitrarii: fiecare canal gasit are pista ceruta, pistele stiute la 8017 canale din 8836), deci fara semn.
# Un singur loc.
STARE_PISTE = None


def semnPiste(text):
	"""Textul cu semnul starii cautarii dupa piste (Components/HdsStareMeniu.py), sau textul asa cum e."""
	if not STARE_PISTE:
		return text
	try:
		from Components import HdsStareMeniu as S
	except ImportError:
		try:
			import HdsStareMeniu as S
		except ImportError:
			return text
	return S.cuSemn(text, STARE_PISTE, _)


TITLURI = {
	'tip': _('Tip'),
	'rez': _('Rezoluție'),
	'acces': _('Acces'),
	'sistem': _('Sistem'),
	'cod': _('Codare'),
	'poz': _('Poziție'),
	'are': _('Are'),
	'fsunet': _('Format sunet'),
	'msunet': _('Sunet'),
	'psunet': _('Piste sunet'),
	'lsunet': _('Limbă sunet'),
	'lsub': _('Subtitrare'),
}
OPTIUNI_FIXE = {
	'tip': (('tv', 'TV'), ('radio', 'Radio'), ('dab', 'DAB+'), ('t2', 'DVB-T2'), ('iptv', 'IPTV'), ('online', 'Online'), ('internet', _('Internet'))),
	'rez': (('sd', 'SD'), ('720', 'HD 720p'), ('1080', 'Full HD 1080'), ('4k', '4K')),
	'acces': (('fta', 'FTA'), ('criptat', _('Criptat'))),
	'cod': (('mpeg2', 'MPEG-2'), ('h264', 'H.264'), ('h265', 'H.265')),
	'are': (('ttx', _('Teletext')), ('subdvb', _('Subtitrări DVB')), ('subttx', _('Subtitrări teletext')), ('hbbtv', 'HbbTV')),
	# numele formatelor ca pe restul ecranelor imaginii (AC3+ pentru E-AC3, fara marci)
	'fsunet': (('mpeg', 'MPEG'), ('aac', 'AAC'), ('ac3', 'AC3'), ('eac3', 'AC3+'), ('dts', 'DTS'),
		('alt', _('Alt format'))),
	# „multi” = mai mult de doua canale (5.1 si altele): PMT-ul spune adesea numai „multicanal”, fara numarul exact
	'msunet': (('mono', _('Mono')), ('stereo', _('Stereo')), ('multi', _('5.1 (multicanal)'))),
	'psunet': (('1', '1'), ('2', '2'), ('3', _('3 sau mai multe'))),
}
# in titlul ecranului, o optiune aleasa se scrie cu randul ei („sunet Engleză”, „subtitrare Română”)
PREFIX_TITLU = {'lsunet': _('sunet %s'), 'lsub': _('subtitrare %s'), 'msunet': _('sunet %s'),
	'psunet': _('piste de sunet: %s')}
# textele cu _() de mai sus se traduc la incarcarea modulului, cand
# limba receptorului poate sa nu fie inca pusa (in emulator /search scria „Has” in loc de „Are”, pe un receptor in
# romana). De aceea se traduc din nou la folosire, prin titlu(), eticheta optiunilor si eticheta_titlu(); _() din
# dictionarele de sus ramane, ca textele sa fie gasite la extragerea traducerilor.
_MSGID_TITLU = {'tip': 'Tip', 'rez': 'Rezoluție', 'acces': 'Acces', 'sistem': 'Sistem', 'cod': 'Codare',
	'poz': 'Poziție', 'are': 'Are', 'fsunet': 'Format sunet', 'msunet': 'Sunet', 'psunet': 'Piste sunet',
	'lsunet': 'Limbă sunet', 'lsub': 'Subtitrare'}
_MSGID_OPTIUNI = {
	'tip': {'radio': 'Radio', 'internet': 'Internet'},
	'acces': {'criptat': 'Criptat'},
	'sistem': {'alt': 'Alt sistem'},
	'are': {'ttx': 'Teletext', 'subdvb': 'Subtitrări DVB', 'subttx': 'Subtitrări teletext'},
	'fsunet': {'alt': 'Alt format'},
	'msunet': {'mono': 'Mono', 'stereo': 'Stereo', 'multi': '5.1 (multicanal)'},
	'psunet': {'3': '3 sau mai multe'},
}
_MSGID_ARE = _MSGID_OPTIUNI['are']
_MSGID_PREFIX = {'lsunet': 'sunet %s', 'lsub': 'subtitrare %s', 'msunet': 'sunet %s', 'psunet': 'piste de sunet: %s'}


_ETICHETA_FORMAT = dict(OPTIUNI_FIXE['fsunet'])


def eticheta_format_sunet(canal):
	"""Formatele sunetului unui canal, pentru o coloana ingusta: „MPEG”, „MPEG/AC3”; „” cand nu se stiu."""
	fs = getattr(canal, 'fs', ())
	return '/'.join(_ETICHETA_FORMAT[v] if v != 'alt' else _('Alt format') for v, _e in OPTIUNI_FIXE['fsunet']
		if v in fs)


def eticheta_mod_sunet(canal):
	"""Cel mai bogat fel de sunet stiut al canalului: „multicanal”, „stereo”, „mono”, sau „”."""
	ms = getattr(canal, 'ms', ())
	for v, msgid in (('multi', 'multicanal'), ('stereo', 'stereo'), ('mono', 'mono')):
		if v in ms:
			return _(msgid)
	return ''


def numai_radio(selectie):
	"""Se cauta numai posturi de radio: in randul „Tip” sunt alese numai Radio si / sau DAB+. Atunci randurile imaginii
	(rezolutia, codarea video) nu au ce arata si se ascund."""
	tipuri = set((selectie or {}).get('tip') or ())
	return bool(tipuri) and tipuri <= TIPURI_NUMAI_RADIO


def titlu(g):
	"""Titlul randului `g`, tradus acum (in limba de acum a receptorului)."""
	m = _MSGID_TITLU.get(g)
	return _(m) if m else TITLURI[g]

# sistemele de criptare, in ordinea de pe ecran; intervalele sunt cele din registrul DVB, aceleasi ca in
# Components/Converter/HdsCommon.py (CAID_TABLE), unde bara de informatii da numele complet
SISTEME = (
	('irdeto', 'Irdeto', ((0x0600, 0x06FF),)),
	('nagra', 'Nagravision', ((0x1800, 0x18FF),)),
	('viaccess', 'Viaccess', ((0x0500, 0x05FF),)),
	('conax', 'Conax', ((0x0B00, 0x0BFF),)),
	('seca', 'Mediaguard', ((0x0100, 0x01FF),)),
	('cryptoworks', 'Cryptoworks', ((0x0D00, 0x0DFF),)),
	('nds', 'Videoguard', ((0x0900, 0x09FF),)),
	('powervu', 'PowerVu', ((0x0E00, 0x0EFF),)),
	('biss', 'BISS', ((0x2600, 0x26FF),)),
	('verimatrix', 'Verimatrix', ((0x5601, 0x5604),)),
)
SISTEM_ALT = ('alt', _('Alt sistem'))
_NUME_SISTEM = dict((s[0], s[1]) for s in SISTEME)
_NUME_SISTEM[SISTEM_ALT[0]] = SISTEM_ALT[1]

# tipurile de serviciu (EN 300 468, tabelul 87) cunoscute de lista de canale; restul (date, NVOD, mozaic) nu se arata
TIPURI_TV = frozenset((0x01, 0x11, 0x16, 0x19, 0x1F, 0x20, 0x86, 0xC3))
TIPURI_RADIO = frozenset((0x02, 0x0A))
# rezerva pentru un canal inca neprivit: rezolutiile posibile dupa tipul declarat. HD (0x11, 0x19) nu spune 720p sau
# 1080, deci intra la amandoua. Tipul 0x1F inseamna DOAR codare noua (H.265), nu rezolutie: cele mai multe canale
# declarate asa sunt 1080, deci 0x1F ramane HD (altfel multe canale H.265 ar aparea ca 4K fara sa fie). 4K ramane
# pentru tipul 0x20, pentru numele care o spun singure (vezi
# rez_din_tip_si_nume) si pentru inaltimea masurata la vizionare (categorie_rezolutie). 0x86 si 0xC3 nu spun nimic.
REZ_DIN_TIP = {0x01: ('sd',), 0x16: ('sd',), 0x11: ('720', '1080'), 0x19: ('720', '1080'),
	0x1F: ('1080',), 0x20: ('4k',)}
ETICHETA_REZ_DIN_TIP = {0x01: 'SD', 0x16: 'SD', 0x11: 'HD', 0x19: 'HD', 0x1F: 'HD', 0x20: '4K'}
# numele care spun singure ca e ultra: „UHD" sau „4K" ca si cuvant intreg (nu prinde „H4K1" sau „uhdtv24")
_NUME_ULTRA = re.compile(r'(?<![0-9a-z])(4k|uhd)(?![0-9a-z])', re.I)
COD_DIN_TIP = {0x01: 'mpeg2', 0x11: 'mpeg2', 0x16: 'h264', 0x19: 'h264', 0x1F: 'h265', 0x20: 'h265'}
# c:05 (cVTYPE) din lamedb: numerotarea din lib/dvb/decoder.h, aceeasi in lamedb-urile importate de pe alte receptoare:
# 1 H.264, 3 VC-1, 4 MPEG-4 p2, 5 VC-1 SM, 6 MPEG-1, 7 H.265; MPEG-2 nu se scrie (-1). Un lamedb scris de o versiune
# mai veche a nucleului avea 2 MPEG-1, 3 MPEG-4 p2, 4 VC-1: toate „alt" oricum.
# PID-ul pistei de sunet alese, in intrarea formatului ei (lib/dvb/db.cpp, setCachedAudio): c:01 MPEG, c:04 AC3,
# c:12 HE-AAC, c:13 DD+ (AC3+), c:14 DTS, c:15 AAC, c:16 LPCM (alt format), c:17 DTS-HD (cu DTS)
FORMAT_DIN_CACHE = {1: 'mpeg', 4: 'ac3', 12: 'aac', 13: 'eac3', 14: 'dts', 15: 'aac', 16: 'alt', 17: 'dts'}
COD_DIN_VTYPE = {1: 'h264', 7: 'h265'}
# iServiceInformation.sVideoType (tipul fluxului video din PMT), aceeasi numerotare: 0 MPEG-2, 1 H.264, 7 H.265
COD_DIN_SVIDEOTYPE = {0: 'mpeg2', 1: 'h264', 7: 'h265'}
ETICHETA_COD = {'mpeg2': 'MPEG-2', 'h264': 'H.264', 'h265': 'H.265'}

ETICHETA_TIP = {'tv': '', 'radio': 'Radio', 'dab': 'DAB+', 't2': 'DVB-T2', 'iptv': 'IPTV', 'online': 'Online', 'internet': 'Internet'}
_MSGID_TIP = {'radio': 'Radio', 'internet': 'Internet'}


def eticheta_tip(tip):
	"""Felul canalului in coloana rezultatelor („Radio”, „DAB+”, „DVB-T2”, „Internet”; nimic la TV), tradus acum."""
	e = ETICHETA_TIP.get(tip, '')
	return _(_MSGID_TIP[tip]) if tip in _MSGID_TIP else e

FURNIZORI_PURTATORI = ('HDSatelit T2-MI', 'HDSatelit ETI')   # serviciile purtatoare ale HdsT2mi / HdsDab
DX_DONTSHOW = 2
# codat dupa cautare (free_CA_mode din SDT, lib/dvb/scan.cpp; aceeasi valoare ca in celelalte imagini)
DX_CODAT = 1024

POZ_CABLU = 'cablu'
POZ_TERESTRU = 'terestru'

DIRECTOR = '/etc/enigma2'
CALE_MASURATORI = '/etc/enigma2/hds_masuratori_canale.json'


# ---------------------------------------------------------------- texte

def _forma_ro(unu, multe, n):
	"""Fara Components/HdsPlural (modulul incarcat singur): pluralul din catalogul instalat de enigma2, daca e; altfel
	forma romaneasca (msgid-urile sunt in romana): unu pentru n == 1, altfel multe, fara "de" ("20 canale")."""
	try:
		import builtins
		f = getattr(getattr(builtins.__dict__.get("_"), "__self__", None), "ngettext", None)
		if f is not None:
			return f(unu, multe, n)
	except Exception:
		pass
	return unu if n == 1 else multe


def ngettext(unu, multe, n):
	"""Pluralul tradus (Components/HdsPlural.ngettext: formele din Plural-Forms ale limbii, intors ca Forma, al carei %
	merge si cand forma pentru 1 n-are numarul, ca "un canal" din ro.po). Fara pachetul Components (probele de pe PC),
	forma romaneasca de mai sus. Numele e cel stiut de xgettext."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return _forma_ro(unu, multe, n)
	return plural(unu, multe, n)


def text_numar(n):
	"""Niciun canal, un canal, 5 canale, 128 canale (in ro.po singularul cu litere si pluralul fara "de")."""
	if n <= 0:
		return _('Niciun canal')
	return ngettext('%d canal', '%d canale', n) % n


def text_pozitie(poz):
	if poz == POZ_CABLU:
		return _('Cablu')
	if poz == POZ_TERESTRU:
		return _('Terestru')
	if not isinstance(poz, int):
		return ''
	# ca in bara de informatii si in scaner: literele si separatorul zecimal ale limbii meniului (Components/HdsGrade.py)
	try:
		from Components.HdsGrade import pozitieOrbitala
	except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
		from HdsGrade import pozitieOrbitala
	return pozitieOrbitala(poz)


def _cheie_ordine_poz(poz):
	"""Sateliti de la est la vest, apoi cablu, apoi terestru."""
	if poz == POZ_CABLU:
		return (1, 0)
	if poz == POZ_TERESTRU:
		return (2, 0)
	semn = poz if poz <= 1800 else poz - 3600
	return (0, -semn)


# ---------------------------------------------------------------- nume fara diacritice

_TABEL = {}
for _litere, _inlocuire in (
		(u'ăâàáäãåāąă', 'a'), (u'çćčĉ', 'c'), (u'ďđ', 'd'), (u'èéêëěēęėĕ', 'e'), (u'ğĝ', 'g'), (u'ĥ', 'h'),
		(u'ìíîïīįı', 'i'), (u'ĵ', 'j'), (u'ķ', 'k'), (u'ľĺłļ', 'l'), (u'ñńňņ', 'n'), (u'òóôöõøőō', 'o'),
		(u'řŕ', 'r'), (u'șşśšŝ', 's'), (u'țţťŧ', 't'), (u'ùúûüůűūųŭ', 'u'), (u'ýÿ', 'y'), (u'žźż', 'z')):
	for _l in _litere:
		_TABEL[ord(_l)] = _inlocuire
_TABEL[ord(u'ß')] = 'ss'
_TABEL[ord(u'æ')] = 'ae'
_TABEL[ord(u'œ')] = 'oe'


_NU_LITERA = re.compile(r'[\W_]+', re.UNICODE)


class _TabelSimplu(dict):
	"""Tabelul lui str.translate pentru _simplu, completat la prima vedere a fiecarei litere: semnele combinate (categoria
	M*) se scot, literele din _TABEL se inlocuiesc, restul raman (codul literei). Acelasi rezultat ca filtrul semnelor urmat
	de translate(_TABEL) (cheile lui _TABEL sunt litere, nu semne, iar inlocuirile sunt ASCII), fara un apel Python pentru
	fiecare litera a fiecarui nume (0.7.7, EPG3: pe receptor ~11% din firul indexului la o lista IPTV mare)."""
	MAX = 20000

	def __missing__(self, cod):
		if unicodedata.category(chr(cod)).startswith('M'):
			v = None
		else:
			v = _TABEL.get(cod, cod)
		if len(self) < self.MAX:
			self[cod] = v
		return v


_TABEL_SIMPLU = _TabelSimplu()


def _simplu(text):
	t = (text or '').lower()
	# un nume numai cu litere ASCII (cele mai multe) nu are ce inlocui: translate e partea cea mai scumpa la citirea
	# lamedb-ului (o data pe fiecare canal)
	if _ascii(t):
		return t
	# Compatibility forms and vowel marks must not split Arabic words.
	t = unicodedata.normalize('NFKC', t)
	return t.translate(_TABEL_SIMPLU)


def _ascii(t):
	try:
		return t.isascii()
	except AttributeError:          # Python fara str.isascii
		return False


def normalizeaza(text):
	"""Numele pentru comparare: litere mici, fara diacritice, doar litere si cifre („Pro TV" -> „protv")."""
	return _NU_LITERA.sub('', _simplu(text))


def cuvinte(text):
	return [c for c in _NU_LITERA.split(_simplu(text)) if c]


# ---------------------------------------------------------------- CAID-uri si referinte

def sistem_caid(caid):
	for cheie, _nume, intervale in SISTEME:
		for lo, hi in intervale:
			if lo <= caid <= hi:
				return cheie
	return SISTEM_ALT[0]


def cheie_din_ref(ref):
	"""Cheia unui serviciu, aceeasi din lamedb, din buchet si din referinta care ruleaza.
	DVB fara cale: „sid:ns:tsid:onid" (hex, litere mici, fara tipul serviciului); flux: primele 11 campuri."""
	if not ref:
		return None
	parti = ref.split(':')
	if len(parti) < 10:
		return None
	try:
		campuri = [int(parti[0]), int(parti[1])] + [int(p or '0', 16) for p in parti[2:10]]
	except ValueError:
		return None
	cale = parti[10] if len(parti) > 10 else ''
	if not cale and campuri[0] == 1 and not (campuri[1] & 7):
		return '%x:%x:%x:%x' % (campuri[3], campuri[6], campuri[4], campuri[5])
	if not cale:
		return None
	return '%d:%d:%x:%x:%x:%x:%x:%x:%x:%x:' % tuple(campuri) + cale.lower().replace('%3A', '%3a').replace(':', '%3a')


# prefixele marcajelor ansamblurilor din buchetele DAB+ / DVB-T2 din satelit (Hds/DabT2/buchete.PREFIX_MARCAJ)
PREFIXE_MARCAJ = ('MUX DAB+: ', 'MUX DVB-T2: ')


def ansamblu_din_marcaj(text):
	"""„MUX DAB+: DR Deutschland” -> „DR Deutschland” (numele ansamblului, pentru cautare si semnele randului); un
	marcaj fara prefix ramane intreg."""
	text = (text or '').strip()
	for prefix in PREFIXE_MARCAJ:
		if text.startswith(prefix):
			return text[len(prefix):].strip()
	return text


def _feed_din_url(cale, marcaj):
	"""„http%3a//127.0.0.1%3a8889/t2/<feed>/<plp>" -> feed."""
	cale = cale.replace('%3a', ':').replace('%3A', ':')
	if marcaj not in cale:
		return None
	rest = cale.split(marcaj, 1)[1]
	return rest.split('/', 1)[0] or None


# ---------------------------------------------------------------- canalul

_GOL = frozenset()
_ARE_TTX = frozenset(('ttx',))

# cuvintele dupa care se gasesc si fluxurile noastre (normalizate: „DAB+” -> „dab”, „DVB-T2” -> „dvbt2”), pe langa
# numele postului si numele ansamblului (marcajul buchetului); vezi cuvinte_flux si Canal.rang
CUVINTE_FEL = {'dab': ('dab', 'dabplus'), 't2': ('dvbt2', 't2'), 'iptv': ('iptv',)}


# 0.7.7 (EPG3): ansamblul unui canal IPTV e grupa lui (#NAME din subbouquet.hdsiptv_*), aceeasi pentru sute de canale, iar
# cuvinte_flux o normaliza din nou la fiecare (pe receptor ~18% din firul indexului cu 30.627 de canale IPTV in 751 de
# grupe). Rezultatul (un tuplu, deci nu se poate schimba) se tine minte, cel mult MAX_CUVINTE_FLUX perechi.
_CUVINTE_FLUX = {}
MAX_CUVINTE_FLUX = 4096


def cuvinte_flux(tip, ansamblu=''):
	"""Textele in plus in care se cauta un post DAB/T2: felul, apoi ansamblul intreg si de la fiecare cuvant al lui
	(„DR Deutschland” se gaseste si cu „deutsch”). Normalizate ca numele. () pentru restul canalelor."""
	if not ansamblu or not isinstance(ansamblu, str):
		return _cuvinte_flux(tip, ansamblu)
	cheie = (tip, ansamblu)
	rez = _CUVINTE_FLUX.get(cheie)
	if rez is None:
		rez = _cuvinte_flux(tip, ansamblu)
		if len(_CUVINTE_FLUX) >= MAX_CUVINTE_FLUX:
			_CUVINTE_FLUX.clear()
		_CUVINTE_FLUX[cheie] = rez
	return rez


def _cuvinte_flux(tip, ansamblu):
	rez = list(CUVINTE_FEL.get(tip, ()))
	if ansamblu:
		cuv = cuvinte(ansamblu)
		for i in range(len(cuv)):
			s = ''.join(cuv[i:])
			if s and s not in rez:
				rez.append(s)
	return tuple(rez)

class Canal(object):
	__slots__ = ('nume', 'cheie', 'sufixe', 'ref', 'cheie_mas', 'tip', 'stype', 'poz', 'sisteme', 'acces',
		'rez_baza', 'rez_eticheta_baza', 'cod_baza', 'cod_sigur_baza', 'rez', 'rez_eticheta', 'cod', 'cod_sigur',
		'masti', 'buchet', 'radio', 'ttx_lamedb', 'are', 'ls', 'lsd', 'lst', 'm_lsd', 'm_lst', 'stiut',
		'furnizor', 'fara_nume', 'fs_lamedb', 'fs', 'ms', 'np', 'ansamblu', 'alte', 'tp')

	def __init__(self, nume, ref, cheie_mas, tip, stype=0, poz=None, sisteme=(), acces=None, rez=(), rez_eticheta='',
			cod='', cod_sigur=False, buchet=None, radio=False, ttx_lamedb=False, furnizor='', fara_nume=False,
			fs_lamedb=(), ansamblu='', tp=''):
		self.nume = nume
		self.ansamblu = ansamblu            # DAB/T2: numele ansamblului (marcajul din buchet), altfel ''
		# felul si ansamblul, normalizate (Canal.rang); fara apel pentru canalele din lamedb (cate unul pe fiecare)
		self.alte = cuvinte_flux(tip, ansamblu) if tip in CUVINTE_FEL else ()
		self.furnizor = furnizor
		self.tp = tp                        # transponderul pentru om ("11538 H"), din lamedb
		self.fara_nume = fara_nume          # numele facut la scanare („12271H SID 0x200”), vezi nume_afisat
		self.cheie = normalizeaza(furnizor + ' ' + nume if fara_nume and furnizor else nume)   # ca text_cautat()
		self.sufixe = None                  # se calculeaza la prima ordonare dupa text (rang)
		self.ref = ref
		self.cheie_mas = cheie_mas
		self.tip = tip
		self.stype = stype
		self.poz = poz
		self.sisteme = tuple(sisteme)
		self.acces = acces                  # 'fta', 'criptat' sau None (nu se stie)
		self.rez_baza = tuple(rez)
		self.rez_eticheta_baza = rez_eticheta
		self.cod_baza = cod
		self.cod_sigur_baza = cod_sigur
		self.rez = self.rez_baza
		self.rez_eticheta = rez_eticheta
		self.cod = cod
		self.cod_sigur = cod_sigur
		self.masti = None
		self.buchet = buchet                # buchetul din care vine un flux (pentru pozitionarea listei la pornire)
		self.radio = radio
		self.ttx_lamedb = ttx_lamedb        # c:02 (cTPID) in lamedb: canalul are teletext (servicedvb.cpp 2580)
		self.fs_lamedb = frozenset(fs_lamedb) if fs_lamedb else _GOL   # formatul sunetului din lamedb (FORMAT_DIN_CACHE)
		self.m_lsd = self.m_lst = 0
		# ce face aplica_piste(None), fara apelul de metoda (o data pe fiecare canal din lamedb)
		self.stiut = False
		self.fs, self.ms, self.np = self.fs_lamedb, _GOL, None
		self.are = _ARE_TTX if ttx_lamedb else _GOL
		self.ls = self.lsd = self.lst = ()

	def text_cautat(self):
		"""Textul in care se cauta numele: numele; la un serviciu fara nume, si furnizorul („ert” il gaseste)."""
		if self.fara_nume and self.furnizor:
			return self.furnizor + ' ' + self.nume
		return self.nume

	def nume_afisat(self):
		"""Numele de aratat: numele; la un serviciu fara nume „Fără nume · ERT · 12271H SID 0x200” (furnizorul numai
		cand se stie), ca sa nu para un nume adevarat."""
		if not self.fara_nume:
			return self.nume
		parti = [_('Fără nume')]
		if self.furnizor:
			parti.append(self.furnizor)
		parti.append(self.nume)
		return u' · '.join(parti)

	def rang(self, q):
		"""0: numele incepe cu textul, 1: un cuvant incepe cu textul (sau felul / ansamblul unui post DAB-T2), 2: textul
		e in mijlocul numelui, 3: textul e numai in mijlocul felului sau al ansamblului. None: nu se potriveste deloc."""
		if self.cheie.startswith(q):
			return 0
		in_nume = q in self.cheie
		if in_nume:
			if self.sufixe is None:
				cuv = cuvinte(self.text_cautat())
				self.sufixe = tuple(''.join(cuv[i:]) for i in range(1, len(cuv)))
			for s in self.sufixe:
				if s.startswith(q):
					return 1
		for a in self.alte:
			if a.startswith(q):
				return 1
		if in_nume:
			return 2
		for a in self.alte:
			if q in a:
				return 3
		return None

	def se_potriveste(self, q):
		"""Textul cautat (normalizat) e in nume, in felul sau in ansamblul postului."""
		if q in self.cheie:
			return True
		for a in self.alte:
			if q in a:
				return True
		return False

	def eticheta_acces(self):
		if self.acces == 'fta':
			return 'FTA'
		if self.acces == 'criptat':
			if not self.sisteme:
				return _('Criptat')
			nume = [_(_MSGID_OPTIUNI['sistem'][s]) if s in _MSGID_OPTIUNI['sistem'] else _NUME_SISTEM.get(s, s)
				for s in self.sisteme]
			if len(nume) > 2:
				return '%s +%d' % (nume[0], len(nume) - 1)
			return '/'.join(nume)
		return ''

	def eticheta_cod(self):
		return ETICHETA_COD.get(self.cod, '')

	def eticheta_pozitie(self):
		if self.tip == 'iptv':
			return 'IPTV'
		if self.tip == 'online':
			return 'Online'
		if self.tip == 'internet' and self.poz is None:
			return 'Internet'
		return text_pozitie(self.poz)

	def aplica_masurare(self, masurare):
		"""masurare = [inaltime, progresiv (1/0/-1), cod] sau None (inapoi la ce spune lamedb)."""
		self.rez, self.rez_eticheta = self.rez_baza, self.rez_eticheta_baza
		self.cod, self.cod_sigur = self.cod_baza, self.cod_sigur_baza
		if not masurare:
			return
		try:
			inaltime, progresiv, cod = int(masurare[0]), int(masurare[1]), masurare[2]
		except (TypeError, ValueError, IndexError):
			return
		if inaltime > 0:
			categorie, linii = categorie_rezolutie(inaltime)
			self.rez = (categorie,)
			self.rez_eticheta = '%d%s' % (linii, {1: 'p', 0: 'i'}.get(progresiv, ''))
		if cod in ETICHETA_COD:
			self.cod, self.cod_sigur = cod, True

	def aplica_piste(self, trasaturi):
		"""trasaturi = HdsPisteCanale.trasaturi(inregistrare): (optiunile „Are”, teletextul e stiut, limbile sunetului,
		limbile subtitrarilor DVB, limbile paginilor de subtitrare teletext[, (formatele sunetului, mono / stereo /
		multi, numarul pistelor de sunet sau None)]); None = canal fara piste stiute. Formatul sunetului: din piste,
		altfel din lamedb (fs_lamedb)."""
		self.stiut = bool(trasaturi)       # canalul are o inregistrare in baza pistelor
		self.fs, self.ms, self.np = self.fs_lamedb, _GOL, None
		if not trasaturi:
			self.are = _ARE_TTX if self.ttx_lamedb else _GOL
			self.ls = self.lsd = self.lst = ()
			return
		are, tt_stiut, ls, lsd, lst = trasaturi[:5]
		are = set(are)
		if not tt_stiut and self.ttx_lamedb:
			are.add('ttx')
		self.are = frozenset(are)
		self.ls, self.lsd, self.lst = tuple(ls), tuple(lsd), tuple(lst)
		if len(trasaturi) > 5 and trasaturi[5]:
			fs, ms, np = trasaturi[5]
			if fs:
				self.fs = frozenset(fs)
			self.ms = frozenset(ms)
			self.np = np if isinstance(np, int) and np > 0 else None


def rez_din_tip_si_nume(stype, nume):
	"""Rezolutiile posibile si eticheta pentru un canal inca neprivit.
	Un canal cu tipul 0x1F al carui nume spune UHD sau 4K intra si la 4K, fiindca unii emitatori trimit ultra pe
	tipul de HD; restul canalelor 0x1F raman HD pana cand inaltimea se masoara la vizionare."""
	rez, et = REZ_DIN_TIP.get(stype, ()), ETICHETA_REZ_DIN_TIP.get(stype, '')
	if stype == 0x1F and nume and _NUME_ULTRA.search(nume):
		return ('1080', '4k'), 'HD/4K'
	return rez, et


def categorie_rezolutie(inaltime):
	"""Inaltimea masurata -> (categoria filtrului, liniile de afisat)."""
	if inaltime >= 1500:
		return '4k', 2160
	if inaltime >= 900:
		return '1080', 1080
	if inaltime >= 650:
		return '720', 720
	return 'sd', 576 if inaltime > 480 else inaltime


# ---------------------------------------------------------------- lamedb

# polarizarea din randul transponderului de satelit (lamedb: 0 orizontala, 1 verticala, 2 circulara stanga, 3 dreapta)
_POLARIZARE = {0: 'H', 1: 'V', 2: 'L', 3: 'R'}


def text_transponder(date):
	"""Randul transponderului din lamedb -> transponderul pentru om: "11538 H" (satelit: frecventa in MHz si
	polarizarea), "346 MHz" (cablu: frecventa in kHz in lamedb; terestru: in Hz); "" cand randul nu se intelege."""
	try:
		if date.startswith('s '):
			c = date[2:].split(':')
			return ('%d %s' % ((int(c[0]) + 500) // 1000, _POLARIZARE.get(int(c[2]), ''))).strip()
		if date.startswith('c '):
			return '%d MHz' % ((int(date[2:].split(':')[0]) + 500) // 1000)
		if date.startswith('t '):
			return '%d MHz' % ((int(date[2:].split(':')[0]) + 500000) // 1000000)
	except (ValueError, IndexError):
		pass
	return ''


def citeste_lamedb(text, ritm=None):
	"""Contractul public: text lamedb -> lista de Canal, inclusiv furnizorii dedusi."""
	import io
	text = _text_lista_repede(text)
	def linii():
		yield from io.StringIO(text)
		if text.endswith('\n'):
			yield ''
	canale = list(_lamedb_randuri(linii(), Canal, ritm))
	furnizori_pe_transponder(canale)
	return canale


def _lamedb_randuri(linii, fabrica, ritm=None):
	linii = iter(linii)
	if not next(linii, '').startswith('eDVB services /') or next(linii, '').strip() != 'transponders':
		return
	transpondere, frecvente = {}, {}
	for linie in linii:
		if linie.strip() == 'end':
			break
		if ritm is not None:
			ritm()
		cheie = linie.strip().lower()
		date = next(linii, '').strip()
		poz = None
		if date.startswith('s '):
			try:
				poz = int(date[2:].split(':')[4])
				if poz < 0:
					poz += 3600
			except (ValueError, IndexError):
				pass
		elif date.startswith('c '):
			poz = POZ_CABLU
		elif date.startswith('t '):
			poz = POZ_TERESTRU
		transpondere[_cheie_tp(cheie)] = poz
		frecvente[_cheie_tp(cheie)] = text_transponder(date)
		sfarsit = ''
		for sfarsit in linii:
			if sfarsit.strip() in ('/', 'end'):
				break
		if sfarsit.strip() == 'end':
			break
	if next(linii, '').strip() != 'services':
		return
	for linie in linii:
		if linie.strip() == 'end':
			break
		nume, date = next(linii, None), next(linii, None)
		if nume is None or date is None:
			break
		if ritm is not None:
			ritm()
		c = _canal_lamedb(linie.strip(), nume.rstrip('\r\n'), date.rstrip('\r\n'),
			transpondere, frecvente, fabrica)
		if c is not None:
			yield c


def _cheie_tp(cheie):
	parti = cheie.split(':')
	try:
		return (int(parti[0], 16), int(parti[1], 16), int(parti[2], 16))
	except (ValueError, IndexError):
		return None


def _canal_lamedb(cheie, nume, date, transpondere, frecvente=None, fabrica=Canal):
	parti = cheie.split(':')
	if len(parti) < 6:
		return None
	try:
		sid, ns, tsid, onid = int(parti[0], 16), int(parti[1], 16), int(parti[2], 16), int(parti[3], 16)
		stype = int(parti[4])
	except ValueError:
		return None
	if stype in TIPURI_RADIO:
		tip = 'radio'
	elif stype in TIPURI_TV:
		tip = 'tv'
	else:
		return None
	if not nume.strip():
		return None
	furnizor, caids, steaguri, vpid, vtype, tpid = '', [], 0, None, None, None
	formate = set()
	if len(date) > 1 and date[1] == ':':
		for camp in date.split(','):
			if len(camp) < 2 or camp[1] != ':':
				continue
			litera, valoare = camp[0], camp[2:]
			try:
				if litera == 'p':
					furnizor = valoare
				elif litera == 'C':
					caids.append(int(valoare, 16))
				elif litera == 'c':
					idx, val = int(valoare[:2]), int(valoare[2:], 16)
					if idx == 0:
						vpid = val
					elif idx == 2:
						tpid = val
					elif idx == 5:
						vtype = val
					elif idx in FORMAT_DIN_CACHE:
						formate.add(FORMAT_DIN_CACHE[idx])
				elif litera == 'f':
					steaguri = int(valoare, 16)
			except ValueError:
				continue
	else:
		furnizor = date
	if steaguri & DX_DONTSHOW or furnizor in FURNIZORI_PURTATORI:
		return None
	poz = transpondere.get((ns, tsid, onid))
	if poz is None:
		sus = ns >> 16
		if sus == 0xFFFF:
			poz = POZ_CABLU
		elif sus == 0xEEEE:
			poz = POZ_TERESTRU
		elif 0 < sus < 3600:
			poz = sus
	sisteme = []
	for caid in caids:
		s = sistem_caid(caid)
		if s not in sisteme:
			sisteme.append(s)
	if sisteme:
		sisteme = [s[0] for s in SISTEME if s[0] in sisteme] + ([SISTEM_ALT[0]] if SISTEM_ALT[0] in sisteme else [])
	if tip == 'radio':
		rez, rez_et, cod, sigur = (), '', '', False
	else:
		rez, rez_et = rez_din_tip_si_nume(stype, nume)
		declarat = COD_DIN_TIP.get(stype, '')
		if vtype is not None:
			cod, sigur = COD_DIN_VTYPE.get(vtype, 'alt'), True
		elif vpid is not None and declarat not in ('h264', 'h265'):
			cod, sigur = 'mpeg2', True
		else:
			# PID video fara tip pe un serviciu declarat H.264/H.265: nu e dovada de MPEG-2 (un program care nu
			# stie HEVC scrie PID-ul si lasa tipul gol, vazut in lamedb-ul emulatorului la tipul 0x1F)
			cod, sigur = declarat, False
	ref = '1:0:%X:%X:%X:%X:%X:0:0:0:' % (stype, sid, tsid, onid, ns)
	nume = nume.strip()
	fara_nume = ' SID 0x' in nume and _NUME_SCANARE.match(nume) is not None
	if furnizor.startswith('DVB-') and _FURNIZOR_SCANARE.match(furnizor):
		furnizor = ''
	return fabrica(nume, ref, '%x:%x:%x:%x' % (sid, ns, tsid, onid), tip, stype, poz, sisteme,
		'criptat' if caids or steaguri & DX_CODAT else 'fta', rez, rez_et, cod, sigur, radio=(tip == 'radio'), ttx_lamedb=tpid is not None,
		furnizor=furnizor, fara_nume=fara_nume, fs_lamedb=formate,
		tp=(frecvente or {}).get((ns, tsid, onid), ''))


# numele si furnizorul facute la scanare pentru un serviciu gasit numai in PAT, fara SDT (lib/dvb/scan.cpp):
# „12271H SID 0x200” (satelit), „474000 SID 0x1” (cablu, terestru); furnizorul „DVB-S2 8PSK 12271H 39.0°E” sau gol
_NUME_SCANARE = re.compile(r'^\d+[HV]? SID 0x[0-9a-fA-F]+$')
_FURNIZOR_SCANARE = re.compile(r'^DVB-[SCT]2? ')


def furnizori_pe_transponder(canale):
	"""Serviciile fara nume, fara furnizor adevarat, primesc furnizorul cel mai des intalnit la canalele cu nume de pe
	acelasi transponder (aceeasi cheie ns:tsid:onid). Schimba canalele pe loc."""
	fara = [c for c in canale if c.fara_nume and not c.furnizor and c.cheie_mas]
	if not fara:
		return
	pe_tp = dict((c.cheie_mas[c.cheie_mas.find(':') + 1:], {}) for c in fara)
	for c in canale:
		if c.furnizor and not c.fara_nume and c.cheie_mas:
			d = pe_tp.get(c.cheie_mas[c.cheie_mas.find(':') + 1:])
			if d is not None:
				d[c.furnizor] = d.get(c.furnizor, 0) + 1
	for c in fara:
		d = pe_tp[c.cheie_mas[c.cheie_mas.find(':') + 1:]]
		if d:
			c.furnizor = sorted(d.items(), key=lambda x: (-x[1], x[0]))[0][0]
			c.cheie = normalizeaza(c.text_cautat())
			c.sufixe = None


# ---------------------------------------------------------------- randurile care arata la fel

def _transponder_canal(c):
	"""Transponderul unui canal DVB (spatiul de nume, TSID si ONID din cheia lui); la un flux, referinta lui."""
	k = c.cheie_mas
	return k[k.find(':') + 1:] if k else c.ref


def _sid_canal(c):
	if not c.cheie_mas:
		return None
	try:
		return int(c.cheie_mas.split(':', 1)[0], 16)
	except ValueError:
		return None


def _imparte(lista, cheie):
	"""Lista impartita dupa cheie, in ordinea primei aparitii a fiecarei chei."""
	grupe, ordine = {}, []
	for x in lista:
		k = cheie(x)
		if k not in grupe:
			grupe[k] = []
			ordine.append(k)
		grupe[k].append(x)
	return [grupe[k] for k in ordine]


def _texte_deosebire(canale):
	"""Canale diferite care arata la fel -> {id(canal): [bucatile care il deosebesc]}: pozitia, cand difera; intre cele
	de pe aceeasi pozitie, transponderul (frecventa si polarizarea), cand difera; intre cele de pe acelasi transponder,
	furnizorul, cand fiecare il are pe al lui, altfel SID-ul (acelasi pe toate listele si pe siturile cu sateliti)."""
	rez = dict((id(c), []) for c in canale)
	pe_poz = _imparte(canale, lambda c: c.poz)
	for l1 in pe_poz:
		if len(pe_poz) > 1:
			for c in l1:
				t = c.eticheta_pozitie()
				if t:
					rez[id(c)].append(t)
		if len(l1) < 2:
			continue
		pe_tp = _imparte(l1, _transponder_canal)
		for l2 in pe_tp:
			if len(pe_tp) > 1:
				for c in l2:
					if c.tp:
						rez[id(c)].append(c.tp)
			if len(l2) < 2:
				continue
			furnizori = [c.furnizor for c in l2]
			if all(furnizori) and len(set(furnizori)) == len(furnizori):
				for c in l2:
					rez[id(c)].append(c.furnizor)
				continue
			for c in l2:
				sid = _sid_canal(c)
				if sid is not None:
					rez[id(c)].append('SID %d' % sid)
	return rez


def deosebiri_treptat(elemente, nume=None, vizibil=None, canal=None, pas=None):
	"""Ce deosebeste randurile care altfel arata la fel (acelasi nume, aceleasi semne), ca omul sa stie care e care.
	elemente: randurile, in ordinea de pe ecran; nume(e): cheia ieftina a numelui (implicit Canal.cheie); vizibil(e): tot
	ce arata randul, ca tuplu (cerut numai pentru numele care apar de cel putin doua ori; implicit numele afisat si
	pozitia); canal(e): Canal-ul randului, sau None pentru un rand fara canal (implicit chiar e). Acelasi canal de doua
	ori in lista nu are ce deosebi. Generator: un yield la fiecare `pas` randuri. -> {id(e): text}, numai pentru randurile
	dintr-un grup de cel putin doua canale diferite (bucatile din _texte_deosebire, cu " · " intre ele)."""
	nume = nume or (lambda c: c.cheie)
	vizibil = vizibil or (lambda c: (c.nume_afisat(), c.poz))
	canal = canal or (lambda c: c)
	pas = pas or PAS_TREPTAT
	pe_nume = {}
	for i, e in enumerate(elemente):
		if canal(e) is not None:
			pe_nume.setdefault(nume(e), []).append(e)
		if i % pas == pas - 1:
			yield
	rez = {}
	facute = 0
	for lista in pe_nume.values():
		if len(lista) < 2:
			continue
		for grup in _imparte(lista, vizibil):
			unice, vazute = [], set()
			for e in grup:
				c = canal(e)
				if id(c) not in vazute:
					vazute.add(id(c))
					unice.append(c)
			if len(unice) < 2:
				continue
			texte = _texte_deosebire(unice)
			for e in grup:
				t = u' · '.join(texte[id(canal(e))])
				if t:
					rez[id(e)] = t
		facute += len(lista)
		if facute >= pas:
			facute = 0
			yield
	return rez


def deosebiri(elemente, nume=None, vizibil=None, canal=None):
	"""deosebiri_treptat dintr-o bucata."""
	gen = deosebiri_treptat(elemente, nume, vizibil, canal)
	while True:
		try:
			next(gen)
		except StopIteration as gata:
			return gata.value


# ---------------------------------------------------------------- buchetele

# releul DAB+ asculta pe 8898 (Hds/DabT2/profil.py, DAB.port); referintele scrise inainte pe 8888 (porturi_vechi)
# raman posturi DAB+ pana cand buchetul se reface
MARCAJ_DAB = '127.0.0.1:8898/dab/'
MARCAJE_DAB = (MARCAJ_DAB, '127.0.0.1:8888/dab/')
MARCAJ_T2 = '127.0.0.1:8889/t2/'


def _marcaj_dab(cale_simpla):
	"""Marcajul DAB+ gasit in cale (portul de acum sau cel vechi), altfel None."""
	for m in MARCAJE_DAB:
		if m in cale_simpla:
			return m
	return None


def fisiere_buchete(director):
	"""Buchetele din bouquets.tv / bouquets.radio (FROM BOUQUET "..."), in ordine, fara dubluri."""
	rez = []
	for index in ('bouquets.tv', 'bouquets.radio'):
		text = _citeste_text(os.path.join(director, index))
		if not text:
			continue
		for linie in text.splitlines():
			if 'FROM BOUQUET "' not in linie:
				continue
			nume = linie.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
			if nume and '/' not in nume and nume not in rez:
				rez.append(nume)
	for nume in ('userbouquet.hds_t2.tv', 'userbouquet.hds_abertis.tv', 'userbouquet.hds_dab.radio',
			'userbouquet.hdsdvbi.tv', 'userbouquet.hdsdvbi.radio'):
		if nume not in rez and os.path.isfile(os.path.join(director, nume)):
			rez.append(nume)
	# grupele furnizorului stau sub un singur rand din bouquets.tv (Components/HdsIptvSurse.py): se urmeaza un nivel in plus
	if BUCHET_IPTV in rez:
		rez.extend(n for n in _grupe_iptv(director) if n not in rez)
	# grupele locurilor adaugate de extensii (Components/HdsLocuriLista.py): numai cele umplute deja au fisier
	for prefix in _prefixe_locuri():
		try:
			rez.extend(n for n in sorted(os.listdir(director)) if n.startswith(prefix) and n not in rez)
		except OSError:
			pass
	return rez


def _prefixe_locuri():
	try:
		from Components import HdsLocuriLista as L
		return [d['prefix'] for d in L.locuri()]
	except Exception:
		return []


def _marcaje_locuri():
	try:
		from Components import HdsLocuriLista as L
		return [d['marcaj'] for d in L.locuri()]
	except Exception:
		return []


BUCHET_IPTV = 'userbouquet.hdsiptv.tv'
_PREFIX_GRUPA_IPTV = 'subbouquet.hdsiptv_'
MARCAJ_IPTV = '127.0.0.1:8897/tv/'


def _grupe_iptv(director):
	text = _citeste_text(os.path.join(director, BUCHET_IPTV)) or ''
	rez = []
	for linie in text.splitlines():
		if 'FROM BOUQUET "' in linie:
			nume = linie.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
			if nume.startswith(_PREFIX_GRUPA_IPTV) and '/' not in nume:
				rez.append(nume)
	return rez


def citeste_buchet(text, nume_fisier, pozitii_feed=None, ritm=None):
	"""Contractul public: fluxurile unui buchet -> lista de Canal."""
	text = text_lista(text or '')
	return list(_buchet_randuri(lambda: text.splitlines(), nume_fisier, pozitii_feed, Canal, ritm))


def _intrari_buchet(linii):
	ref, descriere = None, None
	for linie in linii:
		linie = linie.rstrip('\r\n')
		if linie.startswith('#SERVICE '):
			if ref is not None:
				yield ref, descriere
			ref, descriere = linie[9:].strip(), None
		elif linie.startswith('#DESCRIPTION ') and ref is not None and descriere is None:
			descriere = linie[13:].strip()
	if ref is not None:
		yield ref, descriere


def _buchet_randuri(linii, nume_fisier, pozitii_feed, fabrica, ritm=None):
	pozitii_feed = pozitii_feed or {}
	grupa = ''
	if nume_fisier.startswith(_PREFIX_GRUPA_IPTV):
		for linie in linii():
			if linie.startswith('#NAME '):
				grupa = linie[6:].strip()
	radio_buchet = nume_fisier.endswith('.radio')
	marcaje_locuri = _marcaje_locuri()
	# marcajul de deasupra: in buchetele DAB+ / DVB-T2 din satelit fiecare ansamblu (feed) are un marcaj cu numele lui
	# (Hds/DabT2/buchete.py, intrari_noi), urmat de posturile lui
	marcaj = ''
	for ref, descriere in _cu_ritm(_intrari_buchet(linii()), ritm):
		parti = ref.split(':')
		if len(parti) > 1 and parti[1] == '64':
			# numai marcajele noastre (1:64:4844xxxx, Hds/DabT2/buchete.ref_marcaj) sunt ansambluri; un marcaj pus de om
			# (de pilda „Preferatele mele” in Favorite) nu e numele ansamblului posturilor de sub el
			nostru = len(parti) > 2 and parti[2].upper().startswith('4844') and len(parti[2]) == 8
			marcaj = ansamblu_din_marcaj(descriere or ':'.join(parti[11:])) if nostru else ''
			continue
		if len(parti) < 11 or not parti[10] or 'FROM BOUQUET' in ref:
			continue
		try:
			fel, steaguri, stype = int(parti[0]), int(parti[1]), int(parti[2] or '0', 16)
		except ValueError:
			continue
		if steaguri & 64 or (steaguri & 7) == 7:     # marcaj sau director
			continue
		cale = parti[10]
		nume = descriere or ':'.join(parti[11:]).strip()
		if not nume:
			continue
		cheie_mas = cheie_din_ref(ref)
		simpla = cale.replace('%3a', ':').replace('%3A', ':')
		marcaj_dab = _marcaj_dab(simpla)
		if marcaj_dab:
			feed = _feed_din_url(cale, marcaj_dab)
			c = fabrica(nume, ref, cheie_mas, 'dab', stype, pozitii_feed.get(('dab', feed)), (), 'fta', (), '', '',
				False, buchet=nume_fisier, radio=True, ansamblu=marcaj)
		elif MARCAJ_IPTV in simpla or (nume_fisier.startswith(_PREFIX_GRUPA_IPTV) or nume_fisier == BUCHET_IPTV) and '://' in simpla:
			# un canal de la furnizorul omului, si cand e pus de om in alt buchet; grupa furnizorului (#NAME) se cauta si ea
			c = fabrica(nume, ref, cheie_mas, 'iptv', stype, None, (), None, (), '', '', False, buchet=nume_fisier, radio=False,
				ansamblu=grupa)
		elif any(m in simpla for m in marcaje_locuri):
			# un post al unui loc adaugat de o extensie, si cand e pus de om in alt buchet
			c = fabrica(nume, ref, cheie_mas, 'online', stype, None, (), None, (), '', '', False, buchet=nume_fisier,
				radio=radio_buchet or stype in TIPURI_RADIO)
		elif MARCAJ_T2 in simpla:
			feed = _feed_din_url(cale, MARCAJ_T2)
			radio = stype in TIPURI_RADIO
			c = fabrica(nume, ref, cheie_mas, 't2', stype, pozitii_feed.get(('t2', feed)), (), None,
				*(((), '') if radio else rez_din_tip_si_nume(stype, nume)),
				'' if radio else COD_DIN_TIP.get(stype, ''), False, buchet=nume_fisier, radio=radio, ansamblu=marcaj)
		elif '://' in simpla:
			radio = radio_buchet or stype in TIPURI_RADIO
			c = fabrica(nume, ref, cheie_mas, 'internet', stype, None, (), None, (), '', '', False,
				buchet=nume_fisier, radio=radio)
		else:
			continue
		yield c


def _citeste_text(cale):
	try:
		with open(cale, 'rb') as f:
			return _text_lista_repede(f.read())
	except (IOError, OSError):
		return None


# 0.7.7 (UIF): text_lista (Components/HdsListeText) trece expresia surogatelor peste tot textul dintr-o bucata, in C, cu
# lacatul Python tinut: pe lamedb-ul de 2,2 MB al unei liste de 23.920 de servicii 0,3-0,5 s pe ARM, de doua ori (la
# citire si in citeste_lamedb), iar firul enigma2 statea 0,4-0,9 s cat firul indexului citea lamedb-ul (masurat pe un
# SF8008). Acelasi rezultat, fara bucata lunga: un text UTF-8 valid (bytes) sau fara surogate (str) n-are ce schimba;
# altfel (liste vechi, cu octeti CP1252) text_lista pe bucati de ~BUCATA_TEXT, fiecare taiata dupa un sfarsit de rand
# (expresia nu trece de un rand, iar octetul 0x0A nu face parte din nicio secventa UTF-8, deci decodarea e aceeasi).
BUCATA_TEXT = 65536


def _text_lista_repede(text):
	"""text_lista(text), cu acelasi rezultat, fara sa tina lacatul Python mult pe un text mare (vezi mai sus)."""
	if not isinstance(text, (bytes, str)):
		return text_lista(text)
	if isinstance(text, bytes):
		try:
			return text.decode('utf-8')
		except UnicodeDecodeError:
			sep = b'\n'
	else:
		if text.isascii():
			return text
		try:
			text.encode('utf-8')
			return text
		except UnicodeEncodeError:
			sep = '\n'
	parti = []
	i, n = 0, len(text)
	while i < n:
		j = text.find(sep, i + BUCATA_TEXT - 1)
		j = n if j < 0 else j + 1
		parti.append(text_lista(text[i:j]))
		i = j
	return ''.join(parti)


# ---------------------------------------------------------------- buchetele DAB+ / DVB-T2 din satelit in lista de canale
# Posturile nu sunt in lamedb (sunt fluxuri de la releele locale), deci nu apar in „Toate”, „Sateliți” sau „Furnizori”,
# iar cu „mai multe buchete” oprit (implicit) nici buchetul lor nu se vede. Lista de canale le pune un dosar in
# „Sateliți” si pagina /channels le pune in lista de buchete (Screens/ChannelSelection.py, canale_web.py).
# In plus: buchetul "Canale de pe internet (DVB-I)" (Plugins/SystemPlugins/HdsDvbI), mereu in lista, fara nicio
# scanare: cu "mai multe buchete" oprit sta tot ca dosar in "Sateliti". Fluxurile de distributie de pe 30W (felul
# abertis din Hds/DabT2) au buchetul lor, "Abertis 30°W" (Hds/DabT2/buchete.BUCHET_ABERTIS), facut numai cand are
# programe.
BUCHETE_FLUXURI = (('dab', 'radio', 'userbouquet.hds_dab.radio'), ('t2', 'tv', 'userbouquet.hds_t2.tv'),
	('abertis', 'tv', 'userbouquet.hds_abertis.tv'),
	('dvbi', 'tv', 'userbouquet.hdsdvbi.tv'), ('dvbi', 'radio', 'userbouquet.hdsdvbi.radio'))
_buchete_fluxuri = {}


def fel_flux(ref_sau_cale):
	"""'dab' sau 't2' pentru referinta (sau calea) unui post DAB+ / DVB-T2 din satelit, altfel None."""
	c = (ref_sau_cale or '').replace('%3a', ':').replace('%3A', ':')
	if _marcaj_dab(c):
		return 'dab'
	if MARCAJ_T2 in c:
		return 't2'
	return None


def ref_buchet_flux(fisier):
	"""Referinta dosarului unui buchet, aceeasi ca randul din bouquets.tv / bouquets.radio."""
	return '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (2 if fisier.endswith('.radio') else 1, fisier)


def fel_buchet_flux(ref_sau_cale):
	"""'dab' / 't2' pentru dosarul (referinta sau calea lui) unui buchet DAB+ / DVB-T2 din satelit, altfel None."""
	c = ref_sau_cale or ''
	for fel, _lista, fisier in BUCHETE_FLUXURI:
		if ('FROM BOUQUET "%s"' % fisier) in c:
			return fel
	return None


def buchete_fluxuri(lista, director=None):
	"""[(fel, fisier)] ale listei 'tv' sau 'radio' care se pot deschide: fisierul exista si e trecut in
	bouquets.<lista> (eDVBDB incarca un userbouquet numai prin index; un buchet scos de om din lista ramane scos).
	Se tine minte dupa data si marimea fisierelor: la umplerea listei „Sateliți” costa cateva os.stat."""
	director = director or DIRECTOR
	index = os.path.join(director, 'bouquets.%s' % lista)
	ale_listei = [(fel, f) for fel, l, f in BUCHETE_FLUXURI if l == lista]
	sem = _semnatura([index] + [os.path.join(director, f) for _fel, f in ale_listei])
	vechi = _buchete_fluxuri.get((director, lista))
	if vechi is not None and vechi[0] == sem:
		return vechi[1]
	text = _citeste_text(index) or ''
	rez = [(fel, f) for fel, f in ale_listei
		if os.path.isfile(os.path.join(director, f)) and ('FROM BOUQUET "%s"' % f) in text]
	_buchete_fluxuri[(director, lista)] = (sem, rez)
	return rez


def nume_buchet_flux(fel):
	"""Numele buchetului, tradus acum (in fisier #NAME e scris in romana, la scanare)."""
	if fel == 'dvbi':
		return _('Canale de pe internet (DVB-I)')
	if fel == 'abertis':
		return u'Abertis 30\u00b0W'
	return _('DAB+ din satelit') if fel == 'dab' else _('DVB-T2 din satelit')


def fel_dosar_text(fel):
	"""Felul dosarului, sub numele lui in panoul din dreapta al listei."""
	if fel == 'dvbi':
		return _('Canale primite prin internet, din listele DVB-I ale țării alese')
	if fel == 'abertis':
		return _('Canale terestre spaniole recepționate din satelit')
	return _('Posturi de radio DAB+ recepționate din satelit') if fel == 'dab' else _('Canale DVB-T2 recepționate din satelit')


def text_buchet_gol(fel, cuOk=True):
	"""Ce vede omul intr-un buchet DAB+ / DVB-T2 gol: ce e si cum se umple. cuOk: in lista buchetului, unde OK porneste
	cautarea (numai sagetile si OK); fara: in pagina web."""
	ce, unde = _texte_gol(fel)
	if cuOk:
		if fel == 'dvbi':
			# fara liste pentru tara: OK alege alta tara; altfel OK cauta acum cele mai noi liste (ChannelSelection)
			ok = _('Apasă OK ca să alegi altă țară.') if dvbi_fara_liste()[0] else _(
				'Caut acum cele mai noi liste DVB-I și le adaug? Apasă OK.')
		else:
			ok = _('Apasă OK ca să cauți acum.')
		return ce + '\n\n' + ok + ' ' + unde
	return ce + '\n\n' + unde


def dvbi_fara_liste():
	"""(True, tara) cand tara DVB-I de acum n-are liste in registre (Components/HdsDvbISetari.faraListe); altfel (False, "")."""
	try:
		try:
			from Components.HdsDvbISetari import faraListe
		except ImportError:
			from HdsDvbISetari import faraListe
		return faraListe()
	except Exception as e:
		print('[HdsIndexCanale] starea DVB-I: %s' % e)
		return False, ''


def _nume_tara(cod):
	try:
		try:
			from Components.HdsListeCabluTerestru import nume_tara
		except ImportError:
			from HdsListeCabluTerestru import nume_tara
		return nume_tara(cod)
	except Exception:
		return cod


def _texte_gol(fel):
	if fel == 'dvbi':
		fara, tara = dvbi_fara_liste()
		if fara:
			return (_('Pentru %s nu sunt încă liste DVB-I publice (canale de televiziune prin internet). Receptorul verifică singur în fiecare zi și le adaugă când apar.') % _nume_tara(tara),
				_('Altă țară se alege în Meniu > Setări > Surse de pe internet > DVB-I.'))
		return (_('Aici apar singure canalele de pe internet (DVB-I) din listele publice ale țării tale, fără scanare și fără antenă, și se țin la zi din oră în oră.'),
			_('Țara și listele se schimbă în Meniu > Setări > Surse de pe internet > DVB-I.'))
	if fel == 'abertis':
		return (_('Aici apar canalele terestre spaniole recepționate din satelit. Lista e goală: încă nu ai căutat pe 30°V.'),
			_('Căutarea e în Meniu > Scanare > Satelit > DVB-T2 prin satelit.'))
	if fel == 'dab':
		return (_('Aici apar posturile de radio DAB+ recepționate din satelit. Lista e goală: încă nu ai căutat posturi DAB+.'),
			_('Căutarea e în Meniu > Scanare > Satelit > DAB+ prin satelit.'))
	return (_('Aici apar canalele DVB-T2 recepționate din satelit (televiziune terestră trimisă prin satelit). Lista e goală: încă nu ai căutat canale DVB-T2.'),
		_('Căutarea e în Meniu > Scanare > Satelit > DVB-T2 prin satelit.'))


def texte_dosar(fel, n):
	"""(sus, jos) pentru randul dosarului in panoul din dreapta al listei, deasupra si dedesubtul barii emisiunii:
	gol = ce e si unde e cautarea; cu posturi = cate are si cum se completeaza."""
	if not n:
		return _texte_gol(fel)
	if fel == 'dvbi':
		return (ngettext('%d canal', '%d canale', n) % n + '.',
			_('Lista se actualizează singură de pe internet, din oră în oră.'))
	if fel == 'dab':
		return (ngettext('%d post', '%d posturi', n) % n + '.',
			_('Lista se completează când cauți din nou în Meniu > Scanare > Satelit > DAB+ prin satelit.'))
	return (ngettext('%d canal', '%d canale', n) % n + '.',
		_('Lista se completează când cauți din nou în Meniu > Scanare > Satelit > DVB-T2 prin satelit.'))


def _semnatura(cai):
	rez = []
	for cale in cai:
		try:
			st = os.stat(cale)
			rez.append((cale, st.st_mtime, st.st_size))
		except OSError:
			rez.append((cale, None, None))
	return tuple(rez)


# ---------------------------------------------------------------- indexul


# Blocurile limiteaza atat tabelele temporare de coduri, cat si memoria retinuta de un rezultat vechi.
PAS_COMPACT = 512
_CALDE = frozenset(('cheie', 'sufixe', 'masti', 'fara_nume', 'alte'))


class _TamponDuplicat(Canal):
	"""Un singur tampon reutilizat pentru intrarile care nu ajung in index."""
	__slots__ = ()


class _ValoriCompacte:
	__slots__ = ('valori', 'coduri', 'tabel')

	def __init__(self):
		from array import array
		self.valori, self.coduri, self.tabel = [], array('B'), {}

	def _cod(self, valoare):
		if self.tabel is None:
			self.tabel = {}
			for i, v in enumerate(self.valori):
				try:
					self.tabel[(type(v), v)] = i
				except TypeError:
					pass
		cheie = (type(valoare), valoare)
		try:
			return self.tabel[cheie]
		except (KeyError, TypeError):
			cod = len(self.valori)
			if cod >= (1 << (8 * self.coduri.itemsize)):
				from array import array
				self.coduri = array('H' if cod < 65536 else 'I', self.coduri)
			self.valori.append(valoare)
			try:
				self.tabel[cheie] = cod
			except TypeError:
				pass
			return cod

	def ia(self, i):
		return self.valori[self.coduri[i]]

	def pune(self, i, valoare):
		if i < len(self.coduri):
			vechi = self.ia(i)
			if vechi is valoare or (type(vechi) is type(valoare) and vechi == valoare):
				return
			# Actualizarile repetate nu pastreaza fara limita valorile iesite din folosinta.
			if len(self.valori) > 2 * len(self.coduri) + 256:
				from array import array
				valori, coduri = self.valori, self.coduri
				self.valori, self.coduri, self.tabel = [], array('B'), {}
				for cod in coduri:
					nou = self._cod(valori[cod])
					self.coduri.append(nou)
		cod = self._cod(valoare)
		if i == len(self.coduri):
			self.coduri.append(cod)
		else:
			self.coduri[i] = cod


class _TextCompact:
	__slots__ = ('date', 'offseturi', 'schimbari')

	def __init__(self):
		from array import array
		self.date, self.offseturi, self.schimbari = bytearray(), array('I', [0]), {}

	def ia(self, i):
		if i in self.schimbari:
			return self.schimbari[i]
		p = self.offseturi[i]
		if not self.date[p]:
			return None
		return self.date[p + 1:self.offseturi[i + 1]].decode('utf-8', 'surrogatepass')

	def pune(self, i, valoare):
		if i < len(self.offseturi) - 1:
			self.schimbari[i] = valoare
			return
		self.date.append(0 if valoare is None else 1)
		if isinstance(valoare, str):
			self.date.extend(valoare.encode('utf-8', 'surrogatepass'))
		elif valoare is not None:
			self.schimbari[i] = valoare
		self.offseturi.append(len(self.date))


class _BlocCanale:
	__slots__ = ('coloane', 'n')

	def __init__(self):
		self.n = 0
		self.coloane = {a: (_TextCompact() if a in ('nume', 'ref') else _ValoriCompacte())
			for a in Canal.__slots__ if a not in _CALDE}

	def incheie(self):
		for col in self.coloane.values():
			if isinstance(col, _ValoriCompacte):
				col.tabel = None


class _CanalCompact:
	__slots__ = ('_bloc', '_i', 'cheie', 'sufixe', 'masti', 'fara_nume', 'alte')


def _camp_compact(atribut):
	def ia(c):
		return c._bloc.coloane[atribut].ia(c._i)
	def pune(c, valoare):
		c._bloc.coloane[atribut].pune(c._i, valoare)
	return property(ia, pune)


for _a in Canal.__slots__:
	if _a not in _CALDE:
		setattr(_CanalCompact, _a, _camp_compact(_a))
for _a, _f in Canal.__dict__.items():
	if callable(_f) and _a != '__init__':
		setattr(_CanalCompact, _a, _f)


class ColoaneCanale:
	"""Secventa cu identitati stabile; constructorul si fotografia adauga direct in blocul curent."""
	__slots__ = ('randuri', '_bloc')

	def __init__(self):
		self.randuri, self._bloc = [], None

	def _nou(self):
		if self._bloc is None or self._bloc.n == PAS_COMPACT:
			if self._bloc is not None:
				self._bloc.incheie()
			self._bloc = _BlocCanale()
		c = object.__new__(_CanalCompact)
		c._bloc, c._i = self._bloc, self._bloc.n
		self._bloc.n += 1
		return c

	def creeaza(self, *args, **kwargs):
		c = self._nou()
		Canal.__init__(c, *args, **kwargs)
		return c

	def adauga(self, c):
		self.randuri.append(c)

	def fotografie(self, c):
		r = self._nou()
		for a in Canal.__slots__:
			setattr(r, a, getattr(c, a))
		self.adauga(r)

	def incheie(self):
		for bloc in {c._bloc for c in self.randuri}:
			bloc.incheie()
		if self._bloc is not None:
			self._bloc.incheie()

	def __len__(self):
		return len(self.randuri)

	def __iter__(self):
		return iter(self.randuri)

	def __getitem__(self, i):
		return self.randuri[i]

	def __setitem__(self, i, valoare):
		self.randuri[i] = valoare

	def __eq__(self, alta):
		return self.randuri == (alta.randuri if isinstance(alta, ColoaneCanale) else alta)

	def __mul__(self, n):
		return self.randuri * n

	__rmul__ = __mul__

	def __add__(self, alta):
		return self.randuri + (alta.randuri if isinstance(alta, ColoaneCanale) else alta)

	def __radd__(self, alta):
		return alta + self.randuri

	def sort(self, *args, **kwargs):
		self.randuri.sort(*args, **kwargs)

	def index(self, *args):
		return self.randuri.index(*args)

# 0.7.7 (UIF): pe firul indexului, list.sort pe cele ~23.500 de canale ale unei liste mari compara cheile in C cu lacatul
# Python tinut, ~0,35 s pe ARM, cat firul enigma2 nu poate lucra. Index(complet=False) le sorteaza pe bucati de
# BUCATA_SORTARE (fiecare scurta) unite cu heapq.merge (in Python, deci lacatul se da mai departe): aceeasi ordine, fiindca
# bucatile sunt felii la rand din lista, sortarea lor e stabila, iar merge ia la chei egale intai din bucata dinainte.
BUCATA_SORTARE = 1000


def _cheie_ordine(c):
	return (c.fara_nume, not c.cheie, c.cheie, c.nume.lower())


def _sorteaza_pe_bucati(canale, cheie, bucata=None, ritm=None):
	"""canale.sort(key=cheie), pe loc si cu aceeasi ordine, fara o sortare in C mai lunga decat o bucata. ritm: Ritm,
	chemat la fiecare canal (pauzele firului indexului)."""
	bucata = bucata or BUCATA_SORTARE
	if len(canale) <= bucata:
		canale.sort(key=cheie)
		return
	import heapq
	chei = [cheie(c) for c in _cu_ritm(canale, ritm)]
	k = chei.__getitem__
	bucati = [sorted(range(i, min(i + bucata, len(canale))), key=k) for i in range(0, len(canale), bucata)]
	vechi = list(canale)
	canale[:] = [vechi[i] for i in _cu_ritm(heapq.merge(*bucati, key=k), ritm)]


def _randuri_index(bucati):
	"""Private rows reconstructed on the worker from frozen flat batches."""
	n = len(Canal.__slots__)
	for bucata in bucati:
		for i in range(0, len(bucata), n):
			yield bucata[i:i + n]


def _ingheata_index(x):
	"""Immutable transport for legacy reader values."""
	if isinstance(x, (dict, list, tuple, set, frozenset)):
		valori = x.items() if isinstance(x, dict) else x
		return (type(x), tuple(_ingheata_index(v) for v in valori))
	return (None, x)


def _dezgheata_index(x):
	"""Restore a private value on the worker."""
	fel, valori = x
	return valori if fel is None else fel(_dezgheata_index(v) for v in valori)


def _index_gata(gata):
	if threading.current_thread() is threading.main_thread():
		return gata.is_set()
	return gata.wait(0.001)


class _FotografieIndexSchimbata(Exception):
	"""Retry current preparation after its previous worker has stopped."""
	def __init__(self, gata):
		self.gata = gata


def _numere_optiuni(numar, ritm=None):
	"""Aggregate masks before the owner thread attaches translated labels."""
	cu_optiuni, pe_bit = {}, {}
	for g, masti in numar.items():
		total, valori = 0, {}
		for masca, n in masti.items():
			total += n
			while masca:
				if ritm is not None:
					ritm()
				bit = masca & -masca
				valori[bit] = valori.get(bit, 0) + n
				masca ^= bit
		cu_optiuni[g], pe_bit[g] = total, valori
	return cu_optiuni, pe_bit


class Index(object):
	def __init__(self, canale, complet=True, ritm=None):
		"""complet=False: numai ordinea si bitii (fara limbi, masti si numarare), pentru un index facut pe un fir si
		terminat pe firul enigma2 cu aplica_treptat (Screens/HdsCautareCanale.py, pregatirea in fundal). ritm: Ritm al
		firului indexului (numai cu complet=False, la sortare)."""
		# ordinea de baza: dupa nume (fara diacritice); numele fara nicio litera sau cifra (de ex. „.") spre sfarsit, iar
		# serviciile fara nume (numele facut la scanare) la coada; filtrarea pastreaza ordinea
		if complet:
			canale.sort(key=_cheie_ordine)
		else:
			_sorteaza_pe_bucati(canale, _cheie_ordine, ritm=ritm)
		self.canale = canale
		self.grupe_online = ()  # (fisier, identitate locala, nume, grupa), citite odata cu buchetele
		self.grupe_online_canale = {}
		self.numar_radacina_online = 0
		self.biti = {}
		for g in ('tip', 'rez', 'acces', 'cod', 'are', 'fsunet', 'msunet', 'psunet'):
			self.biti[g] = dict((v, 1 << k) for k, (v, _e) in enumerate(OPTIUNI_FIXE[g]))
		self.biti['sistem'] = dict((s[0], 1 << k) for k, s in enumerate(SISTEME + (SISTEM_ALT,)))
		pozitii = sorted(set(c.poz for c in canale if c.poz is not None), key=_cheie_ordine_poz)
		self.pozitii = pozitii
		self.biti['poz'] = dict((p, 1 << k) for k, p in enumerate(pozitii))
		self.masurari_aplicate = {}
		# privirea aplicata ultima data si versiunea ei (obiectul tinut, nu id-ul lui, care se poate refolosi)
		self.masurari_marcaj = (None, None)
		self.piste_aplicate = None
		self.limba_receptor = None
		self.nume_limba = _nume_limba_implicit
		self.limbi = {'lsunet': [], 'lsub': []}
		self.optiuni = {}
		self.cu_optiuni = dict((g, 0) for g in GRUPURI)
		# cheile canalelor deja calculate pentru baza unica (HdsBazaCanale.tabel_chei), facute de construieste
		self.chei_baza = None
		if complet:
			self._limbi()
			for c in canale:
				self._masti(c)
			self._numara()

	def _limbi(self):
		for _pas in self._limbi_treptat():
			pass

	def _limbi_treptat(self, pas=None):
		"""Limbile care exista in piste: intai limba receptorului, apoi dupa numarul de canale, apoi dupa nume. Bitii
		randurilor „Sunet” si „Subtitrare” se dau in aceasta ordine. Generator: un yield la fiecare `pas` canale."""
		pas = pas or PAS_TREPTAT
		numere = {'lsunet': {}, 'lsub': {}}
		for i, c in enumerate(self.canale):
			for l in c.ls:
				numere['lsunet'][l] = numere['lsunet'].get(l, 0) + 1
			for l in set(c.lsd) | set(c.lst):
				numere['lsub'][l] = numere['lsub'].get(l, 0) + 1
			if i % pas == pas - 1:
				yield
		for g in ('lsunet', 'lsub'):
			numar = numere[g]
			ordine = sorted(numar, key=lambda l: (l != self.limba_receptor, -numar[l], self.nume_limba(l).lower(), l))
			self.limbi[g] = ordine
			self.biti[g] = dict((l, 1 << k) for k, l in enumerate(ordine))

	def _masti(self, c):
		b = self.biti
		mt = b['tip'].get(c.tip, 0)
		mr = 0
		for r in c.rez:
			mr |= b['rez'].get(r, 0)
		ma = b['acces'].get(c.acces, 0)
		ms = 0
		for s in c.sisteme:
			ms |= b['sistem'].get(s, 0)
		mc = b['cod'].get(c.cod, 0)
		mp = b['poz'].get(c.poz, 0)
		mare = 0
		for v in c.are:
			mare |= b['are'].get(v, 0)
		mfs = 0
		for v in c.fs:
			mfs |= b['fsunet'].get(v, 0)
		mms = 0
		for v in c.ms:
			mms |= b['msunet'].get(v, 0)
		mps = b['psunet'].get(str(min(c.np, 3)), 0) if c.np else 0
		mls = 0
		for l in c.ls:
			mls |= b['lsunet'].get(l, 0)
		mld = mlt = 0
		for l in c.lsd:
			mld |= b['lsub'].get(l, 0)
		for l in c.lst:
			mlt |= b['lsub'].get(l, 0)
		c.m_lsd, c.m_lst = mld, mlt
		# in ordinea din GRUPURI
		c.masti = (mt, mr, ma, ms, mc, mp, mare, mfs, mms, mps, mls, mld | mlt)

	def _numara(self):
		for _pas in self._numara_treptat():
			pass

	def _numara_treptat(self, pas=None, numai_numere=False):
		"""Optiunile de aratat: doar cele cu cel putin un canal, in ordinea fixa. cu_optiuni: cate canale au cel putin
		o optiune in fiecare grup (de ex. la cate canale se stie sunetul mono / stereo / multicanal). Generator: un yield
		la fiecare `pas` canale; optiunile se schimba o singura data, la sfarsit."""
		pas = pas or PAS_TREPTAT
		numar = dict((g, {}) for g in GRUPURI)
		cu_piste = 0
		for k, c in enumerate(self.canale):
			cu_piste += bool(c.stiut)
			for i, g in enumerate(GRUPURI):
				m = c.masti[i]
				if m:
					d = numar[g]
					d[m] = d.get(m, 0) + 1
			if k % pas == pas - 1:
				yield
		self._disc_piste = cu_piste
		if numai_numere:
			yield numar
			return
		self._pune_numere(numar)

	def _pune_numere(self, numar, pregatite=None):
		"""Build the small set of translated labels on the owner thread."""
		optiuni = {}
		self.cu_optiuni, pe_bit = _numere_optiuni(numar) if pregatite is None else pregatite
		for i, g in enumerate(GRUPURI):
			if g == 'sistem':
				lista = [(s[0], _(_MSGID_OPTIUNI['sistem'][s[0]]) if s[0] in _MSGID_OPTIUNI['sistem'] else s[1])
					for s in SISTEME + (SISTEM_ALT,)]
			elif g == 'poz':
				lista = [(p, text_pozitie(p)) for p in self.pozitii]
			elif g in ('lsunet', 'lsub'):
				lista = [(l, self.nume_limba(l)) for l in self.limbi[g]]
			else:
				msgid = _MSGID_OPTIUNI.get(g, {})
				lista = [(v, _(msgid[v]) if v in msgid else e) for v, e in OPTIUNI_FIXE[g]]
			rez = []
			for v, eticheta in lista:
				bit = self.biti[g].get(v, 0)
				n = pe_bit[g].get(bit, 0)
				if n:
					rez.append((v, eticheta, n))
			optiuni[g] = rez
		self.optiuni = optiuni

	def grupuri_vizibile(self, fara_imagine=False):
		"""Grupurile cu cel putin doua optiuni folosite (unul cu o singura optiune nu are ce alege); randurile pistelor
		de la o optiune (vezi GRUPURI_PISTE). fara_imagine: fara rezolutie si codare video (se cauta numai radio, vezi
		numai_radio)."""
		return [g for g in GRUPURI if len(self.optiuni.get(g, ())) >= (1 if g in GRUPURI_PISTE else 2) and
			not (fara_imagine and g in GRUPURI_IMAGINE)]

	def eticheta_titlu(self, g, eticheta):
		"""Cum se scrie o optiune aleasa in titlul ecranului („sunet Engleză”)."""
		prefix = _(_MSGID_PREFIX[g]) if g in _MSGID_PREFIX else PREFIX_TITLU.get(g)
		return prefix % eticheta if prefix else eticheta

	def parti_titlu(self, selectie):
		"""Filtrele alese, cate o bucata pe rand, in ordinea randurilor: optiunile aceluiasi rand despartite cu „ / ”,
		sub prefixul randului o singura data („sunet Mono / Stereo”, „piste de sunet: 1 / 2”, „MPEG-2 / H.264”)."""
		parti = []
		for g in GRUPURI:
			alese = selectie.get(g) or ()
			if not alese:
				continue
			etichete = [eticheta for v, eticheta, _n in self.optiuni.get(g, ()) if v in alese]
			if etichete:
				parti.append(self.eticheta_titlu(g, ' / '.join(etichete)))
		return parti

	def canale_cu_piste(self):
		"""Cate canale au o inregistrare in baza pistelor (teletextul din lamedb singur nu ajunge)."""
		if hasattr(self, '_disc_piste'):
			return self._disc_piste
		return sum(1 for c in self.canale if c.stiut)

	def aplica_masurari(self, masurari):
		"""masurari: {cheie: [inaltime, progresiv, cod]}. Se reface doar ce s-a schimbat. O privire peste baza unica
		(HdsIndexCanale.masuratori().toate(), cu `versiune`) aceeasi si cu aceeasi versiune ca data trecuta = nimic de
		facut; altfel se citeste o singura data, rand cu rand."""
		if masurari is None:
			masurari = {}
		self._chei_in_folosinta()
		v = getattr(masurari, 'versiune', None)
		if v is not None and self.masurari_marcaj[0] is masurari and self.masurari_marcaj[1] == v:
			return False
		marcaj = (masurari, v) if v is not None else (None, None)
		if not isinstance(masurari, dict):
			masurari = dict(masurari.items())
		schimbat = False
		vechi = self.masurari_aplicate
		chei = set(vechi) | set(masurari)
		if not chei:
			self.masurari_marcaj = marcaj
			return False
		dupa_cheie = None
		for k in chei:
			nou = masurari.get(k)
			if vechi.get(k) == nou:
				continue
			if dupa_cheie is None:
				dupa_cheie = {}
				for c in self.canale:
					if c.cheie_mas is not None:
						dupa_cheie.setdefault(c.cheie_mas, []).append(c)
			for c in dupa_cheie.get(k, ()):
				c.aplica_masurare(nou)
				self._masti(c)
				schimbat = True
		self.masurari_aplicate = dict((k, list(v)) for k, v in masurari.items())
		self.masurari_marcaj = marcaj
		if schimbat:
			self._numara()
		return schimbat

	def _chei_in_folosinta(self):
		"""Cheile acestui index, deja calculate (construieste), trec in HdsBazaCanale.cheie inaintea trecerii peste baza:
		o atribuire, pe firul enigma2. Fara tabel (index facut altfel), cheie() calculeaza ca inainte."""
		if self.chei_baza is not None:
			B = _modul_baza()
			if B is not None:
				B.tine_minte_chei(self.chei_baza)

	def la_zi(self, masurari, versiune_piste, limba_receptor=None):
		"""Indexul are deja masuratorile si pistele de acum (aceleasi priviri, aceleasi versiuni): nimic de refacut."""
		v = getattr(masurari, 'versiune', None)
		if v is None or self.masurari_marcaj != (masurari, v):
			return False
		return versiune_piste is not None and self.piste_aplicate == (versiune_piste, None, limba_receptor)

	def aplica_treptat(self, masurari, trasaturi, versiune=None, limba_receptor=None, nume_limba=None,
			pas=None):
		"""Capture on the owner thread, compute privately, publish a current generation.
		ASTEPTARE_INDEX means that the caller should resume on a later timer tick.
		Closing the iterator cancels publication; workers never read live views.
		"""
		global _GENERATIE_INDEX
		_GENERATIE_INDEX += 1
		generatie = _GENERATIE_INDEX
		while True:
			try:
				yield from self._aplica_fotografie_treptat(masurari, trasaturi, versiune, limba_receptor,
					nume_limba, pas, generatie)
				return
			except _FotografieIndexSchimbata as schimbare:
				# Coalesce updates while the cancelled worker finishes, without blocking the owner.
				while schimbare.gata is not None and not _index_gata(schimbare.gata):
					if generatie != _GENERATIE_INDEX:
						raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
					yield ASTEPTARE_INDEX
				if generatie != _GENERATIE_INDEX:
					raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
				yield ASTEPTARE_INDEX
				B = _modul_baza()
				if versiune is not None and B is not None and isinstance(trasaturi, B.Vedere):
					versiune = trasaturi.versiune

	def _aplica_fotografie_treptat(self, masurari, trasaturi, versiune, limba_receptor, nume_limba,
			pas, generatie):
		"""One attempt; ordinary version changes restart the same public iterator."""
		if generatie != _GENERATIE_INDEX:
			raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
		pas = pas or PAS_TREPTAT
		felie = _FelieCaptura(min(pas, 32))
		self._chei_in_folosinta()
		B = _modul_baza()
		masurari = {} if masurari is None else masurari
		piste_marcaj = (versiune, id(trasaturi) if versiune is None else None, limba_receptor)
		v_piste = trasaturi.versiune if B is not None and isinstance(trasaturi, B.Vedere) else None
		paze, fotografii, vederi = [], {}, []
		for vedere in (masurari, trasaturi):
			if B is not None and isinstance(vedere, B.Vedere):
				baza = vedere._b
				identitate = id(baza)
				if identitate not in fotografii:
					globala = B.baza_existenta() is baza
					for _pas in baza.pregateste_index():
						if generatie != _GENERATIE_INDEX:
							raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
						yield ASTEPTARE_INDEX
						if globala and B.baza_existenta() is not baza:
							raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
					if globala and B.baza_existenta() is not baza:
						raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
					fotografii[identitate] = baza.fotografie_index()
					paze.append((baza, baza._c, [], globala))
				for b, _c, versiuni, _g in paze:
					if b is baza:
						versiuni.append((vedere, vedere.versiune))
				vederi.append((identitate, vedere._functie))
			else:
				# Legacy dictionaries and custom readers are sampled only here.
				date = {}
				for i, c in enumerate(self.canale):
					k = c.cheie_mas
					if k and k not in date and vedere is not None:
						date[k] = _ingheata_index(vedere.get(k))
					if felie.gata():
						yield
				vederi.append((None, MappingProxyType(date)))
		# Loading a view may have initialized its version during capture.
		if versiune is not None and v_piste is not None and trasaturi.versiune != v_piste:
			piste_marcaj = (trasaturi.versiune, None, limba_receptor)
		v = getattr(masurari, 'versiune', None)
		marcaj = (masurari, v) if v is not None else (None, None)
		canale = ColoaneCanale()
		for i, c in enumerate(self.canale):
			canale.fotografie(c)
			if felie.gata():
				if generatie != _GENERATIE_INDEX:
					raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
				yield
		canale.incheie()
		if nume_limba is not None:
			nume_limba(limba_receptor or '')
		biti = _ingheata_index(self.biti)
		fotografii = tuple(fotografii.items())
		vederi = tuple(vederi)
		pozitii = tuple(self.pozitii)
		oprit, nume_gata, gata = threading.Event(), threading.Event(), threading.Event()
		pornit = [False]
		rez, nume = {}, {}

		def verifica():
			if generatie != _GENERATIE_INDEX:
				raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
			for baza, randuri, versiuni, globala in paze:
				if (baza._c is not randuri or
						baza._stare == B.OPRIT or baza._oprire or
						(globala and B.baza_existenta() is not baza)):
					raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
				if any(vedere.versiune != ve for vedere, ve in versiuni):
					raise _FotografieIndexSchimbata(gata if pornit[0] else None)

		def calculeaza():
			threading.current_thread().name = 'HdsIndexAplicare'
			# Acelasi checkpoint, inclusiv pauza dupa tasta; fara lacate detinute.
			ritm = Ritm(cu_pauze=lambda: not oprit.is_set())
			try:
				chei = B.tabel_chei(c.cheie_mas for c in canale) if B else {}
				decodate = {}
				for k, f in fotografii:
					functii = tuple(functie for identitate, functie in vederi if identitate == k)
					decodate[k] = B.desface_fotografie_index(f, set(chei.values()), functii, oprit.is_set, ritm)
				if oprit.is_set():
					return
				pozitii_vederi = {}
				date = []
				for identitate, functie in vederi:
					if identitate is None:
						date.append(dict((k, _dezgheata_index(x)) for k, x in functie.items()))
					else:
						pozitie = pozitii_vederi.get(identitate, 0)
						pozitii_vederi[identitate] = pozitie + 1
						valori = dict((k, r[pozitie]) for k, r in decodate[identitate][0].items())
						date.append(dict((k, valori.get(canonica)) for k, canonica in chei.items()))
				m, p = date
				x = object.__new__(Index)
				x.biti, x.pozitii, x.canale = _dezgheata_index(biti), pozitii, canale
				x.masurari_aplicate = {}
				x.limba_receptor = limba_receptor
				x.limbi = {'lsunet': [], 'lsub': []}
				limbi = set()
				for c in canale:
					ritm()
					if oprit.is_set():
						return
					k = c.cheie_mas
					masurare = m.get(k) if k else None
					if masurare:
						c.aplica_masurare(masurare)
						x.masurari_aplicate[k] = list(masurare)
					c.aplica_piste(p.get(k) if k else None)
					limbi.update(c.ls)
					limbi.update(c.lsd)
					limbi.update(c.lst)
				rez['limbi'] = tuple(limbi)
				while not nume_gata.wait(0.05):
					if oprit.is_set():
						return
				x.nume_limba = nume.__getitem__
				for _ in x._limbi_treptat(pas):
					ritm()
					if oprit.is_set():
						return
				for c in x.canale:
					ritm()
					if oprit.is_set():
						return
					x._masti(c)
				for numere in x._numara_treptat(pas, numai_numere=True):
					ritm()
					if oprit.is_set():
						return
				canale.incheie()
				rez['index'], rez['numere'] = x, _numere_optiuni(numere, ritm)
				rez['sarite'] = dict((k, v[1]) for k, v in decodate.items())
				decodate.clear()
				date[:] = []
			except Exception as e:
				rez['eroare'] = e
			finally:
				gata.set()

		try:
			verifica()
			_thread.start_new_thread(calculeaza, ())
			pornit[0] = True
			while not gata.is_set():
				verifica()
				if 'limbi' in rez and not nume_gata.is_set():
					functie = nume_limba or self.nume_limba
					nume.update((l, functie(l)) for l in rez['limbi'])
					nume_gata.set()
				# UI revine in bucla; numai consumatorii sincroni asteapta aici.
				_index_gata(gata)
				yield ASTEPTARE_INDEX
			verifica()
			if 'eroare' in rez:
				raise rez['eroare']
			x = rez['index']
			x.nume_limba = nume_limba or self.nume_limba
			x._pune_numere(None, pregatite=rez['numere'])
			verifica()
			for baza, _randuri, _v, _g in paze:
				baza._sarite.update(rez['sarite'][id(baza)])
			# No yield across publication: observers see the complete new state.
			self.__dict__.update((a, getattr(x, a)) for a in ('canale', 'biti', 'limbi',
				'optiuni', 'cu_optiuni', 'masurari_aplicate', 'nume_limba', 'limba_receptor', '_disc_piste'))
			self.masurari_marcaj, self.piste_aplicate = marcaj, piste_marcaj
		finally:
			oprit.set()

	def aplica_piste(self, trasaturi, versiune=None, limba_receptor=None, nume_limba=None):
		"""trasaturi: {cheie: HdsPisteCanale.trasaturi(inregistrare)} (HdsPisteCanale.Baza.trasaturi()). versiune: a
		bazei; aceeasi versiune de doua ori = nimic de facut. -> True daca s-a schimbat ceva."""
		marcaj = (versiune, id(trasaturi) if versiune is None else None, limba_receptor)
		if versiune is not None and marcaj == self.piste_aplicate:
			return False
		self._chei_in_folosinta()
		if nume_limba is not None:
			self.nume_limba = nume_limba
		self.limba_receptor = limba_receptor
		trasaturi = trasaturi or {}
		for c in self.canale:
			c.aplica_piste(trasaturi.get(c.cheie_mas) if c.cheie_mas else None)
		self._limbi()
		for c in self.canale:
			self._masti(c)
		self._numara()
		self.piste_aplicate = marcaj
		return True

	def conditii(self, selectie):
		"""Grupurile alese ale selectiei: [(indicele grupului in GRUPURI, masca optiunilor alese, fel)], SAU in grup
		(masca), SI intre grupuri. fel: None, sau (dvb, ttx) pentru limba subtitrarii cuplata cu „Subtitrari DVB” si/sau
		„Teletext” alese la „Are”: limba se cauta numai in felul ales."""
		selectie = selectie or {}
		fel_sub = set(selectie.get('are') or ())
		cuplat = bool(selectie.get('lsub')) and bool(fel_sub) and fel_sub <= set(('subdvb', 'subttx'))
		i_lsub = GRUPURI.index('lsub')
		rez = []
		for i, g in enumerate(GRUPURI):
			valori = selectie.get(g)
			if not valori:
				continue          # grup fara optiuni alese: nu filtreaza
			m = 0
			for v in valori:
				m |= self.biti[g].get(v, 0)
			fel = ('subdvb' in fel_sub, 'subttx' in fel_sub) if (i == i_lsub and cuplat) else None
			rez.append((i, m, fel))
		return rez

	@staticmethod
	def masca(c, i, fel):
		"""Masca canalului in grupul i, ca in conditii(): la limba subtitrarii cuplata, numai felul ales."""
		if fel is None:
			return c.masti[i]
		dvb, ttx = fel
		return (c.m_lsd if dvb else 0) | (c.m_lst if ttx else 0)

	def numara_fatetat_treptat(self, canale, selectie, pas=None):
		"""Numarul fiecarei optiuni cu selectia data (numaratoarea „fatetata”): optiunea X din grupul G = cate canale din
		`canale` au X si trec de TOATE celelalte grupuri alese (in G insusi optiunile se aduna cu SAU, deci bifarea lui X
		nu e oprita de ce e deja bifat in G); fara nimic ales, numerele de pe toata lista. O singura trecere: fiecare canal
		numara cate grupuri alese nu trece; 0 = intra la optiunile tuturor grupurilor, exact 1 (grupul G) = numai la
		optiunile lui G. Generator: un yield la fiecare `pas` canale; la sfarsit intoarce {grup: {valoare: n}} (cu 0
		pentru optiunile fara niciun canal)."""
		pas = pas or PAS_TREPTAT
		cond = self.conditii(selectie)
		felie = _FelieCaptura(pas)
		fel_i = dict((i, fel) for i, _m, fel in cond)
		numar = [{} for _g in GRUPURI]
		grupuri = range(len(GRUPURI))
		for k, c in enumerate(canale):
			if felie.gata():
				yield
			rata = None
			n = 0
			for i, m, fel in cond:
				if felie.gata():
					yield
				if not (self.masca(c, i, fel) & m):
					n += 1
					if n > 1:
						break
					rata = i
			if n == 0:
				for i in grupuri:
					if felie.gata():
						yield
					mk = self.masca(c, i, fel_i.get(i))
					if mk:
						d = numar[i]
						d[mk] = d.get(mk, 0) + 1
			elif n == 1:
				if felie.gata():
					yield
				mk = self.masca(c, rata, fel_i.get(rata))
				if mk:
					d = numar[rata]
					d[mk] = d.get(mk, 0) + 1
		rez = {}
		for i, g in enumerate(GRUPURI):
			biti = self.biti.get(g, {})
			valori = {}
			for v, bit in biti.items():
				n = 0
				for mk, k in numar[i].items():
					if mk & bit:
						n += k
					if felie.gata():
						yield
				valori[v] = n
				if felie.gata():
					yield
			rez[g] = valori
		i_are = GRUPURI.index('are')
		if any(fel is not None for _i, _m, fel in cond) and i_are in fel_i:
			# limba subtitrarii cuplata cu „Are”: ce ar ramane cu o optiune X din „Are” depinde de X (limba se cauta in
			# felul lui X), deci randul „Are” se numara separat, cate o trecere pe optiune (numai in acest caz rar)
			alte = [(i, m, fel) for i, m, fel in cond if i != i_are]
			for v, bit in self.biti['are'].items():
				fel_v = ((v == 'subdvb', v == 'subttx') if v in ('subdvb', 'subttx') else None)
				cond_v = [(i, m, fel_v if fel is not None else None) for i, m, fel in alte]
				n = 0
				for k, c in enumerate(canale):
					if felie.gata():
						yield
					if c.masti[i_are] & bit and all(self.masca(c, i, fel) & m for i, m, fel in cond_v):
						n += 1
				rez['are'][v] = n
		return rez

	def numara_fatetat(self, canale, selectie):
		"""numara_fatetat_treptat dintr-o bucata."""
		gen = self.numara_fatetat_treptat(canale, selectie)
		while True:
			try:
				next(gen)
			except StopIteration as gata:
				return gata.value

	def canale_pentru_text(self, text=''):
		"""Canalele care se potrivesc cu textul (numele; la posturile DAB / T2 si felul si ansamblul, ca filtreaza), in
		ordinea indexului, fara filtre: baza numerelor de langa optiuni cand se cauta un text. Fara text: tot indexul
		(lista insasi, necopiata)."""
		q = normalizeaza(text)
		if not q:
			return self.canale
		return [c for c in self.canale if q in c.cheie or (c.alte and c.se_potriveste(q))]

	def cauta_treptat(self, text='', selectie=None, pas=25):
		"""Aceeasi cautare si aceleasi numere, cu cedare temporala intre canale.

		Rangul are patru valori; cosurile stabile pastreaza exact ordinea sortarii
		fara o sortare mare pe firul interfetei. Randurile native sunt pregatite tot in felii.
		"""
		q = normalizeaza(text)
		selectie = {g: set(v) for g, v in (selectie or {}).items()}
		cond = self.conditii(selectie)
		felie = _FelieCaptura(pas)
		baza = [] if q else self.canale
		rezultate, cosuri = [], {}
		for c in self.canale:
			potrivit = not q or q in c.cheie or (c.alte and c.se_potriveste(q))
			if potrivit:
				if q:
					baza.append(c)
				if all(self.masca(c, i, fel) & m for i, m, fel in cond):
					if q:
						cosuri.setdefault((c.fara_nume, c.rang(q)), []).append(c)
					else:
						rezultate.append(c)
			if felie.gata():
				yield
		for cheie in sorted(cosuri):
			for c in cosuri[cheie]:
				rezultate.append(c)
				if felie.gata():
					yield
		fatete = None
		if q or cond:
			fatete = yield from self.numara_fatetat_treptat(baza, selectie, pas=pas)
		randuri, pozitii = [], {}
		for i, c in enumerate(rezultate):
			randuri.append((c,))
			pozitii.setdefault(c.cheie_mas or cheie_din_ref(c.ref) or c.ref, i)
			if felie.gata():
				yield
		return rezultate, fatete, randuri, pozitii

	def filtreaza(self, text='', selectie=None):
		"""-> lista de Canal. Textul se cauta in nume (fara diacritice, spatii, semne); selectie = {grup: set(valori)}."""
		q = normalizeaza(text)
		conditii = self.conditii(selectie)
		canale = self.canale
		if q:
			# numele, apoi (numai la posturile DAB / T2) felul si ansamblul: „DAB+”, „DVB-T2”, „DR Deutschland”
			canale = [c for c in canale if q in c.cheie or (c.alte and c.se_potriveste(q))]
		for i, m, fel in conditii:
			if fel is not None:
				dvb, ttx = fel
				canale = [c for c in canale if (dvb and c.m_lsd & m) or (ttx and c.m_lst & m)]
			else:
				canale = [c for c in canale if c.masti[i] & m]
		if q:
			# serviciile fara nume raman la coada si cand textul se potriveste mai bine cu ele (furnizorul, „SID”)
			canale = sorted(canale, key=lambda c: (c.fara_nume, c.rang(q)))
		elif canale is self.canale:
			canale = list(canale)
		return canale


def _nume_limba_implicit(cod):
	return (cod or '').upper()


def titlu_cautare(titlu, text, parti, maxim=None, incape=None):
	"""Titlul cautarii: „<titlu>: „<text>”, <filtrele randurilor>”. maxim: cate caractere incap in titlul de pe ecran;
	incape: in locul lui maxim, o functie (text) -> True cand textul incape in titlul de pe ecran (latimea masurata cu
	fontul titlului din skin, Screens/HdsCautareCanale.py: literele late, ca „Â”, nu mai trec de capatul lui). Bucatile
	care nu mai incap se inlocuiesc cu „… (+N)” (N = cate bucati nu se mai vad), nu se taie la mijlocul unui cuvant; o
	singura bucata prea lunga se taie la litera, cu „…”."""
	bucati = (['„%s”' % text] if text else []) + list(parti)
	if not bucati:
		return titlu
	rez = titlu + ': ' + ', '.join(bucati)
	dupa_latime = incape is not None
	if not dupa_latime:
		if maxim is None:
			return rez
		incape = lambda s: len(s) <= maxim
	if incape(rez):
		return rez
	for k in range(len(bucati) - 1, 0, -1):
		cap = titlu + ': ' + ', '.join(bucati[:k])
		coada = ' … (+%d)' % (len(bucati) - k)
		if incape(cap + coada):
			return cap + coada
	coada = ' (+%d)' % (len(bucati) - 1) if len(bucati) > 1 else ''
	prima = titlu + ': ' + bucati[0]
	if not dupa_latime:
		return prima[:max(len(titlu) + 3, maxim - len(coada) - 1)].rstrip() + '…' + coada
	# dupa latime: cel mai lung inceput care incape cu „…” (cel putin titlul si „: „”), cautat prin injumatatire
	jos, sus = len(titlu) + 3, len(prima)
	while jos < sus:
		n = (jos + sus + 1) // 2
		if incape(prima[:n].rstrip() + '…' + coada):
			jos = n
		else:
			sus = n - 1
	return prima[:jos].rstrip() + '…' + coada


# ---------------------------------------------------------------- incarcarea, cu memorie

_memorie = {'semnatura': None, 'index': None}


class _SchimbariListe:
	"""Notificari locale pentru lamedb/buchete, fara inventar de fisiere pe fiecare zap."""
	def __init__(self, director):
		self.director, self.fd, self.generatie = director, None, 0
		self._citire = None
		self._semn = None
		self._ultima = -10.0
		try:
			import ctypes
			libc = ctypes.CDLL(None, use_errno=True)
			fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
			if fd < 0:
				raise OSError('inotify_init1')
			# MODIFY, ATTRIB, CLOSE_WRITE, MOVED_FROM/TO, CREATE/DELETE, DELETE_SELF/MOVE_SELF.
			if libc.inotify_add_watch(fd, os.fsencode(director), 0xFCE) < 0:
				os.close(fd)
				raise OSError('inotify_add_watch')
			self.fd = fd
		except (ImportError, AttributeError, OSError, TypeError):
			pass

	def semn(self):
		if self.fd is not None:
			import struct
			try:
				date = os.read(self.fd, 65536)
			except BlockingIOError:
				return self.generatie
			except OSError:
				os.close(self.fd)
				self.fd = None
				self.generatie += 1
			else:
				p, schimbat = 0, False
				while p + 16 <= len(date):
					_wd, mask, _cookie, n = struct.unpack_from('=iIII', date, p)
					nume = date[p + 16:p + 16 + n].split(b'\0', 1)[0]
					p += 16 + n
					if nume in (b'lamedb', b'lamedb5') or nume.endswith((b'.tv', b'.radio')) or mask & 0xEC00:
						schimbat = True
					if mask & 0x8C00:  # director mutat/sters, watch pierdut
						os.close(self.fd)
						self.fd = None
						break
				if schimbat:
					self.generatie += 1
				if self.fd is not None:
					return self.generatie
		# Fara inotify, inventarul ramane pe lucrator. Citirea GUI nu asteapta discul.
		if self._citire is not None and self._citire.get('gata'):
			cerere, self._citire = self._citire, None
			if 'semn' in cerere and cerere['semn'] != self._semn:
				self._semn = cerere['semn']
				self.generatie += 1
		acum = time.monotonic()
		if self._citire is None and acum - self._ultima >= 1.0:
			self._ultima = acum
			cerere = self._citire = {}
			def citeste():
				try:
					cerere['semn'] = semnatura(self.director)
				finally:
					cerere['gata'] = True
			try:
				_thread.start_new_thread(citeste, ())
			except Exception:
				self._citire = None
		return self.generatie


_schimbari_liste = {}


def semnatura_liste_rapida(director=DIRECTOR):
	"""Generatia surselor listei; nicio citire a buchetelor pe firul apelant."""
	observator = _schimbari_liste.get(director)
	if observator is None:
		observator = _schimbari_liste[director] = _SchimbariListe(director)
	return observator.semn()


def semnatura(director=DIRECTOR, pozitii_feed=None):
	"""Ce trebuie sa ramana la fel ca indexul din memorie sa fie bun: lamedb si buchetele (data, marimea) si pozitiile
	fluxurilor. Cateva os.stat."""
	buchete = fisiere_buchete(director)
	cai = [os.path.join(director, 'lamedb')] + [os.path.join(director, b) for b in buchete]
	# Conturile isi pot innoi starea fara sa schimbe lista. Numai structura deja
	# publica a grupelor influenteaza indexul, nu data fisierului conturilor.
	import hashlib
	grupe = tuple(_grupe_online(director, []))
	structura = hashlib.sha256(json.dumps(grupe, ensure_ascii=True, separators=(',', ':')).encode('utf-8')).hexdigest()
	online = (os.path.join(director, 'hds_iptv', 'surse.json'), structura, len(grupe))
	return (director, _semnatura(cai) + (online,), tuple(sorted((pozitii_feed or {}).items(), key=repr)))


def _linii_index(cale, buchet=False):
	try:
		f = open(cale, 'r', encoding='utf-8', errors='surrogateescape', newline=None if buchet else '\n')
	except (IOError, OSError):
		return
	# O eroare dupa deschidere anuleaza constructia, fara a declara completa o lista citita partial.
	with f:
		ultima = ''
		for linie in f:
			ultima = linie
			linie = _text_lista_repede(linie)
			if buchet:
				yield from linie.splitlines()
			else:
				yield linie
		if not buchet and ultima.endswith('\n'):
			yield ''


def construieste(director=DIRECTOR, pozitii_feed=None, complet=True, ritm=None):
	"""Index privat construit direct pe coloane, numai din fisiere, fara apeluri enigma."""
	sem = semnatura(director, pozitii_feed)
	buchete = fisiere_buchete(director)
	grupe_online = _grupe_online(director, buchete)
	canonice = {g[0] for g in grupe_online}
	unice = ColoaneCanale()
	vazute, grupe_online_canale = {}, {}
	numar_radacina_online = 0
	tampon = object.__new__(_TamponDuplicat)

	def fabrica(*args, **kwargs):
		if (args[2] or args[1]) in vazute:
			Canal.__init__(tampon, *args, **kwargs)
			return tampon
		return unice.creeaza(*args, **kwargs)

	def surse():
		# Furnizorii se deduc numai din lamedb, inaintea adaugarii fluxurilor.
		furnizori = {}
		for c in _lamedb_randuri(_linii_index(os.path.join(director, 'lamedb')), fabrica, ritm):
			if c.furnizor and not c.fara_nume and c.cheie_mas:
				transponder = c.cheie_mas.split(':', 1)[1]
				numere = furnizori.setdefault(transponder, {})
				numere[c.furnizor] = numere.get(c.furnizor, 0) + 1
			yield c
		for c in unice:
			if c.fara_nume and not c.furnizor and c.cheie_mas:
				numere = furnizori.get(c.cheie_mas.split(':', 1)[1])
				if numere:
					c.furnizor = min(numere, key=lambda f: (-numere[f], f))
					c.cheie, c.sufixe = normalizeaza(c.text_cautat()), None
		furnizori.clear()
		for b in buchete:
			chei = [] if b in canonice else None
			for c in _buchet_randuri(lambda: _linii_index(os.path.join(director, b), buchet=True), b,
					pozitii_feed, fabrica, ritm):
				if chei is not None:
					chei.append(c.cheie_mas or c.ref)
				yield c
			if chei is not None:
				grupe_online_canale[b] = chei

	for c in _cu_ritm(surse(), ritm):
		if c.buchet == BUCHET_IPTV:
			numar_radacina_online += 1
		k = c.cheie_mas or c.ref
		pastrat = vazute.get(k)
		if pastrat is not None:
			if c.buchet and (c.buchet in canonice or c.buchet == BUCHET_IPTV or c.buchet.startswith(_PREFIX_GRUPA_IPTV)):
				pastrat.buchet = c.buchet
				if c.tip == 'iptv' and pastrat.tip == 'internet':
					pastrat.tip, pastrat.radio = c.tip, c.radio
			if not pastrat.ansamblu and c.ansamblu and pastrat.tip == c.tip:
				pastrat.ansamblu = c.ansamblu
				pastrat.alte = cuvinte_flux(pastrat.tip, c.ansamblu) if pastrat.tip in CUVINTE_FEL else ()
			continue
		vazute[k] = c
		unice.adauga(c)
	unice.incheie()
	del vazute
	index = Index(unice, complet=complet, ritm=ritm)
	index.grupe_online = grupe_online
	index.grupe_online_canale = grupe_online_canale
	index.numar_radacina_online = numar_radacina_online
	index.chei_baza = _tabel_chei(unice, ritm)
	return sem, index


def _modul_baza():
	"""Components/HdsBazaCanale, sau None daca nu se incarca (tabelul cheilor e numai o scurtatura)."""
	try:
		try:
			from Components import HdsBazaCanale as B
		except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
			import HdsBazaCanale as B
	except Exception:
		return None
	return B


def _tabel_chei(canale, ritm=None):
	"""Cheile canalelor deja calculate pentru baza unica (HdsBazaCanale.tabel_chei): pe firul care face indexul, o
	singura data, ca trecerea indexului peste baza, pe firul enigma2, sa nu le mai calculeze la fiecare cautare. Date
	noi, numai ale indexului; le pune in folosinta Index._chei_in_folosinta. None daca baza nu se incarca. ritm: Ritm,
	chemat la fiecare cheie data bazei (pauzele firului indexului)."""
	B = _modul_baza()
	if B is None:
		return None
	try:
		return B.tabel_chei(c.cheie_mas for c in _cu_ritm(canale, ritm) if c.cheie_mas)
	except Exception:
		return None


def _grupe_online(director, buchete):
	"""Structura existenta a listei receptorului, citita pe fir; niciun cont sau URL nu intra in index."""
	rez = []
	try:
		from Components import HdsIptvSurse as I
		if director == I.DIRECTOR:
			rez.extend(I.grupeLista())
	except ImportError:
		pass
	try:
		from Components import HdsLocuriLista as L
		for d in L.locuri():
			for b in buchete:
				if b != d['buchet'] and not b.startswith(d['prefix']):
					continue
				text = _citeste_text(os.path.join(director, b)) or ''
				nume = next((r[6:].strip() for r in text.splitlines() if r.startswith('#NAME ')), d['nume'])
				rez.append((b, 'loc_' + d['id'], d['nume'], nume))
	except ImportError:
		pass
	return tuple(rez)



# Indexul de pe disc contine numai obiecte proprii si valori Python, in blocuri mici.
# Construcia, filtrele si verificarile surselor se fac intr-un interpretor separat.
_DISC_FORMAT = 1
_DISC_CONTINUT = 2  # creste numai cand se schimba datele sau regulile indexului, nu temporizarea GUI
_DISC_MAX_RECORD = 4 * 1024 * 1024
_DISC_RELUARI = 3
_DISC_ATRIBUTE = frozenset(('grupe_online', 'grupe_online_canale', 'numar_radacina_online',
	'biti', 'pozitii', 'masurari_aplicate', 'limba_receptor', 'limbi', 'optiuni',
	'cu_optiuni', 'chei_baza', '_disc_piste', '_disc_bloc_max_ms'))
_DISC_OBLIGATORII = _DISC_ATRIBUTE - frozenset(('_disc_piste', '_disc_bloc_max_ms'))


class _IndexExpirat(ValueError):
	"""Cache reutilizabil numai pentru alta fotografie; nu este o eroare de cod."""


class _IndexCorupt(ValueError):
	"""Cache incomplet sau cu un contract invalid, diagnosticat la refacere."""


class _IndexAnulat(RuntimeError):
	"""Pregatirea nu mai apartine generatiei curente."""


def _amprenta_index(sem):
	import hashlib
	return hashlib.sha256(json.dumps(sem, ensure_ascii=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def _verifica_surse_index(director, pozitii, sem):
	if semnatura(director, pozitii) != sem:
		raise _IndexExpirat('sursele canalelor s-au schimbat')


def _scrie_index_disc(cale, sem, index, verifica=None, temporar=None):
	import pickle
	import struct
	import tempfile
	if temporar is None:
		fd, temporar = tempfile.mkstemp(prefix='.hds-index-', dir=os.path.dirname(cale))
	else:
		fd = os.open(temporar, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
	try:
		with os.fdopen(fd, 'wb') as f:
			def pune(record):
				date = pickle.dumps(record, protocol=4)
				if len(date) > _DISC_MAX_RECORD:
					raise ValueError('bloc de index prea mare')
				f.write(struct.pack('!I', len(date)))
				f.write(date)
			pune(('antet', _DISC_FORMAT, sem))
			for nume, valoare in index.__dict__.items():
				if nume not in _DISC_ATRIBUTE:
					continue
				if isinstance(valoare, dict):
					pune(('dict', nume))
					bucata = []
					for item in valoare.items():
						bucata.append(item)
						if len(bucata) == 64:
							pune(('valori', nume, bucata))
							bucata = []
					if bucata:
						pune(('valori', nume, bucata))
				else:
					pune(('atribut', nume, valoare))
			# Regruparea urmeaza ordinea sortata, fara un singur pickle cu tot indexul.
			bloc = ColoaneCanale()
			for c in index.canale:
				bloc.fotografie(c)
				if len(bloc) == 32:
					bloc.incheie()
					pune(('canale', bloc))
					bloc = ColoaneCanale()
			if len(bloc):
				bloc.incheie()
				pune(('canale', bloc))
			pune(('sfarsit', len(index.canale)))
			f.flush()
			os.fsync(f.fileno())
		if verifica is not None:
			verifica()
		os.replace(temporar, cale)
		if verifica is not None:
			verifica()
	finally:
		if os.path.exists(temporar):
			os.unlink(temporar)


def _citeste_index_disc(cale, sem=None, cedeaza=None):
	import io
	import pickle
	import struct
	class Cititor(pickle.Unpickler):
		def find_class(self, modul, nume):
			if modul in (__name__, 'Components.HdsIndexCanale', 'HdsIndexCanale') and nume in (
					'ColoaneCanale', '_CanalCompact', '_BlocCanale', '_TextCompact', '_ValoriCompacte'):
				return globals()[nume]
			if modul == 'builtins' and nume == 'bytearray':
				return bytearray
			if modul == 'array' and nume in ('array', '_array_reconstructor'):
				import array
				return getattr(array, nume)
			raise _IndexCorupt('tip nepermis in index: %s.%s' % (modul, nume))
	index = object.__new__(Index)
	index.canale = ColoaneCanale()
	index.nume_limba = _nume_limba_implicit
	index.masurari_marcaj, index.piste_aplicate = (None, None), None
	with open(cale, 'rb') as f:
		antet = None
		are_antet = False
		atribute = set()
		while True:
			t0_bloc = time.monotonic()
			marime = f.read(4)
			if len(marime) != 4:
				raise _IndexCorupt('index incomplet')
			n = struct.unpack('!I', marime)[0]
			if not 0 < n <= _DISC_MAX_RECORD:
				raise _IndexCorupt('bloc invalid')
			date = f.read(n)
			if len(date) != n:
				raise _IndexCorupt('bloc incomplet')
			try:
				r = Cititor(io.BytesIO(date)).load()
			except _IndexCorupt:
				raise
			except (pickle.UnpicklingError, EOFError, ValueError, TypeError, AttributeError, IndexError, OverflowError) as e:
				raise _IndexCorupt('bloc de index corupt') from e
			if not isinstance(r, tuple) or not r or not isinstance(r[0], str):
				raise _IndexCorupt('rand de index invalid')
			if not are_antet:
				if len(r) != 3 or r[0] != 'antet':
					raise _IndexCorupt('antet de index invalid')
				if r[1] != _DISC_FORMAT or (sem is not None and r[2] != sem):
					raise _IndexExpirat('index invechit')
				antet = r[2]
				are_antet = True
			elif r[0] == 'dict':
				if len(r) != 2 or not isinstance(r[1], str) or r[1] not in _DISC_ATRIBUTE or r[1] in atribute:
					raise _IndexCorupt('atribut de index invalid')
				setattr(index, r[1], {})
				atribute.add(r[1])
			elif r[0] == 'valori':
				if (len(r) != 3 or not isinstance(r[1], str) or r[1] not in atribute or
						not isinstance(getattr(index, r[1]), dict) or not isinstance(r[2], list)):
					raise _IndexCorupt('dictionar de index invalid')
				try:
					getattr(index, r[1]).update(r[2])
				except (ValueError, TypeError) as e:
					raise _IndexCorupt('valori de index invalide') from e
			elif r[0] == 'atribut':
				if len(r) != 3 or not isinstance(r[1], str) or r[1] not in _DISC_ATRIBUTE or r[1] in atribute:
					raise _IndexCorupt('atribut de index invalid')
				setattr(index, r[1], r[2])
				atribute.add(r[1])
			elif r[0] == 'canale':
				if (len(r) != 2 or not isinstance(r[1], ColoaneCanale) or
						not isinstance(r[1].randuri, list) or not 0 < len(r[1]) <= 32 or
						any(not isinstance(c, _CanalCompact) for c in r[1])):
					raise _IndexCorupt('canale de index invalide')
				index.canale.randuri.extend(r[1].randuri)
			elif r[0] == 'sfarsit':
				if (len(r) != 2 or r[1] != len(index.canale) or
						not _DISC_OBLIGATORII.issubset(atribute) or f.read(1)):
					raise _IndexCorupt('sfarsit invalid')
				return antet, index
			else:
				raise _IndexCorupt('rand invalid')
			index._disc_bloc_max_ms = max(getattr(index, '_disc_bloc_max_ms', 0), (time.monotonic() - t0_bloc) * 1000)
			if cedeaza is not None:
				cedeaza()


def _date_fotografie_index(raw, P):
	"""Aceeasi identitate a campurilor folosite, din memorie sau din baza de pe disc."""
	import hashlib
	masurari, piste = {}, {}
	digest = hashlib.sha256()
	for k, text in sorted(raw.items()):
		r = json.loads(text)
		m, p = masurare_din_rand(r), P._trasaturi_din_rand(r)
		if m is not None:
			masurari[k] = m
		if p is not None:
			piste[k] = p
		if m is not None or p is not None:
			digest.update(json.dumps((k, m, p), ensure_ascii=True, separators=(',', ':'),
				default=lambda valori: sorted(valori)).encode('utf-8'))
			digest.update(b'\n')
	return masurari, piste, digest.hexdigest()


def _incearca_index_disc(cale, sem, diagnostic=None):
	try:
		return _citeste_index_disc(cale, sem)
	except (FileNotFoundError, _IndexExpirat):
		return None
	except (_IndexCorupt, EOFError, TypeError, AttributeError, IndexError) as e:
		mesaj = 'cache %s refacut: %s: %s' % (os.path.basename(cale), type(e).__name__, str(e)[:160])
		if diagnostic is None:
			_jurnal_masuratori(mesaj)
		else:
			diagnostic.append(mesaj.replace('\n', ' ').replace('\r', ' ')[:256])
		return None
	except OSError as e:
		_jurnal_masuratori('cache %s: eroare I/O errno=%s' % (os.path.basename(cale), e.errno))
		raise


def _pregateste_index_proces(cerere, diagnostic=None):
	"""Intrare pentru interpretorul separat. Nu importa enigma si nu modifica bazele."""
	import fcntl
	from Components import HdsBazaCanale as B, HdsPisteCanale as P
	with open(cerere, encoding='utf-8') as f:
		q = json.load(f)
	import gettext
	gettext.translation('enigma2', '/usr/share/locale', languages=[q.get('locale') or 'ro_RO'], fallback=True).install()
	director, pozitii = q['director'], dict((tuple(k), v) for k, v in q['pozitii'])
	baza_cache, gata_cache = q['baza_cache'], q['gata_cache']
	with open(baza_cache + '.zavor', 'a') as zavor:
		fcntl.flock(zavor, fcntl.LOCK_EX)
		sem = semnatura(director, pozitii)
		verifica = lambda: _verifica_surse_index(director, pozitii, sem)
		sem_baza = (_DISC_CONTINUT, sem)
		# Snapshotul viu are prioritate fata de disc; niciun acces la obiectele GUI.
		if q.get('fotografie'):
			with open(q['fotografie'], encoding='utf-8') as f:
				raw = {}
				for linie in f:
					r = json.loads(linie)
					raw[r['k']] = linie
		else:
			# Instanta privata, numai citire. Nu migreaza/salveaza in procesul interfetei.
			b = B.BazaCanale(cale=os.path.join(director, 'hds_baza_canale.jsonl'))
			b._asigura()
			raw = b._c
		masurari, piste, sem_date = _date_fotografie_index(raw, P)
		# Do not retain both the JSON snapshot and the decoded channel index.
		del raw
		if not q.get('fotografie'):
			del b
		sem_gata = (sem_baza, sem_date, q['limba'], q.get('locale'))
		if _incearca_index_disc(gata_cache, sem_gata, diagnostic) is not None:
			verifica()
			return sem_gata
		baza = _incearca_index_disc(baza_cache, sem_baza, diagnostic)
		if baza is None:
			_s, index = construieste(director, pozitii, complet=True)
			if _s != sem:
				raise _IndexExpirat('sursele canalelor s-au schimbat')
			verifica()
			_scrie_index_disc(baza_cache, sem_baza, index, verifica, q.get('temporar'))
		else:
			_s, index = baza
		index.aplica_masurari(masurari)
		del masurari
		index.aplica_piste(piste, limba_receptor=q['limba'], nume_limba=P.nume_limba)
		del piste
		index._disc_piste = index.canale_cu_piste()
		verifica()
		_scrie_index_disc(gata_cache, sem_gata, index, verifica, q.get('temporar'))
		return sem_gata


def _urmareste_parinte(pid):
	# Linux ties the signal to the spawning thread, which waits for this
	# child throughout the request. Recheck after registration to close
	# the race with a GUI exit during interpreter startup.
	import sys
	if sys.platform.startswith("linux"):
		try:
			import ctypes
			import signal
			if ctypes.CDLL(None).prctl(1, signal.SIGTERM, 0, 0, 0) != 0:
				_jurnal_masuratori("PR_SET_PDEATHSIG unavailable")
		except (ImportError, OSError, AttributeError):
			_jurnal_masuratori("PR_SET_PDEATHSIG unavailable")
	if os.getppid() != pid:
		raise SystemExit(0)


def _executa_index_proces(cerere):
	"""Raspuns mic legat de cerere; un cache expirat nu produce traceback in copil."""
	parent = os.environ.get('HDS_INDEX_PARENT')
	if parent:
		_urmareste_parinte(int(parent))
	diagnostic = []
	try:
		sem = _pregateste_index_proces(cerere, diagnostic)
		rezultat = dict(stare='gata', amprenta=_amprenta_index(sem))
	except _IndexExpirat:
		rezultat = dict(stare='expirat')
	except Exception as e:
		# Granita procesului: eroarea ramane explicita, fara stive sau datele surselor.
		rezultat = dict(stare='eroare', tip=type(e).__name__, errno=getattr(e, 'errno', None))
	rezultat['diagnostic'] = diagnostic[:2]
	with open(cerere + '.rezultat', 'w', encoding='utf-8') as f:
		json.dump(rezultat, f)


def index_din_proces(director, pozitii, limba, fotografie=None, locale=None):
	"""Pe fir numai I/O si desfacere pe blocuri, cu cedare dupa fiecare bloc."""
	import subprocess
	import shutil
	import tempfile
	from Tools import HdsRam
	if HdsRam.mic():
		# A cold search can need tens of MiB before the next monitor tick.
		HdsRam.retrage(time.monotonic())
		HdsRam.trim()
	cache = os.path.join(director, '.hds-index-canale')
	generatie = _GENERATIE_INDEX
	def cedeaza():
		if generatie != _GENERATIE_INDEX:
			raise _IndexAnulat('pregatirea indexului a fost anulata')
		time.sleep(.002)
	fd, cerere = tempfile.mkstemp(prefix='.hds-index-cerere-', dir=director)
	os.close(fd)
	foto = None
	try:
		if fotografie is not None:
			fdf, foto = tempfile.mkstemp(prefix='.hds-index-date-', dir=director)
			with os.fdopen(fdf, 'w', encoding='utf-8') as f:
				for i, item in enumerate(fotografie.items()):
					f.write(item[1].rstrip('\n') + '\n')
					if i % 8 == 0:
						cedeaza()
		q = dict(director=director, pozitii=list((pozitii or {}).items()), limba=limba,
			baza_cache=cache + '.baza', gata_cache=cache + '.gata', fotografie=foto, locale=locale,
			temporar=cerere + '.scriere')
		with open(cerere, 'w', encoding='utf-8') as f:
			json.dump(q, f)
		cod = 'from Components import HdsIndexCanale as X; import sys; X._executa_index_proces(sys.argv[1])'
		env = dict(os.environ, HDS_INDEX_PARENT=str(os.getpid()))
		env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
		for incercare in range(_DISC_RELUARI):
			cedeaza()
			with tempfile.TemporaryFile() as erori:
				proces = subprocess.Popen(['nice', '-n', '19', 'ionice', '-c3', shutil.which('python3') or '/usr/bin/python3', '-c', cod, cerere],
					env=env, stdout=subprocess.DEVNULL, stderr=erori)
				try:
					termen = time.monotonic() + 1800
					while proces.poll() is None:
						# Do not wake the parent 500 times per second during a long scan.
						time.sleep(.05)
						cedeaza()
						if time.monotonic() >= termen:
							raise RuntimeError('pregatirea separata a indexului a expirat')
				finally:
					if proces.poll() is None:
						proces.kill()
					proces.wait()
				if proces.returncode:
					raise RuntimeError('pregatirea separata a indexului: proces oprit, cod=%s' % proces.returncode)
			with open(cerere + '.rezultat', encoding='utf-8') as f:
				rezultat = json.loads(f.read(2048))
			for mesaj in rezultat.get('diagnostic', ())[:2]:
				_jurnal_masuratori(mesaj)
			if rezultat.get('stare') == 'expirat':
				continue
			if rezultat.get('stare') != 'gata':
				raise RuntimeError('pregatirea separata a indexului: %s errno=%s' % (
					rezultat.get('tip', 'raspuns invalid'), rezultat.get('errno')))
			try:
				sem_gata, index = _citeste_index_disc(cache + '.gata', cedeaza=cedeaza)
				if (_amprenta_index(sem_gata) != rezultat.get('amprenta') or
						sem_gata[0][0] != _DISC_CONTINUT or sem_gata[2:] != (limba, locale)):
					raise _IndexExpirat('cache inlocuit de alta cerere')
				_verifica_surse_index(director, pozitii, sem_gata[0][1])
				cedeaza()
				index._disc_generatie = generatie
				return sem_gata[0][1], index
			except _IndexExpirat:
				continue
		raise _IndexExpirat('sursele indexului se schimba continuu; reluari epuizate')
	finally:
		for cale in (cerere, foto, cerere + '.rezultat', cerere + '.scriere'):
			if cale is not None and os.path.exists(cale):
				os.unlink(cale)


_ultima_utilizare = 0
_cache_lock = threading.Lock()


def elibereaza_inactiv(acum):
	# Drop only the cache reference. Active views own their index, and
	# an ongoing rebuild must keep its generation and disk cache.
	with _cache_lock:
		if acum - _ultima_utilizare >= 180:
			old = _memorie['index']  # Release large objects outside the lock.
			_memorie['index'] = None
			_memorie['semnatura'] = None


def din_memorie(sem=None):
	"""Return a cached index matching the optional signature."""
	global _ultima_utilizare
	with _cache_lock:
		if sem is not None and _memorie['semnatura'] != sem:
			return None
		_ultima_utilizare = time.monotonic()
		return _memorie['index']


def pune_in_memorie(sem, index):
	global _GENERATIE_INDEX, _ultima_utilizare
	with _cache_lock:
		if getattr(index, '_disc_generatie', _GENERATIE_INDEX) != _GENERATIE_INDEX:
			return False
		_GENERATIE_INDEX += 1
		if hasattr(index, '_disc_generatie'):
			index._disc_generatie = _GENERATIE_INDEX
		_ultima_utilizare = time.monotonic()
		old = _memorie['index']
		_memorie['index'] = index
		_memorie['semnatura'] = sem
	return True


def incarca(director=DIRECTOR, pozitii_feed=None, masurari=None, fortat=False, piste=None, versiune_piste=None,
		limba_receptor=None, nume_limba=None):
	"""Indexul pentru directorul de setari, pe loc. Se reface doar cand lamedb sau un buchet s-a schimbat (data,
	marimea). pozitii_feed: {('dab'|'t2', feed): pozitie} din listele HdsDab / HdsT2mi (optional).
	piste: {cheie: trasaturi} din HdsPisteCanale (Baza.trasaturi()), cu versiunea bazei (optional)."""
	sem = semnatura(director, pozitii_feed)
	index = None if fortat else din_memorie(sem)
	if index is None:
		sem, index = construieste(director, pozitii_feed)
		pune_in_memorie(sem, index)
	index.aplica_masurari(masurari)
	if piste is not None:
		index.aplica_piste(piste, versiune_piste, limba_receptor, nume_limba)
	return index


def uita():
	global _GENERATIE_INDEX
	with _cache_lock:
		_GENERATIE_INDEX += 1
		old = _memorie['index']
		_memorie['semnatura'] = None
		_memorie['index'] = None


# ---------------------------------------------------------------- masuratorile

def _jurnal_masuratori(text):
	print('[HdsIndexCanale] %s' % text)


def _completeaza_masuratoarea(vechi, nou):
	"""[inaltime, progresiv, cod] din `nou`, cu ce nu se stie in el (inaltimea 0, codul '') luat din `vechi` (sau None);
	progresivul merge cu inaltimea. Aceeasi regula la notare si la unirea memoriei peste fisier."""
	if not vechi:
		return [nou[0] or 0, nou[1] if nou[0] else -1, nou[2] or '']
	return [nou[0] or vechi[0], nou[1] if nou[0] else vechi[1], nou[2] or vechi[2]]


class Masuratori(object):
	"""Rezolutia si codecul vazute cand un canal a rulat. {cheie: [inaltime, progresiv, cod]}.
	Fisierul se scrie atomic (temporar + os.replace), doar daca s-a schimbat ceva; cine foloseste clasa hotaraste
	cand (in imagine: cel mult o data la 30 s, ca memoria flash sa nu se toceasca). Un fisier care nu s-a putut citi
	nu e scris peste (Components/HdsFisierSigur.py): eroare de citire = numai citire pana la o citire buna, JSON
	stricat = pus deoparte ca .stricat-AAAALLZZ inaintea primei scrieri, v mai mare sau peste MAX_OCTETI = numai
	citire."""
	VERSIUNE = 1
	MAXIM = 20000
	MAX_OCTETI = 4 * 1024 * 1024

	def __init__(self, cale=CALE_MASURATORI, monoton=None, ceas=None):
		self.cale = cale
		self.date = None
		self.murdar = False
		self.fisier = _S.FisierJson(cale, self.MAX_OCTETI, self.VERSIUNE, jurnal=_jurnal_masuratori, monoton=monoton,
			ceas=ceas)

	def toate(self):
		if self.date is None:
			self.date = self._citeste()
		elif self.fisier.la_timp():
			self._reciteste()
		return self.date

	def _citeste(self):
		"""-> {cheie: [inaltime, progresiv, cod]}; gol si la o citire nereusita (starea ei ramane in self.fisier)."""
		j = self.fisier.citeste()
		if j is None:
			return {}
		if not isinstance(j.get('s'), dict):
			self.fisier.stricat('"s" nu e un obiect')
			return {}
		rez = {}
		for k, v in j['s'].items():
			if isinstance(v, list) and len(v) == 3:
				rez[k] = v
		return rez

	def _reciteste(self):
		"""O citire noua; numai daca reuseste, masuratorile din memorie se unesc peste fisier, pe campuri: ce nu s-a aflat
		in memorie (inaltimea 0, codul '') ramane de pe disc."""
		disc = self._citeste()
		if self.fisier.stare == _S.CITIT:
			self.date = _S.uneste_peste(disc, self.date or {}, self.MAXIM, _completeaza_masuratoarea)

	def noteaza(self, cheie, inaltime, progresiv, cod):
		"""-> True daca s-a schimbat ceva."""
		if not cheie:
			return False
		try:
			inaltime = int(inaltime)
			progresiv = int(progresiv) if progresiv in (0, 1, True, False) else -1
		except (TypeError, ValueError):
			return False
		if inaltime <= 0 or inaltime > 4320:
			inaltime = 0
		cod = cod if cod in ETICHETA_COD or cod == 'alt' else ''
		date = self.toate()
		vechi = date.get(cheie)
		nou = _completeaza_masuratoarea(vechi, [inaltime, progresiv, cod])
		if not nou[0] and not nou[2]:
			return False
		if vechi == nou:
			return False
		if vechi is not None:
			del date[cheie]          # la sfarsit: cele vazute de curand raman cand lista se taie
		date[cheie] = nou
		while len(date) > self.MAXIM:
			del date[next(iter(date))]
		self.murdar = True
		return True

	def salveaza(self):
		if not self.murdar or self.date is None:
			return False
		if not self.fisier.poate_scrie(self._reciteste):
			return False
		director = os.path.dirname(self.cale) or '.'
		tmp = '%s.tmp%d' % (self.cale, os.getpid())
		try:
			if not os.path.isdir(director):
				os.makedirs(director)
			with open(tmp, 'wb') as f:
				f.write(json.dumps({'v': self.VERSIUNE, 's': self.date}, separators=(',', ':')).encode('utf-8'))
				f.flush()
				try:
					os.fsync(f.fileno())
				except OSError:
					pass
			os.replace(tmp, self.cale)
			self.fisier.scris()
		except (IOError, OSError):
			try:
				os.remove(tmp)
			except OSError:
				pass
			return False
		self.murdar = False
		return True


def masurare_din_rand(rec):
	"""Grupa vd a unui rand din baza unica -> [inaltime, progresiv, cod] ca in Masuratori (inaltimea necunoscuta 0),
	sau None daca nu se stie nici inaltimea, nici codecul."""
	vd = rec.get('vd') if rec else None
	if not isinstance(vd, list) or len(vd) < 7:
		return None
	inaltime = vd[1] if isinstance(vd[1], int) and not isinstance(vd[1], bool) and vd[1] > 0 else 0
	progresiv = vd[2] if vd[2] in (0, 1) and not isinstance(vd[2], bool) else -1
	cod = vd[6] if vd[6] in ETICHETA_COD or vd[6] == 'alt' else ''
	if not inaltime and not cod:
		return None
	return [inaltime, progresiv if inaltime else -1, cod]


class MasuratoriBaza(object):
	"""Adaptorul masuratorilor peste baza unica (Components/HdsBazaCanale.py, grupa vd), cu aceleasi metode ca
	Masuratori: toate() e o privire care desface randul cerut (fara toata baza in memorie), noteaza() scrie grupa vd,
	salveaza() lasa baza sa scrie la prag."""

	def __init__(self, B, b=None):
		self._B = B
		self._b = b
		self._vedere = None

	def _baza(self):
		if self._b is None:
			self._b = self._B.baza()
		return self._b

	def toate(self):
		if self._vedere is None:
			self._vedere = self._B.Vedere(self._baza(), masurare_din_rand, ('vd',), ('vd',))
		return self._vedere

	def noteaza(self, cheie, inaltime, progresiv, cod):
		"""-> True daca baza s-a schimbat."""
		if not cheie:
			return False
		try:
			inaltime = int(inaltime)
			progresiv = int(progresiv) if progresiv in (0, 1, True, False) else -1
		except (TypeError, ValueError):
			return False
		if inaltime <= 0 or inaltime > 4320:
			inaltime = 0
		cod = cod if cod in ETICHETA_COD or cod == 'alt' else ''
		if not inaltime and not cod:
			return False
		vd = [-1, inaltime or -1, progresiv if inaltime else -1, -1, -1, '', cod]
		return self._baza().actualizeaza(cheie, {'vd': vd}, 'v')

	def salveaza(self):
		return self._baza().salveaza(self._B.PRAG)


_MASURATORI = []


def masuratori():
	"""Masuratorile procesului: adaptorul peste baza unica; clasa Masuratori (fisierul de dinainte) numai daca baza
	unica nu se incarca."""
	if not _MASURATORI:
		try:
			try:
				from Components import HdsBazaCanale as B
			except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
				import HdsBazaCanale as B
			_MASURATORI.append(MasuratoriBaza(B))
		except Exception as e:
			_jurnal_masuratori('baza unica: %s; masuratorile de dinainte' % e)
			_MASURATORI.append(Masuratori())
	return _MASURATORI[0]
