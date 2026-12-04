# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIRezerva: trecerea singura pe internet cand satelitul nu se receptioneaza si intoarcerea pe satelit cand revine,
# plus mesajul pentru canalele DVB-I oprite pentru tara omului.
#
# Cum merge (o bataie la BATAIE_MS pe firul enigma2, pornita de pluginul DVB-I la pornirea sesiunii):
#   - pe un canal de satelit care are si varianta de internet (Components/HdsDvbIDate.legaturaRef) si cu setarea
#     "Trecere singura pe internet" pornita, tunerul fara semnal PRAG_S secunde la rand, cu antena oprita => programul
#     trece pe adresa de internet a canalului (aceeasi lista, acelasi serviciu), cu numele canalului in referinta (bara
#     arata numele, nu adresa .mpd) si un mesaj scurt. Canalul tinut minte ramane cel de satelit;
#   - cat antena e in drum nu se trece pe internet: semnalul lipseste pentru ca antena nu a ajuns, nu pentru ca satelitul
#     nu se receptioneaza. Rotirea in curs pe tunerul programului, dupa nucleu (Mediu.rotire, lib/dvb/sec.cpp): motorul
#     in mers (de la SET_ROTOR_MOVING pana la oprire, inclusiv tinerea pe 18 V si asteptarea semnalului de la capat),
#     comanda notata si motorul inca nepornit (proba de semnal cu antena pe loc si opririle dinaintea comenzii; dupa o
#     proba prinsa starea ramane asa pana la urmatoarea comanda, de aceea se crede cel mult ROTIRE_ANUNTATA_S de la
#     prima vedere) sau o mutare a readucerii (mai jos). Numaratoarea PRAG_S incepe din nou dupa oprirea motorului:
#     trecerea vine numai daca si cu antena oprita satelitul tot nu se receptioneaza. Pe un tuner fara motor (sau pe o
#     imagine fara functiile nucleului) totul ramane ca inainte;
#   - cat merge internetul, transponderul canalului se incearca pe tunerul liber, FARA comanda de motor
#     (HdsMotorTuner.acordFaraMotor, ca verificarea readucerii), la PASI_S; prins de PRINDERI ori la rand => programul se
#     intoarce pe satelit;
#   - regula antenei (15.10): antena nu se roteste des; intai verificarea pe alte transpondere ale aceluiasi satelit.
#     Pe un receptor cu motor, readucerea (Components/HdsMotorPozitie.py) vede programul inlocuit ca program al
#     tunerului, fara semnal (programInlocuit, refSatelit, esteRefRezerva): verificarea pe referinte merge cat imaginea
#     vine de pe internet (tunerul e liber, deci nimic nu se opreste); daca nicio referinta nu se prinde, readucerea
#     cere programul de satelit inapoi (predaSatelitului: internetul se opreste, iar tunerul verificarii pune la loc
#     canalul de satelit, deci nucleul trimite comanda de motor ca pana acum). Pasii rotirilor raman ai readucerii;
#     cat o rotire e in curs, aici nu se trece pe internet;
#   - un zap al omului, standby-ul sau oprirea setarii opresc totul fara alt zap;
#   - un canal DVB-I pornit (din buchetul DVB-I sau prin trecere) si oprit pentru tara omului (incercarea din casa:
#     Components/HdsDvbIIncercare, 403/451/401) => mesajul cu tasta spre setarea VPN (Screens/HdsDvbI.HdsDvbIOprit),
#     cel mult o data la MESAJ_PAUZA_S pe canal; o incercare mai veche de REINCERCARE_S se face din nou la pornire.
#
# Variantele aceluiasi canal pe acelasi satelit (Components/HdsVarianteCanal.py: alt transponder, alt SID, SD / HD,
# criptat / necriptat; in liste se arata numai una): pe acelasi ceas, INAINTEA trecerii pe internet,
#   - programul de satelit nu merge (verdictul ecranului negru, Components/HdsEcranNegru: fara semnal, frecventa goala,
#     postul mutat, fara PMT, criptat nedecriptat, fara imagine; radioul si o bara fara urmaritor: fara semnal PRAG_S
#     secunde) cel putin PRAG_VARIANTA_S secunde => programul trece TACUT pe urmatoarea varianta neincercata, in
#     ordinea listei (cele de pe acelasi transponder sar cand vina e a transponderului: fara semnal, frecventa goala).
#     Nicio varianta nu merge: inapoi pe prima, pana la urmatorul zap (de acolo poate porni trecerea pe internet);
#   - cat urmeaza o varianta, mesajul ecranului negru nu se arata (variantaUrmeaza); varianta care da imagine
#     PRAG_MERGE_S secunde si cea cazuta se noteaza (HdsVarianteCanal.noteaza), ca lista sa o arate data viitoare pe
#     cea care merge;
#   - ca la internet: canalul tinut minte, istoricul si numerele din buchete raman ale omului (playService direct);
#     OK in lista pe canalul inlocuit nu il porneste din nou (inlocuitDe); rotirea antenei, readucerea si standby-ul
#     opresc schimbarea; o varianta aleasa de om la MENU ("Alte variante") nu se inlocuieste pana la urmatorul zap;
#   - DVJ (15.11.2026, AS30): canalul criptat si nimic care sa decripteze (niciun modul CI in slot, niciun modul de
#     acces care ruleaza, niciunul ales care inca porneste: Mediu.faraModul) => variantele criptate (dupa lamedb) nu se
#     mai incearca, numai cele necriptate. Inainte omul cu PRO TV HD la pornire astepta ~30 s la fiecare pornire cat
#     rezerva trecea prin cele trei variante PRO TV, toate criptate. Un modul pornit mai tarziu decripteaza singur
#     canalul acordat, iar la urmatorul zap variantele se incearca din nou;
#   - DVR (15.11.2026, dupa RDS 15caf6979 care trata numai tunerul la 0%): un transponder cazut cu "fara semnal" ramane
#     mort pana la urmatorul zap (variantele de pe el nu se mai incearca, nici dupa o varianta de pe alt transponder).
#     Dupa MORTI_SATELIT transpondere moarte ale satelitului (variantele sunt pe acelasi satelit) restul nu se mai
#     incearca: omul nu mai asteapta ~40 s la zap, ci ~18 s, apoi vine internetul. Polarizarea conteaza (Mediu.polarizari,
#     dupa tensiunea LNB-ului: H si L pe 18 V, V si R pe 13 V): cand toate transponderele moarte sunt pe o singura
#     polarizare (de pilda H mort si V viu, ca pe Octagon), variantele de pe cealalta polarizare se incearca mai departe,
#     pana cade si una de acolo. Fara polarizare stiuta: dupa doua transpondere moarte nimic.
#
# Legatura cu enigma2 sta in Mediu (inlocuit in probele de pe PC); logica e in Paznic.
# Variantele DVB cer hds_variante_singure (Nu); rezerva DVB-I ramane separata (Da).
from __future__ import absolute_import, unicode_literals

import sys
import threading
import time

