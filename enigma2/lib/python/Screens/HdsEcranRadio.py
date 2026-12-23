# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEcranRadio.py: full-screen radio screen.
#
# When a radio station is playing, an opaque full-screen window sits below the bar and all other windows with
# all signal data: station logo and name, provider, satellite and list number, current show (with elapsed time)
# and next ones, radio text (RDS), song and artist (RT+), RaSS sign, audio (codec, bitrate, sampling, mode,
# language), transponder, signal, and clock, plus the chosen visualizer (Components/HdsRadioDesen.py), fed only
# by the station's actual audio (Components/HdsRadioAnaliza.py). Data comes from Components/HdsRadioDate.py, the
# same as on the /radio web page.
#
# When shown: after the running service (evStart), not after a key, so the same from radio list, search, web,
# digits, and timers. On a TV channel, it hides when the service stops and in standby. The "Full-screen
# radio screen" setting (config.hds_radio.ecran, Components/HdsRadioSetari.py) disables it entirely.
#
# Keys (HartaRadio map from Screens/InfoBar.py, active only while a radio station is playing):
# - OK: channel list on radio; OK held down (0,7 s): radio screen options (visualizer, colors, station
#   program when broadcast, settings, "Hide radio screen"). Long press is found from global key listener (press and release), so
#   it requires nothing new in data/keymap.xml; settings are also in Menu > Audio > Radio screen;
# - left / right: previous / next station from radio list (bar list when on radio, otherwise last selected
#   radio list, config.radio.lastroot); up / down: radio list;
# - YELLOW: next visualization; BLUE: next colors. Selection name appears for a few seconds over bars, and
#   under bars a small row shows keys. Selection remains in settings (file is written once, a few seconds
#   after last press, not every time). Blue opens extensions differently on release (InfobarExtensions, "b"),
#   and on Viper remote yellow opens audio tracks on release (InfobarAudioSelectionActions,
#   "audioSelection", "b"): after a press caught by radio screen, key release is stopped here. AUDIO key
#   (audioSelectionPressed / Released / Long) is not in map and works as before;
# - EXIT: closes the bar if open, otherwise hides the radio screen until the next station or until OK. OK on a
# radio station in the channel list starts the station and closes the list (Screens/ChannelSelection.py calls
# okDinLista), so the radio screen appears full-screen, even if it had been hidden with EXIT.
#
# "Song" row and radio text: on one or two full rows, never cut; bars move down as needed (without going over
# texts). When the station provides fewer next shows than rows in the skin, texts move up below the last shown
# show. Texts come from Components/HdsRdsText.py (only messages announced by the decoder, valid text; for AAC also
# from the DSE element of frames, lib/dvb/radiotext.cpp).
#
# Bottom, signal and quality as bars, with the same values and words as on the TV bar
# (Converter/HdsSignal, Converter/HdsCommon), plus system and access in words. A value the tuner does not provide hides its
# bar, percentage, and word; what remains shrinks to the left, and the row text takes all the space up to the satellite.
#
# Screen burn-in: the window moves once per minute by a few pixels, on a closed path of at most 16 px; it has 16 px extra
# in each direction in the skin, so the screen remains covered at every step. After so many minutes without any key
# (default 10) only a small block remains (name, song, clock, small and darker bars) which moves slowly on the screen.
# Any key brings back the full screen (the global key listener does not stop them).
#
# Layout: when the station transmits neither program nor radio text, bars also take the place of those rows ("zonaBareMari"
# area in the skin); without a disc logo, the station name also takes the place of the logo box.
#
# The separate radio list (ChannelSelectionRadio) is also InfoBarBase: while open, stations chosen in it are still the
# bar's (_barPrincipala), and upon closing it, the state matches what is playing again (dupaListaRadio).
#
# Processor: the frame clock runs only while the bar is the front window and the visualizer has data; the analyzer stops
# when the screen is not visible (after 5 s) and the web page hasn't requested it in the last 5 s. Nothing is written to disk
# during listening; settings are written only when the user changes them.
#
# Radio-only TV channels (0.7.5): when the black screen tracker (Components/HdsEcranNegru.py, verdict NUMAI_SUNET)
# finds that a TV channel (DVB or IPTV) has no video track but has audio, Screens/HdsEcranNegru.py calls numaiSunet(True)
# and, with the "On radio-only channels" setting set to "Radio screen" or "both", the radio window is shown as the
# channel background, with the same data. Keys remain for the TV bar (radio map remains off, the key row below the
# bars is not shown, OK does not open the radio list). When the image arrives or another channel starts,
# numaiSunet(False) hides it. The screen saver after it is started by the bar (Screens/ScreenSaver.py).
#
# Skin: blocks HdsEcranRadio, HdsEcranRadioOdihna and HdsEcranRadioSetari from skin HDSatelit; for
# other skins, the fallback skins below, made at 1920x1080 and scaled to screen size, only with "Regular"
# font and hardcoded colors.

import math
import os
import time

from enigma import eActionMap, eTimer, ePoint, eSize, getDesktop, iPlayableService, gFont

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
try:
	from Components.Pixmap import Pixmap
except ImportError:          # tests on PC (stubs have no skin): image place remains an empty label.
	Pixmap = None
from Components.ServiceEventTracker import ServiceEventTracker
from Components.Sources.CanvasSource import CanvasSource
from Components.Sources.Progress import Progress
from Components.Sources.StaticText import StaticText
from Components.config import config, configfile, getConfigListEntry

from Components import HdsRadioSetari as S
from Components import HdsRadioDate as RD
from Components import HdsRadioDesen as DES
from Components import HdsRadioAnaliza as AN
from Components import HdsMarireText as MT
from Tools.ScaledSkin import scaledSkin

# ---------------------------------------------------------------- timpi

MS_SECUNDA = 1000
MS_ASTEPTARE = 1000          # while bar is not in front: one look per second, no drawing.
PORNIRE_ANALIZA_MS = 1000    # after PMT: decoder takes the demux channel first.
SFARSIT_MS = 1500            # after evEnd, how long to wait for next station before hiding.
OPRIRE_ANALIZA_S = 5         # analyzer stops after so many seconds without screen visible and without web.
WEB_S = 5
EPG_S = 30                   # shows are re-read from cache at so many seconds (and at every EPG event).
MUTARE_S = 60                # anti-burn-in movement.
ODIHNA_PAS_S = 20
DRUM_PX = 16
CADRE_ODIHNA = 10

URMATOARE = 4                # "Next" rows from skin.
ASTEPTARE_DATE_S = 6         # after so many seconds without program and without radio text, bars take their place.
ANUNT_MS = 2500              # how long selection name made with YELLOW / BLUE stays over bars.
SALVARE_MS = 8000            # settings file is written at so many ms after last YELLOW / BLUE press.

_LEGATURA = [None]


def legatura():
	"""Radio screen link to bar (only one), or None."""
	return _LEGATURA[0]


def _jurnal(text):
	print("[HdsRadio] %s" % text)


def drum_ardere(pas, px=DRUM_PX):
	"""(dx, dy) between 0 and px for `pas` step: a closed, smooth path that passes through the whole area."""
	dx = int(round(px / 2.0 + px / 2.0 * math.sin(2 * math.pi * pas / 17.0)))
	dy = int(round(px / 2.0 + px / 2.0 * math.sin(2 * math.pi * pas / 13.0 + 1.0)))
	return (max(0, min(px, dx)), max(0, min(px, dy)))


def drum_odihna(pas, latime, inaltime, bloc_l, bloc_i, margine=64):
	"""Rest block corner for `pas` step: walks slowly over the whole screen, without exiting it."""
	lx = max(0, latime - 2 * margine - bloc_l)
	ly = max(0, inaltime - 2 * margine - bloc_i)
	x = margine + int(lx * (0.5 + 0.5 * math.sin(2 * math.pi * pas / 23.0)))
	y = margine + int(ly * (0.5 + 0.5 * math.sin(2 * math.pi * pas / 17.0 + 0.7)))
	return (x, y)


def potriveste(eticheta, text):
	"""Full text on single-row label: when it doesn't fit, scroll (lib/gui/elabel.h). Set only
	when changed, so scrolling doesn't restart at every refresh."""
	text = text or u""
	if getattr(eticheta, "_hds_text", None) == text:
		return
	eticheta._hds_text = text
	eticheta.setText(text)


# ---------------------------------------------------------------- fallback skins (1920x1080, scaled).

SKIN_ECRAN = """
<screen name="HdsEcranRadio" position="0,0" size="1936,1096" backgroundColor="#000A0F1A" flags="wfNoBorder" zPosition="-3">
	<widget source="session.CurrentService" render="Picon" position="112,72" size="220,132" alphatest="blend" zPosition="1">
		<convert type="ServiceName">Reference</convert>
	</widget>
	<widget name="nume" position="360,68" size="1180,80" font="Regular;58" foregroundColor="#00F2F4F8" backgroundColor="#000A0F1A" transparent="1" noWrap="1" valign="center" />
	<widget name="detalii" position="360,152" size="1180,44" font="Regular;30" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" noWrap="1" valign="center" />
	<widget source="global.CurrentTime" render="Label" position="1560,68" size="280,80" font="Regular;62" foregroundColor="#00F2F4F8" backgroundColor="#000A0F1A" transparent="1" halign="right" valign="center">
		<convert type="ClockToText">Format:%H:%M</convert>
	</widget>
	<widget name="data" position="1380,152" size="460,44" font="Regular;28" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" halign="right" valign="center" noWrap="1" />
	<eLabel position="112,224" size="1728,2" backgroundColor="#00232C40" />
	<widget name="acumEticheta" position="112,248" size="180,48" font="Regular;30" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="acumOra" position="296,248" size="110,48" font="Regular;32" foregroundColor="#00F5B83D" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="acumTitlu" position="412,248" size="940,48" font="Regular;36" foregroundColor="#00F2F4F8" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget source="progres" render="Progress" position="1368,266" size="200,12" foregroundColor="#009FB4FF" backgroundColor="#00232C40" borderWidth="0" />
	<widget name="ramas" position="1584,248" size="256,48" font="Regular;26" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" halign="right" valign="center" noWrap="1" />
	<widget name="urmeazaEticheta" position="112,306" size="180,40" font="Regular;28" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaOra1" position="296,306" size="110,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaTitlu1" position="412,306" size="1428,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaOra2" position="296,348" size="110,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaTitlu2" position="412,348" size="1428,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaOra3" position="296,390" size="110,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaTitlu3" position="412,390" size="1428,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaOra4" position="296,432" size="110,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="urmeazaTitlu4" position="412,432" size="1428,40" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="epgLipsa" position="112,248" size="1728,48" font="Regular;28" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="linieMijloc" position="112,488" size="1728,1" backgroundColor="#00232C40" />
	<widget name="piesaEticheta" position="112,506" size="180,48" font="Regular;30" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="piesa" position="296,506" size="1544,96" font="Regular;38" foregroundColor="#00F5B83D" backgroundColor="#000A0F1A" transparent="1" valign="top" />
	<widget name="radiotext" position="296,556" size="1544,80" font="Regular;30" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="top" />
	<widget source="bare" render="Canvas" position="112,628" size="1728,236" />
	<widget name="imaginePost" position="1526,628" size="314,236" alphatest="blend" zPosition="1" />
	<widget name="zonaBareMari" position="112,316" size="1728,548" backgroundColor="#000A0F1A" transparent="1" zPosition="0" />
	<widget name="mesajBare" position="112,724" size="1728,44" font="Regular;30" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />
	<widget name="anunt" position="112,714" size="1728,64" font="Regular;34" foregroundColor="#00F2F4F8" backgroundColor="#00232C40" halign="center" valign="center" noWrap="1" zPosition="4" />
	<widget name="tastaGalbena" position="112,881" size="26,26" backgroundColor="#00E8C53A" zPosition="1" />
	<widget name="tastaGalbenaText" position="148,874" size="400,40" font="Regular;26" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="tastaAlbastra" position="560,881" size="26,26" backgroundColor="#003A7BD5" zPosition="1" />
	<widget name="tastaAlbastraText" position="596,874" size="400,40" font="Regular;26" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="tastaVerde" position="1008,881" size="26,26" backgroundColor="#0022A84A" zPosition="1" />
	<widget name="tastaVerdeText" position="1044,874" size="400,40" font="Regular;26" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="tastaOk" position="1008,874" size="832,40" font="Regular;26" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<eLabel position="112,928" size="1728,1" backgroundColor="#00232C40" />
	<widget name="sunet" position="112,944" size="1000,44" font="Regular;29" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="transponder" position="1126,944" size="714,44" font="Regular;29" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" halign="right" valign="center" noWrap="1" />
	<widget name="semnalEticheta" position="112,994" size="126,40" font="Regular;24" foregroundColor="#009FB4FF" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget source="semnalBara" render="Progress" position="242,1008" size="150,12" foregroundColor="#009FB4FF" backgroundColor="#00232C40" borderWidth="0" />
	<widget name="semnalValoare" position="400,992" size="84,44" font="Regular;29" foregroundColor="#00F2F4F8" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="calitateEticheta" position="496,994" size="160,40" font="Regular;24" foregroundColor="#002FB84F" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget source="calitateBara" render="Progress" position="660,1008" size="150,12" foregroundColor="#002FB84F" backgroundColor="#00232C40" borderWidth="0" />
	<widget name="calitateValoare" position="818,992" size="84,44" font="Regular;29" foregroundColor="#00F2F4F8" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="semnal" position="918,992" size="922,44" font="Regular;29" foregroundColor="#00C9D2E3" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="semnalSlab" position="918,992" size="922,44" font="Regular;29" foregroundColor="#00FF6B5E" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget name="satelit" position="1380,992" size="460,44" font="Regular;29" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" halign="right" valign="center" noWrap="1" />
</screen>"""

