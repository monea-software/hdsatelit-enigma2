# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFirPluginuri.py: Third-party plugins that build bouquets on the main interface thread (KiddaC's JediMakerXtream; Bouquet Maker
# Xtream prepared, not yet linked) are moved here to a worker thread; the interface remains responsive to remote control keys while
# they run.
#
# Why: In Enigma2, drawing, keys, timers (eTimer), and the web interface all run on the main thread. The above plugins
# download the IPTV list, iterate through it, and write bouquets in their own steps (eTimer timers of 10-50 ms linked to each
# other), so with a large list, the interface becomes unresponsive for tens of seconds or minutes (388460 report: main
# thread at 97%, JediMakerXtream process_category and refreshBouquets). Code touching screens, eTimer or eDVBDB from another
# thread can crash the interface, so nothing is moved blindly: only known steps of verified versions.
#
# How:
#   - RECIPES: for each screen of a plugin, the module, class, heavy steps (download, traversal, file writing) and
#     fingerprint of the files in which their code runs (sha256, first 16 digits), one per verified version.
#     Different fingerprint (different version, changed file, only .pyc): plugin remains exactly as is, with a row in the
#     log giving the fingerprint (so it can be added after verification).
#   - linking is done when the plugin imports its screen module itself (a finder in sys.meta_path, put by
#     PluginComponent.readPluginList through instaleaza()); nothing is imported before. Recipe steps are replaced in the
#     class with an entry: called on the main thread (from the plugin clock), starts the original step on a work thread,
#     with a replacement "self" (_EcranFir), and returns on the spot.
#   - Only the recipe step body (and its called module functions) runs on the worker thread. Everything else via "self"
#     goes to the main thread: self["label"].setText/setValue/setRange (non-blocking, in order), self.session.*
#     and any other screen method (blocking: the worker thread receives the result or exception), self.nextjob/nextJob
#     (held until the end of the step, then called in order on the main thread: the next step timer cannot
#     start in the middle of the current one, as in the plugin). Module functions accessing eDVBDB
#     (refreshBouquets) are replaced: called from the worker thread, they run on the main thread and block.
#   - Returning to the main thread: an eTimer (PAS_POMPA_MS) created on the main thread while a step runs, which clears the
#     queue and detects when the step finishes. No eTimer is created on the worker thread.
#   - One step at a time per plugin: an input arriving while a step is running (another timer, or another screen of the same plugin
#     opened after an EXIT while the closed one's step was still working) waits for its completion, as in the plugin, where steps
#     could not overlap.
#   - A plugin exception is re-raised on the main thread, from our timer, with its stack (as in the plugin), so
#     Components/HdsPluginExtern.trateaza sees it as before. Screen closed (EXIT) during a step: what the step requests
#     from the screen after closing stops (_Oprit), without report; a bouquet started finishes writing.
#   - "Fallback" is decided before the step, never halfway through: a failure of our layer at the start of a step
#     runs the original step on the main thread and disables protection until the interface restarts.
#   - The worker thread has the same priority as the main thread (NICE_FIR = 0, no renice): on the test receiver (11.11.2026)
#     nice 10 changed nothing measurable (longest stall 0.75 s vs 0.83 s), so priority is no longer touched.
#     The GIL is shared at 5 ms, so the main thread waits a little while the step does heavy Python, but does not
#     stall.
#   - log: one line at linking, one line at the first step of each screen, and one line at its closing (steps,
#     worker thread time, longest step).
#
# What is not moved: eDVBDB.reloadServicelist/reloadBouquets (refreshBouquets at the end) remain on the main thread,
# regardless of the image; the watchdog net remains for them (Components/HdsPaznic.py, point 9). Steps that perform eTimer
# themselves (JediMakerXtream_Update.checkactive, BMX start/_scheduleSeriesChunk) remain on the main thread.
#
# Second part (LIMITS, 0.7.8): plugins that spawn many processor threads themselves (channel logos in Bouquet Maker
# Xtream) receive a cap, a lower priority, and start after the entire queue is processed; see the "plugin
# processor threads" section at the end of the file. Nothing is moved between threads there.
# The file does not import anything from enigma2 on load: PC tests use it directly.

import hashlib
import os
import sys
import threading
import time
from collections import deque

PAS_POMPA_MS = 20               # How often the main thread checks the queue while a step is running
NICE_FIR = 0                    # Worker thread priority (0 = same as main thread; see file header)
ASTEPTARE_PAS_S = 0.5           # The worker thread waits for the main thread response in chunks of this size (checks for
# closure). While a step runs, the GIL is yielded at 1 ms instead of 5 ms (sys.setswitchinterval, reset after the step).
# Why: code on the main thread making many short system calls (HdsAfisajCompat._procese reads /proc, channel index
# reads files) regains the GIL after each call only after this interval, while the worker thread holds the processor.
SCHIMB_GIL_S = 0.001

# Names not allowed to appear in the code of a moved step (used only by the main thread)
INTERZISE = frozenset(("eTimer", "eDVBDB", "eConsoleAppContainer", "quitMainloop", "eActionMap", "ePicLoad"))
# Screen component methods called without waiting (return nothing used)
FARA_ASTEPTARE = frozenset(("setText", "setValue", "setRange", "show", "hide", "setPixmapNum", "setBoolean"))
# Screen methods that queue the next step: held until the end of the step
LA_SFARSIT = frozenset(("nextjob", "nextJob"))


def _jurnal(text):
	print("[HdsFirPluginuri] %s" % text)


class Reteta(object):
	"""A plugin screen: steps moved to the worker thread and verified versions."""

	def __init__(self, plugin, modul, clasa, pasi, fisiere, amprente, principal=(), ajutatoare=(), callbacks=(), generatie=None, temporar=None, importuri_principale=(), reunite=(), metode_principale=(), prinde=None):
		self.plugin = plugin            # Plugin folder name (for log)
		self.modul = modul              # Screen module, full name
		self.clasa = clasa
		self.pasi = frozenset(pasi)
		# Methods called by both steps and methods remaining on the main thread: from a step they run in-place, on the worker thread;
		# from the main thread they remain exactly as in the plugin (the class does not change for them)
		self.ajutatoare = frozenset(ajutatoare)
		self.fisiere = tuple(fisiere)   # Files in the plugin folder that enter the fingerprint, in this order
		self.amprente = dict(amprente)  # Fingerprint -> verified version
		self.principal = tuple(principal)   # (submodule, function): functions that remain on the main thread
		self.callbacks = frozenset(callbacks)
		self.generatie = generatie
		self.temporar = temporar
		self.importuri_principale = frozenset(importuri_principale)
		self.reunite = frozenset(reunite)
		# (submodule, class, (methods,)): methods of a plugin class (e.g., its link to enigma2) which, when called
		# from the worker thread, run on the main thread and block, like functions in `principal`
		self.metode_principale = tuple(metode_principale)
		# The step the plugin calls in a try/except (an exception only logged): text with %s for the exception; on
		# the worker thread the exception is caught and logged the same way, so it does not exit our timer
		self.prinde = prinde

	@property
	def pachet(self):
		return self.modul.rsplit(".", 1)[0]


_JMX_FISIERE = ("globalfunctions.py", "downloads.py", "buildxml.py")
_JMX_PRINCIPAL = (("globalfunctions", "refreshBouquets"),)

