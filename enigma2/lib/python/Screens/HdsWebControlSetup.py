# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsWebControlSetup.py: configuration screen for the HdsWebControl server
# (Plugins/Extensions/HdsWebControl/plugin.py, which actually starts the Twisted
# server at session start). Own 100% code, written from scratch.
#
# Preferences (active/disabled, port) are applied at the next interface start (Restart Interface
# from menu), just like most network preferences in Enigma2.
#
# The screen shows the address to open in the browser and browsers logged in with password (when the user set a password
# from the home network for the web interface) and can disconnect them all (Yellow, with confirmation). The effect
# is immediate, without reboot: the screen and server use the same object (obtineAsociere(),
# same process). The script key (former "token") remains, with "New key for web panel" under Blue > Other options:
# with confirmation, new key and all logged-in browsers disconnected (internet_web.cheieNouaPanou, same as in web).
#
# The 6 digits code on TV (HdsCodAsociere window, "Connect a new browser", "Request code also on local network" row) has
# been removed entirely. From home, one enters directly. The password from the home network (only one, only if the user
# wants it) is set in Settings > Network > Receiver password (Components/HdsParolaLocala.py); here the guide says only if
# it is required.
#
# "Update image on first web page" row (default 3 s): every how many seconds the first web page requests the screen
# image, or Off; same setting as the list next to the image and /interface-web (plugin.intervalCaptura).
#
# "Phone apps" row (factory-enabled) keeps routes open for common Enigma2 receiver apps (channels, remote, guide,
# recordings, m3u lists); from home they work without password (with the user's password checked in the web
# interface, with root user and his password). The row below it, "Access from outside home" (factory-disabled),
# lets them respond from outside the local network too, only with root user and password for apps (created by the
# receiver, security against internet). Blue > Other options > "New password for apps" changes it.
#
# The password for apps and key for scripts are created by the receiver (the user does not write them); they are shown on request:
# Blue > Other options > "Show password and key". Until then, the row says they are not shown, without asterisks or dots in
# their place. Even after changing, they are shown only on request. They are hidden upon exiting the screen or after five
# minutes. In web, the same: "Show" buttons in /settings and /interface-web (POST /api/interface-web-secrets).

import time
from enigma import eTimer

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import config, configfile, getConfigListEntry
from Components.Sources.StaticText import StaticText

from Plugins.Extensions.HdsWebControl.plugin import initConfigHdsWebControl, obtineAsociere, adresaWeb
from Plugins.Extensions.HdsWebControl import aplicatii_web

# how many browsers fit on the screen; the rest are counted ("and N more")
_BROWSERE_PE_ECRAN = 5
# how many connected phone apps are written on the password row
_APLICATII_PE_ECRAN = 3
# in place of the password and key, as long as "Show password and key" has not been requested (a text, not dots)
def _neaaratata():
	return _("(se arată din Albastru > Alte opțiuni)")


