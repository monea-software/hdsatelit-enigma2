# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEcranNegru.py: message in the middle of the screen while the channel remains black (the verdict
# comes from Components/HdsEcranNegru.py): channel name, title, simple phrase, encryption system labels, signal level
# and quality, action button (OK), smaller technical detail, decryption steps for the encrypted channel (only with their
# setting turned on, Components/HdsPasiDecriptare.py), and the "EXIT hides message" row.
#
# The window is non-modal (session.instantiateDialog), below bars (zPosition -2), and is seen only when:
# - setting config.usage.hds_ecran_negru is turned on;
# - channel bar (InfoBar) is the screen in front: message key map is on InfoBar, and its execBegin / execEnd say
#   when another screen opens over the bar (Session.execEnd hides the bar and stops its components);
# - second bar (full screen) is not open;
# - antenna motor panel (HdsDishMotor, "Show positioner movement" setting) does not already show rotation;
# - the user has not hidden it with EXIT for the same type of message (until another channel or another message).
#
# Keys (map to priority -1, before bar maps, active only while message is visible): OK = action, EXIT = hide message;
# both only when the first bar is hidden, otherwise they pass to the bar. Without action, OK shows the bar as usual.
#
# Radio-only TV channel (verdict NUMAI_SUNET, 0.7.5): links it to the bar's radio screen
# (Screens/HdsEcranRadio.py, numaiSunet) and screen saver (bar, Screens/ScreenSaver.py, screenSaverTimerStart); the "Radio
# only" message is visible only while the radio screen does not cover it ("Screen saver" setting).
#
# Black background (0.7.7, Components/HdsEcranNegru.py stareFond): a non-modal black window over the entire screen, below the
# message and bars (zPosition -4, below the channel picture in HdsUltimaImagine, -3), which hides the previous channel frame held
# by "Last image" when the new channel provides no frames in Components/HdsEcranNegru.PRAG_FOND seconds. It shows regardless of the
# screen in front (also visible in the small channel list window), does not depend on the message setting or EXIT; it remains until
# the next zap until new frames arrive (checked at PAS_FOND_MS while visible) and hides on radio, files, pause, PiP, standby
# or when the measurement is no longer reliable. No animation (appears and disappears instantly). One line in the interface
# log on show and hide.
#
# Layout: empty lines do not leave empty space. Positions are read from the skin based on the layout; for each new
# message, visible lines are arranged one below the other with skin distances, the window shortens and remains centered
# on the same middle. System labels and the action button are centered to their text width. Skin HDSatelit
# has the block <screen name="HdsEcranNegru">; for other skins, the fallback skin below (1920, scaled to desktop,
# "Regular" font, hardcoded colors).

import sys

from enigma import ePoint, eSize

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ProgressBar import ProgressBar
from Components import HdsEcranNegru as E
from Tools.ScaledSkin import scaledSkin

ETICHETE = 4
# rows, from top to bottom; a row is seen if it has something to show
RANDURI = (
	("canal",),
	("titlu",),
	("text",),
	tuple(n for i in range(1, ETICHETE + 1) for n in ("chenar%d" % i, "etic%d" % i)),
	("semnal_text", "semnal", "semnal_val"),
	("calitate_text", "calitate", "calitate_val"),
	("fapta", "fapta_tasta", "fapta_text"),
	("detaliu",),
	("pasi",),
	("indemn",),
)
# decryption steps (Components/HdsPasiDecriptare.py, with their setting turned on): live rows under detail, in
# a box of PASI_RANDURI font rows, same height however many rows it has now (text changes every second without
# redoing layout). A skin without "steps" box loses only this row, not the whole layout.
PASI_RANDURI = 5
OPTIONALE = ("pasi",)
CONTEXTE_TASTE = ["InfobarShowHideActions"]
# the last used channel remains kept by the kernel 3 s after shutdown; with 3,5 s the program takes a new channel, so
# a new tuning (same value as in Components/HdsMotorPozitie.py and Components/HdsLnbAplicare.py)
ELIBERARE_CANAL_MS = 3500
# texts that can break into rows: how many rows they have in skin (height from skin / rows = height of a
# row, used only when font cannot be measured)
RANDURI_TEXT = {"titlu": 2, "text": 4, "detaliu": 2}
# how many rows they can have at most. Height of a row is that of
# the font (lib/gdi/font.cpp, newLine: size->metrics.height, with text size chosen in Settings), not the height
# from skin divided by rows: HdsCond 26 has 35 px at 100% and ~46 at 130%, and the skin gives the detail 64
# px for two rows, so the second row of technical detail ("tuning failed") was cut. Window grows with texts (at
# 130%, with all rows at maximum, ~1060 px) and remains in screen.
RANDURI_MAXIME = {"titlu": 3, "text": 5, "detaliu": 3}

SKIN_REZERVA = """
<screen name="HdsEcranNegru" position="360,99" size="1200,928" backgroundColor="#00141C28" flags="wfNoBorder" zPosition="-2">
	<widget name="canal" position="40,24" size="1120,40" font="Regular;28" halign="center" valign="center" foregroundColor="#00C9D2E3" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
	<widget name="titlu" position="40,68" size="1120,112" font="Regular;44" halign="center" valign="top" foregroundColor="#00FFFFFF" backgroundColor="#00141C28" transparent="1" zPosition="1" />
	<widget name="text" position="40,188" size="1120,176" font="Regular;32" halign="center" valign="top" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" transparent="1" zPosition="1" />
	<widget name="chenar1" position="100,376" size="244,52" backgroundColor="#00F5B83D" zPosition="1" />
	<widget name="etic1" position="102,378" size="240,48" font="Regular;26" halign="center" valign="center" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" noWrap="1" zPosition="2" />
	<widget name="chenar2" position="360,376" size="244,52" backgroundColor="#00F5B83D" zPosition="1" />
	<widget name="etic2" position="362,378" size="240,48" font="Regular;26" halign="center" valign="center" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" noWrap="1" zPosition="2" />
	<widget name="chenar3" position="620,376" size="244,52" backgroundColor="#00F5B83D" zPosition="1" />
	<widget name="etic3" position="622,378" size="240,48" font="Regular;26" halign="center" valign="center" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" noWrap="1" zPosition="2" />
	<widget name="chenar4" position="880,376" size="244,52" backgroundColor="#00F5B83D" zPosition="1" />
	<widget name="etic4" position="882,378" size="240,48" font="Regular;26" halign="center" valign="center" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" noWrap="1" zPosition="2" />
	<widget name="semnal_text" position="120,444" size="240,40" font="Regular;28" halign="right" valign="center" foregroundColor="#00AEB9CC" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
	<widget name="semnal" position="380,458" size="560,12" foregroundColor="#009FB4FF" backgroundColor="#002A3350" zPosition="1" />
	<widget name="semnal_val" position="960,444" size="140,40" font="Regular;28" halign="left" valign="center" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
	<widget name="calitate_text" position="120,492" size="240,40" font="Regular;28" halign="right" valign="center" foregroundColor="#00AEB9CC" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
	<widget name="calitate" position="380,506" size="560,12" foregroundColor="#004FD18B" backgroundColor="#002A3350" zPosition="1" />
	<widget name="calitate_val" position="960,492" size="140,40" font="Regular;28" halign="left" valign="center" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
	<widget name="fapta" position="300,556" size="600,60" backgroundColor="#00374EA1" zPosition="1" />
	<widget name="fapta_tasta" position="324,566" size="72,40" font="Regular;26" halign="center" valign="center" foregroundColor="#00374EA1" backgroundColor="#00FFFFFF" noWrap="1" zPosition="2" />
	<widget name="fapta_text" position="412,556" size="480,60" font="Regular;30" halign="left" valign="center" foregroundColor="#00FFFFFF" backgroundColor="#00374EA1" transparent="1" noWrap="1" zPosition="2" />
	<widget name="detaliu" position="40,632" size="1120,64" font="Regular;26" halign="center" valign="top" foregroundColor="#00AEB9CC" backgroundColor="#00141C28" transparent="1" zPosition="1" />
	<widget name="pasi" position="100,704" size="1000,160" font="Regular;24" halign="left" valign="top" foregroundColor="#00C9D2E3" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
	<widget name="indemn" position="40,872" size="1120,32" font="Regular;24" halign="center" valign="center" foregroundColor="#00AEB9CC" backgroundColor="#00141C28" transparent="1" noWrap="1" zPosition="1" />
</screen>"""


