# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTeletext.py: image teletext viewer, on the TEXT key in the bar (Screens/InfoBar.py,
# hdsTeletextSauMesaj).
#
# Pages are collected by the kernel while the channel is running (lib/dvb/hdsteletext.cpp), so a page seen once in the
# carousel is shown immediately. Rendering is done by the eHdsTeletextWidget widget (lib/gui/ehdsteletext.cpp),
# using the skin font: "Classic Teletext" or "Smooth Teletext" (smoothed mosaic; internal name remains hd), with factory-disabled
# options: letter outline (only for light-colored ones), letter shadow, and, only for smooth, relief shapes.
# Pages can also come from a saved copy (Components/HdsTeletextCopie.py), without a tuner.
#
# Keys: digits (three, 100-899 page, visible in header while typing), UP / DOWN and CH+ / CH- for next/previous
# page from those received, LEFT / RIGHT for subpages, OK holds the subpage (or lets it run), colored keys
# (FastText, otherwise TOP, otherwise -1 / +1 / +100 / home page), INFO shows hidden content, TEXT toggles
# between full-screen and over-image, AUDIO shows the current page in original or translated, MENU (classic
# or smooth, outline, shadow, relief, translation, copies, refresh), EXIT closes (or clears typed digits).
#
# TRANSLATION ("Translate teletext" setting, factory-disabled; Components/HdsTraducereTeletext.py): the page is shown in original first;
# its text is sent for translation in the background (rendering does not wait), and when the translation arrives, the screen is
# called (hdsTraducereEpg) and applies it: in the page (translated rows over cells, eHdsTeletextWidget.setTraducere) or in a panel
# on the right, next to the shrunken page ("Translated teletext" setting). A small indicator on screen shows the status and the AUDIO
# key (original of current page; another page arrives translated again). The panel and indicator are a separate window
# (PanouTraducere, with its own skin), so they work on any skin. A kernel without setTraducere shows the translation in the panel.
#
# Web counterpart: /teletext (Plugins/Extensions/HdsWebControl/teletext_web.py), from the same common modules
# (Components/HdsTeletext.py, Components/HdsTeletextCopie.py).
from enigma import eHdsTeletextWidget, eHdsTeletext, eTimer, getDesktop, eSize, ePoint

from Components.ActionMap import ActionMap
from Components.GUIComponent import GUIComponent
from Components.Label import Label
from Components import HdsTeletext as T
from Components import HdsTeletextCopie as C
from Screens.Screen import Screen

MESAJ_MS = 2500
LATIME_CU_PANOU = 60    # with translation in panel: page on the left, on so many percent of screen width
MESAJ_LUNG_MS = 8000    # reason for a failed refresh (two rows to read)
CEAS_MS = 250
FAZA_MS = 500
LOC_COPIE = 0           # location of the copy from the TV in the kernel (eHdsTeletext.copy(0))


class PaginaTeletext(GUIComponent):
	"""Page widget (eHdsTeletextWidget): font from skin, type, status from header and page."""
	GUI_WIDGET = eHdsTeletextWidget

	def __init__(self):
		GUIComponent.__init__(self)


def _setari():
	try:
		return C.setari()
	except Exception:
		return None


def _valoare(s, nume):
	"""Value of an option (False if setting is missing)."""
	try:
		return bool(getattr(s, nume).value)
	except Exception:
		return False


def _salveaza(element):
	"""Setting written on the spot in /etc/enigma2/settings (like image format in bar), not only on shutdown."""
	element.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		print("[HdsTeletext] setarile nu s-au scris:", e)


def _fontHds(nume):
	"""HD font Satelit with role `nume` under a foreign skin (skin.fontHds); with HDSatelit chosen, `nume`"""
	try:
		import skin
		return skin.fontHds(nume)
	except Exception:
		return nume


# ---------------------------------------------------------------- page translation

def _setariTraducere():
	"""config.hds_traducere (Components/HdsTraducereSubtitrari.py), or None"""
	try:
		from Components import HdsTraducereSubtitrari
		return HdsTraducereSubtitrari.initConfig()
	except Exception:
		return None


def _modTraducere():
	""""page" or "panel" when "Translate teletext" is on, otherwise None"""
	s = _setariTraducere()
	try:
		if s is None or not s.teletext.value:
			return None
		return "panou" if s.teletext_mod.value == "panou" else "pagina"
	except Exception:
		return None


