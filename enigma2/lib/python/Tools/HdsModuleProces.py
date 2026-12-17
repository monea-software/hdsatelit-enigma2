# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Citiri CAM inchise, intr-un interpretor persistent nice19. Fara comenzi CAM.

Transportul accepta numai valori si cele patru tipuri de date ale cititorului.
Nicio functie, closure, clasa sau cale de import nu vine din cerere.
"""
import atexit
import json
import os
import subprocess
import sys
import threading
import time

VERSIUNE = 1
MAX_CERERE = 256 * 1024
MAX_REZULTAT = 2 * 1024 * 1024
TERMEN = 20.0
# Numele sunt interne protocolului, nu nume primite pentru getattr/import liber.
CITIRI = frozenset((
	'feluri', 'citeste_scripturi', 'scripturile', 'citeste', 'memorie',
	'feluri_de_aratat', 'pornite_de_alt_program', 'alt_program_pornit',
	'interfete_web', 'fara_panou_web', 'dosare_configurare',
	'configurare_modul', '_loc_acces_local', '_citeste_stare_acces_local',
	'citeste_proces', 'inode_decriptare', 'diagnostic_nepornit', '_fara_dvbapi_date',
))


def _tipuri():
	from Components import HdsModuleAcces as H, HdsInterfeteCam as I
	return {'Stare': H.Stare, 'Emulator': H.Emulator, 'Script': I.Script, 'Proces': I.Proces}


def impacheteaza(valoare, nivel=0):
	if nivel > 24:
		raise TypeError('Date prea adanci')
	if valoare is None or type(valoare) in (str, bool, int, float):
		return valoare
	if type(valoare) in (list, tuple, set):
		return [type(valoare).__name__, [impacheteaza(x, nivel + 1) for x in valoare]]
	if type(valoare) is dict:
		return ['dict', [[impacheteaza(k, nivel + 1), impacheteaza(v, nivel + 1)] for k, v in valoare.items()]]
	for nume, tip in _tipuri().items():
		if type(valoare) is tip:
			campuri = tip.__slots__ if hasattr(tip, '__slots__') else tuple(valoare.__dict__)
			return [nume, impacheteaza(dict((k, getattr(valoare, k)) for k in campuri), nivel + 1)]
	raise TypeError('Valoare neserializabila')


def despacheteaza(valoare, nivel=0):
	if nivel > 24:
		raise ValueError('Date prea adanci')
	if valoare is None or type(valoare) in (str, bool, int, float):
		return valoare
	if not isinstance(valoare, list) or len(valoare) != 2 or not isinstance(valoare[0], str):
		raise ValueError('Valoare de protocol invalida')
	nume, continut = valoare
	if nume in ('list', 'tuple', 'set') and isinstance(continut, list):
		rez = [despacheteaza(x, nivel + 1) for x in continut]
		return tuple(rez) if nume == 'tuple' else set(rez) if nume == 'set' else rez
	if nume == 'dict' and isinstance(continut, list):
		return dict((despacheteaza(k, nivel + 1), despacheteaza(v, nivel + 1)) for k, v in continut)
	tip = _tipuri().get(nume)
	if tip is None:
		raise ValueError('Tip de protocol necunoscut')
	campuri = despacheteaza(continut, nivel + 1)
	permise = tip.__slots__ if hasattr(tip, '__slots__') else (
		'fel', 'emulatoare', 'ales', 'legatura', 'are_gol', 'fara_script', 'ecm')
	if type(campuri) is not dict or set(campuri) != set(permise):
		raise ValueError('Campuri de fotografie invalide')
	rez = object.__new__(tip)
	for k, v in campuri.items():
		setattr(rez, k, v)
	return rez


class ProcesModule(object):
	"""Un pipe serial, cereri identice in curs reunite, fara cache dupa raspuns.

	Numai firul lucrator asteapta. Un esec de transport retrage copilul si permite
	o singura reluare; termenul include asteptarea celorlalte cereri si reluarea.
	"""
	def __init__(self):
		self.proces = None
		self._io = threading.Lock()
		self._lacat = threading.Lock()
		self._cereri = {}
		self._numar = 0
		self._inchis = False
		from Tools.HdsRacireProces import racire
		self._racire = racire('HdsModuleProces')

	def _retrage(self, motiv=None):
		p, self.proces = self.proces, None
		if p is None:
			return
		if motiv is not None:
			self._racire.esec(p, motiv)
		try:
			if p.poll() is None:
				p.kill()
			p.wait(timeout=1)
		finally:
			for f in (p.stdin, p.stdout):
				if f is not None:
					f.close()

	def inchide(self):
		# Nu se asteapta pe GUI: inchiderea de la iesirea interpretorului poate
		# intrerupe pipe-ul lucratorului. Niciun copil nu mosteneste alt FD.
		self._inchis = True
		self._retrage()

	def _porneste(self):
		if self._inchis:
			raise RuntimeError('Cititor inchis')
		if self.proces is not None and self.proces.poll() is None:
			return
		self._retrage('mort' if self.proces is not None else None)
		# CPU1412A: fara pornire noua cat se raceste dupa un copil cazut.
		self._racire.inainte_de_pornire()
		import shutil
		nice = shutil.which('nice')
		python = shutil.which('python3')
		if not nice or not python or os.name != 'posix':
			raise RuntimeError('Cititorul separat lipseste')
		env = dict(os.environ)
		env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
		env['PYTHONDONTWRITEBYTECODE'] = '1'
		self.proces = subprocess.Popen([nice, '-n', '19', python,
			'-B', '-m', 'Tools.HdsModuleProces', '--hds-citiri'],
			stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
			bufsize=0, close_fds=True, env=env)
		if self._inchis:
			self._retrage()
			raise RuntimeError('Cititor inchis')
		os.set_blocking(self.proces.stdin.fileno(), False)
		os.set_blocking(self.proces.stdout.fileno(), False)

	def _schimba(self, cerere, termen):
		import selectors
		self._porneste()
		p = self.proces
		rez, scris = bytearray(), 0
		with selectors.DefaultSelector() as selector:
			selector.register(p.stdin, selectors.EVENT_WRITE)
			selector.register(p.stdout, selectors.EVENT_READ)
			while True:
				ramas = termen - time.monotonic()
				if ramas <= 0:
					raise TimeoutError('Citirea a depasit termenul')
				evenimente = selector.select(min(ramas, .1))
				for cheie, _ in evenimente:
					if cheie.fileobj is p.stdin:
						try:
							n = os.write(p.stdin.fileno(), cerere[scris:scris + 16384])
						except BlockingIOError:
							continue
						if n <= 0:
							raise EOFError('Pipe de cerere inchis')
						scris += n
						if scris == len(cerere):
							selector.unregister(p.stdin)
					else:
						try:
							bloc = os.read(p.stdout.fileno(), 16384)
						except BlockingIOError:
							continue
						if not bloc:
							raise EOFError('Cititor inchis inainte de raspuns')
						rez.extend(bloc)
						if len(rez) > MAX_REZULTAT:
							raise ValueError('Fotografie prea mare')
						if b'\n' in bloc:
							if not rez.endswith(b'\n') or rez.count(b'\n') != 1:
								raise ValueError('Raspuns neincadrat')
							valoare = json.loads(rez)
							if type(valoare) is not dict:
								raise ValueError('Raspuns invalid')
							return valoare
						time.sleep(.001)

	def cere(self, cerere, timeout=TERMEN):
		if threading.current_thread() is threading.main_thread():
			raise RuntimeError('Citirea separata nu se asteapta pe interfata')
		if cerere.get('citire') not in CITIRI and cerere.get('citire') != 'diagnostic':
			raise ValueError('Citire nepermisa')
		corp = json.dumps(cerere, ensure_ascii=True, allow_nan=False, sort_keys=True)
		if len(corp) > MAX_CERERE:
			raise ValueError('Cerere prea mare')
		termen = time.monotonic() + timeout
		with self._lacat:
			stare = self._cereri.get(corp)
			primul = stare is None
			if primul:
				stare = {'gata': threading.Event()}
				self._cereri[corp] = stare
		if not primul:
			if not stare['gata'].wait(max(0, termen - time.monotonic())):
				raise TimeoutError('Citirea reunita a depasit termenul')
			if 'eroare' in stare:
				raise stare['eroare']
			return stare['rezultat']
		try:
			if not self._io.acquire(timeout=max(0, termen - time.monotonic())):
				raise TimeoutError('Cititorul este ocupat')
			try:
				self._numar += 1
				q = dict(cerere, versiune=VERSIUNE, numar=self._numar)
				date = (json.dumps(q, ensure_ascii=True, allow_nan=False) + '\n').encode('ascii')
				for incercare in range(2):
					try:
						rez = self._schimba(date, termen)
						if rez.get('versiune') != VERSIUNE or rez.get('numar') != q['numar'] or \
								rez.get('generatie') != q['generatie']:
							raise ValueError('Identitate de fotografie invalida')
					except (OSError, EOFError, TimeoutError, ValueError) as e:
						self._retrage(type(e).__name__)
						if incercare or time.monotonic() >= termen or self._inchis:
							raise
						continue
					self._racire.raspuns()
					if rez.get('eroare'):
						# CPU1412A: copilul a raspuns in protocol, numai functia citita a esuat: copilul ramane
						# (inainte era omorat si pornit altul, ~1 s CPU, de doua ori pe cerere).
						raise ValueError('Citirea separata a esuat')
					stare['rezultat'] = rez
					return rez
			finally:
				try:
					if self.proces is not None:
						from Tools.HdsRam import repaus
						repaus(self._retrage, self._io)
				finally:
					self._io.release()
		except Exception as e:
			stare['eroare'] = e
			raise
		finally:
			with self._lacat:
				self._cereri.pop(corp, None)
				stare['gata'].set()


_proces = ProcesModule()
atexit.register(_proces.inchide)


def serveste():
	# nice -n este relativ la parinte, care poate avea alta prioritate GUI.
	# Copilul reduce numai propria prioritate, inaintea importurilor grele.
	os.setpriority(os.PRIO_PROCESS, 0, 19)
	from Components import HdsModuleAcces as H
	H._COPIL_CITIRI = True
	# Tabela este fixa; nu poate include Operatie, pregatire, REC sau opkg.
	functii = dict((n, H._CITIRI_LOCALE[n]) for n in CITIRI)
	def diagnostic(sistem, request):
		from Components import HdsDiagnosticAcces as D
		return D._diagnostic(request)
	functii['diagnostic'] = diagnostic
	for _ in range(100000):
		linie = sys.stdin.buffer.readline(MAX_CERERE + 2048)
		if not linie:
			return
		if not linie.endswith(b'\n') or len(linie) > MAX_CERERE + 1024:
			return
		q = json.loads(linie)
		if set(q) != {'citire', 'radacina', 'pid', 'generatie', 'argumente', 'versiune', 'numar'} or \
				q['versiune'] != VERSIUNE or q['citire'] not in functii or \
				type(q['radacina']) is not str or len(q['radacina']) > 4096 or \
				type(q['pid']) is not int or q['pid'] <= 0 or type(q['generatie']) is not int:
			return
		rez = dict(versiune=VERSIUNE, numar=q['numar'], generatie=q['generatie'],
			pid=os.getpid(), nice=os.getpriority(os.PRIO_PROCESS, 0))
		inceput, cpu = time.monotonic(), time.process_time()
		try:
			a, k = despacheteaza(q['argumente'])
			# Aceste functii au pregatire implicita cu efecte in parinte. Copilul
			# accepta numai forma explicit numai-citire.
			if q['citire'] == 'feluri_de_aratat' and (a[0] if a else k.get('pregateste', True)) is not False:
				raise ValueError('Pregatirea nu este citire')
			if q['citire'] in ('interfete_web', 'fara_panou_web', 'dosare_configurare', 'pornite_de_alt_program') and \
					(a[0] if a else k.get('stari')) is None:
				raise ValueError('Starile trebuie citite fara pregatire')
			s = H.SistemCuMemorie(H.SistemAcces(q['radacina'], pid_propriu=q['pid']))
			# Jurnalele interne nu fac parte din protocol.
			import contextlib
			with contextlib.redirect_stdout(sys.stderr):
				valoare = functii[q['citire']](s, *a, **k)
			rez['date'] = impacheteaza(valoare)
		except Exception:
			rez['eroare'] = True
		rez['perete_s'], rez['cpu_s'] = time.monotonic() - inceput, time.process_time() - cpu
		iesire = json.dumps(rez, ensure_ascii=True, allow_nan=False) + '\n'
		if len(iesire) > MAX_REZULTAT:
			return
		sys.stdout.write(iesire)
		sys.stdout.flush()


if __name__ == '__main__':
	if sys.argv[1:] != ['--hds-citiri'] or os.name != 'posix':
		raise SystemExit(2)
	serveste()