def _cheie(v):
	"""What changes the layout: texts and labels (level and quality change on the spot)."""
	if not v:
		return None
	f = v.get("fapta") or {}
	# decryption steps: only if they exist (their rows change on the spot, in values)
	return (v.get("cod"), v.get("canal"), v.get("titlu"), v.get("text"), tuple(v.get("etichete") or ()), f.get("id"),
		f.get("text"), v.get("detaliu"), v.get("semnal") is not None, v.get("calitate") is not None, bool(v.get("pasi")))


def _procent_text(v):
	return (u"%d %%" % v) if v is not None else u"-"


def _nimic():
	"""Action without effect: key is caught (ActionMap returns 1) and does not go further."""
	return None


class HdsEcranNegru(Screen):
	"""Message window; put(v) sets a new message, values(v) changes only level and quality."""

	def __init__(self, session):
		self.skin = scaledSkin(SKIN_REZERVA, 1920)
		Screen.__init__(self, session)
		for rand in RANDURI:
			for nume in rand:
				if nume in ("semnal", "calitate"):
					self[nume] = ProgressBar()
				else:
					self[nume] = Label(u"")
		# type bar and margins, only in Pro skin; keep full height (_setRows)
		for nume in ("felBara", "ramaDr", "ramaJos"):
			self[nume] = Label(u"")
		self["semnal_text"].setText(E._t(E.T_SEMNAL))
		self["calitate_text"].setText(E._t(E.T_CALITATE))
		self["fapta_tasta"].setText(u"OK")
		self["indemn"].setText(E._t(E.T_INDEMN))
		self.geom = None
		# step rows already wrapped in the box (HdsPasiDecriptare.set), for current width and font
		self._pasiMemorie = {}
		self._pasiCheie = None
		self.onLayoutFinish.append(self._citesteGeometria)

	# ---- geometry from skin

	def _citesteGeometria(self):
		try:
			g = {}
			for rand in RANDURI:
				for nume in rand:
					inst = self[nume].instance
					if inst is None:
						if nume in OPTIONALE:
							continue
						raise ValueError(nume)
					p, s = inst.position(), inst.size()
					g[nume] = (p.x(), p.y(), s.width(), s.height())
			p, s = self.instance.position(), self.instance.size()
			self.geom = {"w": g, "fereastra": (p.x(), p.y(), s.width(), s.height())}
		except Exception as e:
			print("[HdsEcranNegru] skinul nu are toate randurile (%s): fara asezare" % e)
			self.geom = None

	def _rand_sus(self, rand):
		return min(self.geom["w"][n][1] for n in rand)

	def _rand_jos(self, rand):
		return max(self.geom["w"][n][1] + self.geom["w"][n][3] for n in rand)

	# ---- content

	def pune(self, v):
		"""New message: texts, visibility, layout."""
		self["canal"].setText(v.get("canal") or u"")
		self["titlu"].setText(v.get("titlu") or u"")
		self["text"].setText(v.get("text") or u"")
		etichete = list(v.get("etichete") or [])[:ETICHETE]
		for i in range(1, ETICHETE + 1):
			self["etic%d" % i].setText(etichete[i - 1] if i <= len(etichete) else u"")
		f = v.get("fapta")
		self["fapta_text"].setText(f["text"] if f else u"")
		self["detaliu"].setText(v.get("detaliu") or u"")
		self.valori(v)
		vazute = {
			0: bool(v.get("canal")),
			1: True,
			2: bool(v.get("text")),
			3: bool(etichete),
			4: v.get("semnal") is not None,
			5: v.get("calitate") is not None,
			6: bool(f),
			7: bool(v.get("detaliu")),
			8: bool(v.get("pasi")),
			9: True,
		}
		for i, rand in enumerate(RANDURI):
			for nume in rand:
				arata = vazute[i]
				if i == 3:
					k = int(nume[-1])
					arata = k <= len(etichete)
				if arata:
					self[nume].show()
				else:
					self[nume].hide()
		self._aseaza(vazute, len(etichete))

	def valori(self, v):
		for nume in ("semnal", "calitate"):
			val = v.get(nume)
			self[nume].setValue(val if val is not None else 0)
			self[nume + "_val"].setText(_procent_text(val))
		self["pasi"].setText(u"\n".join(self._pasiAsezati(v.get("pasi") or [])))

	def _pasiAsezati(self, pasi):
		"""Step rows in their box: a row wider than the box wraps between words, with continuation aligned by time
		(Components/HdsPasiDecriptare.set), at most PASI_RANDURI font rows. The measurement is given by the label itself,
		with its current font (and scaled text): the skin gives it noWrap, so calculateSize returns the full width
		of a row. Without a box in the skin or without measurement: rows as they are, the newest PASI_RANDURI."""
		pasi = list(pasi)
		inst = self["pasi"].instance
		if not pasi or inst is None or not hasattr(inst, "setText") or not hasattr(inst, "calculateSize"):
			return pasi[-PASI_RANDURI:]
		try:
			from Components import HdsPasiDecriptare as P
			latime = int(inst.size().width())
		except Exception:
			return pasi[-PASI_RANDURI:]
		rand_h = self._inaltimeRand("pasi", 0)
		cheie = (latime, rand_h)
		if cheie != self._pasiCheie:
			self._pasiMemorie = {}
			self._pasiCheie = cheie
		# measurement is the sum of letter advances; the last letter of a row can exceed the advance by 1-2 px (f,
		# j, condensed font), so the wrapped row leaves a few px free at the box edge
		rezerva = max(4, rand_h // 8)

		def masoara(text):
			inst.setText(text)
			return int(inst.calculateSize().width())
		return P.asezate(pasi, latime - rezerva, masoara, PASI_RANDURI, self._pasiMemorie)

	# ---- layout

	def _latime_text(self, nume, implicit):
		try:
			return self[nume].instance.calculateSize().width()
		except Exception:
			return implicit

	def _inaltime_text(self, nume, implicit):
		try:
			return self[nume].instance.calculateSize().height()
		except Exception:
			return implicit

	def _inaltimeRand(self, nume, implicit):
		"""Height of a row of label `nume` with its current font (with chosen text size), as in
		Screens/MessageBox.py; `implicit` when the font cannot be measured."""
		try:
			from enigma import fontRenderClass
			h = int(fontRenderClass.getInstance().getLineHeight(self[nume].instance.getFont()) or 0)
			if h > 0:
				return h
		except Exception:
			pass
		return implicit

	def _muta(self, nume, x, y, w=None, h=None):
		inst = self[nume].instance
		if inst is None:
			return
		inst.move(ePoint(int(x), int(y)))
		if w is not None and h is not None:
			inst.resize(eSize(int(w), int(h)))

	def _aseaza(self, vazute, n_etichete):
		if self.geom is None:
			return
		try:
			self._aseazaRanduri(vazute, n_etichete)
		except Exception as e:
			print("[HdsEcranNegru] asezare: %s" % e)

	def _aseazaRanduri(self, vazute, n_etichete):
		g = self.geom["w"]
		fx, fy, fw, fh = self.geom["fereastra"]
		sus0 = self._rand_sus(RANDURI[0])
		jos_ultim = self._rand_jos(RANDURI[-1])
		y = sus0
		jos_anterior = None
		for i, rand in enumerate(RANDURI):
			if not vazute[i] or not self._inSkin(rand):
				continue
			sus = self._rand_sus(rand)
			jos = self._rand_jos(rand)
			if jos_anterior is not None:
				# distance in the skin between this row and the row seen before it in the skin
				y += max(0, sus - self._jos_inainte(i))
			inaltime = jos - sus
			if rand[0] in RANDURI_TEXT:
				# texts that can wrap on multiple rows: as many full rows as the text has (at most
				# RANDURI_MAXIME), with the font row height. calculateSize gives the box of drawn letters (from
				# the top of the first row to the tail of the last), so rows are box / row, rounded up (like
				# MessageBox.inaltimeText); at the end a few px for the tail of the letters on the last row
				# (font ascender + descender exceed row height by 1-2 px).
				nume = rand[0]
				x0, y0, w0, h0 = g[nume]
				rand_h = max(1, self._inaltimeRand(nume, h0 // RANDURI_TEXT[nume]))
				maxim = RANDURI_MAXIME[nume]
				self._muta(nume, x0, y, w0, maxim * rand_h)
				cutie = self._inaltime_text(nume, h0)
				n = max(1, min(maxim, -(-(cutie - 2) // rand_h)))
				h = n * rand_h + max(2, rand_h // 10)
				self._muta(nume, x0, y, w0, h)
				inaltime = h
			elif rand[0] == "pasi":
				# a box of PASI_RANDURI font rows, regardless of how many rows it currently has: its text changes in
				# values() without further layout (font row, as for the texts above, with chosen text size)
				x0, y0, w0, h0 = g["pasi"]
				rand_h = max(1, self._inaltimeRand("pasi", h0 // PASI_RANDURI))
				h = PASI_RANDURI * rand_h + max(2, rand_h // 10)
				self._muta("pasi", x0, y, w0, h)
				inaltime = h
			elif i == 3:
				self._aseazaEtichete(y, n_etichete)
			elif rand[0] == "fapta":
				self._aseazaFapta(y)
			else:
				for nume in rand:
					x0, y0, w0, h0 = g[nume]
					self._muta(nume, x0, y + (y0 - sus))
			y += inaltime
			jos_anterior = y
		inaltime_noua = y + (fh - jos_ultim)
		mijloc = fy + fh // 2
		sus = mijloc - inaltime_noua // 2
		# on the same center, but in the screen (a window taller than the space below the center moves up)
		try:
			from enigma import getDesktop
			ecran = getDesktop(0).size().height()
		except Exception:
			ecran = 0
		if ecran > 0:
			sus = max(0, min(sus, ecran - inaltime_noua))
		self.instance.resize(eSize(fw, inaltime_noua))
		self.instance.move(ePoint(fx, sus))
		if "felBara" in self and self["felBara"].skinAttributes is not None:
			for nume in ("felBara", "ramaDr"):
				w = self[nume].instance
				w.resize(eSize(w.size().width(), inaltime_noua))
			self["ramaJos"].instance.move(ePoint(0, inaltime_noua - 1))

	def _jos_inainte(self, i):
		# previous row in the skin (an optional row that the skin does not have is skipped)
		j = i - 1
		while j >= 0 and not self._inSkin(RANDURI[j]):
			j -= 1
		return self._rand_jos(RANDURI[j]) if j >= 0 else self._rand_sus(RANDURI[0])

	def _inSkin(self, rand):
		return all(n in self.geom["w"] for n in rand)

	def _aseazaEtichete(self, y, n):
		g = self.geom["w"]
		cx, cy, cw, ch = g["chenar1"]
		ex, ey, ew, eh = g["etic1"]
		margine = ex - cx
		spatiu = max(8, g["chenar2"][0] - (cx + cw))
		pad = max(8, eh // 2)
		latimi = []
		for i in range(1, n + 1):
			w = self._latime_text("etic%d" % i, ew - 2 * pad) + 2 * pad
			latimi.append(max(eh * 2, w))
		fw = self.geom["fereastra"][2]
		# each box as wide as its name (with scaled text the name is wider than the skin box); when they don't all fit
		# in the window (with skin margins), the widest ones shrink to the same width, and their names scroll in the box
		loc = fw - 2 * cx - spatiu * max(0, n - 1) - 2 * margine * n
		if sum(latimi) > loc > 0:
			plafon = loc // n
			ramase = sorted(latimi)
			for k, w in enumerate(ramase):
				rest = len(ramase) - k
				if w * rest > loc - sum(ramase[:k]):
					plafon = (loc - sum(ramase[:k])) // rest
					break
			latimi = [min(w, max(ew, plafon)) for w in latimi]
		total = sum(w + 2 * margine for w in latimi) + spatiu * max(0, n - 1)
		x = max(0, (fw - total) // 2)
		for i, w in enumerate(latimi, 1):
			self._muta("chenar%d" % i, x, y, w + 2 * margine, ch)
			self._muta("etic%d" % i, x + margine, y + (ey - cy), w, eh)
			x += w + 2 * margine + spatiu

	def _aseazaFapta(self, y):
		g = self.geom["w"]
		bx, by, bw, bh = g["fapta"]
		kx, ky, kw, kh = g["fapta_tasta"]
		tx, ty, tw, th = g["fapta_text"]
		pad = kx - bx
		spatiu = tx - (kx + kw)
		fw = self.geom["fereastra"][2]
		latime_text = min(fw - 2 * pad - kw - spatiu - 40, self._latime_text("fapta_text", tw) + 8)
		latime = pad + kw + spatiu + latime_text + pad
		x = max(0, (fw - latime) // 2)
		self._muta("fapta", x, y, latime, bh)
		self._muta("fapta_tasta", x + pad, y + (ky - by), kw, kh)
		self._muta("fapta_text", x + pad + kw + spatiu, y + (ty - by), latime_text, th)


class HdsEcranNegruFereastra(HdsEcranNegru):
	"""Short playback error window when the on-screen message is disabled in settings (and in MoviePlayer): same
	layout and same skin ("HdsEcranNegru"), without button, opened via Tools.Notifications (id "ZapError", like
	the old window), closed by OK, EXIT or after `secunde`."""

	def __init__(self, session, verdict, secunde=5):
		HdsEcranNegru.__init__(self, session)
		self.skinName = "HdsEcranNegru"
		self.verdict = dict(verdict or {}, fapta=None)
		from Tools.HdsMeniuMesaj import leaga
		leaga(self)
		# like the old window (MessageBox with close_on_any_key): OK, EXIT and arrows close it. Releasing the arrow (upUp...) does
		# nothing: the window can be opened as long as an arrow is held down, and releasing it would close it immediately; caught
		# here, it no longer leaves "unknown action" in the log
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.close, "cancel": self.close,
			"up": self.close, "down": self.close, "left": self.close, "right": self.close,
			"upUp": _nimic, "downUp": _nimic, "leftUp": _nimic, "rightUp": _nimic,
			"upRepeated": _nimic, "downRepeated": _nimic, "leftRepeated": _nimic, "rightRepeated": _nimic,
		}, -1)
		self.onLayoutFinish.append(self._arata)
		self.secunde = secunde
		self.ceas = None
		if secunde > 0:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self.close)
			self.onExecBegin.append(self._porneste)

	def _arata(self):
		self.pune(self.verdict)

	def _porneste(self):
		if self.ceas is not None:
			self.ceas.start(self.secunde * 1000, True)


# ---------------------------------------------------------------- keys


# how long after showing (or after a zap under the background) frames are checked at PAS_FOND_MS; then once per second
FOND_REPEDE_S = 10.0
# how long the background remains when the frame counter cannot be read (zap on HiSilicon takes ~1-2 s)
FOND_NESTIUT_S = 3.0
SKIN_FOND = """<screen name="HdsEcranNegruFond" position="0,0" size="1920,1080" flags="wfNoBorder" zPosition="-4" backgroundColor="#00000000" />"""


class HdsEcranNegruFond(Screen):
	"""Black background on the whole screen (no rows), written for 1920 and scaled to desktop."""

	def __init__(self, session):
		self.skin = scaledSkin(SKIN_FOND, 1920)
		Screen.__init__(self, session)
		self.skinName = "HdsEcranNegruFond"


class HartaEcranNegru(ActionMap):
	"""Message key map: key without action continues without anything in the log; execBegin / execEnd (called
	by InfoBar when the screen becomes or is no longer in front) reach the link."""

	def __init__(self, leg, actions, prio):
		ActionMap.__init__(self, CONTEXTE_TASTE, actions, prio)
		self.leg = leg

	def action(self, context, action):
		fn = self.actions.get(action)
		if fn is None:
			return 0
		try:
			return fn() or 0
		except Exception as e:
			print("[HdsEcranNegru] tasta %s: %s" % (action, e))
			return 0

	def execBegin(self):
		ActionMap.execBegin(self)
		self.leg.inFata(True)

	def execEnd(self):
		ActionMap.execEnd(self)
		self.leg.inFata(False)


# ---------------------------------------------------------------- link with the bar


def _ecranRadioNumaiSunet():
	"""Radio screen is seen as background of the channel only with sound (then the message is no longer needed)."""
	try:
		from Components.HdsRadioSetari import ecran_numai_sunet
		return bool(ecran_numai_sunet())
	except Exception:
		return False


class LegaturaEcranNegru(object):
	"""Holds the window and tracker, decides when the message is seen and performs actions (from TV and web)."""

	def __init__(self, infobar):
		self.infobar = infobar
		self.session = infobar.session
		E.initConfig()
		self.ecran = self.session.instantiateDialog(HdsEcranNegru)
		self.urm = E.Urmaritor(self.session, self._verdictNou, infobar, fond=self._fond)
		# black background: window created at first show, clock that quickly checks frames while visible
		self.fond = None
		self.fond_vizibil = False
		self.fond_ceas = None
		self.fond_de_la = 0.0
		self.fond_tic_de_la = 0.0
		# since when the measurement is uncertain while the background is visible (None = certain)
		self.fond_nestiut_de_la = None
		self.verdict = None
		self.numai_sunet = False
		self.vizibil = False
		self.in_fata = False
		self.ascuns_de_om = None
		self.cheie_aratata = None
		self.harta = None
		self.bara_legata = False
		self.de_reluat = None
		# antenna position changed: program stopped, to be started after ELIBERARE_CANAL_MS (_tuneAgain)
		self.de_pornit = None
		self.ceas_pornire = None
		# reference for which stream analysis started automatically ("Automatic" setting): only once per service, even if the
		# result falls out of the analysis memory (HdsAnalizaFlux.PASTRAT_S); looks at the start of another channel
		self.analiza_auto = None
		E.pune_legatura(self)
		# setting changed (on TV or from web) is seen immediately, not only at the next verdict
		try:
			from Components.config import config
			config.usage.hds_ecran_negru.addNotifier(self._setareSchimbata, initial_call=False)
		except Exception as e:
			print("[HdsEcranNegru] setarea nu se urmareste: %s" % e)

	def _setareSchimbata(self, element=None):
		self._actualizeaza()

	def legaHarta(self, harta):
		self.harta = harta
		harta.setEnabled(False)

	def _legaBara(self):
		"""Second bar (full screen) covers the message: on showing and hiding it, it is decided again."""
		if self.bara_legata:
			return
		sb = getattr(self.infobar, "secondInfoBarScreen", None)
		if sb is None:
			return
		sb.onShow.append(self._actualizeaza)
		sb.onHide.append(self._actualizeaza)
		self.bara_legata = True

	# ---- events (InfoBarGenerics.InfoBarServiceErrorPopupSupport)

	def laStart(self):
		"""Service starts (zap, or same channel started again after standby, MoviePlayer or search)."""
		self.ascuns_de_om = None
		_opresteAnaliza()
		if self.analiza_auto is not None and self.analiza_auto != self._refRedata():
			self.analiza_auto = None
		if self.numai_sunet:
			# radio screen hid itself at evStart: the verdict of the new channel (and of the same channel started again) must
			# be given again, even if it comes out the same
			self.numai_sunet = False
			self.urm.verdict = None
			self.verdict = None
			self._actualizeaza()
		self.urm.laStart()
		if self.fond_vizibil and self.fond_ceas is not None:
			# new channel under background: its frames are checked quickly again
			self.fond_tic_de_la = E._monoton()
			self.fond_ceas.start(E.PAS_FOND_MS, False)

	def _refRedata(self):
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None else None
		except Exception:
			return None

	def primesteVerdict(self):
		"""The played service can receive the on-screen message: TV via DVB, without PiP and without pause.
		Radio, PiP, files and IP streams do not receive tuning verdicts (Components/HdsEcranNegru.analyze; IP streams
		from lists only receive the named image format), so for them the tuning error remains in the short window."""
		try:
			d = self.urm.fotografie()
		except Exception as e:
			print("[HdsEcranNegru] fotografie: %s: %s" % (type(e).__name__, e))
			return False
		if d.get("nimic") or d.get("radio") or d.get("pip") or d.get("pauza"):
			return False
		return d.get("fel") in E.FEL_DVB

	def laEveniment(self, nume):
		if nume == "evEnd":
			_opresteAnaliza()
		self.urm.laEveniment(nume)

	def inFata(self, da):
		self.in_fata = bool(da)
		self._legaBara()
		self._actualizeaza()
		if da:
			self.urm.acum()

	def actualizeazaAcum(self):
		"""Verdict calculated now (requested by web), without waiting for the clock."""
		v = self.urm.calculeaza()[0]
		if v != self.urm.verdict:
			self.urm.verdict = v
			self._verdictNou(v)

	def _verdictNou(self, v):
		if v is None or (self.ascuns_de_om is not None and v.get("cod") != self.ascuns_de_om):
			self.ascuns_de_om = None
		self.verdict = v
		self._numaiSunet(v is not None and v.get("cod") == E.NUMAI_SUNET)
		self._actualizeaza()
		# with the message disabled in settings nothing is shown on TV, so the reading from the demuxer does not start either
		if v is not None and (v.get("fapta") or {}).get("id") == E.F_ANALIZA and E.analiza_automata() and E.pornit():
			self._analizaSingura(v)

	def _numaiSunet(self, da):
		"""TV channel sends only sound (or stops sending): radio screen as background and screen saver clock."""
		if da == self.numai_sunet:
			return
		self.numai_sunet = da
		radio = getattr(self.infobar, "hdsRadio", None)
		if radio is not None:
			try:
				radio.numaiSunet(da)
			except Exception as e:
				print("[HdsEcranNegru] ecranul radio, numai sunet: %s" % e)
		ceas = getattr(self.infobar, "screenSaverTimerStart", None)
		if ceas is not None:
			try:
				ceas()
			except Exception as e:
				print("[HdsEcranNegru] protectia ecranului: %s" % e)

	def _analizaSingura(self, v):
		""""Automatic" setting: analysis starts only once per service, when the message appears (not after an error)."""
		ref = v.get("ref")
		if not ref or ref == self.analiza_auto:
			return
		try:
			from Components import HdsAnalizaFlux as A
			if A.stare(ref)["stare"] == "nimic":
				self.analiza_auto = ref
				self.pornesteAnaliza()
		except Exception as e:
			print("[HdsEcranNegru] analiza singura: %s" % e)

	# ---- black background (Components/HdsEcranNegru.Tracker.stareFond)

	def _fond(self, stare):
		"""At each tracker step: "black" shows it, None hides it, "wait" leaves it as is (new channel without frames yet:
		background from the previous channel remains until frames arrive), "unknown" leaves it at most FOND_NESTIUT_S."""
		if stare == "nestiut" and not self._inStandby():
			self._nestiut()
			return
		self.fond_nestiut_de_la = None
		if stare == "negru" and not self._inStandby():
			self._arataFond()
		elif stare is None or self._inStandby():
			self._ascundeFond("nu se mai pune")

	def _nestiut(self):
		"""Frame counter says nothing now (on HiSilicon it cannot be read even during zap, Octagon SF8008): the
		seen background remains, but only FOND_NESTIUT_S; more than that, better the old frame than
		black over an image we cannot see."""
		if not self.fond_vizibil:
			return
		acum = E._monoton()
		if self.fond_nestiut_de_la is None:
			self.fond_nestiut_de_la = acum
		elif acum - self.fond_nestiut_de_la > FOND_NESTIUT_S:
			self._ascundeFond("contorul de cadre nu spune nimic de %.0f s" % FOND_NESTIUT_S)

	def _arataFond(self):
		if self.fond_vizibil:
			return
		try:
			if self.fond is None:
				self.fond = self.session.instantiateDialog(HdsEcranNegruFond)
				try:
					self.fond.setAnimationMode(0)
				except Exception:
					pass
			self.fond.show()
		except Exception as e:
			print("[HdsEcranNegru] fondul: %s: %s" % (type(e).__name__, e))
			return
		self.fond_vizibil = True
		self.fond_de_la = self.fond_tic_de_la = E._monoton()
		print("[HdsEcranNegru] fond negru: niciun cadru nou de %.0f s de la schimbare (%s)" % (E.PRAG_FOND,
			self._refRedata() or "-"))
		if self.fond_ceas is None:
			from enigma import eTimer
			self.fond_ceas = eTimer()
			self.fond_ceas.callback.append(self._ticFond)
		self.fond_ceas.start(E.PAS_FOND_MS, False)

	def _ascundeFond(self, motiv):
		if self.fond_ceas is not None:
			self.fond_ceas.stop()
		if not self.fond_vizibil:
			return
		self.fond_vizibil = False
		self.fond_nestiut_de_la = None
		try:
			self.fond.hide()
		except Exception as e:
			print("[HdsEcranNegru] fondul: %s: %s" % (type(e).__name__, e))
		print("[HdsEcranNegru] fond negru ascuns dupa %.1f s: %s" % (E._monoton() - self.fond_de_la, motiv))

	def _ticFond(self):
		"""How long the background is visible: only frame counter (no photo), so the incoming image does not stay under black."""
		try:
			r = self.urm.cadreNoi()
		except Exception as e:
			print("[HdsEcranNegru] fondul, cadrele: %s: %s" % (type(e).__name__, e))
			r = None
		if r is True:
			self._ascundeFond("au venit cadre noi")
			return
		if r is None:
			self._nestiut()
		# a counter read, but on the spot, does not clear its "unknown" count: only a certain state of the rare step ("black",
		# "wait") clears it; otherwise a stuck counter over a good image would keep the background indefinitely
		if not self.fond_vizibil:
			return
		if self._inStandby():
			self._ascundeFond("standby")
		elif E._monoton() - self.fond_tic_de_la > FOND_REPEDE_S:
			# same channel without image for a long time: once per second is enough (next zap makes it fast again, laStart)
			self.fond_tic_de_la = float("inf")
			self.fond_ceas.start(1000, False)

	# ---- when visible

	def _inStandby(self):
		try:
			from Screens.Standby import inStandby
			return inStandby is not None
		except Exception:
			return False

	def _acoperitDeMotor(self, v):
		if v.get("cod") != E.ANTENA:
			return False
		try:
			from Components.config import config
			return bool(config.usage.showdish.value)
		except Exception:
			return False

	def _poateArata(self, v):
		if v is None or not E.pornit() or not self.in_fata or self._inStandby():
			return False
		if v.get("cod") == E.NUMAI_SUNET and _ecranRadioNumaiSunet():
			return False
		if self._variantaUrmeaza(v):
			return False
		if self.ascuns_de_om is not None and self.ascuns_de_om == v.get("cod"):
			return False
		sb = getattr(self.infobar, "secondInfoBarScreen", None)
		if sb is not None and sb.shown:
			return False
		return not self._acoperitDeMotor(v)

	def _variantaUrmeaza(self, v):
		"""while the reserve switches automatically to another channel variant (Components/HdsDvbIRezerva), the message is not shown"""
		m = sys.modules.get("Components.HdsDvbIRezerva")
		try:
			return m is not None and bool(m.variantaUrmeaza(v.get("ref"), v.get("cod")))
		except Exception as e:
			print("[HdsEcranNegru] variantele: %s" % e)
			return False

	def dinNou(self):
		"""the message is decided again with the current verdict (reserve has no more variants to try)"""
		self._actualizeaza()

	def _actualizeaza(self):
		v = self.verdict
		arata = self._poateArata(v)
		try:
			if arata:
				cheie = _cheie(v)
				if cheie != self.cheie_aratata:
					self.ecran.pune(v)
					self.cheie_aratata = cheie
				else:
					self.ecran.valori(v)
				if not self.vizibil:
					self.ecran.show()
					self.vizibil = True
			elif self.vizibil:
				self.ecran.hide()
				self.vizibil = False
		except Exception as e:
			print("[HdsEcranNegru] %s: %s" % (type(e).__name__, e))
		if self.harta is not None:
			self.harta.setEnabled(self.vizibil)
		E.pune_stare(v, self.vizibil)

	# ---- keys

	def _baraAscunsa(self):
		return not getattr(self.infobar, "shown", False)

	def ok(self):
		if not self.vizibil or not self._baraAscunsa():
			return 0
		f = (self.verdict or {}).get("fapta")
		if not f:
			return 0
		self.faFapta(f["id"])
		return 1

	def iesire(self):
		if not self.vizibil or not self._baraAscunsa():
			return 0
		self.ascunde()
		return 1

	def ascunde(self):
		if self.verdict is not None:
			self.ascuns_de_om = self.verdict.get("cod")
			if (self.verdict.get("fapta") or {}).get("id") == E.F_SCOATE:
				# FAH1612Q: the removal is proposed once; EXIT declines it for this reference
				from Components import HdsCanaleMutate
				HdsCanaleMutate.refuza(self.verdict.get("ref"))
		self._actualizeaza()

	# ---- actions

	def faptaDinWeb(self, fapta):
		"""(HTTP code, message) for the action requested from web; only the current message action, with the bar in front."""
		self.actualizeazaAcum()
		v = self.verdict
		if v is None:
			return 409, E._t("Ecranul nu mai e negru. Nu mai e nimic de făcut.")
		if fapta == E.F_ASCUNDE:
			self.ascunde()
			return 200, E._t("Mesajul a fost ascuns pe televizor.")
		f = v.get("fapta")
		if not f or f.get("id") != fapta:
			return 409, E._t("Mesajul de pe televizor s-a schimbat. Reîncarcă pagina.")
		if fapta == E.F_ANALIZA:
			# from web the analysis starts without opening its screen on TV; the result is seen on the page
			return (200, E._t(T_ANALIZA_PORNITA)) if self.pornesteAnaliza() else (200, E._t(T_ANALIZA_MERGE))
		if not self.in_fata:
			return 409, E._t("Pe televizor e deschis alt ecran. Închide-l, apoi încearcă din nou.")
		if self.faFapta(fapta) is False:
			return 500, E._t("Eroare pe receptor.")
		return 200, E._t("S-a pornit pe televizor.")

	def faFapta(self, fapta):
		"""Message action on TV. -> False when its screen could not be opened."""
		try:
			if fapta == E.F_CAUTA_TP:
				self._cautaTransponder()
			elif fapta == E.F_CAUTA:
				self._deschideCautarea(self._fel())
			elif fapta == E.F_INREGISTRARI:
				from Screens.TimerEdit import TimerEditList
				self.session.open(TimerEditList)
			elif fapta == E.F_COD:
				self._codParinti()
			elif fapta == E.F_TUNER:
				from Screens.Satconfig import NimSelection
				self.session.open(NimSelection)
			elif fapta == E.F_ANALIZA:
				self._deschideAnaliza()
			elif fapta == E.F_CANAL_T2:
				from enigma import eServiceReference
				v = self.verdict or {}
				if not v.get("ref_t2") or v.get("ref") != self._refRedata():
					return False
				return not self.session.nav.playService(eServiceReference(v["ref_t2"]))
			elif fapta == E.F_LOC:
				self._alegeLocul()
			elif fapta == E.F_MODULE:
				from Screens.CamSetup import CamSetup
				self.session.open(CamSetup)
			elif fapta == E.F_SCOATE:
				return self._scoateIntrarea()
			elif fapta == E.F_SATELIT:
				return self._deschideSatelit()
		except Exception as e:
			print("[HdsEcranNegru] fapta %s: %s: %s" % (fapta, type(e).__name__, e))
			return False
		return True

	def _scoateIntrarea(self):
		"""FAH1612Q (AS1030): removes the dead entry from the user's bouquets (or puts the live twin in its place),
		reloads them, refreshes the caches and the channel list of the bar like the channel editor does
		(HdsEditorCanale.Nucleu.dupa_reincarcare) and plays the live twin. -> False when nothing was changed."""
		from Components import HdsCanaleMutate as M
		v = self.verdict or {}
		schimbate, geaman = M.scoate(v.get("ref"), v.get("canal") or u"", M.nume_din_lista)
		print("[HdsEcranNegru] intrarea veche %s: %d schimbate, canalul bun %s" % (v.get("ref"), schimbate, geaman))
		if not schimbate or not geaman:
			return False
		from enigma import eDVBDB, eServiceReference
		eDVBDB.getInstance().reloadBouquets()
		try:
			from Components.HdsEditorCanale import _nucleu
			_nucleu().dupa_reincarcare()
		except Exception as e:
			print("[HdsEcranNegru] memoriile dupa scoatere: %s: %s" % (type(e).__name__, e))
		bun = eServiceReference(geaman)
		csel = getattr(self.infobar, "servicelist", None)
		try:
			if csel is not None:
				csel.setCurrentSelection(bun)
				cur = csel.getCurrentSelection()
				if cur is not None and cur == bun:
					csel.zap()
					return True
		except Exception as e:
			print("[HdsEcranNegru] lista canalelor dupa scoatere: %s: %s" % (type(e).__name__, e))
		# the twin is not in the list shown by the bar: play it directly, never whatever is selected there
		self.session.nav.playService(bun)
		return True

	def _deschideSatelit(self):
		"""FAL1612K: play the satellite twin of the terrestrial channel (verdict FARA_TUNER_TIP, key "pereche"). Through
		nav.playService, so the T2 relay zap hook (Hds/DabT2/pornire._extensie_zap) starts the stream as from the list."""
		ref = (self.verdict or {}).get("pereche")
		if not ref:
			return False
		from enigma import eServiceReference
		self.session.nav.playService(eServiceReference(ref))
		return True

	# ---- actions that open other screens

	def _alegeLocul(self):
		"""Antenna position selection (Screens/HdsLocul.py). With the position changed, the channel starts again on a new tuning, so
		with the motor command calculated from the new position.

		The new position reaches the kernel via sec.update() (Components/HdsLocul.set), but the running program does not
		re-tune itself, and its immediate start (old playService with forceRestart) took the channel kept by the kernel for
		another 3 s after stop (lib/dvb/dvb.cpp, allocateChannel), without new tuning and without motor command: the new
		position enters only at the next zap. Now, as in Components/HdsMotorPozitie.py (_tuneAgain, _resume)
		and Components/HdsLnbAplicare.py: the program stops, waits ELIBERARE_CANAL_MS on eTimer and only then starts.
		set() refuses during a recording, so with the position changed no recording holds the channel. "Position" action
		requested from web goes through here too (faptaDinWeb -> faFapta)."""
		from Screens.HdsLocul import HdsLoculEcran
		ref = self.session.nav.getCurrentlyPlayingServiceReference()

		def gata(schimbat=False):
			if schimbat and ref is not None:
				self._acordaDinNou(ref)
		self.session.openWithCallback(gata, HdsLoculEcran)

	def _acordaDinNou(self, ref):
		"""the program stops now and starts after ELIBERARE_CANAL_MS, on a new channel (_startAgain)"""
		nav = self.session.nav
		if nav.getCurrentlyPlayingServiceReference() is not None:
			nav.stopService()
		self.de_pornit = ref
		if self.ceas_pornire is None:
			from enigma import eTimer
			self.ceas_pornire = eTimer()
			self.ceas_pornire.callback.append(self._pornesteDinNou)
		self.ceas_pornire.start(ELIBERARE_CANAL_MS, True)

	def _pornesteDinNou(self):
		ref, self.de_pornit = self.de_pornit, None
		if ref is None:
			return
		try:
			nav = self.session.nav
			if nav.getCurrentlyPlayingServiceReference() is not None:
				print("[HdsEcranNegru] in pauza a pornit alt program; nu il schimb")
				return
			from Screens import Standby
			standby = Standby.inStandby
			# a Screen is also a dict: one without components would be "false", so the comparison with None
			if standby is not None:
				# Standby starts at wake-up only the program stopped by it (Standby.py:64-92): we give it to it, otherwise at
				# wake-up the screen would remain black
				if getattr(standby, "prev_running_service", None) is None and \
						getattr(standby, "paused_service", None) is None:
					standby.prev_running_service = ref
				return
			# Same program that was running (already passed parental control), now on a new channel
			nav.playService(ref, checkParentalControl=False)
		except Exception as e:
			print("[HdsEcranNegru] programul nu a pornit din nou dupa locul nou: %s: %s" % (type(e).__name__, e))

	def _cititor(self):
		from Components.Converter import HdsCommon as C
		nav = self.session.nav
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		if service is None or ref is None:
			return C, None, ref
		return C, C.Reader(E._Sursa(service, ref), None), ref

	def _fel(self):
		try:
			C, r, ref = self._cititor()
			return r.kind() if r is not None else ""
		except Exception:
			return ""

	def _cautaTransponder(self):
		C, r, ref = self._cititor()
		if r is None:
			return
		fel = r.kind()
		parm = E.parametri_transponder(r.tp(), fel)
		feid = C.fe_number(r)
		if parm is None or feid < 0:
			self._deschideCautarea(fel)
			return
		if fel == "s":
			try:
				from Screens.ScanerSatelit import motiv_refuz
				tp = dict((camp, getattr(parm, camp)) for camp, _cheie in E.CAMPURI_TP["s"])
				if motiv_refuz(tp):
					self._deschideCautarea(fel)
					return
			except (ImportError, KeyError, AttributeError):
				pass
		from Screens.ServiceScan import ServiceScan
		self.de_reluat = ref
		self.session.openWithCallback(self._dupaCautare, ServiceScan, [{"transponders": [parm], "feid": feid, "flags": 0}])

	def _dupaCautare(self, *rezultat):
		ref, self.de_reluat = self.de_reluat, None
		if ref is not None and self.session.nav.getCurrentlyPlayingServiceReference() is None:
			self.session.nav.playService(ref)

	def _deschideCautarea(self, fel):
		if fel == "c":
			from Screens.ScanerCablu import ScanerCablu
			self.session.open(ScanerCablu, "banda")
		elif fel == "t":
			from Screens.ScanerTerestru import ScanerTerestru
			self.session.open(ScanerTerestru, "banda")
		else:
			from Screens.ScanerSatelit import ScanerSatelit
			self.session.open(ScanerSatelit, "satelit")

	def _codParinti(self):
		"""The chosen channel is started again via navigation, so parental control asks for the code. A "Cancel" remembered
		(storeservicepincancel) no longer lets the window appear: it checks, because the user asks for the code now."""
		ref = E.ref_selectata(self.infobar)
		if ref is None:
			return
		try:
			from Components.ParentalControl import parentalControl
			if getattr(parentalControl, "sessionPinCached", False) and not getattr(parentalControl, "sessionPinCachedValue", True):
				parentalControl.resetSessionPin()
		except Exception:
			pass
		self.session.nav.playService(ref)

	# ---- stream analysis (Components/HdsAnalizaFlux.py)

	def _serviciul(self):
		"""(played service, reference as text, name, provider), or (None, "", "", "")."""
		nav = self.session.nav
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		if service is None or ref is None:
			return None, "", u"", u""
		sref = (self.verdict or {}).get("ref") or ref.toString()
		info = service.info()
		furnizor = u""
		try:
			from enigma import iServiceInformation
			furnizor = E._curat(info.getInfoString(iServiceInformation.sProvider) if info else u"", 60)
		except Exception:
			pass
		return service, sref, E.nume_din_info(info), furnizor

	def pornesteAnaliza(self):
		"""Starts analysis of the played service. -> True if it started now, False if it was already running (or not possible)."""
		from Components import HdsAnalizaFlux as A
		service, sref, nume, furnizor = self._serviciul()
		if service is None:
			return False
		if A.merge(sref):
			return False
		pornita = A.porneste(A.parametri(service, sref, nume, furnizor))
		self.urm.acum()
		return pornita

	def _deschideAnaliza(self):
		"""OK on message: analysis screen; a fresh result is shown directly, otherwise a new analysis starts."""
		from Components import HdsAnalizaFlux as A
		_service, sref, nume, _furnizor = self._serviciul()
		if not sref:
			return
		if A.proaspat(sref) is None and not A.merge(sref):
			self.pornesteAnaliza()
		self.session.openWithCallback(self._dupaAnaliza, HdsAnalizaFluxEcran, sref, nume)

	def _dupaAnaliza(self, *rezultat):
		self.urm.acum()


T_ANALIZA_PORNITA = E.N_("Analiza fluxului a pornit. Rezultatul apare aici în câteva secunde.")
T_ANALIZA_MERGE = E.N_("Analiza fluxului merge deja.")


def _opresteAnaliza():
	try:
		from Components import HdsAnalizaFlux as A
		A.opreste(zap=True)
	except Exception as e:
		print("[HdsEcranNegru] analiza fluxului: %s" % e)


# ---------------------------------------------------------------- stream analysis screen

SKIN_ANALIZA_REZERVA = """
<screen name="HdsAnalizaFlux" position="72,40" size="1776,1000" backgroundColor="#00141C28" flags="wfNoBorder">
	<widget source="Title" render="Label" position="32,18" size="1712,56" font="Regular;40" foregroundColor="#00FFFFFF" backgroundColor="#00141C28" transparent="1" valign="center" noWrap="1" />
	<eLabel position="32,88" size="1712,1" backgroundColor="#00303A52" />
	<widget name="text" position="32,104" size="1712,808" font="Regular;30" foregroundColor="#00F2F4F8" backgroundColor="#00141C28" transparent="1" scrollbarMode="showOnDemand" />
	<widget name="progres" position="32,200" size="1712,12" foregroundColor="#009FB4FF" backgroundColor="#002A3350" zPosition="3" />
	<eLabel position="32,924" size="1712,1" backgroundColor="#00303A52" />
	<widget name="indemn" position="32,936" size="1712,44" font="Regular;28" halign="center" valign="center" foregroundColor="#00AEB9CC" backgroundColor="#00141C28" transparent="1" noWrap="1" />
</screen>"""


class HdsAnalizaFluxEcran(Screen):
	"""Stream analysis result, full screen: sections from HdsAnalizaFlux.sectiuni_text in a scrollable
	box. While analysis runs, the progress row and its bar are redrawn four times per second; after that nothing
	runs anymore. Up / down (and left / right) = page, OK and EXIT close."""

	def __init__(self, session, sref, canal=u""):
		self.skin = scaledSkin(SKIN_ANALIZA_REZERVA, 1920)
		Screen.__init__(self, session)
		self.skinName = "HdsAnalizaFlux"
		from Components.ScrollLabel import ScrollLabel
		from Components import HdsAnalizaFlux as A
		self.A = A
		self.sref = sref
		self["text"] = ScrollLabel(u"")
		self["progres"] = ProgressBar()
		self["indemn"] = Label(u"")
		self["indemn"].setText(E._t(A.T_INDEMN))
		titlu = E._t(A.T_TITLU)
		self.setTitle(u"%s · %s" % (titlu, canal) if canal else titlu)
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.close, "cancel": self.close,
			"up": self.sus, "down": self.jos, "left": self.sus, "right": self.jos,
			"upRepeated": self.sus, "downRepeated": self.jos,
			"upUp": _nimic, "downUp": _nimic, "leftUp": _nimic, "rightUp": _nimic,
			"leftRepeated": _nimic, "rightRepeated": _nimic,
		}, -1)
		self.ultimul = None
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.reface)
		self.onLayoutFinish.append(self.reface)
		self.onClose.append(self.ceas.stop)

	def sus(self):
		self["text"].pageUp()

	def jos(self):
		self["text"].pageDown()

	def reface(self):
		A = self.A
		s = A.stare(self.sref)
		citeste = s["stare"] == "citeste"
		if citeste:
			facute, stiute = s["progres"]
			text = E._t(A.T_CITESTE) % (facute, stiute)
			if getattr(A, "T_DUREAZA", None):
				text = text + u"\n" + E._t(A.T_DUREAZA)
			self["progres"].setValue(max(0, min(100, facute * 100 // max(1, stiute))))
			self.ceas.start(250, True)
		elif s["stare"] == "nimic":
			text = E._t(A.T_NICIO_ANALIZA)
		else:
			try:
				from Components.Converter.HdsCommon import upper
			except Exception:
				upper = None
			text = A.text_ecran(A.sectiuni_text(s["rezultat"]), upper)
		if citeste:
			self["progres"].show()
		else:
			self["progres"].hide()
		if text != self.ultimul:
			self.ultimul = text
			self["text"].setText(text)



def faLegatura(infobar):
	"""Link for the channel bar, or None when the window cannot be created (broken skin, missing module)."""
	try:
		return LegaturaEcranNegru(infobar)
	except Exception as e:
		print("[HdsEcranNegru] fara mesajul de ecran negru: %s: %s" % (type(e).__name__, e))
		return None
