# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only

"""Jurnal mic al iesirii interfetei, cu parolele (si contul din adresele de flux IPTV) ascunse inainte sa ajunga pe disc,
ca in 0.7.7: jurnalul pleaca spre echipa sau il pune omul pe forum. In 0.7.8 si 0.7.9 erau in clar (REGULA 0); puse la loc
in 0.8.0 (Eduard, 24.11.2026 11:39).

Eduard, 12.11.2026 19:17 si 19:19 („eu am spus sa fie tot, tot, tot”; „FARA PAROLE, ATAT”): jurnalul de pe receptor
pastreaza tot (randurile modulelor de acces, ECM, utilizatorii, adresele, MAC-urile, caile), numai parolele devin ***
(Components/HdsAsistentaControl.mascheazaParole). Inainte treceau aici si curata() din HdsBetaTester si
faraDatePersonale() din HdsDiagnostic; ele raman la plecare, pe drumurile care ies din receptor (pachetele testerilor,
codurile QR, rapoartele de pe forum), deci ce iese public nu se schimba.

Costul ramane mic si cand un plugin scrie mult (raportul 388460, 0.7.3: firul lua 16% dintr-un nucleu pe SF8008 cat
JediMakerXtream isi reimprospata buchetele). Fiecare rand trece prin filtrul parolelor (pana la 12.11.2026 erau patru
filtre, ~70-90 us pe rand pe PC, de cateva ori mai mult pe receptor), deci:
- rezultatul filtrelor se tine minte pentru randurile care se repeta (68-88% din randurile jurnalelor reale);
- filtrele au un buget de timp (in medie BUGET_PROCENT dintr-un nucleu, cu o rafala de BUGET_RAFALA secunde). Peste el,
  randurile obisnuite se numara si se sar, iar in locul lor se scrie „N randuri sarite”; randurile de eroare (si blocul
  Traceback) trec in continuare prin toate filtrele, cu o rezerva proprie (BUGET_REZERVA), ca nici ele sa nu poata
  tine firul ocupat la nesfarsit.

Randurile scrise cate unul pe canal sau pe eveniment (EPG, 0.7.7, asistenta 058499: importul EPGImport scria cate un rand
pe fiecare canal necunoscut si pe fiecare eveniment respins, iar verificarea canalelor 2 x 10.431 de randuri in 9 s, deci
2 MB si jurnalul rotit, cu dovezile de dinainte pierdute) se strang intr-un rezumat (RANDURI_REZUMATE): primul rand al
unei rafale se scrie ca atare, urmatoarele se numara fara filtre si valorile lor se tin minte; la sfarsitul rafalei
(REZUMAT_LINISTE secunde fara alt rand de acelasi fel, un rand al importului care incepe cu HOTARE_REZUMAT, oprirea) se
scrie un rand cu numarul, intervalul si TOATE valorile (numele canalelor, referintele; lista lunga continua pe randurile
urmatoare), trecut prin filtrul parolelor. La felurile cu exemple (mesajele evenimentelor respinse) se tine numarul pe
fiecare mesaj diferit, primele REZUMAT_EXEMPLE. Ecranul pluginului (inelul lui de 8 KB) nu se schimba.
"""

import atexit
import errno
import os
import re
import stat
import threading
import time
from functools import lru_cache


