# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCautaSetari - "Search settings": search in the entire receiver menu, like on Android phones. You type a few letters
# and the menus, screens, and setting rows that have them in the name appear, with their location in the menu and
# current value; OK opens the screen with the cursor on the found row. The TV screen is Screens/HdsCautaSetari.py, the
# web pair HdsWebControl/cauta_setari_web.py (/search-settings); both use the index here.
#
# INDEX is made from image files, with the same rules as the TV:
# - data/menu.xml: every <menu> and <item> that Screens/Menu.py shows now (level= vs
#   config.usage.setup_level, requires= from SystemInfo, with "!", order by weight), with the path from the first level, and
#   extensions attached to a menu (PluginComponent.getPluginsForMenu, like Menu.__init__);
# - data/setup.xml: rows of <setup id="..."/> screens that a visible entry leads to, with the rules of
#   Screens/Setup.addItems (level=, requires= without "!", conditional=, ConfigNothing rows or rows without settings skipped);
# - our screens with custom rows (not from setup.xml): REGISTRY below, on the entryID of the entry that opens the screen
#   (row text on screen, config setting, search words); an extension can register its rows with inregistreaza(). Rows of
#   a hidden entry (requires=, level=) do not enter the index. The texts are those on the screen,
# translated into the menu language. The search runs on the translated text, on the text written in the file, and on the
# Romanian translation, without diacritics and without capitals ("setari" and "SETARI" find "Setări"). Each searched
# word must be somewhere in the title, in the path, or in the search and description words, and at least one outside
# the path; the title carries the most weight.
# A settings screen to which two entries lead (avsetup, usage) has the rows under both; in the results, the path
# that fits better remains.
#
# TV/web paths prepare XML on the common worker and receive a full index on the UI; the index() API remains synchronous.
# The index is rebuilt only when the language, level, menu.xml / setup.xml, the
# SystemInfo from requires=, the result of a conditional=, or registered rows change; current values are read upon
# display, only for shown results. The value is shown only for simple settings (Yes / No, choices, numbers, sliders),
# never for texts (passwords, keys, addresses). Conditional= is evaluated without eval: only config settings, written
# values, comparisons, and / or / not (ast); what cannot be evaluated shows the row, like Setup.conditieAdevarata.
#
# Opening (deschide()): a menu opens as a submenu (Screens/Menu.Menu); an entry like in Menu.runScreen / openSetup,
# with arguments read with ast.literal_eval; a settings row opens its screen and moves the cursor to the row (after
# the setting, then after the row text). Entries <code>, receiver shutdown and reboot, and extensions are not
# started from search: their menu is opened with the cursor on them, and OK remains the user's. On closing, settings
# are saved when a menu above has flushConfigOnClose, as when closing the menu.
#
# The file imports nothing from enigma2 on loading: it is used by the screen, web interface, and PC tests.

import ast
from functools import lru_cache
import functools
import os
import re
import sys
from time import monotonic
import unicodedata
import xml.etree.ElementTree as ET

