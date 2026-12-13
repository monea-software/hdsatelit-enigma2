# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorReglajFin.py - reglajul fin automat al antenei cu motor („Rotirea antenei", tasta 5; pagina web /motor).
#
# Cererea de pe forum (829, ZGEMMA H9.2H SE): antena ajunge pe satelit, dar nu chiar in varful semnalului; omul vrea ca
# receptorul sa caute singur, cu pasi mici, locul cu semnalul cel mai bun si sa se opreasca acolo.
#
# Cum lucreaza (codul nostru):
#   1. masoara semnalul pe satelitul de referinta al ecranului (cel ascultat), cu antena pe loc: trebuie sa fie prins in
#      cel putin 3/4 din citiri si tunerul sa dea calitatea (sau SNR-ul in dB); altfel refuza, fara nicio miscare;
#   2. merge pas cu pas spre vest (un pas DiSEqC pe comanda), cu o masurare scurta dupa fiecare, pana trece de varf si
#      semnalul scade sub prag (sau se pierde) ori pana la PASI_MAX pasi de pornire;
#   3. de acolo merge pas cu pas spre est si masoara intreg la fiecare pas, pana trece de varf si semnalul scade sub prag
#      ori pana la PASI_MAX pasi spre est de pornire. Toate punctele din care se socoteste centrul sunt masurate in
#      aceeasi directie de mers, ca jocul angrenajului sa nu le amestece;
#   4. centrul = media pozitiilor din varf, ponderata cu cat trece fiecare de PRAG_PONDERI (functia centru, fara enigma);
#   5. apropierea finala tot spre est: trece cu JOC pasi spre vest de centru, apoi JOC pasi spre est; masoara din nou;
#   6. daca semnalul de la capat e mai slab decat la pornire, duce antena inapoi la pornire (la fel, cu apropierea
#      spre est) si spune asta;
#   7. la reusita spune nucleului ca antena e pe satelit, cu comanda lui de motor (cea de dinainte, daca o stia, altfel
#      calculata ca in sec.cpp: pozitia memorata legata de satelit sau unghiul USALS din locul scris in Setari tuner).
#      Fara asta, fiecare pas uita pozitia, iar la iesire acordul programului trimitea iar comanda de motor si antena
#      pleca inapoi de pe locul gasit. La o schimbare de satelit comanda pleaca oricum; ca reglajul sa ramana si dupa,
#      pozitia se memoreaza (Galben), ceea ce textul de la sfarsit spune.
#
# Reguli: numai eTimer, nicio asteptare in bucla principala (paznicul opreste enigma2 dupa 60 s de tacere); pasii pleaca
# prin aceleasi functii ca tastele (ComenziMotor: tonul, tensiunea, plafonul de timp, oprirea dubla, acordul de
# referinta la loc); semnalul se citeste numai cu motorul oprit, dupa acordul de referinta si dupa blocare (prima citire
# de dupa blocare se arunca). Orice tasta de comanda, OK, Rosu, pagina web, standby, o inregistrare, cedarea tunerului si
# orice eroare opresc cautarea (ComenziMotor cheama oprit_de_om sau moare).
#
# Modulul nu importa nimic din enigma: ComenziMotor ii da obiectul ei si modulul HdsMotorComenzi (T, HdsGrade,
# satelitText), ca probele de pe PC sa poata pune ceasul si obiectele false.
from Components import DishMath

PASI_MAX = 16
# pasii in plus la intoarcere, ca ultima apropiere sa fie spre est, ca masurarile (jocul angrenajului)
JOC = 3
MASURI_SCURT = 3
MASURI = 6
INTERVAL_MS = 250
# o citire lenta (driverul tine bucla mult): intre citiri de cel putin atatea ori durata ei
RARIRE = 4
BLOCARE_MAX_MS = 3000
ASTEAPTA_MS = 100
# cat mai asteptam acordul de referinta dupa plafonul de timp al pasului
PAS_REZERVA_S = 6.0
# cat timp poate astepta o masurare citirile (citiri foarte lente): apoi socoteste cu ce are
MASURARE_MAX_S = 15.0
PRINS_PORNIRE = 0.75
PRINS_MARGINE = 0.5
TOLERANTA = {"snr": 0.2, "calitate": 1.0}


