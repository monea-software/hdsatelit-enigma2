# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Complete guide sources with local associations, without changing the channel list."""
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET

SURSE = {
	'beinmena': ('HD Satelit - beIN MENA', 'https://raw.githubusercontent.com/abdo7453/arabic-sports-epg/main/guide.xml.gz'),
	'eleven': ('HD Satelit - Eleven Polska', 'https://epg.ovh/pltv.gz'),
	'teleone': ('HD Satelit - Tele One (palinsesto settimanale)', 'https://raw.githubusercontent.com/sasagr/teleone-epg/main/teleone.xml'),
}


def asocieri(servicii):
	"""Only exact channels: Polish Eleven pe13E and TeleOne terrestrial, without approximate matches."""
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


_BEIN = {
	'beinseries1': 'entertainment#9', 'beinseries2': 'entertainment#10',
	'beindrama': 'entertainment#11', 'beingourmet': 'entertainment#12',
	'beinjunior': 'entertainment#23',
}
for _nr, _genre in enumerate(('Premiere', 'Action', 'Drama', 'Family'), 1):
	for _suffix in (str(_nr), _genre.lower(), str(_nr) + _genre.lower()):
		_BEIN['beinmovies' + _suffix] = 'beINMovies%d%s.qa@SD' % (_nr, _genre)

# Exact IDs only. A station listed in a catalogue may have no programmes.
_ALIAS = {
	'alalam': ('alalam.ir', 'al alam', 'alalam'),
	'almanar': ('almanar.lb', 'al manar', 'al-manar', 'almanar'),
}
for _nr in range(1, 5):
	_ALIAS['thmanyah%d' % _nr] = ('thmanyah%d.sa' % _nr, 'thmanyah.%d' % _nr, 'thmanyah %d' % _nr)
	_ALIAS['persianasports%d' % _nr] = ('persianasports%s.fr' % ('' if _nr == 1 else _nr),
		'persianasports%d' % _nr, 'persiana sports %d' % _nr)
_ALIAS['persianasports1'] += ('persiana sports', 'persianasports')
for _nr in (1, 2):
	_ALIAS['bahrainsport%d' % _nr] = ('bahrainsports%d.bh' % _nr, 'bahrain sport %d' % _nr,
		'bahrain sports %d' % _nr)
_POTRIVIRI = {}
_NUME = re.compile(r'^(?:[\[|]?(?:ar|qa|bh|mena)[\]|:] *)?(?=be *in|al[ -]?(?:alam|manar)|bahrain|persiana|thmanyah)')
_IP = re.compile(r'^(?:https?|rtsp|rtmp|rtmps|udp|rtp|mms)(?:%3a|:)//', re.I)


def _canal(nume):
	nume = nume.strip().casefold()
	inceput = _NUME.match(nume)
	if not inceput:
		return ''
	nume = re.sub(r'\b(?:fhd|hd|sd|4k)\b', '', nume[inceput.end():])
	cheie = re.sub(r'[ ._-]', '', nume).replace('bahrainsports', 'bahrainsport')
	if cheie == 'persianasports':
		return 'persianasports1'
	return cheie if cheie in _ALIAS or cheie in _BEIN else ''


def _dinBuchete(director):
	# Reuse the bounded reader. Only follow TV bouquets reachable from Favorites.
	if not os.path.isfile(os.path.join(director, 'bouquets.tv')):
		return
	from Components import HdsIptvBucheteExistente as B
	cititor = B.Inventar(director)
	buget = [B.MAX_TOTAL]
	fisiere = ['bouquets.tv']
	vazute = set(fisiere)
	for fisier in fisiere:
		if buget[0] <= 0:
			break
		limita = B.MAX_INDEX if fisier == 'bouquets.tv' else B.MAX_BUCHET
		ref = ''
		try:
			for rand in cititor._randuriFisier(fisier, limita, buget):
				if ref and rand.startswith('#DESCRIPTION '):
					yield ref, rand[13:]
				ref = ''
				if not rand.startswith('#SERVICE '):
					continue
				legatura = B._LEGATURA.fullmatch(rand)
				if legatura:
					f = legatura[1]
					if len(vazute) <= B.MAX_FISIERE and f not in vazute and f.endswith('.tv') and B._FISIER.fullmatch(f):
						fisiere.append(f)
						vazute.add(f)
					continue
				p = rand[9:].split(':', 11)
				if len(p) >= 11 and _IP.match(p[10]):
					# The cache uses SID/TSID/ONID. Never copy a stream URL to the guide.
					ref = ':'.join(p[:10]) + ':http%3a//epg.invalid/'
					if len(p) == 12 and p[11]:
						yield ref, p[11]
		except (OSError, ValueError):
			continue


