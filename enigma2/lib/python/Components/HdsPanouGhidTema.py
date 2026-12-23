# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Guide panel and search letter, created only when the theme XML requests them."""
import time
from enigma import eEPGCache, eListboxPythonMultiContent, eTimer, gFont, RT_HALIGN_LEFT, RT_VALIGN_CENTER
from Components.MenuList import MenuList
from Components.Label import Label
import skin


class ListaGhidTema(MenuList):
	_inchisa = True

	def __init__(self):
		MenuList.__init__(self, [], enableWrapAround=True, content=eListboxPythonMultiContent)
		self._inchisa = False
		self._vizibila = False
		self._ref = ""
		self._ultima = 0.0
		self._inaltime = 32
		self.l.setFont(0, gFont("Regular", 22))
		self.l.setFont(1, gFont("Regular", 22))
		self.l.setItemHeight(self._inaltime)
		self.l.setBuildFunc(self._rand)
		self._ceas = eTimer()
		self._ceas.callback.append(self._actualizeaza)

	def applySkin(self, desktop, parent):
		atribute = []
		for a, v in self.skinAttributes or []:
			if a in ("font", "secondfont"):
				self.l.setFont(0 if a == "font" else 1, skin.parseFont(v, ((1, 1), (1, 1))))
			elif a == "itemHeight":
				try:
					h = int(v)
					if 12 <= h <= 300:
						self._inaltime = h
						self.l.setItemHeight(h)
				except (TypeError, ValueError):
					pass
			else:
				atribute.append((a, v))
		self.skinAttributes = atribute
		return MenuList.applySkin(self, desktop, parent)

	def setService(self, ref):
		if self._inchisa:
			return
		try:
			from enigma import eServiceReference
			interzis = eServiceReference.isDirectory | eServiceReference.isMarker
			cheie = ref.toString() if ref is not None and not ref.flags & interzis else ""
		except (AttributeError, TypeError, RuntimeError):
			cheie = ""
		if cheie != self._ref:
			self._ref = cheie
			self._ultima = 0.0
			self.setList([])
		if not cheie:
			self._ceas.stop()
		elif self._vizibila and time.monotonic() - self._ultima >= 5:
			self._actualizeaza()

	def _actualizeaza(self):
		if self._inchisa or not self._vizibila or not self._ref:
			return
		try:
			cache = eEPGCache.getInstance()
			date = cache.lookupEvent(["BDT", (self._ref, 0, -1, 24 * 60)]) or ()
		except (AttributeError, RuntimeError, TypeError):
			date = ()
		randuri = []
		for rand in date[:512]:
			try:
				inceput, durata, titlu = rand
				if inceput > 0 and durata > 0 and titlu:
					randuri.append((int(inceput), int(durata), str(titlu)))
			except (ValueError, TypeError):
				continue
		self.setList(randuri)
		self._ultima = time.monotonic()
		self._ceas.start(60000 if randuri else 5000, False)

	def _rand(self, inceput, durata, titlu):
		try:
			from Components import HdsTraducereEpg
			titlu = HdsTraducereEpg.text("titlu", titlu, self, False)
		except (ImportError, AttributeError):
			pass
		latime = self.instance.size().width() if self.instance is not None else 600
		ora = time.localtime(inceput)
		azi = time.localtime()
		format_ora = "%H:%M" if (ora.tm_year, ora.tm_yday) == (azi.tm_year, azi.tm_yday) else "%d.%m %H:%M"
		ora_text = time.strftime(format_ora, ora)
		coloana = min(latime // 2, max(75, int(self._inaltime * len(ora_text) * .48)))
		flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
		return [None,
			(eListboxPythonMultiContent.TYPE_TEXT, 0, 0, coloana, self._inaltime, 1, flags, ora_text),
			(eListboxPythonMultiContent.TYPE_TEXT, coloana + 10, 0, max(0, latime - coloana - 10), self._inaltime, 0, flags, titlu)]

	def hdsTraducereEpg(self):
		if not self._inchisa and self.instance is not None:
			self.l.invalidate()

	def onShow(self):
		if self._inchisa:
			return
		self._vizibila = True
		self._actualizeaza()

	def onHide(self):
		if not self._inchisa:
			self._vizibila = False
			self._ceas.stop()

	def preWidgetRemove(self, instance):
		self.onHide()
		MenuList.preWidgetRemove(self, instance)

	def destroy(self):
		self._inchisa = True
		self._ceas.stop()
		if self._actualizeaza in self._ceas.callback:
			self._ceas.callback.remove(self._actualizeaza)
		MenuList.destroy(self)


class LiteraCautareTema(Label):
	_inchisa = True

	def __init__(self):
		Label.__init__(self, "")
		self._inchisa = False
		self._ceas = eTimer()
		self._ceas.callback.append(self.goleste)

	def alege(self, text):
		if not self._inchisa:
			self.setText(str(text)[:1])
			self._ceas.start(1000, True)

	def goleste(self):
		if not self._inchisa:
			self.setText("")

	def onHide(self):
		if not self._inchisa:
			self._ceas.stop()
			self.goleste()

	def destroy(self):
		self._inchisa = True
		self._ceas.stop()
		if self.goleste in self._ceas.callback:
			self._ceas.callback.remove(self.goleste)
		Label.destroy(self)
