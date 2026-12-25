# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsActualizari: "Software update" screen (Menu > Settings > Software & Firmware), updates via packages from
# stb.hdsatelit.com. Logic and status are in Components/HdsActualizari.py, the same for web page
# /updates (HdsWebControl/actualizari_web.py); screen only shows and starts.
#
# Lines like "Copy settings" (label and value, scanner backup skin when skin doesn't have HdsActualizariScreen
# screen): installed version (0.3.2; base image only at new image warning), channel, server version, what
# is being installed (one line per package, current and new version), daily check. Below list: "What's
# new" of the update, or why new image is needed, or what didn't work. Keys:
# RED back, GREEN install (only when possible; a single command, with effect stated on status line: quick update
# searches, installs and restarts interface by itself when receiver is free), YELLOW search again, BLUE starts
# or stops daily check. Restart is on the safe path (TryQuitMainloop 3, like "Restart Interface" from
# menu); until then nothing else starts from here. From 0.7.8 (RIA) another line, "Auto restart" Yes/No
# (OK changes): Yes = before restart countdown on TV, No = previous question (Components/HdsActualizari,
# NUMARATOARE_S). From 0.7.8 (RPR8) line "Repair image" (OK starts, without questions): puts back deleted image
# files from signed feed (Components/HdsActualizari.reparaImaginea), says what it put back or that image is
# whole and restarts interface with usual countdown; pair on web page is button with same name. From 0.8.0
# (AUT1) line "Automatic updates" Yes/No (OK changes, Yes by default): new versions from feed install themselves
# in standby or at night (Components/HdsActualizari, AUTO_CEAS_S); pair on web page is button with same name.
#
# "What's new": news of all versions from the installed one to the one on server,
# grouped by version (Components/HdsActualizari.text_noutati), can have dozens of lines. Text below list
# is a ScrollLabel (same name and place, "preview", so it works with any skin that has the screen): LEFT/RIGHT
# and CH+/CH- (and |<< >>|) give text page, UP/DOWN stay on list; scroll bar appears when text doesn't fit,
# and status line says page and keys. Text font no longer shrinks to fit (potriveste_textul only on status);
# an unchanged text is not written again, so chosen page remains at each refresh.

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from textwrap import fill

from Components import HdsActualizari as A
from Components import HdsPachete as P
from Components.HdsCursorLista import pune_randurile

# label column (440 to 1920, as in scanners); value has the rest of the row
COTE = {"eticheta": 440}


def _nimic():
	pass


def _ngettext(unu, multe, n):
	"""ngettext from enigma2 translation (Components/HdsImportSurse.ngettext, forms from Plural-Forms of the language);
	without module (PC tests with substitutes), Romanian rule, because msgids are in Romanian."""
	try:
		from Components.HdsImportSurse import ngettext
	except ImportError:
		return unu if n == 1 else multe
	return ngettext(unu, multe, n)


def text_pachete(n, marime):
	"""One package, 14 MB; 2 packages, 14 MB; 20 packages, 1 GB: plural after number, with language forms (before,
	the "To install" row and installation prompt wrote "1 packages")."""
	# ngettext name: this is how xgettext looks for it (po/Makefile.am)
	ngettext = _ngettext
	return ngettext("%d pachet, %s", "%d pachete, %s", n) % (n, marime)


TASTE = ("key_red", "key_green", "key_yellow", "key_blue")
# after a key's text and between keys, when laying out after texts (measured in 13 languages at 130%: French and
# Polish need almost the entire row)
TASTA_DUPA_TEXT = 2
TASTE_SPATIU = 12


