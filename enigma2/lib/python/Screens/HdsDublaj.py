# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from enigma import eTimer
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.ActionMap import ActionMap
from Components.config import ConfigSelection, ConfigSelectionNumber, ConfigYesNo, ConfigText, ConfigPassword
from Components.Label import Label
from Components import HdsDublaj as D


class HdsDublaj(Screen, ConfigListScreen):
	skin = """<screen name="HdsDublaj" position="center,center" size="1080,640">
		<widget name="config" position="24,18" size="1032,420" font="Regular;27" secondfont="Regular;25" itemHeight="46" scrollbarMode="showOnDemand" />
		<widget name="nota" position="24,448" size="1032,70" font="Regular;25" />
		<widget name="stare" position="24,520" size="1032,56" font="Regular;23" />
		<widget name="rosu" position="24,582" size="310,44" font="Regular;26" foregroundColor="#ff7777" />
		<widget name="verde" position="280,582" size="260,44" font="Regular;26" foregroundColor="#88ef88" />
		<widget name="albastru" position="819,582" size="246,44" font="Regular;24" foregroundColor="#77bbff" />
		<widget name="galben" position="556,582" size="260,44" font="Regular;26" foregroundColor="#ffdf77" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Dublaj vocal"))
		d = D.valori()
		self.curent = d["motor"]
		self.contVazut = 0
		self.campuri = {k: ConfigYesNo(default=d[k]) for k in ("activ", "vizibil", "personaje", "server")}
		self.campuri.update(motor=ConfigSelection(list(D.nume().items()), default=self.curent),
			voce=ConfigSelection(D.voci(self.curent), default=d["voce"]),
			viteza=ConfigSelectionNumber(50, 200, 5, default=d["viteza"]),
			volum=ConfigSelectionNumber(0, 100, 5, default=d["volum"]),
			volum_voce=ConfigSelectionNumber(20, 200, 10, default=d["volum_voce"]),
			ton=ConfigSelection(D.tonuri(), default=d["ton"]),
			regiune=ConfigText(default=d["regiune"], fixed_size=False),
			identificator=ConfigText(default=d["identificator"], fixed_size=False))
		self.secret = ConfigPassword(default="", fixed_size=False)
		from Components.HdsTraducereSubtitrari import initConfig
		sincron = initConfig().sincron
		self.sincron = ConfigSelection(default=sincron.value, choices=list(sincron.choices.choices))
		self["rosu"] = Label(_("Renunță"))
		self["verde"] = Label(_("Salvează"))
		self["albastru"] = Label("")
		self["galben"] = Label(_("Ascultă mostra"))
		self["stare"] = Label("")
		self["nota"] = Label("")
		ConfigListScreen.__init__(self, [], session=session, on_change=self.schimba)
		self.lista()
		self["taste"] = ActionMap(["ColorActions", "OkCancelActions"], {
			"green": self.salveaza, "red": self.close, "cancel": self.close, "yellow": self.mostra, "blue": self.instaleaza}, -2)
		self.ceas = eTimer()
		self.ceas.callback.append(self.stare)
		self.ceas.start(350, False)
		self.onClose.append(self.opreste)

	def stare(self):
		self["stare"].setText(D.stare())
		if self.curent == "elevenlabs":
			D.cont()
			if self.contVazut != D._cont["versiune"]:
				# the voices of the account and its characters came
				self.contVazut = D._cont["versiune"]
				voce = self.campuri["voce"].value
				alegeri = D.voci("elevenlabs")
				self.campuri["voce"].setChoices(alegeri, default=voce if voce in [v for v, _n in alegeri] else alegeri[0][0])
				self.lista()

	def opreste(self):
		self.ceas.stop()
		D.opreste("mostra")

	def lista(self):
		labels = D.etichete()
		rows = [(labels[k], self.campuri[k]) for k in D.CAMPURI if
			(k != "server" or D.P.pc()) and (k not in ("voce", "ton") or self.curent != "auto") and (k != "regiune" or self.curent == "azure") and (k != "identificator" or self.curent == "elevenlabs")]
		rows.append((_("Imaginea și traducerea"), self.sincron))
		if self.curent not in D.FARA_CHEIE:
			rows.append((D.etichetaCheie(self.curent), self.secret))
		self["config"].setList(rows)
		self["nota"].setText(D.nota(self.curent))
		self["albastru"].setText(_("Instalează vocea") if self.curent == "piper" else "")

	def instaleaza(self):
		if self.curent == "piper":
			D.opreste("mostra")
			D.P.cere(self.campuri["voce"].value)

	def schimba(self):
		m = self.campuri["motor"].value
		if m != self.curent:
			self.curent = m
			self.secret.value = ""
			self.contVazut = 0
			self.campuri["voce"].setChoices(D.voci(m), default=D.voceImplicita(m))
			self.campuri["ton"].value = D.tonImplicit(m, D.voceImplicita(m))		# the tone goes with the voice
			self.lista()

	def date(self):
		self.schimba()
		return {k: c.value for k, c in self.campuri.items()}

	def mostra(self):
		D.mostra(self.date(), self.secret.value.strip())

	def salveaza(self):
		D.salveaza(self.date(), self.secret.value.strip())
		if self.sincron.isChanged():
			from Components.HdsImagineIntarziata import puneSincron
			puneSincron(self.sincron.value)
		self.close()
