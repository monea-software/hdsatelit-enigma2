# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.HdsIpkDosare import browser
from enigma import eTimer


class HdsIpkDosare(Screen):
	skin = """<screen name="HdsIpkDosare" resolution="1920,1080" position="center,center" size="1120,760" title="Install an IPK file">
		<widget name="path" position="20,15" size="1080,60" font="Regular;26" />
		<widget name="list" position="20,85" size="1080,580" font="Regular;28" itemHeight="44" scrollbarMode="showOnDemand" />
		<widget name="status" position="20,675" size="1080,70" font="Regular;24" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Install an IPK file"))
		self['path'] = Label('')
		self['status'] = Label('')
		self['list'] = MenuList([])
		self['actions'] = ActionMap(['OkCancelActions'], {'ok': self.choose, 'cancel': self.cancel}, -2)
		self.timer = eTimer()
		self.timer.callback.append(self.poll)
		self.path, self.parent, self.pending = '', None, True
		self.onLayoutFinish.append(self.poll)
		self.onClose.append(self.timer.stop)

	def poll(self):
		d = browser.request(self.path)
		self.pending = d.get('pending', False)
		if self.pending:
			self['status'].setText(_("Reading folder... EXIT: back."))
			self.timer.start(200, True)
			return
		if not d.get('result'):
			self['status'].setText(_(d['message']))
			return
		self.parent = d['parent']
		rows = [(_('Back'), ('dir', '', self.parent))] if self.parent is not None else []
		rows += [(('[+] ' if kind == 'dir' else '') + name, (kind, name, path)) for kind, name, path in d['rows']]
		self['list'].setList(rows)
		self['path'].setText(d['path'] or _('Choose a disk'))
		self['status'].setText(_("Only the first 2000 entries and 300 IPK files are shown.") if d['truncated'] else _("OK: open folder or select file. EXIT: back."))

	def choose(self):
		if self.pending:
			return
		row = self['list'].getCurrent()
		if row:
			kind, name, path = row[1]
			if kind == 'dir':
				self.path, self.pending = path, True
				self.poll()
			else:
				f = browser.file(path)
				if f:
					self.close(f)

	def cancel(self):
		if not self.path:
			self.close(None)
		else:
			self.path, self.pending = self.parent or '', True
			self.poll()
