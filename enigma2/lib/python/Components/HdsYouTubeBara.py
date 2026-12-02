# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Lazy ownership of the image's complete information bar during YouTube playback."""


class BaraCompleta:
	def __init__(self, owner):
		self.owner = owner
		self.dialog = None

	def arata(self):
		try:
			if self.dialog is None:
				from Screens.SecondInfoBar import SecondInfoBar
				owner = self.owner

				class YouTubeSecondInfoBar(SecondInfoBar):
					def closeScreen(self):
						owner._aseaza("nimic")

				self.dialog = self.owner.session.instantiateDialog(YouTubeSecondInfoBar)
				self.dialog.hdsProprietar = self.owner
			self.dialog.show()
			return True
		except Exception as error:
			print("[HdsYouTube] complete-bar-unavailable: %s" % type(error).__name__)
			self.sterge()
			return False

	def ascunde(self):
		if self.dialog is not None:
			self.dialog.hide()

	def sterge(self):
		dialog, self.dialog = self.dialog, None
		if dialog is not None:
			try:
				dialog.hide()
				self.owner.session.deleteDialog(dialog)
			except Exception as error:
				print("[HdsYouTube] complete-bar-cleanup: %s" % type(error).__name__)