RETETE = (
	# Both 3.6 builds have identical download steps (package LF, checkout CRLF).
	Reteta('Levi45FreeServer', 'Plugins.Extensions.Levi45FreeServer.plugin', 'Levi45FreeServerScreen',
		pasi=('start_download',), ajutatoare=('scrape_next_url',), fisiere=('plugin.py',),
		amprente={'b7e4a239ad80a790': '3.6', 'b83c05c2055d22c8': '3.6'}),
	# Metadata enumeration and command waiting remain together on the worker.
	# Native row construction returns to the UI, like list publishing.
	Reteta("Uninstaller", "Plugins.Extensions.Uninstaller.plugin", "Uninstaller",
		pasi=("UploadList",), ajutatoare=("delay",), fisiere=("plugin.py",),
		amprente={"806f3760de3b01fd": "76a74915e", "74ee3c9a9e6cba84": "76a74915e",
			"472082be2bd7ab2f": "2e9e7461c", "cdee930dce91f287": "2e9e7461c",
			"b2db9eff27b2a2b0": "fe3ca6f89", "c7ed813cd170b9f5": "fe3ca6f89"},
		principal=(("plugin", "pakage_entry"),)),
	Reteta("XStreamity", "Plugins.Extensions.XStreamity.liveplayer", "XStreamity_StreamPlayer",
		pasi=("resizeImage",), fisiere=("liveplayer.py",),
		amprente={"49b13aa96888e8d6": "8353ba3c1507"}, generatie="_picon_req_id", temporar="original"),
	Reteta("XStreamity", "Plugins.Extensions.XStreamity.server", "XStreamity_AddServer",
		pasi=("save",), ajutatoare=("checkline",), fisiere=("server.py",),
		amprente={"956612703bf1c315": "8353ba3c1507"}),
	# Temporary file deletion requires no widgets and returns no used value.
	Reteta("XStreamity", "Plugins.Extensions.XStreamity.vod", "XStreamity_Vod_Categories",
		pasi=("_safe_unlink",), fisiere=("vod.py",),
		amprente={"1c1abcfc41998dfb": "8353ba3c1507"}),
	# Only verified closures of source selection; session and windows remain on the UI.
	Reteta("CiefpOscamEditor", "Plugins.Extensions.CiefpOscamEditor.plugin", "CiefpOscamEditorMain",
		pasi=("addFreeReader",), callbacks=("onSourceSelected",), fisiere=("plugin.py",),
		amprente={"6a9f1b61f48d0d8e": "5bfcfca48733"}),
	Reteta("CiefpOscamEditor", "Plugins.Extensions.CiefpOscamEditor.plugin", "CiefpOscamServerPreview",
		pasi=("addFreeReader",), callbacks=("onSourceSelected",), fisiere=("plugin.py",),
		amprente={"6a9f1b61f48d0d8e": "5bfcfca48733"}),
	# Verified public contract: HTTP reads and Python data; widgets pass through proxy.
	Reteta("CiefpIPTVBouquets", "Plugins.Extensions.CiefpIPTVBouquets.plugin", "CiefpIPTV",
		pasi=("load_bouquets",), fisiere=("plugin.py",),
		amprente={"4b3cf4440bf66db8": "498b861d09c9"}),
	# CiefpSettingsStreamrelay 1.4 (d09a9fc24, package from external feed, CFP0212A): conversion reads the entire
	# lamedb once for each channel in bouquets (30.6 s on main thread, 97300f2e, sf8008 0.8.0). Conversion and
	# bouquet writing on the worker; labels and restart prompt (session) remain on the main thread.
	Reteta("CiefpSettingsStreamrelay", "Plugins.Extensions.CiefpSettingsStreamrelay.plugin", "StreamRelayConverter",
		pasi=("start_conversion",), ajutatoare=("convert_and_save", "get_channel_name_from_reference", "process_service_line"),
		fisiere=("plugin.py",), amprente={"10aedff770e4fe47": "1.4-d09a9fc24"}),
	# Ciefp TV guides made on the same model (CFP0212A): on opening, it downloads XMLTV and traverses it searching for
	# the channel of each program through the entire channel list (b5ef9e2a, CiefpTvProgramSK: 23.2 s on main thread, vuduo4kse
	# 0.8.0). Download and traversal on the worker; lists (setList) and updateEPGAndPicon (logo, ePicLoad) remain on
	# the main thread, called through the replacement screen.
	Reteta("CiefpTvProgramSK", "Plugins.Extensions.CiefpTvProgramSK.plugin", "CiefpTvProgramSK",
		pasi=("downloadAndParseData",), ajutatoare=("parseXMLData",), fisiere=("plugin.py",),
		amprente={"61546c3b09e4fd70": "1.3-e638a1ffd"}),
	Reteta("CiefpTvProgramA1HR", "Plugins.Extensions.CiefpTvProgramA1HR.plugin", "CiefpTvProgramA1HR",
		pasi=("downloadAndParseData",), ajutatoare=("parseXMLData",), fisiere=("plugin.py",),
		amprente={"99eb1208c5ae99d0": "1.3-de2fc22be"}),
	Reteta("CiefpTvProgramSBB", "Plugins.Extensions.CiefpTvProgramSBB.plugin", "CiefpTvProgramSBB",
		pasi=("downloadAndParseData",), ajutatoare=("parseXMLData",), fisiere=("plugin.py",),
		amprente={"c028ef8996125ae1": "1.1-abad455ed"}),
	Reteta("CiefpTvTodayDE", "Plugins.Extensions.CiefpTvTodayDE.plugin", "CiefpTvTodayDE",
		pasi=("downloadAndParseData",), ajutatoare=("parseXMLData",), fisiere=("plugin.py",),
		amprente={"4e55e82d39637841": "1.2-636d0e34e"}),
	Reteta("CiefpEPGshare", "Plugins.Extensions.CiefpEPGshare.plugin", "CiefpEPGshare",
		pasi=("downloadAndParseData",), ajutatoare=("parseXMLData",), fisiere=("plugin.py",),
		amprente={"a0bfbb2096f56cd9": "1.1-e5a1cf97c"}),
	# Live list update: download and generator materialization do not use native. loadLive
	# and other steps remain on the UI; nextJob calls them after download completion.
	Reteta("BouquetMakerXtream", "Plugins.Extensions.BouquetMakerXtream.update2", "BmxUpdate",
		pasi=("downloadXtreamLive",), fisiere=("update2.py", "globalfunctions.py"),
		amprente={"1ef87fb682e2fa5c": "1.82-cad9baaaf"}),
	# Diagnostic 2.3: data and history on the worker; native service reading remains on the UI.
	Reteta("E2Doctor", "Plugins.Extensions.E2Doctor.plugin", "E2DoctorDashboard",
		pasi=("scan",), fisiere=("plugin.py",),
		amprente={"3288e177742813ae": "2.3-b2e3c3e", "94fa1e3358b44b70": "2.3-b2e3c3e",
			"62e7663f351c34b7": "2.3-4bd2e8d", "e799bc072e668308": "2.3-4bd2e8d"},
		principal=(("plugin", "check_live_tuner"),)),
	# JediMakerXtream 6.32, 6.34 and 6.37; exact package bytes, including CRLF.
	# buildbouquet.py identical in both (except for pause, 5 / 10 ms)
	Reteta("JediMakerXtream", "Plugins.Extensions.JediMakerXtream.buildbouquet", "JediMakerXtream_BuildBouquets",
		pasi=("downloadrytec", "downloadLive", "downloadVod", "downloadSeries", "downloadgetfile", "deleteBouquets",
			"buildBouquets", "process_category", "buildM3uBouquets", "m3u_process_category"),
		fisiere=("buildbouquet.py",) + _JMX_FISIERE,
		amprente={"9ed584f4a98f7bf6": "6.32", "6dfc44ddd30be3ff": "6.37"},
		principal=_JMX_PRINCIPAL),
	# Bouquet update (from menu and automatic, at chosen time: plugin.py opens it itself)
	Reteta("JediMakerXtream", "Plugins.Extensions.JediMakerXtream.update", "JediMakerXtream_Update",
		pasi=("downloadrytec", "downloadLive", "downloadVod", "downloadSeries", "getM3uCategories", "downloadgetfile",
			"deleteBouquets", "buildBouquets", "process_category", "buildM3uBouquets", "m3u_process_category",
			"updateBouquetJsonFile"),
		fisiere=("update.py",) + _JMX_FISIERE,
		amprente={"29964ab32d8c04c7": "6.32", "5be22af592802934": "6.34", "7cc345ee041d946a": "6.37"},
		principal=_JMX_PRINCIPAL),
	# Bouquet Maker Xtream 1.82-20261108 (github.com/kiddac/Bouquet_Maker_Xtream, cad9baaaf): only paths run in the PC test
	# (xtream live and VOD, external M3U list), chosen after the call graph. Series (downloadXtreamSeries, loadSeries,
	# processSeriesChunk ... createSeriesBouquets), local list (parseLocal), finished, exit, start, nextJob, _scheduleSeriesChunk
	# and updateJson remain on the main thread, as in the plugin. Helpers (M3U parsing, XMLTV, grouped bouquets.tv,
	# clearCaches: three os.system "echo N > /proc/sys/vm/drop_cachesâ") run on the thread only when called by a moved
	# step; called from finished() or from series they remain on the main thread, so the series path remains unchanged.
	# 1.82 fingerprints:
	# 071d2b4026598f50 = files with LF line endings, as the author's installer.sh puts them on the receiver and any
	# package (archive from cad9baaaf); f96938ba9a3a231e = same files with CRLF, from a git copy on Windows (PC
	# test). Until 15.11.2026 it was only the CRLF one, so on the receiver 1.82 remained untouched.
	Reteta("BouquetMakerXtream", "Plugins.Extensions.BouquetMakerXtream.buildbouquets", "BmxBuildBouquets",
		pasi=("downloadXtreamLive", "downloadXtreamVod", "downloadExternal", "loadLive", "loadVod"),
		ajutatoare=("parseFullM3u8Data", "buildXmltvSource", "buildXmltvChannels", "buildBouquetTvGroupedFile",
			"clearCaches"),
		fisiere=("buildbouquets.py", "globalfunctions.py", "parsem3u.py", "seriesparsem3u.py", "bouquetorder.py"),
		amprente={"071d2b4026598f50": "1.82", "f96938ba9a3a231e": "1.82"},
		principal=(("globalfunctions", "refreshBouquets"),)),
	Reteta("Levi45Addons", "Plugins.Extensions.Levi45Addons.plugin", "AddonsGroups",
		pasi=("check_vers",), fisiere=("plugin.py", "Utils.py"),
		amprente={"d1411f1a6031d80d": "10.3", "121a98d904db0faf": "10.3"}),
	Reteta('FootOnSat', 'Plugins.Extensions.FootOnSat.ui.interface', 'FootOnsatNotifScreen',
		pasi=('checkforNotif',), ajutatoare=('deloldRecords',), fisiere=('interface.py',),
		amprente={'251763544e69fe02': 'public-4fc66d5f'}, principal=(('interface', 'getPage'),),
		importuri_principale=('Screens.Standby',), reunite=('checkforNotif',)),
	# THAMER 7 Channels 2.0.0 (github.com/thamerrahem7-cyber/THAMER7, package enigma2-plugin-extensions-thamer7channels,
	# THM0512A): Monitor.tick (eTimer at 60 s) calls background_job 10 minutes after startup, then every hour. There,
	# engine.auto_repair -> remap.build_plan compares the name of each bouquet entry without a service in lamedb with
	# all services at the same position (difflib, pure Python): with the NOVALER 31 SAT list from Novaler Store (355
	# such entries) ~40 minutes on the main thread on Hi3798MV200, same on any image with the same Python; the guardian
	# stopped the interface at 600 s (receiver f638dfdb, 05.12.2026, three times). The entire step goes to the worker
	# thread: reading lists, plan, writing bouquets and copies. Plugin link to enigma2 (E2Hooks: reloading lists via
	# eDVBDB, timers, screen messages, service names, sending via twisted) and fetch_community (twisted) remain on
	# the main thread; services_job (a monitor method) passes through self's replacement object, so it also stays
	# on the main thread, as in the plugin. Step exception is logged as in tick, it does not exit our timer.
	Reteta("THAMER7CM", "Plugins.Extensions.THAMER7CM.monitor", "Monitor",
		pasi=("background_job",),
		fisiere=("monitor.py", "e2.py", "core/__init__.py", "core/arabic.py", "core/backup.py", "core/bouquets.py",
			"core/classifier.py", "core/community.py", "core/engine.py", "core/extras.py", "core/health.py", "core/i18n.py",
			"core/lamedb.py", "core/matches.py", "core/nlcmd.py", "core/paths.py", "core/profiles.py", "core/qr.py",
			"core/remap.py", "core/signal.py", "core/smart.py", "core/sorter.py", "core/store.py", "core/sync.py",
			"core/updater.py", "core/vault.py"),
		amprente={"5a2c632085db18da": "2.0.0"},
		principal=(("e2", "fetch_community"),),
		metode_principale=(("e2", "E2Hooks", ("reload", "fix_timers", "notify", "service_name", "report")),),
		prinde="[THAMER7] background job failed: %s"),
)


class LimitaFire(object):
	"""Screen of a plugin that does processor work on many of its own threads (section at the end of the file)."""

	def __init__(self, plugin, modul, clasa, porneste, lucru, procesor):
		self.plugin = plugin            # Plugin folder name (log)
		self.modul = modul              # Screen module, full name
		self.clasa = clasa
		self.porneste = porneste        # Method on the main thread that puts all work into the thread queue
		self.lucru = lucru              # method of a task, on a plugin thread: starts after `porneste` has finished
		self.procesor = procesor        # Processor part of a job: cap and low priority


LIMITE = (
	# Bouquet Maker Xtream, channel logos (Picons): buildPicons puts a fetch_url per logo into ThreadPoolExecutor;
	# fetch_url downloads and calls makePicon (PIL: open, convert, thumbnail, PNG). Same form in all versions seen
	# (1.79, 1.81, old source); binding is done by form, not by fingerprint.
	LimitaFire("BouquetMakerXtream", "Plugins.Extensions.BouquetMakerXtream.downloadpicons", "BmxDownloadPicons",
		porneste="buildPicons", lucru="fetch_url", procesor="makePicon"),
)

# Only functions without arguments, result, or graphical API, verified separately from screen
# recipes. Code fingerprint ignores line number and path, not operations, constants, or Python version.
FUNCTII_IO = {
	'Plugins.Extensions.CacheFlush.ui': {'dropCache': frozenset((
		'a81b6e8e07a098a904ede6462c51cbe4e2b5726e828aa4f533c4f39e7c8a43b5',
		'4b0ab6d251ec703609f3833c978e8ef0d084d60b175c18972ebde4ef3c3ce4bf',
	))},
	"Plugins.Extensions.XStreamity.utils": {"clearCaches": frozenset((
		"2a4b8934052314b164577e492cf995d8fd3770278642106ab36a8576e435bfc6",
		"fa28ae631252acbe2620fa9628e55443415fa81e3715f87430061b906c772290",
	))},
}
_functiiIoVazute = {}
FUNCTII_DATE = {'Plugins.Extensions.vavoo.vUtils': {'thread_cpu': frozenset((
	'baad9ff96e865c3785eea59fb1d3940e2e4dacb117a1be6b444ba76f2d9518fa',
	'6c2ff05b6c6b6c9fa1137aa7c0a1924eb416db68c88ac4a13fc19547ebd88040',
))}}
DOWNLOAD_MODULE = ('Plugins.Extensions.XStreamity.menu', 'Plugins.Extensions.XStreamity.playlists',
	'Plugins.Extensions.BouquetMakerXtream.playlists')
ICON_MODULE = ('Plugins.Extensions.IPTVPlayer.components.iconmenager',)