BATAIE_MS = 2000
PRAG_S = 6                    # satelitul fara semnal atatea secunde: internet (Fara semnal din bara apare la 4 s)
# comanda de motor notata de nucleu si motorul inca nepornit: proba de semnal (16 x 250 ms) cu tonul, tensiunea si
# pauzele ei, plus o bataie; o stare mai veche (proba prinsa, secventa intrerupta) nu mai opreste trecerea
ROTIRE_ANUNTATA_S = 15
PASI_S = (20, 40, 60, 120, 300)   # incercarile transponderului canalului cat merge internetul, apoi la 300 s
PRINDERI = 2                  # citiri cu semnal la rand pentru intoarcere
ASTEPTARE_PROBA_S = 8         # cat se asteapta semnalul la o incercare
MESAJ_PAUZA_S = 30 * 60       # acelasi canal oprit pe tara: mesajul cel mult o data in atat
REINCERCARE_S = 10 * 60       # la pornirea unui canal DVB-I, o incercare mai veche de atat se face din nou
# DRM1: nici pe varianta de internet criptata cu DRM (Components/HdsDvbIIncercare.DRM): receptorul n-o poate reda
STARI_FARA_TRECERE = ("oprit_tara", "adresa_moarta", "drm")
# variantele: verdictele ecranului negru (Components/HdsEcranNegru) dupa care programul trece pe alta varianta
PRAG_VARIANTA_S = 2           # verdictul tine atatea secunde (cu mesajul ascuns cat urmeaza o varianta)
PRAG_MERGE_S = 12             # varianta pornita de rezerva fara niciun verdict atatea secunde: notata ca buna
CODURI_VARIANTA = ("fara_semnal", "frecventa_goala", "post_mutat", "fara_pmt", "criptat", "fara_imagine")
CODURI_TRANSPONDER = ("fara_semnal", "frecventa_goala")   # vina transponderului: variantele de pe el sar
# DVJ: "nimic nu decripteaza" se citeste din nou dupa atatea secunde (modulele, sloturile CI, /proc); un modul ales se
# socoteste "in pornire" atatea secunde de la pornirea rezervei (scriptul lui poate porni procesul dupa enigma2)
MODUL_TINUT_S = 15
MODUL_PORNIRE_S = 120
# DVR: atatea transpondere ale satelitului cazute cu "fara semnal" in acelasi sir de incercari opresc variantele
MORTI_SATELIT = 2
# polarizarea -> tensiunea LNB-ului care o da (circulara stanga ca orizontala, dreapta ca verticala)
TENSIUNE_POLARIZARE = {"H": "H", "L": "H", "V": "V", "R": "V"}
TIPURI_RADIO = (2, 10)


def N_(text):
	return text


T_PE_INTERNET = N_("Satelitul nu se recepționează: %s merge acum de pe internet.")
T_INAPOI = N_("Satelitul se recepționează din nou: %s merge iar de pe satelit.")
T_REFUZ = N_("Accesul la canal a fost refuzat")
T_REFUZ_TEXT = N_("%s: serverul a refuzat accesul (HTTP %d). Codul nu spune singur cauza: poate fi contul, adresa sau o restricție a sursei. Receptorul oprește încercările repetate; poți alege din nou canalul după schimbarea accesului.")
T_OPRIT = N_("Canalul e oprit pentru țara ta")
T_OPRIT_TEXT = N_("%s nu se poate vedea de pe internet de aici: televiziunea a răspuns cu codul %d (acces oprit). Îl poți vedea cu VPN-ul receptorului pornit, cu o adresă din %s. După pornirea VPN-ului, canalul se încearcă din nou singur.")
T_OPRIT_REZERVA = N_("Satelitul nu se recepționează, iar %s nu se poate vedea de pe internet de aici: televiziunea a răspuns cu codul %d (acces oprit). Îl poți vedea cu VPN-ul receptorului pornit, cu o adresă din %s.")
T_MOARTA = N_("Adresa canalului nu mai răspunde")
T_MOARTA_TEXT = N_("%s nu se poate vedea de pe internet: adresa lui din lista DVB-I nu mai răspunde (cod %d). Lista se reîncarcă singură din oră în oră; dacă televiziunea pune o adresă nouă, canalul merge iar.")
T_TARA_LISTEI = N_("țara listei")
T_VPN_NAVIGATOR = N_("Acum VPN-ul duce numai navigatorul: în setarea VPN, la Ce trece prin VPN, alege tot traficul.")


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def cheie(ref):
	"""referinta fara nume, cu campurile ca numere si calea decodata: aceeasi pentru textul scris de noi si pentru
	toString() al nucleului (care o codifica din nou in felul lui); () pentru o referinta goala"""
	p = (ref or "").split(":")
	if len(p) < 10:
		return ()
	campuri = []
	for x in p[:10]:
		try:
			campuri.append(int(x, 16))
		except ValueError:
			campuri.append(x.lower())
	cale = p[10] if len(p) > 10 else ""
	for cod, car in (("%3a", ":"), ("%3A", ":"), ("%20", " "), ("%25", "%")):
		cale = cale.replace(cod, car)
	return tuple(campuri) + (cale,)


def acelasi(a, b):
	return bool(a) and bool(b) and cheie(a) == cheie(b)


def canalDvb(ref):
	"""Canal DVB in direct; un film poate avea tipul 1, dar are cale."""
	k = cheie(ref)
	return len(k) == 11 and k[0] == 1 and not k[10] and not k[1]


def transponderRef(ref):
	""""ns:tsid:onid" (hex, fara zerouri) al unei referinte DVB, ca HdsVarianteCanal.Varianta.tpk; "" altfel"""
	k = cheie(ref)
	if len(k) < 10:
		return ""
	try:
		return "%x:%x:%x" % (k[6], k[4], k[5])
	except TypeError:
		return ""


