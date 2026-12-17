# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPisteLimbi - pista audio si subtitrarea alese singure dupa limba, cu preferinte, iar ce alege
# omul de mana pe un canal se tine minte pe acel canal.
#
# Ce trebuie sa faca: subtitrarea sa porneasca singura in limba receptorului,
# iar daca nu exista subtitrare in limba aceea, sa nu porneasca nimic; sunetul sa porneasca in limba
# receptorului, altfel in engleza, altfel pista implicita a canalului; si un meniu cu cate 3 preferinte
# pentru sunet si pentru subtitrare, ca omul sa-si aleaga alta ordine, inclusiv „fara subtitrari
# niciodata". Ora 22:50: ce alege omul de mana pe un canal NU SE MAI SCHIMBA NICIODATA, se tine minte
# pe canal, si dupa repornire.
#
# ORDINEA, la fiecare pornire a unui canal (si la redarea unei inregistrari a acelui canal):
#   sunet:      1. alegerea de mana tinuta minte pe canal (recunoscuta dupa limba si fel, nu dupa PID,
#                  care se poate schimba); daca pista aceea nu mai exista, se trece mai departe
#               2. preferintele 1, 2, 3 (implicit: limba receptorului, engleza, pista implicita a canalului)
#               3. pista implicita a canalului: nu se schimba nimic, ramane ce a pornit nucleul
#   subtitrare: 1. alegerea de mana tinuta minte pe canal: o subtitrare anume, sau „fara subtitrare"
#               2. „Fara subtitrari niciodata" (din setari): nimic
#               3. preferintele 1, 2, 3 (din fabrica, din 0.7.5: nimic; cu „Limba receptorului” aleasa: ea, apoi nimic)
#               4. nimic
#   Alegerea de mana are intaietate si fata de „niciodata": omul a pornit-o singur pe canalul acela.
#
# CU TRADUCEREA SUBTITRARILOR PORNITA (Components/HdsTraducereSubtitrari.py),
# subtitrarea se alege la fiecare canal asa (alegeSubtitrareTradusa), dupa 1 (memoria) si 2
# („niciodata”), care raman mai tari:
#               a. o subtitrare in limba traducerii (fara traducere);
#               b. altfel, cu „Tradu automat din orice subtitrare disponibilă” = Da (din fabrica): teletextul (sau textul
#                  unui fisier) in alta limba, tradus; fara OCR;
#               c. altfel, tot cu Da: o subtitrare DVB in alta limba, citita cu OCR si tradusa, numai daca receptorul
#                  are modelul OCR al limbii ei (Components/HdsOcrSubtitrari.poateCiti) si OCR e pornit; o pista DVB fara
#                  limba stiuta nu se ia (modelul ar fi ghicit);
#               d. altfel preferintele 1, 2, 3, ca fara traducere (pe Nu, dupa a. vin direct acestea).
#   a., b. si c. pornesc o subtitrare NUMAI cand sunetul care merge nu e deja in limba traducerii (limbaSunetului:
#   limba pistei audio pornite; fara limba, ghicita dupa canal ca la subtitrari; la versiunea originala sau fara nicio
#   sursa nu se stie, si atunci a., b., c. lucreaza ca inainte). Pe un canal in limba omului nu porneste deci singura
#   nicio subtitrare pentru traducere; raman memoria, setarea niciodata si preferintele. Nici pe un canal unde omul a
#   oprit traducerea (traducerePeCanal).
#   Intre mai multe limbi la b. si c.: limbile din preferinte (in ordinea lor), apoi engleza, apoi celelalte, apoi cele
#   fara limba stiuta; la aceeasi limba, subtitrarea obisnuita inaintea celei pentru surzi. Pe acelasi canal, o
#   subtitrare DVB pusa la c. se schimba o singura data pe teletext (b.) sau pe limba traducerii (a.) cand acestea apar
#   mai tarziu in lista (paginile de teletext gasite din mers); orice alta alegere pornita ramane.
#
# ALEGEREA DE MANA GASITA MAI TARZIU (0.6.2, cu traducerea pornita sau nu): o pagina de teletext fara limba (gasita din
# mers, nu e in PMT, de pilda TXT 777 pe ZDF HD) lipseste din prima lista a canalului, deci la pornirea canalului se
# pune alta subtitrare (preferintele sau traducerea). Cand pagina tinuta minte apare in lista, subtitrarea pusa automat
# se schimba o singura data pe ea, ca dupa o repornire alegerea omului sa revina singura. O subtitrare aleasa de om
# intre timp (alta decat cea pusa automat) nu se schimba. Din 0.6.3 si dupa zap si dupa trezirea din standby: nucleul
# nu da niciun eveniment cand gaseste pagina, deci lista se reciteste cateva minute (_urmarestePaginaTarzie).
#
# DE CE „PISTA IMPLICITA A CANALULUI" INSEAMNA „NU SE SCHIMBA NIMIC": selectTrack() din nucleu
# reporneste decodorul de sunet (se aude o intrerupere) si scrie PID-ul in lamedb (in intrarea formatului pistei).
# Pista pornita de nucleu tine deja cont de config.av.defaultac3 si de ce s-a ales ultima data
# (lib/dvb/pmt.cpp r. 616-648). De aceea selectTrack se cheama numai cand pista dorita e ALTA decat
# cea care merge, iar intre mai multe piste in aceeasi limba castiga cea care merge deja.
#
# LIMBA UNEI PISTE: getTrackInfo(i).getLanguage() da codul ISO 639 din PMT („deu", „rum", „deu/eng" la
# dual mono), DAR daca EIT-ul are textul componentei, da textul acela („Deutsch", „Originalton",
# „Audiodeskription") - lib/service/servicedvb.cpp r. 1824-1836. Deci se recunosc si codurile (cu
# variantele B/T: ron/rum/ro, deu/ger/de, fra/fre/fr), si numele limbilor (in engleza, in limba lor si
# cum le scrie televiziunea germana). Legatura dintre coduri vine din Tools/ISO639.py, nu dintr-un
# tabel scris de mana aici. Pistele cu descriere audio (pentru nevazatori) nu se aleg singure.
#
# SUBTITRARI PENTRU SURZI: nucleul nu le spune deocamdata Python-ului (DVB 0x20-0x23 ramane in
# structura din pmt.h, teletextul 0x05 se pierde la citirea PMT). Functia de alegere stie de ele (un
# al 6-lea camp in tuplul din getSubtitleList, daca il va da nucleul) si le pune dupa cele obisnuite
# in aceeasi limba. Schimbarea din nucleu nu e facuta inca.
#
# CE SE TINE MINTE: /etc/enigma2/hdsatelit/piste-alese.json, scris atomic (.nou + fsync + os.replace),
# pentru totdeauna: limitele (MAX_CANALE canale, MAX_OCTETI octeti) sunt peste tot ce poate prinde o antena
# si raman numai ca paza; un fisier stricat sau prea mare se ignora (se porneste de la zero, fara sa cada
# nimic). Alaturi, piste-parti.json: partea audio (stanga/dreapta) pusa singura la o pista dual mono, sau
# semnul ca omul a schimbat-o (vezi „dual mono” mai jos). Cheia unui canal: SID, TSID,
# ONID si spatiul de nume din referinta (nu tipul serviciului, care difera intre liste); la fluxurile
# din retea, adresa (la releul T2 local adresa si SID-ul: o adresa da acolo un PLP cu mai multe programe); la inregistrari, canalul de origine din .meta, deci alegerea facuta pe canal merge
# si la inregistrarile lui.
#
# PARTEA DE SUS A FISIERULUI E CURATA (nu cere enigma): alegerea se probeaza pe PC cu liste false de
# piste (teste/test_piste_limbi.py). Tot ce atinge serviciul sta in functiile de la sfarsit, cu
# importuri tarzii; ele sunt si API-ul pentru alte ecrane.

from __future__ import absolute_import

import json
import threading
from collections import deque
from copy import deepcopy
import os
import re
import time
import unicodedata

try:
	from Tools.ISO639 import LanguageCodes
except Exception:  # fara tabel (nu se intampla pe receptor): macar limbile receptorului
	LanguageCodes = {}

# ------------------------------------------------------------------ locuri si limite
CALE_ALEGERI = "/etc/enigma2/hdsatelit/piste-alese.json"
CALE_PARTI = "/etc/enigma2/hdsatelit/piste-parti.json"
# „Pentru totdeauna” (inainte 500 de canale si 256 KB, iar
# cele vechi plecau): 20000 de canale, mai multe decat au la un loc satelitii pe care ii prinde o antena. O alegere
# tinuta minte are ~150-250 de octeti (cea mai mare, sunet si subtitrare cu texte lungi, ~240; proba o masoara),
# deci in 8 MB intra toate si limita de octeti nu taie inaintea celei de canale. Limitele raman numai ca paza
# pentru un fisier stricat sau umflat. Fisierul se citeste din nou numai cand i se schimba marimea sau ora; la
# cateva sute de canale are sub 100 KB.
MAX_CANALE = 20000
MAX_OCTETI = 8 * 1024 * 1024
MAX_TEXT = 40          # textul limbii tinut minte (codul sau numele din EIT)
MAX_CHEIE = 200        # cheia unui canal (adresa unui flux poate fi lunga)
MAX_PISTE = 32         # nu se citesc mai multe piste (un PMT normal are 1-8)

# valorile speciale din preferinte
PREF_RECEPTOR = "receptor"
PREF_CANAL = "canal"   # doar la sunet: pista implicita a canalului
PREF_NIMIC = "nimic"   # doar la subtitrari: loc nefolosit
VORBIRE = "vorbire"
OPRIT = "oprit"        # alegerea de mana tinuta minte: fara subtitrare pe canalul acesta

PREF_AUDIO_IMPLICITE = (PREF_RECEPTOR, "eng", PREF_CANAL)
PREF_SUBTITRARE_IMPLICITE = (PREF_RECEPTOR, PREF_NIMIC, PREF_NIMIC)
# setarile din fabrica (0.7.5; Eduard 13.11.2026 22:42: ca in celelalte imagini, unde nicio subtitrare nu e aleasa singura;
# darog69, forum 479 #2242, si kegnkiwi): subtitrarile NU pornesc singure. Omul le porneste o data pe canal (tasta SUBT sau
# meniul) si alegerea se tine minte; cine vrea sa porneasca singure isi alege limbile in setarile subtitrarilor.
# PREF_SUBTITRARE_IMPLICITE ramane ordinea functiilor de alegere (probele), iar cine pune „Limba receptorului” la prima
# alegere are comportarea de dinainte.
PREF_SUBTITRARE_SETARI = (PREF_NIMIC, PREF_NIMIC, PREF_NIMIC)