def _amprentaFunctieIO(functie):
	from types import FunctionType
	if not isinstance(functie, FunctionType):
		return None
	c = functie.__code__
	if any(type(x) not in (str, bytes, int, float, bool, type(None)) for x in c.co_consts):
		return None
	date = (sys.version_info[:2], c.co_code, c.co_names, c.co_consts, c.co_varnames,
		c.co_argcount, c.co_kwonlyargcount, c.co_posonlyargcount, c.co_flags, c.co_freevars,
		c.co_cellvars, c.co_exceptiontable)
	return hashlib.sha256(repr(date).encode("utf-8")).hexdigest()


def _functieIO(functie):
	"""Maintenance operation: one worker and at most one additional request."""
	lacat = threading.Lock()
	executie = threading.Lock()
	gata = threading.Event()
	gata.set()
	stare = {"pornit": False, "reia": False}
	def ruleaza():
		while True:
			try:
				with executie:
					functie()
			except Exception as eroare:
				_jurnal("intretinerea %s: %s" % (functie.__name__, type(eroare).__name__))
			with lacat:
				if stare["reia"]:
					stare["reia"] = False
				else:
					stare["pornit"] = False
					gata.set()
					return
	def cere(*args, **kwargs):
		if args or kwargs:
			return functie(*args, **kwargs)
		if not _pePrincipal():
			with executie:
				return functie()
		with lacat:
			if stare["pornit"]:
				stare["reia"] = True
				return None
			stare["pornit"] = True
			gata.clear()
		try:
			import _thread
			_thread.start_new_thread(ruleaza, ())
		except Exception as eroare:
			with lacat:
				stare["pornit"] = stare["reia"] = False
				gata.set()
			_jurnal("intretinerea %s asteapta o cerere noua: %s" % (functie.__name__, type(eroare).__name__))
		return None
	cere.__name__, cere.__doc__, cere.__module__ = functie.__name__, functie.__doc__, functie.__module__
	cere.__qualname__ = functie.__qualname__
	cere._hds_ioOriginal = functie
	cere._hds_ioGata = gata
	return cere


def _legaFunctiiIO(nume, modul):
	for nume_functie, acceptate in FUNCTII_IO.get(nume, {}).items():
		functie = getattr(modul, nume_functie, None)
		if getattr(functie, "_hds_ioOriginal", None) is not None:
			continue
		amprenta = _amprentaFunctieIO(functie)
		if amprenta in acceptate:
			setattr(modul, nume_functie, _functieIO(functie))
			_jurnal("%s.%s: intretinerea merge pe lucrator" % (nume, nume_functie))
		elif _functiiIoVazute.get((nume, nume_functie), False) != amprenta:
			_functiiIoVazute[(nume, nume_functie)] = amprenta
			_jurnal("%s.%s: amprenta %s neverificata; functia ramane neschimbata" % (nume, nume_functie, amprenta or "lipsa"))


def _legaFunctiiDate(nume, modul):
	for nume_functie, acceptate in FUNCTII_DATE.get(nume, {}).items():
		functie = getattr(modul, nume_functie, None)
		if getattr(functie, '_hds_dateOriginal', None) is not None:
			continue
		semn = _amprentaFunctieIO(functie)
		if (semn not in acceptate or getattr(modul, 'listdir', None) is not os.listdir
				or getattr(modul, 'join', None) is not os.path.join):
			_jurnal('%s.%s: contract de date neverificat %s' % (nume, nume_functie, semn or 'lipsa'))
			continue
		from Components import HdsProcFundal
		def date(task_dir=functie.__defaults__[0], original=functie):
			if not _pePrincipal():
				return original(task_dir)
			citit = HdsProcFundal.citestePeriodic(original, task_dir)
			return dict(citit) if isinstance(citit, dict) else {}
		date._hds_dateOriginal = functie
		date.__name__, date.__doc__ = functie.__name__, functie.__doc__
		setattr(modul, nume_functie, date)
		date()
		_jurnal('%s.%s: fotografia de date se citeste pe lucrator' % (nume, nume_functie))

_activ = [True]                 # False after a failure of our layer: until interface restart, nothing moved plugin
# -> _Worker that started the last step: a single live thread per plugin (its screens share module variables
# and bouquets.tv; a screen closed with EXIT in the middle of a step finishes its step while another opens)
_firePlugin = {}
_temporareDeSters = deque()
_firStergere = None
_ceasStergere = None
_legaturaStergere = None


def _pasStergereTemporare():
	global _firStergere
	if not _temporareDeSters:
		return
	if _firStergere is None or not _firStergere.is_alive():
		def sterge():
			while _temporareDeSters:
				try:
					os.remove(_temporareDeSters.popleft())
				except OSError:
					pass
		try:
			from Tools.HdsFirScurt import FirScurt
			_firStergere = FirScurt(sterge, nume='HdsTemporarePlugin')
		except Exception:
			_ceasStergere.start(1000, True)
			return
	_ceasStergere.start(50, True)


def _cereStergereTemporare(cai):
	global _ceasStergere, _legaturaStergere
	_temporareDeSters.extend(c for c in cai if isinstance(c, (str, bytes)))
	if not _temporareDeSters:
		return
	if _ceasStergere is None:
		_ceasStergere, _legaturaStergere = _faCeas(_pasStergereTemporare)
	_pasStergereTemporare()


def _temporarulPasului(reteta, a, k):
	return (a[0] if a else k.get(reteta.temporar)) if getattr(reteta, 'temporar', None) else None


_gil = {"pasi": 0, "vechi": None}     # Steps currently running (all plugins) and previous GIL interval


def _incepePas():
	"""On the main thread, at step start: the first step lowers the GIL yielding interval."""
	if _gil["pasi"] == 0 and SCHIMB_GIL_S:
		try:
			vechi = sys.getswitchinterval()
			if SCHIMB_GIL_S < vechi:
				sys.setswitchinterval(SCHIMB_GIL_S)
				_gil["vechi"] = vechi
		except Exception:
			_gil["vechi"] = None
	_gil["pasi"] += 1


def _terminaPas():
	"""On the main thread, after a step: the last one resets the interval."""
	_gil["pasi"] = max(0, _gil["pasi"] - 1)
	if _gil["pasi"] == 0 and _gil["vechi"] is not None:
		try:
			sys.setswitchinterval(_gil["vechi"])
		except Exception:
			pass
		_gil["vechi"] = None
_legate = {}                    # (module, class) -> version, or None (unverified / rejected)
_local = threading.local()      # .work: _Worker of the step running on this thread


class _Oprit(BaseException):
	"""Screen closed while step was running: what the step still requests from the screen stops here."""


def _lucruCurent():
	return getattr(_local, "lucru", None)


def _pePrincipal():
	return threading.get_ident() == threading.main_thread().ident


def _cuImporturiPrincipale(original, lucrator):
	"""Native imports declared by the recipe are resolved on the interface."""
	import types
	importuri = lucrator.reteta.importuri_principale
	if not importuri:
		return original
	builtins = dict(original.__builtins__)
	importa = builtins['__import__']
	def importaAles(nume, globals=None, locals=None, fromlist=(), level=0):
		if nume not in importuri or level:
			return importa(nume, globals, locals, fromlist, level)
		def peInterfata():
			modul = importa(nume, globals, locals, fromlist, level)
			if nume == 'Screens.Standby' and tuple(fromlist) == ('inStandby',):
				obiect = modul.inStandby
				if obiect is None:
					return types.SimpleNamespace(inStandby=None)
				def trezeste():
					if modul.inStandby is obiect and obiect.isActive():
						return obiect.Power()
				proxy = types.SimpleNamespace(
					isActive=lambda: lucrator.trimite(obiect.isActive, (), {}, True),
					Power=lambda: lucrator.trimite(trezeste, (), {}, True))
				return types.SimpleNamespace(inStandby=proxy)
			return modul
		return lucrator.trimite(peInterfata, (), {}, True)
	builtins['__import__'] = importaAles
	globale = dict(original.__globals__, __builtins__=builtins)
	f = types.FunctionType(original.__code__, globale, original.__name__, original.__defaults__, original.__closure__)
	f.__kwdefaults__ = original.__kwdefaults__
	return f


# ---------------------------------------------------------------- fingerprint and code verification

def amprenta(dosar, fisiere):
	"""First 16 sha256 digits over (name, content) of files, in order; None if one is missing."""
	h = hashlib.sha256()
	for nume in fisiere:
		try:
			with open(os.path.join(dosar, nume), "rb") as f:
				continut = f.read()
		except (IOError, OSError):
			return None
		h.update(nume.encode("utf-8") + b"\0" + continut + b"\0")
	return h.hexdigest()[:16]


def _numeCod(cod, adancime=8):
	"""Global names and attributes used by code, with its inner functions."""
	nume = set(cod.co_names)
	if adancime > 0:
		for c in cod.co_consts:
			if hasattr(c, "co_names"):
				nume |= _numeCod(c, adancime - 1)
	return nume


def verificaPasi(clasa, pasi):
	"""List of issues (empty = good): each step is a class function and uses nothing from FORBIDDEN."""
	probleme = []
	for nume in sorted(pasi):
		f = clasa.__dict__.get(nume)
		f = getattr(f, "_hds_fir", f)
		cod = getattr(f, "__code__", None)
		if cod is None:
			probleme.append("%s lipseste" % nume)
			continue
		rele = _numeCod(cod) & INTERZISE
		if rele:
			probleme.append("%s foloseste %s" % (nume, ",".join(sorted(rele))))
	return probleme


# ---------------------------------------------------------------- linking

_LIPSA = object()


def _prinsa(orig, text):
	"""The step the plugin calls in a try/except that only logs: on the worker thread we catch it the same way."""
	def prinsa(self, *a, **k):
		try:
			return orig(self, *a, **k)
		except Exception as e:      # _Oprit (screen closed) is BaseException: passes through, as before
			print(text % e)
	prinsa.__name__ = getattr(orig, "__name__", "pas")
	prinsa.__doc__ = getattr(orig, "__doc__", None)
	return prinsa


# Contract verified on package bytes 1.0.64.3. No extension source is
# distributed here: installed functions are executed only in memory.
_ET_MODUL = 'Plugins.Extensions.EnigmaTranslate.core'
_ET_SHA = '0934ac0c010c705e3a9fe516612f05f8df9c0145ac8ba0ac6074b3fd112ecec8'
_ET_TTX_SHA = 'd950c7cef6a00d53b6d7b248e5b25663117659f977bd495007587e3b656802e0'
_ET_HELPERI = ('check_native_subtitles', 'detect_teletext_info')


def _etPrimitiv(x):
	if type(x) in (str, bytes, int, float, bool, type(None)):
		return x
	if type(x) in (tuple, list, set):
		return type(x)(_etPrimitiv(v) for v in x)
	raise TypeError('fotografie de subtitrari neasteptata')


def _etSemnCod(c):
	from types import CodeType
	return (c.co_code, c.co_names, c.co_varnames, c.co_freevars, c.co_cellvars,
		c.co_argcount, c.co_posonlyargcount, c.co_kwonlyargcount, c.co_flags,
		c.co_exceptiontable, tuple(_etSemnCod(v) if isinstance(v, CodeType) else v for v in c.co_consts))


def _etToken(om):
	sesiune = om.session
	nav = getattr(sesiune, 'nav', None)
	ref = nav.getCurrentlyPlayingServiceReference() if nav else None
	return (id(sesiune), id(nav), ref.toString() if ref else '',
		getattr(om, '_session_generation', 0), om.current_service_ref)


