# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Distribuie copiile native pe firul UI, cu cursoare independente si memorie marginita."""
from collections import deque
import time


class Punte:

	def __init__(self, ceas=time.monotonic):
		self.ceas, self.surse = ceas, {}

	def citeste(self, info, cod, consumator):
		acum = self.ceas()
		epoca = None
		try:
			from enigma import iServiceInformation
			c = getattr(iServiceInformation, 'sHdsSpeechEpoch', None)
			if c is not None:
				epoca = info.getInfoObject(c)
		except (ImportError, AttributeError):
			pass
		cheie = (str(getattr(info, 'this', id(info))), cod, repr(epoca))
		for k, s in list(self.surse.items()):
			if acum - s['folosit'] > 5:
				del self.surse[k]
		if cheie not in self.surse:
			if len(self.surse) >= 8:
				del self.surse[min(self.surse, key=lambda k: self.surse[k]['folosit'])]
			self.surse[cheie] = dict(la=-1., folosit=acum, secventa=0, date=deque(maxlen=16), clienti={}, meta={}, info=info)
		s = self.surse[cheie]
		s['folosit'] = acum
		if acum - s['la'] >= .05:
			d = info.getInfoObject(cod)
			s['la'] = acum
			if isinstance(d, dict):
				s['meta'] = {k: v for k, v in d.items() if k not in ('date', 'salt')}
			if isinstance(d, dict) and (d.get('date') or d.get('salt') or d.get('cedat')):
				s['secventa'] += 1
				s['date'].append((s['secventa'], dict(d, date=d.get('date', b'')[:65536])))
		curse = s['clienti']
		# Un cititor nou incepe cu cea mai recenta copie, fara istoric de la alt canal.
		poz = curse.get(consumator, (s['secventa'] - 1, acum))[0]
		rez = dict(s['meta'])
		for n, d in s['date']:
			if n > poz:
				rez = dict(d)
				if n > poz + 1:
					rez['salt'] = True
				poz = n
				break
		curse[consumator] = (poz, acum)
		if len(curse) > 16:
			s['clienti'] = {consumator: curse.get(consumator, s['secventa'])}
		return rez

	def elibereaza(self, info, consumator):
		"""Ultimul client poate inchide copia nativa; ceilalti isi pastreaza datele."""
		identitate = str(getattr(info, 'this', id(info)))
		ocupat = False
		for k, s in list(self.surse.items()):
			if k[0] != identitate:
				continue
			s['clienti'].pop(consumator, None)
			s['clienti'] = {c: p for c, p in s['clienti'].items() if self.ceas() - p[1] < 2}
			if s['clienti']:
				ocupat = True
			else:
				del self.surse[k]
		return not ocupat


_PUNTE = Punte()


def citeste(info, cod, consumator):
	return _PUNTE.citeste(info, cod, consumator)


def elibereaza(info, consumator):
	return _PUNTE.elibereaza(info, consumator)