CALE_JURNAL = "/home/root/logs/hds-interfata.log"
MAX_OCTETI = 2 * 1024 * 1024
MAX_RAND = 16 * 1024
GRUP_OCTETI = 64 * 1024
INTERVAL = 5.0
# Bugetul filtrelor: cat timp de filtrare se aduna pe secunda (0.03 = 3% dintr-un nucleu), cat se poate strange cand
# jurnalul e linistit (o rafala: pornirea, un zap, o scanare scurta) si cat mai pot lua, peste el, randurile de eroare.
# Rafala de 3 s: pe receptor (Viper 4K V20, acelasi cip ca SF8008) un rand costa ~3,6 ms, de 40-50 de ori cel de pe PC
# (masurat pe receptorul de proba: modulul vechi lua 36,5% dintr-un nucleu la 100 de randuri pe secunda). Reluate cu filtrele de 50 de
# ori mai scumpe, jurnalele reale (si cu o pornire) trec cu 3 s fara niciun rand sarit; cu 2 s sareau 12-280 de randuri.
BUGET_PROCENT = 0.03
BUGET_RAFALA = 3.0
BUGET_REZERVA = 0.5
# Rezultatul filtrelor tinut minte: atatea randuri, numai cele scurte (un rand de 16 KiB nu ocupa memoria).
CACHE_RANDURI = 1024
CACHE_LUNGIME = 512
# Un bloc Traceback se pastreaza pana la primul rand neindentat, dar nu mai mult de atatea randuri.
BLOC_MAXIM = 200
_CITIRE = 64 * 1024
# Asteptarea dintre citiri cand teava e goala: 0,25 s de obicei. Dupa o citire mare (un val: peste un sfert de teava),
# citirile se fac la 20 ms cat tine valul (si inca 0,5 s dupa), altfel teava de 64 KiB se umple in asteptare si
# scriitorii pierd randuri, si pe cele de eroare. Valul tine cat vin macar 4 KiB intre doua citiri (~200 KiB/s); cateva
# randuri rare dupa el nu il tin pornit, deci in mers obisnuit (cativa KiB pe secunda) ramane 0,25 s.
PAUZA = 0.25
VAL_OCTETI = 16 * 1024
VAL_TINE = 4 * 1024
VAL_PAUZA = 0.02
VAL_ASTEPTARI = 25
_ACTIV = None
_LACAT = threading.Lock()
_CONTROALE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f]")
# Inceputul unei stive: Traceback-ul Python si firele scrise de faulthandler („Current thread 0x... (most recent call
# first):”).
_STIVA = b"most recent call"
# Cuvintele de eroare: aceleasi ca in HdsBetaTester._CUVINTE_EROARE (cine alege jurnalele de trimis), plus stiva.
_EROARE_REZERVA = r"eroare|esec|eșec|error|fail|cazut|căzut|blocat|timeout|traceback|exception"
TEXT_SARITE = "[HdsJurnalInterfata] %d randuri sarite (prea multe pe secunda, erorile raman)"
# Some weather converters print their disabled state twice every second.
# Keep the first state and periodic counts; errors still pass immediately.
METEO_DEPANARE = (b"[TheWeather] DEBUG ", b"[TheWeather] current_dialog = ")
METEO_INTERVAL = 60.0
# Rezumatul randurilor scrise cate unul pe canal sau pe eveniment (vezi capul fisierului). Inceputul randului si felul:
# "nume" = se scriu toate valorile, in ordine (numele canalelor, referintele); "exemple" = numarul pe fiecare mesaj
# diferit, primele REZUMAT_EXEMPLE, si cate alte mesaje au mai fost. Textele sunt ale EPGImport (OE-Alliance XMLTV-Import,
# plugin.py, EPGConfig.py, xmltvconverter.py) si ale imaginii (Navigation.py, lib/nav/core.cpp); daca pluginul le
# schimba, randurile trec ca pana acum, unul cate unul.
RANDURI_REZUMATE = (
	(METEO_DEPANARE[0], "exemple"),
	(METEO_DEPANARE[1], "exemple"),
	(b"[XMLTVConverter] Unknown channel: ", "nume"),
	(b"Serviceref not in bouquets: ", "nume"),
	(b"Serviceref is in ignore list:", "nume"),
	(b"Invalid serviceref string: ", "nume"),
	(b"record returned non-zero (simulat): ", "nume"),
	(b"[EPGImport] INFO : skipping ", "nume"),
	(b"[XMLTVConverter] Skipping event with invalid timing: ", "exemple"),
	(b"[XMLTVConverter] Skipping bad start/stop time: ", "exemple"),
	(b"[XMLTVConverter] Invalid duration format: ", "exemple"),
	(b"[XMLTVConverter] parsing event error: ", "exemple"),
	(b"[XMLTVConverter] get_time_utc error: ", "exemple"),
	(b"[XMLTVConverter] get_xml_string error", "exemple"),
	(b"[XMLTVConverter] get_xml_rating_string error", "exemple"),
	# verificarea canalelor prin inregistrari simulate: din 0.7.7 C++ nu mai scrie randul la cele reusite; ramane aici
	# pentru orice alta rafala (o inregistrare adevarata scrie un singur rand, care trece ca atare)
	(b"record: ", "exemple"),
)
# Un rand care incepe asa (sursa urmatoare, sfarsitul citirii unei surse, sfarsitul importului) scrie intai rezumatele
# adunate, deci rezumatul ramane langa sursa lui, nu dupa ea.
HOTARE_REZUMAT = (b"[EPGImport]",)
REZUMAT_LINISTE = 2.0
REZUMAT_LUNGIME = 4000
REZUMAT_VALORI = 16 * 1024
REZUMAT_EXEMPLE = 20
TEXT_REZUMAT = "[HdsJurnalInterfata] \"%s\" inca %d (%s-%sZ): %s"
TEXT_REZUMAT_CONTINUARE = "[HdsJurnalInterfata] \"%s\" (continuare): %s"
TEXT_ALTE_MESAJE = "alte %d mesaje diferite"
# FIRUL NU SE MAI OPRESTE (asistenta AS351, 02.12.2026, GigaBlue TRIO 4K, 0.8.0): jurnalul s-a oprit la 21:52:38Z, cu
# interfata vie; iesirea enigma2 mergea tot in teava, dar nimeni n-o mai citea (o exceptie care nu era OSError omora firul
# pe tacute, prin except-ul din _ruleaza; sau o scriere pe disc esuata arunca grupul de randuri fara urma). Acum:
# - un rand care arunca o exceptie se sare singur (randul de dupa merge), cu un rand de jurnal care spune felul si locul
#   (numai numele exceptiei si linia din acest fisier: nimic din textul randului, deci nicio parola);
# - o eroare in afara randurilor (verificarea, pauza) nu opreste bucla; dupa CADERI_RAFALA caderi in CADERI_FEREASTRA_S
#   secunde bucla asteapta CADERI_PAUZA_S, ca o greseala care se repeta sa nu tina procesorul;
# - o scriere esuata pastreaza randurile in memorie (cel mult PASTRATE_OCTETI) si le scrie la urmatoarea scriere buna,
#   cu un rand despre ce s-a intamplat; un nume de jurnal care nu mai e fisier obisnuit (legatura, alt fel de fisier) se
#   muta deoparte (.strain) si se incepe un jurnal nou; dosarul lipsa se face din nou;
# - paza (asigura, chemata de bataia paznicului, Components/HdsPaznic.py, la 10 s): firul mort se reporneste pe aceeasi
#   teava, iar un fir care sta de FIR_BLOCAT_S intr-un apel lasa in jurnalul paznicului unde sta (fisierul, linia).
CADERI_RAFALA = 20
CADERI_FEREASTRA_S = 10.0
CADERI_PAUZA_S = 1.0
PASTRATE_OCTETI = 256 * 1024
FIR_BLOCAT_S = 60.0
TEXT_RAND_CAZUT = "[HdsJurnalInterfata] un rand nu s-a putut scrie (%s, %s); firul merge mai departe (%d de la pornire)"
TEXT_FIR_CAZUT = "[HdsJurnalInterfata] eroare in firul jurnalului (%s, %s); firul merge mai departe (%d de la pornire)"
TEXT_SCRIERI_ESUATE = "[HdsJurnalInterfata] jurnalul nu s-a putut scrie de la %sZ (%s, %d incercari); %s"
TEXT_PASTRATE = "randurile au fost pastrate si sunt scrise acum"
TEXT_PIERDUTE = "%d octeti mai vechi s-au pierdut (memoria de rezerva era plina), restul e scris acum"
TEXT_STRAIN = "[HdsJurnalInterfata] %s nu era un fisier obisnuit (%s): mutat in %s, jurnal nou"
TEXT_FIR_REPORNIT = "[HdsJurnalInterfata] firul jurnalului era oprit (%s): pornit din nou pe aceeasi teava"


