# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaControl.py: partea de control a Asistentei de la distanta (nivelul B, "Control complet"): textul ecranului
# deschis pe receptor (op "ecran"), tastele telecomenzii (op "taste") si scrierea intr-un camp de text (op "text"). Cu
# textul ecranului si cu tastele, echipa face prin meniuri orice ar face omul cu telecomanda.
#
# Echipa vede toate meniurile si toate valorile, in afara de parole: ele devin *** (text) sau se acopera (captura) inainte
# sa plece de pe receptor (pusa la loc in 0.8.0, Eduard 24.11.2026 11:39; 0.7.8 si 0.7.9 le trimiteau in clar).
# Asistenta nu opreste scrierea omului.
#
# TASTELE: orice tasta din data/keymap.xml (TASTE: numele romanesti si cele Linux, key_*; numai POWER lung nu),
# oricate pe cerere (ASP7, fara plafon), cu PAUZA_MS intre ele, trimise ca tastele adevarate ale telecomenzii (eRCMapper.inject cu
# dispozitivul nativ, ca in interfata web; fara el, harta de actiuni).
#
# FIRUL: interfata enigma2 nu e sigura intre fire; brokerul ruleaza pe firul sesiunii. Toate atingerile ecranului merg
# prin PeFir: cererea intra intr-o coada, firul enigma2 e trezit (reactor.callFromThread) si o face; ceasul semnului
# (Screens/HdsAsistentaSemn.Controler, o data pe secunda) goleste si el coada, ca plasa. Tastele pleaca una pe tic de
# eTimer, nu cu sleep pe firul enigma2. Modulul nu importa nimic din enigma2 la incarcare: probele de pe PC dau ecrane
# false (orice obiect cu aceleasi metode).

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

# lista alba a tastelor (numele din cerere -> codul Linux al tastei, ca telecomanda fizica si interfata web)
TASTE = {
	"0": 11, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10,
	"sus": 103, "jos": 108, "stanga": 105, "dreapta": 106,
	"ok": 352, "exit": 174, "menu": 139, "info": 358, "epg": 365,
	"rosu": 398, "verde": 399, "galben": 400, "albastru": 401,
	"ch+": 402, "ch-": 403, "vol+": 115, "vol-": 114, "mute": 113,
	"text": 388, "help": 138, "audio": 392, "subt": 370, "tv": 377, "radio": 385, "fav": 364,
	"anterior": 412, "urmator": 407, "pauza": 119, "redare": 207, "stop": 128,
	"inapoi-rapid": 168, "inainte-rapid": 208, "timer": 359, "power": 116,
	# HIS1 (asistentele 725736 si 582951, 22.11): restul tastelor din data/keymap.xml, cu nume romanesti; istoricul
	# canalelor (historyBack / historyNext in InfobarChannelSelection) e pe KEY_BACK si KEY_FORWARD
	"istoric-inapoi": 158, "istoric-inainte": 159, "inregistrare": 167, "redare-pauza": 164, "pvr": 366,
	"video": 393, "lista": 395, "pagina-sus": 104, "pagina-jos": 109, "ultimul": 405, "context": 438, "mod": 373,
	"media": 226, "fisier": 144, "somn": 142, "acasa": 102, "sfarsit": 107, "melodia-anterioara": 165,
	"melodia-urmatoare": 163, "zoom": 372, "unghi": 371, "www": 150, "optiuni": 357, "sat": 381,
}
# HIS1: orice tasta din data/keymap.xml si dupa numele ei Linux (KEY_PREVIOUSSONG -> "key_previoussong"), ca orice
# telecomanda sa poata fi urmata exact (aceleasi coduri ca keyids.KEYIDS)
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
# singura tasta oprita: POWER tinuta apasat (meniul de oprire / oprirea receptorului ar inchide asistenta)
TASTE_FARA_LUNG = ("power", "key_power")
# aceleasi taste sub alte nume (engleza, prescurtari)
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
# un pas fara tasta: asteapta ASTEAPTA_MS (de pilda dupa ce se deschide un ecran care se incarca greu)
ASTEAPTA = "asteapta"
ASTEAPTA_MS = 1200
# AST0712A (07.12.2026): un pas fara tasta care ascunde ecranul Asistentei de pe receptor (sesiunea ramane pornita; omul
# vede semnul mic al asistentei pornite), ca echipa sa ajunga la ecranele de dedesubt; si orice alta tasta o ascunde
# singura, inainte sa plece (SirTaste.pas)
ASCUNDE = "ascunde-asistenta"
# apasarea lunga: "ok:lung" (ca tasta tinuta)
SUFIX_LUNG = ":lung"
PAUZA_MS = 400
# dupa ultima tasta, cat se asteapta pana se citeste ecranul
LINISTE_MS = 900

# campurile de parola si de PIN (clasele elementelor de setari): valoarea lor se arata ca text (_valoare)
CAMPURI_PAROLA = ("ConfigPassword", "ConfigPIN")

# Curatarea secretelor din textele care PLEACA spre echipa (jurnalele, Tools/HdsJurnalInterfata.py; raportul de
# setari si tot textul brokerului, Components/HdsAsistentaBroker.mascheaza; recunoasterea randurilor secrete din
# /settings). Nu schimba ecranul omului. Numai iesirea spre echipa pierde valorile private.
# Cheile interne si etichetele secretelor, cu sau fara diacritice.
# Cuvintele din textul ghidului (0.7.5 ASM, TODO 15.11 03:14 (filtrul secretelor): descrierea emisiunii iesea acoperita
# in captura pentru echipa): key nu e secret in cuvintele englezesti care se termina asa (Monkey, Turkey, Hockey, Donkey,
# Jockey, Whiskey, Lackey, Hickey, Mickey) si nici cand il urmeaza alt cuvant cu majuscula (Key West, Key Largo); auth nu
# e secret in Author, Authority, Authentic; secret nu e secret dupa articol (The Secret). Raman secrete: key la sfarsitul
# etichetei sau lipit (key1, wifi.key0, config.hotkey, passkey, API key, Private hotkey), auth, auth_token, authorization,
# authentication, secret, client secret, secret_key.
_CHEIE_IN_CUVANT = r"(?<!mon)(?<!tur)(?<!hoc)(?<!don)(?<!joc)(?<!whis)(?<!lac)(?<!hic)(?<!mic)"
_SECRET = re.compile(r"(?i)(parol|password|passwd|passphrase|(?:^|[._\s])(?:pass|pwd|psk)(?:\b|[._])|token|(?<!the )secret|"
	r"jeton|chei[ae]|api[ _.-]?key|" + _CHEIE_IN_CUVANT + r"key(?:\b(?!\s+(?-i:[A-Z][a-z]))|[._0-9])|"
	r"(?:^|[._\s])pin(?:\b|[._0-9])|servicepin|setuppin|"
	r"auth(?!or(?:s|ed|ing|ess|ship|it(?:y|ies|ative))?\b|entic(?:ity|ally)?\b)|cookie|cod[ _.-]?(?:de[ _.-]?)?asociere|(?:^|[._\s])(?:biss|cw)(?:\b|[._0-9])|"
	r"control[ _.-]?word|cuvant[ _.-](?:de[ _.-])?control)")
# In text natural, numarul sau numele unei taste arata sensul lui key. Caile interne (remote.key, hotkey etc.)
# si cheile de acces raman secrete; un alt secret din acelasi text se verifica in continuare.
_CHEIE_TASTA = re.compile(r"(?i)(?<![\w.-])(?:hotkey|(?:[0-9]|red|green|yellow|blue|ok|exit|menu|info|epg|"
	r"power|volume|channel|up|down|left|right|arrow|function|keyboard|hot|remote(?:[ -]control)?|button)\s+key)\b(?![._0-9])")
_CONTEXT_CHEIE_ACCES = re.compile(r"(?i)\b(?:api|access|public|private|encryption|aes|rsa|ssh|wpa|wep|wi[ -]?fi|biss)\b")
# Frazele obisnuite din textul ghidului in care pass, cookie, cheia si pin nu sunt secrete (0.7.5 FIR, TODO 15.11 05:08
# (ASM, filtrul secretelor in text natural): "Mountain Pass:", "Fortune Cookie:", "Cheia succesului:" acopereau
# descrierea in captura pentru echipa si ieseau cu *** in textul ecranului). Ca la ASM, numai excluderi din liste
# stiute, nu o margine noua: pass dupa un cuvant al trecatorii sau al biletului (Mountain, Boarding, Season, Hall),
# cookie dupa felul prajiturii sau urmat de alt cuvant cu majuscula (Cookie Monster), cheia sau cheile urmate de un
# cuvant din povesti (succesului, fericirii, misterului), pin dupa lemn, ulei, padure, con (copacul), pin-up, bowling
# pin. Nu dupa terminatie (-ului, -ei): "Cheia retelei" e parola Wi-Fi. Raman secrete: pass, passkey, Wi-Fi pass,
# cookie, Cookie:, session cookie, cookies.txt, Cheie, Cheia API, Cheia retelei, PIN, Codul PIN, cod de pin. Se scot ca
# tastele, numai cand textul nu pomeneste o cheie de acces (_CONTEXT_CHEIE_ACCES); restul textului se verifica mai
# departe. Cuvintele romanesti fara diacritice: cheieSecreta le scoate inainte.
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
# adresa unui canal de la un furnizor are contul in cale: /live/<utilizator>/<parola>/<id>.ts (Components/HdsIptvClient.py)
_URL_CALE_CONT = re.compile(r"(?i)(://[^/\s]+/(?:live|movie|series|timeshifts?)/)[^/\s]+/[^/\s]+/")
_URL_PARAMETRU = re.compile(r"([?&;])([^=&#;\s]+)=([^&#;\s]*)")
_ATRIBUIRE = re.compile(r"^([^=:|\n]+)(\s*[=:|]\s*)(.*)$")
_SECRET_JURNAL = re.compile(r"(?i)(\b(?:password|passwd|passphrase|parol[ăa]|psk|token|(?<!the )secret|pwd|pass|pin|key|"
	r"api[ _.-]?key|chei[ae](?:[ _.-]?api)?|biss[0-9]*|cw|control[ _.-]?word|cuv[âa]nt[ _.-](?:de[ _.-])?control)\s*[=:]\s*)"
	r"(?:\"[^\"]*\"|'[^']*'|[^\s,;&]+)")
_BEARER = re.compile(r"(?i)(\bbearer\s+)[a-z0-9._~+/=-]+")
_VALOARE_CONT = re.compile(r"[^,;&]*")
_ANTET_SECRET = re.compile(r"(?i)(\b(?:authorization|(?:set-)?cookie)\s*[=:]\s*).*$")


# Fiecare regula de mai sus cere macar unul dintre semnele = : | sau cuvantul bearer (o adresa cu cont are "://"). Un
# text fara ele nu se poate schimba, deci nu mai trece prin cele sapte expresii (rapoartele 573125 si 891312:
# capturile pentru web verificau la fiecare schimbare de pe ecran toate randurile listelor mari ale AJPanel, iar firul
# principal statea ocupat cate doua minute).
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
	"""Raspunsul pentru acelasi text se tine minte: listele se reverifica la fiecare schimbare de pe ecran. MSK0212B:
	cheia are si generatia listei surselor IPTV, ca o sursa noua sa nu lase raspunsul de dinainte pentru acelasi rand."""
	return _textCuSecretPeGeneratie(text, generatieSurse())


@lru_cache(maxsize=8192)
def _textCuSecretPeGeneratie(text, _generatie):
	return mascheazaSecrete(text) != text


def mascheazaSecrete(text):
	"""Copia ecranului pentru echipa pastreaza private parolele, PIN-urile, jetoanele si cheile."""
	return mascheazaParole(text)

def mascheazaConturi(text):
	"""Compatibilitate cu apelantii vechi: numele de utilizator raman vizibile in asistenta."""
	return text or ""


# Asistenta si jurnalul interfetei ascund parolele, PIN-urile, cheile si jetoanele.
# Gazdele si porturile raman utile diagnosticului. Ce iese public (rapoartele de pe forum, pachetele testerilor,
# codurile QR) trece in continuare la plecare prin HdsBetaTester.curata si HdsDiagnostic.faraDatePersonale.
# Cheia unei parole: password, passwd, passphrase, pwd, parola (si lipite: httppwd, wpa_passphrase), pass si psk numai
# singure sau dupa . _ - (bypass, compass raman).
_CHEIE_PAROLA = r"(?:[a-z0-9_.-]*(?:password|passwd|passphrase|pwd|wep_key[0-9]?|parol[a-z\u0103\u00e2\u00ee\u0219\u021b]*)|(?:[a-z0-9_.-]*[._-])?(?:pass|psk))"
# un rand care e chiar o atribuire (setari, oscam.server, wpa_supplicant.conf, hostapd.conf): tot restul randului
_PAROLA_RAND = re.compile(r"(?im)^([ \t]*" + _CHEIE_PAROLA + r"[ \t]*[=:][ \t]*)\S.*$")
# in mijlocul unui rand (jurnale, JSON, adrese cu ?password=): o valoare, intre ghilimele sau pana la spatiu , ; &
_PAROLA_VALOARE = re.compile(r"(?i)(?<![\w.-])(" + _CHEIE_PAROLA + r"[\"']?[ \t]*[=:][ \t]*)(?:(\")[^\"]*\"|(')[^']*'|[^\s,;&\"'<>]+)")


def _stelutePastreazaGhilimele(m):
	g = m.group(2) or m.group(3) or ""
	return m.group(1) + g + "***" + g
# linia de comanda a unui proces (/proc/<pid>/cmdline): --password x, -pass x
_PAROLA_OPTIUNE = re.compile(r"(?i)(?<![\w-])(--?(?:password|passwd|pass|pwd|psk)[ \t]+)\S+")
# adresele cu cont: schema://nume:parola@gazda, forma codata din referintele de serviciu si nume:parola@gazda fara schema
# PRL0412A (04.12.2026, AS438): parola cu @ in ea (http://u:pa@ss@gazda, codat u%3apa%40ss@gazda): pana la ULTIMUL @ dinaintea
# caii (/ sau %2f) sau a unui spatiu, nu pana la primul; altfel coada parolei de dupa @ ramanea in clar
_PAROLA_URL = re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^/\s:@]+:)[^\s/]*(@)")
_PAROLA_URL_CODAT = re.compile(r"(?i)(%3a//[^/\s:@%]+%3a)(?:(?!%2f)[^\s/@])*(%40|@)")
# gazda de dupa @ are o litera sau e o adresa IP cu puncte: "ceas.ora:HH@5" (formatul afisajului din config.hds_afisaj.lista,
# AS350) nu e un cont
_PAROLA_URL_GOL = re.compile(r"(?<![\w.:/%+-])([\w.+-]+:)[^\s/@:]+(@(?:(?=[\w-]*[A-Za-z])[\w-]+(?:\.[\w-]+)*|\d+(?:\.\d+)+))")
# adresa unui canal de la un furnizor: /live/<utilizator>/<parola>/<id>.ts (Components/HdsIptvClient.py)
_PAROLA_URL_CALE = re.compile(r"(?i)((?:://|%3a//)[^/\s]+/(?:live|movie|series|timeshifts?)/[^/\s]+/)[^/\s]+/")
# Adresele de flux IPTV: parola si jetonul (aici), apoi si utilizatorul din cale si din parametri (MSK0112A, mai jos).
_FLUX_CAPAT = r"[^/\s?#&)\]'\"<>,;:|]+"
_FLUX_CALE = re.compile(r"(?i)((?:://|%3a//)[^/\s]+/(?:live|movie|series|timeshifts?)/" + _FLUX_CAPAT + r"/)" + _FLUX_CAPAT)
# aceeasi cale fara schema si gazda, la inceput de rand sau dupa spatiu, ghilimele, paranteza, = , ; | (cererea
# "GET /live/<u>/<p>/101.ts" din jurnalul unui server, "/movie/<u>/<p>/5.mkv"): aici se cere si al treilea segment
# (id-ul), ca o cale obisnuita cu doua segmente (/live/stiri/azi.html) sa ramana cum e
# O cerere HTTP poate avea numai slash-ul final, fara id-ul programului.
_FLUX_CALE_FARA_SCHEMA = re.compile(r"(?im)((?:^|[\s\"'(\[=,;|])/(?:live|movie|series|timeshifts?)/" + _FLUX_CAPAT + r"/)" +
	_FLUX_CAPAT + r"(?=/[^/\s]|/[ \t]+HTTP/\d+(?:\.\d+)?(?:\s|$))")
