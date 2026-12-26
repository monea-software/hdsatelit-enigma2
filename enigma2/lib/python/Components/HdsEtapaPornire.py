# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEtapaPornire.py (VDU1412A, 14.12.2026; Eduard 20:32: "let the boot take longer to load and prepare everything before
# enigma2 appears, so there are no more slowdowns, even if another 1 minute is added; let there be another stage where it
# says: enigma has been loaded, but now we are optimizing the boot").
#
# From 297dafced, 75fa11ced and 37bf9a230 (10.12) the main menu (with the small display summary and theme index) and the second
# bar (SecondInfoBar) were prepared in slices on the interface thread AFTER it appeared: on Zgemma H8.2H. Plus a slice of the
# second bar held the thread 10,3 s, and MENU in the first ~2 minutes opened the empty frame _HdsMeniuInPregatire (PRZ1412B,
# 14.12). Now, at the first boot of the InfoBar, everything is done BEFORE the interface is shown: InfoBar.onLayoutFinish
# (runs in applySkin, before execBegin/show) calls run(), which finishes both preparations on the spot. While the stage lasts, the
# boot bar (Components/HdsBaraPornire.py, the helper that draws itself in /dev/fb0) remains on the screen with the "optimization"
# step ("Enigma2 loaded, preparing interface") and advances through the HdsEtapa:* steps; only at the end does the helper
# leave and the OSD clears (as before runNextScreen), then the interface appears, without any preparation slices.
#
# The request is made only by mytest.py, when the first screen is InfoBar (no wizard, safe mode or model watchdog). On other paths
# (the InfoBar screen opened after the wizard, MoviePlayer, an external theme) the stage does not run and the reserve slices
# remain, with termination on key (VDU1412A 18:25). The watchdog (HdsPaznic.ocupat) knows the main thread is working; hds-rezerva
# counts enigma2's processor time as progress anyway (RPC1312A), so the stage does not give E305.
#
# Do not discard: any error leaves the stage halfway (the slices finish the rest) and the boot bar still leaves.
#
# VDU1412A 15.12 (coordinator note 00:08): the first step sets the channel list root (ChannelSelection.hdsPregatesteLista, PRF0212C,
# until now at 300 s after boot): on Viper the list opened 4-7 s after the interface lasted ~1 s, because the first opening set
# the mode and filled the list ("list without mode or without root"). The 300 s timer remains a fallback (it does nothing if
# the list already has the mode). Runs before startupService (onShown): at "last channel" the root remains, for other choices
# the boot chain sets its own mode and location, as before. Note 00:40 (single-core receivers
# and slow NAND): after PLAFON_S seconds the remaining steps are not performed in the stage; the interface appears
# with what is ready, and the rest is done by the fallback slices (menu, second bar) and the list timer. VDU1412A
# 15.12 03:55: the "picons" step reads the picon index on the spot (Tools/PiconResolver.pregateste_index); it was started
# by the first channel list, and its publication redrew it (Viper: first frame ~250 ms, then changes up to 0.6-1.1 s).

from time import monotonic

_stare = {"ceruta": False, "facuta": False, "opreste": None, "deoparte": False}
_CHEIE_PAZNIC = "etapa-pornire"
PLAFON_S = 90


def cere(opreste, pasi=None):
	"""mytest.py: first screen is InfoBar and boot bar is still alive. stop() puts bar aside and clears
	OSD; called once, at end of stage (or by mytest, if stage didn't run). pasi (MNV1812B): the generator of the boot
	steps that ran after the interface appeared (mytest._hdsPasiDupaPrimulEcran); the stage runs them before showing it,
	mytest runs in slices whatever is left."""
	_stare["ceruta"] = True
	_stare["opreste"] = opreste
	_stare["pasi"] = pasi


def ceruta():
	return _stare["ceruta"] and not _stare["facuta"]