def _locul(e):
	"""Felul exceptiei si locul ei (fisierul si linia celui mai adanc cadru), fara mesajul ei (poate avea textul unui
	rand, deci o parola)."""
	tb = getattr(e, "__traceback__", None)
	loc = "?"
	while tb is not None:
		loc = "%s:%d" % (os.path.basename(tb.tb_frame.f_code.co_filename), tb.tb_lineno)
		tb = tb.tb_next
	return type(e).__name__, loc


def _cuvinteEroare():
	"""Cuvintele de eroare ca octeti cu litere mici. Cautarea se face pe octeti, inainte de filtre, si trebuie sa coste
	foarte putin: pe textul cu litere mici (bytes.lower) cu find pe fiecare cuvant, de ~15 ori mai repede decat o
	expresie cu re.I (masurat pe PC: 4,5 ms/MiB fata de 65 ms/MiB)."""
	cuvinte = _EROARE_REZERVA.split("|")
	try:
		from Components.HdsBetaTester import _CUVINTE_EROARE
		alese = _CUVINTE_EROARE.pattern.split("|")
		# numai daca expresia e o simpla insiruire de cuvinte (altfel lista de mai sus)
		if alese and all(c and re.escape(c) == c for c in alese):
			cuvinte = alese
	except Exception:
		pass
	return tuple(sorted(set(c.lower().encode("utf-8") for c in cuvinte) | {_STIVA}))


def _oraUtc(secunde):
	return time.strftime("%H:%M:%S", time.gmtime(secunde))


class JurnalStrain(OSError):
	"""Numele jurnalului nu e un fisier obisnuit cu o singura legatura (goleste il muta deoparte)."""


