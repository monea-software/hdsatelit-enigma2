# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistenta.py: "Remote Assistance" screens on the receiver, for anyone: Menu > Settings > Remote Assistance
# (data/menu.xml). Logic is in Components/HdsAsistenta.py; same states, same texts, and same log in the
# web interface (/assistance).
#
# One click, no extra steps:
# - HdsAsistentaAlege: home page. "How long" row (Left/Right: the five durations from A.DURATE_MIN, 2 hours chosen at
#   opening or duration chosen on web page), short row (A.TEXT_SCURT) and Green "Start"; INFO opens HdsAsistentaTermeni,
#   scrolling window with full text, A.textTermeni, where Green "Start" also starts it. OK does what Start does (row
#   170, olo, forum 1013), so a single step. Start immediately launches full assistance (level B), without any questions,
#   with the duration from the row and "Nothing specific" need.
# - HdsAsistenta: menu entry. While assistance is off it opens the home page immediately (at first execution,
#   onFirstExecBegin: a modal screen opens only when the one underneath is running); exiting the page without Start closes
#   the entry. While it is on it shows only until when it is on (A.textPana) and, underneath, the log (every team request,
#   as terms promise), with Red "Stop" (a short question, "No" chosen, Sign.intreabaOprirea: after Start Red stays in place
#   of "Back" from the home page; RCF 15.11.2026) and Green "Change duration" (list of the five durations, Sign.alegeDurata:
#   OK changes it on the spot, calculated from now, without stopping it). Session code is not shown anywhere: it remains
#   internal, between receiver, server and team. Opened at a request from the web page (a browser without code, see
#   Screens/HdsAsistentaSemn.cerereWeb), it opens the same home page, with the duration chosen there. While assistance screens
#   are open, the top sign bar (Screens/HdsAsistentaSemn.py) is hidden: the screen itself shows the status and until when
#   it is on. While it is on, under
#   the header there are two fixed rows (they don't scroll with the log): status row (what the team is doing, like on the
#   top bar; connected and idle: TEXT_ECHIPA_VINE) and EXIT row (TEXT_FOLOSESTI: the user can use the receiver,
#   assistance remains on, from where they return here); in the legend, next to Red "Stop", "EXIT: to TV". EXIT closes the
#   screen with True while assistance is running: Menu.menuClosed then also closes the menus underneath, so the user reaches
#   the channel image directly. The log scrolls itself to the last row when a new one comes, while the user is at the end
#   of it; if they went up with Up to read, they stay there until they go back down to the end.
#   When the team has sent conclusions (op "conclusions"), Yellow "Latest conclusions" opens them again. As long as the
#   settings copy made when the team entered exists (A.stareCopie, and after stopping), its day and time are on the
#   first row of the text and Blue "Restore previous" puts it back: a question (No chosen), then interface restart
#   (Screens/HdsAsistentaSemn.puneInapoi: the question is not here, where Start starts without any question); the session does
#   not stop. Then the help at the bottom right remains empty (it would cover the Blue legend).
# - HdsAsistentaConcluzii: "What I found and what I did" window (team conclusions and thanks), modal, until OK; opened by
#   Screens/HdsAsistentaSemn.Controller when conclusions arrive and once at the end of the session. Blue "Restore
# previous state" is also on the home page (HdsAsistentaAlege), with the date and time of the backup below the text:
# after shutdown, the menu entry opens the home page directly.
#
# Skin: screens are in skin HDSatelit (HDSatelit/skin.xml, frame HdsCadru1776); the skin here is a fallback for another
# chosen skin with the same geometry (CORP_*); in skin.xml the forms are called HdsAjutorDistanta (and the terms
# and conclusions window) and HdsAjutorDistantaAlege (skinName). HdsAsistenta keys are StaticText (the dash and text hide when the
# text is empty): in skin.xml their legend is shown by the frame, in the fallback skin LEGENDA_ASISTENTA.

import re

from enigma import eTimer

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Button import Button
from Components.ConfigList import ConfigListScreen
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.config import ConfigYesNo, getConfigListEntry
from Components import HdsAsistenta as A
from Screens import HdsAsistentaSemn as Semn



def N_(text):
	"""Marker for xgettext (--keyword=N_): text is translated at use."""
	return text