def _etFotografie(om, nume, originale):
	"""Only on UI. No native object leaves the local track register."""
	from types import SimpleNamespace as Date, FunctionType, MethodType
	assert _pePrincipal()
	registru = {}
	def pista(t):
		if type(t) in (list, tuple):
			d = _etPrimitiv(t)
		else:
			d = Date()
			if nume == 'detect_teletext_info':
				def camp(a, metoda):
					v = None
					if hasattr(t, a):
						v = _etPrimitiv(getattr(t, a))
						setattr(d, a, v)
					if not v and hasattr(t, metoda):
						v = _etPrimitiv(getattr(t, metoda)())
						setattr(d, metoda, lambda v=v: v)
					return v
				if camp('type', 'getType') == 1:
					for a, metoda in (('pid', 'getPid'), ('page', 'getPage'), ('language', 'getLanguage')):
						camp(a, metoda)
				registru[id(d)] = t
				return d
			# Attribute presence is preserved, including None/0 value.
			atribute = ('type', 'pid', 'page', 'language') if nume == 'detect_teletext_info' else ()
			metode = ('getType', 'getPid', 'getPage', 'getLanguage') if nume == 'detect_teletext_info' else ()
			if nume == 'check_native_subtitles':
				if hasattr(t, 'getLanguage'):
					metode = ('getLanguage',)
				elif hasattr(t, 'language'):
					atribute = ('language',)
				elif hasattr(t, 'getDescription'):
					metode = ('getDescription',)
			for a in atribute:
				if hasattr(t, a):
					setattr(d, a, _etPrimitiv(getattr(t, a)))
			for a in metode:
				if hasattr(t, a):
					try:
						v = _etPrimitiv(getattr(t, a)())
						setattr(d, a, lambda v=v: v)
					except Exception:
						def esec():
							raise RuntimeError('limbajul pistei nu este disponibil')
						setattr(d, a, esec)
		registru[id(d)] = t
		return d
	def lista(handler):
		try:
			return [pista(t) for t in (handler.getSubtitleList() or [])] if handler and hasattr(handler, 'getSubtitleList') else []
		except Exception:
			return []
	sesiune = om.session
	f = Date(session=None)
	for a in ('current_service_ref', 'current_service_name', 'is_encrypted', 'ignored_epg_event', '_empty_native_services'):
		if hasattr(om, a):
			setattr(f, a, _etPrimitiv(getattr(om, a)))
	scaneaza = bool(sesiune)
	if nume == 'check_native_subtitles':
		valori = {}
		event = None
		if scaneaza:
			valori['ignore_native_subs'] = _etPrimitiv(om.get_effective_setting('ignore_native_subs'))
			scaneaza = not valori['ignore_native_subs'] and om.current_service_ref not in (getattr(f, '_empty_native_services', None) or ())
			if scaneaza:
				event = _etPrimitiv(om.get_current_epg_event_id())
				scaneaza = not (getattr(f, 'ignored_epg_event', None) and f.ignored_epg_event == event)
			if scaneaza:
				valori['dst_lang'] = _etPrimitiv(om.get_effective_setting('dst_lang'))
		f.get_effective_setting = lambda a: valori[a]
		f.get_current_epg_event_id = lambda: event
	tracks = []
	if scaneaza:
		try:
			service = sesiune.nav.getCurrentService() if getattr(sesiune, 'nav', None) else None
		except Exception:
			if nume != 'detect_teletext_info':
				raise
			service = None
		handler = None
		if service and hasattr(service, 'subtitle'):
			try:
				handler = service.subtitle()
			except Exception:
				pass
		if nume == 'check_native_subtitles' and not handler and service and hasattr(service, 'subtitles'):
			try:
				handler = service.subtitles()
			except Exception:
				pass
		tracks = lista(handler)
		if nume == 'check_native_subtitles' and not tracks:
			bar = getattr(sesiune, 'infobar', None)
			if not bar:
				bar = next((d for d in getattr(sesiune, 'dialog_stack', ()) if hasattr(d, 'enableSubtitle')), None)
			if bar and hasattr(bar, 'getCurrentServiceSubtitle'):
				try:
					tracks = lista(bar.getCurrentServiceSubtitle())
				except Exception:
					pass
	h = Date(getSubtitleList=lambda: tracks)
	serviciu = Date(subtitle=lambda: h)
	f.session = Date(nav=Date(getCurrentService=lambda: serviciu), infobar=None) if sesiune else None
	cereri = []
	f.gui_q = Date(put=lambda x: cereri.append(x))
	if nume == 'detect_teletext_info':
		s = originale['select_best_subtitle_track']
		selecteaza = FunctionType(s.__code__, {'__builtins__': s.__builtins__}, s.__name__, s.__defaults__)
		f.select_best_subtitle_track = MethodType(selecteaza, f)
	orig = originale[nume]
	cfg = orig.__globals__['settings'].config.plugins.enigmatranslate
	config = Date(stream_port=Date(value=_etPrimitiv(getattr(cfg.stream_port, 'value', 8001))),
		teletext_page=Date(value=_etPrimitiv(getattr(cfg.teletext_page, 'value', 'auto'))))
	globale = {n: orig.__globals__[n] for n in ('subprocess', 'json', 'threading', 'os', '__name__', '__package__') if n in orig.__globals__}
	globale['settings'] = Date(config=Date(plugins=Date(enigmatranslate=config)))
	# The helper's only relative import is a verified pure parser. We do not
	# import the full extension module on the worker and do not move its globals.
	builtins = dict(orig.__builtins__)
	importa = builtins['__import__']
	parser = originale['_hds_parser']
	def importaParser(n, globals=None, locals=None, fromlist=(), level=0):
		if n == 'teletext' and level == 1 and tuple(fromlist) == ('parse_pmt_teletext_descriptors',):
			return Date(parse_pmt_teletext_descriptors=parser)
		return importa(n, globals, locals, fromlist, level)
	builtins['__import__'] = importaParser
	globale['__builtins__'] = builtins
	fun = FunctionType(orig.__code__, globale, orig.__name__, orig.__defaults__, orig.__closure__)
	return f, fun, cereri, registru


class _EtCerere:
	def __init__(self, nume, a, k):
		self.nume, self.a = nume, _etPrimitiv(a)
		self.k = {n: _etPrimitiv(v) for n, v in k.items()}
		self.gata = threading.Event()
		self.terminat = threading.Event()
		self.rezultat = self.eroare = None
		self.anulata = False
		self.reincearca = 0


class _EtSubtitrari:
	"""A UI generator, a physical worker, and a request from the extension worker."""
	def __init__(self, om, originale, generatoare):
		self.om, self.originale, self.generatoare = om, originale, generatoare
		self.flux = self.cerere = self.fir = None
		self.punte = deque()
		self.lacat = threading.Lock()
		self.inPas = False
		self.token = self.radacina = None
		self.ceas, self.legatura = _faCeas(self.tic)
		self.ceas.start(100, True)

	def anuleaza(self):
		# stop() can be right in the prefix/suffix of the current generator.
		if not self.inPas and self.flux is not None:
			self.flux.close()
			self.flux = None
		if not self.inPas and self.cerere is not None:
			self.cerere.anulata = True
			self.cerere.eroare = RuntimeError('verificare de subtitrari anulata')
			self.cerere.gata.set()
			self.cerere = None
		with self.lacat:
			while self.punte:
				c = self.punte.popleft()
				c.eroare = RuntimeError('verificare de subtitrari anulata')
				c.gata.set()

	def cere(self, nume, a, k):
		if not _pePrincipal():
			c = _EtCerere(nume, a, k)
			c.asteptat = (id(self.om.session), getattr(self.om, '_session_generation', 0), self.om.current_service_ref)
			with self.lacat:
				if self.punte:
					raise RuntimeError('verificarea de subtitrari este ocupata')
				self.punte.append(c)
			c.gata.wait()
			if c.eroare is not None:
				raise c.eroare
			return c.rezultat
		# Installed callers are converted to generators. An unknown external
		# caller keeps its synchronous contract, without new assumptions.
		return self.originale[nume](self.om, *a, **k)

	def intra(self, nume, a, k):
		assert _pePrincipal()
		if self.flux is None and self.cerere is not None:
			if nume == '_on_gui_tick' and _etToken(self.om) == self.token:
				return
			self.anuleaza()
		if self.flux is not None:
			if _etToken(self.om) == self.token and (nume == '_on_gui_tick' or (nume, a, k) == self.radacina):
				return
			self.anuleaza()
		self.radacina = (nume, a, k)
		self.flux = self.generatoare[nume](self.om, *a, **k)
		self.avans()
		self.ceas.start(20, True)

	def avans(self, valoare=None, eroare=None):
		self.inPas = True
		try:
			c = self.flux.throw(eroare) if eroare is not None else self.flux.send(valoare)
			self.cerere = c
			self.token = _etToken(self.om)
		except StopIteration:
			self.flux = self.cerere = None
		except Exception as e:
			self.flux = self.cerere = None
			self.om._handle_callback_error(e, self.radacina[0])
		finally:
			self.inPas = False

	def pregateste(self, c):
		from types import SimpleNamespace
		f, fun, actiuni, registru = _etFotografie(self.om, c.nume, self.originale)
		c.fotografie, c.actiuni, c.registru = f, actiuni, registru
		date = c.date = SimpleNamespace(rezultat=None, eroare=None, terminat=c.terminat)
		a, k = c.a, c.k
		def lucru():
			try:
				date.rezultat = fun(f, *a, **k)
			except BaseException as e:
				date.eroare = e
			finally:
				date.terminat.set()
		return lucru

	def tic(self):
		try:
			if self.cerere is not None and _etToken(self.om) != self.token:
				self.anuleaza()
			if self.fir is not None:
				if not self.fir.terminat.is_set():
					return
				c, self.fir = self.fir, None
				if c is self.cerere and not c.anulata:
					c.rezultat, c.eroare = c.date.rezultat, c.date.eroare
					try:
						if c.eroare is None and c.nume == 'check_native_subtitles':
							if hasattr(c.fotografie, 'channel_has_text_subs'):
								self.om.channel_has_text_subs = c.fotografie.channel_has_text_subs
							for cmd, piste in c.actiuni:
								if cmd != 'enable_native_sub':
									raise ValueError('actiune de subtitrare neasteptata')
								c.rezultat = self.om._do_enable_native_sub(c.registru.get(id(piste), piste))
					except Exception as e:
						c.eroare = e
					if c is not self.cerere or c.anulata:
						return
					if _etToken(self.om) != self.token:
						self.anuleaza()
						return
					self.cerere = None
					if self.flux is not None:
						self.avans(c.rezultat, c.eroare)
					else:
						c.gata.set()
			if self.cerere is None and self.flux is None:
				with self.lacat:
					if self.punte:
						self.cerere = self.punte.popleft()
						self.token = _etToken(self.om)
						c = self.cerere
						if c.asteptat != (id(self.om.session), getattr(self.om, '_session_generation', 0), self.om.current_service_ref):
							c.eroare = RuntimeError('verificare de subtitrari anulata')
							c.gata.set()
							self.cerere = None
			c = self.cerere
			if c is not None and self.fir is None:
				if time.monotonic() < c.reincearca:
					return
				try:
					lucru = self.pregateste(c)
				except Exception as e:
					self.cerere = None
					if self.flux is not None:
						self.avans(eroare=e)
					else:
						c.eroare = e
						c.gata.set()
					return
				try:
					import _thread
					_thread.start_new_thread(lucru, ())
					self.fir = c
				except RuntimeError as e:
					# Native refusal is recoverable; we do not execute I/O on UI.
					if not c.reincearca:
						_jurnal('subtitrarile asteapta un fir disponibil: %s' % type(e).__name__)
					c.reincearca = time.monotonic() + 0.25
				except Exception as e:
					self.cerere = None
					if self.flux is not None:
						self.avans(eroare=e)
					else:
						c.eroare = e
						c.gata.set()
		except Exception as e:
			self.anuleaza()
			self.om._handle_callback_error(e, 'verificare subtitrari')
		finally:
			self.ceas.start(20 if self.cerere is not None or self.fir is not None else 100, True)