class _Rezumat(object):
	"""O rafala de randuri de acelasi fel (un inceput din RANDURI_REZUMATE): numarul, intervalul si valorile, pana la
	scriere."""

	def __init__(self, inceput, fel, acum, perete):
		self.inceput = inceput
		self.fel = fel
		self.eticheta = inceput.decode("utf-8", "replace").strip()
		self.ultim = acum
		self.raportat = acum
		self.goleste(perete)

	def goleste(self, perete):
		self.n = 0
		self.de_la = self.pana_la = perete
		self.valori = []
		self.mesaje = {}
		self.alte = 0
		self.octeti = 0

	def adauga(self, valoare, acum, perete):
		if not self.n:
			self.de_la = perete
		self.n += 1
		self.ultim = acum
		self.pana_la = perete
		if self.fel == "nume":
			self.valori.append(valoare)
			self.octeti += len(valoare) + 2
		elif valoare in self.mesaje:
			self.mesaje[valoare] += 1
		elif len(self.mesaje) < REZUMAT_EXEMPLE:
			self.mesaje[valoare] = 1
			self.octeti += len(valoare) + 2
		else:
			self.alte += 1

	def randuri(self):
		"""Randurile de scris pentru ce s-a strans de la scrierea dinainte ([] cand n-a venit nimic dupa primul rand)."""
		if not self.n:
			return []
		if self.fel == "nume":
			bucati = list(self.valori)
		else:
			bucati = [m if k == 1 else "%s (x%d)" % (m, k) for m, k in self.mesaje.items()]
			if self.alte:
				bucati.append(TEXT_ALTE_MESAJE % self.alte)
		rez = []
		curent = []
		lungime = 0
		for b in bucati:
			if curent and lungime + len(b) + 2 > REZUMAT_LUNGIME:
				rez.append(", ".join(curent))
				curent, lungime = [], 0
			curent.append(b)
			lungime += len(b) + 2
		if curent or not rez:
			rez.append(", ".join(curent))
		cap = TEXT_REZUMAT % (self.eticheta, self.n, _oraUtc(self.de_la), _oraUtc(self.pana_la), rez[0])
		return [cap] + [TEXT_REZUMAT_CONTINUARE % (self.eticheta, r) for r in rez[1:]]