# motivele alegerii cu traducerea pornita (alegeSubtitrareTradusa)
MOTIV_TRADUCERE_TINTA = "traducere-tinta"          # subtitrare in limba traducerii
MOTIV_TRADUCERE_TEXT = "traducere-teletext"        # teletext (sau fisier) in alta limba, tradus
MOTIV_TRADUCERE_DVB = "traducere-dvb"              # DVB in alta limba, citita cu OCR si tradusa


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: numele limbilor se traduc la folosire."""
	return text


# limbile din meniu: limbile receptorului (Components/Language.py) plus bulgara (vecini, canale pe satelit);
# numele sunt msgid-urile din Language.py, deja traduse in po
LIMBI_MENIU = (
	("ron", N_("Romanian")), ("eng", N_("English")), ("deu", N_("German")), ("fra", N_("French")),
	("ita", N_("Italian")), ("spa", N_("Spanish")), ("por", N_("Portuguese")), ("hun", N_("Hungarian")),
	("bul", N_("Bulgarian")), ("srp", N_("Serbian")), ("hrv", N_("Croatian")), ("slv", N_("Slovenian")),
	("slk", N_("Slovakian")), ("ces", N_("Czech")), ("pol", N_("Polish")), ("rus", N_("Russian")),
	("ukr", N_("Ukrainian")), ("tur", N_("Turkish")), ("ell", N_("Greek")), ("nld", N_("Dutch")),
	("swe", N_("Swedish")), ("nor", N_("Norwegian")), ("dan", N_("Danish")), ("fin", N_("Finnish")),
	("ara", N_("Arabic")), ("cat", N_("Catalan")), ("est", N_("Estonian")), ("lit", N_("Lithuanian")),
	("lav", N_("Latvian")), ("isl", N_("Icelandic")), ("fry", N_("Frisian")),
)

# limbile de azi care nu sunt in LIMBI_MENIU, au canale pe satelitii din Europa (sau in diaspora lor) si in
# Tools/ISO639.py au un nume netradus sau vechi ("Gallegan", "Letzeburgesch", "Kirghiz", "Oriya", "Romany"): numele
# lor de acum, traduse in po (numeLimba); celelalte coduri de limbi vii raman cu numele din Tools/ISO639.py
LIMBI_ALTE = (
	("kaz", N_("Kazakh")), ("tuk", N_("Turkmen")), ("uzb", N_("Uzbek")), ("kir", N_("Kyrgyz")), ("tgk", N_("Tajik")),
	("aze", N_("Azerbaijani")), ("tat", N_("Tatar")), ("bak", N_("Bashkir")), ("che", N_("Chechen")),
	("kat", N_("Georgian")), ("hye", N_("Armenian")), ("ben", N_("Bengali")), ("urd", N_("Urdu")),
	("pan", N_("Punjabi")), ("guj", N_("Gujarati")), ("tam", N_("Tamil")), ("tel", N_("Telugu")),
	("mal", N_("Malayalam")), ("ori", N_("Odia")), ("sin", N_("Sinhala")), ("nep", N_("Nepali")), ("pus", N_("Pashto")),
	("amh", N_("Amharic")), ("tir", N_("Tigrinya")), ("som", N_("Somali")), ("swa", N_("Swahili")), ("hau", N_("Hausa")),
	("afr", N_("Afrikaans")), ("ber", N_("Berber")), ("kab", N_("Kabyle")), ("syr", N_("Syriac")),
	("glg", N_("Galician")), ("ltz", N_("Luxembourgish")), ("gla", N_("Scottish Gaelic")), ("rom", N_("Romani")),
	("yid", N_("Yiddish")), ("msa", N_("Malay")), ("tgl", N_("Tagalog")), ("mon", N_("Mongolian")), ("lat", N_("Latin")),
)
_NUME_ALTE = dict(LIMBI_ALTE)

# codurile ISO 639-2 care nu sunt limba unui canal de azi: limbile disparute, cele inventate, jargoanele si grupele de
# limbi ("... (Other)", "... languages"). Pe sateliti apar numai din greseala: subtitrari in greaca etichetate grc,
# o pagina de subtitrare teletext cu non, sunetul unor canale chinezesti cu chn, servicii de proba cu vol, ina, inc.
# Nu intra in filtrele cautarii (randurile "Limbă sunet" si "Subtitrare"); pistele canalului le arata mai departe.
# Raman limbile liturgice (latina, slavona, copta, sanscrita, pali), folosite si azi la emisiuni.
LIMBI_FARA_FILTRU = frozenset((
	# disparute sau vechi
	"akk", "ang", "ave", "chg", "dum", "egy", "elx", "enm", "frm", "fro", "gmh", "goh", "got", "grc", "hit", "kaw",
	"kho", "mga", "non", "ota", "pal", "peo", "pro", "sga", "sog", "sux", "uga",
	# inventate si jargoane
	"afh", "art", "chn", "ile", "ina", "vol",
	# grupele de limbi
	"afa", "alg", "apa", "ath", "aus", "bai", "bat", "bnt", "cai", "cau", "cel", "cmc", "cpe", "cpf", "cpp", "crp", "cus",
	"dra", "fiu", "gem", "inc", "ine", "ira", "iro", "khi", "map", "mkh", "mno", "mun", "myn", "nai", "nic", "nub", "oto",
	"paa", "phi", "pra", "roa", "sai", "sal", "sem", "sio", "sit", "sla", "smi", "ssa", "tai", "tut", "wak", "ypk",
))


def limbaInFiltre(cod):
	"""Codul canonic intra in filtrele cautarii dupa limba? Nu pentru LIMBI_FARA_FILTRU si nici pentru codurile care nu
	inseamna o limba (_FARA_LIMBA: nedeterminat, mai multe, fara vorbire)."""
	return bool(cod) and cod not in LIMBI_FARA_FILTRU and cod not in _FARA_LIMBA

# ------------------------------------------------------------------ tabelul limbilor

# codurile ISO 639-2/B (bibliografice); forma canonica e codul /T, cum il foloseste si ISO 639-3
_COD_B = frozenset(("alb", "arm", "baq", "bur", "chi", "cze", "dut", "fre", "geo", "ger", "gre", "ice",
	"mac", "mao", "may", "per", "rum", "scc", "scr", "slo", "tib", "wel"))
# coduri vechi sau variante care inseamna aceeasi limba pentru om
_ALIAS = {"mol": "ron", "mo": "ron", "nob": "nor", "nno": "nor", "nb": "nor", "nn": "nor",
	"iw": "heb", "ji": "yid", "in": "ind"}
# fara limba: nedeterminat, mai multe, fara vorbire, „original" (qaa-qtz sunt coduri locale, de obicei
# „versiunea originala" sau „descriere audio", fara o limba anume)
_FARA_LIMBA = frozenset(("", "und", "unk", "mis", "mul", "zxx", "xxx", "---", "orig", "original",
	"originalton", "ov", "vo", "vos", "omu", "nar"))
_LOCAL = re.compile(r"^q[a-t][a-z]$")

# numele limbilor cum apar in EIT sau in fisiere: in limba lor, in romana, in germana (ARD/ZDF/ORF),
# in franceza si italiana; fara diacritice, cu litere mici
_NUME_LOCALE = {
	"ron": ("romana", "romaneste", "rumanisch", "roumain", "rumeno", "rumano", "roman", "moldoveneasca"),
	"eng": ("english", "engleza", "englisch", "anglais", "inglese", "ingles", "angol", "angielski", "anglicky"),
	"deu": ("deutsch", "germana", "allemand", "tedesco", "aleman", "nemet", "niemiecki", "nemecky"),
	"fra": ("francais", "franceza", "franzosisch", "francese", "frances", "francia", "francuski"),
	"ita": ("italiano", "italiana", "italienisch", "italien", "olasz", "wloski"),
	"spa": ("espanol", "spaniola", "spanisch", "espagnol", "spagnolo", "castellano", "spanyol"),
	"por": ("portugues", "portugheza", "portugiesisch", "portugais", "portoghese"),
	"hun": ("magyar", "maghiara", "ungarisch", "hongrois", "ungherese"),
	"bul": ("bulgarski", "bulgara", "bulgarisch", "bulgare", "български"),
	"srp": ("srpski", "sarba", "serbisch", "serbe", "српски"),
	"hrv": ("hrvatski", "croata", "kroatisch", "croate"),
	"slv": ("slovenscina", "slovena", "slowenisch", "slovene"),
	"slk": ("slovencina", "slovaca", "slowakisch", "slovaque"),
	"ces": ("cestina", "ceha", "tschechisch", "tcheque"),
	"pol": ("polski", "poloneza", "polnisch", "polonais"),
	"rus": ("russkij", "rusa", "russisch", "russe", "russo", "ruso", "русский"),
	"ukr": ("ukrainska", "ucraineana", "ukrainisch", "ukrainien", "українська"),
	"tur": ("turkce", "turca", "turkisch", "turc", "turco"),
	"ell": ("ellinika", "greaca", "griechisch", "grec", "greco", "greek", "ελληνικα"),
	"nld": ("nederlands", "olandeza", "niederlandisch", "hollandisch", "neerlandais", "flamand", "vlaams"),
	"swe": ("svenska", "suedeza", "schwedisch", "suedois"),
	"nor": ("norsk", "norvegiana", "norwegisch", "norvegien"),
	"dan": ("dansk", "daneza", "danisch", "danois"),
	"fin": ("suomi", "finlandeza", "finnisch", "finnois"),
	"ara": ("arabisch", "araba", "arabe", "العربية"),
	"cat": ("catala", "catalana", "katalanisch"),
	"est": ("eesti", "estona", "estnisch"),
	"lit": ("lietuviu", "lituaniana", "litauisch"),
	"lav": ("latviesu", "letona", "lettisch"),
	"isl": ("islenska", "islandeza", "islandisch"),
	"fry": ("frysk", "frizona", "friesisch"),
}

# descrierea audio pentru nevazatori: se recunoaste dupa text (EIT) sau dupa cuvant
_DESCRIERE_AUDIO = ("audiodeskription", "audio description", "audiodescription", "audio-description",
	"audiodescriere", "descriere audio", "audiodescripcion", "audiodescrizione", "horfilm", "hoerfilm",
	"audio desc")
_DESCRIERE_CUVINTE = frozenset(("ad", "qad", "blind", "blinde"))
# "ohne Audiodeskription", "without audio description": pista spune ca NU e descriere audio
_FARA_DESCRIERE = re.compile(r"\b(?:ohne|without|sans|fara|no|non|senza|sin|bez)\s+(?:%s)" % "|".join(
	re.escape(s) for s in _DESCRIERE_AUDIO))


def _faraDiacritice(text):
	"""Litere mici, fara semne diacritice (ș, ț, ä, é devin s, t, a, e); chirilicul si greaca raman."""
	if text.isascii():
		return text.lower().strip()
	t = unicodedata.normalize("NFKD", text)
	t = u"".join(c for c in t if not unicodedata.combining(c))
	return t.lower().strip()


def _text(valoare):
	"""Orice valoare venita din nucleu (str, bytes, None) -> text."""
	if valoare is None:
		return u""
	if isinstance(valoare, bytes):
		try:
			return valoare.decode("utf-8")
		except UnicodeDecodeError:
			return valoare.decode("latin-1")
	return u"%s" % (valoare,)


def _construiesteTabele():
	coduri = {}
	nume = {}
	grupuri = {}
	for cod, valoare in LanguageCodes.items():
		try:
			englez = valoare[0]
		except Exception:
			continue
		grupuri.setdefault(englez, []).append(cod.lower())
	for englez, lista in grupuri.items():
		trei = sorted(c for c in lista if len(c) == 3 and c not in _COD_B)
		canonic = trei[0] if trei else sorted(lista, key=lambda c: (-len(c), c))[0]
		for cod in lista:
			coduri[cod] = canonic
		cheie = _faraDiacritice(englez)
		nume.setdefault(cheie, canonic)
		scurt = cheie.split(",")[0].split("(")[0].strip()   # „greek, modern (1453-)" -> „greek"
		if scurt:
			nume.setdefault(scurt, canonic)
	for vechi, nou in _ALIAS.items():
		coduri[vechi] = coduri.get(nou, nou)
	for canonic, lista in _NUME_LOCALE.items():
		coduri.setdefault(canonic, canonic)
		for n in lista:
			nume[_faraDiacritice(n)] = canonic
	# „norwegian bokmal/nynorsk" din tabel au alt tuplu: pentru om sunt norvegiana
	for n in ("norwegian bokmal", "norwegian nynorsk", "norwegian"):
		nume[n] = "nor"
	# printre cuvintele unui text lung („Deutsch Mehrkanal") se cauta numai limbile din meniu, in engleza
	# si in forma locala: tabelul ISO are si nume scurte care sunt si cuvinte obisnuite („Ga", „Tiv")
	cuvinte = {}
	for canonic, englez in LIMBI_MENIU:
		cuvinte[_faraDiacritice(englez)] = canonic
	for canonic, lista in _NUME_LOCALE.items():
		for n in lista:
			cuvinte[_faraDiacritice(n)] = canonic
	return coduri, nume, cuvinte


_CODURI, _NUME, _NUME_CUVANT = _construiesteTabele()
_CUVANT = re.compile(r"\w+", re.UNICODE)
_DESPARTIRE = re.compile(r"[/,;+&|]")


def _cod(parte):
	"""O bucata de text care e chiar un cod (2-3 litere) -> codul canonic, sau None."""
	if parte in _FARA_LIMBA or _LOCAL.match(parte):
		return None
	if 2 <= len(parte) <= 3 and parte.isalpha():
		return _CODURI.get(parte)
	return None


def limbiDinText(text):
	"""Textul limbii unei piste („rum", „deu/eng", „Deutsch", „Română", „und", „Originalton")
	-> lista codurilor canonice ISO 639-2/T, fara repetari, in ordinea din text. [] = limba nu se stie."""
	t = _faraDiacritice(_text(text))
	if not t:
		return []
	rezultat = []
	for parte in _DESPARTIRE.split(t):
		parte = parte.strip()
		if not parte or parte in _FARA_LIMBA:
			continue
		c = _cod(parte)
		if c is None:
			c = _NUME.get(parte)
		if c is not None:
			if c not in rezultat:
				rezultat.append(c)
			continue
		# „Deutsch Mehrkanal", „Original English": se cauta numele printre cuvinte (nu si codurile:
		# „ton" din „Originalton" ar fi tongana)
		for cuvant in _CUVANT.findall(parte):
			c = _NUME_CUVANT.get(cuvant)
			if c is not None and c not in rezultat:
				rezultat.append(c)
	return rezultat


def limbaCanonica(text):
	"""Un cod sau nume de limba -> codul canonic (ron, deu, fra, ...), sau None."""
	l = limbiDinText(text)
	return l[0] if l else None


def esteDescriereAudio(text):
	t = _FARA_DESCRIERE.sub(u" ", _faraDiacritice(_text(text)))
	if not t.strip():
		return False
	for semn in _DESCRIERE_AUDIO:
		if semn in t:
			return True
	return any(c in _DESCRIERE_CUVINTE for c in _CUVANT.findall(t))


def _scurt(text):
	return _text(text).strip()[:MAX_TEXT]


# ------------------------------------------------------------------ pistele, in forma comuna

def pistaAudio(index, limba, descriere=u"", pid=None):
	"""O pista audio in forma pe care o intelege alegerea:
	{"index", "pid", "fel" (codecul: MPEG, AC3, AAC, ...), "text" (limba asa cum vine), "limbi" (coduri
	canonice), "descriere" (True = descriere audio pentru nevazatori)}."""
	try:
		pid = int(pid) if pid is not None else None
	except (TypeError, ValueError):
		pid = None
	return {
		"index": int(index),
		"pid": pid,
		"fel": _text(descriere).strip().upper()[:16],
		"text": _scurt(limba),
		"limbi": limbiDinText(limba)[:4],
		"descriere": esteDescriereAudio(limba),
	}


FEL_SUBTITRARE = {0: "dvb", 1: "ttx", 2: "fisier"}
_ORDINE_FEL = {"dvb": 0, "fisier": 1, "ttx": 2}


def subtitrareDinTuplu(tuplu, index=0, doar_tuplu=False):
	"""Un tuplu din getSubtitleList() -> forma comuna, sau None daca tuplul nu e bun.
	DVB: (0, pid, pagina compozitie, pagina auxiliara, limba); teletext: (1, pid, pagina, magazin, limba);
	fisier: (2, index, fel, 0, limba). Un al 6-lea camp adevarat = pentru surzi (daca il da nucleul).
	doar_tuplu pastreaza validarea, fara construirea campurilor de afisare."""
	if not isinstance(tuplu, (list, tuple)) or len(tuplu) < 4:
		return None
	try:
		tip, pid, a, b = int(tuplu[0]), int(tuplu[1]), int(tuplu[2]), int(tuplu[3])
	except (TypeError, ValueError):
		return None
	if doar_tuplu:
		return {"tuplu": tuple(tuplu)}
	limba = tuplu[4] if len(tuplu) > 4 else u""
	pagina = ("%x%02x" % ((b & 7) or 8, a & 0xFF)) if tip == 1 else None
	return {
		"index": int(index),
		"fel": FEL_SUBTITRARE.get(tip, "alt"),
		"pid": pid,
		"pagina": pagina,
		"text": _scurt(limba),
		"limbi": limbiDinText(limba)[:4],
		"surzi": bool(len(tuplu) > 5 and tuplu[5]),
		"tuplu": tuple(tuplu),
	}


def aceeasiSubtitrare(a, b):
	"""Doua tupluri de subtitrare arata aceeasi subtitrare? (primele 4 campuri; getCachedSubtitle da 4,
	getSubtitleList 5 sau mai multe)"""
	try:
		return bool(a) and bool(b) and len(a) >= 4 and len(b) >= 4 and tuple(a[:4]) == tuple(b[:4])
	except TypeError:
		return False


# ------------------------------------------------------------------ alegerea (curata)

def _limbaPreferinta(pref, limbaReceptor):
	if pref == PREF_RECEPTOR:
		return limbaCanonica(limbaReceptor)
	if pref in (None, u"", PREF_CANAL, PREF_NIMIC):
		return None
	return limbaCanonica(pref)


def _acelasiSet(a, b):
	return set(a or ()) == set(b or ())


def potrivesteAudio(piste, memorat):
	"""Pista tinuta minte, regasita printre pistele de acum dupa limba si fel; None daca nu mai exista."""
	if not isinstance(memorat, dict) or not piste:
		return None
	limbi = memorat.get("limbi") or []
	fel = memorat.get("fel") or u""
	pid = memorat.get("pid")
	desc = bool(memorat.get("descriere"))
	text = _faraDiacritice(_text(memorat.get("text")))
	if limbi:
		acelasi = [p for p in piste if p["limbi"] and _acelasiSet(p["limbi"], limbi) and p["descriere"] == desc]
		trepte = (
			[p for p in acelasi if p["fel"] == fel and p["pid"] == pid],
			[p for p in acelasi if p["fel"] == fel],
			acelasi,
		)
	else:
		fara = [p for p in piste if not p["limbi"]]
		trepte = (
			[p for p in fara if text and _faraDiacritice(p["text"]) == text and p["fel"] == fel and p["pid"] == pid],
			[p for p in fara if text and _faraDiacritice(p["text"]) == text and p["fel"] == fel],
			[p for p in fara if p["fel"] == fel and pid is not None and p["pid"] == pid],
			[p for p in fara if text and _faraDiacritice(p["text"]) == text],
		)
	for treapta in trepte:
		if treapta:
			return treapta[0]
	return None


def potrivesteSubtitrare(subtitrari, memorat):
	"""Subtitrarea tinuta minte, regasita dupa limba si fel (si pagina/PID cand sunt mai multe)."""
	if not isinstance(memorat, dict) or not subtitrari:
		return None
	limbi = memorat.get("limbi") or []
	fel = memorat.get("fel")
	pid = memorat.get("pid")
	pagina = memorat.get("pagina")
	surzi = bool(memorat.get("surzi"))

	def acelasiLoc(s):
		return (s["pagina"] == pagina) if s["fel"] == "ttx" else (s["pid"] == pid)

	if limbi:
		acelasi = [s for s in subtitrari if s["limbi"] and _acelasiSet(s["limbi"], limbi)]
		trepte = (
			[s for s in acelasi if s["fel"] == fel and s["surzi"] == surzi and acelasiLoc(s)],
			[s for s in acelasi if s["fel"] == fel and s["surzi"] == surzi],
			[s for s in acelasi if s["fel"] == fel],
			[s for s in acelasi if s["surzi"] == surzi],
			acelasi,
		)
	else:
		# fara limba (pagini de teletext gasite din mers): numai acelasi fel si aceeasi pagina/PID
		trepte = ([s for s in subtitrari if not s["limbi"] and s["fel"] == fel and acelasiLoc(s)],)
	for treapta in trepte:
		if treapta:
			return treapta[0]
	return None


def _celMaiBunAudio(candidati, limba, curenta, preferaAC3):
	def cheie(p):
		return (
			0 if p["limbi"] and p["limbi"][0] == limba else 1,   # „eng" inaintea lui „deu/eng"
			0 if p["index"] == curenta else 1,                   # cea care merge deja: fara intrerupere
			1 if (preferaAC3 and p["fel"] == "MPEG") else 0,     # config.av.defaultac3
			p["index"],
		)
	return sorted(candidati, key=cheie)[0]


def alegePistaAudio(piste, preferinte=PREF_AUDIO_IMPLICITE, limbaReceptor="ro", curenta=None,
		memorat=None, preferaAC3=False):
	"""-> (indexul pistei de pornit, motiv). Indexul None = ramane pista pornita de nucleu (pista
	implicita a canalului). Motive: memorat, preferinta-1/2/3, canal, fara-piste."""
	if not piste:
		return (None, "fara-piste")
	if memorat:
		p = potrivesteAudio(piste, memorat)
		if p is not None:
			return (p["index"], "memorat")
	for nr, pref in enumerate(tuple(preferinte or ())[:3]):
		if pref == PREF_CANAL:
			return (None, "canal")
		limba = _limbaPreferinta(pref, limbaReceptor)
		if not limba:
			continue
		candidati = [p for p in piste if limba in p["limbi"] and not p["descriere"]]
		if candidati:
			return (_celMaiBunAudio(candidati, limba, curenta, preferaAC3)["index"], "preferinta-%d" % (nr + 1))
	return (None, "canal")


# ------------------------------------------------------------------ dual mono: partea audio (curata)
# O pista cu doua limbi pe un singur flux audio („deu/eng”, dual mono) aleasa dupa
# limba se auzea cu amandoua limbile. lib/dvb/pmt.cpp lipeste cu „/” limbile din descriptorul ISO 639 al fluxului,
# in ordinea lor: prima e pe canalul stang, a doua pe cel drept (EN 300 468, dual mono). Partea se pune prin
# iAudioChannelSelection (0 stanga, 1 stereo, 2 dreapta), ca in ecranul sunetului.
#
# Nucleul tine minte partea pe canal, in lamedb (cACHANNEL, lib/service/servicedvb.cpp selectChannel), si o pune la
# loc la fiecare pornire a canalului (updateDecoder), si dupa repornire. De aceea ce pune alegerea automata se tine
# minte si aici, in piste-parti.json, nu numai cat merge enigma2: cand canalul trece pe o pista obisnuita, partea
# pusa de noi se scoate (stereo), altfel pista obisnuita s-ar auzi numai pe o parte. Partea schimbata de om (din
# ecranul sunetului, din bara a doua, din web) nu se mai atinge pe canalul acela (PARTE_DE_MANA), pana la „Uită”;
# dupa „Uită” (PARTE_UITATA) alegerea automata o ia de la capat, de la partea care merge.
CANAL_STANGA, CANAL_STEREO, CANAL_DREAPTA = 0, 1, 2
PARTE_DE_MANA = -1
PARTE_UITATA = -2
_PARTI_TINUTE = (CANAL_STANGA, CANAL_DREAPTA, PARTE_DE_MANA, PARTE_UITATA)
_NUME_PARTE = {CANAL_STANGA: "stanga", CANAL_STEREO: "stereo", CANAL_DREAPTA: "dreapta"}


def _partiDualMono(text):
	"""„deu/eng” -> ["deu", "eng"] (codul canonic sau None pe fiecare parte); None daca pista nu e dual mono."""
	parti = [p.strip() for p in _text(text).split(u"/")]
	if len(parti) != 2 or not all(parti):
		return None
	return [limbaCanonica(p) for p in parti]


def canalDualMono(pista, limba):
	"""Pista dual mono si limba dorita -> CANAL_STANGA sau CANAL_DREAPTA; None pentru orice alta pista, pentru
	descrierea audio si cand limba e pe amandoua partile sau pe niciuna."""
	if not pista or not limba or pista.get("descriere"):
		return None
	parti = _partiDualMono(pista.get("text"))
	if not parti or parti[0] == parti[1]:
		return None
	if parti[0] == limba:
		return CANAL_STANGA
	if parti[1] == limba:
		return CANAL_DREAPTA
	return None


def canalPentruAlegere(piste, index, motiv, preferinte=PREF_AUDIO_IMPLICITE, limbaReceptor="ro", curenta=None):
	"""Dupa alegerea pistei (alegePistaAudio): partea audio dorita. CANAL_STANGA sau CANAL_DREAPTA la o pista dual
	mono aleasa dupa limba; CANAL_STEREO la o pista obisnuita si la dual mono fara limba potrivita (se scoate numai o
	parte pusa tot de alegerea automata, vezi decideParte); None = nu se atinge (dual mono aleasa de mana: partea o
	alege omul in ecranul sunetului)."""
	if motiv == "fara-piste" or not piste:
		return None
	i = index if index is not None else curenta
	pista = None
	for p in piste:
		if p["index"] == i:
			pista = p
			break
	if pista is None:
		return None
	if _partiDualMono(pista.get("text")) is None:
		return CANAL_STEREO
	if motiv == "memorat":
		return None
	limba = None
	if motiv and motiv.startswith("preferinta-"):
		try:
			limba = _limbaPreferinta(tuple(preferinte or ())[int(motiv.split("-")[1]) - 1], limbaReceptor)
		except (ValueError, IndexError):
			limba = None
	parte = canalDualMono(pista, limba)
	return CANAL_STEREO if parte is None else parte


def decideParte(dorit, acum, pus, pusInSesiune=False):
	"""Partea audio de pus acum si ce se tine minte pe canal (curata).
	dorit: din canalPentruAlegere; acum: partea care merge (None = serviciul nu are); pus: ce tine minte canalul
	(CANAL_STANGA/CANAL_DREAPTA = pusa de alegerea automata, PARTE_DE_MANA, PARTE_UITATA sau None); pusInSesiune:
	alegerea automata a pus-o de cand merge enigma2 (atunci nucleul n-a avut cum sa o piarda).
	-> (partea de pus acum sau None, ce se tine minte de acum: o parte, PARTE_DE_MANA, PARTE_UITATA sau None)"""
	if dorit is None or acum is None or pus == PARTE_DE_MANA:
		return (None, pus)
	laterala = dorit in (CANAL_STANGA, CANAL_DREAPTA)
	if pus == PARTE_UITATA:
		return (dorit if acum != dorit else None, dorit if laterala else None)
	if pus in (CANAL_STANGA, CANAL_DREAPTA) and acum != pus:
		if acum != CANAL_STEREO or pusInSesiune:
			return (None, PARTE_DE_MANA)          # schimbata de om dupa ce a pus-o alegerea automata
		pus = None                                 # nucleul a pierdut-o (oprit fara salvarea lamedb): de la capat
	if pus is None:
		if laterala and acum == CANAL_STEREO:
			return (dorit, dorit)
		return (None, None)                        # stereo, sau o parte pusa de altcineva: nu se atinge
	if dorit != pus:                               # partea noastra merge inca: alta parte, sau stereo
		return (dorit, dorit if laterala else None)
	return (None, pus)


def alegeSubtitrare(subtitrari, preferinte=PREF_SUBTITRARE_IMPLICITE, limbaReceptor="ro", niciodata=False,
		memorat=None):
	"""-> (subtitrarea de pornit in forma comuna, sau None pentru nicio subtitrare; motiv).
	Motive: memorat, memorat-oprit, niciodata, preferinta-1/2/3, fara-potrivire."""
	if memorat == VORBIRE:
		return (None, "vorbire")
	if memorat == OPRIT:
		return (None, "memorat-oprit")
	if memorat and subtitrari:
		s = potrivesteSubtitrare(subtitrari, memorat)
		if s is not None:
			return (s, "memorat")
	if niciodata:
		return (None, "niciodata")
	for nr, pref in enumerate(tuple(preferinte or ())[:3]):
		limba = _limbaPreferinta(pref, limbaReceptor)
		if not limba:
			continue
		candidati = [s for s in (subtitrari or ()) if limba in s["limbi"]]
		if candidati:
			ales = sorted(candidati, key=lambda s: (
				1 if s["surzi"] else 0,                           # cele obisnuite inaintea celor pentru surzi
				0 if s["limbi"][0] == limba else 1,
				_ORDINE_FEL.get(s["fel"], 9),                    # DVB, apoi fisier, apoi teletext
				s["index"],
			))[0]
			return (ales, "preferinta-%d" % (nr + 1))
	return (None, "fara-potrivire")


def _ordineLimbiTraducere(preferinte, limbaReceptor, tinta):
	"""Limbile din care se traduce cel mai bine, in ordine: cele din preferintele subtitrarii (fara limba traducerii),
	apoi engleza."""
	ordine = []
	for pref in tuple(preferinte or ())[:3]:
		limba = _limbaPreferinta(pref, limbaReceptor)
		if limba and limba != tinta and limba not in ordine:
			ordine.append(limba)
	if "eng" != tinta and "eng" not in ordine:
		ordine.append("eng")
	return ordine


def _cheieTraducere(s, ordine):
	"""Ordinea candidatilor din alta limba: limba (din `ordine`, apoi celelalte stiute, apoi fara limba), subtitrarea
	obisnuita inaintea celei pentru surzi, apoi ordinea din lista."""
	limba = s["limbi"][0] if s["limbi"] else None
	if limba is None:
		loc = len(ordine) + 1
	elif limba in ordine:
		loc = ordine.index(limba)
	else:
		loc = len(ordine)
	return (loc, 1 if s["surzi"] else 0, s["index"])


def alegeSubtitrareTradusa(subtitrari, tinta, preferinte=PREF_SUBTITRARE_IMPLICITE, limbaReceptor="ro",
		niciodata=False, memorat=None, traduOrice=True, poateCiti=None, limbaSunet=None):
	"""Alegerea cu traducerea subtitrarilor pornita (vezi „CU TRADUCEREA” sus). tinta = limba traducerii (orice cod sau
	nume); poateCiti(limba) -> True daca o pista DVB in limba aceea se poate citi cu OCR acum (None = niciuna).
	limbaSunet = limba sunetului care merge (cod sau nume; o functie fara argumente care o da, chemata numai cand
	trebuie; None = nu se stie): cand e chiar limba traducerii, a., b. si c. nu pornesc nimic (omul aude deja limba
	lui), raman preferintele (d.), ca fara traducere.
	-> (subtitrarea in forma comuna sau None; motiv). Motive: memorat, memorat-oprit, niciodata, traducere-tinta,
	traducere-teletext, traducere-dvb, apoi cele din alegeSubtitrare (preferinta-1/2/3, fara-potrivire)."""
	if memorat == VORBIRE:
		return (None, "vorbire")
	if memorat == OPRIT:
		return (None, "memorat-oprit")
	if memorat and subtitrari:
		s = potrivesteSubtitrare(subtitrari, memorat)
		if s is not None:
			return (s, "memorat")
	if niciodata:
		return (None, "niciodata")
	lista = list(subtitrari or ())
	t = limbaCanonica(tinta) if tinta else None
	sunet = []

	def sunetInTinta():
		"""sunetul care merge e deja in limba traducerii (aflat o singura data, numai cand e un candidat)"""
		if not sunet:
			try:
				v = limbaSunet() if callable(limbaSunet) else limbaSunet
			except Exception:
				v = None
			sunet.append(limbaCanonica(v) if v else None)
		return sunet[0] is not None and sunet[0] == t
	if t:
		candidati = [s for s in lista if t in s["limbi"]]
		if candidati and not sunetInTinta():
			ales = sorted(candidati, key=lambda s: (
				1 if s["surzi"] else 0,
				0 if s["limbi"][0] == t else 1,
				_ORDINE_FEL.get(s["fel"], 9),
				s["index"],
			))[0]
			return (ales, MOTIV_TRADUCERE_TINTA)
	if traduOrice and t:
		ordine = _ordineLimbiTraducere(preferinte, limbaReceptor, t)
		text = [s for s in lista if s["fel"] in ("ttx", "fisier")]
		if text and not sunetInTinta():
			return (min(text, key=lambda s: _cheieTraducere(s, ordine)), MOTIV_TRADUCERE_TEXT)
		dvb = []
		for s in lista:
			if s["fel"] != "dvb" or not s["limbi"] or poateCiti is None:
				continue
			try:
				if poateCiti(s["limbi"][0]):
					dvb.append(s)
			except Exception:
				pass
		if dvb and not sunetInTinta():
			return (min(dvb, key=lambda s: _cheieTraducere(s, ordine)), MOTIV_TRADUCERE_DVB)
	return alegeSubtitrare(lista, preferinte, limbaReceptor, False, None)


# ------------------------------------------------------------------ cheia unui canal (curata)

# Releele locale care dau MAI MULTE programe pe aceeasi adresa: DVB-T2 din satelit (Hds/DabT2, releul de pe 8889 serveste un
# PLP intreg pe /t2/<feed>/<plp>, programul il alege SID-ul din referinta). Cheia lor are si SID-ul: fara el, o pista aleasa
# de mana pe un program se tinea minte pe tot PLP-ul si se punea singura pe toate programele lui (AS546, 06.12.2026: 4
# programe UHD au sarit pe pista 2 cu motivul „memorat”). Celelalte adrese au deja programul in ele (DAB: /dab/<feed>/<SID>,
# 8001 si Stream Relay: referinta intreaga) sau sunt un singur canal (IPTV), deci cheia lor ramane cum era.
_ADRESA_MAI_MULTE_PROGRAME = re.compile(r"^http(?::|%3a)//(?:127\.0\.0\.1|localhost|\[::1\])(?::|%3a)[0-9]+/t2/", re.I)


def cheieDinReferinta(text):
	"""Textul unei referinte de serviciu -> cheia canalului in fisierul alegerilor, sau None.
	DVB: „sid:tsid:onid:spatiu" in hexazecimal (fara tipul serviciului, care difera intre liste);
	flux din retea: „url:" + adresa (la releul T2 local plus „#sid:<SID>”, vezi _ADRESA_MAI_MULTE_PROGRAME);
	fisier (inregistrare, film): None - cheia o da canalul de origine."""
	t = _text(text).strip()
	if not t:
		return None
	campuri = t.split(":")
	if len(campuri) < 10:
		return None
	cale = campuri[10] if len(campuri) > 10 else u""
	if cale:
		if cale.startswith("/"):
			return None
		cheie = u"url:" + cale
		if _ADRESA_MAI_MULTE_PROGRAME.match(cale):
			try:
				sid = int(campuri[3] or "0", 16)
			except ValueError:
				sid = 0
			if sid:
				sufix = u"#sid:%x" % sid
				return cheie[:MAX_CHEIE - len(sufix)] + sufix
		return cheie[:MAX_CHEIE]
	try:
		sid, tsid, onid, spatiu = [int(x or "0", 16) for x in campuri[3:7]]
	except ValueError:
		return None
	if not (sid or tsid or onid or spatiu):
		return None
	return u"%x:%x:%x:%x" % (sid, tsid, onid, spatiu)


def referintaDinCheie(cheie, tip=1):
	"""Cheia unui canal DVB -> o referinta de serviciu cu care se poate cauta numele canalului (pagina web).
	Tipul serviciului nu e in cheie: se da `tip` (1 = TV SD; 0x19, 0x16, 0x1f = TV HD; 2 = radio). None la
	fluxuri si la chei rele."""
	campuri = _text(cheie).split(":")
	if len(campuri) != 4:
		return None
	try:
		sid, tsid, onid, spatiu = [int(x, 16) for x in campuri]
	except ValueError:
		return None
	return u"1:0:%X:%X:%X:%X:%X:0:0:0:" % (tip, sid, tsid, onid, spatiu)


# ------------------------------------------------------------------ ce se tine minte

def amprentaAudio(pista):
	"""Ce se scrie in fisier pentru o pista audio aleasa de mana."""
	return {
		"limbi": list(pista.get("limbi") or [])[:4],
		"text": _scurt(pista.get("text")),
		"fel": _text(pista.get("fel")).strip().upper()[:16],
		"pid": pista.get("pid") if isinstance(pista.get("pid"), int) else None,
		"descriere": bool(pista.get("descriere")),
	}


def amprentaSubtitrare(sub):
	"""Ce se scrie in fisier pentru o subtitrare aleasa de mana (None -> OPRIT)."""
	if not sub:
		return OPRIT
	return {
		"limbi": list(sub.get("limbi") or [])[:4],
		"text": _scurt(sub.get("text")),
		"fel": sub.get("fel") if sub.get("fel") in ("dvb", "ttx", "fisier", "alt") else "alt",
		"pid": sub.get("pid") if isinstance(sub.get("pid"), int) else None,
		"pagina": _scurt(sub.get("pagina"))[:4] if sub.get("pagina") else None,
		"surzi": bool(sub.get("surzi")),
	}


_COD_LIMBA = re.compile(r"^[a-z]{2,3}$")


def _curataLimbi(valoare):
	if not isinstance(valoare, list):
		return []
	return [x for x in valoare if isinstance(x, str) and _COD_LIMBA.match(x)][:4]


def _curataIntreg(valoare):
	return valoare if isinstance(valoare, int) and not isinstance(valoare, bool) and 0 <= valoare < 0x10000 else None


def _curataAudio(v):
	if not isinstance(v, dict):
		return None
	return {
		"limbi": _curataLimbi(v.get("limbi")),
		"text": _scurt(v.get("text")) if isinstance(v.get("text"), str) else u"",
		"fel": v.get("fel").strip().upper()[:16] if isinstance(v.get("fel"), str) else u"",
		"pid": _curataIntreg(v.get("pid")),
		"descriere": v.get("descriere") is True,
	}


def _curataSub(v):
	if isinstance(v, str) and v in (OPRIT, VORBIRE):
		return v
	if not isinstance(v, dict):
		return None
	fel = v.get("fel")
	pagina = v.get("pagina")
	return {
		"limbi": _curataLimbi(v.get("limbi")),
		"text": _scurt(v.get("text")) if isinstance(v.get("text"), str) else u"",
		"fel": fel if fel in ("dvb", "ttx", "fisier", "alt") else "alt",
		"pid": _curataIntreg(v.get("pid")),
		"pagina": pagina[:4] if isinstance(pagina, str) and re.match(r"^[0-9a-f]{3}$", pagina[:4]) else None,
		"surzi": v.get("surzi") is True,
	}


def _curataDate(obiect, maxCanale):
	"""Continutul citit din fisier -> {cheie: {"a": ..., "s": ..., "t": ...}}; orice nu e cum trebuie pleaca."""
	if not isinstance(obiect, dict) or obiect.get("versiune") != 1 or not isinstance(obiect.get("canale"), dict):
		return None
	date = {}
	for cheie, valoare in obiect["canale"].items():
		if not isinstance(cheie, str) or not cheie or len(cheie) > MAX_CHEIE or not isinstance(valoare, dict):
			continue
		intrare = {}
		a = _curataAudio(valoare.get("a")) if "a" in valoare else None
		s = _curataSub(valoare.get("s")) if "s" in valoare else None
		if a is not None:
			intrare["a"] = a
		if s is not None:
			intrare["s"] = s
		if not intrare:
			continue
		t = valoare.get("t")
		intrare["t"] = int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else 0
		date[cheie] = intrare
	return _taieVechi(date, maxCanale)


def _taieVechi(date, maxCanale):
	if len(date) <= maxCanale:
		return date
	pastrate = sorted(date.items(), key=lambda kv: (kv[1].get("t", 0), kv[0]), reverse=True)[:maxCanale]
	return dict(pastrate)


_stareAlegeri = threading.Lock()
_scrieriAlegeri = {}


def _serieAlegeri(memorie, functie, args, asteapta=False):
	# Reserve RAM briefly. A concurrent UI choice queues a plain delta, never waits on IO.
	cale = os.path.normcase(os.path.abspath(memorie.cale))
	raspuns = None
	with _stareAlegeri:
		coada = _scrieriAlegeri.get(cale)
		if coada is not None:
			if asteapta:
				return 0
			raspuns = [threading.Event(), False]
			coada.append((memorie, functie, deepcopy(args), raspuns))
		else:
			coada = _scrieriAlegeri[cale] = deque()
	if raspuns is not None:
		if threading.current_thread() is threading.main_thread():
			return True
		raspuns[0].wait()
		return raspuns[1]
	rezultat = None
	esec = False
	r = False
	try:
		while True:
			memorie._semn = None
			r = functie(*args)
			if raspuns is not None:
				raspuns[1] = r
				raspuns[0].set()
				raspuns = None
			if rezultat is None:
				rezultat = r
			esec = esec or r is False
			with _stareAlegeri:
				if not coada:
					del _scrieriAlegeri[cale]
					return False if esec else rezultat
				memorie, functie, args, raspuns = coada.popleft()
	finally:
		if raspuns is not None:
			raspuns[0].set()
		with _stareAlegeri:
			if _scrieriAlegeri.get(cale) is coada:
				for m, f, a, rez in coada:
					rez[0].set()
				del _scrieriAlegeri[cale]


class MemorieAlegeri(object):
	"""Alegerile de mana tinute minte pe canal, in fisierul CALE_ALEGERI.
	Citirea se face la fiecare cerere, dar fisierul se parseaza doar cand i s-a schimbat marimea sau ora
	(o zapare costa un os.stat). Scrierea: .nou + fsync + os.replace; un fisier stricat nu opreste nimic."""
	_curata = staticmethod(_curataDate)

	def __init__(self, cale=CALE_ALEGERI, maxCanale=MAX_CANALE, maxOcteti=MAX_OCTETI, ceas=None):
		self.cale = cale
		self.maxCanale = maxCanale
		self.maxOcteti = maxOcteti
		self.ceas = ceas or time.time
		self._date = {}
		self._semn = None

	def _citeste(self):
		try:
			st = os.stat(self.cale)
		except OSError:
			self._date = {}
			self._semn = None
			return self._date
		semn = (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size)
		if semn == self._semn:
			return self._date
		self._semn = semn
		self._date = {}
		if st.st_size > self.maxOcteti:
			print("[HdsPisteLimbi] %s are %d octeti, peste limita de %d: nu il folosesc" % (self.cale, st.st_size, self.maxOcteti))
			return self._date
		try:
			with open(self.cale, "rb") as f:
				obiect = json.loads(f.read(self.maxOcteti + 1).decode("utf-8"))
		except (OSError, IOError, ValueError, UnicodeDecodeError):
			print("[HdsPisteLimbi] %s nu se poate citi: il ignor si pornesc de la zero" % self.cale)
			return self._date
		date = self._curata(obiect, self.maxCanale)
		if date is None:
			print("[HdsPisteLimbi] %s nu are forma asteptata: il ignor si pornesc de la zero" % self.cale)
			return self._date
		self._date = date
		return self._date

	def _scrie(self, date):
		date = _taieVechi(date, self.maxCanale)
		text = json.dumps({"versiune": 1, "canale": date}, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
		while len(text) > self.maxOcteti and date:
			cel_vechi = min(date.items(), key=lambda kv: (kv[1].get("t", 0), kv[0]))[0]
			del date[cel_vechi]
			text = json.dumps({"versiune": 1, "canale": date}, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
		nou = self.cale + ".nou"
		try:
			dosar = os.path.dirname(self.cale)
			if dosar and not os.path.isdir(dosar):
				os.makedirs(dosar)
			with open(nou, "wb") as f:
				f.write(text.encode("ascii"))
				f.flush()
				os.fsync(f.fileno())
			for incercare in range(3):
				try:
					os.replace(nou, self.cale)
					break
				except OSError:
					if incercare == 2:
						raise
					time.sleep(0.05)
		except (OSError, IOError) as e:
			print("[HdsPisteLimbi] alegerea nu s-a putut scrie in %s: %s" % (self.cale, e))
			try:
				os.unlink(nou)
			except OSError:
				pass
			return False
		self._date = date
		try:
			st = os.stat(self.cale)
			self._semn = (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size)
		except OSError:
			self._semn = None
		return True

	def alegere(self, cheie):
		"""{"a": amprenta audio, "s": amprenta subtitrare sau OPRIT} pentru canal ({} daca nimic)."""
		if not cheie:
			return {}
		intrare = self._citeste().get(cheie)
		return dict(intrare) if intrare else {}

	def noteazaAudio(self, cheie, amprenta):
		return self._noteaza(cheie, "a", _curataAudio(amprenta))

	def noteazaSubtitrare(self, cheie, amprenta):
		return self._noteaza(cheie, "s", _curataSub(amprenta))

	def _noteaza(self, cheie, camp, valoare):
		return _serieAlegeri(self, self._noteazaDirect, (cheie, camp, valoare))

	def _noteazaDirect(self, cheie, camp, valoare):
		if not cheie or len(cheie) > MAX_CHEIE or valoare is None:
			return False
		date = dict(self._citeste())
		intrare = dict(date.get(cheie) or {})
		intrare[camp] = valoare
		intrare["t"] = int(self.ceas())
		date[cheie] = intrare
		return self._scrie(date)

	def uita(self, cheie=None):
		return _serieAlegeri(self, self._uitaDirect, (cheie,), asteapta=True)

	def _uitaDirect(self, cheie=None):
		"""Sterge alegerile unui canal (sau ale tuturor, cheie=None). Intoarce cate canale s-au sters."""
		date = dict(self._citeste())
		if cheie is None:
			numar = len(date)
			if not numar and not os.path.exists(self.cale):
				return 0
			return numar if self._scrie({}) else 0
		if cheie not in date:
			return 0
		del date[cheie]
		return 1 if self._scrie(date) else 0

	def numar(self):
		return len(self._citeste())

	def toate(self):
		"""Copie a tuturor alegerilor: {cheie: {"a", "s", "t"}} (pentru pagina web)."""
		return dict((cheie, dict(intrare)) for cheie, intrare in self._citeste().items())


_MEMORIE = None


def memorie():
	global _MEMORIE
	if _MEMORIE is None:
		_MEMORIE = MemorieAlegeri()
	return _MEMORIE


def _curataParti(obiect, maxCanale):
	"""Continutul lui piste-parti.json -> {cheie: {"p": parte, "t": ora}}; orice nu e cum trebuie pleaca."""
	if not isinstance(obiect, dict) or obiect.get("versiune") != 1 or not isinstance(obiect.get("canale"), dict):
		return None
	date = {}
	for cheie, valoare in obiect["canale"].items():
		if not isinstance(cheie, str) or not cheie or len(cheie) > MAX_CHEIE or not isinstance(valoare, dict):
			continue
		p = valoare.get("p")
		if not isinstance(p, int) or isinstance(p, bool) or p not in _PARTI_TINUTE:
			continue
		t = valoare.get("t")
		date[cheie] = {"p": p, "t": int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else 0}
	return _taieVechi(date, maxCanale)


class MemoriePartiAudio(MemorieAlegeri):
	"""piste-parti.json: pe fiecare canal, partea audio pusa de alegerea automata la o pista dual mono, sau
	PARTE_DE_MANA / PARTE_UITATA. Acelasi fel de fisier ca al alegerilor: atomic, limitat, stricat = ignorat."""
	_curata = staticmethod(_curataParti)

	def __init__(self, cale=CALE_PARTI, maxCanale=MAX_CANALE, maxOcteti=MAX_OCTETI, ceas=None):
		MemorieAlegeri.__init__(self, cale, maxCanale, maxOcteti, ceas)

	def parte(self, cheie):
		intrare = self._citeste().get(cheie) if cheie else None
		return intrare["p"] if intrare else None

	def pune(self, cheie, parte):
		return _serieAlegeri(self, self._puneDirect, (cheie, parte))

	def _puneDirect(self, cheie, parte):
		"""parte None = se sterge. -> True daca fisierul are ce trebuie (se scrie numai la o schimbare)."""
		if not cheie or len(cheie) > MAX_CHEIE or isinstance(parte, bool) or (parte is not None and parte not in _PARTI_TINUTE):
			return False
		date = dict(self._citeste())
		if parte is None:
			if cheie not in date:
				return True
			del date[cheie]
		else:
			if (date.get(cheie) or {}).get("p") == parte:
				return True
			date[cheie] = {"p": parte, "t": int(self.ceas())}
		return self._scrie(date)

	def deMana(self):
		"""Cheile canalelor pe care omul a schimbat partea audio."""
		return set(k for k, v in self._citeste().items() if v.get("p") == PARTE_DE_MANA)

	def uitaDeMana(self, cheie=None):
		"""„Uită”: partea schimbata de om (pe un canal sau pe toate) trece iar la alegerea automata (PARTE_UITATA).
		Partile puse de alegerea automata raman tinute minte, ca sa poata fi scoase. -> cate canale."""
		date = dict(self._citeste())
		chei = [k for k, v in date.items() if v.get("p") == PARTE_DE_MANA and (cheie is None or k == cheie)]
		if not chei:
			return 0
		acum = int(self.ceas())
		for k in chei:
			date[k] = {"p": PARTE_UITATA, "t": acum}
		return len(chei) if self._scrie(date) else 0


_MEMORIE_PARTI = None


def memoriePartilor():
	global _MEMORIE_PARTI
	if _MEMORIE_PARTI is None:
		_MEMORIE_PARTI = MemoriePartiAudio()
	return _MEMORIE_PARTI


# ------------------------------------------------------------------ setarile (config)

def _mesajLipsaSchimbat(element):
	pornit = bool(element.value)
	if pornit == element._hdsMesajLipsaAnterior:
		return
	element._hdsMesajLipsaAnterior = pornit
	from Components import HdsSubtitrareLipsa
	HdsSubtitrareLipsa.setareSchimbata(pornit)


def _leagaMesajLipsa(c):
	if _mesajLipsaSchimbat not in c.mesaj_lipsa.notifiers:
		c.mesaj_lipsa._hdsMesajLipsaAnterior = bool(c.mesaj_lipsa.value)
		c.mesaj_lipsa.addNotifier(_mesajLipsaSchimbat, initial_call=False)


def initConfig():
	"""config.hds_piste: cate 3 preferinte pentru sunet si subtitrare, plus „fara subtitrari niciodata".
	Se poate chema de oricate ori."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigYesNo
	if "hds_piste" in config.content.items:
		c = config.hds_piste
		if "tradu_orice" not in c.content.items:
			c.tradu_orice = ConfigYesNo(default=True)
		if "mesaj_lipsa" not in c.content.items:
			c.mesaj_lipsa = ConfigYesNo(default=True)
		_scrieMereu(c)
		_leagaMesajLipsa(c)
		return c
	limbi = sorted(((cod, _(nume)) for cod, nume in LIMBI_MENIU), key=lambda x: _faraDiacritice(x[1]))
	receptor = (PREF_RECEPTOR, _("Limba receptorului"))
	alegeriAudio = [receptor, (PREF_CANAL, _("Pista implicită a canalului"))] + limbi
	alegeriSub = [receptor, (PREF_NIMIC, _("Nimic"))] + limbi
	config.hds_piste = ConfigSubsection()
	config.hds_piste.audio1 = ConfigSelection(choices=alegeriAudio, default=PREF_AUDIO_IMPLICITE[0])
	config.hds_piste.audio2 = ConfigSelection(choices=alegeriAudio, default=PREF_AUDIO_IMPLICITE[1])
	config.hds_piste.audio3 = ConfigSelection(choices=alegeriAudio, default=PREF_AUDIO_IMPLICITE[2])
	config.hds_piste.sub1 = ConfigSelection(choices=alegeriSub, default=PREF_SUBTITRARE_SETARI[0])
	config.hds_piste.sub2 = ConfigSelection(choices=alegeriSub, default=PREF_SUBTITRARE_SETARI[1])
	config.hds_piste.sub3 = ConfigSelection(choices=alegeriSub, default=PREF_SUBTITRARE_SETARI[2])
	config.hds_piste.fara_subtitrari = ConfigYesNo(default=False)
	# cu traducerea subtitrarilor pornita: Da = se alege si o subtitrare in alta limba (teletext, apoi DVB cu OCR), ca sa
	# fie tradusa; Nu = numai una in limba traducerii, apoi preferintele de mai sus
	config.hds_piste.tradu_orice = ConfigYesNo(default=True)
	# 0.8.0 (tfrc, LinuxSat 164126 #973065): the short message "the channel is not sending subtitles on page N"
	# (Components/HdsSubtitrareLipsa.py) can be switched off; on by default, as before
	config.hds_piste.mesaj_lipsa = ConfigYesNo(default=True)
	_scrieMereu(config.hds_piste)
	_leagaMesajLipsa(config.hds_piste)
	return config.hds_piste


