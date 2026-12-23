# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSubtitrareLipsa.py: the "channel is not currently sending subtitles on the chosen page" sign, for teletext subtitles.
#
# A channel can declare teletext subtitle pages in the PMT (e.g., 777 and 778) without sending them: the teletext
# stream then only has filler headers (page FF). The user chooses the subtitle and nothing happens, without any
# explanation. The teletext is collected by the core for the whole channel (lib/dvb/hdsteletext.cpp, eHdsTeletext):
# any header of a page puts it in memory, so version(page) > 0 means the page is coming (even when empty, between
# lines). Here:
#  - decide(): arriving / not arriving / unknown yet, from kernel state (without enigma2, for probes);
#  - verify(): same decision for a subtitle (tuple from subtitle().getSubtitleList()), with current kernel;
#  - Guard: after choosing a teletext subtitle (Screens/InfoBarGenerics.py, InfoBarSubtitleSupport), at ~20 s, a short
#    message that closes itself, once per channel and page while the interface is running. The subtitle remains chosen:
#    when the pages start coming, they are seen automatically. The
# "Sound and subtitles" web page (Plugins/Extensions/HdsWebControl/piste.py) shows the same text next to the subtitle.
# DVB subtitles do not have such a sign: between lines their stream can be silent for minutes, and "not coming" cannot
# be distinguished from "not speaking"; for them, nothing is said.
#
# The file does not request enigma2 on load: PC tests provide their own core, clock, and timer.
import time

ASTEPTARE_S = 20        # How much teletext must have arrived on the channel before "not arriving".
VERIFICARE_S = 5        # How long to wait between two checks, when still unknown.
RENUNTA_S = 90          # After this much, watchdog stops even if still unknown (channel without arriving teletext).
ID_MESAJ = "HdsSubtitrareLipsa"
SECUNDE_MESAJ = 8
# SUB1912A: the same channel and page are told again only after this long. Before, once while the interface ran: Eduard
# chose phoenix HD 777 twice, 3 minutes apart (18.12 17:55 and 17:58), the second time got no word and no subtitle,
# and the page looked broken (the channel did not send it; the same at 20:00 on 19.12).
REPETA_S = 120


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated when shown."""
	return text


TEXT_NU_VINE = N_("Canalul nu trimite acum subtitrări pe pagina %s.")


def _t(text):
	try:
		return _(text)  # noqa: F821 (set by enigma2 in builtins)
	except NameError:
		return text


def text_nu_vine(pagina):
	"""Message for the user, translated: "The channel is not currently sending subtitles on page 777.\""""
	return _t(TEXT_NU_VINE) % pagina


def pagina_zecimala(pagina, magazin):
	"""Page from subtitle tuple (page as hex byte, magazine 0..7; 0 = 8) -> 100..899, or None (pages
	with digits A-F have no decimal number)."""
	try:
		p = int(pagina)
		m = int(magazin)
	except (TypeError, ValueError):
		return None
	if p < 0 or p > 0xFF or m < 0:
		return None
	text = "%d%02X" % ((m & 7) or 8, p)
	return int(text) if text.isdigit() else None


def hotarare(fel, pid, pagina, stare_nucleu, versiune, secunde, pachete_noi, asteptare=ASTEPTARE_S):
	"""True = page arrives, False = does not arrive (channel teletext arrives at `asteptare` s, page does not), None = unknown.

	type: 1 = teletext (otherwise None); pid: subtitle teletext PID; page: 100..899 or None; stare_nucleu:
	eHdsTeletext.status() = (pid, pages, subpages, bytes, version, good, bad) or None; version:
	eHdsTeletext.version(page); seconds, pachete_noi: since when and how many good packets arrived on the PID."""
	if fel != 1 or pagina is None or not stare_nucleu:
		return None
	try:
		pid_nucleu = int(stare_nucleu[0])
	except (TypeError, ValueError, IndexError):
		return None
	if pid_nucleu <= 0 or pid_nucleu != pid:
		return None
	if versiune and versiune > 0:
		return True
	if secunde < asteptare or pachete_noi <= 0:
		return None
	return False