class Jurnal:

	def __init__(self, cale=CALE_JURNAL, maxim=MAX_OCTETI,
			interval=INTERVAL, grup=GRUP_OCTETI, procent=BUGET_PROCENT,
			rafala=BUGET_RAFALA, rezerva=BUGET_REZERVA, ceas=None, procesor=None, perete=None):
		# Fara filtrul parolelor nu se pastreaza niciun text brut (importul cade, jurnalul nu porneste).
		from Components.HdsAsistentaControl import mascheazaParole
		self._filtre = (mascheazaParole,)
		# MSK0212B: masca depinde si de sursele IPTV din setari; generatia lor intra in cheia cache-ului
		try:
			from Components.HdsAsistentaControl import generatieSurse
		except ImportError:
			generatieSurse = None
		self._generatie = generatieSurse or (lambda: 0)
		self._cuvinte = _cuvinteEroare()
		self._eroare = re.compile(b"|".join(re.escape(c) for c in self._cuvinte))
		# Filtrele sunt functii pure: acelasi rand (si aceeasi generatie a surselor) da acelasi rezultat. O exceptie nu se
		# tine minte.
		self._filtreazaCache = lru_cache(maxsize=CACHE_RANDURI)(self._filtreazaPeGeneratie)
		self.cale = cale
		self.maxim = max(64, min(MAX_OCTETI, int(maxim)))
		self.grup = max(64, min(self.maxim, int(grup)))
		self.interval = max(0.01, float(interval))
		self.procent = max(0.001, float(procent))
		self.rafala = max(0.001, float(rafala))
		self.rezerva = max(0.0, float(rezerva))
		# Bugetul creste cu timpul trecut (ceas) si scade cu timpul de procesor al firului cat filtreaza (procesor). Nu
		# cu timpul trecut: cat firul asteapta GIL-ul dupa firul interfetei, nu consuma nimic din nucleu.
		self._ceas = ceas or time.monotonic
		self._procesor = procesor or getattr(time, "thread_time", None) or time.perf_counter
		self._buget = self.rafala
		self._ultim_buget = self._ceas()
		# rezumatele randurilor pe canal sau pe eveniment (RANDURI_REZUMATE): inceputul -> _Rezumat; ora din perete
		self._perete = perete or time.time
		self._rezumate = {}
		self._prefixe = tuple(p for p, _fel in RANDURI_REZUMATE) + tuple(HOTARE_REZUMAT)
		self._sarite = 0
		self._sarite_de_la = None
		self._bloc = 0
		self._ora_sec = None
		self._ora = ""
		self._rand = bytearray()
		self._prea_lung = False
		self._grup = bytearray()
		self._ultima_scriere = time.monotonic()
		# FIRUL NU SE MAI OPRESTE (sus): randurile cazute, randurile nescrise pastrate si scrierile esuate
		self.caderi = 0
		self._pastrate = bytearray()
		self._pierdute = 0
		self._esec = None                # (ora de perete a primei scrieri esuate, felul erorii, incercari)
		os.makedirs(os.path.dirname(os.path.abspath(cale)), mode=0o700, exist_ok=True)
		for nume in (cale, cale + ".1", cale + ".2"):
			try:
				st = os.lstat(nume)
			except FileNotFoundError:
				continue
			if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
				raise OSError("jurnalul nu este un fisier obisnuit")
			if st.st_size > self.maxim:
				os.unlink(nume)
			else:
				os.chmod(nume, 0o600)
		fd = self._deschide()
		os.close(fd)
		self._ultima_scriere = time.monotonic()

	def _deschide(self):
		semne = (os.O_WRONLY | os.O_CREAT | os.O_APPEND
			| getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
		fd = os.open(self.cale, semne, 0o600)
		st = os.fstat(fd)
		if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
			os.close(fd)
			raise JurnalStrain("nu e fisier obisnuit" if not stat.S_ISREG(st.st_mode) else
				"%d legaturi" % st.st_nlink)
		return fd

	def _adauga(self, text):
		acum = int(time.time())
		if acum != self._ora_sec:
			self._ora_sec = acum
			self._ora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(acum))
		for rand in text.splitlines():
			date = (self._ora + " " + rand + "\n").encode("utf-8", "replace")
			if len(date) > self.grup:
				# Taierea se face numai dupa mascare si la granita UTF-8.
				date = date[:self.grup - 1].decode("utf-8", "ignore").encode("utf-8") + b"\n"
			if len(self._grup) + len(date) > self.grup:
				self.goleste()
			self._grup.extend(date)
			if len(self._grup) >= self.grup:
				self.goleste()

	def _filtreaza(self, text):
		# self._filtre se citeste la fiecare chemare (probele il schimba dupa pornire)
		for filtru in self._filtre:
			text = filtru(text)
		return text

	def _filtreazaPeGeneratie(self, text, _generatie):
		return self._filtreaza(text)

	def _reumple(self):
		acum = self._ceas()
		if acum > self._ultim_buget:
			self._buget = min(self.rafala, self._buget + (acum - self._ultim_buget) * self.procent)
		self._ultim_buget = acum

	def _faraBuget(self):
		"""Bugetul randurilor obisnuite e gol (cele de eroare mai au rezerva)."""
		self._reumple()
		return self._buget <= 0

	def _scrieSarite(self):
		if self._sarite:
			n = self._sarite
			self._sarite = 0
			self._sarite_de_la = None
			self._adauga(TEXT_SARITE % n)

	def _sare(self, n=1):
		if not self._sarite:
			self._sarite_de_la = time.monotonic()
		self._sarite += n

	def _deStiva(self, rand):
		"""Randul e dintr-o stiva (Traceback, faulthandler): inceputul ei, randurile indentate de dupa si primul rand
		neindentat, care o inchide (tipul exceptiei, „ValueError: ...”). Starea se tine la fiecare rand, si cand bugetul
		ajunge, ca o stiva inceputa sa se pastreze intreaga daca bugetul se termina la jumatatea ei."""
		if self._bloc:
			if rand[:1] in (b" ", b"\t"):
				self._bloc -= 1
				return True
			self._bloc = BLOC_MAXIM if _STIVA in rand else 0
			return True
		if _STIVA in rand:
			self._bloc = BLOC_MAXIM
			return True
		return False

	def _rezuma(self, rand):
		"""True cand randul s-a numarat intr-un rezumat (nu se scrie acum). Primul rand al unei rafale se scrie ca atare;
		un rand de hotar (HOTARE_REZUMAT) scrie intai rezumatele adunate si se scrie si el. In mijlocul unei stive nimic
		nu se rezuma."""
		if self._bloc or not rand.startswith(self._prefixe):
			return False
		for inceput, fel in RANDURI_REZUMATE:
			if rand.startswith(inceput):
				break
		else:
			self._scrieRezumate()
			return False
		if inceput in METEO_DEPANARE and self._eroare.search(rand.lower()):
			return False
		acum = self._ceas()
		r = self._rezumate.get(inceput)
		if r is None:
			self._rezumate[inceput] = _Rezumat(inceput, fel, acum, self._perete())
			return False
		# valoarea intreaga (randul are deja cel mult MAX_RAND): o taiere aici, inainte de filtrul parolelor, ar putea rupe
		# o parola in doua si ar lasa-o pe disc (taierea se face numai dupa mascare)
		valoare = _CONTROALE.sub("", bytes(rand[len(inceput):]).decode("utf-8", "replace")).strip()
		r.adauga(valoare, acum, self._perete())
		if r.octeti >= REZUMAT_VALORI or (inceput in METEO_DEPANARE and acum - r.raportat >= METEO_INTERVAL):
			# memoria ramane mica si la o rafala foarte lunga: ce s-a strans se scrie acum, rafala continua
			self._scrieRezumat(r)
		return True

	def _scrieRezumat(self, r):
		randuri = r.randuri()
		r.goleste(self._perete())
		r.raportat = self._ceas()
		for text in randuri:
			try:
				text = self._filtreaza(text)
			except Exception:
				# O eroare de filtru nu permite salvarea randului brut.
				continue
			if text:
				self._adauga(text)

	def _scrieRezumate(self, liniste=None):
		"""Scrie rezumatele adunate: toate, sau (liniste) numai pe cele fara rand nou de atatea secunde."""
		if not self._rezumate:
			return
		acum = self._ceas()
		for inceput, r in list(self._rezumate.items()):
			if liniste is None or acum - r.ultim >= liniste:
				del self._rezumate[inceput]
				self._scrieRezumat(r)

	def _randIntreg(self):
		if self._prea_lung:
			self._adauga("[HdsJurnalInterfata] rand prea lung omis")
		elif self._rezuma(self._rand):
			pass
		else:
			de_eroare = self._deStiva(self._rand)
			self._reumple()
			if not de_eroare and self._buget <= 0:
				# cuvintele de eroare se cauta numai cand bugetul obisnuit s-a terminat
				de_eroare = self._eroare.search(self._rand.lower()) is not None
			if self._buget > (-self.rezerva if de_eroare else 0):
				self._scrieSarite()
				inceput = self._procesor()
				text = _CONTROALE.sub("", self._rand.decode("utf-8", "replace"))
				try:
					if len(text) <= CACHE_LUNGIME:
						text = self._filtreazaCache(text, self._generatie())
					else:
						text = self._filtreaza(text)
					if text:
						self._adauga(text)
				except Exception:
					# O eroare de filtru nu permite salvarea randului brut.
					pass
				self._buget -= max(0.0, self._procesor() - inceput)
			else:
				self._sare()
		self._rand.clear()
		self._prea_lung = False

	def _litereMici(self, date):
		return date.lower()

	def _primaEroare(self, jos, urm, inceput, sfarsit):
		"""Pozitia primului cuvant de eroare din jos[inceput:sfarsit] (bucata cu litere mici), sau -1. `urm` tine pentru
		fiecare cuvant urmatoarea lui pozitie (-1: nu mai apare pana la sfarsit), ca bucata sa se cerceteze o singura data
		si cand fiecare rand are un cuvant de eroare (fara asta, fiecare rand ar cauta din nou tot restul bucatii)."""
		prima = -1
		for c in self._cuvinte:
			p = urm.get(c)
			if p is None or 0 <= p < inceput:
				p = urm[c] = jos.find(c, inceput, sfarsit)
			if p >= 0 and (prima < 0 or p < prima):
				prima = p
		return prima

	def primeste(self, date):
		"""Bucati de octeti; un rand prea lung se omite pana la capat."""
		inceput = 0
		jos = urm = None
		while inceput < len(date):
			sfarsit = date.find(b"\n", inceput)
			capat = len(date) if sfarsit < 0 else sfarsit
			if not self._prea_lung:
				if len(self._rand) + capat - inceput > MAX_RAND:
					self._rand.clear()
					self._prea_lung = True
				else:
					self._rand.extend(date[inceput:capat])
			if sfarsit < 0:
				break
			try:
				self._randIntreg()
			except Exception as e:
				# FIRUL NU SE MAI OPRESTE (sus): numai randul acesta se pierde, cu un rand care spune de ce
				self.randCazut(e)
			inceput = sfarsit + 1
			if inceput < len(date) and not self._bloc and self._faraBuget():
				# Fara buget: randurile complete pana la primul cuvant de eroare se sar dintr-o singura cautare.
				ultim = date.rfind(b"\n", inceput)
				if ultim >= inceput:
					if self._buget <= -self.rezerva:
						# nici randurile de eroare nu mai au loc: toate randurile complete se numara, fara cautare
						p = -1
					else:
						if jos is None:
							jos, urm = self._litereMici(date), {}
						p = self._primaEroare(jos, urm, inceput, ultim + 1)
					sari = ultim + 1 if p < 0 else date.rfind(b"\n", inceput, p) + 1
					if sari > inceput:
						self._sare(date.count(b"\n", inceput, sari))
						inceput = sari

	def reseteaza(self):
		"""Randul inceput si starea stivei se uita (dupa o eroare): randul urmator incepe curat."""
		self._rand.clear()
		self._prea_lung = False
		self._bloc = 0

	def noteaza(self, text):
		"""Un rand al modulului (fara filtre: textul e al nostru), scris ca orice rand. Nu arunca."""
		try:
			self._adauga(text)
		except Exception:
			pass

	def randCazut(self, e, text=TEXT_RAND_CAZUT):
		"""Un rand (sau un pas al firului) a aruncat o exceptie: starea randului se uita, iar in jurnal ramane felul si
		locul (fara textul randului)."""
		self.caderi += 1
		self.reseteaza()
		fel, loc = _locul(e)
		self.noteaza(text % (fel, loc, self.caderi))

	def verifica(self):
		# Un val lung de randuri sarite se spune macar o data la INTERVAL, nu abia la sfarsitul lui.
		if self._sarite and time.monotonic() - self._sarite_de_la >= self.interval:
			self._scrieSarite()
		# rafalele terminate (REZUMAT_LINISTE secunde fara rand nou de acelasi fel) isi scriu rezumatul
		self._scrieRezumate(REZUMAT_LINISTE)
		if self._grup and time.monotonic() - self._ultima_scriere >= self.interval:
			self.goleste()

	def _randDirect(self, text):
		"""Un rand al modulului ca octeti, cu ora de acum (scris direct, in afara grupului)."""
		ora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(time.time())))
		return (ora + " " + text + "\n").encode("utf-8", "replace")

	def _deschideSauRepara(self):
		"""_deschide, iar cand nu merge: dosarul lipsa se face din nou; un nume care nu mai e fisier obisnuit (legatura,
		alt fel de fisier) se muta deoparte (.strain), iar jurnalul incepe din nou. -> (fd, rand de spus sau None)."""
		try:
			return self._deschide(), None
		except JurnalStrain as e:
			motiv = str(e)
		except FileNotFoundError:
			os.makedirs(os.path.dirname(os.path.abspath(self.cale)), mode=0o700, exist_ok=True)
			return self._deschide(), None
		except OSError as e:
			if e.errno != getattr(errno, "ELOOP", None):
				raise
			motiv = "legatura simbolica"
		deoparte = self.cale + ".strain"
		os.replace(self.cale, deoparte)
		return self._deschide(), TEXT_STRAIN % (os.path.basename(self.cale), motiv, os.path.basename(deoparte))

	def goleste(self):
		if not self._grup and not self._pastrate:
			return
		date = bytes(self._pastrate) + bytes(self._grup)
		self._pastrate.clear()
		self._grup.clear()
		self._ultima_scriere = time.monotonic()
		inainte = b""
		fd = None
		try:
			fd, strain = self._deschideSauRepara()
			if strain:
				inainte += self._randDirect(strain)
			if self._esec is not None:
				# FIRUL NU SE MAI OPRESTE (sus): ce s-a intamplat cat nu s-a putut scrie, inaintea randurilor pastrate
				de_la, fel, incercari = self._esec
				ce = TEXT_PIERDUTE % self._pierdute if self._pierdute else TEXT_PASTRATE
				inainte += self._randDirect(TEXT_SCRIERI_ESUATE % (_oraUtc(de_la), fel, incercari, ce))
			date = inainte + date
			if os.fstat(fd).st_size + len(date) > self.maxim:
				os.close(fd)
				fd = None
				if os.path.lexists(self.cale + ".1"):
					os.replace(self.cale + ".1", self.cale + ".2")
				os.replace(self.cale, self.cale + ".1")
				fd = self._deschide()
			pozitie = 0
			while pozitie < len(date):
				n = os.write(fd, date[pozitie:])
				if n <= 0:
					break
				pozitie += n
			date = date[pozitie:]
			if not date:
				self._esec = None
				self._pierdute = 0
		except OSError as e:
			# Discul plin (sau alta eroare) nu opreste citirea: randurile raman in memorie, cel mult PASTRATE_OCTETI (cele
			# mai vechi pleaca primele), si se scriu la urmatoarea scriere buna, cu un rand despre pauza (FIRUL NU SE MAI
			# OPRESTE, sus). Randul despre pauza se face din nou atunci, deci nu se pastreaza aici.
			if inainte and date.startswith(inainte):
				date = date[len(inainte):]
			fel = errno.errorcode.get(e.errno, None) if e.errno is not None else None
			fel = fel or type(e).__name__
			if self._esec is None:
				self._esec = (time.time(), fel, 1)
			else:
				self._esec = (self._esec[0], fel, self._esec[2] + 1)
		finally:
			if fd is not None:
				try:
					os.close(fd)
				except OSError:
					pass
		if date:
			if len(date) > PASTRATE_OCTETI:
				taiat = len(date) - PASTRATE_OCTETI
				# la granita unui rand, ca jurnalul sa nu inceapa cu o jumatate de rand
				rand = date.find(b"\n", taiat)
				taiat = len(date) if rand < 0 else rand + 1
				self._pierdute += taiat
				date = date[taiat:]
			self._pastrate.extend(date)

	def incheie(self):
		if self._rand or self._prea_lung:
			self._randIntreg()
		self._scrieSarite()
		self._scrieRezumate()
		self.goleste()