CALE_MENIU = None          # probes put a menu.xml here; on receiver resolveFilename(SCOPE_SKIN, "menu.xml")
CALE_SETUP = None          # same for setup.xml; on receiver ${datadir}/enigma2/setup.xml
CALE_PLUGINURI = None
# Screen and row limits follow the existing web contract.
MAX_PLUGINURI = 60
MAX_RANDURI_PLUGIN = 80
MAX_XML_PLUGIN = 512 * 1024
MAX_XML_TOTAL_PLUGIN = 2 * 1024 * 1024
MAX_NODURI_PLUGIN = 8192
MAX_DOSARE_PLUGIN = 2048
_NUME_PLUGIN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]{0,59}$")
_PARTE_PLUGIN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\[(?:[0-9]{1,3}|'[A-Za-z0-9_]{1,40}'|\"[A-Za-z0-9_]{1,40}\")\])*$")
ID_PROPRIU = "hds_cauta_setari"    # search screen entry: it does not find itself among all
# entries that open the search screen (the first in Settings and the one in the main menu): none are found
ID_PROPRII = frozenset((ID_PROPRIU, "hds_cauta_setari_principal"))
MAX_REZULTATE = 60
MAX_ADANCIME = 6
MAX_TEXT = 60              # how much is taken from a searched text (keyboard, web)
MAX_VALOARE = 40
SEPARATOR = " › "     # "Settings › Sound and subtitles"; the sign is in HDSatelit fonts
SIMPLE = ("bool", "alegere", "numar", "glisor", "cifre")
# screens that stop or restart the receiver (Screens/Standby.py): as in meniu_web.UNOPENED
OPRIRI = frozenset((("Standby", "Standby"), ("Standby", "TryQuitMainloop")))


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


# Rows of our screens that are not in setup.xml: entryID of the entry from menu.xml -> (row text, exactly as the screen
# writes it via _(), config setting or "", search words or ""). Text must remain the same as the one in the screen:
# the row is found by it when the setting is missing (test_cauta_setari_024 test reads the screens).
REGISTRU = {
	"hds_piste_limbi": (       # Screens/HdsPisteLimbi.py
		(N_("Sunet, prima alegere"), "config.hds_piste.audio1", N_("limba sunetului")),
		(N_("Sunet, a doua alegere"), "config.hds_piste.audio2", ""),
		(N_("Sunet, a treia alegere"), "config.hds_piste.audio3", ""),
		(N_("Fără subtitrări niciodată"), "config.hds_piste.fara_subtitrari", ""),
		(N_("Subtitrare, prima alegere"), "config.hds_piste.sub1", N_("limba subtitrării")),
		(N_("Subtitrare, a doua alegere"), "config.hds_piste.sub2", ""),
		(N_("Subtitrare, a treia alegere"), "config.hds_piste.sub3", ""),
		(N_("Tradu automat din orice subtitrare disponibilă"), "config.hds_piste.tradu_orice", ""),
	),
	"hds_subtitrari_aspect": (     # Screens/HdsSubtitrariAspect.py
		(N_("Stil gata făcut"), "", ""),
		(N_("Fontul"), "config.subtitles.hds_stil_font", ""),
		(N_("Grosimea literelor"), "config.subtitles.hds_grosime", ""),
		(N_("Mărimea literelor"), "config.subtitles.hds_marime", ""),
		(N_("Culoarea literelor"), "config.subtitles.hds_culoare", ""),
		(N_("Conturul literelor"), "config.subtitles.hds_contur", ""),
		(N_("Umbră sub litere"), "config.subtitles.hds_umbra", ""),
		(N_("Fundal în spatele rândurilor"), "config.subtitles.hds_fundal", ""),
		(N_("Înălțimea față de marginea de jos"), "config.subtitles.hds_jos", ""),
		(N_("Distanța dintre rânduri"), "config.subtitles.hds_spatiere", ""),
		(N_("Mărirea subtitrărilor DVB"), "config.subtitles.hds_marire_dvb", ""),
	),
	"hds_traducere_subtitrari": (      # Screens/HdsTraducereSubtitrari.py
		(N_("Serviciul"), "config.hds_traducere.serviciu", ""),
		(N_("Limba traducerii"), "config.hds_traducere.limba", ""),
		(N_("Afișarea"), "config.hds_traducere.afisare", ""),
		(N_("Imaginea și traducerea"), "config.hds_traducere.sincron", ""),
		(N_("Subtitrările live și din vorbire"), "config.hds_traducere.ritm", ""),
		(N_("Traducerea care întârzie"), "config.hds_traducere.tarziu", ""),
		(N_("Timpul de citire"), "config.hds_traducere.citire", ""),
		(N_("Și subtitrările DVB (imagini)"), "config.hds_traducere.dvb", ""),
		(N_("Subtitrarea scrisă în imagine"), "config.hds_traducere.din_imagine", ""),
		(N_("Tradu bara de jos"), "config.hds_traducere.bara", ""),
		(N_("Tradu EPG"), "config.hds_traducere.epg", ""),
		(N_("Tradu titlurile din lista de canale"), "config.hds_traducere.epg_lista", ""),
		(N_("Limba titlurilor din ghid"), "config.hds_traducere.epg_titluri", ""),
		(N_("Limba titlurilor pe un satelit"), "config.hds_traducere.epg_titluri_sateliti", ""),
		(N_("Limba din ghid care rămâne netradusă"), "config.hds_traducere.epg_pastrata", ""),
		(N_("Tradu teletextul"), "config.hds_traducere.teletext", ""),
		(N_("Teletextul tradus"), "config.hds_traducere.teletext_mod", ""),
		(N_("Tradu HbbTV"), "config.hds_traducere.hbbtv", ""),
		(N_("Cheia de traducere, de pe telefon"), "", N_("cheie traducere api key Gemini Groq DeepL OpenAI")),
	),
	"hds_ecran_radio": (       # Screens/HdsEcranRadio.py, texts from Components/HdsRadioSetari.LABELS
		(N_("Ecranul radio pe tot ecranul"), "config.hds_radio.ecran", ""),
		(N_("Vizualizatorul"), "config.hds_radio.vizualizator", ""),
		(N_("Culorile"), "config.hds_radio.culori", ""),
		(N_("Numărul de bare"), "config.hds_radio.bare", ""),
		(N_("Fluiditatea"), "config.hds_radio.cadre", ""),
		(N_("Ecranul de odihnă"), "config.hds_radio.odihna", ""),
		(N_("Emisiunile următoare"), "config.hds_radio.epg", ""),
		(N_("Bara la schimbarea postului"), "config.hds_radio.bara_la_zap", ""),
	),
	"hds_paznic": (        # Screens/HdsPaznic.py
		(N_("Repornește interfața când nu mai răspunde"), "config.hds_paznic.interfata", ""),
		(N_("Așteaptă înainte de repornire"), "config.hds_paznic.asteptare", ""),
		(N_("Eliberează memoria decodorului în standby"), "config.hds_paznic.repornire_noapte", ""),
		(N_("Repornește forțat când oprirea se agață"), "config.hds_paznic.repornire_fortata",
			N_("repornire agățată oprire blocată multiboot priză")),
	),
	"hds_procesor": (      # Screens/HdsProcesor.py
		(N_("Modul de lucru"), "config.hds_procesor.mod", ""),
	),
	"hds_webcontrol_setup": (      # Screens/HdsWebControlSetup.py
		(N_("Enable the web interface"), "config.plugins.hdswebcontrol.activ", ""),
		(N_("Port TCP"), "config.plugins.hdswebcontrol.port", ""),
		(N_("Aplicații de telefon"), "config.plugins.hdswebcontrol.aplicatii",
			N_("parolă aplicații telefon telecomandă")),
		(N_("Acces din afara casei"), "config.plugins.hdswebcontrol.aplicatii_afara",
			N_("internet router port parolă aplicații telefon")),
		(N_("Actualizarea imaginii pe prima pagină web"), "config.plugins.hdswebcontrol.captura_interval",
			N_("captură ecran secunde reîmprospătare")),
	),
	"time_setup": (        # Screens/Time.py
		(N_("Fus orar"), "config.timezone.val", ""),
		(N_("Fus orar după internet"), "config.timezone.automat", N_("fus orar automat țară")),
		(N_("De unde se ia ora"), "config.hds_time.sync_mode", ""),
		(N_("Server NTP"), "config.hds_time.ntp_server", ""),
	),
	"hds_antena_locul": (  # Screens/HdsLocul.py
		(N_("Alege țara și orașul"), "config.hds_locul.oras", N_("oraș țară")),
		(N_("Scrie coordonatele"), "config.hds_locul.lat", N_("latitudine longitudine coordonate")),
	),
	"hds_navigator_setari": (      # Screens/HdsNavigatorWeb.py, texts in Plugins/Extensions/HdsNavigator/setari.py
		(N_("Pagina de pornire"), "config.plugins.hdsnavigator.pagina_pornire", ""),
		(N_("Mărirea paginii"), "config.plugins.hdsnavigator.marire", ""),
		(N_("Mărimea minimă a literelor"), "config.plugins.hdsnavigator.font_minim", ""),
		(N_("Desenul paginii"), "config.plugins.hdsnavigator.desen", ""),
		(N_("Televizorul pentru YouTube"), "config.plugins.hdsnavigator.agent_tv", ""),   # 0.7.5, APL
		(N_("Chenarul pe selecție"), "config.plugins.hdsnavigator.chenar", ""),
		# 0.2.7: border style; on screen only with border on (speed only with pulse on)
		(N_("Culoarea chenarului"), "config.plugins.hdsnavigator.chenar_culoare", ""),
		(N_("Forma chenarului"), "config.plugins.hdsnavigator.chenar_forma", ""),
		(N_("Grosimea chenarului"), "config.plugins.hdsnavigator.chenar_grosime", ""),
		(N_("Chenarul pulsează"), "config.plugins.hdsnavigator.chenar_puls", ""),
		(N_("Viteza pulsului"), "config.plugins.hdsnavigator.chenar_viteza", ""),
		# 0.2.8: main HbbTV setting (off, nothing HbbTV starts anymore)
		(N_("HbbTV (aplicațiile canalelor)"), "config.plugins.hdsnavigator.hbbtv", ""),
		(N_("Semnul roșu HbbTV în bară"), "config.plugins.hdsnavigator.hbbtv_semn", ""),
		# 0.2.8: automatic startup of HbbTV applications, off by default
		(N_("Pornirea automată a aplicațiilor HbbTV"), "config.plugins.hdsnavigator.hbbtv_autostart", ""),
		# Clear HbbTV: drawing at full size, off by default; on screen only with HbbTV on
		(N_("HbbTV clar"), "config.plugins.hdsnavigator.hbbtv_clar", N_("claritate pixelat")),
		(N_("Șterge datele HbbTV"), "", ""),
	),
	"video_setup": (       # Screens/VideoSetup.py: rows are not config settings, they are found by text
		(N_("Resolution"), "", ""),
		(N_("Frecvență"), "", ""),
		(N_("Culorile pe HDMI"), "", ""),
		(N_("Imaginea 4:3"), "", ""),
		(N_("La schimbarea canalului"), "", ""),
	),
}

# Search words for menu entries that are often searched by a name other than the one in the menu (entryID -> words).
CUVINTE = {
	"hds_afisaj": N_("afisaj lcd display front luminozitate brightness"),
	"hds_numai_lumina": N_("afisaj lcd display front luminozitate brightness"),
	"hds_ceas_ecran": N_("ceas clock ساعة oră 12 24"),
	"hds_scanare": N_("căutare canale noi"),
	"hds_antena_rotire": N_("motor DiSEqC USALS"),
	"hds_ipv6": N_("adresa IPv6 odhcp6c DHCPv6"),
	"hds_samba": N_("Samba SMB partajare dosare rețea Windows Explorer NAS"),
	# Network places (Media and the copy from Network & internet): mounts searched by the name from other images
	"hds_locuri_retea": N_("montare mount SMB CIFS NFS NAS Windows dosar partajat"),
	"hds_retea_locuri_retea": N_("montare mount SMB CIFS NFS NAS Windows dosar partajat"),
	"hds_antena_locul": N_("oraș țară latitudine longitudine coordonate USALS motor"),
	"audio_setup": N_("sunet AC3 DTS 5.1"),
	"time_setup": N_("ceas oră"),
	"network_setup": N_("rețea internet IP DHCP"),
	"language_setup": N_("limba meniului"),
	"parental_setup": N_("PIN copii"),
	"hds_software_update": N_("versiune nouă"),
	"hds_imagine_online": N_("versiune nouă"),
	"hds_actualizari": N_("actualizări pachete update opkg"),
	"factory_reset": N_("fabrică"),
	"hds_webcontrol_setup": N_("interfața web telefon"),
	"cam_setup": N_("card decriptare"),
	"hds_culegere_canale": N_("culegere canal cu canal"),     # old name of "Detailed scan"
	# 0.2.6: entries of former image extensions
	"media_player": N_("filme muzică video fișiere stick USB"),
	"hds_poze": N_("imagini fotografii JPG prezentare"),
	"hds_skin_setari": N_("culori paletă temă aspect"),
	# 0.2.6: web browser
	"hds_navigator_web": N_("internet pagini site browser"),
	# 0.3.2: subtitle downloading (in image, Components/HdsSubtitrariInternet; no longer a separate plugin)
	"hds_descarcare_subtitrari": N_("subtitrări internet OpenSubtitles subs.ro SubDL conturi chei"),
	# 0.8.0 FX3: HDMI-CEC searched under its own name and the TV makers' names for it; the receiver password searched
	# by the services it protects ("FTP", "root"). Brand and protocol names only, the same in every language.
	"hds_standby_tv": N_("HDMI-CEC CEC Anynet+ SIMPLINK BRAVIA Sync VIERA Link EasyLink"),
	"hds_acces_ssh": N_("FTP Telnet SSH SFTP root"),
}

# Keep common spellings across languages without outranking actual menu titles.
NUME_ALTERNATIVE = {
	"hds_servere_media": ("Jellyfin",),        # the server on the receiver; the servers of the house are in "Movies and series"
	"hds_recovery": ("Recovery", "Recovery mode", "Bootloader", "ريكفري", "ريكوفري"),
	"return_to_flash": ("MultiBoot", "Multi Boot", "Pornire multiplă", "ملتبوت", "ملتيبوت", "مالتي بوت",
		"Recovery", "ريكفري", "ريكوفري",
		# AS777 (Qviart Dual): the way back to Android of the box was looked for by its name
		"Android", "أندرويد", "اندرويد"),
	# LOT22122 (AS424, AS477, AS673): people look for the clock by the name of the plugin that does the same on other images
	"hds_ceas_ecran": ("Permanent Clock", "PermanentClock", "ClockPermanent", "Ceas permanent"),
}

# LOT22127 (FAK1612K, AS1055; AS1365): the name people type for a screen, in the languages of the testers. It counts as a
# title of the entry, so the screen comes before the settings that only mention the word.
TITLURI_CAUTATE = {
	"hds_fisiere": ("File manager", "مدير الملفات", "نقل ملفات", "copiere pe USB"),
	"hds_copie_setari": ("Backup", "Copie de siguranță", "Sauvegarde", "Copia de seguridad", "Cópia de segurança", "Sicherung",
		"Kopia zapasowa", "Biztonsági mentés", "Yedek", "Резервная копия", "Резервна копія", "Αντίγραφο ασφαλείας",
		"نسخ احتياطي", "نسخة احتياطية", "النسخ الاحتياطي"),
	"hds_copie_imagine": ("Backup", "Copie de siguranță", "Sauvegarde", "Copia de seguridad", "Cópia de segurança", "Sicherung",
		"Kopia zapasowa", "Biztonsági mentés", "Yedek", "Резервная копия", "Резервна копія", "Αντίγραφο ασφαλείας",
		"نسخ احتياطي", "نسخة احتياطية", "النسخ الاحتياطي"),
	"hds_taste_rapide": ("Quick button", "QuickButton", "Hotkey", "Red button", "Remote buttons", "Bouton rouge", "Touches de la télécommande",
		"Tastele telecomenzii", "زر أحمر", "الزر الأحمر", "أزرار الريموت"),
	# RPC2312B: what people typed or asked for (AS1407, AS1418, AS1449: the theme; AS1230: the access module; AS1319: the CI module;
	# AS810, AS811: the motor; AS1423, AS1511, AS1558: the subtitles in their language) and found only settings that mention the word
	"skin_setup": ("Skin", "Change skin", "Change theme", "Changer le skin", "Changer le thème", "Schimbă skinul", "Schimbă tema",
		"سكن", "سكين", "سكنات", "جلد", "ثيم", "ثيمات", "تغيير السكن", "تغيير الثيم"),
	"cam_setup": ("SoftCam", "CAM", "OSCam", "NCam", "Emu", "سوفتكام", "سوفت كام", "أوسكام", "نكام", "إيمو"),
	"ci_setup": ("High bitrate", "CI+"),
	"hds_antena_rotire": ("Motor", "Rotor", "USALS", "DiSEqC 1.2", "Rotate dish", "Move dish", "Moteur", "Tourner l'antenne", "Rotește antena",
		"موتور", "محرك الطبق", "تحريك الطبق"),
	"hds_traducere_subtitrari": ("Arabic subtitles", "Subtitles in Arabic", "Translate subtitles", "Sous-titres en arabe", "Sous-titres arabes",
		"ترجمة عربية", "الترجمة العربية", "ترجمة الأفلام إلى العربية"),
	"hds_cititor": ("TTS", "Text to speech", "Screen reader"),
	# NEP2412A: the words of the requests (R/CONT2/ajutor/AJU_cuvinte.tsv) that settings with the same word in their name kept away from the
	# screen meant; the rest are in the dictionary
	"hds_antena": ("Antenna", "Antenă", "Dish", "Antenne", "هوائي"),
	"hds_scanare_terestru": ("DVB-T", "DVB-T2"),
	"hds_antena_tuner": ("DiSEqC", "DiSEqC port", "Port DiSEqC", "Comutator DiSEqC", "Switch DiSEqC"),
	"hds_montare_discuri": ("Stick USB", "USB stick"),
	"hds_telecomenzi": ("Telecomanda", "Remote control", "Télécommande"),
	"network_setup": ("Wi-Fi", "WiFi", "Wireless", "DHCP", "IP address", "Adresa IP"),
	"hds_ghid_internet": ("EPG", "EPG import", "XMLTV"),
	"hds_setari_sunet": ("Audio delay", "Întârziere sunet", "Lip sync"),
	"hds_satelit_oarba": ("Blind scan",),
	"hds_satelit_manual": ("Multistream", "ISI", "PLS"),       # TDN2412C (private 19 #502)
	"hds_actualizari": ("Update", "Upgrade"),
	# as a part of the phrase: the screen reader, a small row now, still comes first for "TTS" (who cannot see searches it so)
	"hds_dublaj": ("TTS voices", "Text to speech voices", "Character voices", "Voci pe personaje"),
	# forum 798 (Vu+ Ultimo 4K)
	"lcd_color_setup": ("Mini TV", "MiniTV"),
}

# LGW2812A: the names that stand inside a
# screen and not in its title or description. The index does not see them there; the package of synonyms has some, and is not on every device. They
# count as titles. Two screens with the same name: the first in the menu comes first. A name that the image does not know leads to where it would be added.
# tests/test_lgw2812a_search_names.py stops a screen that shows a new name which cannot be searched.
NUME_IN_ECRANE = {
	"hds_filme_seriale": ("Emby", "Emby server", "Jellyfin", "Jellyfin server", "Plex"),
	"hds_servere_media": ("DLNA", "UPnP", "MiniDLNA", "Gerbera"),
	"hds_aplicatii": ("Kodi",),
	"cam_setup": ("CCcam",),
	"hds_antena_tuner": ("Unicable", "JESS", "EN50494", "EN50607"),
	"hds_antena_lnb": ("Unicable",),
	"hds_tunere_tuner_rezerva": ("SAT>IP", "SATIP", "SAT IP"),
	"hds_vpn": ("OpenVPN", "WireGuard", "NordVPN"),
	"default_lists": ("SatBase",),
	"hds_noutati_sateliti": ("SatBase",),
	"plugin_selection": ("Telegram",),
}

# The same for a settings row, by its path. AS1540: "poster", in Arabic too, gave nothing without the dictionary of the search.
SETARI_CAUTATE = {
	"config.skin.layout_meniu": ("من اليمين", "coloane", "menu layout"),
	"config.usage.hds_postere": ("Poster", "Posters", "Postere", "Affiches", "Carteles", "Locandine", "بوستر", "البوستر", "بوسترات", "البوسترات"),
	# MIC2412B: the words of the people who asked for them
	"config.usage.hds_postere_info": ("Rating", "Film info"),
	"config.usage.hds_postere_lat": ("Backdrop", "Fanart"),
	"config.usage.hds_bara_cristal": ("Black crystal", "Glass", "Infobar skin"),
	# REP2512E: the words of the people who asked for them
	"config.usage.hds_bara_compacta": ("Compact infobar", "Small infobar"),
	"config.usage.hds_bara_ceas": ("Analog clock", "Analogue clock", "Round clock", "ساعة"),
	"config.usage.hds_bara_data": ("Hijri", "Hijri date", "Islamic calendar", "هجري", "التاريخ الهجري"),
	"config.usage.hds_rugaciune": ("Prayer times", "Salah", "Namaz", "Azan", "Adhan", "الصلاة", "مواقيت الصلاة", "أذان"),
	"config.usage.hds_bara_semne": ("Badges", "Labels without background"),
	"config.usage.hds_bara_semnal": ("Signal steps", "Coloured signal bar"),
	"config.usage.hds_numar_sigla": ("Picon number zap",),
	"config.usage.hds_postere_patru": ("Four posters",),
	"config.usage.hds_lista_culoare_deschise": ("Decrypted channels", "Opened channels"),
	"config.usage.hds_lista_progres_forma": ("Remaining time", "Time left", "Minutes left"),
}

_EXTRA = {}                # registers(): extension rows, as REGISTRY
_VERSIUNE = [0]            # increases at each register(), so the index is rebuilt
_TR_RO = []
_TR_EN = []
_RO_LECTURA = None
_RO_CEAS = None
_RO_ASCULTATORI = []
_FISIERE = {}
_INDEX = {"semn": None, "index": None}
_XML_PLUGIN = {}
_INDEX_PLUGIN = {}
_LECTOR_PLUGIN = None
_LECTURA_PLUGIN = None
_REZULTAT_PLUGIN = ()
_RADACINA_PLUGIN = None
_GENERATIE_PLUGIN = 0
_ULTIMA_SCANARE_PLUGIN = 0.0
_CEAS_PLUGIN = None
_CONTEXT_PLUGIN = None
_DESCHIDERI_PLUGIN = []
# Only eTimer publishes. The common worker keeps XML trees separate,
# so the synchronous API cannot modify a read in progress.
_XML_PREGATIT = {}
_PREGATIRE = None
_CEAS_INDEX = None
_ASTEAPTA_INDEX = []
_EPOCA_INDEX = 0
_INDEX_PREGATIT = {"semn": None, "index": None}
# VIT2212A (22.12.2026): the index (~600 entries) was built in one piece on the interface thread: 0.5-0.7 s on Zgemma H8.2H SE, 1-2 s after
# the first opening of "Search in menu", and a key pressed then waited for it. The same steps now run in slices of FELIE_INDEX_S,
# with the main loop (keys, drawing) let in between them.
FELIE_INDEX_S = 0.012
PAUZA_INDEX_MS = 5
INCERCARI_INDEX = 3
_LUCRU_INDEX = {"lot": None, "pasi": None}


def _jurnal(text):
	print("[HdsCautaSetari] %s" % text)


def inregistreaza(entryID, randuri):
	"""Rows of an extension screen, on the entryID of the menu entry that opens it: [(row text, config setting
	or "", words or "")]. Text is the msgid that the screen writes via _()."""
	_EXTRA[entryID] = tuple((str(t), str(s or ""), str(c or "")) for t, s, c in randuri)
	_VERSIUNE[0] += 1


def registru():
	rez = dict(REGISTRU)
	rez.update(_EXTRA)
	return rez


# ------------------------------------------------------------------ texts

_NU_LITERE = re.compile(r"[\W_]+", re.UNICODE)


def _numeCautate(entryID):
	"""the names, other than its title, by which an entry is found as by its title"""
	return TITLURI_CAUTATE.get(entryID, ()) + NUME_IN_ECRANE.get(entryID, ())


def arataCamp(config=None):
	"""Snapshot the global menu preference on the UI thread, including web requests."""
	if config is None:
		try:
			from Components.config import config
		except ImportError:
			return True
	return getattr(getattr(getattr(config, "usage", None), "hds_arata_cautare", None), "value", True)


def normalizeaza(text):
	if isinstance(text, str) and len(text) <= 4096:
		return _normalizeazaMemorat(text)
	return _normalizeazaDirect(text)


@functools.lru_cache(maxsize=1024)
def _normalizeazaMemorat(text):
	return _normalizeazaDirect(text)


def _normalizeazaDirect(text):
	"""Search text: lowercase, without diacritics (ă â î ș ț, s and t with cedilla, and those from other languages), signs
	become spaces. "Settings & Sound" -> "settings sound"."""
	if not text:
		return ""
	t = unicodedata.normalize("NFKD", str(text).casefold())
	t = "".join(c for c in t if not unicodedata.combining(c))
	return " ".join(x for x in _NU_LITERE.split(t) if x)


# ------------------------------------------------------------------ second pass (CAU0512A, Eduard 05.12 14:40)
# First pass (Input.score) is the one from before, unchanged: each word must be somewhere. When it gives few
# results (TREAPTA2_SUB), the second pass adds AFTER them those found more broadly, as a help that understands
# how people write: connecting words ("no", "have", "how", "the"...) are no longer required, a word with
# ending ("the clock", "the subtitles") finds its root, a small typo ("subtitles", "clock") finds the right word
# (distance 1 to 4-7 letters, 2 from 8), and synonyms from the search dictionary (hdsatelit-search-dictionary
# package, people's words in menu language, Romanian and English) also match. Matches are done on whole words or
# on their beginning (never "port" in "sport"), once on the searched word, on the index vocabulary (not on each input):
# on a MIPS receiver the cost remains that of the first pass.
TREAPTA2_SUB = 10          # second pass only when the first found fewer than this many
PRAG_PUTERNIC = 5          # score per word (first pass) above which a result remains before the answers
# NEP2412A: ten weak results (the word somewhere in a description) kept the second pass out, and with it the dictionary: "ci module", "restore",
# "no signal" did not bring their screen. The text of the user, whole, in a phrase of the dictionary now counts in the first pass too,
# between the title and the description: the phrase itself, or a part of it (more, the more of the phrase it is). Under PRAG_PUTERNIC per
# word, so the ready answers keep their place.
SCOR_FRAZA = 4.9
SCOR_IN_FRAZA = 3
MAX_CORECTURI = 25         # good words proposed for a misspelled word (all its forms: "update", "updates")
MIN_FUZZY = 4              # shorter words are not corrected (too many accidental matches)
MAX_CANDIDATI = 80         # words tried with edit distance for a misspelled word endings
# longer than two letters that leave the root (article and plural in Romanian, a few in English)
TERMINATII = frozenset("ului urile elor ilor lor ile ele uri ul ing ings ed ers ies".split())
# connecting words from menu languages (without diacritics, as it normalizes): not required in the second pass, but
# if they match they still add to the score
CUVINTE_GOALE = frozenset(normalizeaza(_w) for _w in (
	# "clock plugin": whatever is searched, the word plugin only says that they expect an extension (LOT22122, AS477)
	"plugin plugins pluginul "
	# ro
	"nu am ai are un o una unei unui la de din pe cu si sa se ce cum unde cand care este e sunt imi mi ma meu mea mele "
	"vreau vrea as pot poate trebuie fac face pentru in sau ca mai foarte tot toate nici acum mie lui ei il le "
	# en
	"i my me the a an to of on for is are not no how do does can cant want where what with and or it its dont doesnt "
	"there please "
	# of
	"ich mein meine der die das ein eine nicht kein keine wie wo was ist und oder mit fur zu im auf "
	# fr
	"je mon mes les une des du pas ne comment ou quoi est et avec pour sur dans "
	# es / it / pt
	"yo mi el los las del como donde que y con para por io il lo gli di non come dove che eu meu minha os as um uma "
	"do da nao em "
	# nl / pl / cs / hu
	"ik mijn het een niet geen hoe waar wat en met voor op ja moj nie jak gdzie co jest z w muj jak kde je s v az egy "
	"nem hogyan hol mi van es "
	# ru / uk / tr / ar
	"я мои мой не как где что это и с на в мій як де що це і з ben benim bir ve ile nasil nerede ne bu icin "
	"لا كيف اين ما في على من مع و").split())


def _distanta(a, b, maxim):
	"""Edit distance (replacement, addition, deletion, two letters swapped), stopped above `maximum`:
	maximum + 1 means "too far". Words are short (under 30 letters)."""
	la, lb = len(a), len(b)
	if abs(la - lb) > maxim:
		return maxim + 1
	if a == b:
		return 0
	anterior = None
	rand = list(range(lb + 1))
	for i in range(1, la + 1):
		nou = [i] + [0] * lb
		ai = a[i - 1]
		minim = i
		for j in range(1, lb + 1):
			cost = 0 if ai == b[j - 1] else 1
			v = min(rand[j] + 1, nou[j - 1] + 1, rand[j - 1] + cost)
			if anterior is not None and i > 1 and j > 1 and ai == b[j - 2] and a[i - 2] == b[j - 1]:
				v = min(v, anterior[j - 2] + 1)
			nou[j] = v
			if v < minim:
				minim = v
		if minim > maxim:
			return maxim + 1
		anterior, rand = rand, nou
	return rand[lb] if rand[lb] <= maxim else maxim + 1


def _bigrame(cuvant):
	c = "^" + cuvant
	return set(c[k:k + 2] for k in range(len(c) - 1))


def _maximGreseli(cuvant):
	n = len(cuvant)
	if n < MIN_FUZZY:
		return 0
	return 1 if n < 8 else 2


class Vocabular(object):
	"""Index words (titles, search words, synonyms), done once per index, at the first broad search.
	matches(c) -> (exact, close): words that start with c; those that are the root of c ("clock" for
	"the clock") or are one typo away from it (all or their beginning)."""

	def __init__(self, cuvinte):
		import bisect
		self._bisect = bisect
		self.lista = sorted(set(w for w in cuvinte if w))
		self.toate = frozenset(self.lista)
		self._bg = None
		self._memorie = {}

	def _indexBigrame(self):
		if self._bg is None:
			bg = {}
			for nr, w in enumerate(self.lista):
				if len(w) >= MIN_FUZZY - 1:
					for b in _bigrame(w[:16]):
						bg.setdefault(b, []).append(nr)
			self._bg = bg
		return self._bg

	def _incepCu(self, c):
		lista = self.lista
		k = self._bisect.bisect_left(lista, c)
		rez = set()
		while k < len(lista) and lista[k].startswith(c):
			rez.add(lista[k])
			k += 1
			if len(rez) > 400:
				break
		return rez

	def _corecturi(self, c):
		d = _maximGreseli(c)
		if not d:
			return set()
		bg = self._indexBigrame()
		mele = _bigrame(c)
		prag = max(1, len(mele) - 2 * d)
		numar = {}
		for b in mele:
			for nr in bg.get(b, ()):
				numar[nr] = numar.get(nr, 0) + 1
		# closest candidates first (most common bigrams), at most MAX_CANDIDATI tried: on a slow processor
		# distance is calculated for dozens of words, not for the whole vocabulary
		candidati = sorted((n, nr) for nr, n in numar.items() if n >= prag)
		gasite = []
		for n, nr in reversed(candidati[-MAX_CANDIDATI:]):
			w = self.lista[nr]
			if len(w) < MIN_FUZZY or len(w) < len(c) - d:
				continue
			# the whole word, or its beginning (user is still typing)
			dist = _distanta(c, w, d)
			if dist > d and len(w) > len(c):
				dist = _distanta(c, w[:len(c)], d)
				if dist > d:
					dist = min(_distanta(c, w[:len(c) + 1], d), _distanta(c, w[:len(c) - 1], d))
			if dist <= d:
				gasite.append((dist, len(w), w))
		gasite.sort()
		return set(w for _d, _l, w in gasite[:MAX_CORECTURI])

	def potriviri(self, c):
		rez = self._memorie.get(c)
		if rez is not None:
			return rez
		exacte = self._incepCu(c)
		inceput = bool(exacte)
		apropiate = set()
		if any(ch.isdigit() for ch in c):
			# a word with digits (ac3, dvb-t2, 4k, "setari0" written by mistake) matches only at the beginning
			# of words: no root and no corrections ("ac3" is not "ac4")
			rez = (frozenset(exacte), frozenset())
			self._memorie[c] = rez
			return rez
		# root: "the clock" -> "clock", "the subtitles" -> "subtitles", "channels" -> "channel" (root of at least 4
		# letters, ending of 1-2 letters or one of the ENDINGS); weighs as much as the whole word
		for k in range(max(MIN_FUZZY, len(c) - 5), len(c)):
			if c[:k] in self.toate and (len(c) - k <= 2 or c[k:] in TERMINATII):
				exacte.add(c[:k])
		if not inceput:
			# TLM2212A: also with a root: "meniuliu" has the root "meniul", and the word meant is "meniului"
			apropiate = self._corecturi(c) - exacte
		rez = (frozenset(exacte), frozenset(apropiate))
		if len(self._memorie) > 512:
			self._memorie.clear()
		self._memorie[c] = rez
		return rez


# ------------------------------------------------------------------ search dictionary (CAU0512A) The
# hdsatelit-search-dictionary package (separate from enigma2, updated via feed): one <language>.json file in
# DOSAR_DICTIONAR, {"v": version, "language": "ro", "keys": {key: "phrase|phrase|..."}}, phrases already normalized
# (as normalize) when the package was made: how people write each menu, setting and answer, in their language. Keys
# are stable, not titles: "m:<entryID>" (menu or input), "s:<key setup.xml>:<config...>" (row from setup.xml),
# "r:<entryID>:<config... or text>" (rows of our screens, REGISTRY), "a:<id>" (answers to frequent problems). Menu
# language, Romanian and English are read. Without package everything works as before (without synonyms).
DOSAR_DICTIONAR = "/usr/share/hdsatelit-cauta-dictionar"
MAX_DICTIONAR = 4 * 1024 * 1024        # a larger file is not read (broken package)
_DICTIONAR = {}                        # (folder, languages) -> (file signs, dictionary)
_GENERATIE_DICTIONAR = [0]             # increases at each new read (index sign, not id())


def limbiDictionar(limba):
	"""Languages read for menu language ("pt_BR" -> pt, then ro and en), no duplicates."""
	scurta = (limba or "").split("_")[0].lower()
	rez = []
	for lb in (scurta, "ro", "en"):
		if lb and lb.isalpha() and len(lb) <= 3 and lb not in rez:
			rez.append(lb)
	return tuple(rez)


def _semnDictionar(dosar, limbi):
	semne = []
	for lb in limbi:
		try:
			st = os.stat(os.path.join(dosar, lb + ".json"))
			semne.append((lb, st.st_size, st.st_mtime_ns))
		except OSError:
			semne.append((lb, None, None))
	return tuple(semne)


def citesteDictionar(dosar=None, limba=None):
	"""{key: "phrase|phrase"} from limbiDictionar languages(language); {} without package. Files only (runs on
	worker); rebuilt when files change."""
	dosar = dosar or DOSAR_DICTIONAR
	limbi = limbiDictionar(limba if limba is not None else limbaMeniului())
	semn = _semnDictionar(dosar, limbi)
	vechi = _DICTIONAR.get((dosar, limbi))
	if vechi is not None and vechi[0] == semn:
		return vechi[1]
	import json
	rez = {}
	for lb, marime, _m in semn:
		if marime is None or marime > MAX_DICTIONAR:
			continue
		try:
			with open(os.path.join(dosar, lb + ".json"), "rb") as f:
				date = json.loads(f.read().decode("utf-8"))
			chei = date.get("chei") if isinstance(date, dict) else None
			if not isinstance(chei, dict):
				continue
			for k, v in chei.items():
				if not isinstance(k, str) or not isinstance(v, str) or len(k) > 200 or not v:
					continue
				v = v[:2000]
				rez[k] = (rez[k] + "|" + v) if k in rez else v
		except Exception as eroare:
			_jurnal("dictionarul %s: %s" % (lb, eroare))
	if len(_DICTIONAR) > 4:
		_DICTIONAR.clear()
	_GENERATIE_DICTIONAR[0] += 1
	_DICTIONAR[(dosar, limbi)] = (semn, rez)
	return rez


def generatieDictionar(dictionar):
	"""Sign of a dictionary given by citesteDictionar (for index sign): (generation, number of keys)."""
	for semn, d in list(_DICTIONAR.values()):
		if d is dictionar:
			return (semn, len(d))
	return (None, len(dictionar or {}))


def _tr(text):
	"""Image translation (builtins._ put by Components/Language.py); on PC, text as is. An empty text remains empty
	(gettext would give the .po file header)."""
	if not text:
		return text or ""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None:
		return text
	try:
		return f(text)
	except Exception:
		return text


def traducereRo():
	"""Synchronous API for tools; screens prepare the catalog on the worker."""
	if not _TR_RO:
		_TR_RO.append(_citesteTraducereRo())
	return _TR_RO[0]


def _publicaTraducereRo():
	global _RO_LECTURA
	if _RO_LECTURA is None:
		return
	if not _RO_LECTURA.done():
		_RO_CEAS.start(50, True)
		return
	try:
		ro = _RO_LECTURA.result()
	except Exception as e:
		_jurnal("catalogul romanesc pe lucrator: %s" % e)
		ro = lambda text: text or ""
	_RO_LECTURA = None
	if not _TR_RO:
		_TR_RO.append(ro)
	ascultatori = list(_RO_ASCULTATORI)
	_RO_ASCULTATORI[:] = []
	for gata in ascultatori:
		try:
			gata()
		except Exception as e:
			_jurnal("publicarea catalogului: %s" % e)


def pregatesteTraducereRo(la_gata):
	"""A single cold catalog on the worker; callbacks are only on the interface. Returns
	unsubscription of the screen or request closed in the meantime."""
	global _RO_LECTURA, _RO_CEAS
	if _TR_RO:
		la_gata()
		return lambda *args: None
	try:
		from enigma import eTimer
	except ImportError:
		traducereRo()
		la_gata()
		return lambda *args: None
	if _RO_CEAS is None:
		_RO_CEAS = eTimer()
		_RO_CEAS.callback.append(_publicaTraducereRo)
	_RO_ASCULTATORI.append(la_gata)
	if _RO_LECTURA is None:
		try:
			_RO_LECTURA = _lectorPlugin().submit(_citesteTraducereRo)
		except Exception as e:
			from concurrent.futures import Future
			_RO_LECTURA = Future()
			_RO_LECTURA.set_exception(e)
			_publicaTraducereRo()
	_RO_CEAS.start(50, True)
	def anuleaza(*args):
		if la_gata in _RO_ASCULTATORI:
			_RO_ASCULTATORI.remove(la_gata)
	return anuleaza


def _citesteTraducereEn():
	"""LRS0912A: English translation (enigma2 "en" catalog), read once, so our menus (Romanian msgid) can also be found
	by English words, in whatever language the menu is. Without catalog (deleted), the text from the code remains."""
	f = None
	try:
		import gettext
		from Tools.Directories import resolveFilename, SCOPE_LANGUAGE
		f = gettext.translation("enigma2", resolveFilename(SCOPE_LANGUAGE, ""), languages=["en"], fallback=True).gettext
	except Exception as eroare:
		_jurnal("catalogul englezesc: %s" % eroare)

	def en(text):
		if not text or f is None:
			return text or ""
		try:
			return f(text)
		except Exception:
			return text
	return en


def traducereEn():
	"""Synchronous API; en catalog is read once (usually along with the Romanian one, on the worker)."""
	if not _TR_EN:
		_TR_EN.append(_citesteTraducereEn())
	return _TR_EN[0]


def _citesteTraducereRo():
	"""Romanian translation of the image (enigma2 "ro" catalog), read once: Romanian text is searched even when the menu is in
	another language (titles written in English in menu.xml have their Romanian translation). The "en" catalog (LRS0912A)
	is also read on the same worker, so the index does not wait for another read."""
	traducereEn()
	f = None
	try:
		import gettext
		from Tools.Directories import resolveFilename, SCOPE_LANGUAGE
		f = gettext.translation("enigma2", resolveFilename(SCOPE_LANGUAGE, ""), languages=["ro"], fallback=True).gettext
	except Exception as eroare:
		_jurnal("catalogul romanesc: %s" % eroare)

	def ro(text):
		if not text or f is None:
			return text or ""
		try:
			return f(text)
		except Exception:
			return text
	return ro


def limbaMeniului():
	try:
		from Components.Language import language
		return language.getLanguage()
	except Exception:
		return ""


def _textNod(nod, tr, text):
	"""Name with "(untested)" / "(in progress)" sign (Components/HdsStareMeniu.py), like on TV."""
	try:
		from Components import HdsStareMeniu
		return HdsStareMeniu.textNod(nod, tr, text)
	except ImportError:
		return text


# ------------------------------------------------------------------ menu files and rules

def caleMeniu():
	if CALE_MENIU:
		return CALE_MENIU
	try:
		from Tools.Directories import resolveFilename, SCOPE_SKIN
		return resolveFilename(SCOPE_SKIN, "menu.xml")
	except Exception:
		return "/usr/share/enigma2/menu.xml"


def caleSetup():
	if CALE_SETUP:
		return CALE_SETUP
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/enigma2/setup.xml")
	except Exception:
		return "/usr/share/enigma2/setup.xml"


def _radacina(cale):
	"""(XML root, file sign); file is read again only when changed (menu.xml ~30 KB). ET.parse opens the binary
	file: encoding comes from the file, not from locale (receiver starts with C locale)."""
	try:
		semn = os.path.getmtime(cale)
	except OSError:
		semn = None
	vechi = _FISIERE.get(cale)
	if vechi is not None and vechi[0] == semn:
		return vechi[1], semn
	try:
		radacina = ET.parse(cale).getroot()
	except Exception as eroare:
		_jurnal("nu pot citi %s: %s" % (cale, eroare))
		radacina = None
	_FISIERE[cale] = (semn, radacina)
	return radacina, semn


def _grupari(config):
	"""The two optional groupings of the menu, as chosen now, for the index sign."""
	if sys.modules.get("Components.UsageConfig") is None:
		return False, False          # probes; on the receiver it is loaded at boot
	usage = getattr(config, "usage", None)
	return tuple(bool(getattr(getattr(usage, nume, None), "value", False)) for nume in
		("hds_preferinte_grupate", "hds_antena_grupata"))


def _grupeaza(radacina, config):
	"""menu.xml as the menus show it (Screens/Menu.ArboreMeniu): the names and the paths found are those on screen."""
	if radacina is None or not any(_grupari(config)):
		return radacina
	from Components.UsageConfig import hdsMeniuAntena, hdsMeniuPreferinte
	return hdsMeniuAntena(hdsMeniuPreferinte(radacina))


def nivelUtilizator(config):
	"""config.usage.setup_level.index, as in Menu.py (0 simple, 1 intermediate, 2 expert)."""
	try:
		return int(config.usage.setup_level.index)
	except Exception:
		return 0


def _greutate(nod):
	try:
		return int(nod.get("weight", 50))
	except (TypeError, ValueError):
		return 50


def _nivelNod(nod):
	try:
		return int(nod.get("level", 0))
	except (TypeError, ValueError):
		return 0


def cerintaMeniu(nume, SystemInfo):
	"""requires= from menu.xml, like Menu.addItem / addMenu (with "!" in front: hidden when it exists)."""
	if not nume:
		return True
	if nume[0] == "!":
		return not SystemInfo.get(nume[1:], False)
	return bool(SystemInfo.get(nume, False))


def cerintaSetup(nume, SystemInfo, config=None):
	"""requires= from setup.xml, as Setup.includeElement: SystemInfo keys or config.* settings, multiple separated by ';', '!'
	prefix = negated; a non-existent config.* setting hides the row. REV0212B (02.12.2026): previously the entire text was taken
	as the key name, so rows with "!" (Channel list appearance, Simple skin) or ";" (AC3/PCM delay) were missing from
	search even though the screen showed them."""
	if not nume:
		return True
	for c in [c.strip() for c in nume.split(";") if c.strip()]:
		negat = c.startswith("!")
		if negat:
			c = c[1:].strip()
		if c.startswith("config."):
			el = element(c, config)
			if el is None:
				return False
			v = getattr(el, "value", None)
			rezultat = bool(v) and str(v).lower() not in ("0", "disable", "false", "no", "off")
		else:
			rezultat = bool(SystemInfo.get(c, False))
		if negat == rezultat:
			return False
	return True


def copiiVizibili(nod, nivel, SystemInfo):
	"""Children of a <menu>, as in Menu.__init__: <item> only with level <= level, requires= met; order by
	weight (stable sort)."""
	copii = []
	for x in nod:
		if x.tag == "item":
			if _nivelNod(x) <= nivel and cerintaMeniu(x.get("requires"), SystemInfo):
				copii.append(x)
		elif x.tag == "menu" and cerintaMeniu(x.get("requires"), SystemInfo):
			copii.append(x)
	copii.sort(key=_greutate)
	return copii


def tinta(nod):
	"""What opens a menu.xml entry: {"type": "screen", "module", "screen", "arguments"} (arguments read with
	ast.literal_eval, None if not simple values), {"type": "setup", "id"}, {"type": "code"} or None."""
	if nod is None:
		return None
	for x in nod:
		if x.tag == "screen":
			modul = x.get("module") or ""
			ecran = x.get("screen") or modul
			text = (x.text or "").strip()
			argumente = ()
			if text:
				try:
					argumente = ast.literal_eval("(" + text + ",)")
				except (ValueError, SyntaxError):
					argumente = None
			return {"fel": "ecran", "modul": modul, "ecran": ecran, "argumente": argumente}
		if x.tag == "code":
			return {"fel": "cod"}
		if x.tag == "setup":
			return {"fel": "setup", "id": x.get("id") or ""}
	return None


def seDeschideDirect(t):
	"""The screen can be opened from search: a <setup>, or a screen from Screens with simple arguments that does not stop
	and restart the receiver. Otherwise, search leads to the entry's menu."""
	if not t:
		return False
	if t["fel"] == "setup":
		return bool(t.get("id"))
	return bool(t["fel"] == "ecran" and t["argumente"] is not None and t["modul"].isidentifier()
		and t["ecran"].isidentifier() and (t["modul"], t["ecran"]) not in OPRIRI)


# ------------------------------------------------------------------ settings

def element(cale, config=None):
	"""The setting for a row's text ("config.av.downmix_ac3"), via getattr, without eval; None if it does not exist."""
	parti = (cale or "").strip().split(".")
	if len(parti) < 2 or parti[0] != "config":
		return None
	if config is None:
		try:
			from Components.config import config
		except Exception:
			return None
	obiect = config
	for p in parti[1:]:
		try:
			if p.isidentifier() and not p.startswith("_"):
				obiect = getattr(obiect, p)
				continue
			nod = ast.parse(p, mode="eval").body
			indici = []
			while isinstance(nod, ast.Subscript):
				k = nod.slice
				if not isinstance(k, ast.Constant) or type(k.value) not in (str, int):
					return None
				if isinstance(k.value, str) and not re.fullmatch(r"[A-Za-z0-9_]{1,40}", k.value):
					return None
				if isinstance(k.value, int) and not 0 <= k.value <= 999:
					return None
				indici.append(k.value)
				nod = nod.value
			if not isinstance(nod, ast.Name) or nod.id.startswith("_"):
				return None
			obiect = getattr(obiect, nod.id)
			for k in reversed(indici):
				obiect = obiect[k]
		except Exception:
			return None
	return obiect


def felSetare(el):
	"""'bool', 'choice', 'number', 'slider', 'digits' (simple settings), 'text' (the rest) or None (ConfigNothing), after
	class names in config.py, like setari_web._type."""
	clase = [c.__name__ for c in type(el).__mro__]
	if "ConfigElement" not in clase or "ConfigNothing" in clase:
		return None
	if "ConfigBoolean" in clase:
		return "bool"
	if "ConfigSelection" in clase:
		return "alegere"
	if "ConfigSlider" in clase:
		return "glisor"
	if "ConfigInteger" in clase and "ConfigPIN" not in clase:
		return "numar"
	if "ConfigNumber" in clase:
		return "cifre"
	return "text"


def valoare(intrare, config=None):
	"""Current row value, as shown on screen (getText), only for simple settings; "" otherwise. Full: a row
	that does not fit scrolls (lib/gui/elabel.h)."""
	if intrare is None or not intrare.setare:
		return ""
	el = element(intrare.setare, config)
	if el is None or (felSetare(el) not in SIMPLE and not any(c.__name__ in ("ConfigText", "ConfigPassword", "ConfigPIN") for c in type(el).__mro__)):
		return ""
	try:
		text = el.getText()
	except Exception:
		return ""
	return str(text if text is not None else "").strip()


class _Necunoscut(Exception):
	pass


_COMPARATII = {
	ast.Eq: lambda a, b: a == b,
	ast.NotEq: lambda a, b: a != b,
	ast.Lt: lambda a, b: a < b,
	ast.LtE: lambda a, b: a <= b,
	ast.Gt: lambda a, b: a > b,
	ast.GtE: lambda a, b: a >= b,
	ast.In: lambda a, b: a in b,
	ast.NotIn: lambda a, b: a not in b,
}


def _evalueaza(nod, config):
	if isinstance(nod, ast.Constant):
		return nod.value
	if isinstance(nod, ast.Name):
		if nod.id == "config":
			return config
		raise _Necunoscut(nod.id)
	if isinstance(nod, ast.Attribute):
		if nod.attr.startswith("_"):
			raise _Necunoscut(nod.attr)
		return getattr(_evalueaza(nod.value, config), nod.attr)
	if isinstance(nod, ast.Subscript):
		k = nod.slice
		if not isinstance(k, ast.Constant) or type(k.value) not in (str, int):
			raise _Necunoscut("indice")
		if isinstance(k.value, int) and not 0 <= k.value <= 999:
			raise _Necunoscut("indice")
		if isinstance(k.value, str) and not re.fullmatch(r"[A-Za-z0-9_]{1,40}", k.value):
			raise _Necunoscut("indice")
		return _evalueaza(nod.value, config)[k.value]
	if isinstance(nod, (ast.Tuple, ast.List)):
		return [_evalueaza(e, config) for e in nod.elts]
	if isinstance(nod, ast.UnaryOp) and isinstance(nod.op, ast.Not):
		return not _evalueaza(nod.operand, config)
	if isinstance(nod, ast.BoolOp):
		if isinstance(nod.op, ast.And):
			rez = True
			for v in nod.values:
				rez = _evalueaza(v, config)
				if not rez:
					return rez
			return rez
		rez = False
		for v in nod.values:
			rez = _evalueaza(v, config)
			if rez:
				return rez
		return rez
	if isinstance(nod, ast.Compare):
		stanga = _evalueaza(nod.left, config)
		for op, dreapta_nod in zip(nod.ops, nod.comparators):
			f = _COMPARATII.get(type(op))
			if f is None:
				raise _Necunoscut(type(op).__name__)
			dreapta = _evalueaza(dreapta_nod, config)
			if not f(stanga, dreapta):
				return False
			stanga = dreapta
		return True
	raise _Necunoscut(type(nod).__name__)


@lru_cache(maxsize=512)
def _conditieParsata(expresie):
	# Only syntax is cached. Config values are read at each evaluation.
	return ast.parse(expresie, mode="eval").body


def conditieAdevarata(expresie, config=None):
	"""conditional= from setup.xml, like Setup.conditieAdevarata, without eval: an expression that cannot be evaluated
	(or a missing setting) shows the row."""
	if config is None:
		try:
			from Components.config import config
		except Exception:
			return True
	try:
		return bool(_evalueaza(_conditieParsata((expresie or "").strip()), config))
	except Exception:
		return True


def randuriSetup(nodSetup, nivel, SystemInfo, config):
	"""[(<item> node, setting path)] visible on the Setup screen, with Setup.addItems rules."""
	rez = []
	if nodSetup is None:
		return rez
	for x in nodSetup:
		if x.tag != "item" or _nivelNod(x) > nivel:
			continue
		if not cerintaSetup(x.get("requires"), SystemInfo, config):
			continue
		cond = x.get("conditional")
		if cond and not conditieAdevarata(cond, config):
			continue
		cale = (x.text or "").strip()
		el = element(cale, config)
		if el is None or felSetare(el) is None:
			continue
		rez.append((x, cale))
	return rez


# ------------------------------------------------------------------ index

class Intrare(object):
	"""A result: a menu ("group"), a menu entry ("entry"), an extension attached to a menu ("extension")
	or a settings row ("row"). `nod` = node in menu.xml of the menu or entry that opens the screen; `parinti`
	= menus above, from the main menu to the one containing it."""
	__slots__ = ("cheie", "fel", "titlu", "nume", "drum", "entryID", "setup", "setare", "web", "ajutor", "ordine",
		"nod", "parinti", "_variante", "_cuvTitlu", "_drum", "_cuvDrum", "_alte", "_textSecret", "_configPlugin", "_siPlugin",
		"_sin", "_sinFraze", "_sinCaut", "_titluCaut", "_drumCaut", "cheieDictionar", "date")

	def __init__(self, cheie, fel, titlu, nume, drum, entryID, nod, parinti, ordine, setup="", setare="", web="",
			ajutor="", variante=(), drumuri=(), alte=(), sinonime="", cheieDictionar="", date=None):
		self.cheie = cheie
		self.fel = fel
		self.titlu = titlu
		self.nume = nume
		self.drum = list(drum)
		self.entryID = entryID
		self.nod = nod
		self.parinti = list(parinti)
		# the same screen in two menus (copie= in menu.xml): on equal score the path of the original
		self.ordine = ordine + 1000000 if fel == "intrare" and nod is not None and nod.get("copie") else ordine
		self.setup = setup
		self.setare = setare
		self.web = web
		self.ajutor = ajutor
		v = []
		for t in variante:
			n = normalizeaza(t)
			if n and n not in v:
				v.append(n)
		self._variante = v
		self._cuvTitlu = " ".join(v).split()
		self._titluCaut = " " + " ".join(v)            # " word" in it: a word that starts so
		d = []
		for t in drumuri:
			n = normalizeaza(t)
			if n and n not in d:
				d.append(n)
		self._drum = " ".join(d)
		self._cuvDrum = self._drum.split()
		self._drumCaut = " " + self._drum
		self._alte = " ".join(normalizeaza(t) for t in alte if t)
		# CAU0512A: synonyms from the search dictionary, already normalized at construction, phrases separated by "|";
		# searched only in the second pass (Index._searchBroad)
		self.cheieDictionar = cheieDictionar
		self._sinFraze = sinonime or ""
		self._sin = tuple(sorted(set(self._sinFraze.replace("|", " ").split()))) if sinonime else ()
		self._sinCaut = "| %s |" % self._sinFraze.replace("|", " | ") if sinonime else ""      # one search for whole words
		self.date = date              # FAQ answers (type "answer"): their data

	def dublura(self):
		"""The key by which two results are the same (rows of the same settings screen under two entries)."""
		if self.fel == "rand" and self.setup:
			return ("setup", self.setup, self.setare)
		# copy="<entryID>" in menu.xml: same entry placed in the standard menu location (Setup > Tuner & scanning,
		# Parental control in Conditional access); shown only once, with the first path found.
		copie = self.nod.get("copie") if self.fel == "intrare" and self.nod is not None else None
		if copie:
			return ("cheie", "m:" + copie)
		return ("cheie", self.cheie)

	def drumText(self, tr=None):
		return SEPARATOR.join(self.drum) if self.drum else (tr or _tr)("Meniu principal")

	def scorDictionar(self, cate, intreg):
		"""The whole text of the user in the dictionary phrases of the entry (SCOR_FRAZA), or None. `cate` = its words."""
		loc = self._sinCaut.find(" " + intreg + " ")
		if loc < 0:
			return None
		if "| " + intreg + " |" in self._sinCaut:
			scor = min(SCOR_FRAZA * cate, PRAG_PUTERNIC * cate - 1.1) if cate > 1 else SCOR_FRAZA
		else:
			fraza = self._sinCaut[self._sinCaut.rfind("|", 0, loc + 1) + 1:self._sinCaut.index("|", loc)]
			scor = SCOR_IN_FRAZA * cate + 0.9 * cate / len(fraza.split())
		return scor + (1 if self.fel != "rand" else 0)

	def scor(self, cuvinte, intreg):
		"""How well the search matches (normalized words), or None if a word is nowhere. Path alone is not
		enough: at least one word must be in the title, search words, or description (otherwise "settings" would
		bring up everything under "Settings")."""
		scor = 0.0
		propriu = False
		for c in cuvinte:
			inDrum = " " + c in self._drumCaut
			if " " + c in self._titluCaut:
				# word also in path: between two paths to the same row, the one containing it wins.
				scor += 6.5 if inDrum else 6
				propriu = True
				continue
			if c in self._titluCaut:
				scor += 4.5 if inDrum else 4
				propriu = True
				continue
			inAlte = c in self._alte
			if inDrum:
				scor += 2
			elif c in self._drum:
				scor += 1.5
			elif inAlte:
				scor += 1
			else:
				return None
			propriu = propriu or inAlte
		if not propriu:
			return None
		if any(v.startswith(intreg) for v in self._variante):
			scor += 5
		if intreg in self._variante:
			scor += 5
		if self.fel != "rand":
			scor += 1          # on equal match, screen before its rows.
		return scor

	def __repr__(self):
		return "<Intrare %s %r>" % (self.cheie, self.titlu)


class Index(object):
	def __init__(self, intrari):
		self.intrari = list(intrari)
		self._chei = dict((i.cheie, i) for i in self.intrari)

	def __len__(self):
		return len(self.intrari)

	def dupaCheie(self, cheie):
		self._actualizeaza()
		return self._chei.get(cheie)

	def _actualizeaza(self):
		if getattr(self, "_pluginuri", False):
			_actualizeazaPluginuri()
			if _CONTEXT_PLUGIN and _CONTEXT_PLUGIN[0] is self:
				_cuPluginuri(*_CONTEXT_PLUGIN)

	# TLM2212A: what people asked most in the assistances (R/CAU0512A/probleme-dese.md), most asked first
	DESE = ("extensii", "iptv", "youtube", "actualizare", "acces", "vpn", "motor", "buchete_lipsa")

	def sugestii(self, maxim=4):
		"""When nothing was found for the text: the answers to the most frequent questions ("a:<id>" entries), only those that have a place
		in the menu of this receiver; the order is DESE, then that of the answers."""
		toate = [i for i in self.intrari if i.fel == "raspuns"]
		loc = dict((k, n) for n, k in enumerate(self.DESE))
		toate.sort(key=lambda i: loc.get(i.date["raspuns"]["id"], len(loc)))
		return toate[:maxim]

	def cauta(self, text, maxim=MAX_REZULTATE):
		"""Results for the searched text, best matches first (on ties, in menu order)."""
		self._actualizeaza()
		intreg = normalizeaza((text or "")[:MAX_TEXT])
		if not intreg:
			return []
		cuvinte = intreg.split()
		inFraza = " " + intreg + " "
		gasite = []
		for i in self.intrari:
			if i.fel == "raspuns":
				continue           # FAQ answers come after, with the second pass (_searchBroad).
			s = i.scor(cuvinte, intreg)
			if inFraza in i._sinCaut:
				d = i.scorDictionar(len(cuvinte), intreg)
				s = d if s is None else max(s, d)
			if s is not None:
				gasite.append((-s, i.ordine, i))
		gasite.sort(key=lambda x: (x[0], x[1]))
		rez, vazute = [], set()
		puternice = 0          # how many results from the start match well (words in title, not just description).
		for s, _o, i in gasite:
			d = i.dublura()
			if d in vazute:
				continue
			vazute.add(d)
			rez.append(i)
			if -s >= PRAG_PUTERNIC * len(cuvinte):
				puternice = len(rez)
			if len(rez) >= maxim:
				break
		try:
			# CAU0512A: FAQ answers, always: after results that match well and before those found only via
			# description or path ("clock not visible" brings the answer first); then, when the first pass found
			# little, the rest of the second.
			if len(cuvinte) < 2:
				# a single word is a menu name, not a question: answers at the end, with room for them in a full list
				puternice = min(len(rez), maxim - 4) if maxim > 10 else len(rez)
			raspunsuri = self._cautaLarg(cuvinte, intreg, vazute, raspunsuri=True) if puternice < maxim else []
			if raspunsuri:
				rez[puternice:puternice] = raspunsuri
				del rez[maxim:]
			if len(rez) < min(TREAPTA2_SUB, maxim):
				for i in self._cautaLarg(cuvinte, intreg, vazute):
					rez.append(i)
					if len(rez) >= maxim:
						break
		except Exception as eroare:
			_jurnal("a doua trecere: %s" % eroare)
		return rez

	# ------------------------------------------------------------ second pass (see TREAPTA2_SUB)

	def vocabular(self):
		"""Vocabulary and, for each entry, its sets of words (title, synonyms, search words, path);
		made once, remade when the entry list changes (plugins added)."""
		semn = (id(self.intrari), len(self.intrari))
		v = getattr(self, "_vocabular", None)
		if v is not None and v[0] == semn:
			return v[1], v[2]
		seturi, toate = [], set()
		for i in self.intrari:
			t = frozenset(i._cuvTitlu)
			s = frozenset(i._sin)
			a = frozenset(i._alte.split())
			d = frozenset(i._cuvDrum)
			seturi.append((t, s, a, d))
			toate |= t
			toate |= s
			toate |= a
		voc = Vocabular(toate)
		self._vocabular = (semn, voc, seturi)
		return voc, seturi

	def _cautaLarg(self, cuvinte, intreg, vazute, raspunsuri=False):
		"""Results of the second pass, without those already given by the first (`vazute`, duplicate keys());
		only answers to frequent problems (answers=True) or only the rest."""
		voc, seturi = self.vocabular()
		unice = []
		for c in cuvinte:
			if c not in unice:
				unice.append(c)
		continut = [c for c in unice if c not in CUVINTE_GOALE] or unice
		# one or two meaningful words: all ("xyzq encoding" finds nothing, as before); from three, at least two and at least
		# half ("how to put clock on screen": "put" can be missing).
		necesar = len(continut) if len(continut) <= 2 else max(2, (len(continut) + 1) // 2)
		pot = dict((c, voc.potriviri(c)) for c in unice)
		if not any(ex or ap for ex, ap in pot.values()):
			return []
		gasite = []
		for nr, i in enumerate(self.intrari):
			if (i.fel == "raspuns") != raspunsuri:
				continue
			t, s, a, d = seturi[nr]
			scor = 0.0
			propriu = False
			potrivite = 0
			for c in unice:
				ex, ap = pot[c]
				if ex and not t.isdisjoint(ex):
					w = 6
				elif ex and not s.isdisjoint(ex):
					w = 4.5
				elif ap and not t.isdisjoint(ap):
					w = 4
				elif ap and not s.isdisjoint(ap):
					w = 3.5
				elif ex and not a.isdisjoint(ex):
					w = 2
				elif ap and not a.isdisjoint(ap):
					w = 1.5
				else:
					w = 0
				if w:
					propriu = True
					scor += w
					if c in continut:
						potrivite += 1
				elif (ex and not d.isdisjoint(ex)) or (ap and not d.isdisjoint(ap)):
					scor += 1
					if c in continut:
						potrivite += 1
				elif c in continut:
					scor -= 2
			if not propriu or potrivite < necesar:
				continue
			if i._sinFraze and ("|" + intreg) in ("|" + i._sinFraze):
				scor += 4
			if i.fel != "rand":
				scor += 1
			gasite.append((-scor, i.ordine, i))
		gasite.sort(key=lambda x: (x[0], x[1]))
		rez = []
		for _s, _o, i in gasite:
			dd = i.dublura()
			if dd in vazute:
				continue
			vazute.add(dd)
			rez.append(i)
		return rez


def _numeText(nod, setupuri):
	"""Text written in menu.xml (msgid); for a <setup> without text, the screen title from setup.xml (as Menu.addItem)."""
	text = nod.get("text") or ""
	if not text:
		t = tinta(nod)
		if t and t["fel"] == "setup" and t["id"] in setupuri:
			text = setupuri[t["id"]].get("title", "")
	return text


def _extensiiMeniu(nod):
	"""Extensions attached to the menu with <id val=...> (Menu.__init__): [(name, id, weight)]."""
	ident = None
	for x in nod:
		if x.tag == "id":
			ident = x.get("val")
			break
	if not ident:
		return []
	try:
		from Components.PluginComponent import plugins
		from Components.HdsPluginuriImagine import meniuriUtilizator
		lista = meniuriUtilizator(plugins, ident)
		if nod.get("hdsExtensiiDoar") or nod.get("hdsExtensiiFara"):
			from Components.UsageConfig import hdsExtensiiPreferinte
			lista = hdsExtensiiPreferinte(nod, lista)
		if nod.get("hdsAntenaExtensii"):
			from Components.UsageConfig import hdsExtensiiAntena
			lista = hdsExtensiiAntena(nod, lista, lambda cheie: meniuriUtilizator(plugins, cheie))
	except Exception as eroare:
		_jurnal("extensiile meniului %s: %s" % (ident, eroare))
		return []
	rez = []
	for l in lista:
		try:
			rez.append((str(l[0]), str(l[2]), l[3] or 50))
		except (IndexError, TypeError):
			continue
	return rez


def _pana_la_capat(pasi):
	"""The value returned by a generator, with all its steps run on the spot."""
	while True:
		try:
			next(pasi)
		except StopIteration as gata:
			return gata.value


def construieste(radMeniu, radSetup, nivel, SystemInfo, config, tr=None, trRo=None, reg=None, extensii=None,
		dictionar=None, trEn=None):
	"""Index for the currently viewed menu. `extensii(nod)` -> [(name, id, weight)] (default: PluginComponent);
	`dictionar` = citesteDictionar() (synonyms, see DOSAR_DICTIONAR), {} or None = no synonyms."""
	return _pana_la_capat(_construiesteInEtape(radMeniu, radSetup, nivel, SystemInfo, config, tr=tr, trRo=trRo, reg=reg,
		extensii=extensii, dictionar=dictionar, trEn=trEn))


def _construiesteInEtape(radMeniu, radSetup, nivel, SystemInfo, config, tr=None, trRo=None, reg=None, extensii=None,
		dictionar=None, trEn=None):
	"""construieste(), one step per entry (VIT2212A)."""
	dictionar = dictionar or {}
	tr = tr or _tr
	trRo = trRo or (lambda t: t)
	trEn = trEn or (lambda t: t)
	reg = registru() if reg is None else reg
	extensii = _extensiiMeniu if extensii is None else extensii
	principal = radMeniu.find("menu") if radMeniu is not None else None
	if principal is None:
		return Index([])
	setupuri = dict((x.get("key"), x) for x in radSetup.findall("setup")) if radSetup is not None else {}
	intrari = []
	nr = [0]

	def ordine():
		nr[0] += 1
		return nr[0]

	def variante(msgid):
		return (tr(msgid), msgid, trRo(msgid), trEn(msgid))

	def umbla(nod, parinti, drum, drumAlte, adancime):
		# path: translated names (shown); drumAlte: texts from file and Romanian translations (also searched)
		if adancime > MAX_ADANCIME:
			return
		ext = []
		try:
			ext = extensii(nod) or []
		except Exception as eroare:
			_jurnal("extensii: %s" % eroare)
		idExt = set(e[1] for e in ext)
		drumuri = drum + drumAlte
		for x in copiiVizibili(nod, nivel, SystemInfo):
			ident = x.get("entryID") or x.get("key") or ""
			if ident in ID_PROPRII or ident in idExt:
				continue
			# The video shortcut has the same title and target as the System entry.
			# Keep it searchable on hardware where it is the only route.
			if ident == "video_hds_afisaj" and SystemInfo.get("HdsAfisaj"):
				continue
			msgid = _numeText(x, setupuri)
			nume = tr(msgid)
			numeRo = trRo(msgid)
			titlu = _textNod(x, tr, nume)
			destinatie = "hds_afisaj" if ident == "video_hds_afisaj" else ident
			cuvinte = CUVINTE.get(destinatie, "")
			alte = (tr(cuvinte), cuvinte) if cuvinte else ()
			if ident == "hds_antena_rotire":
				# Keep the translated motor keywords and index protocol names without the optional dictionary.
				alte += ("DiSEqC 1.2 diseqc1.2 positioner dish rotor mișcarea antenei antenă تحريك دايزك",)
			if ident == "cam_info":
				# Index the existing labels without loading the module or querying readers.
				alte += ("cititorilor cititoarelor OSCam NCam Conax CAID readers status login failed no card",)
				for label in ("Starea serverelor", "Cititoarele:", "Conectat", "Deconectat",
						"Autentificare eșuată", "Fără cartele", "Fără cartelă pentru CAID %s solicitat"):
					alte += variante(label)
			if x.tag == "menu":
				intrari.append(Intrare("m:" + ident, "grup", titlu, nume, drum, ident, x, parinti, ordine(),
					web=x.get("web") or "", variante=variante(msgid) + _numeCautate(ident), drumuri=drumuri, alte=alte,
					sinonime=dictionar.get("m:" + ident, ""), cheieDictionar="m:" + ident))
				yield
				yield from umbla(x, parinti + [x], drum + [nume], drumAlte + [msgid, numeRo], adancime + 1)
				continue
			t = tinta(x)
			setup = t["id"] if t and t["fel"] == "setup" else ""
			titluri = variante(msgid)
			if destinatie == "hds_afisaj":
				# This custom screen has no setup.xml rows. Index its controls on the
				# visible destination so both TV and web open the same panel.
				for label in ("Afișaj", "Luminozitate", "Luminozitatea, ziua", "Luminozitatea, noaptea"):
					titluri += variante(label)
				titluri += ("lumina afisajului",)
			titluri += _numeCautate(ident)
			intrari.append(Intrare("m:" + ident, "intrare", titlu, nume, drum, ident, x, parinti, ordine(), setup=setup,
				web=x.get("web") or "", variante=titluri, drumuri=drumuri, alte=alte + NUME_ALTERNATIVE.get(ident, ()),
				sinonime=dictionar.get("m:" + ident, ""), cheieDictionar="m:" + ident))
			yield
			drumRand = drum + [nume]
			drumuriRand = drumuri + [nume, msgid, numeRo]
			if setup:
				for r, cale in randuriSetup(setupuri.get(setup), nivel, SystemInfo, config):
					m = r.get("text") or ""
					n = tr(m)
					descriere = r.get("description") or ""
					ajutor = tr(descriere) if descriere else ""
					cd = "s:%s:%s" % (setup, cale)
					intrari.append(Intrare("s:%s:%s" % (ident, cale), "rand", _textNod(r, tr, n), n, drumRand, ident, x,
						parinti, ordine(), setup=setup, setare=cale, web=x.get("web") or "", ajutor=ajutor,
						variante=variante(m) + SETARI_CAUTATE.get(cale, ()), drumuri=drumuriRand, alte=(ajutor, trRo(descriere) if descriere else "", trEn(descriere) if descriere else ""),
						sinonime=dictionar.get(cd, ""), cheieDictionar=cd))
					yield
			for k, (m, cale, cuv) in enumerate(reg.get(ident, ())):
				n = tr(m)
				cd = "r:%s:%s" % (ident, cale or m)
				intrari.append(Intrare("r:%s:%d" % (ident, k), "rand", n, n, drumRand, ident, x, parinti, ordine(),
					setare=cale, web=x.get("web") or "", variante=variante(m), drumuri=drumuriRand,
					alte=(tr(cuv), cuv) if cuv else (), sinonime=dictionar.get(cd, ""), cheieDictionar=cd))
				yield
		for nume, ident, _greut in ext:
			intrari.append(Intrare("e:%s:%s" % (nod.get("key") or "", ident), "extensie", nume, nume, drum, ident, None,
				parinti, ordine(), variante=(nume,) + _numeCautate(ident), drumuri=drumuri))

	yield from umbla(principal, [principal], [], [], 0)
	intrari.extend((yield from _raspunsuriInEtape(intrari, tr, trRo, dictionar, ordine, trEn)))
	return Index(intrari)


def intrareMeniu(cheie, config=None, SystemInfo=None, tr=None, extensii=None):
	"""PRE2412A: one entry of the menu ("m:<entryID>"), as index().dupaCheie(cheie) gives it, without the index. The BLUE list
	needed the names of the rows chosen by the person and built the whole index of "Search in menu" for them on the
	interface thread (the texts of every setting, in three languages, and the extensions): 1-14 s at the first press
	of the key on SF8008 and Novaler 4K PRO. Only what a list shows and deschide() opens is filled in, not the
	words of the search. None = not in the menu of now."""
	if not cheie or not cheie.startswith("m:"):
		return None
	cautat = cheie[2:]
	if not cautat or cautat in ID_PROPRII:
		return None
	if config is None:
		from Components.config import config
	if SystemInfo is None:
		try:
			from Components.SystemInfo import SystemInfo
		except Exception:
			SystemInfo = {}
	if cautat == "video_hds_afisaj" and SystemInfo.get("HdsAfisaj"):
		return None
	radM = _grupeaza(_radacina(caleMeniu())[0], config)
	principal = radM.find("menu") if radM is not None else None
	if principal is None:
		return None
	tr = tr or _tr
	extensii = _extensiiMeniu if extensii is None else extensii
	nivel = nivelUtilizator(config)
	gasite = []

	def identitate(nod):
		return nod.get("entryID") or nod.get("key") or ""

	def umbla(nod, parinti, adancime):
		if adancime > MAX_ADANCIME:
			return
		for x in copiiVizibili(nod, nivel, SystemInfo):
			ident = identitate(x)
			if ident == cautat:
				gasite.append((x, parinti))
			if x.tag == "menu" and ident not in ID_PROPRII:
				umbla(x, parinti + [x], adancime + 1)

	def ascunsa(x, parinti):
		"""An extension attached to a menu under the name of one of its rows takes the place of that row (as in the index)."""
		for parinte, copil in zip(parinti, parinti[1:] + [x]):
			try:
				if identitate(copil) in set(e[1] for e in extensii(parinte) or []):
					return True
			except Exception as eroare:
				_jurnal("extensii: %s" % eroare)
		return False

	umbla(principal, [principal], 0)
	# the last one, which is the one the index keeps
	gasit = next((g for g in reversed(gasite) if not ascunsa(*g)), None)
	if gasit is None:
		return None
	x, parinti = gasit

	def nume(nod):
		text = nod.get("text") or ""
		if not text:
			t = tinta(nod)
			if t and t["fel"] == "setup" and t["id"]:
				radS = _radacina(caleSetup())[0]
				for s in radS.iter("setup") if radS is not None else ():
					if s.get("key") == t["id"]:
						text = s.get("title", "")
		return tr(text)

	n = nume(x)
	t = tinta(x) if x.tag != "menu" else None
	return Intrare(cheie, "grup" if x.tag == "menu" else "intrare", _textNod(x, tr, n), n, [nume(p) for p in parinti[1:]],
		cautat, x, parinti, 0, setup=t["id"] if t and t["fel"] == "setup" else "", web=x.get("web") or "")


def _raspunsuri(intrari, tr, trRo, dictionar, ordine, trEn=None):
	return _pana_la_capat(_raspunsuriInEtape(intrari, tr, trRo, dictionar, ordine, trEn))


def _raspunsuriInEtape(intrari, tr, trRo, dictionar, ordine, trEn=None):
	"""CAU0512A: FAQ answers (Components/HdsCautaRaspunsuri.py) as "answer" type entries; one appears only
	when at least one of its targets is in the current menu or has a fix. data = {"answer", "target"}."""
	try:
		from Components import HdsCautaRaspunsuri as R
	except ImportError:
		return []
	trEn = trEn or (lambda t: t)
	dupaCheie = dict((i.cheie, i) for i in intrari)
	rez = []
	drum = [tr(R.TITLU_DRUM)]
	for r in R.RASPUNSURI:
		tinta = None
		for k in r.get("tinte", ()):
			if k in dupaCheie:
				tinta = dupaCheie[k]
				break
		if tinta is None and not r.get("repara"):
			continue
		cd = "a:" + r["id"]
		rez.append(Intrare(cd, "raspuns", tr(r["titlu"]), tr(r["titlu"]), drum, "", None, [], ordine(),
			ajutor=tr(r["text"]), variante=(tr(r["titlu"]), r["titlu"], trRo(r["titlu"]), trEn(r["titlu"])), drumuri=(),
			alte=(tr(r["cuvinte"]), r["cuvinte"]), sinonime=dictionar.get(cd, ""), cheieDictionar=cd,
			date={"raspuns": r, "tinta": tinta}))
		yield
	return rez


def _instantaneu(radMeniu, radSetup, SystemInfo, config):
	"""What can hide or show rows without changing files: SystemInfo named in requires= and the
	result of each conditional=."""
	nume, conditii = set(), []
	for rad in (radMeniu, radSetup):
		if rad is None:
			continue
		for x in rad.iter():
			# each key from requires= (REV0212B: and those with ';', without "!"; a config.* setting with its value).
			for r in (x.get("requires") or "").split(";"):
				r = r.strip().lstrip("!").strip()
				if r:
					nume.add(r)
			c = x.get("conditional")
			if c:
				conditii.append(c)
	return (tuple((n, cerintaSetup(n, SystemInfo, config)) for n in sorted(nume)),
		tuple(conditieAdevarata(c, config) for c in conditii))


def calePluginuri():
	if CALE_PLUGINURI:
		return CALE_PLUGINURI
	try:
		from Tools.Directories import resolveFilename, SCOPE_PLUGINS
		return resolveFilename(SCOPE_PLUGINS)
	except Exception:
		return "/usr/lib/enigma2/python/Plugins"


def _fisierPlugin(plugin, radacina):
	# Only paths installed under the plugin root, no symlinks outside it.
	parti = plugin.split("/")
	if len(parti) != 2 or not all(_NUME_PLUGIN.fullmatch(p) for p in parti):
		return None
	baza = os.path.realpath(radacina)
	cale = os.path.realpath(os.path.join(baza, *parti, "setup.xml"))
	try:
		return cale if os.path.commonpath((baza, cale)) == baza else None
	except ValueError:
		return None


def _xmlPlugin(cale):
	# Limited reading and tree; entity declarations are rejected before parsing.
	try:
		st = os.stat(cale)
		semn = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
		vechi = _XML_PLUGIN.get(cale)
		if vechi is not None and vechi[0] == semn:
			return vechi[1]
		rad = None
		if st.st_size <= MAX_XML_PLUGIN:
			with open(cale, "rb") as f:
				date = f.read(MAX_XML_PLUGIN + 1)
			# NUL removal also catches declarations in UTF-16 or UTF-32.
			control = date.replace(b"\x00", b"").upper()
			if len(date) <= MAX_XML_PLUGIN and b"<!DOCTYPE" not in control and b"<!ENTITY" not in control:
				rad = ET.fromstring(date)
				for nr, _nod in enumerate(rad.iter()):
					if nr >= MAX_NODURI_PLUGIN:
						rad = None
						break
		_XML_PLUGIN[cale] = (semn, rad)
		return rad
	except (ValueError, LookupError, ET.ParseError):
		_XML_PLUGIN[cale] = (semn, None)
		return None
	except OSError:
		_XML_PLUGIN.pop(cale, None)
		return None


class _EcranPlugin:
	# XML snapshot and gettext texts; contains no Enigma2 objects.
	def __init__(self, nod, domeniu):
		from gettext import dgettext
		self.nod = nod
		self.traduceri = {}
		for x in nod.iter():
			for atribut in ("title", "text", "description"):
				text = x.get(atribut)
				if text and text not in self.traduceri:
					try:
						self.traduceri[text] = dgettext(domeniu, text)
					except Exception:
						self.traduceri[text] = text

	def get(self, *args):
		return self.nod.get(*args)

	def __iter__(self):
		return iter(self.nod)


def _ecranePlugin(radacina, urmarire=None):
	# Files only: no plugin imported or called, not even for metadata.
	rez, vazute, identificatori = [], set(), set()
	buget = MAX_DOSARE_PLUGIN
	octeti = MAX_XML_TOTAL_PLUGIN
	if urmarire is not None:
		urmarire[radacina] = _semnXmlSauLipsa(radacina)
	try:
		categorii = sorted(os.listdir(radacina))
	except OSError:
		categorii = []
	for cat in categorii[:MAX_DOSARE_PLUGIN]:
		if not _NUME_PLUGIN.fullmatch(cat):
			continue
		if urmarire is not None:
			caleCat = os.path.join(radacina, cat)
			urmarire[caleCat] = _semnXmlSauLipsa(caleCat)
		try:
			nume = sorted(os.listdir(os.path.join(radacina, cat)))
		except OSError:
			continue
		for n in nume[:buget]:
			buget -= 1
			if urmarire is not None and _NUME_PLUGIN.fullmatch(n):
				lexical = os.path.join(radacina, cat, n)
				urmarire[lexical] = _semnXmlSauLipsa(lexical)
				lexical = os.path.join(lexical, "setup.xml")
				urmarire[lexical] = _semnXmlSauLipsa(lexical)
			cale = _fisierPlugin(cat + "/" + n, radacina)
			if urmarire is not None and cale:
				urmarire[cale] = _semnXmlSauLipsa(cale)
			if not cale or not os.path.isfile(cale):
				continue
			try:
				marime = os.path.getsize(cale)
			except OSError:
				continue
			if marime > MAX_XML_PLUGIN or marime > octeti:
				continue
			octeti -= marime
			vazute.add(cale)
			rad = _xmlPlugin(cale)
			if rad is None:
				continue
			for x in rad.findall("setup"):
				cheie = x.get("key") or ""
				ident = "%s/%s/%s" % (cat, n, cheie)
				if not _NUME_PLUGIN.fullmatch(cheie) or len(ident) > 80 or ident in identificatori:
					continue
				if any((y.text or "").strip().startswith("config.") for y in x.iter("item")):
					identificatori.add(ident)
					rez.append((ident, cat + "/" + n, _EcranPlugin(x, n)))
				if len(rez) >= MAX_PLUGINURI:
					break
			if len(rez) >= MAX_PLUGINURI:
				break
		if len(rez) >= MAX_PLUGINURI or buget <= 0:
			break
	for cale in list(_XML_PLUGIN):
		if cale not in vazute:
			del _XML_PLUGIN[cale]
	return rez


def _lectorPlugin():
	global _LECTOR_PLUGIN
	if _LECTOR_PLUGIN is None:
		from concurrent.futures import ThreadPoolExecutor
		_LECTOR_PLUGIN = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hds-cauta-xml")
	return _LECTOR_PLUGIN


def _publicaPluginuri():
	import time
	# Only the main thread publishes data and touches config objects.
	global _LECTURA_PLUGIN, _REZULTAT_PLUGIN, _ULTIMA_SCANARE_PLUGIN
	if _LECTURA_PLUGIN is None:
		return
	viitor, generatie = _LECTURA_PLUGIN
	if not viitor.done():
		if _CEAS_PLUGIN is not None:
			_CEAS_PLUGIN.start(50, True)
		return
	_LECTURA_PLUGIN = None
	try:
		rezultat = viitor.result()
	except Exception:
		rezultat = ()
	if generatie != _GENERATIE_PLUGIN:
		_actualizeazaPluginuri(fortat=True)
		return
	if generatie == _GENERATIE_PLUGIN:
		_REZULTAT_PLUGIN = tuple(rezultat)
		_ULTIMA_SCANARE_PLUGIN = time.monotonic()
		if _CONTEXT_PLUGIN:
			_cuPluginuri(*_CONTEXT_PLUGIN)


def _actualizeazaPluginuri(fortat=False):
	import time
	global _LECTURA_PLUGIN, _RADACINA_PLUGIN, _GENERATIE_PLUGIN
	global _ULTIMA_SCANARE_PLUGIN, _REZULTAT_PLUGIN, _CEAS_PLUGIN
	radacina = calePluginuri()
	if radacina != _RADACINA_PLUGIN:
		_RADACINA_PLUGIN = radacina
		_GENERATIE_PLUGIN += 1
		_REZULTAT_PLUGIN = ()
		_ULTIMA_SCANARE_PLUGIN = 0.0
	_publicaPluginuri()
	acum = time.monotonic()
	if _LECTURA_PLUGIN is not None or (not fortat and acum - _ULTIMA_SCANARE_PLUGIN < 2.0):
		return
	_ULTIMA_SCANARE_PLUGIN = acum
	_LECTURA_PLUGIN = (_lectorPlugin().submit(_ecranePlugin, radacina), _GENERATIE_PLUGIN)
	if _CEAS_PLUGIN is None:
		try:
			from enigma import eTimer
			_CEAS_PLUGIN = eTimer()
			_CEAS_PLUGIN.callback.append(_publicaPluginuri)
		except (ImportError, AttributeError):
			pass
	if _CEAS_PLUGIN is not None:
		_CEAS_PLUGIN.start(50, True)


def _includePlugin(nod, config, SystemInfo, conditionale=True):
	for cerinta in (nod.get("requires") or "").split(";"):
		cerinta = cerinta.strip()
		if not cerinta:
			continue
		negat = cerinta.startswith("!")
		nume = cerinta[1:].strip() if negat else cerinta
		if nume.startswith("config."):
			el = element(nume, config)
			if el is None:
				return False
			v = getattr(el, "value", None)
			activ = bool(v) and str(v).lower() not in ("0", "disable", "false", "no", "off")
		else:
			activ = bool(SystemInfo.get(nume, False))
		if activ == negat:
			return False
	cond = nod.get("conditional")
	return not conditionale or not cond or conditieAdevarata(cond, config)


def _setariWebPlugin(nod, config, SystemInfo):
	# Web shows all branches, with a common limit of 80 rows.
	# Links lead only to rows within the limit and its grammar.
	vazute = set()
	stiva = [iter(nod)]
	while stiva:
		x = next(stiva[-1], None)
		if x is None:
			stiva.pop()
		elif x.tag == "if":
			stiva.append(iter(x))
		elif x.tag == "item" and _includePlugin(x, config, SystemInfo, conditionale=False):
			cale = (x.text or "").strip()
			if not cale.startswith("config.") or not all(_PARTE_PLUGIN.fullmatch(p) for p in cale.split(".")[1:]):
				continue
			el = element(cale, config)
			if el is not None and felSetare(el) is not None:
				vazute.add(cale)
				if len(vazute) >= MAX_RANDURI_PLUGIN:
					break
	return vazute


def _randuriPlugin(nod, config, SystemInfo, adancime=0):
	# As Setup.addIf, without arbitrary expressions or access to screen state.
	if adancime > MAX_ADANCIME:
		return
	for x in nod:
		if x.tag == "if":
			activ = _includePlugin(x, config, SystemInfo)
			gasit = activ
			for copil in x:
				if copil.tag == "elif":
					activ = not gasit and _includePlugin(copil, config, SystemInfo)
					gasit = gasit or activ
				elif copil.tag == "else":
					activ, gasit = not gasit, True
				elif activ:
					yield from _randuriPlugin([copil], config, SystemInfo, adancime + 1)
		elif x.tag == "item" and _includePlugin(x, config, SystemInfo):
			cale = (x.text or "").strip()
			el = element(cale, config)
			if el is not None and felSetare(el) is not None:
				yield x, cale


def _cuPluginuri(baza, config, SystemInfo, tr, trRo, trEn=None, ecranePregatite=None):
	return _pana_la_capat(_cuPluginuriInEtape(baza, config, SystemInfo, tr, trRo, trEn, ecranePregatite))


def _cuPluginuriInEtape(baza, config, SystemInfo, tr, trRo, trEn=None, ecranePregatite=None):
	"""Only `baza` and _INDEX_PLUGIN are changed, both after the last step (VIT2212A)."""
	trEn = trEn or (lambda t: t)
	from hashlib import sha256
	ecrane = []
	for ident, plugin, nod in (_REZULTAT_PLUGIN if ecranePregatite is None else ecranePregatite):
		randuri, vazute = [], set()
		web = _setariWebPlugin(nod, config, SystemInfo)
		for x, cale in _randuriPlugin(nod, config, SystemInfo):
			if cale in vazute or cale not in web:
				continue
			vazute.add(cale)
			randuri.append((x, cale))
			if len(randuri) >= MAX_RANDURI_PLUGIN:
				break
		if randuri:
			ecrane.append((ident, plugin, nod, randuri))
		yield
	if not hasattr(baza, "_intrariImagine"):
		baza._intrariImagine = list(baza.intrari)
	baza._pluginuri = True
	if not ecrane:
		if not getattr(baza, "_arePluginuri", False):
			return baza
		baza._arePluginuri = False
		baza.intrari = list(baza._intrariImagine)
		baza._chei = {i.cheie: i for i in baza.intrari}
		_INDEX_PLUGIN.clear()
		return baza
	semn = (id(baza), tuple((ident, id(nod), tuple((id(x), cale) for x, cale in randuri))
		for ident, plugin, nod, randuri in ecrane))
	if _INDEX_PLUGIN.get("semn") == semn:
		return _INDEX_PLUGIN["index"]
	intrari = list(baza._intrariImagine)
	for ident, plugin, nod, randuri in ecrane:
		domeniu = plugin.split("/")[-1]

		def tradu(text):
			if not text:
				return ""
			try:
				t = nod.traduceri.get(text, text)
			except Exception:
				t = text
			return t if t != text else tr(text)

		titlu = tradu(nod.get("title") or "")
		drum = [tr(N_("Pluginuri")), domeniu, titlu]
		# Own XML target keeps the plugin; no plugin code executed.
		tintaPlugin = ET.Element("item", {"hdsPlugin": plugin})
		for x, cale in randuri:
			m = x.get("text") or ""
			nume = tradu(m)
			date = x.get("data")
			if date and nume.count("%s") == len(date.split(",")):
				try:
					nume = nume % tuple(date.split(","))
				except (ValueError, TypeError):
					pass
			ajutor = tradu(x.get("description") or "")
			cheie = "p:%s:%s" % (ident, sha256(cale.encode("utf-8")).hexdigest()[:24])
			intrari.append(Intrare(cheie, "rand", _textNod(x, tradu, nume), nume,
				drum, ident, tintaPlugin, [], len(intrari) + 1, setup=ident, setare=cale, ajutor=ajutor,
				variante=(nume, m, trRo(m), trEn(m)), drumuri=drum, alte=(ajutor,)))
			intrari[-1]._textSecret = m
			intrari[-1]._configPlugin = config
			intrari[-1]._siPlugin = SystemInfo
			yield
	baza._arePluginuri = True
	baza.intrari = intrari
	baza._chei = {i.cheie: i for i in intrari}
	_INDEX_PLUGIN.update(semn=semn, index=baza)
	return baza


def serviceAppDisponibil(catalog=None):
	"""Local opkg catalog only; does not download or install anything."""
	if catalog is None:
		from Components import HdsPachete
		try:
			catalog = HdsPachete.incarca()
		except Exception as e:                  # damaged opkg files: the search goes on without this row
			_jurnal("ServiceApp: %s" % e)
			return False
	pachet = catalog.pachete.get("enigma2-plugin-systemplugins-serviceapp")
	return bool(pachet is not None and pachet.disponibil and not pachet.instalat)


# WEB2312A: index() asked for that catalog on the interface thread each time: at the BLUE key once for every menu row chosen by the
# user, and at the web page of the list. The catalog reads the control file of every installed package four times (4,400 disk
# calls with 220 packages). The answer is kept and read again on the worker, only when the opkg files have changed.
SERVICEAPP_PAUZA_S = 2
_SERVICEAPP = {"semn": None, "valoare": False, "verificat": None, "lucreaza": False, "cai": None}


def _semnOpkg():
	"""What changes when a source, a list or an installed package changes: a few stats, nothing read."""
	from Components import HdsPachete as P
	stare, liste = _SERVICEAPP["cai"] or (P.Configurare().status_file, P.Configurare().lists_dir)
	parti = [P._generatie_strofe]
	cai = ["/etc/opkg", stare, liste]
	try:
		cai += [os.path.join(liste, nume) for nume in sorted(os.listdir(liste))[:64]]
	except OSError:
		pass
	for cale in cai:
		try:
			st = os.stat(cale)
			parti.append((cale, st.st_mtime_ns, st.st_size))
		except OSError:
			parti.append((cale, None, None))
	return tuple(parti)


def _citesteServiceApp():
	"""On the worker: the answer for the files of now (the catalog is read only when they have changed)."""
	try:
		from Components import HdsPachete as P
	except ImportError:              # the file loaded alone (PC tests)
		return serviceAppDisponibil()
	conf = P.citeste_configurarea()
	_SERVICEAPP["cai"] = (conf.status_file, conf.lists_dir)
	semn = _semnOpkg()
	if semn != _SERVICEAPP["semn"]:
		valoare = serviceAppDisponibil()
		# files changed during the reading: the answer is good for now, and it is read again at the next check
		_SERVICEAPP.update(valoare=valoare, semn=semn if _semnOpkg() == semn else None)
	return _SERVICEAPP["valoare"]


def serviceAppLipsa():
	"""True only when it is known that this receiver neither has ServiceApp nor can take it from its feed (the SH4 receivers): its files, and the catalog read from
	at least one downloaded list. Before that, False: nothing is hidden because the lists have not come yet."""
	if os.path.isdir("/usr/lib/enigma2/python/Plugins/SystemPlugins/ServiceApp") or serviceAppAcum():
		return False
	semn = _SERVICEAPP["semn"]
	return semn is not None and len(semn) > 4          # _semnOpkg: the generation, /etc/opkg, the status file, the folder, then the lists


def _serviceAppPeFir():
	try:
		_citesteServiceApp()
	except Exception as e:
		_jurnal("ServiceApp: %s" % e)
	finally:
		_SERVICEAPP["lucreaza"] = False


def serviceAppAcum():
	"""serviceAppDisponibil() for a caller on the interface thread: the last answer. Before the first one, the catalog kept by the
	Extensions screen (read in the boot stage) gives it; a change of the opkg files is read on the worker, for the next call."""
	acum = monotonic()
	if _SERVICEAPP["verificat"] is not None and 0 <= acum - _SERVICEAPP["verificat"] < SERVICEAPP_PAUZA_S:
		return _SERVICEAPP["valoare"]
	_SERVICEAPP["verificat"] = acum
	try:
		if _semnOpkg() != _SERVICEAPP["semn"] and not _SERVICEAPP["lucreaza"]:
			lucru = sys.modules.get("Components.HdsExtensiiLucru")
			publicat = lucru.catalogPublicat() if lucru is not None else None
			if publicat is not None:
				_SERVICEAPP["valoare"] = serviceAppDisponibil(publicat[0])
			_SERVICEAPP["lucreaza"] = True
			_lectorPlugin().submit(_serviceAppPeFir)
	except Exception as e:
		_SERVICEAPP["lucreaza"] = False
		_jurnal("ServiceApp: %s" % e)
	return _SERVICEAPP["valoare"]


def _includeServiceApp(idx, disponibil, tr=None):
	if not disponibil:
		return idx
	tr = tr or _tr
	titlu = "ServiceApp: %s" % tr(N_("Instalează"))
	nod = ET.Element("item")
	ET.SubElement(nod, "screen", {"module": "HdsExtensii", "screen": "HdsExtensii"}).text = '"cautare", "ServiceApp"'
	intrare = Intrare("d:serviceapp", "intrare", titlu, titlu, [tr(N_("Extensii"))], "hds_serviceapp_descarcare",
		nod, [], len(idx.intrari) + 1, web="/extensions?cauta=ServiceApp", variante=(titlu, "ServiceApp"))
	idx.intrari.append(intrare)
	idx._chei[intrare.cheie] = intrare
	return idx


def index(config=None, SystemInfo=None, limba=None, tr=None, trRo=None, fortat=False, trEn=None):
	"""Current index, remade only when something that makes it has changed (see file header)."""
	if config is None:
		from Components.config import config
	if SystemInfo is None:
		try:
			from Components.SystemInfo import SystemInfo
		except Exception:
			SystemInfo = {}
	radM, semnM = _radacina(caleMeniu())
	radM = _grupeaza(radM, config)
	radS, semnS = _radacina(caleSetup())
	nivel = nivelUtilizator(config)
	if limba is None:
		limba = limbaMeniului()
	dictionar = citesteDictionar(limba=limba)
	descarcareServiceApp = serviceAppAcum()
	semn = (caleMeniu(), caleSetup(), limba, nivel, semnM, semnS, _instantaneu(radM, radS, SystemInfo, config),
		_VERSIUNE[0], generatieDictionar(dictionar), trEn or traducereEn(), descarcareServiceApp, _grupari(config))
	if not fortat and _INDEX["index"] is not None and _INDEX["semn"] == semn:
		idx = _INDEX["index"]
	else:
		idx = construieste(radM, radS, nivel, SystemInfo, config, tr=tr, trRo=trRo or traducereRo(),
			dictionar=dictionar, trEn=trEn or traducereEn())
		_includeServiceApp(idx, descarcareServiceApp, tr)
		_INDEX.update(semn=semn, index=idx)
	global _CONTEXT_PLUGIN
	_actualizeazaPluginuri(fortat=fortat)
	_CONTEXT_PLUGIN = (idx, config, SystemInfo, tr or _tr, trRo or traducereRo(), trEn or traducereEn())
	return _cuPluginuri(*_CONTEXT_PLUGIN)


def _semnXml(cale):
	st = os.stat(cale)
	return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def _semnXmlSauLipsa(cale):
	try:
		return _semnXml(cale)
	except OSError:
		return None


def _citesteIndexXml(cai, limba):
	"""Disk/XML only on the existing single executor, no config or GUI objects.
	State before/after the entire batch rejects file replacement during parsing.
	Corrupt XML is cached until changed, but does not become an empty index."""
	radacini, semne = [], []
	for cale in cai[:2]:
		semn = _semnXml(cale)
		vechi = _XML_PREGATIT.get(cale)
		if vechi is None or vechi[0] != semn:
			try:
				rad, eroare = ET.parse(cale).getroot(), None
			except Exception as e:
				rad, eroare = None, str(e)
			vechi = (semn, rad, eroare)
			_XML_PREGATIT[cale] = vechi
		radacini.append(vechi[1])
		semne.append(semn)
	# Reuses JRL reader and limits, including plugin XML cache.
	urmarire = {}
	pluginuri = tuple(_ecranePlugin(cai[2], urmarire))
	if tuple(_semnXml(c) for c in cai[:2]) != tuple(semne):
		return None
	if any(_semnXmlSauLipsa(c) != semn for c, semn in urmarire.items()):
		return None
	for cale in cai[:2]:
		if _XML_PREGATIT[cale][2] is not None:
			raise ValueError(_XML_PREGATIT[cale][2])
	# CAU0512A: synonyms (files only, on worker); no {} package and everything as before.
	try:
		dictionar = citesteDictionar(limba=limba)
	except Exception as e:
		_jurnal("dictionarul: %s" % e)
		dictionar = {}
	# No unlimited retention of old paths after source changes.
	for cale in list(_XML_PREGATIT):
		if cale not in cai[:2]:
			del _XML_PREGATIT[cale]
	return tuple(radacini), tuple(semne), pluginuri, dictionar, _citesteServiceApp()


def _contextIndex(cerere):
	config, si, limba, tr, trRo = cerere[1:6]
	trEn = cerere[7] if len(cerere) > 7 else None
	if config is None:
		from Components.config import config
	if si is None:
		try:
			from Components.SystemInfo import SystemInfo as si
		except ImportError:
			si = {}
	return (config, dict(si), limbaMeniului() if limba is None else limba,
		tr or _tr, trRo or traducereRo(), trEn or traducereEn())


def _caiIndex():
	# SCOPE_SKIN/SCOPE_PLUGINS are fixed paths; does not resolve current skin.
	return (caleMeniu(), caleSetup(), calePluginuri())


def _pornesteIndex():
	global _PREGATIRE, _CEAS_INDEX
	if _PREGATIRE is not None or not _ASTEAPTA_INDEX:
		return
	if _CEAS_INDEX is None:
		from enigma import eTimer
		_CEAS_INDEX = eTimer()
		_CEAS_INDEX.callback.append(_publicaIndex)
	cai, limba = _caiIndex(), limbaMeniului()
	try:
		viitor = _lectorPlugin().submit(_citesteIndexXml, cai, limba)
	except Exception as e:
		from concurrent.futures import Future
		viitor = Future()
		viitor.set_exception(e)
	_PREGATIRE = (viitor, _EPOCA_INDEX, cai, limba)
	_CEAS_INDEX.start(50, True)


def _indexDinXml(date, cerere):
	return _pana_la_capat(_indexDinXmlInEtape(date, cerere))


def _semnIndex(date, cerere, context):
	"""Steps; returns (what the index is made of, menu extensions). The sign holds everything outside the files that can change the
	index: settings, SystemInfo, menu extensions, translations."""
	radacini, semne, pluginuri = date[:3]
	dictionar = date[3] if len(date) > 3 else {}
	descarcareServiceApp = date[4] if len(date) > 4 else False
	config, si, limba, tr, trRo, trEn = context
	radM, radS = radacini
	radM = _grupeaza(radM, config)
	extensii = {}
	for n in radM.iter("menu"):
		extensii[id(n)] = tuple(_extensiiMeniu(n))
		yield
	def eligibile(rad):
		rez = []
		for x in rad.iter('item'):
			cale = (x.text or '').strip()
			if cale.startswith('config.'):
				rez.append((cale, felSetare(element(cale, config))))
				yield
		return tuple(rez)
	semnPlugin = []
	for ident, plugin, n in pluginuri:
		semnPlugin.append((ident, plugin, id(n.nod), tuple(sorted(n.traduceri.items())), _instantaneu(None, n.nod, si, config),
			(yield from eligibile(n.nod))))
	randuri = yield from eligibile(radS)
	# the values that hide or show rows, all at once
	return (_EPOCA_INDEX, _caiIndex(), semne, id(config), limba, nivelUtilizator(config),
		_instantaneu(radM, radS, si, config), randuri, _VERSIUNE[0], tuple(semnPlugin),
		tuple(extensii.items()), tr, trRo, trEn, generatieDictionar(dictionar), descarcareServiceApp, _grupari(config)), extensii


def _indexDinXmlInEtape(date, cerere):
	"""The index for a request, in steps. Config, SystemInfo, menu extensions and translations are read here, on their thread. Between
	two steps the user may change a setting, so the sign is made again at the end: an index with parts from before and from
	after a change is not published, it is built once more (the last try in one piece, as before VIT2212A)."""
	radacini, _semne, pluginuri = date[:3]
	dictionar = date[3] if len(date) > 3 else {}
	descarcareServiceApp = date[4] if len(date) > 4 else False
	radM, radS = radacini
	if radM.find("menu") is None:
		raise ValueError("menu.xml fara meniu principal")
	for incercare in range(INCERCARI_INDEX):
		dintr_o_bucata = incercare == INCERCARI_INDEX - 1
		context = _contextIndex(cerere)
		config, si, limba, tr, trRo, trEn = context
		grupat = _grupeaza(radM, config)
		pasi = _semnIndex(date, cerere, context)
		semn, extensii = _pana_la_capat(pasi) if dintr_o_bucata else (yield from pasi)
		if _INDEX_PREGATIT["semn"] == semn:
			return _INDEX_PREGATIT["index"]
		pasi = _construiesteInEtape(grupat, radS, nivelUtilizator(config), si, config, tr=tr, trRo=trRo,
			extensii=lambda nod: extensii.get(id(nod), ()), dictionar=dictionar, trEn=trEn)
		idx = _pana_la_capat(pasi) if dintr_o_bucata else (yield from pasi)
		_includeServiceApp(idx, descarcareServiceApp, tr)
		pasi = _cuPluginuriInEtape(idx, config, si, tr, trRo, trEn, ecranePregatite=pluginuri)
		if dintr_o_bucata:
			_pana_la_capat(pasi)
			break
		yield from pasi
		context = _contextIndex(cerere)
		if (yield from _semnIndex(date, cerere, context))[0] == semn:
			break
	# A provided index is complete and no longer modified by search/dupaCheie.
	idx._pluginuri = False
	_INDEX_PREGATIT.update(semn=semn, index=idx)
	# the first OK on a plugin row asks poateDeschide(), whose own reading of the plugins is only started then
	global _RADACINA_PLUGIN, _REZULTAT_PLUGIN
	_RADACINA_PLUGIN, _REZULTAT_PLUGIN = calePluginuri(), tuple(pluginuri)
	# CAU0512A: vocabulary and bigrams of the second pass are made on the worker, while the user hasn't typed yet (~0.2s
	# + ~0.7s with dictionary on a loaded Cortex-A7); if the user searches before, the search does it, just as well.
	try:
		_lectorPlugin().submit(_incalzeste, idx)
	except Exception as e:
		_jurnal("pregatirea vocabularului: %s" % e)
	return idx


def _incalzeste(idx):
	"""On worker: only Python index data (entry words), nothing from enigma2."""
	voc, _seturi = idx.vocabular()
	voc._indexBigrame()


def _lotVechi(epoca, cai, limba):
	return epoca != _EPOCA_INDEX or cai != _caiIndex() or limba != limbaMeniului()


def _indecsiInEtape(lot, date):
	"""Steps; returns {id(request): (request, index, error)} for the requests that wait for this batch, or None when it is no longer good."""
	_viitor, epoca, cai, limba = lot
	facuti = {}
	for cerere in list(_ASTEAPTA_INDEX):
		if cerere not in _ASTEAPTA_INDEX:
			continue
		if _lotVechi(epoca, cai, limba):
			return None
		idx = err = None
		pasi = _indexDinXmlInEtape(date, cerere)
		try:
			while True:
				try:
					next(pasi)
				except StopIteration as gata:
					idx = gata.value
					break
				yield
				if epoca != _EPOCA_INDEX:
					return None
				if cerere not in _ASTEAPTA_INDEX:
					# the screen was closed in the meantime
					break
		except Exception as e:
			idx, err = None, e
		facuti[id(cerere)] = (cerere, idx, err)
	return facuti


def _publicaIndex():
	"""UI pump; no state/open/parse and no Future.result that waits. Builds in slices of FELIE_INDEX_S."""
	global _PREGATIRE
	lot = _PREGATIRE
	if lot is None:
		return
	viitor, epoca, cai, limba = lot
	if not viitor.done():
		_CEAS_INDEX.start(50, True)
		return
	if _lotVechi(epoca, cai, limba):
		_LUCRU_INDEX.update(lot=None, pasi=None)
		_PREGATIRE = None
		_pornesteIndex()
		return
	try:
		date, eroare = viitor.result(), None
	except Exception as e:
		date, eroare = None, e
	if date is None and eroare is None:
		_PREGATIRE = None
		_pornesteIndex()
		return
	facuti = None
	if eroare is None:
		if _LUCRU_INDEX["lot"] is not lot:
			_LUCRU_INDEX.update(lot=lot, pasi=_indecsiInEtape(lot, date))
		pasi, limita = _LUCRU_INDEX["pasi"], monotonic() + FELIE_INDEX_S
		try:
			while True:
				next(pasi)
				if monotonic() >= limita:
					_CEAS_INDEX.start(PAUZA_INDEX_MS, True)
					return
		except StopIteration as gata:
			facuti = gata.value
	_LUCRU_INDEX.update(lot=None, pasi=None)
	# Pops the batch before callbacks, which may request another generation/cancel. The requests that came during the
	# slices stay in the queue for the next batch.
	_PREGATIRE = None
	for cerere in [c for c in _ASTEAPTA_INDEX if eroare is not None or facuti and id(c) in facuti]:
		if cerere not in _ASTEAPTA_INDEX:
			continue
		if _lotVechi(epoca, cai, limba):
			break
		idx, err = (None, eroare) if eroare is not None else facuti[id(cerere)][1:]
		_ASTEAPTA_INDEX.remove(cerere)
		gata, cerere[0] = cerere[0], None
		try:
			gata(idx, err)
		except Exception as e:
			_jurnal("publicarea indexului: %s" % e)
	_pornesteIndex()


def pregatesteIndex(la_gata, config=None, SystemInfo=None, limba=None, tr=None, trRo=None, trEn=None):
	"""TV/web interactive path. Callback (complete index, error), only on UI. Returns
	subscription cancellation; does not stop the common worker of other requests.
	Each batch checks files on the worker, including when the index is warm."""
	cerere = [la_gata, config, SystemInfo, limba, tr, trRo, object(), trEn]
	anulat = [False]
	def dupaRo():
		if not anulat[0]:
			_ASTEAPTA_INDEX.append(cerere)
			try:
				_pornesteIndex()
			except Exception as e:
				_ASTEAPTA_INDEX.remove(cerere)
				gata, cerere[0] = cerere[0], None
				gata(None, e)
	anuleazaRo = pregatesteTraducereRo(dupaRo)
	def anuleaza(*args):
		anulat[0] = True
		anuleazaRo()
		if cerere in _ASTEAPTA_INDEX:
			_ASTEAPTA_INDEX.remove(cerere)
		cerere[0] = None
	return anuleaza


def uita():
	"""Index is remade on the next search."""
	global _GENERATIE_PLUGIN, _ULTIMA_SCANARE_PLUGIN, _REZULTAT_PLUGIN, _CONTEXT_PLUGIN
	global _EPOCA_INDEX
	_EPOCA_INDEX += 1
	_INDEX_PREGATIT.update(semn=None, index=None)
	_INDEX.update(semn=None, index=None)
	_INDEX_PLUGIN.clear()
	_GENERATIE_PLUGIN += 1
	_ULTIMA_SCANARE_PLUGIN = 0.0
	_REZULTAT_PLUGIN = ()
	_CONTEXT_PLUGIN = None


# ------------------------------------------------------------------ opening on TV

def _vizibilPlugin(intrare, ecrane, config, si):
	for ident, plugin, nod in ecrane:
		if ident == intrare.setup:
			return intrare.setare in _setariWebPlugin(nod, config, si) and any(
				cale == intrare.setare for _x, cale in _randuriPlugin(nod, config, si))
	return False


def _setupPlugin(nod, configurare, si):
	# Local adapter: Setup remains unchanged for the rest of the image.
	from Screens.Setup import Setup

	class HdsSetupPlugin(Setup):
		def __init__(self, sesiune, setup, plugin=None, PluginLanguageDomain=None):
			self.hdsPlugin = plugin
			# Without plugin=, the constructor does not re-read XML or gettext catalog.
			Setup.__init__(self, sesiune, setup)
			# Plugin keys do not trigger special image screen actions.
			self.setup = plugin + "/" + setup
			self.pluginLanguageDomain = PluginLanguageDomain
			if type(self).__name__ in self.skinName:
				self.skinName.remove(type(self).__name__)

		def refill(self, randuri):
			self.plugin = self.hdsPlugin
			self.xmlPlugin = ET.Element("setupxml")
			self.xmlPlugin.append(nod.nod)
			def tradu(text):
				t = nod.traduceri.get(text, text)
				return t if t != text else _tr(text)
			self.traducere = tradu
			skin = nod.get("skin")
			if skin and skin not in self.skinName:
				self.skinName.insert(0, skin)
			self.pendingHeading = None
			self.addItems(randuri, nod)
			self.setup_title = nod.get("title", "")

		def includeElement(self, x):
			if x.get("conditional"):
				self.conditionale = True
			return _includePlugin(x, configurare, si)

		def addIf(self, randuri, x):
			adancime = getattr(self, "hdsAdancime", 0)
			if adancime >= MAX_ADANCIME:
				return
			self.hdsAdancime = adancime + 1
			try:
				Setup.addIf(self, randuri, x)
			finally:
				self.hdsAdancime = adancime

		def addItems(self, randuri, parinte):
			# Setup receives only validated config paths, never plugin expressions.
			for x in parinte:
				if x.tag == "if":
					self.addIf(randuri, x)
				elif x.tag == "item":
					cale = (x.text or "").strip()
					if cale and (not cale.startswith("config.") or
						not all(_PARTE_PLUGIN.fullmatch(p) for p in cale.split(".")[1:])):
						continue
					if cale and element(cale, configurare) is None:
						continue
					copie = ET.Element("item", dict(x.attrib))
					copie.text = cale
					# Level does not hide settings in plugin screens.
					copie.set("level", "0")
					Setup.addItems(self, randuri, [copie])

	return HdsSetupPlugin


class DeschiderePlugin:
	# Control remains on the main thread; future reads only XML.
	def __init__(self, sesiune, intrare, config, deschide, laDeschidere):
		from enigma import eTimer
		self.sesiune, self.intrare, self.config = sesiune, intrare, config
		self.ecran = getattr(sesiune, "current_dialog", None)
		self.generatie = _GENERATIE_PLUGIN
		self.deschide, self.laDeschidere = deschide, laDeschidere
		self.terminat, self.rezultat = False, None
		self.viitor = _lectorPlugin().submit(_ecranePlugin, calePluginuri())
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		_DESCHIDERI_PLUGIN.append(self)
		self.ceas.start(50, True)

	def anuleaza(self, *args):
		self.terminat = True
		self.viitor.cancel()
		self.ceas.stop()
		if self in _DESCHIDERI_PLUGIN:
			_DESCHIDERI_PLUGIN.remove(self)
		self.deschide = self.laDeschidere = None

	def actualizeaza(self):
		if self.terminat:
			return
		if not self.viitor.done():
			self.ceas.start(50, True)
			return
		try:
			ecrane = self.viitor.result()
			if (self.generatie == _GENERATIE_PLUGIN
				and getattr(self.sesiune, "current_dialog", None) is self.ecran
				and _vizibilPlugin(self.intrare, ecrane, self.config,
					getattr(self.intrare, "_siPlugin", {}))):
				nod = next(n for ident, plugin, n in ecrane if ident == self.intrare.setup)
				self.rezultat = self.deschide(nod)
		except Exception:
			self.rezultat = None
		callback = self.laDeschidere
		self.anuleaza()
		if callback is not None:
			callback(self.rezultat)


def poateDeschide(intrare):
	"""(is the screen itself opened?, type): "screen" (entry screen, with row selected), "menu" (menu
	containing it, with cursor on it: <code>, stop, extensions) or "submenu" (a menu)."""
	if intrare.nod is not None and intrare.nod.get("hdsPlugin"):
		_actualizeazaPluginuri()
		return _vizibilPlugin(intrare, _REZULTAT_PLUGIN,
			getattr(intrare, "_configPlugin", None), getattr(intrare, "_siPlugin", {})), "ecran"
	if intrare.fel == "grup":
		return True, "submeniu"
	if intrare.fel == "raspuns":
		return True, "raspuns"
	if intrare.fel == "extensie":
		return False, "meniu"
	if seDeschideDirect(tinta(intrare.nod)):
		return True, "ecran"
	return False, "meniu"


def gasesteRandul(dlg, intrare, config=None):
	"""Row index in the settings list of the opened screen (self["config"], ConfigList) or -1: by setting
	(same object), then by row text (without state sign, without uppercase and diacritics)."""
	try:
		randuri = list(dlg["config"].list or [])
	except Exception:
		return -1
	el = element(intrare.setare, config) if intrare.setare else None
	if el is not None:
		for i, r in enumerate(randuri):
			if len(r) > 1 and r[1] is el:
				return i
	cautat = normalizeaza(intrare.nume)
	if cautat:
		for i, r in enumerate(randuri):
			if r and isinstance(r[0], str):
				eticheta = normalizeaza(r[0])
				if eticheta == cautat or eticheta.startswith(cautat + " "):
					return i
	return -1


def pozitioneaza(dlg, intrare, config=None, incercari=4, pas_ms=250):
	"""Cursor on the found row. Screens that fill their list later (after a timer) are retried a few times."""
	i = gasesteRandul(dlg, intrare, config)
	if i >= 0:
		try:
			dlg["config"].setCurrentIndex(i)
			return True
		except Exception as eroare:
			_jurnal("cursorul pe rand: %s" % eroare)
			return False
	if incercari <= 0:
		return False
	try:
		from enigma import eTimer
	except ImportError:
		return False
	ceas = eTimer()
	ramase = [incercari]

	def dinNou():
		j = gasesteRandul(dlg, intrare, config)
		if j >= 0:
			try:
				dlg["config"].setCurrentIndex(j)
			except Exception:
				pass
			return
		ramase[0] -= 1
		if ramase[0] > 0:
			ceas.start(pas_ms, True)
	ceas.callback.append(dinNou)
	dlg.hdsCautaCeas = ceas    # kept alive while the dialog is active
	ceas.start(pas_ms, True)
	return False


def alegeInMeniu(dlg, entryID):
	"""Menu cursor (Screens/Menu.py, "menu" source) on the entry with the given entryID. The menu knows how to select
	it itself (Menu.alegeIntrarea, and in tile mode, where list rows have three entries each); otherwise, by list rows."""
	alege = getattr(dlg, "alegeIntrarea", None)
	if alege is not None:
		try:
			return bool(alege(entryID))
		except Exception as eroare:
			_jurnal("cursorul in meniu: %s" % eroare)
			return False
	try:
		lista = dlg["menu"].list
		for i, x in enumerate(lista):
			if len(x) > 2 and x[2] == entryID:
				dlg["menu"].setIndex(i)
				return True
	except Exception as eroare:
		_jurnal("cursorul in meniu: %s" % eroare)
	return False


def _salveazaLaInchidere(intrare):
	noduri = list(intrare.parinti)
	if intrare.fel == "grup" and intrare.nod is not None:
		noduri.append(intrare.nod)
	return any(n.get("flushConfigOnClose") for n in noduri)


def deschide(sesiune, intrare, laInchidere=None, config=None, laDeschidere=None):
	"""Opens the result. For plugins it returns an asynchronous DeschiderePlugin.
	On close it keeps the menu save and the laInchidere callback.
	laDeschidere receives the dialog or None after XML verification on disk.
	"""
	salveaza = _salveazaLaInchidere(intrare)

	def gata(*rezultat):
		if salveaza:
			try:
				from Components.config import configfile
				getattr(configfile, "saveInBackground", configfile.save)()
			except Exception as eroare:
				_jurnal("salvarea setarilor: %s" % eroare)
		if laInchidere is not None:
			laInchidere(*rezultat)

	merge, fel = poateDeschide(intrare)
	if intrare.nod is not None and intrare.nod.get("hdsPlugin"):
		if not merge:
			return None
		if len(_DESCHIDERI_PLUGIN) >= 4:
			return None
		config = config if config is not None else getattr(intrare, "_configPlugin", None)

		def deschidePlugin(nod):
			plugin = intrare.nod.get("hdsPlugin")
			ecran = _setupPlugin(nod, config, getattr(intrare, "_siPlugin", {}))
			dlg = sesiune.openWithCallback(gata, ecran, intrare.setup.split("/")[-1], plugin=plugin,
				PluginLanguageDomain=plugin.split("/")[-1])
			if dlg is not None:
				pozitioneaza(dlg, intrare, config)
			return dlg

		return DeschiderePlugin(sesiune, intrare, config, deschidePlugin, laDeschidere)
	if fel == "submeniu":
		from Screens.Menu import Menu
		return sesiune.openWithCallback(gata, Menu, intrare.nod)
	if fel == "raspuns":
		from Components import HdsCautaRaspunsuri
		return HdsCautaRaspunsuri.deschide(sesiune, intrare, laInchidere=gata, config=config)
	if not merge:
		from Screens.Menu import Menu
		dlg = sesiune.openWithCallback(gata, Menu, intrare.parinti[-1])
		if dlg is not None:
			alegeInMeniu(dlg, intrare.entryID)
		return dlg
	t = tinta(intrare.nod)
	if t["fel"] == "setup":
		from Screens.Setup import Setup
		dlg = sesiune.openWithCallback(gata, Setup, t["id"])
	else:
		import importlib
		modul = importlib.import_module("Screens." + t["modul"])
		dlg = sesiune.openWithCallback(gata, getattr(modul, t["ecran"]), *t["argumente"])
	if dlg is not None and intrare.fel == "rand":
		pozitioneaza(dlg, intrare, config)
	return dlg
