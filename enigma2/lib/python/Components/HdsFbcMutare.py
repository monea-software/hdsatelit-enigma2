# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFbcMutare.py - Vu+ 4K with FBC tuners: after updating to 0.7.4, tuner B settings move by themselves to tuner A, only
# once, only when the receiver has proven that the antenna is in jack A.
#
# Why: until 0.7.3 Components/HdsFbc._roots did not read the "0=A, 1=B" form of fbc_connect_choices (Vu+ 4K drivers,
# for example Duo4K with 45308X FBC). No entry was a root, routing did not start and all demodulators remained on
# jack A. Whoever had the cable in jack A and only tuner B configured saw the channels. From 0.7.4 tuner B is linked
# to its jack, B, where there is no cable: no signal until A is configured.
#
# Gate (read without any tuning): pair A, B = the first two roots of the same FBC set, with choices in letter form (only
# there was the mistake; the "0 1" form was read correctly even before). A "nothing connected", B simple or advanced.
# Otherwise it is not the case: the flag is written and nothing else is checked. Without FBC: nothing, not even a
# flag. When another tuner is linked to B (same as, linked to, second cable, Unicable linked), nothing moves: only the message.
#
# Test (in the background, on eTimer, with tuner B test from Components/HdsTunerB.py, roles reversed): the satellite
# channel that works on B, without signal for two consecutive reads. If B ever catches it, the cable is in jack B:
# flag, nothing changed. Otherwise A is set ONLY IN MEMORY "same as B" and tunes to that channel's transponder, with
# B's settings, on jack A. The channel from B remains on and is read at every step: if B catches during the test,
# or the user changes the channel, nothing moves.
#
# Moving (A caught, B did not): the channel stops, tuner B values move to A with HdsLnbAplicare.scrieValori (in
# the order in which notifications from NimManager make advanced mode sections, with re-reading), B switches
# to "nothing connected", it saves, sec.update(), and the channel starts again after 3,5 s (the kernel holds
# the channel 3 s after stop, lib/dvb/dvb.cpp). The rows before and after for both tuners are written to hds-tuner.log,
# so the move can be undone manually. A message on the TV (closes itself) and a row on the tuner web page say what
# happened. B remains "user chosen" (hdsAlesDeOm), as before: the automatic tuner B test no longer touches it.
#
# Unsure (A doesn't catch either, another tuner is linked to B, copying didn't match, or the test doesn't start at all
# on A due to ESECURI_LA_PORNIRE or: raw channel not given, tuning refused): nothing moved; a message on the TV, once,
# and the row on the web page (as long as A remains unconfigured and B configured) say what is
# to be done. A test that cannot be done now (standby, recording, network streaming, PiP, tuner screen open, no satellite
# channel on B) is resumed later, without a flag. The channel from B can be read even without signal: on a failed
# tuning the kernel keeps the channel (lib/dvb/pmt.cpp, state_failed), so the tuner and requested parameters remain.
#
# The "only once" flag: config.misc.hds_fbc_mutare in settings, one word per pair ("1>0:moved:<time>"). A copy of the
# settings from before (without flag) is judged again. The choice logic is in functions without enigma (PC tests).
#
# Reverse pair (FB4, 15.11.2026; monuser, Vu+ Duo 4K Lite, and Dervis, GigaBlue UHD Quad 4K Pro, LinuxSat 164155): tuner
# A configured (that's how it comes from factory and first boot wizard), B nothing connected, and cable in jack B. A reads
# its jack, where there is nothing: Tuning failed on all satellites. HdsTunerB tests FBC roots (B on its jack, with two
# cables it starts by itself; test_fbb_tuner_b_fbc_075 test), but only when A catches a channel, so it doesn't help here.
# The same machinery, with roles swapped: destination is B, source A, key 0>1. The differences, because here it's not an
# update that broke something, but a cable put in the other jack, anytime:
#  - works on any FBC set with two roots, not just with the letter-based choice format;
#  - nu_e_cazul is not written at startup (user can configure A later): the pair is judged at each startup, until
#    A catches (done, nothing changed) or B catches in its place (moved, message once);
#  - B doesn't lock either (dead transponder, antenna disconnected or poorly aligned): nothing written, no message,
#    resumes at next boot; same when test cannot start on B;
#  - after a B -> A move (usual pair), antenna is proven to be in jack A: inverse pair is no longer judged.

