# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""One hidden YouTube page, without media or decoder access, for at most five minutes."""
import time

from . import lansator as L

_pagina = [None]
MINIM_LIBER_KIB = 128 * 1024
TERMEN_S = 300


def memorieLibera():
	# Swap does not make retaining a page safe on a small receiver.
	return L._campMeminfo('MemAvailable')


def poate(ecran):
	from . import setari as S
	nav = ecran.nav
	setare = getattr(S.initConfig(), 'pastreaza_youtube', None)
	return bool(ecran.mod == L.MOD_APLICATIE and ecran.aplicatie.get('id') == 'youtube'
		and setare is not None and setare.value and hasattr(L, '_evacuare_pagina') and nav is not None
		and nav.program() == L.CALE_LANSATOR and nav.stare in (L.ARATAT, L.ASCUNS)
		and 'pagina-pastrata' in nav._capabilitati and (L.pePC() or memorieLibera() >= MINIM_LIBER_KIB))


def opreste():
	if hasattr(L, '_evacuare_pagina'):
		L._evacuare_pagina[0] = None
	pagina, _pagina[0] = _pagina[0], None
	if pagina is not None:
		pagina.opreste()


def preia(ecran):
	from .ecrane import setariCurente
	pagina = _pagina[0]
	if pagina is None:
		return False
	if (L.activ() is not None or pagina.sesiune is not ecran.session or pagina.cheie != ecran.aplicatie or not pagina.valida()
			or pagina.setari != setariCurente()
			or pagina.retea != pagina.nav.m.prefix_retea(L.MOD_APLICATIE)):
		opreste()
		return False
	_pagina[0] = None
	L._evacuare_pagina[0] = None
	pagina.ceas.stop()
	ecran.nav, pagina.nav = pagina.nav, None
	ecran.nav.a = ecran
	ecran._dec_mediu, ecran._dec_server = pagina.m, pagina.s
	ecran._dec_ref = None
	ecran._dec_imprumutat = ecran._dec_fortat = False
	if pagina.s is not None:
		pagina.s.a = ecran
	L._activ[0] = ecran.nav
	ecran._opresteIptvAplicatie()
	ecran.nav._aratat_anuntat = False
	ecran.nav._ascultaVolum(True)
	ecran.nav._scrie('repaus 0')
	ecran.nav.reia()
	return True


class Pagina(L.Ascultator):
	def __init__(self, ecran):
		from .ecrane import decodorInapoi, setariCurente
		opreste()
		self.sesiune, self.cheie = ecran.session, dict(ecran.aplicatie)
		self.setari = setariCurente()
		self.retea = ecran.nav.m.prefix_retea(L.MOD_APLICATIE)
		self.nav, ecran.nav = ecran.nav, None
		self.m, ecran._dec_mediu = getattr(ecran, '_dec_mediu', None), None
		self.s, ecran._dec_server = getattr(ecran, '_dec_server', None), None
		ref, ecran._dec_ref = getattr(ecran, '_dec_ref', None), None
		if self.m is not None:
			decodorInapoi(self.m, None, ref, False, False)
		self.nav.a = self
		self.nav._ascultaVolum(False)
		if self.s is not None:
			self.s.a = self
		if L._activ[0] is self.nav:
			L._activ[0] = None
		self.inceput = time.monotonic()
		self.ceas = self.nav.m.ceas_nou(self.verifica)
		_pagina[0] = self
		L._evacuare_pagina[0] = opreste
		self.ceas.start(1000, False)

	def valida(self):
		from . import setari as S
		from Screens import Standby
		return bool(self.nav is not None and self.nav.stare == L.ASCUNS
			and S.initConfig().pastreaza_youtube.value and not Standby.inStandby
			and time.monotonic() - self.inceput < TERMEN_S and (L.pePC() or memorieLibera() >= MINIM_LIBER_KIB))

	def verifica(self):
		if not self.valida():
			opreste()

	def opreste(self):
		self.ceas.stop()
		nav, self.nav = self.nav, None
		# There is no decoder loan in the parked state, so synchronous eviction is safe.
		if nav is not None:
			nav.opresteAcum()
		if self.s is not None:
			self.s.opreste()
			self.s = None

	def laOprit(self, motiv):
		if _pagina[0] is self:
			_pagina[0] = None
		self.opreste()

	def laDecodorCere(self):
		return 'aplicatie'

	def laDecodorFereastra(self, argumente):
		pass

	def laDecodorGata(self):
		pass

	def laCerere(self, fel, date):
		# A hidden page must never open a dialog or steal the framebuffer.
		if self.nav is not None:
			self.nav._refuzaHbbtv(fel)
