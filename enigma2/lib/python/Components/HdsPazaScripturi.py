# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Scripturile de pornire ale modulelor de acces instalate din pachete se pun singure la loc cand le sterge altcineva (0.7.7).
Doar in imaginea HDSatelit.

De ce: unele pachete de module ale altor autori sterg la scoatere, cu un tipar larg, si scripturile altor module (de pilda
`rm -rf /etc/init.d/softcam.oscam*` in scriptul de dupa scoatere al unui pachet OSCam). Dupa scoaterea unui astfel de pachet,
modulele din feedul nostru ramaneau instalate (opkg le stie, programele lor sunt la locul lor), dar fara script: nu mai apareau
in Acces conditionat si nu mai porneau la pornirea receptorului, iar omul nu stia de ce.

Cum: pentru fiecare pachet instalat din categoria modulelor de acces (HdsPachete.categorie_din_nume), scripturile <fel>.<x> din
/etc/init.d scrise in lista lui de fisiere (<info_dir>/<pachet>.list) se copiaza in COPII cat exista (si din nou cand se schimba,
la o actualizare). Cand un astfel de script lipseste, desi pachetul e tot instalat si il tine in lista, se pune la loc din copie,
cu acelasi continut, executabil. Nimic nu se instaleaza si nu se descarca; legatura alegerii nu se atinge (cu scriptul la loc,
alegerea de dinainte merge iar). Cat timp opkg lucreaza (lacatul lui e tinut, se vede in /proc/locks), nu se pune nimic la loc:
o actualizare poate scoate si pune fisiere. Copiile pachetelor scoase se sterg.