def _profil(ident):
	try:
		from Tools.Profile import profile
		profile(ident)
	except Exception:
		pass


def ruleaza(infobar):
	"""From InfoBar.onLayoutFinish (before showing). Without request does nothing."""
	if not ceruta():
		return False
	_stare["facuta"] = True
	inceput = _stare["inceput"] = monotonic()
	rezultate = []
	try:
		try:
			from Components import HdsPaznic
			HdsPaznic.ocupat(_CHEIE_PAZNIC, "pregatirea interfetei inaintea aratarii", 600)
		except Exception:
			HdsPaznic = None
		pasi = (
			("lista", "HdsEtapa:lista", getattr(infobar, "hdsEtapaLista", None)),
			("sigle", "HdsEtapa:sigle", _sigle),
			("meniu", "HdsEtapa:meniu", getattr(infobar, "hdsEtapaMeniu", None)),
			("bara_a_doua", "HdsEtapa:bara", getattr(infobar, "hdsEtapaSeconda", None)),
			("capabilitati", "HdsEtapa:submeniuri", _capabilitati),
			("pornire", "HdsEtapa:pornire", _pasiPornire),
			("module", "HdsEtapa:pornire", _module),
			("submeniuri", "HdsEtapa:submeniuri", lambda: _submeniuri(infobar)),
			("extensii", "HdsEtapa:extensii", _extensiiGata),
		)
		for nume, ident, functie in pasi:
			if monotonic() - inceput > PLAFON_S:
				# rest after interface, on slices (menu, second bar) and on list timer; their clocks remain running
				rezultate.append("%s=sarit_plafon" % nume)
				continue
			_profil(ident)
			t = monotonic()
			try:
				ok = bool(functie()) if functie is not None else None
			except Exception as eroare:
				ok = type(eroare).__name__
			rezultate.append("%s=%s/%.0fms" % (nume, ok, (monotonic() - t) * 1000))
		# also over PLAFON_S: the slowest receivers gain the most
		rezultate.append(puneDeoparte())
		_profil("HdsEtapa:gata")
	finally:
		try:
			if HdsPaznic is not None:
				HdsPaznic.liber(_CHEIE_PAZNIC)
		except Exception:
			pass
		print("[HdsEtapa] pregatirea inaintea interfetei: %s total_ms=%.0f" % (" ".join(rezultate), (monotonic() - inceput) * 1000))
		opresteBara()
	return True


# VIT2212A (22.12.2026): a whole pass of the Python garbage collector walks every object alive, on the interface thread: over 200.000 after
# the start-up, 0.2 s on the PC and ~0.7 s on Zgemma H8.2H SE, once every few minutes of use, over whatever key came then. Nothing in the
# start-up objects is garbage: they live until the exit. So one last pass runs here, before the interface is shown, and then they are set
# aside (gc.freeze): the collector goes on by itself with the same thresholds, over what was made after the start-up.
# What is lost: a cycle made only of start-up objects, dropped later, is no longer freed (without a cycle everything is freed at once, by
# counting, as before); it cannot be more than what is alive here. Where a cycle must be broken for sure, trecereIntreaga().
def puneDeoparte(colecteaza=True):
	"""Once per start; colecteaza=False: without the pass (the interface is already on the screen). -> text for the log line."""
	if _stare["deoparte"]:
		return "gunoi=facut"
	try:
		import gc
		t = monotonic()
		luate = gc.collect() if colecteaza else 0
		gc.freeze()
		_stare["deoparte"] = True
		return "gunoi=%d/%d_deoparte/%.0fms" % (luate, gc.get_freeze_count(), (monotonic() - t) * 1000)
	except Exception as eroare:
		return "gunoi=%s" % type(eroare).__name__


def trecereIntreaga():
	"""gc.collect() as before puneDeoparte: over everything, the start-up objects too. -> how many were freed."""
	import gc
	if not _stare["deoparte"]:
		return gc.collect()
	gc.unfreeze()
	try:
		return gc.collect()
	finally:
		gc.freeze()


