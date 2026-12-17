# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Conditiile de utilizare verificate, separat de licenta codului si de ABI.

Identitatea este Package + seria Version, niciodata titlul, ordinea ori «Pro».
Nu alege alt candidat si nu modifica metadatele ori planificatorul pachetelor.
"""
import re

GRATUIT = 'enigma2-plugin-extensions-multi-stalkerpro'
LICENTA = 'enigma2-plugin-subscription-multi-stalkerpro'
# Seriile verificate in metadatele oficiale locale si evidenta variantei 1.2/1.3.
# O serie noua ramane necunoscuta pana la verificare, indiferent de nume/licenta.
_SERII = {GRATUIT: {'1.2': 'gratuita'}, LICENTA: {'1.3': 'licenta'}}


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def stare(p):
	versiune = getattr(p, 'versiune', '') or getattr(p, 'versiune_instalata', '')
	m = re.fullmatch(r'(\d+\.\d+)(?:[+~.-][0-9A-Za-z.+~_-]+)?', versiune or '')
	return _SERII.get(getattr(p, 'nume', ''), {}).get(m.group(1), 'necunoscuta') if m else 'necunoscuta'


def eticheta(p):
	s = stare(p)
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
		# Numele ramane disponibil pentru cautare; conditiile preced sursa in lista.
		d[2] = '%s · %s' % (eticheta(p), d[2])
		if getattr(p, 'nume', '') in _SERII:
			# Dalele au numai titlu si insigna de stare, fara subtitlu.
			d[1] = '%s · %s' % (eticheta(p), d[1])
	return tuple(d)


def detalii(L, catalog, fel, obj, extra):
	d = dict(L.detalii(catalog, fel, obj, extra))
	p = pachetRand(fel, obj, extra)
	if p is None:
		return d
	cheie = 'Licență' if getattr(p, 'nume', '') not in _SERII and getattr(p, 'licenta', '') else 'Variantă'
	d['etichete'] = [_t(cheie)] + list(d['etichete'])
	d['valori'] = [eticheta(p)] + list(d['valori'])
	# Identitatea completa, fara inlocuirea etichetelor de provenienta ale gestionarului.
	if getattr(p, 'nume', '') and p.nume not in d['valori']:
		d['etichete'].append(_t('Pachet'))
		d['valori'].append(p.nume)
	if stare(p) == 'gratuita':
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
		# Pentru aceasta familie nu acceptam trecerea la alt Package, nici prin
		# un inlocuitor de Python. Refuzul pastreaza cererea explicita a utilizatorului.
		if getattr(p, 'nume', '') in _SERII:
			inlocuitor = plan.get('inlocuitor')
			altul = LICENTA if p.nume == GRATUIT else GRATUIT
			if (inlocuitor and inlocuitor != p.nume) or (plan.get('pachete') and p.nume not in plan['pachete']) or \
				altul in (plan.get('argumente') or ()):
				return None, (_t('Varianta aleasă nu este disponibilă. Nu se instalează altă variantă în locul ei.'), 'chihlimbar')
		if len(pachete) == 1 or getattr(p, 'nume', '') in _SERII:
			randuri.append((_t('Variantă'), '%s · %s' % (eticheta(p), p.nume)))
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
	# Validarea foloseste exclusiv Package ales; nu cauta dupa titlu/versiune.
	if p.nume in _SERII and (not p.disponibil or catalog.pachete.get(p.nume) is not p):
		return None, (_t('Varianta aleasă nu este disponibilă. Nu se instalează altă variantă în locul ei.'), 'chihlimbar')
	return _cuVariante(L.planInstalare(catalog, p, *args, **kwargs), [p])


def planActualizare(L, catalog, pachete, *args, **kwargs):
	return _cuVariante(L.planActualizare(catalog, pachete, *args, **kwargs), pachete)


def planFisier(L, f, *args, **kwargs):
	return _cuVariante(L.planFisier(f, *args, **kwargs), [f])
