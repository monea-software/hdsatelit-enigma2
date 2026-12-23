# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInstalareDisc.py (PCP1312A, 15.12.2026; Eduard 16:18/16:25): „Instalează pe disc” al lui HD Satelit OS, ca la instalarea Windows.
# Lista discurilor si a partitiilor (marime, sistem de fisiere, eticheta, spatiul nealocat; Windows, EFI si Recuperare marcate),
# cu butoanele: VERDE Instalează aici (pe spatiul nealocat sau pe o partitie, care se sterge intai), ROSU Șterge partiția,
# GALBEN Formatează, ALBASTRU Partiție nouă, MENU: Tot discul si Extinde. Fiecare stergere/formatare/instalare cere confirmare cu numele
# discului si al partitiei. Stickul de pe care ruleaza sistemul e protejat. Lucrul pe discuri: /usr/sbin/hds-instaleaza (pe un fir).
from .HdsPornirePC import _Baza_Ecran
from Components import HdsInstalareDisc as I
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText


class HdsInstalareDisc(_Baza_Ecran):
	def __init__(self, session):
		_Baza_Ecran.__init__(self, session, _("Instalează pe disc"))
		self["key_red"] = StaticText(_("Șterge partiția"))
		self["key_green"] = StaticText(_("Instalează aici"))
		self["key_yellow"] = StaticText(_("Formatează"))
		self["key_blue"] = StaticText(_("Partiție nouă"))
		self["actii_disc"] = ActionMap(["ColorActions", "MenuActions"], {
			"red": self.sterge, "yellow": self.formateaza, "blue": self.nou, "menu": self.meniu}, -3)
		self["actions"].actions["red"] = self.sterge
		self.info = {}
		self.onFirstExecBegin.append(self.reincarca)

	def reincarca(self):
		self.info = I.citeste()
		if "eroare" in self.info:
			self["lista"].setList([])
			self["nota"].setText(_("Nu pot citi discurile: %s") % self.info["eroare"])
			return
		self["lista"].setList(I.randuri(self.info, _))
		self["nota"].setText(_("Alegi un spațiu nealocat sau o partiție și apeși VERDE. Partițiile Windows, EFI și Recuperare rămân neatinse dacă nu le ștergi tu. MENU: Tot discul, Extinde."))

	def _ales_tot(self):
		r = self._ales()
		return r if r else (None, None, None)

	def _nume_parte(self, d, p):
		return _("partiția %(nr)d (%(fel)s, %(marime)s) de pe discul %(disc)s") % {
			"nr": p["nr"], "fel": _(I.NUME_FEL.get(p["fel"], p["fel"])), "marime": I.marime(p["marime"]), "disc": d["model"]}

	def _ruleaza(self, argumente, mesaj_lucru, mesaj_gata):
		self["nota"].setText(mesaj_lucru)
		self["lista"].setList([])

		def gata(rezultat):
			bun, text = rezultat
			self.mesaj(mesaj_gata if bun else (_("Nu a mers: %s") % text), eroare=not bun, durata=0 if bun else 15)
			self.reincarca()
		self.pe_fir(lambda r: I.comanda(argumente), gata)

	# VERDE: instalează aici
	def alege(self):
		fel, d, e = self._ales_tot()
		if fel is None:
			return
		if d["sursa"]:
			return self.mesaj(_("De pe acest disc rulează HD Satelit OS acum: nu se instalează peste el."), eroare=True)
		if fel == "disc":
			return self.tot_discul()
		if fel == "liber":
			if not I.poate_instala_liber(self.info, d, e):
				return self.mesaj(self._de_ce_nu(d, e), eroare=True, durata=15)
			return self.intreaba(_("Instalez HD Satelit OS în spațiul nealocat de %(m)s de pe discul %(d)s? Partițiile existente rămân neatinse, Windows rămâne în meniul de pornire.") % {"m": I.marime(e["marime"]), "d": d["model"]},
				lambda da: da and self._ruleaza(["instaleaza", "liber", d["cale"], str(e["start"])], _("Instalez HD Satelit OS... (câteva minute, nu opri calculatorul)"), self._gata_instalare()))
		if e["fel"] in ("windows", "efi", "recuperare", "msr"):
			return self.mesaj(_("Pe %s nu se instalează: e a lui Windows. Alege un spațiu nealocat sau „Tot discul” din MENU.") % self._nume_parte(d, e), eroare=True, durata=15)
		self.intreaba(_("Șterg %s și instalez HD Satelit OS în locul ei? Tot ce e pe ea se pierde.") % self._nume_parte(d, e),
			lambda da: da and self._sterge_si_instaleaza(d, e))

	def _de_ce_nu(self, d, z):
		if not self.info.get("uefi"):
			return _("Lângă alt sistem se instalează numai pe calculatoare UEFI. Alege „Tot discul” din MENU.")
		if d["tabel"] != "gpt":
			return _("Discul are tabel MBR: lângă Windows se instalează numai pe discuri GPT. Alege „Tot discul” din MENU.")
		if not any(p["fel"] == "efi" for p in d["parti"]):
			return _("Discul nu are partiție EFI. Alege „Tot discul” din MENU.")
		return _("Spațiul are %(m)s; HD Satelit OS cere cel puțin %(min)s.") % {"m": I.marime(z["marime"]), "min": I.marime(I.MINIM_INSTALARE)}

	def _gata_instalare(self):
		return _("HD Satelit OS e instalat pe disc. Scoate stickul și repornește calculatorul: pornește de pe disc (în meniul de pornire apare „HD Satelit OS”).")

	def _sterge_si_instaleaza(self, d, p):
		def lucreaza(r):
			bun, text = I.comanda(["sterge", d["cale"], str(p["nr"])])
			if not bun:
				return bun, text
			return I.comanda(["instaleaza", "liber", d["cale"], str(p["start"])])
		self["nota"].setText(_("Instalez HD Satelit OS... (câteva minute, nu opri calculatorul)"))
		self["lista"].setList([])

		def gata(rezultat):
			bun, text = rezultat
			self.mesaj(self._gata_instalare() if bun else (_("Nu a mers: %s") % text), eroare=not bun, durata=0 if bun else 15)
			self.reincarca()
		self.pe_fir(lucreaza, gata)

	def tot_discul(self):
		fel, d, e = self._ales_tot()
		if d is None:
			return
		if not I.poate_instala_tot(d):
			return self.mesaj(_("Nu se poate pe acest disc (de pe el rulează sistemul acum sau are sub %s).") % I.marime(I.MINIM_INSTALARE), eroare=True)
		avert = _(" ATENȚIE: pe el e Windows, care se șterge.") if d["windows"] else ""
		self.intreaba(_("Șterg TOT discul %(d)s (%(m)s) și instalez HD Satelit OS pe el?%(a)s") % {"d": d["model"], "m": I.marime(d["marime"]), "a": avert},
			lambda da: da and self._ruleaza(["instaleaza", "tot", d["cale"]], _("Instalez HD Satelit OS pe tot discul... (câteva minute, nu opri calculatorul)"), self._gata_instalare()))

	# ROSU: șterge partiția
	def sterge(self):
		fel, d, e = self._ales_tot()
		if fel != "parte":
			return
		if d["sursa"]:
			return self.mesaj(_("Discul de pe care rulează HD Satelit OS acum e protejat."), eroare=True)
		avert = _(" ATENȚIE: e a lui Windows; fără ea Windows poate să nu mai pornească.") if e["fel"] in ("windows", "efi", "recuperare", "msr") else ""
		self.intreaba(_("Șterg %(p)s? Tot ce e pe ea se pierde.%(a)s") % {"p": self._nume_parte(d, e), "a": avert},
			lambda da: da and self._ruleaza(["sterge", d["cale"], str(e["nr"])], _("Șterg partiția..."), _("Partiția a fost ștearsă.")))

	# GALBEN: formatează
	def formateaza(self):
		fel, d, e = self._ales_tot()
		if fel != "parte" or d["sursa"]:
			return
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(lambda a, d=d, e=e: a and self._formateaza(d, e, a[1]), ChoiceBox,
			title=_("Cu ce sistem de fișiere formatezi %s?") % self._nume_parte(d, e),
			list=[(_("ext4 (Linux, HD Satelit)"), "ext4"), (_("FAT32 (orice calculator, stick)"), "fat32"), (_("NTFS (Windows)"), "ntfs")])

	def _formateaza(self, d, e, fs):
		avert = _(" ATENȚIE: e a lui Windows.") if e["fel"] in ("windows", "efi", "recuperare") else ""
		self.intreaba(_("Formatez %(p)s ca %(fs)s? Tot ce e pe ea se pierde.%(a)s") % {"p": self._nume_parte(d, e), "fs": fs.upper(), "a": avert},
			lambda da: da and self._ruleaza(["formateaza", e["cale"], fs], _("Formatez..."), _("Partiția a fost formatată.")))

	# ALBASTRU: partiție nouă
	def nou(self):
		fel, d, z = self._ales_tot()
		if fel != "liber" or d["sursa"]:
			return self.mesaj(_("Alege întâi un spațiu nealocat."), durata=5)
		gb = 1024 ** 3
		lista = [(_("Tot spațiul (%s)") % I.marime(z["marime"]), 0)] + [("%d GB" % m, m * 1024) for m in (4, 8, 16, 32, 64, 128, 256, 512) if m * gb < z["marime"]]
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(lambda a, d=d, z=z: a and self._nou(d, z, a[1]), ChoiceBox, title=_("Cât de mare e partiția nouă?"), list=lista)

	def _nou(self, d, z, mib):
		self.intreaba(_("Fac o partiție nouă (%(m)s, ext4) pe discul %(d)s?") % {"m": I.marime(mib * 1024 ** 2) if mib else I.marime(z["marime"]), "d": d["model"]},
			lambda da: da and self._ruleaza(["nou", d["cale"], str(z["start"]), str(mib), "ext4"], _("Fac partiția..."), _("Partiția a fost făcută.")), True)

	# MENU: Tot discul, Extinde
	def meniu(self):
		fel, d, e = self._ales_tot()
		if d is None:
			return
		from Screens.ChoiceBox import ChoiceBox
		lista = [(_("Instalează pe tot discul (%s)") % d["model"], "tot")]
		if fel == "parte" and e["fel"] in ("ext4", "hds", "gol"):
			lista.append((_("Extinde partiția %d în spațiul liber de după ea") % e["nr"], "extinde"))
		lista.append((_("Citește din nou discurile"), "citeste"))
		self.session.openWithCallback(lambda a, d=d, e=e: a and self._din_meniu(a[1], d, e), ChoiceBox, title=_("Instalează pe disc"), list=lista)

	def _din_meniu(self, ce, d, e):
		if ce == "tot":
			self.tot_discul()
		elif ce == "extinde":
			self.intreaba(_("Extind %s în spațiul liber de după ea?") % self._nume_parte(d, e),
				lambda da: da and self._ruleaza(["extinde", d["cale"], str(e["nr"])], _("Extind partiția..."), _("Partiția a fost extinsă.")), True)
		else:
			self.reincarca()
