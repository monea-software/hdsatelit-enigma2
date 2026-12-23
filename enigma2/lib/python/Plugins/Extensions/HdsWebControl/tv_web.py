# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# tv_web.py: TV in browser (/tv page) and the web pair for the "Network Transmission" screen (Menu > Settings >
# Network & Connections, Screens/HdsTransmisie.py). Session logic, TV priority, and memory guard:
# Components/HdsTransmisie.py.
#
# Routes (common gate of HdsJsonResource: local network, then associated browser cookie or "free"
# browser in the house; anything changing requires POST, same origin, and
#   page X-HDS-CSRF header): GET /api/tv-state sessions, settings, driver memory, this browser's
#   session GET /api/tv-channels?hevc=&h264=&ac3=&wasm= channels on the TV frequency and from its
#   list, with what works POST /api/tv-start?ref=&hevc=0|1&h264=0|1&ac3=0|1&wasm=0|1 starts
#   (or resumes) this browser's transmission POST /api/tv-stop?id= stops a
#   transmission (no id: this browser's) POST
#   /api/tv-set?permis=0|1&standby=0|1&sesiuni_max=1|2&asteptare=10|20|60 GET /api/tv-stream this
#   browser's session TS (video/mp2t), with X-HDS-CSRF header GET /tv page; /tv/mpegts.js and
#   /tv/mpegts-licenta.txt (library, Apache-2.0) GET /tv/player.js common player (panel, /tv, /channels):
#                                              image, receiver layer over it, buttons
#   below it, full screen GET /tv/hds-player.js, /tv/hds-worker.js MPEG-2 / MPEG-1 channel wasm player
#   (own code, GPL-2.0-only) GET /tv/hds-sunet.js AC-3 audio decoded in page (same decoder), fed to mpegts.js
#   as FLAC GET /tv/tv-wasm/<name> its decoder (hdsdec.js, hdsdec.wasm: FFmpeg 8.1.3, LGPL-2.1-or-later)
#                                              and its licenses (ffmpeg-licenta.txt and others in
#   FISIERE_WASM) GET /api/tv-osd?l=960 receiver graphic layer (osd_strat.py): raw BGRA, gzip, with ETag;
#                                              304 when it hasn't changed. Like the stream: only from the browser,
#                                              with the CSRF header. The x-hds-video header (also on 304): image window
#                                              on the TV, "x,y,w,h" in screen percentages ("0,0,100,100" = full
#                                              screen; channel list shrinks it), so the page places the browser
#   image in the same spot POST /api/tv-track?pid= audio track of this browser's stream (applies on reconnect)
#   GET /api/tv-check?ref=&hevc=&h264=&ac3=&wasm= is the channel working now in the browser? (without starting
#                                              anything) and in VLC? muta_tv: TV can switch to the channel ("Watch
#   live", engine / a tuner) GET /api/tv-upcoming?ref=&standby=0|1 long request of the page following the
#                                              TV: responds when the TV is no longer on `ref` / `standby`
#   or after URMEAZA_S POST /api/tv-m3u ref= or channels=r1,r2,..&group=&name= M3U playlist for external
#   players (acces_extern.py) GET /api/tv-access addresses given to external players (no keys); POST /api/tv-access-revoke?id=
#   GET /tv-external/<key>/<channel>.ts stream for VLC / Kodi: only from local network, only the key's channels
#   GET /tv-external/<key>/channels.m3u | ghid.xml | logo/<name>.png house devices (aparate_web.py): static
#                                              playlist, XMLTV guide and logos, only with a device key POST
#   /api/tv-device-add?name=&source=.. device key (addresses are given once); POST
#        /api/tv-device-rename?id=&name=; /api/tv-access also gives devices, /api/tv-access-revoke revokes them
#
# MPEG-2 IN BROWSER: page sends wasm=1 when the browser has the wasm player (WebAssembly,
# WebGL, Worker); then match() keeps channels with MPEG-2 / MPEG-1 image, and the session keeps in PMT the MP2 / MP3
# audio or AC-3 that the wasm decoder has (RescrierePsi, wasm). CSP_TV has 'wasm-unsafe-eval' (without it Chrome
# refuses decoder compilation); the decoder is served as application/wasm, with one-day cache (its address has
# the version, ?v=, set by hds-player.js and hds-sunet.js).
# AC-3 IN BROWSER: for H.264 / HEVC image, the page sends ac3=1 when it can play AC-3, natively (MediaSource) or via
# wasm decoder (hds-sunet.js: ac3 decoder on page thread, audio fed to MediaSource as FLAC); RescrierePsi then
# leaves the AC-3 track in PMT. With wasm=1 and ac3=1, AC-3 audio works for sure, so match() no longer warns.
# H.264 WITHOUT MEDIASOURCE (Opera or Chromium on Linux): page sends h264=0; when the wasm decoder has H.264
# (tv-wasm/decodoare.txt, HdsTransmisie.peWasm) the channel works on the wasm player, like MPEG-2: tv-verify
# and tv-start say "pe_wasm", and the session keeps in PMT the audio the decoder has (and AAC, if it has it).
#
# WINDOWS: the player sends the X-HDS-Window header (a random id on the tab). A session used by another window
# of the same browser is no longer silently replaced: start responds with "alta_fereastra" and the page asks; with
# take=1 the transmission moves to the new window. Stream requested by a window other than the session's: 409. Stream
# and start work only from a browser (cookie or "free" browser + CSRF header), never with ?token=: no key in the address.
# The stream does not respond to a foreign page: a <video src> cannot set the header, and a foreign fetch with a header
# requires CORS, which the route does not provide.
#
# ENCRYPTED CHANNELS (Components/HdsTransmisie.py, ENCRYPTED CHANNELS): with the hidden encrypted setting
# on No (default) start responds TEXT_CRIPTAT. With Yes, a start that must wait (CRIPTAT_ASTEAPTA) responds to the page
# {"wait": true, "seconds": n} and player.js asks again by itself, only for the last chosen channel; external players
# wait in the request (deferred response, at most EXTERN_ASTEPTARE_S), and when the wait would be longer or expires
# they receive 503 with Retry-After.
#
# EXTERNAL PLAYER FAST SWITCHING: a player jumping quickly between channels
# (PREA_REPEDE, pause between two starts) no longer receives 503 on the first attempt: the request waits just the
# same, at most EXTERN_REPEDE_S, and starts when the pause passes; a new request from the same player replaces it (last
# one wins). Manager rules remain the same (one session per key, encrypted ones serialized, only TV frequency on
# receivers with motor). A house device session carries its name (transmission list, on TV and in /tv).
#
# FOLLOW TV (Components/HdsTransmisie.py, FOLLOW TV): /api/tv-upcoming keeps the request open until the zap
# extension (or clock, at standby and deadline) notifies it; start with follow=1 takes the TV's CURRENT channel.
# Stops have a code in the page status (stopped.code). "Watch live" on a channel from another frequency, on a
# receiver with a motor or a single satellite tuner: verify() responds muta_tv (TV can switch to it; zap is done by
# the channel page) or, when a recording holds the tuner, the reason. External players do not move the TV.
#
# DECRYPTION (Components/HdsTransmisie.py, DECRYPTION): from 02.12.2026 (STM0212A, EXTERNAL PLAYERS LIKE ON 8001) an external
# player receives the stream of an encrypted channel as soon as recording starts, like on 8001 (first packets may be encrypted,
# while the key links the access module); when the CAM does not decrypt it, the session stops and the connection closes. Until
# then, the response was held until the image cleared (403 / 503 with text). The page sees the status in a_mea.decryption.
#
# PLAYER TEXTS: player.js has its own new texts in Romanian (TEXTS); upon serving, instead of the SEMN_TEXTE sign, their
# translations are placed in the menu language (TEXTE_PLAYER, same keys).
#
# AUDIO WARNING: the channel database may have different tracks than the channel currently has (Das Erste HD: only AC-3
# in database, three MP2 tracks and one AC-3 in PMT), so start only gives image warnings (MPEG-2 decoded in browser, unknown
# format). The audio one comes from the stream PMT: /api/tv-state, a_mea.warning (HdsTransmisie.avertizarePmt; null while
# PMT is not read), and player.js rebuilds the status row when it changes. The track list (a_mea.tracks) has language,
# type, and role (audio description, clear speech), all from PMT.
#
# STREAM: after the HTTP header (written by us, Connection: close, no length), the socket moves to the session thread
# (HdsTransmisie): Twisted no longer reads on it (pauseProducing; it doesn't read while a request is in progress anyway) and
# writes nothing; the thread receives a copy of the descriptor (os.dup) and writes the TS (with rewritten PAT). When the browser
# leaves or the session stops, the thread closes its copy, and on the main thread Twisted closes the connection
# (loseConnection).
#
# THREAD: render_* runs on the enigma2 thread; the channel list is at most MAX_CANALE rows. The file imports
# nothing from enigma2 on load: PC probes provide their manager (M) and enigma2 functions.

import os

MAX_CANALE = 400
# encrypted channels with the hidden setting encrypted set to No (default; Components/HdsTransmisie.py, CRIPTAT_OPRIT)
def N_(text):
	"""marks text for xgettext (po/Makefile.am --keyword=N_); translation is done at use, with _t"""
	return text