def _golf(servicii, director):
	from itertools import chain
	global _POTRIVIRI
	gasite = {}
	for ref, nume in chain(servicii, _dinBuchete(director)):
		if not isinstance(nume, str) or not isinstance(ref, str):
			continue
		canal = _canal(nume)
		if not canal:
			continue
		p = ref.split(':', 10)
		if (len(p) != 11 or p[0] not in ('1', '4097', '5001', '5002', '8193') or p[1] != '0'
				or not all(re.fullmatch('[0-9a-fA-F]{1,8}', s) for s in p[2:10])):
			continue
		k = tuple(int(s, 16) for s in p[3:6])
		if not k[0] or not any(k[1:]) or max(k) > 65535:
			continue
		if p[10] and _IP.match(p[10]):
			ref = ':'.join(p[:10]) + ':http%3a//epg.invalid/'
		elif p[10] or p[0] != '1':
			continue
		if k in gasite and gasite[k][0] != canal:
			gasite[k] = ('', '')
		else:
			gasite[k] = (canal, ref)
	# Namespace is not part of uniqueEPGKey. Avoid leaking a schedule across satellites.
	if gasite:
		for ref, nume in servicii:
			if not isinstance(ref, str) or not isinstance(nume, str):
				continue
			try:
				k = tuple(int(s, 16) for s in ref.split(':', 6)[3:6])
			except ValueError:
				continue
			if k in gasite and gasite[k][0] != _canal(nume):
				del gasite[k]
	alternative, bein = {}, []
	for canal, ref in gasite.values():
		if canal in _BEIN:
			bein.append((_BEIN[canal], ref))
		for cid in _ALIAS.get(canal, ()):
			for sufix in ('', '@sd', '@hd') if '.' in cid else ('',):
				alternative.setdefault(cid + sufix, []).append(ref)
	_POTRIVIRI = alternative
	return bein


def cuAlternative(iterator, harta, accepta, exclude):
	"""Add missing IDs for this XMLTV iterator only. Preserve manual mappings."""
	adaugate, permise = {}, {}
	try:
		try:
			for cid, refs in _POTRIVIRI.items():
				if cid in harta or (exclude and exclude.match(cid)):
					continue
				for ref in refs:
					if ref not in permise:
						permise[ref] = accepta(ref)
					if permise[ref]:
						adaugate.setdefault(cid, []).append(ref)
		except Exception:
			# A failed supplemental filter must not interrupt the original import.
			adaugate.clear()
		harta.update(adaugate)
		yield from iterator
	finally:
		for cid, valori in adaugate.items():
			if harta.get(cid) is valori:
				del harta[cid]


def _scrie(cale, continut):
	"""Atomic write only when content differs, without extra files on every boot."""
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


def scrieSursa(cale, harta, descriere, url):
	surse = ET.Element('sources')
	categorie = ET.SubElement(surse, 'sourcecat', sourcecatname='HD Satelit')
	s = ET.SubElement(categorie, 'source', type='gen_xmltv', channels=harta, nocheck='1')
	ET.SubElement(s, 'description').text = descriere
	ET.SubElement(s, 'url').text = url
	_scrie(cale, ET.tostring(surse, encoding='utf-8', xml_declaration=True))


def _numeGolf(text):
	import unicodedata
	text = unicodedata.normalize('NFKD', text).casefold()
	text = ''.join(c for c in text if not unicodedata.combining(c))
	text = re.sub(r'^(?:ar|en)\s*:\s*', '', text.strip())
	text = re.sub(r'\.ae$', '', text).replace('+', ' plus ').replace('&', ' and ')
	cuvinte = re.findall(r'[^\W_]+', text)
	return ' '.join(c for c in cuvinte if c not in {'hd', 'sd', 'uhd', 'fhd', '4k', 'tv', 'the', 'channel', 'ch'})