# ------------------------------------------------------------------ legatura cu enigma2
class Mediu(object):
	"""Tot ce atinge enigma2; probele de pe PC dau unul fals cu aceleasi metode."""

	def __init__(self, sesiune=None):
		self.sesiune = sesiune
		self._inceput = time.monotonic()
		self._modul = {"t": None, "rez": None}

	def acum(self):
		return time.monotonic()

	def varianteSingure(self):
		"""Inlocuirea automata este oprita pana o porneste omul."""
		try:
			from Components import HdsListaSetari  # noqa: F401  (pune setarea, daca lista n-a fost inca deschisa)
			from Components.config import config
			return bool(config.usage.hds_variante_singure.value)
		except Exception:
			return False

	def generatieZap(self):
		return getattr(self._nav(), "hdsGeneratieZap", 0)

	def schimbarePermisa(self):
		"""Nu ia resurse si nu schimba redarea in timpul altor activitati."""
		try:
			if self.standby() or self.sesiune is None or getattr(self.sesiune, "pipshown", False):
				return False
			nav = self._nav()
			if nav is None or nav.getRecordings():
				return False
			service = nav.getCurrentService()
			ts = service and service.timeshift()
			return not (ts and ts.isTimeshiftActive())
		except Exception:
			return False

	def _nav(self):
		try:
			import NavigationInstance
			return NavigationInstance.instance
		except Exception:
			return None

	def refCurent(self):
		nav = self._nav()
		try:
			ref = nav and nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None and ref.valid() else ""
		except Exception:
			return ""

	def semnal(self):
		"""(slot, blocat) pentru programul de acum; (-1, None) cand nu e pe un tuner sau nu se poate citi"""
		try:
			from Components import HdsMotorTuner as T
			serviciu = self._nav().getCurrentService()
			info = serviciu and serviciu.frontendInfo()
			if not info:
				return -1, None
			slot = (info.getFrontendData() or {}).get("tuner_number", -1)
			return slot, bool(T._stareServiciu(info).get("tuner_locked"))
		except Exception:
			return -1, None

	def nivelZero(self):
		"""True cand tunerul programului de acum nu vede nicio purtatoare (nivel si calitate 0, neblocat): satelitul nu
		ajunge deloc la receptor (cablul, LNB-ul fara curent, intrarea tunerului), deci nicio alta varianta de pe el nu
		poate merge; None cand nu se poate citi"""
		try:
			from Components import HdsMotorTuner as T
			serviciu = self._nav().getCurrentService()
			info = serviciu and serviciu.frontendInfo()
			if not info:
				return None
			st = T._stareServiciu(info)
			nivel, calitate = st.get("tuner_signal_power"), st.get("tuner_signal_quality")
			if nivel is None or calitate is None:
				return None
			return int(nivel) == 0 and int(calitate) == 0 and not st.get("tuner_locked")
		except Exception:
			return None

	def transponder(self, slot):
		"""transponderul programului de acum (forma acordului fara motor), citit cat merge"""
		try:
			from Components import HdsMotorTuner as T
			return T.programPeTuner(slot)[0]
		except Exception:
			return None

	def porneste(self, ref_text):
		nav = self._nav()
		if nav is None:
			return
		from enigma import eServiceReference
		try:
			nav.playService(eServiceReference(ref_text), checkParentalControl=False)
		except TypeError:
			nav.playService(eServiceReference(ref_text))

	def opreste(self):
		nav = self._nav()
		if nav is not None:
			nav.stopService()

	def refObiect(self, ref_text):
		from enigma import eServiceReference
		return eServiceReference(ref_text)

	def setari(self):
		from Components import HdsSalvareLista as S
		rez = S.setariMemorie()
		c = sys.modules.get("Components.config")
		el = getattr(c.config.usage, "hds_dvbi_rezerva", None) if c is not None else None
		if el is not None:
			rez["rezerva"] = "da" if el.value else "nu"
		return rez

	def legatura(self, ref):
		from Components import HdsDvbIDate as D
		return D.legaturaRef(ref)

	def canalDvbI(self, ref):
		from Components import HdsDvbIDate as D
		return D.canalUrl(D.urlDinRef(ref))

	def stareUrl(self, url):
		from Components import HdsDvbIDate as D
		return D.stareUrl(url)

	def readucere(self):
		"""starea readucerii antenei (Components/HdsMotorPozitie.stareReaducere), fara sa incarce modulul"""
		m = sys.modules.get("Components.HdsMotorPozitie")
		try:
			return m.stareReaducere() if m is not None else {"activa": False}
		except Exception:
			return {"activa": False}

	def motorMerge(self, slot):
		try:
			from Components import HdsMotorTuner as T
			sec = T.controlSec()
			return sec is not None and int(sec.hdsRotorMovingSlot()) == slot
		except Exception:
			return False

	def rotire(self, slot):
		"""ce face motorul tunerului `slot` dupa nucleu (lib/dvb/sec.cpp): ("merge", None) cat motorul e in mers;
		("anuntata", (de_la, la, comanda)) cand comanda e notata (hdsNoteRotorMovement), dar motorul inca nu a pornit
		(ceasul miscarii porneste la SET_ROTOR_MOVING, dupa proba de semnal); ("", None) altfel, pe un tuner fara motor
		si pe o imagine fara functiile nucleului"""
		try:
			from Components import HdsMotorTuner as T
			sec = T.controlSec()
			if sec is None:
				return "", None
			misca = int(sec.hdsRotorMovingSlot()) == slot
			if not sec.hdsRotorInfoValid(slot):
				return ("merge", None) if misca else ("", None)
			trecut = int(sec.hdsRotorElapsedMs(slot))
			oprit = int(sec.hdsRotorStoppedMs(slot))
			if misca or (trecut >= 0 and oprit < 0):
				return "merge", None
			if trecut < 0 and oprit < 0:
				return "anuntata", (int(sec.hdsRotorFromOrbital(slot)), int(sec.hdsRotorToOrbital(slot)),
					int(sec.hdsRotorCmd(slot)))
		except Exception:
			pass
		return "", None

	def standby(self):
		try:
			from Screens import Standby
			return Standby.inStandby is not None
		except Exception:
			return False

	def internetMerge(self):
		try:
			from Components import HdsStareRetea
			return HdsStareRetea.internet()
		except Exception:
			return None

	def anunta(self, text):
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text, MessageBox.TYPE_INFO, 6, "HdsDvbIRezerva")
		except Exception as e:
			print("[HdsDvbIRezerva] mesajul: %r" % (e,))

	def mesajOprit(self, titlu, text, cu_vpn, la_inchidere):
		if self.sesiune is None:
			return
		try:
			from Screens.HdsDvbI import HdsDvbIOprit
			self.sesiune.openWithCallback(la_inchidere, HdsDvbIOprit, text, titlu, cu_vpn)
		except Exception as e:
			print("[HdsDvbIRezerva] ecranul canalului oprit: %r" % (e,))

	def vpnNumaiNavigator(self):
		try:
			from Components import HdsVpn
			s = HdsVpn.stare()
			return s.get("legatura") == "conectat" and s.get("mod") == "navigator"
		except Exception:
			return False

	def verdict(self):
		"""(urmarit, verdict) al ecranului negru pentru programul de acum (Components/HdsEcranNegru, _STARE pus de
		urmaritorul barii); urmarit False cand urmaritorul lipseste (alt skin, modul lipsa)"""
		m = sys.modules.get("Components.HdsEcranNegru")
		try:
			st = getattr(m, "_STARE", None) if m is not None else None
			if not st or st.get("legatura") is None:
				return False, None
			return True, st.get("verdict")
		except Exception:
			return False, None

	def variante(self, ref):
		"""celelalte variante ale canalului pe acelasi satelit, in ordinea listei: [(referinta, transponder)]"""
		try:
			from Components import HdsVarianteCanal as V
			return [(v.ref, v.tpk) for v in V.alternative(ref)]
		except Exception as e:
			print("[HdsDvbIRezerva] variantele: %r" % (e,))
			return []

	def varianteCriptate(self, ref):
		"""cheile (cheie()) variantelor criptate ale canalului `ref`, dupa lamedb (HdsVarianteCanal: CAID scris)"""
		try:
			from Components import HdsVarianteCanal as V
			return set(cheie(v.ref) for v in V.alternative(ref) if v.criptat)
		except Exception as e:
			print("[HdsDvbIRezerva] variantele criptate: %r" % (e,))
			return set()

	def polarizari(self, ref):
		"""{cheie(): "H" sau "V"} pentru toate variantele canalului `ref` (si el), dupa transponderul din lamedb
		("11538 H"; circulara L ca H si R ca V, dupa tensiunea LNB-ului); "" cand nu se stie (cablu, terestru)"""
		try:
			from Components import HdsVarianteCanal as V
			rez = {}
			for v in V.toate(ref):
				p = (v.tp or "").split()
				rez[cheie(v.ref)] = TENSIUNE_POLARIZARE.get(p[-1].upper(), "") if len(p) == 2 else ""
			return rez
		except Exception as e:
			print("[HdsDvbIRezerva] polarizarile: %r" % (e,))
			return {}

	def faraModul(self):
		"""True cand nimic de pe receptor nu poate decripta: niciun modul CI in slot, niciun modul de acces care ruleaza
		(din lista modulelor sau pornit de alt program, Components/HdsModuleAcces) si niciunul ales care inca porneste
		(primele MODUL_PORNIRE_S secunde); None cand nu se poate citi. Raspunsul se tine MODUL_TINUT_S secunde."""
		acum = time.monotonic()
		t = self._modul["t"]
		if t is not None and 0 <= acum - t < MODUL_TINUT_S:
			return self._modul["rez"]
		rez = None
		try:
			from Components import HdsModuleAcces as M
			rez = True
			if M.sloturi_ci():
				rez = False
			else:
				stari = M.feluri_de_aratat()
				for st in stari:
					if any(e.pids for e in st.emulatoare):
						rez = False
					elif any(e.ales for e in st.emulatoare) and acum - self._inceput < MODUL_PORNIRE_S:
						# numai un script care exista si e cel ales (legatura spre un script sters, ramasa dupa o
						# restaurare, nu porneste nimic)
						rez = False
				if rez and M.pornite_de_alt_program(stari=stari):
					rez = False
		except Exception as e:
			print("[HdsDvbIRezerva] modulele de acces: %r" % (e,))
			rez = None
		self._modul.update(t=acum, rez=rez)
		return rez

	def mesajDinNou(self):
		"""mesajul ecranului negru se hotaraste din nou (nu mai urmeaza nicio varianta)"""
		m = sys.modules.get("Components.HdsEcranNegru")
		try:
			leg = m._STARE.get("legatura") if m is not None else None
			if leg is not None:
				leg.dinNou()
		except Exception as e:
			print("[HdsDvbIRezerva] mesajul ecranului negru: %r" % (e,))

	def noteazaVarianta(self, ref, merge):
		try:
			from Components import HdsVarianteCanal as V
			V.noteaza(ref, merge)
		except Exception as e:
			print("[HdsDvbIRezerva] nota variantei: %r" % (e,))

	def taraCanalului(self, canal):
		try:
			from Components import HdsDvbISetari as S
			tara = S.citeste().get("tara", "")
			return S.numeTara(tara) if tara else _t(T_TARA_LISTEI)
		except Exception:
			return _t(T_TARA_LISTEI)

	def incearcaInFundal(self, url, la_gata):
		"""incercarea din casa a unei adrese pe un fir; la_gata(stare, cod) pe firul enigma2"""
		def fir():
			try:
				from Components import HdsDvbIIncercare as I
				from Components import HdsDvbIDate as D
				st, cod = I.incearca(url)
				D.noteazaIncercari({url: (st, cod)})
			except Exception as e:
				print("[HdsDvbIRezerva] incercarea %s: %r" % (url, e))
				return
			try:
				from twisted.internet import reactor
				reactor.callFromThread(la_gata, st, cod)
			except Exception:
				pass
		threading.Thread(target=fir, name="HdsDvbI-incercare-canal", daemon=True).start()

	def proba(self, slot, tp, la_gata):
		"""transponderul canalului incercat pe tunerul liber, fara comanda de motor; la_gata(True / False) pe firul enigma2.
		Nu opreste nimic: daca tunerul nu se poate lua fara oprirea programului, raspunsul e False."""
		p = Proba(slot, tp, la_gata)
		p.porneste()
		return p


