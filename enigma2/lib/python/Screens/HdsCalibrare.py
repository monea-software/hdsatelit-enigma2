# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Fullscreen calibration, drawn once per selection at the native OSD size."""
import os
import tempfile
from enigma import getDesktop, eServiceReference, iPlayableService, eTimer
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components import HdsCalibrare as C
from Components import HdsCalibrareMedia as M
from Components.ServiceEventTracker import ServiceEventTracker
from Tools.LoadPixmap import LoadPixmap

ACTIVE = None


class HdsCalibrare(Screen):
	def __init__(self, session, key="ebu", variant=0):
		global ACTIVE
		self.width, self.height = getDesktop(0).size().width(), getDesktop(0).size().height()
		self.skin = ('<screen position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="#ff000000">'
			'<widget name="pattern" position="0,0" size="%d,%d" />'
			'<widget name="info" position="30,30" size="%d,180" font="Regular;24" backgroundColor="#000000" />'
			'<widget name="install" position="30,%d" size="%d,100" font="Regular;24" backgroundColor="#000000" />'
			'</screen>') % (self.width, self.height, self.width, self.height, self.width-60, self.height-130, self.width-60)
		Screen.__init__(self, session)
		self.setTitle(_("Display calibration"))
		self["pattern"], self["info"] = Pixmap(), Label("")
		self["install"] = Label("")
		self.installPending = False
		self.key, self.variant, self.showInfo = key, variant, True
		self.movieRef = self.beforeRef = None
		self.closed = False
		self.mediaCancel = None
		self.mediaEpoch = 0
		self.mediaTimer = eTimer()
		self.mediaTimer.callback.append(self.refreshMedia)
		self.mediaTimer.start(2000, False)
		self.delayBefore = {k:v["value"] for k,v in M.delayState().items()}
		self.delaySavedBefore, self.pendingDelay = M.savedDelays(), {}
		self.tracker = ServiceEventTracker(screen=self, eventmap=dict(
			[(iPlayableService.evEOF,self.repeat)]+[(iPlayableService.evUser+n,self.failed) for n in (10,11,12,16)]))
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "InfobarEPGActions", "ColorActions"], {
			"cancel": self.close, "ok": self.info, "showEventInfo": self.info,
			"left": lambda: self.horizontal(-1), "right": lambda: self.horizontal(1),
			"up": lambda: self.vertical(1), "down": lambda: self.vertical(-1),
			"green": self.save, "yellow": self.zero, "blue": self.installAssets}, -1)
		self.onLayoutFinish.append(self.draw)
		self.onClose.append(self.cleanup)
		ACTIVE = self

	def select(self, key, variant=0):
		if key not in [p[0] for p in C.PATTERNS+M.MEDIA]:
			raise ValueError("Unknown calibration pattern")
		self.key, self.variant = key, int(variant) % len(C.COLOURS)
		self.draw()

	def move(self, direction):
		keys = [p[0] for p in C.PATTERNS+M.MEDIA]
		self.select(keys[(keys.index(self.key)+direction) % len(keys)])

	def horizontal(self, direction):
		if self.key.startswith("lipsync") and not getattr(self, "waitingMedia", False):
			kind = "pcm" if self.key=="lipsync-pcm" else "bitstream"
			self.adjust(kind, M.delayState()[kind]["value"]+direction*5)
		else:self.move(direction)

	def vertical(self, direction):
		if self.key=="pixels":self.select(self.key, self.variant+direction)
		else:self.move(direction)

	def adjust(self, kind, value, save=False):
		if getattr(self, "waitingMedia", False):return False
		good = M.setDelay(self.session, kind, value, save=save)
		if good:
			if save:
				self.delayBefore[kind] = int(value)
				self.delaySavedBefore[kind] = M.savedDelays()[kind]
				self.pendingDelay.pop(kind, None)
			else:self.pendingDelay[kind] = int(value)
		self.describe()
		return good

	def save(self):
		from Components.config import config, configfile
		config.av.generalPCMdelay.save();config.av.generalAC3delay.save();configfile.save()
		self.delayBefore = {k:v["value"] for k,v in M.delayState().items()}
		self.delaySavedBefore, self.pendingDelay = M.savedDelays(), {}
		self.describe()

	def zero(self):
		if self.key.startswith("lipsync"):
			self.adjust("pcm" if self.key=="lipsync-pcm" else "bitstream", 0)

	def refreshMedia(self):
		if self.closed:return
		self.mediaEpoch += 1
		epoch, key, mode = self.mediaEpoch, self.key, M.outputMode()
		if self.mediaCancel:self.mediaCancel()
		def ready(result):
			if self.closed or epoch != self.mediaEpoch or key != self.key or mode != M.outputMode():return
			path = result.get("path")
			if path and self.movieRef and self.movieRef.getPath() == path:
				missing = M.assetsMissing()
				self["install"].setText(_(M.INSTALL_HELP) if missing else "")
				self["install"].show() if missing else self["install"].hide()
				return
			self.draw(False)
		self.mediaCancel = M.requestMedia(ready, key)

	def draw(self, refresh=True):
		if refresh and hasattr(self, "mediaEpoch"):self.refreshMedia()
		missing = M.assetsMissing()
		self["install"].setText(_(M.INSTALL_HELP) if missing else "")
		self["install"].show() if missing else self["install"].hide()
		path = M.mediaPath(self.key)
		self.waitingMedia = not path and self.key in [p[0] for p in M.MEDIA]
		drawKey = self.key
		if path or self.key in [p[0] for p in M.MEDIA]:
			if not path:
				drawKey = "ebu"
				self["install"].setText(_(M.INSTALL_HELP) if missing else _("Semnalul video nu este disponibil pentru modul de ieșire ales. Alege alt mod de ieșire sau alt test."))
				self["install"].show()
			else:
				current = self.session.nav.getCurrentlyPlayingServiceReference()
				if self.beforeRef is None or (self.movieRef and not self.ownsVideo()):self.beforeRef = current
				self.movieRef = eServiceReference(4097, 0, path)
				self["pattern"].hide()
				if self.session.nav.playService(self.movieRef):
					if self.beforeRef and self.session.nav.getCurrentlyPlayingServiceReference() is None:
						self.session.nav.playService(self.beforeRef)
					self.stopMedia();self.key = "ebu";return self.draw()
				self.describe()
				return
		self.stopMedia()
		self["pattern"].show()
		data = C.png(drawKey, self.width, self.height, self.variant)
		fd, path = tempfile.mkstemp(prefix="hds-calibration-", suffix=".png")
		try:
			with os.fdopen(fd, "wb") as stream:stream.write(data)
			pixmap = LoadPixmap(path=path, cached=False)
			if pixmap is not None:self["pattern"].instance.setPixmap(pixmap)
		finally:
			os.unlink(path)
		self.describe()

	def installAssets(self):
		if self.installPending or not M.assetsMissing():return
		self.installPending = True
		self["install"].setText(_("Se pregătește instalarea semnalelor de calibrare..."))
		def ready(result):
			self.installPending = False
			if self.closed:return
			plan, error = result
			if error:
				self.session.open(MessageBox, error[0], MessageBox.TYPE_INFO)
				self.draw()
				return
			from Screens.HdsExtensii import HdsExtensiiActiune
			self.session.openWithCallback(self.assetsInstalled, HdsExtensiiActiune, plan)
		self.installCancel = M.requestInstallPlan(ready)

	def assetsInstalled(self, changed=None):
		M.invalidateMedia()
		if not self.closed:self.draw()

	def describe(self):
		p = next(p for p in C.PATTERNS+M.MEDIA if p[0] == self.key)
		native = self.ownsVideo()
		mode = M.outputMode() if native else None
		dimensions = _("Native video: %dx%d at %d fps") % mode if mode else "%dx%d OSD" % (self.width, self.height)
		help = M.NATIVE_HELP.get(self.key, p[2]) if native else p[2]
		keys = (_("UP/DOWN: colour; LEFT/RIGHT: test; INFO/OK: help; EXIT: close") if self.key=="pixels" else
			_("LEFT/RIGHT: test; INFO/OK: help; EXIT: close"))
		self["info"].setText("%s (%s)\n%s\n%s" % (_(p[1]), dimensions, _(help),
			keys))
		if self.key.startswith("lipsync"):
			delays = M.delayState()
			self["info"].setText(_(p[1])+"\n"+_(p[2])+"\n"+_("PCM: %d ms; bitstream: %d ms") % (delays["pcm"]["value"], delays["bitstream"]["value"]))
		self["info"].show() if self.showInfo else self["info"].hide()

	def info(self):
		self.showInfo = not self.showInfo
		self.describe()

	def cleanup(self):
		global ACTIVE
		self.closed = True
		if hasattr(self, "mediaTimer"):self.mediaTimer.stop()
		if getattr(self, "mediaCancel", None):self.mediaCancel()
		if getattr(self, "installCancel", None):self.installCancel()
		current, saved = M.delayState(), M.savedDelays()
		for kind, value in self.pendingDelay.items():
			if current[kind]["value"]==value and saved[kind]==self.delaySavedBefore[kind]:
				M.setDelay(self.session, kind, self.delayBefore[kind], allowStopped=True)
		self.stopMedia()
		if ACTIVE is self:ACTIVE = None

	def ownsVideo(self):
		current = self.session.nav.getCurrentlyPlayingServiceReference()
		return current is not None and self.movieRef is not None and current.toString()==self.movieRef.toString()

	def repeat(self):
		if not self.closed and self.ownsVideo():
			path = M.mediaPath(self.key)
			if path != self.movieRef.getPath():self.draw()
			else:self.session.nav.playService(self.movieRef, forceRestart=True)

	def failed(self):
		if not self.closed and self.ownsVideo():
			self.stopMedia();self.key = "ebu";self.draw()
			# LOT2212A: the player event may come while another window closes; Session.open would stop enigma2 then.
			from Components.HdsDeschidereAmanata import deschide
			deschide(self.session, MessageBox, _("The receiver could not decode this calibration video. Select another test or check the installed media packages."), MessageBox.TYPE_INFO)

	def stopMedia(self):
		if self.ownsVideo():
			self.session.nav.stopService()
			if self.beforeRef:self.session.nav.playService(self.beforeRef)
		self.movieRef = self.beforeRef = None