TEXT_CRIPTAT = N_("Canalele criptate nu se pot vedea încă în browser sau în alte playere. Merg canalele necriptate (FTA).")
EXTERN_ASTEPTARE_S = 30        # how long an external player's request remains open while waiting for an encrypted startup
URMEAZA_S = 25                 # long request of the page following the TV (HdsTransmisie.URMEAZA_S)
REF_MAXIM = 512                # how much is read from ref= in the long request (a file path on the TV can be long)
# player screen texts (player.js, TEXTS: same keys and same Romanian), translated at serving
TEXTE_PLAYER = {
	"schimba": N_("Se schimbă canalul..."),
	"muta": N_("Televizorul trece pe %s..."),
	"antena": N_("Antena se rotește..."),
	"decriptare": N_("Se decriptează..."),
	"nedecriptat": N_("Canalul e criptat și receptorul nu-l poate decripta acum (fără card sau fără drepturi pentru el)."),
	"decodare": N_("Browserul nu poate reda imaginea acestui canal. Încearcă din nou."),
	"decodare_m3u": N_("Browserul nu poate reda imaginea acestui canal. Încearcă din nou sau deschide-l într-un player din casă cu playlistul de mai jos."),
	"sunet": N_("Browserul nu poate reda sunetul acestui canal. Încearcă din nou."),
	"sunet_m3u": N_("Browserul nu poate reda sunetul acestui canal. Încearcă din nou sau deschide-l într-un player din casă cu playlistul de mai jos."),
	"hevc": N_("Acest browser nu poate decoda imaginea HEVC (H.265) a acestui canal, de pildă 4K pe 10 biți. Încearcă alt browser sau un player din casă."),
	"hevc_m3u": N_("Acest browser nu poate decoda imaginea HEVC (H.265) a acestui canal, de pildă 4K pe 10 biți. Deschide-l într-un player din casă cu playlistul de mai jos."),
	"h264": N_("Acest browser nu poate decoda imaginea H.264 a acestui canal (de pildă Opera sau Chromium pe Linux, fără codecurile video ale sistemului). Încearcă Chrome, Edge sau Firefox, sau un player din casă."),
	"h264_m3u": N_("Acest browser nu poate decoda imaginea H.264 a acestui canal (de pildă Opera sau Chromium pe Linux, fără codecurile video ale sistemului). Deschide-l în Chrome, Edge sau Firefox, sau într-un player din casă cu playlistul de mai jos."),
	"detalii": N_("Detalii"),
	"din_nou": N_("Pornește din nou"),
	"incearca": N_("Încearcă din nou"),
	"nu_a_trecut": N_("Televizorul nu a trecut pe acest canal."),
	"standby": N_("Receptorul e în standby."),
	"descriere_audio": N_("descriere audio"),
	"vorbire_clara": N_("vorbire clară"),
	# page messages: "Image is running." only while true frames arrive; frame guard message (player.js, frame guard)
	"imaginea_merge": N_("Imaginea merge."),
	"radio_live": N_("Radio în direct"),
	"radio_program": N_("Programul emisiunilor"),
	"radio_piesa": N_("Piesa și textul radio"),
	"radio_tehnic": N_("Date tehnice"),
	"radio_fara_text": N_("Nu a sosit încă niciun text radio."),
	"radio_fara_epg": N_("Postul nu transmite programul emisiunilor."),
	"radio_bare": N_("Vizualizatorul sunetului"),
	"radio_bare_asteapta": N_("Barele apar când începe sunetul."),
	"radio_bare_indisponibile": N_("Vizualizatorul nu este disponibil pentru acest flux."),
	"radio_sunet_blocat": N_("Apasă Redă pentru a porni sunetul și vizualizatorul."),
	"radio_urmeaza": N_("Urmează: %s"),
	"radio_retea": N_("Postul nu răspunde sau legătura cu el s-a întrerupt."),
	"radio_format": N_("Browserul nu poate reda formatul audio al acestui post."),
	"radio_nesecurizat": N_("Browserul blochează sunetul prin HTTP într-o pagină HTTPS. Deschide interfața receptorului prin HTTP sau alege un post cu adresă HTTPS."),
	"radio_asteptare": N_("Postul nu a început redarea. Încearcă din nou."),
	"fara_imagine": N_("Canalul nu trimite imagine acum."),
	# without stream PMT after player.js FARA_PMT_MS (HdsTransmisie, MISSING PMT)
	"fara_pmt": N_("Canalul nu trimite descrierea pistelor (imagine și sunet), deci browserul nu știe ce să redea. Încearcă din nou."),
	# names of sound track languages (LANGUAGES: code from PMT -> key)
	"l_deu": N_("Germană"),
	"l_eng": N_("Engleză"),
	"l_ron": N_("Română"),
	"l_fra": N_("Franceză"),
	"l_ita": N_("Italiană"),
	"l_spa": N_("Spaniolă"),
	"l_hun": N_("Maghiară"),
	"l_pol": N_("Poloneză"),
	"l_ces": N_("Cehă"),
	"l_tur": N_("Turcă"),
	"l_rus": N_("Rusă"),
	"l_ukr": N_("Ucraineană"),
	"l_nld": N_("Olandeză"),
	"l_por": N_("Portugheză"),
	"l_bul": N_("Bulgară"),
	"l_srp": N_("Sârbă"),
	"l_hrv": N_("Croată"),
	"l_ell": N_("Greacă"),
	"l_qaa": N_("Limba originală"),
	"l_mis": N_("Altă limbă"),
	"l_und": N_("Nedefinită"),
	"l_nar": N_("Descriere audio"),
	# scripts that failed to load
	"e_mpegts": N_("Biblioteca de redare nu s-a încărcat de pe receptor."),
	"e_wasm": N_("Decodorul MPEG-2 nu s-a încărcat de pe receptor."),
	# instead of e_wasm / wasm_oprit when the wasm decoder also has H.264 (textePlayer, tv-wasm/decodoare.txt)
	"e_wasm_toate": N_("Decodorul din browser nu s-a încărcat de pe receptor."),
	"e_sunet": N_("Decodorul de sunet nu s-a încărcat de pe receptor."),
	# tracks and subtitles
	"sunet_pista": N_("Sunet: %s"),
	"pista_nr": N_("pista %s"),
	"nu_merge": N_("nu merge în browser"),
	"sunet_canal": N_("Sunet: pista canalului"),
	"sub_numai_tv": N_("Subtitrare: numai pe canalul televizorului"),
	"sub_fara": N_("Subtitrare: -"),
	"sub_oprita": N_("Subtitrare: oprită"),
	"sub_aleasa": N_("Subtitrare: %s"),
	# bar below the image (buttons, titles, and their names for screen readers)
	"imaginea_canalului": N_("Imaginea canalului"),
	"pasi": N_("Pașii decriptării"),
	"comenzi": N_("Comenzile imaginii"),
	"volum": N_("Volumul"),
	"pista_audio": N_("Pista audio"),
	"pista_titlu": N_("Pista audio a imaginii din browser"),
	"subtitrarea": N_("Subtitrarea"),
	"sub_titlu": N_("Subtitrarea o desenează receptorul: se schimbă și pe televizor"),
	"afisaj": N_("Afișajul receptorului"),
	"afisaj_titlu": N_("Meniurile, bara de informații, subtitrarea și ghidul receptorului, peste imagine"),
	"afisaj_alt": N_("Afișajul e al canalului de pe televizor, nu al acestui canal"),
	"opreste": N_("Oprește"),
	"reda": N_("Redă"),
	"pauza": N_("Pune pauză"),
	"sunet_pornit": N_("Pornește sunetul"),
	"sunet_oprit": N_("Oprește sunetul"),
	"iesire": N_("Ieșire"),
	"ecran_intreg": N_("Ecran întreg"),
	"iesire_ecran": N_("Ieșire din ecranul întreg"),
	"m3u": N_("Descarcă playlist (M3U)"),
	"m3u_nota": N_("pentru un player din casă; acolo merg toate pistele de sunet"),
	# startup and transmission messages
	"se_porneste": N_("Se pornește..."),
	"acum": N_("Acum: %s"),
	"deconectat": N_("Browserul nu mai e conectat la receptor."),
	"raspuns_http": N_("Receptorul a răspuns neașteptat (HTTP %s)."),
	"nu_raspunde": N_("Receptorul nu răspunde."),
	"jeton": N_("Imaginea live merge numai cu browserul conectat: deschide pagina fără cheia din adresă."),
	"fara_mse": N_("Acest browser nu poate reda fluxul (îi lipsește MediaSource). Încearcă Chrome, Edge, Firefox sau Safari nou."),
	"oprita_setari": N_("Transmisia în browser e oprită din setări (Rețea și internet, Transmisie în rețea)."),
	"tv_gol": N_("Pe televizor nu merge acum niciun canal."),
	"neverificat": N_("Canalul nu se poate verifica."),
	"nu_merge_acum": N_("Canalul nu se poate reda acum în browser."),
	"nu_a_pornit": N_("Imaginea live nu a pornit."),
	"preia_aici": N_("Preia aici"),
	"apasa_reda": N_("Apasă ca să pornească redarea."),
	"fara_sunet": N_("Browserul a pornit imaginea fără sunet. Apasă ca să pornească și sunetul."),
	"oprita": N_("Transmisia s-a oprit."),
	"preluata": N_("Transmisia a fost preluată de altă fereastră."),
	"preia_inapoi": N_("Preia înapoi"),
	"mpeg2": N_("Imaginea acestui canal e MPEG-2: o decodează browserul."),
	# stream errors (cause in short; technical detail is under Details)
	"nu_transmite": N_("Receptorul nu mai transmite spre acest browser."),
	"refuzat": N_("Receptorul a refuzat fluxul (HTTP %s)."),
	"flux_oprit": N_("Fluxul s-a oprit de la receptor."),
	"legatura": N_("Legătura cu receptorul s-a întrerupt."),
	"wasm_oprit": N_("Decodorul MPEG-2 din browser nu a pornit."),
	"wasm_oprit_toate": N_("Decodorul din browser nu a pornit."),
	# channel started with unknown format switches to wasm player when PMT shows H.264 (same text as HdsTransmisie)
	"h264_wasm": N_("Imaginea acestui canal (H.264) se decodează în browser, pe procesorul calculatorului."),
	"format": N_("Browserul nu cunoaște formatul imaginii sau al sunetului."),
	"forma": N_("Fluxul are o formă pe care playerul nu o înțelege."),
	"cod4": N_("Browserul nu a putut deschide imaginea (n-a primit date pe care să le înțeleagă)."),
	"redare_browser": N_("Redarea s-a oprit în browser."),
	"redare": N_("Redarea s-a oprit."),
	# bar choices and playlist
	"pista_rea": N_("Pista nu s-a putut alege."),
	"sub_schimbata": N_("Subtitrarea s-a schimbat (și pe televizor)."),
	"sub_neschimbata": N_("Subtitrarea nu s-a putut schimba."),
	"alege_canal": N_("Alege întâi un canal."),
	"extern": N_("Imaginea din pagină s-a oprit, ca să se poată deschide în playerul extern."),
	"reia_aici": N_("Reia aici"),
	"pip_browser": N_("Imaginea se vede acum în fereastra mică a browserului."),
	"pip_inapoi": N_("Adu imaginea înapoi aici"),
	"m3u_gata": N_("Playlistul s-a descărcat (%s). Deschide-l într-un player din casă."),
	"m3u_rau": N_("Playlistul nu s-a putut descărca."),
	"m3u_http": N_("Playlistul nu s-a putut face (HTTP %s)."),
	# HTC0812A: HEVC channel in a browser without HEVC: panel with VLC button and steps (player.js, mesajHevc)
	"vlc": N_("Deschide în VLC"),
	"hevc_titlu": N_("Acest browser nu poate reda imaginea HEVC (H.265) a acestui canal, de obicei 4K. Ce poți face:"),
	"hevc_pas_vlc": N_("Apasă Deschide în VLC: se descarcă lista acestui canal (M3U). Deschide-o cu VLC sau Kodi, pe un aparat din rețeaua de acasă."),
	"hevc_pas_chrome": N_("Sau deschide pagina în Chrome la zi, pe un calculator cu placă video care decodează HEVC."),
	"hevc_pas_edge": N_("În Edge pe Windows, instalează din Microsoft Store HEVC Video Extensions, apoi redeschide pagina."),
	"hevc_pas_safari": N_("Pe Mac, iPhone sau iPad, Safari redă HEVC."),
}
SEMN_TEXTE = b"/*__TEXTE__*/null"
EXTERN_REPEDE_S = 6            # how long the request of an external player that changed the channel too quickly waits
TERMEN_TCP_S = 30
ANTET_FLUX = (b"HTTP/1.1 200 OK\r\n"
	b"Content-Type: video/mp2t\r\n"
	b"Cache-Control: no-store\r\n"
	b"X-Content-Type-Options: nosniff\r\n"
	b"Connection: close\r\n"
	b"Server: HDSatelit\r\n\r\n")