import time

PRIMA_S = 20                  # after interface boot: channel on B had time to lock, if it can
PAS_S = 15                    # reading the channel from B, until the test
CITIRI_FARA_SEMNAL = 2        # channel on B without signal for so many consecutive reads
PROBA_S = 15                  # cat incearca A
PROBA_MOTOR_S = 90            # with motor, antenna may have to rotate
MS_ELIBERARE = 3500           # kernel holds the channel 3s after stop
ZILE_RAND_WEB = 14            # how long the "moved" line remains on the web page
INCERCARI_PE_PORNIRE = 8      # tests started and undecided (user changes channel): then only at the next
                              # boot, so the log doesn't fill up
ESECURI_LA_PORNIRE = 3        # test that cannot start on A (raw channel not provided, tuning refused): after so many on one
                              # boot, "unsure" with the message, so the user isn't left without signal and without notice

MUTAT, B_ARE_SEMNAL, NESIGUR, NU_E_CAZUL = "mutat", "b_are_semnal", "nesigur", "nu_e_cazul"
LEGAT_AUTO, FARA_CABLU = "legat_auto", "fara_cablu"
FINALE = (MUTAT, B_ARE_SEMNAL, NESIGUR, NU_E_CAZUL, LEGAT_AUTO)
CANDIDAT, LEGAT = "candidat", "legat"
LEGATURI = ("equal", "loopthrough", "satposdepends")
# values related to the tuner itself, not the antenna: do not move from B to A
CHEI_PROPRII = ("connectedTo", "hdsAuto", "hdsTpProba", "hdsAlesDeOm", "toneAmplitude", "multiType",
	"advanced.unicableconnected", "advanced.unicableconnectedTo")

_sesiune = None
_ceas = None
_ceas_pornire = None
_proba = None
_citiri = {}                  # pair -> (channel reference, how many consecutive reads without signal)
_incercari = 0                # tests started at current boot
_esecuri = 0                  # tests failed right at boot (in HdsTunerB.Proba.starts), at current boot
_in_pornire = False           # test is in starts(): a "yielded" now is a test failure, not an interruption
_ultimul_motiv = ""           # last postponement reason written to log (each reason once)
_amanate = set()              # inverse pair keys without response at current boot (B doesn't lock either,
                              # or test doesn't start on B): judged again only at next boot


def _jurnal(text):
	print("[HdsFbcMutare] %s" % text)


def _jurnal_tuner(text):
	"""hds-tuner.log (Components/HdsJurnal.py), next to the [configuration] lines of the tuners"""
	_jurnal(text)
	try:
		from Components import HdsJurnal
		HdsJurnal.info("tuner", "fbc", text)
	except Exception:
		pass


def litera(slot):
	return chr(ord("A") + int(slot))


def _int(text):
	try:
		return int(text)
	except (TypeError, ValueError):
		return None


# ---------------------------------------------------------------- rules (no enigma)
def perechi_fbc(tunere, citeste):
	"""[(A, B)]: slots of the first two roots of each FBC set, only when choices are in letter format ("0=A,
	1=B"), the only one read incorrectly until 0.7.3. `read(frontend, key)` = HdsFbc._read."""
	from Components.HdsFbc import RADACINA
	grupe = {}
	for t in tunere:
		if getattr(t, "fbc_role", 0) != RADACINA or getattr(t, "fbc_set_id", None) is None:
			continue
		if t.frontend_id is None or t.frontend_id < 0:
			continue
		grupe.setdefault(t.fbc_set_id, []).append(t)
	rez = []
	for set_id in sorted(grupe):
		radacini = sorted(grupe[set_id], key=lambda t: t.frontend_id)
		if len(radacini) < 2:
			continue
		if "=" not in (citeste(radacini[0].frontend_id, "fbc_connect_choices") or ""):
			continue
		rez.append((radacini[0].slot, radacini[1].slot))
	return rez