_FLUX_CALE_CODAT = re.compile(r"(?i)(%3a%2f%2f(?:(?!%2f)[^\s/:])+(?:%2f(?:(?!%2f)[^\s/:])+)*?%2f(?:live|movie|series|timeshifts?)%2f"
	r"(?:(?!%2f)[^\s/:&|])+%2f)(?:(?!%2f)[^\s/:&|?#])+")
_FLUX_CONT = re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^/\s:@]+:)[^\s/]*@")
_FLUX_CONT_CODAT = re.compile(r"(?i)(%3a(?://|%2f%2f)(?:(?!%3a)[^/\s:@%]|%(?!3a)[0-9a-f]{2})+%3a)(?:(?!%2f)[^\s/@])*(%40|@)")
_FLUX_PARAMETRU = re.compile(r"(?i)([?&](?:password|passwd|pass|pwd|(?:[a-z0-9]+_)?token)=)[^&#;\s'\"<>)}\]|]*")
_FLUX_PARAMETRU_CODAT = re.compile(r"(?i)((?:%3f|%26)(?:password|passwd|pass|pwd|(?:[a-z0-9]+_)?token)%3d)"
	r"(?:(?!%26|%23|%3b)[^&#;\s'\"<>)}\]:|])*")
# MSK0112A (02.12.2026, AS350; masca PRL1 a lui Eduard din 24.11, hotararea coordonatorului): in adresele listelor IPTV
# numai PAROLA devine ***; utilizatorul, MAC-ul, e-mailul, gazda, portul si id-ul canalului raman (PRL1). Forma Xtream fara prefix (<gazda>/<utilizator>/<parola>/<id>) se recunoaste numai in
# referinta unui canal: schema codata http%3a// sau http%3a%2f%2f, cum o scrie enigma2 in buchete, in config.tv.lastservice si in op canal (":" e despartitorul
# campurilor referintei). O adresa obisnuita cu trei segmente si un numar la capat (http://site/a/b/123) ramane.
# PRL0412A: si extensiile de radio si de fisier media (config.radio.lastservice, buchetele de radio IPTV: /u/p/77.mp3)
_LISTA_ID = (r"\d+(?:\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|"
	r"wmv|3gp))?")
_LISTA_SEGMENT = r"[^/\s?#'\"<>]+"
# MSK0212A: bucla locala nu are cont. Referinta canalelor noastre, 127.0.0.1:8897/tv/<sursa>/<cheie>
# (Components/HdsIptvSurse.refCanal), iesea /tv/***/<cheie> cand cheia e numerica (id-ul Xtream): id-ul sursei ascuns.
_FARA_BUCLA_LOCALA = r"(?!(?:127\.0\.0\.1|localhost)(?:(?::|%3a)\d{1,5})?(?:/|%2f))"
_LISTA_REFERINTA = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*%3a//" + _FARA_BUCLA_LOCALA + _LISTA_SEGMENT + r"/" +
	_LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(/" + _LISTA_ID + r")(?=$|[\s\"'<>)\]|:,;&?#])")
_LISTA_SEGMENT_CODAT = r"(?:(?!%2f)[^\s/:?#&|\"'<>])+"
_LISTA_REFERINTA_CODAT = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*%3a%2f%2f" + _FARA_BUCLA_LOCALA + _LISTA_SEGMENT_CODAT + r"%2f" +
	_LISTA_SEGMENT_CODAT + r"%2f)" + _LISTA_SEGMENT_CODAT + r"(%2f" + _LISTA_ID + r")(?=$|[\s\"'<>)\]|:,;&?#%])")
# Contextul comenzii playerului identifica fluxul chiar daca URL-ul compact nu are extensie.
# In afara lui, o adresa obisnuita /a/b/123 nu dovedeste existenta unui cont.
_PLAYER_RAND = re.compile(r"(?im)^[^\r\n]*\bPlayerApp::processStart\b[^\r\n]*")
_PLAYER_SEGMENT = r'''[^/\s?#<>|]+'''
_PLAYER_SEGMENT_CODAT = r'''(?:(?!%2f|%3f|%23)[^\s"'<>|)\]])+'''
_PLAYER_GAZDA = r'''[^/\s?#"'<>|)]+'''
_PLAYER_CONT = re.compile(r"(?i)(\bhttps?(?::|%3a)//" + _FARA_BUCLA_LOCALA +
	_PLAYER_GAZDA + r"/(?:(?:live|movie|series|timeshifts?)/)?" +
	_PLAYER_SEGMENT + r"/)" + _PLAYER_SEGMENT + r"(/" + _LISTA_ID +
	r")(?=$|[\s\"'<>)\]|:,;&?#])")
_PLAYER_CONT_CODAT = re.compile(r"(?i)(\bhttps?%3a%2f%2f" + _FARA_BUCLA_LOCALA +
	_PLAYER_SEGMENT_CODAT + r"%2f(?:(?:live|movie|series|timeshifts?)%2f)?" +
	_PLAYER_SEGMENT_CODAT + r"%2f)" + _PLAYER_SEGMENT_CODAT + r"(%2f" + _LISTA_ID +
	r")(?=$|[\s\"'<>)\]|:,;&?#]|%3f|%23|%26)")


# Contractul fluxului cu jeton in cale; id-ul si numele canalului raman vizibile.
_JETON_IPTV_CALE = re.compile(r"(?i)(/iptv/)[^/\s?#&\"'<>|]+(?=/[^/\s?#&\"'<>|]+/index\.m3u8(?:$|[\s?#&\"'<>|):,;\]]))")
_JETON_IPTV_CALE_CODAT = re.compile(r"(?i)(%2fiptv%2f)(?:(?!%2f)[^/\s?#&\"'<>|])+(?=%2f(?:(?!%2f)[^/\s?#&\"'<>|])+%2findex\.m3u8(?:$|[\s?#&\"'<>|):,;\]]|%3f|%23|%26))")


def _mascheazaJetoaneCale(text):
	return _JETON_IPTV_CALE_CODAT.sub(r"\1***", _JETON_IPTV_CALE.sub(r"\1***", text))


def _mascheazaComandaPlayer(text):
	if "playerapp::processstart" not in text.lower():
		return text
	return _PLAYER_RAND.sub(lambda m: _PLAYER_CONT_CODAT.sub(r"\1***\2",
		_PLAYER_CONT.sub(r"\1***\2", m.group())), text)


# MSK0512A: randurile „hds-navigator: pagina: ...” (erorile JavaScript si console.* ale paginii, si in aplicatii: Netflix,
# YouTube TV, cu omul logat) pot purta jetoane ale aplicatiilor. Navigatorul scoate deja adresele (<adresa>) si
# pass*=; aici, numai in aceste randuri, dupa forma valorii: cheile Google (AIza + 35), jetoanele OAuth (ya29.,
# 1//0...) si orice sir opac de 32+ semne [A-Za-z0-9_+/=%-] cu litere si cifre devin ***. Raman: cuvintele, mesajele de
# eroare, numerele, numele fisierelor (si cele cu hash de build: main.<hash>.js), <adresa>. Cheile dupa nume (token=,
# "access_token": ..., Bearer) le ascund regulile obisnuite, pe tot textul.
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
	"""Jetoanele dupa forma din randurile hds-navigator: pagina: (vezi sus); restul textului ramane neatins."""
	if "hds-navigator: pagina:" not in text:
		return text
	return _RAND_NAVIGATOR.sub(lambda r: _OPAC_NAVIGATOR.sub(_opacNavigator, _JETON_NAVIGATOR.sub("***", r.group())), text)


# randurile cititoarelor (CCcam.cfg, newcamd.list): C:/N:/L: gazda port utilizator PAROLA, F: utilizator PAROLA,
# CWS = gazda port utilizator PAROLA; gazda, portul si utilizatorul raman
_PAROLA_LINIE = re.compile(r"(?m)^([ \t]*(?:[CNL]:|CWS[ \t]*=)[ \t]*\S+[ \t]+\S+[ \t]+\S+[ \t]+)\S+")
_PAROLA_PRIETEN = re.compile(r"(?m)^([ \t]*F:[ \t]*\S+[ \t]+)\S+")
# antetul HTTP cu parola (Basic) sau cu jetonul care tine loc de parola
_PAROLA_ANTET = re.compile(r"(?im)(\bauthorization[ \t]*[=:][ \t]*)\S.*$")
# fara niciunul dintre aceste semne textul nu are parola (jurnalul interfetei: cate un rand, mii pe minut)
_POATE_PAROLA = re.compile(r"(?im):\d*:\d*:\d*:\d*:\d*:\d*:|:[0-9A-FX]{32}:|pass|pwd|psk|parol|wep_key|@|%40|authoriz|/(?:live|movie|series|timeshifts?)/|^\s*(?:[cnlf]:|cws)|"
	r"%2f(?:live|movie|series|timeshifts?)%2f|[?&](?:user(?:name)?|usr|uname|login|(?:[a-z0-9]+_)?token)=|"
	r"(?:%3f|%26)(?:user(?:name)?|usr|uname|login|(?:[a-z0-9]+_)?token)%3d|"
	r"%3a//|%3a%2f%2f|"
	r"kennwort|mot de passe|contrase|wachtw|has[lł]o|heslo|jelsz|lozink|geslo|salasan|adgangskode|senord|parool|slapta|[şs]ifre|"
	r"senha|lykil|парол|κωδικ|كلمة")
# aceleasi cuvinte, fara cele englezesti si romanesti (pe care le prind expresiile de sus)
_POATE_PAROLA_LIMBI = re.compile(r"(?i)kennwort|mot de passe|contrase|wachtw|has[lł]o|heslo|jelsz|lozink|geslo|salasan|"
	r"adgangskode|senord|passord|parool|slapta|[şs]ifre|senha|lykil|парол|κωδικ|كلمة|passw")
# mascheazaParole lucreaza un text mare pe bucati de atatia octeti (randuri intregi)
_BUCATA_MASCA = 64 * 1024
# MSK0212B: de la atatia octeti (un jurnal intreg, un fisier) masca verifica sursele IPTV acum, fara rarirea pe ceas
_TEXT_MARE_SURSE = 16 * 1024


# O valoare opaca poate tine loc de parola indiferent de numele campului.
# Tiparul cauta valori, nu fragmente din chei precum "port" in "sport".
_VALOARE_OPACA = re.compile(r"(?<![a-zA-Z0-9_./%+~-])[a-zA-Z0-9_./%+~-]{20,}={0,2}(?![a-zA-Z0-9_./%+~=-])")
# Sarim si escaparile din afara sirurilor, fara a relua cautarea la fiecare ghilimea escapata.
_SIR_JSON_JETON = re.compile(r'\\.|"(?:[^"\\]|\\.)*"')
_DUPA_CHEIE_JSON = re.compile(r"[ \t\r\n]*:")
_DUPA_CHEIE_JETON = re.compile(r'''[ \t]*(?:=|["'][ \t\r\n]*:)''')


def _pareJeton(valoare):
	"""Forma JWT, hex sau sir opac cu alfabet mixt; fara presupuneri despre numele cheii."""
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
	# Base64 nu cere cifre sau un amestec anume de litere mici si mari.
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
	# Caile si numele obisnuite nu au simultan cifre, litere mici si mari.
	if not all(re.search(p, valoare) for p in (r"[a-z]", r"[A-Z]", r"[0-9]")):
		return False
	return len(set(valoare)) >= 12


def _contineJeton(valoare):
	"""Decodam si delimitatorii URL inainte de a cauta formele opace din interior."""
	from urllib.parse import unquote, unquote_plus
	# Pastram si vederea cu plus literal: base64 poate contine chiar acest semn.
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


_CHEIE_JETON = r"(?:[a-z0-9_.-]*(?:token|api[_-]?key|client[_-]?secret|access[_-]?key|private[_-]?key|secret[_-]?key|session[_-]?key|encryption[_-]?key)[a-z0-9_.-]*|(?:[a-z0-9_.-]*[._-])?(?:key|secret|pin[0-9]*|servicepin|setuppin|auth|authorization|cookie|jwt|cw[01]?|biss[0-9]*))"
_JETON_RAND = re.compile(r"(?im)^([ \t]*" + _CHEIE_JETON + r"[ \t]*[=:][ \t]*)\S.*$")
_JETON_VALOARE = re.compile(r"(?i)(?<![\w.-])(" + _CHEIE_JETON + r"[\"']?[ \t]*[=:][ \t]*)(?:(\")[^\"]*\"|(')[^']*'|[^\s,;&#\"'<>)}\]]+)")
# Aceleasi categorii PRL1 si in valorile XML; identitatile publice nu sunt selectate.
_VALOARE_XML_PRIVATA = re.compile(r"(?is)(<(?P<cheie_xml>" + _CHEIE_PAROLA + "|" + _CHEIE_JETON +
	r""")(?=[ \t\r\n>])(?:[^<>"']|"[^"]*"|'[^']*')*(?<!/)>)(.*?)(?=</(?P=cheie_xml)[ \t\r\n]*>|\Z)""")
_CW_DIAGNOSTIC = re.compile(r"(?i)(\bcw[01]?[ \t]*[=:][ \t]*)(?:[0-9a-f]{2}[ \t]*){8,32}(?![0-9a-f])")


# Cheile complete din settings apar si in JSON sau dupa un prefix de jurnal.
# Nu folosim forma valorii: un jeton scurt si o parola cu spatii sunt tot private.
_SETARE_CONFIG = re.compile(r'''(?<![\w.-])(config(?:\.[\w-]+)+)(["'])?([ \t]*[=:][ \t]*)("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\[[^\]\r\n]*\]|(?(2)[^,}\]\r\n]*|[^\r\n]*?(?=[,; \t]+["']?config\.|[\r\n]|$)))''', re.I)
_NUME_ACCES_CONFIG = re.compile(r"(?i)token|secret|password|passwd|passphrase|pwd|parol|credential|"
	r"(?:^|[_-])(?:pass|psk|pin[0-9]*|servicepin|setuppin|auth|cookie)(?:$|[_-])|"
	r"(?:api|access|private|public|session|des|wep|wpa|aes|ssh)[_-]?key|pin[0-9]*$")
_NUME_CHEIE_CONFIG = re.compile(_CHEIE_IN_CUVANT + r"key[0-9]*$", re.I)
# Alegeri si temporizari, nu valori de acces. Se verifica separat clasa reala,
# ca un ConfigPassword al unui plugin sa nu fie exceptat numai dupa nume.
_OPTIUNE_ACCES_CONFIG = re.compile(r"(?i)(?:active|enabled|enable|disabled|disable|timeout|interval|length|tries|retries|"
	r"visible|visibility|show|hide|save|remember|type|mode|url|port)$|^(?:store|use|has|is|ask|require|protect)(?:_|(?-i:[A-Z]))")
_API_COMPACTA_VALOARE = re.compile(r'''(?i)(?<![\w.-])([\w.-]+_api)(["']?[ \t]*[=:][ \t]*)("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^\s,;&#"'<>)}\]\[{]+)''')


@lru_cache(maxsize=4096)
def _numeSetarePrivata(cheie):
	parti = cheie.split(".")[1:]
	# Ultimul segment numeric identifica, de exemplu, servicepin.0.
	while parti and parti[-1].isdigit():
		parti.pop()
	if not parti:
		return False
	nume = parti[-1]
	if cheie == "config.plugins.YouTube.login":
		return False     # alegerea Da/Nu de autentificare a pluginului, nu numele contului
	if nume.lower() in ("storeservicepin", "storeservicepincancel"):
		return False
	if _OPTIUNE_ACCES_CONFIG.search(nume) or any(p.lower() == "retries" for p in parti):
		return False
	if _NUME_ACCES_CONFIG.search(nume):
		return True
	return bool(_NUME_CHEIE_CONFIG.search(nume) and nume.lower() != "hotkey")