class _Captura:

	def __init__(self, jurnal, citire, salvate):
		self.jurnal = jurnal
		self.citire = citire
		self.salvate = salvate
		self.stop = threading.Event()
		self._val = 0
		# paza (asigura): ceasul monoton al ultimului pas al buclei, caderile recente si cate porniri din nou
		self.bataie = time.monotonic()
		self._caderi = []
		self.reporniri = 0
		self.ultima_cadere = None        # (felul, locul) ultimei exceptii prinse in bucla
		self._blocat_spus = False
		self.fir = self._firNou()

	def _firNou(self):
		return threading.Thread(target=self._ruleaza, name="HdsJurnalInterfata", daemon=True)

	def _citeste(self):
		try:
			date = os.read(self.citire, _CITIRE)
		except (OSError, ValueError):
			return 0
		if date:
			# primeste prinde singura exceptiile fiecarui rand (FIRUL NU SE MAI OPRESTE, sus)
			self.jurnal.primeste(date)
		return len(date)

	def _cazut(self, e):
		"""O exceptie in bucla, in afara randurilor: un rand in jurnal si bucla merge mai departe. -> pauza de facut
		(CADERI_PAUZA_S cand caderile vin in rafala, altfel PAUZA)."""
		acum = time.monotonic()
		self.ultima_cadere = _locul(e)
		self.jurnal.randCazut(e, TEXT_FIR_CAZUT)
		self._caderi = [t for t in self._caderi if acum - t < CADERI_FEREASTRA_S] + [acum]
		return CADERI_PAUZA_S if len(self._caderi) >= CADERI_RAFALA else PAUZA

	def asigura(self):
		"""Paza firului (bataia paznicului, pe firul principal, la ~10 s). Firul mort (orice motiv) porneste din nou pe
		aceeasi teava, cu un rand in jurnal; un fir care sta de FIR_BLOCAT_S intr-un apel (scrierea pe disc, de pilda) nu
		se dubleaza (doi scriitori pe acelasi jurnal), dar se spune o data unde sta. -> textul pentru jurnalul paznicului
		cand a fost ceva de facut sau de spus, altfel None."""
		if self.stop.is_set():
			return None
		if not self.fir.is_alive():
			motiv = "%s, %s" % self.ultima_cadere if self.ultima_cadere else "fara exceptie prinsa"
			self.reporniri += 1
			self.jurnal.reseteaza()
			self.jurnal.noteaza(TEXT_FIR_REPORNIT % motiv)
			self.bataie = time.monotonic()
			self._blocat_spus = False
			self.fir = self._firNou()
			self.fir.start()
			return TEXT_FIR_REPORNIT % motiv
		trecut = time.monotonic() - self.bataie
		if trecut < FIR_BLOCAT_S:
			self._blocat_spus = False
			return None
		if self._blocat_spus:
			return None
		self._blocat_spus = True
		unde = "?"
		try:
			import sys
			cadru = sys._current_frames().get(self.fir.ident)
			if cadru is not None:
				unde = "%s:%d (%s)" % (os.path.basename(cadru.f_code.co_filename), cadru.f_lineno, cadru.f_code.co_name)
		except Exception:
			pass
		return "[HdsJurnalInterfata] firul jurnalului sta de %d s in %s" % (int(trecut), unde)

	def _pauza(self, primit):
		"""Cat se asteapta dupa o citire de `primit` octeti (0: se citeste din nou imediat)."""
		if primit:
			if primit >= VAL_OCTETI or (self._val and primit >= VAL_TINE):
				self._val = VAL_ASTEPTARI
			return 0
		if self._val:
			self._val -= 1
			return VAL_PAUZA
		return PAUZA

	def _ruleaza(self):
		while not self.stop.is_set():
			self.bataie = time.monotonic()
			try:
				primit = self._citeste()
				self.jurnal.verifica()
				pauza = self._pauza(primit)
			except Exception as e:
				# FIRUL NU SE MAI OPRESTE (sus): pana in 02.12.2026 o exceptie de aici iesea din bucla, pe tacute
				try:
					pauza = self._cazut(e)
				except Exception:
					pauza = CADERI_PAUZA_S
			if pauza:
				self.stop.wait(pauza)
		try:
			# Oprirea nu asteapta dupa scriitori care continua sa vorbeasca.
			for _i in range(16):
				if not self._citeste():
					break
			self.jurnal.incheie()
		except Exception:
			# Descriptorul ramane deschis si daca firul nu mai poate lucra.
			# Scriitorii sunt neblocanti si nu primesc SIGPIPE.
			pass

	def opreste(self):
		if self.stop.is_set():
			return
		for tinta, vechi in zip((1, 2), self.salvate):
			try:
				os.dup2(vechi, tinta)
				os.close(vechi)
			except OSError:
				pass
		self.stop.set()
		self.fir.join(0.2)
		# Citirea ramane deschisa pana la iesirea procesului.


