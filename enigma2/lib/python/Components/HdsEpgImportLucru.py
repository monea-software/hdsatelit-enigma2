# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Preparing import from local data, without channel recording simulations.

Image's own adapter. Importer original remains unmodified.
Only Python photos reach its conversion thread.
"""
from functools import wraps
import os
import threading
from types import SimpleNamespace

LAMEDB = '/etc/enigma2/lamedb'
BOOT = '/proc/sys/kernel/random/boot_id'
SEMN_BOOT = '/run/hds-epgimport-boot'
_ACTIV = None


def _optiuni(plugin):
	c = plugin.config.plugins.epgimport
	return tuple(bool(getattr(c, k).value) for k in ('import_onlyiptv', 'import_onlybouquet'))


def _fotografie(plugin):
	optiuni = _optiuni(plugin)
	buchete = frozenset(plugin.getBouquetChannelList()) if optiuni[1] else frozenset()
	ignorate = getattr(plugin, 'serviceIgnoreList', None)
	if ignorate is None:
		ignorate = (plugin.getRefNum(r) for r in plugin.filtersServices.filtersServicesList.servicesList())
	return optiuni, buchete, frozenset(ignorate)


def _servicii(plugin, cale):
	from Components.HdsEditorCanaleDate import citeste_lamedb
	with open(cale, 'rb') as f:
		db = citeste_lamedb(f.read())
	return frozenset(plugin.getRefNum(s.ref) for s in db.servicii.values())


def _filtru(plugin, fotografie, cunoscute):
	(iptv, doar_buchete), buchete, ignorate = fotografie
	def accepta(ref):
		if not ref:
			return False
		flux = '%3a//' in ref.lower()
		if iptv and (not flux or ref.startswith('1')):
			return False
		cheie = plugin.getRefNum(ref)
		if doar_buchete and cheie not in buchete or cheie in ignorate:
			return False
		return flux or cheie in cunoscute
	return accepta


def _omiteRecuperarea(plugin):
	"""Boot recovery follows the daily schedule and skips recent successful imports."""
	try:
		plugins = plugin.config.plugins
		ep = plugins.epgimport
		if ep.hds_boot_policy.value != 'auto' or ep.runboot.value != 1:
			return False
		if not ep.enabled.value:
			return True
		# The plugin stores local asctime and the event count, separated by a comma.
		from email.utils import parsedate
		from time import mktime, time
		when, count = plugins.extra_epgimport.last_import.value.rsplit(',', 1)
		return int(count) > 0 and 0 <= time() - mktime(parsedate(when)) < 20 * 3600
	except (AttributeError, TypeError, ValueError, OverflowError, OSError):
		return False


def _boot_curent(cale=BOOT):
	try:
		with open(cale, encoding='ascii') as f:
			return f.read(80).strip()
	except OSError:
		return ''


def pornireFacuta(cale=SEMN_BOOT, boot=BOOT):
	curent = _boot_curent(boot)
	try:
		with open(cale, encoding='ascii') as f:
			return bool(curent) and f.read(80).strip() == curent
	except OSError:
		return False


def noteazaPornire(cale=SEMN_BOOT, boot=BOOT):
	curent = _boot_curent(boot)
	if not curent:
		return
	try:
		# /run is RAM. No fsync of internal memory in the interface thread.
		with open(cale + '.nou', 'w', encoding='ascii') as f:
			f.write(curent + '\n')
		os.replace(cale + '.nou', cale)
	except OSError:
		print('[HdsEpgImportLucru] semnul importului la pornire nu s-a putut scrie')


def _dupaPolska(imp, stare, cale_lamedb, continua, esec):
	# Eleven and custom sources can use the same URL with a different map.
	from Components.HdsGhidInternet import DOSAR_SURSE, POLSKA
	sursa = imp.source
	harta = getattr(sursa, 'channels', None)
	cale = os.path.join(DOSAR_SURSE, 'hds-completari-polska.channels.xml')
	if getattr(sursa, 'description', None) != POLSKA or getattr(harta, 'name', '') != cale:
		return continua
	generatie = stare['generatie']

	def actual():
		return _ACTIV is imp and generatie == stare['generatie'] and imp.source is sursa

	def descarcat(filename, deleteFile=False):
		if not actual():
			return
		try:
			from Components.HdsGhidCompletari import hartaPolska
			hartaPolska(filename, cale_lamedb, cale, actual)
		except Exception as e:
			if actual():
				if deleteFile:
					try:
						os.unlink(filename)
					except OSError:
						pass
				return esec(e)
			return
		if actual():
			harta.items = harta.mtime = None
			return continua(filename, deleteFile=deleteFile)
	return descarcat


def instaleaza(plugin, reactor=None, cale_lamedb=LAMEDB, semn_boot=SEMN_BOOT, boot=BOOT):
	"""Links after plugin import, before descriptors/autostart."""
	global _ACTIV
	if getattr(plugin, '__name__', '') != 'Plugins.Extensions.EPGImport.plugin':
		return False
	imp = getattr(plugin, 'epgimport', None)
	if imp is None or getattr(imp, '_hdsLucru', False):
		return False
	if not all(callable(getattr(imp, k, None)) for k in ('beginImport', 'closeImport', 'isImportRunning', 'channelFilter')):
		return False
	if reactor is None:
		from twisted.internet import reactor
	inceput, inchide, ruleaza = imp.beginImport, imp.closeImport, imp.isImportRunning
	original_filtru = imp.channelFilter
	ui = threading.get_ident()
	_ACTIV = imp
	stare = {'generatie': 0, 'pregatesc': False}
	imp._hdsLucru = True

	original_iterator = getattr(imp, 'createIterator', None)
	if callable(original_iterator):
		@wraps(original_iterator)
		def iterator(*args, **kwargs):
			rezultat = original_iterator(*args, **kwargs)
			if getattr(imp.source, 'parser', None) != 'gen_xmltv':
				return rezultat
			from Components import HdsGhidCompletari as ghid
			harta = getattr(getattr(imp.source, 'channels', None), 'items', None)
			if not ghid._POTRIVIRI or not isinstance(harta, dict):
				return rezultat
			filtru = getattr(getattr(plugin, 'EPGConfig', None), 'set_channel_id_filter', None)
			try:
				exclude = filtru() if callable(filtru) else None
			except Exception:
				return rezultat
			return ghid.cuAlternative(rezultat, harta, imp.channelFilter, exclude)

		imp.createIterator = iterator

	def filtru_original(ref):
		if threading.get_ident() == ui:
			return original_filtru(ref)
		from twisted.internet.threads import blockingCallFromThread
		return blockingCallFromThread(reactor, original_filtru, ref)

	@wraps(inceput)
	def incepe(*args, **kwargs):
		if not stare['pregatesc']:
			stare['sursa'] = imp.source
			stare['evenimente'] = getattr(imp, 'eventCount', None)
		stare['generatie'] += 1
		generatie = stare['generatie']
		from Components import HdsEpgImportVpn
		HdsEpgImportVpn.reseteaza()
		fotografie = _fotografie(plugin)
		stare['pregatesc'] = True
		surse = getattr(imp, 'sources', ())
		imp.source = surse[-1] if surse else SimpleNamespace(description=_("Se pregătește importul..."))
		imp.eventCount = 0

		def publica(cunoscute, eroare, mesaj_vpn):
			if _ACTIV is not imp or generatie != stare['generatie']:
				return
			if _optiuni(plugin) != fotografie[0]:
				incepe(*args, **kwargs)
				return
			stare['pregatesc'] = False
			imp.source, imp.eventCount = stare['sursa'], stare['evenimente']
			HdsEpgImportVpn.noteaza(mesaj_vpn)
			if cunoscute is None:
				print('[HdsEpgImportLucru] lamedb indisponibil: filtru original pe interfata (%s)' % eroare)
				imp.channelFilter = filtru_original
			else:
				imp.channelFilter = _filtru(plugin, fotografie, cunoscute)
			inceput(*args, **kwargs)

		def citeste():
			from Components.HdsGhidInternet import vpnPentruImport
			try:
				mesaj_vpn = HdsEpgImportVpn.inainteDeImport(
					lambda: _ACTIV is imp and generatie == stare['generatie'], vpnPentruImport())
			except Exception as e:
				print('[HdsEpgImportLucru] pregatirea VPN: %s' % type(e).__name__)
				mesaj_vpn = _("Pregătirea VPN-ului a eșuat. Încerc importul prin legătura disponibilă.")
			try:
				cunoscute, eroare = _servicii(plugin, cale_lamedb), ''
			except Exception as e:
				cunoscute, eroare = None, type(e).__name__
			reactor.callFromThread(publica, cunoscute, eroare, mesaj_vpn)

		try:
			reactor.callInThread(citeste)
		except Exception:
			stare['pregatesc'] = False
			imp.source, imp.eventCount = stare['sursa'], stare['evenimente']
			raise

	@wraps(inchide)
	def opreste(*args, **kwargs):
		stare['generatie'] += 1
		stare['pregatesc'] = False
		return inchide(*args, **kwargs)

	@wraps(ruleaza)
	def in_lucru(*args, **kwargs):
		return stare['pregatesc'] or ruleaza(*args, **kwargs)

	imp.beginImport, imp.closeImport, imp.isImportRunning = incepe, opreste, in_lucru
	descarca = getattr(imp, 'urlDownload', None)
	if callable(descarca):
		@wraps(descarca)
		def descarcare(sourcefile, afterDownload, downloadFail):
			from Components.HdsGhidInternet import URL_POLSKA
			if sourcefile == URL_POLSKA:
				afterDownload = _dupaPolska(imp, stare, cale_lamedb, afterDownload, downloadFail)
			generatie = stare['generatie']
			from Components import HdsGhidInternet as G
			harta = os.path.join(G.DOSAR_SURSE, G.HARTA_GOLF)
			canale = getattr(getattr(imp, 'source', None), 'channels', None)
			succes = afterDownload
			if sourcefile == G.URL_GOLF and getattr(canale, 'name', None) == harta:
				# The download worker still owns the gzip here. Build the map before
				# the importer opens it, reusing the same download on scheduled runs.
				def activ():
					return _ACTIV is imp and generatie == stare['generatie']

				def succes(filename, deleteFile=False):
					eroare = None
					try:
						from Components.HdsGhidCompletari import hartaGolf
						if activ():
							hartaGolf(filename, cale_lamedb, harta, activ)
					except Exception as e:
						eroare = e
					if activ() and eroare is None:
						# The importer otherwise appends new references to its old cache.
						canale.items = canale.mtime = None
						return afterDownload(filename, deleteFile=deleteFile)
					if deleteFile:
						try:
							os.unlink(filename)
						except OSError:
							pass
					if activ():
						return downloadFail(eroare)

			@wraps(downloadFail)
			def esec(*args, **kwargs):
				from Components import HdsEpgImportVpn as V
				if args and V.esteTimeout(args[0]):
					def anunta():
						if _ACTIV is imp and generatie == stare['generatie']:
							V.propune()
					reactor.callFromThread(anunta)
				return downloadFail(*args, **kwargs)
			return descarca(sourcefile, succes, esec)
		imp.urlDownload = descarcare
	config_ecran = getattr(plugin, 'EPGImportConfig', None)
	actualizeaza = getattr(config_ecran, 'updateStatus', None)
	if callable(actualizeaza):
		@wraps(actualizeaza)
		def status(ecran, *args, **kwargs):
			from Components.HdsEpgImportVpn import text
			scrie = ecran.setFootnote
			def cu_diagnostic(mesaj):
				nota = text()
				scrie(mesaj + ('\n' + nota if nota and nota not in mesaj else ''))
			ecran.setFootnote = cu_diagnostic
			try:
				return actualizeaza(ecran, *args, **kwargs)
			finally:
				ecran.setFootnote = scrie
		config_ecran.updateStatus = status
	automat = getattr(plugin, 'onBootStartCheck', None)
	if callable(automat):
		@wraps(automat)
		def la_pornire(*args, **kwargs):
			if pornireFacuta(semn_boot, boot):
				print('[HdsEpgImportLucru] importul la pornire a inceput deja in acest nucleu')
				return
			if _omiteRecuperarea(plugin):
				noteazaPornire(semn_boot, boot)
				return
			inainte = imp.isImportRunning()
			rez = automat(*args, **kwargs)
			if not inainte and imp.isImportRunning():
				noteazaPornire(semn_boot, boot)
			return rez
		plugin.onBootStartCheck = la_pornire
	return True
