# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Bytecode si cod de import pregatite fara executarea pluginului pe lucrator."""
import os
import sys
import time

PREFIX = 'Plugins.Extensions.IPTVPlayer.'
_stare = None
_asteptari = {}
_deschise = set()
_ceasPornire = None
_pregatirePornire = None
_importUIActiv = False


def _planImporturi(dosar):
	"""Ordine dependinte -> module, numai importurile globale din surse, fara exec."""
	import ast
	from importlib.util import resolve_name
	baza = PREFIX.rstrip('.')
	vazute, plan, active, cicluri = set(), [], [], []
	ordine = {}

	def sursa(nume):
		if not nume.startswith(PREFIX):
			return None
		parti = nume[len(PREFIX):].split('.')
		if not all(p.isidentifier() for p in parti):
			return None
		cale = os.path.join(dosar, *parti)
		if os.path.isdir(cale):
			cale = os.path.join(cale, '__init__.py')
		else:
			cale += '.py'
		if os.path.islink(cale) or not os.path.isfile(cale):
			return None
		return cale

	def dependinte(noduri, nume, pachet):
		for nod in noduri:
			if isinstance(nod, ast.Import):
				yield from (a.name for a in nod.names)
			elif isinstance(nod, ast.ImportFrom):
				modul = nod.module or ''
				if nod.level:
					try:
						modul = resolve_name('.' * nod.level + modul, nume if pachet else nume.rpartition('.')[0])
					except (ValueError, ImportError):
						continue
				yield modul
				yield from (modul + '.' + a.name for a in nod.names if a.name != '*')
			elif isinstance(nod, (ast.Try, ast.ClassDef)):
				# Functiile, ramurile de platforma si variantele except nu sunt executate anticipat.
				yield from dependinte(nod.body, nume, pachet)

	def viziteaza(nume):
		if nume in active:
			grup = set(active[active.index(nume):])
			for vechi in tuple(cicluri):
				if grup & vechi:
					grup.update(vechi)
					cicluri.remove(vechi)
			cicluri.append(grup)
			return
		modul = sys.modules.get(nume)
		if nume in vazute or (modul is not None and not getattr(getattr(modul, '__spec__', None), '_initializing', False)) or len(vazute) >= 160:
			return
		cale = sursa(nume)
		if cale is None:
			return
		vazute.add(nume)
		ordine[nume] = len(ordine)
		active.append(nume)
		try:
			parinte = nume.rpartition('.')[0]
			if parinte.startswith(PREFIX):
				viziteaza(parinte)
			with open(cale, 'rb') as f:
				date = f.read(1024 * 1024 + 1)
			if len(date) > 1024 * 1024:
				return
			nod = ast.parse(date, filename=cale)
			pachet = os.path.basename(cale) == '__init__.py' and not nume.endswith('.__init__')
			for alt in dependinte(nod.body, nume, pachet):
				if alt != baza:
					viziteaza(alt)
			plan.append(nume)
		except (OSError, SyntaxError, UnicodeError, ValueError):
			pass
		finally:
			active.pop()

	for nume in ('components.iptvplayerwidget', 'iptvdm.iptvdmui', 'libs.pCommon', 'libs.urlparser'):
		viziteaza(PREFIX + nume)
	# Un ciclu isi pastreaza intrarea originala; importlib executa grupul atomic.
	# Preimportarea celuilalt capat ar putea inversa initializarea globala.
	excluse = set()
	for grup in cicluri:
		intrare = min(grup, key=lambda n: ordine[n])
		excluse.update(grup - {intrare})
	# Ecranul de notificari este importat din constructorul widgetului, iar
	# conversia skinului incorporat foloseste module lenese ale imaginii.
	proprii = ['Components.Converter.HdsConvertoareStraine', 'Components.HdsTemaExterna'] \
		if PREFIX + 'components.iptvplayerwidget' in plan else []
	return proprii + [n for n in plan if n not in excluse]