class Proba(object):
	"""O incercare a transponderului canalului de satelit pe tunerul liber (LuareTuner + acordFaraMotor + citiri)."""

	def __init__(self, slot, tp, la_gata):
		self.slot, self.tp, self.la_gata = slot, tp, la_gata
		self.ceas = None
		self.citiri = 0
		self.prinderi = 0
		self.gata = False

	def porneste(self):
		# alocarea directa, fara LuareTuner: cu internetul pe televizor tunerul e liber; daca nu e (o inregistrare, o
		# extensie), nu se opreste nimic si incercarea se socoteste fara semnal
		try:
			from enigma import eDVBResourceManager
			canal = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
			fe = canal.getFrontend() if canal is not None else None
		except Exception:
			canal, fe = None, None
		if fe is None:
			self._termina(False)
			return
		self.canal, self.fe = canal, fe
		from Components import HdsMotorTuner as T
		if T.acordFaraMotor(fe, self.tp) != 0:
			self._termina(False)
			return
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self._citeste)
		self.ceas.start(500, False)

	def _citeste(self):
		self.citiri += 1
		try:
			d = {}
			self.fe.getFrontendStatus(d)
			blocat = bool(d.get("tuner_locked")) and str(d.get("tuner_state", "")) != "TUNING"
		except Exception:
			blocat = False
		self.prinderi = self.prinderi + 1 if blocat else 0
		if self.prinderi >= PRINDERI:
			self._termina(True)
		elif self.citiri * 0.5 >= ASTEPTARE_PROBA_S:
			self._termina(False)

	def anuleaza(self):
		"""Opreste ceasul si lasa tunerul fara a chema rezultatul."""
		if self.gata:
			return
		self.gata = True
		if self.ceas is not None:
			self.ceas.stop()
		# canalul brut se lasa: frontendul se inchide singur (lib/dvb/dvb.h, dec_use)
		self.canal = self.fe = None

	def _termina(self, prins):
		if self.gata:
			return
		self.anuleaza()
		try:
			self.la_gata(prins)
		except Exception as e:
			print("[HdsDvbIRezerva] dupa proba: %r" % (e,))