# PLG1512A (15.12.2026, Eduard 11:29: list of plugins in minutes): on Zgemma H8.2H Plus the first opening of Extensions after boot
# waited ~27 s for the first catalog read (with it: 15,3 s -> 2,3 s at 10 s after interface). The last step of the stage starts
# the read on a thread (Components/HdsExtensiiLucru.pregatesteCatalogul) and waits for it at most TERMEN_EXTENSII_S,
# never over PLAFON_S from the beginning of the stage; what is not ready then finishes on the thread and is remembered when
# ready. After the other steps, not in parallel with them: on .133 started at the beginning it gains nothing (stage 36,7 s, as
# 20,9 s + 17,6 s) and lengthened the list (1,5 -> 5,8 s) and the second bar (12,7 -> 19,6 s), with the risk that on a slower
# receiver the menu or bar would pass PLAFON_S and remain on slices after the interface.
TERMEN_EXTENSII_S = 30


def _extensiiGata():
	from Components import HdsExtensiiLucru
	HdsExtensiiLucru.pregatesteCatalogul()
	ramas = PLAFON_S - (monotonic() - _stare.get("inceput", monotonic()))
	return HdsExtensiiLucru.asteaptaCatalogul(max(0.0, min(TERMEN_EXTENSII_S, ramas)))


def _submeniuri(infobar):
	"""MNV1812A (18.12.2026): the submenus of the main menu (2 levels) built here, before the interface, and then shown
	again from memory (Screens/Menu.py, MNU1512A reuse). The reuse reached 0.8.1, but this step did not: after every
	boot the FIRST opening of every submenu built its screen on the interface thread (Pro theme: 200-370 ms on Viper 4K
	V20 and Zgemma H8.2H SE, canaries CNR1812A). Never over PLAFON_S from the beginning of the stage: what is not
	built here is built at its first opening, as before."""
	from Screens.Menu import pregatesteSubmeniuri
	# after the second bar (it must not fall to slices after the interface); REZERVA_EXTENSII_S stays for the last step
	ramas = PLAFON_S - (monotonic() - _stare.get("inceput", monotonic())) - REZERVA_EXTENSII_S
	construite, gata, _durata = pregatesteSubmeniuri(infobar.session, plafon_s=max(0.0, ramas))
	return construite + gata > 0


REZERVA_EXTENSII_S = 10


def _pasiPornire():
	"""MNV1812B (18.12.2026; Eduard 14.12 20:32 "the boot prepares EVERYTHING before the interface, +1 minute allowed",
	18.12 10:26 the first key after the interface): the boot steps that ran after the interface appeared, in slices on
	its thread (settings copy, notifications, front display, picture settings, beta tester, the deferred queue...;
	Viper 4K V20: 2-5 s, single steps up to 2.2 s, the first key waited 1-2.7 s) run here, before showing it. Never over
	PLAFON_S (REZERVA_EXTENSII_S kept for the last step): what is left runs after the interface in slices, as before.
	Every step of mytest catches its own errors; an error that still escapes the generator ends it here, with the
	line in the log, and the steps after it do not run (in mytest it restarted the interface, quitMainloop(5))."""
	pasi = _stare.get("pasi")
	_stare["pasi"] = None
	if pasi is None:
		return None
	limita = _stare.get("inceput", monotonic()) + PLAFON_S - REZERVA_EXTENSII_S
	try:
		from Tools import Notifications
		inainte = len(Notifications.notifications)
	except Exception:
		Notifications = None
	try:
		return _ruleazaPasii(pasi, limita)
	finally:
		if Notifications is not None:
			_tineNotificarile(Notifications, inainte)


