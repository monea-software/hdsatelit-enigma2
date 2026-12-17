# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Planul aplicatiei elimina numai pachete atribuite prin evidenta opkg.

Nu sterge fisiere. Dependentele comune raman instalate, fara autoremove.
Radacina alternativa este exclusiv pentru probele PC.
"""
import hashlib
import json
import os
import posixpath
import re
import stat


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _cale(radacina, cale):
	return os.path.join(radacina, cale.lstrip('/'))


def _citeste(cale):
	with open(cale, encoding='utf-8') as f:
		text = f.read(8 * 1024 * 1024 + 1)
		if len(text) > 8 * 1024 * 1024:
			raise ValueError('lista opkg prea mare')
		return text


def _cheie(radacina, cale):
	local = _cale(radacina, cale)
	# O legatura finala este ea insasi fisierul pachetului. Parintii pot fi aliasuri.
	return os.path.join(os.path.realpath(os.path.dirname(local)), os.path.basename(local))


def _nume(text):
	return re.findall(r'(?<![a-z0-9+.-])[a-z0-9][a-z0-9+.-]*(?![a-z0-9+.-])', re.sub(r'\([^)]*\)', '', text))


# Programe de pornire verificate in retetele/lansatoarele proprii. Proprietarul
# efectiv se afla din .list, niciodata din numele comercial ori al modelului.
PROGRAME_PROPRII = {'media-center': '/usr/bin/kodi', 'hdsatelit-browser': '/usr/bin/hds-chromium',
	'navigator-mic': '/usr/bin/netsurf-fb'}
PROGRAME_COMUNE = frozenset(('/usr/bin/hds-navigator', '/usr/bin/hds-chromium'))
FISIERE_SISTEM = frozenset(('/usr/bin/enigma2', '/usr/bin/opkg', '/bin/opkg', '/sbin/init'))


def explicatie(a, A):
	if a.get('id') == 'navigator':
		return _t('Navigatorul este comun aplicațiilor web. Ascunderea cardului nu eliberează spațiu.')
	if A.fel(a) == A.FEL_SCURTATURA and a.get('id') != 'youtube':
		return _t('Acesta este un link web. Ascunderea nu eliberează spațiu și nu dezinstalează navigatorul.')
	if A.fel(a) == A.FEL_IMAGINE and a.get('id') != 'youtube':
		return _t('Aplicația este integrată în imagine. Eliminarea completă cere un pachet separat; acum o poți ascunde.')
	return _t('Ascunde păstrează fișierele. Dezinstalează elimină pachetele din plan și păstrează profilurile personale.')


def plan(a, catalog, A, L=None, argumente=None, radacina='/', aplicatii=None):
	"""(plan oficial imbogatit, eroare). Nicio lucrare si nicio scriere aici."""
	if L is None:
		from Components import HdsExtensiiLucru as L
	if argumente is None:
		from Components.Ipkg import opkgArguments as argumente
	def refuz(text):
		return None, (text, 'rau')
	if catalog is None:
		return refuz(_t('Se citește lista extensiilor. Încearcă din nou peste câteva secunde.'))
	if a.get('id') == 'navigator' or (A.fel(a) != A.FEL_PACHET and a.get('id') != 'youtube'):
		return refuz(explicatie(a, A))
	nume = A.numePachet(a)
	p = catalog.pachete.get(nume)
	if p is None or not p.instalat:
		return refuz(_t('Pachetul aplicației nu mai este instalat. Reîncarcă lista.'))
	if getattr(p, 'destinatie', ''):
		return refuz(_t('Pachetul este pe altă destinație opkg. Planul de eliminare trebuie verificat pentru acea destinație.'))
	if getattr(catalog, 'configurare', None) is None:
		return refuz(_t('Evidența opkg este incompletă. Reîncarcă lista înainte de dezinstalare.'))
	try:
		from Components import HdsPachete as P
		conf = catalog.configurare
		stari = {s['package']: s for s in P.citeste_strofe(_cale(radacina, conf.status_file))
			if s.get('status', '').split()[-1:] == ['installed'] and s.get('package')}
		if nume not in stari or stari[nume].get('version', '') != p.versiune_instalata:
			return refuz(_t('Evidența pachetelor s-a schimbat. Reîncarcă lista și verifică noul plan.'))
		liste, proprietari = {}, {}
		for n in stari:
			try:
				cai = set(_citeste(_cale(radacina, posixpath.join(conf.info_dir, n + '.list'))).splitlines())
			except (OSError, UnicodeError):
				# Evidenta incompleta nu poate demonstra ca un fisier este exclusiv.
				return refuz(_t('Lipsește lista fișierelor unui pachet instalat. Eliminarea nu este încă verificată.'))
			if any(not c.startswith('/') or posixpath.normpath(c) != c.rstrip('/') and c != '/' for c in cai):
				return refuz(_t('Lista fișierelor opkg conține căi nevalide.'))
			liste[n] = cai
			for c in cai:
				proprietari.setdefault(_cheie(radacina, c), set()).add(n)
		ancora = '/usr/lib/enigma2/python/Plugins/' + a.get('dosar', '') + '/plugin.py'
		if a.get('id') == 'youtube':
			ancora = '/usr/lib/enigma2/python/Screens/HdsYouTube.py'
		if proprietari.get(_cheie(radacina, ancora)) != {nume}:
			return refuz(_t('Fișierele aplicației nu aparțin exclusiv pachetului indicat. Este necesară separarea pachetului.'))
		tinte = {nume}
		program = PROGRAME_PROPRII.get(a.get('id'))
		if program:
			owner = proprietari.get(_cheie(radacina, program), set())
			if len(owner) != 1:
				return refuz(_t('Programul aplicației nu are un proprietar opkg unic. Eliminarea completă este incompletă.'))
			backend = next(iter(owner))
			identificatori = {backend} | set(_nume(stari[backend].get('provides', '')))
			if backend != nume and not identificatori.intersection(_nume(stari[nume].get('depends', ''))):
				return refuz(_t('Programul nu este o dependență dovedită a aplicației. Nu se elimină.'))
			tinte.update(owner)
		# Un browser cerut de alte scurtaturi nu se scoate implicit odata cu cardul sau.
		aplicatii = list(A.toate() if aplicatii is None else aplicatii)
		for alt in aplicatii:
			if alt.get('id') == a.get('id'):
				continue
			if A.numePachet(alt) in tinte or (program in PROGRAME_COMUNE and
				A.fel(alt) == A.FEL_SCURTATURA and A.program(alt, lambda c: os.path.exists(_cale(radacina, c)))[1] == program):
				return refuz(_t('Pachetul sau navigatorul este folosit și de alte aplicații. Nu se dezinstalează implicit.'))
		aliases = set(tinte)
		for n in tinte:
			aliases.update(_nume(stari[n].get('provides', '')))
		folositori = sorted(n for n, s in stari.items() if n not in tinte and
			aliases.intersection(_nume(s.get('depends', '') + ',' + s.get('pre-depends', ''))))
		if folositori:
			return refuz(_t('Pachetele sunt necesare altor componente instalate: %s') % ', '.join(folositori))
		bytes_, blocks, lipsa, vazute = 0, 0, False, set()
		python = os.path.realpath(_cale(radacina, '/usr/lib/enigma2/python')) + os.sep
		propriu = (os.path.realpath(_cale(radacina, '/usr/lib/enigma2/python/Plugins/' + a['dosar'])) + os.sep) if a.get('dosar') else None
		protejate = {_cheie(radacina, c) for c in FISIERE_SISTEM}
		comune = {_cheie(radacina, c) for c in PROGRAME_COMUNE}
		personale = [os.path.realpath(_cale(radacina, c)) + os.sep for c in ('/home', '/root', '/media', '/etc')]
		for n in tinte:
			for c in liste[n]:
				cheie = _cheie(radacina, c)
				if cheie in protejate:
					return refuz(_t('Pachetul include un program de bază al sistemului. Nu se dezinstalează ca aplicație.'))
				youtube = a.get('id') == 'youtube' and any(cheie.startswith(python + loc.replace('/', os.sep)) for loc in (
					'Screens/HdsYouTube.', 'Screens/__pycache__/HdsYouTube.',
					'Components/HdsYouTube.', 'Components/HdsYouTubeDale.',
					'Components/__pycache__/HdsYouTube.', 'Components/__pycache__/HdsYouTubeDale.'))
				if cheie.startswith(python) and not (propriu and cheie.startswith(propriu)) and not youtube and not os.path.isdir(_cale(radacina, c)):
					return refuz(_t('Pachetul include cod al interfeței comune. Eliminarea cere separarea pachetului.'))
				if cheie in comune and cheie != (_cheie(radacina, program) if program else None):
					return refuz(_t('Pachetul include un navigator comun. Eliminarea cere separarea pachetului.'))
				if any(cheie.startswith(prefix) for prefix in personale):
					return refuz(_t('Pachetul include date personale sau configurări. Separarea payloadului este incompletă.'))
				cale = _cale(radacina, c)
				if os.path.commonpath((os.path.realpath(radacina), os.path.realpath(os.path.dirname(cale)))) != os.path.realpath(radacina):
					return refuz(_t('Lista fișierelor opkg depășește rădăcina verificată.'))
				try:
					s = os.lstat(cale)
				except FileNotFoundError:
					lipsa = True
					continue
				if stat.S_ISDIR(s.st_mode):
					continue
				if proprietari[cheie] - tinte or s.st_nlink > 1:
					return refuz(_t('Payloadul conține fișiere partajate. Este necesară separarea pachetului.'))
				if cheie in vazute:
					continue
				vazute.add(cheie)
				bytes_ += s.st_size
				blocks += getattr(s, 'st_blocks', 0) * 512
		# Folosim pachetele reale pentru toate tintele, inclusiv executabilul separat.
		obiecte = dict(getattr(catalog, '_toate', {}), **catalog.pachete)
		planuri = []
		for n in sorted(tinte):
			obiect = obiecte.get(n)
			if n.startswith(('lib', 'python')):
				return refuz(_t('O componentă comună nu poate fi eliminată ca payload al aplicației.'))
			if obiect is None:
				obiect = P.Pachet(n)
				obiect.versiune_instalata = stari[n].get('version', '')
			q, err = L.planStergere(catalog, obiect, argumente)
			if q is None:
				return q, err
			planuri.append(q)
		optiuni = ()  # fara autoremove: bibliotecile si celelalte carduri raman
		args = argumente('remove', sorted(tinte), optiuni)
		if args is None:
			return refuz(_t('Tranzacția opkg a refuzat pachetele aplicației.'))
		q = dict(planuri[0])
		pastrate = sorted(set(n for n in stari if n not in tinte and any(n in _nume(stari[t].get('depends', '')) for t in tinte)))
		sursa = _t('liste opkg și mărimea fișierelor existente; estimare, fără profiluri')
		if lipsa:
			sursa += '; ' + _t('unele fișiere lipsesc')
		q.update(titlu=_t('Dezinstalezi %s?') % a['titlu'], buton=_t('Da'), implicitRenunta=True,
			pachete=sorted(tinte), tinte=[t for x in planuri for t in x['tinte']], argumente=args,
			randuri=[(_t('Pachete eliminate'), ', '.join(sorted(tinte))),
				(_t('Spațiu estimat'), P.marime_text(bytes_) or _t('Necunoscut')),
				(_t('Proveniența estimării'), sursa),
				(_t('Dependențe păstrate'), ', '.join(pastrate) or _t('Niciuna'))],
			nota=_t('Profilurile personale se păstrează. Bibliotecile comune nu se elimină automat.'),
			ade_estimare={'octeti': bytes_, 'blocuri_octeti': blocks, 'sursa': sursa}, ade_id=a['id'])
		# Amprenta acopera versiuni, dependente, proprietari, cai si estimare.
		identitate = {k: a.get(k, '') for k in ('id', 'fel', 'pachet', 'dosar', 'pornire')}
		identitate['pachet'] = A.numePachet(a)
		q['ade_amprenta'] = hashlib.sha256(json.dumps([identitate, stari, {n: sorted(v) for n, v in liste.items()},
			{k: sorted(v) for k, v in proprietari.items()},
			sorted(tinte), bytes_, blocks], sort_keys=True).encode('utf-8')).hexdigest()
		return q, None
	except (OSError, UnicodeError, ValueError, KeyError, AttributeError) as e:
		return refuz(_t('Evidența opkg nu poate fi verificată: %s') % type(e).__name__)


def pazesteLucrarea(lucrare, A, L):
	"""Revalideaza la frontiera procesului, dupa pregatirea pe fir a tranzactiei.

	Adaptor numai pe instanta acestei aplicatii; nu schimba managerul comun.
	Lacatul opkg ramane responsabil de excluderea proceselor concurente.
	"""
	if getattr(lucrare, '_ade_pazit', False):
		return
	lucrare._ade_pazit = True
	original = lucrare.ipkg.runCmd
	folosit = [False]

	def ruleaza(argumente):
		if folosit[0]:
			return
		folosit[0] = True
		a = A.gaseste(lucrare.plan.get('ade_id'))
		nou, err = A.planDezinstalare(a, L.incarcaCatalog()) if a else (None, None)
		if nou is not None and nou['ade_amprenta'] == lucrare.plan['ade_amprenta'] and argumente == nou['argumente']:
			return original(argumente)
		text = err[0] if err else _t('Planul s-a schimbat. Verifică noul plan înainte de dezinstalare.')
		lucrare.faza, lucrare.cod = 'gata', -1
		lucrare._scrie('eroare', text)
		lucrare.rezultat = {'reusit': False, 'titlu': _t('Dezinstalarea nu a pornit.'), 'stare': text,
			'culoare': 'rau', 'butoane': [_t('Închide')], 'ales': 0, 'repornire': False,
			'imagine_schimbata': False, 'cod_opkg': None, 'cod_efectiv': -1}
		L.catalogVechi()
		lucrare._anunta('gata', -1)

	lucrare.ipkg.runCmd = ruleaza