# under "How long" row: Left/Right chooses duration; OK starts (like Green), INFO opens terms (on the receiver there
# is no link to click like in web)
TEXT_ALEGE_DURATA = N_("Stânga/Dreapta: alegi cât timp e pornită.")
TEXT_OK_TERMENI = N_("OK sau VERDE: pornește asistența. INFO: termenii și condițiile.")
# Green on the started assistance screen: list of the five durations (Sign.alegeDurata)
TEXT_SCHIMBA_DURATA = N_("Schimbă durata")
# while the request is waiting for the team: the user can exit the screen and watch further (top bar and connection
# announcement tell them what is happening)
TEXT_ASTEPTARE = N_("Te anunțăm când intrăm. Poți folosi receptorul între timp.")
# the request remains valid as long as the user chose; if the team doesn't enter immediately, the user doesn't stop it too early
TEXT_NU_OPRI = N_("Dacă nu intrăm imediat, las-o pornită măcar 30 de minute: poate ajutăm pe altcineva chiar acum.")
# fixed row under header, while assistance is running, in any state: the user learns they can use the receiver without stopping
# it and how to return here; %s = menu path (A.drumMeniu, name as in receiver language)
TEXT_FOLOSESTI = N_("Apasă EXIT și folosești receptorul ca de obicei; asistența rămâne pornită. Revii aici din %s.")
# EXIT legend, next to Red "Stop", while assistance is running
TEXT_TASTA_IESIRE = N_("EXIT: Înapoi")
# status row while connected and team is not working now: A.TEXT_CONECTAT without the EXIT part, which the fixed
# row TEXT_FOLOSESTI says right underneath (same short phrase as on the web page)
TEXT_ECHIPA_VINE = N_("Echipa se uită imediat ce poate.")

# HDSatelit skin colors (roles from skin.xml), written as values for the backup skin
CULORI_SKIN = {
	"hdsPanelDialog": "#10162A",
	"hdsCell": "#282D3F",
	"hdsDivider": "#3A4255",
	"hdsText": "#F2F4F8",
	"white": "#FFFFFF",
	"hdsText2": "#C9D2E3",
	"hdsLabel": "#AEB9CC",
	"hdsBrand": "#374EA1",
	"hdsAmber": "#F5B83D",
	"key_red": "#E5484D",
	"key_green": "#46B06A",
	"key_blue": "#3D7BE0",
}

# screen body, same in skin.xml (in HdsCadru1776 frame) and in backup skin: status up, the two fixed rows (only
# on assistance screen, conditional: the form is also for terms and conclusions; when they don't fit, they
# scroll up and back), text (log or terms) and help at bottom right
CORP_ASISTENTA = """
		<widget source="antet" render="Label" position="32,104" size="1712,56" font="HdsBold;32" foregroundColor="hdsAmber" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="2" />
		<widget source="rand_stare" render="RunningText" options="movetype=swimming,direction=top,wrap=1,startdelay=3000,steptime=60" conditional="rand_stare" position="32,164" size="1712,40" font="HdsBold;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" zPosition="2" />
		<widget source="rand_iesire" render="RunningText" options="movetype=swimming,direction=top,wrap=1,startdelay=3000,steptime=60" conditional="rand_iesire" position="32,208" size="1712,72" font="HdsRegular;26" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" valign="top" zPosition="2" />
		<widget name="text" position="32,288" size="1712,624" font="HdsRegular;26" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" zPosition="2" />
		<widget source="ajutor" render="Label" position="904,936" size="840,48" font="HdsCond;26" foregroundColor="hdsLabel" backgroundColor="hdsPanelDialog" transparent="1" halign="right" valign="center" noWrap="1" zPosition="1" />"""

# legend of the two keys (hides when key has no text), only in backup skin: in skin.xml the HdsCadru1776 frame shows
# it (and for StaticText keys), and a second legend would come out over it in the Pro theme
LEGENDA_ASISTENTA = """
		<widget source="key_red" render="FixedLabel" conditional="key_red" objectTypes="key_red,StaticText" position="32,944" size="6,32" backgroundColor="key_red" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_red" render="Label" conditional="key_red" objectTypes="key_red,StaticText" position="48,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="key_green" render="FixedLabel" conditional="key_green" objectTypes="key_green,StaticText" position="460,944" size="6,32" backgroundColor="key_green" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_green" render="Label" conditional="key_green" objectTypes="key_green,StaticText" position="476,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

# fourth key (Yellow "Latest conclusions"), only on assistance screen, in backup skin; help at bottom right is
# aligned to the right, so it fits next to it
LEGENDA_GALBEN = """
		<widget source="key_yellow" render="FixedLabel" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="888,944" size="6,32" backgroundColor="hdsAmber" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_yellow" render="Label" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="904,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