def _leagaSubtitrari(modul):
	"""Verify bytes AND functions loaded before any adaptation."""
	import ast
	from types import FunctionType, CodeType
	if not _pePrincipal():
		return False
	clasa = getattr(modul, 'Controller', None)
	if clasa is None or getattr(clasa, '_hds_subtitrari', False):
		return False
	cale = getattr(modul, '__file__', '')
	if not cale.endswith('.py'):
		return False
	with open(cale, 'rb') as f:
		sursa = f.read()
	if hashlib.sha256(sursa).hexdigest() != _ET_SHA:
		_jurnal('subtitrari: versiune neverificata; extensia ramane neschimbata')
		return False
	arbore = ast.parse(sursa, filename=cale)
	nod = next(n for n in arbore.body if isinstance(n, ast.ClassDef) and n.name == 'Controller')
	metode = {n.name: n for n in nod.body if isinstance(n, ast.FunctionDef)}
	nume = _ET_HELPERI + ('select_best_subtitle_track', 'start', '_start_internal', '_on_service_started', '_on_gui_tick', 'stop', '__init__')
	originale = {n: clasa.__dict__[n] for n in nume}
	for n in nume:
		c = next(c for c in compile(ast.Module(body=[metode[n]], type_ignores=[]), cale, 'exec').co_consts if isinstance(c, CodeType))
		if not isinstance(originale[n], FunctionType) or _etSemnCod(c) != _etSemnCod(originale[n].__code__):
			_jurnal('subtitrari: cod incarcat diferit de contract; extensia ramane neschimbata')
			return False
	with open(os.path.join(os.path.dirname(cale), 'teletext.py'), 'rb') as f:
		ttx = f.read()
	if hashlib.sha256(ttx).hexdigest() != _ET_TTX_SHA:
		_jurnal('subtitrari: parser neverificat; extensia ramane neschimbata')
		return False
	parser = next(n for n in ast.parse(ttx).body if isinstance(n, ast.FunctionDef) and n.name == 'parse_pmt_teletext_descriptors')
	pc = next(c for c in compile(ast.Module(body=[parser], type_ignores=[]), cale, 'exec').co_consts if isinstance(c, CodeType))
	import builtins
	originale['_hds_parser'] = FunctionType(pc, {'__builtins__': vars(builtins)}, parser.name)
	# An already created singleton keeps the bound method in eTimer.callback.
	# Changing the class alone does not replace that old callback.
	ctrl = getattr(modul, '_CONTROLLER_INSTANCE', None)
	callbackuri, pozitii = None, []
	if ctrl is not None:
		if type(ctrl) is not clasa:
			return False
		ceas = getattr(ctrl, 'gui_timer', None)
		if ceas is not None:
			callbackuri = getattr(ceas, 'callback', None)
			if type(callbackuri) is not list:
				return False
			pozitii = [i for i, cb in enumerate(callbackuri) if getattr(cb, '__self__', None) is ctrl and getattr(cb, '__func__', None) is originale['_on_gui_tick']]
	class Suspenda(ast.NodeTransformer):
		def visit_Call(self, n):
			n = self.generic_visit(n)
			if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'self':
				a = n.func.attr
				if a in _ET_HELPERI:
					return ast.copy_location(ast.Yield(value=ast.Call(func=ast.Name(id='_hds_et_cerere', ctx=ast.Load()), args=[ast.Constant(a), ast.Tuple(elts=n.args, ctx=ast.Load()), ast.Dict(keys=[ast.Constant(k.arg) for k in n.keywords], values=[k.value for k in n.keywords])], keywords=[])), n)
				if a == '_start_internal':
					return ast.copy_location(ast.YieldFrom(value=ast.Call(func=ast.Name(id='_hds_et_intern', ctx=ast.Load()), args=[n.func.value] + n.args, keywords=n.keywords)), n)
			return n
	g = {}
	globale = dict(modul.__dict__, _hds_et_cerere=_EtCerere, _hds_et_intern=lambda om, *a, **k: g['_start_internal'](om, *a, **k))
	for n in ('start', '_start_internal', '_on_service_started', '_on_gui_tick'):
		m = ast.fix_missing_locations(Suspenda().visit(ast.Module(body=[metode[n]], type_ignores=[])))
		espatiu = {}
		exec(compile(m, cale, 'exec'), globale, espatiu)
		g[n] = espatiu[n]
	def stare(om):
		s = getattr(om, '_hds_et_stare', None)
		if s is None:
			assert _pePrincipal()
			s = om._hds_et_stare = _EtSubtitrari(om, originale, g)
		return s
	from functools import wraps
	def intrare(n):
		@wraps(originale[n])
		def apel(om, *a, **k):
			return stare(om).intra(n, a, k)
		return apel
	def helper(n):
		@wraps(originale[n])
		def apel(om, *a, **k):
			return stare(om).cere(n, a, k)
		return apel
	@wraps(originale['__init__'])
	def initial(om, *a, **k):
		originale['__init__'](om, *a, **k)
		stare(om)
	@wraps(originale['stop'])
	def stop(om, *a, **k):
		s = getattr(om, '_hds_et_stare', None)
		if s is not None:
			s.anuleaza()
		return originale['stop'](om, *a, **k)
	for n in ('start', '_start_internal', '_on_service_started', '_on_gui_tick'):
		setattr(clasa, n, intrare(n))
	for n in _ET_HELPERI:
		setattr(clasa, n, helper(n))
	for i in pozitii:
		callbackuri[i] = ctrl._on_gui_tick
	clasa.__init__, clasa.stop, clasa._hds_subtitrari = initial, stop, True
	return True

def lega(reteta, modul, radacina_fisiere=None):
	"""Bind recipe to imported module. -> bound version, or None (plugin remains as is)."""
	cheie = (reteta.modul, reteta.clasa)
	if cheie in _legate:
		return _legate[cheie]
	_legate[cheie] = None
	clasa = getattr(modul, reteta.clasa, None)
	if clasa is None:
		_jurnal("%s: clasa %s lipseste, ramane cum e" % (reteta.plugin, reteta.clasa))
		return None
	dosar = radacina_fisiere or os.path.dirname(getattr(modul, "__file__", "") or "")
	a = amprenta(dosar, reteta.fisiere)
	versiune = reteta.amprente.get(a)
	if versiune is None:
		_jurnal("%s %s: versiune neverificata (amprenta %s), ramane cum e" % (reteta.plugin, reteta.clasa, a))
		return None
	probleme = verificaPasi(clasa, reteta.pasi | reteta.ajutatoare)
	if probleme:
		_jurnal("%s %s %s: %s; ramane cum e" % (reteta.plugin, versiune, reteta.clasa, "; ".join(probleme)))
		return None
	inlocuite = []
	try:
		for sub, functie in reteta.principal:
			m = sys.modules.get(reteta.pachet + "." + sub)
			if m is None:
				__import__(reteta.pachet + "." + sub)
				m = sys.modules[reteta.pachet + "." + sub]
			orig = getattr(m, functie)
			if not getattr(orig, "_hds_fir", None):
				setattr(m, functie, _pePrincipalSiAsteapta(orig))
				inlocuite.append((m, functie, orig))
		for sub, nume_clasa, metode in reteta.metode_principale:
			m = sys.modules.get(reteta.pachet + "." + sub)
			if m is None:
				__import__(reteta.pachet + "." + sub)
				m = sys.modules[reteta.pachet + "." + sub]
			c = getattr(m, nume_clasa)
			for metoda in metode:
				vechi = c.__dict__.get(metoda, _LIPSA)
				orig = getattr(c, metoda)
				if not getattr(orig, "_hds_fir", None):
					setattr(c, metoda, _pePrincipalSiAsteapta(orig))
					inlocuite.append((c, metoda, vechi))
		for nume in reteta.pasi:
			orig = clasa.__dict__[nume]
			if getattr(orig, "_hds_fir", None):
				continue
			setattr(clasa, nume, _intrare(reteta, nume, _prinsa(orig, reteta.prinde) if reteta.prinde else orig))
			inlocuite.append((clasa, nume, orig))
	except Exception as e:
		for obiect, nume, orig in reversed(inlocuite):
			if orig is _LIPSA:          # Inherited method: remove replacement, base class one remains
				delattr(obiect, nume)
			else:
				setattr(obiect, nume, orig)
		_jurnal("%s %s %s: legarea a cazut (%r); ramane cum e" % (reteta.plugin, versiune, reteta.clasa, e))
		return None
	_legate[cheie] = versiune
	_jurnal("%s %s: pasii grei ai %s merg pe un fir de lucru" % (reteta.plugin, versiune, reteta.clasa))
	return versiune


def _cachePotrivireNume(modul):
	"""Reuse short text scores across plugin redraws without retaining matchers."""
	from collections import OrderedDict
	from functools import wraps

	clasa = getattr(modul, "SequenceMatcher", None)
	if clasa is None or getattr(clasa.ratio, "_hdsNume", False):
		return
	original = clasa.ratio
	scoruri = OrderedDict()
	zavor = threading.RLock()

	@wraps(original)
	def ratio(self):
		# Keep custom matchers, mutable inputs and existing block lists on the native path.
		if (type(self) is not clasa or self.isjunk is not None or self.matching_blocks is not None
				or type(self.a) is not str or type(self.b) is not str or type(self.autojunk) is not bool
				or len(self.a) + len(self.b) > 128
				or "get_matching_blocks" in self.__dict__ or "find_longest_match" in self.__dict__):
			return original(self)
		# Argument order matters. Never hold the lock during the actual search.
		cheie = (self.a, self.b, self.autojunk)
		with zavor:
			scor = scoruri.get(cheie)
			if scor is not None:
				scoruri.move_to_end(cheie)
				return scor
		scor = original(self)
		with zavor:
			scoruri[cheie] = scor
			if len(scoruri) > 32768:
				scoruri.popitem(last=False)
		return scor

	ratio._hdsNume = True
	clasa.ratio = ratio