# ------------------------------------------------------------------ logica
class Paznic(object):
	def __init__(self, mediu):
		self.m = mediu
		self.activa = None        # trecerea pe internet in curs (dict) sau None
		self.fara_de = None       # de cand programul de satelit de acum e fara semnal
		self.urmarit = ""         # programul de satelit urmarit
		self.fara_trecere = ""    # programul pe care nu se trece pe internet pana la urmatorul zap (varianta oprita)
		self.dvbi_vazut = ""      # ultimul canal DVB-I pornit (pentru mesajul si incercarea la pornire)
		self.mesaje = {}          # url -> ora ultimului mesaj
		self.jurnal = []          # ce s-a facut (pentru probe si pentru /api)
		self.anuntata = None      # ((slot, de_la, la, comanda), prima vedere) a comenzii de motor notate si nepornite
		self.astept_rotirea = False   # s-a scris in jurnal ca trecerea asteapta oprirea antenei
		self._setari = (0, None)
		# variantele (HdsVarianteCanal): sirul de incercari de la zap-ul omului: {"inceput", "incercate" (chei),
		# "pornit" (programul pornit aici), "pornit_la", "notat"}; programul fara variante pana la urmatorul zap; verdictul
		# vazut (ref, cod, de cand); varianta aleasa de om la MENU, de pastrat dupa zap-ul ei
		self.lant = None
		self.fara_variante = ""
		self.nu_merge = None
		self.ales_de_om = ""
		self.manuala = ""
		self.generatie = self._generatieZap()

	def _generatieZap(self):
		f = getattr(self.m, "generatieZap", None)
		return f() if f is not None else None

	def _porneste(self, ref):
		# Zap-ul nostru apartine incercarii; orice alta cerere o invalideaza.
		self.m.porneste(ref)
		self.generatie = self._generatieZap()

	def _permisa(self):
		return not self.m.standby() and getattr(self.m, "schimbarePermisa", lambda: True)()

	def _variantePornite(self):
		return getattr(self.m, "varianteSingure", lambda: False)()

	def _uitaVariantele(self):
		self.lant = None
		self.nu_merge = None
		self.fara_variante = self.manuala

	def _suspendaProba(self):
		# Pastreaza originea DVB, dar invalideaza orice rezultat deja programat.
		a = self.activa
		if a is not None:
			a["bilet_proba"] = object()
			proba = a.pop("sarcina_proba", None)
			if proba is not None:
				proba.anuleaza()
			a["proba"] = False

	def _uitaIncercarea(self):
		"""Anuleaza fara zap inapoi si fara scrierea setarilor omului."""
		a = self.activa
		self.activa = None
		proba = a.get("sarcina_proba") if a is not None else None
		if proba is not None:
			proba.anuleaza()
		self._uitaVariantele()
		self.fara_de = None
		self.fara_trecere = ""
		self.astept_rotirea = False
		self.anuntata = None

	def _noteaza(self, text):
		print("[HdsDvbIRezerva] %s" % text)
		self.jurnal.append(text)
		del self.jurnal[:-50]

	def setari(self):
		"""setarile, citite din nou cel mult o data la 10 s"""
		acum = self.m.acum()
		if self._setari[1] is None or acum - self._setari[0] > 10:
			try:
				self._setari = (acum, self.m.setari())
			except Exception:
				self._setari = (acum, {})
		return self._setari[1] or {}

	def pornita(self):
		s = self.setari()
		return str(s.get("activ", "da")).lower() in ("da", "yes", "1", "true") and \
			str(s.get("rezerva", "da")).lower() in ("da", "yes", "1", "true")

	# ---- ce intreaba readucerea antenei (Components/HdsMotorPozitie.py)
	def programInlocuit(self, slot):
		a = self.activa
		if a is None or a["slot"] != slot or not acelasi(self.m.refCurent(), a["internet"]):
			return None
		return a["orbital"]

	def refSatelit(self):
		a = self.activa
		if a is not None and acelasi(self.m.refCurent(), a["internet"]):
			return a["sat"]
		return None

	def esteRefRezerva(self, ref):
		a = self.activa
		return a is not None and acelasi(ref, a["internet"])

	def probaInCurs(self, slot):
		"""True cat incercarea transponderului canalului tine tunerul `slot` (canalul brut, pana la ASTEPTARE_PROBA_S):
		readucerea asteapta, ca LuareTuner sa nu opreasca imaginea de pe internet ca sa ia tunerul"""
		a = self.activa
		return a is not None and a["slot"] == slot and bool(a["proba"])

	def predaSatelitului(self, slot, luare=None):
		"""readucerea nu a prins nicio referinta si roteste antena: internetul se opreste, iar tunerul verificarii pune
		la loc programul de satelit (ca dupa o verificare care l-a oprit). -> True daca era o trecere aici"""
		a = self.activa
		if a is None or a["slot"] != slot:
			return False
		self.activa = None
		self.fara_de = None
		self._noteaza("readucerea roteste antena: inapoi pe satelit (%s)" % a["nume"])
		if acelasi(self.m.refCurent(), a["internet"]):
			self.m.opreste()
		if luare is not None:
			try:
				luare.oldref = self.m.refObiect(a["sat"])
				luare.am_oprit_canalul = True
			except Exception as e:
				print("[HdsDvbIRezerva] programul de satelit pentru readucere: %r" % (e,))
		return True

	# ---- bataia
	def bate(self):
		acum = self.m.acum()
		ref = self.m.refCurent()
		generatie = self._generatieZap()
		if generatie != self.generatie:
			self.generatie = generatie
			self.manuala = ""
			self._uitaIncercarea()
			self.urmarit = ""
		if self.ales_de_om and acelasi(ref, self.ales_de_om):
			self.manuala = self.fara_variante = ref
			self.ales_de_om = ""
		if not ref.startswith("4097:"):
			self.dvbi_vazut = ""
		pornite = self._variantePornite()
		if not pornite:
			self._uitaVariantele()
		if (pornite or self.pornita()) and not self._permisa():
			if self.activa is not None and acelasi(ref, self.activa["internet"]):
				self._suspendaProba()
				self._uitaVariantele()
				return
		if not (pornite or self.pornita()) or not self._permisa():
			if self.activa is not None:
				self.dvbi_vazut = ref
			self._uitaIncercarea()
			self.urmarit = ref
			# Un canal DVB-I ales manual pastreaza mesajul opririi pe tara.
			if ref.startswith("4097:") and not self.m.standby():
				self._canalDvbI(acum, ref)
			return
		if self.activa is not None:
			self._bateInternet(acum, ref)
			return
		if ref != self.urmarit:
			self.urmarit = ref
			self.fara_de = None
			self.fara_trecere = ""
			self.astept_rotirea = False
			self._varianteLaZap(ref, acum)
		if not ref:
			return
		if pornite and canalDvb(ref) and not acelasi(ref, self.fara_variante) and self._bateVariante(acum, ref):
			# o varianta urmeaza sau tocmai a pornit: trecerea pe internet asteapta
			self.fara_de = None
			return
		if ref == self.fara_trecere:
			return
		if ref.startswith("4097:"):
			self._canalDvbI(acum, ref)
			return
		self.dvbi_vazut = ""
		if not canalDvb(ref):
			return
		if not self.pornita():
			self.fara_de = None
			return
		leg = self.m.legatura(ref)
		if leg is None or self.m.standby():
			self.fara_de = None
			return
		slot, blocat = self.m.semnal()
		if blocat is None or slot < 0:
			return
		# citita si cu semnal: prima vedere a unei comenzi notate si nepornite se tine minte cat mai devreme
		rotire = self._rotireInCurs(slot, acum)
		if not rotire:
			self.astept_rotirea = False
		if blocat:
			self.fara_de = None
			return
		r = self.m.readucere()
		if r.get("activa") and r.get("slot") == slot and r.get("in_curs"):
			# o rotire (sau o ocolire) e in curs: programul de satelit ramane al readucerii
			self.fara_de = None
			return
		if rotire:
			# antena e in drum: numaratoarea incepe din nou dupa oprirea motorului
			if not self.astept_rotirea:
				self.astept_rotirea = True
				self._noteaza("fara semnal pe %s cat antena se roteste: trecerea pe internet asteapta oprirea motorului"
					% leg["nume"])
			self.fara_de = None
			return
		if self.fara_de is None:
			self.fara_de = acum
			return
		if acum - self.fara_de < PRAG_S:
			return
		st, cod, _ora = self.m.stareUrl(leg["url"])
		if st in STARI_FARA_TRECERE:
			self.fara_de = None
			self.fara_trecere = ref   # pe acest program nu se mai incearca pana la urmatorul zap
			if st == "oprit_tara":
				self._mesajOprit(acum, leg["url"], leg["nume"], cod, rezerva=True)
			return
		if self.m.internetMerge() is False:
			return
		tp = self.m.transponder(slot)
		internet = leg["ref"] + ":" + leg["nume"].replace(":", " ")
		self.activa = {"sat": ref, "internet": internet, "slot": slot, "orbital": self._orbital(ref, tp),
			"url": leg["url"], "nume": leg["nume"], "tp": tp, "pornita_la": acum, "pas": 0,
			"urmatoarea": acum + PASI_S[0], "proba": False, "prinse": 0}
		self.fara_de = None
		self._noteaza("fara semnal pe %s de %d s: trece pe internet (%s)" % (leg["nume"], PRAG_S, leg["url"]))
		self._porneste(internet)
		self.m.anunta(_t(T_PE_INTERNET) % leg["nume"])

	# ---- variantele aceluiasi canal pe acelasi satelit
	def _varianteLaZap(self, ref, acum):
		l = self.lant
		if l is not None and l["pornit"] and acelasi(ref, l["pornit"]):
			l["pornit_la"] = acum   # programul pornit aici de rezerva
			return
		# zap-ul omului (sau alt program): sirul de incercari se termina
		self.lant = None
		self.nu_merge = None
		if self.ales_de_om and acelasi(ref, self.ales_de_om):
			self.manuala = ref
		elif not acelasi(ref, self.manuala):
			self.manuala = ""
		self.fara_variante = self.manuala
		self.ales_de_om = ""

	def alesDeOm(self, ref):
		"""varianta aleasa de om la MENU ("Alte variante"): nu se inlocuieste pana la urmatorul zap"""
		self.ales_de_om = ref
		if acelasi(self.m.refCurent(), ref):
			self.manuala = ref
			self.urmarit = self.m.refCurent()
			self.fara_de = None
			self.fara_trecere = ""
			self.astept_rotirea = False
			self.lant = None
			self.nu_merge = None
			self.fara_variante = ref

	def _candidati(self, ref, cod=None):
		"""variantele inca neincercate ale programului `ref`, in ordine; cand vina e a transponderului (cod), fara cele
		de pe acelasi transponder"""
		if not hasattr(self.m, "variante"):
			return []   # un mediu fara variante (alte probe, alte module): ca inainte
		if cod == "fara_semnal" and self._faraPurtatoare():
			# tunerul la 0% (nicio purtatoare): variantele sunt toate pe acelasi satelit, deci nici una nu poate merge;
			# omul nu mai asteapta ~40 s la fiecare zap (asistenta 921501), iar trecerea pe internet vine dupa PRAG_S
			return []
		l = self.lant
		incercate = l["incercate"] if l is not None else ()
		tp = transponderRef(ref) if cod in CODURI_TRANSPONDER else ""
		rez = [(r, tpv) for r, tpv in self.m.variante(ref) if cheie(r) not in incercate and not (tp and tpv == tp)]
		morti = self._morti(ref, cod) if rez else {}
		if morti:
			# DVR: transponderele moarte ale satelitului (si polarizarea lor) taie variantele care nu pot merge
			pol = self._polarizari(ref) if len(morti) >= MORTI_SATELIT else {}
			rez = [x for x in rez if not self._peMort(x, morti, pol)]
		if rez and cod == "criptat" and self._faraModul():
			# DVJ: nimic nu decripteaza, deci nicio varianta criptata nu poate da imagine; raman cele necriptate
			criptate = self._criptate(ref)
			rez = [x for x in rez if cheie(x[0]) not in criptate]
		return rez

	def _morti(self, ref, cod):
		"""{transponder: polarizare} al transponderelor cazute cu fara_semnal in sirul de acum, plus al lui `ref` cand
		verdictul lui e fara_semnal (inca neinscris in sir)"""
		l = self.lant
		morti = dict(l.get("morti") or {}) if l is not None else {}
		if cod == "fara_semnal":
			tp = transponderRef(ref)
			if tp and tp not in morti:
				morti[tp] = self._polarizare(ref)
		return morti

	def _polarizari(self, ref):
		"""Mediu.polarizari; {} cand mediul nu stie (alte probe, alte module)"""
		f = getattr(self.m, "polarizari", None)
		try:
			return dict(f(ref) or {}) if f is not None else {}
		except Exception:
			return {}

	def _polarizare(self, ref):
		return self._polarizari(ref).get(cheie(ref), "")

	def _peMort(self, varianta, morti, pol):
		"""True cand varianta (referinta, transponder) nu poate merge: transponderul ei e mort, sau satelitul are
		MORTI_SATELIT transpondere moarte si polarizarea ei e moarta (H mort si V viu: variantele pe V raman)"""
		r, tpv = varianta
		if tpv and tpv in morti:
			return True
		if len(morti) < MORTI_SATELIT:
			return False
		moarte = set(p for p in morti.values() if p)
		if len(moarte) != 1:
			return True   # ambele polarizari moarte sau niciuna stiuta: satelitul nu se receptioneaza
		p = pol.get(cheie(r), "")
		return not p or p in moarte

	def _faraModul(self):
		"""nimic nu decripteaza (Mediu.faraModul); False cand mediul nu stie sau nu se poate citi (ca inainte)"""
		f = getattr(self.m, "faraModul", None)
		try:
			return f is not None and f() is True
		except Exception:
			return False

	def _criptate(self, ref):
		f = getattr(self.m, "varianteCriptate", None)
		try:
			return set(f(ref)) if f is not None else set()
		except Exception:
			return set()

	def _faraPurtatoare(self):
		"""tunerul programului de acum la 0% (Mediu.nivelZero); False cand mediul nu stie sau nu se poate citi"""
		f = getattr(self.m, "nivelZero", None)
		try:
			return bool(f is not None and f())
		except Exception:
			return False

	def variantaUrmeaza(self, ref, cod=None):
		"""True cand programul `ref` mai are o varianta de incercat (mesajul ecranului negru asteapta)"""
		if not canalDvb(ref) or acelasi(ref, self.fara_variante) or self.activa is not None:
			return False
		if not self._variantePornite() or not self._permisa():
			return False
		if self.generatie != self._generatieZap() or not acelasi(ref, self.m.refCurent()):
			return False
		return bool(self._candidati(ref, cod))

	def inlocuitDe(self, ref):
		"""programul pornit aici in locul canalului `ref` (varianta care merge), sau None"""
		if not self._variantePornite() or self.generatie != self._generatieZap():
			return None
		l = self.lant
		if l is None or not l["pornit"] or not acelasi(ref, l["inceput"]) or acelasi(ref, l["pornit"]):
			return None
		acum = self.m.refCurent()
		return acum if acelasi(acum, l["pornit"]) else None

	def _codNuMerge(self, acum, ref):
		"""(cod, urmarit): de ce nu merge programul `ref` acum (verdictul ecranului negru), sau (None, urmarit)"""
		urmarit, v = self.m.verdict()
		radio = False
		try:
			radio = int(ref.split(":")[2], 16) in TIPURI_RADIO
		except (IndexError, ValueError):
			pass
		if urmarit and not radio:
			if v is not None and acelasi(v.get("ref"), ref) and v.get("cod") in CODURI_VARIANTA:
				return v.get("cod"), True
			return None, True
		# radioul (fara verdict) si o bara fara urmaritor: numai lipsa semnalului
		slot, blocat = self.m.semnal()
		if slot >= 0 and blocat is False:
			return "fara_semnal", False
		return None, False

	def _bateVariante(self, acum, ref):
		"""-> True cand bataia e a variantelor (una urmeaza sau tocmai a pornit)"""
		if not hasattr(self.m, "variante") or self.m.standby():
			self.nu_merge = None
			return False
		cod, urmarit = self._codNuMerge(acum, ref)
		l = self.lant
		if cod is None:
			self.nu_merge = None
			if urmarit and l is not None and l["pornit"] and acelasi(ref, l["pornit"]) and not l["notat"] and \
					acum - l["pornit_la"] >= PRAG_MERGE_S:
				# varianta pornita aici da imagine: lista o arata de acum pe ea
				l["notat"] = True
				self._noteaza("varianta merge: %s" % ref)
				self.m.noteazaVarianta(ref, True)
			return False
		slot = self.m.semnal()[0]
		if slot >= 0:
			r = self.m.readucere()
			if r.get("activa") and r.get("slot") == slot and r.get("in_curs"):
				self.nu_merge = None
				return False
			if self._rotireInCurs(slot, acum):
				self.nu_merge = None
				return False
		alt = self._candidati(ref, cod)
		if not alt and cod == "fara_semnal" and getattr(self, "nota_purtatoare", "") != ref and self._faraPurtatoare():
			self.nota_purtatoare = ref
			self._noteaza("fara purtatoare pe tuner (nivel 0%%) pentru %s: variantele de pe acelasi satelit nu se incearca"
				% ref)
		if not alt and cod == "criptat" and l is None and getattr(self, "nota_modul", "") != ref and \
				self.m.variante(ref) and self._faraModul():
			self.nota_modul = ref
			self._noteaza("%s criptat si niciun modul de acces nu decripteaza: variantele criptate nu se incearca" % ref)
		if not alt and l is None:
			return False
		if self.nu_merge is None or not acelasi(self.nu_merge[0], ref) or self.nu_merge[1] != cod:
			self.nu_merge = (ref, cod, acum)
		if acum - self.nu_merge[2] < (PRAG_VARIANTA_S if urmarit else PRAG_S):
			return bool(alt)
		if l is None:
			l = self.lant = {"inceput": ref, "incercate": set(), "pornit": "", "pornit_la": acum, "notat": False,
				"morti": {}}
		l["incercate"].add(cheie(ref))
		if cod == "fara_semnal":
			morti = l.setdefault("morti", {})
			nou = self._morti(ref, cod)
			if len(nou) >= MORTI_SATELIT and len(morti) < MORTI_SATELIT and not alt and \
					any(cheie(r) not in l["incercate"] for r, _tp in self.m.variante(ref)):
				self._noteaza("fara semnal pe %d transpondere ale satelitului (%s): celelalte variante nu se mai incearca"
					% (len(nou), ", ".join(sorted(set(p or "?" for p in nou.values())))))
			morti.update(nou)
		self.nu_merge = None
		self.m.noteazaVarianta(ref, False)
		urm = alt[0][0] if alt else None
		if urm is None:
			self.fara_variante = l["inceput"]
			if acelasi(ref, l["inceput"]):
				self._noteaza("nicio varianta nu merge pentru %s (%s)" % (ref, cod))
				# mesajul ecranului negru, ascuns cat urma o varianta, se hotaraste din nou
				self.m.mesajDinNou()
				return False
			self._noteaza("nicio varianta nu merge (%s): inapoi pe %s" % (cod, l["inceput"]))
			l["pornit"], l["pornit_la"], l["notat"] = l["inceput"], acum, True
			self._porneste(l["inceput"])
			return True
		self._noteaza("%s nu merge (%s): trece pe varianta %s" % (ref, cod, urm))
		# Si un playService refuzat este o incercare; nu repeta tinta la infinit.
		l["incercate"].add(cheie(urm))
		l["pornit"], l["pornit_la"], l["notat"] = urm, acum, False
		self._porneste(urm)
		return True

	def _rotireInCurs(self, slot, acum):
		"""True cat antena tunerului `slot` e in drum: motorul in mers, sau comanda notata si motorul inca nepornit cel
		mult ROTIRE_ANUNTATA_S de la prima vedere a aceleiasi comenzi (o stare ramasa de la o proba prinsa nu opreste
		trecerea, nici dupa un zap pe acelasi satelit, care nu trimite comanda noua)"""
		stare, comanda = self.m.rotire(slot)
		if stare == "merge":
			self.anuntata = None
			return True
		if stare != "anuntata":
			self.anuntata = None
			return False
		cheie = (slot,) + tuple(comanda)
		if self.anuntata is None or self.anuntata[0] != cheie:
			self.anuntata = (cheie, acum)
		return acum - self.anuntata[1] < ROTIRE_ANUNTATA_S

	def _orbital(self, ref, tp):
		if tp and tp.get("orbital_position") is not None:
			try:
				return int(tp["orbital_position"])
			except (TypeError, ValueError):
				pass
		try:
			ns = int(ref.split(":")[6], 16)
			return (ns >> 16) & 0xFFFF
		except (IndexError, ValueError):
			return -1

	def _bateInternet(self, acum, ref):
		a = self.activa
		if not acelasi(ref, a["internet"]):
			# zap-ul omului, standby-ul sau readucerea au pornit altceva: nimic de pus la loc
			self.activa = None
			self.urmarit = ref
			self.fara_de = None
			self._noteaza("trecerea pe internet s-a terminat: alt program (%s)" % (ref or "nimic"))
			return
		if not self.pornita():
			self._inapoi("setarea oprita")
			return
		if a["proba"] or acum < a["urmatoarea"] or a["tp"] is None:
			return
		r = self.m.readucere()
		if r.get("activa") and r.get("slot") == a["slot"] and (r.get("verificare") or r.get("ocolire") or r.get("in_curs")):
			return   # tunerul e al readucerii acum
		if self.m.motorMerge(a["slot"]):
			return
		a["proba"] = True
		bilet = a["bilet_proba"] = object()
		a["sarcina_proba"] = self.m.proba(a["slot"], a["tp"], lambda prins: self._dupaProba(prins, a, bilet))

	def _dupaProba(self, prins, incercare=None, bilet=None):
		a = self.activa
		if a is None or (incercare is not None and a is not incercare):
			return
		if bilet is not None and a.get("bilet_proba") is not bilet:
			return
		if not self.pornita() or self.generatie != self._generatieZap():
			self._uitaIncercarea()
			return
		if not self._permisa():
			self._suspendaProba()
			return
		a["proba"] = False
		acum = self.m.acum()
		if prins:
			self._inapoi("transponderul canalului se receptioneaza")
			return
		a["pas"] = min(a["pas"] + 1, len(PASI_S) - 1)
		a["urmatoarea"] = acum + PASI_S[a["pas"]]

	def _inapoi(self, motiv):
		a = self.activa
		self.activa = None
		self.fara_de = None
		self.urmarit = a["sat"]
		self._noteaza("inapoi pe satelit (%s): %s" % (a["nume"], motiv))
		if acelasi(self.m.refCurent(), a["internet"]):
			self._porneste(a["sat"])
			self.m.anunta(_t(T_INAPOI) % a["nume"])

	# ---- canalele DVB-I pornite (mesajul pentru cele oprite pe tara)
	def _canalDvbI(self, acum, ref):
		if ref == self.dvbi_vazut:
			return
		self.dvbi_vazut = ref
		c = self.m.canalDvbI(ref)
		if c is None:
			return
		url = c["url"]
		st, cod, ora = self.m.stareUrl(url)
		if st == "oprit_tara":
			self._mesajOprit(acum, url, c["nume"], cod)
		elif st == "adresa_moarta":
			self._mesajMoarta(acum, url, c["nume"], cod)
		if not st or time.time() - ora > REINCERCARE_S:
			self.m.incearcaInFundal(url, lambda s, k, r=ref, u=url, n=c["nume"]: self._dupaIncercare(r, u, n, s, k))

	def _dupaIncercare(self, ref, url, nume, st, cod):
		if self.m.refCurent() != ref:
			return
		if st == "oprit_tara":
			self._mesajOprit(self.m.acum(), url, nume, cod)
		elif st == "adresa_moarta":
			self._mesajMoarta(self.m.acum(), url, nume, cod)

	def _poateMesaj(self, acum, url):
		ultima = self.mesaje.get(url)
		if ultima is not None and acum - ultima < MESAJ_PAUZA_S:
			return False
		self.mesaje[url] = acum
		return True

	def _mesajOprit(self, acum, url, nume, cod, rezerva=False):
		if not self._poateMesaj(acum, url):
			return
		# AS344: ecranul VPN arata canalul refuzat si pe ce drum a fost incercat (prin VPN, cu tara iesirii, sau direct)
		try:
			from Components import HdsVpn
			HdsVpn.noteazaRefuz(nume, url, cod)
		except Exception as e:
			print("[HdsDvbIRezerva] VPN, canalul refuzat: %r" % (e,))
		if int(cod or 403) in (401, 403):
			self._noteaza("acces DVB-I refuzat: HTTP %d" % int(cod or 403))
			text = _t(T_REFUZ_TEXT) % (nume, int(cod or 403))
			if self.m.vpnNumaiNavigator():
				text += " " + _t(T_VPN_NAVIGATOR)
			self.m.mesajOprit(_t(T_REFUZ), text, True, lambda *r: self._dupaMesaj(url, *r))
			return
		tara = self.m.taraCanalului(url)
		text = (_t(T_OPRIT_REZERVA) if rezerva else _t(T_OPRIT_TEXT)) % (nume, int(cod or 403), tara)
		if self.m.vpnNumaiNavigator():
			text += " " + _t(T_VPN_NAVIGATOR)
		self._noteaza("canal oprit pentru tara: %s (%s)" % (nume, cod))
		self.m.mesajOprit(_t(T_OPRIT), text, True, lambda *r: self._dupaMesaj(url, *r))

	def _mesajMoarta(self, acum, url, nume, cod):
		if not self._poateMesaj(acum, url):
			return
		self.m.mesajOprit(_t(T_MOARTA), _t(T_MOARTA_TEXT) % (nume, int(cod or 404)), False, lambda *r: None)

	def _dupaMesaj(self, url, vpn_deschis=False, *rest):
		"""dupa setarea VPN canalul se incearca din nou; daca merge si e inca pe ecran, porneste iar"""
		if not vpn_deschis:
			return
		ref = self.m.refCurent()

		def gata(st, cod, r=ref):
			if st == "merge" and self.m.refCurent() == r and r:
				self.dvbi_vazut = ""
				self.m.porneste(r)
		self.m.incearcaInFundal(url, gata)