SKIN_ODIHNA = """
<screen name="HdsEcranRadioOdihna" position="0,0" size="1920,1080" backgroundColor="#000A0F1A" flags="wfNoBorder" zPosition="-3">
	<widget name="odihnaNume" position="0,0" size="720,64" font="Regular;46" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" valign="center" noWrap="1" />
	<widget source="global.CurrentTime" render="Label" position="740,0" size="220,64" font="Regular;46" foregroundColor="#00AEB9CC" backgroundColor="#000A0F1A" transparent="1" halign="right" valign="center">
		<convert type="ClockToText">Format:%H:%M</convert>
	</widget>
	<widget name="odihnaPiesa" position="0,72" size="960,88" font="Regular;32" foregroundColor="#008C96A8" backgroundColor="#000A0F1A" transparent="1" valign="top" />
	<widget source="bareMici" render="Canvas" position="0,176" size="480,80" />
</screen>"""

SKIN_SETARI = """
<screen name="HdsEcranRadioSetari" position="center,center" size="1240,860" title="Ecranul radio" backgroundColor="#0010162A">
	<widget name="config" position="32,24" size="1176,540" itemHeight="60" font="Regular;32" secondfont="Regular;30" scrollbarMode="showOnDemand" />
	<eLabel position="32,580" size="1176,1" backgroundColor="#00AEB9CC" />
	<widget name="descriere" position="32,596" size="1176,160" font="Regular;28" foregroundColor="#00C9D2E3" backgroundColor="#0010162A" transparent="1" />
	<widget source="key_red" render="Label" position="32,780" size="360,56" font="Regular;28" halign="center" valign="center" backgroundColor="#009F1313" foregroundColor="#00FFFFFF" />
	<widget source="key_green" render="Label" position="408,780" size="360,56" font="Regular;28" halign="center" valign="center" backgroundColor="#001F771F" foregroundColor="#00FFFFFF" />
</screen>"""


def _skin(sablon):
	return scaledSkin(sablon, 1920)


def _latime_ecran():
	try:
		m = getDesktop(0).size()
		return m.width(), m.height()
	except Exception:
		return 1920, 1080


# ---------------------------------------------------------------- windows


def _instanta_canvas(ecran, sursa):
	"""Canvas renderer linked to `sursa` (canvas size comes from skin)."""
	for r in ecran.renderer:
		if getattr(r, "source", None) is sursa and getattr(r, "instance", None) is not None:
			return r
	return None


def _fontSkin(eticheta):
	"""(face, size) of font given to skin label ("HdsBold;38" -> ("HdsBold", 38)), or None."""
	for atribut in getattr(eticheta, "skinAttributes", None) or ():
		try:
			nume, valoare = atribut[0], atribut[1]
		except (TypeError, IndexError):
			continue
		if nume == "font":
			try:
				fata, marime = valoare.split(";")
				return fata.strip(), int(marime)
			except ValueError:
				return None
	return None


def _font(fata, marime):
	"""Font `fata` at `marime`, via skin.parseFont (also knows short skin names, e.g., "Regular")."""
	try:
		from skin import parseFont
		return parseFont("%s;%d" % (fata, marime), ((1, 1), (1, 1)))
	except Exception:
		return gFont(fata, marime)


def _geometrie(inst):
	"""(x, y, width, height) of a widget instance, or None."""
	try:
		p = inst.position()
		m = inst.size()
		return (p.x(), p.y(), m.width(), m.height())
	except Exception:
		return None


_PICLOAD = [None]


def marime_imagine(cale):
	"""(width, height) from PNG (IHDR) or JPEG (first SOF) header, without decoding; None when not found."""
	try:
		with open(cale, "rb") as f:
			d = f.read(256 * 1024)
	except (IOError, OSError):
		return None
	if d[:8] == b"\x89PNG\r\n\x1a\n" and len(d) >= 24:
		return (int.from_bytes(d[16:20], "big"), int.from_bytes(d[20:24], "big"))
	if d[:2] != b"\xff\xd8":
		return None
	i = 2
	while i + 9 < len(d):
		if d[i] != 0xFF:
			i += 1
			continue
		m = d[i + 1]
		if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7 or m == 0xFF:
			i += 1 if m == 0xFF else 2
			continue
		if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
			return (int.from_bytes(d[i + 7:i + 9], "big"), int.from_bytes(d[i + 5:i + 7], "big"))
		i += 2 + int.from_bytes(d[i + 2:i + 4], "big")
	return None


def potrivit(marime, latime, inaltime):
	"""Image size brought to fit in width x height, with proportions kept (larger or smaller)."""
	if not marime or marime[0] <= 0 or marime[1] <= 0:
		return (int(latime), int(inaltime))
	k = min(float(latime) / marime[0], float(inaltime) / marime[1])
	return (max(1, int(marime[0] * k)), max(1, int(marime[1] * k)))


def decodeaza_imagine(cale, latime, inaltime):
	"""JPEG / PNG -> pixmap to fit in width x height, with proportions kept (ePicLoad, on the fly: a DAB image
	usually has 320 x 240 and at most 50 KB, so decoding is short), or None. Pixmap has the actual size of
	the shown image, not the whole panel (on weak receivers, less memory)."""
	try:
		from enigma import ePicLoad
		p = _PICLOAD[0]
		if p is None:
			p = _PICLOAD[0] = ePicLoad()
		latime, inaltime = potrivit(marime_imagine(cale), latime, inaltime)
		# width, height, aspect, cache, resizing (1 = better), radio window background.
		p.setPara((int(latime), int(inaltime), 1, 1, False, 1, "#000A0F1A"))
		if p.startDecode(cale, 0, 0, False):
			return None
		return p.getData()
	except Exception as e:
		_jurnal("decodarea imaginii %s: %s" % (cale, e))
		return None


def _masoara_randuri(eticheta, randuri):
	"""Height of `randuri` text rows with current label font, measured on "Ag" ("A" has uppercase
	height, "g" bottom tail: same for any text), or None. Label text remains the previous one."""
	inst = getattr(eticheta, "instance", None)
	masoara = getattr(inst, "calculateSize", None)
	if masoara is None:
		return None
	vechi = eticheta.getText()
	try:
		eticheta.setText(u"Ag")
		h1 = masoara().height()
		h = h1
		if randuri > 1:
			eticheta.setText(u"\n".join([u"Ag"] * randuri))
			h = masoara().height()
			if h < h1 * randuri * 0.9:       # a drawing that doesn't move to next row after "\n": rows x one row.
				h = h1 * randuri
	except Exception:
		h = None
	eticheta.setText(vechi)
	return h if h and h > 0 else None


def _inaltime_rand(ecran, nume):
	"""Height of a text row on window label `nume`, with font from skin (measured once), or None."""
	h = ecran.inaltime_rand.get(nume)
	if h:
		return h
	h = _masoara_randuri(ecran[nume], 1)
	if h:
		ecran.inaltime_rand[nume] = h
	return h


def randuri_text(ecran, nume, text):
	"""Full text on window label `nume` (without noWrap): 1 or 2 rows; if even two aren't enough, text shrinks
	(font from skin, by 15% at each step, at most 3 times) until it fits. Never cut. In
	screen.inaltime_text remains the height of its rows, measured on "Ag" with current font (not on text letters:
	parentheses and tails would move text below it by a few pixels). -> number of rows (1 or 2)."""
	e = ecran[nume]
	text = text or u""
	if getattr(e, "_hds_text", None) == text:
		return ecran.randuri_rds.get(nume, 1)
	e._hds_text = text
	inst = getattr(e, "instance", None)
	font = _fontSkin(e)
	h1 = _inaltime_rand(ecran, nume)
	if nume in ecran.font_mic and font is not None:
		# previous text had shrunk the writing: font from skin back.
		try:
			inst.setFont(_font(font[0], font[1]))
		except Exception:
			pass
		del ecran.font_mic[nume]
	e.setText(text)
	masoara = getattr(inst, "calculateSize", None)
	if not text or masoara is None or not h1:
		ecran.randuri_rds[nume] = 1
		ecran.inaltime_text.pop(nume, None)
		return 1
	randuri = 1
	inaltime_rand = h1
	for pas in range(4):
		try:
			h = masoara().height()
		except Exception:
			break
		randuri = max(1, int(round(float(h) / inaltime_rand)))
		if randuri <= 2 or font is None or pas == 3:
			break
		marime = int(font[1] * (0.85 ** (pas + 1)))
		try:
			inst.setFont(_font(font[0], marime))
		except Exception:
			break
		ecran.font_mic[nume] = marime
		inaltime_rand = max(1, int(h1 * (0.85 ** (pas + 1))))
	randuri = min(randuri, 2)
	ecran.randuri_rds[nume] = randuri
	h = _masoara_randuri(e, randuri)
	if h:
		ecran.inaltime_text[nume] = h
	else:
		ecran.inaltime_text.pop(nume, None)
	return randuri