def _elementSetare(cheie):
	"""Obiectul deja incarcat, fara citirea valorii si fara importuri de pluginuri."""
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
	# O alegere reala Da/Nu ramane publica si cand numele ei contine password sau token.
	# Textul literal True dintr-un ConfigPassword ramane insa o parola.
	if _tipSetareBooleana(cheie):
		return False
	return _numeSetarePrivata(cheie)


def _apiCompactaPrivata(cheie, valoare):
	"""Cheia compacta a furnizorului; un comutator Da/Nu ramane public."""
	if not cheie.lower().endswith("_api"):
		return False
	if _tipSetarePrivata(cheie):
		return True
	if _tipSetareBooleana(cheie):
		return False
	return str(valoare).strip().lower() not in ("true", "false")


def _mascheazaApiCompacta(m):
	cheie, separator, valoare = m.groups()
	if not _apiCompactaPrivata(cheie, valoare):
		return m.group()
	citat = valoare[:1] if valoare.startswith(('"', "'")) else ""
	return cheie + separator + citat + "***" + citat


def mascheazaSetariPrivate(text):
	"""Numai copia pentru echipa pierde valorile setarilor de acces; restul ramane identic."""
	if "config." not in text.lower():
		return text
	def inlocuieste(m):
		cheie, citat, separator, valoare = m.groups()
		separator = (citat or "") + separator
		if not (_setarePrivata(cheie) or _apiCompactaPrivata(cheie, valoare)):
			return m.group()
		ghilimea = valoare[:1] if valoare.startswith(('"', "'")) else ""
		if citat and not ghilimea:
			ghilimea = '"'      # si un PIN numeric lasa JSON-ul valid
		return cheie + separator + ghilimea + "***" + ghilimea
	return _SETARE_CONFIG.sub(inlocuieste, text)


def _setarePublica(m):
	setare = _SETARE_CONFIG.match(m.group().lstrip())
	return setare is not None and not _setarePrivata(setare.group(1))


_INCEPUT_VALOARE_CITATA = re.compile(r'''(?<![\w.-])([\w.-]+)["']?[ \t]*[=:][ \t]*(["'])''')
_CONTINUT_CITAT = re.compile(r"[^\r\n]+")


def _cheieAccesJsonPrivata(cheie):
	if cheie.lower().startswith("config."):
		return _setarePrivata(cheie)
	return _numeSetarePrivata("config." + cheie) or (not _OPTIUNE_ACCES_CONFIG.search(cheie) and _etichetaParola(cheie))


class MascaValoriJsonPrivate:
	"""Context lexical intre randuri: o cheie privata si intreaga ei valoare JSON."""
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
			# Cheile JSON sunt citate; un rand obisnuit fara context deschis ramane intact.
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
					# Un citat public JSON nu poate continua printr-un newline literal.
					# Un apostrof obisnuit din jurnal nu acopera cheia randului urmator.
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
	"""Context mic, pastrat intre randurile unei citiri. Ghilimelele escapate nu inchid valoarea."""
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
			# Cautarea sare direct intre ghilimele, fara expresii cu reluari pe valoarea lunga.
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


# MSK0512A: dupa cheile de jeton (key, pin, auth, cookie, secret, token, cw, biss...) un cuvant obisnuit nu e un secret:
# „Quick key: Menu > Settings”, „auth=none”, „pin: disabled” raman (o cheie, un PIN sau un jeton au cifre, semne sau sunt
# lungi). Un cuvant numai din literele a-f (cafebabe) poate fi un CW in hexa si se ascunde in continuare. Parolele
# (_PAROLA_VALOARE) nu au aceasta exceptie: o parola poate fi un cuvant.
_CUVANT_OBISNUIT = re.compile(r"[^\W\d_]{1,12}\Z")
_NUMAI_LITERE_HEXA = re.compile(r"[a-fA-F]+\Z")


def _valoareCuvant(valoare):
	v = valoare.strip().strip("\"'")
	return bool(_CUVANT_OBISNUIT.match(v)) and not _NUMAI_LITERE_HEXA.match(v)


def _steluteJetonPrivat(m):
	return m.group() if _valoareCuvant(m.group()[len(m.group(1)):]) else _steluteValoarePrivata(m)


def _steluteRandJeton(m):
	return m.group() if _valoareCuvant(m.group()[len(m.group(1)):]) else _steluteRandPrivat(m)


# UNI0212A (REV0212A D1, 02.12.2026): PRL1 si dupa FORMA valorii, oricare ar fi cheia (contul Disney+ avea "access" si
# "refresh", nume pe care regulile dupa cheie nu le stiu): un JWT (eyJ... a.b.c) devine ***. Un hash in hex (sha256,
# comiterile git), caile, referintele de canal, adresele MAC si numele obisnuite nu au aceasta forma si raman.
# MSM0512A (hotararea coordonatorului, Regula 0: se ascund numai parolele si MAC-urile portalurilor): sirurile base64
# lungi raman intregi (un fisier adus cu op comanda base64, o captura in base64), deci un jeton base64url fara cheie
# si fara forma de JWT nu se mai taie dupa forma; cheile private PEM se ascund aparte (_mascheazaCheiPrivate).
_JETON_FORMA = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}(?![A-Za-z0-9_=-])")
_LITERA_MICA, _LITERA_MARE, _CIFRA = re.compile(r"[a-z]"), re.compile(r"[A-Z]"), re.compile(r"[0-9]")
_NUME_IDENTITATE = r"(?:username|user|usr|uname|login|account|cont|utilizator|httpuser|email|e-mail|mac)"
_IDENTITATE_CHEIE = re.compile(_NUME_IDENTITATE, re.I)
_IDENTITATE_VALOARE = re.compile(r"(?i)(?:(?<![\w.-])|(?<=%26)|(?<=%3f)|(?<=%3b))"
	r"(?:config(?:\.[\w-]+)*\.)?" + _NUME_IDENTITATE + r'''["']?[ \t]*(?:[=:]|%3d)[ \t]*'''
	r'''("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|(?:(?!%26|%23|%3b|%3f)[^\s,;&#"'<>)}\]|])+)''')
_IDENTITATE_URL = re.compile(r"(?i)(?:://|%3a//|%3a%2f%2f)((?:(?!%2f|%3a)[^/\s:@])+)(?=:|%3a)")
_IDENTITATE_CALE = re.compile(r"(?i)(?:://|%3a//|%3a%2f%2f)(?:(?!%2f)[^/\s])+(?:/|%2f)"
	r"(?:(?:live|movie|series|timeshifts?|hls)(?:/|%2f))?"
	r"((?:(?!%2f)[^/\s?#\"'<>])+)(?=/(?:\*\*\*)/|%2f(?:\*\*\*)%2f)")


def _jetonDupaForma(m):
	v = m.group(0)
	if v.startswith("eyJ") and v.count(".") == 2:
		return "***"
	if _LITERA_MICA.search(v) and _LITERA_MARE.search(v) and _CIFRA.search(v):
		return "***"
	return v


def mascheazaJetoaneDupaForma(text):
	"""JWT si jetoanele lungi base64url devin ***, fara sa conteze numele cheii (PRL1 dupa forma valorii)."""
	if not text:
		return text
	if not _JETON_FORMA.search(text):
		return text
	# Forma opaca nu transforma identitatea explicita intr-un secret. Masca parolelor
	# si a campurilor de acces continua separat, inclusiv in aceleasi adrese.
	spanuri = [m.span(1) for expresie in (_IDENTITATE_VALOARE, _IDENTITATE_URL, _IDENTITATE_CALE)
		for m in expresie.finditer(text)]
	spanuri.extend(m.span(4) for m in _PARAMETRU_ACCES.finditer(text)
		if _IDENTITATE_CHEIE.fullmatch(unquote_plus(m.group(2))))
	identitati = []
	for inceput, sfarsit in spanuri:
		# Cautarea formei opace poate incepe chiar in octetii separatorului codat.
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
		return _jetonDupaForma(m)
	return _JETON_FORMA.sub(inlocuieste, text)


# Parametrii unei adrese pot avea nume camelCase, majuscule sau separatori codati.
# Alegerea se face dupa numele campului de acces, niciodata dupa forma unui cont.
_PARAMETRU_ACCES = re.compile(r"(?i)([?&;]|%3f|%26|%3b)((?:(?!%3d|%26|%3b|%23|%3f)[a-z0-9_.%+-])+)(=|%3d)"
	r"((?:(?!%26|%23|%3b)[^&#;\s\"'<>}|])*)")


def _parametruAcces(m):
	cheie = unquote_plus(m.group(2))
	if not (_numeSetarePrivata("config." + cheie) or _apiCompactaPrivata("config." + cheie, unquote_plus(m.group(4)))):
		return m.group()
	return m.group(1) + m.group(2) + m.group(3) + "***"


def mascheazaJetoane(text):
	"""Campurile de acces din diagnostic, inclusiv cele scurte, nu pleaca in clar."""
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


# fisierele de parole nu au o eticheta inaintea valorii: randul din /etc/shadow (nume:hash:zile:...) si cel din smbpasswd
# (nume:uid:LANMAN:NT:...), oriunde ar aparea (op citeste, op comanda)
# 9 campuri, hash-ul cu $ sau crypt de 13 semne: randurile din lamedb (a1b2:00c00000:0407:0001:1:0) nu au voie sa fie prinse
_PAROLA_SISTEM = re.compile(r"(?m)^([A-Za-z_][\w.-]*:)(?:\$[^:\s]+|[./0-9A-Za-z]{13})((?::\d*){7}[ \t]*\r?$)")
_PAROLA_SAMBA = re.compile(r"(?m)^([A-Za-z_][\w.-]*:\d+:)[0-9A-Fa-fX]{32}:[0-9A-Fa-fX]{32}(:)")


# MSK0112A (02.12.2026): JSON-ul paginilor de setari din web (/api/receiver-settings, /api/settings-opened), citit de
# echipa prin op comanda (wget 127.0.0.1/...) sau op citeste, avea parola in clar in "valoare_text" / "valoare" (cheile
# JSON nu spun parola). Dupa forma: un obiect JSON care e randul unei setari (are "fel") pierde "valoare", "valoare_text"
# si "gol" cand e parola sau PIN (fel "secret" sau "secret": true), cand setarea e privata dupa clasa si nume
# (_setarePrivata), cand e un text sub eticheta unei parole sau cand valoarea are forma unei chei in hex. Un rand Da/Nu
# sau o alegere nu se atinge; obiectul se rescrie numai cand se schimba ceva. Pe receptor si in web nimic nu se ascunde.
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
	"""O valoare JSON privata se ascunde intreaga, inclusiv un PIN numeric sau o lista."""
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
			# Citatele deschise au propriul context intre randuri. Un container taiat
			# ramane privat pana la sfarsitul textului, inclusiv dupa un newline.
			if text[inceput:inceput + 1] not in ("[", "{"):
				continue
			sfarsit = len(text)
		parti.extend((text[pozitie:inceput], '"***"'))
		pozitie = sfarsit
	if not parti:
		return text
	parti.append(text[pozitie:])
	return "".join(parti)


# PRL1: utilizatorii, MAC-urile si e-mailurile sunt publice, inclusiv in contexte de portal.
# Helperii de identificare MAC raman disponibili apelantilor existenti; nu decid ascunderea.
RETEA_PROPRIE = "/sys/class/net"
MAC_PROPRII_S = 60.0
# fara (?i) si cu cautarea ieftina intai: pe un jurnal de 1,4 MB de trei ori mai repede (masurat pe PC)
_HEXA = "[0-9A-Fa-f]"
_MAC_POATE = re.compile(":" + _HEXA + "{2}:" + _HEXA + "{2}:" + _HEXA + "{2}:" + _HEXA + "{2}:|-" + _HEXA + "{2}-" +
	_HEXA + "{2}-" + _HEXA + "{2}-" + _HEXA + "{2}-|%3[aA]" + _HEXA + "{2}%3[aA]")
# inainte: nimic hexa (in afara unui %XX: mac%3D00%3A1A...), nici un sir mai lung (8 grupe, IPv6); acelasi despartitor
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
# chCm contine comanda canalului: delimitarea istorica pana la &end= se pastreaza.
# Identitatile publice din comanda nu sunt secrete; parola/jetonul/cheia din ea raman ascunse.
_CHCM_CHEIE = re.compile(r'''(?i)(?:(?<![\w-])|(?<=%26)|(?<=%3f))chCm(?:["']?[ \t]*[=:][ \t]*["']?|%3d|%253d)''')
_CHCM_CAPAT = re.compile(r'''(?i)&end=|%26end%3d|%2526end%253d|chcm|[\s"'<>|]''')
_CHCM_SCURT = re.compile(r'''(?:(?!%26|%23)[^&#\s"'<>,;)}\]|])*''')
# Valorile codate ale parametrilor se ascund numai daca decodarea contine un secret PRL1.
# Un MAC, un utilizator, o adresa e-mail sau gazda codata raman publice; cheia secreta are prioritate.
# Semnele se iau in siruri (o bucla C, fara o stare de revenire pe fiecare semn: pe o valoare de 4 MB memoria si timpul
# raman mici), iar grupul se repeta numai la fiecare %XX; fiecare repetare cere semne dupa %XX, deci nu e ambigua, si
# nimic dupa valoare nu poate cadea (fara revenire). Cele mai scurte de 8 semne le lasa inlocuieste.
_PARAM_CODAT = re.compile(r'''(?:(?<==)|(?<=%3[dD])|(?<=%253[dD]))([A-Za-z0-9+/_-]+'''
	r'''(?:(?:%2[BbFf]|%25(?!2[36])[0-9A-Fa-f]{2})+[A-Za-z0-9+/_-]+)*(?:%2[BbFf]|%25(?!2[36])[0-9A-Fa-f]{2})*'''
	r'''(?:%3[dD]|=){0,2})''')
# o valoare mai lunga nu se decodeaza (un fisier intreg pus intr-un parametru): timpul ramane marginit
_PARAM_CODAT_MAX = 256 * 1024
_PARAM_CODAT_POATE = re.compile(r"(?:=|%3[dD]|%253[dD])[A-Za-z0-9+/_%-]{8}")
# cheia parametrului: dupa un semn care nu e al ei sau dupa un %XX (%26mac%3D: cheia e mac, nu 26mac)
_CHEIE_PARAM = re.compile(r"(?:^|(?<=[^A-Za-z0-9_.%-])|(?<=%[0-9A-Fa-f]{2}))([A-Za-z0-9_.-]{1,40})(?:=|%3[dD]|%253[dD])\Z")
# un text decodat din octeti oarecare (o suma, o aliniere gresita) are semne de control sau UTF-8 rupt: nu se mai cauta in el
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_B64_SEMNE = re.compile(r"[A-Za-z0-9+/_-]{8,}")
_B64_URMARE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/_-")
_SECRET_DECODAT = re.compile(r"(?i)mac|[:@-]|%3a|pass|pwd|psk|parol|token|key|secret|auth|chcode")
_SEMNE_PORTAL = ("stalker", "portal", "chcode", "load.php")
# gazda unei adrese de portal Stalker, inaintea lui /c/: cu un punct sau cu port (si scrisa http//, fara doua puncte)
_GAZDA_C = re.compile(r"(?:[\w-]\.[\w-]|:\d)[\w.:-]*\Z")
_ARE_ADRESA = re.compile(r"(?i)://|%3a//|%3a%2f%2f|\bhttps?//")
_LITERA = re.compile(r"[A-Za-z]")
_MAC_SPECIALE = frozenset(("000000000000", "ffffffffffff"))
_VECIN_MAC = 300
_macProprii = [frozenset(), -1e9]


def _cifreMac(text):
	"""Cele 12 cifre hexa mici ale unui MAC scris cu : - sau %3A ("" daca nu e un MAC)."""
	cifre = (text or "").strip().lower().replace("%3a", "").replace(":", "").replace("-", "")
	return cifre if len(cifre) == 12 and not cifre.strip("0123456789abcdef") else ""