class Observator(object):
	"""Since when teletext for current PID has been arriving, on current channel, and how many good packets arrived since then
	(kernel counter grows while channel runs and resets to zero on another service). Channel matters: multiple channels
	from the same provider have the same teletext PID."""

	def __init__(self, ceas=None):
		self.ceas = ceas or time.monotonic
		self._pid = None
		self._cheie = None
		self._bune0 = 0
		self._t0 = 0.0

	def vede(self, pid, bune, cheie=""):
		"""-> (seconds, pachete_noi) since first sighting of this PID on this channel."""
		acum = self.ceas()
		if pid != self._pid or cheie != self._cheie or bune < self._bune0:
			self._pid = pid
			self._cheie = cheie
			self._bune0 = bune
			self._t0 = acum
		return acum - self._t0, bune - self._bune0


_OBSERVATOR = Observator()
_ABSENTE = {}  # bounded, runtime evidence only; a newly received page removes the mark


def noteazaAbsenta(tuplu, cheie):
	if cheie:
		_ABSENTE[(cheie, tuple(tuplu[:4]))] = True
		while len(_ABSENTE) > 128:
			_ABSENTE.pop(next(iter(_ABSENTE)))


def disponibilaAutomat(tuplu, cheie):
	"""Unknown pages may be tried; a page proven absent is not selected again."""
	vine, pagina = verifica(tuplu, cheie=cheie)
	semn = (cheie, tuple(tuplu[:4]))
	if vine is True:
		_ABSENTE.pop(semn, None)
	elif vine is False:
		noteazaAbsenta(tuplu, cheie)
	return semn not in _ABSENTE


def _nucleu():
	try:
		from Components import HdsTeletext
		return HdsTeletext.nucleu()
	except Exception:
		return None


def verifica(tuplu, nucleu_dat=None, observator=None, cheie=""):
	"""For a subtitle (type, pid, page, store, ...) of channel `cheie` (service reference):
	(True/False/None, page 100..899 or None)."""
	try:
		fel, pid, pag, mag = int(tuplu[0]), int(tuplu[1]), tuplu[2], tuplu[3]
	except (TypeError, ValueError, IndexError):
		return None, None
	pagina = pagina_zecimala(pag, mag)
	if fel != 1 or pagina is None:
		return None, pagina
	n = nucleu_dat if nucleu_dat is not None else _nucleu()
	if n is None:
		return None, pagina
	try:
		stare = n.stare()
		versiune = n.versiune(pagina)
	except Exception:
		return None, pagina
	obs = observator if observator is not None else _OBSERVATOR
	try:
		secunde, noi = obs.vede(int(stare[0]), int(stare[5]), cheie or "")
	except (TypeError, ValueError, IndexError):
		return None, pagina
	return hotarare(fel, pid, pagina, stare, versiune, secunde, noi), pagina


def text_pentru_web(tuplu, cheie="", nucleu_dat=None, observator=None):
	"""Text to show next to subtitle on web page, or "" when page is arriving or unknown."""
	if not _mesajPornit():
		return ""
	vine, pagina = verifica(tuplu, nucleu_dat, observator, cheie)
	return text_nu_vine(pagina) if vine is False else ""


def _arataMesaj(text):
	if not _mesajPornit():
		return
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, SECUNDE_MESAJ, ID_MESAJ,
			actiuneGalbena=_nuMaiArata, textGalben=_t("Nu mai arăta"))
	except Exception as e:
		print("[HdsSubtitrareLipsa] mesajul nu s-a putut arata: %s" % e)


def _nuMaiArata():
	"""Yellow saves the same choice as the subtitle menu and web page."""
	from Components import HdsPisteLimbi
	from Components.config import configfile
	element = HdsPisteLimbi.initConfig().mesaj_lipsa
	element.value = False
	HdsPisteLimbi.salveazaAlegerea(element)
	configfile.save()