def _traducereTeletext():
	"""Components/HdsTraducereTeletext.py (common page translation), or None"""
	try:
		from Components import HdsTraducereTeletext
		return HdsTraducereTeletext
	except Exception as e:
		print("[HdsTeletext] traducerea:", e)
		return None


def _octetiPagina(numar, subcod, nucleu):
	"""cells of the shown page (eHdsTeletext.page, without header), or None"""
	n = nucleu if nucleu is not None else T.nucleu()
	if n is None:
		return None
	try:
		r = n.pagina(int(numar), int(subcod), "", 0)
	except Exception:
		return None
	return r[3] if r else None


class PanouTraducere(Screen):
	"""Translation panel and hint, a window above teletext (with its skin; location given by HdsTeletext). Skin is written
	on 1920x1080 (resolution=): under a skin with another resolution it shrinks with the screen, with HD fonts
	Satelit (skin.py, scaraEcran)."""
	skin = """<screen name="HdsTeletextTraducere" resolution="1920,1080" position="1180,60" size="700,960" flags="wfNoBorder" backgroundColor="transparent" zPosition="1">
		<widget name="panou" position="0,0" size="700,850" font="Regular;28" foregroundColor="#ffffff" backgroundColor="#14181f" valign="top" zPosition="1" />
		<widget name="indiciu" position="0,860" size="700,100" font="Regular;24" foregroundColor="#ffe9a8" backgroundColor="#14181f" halign="center" valign="center" zPosition="1" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self["panou"] = Label("")
		self["indiciu"] = Label("")


class HdsTeletext(Screen):
	skin = """<screen name="HdsTeletext" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="transparent" title="Teletext">
		<widget name="pagina" position="0,0" size="1920,1080" font="Regular;40" zPosition="1" />
		<widget name="mesaj" position="560,496" size="800,88" font="Regular;36" halign="center" valign="center" foregroundColor="#ffffff" backgroundColor="#1a1d24" zPosition="2" />
	</screen>"""

	def __init__(self, session, pagina=None, copie=None):
		Screen.__init__(self, session)
		self.setTitle(_("Teletext"))
		self["pagina"] = PaginaTeletext()
		self["mesaj"] = Label("")
		self.copie = None           # information of the shown copy (Components/HdsTeletextCopie.copy) or None = direct
		self.nucleu = None          # None = current running channel; otherwise eHdsTeletext.copy(LOC_COPIE)
		if copie:
			info = C.incarca(copie, LOC_COPIE)
			if info is not None:
				self.copie = info
				self.nucleu = eHdsTeletext.copie(LOC_COPIE)
		st = T.stare(self.nucleu)
		self.initiala = st["initiala"]
		self.numar = T.normalizeaza(pagina) or self.initiala
		self.subcod = -1
		self.tinut = False
		self.ascuns = False
		self.tastare = T.Tastare()
		self.gasita = False
		self.faza = 0
		self.tradus_original = False    # AUDIO: current page in original (another page comes translated again)
		self._trad_rez = None           # translation result shown (Components/HdsTraducereTeletext.Result)
		self._trad_pus = None           # result put in kernel (setTraducere)
		self._trad_forteaza = False     # a translation arrived: page is requested again
		self._trad_panou = False        # page is shrunk for panel
		self._trad_dialog = None        # PanouTraducere
		self._trad_vazut = None         # (geometry, panel, hint) shown
		self._mesaj_x = None            # location of message box from skin (x), without panel
		self.mesaj_temporar = ""
		self.mesaj_loc = None       # (position, size) of message box from skin; a long message raises it as needed
		self["actiuni"] = ActionMap(["NumberActions", "ColorActions", "DirectionActions", "OkCancelActions",
			"HdsTeletextActions"], {
			"1": lambda: self.cifra(1), "2": lambda: self.cifra(2), "3": lambda: self.cifra(3),
			"4": lambda: self.cifra(4), "5": lambda: self.cifra(5), "6": lambda: self.cifra(6),
			"7": lambda: self.cifra(7), "8": lambda: self.cifra(8), "9": lambda: self.cifra(9),
			"0": lambda: self.cifra(0),
			"red": lambda: self.culoare(0), "green": lambda: self.culoare(1),
			"yellow": lambda: self.culoare(2), "blue": lambda: self.culoare(3),
			"up": lambda: self.pas(1), "down": lambda: self.pas(-1),
			"left": lambda: self.subpagina(-1), "right": lambda: self.subpagina(1),
			"ok": self.tine, "cancel": self.iesire,
			"mod": self.schimbaMod, "ascuns": self.schimbaAscuns, "meniu": self.meniu,
			"paginaInainte": lambda: self.pas(1), "paginaInapoi": lambda: self.pas(-1),
			"traducere": self.schimbaTraducerea,
		}, -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.ceas_faza = eTimer()
		self.ceas_faza.callback.append(self.schimbaFaza)
		self.ceas_mesaj = eTimer()
		self.ceas_mesaj.callback.append(self.mesajExpirat)
		self.onLayoutFinish.append(self.porneste)
		self.onClose.append(self.opreste)
		# panel (its window, above) leaves with teletext when a menu opens over it, then returns
		self.onHide.append(self._laAscundere)
		self.onShow.append(self._laAratare)

	# ---------------------------------------------------------------- start and stop

	def porneste(self):
		w = self["pagina"].instance
		desktop = getDesktop(0).size()
		# on any skin the page has the whole screen: widget (and window) as the desktop
		self.instance.move(ePoint(0, 0))
		self.instance.resize(eSize(desktop.width(), desktop.height()))
		w.move(ePoint(0, 0))
		w.resize(eSize(desktop.width(), desktop.height()))
		s = _setari()
		w.setPeste(1 if s is not None and s.peste.value else 0)
		w.setHd(1 if s is not None and s.hd.value else 0)     # smooth factory-disabled (0.3.0)
		# options, factory-disabled
		for nume in ("contur", "umbra", "relief"):
			getattr(w, "set" + nume.capitalize())(1 if s is not None and _valoare(s, nume) else 0)
		w.setSursa(LOC_COPIE if self.nucleu is not None else -1)
		try:
			self._trad_dialog = self.session.instantiateDialog(PanouTraducere)
		except Exception as e:
			print("[HdsTeletext] panoul traducerii:", e)
			self._trad_dialog = None
		self.aratPagina()
		if self.copie is not None:
			self.anunta(_("Copia din %s") % C.data_text(self.copie.get("data")))
		self.ceas.start(CEAS_MS, False)
		self.ceas_faza.start(FAZA_MS, False)

	def opreste(self):
		T.PE_TELEVIZOR["numar"] = None
		T.PE_TELEVIZOR["subcod"] = -1
		self.ceas.stop()
		self.ceas_faza.stop()
		self.ceas_mesaj.stop()
		if self._trad_dialog is not None:
			try:
				self._trad_dialog.hide()
				self.session.deleteDialog(self._trad_dialog)
			except Exception as e:
				print("[HdsTeletext] panoul traducerii:", e)
			self._trad_dialog = None

	# ---------------------------------------------------------------- page

	def textStare(self):
		if self.tastare.in_curs:
			return T.text_stare(self.numar, self.tastare.cifre)
		text = T.text_stare(self.numar)
		w = self["pagina"].instance
		toate = T.subpagini(self.numar, self.nucleu)
		poz = T.subcod_text(w.subcodAratat() if w else -1, toate)
		if poz and len(text) + 1 + len(poz) <= 8:
			text += " " + poz
		return text

	def aratPagina(self):
		w = self["pagina"].instance
		if w is None:
			return
		w.setStare(self.textStare())
		self.gasita = bool(w.setPagina(self.numar, self.subcod if self.tinut else -1))
		if self.nucleu is None:
			T.PE_TELEVIZOR["numar"] = self.numar
			T.PE_TELEVIZOR["subcod"] = self.subcod if self.tinut else -1
		self.mesajPagina()
		self.traducePagina()

	def actualizeaza(self):
		w = self["pagina"].instance
		if w is None:
			return
		self.gasita = bool(w.actualizeaza())
		w.setStare(self.textStare())
		self.mesajPagina()
		self.traducePagina()

	# ---------------------------------------------------------------- translation

	def hdsTraducereEpg(self):
		"""translator (Components/HdsTraducereTexte.py): translations arrived, or setting changed"""
		self._trad_forteaza = True
		self.traducePagina()

	def _refCanal(self):
		if self.copie is not None:
			return self.copie.get("ref") or ""
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None else ""
		except Exception:
			return ""

	def traducePagina(self):
		"""shown page, translated if setting is on: its text goes in background, translation is put when it arrives"""
		w = self["pagina"].instance
		if w is None:
			return
		mod = _modTraducere()
		M = _traducereTeletext() if mod is not None else None
		if M is None or not T.are_teletext(self.nucleu):
			self._puneTraducerea(None, None)
			return
		if self.tradus_original:
			self._puneTraducerea(None, mod, original=True)
			return
		subcod = w.subcodAratat()
		octeti = _octetiPagina(self.numar, subcod, self.nucleu) if self.gasita and subcod >= 0 else None
		if octeti is None:
			self._puneTraducerea(None, mod)
			return
		forteaza, self._trad_forteaza = self._trad_forteaza, False
		try:
			rez = M.traducere().pagina(self._refCanal(), self.numar, subcod, octeti, cine=self, forteaza=forteaza)
		except Exception as e:
			print("[HdsTeletext] traducerea paginii %d: %s" % (self.numar, e))
			rez = None
		self._puneTraducerea(rez, mod)

	def _puneTraducerea(self, rez, mod, original=False):
		"""translation in kernel (page mode) or in panel, and hint; mode None = translation off"""
		w = self["pagina"].instance
		if w is None:
			return
		self._trad_rez = rez
		cu_nucleu = hasattr(w, "setTraducere")
		if mod == "pagina" and not cu_nucleu:
			mod = "panou"            # old kernel: translation only in panel
		M = _traducereTeletext()
		tradus = rez is not None and M is not None and rez.fel == M.FEL_TRADUS and not original
		if cu_nucleu:
			if mod == "pagina" and tradus:
				if self._trad_pus is not rez:
					w.setTraducere(self.numar, rez.amprenta, rez.litere, rez.culori)
					self._trad_pus = rez
			elif self._trad_pus is not None:
				w.stergeTraducere()
				self._trad_pus = None
		self._potrivestePagina(mod == "panou" and not original)
		if mod is None:
			self._arataDialog(None, None, None)
			return
		indiciu = self._textStare(rez, original)
		indiciu += u"\n" + (_("AUDIO: traducerea") if original else _("AUDIO: originalul"))
		if mod == "panou" and not original:
			if tradus:
				panou = u"\n".join(rez.panou)
			else:
				panou = self._textStare(rez, original)
			self._arataDialog("panou", panou, indiciu)
		else:
			self._arataDialog("pagina", None, indiciu)

	def _textStare(self, rez, original):
		M = _traducereTeletext()
		if original:
			return _("Pagina în original")
		if rez is None or M is None:
			return (_("Pagina %d se caută") % self.numar) if not self.gasita else _("Se traduce pagina…")
		if rez.fel == M.FEL_TRADUS:
			return _("Pagina tradusă")
		if rez.fel == M.FEL_LUCRU:
			return _("Se traduce pagina…")
		if rez.fel == M.FEL_DEJA:
			return _("Pagina e deja în limba ta")
		if rez.fel == M.FEL_GOL:
			return _("Pagina nu are text de tradus")
		return _("Traducerea nu are un serviciu gata: Meniu, Traducerea subtitrărilor")

	def _potrivestePagina(self, cu_panou):
		"""page full screen or shrunk on the left, next to panel"""
		if cu_panou == self._trad_panou:
			return
		self._trad_panou = cu_panou
		w = self["pagina"].instance
		desktop = getDesktop(0).size()
		latime = desktop.width() * LATIME_CU_PANOU // 100 if cu_panou else desktop.width()
		w.resize(eSize(latime, desktop.height()))
		# messages remain in the middle of the page (not under panel)
		l = self["mesaj"].instance
		if l is not None:
			if self.mesaj_loc is None:
				self.mesaj_loc = (l.position(), l.size())
			poz, mar = self.mesaj_loc
			if self._mesaj_x is None:
				self._mesaj_x = poz.x()
			x = (latime - mar.width()) // 2 if cu_panou else self._mesaj_x
			self.mesaj_loc = (ePoint(x, poz.y()), mar)
			self.potrivesteMesajul()

	def _arataDialog(self, fel, panou, indiciu):
		"""type: "panel" (panel on the right, hint under it), "page" (only hint, next to page) or None"""
		d = self._trad_dialog
		if d is None or d.instance is None:
			return
		if fel is None:
			if self._trad_vazut is not None:
				d.hide()
				self._trad_vazut = None
			return
		desktop = getDesktop(0).size()
		W, H = desktop.width(), desktop.height()
		w = self["pagina"].instance
		if fel == "panou":
			x = W * LATIME_CU_PANOU // 100 + W // 96
			y = H // 18
			loc = (x, y, W - x - W // 48, H - 2 * y)
		else:
			dreapta = w.paginaX() + w.paginaLatime()
			lat = max(W - dreapta - W // 48, W // 8)
			x = min(W - lat - W // 96, dreapta + W // 96)
			loc = (x, H - H // 6 - H // 36, lat, H // 6)
		vazut = (fel, loc, panou, indiciu)
		if vazut == self._trad_vazut:
			return
		x, y, lat, ina = loc
		ina_indiciu = H // 10 if fel == "panou" else ina
		cheie_geom = (fel, loc)
		if self._trad_vazut is None or self._trad_vazut[:2] != cheie_geom:
			d.instance.move(ePoint(x, y))
			d.instance.resize(eSize(lat, ina))
			p, i = d["panou"].instance, d["indiciu"].instance
			if fel == "panou":
				p.move(ePoint(0, 0))
				p.resize(eSize(lat, ina - ina_indiciu - H // 90))
				d["panou"].show()
			else:
				d["panou"].hide()
			i.move(ePoint(0, ina - ina_indiciu))
			i.resize(eSize(lat, ina_indiciu))
			# hint follows Text size (Components/HdsMarireText); panel above chooses for itself the largest
			# letter that fits (_writePanel), unchanged
			from Components import HdsMarireText as MT
			i.setFont(MT.fontCod(_fontHds("Regular"), max(14, H * (24 if fel == "panou" else 22) // 1080)))
		d["indiciu"].setText(indiciu or u"")
		if fel == "panou":
			self._scriePanou(d, panou or u"", ina - ina_indiciu - H // 90)
		self._trad_vazut = vazut
		if self.shown:
			d.show()

	def _laAscundere(self):
		if self._trad_dialog is not None and self._trad_vazut is not None:
			self._trad_dialog.hide()

	def _laAratare(self):
		if self._trad_dialog is not None and self._trad_vazut is not None:
			self._trad_dialog.show()

	def _scriePanou(self, d, text, inaltime):
		"""panel text, using the largest possible font (from 30 down, to 1080 rows)"""
		from enigma import gFont
		p = d["panou"].instance
		H = getDesktop(0).size().height()
		d["panou"].setText(text)
		familie = _fontHds("Regular")
		for marime in (30, 28, 26, 24, 22, 20, 18):
			p.setFont(gFont(familie, max(12, H * marime // 1080)))
			try:
				if p.calculateSize().height() <= inaltime:
					break
			except Exception:
				break

	def schimbaTraducerea(self):
		"""AUDIO: current page in original or translated"""
		if _modTraducere() is None:
			self.anunta(_("Traducerea teletextului e oprită. O pornești din MENU."))
			return
		self.tradus_original = not self.tradus_original
		self.traducePagina()
		self.anunta(_("Pagina în original. AUDIO: traducerea.") if self.tradus_original else
			_("Pagina tradusă. AUDIO: originalul."))

	def schimbaSetareaTraducerii(self, nume):
		"""from MENU: "teletext" (on / off) or "teletext_mod" (in page / in panel), written on the spot"""
		s = _setariTraducere()
		if s is None:
			return
		try:
			if nume == "teletext":
				s.teletext.value = not s.teletext.value
				_salveaza(s.teletext)
				self.anunta(_("Traducerea teletextului pornită") if s.teletext.value else _("Traducerea teletextului oprită"))
			else:
				s.teletext_mod.value = "pagina" if s.teletext_mod.value == "panou" else "panou"
				_salveaza(s.teletext_mod)
				self.anunta(_("Traducerea într-un panou") if s.teletext_mod.value == "panou" else _("Traducerea în pagină"))
		except Exception as e:
			print("[HdsTeletext] setarea traducerii:", e)
		self.tradus_original = False
		self.traducePagina()

	def schimbaFaza(self):
		w = self["pagina"].instance
		if w is not None and w.areIntermitente():
			self.faza ^= 1
			w.setFaza(self.faza)

	def mesajPagina(self):
		if self.mesaj_temporar:
			text = self.mesaj_temporar
		elif not T.are_teletext(self.nucleu):
			text = _("Canalul acesta nu are teletext.")
		elif not self.gasita and not self.tastare.in_curs:
			if self.nucleu is not None:
				text = _("Pagina %d nu e în copie") % self.numar
			else:
				text = _("Pagina %d se caută") % self.numar
		else:
			text = ""
		if self["mesaj"].getText() != text:
			self["mesaj"].setText(text)
			self.potrivesteMesajul()
		if text:
			self["mesaj"].show()
		else:
			self["mesaj"].hide()

	def potrivesteMesajul(self):
		"""The skin message box has room for two rows; a long message (reason for a failed refresh) expands
		it as needed (up to 4 times), remaining centered; a short message brings it back."""
		l = self["mesaj"].instance
		if l is None:
			return
		if self.mesaj_loc is None:
			self.mesaj_loc = (l.position(), l.size())
		poz, mar = self.mesaj_loc
		try:
			l.resize(mar)
			nevoie = l.calculateSize().height() + 24
		except Exception:
			return
		h = max(mar.height(), min(nevoie, 4 * mar.height()))
		if h != mar.height():
			l.resize(eSize(mar.width(), h))
		l.move(ePoint(poz.x(), poz.y() - (h - mar.height()) // 2))

	def anunta(self, text, ms=MESAJ_MS):
		self.mesaj_temporar = text
		self.ceas_mesaj.start(ms, True)
		self.mesajPagina()

	def mesajExpirat(self):
		self.mesaj_temporar = ""
		self.mesajPagina()

	def mergiLa(self, numar):
		numar = T.normalizeaza(numar)
		if numar is None:
			return
		self.tastare.sterge()
		if numar != self.numar:
			self.tradus_original = False     # other page: translated again
			self._trad_pus = None             # the kernel forgets the translation of the previous page (setPagina)
		self.numar = numar
		self.subcod = -1
		self.tinut = False
		self.aratPagina()

	# ---------------------------------------------------------------- keys

	def cifra(self, cifra):
		numar = self.tastare.apasa(cifra)
		if numar is not None:
			self.mergiLa(numar)
		else:
			self.aratPagina()

	def pas(self, directie):
		self.mergiLa(T.vecina(self.numar, directie, T.pagini_existente(self.nucleu)))

	def culoare(self, index):
		w = self["pagina"].instance
		subcod = w.subcodAratat() if w is not None else -1
		tinta = T.taste_colorate(self.numar, subcod, self.nucleu, initiala=self.initiala)["tinte"][index]
		if tinta:
			self.mergiLa(tinta)

	def subpagina(self, directie):
		toate = T.subpagini(self.numar, self.nucleu)
		if len(toate) < 2:
			return
		w = self["pagina"].instance
		acum = w.subcodAratat() if w is not None else -1
		k = toate.index(acum) if acum in toate else 0
		self.subcod = toate[(k + directie) % len(toate)]
		self.tinut = True
		self.aratPagina()
		self.anunta(_("Subpagina %d din %d, ținută") % (toate.index(self.subcod) + 1, len(toate)))

	def tine(self):
		toate = T.subpagini(self.numar, self.nucleu)
		if self.tinut:
			self.tinut = False
			self.subcod = -1
			self.aratPagina()
			self.anunta(_("Subpaginile merg singure"))
			return
		w = self["pagina"].instance
		acum = w.subcodAratat() if w is not None else -1
		if acum < 0:
			return
		self.subcod = acum
		self.tinut = True
		self.aratPagina()
		if len(toate) > 1 and acum in toate:
			self.anunta(_("Subpagina %d din %d, ținută") % (toate.index(acum) + 1, len(toate)))
		else:
			self.anunta(_("Pagina ținută"))

	def schimbaAscuns(self):
		self.ascuns = not self.ascuns
		w = self["pagina"].instance
		if w is not None:
			w.setArataAscuns(1 if self.ascuns else 0)
		self.anunta(_("Se vede ce era ascuns") if self.ascuns else _("Ce era ascuns nu se mai vede"))

	def schimbaMod(self):
		w = self["pagina"].instance
		peste = 0 if (w is not None and w.getPeste()) else 1
		if w is not None:
			w.setPeste(peste)
		s = _setari()
		if s is not None:
			s.peste.value = bool(peste)
			_salveaza(s.peste)
		self.anunta(_("Teletextul peste imagine") if peste else _("Teletextul pe tot ecranul"))

	def schimbaHd(self):
		w = self["pagina"].instance
		hd = 0 if (w is not None and w.getHd()) else 1
		if w is not None:
			w.setHd(hd)
		s = _setari()
		if s is not None:
			s.hd.value = bool(hd)
			_salveaza(s.hd)
		self.anunta(_("Teletext neted") if hd else _("Teletext clasic"))

	def schimbaOptiune(self, nume):
		"""Outline, shadow or relief: on / off, written on the spot in settings and shown on the page."""
		s = _setari()
		pornit = not _valoare(s, nume)
		if s is not None:
			getattr(s, nume).value = pornit
			_salveaza(getattr(s, nume))
		w = self["pagina"].instance
		if w is not None:
			getattr(w, "set" + nume.capitalize())(1 if pornit else 0)
		self.anunta({
			"contur": (_("Conturul literelor pornit"), _("Conturul literelor oprit")),
			"umbra": (_("Umbra literelor pornită"), _("Umbra literelor oprită")),
			"relief": (_("Formele în relief pornite"), _("Formele în relief oprite")),
		}[nume][0 if pornit else 1])

	# ---------------------------------------------------------------- MENU: classic or smooth, options, copies

	def meniu(self):
		from Screens.ChoiceBox import ChoiceBox
		w = self["pagina"].instance
		hd = w is not None and w.getHd()
		s = _setari()
		automata = s is None or s.copie_automata.value
		lista = [(_("Teletext clasic") if hd else _("Teletext neted"), "hd")]
		lista.append((_("Contur litere: oprește") if _valoare(s, "contur") else _("Contur litere: pornește"), "contur"))
		lista.append((_("Umbra literelor: oprește") if _valoare(s, "umbra") else _("Umbra literelor: pornește"), "umbra"))
		if hd:
			# relief shapes are only visible in smooth teletext
			lista.append((_("Forme în relief: oprește") if _valoare(s, "relief") else _("Forme în relief: pornește"),
				"relief"))
		mod_tr = _modTraducere()
		lista.append((_("Oprește traducerea teletextului") if mod_tr else _("Pornește traducerea teletextului"), "traducere"))
		if mod_tr:
			lista.append((_("Traducerea într-un panou") if mod_tr == "pagina" else _("Traducerea în pagină"),
				"traducere_mod"))
			lista.append((_("Pagina în original (AUDIO)") if not self.tradus_original else
				_("Pagina tradusă (AUDIO)"), "traducere_original"))
		if self.nucleu is not None:
			lista.append((_("Teletextul canalului de acum"), "direct"))
		lista.append((_("Copiile de teletext"), "copii"))
		if self.nucleu is None and T.are_teletext():
			lista.append((_("Salvează acum copia canalului"), "salveaza"))
		if self.copie is not None:
			lista.append((_("Reîmprospătează copia (zap pe canal, apoi înapoi)"), "reimprospateaza"))
		lista.append((_("Copia automată: oprește") if automata else _("Copia automată: pornește"), "automata"))
		self.session.openWithCallback(self.meniuAles, ChoiceBox, title=_("Teletext"), list=lista)

	def meniuAles(self, ales):
		if not ales:
			return
		fel = ales[1]
		if fel == "hd":
			self.schimbaHd()
		elif fel in ("contur", "umbra", "relief"):
			self.schimbaOptiune(fel)
		elif fel == "traducere":
			self.schimbaSetareaTraducerii("teletext")
		elif fel == "traducere_mod":
			self.schimbaSetareaTraducerii("teletext_mod")
		elif fel == "traducere_original":
			self.schimbaTraducerea()
		elif fel == "direct":
			self.sursa(None)
		elif fel == "copii":
			self.alegeCopie()
		elif fel == "salveaza":
			self.salveazaAcum()
		elif fel == "reimprospateaza":
			self.reimprospateaza()
		elif fel == "automata":
			s = _setari()
			if s is not None:
				s.copie_automata.value = not s.copie_automata.value
				_salveaza(s.copie_automata)
				self.anunta(_("Copia automată pornită") if s.copie_automata.value else _("Copia automată oprită"))

	def alegeCopie(self):
		from Screens.ChoiceBox import ChoiceBox
		lista = lista_copii()
		if not lista:
			self.anunta(_("Nu ai încă nicio copie de teletext."))
			return
		self.session.openWithCallback(self.copieAleasa, ChoiceBox, title=_("Copiile de teletext"), list=lista)

	def copieAleasa(self, ales):
		if ales:
			self.sursa(ales[1])

	def sursa(self, ref):
		"""Pages from the copy of channel `ref`, or from the currently running channel (ref None)."""
		w = self["pagina"].instance
		if ref:
			info = C.incarca(ref, LOC_COPIE)
			if info is None:
				self.anunta(_("Copia nu se poate citi."))
				return
			self.copie = info
			self.nucleu = eHdsTeletext.copie(LOC_COPIE)
		else:
			self.copie = None
			self.nucleu = None
		if w is not None:
			w.setSursa(LOC_COPIE if self.nucleu is not None else -1)
		self.tradus_original = False
		self._trad_pus = None
		self.initiala = T.stare(self.nucleu)["initiala"]
		self.mergiLa(self.initiala)
		if self.copie is not None:
			self.anunta(_("Copia din %s") % C.data_text(self.copie.get("data")))
		else:
			self.anunta(_("Teletextul canalului de acum"))

	def salveazaAcum(self):
		u = C.urmaritor()
		ref, nume = (u._ref_acum() if u is not None else (None, ""))
		rez = C.salveaza(ref, nume) if ref and C.ref_salvabila(ref) else None
		if rez is None:
			self.anunta(_("Copia nu s-a putut salva."))
		else:
			self.anunta(_("Copia s-a salvat: %d de pagini") % rez["pagini"])

	def reimprospateaza(self):
		u = C.urmaritor()
		if u is None or self.copie is None:
			return
		ref = self.copie["ref"]
		if u.reimprospateaza(ref, self.reimprospatat):
			self.anunta(_("Se reîmprospătează copia: zap pe canal, o trecere a teletextului, apoi înapoi."))

	def reimprospatat(self, rez):
		if rez.get("ok"):
			self.sursa(rez["ref"])
			self.anunta(_("Copia e la zi"))
		elif rez.get("motiv") == C.MOTIV_INREGISTRARE:
			self.anunta(_("Acum se înregistrează, deci canalul nu se schimbă. Încearcă după înregistrare."))
		else:
			# what happened and how many pages were collected (C.text_rezultat), otherwise general text
			self.anunta(C.text_rezultat(rez, _) or _("Copia nu s-a putut reîmprospăta."), MESAJ_LUNG_MS)

	def iesire(self):
		if self.tastare.in_curs:
			self.tastare.sterge()
			self.aratPagina()
			return
		self.close()


def lista_copii():
	"""Copies for a selection list: [(text, ref)]."""
	return [("%s  %s  (%d)" % (c.get("nume") or c["ref"], C.data_text(c.get("data")), c.get("pagini", 0)), c["ref"])
		for c in C.copii()]


def deschide(session):
	"""TEXT on bar: opens the viewer. On a channel without teletext, saved copies (if any) or a short message.
	False = kernel does not have teletext (an old image): bar says its previous message."""
	if not T.disponibil():
		return False
	if T.are_teletext():
		session.open(HdsTeletext)
		return True
	lista = lista_copii()
	if lista:
		from Screens.ChoiceBox import ChoiceBox

		def ales(rez):
			if rez:
				session.open(HdsTeletext, copie=rez[1])

		session.openWithCallback(ales, ChoiceBox, title=_("Canalul acesta nu are teletext. Alege o copie salvată:"),
			list=lista)
		return True
	from Screens.MessageBox import MessageBox
	session.open(MessageBox, _("Canalul acesta nu are teletext."), MessageBox.TYPE_INFO, timeout=4)
	return True