def _dupaImport(nume, modul):
	if nume == 'difflib':
		_cachePotrivireNume(modul)
		return
	if nume == 'Plugins.Extensions.vavoo.vUtils':
		from Components.HdsJurnalPluginFundal import adapteaza
		def anunta(stare):
			from Tools.Notifications import AddPopup
			from Screens.MessageBox import MessageBox
			AddPopup(_("Jurnalul extensiei: %d rânduri refuzate, %d erori de scriere, %d porniri amânate. Verifică spațiul liber și jurnalul consolei.") % stare,
				MessageBox.TYPE_WARNING, 10, 'HdsJurnalPluginFundal')
		adapteaza(modul, _faCeas, anunta)
	if nume == _ET_MODUL:
		try:
			_leagaSubtitrari(modul)
		except Exception as e:
			_jurnal('subtitrari: contract indisponibil: %s' % type(e).__name__)
		return
	if nume == 'Plugins.Extensions.DreamExplorer.plugin':
		_leagaStergereaFisierului(modul)
	if nume in ('Plugins.Extensions.TiviMateE2.ui_preload', 'Plugins.Extensions.TiviMateE2.storage', 'Plugins.Extensions.UltraStalker.log'):
		from Components.HdsCachePluginuri import adapteaza
		adapteaza(modul)
		return
	if nume == 'Plugins.Extensions.MultiBootSelector.plugin':
		from Components.HdsListaSloturiCompat import adapteaza
		adapteaza(modul)
		return
	if nume == 'ssl':
		try:
			from Components.HdsTermenPluginuri import sslImportat
			sslImportat(modul)
		except Exception as eroare:
			_jurnal("termenul TLS: %s" % type(eroare).__name__)
		return
	if nume == 'Plugins.Extensions.MOHBoot.ui':
		try:
			from Components.HdsMohSync import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal('sincronizarea extensiei: %s' % type(e).__name__)
	if nume == 'Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer':
		try:
			from Components.HdsArtaPlayer import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal('imaginile playerului: %s' % type(e).__name__)
	if nume in ('Plugins.Extensions.GTIPTVPlayerPro.opaque_row_art', 'Plugins.Extensions.GTIPTVPlayerPro.native_live_category_list'):
		try:
			from Components.HdsArtaGt import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal('arta listelor: %s' % type(e).__name__)
	if nume == 'Plugins.Extensions.YouTube.compat':
		try:
			from Components.HdsYoutubeUrl import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal('cererea video: %s' % type(e).__name__)
	if nume == 'Plugins.Extensions.UltraStalker.ui_screens_home':
		try:
			from Components.HdsArtaPlugin import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal('fundalul extensiei: %s' % type(e).__name__)
	if nume in ('Plugins.Extensions.LinuxsatPanel.plugin', 'Components.Renderer.g17RefTV'):
		try:
			from Components import HdsFisierePlugin
			HdsFisierePlugin.instaleaza(modul)
			HdsFisierePlugin.pregateste(modul)
		except Exception as e:
			_jurnal('resursele extensiei: %s' % type(e).__name__)
	if nume == 'Plugins.Extensions.NeoRadio.plugin':
		try:
			from Components.HdsBuchetePlugin import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal('indexul radioului: %s' % type(e).__name__)
	if nume == "Plugins.Extensions.E2iPTVLab.screen2":
		try:
			from Components.HdsDosarePlugin import adapteaza
			adapteaza(modul)
		except Exception as e:
			_jurnal("citirea dosarelor: %s" % type(e).__name__)
	_legaFunctiiIO(nume, modul)
	_legaFunctiiDate(nume, modul)
	if nume in DOWNLOAD_MODULE:
		from Components.HdsDownloadPluginuri import leaga as leagaDownload
		leagaDownload(nume, modul)
	if nume in ICON_MODULE:
		from Components.HdsIconPluginuri import leaga as leagaIcon
		leagaIcon(modul)
	for r in RETETE:
		if r.modul == nume:
			try:
				if lega(r, modul) and r.plugin == "Uninstaller":
					_alegereDupaLista(modul.Uninstaller)
			except Exception as e:
				_jurnal("%s: %r" % (r.plugin, e))
	for l in LIMITE:
		if l.modul == nume:
			try:
				limiteaza(l, modul)
			except Exception as e:
				_jurnal("%s: limita firelor: %r" % (l.plugin, e))


def _alegereDupaLista(clasa):
	"""Displayed list can be the old one while the new one is read. OK waits for publication, EXIT remains available."""
	orig = clasa.okClicked
	if getattr(orig, "_hds_alegere", None) is not None:
		return
	def alege(self, *a, **k):
		lucrator = self.__dict__.get("_hdsFirLucrator")
		if lucrator is not None and (lucrator.fir is not None or lucrator.amanate or lucrator.inchis):
			return None
		return orig(self, *a, **k)
	alege._hds_alegere = orig
	clasa.okClicked = alege


def _asteptariPostere(modul):
	"""Wake idle poster workers before Python joins non-daemon threads."""
	import builtins
	import queue
	import types
	import weakref

	# These renderers start workers during import. Give only this module
	# interruptible waits, without patching shared modules or polling.
	stop = threading.Event()
	queues = weakref.WeakSet()

	class PosterQueue(queue.LifoQueue):
		def __init__(self, *args, **kwargs):
			super().__init__(*args, **kwargs)
			queues.add(self)

		def get(self, block=True, timeout=None):
			if not block or timeout is not None or threading.current_thread() is threading.main_thread():
				return super().get(block, timeout)
			while True:
				with self.not_empty:
					self.not_empty.wait_for(lambda: stop.is_set() or self._qsize())
					if stop.is_set():
						raise SystemExit
				try:
					return super().get(False)
				except queue.Empty:
					# Another consumer won the race. Wait for the next request.
					continue

	def sleep(seconds):
		if seconds < 1 or threading.current_thread() is threading.main_thread():
			return time.sleep(seconds)
		if stop.wait(seconds):
			raise SystemExit

	def shutdown():
		stop.set()
		for pending in list(queues):
			with pending.not_empty:
				pending.not_empty.notify_all()

	local = {}
	for original, key, value in ((queue, "LifoQueue", PosterQueue), (time, "sleep", sleep)):
		view = types.ModuleType(original.__name__)
		vars(view).update(vars(original))
		setattr(view, key, value)
		local[original.__name__] = view

	def import_local(name, globals=None, locals=None, fromlist=(), level=0):
		if not level and name in local:
			return local[name]
		return builtins.__import__(name, globals, locals, fromlist, level)

	threading._register_atexit(shutdown)
	modul.__builtins__ = dict(vars(builtins), __import__=import_local)


def _randatorPostere(nume):
	return nume.startswith("Components.Renderer.") and nume.endswith("PosterX")


class _Incarcator(object):
	"""True module loader, plus binding after module execution."""

	def __init__(self, incarcator, nume):
		self._incarcator = incarcator
		self._nume = nume

	def create_module(self, spec):
		return self._incarcator.create_module(spec)

	def exec_module(self, modul):
		if _randatorPostere(self._nume) and hasattr(self._incarcator, "get_code"):
			_asteptariPostere(modul)
		self._incarcator.exec_module(modul)
		_dupaImport(self._nume, modul)

	def __getattr__(self, nume):
		return getattr(self._incarcator, nume)


class _Cautator(object):
	"""In sys.meta_path: for modules in RECIPES take spec from other finders and set _Loader."""

	def __init__(self):
		self.nume = frozenset([_ET_MODUL, 'difflib', 'Plugins.Extensions.DreamExplorer.plugin', 'ssl', 'Plugins.Extensions.MultiBootSelector.plugin', 'Plugins.Extensions.TiviMateE2.ui_preload', 'Plugins.Extensions.TiviMateE2.storage', 'Plugins.Extensions.UltraStalker.log', 'Plugins.Extensions.E2iPTVLab.screen2', 'Plugins.Extensions.NeoRadio.plugin', 'Plugins.Extensions.LinuxsatPanel.plugin', 'Components.Renderer.g17RefTV', 'Plugins.Extensions.UltraStalker.ui_screens_home', 'Plugins.Extensions.YouTube.compat', 'Plugins.Extensions.GTIPTVPlayerPro.opaque_row_art', 'Plugins.Extensions.GTIPTVPlayerPro.native_live_category_list', 'Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer', 'Plugins.Extensions.MOHBoot.ui'] + [r.modul for r in RETETE] + [l.modul for l in LIMITE] + list(FUNCTII_IO) + list(DOWNLOAD_MODULE) + list(FUNCTII_DATE) + list(ICON_MODULE))

	def find_spec(self, nume, cale=None, tinta=None):
		if (nume not in self.nume and not _randatorPostere(nume)) or getattr(_local, "caut", False):
			return None
		_local.caut = True
		try:
			for c in sys.meta_path:
				if c is self or not hasattr(c, "find_spec"):
					continue
				spec = c.find_spec(nume, cale, tinta)
				if spec is not None:
					break
			else:
				return None
		finally:
			_local.caut = False
		if spec.loader is None or not hasattr(spec.loader, "exec_module"):
			return None
		spec.loader = _Incarcator(spec.loader, nume)
		return spec


_cautator = [None]


def instaleaza():
	"""From PluginComponent.readPluginList; however many times it is called, only once. Do not throw."""
	try:
		from Components import HdsTermenPluginuri
		HdsTermenPluginuri.instaleaza()
	except Exception as e:
		_jurnal('termenele de retea: %s' % type(e).__name__)
	try:
		if _cautator[0] is None:
			_cautator[0] = _Cautator()
			sys.meta_path.insert(0, _cautator[0])
		for nume in [_ET_MODUL, 'difflib', 'Plugins.Extensions.DreamExplorer.plugin', 'Plugins.Extensions.MultiBootSelector.plugin', 'Plugins.Extensions.TiviMateE2.ui_preload', 'Plugins.Extensions.TiviMateE2.storage', 'Plugins.Extensions.UltraStalker.log', 'Plugins.Extensions.E2iPTVLab.screen2', 'Plugins.Extensions.NeoRadio.plugin', 'Plugins.Extensions.LinuxsatPanel.plugin', 'Components.Renderer.g17RefTV', 'Plugins.Extensions.UltraStalker.ui_screens_home', 'Plugins.Extensions.YouTube.compat', 'Plugins.Extensions.GTIPTVPlayerPro.opaque_row_art', 'Plugins.Extensions.GTIPTVPlayerPro.native_live_category_list', 'Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer', 'Plugins.Extensions.MOHBoot.ui'] + [r.modul for r in RETETE] + [l.modul for l in LIMITE] + list(FUNCTII_IO) + list(DOWNLOAD_MODULE) + list(FUNCTII_DATE) + list(ICON_MODULE):
			m = sys.modules.get(nume)
			if m is not None:
				_dupaImport(nume, m)
	except Exception as e:
		_jurnal("instalarea: %r" % (e,))


# ---------------------------------------------------------------- worker thread

def _pePrincipalSiAsteapta(functie):
	"""Module function that touches eDVBDB: from worker thread it runs on the main thread and blocks."""
	def peFirulPrincipal(*a, **k):
		lucru = _lucruCurent()
		if lucru is None:
			return functie(*a, **k)
		return lucru.trimite(functie, a, k, True)
	peFirulPrincipal._hds_fir = functie
	peFirulPrincipal.__name__ = getattr(functie, "__name__", "functie")
	peFirulPrincipal.__doc__ = getattr(functie, "__doc__", None)
	return peFirulPrincipal


_STERGERE_VERIFICATA = {
	'plugin.py': '42c574738f9fe6364a8a3538e10d346b86fb63173c1a35aa19ad98f6dbb32c91',
	'plugin.pyc': 'aac67b6595db764d278c95cf539b9ad9619d876a72d702ea408d813eec46634a',
}


def _leagaStergereaFisierului(modul):
	"""Confirm target on UI before queue; original method works with a snapshot."""
	clasa = getattr(modul, 'DreamExplorerII', None)
	original = getattr(clasa, 'callbackExecDelete', None)
	if original is None or getattr(original, '_hds_stergere', False):
		return
	cale = getattr(modul, '__file__', '') or ''
	suma = _STERGERE_VERIFICATA.get(os.path.basename(cale))
	if suma is None:
		return
	try:
		with open(cale, 'rb') as f:
			if hashlib.sha256(f.read()).hexdigest() != suma:
				return
	except OSError:
		return
	reteta = Reteta('DreamExplorer', 'Plugins.Extensions.DreamExplorer.plugin', 'DreamExplorerII', (), (), {})

	def sterge(self, answer):
		if answer is not True or not _activ[0] or not _pePrincipal():
			return original(self, answer)
		widget = self['filelist']
		fotografie = {'getCurrentDirectory': widget.getCurrentDirectory(), 'getFilename': widget.getFilename()}
		# Preserves even the synchronous error of a selection without a name.
		fotografie['getCurrentDirectory'] + fotografie['getFilename']
		lucrator = _Lucrator.al(self, reteta)

		class Element:
			def __getattr__(self, nume):
				if nume in fotografie:
					return lambda: fotografie[nume]
				return getattr(_PeFirulPrincipal(lucrator, widget), nume)

		class Sesiune:
			def open(self, *a, **k):
				dialog = lucrator.trimite(lucrator.ecran.session.open, a, k, True)
				return _PeFirulPrincipal(lucrator, dialog)

		class Ecran:
			session = Sesiune()
			def __getitem__(self, cheie):
				return Element() if cheie == 'filelist' else lucrator.proxy[cheie]

		return lucrator.cere('callbackExecDelete', lambda _proxy: original(Ecran(), answer), (), {})
	sterge._hds_stergere = True
	sterge._hds_original = original
	clasa.callbackExecDelete = sterge
	_jurnal('DreamExplorer: stergerea fisierului confirmat merge pe lucrator')


