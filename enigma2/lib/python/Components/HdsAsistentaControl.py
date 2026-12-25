# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaControl.py: the control part of Remote Assistance (level B, "Full control"): the text of the screen opened on
# the receiver (op "screen"), remote control keys (op "keys"), and writing in a text field (op "text"). With the screen
# text and keys, the team does through menus whatever the user would do with the remote control.
#
# The team sees all menus and all values, except passwords: they become *** (text) or are covered (capture) before leaving
# the receiver (put back in 0.8.0, Eduard 24.11.2026 11:39; 0.7.8 and 0.7.9 sent them in clear). Assistance
# does not stop the user's writing.
#
# KEYS: any key from data/keymap.xml (KEYS: Romanian names and Linux ones, key_*; only long POWER not), any
# number per request (ASP7, no cap), with PAUZA_MS between them, sent as the real remote control keys (eRCMapper.inject with the
# native device, as in the web interface; without it, action map).
#
# THREAD: the enigma2 interface is not thread-safe; the broker runs on the session thread. All screen touches go through PeFir:
# the request enters a queue, the enigma2 thread is awakened (reactor.callFromThread) and does it; the sign clock
# (Screens/HdsAsistentaSemn.Controller, once per second) also empties the queue, as a safety net. Keys leave one per eTimer
# tick, not with sleep on the enigma2 thread. The module imports nothing from enigma2 at load: tests on the PC provide fake
# screens (any object with the same methods).

import base64
import binascii
import os
import re
import sys
import threading
import time
import types
import unicodedata
from functools import lru_cache
from itertools import count
from urllib.parse import quote, quote_plus, unquote, unquote_plus, urlsplit

_surse_captura_gui = threading.local()

# key whitelist (name in request -> Linux key code, like physical remote and web interface)
TASTE = {
	"0": 11, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10,
	"sus": 103, "jos": 108, "stanga": 105, "dreapta": 106,
	"ok": 352, "exit": 174, "menu": 139, "info": 358, "epg": 365,
	"rosu": 398, "verde": 399, "galben": 400, "albastru": 401,
	"ch+": 402, "ch-": 403, "vol+": 115, "vol-": 114, "mute": 113,
	"text": 388, "help": 138, "audio": 392, "subt": 370, "tv": 377, "radio": 385, "fav": 364,
	"anterior": 412, "urmator": 407, "pauza": 119, "redare": 207, "stop": 128,
	"inapoi-rapid": 168, "inainte-rapid": 208, "timer": 359, "power": 116,
	# HIS1 (support sessions 725736 and 582951, 22.11): remaining keys from data/keymap.xml, with Romanian names; channel
	# history (historyBack / historyNext in InfobarChannelSelection) is on KEY_BACK and KEY_FORWARD
	"istoric-inapoi": 158, "istoric-inainte": 159, "inregistrare": 167, "redare-pauza": 164, "pvr": 366,
	"video": 393, "lista": 395, "pagina-sus": 104, "pagina-jos": 109, "ultimul": 405, "context": 438, "mod": 373,
	"media": 226, "fisier": 144, "somn": 142, "acasa": 102, "sfarsit": 107, "melodia-anterioara": 165,
	"melodia-urmatoare": 163, "zoom": 372, "unghi": 371, "www": 150, "optiuni": 357, "sat": 381,
}
# HIS1: any key from data/keymap.xml and by its Linux name (KEY_PREVIOUSSONG -> "key_previoussong"), so
# any remote can be followed exactly (same codes as keyids.KEYIDS)
TASTE_LINUX = {
	"key_esc": 1, "key_1": 2, "key_2": 3, "key_3": 4, "key_4": 5, "key_5": 6, "key_6": 7, "key_7": 8, "key_8": 9,
	"key_9": 10, "key_0": 11, "key_backspace": 14, "key_tab": 15, "key_i": 23, "key_enter": 28, "key_space": 57,
	"key_f1": 59, "key_f2": 60, "key_f3": 61, "key_f4": 62, "key_f5": 63, "key_f6": 64, "key_f7": 65, "key_f8": 66,
	"key_f9": 67, "key_f10": 68, "key_f11": 87, "key_f12": 88, "key_sysrq": 99, "key_home": 102, "key_up": 103,
	"key_pageup": 104, "key_left": 105, "key_right": 106, "key_end": 107, "key_down": 108, "key_pagedown": 109,
	"key_insert": 110, "key_delete": 111, "key_mute": 113, "key_volumedown": 114, "key_volumeup": 115, "key_power": 116,
	"key_pause": 119, "key_stop": 128, "key_open": 134, "key_help": 138, "key_menu": 139, "key_setup": 141,
	"key_sleep": 142, "key_file": 144, "key_www": 150, "key_bookmarks": 156, "key_back": 158, "key_forward": 159,
	"key_ejectcd": 161, "key_nextsong": 163, "key_playpause": 164, "key_previoussong": 165, "key_record": 167,
	"key_rewind": 168, "key_homepage": 172, "key_exit": 174, "key_play": 207, "key_fastforward": 208, "key_search": 217,
	"key_media": 226, "key_switchvideomode": 227, "key_ok": 352, "key_option": 357, "key_info": 358, "key_time": 359,
	"key_archive": 361, "key_program": 362, "key_favorites": 364, "key_epg": 365, "key_pvr": 366, "key_subtitle": 370,
	"key_angle": 371, "key_zoom": 372, "key_mode": 373, "key_keyboard": 374, "key_screen": 375, "key_pc": 376,
	"key_tv": 377, "key_tv2": 378, "key_sat": 381, "key_radio": 385, "key_player": 387, "key_text": 388, "key_aux": 390,
	"key_mp3": 391, "key_audio": 392, "key_video": 393, "key_directory": 394, "key_list": 395, "key_red": 398,
	"key_green": 399, "key_yellow": 400, "key_blue": 401, "key_channelup": 402, "key_channeldown": 403, "key_last": 405,
	"key_ab": 406, "key_next": 407, "key_restart": 408, "key_previous": 412, "key_context_menu": 438, "key_ascii": 510,
}
TASTE.update(TASTE_LINUX)
# only disabled key: POWER held down (shutdown menu / receiver shutdown would close support)
TASTE_FARA_LUNG = ("power", "key_power")
# same keys under different names (English, abbreviations)
ALIASURI = {
	"up": "sus", "down": "jos", "left": "stanga", "right": "dreapta", "back": "exit", "inapoi": "exit",
	"meniu": "menu", "red": "rosu", "green": "verde", "yellow": "galben", "blue": "albastru",
	"ttx": "text", "teletext": "text", "chplus": "ch+", "chminus": "ch-", "volplus": "vol+", "volminus": "vol-",
	"pause": "pauza", "play": "redare",
	"rec": "inregistrare", "record": "inregistrare", "playpause": "redare-pauza", "list": "lista",
	"pageup": "pagina-sus", "pgup": "pagina-sus", "pagedown": "pagina-jos", "pgdn": "pagina-jos",
	"ff": "inainte-rapid", "fastforward": "inainte-rapid", "rew": "inapoi-rapid", "rewind": "inapoi-rapid",
	"subtitle": "subt", "subtitrare": "subt", "previous": "anterior", "prev": "anterior", "next": "urmator",
	"history-back": "istoric-inapoi", "history-next": "istoric-inainte", "last": "ultimul", "pauza-redare": "redare-pauza",
}
# a step without key: waits for ASTEAPTA_MS (e.g. after opening a screen that loads slowly)
ASTEAPTA = "asteapta"
ASTEAPTA_MS = 1200
# AST0712A (07.12.2026): a step without a key that hides the Support screen on the receiver (session remains active; user
# sees the small support active sign), so the team can reach underlying screens; and any other key hides it
# automatically before leaving (SirTaste.pas)
ASCUNDE = "ascunde-asistenta"
# long press: "ok:long" (as held key)
SUFIX_LUNG = ":lung"
PAUZA_MS = 400
# after the last key, how long to wait before reading the screen
LINISTE_MS = 900

# password and PIN fields (settings element classes): their value is shown as text (_value)
CAMPURI_PAROLA = ("ConfigPassword", "ConfigPIN")

# Cleaning secrets from texts LEAVING for the team (logs, Tools/HdsJurnalInterfata.py; settings report and
# all broker text, Components/HdsAsistentaBroker.mask; recognizing secret rows from /settings). Does not
# change the user's screen. Only output to the team loses private values. Internal keys
# and secret labels, with or without diacritics. Words in guide
# text (0.7.5 ASM, TODO 15.11 03:14 (secret filter): show description appeared masked in capture for the team): key
# is not secret in English words ending that way (Monkey, Turkey, Hockey, Donkey, Jockey, Whiskey, Lackey, Hickey,
# Mickey) nor when followed by another capitalized word (Key West, Key Largo); auth is not secret in Author, Authority,
# Authentic; secret is not secret after the article (The Secret). Secrets remain: key at the end of a label or
# attached (key1, wifi.key0, config.hotkey, passkey, API key, Private hotkey), auth, auth_token, authorization,
# authentication, secret, client secret, secret_key.
_CHEIE_IN_CUVANT = r"(?<!mon)(?<!tur)(?<!hoc)(?<!don)(?<!joc)(?<!whis)(?<!lac)(?<!hic)(?<!mic)"
_SECRET = re.compile(r"(?i)(parol|password|passwd|passphrase|(?:^|[._\s])(?:pass|pwd|psk)(?:\b|[._])|token|(?<!the )secret|"
	r"jeton|chei[ae]|api[ _.-]?key|" + _CHEIE_IN_CUVANT + r"key(?:\b(?!\s+(?-i:[A-Z][a-z]))|[._0-9])|"
	r"(?:^|[._\s])pin(?:\b|[._0-9])|servicepin|setuppin|"
	r"auth(?!or(?:s|ed|ing|ess|ship|it(?:y|ies|ative))?\b|entic(?:ity|ally)?\b)|cookie|cod[ _.-]?(?:de[ _.-]?)?asociere|(?:^|[._\s])(?:biss|cw)(?:\b|[._0-9])|"
	r"control[ _.-]?word|cuvant[ _.-](?:de[ _.-])?control)")
# In natural text, a key number or name shows the meaning of key. Internal paths (remote.key, hotkey
# etc.) and access keys remain secret; another secret in the same text is still checked.
_CHEIE_TASTA = re.compile(r"(?i)(?<![\w.-])(?:hotkey|(?:[0-9]|red|green|yellow|blue|ok|exit|menu|info|epg|"
	r"power|volume|channel|up|down|left|right|arrow|function|keyboard|hot|remote(?:[ -]control)?|button)\s+key)\b(?![._0-9])")
_CONTEXT_CHEIE_ACCES = re.compile(r"(?i)\b(?:api|access|public|private|encryption|aes|rsa|ssh|wpa|wep|wi[ -]?fi|biss)\b")
# Common phrases in guide text where pass, cookie, key, and pin are not secret (0.7.5 FIR, TODO 15.11 05:08 (ASM, secret
# filter in natural text): "Mountain Pass:", "Fortune Cookie:", "Cheia succesului:" covered the description in
# the capture for the team and appeared as *** in screen text). Like ASM, only exclusions from known lists, not
# a new margin: pass after a travel or ticket word (Mountain, Boarding, Season, Hall), cookie after the type of
# cookie or followed by another capitalized word (Cookie Monster), key or keys followed by a story word (succesului,
# fericirii, misterului), pin after wood, oil, forest, cone (tree), pin-up, bowling pin. Not after suffixes (-ului,
# -ei): "Cheia retelei" is the Wi-Fi password. Secrets remain: pass, passkey, Wi-Fi pass, cookie, Cookie:,
# session cookie, cookies.txt, Cheie, Cheia API, Cheia retelei, PIN, Codul PIN, cod de pin. Removed like keys, only
# when the text does not mention an access key (_CONTEXT_ACCESS_KEY); the rest of the text is checked further.
# Romanian words without diacritics: cheieSecreta removes them beforehand.
_TEXT_NATURAL = re.compile(r"(?i)\b(?:"
	r"(?:mountain|boarding|season|hall|free|day|bus|ski|backstage|press|fast|bike|weekly|monthly|annual|world|gold|"
	r"golden|silver|summer|winter)\s+pass(?:es)?\b|"
	r"(?:fortune|chocolate(?:\s+chip)?|chip|sugar|butter|oatmeal|ginger|christmas|cream|cracker)\s+cookies?\b|"
	r"(?-i:Cookies?)(?=\s+(?-i:[A-Z][a-z]))|"
	r"chei(?:a|le)\s+(?:succesului|fericirii|misterului|enigmei|vietii|victoriei|povestii|inimii|regatului|"
	r"imparatiei|cerului|raiului|orasului|castelului|comorii|destinului|adevarului|iubirii|libertatii|timpului|lumii|"
	r"visului|viselor)\b|"
	r"(?:lemn|ulei|padure|paduri|con|conuri|ace|sirop|miros|parfum|ramuri)\s+de\s+pin\b|"
	r"pin[ -]?up\b|(?:bowling|safety|rolling)\s+pins?\b)")
_URL_PAROLA = re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^/\s:@]+:)[^\s/@]*(@)")
# a channel address from a provider has the account in the path: /live/<user>/<password>/<id>.ts (Components/HdsIptvClient.py)
_URL_CALE_CONT = re.compile(r"(?i)(://[^/\s]+/(?:live|movie|series|timeshifts?)/)[^/\s]+/[^/\s]+/")
_URL_PARAMETRU = re.compile(r"([?&;])([^=&#;\s]+)=([^&#;\s]*)")
_ATRIBUIRE = re.compile(r"^([^=:|\n]+)(\s*[=:|]\s*)(.*)$")
_SECRET_JURNAL = re.compile(r"(?i)(\b(?:password|passwd|passphrase|parol[ăa]|psk|token|(?<!the )secret|pwd|pass|pin|key|"
	r"api[ _.-]?key|chei[ae](?:[ _.-]?api)?|biss[0-9]*|cw|control[ _.-]?word|cuv[âa]nt[ _.-](?:de[ _.-])?control)\s*[=:]\s*)"
	r"(?:\"[^\"]*\"|'[^']*'|[^\s,;&]+)")
_BEARER = re.compile(r"(?i)(\bbearer\s+)[a-z0-9._~+/=-]+")
_VALOARE_CONT = re.compile(r"[^,;&]*")
_ANTET_SECRET = re.compile(r"(?i)(\b(?:authorization|(?:set-)?cookie)\s*[=:]\s*).*$")


# Each rule above requires at least one of the signs = : | or the word bearer (an address with an account has
# "://"). A text without them cannot be changed, so it no longer passes through the seven expressions
# (reports 573125 and 891312: web captures checked all rows of large AJPanel lists on every screen change, and the main
# thread remained busy for two minutes).
_POATE_SECRET = re.compile(r"(?i)[=:|]|bearer")
_BETA_ID = re.compile(r"(?i)hds_beta\.(?:id|cod)\b")


def cheieSecreta(cheie):
	return _cheieSecreta(str(cheie))


@lru_cache(maxsize=4096)
def _cheieSecreta(cheie):
	text = "".join(c for c in unicodedata.normalize("NFKD", cheie) if not unicodedata.combining(c))
	if not _CONTEXT_CHEIE_ACCES.search(text):
		text = _TEXT_NATURAL.sub("", _CHEIE_TASTA.sub("", text))
	return bool(_SECRET.search(text) or _BETA_ID.search(text))


def _textCuSecret(text):
	"""The response for the same text is remembered: lists are rechecked on every screen change. MSK0212B: the key
	also has the IPTV source list generation, so a new source does not leave the previous response for the same row."""
	return _textCuSecretPeGeneratie(text, generatieSurse())


@lru_cache(maxsize=8192)
def _textCuSecretPeGeneratie(text, _generatie):
	return mascheazaSecrete(text) != text


def mascheazaSecrete(text):
	"""The screen copy for the team keeps passwords, PINs, tokens, and keys private."""
	return mascheazaParole(text)

def mascheazaConturi(text):
	"""Compatibility with old callers: usernames remain visible in support."""
	return text or ""


# Support and interface log hide passwords, PINs, keys and tokens. Hosts and
# ports remain useful for diagnostics. What goes public (forum reports, tester packages, QR codes) continues
# to pass through HdsBetaTester.clean and HdsDiagnostic.faraDatePersonale upon departure. Password key:
# password, passwd, passphrase, pwd, parola (and concatenated: httppwd, wpa_passphrase), pass and psk only alone
# or after . _ - (bypass, compass remain). ptopass, wspass, krpass: the accounts of archivCZSK (AS398, AS400).
_CHEIE_PAROLA = r"(?:[a-z0-9_.-]*(?:password|passwd|passphrase|pwd|wep_key[0-9]?|parol[a-z\u0103\u00e2\u00ee\u0219\u021b]*)|(?:[a-z0-9_.-]*[._-])?(?:pass|psk|ptopass|wspass|krpass))"
# a row that is actually an assignment (settings, oscam.server, wpa_supplicant.conf, hostapd.conf): the rest of the row
_PAROLA_RAND = re.compile(r"(?im)^([ \t]*" + _CHEIE_PAROLA + r"[ \t]*[=:][ \t]*)\S.*$")
# in the middle of a row (logs, JSON, addresses with ?password=): a value, between quotes or until space , ; &
_PAROLA_VALOARE = re.compile(r"(?i)(?<![\w.-])(" + _CHEIE_PAROLA + r"[\"']?[ \t]*[=:][ \t]*)(?:(\")[^\"]*\"|(')[^']*'|[^\s,;&\"'<>]+)")


def _stelutePastreazaGhilimele(m):
	g = m.group(2) or m.group(3) or ""
	return m.group(1) + g + "***" + g
# process command line (/proc/<pid>/cmdline): --password x, -pass x
_PAROLA_OPTIUNE = re.compile(r"(?i)(?<![\w-])(--?(?:password|passwd|pass|pwd|psk)[ \t]+)\S+")
# account addresses: scheme://name:password@host, the encoded form from service references and name:password@host without a scheme.
# Match the last @ in the authority, including when the login is an email.
# An @ in the query must not turn host:port?username=... into credentials. LOT22122: a password typed with # or ? in it
# (http://u:pa#ss@host) is still a password, unless a port stands before that sign.
_PAROLA_URL = re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^/\s:?#]+:)(?:[^\s/?#]*(?=@)|(?![0-9]{1,5}[?#])[^\s/]*)(@)")
# A literal %3F can also belong to a password in a partially escaped reference.
_CARACTER_AUTORITATE = r"(?:(?!%2f|%3f[\w.-]+(?:%3d|=))[^\s/?#])"
_PAROLA_URL_CODAT = re.compile(r"(?i)(%3a(?://|%2f%2f)(?:(?!%3a|:)" + _CARACTER_AUTORITATE +
	r")+%3a)" + _CARACTER_AUTORITATE + r"*(%40|@)")
# the host after @ has a letter or is an IP address with dots: "ceas.ora:HH@5" (display format in config.hds_afisaj.lista, AS350)
# is not an account
_PAROLA_URL_GOL = re.compile(r"(?<![\w.:/%+-])([\w.+-]+:)(?![0-9]{1,5}[?#])[^\s/@:]+(@(?:(?=[\w-]*[A-Za-z])[\w-]+(?:\.[\w-]+)*|\d+(?:\.\d+)+))")
# a channel address from a provider: /live/<user>/<password>/<id>.ts (Components/HdsIptvClient.py)
_PAROLA_URL_CALE = re.compile(r"(?i)((?:://|%3a//)[^/\s]+/(?:live|movie|series|timeshifts?)/[^/\s]+/)[^/\s]+/")
# IPTV stream addresses: password and token (here), then also the user in the path and parameters (MSK0112A, below).
_FLUX_CAPAT = r"[^/\s?#&)\]'\"<>,;:|]+"
_FLUX_CALE = re.compile(r"(?i)((?:://|%3a//)[^/\s]+/(?:live|movie|series|timeshifts?)/" + _FLUX_CAPAT + r"/)" + _FLUX_CAPAT)
# same path without schema and host, at the beginning of a row or after space, quotes, parenthesis, = , ; |
# (request "GET /live/<u>/<p>/101.ts" from a server log, "/movie/<u>/<p>/5.mkv"): here the third segment (id) is also
# requested, so a common path with two segments (/live/stiri/azi.html) remains as is.
# An HTTP request may have only the final slash, without the program id.
_FLUX_CALE_FARA_SCHEMA = re.compile(r"(?im)((?:^|[\s\"'(\[=,;|])/(?:live|movie|series|timeshifts?)/" + _FLUX_CAPAT + r"/)" +
	_FLUX_CAPAT + r"(?=/[^/\s]|/[ \t]+HTTP/\d+(?:\.\d+)?(?:\s|$))")
_FLUX_CALE_CODAT = re.compile(r"(?i)(%3a%2f%2f(?:(?!%2f)[^\s/:])+(?:%2f(?:(?!%2f)[^\s/:])+)*?%2f(?:live|movie|series|timeshifts?)%2f"
	r"(?:(?!%2f)[^\s/:&|])+%2f)(?:(?!%2f)[^\s/:&|?#])+")
_FLUX_PARAMETRU = re.compile(r"(?i)([?&](?:password|passwd|pass|pwd|(?:[a-z0-9]+_)?token)=)[^&#;\s'\"<>)}\]|]*")
_FLUX_PARAMETRU_CODAT = re.compile(r"(?i)((?:%3f|%26)(?:password|passwd|pass|pwd|(?:[a-z0-9]+_)?token)%3d)"
	r"(?:(?!%26|%23|%3b)[^&#;\s'\"<>)}\]:|])*")
# MSK0112A (02.12.2026, AS350; Eduard's PRL1 mask from 24.11, coordinator's decision): in IPTV list addresses only
# the PASSWORD becomes ***; user, e-mail, host, port, and channel id remain (the MAC of a portal: mascheazaMac). Xtream form without prefix (<host>/<user>/<password>/<id>) is recognized only in a channel
# reference: encoded schema http%3a// or http%3a%2f%2f, as enigma2 writes it in bouquets, in config.tv.lastservice and in channel op (":" is the reference
# field separator). A common address with three segments and a number at the end (http://site/a/b/123) remains.
# PRL0412A: also radio and media file extensions (config.radio.lastservice, IPTV radio bouquets: /u/p/77.mp3)
_LISTA_ID = (r"\d+(?:\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|"
	r"wmv|3gp))?")