# Known broadcast spellings, only as a fallback if no direct match exists.
_ALIAS_GOLF = {
	'ad sport 1': 'ad sports 1', 'ad sport 2': 'ad sports 2',
	'al ahad': 'alahad', 'al jazeera mubasher': 'al jazeera mobasher',
	'al jazeera 2': 'al jazeera mobasher 2', 'kuwait sports': 'kuwait sport',
	'trt arabi': 'trt arabiya', 'cnn': 'cnn international',
}


def _indexGolf(fisier):
	"""Keep only channel names and IDs with listings, never the programme tree."""
	import gzip
	from xml.parsers import expat
	nume, active = {}, set()
	parser = expat.ParserCreate()
	variante = None
	text = []

	def inceput(tag, atribute):
		nonlocal variante
		if tag == 'channel' and atribute.get('id'):
			cod = atribute['id']
			variante = nume.setdefault(cod, [cod])
		elif tag == 'display-name' and variante is not None:
			parser.CharacterDataHandler = text.append
		elif tag == 'programme':
			active.add(atribute.get('channel'))

	def sfarsit(tag):
		nonlocal variante
		if tag == 'display-name' and variante is not None:
			parser.CharacterDataHandler = None
			variante.append(''.join(text))
			text.clear()
		elif tag == 'channel':
			variante = None

	parser.StartElementHandler = inceput
	parser.EndElementHandler = sfarsit
	try:
		with gzip.open(fisier, 'rb') as f:
			parser.ParseFile(f)
	finally:
		# Release callbacks and their captured channel data even on truncated input.
		parser.StartElementHandler = parser.EndElementHandler = parser.CharacterDataHandler = None
	index = {}
	for cod, variante in nume.items():
		if cod in active:
			for varianta in variante:
				cheie = _numeGolf(varianta)
				if cheie:
					index.setdefault(cheie, cod)
	return index


def hartaGolf(fisier, lamedb, cale, activ):
	"""Match only local DVB TV services on 7W and 26E after each AE1 download."""
	from Components.HdsEditorCanaleDate import citeste_lamedb
	index = _indexGolf(fisier)
	if not activ():
		return
	with open(lamedb, 'rb') as f:
		db = citeste_lamedb(f.read())
	canale = ET.Element('channels')
	for serviciu in db.servicii.values():
		if serviciu.ns >> 16 not in (3530, 260) or serviciu.fel_tip != 'tv' or not serviciu.sid:
			continue
		cheie = _numeGolf(serviciu.nume)
		cod = index.get(cheie) or index.get(_ALIAS_GOLF.get(cheie))
		if cod:
			ET.SubElement(canale, 'channel', id=cod).text = serviciu.ref
	if activ():
		_scrie(cale, ET.tostring(canale, encoding='utf-8', xml_declaration=True))


def pregateste(servicii, selectate, dosar='/etc/epgimport', stare='/etc/enigma2/hds-ghid-completari.json'):
	"""Offer a source once and preserve any later deselection."""
	global _POTRIVIRI
	if not selectate:
		_POTRIVIRI = {}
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
	if not isinstance(servicii, (list, tuple)):
		servicii = list(servicii)
	harti = asocieri(servicii)
	harti['beinmena'] = _golf(servicii, os.path.dirname(stare))
	veche = os.path.join(dosar, 'hds-completari-beinmena.channels.xml')
	if not harti['beinmena'] and os.path.isfile(veche):
		_scrie(veche, b'<channels/>')
	for fel, randuri in harti.items():
		# The full Polska map already covers the local Eleven supplement.
		if not randuri or (fel == 'eleven' and 'HD Satelit - Polska (epg.ovh)' in selectate):
			continue
		descriere, url = SURSE[fel]
		if descriere not in existente:
			baza = os.path.join(dosar, 'hds-completari-' + fel)
			canale = ET.Element('channels')
			for id, ref in randuri:
				ET.SubElement(canale, 'channel', id=id).text = ref
			_scrie(baza + '.channels.xml', ET.tostring(canale, encoding='utf-8', xml_declaration=True))
			scrieSursa(baza + '.sources.xml', baza + '.channels.xml', descriere, url)
		if fel not in aplicate:
			if descriere not in selectate:
				noi.append(descriere)
			else:
				aplicate.append(fel)
	_scrie(stare, json.dumps(aplicate).encode('utf-8'))
	return noi


def _completari(G, servicii):
	global _POTRIVIRI
	if not G.instalat():
		_POTRIVIRI = {}
		return None
	selectate = G.citesteAlegerea()
	if not selectate:
		_POTRIVIRI = {}
		return None
	noi = pregateste(servicii or [], selectate)
	return (selectate, noi) if noi else None