def perechi_inverse(tunere):
	"""[(B, A)]: for each FBC set with at least two roots, the second root as destination and the first as source
	(cable in jack B, settings on A). Any choice format: cable put in the other jack is not version-dependent."""
	from Components.HdsFbc import RADACINA
	grupe = {}
	for t in tunere:
		if getattr(t, "fbc_role", 0) != RADACINA or getattr(t, "fbc_set_id", None) is None:
			continue
		if t.frontend_id is None or t.frontend_id < 0:
			continue
		grupe.setdefault(t.fbc_set_id, []).append(t)
	rez = []
	for set_id in sorted(grupe):
		radacini = sorted(grupe[set_id], key=lambda t: t.frontend_id)
		if len(radacini) >= 2:
			rez.append((radacini[1].slot, radacini[0].slot))
	return rez


def invers(a, b):
	"""inverse pair: destination (where antenna is searched) is after source (tuner with settings)"""
	return a > b


def _valoare(cfg, cale, implicit=None):
	from Components import HdsLnb
	el = HdsLnb.element(cfg, cale)
	if el is None or HdsLnb._esteNimic(el):
		return implicit
	try:
		return el.value
	except Exception:
		return implicit


def _unicable_legat(cfg):
	return _valoare(cfg, "configMode") == "advanced" and bool(_valoare(cfg, "advanced.unicableconnected", False))


def poarta(a, b, cfg_de, altii):
	"""None (not the case), CANDIDATE or LINKED (another tuner depends on B: it is tested, but not moved). `cfg_de(slot)`
	= config.Nims[slot]; `altii` = slots of other satellite tuners."""
	cfg_a, cfg_b = cfg_de(a), cfg_de(b)
	if _valoare(cfg_a, "configMode") != "nothing":
		return None
	if _valoare(cfg_b, "configMode") not in ("simple", "advanced"):
		return None
	if _unicable_legat(cfg_b):
		return LEGAT
	for slot in altii:
		if slot in (a, b):
			continue
		cfg = cfg_de(slot)
		mod = _valoare(cfg, "configMode")
		if mod in LEGATURI and _int(_valoare(cfg, "connectedTo")) == b:
			return LEGAT
		if _unicable_legat(cfg) and _int(_valoare(cfg, "advanced.unicableconnectedTo")) == b:
			return LEGAT
	return CANDIDAT


def poartaFaraCablu(a, b, cfg_de):
	"""Two physical roots: B equal to A, A independent with universal LNB. Does not change SCR or internal demodulators."""
	ca, cb = cfg_de(a), cfg_de(b)
	if _valoare(cb, "configMode") != "equal" or _int(_valoare(cb, "connectedTo")) != a:
		return False
	mod = _valoare(ca, "configMode")
	if mod == "simple":
		return True
	if mod != "advanced" or _unicable_legat(ca):
		return False
	try:
		return not any(_valoare(lnb, "lof") == "unicable" for lnb in ca.advanced.lnb.values())
	except AttributeError:
		return False


def text_legat(a, b):
	return _("Tuner %(b)s could not receive the channel on its own input. It now uses the internal link to tuner %(a)s.") % {
		"a": litera(a), "b": litera(b)}


def cheie(a, b):
	"""pair key in flag: from where ("1") and where ("0") it moves"""
	return "%d>%d" % (b, a)


def citeste_semn(text):
	"""{"1>0": (result, time)} from the flag value; unknown words don't matter"""
	rez = {}
	for cuvant in (text or "").split():
		parti = cuvant.split(":")
		if len(parti) < 2 or parti[1] not in FINALE or ">" not in parti[0]:
			continue
		rez[parti[0]] = (parti[1], _int(parti[2]) if len(parti) > 2 else 0)
	return rez


def scrie_semn(semne):
	return " ".join("%s:%s:%d" % (k, semne[k][0], semne[k][1] or 0) for k in sorted(semne))


def text_mutat(a, b):
	return _("Antena este în mufa %(a)s. Receptorul a mutat singur setările tunerului %(b)s pe tunerul %(a)s, iar "
		"tunerul %(b)s a rămas neconfigurat. Nu trebuie să faci nimic.") % {"a": litera(a), "b": litera(b)}


def text_nesigur(a, b):
	return _("Tunerul %(b)s nu prinde semnal. Din versiunea 0.7.4 fiecare mufă a receptorului merge cu tunerul ei. "
		"Dacă antena este în mufa %(a)s: Meniu > Orientarea și setarea antenei > Setări tuner, configurează tunerul "
		"%(a)s la fel ca tunerul %(b)s, apoi pune tunerul %(b)s pe „nimic conectat”.") % {"a": litera(a), "b": litera(b)}


