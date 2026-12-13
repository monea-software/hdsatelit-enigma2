# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFirPluginuri.py: pluginurile altora care isi fac buchetele pe firul principal al interfetei (JediMakerXtream al
# lui KiddaC; Bouquet Maker Xtream pregatit, nelegat inca) le fac aici pe un fir de lucru; interfata raspunde la taste
# cat se fac.
#
# De ce: in Enigma2 desenarea, tastele, ceasurile (eTimer) si interfata web merg toate pe firul principal. Pluginurile
# de mai sus descarca lista IPTV, o parcurg si scriu buchetele chiar in pasii lor (ceasuri eTimer de 10-50 ms legate unul
# de altul), deci cu o lista mare interfata nu raspunde zeci de secunde sau minute (raportul 388460: firul principal la
# 97%, JediMakerXtream process_category si refreshBouquets). Codul care atinge ecranele, eTimer sau eDVBDB din alt fir
# poate darama interfata, deci nu se muta orbeste nimic: numai pasii stiuti ai versiunilor verificate.
#
# Cum:
#   - RETETE: pentru fiecare ecran al unui plugin, modulul, clasa, pasii grei (descarcare, parcurgere, scriere de
#     fisiere) si amprenta fisierelor in care ruleaza codul lor (sha256, primele 16 cifre), cate una pe versiune
#     verificata. Alta amprenta (alta versiune, fisier schimbat, numai .pyc): pluginul ramane exact cum e, cu un rand in
#     jurnal care da amprenta (ca sa poata fi adaugata dupa verificare).
#   - legarea se face cand pluginul isi importa singur modulul ecranului (un cautator in sys.meta_path, pus de
#     PluginComponent.readPluginList prin instaleaza()); nimic nu se importa inainte. Pasii din reteta se inlocuiesc in
#     clasa cu o intrare: chemata pe firul principal (din ceasul pluginului), porneste pasul original pe un fir de lucru,
#     cu un â€žselfâ€ť inlocuitor (_EcranFir), si se intoarce pe loc.
#   - pe firul de lucru ruleaza NUMAI corpul pasilor din reteta (si functiile modulelor chemate de ei). Orice altceva prin
#     â€žselfâ€ť trece pe firul principal: self["eticheta"].setText/setValue/setRange (fara asteptare, in ordine),
#     self.session.* si orice alta metoda a ecranului (cu asteptare: firul de lucru primeste rezultatul sau exceptia),
#     self.nextjob/nextJob (pastrate pana la sfarsitul pasului, apoi chemate in ordine pe firul principal: ceasul
#     urmatorului pas nu poate porni in mijlocul celui de acum, ca in plugin). Functiile modulelor care ating eDVBDB
#     (refreshBouquets) sunt inlocuite: chemate de pe firul de lucru, ruleaza pe firul principal si se asteapta.
#   - intoarcerea pe firul principal: un eTimer (PAS_POMPA_MS) facut pe firul principal cat ruleaza un pas, care goleste
#     coada si vede cand pasul s-a terminat. Niciun eTimer nu se face pe firul de lucru.
#   - un singur pas odata pe plugin: o intrare venita cat ruleaza un pas (alt ceas, sau alt ecran al aceluiasi plugin,
#     deschis dupa un EXIT cat pasul celui inchis inca lucra) asteapta sfarsitul lui, ca in plugin, unde pasii nu se
#     puteau suprapune.
#   - o exceptie a pluginului se ridica din nou pe firul principal, din ceasul nostru, cu stiva ei (in plugin), deci
#     Components/HdsPluginExtern.trateaza o vede ca pana acum. Ecranul inchis (EXIT) in timpul pasului: ce cere pasul de
#     la ecran dupa inchidere se opreste (_Oprit), fara raport; un buchet inceput se termina de scris.
#   - â€žcade inapoiâ€ť se hotaraste inainte de pas, niciodata la jumatatea lui: o greseala a stratului nostru la pornirea
#     unui pas ruleaza pasul original pe firul principal si opreste protectia pana la repornirea interfetei.
#   - firul de lucru are aceeasi prioritate ca firul principal (NICE_FIR = 0, fara renice): pe receptorul de proba (11.11.2026) nice 10
#     n-a schimbat nimic masurabil (cea mai lunga oprire 0,75 s fata de 0,83 s), deci nu se mai atinge prioritatea.
#     GIL-ul se imparte la 5 ms, deci firul principal mai asteapta cate putin cat pasul face Python greu, dar nu mai sta
#     pe loc.
#   - jurnal: un rand la legare, un rand la primul pas al fiecarui ecran si un rand la inchiderea lui (pasi, timpul
#     firului de lucru, cel mai lung pas).
#
# Ce nu muta: eDVBDB.reloadServicelist/reloadBouquets (refreshBouquets de la sfarsit) raman pe firul principal, cat ar
# tine la orice imagine; pentru ele ramane plasa paznicului (Components/HdsPaznic.py, punctul 9). Pasii care fac eTimer
# singuri (JediMakerXtream_Update.checkactive, BMX start/_scheduleSeriesChunk) raman pe firul principal.
#
# A doua parte (LIMITE, 0.7.8): pluginurile care isi fac singure multe fire de procesor (siglele canalelor din Bouquet
# Maker Xtream) primesc un plafon, o prioritate mai mica si pornirea dupa ce s-a pus toata coada; vezi sectiunea
# "firele de procesor ale pluginurilor" de la coada fisierului. Nimic nu se muta intre fire acolo.
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC il folosesc direct.