def _tineNotificarile(Notifications, inainte):
	"""The windows the boot steps queue (settings restored, "What's new" after an update, the one-time hints, the orphan
	bouquets question) waited for the interface: they were queued after it appeared, so InfoBar was shown and the first
	channel started before them. Queued here, InfoBar.execBegin would open them first (onExecBegin checkNotifications),
	before it is shown and before the first channel. Kept aside until mytest gives them back (elibereazaNotificarile)."""
	try:
		noi = Notifications.notifications[inainte:]
		if noi:
			del Notifications.notifications[inainte:]
			_stare.setdefault("notificari", []).extend(noi)
	except Exception as eroare:
		print("[HdsEtapa] notificarile pasilor: %s" % type(eroare).__name__)


def notificariTinute():
	"""INT2412A: the windows kept aside now, the list itself. Whoever looks in the queue for his own request between the stage and
	elibereazaNotificarile (the main loop has a turn between them) finds it here (HdsStandbyTv._standbyInCoada, Standby.stergeStandbyDinCoada)."""
	return _stare.get("notificari") or []


def elibereazaNotificarile():
	"""mytest.py, after the first screen (InfoBar shown): the windows kept by the stage go to the queue, as when the steps
	ran after the interface; InfoBar opens them (Notifications.notificationAdded)."""
	noi = _stare.pop("notificari", None)
	if not noi:
		return 0
	try:
		from Tools import Notifications
		Notifications.notifications.extend(noi)
		for apel in list(Notifications.notificationAdded):
			try:
				apel()
			except Exception as eroare:
				print("[HdsEtapa] notificarea: %s" % type(eroare).__name__)
	except Exception as eroare:
		print("[HdsEtapa] notificarile pasilor: %s" % type(eroare).__name__)
	return len(noi)


def _ruleazaPasii(pasi, limita):
	try:
		while True:
			# the slow steps in the log, as mytest.py does for the boot ("pasul de la mytest.py:N")
			cadru = getattr(pasi, "gi_frame", None)
			linia = cadru.f_lineno if cadru is not None else 0
			t0 = monotonic()
			try:
				next(pasi)
			except StopIteration:
				return True
			t1 = monotonic()
			if t1 - t0 >= 0.15:
				print("[HdsEtapa] pasul pornirii de la mytest.py:%d %d ms" % (linia, (t1 - t0) * 1000))
			if t1 > limita:
				print("[HdsEtapa] pasii pornirii: plafonul etapei, restul dupa interfata")
				return False
	except Exception as eroare:
		print("[HdsEtapa] pasii pornirii: eroare %s dupa mytest.py:%d: %s" % (type(eroare).__name__, linia, eroare))
		return False


# MNV1812B (18.12.2026): modules imported lazily on the interface thread in the first second after the interface
# appeared, measured on Viper 4K V20 with the probe (/tmp/mnu-sonda-import, the press at t~0: MENU 0.9-1.2 s): InfoBar's
# own slices (the permanent clock, teletext), the dish motor heartbeat (HdsMotorComenzi, HdsSemnalDetalii), the first
# channel (DAB+/T2-MI zap extension, network tuner, audio log, IPTV playback pool), the Pro panel (IPTV stream bar) and
# the first main menu (HdsCautiCeva). Imported here, before the interface; a missing one changes nothing.
MODULE_PREGATITE = (
	"Screens.HdsCeasPermanent", "Components.HdsTeletextCopie", "Components.HdsMotorComenzi",
	"Components.HdsSemnalDetalii", "Hds.DabT2.lamedb", "Hds.DabT2.abertis", "Components.HdsAparateRetea",
	"Components.HdsBaraFlux", "Components.HdsJurnalZapAudio", "concurrent.futures.thread", "Components.HdsCautiCeva",
)

# VIT2212A: with speech translation on, its modules for listening ahead were loaded at the first channel change (~150 ms, right
# after the key, on Zgemma H8.2H SE, 22.12.2026); without it they are not loaded
MODULE_VORBIRE = ("Components.HdsVorbireAvans", "Components.HdsSunetAvans", "Components.HdsCopieSunet")