class HdsEcranRadio(Screen):
	"""Window is MARGIN px larger than screen in each direction (skin: 1936x1096 at 1920x1080, content 16 px
	lower and to the right); placed at (-margin + dx, -margin + dy), with dx, dy between 0 and margin, so
	anti-burn-in movement never leaves an uncovered band. A skin without margin (1920x1080) moves as
	before, from (0, 0).

	Tight layout: when station broadcasts neither program nor radio text, bar panel takes the place from
	"zonaBareMari" area of skin (higher and taller); middle line hides, bar messages move to middle of panel.
	Canvas is remade at new size (eCanvas.setSize gives a new pixmap) and cleared on the fly."""
	ALLOW_SUSPEND = True

	ETICHETE = ("nume", "detalii", "data", "acumEticheta", "acumOra", "acumTitlu", "ramas", "urmeazaEticheta",
		"urmeazaOra1", "urmeazaOra2", "urmeazaOra3", "urmeazaOra4",
		"urmeazaTitlu1", "urmeazaTitlu2", "urmeazaTitlu3", "urmeazaTitlu4", "epgLipsa", "linieMijloc",
		"piesaEticheta", "piesa", "radiotext", "mesajBare", "zonaBareMari", "anunt",
		"tastaGalbena", "tastaGalbenaText", "tastaAlbastra", "tastaAlbastraText", "tastaVerde", "tastaVerdeText",
		"tastaOk",
		"sunet", "transponder", "semnalEticheta", "semnalValoare", "calitateEticheta", "calitateValoare",
		"semnal", "semnalSlab", "satelit")
	# signal row: moves up together in place of audio row when that is empty (labels and their bars).
	GRUP_SEMNAL = ("semnalEticheta", "semnalValoare", "calitateEticheta", "calitateValoare", "semnal", "semnalSlab")
	SURSE_SEMNAL = ("semnalBara", "calitateBara")
	# distance between RDS texts and bar panel, when texts lower the bars; between song and radio text (as
	# much as space between two song rows, so radio text doesn't look like its third row).
	SPATIU_BARE = 16
	# between narrowed bars and DAB station image to their right.
	SPATIU_IMAGINE = 24
	SPATIU_TEXTE = 20
	# signal row: between text and satellite.
	SPATIU_SATELIT = 32
	# YELLOW / BLUE announcement: box as wide as text plus that much on each side (at most as the bar panel).
	MARGINE_ANUNT = 32
	# the two groups of the signal row: word, bar (Progress source) and percentage.
	GRUPURI_SEMNAL = (("semnalEticheta", "semnalBara", "semnalValoare"), ("calitateEticheta", "calitateBara",
		"calitateValoare"))

	def __init__(self, session, leg):
		Screen.__init__(self, session)
		self.skinName = ["HdsEcranRadio"]
		self.skin = _skin(SKIN_ECRAN)
		self.leg = leg
		for nume in self.ETICHETE:
			self[nume] = Label(u"")
		self["acumEticheta"].setText(_("Acum"))
		self["urmeazaEticheta"].setText(_("Urmează"))
		self["piesaEticheta"].setText(_("Piesa"))
		self["tastaGalbenaText"].setText(_("Altă vizualizare"))
		self["tastaAlbastraText"].setText(_("Alte culori"))
		self["tastaVerdeText"].setText(_("Egalizator"))
		self["tastaOk"].setText(_("OK: lista posturilor.   OK ținut apăsat: opțiunile."))
		eticheta_semnal, eticheta_calitate = RD.etichete_semnal()
		self["semnalEticheta"].setText(eticheta_semnal)
		self["calitateEticheta"].setText(eticheta_calitate)
		self["progres"] = Progress(0)
		self["semnalBara"] = Progress(0)
		self["calitateBara"] = Progress(0)
		self["bare"] = CanvasSource()
		# image sent by a DAB station (MOT SlideShow), next to bars ("DAB station images" setting).
		self["imaginePost"] = Pixmap() if Pixmap is not None else Label(u"")
		self.imagine_cheie = None    # (path, mtime, x, y, w, h) of the shown image.
		self.imagine_rea = None      # (path, mtime) that could not be decoded: not attempted every second.
		self.loc_imagine = 0         # width of image box to the right of bars (0 = bars take all space).
		self.__urmaritor = ServiceEventTracker(screen=self, eventmap={
			iPlayableService.evStart: leg.laStart,
			iPlayableService.evEnd: leg.laSfarsit,
			iPlayableService.evUpdatedInfo: leg.laInfo,
			iPlayableService.evUpdatedEventInfo: leg.laEpg,
			iPlayableService.evUpdatedRadioText: leg.laRds,
			iPlayableService.evUpdatedRtpText: leg.laRds,
			iPlayableService.evUpdatedRassInteractivePicMask: leg.laRds,
			iPlayableService.evTunedIn: leg.laInfo,
			iPlayableService.evTuneFailed: leg.laInfo,
			iPlayableService.evEOF: leg.laEroareFlux,
			iPlayableService.evUser + 10: leg.laEroareFlux,
			iPlayableService.evUser + 12: leg.laEroareFlux,
			iPlayableService.evUser + 16: leg.laEroareFlux,
		})
		self.panza = None
		self.margine = (0, 0)
		self.geom = {}               # geometry from layout: (x, y, w, h) by name.
		self.stransa = False         # tight layout (no program and no radio text).
		self.fara_sigla = False
		self.bare_sus = None         # top margin of bar panel in normal layout (lowers below RDS texts).
		self.randuri_rds = {}        # how many rows song and radio text occupy now.
		self.inaltime_rand = {}      # height of a text row on label, with font from skin (measured once).
		self.font_mic = {}           # labels with shrunk writing for current text: size used.
		self.inaltime_text = {}      # height of current text rows on song and on radio text.
		self.urcare_rds = 0          # how much RDS texts move up when station gives fewer next shows.
		self._dy_semnal = 0          # signal row moved in place of audio row (randuriJos).
		self._dy_satelit = 0
		self._rand_semnal = None     # signal row layout done last time (not redone without change).
		self._latime_satelit = (None, 0)
		self.taste_viz = True        # key row shows YELLOW / BLUE.
		self.onLayoutFinish.append(self._asezat)

	def _asezat(self):
		for nume in ("nume", "detalii", "mesajBare", "zonaBareMari", "sunet", "transponder", "satelit", "piesaEticheta",
				"piesa", "radiotext", "anunt", "linieMijloc", "urmeazaOra1", "urmeazaOra2", "tastaGalbena",
				"tastaOk") + self.GRUP_SEMNAL:
			g = _geometrie(getattr(self[nume], "instance", None))
			if g is not None:
				self.geom[nume] = g
		for nume in self.SURSE_SEMNAL:
			r = _instanta_canvas(self, self[nume])
			g = _geometrie(r.instance) if r is not None else None
			if g is not None:
				self.geom[nume] = g
		r = _instanta_canvas(self, self["bare"])
		if r is not None:
			g = _geometrie(r.instance)
			if g is not None:
				self.geom["bare"] = g
				self.bare_sus = g[1]
			m = r.instance.size()
			self.panza = DES.Panza(m.width(), m.height())
			# new canvas pixmap is black: a fill with window background, only once.
			DES.aplica(self["bare"], self.panza.goleste())
		for nume in ("mesajBare", "semnalSlab", "zonaBareMari", "anunt", "imaginePost"):
			self[nume].hide()
		self._aseazaTaste()
		lat, inalt = _latime_ecran()
		try:
			m = self.instance.size()
			self.margine = (max(0, m.width() - lat), max(0, m.height() - inalt))
		except Exception:
			self.margine = (0, 0)
		self.muta(0)

	def muta(self, pas):
		"""Anti-burn-in movement, `pas` step of the path (Screens/HdsEcranRadio.drum_ardere)."""
		mx, my = self.margine
		px = min(mx, my, DRUM_PX) if mx and my else DRUM_PX
		dx, dy = drum_ardere(pas, px)
		if mx and my:
			x, y = dx - mx, dy - my
		else:
			x, y = dx, dy
		try:
			self.instance.move(ePoint(x, y))
		except Exception:
			pass

	def _dreptunghiBare(self, strans):
		"""(x, y, w, h) of the bar panel: large area in compact layout; otherwise the skin position, with the top
		edge lowered below RDS texts when they span two lines (bottom edge remains)."""
		if strans:
			return self.geom["zonaBareMari"]
		x, y, l, i = self.geom["bare"]
		sus = max(y, self.bare_sus if self.bare_sus is not None else y)
		sus = min(sus, y + i - 80)          # panel does not shrink below 80 px
		return (x, sus, l, y + i - sus)

	def _aseazaBare(self, strans):
		"""Moves and redraws the bar canvas after layout. -> True if changed (canvas is new)."""
		r = _instanta_canvas(self, self["bare"])
		if r is None:
			return False
		x, y, l, i = self._dreptunghiBare(strans)
		if self.loc_imagine:
			l = max(80, l - self.loc_imagine - self.SPATIU_IMAGINE)   # DAB station image stays to the right of the bars
		inst = r.instance
		try:
			p = inst.position()
			m = inst.size()
			if (p.x(), p.y(), m.width(), m.height()) == (x, y, l, i) and strans == self.stransa:
				return False
			inst.move(ePoint(x, y))
			inst.resize(eSize(l, i))
			inst.setSize(eSize(l, i))
		except Exception as e:
			_jurnal("asezarea barelor: %s" % e)
			return False
		self.stransa = strans
		self.panza = DES.Panza(l, i, fel=self.panza.fel if self.panza else "varfuri",
			culori=self.panza.culori if self.panza else None)
		DES.aplica(self["bare"], self.panza.goleste())
		# bar messages and selection name (YELLOW / BLUE) stay in the middle of the panel
		bx, by, bl, bi = self.geom["bare"]
		dy = (y + i // 2) - (by + bi // 2)
		for nume in ("mesajBare", "anunt"):
			g = self.geom.get(nume)
			if g is not None:
				try:
					p = self[nume].instance.position()
					# announcement keeps its horizontal position (centered by text width, announces)
					self[nume].instance.move(ePoint(p.x() if nume == "anunt" else g[0], g[1] + dy))
					if nume == "mesajBare":
						# message stays above the bars, but not the station image (as tall as the bars, when the image is visible)
						self[nume].instance.resize(eSize(min(g[2], l), g[3]))
				except Exception:
					pass
		self["linieMijloc"].setVisible(not strans)
		return True

	def aseazaStrans(self, strans):
		"""Compact or standard layout of the bar panel. -> True if changed (canvas is new)."""
		strans = bool(strans) and "zonaBareMari" in self.geom and "bare" in self.geom
		if strans == self.stransa:
			return False
		return self._aseazaBare(strans)

	def _casetaImagine(self, zona):
		"""(x, y, w, h) position of the DAB station image: to the right of the bar panel, as tall as it and 4:3 (standard size of
		images SlideShow, 320 x 240), but at most one third of the width; bars remain in the rest."""
		x, y, l, i = zona
		w = max(1, min(l // 3, int(i * 4 / 3)))
		return (x + l - w, y, w, i)

	def arataImagine(self, cale):
		"""DAB station image (MOT SlideShow, Hds/DabT2/dab/motor/pad.py) ALONGSIDE bars (Eduard, 28.11.2026: visualizer remains):
		to the right of the panel, centered in its box, and the bars narrow to match it. "" hides it and the bars take up the full
		space again. Decoded only when the file or location changes (once per image, not every second); bars are re-laid out
		only when the image appears or disappears. A skin without “imaginePost” remains as before. -> True when visible."""
		inst = getattr(self["imaginePost"], "instance", None)
		if inst is None or "bare" not in self.geom:
			return False
		mt = None
		if cale:
			try:
				mt = os.stat(cale).st_mtime
			except OSError:
				mt = None
		if mt is None or (cale, mt) == self.imagine_rea:
			self._faraImagine()
			return False
		cx, cy, cl, ci = self._casetaImagine(self._dreptunghiBare(self.stransa))
		cheie = (cale, mt, cx, cy, cl, ci)
		if cheie == self.imagine_cheie:
			return True
		ptr = decodeaza_imagine(cale, cl, ci)
		try:
			m = ptr.size()
			pl, pi = min(cl, m.width()), min(ci, m.height())
		except Exception:
			pl = pi = 0
		if not pl or not pi:
			self.imagine_rea = (cale, mt)
			self._faraImagine()
			return False
		try:
			inst.move(ePoint(cx + (cl - pl) // 2, cy + (ci - pi) // 2))
			inst.resize(eSize(pl, pi))
			inst.setPixmap(ptr)
		except Exception as e:
			_jurnal("imaginea postului: %s" % e)
			self.imagine_rea = (cale, mt)
			self._faraImagine()
			return False
		self["imaginePost"].show()
		self.imagine_cheie = cheie
		if self.loc_imagine != cl:
			self.loc_imagine = cl
			self._aseazaBare(self.stransa)
		return True

	def _faraImagine(self):
		"""No image: box is hidden, and the bars take up the full space again."""
		if self.imagine_cheie is not None:
			self.imagine_cheie = None
			self["imaginePost"].hide()
		if self.loc_imagine:
			self.loc_imagine = 0
			self._aseazaBare(self.stransa)

	def _inaltimeRand(self, nume):
		return _inaltime_rand(self, nume)

	def randuriText(self, nume, text):
		return randuri_text(self, nume, text)

	def pasUrmatoare(self):
		"""Distance between two “Next” rows in the skin (42 px to HDSatelit), or 0."""
		g1 = self.geom.get("urmeazaOra1")
		g2 = self.geom.get("urmeazaOra2")
		return max(0, g2[1] - g1[1]) if g1 is not None and g2 is not None else 0

	def aseazaRds(self, piesa_vazuta, text_vazut, urcare=0):
		"""Radio text stays below the track (below how many lines it has; in its place when there is no track), and the bar panel
		lowers below RDS texts when they exceed the skin position. `urcare`: by how many pixels the middle line, track, and
		radio text move up when the station provides fewer upcoming shows than the skin rows (bar panel stays in its place,
		so it doesn't shrink unnecessarily)."""
		gp = self.geom.get("piesa")
		gt = self.geom.get("radiotext")
		if gp is None or gt is None:
			return
		urcare = max(0, int(urcare))
		self.urcare_rds = urcare
		for nume in ("linieMijloc", "piesaEticheta", "piesa"):
			g = self.geom.get(nume)
			if g is not None:
				try:
					inst = self[nume].instance
					if inst.position().y() != g[1] - urcare:
						inst.move(ePoint(g[0], g[1] - urcare))
				except Exception:
					pass
		y_piesa = gp[1] - urcare
		h_p = self._inaltimeRand("piesa") or (gp[3] // 2)
		h_t = self._inaltimeRand("radiotext") or (gt[3] // 2)
		jos_piesa = y_piesa + (self.inaltime_text.get("piesa") or self.randuri_rds.get("piesa", 1) * h_p if piesa_vazuta else 0)
		y_text = max(y_piesa, jos_piesa + (self.SPATIU_TEXTE if piesa_vazuta else 0))
		try:
			if self["radiotext"].instance.position().y() != y_text:
				self["radiotext"].instance.move(ePoint(gt[0], y_text))
		except Exception:
			pass
		jos = jos_piesa
		if text_vazut:
			jos = y_text + (self.inaltime_text.get("radiotext") or self.randuri_rds.get("radiotext", 1) * h_t)
		sus = max(self.geom["bare"][1], jos + self.SPATIU_BARE) if "bare" in self.geom else None
		if sus != self.bare_sus:
			self.bare_sus = sus
			if not self.stransa:
				self._aseazaBare(False)

	def randuriJos(self, sunet_gol, transponder_gol):
		"""Bottom rows: when the top row of a column is empty (audio, transponder), the row below it moves up to its
		place, so as not to leave a gap above it. The signal row (labels, bars, values, text) is wider than the audio column
		and passes under the transponder, so it moves up entirely only when the transponder is also missing. After
		this, the signal row is laid out horizontally (_aseazaRandSemnal)."""
		g_sunet = self.geom.get("sunet")
		g_transp = self.geom.get("transponder")
		g_satelit = self.geom.get("satelit")
		dy_semnal = 0
		if sunet_gol and transponder_gol and g_sunet is not None and "semnal" in self.geom:
			dy_semnal = g_sunet[1] - self.geom["semnal"][1]
		dy_satelit = 0
		if transponder_gol and g_transp is not None and g_satelit is not None:
			dy_satelit = g_transp[1] - g_satelit[1]
		self._dy_semnal = dy_semnal
		self._dy_satelit = dy_satelit
		inst = getattr(self["satelit"], "instance", None)
		if inst is not None and g_satelit is not None:
			try:
				if inst.position().y() != g_satelit[1] + dy_satelit:
					inst.move(ePoint(g_satelit[0], g_satelit[1] + dy_satelit))
			except Exception:
				pass
		self._aseazaRandSemnal()

	def _instantaSemnal(self, nume):
		"""Instance of a signal row element (label or Progress bar), or None."""
		if nume in self.SURSE_SEMNAL:
			r = _instanta_canvas(self, self[nume])
			return r.instance if r is not None else None
		return getattr(self[nume], "instance", None)

	def _latimeSatelit(self):
		"""Satellite text width (measured only when text changes), 0 without text."""
		text = self["satelit"].getText()
		if self._latime_satelit[0] == text:
			return self._latime_satelit[1]
		lat = 0
		inst = getattr(self["satelit"], "instance", None)
		masoara = getattr(inst, "calculateSize", None)
		if text and masoara is not None:
			try:
				lat = min(inst.size().width(), masoara().width())
			except Exception:
				lat = 0
		self._latime_satelit = (text, lat)
		return lat

	def _aseazaRandSemnal(self):
		"""Signal row horizontally: SIGNAL / QUALITY groups that have a value, in their skin positions, each shifted left
		by the position of the hidden groups before it (a group without a value leaves no gap), then the text (“DVB-S2
		8PSK, 13,1 dB, free”) in all space up to the satellite text (when the satellite is on the same row). Redrawn
		only when something in all this has changed."""
		g_text = self.geom.get("semnal")
		g0 = self.geom.get(self.GRUPURI_SEMNAL[0][0])
		if g_text is None or g0 is None:
			return
		putere, calitate = getattr(self, "_semnal_aratat", None) or (None, None)
		cheie = (putere is None, calitate is None, self._dy_semnal, self._dy_satelit, self._latimeSatelit())
		if cheie == self._rand_semnal:
			return
		self._rand_semnal = cheie
		dy = self._dy_semnal
		grupuri = [g for g in self.GRUPURI_SEMNAL if g[0] in self.geom]
		# where each group starts in the skin and where the text starts: a group's position is up to the start of the next
		starturi = [self.geom[g[0]][0] for g in grupuri] + [g_text[0]]
		valori = dict(zip((g[0] for g in self.GRUPURI_SEMNAL), (putere, calitate)))
		ascuns = 0
		for k, grup in enumerate(grupuri):
			valoare = valori.get(grup[0])
			# a group without a value remains hidden (arataSemnal), in its skin position, on the current row
			dx = -ascuns if valoare is not None else 0
			for nume in grup:
				inst = self._instantaSemnal(nume)
				g = self.geom.get(nume)
				if inst is None or g is None:
					continue
				try:
					p = inst.position()
					if (p.x(), p.y()) != (g[0] + dx, g[1] + dy):
						inst.move(ePoint(g[0] + dx, g[1] + dy))
				except Exception:
					pass
			if valoare is None:
				ascuns += starturi[k + 1] - starturi[k]
		x = g_text[0] - ascuns
		# text: from x to the satellite (on the same row) or to the edge of the row
		g_sat = self.geom.get("satelit")
		dreapta = g_text[0] + g_text[2]
		if g_sat is not None:
			dreapta = g_sat[0] + g_sat[2]
			lat_sat = self._latimeSatelit()
			if lat_sat and g_sat[1] + self._dy_satelit == g_text[1] + dy:
				dreapta -= lat_sat + self.SPATIU_SATELIT
		latime = max(120, dreapta - x)
		for nume in ("semnal", "semnalSlab"):
			inst = getattr(self[nume], "instance", None)
			if inst is None:
				continue
			try:
				p = inst.position()
				m = inst.size()
				if (p.x(), p.y()) != (x, g_text[1] + dy):
					inst.move(ePoint(x, g_text[1] + dy))
				if m.width() != latime:
					inst.resize(eSize(latime, g_text[3]))
					self[nume]._hds_text = None      # potriveste() sets the text again, at the new width
			except Exception:
				pass

	def arataSemnal(self, putere, calitate):
		"""SIGNAL and QUALITY bars with their percentages; a value the tuner doesn't provide hides its bar, percentage,
		and word (otherwise “SIGNAL” would remain alone on the row). Called every second: when values haven't
		changed nothing is redrawn; positions are set by _aseazaRandSemnal."""
		if getattr(self, "_semnal_aratat", None) == (putere, calitate):
			return
		self._semnal_aratat = (putere, calitate)
		for (eticheta, sursa, procent), valoare in zip(
				(("semnalEticheta", "semnalBara", "semnalValoare"), ("calitateEticheta", "calitateBara", "calitateValoare")),
				(putere, calitate)):
			# word and percentage via label (its “visible” state remains true), bar via its instance
			bara = self._instantaSemnal(sursa)
			if valoare is None:
				self[procent].setText(u"")
				self[eticheta].hide()
				self[procent].hide()
				if bara is not None:
					bara.hide()
				continue
			self[sursa].value = valoare
			self[procent].setText(u"%d%%" % valoare)
			self[eticheta].show()
			self[procent].show()
			if bara is not None:
				bara.show()
		self._aseazaRandSemnal()

	def _aseazaTaste(self, ordine=None, x=None):
		"""Key row below the bars: yellow square and its text, blue square and its text, green square (equalizer)
		and its text, then OK; each placed after the width of the previous text (texts have different lengths in
		each language). With `ordine` and `x`: only those elements, from x (row without yellow and blue)."""
		if ordine is None:
			ordine = ("tastaVerde", "tastaVerdeText", "tastaGalbena", "tastaGalbenaText", "tastaAlbastra",
				"tastaAlbastraText", "tastaOk")
		inst = [getattr(self[n], "instance", None) for n in ordine]
		if any(i is None for i in inst):
			return
		try:
			if x is None:
				x = self.geom.get("tastaGalbena", (inst[0].position().x(),))[0]
			for n, i in zip(ordine, inst):
				p = i.position()
				if p.x() != x:
					i.move(ePoint(x, p.y()))
				latime = i.size().width()
				masoara = getattr(i, "calculateSize", None)
				if n.endswith("Text") and masoara is not None and self[n].getText():
					latime = min(latime, masoara().width())
				x += latime + (10 if not n.endswith("Text") else 36)
		except Exception as e:
			_jurnal("randul tastelor: %s" % e)

	def arataTasteViz(self, da):
		"""Key row: YELLOW / BLUE only when bars can be shown (otherwise it would change a view that isn't visible);
		without them the row starts with GREEN (equalizer doesn't depend on bars), then OK, to the left. On a TV
		channel with audio only, the keys are the TV's, so the row is not shown at all."""
		if getattr(self.leg, "numai_sunet", False):
			for nume in ("tastaVerde", "tastaVerdeText", "tastaGalbena", "tastaGalbenaText",
				"tastaAlbastra", "tastaAlbastraText", "tastaOk"):
				self[nume].hide()
			self.taste_viz = None
			return
		self["tastaOk"].show()
		if not S.valoare("taste_colorate"):
			for nume in ("tastaVerde", "tastaVerdeText", "tastaGalbena", "tastaGalbenaText",
				"tastaAlbastra", "tastaAlbastraText"):
				self[nume].hide()
			g = self.geom.get("tastaGalbena")
			if g is not None:
				self._aseazaTaste(("tastaOk",), g[0])
			self.taste_viz = None
			return
		da = bool(da)
		self["tastaVerde"].show()
		self["tastaVerdeText"].show()
		if da == self.taste_viz:
			return
		self.taste_viz = da
		for nume in ("tastaGalbena", "tastaGalbenaText", "tastaAlbastra", "tastaAlbastraText"):
			self[nume].setVisible(da)
		if da:
			self._aseazaTaste()
			return
		g = self.geom.get("tastaGalbena")
		if g is not None:
			self._aseazaTaste(("tastaVerde", "tastaVerdeText", "tastaOk"), g[0])

	def anunta(self, text):
		"""Name of the selection made with YELLOW / BLUE, over the bars, for a few seconds (hidden by LegaturaRadio). The box
		has the text width plus a margin, centered on the bar panel; at most as wide as the panel (1728 px to HDSatelit), with the
		full text (when it still doesn't fit, it scrolls)."""
		e = self["anunt"]
		inst = getattr(e, "instance", None)
		g = self.geom.get("anunt")
		e._hds_text = None
		if inst is None or g is None:
			e.setText(text)
			e.show()
			return
		try:
			p = inst.position()
			inst.resize(eSize(g[2], g[3]))
			potriveste(e, text)
			latime = min(g[2], inst.calculateSize().width() + 2 * self.MARGINE_ANUNT)
			inst.move(ePoint(g[0] + (g[2] - latime) // 2, p.y()))
			inst.resize(eSize(latime, g[3]))
		except Exception:
			e.setText(text)
		e.show()

	def _sigla(self):
		"""Station logo renderer (Renderer/Picon), if the skin has it."""
		for r in self.renderer:
			if r.__class__.__name__ == "Picon" and getattr(r, "instance", None) is not None:
				return r
		return None

	def aseazaFaraSigla(self, fara):
		"""No logo for the station: logo box is hidden, and the name and details take its place too (otherwise an empty box would
		remain in the corner of the screen)."""
		r = self._sigla()
		g_sigla = _geometrie(r.instance) if r is not None else None
		fara = bool(fara) and "nume" in self.geom and g_sigla is not None
		if fara == self.fara_sigla:
			return
		self.fara_sigla = fara
		try:
			if fara:
				r.instance.hide()
			else:
				r.instance.show()
		except Exception:
			pass
		for nume in ("nume", "detalii"):
			g = self.geom.get(nume)
			if g is None:
				continue
			x, y, l, i = g
			if fara and g_sigla[0] < x:
				x, l = g_sigla[0], l + (x - g_sigla[0])
			try:
				self[nume].instance.move(ePoint(x, y))
				self[nume].instance.resize(eSize(l, i))
			except Exception:
				pass
			self[nume]._hds_text = None   # potriveste() sets the text again, at the new width

	def arataProgres(self, da):
		"""Now playing bar: hidden when the station isn't broadcasting the program (otherwise an empty rail would be seen)."""
		r = _instanta_canvas(self, self["progres"])
		if r is not None:
			if da:
				r.instance.show()
			else:
				r.instance.hide()


class HdsEcranRadioOdihna(Screen):
	ALLOW_SUSPEND = True

	def __init__(self, session, leg):
		Screen.__init__(self, session)
		self.skinName = ["HdsEcranRadioOdihna"]
		self.skin = _skin(SKIN_ODIHNA)
		self.leg = leg
		self["odihnaNume"] = Label(u"")
		self["odihnaPiesa"] = Label(u"")
		self["bareMici"] = CanvasSource()
		self.panza = None
		self.locuri = []            # (instance, x, y) from layout: block moves with the same offset
		self.bloc = (0, 0)
		# track on one or two full lines, like on the radio screen (randuri_text)
		self.inaltime_rand = {}
		self.font_mic = {}
		self.randuri_rds = {}
		self.inaltime_text = {}
		self.onLayoutFinish.append(self._asezat)

	def randuriText(self, nume, text):
		return randuri_text(self, nume, text)

	def _asezat(self):
		self.locuri = []
		lat = inalt = 0
		for w in [self["odihnaNume"], self["odihnaPiesa"]] + list(self.renderer):
			inst = getattr(w, "instance", None)
			if inst is None:
				continue
			p = inst.position()
			m = inst.size()
			self.locuri.append((inst, p.x(), p.y()))
			lat = max(lat, p.x() + m.width())
			inalt = max(inalt, p.y() + m.height())
		self.bloc = (lat, inalt)
		r = _instanta_canvas(self, self["bareMici"])
		if r is not None:
			m = r.instance.size()
			self.panza = DES.Panza(m.width(), m.height(), fel="bare", fundal=DES.FUNDAL_ODIHNA)
			DES.aplica(self["bareMici"], self.panza.goleste())

	def muta(self, x, y):
		for inst, x0, y0 in self.locuri:
			inst.move(ePoint(x0 + x, y0 + y))


class HdsEcranRadioSetari(Screen, ConfigListScreen):
	"""Radio screen settings (Menu > Audio > Radio screen and OK held on the radio screen). Only with arrows and
	OK: OK opens the selection list or toggles Yes/No. The selection is seen immediately
	on the radio screen. Green saves, Red resets values from opening, and EXIT asks about unsaved changes.

	Rows have two elements (label, element): ConfigList.selectionChanged calls onSelectionChanged only for two-item
	rows, so the setting name is found from the element (self._nume), not from a third field."""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = ["HdsEcranRadioSetari"]
		self.skin = _skin(SKIN_SETARI)
		self.setTitle(_("Ecranul radio"))
		self.setari = S.initConfig()
		ConfigListScreen.__init__(self, [], session=session, on_change=self._aplica)
		self["descriere"] = Label(u"")
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.ok,
			"cancel": self.iesire,
			"red": self.anuleaza,
			"green": self.salveaza,
		}, -2)
		self._nume = {}
		self._initiale = {}
		lista = []
		for n in S.ORDINE:
			element = S.element(n, self.setari)
			self._nume[id(element)] = n
			self._initiale[n] = element.value
			lista.append(getConfigListEntry(_(S.ETICHETE[n]), element))
		self["config"].list = lista
		self["config"].l.setList(lista)
		self["config"].onSelectionChanged.append(self._descriere)
		self.onLayoutFinish.append(self._descriere)

	def _numeRand(self, rand):
		return self._nume.get(id(rand[1])) if rand else None

	def _descriere(self):
		n = self._numeRand(self["config"].getCurrent())
		self["descriere"].setText(_(S.DESCRIERI[n]) if n in S.DESCRIERI else u"")

	def ok(self):
		rand = self["config"].getCurrent()
		n = self._numeRand(rand)
		if n is None:
			return
		element = rand[1]
		if n in S.DA_NU:
			element.value = not element.value
			self._pune(element)
			return
		alegeri = [(_(descriere), valoare) for valoare, descriere in element.choices.choices]
		valori = [v for d, v in alegeri]
		from Screens.ChoiceBox import ChoiceBox
		self._element = element
		self.session.openWithCallback(self._ales, ChoiceBox, title=rand[0], list=alegeri,
			selection=valori.index(element.value) if element.value in valori else 0)

	def _ales(self, ales):
		element = getattr(self, "_element", None)
		self._element = None
		if ales is None or element is None:
			return
		element.value = ales[1]
		self._pune(element)

	def _pune(self, element):
		"""Selection remains in settings (in memory) and is seen immediately on the radio screen."""
		self["config"].invalidateCurrent()
		self._aplica()

	def _aplica(self):
		leg = legatura()
		if leg is not None:
			leg.setariSchimbate()

	def salveaza(self):
		"""Exit: settings file is written once, only if something has changed."""
		schimbat = self._schimbat()
		if schimbat:
			for rand in self["config"].list:
				rand[1].save()
			configfile.save()
		self.close(schimbat)

	def anuleaza(self):
		for rand in self["config"].list:
			n = self._numeRand(rand)
			if n is not None and rand[1].value != self._initiale.get(n):
				rand[1].value = self._initiale[n]
				rand[1].save()
		self._aplica()
		self.close(False)

	def iesire(self):
		if not self._schimbat():
			self.close(False)
			return
		from Screens.MessageBox import MessageBox
		self.session.openWithCallback(self._confirmaIesire, MessageBox,
			_("Really close without saving settings?"))

	def _schimbat(self):
		return any(rand[1].value != self._initiale.get(self._numeRand(rand))
			for rand in self["config"].list)

	def _confirmaIesire(self, renunta):
		if renunta:
			self.anuleaza()


# ---------------------------------------------------------------- keys (used by Screens/InfoBar.py)


class HartaRadio(ActionMap):
	"""Radio screen keymap: actions it doesn't have leave the key further without anything in the log
	(ActionMap would write “unknown action ... typo in keymap?” for every key of common contexts)."""

	def action(self, context, action):
		if action not in self.actions:
			return 0
		return ActionMap.action(self, context, action)


# map contexts: bar ones (OK and EXIT, arrows and lists), colored keys (YELLOW / BLUE on press), bar
# extensions (BLUE on release, stopped after a blue press caught here) and audio tracks (YELLOW on
# release on Viper remote, stopped after a yellow press caught here; AUDIO key actions are not in the map)
CONTEXTE_TASTE = ["InfobarShowHideActions", "InfobarChannelSelection", "ColorActions", "InfobarExtensions",
	"InfobarAudioSelectionActions"]

# EXIT on radio screen, first asking a plugin that started the station (0.7.4, forum 588 #1914): each function in the list is
# called without arguments; True = key is taken (Online Radio: station started from plugin over a TV channel stops and returns to
# the previous TV channel, instead of the black screen with audio). False or an error: next one, then EXIT as before.
LA_EXIT = []


def actiuniHarta(leg):
	"""Radio screen map actions (Screens/InfoBar.py binds them with priority -1, before bar maps)."""
	return {
		"toggleShow": leg.okBara,
		"hide": leg.iesire,
		"zapUp": leg.zapAnterior,
		"zapDown": leg.zapUrmator,
		"switchChannelUp": leg.listaSus,
		"switchChannelDown": leg.listaJos,
		"openServiceList": leg.listaRadio,
		"yellow": leg.tastaGalbena,
		"green": leg.tastaVerde,
		"blue": leg.tastaAlbastra,
		"extensions": leg.faraExtensii,
		"audioSelection": leg.faraPisteAudio,
	}
# OK and ENTER (linux/input.h) for global listener; flags eRCKey: 0 press, 1 release
TASTE_OK = (352, 28)
STEAG_APASAT = 0
STEAG_ELIBERAT = 1
OK_LUNG_MS = 700


# ---------------------------------------------------------------- link with the bar


class LegaturaRadio(object):
	"""Makes and holds radio windows, tracks service, starts and stops analyzer, draws frames and responds
	to keys coming through the map from InfoBar."""

	def __init__(self, infobar):
		self.infobar = infobar
		self.session = infobar.session
		S.initConfig()
		self.radio = False            # a radio station is running (and screen is turned on from settings)
		self.numai_sunet = False      # a TV channel is running that sends audio only (radio is then also True)
		self.ascuns_de_om = False     # EXIT: hidden until next station or until OK
		self.vizibil = False
		self.in_odihna = False
		self.ultima_tasta = time.time()
		self.tasta_legata = False
		self.analizor = None
		self.analiza_pid = None
		self.analiza_nevazuta_de = None
		self.cerere_web = 0.0
		self.fisier_proba = None      # emulator and probes: audio from a file, not from the demuxer
		self.d = {}
		self.epg_la = 0.0
		self.pas_ardere = 0
		self.mutat_la = time.time()
		self.pas_odihna = 0
		self.odihna_la = 0.0
		self.fara_date_desenat = True
		self._ok_lung = False
		self._ok_armat = False
		self.fara_pid = False
		self._harta = None
		self.mesaj_aratat = False
		self.imagine_aratata = False  # DAB station image is seen next to bars (bars remain drawn) compact
		# layout: current station, when it started, if it sent program or radio text; what was seen at a station is
		# remembered (in memory), so at the next start it begins directly with the appropriate layout
		self.asezare_ref = None
		self.post_pornit_la = 0.0
		self.date_vazute = False
		self.asezari = {}
		self.sigle = {}
		self.ecran = self.session.instantiateDialog(HdsEcranRadio, self)
		self.odihna = self.session.instantiateDialog(HdsEcranRadioOdihna, self)
		self.tCadru = eTimer()
		self.tCadru.callback.append(self._cadru)
		self.tSecunda = eTimer()
		self.tSecunda.callback.append(self._secunda)
		self.tAnaliza = eTimer()
		self.tAnaliza.callback.append(self._pornesteAnaliza)
		self.tSfarsit = eTimer()
		self.tSfarsit.callback.append(self._dupaSfarsit)
		self.tOkLung = eTimer()
		self.tOkLung.callback.append(self._okTinut)
		self.tOkScurt = eTimer()
		self.tOkScurt.callback.append(self._okScurt)
		self.flux_cazut = False
		self.tAnunt = eTimer()
		self.tAnunt.callback.append(self._ascundeAnunt)
		self.tSalvare = eTimer()
		self.tSalvare.callback.append(self._salveazaSetari)
		self.albastru_apasat = False
		self.galben_apasat = False
		# level label: 30 on 1920x1080, multiplied by screen size and HD font Satelit under a skin with another resolution
		# (skin.factorHds, skin.fontHds), then with Text Size (Components/HdsMarireText: font is set from code); with
		# HDSatelit on 1920x1080 at 100 % it remains Regular 30
		try:
			import skin
			sf = skin.factorHds()[2]
		except Exception:
			sf = 1.0
		try:
			self.font_nivel = MT.fontCod("Regular", max(1, int(round(30 * sf))))
		except Exception:
			self.font_nivel = None
		# radio text and track: only after messages announced by the RDS decoder for the running service
		try:
			from Components import HdsRdsText
			HdsRdsText.urmareste(self.session.nav)
		except Exception as e:
			_jurnal("paza textului RDS: %s" % e)
		_LEGATURA[0] = self

	def legaHarta(self, harta):
		self._harta = harta
		self._harta.setEnabled(False)

	def inchide(self):
		"""Closes windows and bar clocks that are ending."""
		self.radio = False
		self.ascunde()
		self._opresteAnaliza()
		for ceas in (self.tCadru, self.tSecunda, self.tAnaliza, self.tSfarsit, self.tOkLung,
				self.tOkScurt, self.tAnunt, self.tSalvare):
			ceas.stop()
		self._hartaActiva(False)
		if _LEGATURA[0] is self:
			_LEGATURA[0] = None
		sterge = getattr(self.session, "deleteDialog", None)
		if sterge is not None:
			sterge(self.ecran)
			sterge(self.odihna)

	# ---- state

	def pornit(self):
		if self.numai_sunet:
			return S.numai_sunet_radio()
		return S.ecran_pornit()

	def _hartaActiva(self, da):
		if self._harta is not None:
			self._harta.setEnabled(bool(da))

	def _inFata(self):
		return self.session.current_dialog is self.infobar

	def _barPrincipala(self):
		"""Playback owner also includes plugins without InfoBarBase."""
		from Components.HdsRadioMeniu import bara_radio_proprietara, LegaturaRadioLenesa
		leg = getattr(self.infobar, "hdsRadio", None)
		if isinstance(leg, LegaturaRadioLenesa):
			return leg.proprietar()
		return bara_radio_proprietara(self.infobar)

	def refRadioCurenta(self):
		"""Reference text of the radio station currently running on the bar, or None (TV channel, file, nothing)."""
		try:
			ref, ref_text = RD.ref_curenta(self.session)
			service = self.session.nav.getCurrentService()
		except Exception:
			return None
		if ref_text and RD.este_post_radio(service, ref_text):
			return ref_text
		return None

	def _inStandby(self):
		try:
			from Screens.Standby import inStandby
			return inStandby is not None
		except Exception:
			return False

	# ---- service events
	# ServiceEventTracker call listeners in turn, without try: an exception here would leave those registered after
	# the radio window without an event, so each event is caught and a line is written to the log.

	def laStart(self):
		try:
			self._laStart()
		except Exception as e:
			_jurnal("evStart: %s: %s" % (type(e).__name__, e))

	def _laStart(self):
		self.flux_cazut = False
		self.numai_sunet = False
		self.tSfarsit.stop()
		ref, ref_text = RD.ref_curenta(self.session)
		try:
			service = self.session.nav.getCurrentService()
		except Exception:
			service = None
		radio = bool(ref_text) and self._barPrincipala() and RD.este_post_radio(service, ref_text)
		self._opresteAnaliza()
		self.tAnunt.stop()
		self.ecran["anunt"].hide()
		self.radio = radio
		self.ascuns_de_om = False
		self.analiza_pid = None
		self.fara_pid = False
		if not radio:
			self.ascunde()
			self._hartaActiva(False)
			return
		self.d = {}
		self.epg_la = 0.0
		self.asezare_ref = ref_text
		self.post_pornit_la = time.time()
		self.date_vazute = False
		cunoscut = self.asezari.get(RD._cheie_ref(ref_text))
		if cunoscut is not None:
			self._aseaza(cunoscut)
		# PMT comes with evUpdatedInfo; if it doesn't come (file, stream), the analyzer starts anyway after a while.
		# Clock starts before drawing: state is “waiting”, so the previous station's bar panel is emptied now.
		self.tAnaliza.start(PORNIRE_ANALIZA_MS * 3, True)
		# with radio screen turned off in settings, keys remain the bar's, as before
		self._hartaActiva(self.pornit())
		if self.pornit():
			self.arata()
			self.actualizeaza(tot=True)

	def numaiSunet(self, da):
		"""Black screen tracker (Screens/HdsEcranNegru.py) found that this TV channel sends audio only (True) or that
		it is no longer so (False: image came, other channel, standby). A real radio station is not touched."""
		try:
			self._numaiSunet(bool(da))
		except Exception as e:
			_jurnal("canal numai cu sunet: %s: %s" % (type(e).__name__, e))

	def _numaiSunet(self, da):
		if da:
			if self.numai_sunet or (self.radio and not self.numai_sunet) or not self._barPrincipala():
				return
			ref_text = RD.ref_curenta(self.session)[1]
			if not ref_text:
				return
			_jurnal("canal numai cu sunet: ecranul radio %s" % ("da" if S.numai_sunet_radio() else "nu"))
			self.numai_sunet = True
			self.radio = True
			self.ascuns_de_om = False
			self.analiza_pid = None
			self.fara_pid = False
			self.d = {}
			self.epg_la = 0.0
			self.asezare_ref = ref_text
			self.post_pornit_la = time.time()
			self.date_vazute = False
			self._hartaActiva(False)
			if self.pornit():
				self.ecran.arataTasteViz(False)
				self.arata()
				self.actualizeaza(tot=True)
				self.tAnaliza.start(PORNIRE_ANALIZA_MS, True)
			return
		if not self.numai_sunet:
			return
		_jurnal("canal numai cu sunet: gata (imagine, alt canal sau oprit)")
		self.numai_sunet = False
		self.radio = False
		self.tAnaliza.stop()
		self._opresteAnaliza()
		self.ascunde()
		self._hartaActiva(False)

	def dupaListaRadio(self):
		"""Separate radio list closed (Screens/InfoBar.py, ChannelSelectionRadioClosed). State is reset only when it
		doesn't match the running service; otherwise the analyzer would start again and bars would flicker."""
		try:
			if self.numai_sunet:
				# TV channel with audio only: state is held by the black screen verdict (numaiSunet)
				return
			este = self.refRadioCurenta() is not None and self._barPrincipala()
			if este != self.radio:
				self._laStart()
			elif este and self.pornit() and not self.vizibil and not self.ascuns_de_om:
				self.arata()
				self.actualizeaza(tot=True)
		except Exception as e:
			_jurnal("lista radio inchisa: %s: %s" % (type(e).__name__, e))

	def laSfarsit(self):
		self._opresteAnaliza()
		self.tAnaliza.stop()
		self.tSfarsit.start(SFARSIT_MS, True)

	def _dupaSfarsit(self):
		# no new station in SFARSIT_MS (service stopped, standby): screen is hidden
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
		except Exception:
			ref = None
		if ref is None:
			self.radio = False
			self.ascunde()
			self._hartaActiva(False)

	def laEroareFlux(self):
		"""An internet station doesn't respond (evEOF, evUser+10, +12, +16 from servicemp3): it is said on screen, until the next station."""
		# OK in list on the same station starts it again (ChannelSelectionRadio.channelSelected); evStart deletes the mark
		self.flux_cazut = True
		try:
			if self.radio and self.vizibil and not self.in_odihna:
				ref_text = RD.ref_curenta(self.session)[1]
				campuri = ref_text.split(u":") if ref_text else []
				if len(campuri) > 10 and campuri[10]:
					self.tAnunt.stop()
					self.ecran.anunta(u"%s: %s" % (RD.text_nume(self.d or {}), _("Nu răspunde")))
		except Exception as e:
			_jurnal("eroarea fluxului: %s: %s" % (type(e).__name__, e))

	def laInfo(self):
		try:
			self._laInfo()
		except Exception as e:
			_jurnal("evUpdatedInfo: %s: %s" % (type(e).__name__, e))

	def _laInfo(self):
		if not self.radio:
			return
		self.actualizeaza(tot=True)
		try:
			pid = RD.pid_audio(self.session.nav.getCurrentService())
		except Exception:
			pid = -1
		if pid > 0 and pid != self.analiza_pid:
			self._opresteAnaliza()
			self.fara_pid = False
			self.tAnaliza.start(PORNIRE_ANALIZA_MS, True)

	def laEpg(self):
		try:
			if self.radio:
				self.epg_la = 0.0
				self.actualizeaza(tot=True)
		except Exception as e:
			_jurnal("evUpdatedEventInfo: %s: %s" % (type(e).__name__, e))

	def laRds(self):
		try:
			if self.radio and self.vizibil:
				self.actualizeaza(tot=False, rds=True)
		except Exception as e:
			_jurnal("RDS: %s: %s" % (type(e).__name__, e))

	# ---- aratare, ascundere, odihna

	def arata(self):
		if self._inStandby() or not self.pornit() or self.ascuns_de_om or not self._barPrincipala():
			return
		if not self.vizibil:
			self.vizibil = True
			self.in_odihna = False
			self.ultima_tasta = time.time()
			self.mutat_la = time.time()
			self.ecran.show()
			S.pune_vizibil(True, self.numai_sunet)
			self._legaTasta(True)
			self._rdsBara(False)
		self.tSecunda.start(MS_SECUNDA)
		self._planificaCadru()

	def ascunde(self):
		self._ok_armat = False
		self.tOkLung.stop()
		self.tAnunt.stop()
		self.albastru_apasat = False
		self.galben_apasat = False
		try:
			self.ecran["anunt"].hide()
		except Exception:
			pass
		if self.vizibil or self.in_odihna:
			self.vizibil = False
			self.in_odihna = False
			self.ecran.hide()
			self.odihna.hide()
			S.pune_vizibil(False)
			self._legaTasta(False)
			self._rdsBara(True)
			if self.ecran.panza is not None:
				self.ecran.panza.curata = True
		self.tCadru.stop()
		if not self._webActiv():
			self.tSecunda.stop()
			self._opresteAnaliza()

	def _rdsBara(self, arata):
		"""Bar radio text (RdsInfoDisplay, over image) would appear twice while the radio screen is visible."""
		rds = getattr(self.infobar, "rds_display", None)
		if rds is None:
			return
		if not arata:
			rds.hide()
		elif not getattr(self.infobar, "hdsListaRadioDeschisa", False):
			rds.show()

	def _legaTasta(self, da):
		if da and not self.tasta_legata:
			eActionMap.getInstance().bindAction('', -0x7FFFFFFF, self._tasta)
			self.tasta_legata = True
		elif not da and self.tasta_legata:
			eActionMap.getInstance().unbindAction('', self._tasta)
			self.tasta_legata = False

	def _tasta(self, tasta, steag):
		"""Any key: time is remembered (rest screen) and rest is exited. Key proceeds. OK on
		radio screen, with bar in front: press starts long press clock, release before it is short OK
		(radio list), clock reached end is held OK (options). Works with any keymap: doesn't need a
		context with long OK."""
		self.ultima_tasta = time.time()
		if self.in_odihna:
			self._iesiDinOdihna()
		if tasta in TASTE_OK:
			if steag == STEAG_APASAT:
				from Components.HdsTasteRapide import asezare_neutrino
				profil = asezare_neutrino() and self.infobar.hdsAsezarePrivitActiva()
				self._ok_armat = not profil and self.radio and not self.numai_sunet and self.vizibil and self.pornit() and self._inFata()
				self._ok_lung = False
				if self._ok_armat:
					self.tOkLung.start(OK_LUNG_MS, True)
			elif steag == STEAG_ELIBERAT and self._ok_armat:
				self._ok_armat = False
				self.tOkLung.stop()
				if not self._ok_lung:
					# outside key split: list opens after eActionMap finished with release
					self.tOkScurt.start(0, True)
		return 0

	def _intraInOdihna(self):
		self.in_odihna = True
		self.ecran.hide()
		self.pas_odihna = 0
		self.odihna_la = time.time()
		self._mutaOdihna()
		p = self.odihna.panza
		if p is not None:
			p.schimba(culori=[DES.intunecat(c, 0.55) for c in self._culori()])
			p.curata = True
		self.odihna.show()
		self._planificaCadru()

	def _iesiDinOdihna(self):
		self.in_odihna = False
		self.odihna.hide()
		if self.vizibil:
			if self.ecran.panza is not None:
				self.ecran.panza.curata = True
			self.ecran.show()
			self.actualizeaza(tot=True)
		self._planificaCadru()

	def _mutaOdihna(self):
		lat, inalt = _latime_ecran()
		bl, bi = self.odihna.bloc
		x, y = drum_odihna(self.pas_odihna, lat, inalt, bl, bi)
		self.odihna.muta(x, y)

	# ---- data on screen

	def analiza(self):
		"""Analyzer state and data (for web page), or None."""
		return self._analiza()

	def _analiza(self):
		if self.analizor is None:
			if not self.radio:
				return None
			if self.fara_pid:
				return {"stare": AN.STARE_FARA_DATE, "motiv": "serviciul nu are PID audio"}
			if self.tAnaliza.isActive():
				return {"stare": AN.STARE_ASTEAPTA, "motiv": ""}
			return None
		try:
			return self.analizor.descriere()
		except Exception:
			return None

	def actualizeaza(self, tot=True, rds=False):
		"""Data from HdsRadioDate on labels. tot=False: only signal, audio, and what passed from the show."""
		if not self.radio:
			return
		acum = time.time()
		try:
			if tot or not self.d or acum - self.epg_la >= EPG_S:
				self.d = RD.date(self.session, S.numar_epg(), self._analiza(), acum)
				self.epg_la = acum
			else:
				self.d = RD.rapid(self.d, self.session, self._analiza(), acum, cu_rds=rds)
		except Exception as e:
			_jurnal("date: %s" % e)
			return
		if not (self.vizibil or self.in_odihna):
			return
		d = self.d
		e = self.ecran
		self._asezarea(d, acum)
		nume = RD.text_nume(d)
		potriveste(e["nume"], nume)
		potriveste(e["detalii"], RD.text_detalii(d))
		e["data"].setText(self._data(acum))
		ep = d.get("epg")
		if ep is None:
			for n in ("acumEticheta", "acumOra", "acumTitlu", "ramas", "urmeazaEticheta") + tuple(
					"urmeaza%s%d" % (f, i) for f in ("Ora", "Titlu") for i in range(1, URMATOARE + 1)):
				e[n].hide()
			e["progres"].value = 0
			e.arataProgres(False)
			e["epgLipsa"].setText(_("Postul nu transmite programul emisiunilor."))
			e["epgLipsa"].show()
		else:
			e["epgLipsa"].hide()
			cur = ep.get("acum")
			if cur:
				e["acumEticheta"].show()
				e["acumOra"].setText(RD.ora(cur["inceput"]))
				potriveste(e["acumTitlu"], cur["titlu"])
				e["ramas"].setText(RD.text_ramas(cur))
				for n in ("acumOra", "acumTitlu", "ramas"):
					e[n].show()
				e["progres"].value = max(0, cur.get("progres", 0))
				e.arataProgres(cur.get("progres", -1) >= 0)
			else:
				for n in ("acumEticheta", "acumOra", "acumTitlu", "ramas"):
					e[n].hide()
				e["progres"].value = 0
				e.arataProgres(False)
			urm = ep.get("urmatoare") or []
			cate = S.numar_epg()
			if urm:
				e["urmeazaEticheta"].show()
			else:
				e["urmeazaEticheta"].hide()
			randuri_epg = min(len(urm), cate, URMATOARE)
			# time and title in separate labels, on the time and current show title columns
			for i in range(1, URMATOARE + 1):
				wo = e["urmeazaOra%d" % i]
				wt = e["urmeazaTitlu%d" % i]
				if i <= len(urm) and i <= cate:
					wo.setText(RD.ora(urm[i - 1]["inceput"]))
					potriveste(wt, urm[i - 1]["titlu"])
					wo.show()
					wt.show()
				else:
					wo.hide()
					wt.hide()
		# track and radio text: full, on one or two lines (randuriText), radio text below track, bars below
		# them; with fewer upcoming shows than skin rows, texts move up below the last shown
		if ep is None:
			randuri_epg = 0
		urcare = (URMATOARE - randuri_epg) * e.pasUrmatoare()
		r = d.get("rds") or {}
		if r.get("piesa"):
			e.randuriText("piesa", r["piesa"])
			e["piesaEticheta"].show()
			e["piesa"].show()
		else:
			e["piesaEticheta"].hide()
			e["piesa"].hide()
		text = r.get("text") or u""
		if r.get("rass"):
			text = (text + u"  (RaSS)") if text else _("Postul transmite pagini RaSS.")
		if text and text != r.get("piesa"):
			e.randuriText("radiotext", text)
			e["radiotext"].show()
		else:
			text = u""
			e["radiotext"].hide()
		e.aseazaRds(bool(r.get("piesa")), bool(text), urcare)
		# bottom rows word-wrapped (long texts in some languages exceed the box); an empty row leaves
		# space for the row below it. Signal row is laid out (groups, text width) before writing text.
		sunet = RD.text_sunet(d)
		transponder = RD.text_transponder(d)
		potriveste(e["sunet"], sunet)
		potriveste(e["transponder"], transponder)
		potriveste(e["satelit"], RD.text_satelit(d))
		slab = RD.semnal_slab(d)
		e["semnal"].setVisible(not slab)
		e["semnalSlab"].setVisible(slab)
		e.arataSemnal(*RD.procente_semnal(d))
		e.randuriJos(not sunet, not transponder)
		potriveste(e["semnal" if not slab else "semnalSlab"], RD.text_semnal(d))
		self.imagine_aratata = e.arataImagine(r.get("imagine") or u"")
		self._mesajBare(d.get("analiza"))
		o = self.odihna
		potriveste(o["odihnaNume"], nume)
		o.randuriText("odihnaPiesa", r.get("piesa") or text or u"")

	def _asezarea(self, d, acum):
		"""Compact layout (no program and no radio text) and logo position, based on station data. Layout changes
		at most twice per station: after ASTEPTARE_DATE_S without data it shrinks, and when data comes it stretches
		and stays that way until another station (radio text coming and going doesn't move bars)."""
		r = d.get("rds") or {}
		are_date = bool(d.get("epg")) or bool(r.get("text") or r.get("piesa") or r.get("rass"))
		cheie = RD._cheie_ref(d.get("ref") or u"")
		if are_date:
			self.date_vazute = True
		if self.date_vazute:
			self._aseaza(False, cheie)
		elif acum - self.post_pornit_la >= ASTEPTARE_DATE_S:
			self._aseaza(True, cheie)
		# for a stream, logo can come from the internet after the station started: it is searched until it appears
		este_flux = len((d.get("ref") or u"").split(u":")) > 10 and bool((d.get("ref") or u"").split(u":")[10])
		if cheie and (cheie not in self.sigle or (este_flux and self.sigle.get(cheie) is False)):
			if len(self.sigle) > 500:
				self.sigle.clear()
			are = self._areSigla(d.get("ref"))
			if are and self.sigle.get(cheie) is False:
				r = self.ecran._sigla()
				if r is not None:
					r.changed((r.CHANGED_ALL,))
			self.sigle[cheie] = are
		self.ecran.aseazaFaraSigla(self.sigle.get(cheie) is False)

	def _aseaza(self, strans, cheie=None):
		if cheie:
			if len(self.asezari) > 500:
				self.asezari.clear()
			self.asezari[cheie] = bool(strans)
		if self.ecran.aseazaStrans(strans):
			self.fara_date_desenat = True
			self.mesaj_aratat = None      # bar messages are written again in the new place

	def _areSigla(self, ref_text):
		"""True / False if the station has a logo on disk; None when it cannot be found (then box remains)."""
		try:
			from Tools.PiconResolver import cauta_sigla, sigle_pornite
		except Exception:
			return None
		try:
			# with logos turned off in settings, Picon shows nothing, and the box would remain empty
			return sigle_pornite() and bool(cauta_sigla(ref_text or ""))
		except Exception:
			return None

	def _data(self, acum):
		zile = (_("Monday"), _("Tuesday"), _("Wednesday"), _("Thursday"), _("Friday"), _("Saturday"), _("Sunday"))
		t = time.localtime(acum)
		return u"%s, %s" % (zile[t.tm_wday], time.strftime("%d.%m.%Y", t))

	# states in which bars cannot be shown at all (not “waiting”: then bars come in a few moments and the key row would
	# flicker at every station)
	STARI_FARA_BARE = (AN.STARE_FARA_BARE, AN.STARE_ALTUL, AN.STARE_FARA_DATE, "aac-fara-bare")

	def _mesajBare(self, analiza):
		e = self.ecran
		fel = S.valoare("vizualizator")
		text = RD.text_bare(analiza, fel)
		stare = (analiza or {}).get("stare")
		e.arataTasteViz(stare not in self.STARI_FARA_BARE)
		if text and stare != AN.STARE_BARE:
			e["mesajBare"].setText(text)
			e["mesajBare"].show()
			self.mesaj_aratat = True
			if not self.fara_date_desenat and e.panza is not None:
				try:
					DES.aplica(e["bare"], e.panza.goleste())
				except Exception as ex:
					_jurnal("desen: %s" % ex)
				self.fara_date_desenat = True
		else:
			self._ascundeMesajBare()

	def _ascundeMesajBare(self):
		if self.mesaj_aratat is not False:
			self.ecran["mesajBare"].hide()
			self.mesaj_aratat = False

	# ---- clocks

	def _culori(self):
		return DES.tema(S.valoare("culori"))

	def _planificaCadru(self):
		if not (self.vizibil or self.in_odihna):
			self.tCadru.stop()
			return
		if not self._inFata() and not self.in_odihna:
			self.tCadru.start(MS_ASTEPTARE, True)
			return
		fps = CADRE_ODIHNA if self.in_odihna else S.numar_cadre()
		self.tCadru.start(int(1000 / fps), True)

	def _cadru(self):
		try:
			self._deseneaza()
		except Exception as e:
			_jurnal("cadru: %s" % e)
		self._planificaCadru()

	def _deseneaza(self):
		an = self.analizor
		if an is None or an.stare != AN.STARE_MP2:
			return
		if self.in_odihna:
			p = self.odihna.panza
			sursa = self.odihna["bareMici"]
			fel = "bare"
		else:
			if not self._inFata():
				return
			p = self.ecran.panza
			sursa = self.ecran["bare"]
			fel = S.valoare("vizualizator")
			if p is not None:
				p.schimba(fel=fel, culori=self._culori())
		if p is None or fel == "oprit":
			return
		fps = CADRE_ODIHNA if self.in_odihna else S.numar_cadre()
		nivele = an.nivele(1.5 / fps)
		if nivele is None:
			return
		info = an.flux.info
		ops = p.cadru(nivele, S.numar_bare() if not self.in_odihna else 12, time.time(), info.get("esantionare", 48000),
			font=self.font_nivel)
		if ops:
			DES.aplica(sursa, ops)
			self.fara_date_desenat = False
			# “Reading station audio...” does not remain over the first bars until the next second
			if not self.in_odihna:
				self._ascundeMesajBare()

	def _secunda(self):
		try:
			self._pasSecunda()
		except Exception as e:
			_jurnal("secunda: %s" % e)

	def _pasSecunda(self):
		acum = time.time()
		if not self._barPrincipala():
			# A player can reuse the current service without emitting evStart.
			self.ascunde()
			self._opresteAnaliza()
			self._hartaActiva(False)
			return
		if self._inStandby():
			self.ascunde()
			return
		if self.radio and (self.vizibil or self._webActiv()):
			self.actualizeaza(tot=False)
		self._pazaAnaliza(acum)
		if not self.vizibil:
			if not self._webActiv():
				self.tSecunda.stop()
			return
		# at receiver startup on radio, bar shows radio text after the radio screen has been shown
		self._rdsBara(False)
		minute = S.minute_odihna()
		if not self.in_odihna and minute and self._inFata() and acum - self.ultima_tasta >= minute * 60:
			self._intraInOdihna()
		if self.in_odihna and acum - self.odihna_la >= ODIHNA_PAS_S:
			self.odihna_la = acum
			self.pas_odihna += 1
			self._mutaOdihna()
		if not self.in_odihna and acum - self.mutat_la >= MUTARE_S:
			self.mutat_la = acum
			self.pas_ardere += 1
			self.ecran.muta(self.pas_ardere)
		if not self.tCadru.isActive():
			self._planificaCadru()

	# ---- analyzer

	def _webActiv(self):
		return time.time() - self.cerere_web < WEB_S

	def cerereWeb(self):
		"""Web page requested bands: analyzer runs for another WEB_S seconds, even if the screen is not visible."""
		self.cerere_web = time.time()
		if self.radio and self.analizor is None and not self.tAnaliza.isActive():
			self.tAnaliza.start(10, True)
		if not self.tSecunda.isActive():
			self.tSecunda.start(MS_SECUNDA)

	def _trebuieAnaliza(self):
		if not self.radio or not self._barPrincipala():
			return False
		if self._webActiv():
			return True
		if not (self.vizibil or self.in_odihna):
			return False
		if S.valoare("vizualizator") == "oprit" and not self.in_odihna:
			return False
		return True

	def _pazaAnaliza(self, acum):
		# audio track changed with AUDIO: selectAudioStream (lib/service/servicedvb.cpp) changes sAudioPID without
		# any event, so PID is compared here, once per second, while analyzer runs (a getInfo, nothing heavy)
		if self.analizor is not None and not self.fisier_proba and self.analiza_pid and self.analiza_pid > 0:
			try:
				pid = RD.pid_audio(self.session.nav.getCurrentService())
			except Exception:
				pid = -1
			if pid > 0 and pid != self.analiza_pid:
				_jurnal("pista audio noua: PID 0x%X" % pid)
				self._opresteAnaliza()
				self.fara_pid = False
				self.tAnaliza.start(PORNIRE_ANALIZA_MS, True)
				return
		if self._trebuieAnaliza() and (self._inFata() or self.in_odihna or self._webActiv()):
			self.analiza_nevazuta_de = None
			if self.analizor is None and not self.tAnaliza.isActive():
				self.tAnaliza.start(10, True)
			return
		if self.analizor is None:
			return
		if self.analiza_nevazuta_de is None:
			self.analiza_nevazuta_de = acum
		elif acum - self.analiza_nevazuta_de >= OPRIRE_ANALIZA_S:
			self._opresteAnaliza()

	def _pornesteAnaliza(self):
		if not self._trebuieAnaliza() or self.analizor is not None:
			return
		try:
			service = self.session.nav.getCurrentService()
		except Exception:
			service = None
		releu = None
		if not self.fisier_proba and service is not None:
			# DAB+ station / DVB-T2 program via local relay (type 1 with http source): audio passes through playback
			# demuxer, where frontend filter receives nothing; bars read the same stream from the relay
			ref_text = RD.ref_curenta(self.session)[1]
			campuri = ref_text.split(u":") if ref_text else []
			if len(campuri) > 10 and AN.adresa_releu(campuri[10]) is not None:
				releu = campuri[10]
		if self.fisier_proba:
			sursa = AN.SursaFisier(self.fisier_proba)
			pid = -2
		elif releu is not None:
			# PID of chosen track, when PMT has come; otherwise first PID with audio from stream
			pid = RD.pid_audio(service)
			sursa = AN.SursaHttp(releu, pid if pid > 0 else None)
			_jurnal("barele din fluxul releului %s (PID %s)" % (AN.adresa_releu(releu)[2], ("0x%X" % pid) if pid > 0
				else "din flux"))
		elif service is not None and RD.adresa_publica(RD.ref_curenta(self.session)[1]):
			self.analiza_pid = None
			self.fara_pid = False
			self.analiza_nevazuta_de = None
			self.analizor = AN.AnalizorOnline(service)
			self.analizor.porneste()
			self._analizor_vechi = None
			self.fara_date_desenat = False
			return
		else:
			pid = RD.pid_audio(service) if service is not None else -1
			if pid <= 0:
				self.analiza_pid = None
				self.fara_pid = True
				self._mesajBare(self._analiza())
				return
			# service demuxer, when image provides it (getStreamingData); on another, the same PID can be another station's.
			# Only without it is demux0 and the demuxer with the tuner number attempted.
			demux = RD.demux_serviciu(service)
			if demux is not None:
				cai = [AN.DEMUX % (0, demux)]
			else:
				tuner = RD.numar_tuner(service)
				cai = [AN.DEMUX % (0, 0)]
				if tuner > 0:
					cai.append(AN.DEMUX % (0, tuner))
			sursa = AN.SursaDemux(pid, cai)
		self.analiza_pid = pid
		self.fara_pid = False
		self.analiza_nevazuta_de = None
		self.analizor = AN.Analizor(sursa)
		self.analizor.porneste(inainte=getattr(self, "_analizor_vechi", None))
		self._analizor_vechi = None
		self.fara_date_desenat = False

	def _opresteAnaliza(self):
		if self.analizor is not None:
			self.analizor.opreste()
			self._analizor_vechi = self.analizor
			self.analizor = None
		self.analiza_nevazuta_de = None

	def analizaDinFisier(self, cale):
		"""For emulator and probes: bars from file `cale` (TS or PES), not from demuxer."""
		self.fisier_proba = cale
		self._opresteAnaliza()
		self.tAnaliza.start(10, True)

	# ---- keys (from HartaRadio, Screens/InfoBar.py)

	def okBara(self):
		"""OK from bar map (toggleShow, on press). When global listener saw the press, OK is decided on release
		(short = list, held = options) and the press no longer reaches the bar; otherwise OK works immediately."""
		if self._ok_armat:
			return 1
		return self.ok()

	def _okTinut(self):
		if self._ok_armat:
			self._ok_lung = True
			self.optiuni()

	def _okScurt(self):
		self.ok()

	def ok(self):
		if not self.radio or self.numai_sunet or not self.pornit():
			return 0
		if self.ascuns_de_om or not self.vizibil:
			self.ascuns_de_om = False
			self.arata()
			self.actualizeaza(tot=True)
			return 1
		self.lista()
		return 1

	def iesire(self):
		inchide_pip = getattr(self.infobar, "hdsInchidePipLaIesire", None)
		if inchide_pip is not None and inchide_pip():
			return 1
		if getattr(self.infobar, "shown", False):
			return 0              # bar is open: EXIT closes it, as usual
		if self.radio and not self.numai_sunet:
			for f in list(LA_EXIT):
				try:
					if f():
						return 1
				except Exception as e:
					_jurnal("EXIT, functia unui plugin: %s: %s" % (type(e).__name__, e))
		if self.vizibil:
			self.ascuns_de_om = True
			self.ascunde()
			return 1
		return 0

	def okDinLista(self):
		"""OK on a radio station in channel list (Screens/ChannelSelection.py): radio screen full screen, even if it had been
		hidden with EXIT. A new station comes with evStart (laStart shows it); on the station already running it is shown here."""
		try:
			lista = getattr(self.infobar, "servicelist", None)
			if self.session.current_dialog is lista and getattr(lista, "mode", -1) == 0:
				self.infobar._hdsRadioListaExplicita = None
			self.ascuns_de_om = False
			if self.radio and self.pornit() and not self.vizibil:
				self.arata()
				self.actualizeaza(tot=True)
		except Exception as e:
			_jurnal("OK din lista: %s: %s" % (type(e).__name__, e))

	# ---- YELLOW / BLUE: next visualization and colors

	def _tastaColorata(self):
		"""Colored keys are the radio screen's only while it is visible and the bar is the front window."""
		return bool(S.valoare("taste_colorate") and self.radio and self.pornit() and self.vizibil and self._inFata())

	def tastaGalbena(self):
		if not self._tastaColorata():
			self.galben_apasat = False
			return 0
		self.galben_apasat = True
		self.schimbaAlegerea("vizualizator")
		return 1

	def tastaAlbastra(self):
		if not self._tastaColorata():
			self.albastru_apasat = False
			return 0
		self.albastru_apasat = True
		self.schimbaAlegerea("culori")
		return 1

	def tastaVerde(self):
		"""GREEN on radio screen: equalizer (Screens/HdsEgalizator.py), opened over the radio screen."""
		if not self._tastaColorata():
			return 0
		self.egalizator()
		return 1

	def egalizator(self):
		from Screens.HdsEgalizator import HdsEgalizator
		self.session.open(HdsEgalizator)

	def faraExtensii(self):
		"""Blue release (InfobarExtensions “extensions”, on release) no longer opens extensions after
		its press changed colors."""
		if self.albastru_apasat:
			self.albastru_apasat = False
			return 1
		return 0

	def faraPisteAudio(self):
		"""Yellow release on Viper remote (InfobarAudioSelectionActions “audioSelection”, on release) no longer
		opens audio tracks after its press changed visualization. A release without the press caught here (TV
		channel, radio screen hidden, other screen in front) proceeds, to audio tracks, as before."""
		if self.galben_apasat:
			self.galben_apasat = False
			return 1
		return 0

	def schimbaAlegerea(self, nume, valoare=None):
		"""Next choice (or `valoare`) for setting `nume` ("viewer", "colors"), applied immediately and announced over
		the bar. The setting is stored in memory; the settings file is written once, at SALVARE_MS after the last
		change (not on every press). -> new value."""
		element = getattr(S.initConfig(), nume)
		noua = valoare if valoare is not None else S.urmatoarea(nume, element.value)
		if element.value != noua:
			element.value = noua
			element.save()
			self.tSalvare.start(SALVARE_MS, True)
		self.setariSchimbate()
		if self.vizibil and not self.in_odihna:
			self.ecran.anunta(_(S.TITLURI_ALEGERE[nume]) % _(S.text_alegere(nume, noua)))
			self.tAnunt.start(ANUNT_MS, True)
		return noua

	def _ascundeAnunt(self):
		self.ecran["anunt"].hide()

	def _salveazaSetari(self):
		try:
			configfile.save()
		except Exception as e:
			_jurnal("setarile: %s" % e)

	def _listaPeRadio(self):
		lista = getattr(self.infobar, "servicelist", None)
		return lista is not None and getattr(lista, "mode", 0) == 1

	def zapUrmator(self):
		return self._zap(1)

	def zapAnterior(self):
		return self._zap(-1)

	def _zap(self, directie):
		if not self.radio:
			return 0
		if self._listaPeRadio():
			return 0              # bar list is in radio mode: standard zapUp / zapDown
		ref, ref_text = RD.ref_curenta(self.session)
		nou = RD.vecin(ref_text, directie)
		if nou is None:
			# no radio list selected yet (radio started from web or digits): key does nothing; leaving the bar would change
			# the channel from the TV list
			return 1
		if self.session.nav.playService(nou) != 1:
			retine = getattr(getattr(self.infobar, "servicelist", None), "hdsIstoricRadio", None)
			if retine:
				retine(nou)
		try:
			config.radio.lastservice.value = nou.toString()
			config.radio.lastservice.save()
		except Exception:
			pass
		return 1

	def listaSus(self):
		return self._sageata(True)

	def listaJos(self):
		return self._sageata(False)

	def _sageata(self, sus):
		"""UP and DOWN arrows in radio, following the "Up and down arrows when watching" setting (Components/HdsSageti.py,
		same rule as TV bar): radio list, TV channel list (InfoBar.showTv: previous TV channel and TV list) or next
		(UP) and previous (DOWN) station. In common list mode, radio does this via InfoBarChannelSelection."""
		if not self.radio or self._listaPeRadio():
			return 0
		from Components.HdsSageti import sageata
		from Components.HdsTasteRapide import asezare_neutrino
		profil = asezare_neutrino() and self.infobar.hdsAsezarePrivitActiva()
		fel = "zap" if profil else sageata(sus)
		if fel == "zap_invers":
			return self._zap(-1 if sus else 1)
		if fel == "zap":
			return self._zap(1 if sus else -1)
		origine = getattr(self.infobar, "_hdsListaOrigineAudio", None)
		if fel == "current" and origine is not None and origine(sus):
			return 1
		if fel in ("current", "radio"):
			alege = getattr(self.infobar, "_hdsAlegeListaRadioAudio", None)
			if fel == "radio" and alege is not None:
				alege()
			return self.listaRadio()
		arata_tv = getattr(self.infobar, "showTv", None)
		if arata_tv is None:
			return 0
		arata_tv()
		return 1

	def listaRadio(self):
		"""Radio list (and the key that opens the list, openServiceList), regardless of arrow settings."""
		if not self.radio or self._listaPeRadio():
			return 0
		self.lista()
		return 1

	def lista(self):
		"""Channel list in radio: common list (TV / Radio) or, with "separate radio mode" off, the radio list."""
		ib = self.infobar
		origine = getattr(ib, "_hdsListaOrigineAudio", None)
		if origine is not None and origine():
			return
		# both lists start at config.radio.lastservice (separate list starts or stops the service if empty;
		# common list zaps to it if it differs): the currently playing station (started from web, search,
		# or digits) becomes the last station, so it stays on.
		ref_radio = self.refRadioCurenta()
		if ref_radio and config.radio.lastservice.value != ref_radio:
			config.radio.lastservice.value = ref_radio
			config.radio.lastservice.save()
		if config.usage.e1like_radio_mode.value:
			ib.showRadioChannelList(True)
		else:
			ib.showRadio()

	def optiuni(self):
		"""OK held: radio screen options. Rows contain only the name (current choice is selected in the list
		that opens), to fit any language."""
		from Screens.ChoiceBox import ChoiceBox
		lista = [
			(_("Vizualizatorul"), "viz"),
			(_("Culorile"), "cul"),
			(_("Egalizator"), "egal"),
		]
		if (self.d or {}).get("epg"):
			lista.append((_("Programul postului"), "program"))
		lista += [
			(_("Setările ecranului radio"), "setari"),
			(_("Ascunde ecranul radio"), "ascunde"),
		]
		self.session.openWithCallback(self._optiune, ChoiceBox, title=_("Ecranul radio"), list=lista)

	def _program(self):
		"""Program guide for the current station (EPG of a single bar station)."""
		ib = self.infobar
		for nume in ("openSingleServiceEPG", "openEventView"):
			f = getattr(ib, nume, None)
			if f is not None:
				try:
					f()
					return
				except Exception as e:
					_jurnal("programul postului: %s" % e)

	def _optiune(self, ales):
		if not ales:
			return
		from Screens.ChoiceBox import ChoiceBox
		if ales[1] == "viz":
			alegeri = [(_(t), v) for v, t in S.VIZUALIZATOARE]
			valori = [v for t, v in alegeri]
			cur = S.valoare("vizualizator")
			self.session.openWithCallback(lambda r: self._pune("vizualizator", r), ChoiceBox, title=_("Vizualizatorul"),
				list=alegeri, selection=valori.index(cur) if cur in valori else 0)
		elif ales[1] == "cul":
			alegeri = [(_(t), v) for v, t in S.CULORI]
			valori = [v for t, v in alegeri]
			cur = S.valoare("culori")
			self.session.openWithCallback(lambda r: self._pune("culori", r), ChoiceBox, title=_("Culorile"),
				list=alegeri, selection=valori.index(cur) if cur in valori else 0)
		elif ales[1] == "egal":
			self.egalizator()
		elif ales[1] == "program":
			self._program()
		elif ales[1] == "setari":
			self.session.openWithCallback(lambda *a: self.setariSchimbate(), HdsEcranRadioSetari)
		elif ales[1] == "ascunde":
			self.ascuns_de_om = True
			self.ascunde()

	def _pune(self, nume, ales):
		if not ales:
			return
		if nume in S.TASTE_ALEGERI:
			# same path as YELLOW / BLUE (choice name appears over the bar); selected from list, written immediately.
			self.schimbaAlegerea(nume, ales[1])
			self.tSalvare.stop()
			self._salveazaSetari()
			return
		element = getattr(S.initConfig(), nume)
		if element.value != ales[1]:
			element.value = ales[1]
			element.save()
			configfile.save()
		self.setariSchimbate()

	def setariSchimbate(self):
		"""Settings changed (from web or settings screen): screen, keys, and analyzer following them."""
		self._hartaActiva(self.radio and not self.numai_sunet and self.pornit())
		if not self.radio:
			return
		if not self.pornit():
			self.ascunde()
			return
		if self.ecran.panza is not None:
			self.ecran.panza.curata = True
			# "Off": drawing stops (_draw exits), so the canvas is cleared now, once; otherwise, the last frame would
			# remain on screen, frozen.
			if S.valoare("vizualizator") == "oprit":
				try:
					DES.aplica(self.ecran["bare"], self.ecran.panza.goleste())
				except Exception as ex:
					_jurnal("desen: %s" % ex)
				self.fara_date_desenat = True
		if not self.ascuns_de_om:
			self.arata()
		self.actualizeaza(tot=True)
		if self._trebuieAnaliza() and self.analizor is None:
			self.tAnaliza.start(10, True)

	# ---- bar on channel change (Screens/InfoBar.py, serviceStarted)

	def faraBaraLaZap(self):
		"""True when the standard bar should not be shown alone at channel startup: radio screen has everything.
		Called from InfoBar.serviceStarted, at evStart, BEFORE laStart (bar tracker is created before the radio window
		one): self.radio still describes the previous service, so the decision is made only from the starting service.
		Also asked here by InfoBar.hdsDupaListaRadio, when closing the separate radio list (ChannelSelectionRadio,
		which receives the evStart of the stations selected in it), and InfoBar.__eventInfoChanged, at the first
		broadcast of a station started another way without serviceStarted on the bar."""
		if not S.ecran_pornit() or S.valoare("bara_la_zap"):
			return False
		ref, ref_text = RD.ref_curenta(self.session)
		try:
			service = self.session.nav.getCurrentService()
		except Exception:
			service = None
		return bool(ref_text) and self._barPrincipala() and RD.este_post_radio(service, ref_text)


def faLegatura(infobar):
	"""For Screens/InfoBar.py: link or None (with a log line) if windows cannot be created."""
	leg = LegaturaRadio.__new__(LegaturaRadio)
	try:
		LegaturaRadio.__init__(leg, infobar)
		return leg
	except Exception as e:
		# The second dialog may fail after the first registered service callbacks.
		for nume in ("ecran", "odihna"):
			ecran = getattr(leg, nume, None)
			if ecran is not None:
				try:
					infobar.session.deleteDialog(ecran)
				except Exception:
					ecran.hide()
		_jurnal("ecranul radio nu se poate face, merge bara obisnuita: %s: %s" % (type(e).__name__, e))
		return None
