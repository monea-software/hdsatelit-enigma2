# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCutListEditor -- cut list editor for a recording currently in playback. Proprietary
# 100% code, written from scratch.
#
# CONTEXT (instead of "CutListEditor" from doc/REMOVED-FILES, removed for CC BY-NC-SA 3.0 license): the base
# infrastructure is NOT missing -- it is complete
# upstream Dreambox code, already in this repository and already in production:
#   - lib/service/iservice.h: iCueSheet interface (getCutList/setCutList/setCutListEnable);
#     lib/service/servicedvb.cpp already implements it completely, with an accompanying ".cuts"
#     file for each recording (read only for understanding, it is own code already in the
#     repository, not another team's code).
#   - lib/python/Screens/InfoBarGenerics.py, class InfoBarCueSheetSupport: already mixed into
#     Screens/InfoBar.py -> MoviePlayer (playback of a recording), with addMark/removeMark and
#     jumps between markers (keys already bound, already in production) -- but that class knows
#     how to put ONLY one type of simple marker (CUT_TYPE_MARK), not START/STOP cut pairs. What
# was really missing: a dedicated SCREEN that shows ALL markers in a list, can add START/STOP
# cut points (not just simple marker) and can delete a chosen marker. This screen talks
# DIRECTLY to the current service (session.nav.getCurrentService()), without touching
# InfoBar.py/MoviePlayer at all -- it works ALONGSIDE the existing mechanism, it does not
# replace it and does not risk breaking it.
#
# From 0.2.6 it opens from the blue key list of the recording player
# (Screens/InfoBar.py, MoviePlayer.hdsEditorMarcaje), only when what is playing has markers; it is
# no longer in the extensions list and not in the TV bar. If there is no playback with marker support,
# it shows a clear message, it does not crash and does not offer controls that would do nothing.
#
# MEANING CORRECTION (verified by reading eDVBServicePlay::
# cutlistToCuesheet() in servicedvb.cpp + eCueSheet::addSourceSpan()/m_source_span in dvb.cpp, not
# assumed): the initial text of this screen described START/STOP as "here the SKIP PORTION starts/ends"
# -- OPPOSITE to the real mechanism. Each START->STOP pair added by `cutlistToCuesheet()` becomes a
# `addSourceSpan(in, out)` = a portion that IS ACTUALLY PLAYED; everything NOT covered by such a
# portion (before the first START, between a STOP and the next START, after the last STOP) is SKIPPED
# during playback (confirmed also in dvb.cpp, the function that chooses which block is read:
# "current_offset < aligned_start" -> jumps forward to the next portion). With the old text, a
# user who would have marked START/STOP exactly as told (around a commercial, to skip it) would
# have obtained EXACTLY the opposite: the commercial would have been PLAYED, and the rest of the
# show SKIPPED. Text corrected below to describe the real mechanism -- constants
# CUT_TYPE_IN/CUT_TYPE_OUT remain unchanged (they are the very values expected by eCueSheet).

from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.Button import Button

CUT_TYPE_IN = 0
CUT_TYPE_OUT = 1
CUT_TYPE_MARK = 2
CUT_TYPE_LAST = 3


def _numeTip():
	"""Linked only at call: `_()` (gettext) is not necessarily ready at module import."""
	return {
		CUT_TYPE_IN: _("START păstrare"),
		CUT_TYPE_OUT: _("STOP păstrare"),
		CUT_TYPE_MARK: _("marcaj"),
		CUT_TYPE_LAST: _("ultima poziție văzută"),
	}


def _formatTimp(pts):
	"""pts (MPEG clock, 90 kHz) -> "H:MM:SS" or "M:SS" if under an hour. None -> "?"."""
	if pts is None:
		return "?"
	secunde = int(pts) // 90000
	h, rest = divmod(secunde, 3600)
	m, s = divmod(rest, 60)
	if h:
		return "%d:%02d:%02d" % (h, m, s)
	return "%d:%02d" % (m, s)