_LISTA_SEGMENT = r"[^/\s?#'\"<>]+"
# MSK0212A: local loop has no account. Our channel reference, 127.0.0.1:8897/tv/<source>/<key>
# (Components/HdsIptvSurse.refCanal), appeared as /tv/***/<key> when the key is numeric (Xtream id): source id hidden.
_FARA_BUCLA_LOCALA = r"(?!(?:127\.0\.0\.1|localhost)(?:(?::|%3a)\d{1,5})?(?:/|%2f))"
# FAA1612Q (AS1045): two addresses given to a program as one argument come back as <first>%0A<second> (wget), or glued. The encoded
# line end, or the next address, also ends a program id; after the encoded line end an address starts without a word boundary.
_CAPAT_LIPIT = r"|%0[ad]|https?(?::|%3a)"
_INCEPUT_ADRESA = r"(?:\b|(?<=%0[ad]))"
_LISTA_REFERINTA = re.compile(r"(?i)(" + _INCEPUT_ADRESA + r"[a-z][a-z0-9+.-]*%3a//" + _FARA_BUCLA_LOCALA + _LISTA_SEGMENT + r"/" +
	_LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(/" + _LISTA_ID + r")(?=$|[\s\"'<>)\]|:,;&?#]" + _CAPAT_LIPIT + r")")
_LISTA_SEGMENT_CODAT = r"(?:(?!%2f)[^\s/:?#&|\"'<>])+"
_LISTA_REFERINTA_CODAT = re.compile(r"(?i)(" + _INCEPUT_ADRESA + r"[a-z][a-z0-9+.-]*%3a%2f%2f" + _FARA_BUCLA_LOCALA + _LISTA_SEGMENT_CODAT + r"%2f" +
	_LISTA_SEGMENT_CODAT + r"%2f)" + _LISTA_SEGMENT_CODAT + r"(%2f" + _LISTA_ID + r")(?=$|[\s\"'<>)\]|:,;&?#%]" + _CAPAT_LIPIT + r")")
# Player command context identifies the stream even if the compact URL has no extension. Outside
# it, a common address /a/b/123 does not prove the existence of an account.
_PLAYER_RAND = re.compile(r"(?im)^[^\r\n]*\bPlayerApp::processStart\b[^\r\n]*")
_PLAYER_SEGMENT = r'''[^/\s?#<>|]+'''
_PLAYER_SEGMENT_CODAT = r'''(?:(?!%2f|%3f|%23)[^\s"'<>|)\]])+'''
_PLAYER_GAZDA = r'''[^/\s?#"'<>|)]+'''
_PLAYER_CONT = re.compile(r"(?i)(" + _INCEPUT_ADRESA + r"https?(?::|%3a)//" + _FARA_BUCLA_LOCALA +
	_PLAYER_GAZDA + r"/(?:(?:live|movie|series|timeshifts?)/)?" +
	_PLAYER_SEGMENT + r"/)" + _PLAYER_SEGMENT + r"(/" + _LISTA_ID +
	r")(?=$|[\s\"'<>)\]|:,;&?#]" + _CAPAT_LIPIT + r")")
_PLAYER_CONT_CODAT = re.compile(r"(?i)(" + _INCEPUT_ADRESA + r"https?%3a%2f%2f" + _FARA_BUCLA_LOCALA +
	_PLAYER_SEGMENT_CODAT + r"%2f(?:(?:live|movie|series|timeshifts?)%2f)?" +
	_PLAYER_SEGMENT_CODAT + r"%2f)" + _PLAYER_SEGMENT_CODAT + r"(%2f" + _LISTA_ID +
	r")(?=$|[\s\"'<>)\]|:,;&?#]|%3f|%23|%26" + _CAPAT_LIPIT + r")")


# Stream contract with token in path; channel id and name remain visible.
_JETON_IPTV_CALE = re.compile(r"(?i)(/iptv/)[^/\s?#&\"'<>|]+(?=/[^/\s?#&\"'<>|]+/index\.m3u8(?:$|[\s?#&\"'<>|):,;\]]))")
_JETON_IPTV_CALE_CODAT = re.compile(r"(?i)(%2fiptv%2f)(?:(?!%2f)[^/\s?#&\"'<>|])+(?=%2f(?:(?!%2f)[^/\s?#&\"'<>|])+%2findex\.m3u8(?:$|[\s?#&\"'<>|):,;\]]|%3f|%23|%26))")


def _mascheazaJetoaneCale(text):
	return _JETON_IPTV_CALE_CODAT.sub(r"\1***", _JETON_IPTV_CALE.sub(r"\1***", text))


def _mascheazaComandaPlayer(text):
	if "playerapp::processstart" not in text.lower():
		return text
	return _PLAYER_RAND.sub(lambda m: _PLAYER_CONT_CODAT.sub(r"\1***\2",
		_PLAYER_CONT.sub(r"\1***\2", m.group())), text)


# MSK0512A: "hds-navigator: page: ..." rows (JavaScript errors and console.* of the page, and in apps: Netflix, YouTube
# TV, with user logged in) can carry app tokens. The navigator already removes addresses (<address>) and
# pass*=; here, only in these rows, by value form: Google keys (AIza + 35), OAuth tokens (ya29., 1//0...) and
# any opaque string of 32+ characters [A-Za-z0-9_+/=%-] with letters and digits become ***. Remain: words, error
# messages, numbers, file names (and those with build hash: main.<hash>.js), <address>. Keys after name (token=,
# "access_token": ..., Bearer) are hidden by common rules, on the whole text.
_RAND_NAVIGATOR = re.compile(r"(?m)^[^\n]*hds-navigator: pagina: [^\n]*")
_JETON_NAVIGATOR = re.compile(r"(?<![A-Za-z0-9_-])(?:AIza[0-9A-Za-z_-]{35}|ya29\.[0-9A-Za-z_.-]{16,}|1//0[0-9A-Za-z_-]{16,})"
	r"(?![A-Za-z0-9_-])")
_OPAC_NAVIGATOR = re.compile(r"(?<![A-Za-z0-9_+/=%-])[A-Za-z0-9_+/=%-]{32,}(?![A-Za-z0-9_+/=%-])")
_FISIER_DUPA = re.compile(r"\.(?:[A-Za-z0-9_-]{1,20}\.){0,3}(?:m?js|css|json|html?|wasm|map|png|jpe?g|svg|woff2?)\b")
_CIFRA_MASCA = re.compile(r"[0-9]")
_LITERA_MASCA = re.compile(r"[A-Za-z]")


def _opacNavigator(m):
	s = m.group()
	if not (_CIFRA_MASCA.search(s) and _LITERA_MASCA.search(s)) or _FISIER_DUPA.match(m.string, m.end()):
		return s
	return "***"


def _mascheazaNavigator(text):
	"""Tokens by form in hds-navigator: page: rows (see above); the rest of the text remains untouched."""
	if "hds-navigator: pagina:" not in text:
		return text
	return _RAND_NAVIGATOR.sub(lambda r: _OPAC_NAVIGATOR.sub(_opacNavigator, _JETON_NAVIGATOR.sub("***", r.group())), text)


# Keep host, port and username. For lowercase prefixes require a numeric port to avoid ordinary text.
_PAROLA_LINIE = re.compile(r"(?m)^([ \t]*(?:[CNL]:|CWS[ \t]*=|[cn]:(?=[ \t]*\S+[ \t]+[0-9]+[ \t]))[ \t]*\S+[ \t]+\S+[ \t]+\S+[ \t]+)\S+")
_CHEIE_LINIE_N = re.compile(r"(?im)^([ \t]*N:[ \t]*\S+[ \t]+\S+[ \t]+\S+[ \t]+\*{3}[ \t]+)"
	r"(?:[a-f0-9]{28}|[a-f0-9]{2}(?:[ \t]+[a-f0-9]{2}){13})(?=\s|$)")
_PAROLA_PRIETEN = re.compile(r"(?m)^([ \t]*F:[ \t]*\S+[ \t]+)\S+")
# HTTP header with password (Basic) or with token replacing the password
_PAROLA_ANTET = re.compile(r"(?im)(\bauthorization[ \t]*[=:][ \t]*)\S.*$")
# without any of these signs the text has no password (interface log: one row, thousands per minute)
_POATE_PAROLA = re.compile(r"(?im):\d*:\d*:\d*:\d*:\d*:\d*:|:[0-9A-FX]{32}:|pass|pwd|psk|parol|wep_key|@|%40|authoriz|/(?:live|movie|series|timeshifts?)/|^\s*(?:[cnlf]:|cws)|"
	r"%2f(?:live|movie|series|timeshifts?)%2f|[?&](?:user(?:name)?|usr|uname|login|(?:[a-z0-9]+_)?token)=|"
	r"(?:%3f|%26)(?:user(?:name)?|usr|uname|login|(?:[a-z0-9]+_)?token)%3d|"
	r"%3a//|%3a%2f%2f|"
	r"kennwort|mot de passe|contrase|wachtw|has[lł]o|heslo|jelsz|lozink|geslo|salasan|adgangskode|senord|parool|slapta|[şs]ifre|"
	r"senha|lykil|парол|κωδικ|كلمة")
# same words, without English and Romanian ones (which are caught by the expressions above)
_POATE_PAROLA_LIMBI = re.compile(r"(?i)kennwort|mot de passe|contrase|wachtw|has[lł]o|heslo|jelsz|lozink|geslo|salasan|"
	r"adgangskode|senord|passord|parool|slapta|[şs]ifre|senha|lykil|парол|κωδικ|كلمة|passw")
# mascheazaParole processes a large text in chunks of this many bytes (full rows)
_BUCATA_MASCA = 64 * 1024
# MSK0212B: from that many bytes (a whole log, a file) the mask checks IPTV sources now, without clock thinning
_TEXT_MARE_SURSE = 16 * 1024


# An opaque value can replace a password regardless of field name. The
# pattern searches for values, not key fragments like "port" in "sport".
_VALOARE_OPACA = re.compile(r"(?<![a-zA-Z0-9_./%+~-])[a-zA-Z0-9_./%+~-]{20,}={0,2}(?![a-zA-Z0-9_./%+~=-])")
# We also skip escapes outside strings, without restarting search at every escaped quote.
_SIR_JSON_JETON = re.compile(r'\\.|"(?:[^"\\]|\\.)*"')
_DUPA_CHEIE_JSON = re.compile(r"[ \t\r\n]*:")
_DUPA_CHEIE_JETON = re.compile(r'''[ \t]*(?:=|["'][ \t\r\n]*:)''')


def _pareJeton(valoare):
	"""JWT form, hex or opaque string with mixed alphabet; no assumptions about key name."""
	from urllib.parse import unquote
	for _incercare in range(2):
		decodat = unquote(valoare)
		if decodat == valoare:
			break
		valoare = decodat
	if len(valoare) < 20 or valoare.startswith(("/usr/", "/etc/", "/media/", "config.")):
		return False
	if re.fullmatch(r"[a-fA-F0-9]{24,}", valoare) and re.search(r"[a-fA-F]", valoare) and re.search(r"[0-9]", valoare):
		return True
	if re.fullmatch(r"eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+", valoare):
		return True
	# Base64 does not require digits or a specific mix of lowercase and uppercase letters.
	if re.fullmatch(r"[a-zA-Z0-9+/_-]+={0,2}", valoare):
		import base64
		try:
			base64.b64decode(valoare + "=" * (-len(valoare) % 4), altchars=b"-_", validate=True)
			return True
		except (ValueError, TypeError):
			pass
	if (len(valoare) >= 32 and re.fullmatch(r"[a-zA-Z0-9_+~-]+={0,2}", valoare)
			and re.search(r"[a-zA-Z]", valoare) and re.search(r"[0-9]", valoare) and len(set(valoare)) >= 12):
		return True
	if (len(valoare) >= 24 and re.fullmatch(r"[a-zA-Z]+={0,2}", valoare) and len(set(valoare)) >= 16
			and sum(c.isupper() for c in valoare) * 3 >= len(valoare)
			and sum(c.islower() for c in valoare) * 3 >= len(valoare)):
		return True
	# Common paths and names do not simultaneously have digits, lowercase, and uppercase letters.
	if not all(re.search(p, valoare) for p in (r"[a-z]", r"[A-Z]", r"[0-9]")):
		return False
	return len(set(valoare)) >= 12


def _contineJeton(valoare):
	"""We also decode URL delimiters before searching for opaque forms inside."""
	from urllib.parse import unquote, unquote_plus
	# We also keep the view with literal plus: base64 can contain this very sign.
	for decodifica in (unquote, unquote_plus):
		vedere = valoare
		for incercare in range(3):
			if any(_pareJeton(c.group()) for c in _VALOARE_OPACA.finditer(vedere)):
				return True
			if incercare == 2:
				break
			decodat = decodifica(vedere)
			if decodat == vedere:
				break
			vedere = decodat
	return False


_CHEIE_JETON = r"(?:boxkey|rsakey|deskey|aeskeys?|[a-z0-9_.-]*(?:token|api[_-]?key|client[_-]?secret|access[_-]?key|private[_-]?key|secret[_-]?key|session[_-]?key|encryption[_-]?key)[a-z0-9_.-]*|(?:[a-z0-9_.-]*[._-])?(?:key|secret|pin[0-9]*|servicepin|setuppin|auth|authorization|cookie|jwt|cw[01]?|biss[0-9]*))"
_JETON_RAND = re.compile(r"(?im)^([ \t]*" + _CHEIE_JETON + r"[ \t]*[=:][ \t]*)\S.*$")
_JETON_VALOARE = re.compile(r"(?i)(?<![\w.-])(" + _CHEIE_JETON + r"[\"']?[ \t]*[=:][ \t]*)(?:(\")[^\"]*\"|(')[^']*'|[^\s,;&#\"'<>)}\]]+)")
# Same PRL1 categories also in XML values; public identities are not selected.
_VALOARE_XML_PRIVATA = re.compile(r"(?is)(<(?P<cheie_xml>" + _CHEIE_PAROLA + "|" + _CHEIE_JETON +
	r""")(?=[ \t\r\n>])(?:[^<>"']|"[^"]*"|'[^']*')*(?<!/)>)(.*?)(?=</(?P=cheie_xml)[ \t\r\n]*>|\Z)""")
_CW_DIAGNOSTIC = re.compile(r"(?i)(\bcw[01]?[ \t]*[=:][ \t]*)(?:[0-9a-f]{2}[ \t]*){8,32}(?![0-9a-f])")


# Complete keys from settings also appear in JSON or after a log prefix. We
# do not use value form: a short token and a password with spaces are both private.
_SETARE_CONFIG = re.compile(r'''(?<![\w.-])(config(?:\.[\w-]+)+)(["'])?([ \t]*[=:][ \t]*)("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\[[^\]\r\n]*\]|(?(2)[^,}\]\r\n]*|[^\r\n]*?(?=[,; \t]+["']?config\.|[\r\n]|$)))''', re.I)
_NUME_ACCES_CONFIG = re.compile(r"(?i)token|secret|password|passwd|passphrase|pwd|parol|credential|"
	# jeton, pw: the names in the answers of the film servers (/api/vod-sources, Emby and Jellyfin; AVA2112A)
	r"(?:^|[_-])(?:pass|psk|pin[0-9]*|servicepin|setuppin|auth|cookie|jeton|pw)(?:$|[_-])|"
	r"(?:api|access|private|public|session|des|wep|wpa|aes|ssh)[_-]?key|pin[0-9]*$|"
	# LOT22122 (AS398, AS400): "pass" glued to the short name of a site (archivCZSK: ptopass, wspass, krpass); ordinary
	# words and filters that end the same way stay visible
	r"(?<!by)(?<!com)(?<!tres)(?<!sur)(?<!over)(?<!under)(?<!low)(?<!high)(?<!band)(?<!all)(?<!one)(?<!two)(?<!first)"
	r"(?<!multi)(?<!single)pass$")
_NUME_CHEIE_CONFIG = re.compile(_CHEIE_IN_CUVANT + r"key[0-9]*$", re.I)
# Choices and timings, not access values. The actual class is checked
# separately, so a plugin's ConfigPassword is not excepted by name only.
_OPTIUNE_ACCES_CONFIG = re.compile(r"(?i)(?:active|enabled|enable|disabled|disable|timeout|interval|length|tries|retries|"
	r"visible|visibility|show|hide|save|remember|type|mode|url|port)$|^(?:store|use|has|is|ask|require|protect)(?:_|(?-i:[A-Z]))")
_API_COMPACTA_VALOARE = re.compile(r'''(?i)(?<![\w.-])([\w.-]+_api)(["']?[ \t]*[=:][ \t]*)("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^\s,;&#"'<>)}\]\[{]+)''')


@lru_cache(maxsize=4096)
def _numeSetarePrivata(cheie):
	parti = cheie.split(".")[1:]
	# The last numeric segment identifies, for example, servicepin.0.
	while parti and parti[-1].isdigit():
		parti.pop()
	if not parti:
		return False
	nume = parti[-1]
	if cheie == "config.plugins.YouTube.login":
		return False     # plugin authentication Yes/No choice, not account name
	if nume.lower() in ("storeservicepin", "storeservicepincancel"):
		return False
	if _OPTIUNE_ACCES_CONFIG.search(nume) or any(p.lower() == "retries" for p in parti):
		return False
	if _NUME_ACCES_CONFIG.search(nume):
		return True
	return bool(_NUME_CHEIE_CONFIG.search(nume) and nume.lower() != "hotkey")


def _elementSetare(cheie):
	"""Object already loaded, without reading the value and without plugin imports."""
	modul = sys.modules.get("Components.config")
	element = vars(modul).get("config") if modul is not None else None
	for parte in cheie.split(".")[1:]:
		if isinstance(element, (list, tuple)):
			if not parte.isdigit() or int(parte) >= len(element):
				return False
			element = element[int(parte)]
		elif isinstance(element, dict):
			element = element.get(parte, element.get(int(parte)) if parte.isdigit() else None)
		else:
			continut = getattr(element, "__dict__", {}).get("content")
			element = getattr(continut, "items", {}).get(parte)
		if element is None:
			return False
	return element


def _tipSetarePrivata(cheie):
	tipuri = getattr(_surse_captura_gui, "tipuri", None)
	if tipuri is not None:
		return tipuri.get(cheie, (False, False))[0]
	element = _elementSetare(cheie)
	return any(c.__name__ in CAMPURI_PAROLA for c in type(element).__mro__) or bool(getattr(element, "hdsSecret", False))


def _tipSetareBooleana(cheie):
	tipuri = getattr(_surse_captura_gui, "tipuri", None)
	if tipuri is not None:
		return tipuri.get(cheie, (False, False))[1]
	return any(c.__name__ in ("ConfigBoolean", "ConfigYesNo", "ConfigOnOff", "ConfigEnableDisable")
		for c in type(_elementSetare(cheie)).__mro__)


def _setarePrivata(cheie):
	if _tipSetarePrivata(cheie):
		return True
	# A real Yes/No choice remains public even when its name contains password or token. The
	# literal text True from a ConfigPassword remains a password, however.
	if _tipSetareBooleana(cheie):
		return False
	return _numeSetarePrivata(cheie)


def _apiCompactaPrivata(cheie, valoare):
	"""Provider's compact key; a Yes/No switch remains public."""
	if not cheie.lower().endswith("_api"):
		return False
	if _tipSetarePrivata(cheie):
		return True
	if _tipSetareBooleana(cheie):
		return False
	# The DVB API mode is public. Other providers may use short numeric API keys.
	if cheie.lower() == "extended_cw_api" and str(valoare).strip() in ("0", "1", "2"):
		return False
	return str(valoare).strip().lower() not in ("true", "false")


def _mascheazaApiCompacta(m):
	cheie, separator, valoare = m.groups()
	if not _apiCompactaPrivata(cheie, valoare):
		return m.group()
	citat = valoare[:1] if valoare.startswith(('"', "'")) else ""
	return cheie + separator + citat + "***" + citat


def mascheazaSetariPrivate(text):
	"""Only the copy for the team loses access setting values; the rest remains identical."""
	if "config." not in text.lower():
		return text
	def inlocuieste(m):
		cheie, citat, separator, valoare = m.groups()
		separator = (citat or "") + separator
		if not (_setarePrivata(cheie) or _apiCompactaPrivata(cheie, valoare)):
			return m.group()
		ghilimea = valoare[:1] if valoare.startswith(('"', "'")) else ""
		if citat and not ghilimea:
			ghilimea = '"'      # and a numeric PIN leaves the JSON valid
		return cheie + separator + ghilimea + "***" + ghilimea
	return _SETARE_CONFIG.sub(inlocuieste, text)


def _setarePublica(m):
	setare = _SETARE_CONFIG.match(m.group().lstrip())
	return setare is not None and not _setarePrivata(setare.group(1))


_INCEPUT_VALOARE_CITATA = re.compile(r'''(?<![\w.-])([\w.-]+)["']?[ \t]*[=:][ \t]*(["'])''')
_CONTINUT_CITAT = re.compile(r"[^\r\n]+")


# Rule 0 (coordinator, 17.12.2026 21:58): the local translation pages show the saved API keys in clear under these
# names (HdsWebControl/traducere_subtitrari_web.py). Only the support copy hides the whole value, whatever the key
# looks like (Gemini, DeepL, Azure, NVIDIA and Cloudflare keys have no fixed prefix).
_CHEI_JSON_VALORI = frozenset(("chei_valori",))


def _cheieAccesJsonPrivata(cheie):
	if cheie.lower() in _CHEI_JSON_VALORI:
		return True
	if cheie.lower().startswith("config."):
		return _setarePrivata(cheie)
	return _numeSetarePrivata("config." + cheie) or (not _OPTIUNE_ACCES_CONFIG.search(cheie) and _etichetaParola(cheie))


class MascaValoriJsonPrivate:
	"""Lexical context between rows: a private key and its entire JSON value."""
	def __init__(self):
		self.mod = ""
		self.stiva = []
		self.citat = ""
		self.escapat = False
		self.citat_public = ""
		self.escapat_public = False
		self.candidat = ""
		self.cheie_citata = False
		self.asteapta = False
		self.api_compacta = ""

	def _cheiePrivata(self):
		cheie = self.candidat or ""
		if "\\" in cheie:
			import json
			try:
				cheie = json.loads('"' + cheie + '"')
			except ValueError:
				return False
		self.candidat = cheie
		return _cheieAccesJsonPrivata(cheie)

	def aplica(self, text):
		if not (self.mod or self.citat_public or self.asteapta or self.cheie_citata) and '"' not in text and "'" not in text:
			# JSON keys are quoted; a common row without open context remains intact.
			self.candidat = ""
			return text
		parti = []
		for pozitie, c in enumerate(text):
			if self.mod == "scalar":
				if c not in ",}];) \t\r\n":
					continue
				self.mod = ""
			if self.mod:
				if c in "\r\n":
					parti.append(c)
				if self.citat:
					if self.escapat:
						self.escapat = False
					elif c == "\\":
						self.escapat = True
					elif c == self.citat:
						self.citat = ""
						if self.mod == "sir":
							self.mod = ""
				elif c in ('"', "'"):
					self.citat = c
				elif c in "[{":
					self.stiva.append(c)
				elif c in "]}" and (self.stiva[-1], c) in (("[", "]"), ("{", "}")):
					self.stiva.pop()
					if not self.stiva:
						self.mod = ""
				continue
			if self.citat_public:
				parti.append(c)
				if c in "\r\n":
					# A public JSON quote cannot continue through a literal newline. A
					# common apostrophe from the log does not cover the next row's key.
					self.citat_public = ""
					self.escapat_public = False
					self.candidat = ""
					self.cheie_citata = False
					continue
				if self.escapat_public:
					self.escapat_public = False
				elif c == "\\":
					self.escapat_public = True
				elif c == self.citat_public:
					self.citat_public = ""
					self.cheie_citata = True
					continue
				if self.candidat is not None:
					self.candidat = self.candidat + c if len(self.candidat) < 512 else None
				continue
			if self.asteapta:
				if c in " \t\r\n":
					parti.append(c)
					continue
				self.asteapta = False
				self.candidat = ""
				if self.api_compacta:
					cheie, self.api_compacta = self.api_compacta, ""
					inceput = text[pozitie:pozitie + 6]
					valoare = re.match(r"(?i)(?:true|false)(?=$|[\s,}\]])", inceput)
					if not _apiCompactaPrivata(cheie, valoare.group() if valoare else inceput):
						parti.append(c)
						continue
				parti.append('"***"')
				if c in "[{":
					self.mod = "container"
					self.stiva = [c]
				elif c in ('"', "'"):
					self.mod = "sir"
					self.citat = c
					self.escapat = False
				else:
					self.mod = "scalar"
				continue
			parti.append(c)
			if c in ('"', "'"):
				self.citat_public = c
				self.escapat_public = False
				self.candidat = ""
				self.cheie_citata = False
			elif c == ":":
				self.asteapta = self.cheie_citata and self._cheiePrivata()
				self.api_compacta = self.candidat if (self.cheie_citata and self.candidat and
					self.candidat.lower().endswith("_api") and not self.asteapta) else ""
				self.asteapta = self.asteapta or bool(self.api_compacta)
				self.candidat = ""
				self.cheie_citata = False
			elif c.isalnum() or c in "_.-":
				self.cheie_citata = False
				if self.candidat is not None:
					self.candidat = self.candidat + c if len(self.candidat) < 512 else None
			elif c not in " \t\r\n":
				self.candidat = ""
				self.cheie_citata = False
		return "".join(parti)


class MascaValoriCitate:
	"""Small context, kept between rows of a reading. Escaped quotes do not close the value."""
	def __init__(self):
		self.ghilimea = ""
		self.escapat = False
		self.containere = MascaValoriJsonPrivate()

	def aplica(self, text):
		text = self.containere.aplica(text)
		parti = []
		pozitie = 0
		while pozitie < len(text):
			if not self.ghilimea:
				m = _INCEPUT_VALOARE_CITATA.search(text, pozitie)
				if m is None:
					parti.append(text[pozitie:])
					break
				cheie = m.group(1)
				privata = _setarePrivata(cheie) if cheie.lower().startswith("config.") else _numeSetarePrivata("config." + cheie)
				parti.append(text[pozitie:m.end()])
				pozitie = m.end()
				if not privata:
					continue
				self.ghilimea = m.group(2)
				self.escapat = False
			inceput = pozitie
			# Search jumps directly between quotes, without expressions with restarts on the long value.
			while True:
				capat = text.find(self.ghilimea, pozitie)
				if capat < 0:
					capat = len(text)
					p = capat
					while p > inceput and text[p - 1] == "\\":
						p -= 1
					self.escapat = bool((capat - p + (self.escapat if p == inceput else 0)) % 2)
					break
				p = capat
				while p > inceput and text[p - 1] == "\\":
					p -= 1
				escapat = (capat - p + (self.escapat if p == inceput else 0)) % 2
				if not escapat:
					self.ghilimea = ""
					self.escapat = False
					break
				pozitie = capat + 1
			parti.append(_CONTINUT_CITAT.sub("***", text[inceput:capat]))
			if self.ghilimea:
				break
			parti.append(text[capat:capat + 1])
			pozitie = capat + 1
		return "".join(parti)


def _steluteRandPrivat(m):
	return m.group() if _setarePublica(m) else m.group(1) + "***" + ("\r" if m.group().endswith("\r") else "")


def _steluteValoarePrivata(m):
	return m.group() if _setarePublica(m) else _stelutePastreazaGhilimele(m)


# MSK0512A: after token keys (key, pin, auth, cookie, secret, token, cw, biss...) a common word is not a secret: "Quick
# key: Menu > Settings", "auth=none", "pin: disabled" remain (a key, a PIN or a token have digits, signs or are long).
# A word consisting only of letters a-f (cafebabe) can be a CW in hex and is hidden as before. Passwords
# (_PASSWORD_VALUE) do not have this exception: a password can be a word.
_CUVANT_OBISNUIT = re.compile(r"[^\W\d_]{1,12}\Z")
_NUMAI_LITERE_HEXA = re.compile(r"[a-fA-F]+\Z")


def _valoareCuvant(valoare):
	v = valoare.strip().strip("\"'")
	return bool(_CUVANT_OBISNUIT.match(v)) and not _NUMAI_LITERE_HEXA.match(v)


def _steluteJetonPrivat(m):
	return m.group() if _valoareCuvant(m.group()[len(m.group(1)):]) else _steluteValoarePrivata(m)


def _steluteRandJeton(m):
	return m.group() if _valoareCuvant(m.group()[len(m.group(1)):]) else _steluteRandPrivat(m)


# UNI0212A (REV0212A D1, 02.12.2026): PRL1 also by value FORM, whatever the key (Disney+ account had "access" and
# "refresh", names the key-based rules don't know): a JWT (eyJ... a.b.c) becomes ***. A hex hash (sha256, git
# commits), paths, channel references, MAC addresses, and common names do not have this form and remain.
# MSM0512A (coordinator's decision, Rule 0: only portal passwords and MACs are hidden): long base64 strings
# remain whole (a file brought with base64 command op, a base64 capture), so a base64url token without key and
# without JWT form is no longer cut by form; private PEM keys are hidden separately (_maskPrivateKeys).
_JETON_FORMA = re.compile(r"(?<![A-Za-z0-9_-])(?:"
	r"eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}(?![A-Za-z0-9_=-])"
	r"|(?:gsk_|xai-|sk-)[A-Za-z0-9_-]{8,})")
_NUME_IDENTITATE = r"(?:username|user|usr|uname|login|account|cont|utilizator|httpuser|email|e-mail|mac)"
_IDENTITATE_CHEIE = re.compile(_NUME_IDENTITATE, re.I)
_IDENTITATE_VALOARE = re.compile(r"(?i)(?:(?<![\w.-])|(?<=%26)|(?<=%3f)|(?<=%3b))"
	r"(?:config(?:\.[\w-]+)*\.)?" + _NUME_IDENTITATE + r'''["']?[ \t]*(?:[=:]|%3d)[ \t]*'''
	r'''("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|(?:(?!%26|%23|%3b|%3f)[^\s,;&#"'<>)}\]|])+)''')
_IDENTITATE_URL = re.compile(r"(?i)(?:://|%3a//|%3a%2f%2f)((?:(?!%2f|%3a)[^/\s:@])+)(?=:|%3a)")
_IDENTITATE_CALE = re.compile(r"(?i)(?:://|%3a//|%3a%2f%2f)(?:(?!%2f)[^/\s])+(?:/|%2f)"
	r"(?:(?:live|movie|series|timeshifts?|hls)(?:/|%2f))?"
	r"((?:(?!%2f)[^/\s?#\"'<>])+)(?=/(?:\*\*\*)/|%2f(?:\*\*\*)%2f)")


def mascheazaJetoaneDupaForma(text):
	"""JWT and API keys with prefix become *** including in free text and plugin-displayed values."""
	if not text:
		return text
	if not _JETON_FORMA.search(text):
		return text
	# Opaque form does not turn explicit identity into a secret. Password and access
	# field masking continues separately, including in the same addresses.
	spanuri = [m.span(1) for expresie in (_IDENTITATE_VALOARE, _IDENTITATE_URL, _IDENTITATE_CALE)
		for m in expresie.finditer(text)]
	spanuri.extend(m.span(4) for m in _PARAMETRU_ACCES.finditer(text)
		if _IDENTITATE_CHEIE.fullmatch(unquote_plus(m.group(2))))
	identitati = []
	for inceput, sfarsit in spanuri:
		# Opaque form search can start right in the encoded separator bytes.
		if text[max(0, inceput - 3):inceput].lower() in ("%3d", "%2f"):
			inceput -= 3
		identitati.append((inceput, sfarsit))
	identitati.sort()
	pozitie = 0
	def inlocuieste(m):
		nonlocal pozitie
		while pozitie < len(identitati) and identitati[pozitie][1] <= m.start():
			pozitie += 1
		if pozitie < len(identitati) and identitati[pozitie][0] <= m.start() and m.end() <= identitati[pozitie][1]:
			return m.group()
		return "***"
	return _JETON_FORMA.sub(inlocuieste, text)


# Address parameters can have camelCase names, uppercase, or encoded
# separators. The choice is made by access field name, never by account form.
_PARAMETRU_ACCES = re.compile(r"(?i)([?&;]|%3f|%26|%3b)((?:(?!%3d|%26|%3b|%23|%3f)[a-z0-9_.%+-])+)(=|%3d)"
	r"((?:(?!%26|%23|%3b)[^&#;\s\"'<>}|])*)")


def _parametruAcces(m):
	cheie = unquote_plus(m.group(2))
	if not (_numeSetarePrivata("config." + cheie) or _apiCompactaPrivata("config." + cheie, unquote_plus(m.group(4)))):
		return m.group()
	return m.group(1) + m.group(2) + m.group(3) + "***"


def mascheazaJetoane(text):
	"""Diagnostic access fields, including short ones, are not sent in cleartext."""
	text = _API_COMPACTA_VALOARE.sub(_mascheazaApiCompacta, text or "")
	text = _PARAMETRU_ACCES.sub(_parametruAcces, text or "")
	text = _BEARER.sub(r"\1***", text)
	text = mascheazaJetoaneDupaForma(mascheazaSetariPrivate(text or ""))
	litere = text.lower()
	if not any(cuvant in litere for cuvant in ("token", "key", "secret", "pin", "auth", "cookie", "jwt", "cw", "biss")):
		return text
	text = _CW_DIAGNOSTIC.sub(r"\1***", text)
	text = _JETON_RAND.sub(_steluteRandJeton, text)
	return _JETON_VALOARE.sub(_steluteJetonPrivat, text)


# Password files have no label before the value: the line from /etc/shadow (name:hash:days:...) and from smbpasswd
# (name:uid:LANMAN:NT:...), wherever they appear (op read, op command)
# 9 fields, the hash with $ or 13-character crypt: lines from lamedb (a1b2:00c00000:0407:0001:1:0) must not be caught.
_PAROLA_SISTEM = re.compile(r"(?m)^([A-Za-z_][\w.-]*:)(?:\$[^:\s]+|[./0-9A-Za-z]{13})((?::\d*){7}[ \t]*\r?$)")
_PAROLA_SAMBA = re.compile(r"(?m)^([A-Za-z_][\w.-]*:\d+:)[0-9A-Fa-fX]{32}:[0-9A-Fa-fX]{32}(:)")


# MSK0112A (02.12.2026): The JSON of settings pages on the web (/api/receiver-settings, /api/settings-opened), read by the
# team via op command (wget 127.0.0.1/...) or op read, had the password in cleartext in "valoare_text" / "valoare" (JSON keys
# do not state the password). By form: a JSON object that is a setting line (has "fel") loses "valoare", "valoare_text" and "gol"
# when it is a password or PIN (type "secret" or "secret": true), when the setting is private by class and name
# (_setarePrivata), when it is text under a password label, or when the value is in hex key format. A Yes/No line or a choice is
# not touched; the object is rewritten only when something changes. On the receiver and in the web interface, nothing is hidden.
_OBIECT_JSON = re.compile(r'\{(?:[^{}"]|"(?:[^"\\]|\\.)*")*\}')
_VALORI_RAND_JSON = ("valoare", "valoare_text", "gol")


def _randJsonPrivat(d):
	fel = d.get("fel")
	if fel in ("bool", "alegere", "multime", "titlu"):
		return False
	if fel == "secret" or d.get("secret") is True:
		return True
	setare = d.get("setare")
	if isinstance(setare, str) and setare.startswith("config.") and (_setarePrivata(setare) or
			_apiCompactaPrivata(setare, d.get("valoare", d.get("valoare_text", "")))):
		return True
	eticheta = d.get("text")
	if fel in ("text", "citire") and isinstance(eticheta, str) and _etichetaParola(eticheta):
		return True
	return any(valoareCheieHex(d.get(k)) for k in ("valoare", "valoare_text"))


def _mascheazaRanduriJson(text):
	if '"fel"' not in text:
		return text
	import json

	def inlocuieste(m):
		bucata = m.group()
		if '"fel"' not in bucata:
			return bucata
		try:
			d = json.loads(bucata)
		except ValueError:
			return bucata
		if not isinstance(d, dict) or "fel" not in d or not _randJsonPrivat(d):
			return bucata
		schimbat = False
		for k in _VALORI_RAND_JSON:
			v = d.get(k)
			if isinstance(v, (str, int, float)) and not isinstance(v, bool) and v not in ("", "***"):
				d[k] = "***"
				schimbat = True
		return json.dumps(d, ensure_ascii=False) if schimbat else bucata
	return _OBIECT_JSON.sub(inlocuieste, text)


def _mascheazaAccesJson(text):
	"""A private JSON value is hidden entirely, including a numeric PIN or a list."""
	if '"' not in text or ':' not in text:
		return text
	import json
	decodor = json.JSONDecoder()
	parti, pozitie = [], 0
	for m in _SIR_JSON_JETON.finditer(text):
		if m.start() < pozitie or not m.group().startswith('"'):
			continue
		separator = _DUPA_CHEIE_JSON.match(text, m.end())
		if separator is None:
			continue
		try:
			cheie = json.loads(m.group())
		except ValueError:
			continue
		privata = _cheieAccesJsonPrivata(cheie)
		if not privata:
			continue
		inceput = separator.end()
		while inceput < len(text) and text[inceput] in " \t\r\n":
			inceput += 1
		try:
			_valoare, sfarsit = decodor.raw_decode(text, inceput)
		except ValueError:
			# Open quotes have their own context between lines. A cut container remains
			# private until the end of the text, including after a newline.
			if text[inceput:inceput + 1] not in ("[", "{"):
				continue
			sfarsit = len(text)
		parti.extend((text[pozitie:inceput], '"***"'))
		pozitie = sfarsit
	if not parti:
		return text
	parti.append(text[pozitie:])
	return "".join(parti)


# MSM0512A, like the passwords (Eduard, 05.12.2026 00:21; never to be taken out): the MAC of an IPTV PORTAL (Stalker/MAG,
# where it stands for the password) leaves the receiver as 00:1A:79:**:**:** (the first three bytes and the separator
# remain, so its kind can be seen), and chCode (the MAC in base64 in the play addresses of the portal plugins) as
# chCode=***. MCP1112A had made them visible on 11.12.2026; put back by LOT22122. Users and e-mails remain visible, and so
# do the MACs of the receiver itself (the interfaces in RETEA_PROPRIE), 00:00:00:00:00:00, ff:ff:ff:ff:ff:ff and any MAC
# outside a portal context: Bluetooth, Wi-Fi, ip link, the kernel log. A MAC (6 groups with the same separator, : - or
# %3A, not inside a longer string) belongs to a portal when:
# 1. it begins with 00:1A:79 (MAG), anywhere;
# 2. it is the value of the key mac, alone, in small letters and with = (?mac=, &mac=, mac%3D, cookie mac=, mac= at the
#    beginning of a line). A key with a prefix (config.plugins.X.mac=, stalker_mac=) and the JSON key "mac" only by rule 3
#    or 4: config.network.mac, the MAC of a PC to wake up and 'mac': in the list of cards of Network.py are not portals.
#    The same for 12 digits without separators (mac=001A79123456 -> mac=001A79******). MAC: and MAC= in capitals are
#    written by the kernel (own card) and remain;
# 3. its line has a portal sign (stalker, portal, chCode, load.php, <host>/c/);
# 4. the text has a portal sign, and the line has an address (tables of the plugins) or no letter outside the MAC
#    (e-portals.txt, also under an address written "http//" or commented);
# 5. the text is a portal file (Broker: the operations citeste, comanda and scrie on estalker, e-portals, stalker, portal):
#    all of them, except the own ones.
# On the PC and on the server (same function, unelte/asistenta/masca_secrete.py) RETEA_PROPRIE is not the receiver's: there
# is no list of own cards there, so any MAC outside rules 1-4 remains visible.
RETEA_PROPRIE = "/sys/class/net"
MAC_PROPRII_S = 60.0
# without (?i) and with cheap search first: on a 1.4 MB log, three times faster (measured on PC).
_HEXA = "[0-9A-Fa-f]"
_MAC_POATE = re.compile(":" + _HEXA + "{2}:" + _HEXA + "{2}:" + _HEXA + "{2}:" + _HEXA + "{2}:|-" + _HEXA + "{2}-" +
	_HEXA + "{2}-" + _HEXA + "{2}-" + _HEXA + "{2}-|%3[aA]" + _HEXA + "{2}%3[aA]")
# before: nothing hex (except a %XX: mac%3D00%3A1A...), no longer string (8 groups, IPv6); same separator.
_MAC = re.compile(r"(?=" + _HEXA + "{2}(?:[:-]|%3[aA]))(?:(?<!" + _HEXA + r")|(?<=%" + _HEXA + "{2}))(?<!" + _HEXA +
	r"[:-])(?<!" + _HEXA + r"%3[aA])(" + _HEXA + r"{2}(:|-|%3[aA])" + _HEXA + r"{2}\2" + _HEXA + r"{2})\2(" + _HEXA +
	r"{2})\2(" + _HEXA + r"{2})\2(" + _HEXA + r"{2})(?!" + _HEXA + r")(?!(?::|-|%3[aA])" + _HEXA + ")")
_DUPA_CHEIE_MAC = r'''["']?[ \t]*(?:=|:|%3[dD])[ \t]*["']?'''
_MAC_DUPA_CHEIE = re.compile(r'''(?:(?<![\w.-])|(?<=%26)|(?<=%3[fF]))mac[ \t]*(?:=|%3[dD])[ \t]*["']?\Z''')
_MAC_LIPIT = re.compile(r"(?m)((?:^|(?<=[^\w-])|(?<=%26)|(?<=%3[fF]))((?:[\w.-]*[._])?mac)" + _DUPA_CHEIE_MAC +
	r"([0-9A-Fa-f]{6}))([0-9A-Fa-f]{6})(?![0-9A-Za-z])")
_MAC_LIPIT_POATE = re.compile(r'''mac["']?[ \t]*(?:=|:|%3[dD])[ \t]*["']?[0-9A-Fa-f]{12}(?![0-9A-Za-z])''')
_CHCODE = re.compile(r'''(?i)((?:(?<![\w-])|(?<=%26)|(?<=%3f))chCode(?:["']?[ \t]*[=:][ \t]*["']?|%3d))'''
	r'''((?:(?!%26|%23)[^&#\s"'<>,;)}\]|])+)''')
# chCm contains the channel command (play/live.php?mac=<MAC>&..., in clear, encoded or in base64): the historical
# delimiter up to &end= is kept. The value is always hidden, like chCode.
_CHCM_CHEIE = re.compile(r'''(?i)(?:(?<![\w-])|(?<=%26)|(?<=%3f))chCm(?:["']?[ \t]*[=:][ \t]*["']?|%3d|%253d)''')
_CHCM_CAPAT = re.compile(r'''(?i)&end=|%26end%3d|%2526end%253d|chcm|[\s"'<>|]''')
_CHCM_SCURT = re.compile(r'''(?:(?!%26|%23)[^&#\s"'<>,;)}\]|])*''')
# Encoded parameter values are hidden only if decoding contains a secret or a portal MAC (the rules above, with the key in
# front). An encoded user, e-mail address or host (hst=) remains public; the secret key has priority. Signs
# are taken in strings (a C loop, without a return state on each sign: on a 4 MB value, memory and time remain low),
# and the group repeats only every %XX; each repetition requires signs after %XX, so it is not ambiguous, and
# nothing after the value can fall (no return). Those shorter than 8 signs are left replaced.
_PARAM_CODAT = re.compile(r'''(?:(?<==)|(?<=%3[dD])|(?<=%253[dD]))([A-Za-z0-9+/_-]+'''
	r'''(?:(?:%2[BbFf]|%25(?!2[36])[0-9A-Fa-f]{2})+[A-Za-z0-9+/_-]+)*(?:%2[BbFf]|%25(?!2[36])[0-9A-Fa-f]{2})*'''
	r'''(?:%3[dD]|=){0,2})''')
# a longer value is not decoded (an entire file put into a parameter): time remains bounded.
_PARAM_CODAT_MAX = 256 * 1024
_PARAM_CODAT_POATE = re.compile(r"(?:=|%3[dD]|%253[dD])[A-Za-z0-9+/_%-]{8}")
# parameter key: after a sign that is not its own or after a %XX (%26mac%3D: the key is mac, not 26mac).
_CHEIE_PARAM = re.compile(r"(?:^|(?<=[^A-Za-z0-9_.%-])|(?<=%[0-9A-Fa-f]{2}))([A-Za-z0-9_.-]{1,40})(?:=|%3[dD]|%253[dD])\Z")
# text decoded from random bytes (a sum, a misaligned alignment) has control signs or broken UTF-8: it is no longer searched.
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_B64_SEMNE = re.compile(r"[A-Za-z0-9+/_-]{8,}")
_B64_URMARE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/_-")
_SECRET_DECODAT = re.compile(r"(?i)mac|[:@-]|%3a|pass|pwd|psk|parol|token|key|secret|auth|chcode")
_SEMNE_PORTAL = ("stalker", "portal", "chcode", "load.php")
# host of a Stalker portal address, before /c/: with a dot or with a port (and written http//, without a colon).
_GAZDA_C = re.compile(r"(?:[\w-]\.[\w-]|:\d)[\w.:-]*\Z")
_ARE_ADRESA = re.compile(r"(?i)://|%3a//|%3a%2f%2f|\bhttps?//")
_LITERA = re.compile(r"[A-Za-z]")
_MAC_SPECIALE = frozenset(("000000000000", "ffffffffffff"))
_VECIN_MAC = 300
_macProprii = [frozenset(), -1e9]


def _cifreMac(text):
	"""The 12 small hex digits of a MAC written with : - or %3A ("" if it is not a MAC)."""
	cifre = (text or "").strip().lower().replace("%3a", "").replace(":", "").replace("-", "")
	return cifre if len(cifre) == 12 and not cifre.strip("0123456789abcdef") else ""


def macuriProprii():
	"""MACs of the receiver's network cards (12 small hex digits), from RETEA_PROPRIE/<card>/address; read at first use
	and again at most once every MAC_PROPRII_S seconds (a Wi-Fi adapter plugged into USB after boot)."""
	acum = _ceasSurse()
	stiute, cand = _macProprii
	if acum - cand < MAC_PROPRII_S:
		return stiute
	gasite = set()
	try:
		placi = os.listdir(RETEA_PROPRIE)
	except OSError:
		placi = ()
	for placa in placi:
		try:
			with open(os.path.join(RETEA_PROPRIE, placa, "address"), encoding="ascii", errors="replace") as f:
				cifre = _cifreMac(f.read(64))
		except OSError:
			continue
		if cifre:
			gasite.add(cifre)
	_macProprii[:] = [frozenset(gasite), acum]
	return _macProprii[0]


def _semnPortal(mic):
	"""An IPTV portal sign in a text with lowercase letters: stalker, portal, chcode, load.php or <host>/c/."""
	if any(semn in mic for semn in _SEMNE_PORTAL):
		return True
	poz = mic.find("/c/")
	while poz >= 0:
		if _GAZDA_C.search(mic, max(0, poz - 80), poz):
			return True
		poz = mic.find("/c/", poz + 3)
	return False


def textDePortal(text):
	"""The text has an IPTV portal sign (rule 4 above); cheap search, even on a log of several MB."""
	return _semnPortal((text or "").lower())


def _randul(text, inceput, sfarsit):
	"""The line where a match stands, at most _VECIN_MAC signs on each side."""
	margine = max(0, inceput - _VECIN_MAC)
	i = text.rfind("\n", margine, inceput)
	j = text.find("\n", sfarsit, sfarsit + _VECIN_MAC)
	return text[i + 1 if i >= 0 else margine:j if j >= 0 else min(len(text), sfarsit + _VECIN_MAC)]


def _macDePortal(text, m, portal):
	"""Rules 2-4 for the matched MAC of a portal: the entire text has a portal sign (without it, no line has one)."""
	inceput_mac, sfarsit_mac = m.span()
	# the mac key does not pass the end of the line (after it only spaces and tabs).
	if _MAC_DUPA_CHEIE.search(text, max(0, inceput_mac - 64), inceput_mac):
		return True
	if not portal:
		return False
	margine = max(0, inceput_mac - _VECIN_MAC)
	i = text.rfind("\n", margine, inceput_mac)
	inceput = i + 1 if i >= 0 else margine
	j = text.find("\n", sfarsit_mac, sfarsit_mac + _VECIN_MAC)
	sfarsit = j if j >= 0 else min(len(text), sfarsit_mac + _VECIN_MAC)
	rand = text[inceput:sfarsit]
	if _semnPortal(rand.lower()) or _ARE_ADRESA.search(rand):
		return True
	# the entire line (not a piece of a long line) without letters outside MACs (and a # comment).
	intreg = (i >= 0 or margine == 0) and (j >= 0 or sfarsit == len(text))
	return intreg and not _LITERA.search(_MAC.sub("", rand.split("#", 1)[0]))


def _decodari(valoare):
	"""MSK0512A: texts that a parameter value can hide: encoding once or twice in the address (%3A, %253A) and base64 (standard
	or for addresses), and after a prefix of at most 3 signs, with or without the =-s at the end, and cut."""
	if len(valoare) > _PARAM_CODAT_MAX:
		return
	v = valoare
	if "%" in v:
		v = unquote(v)
		yield v
		if "%" in v:
			# encoded twice: the text, then (below) the base64 written like that (%252B, %253D).
			v = unquote(v)
			yield v
	v = v.rstrip("=")
	# only hex digits and dashes (sums, identifiers, UUIDs): it is not text base64 (measured: on a log with many sums,
	# time remains).
	if not _B64_SEMNE.fullmatch(v) or not v.strip("0123456789abcdefABCDEF-"):
		return
	v = v.replace("-", "+").replace("_", "/")
	for k in range(4):
		s = v[k:]
		if len(s) % 4 == 1:
			s = s[:-1]
		try:
			d = base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")
		except (binascii.Error, ValueError):
			continue
		if d.count("\ufffd") <= 2 and not _CONTROL.search(d):
			yield d


def _codatCuSecret(cheie, decodat, rand_portal):
	"""Same policy for decoded content: a password, a token, a key, or a portal MAC (with its key in front: mac=, chCode=; or
	only a MAC, when the line of the parameter has a portal sign, like rule 3 for the clear text). rand_portal: the function
	that answers whether that line has a portal sign (called only when needed).
	The helpers below do not decode parameters and do not re-call this function."""
	proba = cheie + "=" + decodat
	if _SECRET_DECODAT.search(proba) and mascheazaMac(proba, codate=False) != proba:
		return True
	if _MAC_POATE.search(decodat) and rand_portal is not None and rand_portal() and mascheazaMac(decodat, True, codate=False) != decodat:
		return True
	if (_PAROLA_VALOARE.search(proba) or _JETON_VALOARE.search(proba) or _VALOARE_XML_PRIVATA.search(decodat) or
			_BEARER.search(decodat)):
		return True
	return (_mascheazaDupaRand(decodat) != decodat or _parolaSurse(decodat) != decodat or
		mascheazaJetoaneDupaForma(decodat) != decodat or _mascheazaCheiPrivate(decodat) != decodat or
		_mascheazaComandaPlayer(decodat) != decodat or _mascheazaJetoaneCale(decodat) != decodat)


def _mascheazaChCm(text):
	"""MSK0512A: the value of every chCm= becomes *** (see _CHCM_CHEIE), also when it is cut before its MAC."""
	parti, poz = [], 0
	for m in _CHCM_CHEIE.finditer(text):
		inceput = m.end()
		if m.start() < poz:
			continue
		capat = _CHCM_CAPAT.search(text, inceput, inceput + 4096)
		if capat and capat.start() > inceput and capat.group()[:1] in "&%":
			sfarsit = capat.start()
		else:
			sfarsit = _CHCM_SCURT.match(text, inceput).end()
		if sfarsit > inceput:
			parti.append(text[poz:inceput])
			parti.append("***")
			poz = sfarsit
	if not parti:
		return text
	parti.append(text[poz:])
	return "".join(parti)


def _mascheazaParametriCodati(text):
	"""MSK0512A: chCm=*** after the key; by form, encoded parameter values that hide a secret (see above)."""
	if "chcm" in text.lower():
		text = _mascheazaChCm(text)
	if not _PARAM_CODAT_POATE.search(text):
		return text

	def inlocuieste(m):
		if len(m.group(1)) < 8:
			return m.group(0)
		# „=” followed by other base64 signs is not the end of a value (a=QUJD=QUJD=...), but a separator: it is not decoded.
		if m.group(1)[-1:] == "=" and m.string[m.end():m.end() + 1] in _B64_URMARE:
			return m.group(0)
		c = _CHEIE_PARAM.search(m.string, max(0, m.start() - 48), m.start())
		cheie = c.group(1) if c else ""

		def rand_portal():
			return _semnPortal(_randul(m.string, *m.span()).lower())
		for decodat in _decodari(m.group(1)):
			if _codatCuSecret(cheie, decodat, rand_portal):
				return "***"
		return m.group(0)
	return _PARAM_CODAT.sub(inlocuieste, text)


def mascheazaMac(text, portal=None, fisier_portal=False, codate=True):
	"""The MACs of the IPTV portals become 00:1A:79:**:**:** and chCode=***; the MACs of the receiver and those outside a
	portal context remain (the rules above RETEA_PROPRIE). portal: the portal sign of the whole text, given by the caller
	when the text is a piece of a larger one (None: searched in the text); fisier_portal: the text belongs to a portal file;
	codate: also the encoded values of the parameters (False only for text that is already decoded)."""
	if not text:
		return text or ""
	if codate:
		text = _mascheazaParametriCodati(text)
	if "chcode" in text.lower():
		text = _CHCODE.sub(r"\1***", text)
	proprii = None
	if "mac" in text and _MAC_LIPIT_POATE.search(text):
		proprii = macuriProprii()

		def lipit(m):
			cifre = (m.group(3) + m.group(4)).lower()
			if cifre in proprii or cifre in _MAC_SPECIALE:
				return m.group(0)
			cheie_mac = m.group(2) == "mac" and _MAC_DUPA_CHEIE.search(m.group(1)[:-6])
			if not (fisier_portal or cheie_mac or _semnPortal(_randul(m.string, *m.span()).lower())):
				return m.group(0)
			return m.group(1) + "******"
		text = _MAC_LIPIT.sub(lipit, text)
	if not _MAC_POATE.search(text):
		return text
	if proprii is None:
		proprii = macuriProprii()
	if fisier_portal:
		portal = True
	elif portal is None:
		portal = textDePortal(text)

	def inlocuieste(m):
		cifre = _cifreMac(m.group(0))
		if cifre in _MAC_SPECIALE or cifre in proprii:
			return m.group(0)
		if not (fisier_portal or cifre.startswith("001a79") or _macDePortal(text, m, portal)):
			return m.group(0)
		s = m.group(2)
		return m.group(1) + s + "**" + s + "**" + s + "**"
	return _MAC.sub(inlocuieste, text)


# MSM0512A: a private key from a PEM block (-----BEGIN ... PRIVATE KEY----- ... -----END ... PRIVATE KEY-----) does not
# leave: each line of it becomes *** (lines remain, as with piece masking and line-by-line reading); a cut block, without
# END, until the end of the text; and written in a string (JSON, Python) with \n. Certificates (public) remain.
_PEM_BLOC = re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[ \t]*\r?\n)(.*?)(?=-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S)
_PEM_BLOC_SCRIS = re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----(?:\\r)?\\n)(.*?)"
	r"(?=(?:\\r)?\\n-----END [A-Z0-9 ]*PRIVATE KEY-----|[\"'\r\n]|\Z)", re.S)
