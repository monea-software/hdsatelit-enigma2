# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pregatirea importului din date locale, fara simulari de inregistrare pe canal.

Adaptor propriu al imaginii. Originalul importatorului ramane nemodificat.
Numai fotografii Python ajung pe firul lui de conversie.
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
		# /run este RAM. Niciun fsync al memoriei interne in firul interfetei.
		with open(cale + '.nou', 'w', encoding='ascii') as f:
			f.write(curent + '\n')
		os.replace(cale + '.nou', cale)
	except OSError:
		print('[HdsEpgImportLucru] semnul importului la pornire nu s-a putut scrie')


def instaleaza(plugin, reactor=None, cale_lamedb=LAMEDB, semn_boot=SEMN_BOOT, boot=BOOT):
	"""Se leaga dupa importul pluginului, inaintea descriptorilor/autostartului."""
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
			generatie = stare['generatie']
			@wraps(downloadFail)
			def esec(*args, **kwargs):
				from Components import HdsEpgImportVpn as V
				if args and V.esteTimeout(args[0]):
					def anunta():
						if _ACTIV is imp and generatie == stare['generatie']:
							V.propune()
					reactor.callFromThread(anunta)
				return downloadFail(*args, **kwargs)
			return descarca(sourcefile, afterDownload, esec)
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
			inainte = imp.isImportRunning()
			rez = automat(*args, **kwargs)
			if not inainte and imp.isImportRunning():
				noteazaPornire(semn_boot, boot)
			return rez
		plugin.onBootStartCheck = la_pornire
	return True