def _intrare(reteta, nume, orig):
	def intrare(self, *a, **k):
		lucru = _lucruCurent()
		if lucru is not None:       # Called with the real screen from the worker thread: remains on it
			return orig(lucru.proxy if lucru.ecran is self else self, *a, **k)
		if not _activ[0] or not _pePrincipal():
			return orig(self, *a, **k)
		try:
			l = _Lucrator.al(self, reteta)
		except Exception as e:
			_opreste("pornirea pasului %s: %r" % (nume, e))
			return orig(self, *a, **k)
		return l.cere(nume, orig, a, k)
	intrare._hds_fir = orig
	intrare.__name__ = getattr(orig, "__name__", nume)
	intrare.__doc__ = getattr(orig, "__doc__", None)
	return intrare


def _opreste(motiv):
	if _activ[0]:
		_activ[0] = False
		_jurnal("%s; pana la repornirea interfetei pluginurile raman cum sunt" % motiv)


def _faCeas(functie):
	"""(timer, link): link must be held while timer is (without it, connect disconnects)."""
	from enigma import eTimer
	t = eTimer()
	try:
		legatura = t.timeout.connect(functie)
	except AttributeError:
		t.callback.append(functie)
		legatura = None
	return t, legatura


class _Pas(object):
	"""A recipe step taken via _ScreenThread (e.g., given to nextjob): on the main thread it starts the step on the worker thread,
	on the worker thread it runs in-place."""

	def __init__(self, lucrator, nume, orig):
		self._l = lucrator
		self._nume = nume
		self._orig = orig

	def __call__(self, *a, **k):
		l = self._l
		if _lucruCurent() is l:
			return self._orig(l.proxy, *a, **k)
		if _pePrincipal():
			if _activ[0]:
				return l.cere(self._nume, self._orig, a, k)
			return self._orig(l.ecran, *a, **k)
		return self._orig(l.proxy, *a, **k)     # A thread started by the step itself: also through the replacement "self"


class _PeFirulPrincipal(object):
	"""An object of the main thread (a screen component, the session) seen from the worker thread."""

	def __init__(self, lucrator, obiect, fara=frozenset()):
		self._l = lucrator
		self._o = obiect
		self._fara = fara

	def __getattr__(self, nume):
		self._l.verificaInchis()
		if nume == 'instance':
			v = self._l.trimite(getattr, (self._o, nume), {}, True)
			return _PeFirulPrincipal(self._l, v) if v is not None else None
		v = getattr(self._o, nume)
		if not callable(v):
			return v
		l = self._l
		asteapta = nume not in self._fara
		if nume == "openWithCallback" and l.reteta.callbacks:
			def deschide(callback, *a, **k):
				cod = getattr(callback, "__code__", None)
				if cod is not None and cod.co_name in l.reteta.callbacks:
					original = callback
					def peLucrator(*args, **kwargs):
						if not _pePrincipal():
							return original(*args, **kwargs)
						return l.cere(cod.co_name, lambda _self, *a, **k: original(*a, **k), args, kwargs)
					callback = peLucrator
				return l.trimite(v, (callback,) + a, k, True)
			return deschide
		return lambda *a, **k: l.trimite(v, a, k, asteapta)

	def __getitem__(self, cheie):
		return self._l.trimite(self._o.__getitem__, (cheie,), {}, True)

	def __call__(self, *a, **k):
		return self._l.trimite(self._o, a, k, True)


class _EcranFir(object):
	""""self" of moved steps: screen data directly, everything touching the interface on the main thread."""

	__slots__ = ("_e", "_l")

	def __init__(self, ecran, lucrator):
		object.__setattr__(self, "_e", ecran)
		object.__setattr__(self, "_l", lucrator)

	def __getattr__(self, nume):
		e = object.__getattribute__(self, "_e")
		l = object.__getattribute__(self, "_l")
		l.verificaInchis()
		if nume in l.reteta.pasi:
			f = type(e).__dict__.get(nume)
			return _Pas(l, nume, getattr(f, "_hds_fir", f))
		if nume in l.reteta.ajutatoare:
			f = type(e).__dict__.get(nume)
			proxy = l.proxy
			return lambda *a, **k: f(proxy, *a, **k)
		if nume == "session":
			return _PeFirulPrincipal(l, e.session)
		v = getattr(e, nume)
		if nume in LA_SFARSIT:
			return lambda *a, **k: l.laSfarsitulPasului(v, a, k)
		if callable(v) and getattr(v, "__self__", None) is e:
			return lambda *a, **k: l.trimite(v, a, k, True)
		return v

	def __setattr__(self, nume, valoare):
		l = object.__getattribute__(self, "_l")
		l.verificaInchis()
		setattr(object.__getattribute__(self, "_e"), nume, valoare)

	def __getitem__(self, cheie):
		l = object.__getattribute__(self, "_l")
		l.verificaInchis()
		return _PeFirulPrincipal(l, object.__getattribute__(self, "_e")[cheie], FARA_ASTEPTARE)

	def __setitem__(self, cheie, valoare):
		l = object.__getattribute__(self, "_l")
		l.trimite(object.__getattribute__(self, "_e").__setitem__, (cheie, valoare), {}, True)

	def __contains__(self, cheie):
		return cheie in object.__getattribute__(self, "_e")


class _Lucrator(object):
	"""Steps of a screen on the worker thread: one at a time, with queue to the main thread."""

	@classmethod
	def al(cls, ecran, reteta):
		l = ecran.__dict__.get("_hdsFirLucrator")
		if l is None:
			l = cls(ecran, reteta)
			ecran.__dict__["_hdsFirLucrator"] = l
		return l

	def __init__(self, ecran, reteta):
		self.ecran = ecran
		self.reteta = reteta
		self.proxy = _EcranFir(ecran, self)
		self.fir = None
		self.exceptie = None
		self.coada = deque()        # (function, a, k, event or None, box)
		self.laSfarsit = []         # nextjob/nextJob of the current step
		self.amanate = []           # Inputs arriving while a step was running
		self.inchis = False
		self.ceas, self.legatura = _faCeas(self._pompa)
		self.pasi = 0
		self.timpFir = 0.0
		self.celMaiLung = (0.0, "")
		self.inceput = 0.0
		self.numePas = ""
		self._generatiePas = None
		self._reluare = None
		onClose = getattr(ecran, "onClose", None)
		if onClose is not None:
			onClose.append(self._laInchidere)

	# -- on the main thread
	def _altViu(self):
		"""True while a step of another screen of the same plugin is still running on its thread."""
		alt = _firePlugin.get(self.reteta.plugin)
		return alt is not None and alt is not self and alt.fir is not None and (alt._reluare is not None or alt.fir.is_alive())

	def cere(self, nume, orig, a, k):
		if self.inchis:
			if getattr(self.reteta, 'temporar', None):
				_cereStergereTemporare((_temporarulPasului(self.reteta, a, k),))
			return None
		if self.fir is not None or self._altViu():
			if nume in self.reteta.reunite:
				return None
			self.amanate.append((nume, orig, a, k))
			if self.fir is None:        # waiting for the other screen's thread: the pump is watching it
				self.ceas.start(PAS_POMPA_MS, False)
			return None
		generatie = getattr(self.reteta, 'generatie', None)
		if generatie:
			self._generatiePas = k.get('req_id', a[1] if len(a) > 1 else None)
		if not self.pasi:
			_jurnal("%s: %s pe firul de lucru" % (self.reteta.clasa, nume))
		self.exceptie = None
		self.numePas = nume
		self.inceput = time.monotonic()
		try:
			from Tools.HdsFirFundal import FirFundal
			fir = FirFundal(target=lambda: self._ruleaza(orig, a, k), name="HdsFirPlugin")
			self.fir = fir
			_firePlugin[self.reteta.plugin] = self
			try:
				self.ceas.start(PAS_POMPA_MS, False)
				self._pornesteFir(_temporarulPasului(self.reteta, a, k))
			except Exception:
				self.ceas.stop()
				raise
		except Exception as e:      # Preserve the original plugin path for setup failures.
			self.fir = None
			if getattr(self.reteta, 'generatie', None):
				self._generatiePas = None
				_cereStergereTemporare((_temporarulPasului(self.reteta, a, k),))
				self.ecran.loadDefaultImage()
				return None
			_opreste("firul de lucru nu porneste (%r)" % (e,))
			return orig(self.ecran, *a, **k)
		return None

	def _pornesteFir(self, temporar):
		# A refused native start leaves the worker reusable. Keep the plugin
		# slot and retry from the existing pump, without blocking the UI.
		_incepePas()
		try:
			self.fir.start()
		except Exception as e:
			_terminaPas()
			if not isinstance(e, RuntimeError) or str(e) != "can't start new thread":
				raise
			if self._reluare is None:
				_jurnal("%s: pasul %s asteapta un fir disponibil" % (self.reteta.clasa, self.numePas))
			self._reluare = (time.monotonic() + .1, temporar)
		else:
			self._reluare = None

	def _anuleazaPornire(self, eroare=None):
		temporar = self._reluare[1]
		generatie = self._generatiePas
		self.ceas.stop()
		self._reluare = self.fir = self._generatiePas = None
		if _firePlugin.get(self.reteta.plugin) is self:
			del _firePlugin[self.reteta.plugin]
		if getattr(self.reteta, 'temporar', None):
			_cereStergereTemporare([temporar] + [_temporarulPasului(self.reteta, a, k) for _n, _f, a, k in self.amanate])
		self.amanate = []
		if self.inchis:
			return
		motiv = type(eroare).__name__ if eroare is not None else "timeout"
		_jurnal("%s: pasul %s nu a pornit (%s)" % (self.reteta.clasa, self.numePas, motiv))
		if getattr(self.reteta, 'generatie', None):
			if generatie is None or getattr(self.ecran, self.reteta.generatie, None) == generatie:
				self.ecran.loadDefaultImage()
			return
		try:
			from Tools.Notifications import AddPopup
			from Screens.MessageBox import MessageBox
			text = _("Termenul pornirii în fundal a expirat") if eroare is None else (
				_("Extensia %s nu a putut porni: %s") % (self.reteta.plugin, motiv))
			AddPopup(text, MessageBox.TYPE_WARNING, 10, 'HdsFirPlugin')
		except Exception as e:
			_jurnal("notificare: %r" % (e,))

	def _reincearca(self):
		acum = time.monotonic()
		urmatoarea, temporar = self._reluare
		if acum - self.inceput >= 5.:
			self._anuleazaPornire()
		elif acum >= urmatoarea:
			try:
				self._pornesteFir(temporar)
			except Exception as e:
				# This is a timer callback. Record the failed launch here.
				self._anuleazaPornire(e)

	def _goleste(self):
		while self.coada:
			functie, a, k, ev, cutie = self.coada.popleft()
			if not self.inchis:
				try:
					cutie[0] = functie(*a, **k)
				except BaseException as e:
					if ev is None:
						raise
					cutie[1] = e
			if ev is not None:
				ev.set()

	def _pompa(self):
		if self._reluare is not None:
			self._reincearca()
			return
		self._goleste()
		fir = self.fir
		if fir is None:                 # none of our steps: maybe we are waiting for another plugin screen's thread
			if self.inchis or not self.amanate:
				self.amanate = []
				self.ceas.stop()
			elif not self._altViu():
				self.ceas.stop()
				amanate, self.amanate = self.amanate, []
				for nume, orig, a, k in amanate:
					self.cere(nume, orig, a, k)
			return
		if fir.is_alive():
			return
		fir.join()
		self.fir = None
		_terminaPas()
		self._goleste()
		durata = time.monotonic() - self.inceput
		self.pasi += 1
		self.timpFir += durata
		if durata > self.celMaiLung[0]:
			self.celMaiLung = (durata, self.numePas)
		exceptie, self.exceptie = self.exceptie, None
		laSfarsit, self.laSfarsit = self.laSfarsit, []
		amanate, self.amanate = self.amanate, []
		if self.inchis:
			self.ceas.stop()
			return
		self.ceas.stop()
		for functie, a, k in laSfarsit:
			functie(*a, **k)
		if exceptie is not None:
			raise exceptie
		for nume, orig, a, k in amanate:
			self.cere(nume, orig, a, k)

	def _laInchidere(self):
		if self.inchis:
			return
		self.inchis = True
		if self._reluare is not None:
			self._anuleazaPornire()
		if getattr(self.reteta, 'temporar', None):
			_cereStergereTemporare([_temporarulPasului(self.reteta, a, k) for _n, _f, a, k in self.amanate])
		self.amanate = []
		self.laSfarsit = []
		if self.pasi or self.fir is not None:
			_jurnal("%s inchis: %d pasi pe firul de lucru, %.1f s, cel mai lung %s %.1f s%s"
				% (self.reteta.clasa, self.pasi, self.timpFir, self.celMaiLung[1], self.celMaiLung[0],
				", un pas inca lucreaza" if self.fir is not None else ""))

	# -- on the worker thread
	def _ruleaza(self, orig, a, k):
		_local.lucru = self
		if NICE_FIR:
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), NICE_FIR)
			except Exception:
				pass
		try:
			if not getattr(self.reteta, 'generatie', None) or self._generatiePas is None or getattr(self.ecran, self.reteta.generatie, None) == self._generatiePas:
				_cuImporturiPrincipale(orig, self)(self.proxy, *a, **k)
		except _Oprit:
			pass
		except BaseException as e:
			if not self.inchis:
				self.exceptie = e
		finally:
			if getattr(self.reteta, 'temporar', None):
				cale = _temporarulPasului(self.reteta, a, k)
				if isinstance(cale, (str, bytes)):
					try:
						os.remove(cale)
					except OSError:
						pass
			self._generatiePas = None
			_local.lucru = None

	def verificaInchis(self):
		if self.inchis and _lucruCurent() is self:
			raise _Oprit()

	def trimite(self, functie, a, k, asteapta):
		generatie = getattr(self.reteta, 'generatie', None)
		if generatie and self._generatiePas is not None:
			original, ceruta = functie, self._generatiePas
			def functie(*args, **kwargs):
				if getattr(self.ecran, generatie, None) == ceruta:
					return original(*args, **kwargs)
		if _pePrincipal():
			return functie(*a, **k)
		# worker thread, or a thread started by the step itself (ThreadPool): still on the main thread
		self.verificaInchis()
		if not asteapta:
			self.coada.append((functie, a, k, None, [None, None]))
			return None
		ev = threading.Event()
		cutie = [None, None]
		self.coada.append((functie, a, k, ev, cutie))
		while not ev.wait(ASTEPTARE_PAS_S):
			if self.fir is None:    # a thread left over after the step finished: no one is clearing the queue anymore
				return None
		self.verificaInchis()
		if cutie[1] is not None:
			raise cutie[1]
		return cutie[0]

	def laSfarsitulPasului(self, functie, a, k):
		self.verificaInchis()
		self.laSfarsit.append((functie, a, k))


