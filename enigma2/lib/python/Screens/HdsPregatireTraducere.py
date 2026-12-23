# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""IAT2112A: what the person sees while a live channel waits for its translation (Components/HdsImagineIntarziata.py): the last
picture of the channel, still, and over it a short message with the seconds left. The decoder is black while it goes over to
the buffer, so the still is the first picture of that buffer, decoded by ffmpeg (in memory only), shown under the bars
and the menus. Never a capture of the video output: grab reads the memory of the video driver, which goes away when the
decoder changes (kernel oops in h8se_4 on ZGEMMA H8.2H SE, 21.12). It takes no keys: zapping, menu and EXIT work as on any
channel."""
import os
import subprocess
import threading
import time

from enigma import getDesktop
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.ProgressBar import ProgressBar
from Screens.Screen import Screen

POZA = "/tmp/hds-intarziat.jpg"
LATIME, INALTIME = 1280, 720
FFMPEG_S = 4.0
INCERCARI = 4			# the first key picture may not be in the buffer yet (a group of pictures takes 0.5-2 s)


class HdsPregatireTraducere(Screen):
	def __init__(self, session):
		d = getDesktop(0).size()
		k = d.height() / 720.0
		p = lambda *n: ",".join(str(int(x * k)) for x in n)
		# in the upper part, under the panels the Pro theme has there (they end at 190 of 1080), the volume and the recording sign: the bar of
		# the channel, the subtitles and the keys row of a question are in the lower one
		self.skin = """<screen name="HdsPregatireTraducere" position="%d,%d" size="%s" flags="wfNoBorder" backgroundColor="#20101418" zPosition="5">
	<widget name="text" position="%s" size="%s" font="Regular;%d" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
	<widget name="bara" position="%s" size="%s" borderWidth="0" backgroundColor="#404a55" foregroundColor="#35a7ff" />
</screen>""" % ((d.width() - int(560 * k)) // 2, int(132 * k), p(560, 92), p(20, 12), p(520, 42), int(28 * k),
			p(30, 64), p(500, 10))
		Screen.__init__(self, session)
		self["text"] = Label("")
		self["bara"] = ProgressBar()


class HdsPozaOprita(Screen):
	"""over the window of the subtitles (-1, the whole screen: under it nothing is seen), under the bar of the channel"""
	def __init__(self, session):
		d = getDesktop(0).size()
		self.skin = """<screen name="HdsPozaOprita" position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="#00000000" zPosition="0">
	<widget name="poza" position="0,0" size="%d,%d" zPosition="1" scale="1" />
</screen>""" % ((d.width(), d.height()) * 2)
		Screen.__init__(self, session)
		self["poza"] = Pixmap()


class Pregatire(object):
	"""shown and hidden by the delay; made at the first use on this screen"""

	def __init__(self, owner):
		self.owner, self.dialog, self.scris = owner, None, None
		self.vazut = False		# the message is on the screen (not while something else is in front of the channel)
		self.ecran = self.picload = None
		self.cerere = 0			# the still asked for last
		self.stare_poza = None		# None: being made, True: on the screen, False: none
		self.luata = None		# (request, file or "") from the thread
		close = getattr(owner, "onClose", None)
		if close is not None:
			close.append(self.inchide)

	# ---------------------------------------------------------- the still
	def cerePoza(self, tampon, de_la=0):
		"""the first picture of this buffer, whose first `de_la` bytes are empty; gataPoza() answers"""
		self.cerere += 1
		self.stare_poza, self.luata = None, None
		threading.Thread(target=self._ia, args=(self.cerere, tampon, ["-skip_initial_bytes", str(de_la)] if de_la else []), name="HdsPozaOprita", daemon=True).start()

	def _ia(self, cerere, tampon, sarit):
		cale = ""
		for _i in range(INCERCARI):
			time.sleep(0.6 if _i else 0.1)		# asked for when the buffer has half a second already
			if cerere != self.cerere:
				return
			t = time.monotonic()
			try:
				if os.path.exists(POZA):
					os.unlink(POZA)
				# from the first picture that can be decoded (TRT World has no ordinary key pictures); the shape of a 4:3 channel stays
				p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-probesize", "600k", "-analyzeduration", "300000",
					*sarit, "-f", "mpegts", "-i", tampon, "-an", "-sn", "-dn", "-frames:v", "1", "-vf",
					"scale='min(%d,trunc(%d*dar/2)*2)':%d:flags=fast_bilinear,setsar=1,pad=%d:%d:(ow-iw)/2:0" % (LATIME, INALTIME, INALTIME, LATIME, INALTIME),
					"-pix_fmt", "yuvj420p", "-q:v", "4", "-y", POZA], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
				try:
					if p.wait(FFMPEG_S) == 0 and os.path.exists(POZA) and os.path.getsize(POZA) > 4000:
						cale = POZA
						print("[HdsPregatireTraducere] still picture at the try %d, made in %.1f s" % (_i + 1, time.monotonic() - t))
						break
				except subprocess.TimeoutExpired:
					p.kill()
					p.wait()
					break
			except OSError as e:
				print("[HdsPregatireTraducere] still: %s" % e)
				break
		self.luata = (cerere, cale)

	def gataPoza(self):
		"""None while it is being made, then True (on the screen) or False (no picture could be taken)"""
		if self.stare_poza is None and self.luata is not None and self.luata[0] == self.cerere:
			cale, self.luata = self.luata[1], None
			if not cale:
				self.stare_poza = False
			else:
				if self.picload is None:
					from enigma import ePicLoad
					self.picload = ePicLoad()
					self.picload.PictureData.get().append(self._decodata)
				self.picload.setPara((LATIME, INALTIME, 1, 1, False, 0, "#00000000"))
				if self.picload.startDecode(cale):
					self.stare_poza = False
		return self.stare_poza

	def _decodata(self, *args):
		ptr = self.picload.getData()
		if ptr is None or self.scris is None:
			self.stare_poza = False
			return
		if self.ecran is None:
			self.ecran = self.owner.session.instantiateDialog(HdsPozaOprita)
		self.ecran["poza"].instance.setPixmap(ptr)
		self.ecran.show()
		self.stare_poza = True

	def ascundePoza(self):
		self.cerere += 1
		if self.stare_poza:
			self.ecran.hide()
		self.stare_poza = False

	# ---------------------------------------------------------- the message
	def _liber(self):
		"""only the channel is on the screen: a question, a menu, a list or the second bar is not covered"""
		sb = getattr(self.owner, "secondInfoBarScreen", None)
		return bool(getattr(self.owner, "execing", True)) and not getattr(sb, "shown", False)

	def arata(self, ramas, total):
		if self.dialog is None:
			self.dialog = self.owner.session.instantiateDialog(HdsPregatireTraducere)
		s = int(ramas + 0.99)
		if s != self.scris:
			self.dialog["text"].setText(_("Pregătesc traducerea… %d s") % s)
			self.scris = s
		liber = self._liber()
		if liber != self.vazut:
			self.vazut = liber
			self.dialog.show() if liber else self.dialog.hide()
		self.dialog["bara"].setValue(int(100 * (1.0 - ramas / max(1.0, total))))

	def ascunde(self):
		self.scris = None
		if self.vazut:
			self.vazut = False
			self.dialog.hide()

	def inchide(self):
		for d in (self.dialog, self.ecran):
			if d is not None:
				self.owner.session.deleteDialog(d)
		self.dialog = self.ecran = self.scris = None
		self.vazut = False
		self.cerere += 1		# a still that is still being made is not waited for
		self.stare_poza = False