def asigura():
	"""Paza firului jurnalului (_Captura.asigura), chemata de bataia paznicului. -> text pentru jurnalul paznicului sau
	None. Nu arunca."""
	c = _ACTIV
	if c is None:
		return None
	try:
		return c.asigura()
	except Exception as e:
		return "[HdsJurnalInterfata] paza firului: %s" % type(e).__name__


def porneste(cale=CALE_JURNAL):
	"""Abate stdout si stderr fara sa astepte scrierea pe disc."""
	global _ACTIV
	with _LACAT:
		if _ACTIV is not None:
			return _ACTIV
		citire = scriere = None
		salvate = []
		captura = None
		try:
			jurnal = Jurnal(cale)
			citire, scriere = os.pipe()
			os.set_blocking(citire, False)
			os.set_blocking(scriere, False)
			salvate.append(os.dup(1))
			salvate.append(os.dup(2))
			captura = _Captura(jurnal, citire, salvate)
			captura.fir.start()
			os.dup2(scriere, 1)
			os.dup2(scriere, 2)
			atexit.register(captura.opreste)
			_ACTIV = captura
			return captura
		except Exception:
			for tinta, vechi in zip((1, 2), salvate):
				try:
					os.dup2(vechi, tinta)
				except OSError:
					pass
			if captura is not None:
				captura.stop.set()
				if captura.fir.ident is not None:
					captura.fir.join(0.2)
			for fd in salvate:
				try:
					os.close(fd)
				except OSError:
					pass
			if citire is not None and (captura is None or not captura.fir.is_alive()):
				os.close(citire)
			return None
		finally:
			if scriere is not None:
				os.close(scriere)