def _aplica(G, completari):
	if completari is None:
		return None
	selectate, noi = completari
	if hasattr(G, 'completeazaAlegerea'):
		return G.completeazaAlegerea(selectate, noi)
	# The previous guide module may still be loaded during an online update.
	if G.citesteAlegerea() != selectate:
		return None
	alese = list(dict.fromkeys(selectate + noi))
	G.scrieAlegerea(alese)
	return alese


def completeaza(G, servicii=None):
	"""Synchronous contract for direct callers; startup uses completeazaInFundal."""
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


def _areCeCompleta(G):
	"""On the worker (disk): the two conditions of _completari, asked before reading all the channels. When they cannot be answered:
	yes, as before."""
	try:
		return bool(G.instalat() and G.citesteAlegerea())
	except Exception:
		return True


_inCurs = False
_asteptatori = []


def completeazaInFundal(G, gata):
	"""Single worker; import continuation returns to the main thread."""
	global _inCurs
	if _inCurs:
		_asteptatori.append(gata)
		return False
	from twisted.internet import reactor
	# VIT2212A (22.12.2026): this runs once, two minutes after the interface appears. The list of all the channels, sorted by name, is one
	# native call on the interface thread (~0.7 s on Zgemma H8.2H SE, over whatever key came then); without a chosen source, or
	# without EPG Import, nobody used it. So the worker looks first whether there is something to complete.
	servicii = []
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

	def citeste(are):
		global _POTRIVIRI
		if not are:
			_POTRIVIRI = {}
			termina(False)
			return
		try:
			servicii[:] = _servicii() or []
			reactor.callInThread(lucru)
		except Exception as e:
			print('[HdsGhidInternet] lista canalelor: %s' % type(e).__name__)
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
		reactor.callInThread(lambda: reactor.callFromThread(citeste, _areCeCompleta(G)))
	except Exception:
		_inCurs = False
		_asteptatori[:] = []
		raise
	return True


def _indexPolska(fisier):
	"""Read only the channel header from the importer's own compressed XMLTV file."""
	import gzip
	import unicodedata

	def cheie(nume):
		text = unicodedata.normalize('NFKD', nume.casefold().replace('ł', 'l').replace('_', ' '))
		text = ''.join(c for c in text if not unicodedata.combining(c))
		text = re.sub(r'^pl\s*:\s*|\b(?:f?hd|sd|pl|poland)\b', '', text)
		return re.sub(r'[^a-z0-9+]', '', text)

	def adauga(index, nume, cid):
		k = cheie(nume)
		if k and index.setdefault(k, cid) != cid:
			index[k] = None

	exacte, nume, aliasuri = {}, {}, {}
	with gzip.open(fisier, 'rb') as f:
		for eveniment, e in ET.iterparse(f, events=('start', 'end')):
			if e.tag == 'programme':
				break
			if eveniment == 'end' and e.tag == 'channel':
				cid = e.get('id')
				if cid:
					exacte[cid.casefold()] = cid
					adauga(nume, cid, cid)
					for label in e.findall('display-name'):
						if label.text:
							adauga(aliasuri, label.text, cid)
				e.clear()
		else:
			raise ValueError('Missing XMLTV programmes')
	if not exacte:
		raise ValueError('Missing XMLTV channels')

	def identifica(text):
		k = cheie(text)
		if k == 'elevensports14k':
			k = 'elevensports4k'
		return exacte.get(text.strip().casefold()) or nume.get(k, aliasuri.get(k))
	return identifica


def hartaPolska(fisier, lamedb, cale, actual):
	"""Rebuild local DVB references after each rescan, before the importer reads the map."""
	from Components.HdsEditorCanaleDate import citeste_lamedb, TIPURI_TV
	identifica = _indexPolska(fisier)
	with open(lamedb, 'rb') as f:
		db = citeste_lamedb(f.read())
	canale = ET.Element('channels')
	for s in db.servicii.values():
		if s.ns >> 16 != 130 or not s.sid or (s.tip not in TIPURI_TV and s.tip != 32):
			continue
		cid = identifica(s.nume)
		if cid:
			ET.SubElement(canale, 'channel', id=cid).text = s.ref
	if actual():
		_scrie(cale, ET.tostring(canale, encoding='utf-8', xml_declaration=True))