import hashlib
import os
import sys
import threading
import time
from collections import deque

PAS_POMPA_MS = 20               # cat de des se uita firul principal la coada cat ruleaza un pas
NICE_FIR = 0                    # prioritatea firului de lucru (0 = ca firul principal; vezi capul fisierului)
ASTEPTARE_PAS_S = 0.5           # firul de lucru asteapta raspunsul firului principal in bucati de atat (verifica inchiderea)
# Cat ruleaza un pas, GIL-ul se preda la 1 ms in loc de 5 ms (sys.setswitchinterval, pus la loc dupa pas). De ce: codul de
# pe firul principal care face multe apeluri scurte de sistem (HdsAfisajCompat._procese citeste /proc, indexul canalelor
# citeste fisiere) isi recapata GIL-ul dupa fiecare apel abia dupa intervalul acesta, cat firul de lucru tine procesorul.
SCHIMB_GIL_S = 0.001

# numele care nu au voie sa apara in codul unui pas mutat (le foloseste numai firul principal)
INTERZISE = frozenset(("eTimer", "eDVBDB", "eConsoleAppContainer", "quitMainloop", "eActionMap", "ePicLoad"))
# metodele componentelor ecranului chemate fara asteptare (nu intorc nimic folosit)
FARA_ASTEPTARE = frozenset(("setText", "setValue", "setRange", "show", "hide", "setPixmapNum", "setBoolean"))
# metodele ecranului care pun urmatorul pas: pastrate pana la sfarsitul pasului
LA_SFARSIT = frozenset(("nextjob", "nextJob"))


def _jurnal(text):
	print("[HdsFirPluginuri] %s" % text)


class Reteta(object):
	"""Un ecran al unui plugin: pasii mutati pe firul de lucru si versiunile verificate."""

	def __init__(self, plugin, modul, clasa, pasi, fisiere, amprente, principal=(), ajutatoare=(), callbacks=(), generatie=None, temporar=None, importuri_principale=(), reunite=(), metode_principale=(), prinde=None):
		self.plugin = plugin            # numele dosarului pluginului (pentru jurnal)
		self.modul = modul              # modulul ecranului, numele intreg
		self.clasa = clasa
		self.pasi = frozenset(pasi)
		# metode chemate si de pasi, si de metode ramase pe firul principal: dintr-un pas ruleaza pe loc, pe firul de
		# lucru; de pe firul principal raman exact ca in plugin (clasa nu se schimba pentru ele)
		self.ajutatoare = frozenset(ajutatoare)
		self.fisiere = tuple(fisiere)   # fisierele din dosarul pluginului care intra in amprenta, in ordinea asta
		self.amprente = dict(amprente)  # amprenta -> versiunea verificata
		self.principal = tuple(principal)   # (submodul, functie): functii care raman pe firul principal
		self.callbacks = frozenset(callbacks)
		self.generatie = generatie
		self.temporar = temporar
		self.importuri_principale = frozenset(importuri_principale)
		self.reunite = frozenset(reunite)
		# (submodul, clasa, (metode,)): metodele unei clase a pluginului (de pilda legatura lui cu enigma2) care, chemate
		# de pe firul de lucru, ruleaza pe firul principal si se asteapta, ca functiile din `principal`
		self.metode_principale = tuple(metode_principale)
		# pasul pe care pluginul il cheama intr-un try/except (o exceptie numai scrisa in jurnal): textul cu %s pentru
		# exceptie; pe firul de lucru exceptia se prinde si se scrie la fel, deci nu iese din ceasul nostru
		self.prinde = prinde

	@property
	def pachet(self):
		return self.modul.rsplit(".", 1)[0]


_JMX_FISIERE = ("globalfunctions.py", "downloads.py", "buildxml.py")
_JMX_PRINCIPAL = (("globalfunctions", "refreshBouquets"),)

