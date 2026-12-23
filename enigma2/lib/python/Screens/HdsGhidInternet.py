# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Internet TV Guide screen (Media > Internet TV Guide, MENU in guide): user's country and its sources; OK or Green = EPG Import
installed if missing, country sources checked, import started now and daily. Yellow = other country. When country is not
certain, OK asks for country first (the ones found first). Logic: Components/HdsGhidInternet.py; web page: /guide-internet."""
from Components.ActionMap import ActionMap
from Components.Label import Label
from Screens.Screen import Screen
from Components import HdsGhidInternet as G


class HdsGhidInternet(Screen):
	skin = """
	<screen name="HdsGhidInternet" resolution="1920,1080" position="center,center" size="1400,640" title="Ghidul TV din internet">
		<widget name="text" position="30,30" size="1340,476" font="Regular;30" />
		<widget name="key_menu" position="30,515" size="1340,42" font="Regular;26" />
		<widget name="key_red" position="30,574" size="300,46" font="Regular;24" halign="center" valign="center" backgroundColor="#9f1313" />
		<widget name="key_green" position="350,574" size="360,46" font="Regular;24" halign="center" valign="center" backgroundColor="#1f771f" />
		<widget name="key_yellow" position="730,574" size="360,46" font="Regular;24" halign="center" valign="center" backgroundColor="#a08500" />
		<widget name="key_blue" position="1110,574" size="260,46" font="Regular;24" halign="center" valign="center" backgroundColor="#1c4c91" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Ghidul TV din internet"))
		self._stare = {}
		self["text"] = Label("")
		self["key_menu"] = Label(_("MENU · Sursă EPG pe canal și VPN"))
		self["key_red"] = Label(_("Înapoi"))
		self["key_green"] = Label(_("Pornește"))
		self["key_yellow"] = Label(_("Altă țară"))
		self["key_blue"] = Label(_("Countries"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "MenuActions", "InfoActions"], {
			"cancel": self.close,
			"red": self.close,
			"ok": self._porneste,
			"green": self._porneste,
			"yellow": self._altaTara,
			"blue": self._tari,
			"menu": self._optiuni,
			"info": self._local,
		}, -1)
		G.asculta(self._arata)
		self._timerImport = None
		self.onClose.append(self._inchide)
		self.onLayoutFinish.append(self._arata)

	def _inchide(self):
		G.lasa(self._arata)
		if self._timerImport is not None:
			self._timerImport.stop()
			self._timerImport.callback.remove(self._progres)

	def _progres(self):
		self._arata(True)

	def _arata(self, progres=False):
		try:
			date = G.progresImport() if progres else None
			if date and date["import_activ"]:
				self._stare.update(date)
			else:
				self._stare = G.stare()
			self["text"].setText(G.textStare(self._stare))
			if self._stare.get("import_activ"):
				if self._timerImport is None:
					from enigma import eTimer
					self._timerImport = eTimer()
					self._timerImport.callback.append(self._progres)
				self._timerImport.start(1000, True)
			elif self._timerImport is not None:
				self._timerImport.stop()
		except Exception as e:
			print("[HdsGhidInternet] %r" % (e,))
			self["text"].setText(_("Eroare pe receptor."))
		self["key_green"].setText(_("Download now") if self._stare.get("bifate") or self._stare.get("pe_canale") else _("Pornește"))

	def _local(self):
		if self._stare.get("oferta_locala") and not self._stare.get("in_lucru"):
			text = G.pornesteLocal(self.session)
			if text:
				from Screens.MessageBox import MessageBox
				self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=8)
			self._arata()

	def _porneste(self):
		s = self._stare
		if s.get("in_lucru"):
			return
		if s.get("bifate") or s.get("pe_canale"):
			text = G.descarcaAcum(self.session)
			if text:
				from Screens.MessageBox import MessageBox
				self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=8)
				self._arata()
			return
		if s.get("tara") and s.get("are_sursa"):
			self._cu(s["tara"])
		else:
			self._altaTara()

	def _altaTara(self):
		s = self._stare
		primele = [c["cod"] for c in s.get("candidati", []) if c.get("are")]
		lista = [(G.numeTara(c), c) for c in primele]
		lista += [(t["nume"], t["cod"]) for t in s.get("tari", []) if t["cod"] not in primele]
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._ales, ChoiceBox, title=_("Țara ghidului TV din internet"), list=lista)

	def _ales(self, ales):
		if ales:
			self._cu(ales[1])

	def _cu(self, tara):
		text = G.porneste(tara, self.session)
		if text:
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=8)
		self._arata()

	def _tari(self):
		if self._stare.get("in_lucru"):
			return
		# The detected country may have no guide, or no installed source.
		disponibile = {t["cod"] for t in self._stare.get("tari", [])}
		if not disponibile:
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, _("Lista e goală."), MessageBox.TYPE_INFO, timeout=8)
			return
		self._alese = disponibile.intersection(G.tariAlese(self._stare.get("tara", "")))
		try:
			self._multiple = bool(G._config().usage.hds_epg_multiple_countries.value)
		except (AttributeError, KeyError):
			self._multiple = False
		self._alegeTari()

	def _optiuni(self):
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._optiune, ChoiceBox, title=_("Ghidul TV din internet"),
			list=[(_("Sursă EPG pe canal"), "channel"), (_("VPN înaintea importului"), "vpn")])

	def _optiune(self, ales):
		if not ales:
			return
		if ales[1] == "vpn":
			self._vpn()
			return
		from Screens.ChoiceBox import ChoiceBox
		from Screens.MessageBox import MessageBox
		state = G.sursaCanal(self.session)
		if not state or len(state["lista"]) < 2:
			self.session.open(MessageBox, _("Alege un canal și verifică sursele XMLTV din EPG Import."),
				MessageBox.TYPE_INFO, timeout=8)
			return
		index = next(i for i, item in enumerate(state["lista"]) if item[1] == state["ales"])
		self.session.openWithCallback(lambda item: self._sursaAleasa(state["cheie"], item), ChoiceBox,
			title=_("Sursă EPG pentru %s") % state["nume"], list=state["lista"], selection=index)

	def _sursaAleasa(self, key, item):
		if item is None:
			return
		from Screens.MessageBox import MessageBox
		try:
			G.alegeSursaCanal(self.session, key, item[1])
		except (ValueError, OSError) as exc:
			self.session.open(MessageBox, str(exc) if isinstance(exc, ValueError) else _("Eroare pe receptor."),
				MessageBox.TYPE_ERROR, timeout=8)
			return
		self._arata()
		self.session.open(MessageBox, _("Alegerea se aplică la următorul import."), MessageBox.TYPE_INFO, timeout=5)

	def _vpn(self):
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._vpnAles, ChoiceBox, title=_("VPN înaintea importului"),
			list=[(_("Da"), True), (_("Nu"), False)])

	def _vpnAles(self, ales):
		if ales is not None:
			G.seteazaVpnImport(ales[1])
			self._arata()

	def _alegeTari(self):
		from Screens.ChoiceBox import ChoiceBox
		lista = [(_("Multiple countries: %s") % (_("Yes") if self._multiple else _("No")), "mode")]
		if self._alese:
			lista.insert(0, (_("Save and start"), "save"))
		lista += [("[%s] %s" % ("x" if t["cod"] in self._alese else " ", t["nume"]), t["cod"])
			for t in self._stare.get("tari", [])]
		titlu = _("TV guide countries") if self._alese else _("Choose countries from the list.")
		self.session.openWithCallback(self._tariAlese, ChoiceBox, title=titlu, list=lista, selection=0 if self._alese else 1)

	def _tariAlese(self, ales):
		if not ales:
			return
		cod = ales[1]
		if cod == "save":
			# Revalidate delayed callbacks before saving or starting an import.
			valide = [t for t in sorted(self._alese) if G.areSursa(t)]
			try:
				if not valide:
					raise ValueError(_("Choose countries from the list."))
				G.seteazaTari(valide, self._multiple)
			except ValueError as e:
				from Screens.MessageBox import MessageBox
				self.session.openWithCallback(lambda *a: self._alegeTari(), MessageBox, str(e), MessageBox.TYPE_ERROR, timeout=8)
				return
			self._alese = set(valide)
			tara = self._stare.get("tara")
			self._cu(tara if tara in valide else valide[0])
			return
		if cod == "mode":
			self._multiple = not self._multiple
		elif cod in self._alese:
			self._alese.remove(cod)
		else:
			self._alese.add(cod)
		self._alegeTari()