# cele 9 setari ale ecranului Limba sunetului si a subtitrarilor (si ale paginii web /limbi)
SETARI_CONFIG = ("audio1", "audio2", "audio3", "fara_subtitrari", "sub1", "sub2", "sub3", "tradu_orice", "mesaj_lipsa")


def _scrieMereu(c):
	"""Ce a salvat omul o data (Verde in ecran, Salveaza in web) ramane scris in settings si cand e egal cu valoarea din
	fabrica (save_forced pe setarile care au deja randul lor). config.py nu scrie o valoare egala cu implicitul, iar
	implicitul primei subtitrari s-a schimbat la 0.7.5 din "Limba receptorului" in "Nimic": cine alesese atunci
	"Limba receptorului" nu avea randul in settings si dupa actualizare a primit "Nimic" (forum 451 #3449).
	Setarile nesalvate niciodata nu au rand si nu primesc (nici la un config.save() pe tot arborele), deci urmeaza
	implicitul imaginii."""
	for nume in SETARI_CONFIG:
		element = c.content.items.get(nume)
		if element is not None and element.saved_value is not None:
			element.save_forced = True


def salveazaAlegerea(element):
	"""Salvarea unei setari din ecran sau din web: se scrie in settings si cand e egala cu implicitul de acum."""
	element.save_forced = True
	element.save()