Scripturile sterse inainte de prima copie (pachetul altuia scos pe o versiune fara paza) raman in LIPSA_FARA_COPIE si pachetele
lor se REINSTALEAZA SINGURE din feedul nostru (porneste_reinstalarea): opkg update, apoi `opkg install --force-reinstall` pe
fiecare pachet al carui script lipseste, numai daca cea mai noua versiune a lui e intr-un feed HD Satelit
(HdsModuleLipsa.provenienta), pe un fir separat, fara nimic pe ecran (greseala e a noastra, omul nu are ce face). O singura
incercare pe pornirea receptorului (semnul INCERCARE, in /tmp), numai cand opkg nu lucreaza si receptorul are ruta implicita
(RUTE), numai pe receptor (radacina /) si de pe firul enigma2; fiecare pas un rand in jurnal. Pachetele noastre repornesc singure
modulul ales la reinstalare (scriptul lor de dupa instalare); dupa aceea se mai uita o data si HdsModuleAcces
(dupa_pornirea_interfetei), care nu porneste modulul oprit de om.
Se cheama din HdsModuleAcces (inainte de lista aratata si dupa pornirea interfetei). Merge si pe PC (probele: `sistem` cu o
radacina de proba). Nu arunca."""
import os
import posixpath
import re
import stat
import threading
import uuid

try:
	from Components.HdsInterfeteCam import CATEGORIE_ACCES, DOSAR_SCRIPTURI, SCRIPT_MAXIM, Sistem, e_script_modul, feluri, \
		_CALE_ABSOLUTA, _desface, variabile_script
	from Components.HdsPachete import categorie_din_nume, citeste_configurarea, nume_valid, strofe_din_text
except ImportError:  # probe pe PC: modulul incarcat din dosarul Components
	from HdsInterfeteCam import CATEGORIE_ACCES, DOSAR_SCRIPTURI, SCRIPT_MAXIM, Sistem, e_script_modul, feluri, \
		_CALE_ABSOLUTA, _desface, variabile_script
	from HdsPachete import categorie_din_nume, citeste_configurarea, nume_valid, strofe_din_text

COPII = '/var/lib/hds-scripturi-module'
LACAT_OPKG = '/run/opkg.lock'
LACATE = '/proc/locks'
LISTA_MAXIM = 1024 * 1024
STARE_MAXIM = 8 * 1024 * 1024
_lacat = threading.RLock()
_memorie = {'cheie': None, 'pachete': {}}    # starea opkg citita ultima data: (mtime, marime) -> {pachet: [cale script]}
# scripturile tinute de un pachet instalat care lipsesc fara sa avem copie (sterse inainte de prima copie); la fiecare sincronizare
LIPSA_FARA_COPIE = set()
_lipsa_plan = {'radacina': None, 'lipsa': None, 'pachete': (), 'semne': {}}
INCERCARE = '/tmp/.hds-scripturi-reinstalare'   # tmpfs: o singura reinstalare pe pornirea receptorului
RUTE = '/proc/net/route'
TERMEN_UPDATE_S = 300
TERMEN_INSTALARE_S = 600
_reinstalare = {'lucrare': None}
_NUME_SCRIPT = re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,31}\.[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$')
_DATE_ACCES = ('.conf', '.server', '.user', '.key', '.keys')


def _semn(cale):
	try:
		s = os.lstat(cale)
	except FileNotFoundError:
		return None
	rez = [s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns]
	if stat.S_ISLNK(s.st_mode):
		try:
			t = os.stat(cale)
			tinta = [t.st_dev, t.st_ino, t.st_mode, t.st_size, t.st_mtime_ns, t.st_ctime_ns]
		except FileNotFoundError:
			tinta = None
		rez.extend([os.path.realpath(cale), tinta])
	return rez


class Fotografie(Sistem):
	"""Numai citire. Retine si directoarele, inclusiv aparitii dupa scanare."""
	def __init__(self, sistem):
		super().__init__(sistem.radacina)
		self.sistem = sistem
		self.semne = {}
		self.urmarite = set()

	def cale(self, p):
		c = self.sistem.cale(p)
		self.semne.setdefault(p, _semn(c))
		self.urmarite.add(p)
		return c

	def citeste(self, p, maxim=STARE_MAXIM):
		self.cale(p)
		return self.sistem.citeste(p, maxim)

	def listeaza(self, p):
		self.cale(p)
		return self.sistem.listeaza(p)

	def legatura(self, p):
		self.cale(p)
		return self.sistem.legatura(p)

	def executabil(self, p):
		self.cale(p)
		return self.sistem.executabil(p)

	def configurare(self):
		for p in ('/etc/opkg.conf', '/etc/opkg', '/etc/opkg/opkg.conf'):
			self.cale(p)
		try:
			for n in self.listeaza('/etc/opkg'):
				if n.endswith('.conf'):
					self.cale('/etc/opkg/' + n)
		except OSError:
			pass
		return citeste_configurarea(self.radacina)

	def incheie(self, fel, generatie, operatii, lipsa=()):
		if any(_semn(self.sistem.cale(p)) != s for p, s in self.semne.items()):
			raise ValueError('Stare schimbata in timpul scanarii')
		return dict(versiune=1, identitate=uuid.uuid4().hex, generatie=generatie,
			radacina=self.radacina, fel=fel, semne=self.semne, operatii=operatii,
			lipsa=sorted(lipsa), pid=os.getpid())


def _operatie(s, fel, cale, date=None, surse=(), fapte=(), **kw):
	# Parintii lipsa sunt urmariti: aparitia lor invalideaza planul.
	dependente = list(surse)
	for p in (cale,) + tuple(surse):
		s.cale(p)
		q = posixpath.dirname(p)
		while q and q != '/':
			s.cale(q)
			if q not in dependente:
				dependente.append(q)
			q = posixpath.dirname(q)
	return dict(fel=fel, cale=cale, date=date, surse=dependente, fapte=list(fapte), **kw)


def pregateste_plan(sistem=None, generatie=0, separat=None):
	"""Pe lucrator: citirile reale se trimit procesului de date existent.

	Sistemele injectate de probe isi pastreaza contractul local. Nicio functie
	sau instanta nu este trimisa copilului; doar radacina si generatia.
	"""
	sistem = sistem or Sistem()
	if separat is None:
		separat = os.name == 'posix' and sistem.radacina in ('/', '')
	if separat:
		from Tools.HdsProcesLent import ruleaza
		return ruleaza('Components.HdsPazaScripturi',
			dict(radacina=sistem.radacina, generatie=generatie))
	return _plan_local(sistem, generatie)


class AplicarePlan(object):
	"""Un singur pas finit: o verificare stat sau o tranzactie de fisier.

	Proprietarul furnizeaza generatia la FIECARE pas. Lockul nu ramane tinut
	intre ticuri. La refuz/eroare pasii deja incheiati raman valizi, iar cel
	curent revine atomic; urmatoarea scanare reia numai diferentele ramase.
	"""
	def __init__(self, sistem, plan, fel, identitate, generatie, executa):
		if plan.get('versiune') != 1 or plan.get('fel') != fel or \
				plan.get('radacina') != sistem.radacina or plan.get('identitate') != identitate or \
				plan.get('generatie') != generatie:
			raise ValueError('Identitate de plan invalida')
		self.sistem, self.plan, self.executa = sistem, plan, executa
		self.semne = dict(plan['semne'])
		self.aliasuri = {}
		for p, s in self.semne.items():
			if s and len(s) > 6:
				self.aliasuri.setdefault(s[6], set()).add(p)
		self.verificari = iter(self.semne)
		self.operatii = iter(plan['operatii'])
		self.generatie = generatie
		self.facute = []
		self.gata = False
		self.reusit = False
		self._validat = False
		self._final = None
		# Directoarele detecteaza aparitii/disparitii, configurarea si statusul
		# invalideaza toate actiunile, nu numai fisierul care urmeaza.
		self.garzi = plan['garzi']

	def _verifica(self, p):
		if _semn(self.sistem.cale(p)) != self.semne[p]:
			raise ValueError('Plan invechit')

	def pas(self, generatie):
		# Aplicarea de pe GUI nu asteapta o sincronizare compatibila in curs.
		if not _lacat.acquire(blocking=False):
			return True
		try:
			return self._pas(generatie)
		finally:
			_lacat.release()

	def _pas(self, generatie):
		if self.gata:
			return False
		try:
			if generatie != self.generatie:
				raise ValueError('Plan anulat')
			if not self._validat:
				try:
					self._verifica(next(self.verificari))
					return True
				except StopIteration:
					self._validat = True
					return True
			try:
				op = next(self.operatii)
			except StopIteration:
				if self._final is None:
					self._final = iter(self.semne)
				try:
					self._verifica(next(self._final))
					return True
				except StopIteration:
					pass
				for p in self.garzi:
					self._verifica(p)
				self.gata = True
				self.reusit = True
				return False
			for p in self.garzi:
				self._verifica(p)
			for p in [op['cale']] + op['surse']:
				self._verifica(p)
			if opkg_lucreaza(self.sistem):
				raise ValueError('opkg ocupat')
			rezultat = self.executa(self.sistem, op)
			# Numai dependentele schimbate de aceasta tranzactie. O modificare
			# externa a altei surse nu este absorbita in fotografie.
			modificate = [op['cale']] + op.get('schimbate', [])
			actualizate, tinte = set(), set()
			for p in modificate:
				q = p
				while q and q != '/':
					if q in self.semne:
						vechi = self.semne[q]
						if vechi and len(vechi) > 6:
							self.aliasuri[vechi[6]].discard(q)
						self.semne[q] = _semn(self.sistem.cale(q))
						nou = self.semne[q]
						if nou and len(nou) > 6:
							self.aliasuri.setdefault(nou[6], set()).add(q)
						actualizate.add(q)
						tinte.add(os.path.realpath(self.sistem.cale(q)))
					q = posixpath.dirname(q)
			for tinta in tinte:
				for p in self.aliasuri.get(tinta, ()):
					if p in actualizate:
						continue
					acum = _semn(self.sistem.cale(p))
					if not acum or acum[:7] != self.semne[p][:7]:
						raise ValueError('Legatura schimbata')
					self.semne[p] = acum
			if rezultat is not False:
				self.facute.extend(tuple(x) for x in op['fapte'])
			return True
		except Exception:
			self.gata = True
			raise


class PregatirePlanuri(object):
	"""Proprietar in parinte: o citire si un singur ultim succesor.

	Cititorul si ceasul sunt cele ale interfetei. Callbackurile raman aici;
	copilul primeste exclusiv dictionarul inchis din pregateste_plan.
	"""
	def __init__(self, cititor, programeaza=None):
		self.cititor = cititor
		self.programeaza = programeaza
		self.ceas = None
		self.generatie = 0
		self.ocupat = False
		self.urmatoare = None
		self.aplicare = None
		self._cerere = None

	def in_curs(self):
		return self.ocupat

	def cere(self, sistem, dupa):
		self.generatie += 1
		self.urmatoare = (sistem, dupa, self.generatie)
		if not self.ocupat:
			self._incepe()

	def anuleaza(self):
		self.generatie += 1
		self.urmatoare = None
		# Citirea pura in curs se recolteaza prin mecanismul existent. Nu
		# pornim un alt copil in paralel cu cel al cererii retrase.

	def _incepe(self):
		if self.urmatoare is None:
			self.ocupat = False
			return
		self.ocupat = True
		self._cerere, self.urmatoare = self.urmatoare, None
		self.modul = 0
		self.fapte = []
		self._citeste()

	def _citeste(self):
		s, _, g = self._cerere
		if g != self.generatie:
			self._termina(ValueError('Pregatire inlocuita'))
			return
		if self.modul == 0:
			import sys
			m = sys.modules[__name__]
		else:
			try:
				from Components import HdsAdaptorModule as m
			except ImportError:
				import HdsAdaptorModule as m
		self.m = m
		def lucru():
			p = m.pregateste_plan(s, g)
			return m.aplica_plan(s, p, p['identitate'], g)
		try:
			if not self.cititor.porneste(lucru, self._gata_plan):
				raise RuntimeError('Cititor ocupat')
		except Exception as e:
			self._termina(e)

	def _gata_plan(self, aplicare, eroare):
		if eroare is not None:
			self._termina(eroare)
			return
		self.aplicare = aplicare
		try:
			self._agendeaza()
		except Exception as e:
			self._termina(e)

	def _agendeaza(self):
		if self.programeaza is not None:
			self.programeaza(self._tic)
			return
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._tic)
		self.ceas.start(1, True)

	def _tic(self):
		try:
			if self.aplicare.pas(self.generatie):
				self._agendeaza()
				return
			if self.modul == 0:
				publica_plan(self.aplicare)
			self.fapte.extend(self.aplicare.facute)
			self.aplicare = None
			self.modul += 1
			if self.modul < 2:
				self._citeste()
			else:
				self._termina(None)
		except Exception as e:
			self._termina(e)

	def _termina(self, eroare):
		_, dupa, g = self._cerere
		self.aplicare = None
		self.ocupat = False
		try:
			if g == self.generatie:
				dupa(self.fapte, eroare)
		except Exception as e:
			_jurnal('callback pregatire: %r' % (e,))
		finally:
			if not self.ocupat:
				self._incepe()


def _drept_script(sistem, cale):
	"""DSC7 (REGULA 0, 22.11.2026): scriptul de modul fara drept de rulare il primeste (chmod +x). Raman numai verificarile
	de functionare: fisier obisnuit (nu legatura sau dosar), fara drept de rulare deja pus, nu e gol, opkg nu lucreaza."""
	try:
		st = os.stat(cale, follow_symlinks=False)
		if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o111 or st.st_size == 0 or opkg_lucreaza(sistem):
			return False
		os.chmod(cale, stat.S_IMODE(st.st_mode) | 0o111)
		return True
	except (OSError, IOError):
		return False


def _drepturi_scripturi(sistem):
	"""Dreptul de rulare pentru scripturile modulelor din /etc/init.d care nu il au (pachetele altora uita uneori chmod) si,
	CAM0612A, pentru programele scrise in ele (_drepturi_programe)."""
	if opkg_lucreaza(sistem):
		return []
	try:
		dosar = sistem.cale(DOSAR_SCRIPTURI)
		feluri_ = feluri(sistem)
		facute = []
		for nume in sorted(os.listdir(dosar)):
			if not _NUME_SCRIPT.fullmatch(nume) or nume.lower().endswith(_DATE_ACCES):
				continue
			if e_script_modul(nume, feluri_):
				if _drept_script(sistem, os.path.join(dosar, nume)):
					facute.append(('drept de rulare', DOSAR_SCRIPTURI + '/' + nume))
				facute.extend(_drepturi_programe(sistem, DOSAR_SCRIPTURI + '/' + nume))
		for fel in feluri_:
			facute.extend(_drepturi_dosar(sistem, '/usr/' + fel + 's'))
		return facute
	except (OSError, IOError):
		return []


# CAM0612A (06.12.2026, forum 789 #6239, stora1976, Vu+ Duo 4K 0.8.0; randurile JAKITAKI din 18.11, Satedu p190564): pachetele
# de module ale altor autori isi pun uneori PROGRAMUL fara drept de rulare (copiat din /tmp in postinst, fara chmod), iar
# scriptul lor de pornire iese fara sa porneasca nimic; managerii de module ai altor imagini fac chmod 755 pe programele
# modulelor inainte de pornire. Aici, la fel ca la scripturi: un fisier obisnuit (nu legatura), nescris de opkg chiar acum,
# negol, fara niciun drept de rulare, care e un program (antet ELF sau „#!”) si e scris in scriptul unui modul sau sta in
# dosarul programelor felului (/usr/<fel>s), primeste dreptul de rulare (chmod +x). Configurarile si cheile (text fara „#!”)
# nu se ating niciodata: nu au antetul unui program.
_ANTET_PROGRAM = (b'\x7fELF', b'#!')
_PROGRAME_MAXIM = 64
_FARA_DREPT = ('/etc/', '/proc/', '/sys/', '/dev/')


def _e_program_fara_drept(cale):
	try:
		st = os.stat(cale, follow_symlinks=False)
		if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o111 or st.st_size < 4:
			return False
		with open(cale, 'rb') as fh:
			antet = fh.read(4)
		return antet.startswith(_ANTET_PROGRAM)
	except (OSError, IOError):
		return False


def _da_drept(sistem, p):
	c = sistem.cale(p)
	if not _e_program_fara_drept(c):
		return False
	try:
		os.chmod(c, stat.S_IMODE(os.stat(c, follow_symlinks=False).st_mode) | 0o111)
		return True
	except OSError:
		return False


def _drepturi_programe(sistem, script):
	"""[('drept de rulare', cale)] pentru programele fara drept scrise in `script` (caile absolute, cu variabilele simple
	desfacute, ca la citirea listei)."""
	try:
		text = sistem.citeste(script, SCRIPT_MAXIM)
	except (OSError, IOError):
		return []
	facute, vazute = [], set()
	for m in _CALE_ABSOLUTA.finditer(_desface(text, variabile_script(text, posixpath.basename(script).split('.', 1)[-1]))):
		p = m.group(1).rstrip('/')
		if not p or p in vazute or p.startswith(_FARA_DREPT):
			continue
		vazute.add(p)
		if len(vazute) > _PROGRAME_MAXIM * 4:
			break
		if _da_drept(sistem, p):
			facute.append(('drept de rulare', p))
	return facute


def _drepturi_dosar(sistem, dosar):
	"""[('drept de rulare', cale)] pentru programele fara drept din dosarul programelor unui fel (/usr/<fel>s)."""
	try:
		nume = sorted(os.listdir(sistem.cale(dosar)))[:_PROGRAME_MAXIM]
	except OSError:
		return []
	return [('drept de rulare', dosar + '/' + n) for n in nume if _da_drept(sistem, dosar + '/' + n)]


def _jurnal(text):
	print("[HdsPazaScripturi] %s" % text)


def _cheie_stare(sistem, fisier):
	try:
		st = os.stat(sistem.cale(fisier))
	except OSError:
		return None
	return (st.st_mtime, st.st_size)


def scripturile_pachetelor(sistem, conf=None, memoreaza=True):
	"""{pachet: [cale <fel>.<x> din DOSAR_SCRIPTURI]} pentru pachetele instalate din categoria modulelor de acces, din starea
	opkg si listele lor de fisiere; citite din nou numai cand fisierul de stare s-a schimbat."""
	conf = conf or citeste_configurarea(sistem.radacina)
	cheie = (sistem.radacina, _cheie_stare(sistem, conf.status_file))
	if memoreaza and cheie[1] is not None and _memorie['cheie'] == cheie:
		return _memorie['pachete']
	feluri_ = feluri(sistem)
	rez = {}
	try:
		text = sistem.citeste(conf.status_file, STARE_MAXIM)
	except (OSError, IOError):
		text = ''
	for s in strofe_din_text(text):
		n = s.get('package', '')
		st = s.get('status', '').split()
		if not nume_valid(n) or 'installed' not in st or 'not-installed' in st or categorie_din_nume(n) != CATEGORIE_ACCES:
			continue
		try:
			randuri = sistem.citeste(posixpath.join(conf.info_dir, n + '.list'), LISTA_MAXIM).splitlines()
		except (OSError, IOError):
			continue
		for r in randuri:
			cale = r.split('\t', 1)[0].strip()
			if posixpath.dirname(cale) == DOSAR_SCRIPTURI and e_script_modul(posixpath.basename(cale), feluri_):
				rez.setdefault(n, []).append(cale)
	if memoreaza:
		_memorie.update(cheie=cheie, pachete=rez)
	return rez


def opkg_lucreaza(sistem):
	"""True cand cineva tine lacatul opkg (LACAT_OPKG, cautat dupa inode in LACATE)."""
	try:
		ino = os.stat(sistem.cale(LACAT_OPKG)).st_ino
	except OSError:
		return False
	try:
		text = sistem.citeste(LACATE, 256 * 1024)
	except (OSError, IOError):
		return False
	for r in text.splitlines():
		parti = r.split()
		for p in parti:
			if p.count(':') == 2 and p.rsplit(':', 1)[1] == str(ino):
				return True
	return False


def _scrie(cale, date):
	dosar, nume = os.path.split(cale)
	if not os.path.isdir(dosar):
		os.makedirs(dosar)
	nou = os.path.join(dosar, '.%s.hds-%d' % (nume, os.getpid()))
	try:
		with open(nou, 'wb') as fh:
			fh.write(date)
		os.chmod(nou, 0o755)
		os.replace(nou, cale)
	except (OSError, IOError):
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _citeste_octeti(cale):
	with open(cale, 'rb') as fh:
		return fh.read(SCRIPT_MAXIM + 1)


def _plan_local(sistem, generatie=0):
	s = Fotografie(sistem)
	conf = s.configurare()
	# Fiecare plan reciteste starea/manifeste, inclusiv in-place cu aceeasi ora.
	pachete = scripturile_pachetelor(s, conf, memoreaza=False)
	s.cale(conf.info_dir)
	s.cale(COPII)
	operatii, pastrate, lipsa = [], set(), set()
	feluri_ = feluri(s)
	try:
		nume_scripturi = sorted(s.listeaza(DOSAR_SCRIPTURI))
	except OSError:
		nume_scripturi = []
	for n in nume_scripturi:
		if not _NUME_SCRIPT.fullmatch(n) or n.lower().endswith(_DATE_ACCES) or not e_script_modul(n, feluri_):
			continue
		p = DOSAR_SCRIPTURI + '/' + n
		st = _semn(s.cale(p))
		if st and stat.S_ISREG(st[2]) and not st[2] & 0o111 and st[3]:
			operatii.append(_operatie(s, 'drept', p, mod=stat.S_IMODE(st[2]),
				fapte=[('drept de rulare', p)]))
	for pachet in sorted(pachete):
		manifest = posixpath.join(conf.info_dir, pachet + '.list')
		for cale in pachete[pachet]:
			nume = posixpath.basename(cale)
			copie = posixpath.join(COPII, pachet, nume)
			pastrate.add((pachet, nume))
			real = s.cale(cale)
			st = _semn(real)
			sc = _semn(s.cale(copie))
			if st is not None:
				if not stat.S_ISREG(st[2]):
					continue
				if sc and (sc[3], sc[4]) == (st[3], st[4]):
					continue
				date = _citeste_octeti(real)
				if len(date) > SCRIPT_MAXIM:
					continue
				try:
					vechi = _citeste_octeti(s.cale(copie))
				except OSError:
					vechi = None
				fapte = [('copiat', cale)] if vechi != date else []
				operatii.append(_operatie(s, 'copie', copie, date.decode('latin1'),
					surse=(cale, manifest), fapte=fapte, scrie=vechi != date, ora=st[4]))
			elif not sc or not stat.S_ISREG(sc[2]):
				lipsa.add(cale)
			else:
				date = _citeste_octeti(s.cale(copie))
				if len(date) <= SCRIPT_MAXIM:
					operatii.append(_operatie(s, 'restaureaza', cale, date.decode('latin1'),
						surse=(copie, manifest), fapte=[('pus la loc', cale)]))
	try:
		dosare = sorted(s.listeaza(COPII))
	except OSError:
		dosare = []
	for pachet in dosare:
		d = COPII + '/' + pachet
		manifest = posixpath.join(conf.info_dir, pachet + '.list')
		try:
			fisiere = sorted(s.listeaza(d))
		except OSError:
			continue
		for n in fisiere:
			if (pachet, n) not in pastrate and not n.startswith('.'):
				operatii.append(_operatie(s, 'sterge', d + '/' + n,
					surse=(manifest,), fapte=[('copie stearsa', pachet + '/' + n)]))
		operatii.append(_operatie(s, 'dosar', d, surse=(manifest,)))
	plan = s.incheie('paza', generatie, operatii, lipsa)
	plan['pachete_lipsa'] = sorted(p for p, cai in pachete.items() if any(c in lipsa for c in cai))
	plan['garzi'] = [p for p in s.semne if p.startswith('/etc/opkg') or
		p in (conf.status_file, conf.info_dir, DOSAR_SCRIPTURI, COPII)]
	return plan


def _executa_plan(sistem, op):
	c = sistem.cale(op['cale'])
	fel = op['fel']
	if fel == 'drept':
		rezultat = _drept_script(sistem, c)
		if rezultat is False and os.name == 'posix' and not os.lstat(c).st_mode & 0o111:
			raise OSError('Dreptul de rulare nu a fost aplicat')
		return rezultat
	elif fel in ('copie', 'restaureaza'):
		if fel == 'restaureaza' or op['scrie']:
			_scrie(c, op['date'].encode('latin1'))
		if fel == 'copie':
			try:
				os.utime(c, ns=(op['ora'], op['ora']))
			except OSError:
				pass  # ca in contractul initial: data copiei este doar optimizare
	elif fel == 'sterge':
		os.remove(c)
	elif fel == 'dosar':
		try:
			os.rmdir(c)
		except OSError:
			pass  # dosarul nevid ramane, inclusiv fisierele ascunse
	else:
		raise ValueError('Operatie de paza necunoscuta')


def aplica_plan(sistem, plan, identitate, generatie):
	return AplicarePlan(sistem, plan, 'paza', identitate, generatie, _executa_plan)


def publica_plan(aplicare):
	if not aplicare.reusit:
		raise ValueError('Plan neincheiat')
	lipsa = set(aplicare.plan['lipsa'])
	for p in sorted(lipsa - LIPSA_FARA_COPIE):
		aplicare.facute.append(('lipsa fara copie', p))
	LIPSA_FARA_COPIE.clear()
	LIPSA_FARA_COPIE.update(lipsa)
	_lipsa_plan.update(radacina=aplicare.sistem.radacina, lipsa=lipsa,
		pachete=aplicare.plan['pachete_lipsa'],
		semne={p: s for p, s in aplicare.semne.items() if
			(p in aplicare.garzi and p not in (DOSAR_SCRIPTURI, COPII)) or
			p.endswith('.list') or p in lipsa or (s is None and p.startswith(COPII + '/'))})


def _sincronizeaza(sistem):
	plan = pregateste_plan(sistem)
	a = aplica_plan(sistem, plan, plan['identitate'], plan['generatie'])
	while a.pas(plan['generatie']):
		pass
	publica_plan(a)
	return a.facute


def pachete_de_reinstalat(sistem):
	"""[pachet] instalate al caror script <fel>.<x> e in LIPSA_FARA_COPIE (dupa ultima sincronizare)"""
	if _lipsa_plan['radacina'] == sistem.radacina and _lipsa_plan['lipsa'] == LIPSA_FARA_COPIE:
		if any(_semn(sistem.cale(p)) != s for p, s in _lipsa_plan['semne'].items()):
			return []  # proprietarul cere o scanare noua, nu reinstaleaza un plan vechi
		return list(_lipsa_plan['pachete'])
	pachete = scripturile_pachetelor(sistem)
	return sorted(p for p, cai in pachete.items() if any(c in LIPSA_FARA_COPIE for c in cai))


def are_retea(sistem):
	"""True cand receptorul are ruta implicita (destinatia 00000000 in RUTE)"""
	try:
		text = sistem.citeste(RUTE, 64 * 1024)
	except (OSError, IOError):
		return False
	for r in text.splitlines()[1:]:
		parti = r.split()
		if len(parti) > 3 and parti[1] == '00000000':
			try:
				if int(parti[3], 16) & 1:
					return True
			except ValueError:
				continue
	return False


def reinstaleaza(rad, pachete, ruleaza=None, al_nostru=None, opkg=None):
	"""Pe firul lucrarii: opkg update, apoi `install --force-reinstall` pe fiecare pachet din feedul nostru. [(pachet, rezultat)];
	rezultat: 'gata', 'strain' (nu e din feedul nostru), 'fara opkg' sau 'cod <n>: <ultimele randuri>'."""
	try:
		from Components import HdsModulNepornit as N
		from Components import HdsReinstalare as R
	except ImportError:  # probe pe PC
		import HdsModulNepornit as N
		import HdsReinstalare as R
	ruleaza = ruleaza or N._ruleaza
	al_nostru = al_nostru or N._al_nostru
	comanda = R._opkg(rad, opkg)
	if comanda is None:
		return [(p, 'fara opkg') for p in pachete]
	cod, iesire = ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S)
	if cod != 0:
		_jurnal("opkg update: cod %s (%s)" % (cod, N._scurt(iesire)))
	rez = []
	for p in pachete:
		if not al_nostru(p):
			rez.append((p, 'strain'))
			continue
		cod, iesire = ruleaza(comanda + ['install', '--force-reinstall', p], TERMEN_INSTALARE_S)
		rez.append((p, 'gata' if cod == 0 else 'cod %s: %s' % (cod, N._scurt(iesire))))
	return rez


def _dupa_reinstalare(rezultat, eroare, sistem=None, dupa=None):
	"""Pe firul enigma2: randurile in jurnal, copiile scripturilor puse la loc, apoi HdsModuleAcces porneste modulul ales care
	nu ruleaza (fara cel oprit de om)."""
	_reinstalare['lucrare'] = None
	if eroare:
		_jurnal("reinstalarea: %s" % eroare)
	for p, r in rezultat or []:
		_jurnal("reinstalarea %s: %s" % (p, r))
	sincronizeaza(sistem)
	try:
		if dupa is None:
			try:
				from Components import HdsModuleAcces as H
			except ImportError:
				import HdsModuleAcces as H
			H.uita_esecurile()     # CAM0612A: pauza de dupa un esec nu tine modulul reparat acum
			dupa = H.dupa_pornirea_interfetei
		dupa()
	except Exception as e:
		_jurnal("dupa reinstalare: %r" % (e,))


def porneste_reinstalarea(sistem, lucrare=None, ruleaza=None, al_nostru=None, opkg=None, dupa=None):
	"""Reinstalarea automata a pachetelor cu scripturi sterse fara copie (vezi sus). Intoarce pachetele trimise la reinstalare,
	sau [] cand nu e cazul acum (nimic lipsa, incercarea pe pornirea asta s-a facut deja, una in lucru, opkg lucreaza, fara
	retea). `lucrare(functie, la_sfarsit)` (HdsImportSurse.Lucrare), `ruleaza`, `al_nostru`, `opkg` si `dupa` se dau la probe.
	Nu arunca."""
	try:
		if _reinstalare['lucrare'] is not None or sistem.exista(INCERCARE):
			return []
		pachete = pachete_de_reinstalat(sistem)
		if not pachete or opkg_lucreaza(sistem) or not are_retea(sistem):
			return []
		with open(sistem.cale(INCERCARE), 'w') as fh:
			fh.write(' '.join(pachete) + '\n')
		_jurnal("scripturi sterse fara copie (%s): reinstalez din feedul HD Satelit %s" % (
			', '.join(sorted(LIPSA_FARA_COPIE)), ', '.join(pachete)))
		if lucrare is None:
			from Components.HdsImportSurse import Lucrare as lucrare
		rad = sistem.radacina
		_reinstalare['lucrare'] = True    # ocupat inainte de fir: o lucrare care termina pe loc il elibereaza ea insasi
		obiect = lucrare(lambda: reinstaleaza(rad, pachete, ruleaza, al_nostru, opkg),
			lambda r, e: _dupa_reinstalare(r, e, sistem, dupa))
		if _reinstalare['lucrare'] is True:
			_reinstalare['lucrare'] = obiect   # tinut in viata pana la sfarsit (eTimer-ul lucrarii)
		return pachete
	except Exception as e:
		_reinstalare['lucrare'] = None
		_jurnal("porneste_reinstalarea: %r" % (e,))
		return []


def _automat(sistem):
	"""reinstalarea automata merge numai pe receptor (radacina /) si de pe firul enigma2 (eTimer-ul lucrarii)"""
	return sistem.radacina in ('/', '') and threading.current_thread() is threading.main_thread()


def reinstaleaza_daca_lipsesc(sistem):
	"""Pe firul enigma2, dupa o sincronizare facuta pe alt fir (PSC6, HdsModuleAcces.pregateste_la_schimbare): reinstalarea
	automata a scripturilor sterse fara copie, cu aceleasi conditii ca la sfarsitul lui sincronizeaza. Nu arunca."""
	try:
		if LIPSA_FARA_COPIE and _automat(sistem):
			porneste_reinstalarea(sistem)
	except Exception as e:
		_jurnal("reinstalarea: %r" % (e,))


def sincronizeaza(sistem=None, reinstalare=True):
	"""Copiaza scripturile modulelor instalate si le pune la loc pe cele sterse (vezi sus). [(fapta, cale)]: ('copiat', ...),
	('pus la loc', ...), ('copie stearsa', <pachet>/<nume>), ('lipsa fara copie', ...) (o data, cand apare). `reinstalare`=False:
	fara reinstalarea automata de la sfarsit (sincronizarea merge pe alt fir; reinstaleaza_daca_lipsesc vine apoi pe firul
	enigma2). Nu arunca."""
	sistem = sistem or Sistem()
	try:
		with _lacat:
			facute = _sincronizeaza(sistem)
	except Exception as e:
		_jurnal("sincronizarea: %r" % (e,))
		return []
	for fapta, cale in facute:
		if fapta != 'copiat':
			_jurnal("%s %s" % (fapta, cale))
	if reinstalare:
		reinstaleaza_daca_lipsesc(sistem)
	return facute


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]


def _serveste_plan():
	# Intrare inchisa a mecanismului HdsProcesLent, nici efecte, nici exec.
	import json
	import sys
	os.setpriority(os.PRIO_PROCESS, 0, 19)
	q = json.loads(sys.stdin.buffer.read(32769))
	if set(q) != {'radacina', 'generatie'} or type(q['radacina']) is not str or type(q['generatie']) is not int:
		raise ValueError('Cerere de plan invalida')
	p = _plan_local(Sistem(q['radacina']), q['generatie'])
	p['nice'] = os.getpriority(os.PRIO_PROCESS, 0)
	sys.stdout.write(json.dumps(p, ensure_ascii=True))


if __name__ == '__main__':
	import sys
	if sys.argv[1:] != ['--hds-proces'] or os.name != 'posix':
		raise SystemExit(2)
	_serveste_plan()