_RAND_PLIN = re.compile(r"[^\r\n]+")


def _mascheazaCheiPrivate(text):
	"""The body of PEM private keys becomes *** (line by line); the rest of the text remains."""
	if "PRIVATE KEY-----" not in text:
		return text
	text = _PEM_BLOC_SCRIS.sub(lambda m: m.group(1) + ("***" if m.group(2) else ""), text)
	return _PEM_BLOC.sub(lambda m: m.group(1) + _RAND_PLIN.sub("***", m.group(2)), text)


_MENIU_XML = re.compile(r'''<menu\b(?:[^<>"']|"[^"]*"|'[^']*')*>''', re.I)
_ID_MENIU_XML = re.compile(r'''(?<![\w:.-])key\s*=\s*(?:"[A-Za-z0-9_.-]+"|'[A-Za-z0-9_.-]+')''')


def mascheazaParole(text):
	"""The public key attribute of the XML menu is not an access key."""
	if not text or "<menu" not in text.lower():
		return _mascheazaParole(text)
	valori = {}
	prefix = "HDSIDENTIFICATORMENIU"
	while prefix in text:
		prefix += "X"
	def pastreaza(m):
		marcaj = prefix + str(len(valori)) + "FINAL"
		valori[marcaj] = m.group()
		return marcaj
	text = _MENIU_XML.sub(lambda m: _ID_MENIU_XML.sub(pastreaza, m.group()), text)
	text = _mascheazaParole(text)
	for marcaj, valoare in valori.items():
		text = text.replace(marcaj, valoare)
	return text


# ZTT2112A: the private half of a ZeroTier identity (address:0:public:private) and the profiles of tailscale.state (base64 with the
# private keys inside), when they appear without a key name that the rules below recognize.
_IDENTITATE_RETEA = re.compile(r'(?i)(\b[0-9a-f]{10}:0:[0-9a-f]{128}:)[0-9a-f]{128}|("profile-[^"]*"\s*:\s*")[^"]{20,}')