def preferinteAudio():
	c = initConfig()
	return (c.audio1.value, c.audio2.value, c.audio3.value)


def preferinteSubtitrare():
	c = initConfig()
	return (c.sub1.value, c.sub2.value, c.sub3.value)


def faraSubtitrariNiciodata():
	return bool(initConfig().fara_subtitrari.value)


def traduOrice():
	"""„Tradu automat din orice subtitrare disponibilă” (Da din fabrica)."""
	return bool(initConfig().tradu_orice.value)


def mesajLipsa():
	"""„Anunță când canalul nu trimite subtitrări” (Da din fabrica)."""
	return bool(initConfig().mesaj_lipsa.value)


def limbaTraducerii():
	"""Codul canonic al limbii traducerii („ron”) cand traducerea subtitrarilor e pornita, altfel None
	(Components/HdsTraducereSubtitrari.py: config.hds_traducere.pornit, limbaTinta())."""
	try:
		from Components import HdsTraducereSubtitrari as T
		s = T.initConfig()
		if not s.pornit.value:
			return None
		return limbaCanonica(T.limbaTinta(s)) or None
	except Exception as e:
		print("[HdsPisteLimbi] limba traducerii nu se poate citi: %s" % e)
		return None


def _ocrPoateCiti(limba):
	"""Components/HdsOcrSubtitrari.poateCiti: o pista DVB in limba `limba` se poate citi ca text acum."""
	try:
		from Components import HdsOcrSubtitrari
		return bool(HdsOcrSubtitrari.poateCiti(limba))
	except Exception as e:
		print("[HdsPisteLimbi] OCR: %s" % e)
		return False


