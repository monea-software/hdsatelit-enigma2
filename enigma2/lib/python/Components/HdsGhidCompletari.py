# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Completeaza sursele ghidului cu asocieri locale, fara a schimba lista canalelor."""
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET

SURSE = {
	'eleven': ('HD Satelit - Eleven Polska', 'https://epg.ovh/pltv.gz'),
	'teleone': ('HD Satelit - Tele One (palinsesto settimanale)', 'https://raw.githubusercontent.com/sasagr/teleone-epg/main/teleone.xml'),
}


def asocieri(servicii):
	"""Numai canalele exacte: Eleven polonez pe13E si TeleOne terestru, fara potriviri aproximative."""
	rez = {k: [] for k in SURSE}
	for ref, nume in servicii:
		if not isinstance(ref, str) or not isinstance(nume, str):
			continue
		p = ref.split(':')
		try:
			if len(p) != 11 or p[0:2] != ['1', '0'] or p[10] or int(p[3], 16) == 0:
				continue
			ns = int(p[6], 16) >> 16
		except (ValueError, TypeError):
			continue
		nume = ' '.join(nume.casefold().split())
		m = re.fullmatch(r'eleven sports ([1-4])(?: hd)?', nume)
		if ns == 130:
			id = 'Eleven Sports ' + m[1] if m else 'Eleven Sports 4K' if nume in ('eleven sports 1 4k', 'eleven sports 4k') else None
			if id and (id, ref) not in rez['eleven']:
				rez['eleven'].append((id, ref))
		elif ns == 0xEEEE and nume in ('teleone', 'tele one', 'teleone hd', 'tele one hd'):
			if ('teleone.it', ref) not in rez['teleone']:
				rez['teleone'].append(('teleone.it', ref))
	return rez


def _scrie(cale, continut):
	"""Scriere atomica numai cand continutul difera, fara fisiere suplimentare la fiecare pornire."""
	try:
		with open(cale, 'rb') as f:
			if f.read() == continut:
				return
	except FileNotFoundError:
		pass
	fd, tmp = tempfile.mkstemp(prefix='.hds-ghid-', dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, 'wb') as f:
			f.write(continut)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(tmp, 0o644)
		os.replace(tmp, cale)
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


def pregateste(servicii, selectate, dosar='/etc/epgimport', stare='/etc/enigma2/hds-ghid-completari.json'):
	"""Intoarce sursele de adaugat o singura data. O deselectare ulterioara a utilizatorului ramane."""
	if not selectate:
		return []
	os.makedirs(dosar, exist_ok=True)
	try:
		with open(stare, encoding='utf-8') as f:
			aplicate = json.load(f)
		if not isinstance(aplicate, list):
			aplicate = []
	except (OSError, ValueError):
		aplicate = []
	existente = set()
	for nume in os.listdir(dosar):
		if nume.endswith('.sources.xml') and not nume.startswith('hds-completari-'):
			try:
				existente.update((e.text or '') for e in ET.parse(os.path.join(dosar, nume)).iter('description'))
			except (OSError, ET.ParseError):
				pass
	noi = []
	for fel, randuri in asocieri(servicii).items():
		if not randuri:
			continue
		descriere, url = SURSE[fel]
		if descriere not in existente:
			baza = os.path.join(dosar, 'hds-completari-' + fel)
			canale = ET.Element('channels')
			for id, ref in randuri:
				ET.SubElement(canale, 'channel', id=id).text = ref
			_scrie(baza + '.channels.xml', ET.tostring(canale, encoding='utf-8', xml_declaration=True))
			surse = ET.Element('sources')
			categorie = ET.SubElement(surse, 'sourcecat', sourcecatname='HD Satelit')
			s = ET.SubElement(categorie, 'source', type='gen_xmltv', channels=baza + '.channels.xml', nocheck='1')
			ET.SubElement(s, 'description').text = descriere
			ET.SubElement(s, 'url').text = url
			_scrie(baza + '.sources.xml', ET.tostring(surse, encoding='utf-8', xml_declaration=True))
		if fel not in aplicate:
			if descriere not in selectate:
				noi.append(descriere)
			else:
				aplicate.append(fel)
	_scrie(stare, json.dumps(aplicate).encode('utf-8'))
	return noi


def _completari(G, servicii):
	if not G.instalat():
		return None
	selectate = G.citesteAlegerea()
	if not selectate:
		return None
	noi = pregateste(servicii or [], selectate)
	return (selectate, noi) if noi else None


def _aplica(G, completari):
	# Validarea si salvarea raman in acelasi apel UI: un alt dialog nu poate
	# schimba selectia intre comparatie si scrierea alegerii.
	if completari is None:
		return None
	selectate, noi = completari
	if G.citesteAlegerea() != selectate:
		return None
	alese = list(dict.fromkeys(selectate + noi))
	G.scrieAlegerea(alese)
	return alese


def completeaza(G, servicii=None):
	"""Contract sincron pentru apelanti directi; pornirea foloseste completeazaInFundal."""
	servicii = _servicii() if servicii is None else servicii
	completari = _completari(G, servicii)
	alese = _aplica(G, completari)
	if alese is None:
		return False
	pregateste(servicii or [], alese)
	print('[HdsGhidInternet] surse completate pentru canalele locale: %d' % len(completari[1]))
	return True


def _servicii():
	from enigma import eServiceCenter, eServiceReference
	lista = eServiceCenter.getInstance().list(eServiceReference('1:7:1:0:0:0:0:0:0:0:ORDER BY name'))
	return lista.getContent('SN', True) if lista is not None else []


_inCurs = False
_asteptatori = []


def completeazaInFundal(G, gata):
	"""Un singur lucrator; continuarea importului se intoarce pe firul principal."""
	global _inCurs
	if _inCurs:
		_asteptatori.append(gata)
		return False
	from twisted.internet import reactor
	servicii = _servicii()
	_inCurs = True
	_asteptatori.append(gata)

	def termina(rezultat):
		global _inCurs
		_inCurs = False
		asteptatori = list(_asteptatori)
		_asteptatori[:] = []
		for functie in asteptatori:
			try:
				functie(rezultat)
			except Exception as e:
				print('[HdsGhidInternet] continuarea importului: %s' % type(e).__name__)

	def confirma(alese):
		try:
			pregateste(servicii or [], alese)
		except Exception as e:
			print('[HdsGhidInternet] confirmarea surselor: %s' % type(e).__name__)
		finally:
			reactor.callFromThread(termina, True)

	def publica(completari):
		try:
			alese = _aplica(G, completari)
			if alese is None:
				termina(False)
				return
			reactor.callInThread(confirma, alese)
		except Exception as e:
			print('[HdsGhidInternet] alegerea surselor: %s' % type(e).__name__)
			termina(False)

	def lucru():
		rezultat = None
		try:
			rezultat = _completari(G, servicii)
		except Exception as e:
			print('[HdsGhidInternet] completarea surselor: %s' % type(e).__name__)
		finally:
			reactor.callFromThread(publica, rezultat)

	try:
		reactor.callInThread(lucru)
	except Exception:
		_inCurs = False
		_asteptatori[:] = []
		raise
	return True