def _mascheazaParole(text):
	"""Output to the team: passwords, PINs, keys, and tokens become ***; all the rest of the
	text remains as is. Removed in 0.7.8 (RULE 0) and put back in 0.8.0: Eduard, 24.11.2026 11:39 ("it's a mistake in the
	last two versions"), after analysis by el bandido (LegitFTA 28717 post-110339). On the TV and in the web interface,
	passwords remain in cleartext; here only what leaves the receiver and the interface log on
	disk passes. Users and e-mails remain visible (PRL1); of the MACs, only those of the IPTV portals are hidden
	(MSM0512A, mascheazaMac), those of the receiver remain.
	Large text (a 1.4 MB log: ~10 s on a busy SF8008) is worked on in pieces of whole lines (_BUCATA_MASCA),
	so that the global Python lock is released between pieces and the interface thread does not stall; the result is
	the same as on the whole text at once (quoted values are cleaned before splitting)."""
	if not text:
		return ""
	text = _mascheazaJetoaneCale(text)
	text = _mascheazaComandaPlayer(text)
	text = _mascheazaNavigator(text)
	# MSM0512A: before splitting into pieces (a PEM block can cross a piece boundary).
	text = _mascheazaCheiPrivate(text)
	text = _IDENTITATE_RETEA.sub(lambda m: (m.group(1) or m.group(2)) + "***", text)
	text = _VALOARE_XML_PRIVATA.sub(lambda m: m.group(1) + "***", text)
	if len(text) >= _TEXT_MARE_SURSE:
		# MSK0212B: an entire log (tester logs, op log) also sees the source added a moment ago.
		verificaSurseAcum()
	# settings lines from the JSON of web pages (read via op command or op read).
	text = _mascheazaRanduriJson(text)
	text = _mascheazaAccesJson(text)
	# First quoted values: line rules must not lose the opening quote.
	text = MascaValoriCitate().aplica(text)
	if len(text) <= _BUCATA_MASCA:
		# MSK0212A: before the _POATE_PAROLA gate (a line http://host/u/p/1.ts has no sign of it) and old address rules
		# (a password with @ : = is not broken into them).
		text = mascheazaMac(text)
		text = _parolaSurse(text)
		text = mascheazaConturi(text)
		text = mascheazaJetoane(text)
		if not _POATE_PAROLA.search(text):
			return text
		text = _mascheazaDupaRand(_PAROLA_RAND.sub(_steluteRandPrivat, text))
		return _parolaLimbi(text) if _POATE_PAROLA_LIMBI.search(text) else text
	# MSM0512A: the portal sign is searched once, in the whole text (the portal address can be in a different piece than the MACs).
	portal = textDePortal(text)
	bucati = []
	limbi = False
	inceput, lungime = 0, len(text)
	while inceput < lungime:
		capat = inceput + _BUCATA_MASCA
		while True:
			sfarsit = text.find("\n", capat) if capat < lungime else -1
			sfarsit = lungime if sfarsit < 0 else sfarsit + 1
			bucata = text[inceput:sfarsit]
			if sfarsit < lungime and _valoareDeschisa(bucata):
				capat = sfarsit + _BUCATA_MASCA
				continue
			bucata = mascheazaMac(bucata, portal)
			bucata = _parolaSurse(bucata)
			bucata = mascheazaConturi(bucata)
			bucata = mascheazaJetoane(bucata)
			if not _POATE_PAROLA.search(bucata):
				break
			bucata = _PAROLA_RAND.sub(_steluteRandPrivat, bucata)
			if sfarsit >= lungime or not _valoareDeschisa(bucata):
				bucata = _mascheazaDupaRand(bucata)
				limbi = limbi or bool(_POATE_PAROLA_LIMBI.search(bucata))
				break
			# a value between quotes opened here closes in the next piece: we work on them together.
			capat = sfarsit + _BUCATA_MASCA
		bucati.append(bucata)
		inceput = sfarsit
	# as on the whole text: translated labels are searched in all lines if any of their words appear anywhere.
	if limbi:
		bucati = [_parolaLimbi(b) for b in bucati]
	return "".join(bucati)


def _valoareDeschisa(bucata):
	context = MascaValoriCitate()
	context.aplica(bucata)
	return bool(context.ghilimea)


def _mascheazaDupaRand(text):
	"""Expressions after _PAROLA_RAND, in the same order."""
	text = _PAROLA_VALOARE.sub(_steluteValoarePrivata, text)
	text = _PAROLA_OPTIUNE.sub(r"\1***", text)
	text = _PAROLA_URL.sub(r"\1***\2", text)
	text = _PAROLA_URL_CODAT.sub(r"\1***\2", text)
	text = _PAROLA_URL_GOL.sub(r"\1***\2", text)
	text = _PAROLA_URL_CALE.sub(r"\1***/", text)
	text = _FLUX_CALE.sub(r"\1***", text)
	text = _FLUX_CALE_FARA_SCHEMA.sub(r"\1***", text)
	text = _FLUX_CALE_CODAT.sub(r"\1***", text)
	text = _FLUX_PARAMETRU.sub(r"\1***", text)
	text = _FLUX_PARAMETRU_CODAT.sub(r"\1***", text)
	text = _PAROLA_LINIE.sub(r"\1***", text)
	text = _CHEIE_LINIE_N.sub(r"\1***", text)
	text = _PAROLA_PRIETEN.sub(r"\1***", text)
	text = _PAROLA_ANTET.sub(r"\1***", text)
	text = _PAROLA_SISTEM.sub(r"\1***\2", text)
	text = _PAROLA_SAMBA.sub(r"\1***\2", text)
	return _parolaDinListe(text)


def _parolaDinListe(text):
	"""MSK0112A: password from an Xtream address without a prefix of a channel (see _LISTA_REFERINTA); the user remains."""
	text = _LISTA_REFERINTA.sub(r"\1***\2", text)
	return _LISTA_REFERINTA_CODAT.sub(r"\1***\2", text)


def mascheazaAdreseListe(text):
	"""Only IPTV list addresses: the password in the path and parameters becomes ***, the rest of the text remains
	untouched (cleaning PC copies of assistant responses, R/MSK0112A/curata_sesiuni.py)."""
	if not text:
		return text or ""
	for expresie, inlocuire in ((_PAROLA_URL_CALE, r"\1***/"), (_FLUX_CALE, r"\1***"), (_FLUX_CALE_FARA_SCHEMA, r"\1***"),
			(_FLUX_CALE_CODAT, r"\1***"), (_FLUX_PARAMETRU, r"\1***"), (_FLUX_PARAMETRU_CODAT, r"\1***")):
		text = expresie.sub(inlocuire, text)
	return _parolaDinListe(text)