# ---------------------------------------------------------------- plugin processor threads (LIMITS, 0.7.8)
#
# Why: Bouquet Maker Xtream creates channel logos with a ThreadPoolExecutor of cfg.max_threads threads (factory 20), one
# task per logo: download, then PIL (convert, thumbnail, paste) and PNG writing (zlib). PIL and zlib release the
# Python GIL, so all threads work at once, with the same priority as the interface thread. On a receiver with 2 cores (Vu+
# Solo SE, 12 000 of logos, 2083 log package) 20 ready-to-run threads left the main thread ~1/10 of a core for over an
# hour: any task of a few seconds on it (a web page, the loop below) exceeded the watchdog threshold (no 129 s beat,
# 20 threads in PIL, main thread working, not blocked). Additionally, buildPicons performs one submit per logo on the
# main thread, with threads already started alongside: 60,8 s and 34,1 s there.
#
# How (the plugin remains its own; nothing is moved between threads, so linking is done based on class shape, on any version):
#   - `procesor` (makePicon): at most limitaProcesor() threads at once in the whole process (number of cores, at
#     most LIMITA_PROCESOR_MAX); the others wait asleep, with the logo downloaded (no processor and no Python lock). The spot
#     is also freed on exception. A call from the main thread passes directly, without waiting.
#   - threads entering `procesor` receive priority NICE_SIGLE (once per thread; only plugin threads): when the interface thread
#     requests the processor, it receives it.
#   - `lucru` (fetch_url) starts on plugin threads only after `porneste` (buildPicons) has finished, so the submit
#     loop from the main thread runs without threads working alongside; at most ASTEPTARE_PORNIRE_S.
#   - log: one line at linking (version, file fingerprint, ceiling), one line at each `porneste` (how long it took). What is
# lost: the plugin's cfg.max_threads no longer decides how many logos are processed at once (it still decides how many are
# downloaded at once); logos are not made faster with more threads than cores, so the total time remains about the same.

LIMITA_PROCESOR = 0             # 0 = number of cores (at most LIMITA_PROCESOR_MAX); otherwise the given number
LIMITA_PROCESOR_MAX = 4
NICE_SIGLE = 10                 # priority of threads making picons (0 = unchanged)
ASTEPTARE_PORNIRE_S = 300.0     # how long a task waits for its end `porneste`, at most

_limitate = {}                  # (module, class) -> True (bound) or None (unknown shape)
_plafon = {"sem": None, "n": 0}


def limitaProcesor():
	"""How many plugin threads can do processor work at once."""
	if LIMITA_PROCESOR:
		return max(1, int(LIMITA_PROCESOR))
	try:
		n = os.cpu_count() or 1
	except Exception:
		n = 1
	return max(1, min(LIMITA_PROCESOR_MAX, n))


def _semafor():
	if _plafon["sem"] is None:
		_plafon["n"] = limitaProcesor()
		_plafon["sem"] = threading.BoundedSemaphore(_plafon["n"])
	return _plafon["sem"]


def _niceFir():
	"""Lower priority of the current thread, once per thread. Do not raise."""
	if not NICE_SIGLE or getattr(_local, "nice", False):
		return
	_local.nice = True
	pune = getattr(os, "setpriority", None)
	if pune is None:
		return
	try:
		pune(os.PRIO_PROCESS, threading.get_native_id(), NICE_SIGLE)
	except Exception:
		pass


def _formaBuna(clasa, limita):
	"""List of issues (empty = good): the three methods are class functions."""
	probleme = []
	for nume in (limita.porneste, limita.lucru, limita.procesor):
		f = clasa.__dict__.get(nume)
		if not getattr(getattr(f, "_hds_limita", f), "__code__", None):
			probleme.append("%s lipseste" % nume)
	return probleme


def _versiunePlugin(dosar):
	try:
		with open(os.path.join(dosar, "version.txt")) as f:
			return f.readline().strip() or "?"
	except Exception:
		return "?"


def limiteaza(limita, modul, radacina_fisiere=None):
	"""Bind the limit to the imported module. -> True, or None (plugin remains as is)."""
	cheie = (limita.modul, limita.clasa)
	if cheie in _limitate:
		return _limitate[cheie]
	_limitate[cheie] = None
	clasa = getattr(modul, limita.clasa, None)
	if clasa is None:
		_jurnal("%s: clasa %s lipseste, firele raman cum sunt" % (limita.plugin, limita.clasa))
		return None
	probleme = _formaBuna(clasa, limita)
	if probleme:
		_jurnal("%s %s: %s; firele raman cum sunt" % (limita.plugin, limita.clasa, "; ".join(probleme)))
		return None
	inlocuite = []
	try:
		for nume, fa in ((limita.porneste, _porneste), (limita.lucru, _lucru), (limita.procesor, _procesor)):
			orig = clasa.__dict__[nume]
			if getattr(orig, "_hds_limita", None):
				continue
			setattr(clasa, nume, fa(limita, orig))
			inlocuite.append((nume, orig))
	except Exception as e:
		for nume, orig in reversed(inlocuite):
			setattr(clasa, nume, orig)
		_jurnal("%s %s: limita firelor nu s-a legat (%r); firele raman cum sunt" % (limita.plugin, limita.clasa, e))
		return None
	_limitate[cheie] = True
	_semafor()                  # done here, on the importing thread, not by two threads at once on the first task
	dosar = radacina_fisiere or os.path.dirname(getattr(modul, "__file__", "") or "")
	fisier = os.path.basename(getattr(modul, "__file__", "") or "")
	a = amprenta(dosar, (fisier,)) if fisier.endswith(".py") else None
	_jurnal("%s %s (versiunea %s, amprenta %s): %s cel mult %d odata, fire cu nice %d, %s dupa %s"
		% (limita.plugin, limita.clasa, _versiunePlugin(dosar), a or "fara .py", limita.procesor, limitaProcesor(),
		NICE_SIGLE, limita.lucru, limita.porneste))
	return True


def _porneste(limita, orig):
	def porneste(self, *a, **k):
		ev = threading.Event()
		try:
			self.__dict__["_hdsLimitaGata"] = ev
		except Exception:
			ev.set()
		inceput = time.monotonic()
		try:
			return orig(self, *a, **k)
		finally:
			ev.set()
			_jurnal("%s %s: %s in %.1f s pe %s, %s lucruri in coada; lucrul incepe acum"
				% (limita.plugin, limita.clasa, limita.porneste, time.monotonic() - inceput,
				"firul principal" if _pePrincipal() else "alt fir", getattr(self, "job_total", "?")))
	porneste._hds_limita = orig
	porneste.__name__ = getattr(orig, "__name__", limita.porneste)
	porneste.__doc__ = getattr(orig, "__doc__", None)
	return porneste


def _lucru(limita, orig):
	def lucru(self, *a, **k):
		if not _pePrincipal():
			try:
				ev = self.__dict__.get("_hdsLimitaGata")
			except Exception:
				ev = None
			if ev is not None and not ev.is_set():
				ev.wait(ASTEPTARE_PORNIRE_S)
		return orig(self, *a, **k)
	lucru._hds_limita = orig
	lucru.__name__ = getattr(orig, "__name__", limita.lucru)
	lucru.__doc__ = getattr(orig, "__doc__", None)
	return lucru


def _procesor(limita, orig):
	def procesor(self, *a, **k):
		if _pePrincipal():
			return orig(self, *a, **k)
		_niceFir()
		sem = _semafor()
		sem.acquire()
		try:
			return orig(self, *a, **k)
		finally:
			sem.release()
	procesor._hds_limita = orig
	procesor.__name__ = getattr(orig, "__name__", limita.procesor)
	procesor.__doc__ = getattr(orig, "__doc__", None)
	return procesor