class HdsWebControlSetup(Screen, ConfigListScreen):
	skin = """
	<screen name="HdsWebControlSetup" resolution="1920,1080" position="center,center" size="1000,700" title="Web interface">
		<widget name="config" position="30,15" size="940,212" scrollbarMode="showOnDemand" font="Regular;24" secondfont="Regular;24" itemHeight="42" />
		<widget source="ghid" render="Label" position="30,230" size="940,76" font="Regular;21" />
		<widget source="browsere" render="Label" position="30,308" size="940,160" font="Regular;20" />
		<widget source="jeton" render="Label" position="30,470" size="940,26" font="Regular;17" foregroundColor="#a08000" noWrap="1" transparent="1" />
		<widget source="aplicatii" render="Label" position="30,498" size="940,130" font="Regular;17" foregroundColor="#7fb8ff" />
		<widget source="key_red" render="Label" position="30,640" size="220,45" zPosition="1" font="Regular;21" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="265,640" size="220,45" zPosition="1" font="Regular;21" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="500,640" size="220,45" zPosition="1" font="Regular;19" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget source="key_blue" render="Label" position="735,640" size="235,45" zPosition="1" font="Regular;21" halign="center" valign="center" backgroundColor="#18188b" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		# on_change: left/right on a row, the guide is rebuilt (without a notifier on the setting: it remained tied to
		# the closed screen and crashed at the next change, seen in the emulator)
		ConfigListScreen.__init__(self, [], session=session, on_change=self._actualizeazaGhid)
		self.setTitle(_("Web interface"))
		initConfigHdsWebControl()

		self._adresa = adresaWeb()
		# password for apps and key for scripts: hidden at every opening
		self._arata = True
		self._dialogPropriu = 0
		self._ceasArata = eTimer()
		self._ceasArata.callback.append(self._ascundeSecrete)
		if not hasattr(self, "onHide"):
			self.onHide = []
		self.onHide.append(self._laAscundere)
		self.onClose.append(self._ascundeSecrete)
		self["ghid"] = StaticText("")
		self["browsere"] = StaticText("")
		self["jeton"] = StaticText("")
		self["aplicatii"] = StaticText("")
		self["jeton"].hdsSecret = True
		self["aplicatii"].hdsSecret = True
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(_("Deconectează browserele"))
		self["key_blue"] = StaticText(_("Alte opțiuni"))

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions"],
			{
				"cancel": self.anuleaza,
				"red": self.anuleaza,
				"green": self.salveaza,
				"yellow": self._intreabaDeconectare,
				"blue": self._alteOptiuni,
			}, -2)

		# at how many seconds the web homepage requests the screen image (Off, 1-10 s); applies on the spot, without
		# restart. Missing only without ConfigSelection (Components.config replaced in tests on PC).
		interval = config.plugins.hdswebcontrol.content.items.get("captura_interval")
		self._campuri = [config.plugins.hdswebcontrol.activ, config.plugins.hdswebcontrol.port,
			config.plugins.hdswebcontrol.terminal,
			config.plugins.hdswebcontrol.aplicatii,
			config.plugins.hdswebcontrol.aplicatii_afara] + ([interval] if interval is not None else [])
		self._initiale = [c.value for c in self._campuri]
		self.list = [
			getConfigListEntry(_("Enable the web interface"), config.plugins.hdswebcontrol.activ),
			getConfigListEntry(_("Enable the web terminal"), config.plugins.hdswebcontrol.terminal),
			getConfigListEntry(_("Port TCP"), config.plugins.hdswebcontrol.port),
			getConfigListEntry(_("Aplicații de telefon"), config.plugins.hdswebcontrol.aplicatii),
			getConfigListEntry(_("Acces din afara casei"), config.plugins.hdswebcontrol.aplicatii_afara),
		]
		if interval is not None:
			self.list.append(getConfigListEntry(_("Actualizarea imaginii pe prima pagină web"), interval))
		self["config"].list = self.list

		self._actualizeazaGhid()
		self._actualizeazaBrowsere()
		self._actualizeazaTextJeton()
		getattr(self, "onLayoutFinish", []).append(self._tasteMarite)

	def _tasteMarite(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): colored keys split the row according
		to their texts, each on a row (at 125 % "Disconnect browsers" moved to two rows). At 100 % nothing
		changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			if getattr(self, "parsedSkin", None) is None:
				# shape from the HDSatelit skin (skin.xml): the key row is of the frame, which has space for it even at enlarged
				# text; splitting would only move the texts, not the colored bars of the frame
				return
			taste = []
			for k in ("key_red", "key_green", "key_yellow", "key_blue"):
				for r in getattr(self, "renderer", ()):
					if getattr(r, "source", None) is self[k] and getattr(r, "instance", None) is not None:
						taste.append((r.instance, self[k].getText()))
			MT.imparteRandul(MT.Asezare(self), taste)
		except Exception as e:
			print("[HdsWebControlSetup] textul marit: %s" % e)

	def _parolaWeb(self):
		try:
			from Plugins.Extensions.HdsWebControl.plugin import parolaWebCeruta
			return parolaWebCeruta()
		except Exception as eroare:
			print("[HdsWebControlSetup] parola din reteaua de acasa: %s" % eroare)
			return False

	def _actualizeazaGhid(self):
		"""Text under settings: address and whether the user's password is required at home (set in Receiver password)."""
		if self._parolaWeb():
			parola = _("Ai pus parolă pentru interfața web: browserul o cere o dată (o scoți în Setări > Rețea > "
				"Parola receptorului).")
		else:
			parola = _("Din rețeaua de acasă nu se cere nici cod, nici parolă.")
		if self._adresa:
			ghid = _("Deschide în browser adresa %s.") % self._adresa
		else:
			ghid = _("Deschide în browser adresa receptorului, cu portul de mai sus.")
		self["ghid"].setText("%s %s %s" % (ghid, parola, _("Activarea și portul se aplică după repornirea "
			"interfeței.")))
		self._actualizeazaAplicatii()

	# ------------------------------------------------------------------ phone apps (aplicatii_web.py)
	def _actualizeazaAplicatii(self):
		"""Label under the key for scripts, after the "Phone apps" and "Access from outside home" rows: on, what
		you write in the app from home (only address) and from outside (root and password for apps, created now, for
		the first time) and connected apps; off, what the row is used for."""
		if not config.plugins.hdswebcontrol.aplicatii.value:
			self["aplicatii"].setText(_("Aplicațiile obișnuite de telefon pentru receptoare Enigma2 (canale, telecomandă, ghid, "
				"înregistrări) primesc răspuns după ce pornești rândul de mai sus."))
			return
		try:
			parola = aplicatii_web.parola()
			vazute = aplicatii_web.vazute()
		except Exception as eroare:
			print("[HdsWebControlSetup] parola pentru aplicatii: %s" % eroare)
			parola, vazute = "?", []
		if self._parolaWeb():
			# with the user's password checked at the web interface, apps require it at home too (aplicatii_web._gate)
			randuri = [_("Aplicații de telefon: și acasă scrii utilizatorul root și parola ta (pusă în Parola "
				"receptorului).")]
		else:
			randuri = [_("Aplicații de telefon: acasă scrii în aplicație numai adresa receptorului, fără utilizator și "
				"parolă.")]
		if config.plugins.hdswebcontrol.aplicatii_afara.value:
			randuri.append(_("Din afara casei: utilizatorul root și parola %s.") % parola)
		else:
			randuri.append(_("Din afara casei: oprit (rândul de mai sus). Pornit, cere utilizatorul root și parola %s.")
				% parola)
		if vazute:
			nume = ["%s (%s)" % (_(v["nume"]), v["adresa"]) for v in vazute[-_APLICATII_PE_ECRAN:]]
			randuri.append(_("Conectate: %s") % ", ".join(nume))
		self["aplicatii"].setText("\n".join(randuri))

	def _parolaNouaAplicatii(self, raspuns=True):
		if not raspuns:
			return
		aplicatii_web.parolaNoua()
		self._ascundeSecrete()

	def _comutaArata(self):
		if self._arata:
			self._ascundeSecrete()
		else:
			self._arataSecrete()

	def _arataSecrete(self):
		self._arata = True
		self._ceasArata.stop()
		self._actualizeazaAplicatii()
		self._actualizeazaTextJeton()

	def _ascundeSecrete(self):
		self._ceasArata.stop()
		self._arata = True
		self._actualizeazaAplicatii()
		self._actualizeazaTextJeton()

	def _laAscundere(self):
		# Other options and confirmations are windows of this screen. The five minutes continue there as well.
		if not self._dialogPropriu:
			self._ascundeSecrete()

	def _deschideDialog(self, callback, ecran, *args, **kwargs):
		self._dialogPropriu += 1
		def inchis(*raspuns):
			self._dialogPropriu = max(0, self._dialogPropriu - 1)
			if callback is not None:
				return callback(*raspuns)
		try:
			dialog = self.session.openWithCallback(inchis, ecran, *args, **kwargs)
		except Exception:
			self._dialogPropriu = max(0, self._dialogPropriu - 1)
			raise
		if dialog is None:
			self._dialogPropriu = max(0, self._dialogPropriu - 1)
		return dialog

	# ------------------------------------------------------------------ connected browsers
	def _actualizeazaBrowsere(self):
		try:
			lista = obtineAsociere().listaBrowsere()
		except Exception as eroare:
			print("[HdsWebControlSetup] lista browserelor: %s" % eroare)
			lista = []
		# the same list for browsers and for the future phone app (`tip` field, asociere.py)
		self._are_aplicatii = any(b.get("tip") == "aplicatie" for b in lista)
		if not lista:
			self["browsere"].setText(_("Niciun browser intrat cu parolă."))
			return
		if self._are_aplicatii:
			randuri = [_("Browsere și telefoane conectate (%d):") % len(lista)]
		else:
			randuri = [_("Browsere conectate (%d):") % len(lista)]
		for b in lista[:_BROWSERE_PE_ECRAN]:
			rand = b.get("nume", "Browser")
			if b.get("tip") == "aplicatie":
				rand = _("Telefon: %s") % rand
			if b.get("adresa"):
				rand += ", " + b["adresa"]
			rand += ", " + _("din %s") % time.strftime("%d.%m.%Y", time.localtime(b.get("creat", 0)))
			randuri.append("  " + rand)
		if len(lista) > _BROWSERE_PE_ECRAN:
			randuri.append("  " + _("și încă %d") % (len(lista) - _BROWSERE_PE_ECRAN))
		self["browsere"].setText("\n".join(randuri))

	def _intreabaDeconectare(self):
		from Screens.MessageBox import MessageBox
		if self._are_aplicatii:
			intrebare = _("Deconectezi toate browserele și telefoanele? Cu parola pusă, fiecare o cere din nou.")
		else:
			intrebare = _("Deconectezi toate browserele? Cu parola pusă, fiecare o cere din nou.")
		self._deschideDialog(self._deconecteazaToate, MessageBox, intrebare, MessageBox.TYPE_YESNO, default=False)

	def _deconecteazaToate(self, raspuns):
		if not raspuns:
			return
		numar = obtineAsociere().deconecteazaToate()
		print("[HdsWebControlSetup] browsere deconectate: %d" % numar)
		self._actualizeazaBrowsere()

	# ------------------------------------------------------------------ key for scripts
	def _actualizeazaTextJeton(self):
		# script requests to /api/... need this key (token=
		# parameter); displayed here so the programmer can copy it. The regular browser does not need it.
		cheie = config.plugins.hdswebcontrol.token.value
		self["jeton"].setText(_("Cheie pentru scripturi (doar pentru programatori): %s") % cheie)

	def _alteOptiuni(self):
		from Screens.ChoiceBox import ChoiceBox
		self._deschideDialog(self._optiuneAleasa, ChoiceBox, title=_("Alte opțiuni"), list=[
			(_("Cheie nouă pentru panoul web"), "cheie"),
			(_("Parolă nouă pentru aplicații"), "parola_aplicatii"),
		])

	def _optiuneAleasa(self, alegere):
		if not alegere:
			return
		if alegere[1] == "arata":
			self._arataSecrete()
		elif alegere[1] == "ascunde":
			self._ascundeSecrete()
		elif alegere[1] == "cheie":
			from Screens.MessageBox import MessageBox
			self._deschideDialog(self._regenereazaJeton, MessageBox,
				_("Faci o cheie nouă pentru panoul web? Cheia veche nu mai merge, iar browserele intrate cu parolă o "
				"cer din nou."), MessageBox.TYPE_YESNO, default=False)
		elif alegere[1] == "parola_aplicatii":
			from Screens.MessageBox import MessageBox
			self._deschideDialog(self._parolaNouaAplicatii, MessageBox,
				_("Faci o parolă nouă pentru aplicații? Din afara casei, aplicațiile care o folosesc pe cea veche nu mai "
				"primesc răspuns până nu scrii în ele parola nouă."), MessageBox.TYPE_YESNO, default=False)

	def _regenereazaJeton(self, raspuns=True):
		if not raspuns:
			return
		# the same new key as in the /interface-web web page (HdsWebControl/internet_web.py): the key and all associated
		# devices; none remain from the TV. The key is not written in the log.
		from Plugins.Extensions.HdsWebControl.internet_web import cheieNouaPanou
		numar = cheieNouaPanou(config, configfile, obtineAsociere())
		print("[HdsWebControlSetup] cheie noua pentru panoul web; aparate deconectate: %d" % numar)
		self._ascundeSecrete()
		self._actualizeazaBrowsere()
		from Screens.MessageBox import MessageBox
		if self._parolaWeb():
			mesaj = _("Cheia nouă pentru panoul web e făcută. Fiecare browser cere din nou parola ta.")
		else:
			mesaj = _("Cheia nouă pentru panoul web e făcută. Din rețeaua locală, telefoanele și browserele intră "
				"direct, ca până acum.")
		self._deschideDialog(None, MessageBox, mesaj, MessageBox.TYPE_INFO, timeout=20)

	def salveaza(self):
		for c in self._campuri:
			c.save()
		self.close(True)

	def anuleaza(self):
		for c, valoare in zip(self._campuri, self._initiale):
			c.value = valoare
		self.close(False)