def _mesajPornit():
	"""The setting "Announce when channel does not send subtitles" (config.hds_piste.mesaj_lipsa,
	Components/HdsPisteLimbi.py); on when it cannot be read, as before the setting existed."""
	try:
		from Components import HdsPisteLimbi
		return HdsPisteLimbi.mesajLipsa()
	except Exception:
		return True


def _temporizator(functie):
	from enigma import eTimer
	t = eTimer()
	t.callback.append(functie)
	return t


class Paza(object):
	"""A chosen teletext subtitle: checked at ASTEPTARE_S, then at VERIFICARE_S while unknown, up to
	RENUNTA_S. Message once per (channel, page) within REPETA_S (a choice made again later is told again)."""

	def __init__(self, arata=None, temporizator=None, nucleu_dat=None, ceas=None, pornit=None):
		self.arata = arata or _arataMesaj
		self.pornit = pornit or _mesajPornit
		self.nucleu_dat = nucleu_dat
		self.ceas = ceas or time.monotonic
		self.observator = Observator(self.ceas)
		self._timer = (temporizator or _temporizator)(self._verifica)
		self._tuplu = None
		self._cheie = ""
		self._pornit = 0.0
		self.aratate = {}			# (channel, page) -> when it was told

	def porneste(self, tuplu, cheie=""):
		self.opreste()
		try:
			if int(tuplu[0]) != 1:
				return False
		except (TypeError, ValueError, IndexError):
			return False
		self._tuplu = tuple(tuplu)
		self._cheie = cheie or ""
		self._pornit = self.ceas()
		verifica(self._tuplu, self.nucleu_dat, self.observator, self._cheie)  # Start counting on PID and channel.
		self._timer.start(ASTEPTARE_S * 1000, True)
		return True

	def opreste(self):
		self._tuplu = None
		try:
			self._timer.stop()
		except Exception:
			pass

	def _verifica(self):
		if self._tuplu is None:
			return
		vine, pagina = verifica(self._tuplu, self.nucleu_dat, self.observator, self._cheie)
		if vine is None:
			if self.ceas() - self._pornit < RENUNTA_S:
				self._timer.start(VERIFICARE_S * 1000, True)
			else:
				self._tuplu = None
			return
		tuplu, cheie = self._tuplu, self._cheie
		self._tuplu = None
		if vine is False:
			if tuplu:
				noteazaAbsenta(tuplu, cheie)
				try:
					from Components import HdsPisteLimbi
					HdsPisteLimbi.subtitrareAbsenta(cheie, tuplu)
				except Exception as e:
					print("[HdsSubtitrareLipsa] alegerea urmatoare: %s" % e)
			semn = (cheie, pagina)
			acum = self.ceas()
			if semn in self.aratate and acum - self.aratate[semn] < REPETA_S:
				return
			self.aratate[semn] = acum
			print("[HdsSubtitrareLipsa] pagina %s aleasa, dar canalul nu o trimite" % pagina)
			if self.pornit():
				self.arata(text_nu_vine(pagina))


_PAZA = None


def setareSchimbata(pornit):
	"""At No, do not withdraw waiting messages; Yes allows announcement again on seen channels."""
	if pornit:
		if _PAZA is not None:
			_PAZA.aratate.clear()
	else:
		try:
			from Tools import Notifications
		except ImportError:
			return
		Notifications.notifications[:] = [n for n in Notifications.notifications if n[4] != ID_MESAJ]


def pazeste(tuplu, cheie=""):
	"""From InfoBarSubtitleSupport, upon choosing a subtitle (any type; only teletext is watched)."""
	global _PAZA
	if _PAZA is None:
		_PAZA = Paza()
	return _PAZA.porneste(tuplu, cheie)


def opreste():
	"""From InfoBarSubtitleSupport, upon subtitle stopped or service stopped."""
	if _PAZA is not None:
		_PAZA.opreste()