def text_nesigur_invers(a, b):
	"""inverse pair: B locked with A's settings (antenna is in jack B), but the move could not be done automatically"""
	return _("Antena este în mufa %(a)s, dar setările sunt pe tunerul %(b)s. Meniu > Orientarea și setarea antenei > "
		"Setări tuner: configurează tunerul %(a)s la fel ca tunerul %(b)s, apoi pune pe „nimic conectat” tunerul %(b)s "
		"și tunerele legate de el.") % {"a": litera(a), "b": litera(b)}


def text_nesigur_pereche(a, b):
	return text_nesigur_invers(a, b) if invers(a, b) else text_nesigur(a, b)


def frunze_de_mutat(cfg_b):
	"""[(path, text)]: tuner B values that move to A (without ConfigNothing and without tuner-specific keys)"""
	from Components import HdsLnbAplicare
	frunze = HdsLnbAplicare.instantaneu(cfg_b)[0]
	return sorted((cale, text) for cale, text in frunze.items() if cale not in CHEI_PROPRII)


def muta_in_memorie(cfg_a, cfg_b, verifica=None):
	"""B's values on A and B on "nothing connected", only in `value` (nothing saved). None if everything matched
	(rereading from scrieValori and `verifica()`), otherwise the error text, with A and B put back."""
	from Components import HdsLnbAplicare as LA
	perechi = frunze_de_mutat(cfg_b)
	frunze_a = LA.instantaneu(cfg_a)[0]
	nimic = LA._pastreazaNimic(cfg_a)
	# old remnants of A's advanced mode (from settings) do not mix over B's settings: `advanced`
	# section created now by NimManager.configModeChanged starts empty
	avansat_vechi = cfg_a.content.stored_values.pop("advanced", None)
	mod_b = cfg_b.configMode.value
	try:
		LA.scrieValori(cfg_a, perechi)
		cfg_b.configMode.value = "nothing"
		if verifica is not None and not verifica():
			raise ValueError("satelitii tunerului A nu sunt cei ai lui B")
	except Exception as eroare:
		greseala = "%s: %s" % (type(eroare).__name__, eroare)
		try:
			cfg_b.configMode.value = mod_b
			rele = LA.restaureaza(cfg_a, frunze_a)
			LA._punLaLocNimic(cfg_a, nimic)
			if avansat_vechi is not None:
				cfg_a.content.stored_values["advanced"] = avansat_vechi
			if rele:
				greseala += " (nepuse la loc: %s)" % ", ".join(rele[:5])
		except Exception as e:
			greseala += " (intoarcerea: %r)" % (e,)
		return greseala
	return None


def salveaza(cfg_a, cfg_b):
	"""A whole, B's mode and "user selected" on B, then settings to disk"""
	cfg_a.save()
	cfg_b.configMode.save()
	if "hdsAlesDeOm" in cfg_b.content.items:
		cfg_b.hdsAlesDeOm.value = True
		cfg_b.hdsAlesDeOm.save()
	from Components.config import configfile
	configfile.save()


# ---------------------------------------------------------------- status on receiver
def _nm():
	from Components.NimManager import nimmanager
	return nimmanager


def _cfg(slot):
	from Components.config import config
	return config.Nims[slot]


def _semn():
	from Components.config import config, ConfigText
	if "hds_fbc_mutare" not in config.misc.content.items:
		config.misc.hds_fbc_mutare = ConfigText(default="", fixed_size=False)
	return config.misc.hds_fbc_mutare


def _scrie_semn(semne):
	el = _semn()
	el.value = scrie_semn(semne)
	el.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("settings: %r" % (e,))


def _satelit_sloturi(nm):
	try:
		return list(nm.getNimListOfType("DVB-S"))
	except Exception:
		return [t.slot for t in nm.nim_slots if t.isCompatible("DVB-S")]