# ------------------------------------------------------------------ instanta (o sesiune)
_PAZNIC = [None]
_CEAS = [None]
_CEAS_PORNIT = [False]
_DIAGNOSTIC = [None]


def actualizeazaCeas():
	"""Nicio bataie de inlocuire cand ambele optiuni sunt oprite."""
	p, c = _PAZNIC[0], _CEAS[0]
	if p is None or c is None:
		return
	pornit = p._variantePornite() or p.pornita()
	if pornit and not _CEAS_PORNIT[0]:
		c.start(BATAIE_MS, False)
	elif not pornit and _CEAS_PORNIT[0]:
		c.stop()
	_CEAS_PORNIT[0] = bool(pornit)


def _serviciuSchimbat(eveniment):
	"""Diagnosticul DVB-I manual se trezeste la zap, fara ceas de inlocuire."""
	from enigma import iPlayableService
	p = _PAZNIC[0]
	if p is None:
		return
	if eveniment == iPlayableService.evEnd:
		p.dvbi_vazut = ""
	elif eveniment == iPlayableService.evStart and not _CEAS_PORNIT[0]:
		from enigma import eTimer
		if _DIAGNOSTIC[0] is None:
			c = eTimer()
			c.callback.append(_bateSigur)
			_DIAGNOSTIC[0] = c
		_DIAGNOSTIC[0].start(0, True)