def textTraducere():
	"""Fraza despre traducere de sub preferinte (ecranul si pagina web): ce face „Tradu automat din orice subtitrare
	disponibilă” acum."""
	tinta = limbaTraducerii()
	if not tinta:
		return _("Cu traducerea subtitrărilor pornită, „Tradu automat din orice subtitrare disponibilă” alege singură "
			"și o subtitrare în altă limbă, ca să fie tradusă.")
	if traduOrice():
		return _("Traducerea subtitrărilor e pornită (în %s): dacă nu există subtitrare în limba aceasta, se alege "
			"singură una în altă limbă, întâi teletextul, apoi DVB citită ca text, și se traduce.") % numeLimba(tinta)
	return _("Traducerea subtitrărilor e pornită (în %s): se alege numai o subtitrare în limba aceasta, apoi "
		"preferințele de mai sus.") % numeLimba(tinta)


def traducerePeCanal():
	"""False cand omul a oprit traducerea pe canalul care merge (Components/HdsTraducereSubtitrari.opritPeCanalulDeAcum):
	acolo alegerea e cea de fara traducere, deci nu porneste singura o subtitrare pentru traducere."""
	try:
		from Components import HdsTraducereSubtitrari as T
		oprit = getattr(T, "opritPeCanalulDeAcum", None)
		return not (oprit is not None and oprit())
	except Exception as e:
		print("[HdsPisteLimbi] canalele fara traducere nu se pot citi: %s" % e)
		return True


# versiunea originala a sunetului: limba lui e de obicei alta decat a canalului, deci nu se ghiceste dupa canal
VERSIUNE_ORIGINALA_SUNET = frozenset(("orig", "original", "originalton", "ov", "vo", "vos", "qaa"))


def _componentaSubtitrare(c):
	try:
		return int(c[2]) == 0x03
	except (TypeError, ValueError, IndexError):
		return False


def limbaSunetului(service):
	"""Limba (cod canonic) sunetului care merge, pentru alegerea subtitrarii cu traducerea pornita: a pistei audio
	pornite; cand ea nu-si spune limba, ghicita dupa canal ca la subtitrari (Components/HdsOcrLimbaGhicita: celelalte
	piste de sunet, ghidul TV fara componentele de subtitrare, transponderul). None cand nu se poate afla si la
	versiunea originala (qaa, Original)."""
	try:
		piste, curenta = pisteAudio(service)
	except Exception as e:
		print("[HdsPisteLimbi] pistele de sunet: %s" % e)
		return None
	pista = next((p for p in piste if p["index"] == curenta), None)
	if pista is not None and pista["limbi"]:
		return pista["limbi"][0]
	text = _faraDiacritice(pista["text"]) if pista is not None else u""
	if _DESPARTIRE.split(text)[0].strip() in VERSIUNE_ORIGINALA_SUNET:
		return None
	try:
		from Components import HdsOcrLimbaGhicita as G
		date = G.dateCanalDeAcum() or {}
		componente = [c for c in (date.get("componente") or ()) if not _componentaSubtitrare(c)]
		return G.ghiceste(componente, date.get("audio"), date.get("transponder"))[0]
	except Exception as e:
		print("[HdsPisteLimbi] limba sunetului: %s" % e)
		return None


def alegeAcum(lista, memorat, service=None):
	"""Alegerea subtitrarii unui canal: cu traducerea pornita (si nu oprita pe canalul acesta) alegeSubtitrareTradusa,
	cu limba sunetului serviciului dat (limbaSunetului, aflata numai cand trebuie), altfel alegeSubtitrare."""
	tinta = limbaTraducerii()
	if tinta and not traducerePeCanal():
		tinta = None
	if tinta:
		sunet = []

		def limbaSunet():
			if not sunet:
				sunet.append(limbaSunetului(service) if service is not None else None)
			return sunet[0]
		ales, motiv = alegeSubtitrareTradusa(lista, tinta, preferinteSubtitrare(), limbaReceptor(),
			faraSubtitrariNiciodata(), memorat, traduOrice(), _ocrPoateCiti, limbaSunet)
		if sunet and sunet[0] and sunet[0] == limbaCanonica(tinta):
			print("[HdsPisteLimbi] sunetul e deja in limba traducerii (%s): nicio subtitrare pornita pentru traducere"
				% sunet[0])
		return ales, motiv
	return alegeSubtitrare(lista, preferinteSubtitrare(), limbaReceptor(), faraSubtitrariNiciodata(), memorat)


def limbaReceptor():
	"""Limba meniului receptorului, cod canonic („ron" pentru ro_RO)."""
	valoare = u""
	try:
		from Components.config import config
		valoare = _text(config.osd.language.value)
	except Exception:
		valoare = u""
	if not valoare:
		try:
			from Components.Language import language
			valoare = _text(language.getLanguage())
		except Exception:
			valoare = u""
	return limbaCanonica(valoare[:2]) or "eng"


def preferaAC3():
	try:
		from Components.config import config
		return bool(config.av.defaultac3.value)
	except Exception:
		return False


def _sunetDupaPista(service):
	"""Modul HDMI comun AC3/E-AC3 urmeaza pista noua si cand selectTrack nu da eveniment."""
	try:
		from Components import HdsSunet
		HdsSunet.laSchimbareaPistei(service)
	except Exception as err:
		print("[HdsPisteLimbi] iesirea Dolby dupa pista: %s" % err)


def _pista51(piste, index, curenta, motiv):
	"""Components/HdsSunet.py: cand AC3 pleaca neschimbat spre televizor, pista AC3 / AC3+ in aceeasi limba."""
	try:
		from Components import HdsSunet
	except ImportError:
		return index
	try:
		return HdsSunet.pistaPreferata(piste, index, curenta, motiv)
	except Exception as e:
		print("[HdsPisteLimbi] pista AC3: %s" % e)
		return index


def _pistaFaraDolby(piste, index, curenta, motiv, ref=None):
	"""Components/HdsSunet.py: placa fara decodor Dolby (ZGEMMA H8.2H Plus) si AC-3 decodat de receptor: pista AC3 / AC3+
	ar fi muta, deci alta pista, cand canalul are una. Numai la serviciile DVB (tipul 1: canale, inregistrari, fluxuri 1:0),
	care merg pe decodorul placii; filmele (4097, 5001, 5002) au AC-3 decodat de FFmpeg (DLB1)."""
	try:
		if ref is None or ref.type != 1:
			return index
	except Exception:
		return index
	try:
		from Components import HdsSunet
	except ImportError:
		return index
	try:
		return HdsSunet.pistaFaraDolby(piste, index, curenta, motiv)
	except Exception as e:
		print("[HdsPisteLimbi] pista fara Dolby: %s" % e)
		return index


def numeLimba(cod):
	"""Codul canonic -> numele limbii, tradus („ron" -> „Română")."""
	for c, nume in LIMBI_MENIU:
		if c == cod:
			return _(nume)
	if cod in _NUME_ALTE:
		return _(_NUME_ALTE[cod])
	valoare = LanguageCodes.get(cod or u"")
	return _(valoare[0]) if valoare else (cod or u"")


_TEXT_MOTIV = {
	"memorat": N_("aleasă de mână pe canalul acesta"),
	"memorat-oprit": N_("oprită de mână pe canalul acesta"),
	"niciodata": N_("oprite din setări"),
	"canal": N_("pista implicită a canalului"),
	"fara-potrivire": N_("nu există în limbile alese"),
	"fara-piste": "",
	MOTIV_TRADUCERE_TINTA: N_("în limba traducerii"),
	MOTIV_TRADUCERE_TEXT: N_("teletext tradus automat"),
	MOTIV_TRADUCERE_DVB: N_("DVB citită ca text și tradusă automat"),
}


def textMotiv(motiv):
	"""Motivul alegerii, pentru om („după preferința 1", „aleasă de mână pe canalul acesta")."""
	if motiv and motiv.startswith("preferinta-"):
		return _("după preferința %s") % motiv.split("-")[1]
	text = _TEXT_MOTIV.get(motiv or u"", u"")
	return _(text) if text else u""


# ------------------------------------------------------------------ legatura cu serviciul (enigma)

# ultima alegere facuta pe serviciul care merge, pentru ecranele care arata pistele (pagina cu PID-uri)
_ULTIMA = {"audio": None, "subtitrare": None}