def de_judecat(scrie=False):
	"""[(A, B, CANDIDATE|LINKED)]: pairs waiting for test. With `scrie` (only at startup, from values read from settings),
	those that are not the case receive the sign; later they just aren't tested anymore (a value changed in the
	tuner screen and not saved leaves no sign)."""
	nm = _nm()
	from Components import HdsFbc
	perechi = perechi_fbc(nm.nim_slots, HdsFbc._citeste) + perechi_inverse(nm.nim_slots)
	if not perechi:
		return []
	semne = citeste_semn(_semn().value)
	sloturi = _satelit_sloturi(nm)
	rez, schimbat = [], False
	for a, b in perechi:
		k = cheie(a, b)
		if k in semne:
			continue
		if invers(a, b):
			# antenna proven in source jack (usual move was done), or no response at current boot
			if k in _amanate or semne.get(cheie(b, a), ("",))[0] == MUTAT:
				continue
			fel = poarta(a, b, _cfg, sloturi)
			if fel is not None:
				rez.append((a, b, fel))
			continue
		fel = poarta(a, b, _cfg, sloturi)
		if fel is None and scrie:
			semne[k] = (NU_E_CAZUL, int(time.time()))
			schimbat = True
			_jurnal("%s: nu e cazul (tunerul %s configurat sau %s neconfigurat)" % (k, litera(a), litera(b)))
		elif fel is not None:
			rez.append((a, b, fel))
	# An equal-to-A configuration saved before routing correction may have a single cable.
	for b, a in perechi_inverse(nm.nim_slots):
		k = cheie(a, b)
		if (poartaFaraCablu(a, b, _cfg) and k not in _amanate and
			semne.get(k, ("",))[0] not in (B_ARE_SEMNAL, LEGAT_AUTO) and
			not any(x[:2] == (a, b) for x in rez)):
			rez.append((a, b, FARA_CABLU))
	if schimbat:
		_scrie_semn(semne)
	return rez


def stare_web(acum=None):
	"""{slot: text} for the tuner web page: "moved" on tuner A (ZILE_RAND_WEB days), "uncertain" on tuner B as
	long as A is still unconfigured and B configured. Same texts as on the TV."""
	if acum is None:
		acum = time.time()
	rez = {}
	for k, (rezultat, ora) in citeste_semn(_semn().value).items():
		b, a = (_int(x) for x in k.split(">", 1))
		if a is None or b is None:
			continue
		if rezultat == LEGAT_AUTO:
			try:
				if _valoare(_cfg(b), "configMode") == "loopthrough" and _int(_valoare(_cfg(b), "connectedTo")) == a:
					rez[b] = text_legat(a, b)
			except Exception:
				pass
		elif rezultat == MUTAT and acum - (ora or 0) < ZILE_RAND_WEB * 86400:
			rez[a] = text_mutat(a, b)
		elif rezultat == NESIGUR:
			try:
				if _valoare(_cfg(a), "configMode") == "nothing" and \
						_valoare(_cfg(b), "configMode") in ("simple", "advanced"):
					rez[b] = text_nesigur_pereche(a, b)
			except Exception:
				pass
	return rez


# ---------------------------------------------------------------- links with enigma2
def _nav():
	import NavigationInstance
	return NavigationInstance.instance


def _ref_text(ref):
	if ref is None:
		return None
	try:
		return ref.toString()
	except Exception:
		return str(ref)


def citeste_canalul():
	"""(locked, tuner, reference as text, service) for the channel that works, if it is satellite and has a tuner, otherwise
	None. getFrontendStatus() without argument returns the dictionary (lib/service/iservice.h)."""
	nav = _nav()
	serviciu = nav.getCurrentService() if nav is not None else None
	info = serviciu.frontendInfo() if serviciu is not None else None
	if info is None:
		return None
	date = info.getFrontendData() or {}
	tp = info.getTransponderData(True) or {}
	if tp.get("tuner_type") != "DVB-S":
		return None
	tuner = _int(date.get("tuner_number"))
	if tuner is None:
		return None
	stare = info.getFrontendStatus()
	prins = bool(stare.get("tuner_locked")) if isinstance(stare, dict) else False
	return prins, tuner, _ref_text(nav.getCurrentlyPlayingServiceReference()), serviciu


def _motiv_ocupat():
	"""why it cannot be tested now (text for log), or "" """
	from Components import HdsTunerB
	if HdsTunerB._ecran_standby() is not None:
		return "standby"
	motiv = HdsTunerB._motiv_acum()
	if motiv:
		return motiv
	try:
		from Components import HdsLnbAplicare
		motiv = HdsLnbAplicare.motivOcupat(_sesiune)
	except Exception as e:
		motiv = "verificarea tunerului: %r" % (e,)
	return motiv or ""


