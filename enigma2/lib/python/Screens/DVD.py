# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
from Components.Label import Label
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen


def __getattr__(nume):
	# Older plugins take the notification from here, even when opening a regular movie.
	if nume == "AddPopup":
		from Tools.Notifications import AddPopup
		return AddPopup
	raise AttributeError(nume)


class DVDSummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="session.CurrentService" render="Label" position="2,0" size="128,40" font="Regular;17">
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget name="chapter" position="2,41" size="128,23" font="Regular;18" halign="center" />
	</screen>"""

	def __init__(self, session, parent):
		Screen.__init__(self, session, parent=parent)
		self["chapter"] = Label()

	def updateChapter(self, chapter):
		self["chapter"].setText(str(chapter))


class ChapterZap(Screen):
	skin = """
	<screen position="center,center" size="360,64" flags="wfNoBorder">
		<widget name="chapter" position="16,12" size="230,40" font="Regular;26" valign="center" />
		<widget name="number" position="250,12" size="94,40" font="Regular;28" valign="center" halign="right" />
	</screen>"""

	def __init__(self, session, number=None):
		from Components.ActionMap import NumberActionMap
		from enigma import eTimer
		Screen.__init__(self, session)
		self.cifre = "" if number is None else str(number)
		self["chapter"] = Label(_("Capitole"))
		self["number"] = Label(self.cifre)
		actiuni = dict.fromkeys("0123456789", self.cifra)
		actiuni.update(ok=self.confirma, cancel=self.anuleaza)
		self["actions"] = NumberActionMap(["SetupActions"], actiuni)
		self.ceas = eTimer()
		self.ceas.callback.append(self.confirma)
		self.onClose.append(self.ceas.stop)
		self.ceas.start(3000, True)

	def cifra(self, numar):
		self.cifre += str(numar)
		self["number"].setText(self.cifre)
		if len(self.cifre) >= 4:
			self.confirma()
		else:
			self.ceas.start(3000, True)

	def confirma(self):
		self.ceas.stop()
		self.close(int(self.cifre or 0))

	def anuleaza(self):
		self.ceas.stop()
		self.close(0)


class HdsDVDIndisponibil(MessageBox):
	def __init__(self, session, dvd_device=None, dvd_filelist=None):
		MessageBox.__init__(self, session,
			_("Filmul nu se poate reda pe acest receptor."),
			type=MessageBox.TYPE_ERROR)


DVDPlayer = HdsDVDIndisponibil
DVDOverlay = HdsDVDIndisponibil

__all__ = ["DVDPlayer", "DVDOverlay", "DVDSummary", "ChapterZap", "AddPopup"]