class HdsCutListEditor(Screen):
	skin = """
	<screen name="HdsCutListEditor" resolution="1920,1080" position="center,center" size="1000,600" title="Editor marcaje">
		<widget name="detaliu" position="30,20" size="940,60" font="Regular;20" />
		<widget name="lista" position="30,90" size="940,400" font="Regular;22" itemHeight="40" scrollbarMode="showOnDemand" />
		<widget name="key_red" position="30,520" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget name="key_green" position="260,520" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget name="key_yellow" position="490,520" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget name="key_blue" position="720,520" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#185090" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Editor marcaje"))
		self._service = session.nav.getCurrentService()
		self._cue = self._service.cueSheet() if self._service is not None else None
		self._seek = self._service.seek() if self._service is not None else None
		self._cut_list = []

		self["detaliu"] = Label("")
		self["lista"] = MenuList([])
		self["key_red"] = Button(_("Înapoi"))
		self["key_green"] = Button(_("Adaugă marcaj aici"))
		self["key_yellow"] = Button(_("START/STOP păstrare aici"))
		self["key_blue"] = Button(_("Șterge selecția"))

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions", "DirectionActions"],
			{
				"cancel": self.close,
				"red": self.close,
				"ok": self._sariLaSelectie,
				"green": self._adaugaMarcaj,
				"yellow": self._adaugaStartStop,
				"blue": self._stergeSelectie,
				"up": self._sus,
				"down": self._jos,
			}, -2)

		if self._cue is None:
			self["detaliu"].setText(_("Acest ecran nu are marcaje: serviciul curent nu suportă tăieri (de exemplu, televiziune live)."))
			self["key_green"].setText("")
			self["key_yellow"].setText("")
			self["key_blue"].setText("")
		else:
			self.onLayoutFinish.append(self._reincarca)

	def _sus(self):
		if self._cue is not None:
			self["lista"].up()

	def _jos(self):
		if self._cue is not None:
			self["lista"].down()

	# -------------------------------------------------------------- current position

	def _pozitiaCurenta(self):
		if self._seek is None:
			return None
		rezultat = self._seek.getPlayPosition()
		if rezultat[0]:
			return None
		return int(rezultat[1])

	# -------------------------------------------------------------- list

	def _reincarca(self):
		try:
			self._cut_list = sorted(self._cue.getCutList() or [])
		except Exception as eroare:
			self._cut_list = []
			self["detaliu"].setText(_("Nu am putut citi marcajele: %s") % eroare)
			return
		nume_tip = _numeTip()
		if self._cut_list:
			randuri = ["%s · %s" % (_formatTimp(pts), nume_tip.get(tip, str(tip))) for (pts, tip) in self._cut_list]
			self["detaliu"].setText(_("%d marcaj(e). OK = sari acolo, Albastru = șterge selecția.") % len(self._cut_list))
		else:
			randuri = [_("Niciun marcaj încă.")]
			self["detaliu"].setText(_("Poziția curentă: %s; Verde adaugă un marcaj simplu, Galben adaugă START/STOP păstrare (ce nu e acoperit de o pereche START-STOP e SĂRIT la redare).") % _formatTimp(self._pozitiaCurenta()))
		self["lista"].setList(randuri)

	def _selectat(self):
		index = self["lista"].getSelectionIndex()
		if self._cut_list and 0 <= index < len(self._cut_list):
			return self._cut_list[index]
		return None

	# -------------------------------------------------------------- actiuni

	def _scrie(self):
		"""Sends current list to the service -- persists automatically in the .cuts file (cf. servicedvb.cpp,
		own code already in repository, only read for understanding)."""
		self._cue.setCutList(self._cut_list)

	def _adaugaPunct(self, tip):
		pos = self._pozitiaCurenta()
		if pos is None:
			self["detaliu"].setText(_("Nu pot afla poziția curentă (serviciul nu e derulabil acum)."))
			return
		punct = (pos, tip)
		if punct not in self._cut_list:
			self._cut_list.append(punct)
			self._cut_list.sort()
			self._scrie()
		self._reincarca()

	def _adaugaMarcaj(self):
		if self._cue is not None:
			self._adaugaPunct(CUT_TYPE_MARK)

	def _adaugaStartStop(self):
		if self._cue is None:
			return
		self.session.openWithCallback(
			self._alesStartStop,
			ChoiceBox,
			title=_("Ce fel de marcaj la poziția curentă?"),
			list=[
				(_("START păstrare (de-aici se redă)"), CUT_TYPE_IN),
				(_("STOP păstrare (până aici se redă)"), CUT_TYPE_OUT),
			]
		)

	def _existaStartInainte(self, pos_nou):
		"""HDSatelit (confirmed in
		eDVBServicePlay::cutlistToCuesheet(), servicedvb.cpp): a STOP without any START before it in the list
		keeps ONLY [0, pos_stop] -- the rest of the recording, after that point, is skipped during playback,
		without any visible error. Simple check (does not simulate the whole C++ automaton, just catches
		exactly this case): is there any START at a position smaller than the new one?"""
		return any(tip == CUT_TYPE_IN and pts < pos_nou for pts, tip in self._cut_list)

	def _alesStartStop(self, ales):
		if ales is None:
			return
		tip = ales[1]
		if tip == CUT_TYPE_OUT:
			pos = self._pozitiaCurenta()
			if pos is not None and not self._existaStartInainte(pos):
				self.session.openWithCallback(
					lambda confirmare: self._adaugaPunct(tip) if confirmare else None,
					MessageBox,
					_("Nu există niciun START înainte de această poziție.\n"
						"Fără el, acest STOP va păstra doar de la începutul înregistrării până aici -- "
						"tot restul, după acest punct, va fi SĂRIT la redare.\n\n"
						"Adaugi oricum acest STOP?"),
					MessageBox.TYPE_YESNO,
					default=False,
				)
				return
		self._adaugaPunct(tip)

	def _stergeSelectie(self):
		if self._cue is None:
			return
		punct = self._selectat()
		if punct is None:
			return
		# HDSatelit: deletion did not require confirmation,
		# unlike the rest of the new screens in this repository (HdsCrashlogAutoSubmit etc.) -- added
		# now, same pattern. `punct` (not just the index) is captured here and sent via callback,
		# so it remains correct even if the selection changes in the meantime.
		self.session.openWithCallback(
			lambda confirmare: self._dupaConfirmareStergere(confirmare, punct),
			MessageBox,
			_("Ștergi marcajul selectat (%s)?") % _formatTimp(punct[0]),
			MessageBox.TYPE_YESNO,
			default=False,
		)

	def _dupaConfirmareStergere(self, confirmare, punct):
		if not confirmare:
			return
		if punct in self._cut_list:
			self._cut_list.remove(punct)
			self._scrie()
		self._reincarca()

	def _sariLaSelectie(self):
		if self._cue is None:
			return
		punct = self._selectat()
		if punct is None or self._seek is None:
			return
		self._seek.seekTo(punct[0])
		self._reincarca()


def deschide(session, **kwargs):
	service = session.nav.getCurrentService()
	if service is None:
		session.open(MessageBox, _("Nu rulează nicio redare acum; deschide acest ecran în timp ce te uiți la o înregistrare."), MessageBox.TYPE_INFO, timeout=6)
		return
	session.open(HdsCutListEditor)


def Plugins(**kwargs):
	# 0.2.6: the editor belongs to the recording player, not an extension. It opens from
	# the player's blue button list (Screens/InfoBar.py, MoviePlayer), only when the current item has markers; it no
	# longer appears in the extensions list or the TV bar blue button, where it had no purpose.
	return []