def _clasa_proba(fara_cablu=False):
	from Components import HdsTunerB

	class ProbaA(HdsTunerB.Proba):
		"""Put in memory "same as B", on the transponder of the channel on B (HdsTunerB.Test, phase 1, with roles reversed:
		there `a` gives the settings and `b` is the tested tuner). In addition: its term (with motor, longer) and the channel
		on B read at each step: B catches -> "b_prins"; other channel or other tuner -> "yielded"."""

		def __init__(self, a, b, tp, ref, secunde, la_sfarsit):
			HdsTunerB.Proba.__init__(self, 1, b, a, "equal", tp, (), la_sfarsit)
			self.ref, self.secunde, self.slot_b = ref, secunde, b

		def porneste(self):
			if not fara_cablu:
				return HdsTunerB.Proba.porneste(self)
			# A remains independent. A equal to B would create a cycle with B equal to A.
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._pas)
			if not self._acord(self.b, self.t1):
				return self._termina("cedat")
			self._incepe_pas("b_t1", (self.b,))

		def _incepe_pas(self, pas, sloturi):
			HdsTunerB.Proba._incepe_pas(self, pas, sloturi)
			self.termen = time.monotonic() + self.secunde

		def _pas(self):
			try:
				citire = citeste_canalul()
			except Exception:
				citire = None
			if citire is None or citire[1] != self.slot_b or citire[2] != self.ref:
				return self._termina("cedat")
			if citire[0]:
				return self._termina("b_prins")
			return HdsTunerB.Proba._pas(self)

	return ProbaA


def _arata(text, timeout=-1):
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddNotification(MessageBox, text, MessageBox.TYPE_INFO, timeout=timeout)
	except Exception as e:
		_jurnal("mesajul de pe ecran: %r" % (e,))


def _hotaraste(a, b, rezultat, motiv=""):
	semne = citeste_semn(_semn().value)
	semne[cheie(a, b)] = (rezultat, int(time.time()))
	_scrie_semn(semne)
	_citiri.pop(cheie(a, b), None)
	if rezultat == B_ARE_SEMNAL:
		# MI7 (15.11.2026): tuner has signal on its jack; old line ("no signal, antenna searched") was confusing
		_jurnal_tuner("tunerul %s are semnal pe mufa lui: nimic schimbat (perechea cu mufa %s, %s)%s" % (litera(b),
			litera(a), rezultat, (" (%s)" % motiv) if motiv else ""))
	else:
		_jurnal_tuner("tunerul %s fara semnal, antena cautata in mufa %s: %s%s" % (litera(b), litera(a), rezultat,
			(" (%s)" % motiv) if motiv else ""))
	if rezultat == NESIGUR:
		_arata(text_nesigur_pereche(a, b))


def _amana(a, b, motiv):
	"""inverse pair without response: nothing written, no message; judged again at next boot"""
	_amanate.add(cheie(a, b))
	_citiri.pop(cheie(a, b), None)
	_jurnal_tuner("tunerul %s fara semnal, nici mufa %s nu prinde cu setarile lui (%s): reluat la pornirea urmatoare"
		% (litera(b), litera(a), motiv))


def _rand_tuner(slot):
	try:
		from Components import HdsJurnalTuner
		return HdsJurnalTuner.randTuner(_nm().nim_slots[slot])
	except Exception as e:
		return "%s: %r" % (litera(slot), e)