# fourth key (Blue "Restore previous") on assistance screen, in backup skin (home page has it in LEGENDA_ALEGE);
# while it is visible, the help at bottom right remains empty
LEGENDA_ALBASTRU = """
		<widget source="key_blue" render="FixedLabel" conditional="key_blue" objectTypes="key_blue,StaticText" position="1316,944" size="6,32" backgroundColor="key_blue" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_blue" render="Label" conditional="key_blue" objectTypes="key_blue,StaticText" position="1332,936" size="404,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

# EXIT next to Red "Stop", in the rest of the red slot (all four colors can be full at once; "Stop" has at most 142 px in
# HdsCond 28 and 163 px in Regular 28, in all languages): gray dash and text, hidden when text is empty; same block in
# the form from skin.xml (there the frame doesn't have it, it's not a color key). When it doesn't fit, it scrolls.
LEGENDA_IESIRE = """
		<widget source="tasta_iesire" render="FixedLabel" conditional="tasta_iesire" position="226,944" size="6,32" backgroundColor="hdsLabel" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="tasta_iesire" render="RunningText" options="movetype=swimming,startdelay=2000,steptime=40" conditional="tasta_iesire" position="242,936" size="210,48" font="HdsCond;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" zPosition="1" />"""

CORP_ALEGE = """
		<widget name="config" position="32,104" size="1712,60" itemHeight="60" font="HdsRegular;30" secondfont="HdsBold;28" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" scrollbarMode="showOnDemand" zPosition="2" />
		<eLabel position="32,180" size="1712,1" backgroundColor="hdsDivider" zPosition="1" />
		<widget source="text" render="Label" position="32,196" size="1712,420" font="HdsRegular;28" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" valign="top" zPosition="2" />"""


def _rezerva(nume, titlu, corp, legenda=""):
	"""Backup skin (skin other than HDSatelit): same body, colors as values, Regular/Bold fonts."""
	corp = re.sub(r'font="Hds(Bold|Regular|Cond);', lambda m: 'font="%s;' % ("Bold" if m.group(1) == "Bold" else
		"Regular"), corp)
	# only color values (source="key_red" remains the source name)
	corp = re.sub(r'((?:background|foreground)Color(?:Selected)?)="([A-Za-z_0-9]+)"', lambda m: '%s="%s"' % (
		m.group(1), CULORI_SKIN.get(m.group(2), m.group(2))), corp)
	return """
	<screen name="%s" resolution="1920,1080" position="center,center" size="1776,1000" backgroundColor="#10162A" title="%s">
		<eLabel position="32,88" size="1712,1" backgroundColor="#3A4255" zPosition="1" />
		<eLabel position="32,924" size="1712,1" backgroundColor="#3A4255" zPosition="1" />%s%s
	</screen>""" % (nume, titlu, corp, legenda)


LEGENDA_ALEGE = """
		<eLabel position="32,944" size="6,32" backgroundColor="#E5484D" zPosition="1" />
		<widget name="key_red" position="48,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<eLabel position="460,944" size="6,32" backgroundColor="#46B06A" zPosition="1" />
		<widget name="key_green" position="476,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="key_yellow" render="FixedLabel" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="888,944" size="6,32" backgroundColor="#F5B83D" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_yellow" render="Label" conditional="key_yellow" objectTypes="key_yellow,StaticText" position="904,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget source="key_blue" render="FixedLabel" conditional="key_blue" objectTypes="key_blue,StaticText" position="1316,944" size="6,32" backgroundColor="#3D7BE0" zPosition="1">
			<convert type="ConditionalShowHide" />
		</widget>
		<widget source="key_blue" render="Label" conditional="key_blue" objectTypes="key_blue,StaticText" position="1332,936" size="404,48" font="Regular;28" foregroundColor="#F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="1" />"""


def _nimic(*_a):
	pass


def _activa(s):
	return s.get("stare") in (A.VERIFICARE, A.INREGISTRARE, A.ASTEAPTA, A.CONECTAT, A.SE_OPRESTE)


def _drumMeniu():
	"""Path to assistance screen, in receiver language (A.drumMeniu: name as in menu)."""
	try:
		return A.drumMeniu()
	except Exception:
		return " > ".join(_(p) for p in ("Menu", "Settings", "Asistență de la distanță"))