def opresteVariantele():
	"""Oprirea variantelor DVB nu opreste rezerva DVB-I."""
	p = _PAZNIC[0]
	if p is not None:
		p._uitaVariantele()
		p.m.mesajDinNou()


def rezervaSchimbata(pornita):
	"""Anuleaza numai proba DVB-I; lantul DVB ramane independent."""
	p = _PAZNIC[0]
	if p is not None:
		p._setari = (0, None)
		p.fara_de = None
		if not pornita and p.activa is not None:
			a, p.activa = p.activa, None
			proba = a.get("sarcina_proba")
			if proba is not None:
				proba.anuleaza()
		actualizeazaCeas()


def porneste(sesiune):
	"""din pluginul DVB-I, la pornirea sesiunii: bataia la BATAIE_MS pe firul enigma2"""
	if _PAZNIC[0] is not None:
		return _PAZNIC[0]
	p = Paznic(Mediu(sesiune))
	_PAZNIC[0] = p
	try:
		from enigma import eTimer
		c = eTimer()
		c.callback.append(_bateSigur)
		_CEAS[0] = c
		_CEAS_PORNIT[0] = False
		nav = p.m._nav()
		if nav is not None:
			nav.event.append(_serviciuSchimbat)
		actualizeazaCeas()
	except Exception as e:
		print("[HdsDvbIRezerva] ceasul: %r" % (e,))
	return p