def _reporneste(ref):
	"""the channel stopped for moving starts again after MS_ELIBERARE, if the user hasn't started another one in the meantime; in
	standby the Standby screen takes it, upon wake-up"""
	global _ceas_pornire
	if ref is None:
		return

	def porneste_canalul():
		global _ceas_pornire
		_ceas_pornire = None
		nav = _nav()
		try:
			from Components import HdsTunerB
			standby = HdsTunerB._ecran_standby()
			if standby is not None:
				if getattr(standby, "prev_running_service", None) is None:
					standby.prev_running_service = ref
				return
			if nav.getCurrentlyPlayingServiceReference() is None:
				nav.playService(ref, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("pornirea canalului: %r" % (e,))

	from enigma import eTimer
	_ceas_pornire = eTimer()
	_ceas_pornire.callback.append(porneste_canalul)
	_ceas_pornire.start(MS_ELIBERARE, True)


def _muta(a, b):
	"""A locked with B's settings, B didn't: the move, once. Returns the result written in the flag."""
	nm, nav = _nm(), _nav()
	cfg_a, cfg_b = _cfg(a), _cfg(b)
	ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
	try:
		nav.stopService()
	except Exception as e:
		_jurnal("oprirea canalului: %r" % (e,))
	inainte = (_rand_tuner(a), _rand_tuner(b))
	sateliti_b = [int(x[0]) for x in nm.getSatListForNim(b)]

	def verifica():
		return [int(x[0]) for x in nm.getSatListForNim(a)] == sateliti_b

	greseala = muta_in_memorie(cfg_a, cfg_b, verifica)
	if greseala is None:
		try:
			salveaza(cfg_a, cfg_b)
		except Exception as e:
			greseala = "salvarea: %r" % (e,)
	try:
		nm.sec.update()
	except Exception as e:
		_jurnal("sec: %r" % (e,))
	_reporneste(ref)
	if greseala is not None:
		_jurnal_tuner("mutarea %s -> %s nu s-a facut: %s" % (litera(b), litera(a), greseala))
		return NESIGUR, greseala
	_jurnal_tuner("setarile tunerului %s mutate pe %s (antena in mufa %s). Inainte: %s || %s. Dupa: %s || %s" % (
		litera(b), litera(a), litera(a), inainte[0], inainte[1], _rand_tuner(a), _rand_tuner(b)))
	_arata(text_mutat(a, b), 20)
	return MUTAT, ""


def _leagaFaraCablu(a, b):
	"""A locked, B didn't. Only B's mode is changed, with revert on any error."""
	if not poartaFaraCablu(a, b, _cfg) or _motiv_ocupat():
		return NESIGUR, "configurare schimbata sau receptor ocupat"
	citire = citeste_canalul()
	if citire is None or citire[0] or citire[1] != b:
		return NESIGUR, "canal schimbat sau semnal revenit"
	nm, nav, cb = _nm(), _nav(), _cfg(b)
	ref = nav.getCurrentlyPlayingServiceReference()
	inainte = _rand_tuner(b)
	try:
		nav.stopService()
		cb.configMode.value = "loopthrough"
		nm.sec.update()
		from Components import HdsFbc
		if not HdsFbc.ruteaza(nm.nim_slots, b, a):
			raise RuntimeError("internal FBC route failed")
		cb.configMode.save()
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		cb.configMode.value = "equal"
		cb.configMode.save()
		try:
			nm.sec.update()
			from Components.config import configfile
			configfile.save()
		except Exception as revenire:
			_jurnal_tuner("revenirea legaturii %s: %r" % (litera(b), revenire))
		_reporneste(ref)
		return NESIGUR, str(e)
	_reporneste(ref)
	_jurnal_tuner("tunerul %s fara semnal pe mufa lui, %s a prins: legat intern. Inainte: %s. Dupa: %s" % (
		litera(b), litera(a), inainte, _rand_tuner(b)))
	_arata(text_legat(a, b), 20)
	return LEGAT_AUTO, ""


def _gata(a, b, fel, rezultat, asteptat=None):
	global _proba, _esecuri
	_proba = None
	_jurnal("proba tunerului %s cu setarile lui %s: %s" % (litera(a), litera(b), rezultat))
	try:
		if rezultat == "prins":
			if fel == FARA_CABLU:
				if asteptat is not None and asteptat != (frunze_de_mutat(_cfg(a)), frunze_de_mutat(_cfg(b))):
					_amana(a, b, "setarile schimbate in timpul probei")
					_programeaza()
					return
				final, motiv = _leagaFaraCablu(a, b)
				if final == LEGAT_AUTO:
					_hotaraste(a, b, final, motiv)
				else:
					_amana(a, b, motiv)
			elif fel == LEGAT:
				_hotaraste(a, b, NESIGUR, "alt tuner e legat de %s" % litera(b))
			else:
				final, motiv = _muta(a, b)
				_hotaraste(a, b, final, motiv)
		elif rezultat == "b_prins":
			_hotaraste(a, b, B_ARE_SEMNAL)
		elif rezultat == "neprins":
			if fel == FARA_CABLU or invers(a, b):
				_amana(a, b, "nici %s nu prinde" % litera(a))
			else:
				_hotaraste(a, b, NESIGUR, "nici %s nu prinde" % litera(a))
		elif _in_pornire:
			# test didn't start at all on A (raw channel or tuning): a few times -> unsure, with the message
			_esecuri += 1
			_citiri.pop(cheie(a, b), None)
			if _esecuri >= ESECURI_LA_PORNIRE:
				if fel == FARA_CABLU or invers(a, b):
					_amana(a, b, "proba n-a putut porni pe %s" % litera(a))
				else:
					_hotaraste(a, b, NESIGUR, "proba n-a putut porni pe %s" % litera(a))
		else:
			_citiri.pop(cheie(a, b), None)     # interrupted (other channel, recording): resumes from the beginning
	except Exception as e:
		_jurnal("dupa proba: %r" % (e,))
	_programeaza()


def _porneste_proba(a, b, fel, citire):
	global _proba, _incercari, _in_pornire
	_incercari += 1
	from Components import HdsTunerB
	from Components import HdsGasireSemnal as G
	prins, tuner, ref, serviciu = citire
	pozitii = [int(x[0]) for x in _nm().getSatListForNim(b)]
	tp = G.transponder_din_serviciu(serviciu, pozitii)
	if tp is None:
		_jurnal("canalul de pe %s nu are un transponder bun pentru proba" % litera(b))
		return False
	secunde = PROBA_MOTOR_S if HdsTunerB.are_motor(_cfg(b)) else PROBA_S
	_jurnal("proba: tunerul %s cu setarile lui %s, %d kHz, %d s" % (litera(a), litera(b), tp["frequency"], secunde))
	clasa = _clasa_proba(fara_cablu=True) if fel == FARA_CABLU else _clasa_proba()
	asteptat = (frunze_de_mutat(_cfg(a)), frunze_de_mutat(_cfg(b))) if fel == FARA_CABLU else None
	_proba = clasa(a, b, tp, ref, secunde, lambda rezultat: _gata(a, b, fel, rezultat, asteptat))
	_in_pornire = True
	try:
		_proba.porneste()
	except Exception as e:
		_jurnal("proba: %r" % (e,))
		if _proba is not None:
			_proba._termina("cedat")
	finally:
		_in_pornire = False
	return True


def bataie():
	"""A read: channel on B catches -> B has signal; no signal for CITIRI_FARA_SEMNAL or in a row (same channel) -> A's
	test. Returns True while there is still something to judge."""
	global _ultimul_motiv
	if _proba is not None:
		return True
	perechi = de_judecat()
	if not perechi:
		return False
	citire = citeste_canalul()
	pereche = None
	if citire is not None:
		for p in perechi:
			if p[1] == citire[1]:
				pereche = p
				break
	if pereche is None:
		_citiri.clear()
		return True
	a, b, fel = pereche
	k = cheie(a, b)
	if citire[0]:
		_hotaraste(a, b, B_ARE_SEMNAL)
		return len(perechi) > 1
	vechi = _citiri.get(k)
	n = vechi[1] + 1 if vechi is not None and vechi[0] == citire[2] else 1
	_citiri[k] = (citire[2], n)
	if n < CITIRI_FARA_SEMNAL:
		return True
	motiv = _motiv_ocupat()
	if motiv:
		if motiv != _ultimul_motiv:
			_jurnal("proba amanata: %s" % motiv)
		_ultimul_motiv = motiv
		return True
	_ultimul_motiv = ""
	if _incercari >= INCERCARI_PE_PORNIRE:
		_jurnal("%d probe nehotarate la pornirea asta: se reia la pornirea urmatoare" % _incercari)
		return False
	_porneste_proba(a, b, fel, citire)
	return True


def _bataie():
	try:
		mai_e = bataie()
	except Exception as e:
		# an unexpected error is not repeated at every beat: resumes at next boot
		_jurnal("bataie: %r" % (e,))
		mai_e = False
	if mai_e and _proba is None:
		_programeaza()


def _programeaza():
	if _ceas is not None and _proba is None:
		_ceas.start(PAS_S * 1000, True)


def porneste(session):
	"""From mytest.py. Without FBC, or without any pair to judge (flag, gate), does nothing."""
	global _sesiune, _ceas
	_sesiune = session
	if not de_judecat(scrie=True):
		return
	from enigma import eTimer
	_ceas = eTimer()
	_ceas.callback.append(_bataie)
	_ceas.start(PRIMA_S * 1000, True)