def ultimaAlegere():
	"""{"audio": {"cheie", "index", "motiv"} sau None, "subtitrare": {"cheie", "tuplu", "motiv"} sau None}"""
	return {"audio": dict(_ULTIMA["audio"]) if _ULTIMA["audio"] else None,
		"subtitrare": dict(_ULTIMA["subtitrare"]) if _ULTIMA["subtitrare"] else None}


def _refText(ref):
	try:
		return _text(ref.toString()) if ref is not None else u""
	except Exception:
		return u""


def cheieCanal(ref):
	"""Referinta serviciului care merge -> cheia canalului. La o inregistrare, canalul de origine (.meta)."""
	if ref is None:
		return None
	text = _refText(ref)
	try:
		cale = _text(ref.getPath())
	except Exception:
		cale = u""
	if cale.startswith("/"):
		try:
			from enigma import eServiceCenter, iServiceInformation
			info = eServiceCenter.getInstance().info(ref)
			origine = info and info.getInfoString(ref, iServiceInformation.sServiceref)
		except Exception:
			origine = None
		return cheieDinReferinta(origine) if origine else None
	return cheieDinReferinta(text)


_AUDIO_DATE = {"owner": None, "ptr": None, "tracks": []}


def inregistreazaAudio(service, tracks=(), owner=None):
	"""Metadata from an image player, only for its exact native service instance."""
	if service is None:
		if _AUDIO_DATE["owner"] == owner:
			_AUDIO_DATE.update(owner=None, ptr=None, tracks=[])
		return
	_AUDIO_DATE.update(owner=owner, ptr=service.getPtrString(), tracks=list(tracks)[:MAX_PISTE])


def limbaAudio(service, index, native=u""):
	if any(language not in ("und", "unk") for language in limbiDinText(native)):
		return native
	try:
		tracks = _AUDIO_DATE["tracks"]
		if service.getPtrString() == _AUDIO_DATE["ptr"] and 0 <= index < len(tracks):
			language = tracks[index].get("limba") or ""
			return limbaCanonica(language) or limbaCanonica(language.split("-",1)[0]) or native
	except (AttributeError, TypeError):
		pass
	return native


def pisteAudio(service):
	"""Serviciul care merge -> (lista pistelor audio in forma comuna, indexul celei pornite sau -1)."""
	audio = service and service.audioTracks()
	if not audio:
		return ([], -1)
	try:
		n = int(audio.getNumberOfTracks() or 0)
	except Exception:
		n = 0
	piste = []
	for i in range(min(n, MAX_PISTE)):
		info = audio.getTrackInfo(i)
		if info is None:
			piste.append(pistaAudio(i, u"", u"", None))
			continue
		pid = None
		try:
			pid = info.getPID()
		except Exception:
			pid = None
		piste.append(pistaAudio(i, limbaAudio(service, i, info.getLanguage()), info.getDescription(), pid))
	try:
		curenta = int(audio.getCurrentTrack())
	except Exception:
		curenta = -1
	return (piste, curenta)


def subtitrari(sursa, doar_tupluri=False):
	"""Serviciul care merge, sau ecranul InfoBar -> lista subtitrarilor in forma comuna (fiecare cu tuplul
	original in "tuplu"), plus campurile cerute de afisajul interactiv: "tip" (dvb/ttx/fisier), "limba" (numele
	pentru om), "pid_sau_pagina" si "pornita". Vorbirea cere doar_tupluri: aceleasi piste validate,
	fara traducerea numelor ori citirea alegerii pentru afisaj."""
	if sursa is not None and hasattr(sursa, "subtitle_window") and hasattr(sursa, "session"):
		infobar = sursa
		service = infobar.session.nav.getCurrentService()
	else:
		infobar = None
		service = sursa
	sub = service and service.subtitle()
	lista = (sub and sub.getSubtitleList()) or []
	pornita = None if doar_tupluri else subtitrare_pornita(infobar if infobar is not None else infobarActiv())
	rezultat = []
	for tuplu in list(lista)[:MAX_PISTE]:
		s = subtitrareDinTuplu(tuplu, len(rezultat), doar_tuplu=doar_tupluri)
		if s is not None:
			if doar_tupluri:
				rezultat.append(s)
				continue
			s["tip"] = s["fel"]
			s["limba"] = numeLimba(s["limbi"][0]) if s["limbi"] else s["text"]
			s["pid_sau_pagina"] = s["pagina"] if s["fel"] == "ttx" else s["pid"]
			s["pornita"] = aceeasiSubtitrare(s["tuplu"], pornita)
			rezultat.append(s)
	return rezultat


# Fluxurile redate prin dvr pe HiSilicon. Un serviciu tip 1 cu adresa (eHdsFluxHttp -> eFilePushThread -> dvr: DVB-T2 din
# satelit prin Hds/DabT2, IPTV tip 1, Stream Relay) se oprea de tot daca decodorul de sunet era oprit si pornit in prima
# secunda a redarii: demux-ul redarii nu mai lua nimic din tamponul TS al driverului, playerul nu mai citea, releul il
# arunca (AS546, Novaler 4K SE, 06.12.2026). Reprodus pe ZGEMMA H8.2H Plus (HiSilicon fara libreader) cu un flux HEVC cu
# trei piste: schimbarea la 1 s dupa zap opreste redarea, la 2, 3, 5 s si la 25 s aceeasi schimbare merge. Pe Octagon
# SF8008 (cu libreader) aceeasi schimbare in prima secunda merge. Pe placile HiSilicon fara libreader alegerea automata a
# pistei se face deci pe fluxuri abia la AMANARE_FLUX_MS dupa ce a venit lista pistelor, numai daca intre timp canalul,
# pistele si pista pornita au ramas aceleasi (omul n-a ales alta). Canalele din antena, inregistrarile, filmele si
# celelalte placi raman ca inainte.
AMANARE_FLUX_MS = 5000
LIBREADER = "/usr/bin/libreader"   # semnul placilor HiSilicon cu libreader (ca in Components/HdsUltimaImagine.py)
_AMANATA = {"ceas": None, "date": None}


def fluxPrinDvr(refText):
	"""Textul referintei -> True la un serviciu tip 1 cu adresa de retea (calea „http%3a//...”), redat de placa prin dvr."""
	campuri = _text(refText).split(":")
	if len(campuri) < 11 or campuri[0].strip() != "1":
		return False
	cale = campuri[10].lower()
	return "%3a//" in cale or "://" in cale


def _hisiliconFaraLibreader():
	"""Placa HiSilicon fara libreader (ZGEMMA H8/H9, Novaler Multibox, AB-COM PULSe 4K...), unde fluxul se bloca."""
	try:
		from Components.SystemInfo import SystemInfo
		return bool(SystemInfo.get("HiSilicon")) and not os.path.exists(LIBREADER)
	except Exception:
		return False


def _amanaPista(nav, semn, index, curenta, motiv, piste, preferinte, limba, cheie):
	try:
		ceas = _AMANATA["ceas"]
		if ceas is None:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(_pistaAmanata)
			_AMANATA["ceas"] = ceas
	except Exception as e:
		print("[HdsPisteLimbi] pista amanata nu se poate programa: %s" % e)
		return
	_AMANATA["date"] = (nav, semn, index, curenta, motiv, piste, preferinte, limba, cheie)
	ceas.start(AMANARE_FLUX_MS, True)
	print("[HdsPisteLimbi] sunet: pista %d din %d (%s, %s), %s, peste %d ms (flux prin dvr pe HiSilicon)" % (index + 1,
		len(piste), piste[index]["text"] or "-", piste[index]["fel"] or "-", motiv, AMANARE_FLUX_MS))


def _pistaAmanata():
	# chemata din eTimer (din C++): nicio exceptie nu iese de aici
	date, _AMANATA["date"] = _AMANATA["date"], None
	if not date:
		return
	nav, semn, index, curenta, motiv, piste, preferinte, limba, cheie = date
	try:
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		pisteAcum, curentaAcum = pisteAudio(service)
		if (_refText(ref), tuple((p["pid"], p["fel"]) for p in pisteAcum)) != semn:
			print("[HdsPisteLimbi] sunet: alt canal sau alte piste, pista amanata nu se mai pune")
			return
		if curentaAcum != curenta:
			print("[HdsPisteLimbi] sunet: pista schimbata intre timp, pista amanata nu se mai pune")
			return
		service.audioTracks().selectTrack(index)
		print("[HdsPisteLimbi] sunet: pista %d din %d (%s, %s), %s, dupa amanare" % (index + 1, len(piste),
			piste[index]["text"] or "-", piste[index]["fel"] or "-", motiv))
		_puneCanalAudio(service, ref, canalPentruAlegere(piste, index, motiv, preferinte, limba, curenta), cheie)
	except Exception as e:
		print("[HdsPisteLimbi] pista amanata: %s" % e)


def aplicaAudio(session, semn=None):
	"""Chemat la evUpdatedInfo: alege pista audio dupa memorie si preferinte. Intoarce semnul pistelor
	(referinta + PID-uri + codecuri); cat timp semnul nu se schimba, nu se mai face nimic."""
	service = session.nav.getCurrentService()
	piste, curenta = pisteAudio(service)
	if not piste:
		return semn
	ref = session.nav.getCurrentlyPlayingServiceReference()
	semnNou = (_refText(ref), tuple((p["pid"], p["fel"]) for p in piste))
	if semnNou == semn:
		return semn
	_AMANATA["date"] = None     # o schimbare amanata pentru alt canal sau alte piste nu se mai face
	cheie = cheieCanal(ref)
	if len(piste) == 1 and _partiDualMono(piste[0]["text"]) is None:
		try:
			_puneCanalAudio(service, ref, CANAL_STEREO, cheie)
		except Exception as e:
			print("[HdsPisteLimbi] partea audio nu s-a putut pune: %s" % e)
		_ULTIMA["audio"] = {"cheie": cheie, "index": 0, "motiv": "canal"}
		return semnNou
	memorat = memorie().alegere(cheie).get("a") if cheie else None
	preferinte, limba = preferinteAudio(), limbaReceptor()
	index, motiv = alegePistaAudio(piste, preferinte, limba, curenta, memorat, preferaAC3())
	index = _pista51(piste, index, curenta, motiv)
	inainte = index
	index = _pistaFaraDolby(piste, index, curenta, motiv, ref)
	if index != inainte:
		motiv = "fara-dolby"
	if index is not None and index != curenta and fluxPrinDvr(semnNou[0]) and _hisiliconFaraLibreader():
		_amanaPista(session.nav, semnNou, index, curenta, motiv, piste, preferinte, limba, cheie)
		_ULTIMA["audio"] = {"cheie": cheie, "index": index, "motiv": motiv}
		return semnNou
	if index is not None and index != curenta:
		audio = service.audioTracks()
		audio.selectTrack(index)
		_sunetDupaPista(service)
		print("[HdsPisteLimbi] sunet: pista %d din %d (%s, %s), %s" % (index + 1, len(piste),
			piste[index]["text"] or "-", piste[index]["fel"] or "-", motiv))
	try:
		_puneCanalAudio(service, ref, canalPentruAlegere(piste, index, motiv, preferinte, limba, curenta), cheie)
	except Exception as e:
		print("[HdsPisteLimbi] partea audio nu s-a putut pune: %s" % e)
	_ULTIMA["audio"] = {"cheie": cheie, "index": index if index is not None else curenta, "motiv": motiv}
	return semnNou


# partea audio (dual mono, vezi decideParte), tinuta minte pe ce o tine si nucleul (cACHANNEL, servicedvb.cpp):
# - canal din lamedb (referinta fara cale): nucleul o tine pe serviciul din lamedb, deci si noi in piste-parti.json,
#   dupa cheia canalului;
# - inregistrare: nucleul o tine in .meta-ul ei (scris la oprirea redarii, ~eDVBServicePlay), alt loc decat canalul
#   viu; flux din retea: deloc, fiecare pornire incepe pe stereo; film din MediaPlayer: nu e DVB. Pentru toate acestea
#   partea se tine minte numai cat merge enigma2, in _PARTI_FARA_CHEIE, dupa referinta.
# _CANAL_PUS: partile puse de alegerea automata de cand merge enigma2, tot dupa referinta. Numai la canalele din
# lamedb inseamna „nucleul n-a avut cum sa o piarda” (la un flux o pierde la fiecare pornire).
_CANAL_PUS = {}
_PARTI_FARA_CHEIE = {}


def _cheieSesiune(ref):
	return u"ref:" + _refText(ref)


def _eViu(ref):
	"""Referinta fara cale: un canal DVB din lamedb (nu inregistrare, nu flux, nu fisier)."""
	try:
		return ref is not None and not _text(ref.getPath())
	except Exception:
		return False


def _partePusa(cheie, ref):
	"""Ce se tine minte despre partea audio pe serviciul `ref` (cheie = cheia canalului sau None)."""
	if cheie and _eViu(ref):
		return memoriePartilor().parte(cheie)
	return _PARTI_FARA_CHEIE.get(_cheieSesiune(ref))


def _selecteazaParte(service, n):
	canal = service and service.audioChannel()
	if not canal:
		return False
	canal.selectChannel(n)
	return True


def _puneCanalAudio(service, ref, dorit, cheie=None):
	if dorit is None:
		return
	acum = canal_audio(service)
	if acum is None:
		return
	k = _cheieSesiune(ref)
	cheieFisier = cheie if (cheie and _eViu(ref)) else None
	pus = _partePusa(cheie, ref)
	dePus, tinut = decideParte(dorit, acum, pus, cheieFisier is not None and k in _CANAL_PUS)
	if dePus is not None and _selecteazaParte(service, dePus):
		print("[HdsPisteLimbi] sunet: partea audio %s" % _NUME_PARTE.get(dePus, dePus))
	if tinut in (CANAL_STANGA, CANAL_DREAPTA):
		if dePus is not None:
			_CANAL_PUS[k] = tinut
	else:
		_CANAL_PUS.pop(k, None)
	if tinut != pus:
		if tinut == PARTE_DE_MANA:
			print("[HdsPisteLimbi] sunet: partea audio schimbata de om, nu o mai ating pe canalul acesta")
		if cheieFisier:
			memoriePartilor().pune(cheieFisier, tinut)
		elif tinut is None:
			_PARTI_FARA_CHEIE.pop(k, None)
		else:
			_PARTI_FARA_CHEIE[k] = tinut


def _tineParteDeMana(cheie, ref):
	k = _cheieSesiune(ref)
	_CANAL_PUS.pop(k, None)
	if cheie and _eViu(ref):
		return memoriePartilor().pune(cheie, PARTE_DE_MANA)
	_PARTI_FARA_CHEIE[k] = PARTE_DE_MANA
	return True