def N_(text):
	return text


# ------------------------------------------------------------------ socoteala, fara enigma (probele o cheama direct)

def prag(cel_mai_bun, scara):
	"""sub el semnalul e „scazut": marginea varfului (SNR: 3 dB sub cel mai bun; calitatea: jumatate)"""
	return cel_mai_bun - 3.0 if scara == "snr" else cel_mai_bun * 0.5


def pragPonderi(cel_mai_bun, scara):
	"""peste el un punct intra in centru, cu ponderea = cat trece (SNR: 1,5 dB sub cel mai bun; calitatea: 70 %)"""
	return cel_mai_bun - 1.5 if scara == "snr" else cel_mai_bun * 0.7


def centru(puncte, scara):
	"""Pozitia centrului varfului: puncte = [(x, valoare)], valoare None = fara semnal. Se ia numai varful in jurul celui
	mai bun punct (punctele vecine, fara gol, peste pragPonderi), media pozitiilor ponderata cu cat trece fiecare de
	prag. Un varf plat (calitatea pe procente intregi) da mijlocul lui. None daca nu e niciun punct cu semnal."""
	bune = sorted((x, v) for x, v in puncte if v is not None)
	if not bune:
		return None
	maxim = max(v for _x, v in bune)
	# mijlocul celor mai buni (varf plat): indexul din care se intinde varful
	locuri = [i for i, (_x, v) in enumerate(bune) if v == maxim]
	i0 = locuri[len(locuri) // 2]
	p = pragPonderi(maxim, scara)
	st = dr = i0
	while st > 0 and bune[st - 1][1] > p and bune[st - 1][0] == bune[st][0] - 1:
		st -= 1
	while dr < len(bune) - 1 and bune[dr + 1][1] > p and bune[dr + 1][0] == bune[dr][0] + 1:
		dr += 1
	suma = ponderi = 0.0
	for x, v in bune[st:dr + 1]:
		w = v - p
		if w > 0:
			suma += x * w
			ponderi += w
	if ponderi <= 0:
		return float(bune[i0][0])
	return suma / ponderi


def esteMargine(valoare, prinse, cel_mai_bun, dincolo_de_varf, scara):
	"""marginea varfului: semnalul pierdut (prins in mai putin de jumatate din citiri) sau, dupa varf, sub prag"""
	if prinse < PRINS_MARGINE or valoare is None:
		return True
	return dincolo_de_varf and cel_mai_bun is not None and valoare < prag(cel_mai_bun, scara)


# ------------------------------------------------------------------ cautarea

class ReglajFin(object):
	def __init__(self, comenzi, modul, stapan="ecran"):
		self.c = comenzi
		self.M = modul
		self.T = modul.T
		self.stapan = stapan or "ecran"
		self.activ = False
		self._t = None
		self._urmator = None
		self.x = 0
		self.scara = None
		self.m0 = None
		self.faza = ""
		self.x_inceput_est = 0
		# fiecare faza s-a oprit pe o margine adevarata (semnalul scazut sau pierdut) sau la PASI_MAX
		self.margine_vest = False
		self.margine_est = False
		self.puncte = []
		self.cel_mai_bun = None
		self.x_cel_mai_bun = None
		self.orbital = None
		self.cmd_pornire = None
		self._acorduri = 0
		self._termen = 0.0
		self._masurare = None
		# cat a tinut ultima verificare care a citit starea tunerului: asteptarile se raresc dupa ea (driver lent)
		self._durata = 0.0

	# ---------------------------------------------------------------- cronometrul propriu

	def _dupa(self, ms, functie):
		self._urmator = functie
		if self._t is None:
			self._t = self.T.cronometru(self._bate)
		self._t.start(max(1, int(ms)), True)

	def _bate(self):
		functie, self._urmator = self._urmator, None
		if not self.activ or functie is None:
			return
		try:
			functie()
		except Exception as e:
			self.T.jurnal("reglajul fin: exceptie %r" % (e,))
			self._sfarsit(_("Reglajul fin automat s-a oprit din cauza unei erori în receptor."), eroare=True)
			# o comanda putea ramane pe jumatate (tonul oprit, starea „trimite”): oprirea si starea la loc, ca la orice eroare
			try:
				self.c._laEroare(None)
			except Exception:
				pass

	def _pauza(self, minim=ASTEAPTA_MS):
		"""pauza pana la urmatoarea verificare: cel putin `minim`, si de RARIRE ori cat a tinut ultima citire a tunerului"""
		return max(minim, int(self._durata * 1000 * RARIRE))

	def _cronometrat(self, functie):
		"""o verificare care poate citi starea tunerului (ioctl), cu durata ei tinuta minte"""
		inceput = self.T.acum()
		try:
			return functie()
		finally:
			self._durata = max(0.0, self.T.acum() - inceput)

	def _opresteCeasul(self):
		self._urmator = None
		if self._t is not None:
			self._t.stop()

	# ---------------------------------------------------------------- textele

	def _valoare(self, v):
		if v is None:
			return _("fără semnal")
		if self.scara == "snr":
			return "%s dB" % self.M.HdsGrade.numar(v, 1)
		return "%d %%" % int(round(v))

	def _sat(self):
		return self.M.satelitText(self.orbital)

	def _text(self, text):
		self.c._textReglaj(text)

	def _progres(self):
		"""pasul fazei din cati poate face cel mult, ultima masurare si cea mai buna"""
		if self.faza == "vest":
			text = _("Reglaj fin, spre vest %(n)d/%(max)d: %(v)s (cel mai bun %(b)s). OK oprește.")
			n, maxim = -self.x, PASI_MAX
		else:
			text = _("Reglaj fin, spre est %(n)d/%(max)d: %(v)s (cel mai bun %(b)s). OK oprește.")
			n, maxim = self.x - self.x_inceput_est, PASI_MAX - self.x_inceput_est
		ultim = self.puncte[-1][1] if self.puncte else self.m0
		self._text(text % {"n": n, "max": maxim, "v": self._valoare(ultim), "b": self._valoare(self.cel_mai_bun)})

	# ---------------------------------------------------------------- pornirea

	def porneste(self):
		"""chemata de ComenziMotor cu tunerul luat, acordul de referinta pornit si nucleul liber"""
		c = self.c
		self.activ = True
		self.orbital = int(c.referinta["orbital_position"])
		# comanda de motor a nucleului pentru acest satelit, cat inca o stie (primul pas o uita): la reusita i-o dam inapoi
		sec = self.T.controlSec()
		try:
			if int(sec.hdsKnownRotorPosition(c.slot)) == self.orbital and int(sec.hdsKnownRotorCmd(c.slot)) != -1:
				self.cmd_pornire = int(sec.hdsKnownRotorCmd(c.slot))
		except Exception:
			pass
		if self.cmd_pornire is None:
			try:
				if int(sec.hdsRotorToOrbital(c.slot)) == self.orbital and int(sec.hdsRotorCmd(c.slot)) != -1:
					self.cmd_pornire = int(sec.hdsRotorCmd(c.slot))
			except Exception:
				pass
		self.T.jurnal("reglajul fin porneste pe %s (comanda nucleului %s)" % (self.orbital,
			"%04x" % (self.cmd_pornire & 0xFFFF) if self.cmd_pornire is not None else "nestiuta"))
		self._text(_("Reglaj fin pe %s: măsor semnalul, apoi caut cu pași mici spre vest și spre est (1-5 minute). OK oprește.") % self._sat())
		self._masoara(MASURI, self._dupaPornire)

	def _dupaPornire(self, r):
		if not r["citit"]:
			self._sfarsit(_("Semnalul nu se poate citi pe acest tuner."), eroare=True)
			return
		if r["prinse"] < PRINS_PORNIRE:
			self._sfarsit(_("Pe %s nu e semnal stabil. Adu întâi antena pe satelit (Mergi la satelit sau pași), apoi pornește din nou reglajul fin.") % self._sat(), eroare=True)
			return
		if r["valoare"] is None or (self.scara == "calitate" and r["valoare"] <= 0):
			# fara calitate nu se cauta dupa putere (AGC): puterea poate creste si cand antena se departeaza de satelit
			self._sfarsit(_("Tunerul nu dă calitatea semnalului, deci reglajul fin automat nu are după ce se ghida."), eroare=True)
			return
		self.m0 = r["valoare"]
		self.cel_mai_bun, self.x_cel_mai_bun = self.m0, 0
		self.faza = "vest"
		self._progres()
		self._pas(False, 1, self._dupaPasVest)

	# ---------------------------------------------------------------- faza vest: marginea de vest, cu masurari scurte

	def _dupaPasVest(self):
		self._masoara(MASURI_SCURT, self._dupaMasuraVest)

	def _dupaMasuraVest(self, r):
		if not r["citit"]:
			self._inapoiSiOpreste(_("Semnalul nu s-a mai putut citi; am dus antena înapoi la pornire și am oprit reglajul fin."))
			return
		v = r["valoare"]
		self.puncte.append((self.x, v))
		if v is not None and r["prinse"] >= PRINS_MARGINE and v > self.cel_mai_bun:
			self.cel_mai_bun, self.x_cel_mai_bun = v, self.x
		self._progres()
		dincolo = self.x < self.x_cel_mai_bun
		self.margine_vest = esteMargine(v, r["prinse"], self.cel_mai_bun, dincolo, self.scara)
		if self.margine_vest or self.x <= -PASI_MAX:
			self._incepeEst()
			return
		self._pas(False, 1, self._dupaPasVest)

	# ---------------------------------------------------------------- faza est: punctele centrului, toate spre est

	def _incepeEst(self):
		self.faza = "est"
		self.x_inceput_est = self.x
		self.puncte = []
		self.cel_mai_bun, self.x_cel_mai_bun = None, None
		self._pas(True, 1, self._dupaPasEst)

	def _dupaPasEst(self):
		self._masoara(MASURI, self._dupaMasuraEst)

	def _dupaMasuraEst(self, r):
		if not r["citit"]:
			self._inapoiSiOpreste(_("Semnalul nu s-a mai putut citi; am dus antena înapoi la pornire și am oprit reglajul fin."))
			return
		v = r["valoare"] if r["prinse"] >= PRINS_MARGINE else None
		self.puncte.append((self.x, v))
		if v is not None and (self.cel_mai_bun is None or v > self.cel_mai_bun):
			self.cel_mai_bun, self.x_cel_mai_bun = v, self.x
		self._progres()
		# marginea de est conteaza numai dupa ce s-a vazut semnal in faza asta (la inceput antena poate fi inca in golul de
		# la vest)
		if self.cel_mai_bun is not None and esteMargine(v, r["prinse"], self.cel_mai_bun, self.x > self.x_cel_mai_bun, self.scara):
			self.margine_est = True
			self._gataCautarea()
			return
		if self.x >= PASI_MAX:
			self._gataCautarea()
			return
		self._pas(True, 1, self._dupaPasEst)

	def _plat(self):
		"""calitatea aceeasi in toate punctele cu semnal (tunerele care arata 100 % cum se prinde, forum 829)"""
		bune = [b for _x, b in self.puncte if b is not None]
		return self.scara == "calitate" and len(bune) >= 2 and min(bune) == max(bune)

	def _gataCautarea(self):
		xc = centru(self.puncte, self.scara)
		if xc is None:
			self._inapoiSiOpreste(_("Semnalul s-a pierdut în timpul căutării; am dus antena înapoi la pornire."))
			return
		if self._plat() and not (self.margine_vest and self.margine_est):
			# calitatea e aceeasi peste tot, iar zona cu semnal trece de capatul cautarii: mijlocul ei nu se vede, deci
			# antena nu se muta pe un mijloc inchipuit; se intoarce la pornire, fara intrebarea de memorare
			self.T.jurnal("reglajul fin: calitatea %r peste tot, zona mai lata decat cautarea (vest %s, est %s)" % (
				self.cel_mai_bun, self.margine_vest, self.margine_est))
			self._text(_("Reglaj fin: duc antena înapoi la pornire."))
			text = _("Reglaj fin: tunerul arată %s în toată zona căutată, deci nu se vede unde e mijlocul ei; antena e din nou la pornire.") % self._valoare(self.cel_mai_bun)
			self._mergiLa(0, lambda: self._masoara(MASURI, lambda r: self._dupaInapoi(r, text)))
			return
		tinta = int(round(xc))
		self.T.jurnal("reglajul fin: centrul la %.2f pasi de pornire, puncte %r" % (xc, self.puncte))
		self._text(_("Reglaj fin: duc antena pe locul cel mai bun."))
		self._mergiLa(tinta, lambda: self._masoara(MASURI, self._dupaMasuraFinala))

	def _dupaMasuraFinala(self, r):
		if not r["citit"]:
			self._inapoiSiOpreste(_("Semnalul nu s-a mai putut citi; am dus antena înapoi la pornire și am oprit reglajul fin."))
			return
		v = r["valoare"] if r["prinse"] >= PRINS_PORNIRE else None
		if v is None or v < self.m0 - TOLERANTA[self.scara]:
			self.T.jurnal("reglajul fin: la capat %r, la pornire %r; inapoi la pornire" % (v, self.m0))
			self._text(_("Reglaj fin: duc antena înapoi la pornire."))
			self._mergiLa(0, lambda: self._masoara(MASURI, self._dupaInapoi))
			return
		self._reusita(v)

	def _dupaInapoi(self, r, text_bun=None):
		v = r["valoare"] if r["citit"] and r["prinse"] >= PRINS_PORNIRE else None
		if v is not None and v >= self.m0 - TOLERANTA[self.scara]:
			self._pastreazaInNucleu()
			self._sfarsit(text_bun or _("Reglaj fin: nu am găsit un loc mai bun; antena e din nou la pornire (%s).") % self._valoare(v))
		else:
			self._sfarsit(_("Reglaj fin: antena s-a întors la pornire, dar semnalul e mai slab (%(acum)s, înainte %(inainte)s). Folosește Mergi la satelit.") % {
				"acum": self._valoare(v), "inainte": self._valoare(self.m0)}, eroare=True)

	def _reusita(self, v):
		pastrat = self._pastreazaInNucleu()
		mutata = True
		if self._plat():
			# calitatea aceeasi peste tot unde e semnal (multe tunere arata 100 % cum se prinde, forum 829): centrul e
			# mijlocul zonei cu semnal, iar „de la 100 % la 100 %" n-ar spune nimic
			text = _("Reglaj fin gata: tunerul arată %s în toată zona cu semnal, deci am dus antena în mijlocul ei.") % self._valoare(v)
		elif v <= self.m0 + TOLERANTA[self.scara]:
			mutata = False
			text = _("Reglaj fin gata: antena era deja pe locul cel mai bun (%s).") % self._valoare(v)
		else:
			# fara numele satelitului (e pe randul semnalului): textul si sfatul de pastrare incap pe doua randuri
			text = _("Reglaj fin gata: de la %(inainte)s la %(acum)s.") % {
				"inainte": self._valoare(self.m0), "acum": self._valoare(v)}
		numar = self._pozitieLegata() if pastrat and mutata else None
		if pastrat:
			text_ramane = text + " " + _("Rămâne așa până schimbi satelitul.")
			sfat = self._sfatPastrare()
			if sfat:
				text_ramane += " " + sfat
		else:
			text_ramane = text + " " + _("La ieșire receptorul trimite din nou comanda motorului; ca să rămână, memorează poziția (Galben).")
		if numar is None:
			self._sfarsit(text_ramane)
			return
		# satelitul e legat de pozitia memorata N: pozitia gasita se memoreaza singura in N (ANT0712A, cererea:
		# fara intrebarea "Memorează aici poziția"), dupa ce reglajul s-a terminat. Cat pleaca memorarea, textul spune
		# "Memorez..."; cand a mers, devine rezultatul plus "Poziția N a fost memorată" (memoreaza, text_reglaj). Daca
		# memorarea e refuzata pe loc (lacatul de proba, o inregistrare), ramane sfatul de dinainte.
		self._sfarsit(text + " " + _("Memorez poziția %d în motor, ca să rămână și după ce schimbi satelitul.") % numar)
		try:
			ok, _motiv = self.c._memoreazaDupaReglaj(numar, self.stapan, text_reglaj=text)
		except Exception as e:
			self.T.jurnal("reglajul fin: memorarea pozitiei %d: %r" % (numar, e))
			ok = False
		if not ok:
			self.c._textReglaj(text_ramane)

	def _pozitieLegata(self):
		"""numarul pozitiei memorate de care Setari tuner leaga satelitul (modul avansat, LNB cu DiSEqC 1.2, fara USALS),
		altfel None"""
		try:
			nim = self.T._nims()[self.c.slot]
			if nim.configMode.value == "advanced":
				sat = nim.advanced.sat[self.orbital]
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2" and not sat.usals.value:
					return int(sat.rotorposition.value)
		except Exception:
			pass
		return None

	def _sfatPastrare(self):
		"""cum ramane reglajul si dupa o schimbare de satelit: pozitia memorata legata de satelit (Memoreaza aici pozitia,
		numarul ei) sau, in modul avansat cu USALS, Pastreaza aici pozitia; altfel nimic"""
		numar = self._pozitieLegata()
		if numar is not None:
			return _("Ca să rămână și după: Galben, Memorează aici poziția, numărul %d.") % numar
		try:
			_o, _n, motiv = self.c.pastrarePropusa()
			if not motiv:
				return _("Ca să rămână și după: Galben, Păstrează aici poziția.")
		except Exception:
			pass
		return ""

	# ---------------------------------------------------------------- nucleul afla ca antena e pe satelit

	def _comandaCalculata(self):
		"""comanda de motor pe care nucleul o trimite pentru satelit (sec.cpp:589-641): pozitia memorata din Setari tuner
		(fara USALS), altfel unghiul USALS din locul scris acolo; None daca nu se poate socoti"""
		numar = self._pozitieLegata()
		if numar is not None:
			return numar
		loc = self.T.coordonateUsalsNumere(self.c.slot)
		if loc is None:
			return None
		try:
			return DishMath.gotoAngleValue(DishMath.orbitalToDegrees(self.orbital), loc[0], loc[1])
		except Exception:
			return None

	def _pastreazaInNucleu(self):
		cmd = self.cmd_pornire if self.cmd_pornire is not None else self._comandaCalculata()
		sec = self.T.controlSec()
		pune = getattr(sec, "hdsRestoreRotorPosition", None) if sec is not None else None
		if cmd is None or pune is None:
			self.T.jurnal("reglajul fin: pozitia nu se poate da nucleului (comanda %r)" % (cmd,))
			return False
		try:
			ok = bool(pune(self.c.slot, self.orbital, int(cmd)))
		except Exception as e:
			self.T.jurnal("reglajul fin: hdsRestoreRotorPosition %r" % (e,))
			return False
		if ok:
			self.c.pozitie_stiuta = self.orbital
		return ok

	# ---------------------------------------------------------------- pasii

	def _pas(self, est, pasi, apoi):
		"""pasi DiSEqC intr-o comanda, prin ComenziMotor; apoi() dupa oprire si acordul de referinta la loc"""
		c = self.c
		self._acorduri = c._acorduri_reusite
		self._termen = self.T.acum() + c._plafonPas(pasi) + PAS_REZERVA_S
		self.x += pasi if est else -pasi
		c._pasReglaj(bool(est), pasi, self.stapan)
		self._dupa(ASTEAPTA_MS, lambda: self._asteaptaPas(apoi))

	def _asteaptaPas(self, apoi):
		c = self.c
		if c.tuner is None:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
			return
		# verificarile ieftine intai; _nucleulLucreaza citeste starea tunerului numai in 1,5 s de dupa un acord
		gata = (c.stare == "gata" and c.miscare is None and c._acorduri_reusite > self._acorduri and
			not self._cronometrat(c._nucleulLucreaza))
		if gata:
			apoi()
			return
		if self.T.acum() > self._termen:
			self.T.jurnal("reglajul fin: acordul de referinta nu a venit dupa pas (stare %s)" % c.stare)
			self._sfarsit(_("Tunerul nu a putut fi pregătit după un pas, deci reglajul fin s-a oprit."), eroare=True)
			return
		self._dupa(self._pauza(), lambda: self._asteaptaPas(apoi))

	def _mergiLa(self, tinta, apoi):
		"""antena la pozitia `tinta` (pasi fata de pornire), cu ultima apropiere spre est: spre vest JOC pasi mai mult,
		apoi JOC spre est"""
		d = tinta - self.x
		if d > 0:
			self._pas(True, d, apoi)
		elif d < 0:
			self._pas(False, -d + JOC, lambda: self._pas(True, JOC, apoi))
		else:
			apoi()

	def _inapoiSiOpreste(self, text):
		self._text(_("Reglaj fin: duc antena înapoi la pornire."))
		self._mergiLa(0, lambda: self._sfarsit(text, eroare=True))

	# ---------------------------------------------------------------- masurarea

	def _masoara(self, n, apoi):
		"""n citiri ale semnalului de referinta, cu motorul oprit, dupa blocare (sau dupa BLOCARE_MAX_MS fara blocare);
		apoi(rezultat) cu {"citit", "prinse" (0..1), "valoare" (media, None fara semnal)}"""
		self._masurare = {"n": n, "apoi": apoi, "citiri": [], "inceput": self.T.acum(), "aruncat": False,
			"citit": True}
		self._asteaptaBlocarea()

	def _asteaptaBlocarea(self):
		c, m = self.c, self._masurare
		if c.tuner is None:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
			return
		if c.stare != "gata" or c.miscare is not None or self._cronometrat(c._nucleulLucreaza):
			self._dupa(self._pauza(), self._asteaptaBlocarea)
			return
		stare = self._cronometrat(c.tuner.stareAcord)
		if stare == "TUNING" and (self.T.acum() - m["inceput"]) * 1000 < BLOCARE_MAX_MS:
			self._dupa(self._pauza(), self._asteaptaBlocarea)
			return
		self._dupa(self._pauza(1), self._citeste)

	def _citeste(self):
		c, m = self.c, self._masurare
		if c.tuner is None:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
			return
		semnal, self._durata = c.tuner.semnalProaspat()
		pauza = self._pauza(INTERVAL_MS)
		if not semnal.get("citit"):
			m["citit"] = False
			self._gataMasurarea()
			return
		if semnal.get("prins") and not m["aruncat"]:
			# prima citire de dupa blocare poate fi inca a acordului abia prins
			m["aruncat"] = True
		else:
			m["citiri"].append(semnal)
		if len(m["citiri"]) >= m["n"] or self.T.acum() - m["inceput"] > MASURARE_MAX_S:
			self._gataMasurarea()
			return
		self._dupa(pauza, self._citeste)

	def _gataMasurarea(self):
		m, self._masurare = self._masurare, None
		citiri = m["citiri"]
		rez = {"citit": m["citit"] and bool(citiri), "prinse": 0.0, "valoare": None}
		if rez["citit"]:
			prinse = [s for s in citiri if s.get("prins")]
			rez["prinse"] = float(len(prinse)) / len(citiri)
			if self.scara is None and prinse:
				# scara se alege o data, la pornire: SNR in dB daca tunerul il da la fiecare citire prinsa (mai fin decat
				# procentele intregi ale calitatii), altfel calitatea
				self.scara = "snr" if all(s.get("snr_db") is not None for s in prinse) else "calitate"
			cheie = "snr_db" if self.scara == "snr" else "calitate"
			valori = [float(s[cheie]) for s in prinse if s.get(cheie) is not None]
			if valori:
				rez["valoare"] = sum(valori) / len(valori)
		m["apoi"](rez)

	# ---------------------------------------------------------------- sfarsitul

	def _sfarsit(self, text, eroare=False):
		self._opresteCeasul()
		self._masurare = None
		if not self.activ:
			return
		self.activ = False
		self.T.jurnal("reglajul fin s-a terminat: %s" % text)
		self._text(text)
		self.c._reglajTerminat(eroare)

	def oprit_de_om(self):
		"""o tasta, OK, Rosu sau oprirea din web: cautarea se opreste acolo unde e antena"""
		if not self.activ:
			return
		if self.x == 0:
			text = _("Reglajul fin automat s-a oprit; antena e la pornire.")
		elif self.x > 0:
			text = _("Reglajul fin automat s-a oprit; antena e mutată spre est față de pornire (pași: %d).") % self.x
		else:
			text = _("Reglajul fin automat s-a oprit; antena e mutată spre vest față de pornire (pași: %d).") % -self.x
		self._sfarsit(text)

	def moare(self):
		"""tunerul se da inapoi, standby, cedare, eroare: nicio comanda de aici, oprirea o trimite ComenziMotor"""
		if self.activ:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
