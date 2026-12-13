# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""oscam.srvid2 facut din lista de canale a receptorului, pentru modulul de acces ales. Doar in imaginea HDSatelit.

De ce (MGR/PLAN-078 punctul 5): modulele din familia OSCam (OSCam, OSCam-emu, -smod, Retuned; NCam cu ncam.srvid2) scriu numele
canalului in jurnal, in interfata lor web si in ecranul Informatii despre decriptare numai daca au fisierul srvid2 (sau srvid);
altfel arata unknown. Managerii de module ai altora il descarca de pe internet; aici il facem din lista de canale a receptorului
(lamedb: SID, CAID-urile tinute la cautare, numele, furnizorul), fara nicio sursa din afara.

Reguli:
  - numai in dosarul de configurare al modulului ALES al fiecarui fel (Components/HdsModuleAcces.dosare_configurare), numai la
    modulele din familia OSCam: in dosar e <x>.conf si <x>.server sau <x>.user sau <x>.dvbapi; fisierul e <x>.srvid2;
  - fisierul omului nu se atinge niciodata: un <x>.srvid2 cu randuri de canale fara semnul nostru (MARCA) sau un <x>.srvid cu
    randuri de canale (srvid2 are intaietate fata de srvid, deci l-ar ascunde). Un <x>.srvid2 numai cu comentarii (cel gol pe
    care il scrie modulul singur cand nu are niciunul) nu e al omului si se inlocuieste;
  - al nostru (cu MARCA) se reface numai cand lista de canale sau buchetele s-au schimbat (AMPRENTA din capul lui) si numai
    daca iese altfel; scrierea dintr-o bucata (fisier nou langa el, apoi os.replace);
  - cel mult RANDURI_MAXIM randuri (modulul avertizeaza peste 2000: procesor si timpi de raspuns mai mari), intai canalele
    din buchetele omului, in ordinea lor, apoi restul din lamedb; numai canalele cu CAID-uri (un rand fara CAID opreste
    citirea fisierului in modul); o pereche SID + CAID-uri o singura data (prima castiga);
  - campurile (nume, tip, pozitia, furnizor) fara | si fara caractere de control, scurtate pe granita unei litere, impreuna
    sub 128 de octeti (bufferul din init_srvid al modulului);
  - modulul citeste fisierul la pornire, deci numele apar de la urmatoarea pornire a modulului (nu-l repornim noi);
  - se face pe un fir, la INTARZIERE secunde dupa pornirea interfetei (dupa lucrul greu de la pornire), cu pauze scurte in
    citirea listei; in jurnalul enigma2 numai dosarul si cate randuri, niciun nume de canal.