CSP_TV = (b"default-src 'self'; img-src 'self'; style-src 'unsafe-inline'; "
	b"script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; media-src 'self' blob: http: https:; connect-src 'self'; "
	b"worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
FISIER_JS = "mpegts.js"
FISIER_LICENTA = "mpegts-licenta.txt"
FISIER_PLAYER = "player.js"
FISIER_PLAYER_WASM = "hds-player.js"
FISIER_WORKER = "hds-worker.js"
FISIER_SUNET = "hds-sunet.js"
DOSAR_WASM = "tv-wasm"
# what is served from tv-wasm/ (any other name: 404): the decoder and its license texts
FISIERE_WASM = ("hdsdec.js", "hdsdec.wasm", "decodoare.txt", "ffmpeg-licenta.txt", "emscripten-licenta.txt",
	"musl-licenta.txt", "compiler-rt-licenta.txt", "dlmalloc-licenta.txt")
TIPURI_TV = (1, 0x11, 0x16, 0x19, 0x1F, 0x86, 0xC3)
TIPURI_RADIO = (2, 0x0A)


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _T(H=None):
	if H is not None:
		return H
	from Components import HdsTransmisie
	return HdsTransmisie


def _m(H=None, M=None):
	if M is not None:
		return M
	return _T(H).manager()


def peWasm(T, video, wasm, h264):
	"""`pe_wasm` in tv-verifica / tv-porneste response: channel image is decoded by the page's wasm player (MPEG-2 /
	MPEG-1, or H.264 in a browser without H.264 in MediaSource, when the wasm decoder has it:
	HdsTransmisie.peWasm). player.js chooses the player (mpegts.js or wasm) accordingly."""
	f = getattr(T, "peWasm", None)
	return bool(f(video, wasm, h264)) if f else False


def hevcFaraBrowser(video, hevc):
	"""`hevc_vlc` in tv-verifica / tv-porneste / tv-canale response (HTC0812A): channel image is HEVC, and the browser does not
	decode it (page sent hevc=0). player.js then shows the panel with the Open in VLC button (channel's M3U playlist)
	and steps (up-to-date Chrome, Edge with HEVC Video Extensions, Safari), not just the reason."""
	return (video or "").lower() == "h265" and not hevc


def codorPentru(T, video, hevc, h264=True):
	"""TRANSCODING FOR BROWSER (HTC0812A, Components/HdsTransmisie.py): port on which the receiver recodes the channel to
	H.264 for this browser, only when the image is HEVC, the browser does not decode it but decodes H.264, and the
	receiver has the encoder used by other images (transtreamproxy on Broadcom; on Dreambox DM900 / DM920 our program
	hds-recodor-dm, DMS0812A); otherwise None (page shows VLC panel)."""
	if not hevcFaraBrowser(video, hevc) or not h264:
		return None
	f = getattr(T, "transcodareBrowser", None)
	try:
		return f() if f else None
	except Exception as e:
		print("[tv_web] transcodarea: %r" % (e,))
		return None


def _cuCodor(codor):
	"""encoder= argument of match only when necessary (tests provide a match without it)."""
	return {"codor": True} if codor else {}


def argumente(request, chei=("ref", "id", "hevc", "h264", "ac3", "wasm", "permis", "standby", "sesiuni_max", "asteptare", "preia",
		"pid", "l", "grup", "nume", "urmeaza")):
	"""Request arguments as text: {key: text}, only known keys, without token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in chei:
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		text = str(v).strip()
		rez[cheie] = text
	return rez


def cineDinBrowser(browser, adresa):
	"""Browser key for sessions: its association or, for the "free" home browser, the address."""
	if not browser:
		return None
	if browser.get("id"):
		return "b:%s" % browser["id"]
	return "l:%s" % (adresa or browser.get("adresa") or "")


def numeCanal(ref):
	try:
		from enigma import eServiceCenter, eServiceReference
		r = eServiceReference(ref)
		info = eServiceCenter.getInstance().info(r)
		nume = info.getName(r) if info else ""
		return (nume or "").replace("\xc2\x86", "").replace("\xc2\x87", "").replace("\x86", "").replace("\x87", "")
	except Exception:
		return ""


def _refPagina(ref):
	# The common player in Channels also reads TV status, including when a stream is running on the receiver.
	from .canale_web import ref_publica
	return ref_publica(ref or "")


def _numePagina(nume):
	from .canale_web import curat
	return curat(nume)


# ---------------------------------------------------------------- status and channels

def stare(cine, H=None, M=None, ref_tv=None, nume_tv=None):
	"""For GET /api/tv-state."""
	T = _T(H)
	m = _m(H, M)
	d = m.stare()
	a_mea = m.sesiunePentru(cine) if cine else None
	oprita = m.oprite.get(cine) if cine else None
	if ref_tv is None:
		ref_tv = T.refTv()
	d.update({
		"result": True,
		"a_mea": a_mea.descriere(T.monoton()) if a_mea is not None else None,
		"oprita": {"motiv": oprita[0], "ora": int(oprita[1]), "cod": oprita[2] if len(oprita) > 2 else None}
			if (oprita and a_mea is None) else None,
		"tv": {"ref": _refPagina(ref_tv), "nume": _numePagina(nume_tv if nume_tv is not None else (numeCanal(ref_tv) if ref_tv else ""))},
		"asteptari": [[s, T.textDurata(s)] for s in T.ASTEPTARI_PERMISE_S],
		"in_standby": bool(T.inStandby()),
	})
	if a_mea is not None:
		d["a_mea"].update(dateRadio(a_mea.ref, a_mea.nume, a_mea, T, ref_tv))
	if a_mea is not None and ref_tv and T.refCurata(a_mea.ref) == T.refCurata(ref_tv):
		try:
			from Components import HdsVorbireTV, HdsSubtitrariAspect
			v = HdsVorbireTV.activ() or HdsVorbireTV.nativa()
			from Components import HdsDublaj
			if v and not HdsDublaj.ascuns():
				d["vorbire"] = {"text": HdsVorbireTV.textCurent(v), "aspect": HdsSubtitrariAspect.stare()}
		except Exception:
			pass
	return d


def dateRadio(ref, nume, ses=None, T=None, ref_tv=None):
	"""Short data of the session station, never of another channel on the TV."""
	T = T or _T()
	c = T.campuriRef(ref)
	radio = bool(c and c[0] in TIPURI_RADIO)
	if not radio:
		return {"radio": False}
	try:
		from . import radio_web
		serviciu = getattr(ses, "rec", None)
		if ref_tv and T.refCurata(ref_tv) == T.refCurata(ref):
			serviciu = T.serviciuTv()
		controlor = getattr(ses, "dab_controlor", None)
		receptie_flux = controlor.receptie_web(ref) if controlor is not None else None
		d = radio_web.stare_flux(ref, nume, serviciu, getattr(ses, "piste", None), receptie_flux=receptie_flux)
		return {"radio": True, "radio_date": d}
	except Exception:
		# Optional data does not stop the sound; no log with URL references.
		return {"radio": True, "radio_date": {"date": {"ref": ref, "nume": nume}, "texte": {"nume": nume}}}


def _continut(ref):
	from enigma import eServiceCenter, eServiceReference
	lista = eServiceCenter.getInstance().list(eServiceReference(ref))
	if lista is None:
		return []
	return lista.getContent("SN", False) or []


def _radacinaTv():
	try:
		from Screens.InfoBar import InfoBar
		sl = getattr(InfoBar.instance, "servicelist", None) if InfoBar.instance is not None else None
		root = sl.getRoot() if sl is not None else None
		return root.toString() if root is not None else None
	except Exception:
		return None


def interogareTransponder(ref, T):
	tp = T.transponder(ref)
	if tp is None:
		return None
	return "1:7:1:0:0:0:0:0:0:0:(channelID == %08x%04x%04x) ORDER BY name" % tp


def canale(H=None, M=None, ref_tv=None, continut=None, radacina=None, hevc=False, ac3=False, serviciu=None, baza=None,
		wasm=False, h264=True):
	"""For GET /api/tv-channels: first channels on the TV frequency (always work, tuner is shared), then
	those in the TV list, each with running now or the reason. Codec only for those that work. `wasm`
	= browser has wasm player (MPEG-2 channels work); `h264` False = browser does not decode H.264 (h264=0)."""
	T = _T(H)
	m = _m(H, M)
	continut = continut or _continut
	if ref_tv is None:
		ref_tv = T.refTv()
	rez, vazute = [], set()

	def adauga(ref, nume, sursa):
		curata = T.refCurata(ref)
		if curata is None or curata in vazute or len(rez) >= MAX_CANALE:
			return
		tip = T.campuriRef(curata)[0]
		if tip not in TIPURI_TV and tip not in TIPURI_RADIO:
			return
		vazute.add(curata)
		rez.append({"ref": curata, "nume": nume or curata, "radio": tip in TIPURI_RADIO, "sursa": sursa})

	if ref_tv:
		q = interogareTransponder(ref_tv, T)
		try:
			for ref, nume in (continut(q) if q else []):
				adauga(ref, nume, "frecventa")
		except Exception as e:
			print("[tv_web] canalele frecventei: %s" % type(e).__name__)
	if radacina is None:
		radacina = _radacinaTv()
	if radacina:
		try:
			for ref, nume in continut(radacina):
				adauga(ref, nume, "lista")
		except Exception as e:
			print("[tv_web] lista televizorului: %s" % type(e).__name__)
	if serviciu is None:
		serviciu = T.serviciuTv()
	for c in rez:
		ok, motiv = m.verificaCanal(c["ref"]) if c["sursa"] != "frecventa" else (True, None)
		if ok:
			info = T.infoCanal(c["ref"], serviciu, ref_tv, baza=baza)
			codor = codorPentru(T, info["video"], hevc, h264)
			merge, text = T.potrivire(info["video"], info["audio"], hevc, ac3, wasm, h264, **_cuCodor(codor))
			if c["radio"] and not info["video"]:
				merge, text = True, ""
			c.update({"merge": bool(merge), "motiv": "" if merge else text, "avertizare": text if merge else "",
				"video": info["video"], "audio": info["audio"],
				"hevc_vlc": not merge and hevcFaraBrowser(info["video"], hevc), "transcodat": bool(merge and codor)})
		else:
			c.update({"merge": False, "motiv": motiv, "avertizare": "", "video": "", "audio": []})
		c["pe_tv"] = bool(ref_tv) and T.refCurata(ref_tv) == c["ref"]
	return {"result": True, "tv": T.refCurata(ref_tv) if ref_tv else "", "canale": rez}


# ---------------------------------------------------------------- commands

def porneste(argumente_, cine, browser_nume, adresa, H=None, M=None, ref_tv=None, serviciu=None, baza=None,
		fereastra=""):
	"""POST /api/tv-start. `fereastra` = X-HDS-Fereastra header; `take=1` = user chose to take the transmission
	from another window of this browser; `wasm=1` = page has wasm player (MPEG-2 image is decoded in
	browser); `next=1` = page follows the TV: channel is the TV's NOW channel (no ref, chosen here)."""
	T = _T(H)
	m = _m(H, M)
	urmeaza = argumente_.get("urmeaza") == "1"
	if ref_tv is None:
		ref_tv = T.refTv()
	if urmeaza:
		# `ref` in response = what is on the TV: page is waiting for something else (does not retry the same thing)
		if not ref_tv:
			return {"result": False, "fara_canal": True, "ref": "", "message": _t("Pe televizor nu merge acum niciun canal.")}
		ref = T.refCurata(ref_tv)
		if ref is None:
			return {"result": False, "fara_canal": True, "ref": _refPagina(ref_tv),
				"message": _t("Pe televizor merge acum ceva ce nu se poate transmite în browser.")}
	else:
		ref = T.refCurata(argumente_.get("ref", ""))
		if ref is None:
			return {"result": False, "message": _t("Alege un canal din listă.")}
	hevc = argumente_.get("hevc") == "1"
	ac3 = argumente_.get("ac3") == "1"
	wasm = argumente_.get("wasm") == "1"
	h264 = argumente_.get("h264") != "0"   # old page, no parameter: as before
	if serviciu is None:
		serviciu = T.serviciuTv()
	info = T.infoCanal(ref, serviciu, ref_tv, baza=baza)
	codor = codorPentru(T, info["video"], hevc, h264)
	merge, text = T.potrivire(info["video"], info["audio"], hevc, ac3, wasm, h264, **_cuCodor(codor))
	nume = numeCanal(ref) or ref
	if not merge:
		return {"result": False, "message": text, "nume": nume, "ref": ref,
			"hevc_vlc": hevcFaraBrowser(info["video"], hevc)}
	# h264=False only when page sent h264=0 (session then puts H.264 on the wasm player, if the decoder has it)
	# ZAP1: next = page following the TV (at zap its transmission leaves the tuner before the new channel)
	# HTC0812A: HEVC channel recoded by receiver encoder (codorPentru): session source is transtreamproxy
	ses, motiv = m.porneste(ref, nume, cine, browser_nume, adresa, ac3=ac3, fereastra=fereastra,
		preia=argumente_.get("preia") == "1", wasm=wasm, urmeaza=urmeaza, **dict(({} if h264 else {"h264": False}),
		**({"transcodare": {"port": codor}} if codor else {})))
	if ses is None:
		if motiv == T.ALTA_FEREASTRA:
			return {"result": False, "alta_fereastra": True,
				"message": _t("Transmisia e folosită în altă fereastră a acestui browser. O preiei aici?")}
		if motiv == T.PREA_REPEDE:
			# page retries by itself after `ms` (remaining time of the pause between two startups)
			ms = m.msPanaLaPornire() if hasattr(m, "msPanaLaPornire") else 2000
			return {"result": False, "repede": True, "ms": ms, "nume": nume, "ref": ref,
				"message": _t("Canalele se schimbă prea repede. Se reîncearcă peste o clipă.")}
		if motiv == T.CRIPTAT_OPRIT:
			return {"result": False, "criptat": True, "message": _t(TEXT_CRIPTAT)}
		if motiv == T.CRIPTAT_ASTEAPTA:
			# player.js asks again by itself after `secunde`, only for the last chosen channel
			return {"result": False, "asteapta": True, "secunde": max(1, m.secundeCriptat()), "nume": nume, "ref": ref,
				"message": _t("Canalul pornește în câteva secunde.")}
		# recoding does not start (service stopped, encoder busy): page shows VLC panel; other refusal (standby,
		# session limit, memory) keeps its message
		nu_porneste = getattr(T, "TEXT_TRANSCODARE_NU", None)
		hevc_vlc = bool(codor) and nu_porneste is not None and motiv in (nu_porneste, _t(nu_porneste))
		return {"result": False, "message": motiv, "nume": nume, "ref": ref, "hevc_vlc": hevc_vlc}
	# SOUND WARNING (above): from PMT when the session has already read it (resumed session), otherwise only image warning
	if codor:
		avertizare = text
	elif getattr(ses, "pmt_citit", False) and hasattr(T, "avertizarePmt"):
		avertizare = T.avertizarePmt(ses.video, ses.piste, ses.ac3, ses.wasm, *([] if h264 else [False]))
	else:
		avertizare = T.potrivire(info["video"], [], hevc, ac3, wasm, h264)[1]
	# recoded: browser receives H.264 + AAC (player.js chooses mpegts.js based on "video")
	video = "h264" if codor else info["video"]
	rez = {"result": True, "id": ses.id, "ref": ses.ref, "nume": ses.nume, "avertizare": avertizare,
		"video": video, "audio": ["AAC"] if codor else info["audio"], "urmeaza": urmeaza, "transcodat": bool(codor),
		"pe_wasm": peWasm(T, video, wasm, h264),
		"pe_tv": bool(ref_tv) and T.refCurata(ref_tv) == ses.ref, "decriptare": getattr(ses, "decriptare", None)}
	rez.update(dateRadio(ses.ref, ses.nume, ses, T, ref_tv))
	return rez


def opreste(argumente_, cine, H=None, M=None, fereastra=""):
	"""POST /api/tv-stop: a session by ID (from session list) or this browser's session."""
	m = _m(H, M)
	sid = argumente_.get("id", "")
	if not sid:
		ses = m.sesiunePentru(cine) if cine else None
		if ses is not None and fereastra and getattr(ses, "fereastra", "") != fereastra:
			return {"result": True, "message": _t("Nu transmite nimic spre această fereastră.")}
		if ses is None:
			return {"result": True, "message": _t("Nu transmite nimic spre acest browser.")}
		sid = ses.id
	if m.opreste(sid, _t("Transmisia a fost oprită din pagină.")):
		m.oprite.pop(cine, None)
		return {"result": True, "message": _t("Transmisia s-a oprit.")}
	return {"result": False, "message": _t("Transmisia nu mai există. Reîncarcă pagina.")}


def seteaza(argumente_, H=None, config=None, salveaza=None):
	"""POST /api/tv-set: a foreign value changes nothing."""
	T = _T(H)
	if config is None:
		T.initConfig()
		from Components.config import config as cfg
		config = cfg.hds_transmisie
	schimbat = []
	for cheie, permise in (("permis", ("0", "1")), ("standby", ("0", "1")), ("sesiuni_max", T.SESIUNI_PERMISE),
			("asteptare", tuple(str(s) for s in T.ASTEPTARI_PERMISE_S))):
		v = argumente_.get(cheie)
		if v is None:
			continue
		if v not in permise:
			return {"result": False, "message": _t("Valoare necunoscută.")}
		element = getattr(config, cheie)
		element.value = (v == "1") if cheie in ("permis", "standby") else v
		element.save()
		schimbat.append(cheie)
	if not schimbat:
		return {"result": False, "message": _t("Nimic de schimbat.")}
	if salveaza is None:
		from Components.config import configfile
		salveaza = configfile.save
	salveaza()
	return {"result": True, "message": _t("Salvat.")}


def verifica(argumente_, cine, H=None, M=None, ref_tv=None, serviciu=None, baza=None):
	"""GET /api/tv-check: does the channel work now in the browser (same checks as startup, without recording) and in an
	external player (VLC also plays MPEG-2, so there only tuner, antenna, limits, and memory matter)."""
	T = _T(H)
	from . import radio_live_web
	ref_online = radio_live_web.online_ref(argumente_.get("ref", ""))
	if ref_online:
		return {"result": True, "merge": True, "online": True, "radio": True,
			"ref": argumente_["ref"], "nume": "", "extern": False, "pe_tv": False,
			"motiv": "", "avertizare": "", "video": "", "audio": []}
	m = _m(H, M)
	ref = T.refCurata(argumente_.get("ref", ""))
	if ref is None:
		return {"result": False, "message": _t("Alege un canal din listă.")}
	if ref_tv is None:
		ref_tv = T.refTv()
	if serviciu is None:
		serviciu = T.serviciuTv()
	ok, motiv = m.poateIncepe(ref, cine)
	# "Watch live" on a channel the transmission cannot take without the TV (motor, single tuner): can the TV switch
	# to it? (None = not the case)
	mutare = m.mutareTv(ref, cine) if (not ok and hasattr(m, "mutareTv")) else None
	info = T.infoCanal(ref, serviciu, ref_tv, baza=baza)
	codor = codorPentru(T, info["video"], argumente_.get("hevc") == "1", argumente_.get("h264") != "0")
	merge, text = T.potrivire(info["video"], info["audio"], argumente_.get("hevc") == "1", argumente_.get("ac3") == "1",
		argumente_.get("wasm") == "1", argumente_.get("h264") != "0", **_cuCodor(codor))
	if codor and merge:
		# recoded by receiver: browser receives H.264 + AAC
		info = dict(info, video="h264", audio=["AAC"])
	rez = {"result": True, "ref": ref, "nume": numeCanal(ref) or ref, "video": info["video"], "audio": info["audio"],
		"transcodat": bool(codor and merge),
		"pe_tv": bool(ref_tv) and T.refCurata(ref_tv) == ref, "extern": bool(ok), "extern_motiv": "" if ok else motiv,
		"pe_wasm": peWasm(T, info["video"], argumente_.get("wasm") == "1", argumente_.get("h264") != "0")}
	if not ok and mutare is not None and not mutare[0]:
		rez.update({"merge": False, "motiv": mutare[1], "ocupat": True, "avertizare": ""})
	elif not ok and mutare is not None and merge:
		rez.update({"merge": False, "muta_tv": True, "motiv": motiv, "avertizare": text})
	elif not ok and mutare is not None:
		rez.update({"merge": False, "motiv": text, "avertizare": "",
			"hevc_vlc": hevcFaraBrowser(info["video"], argumente_.get("hevc") == "1")})
	elif not ok:
		rez.update({"merge": False, "motiv": motiv, "avertizare": ""})
	elif not merge:
		rez.update({"merge": False, "motiv": text, "avertizare": "",
			"hevc_vlc": hevcFaraBrowser(info["video"], argumente_.get("hevc") == "1")})
	else:
		rez.update({"merge": True, "motiv": "", "avertizare": text})
	rez.update(dateRadio(ref, rez["nume"], T=T, ref_tv=ref_tv))
	# (12.11.2026) without Stream Relay in browser: any channel comes from the tuner, decrypted by the receiver (SoftCSA for ICAM) an
	# MPEG-2 channel passes as "running" when the page sends wasm=1 (has wasm player); the stream is the same, only the playback
	# in the page differs (player.js chooses player based on "video")
	return rez


def urmeaza(ref_stiut, standby_stiut, cheie, scrie, H=None, M=None, nume_canal=None):
	"""GET /api/tv-upcoming: -> (response on the spot, None) when the TV is no longer on `ref_stiut` / `standby_stiut`
	(or there are already too many long requests: "full", page asks again in a second), otherwise (None, (entry,
	ready)): response is sent by write(dict) later, once (after a zap, at standby, at URMEAZA_S).
	`cheie` = (browser, window): a new request from the same window replaces the old one."""
	T = _T(H)
	m = _m(H, M)
	nume_canal = nume_canal or numeCanal

	def raspuns(ref, standby, plin=False):
		d = {"result": True, "tv": {"ref": _refPagina(ref), "nume": _numePagina(nume_canal(ref) if ref else "")}, "in_standby": bool(standby)}
		if plin:
			d["plin"] = True
		return d

	ref, standby = m.starePentruUrmarire()
	if ref_stiut == _refPagina(ref):
		ref_stiut = ref  # opaque identifier of the current channel does not mean a channel change
	if not T._acelasiTv(ref, ref_stiut) or standby != bool(standby_stiut):
		return raspuns(ref, standby), None
	gata = [False]

	def la_tv(ref_nou, standby_nou):
		if gata[0]:
			return
		gata[0] = True
		scrie(raspuns(ref_nou, standby_nou))

	u = m.urmaresteTv(la_tv, ref_stiut, bool(standby_stiut), URMEAZA_S, cheie)
	if u is None:
		return raspuns(ref, standby, plin=True), None
	return None, (u, gata)


def argLung(request, nume, maxim=REF_MAXIM):
	"""A full request argument (arguments() cuts at 64), at most `maxim` characters; '' if missing."""
	v = (getattr(request, "args", None) or {}).get(nume)
	if not v:
		return ""
	x = v[0]
	return (x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x))[:maxim].strip()