def locuri_taste(latimi, locuri, spatiu_minim, sfarsit=None):
	"""Where colored keys sit on their row. widths = width each key needs (color bar, distance to text and
	text), locations = [(x, width)] from skin, end = end of row (default end of last location). When each fits
	in its place: None (remain as in skin). Otherwise new [(x, width)] on the same row: each key gets what it
	needs, the rest divided equally among them, at least `spatiu_minim`; when even then they don't all fit
	(HdsActualizari._arrangeKeys shrinks letters first), the remaining space is divided in proportion to needs."""
	if not locuri or len(latimi) != len(locuri) or all(w <= l for w, (_x, l) in zip(latimi, locuri)):
		return None
	inceput = locuri[0][0]
	if sfarsit is None:
		sfarsit = locuri[-1][0] + locuri[-1][1]
	n = len(locuri)
	loc = sfarsit - inceput
	total = sum(latimi)
	spatiu = (loc - total) // (n - 1) if n > 1 else 0
	if spatiu < spatiu_minim:
		spatiu = spatiu_minim if n > 1 else 0
		ramas = max(n, loc - spatiu * (n - 1))
		latimi = [max(1, w * ramas // max(1, total)) for w in latimi]
	rez, x = [], inceput
	for w in latimi:
		rez.append((x, w))
		x += w + spatiu
	return rez


class HdsAnuntActualizare(Screen):
	"""Announcement over normal viewing. OK/green installs, EXIT/red postpones."""
	def __init__(self, session, text, cheie):
		Screen.__init__(self, session)
		self.cheie = cheie
		try:
			from enigma import getDesktop
			latime = min(1100, getDesktop(0).size().width() - 100)
		except (ImportError, AttributeError):
			latime = 1000
		font = 28 if latime >= 1100 else 24
		self._nota_latime = 65 if latime >= 1100 else 60
		self._font_baza = {'titlu': font+6, 'nota': font-4, 'key_red': font, 'key_green': font}
		inaltime = 540 if latime >= 1100 else 480
		buton = (latime - 100) // 2
		self.skin = '''<screen position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="#101725">
		<widget name="titlu" position="40,28" size="%d,48" font="Regular;%d" foregroundColor="#ffffff" />
		<widget name="text" position="40,92" size="%d,%d" font="Regular;%d" foregroundColor="#ffffff" />
		<widget name="nota" position="40,%d" size="%d,64" font="Regular;%d" foregroundColor="#b7c8e0" noWrap="0" />
		<widget name="key_red" position="40,%d" size="%d,52" font="Regular;%d" backgroundColor="#982d3c" foregroundColor="#ffffff" halign="center" valign="center" />
		<widget name="key_green" position="%d,%d" size="%d,52" font="Regular;%d" backgroundColor="#1a6843" foregroundColor="#ffffff" halign="center" valign="center" />
		</screen>''' % (latime, inaltime, latime-80, font+6, latime-80, inaltime-270, font,
			inaltime-160, latime-80, font-4, inaltime-80, buton, font, latime-40-buton, inaltime-80, buton, font)
		self["titlu"] = Label(_("Actualizare importantă"))
		self["text"] = ScrollLabel(text)
		nota = (A.actualizari.rezultat.get("nota_dolby") or _("La sfârșit receptorul trebuie repornit, ca să încarce driverul nou al plăcii.")) \
			if A.actualizari.rezultat.get("repornire_receptor") else \
			_("Actualizarea se instalează și apoi interfața se repornește când receptorul este liber.")
		self["nota"] = Label(fill(nota, self._nota_latime))
		self["key_green"] = Label(_("Actualizează acum"))
		self["key_red"] = Label(_("Mai târziu"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.actualizeaza, "green": self.actualizeaza,
			"cancel": self.amana, "red": self.amana,
			"up": self["text"].pageUp, "left": self["text"].pageUp,
			"down": self["text"].pageDown, "right": self["text"].pageDown,
		}, -2)
		self.onLayoutFinish.append(self._aseaza)

	def _aseaza(self):
		# Alignment and row splitting are redone after any language change.
		for nume in ('key_red', 'key_green'):
			inst = self[nume].instance
			if inst is not None:
				inst.setHAlign(inst.alignCenter)
				inst.setVAlign(inst.alignCenter)
		inst = self['nota'].instance
		if inst is not None:
			inst.setNoWrap(0)
		from Screens.ScanerCablu import potriveste_textul
		for nume, marime in self._font_baza.items():
			potriveste_textul(self[nume], 'Regular', marime)

	def actualizeaza(self):
		if A.anunturi.raspunde('instaleaza', self.cheie):
			self.close()
		else:
			self["nota"].setText(fill(_("Actualizarea așteaptă să fie liber receptorul. Poți încerca din nou sau alege Mai târziu."), self._nota_latime))

	def amana(self):
		A.anunturi.raspunde('amanare', self.cheie)
		self.close()


class HdsActualizari(Screen):
	def __init__(self, session, repara=False):
		Screen.__init__(self, session)
		self._reparaLaPornire = repara
		from Screens.ScanerCablu import skin_rezerva, culoare_valoare, _culoare_skin, fonturi_texte, \
			potriveste_textul, TASTE_RIDICATE
		self.skinName = ["HdsActualizariScreen"]
		self.skin = skin_rezerva("HdsActualizariScreen", COTE)
		self._fonturi = fonturi_texte("HdsActualizariScreen")
		self._potriveste = potriveste_textul
		self._culoare = culoare_valoare()
		self._culoare_stinsa = _culoare_skin("hdsLabel")
		self._culoare_nota = _culoare_skin("hdsAmber")
		if self._culoare_stinsa is None:
			self._culoare_stinsa = 0x8A93A6
		if self._culoare_nota is None:
			self._culoare_nota = 0xF5B83D
		self.a = A.actualizari
		self["lista"] = List([], enableWrapAround=True)
		self["preview"] = ScrollLabel("")
		self["stare"] = Label("")
		self._stare = ""
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText(_("Caută din nou"))
		self["key_blue"] = StaticText("")
		actiuni = {
			"ok": self.ok,
			"cancel": self.close,
			"red": self.close,
			"green": self.instaleaza,
			"yellow": self.cauta,
			"blue": self.zilnic,
			"up": self.sus,
			"down": self.jos,
			"upRepeated": self.sus,
			"downRepeated": self.jos,
			"left": self.paginaSus,
			"right": self.paginaJos,
			"leftRepeated": self.paginaSus,
			"rightRepeated": self.paginaJos,
		}
		actiuni.update((nume, _nimic) for nume in TASTE_RIDICATE)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -1)
		# CH+/CH- (and |<< >>|): channel list context, like in Extensions; colored keys in it go to the same functions
		# as in ColorActions (otherwise the log would write "unknown action" for every colored key)
		self["pagini"] = ActionMap(["ChannelSelectBaseActions"], {
			"nextBouquet": self.paginaSus,
			"prevBouquet": self.paginaJos,
			"prevMarker": self.paginaSus,
			"nextMarker": self.paginaJos,
			"showAllServices": self.close,
			"showSatellites": self.instaleaza,
			"showProviders": self.cauta,
			"showFavourites": self.zilnic,
		}, -1)
		self.setTitle(_("Actualizare software"))
		self.a.ascultatori.append(self._arata)
		self.onClose.append(self._laInchidere)
		self.onFirstExecBegin.append(self._prima)
		self.onLayoutFinish.append(self._potrivesteTextele)
		self.onLayoutFinish.append(self._aseazaTastele)
		# text pages are known only after window layout (ScrollLabel.applySkin)
		self.onLayoutFinish.append(self._scrieStarea)
		self._arata()

	def _laInchidere(self):
		if self._arata in self.a.ascultatori:
			self.a.ascultatori.remove(self._arata)

	def _prima(self):
		if getattr(self, '_reparaLaPornire', False):
			self._reparaLaPornire = False
			self.repara()
			return
		# on open it searches itself; not when installation finished and is waiting for restart
		if not self.a.ocupat() and not self.a.repornire:
			self.a.cauta()

	def _potrivesteTextele(self):
		# only status row: text below the list scrolls, so its letters remain as the user chose them
		font, marime = self._fonturi["stare"]
		self._potriveste(self["stare"], font, marime)

	# ---- text below the list, in pages
	def _pagina(self):
		"""(page, pages) of the text below the list, or None when it fits entirely (ScrollLabel.pages is None then)"""
		p = self["preview"]
		total = getattr(p, "pages", None)
		if not total or total < 2:
			return None
		try:
			inaltime = p.pageHeight
			pagina = -p.long_text.position().y() // inaltime + 1 if inaltime > 0 else 1
		except Exception:
			pagina = getattr(p, "pagina", 1)
		return max(1, min(total, pagina)), total

	def _scrieStarea(self):
		text = self._stare
		# 0.7.8 (RPR8): on the "Repair image" row, what it does
		if not text and self._cheie() == "repara" and getattr(A, "TEXT_REPARA_NOTA", None):
			text = _(A.TEXT_REPARA_NOTA)
		# 0.8.0 (AUT1): on the "Automatic updates" row, what it does
		if not text and self._cheie() == "automat" and getattr(A, "TEXT_AUTOMAT_NOTA", None):
			text = _(A.TEXT_AUTOMAT_NOTA)
		if not text and self._cheie() == "anunt_important":
			text = _("Arată anunțul actualizărilor importante")
		pagina = self._pagina()
		if pagina:
			semn = _("Textul de mai sus: pagina %d din %d (Stânga/Dreapta sau CH+/CH-)") % pagina
			text = "%s\n%s" % (text, semn) if text else semn
		self["stare"].setText(text)
		self._potrivesteTextele()

	def paginaSus(self):
		self["preview"].pageUp()
		self._scrieStarea()

	def paginaJos(self):
		self["preview"].pageDown()
		self._scrieStarea()

	# ---- rows
	def _randuri(self):
		st = self.a.stare_publica()
		r = st["rezultat"]
		img = st["imagine"]
		randuri = []

		def rand(eticheta, valoare, cheie, stins=False):
			from Screens.ScanerCablu import valoare_scurta
			randuri.append((eticheta, cheie, valoare_scurta(valoare, COTE), self._culoare_stinsa if stins else self._culoare))
		# the user only sees the version (0.3.2); the base image (from USB) is a detail, shown at new image warning,
		# where it matters
		rand(_("Versiunea instalată"), st["imagine_text"] or _("necunoscută"), "imagine")
		if r.get("stare") == A.IMAGINE_NOUA and img["baza"]:
			rand(_("Imaginea de bază"), img["baza"], "baza", stins=True)
		canal = {"proba": _("Probă (numai receptoarele HD Satelit)"), "public": _("Public"),
			"proba-fara-cheie": _("Probă, fără parolă")}.get(st["canal"] or "", _("Fără sursă de actualizări"))
		rand(_("Canalul"), canal, "canal", stins=not st["canal"])
		server = r.get("server") or {}
		if r.get("stare") in (A.LA_ZI, A.DISPONIBILA, A.IMAGINE_NOUA, "instalata", "eroare-instalare"):
			# "update" (internal number) 0 = base feed without packages
			if server.get("actualizare"):
				pe_server = "%s (%s)" % (server.get("versiune") or "?", server.get("data") or "?")
			else:
				pe_server = _("nicio actualizare")
			rand(_("Pe server"), pe_server, "server")
		pachete = r.get("pachete") or []
		if pachete and r.get("stare") in (A.DISPONIBILA, A.IMAGINE_NOUA):
			rand(_("De instalat"), text_pachete(len(pachete), P.marime_text(r.get("marime")) or "?"), "total")
			for p in pachete:
				rand(p["titlu"], p["la_scurt"] if p["de_la_scurt"] == p["la_scurt"] else _("de la %s la %s") % (p["de_la_scurt"], p["la_scurt"]),
					"pachet:" + p["nume"], stins=True)
		rand(_("Verificare zilnică"), _("Pornită") if st["zilnic"] else _("Oprită"), "zilnic")
		# 0.7.8 (RIA): setting auto restart after update (OK toggles; short label, to fit in column), pair from
		# web page; with an older Components/HdsActualizari in memory (interface not restarted after
		# update) the row is missing
		singura = _repornireSingura()
		if singura is not None:
			rand(_("Repornire singură"), _("Da") if singura else _("Nu"), "repornire")
		# 0.8.0 (AUT1): Automatic updates (OK toggles), pair from web page; missing with an older module in memory
		if "automat" in st:
			rand(_("Actualizări automate"), _("Da") if st["automat"] else _("Nu"), "automat")
		if "anunt_important" in st:
			rand(_("Anunțuri importante"), _("Da") if st["anunt_important"] else _("Nu"), "anunt_important")
		# 0.7.8 (RPR8): "Repair image" (OK); with an older Components/HdsActualizari in memory the row is missing
		if getattr(A, "TITLU_REPARA", None) and hasattr(self.a, "reparaImaginea"):
			rand(_(A.TITLU_REPARA), _("Pornește"), "repara", stins=st["faza"] != "liber" or st["repornire"])
		return randuri, st

	def _arata(self):
		randuri, st = self._randuri()
		# cursor remains on its row (after key) on OK on "Daily check" and on search refreshes
		pune_randurile(self["lista"], randuri)
		r = st["rezultat"]
		# below the list: what's new, or why it doesn't install, or what failed
		jos = []
		if st["mesaj"]:
			jos.append(st["mesaj"])
		if st.get("text_conflicte_pluginuri"):
			jos.append(st["text_conflicte_pluginuri"])
		if r.get("stare") == A.IMAGINE_NOUA:
			jos.extend(_(t) for t in r.get("texte_motive") or [])
			jos.append(st["text_stare"] if r.get("punte") else _(A.TEXT_IMAGINE_NOUA))
			if r.get("lista_rupta"):         # COR2412A
				jos.append(_(A.TEXT_SETARI_PASTRATE))
		elif r.get("stare") in (A.DISPONIBILA, "instalata"):
			if r.get("nepotrivite"):
				jos.append(_("Lista pachetelor și starea de pe server nu sunt din aceeași publicare. Caută din nou."))
			if r.get("reinstalare") and r.get("stare") == A.DISPONIBILA:
				jos.append(_(A.TEXT_REINSTALARE))
			ce = A.text_noutati(r.get("server") or {})
			if ce:
				jos.append(ce)
		elif st["text_stare"] and r.get("stare") != A.LA_ZI:
			jos.append(st["text_stare"])
			if r.get("eroare"):
				jos.append(r["eroare"])
		elif r.get("stare") == A.LA_ZI:
			jos.append(st["text_stare"])
		text = "\n".join(x for x in jos if x)
		# refreshes (progress, daily check) do not take the text back to the first page
		if text != self["preview"].getText():
			self["preview"].setText(text)
		# status row: step in progress, or what follows; below, text page when it doesn't fit
		if st["faza"] != "liber":
			facut, total = st["progres"]
			text = st["pas"] or ""
			if st["faza"] == "instalez" and total:
				text = _("Pachete gata: %d din %d. %s") % (facut, total, text)
			self._stare = text
		elif st["repornire"]:
			self._stare = _("Repornește receptorul") if st.get("repornire_receptor") else \
				_("Repornește interfața ca să folosești actualizarea (VERDE).")
		elif r.get("stare") == A.DISPONIBILA and r.get("poate_instala"):
			server = r.get("server") or {}
			# a correction of the version that is already here: its number would say that the receiver does not have it
			verde = "%s: %s." % (_("VERDE"), _("Actualizează acum")) if server.get("aceeasi_versiune") else \
				_("VERDE: instalează versiunea %s.") % server.get("versiune", "")
			if r.get("repornire_receptor"):
				self._stare = verde + \
					" " + (r.get("nota_dolby") or _("La sfârșit receptorul trebuie repornit, ca să încarce driverul nou al plăcii."))
			elif getattr(A, "_dream_oaspete", lambda: False)():
				self._stare = verde + " " + _("La sfârșit receptorul trebuie repornit.")
			elif _repornireSingura() is False:
				# With automatic restart disabled, ask at the end.
				self._stare = verde
			elif server.get("aceeasi_versiune"):
				self._stare = verde + " " + _("La sfârșit interfața trebuie repornită.")
			else:
				self._stare = _("VERDE: instalează versiunea %s. Interfața repornește apoi singură, când receptorul e "
					"liber.") % server.get("versiune", "")
		else:
			self._stare = ""
		self._scrieStarea()
		if st["repornire"]:
			self["key_green"].setText(_("Repornește"))
		elif st["faza"] == "liber" and r.get("poate_instala"):
			self["key_green"].setText(_("Instalează"))
		else:
			self["key_green"].setText("")
		self["key_yellow"].setText(_("Caută din nou") if st["faza"] == "liber" and not st["repornire"] else "")
		self["key_blue"].setText(_("Oprește verificarea") if st["zilnic"] else _("Pornește verificarea"))
		self._aseazaTastele()

	def _tasta(self, nume):
		"""(label, bar) of the `nume` key from skin: label is drawn from its StaticText, bar (FixedLabel with ConditionalShowHide)
		from the converter linked to it; None when the skin doesn't have them."""
		sursa = self[nume]
		eticheta = bara = None
		for r in self.renderer:
			s = getattr(r, "source", None)
			if s is sursa:
				eticheta = r
			elif s is not None and getattr(s, "source", None) is sursa:
				bara = r
		return eticheta, bara

	def _aseazaTastele(self):
		"""Colored keys by their text length, when one doesn't fit in the skin location (locuri_taste); otherwise they
		remain as in the skin. The row goes to the frame edge. Letters remain at skin size: when even then they don't
		fit, the text that doesn't fit scrolls (lib/gui/elabel.h, eDerulare). Locations and letters from the skin are
		read once, at the first layout (letters shrunk by an older version of the screen return to skin size)."""
		if getattr(self, "instance", None) is None:
			return
		try:
			from enigma import ePoint, eSize
			taste = [self._tasta(n) for n in TASTE]
			if any(e is None or e.instance is None for e, _b in taste):
				return
			if getattr(self, "_locuriTaste", None) is None:
				locuri = []
				for e, b in taste:
					pe, me = e.instance.position(), e.instance.size()
					pb = b.instance.position() if b is not None and b.instance is not None else pe
					locuri.append((pb.x(), pe.x() + me.width() - pb.x(), pe.x() - pb.x(), pe.y(), me.height()))
				self._locuriTaste = locuri
				try:
					self._fonturiTaste = [(e.instance.getFont().family, int(e.instance.getFont().pointSize)) for e, _b in taste]
				except Exception:
					self._fonturiTaste = None
				self._tasteMicsorate = False
			locuri = self._locuriTaste
			inceput = locuri[0][0]
			sfarsit = max(locuri[-1][0] + locuri[-1][1], self.instance.size().width() - inceput)

			def masura():
				rez = []
				for i, ((e, _b), (_x, _l, pana_la_text, _y, _h)) in enumerate(zip(taste, locuri)):
					text = max(0, e.instance.calculateSize().width()) if self[TASTE[i]].getText() else 0
					rez.append(pana_la_text + text + TASTA_DUPA_TEXT)
				return rez

			def litere(procent):
				from enigma import gFont
				for (e, _b), (familie, marime) in zip(taste, self._fonturiTaste):
					e.instance.setFont(gFont(familie, max(10, marime * procent // 100)))

			if self._tasteMicsorate and self._fonturiTaste:
				litere(100)
				self._tasteMicsorate = False
			latimi = masura()
			noi = locuri_taste(latimi, [(x, l) for x, l, _p, _y, _h in locuri], TASTE_SPATIU, sfarsit)
			if noi is None:
				noi = [(x, l) for x, l, _p, _y, _h in locuri]
			for (e, b), (x, l), (_x0, _l0, pana_la_text, y, h) in zip(taste, noi, locuri):
				e.instance.move(ePoint(x + pana_la_text, y))
				e.instance.resize(eSize(max(1, l - pana_la_text), h))
				if b is not None and b.instance is not None:
					b.instance.move(ePoint(x, b.instance.position().y()))
		except Exception as e:
			print("[HdsActualizari] tastele: %r" % (e,))

	# ---- keys
	def _cheie(self):
		c = self["lista"].getCurrent()
		return c[1] if c else ""

	def sus(self):
		self["lista"].selectPrevious()
		self._scrieStarea()

	def jos(self):
		self["lista"].selectNext()
		self._scrieStarea()

	def ok(self):
		if self._cheie() == "zilnic":
			self.zilnic()
		elif self._cheie() == "repornire":
			self.repornireSingura()
		elif self._cheie() == "repara":
			self.repara()
		elif self._cheie() == "automat":
			self.automat()
		elif self._cheie() == "anunt_important":
			A.seteaza_anunt_important(not A.anunt_important_pornit())
			self._arata()

	def automat(self):
		"""0.8.0 (AUT1): Actualizari automate Da/Nu"""
		if hasattr(A, "seteaza_automat"):
			A.seteaza_automat(not A.automat_pornit())
		self._arata()

	def repara(self):
		"""0.7.8 (RPR8): "Repair image", a single step, no prompts: search with repair, reinstalling packages with deleted
		files and restarting the interface with countdown (Components/HdsActualizari.reparaImaginea)"""
		if self.a.repornire or self.a.ocupat() or getattr(self.a, "rapid", False):
			return
		try:
			from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
			sesiune = self.session
			self.a.reparaImaginea(reporneste_rapid(lambda: sesiune))
		except Exception as e:
			print("[HdsActualizari] repara imaginea: %r" % (e,))
		self._arata()

	def zilnic(self):
		A.seteaza_zilnic(not A.zilnic_pornit())
		self._arata()

	def repornireSingura(self):
		singura = _repornireSingura()
		if singura is not None:
			A.seteaza_repornire_singura(not singura)
		self._arata()

	def cauta(self):
		if self.a.repornire:
			return
		self.a.cauta()
		self._arata()

	def instaleaza(self):
		if self.a.repornire:
			return self._intreabaRepornirea()
		r = self.a.rezultat
		if self.a.ocupat() or not r.get("poate_instala"):
			return
		# R11 (analysis "as simple as possible", 09.11.2026): GREEN is a single command, with the effect stated beforehand
		# on the status row: searches again, installs and restarts the interface itself when the receiver is free (not during a
		# recording, background task or open prompt), like the quick button on the web page (actualizeazaRapid)
		try:
			from Components.HdsImagineOnline import porneste_feed
			pornit = porneste_feed(self.session)
		except Exception as e:
			print("[HdsActualizari] actualizarea rapida: %r" % (e,))
			pornit = False
		if not pornit:
			# without quick update (web page missing): old path, with its prompt
			server = r.get("server") or {}
			pachete = text_pachete(len(r.get("pachete") or []), P.marime_text(r.get("marime")) or "?")
			text = "%s? %s." % (_("Actualizează acum"), pachete) if server.get("aceeasi_versiune") else \
				_("Instalezi versiunea %s (%s)?") % (server.get("versiune", ""), pachete)
			# 0.7.7 (DRV): with board driver in plan the entire receiver is restarted
			text += "\n" + ((r.get("nota_dolby") or _("La sfârșit receptorul trebuie repornit, ca să încarce driverul nou al plăcii."))
				if r.get("repornire_receptor") else _("La sfârșit receptorul trebuie repornit.")
				if getattr(A, "_dream_oaspete", lambda: False)() else _("La sfârșit interfața trebuie repornită."))
			self.session.openWithCallback(self._confirmat, MessageBox, text, MessageBox.TYPE_YESNO, default=True)
			return
		self._arata()

	def _confirmat(self, da):
		if not da:
			return
		vazuta = (self.a.rezultat.get("server") or {}).get("actualizare")
		# listener first: end of installation must be caught even when it comes immediately
		self.a.ascultatori.append(self._dupaInstalare)
		if not self.a.instaleaza(vazuta) and self._dupaInstalare in self.a.ascultatori:
			self.a.ascultatori.remove(self._dupaInstalare)
		self._arata()

	def _dupaInstalare(self):
		if self.a.ocupat():
			return
		if self._dupaInstalare in self.a.ascultatori:
			self.a.ascultatori.remove(self._dupaInstalare)
		# 0.7.8 (RIA): after a successful installation restart is handled by Components/HdsActualizari (countdown or prompt),
		# on the quick mode path; here only when it didn't start it (older module in memory, failed installation)
		if self.a.repornire and not getattr(self.a, "rapid", False):
			self._intreabaRepornirea()

	def _intreabaRepornirea(self):
		# HDSatelit: a prompt with answers doesn't grow over the text box in the skin, and the installation
		# message and prompt didn't fit (last row cut): on success two short rows; on error first the entire
		# error (window without answers grows with text), then the prompt
		if self.a.mesaj and (self.a.rezultat or {}).get("stare") != "instalata":
			self.session.openWithCallback(lambda *a: self._intreaba(""), MessageBox, self.a.mesaj, MessageBox.TYPE_ERROR)
			return
		self._intreaba(_("Actualizarea s-a instalat.") + "\n")

	def _intreaba(self, inainte):
		# HDSatelit: with fragmented decoder memory (and no recording) the entire receiver is restarted
		intrebare = _("Repornești receptorul acum?") if _codRepornire(self.session, False) == 2 else \
			_("Repornești interfața acum?")
		self.session.openWithCallback(self._reporneste, MessageBox, inainte + intrebare,
			MessageBox.TYPE_YESNO, default=True)

	def _reporneste(self, da):
		if not da:
			return
		# safe path, same as "Restart Interface" from menu (NOT init 4/3); with fragmented decoder memory and no
		# recording, TryQuitMainloop 2 (entire receiver, like Restart from menu): Components/HdsMemorieDriver.py
		from Screens.Standby import TryQuitMainloop
		self.session.open(TryQuitMainloop, _codRepornire(self.session, True))


def _repornireSingura():
	"""0.7.8 (RIA): auto restart setting (True/False), or None with an older Components/HdsActualizari in memory
	(this file, new from disk, while interface waits for restart after update)"""
	f = getattr(A, "repornire_singura", None)
	if f is None:
		return None
	try:
		return bool(f())
	except Exception:
		return None


def _codRepornire(sesiune, jurnal):
	"""3 (interface) or 2 (entire receiver: fragmented decoder memory, no recording). log=False: only the
	prompt (without the row from the watchdog log). On any 3 error, as before."""
	try:
		from Components import HdsMemorieDriver as M
		return M.codRepornireDupaActualizare(sesiune, jurnal=None if jurnal else (lambda text: None))
	except Exception as e:
		print("[HdsActualizari] memoria decodorului: %r" % (e,))
		return 3
