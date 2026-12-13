# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Punte curata pentru apelul selectorului de skin din Meniu / Setari
from Plugins.SystemPlugins.SkinSelector.plugin import SkinSelector as SelectorBaza
from Components import HdsSkinuri
from Components.config import config


class SkinSelector(SelectorBaza):
	def _actualizeazaRosu(self):
		SelectorBaza._actualizeazaRosu(self)
		nume, incompleta = self._curent()
		restaurare = incompleta or HdsSkinuri._restaurareNeconfirmata(nume, self.root)
		self['key_green'].setText(_('Restaurează') if restaurare else _('Aplică acum'))
		self['key_blue'].setText('' if restaurare else _('La următoarea pornire'))

	def _listaNoua(self):
		# Alegerea ramane vizibila chiar cand a disparut intregul dosar.
		nume = HdsSkinuri.curent(config)
		if nume and nume != HdsSkinuri.DOSAR_IMAGINE and HdsSkinuri.caleSkin(self.root, nume) is None:
			if nume not in self.incomplete.values():
				eticheta = _('%s (fișiere lipsă)') % nume
				self.incomplete[eticheta] = nume
				self.skinlist.append(eticheta)
		SelectorBaza._listaNoua(self)

	def ok(self, acum=True):
		nume, incompleta = self._curent()
		if not incompleta and not HdsSkinuri._restaurareNeconfirmata(nume, self.root):
			return SelectorBaza.ok(self, acum)
		if getattr(self, '_restaurareCitire', None) is not None:
			return
		from Components.HdsImportSurse import Lucrare as Citire
		from Screens.MessageBox import MessageBox
		def citeste():
			try:
				return HdsSkinuri.planRestaurareTema(nume), None
			except (OSError, ValueError) as e:
				return None, str(e)
		def citit(rezultat, eroare):
			if getattr(self, '_inchisTeme', True):
				return
			self._restaurareCitire = None
			plan, motiv = rezultat if not eroare else (None, _('Pachetul local al temei nu a putut fi verificat.'))
			if plan is None:
				self._text(motiv)
				return
			def confirmat(da):
				if da is not True or getattr(self, '_inchisTeme', True):
					return
				def gata(bun, mesaj):
					if not getattr(self, '_inchisTeme', True):
						self._mesajTeme = mesaj
						self._cereListaTemelor()
				try:
					HdsSkinuri.restaureazaTema(plan, confirmat=True, gata=gata)
					self._text(_('Se restaurează fișierele temei...'))
				except (OSError, ValueError) as e:
					self._text(str(e))
			self.session.openWithCallback(confirmat, MessageBox, HdsSkinuri.textRestaurareTema(plan, _),
				MessageBox.TYPE_YESNO, default=False)
		self._restaurareCitire = Citire(citeste, citit)

__all__ = ["SkinSelector"]