def alegePista(argumente_, cine, H=None, M=None):
	"""POST /api/tv-track?pid=: audio track of this browser's stream; page reconnects the stream after response."""
	m = _m(H, M)
	ok, motiv = m.alegePista(cine, argumente_.get("pid", ""))
	if not ok:
		return {"result": False, "message": motiv}
	return {"result": True, "message": _t("Pista aleasă. Imaginea se reconectează.")}


def _refsDinText(text, T, maxim):
	rez, vazute = [], set()
	for bucata in (text or "").split(","):
		r = T.refCurata(bucata.strip())
		if r is not None and r not in vazute:
			vazute.add(r)
			rez.append(r)
			if len(rez) >= maxim:
				break
	return rez


def m3u(argumente_, corp, cine, browser_nume, gazda, H=None, A=None, nume_canal=None):
	"""POST /api/tv-m3u: playlist for external players. `ref=` a channel (DURATA_CANAL_S key) or, in body,
	`channels=r1,r2,...` with `group=` and `name=` (list filtered from channel page, DURATA_LISTA_S key). ->
	(code, text or error dict, filename). API token never enters the file: addresses have their own key."""
	T = _T(H)
	if A is None:
		from . import acces_extern as A
	nume_canal = nume_canal or numeCanal
	if not A.gazdaBuna(gazda):
		return 400, {"result": False, "message": _t("Adresa receptorului din cerere nu e bună.")}, None
	ref = T.refCurata(argumente_.get("ref", ""))
	if ref is not None:
		refs, fel = [ref], "canal"
	else:
		refs, fel = _refsDinText((corp or {}).get("canale", ""), T, A.MAX_CANALE), "lista"
	if not refs:
		return 400, {"result": False, "message": _t("Alege un canal din listă.")}, None
	canale = [(r, nume_canal(r) or r) for r in refs]
	grup = (corp or {}).get("grup") or argumente_.get("grup") or ""
	eticheta = (corp or {}).get("nume") or argumente_.get("nume") or (canale[0][1] if fel == "canal" else grup)
	cheie_text, _c = A.magazin().creeaza(fel, refs, cine or "", browser_nume or "", eticheta)
	text = A.textM3u(gazda, cheie_text, canale, grup)
	parti = [canale[0][1]] if fel == "canal" else ["hdsatelit", eticheta or "canale"]
	return 200, text, A.numeFisier(parti)


def accesLista(A=None, AW=None):
	"""GET /api/tv-access: provided playlists (without devices) and home devices, without keys. For a device whose
	playlist from memory is cut (aparate_web.MAX_CANALE_APARAT): "cut": [channels in playlist, channels in source]."""
	if A is None:
		from . import acces_extern as A
	if AW is None:
		from . import aparate_web as AW
	m = A.magazin()
	aparate = m.aparate()
	for a in aparate:
		c = m.aparat(a["id"])
		stare = AW.starePlaylist(c.sursa) if c is not None and c.sursa else None
		if stare is not None and stare[1] > stare[0]:
			a["taiat"] = list(stare)
	return {"result": True, "adrese": m.lista(cu_aparate=False), "aparate": aparate, "max_aparate": A.MAX_APARATE,
		"max_canale": AW.MAX_CANALE_APARAT}


def accesRevoca(argumente_, A=None, H=None, M=None):
	"""POST /api/tv-access-revoke?id=: key no longer opens anything, and its ongoing transmission ("x:<id>" session) stops
	on the spot."""
	if A is None:
		from . import acces_extern as A
	m = A.magazin()
	id_ = argumente_.get("id", "")
	aparat = m.aparat(id_) is not None
	if m.revoca(id_):
		if aparat:
			mesaj = _t("Aparatul a fost revocat. Adresele lui nu mai merg.")
		else:
			mesaj = _t("Adresa a fost revocată. Playlisturile cu ea nu mai merg.")
		try:
			mg = _m(H, M)
			ses = mg.sesiunePentru("x:" + id_)
			if ses is not None:
				mg.opreste(ses.id, mesaj)
		except Exception as e:
			print("[tv_web] transmisia cheii revocate: %r" % (e,))
		return {"result": True, "message": mesaj}
	return {"result": False, "message": _t("Adresa nu mai există.")}


# ---------------------------------------------------------------- stream

def predaSoclul(request, ses, m, scrie=None, H=None, antet=None):
	"""Writes stream header to request socket and hands it to session thread. -> True if it worked."""
	transport = getattr(request, "transport", None) or getattr(getattr(request, "channel", None), "transport", None)
	if transport is None or not hasattr(transport, "fileno"):
		return False
	try:
		fd = os.dup(transport.fileno())
	except (OSError, ValueError):
		return False
	try:
		transport.pauseProducing()
	except Exception:
		pass
	canal = getattr(request, "channel", None)
	if canal is not None and hasattr(canal, "setTimeout"):
		try:
			canal.setTimeout(None)
		except Exception:
			pass
	_pazesteSoclul(fd)
	scrie = scrie or _T(H).trimiteTot
	if not scrie(fd, antet or ANTET_FLUX):
		try:
			os.close(fd)
		except OSError:
			pass
		return False

	def la_plecare():
		try:
			transport.loseConnection()
		except Exception:
			pass

	if not m.ataseaza(ses, fd, la_plecare):
		try:
			os.close(fd)
		except OSError:
			pass
		la_plecare()
		return False
	return True


def _pazesteSoclul(fd):
	"""TCP_USER_TIMEOUT and keepalive: a phone that left Wi-Fi releases the tuner in tens of seconds, not in 15
	minutes. Options the kernel doesn't have are skipped."""
	import socket
	import sys
	try:
		s = socket.socket(fileno=os.dup(fd))
	except Exception:
		return
	try:
		s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
		linux = sys.platform.startswith("linux")
		for nume, numar_linux, valoare in (("TCP_USER_TIMEOUT", 18, TERMEN_TCP_S * 1000), ("TCP_KEEPIDLE", 4, 20),
				("TCP_KEEPINTVL", 5, 5), ("TCP_KEEPCNT", 6, 2)):
			opt = getattr(socket, nume, None)
			if opt is None and linux:
				opt = numar_linux
			if opt is not None:
				try:
					s.setsockopt(socket.IPPROTO_TCP, opt, valoare)
				except OSError:
					pass
	except Exception:
		pass
	finally:
		s.close()


def _caleFisier(*parti):
	return os.path.join(os.path.dirname(os.path.abspath(__file__)), *parti)


# ---------------------------------------------------------------- routes

OSD_FIRE_MAX = 3
OSD_TERMEN_S = 6
_osd_fire = [0]


def _strat(O=None):
	if O is not None:
		return O
	from . import osd_strat
	return osd_strat.strat()


def fereastraDin(request):
	"""Window ID (X-HDS-Fereastra header): letters and digits, at most 32; otherwise ''."""
	from . import plugin as P
	v = P._antet(request, b"x-hds-fereastra") or ""
	return v if (0 < len(v) <= 32 and v.isalnum()) else ""


def corpLista(request):
	"""Long fields of POST /api/tv-m3u (channel list), taken directly from request.args (arguments() cuts at 64)."""
	rez = {}
	for cheie, maxim in ((b"canale", 64 * 1024), (b"grup", 80), (b"nume", 80)):
		v = (getattr(request, "args", None) or {}).get(cheie)
		if v:
			x = v[0]
			rez[cheie.decode("ascii")] = (x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x))[:maxim]
	return rez


def fereastraStrat(S):
	"""Text of x-hds-video header: image window on TV (osd_strat.Layer.window, percentages), or None when
	unknown (no /proc/stb/vmpeg nodes; a test layer without it)."""
	f = getattr(S, "fereastra", None)
	if f is None:
		return None
	try:
		v = f()
		if v is None:
			return None
		from . import osd_strat
		return osd_strat.textFereastra(v)
	except Exception as e:
		print("[tv_web] fereastra imaginii nu s-a citit: %r" % (e,))
		return None


def textSubtitrareWeb():
	"""Only the visible live subtitle window; no OCR history or preview window."""
	try:
		from Components import HdsSubtitrariAspect
		if not HdsSubtitrariAspect.initConfig().hds_web_text.value:
			return False, ""
		from Screens.InfoBar import InfoBar
		from enigma import eSubtitleWidget
		window = getattr(InfoBar.instance, "subtitle_window", None)
		text = eSubtitleWidget.getWebText(window.instance) if window is not None else ""
		return True, str(text).encode("utf-8", "replace")[:2048].decode("utf-8", "ignore")
	except (ImportError, AttributeError, RuntimeError):
		return False, ""


def scrieOsd(request, rez, fereastra=None):
	"""Layer response (on enigma2 thread): 200 with gzip BGRA, 304, or JSON error. `fereastra` (fereastraStrat): on
	any response, in x-hds-video header; on 304 it also tells the page the list closed when the layer stopped
	changing (evideo.cpp puts full screen at 100 ms after the window screen disappeared)."""
	request.setHeader(b"cache-control", b"no-store, private")
	cod = rez.get("cod")
	if cod in (200, 304):
		import base64
		on, text = textSubtitrareWeb()
		request.setHeader(b"x-hds-caption-on", b"1" if on else b"0")
		request.setHeader(b"x-hds-caption", base64.b64encode(text.encode("utf-8")))
	if fereastra:
		request.setHeader(b"x-hds-video", fereastra.encode("ascii"))
	if cod == 304:
		request.setResponseCode(304)
		request.setHeader(b"etag", rez["etag"].encode("ascii"))
		request.setHeader(b"cache-control", b"no-store")
		return b""
	if cod != 200:
		import json
		request.setResponseCode(cod or 503)
		request.setHeader(b"content-type", b"application/json; charset=utf-8")
		return json.dumps({"result": False, "message": rez.get("mesaj") or _t("Stratul nu se poate citi acum.")},
			ensure_ascii=False).encode("utf-8")
	l, h = rez["marime"]
	request.setResponseCode(200)
	request.setHeader(b"content-type", b"application/octet-stream")
	request.setHeader(b"content-encoding", b"gzip")
	request.setHeader(b"cache-control", b"no-store")
	request.setHeader(b"x-content-type-options", b"nosniff")
	request.setHeader(b"etag", rez["etag"].encode("ascii"))
	request.setHeader(b"x-hds-osd", ("%dx%d" % (l, h)).encode("ascii"))
	request.setHeader(b"x-hds-osd-gol", b"1" if rez.get("gol") else b"0")
	return rez["date"]