def _bateSigur():
	p = _PAZNIC[0]
	if p is None:
		return
	try:
		p.bate()
	except Exception as e:
		print("[HdsDvbIRezerva] bataia: %r" % (e,))


def programInlocuit(slot):
	"""orbitalul satelitului canalului inlocuit acum de internet pe tunerul `slot`, sau None (HdsMotorPozitie)"""
	p = _PAZNIC[0]
	return p.programInlocuit(slot) if p is not None else None


def refSatelit():
	p = _PAZNIC[0]
	return p.refSatelit() if p is not None else None


def esteRefRezerva(ref):
	p = _PAZNIC[0]
	return p.esteRefRezerva(ref) if p is not None else False


def predaSatelitului(slot, luare=None):
	p = _PAZNIC[0]
	return p.predaSatelitului(slot, luare) if p is not None else False


def probaInCurs(slot):
	p = _PAZNIC[0]
	return p.probaInCurs(slot) if p is not None else False


def stare():
	"""pentru pagina web si probe: trecerea in curs, fara obiecte"""
	p = _PAZNIC[0]
	if p is None or p.activa is None:
		return {"activa": False}
	a = p.activa
	return {"activa": True, "nume": a["nume"], "url": a["url"], "slot": a["slot"], "orbital": a["orbital"]}


def variantaUrmeaza(ref, cod=None):
	"""mesajul ecranului negru asteapta: programul mai are o varianta de incercat (Screens/HdsEcranNegru.py)"""
	p = _PAZNIC[0]
	try:
		return p.variantaUrmeaza(ref, cod) if p is not None and cod in CODURI_VARIANTA else False
	except Exception as e:
		print("[HdsDvbIRezerva] varianta urmatoare: %r" % (e,))
		return False


def inlocuitDe(ref):
	"""programul pornit de rezerva in locul canalului `ref` (o varianta a lui), sau None (Screens/ChannelSelection.zap)"""
	p = _PAZNIC[0]
	try:
		return p.inlocuitDe(ref) if p is not None else None
	except Exception as e:
		print("[HdsDvbIRezerva] inlocuirea: %r" % (e,))
		return None


def alesDeOm(ref):
	"""varianta aleasa de om la MENU, pastrata pana la urmatorul zap"""
	p = _PAZNIC[0]
	if p is not None:
		p.alesDeOm(ref)


def arataRefuzAcces(ref, info=None):
	"""Aceeasi fereastra pentru refuzul deja masurat al canalului DVB-I, o data pe canal."""
	p = _PAZNIC[0]
	if p is None or ref is None:
		return False
	text = ref.toString() if hasattr(ref, "toString") else str(ref)
	c = p.m.canalDvbI(text)
	if c is None:
		return False
	stare, cod, _ora = p.m.stareUrl(c["url"])
	if info is not None:
		from Components import HdsDvbIDate as D
		masurat = D.codHttpRefuz(info)
		if masurat:
			if (stare, cod) != ("oprit_tara", masurat):
				D.noteazaIncercari({c["url"]: ("oprit_tara", masurat)})
			stare, cod = "oprit_tara", masurat
	if stare != "oprit_tara" or cod not in (401, 403, 451):
		return False
	p._mesajOprit(p.m.acum(), c["url"], c["nume"], cod)
	return True