class HdsAsistenta(Screen):
	skin = _rezerva("HdsAsistenta", "Asistență de la distanță", CORP_ASISTENTA + LEGENDA_ASISTENTA + LEGENDA_GALBEN +
		LEGENDA_ALBASTRU + LEGENDA_IESIRE)

	def __init__(self, session, din_web=None, nevoie="", detalii=""):
		Screen.__init__(self, session)
		# form name in HDSatelit skin (skin.xml cannot have the class name: skin word verification)
		self.skinName = "HdsAjutorDistanta"
		self.setTitle(_("Asistență de la distanță"))
		# din_web: opened at a request from the web page (any value other than None): duration chosen there (minutes) comes on
		# the "How long" row of the home page (other value: 2 hours); the need that came from there no longer matters
		self.din_web = din_web is not None
		try:
			self.durata_web = int(din_web) if din_web is not None and int(din_web) in A.DURATE_MIN else None
		except (TypeError, ValueError):
			self.durata_web = None
		self["antet"] = StaticText("")
		# session code is not shown to the user; "code" remains empty, for an older theme that still has its row
		self["cod"] = StaticText("")
		# the two fixed rows under the header (status row and EXIT row) and EXIT legend, while assistance is running
		self["rand_stare"] = StaticText("")
		self["rand_iesire"] = StaticText("")
		self["tasta_iesire"] = StaticText("")
		self["text"] = ScrollLabel("")
		self["ajutor"] = StaticText("")
		self["key_red"] = StaticText("")
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		actiuni = {
			"cancel": self._iesire,
			"ok": self._internet,
			"red": self._rosu,
			"green": self._verde,
			"yellow": self._galben,
			"blue": self._albastru,
		}
		# log follows the last row while the user is at the end of it (at opening: yes); Up stops it, Down to the end
		# restarts it
		self._laCapat = True
		# all linked direction map actions (no "unknown action" in log); Up/Down scrolls text
		for d, f in (("up", self._sus), ("down", self._jos), ("left", _nimic), ("right", _nimic)):
			actiuni[d] = f
			actiuni[d + "Repeated"] = f
			actiuni[d + "Up"] = _nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -2)
		self._text = None
		self.ceas = eTimer()
		self.ceas.callback.append(self.reface)
		self.onClose.append(self.ceas.stop)
		self.onClose.append(lambda: A.scoateObservator(self.reface))
		A.adaugaObservator(self.reface)
		self.onLayoutFinish.append(self._porneste)
		# home page opens at first execution (not at onLayoutFinish: then the screen is not yet running and
		# enigma2 refuses to open a modal screen over it)
		self.onFirstExecBegin.append(self._laIntrare)

	def _porneste(self):
		self.ceas.start(1000, False)
		# layout (applySkin) put the text again, from the top: rebuild puts it again and goes down to the last row
		self._text = None
		self.reface()

	def _laIntrare(self):
		s = A.stare()
		# After "Finished", OK must not accidentally start a new session. Green
		# continues to open the Start page, same for an explicit request from web.
		if s.get("disponibil") and not _activa(s) and (self.din_web or not s.get("incheiere")):
			self._deschidePagina(inchide_la_iesire=True)

	def _deschidePagina(self, inchide_la_iesire=False):
		kw = {"de_la": "web" if self.din_web else "televizor"}
		if self.din_web and self.durata_web is not None:
			kw["minute"] = self.durata_web
		self.session.openWithCallback(lambda pornita=None: self._dupaPagina(pornita, inchide_la_iesire),
			HdsAsistentaAlege, **kw)

	def _dupaPagina(self, pornita, inchide_la_iesire):
		self.din_web = False
		if pornita:
			# after Start the screen remains open: it shows until when it is on
			self.reface()
		elif inchide_la_iesire and not _activa(A.stare()):
			# exiting the home page without Start: the user didn't want assistance, an empty screen doesn't remain
			self.close()

	def _puneText(self, text):
		# ScrollLabel returns to the top at every setText: text is put only when it changes, then last row down (user was at the end)
		# or the place where the user was reading
		if text == self._text:
			return
		g = self._geometrie()
		vechi = g[0] if g else 0
		self._text = text
		self["text"].setText(text)
		g = self._geometrie()
		if g is None:
			return
		self["text"].setPos(g[1] if self._laCapat else min(vechi, g[1]))

	def _geometrie(self):
		"""(position, end, page) of scrolling text in points; end = position with last row down in the box, on full
		row (goBottom from ScrollLabel goes on full pages and can leave one single row at the top on an empty
		page). None when text fits in a page or box is not yet laid out."""
		t = self["text"]
		eticheta = getattr(t, "long_text", None)
		pagina = getattr(t, "pageHeight", 0) or 0
		total = getattr(t, "total", None)
		if eticheta is None or pagina <= 0 or total is None or not hasattr(t, "setPos"):
			return None
		rand = getattr(t, "lineHeight", 0) or 30
		capat = max(0, eticheta.calculateSize().height() - pagina)
		capat = min(-(-capat // rand) * rand, max(0, total - pagina))
		return t.getPos(), capat, pagina

	def _laCapatAcum(self):
		g = self._geometrie()
		return g is None or g[0] >= g[1]

	def _sus(self):
		g = self._geometrie()
		if g is None:
			self["text"].pageUp()
		else:
			self["text"].setPos(max(0, g[0] - g[2]))
		self._laCapat = self._laCapatAcum()

	def _jos(self):
		g = self._geometrie()
		if g is None:
			self["text"].pageDown()
		else:
			self["text"].setPos(min(g[1], g[0] + g[2]))
		self._laCapat = self._laCapatAcum()

	def _randuriFixe(self, s):
		"""After "Finished" only the EXIT legend remains, without the active session message."""
		if not s.get("disponibil") or not _activa(s):
			for nume in ("rand_stare", "rand_iesire"):
				self[nume].setText("")
			self["tasta_iesire"].setText(_(TEXT_TASTA_IESIRE) if s.get("disponibil") and s.get("incheiere") else "")
			return
		# A.textConectat: what the team is doing ("working now" / "finished...") or, connected and idle, TEXT_CONECTAT, here
		# shortened to TEXT_ECHIPA_VINE (EXIT says it in the row underneath); in waiting empty (its texts are in the log)
		rand = s.get("rand_conectat") or ""
		if rand and not s.get("activitate"):
			rand = _(TEXT_ECHIPA_VINE)
		self["rand_stare"].setText(rand)
		try:
			iesire = _(TEXT_FOLOSESTI) % _drumMeniu()
		except (TypeError, ValueError):
			# a translation without %s (or with two) doesn't break the screen: Romanian phrase
			iesire = TEXT_FOLOSESTI % _drumMeniu()
		self["rand_iesire"].setText(iesire)
		self["tasta_iesire"].setText(_(TEXT_TASTA_IESIRE))

	def reface(self):
		s = A.stare()
		self["cod"].setText("")
		# Yellow: team's latest conclusions, when they exist (and after stopping)
		self["key_yellow"].setText(_(A.TEXT_ULTIMELE_CONCLUZII) if s.get("are_concluzii") else "")
		# Blue: "Restore previous", while the copy made when the team entered exists (and after stopping); its day and time on
		# the first row of the text
		copie = s.get("copie")
		self["key_blue"].setText(_(A.TEXT_PUNE_INAPOI) if copie else "")
		sus = "\n\n".join(t for t in (copie["text"] if copie else "", s.get("text_actualizari"), s.get("diagnostic_retea")) if t)
		self._randuriFixe(s)
		if not s.get("disponibil"):
			self["antet"].setText(_("Funcția nu e disponibilă pe această imagine."))
			self._puneText(sus)
			self["ajutor"].setText("")
			self["key_green"].setText("")
			self["key_red"].setText(_("Înapoi"))
			return
		jurnal = "\n".join(s.get("jurnal") or [])
		if not _activa(s):
			eroare = s.get("eroare_pornire")
			if eroare:
				self["antet"].setText(_("Asistență de la distanță"))
				self._puneText("\n\n".join(t for t in (eroare, sus) if t))
				self["ajutor"].setText("")
				self["key_green"].setText(_(A.TEXT_SETARI_INTERNET))
				self["key_red"].setText(_("Înapoi"))
				return
			# stopped (it stopped itself while the screen was open, or under the home page): Green opens the page
			self["antet"].setText(s.get("incheiere") or _("Oprită. O pornești tu, dacă vrei să ne ajuți."))
			self._puneText("\n\n".join(t for t in (sus, jurnal) if t))
			self["ajutor"].setText("")
			self["key_green"].setText(_("Start"))
			self["key_red"].setText(_("Înapoi"))
			return
		# started: only until when ("Started until DD.MM, HH:MM." / "Started, without end; ..."), log underneath
		self["antet"].setText(s.get("pana_text") or "")
		if s.get("stare") == A.ASTEAPTA:
			jurnal = _(TEXT_ASTEPTARE) + "\n" + _(TEXT_NU_OPRI) + "\n\n" + jurnal
		# what the team is doing (A.textConectat) and that EXIT leaves it on stay in the fixed rows under the header (_fixedRows):
		# with the log scrolled to the last row, a row put here would go off screen; in text remain the copy day and the log
		self._puneText("\n\n".join(t for t in (sus, jurnal) if t))
		# with Blue legend, help (aligned to the right, over its place) remains empty
		self["ajutor"].setText("" if copie else _("Sus/Jos: tot textul"))
		# while assistance is running, Green changes duration (the five, calculated from now), only while it doesn't stop
		self["key_green"].setText(_(TEXT_SCHIMBA_DURATA) if s.get("stare") != A.SE_OPRESTE else "")
		self["key_red"].setText(_("Oprește"))

	def _verde(self):
		s = A.stare()
		if s.get("eroare_pornire"):
			self._internet()
			return
		if _activa(s):
			if s.get("stare") != A.SE_OPRESTE:
				Semn.alegeDurata(self.session, lambda reusit=False: self.reface())
			return
		if s.get("disponibil"):
			self._deschidePagina()

	def _internet(self):
		if A.stare().get("eroare_pornire"):
			# list of boards as from menu: NetworkOverview with a theme that has only it (Screens/HdsReteaStandard.py)
			from Screens.HdsReteaStandard import HdsListaPlaci
			self.session.openWithCallback(self._dupaInternet, HdsListaPlaci)

	def _dupaInternet(self, *_args):
		if not _activa(A.stare()):
			self._deschidePagina()

	def _rosu(self):
		if not _activa(A.stare()):
			self.close()
			return
		# After Red Start "Stop" stays in place of "Back" on the home page: a short question, with "No" selected (RCF,
		# 15-16.11.2026: three sessions stopped by mistake); "No" (and EXIT) leaves the support running and the screen open
		Semn.intreabaOprirea(self.session, self._dupaIntrebareaOpririi)

	def _iesire(self, la_tv=False):
		# Local EXIT goes back one level. A support EXIT returns to TV.
		if _activa(A.stare()):
			import sys
			control = sys.modules.get("Components.HdsAsistentaControl")
			Semn.anuntaIesirea(self.session)
			self.close(la_tv or (control is not None and control.tastaDeLaEchipa()))
			return
		self.close()

	def iesireDeLaDistanta(self):
		"""Finish a remote EXIT that the key map did not handle."""
		self._iesire(la_tv=True)

	def ascundeDeLaDistanta(self):
		"""The team hides the screen (op keys: "hide-support" or any key while the screen is up): the session remains running
		and the user sees the small sign; closing is only for this window, the menus underneath remain open (AST0712A)."""
		self.close()

	def _dupaIntrebareaOpririi(self, da):
		if not da:
			return
		# AST8: a single optional question, "Why stop?" (EXIT skips it); stopping happens anyway, after it, so the reason
		# leaves with the closing (Sign.intreabaMotivul)
		Semn.intreabaMotivul(self.session, self._opresteCuMotiv)

	def _opresteCuMotiv(self, cod=""):
		if _activa(A.stare()):
			# The reason states the location ("stopped:" row in the interface log, A.Session._writeStop) and, when the user chose
			# it, why ("by user (screen): finished"); the user still sees "by user"
			A.opreste(Semn.motivOprire(cod))
		self.close()

	def _galben(self):
		c = A.ultimeleConcluzii()
		if c:
			self.session.open(HdsAsistentaConcluzii, c)

	def _albastru(self):
		Semn.puneInapoi(self.session)


class HdsAsistentaConcluzii(Screen):
	"""Team conclusions at the end of support: "What we found and what we did", scrolling text (Up/Down), at the end
	the thanks. Stays until OK (or EXIT); no questions. input: {"text", "time", "id"} (A.ultimeleConcluzii)."""
	skin = _rezerva("HdsAsistentaConcluzii", "Asistență de la distanță", CORP_ASISTENTA + LEGENDA_ASISTENTA)
	# how many conclusion windows are open now (at the end of the session, a second one does not open if one is already open)
	deschise = 0

	def __init__(self, session, intrare=None):
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistanta"
		self.setTitle(_("Asistență de la distanță"))
		intrare = intrare or A.ultimeleConcluzii() or {}
		ora = intrare.get("ora") or 0
		self.intrare = intrare
		self["antet"] = StaticText(_(A.TEXT_CONCLUZII))
		self["cod"] = StaticText("")
		self["text"] = ScrollLabel(A.textConcluzii(intrare, sfarsit=bool(intrare.get("sfarsit"))))
		self["ajutor"] = StaticText(("%s  ·  %s" % (A.oraSfarsit(ora), _("Sus/Jos: tot textul"))) if ora else
			_("Sus/Jos: tot textul"))
		# conclusions of the currently running session: Red stops it right from here (the user no longer searches for the path through the menu)
		self["key_red"] = StaticText(_("Oprește") if A.concluziiDeAcum(intrare) and not intrare.get("sfarsit") else "")
		self["key_green"] = StaticText(_("OK"))
		actiuni = {
			"ok": self.close,
			"cancel": self.close,
			"red": self._rosu,
			"green": self.close,
			"yellow": _nimic,
			"blue": _nimic,
		}
		for d, f in (("up", self["text"].pageUp), ("down", self["text"].pageDown), ("left", _nimic), ("right", _nimic)):
			actiuni[d] = f
			actiuni[d + "Repeated"] = f
			actiuni[d + "Up"] = _nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -2)
		HdsAsistentaConcluzii.deschise += 1
		self.onClose.append(self._inchisa)

	def inchideLaPornire(self):
		# Screen.close defers a covered dialog until it regains focus. Stop blocking
		# the new question now, without decrementing the counter again on close.
		if self._inchisa in self.onClose:
			self.onClose.remove(self._inchisa)
			self._inchisa()
			self.close()

	def _inchisa(self):
		HdsAsistentaConcluzii.deschise = max(0, HdsAsistentaConcluzii.deschise - 1)

	def _rosu(self):
		"""Only for the current session's conclusions: the same question as on the support screen ("Stop support?", "No" selected,
		Sign.intreabaOprirea); only Red + "Yes" stop the support (previously Red stopped it on the spot)."""
		if self["key_red"].getText() and A.concluziiDeAcum(self.intrare):
			Semn.intreabaOprirea(self.session, self._dupaIntrebareaOpririi)

	def _dupaIntrebareaOpririi(self, da):
		if not da:
			return
		if A.concluziiDeAcum(self.intrare):
			A.opreste("de om (concluzii)")
		self.close()


class HdsAsistentaTermeni(Screen):
	"""Scrolling window with the full terms and conditions (A.textTermeni), opened with INFO from the home page. Green
	"Start" closes it with close(True): the home page then starts the support (still only with the agreement row checked)."""
	skin = _rezerva("HdsAsistentaTermeni", "Termenii și condițiile", CORP_ASISTENTA + LEGENDA_ASISTENTA)

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistanta"
		self.setTitle(_("Asistență de la distanță"))
		self["antet"] = StaticText(_(A.TEXT_TERMENI))
		self["cod"] = StaticText("")
		self["text"] = ScrollLabel(A.textTermeni())
		self["ajutor"] = StaticText(_("Sus/Jos: tot textul"))
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText(_("Start"))
		actiuni = {
			"ok": self.close,
			"cancel": self.close,
			"red": self.close,
			"green": self._start,
			"yellow": _nimic,
			"blue": _nimic,
		}
		for d, f in (("up", self["text"].pageUp), ("down", self["text"].pageDown), ("left", _nimic), ("right", _nimic)):
			actiuni[d] = f
			actiuni[d + "Repeated"] = f
			actiuni[d + "Up"] = _nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -2)

	def _start(self):
		self.close(True)