def _pasImport(stare):
	"""Cel mult un apel import_module pe un tic UI; niciodata pe lucrator."""
	global _importUIActiv
	if _importUIActiv:
		return False
	plan = stare.get('importuri', ())
	pozitie = stare.get('pas_import', 0)
	while pozitie < len(plan):
		modul = sys.modules.get(plan[pozitie])
		if modul is None:
			break
		if getattr(getattr(modul, '__spec__', None), '_initializing', False):
			return False
		pozitie += 1
	stare['pas_import'] = pozitie
	if pozitie >= len(plan):
		_adapteazaConstructor()
		if not stare.get('importuri_gata'):
			print('[HdsPregatireExtensii] importuri UI gata: %d module' % len(plan))
		stare['importuri_gata'] = True
		return True
	stare['import_in_lucru'] = True
	_importUIActiv = True
	inceput = time.monotonic()
	try:
		from importlib import import_module
		import_module(plan[pozitie])
	except Exception as eroare:
		print('[HdsPregatireExtensii] import %s: %s' % (plan[pozitie], type(eroare).__name__))
		if plan[pozitie] == PREFIX + 'components.iptvplayerwidget':
			stare['eroare'] = type(eroare).__name__
	finally:
		durata = time.monotonic() - inceput
		if durata > .5:
			print('[HdsPregatireExtensii] import UI %s: %.3f s' % (plan[pozitie], durata))
		stare['pas_import'] = pozitie + 1
		stare['import_in_lucru'] = False
		_importUIActiv = False
	return False


def esteE2i(plugin):
	return getattr(getattr(plugin, 'fnc', None), '__module__', '').startswith(PREFIX)


def _adapteazaConstructor():
	"""Cele doua sarcini fara rezultat ale copertilor pornesc fara ACK pe UI."""
	asinc = sys.modules.get(PREFIX + 'components.asynccall')
	icoane = sys.modules.get(PREFIX + 'components.iconmenager')
	clasa = getattr(asinc, 'AsyncMethod', None)
	manager = getattr(icoane, 'IconMenager', None)
	istoric = getattr(manager, 'loadHistoryFromDisk', None)
	curata = getattr(icoane, 'RemoveAllFilesIconsFromPath', None)
	original = getattr(clasa, '__call__', None)
	constructor = getattr(getattr(manager, '__init__', None), '__code__', None)
	if constructor is None or not isinstance(clasa, type) or not isinstance(manager, type) or not all(callable(f) for f in (istoric, curata, original)):
		return False
	if getattr(original, '_hdsConstructorOriginal', None) is not None:
		return True
	from threading import current_thread, main_thread
	try:
		from Tools.HdsFirFundal import FirFundal
	except ImportError:
		FirFundal = None

	def apel(obiect, *args, **kwargs):
		functie = getattr(obiect, 'Callable', None)
		legata = (getattr(functie, '__func__', None) is istoric and
				type(getattr(functie, '__self__', None)) is manager)
		if (current_thread() is not main_thread() or sys._getframe(1).f_code is not constructor or
				(functie is not curata and not legata) or
				getattr(obiect, 'Callback', None) is not None or getattr(obiect, 'CallbackWithThreadID', False) or
				kwargs or len(args) != 1 or not isinstance(args[0], str)):
			return original(obiect, *args, **kwargs)

		def lanseaza():
			try:
				# Thread-ul pluginului, datele lui de oprire si executia raman originale.
				original(obiect, *args, **kwargs)
			except Exception as eroare:
				print('[HdsPregatireExtensii] sarcina copertilor: %s' % type(eroare).__name__)
		try:
			if FirFundal is None:
				import _thread
				_thread.start_new_thread(lanseaza, ())
			else:
				FirFundal(target=lanseaza, name='hds-coperti-pornire').start()
		except Exception:
			return original(obiect, *args, **kwargs)
		# Constructorul nu foloseste rezultatul acestor doua apeluri.
		return None

	apel._hdsConstructorOriginal = original
	clasa.__call__ = apel
	return True


def _pastreazaAdaptoare(cod):
	"""Adaptorul playerului trebuie sa poata inveli si codul pregatit, ca la importul obisnuit."""
	cautator = getattr(cod, '_cautator', None)
	fir = getattr(sys.modules.get('Components.HdsFirPluginuri'), '_cautator', ())
	adaptor = fir[0] if isinstance(fir, (list, tuple)) and fir else None
	if cautator in sys.meta_path and adaptor in sys.meta_path and sys.meta_path.index(cautator) < sys.meta_path.index(adaptor):
		sys.meta_path.remove(cautator)
		sys.meta_path.insert(sys.meta_path.index(adaptor) + 1, cautator)