Modulul nu importa enigma: probele de pe PC il incarca singur, cu dosare de proba."""
import codecs
import contextlib
import heapq
import itertools
import hashlib
import io
import os
import posixpath
import re
import stat
import tempfile
import threading
import time

DOSAR_ENIGMA = "/etc/enigma2"
LAMEDB = ("lamedb", "lamedb5")          # in ordinea preferintei
FISIERE_BUCHETE = ("bouquets.tv", "bouquets.radio")
RANDURI_MAXIM = 2000
NUME_OCTETI = 60
FURNIZOR_OCTETI = 40
INTARZIERE = 300.0                      # secunde dupa pornirea interfetei
PAUZA_LA = 64                           # loturi mici, ca interfata sa primeasca des procesor
PAUZA = 0.001
LAMEDB_MAXIM = 32 * 1024 * 1024
BUCHET_MAXIM = 4 * 1024 * 1024
SRVID_MAXIM = 8 * 1024 * 1024
TIPURI_RADIO = (2, 10)
SEMNE_FAMILIE = (".server", ".user", ".dvbapi")
MARCA = "# srvid2 facut de receptor din lista de canale; se reface singur cand se schimba lista"
_AMPRENTA = re.compile(r"^# amprenta: ([0-9a-f]{16})$", re.M)
_CONTROL = re.compile(u"[\u0000-\u001f\u007f-\u009f|]")
_BUCHET = re.compile(r'FROM BOUQUET "([^"/]+)"')
_SERVICIU = re.compile(r"^#SERVICE 1:0:([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):", re.M)
_SCRIERE = threading.RLock()  # Numai apelantii de fundal, niciodata interfata.
_PUBLICA = threading.RLock()
_LOCAL = threading.local()
_PORNIRE = threading.Lock()
_fir = None
BUCATA = 16384
FELIE_S = .002


def _pas(fortat=False):
	"""Checkpoint intre unitati. Nu asteapta pe GUI sau sub lacatul publicarii.
	Un apel nativ aflat deja in executie ramane indivizibil."""
	if threading.current_thread() is threading.main_thread() or getattr(_LOCAL, "fara", False):
		return
	acum = time.monotonic()
	n = getattr(_LOCAL, "unitati", 0) + 1
	_LOCAL.unitati = n
	if not fortat and n < PAUZA_LA and acum - getattr(_LOCAL, "inceput", 0.0) < FELIE_S:
		return
	_LOCAL.unitati = 0
	# Alt apel sincron poate avansa cat lotul acesta cedeaza. Nu reluam parserul.
	adancime = getattr(_LOCAL, "serial", 0)
	for _ in range(adancime):
		_SCRIERE.release()
	try:
		from Tools.HdsFereastraZap import cedeaza
		cedeaza()
		# Cedeaza GIL si intre unitatile rapide; evita cate 1ms pentru fiecare
		# bucata mica de disc. Dupa consumarea bugetului facem pauza intreaga.
		pauza = PAUZA if acum - getattr(_LOCAL, "dormi_la", 0.0) >= FELIE_S else 0
		time.sleep(pauza)
		if pauza:
			_LOCAL.dormi_la = time.monotonic()
	finally:
		for _ in range(adancime):
			_SCRIERE.acquire()
		_LOCAL.inceput = time.monotonic()


@contextlib.contextmanager
def _operatie(pauza):
	# Contractul callbackului explicit ramane la 64 de servicii valide.
	vechi = getattr(_LOCAL, "fara", False)
	_LOCAL.fara = vechi or pauza is not None
	fundal = threading.current_thread() is not threading.main_thread()
	if fundal:
		_SCRIERE.acquire()
		_LOCAL.serial = getattr(_LOCAL, "serial", 0) + 1
	try:
		_pas(True)
		yield
	finally:
		if fundal:
			_LOCAL.serial -= 1
			_SCRIERE.release()
		_LOCAL.fara = vechi


def _sortate(valori):
	"""Sortari native limitate, apoi interclasare cooperanta, aceeasi ordine."""
	it = iter(valori)
	loturi = []
	while True:
		b = list(itertools.islice(it, 256))
		if not b:
			break
		_pas(True)
		loturi.append(sorted(b))
	for v in heapq.merge(*loturi):
		_pas()
		yield v


def _linii(text, simple=False, toate=False):
	"""Fara split/replace native peste intreaga baza. Pastram si ultimul rand gol."""
	if isinstance(text, bytes):
		dec = codecs.getincrementaldecoder("utf-8")("replace")
	else:
		dec = None
	coada = []
	for i in range(0, len(text), BUCATA):
		_pas(True)
		b = text[i:i + BUCATA]
		if dec:
			b = dec.decode(b, final=i + BUCATA >= len(text))
		if simple:
			b = b.replace("\r", "")
		if toate:
			parti = re.split(r"[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]", b)
		else:
			parti = b.split("\n")
		if len(parti) == 1:
			coada.append(parti[0])
			continue
		_pas(True)
		yield "".join(coada + [parti[0]])
		for rand in parti[1:-1]:
			_pas()
			yield rand
		coada = [parti[-1]]
	_pas(True)
	yield "".join(coada)


def _potriviri(model, text):
	# Numele din index pot contine si newline. Regex-ul lor ramane identic;
	# o cautare nativa fara potrivire (cel mult BUCHET_MAXIM) e indivizibila.
	if model is _BUCHET:
		it = model.finditer(text)
		while True:
			_pas()
			try:
				m = next(it)
			except StopIteration:
				return
			yield m.group(1)
	for rand in _linii(text):
		for m in model.finditer(rand):
			_pas()
			yield m.groups()[0] if len(m.groups()) == 1 else m.groups()


def _jurnal(text):
	print("[HdsSrvid] %s" % text)


def _taie(text, octeti):
	"""text fara | si fara caractere de control, cel mult `octeti` octeti UTF-8, taiat pe granita unei litere"""
	rez = ""
	text = text or ""
	for i in range(0, len(text), BUCATA):
		_pas()
		bucata = re.sub(r"\s+", " ", _CONTROL.sub(" ", text[i:i + BUCATA]))
		if not rez:
			bucata = bucata.lstrip()
		elif rez.endswith(" ") and bucata.startswith(" "):
			bucata = bucata[1:]
		rez += bucata
		b = rez.encode("utf-8")
		if len(b) > octeti:
			return b[:octeti].decode("utf-8", "ignore").rstrip()
	return rez.rstrip()


def pozitia(ns):
	"""descrierea randului: pozitia satelitului din spatiul de nume (19.2E, 30.0W) sau DVB-T / DVB-C"""
	p = (ns >> 16) & 0xFFFF
	if p == 0xEEEE:
		return "DVB-T"
	if p == 0xFFFF:
		return "DVB-C"
	if p > 1800:
		return "%.1fW" % ((3600 - p) / 10.0)
	return "%.1fE" % (p / 10.0)


def _caids(date):
	rez = []
	furnizor = ""
	for camp in date.split(","):
		_pas()
		if camp.startswith("p:"):
			furnizor = camp[2:]
		elif camp.startswith("C:"):
			try:
				c = int(camp[2:], 16)
			except ValueError:
				continue
			if 0 < c <= 0xFFFF and c not in rez:
				rez.append(c)
	return furnizor, rez


def servicii(text, pauza=None):
	"""Parser sincron; callbackul explicit ramane la fiecare 64 de servicii valide."""
	with _operatie(pauza):
		return _servicii(text, pauza)


def _servicii(text, pauza=None):
	"""Serviciile din textul unui lamedb (formatul 4 sau 5): [(sid, ns, tsid, onid, tip, nume, furnizor, [caid])], in ordinea
	din fisier. Un rand stricat se sare. `pauza()` se cheama la fiecare PAUZA_LA servicii."""
	randuri = iter(_linii(text, simple=True))
	m = re.match(r"^eDVB services /(\d+)/", next(randuri, ""))
	if not m:
		return []
	rez = []
	if m.group(1) == "5":
		for rand in randuri:
			_pas()
			if not rand.startswith("s:"):
				continue
			poz = rand.find(',"')
			sf = rand.find('"', poz + 2) if poz >= 0 else -1
			if sf < 0:
				continue
			parti = rand[2:poz].split(":")
			try:
				sid, ns, tsid, onid = (int(x, 16) for x in parti[:4])
				tip = int(parti[4])
			except (ValueError, IndexError):
				continue
			furnizor, caids = _caids(rand[sf + 1:].lstrip(","))
			rez.append((sid, ns, tsid, onid, tip, rand[poz + 2:sf], furnizor, caids))
			if pauza and len(rez) % PAUZA_LA == 0:
				pauza()
		return rez
	for rand in randuri:
		_pas()
		if rand == "services":
			break
	else:
		return []
	for cheie in randuri:
		_pas()
		if cheie == "end":
			break
		nume, date = next(randuri, None), next(randuri, None)
		if nume is None or date is None:
			break
		parti = cheie.split(":")
		try:
			sid, ns, tsid, onid = (int(x, 16) for x in parti[:4])
			tip = int(parti[4])
		except (ValueError, IndexError):
			continue
		furnizor, caids = _caids(date)
		rez.append((sid, ns, tsid, onid, tip, nume, furnizor, caids))
		if pauza and len(rez) % PAUZA_LA == 0:
			pauza()
	return rez


def _citeste(cale, maxim):
	dec = codecs.getincrementaldecoder("utf-8")("replace")
	bucati = []
	with io.open(cale, "rb") as f:
		ramas = maxim
		while ramas:
			_pas(True)
			b = f.read(min(BUCATA, ramas))
			if not b:
				break
			ramas -= len(b)
			bucati.append(dec.decode(b))
	bucati.append(dec.decode(b"", final=True))
	_pas(True)
	return "".join(bucati)


def fisiere_buchete(dosar=DOSAR_ENIGMA):
	"""Caile buchetelor omului, in ordinea din bouquets.tv si bouquets.radio (numai fisiere din dosar, fara cai)"""
	rez = []
	vazute = set()
	for nume in FISIERE_BUCHETE:
		try:
			text = _citeste(posixpath.join(dosar, nume), BUCHET_MAXIM)
		except (IOError, OSError):
			continue
		for b in _potriviri(_BUCHET, text):
			cale = posixpath.join(dosar, b)
			if cale not in vazute and os.path.isfile(cale):
				vazute.add(cale)
				rez.append(cale)
	return rez


def din_buchete(dosar=DOSAR_ENIGMA):
	"""(sid, tsid, onid) ale canalelor din buchetele omului, in ordinea lor, fiecare o data"""
	rez, vazute = [], set()
	for cale in fisiere_buchete(dosar):
		try:
			text = _citeste(cale, BUCHET_MAXIM)
		except (IOError, OSError):
			continue
		for _tip, sid, tsid, onid, _ns in _potriviri(_SERVICIU, text):
			cheie = (int(sid, 16), int(tsid, 16), int(onid, 16))
			if cheie not in vazute:
				vazute.add(cheie)
				rez.append(cheie)
	return rez


def randuri(lista, ordine=(), maxim=RANDURI_MAXIM):
	"""Randurile fisierului (fara antet): intai canalele din `ordine` ((sid, tsid, onid) ale buchetelor), apoi restul, numai cu
	CAID-uri, o pereche SID + CAID-uri o singura data, cel mult `maxim`."""
	dupa_cheie = {}
	for s in lista:
		_pas()
		dupa_cheie.setdefault((s[0], s[2], s[3]), s)
	alese, vazute = [], set()
	def favorite():
		for k in ordine:
			_pas()
			if k in dupa_cheie:
				yield dupa_cheie[k]
	for s in itertools.chain(favorite(), lista):
		_pas()
		sid, ns, _tsid, _onid, tip, nume, furnizor, caids = s
		if not caids or not 0 < sid <= 0xFFFF:
			continue
		pereche = (sid, tuple(caids))
		if pereche in vazute:
			continue
		vazute.add(pereche)
		alese.append("%04X:%s|%s|%s|%s|%s" % (sid, ",".join("%04X" % c for c in caids),
			_taie(nume, NUME_OCTETI) or "%04X" % sid, "Radio" if tip in TIPURI_RADIO else "TV", pozitia(ns),
			_taie(furnizor, FURNIZOR_OCTETI) or "-"))
		if len(alese) >= maxim:
			break
	return alese


_BUCHETE_TINUTE = {}


def _numeBuchete(dosar):
	"""Numele buchetelor din bouquets.tv si bouquets.radio (si cele care inca lipsesc), citite din nou numai cand se schimba
	unul din cele doua fisiere (inod, marime, date): la zi, amprenta ramane numai pe metadate."""
	semn = []
	for n in FISIERE_BUCHETE:
		try:
			st = os.stat(posixpath.join(dosar, n))
			semn.append((n, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
		except OSError:
			semn.append((n, None))
	semn = tuple(semn)
	tinut = _BUCHETE_TINUTE.get(dosar)
	if tinut is not None and tinut[0] == semn:
		return tinut[1]
	nume = []
	vazute = set()
	for n in FISIERE_BUCHETE:
		try:
			text = _citeste(posixpath.join(dosar, n), BUCHET_MAXIM)
		except (IOError, OSError):
			continue
		for b in _potriviri(_BUCHET, text):
			b = posixpath.basename(b)
			if b and b not in vazute:
				vazute.add(b)
				nume.append(b)
	_BUCHETE_TINUTE[dosar] = (semn, tuple(nume))
	return tuple(nume)


def amprenta(dosar=DOSAR_ENIGMA, _produse=()):
	"""Metadate precise, fara citirea listelor de canale, ale fisierelor din care se face continutul: lamedb, bouquets.tv,
	bouquets.radio si buchetele numite in ele (din_buchete nu citeste altele), exceptand produsele acestui lot.
	PRN0712A: inainte intrau toate fisierele dosarului, deci orice fisier de stare scris intre timp (settings, baza
	canalelor, starea DVB-I) facea lista "schimbata": pe ZGEMMA H8.2H Plus .132 (lista mare) fisierul se refacea la fiecare
	pornire a interfetei (scris 113, scris 114; firul hds-srvid2 4,7 s de procesor in 30 s) si o data lotul a cazut cu
	ValueError dupa toata parsarea."""
	h = hashlib.sha1()
	nume = set(LAMEDB + FISIERE_BUCHETE)
	nume.update(_numeBuchete(dosar))
	for nume_fisier in _sortate(nume):
		_pas()
		if any(nume_fisier == p or nume_fisier.startswith(p + ".hds-") for p in _produse):
			continue
		cale = posixpath.join(dosar, nume_fisier)
		try:
			st = os.stat(cale)
		except OSError:
			continue
		if not stat.S_ISREG(st.st_mode):
			continue
		h.update(repr((nume_fisier, st.st_dev, st.st_ino, st.st_mode, st.st_size,
			st.st_mtime_ns, st.st_ctime_ns)).encode("utf-8", "surrogateescape"))
	return h.hexdigest()[:16]


def continut(dosar=DOSAR_ENIGMA, pauza=None):
	"""(textul fisierului, cate randuri) din lista de canale a receptorului; (None, 0) fara lamedb"""
	with _operatie(pauza):
		return _Lot(dosar, pauza).continut()


def _continut(dosar, pauza, semn):
	for nume in LAMEDB:
		cale = posixpath.join(dosar, nume)
		if os.path.isfile(cale):
			try:
				text = _citeste(cale, LAMEDB_MAXIM)
			except (IOError, OSError):
				continue
			lista = servicii(text, pauza)
			if lista:
				break
	else:
		return None, 0
	r = randuri(lista, din_buchete(dosar))
	antet = [MARCA, "# amprenta: %s" % semn,
		"# SID:CAID-uri|nume|tip|pozitie|furnizor; cel mult %d canale, intai cele din buchete" % RANDURI_MAXIM, ""]
	return "\n".join(antet + r) + "\n", len(r)


class _Lot:
	"""O singura fotografie pentru o operatie; nimic pastrat intre apeluri.
	La schimbare oprim restul lotului. Ce s-a publicat deja ramane coerent cu
	amprenta lui, iar apelul urmator va regenera din lista noua."""
	def __init__(self, dosar, pauza, destinatii=()):
		self.dosar, self.pauza = dosar, pauza
		self.produse = []
		for destinatie, modul in destinatii:
			if os.path.normcase(os.path.realpath(destinatie)) == os.path.normcase(os.path.realpath(dosar)):
				x = prefix_familie(destinatie, modul)
				if x:
					self.produse.append(x + ".srvid2")
		self.semn = None
		self.rezultat = None
		self.invalid = False

	def verifica(self):
		if self.invalid:
			raise ValueError("lista schimbata in timpul lotului srvid")
		semn = amprenta(self.dosar, self.produse)
		if self.semn is None:
			self.semn = semn
		elif semn != self.semn:
			self.invalid = True
			raise ValueError("lista schimbata in timpul lotului srvid")
		return semn

	def continut(self):
		self.verifica()
		if self.rezultat is None:
			self.rezultat = _continut(self.dosar, self.pauza, self.semn)
			self.verifica()
		return self.rezultat


def _randuri_date(text):
	return [r for r in _linii(text, toate=True) if r.strip() and not r.lstrip().startswith("#")]


def prefix_familie(dosar, modul=None):
	"""<x> pentru care dosarul are <x>.conf si unul din <x>.server / .user / .dvbapi (familia OSCam), sau None. Intr-un dosar
	comun mai multor module (/etc/tuxbox/config cu oscam.conf si ncam.conf) se alege <x> cu care incepe numele modulului
	(oscam-emu -> oscam, ncam -> ncam), cel mai lung; cand nu se poate hotari (mai multe si niciunul nu se potriveste), None."""
	try:
		nume = list(_sortate(os.listdir(dosar)))
	except OSError:
		return None
	insi = set(nume)
	candidati = []
	for n in nume:
		_pas()
		if n.endswith(".conf") and len(n) > 5 and any((n[:-5] + s) in insi for s in SEMNE_FAMILIE):
			candidati.append(n[:-5])
	if modul:
		potrivite = [x for x in candidati if modul.lower().startswith(x.lower())]
		if potrivite:
			return max(potrivite, key=len)
	return candidati[0] if len(candidati) == 1 else None


def al_omului(dosar, x):
	"""motivul pentru care nu scriem (fisierul omului), sau None"""
	for nume, al_nostru_permis in ((x + ".srvid2", True), (x + ".srvid", False)):
		cale = posixpath.join(dosar, nume)
		if not os.path.isfile(cale):
			continue
		try:
			text = _citeste(cale, SRVID_MAXIM)
		except (IOError, OSError):
			return nume
		if al_nostru_permis and text.startswith(MARCA):
			continue
		if _randuri_date(text):
			return nume
	return None


def scrie(dosar, dosar_enigma=DOSAR_ENIGMA, pauza=None, modul=None):
	"""Pune <x>.srvid2 in `dosar` (al modulului cu sufixul `modul`) cand se cuvine. Intoarce ('scris', n), ('la_zi', 0),
	('al_omului', fisier), ('alt_modul', '') sau ('fara_lista', 0)."""
	with _operatie(pauza):
		return _scrie(dosar, modul, _Lot(dosar_enigma, pauza, [(dosar, modul)]))


def _ocroteste(dosar, x):
	"""Fisierul personal are prioritate inclusiv daca apare in timpul generarii."""
	cale = posixpath.join(dosar, x + ".srvid2")
	motiv = al_omului(dosar, x)
	if motiv:
		# omul a pus intre timp <x>.srvid cu canale: al nostru (srvid2, cu intaietate in modul) l-ar ascunde, deci iese
		if motiv == x + ".srvid" and os.path.isfile(cale):
			try:
				if _citeste(cale, len(MARCA) + 1).startswith(MARCA):
					os.remove(cale)
			except (IOError, OSError):
				pass
	return motiv



def _semneDestinatie(cale):
	"""Detecteaza un alt scriitor cat lotul nostru a cedat la citire."""
	rez = []
	for p in (cale, cale[:-1]):  # srvid2 si srvid, prioritatea fisierului personal
		try:
			st = os.stat(p)
			rez.append((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
		except FileNotFoundError:
			rez.append(None)
	return tuple(rez)

def _scrie(dosar, modul, lot):
	x = prefix_familie(dosar, modul)
	if x is None:
		return "alt_modul", ""
	cale = posixpath.join(dosar, x + ".srvid2")
	motiv = _ocroteste(dosar, x)
	if motiv:
		return "al_omului", motiv
	vechi = ""
	if os.path.isfile(cale):
		try:
			vechi = _citeste(cale, SRVID_MAXIM)
		except (IOError, OSError):
			vechi = ""
	m = _AMPRENTA.search(vechi)
	semn = lot.verifica()
	if vechi.startswith(MARCA) and m and m.group(1) == semn:
		motiv = _ocroteste(dosar, x)
		return ("al_omului", motiv) if motiv else ("la_zi", 0)
	try:
		text, n = lot.continut()
	except (IOError, OSError, ValueError):
		# Chiar si o lista invalidata nu trebuie sa lase produsul vechi peste
		# un srvid personal aparut intre timp, inclusiv in dosarul sursei.
		motiv = _ocroteste(dosar, x)
		if motiv:
			return "al_omului", motiv
		raise
	# Si iesirile fara scriere pot urma unei pauze in amprenta/generare.
	motiv = _ocroteste(dosar, x)
	if motiv:
		return "al_omului", motiv
	if text is None or not n:
		return "fara_lista", 0
	if text == vechi:
		return "la_zi", 0
	fd, nou = tempfile.mkstemp(prefix=x + ".srvid2.hds-", dir=dosar)
	try:
		os.close(fd)
		with io.open(nou, "w", encoding="utf-8", newline="\n") as f:
			for i in range(0, len(text), BUCATA):
				_pas(True)
				f.write(text[i:i + BUCATA])
		os.chmod(nou, 0o644)
		# Parsarea poate dura: fisierul personal aparut intre timp are prioritate.
		motiv = _ocroteste(dosar, x)
		if motiv:
			return "al_omului", motiv
		lot.verifica()
		while True:
			_pas(True)
			# Citirea si amprenta pot ceda; numai stat+replace raman sub lacat.
			inainte = _semneDestinatie(cale)
			motiv = _ocroteste(dosar, x)
			if motiv:
				return "al_omului", motiv
			actual = _citeste(cale, SRVID_MAXIM) if os.path.isfile(cale) else None
			lot.verifica()
			with _PUBLICA:
				if inainte != _semneDestinatie(cale):
					continue
				if actual == text:
					return "la_zi", 0
				os.replace(nou, cale)
				break
	finally:
		try:
			os.remove(nou)
		except OSError:
			pass
	return "scris", n


def dosare_alese(H=None, sistem=None):
	"""[(dosar, sufixul modulului)] ale modulelor alese (cate unul pe fel), cu dosarul existent"""
	if H is None:
		from Components import HdsModuleAcces as H
	sistem = sistem or H.SistemAcces()
	stari = H.feluri_de_aratat(sistem)
	alese = set()
	for st in stari:
		e = st.ales_emulator()
		if e is not None:
			alese.add((st.fel, e.sufix))
	rez = []
	for d in H.dosare_configurare(sistem, stari):
		if (d.get("fel"), d.get("sufix")) in alese and d.get("exista") and d.get("dosar"):
			cale = sistem.cale(d["dosar"].rstrip("/") or "/")
			if cale not in [c for c, _s in rez]:
				rez.append((cale, d["sufix"]))
	return rez


def asigura(H=None, dosar_enigma=DOSAR_ENIGMA, pauza=None):
	"""srvid2 in dosarul fiecarui modul ales; [(dosar, rezultat)]"""
	with _operatie(pauza):
		return _asigura(H, dosar_enigma, pauza)


def _asigura(H, dosar_enigma, pauza):
	destinatii = dosare_alese(H)
	lot = _Lot(dosar_enigma, pauza, destinatii)
	rez = []
	for dosar, modul in destinatii:
		try:
			r = _scrie(dosar, modul, lot)
		except (IOError, OSError, ValueError) as e:
			r = ("eroare", e.__class__.__name__)
		rez.append((dosar, r))
		_jurnal("%s: %s %s" % (dosar, r[0], r[1]))
	return rez


def porneste(intarziere=INTARZIERE):
	"""Din pornirea interfetei (HdsModuleLipsa.porneste): asigura() pe un fir, dupa `intarziere` secunde. Nu arunca."""
	global _fir
	def lucreaza():
		time.sleep(intarziere)
		try:
			from Components import HdsDateFundal
			HdsDateFundal.asteaptaPornirea()
			_pas(True)
			asigura()
		except Exception as e:
			_jurnal("eroare %s" % e.__class__.__name__)
	try:
		from Tools.HdsFirFundal import FirFundal
		with _PORNIRE:
			if _fir is not None and _fir.is_alive():
				return
			fir = FirFundal(target=lucreaza, name="hds-srvid2")
			_fir = fir
			fir.start()
	except Exception as e:
		_jurnal("firul nu a pornit: %s" % e.__class__.__name__)