def macuriProprii():
	"""MAC-urile placilor de retea ale receptorului (12 cifre hexa mici), din RETEA_PROPRIE/<placa>/address; citite la prima
	folosire si din nou cel mult o data la MAC_PROPRII_S secunde (un adaptor Wi-Fi pus pe USB dupa pornire)."""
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
	"""Un semn de portal IPTV intr-un text cu litere mici: stalker, portal, chcode, load.php sau <gazda>/c/."""
	if any(semn in mic for semn in _SEMNE_PORTAL):
		return True
	poz = mic.find("/c/")
	while poz >= 0:
		if _GAZDA_C.search(mic, max(0, poz - 80), poz):
			return True
		poz = mic.find("/c/", poz + 3)
	return False


def textDePortal(text):
	"""Textul are un semn de portal IPTV (regula 4 de mai sus); cautare ieftina, si pe un jurnal de cativa MB."""
	return _semnPortal((text or "").lower())


def _randul(text, inceput, sfarsit):
	"""Randul in care sta o potrivire, cel mult _VECIN_MAC semne de fiecare parte."""
	margine = max(0, inceput - _VECIN_MAC)
	i = text.rfind("\n", margine, inceput)
	j = text.find("\n", sfarsit, sfarsit + _VECIN_MAC)
	return text[i + 1 if i >= 0 else margine:j if j >= 0 else min(len(text), sfarsit + _VECIN_MAC)]


def _macDePortal(text, m, portal):
	"""Regulile 2-4 pentru MAC-ul potrivit de m. portal: textul intreg are un semn de portal (fara el niciun rand nu are)."""
	inceput_mac, sfarsit_mac = m.span()
	# cheia mac nu trece de capatul randului (dupa ea numai spatii si tab-uri)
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
	# randul intreg (nu o bucata dintr-un rand lung) fara litere in afara MAC-urilor (si a unui comentariu #)
	intreg = (i >= 0 or margine == 0) and (j >= 0 or sfarsit == len(text))
	return intreg and not _LITERA.search(_MAC.sub("", rand.split("#", 1)[0]))


def _decodari(valoare):
	"""MSK0512A: textele pe care le poate ascunde valoarea unui parametru: codarea o data ori de doua ori in adresa (%3A, %253A) si base64
	(standard sau pentru adrese), si dupa un prefix de cel mult 3 semne, cu sau fara =-urile de la capat, si taiata."""
	if len(valoare) > _PARAM_CODAT_MAX:
		return
	v = valoare
	if "%" in v:
		v = unquote(v)
		yield v
		if "%" in v:
			# codata de doua ori: textul, apoi (mai jos) si base64-ul scris asa (%252B, %253D)
			v = unquote(v)
			yield v
	v = v.rstrip("=")
	# numai cifre hexa si liniute (sume, identificatori, UUID): nu e base64 de text (masurat: pe un jurnal cu multe sume,
	# timpul ramane)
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
	"""Aceeasi politica PRL1 pentru continutul decodat, fara exceptii dupa forma MAC.
	rand_portal ramane in semnatura pentru apelantii existenti; portalul nu decide secretul.
	Helperii de mai jos nu decodeaza parametri si nu reapeleaza aceasta functie."""
	proba = cheie + "=" + decodat
	if _PAROLA_VALOARE.search(proba) or _JETON_VALOARE.search(proba) or _VALOARE_XML_PRIVATA.search(decodat):
		return True
	return (_mascheazaDupaRand(decodat) != decodat or _parolaSurse(decodat) != decodat or
		mascheazaJetoaneDupaForma(decodat) != decodat or _mascheazaCheiPrivate(decodat) != decodat or
		_mascheazaComandaPlayer(decodat) != decodat or _mascheazaJetoaneCale(decodat) != decodat)


def _mascheazaChCm(text):
	"""Comanda chCm se ascunde numai daca valoarea clara ori decodata contine un secret PRL1."""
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
			valoare = text[inceput:sfarsit]
			if not (_codatCuSecret("", valoare, None) or any(
					_codatCuSecret("", d, None) for d in _decodari(valoare))):
				continue
			parti.append(text[poz:inceput])
			parti.append("***")
			poz = sfarsit
	if not parti:
		return text
	parti.append(text[poz:])
	return "".join(parti)


def _mascheazaParametriCodati(text):
	"""MSK0512A: chCm=*** dupa cheie; dupa forma, valorile codate ale parametrilor care ascund un secret (vezi sus)."""
	if "chcm" in text.lower():
		text = _mascheazaChCm(text)
	if not _PARAM_CODAT_POATE.search(text):
		return text

	def inlocuieste(m):
		if len(m.group(1)) < 8:
			return m.group(0)
		# „=” urmat de alte semne base64 nu e capatul unei valori (a=QUJD=QUJD=...), ci un despartitor: nu se decodeaza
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
	"""Compatibilitate pentru apelantii vechi: MAC-ul ramane vizibil indiferent de portal.
	Numai parolele, PIN-urile, jetoanele si cheile se ascund; forma unui MAC nu scuteste
	o valoare secreta. Valorile codate trec in continuare prin verificarea secretelor."""
	if not text:
		return text or ""
	return _mascheazaParametriCodati(text) if codate else text


# MSM0512A: o cheie privata dintr-un bloc PEM (-----BEGIN ... PRIVATE KEY----- ... -----END ... PRIVATE KEY-----) nu
# pleaca: fiecare rand al ei devine *** (randurile raman, ca la masca pe bucati si la citirea pe randuri); un bloc taiat,
# fara END, pana la capatul textului; si scrisa intr-un sir (JSON, Python) cu \n. Certificatele (publice) raman.
_PEM_BLOC = re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[ \t]*\r?\n)(.*?)(?=-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S)
_PEM_BLOC_SCRIS = re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----(?:\\r)?\\n)(.*?)"
	r"(?=(?:\\r)?\\n-----END [A-Z0-9 ]*PRIVATE KEY-----|[\"'\r\n]|\Z)", re.S)
_RAND_PLIN = re.compile(r"[^\r\n]+")


def _mascheazaCheiPrivate(text):
	"""Corpul cheilor private PEM devine *** (rand cu rand); restul textului ramane."""
	if "PRIVATE KEY-----" not in text:
		return text
	text = _PEM_BLOC_SCRIS.sub(lambda m: m.group(1) + ("***" if m.group(2) else ""), text)
	return _PEM_BLOC.sub(lambda m: m.group(1) + _RAND_PLIN.sub("***", m.group(2)), text)


_MENIU_XML = re.compile(r'''<menu\b(?:[^<>"']|"[^"]*"|'[^']*')*>''', re.I)
_ID_MENIU_XML = re.compile(r'''(?<![\w:.-])key\s*=\s*(?:"[A-Za-z0-9_.-]+"|'[A-Za-z0-9_.-]+')''')


def mascheazaParole(text):
	"""Atributul public key al meniului XML nu este o cheie de acces."""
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


def _mascheazaParole(text):
	"""Iesirea spre echipa: parolele, PIN-urile, cheile si jetoanele devin ***; tot restul
	textului ramane cum e. Scoasa din 0.7.8 (REGULA 0) si pusa la loc in 0.8.0: Eduard, 24.11.2026 11:39 („e greseala la
	ultimele doua versiuni”), dupa analiza lui el bandido (LegitFTA 28717 post-110339). Pe televizor si in web parolele
	raman in clar; aici trece numai ce pleaca de pe receptor si jurnalul interfetei de pe disc.
	Utilizatorii, MAC-urile si e-mailurile raman vizibile (PRL1).
	Un text mare (un jurnal de 1,4 MB: ~10 s pe un SF8008 ocupat) se lucreaza pe bucati de randuri intregi
	(_BUCATA_MASCA), ca lacatul global Python sa fie lasat intre bucati si firul interfetei sa nu stea; rezultatul e
	acelasi ca pe tot textul odata (valorile citate sunt curatate inaintea impartirii)."""
	if not text:
		return ""
	text = _mascheazaJetoaneCale(text)
	text = _mascheazaComandaPlayer(text)
	text = _mascheazaNavigator(text)
	# MSM0512A: inaintea impartirii pe bucati (un bloc PEM poate trece peste marginea unei bucati)
	text = _mascheazaCheiPrivate(text)
	text = _VALOARE_XML_PRIVATA.sub(lambda m: m.group(1) + "***", text)
	if len(text) >= _TEXT_MARE_SURSE:
		# MSK0212B: un jurnal intreg (jurnalele testerilor, op jurnal) vede si sursa adaugata acum o clipa
		verificaSurseAcum()
	# randurile de setari din JSON-ul paginilor web (citit prin op comanda sau op citeste)
	text = _mascheazaRanduriJson(text)
	text = _mascheazaAccesJson(text)
	# Intai valorile citate: regulile pe rand nu trebuie sa le piarda ghilimeaua deschisa.
	text = MascaValoriCitate().aplica(text)
	if len(text) <= _BUCATA_MASCA:
		# MSK0212A: inaintea portii _POATE_PAROLA (un rand http://gazda/u/p/1.ts nu are niciun semn al ei) si a regulilor
		# vechi de adrese (o parola cu @ : = nu se rupe in ele)
		text = mascheazaMac(text)
		text = _parolaSurse(text)
		text = mascheazaConturi(text)
		text = mascheazaJetoane(text)
		if not _POATE_PAROLA.search(text):
			return text
		text = _mascheazaDupaRand(_PAROLA_RAND.sub(_steluteRandPrivat, text))
		return _parolaLimbi(text) if _POATE_PAROLA_LIMBI.search(text) else text
	# MSM0512A: semnul de portal se cauta o data, in tot textul (adresa portalului poate sta in alta bucata decat MAC-urile)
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
			# o valoare intre ghilimele deschisa aici se inchide in bucata urmatoare: le lucram impreuna
			capat = sfarsit + _BUCATA_MASCA
		bucati.append(bucata)
		inceput = sfarsit
	# ca pe tot textul: etichetele traduse se cauta in toate randurile daca apare un cuvant al lor oriunde
	if limbi:
		bucati = [_parolaLimbi(b) for b in bucati]
	return "".join(bucati)


def _valoareDeschisa(bucata):
	context = MascaValoriCitate()
	context.aplica(bucata)
	return bool(context.ghilimea)


def _mascheazaDupaRand(text):
	"""Expresiile de dupa _PAROLA_RAND, in aceeasi ordine."""
	text = _PAROLA_VALOARE.sub(_steluteValoarePrivata, text)
	text = _PAROLA_OPTIUNE.sub(r"\1***", text)
	text = _PAROLA_URL.sub(r"\1***\2", text)
	text = _PAROLA_URL_CODAT.sub(r"\1***\2", text)
	text = _PAROLA_URL_GOL.sub(r"\1***\2", text)
	text = _PAROLA_URL_CALE.sub(r"\1***/", text)
	text = _FLUX_CALE.sub(r"\1***", text)
	text = _FLUX_CALE_FARA_SCHEMA.sub(r"\1***", text)
	text = _FLUX_CALE_CODAT.sub(r"\1***", text)
	text = _FLUX_CONT.sub(r"\1***@", text)
	text = _FLUX_CONT_CODAT.sub(r"\1***\2", text)
	text = _FLUX_PARAMETRU.sub(r"\1***", text)
	text = _FLUX_PARAMETRU_CODAT.sub(r"\1***", text)
	text = _PAROLA_LINIE.sub(r"\1***", text)
	text = _PAROLA_PRIETEN.sub(r"\1***", text)
	text = _PAROLA_ANTET.sub(r"\1***", text)
	text = _PAROLA_SISTEM.sub(r"\1***\2", text)
	text = _PAROLA_SAMBA.sub(r"\1***\2", text)
	return _parolaDinListe(text)


def _parolaDinListe(text):
	"""MSK0112A: parola din adresa Xtream fara prefix a unui canal (vezi _LISTA_REFERINTA); utilizatorul ramane."""
	text = _LISTA_REFERINTA.sub(r"\1***\2", text)
	return _LISTA_REFERINTA_CODAT.sub(r"\1***\2", text)


def mascheazaAdreseListe(text):
	"""Numai adresele listelor IPTV: parola din cale si din parametri devine ***, restul textului ramane neatins
	(curatarea copiilor de pe PC ale raspunsurilor asistentei, R/MSK0112A/curata_sesiuni.py)."""
	if not text:
		return text or ""
	for expresie, inlocuire in ((_PAROLA_URL_CALE, r"\1***/"), (_FLUX_CALE, r"\1***"), (_FLUX_CALE_FARA_SCHEMA, r"\1***"),
			(_FLUX_CALE_CODAT, r"\1***"), (_FLUX_PARAMETRU, r"\1***"), (_FLUX_PARAMETRU_CODAT, r"\1***")):
		text = expresie.sub(inlocuire, text)
	return _parolaDinListe(text)