def aplicaSubtitrare(infobar, semn=None):
	"""Chemat la evUpdatedInfo din InfoBarSubtitleSupport: porneste sau opreste subtitrarea dupa memorie,
	„niciodata" si preferinte. Intoarce semnul listei (referinta + subtitrarile); cat timp nu se schimba,
	nu se mai face nimic (deci nu se lupta cu ce porneste omul din meniu)."""
	_urmaresteTraducerea()
	session = infobar.session
	from Components.HdsSubtitrariCanal import aplica as aplicaIntarziereNativa
	aplicaIntarziereNativa(session)
	service = session.nav.getCurrentService()
	lista = subtitrari(service)
	ref = session.nav.getCurrentlyPlayingServiceReference()
	# The asynchronous settings save must not leave a window for evUpdatedInfo to replace speech.
	cheie = cheieCanal(ref)
	memorat_canal = memorie().alegere(cheie).get("s") if cheie else None
	if getattr(infobar, "_hds_vorbire_manuala", None) == _refText(ref) or memorat_canal == VORBIRE:
		if memorat_canal == VORBIRE:
			infobar._hds_vorbire_manuala = _refText(ref)
			v = getattr(infobar, "hdsVorbire", None)
			if v:
				v.trezeste()
		_pune(infobar, None)
		return (_refText(ref), tuple(tuple(s["tuplu"][:4]) for s in lista))
	from Components import HdsSubtitrareLipsa
	if not memorat_canal:
		lista = [s for s in lista if HdsSubtitrareLipsa.disponibilaAutomat(s["tuplu"], _refText(ref))]
	semnNou = (_refText(ref), tuple(tuple(s["tuplu"][:4]) for s in lista))
	if semnNou == semn:
		return semn
	_subtitrareAutomata(session, ref)
	# Subtitrarile nu apareau pe imagine, nici automat, nici alese de mana (pe 0.1.1 mergeau):
	# pe acelasi canal lista creste cat nucleul descopera paginile de teletext, deci semnul se schimba si alegerea se
	# reaplica: subtitrarea pornita (si cea aleasa de om) era oprita si pornita din nou la fiecare crestere si nu mai
	# apuca sa se deseneze, iar pe un canal fara subtitrare in limba receptorului era oprita de tot. Acum alegerea se
	# face o data pe canal (prima lista nevida); dupa aceea, pe acelasi canal, modulul NU mai opreste si NU mai
	# schimba o subtitrare pornita; poate doar porni una, daca nu merge nimic si preferintele o cer.
	# La un film din fisier (MKV, MP4, AVI) alegerea asteapta lista subtitrarilor de langa film (cautate pe un fir de
	# Components/HdsSubtitrariFilm.py, cel mult cateva secunde): altfel o pista din film pornita inainte n-ar mai fi
	# inlocuita de fisierul in aceeasi limba. Semnul ramane cel vechi, deci evenimentul urmator reia alegerea.
	film = _filmSubtitrari(ref)
	if film is not None and not film.pregatit(session):
		return semn
	if film is None:
		# o subtitrare de pe internet tinuta minte pentru acest canal (aceeasi emisiune) sau aceasta inregistrare revine
		# singura, o data pe serviciu (Components/HdsSubtitrariInternet/tv.py, reia)
		_reiaSubtitrareaDeInternet(session)
	if film is None and infobar.subtitles_enabled and esteFisierPeCanal(infobar.selected_subtitle):
		# o subtitrare de pe internet pornita pe un canal sau pe o inregistrare (Components/HdsSubtitrariInternet/tv.py):
		# alegerea automata n-o opreste si n-o schimba cand lista canalului se schimba
		return semnNou
	acelasiCanal = semn is not None and semn[0] == semnNou[0] and bool(semn[1])
	cheie = cheieCanal(ref)
	if acelasiCanal and infobar.subtitles_enabled:
		# pe acelasi canal, o subtitrare pusa automat (nu cea tinuta minte) se schimba o singura data cand apare mai
		# tarziu in lista:
		#  - alegerea de mana tinuta minte pe canal (0.6.2): o pagina de teletext gasita din mers (fara limba, de pilda
		#    TXT 777 pe ZDF HD) nu e in prima lista, deci la pornirea canalului (si dupa orice repornire) se punea
		#    altceva, iar alegerea omului nu mai venea niciodata, desi era in piste-alese.json;
		#  - cu traducerea: in locul unei subtitrari DVB citite cu OCR, teletextul sau limba traducerii.
		# Subtitrarea pornita trebuie sa fie chiar cea pusa automat (o alegere facuta de om intre timp ramane).
		ultima = _ULTIMA["subtitrare"]
		if film is not None or not ultima or ultima.get("motiv") in ("memorat", "memorat-oprit", "internet") \
				or ultima.get("cheie") != cheie or not aceeasiSubtitrare(infobar.selected_subtitle, ultima.get("tuplu")):
			return semnNou
		try:
			ales, motiv = alegeAcum(lista, memorie().alegere(cheie).get("s") if cheie else None, service)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea tradusa: %s" % e)
			return semnNou
		if ales is None:
			return semnNou
		if motiv != "memorat" and (ultima.get("motiv") != MOTIV_TRADUCERE_DVB or
				motiv not in (MOTIV_TRADUCERE_TINTA, MOTIV_TRADUCERE_TEXT)):
			return semnNou
		_pune(infobar, ales["tuplu"])
		print("[HdsPisteLimbi] subtitrare: %s %s, %s (in locul celei puse la pornirea canalului)" % (
			ales["text"] or "-", ales["fel"], motiv))
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": ales["tuplu"], "motiv": motiv}
		return semnNou
	ales = None
	if film is not None:
		# filmul are memoria lui (pe fisierul filmului, nu pe canal), fisierul de langa film trece inaintea pistei din
		# film la aceeasi limba, iar o subtitrare „forced” se alege dupa limba sunetului
		try:
			ales, motiv = film.alege(lista, preferinteSubtitrare(), limbaReceptor(), faraSubtitrariNiciodata(), session)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea filmului: %s" % e)
			film = None
	if film is None:
		memorat = memorie().alegere(cheie).get("s") if cheie else None
		ales, motiv = alegeAcum(lista, memorat, service)
	dorita = ales["tuplu"] if ales else None
	if acelasiCanal and dorita is None:
		return semnNou
	_pune(infobar, dorita)
	if ales is not None:
		print("[HdsPisteLimbi] subtitrare: %s %s, %s" % (ales["text"] or "-", ales["fel"], motiv))
	elif motiv == "memorat-oprit":
		print("[HdsPisteLimbi] subtitrare: niciuna, %s" % motiv)
	_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": dorita, "motiv": motiv}
	if film is None and not acelasiCanal:
		_urmarestePaginaTarzie(infobar, ref, cheie, semnNou)
	return semnNou


def subtitrareAbsenta(ref_text, tuplu):
	"""Advance only an automatic choice on the same live service. Never rewrite its memory."""
	owner = infobarActiv()
	if owner is None:
		return False
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	if (_refText(ref) != ref_text or getattr(owner, "_hds_vorbire_manuala", None) == ref_text or
			not owner.subtitles_enabled or not aceeasiSubtitrare(owner.selected_subtitle, tuplu)):
		return False
	cheie = cheieCanal(ref)
	ultima = _ULTIMA["subtitrare"]
	if ((cheie and memorie().alegere(cheie).get("s")) or not ultima or ultima.get("cheie") != cheie or
			ultima.get("motiv") in ("memorat", "memorat-oprit", "internet", "vorbire") or
			not aceeasiSubtitrare(ultima.get("tuplu"), tuplu)):
		return False
	aplicaSubtitrare(owner, None)
	if limbaTraducerii() and traducerePeCanal() and not faraSubtitrariNiciodata():
		owner._hds_vorbire_automata = ref_text
		v = getattr(owner, "hdsVorbire", None)
		if v:
			v.trezeste()
	return True


# ALEGEREA TINUTA MINTE DUPA ZAP SI DUPA STANDBY (0.6.3): ramura pentru acelasi canal de mai sus pune alegerea omului
# cand pagina ei apare mai tarziu in lista, dar e chemata numai la evUpdatedInfo, iar nucleul (lib/dvb/teletext.cpp)
# adauga paginile de teletext gasite din mers fara niciun eveniment. Dupa o repornire mai venea un evUpdatedInfo dupa
# pagina (2 din 2 pe ZDF HD), dupa zap si dupa trezirea din standby nu (TXT 777 nu revenea). De aceea, dupa alegerea
# pe un canal nou (zap, trezire, pornire), cat timp alegerea tinuta minte nu e pusa, lista se reciteste la
# PAGINA_TARZIE_MS, cel mult PAGINA_TARZIE_BATAI ori: de cum apare pagina, se pune o singura data. Se opreste la
# alegerea pusa, la orice alegere a omului intre timp, la alt canal sau la standby (alt serviciu sau niciunul) si la
# timpul maxim. Fara mesaje pe ecran; o bataie fara schimbare e o citire a listei si o comparatie.
PAGINA_TARZIE_MS = 4000
PAGINA_TARZIE_BATAI = 75          # 75 x 4 s = 5 minute
_PAGINA_TARZIE = {"ceas": None, "infobar": None, "ref": None, "cheie": None, "semn": None, "batai": 0,
	"in_bataie": False}


def _ceasPaginaTarzie():
	"""eTimer-ul urmaririi, facut o data (None pe PC, fara enigma)."""
	if _PAGINA_TARZIE["ceas"] is None:
		try:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(_bataiePaginaTarzie)
		except Exception:
			return None
		_PAGINA_TARZIE["ceas"] = ceas
	return _PAGINA_TARZIE["ceas"]


def _deAsteptatPagina(infobar, cheie):
	"""True cat timp pe canal e tinuta minte o subtitrare (nu alegerea fara subtitrare) care nu e pusa, iar subtitrarea
	care merge e tot cea pusa automat (omul n-a ales nimic intre timp)."""
	ultima = _ULTIMA["subtitrare"]
	if not cheie or not ultima or ultima.get("cheie") != cheie \
			or ultima.get("motiv") in ("memorat", "memorat-oprit", "internet"):
		return False
	try:
		s = memorie().alegere(cheie).get("s")
	except Exception:
		return False
	if not s or s in (OPRIT, VORBIRE):
		return False
	if infobar.subtitles_enabled:
		return not esteFisierPeCanal(infobar.selected_subtitle) and \
			aceeasiSubtitrare(infobar.selected_subtitle, ultima.get("tuplu"))
	return ultima.get("tuplu") is None


def _opresteUrmarirea(motiv=None):
	ceas = _PAGINA_TARZIE["ceas"]
	activ = _PAGINA_TARZIE["infobar"] is not None
	if ceas is not None:
		ceas.stop()
	_PAGINA_TARZIE.update(infobar=None, ref=None, cheie=None, semn=None, batai=0)
	if activ and motiv:
		print("[HdsPisteLimbi] subtitrarea tinuta minte: urmarirea oprita (%s)" % motiv)


def _urmarestePaginaTarzie(infobar, ref, cheie, semn):
	"""Dupa alegerea pe un canal nou: porneste urmarirea daca alegerea tinuta minte inca nu e pusa."""
	if _PAGINA_TARZIE["in_bataie"] and _PAGINA_TARZIE["ref"] == _refText(ref):
		# alegerea pe canal facuta chiar din bataie (prima lista era goala): se urmareste mai departe, fara alt termen
		_PAGINA_TARZIE["semn"] = semn
		if not _deAsteptatPagina(infobar, cheie):
			_opresteUrmarirea("pusa sau nimic de asteptat")
		return
	_opresteUrmarirea()
	if not _deAsteptatPagina(infobar, cheie):
		return
	ceas = _ceasPaginaTarzie()
	if ceas is None:
		return
	_PAGINA_TARZIE.update(infobar=infobar, ref=_refText(ref), cheie=cheie, semn=semn, batai=0)
	ceas.start(PAGINA_TARZIE_MS, False)
	print("[HdsPisteLimbi] subtitrarea tinuta minte nu e inca in lista: se asteapta pagina ei")


def _bataiePaginaTarzie():
	# chemata din eTimer (din C++): nicio exceptie nu iese de aici
	try:
		_bataie()
	except Exception as e:
		print("[HdsPisteLimbi] subtitrarea tinuta minte: %s" % e)
		_opresteUrmarirea("eroare")


def _bataie():
	infobar = _PAGINA_TARZIE["infobar"]
	if infobar is None:
		_opresteUrmarirea()
		return
	_PAGINA_TARZIE["batai"] += 1
	try:
		ref = infobar.session.nav.getCurrentlyPlayingServiceReference()
	except Exception:
		ref = None
	if ref is None or _refText(ref) != _PAGINA_TARZIE["ref"]:
		# alt canal sau standby: canalul nou isi porneste singur urmarirea (evUpdatedInfo)
		_opresteUrmarirea("alt serviciu")
		return
	cheie = _PAGINA_TARZIE["cheie"]
	if not _deAsteptatPagina(infobar, cheie):
		_opresteUrmarirea("alegerea omului")
		return
	_PAGINA_TARZIE["in_bataie"] = True
	try:
		semn = aplicaSubtitrare(infobar, _PAGINA_TARZIE["semn"])
	finally:
		_PAGINA_TARZIE["in_bataie"] = False
	if _PAGINA_TARZIE["infobar"] is None:
		return
	_PAGINA_TARZIE["semn"] = semn
	if not _deAsteptatPagina(infobar, cheie):
		_opresteUrmarirea("pusa")
	elif _PAGINA_TARZIE["batai"] >= PAGINA_TARZIE_BATAI:
		_opresteUrmarirea("timpul maxim")


_URMARIT_TRADUCERE = [False]


def _urmaresteTraducerea():
	"""Traducerea pornita sau oprita, ori limba ei schimbata (televizor, web): subtitrarea canalului care merge se
	alege din nou pe loc (ca reaplicaAcum). Notificarile se pun o singura data."""
	if _URMARIT_TRADUCERE[0]:
		return
	_URMARIT_TRADUCERE[0] = True
	try:
		from Components import HdsTraducereSubtitrari as T
		s = T.initConfig()
		for element in (s.pornit, s.limba):
			element.addNotifier(_traducereSchimbata, initial_call=False)
	except Exception as e:
		print("[HdsPisteLimbi] setarile traducerii nu se pot urmari: %s" % e)


def _traducereSchimbata(element=None):
	infobar = infobarActiv()
	if infobar is not None and hasattr(infobar, "subtitle_window"):
		try:
			aplicaSubtitrare(infobar, None)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea nu s-a putut alege dupa schimbarea traducerii: %s" % e)


def _subtitrareAutomata(session, ref):
	"""Pune singur subtitrarea când pornește un film (Components/HdsSubtitrariInternet/automat.py): daca optiunea e
	pornita, porneste ceasul de 10 s al unei singure incercari pe film; cu optiunea oprita (implicit) nu face nimic."""
	try:
		from Components.HdsSubtitrariInternet import automat
		automat.noteaza(session, _refText(ref))
	except Exception as e:
		print("[HdsPisteLimbi] subtitrarea automata: %s" % e.__class__.__name__)


def _filmSubtitrari(ref):
	"""Modulul Components.HdsSubtitrariFilm cand `ref` e un film redat din fisier (MKV, MP4, AVI, ...), altfel None
	(canal, inregistrare .ts, flux, sau modulul lipseste). Un film dintr-un loc din retea redat prin adresa
	(Components/HdsStocareRetea) e film, cu subtitrarile descarcate langa calea lui virtuala."""
	try:
		cale = _text(ref.getPath()) if ref is not None else u""
	except Exception:
		return None
	if not cale.startswith("/") and not cale.startswith("http"):
		return None
	try:
		from Components import HdsSubtitrariFilm
	except ImportError:
		return None
	except Exception as e:
		print("[HdsPisteLimbi] Components/HdsSubtitrariFilm.py nu se poate incarca: %s" % e)
		return None
	try:
		return HdsSubtitrariFilm if HdsSubtitrariFilm.esteFilm(cale) else None
	except Exception:
		return None