# MSK0212A (02.12.2026): an Xtream address without a prefix outside a channel reference (a player log after
# server redirection: http://host:8080/<u>/<p>/123.ts; a server log on the receiver: GET /<u>/<p>/1.ts) is not
# distinguished by form from an ordinary address (http://site/a/b/123). The mask reads IPTV sources from receiver
# settings on demand and hides ONLY the password:
# - from <host>[:port]/<u>/<p>/<id> when the host is that of a source (any port: the server redirects on other ports too);
# - from /<u>/<p>/<id>, with or without host, when (u, p) is exactly an account pair, raw or encoded as in the
# address. Sources: surse.json (Components/HdsIptvSurse: M3U, list host and account from get.php; Xtream,
# server, base, user and password; Stalker, portal and base; not demo list) and bouquets with streams, only lines
# that themselves have the form of an account (host/u/p/id, /live|movie|series|timeshift/u/p/, username= and password=,
# u:p@host). Not read: Legal Online TV (free channels, no accounts), image IPTV bouquets, and local
# loop (127.0.0.1:8897/tv/<source>/<key> has no account). The user, host, port, and id remain.
# The list stays in memory (a snapshot replaced by a single assignment). File signature (stat) is checked at most once
# every VERIFICARE_SURSE_S seconds (interface log and op read call the line mask) and the list is remade only when the
# signature has changed; an unchanged bouquet is not read again. A file that cannot be read keeps what was known about
# it. Nothing from the list is written to the log.
# MSK0212B (02.12.2026), forms remaining after MSK0212A:
# - after id any path can follow (HLS: /u/p/123/index.m3u8 and its pieces, with or without extension), at the host of a source and
#   at the exact pair; at the source host, /hlsr/<token>/u/p/123/... and /hls/<token>/...: the token is also an access date (in
#   /hlsr/ always, in /hls/ only when it has the form of a token: >= 16 signs, with letters and digits); without host, the /hlsr/
#   token only when the account after it is that of a pair;
# - the path in front of the account (server put with a path: http://host/xtream/u/p/123): from server/base, from get.php address,
#   and from bouquets (4+ segments, only when the same <host>/<path>/<u>/<p> has at least PRAG_CONT_IN_CALE ids);
# - M3U lists without account in the address (from stick or simple address): their channels (canale-<source>.json), with
#   the same id threshold per account (a free list with a few host/a/b/1.m3u8 channels does not make the host a source);
# - password with / or space, printed decoded (/u/pa ssword/1.ts, and after /hlsr/<token>/): searched exactly; password with +
#   instead of space;
# - IPv6 host in brackets ([2001:db8::1]:8080/u/p/1);
# - by their form (and without known host or account), HLS segments of Xtream panels: /hls/<u>/<p>/<id>/<md5>/...,
#   /hlsr/<token>/<u>/<p>/<id>/..., /hls/<md5>/<id>_<n>.ts; /timeshifts/<u>/<p>/ as /timeshift/; id and with .ch;
# - pairs search all triplets (and overlapping ones: /cale/u/123456/789.ts with numeric password);
# - list generation (generatieSurse) enters the cache key per line (capture, interface log);
# - verificaSurseAcum: without thinning, at the beginning of each assistant operation (and op capture) and on large texts.
DOSAR_BUCHETE = "/etc/enigma2"
SURSE_IPTV = "/etc/enigma2/hds_iptv/surse.json"
VERIFICARE_SURSE_S = 2.0
# an account guessed only from the path (deep form from bouquets, channels of a list) is taken from this many ids: an Xtream account has
# tens or thousands of channels, a free list rarely has three channels that differ only by the number at the end (/tv/ro/digi/4, /5).
PRAG_CONT_IN_CALE = 3
_ceasSurse = time.monotonic
_FELURI_CU_CONT = ("m3u", "xtream", "stalker")
_CAMPURI_GAZDA = ("adresa", "server", "baza", "portal")
_BUCHETE_FARA_CONTURI = ("userbouquet.hdsiptv.", "subbouquet.hdsiptv_", "userbouquet.legal_online_tv.")
_GAZDE_LOCALE = frozenset(("127.0.0.1", "localhost", "::1", "0.0.0.0"))
_CAI_CONT = ("live", "movie", "series", "timeshift", "timeshifts")
_CAI_LISTA = ("playlist", "get", "m3u")
_PRIMELE_CONT = frozenset(_CAI_CONT + _CAI_LISTA)
# MSK0212B: words between the source host and the account (and /hls/<u>/<p>/<id>, /catchup/<u>/<p>/<id>/...).
_CUVINTE_CONT = _CAI_CONT + ("catchup", "hls")
# after /hls/<segment>/: <p>/<id> at the end or before a path (the segment was the user, not a token).
_DUPA_UTILIZATOR = re.compile(r"[^/\s]+/\d+(?:\.[A-Za-z0-9]+)?(?:[/?#]|\Z)")
_NUME_CONT = ("username", "user", "usr", "uname", "login")
_NUME_PAROLA = ("password", "pass", "passwd", "pwd")
_FLUX_BUCHET = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*)%3a(//|%2f%2f)([^\s:]+)")
_DOUA_PUNCTE_CODAT = re.compile(r"(?i)%3a")
_ID_CONT = re.compile(_LISTA_ID + r"\Z", re.I)
_HEX_MARE = re.compile(r"%[0-9A-F]{2}")
# MSK0212B: after id and a path (HLS).
_CAPAT_CONT = r"(?=$|[\s\"'<>)\]|:,;&?#/]" + _CAPAT_LIPIT + r")"
# the password segment can be wide (anything except / and space): the match with the pair is exact. Only the beginning
# of the triplet is consumed, so that overlapping triplets can be tried.
_CALE_CONT = re.compile(r"/(?=([^/\s]+)/([^/\s]+)/" + _LISTA_ID + _CAPAT_CONT + r")", re.I)
_CALE_CONT_TAIATA = re.compile(r"/([^/\s]+)/([^/\s]+)(?=\r?$)", re.M)
_HLSR_INAINTE = re.compile(r"(?i)/hlsr/(" + _LISTA_SEGMENT + r")/\Z")
# address of a channel in canale-<source>.json: an entire JSON string starting with the schema (search starts from quotes,
# not from every letter in 3 MB).
_ADRESA_JSON = re.compile(r"\"([A-Za-z][A-Za-z0-9+.-]{0,15}://[^\"\\\s]+)")
_ID_SURSA = re.compile(r"[0-9A-Za-z_-]{1,64}\Z")
_ARE_CIFRA = re.compile(r"\d")
# HLS segments of Xtream panels, by their form (and without known host or account): /hls/<u>/<p>/<id>/<md5>/<id>_<n>.ts,
# /hlsr/<token>/<u>/<p>/<id>/<n>/... (and resuming /<start>/<end>/index.m3u8), /hls/<md5>/<id>_<n>.ts.
_HLS_XTREAM = re.compile(r"(?i)(/hls/" + _LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(/\d+/)[0-9a-f]{32}(?=/)")
_HLSR_XTREAM = re.compile(r"(?i)(/hlsr/)" + _LISTA_SEGMENT + r"(/" + _LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(/\d+/)")
_HLS_JETON_SEGMENT = re.compile(r"(?i)(/hls/)[0-9a-f]{32}(/\d+_\d+\.ts)")
_ARE_LITERA = re.compile(r"[A-Za-z]")
# address piece from a host: until space, quotes, or < > (all are also ends in _CAPAT_CONT).
_CAPAT_BUCATA = re.compile(r"[^\s\"'<>]*")
_GOL_SURSE = (frozenset(), frozenset(), frozenset(), ())
_GOL_FLUXURI = (frozenset(), frozenset(), frozenset())
_lacat_surse = threading.Lock()
_lista_surse = None
_surse_verificat_la = None
_generatii = count(1)


class _ListaSurse(object):
	"""Source snapshot: hosts, pairs (u, p) (decoded and as they stand in the address), paths in front of the
	account, user forms for fast search, passwords searched exactly, file signature, what was found in each
	bouquet and in each channel file (reused as long as it doesn't change) and generation (increases only when hosts,
	pairs, or paths actually change)."""
	__slots__ = ("semnatura", "nume", "buchete", "din_surse", "canale", "gazde", "perechi", "cai", "utilizatori",
		"forme", "literale", "generatie")

	def __init__(self, semnatura=None, nume=(), buchete=None, din_surse=_GOL_SURSE, canale=None):
		self.semnatura, self.nume, self.buchete, self.din_surse = semnatura, tuple(nume), buchete or {}, din_surse
		self.canale = canale or {}
		gazde, perechi, cai = set(din_surse[0]), set(din_surse[1]), set(din_surse[2])
		for _cheie, g, p, c in tuple(self.buchete.values()) + tuple(self.canale.values()):
			gazde.update(g)
			perechi.update(p)
			cai.update(c)
		self.gazde = tuple(sorted(gazde - _GAZDE_LOCALE))
		self.perechi = frozenset(perechi)
		cai.discard("")
		# longest first (xtream/live before xtream).
		self.cai = tuple(sorted(cai, key=lambda c: (-len(c), c)))
		forme, literale = set(), []
		for u, p in self.perechi:
			codat = quote(u, safe="")
			forme.update((u, codat, _HEX_MARE.sub(lambda m: m.group().lower(), codat), quote_plus(u, safe="")))
			if "/" in p or any(c.isspace() for c in p):
				# the expression starts with the searched text (fast search on 2 MB); the /hlsr/ token in front is taken by _ascundeTriplete.
				literale.append((p, re.compile("/" + re.escape(u) + "/(" + re.escape(p) + r")/(?=\d)")))
		self.forme = frozenset(forme)
		self.utilizatori = tuple(sorted(forme))
		self.literale = tuple(literale)
		self.generatie = 0


def _gazdaAdresei(adresa):
	adresa = adresa.strip() if isinstance(adresa, str) else ""
	if not adresa or adresa.startswith("/"):
		return ""
	if "://" not in adresa:
		adresa = "http://" + adresa
	try:
		return (urlsplit(adresa).hostname or "").lower()
	except ValueError:
		return ""


def _caleBaza(adresa, fara_fisier=False):
	"""MSK0212B: path before the account (http://host/xtream -> xtream; with fara_fisier, .../panou/get.php -> panel)."""
	adresa = adresa.strip() if isinstance(adresa, str) else ""
	if not adresa or adresa.startswith("/"):
		return ""
	if "://" not in adresa:
		adresa = "http://" + adresa
	try:
		parti = [p for p in urlsplit(adresa).path.split("/") if p]
	except ValueError:
		return ""
	if fara_fisier and parti and "." in parti[-1]:
		parti.pop()
	return "/".join(parti)


def _cuDecodate(gasite):
	perechi = set()
	for u, parola in gasite:
		if u and parola:
			perechi.update(((u, parola), (unquote(u), unquote(parola))))
	return tuple(perechi)


def _contDinAdresa(adresa):
	"""(host, written pairs (u:p@host, username= and password=), pairs in the path, path in front of the account, deep)
	from a list or stream address; pairs both as written and decoded. Deep: form with 4+ segments without a known
	word (<path>/<u>/<p>/<id>), which requires PRAG_CONT_IN_CALE ids on the same account (see _strangeConturi)."""
	from urllib.parse import parse_qs
	try:
		p = urlsplit(adresa)
		gazda = (p.hostname or "").lower()
	except ValueError:
		return "", (), (), "", False
	scrise = []
	try:
		if p.username and p.password:
			scrise.append((p.username, p.password))
	except ValueError:
		pass
	q = parse_qs(p.query)
	u = next((q[k][0] for k in _NUME_CONT if q.get(k)), "")
	parola = next((q[k][0] for k in _NUME_PAROLA if q.get(k)), "")
	if u and parola:
		scrise.append((u, parola))
	din_cale, cale, adanca = [], "", False
	parti = p.path.split("/")[1:]
	if len(parti) == 3 and _ID_CONT.match(parti[2]):
		din_cale.append((parti[0], parti[1]))
	elif len(parti) >= 4 and parti[0].lower() in _CAI_CONT:
		din_cale.append((parti[1], parti[2]))
	elif len(parti) >= 3 and parti[0].lower() in _CAI_LISTA:
		din_cale.append((parti[1], parti[2]))
	elif len(parti) >= 4 and _ID_CONT.match(parti[-1]) and all(parti[:-1]):
		din_cale.append((parti[-3], parti[-2]))
		cale, adanca = "/".join(parti[:-3]), True
	return gazda, _cuDecodate(scrise), _cuDecodate(din_cale), cale, adanca


def _strangeConturi(adrese, prag):
	"""(hosts, pairs, paths) from stream addresses (bouquets, list channels). Channels of the same account differ only by id:
	a single row on <host>/<path>/<u>/<p> is analyzed (a bouquet of 20000). An account from the path is taken when it has
	at least `prag` ids (deep form: PRAG_CONT_IN_CALE); the one written in the address (u:p@, password=) is taken immediately."""
	gazde, perechi, cai = set(), set(), set()
	vazute = {}
	for adresa in adrese:
		fara = adresa
		# simple address (almost all channels of an Xtream list): directly to the queue; otherwise without fragment (#User-Agent=...
		# after id, in enigma2 bouquets), without headers after | (address|User-Agent=...) and without query; @ counts only
		# in the host (a password can have @ in the path).
		if "#" in adresa or "|" in adresa or "?" in adresa or "@" in adresa:
			fara = adresa.split("#", 1)[0].split("|", 1)[0]
			interogare = "?" in fara
			fara = fara.split("?", 1)[0]
			in_gazda = fara.partition("://")[2].split("/", 1)[0]
			if interogare or "@" in in_gazda:
				gazda, scrise, din_cale, _cale, _adanca = _contDinAdresa(adresa)
				if scrise and gazda and gazda not in _GAZDE_LOCALE:
					gazde.add(gazda)
					perechi.update(scrise)
					perechi.update(din_cale)
					continue
				if "@" in in_gazda:
					continue
		cap, _sep, coada = fara.rpartition("/")
		if not _ID_CONT.match(coada):
			s = fara.split("/", 4)
			if len(s) < 5 or s[3].lower() not in _PRIMELE_CONT:
				continue
		v = vazute.get(cap)
		if v is None:
			vazute[cap] = [1, fara, {coada}]
		elif v[0] < PRAG_CONT_IN_CALE and coada not in v[2]:
			v[0] += 1
			v[2].add(coada)
	for n, adresa, _coada in vazute.values():
		gazda, _scrise, din_cale, cale, adanca = _contDinAdresa(adresa)
		if not din_cale or not gazda or gazda in _GAZDE_LOCALE or n < (max(prag, PRAG_CONT_IN_CALE) if adanca else prag):
			continue
		gazde.add(gazda)
		perechi.update(din_cale)
		if cale:
			cai.add(cale)
	return frozenset(gazde), frozenset(perechi), frozenset(cai)


def _dinSurseJson(vechi):
	"""(hosts, pairs, paths, M3U sources without account in the address) from surse.json; without file, nothing; a file that cannot
	be read keeps what was there."""
	import json
	try:
		with open(SURSE_IPTV, "rb") as f:
			date = json.loads(f.read().decode("utf-8"))
	except FileNotFoundError:
		return _GOL_SURSE
	except (OSError, ValueError):
		return vechi
	surse = date.get("surse") if isinstance(date, dict) else None
	gazde, perechi, cai, fara_cont = set(), set(), set(), []
	for s in surse if isinstance(surse, list) else ():
		if not isinstance(s, dict) or s.get("fel") not in _FELURI_CU_CONT:
			continue
		for camp in _CAMPURI_GAZDA:
			gazde.add(_gazdaAdresei(s.get(camp)))
		adresa = s.get("adresa")
		cont_in_adresa = False
		if isinstance(adresa, str) and "://" in adresa:
			_gazda, scrise, din_cale, _cale, _adanca = _contDinAdresa(adresa.strip())
			perechi.update(scrise)
			perechi.update(din_cale)
			cont_in_adresa = bool(scrise or din_cale)
			if scrise:
				cai.add(_caleBaza(adresa, fara_fisier=True))
		u, parola = s.get("utilizator"), s.get("parola")
		if isinstance(u, str) and isinstance(parola, str) and u and parola:
			perechi.add((u, parola))
		if s.get("fel") == "xtream":
			for camp in ("server", "baza"):
				cai.add(_caleBaza(s.get(camp)))
		elif s.get("fel") == "m3u" and not cont_in_adresa and isinstance(s.get("id"), str) and _ID_SURSA.match(s["id"]):
			fara_cont.append(s["id"])
	gazde.discard("")
	cai.discard("")
	return frozenset(gazde), frozenset(perechi), frozenset(cai), tuple(sorted(fara_cont))


def _dinBuchet(cale):
	"""(hosts, pairs, paths) from bouquet lines that have account format; other streams are ignored."""
	with open(cale, "rb") as f:
		date = f.read()
	if b"%3a" not in date and b"%3A" not in date:
		return _GOL_FLUXURI

	def adrese():
		for m in _FLUX_BUCHET.finditer(date.decode("utf-8", "replace")):
			# reference written by enigma2 (only ":" encoded) or full encoded address (http%3A%2F%2F..., like 5002)
			rest = unquote(m.group(3)) if m.group(2) != "//" else _DOUA_PUNCTE_CODAT.sub(":", m.group(3))
			yield m.group(1) + "://" + rest
	return _strangeConturi(adrese(), 1)


def _caleCanale(sursa):
	return os.path.join(os.path.dirname(SURSE_IPTV), "canale-%s.json" % sursa)


def _dinCanale(cale):
	"""MSK0212B: (hosts, pairs, paths) from M3U list channels without account in address (channels-<source>.json, rows [key,
	name, group, address]); addresses are searched in bytes, no json.loads on 30000 channels; PRAG_CONT_IN_CALE IDs on
	account."""
	with open(cale, "rb") as f:
		date = f.read()
	if b"://" not in date:
		return _GOL_FLUXURI
	return _strangeConturi((m.group(1) for m in _ADRESA_JSON.finditer(date.decode("utf-8", "replace"))), PRAG_CONT_IN_CALE)


def _numeBuchete():
	return tuple(sorted(n for n in os.listdir(DOSAR_BUCHETE) if n.endswith((".tv", ".radio")) and
		not n.startswith(_BUCHETE_FARA_CONTURI)))


def _stari(cai):
	stari = []
	for cale in cai:
		try:
			st = os.stat(cale)
			stari.append((st.st_mtime_ns, st.st_size))
		except OSError:
			stari.append(None)
	return stari


def _semnaturaSurse(nume, canale=()):
	return (SURSE_IPTV, DOSAR_BUCHETE, tuple(nume), tuple(canale), tuple(_stari((SURSE_IPTV, DOSAR_BUCHETE) +
		tuple(os.path.join(DOSAR_BUCHETE, n) for n in nume) + tuple(canale))))


def _dinFisiere(cai, vechi, citeste):
	"""{path: (stat key, hosts, pairs, paths)}: an unchanged file is not read again; one that cannot be read keeps
	what was known from it."""
	rez = {}
	for cale in cai:
		inainte = vechi.get(cale)
		try:
			st = os.stat(cale)
			cheie = (st.st_mtime_ns, st.st_size)
			if inainte is not None and inainte[0] == cheie:
				rez[cale] = inainte
				continue
			rez[cale] = (cheie,) + citeste(cale)
		except OSError:
			if inainte is not None:
				rez[cale] = inainte
	return rez


def _refaSurse(vechi):
	try:
		nume = _numeBuchete()
	except OSError:
		nume = vechi.nume if vechi is not None else ()
	# states are taken BEFORE reading (surse.json, bouquets, then channel files): a write made between stat and read
	# changes the signature for the next check, so it does not remain unseen.
	stari = _stari((SURSE_IPTV, DOSAR_BUCHETE) + tuple(os.path.join(DOSAR_BUCHETE, n) for n in nume))
	din_surse = _dinSurseJson(vechi.din_surse if vechi is not None else _GOL_SURSE)
	canale = tuple(_caleCanale(s) for s in din_surse[3])
	semnatura = (SURSE_IPTV, DOSAR_BUCHETE, tuple(nume), canale, tuple(stari + _stari(canale)))
	inainte = {}
	if vechi is not None:
		inainte = dict((os.path.join(DOSAR_BUCHETE, n), v) for n, v in vechi.buchete.items())
	buchete = _dinFisiere(tuple(os.path.join(DOSAR_BUCHETE, n) for n in nume), inainte, _dinBuchet)
	buchete = dict((os.path.basename(c), v) for c, v in buchete.items())
	fisiere_canale = _dinFisiere(canale, vechi.canale if vechi is not None else {}, _dinCanale)
	return _ListaSurse(semnatura, nume, buchete, din_surse, fisiere_canale)


def _listaSurse(fortat=False):
	"""Current snapshot; signature is checked after VERIFICARE_SURSE_S seconds (and when the clock seems set back).
	With forced (verificaSurseAcum), now, even if another thread just checked (perhaps before a write)."""
	global _lista_surse, _surse_verificat_la
	if hasattr(_surse_captura_gui, "snapshot"):
		return _surse_captura_gui.snapshot
	acum = _ceasSurse()
	lista, la = _lista_surse, _surse_verificat_la
	if not fortat and lista is not None and la is not None and 0 <= acum - la < VERIFICARE_SURSE_S:
		return lista
	with _lacat_surse:
		lista, la = _lista_surse, _surse_verificat_la
		if not fortat and lista is not None and la is not None and 0 <= acum - la < VERIFICARE_SURSE_S:
			return lista
		try:
			if lista is None or lista.semnatura is None or _semnaturaSurse(lista.nume, lista.semnatura[3]) != lista.semnatura:
				nou = _refaSurse(lista)
				if lista is None or (nou.gazde, nou.perechi, nou.cai) != (lista.gazde, lista.perechi, lista.cai):
					nou.generatie = next(_generatii)
				else:
					nou.generatie = lista.generatie
				lista = _lista_surse = nou
		except Exception:
			# mask never stops because of the list: what was known remains.
			lista = lista if lista is not None else _ListaSurse()
		_surse_verificat_la = acum
	return lista


def generatieSurse():
	"""MSK0212B: generation of the IPTV source list (for cache keys per row: capture, interface log); increases
	only when hosts, pairs, or paths change, not at every saved bouquet."""
	return _listaSurse().generatie


def verificaSurseAcum():
	"""MSK0212B: source signature checked now, without clock-based throttling (start of an assistant operation, a
	large text): what goes to the team sees the source added a moment ago."""
	return _listaSurse(fortat=True)


@lru_cache(maxsize=64)
def _expresiiGazde(gazde, cai):
	"""(account format, HLS token format) for current hosts (IPv6 in parentheses) and paths in front of the account."""
	alternative = "|".join(r"\[" + re.escape(g) + r"\]" if ":" in g else re.escape(g) for g in gazde)
	cap = r"(?<![\w.-])(?:" + alternative + r")(?:(?::|%3a)\d{1,5})?/"
	if cai:
		cap += r"(?:(?:" + "|".join(re.escape(c) for c in cai) + r")/)?"
	cont = re.compile(r"(?i)(?P<cap>" + cap + r"(?:hlsr?/" + _LISTA_SEGMENT + r"/)?(?:(?:" + "|".join(_CUVINTE_CONT) +
		r")/)?" + _LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(?P<id>/" + _LISTA_ID + r")" + _CAPAT_CONT)
	jeton = re.compile(r"(?i)(?P<cap>" + cap + r")(?P<hls>hlsr?/)(?P<jeton>" + _LISTA_SEGMENT + r")(?=/(?P<rest>[^\s\"'<>]*))")
	return cont, jeton


def _ascundeJetonHls(m):
	"""/hlsr/<token>/: always; /hls/<token>/: when it has a token format and is not the user from /hls/<u>/<p>/<id>."""
	jeton = m.group("jeton")
	if m.group("hls").lower() == "hlsr/" or (len(jeton) >= 16 and _ARE_CIFRA.search(jeton) and _ARE_LITERA.search(jeton)
			and not _DUPA_UTILIZATOR.match(m.group("rest"))):
		return m.group("cap") + m.group("hls") + "***"
	return m.group()


def _perecheCunoscuta(u, parola, perechi):
	if (u, parola) in perechi:
		return True
	if "%" in u or "%" in parola or "+" in u or "+" in parola:
		return (unquote(u), unquote(parola)) in perechi or (unquote_plus(u), unquote_plus(parola)) in perechi
	return False


def _ascundePerechi(text, lista):
	"""Password of each /<u>/<p>/<id> triplet with (u, p) exactly of an account, and the /hlsr/ token in front of it."""
	forme, perechi = lista.forme, lista.perechi
	for expresie in (_CALE_CONT, _CALE_CONT_TAIATA):
		text = _ascundeTriplete(text, (m for m in expresie.finditer(text)
			if m.group(1) in forme and _perecheCunoscuta(m.group(1), m.group(2), perechi)), 2)
	return text


def _ascundeTriplete(text, potriviri, grupa):
	"""Password group of each match becomes ***, and the /hlsr/<token>/ token right in front of the triplet."""
	parti, poz = [], 0
	for m in potriviri:
		if m.start(grupa) < poz:
			continue
		inceput = max(poz, m.start() - 512)
		j = _HLSR_INAINTE.search(text[inceput:m.start() + 1])
		if j is not None:
			parti.append(text[poz:inceput + j.start(1)])
			parti.append("***")
			poz = inceput + j.end(1)
		parti.append(text[poz:m.start(grupa)])
		parti.append("***")
		poz = m.end(grupa)
	if not parti:
		return text
	parti.append(text[poz:])
	return "".join(parti)


def _parolaSurse(text):
	"""MSK0212A and MSK0212B: password (and HLS token) from IPTV source account paths (see above). Order: passwords with
	/ or space exactly (formats would break them), exact pairs, then source hosts."""
	if "/" not in text:
		return text
	lista = _listaSurse()
	for parola, expresie in lista.literale:
		if parola in text:
			text = _ascundeTriplete(text, expresie.finditer(text), 1)
	if lista.perechi and any(u in text for u in lista.utilizatori):
		text = _ascundePerechi(text, lista)
	if lista.gazde:
		mici = text.lower()
		prezente = tuple(g for g in lista.gazde if g in mici)
		if prezente:
			text = _laGazde(text, mici, prezente, lista.cai)
	if "/hls" in text or "/HLS" in text:
		text = _HLS_XTREAM.sub(r"\1***\2***", text)
		text = _HLSR_XTREAM.sub(r"\1***\2***\3", text)
		text = _HLS_JETON_SEGMENT.sub(r"\1***\2", text)
	return text


def _laGazde(text, mici, prezente, cai):
	"""Host formats tried only where a source host appears (str.find on lowercase text), on the address piece
	starting there: a (?i) expression with hosts at the beginning, walked over 2 MB, costs several times more. When
	lowercase changes text length (some Unicode letters), positions do not match: expressions on the whole text."""
	cont, jeton = _expresiiGazde(prezente, cai)
	if len(mici) != len(text):
		if "/hls" in mici:
			text = jeton.sub(_ascundeJetonHls, text)
		return cont.sub(r"\g<cap>***\g<id>", text)
	pozitii = set()
	for g in prezente:
		cauta = "[" + g + "]" if ":" in g else g
		i = mici.find(cauta)
		while i >= 0:
			pozitii.add(i)
			i = mici.find(cauta, i + 1)
	parti, poz, cercetat = [], 0, 0
	for i in sorted(pozitii):
		# ca (?<![\w.-]) from expression: a host that just ends the same is not the source's. Hosts from an already
		# searched piece had expressions tried on their piece (same positions, same context in front).
		if i < cercetat or (i and (text[i - 1].isalnum() or text[i - 1] in "_.-")):
			continue
		j = cercetat = _CAPAT_BUCATA.match(text, i).end()
		bucata = nou = text[i:j]
		if "/hls" in nou.lower():
			nou = jeton.sub(_ascundeJetonHls, nou)
		nou = cont.sub(r"\g<cap>***\g<id>", nou)
		if nou != bucata:
			parti.append(text[poz:i])
			parti.append(nou)
			poz = j
	if not parti:
		return text
	parti.append(text[poz:])
	return "".join(parti)


def _parolaLimbi(text):
	"""Translated label of a password (screens in other languages: Passwort, Mot de passe, Haslo ...)."""
	randuri = []
	for rand in text.split("\n"):
		m = _ATRIBUIRE.match(rand)
		# a path (mainmenu/password_setup.png, in a file list) is not a password label. In
		# JSON the private key was masked separately; other fields remain.
		if m and not rand.lstrip().startswith(("{", "[")) and not _tipSetareBooleana(m.group(1).strip()) and "/" not in m.group(1) and _PAROLA_LIMBI.search("".join(c for c in unicodedata.normalize("NFKD", m.group(1))
				if not unicodedata.combining(c))):
			rand = m.group(1) + m.group(2) + "***" + ("\r" if rand.endswith("\r") else "")
		randuri.append(rand)
	text = "\n".join(randuri)
	return text


RANDURI_LISTA = 40          # how many rows from a list (around the chosen one)
TEXT_ECRAN_MAX = 4 * 1024 * 1024

_REFERINTA = re.compile(r"^\d+:\d+:[0-9A-Fa-f]+:")
# internal names from menu rows (entryID, weight): lowercase, digits, _ . -, no spaces
_ID_INTERN = re.compile(r"^[a-z0-9_.-]+$")
# a version or an address written with dots (0.7.6, 0.8.0a5, 1.2-r3, 192.168.1.20) looks like an internal name, but is the
# row value (Software update in Polish: "Zainstalowana wersja | 0.7.6"; AS51, assistant 522833): remains in response
_VALOARE_CU_PUNCTE = re.compile(r"^\d+(?:\.\d+)+(?:[a-z][a-z0-9.+~-]*|-r\d+)?$")
# attributes with the name of a row made from an object
_ATRIBUTE_TEXT = ("titlu", "nume", "text", "name", "title", "eticheta")


def _jurnal(text):
	print("[HdsAsistentaControl] %s" % text)


def N_(text):
	"""Marker for catalog; translation is done when the message is displayed."""
	return text


TEXT_OPRESTE_INTERFATA = N_("Oprește asistența de la distanță înainte să deschizi interfața web a modulului. "
	"O poți porni din nou după ce închizi pagina.")


def asistentaActiva():
	"""How much something can go to the team. After Stop (SE_OPRESTE) nothing leaves: a response made after stop is discarded
	(HdsAsistenta.Sesiune._trimite_raspuns and _ceruta_raspuns), so the user can write the password immediately, without waiting
	for the server request that is still finishing."""
	from Components import HdsAsistenta
	sesiune = HdsAsistenta.sesiune()
	return sesiune is not None and sesiune.activa()


def _sesiuneInterfata():
	"""Session enigma2 for fields that do not know their screen (Input without hdsSession, ConfigPassword outside
	a list): the message must appear, not just the key be stopped."""
	try:
		from Screens.HdsAsistentaSemn import _session
		return _session()
	except Exception:
		return None


def cereOprirePentruSecret(session=None):
	"""Assistant does not stop user work and does not hide fields."""
	return False


_CONT = re.compile(r"(?i)(?:^|[._\s-])(?:user(?:name)?|usr|uname|login|utilizator)(?:[0-9]*$|[._\s-])|nume\s+de\s+utilizator")
# Screen labels are translated: password and username in image languages (after removing diacritics), and
# keys glued without separator (httpuser, httppwd from [webif] section of access modules).
_PAROLA_LIMBI = re.compile(r"(?i)passw|pwd(?:\b|[._0-9])|kennwort|mot de passe|contrase|wachtw|has[lł]o|heslo|"
	r"jelszo|lozink|geslo|salasan|adgangskode|losenord|passord|parool|slaptazod|sifre|senha|lykilor|"
	r"парол|κωδικ|كلمة (?:المرور|السر)")
_CONT_LIMBI = re.compile(r"(?i)user(?:name)?[0-9]*\s*$|benutzer|utilisateur|usuari|utente|gebruiker|uzytkownik|"
	r"uzivatel|felhasznalo|korisni[kc]|uporabni|kayttaja|bruger|anvandar|bruker|kasutaja|naudotoj|lietotaj|"
	r"kullan[ıi]c[ıi]|notand|utilizador|пользовател|"
	r"користувач|корисни|"
	r"χρηστη|مستخدم")


@lru_cache(maxsize=4096)
def _etichetaPrivata(eticheta, cont):
	"""Password (and, with cont=True, username) after a label in any image language."""
	text = "".join(c for c in unicodedata.normalize("NFKD", eticheta) if not unicodedata.combining(c))
	if _PAROLA_LIMBI.search(text):
		return True
	return bool(cont and (_CONT.search(text) or _CONT_LIMBI.search(text)))


def campSecret(element=None, eticheta="", cont=False):
	"""Assistant does not stop user work and does not hide fields."""
	return False


def _componentaSecreta(comp, nume):
	"""A screen component (Label, StaticText) with private value, after its marker, class, or name. Colored keys
	(key_red, key_green ...) only say what the key does: their names do not make them secret."""
	if str(nume).startswith("key_"):
		return campSecret(comp)
	return campSecret(comp, nume, cont=True)


# Password label, in image languages (after removing diacritics). campSecret from above remains False: on TV and
# web nothing is hidden; what follows is only for what goes to the team (screen text and capture).
_PAROLA_ETICHETA = re.compile(r"(?i)parol|passw|passphrase|(?:^|[._\s])(?:pass|pwd|psk)(?:\b|[._])")


@lru_cache(maxsize=4096)
def _etichetaParola(eticheta):
	text = "".join(c for c in unicodedata.normalize("NFKD", eticheta) if not unicodedata.combining(c))
	return bool(_PAROLA_ETICHETA.search(text) or _PAROLA_LIMBI.search(text))


def campParola(element=None, eticheta=""):
	"""A setting or a field with password: marked (hdsSecret), of type ConfigPassword or text written under a password label (a Yes/No
	choice with "password" in the name is not a password)."""
	if getattr(element, "hdsSecret", False) or (element is not None and _elementParola(element)):
		return True
	clase = _clase(element) if element is not None else ()
	return any(n in ("ConfigText", "ConfigSearchText", "Input", "CampText") for n in clase) and _etichetaParola(str(eticheta))


def componentaParola(ecran, comp, nume):
	"""A screen component where a written password is seen: keyboard text field on screen or of a
	writing window, after field marker, screen context, or password label."""
	if str(nume).startswith("key_"):
		return False
	if getattr(ecran, "hdsSecret", False) or getattr(ecran, "hdsCampSecret", False):
		# Context follows only window entry, not title, legend, or neighboring public fields.
		# Keyboard can use Label as fallback for CampText; InputBox has only the explanation in "text".
		if nume in ("text", "input") and (any(n in ("Input", "ConfigText", "ConfigSearchText", "CampText")
				for n in _clase(comp)) or (nume == "text" and "VirtualKeyBoard" in _clase(ecran))):
			return True
	return campParola(comp, nume) or campParola(comp, _titlu(ecran))


# RPA0612A (AS567, H9 COMBO, 06.12.2026; PASSWORD EXCEPTION, Eduard 24.11.2026): screens underneath after
# which the keyboard above is for a wireless network password (Wi-Fi screens of the image and foreign plugins)
_ECRAN_WIFI = re.compile(r"(?i)wlan|wi-?fi|wireless|wpa|hotspot|netzwerk.*funk")


def tastaturaParola(ecran, ecrane=None):
	"""True when `ecran` is the virtual keyboard (VirtualKeyBoard or a theme of it) opened for a password: marked by who opened
	it (hdsSecret / hdsCampSecret: WlanScanScreen.askPassword), with "password" in the legend (header, prompt, title, in
	any image language: "Haslo dla ...", "Password for ...") or opened directly over a Wi-Fi screen (`ecrane` = stack,
	keyboard up). Then its text field leaves *** towards support (screen, capture); on the TV it remains as the human
	writes it, and when it comes completed with the saved key."""
	if ecran is None or "VirtualKeyBoard" not in _clase(ecran):
		return False
	if getattr(ecran, "hdsSecret", False) or getattr(ecran, "hdsCampSecret", False):
		return True
	legende = [_titlu(ecran)]
	for nume in ("header", "prompt", "Title"):
		try:
			legende.append(_text(ecran[nume]) or "")
		except Exception:
			pass
	if any(t and _etichetaParola(str(t)) for t in legende):
		return True
	if ecrane:
		jos = [e for e in ecrane if e is not ecran]
		if jos and _ECRAN_WIFI.search(type(jos[-1]).__name__ + " " + _modul(jos[-1])):
			return True
	return False


def ecranCuCampSecret(ecran):
	"""Assistant does not stop user work and does not hide fields."""
	return False


def interfataLocalaBlocata(adresa, interfete=None, rezolva=None, verifica_chiar_oprita=False):
	"""Assistant does not stop user work and does not hide fields."""
	return False


# ---------------------------------------------------------------- keys

def normalizeazaTasta(nume):
	"""(name, length) for a name in request, or (None, False) when not in whitelist. WAIT remains WAIT."""
	n = (nume or "").strip().lower()
	lung = False
	if n.endswith(SUFIX_LUNG):
		n = n[:-len(SUFIX_LUNG)]
		lung = True
	if n == ASTEAPTA and not lung:
		return ASTEAPTA, False
	if n in (ASCUNDE, "ascunde") and not lung:
		return ASCUNDE, False
	n = ALIASURI.get(n, n)
	if lung and n in TASTE_FARA_LUNG:
		return None, False
	if n in TASTE:
		return n, lung
	return None, False


def imparteTaste(text):
	"""(list [(name, length)], errors): keys of a request ("menu down down ok"); errors = unknown names."""
	lista, greseli = [], []
	for bucata in (text or "").split():
		nume, lung = normalizeazaTasta(bucata)
		if nume is None:
			greseli.append(bucata)
		else:
			lista.append((nume, lung))
	return lista, greseli


# how many team keys (op key, op text) are delivered now: team message window (Screens/HdsAnuntRetea), which hides
# at the first user key, does not hide at them (tastaDeLaEchipa)
_tasteEchipa = [0]


def tastaDeLaEchipa():
	"""True while a key sent by the team is delivered (apasaTasta): inject passes through eActionMap immediately, on the same thread."""
	return _tasteEchipa[0] > 0


def apasaTasta(cod, lung=False, apasa=None):
	"""Mark the key as remote for the duration of synchronous delivery, including custom dispatchers."""
	if apasa is None:
		apasa = _apasa
	_tasteEchipa[0] += 1
	try:
		apasa(cod, lung)
	finally:
		_tasteEchipa[0] -= 1


def _apasa(cod, lung):
	"""Wake active standby directly. Other short presses use the native mapper.
	Long presses need explicit phase 3 because a burst of repeats can miss it (AS153)."""
	if not lung:
		if cod == TASTE["power"]:
			# StandbyActions wakes on make. Injection cannot confirm delivery,
			# and a release must not reach the dialog restored by Power().
			standby = getattr(sys.modules.get("Screens.Standby"), "inStandby", None)
			if standby is not None and standby.execing and standby.session.current_dialog is standby:
				standby.Power()
				return
		try:
			from enigma import eRCMapper
			m = eRCMapper.getInstance()
		except Exception:
			m = None
		if m is not None:
			m.inject(cod, 0)
			m.inject(cod, 1)
			return
	from enigma import eActionMap
	harta = eActionMap.getInstance()
	dispozitiv = "dreambox advanced remote control (native)"
	try:
		harta.keyPressed(dispozitiv, cod, 0)
		if lung:
			harta.keyPressed(dispozitiv, cod, 3)
	finally:
		harta.keyPressed(dispozitiv, cod, 1)


# ---------------------------------------------------------------- screen stack

class _StivaEcrane(list):
	"""Key target remains the last modal window; global dialogs are only metadata for text."""
	dialoguriGlobale = ()


def _dialogGlobalAratat(dialog):
	# Screen starts with shown=True, but already_shown=False. doClose clears attributes.
	return (dialog is not None and getattr(dialog, "instance", None) is not None
		and bool(getattr(dialog, "shown", False)) and bool(getattr(dialog, "already_shown", False))
		and not getattr(dialog, "closing", False))


def _dialoguriVolum(session):
	"""Only global session instances, without importing control or permanent listeners."""
	modul = sys.modules.get("Components.VolumeControl")
	control = getattr(getattr(modul, "VolumeControl", None), "instance", None)
	if control is None or getattr(control, "session", None) is not session:
		return ()
	return tuple((fel, dialog) for fel, nume in (("volum", "volumeDialog"), ("mut", "muteDialog"))
		for dialog in (getattr(control, nume, None),) if _dialogGlobalAratat(dialog))


def stiva(session):
	"""Modal stack from bottom to top, with visible global dialogs kept separately for textual snapshot."""
	ecrane = _StivaEcrane()
	ecrane.sesiune = session
	for el in list(getattr(session, "dialog_stack", None) or []):
		d = el[0] if isinstance(el, tuple) else el
		if d is not None:
			ecrane.append(d)
	sus = getattr(session, "current_dialog", None)
	if sus is not None and (not ecrane or ecrane[-1] is not sus):
		ecrane.append(sus)
	ecrane.dialoguriGlobale = _dialoguriVolum(session)
	return ecrane


def _clase(ecran):
	if isinstance(ecran, (_CopieEcran, _CopieComponenta)):
		return ecran.clase
	try:
		return [c.__name__ for c in type(ecran).__mro__]
	except Exception:
		return [type(ecran).__name__]


def _modul(ecran):
	if isinstance(ecran, _CopieEcran):
		return ecran.modul
	return getattr(type(ecran), "__module__", "") or ""


def _elementParola(element):
	return any(n in CAMPURI_PAROLA for n in _clase(element))


# MSK0112A (01.12.2026): setting list rows, in screen text and in capture for team (PRL1 mask).
# - Password (ConfigPassword, ConfigPIN, hdsSecret marker or text written under a password label, campParola): ***
#   as before. A password can have any form ("1234", "183E"), so here there are no "public" forms for it.
# - A Yes/No row (ConfigBoolean and descendants) and a text with CAID list form (183E; 0963,1800&FF00) no longer pass
#   through rules after label of the whole text ("Key = Yes", "Token = 183E", "Passwort verwenden = Ja" came out ***):
#   a label with "key", "token" or "password" does not make a choice or a system list secret. Their value still
#   passes, alone, through mascheazaSecrete (its form: address with account, reader row).
# - Value form strengthens the mask: a hex key (at least 16 hex digits, with at most one space between bytes: BISS,
#   AES, PSK) becomes *** under any label, and in capture. Only in a setting row value, not in the whole text:
#   a MAC address (with colons) and an identifier with dashes do not have this form.
_CHEIE_HEX = re.compile(r"[ \t]*(?:[0-9A-Fa-f]{2}[ \t]?){8,}")
_CAID = r"[0-9A-Fa-f]{4}(?:&[0-9A-Fa-f]{4})?(?::[0-9A-Fa-f]{1,6})?"
_LISTA_CAID = re.compile(r"[ \t]*" + _CAID + r"(?:[ \t]*,[ \t]*" + _CAID + r")*[ \t]*")
_CLASE_DA_NU = ("ConfigBoolean", "ConfigYesNo", "ConfigOnOff", "ConfigEnableDisable")


def valoareCheieHex(valoare):
	"""Value has the form of a hex key (16-digit BISS, 32 or 64 long key)."""
	return isinstance(valoare, str) and bool(_CHEIE_HEX.fullmatch(valoare))


def _randFaraEticheta(element, valoare):
	"""Setting row that is not a password (campParola already said no) and whose value is not judged by label:
	a Yes/No choice or a CAID list."""
	if any(n in _CLASE_DA_NU for n in _clase(element)):
		return True
	return isinstance(valoare, str) and bool(_LISTA_CAID.fullmatch(valoare))


class _RandHotarat(str):
	"""Setting row already masked, which textEcran no longer passes through rules after label."""


def _intrariConfig(ecran):
	"""Screen setting list entries (ConfigList: tuples (label, element[, help]))."""
	gasite = []
	try:
		componente = list(ecran.values())
	except Exception:
		return gasite
	for comp in componente:
		lista = getattr(comp, "list", None)
		if not isinstance(lista, (list, tuple)):
			continue
		for e in lista:
			if isinstance(e, (list, tuple)) and len(e) >= 2 and _esteElement(e[1]):
				gasite.append(e)
	return gasite


def _esteElement(x):
	return hasattr(x, "getText") and hasattr(x, "value") and not isinstance(x, (str, bytes))


# ---------------------------------------------------------------- screen text

def _titlu(ecran):
	try:
		t = ecran.getTitle()
		if t:
			return str(t)
	except Exception:
		pass
	try:
		t = ecran["Title"].text
		if t:
			return str(t)
	except Exception:
		pass
	return ""


def _text(comp):
	"""Text of a component with text (StaticText, Label, ScrollLabel, Button, Input), or None."""
	for nume in ("getText",):
		f = getattr(comp, nume, None)
		if callable(f):
			try:
				t = f()
			except Exception:
				return None
			return t if isinstance(t, str) else None
	t = getattr(comp, "text", None)
	return t if isinstance(t, str) else None


def _textRand(e, adancime=0):
	"""Text of a row from any list: strings in it (without channel references, paths), at most three."""
	if isinstance(e, str):
		return e
	parti = []

	def culege(x, ad):
		if len(parti) >= 3 or ad > 3:
			return
		if isinstance(x, str):
			s = x.strip()
			# after first text, without internal names (hds_scanare, 15): they tell nothing to the team member
			if parti and _ID_INTERN.match(s) and not _VALOARE_CU_PUNCTE.match(s):
				return
			if s and not s.startswith("/") and not _REFERINTA.match(s) and len(s) <= 200 and s not in parti:
				parti.append(s)
		elif isinstance(x, (list, tuple)):
			for y in x:
				culege(y, ad + 1)
		elif isinstance(x, dict):
			# AS544 (06.12.2026): "unavailable" row from Extensions > Installed is ('unavailable', {name, path, type, message,
			# reason}, package), and dict was skipped: team saw "unavailable" without plugin and without reason. Now name and
			# reason (short one for human, then technical text, e.g. ImportError), without path
			def sir(*chei):
				for k in chei:
					v = x.get(k)
					if isinstance(v, str) and v.strip():
						return " ".join(v.split())
				return ""
			nume = sir("nume", "name", "titlu", "title")
			motiv, tehnic = sir("motiv", "reason"), sir("mesaj", "message")
			if tehnic and tehnic != motiv:
				motiv = "%s: %s" % (motiv, tehnic) if motiv else tehnic
			for s in (nume, motiv):
				if s and len(parti) < 3 and s[:200] not in parti:
					parti.append(s[:200])
		elif x is not None and not isinstance(x, (int, float, bool, bytes)):
			# a row made from an object (setting search, our lists): its name
			for nume in _ATRIBUTE_TEXT:
				v = getattr(x, nume, None)
				if isinstance(v, str) and v.strip():
					# Attribute is a label, even if it has only lowercase letters.
					text = v.strip()
					if len(text) <= 200 and text not in parti:
						parti.append(text)
					break
			if hasattr(x, "versiune_instalata") and len(parti) < 3:
				nume = getattr(x, "nume", "")
				if isinstance(nume, str) and nume and nume not in parti:
					parti.append(nume[:200])
	culege(e, adancime)
	return " | ".join(parti)


def _valoare(element):
	if _elementParola(element):
		return str(getattr(element, "value", ""))
	try:
		v = element.getText()
	except Exception:
		try:
			v = str(element.value)
		except Exception:
			v = "?"
	return v if isinstance(v, str) else str(v)


def _indexAles(comp):
	for nume in ("getCurrentIndex", "getSelectedIndex", "getIndex"):
		f = getattr(comp, nume, None)
		if callable(f):
			try:
				i = f()
				if isinstance(i, int):
					return i
			except Exception:
				pass
	i = getattr(comp, "index", None)
	return i if isinstance(i, int) else None


def _randuriLista(nume, comp):
	lista = getattr(comp, "list", None)
	if isinstance(lista, _CopieLista) and not len(lista):
		return ['Lista "%s": goală' % nume]
	if not isinstance(lista, (list, tuple)) or not lista:
		return None
	ales = _indexAles(comp)
	n = len(lista)
	inceput = 0
	if ales is not None and ales >= RANDURI_LISTA // 3:
		inceput = max(0, min(ales - RANDURI_LISTA // 3, n - RANDURI_LISTA))
	sfarsit = min(n, inceput + RANDURI_LISTA)
	randuri = ['Lista "%s" (rândul %s din %d):' % (nume, (ales + 1) if ales is not None else "?", n)]
	for i in range(inceput, sfarsit):
		e = lista[i]
		semn = ">" if i == ales else " "
		if isinstance(e, (list, tuple)) and len(e) >= 2 and _esteElement(e[1]):
			parola = campParola(e[1], e[0])
			valoare = "***" if parola else _valoare(e[1])
			if valoareCheieHex(valoare):
				valoare = "***"
			if not parola and valoare != "***" and _randFaraEticheta(e[1], valoare):
				eticheta = mascheazaSecrete(str(e[0]))
				valoare = mascheazaSecrete(valoare)
				rand = _RandHotarat("%s [%d] %s = %s" % (semn, i + 1, eticheta, valoare))
				# The broker and client see plain text. A translated label ending in
				# "parole" would turn the switch state into a password assignment.
				if "ConfigOnOff" in _clase(e[1]) and _textCuSecret(rand):
					rand = _RandHotarat("%s [%d] [%s] %s" % (semn, i + 1, valoare, eticheta))
			else:
				rand = "%s [%d] %s = %s" % (semn, i + 1, e[0], valoare)
			randuri.append(rand)
			if i == ales and len(e) > 2 and isinstance(e[2], str) and e[2].strip():
				randuri.append("      ajutor: " + e[2].strip())
			continue
		else:
			rand = "%s [%d] %s" % (semn, i + 1, _textRand(e))
		randuri.append(rand)
	if sfarsit < n:
		randuri.append("  ... încă %d rânduri" % (n - sfarsit))
	return randuri


# service reference flags (lib/service/iservice.h)
_FLAG_DOSAR = 7          # isDirectory | mustDescent | canDescent
_FLAG_MARCAJ = 64        # isMarker
_FLAG_ASCUNS = 512       # isInvisible


def _cheieServiciu(ref):
	f = getattr(ref, "toCompareString", None) or getattr(ref, "toString", None)
	try:
		return f() if callable(f) else ""
	except Exception:
		return ""


def _numeServiciu(ref, centru):
	nume = ""
	try:
		nume = ref.getName() or ""
		if not nume:
			info = centru.info(ref)
			nume = (info.getName(ref) if info is not None else "") or ""
	except Exception:
		pass
	# highlight marks in channel name (0x86/0x87, in UTF-8 C2 86 / C2 87)
	for semn in ("\xc2\x86", "\xc2\x87", "\x86", "\x87"):
		nume = nume.replace(semn, "")
	return " ".join(nume.split())


def _randuriServicii(nume, comp):
	"""Use the same service snapshot for direct calls and GUI requests."""
	try:
		lista, ales = _consumaPasi(_copieServiciiPasi(comp))
	except Exception as e:
		_jurnal("lista de canale: %s" % e)
		return None
	if lista is None:
		return None
	return _randuriLista(nume, _CopieComponenta(((), False, None, lista, ales)))


def _randuriDialoguriGlobale(ecrane):
	if isinstance(ecrane, _CopieStiva):
		return ecrane.globale
	randuri = []
	for fel, dialog in getattr(ecrane, "dialoguriGlobale", ()):
		if not _dialogGlobalAratat(dialog):
			continue
		if fel == "mut":
			randuri.append(_("Mut afișat: fără sunet"))
		elif fel == "volum":
			# Volume.setValue updates this bar including without VolumeText and in themes with renderers.
			# Driver can keep another level while bar shows zero on mute; we do not query it here.
			try:
				nivel = dialog.volumeBar.getValue()
				if type(nivel) is not int or not 0 <= nivel <= 100:
					raise ValueError("nivel")
				randuri.append(_("Volum afișat: %d%%") % nivel)
			except (AttributeError, TypeError, ValueError, RuntimeError):
				randuri.append(_("Volum afișat: nivel necunoscut"))
	return randuri


def _numeEcran(ecran):
	return ecran.clase[0] if isinstance(ecran, _CopieEcran) else type(ecran).__name__


def textEcran(ecrane, mod_ascii=False, ssh_deschis=False):
	# Direct calls remain synchronous. PeFir takes continuation, including from eTimer.
	if _cerereGuiActiva():
		return _TextCulegere(lambda: _copieEcranePasi(ecrane),
			lambda copie: _textEcranCules(copie, mod_ascii, ssh_deschis),
			getattr(ecrane, "sesiune", None))
	return _textEcranCules(ecrane, mod_ascii, ssh_deschis)


def _textEcranCules(ecrane, mod_ascii=False, ssh_deschis=False):
	"""Top screen text, for the team: stack (classes and titles), lists with chosen row, "label =
	value" settings, texts and colored keys, just as seen on the TV. `ssh_deschis` remains in the
	signature for previous calls (it no longer changes anything)."""
	if not ecrane:
		return mascheazaSecrete("\n".join(["(niciun ecran deschis)"] + _randuriDialoguriGlobale(ecrane)))
	cap = []
	for e in ecrane:
		t = _titlu(e)
		cap.append('%s "%s"' % (_numeEcran(e), t) if t else _numeEcran(e))
	sus = ecrane[-1]
	parti = ["Ecrane: " + " > ".join(cap),
		"Sus: %s (%s)" % (_numeEcran(sus), _modul(sus)),
		"Tastatura: " + ("câmp de text deschis (scrii cu op text)" if mod_ascii else "telecomanda")]
	parti.extend(_randuriDialoguriGlobale(ecrane))
	if "MessageBox" in _clase(sus):
		parti.append("Warning: keys go to the message above the application; OK or EXIT closes this message first.")
	parti.extend(_randuriDedesubt(ecrane))
	texte, taste, liste = [], [], []
	# determined rows (_RandHotarat) stay in text as placeholders until after whole text masking
	hotarate = {}
	try:
		componente = list(sus.items())
	except Exception:
		componente = []
	parola_tastatura = tastaturaParola(sus, ecrane)
	for nume, comp in componente:
		if nume == "Title":
			continue
		r = _randuriLista(nume, comp)
		if r is None:
			r = _randuriServicii(nume, comp)
		if r is not None:
			for rand in r:
				if isinstance(rand, _RandHotarat):
					semn = _SEMN_RAND % len(hotarate)
					hotarate[semn] = str(rand)
					rand = semn
				liste.append(rand)
			continue
		t = _text(comp)
		if t is None or not t.strip():
			continue
		if componentaParola(sus, comp, nume) or (parola_tastatura and nume in ("text", "input")):
			texte.append("  %s: ***" % nume)
			continue
		t = mascheazaSecrete(t)
		t = " ".join(t.split()) if len(t) < 300 else t.strip()
		if nume.startswith("key_"):
			taste.append("%s=%s" % (nume[4:], t))
		else:
			texte.append("  %s: %s" % (nume, t))
	parti.extend(liste)
	if texte:
		parti.append("Texte:")
		parti.extend(texte)
	if taste:
		parti.append("Taste: " + " | ".join(taste))
	text = "\n".join(parti)
	if len(text) > TEXT_ECRAN_MAX:
		text = text[:TEXT_ECRAN_MAX] + "\n... (taiat)"
	text = mascheazaSecrete(text)
	for semn, rand in hotarate.items():
		text = text.replace(semn, rand, 1)
	# a sign cut at ceiling or covered by a quoted value opened above does not remain in text
	return _SEMN_RAMAS.sub("", text) if hotarate else text


_SEMN_RAND = "\x00HDSRAND%d\x00"
_SEMN_RAMAS = re.compile(r"\x00HDSRAND\d*\x00?")


TEXT_DEDESUBT_MAX = 65536


def _randuriDedesubt(ecrane):
	"""HDSatelit 0.7.6 (ASF, assistant 222923): "Screens:" gives only names of windows underneath. For those remaining under
	InfoBar (opened by a plugin before it, at startup) and for any MessageBox underneath, a row with title, module and
	text, so team finds out what is written in them without pressing keys (at 222923: MessageBox "Error" under InfoBar)."""
	jos = ecrane[:-1]
	clase = [_clase(e) for e in jos]
	sus_infobar = next((i for i, c in enumerate(clase) if "InfoBar" in c), None)
	randuri = []
	for i, e in enumerate(jos):
		if "InfoBar" in clase[i]:
			continue
		if not ((sus_infobar is not None and i < sus_infobar) or "MessageBox" in clase[i]):
			continue
		text = ""
		for nume in ("text", "Text"):
			try:
				comp = e[nume]
			except Exception:
				continue
			text = _text(comp) or ""
			if text.strip():
				if componentaParola(e, comp, nume):
					text = "***"
				break
		t = _titlu(e)
		r = "Dedesubt: %s (%s)" % ('%s "%s"' % (_numeEcran(e), t) if t else _numeEcran(e), _modul(e))
		text = " ".join(mascheazaSecrete(text).split()) if text != "[ascuns]" else text
		if text:
			r += ": " + (text if len(text) <= TEXT_DEDESUBT_MAX else text[:TEXT_DEDESUBT_MAX] + "...")
		randuri.append(r)
	return randuri


def _instanteComponenta(ecran, comp):
	instanta = getattr(comp, "instance", None)
	if instanta is not None:
		return [instanta]
	return [r.instance for r in getattr(ecran, "renderer", ())
		if _dinSursa(r, comp) and getattr(r, "instance", None) is not None]


def _dinSursa(renderer, comp):
	"""True when renderer draws comp, directly or through converters (renderer -> converter -> ... -> source)."""
	s = getattr(renderer, "source", None)
	for _ in range(8):
		if s is None:
			return False
		if s is comp:
			return True
		s = getattr(s, "source", None)
	return False


def _desenata(ecran, comp):
	"""False only when component does not appear on screen at all: no instance (missing from theme) and no screen
	renderer draws it, not even through converters. What is not drawn cannot give anything in capture."""
	if getattr(comp, "instance", None) is not None:
		return True
	return any(_dinSursa(r, comp) for r in getattr(ecran, "renderer", ()))


def _randSecret(rand):
	if isinstance(rand, (tuple, list)) and len(rand) >= 2 and _esteElement(rand[1]):
		text = str(rand[1].getText())
		return campParola(rand[1], rand[0]) or _textCuSecret(text) or valoareCheieHex(text)
	if _textCuSecret(_textRand(rand)):
		return True
	# Multi-content lists can have long addresses that text summary omits.
	if isinstance(rand, (tuple, list)):
		return any(_randSecret(x) for x in rand if isinstance(x, (str, tuple, list)))
	return isinstance(rand, str) and _textCuSecret(rand)


def _dreptunghi(instanta):
	p = instanta.getAbsolutePosition()
	s = instanta.size()
	return p.x(), p.y(), s.width(), s.height()


def dreptunghiuriSecrete(ecrane, motive=None):
	"""Password zones in OSD (only for team capture; on TV they remain in clear). None refuses capture when the position cannot be found for sure; in `motive` (a list, if
	given) then the screen and component enter, so the refusal has a reason in the log and at the team (0.7.5 JRN,
	TODO 12.11 20:36: "capture could not be done now" with EventView open, without any row saying why). A
	component suspected only by text, but not drawn (missing from theme), no longer stops capture: guide (EventView)
	has both epg_description and FullDescription, and many themes draw only one; guide text often hits filter
	("Author:", "Key West:", "Turkey:")."""
	def refuz(motiv):
		if motive is not None:
			motive.append(motiv)
		return None
	rez = []
	for ecran in ecrane:
		if getattr(ecran, "shown", True) is False:
			continue
		try:
			componente = list(ecran.items())
		except Exception:
			continue
		for nume, comp in componente:
			lista = getattr(comp, "list", None)
			secrete = [i for i, rand in enumerate(lista or ()) if _randSecret(rand)] \
				if isinstance(lista, (tuple, list)) else []
			secret = componentaParola(ecran, comp, nume)
			marcat = secret
			text = _text(comp)
			if text and mascheazaSecrete(text) != text:
				secret = True
			if not secret and not secrete:
				continue
			instante = _instanteComponenta(ecran, comp)
			if not instante:
				# suspected only by text (guide) and undrawn: nothing to escape; a marked field (password, hdsSecret) or a
				# list without position continues to refuse (batch a5parole)
				if not marcat and not secrete and not _desenata(ecran, comp):
					continue
				return refuz("%s.%s: pozitia nu se poate afla" % (type(ecran).__name__, nume))
			for instanta in instante:
				try:
					x, y, latime, inaltime = _dreptunghi(instanta)
					if secrete and not secret:
						sus = instanta.getTopIndex()
						rand_inaltime = instanta.getItemHeight()
						if rand_inaltime <= 0:
							return refuz("%s.%s: inaltimea randului necunoscuta" % (type(ecran).__name__, nume))
						for i in secrete:
							pozitie = (i - sus) * rand_inaltime
							if 0 <= pozitie < inaltime:
								# Only row with account data; rest of menu remains visible.
								rez.append((x, y + pozitie, latime, min(rand_inaltime, inaltime - pozitie)))
					else:
						rez.append((x, y, latime, inaltime))
				except Exception as e:
					return refuz("%s.%s: %s" % (type(ecran).__name__, nume, type(e).__name__))
	return rez


def navigatorExternPeEcran():
	try:
		from Plugins.Extensions.HdsNavigator import lansator
	except ImportError:
		return False     # image without navigator: no page to be on screen
	navigator = lansator.activ()
	return navigator is not None and navigator.stare == lansator.ARATAT


# reason of last refusal of curataCapturaEchipa ("" after a good capture): Screens/HdsAsistentaSemn gives it to team
_motiv_captura = [""]


def motivCaptura():
	"""Why curataCapturaEchipa refused last capture ("" when it did not refuse)."""
	return _motiv_captura[0]


def _refuzCaptura(motiv):
	_motiv_captura[0] = motiv
	_jurnal("captura refuzata: %s" % motiv)
	return None


def curataCapturaEchipa(octeti, ecrane, marime):
	"""Cleans only the RAM copy sent to team. Does not modify framebuffer and does not keep capture on disk.
	On refusal (None) reason is in interface log and in motivCaptura()."""
	_motiv_captura[0] = ""
	motive = []
	zone = dreptunghiuriSecrete(ecrane, motive)
	if zone is None:
		return _refuzCaptura("camp cu date private fara pozitie sigura (%s)" % (motive[0] if motive else "?"))
	if not zone:
		return octeti
	try:
		import io
		import math
		from PIL import Image, ImageDraw
		with Image.open(io.BytesIO(octeti)) as sursa:
			imagine = sursa.convert("RGB")
		latime, inaltime = marime
		if latime <= 0 or inaltime <= 0:
			return _refuzCaptura("marimea ecranului necunoscuta")
		sx, sy = imagine.width / float(latime), imagine.height / float(inaltime)
		desen = ImageDraw.Draw(imagine)
		for x, y, w, h in zone:
			if w <= 0 or h <= 0:
				return _refuzCaptura("camp cu date private de marime 0")
			# We also cover two 16-pixel JPEG MCU blocks, so that not even chromatic contours remain.
			x0, y0 = max(0, math.floor(x * sx) - 32), max(0, math.floor(y * sy) - 32)
			x1, y1 = min(imagine.width, math.ceil((x + w) * sx) + 32), min(imagine.height, math.ceil((y + h) * sy) + 32)
			if x1 > x0 and y1 > y0:
				desen.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(20, 28, 40))
		iesire = io.BytesIO()
		imagine.save(iesire, format="PNG")
		return iesire.getvalue()
	except Exception as e:
		return _refuzCaptura("acoperirea campurilor private a cazut: %s" % type(e).__name__)


class CapturaEchipa(bytes):
	"""Sanitized pixels without source metadata. Timing travels outside the image."""


class ObservatorCaptura(object):
	"""Observe GUI Python contracts without changing a single pixel on the receiver.
	The monotonic counter rejects even close/reopen and move/back actions.
	It is not an observer of surfaces drawn by external binary processes.
	"""
	def __init__(self):
		import weakref
		self.ecrane = weakref.WeakValueDictionary()
		self.stiluri = weakref.WeakKeyDictionary()
		self.private = weakref.WeakKeyDictionary()
		self.texte_private = weakref.WeakKeyDictionary()
		self.generatie = 0
		self.instalat = False
		self.eroare = False
		self.activ = False
		self.culegeri = 0
		self.surse = None

	def incepe(self):
		# Called on the worker. The GUI receives only the already captured snapshot.
		self.surse = _listaSurse(fortat=True)
		self.activ = True

	def termina(self):
		self.activ = False
		self.surse = None

	def retine(self, ecran):
		self.ecrane[id(ecran)] = ecran

	def instaleaza(self, enigma, screen):
		if self.instalat:
			return
		# Installation modifies GUI classes. We do not execute imports or native code on the worker.
		if threading.current_thread() is not threading.main_thread():
			raise RuntimeError("observatorul GUI se instaleaza pe firul principal")
		# Sign reimport and another session reuse the same registry and closures.
		# Otherwise, old observers would remain trapped in wrapper layers.
		precedent = vars(enigma).get("_hdsObservatorCaptura")
		if precedent is not None:
			if precedent.screen is not screen:
				raise ValueError("observatorul apartine altor clase GUI")
			self.__dict__ = precedent.__dict__
			if self.instalat:
				return
		else:
			self.screen = screen
			setattr(enigma, "_hdsObservatorCaptura", self)
		observator = precedent if precedent is not None else self
		def inveleste(functie, nume):
			retine_stil = nume in ("setFont", "setSecondFont", "setTextOffset", "setItemCornerRadius", "setSeperation",
				"setContent", "setItemWidth", "setOrientation", "setGridSize", "setItemSpacing", "setZPosition")
			if retine_stil:
				def stil(obj, *args, **kwargs):
					if observator.activ or getattr(observator, "culegeri", 0):
						observator.generatie += 1
					rezultat = functie(obj, *args, **kwargs)
					try:
						date = observator.stiluri.get(obj)
						if date is None:
							date = {}
							observator.stiluri[obj] = date
						date[nume] = args
					except (TypeError, AttributeError):
						observator.eroare = True
					return rezultat
				stil._hdsObservatorCaptura = observator
				return stil
			def apel(obj, *args, **kwargs):
				if observator.culegeri:
					observator.generatie += 1
					return functie(obj, *args, **kwargs)
				if not observator.activ:
					# Geometry is photographed when capture begins. Styles have a
					# separate wrapper and remain observed from the first theme application.
					return functie(obj, *args, **kwargs)
				try:
					schimbare = True
					if nume in ("show", "hide"):
						vizibil = bool(obj.isVisible()) if hasattr(obj, "isVisible") else bool(getattr(obj, "shown", False))
						schimbare = vizibil != (nume == "show")
					elif nume == "setText" and args and observator.activ:
						# The clock and public band do not move private fields. Transitioning
						# public text to private content (including back) changes the generation.
						precedent = getattr(_surse_captura_gui, "snapshot", None)
						_surse_captura_gui.snapshot = observator.surse
						try:
							text_nou = str(args[0])
							privat = len(text_nou) > 4096 or _textCuSecret(text_nou)
						finally:
							if precedent is None:
								del _surse_captura_gui.snapshot
							else:
								_surse_captura_gui.snapshot = precedent
						schimbare = bool(observator.private.get(obj) or observator.texte_private.get(obj) or privat)
						observator.texte_private[obj] = privat
					elif nume == "setText":
						schimbare = False
					if schimbare:
						observator.generatie += 1
				except Exception:
					# A proxy without observer support refuses assistance, not the TV operation.
					observator.eroare = True
				return functie(obj, *args, **kwargs)
			apel._hdsObservatorCaptura = observator
			return apel
		# Only already loaded classes and methods. A dynamic search can trigger
		# imports and foreign GUI; class aliases do not receive a second layer.
		vazute = set()
		for nume in ("eWidget", "eWindow", "eLabel", "ePixmap", "eListbox", "eListboxPythonStringContent",
				"eListboxPythonConfigContent", "eListboxPythonMultiContent", "eCanvas"):
			clasa = vars(enigma).get(nume)
			if clasa is None or id(clasa) in vazute:
				continue
			vazute.add(id(clasa))
			for metoda, functie in vars(clasa).items():
				if callable(functie) and (metoda.startswith(("set", "move", "entry", "invalidate")) or
						metoda in ("show", "hide", "resize", "clear", "writeText")):
					if getattr(functie, "_hdsObservatorCaptura", None) is not observator:
						setattr(clasa, metoda, inveleste(functie, metoda))
		initial = screen.__init__
		def creeaza(obj, *args, **kwargs):
			initial(obj, *args, **kwargs)
			try:
				observator.retine(obj)
			except TypeError:
				observator.eroare = True
			if observator.activ or getattr(observator, "culegeri", 0):
				observator.generatie += 1
		creeaza._hdsObservatorCaptura = observator
		if getattr(initial, "_hdsObservatorCaptura", None) is not observator:
			screen.__init__ = creeaza
		for nume in ("show", "hide", "doClose"):
			functie = getattr(screen, nume, None)
			if callable(functie) and getattr(functie, "_hdsObservatorCaptura", None) is not observator:
				setattr(screen, nume, inveleste(functie, nume))
		self.instalat = True

	def vizibile(self, session):
		return _consumaPasi(self.vizibilePasi(session))

	def vizibilePasi(self, session):
		# Include ferestrele nemodale instantiate prin Screen, care nu sunt in dialog_stack.
		for ecran in stiva(session):
			yield None
			self.retine(ecran)
		# Windows created before installation, kept by session/screen/controller.
		vazute = set()
		def culege(obj, nivel):
			yield None
			if nivel > 4 or id(obj) in vazute:
				return
			# At the depth limit, ConfigList rows cannot contain a visitable window:
			# their children would already be at level 5. Do not occupy the registry.
			if nivel == 4 and isinstance(obj, (tuple, list)) and len(obj) >= 2 and _esteElement(obj[1]):
				return
			vazute.add(id(obj))
			if len(vazute) > 2048:
				raise ValueError("registru de ecrane prea mare")
			if isinstance(obj, self.screen):
				self.retine(obj)
			if isinstance(obj, dict):
				from itertools import chain
				copii = chain(obj.values(), getattr(obj, "__dict__", {}).values())
			elif isinstance(obj, (tuple, list)):
				copii = obj
			else:
				copii = getattr(obj, "__dict__", {}).values()
			for copil in copii:
				yield None
				if not isinstance(copil, (str, bytes, int, float, bool, type, types.ModuleType)):
					yield from culege(copil, nivel + 1)
		yield from culege(session, 0)
		return [e for e in self.ecrane.values() if getattr(e, "shown", False) and
			getattr(e, "instance", None) is not None and e.instance.isVisible() and not getattr(e, "closing", False)]


def _consumaPasi(pasi):
	while True:
		try:
			next(pasi)
		except StopIteration as gata:
			return gata.value


def _elementePrivateCaptura():
	return _consumaPasi(_elementePrivateCapturaPasi())


def _elementePrivateCapturaPasi(metadate=None):
	"""Identities are local to the photograph; aliases keep all private paths."""
	modul = sys.modules.get("Components.config")
	rad = vars(modul).get("config") if modul else None
	private, vazute, elemente = set(), set(), {}
	def culege(obj, cale):
		yield None
		identitate = id(obj)
		if _esteElement(obj):
			date = elemente.get(identitate)
			if date is None:
				date = (campParola(obj), any(c in _CLASE_DA_NU for c in _clase(obj)))
				elemente[identitate] = date
			if metadate is not None:
				metadate.append((cale, date))
			if date[0] or (not date[1] and
					(_numeSetarePrivata(cale) or _apiCompactaPrivata(cale, getattr(obj, "value", "")))):
				private.add(identitate)
			return
		if identitate in vazute:
			return
		vazute.add(identitate)
		if len(vazute) > 20000:
			raise ValueError("arbore config prea mare")
		if isinstance(obj, dict):
			intrari = obj.items()
		elif isinstance(obj, (tuple, list)):
			intrari = enumerate(obj)
		else:
			continut = getattr(obj, "__dict__", {}).get("content")
			intrari = getattr(continut, "items", {}).items()
		for nume, copil in intrari:
			yield from culege(copil, cale + "." + str(nume))
	if rad is not None:
		yield from culege(rad, "config")
	return private


def _privatCaptura(element, nume, private):
	if campParola(element, nume) or id(element) in private:
		return True
	if any(c in _CLASE_DA_NU for c in _clase(element)):
		return False
	return (_numeSetarePrivata("config." + str(nume)) or
		_apiCompactaPrivata("config." + str(nume), getattr(element, "value", "")) or
		valoareCheieHex(_text(element) or ""))


# Value location of a settings row, as in lib/gui/elistboxcontent.cpp (ConfigContent::paint, valueStart,
# labelRoom): the label ends at least VALUE_GAP (20 px) before the value, so a margin below this gap covers glyph
# deviations of a few pixels (right alignment is done by advances, width by glyph box) without touching the label.
# The gap background is not public content. FSD0412A (04.12.2026): no new native function.
_GOL_VALOARE = 20
_MARJA_VALOARE = 14


def _latimeCaptura(text, font, latime):
	"""Glyph box width of a single-line text, like eTextPara in ConfigContent (getBoundBox().width()): eLabel.calculateTextSize(...,
	nowrap) performs the same native calculation, without drawing and without a widget."""
	from enigma import eLabel, eSize
	masura = getattr(eLabel, "calculateTextSize", None)
	if masura is None:
		raise ValueError("masurarea nativa a textului lipseste")
	return masura(font, text, eSize(max(1, int(latime)), 100), True).width()


def _zonaValoareConfig(comp, instanta, rand, indice, observator):
	"""Value location from the ConfigContent text/mtext native contract, in OSD pixels.
	The style comes from observed native calls, not from assumptions about resolution.
	"""
	from enigma import gFont
	x, y, w, h = _dreptunghi(instanta)
	continut = getattr(comp, "l", None)
	stil = observator.stiluri.get(instanta, {})
	sep = observator.stiluri.get(continut, {}).get("setSeperation")
	if not sep or any(k in stil for k in ("setItemWidth", "setOrientation", "setGridSize", "setItemSpacing")):
		raise ValueError("geometrie ConfigList neobservata sau nesuportata")
	item = continut.getItemSize()
	w = item.width()
	inaltime = instanta.getItemHeight()
	sus = instanta.getTopIndex()
	if inaltime <= 0 or w <= 0:
		raise ValueError("marime ConfigList necunoscuta")
	dy = (indice - sus) * inaltime
	if dy < 0 or dy >= h:
		return None
	font = stil.get("setFont", (None,))[0] or gFont("Regular", 20)
	font_val = stil.get("setSecondFont", (None,))[0] or gFont("Regular", 16)
	# fonts seen by the observer; otherwise (set before it or default) we lack a reliable measure of the value.
	fonturi = "setFont" in stil and "setSecondFont" in stil
	offset = stil.get("setTextOffset", (None,))[0]
	dx = offset.x() if offset is not None else 0
	raza = stil.get("setItemCornerRadius", (0,))[0]
	pad = max(0, min(dx, w // 4)) if raza else 0
	eticheta, element = rand[:2]
	eticheta = str(eticheta) if eticheta else ""
	if len(eticheta) > 1024:
		raise ValueError("eticheta prea lunga pentru masurare GUI")
	ales = _indexAles(comp) == indice
	multi = element(ales)
	if not isinstance(multi, tuple) or len(multi) < 2 or multi[0] not in ("text", "mtext"):
		raise ValueError("valoare ConfigList fara contract text")
	valoare = str(multi[1])
	if len(valoare) > 4096:
		raise ValueError("valoare prea lunga pentru masurare GUI")
	if not valoare:
		return None
	dreapta = w - pad
	if not eticheta:
		# without a label, the value is on the left, across the whole row: nothing public on the row.
		return (x, y + dy, w, min(inaltime, h - dy))
	if "\\c" in eticheta:
		# colors in the label are not measured the same by calculateTextSize and valueStart.
		raise ValueError("eticheta cu coduri de culoare")
	# valueStart: the value location starts at the column, or after a wider label (at most two-thirds of the row);
	# never before the column.
	start = int(sep[0])
	if fonturi:
		capat = dx + _latimeCaptura(eticheta, font, w) + _GOL_VALOARE
		if capat > start:
			start = max(start, min(w * 2 // 3, capat))
	stanga = start
	# The glyph box does not count spaces, and right alignment counts those at the tail (except the last one): a value with
	# trailing spaces sits further to the left than its width; then, as with unseen fonts, for "mtext" (the value currently
	# written, with the cursor) and text with colors: the entire value location.
	if fonturi and multi[0] == "text" and "\\c" not in valoare and valoare == valoare.rstrip():
		# labelRoom: the value that fits sits to the right of the location; if wider, it is clipped and starts at the location.
		stanga = max(start, dreapta - _latimeCaptura(valoare, font_val, dreapta))
	stanga = max(0, stanga - _MARJA_VALOARE)
	if not stanga < dreapta:
		raise ValueError("valoare ConfigList fara loc")
	# The glyph bitmap can exceed the advance to the right; up to the row clip.
	return (x + stanga, y + dy, w - stanga, min(inaltime, h - dy))


def planCapturaEchipa(session, observator):
	if not observator.activ:
		raise ValueError("fara captura activa")
	if _cerereGuiActiva():
		return _CulegereGui(lambda: _planCapturaEchipaPasi(session, observator),
			None, session, observator)
	precedent = getattr(_surse_captura_gui, "snapshot", None)
	_surse_captura_gui.snapshot = observator.surse
	try:
		return _planCapturaEchipa(session, observator)
	finally:
		if precedent is None:
			del _surse_captura_gui.snapshot
		else:
			_surse_captura_gui.snapshot = precedent


def _planCapturaEchipa(session, observator):
	return _consumaPasi(_planCapturaEchipaPasi(session, observator))


def _planCapturaEchipaPasi(session, observator):
	"""On GUI: immutable copy of geometry and generation. Does not decode images."""
	from enigma import getDesktop
	if not observator.instalat or observator.eroare:
		raise ValueError("observator GUI indisponibil")
	# Only configuration rows and virtual keyboards need the global alias index.
	# Build it once per plan, including hidden settings under a keyboard.
	private = None
	zone, semne, proprietari = [], [], []
	ecrane = yield from observator.vizibilePasi(session)
	ecrane.sort(key=lambda e: observator.stiluri.get(e.instance, {}).get("setZPosition", (0,))[0])
	stiva_actuala = stiva(session)
	def tastaturaPrivata(ecran):
		if "VirtualKeyBoard" not in _clase(ecran):
			return False
		if getattr(ecran, "hdsCampSecret", False) or tastaturaParola(ecran, stiva_actuala):
			return True
		for dedesubt in reversed(stiva_actuala[:-1]):
			for comp in dedesubt.values():
				lista = getattr(comp, "list", ())
				ales = _indexAles(comp)
				if isinstance(lista, (tuple, list)) and ales is not None and 0 <= ales < len(lista):
					rand = lista[ales]
					if isinstance(rand, (tuple, list)) and len(rand) >= 2 and _esteElement(rand[1]):
						return _privatCaptura(rand[1], rand[0], private)
		return bool(getattr(ecran, "hdsCampSecret", False))
	def adauga(zona, ecran, inst):
		observator.private[inst] = True
		zone.append(zona)
		proprietari.append(ecran)
	for ecran in ecrane:
		yield None
		if private is None and "VirtualKeyBoard" in _clase(ecran):
			private = yield from _elementePrivateCapturaPasi()
		semne.append((id(ecran), _dreptunghi(ecran.instance)))
		for nume, comp in dict.items(ecran) if isinstance(ecran, dict) else ecran.items():
			yield None
			toate = _instanteComponenta(ecran, comp)
			instante = [inst for inst in toate if inst.isVisible()]
			if toate and not instante:
				continue
			lista = getattr(comp, "list", None)
			if isinstance(lista, (tuple, list)):
				for i, rand in enumerate(lista):
					yield None
					if not (isinstance(rand, (tuple, list)) and len(rand) >= 2 and _esteElement(rand[1])):
						if _randSecret(rand):
							raise ValueError("lista privata fara contract ConfigList")
						continue
					if private is None:
						private = yield from _elementePrivateCapturaPasi()
					el = rand[1]
					if not _privatCaptura(el, rand[0], private):
						if _textCuSecret(_valoare(el)):
							raise ValueError("valoare mixta fara geometria secretului")
						continue
					if not instante:
						raise ValueError("ConfigList privat fara pozitie")
					for inst in instante:
						zona = _zonaValoareConfig(comp, inst, rand, i, observator)
						if zona is not None:
							adauga(zona, ecran, inst)
				continue
			text = _text(comp)
			if text is not None and len(text) > 4096 and instante:
				raise ValueError("text prea lung pentru analiza GUI")
			secret = bool(getattr(comp, "hdsSecret", False)) or componentaParola(ecran, comp, nume)
			secret = secret or (tastaturaPrivata(ecran) and str(nume) == "text" and
				any(n in _clase(comp) for n in ("CampText", "Input")))
			# Components dedicated to the value, including StaticText -> renderer Label.
			secret = secret or (text is not None and not str(nume).startswith("key_") and
				(_numeSetarePrivata("config." + str(nume)) or _apiCompactaPrivata("config." + str(nume), text)))
			if secret and text and (mascheazaSecrete(text) != text or re.search(r"[=:]|\r|\n", text)):
				# The component name does not prove that mixed text contains only the value.
				raise ValueError("componenta privata cu text mixt")
			if not secret:
				if text and _textCuSecret(text) and instante:
					raise ValueError("text mixt fara geometria secretului")
				continue
			if not instante:
				if _desenata(ecran, comp):
					raise ValueError("componenta privata fara pozitie")
				continue
			for inst in instante:
				adauga(_dreptunghi(inst), ecran, inst)
	for zona, proprietar in zip(zone, proprietari):
		yield None
		x, y, w, h = zona
		pozitie = next(i for i, e in enumerate(ecrane) if e is proprietar)
		for alt in ecrane[pozitie + 1:]:
			a, b, c, d = _dreptunghi(alt.instance)
			if x < a + c and a < x + w and y < b + d and b < y + h:
				raise ValueError("regiune privata acoperita de alta fereastra")
	marime = getDesktop(0).size()
	return (observator.generatie, tuple(semne), tuple(zone), (marime.width(), marime.height()))


def sanitizaCapturaEchipa(octeti, plan, latime_max=None):
	"""On worker: new PNG image, pixels only, no EXIF/comments/thumbnail. PNG
	preserves exactly the public pixels of the decoded image, including for JPG.
	"""
	import io
	import math
	from PIL import Image, ImageDraw
	_, _, zone, (w, h) = plan
	if w <= 0 or h <= 0 or len(octeti) > 32 * 1024 * 1024:
		raise ValueError("captura prea mare sau dimensiuni necunoscute")
	with Image.open(io.BytesIO(octeti)) as sursa:
		if sursa.format not in ("PNG", "JPEG") or sursa.width * sursa.height > 3840 * 2160:
			raise ValueError("format sau dimensiuni nesuportate")
		# frombytes does not inherit info, EXIF, or other data from the original container.
		rgb = sursa.convert("RGB")
		imagine = Image.frombytes("RGB", rgb.size, rgb.tobytes())
	sx, sy = imagine.width / float(w), imagine.height / float(h)
	desen = ImageDraw.Draw(imagine)
	for x, y, latime, inaltime in zone:
		if latime <= 0 or inaltime <= 0:
			raise ValueError("regiune privata invalida")
		x0, y0 = max(0, math.floor(x * sx)), max(0, math.floor(y * sy))
		x1, y1 = min(imagine.width, math.ceil((x + latime) * sx)), min(imagine.height, math.ceil((y + inaltime) * sy))
		if x1 > x0 and y1 > y0:
			desen.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(20, 28, 40))
	if latime_max and imagine.width > latime_max:
		# Downscaling follows masking. NEAREST does not mix a secret with
		# neighboring public pixels; selected public pixels remain identical.
		imagine = imagine.resize((latime_max, max(1, imagine.height * latime_max // imagine.width)), Image.Resampling.NEAREST)
	iesire = io.BytesIO()
	imagine.save(iesire, format="PNG")
	return CapturaEchipa(iesire.getvalue())


def modAscii():
	try:
		from Components import HdsMouseEcran
		return HdsMouseEcran.modAscii()
	except Exception:
		return False


# ---------------------------------------------------------------- work on thread enigma2

# Collection is suspended only via PeFir. Copies do not contain GUI/native objects.
_CULEGERE_BUGET_S = 0.002
_CULEGERE_PASI = 32
_CULEGERE_RELUARI = 5
_cereri_gui = threading.local()
_lacat_formatare = threading.Lock()
_lacat_pornire_formatare = threading.Lock()
_coada_formatare = None


def _pregatesteFormatarea():
	# Called by request on the worker, never from the GUI callback.
	global _coada_formatare
	with _lacat_pornire_formatare:
		if _coada_formatare is not None:
			return
		from queue import Queue
		coada = Queue(maxsize=1)
		def lucreaza():
			while True:
				_formatareCuleasa(*coada.get())
		fir = threading.Thread(target=lucreaza, name="HdsEcranCules")
		fir.daemon = True
		fir.start()
		_coada_formatare = coada


class _CerereGui(dict):
	__slots__ = ("__weakref__",)


def _cerereGuiActiva():
	active = getattr(_cereri_gui, "active", ())
	return any(stare is not None and (not stare["gata"].is_set() or not stare["primita"])
		for stare in (ref() for ref in active))


def _textCulegereOprita():
	return _("Culegerea ecranului a fost anulată: ecranul s-a schimbat sau termenul a expirat. Cere din nou ecranul.")


def _textDupaTaste():
	return _("Confirmarea privește tastele executate. Textul ecranului se cere separat cu op ecran.")


class _CopieComponenta(tuple):
	@property
	def clase(self): return tuple.__getitem__(self, 0)
	@property
	def hdsSecret(self): return tuple.__getitem__(self, 1)
	@property
	def value(self): return tuple.__getitem__(self, 2)
	def getText(self): return tuple.__getitem__(self, 2)
	@property
	def list(self): return tuple.__getitem__(self, 3)
	def getCurrentIndex(self): return tuple.__getitem__(self, 4)


class _CopieEcran(tuple):
	@property
	def clase(self): return tuple.__getitem__(self, 0)
	@property
	def modul(self): return tuple.__getitem__(self, 1)
	def getTitle(self): return tuple.__getitem__(self, 2)
	@property
	def hdsSecret(self): return tuple.__getitem__(self, 3)
	@property
	def hdsCampSecret(self): return tuple.__getitem__(self, 4)
	def items(self): return tuple.__getitem__(self, 5)
	def values(self): return (v for k, v in self.items())
	def __getitem__(self, cheie):
		return next(v for k, v in self.items() if k == cheie)


class _CopieStiva(tuple):
	@property
	def globale(self): return tuple.__getitem__(self, 1)
	@property
	def tipuri(self): return tuple.__getitem__(self, 2)
	def __iter__(self): return iter(tuple.__getitem__(self, 0))
	def __len__(self): return len(tuple.__getitem__(self, 0))
	def __getitem__(self, indice): return tuple.__getitem__(self, 0)[indice]


class _CopieLista(tuple):
	# Existing diagnostic window, with the total number and original indices.
	def __len__(self): return tuple.__getitem__(self, 0)
	def __getitem__(self, indice):
		return tuple.__getitem__(self, 2)[indice - tuple.__getitem__(self, 1)]


def _fereastraLista(n, ales):
	inceput = 0
	if ales is not None and ales >= RANDURI_LISTA // 3:
		inceput = max(0, min(ales - RANDURI_LISTA // 3, n - RANDURI_LISTA))
	return inceput, min(n, inceput + RANDURI_LISTA)


def _copieListaPasi(comp, lista, ales):
	n = len(lista)
	inceput, sfarsit = _fereastraLista(n, ales)
	randuri = []
	for i in range(inceput, sfarsit):
		yield None
		rand = lista[i]
		if isinstance(rand, (list, tuple)) and len(rand) >= 2 and _esteElement(rand[1]):
			eticheta, el = str(rand[0]), rand[1]
			privat = campParola(el, eticheta)
			v = "***" if privat else _valoare(el)
			copie = _CopieComponenta((tuple(_clase(el)), privat, str(v), None, None))
			randuri.append((eticheta, copie, str(rand[2]) if len(rand) > 2 and isinstance(rand[2], str) else ""))
		else:
			randuri.append(_textRand(rand))
	return _CopieLista((n, inceput, tuple(randuri)))


def _fereastraServiciiPasi(comp):
	# Snapshot the displayed cursor, including its exact occurrence among duplicates.
	fereastra = getattr(getattr(comp, "l", None), "hdsServiceWindow", None)
	if callable(fereastra):
		total, ales, refs = fereastra(RANDURI_LISTA)
		return total, ales if ales >= 0 else None, refs

	# Older native bindings and custom lists still need a walk, but not a name
	# lookup for each service. Keep that walk interruptible.
	from enigma import eServiceReference
	afisate = getattr(comp, "getList", None)
	if callable(afisate):
		# The native snapshot includes virtual folders in display order.
		# An empty view is authoritative even when the root contains services.
		refs, gata = afisate(), True
	else:
		root = getattr(comp, "getRoot", lambda: None)()
		adaugate = getattr(comp, "hdsAdaugate", None)
		if root is not None and "FROM SATELLITES" in (root.getPath() or "") and isinstance(adaugate, list):
			refs, gata = adaugate, True
		else:
			refs, gata = comp.getRootServices(), False
	curent = comp.getCurrent()
	ales_cheie = _cheieServiciu(curent) if curent is not None and curent.valid() else ""
	vizibile, ales = [], None
	for intrare in refs:
		yield None
		ref = intrare if gata else eServiceReference(intrare)
		if (getattr(ref, "flags", 0) or 0) & _FLAG_ASCUNS:
			continue
		if ales is None and ales_cheie and _cheieServiciu(ref) == ales_cheie:
			ales = len(vizibile)
		vizibile.append(ref)
	inceput, sfarsit = _fereastraLista(len(vizibile), ales)
	return len(vizibile), ales, vizibile[inceput:sfarsit]


def _copieServiciiPasi(comp):
	if not callable(getattr(comp, "getRootServices", None)) or not callable(getattr(comp, "getCurrent", None)):
		return None, None
	from enigma import eServiceCenter
	centru = eServiceCenter.getInstance()
	total, ales, refs = yield from _fereastraServiciiPasi(comp)
	inceput, _ = _fereastraLista(total, ales)
	randuri = []
	for ref in refs:
		yield None
		flags = getattr(ref, "flags", 0) or 0
		nume = _numeServiciu(ref, centru) or "(fără nume)"
		if flags & _FLAG_MARCAJ:
			nume = "--- %s ---" % nume
		elif (flags & _FLAG_DOSAR) == _FLAG_DOSAR:
			nume += " (buchet)"
		randuri.append(nume)
	return _CopieLista((total, inceput, tuple(randuri))), ales


def _copieEcranePasi(ecrane):
	tipuri = []
	yield from _elementePrivateCapturaPasi(tipuri)
	copii = []
	for ecran in ecrane:
		yield None
		titlu = _titlu(ecran)
		componente = []
		try:
			intrari = dict.items(ecran) if isinstance(ecran, dict) else ecran.items()
		except Exception:
			intrari = ()
		for nume, comp in intrari:
			yield None
			if nume == "Title":
				continue
			lista = getattr(comp, "list", None)
			ales = None
			if isinstance(lista, (tuple, list)) and lista:
				ales = _indexAles(comp)
				lista = yield from _copieListaPasi(comp, lista, ales)
			else:
				lista, ales = yield from _copieServiciiPasi(comp)
			if lista is not None:
				text, privat = None, False
			else:
				# componentaParola reads the title; light copy avoids repeated getter.
				context = _CopieEcran((tuple(_clase(ecran)), _modul(ecran), titlu,
					bool(getattr(ecran, "hdsSecret", False)), bool(getattr(ecran, "hdsCampSecret", False)), ()))
				privat = componentaParola(context, comp, nume)
				text = "***" if privat else _text(comp)
			componente.append((str(nume), _CopieComponenta((tuple(_clase(comp)), privat, text, lista, ales))))
		copii.append(_CopieEcran((tuple(_clase(ecran)), _modul(ecran), titlu,
			bool(getattr(ecran, "hdsSecret", False)), bool(getattr(ecran, "hdsCampSecret", False)), tuple(componente))))
	return _CopieStiva((tuple(copii), tuple(_randuriDialoguriGlobale(ecrane)), tuple(tipuri)))


class _CulegereGui(object):
	"""Private continuation PeFir. Iterator and validation run exclusively on GUI."""
	def __init__(self, fabrica, formateaza, session=None, observator=None):
		self.fabrica, self.formateaza, self.session = fabrica, formateaza, session
		self.observator = observator
		self.pasi = None
		self.inchis = False
		self.lease = False
		self.reluari = 0
		self.inceput = time.monotonic()
		self.tolerant = self.schimbat = False

	def incepe(self, pe_fir, stare, gata):
		self.pe_fir, self.stare, self.gata = pe_fir, stare, gata
		if self.observator is None:
			self.observator = vars(sys.modules.get("enigma")).get("_hdsObservatorCaptura") if sys.modules.get("enigma") else None
		obs = self.observator
		if obs is not None and self.formateaza is not None:
			obs.culegeri = getattr(obs, "culegeri", 0) + 1
			self.lease = True
		self._porneste()

	def _porneste(self):
		obs = self.observator
		# A screen that never stands still (the bar with its numbers, on 0.8.2: 534 readings of 786 refused): the last reading, or the one begun after
		# half of the time, is given as it is, and says so.
		self.tolerant = self.formateaza is not None and (self.reluari >= _CULEGERE_RELUARI or
			time.monotonic() - self.inceput > self.stare["termen"] - time.monotonic())
		self.generatie = obs.generatie if obs is not None else None
		self.stiva = tuple(id(e) for e in stiva(self.session)) if self.session is not None else None
		self.pasi = self.fabrica()
		self.pe_fir._pune(lambda _gata: self.pas(), self.stare, self.gata)

	def motiv(self):
		"""Why the collected text cannot be used ("" when it can)."""
		if self.inchis or self.stare["gata"].is_set():
			return "inchisa"
		if time.monotonic() >= self.stare["termen"]:
			return "termen"
		obs = self.observator
		if obs is not None and obs.eroare:
			return "observator"
		if self.session is not None:
			modul = sys.modules.get("Screens.HdsAsistentaSemn")
			actuala = getattr(modul, "_session", lambda: None)() if modul is not None else None
			if actuala is not None and actuala is not self.session:
				return "sesiune"
			if tuple(id(e) for e in stiva(self.session)) != self.stiva:
				return "alt ecran"
		if obs is not None and obs.generatie != self.generatie:
			if not self.tolerant:
				return "schimbare"
			self.schimbat = True
		return ""

	def valida(self):
		return not self.motiv()

	def reia(self):
		"""ACM2212A (AS1388): a screen that redraws itself (animation, seconds) changed during every reading and the team never
		saw it. The text of the same screens is read again from the start, a few times, until the deadline of the request."""
		if self.formateaza is None or self.reluari >= _CULEGERE_RELUARI or self.motiv() != "schimbare":
			return False
		self.reluari += 1
		self.pasi.close()
		self._porneste()
		return True

	def inchide(self, rezultat):
		if self.inchis:
			return
		self.inchis = True
		if self.pasi is not None:
			self.pasi.close()
		if self.lease:
			self.observator.culegeri -= 1
		self.gata(rezultat)
		self.stare["job"] = None
		self.pasi = self.fabrica = self.session = None

	def refuz(self, motiv=None):
		motiv = motiv or self.motiv() or "eroare"
		self.inchide("%s (%s, %d)" % (_textCulegereOprita(), motiv, self.reluari) if self.formateaza is not None else False)

	def pas(self):
		if not self.valida():
			if not self.reia():
				self.refuz()
			return
		precedent = getattr(_surse_captura_gui, "snapshot", None)
		obs = self.observator
		if obs is not None:
			_surse_captura_gui.snapshot = obs.surse if obs.surse is not None else self.stare["surse"]
		limita = time.monotonic() + _CULEGERE_BUGET_S
		try:
			for _ in range(_CULEGERE_PASI):
				try:
					next(self.pasi)
				except StopIteration as gata:
					if not self.valida():
						if not self.reia():
							self.refuz()
					elif self.formateaza is None:
						self.inchide(gata.value)
					else:
						self.pe_fir._formateaza(self, gata.value)
					return
				if time.monotonic() >= limita:
					break
		except Exception as eroare:
			_jurnal("culegere oprita: %s" % type(eroare).__name__)
			self.refuz(type(eroare).__name__)
			return
		finally:
			if precedent is None:
				_surse_captura_gui.__dict__.pop("snapshot", None)
			else:
				_surse_captura_gui.snapshot = precedent
		self.pe_fir._pune(lambda _gata: self.pas(), self.stare, self.gata)


class _TextCulegere(_CulegereGui):
	# The existing provider can prefix the text (navigator, key confirmation).
	def __init__(self, *args):
		super(_TextCulegere, self).__init__(*args)
		self.prefix, self.sufix = "", ""

	def __radd__(self, text):
		if not isinstance(text, str):
			return NotImplemented
		self.prefix = text + self.prefix
		return self

	def __add__(self, text):
		if not isinstance(text, str):
			return NotImplemented
		self.sufix += text
		return self


def _formatareCuleasa(formateaza, copie, surse, publica):
	# Immutable values only. No inspection of screen, component, or GUI iterator.
	precedent = getattr(_surse_captura_gui, "snapshot", None)
	tipuri = getattr(_surse_captura_gui, "tipuri", None)
	_surse_captura_gui.snapshot = surse
	try:
		try:
			_surse_captura_gui.tipuri = dict(copie.tipuri)
			rezultat = formateaza(copie)
		except Exception:
			rezultat = None
		publica(rezultat)
	finally:
		if precedent is None:
			_surse_captura_gui.__dict__.pop("snapshot", None)
		else:
			_surse_captura_gui.snapshot = precedent
		if tipuri is None:
			_surse_captura_gui.__dict__.pop("tipuri", None)
		else:
			_surse_captura_gui.tipuri = tipuri
		_lacat_formatare.release()


class PeFir(object):
	"""GUI requests and continuations with budget, unique response, and cancellation on timeout."""
	def __init__(self, trezeste=None):
		from collections import deque
		self._coada = deque()
		self._lacat = threading.Lock()
		self._trezeste = trezeste
		self._golind = False

	def _pune(self, lucru, stare, gata):
		with self._lacat:
			self._coada.append((lucru, stare, gata))
		if not self._golind and self._trezeste is not None:
			try:
				self._trezeste(self.goleste)
			except Exception as eroare:
				_jurnal("trezire: %r" % (eroare,))

	def cere(self, lucru, termen_s=30):
		_pregatesteFormatarea()
		ev = threading.Event()
		stare = _CerereGui(gata=ev, rezultat=None, rezolva=False, primita=False, job=None,
			surse=_listaSurse(), termen=time.monotonic() + max(0, termen_s))
		lacat = threading.Lock()
		def inchide(rez):
			with lacat:
				if not ev.is_set():
					stare["rezultat"] = rez if time.monotonic() < stare["termen"] else None
					ev.set()
		def gata(rez):
			with lacat:
				stare["primita"] = True
				if ev.is_set() or stare["rezolva"]:
					return
				stare["rezolva"] = True
			cod_text = isinstance(rez, tuple) and len(rez) == 2 and type(rez[0]) is int and isinstance(rez[1], _TextCulegere)
			if cod_text and stare.get("taste"):
				# SirTaste marked the request; text writing keeps its full diagnostic.
				t = rez[1]
				inchide((rez[0], t.prefix + _textDupaTaste() + t.sufix))
			else:
				job = rez[1] if cod_text else rez
				if not isinstance(job, _CulegereGui):
					inchide(rez)
					return
				stare["job"] = job
				publica = (lambda text: inchide((rez[0], text))) if cod_text else inchide
				try:
					job.incepe(self, stare, publica)
				except Exception:
					job.refuz()
		# Timer callbacks run outside goleste(). Check this request, even if a newer one is active.
		gata.activa = lambda: not ev.is_set() and time.monotonic() < stare["termen"]
		self._pune(lucru, stare, gata)
		if not ev.wait(max(0, stare["termen"] - time.monotonic())):
			inchide(None)
			job = stare["job"]
			if job is not None:
				self._pune(lambda _gata: job.refuz(), stare, job.gata)
		if stare["job"] is None:
			with self._lacat:
				self._coada = type(self._coada)(el for el in self._coada if el[1] is not stare)
		return stare["rezultat"]

	def _formateaza(self, job, copie):
		if not _lacat_formatare.acquire(False):
			job.inchide(_("Culegerea ecranului este ocupată. Cere din nou ecranul după terminarea celei în curs."))
			return
		prefix, sufix = job.prefix, job.sufix
		def publica(text):
			def verifica(_gata):
				if text is None:
					job.refuz()
				elif not job.valida():
					if not job.reia():
						job.refuz()
				else:
					job.inchide(prefix + text + sufix + ("\n[the screen changed while it was read]" if job.schimbat else ""))
			self._pune(verifica, job.stare, job.gata)
		try:
			_coada_formatare.put_nowait((job.formateaza, copie, job.stare["surse"], publica))
		except Exception:
			_lacat_formatare.release()
			job.refuz()

	def goleste(self):
		if self._golind:
			return
		# We do not consume all continuations added by a step in the same call.
		with self._lacat:
			n = min(len(self._coada), _CULEGERE_PASI)
		limita = time.monotonic() + _CULEGERE_BUGET_S
		self._golind = True
		try:
			for _ in range(n):
				with self._lacat:
					if not self._coada:
						break
					lucru, stare, gata = self._coada.popleft()
				active = [s for s in (ref() for ref in getattr(_cereri_gui, "active", ()))
					if s is not None and (not s["gata"].is_set() or not s["primita"])]
				if not any(s is stare for s in active):
					active.append(stare)
				import weakref
				_cereri_gui.active = [weakref.ref(s) for s in active]
				if stare["gata"].is_set():
					if stare["job"] is None:
						stare["primita"] = True
					if stare["job"] is not None:
						stare["job"].refuz()
					continue
				precedenta = getattr(_cereri_gui, "curenta", None)
				_cereri_gui.curenta = stare
				# Use the worker's snapshot even during the first callback. A queued
				# request can outlive the file cache. Keep an enclosing capture intact.
				are_surse = hasattr(_surse_captura_gui, "snapshot")
				if not are_surse:
					_surse_captura_gui.snapshot = stare["surse"]
				try:
					lucru(gata)
				except Exception as eroare:
					_jurnal("lucru: %r" % (eroare,))
					if stare["job"] is not None:
						stare["job"].refuz()
					else:
						gata(None)
				finally:
					if not are_surse:
						_surse_captura_gui.__dict__.pop("snapshot", None)
					_cereri_gui.curenta = precedenta
				if time.monotonic() >= limita:
					break
		finally:
			self._golind = False
		if self.asteapta() and self._trezeste is not None:
			self._trezeste(self.goleste)

	def asteapta(self):
		with self._lacat:
			return len(self._coada)


# Assistance Screens (Screens/HdsAsistenta.py). AST0712A (RULE 0, 07.12.2026): their screen no longer refuses and no longer
# swallows team keys (ASR1 refused RED, POWER, and SLEEP, and the screen caught the key for itself: AS598, AS630, AS637 asked
# the human to press EXIT). The key hides the screen (like the human's EXIT, without stopping the session) and only then goes
# to the screen underneath.
_ECRANE_ASISTENTA = ("HdsAsistenta", "HdsAsistentaConcluzii", "HdsAsistentaTermeni", "HdsAsistentaAlege")
_COD_EXIT = (174, 1)
_ASCUNDERI_MAX = 3


def ecranAsistentaSus(ecrane):
	"""The top Assistance screen in the stack, or None."""
	if not ecrane:
		return None
	try:
		clase = _clase(ecrane[-1])
	except Exception:
		return None
	return ecrane[-1] if any(n in clase for n in _ECRANE_ASISTENTA) else None


def ascundeEcranAsistenta(ecran, dupa_exit=False):
	"""Only an explicit EXIT should unwind menus below the active panel."""
	m = getattr(ecran, "iesireDeLaDistanta", None) if dupa_exit else None
	m = m or getattr(ecran, "ascundeDeLaDistanta", None) or getattr(ecran, "close", None)
	if m is None:
		return False
	m()
	return True


class SirTaste(object):
	"""Keys of a request, pressed one by one (step() at each PAUZA_MS tick, on thread enigma2), as if from the human's
	remote, on any screen (no private screens)."""

	def __init__(self, taste, ecrane, apasa=None, ssh_deschis=None):
		cerere = getattr(_cereri_gui, "curenta", None)
		if cerere is not None:
			cerere["taste"] = True
		self.taste = list(taste)
		self.ecrane = ecrane            # function: current stack
		self.apasa = apasa
		self.trimise = []
		self.oprit = ""
		self._asteapta = 0
		self._ascunderi = 0
		self._dupa_exit = None

	def _ascunde(self, dupa_exit=None):
		"""Retry EXIT only on the same panel, never on a newly exposed dialog."""
		sus = ecranAsistentaSus(self.ecrane())
		if dupa_exit is not None and sus is not dupa_exit:
			return False
		if sus is None or self._ascunderi >= _ASCUNDERI_MAX:
			return False
		self._ascunderi += 1
		try:
			ok = ascundeEcranAsistenta(sus, dupa_exit is not None)
		except Exception as e:
			self.oprit = "ascunderea ecranului Asistenta: %s" % type(e).__name__
			return False
		if ok:
			self.trimise.append(ASCUNDE)
		return ok

	def pas(self):
		"""A tick: True while more to do, False at the end (or on stop)."""
		if self.oprit:
			return False
		if self._asteapta > 0:
			self._asteapta -= 1
			return True
		if self._dupa_exit is not None:
			panou, self._dupa_exit = self._dupa_exit, None
			if self._ascunde(panou):
				# Let the GUI finish closing before delivering the next key.
				return bool(self.taste)
			if self.oprit:
				return False
		if not self.taste:
			return False
		nume, lung = self.taste.pop(0)
		if nume == ASTEAPTA:
			self._asteapta = max(0, ASTEAPTA_MS // PAUZA_MS - 1)
			self.trimise.append(ASTEAPTA)
			return True
		if nume == ASCUNDE:
			self._ascunde()
			self._ascunderi = 0
			if self.oprit:
				self.taste = []
				return False
			return bool(self.taste)
		# Deliver EXIT once. Other keys first dismiss the panel without leaving the menu.
		if TASTE[nume] in _COD_EXIT:
			self._dupa_exit = ecranAsistentaSus(self.ecrane())
		elif self._ascunde():
			self.taste.insert(0, (nume, lung))
			return True
		if self.oprit:
			self.taste = []
			return False
		self._ascunderi = 0
		apasaTasta(TASTE[nume], lung, self.apasa)
		self.trimise.append(nume + (SUFIX_LUNG if lung else ""))
		return bool(self.taste) or self._dupa_exit is not None


# ---------------------------------------------------------------- text writing

def scrieText(ecrane, text, mod_ascii, scrie, ssh_deschis=False):
	"""(code, message): writes text in the open field on the top screen. write(text) -> result
	of HdsMouseEcran.MouseEcran.text (signs, via the screen's gotAsciiCode action). Refused only when no text
	field is open."""
	if not ecrane:
		return 1, "(niciun ecran deschis)"
	if not mod_ascii:
		return 1, "(niciun câmp de text deschis: deschide-l întâi, de pilda cu OK pe rand)"
	text = text or ""
	semne = 0
	for i in range(0, len(text), 64):
		rez = scrie(text[i:i + 64]) or {}
		if rez.get("facut") != "text":
			return 1, "(campul nu a primit textul: %s)" % rez.get("facut", "nimic")
		semne += int(rez.get("semne") or 0)
	return 0, "scrise %d semne" % semne


def asteptareTaste(n):
	"""How long a string of n keys can last on the receiver, with the silence at the end (for the request term)."""
	return (n * max(PAUZA_MS, ASTEAPTA_MS) + LINISTE_MS) / 1000.0 + 10


def acum():
	return time.monotonic()


# ---------------------------------------------------------------- direct writing of a setting (op "setting-write")

# ASZ6 (RULE 0, 22.11.2026): any config key is written, no matter how deep; without the prefix and blocked key
# lists used until now (SETARI_SCRIERE, SETARI_OPRITE; AS91, AS94).
_CHEIE = re.compile(r"^config(\.[^.\x00-\x20=]+)+\Z")


def cheieScriere(cheie):
	"""Any valid config key can be written."""
	return "" if isinstance(cheie, str) and _CHEIE.fullmatch(cheie) else "cheie rea"


def elementSetare(radacina, cheie):
	"""The settings element for the key ("config.av.videomode.HDMI"), following attributes and indices (config.Nims.0...),
	or None."""
	obj = radacina
	for parte in cheie.split(".")[1:]:
		try:
			if isinstance(obj, dict):
				# ConfigSubDict also keeps text keys; key "0" can be text or integer.
				indice = int(parte) if parte not in obj and parte.isdigit() else parte
				obj = obj[indice]
			elif parte.isdigit():
				obj = obj[int(parte)]
			else:
				obj = getattr(obj, parte)
		except Exception:
			return None
	return obj if _esteElement(obj) and hasattr(obj, "save") else None


def _clientServiceApp(activ):
	try:
		from Plugins.SystemPlugins.ServiceApp import serviceapp_client
		return serviceapp_client
	except ModuleNotFoundError:
		# A removed plugin needs no action only if replacement is already off.
		if not activ:
			from Components.HdsIptvReconectare import SERVICEAPP_INLOCUIESTE
			try:
				os.stat(SERVICEAPP_INLOCUIESTE)
			except FileNotFoundError:
				return None
		raise


def scrieSetare(radacina, cheie, valoare, salveaza=None, dupa=None, aplica=None):
	"""(code, message): sets the value (from text, as in settings file) on the key element with its effects
	(element notifications), saves it and saves the file (save(): configfile.save). after(key): what to do after
	change. apply(new): when provided, replaces value assignment before saving."""
	motiv = cheieScriere(cheie)
	if motiv:
		return 1, "(%s: %s)" % (motiv, cheie)
	el = elementSetare(radacina, cheie)
	if el is None:
		return 1, "(setare necunoscuta: %s)" % cheie
	vechi = _valoare(el)
	rand = "%s=%s" % (cheie, vechi)
	if "***" in str(valoare) and (_elementParola(el) or mascheazaParole(rand) != rand):
		# the value read by the team is masked; writing it back would erase the human's password.
		return 1, "(valoarea are *** in locul parolei: %s)" % cheie
	inlocuire = cheie == "config.plugins.serviceapp.servicemp3.replace"
	if inlocuire:
		initial, salvat = el.value, getattr(el, "saved_value", None)
		marcaj = None
	try:
		nou = el.fromstring(valoare) if hasattr(el, "fromstring") else valoare
		if aplica is None:
			el.value = nou
		else:
			aplica(nou)
	except Exception as e:
		return 1, "(valoare respinsa pentru %s: %s)" % (cheie, type(e).__name__)
	try:
		if inlocuire:
			# ServiceApp selects the 4097 handler from this marker at startup.
			# Check the marker even when the saved setting already matches.
			activ = str(el.value).lower() in ("true", "1", "yes")
			client = _clientServiceApp(activ)
			if client is not None:
				marcaj = client.isServiceMP3Replaced()
			if marcaj is not None and marcaj != activ:
				client.setServiceMP3Replace(activ)
				if client.isServiceMP3Replaced() != activ:
					raise OSError("ServiceApp marker unchanged")
		el.save()
		if salveaza is not None:
			salveaza()
			if inlocuire and getattr(getattr(salveaza, "__self__", None), "_eroareScriere", False):
				raise OSError("Cannot save settings")
	except Exception as e:
		if inlocuire:
			try:
				el.value, el.saved_value = initial, salvat
				if marcaj is not None and client.isServiceMP3Replaced() != marcaj:
					client.setServiceMP3Replace(marcaj)
			except Exception as eroare:
				_jurnal("ServiceApp rollback: %s" % type(eroare).__name__)
		return 1, "(nu s-a putut salva %s: %s)" % (cheie, type(e).__name__)
	if dupa is not None:
		try:
			dupa(cheie)
		except Exception as e:
			_jurnal("dupa %s: %r" % (cheie, e))
			return 1, "(setare salvata, dar neaplicata: %s: %s)" % (cheie, type(e).__name__)
	return 0, "%s: %s -> %s" % (cheie, vechi, _valoare(el))


# ---------------------------------------------------------------- packages from our feeds (install)

# ASZ6 (RULE 0): any name that opkg accepts (with + ~ _ and uppercase letters), no spaces; presence in our
# feed is checked separately, only to know if opkg update is needed.
PACHET_INSTALARE = re.compile(r"^[^\x00-\x20\x7f]+\Z")
PACHET = PACHET_INSTALARE
# image feeds (stb.hdsatelit.com) and plugin/module feeds (Monea Software, moneasoftware.com).
GAZDE_NOASTRE = ("stb.hdsatelit.com", "feed.hdsatelit.com", "moneasoftware.com")
_SRC = re.compile(r"^\s*src(?:/gz)?\s+(\S+)\s+(\S+)")


def feeduriNoastre(dosar="/etc/opkg"):
	"""Names of opkg sources of our feeds (address on one of GAZDE_NOASTRE)."""
	nume = []
	try:
		fisiere = sorted(os.listdir(dosar))
	except Exception:
		return nume
	for f in fisiere:
		if not f.endswith(".conf"):
			continue
		try:
			with open(os.path.join(dosar, f), encoding="utf-8", errors="replace") as h:
				for rand in h:
					m = _SRC.match(rand)
					if m:
						gazda = urlsplit(m.group(2)).hostname
						if gazda:
							nume.append(m.group(1))
		except Exception:
			continue
	return nume


def pachetInFeed(pachet, feeduri, liste="/var/lib/opkg/lists"):
	"""True if the package is in the index (downloaded by opkg update) of one of our feeds."""
	semn = "Package: %s\n" % pachet
	for f in feeduri:
		try:
			with open(os.path.join(liste, f), encoding="utf-8", errors="replace") as h:
				if semn in h.read() + "\n":
					return True
		except Exception:
			continue
	return False


# ---------------------------------------------------------------- transponders from lamedb (read)

def transpondere(text_lamedb, namespace=None, maxim=1500):
	"""Transponders from lamedb, with channel names grouped by namespace, TSID, and ONID."""
	canale = {}
	linii = (text_lamedb or "").splitlines()
	try:
		i = linii.index("services") + 1
	except ValueError:
		i = len(linii)
	while i + 2 < len(linii) and linii[i].strip() != "end":
		cheie = linii[i].strip().split(":")
		nume = " ".join(linii[i + 1].split())[:200]
		i += 3
		try:
			tp = tuple(int(v, 16) for v in cheie[1:4])
			if len(tp) == 3 and nume:
				canale.setdefault(tp, []).append(nume)
		except ValueError:
			continue
	randuri = []
	sectiune = False
	cap = None
	ns = namespace.lower().lstrip("0") if namespace else None
	for rand in linii:
		r = rand.strip()
		if r == "transponders":
			sectiune = True
			continue
		if not sectiune:
			continue
		if r == "end":
			break
		if r == "/":
			cap = None
			continue
		if cap is None:
			cap = r
			continue
		if ns is not None and cap.split(":")[0].lower().lstrip("0") != ns:
			continue
		randuri.append("%s  %s" % (cap, r))
		try:
			nume = canale.get(tuple(int(v, 16) for v in cap.split(":")), [])
		except ValueError:
			nume = []
		if nume:
			randuri[-1] += "  | Canale: " + ", ".join(nume)
		if len(randuri) >= maxim:
			randuri.append("... (taiat la %d)" % maxim)
			break
	return "\n".join(randuri) or "(niciun transponder)"


# ---------------------------------------------------------------- live-image backup

try:
	_
except NameError:
	from gettext import gettext as _


# The optional probe does not move native objects between threads and does not touch the PTS sampler.
_VFM_LACAT = threading.Lock()
_VFM_HEADER = re.compile(r"-+\s*CHAN\s*\[(\d{1,2})\]\s*INFO\s*-+")



def vfmCanal(text, indice):
	"""Only fields observed in the capture; no raw text in the response."""
	if not isinstance(text, str) or len(text) > 8192:
		return None
	headere = _VFM_HEADER.findall(text)
	if len(headere) != 1 or int(headere[0]) != indice:
		return None
	campuri = {}
	for nume in ("IsOpen", "IsRun", "DecodeFrameNum", "OutputFrameNum"):
		valori = re.findall(r"^\s*" + nume + r"\s*:\s*([0-9]{1,10})\s*$", text, re.M)
		if len(valori) != 1:
			return None
		campuri[nume] = int(valori[0])
	if campuri["IsOpen"] not in (0, 1) or campuri["IsRun"] not in (0, 1):
		return None
	return (campuri["IsOpen"] == 1 and campuri["IsRun"] == 1,
		campuri["DecodeFrameNum"], campuri["OutputFrameNum"])


def vfmCiteste(dosar="/proc/vfmw"):
	"""On worker. ABI VFMW: info lists channels, channel exposes global selection. We do not
	write the selector and do not assign the selected channel to the main decoder."""
	try:
		if not os.path.isdir(dosar):
			return dict(state="unsupported", channels={})
		inceput = time.monotonic()
		with open(os.path.join(dosar, "info"), encoding="ascii", errors="replace") as f:
			info = f.read(4097)
		m = re.search(r"chan status:\n(.*?)\n-+", info, re.S)
		if len(info) > 4096 or "VFMW INFO" not in info or m is None:
			return dict(state="malformed", channels={})
		active = []
		vazute = set()
		for rand in m[1].splitlines():
			if not rand.strip():
				continue
			# VFMW prints s32Priority as a signed decimal, independently of channel activity.
			c = re.fullmatch(r"chan: ([0-9]{1,2}), is open: ([01]), is run: ([01]), priority: (-?[0-9]{1,10})", rand.strip())
			if (c is None or int(c[1]) >= 32 or int(c[1]) in vazute
					or not -2147483648 <= int(c[4]) <= 2147483647):
				return dict(state="malformed", channels={})
			vazute.add(int(c[1]))
			if c[2] == c[3] == "1":
				active.append(int(c[1]))
		if time.monotonic() - inceput > .25:
			return dict(state="limited", channels={})
		if not active:
			return dict(state="ok", channels={}, active_channels=[], coverage="complete")
		with open(os.path.join(dosar, "channel"), encoding="ascii", errors="replace") as f:
			text = f.read(8192)
		headere = _VFM_HEADER.findall(text)
		if len(headere) != 1 or int(headere[0]) not in active:
			return dict(state="unavailable", channels={})
		indice = int(headere[0])
		canal = vfmCanal(text, indice)
		if canal is None or not canal[0]:
			return dict(state="malformed", channels={})
		if time.monotonic() - inceput > .25:
			return dict(state="limited", channels={})
		return dict(state="ok", channels={indice: canal}, active_channels=sorted(active),
			coverage="complete" if len(active) == 1 else "limited")
	except OSError:
		return dict(state="unavailable", channels={})


def vfmDiferenta(primul, ultimul, secunde):
	"""Independent counters. Decrease/reset is not progress or assumed wrap."""
	rez = dict(source="vfmw", scope="selected_vfmw_channel", association="unknown",
		progress="unavailable", channels=[])
	rez["coverage"] = "limited" if any(s.get("coverage") == "limited" for s in (primul, ultimul)) else "complete"
	if primul.get("state") != "ok" or ultimul.get("state") != "ok":
		rez["reason"] = ultimul.get("state") if ultimul.get("state") != "ok" else primul.get("state")
		return rez
	a, b = primul["channels"], ultimul["channels"]
	rez["active_channels"] = ultimul.get("active_channels", sorted(b))
	if (set(a) != set(b) or primul.get("active_channels") != ultimul.get("active_channels")
			or not .1 <= secunde <= 12):
		rez["reason"] = "discontinuous"
		return rez
	if not a and not b:
		rez["progress"] = "no_active_channel"
		return rez
	for indice in sorted(a):
		x, y = a[indice], b[indice]
		stare = "inactive"
		dd, do = y[1] - x[1], y[2] - x[2]
		if x[0] != y[0]:
			stare = "reset"
		elif x[0] and y[0]:
			if min(dd, do) < 0 or max(dd, do) > secunde * 240 + 8:
				stare = "reset"
			elif dd > 0 and do > 0:
				stare = "present"
			elif dd == do == 0:
				stare = "absent"
			else:
				stare = "partial"
		canal = dict(channel=indice, progress=stare)
		if stare in ("present", "absent", "partial"):
			canal.update(decoded_delta=dd, output_delta=do, interval_ms=round(secunde * 1000))
		if stare == "present":
			# Measure both counters over this window, independently of the reported frame rate.
			canal.update(decoded_fps=round(dd / secunde, 2), output_fps=round(do / secunde, 2))
		rez["channels"].append(canal)
	stari = [c["progress"] for c in rez["channels"]]
	if "present" in stari:
		rez["progress"] = "present"
	elif "absent" in stari and all(s in ("absent", "inactive") for s in stari):
		rez["progress"] = "absent"
	elif stari and all(s == "inactive" for s in stari):
		if rez["coverage"] == "complete":
			rez["progress"] = "no_active_channel"
		else:
			rez["reason"] = "partial_coverage"
	else:
		rez["reason"] = "incomplete_pair"
	return rez


class _VfmGarda:
	"""Created and used only on the GUI; an event invalidates even A-B-A."""
	def __init__(self, anuleaza):
		import NavigationInstance
		from Components import HdsAsistenta
		from enigma import iPlayableService
		self.nav = NavigationInstance.instance
		self.sesiune = HdsAsistenta.sesiune
		self.ses = self.sesiune()
		self.serviciu = self.nav.getCurrentService() if self.nav else None
		ref = self.nav.getCurrentlyPlayingServiceReference() if self.nav else None
		self.ref = ref.toString() if ref else None
		self.releu = self._releu()
		self.schimbat = False
		self.anuleaza = anuleaza
		self.evenimente = tuple(getattr(iPlayableService, n) for n in ("evStart", "evEnd", "evStopped"))
		self.nav.event.append(self.eveniment)

	def _releu(self):
		# Automatic relay playback keeps the original DVB reference in Navigation.
		ref = self.ref
		try:
			from enigma import iServiceInformation
			ref = self.serviciu.info().getInfoString(iServiceInformation.sServiceref) or ref
		except Exception:
			pass
		if not isinstance(ref, str) or "http" not in ref.lower():
			return None
		try:
			from Components.HdsStreamRelay import canalDiagnostic
			return canalDiagnostic(ref)
		except Exception:
			return None

	def eveniment(self, ev):
		if ev in self.evenimente:
			self.schimbat = True
			self.anuleaza.set()

	def valida(self):
		ref = self.nav.getCurrentlyPlayingServiceReference()
		return bool(not self.schimbat and self.ses is not None and self.sesiune() is self.ses
			and self.ses.activa() and ref and ref.toString() == self.ref
			and self.serviciu is not None and self.nav.getCurrentService() is self.serviciu
			and (self.releu is None or self._releu() == self.releu))

	def inchide(self):
		if self.eveniment in self.nav.event:
			self.nav.event.remove(self.eveniment)


def _vfmPeUi(functie):
	from Screens import HdsAsistentaSemn
	def lucru(gata):
		gata(functie())
	return HdsAsistentaSemn._peFir.cere(lucru, .5)


def imagineVieCuRezerva(observa, secunde, dupa):
	"""Extend the observation on the broker thread, preserving legacy fields and exit code."""
	import json
	# A blocked driver does not create other workers and does not hold the request/GUI indefinitely.
	garda = []
	inchis = threading.Event()
	fin, gata = threading.Event(), threading.Event()
	def pregateste():
		if not inchis.is_set():
			try:
				garda.append(_VfmGarda(fin))
			except Exception:
				return False
		return bool(garda) and garda[0].valida()
	def valida():
		return not inchis.is_set() and bool(garda) and garda[0].valida()
	def curata():
		if garda:
			garda[0].inchide()
		return True
	try:
		pregatit = _vfmPeUi(pregateste)
	except Exception:
		pregatit = False
	cutie = []
	releu = []
	def sonda():
		try:
			if fin.wait(min(10, max(0, int(dupa)))) or _vfmPeUi(valida) is not True:
				return
			module = sys.modules.get("Components.HdsModuleAcces") if garda[0].releu else None
			generatie = module.generatie() if module else 0
			t0 = time.monotonic()
			inceput = time.time()
			primul = vfmCiteste()
			fin.wait(min(10, max(1, int(secunde))))
			sfarsit = time.time()
			if abs((sfarsit - inceput) - (time.monotonic() - t0)) > .5:
				inceput = None
			if _vfmPeUi(valida) is not True:
				return
			ultimul = vfmCiteste()
			t1 = time.monotonic()
			if _vfmPeUi(valida) is True and not inchis.is_set():
				cutie.append(vfmDiferenta(primul, ultimul, t1 - t0))
				if garda[0].releu:
					from Components.HdsImagineVie import diagnosticReleu
					date = diagnosticReleu(garda[0].releu, inceput, sfarsit)
					module = sys.modules.get("Components.HdsModuleAcces")
					if module and (module.generatie() != generatie or module.in_curs()):
						date["module"] = {"result": "unknown", "reason": "module_changed"}
					releu.append(date)
		except Exception:
			pass
		finally:
			_VFM_LACAT.release()
			gata.set()
	pornit = bool(pregatit) and _VFM_LACAT.acquire(False)
	if pornit:
		try:
			fir = threading.Thread(target=sonda, name="hds-asistenta-vfmw", daemon=True)
			fir.start()
		except Exception:
			_VFM_LACAT.release()
			pornit = False
	try:
		rez = observa(secunde, dupa)
		fin.set()
		la_timp = pornit and gata.wait(1.25)
		try:
			valid = _vfmPeUi(valida) is True
		except Exception:
			valid = False
		if rez is None:
			return rez
		cod, text = rez
		try:
			payload = json.loads(text)
		except (ValueError, TypeError):
			return rez
		if not isinstance(payload, dict) or not all(k in payload for k in ("samples", "missing", "status")):
			return rez
		if "verdict" not in payload:
			# Old samplers did not count adjacent pairs. Gaps can isolate every valid read.
			from Components.HdsImagineVie import verdictPts
			total, lipsa = payload["samples"], payload["missing"]
			if type(total) is not int or type(lipsa) is not int or not 0 <= lipsa <= total:
				return rez
			payload["valid_samples"] = total - lipsa
			lacune = lipsa > 0 or payload.get("ui_gap_count") != 0
			miscari = payload.get("changes")
			pereche = (total - lipsa >= 2 and type(miscari) is int and
				(not lacune or miscari > 0 or bool(payload.get("stationary_count"))))
			payload["verdict"] = verdictPts(payload["status"], pereche, miscari, lacune)
		# The service may have changed and returned between two timer ticks.
		if cod or (pregatit and not valid):
			payload["verdict"] = "cancelled"
		nativ = cutie[0] if cutie and valid and payload["status"] == "complete" else dict(
			source="vfmw", association="unknown", progress="unavailable", channels=[],
			scope="selected_vfmw_channel",
			reason="cancelled" if not valid else "busy_or_timeout")
		# A stop/start between two timer samples can return to the same reference.
		if not valid or cod or payload["status"] != "complete":
			payload.pop("ecm_observations", None)
		if not valid or cod or payload["status"] != "complete":
			payload.pop("access_timing", None)
		total, missing = payload["samples"], payload["missing"]
		if type(total) is not int or type(missing) is not int or not 0 <= missing <= total:
			return rez
		nativ["pts"] = "unavailable" if total == missing else "available_or_partial"
		# Older observers only returned counters. Native progress is independent of PTS.
		if not cod and payload["status"] == "complete" and total == missing:
			payload["pts_status"] = "unavailable"
		nativ["notice"] = _("Contoarele native nu confirmă singure imaginea vizibilă; asocierea cu serviciul redat este necunoscută.")
		payload["native_video"] = nativ
		payload["visible_pixels"] = "unknown"
		if valid and not cod and payload["status"] == "complete" and garda[0].releu:
			payload["stream_relay"] = releu[0] if la_timp and releu else {"status": "unavailable"}
		return cod, json.dumps(payload, sort_keys=True)
	finally:
		fin.set()
		inchis.set()
		try:
			if _vfmPeUi(curata) is not True:
				from twisted.internet import reactor
				reactor.callFromThread(curata)
		except Exception:
			pass