# MSK0212A (02.12.2026): o adresa Xtream fara prefix in afara unei referinte de canal (jurnalul unui player dupa
# redirectionarea serverului: http://gazda:8080/<u>/<p>/123.ts; jurnalul unui server de pe receptor: GET /<u>/<p>/1.ts)
# nu se deosebeste dupa forma de o adresa obisnuita (http://site/a/b/123). Masca citeste la cerere sursele IPTV din
# setarile receptorului si ascunde NUMAI parola:
# - din <gazda>[:port]/<u>/<p>/<id> cand gazda e a unei surse (orice port: serverul redirectioneaza si pe alt port);
# - din /<u>/<p>/<id>, cu sau fara gazda, cand (u, p) e exact perechea unui cont, bruta sau codata ca in adresa.
# Sursele: surse.json (Components/HdsIptvSurse: M3U, gazda listei si contul din get.php; Xtream, server, baza,
# utilizator si parola; Stalker, portal si baza; nu lista demo) si buchetele cu fluxuri, numai randurile care au ele
# insele forma unui cont (gazda/u/p/id, /live|movie|series|timeshift/u/p/, username= si password=, u:p@gazda). Nu se
# citesc: Legal Online TV (canale gratuite, fara conturi), buchetele IPTV ale imaginii si bucla locala
# (127.0.0.1:8897/tv/<sursa>/<cheie> nu are cont). Utilizatorul, gazda, portul si id-ul raman.
# Lista sta in memorie (un instantaneu inlocuit dintr-o singura atribuire). Semnatura fisierelor (stat) se verifica cel
# mult o data la VERIFICARE_SURSE_S secunde (jurnalul interfetei si op citeste cheama masca pe randuri) si lista se reface
# numai cand semnatura s-a schimbat; un buchet neschimbat nu se mai citeste. Un fisier care nu se poate citi pastreaza ce
# se stia din el. Nimic din lista nu se scrie in jurnal.
# MSK0212B (02.12.2026), formele ramase dupa MSK0212A:
# - dupa id poate urma orice cale (HLS: /u/p/123/index.m3u8 si bucatile lui, cu sau fara extensie), la gazda unei surse
#   si la perechea exacta; la gazda sursei, /hlsr/<jeton>/u/p/123/... si /hls/<jeton>/...: jetonul e tot o data de acces
#   (in /hlsr/ mereu, in /hls/ numai cand are forma unui jeton: >= 16 semne, cu litere si cifre); fara gazda, jetonul
#   /hlsr/ numai cand contul de dupa el e al unei perechi;
# - calea din fata contului (serverul pus cu o cale: http://gazda/xtream/u/p/123): din server/baza, din adresa get.php si
#   din buchete (4+ segmente, numai cand acelasi <gazda>/<cale>/<u>/<p> are cel putin PRAG_CONT_IN_CALE id-uri);
# - listele M3U fara cont in adresa (de pe stick sau dintr-o adresa simpla): canalele lor (canale-<sursa>.json), cu
#   acelasi prag de id-uri pe cont (o lista gratuita cu cateva canale gazda/a/b/1.m3u8 nu face din gazda o sursa);
# - parola cu / sau spatiu, tiparita decodata (/u/pa rola/1.ts, si dupa /hlsr/<jeton>/): cautata intocmai; parola cu +
#   in loc de spatiu;
# - gazda IPv6 in paranteze ([2001:db8::1]:8080/u/p/1);
# - dupa forma lor (si fara gazda sau cont cunoscut), segmentele HLS ale panourilor Xtream: /hls/<u>/<p>/<id>/<md5>/...,
#   /hlsr/<jeton>/<u>/<p>/<id>/..., /hls/<md5>/<id>_<n>.ts; /timeshifts/<u>/<p>/ ca /timeshift/; id-ul si cu .ch;
# - perechile cauta toate tripletele (si cele care se suprapun: /cale/u/123456/789.ts cu parola numerica);
# - generatia listei (generatieSurse) intra in cheia cache-urilor pe rand (captura, jurnalul interfetei);
# - verificaSurseAcum: fara rarire, la inceputul fiecarei operatii a asistentei (si op captura) si la textele mari.
DOSAR_BUCHETE = "/etc/enigma2"
SURSE_IPTV = "/etc/enigma2/hds_iptv/surse.json"
VERIFICARE_SURSE_S = 2.0
# un cont ghicit numai din cale (forma adanca din buchete, canalele unei liste) se ia de la atatea id-uri: un cont Xtream are
# zeci sau mii de canale, o lista gratuita rar are trei canale care difera numai prin numarul de la capat (/tv/ro/digi/4, /5)
PRAG_CONT_IN_CALE = 3
_ceasSurse = time.monotonic
_FELURI_CU_CONT = ("m3u", "xtream", "stalker")
_CAMPURI_GAZDA = ("adresa", "server", "baza", "portal")
_BUCHETE_FARA_CONTURI = ("userbouquet.hdsiptv.", "subbouquet.hdsiptv_", "userbouquet.legal_online_tv.")
_GAZDE_LOCALE = frozenset(("127.0.0.1", "localhost", "::1", "0.0.0.0"))
_CAI_CONT = ("live", "movie", "series", "timeshift", "timeshifts")
_CAI_LISTA = ("playlist", "get", "m3u")
_PRIMELE_CONT = frozenset(_CAI_CONT + _CAI_LISTA)
# MSK0212B: cuvintele dintre gazda sursei si cont (si /hls/<u>/<p>/<id>, /catchup/<u>/<p>/<id>/...)
_CUVINTE_CONT = _CAI_CONT + ("catchup", "hls")
# dupa /hls/<segment>/: <p>/<id> la capat sau inaintea unei cai (segmentul era utilizatorul, nu un jeton)
_DUPA_UTILIZATOR = re.compile(r"[^/\s]+/\d+(?:\.[A-Za-z0-9]+)?(?:[/?#]|\Z)")
_NUME_CONT = ("username", "user", "usr", "uname", "login")
_NUME_PAROLA = ("password", "pass", "passwd", "pwd")
_FLUX_BUCHET = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*)%3a(//|%2f%2f)([^\s:]+)")
_DOUA_PUNCTE_CODAT = re.compile(r"(?i)%3a")
_ID_CONT = re.compile(_LISTA_ID + r"\Z", re.I)
_HEX_MARE = re.compile(r"%[0-9A-F]{2}")
# MSK0212B: dupa id si o cale (HLS)
_CAPAT_CONT = r"(?=$|[\s\"'<>)\]|:,;&?#/])"
# segmentul parolei poate fi larg (orice in afara de / si spatiu): potrivirea cu perechea e exacta. Numai inceputul
# tripletului se consuma, ca si tripletele suprapuse sa fie incercate.
_CALE_CONT = re.compile(r"/(?=([^/\s]+)/([^/\s]+)/" + _LISTA_ID + _CAPAT_CONT + r")", re.I)
_CALE_CONT_TAIATA = re.compile(r"/([^/\s]+)/([^/\s]+)(?=\r?$)", re.M)
_HLSR_INAINTE = re.compile(r"(?i)/hlsr/(" + _LISTA_SEGMENT + r")/\Z")
# adresa unui canal in canale-<sursa>.json: un sir JSON intreg care incepe cu schema (cautarea porneste de la ghilimele, nu
# de la fiecare litera din 3 MB)
_ADRESA_JSON = re.compile(r"\"([A-Za-z][A-Za-z0-9+.-]{0,15}://[^\"\\\s]+)")
_ID_SURSA = re.compile(r"[0-9A-Za-z_-]{1,64}\Z")
_ARE_CIFRA = re.compile(r"\d")
# segmentele HLS ale panourilor Xtream, dupa forma lor (si fara gazda sau cont cunoscut): /hls/<u>/<p>/<id>/<md5>/<id>_<n>.ts,
# /hlsr/<jeton>/<u>/<p>/<id>/<n>/... (si reluarea /<inceput>/<sfarsit>/index.m3u8), /hls/<md5>/<id>_<n>.ts
_HLS_XTREAM = re.compile(r"(?i)(/hls/" + _LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(/\d+/)[0-9a-f]{32}(?=/)")
_HLSR_XTREAM = re.compile(r"(?i)(/hlsr/)" + _LISTA_SEGMENT + r"(/" + _LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(/\d+/)")
_HLS_JETON_SEGMENT = re.compile(r"(?i)(/hls/)[0-9a-f]{32}(/\d+_\d+\.ts)")
_ARE_LITERA = re.compile(r"[A-Za-z]")
# bucata de adresa de la o gazda: pana la spatiu, ghilimele sau < > (toate sunt si capat in _CAPAT_CONT)
_CAPAT_BUCATA = re.compile(r"[^\s\"'<>]*")
_GOL_SURSE = (frozenset(), frozenset(), frozenset(), ())
_GOL_FLUXURI = (frozenset(), frozenset(), frozenset())
_lacat_surse = threading.Lock()
_lista_surse = None
_surse_verificat_la = None
_generatii = count(1)


class _ListaSurse(object):
	"""Instantaneul surselor: gazdele, perechile (u, p) (decodate si asa cum stau in adresa), caile din fata contului,
	formele utilizatorilor pentru cautarea rapida, parolele cautate intocmai, semnatura fisierelor, ce s-a gasit in
	fiecare buchet si in fiecare fisier de canale (refolosit cat nu se schimba) si generatia (creste numai cand gazdele,
	perechile sau caile chiar se schimba)."""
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
		# cele mai lungi intai (xtream/live inaintea lui xtream)
		self.cai = tuple(sorted(cai, key=lambda c: (-len(c), c)))
		forme, literale = set(), []
		for u, p in self.perechi:
			codat = quote(u, safe="")
			forme.update((u, codat, _HEX_MARE.sub(lambda m: m.group().lower(), codat), quote_plus(u, safe="")))
			if "/" in p or any(c.isspace() for c in p):
				# expresia incepe cu textul cautat (cautare rapida pe 2 MB); jetonul /hlsr/ din fata il ia _ascundeTriplete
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
	"""MSK0212B: calea din fata contului (http://gazda/xtream -> xtream; cu fara_fisier, .../panou/get.php -> panou)."""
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
	"""(gazda, perechile scrise (u:p@gazda, username= si password=), perechile din cale, calea din fata contului, adanca)
	dintr-o adresa de lista sau de flux; perechile si asa cum sunt scrise, si decodate. Adanca: forma cu 4+ segmente fara
	cuvant cunoscut (<cale>/<u>/<p>/<id>), care cere PRAG_CONT_IN_CALE id-uri pe acelasi cont (vezi _strangeConturi)."""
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
	"""(gazdele, perechile, caile) din adresele fluxurilor (buchete, canalele unei liste). Canalele aceluiasi cont difera
	numai prin id: un singur rand pe <gazda>/<cale>/<u>/<p> se analizeaza (un buchet de 20000). Un cont din cale se ia
	cand are cel putin `prag` id-uri (forma adanca: PRAG_CONT_IN_CALE); cel scris in adresa (u:p@, password=) se ia indata."""
	gazde, perechi, cai = set(), set(), set()
	vazute = {}
	for adresa in adrese:
		fara = adresa
		# adresa simpla (aproape toate canalele unei liste Xtream): direct la coada; altfel fara fragment (#User-Agent=...
		# dupa id, in buchetele enigma2), fara antetele de dupa | (adresa|User-Agent=...) si fara interogare; @ conteaza
		# numai in gazda (o parola poate avea @ in cale)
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
	"""(gazdele, perechile, caile, sursele M3U fara cont in adresa) din surse.json; fara fisier, nimic; un fisier care nu se
	poate citi pastreaza ce era."""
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
	"""(gazdele, perechile, caile) din randurile unui buchet care au forma unui cont; restul fluxurilor nu se iau."""
	with open(cale, "rb") as f:
		date = f.read()
	if b"%3a" not in date and b"%3A" not in date:
		return _GOL_FLUXURI

	def adrese():
		for m in _FLUX_BUCHET.finditer(date.decode("utf-8", "replace")):
			# referinta scrisa de enigma2 (numai ":" codat) sau adresa codata intreaga (http%3A%2F%2F..., ca la 5002)
			rest = unquote(m.group(3)) if m.group(2) != "//" else _DOUA_PUNCTE_CODAT.sub(":", m.group(3))
			yield m.group(1) + "://" + rest
	return _strangeConturi(adrese(), 1)


def _caleCanale(sursa):
	return os.path.join(os.path.dirname(SURSE_IPTV), "canale-%s.json" % sursa)


def _dinCanale(cale):
	"""MSK0212B: (gazdele, perechile, caile) din canalele unei liste M3U fara cont in adresa (canale-<sursa>.json, randuri
	[cheie, nume, grupa, adresa]); adresele se cauta in octeti, fara json.loads pe 30000 de canale; PRAG_CONT_IN_CALE id-uri
	pe cont."""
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
	"""{cale: (cheie stat, gazde, perechi, cai)}: un fisier neschimbat nu se mai citeste; unul care nu se poate citi
	pastreaza ce se stia din el."""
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
	# starile se iau INAINTEA citirii (surse.json, buchetele, apoi fisierele de canale): o scriere facuta intre stat si
	# citire schimba semnatura la verificarea urmatoare, deci nu ramane nevazuta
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
	"""Instantaneul de acum; semnatura se verifica dupa VERIFICARE_SURSE_S secunde (si cand ceasul pare dat inapoi). Cu
	fortat (verificaSurseAcum), acum, chiar daca alt fir tocmai a verificat (poate inaintea unei scrieri)."""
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
			# masca nu se opreste niciodata din cauza listei: ramane ce se stia
			lista = lista if lista is not None else _ListaSurse()
		_surse_verificat_la = acum
	return lista


def generatieSurse():
	"""MSK0212B: generatia listei surselor IPTV (pentru cheia cache-urilor pe rand: captura, jurnalul interfetei); creste
	numai cand gazdele, perechile sau caile se schimba, nu la fiecare buchet salvat."""
	return _listaSurse().generatie


def verificaSurseAcum():
	"""MSK0212B: semnatura surselor verificata acum, fara rarirea pe ceas (inceputul unei operatii a asistentei, un
	text mare): ce pleaca spre echipa vede si sursa adaugata acum o clipa."""
	return _listaSurse(fortat=True)


@lru_cache(maxsize=64)
def _expresiiGazde(gazde, cai):
	"""(forma contului, forma jetonului HLS) pentru gazdele de fata (IPv6 intre paranteze) si caile din fata contului."""
	alternative = "|".join(r"\[" + re.escape(g) + r"\]" if ":" in g else re.escape(g) for g in gazde)
	cap = r"(?<![\w.-])(?:" + alternative + r")(?:(?::|%3a)\d{1,5})?/"
	if cai:
		cap += r"(?:(?:" + "|".join(re.escape(c) for c in cai) + r")/)?"
	cont = re.compile(r"(?i)(?P<cap>" + cap + r"(?:hlsr?/" + _LISTA_SEGMENT + r"/)?(?:(?:" + "|".join(_CUVINTE_CONT) +
		r")/)?" + _LISTA_SEGMENT + r"/)" + _LISTA_SEGMENT + r"(?P<id>/" + _LISTA_ID + r")" + _CAPAT_CONT)
	jeton = re.compile(r"(?i)(?P<cap>" + cap + r")(?P<hls>hlsr?/)(?P<jeton>" + _LISTA_SEGMENT + r")(?=/(?P<rest>[^\s\"'<>]*))")
	return cont, jeton


def _ascundeJetonHls(m):
	"""/hlsr/<jeton>/: mereu; /hls/<jeton>/: cand are forma unui jeton si nu e utilizatorul din /hls/<u>/<p>/<id>."""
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
	"""Parola fiecarui triplet /<u>/<p>/<id> cu (u, p) exact al unui cont, si jetonul /hlsr/ din fata lui."""
	forme, perechi = lista.forme, lista.perechi
	for expresie in (_CALE_CONT, _CALE_CONT_TAIATA):
		text = _ascundeTriplete(text, (m for m in expresie.finditer(text)
			if m.group(1) in forme and _perecheCunoscuta(m.group(1), m.group(2), perechi)), 2)
	return text


def _ascundeTriplete(text, potriviri, grupa):
	"""Grupa parolei din fiecare potrivire devine ***, si jetonul /hlsr/<jeton>/ chiar din fata tripletului."""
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
	"""MSK0212A si MSK0212B: parola (si jetonul HLS) din caile conturilor surselor IPTV (vezi sus). Ordinea: parolele cu /
	sau spatiu intocmai (formele le-ar rupe), perechile exacte, apoi gazdele surselor."""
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
	"""Formele gazdelor incercate numai unde apare o gazda a unei surse (str.find pe textul cu litere mici), pe bucata de
	adresa care incepe acolo: o expresie (?i) cu gazdele la inceput, plimbata pe 2 MB, costa de cateva ori mai mult. Cand
	litere mici schimba lungimea textului (cateva litere Unicode), pozitiile nu se potrivesc: expresiile pe tot textul."""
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
		# ca (?<![\w.-]) din expresie: o gazda care doar se termina la fel nu e a sursei. Gazdele dintr-o bucata deja
		# cercetata le-au incercat expresiile pe bucata ei (aceleasi pozitii, acelasi context in fata).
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
	"""Eticheta tradusa a unei parole (ecranele in alte limbi: Passwort, Mot de passe, Haslo ...)."""
	randuri = []
	for rand in text.split("\n"):
		m = _ATRIBUIRE.match(rand)
		# o cale (mainmenu/password_setup.png, intr-o lista de fisiere) nu e eticheta unei parole
		# In JSON cheia privata a fost mascata separat; celelalte campuri raman.
		if m and not rand.lstrip().startswith(("{", "[")) and not _tipSetareBooleana(m.group(1).strip()) and "/" not in m.group(1) and _PAROLA_LIMBI.search("".join(c for c in unicodedata.normalize("NFKD", m.group(1))
				if not unicodedata.combining(c))):
			rand = m.group(1) + m.group(2) + "***" + ("\r" if rand.endswith("\r") else "")
		randuri.append(rand)
	text = "\n".join(randuri)
	return text


RANDURI_LISTA = 40          # cate randuri dintr-o lista (in jurul celui ales)
TEXT_ECRAN_MAX = 4 * 1024 * 1024

_REFERINTA = re.compile(r"^\d+:\d+:[0-9A-Fa-f]+:")
# numele interne din randurile meniurilor (entryID, greutatea): litere mici, cifre, _ . -, fara spatii
_ID_INTERN = re.compile(r"^[a-z0-9_.-]+$")
# o versiune sau o adresa scrisa cu puncte (0.7.6, 0.8.0a5, 1.2-r3, 192.168.1.20) seamana cu un nume intern, dar e valoarea
# randului (Actualizare software in poloneza: "Zainstalowana wersja | 0.7.6"; AS51, asistenta 522833): ramane in raspuns
_VALOARE_CU_PUNCTE = re.compile(r"^\d+(?:\.\d+)+(?:[a-z][a-z0-9.+~-]*|-r\d+)?$")
# atributele cu numele unui rand facut dintr-un obiect
_ATRIBUTE_TEXT = ("titlu", "nume", "text", "name", "title", "eticheta")


def _jurnal(text):
	print("[HdsAsistentaControl] %s" % text)


def N_(text):
	"""Marcaj pentru catalog; traducerea se face cand mesajul este afisat."""
	return text


TEXT_OPRESTE_INTERFATA = N_("Oprește asistența de la distanță înainte să deschizi interfața web a modulului. "
	"O poți porni din nou după ce închizi pagina.")


def asistentaActiva():
	"""Cat poate pleca ceva spre echipa. Dupa Oprește (SE_OPRESTE) nu mai pleaca nimic: un raspuns facut dupa oprire se
	arunca (HdsAsistenta.Sesiune._trimite_raspuns si _ceruta_raspuns), deci omul poate scrie parola imediat, fara sa
	astepte cererea serverului care se mai incheie."""
	from Components import HdsAsistenta
	sesiune = HdsAsistenta.sesiune()
	return sesiune is not None and sesiune.activa()


def _sesiuneInterfata():
	"""Sesiunea enigma2 pentru campurile care nu-si stiu ecranul (Input fara hdsSession, ConfigPassword in afara
	unei liste): mesajul trebuie sa apara, nu doar tasta sa fie oprita."""
	try:
		from Screens.HdsAsistentaSemn import _session
		return _session()
	except Exception:
		return None


def cereOprirePentruSecret(session=None):
	"""Asistenta nu opreste lucrul omului si nu ascunde campuri."""
	return False


_CONT = re.compile(r"(?i)(?:^|[._\s-])(?:user(?:name)?|usr|uname|login|utilizator)(?:[0-9]*$|[._\s-])|nume\s+de\s+utilizator")
# Etichetele ecranelor sunt traduse: parola si numele de utilizator in limbile imaginii (dupa scoaterea diacriticelor),
# si cheile lipite fara despartitor (httpuser, httppwd din sectiunea [webif] a modulelor de acces).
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
	"""Parola (si, cu cont=True, numele de utilizator) dupa o eticheta in orice limba a imaginii."""
	text = "".join(c for c in unicodedata.normalize("NFKD", eticheta) if not unicodedata.combining(c))
	if _PAROLA_LIMBI.search(text):
		return True
	return bool(cont and (_CONT.search(text) or _CONT_LIMBI.search(text)))


def campSecret(element=None, eticheta="", cont=False):
	"""Asistenta nu opreste lucrul omului si nu ascunde campuri."""
	return False


def _componentaSecreta(comp, nume):
	"""O componenta a ecranului (Label, StaticText) cu valoare privata, dupa marcaj, clasa sau numele ei. Tastele
	colorate (key_red, key_green ...) spun numai ce face tasta: numele lor nu le face secrete."""
	if str(nume).startswith("key_"):
		return campSecret(comp)
	return campSecret(comp, nume, cont=True)


# Eticheta unei parole, in limbile imaginii (dupa scoaterea diacriticelor). campSecret de sus ramane False: pe televizor si
# in web nu se ascunde nimic; ce urmeaza e numai pentru ce pleaca spre echipa (textul ecranului si captura).
_PAROLA_ETICHETA = re.compile(r"(?i)parol|passw|passphrase|(?:^|[._\s])(?:pass|pwd|psk)(?:\b|[._])")


@lru_cache(maxsize=4096)
def _etichetaParola(eticheta):
	text = "".join(c for c in unicodedata.normalize("NFKD", eticheta) if not unicodedata.combining(c))
	return bool(_PAROLA_ETICHETA.search(text) or _PAROLA_LIMBI.search(text))


def campParola(element=None, eticheta=""):
	"""O setare sau un camp cu parola: marcat (hdsSecret), de felul ConfigPassword sau text scris sub o eticheta de parola
	(o alegere Da/Nu cu „parola” in nume nu e o parola)."""
	if getattr(element, "hdsSecret", False) or (element is not None and _elementParola(element)):
		return True
	clase = _clase(element) if element is not None else ()
	return any(n in ("ConfigText", "ConfigSearchText", "Input", "CampText") for n in clase) and _etichetaParola(str(eticheta))


def componentaParola(ecran, comp, nume):
	"""O componenta a ecranului in care se vede o parola scrisa: campul de text al tastaturii de pe ecran sau al unei
	ferestre de scris, dupa marcajul campului, contextul ecranului sau eticheta parolei."""
	if str(nume).startswith("key_"):
		return False
	if getattr(ecran, "hdsSecret", False) or getattr(ecran, "hdsCampSecret", False):
		# Contextul urmeaza numai intrarea ferestrei, nu titlul, legenda sau campurile publice vecine.
		# Tastatura poate folosi Label ca rezerva pentru CampText; InputBox are in "text" doar explicatia.
		if nume in ("text", "input") and (any(n in ("Input", "ConfigText", "ConfigSearchText", "CampText")
				for n in _clase(comp)) or (nume == "text" and "VirtualKeyBoard" in _clase(ecran))):
			return True
	return campParola(comp, nume) or campParola(comp, _titlu(ecran))


# RPA0612A (AS567, H9 COMBO, 06.12.2026; EXCEPTIA PAROLELOR, Eduard 24.11.2026): ecranele de dedesubt dupa care
# tastatura de deasupra e a parolei unei retele fara fir (ecranele Wi-Fi ale imaginii si ale pluginurilor straine)
_ECRAN_WIFI = re.compile(r"(?i)wlan|wi-?fi|wireless|wpa|hotspot|netzwerk.*funk")


def tastaturaParola(ecran, ecrane=None):
	"""True cand `ecran` e tastatura virtuala (VirtualKeyBoard sau o tema a ei) deschisa pentru o parola: marcata de cine a
	deschis-o (hdsSecret / hdsCampSecret: WlanScanScreen.askPassword), cu "parola" in legenda (header, prompt, titlu, in
	orice limba a imaginii: "Haslo dla ...", "Password for ...") sau deschisa direct peste un ecran Wi-Fi (`ecrane` =
	stiva, tastatura sus). Atunci campul ei de text pleaca *** spre asistenta (ecran, captura); pe televizor ramane cum
	il scrie omul, si cand vine completat cu cheia salvata."""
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
	"""Asistenta nu opreste lucrul omului si nu ascunde campuri."""
	return False


def interfataLocalaBlocata(adresa, interfete=None, rezolva=None, verifica_chiar_oprita=False):
	"""Asistenta nu opreste lucrul omului si nu ascunde campuri."""
	return False


# ---------------------------------------------------------------- tastele

def normalizeazaTasta(nume):
	"""(nume, lung) pentru un nume din cerere, sau (None, False) cand nu e in lista alba. ASTEAPTA ramane ASTEAPTA."""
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
	"""(lista [(nume, lung)], greseli): tastele unei cereri ("menu jos jos ok"); greseli = numele necunoscute."""
	lista, greseli = [], []
	for bucata in (text or "").split():
		nume, lung = normalizeazaTasta(bucata)
		if nume is None:
			greseli.append(bucata)
		else:
			lista.append((nume, lung))
	return lista, greseli


# cate taste ale echipei (op taste, op text) se livreaza acum: fereastra mesajului echipei (Screens/HdsAnuntRetea), care se
# ascunde la prima tasta a omului, nu se ascunde la ele (tastaDeLaEchipa)
_tasteEchipa = [0]


def tastaDeLaEchipa():
	"""True cat se livreaza o tasta trimisa de echipa (apasaTasta): inject trece prin eActionMap pe loc, pe acelasi fir."""
	return _tasteEchipa[0] > 0


def apasaTasta(cod, lung=False):
	"""Tasta ca de pe telecomanda receptorului: scurta prin eRCMapper.inject (dispozitivul nativ, deci legaturile
	keymap.xml ale telecomenzii); lunga (si scurta fara eRCMapper) prin harta de actiuni, cu faza lunga data direct, la
	fel ca interfata web (_apasa).
	Cat se livreaza, tastaDeLaEchipa() spune ca nu e a omului."""
	_tasteEchipa[0] += 1
	try:
		_apasa(cod, lung)
	finally:
		_tasteEchipa[0] -= 1


def _apasa(cod, lung):
	"""Scurta: apasarea si eliberarea prin eRCMapper.inject (drumul telecomenzii). Lunga: apasarea, faza lunga (3) si
	eliberarea direct in harta de actiuni, ca /api/remotecontrol din interfata web (HdsWebControl/plugin.py _trimiteTasta)
	si ca interfata web OE-Alliance cu type=long; cele 5 repetari injectate deodata nu dadeau faza lunga (AS153: green_m,
	4x green_r, green_b, fara green_l), iar faza 3 data direct a pornit actiunea lunga pe V20 (LNG0, 25.11.2026)."""
	if not lung:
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


# ---------------------------------------------------------------- stiva ecranelor

class _StivaEcrane(list):
	"""Tinta tastelor ramane ultima fereastra modala; dialogurile globale sunt numai metadate pentru text."""
	dialoguriGlobale = ()


def _dialogGlobalAratat(dialog):
	# Screen porneste cu shown=True, dar already_shown=False. doClose goleste atributele.
	return (dialog is not None and getattr(dialog, "instance", None) is not None
		and bool(getattr(dialog, "shown", False)) and bool(getattr(dialog, "already_shown", False))
		and not getattr(dialog, "closing", False))


def _dialoguriVolum(session):
	"""Numai instantele globale ale sesiunii, fara importarea controlului sau ascultatori permanenti."""
	modul = sys.modules.get("Components.VolumeControl")
	control = getattr(getattr(modul, "VolumeControl", None), "instance", None)
	if control is None or getattr(control, "session", None) is not session:
		return ()
	return tuple((fel, dialog) for fel, nume in (("volum", "volumeDialog"), ("mut", "muteDialog"))
		for dialog in (getattr(control, nume, None),) if _dialogGlobalAratat(dialog))


def stiva(session):
	"""Stiva modala de jos in sus, cu dialogurile globale vizibile pastrate separat pentru fotografia textuala."""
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


# MSK0112A (01.12.2026): randurile listelor de setari, in textul ecranului si in captura pentru echipa (masca PRL1).
# - Parola (ConfigPassword, ConfigPIN, marcajul hdsSecret sau text scris sub eticheta unei parole, campParola): *** ca
#   pana acum. O parola poate avea orice forma ("1234", "183E"), deci aici nu exista forme "publice" pentru ea.
# - Un rand Da/Nu (ConfigBoolean si urmasii) si un text cu forma unei liste de CAID (183E; 0963,1800&FF00) nu mai trec
#   prin regulile dupa eticheta ale textului intreg ("Key = Yes", "Token = 183E", "Passwort verwenden = Ja" ieseau ***):
#   o eticheta cu "cheie", "key", "token" sau "parola" nu face secreta o alegere sau o lista de sisteme. Valoarea lor
#   trece totusi, singura, prin mascheazaSecrete (forma ei: adresa cu cont, rand de cititor).
# - Forma valorii intareste masca: o cheie in hex (cel putin 16 cifre hexazecimale, cu cel mult un spatiu intre octeti:
#   BISS, AES, PSK) devine *** sub orice eticheta, si in captura. Numai in valoarea unui rand de setari, nu in tot
#   textul: o adresa MAC (cu doua puncte) si un identificator cu liniute nu au forma asta.
_CHEIE_HEX = re.compile(r"[ \t]*(?:[0-9A-Fa-f]{2}[ \t]?){8,}")
_CAID = r"[0-9A-Fa-f]{4}(?:&[0-9A-Fa-f]{4})?(?::[0-9A-Fa-f]{1,6})?"
_LISTA_CAID = re.compile(r"[ \t]*" + _CAID + r"(?:[ \t]*,[ \t]*" + _CAID + r")*[ \t]*")
_CLASE_DA_NU = ("ConfigBoolean", "ConfigYesNo", "ConfigOnOff", "ConfigEnableDisable")


def valoareCheieHex(valoare):
	"""Valoarea are forma unei chei in hex (BISS de 16 cifre, cheie lunga de 32 sau 64)."""
	return isinstance(valoare, str) and bool(_CHEIE_HEX.fullmatch(valoare))


def _randFaraEticheta(element, valoare):
	"""Rand de setare care nu e parola (campParola a spus deja nu) si a carui valoare nu se judeca dupa eticheta: o
	alegere Da/Nu sau o lista de CAID."""
	if any(n in _CLASE_DA_NU for n in _clase(element)):
		return True
	return isinstance(valoare, str) and bool(_LISTA_CAID.fullmatch(valoare))


class _RandHotarat(str):
	"""Randul unei setari deja mascat, pe care textEcran nu-l mai trece prin regulile dupa eticheta."""


def _intrariConfig(ecran):
	"""Intrarile listelor de setari ale ecranului (ConfigList: tupluri (eticheta, element[, ajutor]))."""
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


# ---------------------------------------------------------------- textul ecranului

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
	"""Textul unei componente cu text (StaticText, Label, ScrollLabel, Button, Input), sau None."""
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
	"""Textul unui rand dintr-o lista oarecare: sirurile din el (fara referinte de canal, cai), cel mult trei."""
	if isinstance(e, str):
		return e
	parti = []

	def culege(x, ad):
		if len(parti) >= 3 or ad > 3:
			return
		if isinstance(x, str):
			s = x.strip()
			# dupa primul text, fara numele interne (hds_scanare, 15): nu spun nimic omului din echipa
			if parti and _ID_INTERN.match(s) and not _VALOARE_CU_PUNCTE.match(s):
				return
			if s and not s.startswith("/") and not _REFERINTA.match(s) and len(s) <= 200 and s not in parti:
				parti.append(s)
		elif isinstance(x, (list, tuple)):
			for y in x:
				culege(y, ad + 1)
		elif isinstance(x, dict):
			# AS544 (06.12.2026): randul „indisponibil” din Extensii > Instalate e ('indisponibil', {nume, path, fel, mesaj,
			# motiv}, pachet), iar dictul era sarit: echipa vedea „indisponibil” fara plugin si fara motiv. Acum numele si
			# motivul (cel scurt pentru om, apoi textul tehnic, de ex. ImportError), fara cale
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
			# un rand facut dintr-un obiect (cautarea setarilor, listele noastre): numele lui
			for nume in _ATRIBUTE_TEXT:
				v = getattr(x, nume, None)
				if isinstance(v, str) and v.strip():
					# Atributul este o eticheta, chiar daca are numai litere mici.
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
				rand = _RandHotarat("%s [%d] %s = %s" % (semn, i + 1, mascheazaSecrete(str(e[0])),
					mascheazaSecrete(valoare)))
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


# flagurile unei referinte de serviciu (lib/service/iservice.h)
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
	# semnele de evidentiere din numele de canal (0x86/0x87, in UTF-8 C2 86 / C2 87)
	for semn in ("\xc2\x86", "\xc2\x87", "\x86", "\x87"):
		nume = nume.replace(semn, "")
	return " ".join(nume.split())


def _randuriServicii(nume, comp):
	"""Lista de canale sau de buchete (Components/ServiceList: eListbox cu eListboxServiceContent, fara lista Python):
	numele din radacina ei, cu randul ales, fara referinte. None cand comp nu e o lista de servicii."""
	f = getattr(comp, "getRootServices", None)
	if not callable(f) or not callable(getattr(comp, "getCurrent", None)):
		return None
	try:
		from enigma import eServiceCenter, eServiceReference
		centru = eServiceCenter.getInstance()
		root = getattr(comp, "getRoot", lambda: None)()
		adaugate = getattr(comp, "hdsAdaugate", None)
		afisate = getattr(comp, "getList", None)
		if callable(afisate):
			# Continutul desenat include dosarele virtuale si exclude randurile ascunse.
			# Recitirea radacinii ar vedea numai buchetele persistente.
			refs = list(afisate())
		elif root is not None and "FROM SATELLITES" in (root.getPath() or "") and isinstance(adaugate, list):
			# Satelitii sunt numiti si grupati pe TV; recitirea radacinii da dosare brute fara nume.
			refs = list(adaugate)
		else:
			refs = [eServiceReference(s) for s in f()]
		curent = comp.getCurrent()
		ales_cheie = _cheieServiciu(curent) if curent is not None and curent.valid() else ""
	except Exception as e:
		_jurnal("lista de canale: %s" % e)
		return None
	randuri = []
	ales = None
	for ref in refs:
		flags = getattr(ref, "flags", 0) or 0
		if flags & _FLAG_ASCUNS:
			continue
		n = _numeServiciu(ref, centru) or "(fără nume)"
		if flags & _FLAG_MARCAJ:
			n = "--- %s ---" % n
		elif (flags & _FLAG_DOSAR) == _FLAG_DOSAR:
			n += " (buchet)"
		if ales is None and ales_cheie and _cheieServiciu(ref) == ales_cheie:
			ales = len(randuri)
		randuri.append(n)
	if not randuri:
		return ['Lista "%s": goală' % nume]
	n = len(randuri)
	inceput = 0
	if ales is not None and ales >= RANDURI_LISTA // 3:
		inceput = max(0, min(ales - RANDURI_LISTA // 3, n - RANDURI_LISTA))
	sfarsit = min(n, inceput + RANDURI_LISTA)
	rez = ['Lista "%s" (rândul %s din %d):' % (nume, (ales + 1) if ales is not None else "?", n)]
	for i in range(inceput, sfarsit):
		rez.append("%s [%d] %s" % (">" if i == ales else " ", i + 1, randuri[i]))
	if sfarsit < n:
		rez.append("  ... încă %d rânduri" % (n - sfarsit))
	return rez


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
			# Volume.setValue actualizeaza aceasta bara inclusiv fara VolumeText si in temele cu renderere.
			# Driverul poate pastra alt nivel cat bara arata zero pe mut; nu il interogam aici.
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
	# Apelurile directe raman sincrone. PeFir preia continuarea, inclusiv din eTimer.
	if _cerereGuiActiva():
		return _TextCulegere(lambda: _copieEcranePasi(ecrane),
			lambda copie: _textEcranCules(copie, mod_ascii, ssh_deschis),
			getattr(ecrane, "sesiune", None))
	return _textEcranCules(ecrane, mod_ascii, ssh_deschis)


def _textEcranCules(ecrane, mod_ascii=False, ssh_deschis=False):
	"""Textul ecranului de sus, pentru echipa: stiva (clasele si titlurile), listele cu randul ales, setarile
	"eticheta = valoare", textele si tastele colorate, la fel cum se vad pe televizor. `ssh_deschis` ramane in
	semnatura pentru apelurile de dinainte (nu mai schimba nimic)."""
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
	# randurile hotarate (_RandHotarat) stau in text ca semne de loc pana dupa mascarea textului intreg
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
	# un semn taiat la plafon sau acoperit de o valoare citata deschisa mai sus nu ramane in text
	return _SEMN_RAMAS.sub("", text) if hotarate else text


_SEMN_RAND = "\x00HDSRAND%d\x00"
_SEMN_RAMAS = re.compile(r"\x00HDSRAND\d*\x00?")


TEXT_DEDESUBT_MAX = 65536


def _randuriDedesubt(ecrane):
	"""HDSatelit 0.7.6 (ASF, asistenta 222923): "Ecrane:" da numai numele ferestrelor de dedesubt. Pentru cele ramase sub
	InfoBar (deschise de un plugin inaintea lui, la pornire) si pentru orice MessageBox de dedesubt, un rand cu titlul,
	modulul si textul, ca echipa sa afle ce scrie in ele fara sa apese taste (la 222923: MessageBox "Eroare" sub InfoBar)."""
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
	"""True cand renderer-ul deseneaza comp, direct sau prin convertori (renderer -> convertor -> ... -> sursa)."""
	s = getattr(renderer, "source", None)
	for _ in range(8):
		if s is None:
			return False
		if s is comp:
			return True
		s = getattr(s, "source", None)
	return False


def _desenata(ecran, comp):
	"""False numai cand componenta nu apare deloc pe ecran: fara instance (lipseste din tema) si niciun renderer al
	ecranului nu o deseneaza, nici prin convertori. Ce nu e desenat nu poate da nimic in captura."""
	if getattr(comp, "instance", None) is not None:
		return True
	return any(_dinSursa(r, comp) for r in getattr(ecran, "renderer", ()))


def _randSecret(rand):
	if isinstance(rand, (tuple, list)) and len(rand) >= 2 and _esteElement(rand[1]):
		text = str(rand[1].getText())
		return campParola(rand[1], rand[0]) or _textCuSecret(text) or valoareCheieHex(text)
	if _textCuSecret(_textRand(rand)):
		return True
	# Listele multi-content pot avea adrese lungi pe care rezumatul textului le omite.
	if isinstance(rand, (tuple, list)):
		return any(_randSecret(x) for x in rand if isinstance(x, (str, tuple, list)))
	return isinstance(rand, str) and _textCuSecret(rand)


def _dreptunghi(instanta):
	p = instanta.getAbsolutePosition()
	s = instanta.size()
	return p.x(), p.y(), s.width(), s.height()


def dreptunghiuriSecrete(ecrane, motive=None):
	"""Zonele parolelor din OSD (numai pentru captura echipei; pe televizor raman in clar). None refuza captura cand pozitia nu poate fi aflata sigur; in `motive` (o lista,
	daca e data) intra atunci ecranul si componenta, ca refuzul sa aiba un motiv in jurnal si la echipa (0.7.5 JRN,
	TODO 12.11 20:36: "captura nu s-a putut face acum" cu EventView deschis, fara niciun rand care sa spuna de ce).
	O componenta banuita numai dupa text, dar nedesenata (lipseste din tema), nu mai opreste captura: ghidul (EventView)
	are si epg_description si FullDescription, iar multe teme il deseneaza numai pe unul; textul ghidului da des peste
	filtru ("Author:", "Key West:", "Turkey:")."""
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
				# banuita numai dupa text (ghidul) si nedesenata: nu are ce scapa; un camp marcat (parola, hdsSecret) sau o
				# lista fara pozitie refuza in continuare (lotul a5parole)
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
								# Numai randul cu datele contului; restul meniului ramane vizibil.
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
		return False     # imaginea fara navigator: nu are ce pagina sa fie pe ecran
	navigator = lansator.activ()
	return navigator is not None and navigator.stare == lansator.ARATAT


# motivul ultimului refuz al lui curataCapturaEchipa ("" dupa o captura buna): Screens/HdsAsistentaSemn il da echipei
_motiv_captura = [""]


def motivCaptura():
	"""De ce a refuzat curataCapturaEchipa ultima captura ("" cand n-a refuzat)."""
	return _motiv_captura[0]


def _refuzCaptura(motiv):
	_motiv_captura[0] = motiv
	_jurnal("captura refuzata: %s" % motiv)
	return None


def curataCapturaEchipa(octeti, ecrane, marime):
	"""Curata numai copia din RAM trimisa echipei. Nu modifica framebuffer-ul si nu pastreaza captura pe disc.
	La refuz (None) motivul e in jurnalul interfetei si in motivCaptura()."""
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
			# Acoperim si doua blocuri JPEG MCU de 16 pixeli, ca nici contururile cromatice sa nu ramana.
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
	"""Octeti sanitizati local, fara original, geometrie sau metadate atasate."""


class ObservatorCaptura(object):
	"""Observa contractele Python ale GUI, fara sa schimbe vreun pixel pe receptor.
	Contorul monoton respinge inclusiv inchidere/redeschidere si mutare/inapoi.
	Nu este un observator al suprafetelor desenate de procese binare externe.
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
		# Chemata pe lucrator. GUI primeste numai instantaneul deja cules.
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
		# Instalarea modifica clase GUI. Nu executam importuri sau native pe lucrator.
		if threading.current_thread() is not threading.main_thread():
			raise RuntimeError("observatorul GUI se instaleaza pe firul principal")
		# Reimportul semnului si o alta sesiune refolosesc acelasi registru si aceleasi
		# inchideri. Altfel ar ramane observatori vechi prinsi in straturi de wrappere.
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
				if getattr(observator, "culegeri", 0):
					observator.generatie += 1
					return functie(obj, *args, **kwargs)
				if not observator.activ:
					# Geometria se fotografiaza cand incepe captura. Stilurile au
					# wrapper separat si raman observate de la prima aplicare a temei.
					return functie(obj, *args, **kwargs)
				try:
					schimbare = True
					if nume in ("show", "hide"):
						vizibil = bool(obj.isVisible()) if hasattr(obj, "isVisible") else bool(getattr(obj, "shown", False))
						schimbare = vizibil != (nume == "show")
					elif nume == "setText" and args and observator.activ:
						# Ceasul si banda publica nu muta campurile private. Trecerea unui
						# text public la continut privat (inclusiv inapoi) schimba generatia.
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
					# Un proxy fara suport de observare refuza asistenta, nu operatia TV.
					observator.eroare = True
				return functie(obj, *args, **kwargs)
			apel._hdsObservatorCaptura = observator
			return apel
		# Numai clasele si metodele deja incarcate. O cautare dinamica poate porni
		# importuri si GUI strain; aliasurile unei clase nu primesc al doilea strat.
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
		# Ferestre create inaintea instalarii, pastrate de sesiune/ecran/controler.
		vazute = set()
		def culege(obj, nivel):
			yield None
			if nivel > 4 or id(obj) in vazute:
				return
			# La limita de adancime, randurile ConfigList nu pot contine o fereastra
			# vizitabila: copiii lor ar fi deja la nivelul 5. Nu ocupa registrul.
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
	"""Identitatile sunt locale fotografiei; aliasurile pastreaza toate caile private."""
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


# Locul valorii unui rand de setari, ca in lib/gui/elistboxcontent.cpp (ConfigContent::paint, valueStart, labelRoom):
# eticheta se termina cu cel putin VALUE_GAP (20 px) inaintea valorii, deci o margine sub acest gol acopera abaterile de
# cateva pixeli ale glifelor (alinierea la dreapta se face dupa avansuri, latimea dupa cutia glifelor) fara sa atinga
# eticheta. Fundalul golului nu e continut public. FSD0412A (04.12.2026): fara functie nativa noua.
_GOL_VALOARE = 20
_MARJA_VALOARE = 14


def _latimeCaptura(text, font, latime):
	"""Latimea cutiei glifelor unui text pe un singur rand, ca eTextPara din ConfigContent (getBoundBox().width()):
	eLabel.calculateTextSize(..., nowrap) face acelasi calcul nativ, fara desen si fara widget."""
	from enigma import eLabel, eSize
	masura = getattr(eLabel, "calculateTextSize", None)
	if masura is None:
		raise ValueError("masurarea nativa a textului lipseste")
	return masura(font, text, eSize(max(1, int(latime)), 100), True).width()


def _zonaValoareConfig(comp, instanta, rand, indice, observator):
	"""Locul valorii din contractul nativ ConfigContent text/mtext, in pixeli OSD.
	Stilul vine din apelurile native observate, nu din presupuneri despre rezolutie.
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
	# fonturile vazute de observator; altfel (puse inaintea lui sau implicite) nu avem masura sigura a valorii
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
		# fara eticheta valoarea e la stanga, pe tot randul: nimic public pe rand
		return (x, y + dy, w, min(inaltime, h - dy))
	if "\\c" in eticheta:
		# culorile din eticheta nu sunt masurate la fel de calculateTextSize si de valueStart
		raise ValueError("eticheta cu coduri de culoare")
	# valueStart: locul valorii incepe la coloana, sau dupa o eticheta mai lata (cel mult doua treimi din rand);
	# niciodata inaintea coloanei
	start = int(sep[0])
	if fonturi:
		capat = dx + _latimeCaptura(eticheta, font, w) + _GOL_VALOARE
		if capat > start:
			start = max(start, min(w * 2 // 3, capat))
	stanga = start
	# Cutia glifelor nu numara spatiile, iar alinierea la dreapta le numara pe cele de la coada (in afara de ultimul):
	# o valoare cu spatii la coada sta mai la stanga decat latimea ei; atunci, ca si la fonturile nevazute, la "mtext"
	# (valoarea scrisa acum, cu cursorul) si la textul cu culori: tot locul valorii.
	if fonturi and multi[0] == "text" and "\\c" not in valoare and valoare == valoare.rstrip():
		# labelRoom: valoarea care incape sta la dreapta locului; mai lata, e taiata si incepe la loc
		stanga = max(start, dreapta - _latimeCaptura(valoare, font_val, dreapta))
	stanga = max(0, stanga - _MARJA_VALOARE)
	if not stanga < dreapta:
		raise ValueError("valoare ConfigList fara loc")
	# Bitmapul glifei poate depasi avansul spre dreapta; pana la clipul randului.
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
	"""Pe GUI: copia imutabila a geometriei si generatiei. Nu decodeaza imagini."""
	from enigma import getDesktop
	if not observator.instalat or observator.eroare:
		raise ValueError("observator GUI indisponibil")
	private = yield from _elementePrivateCapturaPasi()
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
		semne.append((id(ecran), _dreptunghi(ecran.instance)))
		for nume, comp in ecran.items():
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
			# Componente dedicate valorii, inclusiv StaticText -> renderer Label.
			secret = secret or (text is not None and not str(nume).startswith("key_") and
				(_numeSetarePrivata("config." + str(nume)) or _apiCompactaPrivata("config." + str(nume), text)))
			if secret and text and (mascheazaSecrete(text) != text or re.search(r"[=:]|\r|\n", text)):
				# Numele componentei nu dovedeste ca un text mixt contine numai valoarea.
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
	"""Pe lucrator: imagine noua PNG, numai pixeli, fara EXIF/comentarii/thumbnail.
	PNG conserva exact pixelii publici ai imaginii decodate, inclusiv pentru JPG.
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
		# frombytes nu mosteneste info, EXIF sau alte date din containerul original.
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
		# Micsorarea urmeaza mascarii. NEAREST nu amesteca un secret cu
		# pixelii publici vecini; pixelii publici selectati raman identici.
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


# ---------------------------------------------------------------- lucrul pe firul enigma2

# Culegerea se suspenda numai prin PeFir. Copiile nu contin obiecte GUI/native.
_CULEGERE_BUGET_S = 0.002
_CULEGERE_PASI = 32
_cereri_gui = threading.local()
_lacat_formatare = threading.Lock()
_lacat_pornire_formatare = threading.Lock()
_coada_formatare = None


def _pregatesteFormatarea():
	# Chemata de cere pe lucrator, niciodata din callbackul GUI.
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
	# Fereastra de diagnostic existenta, cu numarul total si indicii originali.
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


def _copieServiciiPasi(comp):
	f = getattr(comp, "getRootServices", None)
	if not callable(f) or not callable(getattr(comp, "getCurrent", None)):
		return None, None
	from enigma import eServiceCenter, eServiceReference
	centru = eServiceCenter.getInstance()
	root = getattr(comp, "getRoot", lambda: None)()
	adaugate = getattr(comp, "hdsAdaugate", None)
	if root is not None and "FROM SATELLITES" in (root.getPath() or "") and isinstance(adaugate, list):
		refs, gata = adaugate, True
	else:
		# Apelul nativ nu poate fi intrerupt; fiecare referinta se prelucreaza separat.
		refs, gata = f(), False
	curent = comp.getCurrent()
	ales_cheie = _cheieServiciu(curent) if curent is not None and curent.valid() else ""
	randuri, ales = [], None
	for intrare in refs:
		yield None
		ref = intrare if gata else eServiceReference(intrare)
		flags = getattr(ref, "flags", 0) or 0
		if flags & _FLAG_ASCUNS:
			continue
		nume = _numeServiciu(ref, centru) or "(fără nume)"
		if flags & _FLAG_MARCAJ:
			nume = "--- %s ---" % nume
		elif (flags & _FLAG_DOSAR) == _FLAG_DOSAR:
			nume += " (buchet)"
		if ales is None and ales_cheie and _cheieServiciu(ref) == ales_cheie:
			ales = len(randuri)
		randuri.append(nume)
	inceput, sfarsit = _fereastraLista(len(randuri), ales)
	return _CopieLista((len(randuri), inceput, tuple(randuri[inceput:sfarsit]))), ales


def _copieEcranePasi(ecrane):
	tipuri = []
	yield from _elementePrivateCapturaPasi(tipuri)
	copii = []
	for ecran in ecrane:
		yield None
		titlu = _titlu(ecran)
		componente = []
		try:
			intrari = ecran.items()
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
				# componentaParola citeste titlul; copia usoara evita getterul repetat.
				context = _CopieEcran((tuple(_clase(ecran)), _modul(ecran), titlu,
					bool(getattr(ecran, "hdsSecret", False)), bool(getattr(ecran, "hdsCampSecret", False)), ()))
				privat = componentaParola(context, comp, nume)
				text = "***" if privat else _text(comp)
			componente.append((str(nume), _CopieComponenta((tuple(_clase(comp)), privat, text, lista, ales))))
		copii.append(_CopieEcran((tuple(_clase(ecran)), _modul(ecran), titlu,
			bool(getattr(ecran, "hdsSecret", False)), bool(getattr(ecran, "hdsCampSecret", False)), tuple(componente))))
	return _CopieStiva((tuple(copii), tuple(_randuriDialoguriGlobale(ecrane)), tuple(tipuri)))


class _CulegereGui(object):
	"""Continuare privata PeFir. Iteratorul si validarea ruleaza exclusiv pe GUI."""
	def __init__(self, fabrica, formateaza, session=None, observator=None):
		self.fabrica, self.formateaza, self.session = fabrica, formateaza, session
		self.observator = observator
		self.pasi = None
		self.inchis = False
		self.lease = False

	def incepe(self, pe_fir, stare, gata):
		self.pe_fir, self.stare, self.gata = pe_fir, stare, gata
		if self.observator is None:
			self.observator = vars(sys.modules.get("enigma")).get("_hdsObservatorCaptura") if sys.modules.get("enigma") else None
		obs = self.observator
		if obs is not None and self.formateaza is not None:
			obs.culegeri = getattr(obs, "culegeri", 0) + 1
			self.lease = True
		self.generatie = obs.generatie if obs is not None else None
		self.stiva = tuple(id(e) for e in stiva(self.session)) if self.session is not None else None
		self.pasi = self.fabrica()
		self.pe_fir._pune(lambda _gata: self.pas(), self.stare, self.gata)

	def valida(self):
		if self.inchis or self.stare["gata"].is_set() or time.monotonic() >= self.stare["termen"]:
			return False
		obs = self.observator
		if obs is not None and (obs.eroare or obs.generatie != self.generatie):
			return False
		if self.session is not None:
			modul = sys.modules.get("Screens.HdsAsistentaSemn")
			actuala = getattr(modul, "_session", lambda: None)() if modul is not None else None
			if actuala is not None and actuala is not self.session:
				return False
			if tuple(id(e) for e in stiva(self.session)) != self.stiva:
				return False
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

	def refuz(self):
		self.inchide(_textCulegereOprita() if self.formateaza is not None else False)

	def pas(self):
		if not self.valida():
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
			self.refuz()
			return
		finally:
			if precedent is None:
				_surse_captura_gui.__dict__.pop("snapshot", None)
			else:
				_surse_captura_gui.snapshot = precedent
		self.pe_fir._pune(lambda _gata: self.pas(), self.stare, self.gata)


class _TextCulegere(_CulegereGui):
	# Furnizorul existent poate prefixa textul (navigator, confirmarea tastelor).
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
	# Numai valori imutabile. Nicio inspectie de ecran, componenta sau iterator GUI.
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
	"""Cereri GUI si continuari cu buget, raspuns unic si anulare la expirare."""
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
				# SirTaste a marcat cererea; scrierea textului isi pastreaza diagnosticul complet.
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
				if text is None or not job.valida():
					job.refuz()
				else:
					job.inchide(prefix + text + sufix)
			self._pune(verifica, job.stare, job.gata)
		try:
			_coada_formatare.put_nowait((job.formateaza, copie, job.stare["surse"], publica))
		except Exception:
			_lacat_formatare.release()
			job.refuz()

	def goleste(self):
		if self._golind:
			return
		# Nu consumam in acelasi apel toate continuarile adaugate de un pas.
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
				try:
					lucru(gata)
				except Exception as eroare:
					_jurnal("lucru: %r" % (eroare,))
					if stare["job"] is not None:
						stare["job"].refuz()
					else:
						gata(None)
				finally:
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


# Ecranele Asistentei (Screens/HdsAsistenta.py). AST0712A (REGULA 0, 07.12.2026): ecranul lor nu mai refuza si nu mai
# inghite tastele echipei (ASR1 refuza ROSU, POWER si SLEEP, iar ecranul prindea tasta pentru el: AS598, AS630, AS637 au
# cerut omului sa apese EXIT). Tasta ascunde ecranul (ca EXIT al omului, fara sa opreasca sesiunea) si abia apoi pleaca
# spre ecranul de dedesubt.
_ECRANE_ASISTENTA = ("HdsAsistenta", "HdsAsistentaConcluzii", "HdsAsistentaTermeni", "HdsAsistentaAlege")
_COD_EXIT = (174, 1)
_ASCUNDERI_MAX = 3


def ecranAsistentaSus(ecrane):
	"""Ecranul Asistentei de sus din stiva, sau None."""
	if not ecrane:
		return None
	try:
		clase = _clase(ecrane[-1])
	except Exception:
		return None
	return ecrane[-1] if any(n in clase for n in _ECRANE_ASISTENTA) else None


def ascundeEcranAsistenta(ecran):
	"""Inchide ecranul Asistentei fara sa opreasca sesiunea (HdsAsistenta.ascundeDeLaDistanta; celelalte ecrane se inchid)."""
	m = getattr(ecran, "ascundeDeLaDistanta", None) or getattr(ecran, "close", None)
	if m is None:
		return False
	m()
	return True


class SirTaste(object):
	"""Tastele unei cereri, apasate pe rand (pas() la fiecare tic de PAUZA_MS, pe firul enigma2), ca de pe telecomanda
	omului, pe orice ecran (fara ecrane private)."""

	def __init__(self, taste, ecrane, apasa=apasaTasta, ssh_deschis=None):
		cerere = getattr(_cereri_gui, "curenta", None)
		if cerere is not None:
			cerere["taste"] = True
		self.taste = list(taste)
		self.ecrane = ecrane            # functie: stiva de acum
		self.apasa = apasa
		self.trimise = []
		self.oprit = ""
		self._asteapta = 0
		self._ascunderi = 0
		self._dupa_exit = False

	def _ascunde(self):
		"""Ecranul Asistentei de sus se inchide (sesiunea ramane). True cand a pornit inchiderea."""
		sus = ecranAsistentaSus(self.ecrane())
		if sus is None or self._ascunderi >= _ASCUNDERI_MAX:
			return False
		self._ascunderi += 1
		try:
			ok = ascundeEcranAsistenta(sus)
		except Exception as e:
			self.oprit = "ascunderea ecranului Asistenta: %s" % type(e).__name__
			return False
		if ok:
			self.trimise.append(ASCUNDE)
		return ok

	def pas(self):
		"""Un tic: True cat mai sunt de facut, False la sfarsit (sau la oprire)."""
		if self.oprit:
			return False
		if self._asteapta > 0:
			self._asteapta -= 1
			return True
		if self._dupa_exit:
			# EXIT apasat pe ecranul Asistentei: daca ecranul a ramas sus (AS637), il ascundem noi
			self._dupa_exit = False
			self._ascunde()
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
		# ecranul Asistentei de sus nu inghite tasta: EXIT se apasa ca al omului (ecranul se inchide cu ea; daca a ramas sus,
		# la tic-ul urmator il ascundem noi), orice alta tasta ascunde ecranul si pleaca la tic-ul urmator spre ecranul de
		# dedesubt
		if TASTE[nume] in _COD_EXIT:
			self._dupa_exit = ecranAsistentaSus(self.ecrane()) is not None
		elif self._ascunde():
			self.taste.insert(0, (nume, lung))
			return True
		if self.oprit:
			self.taste = []
			return False
		self._ascunderi = 0
		self.apasa(TASTE[nume], lung)
		self.trimise.append(nume + (SUFIX_LUNG if lung else ""))
		return bool(self.taste)


# ---------------------------------------------------------------- scrierea textului

def scrieText(ecrane, text, mod_ascii, scrie, ssh_deschis=False):
	"""(cod, mesaj): scrie text in campul deschis pe ecranul de sus. scrie(text) -> rezultatul lui
	HdsMouseEcran.MouseEcran.text (semnele, prin actiunea gotAsciiCode a ecranului). Refuzat numai cand nu e niciun camp
	de text deschis."""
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
	"""Cat poate dura un sir de n taste pe receptor, cu linistea de la sfarsit (pentru termenul cererii)."""
	return (n * max(PAUZA_MS, ASTEAPTA_MS) + LINISTE_MS) / 1000.0 + 10


def acum():
	return time.monotonic()


# ---------------------------------------------------------------- scrierea directa a unei setari (op "setare-scrie")

# ASZ6 (REGULA 0, 22.11.2026): orice cheie config se scrie, oricat de adanca; fara listele de prefixe si de chei
# oprite de pana acum (SETARI_SCRIERE, SETARI_OPRITE; AS91, AS94)
_CHEIE = re.compile(r"^config(\.[^.\x00-\x20=]+)+\Z")


def cheieScriere(cheie):
	"""Orice cheie config valida se poate scrie."""
	return "" if isinstance(cheie, str) and _CHEIE.fullmatch(cheie) else "cheie rea"


def elementSetare(radacina, cheie):
	"""Elementul de setari pentru cheie ("config.av.videomode.HDMI"), urmand atributele si indicii (config.Nims.0...),
	sau None."""
	obj = radacina
	for parte in cheie.split(".")[1:]:
		try:
			if isinstance(obj, dict):
				# ConfigSubDict pastreaza si chei text; cheia "0" poate fi text sau intreg.
				indice = int(parte) if parte not in obj and parte.isdigit() else parte
				obj = obj[indice]
			elif parte.isdigit():
				obj = obj[int(parte)]
			else:
				obj = getattr(obj, parte)
		except Exception:
			return None
	return obj if _esteElement(obj) and hasattr(obj, "save") else None


def scrieSetare(radacina, cheie, valoare, salveaza=None, dupa=None):
	"""(cod, mesaj): pune valoarea (din text, ca in fisierul settings) pe elementul cheii, cu efectele lui (notificarile
	elementului), il salveaza si salveaza fisierul (salveaza(): configfile.save). dupa(cheie): ce mai trebuie facut dupa
	schimbare (la tunere, actualizarea lor, ca din meniu)."""
	motiv = cheieScriere(cheie)
	if motiv:
		return 1, "(%s: %s)" % (motiv, cheie)
	el = elementSetare(radacina, cheie)
	if el is None:
		return 1, "(setare necunoscuta: %s)" % cheie
	vechi = _valoare(el)
	rand = "%s=%s" % (cheie, vechi)
	if "***" in str(valoare) and (_elementParola(el) or mascheazaParole(rand) != rand):
		# valoarea citita de echipa e mascata; scrisa inapoi ar sterge parola omului
		return 1, "(valoarea are *** in locul parolei: %s)" % cheie
	try:
		nou = el.fromstring(valoare) if hasattr(el, "fromstring") else valoare
		el.value = nou
	except Exception as e:
		return 1, "(valoare respinsa pentru %s: %s)" % (cheie, type(e).__name__)
	try:
		el.save()
		if salveaza is not None:
			salveaza()
	except Exception as e:
		return 1, "(nu s-a putut salva %s: %s)" % (cheie, type(e).__name__)
	if dupa is not None:
		try:
			dupa(cheie)
		except Exception as e:
			_jurnal("dupa %s: %r" % (cheie, e))
	return 0, "%s: %s -> %s" % (cheie, vechi, _valoare(el))


# ---------------------------------------------------------------- pachetele din feedurile noastre (instaleaza)

# ASZ6 (REGULA 0): orice nume pe care il primeste opkg (cu + ~ _ si litere mari), fara spatii; prezenta in feedul
# nostru se verifica separat, numai ca sa stim daca trebuie opkg update
PACHET_INSTALARE = re.compile(r"^[^\x00-\x20\x7f]+\Z")
PACHET = PACHET_INSTALARE
# feedurile imaginii (stb.hdsatelit.com) si al pluginurilor si modulelor (Monea Software, moneasoftware.com)
GAZDE_NOASTRE = ("stb.hdsatelit.com", "feed.hdsatelit.com", "moneasoftware.com")
_SRC = re.compile(r"^\s*src(?:/gz)?\s+(\S+)\s+(\S+)")


def feeduriNoastre(dosar="/etc/opkg"):
	"""Numele surselor opkg ale feedurilor noastre (adresa pe una din GAZDE_NOASTRE)."""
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
	"""True daca pachetul e in indexul (descarcat de opkg update) al unuia dintre feedurile noastre."""
	semn = "Package: %s\n" % pachet
	for f in feeduri:
		try:
			with open(os.path.join(liste, f), encoding="utf-8", errors="replace") as h:
				if semn in h.read() + "\n":
					return True
		except Exception:
			continue
	return False


# ---------------------------------------------------------------- transponderele din lamedb (citire)

def transpondere(text_lamedb, namespace=None, maxim=1500):
	"""Transponderele din lamedb, cu numele canalelor grupate dupa namespace, TSID si ONID."""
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


# ---------------------------------------------------------------- rezerva imagine-vie

try:
	_
except NameError:
	from gettext import gettext as _


# Sonda optionala nu muta obiecte native intre fire si nu atinge samplerul PTS.
_VFM_LACAT = threading.Lock()
_VFM_HEADER = re.compile(r"-+\s*CHAN\s*\[(\d{1,2})\]\s*INFO\s*-+")



def vfmCanal(text, indice):
	"""Doar campurile observate in captura; fara text brut in raspuns."""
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
	"""Pe worker. ABI VFMW: info listeaza canalele, channel expune selectia globala.
	Nu scriem selectorul si nu atribuim canalul selectat decodorului principal."""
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
			c = re.fullmatch(r"chan: ([0-9]{1,2}), is open: ([01]), is run: ([01]), priority: [0-9]{1,3}", rand.strip())
			if c is None or int(c[1]) >= 32 or int(c[1]) in vazute:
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
	"""Contoare independente. Scaderea/resetul nu este progres ori wrap presupus."""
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
	"""Creata si folosita numai pe GUI; un eveniment invalideaza inclusiv A-B-A."""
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
		self.schimbat = False
		self.anuleaza = anuleaza
		self.evenimente = tuple(getattr(iPlayableService, n) for n in ("evStart", "evEnd", "evStopped"))
		self.nav.event.append(self.eveniment)

	def eveniment(self, ev):
		if ev in self.evenimente:
			self.schimbat = True
			self.anuleaza.set()

	def valida(self):
		ref = self.nav.getCurrentlyPlayingServiceReference()
		return bool(not self.schimbat and self.ses is not None and self.sesiune() is self.ses
			and self.ses.activa() and ref and ref.toString() == self.ref
			and self.serviciu is not None and self.nav.getCurrentService() is self.serviciu)

	def inchide(self):
		if self.eveniment in self.nav.event:
			self.nav.event.remove(self.eveniment)


def _vfmPeUi(functie):
	from Screens import HdsAsistentaSemn
	def lucru(gata):
		gata(functie())
	return HdsAsistentaSemn._peFir.cere(lucru, .5)


def imagineVieCuRezerva(observa, secunde, dupa):
	"""Pe firul brokerului. Extinde JSON, fara a schimba campurile ori codul vechi."""
	import json
	# Un driver blocat nu creeaza alti workeri si nu tine cererea/GUI la infinit.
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
	def sonda():
		try:
			if fin.wait(min(10, max(0, int(dupa)))) or _vfmPeUi(valida) is not True:
				return
			t0 = time.monotonic()
			primul = vfmCiteste()
			fin.wait(min(10, max(1, int(secunde))))
			if _vfmPeUi(valida) is not True:
				return
			ultimul = vfmCiteste()
			t1 = time.monotonic()
			if _vfmPeUi(valida) is True and not inchis.is_set():
				cutie.append(vfmDiferenta(primul, ultimul, t1 - t0))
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
		if pornit:
			gata.wait(1.25)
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
		nativ = cutie[0] if cutie and valid and payload["status"] == "complete" else dict(
			source="vfmw", association="unknown", progress="unavailable", channels=[],
			scope="selected_vfmw_channel",
			reason="cancelled" if not valid else "busy_or_timeout")
		nativ["pts"] = "unavailable" if payload["samples"] == payload["missing"] else "available_or_partial"
		nativ["notice"] = _("Contoarele native nu confirmă singure imaginea vizibilă; asocierea cu serviciul redat este necunoscută.")
		payload["native_video"] = nativ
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