def _alegereStraina(infobar):
	"""VRT0712A: o subtitrare pusa (sau oprita) de oricine altcineva decat rotatia vorbirii (HdsVorbireTV.puneNativa,
	care tine HdsVorbire._alegere_nativa) nu mai e a rotatiei, chiar daca e aceeasi pista pe care o pusese ea (alegerea
	de la zap, de la un film care isi asteapta lista, reaplicarea dupa traducere): rotatia o tine."""
	import sys
	V = sys.modules.get("Components.HdsVorbire")
	if V is not None and getattr(V, "_alegere_nativa", False):
		return
	v = getattr(infobar, "hdsVorbire", None)
	if v is not None:
		v.ultima_auto = None


def _pune(infobar, dorita):
	"""Porneste subtitrarea dorita (tuplu) sau opreste orice subtitrare (None), prin proprietatile
	din InfoBarSubtitleSupport."""
	_alegereStraina(infobar)
	pornita = infobar.subtitles_enabled
	if dorita is None:
		if pornita:
			infobar.subtitles_enabled = False
		return
	if pornita and aceeasiSubtitrare(infobar.selected_subtitle, dorita):
		return
	if pornita:
		infobar.subtitles_enabled = False
	infobar.selected_subtitle = dorita
	infobar.subtitles_enabled = True


def infobarActiv(session=None):
	"""Ecranul InfoBar care primeste acum evenimentele serviciului (InfoBar, playerul de inregistrari,
	MediaPlayer), cel care are fereastra subtitrarilor."""
	try:
		from Components.ServiceEventTracker import ServiceEventTracker
		for ecran in reversed(ServiceEventTracker.InfoBarStack[:ServiceEventTracker.InfoBarStackSize]):
			if hasattr(ecran, "subtitle_window"):
				return ecran
	except Exception:
		pass
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance
	except Exception:
		return None


def noteazaAudio(session, index):
	"""Omul a ales de mana pista audio `index` pe serviciul care merge: se tine minte pe canal."""
	service = session.nav.getCurrentService()
	piste, curenta = pisteAudio(service)
	if not (0 <= index < len(piste)):
		return False
	ref = session.nav.getCurrentlyPlayingServiceReference()
	cheie = cheieCanal(ref)
	_ULTIMA["audio"] = {"cheie": cheie, "index": index, "motiv": "memorat"}
	_parteDupaPistaDeMana(service, ref, cheie, piste[index])
	if not cheie:
		return False
	return memorie().noteazaAudio(cheie, amprentaAudio(piste[index]))


def _parteDupaPistaDeMana(service, ref, cheie, pista):
	"""O pista obisnuita aleasa de om: partea pusa de alegerea automata la dual mono se scoate pe loc (una pusa
	de om ramane). La o pista dual mono aleasa de om partea nu se atinge: o alege omul."""
	if pista is None or _partiDualMono(pista.get("text")) is not None:
		return
	try:
		_puneCanalAudio(service, ref, CANAL_STEREO, cheie)
	except Exception as e:
		print("[HdsPisteLimbi] partea audio nu s-a putut pune: %s" % e)


def _subtitrariInternetTv():
	"""Modulul subtitrarilor de pe internet pe canal (Components/HdsSubtitrariInternet/tv.py), numai daca e deja
	incarcat: fara el nu e nimic tinut minte, deci nu se incarca degeaba la fiecare canal."""
	import sys
	return sys.modules.get("Components.HdsSubtitrariInternet.tv")


def _reiaSubtitrareaDeInternet(session):
	tv = _subtitrariInternetTv()
	if tv is None:
		return
	try:
		tv.reia(session)
	except Exception as e:
		print("[HdsPisteLimbi] subtitrarea de pe internet nu a revenit: %s" % e)


def esteFisierPeCanal(tuplu):
	"""Un fisier de subtitrare pus pe un serviciu DVB (canal sau inregistrare .ts) de Components/HdsSubtitrariInternet/
	tv.py: (2, 100 + i, ...). La un film din fisier aceleasi numere sunt fisierele de langa film (cine intreaba stie
	ca nu e un film)."""
	try:
		return bool(tuplu) and len(tuplu) > 1 and int(tuplu[0]) == 2 and int(tuplu[1]) >= 100
	except (TypeError, ValueError):
		return False


def noteazaSubtitrare(session, tuplu):
	"""Omul a pornit de mana subtitrarea `tuplu` (sau a oprit-o: None) pe serviciul care merge."""
	import sys
	owner = infobarActiv(session)
	if owner is not None:
		owner._hds_vorbire_manuala = owner._hds_vorbire_automata = None
	HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
	v = (HdsVorbireTV.activ() or HdsVorbireTV.nativa()) if HdsVorbireTV is not None else None
	if v:
		v.invalideazaNativa()
		# VRT0712A: the track chosen now is the person's, also when it is the one the speech rotation had put (the
		# remembered choice reaches the speech step only at the next read of the file, ~1 s)
		v.ultima_auto = None
		referinta = session.nav.getCurrentlyPlayingServiceReference()
		if tuplu is None:
			v.anulat = referinta.toString() if referinta is not None else ""
		v.opreste()
	ref = session.nav.getCurrentlyPlayingServiceReference()
	cheie = cheieCanal(ref)
	if cheie and esteFisierPeCanal(tuplu) and _filmSubtitrari(ref) is None:
		# subtitrarea de pe internet a unui film de pe canal nu e alegerea canalului: la urmatorul film de pe el nu
		# exista (lista canalului nu o mai are), deci nu se tine minte
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": tuple(tuplu), "motiv": "internet"}
		return False
	if ref is not None and not esteFisierPeCanal(tuplu) and _filmSubtitrari(ref) is None:
		# alta subtitrare (sau niciuna) aleasa de mana pe canal sau pe inregistrare: cea de pe internet nu mai revine la
		# intoarcere
		tv = _subtitrariInternetTv()
		if tv is not None:
			tv.uitaRef(ref)
	if tuplu:
		s = None
		for x in subtitrari(session.nav.getCurrentService()):
			if aceeasiSubtitrare(x["tuplu"], tuplu):
				s = x
				break
		if s is None:
			s = subtitrareDinTuplu(tuplu)
		amprenta = amprentaSubtitrare(s)
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": tuple(tuplu), "motiv": "memorat"}
	else:
		amprenta = OPRIT
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": None, "motiv": "memorat-oprit"}
	if not cheie:
		# un film din fisier nu are canal: alegerea se tine minte pe film (Components/HdsSubtitrariFilm.py)
		film = _filmSubtitrari(ref)
		if film is not None:
			try:
				return film.noteazaAlegere(session, tuple(tuplu) if tuplu else None)
			except Exception as e:
				print("[HdsPisteLimbi] alegerea la film nu s-a tinut minte: %s" % e)
				return False
	if not cheie or amprenta is None:
		return False
	return memorie().noteazaSubtitrare(cheie, amprenta)


def noteazaParteDeMana(session):
	"""Omul a schimbat partea audio (stanga, stereo, dreapta) pe serviciul care merge, din ecranul sunetului: pe
	canalul acesta alegerea automata nu o mai atinge, pana la „Uită”."""
	ref = session.nav.getCurrentlyPlayingServiceReference()
	return _tineParteDeMana(cheieCanal(ref), ref)


def alegeAudioDeMana(session, index):
	"""Pentru alte ecrane (pagina cu PID-uri): porneste pista `index` si o tine minte pe canal."""
	service = session.nav.getCurrentService()
	audio = service and service.audioTracks()
	if not audio:
		return False
	try:
		n = int(audio.getNumberOfTracks() or 0)
		curenta = int(audio.getCurrentTrack())
	except Exception:
		return False
	if not (0 <= index < n):
		return False
	if index != curenta:
		audio.selectTrack(index)
		_sunetDupaPista(service)
	noteazaAudio(session, index)
	return True


def alegeSubtitrareDeMana(session, tuplu, infobar=None):
	"""Pentru alte ecrane: porneste subtitrarea `tuplu` (din getSubtitleList) sau le opreste pe toate
	(None) si tine minte alegerea pe canal."""
	infobar = infobar or infobarActiv(session)
	if infobar is None or not hasattr(infobar, "subtitle_window"):
		return False
	_pune(infobar, tuple(tuplu) if tuplu else None)
	noteazaSubtitrare(session, tuplu)
	return True


def stareCanal(session):
	"""Pentru ecrane: ce e tinut minte pe canalul care merge, ultima alegere automata si partea audio („parte”:
	PARTE_DE_MANA daca omul a schimbat-o, partea pusa de alegerea automata, PARTE_UITATA sau None)."""
	ref = session.nav.getCurrentlyPlayingServiceReference()
	cheie = cheieCanal(ref)
	return {"cheie": cheie, "memorat": memorie().alegere(cheie) if cheie else {}, "ultima": ultimaAlegere(),
		"parte": _partePusa(cheie, ref)}


def numarAlegeri():
	"""Cate canale au ceva ales de mana: sunetul, subtitrarea sau partea audio."""
	return len(set(memorie().toate()) | memoriePartilor().deMana())


def uitaAlegeri(session=None, toate=False):
	"""Sterge alegerile de mana: ale canalului care merge (session) sau ale tuturor (toate=True); partea audio
	schimbata de om trece iar la alegerea automata. Intoarce cate canale s-au uitat."""
	if toate:
		alegeri, parti = set(memorie().toate()), memoriePartilor().deMana()
		uitate = set()
		if alegeri and memorie().uita(None):
			uitate |= alegeri
		if parti and memoriePartilor().uitaDeMana(None):
			uitate |= parti
		return len(uitate)
	if session is None:
		return 0
	return uitaCheie(cheieCanal(session.nav.getCurrentlyPlayingServiceReference()))


def uitaCheie(cheie):
	"""Pentru pagina web: uita alegerile de mana ale canalului `cheie` (si partea audio aleasa de mana). -> 0 sau 1"""
	if not cheie:
		return 0
	sterse = memorie().uita(cheie)
	parti = memoriePartilor().uitaDeMana(cheie)
	return 1 if (sterse or parti) else 0


def canaleCuAlegeri():
	"""Pentru pagina web: {cheie: {"a": ..., "s": ... sau OPRIT, "t": secunde, "parte_de_mana": True/False}}, pe
	toate canalele cu ceva ales de mana (sunet, subtitrare sau partea audio)."""
	canale = memorie().toate()
	deMana = memoriePartilor().deMana()
	for cheie in deMana:
		canale.setdefault(cheie, {"t": 0})
	for cheie, intrare in canale.items():
		intrare["parte_de_mana"] = cheie in deMana
	return canale


# ------------------------------------------------------------------ numele cerute de afisajul interactiv
# Afisajul interactiv al skinului (bara a doua, pagina cu PID-uri) cheama modulul cu aceste nume. Ele doar aleg si
# intorc rezultatul; redesenarea o cere afisajul.
# manual=True = alegere facuta de om: se tine minte pe canal pentru totdeauna (si None = fara subtitrare).

def _refServiciu(service):
	"""Referinta canalului pentru serviciul dat: din service.info(); daca lipseste, serviciul care merge."""
	ref = None
	try:
		from enigma import iServiceInformation, eServiceReference
		info = service and service.info()
		text = info and info.getInfoString(iServiceInformation.sServiceref)
		if text:
			ref = eServiceReference(text)
	except Exception:
		ref = None
	if ref is None:
		try:
			import NavigationInstance
			ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
		except Exception:
			ref = None
	return ref


def piste_audio(service):
	"""-> lista de {index, codec, limba, pid, pornita} (plus campurile formei comune: fel, text, limbi, descriere)."""
	piste, curenta = pisteAudio(service)
	for p in piste:
		p["codec"] = p["fel"]
		p["limba"] = numeLimba(p["limbi"][0]) if p["limbi"] else p["text"]
		p["pornita"] = p["index"] == curenta
	return piste


def alege_audio(service, index, manual=True):
	"""Porneste pista audio `index`; manual=True o tine minte pe canal. -> True/False"""
	audio = service and service.audioTracks()
	if not audio:
		return False
	try:
		n = int(audio.getNumberOfTracks() or 0)
		curenta = int(audio.getCurrentTrack())
	except Exception:
		return False
	if not (0 <= index < n):
		return False
	if index != curenta:
		audio.selectTrack(index)
		_sunetDupaPista(service)
	if manual:
		ref = _refServiciu(service)
		cheie = cheieCanal(ref)
		_ULTIMA["audio"] = {"cheie": cheie, "index": index, "motiv": "memorat"}
		piste = pisteAudio(service)[0]
		if index < len(piste):
			_parteDupaPistaDeMana(service, ref, cheie, piste[index])
			if cheie:
				memorie().noteazaAudio(cheie, amprentaAudio(piste[index]))
	return True


def alege_subtitrare(infobar, tuplu, manual=True):
	"""Porneste subtitrarea `tuplu` sau le opreste pe toate (None); manual=True tine minte pe canal. -> True/False"""
	if infobar is None or not hasattr(infobar, "subtitle_window"):
		return False
	_pune(infobar, tuple(tuplu) if tuplu else None)
	if manual:
		noteazaSubtitrare(infobar.session, tuplu)
	return True


def subtitrare_pornita(infobar):
	"""Tuplul subtitrarii pornite pe ecranul InfoBar, sau None."""
	try:
		if infobar is not None and infobar.subtitles_enabled and infobar.selected_subtitle:
			return tuple(infobar.selected_subtitle)
	except Exception:
		pass
	return None


def canal_audio(service):
	"""Canalul audio: 0 stanga, 1 stereo, 2 dreapta; None daca serviciul nu il are."""
	canal = service and service.audioChannel()
	if not canal:
		return None
	try:
		return int(canal.getCurrentChannel())
	except Exception:
		return None


def alege_canal_audio(service, n, manual=True):
	"""Pune canalul audio (0 stanga, 1 stereo, 2 dreapta); manual=True: alegere facuta de om, alegerea automata nu
	o mai atinge pe canalul acesta, pana la „Uită”. -> True/False"""
	if isinstance(n, bool) or n not in (0, 1, 2) or not _selecteazaParte(service, n):
		return False
	if manual:
		ref = _refServiciu(service)
		_tineParteDeMana(cheieCanal(ref), ref)
	return True


def reaplicaAcum(session):
	"""Dupa o schimbare in setari: aplica pe loc memoria si preferintele pe canalul care merge."""
	try:
		aplicaAudio(session, None)
	except Exception as e:
		print("[HdsPisteLimbi] sunetul nu s-a putut alege acum: %s" % e)
	infobar = infobarActiv(session)
	if infobar is not None and hasattr(infobar, "subtitle_window"):
		try:
			aplicaSubtitrare(infobar, None)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea nu s-a putut alege acum: %s" % e)