def osdPeFir(request, S, latime, etag, amanat, asteptare=None, reactor_=None):
	"""Layer verification on a thread (P._WaitCapture: result comes back on enigma2 thread via a pipe and a eTimer,
	not via reactor.callLater or callFromThread, which in the image reactor can let the loop sleep)."""
	if asteptare is None:
		from . import plugin as P
		asteptare = P._AsteptareCaptura
	if reactor_ is None:
		try:
			from twisted.internet import reactor as reactor_
		except ImportError:   # PC tests provide a wait that doesn't need a reactor
			reactor_ = None
	_osd_fire[0] += 1
	gata = [False]

	def _incheie(corp):
		if gata[0]:
			return
		gata[0] = True
		_osd_fire[0] = max(0, _osd_fire[0] - 1)
		try:
			if corp:
				request.write(corp)
			request.finish()
		except Exception as e:
			print("[tv_web] stratul: raspunsul nu a plecat (client plecat?): %r" % (e,))

	def _rezultat(rez):
		if gata[0]:
			return
		# current window, when the response leaves (verification took time)
		_incheie(scrieOsd(request, rez, fereastraStrat(S)))

	def _eroare(mesaj):
		print("[tv_web] stratul: %s" % mesaj)
		_incheie(scrieOsd(request, {"cod": 500, "mesaj": _t("Eroare la citirea stratului.")}))

	def _termen():
		_incheie(scrieOsd(request, {"cod": 504, "mesaj": _t("Stratul nu s-a citit la timp.")}))

	try:
		asteptare(reactor_, lambda: S.cadru(latime, etag), _rezultat, _eroare, _termen, OSD_TERMEN_S, 50).porneste()
	except Exception as e:
		_osd_fire[0] = max(0, _osd_fire[0] - 1)
		print("[tv_web] stratul: firul nu a pornit: %r" % (e,))
		return scrieOsd(request, {"cod": 500, "mesaj": _t("Eroare la citirea stratului.")})
	return amanat


ANTET_FLUX_EXTERN = (b"HTTP/1.1 200 OK\r\n"
	b"Content-Type: video/mp2t\r\n"
	b"Cache-Control: no-store\r\n"
	b"Connection: close\r\n"
	b"Server: HDSatelit\r\n\r\n")


def verificaExtern(request, H=None, A=None, noteaza=True):
	"""Checks for /tv-external/<key>/<channel>.ts address that start nothing, same for GET and HEAD: ->
	(None, client address, key, reference) when address is valid, otherwise (code, human-readable text, None, None):
	403 from outside local network, 404 wrong address, 403 wrong, revoked, expired key or channel not in playlist.
	note=False (HEAD): key usage time does not change."""
	from . import plugin as P
	T = _T(H)
	if A is None:
		from . import acces_extern as A
	adresa = P._adresaClient(request) or ""
	if not P._esteAdresaLocala(adresa):
		return 403, _t("Acces permis doar din rețeaua locală."), None, None
	rest = [p.decode("ascii", "replace") if isinstance(p, bytes) else p for p in (getattr(request, "postpath", None) or []) if p]
	if len(rest) != 2 or not rest[1].endswith(".ts"):
		return 404, _t("Adresa nu e bună."), None, None
	ref = T.refCurata(A.refDinCod(rest[1][:-3]) or "")
	if ref is None:
		return 404, _t("Adresa nu e bună."), None, None
	cheie, motiv = A.magazin().verifica(rest[0], ref, noteaza=noteaza)
	if cheie is None:
		return 403, motiv, None, None
	return None, adresa, cheie, ref


def fluxExtern(request, H=None, M=None, A=None, amanat=None, termen=None):
	"""GET /tv-external/<key>/<channel>.ts. -> (None, deferred) when stream has started, otherwise (code, human-readable
	text). Session has its own client key ("x:<id>"), separate from browser's: a switch in Kodi replaces only
	this key's session. If session limit stops it and the other session is the browser's that provided the key, but
	with no one watching, that one stops; with someone in front of the image the response is 503 with the reason
	(nothing stolen). ENCRYPTED CHANNEL that must wait (CRIPTAT_ASTEAPTA): (None, deferred) and request remains open
	until its turn, at most EXTERN_ASTEPTARE_S (`termen` = manager clock until when, set at first attempt); then
	start is attempted again via the same function. When waiting would exceed the deadline: 503 with Retry-After
	(request.hds_retry). Same for PREA_REPEDE (fast switches): waits at most EXTERN_REPEDE_S."""
	T = _T(H)
	m = _m(H, M)
	cod, adresa_sau_motiv, cheie, ref = verificaExtern(request, H, A)
	if cod is not None:
		return cod, adresa_sau_motiv
	adresa = adresa_sau_motiv
	cine = "x:" + cheie.id
	if cheie.fel == "aparat" and cheie.nume:
		eticheta = cheie.nume              # the device in the house, with the human-given name
	else:
		eticheta = _t("Player extern") + (" (%s)" % cheie.proprietar_nume if cheie.proprietar_nume else "")
	nume = numeCanal(ref) or ref
	ses, motiv = m.porneste(ref, nume, cine, eticheta, adresa, ac3=True, extern=True)
	if ses is None and motiv not in (T.PREA_REPEDE, T.CRIPTAT_OPRIT, T.CRIPTAT_ASTEAPTA):
		# only when refusal comes from session limit and one of them is the browser's that provided the key; a refusal for another
		# reason (engine, standby, memory, transmission stopped from settings) stops nothing
		a_lui = m.sesiunePentru(cheie.proprietar) if cheie.proprietar else None
		alte = [s for s in m.vii() if s.cine != cine]
		la_limita = a_lui is not None and a_lui in alte and len(alte) >= m.setari.sesiuniMax()
		if la_limita:
			ok_canal, motiv_canal = m.verificaCanal(ref, a_lui)
			if not ok_canal:
				motiv = motiv_canal      # channel does not work anyway (antenna, tuner): nothing to stop
			elif not a_lui.cu_client:
				m.opreste(a_lui.id, _t("Transmisia a trecut în playerul extern."))
				ses, motiv = m.porneste(ref, nume, cine, eticheta, adresa, ac3=True, extern=True)
			else:
				motiv = _t("Transmisia e folosită acum în browser. Oprește imaginea din pagină și deschide din nou canalul.")
	# after session limit (second start, the one after stopping the unused browser session, can also wait)
	if termen is not None and motiv in (T.CRIPTAT_ASTEAPTA, T.PREA_REPEDE) and m.ceas() < termen:
		return _asteaptaExtern(request, H, M, A, amanat, m, cine, termen)
	if motiv == T.CRIPTAT_ASTEAPTA:
		secunde = m.secundeCriptat()
		if termen is None and secunde <= EXTERN_ASTEPTARE_S:
			return _asteaptaExtern(request, H, M, A, amanat, m, cine, m.ceas() + EXTERN_ASTEPTARE_S)
		request.hds_retry = max(2, secunde)
		return 503, _t("Canalul pornește în câteva secunde. Deschide-l din nou puțin mai târziu.")
	if motiv == T.PREA_REPEDE:
		if termen is None:
			# a player that skips quickly between channels: request waits until the pause between starts passes
			# (manager clock tries it again); a new request from the same player replaces it (last one wins)
			return _asteaptaExtern(request, H, M, A, amanat, m, cine, m.ceas() + EXTERN_REPEDE_S)
		return 503, _t("Canalele se schimbă prea repede. Mai încearcă peste o clipă.")
	if motiv == T.CRIPTAT_OPRIT:
		return 403, _t(TEXT_CRIPTAT)
	if ses is None:
		return 503, motiv
	# encrypted channel (DECRYPTION): stream starts immediately, like on 8001 (STM0212A, Components/HdsTransmisie.py, EXTERNAL
	# PLAYERS LIKE ON 8001); until 02.12.2026 the response was held until the image became clear (3-5 s with encrypted pause),
	# and DVBViewer gave "Tuning Error". If the access module does not decrypt the channel, the session stops and the connection
	# closes (text remains on TV page).
	if not predaSoclul(request, ses, m, H=H, antet=ANTET_FLUX_EXTERN):
		return 500, _t("Fluxul nu a putut porni.")
	return None, amanat


def _asteaptaExtern(request, H, M, A, amanat, m, cine, termen):
	"""Deferred response of an external player waiting for an encrypted start. Manager calls la_rand(None) when its turn
	comes (or at deadline): start is attempted again (stream starts, request waits again or receives response);
	la_rand(reason) when another request of the same key replaces it (503 with reason). The departed client leaves
	its place (notifyFinish)."""
	gata = [False]

	def la_rand(motiv):
		if gata[0]:
			return
		gata[0] = True
		if motiv is None:
			cod, corp = fluxExtern(request, H, M, A, amanat, termen)
			if cod is None:
				return
		else:
			cod, corp = 503, motiv
		try:
			request.write(scrieExtern(request, cod, corp))
			request.finish()
		except Exception as e:
			print("[tv_web] raspunsul amanat al playerului extern: %r" % (e,))

	def plecat(_eroare=None):
		gata[0] = True
		m.renuntaAsteptarea(cine, la_rand)

	try:
		request.notifyFinish().addErrback(plecat)
	except Exception:
		pass
	m.asteaptaCriptat(cine, la_rand, max(0, termen - m.ceas()))
	return None, amanat


def scrieExtern(request, cod, corp):
	"""Text response of /tv-external (and the deferred one): code, human-readable text; at 503 Retry-After (2 s or whatever
	fluxExtern put in request.hds_retry)."""
	request.setResponseCode(cod)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	request.setHeader(b"cache-control", b"no-store")
	if cod == 503:
		request.setHeader(b"retry-after", str(int(getattr(request, "hds_retry", 2) or 2)).encode("ascii"))
	return (corp + "\n").encode("utf-8")


def ruteExterne(resource, amanat, H=None, M=None, A=None, C=None, F=None):
	"""-> /tv-external resource (stream for external players; not under /api: no cookie, no headers, with playlist
	key in address). channels.m3u, ghid.xml and logo/<name>.png of devices in the house: aparate_web.py (C =
	canale_web and F = its provider, in tests)."""

	class ExternResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from . import aparate_web
			if aparate_web.esteRutaAparat(request):
				return aparate_web.raspundeExtern(request, amanat, F=F, C=C, A=A, H=H)
			cod, corp = fluxExtern(request, H, M, A, amanat)
			if cod is None:
				return corp
			return scrieExtern(request, cod, corp)

		def render_HEAD(self, request):
			# some players ask first with HEAD: response starts nothing, but says GET if address works (a revoked
			# or invented key: 403, a wrong address: 404; before it was 200 on any key)
			from . import aparate_web
			if aparate_web.esteRutaAparat(request):
				return aparate_web.raspundeExtern(request, amanat, cap=True, F=F, C=C, A=A, H=H)
			cod, _text, _cheie, _ref = verificaExtern(request, H, A, noteaza=False)
			request.setHeader(b"cache-control", b"no-store")
			if cod is not None:
				request.setResponseCode(cod)
				request.setHeader(b"content-type", b"text/plain; charset=utf-8")
				return b""
			request.setResponseCode(200)
			request.setHeader(b"content-type", b"video/mp2t")
			return b""

	return ExternResource()