RETETE = (
	# Initializarea si descarcarea sunt serializate impreuna; widgeturile trec prin proxy.
	Reteta('Levi45FreeServer', 'Plugins.Extensions.Levi45FreeServer.plugin', 'Levi45FreeServerScreen',
		pasi=('start_download',), ajutatoare=('scrape_next_url',), fisiere=('plugin.py',),
		amprente={'b7e4a239ad80a790': '3.6'}),
	# Enumerarea metadatelor si asteptarea comenzii raman impreuna pe lucrator.
	# Construirea randurilor native se intoarce pe UI, ca publicarea listei.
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
	# Stergerea fisierelor temporare nu cere widgeturi si nu intoarce o valoare folosita.
	Reteta("XStreamity", "Plugins.Extensions.XStreamity.vod", "XStreamity_Vod_Categories",
		pasi=("_safe_unlink",), fisiere=("vod.py",),
		amprente={"1c1abcfc41998dfb": "8353ba3c1507"}),
	# Numai inchiderile verificate ale alegerii sursei; sesiunea si ferestrele raman pe UI.
	Reteta("CiefpOscamEditor", "Plugins.Extensions.CiefpOscamEditor.plugin", "CiefpOscamEditorMain",
		pasi=("addFreeReader",), callbacks=("onSourceSelected",), fisiere=("plugin.py",),
		amprente={"6a9f1b61f48d0d8e": "5bfcfca48733"}),
	Reteta("CiefpOscamEditor", "Plugins.Extensions.CiefpOscamEditor.plugin", "CiefpOscamServerPreview",
		pasi=("addFreeReader",), callbacks=("onSourceSelected",), fisiere=("plugin.py",),
		amprente={"6a9f1b61f48d0d8e": "5bfcfca48733"}),
	# Contract public verificat: citiri HTTP si date Python; widgeturile trec prin proxy.
	Reteta("CiefpIPTVBouquets", "Plugins.Extensions.CiefpIPTVBouquets.plugin", "CiefpIPTV",
		pasi=("load_bouquets",), fisiere=("plugin.py",),
		amprente={"4b3cf4440bf66db8": "498b861d09c9"}),
	# CiefpSettingsStreamrelay 1.4 (d09a9fc24, pachetul din feedul extern, CFP0212A): conversia citeste tot lamedb-ul o
	# data pentru fiecare canal din buchete (30,6 s pe firul principal, 97300f2e, sf8008 0.8.0). Conversia si scrierea
	# buchetului pe lucrator; etichetele si intrebarea de repornire (session) raman pe firul principal.
	Reteta("CiefpSettingsStreamrelay", "Plugins.Extensions.CiefpSettingsStreamrelay.plugin", "StreamRelayConverter",
		pasi=("start_conversion",), ajutatoare=("convert_and_save", "get_channel_name_from_reference", "process_service_line"),
		fisiere=("plugin.py",), amprente={"10aedff770e4fe47": "1.4-d09a9fc24"}),
	# Ghidurile TV ale lui Ciefp facute dupa acelasi model (CFP0212A): la deschidere descarca XMLTV-ul si il parcurge
	# cautand canalul fiecarei emisiuni prin toata lista de canale (b5ef9e2a, CiefpTvProgramSK: 23,2 s pe firul principal,
	# vuduo4kse 0.8.0). Descarcarea si parcurgerea pe lucrator; listele (setList) si updateEPGAndPicon (sigla, ePicLoad)
	# raman pe firul principal, chemate prin ecranul inlocuitor.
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
	# Actualizarea listelor live: descarcarea si materializarea generatorului nu folosesc native.
	# loadLive si ceilalti pasi raman pe UI; nextJob ii cheama dupa sfarsitul descarcarii.
	Reteta("BouquetMakerXtream", "Plugins.Extensions.BouquetMakerXtream.update2", "BmxUpdate",
		pasi=("downloadXtreamLive",), fisiere=("update2.py", "globalfunctions.py"),
		amprente={"1ef87fb682e2fa5c": "1.82-cad9baaaf"}),
	# Diagnosticul 2.3: datele si istoricul pe lucrator; citirea serviciului nativ ramane pe UI.
	Reteta("E2Doctor", "Plugins.Extensions.E2Doctor.plugin", "E2DoctorDashboard",
		pasi=("scan",), fisiere=("plugin.py",),
		amprente={"3288e177742813ae": "2.3-b2e3c3e", "94fa1e3358b44b70": "2.3-b2e3c3e",
			"62e7663f351c34b7": "2.3-4bd2e8d", "e799bc072e668308": "2.3-4bd2e8d"},
		principal=(("plugin", "check_live_tuner"),)),
	# JediMakerXtream 6.32, 6.34 and 6.37; exact package bytes, including CRLF.
	# buildbouquet.py la fel in amandoua (in afara de pauza, 5 / 10 ms)
	Reteta("JediMakerXtream", "Plugins.Extensions.JediMakerXtream.buildbouquet", "JediMakerXtream_BuildBouquets",
		pasi=("downloadrytec", "downloadLive", "downloadVod", "downloadSeries", "downloadgetfile", "deleteBouquets",
			"buildBouquets", "process_category", "buildM3uBouquets", "m3u_process_category"),
		fisiere=("buildbouquet.py",) + _JMX_FISIERE,
		amprente={"9ed584f4a98f7bf6": "6.32", "6dfc44ddd30be3ff": "6.37"},
		principal=_JMX_PRINCIPAL),
	# actualizarea buchetelor (din meniu si automata, la ora aleasa: plugin.py o deschide singur)
	Reteta("JediMakerXtream", "Plugins.Extensions.JediMakerXtream.update", "JediMakerXtream_Update",
		pasi=("downloadrytec", "downloadLive", "downloadVod", "downloadSeries", "getM3uCategories", "downloadgetfile",
			"deleteBouquets", "buildBouquets", "process_category", "buildM3uBouquets", "m3u_process_category",
			"updateBouquetJsonFile"),
		fisiere=("update.py",) + _JMX_FISIERE,
		amprente={"29964ab32d8c04c7": "6.32", "5be22af592802934": "6.34", "7cc345ee041d946a": "6.37"},
		principal=_JMX_PRINCIPAL),
	# Bouquet Maker Xtream 1.82-20261108 (github.com/kiddac/Bouquet_Maker_Xtream, cad9baaaf): numai caile rulate in proba
	# de PC (xtream live si VOD, lista M3U externa), alese dupa graful apelurilor. Serialele (downloadXtreamSeries,
	# loadSeries, processSeriesChunk ... createSeriesBouquets), lista locala (parseLocal), finished, exit, start, nextJob,
	# _scheduleSeriesChunk si updateJson raman pe firul principal, ca in plugin. Ajutatoarele (parsarea M3U, XMLTV,
	# bouquets.tv grupat, clearCaches: trei os.system â€žecho N > /proc/sys/vm/drop_cachesâ€ť) ruleaza pe fir numai cand le
	# cheama un pas mutat; chemate din finished() sau din seriale raman pe firul principal, deci calea serialelor ramane
	# neschimbata.
	# Amprentele 1.82: 071d2b4026598f50 = fisierele cu capete de rand LF, cum le pune pe receptor installer.sh al autorului
	# si orice pachet (arhiva de la cad9baaaf); f96938ba9a3a231e = aceleasi fisiere cu CRLF, dintr-o copie git de pe
	# Windows (proba de PC). Pana pe 15.11.2026 era numai cea CRLF, deci pe receptor 1.82 ramanea neatins.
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
	# THAMER 7 Channels 2.0.0 (github.com/thamerrahem7-cyber/THAMER7, pachetul enigma2-plugin-extensions-thamer7channels,
	# THM0512A): Monitor.tick (eTimer la 60 s) cheama background_job la 10 minute dupa pornire, apoi la fiecare ora. Acolo
	# engine.auto_repair -> remap.build_plan compara numele fiecarei intrari de buchet fara serviciu in lamedb cu toate
	# serviciile de pe aceeasi pozitie (difflib, Python pur): cu lista NOVALER 31 SAT din Novaler Store (355 de astfel de
	# intrari) ~40 de minute pe firul principal pe Hi3798MV200, la fel pe orice imagine cu acelasi Python; paznicul oprea
	# interfata la 600 s (receptorul f638dfdb, 05.12.2026, de trei ori). Pasul intreg merge pe firul de lucru: citirea
	# listelor, planul, scrierea buchetelor si a copiilor. Legatura pluginului cu enigma2 (E2Hooks: reincarcarea listelor
	# prin eDVBDB, temporizatoarele, mesajele pe ecran, numele serviciilor, trimiterea prin twisted) si fetch_community
	# (twisted) raman pe firul principal; services_job (o metoda a monitorului) trece prin obiectul inlocuitor al lui
	# self, deci tot pe firul principal, ca in plugin. Exceptia pasului se scrie ca in tick, nu iese din ceasul nostru.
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
	"""Ecranul unui plugin care face lucru de procesor pe multe fire ale lui (sectiunea de la coada fisierului)."""

	def __init__(self, plugin, modul, clasa, porneste, lucru, procesor):
		self.plugin = plugin            # numele dosarului pluginului (jurnal)
		self.modul = modul              # modulul ecranului, numele intreg
		self.clasa = clasa
		self.porneste = porneste        # metoda de pe firul principal care pune tot lucrul in coada firelor
		self.lucru = lucru              # metoda unui lucru, pe un fir al pluginului: incepe dupa ce `porneste` s-a terminat
		self.procesor = procesor        # partea de procesor a unui lucru: plafonul si prioritatea mica


LIMITE = (
	# Bouquet Maker Xtream, siglele canalelor (Picons): buildPicons pune in ThreadPoolExecutor cate un fetch_url pe sigla;
	# fetch_url descarca si cheama makePicon (PIL: deschidere, convert, thumbnail, PNG). Aceeasi forma in toate versiunile
	# vazute (1.79, 1.81, sursa veche); legarea se face dupa forma, nu dupa amprenta.
	LimitaFire("BouquetMakerXtream", "Plugins.Extensions.BouquetMakerXtream.downloadpicons", "BmxDownloadPicons",
		porneste="buildPicons", lucru="fetch_url", procesor="makePicon"),
)

# Numai functii fara argumente, rezultat sau API grafic, verificate separat de retetele ecranelor.
# Amprenta codului ignora numarul randului si calea, nu operatiile, constantele sau versiunea Python.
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
	"""O operatiune de intretinere: un lucrator si cel mult o cerere suplimentara."""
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

_activ = [True]                 # False dupa o greseala a stratului nostru: pana la repornirea interfetei, nimic mutat
# plugin -> _Lucrator-ul care a pornit ultimul pas: un singur fir viu pe plugin (ecranele lui impart variabilele
# modulelor si bouquets.tv; un ecran inchis cu EXIT in mijlocul unui pas isi termina pasul cat altul se deschide)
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


_gil = {"pasi": 0, "vechi": None}     # pasii care ruleaza acum (toate pluginurile) si intervalul GIL de dinainte


def _incepePas():
	"""Pe firul principal, la pornirea unui pas: primul pas coboara intervalul de predare a GIL-ului."""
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
	"""Pe firul principal, dupa un pas: ultimul pune intervalul la loc."""
	_gil["pasi"] = max(0, _gil["pasi"] - 1)
	if _gil["pasi"] == 0 and _gil["vechi"] is not None:
		try:
			sys.setswitchinterval(_gil["vechi"])
		except Exception:
			pass
		_gil["vechi"] = None
_legate = {}                    # (modul, clasa) -> versiunea, sau None (neverificata / refuzata)
_local = threading.local()      # .lucru: _Lucrator al pasului care ruleaza pe acest fir


class _Oprit(BaseException):
	"""Ecranul s-a inchis cat rula pasul: ce mai cere pasul de la ecran se opreste aici."""


def _lucruCurent():
	return getattr(_local, "lucru", None)


def _pePrincipal():
	return threading.get_ident() == threading.main_thread().ident


def _cuImporturiPrincipale(original, lucrator):
	"""Importurile native declarate de reteta se rezolva pe interfata."""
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


# ---------------------------------------------------------------- amprenta si verificarea codului

def amprenta(dosar, fisiere):
	"""Primele 16 cifre sha256 peste (nume, continut) ale fisierelor, in ordine; None daca lipseste unul."""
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
	"""Numele globale si atributele folosite de un cod, cu functiile lui interioare."""
	nume = set(cod.co_names)
	if adancime > 0:
		for c in cod.co_consts:
			if hasattr(c, "co_names"):
				nume |= _numeCod(c, adancime - 1)
	return nume


def verificaPasi(clasa, pasi):
	"""Lista problemelor (gol = bine): fiecare pas e o functie a clasei si nu foloseste nimic din INTERZISE."""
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


# ---------------------------------------------------------------- legarea

_LIPSA = object()


def _prinsa(orig, text):
	"""Pasul pe care pluginul il cheama intr-un try/except care numai scrie: pe firul de lucru il prindem la fel."""
	def prinsa(self, *a, **k):
		try:
			return orig(self, *a, **k)
		except Exception as e:      # _Oprit (ecranul inchis) e BaseException: trece mai departe, ca pana acum
			print(text % e)
	prinsa.__name__ = getattr(orig, "__name__", "pas")
	prinsa.__doc__ = getattr(orig, "__doc__", None)
	return prinsa


# Contract verificat pe octetii pachetului 1.0.64.3. Nicio sursa a extensiei nu
# este distribuita aici: functiile instalate sunt executate numai in memorie.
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
	"""Numai pe UI. Niciun obiect nativ nu paraseste registrul local de piste."""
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
			# Se conserva prezenta atributelor, inclusiv valoarea None/0.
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
	# Singurul import relativ al helperului este un parser pur verificat. Nu
	# importam modulul complet al extensiei pe lucrator si nu-i mutam globalele.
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
	"""Un generator UI, un lucrator fizic si o cerere de pe lucratorul extensiei."""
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
		# stop() poate fi chiar in prefixul/sufixul generatorului curent.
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
		# Apelantii instalati sunt convertiti in generatoare. Un apelant extern
		# necunoscut isi pastreaza contractul sincron, fara presupuneri noi.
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
					# Refuzul nativ este recuperabil; nu executam I/O pe UI.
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
	"""Verifica octetii SI functiile incarcate inaintea oricarei adaptari."""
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
	# Un singleton deja creat pastreaza metoda bound in eTimer.callback.
	# Schimbarea clasei singure nu inlocuieste acel callback vechi.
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
	"""Leaga reteta de modulul importat. -> versiunea legata, sau None (pluginul ramane cum e)."""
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
			if orig is _LIPSA:          # metoda mostenita: scoatem inlocuirea, ramane cea a clasei de baza
				delattr(obiect, nume)
			else:
				setattr(obiect, nume, orig)
		_jurnal("%s %s %s: legarea a cazut (%r); ramane cum e" % (reteta.plugin, versiune, reteta.clasa, e))
		return None
	_legate[cheie] = versiune
	_jurnal("%s %s: pasii grei ai %s merg pe un fir de lucru" % (reteta.plugin, versiune, reteta.clasa))
	return versiune


def _dupaImport(nume, modul):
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
	"""Lista afisata poate fi cea veche cat se citeste cea noua. OK asteapta publicarea, EXIT ramane disponibil."""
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


class _Incarcator(object):
	"""Incarcatorul adevarat al modulului, plus legarea dupa ce modulul s-a executat."""

	def __init__(self, incarcator, nume):
		self._incarcator = incarcator
		self._nume = nume

	def create_module(self, spec):
		return self._incarcator.create_module(spec)

	def exec_module(self, modul):
		self._incarcator.exec_module(modul)
		_dupaImport(self._nume, modul)

	def __getattr__(self, nume):
		return getattr(self._incarcator, nume)


class _Cautator(object):
	"""In sys.meta_path: pentru modulele din RETETE ia specificatia de la ceilalti cautatori si ii pune _Incarcator."""

	def __init__(self):
		self.nume = frozenset([_ET_MODUL, 'Plugins.Extensions.DreamExplorer.plugin', 'ssl', 'Plugins.Extensions.MultiBootSelector.plugin', 'Plugins.Extensions.TiviMateE2.ui_preload', 'Plugins.Extensions.TiviMateE2.storage', 'Plugins.Extensions.UltraStalker.log', 'Plugins.Extensions.E2iPTVLab.screen2', 'Plugins.Extensions.NeoRadio.plugin', 'Plugins.Extensions.LinuxsatPanel.plugin', 'Components.Renderer.g17RefTV', 'Plugins.Extensions.UltraStalker.ui_screens_home', 'Plugins.Extensions.YouTube.compat', 'Plugins.Extensions.GTIPTVPlayerPro.opaque_row_art', 'Plugins.Extensions.GTIPTVPlayerPro.native_live_category_list', 'Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer', 'Plugins.Extensions.MOHBoot.ui'] + [r.modul for r in RETETE] + [l.modul for l in LIMITE] + list(FUNCTII_IO) + list(DOWNLOAD_MODULE) + list(FUNCTII_DATE) + list(ICON_MODULE))

	def find_spec(self, nume, cale=None, tinta=None):
		if nume not in self.nume or getattr(_local, "caut", False):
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
	"""Din PluginComponent.readPluginList; de cate ori e chemat, o singura data. Nu arunca."""
	try:
		from Components import HdsTermenPluginuri
		HdsTermenPluginuri.instaleaza()
	except Exception as e:
		_jurnal('termenele de retea: %s' % type(e).__name__)
	try:
		if _cautator[0] is None:
			_cautator[0] = _Cautator()
			sys.meta_path.insert(0, _cautator[0])
		for nume in [_ET_MODUL, 'Plugins.Extensions.DreamExplorer.plugin', 'Plugins.Extensions.MultiBootSelector.plugin', 'Plugins.Extensions.TiviMateE2.ui_preload', 'Plugins.Extensions.TiviMateE2.storage', 'Plugins.Extensions.UltraStalker.log', 'Plugins.Extensions.E2iPTVLab.screen2', 'Plugins.Extensions.NeoRadio.plugin', 'Plugins.Extensions.LinuxsatPanel.plugin', 'Components.Renderer.g17RefTV', 'Plugins.Extensions.UltraStalker.ui_screens_home', 'Plugins.Extensions.YouTube.compat', 'Plugins.Extensions.GTIPTVPlayerPro.opaque_row_art', 'Plugins.Extensions.GTIPTVPlayerPro.native_live_category_list', 'Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer', 'Plugins.Extensions.MOHBoot.ui'] + [r.modul for r in RETETE] + [l.modul for l in LIMITE] + list(FUNCTII_IO) + list(DOWNLOAD_MODULE) + list(FUNCTII_DATE) + list(ICON_MODULE):
			m = sys.modules.get(nume)
			if m is not None:
				_dupaImport(nume, m)
	except Exception as e:
		_jurnal("instalarea: %r" % (e,))


# ---------------------------------------------------------------- firul de lucru

def _pePrincipalSiAsteapta(functie):
	"""Functia unui modul care atinge eDVBDB: de pe firul de lucru ruleaza pe firul principal si se asteapta."""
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
	"""Confirma tinta pe UI inainte de coada; metoda originala lucreaza cu o fotografie."""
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
		# Pastreaza inclusiv eroarea sincrona a unei selectii fara nume.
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
		if lucru is not None:       # chemat cu ecranul adevarat de pe firul de lucru: ramane pe el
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
	"""(ceasul, legatura): legatura trebuie tinuta cat ceasul (fara ea, connect se desface)."""
	from enigma import eTimer
	t = eTimer()
	try:
		legatura = t.timeout.connect(functie)
	except AttributeError:
		t.callback.append(functie)
		legatura = None
	return t, legatura


class _Pas(object):
	"""Un pas din reteta luat prin _EcranFir (de pilda dat lui nextjob): pe firul principal porneste pasul pe firul de
	lucru, pe firul de lucru ruleaza pe loc."""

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
		return self._orig(l.proxy, *a, **k)     # un fir pornit chiar de pas: tot prin â€žselfâ€ť-ul inlocuitor


class _PeFirulPrincipal(object):
	"""Un obiect al firului principal (o componenta a ecranului, sesiunea) vazut de pe firul de lucru."""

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
	"""â€žselfâ€ť-ul pasilor mutati: datele ecranului direct, tot ce atinge interfata pe firul principal."""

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
	"""Pasii unui ecran pe firul de lucru: unul odata, cu coada spre firul principal."""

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
		self.coada = deque()        # (functie, a, k, eveniment sau None, cutie)
		self.laSfarsit = []         # nextjob/nextJob ale pasului de acum
		self.amanate = []           # intrari venite cat rula un pas
		self.inchis = False
		self.ceas, self.legatura = _faCeas(self._pompa)
		self.pasi = 0
		self.timpFir = 0.0
		self.celMaiLung = (0.0, "")
		self.inceput = 0.0
		self.numePas = ""
		self._generatiePas = None
		onClose = getattr(ecran, "onClose", None)
		if onClose is not None:
			onClose.append(self._laInchidere)

	# -- pe firul principal
	def _altViu(self):
		"""True cat un pas al altui ecran al aceluiasi plugin inca ruleaza pe firul lui."""
		alt = _firePlugin.get(self.reteta.plugin)
		return alt is not None and alt is not self and alt.fir is not None and alt.fir.is_alive()

	def cere(self, nume, orig, a, k):
		if self.inchis:
			if getattr(self.reteta, 'temporar', None):
				_cereStergereTemporare((_temporarulPasului(self.reteta, a, k),))
			return None
		if self.fir is not None or self._altViu():
			if nume in self.reteta.reunite:
				return None
			self.amanate.append((nume, orig, a, k))
			if self.fir is None:        # asteapta firul celuilalt ecran: pompa se uita la el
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
			_incepePas()
			try:
				self.ceas.start(PAS_POMPA_MS, False)
				fir.start()
			except Exception:
				self.ceas.stop()
				_terminaPas()
				raise
		except Exception as e:      # inainte sa ruleze ceva din pas: pasul pe firul principal, ca in plugin
			self.fir = None
			if getattr(self.reteta, 'generatie', None):
				self._generatiePas = None
				_cereStergereTemporare((_temporarulPasului(self.reteta, a, k),))
				self.ecran.loadDefaultImage()
				return None
			_opreste("firul de lucru nu porneste (%r)" % (e,))
			return orig(self.ecran, *a, **k)
		return None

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
		self._goleste()
		fir = self.fir
		if fir is None:                 # niciun pas al nostru: poate asteptam firul altui ecran al pluginului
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
		if getattr(self.reteta, 'temporar', None):
			_cereStergereTemporare([_temporarulPasului(self.reteta, a, k) for _n, _f, a, k in self.amanate])
		self.amanate = []
		self.laSfarsit = []
		if self.pasi or self.fir is not None:
			_jurnal("%s inchis: %d pasi pe firul de lucru, %.1f s, cel mai lung %s %.1f s%s"
				% (self.reteta.clasa, self.pasi, self.timpFir, self.celMaiLung[1], self.celMaiLung[0],
				", un pas inca lucreaza" if self.fir is not None else ""))

	# -- pe firul de lucru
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
		# firul de lucru, sau un fir pornit chiar de pas (ThreadPool): tot pe firul principal
		self.verificaInchis()
		if not asteapta:
			self.coada.append((functie, a, k, None, [None, None]))
			return None
		ev = threading.Event()
		cutie = [None, None]
		self.coada.append((functie, a, k, ev, cutie))
		while not ev.wait(ASTEPTARE_PAS_S):
			if self.fir is None:    # un fir ramas dupa sfarsitul pasului: nimeni nu mai goleste coada
				return None
		self.verificaInchis()
		if cutie[1] is not None:
			raise cutie[1]
		return cutie[0]

	def laSfarsitulPasului(self, functie, a, k):
		self.verificaInchis()
		self.laSfarsit.append((functie, a, k))


# ---------------------------------------------------------------- firele de procesor ale pluginurilor (LIMITE, 0.7.8)
#
# De ce: Bouquet Maker Xtream face siglele canalelor cu un ThreadPoolExecutor de cfg.max_threads fire (din fabrica 20), cate
# un lucru pe sigla: descarcarea, apoi PIL (convert, thumbnail, paste) si scrierea PNG (zlib). PIL si zlib lasa lacatul
# Python, deci toate firele lucreaza deodata, cu aceeasi prioritate ca firul interfetei. Pe un receptor cu 2 nuclee (Vu+ Solo
# SE, 12 000 de sigle, pachetul de jurnale 2083) 20 de fire gata de rulare au lasat firului principal ~1/10 dintr-un nucleu
# peste o ora: orice lucru de cateva secunde de pe el (o pagina web, bucla de mai jos) a trecut de pragul paznicului (fara
# bataie 129 s, 20 de fire in PIL, firul principal in lucru, nu blocat). In plus buildPicons face pe firul principal cate un
# submit pentru fiecare sigla, cu firele deja pornite alaturi: 60,8 s si 34,1 s acolo.
#
# Cum (pluginul ramane al lui; nimic nu se muta intre fire, deci legarea se face dupa forma clasei, pe orice versiune):
#   - `procesor` (makePicon): cel mult limitaProcesor() fire odata in tot procesul (numarul de nuclee, cel mult
#     LIMITA_PROCESOR_MAX); celelalte asteapta adormite, cu sigla descarcata (fara procesor si fara lacatul Python). Locul se
#     elibereaza si la exceptie. O chemare de pe firul principal trece direct, fara asteptare.
#   - firele care intra in `procesor` primesc prioritatea NICE_SIGLE (o data pe fir; numai firele pluginului): cand firul
#     interfetei cere procesorul, il primeste.
#   - `lucru` (fetch_url) incepe pe firele pluginului numai dupa ce `porneste` (buildPicons) s-a terminat, deci bucla de
#     submit de pe firul principal merge fara fire care lucreaza alaturi; cel mult ASTEPTARE_PORNIRE_S.
#   - jurnal: un rand la legare (versiunea, amprenta fisierului, plafonul), un rand la fiecare `porneste` (cat a tinut).
# Ce se pierde: cfg.max_threads al pluginului nu mai hotaraste cate sigle se prelucreaza deodata (hotaraste tot cate se
# descarca deodata); siglele nu se fac mai repede cu mai multe fire decat nuclee, deci timpul total ramane cam acelasi.

LIMITA_PROCESOR = 0             # 0 = numarul de nuclee (cel mult LIMITA_PROCESOR_MAX); altfel numarul dat
LIMITA_PROCESOR_MAX = 4
NICE_SIGLE = 10                 # prioritatea firelor care fac siglele (0 = neschimbata)
ASTEPTARE_PORNIRE_S = 300.0     # cat asteapta un lucru sfarsitul lui `porneste`, cel mult

_limitate = {}                  # (modul, clasa) -> True (legata) sau None (forma necunoscuta)
_plafon = {"sem": None, "n": 0}


def limitaProcesor():
	"""Cate fire ale pluginurilor pot face lucru de procesor odata."""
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
	"""Prioritatea mai mica a firului de acum, o data pe fir. Nu arunca."""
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
	"""Lista problemelor (gol = bine): cele trei metode sunt functii ale clasei."""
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
	"""Leaga limita de modulul importat. -> True, sau None (pluginul ramane cum e)."""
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
	_semafor()                  # facut aici, pe firul care importa, nu de doua fire deodata la primul lucru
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
