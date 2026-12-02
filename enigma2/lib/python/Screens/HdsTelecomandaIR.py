# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Test a driver IR code set before retaining it."""
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.config import ConfigYesNo, ConfigSelection, getConfigListEntry
from Components import HdsTelecomandaIR as IR


class HdsTelecomandaIR(Screen, ConfigListScreen):
	skin = '''<screen name="HdsTelecomandaIR" position="center,center" size="740,420" title="Infrared remote control">
<widget name="config" position="20,20" size="700,120" scrollbarMode="showOnDemand"/>
<widget name="help" position="20,150" size="700,200" font="Regular;22"/>
<widget name="key_red" position="20,370" size="330,30" font="Regular;22" foregroundColor="#ff4444"/>
<widget name="key_green" position="370,370" size="350,30" font="Regular;22" foregroundColor="#44ff44"/>
</screen>'''

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Infrared remote control"))
		self.control = IR.controller()
		state = self.control.state()
		self.enabled = ConfigYesNo(default=state["enabled"])
		self.kind = ConfigSelection(default=str(state["type"]), choices=[(str(k), _(v)) for k, v in IR.CHOICES])
		ConfigListScreen.__init__(self, [getConfigListEntry(_("Use an alternative infrared remote?"), self.enabled),
			getConfigListEntry(_("Infrared code set"), self.kind)], session=session)
		self["help"] = Label(_(IR.HELP))
		self["key_red"] = Label(_("Cancel"))
		self["key_green"] = Label(_("Test"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"],
			{"cancel": self.close, "red": self.close, "green": self.test, "ok": self.test}, -1)
		self.testing = False
		self.onClose.append(self.cleanup)

	def test(self):
		if self.control.pending:
			self.session.open(MessageBox, _("An infrared remote test is already running."), MessageBox.TYPE_INFO)
			return
		if not self.control.begin(bool(self.enabled.value), int(self.kind.value)):
			self.session.open(MessageBox, _(self.control.message), MessageBox.TYPE_ERROR)
			return
		self.testing = True
		self.ticket = self.control.pending["ticket"]
		self.session.openWithCallback(self.answer, MessageBox,
			_("Does the new remote work? Keep this infrared code set?"), MessageBox.TYPE_YESNO, timeout=20, default=False)

	def answer(self, keep):
		if not self.testing:
			return
		self.testing = False
		ok = self.control.confirm(self.ticket) if keep else self.control.cancel(self.ticket)
		self["help"].setText(_(self.control.message) if keep or not ok else _(IR.HELP))

	def cleanup(self):
		if self.testing:
			self.control.cancel(self.ticket)
			self.testing = False