def rute(baza, resource, amanat, H=None, M=None, O=None, A=None):
	"""-> ({name: resource under /api}, /tv page resource). `baza` is HdsJsonResource from plugin.py, `amanat` is
	NOT_DONE_YET from twisted.web.server (stream response is written by the session thread)."""

	def _browser(request):
		from . import plugin as P
		secret, browser = P._sesiuneDinCerere(request)
		adresa = P._adresaClient(request) or ""
		return secret, browser, adresa

	def _doarBrowser(self, request):
		"""Start and stream: only from browser, never with ?token= (no key in address)."""
		# RULE 0, WEB8: also with ?token=.
		return None

	def _poartaPagina(self, request):
		"""Like stream: only browser (not ?token=), with page CSRF header and from same origin. -> (refusal, secret, browser,
		address); refusal None if it passes."""
		from . import plugin as P
		refuz = _doarBrowser(self, request)
		if refuz is not None:
			return refuz, None, None, None
		secret, browser, adresa = _browser(request)
		# RULE 0, WEB8: without CSRF header and without same origin; only the human-set password remains
		if browser is None:
			return self._eroare(request, _t("Cerere respinsă: lipsește antetul paginii."), 403), None, None, None
		return None, secret, browser, adresa

	class StareResource(baza):
		def render_GET(self, request):
			try:
				_s, browser, adresa = _browser(request)
				return self._raspunde(request, stare(cineDinBrowser(browser, adresa), H, M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class CanaleResource(baza):
		def render_GET(self, request):
			try:
				a = argumente(request)
				return self._raspunde(request, canale(H, M, hevc=a.get("hevc") == "1", ac3=a.get("ac3") == "1",
					wasm=a.get("wasm") == "1", h264=a.get("h264") != "0"))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PornesteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			refuz = _doarBrowser(self, request)
			if refuz is not None:
				return refuz
			try:
				_s, browser, adresa = _browser(request)
				cine = cineDinBrowser(browser, adresa)
				nume = (browser or {}).get("nume") or adresa
				return self._raspunde(request, porneste(argumente(request), cine, nume, adresa, H, M,
					fereastra=fereastraDin(request)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class OpresteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				_s, browser, adresa = _browser(request)
				return self._raspunde(request, opreste(argumente(request), cineDinBrowser(browser, adresa), H, M,
					fereastra=fereastraDin(request)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class SeteazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteaza(argumente(request), H))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)

	class FluxResource(baza):
		"""GET /api/tv-stream: only the browser that started the session, with page CSRF header."""

		def render_GET(self, request):
			from . import plugin as P
			refuz = _doarBrowser(self, request)
			if refuz is not None:
				return refuz
			secret, browser, adresa = _browser(request)
			# RULE 0, WEB8: without CSRF header and without same origin; only the human-set password remains
			if browser is None:
				return self._eroare(request, _t("Cerere respinsă: lipsește antetul paginii."), 403)
			m = _m(H, M)
			ses = m.sesiunePentru(cineDinBrowser(browser, adresa))
			if ses is None:
				return self._eroare(request, _t("Nu transmite nimic spre acest browser. Apasă Pornește."), 404)
			fer = fereastraDin(request)
			if fer and ses.fereastra and fer != ses.fereastra:
				# old window does not automatically take back the transmission taken by another window
				return self._raspunde(request, {"result": False, "preluata": True,
					"message": _t("Transmisia a fost preluată de altă fereastră.")}, 409)
			if not predaSoclul(request, ses, m, H=H):
				return self._eroare(request, _t("Fluxul nu a putut porni."), 500)
			return amanat

	class PaginaResource(resource.Resource):
		"""GET /tv (page), /tv/<file> (mpegts.js, players, license) and /tv/tv-wasm/<file> (wasm decoder)."""
		isLeaf = True

		def render_GET(self, request):
			rest = [p for p in (getattr(request, "postpath", None) or []) if p]
			if len(rest) == 2 and rest[0] in (DOSAR_WASM, DOSAR_WASM.encode("ascii")):
				nume = rest[1].decode("ascii", "replace") if isinstance(rest[1], bytes) else rest[1]
				return fisierStatic(request, DOSAR_WASM + "/" + nume)
			if len(rest) == 1:
				return fisierStatic(request, rest[0])
			if rest:
				return fisierStatic(request, "")
			return pagina(request)

	class VerificaResource(baza):
		def render_GET(self, request):
			try:
				_s, browser, adresa = _browser(request)
				return self._raspunde(request, verifica(argumente(request), cineDinBrowser(browser, adresa), H, M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class RadioResource(baza):
		"""Online station resolution on separate thread; does not touch TV navigation."""

		def render_GET(self, request):
			refuz, _secret, _browser_, _adresa = _poartaPagina(self, request)
			if refuz is not None:
				return refuz
			from . import radio_live_web, canale_web
			ref = argLung(request, b"ref", 8192)
			if not radio_live_web.online_ref(ref):
				return self._eroare(request, _t("Alege un post de radio online din listă."), 400)
			inchisa = []
			request.notifyFinish().addErrback(lambda _e: inchisa.append(True))

			def gata(rezultat, eroare):
				if inchisa:
					return
				corp = rezultat if eroare is None and rezultat is not None else {
					"result": False, "message": _t("Adresa postului nu a putut fi aflată. Încearcă din nou.")}
				request.write(self._raspunde(request, corp))
				request.finish()

			canale_web._m().in_fir(lambda: radio_live_web.rezolva(ref), gata, fel="radio-online", termen_s=20)
			return amanat

	class UrmeazaResource(baza):
		"""GET /api/tv-upcoming?ref=&standby=0|1: long page request that follows the TV (follows()). Read-only;
		deferred response leaves from enigma2 thread (zap extension via manager queue, its clock)."""

		def render_GET(self, request):
			try:
				_s, browser, adresa = _browser(request)
				cheie = (cineDinBrowser(browser, adresa), fereastraDin(request))
				resursa = self

				def scrie(corp):
					try:
						request.write(resursa._raspunde(request, corp))
						request.finish()
					except Exception as e:
						print("[tv_web] raspunsul cererii lungi (client plecat?): %r" % (e,))

				pe_loc, asteapta = urmeaza(argLung(request, b"ref"), argumente(request).get("standby") == "1", cheie,
					scrie, H, M)
				if pe_loc is not None:
					return self._raspunde(request, pe_loc)
				u, gata = asteapta

				def plecat(_eroare=None):
					gata[0] = True
					_m(H, M).renuntaUrmarirea(u)

				try:
					request.notifyFinish().addErrback(plecat)
				except Exception:
					pass
				return amanat
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PistaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			refuz = _doarBrowser(self, request)
			if refuz is not None:
				return refuz
			try:
				_s, browser, adresa = _browser(request)
				return self._raspunde(request, alegePista(argumente(request), cineDinBrowser(browser, adresa), H, M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class M3uResource(baza):
		"""POST /api/tv-m3u: M3U file (downloaded by page via fetch); only from browser, not with ?token=."""
		schimbaCeva = True

		def render_POST(self, request):
			from . import plugin as P
			refuz = _doarBrowser(self, request)
			if refuz is not None:
				return refuz
			try:
				_s, browser, adresa = _browser(request)
				cine = cineDinBrowser(browser, adresa)
				nume = (browser or {}).get("nume") or adresa
				corp = corpLista(request)
				cod, rez, fisier = m3u(argumente(request), corp, cine, nume, P._antet(request, b"host") or "", H)
				if cod != 200:
					return self._raspunde(request, rez, cod)
				request.setResponseCode(200)
				request.setHeader(b"content-type", b"audio/x-mpegurl; charset=utf-8")
				request.setHeader(b"cache-control", b"no-store")
				request.setHeader(b"x-content-type-options", b"nosniff")
				request.setHeader(b"content-disposition", ('attachment; filename="%s"' % fisier).encode("ascii"))
				return rez.encode("utf-8", "replace")
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class AccesResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, accesLista(A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class AccesRevocaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, accesRevoca(argumente(request), A, H, M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class AparatAdaugaResource(baza):
		"""POST /api/tv-device-add: key of a device in the house (aparate_web.py); only from browser, not with ?token=.
		Response has device addresses (with key), provided only now."""
		schimbaCeva = True

		def render_POST(self, request):
			from . import plugin as P
			from . import aparate_web
			refuz = _doarBrowser(self, request)
			if refuz is not None:
				return refuz
			try:
				_s, browser, adresa = _browser(request)
				nume = (browser or {}).get("nume") or adresa
				cod, rez = aparate_web.adauga(aparate_web.campuriCerere(request), cineDinBrowser(browser, adresa), nume,
					P._antet(request, b"host") or "", A=A)
				return self._raspunde(request, rez, cod)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class AparatRedenumesteResource(baza):
		"""POST /api/tv-device-rename?id=&nume="""
		schimbaCeva = True

		def render_POST(self, request):
			from . import aparate_web
			try:
				cod, rez = aparate_web.redenumeste(aparate_web.campuriCerere(request), A=A)
				return self._raspunde(request, rez, cod)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class OsdResource(baza):
		"""GET /api/tv-osd?l=<displayed width>: graphic layer, refused to everyone on screens with
		secrets. Ready-made response leaves from enigma2 thread; a layer check runs on a thread."""

		def render_GET(self, request):
			request.setHeader(b"cache-control", b"no-store, private")
			refuz, _s, _b, _a = _poartaPagina(self, request)
			if refuz is not None:
				return refuz
			try:
				latime = int(argumente(request).get("l") or 960)
			except ValueError:
				latime = 960
			latime = max(160, min(3840, latime))
			from . import plugin as P
			etag = P._antet(request, b"if-none-match") or ""
			S = _strat(O)
			# image window (channel list shrinks it): read before dinMemorie, so a new window checks the
			# layer on the spot (osd_strat.Layer.window), and the page receives them together
			fereastra = fereastraStrat(S)
			rez = S.dinMemorie(latime, etag)
			if rez is not None:
				return scrieOsd(request, rez, fereastra)
			if _osd_fire[0] >= OSD_FIRE_MAX:
				request.setHeader(b"retry-after", b"1")
				return self._eroare(request, _t("Stratul se citește deja. Reîncearcă peste o clipă."), 503)
			return osdPeFir(request, S, latime, etag, amanat)

	api = {
		b"tv-state": StareResource(),
		b"tv-channels": CanaleResource(),
		b"tv-start": PornesteResource(),
		b"tv-stop": OpresteResource(),
		b"tv-set": SeteazaResource(),
		b"tv-stream": FluxResource(),
		b"tv-osd": OsdResource(),
		b"tv-track": PistaResource(),
		b"tv-check": VerificaResource(),
		b"tv-radio": RadioResource(),
		b"tv-upcoming": UrmeazaResource(),
		b"tv-m3u": M3uResource(),
		b"tv-access": AccesResource(),
		b"tv-access-revoke": AccesRevocaResource(),
		b"tv-device-add": AparatAdaugaResource(),
		b"tv-device-rename": AparatRedenumesteResource(),
	}
	return api, PaginaResource()


JS = b"application/javascript; charset=utf-8"
TEXT = b"text/plain; charset=utf-8"


def tipuriStatice():
	"""{served name: type}: mpegts.js and its license, players (common and wasm), page AC-3 sound, wasm decoder
	and its licenses."""
	tipuri = {FISIER_JS: JS, FISIER_LICENTA: TEXT, FISIER_PLAYER: JS, FISIER_PLAYER_WASM: JS, FISIER_WORKER: JS,
		FISIER_SUNET: JS}
	for nume in FISIERE_WASM:
		tipuri[DOSAR_WASM + "/" + nume] = (JS if nume.endswith(".js") else
			(b"application/wasm" if nume.endswith(".wasm") else TEXT))
	return tipuri


def fisierStatic(request, nume):
	"""Files from tipuriStatice() (a closed list: any other name, 404); same local network gate as the page. Players
	are checked at every load (they change with the image); mpegts.js and decoder remain one day in browser
	(decoder address has its version, ?v=, so a new image requests it again)."""
	from . import plugin as P
	if isinstance(nume, bytes):
		nume = nume.decode("ascii", "replace")
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		return b""
	tipuri = tipuriStatice()
	if nume not in tipuri:
		request.setResponseCode(404)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return b"404"
	try:
		with open(_caleFisier(*nume.split("/")), "rb") as f:
			date = f.read(2 * 1024 * 1024)
	except (IOError, OSError):
		request.setResponseCode(404)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Biblioteca de redare lipsește din imagine.").encode("utf-8")
	if nume == FISIER_PLAYER:
		date = playerTradus(date)
	request.setHeader(b"content-type", tipuri[nume])
	# mpegts.js is also without cache: when it changes via update (e.g., start at IDR for interlaced
	# image), browsers must take the new one on the spot, not after a day
	fara_cache = nume in (FISIER_JS, FISIER_PLAYER, FISIER_PLAYER_WASM, FISIER_WORKER, FISIER_SUNET)
	request.setHeader(b"cache-control", b"no-cache" if fara_cache else b"public, max-age=86400")
	request.setHeader(b"x-content-type-options", b"nosniff")
	if nume == FISIER_WORKER:
		# worker has its policy (CSP comes with its script): fetch only to receiver, decoder from receiver
		request.setHeader(b"content-security-policy", CSP_TV)
	return date


# previous key -> text without "MPEG-2", when image wasm decoder also has H.264 (tv-wasm/decodoare.txt)
TEXTE_DECODOR_TOATE = {"e_wasm": "e_wasm_toate", "wasm_oprit": "wasm_oprit_toate"}


def decodorCuH264(T=None):
	"""True when page wasm decoder also has H.264 (HdsTransmisie.wasmAre); False without HdsTransmisie (tests)."""
	try:
		T = T or _T()
		f = getattr(T, "wasmAre", None)
		return bool(f("h264")) if f else False
	except Exception:
		return False


def textePlayer(cuH264=None):
	"""{key: text in menu language} for player.js (TEXTE_PLAYER). With wasm decoder that also has H.264, texts
	about "MPEG-2 Decoder" say "Browser Decoder" (MI8)."""
	if cuH264 is None:
		cuH264 = decodorCuH264()
	rez = dict((k, _t(v)) for k, v in TEXTE_PLAYER.items())
	if cuH264:
		for vechi, nou in TEXTE_DECODOR_TOATE.items():
			rez[vechi] = rez[nou]
	return rez


def playerTradus(date):
	"""player.js with its text translations put in place of SEMN_TEXTE sign (JSON only ASCII)."""
	import json
	return date.replace(SEMN_TEXTE, json.dumps(textePlayer(), ensure_ascii=True, sort_keys=True).encode("ascii"), 1)


def pagina(request):
	"""Same gate as /watchdog; own CSP: mpegts.js script from receiver and playback via MediaSource (blob:)."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	request.setHeader(b"content-security-policy", CSP_TV)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def sablonPagina(cuH264=None):
	"""PAGE, with footer note about "browser decoder" when wasm decoder also has H.264 (MI8); otherwise unchanged."""
	if cuH264 is None:
		cuH264 = decodorCuH264()
	return PAGINA.replace(NOTA_MPEG2, NOTA_TOATE, 1) if cuH264 else PAGINA


def pagina_text(stil, config_pagina):
	"""Devices card and its texts (translated) first, then style, configuration and menu path."""
	from . import aparate_web
	return aparate_web.inPagina(_traducePagina(sablonPagina())).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace(
		"__DRUM_MENIU__", _drumMeniu("hds_transmisie"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TV în browser</title>
<style>__STIL_COMUN__
  main{max-width:980px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:1.02rem;margin:0 0 10px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .butoane{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0;}
  .butoane button,.rand button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:var(--panou);color:var(--text);font:inherit;cursor:pointer;}
  .butoane button.principal{background:var(--accent,#2f6fd6);color:#fff;border-color:transparent;}
  .butoane button:disabled{opacity:.5;cursor:default;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  .lista{list-style:none;margin:0;padding:0;}
  .lista li{display:grid;grid-template-columns:1fr auto;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .lista li:last-child{border-bottom:0;}
  .lista .nume{font-size:.98rem;}
  .lista .sub{display:block;color:var(--text-slab);font-size:.8rem;margin-top:2px;line-height:1.35;}
  .lista button{min-height:40px;padding:6px 12px;border-radius:8px;border:1px solid var(--bordura);background:var(--panou);color:var(--text);font:inherit;cursor:pointer;}
  .rand{display:grid;grid-template-columns:1fr minmax(150px,220px);gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand:last-child{border-bottom:0;}
  .rand select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;}
  details summary{cursor:pointer;min-height:40px;display:flex;align-items:center;}
  /* intrebarea din randul unui playlist (Revoca): pe toata latimea randului, ca intrebarile din paginile antenei */
  .lista li .intrebare{grid-column:1 / -1;margin:2px 0 0;padding:10px 12px;border:1px solid var(--galben,#c9a227);border-radius:8px;line-height:1.45;}
  .lista li .intrebare p{margin:0;}
  .lista li .intrebare .butoane{margin:8px 0 0;}
  @media (max-width:560px){ .rand{grid-template-columns:1fr;} .lista li{grid-template-columns:1fr;} }
__APARATE_STIL__
</style>
</head>
<body>
<main>
<h1>TV în browser</h1>
<section class="card">
  <div id="player"></div>
  <div class="butoane">
    <button class="principal" id="pornesteTv">Pornește canalul de pe televizor</button>
  </div>
  <p class="mesaj" id="mesaj"></p>
  <p class="nota" id="memorie"></p>
</section>
<section class="card">
  <h2>Poți vedea acum</h2>
  <p class="nota">Canalele de pe frecvența televizorului merg mereu. Altele merg numai dacă un tuner e liber și antena nu trebuie să se rotească.</p>
  <ul class="lista" id="merg"></ul>
  <details id="nuMerg" class="ascuns"><summary>Nu merg acum</summary><ul class="lista" id="nuMergLista"></ul></details>
  <div class="butoane"><button id="reimprospateaza">Reîmprospătează lista</button></div>
</section>
<section class="card">
  <h2>Transmisii active</h2>
  <ul class="lista" id="sesiuni"></ul>
  <p class="nota">Televizorul și înregistrările au prioritate: o transmisie se oprește singură înainte ca televizorul sau o înregistrare să aibă nevoie de tunerul ei.</p>
</section>
__APARATE_CARD__
<section class="card">
  <h2>Playlisturi pentru playerele din casă</h2>
  <p class="nota">Un playlist (M3U) descărcat de aici sau din lista de canale deschide în VLC, Kodi sau alt player numai canalele din el, numai din rețeaua de acasă. Adresa unui canal ține 7 zile, a unei liste 30 de zile; o poți revoca oricând.</p>
  <ul class="lista" id="adrese"></ul>
</section>
<section class="card">
  <h2>Setări</h2>
  <div class="rand"><label for="permis">Permite transmisia în browser</label><select id="permis"><option value="1">Da</option><option value="0">Nu</option></select></div>
  <div class="rand dupa-permis"><label for="standby">Permite transmisia în standby</label><select id="standby"><option value="1">Da</option><option value="0">Nu</option></select></div>
  <div class="rand dupa-permis"><label for="sesiuni_max">Cel mult transmisii odată</label><select id="sesiuni_max"><option value="1">1</option><option value="2">2</option></select></div>
  <div class="rand dupa-permis"><label for="asteptare">Oprire când nu se mai uită nimeni, după</label><select id="asteptare"></select></div>
  <p class="nota">Aceleași setări sunt pe televizor, în __DRUM_MENIU__. Redarea folosește biblioteca mpegts.js (Apache-2.0), venită cu imaginea: <a href="/tv/mpegts-licenta.txt">licența</a>. Canalele cu imagine MPEG-2 și sunetul AC-3 (unde browserul nu îl redă singur) se decodează în browser, pe procesorul calculatorului, cu decodorul FFmpeg (LGPL-2.1) venit tot cu imaginea: <a href="/tv/tv-wasm/ffmpeg-licenta.txt">licența și sursa</a>; toate licențele sunt în <a href="/licences">Licențe</a>.</p>
</section>
</main>
<script src="/tv/mpegts.js"></script>
<script src="/tv/player.js"></script>
<script>
var CFG = __CONFIG__;
var player = null, ultimaStare = null, ultimulTv = null;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function textDurata(s){
  s = Math.max(0, Math.floor(s));
  var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  if(h){ return h + " h " + m + " min"; }
  if(m){ return m + " min"; }
  return s + " s";
}
function textOcteti(n){
  if(n >= 1073741824){ return (n / 1073741824).toFixed(1) + " GB"; }
  if(n >= 1048576){ return (n / 1048576).toFixed(0) + " MB"; }
  return Math.round(n / 1024) + " KB";
}
function textData(t){
  if(!t){ return "fără termen"; }
  var d = new Date(t * 1000);
  function z(n){ return (n < 10 ? "0" : "") + n; }
  return z(d.getDate()) + "." + z(d.getMonth() + 1) + "." + d.getFullYear() + " " + z(d.getHours()) + ":" + z(d.getMinutes());
}
function porneste(ref, nume){
  if(!player){ return; }
  player.porneste(ref || "", nume || "");
  $("player").scrollIntoView({behavior: "smooth", block: "start"});
}
function opreste(id){
  var q = new URLSearchParams(); if(id){ q.set("id", id); }
  cerere("/api/tv-stop", "POST", q).then(function(d){ mesaj(d.message, !d.result); citesteStarea(); })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function randCanal(c){
  var li = document.createElement("li");
  var st = document.createElement("div");
  var n = document.createElement("span"); n.className = "nume"; n.textContent = c.nume + (c.pe_tv ? " (pe televizor)" : ""); st.appendChild(n);
  var detalii = [];
  if(c.video){ detalii.push(c.video.toUpperCase()); }
  if(c.audio && c.audio.length){ detalii.push("sunet " + c.audio.join(", ")); }
  if(c.radio){ detalii.push("radio"); }
  var text = c.merge ? (c.avertizare || "") : (c.motiv || "");
  if(detalii.length || text){ var s = document.createElement("span"); s.className = "sub"; s.textContent = [detalii.join(", "), text].filter(Boolean).join(". "); st.appendChild(s); }
  li.appendChild(st);
  if(c.merge){
    var b = document.createElement("button"); b.textContent = "Pornește"; b.addEventListener("click", function(){ porneste(c.ref, c.nume); }); li.appendChild(b);
  } else if(c.hevc_vlc && window.HdsPlayer && HdsPlayer.descarcaPlaylist){
    // canal HEVC intr-un browser fara HEVC (HTC0812A): playlistul canalului pentru VLC, direct din lista
    var v = document.createElement("button"); v.textContent = "Deschide în VLC";
    v.addEventListener("click", function(){
      var q = new URLSearchParams(); q.set("ref", c.ref);
      HdsPlayer.descarcaPlaylist(q, CFG.csrf).then(function(nume){ mesaj(HdsPlayer.txs("m3u_gata", nume)); })
        .catch(function(e){ mesaj(e.message || HdsPlayer.tx("m3u_rau"), true); });
    });
    li.appendChild(v);
  }
  return li;
}
function citesteCanalele(){
  // ce poate browserul: aceleasi verificari ca playerul comun (HEVC prin MediaSource, AC-3 prin MediaSource sau prin
  // decodorul wasm al paginii, MPEG-2 prin playerul wasm, H.264 prin MediaSource: Opera pe Linux nu-l are)
  var pt = (window.HdsPlayer && HdsPlayer.poate) ? HdsPlayer.poate() : {hevc: false, h264: true, ac3: false, wasm: false};
  return cerere("/api/tv-channels?hevc=" + (pt.hevc ? "1" : "0") + "&h264=" + (pt.h264 === false ? "0" : "1") + "&ac3=" + (pt.ac3 ? "1" : "0") + "&wasm=" + (pt.wasm ? "1" : "0")).then(function(d){
    var merg = $("merg"), nu = $("nuMergLista"); merg.textContent = ""; nu.textContent = "";
    var nr_nu = 0;
    (d.canale || []).forEach(function(c){ if(c.merge){ merg.appendChild(randCanal(c)); } else { nu.appendChild(randCanal(c)); nr_nu++; } });
    if(!merg.children.length){ var li = document.createElement("li"); li.textContent = "Niciun canal nu se poate porni acum."; merg.appendChild(li); }
    $("nuMerg").classList.toggle("ascuns", !nr_nu);
  }).catch(function(){});
}
function arataSetari(d){
  ["permis", "standby"].forEach(function(k){ if(document.activeElement !== $(k)){ $(k).value = d[k] ? "1" : "0"; } });
  Array.prototype.forEach.call(document.querySelectorAll(".dupa-permis"), function(r){ r.classList.toggle("ascuns", !d.permis); });
  if(document.activeElement !== $("sesiuni_max")){ $("sesiuni_max").value = String(d.sesiuni_max); }
  if(document.activeElement !== $("asteptare")){
    var s = $("asteptare"); s.textContent = "";
    (d.asteptari || []).forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; s.appendChild(o); });
    s.value = String(d.asteptare);
  }
  $("pornesteTv").disabled = !d.permis;
}
function arataSesiunile(d){
  var ul = $("sesiuni"); ul.textContent = "";
  (d.sesiuni || []).forEach(function(s){
    var li = document.createElement("li"), st = document.createElement("div");
    var n = document.createElement("span"); n.className = "nume"; n.textContent = s.nume + ", spre " + (s.browser || s.adresa || "?"); st.appendChild(n);
    var sub = document.createElement("span"); sub.className = "sub";
    sub.textContent = "De " + textDurata(s.secunde) + ", " + textOcteti(s.octeti) + (s.cu_spectator ? "" : ", fără spectator acum") + (s.extern ? ", player extern" : "");
    st.appendChild(sub); li.appendChild(st);
    var b = document.createElement("button"); b.textContent = "Oprește"; b.addEventListener("click", function(){ opreste(s.id); }); li.appendChild(b);
    ul.appendChild(li);
  });
  if(!ul.children.length){ var li = document.createElement("li"); li.textContent = "Nicio transmisie acum."; ul.appendChild(li); }
}
function arataMemoria(d){
  var m = d.memorie, t = "";
  if(m && m.ramase !== null && m.ramase !== undefined){
    t = m.ramase > 0 ? ("Porniri noi care se mai pot face până la repornirea receptorului: " + m.ramase + ". O pornire după o pauză ține 4 MB din memoria driverului video până la repornire; schimbarea canalului pe aceeași frecvență și reîncărcarea paginii nu costă nimic.")
      : "Memoria driverului video e pe sfârșite. Repornește receptorul ca să poți transmite din nou.";
  }
  $("memorie").textContent = t;
}
// Revoca: un playlist revocat nu mai merge in niciun player si nu se poate intoarce, deci intai o intrebare in randul
// lui (fara ferestrele browserului, ca in paginile antenei); "Nu" e alegerea pregatita si pune butonul la loc
function intreabaRevoca(li, buton, a){
  if(li.querySelector(".intrebare")){ return; }
  var q = document.createElement("div"); q.className = "intrebare"; q.setAttribute("role", "group");
  var t = document.createElement("p");
  t.textContent = "Revoci " + (a.nume || "playlistul") + "? Playerele care îl folosesc nu mai primesc canalele, iar adresa nu mai merge niciodată. Dacă îl vrei din nou, descarci alt playlist.";
  q.appendChild(t);
  var r = document.createElement("div"); r.className = "butoane";
  var nu = document.createElement("button"); nu.type = "button"; nu.textContent = "Nu";
  var da = document.createElement("button"); da.type = "button"; da.textContent = "Da, revocă";
  nu.addEventListener("click", function(){ li.removeChild(q); buton.classList.remove("ascuns"); buton.focus(); });
  da.addEventListener("click", function(){
    da.disabled = nu.disabled = true;
    var p = new URLSearchParams(); p.set("id", a.id);
    cerere("/api/tv-access-revoke", "POST", p).then(function(d){ mesaj(d.message, !d.result); citesteAdresele(); })
      .catch(function(){ mesaj("Receptorul nu răspunde.", true); da.disabled = nu.disabled = false; });
  });
  r.appendChild(nu); r.appendChild(da); q.appendChild(r);
  buton.classList.add("ascuns");
  li.appendChild(q);
  nu.focus();
}
function citesteAdresele(){
  return cerere("/api/tv-access").then(function(d){
    var ul = $("adrese"); ul.textContent = "";
    (d.adrese || []).forEach(function(a){
      var li = document.createElement("li"), st = document.createElement("div");
      var n = document.createElement("span"); n.className = "nume";
      n.textContent = (a.nume || "Playlist") + (a.canale !== null && a.canale !== undefined ? ", " + a.canale + (a.canale === 1 ? " canal" : " canale") : ", toate canalele");
      st.appendChild(n);
      var sub = document.createElement("span"); sub.className = "sub";
      sub.textContent = "Făcut " + textData(a.creat) + (a.browser ? " din " + a.browser : "") + ". Expiră: " + textData(a.expira) + (a.folosit ? ". Folosit ultima dată " + textData(a.folosit) : "");
      st.appendChild(sub); li.appendChild(st);
      var b = document.createElement("button"); b.textContent = "Revocă";
      b.addEventListener("click", function(){ intreabaRevoca(li, b, a); });
      li.appendChild(b);
      ul.appendChild(li);
    });
    if(!ul.children.length){ var li = document.createElement("li"); li.textContent = "Niciun playlist dat."; ul.appendChild(li); }
    if(d.max_canale){ MAX_CANALE_APARAT = d.max_canale; verificaMarimea(); }
    arataAparatele(d.aparate);
  }).catch(function(){});
}
function citesteStarea(){
  return cerere("/api/tv-state").then(function(d){
    if(!d.result){ return; }
    ultimaStare = d;
    arataSetari(d); arataSesiunile(d); arataMemoria(d);
    // televizorul a trecut pe alt canal: lista a ce merge acum se schimba
    var tv = d.tv ? d.tv.ref : "";
    if(ultimulTv !== null && tv !== ultimulTv){ citesteCanalele(); }
    ultimulTv = tv;
    if(!d.permis){ mesaj("Transmisia în browser e oprită din setări."); }
  }).catch(function(){});
}
// ---------------------------------------------------------------- aparatele din casa (aparate_web.py)
// cheia unui aparat nu expira; adresele lui (cu cheia) se arata o singura data, la adaugare; lista arata numele, canalele,
// cand a fost adaugat si folosit; redenumirea si revocarea (cu intrebare in rand, "Nu" ales) nu ating adresele altora
var TA = __APARATE_TEXTE__;
__APARATE_JS__
function textTA(cheie){
  // textul tradus cu valorile in locul fiecarui %s, in ordine
  var text = TA[cheie] || "";
  Array.prototype.slice.call(arguments, 1).forEach(function(v){ text = text.replace("%s", v); });
  return text;
}
var MAX_CANALE_APARAT = 0, SURSE_UMPLUTE = false;
function cardAparate(){ return $("cardAparate"); }
function randAparat(a){
  var li = document.createElement("li"); li.className = "aparat-rand";
  var st = document.createElement("div");
  var n = document.createElement("span"); n.className = "nume"; n.textContent = a.nume; st.appendChild(n);
  var sub = document.createElement("span"); sub.className = "sub";
  sub.textContent = [textTA("rand_canale", a.sursa || "?"),
    textTA("rand_adaugat", textData(a.creat) + (a.browser ? " (" + a.browser + ")" : "")),
    a.folosit ? textTA("rand_folosit", textData(a.folosit)) : TA.rand_nefolosit].join(" ");
  st.appendChild(sub);
  if(a.taiat){
    // playlistul are numai primele canale (satelitul televizorului intai); omul poate alege o lista mai mica
    var taiat = document.createElement("span"); taiat.className = "taiat";
    taiat.textContent = textTA("taiat", a.taiat[0], a.taiat[1]);
    st.appendChild(taiat);
  }
  li.appendChild(st);
  var butoane = document.createElement("div"); butoane.className = "butoane-rand";
  var ren = document.createElement("button"); ren.type = "button"; ren.textContent = TA.redenumeste;
  var rev = document.createElement("button"); rev.type = "button"; rev.textContent = TA.revoca;
  ren.addEventListener("click", function(){ redenumesteAparat(li, butoane, a); });
  rev.addEventListener("click", function(){ intreabaRevocaAparat(li, butoane, a); });
  butoane.appendChild(ren); butoane.appendChild(rev); li.appendChild(butoane);
  return li;
}
function redenumesteAparat(li, butoane, a){
  if(li.querySelector(".redenumire, .intrebare")){ return; }
  var f = document.createElement("form"); f.className = "redenumire";
  var camp = document.createElement("input"); camp.type = "text"; camp.maxLength = 40; camp.value = a.nume;
  camp.setAttribute("aria-label", TA.nume);
  var da = document.createElement("button"); da.type = "submit"; da.textContent = TA.salveaza;
  var nu = document.createElement("button"); nu.type = "button"; nu.textContent = TA.renunta;
  nu.addEventListener("click", function(){ li.removeChild(f); butoane.classList.remove("ascuns"); butoane.firstChild.focus(); });
  f.addEventListener("submit", function(e){
    e.preventDefault();
    da.disabled = nu.disabled = true;
    var p = new URLSearchParams(); p.set("id", a.id); p.set("nume", camp.value);
    cerere("/api/tv-device-rename", "POST", p).then(function(d){
      if(!d.result){ da.disabled = nu.disabled = false; aparatStare(cardAparate(), d.message, true); camp.focus(); return; }
      aparatStare(cardAparate(), d.message);
      citesteAdresele();
    }).catch(function(){ da.disabled = nu.disabled = false; aparatStare(cardAparate(), TA.nu_raspunde, true); });
  });
  f.appendChild(camp); f.appendChild(da); f.appendChild(nu);
  butoane.classList.add("ascuns");
  li.appendChild(f);
  camp.focus(); camp.select();
}
function intreabaRevocaAparat(li, butoane, a){
  if(li.querySelector(".redenumire, .intrebare")){ return; }
  var q = document.createElement("div"); q.className = "intrebare"; q.setAttribute("role", "group");
  var t = document.createElement("p"); t.textContent = textTA("intrebare_revoca", a.nume); q.appendChild(t);
  var r = document.createElement("div"); r.className = "butoane";
  var nu = document.createElement("button"); nu.type = "button"; nu.textContent = TA.nu;
  var da = document.createElement("button"); da.type = "button"; da.textContent = TA.da_revoca;
  nu.addEventListener("click", function(){ li.removeChild(q); butoane.classList.remove("ascuns"); butoane.firstChild.focus(); });
  da.addEventListener("click", function(){
    da.disabled = nu.disabled = true;
    var p = new URLSearchParams(); p.set("id", a.id);
    cerere("/api/tv-access-revoke", "POST", p).then(function(d){ aparatStare(cardAparate(), d.message, !d.result); citesteAdresele(); })
      .catch(function(){ aparatStare(cardAparate(), TA.nu_raspunde, true); da.disabled = nu.disabled = false; });
  });
  r.appendChild(nu); r.appendChild(da); q.appendChild(r);
  butoane.classList.add("ascuns");
  li.appendChild(q);
  nu.focus();
}
function arataAparatele(lista){
  var ul = $("aparate"); ul.textContent = "";
  (lista || []).forEach(function(a){ ul.appendChild(randAparat(a)); });
  if(!ul.children.length){ var li = document.createElement("li"); li.textContent = TA.niciunul; ul.appendChild(li); }
}
function optiune(parinte, valoare, text, eticheta, numar){
  var o = document.createElement("option"); o.value = valoare; o.textContent = text;
  o.setAttribute("data-eticheta", eticheta || text);
  if(numar){ o.setAttribute("data-n", String(numar)); }
  parinte.appendChild(o);
  return o;
}
function verificaMarimea(){
  // lista aleasa are mai multe canale decat primeste un aparat: se spune inainte, nu dupa
  var s = $("aparatSursa"), o = s.options[s.selectedIndex], n = o ? parseInt(o.getAttribute("data-n") || "0", 10) : 0;
  $("aparatMarime").textContent = (MAX_CANALE_APARAT && n > MAX_CANALE_APARAT) ? textTA("taiat", MAX_CANALE_APARAT, n) : "";
}
function umpleSursele(){
  // listele de pe televizor (Favorite si celelalte) si satelitii din Toate canalele, ca in pagina Canale; la prima
  // umplere alegerea pregatita e Favorite (lista de pe televizor), nu toate canalele
  var s = $("aparatSursa");
  var nimic = function(){ return {}; };
  Promise.all([cerere("/api/channels-bouquets?fila=tv").catch(nimic), cerere("/api/channels-list?fila=tv&buchet=toate&grupe=1").catch(nimic)])
    .then(function(r){
      var ales = s.value;
      while(s.children.length > 1){ s.removeChild(s.lastChild); }
      if(r[1].total){ s.options[0].setAttribute("data-n", String(r[1].total)); }
      var g = document.createElement("optgroup"); g.label = TA.liste;
      var favorite = null;
      (r[0].buchete || []).forEach(function(b){
        if(b.id === "toate"){ return; }
        var o = optiune(g, "buchet:" + b.id, b.nume, b.nume, b.numar);
        if(favorite === null && b.id.indexOf("userbouquet.favourites.") === 0){ favorite = o.value; }
      });
      if(g.children.length){ s.appendChild(g); }
      var sat = document.createElement("optgroup"); sat.label = TA.sateliti;
      (r[1].grupe || []).forEach(function(x){ optiune(sat, "grupa:" + x.g, x.nume + " (" + (x.nt || x.n) + ")", x.nume, x.n); });
      if(sat.children.length){ s.appendChild(sat); }
      s.value = (!SURSE_UMPLUTE && favorite) ? favorite : ales;
      if(s.selectedIndex < 0){ s.selectedIndex = 0; }
      SURSE_UMPLUTE = true;
      verificaMarimea();
    });
}
$("aparatSursa").addEventListener("change", verificaMarimea);
$("formAparat").addEventListener("submit", function(e){
  e.preventDefault();
  var s = $("aparatSursa"), o = s.options[s.selectedIndex], v = s.value || "toate", k = v.indexOf(":");
  var campuri = {nume: $("aparatNume").value, sursa: k > 0 ? v.slice(0, k) : v, id: k > 0 ? v.slice(k + 1) : "",
    eticheta: o ? (o.getAttribute("data-eticheta") || o.textContent) : ""};
  aparatStare(cardAparate(), TA.se_adauga);
  aparatAdauga(campuri, $("aparatAdauga"), cardAparate().querySelector(".aparat-adrese"), function(){
    aparatStare(cardAparate(), "");
    $("aparatNume").value = "";
    citesteAdresele();
  }).catch(function(err){ aparatStare(cardAparate(), err.message || TA.nu_raspunde, true); });
});
function trimiteSetarea(cheie, valoare){
  var q = new URLSearchParams(); q.set(cheie, valoare);
  cerere("/api/tv-set", "POST", q).then(function(d){ mesaj(d.message, !d.result); citesteStarea(); })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
["permis", "standby", "sesiuni_max", "asteptare"].forEach(function(k){ $(k).addEventListener("change", function(){ trimiteSetarea(k, $(k).value); }); });
$("pornesteTv").addEventListener("click", function(){ porneste("", ""); });
$("reimprospateaza").addEventListener("click", citesteCanalele);
if(window.HdsPlayer){
  player = HdsPlayer.creeaza($("player"), {csrf: CFG.csrf, jeton: CFG.jeton, m3u: true});
  player.mesaj("Alege un canal și apasă Pornește.");
} else {
  mesaj("Playerul nu s-a încărcat de pe receptor.", true);
}
if(CFG.jeton){ mesaj("Transmisia merge numai cu browserul conectat. Deschide pagina fără cheia din adresă.", true); }
citesteStarea().then(citesteCanalele);
citesteAdresele();
umpleSursele();
setInterval(function(){ if(!document.hidden){ citesteStarea(); } }, 5000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Templates texts above, translated on request in receiver language (traducere_pagini.py). A new
# or changed text in template is also written here (web page text test requests
# it). page footer: piece about decoder, changed by sablonPagina when wasm decoder also has H.264
NOTA_MPEG2 = ("Canalele cu imagine MPEG-2 și sunetul AC-3 (unde browserul nu îl redă singur) se decodează în browser, pe "
	"procesorul calculatorului, cu decodorul FFmpeg (LGPL-2.1) venit tot cu imaginea: ")
NOTA_TOATE = ("Imaginea MPEG-2 sau H.264 și sunetul pe care browserul nu le redă singur se decodează în browser, pe "
	"procesorul calculatorului, cu decodorul din browser (FFmpeg, LGPL-2.1) venit tot cu imaginea: ")

TEXTE_PAGINA = {
	"html": (
		N_("TV în browser"),
		N_("Pornește canalul de pe televizor"),
		N_("Poți vedea acum"),
		N_("Canalele de pe frecvența televizorului merg mereu. Altele merg numai dacă un tuner e liber și "
			"antena nu trebuie să se rotească."),
		N_("Nu merg acum"),
		N_("Reîmprospătează lista"),
		N_("Transmisii active"),
		N_("Televizorul și înregistrările au prioritate: o transmisie se oprește singură înainte ca "
			"televizorul sau o înregistrare să aibă nevoie de tunerul ei."),
		N_("Playlisturi pentru playerele din casă"),
		N_("Un playlist (M3U) descărcat de aici sau din lista de canale deschide în VLC, Kodi sau alt "
			"player numai canalele din el, numai din rețeaua de acasă. Adresa unui canal ține 7 zile, a unei "
			"liste 30 de zile; o poți revoca oricând."),
		N_("Setări"),
		N_("Permite transmisia în browser"),
		N_("Da"),
		N_("Nu"),
		N_("Permite transmisia în standby"),
		N_("Cel mult transmisii odată"),
		N_("Oprire când nu se mai uită nimeni, după"),
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__. Redarea folosește biblioteca mpegts.js "
			"(Apache-2.0), venită cu imaginea: <a href=\"/tv/mpegts-licenta.txt\">licența</a>. Canalele cu "
			"imagine MPEG-2 și sunetul AC-3 (unde browserul nu îl redă singur) se decodează în browser, pe "
			"procesorul calculatorului, cu decodorul FFmpeg (LGPL-2.1) venit tot cu imaginea: <a "
			"href=\"/tv/tv-wasm/ffmpeg-licenta.txt\">licența și sursa</a>; toate licențele sunt în <a "
			"href=\"/licences\">Licențe</a>."),
		# same note when wasm decoder also has H.264 (sablonPagina)
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__. Redarea folosește biblioteca mpegts.js "
			"(Apache-2.0), venită cu imaginea: <a href=\"/tv/mpegts-licenta.txt\">licența</a>. Imaginea MPEG-2 sau "
			"H.264 și sunetul pe care browserul nu le redă singur se decodează în browser, pe procesorul "
			"calculatorului, cu decodorul din browser (FFmpeg, LGPL-2.1) venit tot cu imaginea: <a "
			"href=\"/tv/tv-wasm/ffmpeg-licenta.txt\">licența și sursa</a>; toate licențele sunt în <a "
			"href=\"/licences\">Licențe</a>."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("fără termen"),
		N_("Receptorul nu răspunde."),
		N_("(pe televizor)"),
		N_("Pornește"),
		N_("Deschide în VLC"),
		N_("Niciun canal nu se poate porni acum."),
		N_(", spre"),
		N_(", fără spectator acum"),
		N_(", player extern"),
		N_("Oprește"),
		N_("Nicio transmisie acum."),
		N_("Porniri noi care se mai pot face până la repornirea receptorului:"),
		N_(". O pornire după o pauză ține 4 MB din memoria driverului video până la repornire; schimbarea "
			"canalului pe aceeași frecvență și reîncărcarea paginii nu costă nimic."),
		N_("Memoria driverului video e pe sfârșite. Repornește receptorul ca să poți transmite din nou."),
		N_("Revoci"),
		N_("? Playerele care îl folosesc nu mai primesc canalele, iar adresa nu mai merge niciodată. Dacă "
			"îl vrei din nou, descarci alt playlist."),
		N_("Nu"),
		N_("Da, revocă"),
		N_("Playlist"),
		N_(", toate canalele"),
		N_("Făcut"),
		N_("din"),
		N_(". Expiră:"),
		N_(". Folosit ultima dată"),
		N_("Revocă"),
		N_("Niciun playlist dat."),
		N_("Transmisia în browser e oprită din setări."),
		N_("Alege un canal și apasă Pornește."),
		N_("Playerul nu s-a încărcat de pe receptor."),
		N_("Transmisia merge numai cu browserul conectat. Deschide pagina fără cheia din adresă."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