def _deIncarcat():
	try:
		import sys
		vorbire = sys.modules.get("Components.HdsVorbire")
		if vorbire is not None and vorbire.initConfig().pornit.value:
			return MODULE_PREGATITE + MODULE_VORBIRE
	except Exception as eroare:
		print("[HdsEtapa] traducerea vorbirii: %s" % type(eroare).__name__)
	return MODULE_PREGATITE


def _module():
	from importlib import import_module
	gata = 0
	module = _deIncarcat()
	for nume in module:
		try:
			import_module(nume)
			gata += 1
		except Exception as eroare:
			print("[HdsEtapa] modulul %s: %s" % (nume, type(eroare).__name__))
	# the DAB+/T2-MI zap extension read its transponder list (JSON, with regular expressions compiled) at the first zap,
	# on the interface thread: 90 + 63 ms on Viper 0.4-0.5 s after the interface appeared (probe sampling)
	try:
		import sys
		intrare = sys.modules.get("Hds.DabT2.intrare")
		for controlor in list(getattr(intrare, "_controlori", {}).values()):
			controlor.lista()
	except Exception as eroare:
		print("[HdsEtapa] lista DAB+/T2-MI: %s" % type(eroare).__name__)
	return gata == len(module)


def _capabilitati():
	"""MNV1812A: the capabilities that decide the rows of some submenus (requires= in menu.xml) published before the
	submenus are built. They were published by boot steps AFTER the interface (mytest.py: HdsAfisaj, HdsCalitateImagine,
	HdsReglajeImagine; HdsProcesor on its thread), so the reuse check remade Settings > Image and Settings > System and
	devices on the interface thread at +5..+15 s after it appeared (200-300 ms each, canaries 18.12). The same functions
	those steps call, so the steps later find everything ready; any error stays in the log and the step goes on."""
	facute = []
	for nume, functie in (("HdsProcesor", _capProcesor), ("HdsAfisaj", _capAfisaj),
			("HdsCalitateImagine", _capCalitate), ("HdsReglajeImagine", _capReglaje)):
		try:
			functie()
			facute.append(nume)
		except Exception as eroare:
			print("[HdsEtapa] capabilitatea %s: %s" % (nume, type(eroare).__name__))
	return len(facute) == 4


def _capProcesor():
	# only the menu row: the settings stay with the read prepared on its thread (HdsProcesor.porneste(pe_fir=True)),
	# which publishes the same value again
	from Components import HdsProcesor
	from Components.SystemInfo import SystemInfo
	SystemInfo["HdsProcesor"] = HdsProcesor.disponibil()


def _capAfisaj():
	from Components import HdsAfisaj
	HdsAfisaj.initConfig()


def _capCalitate():
	from Components import HdsCalitateImagine
	HdsCalitateImagine.publicaCapabilitatea()


def _capReglaje():
	from Components import HdsReglajeImagine
	HdsReglajeImagine.citestePlaca()


def _sigle():
	from Tools.PiconResolver import pregateste_index, sigle_pornite
	if not sigle_pornite():
		return None
	gata = pregateste_index("picon")
	if not gata:
		try:
			from Tools import PiconResolver as P
			print("[HdsEtapa] sigle: indexul lipseste (generatia %s, dosare %r, fir %r)" % (P.generatie_sigle(),
				P._dosare.get("picon"), P._fire_index.get("picon")))
		except Exception as eroare:
			print("[HdsEtapa] sigle: %s" % type(eroare).__name__)
	return gata


def opresteBara():
	"""The boot bar runs only once (from here or mytest.py, after runNextScreen)."""
	opreste, _stare["opreste"] = _stare["opreste"], None
	if opreste is not None:
		try:
			opreste()
		except Exception as eroare:
			print("[HdsEtapa] oprirea barei de pornire: %s" % type(eroare).__name__)