def _compilator():
	try:
		from compileall import compile_file
		return compile_file
	except ImportError:
		# Instalarea minima poate sa nu includa utilitarele de compilare Python.
		# Incarcatorul standard valideaza/scrie acelasi bytecode, fara exec.
		from importlib.machinery import SourceFileLoader
		from importlib.util import cache_from_source
		def compile_file(cale, **optiuni):
			try:
				return SourceFileLoader('_hds_compilare', cale).get_code('_hds_compilare') is not None and \
					os.path.isfile(cache_from_source(cale))
			except (OSError, SyntaxError, ValueError):
				return False
		return compile_file


def _pregateste(stare, radacina):
	inceput = time.monotonic()
	try:
		dosar = os.path.join(radacina, 'Plugins', 'Extensions', 'IPTVPlayer')
		if not os.path.isdir(dosar):
			return
		compile_file = _compilator()
		stare['prezent'] = True
		# Nu urmarim legaturi si nu executam sursele. compile_file pastreaza .pyc valid.
		for baza, directoare, fisiere in os.walk(dosar, followlinks=False):
			directoare[:] = sorted(d for d in directoare if d != '__pycache__' and
				not os.path.islink(os.path.join(baza, d)))
			for nume in sorted(fisiere):
				cale = os.path.join(baza, nume)
				if not nume.endswith('.py') or os.path.islink(cale):
					continue
				if compile_file(cale, quiet=2, optimize=sys.flags.optimize):
					stare['compilate'] += 1
				else:
					stare['erori'] += 1
				# Cedam procesorul intre fisiere, inclusiv pe receptoarele cu un singur nucleu.
				time.sleep(.001)
		# Biblioteci independente de Enigma2, observate in importurile lente.
		# Numai acestea se executa aici; pluginul si obiectele UI raman pe UI.
		from importlib import import_module
		for nume in ('PIL.Image', 'PIL.features'):
			try:
				import_module(nume)
				stare['biblioteci'] += 1
			except ImportError:
				pass  # pluginul accepta instalari fara aceasta biblioteca optionala
		from Components import HdsCodPregatit as C
		cereri = []
		for nume in ('libs.pCommon', 'hosts.hostxxx', 'components.iptvplayerwidget',
				'components.iconmenager', 'components.cover'):
			cereri.extend(C.cereriPentru(PREFIX + nume))
		generatie = C._generatie
		rez = C.pregateste(cereri, peFir=False, dependinte=PREFIX)
		_pastreazaAdaptoare(C)
		stare['module'] = rez['module']
		stare['generatie'] = generatie
		stare['importuri'] = _planImporturi(dosar)
		stare['importuri_gata'] = not bool(stare['importuri'])
	except Exception as eroare:
		stare['eroare'] = type(eroare).__name__
	finally:
		stare['secunde'] = time.monotonic() - inceput
		stare['gata_la'] = time.monotonic()
		stare['gata'] = True
		print('[HdsPregatireExtensii] gata: %d fisiere, %d module, %d erori, %.3f s%s' % (
			stare['compilate'], stare['module'], stare['erori'], stare['secunde'],
			' ' + stare['eroare'] if stare['eroare'] else ''))


def pregateste(radacina=None, nou=False):
	"""Un singur lucrator; instalarea invalideaza rezultatul, nu porneste unul concurent."""
	global _stare
	if _stare is not None:
		if not _stare['gata']:
			return _stare
		if not nou and _stare['prezent'] and not _stare.get('importuri_gata', True) and not _stare['eroare']:
			return _stare
		cod = sys.modules.get('Components.HdsCodPregatit')
		valabil = _stare.get('generatie') == getattr(cod, '_generatie', None)
		if not nou and valabil and _stare['prezent'] and not _stare['eroare'] and time.monotonic() - _stare['gata_la'] < 120:
			return _stare
	stare = dict(gata=False, prezent=False, compilate=0, module=0, biblioteci=0, erori=0, eroare='',
		importuri=[], importuri_gata=False, pas_import=0, import_in_lucru=False,
		inceput=time.monotonic())
	_stare = stare
	if radacina is None:
		radacina = os.path.dirname(os.path.dirname(__file__))
	try:
		import _thread
		_thread.start_new_thread(_pregateste, (stare, radacina))
	except Exception as eroare:
		stare.update(gata=True, eroare=type(eroare).__name__)
	return stare


