# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Servere media (JLF1312A, 0.8.2; Eduard 13.12.2026 22:18-22:20: „Emby server ... sa il compilam pentru toate cutiile si
receptoarele noastre?”, „si ce alte servere, Jellyfin etc., gratuite open source?”).

Receptorul poate fi el insusi serverul filmelor si al muzicii din casa. Trei servere optionale, fiecare din feed, pornit
numai cand il alege omul (Meniu > Setari > Retea > Servere media, Screens/HdsServereMedia.py; in web /media-servers):
- „DLNA (televizor și telefon)”: MiniDLNA (implicit) sau Gerbera, ales din MENU. Televizorul, telefonul si calculatorul
  vad singure filmele, muzica si pozele de pe disc (UPnP/DLNA), fara nicio adresa de scris. Merge pe toate receptoarele.
- „Muzică (Navidrome)”: muzica in navigator (http://hdsatelit.local:4533) si in aplicatiile Subsonic.
- „Filme (Jellyfin)”: filmele in navigator (http://hdsatelit.local:8096) si in aplicatiile Jellyfin; pe ARM pe 64 de biti si
  pe ARM pe 32 de biti cu NEON si 32 de registre VFP (Jellyfin 12.4 construit de noi cu .NET 10 pentru linux-arm, masurat pe
  14.12.2026 pe .122: porneste, 250 MB in gol), cu cel putin 1 GB de memorie. Pe procesoarele ARM fara NEON/VFP-D32 (Zgemma
  H8.2H) runtime-ul .NET cade la prima instructiune pe registrele d16-d31 (masurat in qemu si pe .133), iar MIPS si SH4 nu au
  .NET. Clientul pentru serverele Emby si Jellyfin din casa e in Filme si seriale (Components/HdsVodServere.py) si merge pe
  toate receptoarele.

Programele sunt pachetele lor din feed; pornirea, oprirea, dosarele si locul datelor le face /usr/bin/hds-servere-media
(pachetul hds-servere-media, adus ca dependinta). Aici: lista, starea citita de la el, alegerile omului si instalarea din
feed pe drumul Extensiilor (fara intrebari: OK pe un server oprit care lipseste il aduce si il porneste; pe stick cand nu
incape, Components/HdsAplicatiiStick). Modulul nu importa nimic din enigma2 la incarcare (probele de pe PC).
"""
import os
import subprocess
import threading

AJUTOR = "/usr/bin/hds-servere-media"
ETC = "/etc/hds-servere-media"
NUME_LOCAL = "hdsatelit.local"
MOTOARE_DLNA = ("minidlna", "gerbera")
FELURI_DOSARE = ("video", "muzica", "poze")
TERMEN_S = 40


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


SERVERE = (
	{"id": "dlna", "titlu": N_("DLNA (televizor și telefon)"),
		"descriere": N_("Televizorul, telefonul și calculatorul din casă găsesc singure filmele, muzica și pozele de pe discul receptorului."),
		"pachet": {"minidlna": "minidlna", "gerbera": "gerbera"}, "port": {"minidlna": 8200, "gerbera": 49200},
		"web": False},
	{"id": "muzica", "titlu": N_("Muzică (Navidrome)"),
		"descriere": N_("Muzica de pe disc, în navigator și în aplicațiile de muzică de pe telefon (Subsonic)."),
		"pachet": "navidrome", "port": 4533, "web": True},
	{"id": "filme", "titlu": N_("Filme (Jellyfin)"),
		"descriere": N_("Filmele și serialele de pe disc, cu coperți, în navigator și în aplicațiile Jellyfin de pe telefon și televizor."),
		"pachet": "jellyfin-server", "port": 8096, "web": True, "cere_dotnet": True},
)
PACHETE = frozenset(("hds-servere-media", "minidlna", "gerbera", "navidrome", "jellyfin-server"))

T_STARE = {
	"pornit": N_("Pornit"),
	"oprit": N_("Oprit"),
	"lipsa": N_("Se instalează la prima pornire"),
	"cazut": N_("Oprit singur (se repornește la OK)"),
	"instalare": N_("Se instalează..."),
	"lucru": N_("Așteaptă..."),
	"indisponibil": N_("Nu merge pe acest receptor"),
}
T_JELLYFIN_NU = N_("Jellyfin cere un procesor ARM cu NEON (sau pe 64 de biți) și cel puțin 1 GB de memorie, pe care acest receptor nu le are. Pentru filme pe acest receptor merge DLNA, iar serverele Emby și Jellyfin din casă se văd în Filme și seriale.")
T_ADRESA = N_("Deschide pe telefon sau calculator: %s")
T_DLNA_SINGUR = N_("Se vede singur pe televizor, telefon și calculator, în lista de surse media (DLNA).")
T_DOSARE_SINGURE = N_("Dosarele găsite singure (movie, music, picture de pe discuri și stickuri)")
T_FARA_DOSARE = N_("Nu am găsit încă dosare cu filme sau muzică pe discuri. Pune filmele în dosarul movie de pe disc sau alege dosarul din MENU.")
T_FARA_DISC = N_("Serverul ține filmele și copertile pe disc. Pune un disc sau un stick formatat pentru receptor (Linux), apoi pornește-l din nou.")
T_FARA_LOC = N_("Jellyfin cere cel puțin 2 GB liberi pe disc pentru datele lui. Fă loc pe disc sau pune alt disc, apoi pornește-l din nou.")
T_EROARE = N_("Serverul nu a pornit. Detaliile sunt în jurnalul lui, pe disc, în dosarul hds-servere-media.")


# ---------------------------------------------------------------- arhitectura

MEMORIE_MIN_KB = 600 * 1024   # 1 GB fizic apare ca ~800-950 MB in MemTotal; 512 MB apare ca ~400 MB


def _citesteProc(cale):
	try:
		with open(cale) as f:
			return f.read()
	except (IOError, OSError):
		return ""


def masinaCurenta():
	"""(masina, trasaturile procesorului, memoria in kB) ale receptorului, citite o data pe apel."""
	try:
		masina = os.uname()[4]
	except (AttributeError, OSError):
		masina = ""
	trasaturi = set()
	for rand in _citesteProc("/proc/cpuinfo").splitlines():
		if rand.lower().startswith("features"):
			trasaturi.update(rand.split(":", 1)[-1].split())
	mem = 0
	for rand in _citesteProc("/proc/meminfo").splitlines():
		if rand.startswith("MemTotal:"):
			try:
				mem = int(rand.split()[1])
			except (IndexError, ValueError):
				pass
	return masina, frozenset(trasaturi), mem


def merge_dotnet(masina=None, trasaturi=None, mem_kb=None):
	"""True unde porneste Jellyfin (.NET 10): ARM pe 64 de biti; ARM pe 32 de biti numai cu NEON si VFP cu 32 de registre
	(runtime-ul .NET pentru linux-arm foloseste d16-d31: fara ele „Illegal instruction”, masurat pe .133 si in qemu,
	14.12.2026); plus cel putin MEMORIE_MIN_KB (Jellyfin tine ~250 MB in gol, masurat pe .122). MIPS si SH4 nu au .NET.
	Argumentele lipsa se citesc de pe receptor."""
	if masina is None or trasaturi is None or mem_kb is None:
		m, t, k = masinaCurenta()
		masina = m if masina is None else masina
		trasaturi = t if trasaturi is None else trasaturi
		mem_kb = k if mem_kb is None else mem_kb
	if masina in ("aarch64", "arm64", "x86_64"):
		arh = True
	elif masina.startswith("armv7") or masina.startswith("armv8"):
		arh = "neon" in trasaturi and "vfpd32" in trasaturi
	else:
		arh = False
	return arh and (not mem_kb or mem_kb >= MEMORIE_MIN_KB)


def server(id_):
	for s in SERVERE:
		if s["id"] == id_:
			return s
	return None


def disponibil(s, masina=None, trasaturi=None, mem_kb=None):
	return not (s.get("cere_dotnet") and not merge_dotnet(masina, trasaturi, mem_kb))


# ---------------------------------------------------------------- alegerile omului (/etc/hds-servere-media)

def _citeste(nume, etc=ETC):
	try:
		with open(os.path.join(etc, nume)) as f:
			return f.read()
	except (IOError, OSError):
		return ""


def _scrie(nume, text, etc=ETC):
	if not os.path.isdir(etc):
		os.makedirs(etc)
	cale = os.path.join(etc, nume)
	with open(cale + ".nou", "w") as f:
		f.write(text)
	os.replace(cale + ".nou", cale)


def motorDlna(etc=ETC):
	m = (_citeste("dlna-motor", etc).strip().splitlines() or [""])[0]
	return m if m in MOTOARE_DLNA else "minidlna"


def puneMotorDlna(motor, etc=ETC):
	if motor not in MOTOARE_DLNA:
		raise ValueError(motor)
	_scrie("dlna-motor", motor + "\n", etc)


def dosareAlese(fel, etc=ETC):
	"""Dosarele alese de om pentru fel (video, muzica, poze); [] = gasite singure."""
	if fel not in FELURI_DOSARE:
		raise ValueError(fel)
	return [r.strip() for r in _citeste("dosare-" + fel, etc).splitlines() if r.strip()]


def puneDosare(fel, dosare, etc=ETC):
	if fel not in FELURI_DOSARE:
		raise ValueError(fel)
	curate = []
	for d in dosare or ():
		d = (d or "").strip()
		if d and "\n" not in d and d.startswith("/") and d not in curate:
			curate.append(d.rstrip("/") or "/")
	_scrie("dosare-" + fel, "".join(d + "\n" for d in curate), etc)


def pachetPentru(s, etc=ETC):
	p = s["pachet"]
	return p[motorDlna(etc)] if isinstance(p, dict) else p


def portPentru(s, etc=ETC):
	p = s["port"]
	return p[motorDlna(etc)] if isinstance(p, dict) else p


def adresa(s, etc=ETC):
	"""Adresa de deschis pe telefon (cu numele local, niciodata IP-ul), sau None pentru DLNA (se gaseste singur)."""
	if not s.get("web"):
		return None
	return "http://%s:%d" % (NUME_LOCAL, portPentru(s, etc))


# ---------------------------------------------------------------- starea (de la hds-servere-media)

def _ruleaza(argumente, termen=TERMEN_S):
	p = subprocess.Popen([AJUTOR] + list(argumente), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
	try:
		iesire, eroare = p.communicate(timeout=termen)
	except subprocess.TimeoutExpired:
		p.kill()
		iesire, eroare = p.communicate()
		return 124, iesire.decode("utf-8", "replace"), eroare.decode("utf-8", "replace")
	return p.returncode, iesire.decode("utf-8", "replace"), eroare.decode("utf-8", "replace")


def citesteStare(text):
	"""Iesirea lui `hds-servere-media stare`: {id: {"stare", "pid", "port", "program"}}."""
	rez = {}
	for rand in (text or "").splitlines():
		c = rand.split("\t")
		if len(c) < 5 or not server(c[0]):
			continue
		try:
			port = int(c[3])
		except ValueError:
			port = 0
		rez[c[0]] = {"stare": c[1] if c[1] in ("pornit", "oprit", "lipsa", "cazut") else "oprit",
			"pid": c[2], "port": port, "program": c[4]}
	return rez


def stareProgram(ruleaza=None, exista=os.path.exists):
	"""Starea fiecarui server; fara hds-servere-media (niciun server instalat inca) toate sunt „lipsa”."""
	if not exista(AJUTOR):
		return dict((s["id"], {"stare": "lipsa", "pid": "", "port": 0, "program": ""}) for s in SERVERE)
	cod, iesire, _e = (ruleaza or _ruleaza)(["stare"])
	d = citesteStare(iesire) if cod == 0 else {}
	for s in SERVERE:
		d.setdefault(s["id"], {"stare": "lipsa", "pid": "", "port": 0, "program": ""})
	return d


_RECENTA = {"cand": 0.0, "stari": None, "fir": None}
VECHIME_S = 2.0


def stareRecenta(acum=None, citeste=None, pe_fir=True):
	"""Starea citita cel mult acum VECHIME_S secunde. `hds-servere-media stare` tine ~250 ms pe un Zgemma H8 (masurat pe .133,
	13.12.2026), deci pagina web nu o cere pe firul interfetei: intoarce starea de acum si o reciteste pe un fir; numai prima
	data (nimic citit inca) asteapta citirea."""
	import time
	acum = time.time() if acum is None else acum
	citeste = citeste or stareProgram
	r = _RECENTA
	if r["stari"] is None or not pe_fir:
		r["stari"], r["cand"] = citeste(), acum
		return r["stari"]
	if acum - r["cand"] >= VECHIME_S and (r["fir"] is None or not r["fir"].is_alive()):
		def lucru():
			try:
				r["stari"] = citeste()
				r["cand"] = time.time()
			except Exception as e:
				print("[HdsServereMedia] starea: %s" % e)
		r["fir"] = threading.Thread(target=lucru, name="HdsServereMediaStare")
		r["fir"].daemon = True
		r["fir"].start()
	return r["stari"]


# ---------------------------------------------------------------- lucrarea (pornire/oprire/instalare), una odata

class Lucrare(object):
	"""O singura actiune odata (pornire, oprire, instalare), pe un fir; ecranul si pagina web citesc starePublica()."""

	def __init__(self, ruleaza=None, pe_fir=None, instalator=None, exista=None):
		self._ruleaza = ruleaza or _ruleaza
		self._exista = exista or os.path.exists
		self._pe_fir = pe_fir or _fir
		self._instalator = instalator
		self.ocupat = None          # id-ul serverului la care se lucreaza
		self.faza = ""              # "lucru" sau "instalare"
		self.mesaj = ""
		self.eroare = False

	def _gata(self, mesaj="", eroare=False):
		self.ocupat = None
		self.faza = ""
		self.mesaj = mesaj
		self.eroare = eroare
		_RECENTA["cand"] = 0.0      # starea se reciteste la urmatoarea cerere

	def _stare(self, id_):
		return stareProgram(ruleaza=self._ruleaza, exista=self._exista).get(id_, {}).get("stare", "lipsa")

	def _dupaFir(self, id_, pachet, session):
		"""gata(rez, eroare) comun: rez = (fel, rezultatul comenzii) cu fel stop/start/gata/instaleaza."""
		def gata(rez, eroare):
			if eroare is not None or not rez:
				return self._gata(_t(T_EROARE), True)
			fel, r = rez
			if fel == "instaleaza":
				self.ocupat = None
				self.instaleazaSiPorneste(id_, pachet, session)
				return
			if fel == "start" and r and r[0] == 6:
				return self._gata(_t(T_FARA_DISC), True)
			if fel == "start" and r and r[0] == 7:
				return self._gata(_t(T_FARA_LOC), True)
			if fel == "start" and (not r or r[0] != 0):
				return self._gata(_t(T_EROARE), True)
			self._gata()
		return gata

	def comutaServer(self, id_, pachet, session=None):
		"""OK pe un server: starea se citeste PROASPAT pe fir (nu cea tinuta minte); pornit -> stop, oprit/cazut -> start,
		lipsa -> instalare din feed (pe firul interfetei), apoi pornire. False daca alta lucrare e in curs."""
		if self.ocupat or not server(id_):
			return False
		self.ocupat, self.faza, self.mesaj, self.eroare = id_, "lucru", "", False

		def lucru():
			st = self._stare(id_)
			if st == "pornit":
				return "stop", self._ruleaza(["stop", id_])
			if st in ("oprit", "cazut"):
				return "start", self._ruleaza(["start", id_])
			return "instaleaza", None
		self._pe_fir(lucru, self._dupaFir(id_, pachet, session))
		return True

	def schimbaMotor(self, motor, etc=ETC, session=None):
		"""Alt motor DLNA, pe fir: DLNA pornit se opreste pe cel vechi si porneste pe cel nou (instalat la nevoie)."""
		if self.ocupat:
			return False
		self.ocupat, self.faza, self.mesaj, self.eroare = "dlna", "lucru", "", False

		def lucru():
			era = self._stare("dlna") == "pornit"
			if era:
				self._ruleaza(["stop", "dlna"])
			puneMotorDlna(motor, etc)
			if not era:
				return "gata", None
			if self._stare("dlna") == "lipsa":
				return "instaleaza", None
			return "start", self._ruleaza(["start", "dlna"])
		self._pe_fir(lucru, self._dupaFir("dlna", motor, session))
		return True

	def comanda(self, id_, actiune):
		"""start/stop/restart pe fir; False daca alta lucrare e in curs."""
		if self.ocupat or actiune not in ("start", "stop", "restart") or not server(id_):
			return False
		self.ocupat, self.faza, self.mesaj, self.eroare = id_, "lucru", "", False

		def lucru():
			return self._ruleaza([actiune, id_])

		def gata(rez, eroare):
			cod = rez[0] if rez else 1
			if eroare is not None or (cod != 0 and actiune != "stop"):
				self._gata(_t(T_EROARE), True)
			else:
				self._gata()
		self._pe_fir(lucru, gata)
		return True

	def instaleazaSiPorneste(self, id_, pachet, session=None):
		"""Aduce pachetul din feed (calea Extensiilor, fara intrebari), apoi il porneste."""
		if self.ocupat:
			return False
		i = self._instalator() if self._instalator else instalator(pachet)
		self.ocupat, self.faza, self.mesaj, self.eroare = id_, "instalare", "", False

		def dupa():
			if not os.path.exists(AJUTOR):
				return _t("Instalarea nu a reușit. Verifică legătura la internet și încearcă din nou.")
			self.ocupat = None
			self.comanda(id_, "start")
			return None

		def asculta(inst):
			if inst.faza == "eroare":
				self._gata(inst.text(), True)
				inst.scoate_ascultator(asculta)
			elif inst.faza == "gata":
				inst.scoate_ascultator(asculta)
			else:
				self.mesaj = inst.text()
		i.adauga_ascultator(asculta)
		i.porneste(dupa)
		self.mesaj = i.text()
		return True


def _fir(lucru, gata):
	"""lucru() pe un fir, gata(rezultat, eroare) pe firul interfetei (reactorul twisted) sau pe loc fara el."""
	def alearga():
		rez, err = None, None
		try:
			rez = lucru()
		except Exception as e:
			err = e
		try:
			from twisted.internet import reactor
			reactor.callFromThread(gata, rez, err)
		except ImportError:
			gata(rez, err)
	t = threading.Thread(target=alearga, name="HdsServereMedia")
	t.daemon = True
	t.start()


_INSTALATOARE = {}


def instalator(pachet):
	"""Instalarea unui pachet al serverelor (o singura data per pachet), pe masina de stari a programului Vu+ din
	cautarea oarba (Components/HdsCautareOarba.InstalareVuplus: catalogul, lista de pe internet, lucrarea opkg)."""
	if pachet not in PACHETE:
		raise ValueError(pachet)
	if pachet not in _INSTALATOARE:
		_INSTALATOARE[pachet] = _clasaInstalare()(pachet)
	return _INSTALATOARE[pachet]


def _clasaInstalare():
	from Components import HdsCautareOarba as O

	class InstalarePachet(O.InstalareVuplus):
		TEXTE = {
			"citesc": N_("Citesc lista de programe (%s)."),
			"lista": N_("Descarc lista de programe de pe internet (%s)."),
			"astept": N_("Aștept să se termine altă instalare (%s)."),
			"instalare": N_("Instalez serverul (%s). Pornește singur după aceea."),
		}

		def __init__(self, pachet, **k):
			O.InstalareVuplus.__init__(self, **k)
			self.pachet = pachet

		def text(self):
			if self.in_curs():
				return _t(self.TEXTE[self.faza]) % O._ceas_text(self._timp() - self._din)
			if self.esec_recent():
				return self.eroare
			return ""

		def _catalog(self, catalog, eroare, n=None):
			if (n is not None and n != self._citire) or self.faza != "citesc":
				return
			if eroare is not None or catalog is None:
				return self._esec(_t("Nu am putut citi lista de programe. Încearcă din nou."))
			X = self.X()
			p = catalog._toate.get(self.pachet)
			if p is None:
				if self._lista_ceruta:
					motiv = self._motiv_lista()
					if motiv:
						return self._esec(_t("Lista de programe de pe internet nu s-a descărcat: %s") % motiv)
					return self._esec(_t("Serverul nu e încă în lista de programe pentru acest receptor. Verifică legătura la internet și încearcă din nou."))
				self._descarca_lista()
				self._pas("lista")
				return
			if self._ocupat():
				self._pas("astept")
				return
			ocupat = X.motivOcupat()
			if ocupat is not None:
				return self._esec(ocupat[0])
			plan, eroare_plan = X.planInstalare(catalog, p)
			if plan is None:
				return self._esec(eroare_plan[0])
			from Components.PluginComponent import plugins
			plan["repornire"] = False
			self._pas("instalare")
			self.lucrare = X.pornesteLucrarea(plan, plugins=plugins, din_web=False)
			self.lucrare.asculta(self._lucrare)

		def _lucrare(self, fel, *date):
			if fel != "gata" or self.faza != "instalare":
				return
			l, self.lucrare = self.lucrare, None
			rez = getattr(l, "rezultat", None) or {}
			if rez and not rez.get("reusit"):
				motiv = rez.get("stare") or ""
				return self._esec(_t("Serverul nu s-a instalat: %s") % motiv if motiv else _t("Serverul nu s-a putut instala."))
			self.faza = "gata"
			self._opreste_ceasul()
			dupa, self.dupa = self.dupa, None
			refuz = dupa() if dupa is not None else None
			if refuz:
				return self._esec(refuz)
			self._anunta()
	return InstalarePachet


lucrare = Lucrare()


# ---------------------------------------------------------------- ce vede omul (ecranul si pagina web)

def comuta(id_, session=None, stari=None, etc=ETC, L=None):
	"""OK pe un server: pornit -> oprit; oprit/cazut -> pornit; lipsa -> instalare din feed, apoi pornit.
	Intoarce (pornit_lucrarea, mesaj)."""
	L = L or lucrare
	s = server(id_)
	if s is None:
		return False, ""
	if not disponibil(s):
		return False, _t(T_JELLYFIN_NU)
	if L.ocupat:
		return False, _t("Așteaptă să se termine lucrarea de acum.")
	st = (stari or stareRecenta() or {}).get(id_, {}).get("stare", "lipsa")
	mesaj = _t("Se instalează serverul. Pornește singur după aceea.") if st == "lipsa" else ""
	return L.comutaServer(id_, pachetPentru(s, etc), session), mesaj


def schimbaMotorDlna(motor, stari=None, etc=ETC, L=None):
	"""Alt motor DLNA: DLNA pornit se opreste pe cel vechi si porneste pe cel nou (instalat la nevoie)."""
	L = L or lucrare
	if motor not in MOTOARE_DLNA or motor == motorDlna(etc):
		return False
	return L.schimbaMotor(motor, etc)


LISTE_OPKG = "/var/lib/opkg/lists"
_IN_FEED = {}      # semnul listelor (nume, mtime, marime) -> set-ul pachetelor serverelor gasite in ele


def pacheteInFeed(dosar=None):
	"""Pachetele serverelor (PACHETE) prezente in listele opkg descarcate; citite o data pe semnul listelor."""
	dosar = dosar or LISTE_OPKG
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return frozenset()
	semn = []
	for n in nume:
		try:
			st = os.stat(os.path.join(dosar, n))
		except OSError:
			continue
		semn.append((n, int(st.st_mtime), st.st_size))
	semn = tuple(semn)
	if semn in _IN_FEED:
		return _IN_FEED[semn]
	gasite = set()
	for n, _m, _s in semn:
		try:
			with open(os.path.join(dosar, n), "rb") as f:
				for rand in f:
					if rand.startswith(b"Package: "):
						p = rand[9:].strip().decode("ascii", "replace")
						if p in PACHETE:
							gasite.add(p)
		except (IOError, OSError):
			continue
	_IN_FEED.clear()
	_IN_FEED[semn] = frozenset(gasite)
	return _IN_FEED[semn]


def randuri(stari=None, masina=None, etc=ETC, L=None, in_feed=None, trasaturi=None, mem_kb=None):
	"""Randurile ecranului si ale paginii web: id, titlu, descriere, stare (cheie si text), adresa, nota (stari None = starea recenta).
	Un server care nu e instalat si nu e nici in lista de programe (de pilda Navidrome, pana vine pachetul lui) nu se arata;
	Jellyfin unde .NET nu merge (ARM fara NEON, MIPS, SH4, sub 1 GB) se arata, cu explicatia (omul afla de ce nu merge si ce
	merge in loc)."""
	if masina is None or trasaturi is None or mem_kb is None:
		m, t, k = masinaCurenta()
		masina = m if masina is None else masina
		trasaturi = t if trasaturi is None else trasaturi
		mem_kb = k if mem_kb is None else mem_kb
	L = L or lucrare
	stari = stari if stari is not None else stareRecenta()
	in_feed = pacheteInFeed() if in_feed is None else in_feed
	rez = []
	for s in SERVERE:
		d = stari.get(s["id"], {})
		if (disponibil(s, masina, trasaturi, mem_kb) and d.get("stare", "lipsa") == "lipsa" and L.ocupat != s["id"]
				and pachetPentru(s, etc) not in in_feed):
			continue
		if not disponibil(s, masina, trasaturi, mem_kb):
			cheie = "indisponibil"
		elif L.ocupat == s["id"]:
			cheie = L.faza or "lucru"
		else:
			cheie = d.get("stare", "lipsa")
		titlu = _t(s["titlu"])
		if s["id"] == "dlna":
			titlu += " · " + ("Gerbera" if motorDlna(etc) == "gerbera" else "MiniDLNA")
		a = adresa(s, etc)
		if cheie == "indisponibil":
			nota = _t(T_JELLYFIN_NU)
		elif a:
			nota = _t(T_ADRESA) % a
		else:
			nota = _t(T_DLNA_SINGUR)
		rez.append({"id": s["id"], "titlu": titlu, "descriere": _t(s["descriere"]), "stare": cheie,
			"text_stare": _t(T_STARE.get(cheie, T_STARE["oprit"])), "adresa": a or "", "nota": nota,
			"port": portPentru(s, etc), "pachet": pachetPentru(s, etc), "disponibil": cheie != "indisponibil"})
	return rez


def dosareFolosite(fel, ruleaza=None, exista=os.path.exists):
	if fel not in FELURI_DOSARE:
		raise ValueError(fel)
	if not exista(AJUTOR):
		return []
	cod, iesire, _e = (ruleaza or _ruleaza)(["dosare", fel])
	return [r for r in iesire.splitlines() if r.strip()] if cod == 0 else []


T_NIMIC = N_("Serverele apar aici după ce lista de programe le are. Descarcă lista din Extensii (tasta verde), apoi revino.")


def starePublica(masina=None, etc=ETC, L=None, stari=None, in_feed=None, trasaturi=None, mem_kb=None):
	L = L or lucrare
	if masina is None or trasaturi is None or mem_kb is None:
		m, t, k = masinaCurenta()
		masina = m if masina is None else masina
		trasaturi = t if trasaturi is None else trasaturi
		mem_kb = k if mem_kb is None else mem_kb
	return {"servere": randuri(stari=stari, masina=masina, etc=etc, L=L, in_feed=in_feed, trasaturi=trasaturi, mem_kb=mem_kb),
		"motor_dlna": motorDlna(etc),
		"nimic": _t(T_NIMIC),
		"motoare_dlna": list(MOTOARE_DLNA), "ocupat": L.ocupat or "", "mesaj": L.mesaj or "", "eroare": bool(L.eroare),
		"jellyfin_merge": merge_dotnet(masina, trasaturi, mem_kb),
		"dosare": dict((f, {"alese": dosareAlese(f, etc)}) for f in FELURI_DOSARE)}