class HdsAsistentaAlege(Screen, ConfigListScreen):
	"""Home page: "How long" row, short row and Start. minutes: duration set on the row at opening (from the web page);
	missing or other than the five: 2 hours. -> close(True) after start."""
	skin = _rezerva("HdsAsistentaAlege", "Asistență de la distanță", CORP_ALEGE, LEGENDA_ALEGE)

	def __init__(self, session, de_la="televizor", minute=None, **_vechi):
		from Components.config import ConfigSelection
		Screen.__init__(self, session)
		self.skinName = "HdsAjutorDistantaAlege"
		self.setTitle(_("Asistență de la distanță"))
		self.de_la = de_la if de_la in ("televizor", "web") else "televizor"
		# pre-checked: the user presses Start and that's it
		self.accept = ConfigYesNo(default=True)
		# "How long": only the five durations (A.alegeriDurata), Left/Right changes them (ConfigListScreen)
		implicit = minute if minute in A.DURATE_MIN else A.DURATA_IMPLICITA_MIN
		self.durata = ConfigSelection(default=str(implicit), choices=[(str(m), t) for m, t in A.alegeriDurata()])
		# At the first start after reinstall, the screen and backend may have different versions.
		self._internet_disponibil = callable(getattr(A, "asteaptaInternet", None)) and \
			callable(getattr(A, "salveazaAsteaptaInternet", None)) and hasattr(A, "TEXT_OPTIUNE_INTERNET")
		if self._internet_disponibil:
			self.asteapta_internet = ConfigYesNo(default=A.asteaptaInternet())
		else:
			self.asteapta_internet = ConfigYesNo(default=False)
		randuri = [getConfigListEntry(_("Cât timp"), self.durata)]
		if self._internet_disponibil:
			randuri.append(getConfigListEntry(_(A.TEXT_OPTIUNE_INTERNET), self.asteapta_internet))
		ConfigListScreen.__init__(self, randuri, session=session)
		self["text"] = StaticText("")
		self["key_red"] = Button(_("Înapoi"))
		self["key_green"] = Button(_("Start"))
		# Yellow: the team's latest conclusions, when they exist (after a session, the user re-reads them from here)
		self["key_yellow"] = StaticText(_(A.TEXT_ULTIMELE_CONCLUZII) if A.ultimeleConcluzii() else "")
		# Blue: "Put back as it was", as long as the copy made when the team entered exists (after stopping, from here)
		self._copie = A.stareCopie()
		self["key_blue"] = StaticText(_(A.TEXT_PUNE_INAPOI) if self._copie else "")
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "InfoActions"], {
			# OK linked here (map has OkCancelActions): OK starts like Green (a single step); INFO: terms.
			# keyOK also starts: ConfigListScreen links all OK to self.keyOK (SetupActions, priority -1)
			"ok": self.keyOK,
			"info": self._termeni,
			"cancel": self.close,
			"red": self.close,
			"green": self._start,
			"yellow": self._galben,
			"blue": self._albastru,
		}, -2)
		self._fara_bifa = False
		# RUA1312A: the VPN tip is shown only once on the page (a Start pressed again after a failed start does not repeat it)
		self._vpn_aratat = False
		self.accept.addNotifier(self._bifa, initial_call=False)
		self._puneText()

	def _puneText(self):
		dedesubt = _(TEXT_ALEGE_DURATA) + "\n" + _(TEXT_OK_TERMENI)
		# day and time of the copy for Blue, at the end
		copie = ("\n\n" + self._copie["text"]) if self._copie else ""
		self["text"].setText(_(A.TEXT_SCURT) + "\n\n" + dedesubt + copie)

	def _bifa(self, *_a):
		if self.accept.value:
			self._fara_bifa = False
		self._puneText()

	def keyOK(self):
		# OK = Start (row 170), any map takes the key (ours, -2, or ConfigListScreen's, -1)
		self._start()

	def _termeni(self):
		# terms and conditions (INFO); Green "Start" from their window starts the support from here
		self.session.openWithCallback(self._dupaTermeni, HdsAsistentaTermeni)

	def _dupaTermeni(self, porneste=None):
		if porneste is True:
			self._start()

	def _galben(self):
		c = A.ultimeleConcluzii()
		if c:
			self.session.open(HdsAsistentaConcluzii, c)

	def _albastru(self):
		Semn.puneInapoi(self.session)

	def _durataAleasa(self):
		try:
			minute = int(self.durata.value)
		except (TypeError, ValueError):
			return A.DURATA_IMPLICITA_MIN
		return minute if minute in A.DURATE_MIN else A.DURATA_IMPLICITA_MIN

	def _start(self):
		# RUA1312A: receiver in Russia (Components/HdsAsistentaRusia): first the VPN tip, a window without Yes/No, which closes
		# with OK or by itself; support starts after it, the same way. Before starting, not after: after starting, the question
		# "How can I help you?" comes immediately, and two modal windows one over the other would close in the wrong order.
		# The window callback calls _start again, which now moves on (_vpn_shown). Everything remains in _start: neighbor probes
		# (test_ass1212a_as566) copy only __init__, _start and _durationChosen from the class.
		if not getattr(self, "_vpn_aratat", True):
			try:
				from Components import HdsAsistentaRusia as Rusia
				if Rusia.inRusia():
					from Screens.MessageBox import MessageBox
					self._vpn_aratat = True
					self.session.openWithCallback(lambda *_a: self._start(), MessageBox, Rusia.textVpn(),
						MessageBox.TYPE_INFO, timeout=Rusia.FEREASTRA_S, title=_(Rusia.TEXT_TITLU))
					return
			except Exception as e:
				print("[HdsAsistenta] sfatul VPN: %r" % (e,))
		# no questions: full support, duration from the "How long" row, "Nothing specific" need
		if self._internet_disponibil and self.asteapta_internet.value != A.asteaptaInternet():
			A.salveazaAsteaptaInternet(self.asteapta_internet.value)
		reusit, mesaj = Semn.porneste(self.session, nivel=A.NIVEL_PORNIRE, durata_min=self._durataAleasa(),
			de_la=self.de_la)
		if not reusit:
			# why it didn't start, on the page (a window opened before close would leave the page underneath it)
			self["text"].setText(_(A.TEXT_SCURT) + "\n\n" + (mesaj or ""))
			return
		self.close(True)