def porneste():
	"""Incepem dupa intrarea in bucla UI, fara a concura cu importurile InfoBar."""
	global _ceasPornire, _pregatirePornire
	_pregatirePornire = None
	from enigma import eTimer
	if _ceasPornire is None:
		ceas = _ceasPornire = eTimer()
		def verifica():
			global _pregatirePornire
			if _pregatirePornire is None:
				_pregatirePornire = pregateste()
			stare = _pregatirePornire
			if not stare['gata']:
				ceas.start(100, True)
			elif stare['prezent'] and not stare['eroare'] and not _pasImport(stare):
				ceas.start(100, True)
		ceas.callback.append(verifica)
	try:
		_ceasPornire.start(15000, True)
	except Exception:
		_ceasPornire = None
		raise


def dupaInstalare(radacina='', pachete=None):
	# Chemand aceasta functie din verificarea opkg de pe lucrator, .pyc preced readPluginList.
	if pachete is not None and not any(n in ('enigma2-plugin-extensions-e2iplayer',
			'enigma2-plugin-extensions-iptvplayer') for n in pachete):
		return None
	if _stare is not None:
		while not _stare['gata']:
			time.sleep(.05)
	stare = pregateste(os.path.join(radacina or '/', 'usr/lib/enigma2/python'), nou=True)
	while not stare['gata']:
		time.sleep(.05)
	return stare


class Asteptare:
	in_pregatire = True


def deschide(plugin, session, servicelist, apoi):
	"""Mesaj anulabil, inaintea lucrului; eTimer preda deschiderea inapoi pe UI."""
	cheie = id(session)
	if cheie in _asteptari:
		return _asteptari[cheie]

	def lanseaza():
		rezultat = apoi()
		componenta = getattr(sys.modules.get('Components.PluginComponent'), 'plugins', None)
		erori = getattr(componenta, 'eroriDeschidere', {})
		nume = getattr(plugin, 'path', None) or getattr(plugin, 'name', None)
		# Descriptorul raporteaza unele exceptii fara sa le ridice mai departe.
		if not erori.get(nume):
			_deschise.add(cheie)
		return rezultat

	modul = sys.modules.get(PREFIX + 'components.iptvplayerwidget')
	if cheie in _deschise and modul is not None and (hasattr(modul, 'E2iPlayerWidget') or hasattr(modul, 'IPTVPlayerWidget')) and \
			not getattr(getattr(modul, '__spec__', None), '_initializing', False) and \
			(_stare is None or _stare.get('importuri_gata', False)):
		# Dupa prima deschidere nu mai amanam un ecran deja incarcat.
		return lanseaza()
	from enigma import eTimer
	from Screens.MessageBox import MessageBox
	stare = pregateste()
	cerere = Asteptare()
	_asteptari[cheie] = cerere
	cerere.anulat = False
	cerere.deschide = False

	def inchis(*args):
		cerere.anulat = True
		cerere.ceas.stop()
		if _asteptari.get(cheie) is cerere:
			_asteptari.pop(cheie, None)
		if cerere.deschide:
			try:
				lanseaza()
			except Exception as eroare:
				plugin.reportError(eroare)

	def verifica():
		nonlocal stare
		if cerere.anulat:
			return
		if stare['gata'] and stare['prezent'] and not stare['eroare']:
			# O reincarcare de pluginuri poate invalida codul in timpul pregatirii.
			stare = pregateste()
		if not stare['gata']:
			cerere.ceas.start(100, True)
			return
		if not stare['eroare'] and not _pasImport(stare):
			cerere.ceas.start(100, True)
			return
		if stare['eroare']:
			cerere.fereastra.close()
			plugin.reportError(RuntimeError(_('Pregătirea E2iPlayer nu a reușit. Încearcă din nou.')))
			return
		cerere.deschide = True
		cerere.fereastra.close()

	try:
		cerere.ceas = eTimer()
		cerere.fereastra = session.openWithCallback(inchis, MessageBox,
			_('E2iPlayer se pregătește... Poți ieși cu EXIT.'), type=MessageBox.TYPE_INFO,
			timeout=0, enable_input=True)
		cerere.ceas.callback.append(verifica)
		cerere.ceas.start(100, True)
	except Exception:
		if hasattr(cerere, 'ceas'):
			cerere.ceas.stop()
		_asteptari.pop(cheie, None)
		raise
	return cerere
