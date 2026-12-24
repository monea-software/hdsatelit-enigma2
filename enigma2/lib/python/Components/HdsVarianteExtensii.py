# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Terms of use verified, separate from code license and ABI.

Identity is Package + Version series, never title, order, or «Pro». Do not
choose another candidate and do not modify metadata or package planner.
"""
import re
try:
	from Components import HdsPachete as P
except ImportError:
	import HdsPachete as P

GRATUIT = 'enigma2-plugin-extensions-multi-stalkerpro'
LICENTA = 'enigma2-plugin-subscription-multi-stalkerpro'
# Series verified in local official metadata and version 1.2/1.3 record. A
# new series remains unknown until verification, regardless of name/license.
_SERII = {GRATUIT: {'1.2': 'gratuita'}, LICENTA: {'1.3': 'licenta'}}


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def stare(p, instalata=False):
	versiune = getattr(p, 'versiune_instalata', '')
	if not instalata:
		versiune = getattr(p, 'versiune', '') or versiune
	m = re.fullmatch(r'(\d+\.\d+)(?:[+~.-][0-9A-Za-z.+~_-]+)?', versiune or '')
	return _SERII.get(getattr(p, 'nume', ''), {}).get(m.group(1), 'necunoscuta') if m else 'necunoscuta'


def indiciuPython(p, eroare):
	# Only the loader can establish the mismatch. Never infer it from the title or feed.
	if (eroare.get('fel') != 'alt_python' or getattr(p, 'nume', '') != GRATUIT or
			stare(p, instalata=True) != 'gratuita' or p.actualizare):
		return ''
	return _t('Varianta gratuită instalată nu este compatibilă. Verifică mai târziu dacă apare o actualizare în Extensii. Nu e nevoie să pornești asistența.')


def eticheta(p, instalata=False):
	s = stare(p, instalata)
	if s == 'gratuita':
		return _t('Gratuită')
	if s == 'licenta':
		return _t('Cu licență')
	if getattr(p, 'nume', '') not in _SERII and getattr(p, 'licenta', ''):
		return p.licenta
	return _t('Condiții necunoscute')


def pachetRand(fel, obj, extra):
	if fel in ('pachet', 'fisier'):
		return obj
	return extra if fel in ('plugin', 'indisponibil') else None


def descriereRand(L, catalog, fel, obj, extra):
	d = list(L.descriereRand(catalog, fel, obj, extra))
	p = pachetRand(fel, obj, extra)
	if p is not None:
		# A failed import describes the installed package, not the feed candidate.
		varianta = eticheta(p, instalata=fel == 'indisponibil')
		d[2] = '%s · %s' % (varianta, d[2])
		if getattr(p, 'nume', '') in _SERII:
			# Tiles only have a title and a status badge.
			d[1] = '%s · %s' % (varianta, d[1])
		if fel == 'indisponibil' and indiciuPython(p, obj):
			import sys
			versiune = '%d.%d' % sys.version_info[:2]
			d[2] = _t('Nu merge cu Python %s. Verifică mai târziu.') % versiune + ' · ' + d[2]
			d[3] = _t('Incompatibilă')
	return tuple(d)


def detalii(L, catalog, fel, obj, extra):
	d = dict(L.detalii(catalog, fel, obj, extra))
	p = pachetRand(fel, obj, extra)
	# A manual installation may have a plugin descriptor but no package metadata.
	if getattr(p, 'nume', '') == 'enigma2-plugin-extensions-lcd4linux' or (
			fel == 'plugin' and str(getattr(obj, 'path', '')).rstrip('/').endswith('/Extensions/LCD4linux')):
		try:
			from Components.SystemInfo import SystemInfo
		except ImportError:
			SystemInfo = {}
		if SystemInfo.get('machinebuild') == 'viper4k':
			nota = _t('Conectează rama Samsung SPF-87H la portul USB 2.0. Pe USB 3.0, receptorul se poate bloca.')
			d['descriere'] = (nota + '\n' + d['descriere']).rstrip()
	if p is None:
		return d
	eticheta_date = 'Licența:' if getattr(p, 'nume', '') not in _SERII and getattr(p, 'licenta', '') else 'Variantă'
	d['etichete'] = [_t(eticheta_date)] + list(d['etichete'])
	d['valori'] = [eticheta(p, instalata=fel == 'indisponibil')] + list(d['valori'])
	# Full identity, without replacing the manager's provenance labels.
	if getattr(p, 'nume', '') and p.nume not in d['valori'] and not P.esteLimba(p.nume):
		d['etichete'].append(_t('Pachet'))
		d['valori'].append(p.nume)
	indiciu = indiciuPython(p, obj) if fel == 'indisponibil' else ''
	if indiciu:
		d['descriere'] = '\n'.join(x for x in (indiciu, d['descriere']) if x)
	elif stare(p, instalata=fel == 'indisponibil') == 'gratuita':
		d['descriere'] = '\n'.join(x for x in (d['descriere'],
			_t('Gratuitatea nu confirmă compatibilitatea binară cu versiunea Python a receptorului.')) if x)
	return d


def _cuVariante(rezultat, pachete):
	plan, eroare = rezultat
	if plan is None:
		return rezultat
	plan = dict(plan)
	randuri = []
	for p in pachete:
		# For this family we do not accept switching to another Package, not
		# even through a Python replacement. Refusal keeps the user's explicit request.
		if getattr(p, 'nume', '') in _SERII:
			inlocuitor = plan.get('inlocuitor')
			altul = LICENTA if p.nume == GRATUIT else GRATUIT
			if (inlocuitor and inlocuitor != p.nume) or (plan.get('pachete') and p.nume not in plan['pachete']) or \
				altul in (plan.get('argumente') or ()):
				return None, (_t('Varianta aleasă nu este disponibilă. Nu se instalează altă variantă în locul ei.'), 'chihlimbar')
		if len(pachete) == 1 or getattr(p, 'nume', '') in _SERII:
			label = 'Licența:' if p.nume not in _SERII and getattr(p, 'licenta', '') else 'Variantă'
			randuri.append((_t(label), '%s · %s' % (eticheta(p), p.nume)))
	if len(pachete) > 1:
		n = sum(getattr(p, 'nume', '') not in _SERII and not getattr(p, 'licenta', '') for p in pachete)
		if n:
			randuri.append((_t('Condiții necunoscute'), _t('%d pachete') % n))
	plan['randuri'] = randuri + list(plan.get('randuri', ()))
	if any(stare(p) == 'gratuita' for p in pachete):
		plan['nota'] = '\n'.join(x for x in (plan.get('nota', ''),
			_t('Gratuitatea nu confirmă compatibilitatea binară cu versiunea Python a receptorului.')) if x)
	return plan, eroare


def planInstalare(L, catalog, p, *args, **kwargs):
	# Validation uses exclusively chosen Package; does not search by title/version.
	if p.nume in _SERII and (not p.disponibil or catalog.pachete.get(p.nume) is not p):
		return None, (_t('Varianta aleasă nu este disponibilă. Nu se instalează altă variantă în locul ei.'), 'chihlimbar')
	return _cuVariante(L.planInstalare(catalog, p, *args, **kwargs), [p])


def planActualizare(L, catalog, pachete, *args, **kwargs):
	return _cuVariante(L.planActualizare(catalog, pachete, *args, **kwargs), pachete)


def planFisier(L, f, *args, **kwargs):
	return _cuVariante(L.planFisier(f, *args, **kwargs), [f])
