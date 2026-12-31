# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# aplicatii_web.py: routes for phone apps, in web interface (HdsWebControl).
#
# Standard apps for Enigma2 receivers (remote control, channel list, guide, timers, m3u lists: dreamDroid, Kodi
# with pvr.vuplus, Home Assistant, VLC and others) talk to the receiver via their public routes: /web/* in XML
# (classic set) and /api/* in JSON. Here are the same route names, parameters, XML elements and JSON keys,
# written from scratch based on the public form of responses (after reading each client), without code taken
# from other web interfaces (license note at the top of
# plugin.py). Logic is image-based: bouquets and their content from
# canale_web.py, channel startup and keys from plugin.py (zapReferinta, _sendKey), timers via Components/HdsTemporizare.py
# and Components/HdsInregistrariProgramate.py (same rules as /timers page), capture
# via ScreenshotResource, logos from Renderer/Picon.py paths, read on the channel list file thread.
#
# Reported version (e2webifversion, webifver) is VERSIUNE_WEBIF, digits only: Kodi stays on classic set
# /web/*, and dreamDroid starts all its functions (now/next, POST commands). No name before the digits.
#
# RULE 0, WEB8: the barrier below has been removed; routes respond to anyone,
# only the human-set password remains (see _gate). Points 2-6b describe the previous
# barrier. BARRIER (_gate, for each route here, before any reading):
# factory default and no password at home; from the internet nothing, until the user enables outside access.
# 1. "Phone Apps" setting (config.plugins.hdswebcontrol.apps) is enabled by default;
#    if disabled, all routes here return 404;
# 2. local network (esteReteaLocala): 10/8, 172.16/12, 192.168/16, 127/8, 169.254/16, ::1, fe80::/10, fc00::/7 and IPv4
#    addresses written in IPv6 (::ffff:a.b.c.d); NOT 100.64/10 (operator NAT: addresses shared between subscribers) and no public
#    address. From outside it: 403 as long as "Access from outside the home" (config.plugins.hdswebcontrol.aplicatii_afara) is off,
#    as it comes from the factory;
# 3. a request coming from a page (Origin or Referer of a host other than Host, Sec-Fetch-Site cross-site when
#    the browser sends it) receives 403, from home and outside; apps do not send these headers;
# 4. FROM HOME, with the receiver's Host header (IP written in digits, its name, its name with endings given by routers:
#    .lan, .home, .localdomain, .home.arpa, .local; hdsatelit.local; L.gazdaProprie =
#    association.gazdaPermisa with plugin._homeName, EXACT name only): no password, as it comes from the factory.
#    What the app has written in User / Password is not checked or counted: apps that already have something written
#    there (root and 1234, admin, root, pass or anything else) proceed. Only when the user has set a password from the
#    home network and checked the web interface (L.codAcasa = plugin.parolaWebCeruta, Components/HdsParolaLocala.py),
#    and from home HTTP Basic is requested with any user and their password (one password
#    for everything, only if they set
# it); 4b. FROM HOME, with a name in Host that the receiver does not know (another name given by the router, e.g., with
#    .fritz.box, a name set by the user in their DNS or in the computer's hosts file): same as point 4, no password,
#    when the request cannot come from a web page (_noPage): no Origin, no Referer, no Sec-Fetch-* and with a
#    User-Agent that is not a browser's (no Mozilla/). Apps (Kodi, VLC, Home Assistant, dreamDroid, okhttp,
#    CFNetwork) do not send any of these. A page re-linked via DNS (DNS rebinding) has its own Host, and Origin / Referer
#    are also its own, so point 3 does not stop it; the browser User-Agent stops it: measured in Chromium 156,
#    fetch and XMLHttpRequest send the whole browser User-Agent when the script sets another one (GET without Origin
#    and, with referrerPolicy no-referrer, without Referer; POST with Origin). Other unmeasured browsers: one that
#    lets the script change the User-Agent would pass only with GET, without Referer. A request that looks like a browser with
#    an unknown name passes to point 5 (with password), as before;
# 5. FROM OUTSIDE THE HOME (with Access from outside the home enabled) and from home, from a browser, with
#    another name in Host: HTTP Basic, any user (apps have root written), password = password for apps (12 letters and
#    digits in groups of 4, created on the receiver, separate from root password, shown on TV in the web interface screen
#    and in /settings),
#    or the key for scripts (?token= also works); from home the user's password also works, when set. Without header: 401
#    with WWW-Authenticate challenge (Kodi, VLC, libcurl send password only after it). A request that looks like a
#    browser (User-Agent with "Mozilla/") receives 401 without challenge: the browser does not show the password window,
#    so it does not remember it to send it later by itself from other pages. Sec-Fetch-* headers do not help here: browsers
#    do not send them to an http address. Wrong password GRESELI_MAX times from the same address outside the home:
#    429 for BLOCARE_S seconds and a message on TV (from home, with receiver name, errors are not counted). At home, a
#    foreign Host from a browser requests a password because a page re-linked via DNS (DNS rebinding) sends its own Host, and
#    Origin / Referer are also its own (guard against the internet, unseen by apps);
# 6. commands (channel, keys, volume, standby, message, timers) are under the same barrier; complete shutdown and
#    receiver restart (powerstate 1, 2) are done from here with the 'Allow power off and receiver restart from apps'
#    option (config.usage.hds_powerstate_aplicatii, TDN0112S / TODO 15.11 10:05 MI2, Rule 0; Yes from factory in 02.12.2026)
#    are done as on 8081, via the menu path (TryQuitMainloop 1 or 2). Interface restart (powerstate 3) gives, from
#    0.7.6, as on port 8081: plugins and tools that request it on port 80 thought it was done (TODO 13.11 11:02); it is
#    done via the menu path (TryQuitMainloop 3, with the question on TV during an ongoing recording). 6b. COMMANDS
# FROM A BROWSER (from 0.7.7): from home, without a password set by the user (points 4 and 4b), routes that change something
#    (COMMANDS: channel, keys, volume, standby and interface restart, message, timers, recording, movie deletion,
#    list reloading, stream for transcoding /web/stream, which takes a tuner) do not receive, by any method, a request
#    that looks like a browser and does not come from a receiver page (_commandFromForeignBrowser):
#    403. With the receiver's IP in Host, a page from the internet
#    opened in the user's browser sends <img src=".../web/moviedelete?..." referrerpolicy="no-referrer">
#    or fetch(..., {mode: "no-cors", referrerPolicy: "no-referrer"}) without Origin and without Referer, and Sec-Fetch-*
#    does not go to an http address (point 3 does not stop it). What the page cannot hide: the browser's
#    User-Agent (in no-cors the header set by the script is discarded; in cors Chromium sends its entire User-Agent,
#    and Firefox and WebKit ask first with OPTIONS, all with foreign Origin, so 403 at point 3). The sign of
#    browser: any Sec-Fetch-* header or a browser engine in User-Agent
#    (_BROWSER_ENGINES; Mozilla/ alone no: PowerShell and PC programs made with Indy have it without engine). Pass
#    as before: apps and scripts (Kodi, dreamDroid with okhttp, Home Assistant with aiohttp, VLC, curl, PowerShell:
#    without Sec-Fetch-* and without browser engine), receiver pages (its own Origin or Referer, Sec-Fetch-Site
#    same-origin), address written by the user in the browser bar on https (Sec-Fetch-Site none and Sec-Fetch-Mode
#    navigate), ?token= and password (a page does not have them). On http, a command address written or bookmarked in
#    the browser looks the same as that of a foreign page, so it also receives 403. Routes that only read (channels,
#    guide, m3u lists, /file, /picon, statusinfo, movie list) remain open to the browser, as well as capture (/grab):
#    without Access-Control-Allow-Origin, a foreign page cannot read the picture, and users look at /grab from the
#    browser and put it in their home pages. The
# first good request of a new app (address + app type, from a fixed vocabulary), with or without password, puts
# "Application connected" on the TV. Password and seen apps stay in CALE_PAROLA (0600, outside the settings file);
# the settings copy (Components/HdsCopieSetari.py) takes it into settings.tar.gz and puts it back only on the same
# receiver (FISIERE_PROPRII), so the password remains even after a new version. "New password for apps" changes it and
# clears the list.
# Host header: a request to a route here passes the Host gate (gazdaPermisa, called from _allowedHostRequest) with
# receiver name and router endings (L.gazdaProprie, as in point 4), from home with any name when not coming from a page
# (_noPage, point 4b; with user password set, the barrier then asks for the password, with app challenge) and, with
# a Basic header, with any other name; the barrier then verifies the password (point 5), with error counting. Without
# Basic header, a foreign name from a browser or outside the house receives 403 from the Host gate, like the rest of
# the interface (which does not receive router endings).
# /api/statusinfo, /api/zap and /api/remotecontrol already exist for the panel (interface cookie, X-HDS-CSRF header) and
# scripts (?token=): the form here responds to requests with Authorization: Basic and those without ?token=, without
# X-HDS-CSRF and without interface cookie (Home Assistant from home, no password); others work as before (Choose,
# from routes; esteCerereAplicatie). Receiver pages always send X-HDS-CSRF or ?token= (request function in each).
#
# Routes (GET, POST and HEAD the same; 200 also for a command that didn't execute, status is in
#   body): /web/deviceinfo, /web/about, /web/currenttime, /web/signal, /web/tunersignal, /web/settings
#   /web/getservices[?sRef=], /web/getallservices[?type=tv|radio]
#   /web/zap?sRef=, /web/remotecontrol?command=[&type=long], /web/vol?set=state|up|down|mute|setNN,
#   /web/powerstate[?newstate=0|3|4|5], /web/message?text=[&type=&timeout=]
#   /web/epgservice?sRef=[&time=&endTime=], /web/epgservicenow?sRef=, /web/epgservicenext?sRef=,
#   /web/epgnow?bRef=, /web/epgnext?bRef=, /web/epgnownext?bRef=, /web/getcurrent
#   /web/epgbouquet?bRef=[&time=&endTime=], /web/epgmulti?bRef=[&time=&endTime=], /web/epgsearch?search=
#   /web/servicelistreload?mode=0|1|2|3|4, /web/subservices, /web/streamsubservices[?sRef=], /web/external
#   /web/timeraddbyeventid?sRef=&eventid=[&justplay=&dirname=&tags=]
#   /web/timerlist, /web/timeradd, /web/timerchange, /web/timerdelete, /web/timercleanup, /web/recordnow, /web/moviedelete
#   /web/getlocations, /web/getcurrlocation, /web/movielist[?dirname=&tag=], /web/gettags
#   /web/stream.m3u?ref=[&name=], /web/services.m3u?bRef=, /web/streamcurrentm3u (and streamm3u, servicesm3u)
#   /web/ts.m3u?file=[&name=] (and tsm3u): list m3u with /file address of a recording
#   /web/stream?StreamService=: channel for transtreamproxy (transcoding to phone on Vu+ with encoder, port 8002),
#     only from receiver (flux_transcodare_web.py)
#   /api/statusinfo, /api/about, /api/deviceinfo, /api/currenttime, /api/tunersignal, /api/bouquets?stype=tv|radio,
#   /api/getservices, /api/getallservices, /api/zap, /api/remotecontrol, /api/vol, /api/powerstate, /api/message,
#   /api/epgnow, /api/epgnext, /api/epgnownext, /api/epgservice, /api/epgservicenow, /api/epgservicenext,
#   /api/timerlist, /api/timeradd, /api/timerchange, /api/timerdelete, /api/timercleanup, /api/getlocations,
#   /api/getcurrlocation, /api/movielist[?dirname=&tag=], /api/gettags, /api/streamm3u, /api/servicesm3u,
#   /api/tsm3u?file=
#   /api/servicelistreload, /api/subservices, /api/streamsubservices, /api/getcurrent, /api/signal, /api/settings,
#   /api/external, /api/epgbouquet, /api/epgmulti, /api/epgsearch, /api/timeraddbyeventid, /api/getsatellites
#   /picon/<reference with _>.png, /file?file=<path to a logo or recording>[&action=stream] (PLAYBACK),
#   /grab?format=&mode=&r= (capture)
# /web/session responds 404 intentionally: clients go without session to 404.
#
# RECORDINGS (/web/movielist, /api/movielist, from 0.2.5): movies of a recording location, from the same list as
# the panel (filme_web.citesteLista: same files, same order as on TV, max filme_web.MAX_FILME), plus what apps
# read next to each recording: .meta (channel, description, time, tags, length), .eit (long description),
# .ap (length, when .meta is not up to date) and .cuts (where playback left off, from panel list).
# - dirname: only a recording location (_locations, like /web/getlocations) or a folder within it; without dirname,
#   current location (/web/getcurrlocation). On enigma2 thread only text is verified (absolute path, no "..", no \x00
#   and other control characters); location is verified on file thread, with realpath: a link exiting the location
#   does not pass, a location that is the disk root is not accepted. Movies that are links outside the location are
#   skipped; files next to the movie are opened only if they are regular files (not links, pipes or devices).
# - tag: space-separated tags; only movies having all of them remain.
# - at most MAX_FILME_APLICATII movies per response (in JSON, "message" states it when the list is truncated).
# - the disk (realpath, folder, files) is read ONLY on the "recordings" file thread of the channel list provider,
#   separate from the logo thread: a sleeping or failed USB disk does not hold the TV or the logos. The response leaves
#   from thread enigma2, after at most TERMEN_FILME_S. Disk not responding in time: /web/movielist gives 503 with
#   Retry-After (Kodi then keeps the old list; an empty list would delete it), /api/movielist gives
#   "result": false and the message. Same for a folder that exists but cannot be read (disk error during reading).
#   A foreign location or a missing folder (disk removed): empty list in XML, "result": false in JSON.
# - moviemove and movierename do not exist (404); /file provides recordings only for playback.
#
# COMMANDS ON RECORDINGS, with the same gate (_gate) as all routes here:
# - /web/recordnow, /api/recordnow: like RECORD key (InfoBar.startInstantRecording), until end of show;
#   recordnow=infinite: no limit. Current channel; channels that cannot be recorded and disk are checked beforehand.
# - /web/moviedelete, /api/moviedelete (sRef): like deleting from the movie list (offlineOperations: movie and files next to
#   it), only from a recording location (fisierPermis), and the real path stays there (an external link does not pass; on thread
#   FIR_INREGISTRARI, a sleeping disk does not keep the TV on). A recording in progress or the currently playing movie
#   cannot be deleted.
#
# RECORDING FOLDER (/web/timeradd, /api/timeradd: dirname): a recording location (_locations, like
# /web/getlocations) is taken immediately; another folder (a subfolder of a location, another disk) must be under
# RADACINI_INREGISTRARI (/media/, /hdd/), absolute path without ".." and without control characters (dosarCerut, on thread
# enigma2), then on the file thread FIR_INREGISTRARI (dosarInregistrare, with TERMEN_FILME_S): it exists, is writable,
# and its real path (links followed; on receiver /media/hdd is a link to /run/media/<disk>) is on a disk: its mount point
# from /proc/mounts is not the receiver root and not memory (FARA_DISC: tmpfs, like /media itself). Thus a link leading
# to receiver memory does not pass. A folder that does not pass: the recording is placed in the usual location
# (like enigma2 at startup, when the folder is missing), and the message says so (TXT_DOSAR_RESPINS). An empty
# dirname or "None" (as /web/timerlist writes it when missing) = usual location. /timerchange takes only locations.
#
# DECODING (/web/timeradd, /api/timeradd, /timerchange: decode=now|later, and 0|1): the "Decrypt now" / "Decode later"
# recording selection (Components/HdsDecodare.py) works ONLY with the decoding program on the receiver; without it, the
# parameter is not read. Without the parameter (phone apps do not know it), the new timer takes the setting from the
# configuration (factory default "Decrypt now", so same as before); an unknown value is ignored in the same way.
# /api/timerlist adds "decoding" to every timer, also only with the program.
#
# PLAYBACK (/file?file=<path>, from 0.2.5): a recording or movie is played on the phone as requested by the apps: Kodi
# (pvr.vuplus: <address>/file?file=<e2filename>, with Range for each jump), dreamDroid (same /file, passed to the video player
# or downloaded), VLC and m3u players (/web/ts.m3u?file=, /api/tsm3u?file=, /file?action=stream&file=: a list with the
# /file address, without password).
# - on thread enigma2 only text: known video or audio extension (TIPURI_REDARE), absolute path in a recording
#   location or in a folder within it (fisierPermis: no "..", no control characters). Any other path works
#   as before, for logos (only PNG from logo folders). The Range header is also read as text.
# - on the stream thread (one for each stream; never the "recordings" thread of the list or the logo one): realpath
#   and real location (a link exiting the location does not pass), extension of the real path, opening (O_NOFOLLOW,
#   O_NONBLOCK; only regular file: not a link, pipe or device) and fstat, then each chunk (BUCATA_FLUX bytes) and
#   closing. The thread hands results to thread enigma2 via M.predaPeFir = reactor.callFromThread, which in e2reactor
#   (from 0.1.7) wakes the loop via waker. Opening has a timeout (TERMEN_DESCHIDERE_S): a disk not responding
#   gives 503 with Retry-After, and the thread closes the file when it returns. A sleeping USB disk does not
#   hold the TV: thread enigma2 never waits for the disk.
# - response: 200 (full file) or 206 (single range, Content-Range), Content-Length, Accept-Ranges: bytes, MIME type
#   by extension; 416 with "Content-Range: bytes */<size>" when the range has no bytes in the file; a Range written
#   differently (other unit, multiple ranges) or accompanied by If-Range is ignored: full file, with 200. HEAD: same
#   headers, no body. Size is from fstat at request time: a recording being written is served up to the current disk
#   position without waiting; Kodi requests again (Range from where it left off) and receives the new size.
# - throttle: the response is a Twisted producer (push, _Flux): one chunk requested to the thread at a time; the next is
#   requested only after the previous one has been delivered to the connection and only as long as the connection has not
#   requested a pause (pauseProducing, when its buffer exceeds 64 KiB). A slow phone keeps at most one chunk and the buffer in memory.
# - the application closing the connection (stopProducing, notifyFinish with error): the stream stops immediately and its
#   slot is freed; the thread stops reading and closes the file (after the current read, if any).
# - at most MAX_FLUXURI_APARAT streams from the same device (Kodi keeps two connections on the same file after a seek) and
#   MAX_FLUXURI in total (the next receives 503 with Retry-After), at most MAX_FIRE_FLUX live reading threads (including
#   those stuck on an unresponsive disk). Each stream in the log: application and address, file, how much was sent and
#   why it stopped (no passwords or headers).
# - guarded connection (_pazesteLegatura): a phone that leaves Wi-Fi without closing the connection is kept in
#   TERMEN_TCP_S (TCP_USER_TIMEOUT for sending, keepalive for idle), not 15-30 minutes, and the stream slot is freed;
#   a player paused is not cut off, as the phone still responds.
# - the barrier is the same (_gate). Stopping: REDARE_INREGISTRARI = False (/file then provides only logos, as in 0.2.4)
#   or the "Phone apps" setting is turned off (all routes here).
#
# STREAM: m3u lists have the usual format, http://<ip>:8001/<reference>. On 8001 it listens to the image stream server
# (Hds/DabT2/server8001.py); by default, it also responds to devices on the home network,
# without a password (config.misc.hds_fluxuri_retea_acasa setting, enabled), never from the internet. In m3u lists there is no
# password. A file reference (recording) does not work on 8001: the server receives only channel references without a
# path (400 otherwise), and enigma2 does not create a recording from a file (eServiceFactoryDVB::record, lib/service/servicedvb.cpp),
# so no demux, no decoder. Recordings go to the phone via /file (PLAYBACK), read from the disk.
#
# THREAD: everything runs on the enigma2 thread, from memory and the EPG cache (C++), except for logos (read on the
# channel list file thread, canale_web._Provider.in_fir), the recording list (the "recordings" thread of the
# same provider), the /file streams (one thread for each stream, see PLAYBACK) and capture (its thread). The file
# does not import anything from enigma2 upon loading: PC tests provide their provider (M) and their links (L).

import json
import os
import re
import time

VERSIUNE_WEBIF = "1.8.0"
NUME_IMAGINE = "HDSatelit"
CALE_PAROLA = "/etc/enigma2/hdswebcontrol-aplicatii.json"
PROVOCARE = b'Basic realm="HDSatelit", charset="UTF-8"'
LITERE_PAROLA = "abcdefghjkmnpqrstuvwxyz23456789"   # no 0/o, 1/l/i
GRUPE_PAROLA = 3
GRESELI_MAX = 5
BLOCARE_S = 300
FEREASTRA_GRESELI_S = 600
MAX_ADRESE = 256
MAX_VAZUTE = 20
PORT_FLUX = 8001
# Signed addresses can exceed 4000 characters; we keep the processing capped.
MAX_REF = 8192
# powerstate 3: TryQuitMainloop after so many milliseconds, so the response to the application leaves first (like /power)
DUPA_REPORNIRE_MS = 1500
MAX_ARG = 2048
MAX_NUME = 200
MAX_DESCRIERE = 4000
MAX_MESAJ = 500
PAUZA_MESAJ_S = 2.0
MAX_SERVICII = 10000
MAX_EVENIMENTE = 1000
MINUTE_GHID = 7 * 24 * 60
DURATA_MAX_TEMPORIZATOR_S = 7 * 24 * 3600
MAX_ETICHETE = 10
TERMEN_SIGLA_S = 5
MAX_SIGLA = 256 * 1024
MAX_FILME_APLICATII = 500   # movies on response (the panel list also stops at filme_web.MAX_FILME)
MAX_DOSARE = 100            # subfolders in "bookmarks"
MAX_CALE = 1024
MAX_FISIER_MIC = 4096       # .meta and .eit (enigma2 reads exactly 4096 bytes from an .eit)
TERMEN_FILME_S = 20         # like the panel list (filme_web.TERMEN_LISTA_S): a sleeping USB disk starts in a few seconds
FIR_INREGISTRARI = "inregistrari"
RADACINI_INREGISTRARI = ("/media/", "/hdd/")   # where the folder of a recording placed from applications can be
# (dirname) file systems that are not a disk (a recording folder cannot reside on them)
FARA_DISC = ("tmpfs", "ramfs", "rootfs", "devtmpfs", "proc", "sysfs", "squashfs", "overlay")
REF_INREGISTRARE = "1:0:0:0:0:0:0:0:0:0:"
REF_FILM = "4097:0:0:0:0:0:0:0:0:0:"
# playback (/file, since 0.2.5); REDARE_INREGISTRARI = False stops it (/file then only serves logos, as in 0.2.4)
REDARE_INREGISTRARI = True
MAX_FLUXURI = 4                         # /file streams at once, from all devices; the next receives 503
MAX_FLUXURI_APARAT = 2                  # from the same device (Kodi keeps two connections on a file after a seek)
MAX_FIRE_FLUX = MAX_FLUXURI + 2         # live reading threads, including those remaining on an unresponsive disk
TERMEN_TCP_S = 120                      # the phone left without closing the connection is kept for at most this long
BUCATA_FLUX = 64 * 1024                 # bytes read at once; one chunk in transit on the stream (throttle)
TERMEN_DESCHIDERE_S = TERMEN_FILME_S    # opening and fstat; after this long 503 (a sleeping USB disk starts in a few s)
PAUZA_FLUX_S = 10                       # Retry-After when all streams are occupied
PORT_WEB = 80
# extensions allowed for playback: list movies (filme_web.EXTENSII_FILME), recordings, other video and audio
TIPURI_REDARE = {
	"ts": b"video/mp2t", "m2ts": b"video/mp2t", "mts": b"video/mp2t", "mkv": b"video/x-matroska", "webm": b"video/webm",
	"mp4": b"video/mp4", "m4v": b"video/x-m4v", "mov": b"video/quicktime", "3gp": b"video/3gpp", "avi": b"video/x-msvideo",
	"divx": b"video/x-msvideo", "mpg": b"video/mpeg", "mpeg": b"video/mpeg", "vob": b"video/mpeg", "dat": b"video/mpeg",
	"flv": b"video/x-flv", "ogv": b"video/ogg", "wmv": b"video/x-ms-wmv",
	"mp3": b"audio/mpeg", "mp2": b"audio/mpeg", "aac": b"audio/aac", "m4a": b"audio/mp4", "flac": b"audio/flac",
	"ogg": b"audio/ogg", "oga": b"audio/ogg", "opus": b"audio/ogg", "wav": b"audio/wav", "wma": b"audio/x-ms-wma",
	"ac3": b"audio/ac3", "mka": b"audio/x-matroska",
}
# settings read by applications (Kodi requests recording margins), given even when they have the factory value; RULE 0, WEB8:
# /web/settings also provides all other settings from /etc/enigma2/settings, with keys and passwords, as in the file
SETARI_PERMISE = ("config.recording.margin_before", "config.recording.margin_after", "config.usage.default_path")
CALE_SETARI = "/etc/enigma2/settings"

# reference flags that are not channels (eServiceReference: isDirectory, isMarker, isNumberedMarker, isInvisible)
DOSAR = 1
MARCAJ = 64
MARCAJ_NUMEROTAT = 256
ASCUNS = 512

_CONTROL = re.compile(u"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f￾￿]")
_SUROGATE = re.compile(u"[\ud800-\udfff]")
_SPATII = re.compile(u"[\t\r\n ]+")
_REF = re.compile(r"^\d{1,4}:\d{1,5}(:[0-9A-Fa-f]{1,8}){8}:")
_NUME_SIGLA = re.compile(r"^[A-Za-z0-9_]{1,120}$")
_ETICHETA = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")

def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated upon use."""
	return text


# application type, by User-Agent, from a fixed vocabulary (text copied from the header never reaches the TV)
_APLICATII = (
	("kodi", "Kodi"),
	("dreamdroid", "dreamDroid"),
	("homeassistant", "Home Assistant"),
	("home assistant", "Home Assistant"),
	("libvlc", "VLC"),
	("vlc/", "VLC"),
	("okhttp", N_("aplicație Android")),
	("dalvik", N_("aplicație Android")),
	("cfnetwork", N_("aplicație iPhone")),
	("lavf", N_("player video")),
	("aiohttp", N_("program Python")),
	("python", N_("program Python")),
	("curl", "curl"),
	("wget", "wget"),
	("mozilla/", N_("browser")),
)
APLICATIE = N_("aplicație")
# recording list; the last two are the panel list texts (filme_web.py), already translated
TXT_LOC_STRAIN = N_("Dosarul cerut nu este printre locurile înregistrărilor.")
TXT_LISTA_TAIATA = N_("Lista arată cel mult %d filme dintr-un dosar.")
TXT_DOSAR_NECITIT = N_("Dosarul filmelor nu se poate citi.")
TXT_DISC_INCET = N_("Discul nu a răspuns la timp. Încearcă încă o dată.")
# timer set from applications with a folder that does not pass (RECORDING FOLDER)
TXT_DOSAR_RESPINS = N_("Dosarul cerut nu există pe un disc al receptorului, așa că înregistrarea merge în locul obișnuit.")
# playback (/file): all streams occupied
TXT_FLUXURI_OCUPATE = N_("Receptorul trimite deja cât poate deodată: %d înregistrări aceluiași aparat, %d în total. "
	"Încearcă din nou după ce se oprește una.")

# JSON routes under /api; the first three already exist in plugin.py and are chosen via Alege
NUME_API_VECHI = (b"statusinfo", b"zap", b"remotecontrol")
NUME_API = NUME_API_VECHI + (
	b"about", b"deviceinfo", b"currenttime", b"tunersignal", b"bouquets", b"getservices", b"getallservices",
	b"vol", b"powerstate", b"message", b"epgnow", b"epgnext", b"epgnownext", b"epgservice", b"epgservicenow",
	b"epgservicenext", b"timerlist", b"timeradd", b"timerchange", b"timerdelete", b"timercleanup", b"getlocations",
	b"getcurrlocation", b"movielist", b"streamm3u", b"servicesm3u", b"tsm3u", b"gettags", b"recordnow", b"moviedelete",
	b"servicelistreload", b"subservices", b"streamsubservices", b"getcurrent", b"signal", b"settings", b"external",
	b"epgbouquet", b"epgmulti", b"epgsearch", b"timeraddbyeventid", b"getsatellites")
NUME_API_NOI = tuple(n for n in NUME_API if n not in NUME_API_VECHI)

CEAS = time.monotonic       # probes replace it


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsWebControl] aplicatii: %s" % _CONTROL.sub("?", str(text)))


# ---------------------------------------------------------------- texts and response writing

def curat(text, maxim=MAX_NUME, randuri=False):
	"""Text from satellite or request, ready to be put in XML 1.0 and JSON: non-UTF-8 bytes become U+FFFD, DVB newline (0x8A)
	becomes newline, control characters and those forbidden in XML are removed; without `randuri`, newlines and spaces
	in the string become a single space. Truncated at `maxim`."""
	if text is None:
		return u""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	elif not isinstance(text, str):
		text = str(text)
	text = _SUROGATE.sub(u"�", text.replace(u"\u008a", u"\n"))
	text = _CONTROL.sub(u"", text)
	if randuri:
		text = text.replace(u"\r\n", u"\n").replace(u"\r", u"\n").replace(u"\t", u" ")
	else:
		text = _SPATII.sub(u" ", text)
	return text.strip()[:maxim]


def _scapa(text):
	return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
		.replace("'", "&apos;"))


def _valoare(v):
	"""Logical values as in Python (True / False), missing as "None", decimal numbers, cleaned and escaped texts."""
	if v is True:
		return "True"
	if v is False:
		return "False"
	if v is None:
		return "None"
	if isinstance(v, int):
		return "%d" % v
	if isinstance(v, float):
		return "%.2f" % v
	return _scapa(curat(v, 100000, randuri=True))


def _nod(nume, valoare, parti):
	if isinstance(valoare, list):
		parti.append("<%s>\n" % nume)
		for n, v in valoare:
			_nod(n, v, parti)
		parti.append("</%s>\n" % nume)
	else:
		parti.append("<%s>%s</%s>\n" % (nume, _valoare(valoare), nume))


def xml(radacina, copii):
	"""XML document: UTF-8 header on the first line, elements (name, value | [children]), `\\n` at the end."""
	parti = ['<?xml version="1.0" encoding="UTF-8"?>\n']
	_nod(radacina, copii, parti)
	return "".join(parti).encode("utf-8")


def _antete(request, tip):
	request.setResponseCode(200)
	request.setHeader(b"content-type", tip)
	request.setHeader(b"cache-control", b"no-store")
	request.setHeader(b"x-content-type-options", b"nosniff")


def _xml(request, radacina, copii):
	_antete(request, b"text/xml; charset=UTF-8")
	return xml(radacina, copii)


def _json(request, obiect):
	"""Default separators (", " and ": "): Kodi looks for the exact text "result": true."""
	_antete(request, b"application/json; charset=utf-8")
	return json.dumps(obiect, ensure_ascii=False).encode("utf-8", "replace")


def _simplu(request, bun, text):
	"""Response to a command in XML; text cannot be empty (Kodi treats empty element as missing)."""
	return _xml(request, "e2simplexmlresult", [("e2state", bool(bun)), ("e2statetext", text or ("OK" if bun else "-"))])


def _comanda(c, bun, text, **altele):
	if c.fel == "web":
		return _simplu(c.r, bun, text)
	rez = {"result": bool(bun), "message": text or ""}
	rez.update(altele)
	return _json(c.r, rez)


def _refuz(request, eroare):
	cod, text, antete = eroare
	request.setResponseCode(cod)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	request.setHeader(b"cache-control", b"no-store")
	for k, v in (antete or {}).items():
		request.setHeader(k, v)
	return (text + "\n").encode("utf-8")


def _ora(t):
	try:
		from Tools.HdsFormatOra import textOra
		return textOra("%H:%M", time.localtime(int(t)))
	except (ValueError, OverflowError, OSError):
		return ""


# ---------------------------------------------------------------- references

_campuriMemo = {}


def _campuri(ref):
	memoreaza = isinstance(ref, str) and len(ref) <= MAX_REF
	if memoreaza and ref in _campuriMemo:
		rez = _campuriMemo[ref]
	else:
		rez = _campuriMemorate(ref)
		if memoreaza:
			if len(_campuriMemo) >= 2048:
				_campuriMemo.clear()
			_campuriMemo[ref] = rez
	return (list(rez[0]), rez[1]) if rez is not None else None


def _campuriMemorate(ref):
	"""([type, flags, 8 fields], path) from reference; the name, by path (12th field), is not included."""
	parti = (ref or "").split(":")
	if len(parti) < 11:
		return None
	try:
		return tuple([int(parti[0]), int(parti[1])] + [int(p or "0", 16) for p in parti[2:10]]), parti[10]
	except ValueError:
		return None


def ref_buna(text):
	"""A service reference in enigma2 format (type:flags:8 hex fields:...), without control characters."""
	return bool(text) and len(text) <= MAX_REF and _REF.match(text) is not None and _CONTROL.search(text) is None


def steaguri(ref):
	c = _campuri(ref)
	return c[0][1] if c else 0


def eCanal(ref):
	"""A channel (not a folder, marker, or hidden entry)."""
	return ref_buna(ref) and not steaguri(ref) & (DOSAR | MARCAJ | MARCAJ_NUMEROTAT | ASCUNS)


# Types read by eEPGCache.lookupEvent, without changing the player chosen in the list.
_TIPURI_EPG_IPTV = (4097, 5001, 5002)
_SCHEME_EPG_IPTV = ("http", "https", "rtsp", "rtmp", "mms", "udp")


def _eIptv(campuri, cale):
	# SID/TSID/ONID are read natively as 16-bit. We do not truncate another identity
	# to the same key and do not treat a movie reference (service type/SID zero) as a channel.
	if campuri[0] not in _TIPURI_EPG_IPTV or not 0 < campuri[2] <= 0xFFFF or not 0 < campuri[3] <= 0xFFFF:
		return False
	if not all(0 <= v <= 0xFFFF for v in campuri[4:6]) or not any(campuri[4:6]):
		return False
	if not cale:
		return True
	adresa = _decodeazaCale(cale)
	if any(ch.isspace() or ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F for ch in adresa):
		return False
	try:
		from urllib.parse import urlsplit
		u = urlsplit(adresa)
		return u.scheme.lower() in _SCHEME_EPG_IPTV and bool(u.hostname) and (u.port is None or u.port > 0)
	except ValueError:
		return False


def ref_epg(ref):
	"""Cache reference without URL/name, with the real type and all identity fields
	(including namespace), without stream requests. None for an entry that is not a channel."""
	if not eCanal(ref) or any(ch in ref for ch in "\t\r\n"):
		return None
	c = _campuri(ref)
	if c is None:
		return None
	campuri, cale = c
	if campuri[1] & (DOSAR | MARCAJ | 128):  # isGroup: we do not manufacture a channel key from a group
		return None
	if campuri[0] == 1 and not cale:
		return "1:0:" + ":".join("%X" % v for v in campuri[2:10]) + ":"
	if _eIptv(campuri, cale):
		return "%d:0:" % campuri[0] + ":".join("%X" % v for v in campuri[2:10]) + ":"
	return None


def caleFisier(ref):
	"""Path of the played file (recording, movie), from the reference tail; "" for a channel."""
	c = _campuri(ref)
	if c is None:
		return ""
	return c[1] if c[1].startswith("/") else ""


_SCHEMA = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*)://")


def _decodeazaCale(text):
	"""Inverse of _codeazaCale: each %xx in the path back to character, as eServiceReference reads it."""
	return re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), text)


def caleLocala(ref):
	"""The decoded path when the reference points to a file on the receiver; None for a channel (no path) or for a
	stream address (http://, rtsp:// ..., encoded "%3a//" or not). A file:// address or a non-absolute path are
	returned as is, so that fisierPermis rejects them."""
	parti = (ref or "").split(":")
	if len(parti) < 11 or not parti[10]:
		return None
	m = _SCHEMA.match(_decodeazaCale(":".join(parti[10:])))
	if m and m.group(1).lower() != "file":
		return None
	return _decodeazaCale(parti[10])


def fisierPermis(cale, locuri):
	"""A file from a recording location or its subfolder (deleting movies, /file; /web/zap and /api/zap no
	longer use it since ZAP7). Only text is checked, no disk (zap comes on the enigma2 thread): absolute path, no
	"..", no control characters, at most MAX_CALE."""
	if not cale or len(cale) > MAX_CALE or any(ord(ch) < 0x20 or 0x7f <= ord(ch) <= 0x9f for ch in cale):
		return False
	if not os.path.isabs(cale) or ".." in cale.replace("\\", "/").split("/"):
		return False
	for loc in locuri:
		loc = loc.rstrip("/\\")
		if not loc:
			continue
		for forma in _formeLoc(loc):
			for sep in ("/", os.sep):
				if cale.startswith(forma + sep) and len(cale) > len(forma) + 1:
					return True
	return False


# /hdd is the image link to /media/hdd: the same location written in two ways (an app sends /media/hdd/movie/...,
# recording locations have /hdd/movie/), without reading the disk
_LEGATURI_LOC = (("/media/hdd", "/hdd"), ("/hdd", "/media/hdd"))


def _formeLoc(loc):
	forme = [loc]
	for din, spre in _LEGATURI_LOC:
		if loc == din or loc.startswith(din + "/"):
			forme.append(spre + loc[len(din):])
	return forme


def adresaFlux(ref, ip):
	"""Stream address of a channel for m3u lists: http://<ip>:8001/<first 10 fields>:, or the address from the
	reference tail for an internet channel. None if not possible."""
	c = _campuri(ref)
	if c is None:
		return None
	coada = c[1]
	if coada:
		try:
			from urllib.parse import unquote
			adresa = unquote(coada)
		except Exception:
			return None
		if adresa.startswith("http://") or adresa.startswith("https://"):
			return adresa if _CONTROL.search(adresa) is None and " " not in adresa else None
		return None
	if not ip:
		return None
	return "http://%s:%d/%s:" % (ip, PORT_FLUX, ":".join((ref or "").split(":")[:10]))


def numeAplicatie(user_agent):
	ua = (user_agent or "").lower()
	for cheie, nume in _APLICATII:
		if cheie in ua:
			return nume
	return APLICATIE


# ---------------------------------------------------------------- password and seen applications

_DATE = {"citit": False, "d": {}}
_VAZUTE_ACUM = set()
_GRESELI = {}
_ULTIMUL_MESAJ = [-3600.0]
_LEG = {"L": None, "M": None}


def _citesteFisier():
	try:
		with open(CALE_PAROLA, encoding="utf-8") as f:
			d = json.loads(f.read(65536))
	except (IOError, OSError, ValueError):
		return {}
	return d if isinstance(d, dict) else {}


def _salveaza(d):
	"""The file is written only by the owner (0600), via .new + rename. If writing fails, the password remains in
	memory until reboot."""
	_DATE["d"] = d
	_DATE["citit"] = True
	nou = CALE_PAROLA + ".nou"
	try:
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		try:
			date = json.dumps(d, ensure_ascii=True, sort_keys=True).encode("ascii")
			while date:
				date = date[os.write(fd, date):]
		finally:
			os.close(fd)
		try:
			os.chmod(nou, 0o600)
		except OSError:
			pass
		os.replace(nou, CALE_PAROLA)
	except (IOError, OSError) as eroare:
		_jurnal("nu am putut scrie %s: %s" % (CALE_PAROLA, eroare))


def _date():
	if not _DATE["citit"]:
		_DATE["d"] = _citesteFisier()
		_DATE["citit"] = True
	return _DATE["d"]


def uita():
	"""Module memory (probes)."""
	_DATE.update({"citit": False, "d": {}})
	_VAZUTE_ACUM.clear()
	_GRESELI.clear()
	_ULTIMUL_MESAJ[0] = -3600.0
	_ULTIMUL_REFUZ[0] = -3600.0
	del _FLUXURI[:]
	_FIRE_FLUX[0] = 0


def formaParola(text):
	"""Only the password for applications, created by _genereaza(): no separators or uppercase, including when
	concatenated. Not used for the root password or one chosen by a human: there, hyphens and other signs remain literal."""
	return "".join(ch for ch in (text or "").lower() if ch in LITERE_PAROLA or ch.isdigit())


def _genereaza():
	import secrets
	litere = "".join(secrets.choice(LITERE_PAROLA) for _i in range(4 * GRUPE_PAROLA))
	return "-".join(litere[i:i + 4] for i in range(0, len(litere), 4))


def parola(creeaza=True):
	"""Password for applications; created and written to disk the first time."""
	d = _date()
	p = d.get("parola")
	if isinstance(p, str) and len(formaParola(p)) >= 4 * GRUPE_PAROLA:
		return p
	if not creeaza:
		return ""
	nou = {"parola": _genereaza(), "creat": int(time.time()), "vazute": []}
	_salveaza(nou)
	_VAZUTE_ACUM.clear()
	_jurnal("parola pentru aplicatii facuta")
	return nou["parola"]


def parolaNoua():
	"""A new password; the old one no longer works from the next request, the list of seen applications is cleared."""
	nou = {"parola": _genereaza(), "creat": int(time.time()), "vazute": []}
	_salveaza(nou)
	_VAZUTE_ACUM.clear()
	_GRESELI.clear()
	_jurnal("parola noua pentru aplicatii")
	return nou["parola"]


def vazute():
	"""Applications seen from the current password (from home and without password): [{"name", "address", "first"}], newest at
	the end."""
	lista = _date().get("vazute")
	if not isinstance(lista, list):
		return []
	rez = []
	for v in lista[-MAX_VAZUTE:]:
		if isinstance(v, dict):
			rez.append({"nume": curat(v.get("nume"), 40), "adresa": curat(v.get("adresa"), 64),
				"prima": int(v.get("prima") or 0)})
	return rez


def _parolaDinAntet(antet):
	"""Password (bytes) from `Authorization: Basic ...`; None if the header is missing or not valid Basic."""
	if not antet:
		return None
	parti = antet.strip().split(None, 1)
	if len(parti) != 2 or parti[0].lower() != "basic":
		return None
	import base64
	import binascii
	try:
		brut = base64.b64decode(parti[1].strip().encode("ascii"), validate=True)
	except (binascii.Error, ValueError, UnicodeEncodeError):
		return None
	_utilizator, sep, p = brut.partition(b":")
	if not sep:
		return None
	return p


def _parolaLocalaBuna(primita):
	"""Human password from the home network (Components/HdsParolaLocala.py), when set; otherwise False."""
	try:
		from Components import HdsParolaLocala
		return HdsParolaLocala.verifica(primita.decode("utf-8", "replace"))
	except Exception:
		return False


def _parolaBuna(primita, jeton):
	"""Password for applications (no separators or uppercase) or key for scripts, in constant time."""
	import hmac
	asteptata = formaParola(parola(creeaza=True)).encode("ascii")
	data = formaParola(primita.decode("utf-8", "replace")).encode("ascii", "replace")
	bun = bool(data) and hmac.compare_digest(data, asteptata)
	if jeton:
		bun = hmac.compare_digest(primita, jeton.encode("utf-8")) or bun
	return bun


# ---------------------------------------------------------------- bariera

def _octetiIpv4(text):
	"""[a, b, c, d] from "a.b.c.d" (only decimal digits, 0..255), otherwise None."""
	parti = text.split(".")
	if len(parti) != 4:
		return None
	octeti = []
	for p in parti:
		if not 1 <= len(p) <= 3 or any(c not in "0123456789" for c in p):
			return None
		n = int(p)
		if n > 255:
			return None
		octeti.append(n)
	return octeti


def _grupeIpv6(text):
	"""The 8 groups of 16 bits of a written IPv6 address ("fe80::1", "::ffff:10.0.0.5"), otherwise None. Without ipaddress
	module: it is a separate package in the distribution, not included in the image (note from plugin._esteAdresaLocala)."""
	if text.count("::") > 1:
		return None
	if "." in text:
		# the last two groups written as IPv4
		i = text.rfind(":")
		if i < 0:
			return None
		octeti = _octetiIpv4(text[i + 1:])
		if octeti is None:
			return None
		text = text[:i + 1] + "%x:%x" % (octeti[0] << 8 | octeti[1], octeti[2] << 8 | octeti[3])
	if "::" in text:
		stanga, dreapta = text.split("::")
		parti_s = stanga.split(":") if stanga else []
		parti_d = dreapta.split(":") if dreapta else []
		if len(parti_s) + len(parti_d) > 7:
			return None
		parti = parti_s + ["0"] * (8 - len(parti_s) - len(parti_d)) + parti_d
	else:
		parti = text.split(":")
		if len(parti) != 8:
			return None
	grupe = []
	for p in parti:
		if not 1 <= len(p) <= 4 or any(c not in "0123456789abcdef" for c in p):
			return None
		grupe.append(int(p, 16))
	return grupe


def _formaAdresei(adresa):
	"""(bytes, None) for an IPv4 address or IPv4 written in IPv6 (::ffff:a.b.c.d), (None, groups) for an IPv6 one,
	(None, None) for any other text."""
	text = (adresa or "").strip().lower()
	if text.startswith("[") and text.endswith("]"):
		text = text[1:-1]
	if ":" not in text:
		return _octetiIpv4(text), None
	g = _grupeIpv6(text.split("%", 1)[0])          # without the zone of an address fe80::1%eth0
	if g is not None and g[:6] == [0, 0, 0, 0, 0, 0xffff]:
		return [g[6] >> 8, g[6] & 0xff, g[7] >> 8, g[7] & 0xff], None
	return None, g


def esteReteaLocala(adresa):
	"""True for home addresses: 10/8, 172.16/12, 192.168/16, 127/8 (the receiver itself), 169.254/16 (direct link, no
	DHCP), ::1, fe80::/10, fc00::/7 and IPv4 written in IPv6 (::ffff:a.b.c.d), following the same rules. NOT 100.64/10: it
	is the operator's NAT (CGNAT), with addresses shared between subscribers, so it is not the user's home. Any other text
	(public address, empty, name): False."""
	o, g = _formaAdresei(adresa)
	if o is not None:
		return (o[0] in (10, 127) or (o[0] == 172 and 16 <= o[1] <= 31) or (o[0] == 192 and o[1] == 168)
			or (o[0] == 169 and o[1] == 254))
	if g is None:
		return False
	return g == [0, 0, 0, 0, 0, 0, 0, 1] or (g[0] & 0xffc0) == 0xfe80 or (g[0] & 0xfe00) == 0xfc00


def esteReceptorul(adresa):
	"""True for a request from the receiver itself (127/8, ::1): the watchdog (hds-watchdog.py asks GET /api/statusinfo
	on 127.0.0.1, no key) and scripts on the receiver are not phone apps and do not appear on the TV."""
	o, g = _formaAdresei(adresa)
	return (o is not None and o[0] == 127) or g == [0, 0, 0, 0, 0, 0, 0, 1]


def _dinPagina(request, L):
	"""True if the request comes from a page of another host (or, when the browser says so, from another site)."""
	sfs = (L.antet(request, b"sec-fetch-site") or "").strip().lower()
	if sfs and sfs not in ("same-origin", "none"):
		return True
	origin = L.antet(request, b"origin")
	referer = L.antet(request, b"referer")
	if origin or referer:
		from .asociere import acelasiOrigin
		try:
			schema = "https" if request.isSecure() else "http"
		except Exception:
			schema = "http"
		return not acelasiOrigin(L.antet(request, b"host"), origin, referer, schema)
	return False


def _faraPagina(request, L):
	"""True when the request cannot come from a web page opened in a browser (point 4b from the file header): no
	Origin, no Referer, no Sec-Fetch-* header and with a User-Agent without Mozilla/. This is how apps from
	home enter, without a password, using a name the receiver does not know; a page re-linked via DNS remains
	stopped by the browser's User-Agent."""
	for antet in (b"origin", b"referer", b"sec-fetch-site", b"sec-fetch-mode", b"sec-fetch-dest"):
		if L.antet(request, antet):
			return False
	return "mozilla/" not in (L.antet(request, b"user-agent") or "").lower()


# Routes that change something on the receiver (point 6b from the file header), from /web and /api.
COMENZI = frozenset((b"zap", b"remotecontrol", b"vol", b"powerstate", b"message", b"timeradd", b"timerchange",
	b"timerdelete", b"timercleanup", b"timeraddbyeventid", b"recordnow", b"moviedelete", b"servicelistreload",
	b"stream"))

# Browser engine, in lowercase User-Agent: Chromium, Edge and Opera (AppleWebKit, like Gecko), Firefox (Gecko/), Safari
# (AppleWebKit), Internet Explorer (MSIE, Trident), old Opera (Presto), Konqueror (KHTML). Applications do not have it.
_MOTOARE_BROWSER = ("applewebkit/", "gecko", "trident/", "presto/", "msie ", "khtml")
_ULTIMUL_REFUZ = [-3600.0]
REFUZ_JURNAL_S = 60


def esteComanda(request):
	"""True for a request to a route in COMMANDS (/web/<name>, /api/<name>, and what follows the name), whatever the
	method. Path parts are read decoded (%xx), as in Twisted when it chooses the route (postpath): /web/%7Aap is still zap."""
	from urllib.parse import unquote_to_bytes
	cale = getattr(request, "path", b"") or b""
	if not isinstance(cale, bytes):
		cale = str(cale).encode("latin-1", "replace")
	parti = [unquote_to_bytes(p) for p in cale.split(b"?", 1)[0].split(b"/")[1:]]
	return len(parti) > 1 and parti[0] in (b"web", b"api") and parti[1] in COMENZI


def _comandaDinBrowserStrain(request, L):
	"""True when the request looks like a browser and does not come from a receiver page (point 6b from the file
	header). False for receiver Origin / Referer, Sec-Fetch-Site same-origin, address written by a human in the browser
	bar on https (Sec-Fetch-Site none with Sec-Fetch-Mode navigate) and for requests without browser signs (no
	Sec-Fetch-* and no browser engine in User-Agent: apps and scripts)."""
	origin = L.antet(request, b"origin")
	referer = L.antet(request, b"referer")
	if origin or referer:
		from .asociere import acelasiOrigin
		try:
			schema = "https" if request.isSecure() else "http"
		except Exception:
			schema = "http"
		return not acelasiOrigin(L.antet(request, b"host"), origin, referer, schema)
	sfs = (L.antet(request, b"sec-fetch-site") or "").strip().lower()
	if sfs == "same-origin":
		return False
	if sfs == "none" and (L.antet(request, b"sec-fetch-mode") or "").strip().lower() == "navigate":
		return False
	for antet in (b"sec-fetch-site", b"sec-fetch-mode", b"sec-fetch-dest", b"sec-fetch-user"):
		if L.antet(request, antet):
			return True
	ua = (L.antet(request, b"user-agent") or "").lower()
	return any(motor in ua for motor in _MOTOARE_BROWSER)


def _jurnalComandaRefuzata(request, adresa, user_agent, acum):
	"""At most one line per REFUZ_JURNAL_S seconds: a page sending commands in a loop does not fill the log."""
	if acum - _ULTIMUL_REFUZ[0] < REFUZ_JURNAL_S:
		return
	_ULTIMUL_REFUZ[0] = acum
	cale = getattr(request, "path", b"") or b""
	if isinstance(cale, bytes):
		cale = cale.decode("latin-1", "replace")
	_jurnal("comanda dintr-un browser, fara pagina receptorului, refuzata: %s de la %s (%s)" % (cale[:80], adresa,
		numeAplicatie(user_agent)))


def _ramasBlocat(adresa, acum):
	x = _GRESELI.get(adresa)
	if not x or x["pana"] <= acum:
		return 0
	return int(x["pana"] - acum) + 1


def _greseala(adresa, acum):
	"""Notes a wrong password; True when the address has just reached GRESELI_MAX (blocked for BLOCARE_S seconds)."""
	x = _GRESELI.get(adresa)
	if x is None:
		if len(_GRESELI) >= MAX_ADRESE:
			_GRESELI.pop(next(iter(_GRESELI)))
		x = _GRESELI[adresa] = {"timpi": [], "pana": 0.0}
	x["timpi"] = [t for t in x["timpi"] if acum - t < FEREASTRA_GRESELI_S] + [acum]
	if len(x["timpi"]) >= GRESELI_MAX:
		x["timpi"] = []
		x["pana"] = acum + BLOCARE_S
		return True
	return False


def _noteazaAplicatia(adresa, user_agent, M):
	"""First good request of a new application: in the list on disk and a message on the TV. The receiver itself does not."""
	if esteReceptorul(adresa):
		return
	nume = numeAplicatie(user_agent)
	cheie = u"%s|%s" % (adresa, nume)
	if cheie in _VAZUTE_ACUM:
		return
	_VAZUTE_ACUM.add(cheie)
	d = _date()
	lista = [v for v in (d.get("vazute") or []) if isinstance(v, dict)]
	if any(v.get("adresa") == adresa and v.get("nume") == nume for v in lista):
		return
	lista = (lista + [{"adresa": adresa, "nume": nume, "prima": int(time.time())}])[-MAX_VAZUTE:]
	nou = dict(d)
	nou["vazute"] = lista
	_salveaza(nou)
	_jurnal("aplicatie noua: %s (%s)" % (nume, adresa))
	try:
		M.popup(_t("Aplicație conectată la receptor: %s (%s).") % (_t(nume), adresa), 8, "hds_aplicatie_noua")
	except Exception as eroare:
		_jurnal("mesajul aplicatiei noi: %s" % eroare)


def _poarta(request, L, M):
	"""None if the request passes; otherwise (HTTP code, text,
	headers). RULE 0, WEB8: routes respond to anyone, from home and outside, from apps and
	browser, with any Host header; no refusal of requests from pages, no error counting and no blocking. Only the password set
	by the human for the web interface remains (L.codAcasa, not set by default): then HTTP Basic is requested with his password
	or with the application password (or ?token=)."""
	if not L.activ():
		return (404, "Not found", None)
	adresa = L.adresaClient(request) or ""
	if _fluxTranscodare(request, L, adresa):
		return None
	user_agent = L.antet(request, b"user-agent") or ""
	if not L.codAcasa() or (b"token" in request.args and L.jetonValid(request)):
		_noteazaAplicatia(adresa, user_agent, M)
		return None
	provocare = None if "mozilla/" in user_agent.lower() else {b"www-authenticate": PROVOCARE}
	primita = _parolaDinAntet(L.antet(request, b"authorization"))
	if primita is None:
		return (401, _t("Scrie în aplicație utilizatorul root și parola pusă pe receptor."), provocare)
	if _parolaBuna(primita, L.jeton()) or _parolaLocalaBuna(primita):
		_noteazaAplicatia(adresa, user_agent, M)
		return None
	return (401, _t("Parola e greșită."), provocare)

def esteCaleAplicatii(cale):
	"""The path (without ?...) is of a route here."""
	if not isinstance(cale, bytes):
		cale = str(cale or "").encode("latin-1", "replace")
	cale = cale.split(b"?", 1)[0]
	if cale in (b"/web", b"/file", b"/grab") or cale.startswith(b"/web/") or cale.startswith(b"/picon/"):
		return True
	if cale.startswith(b"/api/"):
		return cale[5:].split(b"/", 1)[0] in NUME_API
	return False


def gazdaPermisa(request):
	"""For _gazdaPermisaCerere: a request to a route here, with the setting enabled, passes with the receiver name and
	router endings in Host (L.gazdaProprie: viper4kv20.lan, viper4kv20.home, like the IP), from home with any name when it
	does not come from a web page (_faraPagina: apps with a name the receiver does not know) and, with a well-written Basic
	header, with any Host header; the password is checked by the route (_poarta), with error counting and blocking. If the
	password were checked here, the 403 / 200 difference would let anyone try passwords without being counted."""
	L = _LEG["L"]
	if L is None:
		return False
	try:
		if not L.activ() or not esteCaleAplicatii(getattr(request, "path", b"")):
			return False
		if L.gazdaProprie(request):
			return True
		if esteReteaLocala(L.adresaClient(request) or "") and _faraPagina(request, L):
			return True
		if _fluxTranscodare(request, L, L.adresaClient(request) or ""):
			return True
		return _parolaDinAntet(L.antet(request, b"authorization")) is not None
	except Exception as eroare:
		_jurnal("antetul Host: %s" % eroare)
		return False


def esteCerereAplicatie(request, L):
	"""For /api/statusinfo, /api/zap, /api/remotecontrol: compatible form for requests with Basic and for those without
	?token=, without X-HDS-CSRF header and without interface cookie (Home Assistant from home, no password). Receiver
	pages always send X-HDS-CSRF or ?token=, scripts ?token=: they remain on the routes used so far."""
	if b"token" in request.args or not L.activ():
		return False
	antet = (L.antet(request, b"authorization") or "").strip().lower()
	if antet.startswith("basic "):
		return True
	return not L.antet(request, b"x-hds-csrf") and not L.areCookie(request)


# ---------------------------------------------------------------- the true provider (only on receiver)

def _citesteMic(cale):
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			return f.read(4096).strip()
	except (IOError, OSError):
		return ""


class _Furnizor(object):
	"""Image modules, imported only at the first request. Lists and logos via the channel list provider."""

	def _cw(self):
		from . import canale_web
		return canale_web

	def _cm(self):
		return self._cw()._m()

	# channels
	def surse(self, tip):
		cw = self._cw()
		return list(cw.ruleaza_tot(cw.gen_surse(self._cm(), tip)))

	def radacina(self, tip):
		return self._cw()._radacina(self._cm(), tip)

	def toate(self, tip):
		return "%s ORDER BY name" % self._cm().tipuri_servicii(tip)

	def continut(self, ref):
		return self._cm().continut(ref)

	def nume(self, ref):
		return self._cm().nume(ref)

	# PRF0312B (03.12.2026): current channel and its name directly (same code as the provider in canale_web), without importing
	# canale_web: the first /web/getcurrent request after startup imports it only for them (~0.7 s on the interface thread on
	# ZGEMMA H8.2H Plus, even when the interface responds for the first time). Lists and logos remain via canale_web.
	def ref_acum(self):
		import NavigationInstance
		nav = NavigationInstance.instance
		if nav is None:
			return None
		ref = nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else None

	def nume_serviciu(self, ref):
		try:
			from ServiceReference import ServiceReference
			from enigma import eServiceReference
			return ServiceReference(eServiceReference(ref)).getServiceName()
		except Exception:
			return ""

	def reincarcaListe(self, mod):
		"""Reads files received from the editor and rebuilds lists, without changing the played channel."""
		if mod not in (0, 1, 2, 3, 4):
			raise ValueError("mode")
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		selectoare = []
		if bara is not None:
			if getattr(bara, "servicelist", None) is not None:
				selectoare.append(bara.servicelist)
			# Classic radio can have a separate list, opened over the TV bar.
			dialog = getattr(getattr(bara, "session", None), "current_dialog", None)
			if dialog is not None and dialog not in selectoare:
				from Screens.ChannelSelection import ChannelSelectionRadio
				if isinstance(dialog, ChannelSelectionRadio):
					selectoare.append(dialog)
		if any(getattr(s, "movemode", False) or getattr(s, "bouquet_mark_edit", 0) for s in selectoare):
			raise RuntimeError("channel list is being edited")
		if mod in (0, 1, 2):
			from enigma import eDVBDB
			db = eDVBDB.getInstance()
			if mod in (0, 1):
				db.reloadServicelist()
			if mod in (0, 2):
				db.reloadBouquets()
		elif mod == 3:
			from Components.NimManager import nimmanager
			# The native reader adds to lists. We clear them so two requests don't duplicate networks.
			liste = ("satList", "cablesList", "terrestrialsList")
			dictionare = ("satellites", "transponders", "transponderscable", "transpondersterrestrial")
			vechi = dict((n, list(getattr(nimmanager, n))) for n in liste)
			date = dict((n, getattr(nimmanager, n)) for n in dictionare)
			try:
				for n in liste:
					getattr(nimmanager, n)[:] = []
				nimmanager.readTransponders()
			except Exception:
				for n, valori in vechi.items():
					getattr(nimmanager, n)[:] = valori
				for n, valori in date.items():
					setattr(nimmanager, n, valori)
				raise
			# New satellites from the file brought from PC also get their entry in the tuner advanced settings; otherwise GREEN in Tuner
			# settings would crash with KeyError (NimManager.hdsCompleteazaSatelitiAvansati, support 866218).
			completeaza = getattr(nimmanager, "hdsCompleteazaSatelitiAvansati", None)
			if completeaza is not None:
				completeaza()
		else:
			from Components.ParentalControl import parentalControl
			parentalControl.open()
		self._cw().uita_listele()
		for selector in selectoare:
			radacina = selector.getRoot()
			selectat = selector.getCurrentSelection()
			selector.bouquetNumOffsetCache = {}
			if radacina is not None and radacina.valid():
				selector.setRoot(radacina)
				if selectat is not None and selectat.valid():
					selector.setCurrentSelection(selectat)
		if mod in (0, 2):
			# Editors can install a new list without opening the channel screen.
			try:
				from Components import HdsReparaBuchete
				HdsReparaBuchete.dupa_reincarcare()
			except Exception as eroare:
				_jurnal("servicelistreload: %s" % type(eroare).__name__)

	def subservicii(self, flux=False):
		"""Subchannels of the played service. The native list does not include the parent channel here."""
		import NavigationInstance
		nav = NavigationInstance.instance
		serviciu = nav.getCurrentService() if nav is not None else None
		sub = serviciu.subServices() if serviciu is not None else None
		if sub is None:
			return []
		rez = []
		for i in range(max(0, min(MAX_SERVICII, sub.getNumberOfSubservices()))):
			ref = sub.getSubservice(i)
			if ref is not None and ref.valid():
				rez.append((ref.toString(), ref.getName() or self.nume_serviciu(ref.toString())))
		return rez

	def sateliti(self, tip):
		"""Native satellite directories; the query is made here, not received from the network."""
		radacina = "%s FROM SATELLITES ORDER BY satellitePosition" % self._cm().tipuri_servicii(tip)
		return [(r, n) for r, n in self.continut(radacina) if "FROM PROVIDER" not in r][:MAX_SERVICII]

	def eveniment_id(self, ref, eventid):
		from enigma import eEPGCache, eServiceReference
		ev = eEPGCache.getInstance().lookupEventId(eServiceReference(ref), eventid)
		if ev is None:
			return None
		return _eveniment((ev.getEventId(), ev.getBeginTime(), ev.getDuration(), ev.getEventName(),
			ev.getShortDescription(), ev.getExtendedDescription()))

	def cauta_epg(self, text, descriere=False):
		from enigma import eEPGCache
		fel = eEPGCache.PARTIAL_TITLE_SEARCH
		if descriere:
			fel = getattr(eEPGCache, "FULL_DESCRIPTION_SEARCH", None)
			if fel is None:
				fel = getattr(eEPGCache, "PARTIAL_DESCRIPTION_SEARCH", None)
			if fel is None:
				return []
		return eEPGCache.getInstance().search(("IBDTSERN", 128, fel, text, eEPGCache.NO_CASE_CHECK)) or []

	def epg(self, cerere):
		from enigma import eEPGCache
		return eEPGCache.getInstance().lookupEvent(cerere) or []

	# state
	def standby(self):
		import Screens.Standby
		return Screens.Standby.inStandby is not None

	def intraStandby(self):
		import Screens.Standby
		from Tools import Notifications
		# 0.7.4: single request in queue (previously each press added another, then started one after another).
		if Screens.Standby.inStandby is None and not self.standbyInAsteptare():
			Notifications.AddNotification(Screens.Standby.Standby)

	def anuleazaStandby(self):
		"""0.7.4: standby requests still in queue (a window open on the TV) are removed: wake-up and the second
		switch cancel them (Screens/Standby.stergeStandbyDinCoada)."""
		import Screens.Standby
		return Screens.Standby.stergeStandbyDinCoada()

	def standbyInAsteptare(self):
		"""A requested standby stays in the notification queue: InfoBar opens it only when the window above (a
		menu, channel list, a message) closes."""
		import Screens.Standby
		from Tools import Notifications
		return any(n[1] is Screens.Standby.Standby for n in Notifications.notifications)

	def iesiStandby(self):
		import Screens.Standby
		if Screens.Standby.inStandby is not None:
			Screens.Standby.inStandby.Power()

	def repornesteInterfata(self):
		"""powerstate 3 (0.7.6, TODO 13.11 11:02): interface restart, like Menu > Standby and restart > Restart
		interface and like page /power (Components/HdsAlimentare.open: TryQuitMainloop 3 over DUPA_REPORNIRE_MS,
		so the response leaves before). Returns (done, ask): ask = True when the TV asks for Yes first (a recording
		in progress or near, a background task); done = False when a shutdown or restart question is already
		waiting on the TV or there is no session."""
		import Screens.Standby
		from Components import HdsAlimentare
		from . import meniu_comun_web
		if getattr(Screens.Standby, "inTryQuitMainloop", False):
			return False, True
		sesiune = meniu_comun_web.sesiune()
		intreaba = HdsAlimentare.vaIntreba(sesiune)
		if not HdsAlimentare.deschide(sesiune, "interfata", dupa_ms=DUPA_REPORNIRE_MS):
			return False, False
		return True, bool(intreaba)

	def opresteSauReporneste(self, ce):
		"""powerstate 1 and 2 with the option 'Allow power off and receiver restart from apps' set to Yes (TDN0112S): like
		interface restart, on the menu path (Components/HdsAlimentare.open: TryQuitMainloop 1 = 'shutdown', 2 = 'receiver',
		with the question on the TV for a recording in progress). Returns (done, ask), like repornesteInterfata."""
		import Screens.Standby
		from Components import HdsAlimentare
		from . import meniu_comun_web
		if ce not in ("oprire", "receptor"):
			return False, False
		if getattr(Screens.Standby, "inTryQuitMainloop", False):
			return False, True
		sesiune = meniu_comun_web.sesiune()
		intreaba = HdsAlimentare.vaIntreba(sesiune)
		if not HdsAlimentare.deschide(sesiune, ce, dupa_ms=DUPA_REPORNIRE_MS):
			return False, False
		return True, bool(intreaba)

	def _vc(self):
		try:
			from Components.VolumeControl import VolumeControl
			return VolumeControl.instance
		except Exception:
			return None

	def volum(self):
		from enigma import eDVBVolumecontrol
		v = eDVBVolumecontrol.getInstance()
		return max(0, min(100, int(v.getVolume()))), bool(v.isMuted())

	def volumSus(self):
		vc = self._vc()
		if vc is not None:
			vc.volUp()
		else:
			from enigma import eDVBVolumecontrol
			eDVBVolumecontrol.getInstance().volumeUp()

	def volumJos(self):
		vc = self._vc()
		if vc is not None:
			vc.volDown()
		else:
			from enigma import eDVBVolumecontrol
			eDVBVolumecontrol.getInstance().volumeDown()

	def volumMut(self):
		vc = self._vc()
		if vc is not None:
			vc.volMute()
		else:
			from enigma import eDVBVolumecontrol
			eDVBVolumecontrol.getInstance().volumeToggleMute()

	def volumSeteaza(self, n):
		from enigma import eDVBVolumecontrol
		v = eDVBVolumecontrol.getInstance()
		v.setVolume(n, n)
		vc = self._vc()
		if vc is None:
			return
		if v.isMuted() and n > 0:
			vc.volMute()                       # Sound returns, like the volume key.
		vc.volumeDialog.setValue(0 if v.isMuted() else v.getVolume())
		vc.volSave()

	def inregistreaza(self):
		import NavigationInstance
		nav = NavigationInstance.instance
		return bool(nav is not None and nav.RecordTimer.isRecording())

	def semnal(self):
		"""The same tuner photo as on the bar, including the relay carrier."""
		import NavigationInstance
		from Components.Converter import HdsCommon as C
		from Components.HdsRadioDate import ref_curenta
		from . import radio_web
		rez = {"snr": None, "agc": None, "db": None, "ber": 0, "tip": "", "numar": 0}
		nav = NavigationInstance.instance
		if nav is None:
			return rez
		try:
			serv = nav.getCurrentService()
			_ref, sref = ref_curenta(radio_web._CuNav(nav))
			st = C.frontend_status(serv, sref, ("quality", "power", "ber", "number")) or {}
			rez["snr"], rez["agc"] = C.percent16(st.get("quality")), C.percent16(st.get("power"))
			rez["ber"] = max(0, C.ival(st, "ber"))
			rez["numar"] = max(0, C.ival(st, "number"))
			fe = C.fe_pentru(serv, sref)
			const_db = C._fe_const("signalQualitydB")
			db = fe.getFrontendInfo(const_db) if fe is not None and const_db is not None else None
			if isinstance(db, int) and 0 <= db < 0x12345678:
				rez["db"] = db / 100.0
			fd = (fe.getFrontendData() if fe is not None else None) or {}
			rez["tip"] = str(fd.get("tuner_type") or "")
		except Exception as eroare:
			_jurnal("semnalul: %s" % eroare)
		return rez

	def serviciu_info(self):
		import NavigationInstance
		from enigma import iServiceInformation as I
		nav = NavigationInstance.instance
		serv = nav.getCurrentService() if nav is not None else None
		info = serv.info() if serv is not None else None
		if info is None:
			return {}

		def numar(cheie):
			try:
				v = info.getInfo(getattr(I, cheie))
				return v if isinstance(v, int) and v >= 0 else 0
			except Exception:
				return 0

		rez = {"name": info.getName() or "", "provider": "", "width": numar("sVideoWidth"),
			"height": numar("sVideoHeight"), "aspect": numar("sAspect"), "vpid": numar("sVideoPID"),
			"apid": numar("sAudioPID"), "pcrpid": numar("sPCRPID"), "pmtpid": numar("sPMTPID"), "txtpid": numar("sTXTPID"),
			"tsid": numar("sTSID"), "onid": numar("sONID"), "sid": numar("sSID"), "namespace": numar("sNamespace")}
		if not rez["width"] or not rez["height"]:
			# Share the channel bar's decoder fallback for players without video metadata.
			try:
				from types import SimpleNamespace
				from Components.Converter.HdsCommon import Reader
				source = SimpleNamespace(service=serv, serviceref=nav.getCurrentlyPlayingServiceReference())
				reader = Reader(source, None)
				for key, field in (("width", "sVideoWidth"), ("height", "sVideoHeight")):
					if not rez[key]:
						rez[key] = reader.decoder_video(field)
			except (ImportError, AttributeError):
				pass  # Older skin packages may ship an earlier Reader.
		try:
			rez["provider"] = info.getInfoString(I.sProvider) or ""
		except Exception:
			pass
		return rez

	# receiver
	def despre(self):
		from Components.About import about
		from Tools.HardwareInfo import getModelName
		rez = {}
		for cheie, f in (("brand", about.getBrand), ("model", about.getModel), ("imagine", about.getImageVersionString),
				("enigma", about.getEnigmaVersionString), ("nucleu", about.getKernelVersionString),
				("cip", about.getChipset), ("pornit", about.getUptimeString)):
			try:
				rez[cheie] = f() or ""
			except Exception:
				rez[cheie] = ""
		model = getModelName()
		rez["boxtype"] = "" if model == "unknown" else model
		# 0.7.5 (TODO 06.11 17:35, point 5): OE-Alliance base version and front display, real values instead of empty
		# fields. "oe" is the key also read by plugins (SystemInfo: 6.0 or oe= from /usr/lib/enigma.info); display
		# version from /proc/stb/fp/version, only when the board has it (read directly: getFPVersion writes "failed"
		# in the log at every request on boards without it).
		try:
			from Components.SystemInfo import SystemInfo
			rez["oe"] = str(SystemInfo.get("oe") or "")
		except Exception:
			rez["oe"] = ""
		rez["afisaj"] = _citesteMic("/proc/stb/fp/version")
		return rez

	def retea(self):
		"""Network cards, the wired one first (Home Assistant takes the MAC of the first as the receiver sign)."""
		try:
			nume = os.listdir("/sys/class/net")
		except OSError:
			nume = []
		nume = [n for n in nume if n != "lo" and re.match(r"^(eth|wlan|ra|wl)\w{0,12}$", n)]
		nume.sort(key=lambda n: (0 if n.startswith("eth") else 1, n))
		dhcp = _citesteMic("/etc/network/interfaces")
		rez = []
		for n in nume:
			ip, masca = _adresaPlaca(n)
			rez.append({"name": n, "mac": _citesteMic("/sys/class/net/%s/address" % n).upper(), "ip": ip, "mask": masca,
				"gw": _poartaRetea(n), "dhcp": bool(re.search(r"^\s*iface\s+%s\s+inet\s+dhcp" % re.escape(n), dhcp, re.M))})
		return rez

	def tunere(self):
		from Components.HdsTunerePC import nimSocketsSauPC
		text = nimSocketsSauPC(_citesteMic("/proc/bus/nim_sockets"))
		rez = []
		for r in text.splitlines():
			r = r.strip()
			if r.startswith("NIM Socket"):
				rez.append({"name": "Tuner %s" % chr(ord("A") + len(rez) % 26), "type": ""})
			elif rez and r.startswith("Type:"):
				rez[-1]["type"] = r[5:].strip()
		return rez

	def discuri(self):
		rez = []
		try:
			from Components.Harddisk import harddiskmanager
			for _desc, hd in harddiskmanager.HDDList():
				try:
					liber = int(hd.free())
				except Exception:
					liber = -1
				rez.append({"model": hd.model(), "capacity": hd.capacity(), "free": _marime(liber)})
		except Exception as eroare:
			_jurnal("discurile: %s" % eroare)
		return rez

	def setari(self):
		from Components.config import config
		rez = []
		vazute = set()
		try:
			with open(CALE_SETARI, encoding="utf-8", errors="replace") as f:
				for rand in f:
					cheie, egal, valoare = rand.rstrip("\r\n").partition("=")
					if egal and cheie.startswith("config.") and cheie not in vazute:
						vazute.add(cheie)
						rez.append((cheie, valoare))
		except (IOError, OSError) as eroare:
			_jurnal("setarile: %s" % eroare)
		for nume in SETARI_PERMISE:
			if nume in vazute:
				continue
			try:
				obiect = config
				for parte in nume.split(".")[1:]:
					obiect = getattr(obiect, parte)
				rez.append((nume, str(obiect.value)))
			except Exception:
				continue
		return rez

	def locuri(self):
		from . import temporizatoare_web
		return temporizatoare_web._locuri()

	def loc_implicit(self):
		try:
			from Components.UsageConfig import preferredTimerPath, defaultMoviePath
			return preferredTimerPath() or defaultMoviePath() or ""
		except Exception:
			return ""

	def ip(self):
		import socket
		try:
			s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
			try:
				s.connect(("10.254.254.254", 9))
				ip = s.getsockname()[0]
			finally:
				s.close()
		except Exception:
			return ""
		return "" if not ip or ip.startswith("0.") else ip

	# recordings
	def inregistreazaAcum(self, fara_limita):
		"""-> (ok, text). Like the RECORD key (InfoBarInstantRecord.instantRecord): previously channels that cannot be
		recorded and the disk; recording is started by startInstantRecording (decoding, overlays, messages on the TV)."""
		from Screens.InfoBar import InfoBar
		from Components import HdsInregistrariProgramate as HIP, HdsStocare
		from Components.UsageConfig import preferredInstantRecordPath, defaultMoviePath
		from Tools.Directories import fileExists
		bara = InfoBar.instance
		ref = bara.session.nav.getCurrentlyPlayingServiceReference() if bara is not None else None
		from Components.HdsCapLista import REF_DVB, caleInregistrareT2
		if ref is None or not ref.valid() or (ref.getPath() and
				(ref.type != REF_DVB or not caleInregistrareT2(ref.getPath()))):
			return False, _t("Nu rulează niciun canal.")
		if HIP.felNeinregistrabil(ref):
			return False, HIP.mesajNeinregistrabil(ref, _t)
		dosar = preferredInstantRecordPath()
		if not dosar or not fileExists(dosar, "w"):
			dosar = defaultMoviePath()
		bun, motiv = HdsStocare.verificaDisc(dosar)
		if not bun:
			return False, HdsStocare.mesajInregistrare(motiv, dosar)
		inainte = len(bara.recording)
		bara.startInstantRecording(limitEvent=not fara_limita)
		if len(bara.recording) <= inainte:
			return False, _t("Receptorul nu a putut porni înregistrarea.")
		# Without a guide, startInstantRecording calls it "instant record": then the channel name.
		nume = bara.recording[-1].name
		if nume == "instant record":
			nume = self.nume_serviciu(ref.toString()) or nume
		return True, _t("Înregistrarea a pornit: %s.") % curat(nume)

	def filmFolosit(self, cale):
		"""The file is currently recording or playing (same location written with /hdd or with /media/hdd)."""
		import NavigationInstance
		nav = NavigationInstance.instance
		forme = _formeLoc(cale)
		for t in nav.RecordTimer.timer_list:
			if t.isRunning() and "%s.ts" % getattr(t, "Filename", "") in forme:
				return True
		acum = nav.getCurrentlyPlayingServiceReference()
		return acum is not None and acum.getPath() in forme

	def stergeFilm(self, ref):
		"""-> name of the deleted movie, or None if it cannot be deleted. Like Screens/MovieSelection.stergeFilmul, without a question:
		the application already asked the user."""
		from enigma import eServiceCenter, eServiceReference
		sc = eServiceCenter.getInstance()
		film = eServiceReference(ref)
		info = sc.info(film)
		nume = info.getName(film) if info is not None else ""
		operatii = sc.offlineOperations(film)
		if operatii is None or operatii.deleteFromDisk(1) or operatii.deleteFromDisk(0):
			return None
		return nume or os.path.basename(film.getPath())

	# timers
	def rt(self):
		import NavigationInstance
		return NavigationInstance.instance.RecordTimer

	def H(self):
		from Components import HdsInregistrariProgramate
		return HdsInregistrariProgramate

	def T(self):
		from Components import HdsTemporizare
		return HdsTemporizare

	def fabrica(self):
		from RecordTimer import RecordTimerEntry
		return RecordTimerEntry

	def serviciu(self):
		from ServiceReference import ServiceReference
		return ServiceReference

	def verificare(self):
		from Components.TimerSanityCheck import TimerSanityCheck
		return TimerSanityCheck

	# TV, picons
	def popup(self, text, secunde, id_, tip=1):
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		fel = {2: MessageBox.TYPE_WARNING, 3: MessageBox.TYPE_ERROR}.get(tip, MessageBox.TYPE_INFO)
		Notifications.AddPopup(text, fel, secunde, id_)

	def cai_sigle(self):
		return self._cm().cai_sigle()

	def in_fir(self, functie, dupa, termen_s, fel="citire"):
		"""On thread `fel` of the channel list provider: "read" for logos, FIR_INREGISTRARI for the movie
		list (a sleeping or failed USB disk does not stop logos)."""
		self._cm().in_fir(functie, dupa, fel=fel, termen_s=termen_s)

	def lista_filme(self):
		"""Reading the panel's movie list (filme_web.citesteLista), with the order from the TV. Called on the enigma2
		thread (settings, module with time texts); the returned function runs on the file thread."""
		from . import filme_web
		F = filme_web._f()
		filme_web.dosarFilme()        # Same configuration as the movie list, without screen.
		alfabetic = filme_web._alfabetic()
		return lambda dosar: filme_web.citesteLista(dosar, alfabetic, F)

	def acum(self):
		return time.time()

	# playback (/file): thread of each stream, handover to the enigma2 thread, opening term.
	def predaPeFir(self, functie):
		"""Hand over the function to the enigma2
		thread. e2reactor.callFromThread puts the call in the queue and wakes the loop.
		"""
		from twisted.internet import reactor
		reactor.callFromThread(functie)

	def ceas(self, secunde, functie):
		"""`functie` over `secunde`, on thread enigma2; returns an object with cancel()."""
		from twisted.internet import reactor
		return reactor.callLater(secunde, functie)

	def pornesteFir(self, functie, nume):
		import threading
		threading.Thread(target=functie, name=nume, daemon=True).start()


def _adresaPlaca(nume):
	"""(ip, mask) of a network card, via ioctl; ("", "") without address."""
	try:
		import fcntl
		import socket
		import struct
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			cerere = struct.pack("256s", nume[:15].encode("ascii"))
			ip = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, cerere)[20:24])        # SIOCGIFADDR
			masca = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891b, cerere)[20:24])     # SIOCGIFNETMASK
		finally:
			s.close()
		return ip, masca
	except Exception:
		return "", ""


def _poartaRetea(nume):
	"""Default gateway of the card, from /proc/net/route."""
	try:
		import socket
		import struct
		for rand in _citesteMic("/proc/net/route").splitlines()[1:]:
			c = rand.split()
			if len(c) > 2 and c[0] == nume and c[1] == "00000000":
				return socket.inet_ntoa(struct.pack("<L", int(c[2], 16)))
	except Exception:
		pass
	return ""


def _marime(mb):
	if mb is None or mb < 0:
		return ""
	if mb >= 1000:
		return "%.1f GB" % (mb / 1000.0)
	return "%d MB" % mb


_FURNIZOR = []


def _m(M=None):
	if M is not None:
		return M
	if not _FURNIZOR:
		_FURNIZOR.append(_Furnizor())
	return _FURNIZOR[0]


# ---------------------------------------------------------------- the request

class _Cerere(object):
	"""A served request: arguments (from address and body, Twisted puts them together), provider and links."""

	def __init__(self, request, L, M, fel):
		self.r = request
		self.L = L
		self.M = M
		self.fel = fel            # "web" (XML) or "api" (JSON)

	def arg(self, nume, implicit="", maxim=MAX_ARG):
		v = self.r.args.get(nume.encode("ascii"))
		if not v:
			return implicit
		x = v[0]
		if isinstance(x, bytes):
			x = x.decode("utf-8", "replace")
		return x[:maxim]

	def intreg(self, nume, implicit=None):
		try:
			return int(self.arg(nume, "").strip())
		except ValueError:
			return implicit


# ---------------------------------------------------------------- the receiver: deviceinfo, about, time, signal, settings

def _info(M):
	d = M.despre()
	brand = curat(d.get("brand"), 60)
	model = curat(d.get("model"), 60)
	if brand and model and not model.lower().startswith(brand.lower()):
		nume = "%s %s" % (brand, model)
	else:
		nume = model or brand or NUME_IMAGINE
	return {"nume": nume, "brand": brand or NUME_IMAGINE, "model": model or nume, "boxtype": curat(d.get("boxtype"), 40),
		"imagine": curat(d.get("imagine"), 60) or NUME_IMAGINE, "enigma": curat(d.get("enigma"), 60) or NUME_IMAGINE,
		"nucleu": curat(d.get("nucleu"), 60), "cip": curat(d.get("cip"), 60), "pornit": curat(d.get("pornit"), 40),
		"oe": curat(d.get("oe"), 40), "afisaj": _versiuneAfisaj(d.get("afisaj")),
		"retea": M.retea(), "tunere": M.tunere(), "discuri": M.discuri()}


def _versiuneAfisaj(text):
	"""Front display version from (/proc/stb/fp/version): number as text, "" when the board doesn't have it or it's not a number."""
	text = curat(text, 20)
	return str(int(text)) if text.isascii() and text.isdigit() else ""


def _prefix(masca):
	try:
		return sum(bin(int(x)).count("1") for x in masca.split("."))
	except ValueError:
		return 0


def h_deviceinfo(c):
	i = _info(c.M)
	if c.fel == "api":
		return _json(c.r, _infoJson(i))
	return _xml(c.r, "e2deviceinfo", [
		("e2enigmaversion", i["enigma"]),
		("e2imageversion", i["imagine"]),
		("e2webifversion", VERSIUNE_WEBIF),
		("e2fpversion", i["afisaj"]),
		("e2devicename", i["nume"]),
		("e2distroversion", NUME_IMAGINE),
		("e2frontends", [("e2frontend", [("e2name", t["name"]), ("e2model", t["type"] or "DVB")]) for t in i["tunere"]]),
		("e2network", [("e2interface", [("e2name", n["name"]), ("e2mac", n["mac"]), ("e2dhcp", n["dhcp"]),
			("e2ip", n["ip"]), ("e2gateway", n["gw"]), ("e2netmask", n["mask"])]) for n in i["retea"]]),
		("e2hdds", [("e2hdd", [("e2model", h["model"]), ("e2capacity", h["capacity"]), ("e2free", h["free"])])
			for h in i["discuri"]]),
	])


def _infoJson(i):
	return {"brand": i["brand"], "model": i["model"], "boxtype": i["boxtype"] or i["model"],
		"machinebuild": i["boxtype"] or i["model"], "chipset": i["cip"], "friendlychipsetdescription": i["cip"],
		"webifver": VERSIUNE_WEBIF, "imagedistro": NUME_IMAGINE, "imagever": i["imagine"], "enigmaver": i["enigma"],
		"kernelver": i["nucleu"], "oever": i["oe"], "driverdate": "", "fp_version": int(i["afisaj"] or 0), "uptime": i["pornit"],
		"mem1": "", "mem2": "", "transcoding": False,
		"ifaces": [{"name": n["name"], "friendlynic": n["name"], "mac": n["mac"], "ip": n["ip"], "mask": n["mask"],
			"gw": n["gw"], "dhcp": n["dhcp"], "v4prefix": _prefix(n["mask"]), "ipv6": ""} for n in i["retea"]],
		"tuners": [{"name": t["name"], "type": t["type"]} for t in i["tunere"]],
		"hdd": [{"model": h["model"], "capacity": h["capacity"], "labelled_capacity": h["capacity"], "free": h["free"]}
			for h in i["discuri"]]}


def _serviciuJson(M):
	s = M.serviciu_info() or {}
	rez = {"result": bool(s), "ref": M.ref_acum() or "", "name": curat(s.get("name")), "provider": curat(s.get("provider")),
		"width": s.get("width", 0), "height": s.get("height", 0), "aspect": s.get("aspect", 0),
		"iswidescreen": s.get("aspect", 0) in (3, 4, 7, 8, 0xB, 0xC, 0xF, 0x10)}
	for k in ("vpid", "apid", "pcrpid", "pmtpid", "txtpid", "tsid", "onid", "sid", "namespace"):
		rez[k] = s.get(k, 0)
	return rez


def h_about(c):
	i = _info(c.M)
	if c.fel == "api":
		return _json(c.r, {"result": True, "info": _infoJson(i), "service": _serviciuJson(c.M)})
	s = c.M.serviciu_info() or {}
	prima = i["retea"][0] if i["retea"] else {"mac": "", "dhcp": False, "ip": "", "mask": "", "gw": ""}
	disc = i["discuri"][0] if i["discuri"] else {"model": "", "capacity": "", "free": ""}
	return _xml(c.r, "e2abouts", [("e2about", [
		# Real values (TODO 06.11 17:35, point 5); what is unknown remains empty, never the text None (test on Supreme, 06.11).
		("e2oeversion", i["oe"]),
		("e2enigmaversion", i["enigma"]),
		("e2distroversion", NUME_IMAGINE),
		("e2imageversion", i["imagine"]),
		("e2webifversion", VERSIUNE_WEBIF),
		("e2fpversion", i["afisaj"]),
		("e2model", i["nume"]),
		("e2lanmac", prima["mac"]),
		("e2landhcp", prima["dhcp"]),
		("e2lanip", prima["ip"]),
		("e2lanmask", prima["mask"]),
		("e2langw", prima["gw"]),
		("e2hddinfo", [("model", disc["model"]), ("capacity", disc["capacity"]), ("free", disc["free"])]),
		("e2tunerinfo", [("e2nim", [("name", t["name"]), ("type", t["type"])]) for t in i["tunere"]]),
		("e2servicename", curat(s.get("name")) or None),
		("e2serviceprovider", curat(s.get("provider")) or None),
		("e2videowidth", s.get("width", 0)),
		("e2videoheight", s.get("height", 0)),
		("e2servicevideosize", "%dx%d" % (s.get("width", 0), s.get("height", 0))),
		("e2apid", s.get("apid", 0)),
		("e2vpid", s.get("vpid", 0)),
		("e2pcrpid", s.get("pcrpid", 0)),
		("e2pmtpid", s.get("pmtpid", 0)),
		("e2txtpid", s.get("txtpid", 0)),
		("e2tsid", s.get("tsid", 0)),
		("e2onid", s.get("onid", 0)),
		("e2sid", s.get("sid", 0)),
	])])


def h_currenttime(c):
	ora = time.strftime("%H:%M:%S", time.localtime(c.M.acum()))
	if c.fel == "api":
		return _json(c.r, {"result": True, "status": True, "time": ora})
	return _xml(c.r, "e2currenttime", ora)


def h_signal(c):
	s = c.M.semnal()
	snr = int(s.get("snr") or 0)
	agc = int(s.get("agc") or 0)
	db = s.get("db")
	if c.fel == "api":
		return _json(c.r, {"result": True, "snr": snr, "snr_db": round(db, 2) if db is not None else 0, "agc": agc,
			"ber": int(s.get("ber") or 0), "tunernumber": int(s.get("numar") or 0), "tunertype": s.get("tip") or ""})
	return _xml(c.r, "e2frontendstatus", [
		("e2snrdb", "%.2f dB" % (db or 0.0)),
		("e2snr", "%d %%" % snr),
		("e2ber", int(s.get("ber") or 0)),
		("e2acg", "%d %%" % agc),
		("e2agc", "%d %%" % agc),
	])


def h_settings(c):
	setari = c.M.setari() or [("config.recording.margin_before", "0"), ("config.recording.margin_after", "0")]
	if c.fel == "api":
		return _json(c.r, {"result": True, "settings": [[curat(n), curat(v)] for n, v in setari]})
	return _xml(c.r, "e2settings", [("e2setting", [("e2settingname", n), ("e2settingvalue", v)]) for n, v in setari])


def h_external(c):
	# We do not announce extensions with own addresses that this interface does not offer.
	if c.fel == "api":
		return _json(c.r, {"plugins": []})
	return _xml(c.r, "e2webifexternals", [])


# ---------------------------------------------------------------- the status (statusinfo), channel, keys, volume

def _eveniment(t):
	"""lookupEvent tuple "IBDTSE" -> dict; None for empty tuple (channel without data, X flag)."""
	if not t or t[0] is None:
		return None
	try:
		return {"id": int(t[0] or 0), "begin": int(t[1] or 0), "dur": int(t[2] or 0), "title": curat(t[3]),
			"short": curat(t[4], MAX_DESCRIERE, True), "ext": curat(t[5], MAX_DESCRIERE, True)}
	except (TypeError, ValueError, IndexError):
		return None


def evenimentul(M, ref, fel):
	"""Current show (type 0) or next (type 1) of the channel; None without data."""
	r = ref_epg(ref)
	if not r:
		return None
	try:
		for t in M.epg(["IBDTSE", (r, fel, -1)]):
			return _eveniment(t)
	except Exception as eroare:
		_jurnal("EPG: %s" % eroare)
	return None


def fluxuriInRetea():
	"""How many network clients are currently receiving a channel from port 8001 (enigma.eStreamServer, placed by HdsEnigmaCompat
	over Hds/DabT2/server8001.py; receiver relays are not counted). 0 without it. For isStreaming in statusinfo (0.7.8;
	until then always "false")."""
	import sys
	server = getattr(sys.modules.get("enigma"), "eStreamServer", None)
	try:
		return len(server.getInstance().getConnectedClients() or []) if server is not None else 0
	except Exception:
		return 0


def statusinfo(M):
	try:
		vol, mut = M.volum()
	except Exception:
		vol, mut = 0, False
	standby = bool(M.standby())
	try:
		inregistreaza = bool(M.inregistreaza())
	except Exception:
		inregistreaza = False
	ref = M.ref_acum() or ""
	rez = {"result": True, "inStandby": "true" if standby else "false", "isRecording": "true" if inregistreaza else "false",
		"isStreaming": "true" if fluxuriInRetea() else "false", "transcoding": False, "volume": vol, "muted": mut,
		"currservice_serviceref": ref,
		"currservice_station": "", "currservice_name": "", "currservice_description": "",
		"currservice_fulldescription": "", "currservice_begin": "", "currservice_end": "",
		"currservice_begin_timestamp": 0, "currservice_end_timestamp": 0, "currservice_id": 0,
		"currservice_filename": caleFisier(ref), "in_standby": standby, "imagine": NUME_IMAGINE}
	if ref:
		rez["currservice_station"] = curat(M.nume_serviciu(ref))
		ev = evenimentul(M, ref, 0)
		if ev:
			sfarsit = ev["begin"] + ev["dur"]
			rez.update({"currservice_name": ev["title"], "currservice_description": ev["short"],
				"currservice_fulldescription": "\n".join(x for x in (ev["title"], "%s - %s" % (_ora(ev["begin"]),
					_ora(sfarsit)), ev["short"], ev["ext"]) if x),
				"currservice_begin": _ora(ev["begin"]), "currservice_end": _ora(sfarsit),
				"currservice_begin_timestamp": ev["begin"], "currservice_end_timestamp": sfarsit,
				"currservice_id": ev["id"]})
	return rez


def h_statusinfo(c):
	return _json(c.r, statusinfo(c.M))


def h_zap(c):
	# An extra character detects overflow before strip and validation.
	ref = c.arg("sRef", maxim=MAX_REF + 1)
	if len(ref) > MAX_REF:
		return _comanda(c, False, _t("Textul este prea lung (cel mult %d de semne).") % MAX_REF)
	ref = ref.strip()
	if not ref_buna(ref):
		return _comanda(c, False, _t("Canalul nu are o referință bună."))
	# ZAP7 (RULE 0, 22.11.2026): any file from the receiver or stick starts on the TV; what doesn't exist gives the
	# player error ("Channel did not start.").
	if c.M.standby():
		return _comanda(c, False, _t("Receptorul e în standby. Pornește-l, apoi alege canalul."))
	try:
		bun, text, _cod = c.L.zap(ref)
	except Exception:
		# The player exception can include the full address and private parameters.
		_jurnal("zap: eroare la pornirea canalului")
		bun, text = False, ""
	if not bun:
		return _comanda(c, False, _t("Canalul nu a pornit."))
	nume = curat(c.M.nume_serviciu(text)) or text
	return _comanda(c, True, _t("Pornește pe receptor: %s") % nume)


def h_remotecontrol(c):
	cod = c.intreg("command")
	fel = c.arg("type").strip().lower()

	def raspuns(bun, text, stare=None):
		if c.fel == "web":
			campuri = [("e2result", bool(bun)), ("e2resulttext", text)]
			if stare is not None:
				campuri.extend(("e2" + key, value) for key, value in stare.items())
			return _xml(c.r, "e2remotecontrol", campuri)
		return _json(c.r, dict(result=bool(bun), message=text, **(stare or {})))

	if cod is None or not 0 < cod <= 0x2FF or fel == "ascii":
		return raspuns(False, _t("Tasta nu e cunoscută."))
	stare = None
	try:
		# type=long (like OE-Alliance web interface) or long=1 (panel and receiver API help): same long press.
		lung = fel == "long" or c.arg("lung").strip().lower() in ("1", "da")
		faze = c.r.args.get(b"flag")
		owner = c.arg("observer")
		if owner:
			from . import observator_intrare
			if lung:
				raise ValueError("observer: lung")
		if faze is not None:
			if lung or len(faze) != 1 or faze[0] not in (b"0", b"1", b"2"):
				return raspuns(False, _t("Faza tastei: 0=apăsat, 2=repetat, 1=eliberat. Nu o combina cu lung."))
			from . import tasta_tinuta
			if owner:
				stare = observator_intrare.run_web(owner, lambda: tasta_tinuta.event(cod, int(faze[0])))
			else:
				stare = tasta_tinuta.event(cod, int(faze[0]))
		else:
			if owner:
				observator_intrare.run_web(owner, lambda: c.L.trimiteTasta(cod, lung))
			else:
				c.L.trimiteTasta(cod, lung)
	except Exception as eroare:
		_jurnal("tasta %d: %s" % (cod, eroare))
		return raspuns(False, _t("Tasta nu a plecat."))
	return raspuns(True, "%d" % cod, stare)


def h_vol(c):
	M = c.M
	fel = c.arg("set").strip().lower()
	bun, text = True, "OK"
	try:
		if fel in ("", "state"):
			pass
		elif fel == "up":
			M.volumSus()
		elif fel == "down":
			M.volumJos()
		elif fel == "mute":
			M.volumMut()
		elif fel.startswith("set") and fel[3:].isdigit():
			M.volumSeteaza(max(0, min(100, int(fel[3:]))))
		else:
			bun, text = False, _t("Comanda de volum nu e cunoscută.")
		vol, mut = M.volum()
	except Exception as eroare:
		_jurnal("volum: %s" % eroare)
		bun, text, vol, mut = False, _t("Volumul nu se poate schimba acum."), 0, False
	if c.fel == "api":
		return _json(c.r, {"result": bun, "message": text, "current": vol, "ismute": mut})
	return _xml(c.r, "e2volume", [("e2result", bun), ("e2resulttext", text), ("e2current", vol), ("e2ismuted", mut)])


def _standbyAsteapta(M):
	"""True when a requested standby is in the notification queue (a window open on the TV); False also when it cannot be
	determined."""
	f = getattr(M, "standbyInAsteptare", None)
	if f is None:
		return False
	try:
		return bool(f())
	except Exception:
		return False


def _anuleazaStandby(M):
	"""Removes standby requests from the queue; nothing when the provider doesn't know about the queue."""
	f = getattr(M, "anuleazaStandby", None)
	if f is None:
		return 0
	try:
		return f() or 0
	except Exception as eroare:
		_jurnal("standby din coada: %s" % eroare)
		return 0


def _repornesteInterfata(M):
	"""(good, text) for powerstate 3. The provider without repornesteInterfata (the old test one) refuses as before."""
	f = getattr(M, "repornesteInterfata", None)
	if f is None:
		return False, _t("Oprirea completă și repornirea nu se fac din aplicații. Folosește telecomanda.")
	facut, intreaba = f()
	if not facut:
		if intreaba:
			return False, _t("Pe televizor așteaptă deja o întrebare de oprire sau de repornire. Răspunde acolo.")
		return False, _t("Interfața web nu are încă legătura cu ecranul receptorului. Așteaptă pornirea completă a "
			"receptorului sau repornește-l, apoi încearcă din nou.")
	if intreaba:
		return True, _t("Pe televizor se cere o confirmare: o înregistrare e în curs sau începe curând, sau lucrează ceva "
			"în fundal. Se face numai dacă răspunzi Da acolo.")
	return True, _t("Interfața repornește...")


def _powerstatePermis():
	"""'Allow power off and receiver restart from apps' option set to Yes (only true True; anything else = No)."""
	try:
		from Components.config import config
		return config.usage.hds_powerstate_aplicatii.value is True
	except Exception:
		return False


def _opresteSauReporneste(M, stare):
	"""(ok, text) for powerstate 1 (full shutdown) and 2 (receiver restart). Refused by default, as until now; with
	the option set to Yes, via the menu path, like interface restart (provider without method refuses as before)."""
	f = getattr(M, "opresteSauReporneste", None)
	if f is None or not _powerstatePermis():
		return False, _t("Oprirea completă și repornirea nu se fac din aplicații. Folosește telecomanda.")
	facut, intreaba = f("oprire" if stare == 1 else "receptor")
	if not facut:
		if intreaba:
			return False, _t("Pe televizor așteaptă deja o întrebare de oprire sau de repornire. Răspunde acolo.")
		return False, _t("Interfața web nu are încă legătura cu ecranul receptorului. Așteaptă pornirea completă a "
			"receptorului sau repornește-l, apoi încearcă din nou.")
	if intreaba:
		return True, _t("Pe televizor se cere o confirmare: o înregistrare e în curs sau începe curând, sau lucrează ceva "
			"în fundal. Se face numai dacă răspunzi Da acolo.")
	return True, (_t("The receiver is turning off...") if stare == 1 else _t("The receiver is restarting..."))


def h_powerstate(c):
	"""Standby from apps. Entry is made on the spot when InfoBar is on top (notification opens the Standby screen in the
	same call); with a window open on the TV (a menu, channel list, "What's new") it stays in the queue until the window
	closes. That's why the state after entry is read again: in queue = "instandby" false, "standbypending"
	true and the message (XML: e2instandby false). Exit ends at the next loop step (Screen.close), so there
	"instandby" false is stated in advance, as until now. 0.7.4 (SF8008 test
	receiver, 11.11.2026: two requests left in queue, and an OK after 12 minutes put the receiver in standby, even though wake-up had been requested
	in the meantime): wake-up (newstate=4) removes standby requests from the queue; switching (newstate=0) with a
	request in the queue cancels it, no longer adds another."""
	M = c.M
	stare = c.intreg("newstate")
	inainte = bool(M.standby())
	dupa = inainte
	bun, text = True, ""
	intrare = False
	try:
		if stare is None or c.arg("newstate").strip() == "":
			pass
		elif stare == 0:
			if inainte:
				M.iesiStandby()
				dupa = False
			elif _standbyAsteapta(M):
				_anuleazaStandby(M)
			else:
				M.intraStandby()
				intrare, dupa = True, bool(M.standby())
		elif stare == 4:
			if inainte:
				M.iesiStandby()
			else:
				_anuleazaStandby(M)
			dupa = False
		elif stare == 5:
			if not inainte:
				M.intraStandby()
				intrare, dupa = True, bool(M.standby())
		elif stare == 3:
			bun, text = _repornesteInterfata(M)
		elif stare in (1, 2):
			bun, text = _opresteSauReporneste(M, stare)
		else:
			bun, text = False, _t("Starea cerută nu e cunoscută.")
	except Exception as eroare:
		_jurnal("standby: %s" % eroare)
		bun, dupa, intrare = False, inainte, False
	asteapta = not dupa and _standbyAsteapta(M)
	if asteapta and not text:
		text = _t("Standby-ul așteaptă închiderea ferestrei deschise pe televizor; apoi receptorul intră singur în "
			"standby.")
	elif intrare and not dupa:
		bun, text = False, _t("Receptorul nu a intrat în standby.")
	if c.fel == "api":
		rez = {"result": bun, "instandby": dupa}
		if asteapta:
			rez["standbypending"] = True
		if text:
			rez["message"] = text
		return _json(c.r, rez)
	return _xml(c.r, "e2powerstate", [("e2instandby", "true" if dupa else "false")])


def trimiteMesaj(M, text, tip=1, timeout=-1):
	"""Message on TV, for applications (h_message: /api/message, /web/message) and for the Message on TV box
	from the panel (plugin.py, POST /api/message-tv): cleaned text (at most MAX_MESAJ signs, lines remain),
	type 1/2/3 (other: 1), timeout in seconds (at most one hour; otherwise the window remains until OK), at most one
	message at PAUZA_MESAJ_S for everyone, then the window from Notifications. -> (good, response text)."""
	text = curat(text, MAX_MESAJ, randuri=True)
	if not text:
		return False, _t("Mesajul e gol.")
	if tip not in (1, 2, 3):
		tip = 1              # 0 (yes/no question) is shown as information: the answer is not returned to the app.
	timeout = min(timeout, 3600) if timeout and timeout > 0 else -1
	acum = CEAS()
	if acum - _ULTIMUL_MESAJ[0] < PAUZA_MESAJ_S:
		return False, _t("Prea multe mesaje. Încearcă din nou peste două secunde.")
	_ULTIMUL_MESAJ[0] = acum
	try:
		M.popup(text, timeout, "hds_aplicatie_mesaj", tip)
	except Exception as eroare:
		_jurnal("mesaj: %s" % eroare)
		return False, _t("Mesajul nu a putut apărea pe televizor.")
	return True, _t("Mesajul a apărut pe televizor.")


def h_message(c):
	bun, text = trimiteMesaj(c.M, c.arg("text", maxim=MAX_MESAJ * 2), c.intreg("type", 1), c.intreg("timeout", -1))
	return _comanda(c, bun, text)


def h_servicelistreload(c):
	# Texts are part of the channel editor protocol and remain unchanged.
	texte = {0: "reloaded both", 1: "reloaded servicelist", 2: "reloaded bouquets",
		3: "reloaded transponders", 4: "reloaded parentalcontrol white-/blacklist"}
	mod = c.intreg("mode") if b"mode" in c.r.args else 0
	if mod not in texte:
		return _comanda(c, False, "missing or wrong parameter mode")
	try:
		c.M.reincarcaListe(mod)
	except Exception as eroare:
		_jurnal("servicelistreload %d: %s" % (mod, eroare))
		return _comanda(c, False, "reloading failed")
	return _comanda(c, True, texte[mod])


def _subservicii(c, flux=False):
	ref = c.arg("sRef", maxim=MAX_REF).strip() if flux else ""
	ref = ref or c.M.ref_acum() or ""
	lista = []
	if ref_buna(ref):
		lista.append((ref, curat(c.M.nume_serviciu(ref)) or "N/A"))
		vazute = {ref}
		try:
			# Subchannels come from the current service and for stream requests.
			for r, n in c.M.subservicii(flux):
				if ref_buna(r) and r not in vazute:
					lista.append((r, curat(n)))
					vazute.add(r)
				if len(lista) >= MAX_SERVICII:
					break
		except Exception as eroare:
			_jurnal("subservices: %s" % eroare)
	if not lista:
		lista = [("N/A", "N/A")]
	if c.fel == "api":
		return _json(c.r, {"services": [{"servicereference": r, "servicename": n} for r, n in lista]})
	return _xml(c.r, "e2servicelist", [("e2service", [("e2servicereference", r), ("e2servicename", n)]) for r, n in lista])


def h_subservices(c):
	return _subservicii(c)


def h_streamsubservices(c):
	return _subservicii(c, True)


# ---------------------------------------------------------------- bouquets and channels

def _buchete(M, tip):
	"""[(ref, name)] file bouquets, like the list on the TV; never empty: "All channels" if needed."""
	try:
		surse = [(r, curat(n)) for r, n in M.surse(tip) if ref_buna(r)]
	except Exception as eroare:
		_jurnal("buchetele %s: %s" % (tip, eroare))
		surse = []
	rez = []
	for r, n in surse:
		for coada in (" (TV)", " (Radio)"):
			if n.endswith(coada):
				n = n[:-len(coada)]
		if n == "Favourites":
			# Default name from file (enigma2 English), translated as in the list on the receiver.
			n = _t("Favourites")
		rez.append((r, n or r))
	if not rez:
		rez.append((M.toate(tip), _t("Toate canalele")))
	return rez


def radacinaBuchete(tip):
	"""Root of the bouquet file (bouquets.tv / bouquets.radio), as in ChannelSelection."""
	return '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.%s" ORDER BY bouquet' % (1 if tip == "tv" else 2, tip)


def _buchetPermis(M, ref):
	"""(type, ref) if `ref` is one of the bouquets given by us (or the list on the TV, or "All channels"); otherwise
	None. No other query coming from the network reaches eServiceCenter."""
	if not ref_buna(ref):
		return None
	for tip in ("tv", "radio"):
		try:
			if ref in (M.radacina(tip), M.toate(tip)):
				return tip, ref
		except Exception:
			pass
	for tip in ("tv", "radio"):
		if any(r == ref for r, _n in _buchete(M, tip)):
			return tip, ref
	sateliti = getattr(M, "sateliti", None)
	if sateliti is not None:
		for tip in ("tv", "radio"):
			# Only addresses generated by the receiver, never queries chosen by the client.
			if any(r == ref for r, _n in sateliti(tip)):
				return tip, ref
	return None


def _radacinaCeruta(ref):
	"""File if `ref` is the bouquet root; a single bouquet (Favorites, "more bouquets" off) is not a root: for
	it, channels are given."""
	for tip in ("tv", "radio"):
		if ref == radacinaBuchete(tip):
			return tip
	return None


def _canale(M, bref, cu_marcaje=False, ascunse=False):
	"""[(ref, name)] from bouquet, in its order; markers only with `cu_marcaje`, hidden ones only with `ascunse`."""
	rez = []
	try:
		continut = M.continut(bref)
	except Exception as eroare:
		_jurnal("continutul buchetului: %s" % eroare)
		continut = []
	for r, n in continut:
		if len(rez) >= MAX_SERVICII:
			break
		if not ref_buna(r):
			continue
		s = steaguri(r)
		if s & ASCUNS and not ascunse:
			continue
		if s & DOSAR:
			continue
		if s & (MARCAJ | MARCAJ_NUMEROTAT) and not cu_marcaje:
			continue
		rez.append((r, curat(n) or "<n/a>"))
	return rez


def _servicii(c):
	"""getservices: without sRef TV bouquets; with root, file bouquets; with a bouquet, its channels (with markers)."""
	M = c.M
	ref = c.arg("sRef", maxim=MAX_REF).strip()
	if not ref:
		return _buchete(M, "tv")
	tip = _radacinaCeruta(ref)
	if tip is not None:
		return _buchete(M, tip)
	permis = _buchetPermis(M, ref)
	if permis is None:
		return []
	return _canale(M, ref, cu_marcaje=True, ascunse=c.arg("hidden") == "1")


def h_getservices(c):
	lista = _servicii(c)
	if c.fel == "api":
		return _json(c.r, {"result": True, "services": [{"servicereference": r, "servicename": n, "pos": i + 1}
			for i, (r, n) in enumerate(lista)]})
	return _xml(c.r, "e2servicelist", [("e2service", [("e2servicereference", r), ("e2servicename", n)]) for r, n in lista])


def h_getallservices(c):
	tip = "radio" if c.arg("type").strip().lower() == "radio" else "tv"
	buchete = []
	total = 0
	for bref, bnume in _buchete(c.M, tip):
		canale = _canale(c.M, bref)[:max(0, MAX_SERVICII - total)]
		total += len(canale)
		buchete.append((bref, bnume, canale))
	if c.fel == "api":
		return _json(c.r, {"result": True, "services": [{"servicereference": br, "servicename": bn,
			"subservices": [{"servicereference": r, "servicename": n} for r, n in canale]} for br, bn, canale in buchete]})
	return _xml(c.r, "e2servicelistrecursive", [("e2bouquet", [("e2servicereference", br), ("e2servicename", bn),
		("e2servicelist", [("e2service", [("e2servicereference", r), ("e2servicename", n)]) for r, n in canale])])
		for br, bn, canale in buchete])


def h_bouquets(c):
	tip = "radio" if c.arg("stype").strip().lower() == "radio" else "tv"
	return _json(c.r, {"result": True, "bouquets": [[r, n] for r, n in _buchete(c.M, tip)]})


# ---------------------------------------------------------------- the guide (EPG)

def _evXml(ev, ref, nume, acum):
	if ev is None:
		return ("e2event", [("e2eventid", 0), ("e2eventstart", 0), ("e2eventduration", 0), ("e2eventcurrenttime", acum),
			("e2eventtitle", "None"), ("e2eventdescription", "None"), ("e2eventdescriptionextended", "None"),
			("e2eventservicereference", ref), ("e2eventservicename", nume)])
	return ("e2event", [("e2eventid", ev["id"]), ("e2eventstart", ev["begin"]), ("e2eventduration", ev["dur"]),
		("e2eventcurrenttime", acum), ("e2eventtitle", ev["title"] or "None"),
		("e2eventdescription", ev["short"] or "None"), ("e2eventdescriptionextended", ev["ext"] or "None"),
		("e2eventservicereference", ref), ("e2eventservicename", nume)])


def _evJson(ev, ref, nume, acum):
	ev = ev or {"id": 0, "begin": 0, "dur": 0, "title": "", "short": "", "ext": ""}
	return {"id": ev["id"], "begin_timestamp": ev["begin"], "duration_sec": ev["dur"], "now_timestamp": acum,
		"title": ev["title"], "shortdesc": ev["short"], "longdesc": ev["ext"], "sref": ref, "sname": nume,
		"begin": _ora(ev["begin"]) if ev["begin"] else "", "end": _ora(ev["begin"] + ev["dur"]) if ev["begin"] else "",
		"duration": ev["dur"] // 60}


def _lista(c, randuri):
	"""rows: [(ev or None, ref, name)] -> XML / JSON response of a show list."""
	acum = int(c.M.acum())
	if c.fel == "api":
		return _json(c.r, {"result": True, "events": [_evJson(ev, r, n, acum) for ev, r, n in randuri]})
	return _xml(c.r, "e2eventlist", [_evXml(ev, r, n, acum) for ev, r, n in randuri])


def _epgBuchet(M, bref, feluri):
	"""For each channel in the bouquet, one show for each type (0 now, 1 next), in bouquet order; None where there
	is no data. A single lookupEvent call with X flag (one tuple per request, and without data)."""
	canale = _canale(M, bref)
	cereri = ["IBDTSEX"]
	harta = []
	for r, n in canale:
		e = ref_epg(r)
		for f in feluri:
			harta.append((r, n, f, e is not None))
			if e is not None:
				cereri.append((e, f, -1))
	rezultate = []
	if len(cereri) > 1:
		try:
			rezultate = list(M.epg(cereri))
		except Exception as eroare:
			_jurnal("EPG buchet: %s" % eroare)
			rezultate = None
	if rezultate is not None and len(rezultate) != len(cereri) - 1:
		# A tuple per request is not guaranteed for every reference: requests one by one.
		rezultate = None
	randuri = []
	poz = 0
	for r, n, f, are in harta:
		ev = None
		if are:
			if rezultate is not None:
				ev = _eveniment(rezultate[poz])
			else:
				ev = evenimentul(M, r, f)
			poz += 1
		randuri.append((ev, r, n))
	return randuri


def _bref(c):
	ref = c.arg("bRef", maxim=MAX_REF).strip()
	return ref if _buchetPermis(c.M, ref) is not None else None


def h_epgnow(c):
	b = _bref(c)
	return _lista(c, _epgBuchet(c.M, b, (0,)) if b else [])


def h_epgnext(c):
	b = _bref(c)
	return _lista(c, _epgBuchet(c.M, b, (1,)) if b else [])


def h_epgnownext(c):
	b = _bref(c)
	return _lista(c, _epgBuchet(c.M, b, (0, 1)) if b else [])


def _sref(c):
	ref = c.arg("sRef", maxim=MAX_REF + 1).strip(" ")
	return ref if eCanal(ref) else None


def h_epgservice(c):
	M = c.M
	ref = _sref(c)
	r = ref_epg(ref) if ref else None
	if not r:
		return _lista(c, [])
	acum = int(M.acum())
	inceput = c.intreg("time")
	if inceput is None or inceput <= 0:
		inceput = acum
	sfarsit = c.intreg("endTime")
	if sfarsit is None or sfarsit <= 0:
		minute = MINUTE_GHID
	elif sfarsit < 100000:
		minute = sfarsit                      # minutes from `time` (that's how clients send small values).
	else:
		minute = max(1, (sfarsit - inceput) // 60)
	minute = max(1, min(minute, MINUTE_GHID))
	nume = curat(M.nume_serviciu(ref))
	randuri = []
	try:
		for t in M.epg(["IBDTSE", (r, 0, inceput, minute)]):
			ev = _eveniment(t)
			if ev is not None:
				randuri.append((ev, ref, nume))
			if len(randuri) >= MAX_EVENIMENTE:
				break
	except Exception as eroare:
		_jurnal("EPG canal: %s" % eroare)
	return _lista(c, randuri)


def h_epgservicenow(c):
	ref = _sref(c)
	return _lista(c, [(evenimentul(c.M, ref, 0), ref, curat(c.M.nume_serviciu(ref)))] if ref else [])


def h_epgservicenext(c):
	ref = _sref(c)
	return _lista(c, [(evenimentul(c.M, ref, 1), ref, curat(c.M.nume_serviciu(ref)))] if ref else [])


def h_getcurrent(c):
	M = c.M
	ref = M.ref_acum() or ""
	nume = curat(M.nume_serviciu(ref)) if ref else ""
	s = (M.serviciu_info() or {}) if ref else {}
	acum = int(M.acum())
	if c.fel == "api":
		info = _serviciuJson(M)
		info.update({"bqref": "", "bqname": "", "hbbtvurl": curat(s.get("hbbtvurl"), MAX_REF)})
		info["name"] = info["name"] or nume
		rez = {"info": info}
		for cheie, fel in (("now", 0), ("next", 1)):
			ev = evenimentul(M, ref, fel) if ref else None
			e = _evJson(ev, ref, nume, acum)
			e.update({"remaining": max(0, ev["begin"] + ev["dur"] - acum) if ev else 0,
				"genre": "", "genreid": 0, "rating": 0, "ratingcountry": "", "provider": curat(s.get("provider"))})
			rez[cheie] = e
		return _json(c.r, rez)
	evenimente = [_evXml(evenimentul(M, ref, f) if ref else None, ref, nume, acum) for f in (0, 1)]
	return _xml(c.r, "e2currentserviceinformation", [
		("e2service", [("e2servicereference", ref or "None"), ("e2servicename", nume or "None"),
			("e2providername", curat(s.get("provider")) or "None"), ("e2videowidth", s.get("width", 0)),
			("e2videoheight", s.get("height", 0)), ("e2servicevideosize", "%dx%d" % (s.get("width", 0),
				s.get("height", 0)))]),
		("e2eventlist", evenimente),
	])


# ---------------------------------------------------------------- the guide and navigation used by phone clients

def _epgLaMoment(M, canale, moment):
	"""One show per channel, including empty rows. X flag keeps the order of requests."""
	harta = [(ref, nume, ref_epg(ref)) for ref, nume in canale[:MAX_EVENIMENTE]]
	cereri = ["IBDTSEX"] + [(epgref, 0, moment) for _ref, _nume, epgref in harta if epgref]
	try:
		gasite = list(M.epg(cereri)) if len(cereri) > 1 else []
	except Exception as eroare:
		_jurnal("EPG la ora ceruta: %s" % eroare)
		gasite = []
	pe_rand = len(gasite) != len(cereri) - 1
	randuri = []
	poz = 0
	for ref, nume, epgref in harta:
		ev = None
		if epgref:
			if pe_rand:
				try:
					ev = next((_eveniment(t) for t in M.epg(["IBDTSE", (epgref, 0, moment)])), None)
				except Exception as eroare:
					_jurnal("EPG la ora ceruta: %s" % eroare)
			else:
				ev = _eveniment(gasite[poz])
			poz += 1
		randuri.append((ev, ref, nume))
	return randuri


def _ghidPeBuchet(c, multi=False):
	bref = _bref(c)
	if bref is None:
		return _lista(c, [])
	moment = c.intreg("time") if b"time" in c.r.args else -1
	if moment is None or moment < -1:
		return _lista(c, [])
	if moment == 0:
		moment = -1
	minute = c.intreg("endTime") if b"endTime" in c.r.args else (-1 if multi else 0)
	if minute is None or minute < -1:
		return _lista(c, [])
	canale = _canale(c.M, bref)
	if minute == 0:
		return _lista(c, _epgLaMoment(c.M, canale, moment))
	# endTime is a number of minutes. Without a requested limit, at most one week and MAX_EVENIMENTE lines.
	minute = MINUTE_GHID if minute == -1 else min(minute, MINUTE_GHID)
	randuri = []
	for ref, nume in canale[:MAX_EVENIMENTE]:
		epgref = ref_epg(ref)
		if not epgref:
			continue
		try:
			for t in c.M.epg(["IBDTSE", (epgref, 0, moment, minute)]):
				ev = _eveniment(t)
				if ev is not None:
					randuri.append((ev, ref, nume))
				if len(randuri) >= MAX_EVENIMENTE:
					return _lista(c, randuri)
		except Exception as eroare:
			_jurnal("EPG buchet pe interval: %s" % eroare)
	return _lista(c, randuri)


def h_epgbouquet(c):
	return _ghidPeBuchet(c)


def h_epgmulti(c):
	return _ghidPeBuchet(c, True)


def h_epgsearch(c):
	text = curat(c.arg("search", maxim=MAX_NUME + 1), MAX_NUME + 1).strip()
	if not text or len(text) > MAX_NUME:
		return _lista(c, [])
	sfarsit = c.intreg("endtime") if b"endtime" in c.r.args else 0
	if sfarsit is None or sfarsit < 0:
		return _lista(c, [])
	randuri = []
	try:
		for t in c.M.cauta_epg(text, b"full" in c.r.args):
			ev = _eveniment(t)
			if ev is None or len(t) < 8 or not eCanal(t[6]):
				continue
			if sfarsit and ev["begin"] > sfarsit:
				continue
			randuri.append((ev, t[6], curat(t[7])))
			if len(randuri) >= 128:
				break
	except Exception as eroare:
		_jurnal("cautarea EPG: %s" % eroare)
	return _lista(c, randuri)


def h_getsatellites(c):
	"""JSON format requested by dreamDroid. References are only those issued by the native list."""
	tip = "radio" if c.arg("stype").strip().lower() == "radio" else "tv"
	lista = []
	for ref, nume in c.M.sateliti(tip):
		if ref_buna(ref) and steaguri(ref) & DOSAR:
			lista.append({"name": curat(nume), "service": ref})
		if len(lista) >= MAX_SERVICII:
			break
	return _json(c.r, {"satellites": lista})


class _CerereDinEveniment(_Cerere):
	"""EPG data completes the request only for timeradd, without changing HTTP arguments."""
	def __init__(self, baza, valori):
		self.__dict__.update(baza.__dict__)
		self.valori = valori

	def arg(self, nume, implicit="", maxim=MAX_ARG):
		if nume in self.valori:
			return str(self.valori[nume])[:maxim]
		return super(_CerereDinEveniment, self).arg(nume, implicit, maxim)


def h_timeraddbyeventid(c):
	ref = _sref(c)
	# Internet channels have a guide, but cannot be recorded (eServiceFactoryMP3::record): the response remains the previous one.
	epgref = ref_epg(ref) if ref and _campuri(ref)[0][0] == 1 else None
	eventid = c.intreg("eventid")
	if epgref is None or eventid is None or not 0 <= eventid <= 65535:
		return _comanda(c, False, _t("Canalul sau identificatorul emisiunii nu este bun."))
	if c.intreg("always_zap", 0):
		return _comanda(c, False, _t("Comutarea obligatorie înaintea înregistrării nu este disponibilă."))
	try:
		ev = c.M.eveniment_id(epgref, eventid)
	except Exception as eroare:
		_jurnal("emisiunea ceruta pentru inregistrare: %s" % eroare)
		ev = None
	if ev is None or ev.get("id") != eventid:
		return _comanda(c, False, _t("Emisiunea nu mai este în ghidul de programe."))
	inainte, dupa = c.M.T().margini()
	valori = {"sRef": ref, "eit": eventid, "begin": ev["begin"] - max(0, inainte) * 60,
		"end": ev["begin"] + ev["dur"] + max(0, dupa) * 60, "name": ev["title"], "description": ev["short"]}
	return h_timeradd(_CerereDinEveniment(c, valori))


# ---------------------------------------------------------------- timers

def _refTemporizator(t):
	try:
		sr = getattr(t, "service_ref", None)
		ref = getattr(sr, "ref", None)
		if ref is not None and hasattr(ref, "toString"):
			return ref.toString()
		return str(sr or "")
	except Exception:
		return ""


def _temporizatoare(M):
	rt = M.rt()
	return [(t, False) for t in list(rt.timer_list)] + [(t, True) for t in list(rt.processed_timers)]


def _numeTemporizator(t, M):
	try:
		canal = M.H().numeCanal(t)
	except Exception:
		canal = ""
	return curat(getattr(t, "name", "")) or curat(canal) or _t("Înregistrare")


def _decodare():
	"""Components/HdsDecodare when the decoding program is on the receiver, otherwise None (DECODING, above)."""
	try:
		from Components import HdsDecodare
	except ImportError:
		return None
	try:
		return HdsDecodare if HdsDecodare.exista() else None
	except Exception:
		return None


def _dateTemporizator(t, procesat, M):
	try:
		canal = curat(M.H().numeCanal(t))
	except Exception:
		canal = ""
	stare = 3 if procesat else int(getattr(t, "state", 0) or 0)
	eit = getattr(t, "eit", None)
	try:
		eit = int(eit) if eit is not None else 0
	except (TypeError, ValueError):
		eit = 0
	jurnal = []
	for x in list(getattr(t, "log_entries", []) or [])[-50:]:
		try:
			jurnal.append([int(x[0]), int(x[1]), curat(x[2], 300)])
		except Exception:
			continue
	rez = {"serviceref": _refTemporizator(t), "servicename": canal or "<n/a>", "name": _numeTemporizator(t, M),
		"description": curat(getattr(t, "description", ""), MAX_DESCRIERE, True), "descriptionextended": "",
		"begin": int(t.begin), "end": int(t.end), "duration": max(0, int(t.end) - int(t.begin)),
		"startprepare": int(getattr(t, "start_prepare", 0) or 0), "disabled": 1 if getattr(t, "disabled", False) else 0,
		"justplay": 1 if getattr(t, "justplay", False) else 0, "afterevent": int(getattr(t, "afterEvent", 0) or 0),
		"repeated": int(getattr(t, "repeated", 0) or 0), "dontsave": 1 if getattr(t, "dontSave", False) else 0,
		"backoff": int(getattr(t, "backoff", 0) or 0), "state": stare, "eit": eit,
		"dirname": curat(getattr(t, "dirname", "") or "", 500), "tags": " ".join(curat(x, 40) for x in
			(getattr(t, "tags", None) or [])), "filename": curat(getattr(t, "Filename", "") or "", 500),
		"cancelled": bool(getattr(t, "cancelled", False)), "firsttryprepare": bool(getattr(t, "first_try_prepare", False)),
		"always_zap": 0, "nextactivation": None, "logentries": jurnal,
		"realbegin": time.strftime("%d.%m.%Y %H:%M", time.localtime(int(t.begin))),
		"realend": time.strftime("%d.%m.%Y %H:%M", time.localtime(int(t.end)))}
	D = _decodare()
	if D is not None:
		rez["decodare"] = D.text(bool(getattr(t, "hdsDecodareMaiTarziu", False)))
	return rez


def h_timerlist(c):
	M = c.M
	lista = [_dateTemporizator(t, p, M) for t, p in _temporizatoare(M)]
	if c.fel == "api":
		return _json(c.r, {"result": True, "timers": lista, "locations": _locuri(M)})
	return _xml(c.r, "e2timerlist", [("e2timer", [
		("e2servicereference", d["serviceref"]), ("e2servicename", d["servicename"]), ("e2eit", d["eit"]),
		("e2name", d["name"]), ("e2description", d["description"] or "None"),
		("e2descriptionextended", "None"), ("e2disabled", d["disabled"]), ("e2timebegin", d["begin"]),
		("e2timeend", d["end"]), ("e2duration", d["duration"]), ("e2startprepare", d["startprepare"]),
		("e2justplay", d["justplay"]), ("e2afterevent", d["afterevent"]), ("e2location", d["dirname"] or "None"),
		("e2tags", d["tags"]), ("e2logentries", "\n".join("%d %d %s" % tuple(x) for x in d["logentries"])),
		("e2filename", d["filename"]), ("e2backoff", d["backoff"]), ("e2nextactivation", None),
		("e2firsttryprepare", d["firsttryprepare"]), ("e2state", d["state"]), ("e2repeated", d["repeated"]),
		("e2dontsave", d["dontsave"]), ("e2cancled", d["cancelled"]), ("e2toggledisabled", d["disabled"]),
	]) for d in lista])


def _locuri(M):
	rez = []
	try:
		lista = list(M.locuri() or [])
	except Exception:
		lista = []
	for x in lista + [M.loc_implicit()]:
		x = curat(x, 500)
		if x and not x.endswith("/"):
			x += "/"
		if x and x not in rez:
			rez.append(x)
	return rez or ["/media/hdd/movie/"]


def _campuriTemporizator(c, t=None):
	"""New fields in request (sRef, begin, end, name, ...) -> (dict, None) or (None, reason)."""
	M = c.M
	ref = c.arg("sRef", maxim=MAX_REF).strip()
	inceput, sfarsit = c.intreg("begin"), c.intreg("end")
	if inceput is None or sfarsit is None or sfarsit <= inceput:
		return None, _t("Ora de început și cea de sfârșit nu sunt bune.")
	if sfarsit - inceput > DURATA_MAX_TEMPORIZATOR_S or sfarsit < M.acum() - 60:
		return None, _t("Ora de început și cea de sfârșit nu sunt bune.")
	campuri = {"begin": inceput, "end": sfarsit}
	if ref:
		if not eCanal(ref):
			return None, _t("Canalul nu are o referință bună.")
		campuri["ref"] = ref
	elif t is None:
		return None, _t("Canalul nu are o referință bună.")
	nume = curat(c.arg("name"), MAX_NUME)
	if nume:
		campuri["name"] = nume
	if c.arg("description", None) is not None:
		campuri["description"] = curat(c.arg("description"), MAX_DESCRIERE, True)
	for cheie, camp in (("justplay", "justplay"), ("disabled", "disabled")):
		v = c.intreg(cheie)
		if v is not None:
			campuri[camp] = bool(v)
	dupa = c.intreg("afterevent")
	if dupa is not None:
		campuri["afterEvent"] = dupa if dupa in (0, 1, 2, 3) else 3
	rep = c.intreg("repeated")
	if rep is not None:
		campuri["repeated"] = rep & 127
	eit = c.intreg("eit")
	if eit is not None and eit >= 0:
		campuri["eit"] = eit
	# RECORDING FOLDER: a location is taken on the spot; another folder is verified by h_timeradd on the file thread.
	loc = curat(c.arg("dirname", maxim=MAX_CALE + 1), MAX_CALE + 1).strip()
	if loc and loc.lower() != "none":
		cu_bara = loc if loc.endswith("/") else loc + "/"
		dosar = dosarCerut(loc)
		if cu_bara in _locuri(M):
			campuri["dirname"] = cu_bara
		elif dosar is not None and dosar.startswith(RADACINI_INREGISTRARI):
			campuri["dirname_cerut"] = dosar
		else:
			campuri["dirname_respins"] = True
	etichete = [x for x in c.arg("tags").split() if _ETICHETA.match(x)][:MAX_ETICHETE]
	if etichete:
		campuri["tags"] = etichete
	# DECODING (above): only with the decoding program; an unknown value leaves the default choice.
	D = _decodare()
	if D is not None and c.arg("decodare", None) is not None:
		mai_tarziu = D.dinCerere(c.arg("decodare"))
		if mai_tarziu is not None:
			campuri["hdsDecodareMaiTarziu"] = mai_tarziu and not campuri.get("justplay", False)
	return campuri, None


def _suprapuse(lista, M):
	"""Same text as /timers page (temporizatoare_web._mesajSuprapunere): what it overlaps with (the first in
	the list is the new timer itself) or, when alone, that no tuner can catch the channel at the chosen time."""
	from . import temporizatoare_web
	try:
		return temporizatoare_web._mesajSuprapunere(list(lista or []), M.H())
	except Exception as eroare:
		_jurnal("suprapunerea: %s" % eroare)
		return ""


def h_timeradd(c):
	"""RECORDING FOLDER (above): a folder that is not a recording location is verified on thread FIR_INREGISTRARI (a
	sleeping USB disk does not hold the TV), and the timer is set and the response leaves after, on thread enigma2."""
	M = c.M
	campuri, motiv = _campuriTemporizator(c)
	if motiv:
		return _comanda(c, False, motiv)
	cerut = campuri.pop("dirname_cerut", None)
	if cerut is None:
		return _puneTemporizator(c, campuri, campuri.pop("dirname_respins", False))
	request = c.r

	def lucru():
		return dosarInregistrare(cerut)

	def dupa(dosar, eroare):
		if eroare is not None:
			_jurnal("dosarul inregistrarii %s nu s-a verificat: %s" % (cerut, eroare))
		elif dosar:
			campuri["dirname"] = dosar
		try:
			corp = _puneTemporizator(c, campuri, "dirname" not in campuri)
		except Exception as e:
			_jurnal("temporizatorul nu s-a pus: %s" % e)
			corp = _refuz(request, (500, _t("Eroare pe receptor."), None))
		try:
			if request.method != b"HEAD":
				request.write(corp)
			request.finish()
		except Exception as e:
			_jurnal("raspunsul temporizatorului nu a plecat (aplicatie plecata?): %s" % e)

	M.in_fir(lucru, dupa, TERMEN_FILME_S, FIR_INREGISTRARI)
	return c.NOT_DONE_YET


def _montari(cale="/proc/mounts"):
	"""{mount point: file system type}, from /proc/mounts (a space in the path comes as \\040)."""
	rez = {}
	try:
		with open(cale, encoding="utf-8") as f:
			for rand in f:
				parti = rand.split()
				if len(parti) >= 3:
					rez[parti[1].replace("\\040", " ")] = parti[2]
	except (IOError, OSError):
		pass
	return rez


def dosarInregistrare(dosar):
	"""On the file thread (isdir, access, realpath and /proc/mounts). `dosar` (text verified by dosarCerut,
	under RADACINI_INREGISTRARI) is an existing folder that can be written to, and its real path is on a disk:
	its mount point is not the receiver root and not memory (FARA_DISC). -> `dosar` or None."""
	try:
		if not os.path.isdir(dosar) or not os.access(dosar, os.W_OK):
			return None
		punct, montari = os.path.realpath(dosar), _montari()
		while punct not in montari:
			sus = os.path.dirname(punct)
			if sus == punct:
				return None
			punct = sus
		return None if punct == os.sep or montari[punct] in FARA_DISC else dosar
	except (OSError, ValueError):
		return None


def _puneTemporizator(c, campuri, dosar_respins=False):
	"""The timer from `campuri` (_timerFields), on thread enigma2. `dosar_respins`: requested dirname did not pass, the recording
	goes to the usual location (the message states it). With justplay (switching timer) the messages state the
	switching, not the recording, and the folder is not mentioned (a switch writes nothing to disk)."""
	M = c.M
	from . import temporizatoare_web
	sr, motiv = temporizatoare_web._serviciu(campuri["ref"], M.serviciu())
	if motiv:
		return _comanda(c, False, motiv)
	comutare = bool(campuri.get("justplay", False))
	nume = campuri.get("name") or curat(M.nume_serviciu(campuri["ref"])) or (_t("Comutare") if comutare else
		_t("Înregistrare"))
	loc = campuri.get("dirname") or M.loc_implicit() or None
	rt = M.rt()
	T = M.T()
	H = M.H()
	try:
		intr = M.fabrica()(sr, campuri["begin"], campuri["end"], nume, campuri.get("description", ""),
			campuri.get("eit"), disabled=campuri.get("disabled", False), justplay=campuri.get("justplay", False),
			afterEvent=campuri.get("afterEvent", 3), checkOldTimers=True, dirname=loc, tags=campuri.get("tags"))
		if campuri.get("repeated"):
			intr.repeated = campuri["repeated"]
		if "hdsDecodareMaiTarziu" in campuri:
			intr.hdsDecodareMaiTarziu = campuri["hdsDecodareMaiTarziu"]
		rez, suprapuse = T.pune(intr, rt)
	except Exception as eroare:
		_jurnal("temporizatorul nu s-a pus: %s" % eroare)
		return _comanda(c, False, _t("Receptorul nu a putut pune comutarea.") if comutare else
			_t("Receptorul nu a putut pune înregistrarea."))
	if rez != T.REZULTAT_PUS:
		return _comanda(c, False, (_t("Nu am pus comutarea.") if comutare else _t("Nu am pus înregistrarea.")) + " " +
			_suprapuse(suprapuse, M))
	if not H.existaInca(rt, intr):
		return _comanda(c, False, _t("Există deja o comutare la fel.") if comutare else
			_t("Există deja o înregistrare la fel."))
	_schimbat(rt, intr)
	_jurnal("temporizator pus din aplicatie: %s (%s)" % (nume, "comutare" if comutare else (loc or "-")))
	if comutare:
		return _comanda(c, True, _t('Am pus comutarea "%s".') % nume)
	text = _t("Am pus înregistrarea „%s”.") % nume
	if dosar_respins:
		text += " " + _t(TXT_DOSAR_RESPINS)
	return _comanda(c, True, text)


def _gaseste(M, ref, inceput, sfarsit):
	T = M.T()
	cautat = T._norm(ref)
	for t, _procesat in _temporizatoare(M):
		try:
			if T._norm(_refTemporizator(t)) == cautat and int(t.begin) == inceput and int(t.end) == sfarsit:
				return t
		except Exception:
			continue
	return None


def _schimbat(rt, t):
	try:
		rt.stateChanged(t)
	except Exception as eroare:
		_jurnal("stateChanged: %s" % eroare)


def h_timerdelete(c):
	M = c.M
	ref = c.arg("sRef", maxim=MAX_REF).strip()
	inceput, sfarsit = c.intreg("begin"), c.intreg("end")
	t = _gaseste(M, ref, inceput, sfarsit) if ref and inceput is not None and sfarsit is not None else None
	if t is None:
		return _comanda(c, False, _t("Înregistrarea nu mai e în listă."))
	nume = _numeTemporizator(t, M)
	rt = M.rt()
	if not M.T().scoate(t, rt):
		return _comanda(c, False, _t("Receptorul nu a putut șterge înregistrarea."))
	_schimbat(rt, t)
	return _comanda(c, True, _t("Am șters „%s”.") % nume)


def h_recordnow(c):
	if c.M.standby():
		return _comanda(c, False, _t("Receptorul e în standby. Pornește-l, apoi pornește înregistrarea."))
	fara_limita = c.arg("recordnow", maxim=16).strip().lower() == "infinite"
	try:
		bun, text = c.M.inregistreazaAcum(fara_limita)
	except Exception as eroare:
		_jurnal("recordnow: %s" % eroare)
		bun, text = False, _t("Receptorul nu a putut porni înregistrarea.")
	return _comanda(c, bun, text)


def caleInLoc(cale, locuri):
	"""On the file thread: a regular file (not a link) whose real path is under the real path of a location."""
	try:
		if os.path.islink(cale) or not os.path.isfile(cale):
			return False
		real = os.path.realpath(cale)
		for loc in locuri:
			radacina = os.path.realpath(loc.rstrip("/\\") or os.sep).rstrip(os.sep)
			if radacina and real.startswith(radacina + os.sep):
				return True
	except (OSError, ValueError):
		pass
	return False


def h_moviedelete(c):
	M = c.M
	ref = c.arg("sRef", maxim=MAX_REF).strip()
	if not ref_buna(ref):
		return _comanda(c, False, _t("Canalul nu are o referință bună."))
	cale = caleLocala(ref)
	locuri = _locuri(M)
	if cale is None or not fisierPermis(cale, locuri):
		_jurnal("moviedelete: fisier in afara locurilor inregistrarilor, refuzat")
		return _comanda(c, False, _t("Dosarul cerut nu este printre locurile înregistrărilor."))
	if M.filmFolosit(cale):
		return _comanda(c, False, _t("Filmul e folosit acum pe receptor. Încearcă din nou după ce se oprește."))
	request = c.r

	def lucru():
		return caleInLoc(cale, locuri)

	def dupa(bun, eroare):
		if eroare is not None:
			_jurnal("moviedelete: calea nu s-a verificat: %s" % eroare)
		try:
			nume = M.stergeFilm(ref) if bun and eroare is None else None
		except Exception as e:
			_jurnal("moviedelete: %s" % e)
			nume = None
		if nume is None:
			corp = _comanda(c, False, _t("Receptorul nu a putut șterge înregistrarea."))
		else:
			corp = _comanda(c, True, _t("Am șters „%s”.") % curat(nume))
		try:
			if request.method != b"HEAD":
				request.write(corp)
			request.finish()
		except Exception as e:
			_jurnal("raspunsul stergerii nu a plecat (aplicatie plecata?): %s" % e)

	M.in_fir(lucru, dupa, TERMEN_FILME_S, FIR_INREGISTRARI)
	return c.NOT_DONE_YET


def h_timercleanup(c):
	rt = c.M.rt()
	try:
		rt.cleanup()
		rt.saveTimer()
	except Exception as eroare:
		_jurnal("curatarea: %s" % eroare)
		return _comanda(c, False, _t("Receptorul nu a putut șterge înregistrările terminate."))
	_schimbat(rt, None)
	return _comanda(c, True, _t("Am șters înregistrările terminate."))


def h_timerchange(c):
	"""The old timer is found exactly by channelOld + beginOld + endOld; the change goes through the
	same overlap check as on the TV (HdsInregistrariProgramate.modifica)."""
	M = c.M
	vechi = c.arg("channelOld", maxim=MAX_REF).strip()
	inceput, sfarsit = c.intreg("beginOld"), c.intreg("endOld")
	t = _gaseste(M, vechi, inceput, sfarsit) if vechi and inceput is not None and sfarsit is not None else None
	if t is None:
		return _comanda(c, False, _t("Înregistrarea nu mai e în listă."))
	campuri, motiv = _campuriTemporizator(c, t)
	if motiv:
		return _comanda(c, False, motiv)
	H = M.H()
	noi = dict((k, v) for k, v in campuri.items() if k in H.CAMPURI)
	if "ref" in campuri and M.T()._norm(campuri["ref"]) != M.T()._norm(_refTemporizator(t)):
		from . import temporizatoare_web
		sr, motiv = temporizatoare_web._serviciu(campuri["ref"], M.serviciu())
		if motiv:
			return _comanda(c, False, motiv)
		noi["service_ref"] = sr
	rt = M.rt()
	try:
		bun, suprapuse = H.modifica(rt, t, noi, M.verificare())
	except Exception as eroare:
		_jurnal("schimbarea temporizatorului: %s" % eroare)
		return _comanda(c, False, _t("Receptorul nu a putut schimba înregistrarea."))
	if not bun:
		return _comanda(c, False, _t("Nu am salvat schimbarea.") + " " + _suprapuse(suprapuse, M))
	if "disabled" in campuri and bool(campuri["disabled"]) != bool(getattr(t, "disabled", False)):
		if campuri["disabled"]:
			t.disable()
		else:
			t.enable()
		rt.timeChanged(t)
		rt.saveTimer()
	if "tags" in campuri:
		t.tags = campuri["tags"]
		rt.saveTimer()
	_schimbat(rt, t)
	return _comanda(c, True, _t("Am salvat „%s”.") % _numeTemporizator(t, M))


def h_getlocations(c):
	locuri = _locuri(c.M)
	if c.fel == "api":
		return _json(c.r, {"result": True, "locations": locuri})
	return _xml(c.r, "e2locations", [("e2location", x) for x in locuri])


def _locImplicit(M):
	"""Current recording location, with "/" at the end (/web/getcurrlocation and movie list without dirname)."""
	loc = curat(M.loc_implicit(), 500)
	if loc and not loc.endswith("/"):
		loc += "/"
	return loc or _locuri(M)[0]


def h_getcurrlocation(c):
	loc = _locImplicit(c.M)
	if c.fel == "api":
		return _json(c.r, {"result": True, "location": loc})
	return _xml(c.r, "e2locations", [("e2location", loc)])


# ---------------------------------------------------------------- recordings (movielist) What
# runs where: thread
#   enigma2: text of dirname (dosarCerut), locations (_locations, from settings), current location, panel
#     list function (M.lista_filme: settings and module with time texts), DVB text reader, channel names
#     (M.nume_serviciu, only with reference without path: with path, enigma2 would read files from disk again),
#   response; file thread FIR_INREGISTRARI: realpath (_root), panel list, .meta, .eit, .ap, subfolders.

def _fw():
	"""filme_web: panel movie list (same data source, not a second one)."""
	from . import filme_web
	return filme_web


def _textDvb():
	"""Image DVB text reader (Components/HdsAnalizaFlux.text_dvb), taken on the enigma2 thread."""
	from Components.HdsAnalizaFlux import text_dvb
	return text_dvb


def dosarCerut(text):
	"""Requested folder (dirname), verified only as text, without disk: absolute path, no "..", no \\x00 or other
	control characters, at most MAX_CALE; returned with "/" at the end. None if not good. The location is verified by _root."""
	if not text or len(text) > MAX_CALE or any(ord(ch) < 0x20 or 0x7f <= ord(ch) <= 0x9f for ch in text):
		return None
	if not os.path.isabs(text) or ".." in text.replace("\\", "/").split("/"):
		return None
	return text if text.endswith("/") or text.endswith(os.sep) else text + "/"


def _radacina(dosar, locuri):
	"""On the file thread (realpath reads the disk). Real path of the location where the folder sits, with separator at the
	end, or None if the real folder is not in any location. realpath follows links to the end, so a link that goes out of the
	location doesn't pass; a location that is the disk root itself ("/") is not received."""
	real = os.path.realpath(dosar).rstrip(os.sep) + os.sep
	for loc in locuri:
		r = os.path.realpath(loc)
		if os.path.dirname(r) == r:
			continue
		r = r.rstrip(os.sep) + os.sep
		if real.startswith(r):
			return r
	return None


def _deschide(cale):
	"""(fd, stat) for a regular file next to the movie; None for a link (could point outside the location),
	a pipe or a device (reading could block) and for any error."""
	import stat
	try:
		if os.path.islink(cale):
			return None
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
			| getattr(os, "O_BINARY", 0))
	except (OSError, ValueError):
		return None
	try:
		st = os.fstat(fd)
		if stat.S_ISREG(st.st_mode):
			return fd, st
	except OSError:
		pass
	os.close(fd)
	return None


def _citesteFd(fd, maxim):
	parti = []
	while maxim > 0:
		b = os.read(fd, maxim)
		if not b:
			break
		parti.append(b)
		maxim -= len(b)
	return b"".join(parti)


def _fisierMic(cale, maxim=MAX_FISIER_MIC):
	"""First `maximum` bytes from a regular file next to the movie (_deschide), or None."""
	x = _deschide(cale)
	if x is None:
		return None
	try:
		return _citesteFd(x[0], maxim)
	except OSError:
		return None
	finally:
		os.close(x[0])


def _lungimeAp(cale):
	"""Seconds from <recording>.ap (position + pts pairs, 8 bytes each big-endian, lib/dvb/pvrparse.cpp): last
	pts minus first, on 33 bits. 0 if not possible."""
	x = _deschide(cale)
	if x is None:
		return 0
	fd, st = x
	try:
		if st.st_size < 32:
			return 0
		inceput = _citesteFd(fd, 16)
		os.lseek(fd, (st.st_size // 16 - 1) * 16, 0)
		sfarsit = _citesteFd(fd, 16)
		if len(inceput) < 16 or len(sfarsit) < 16:
			return 0
		pts = (int.from_bytes(sfarsit[8:16], "big") - int.from_bytes(inceput[8:16], "big")) & ((1 << 33) - 1)
		return pts // 90000
	except OSError:
		return 0
	finally:
		os.close(fd)


def meta(octeti):
	"""<recording>.meta (lib/dvb/metaparser.cpp, one field per line): channel reference, title, description,
	recording time, tags, length in pts (90 kHz), file size when length was measured. What's missing is empty
	or 0."""
	randuri = (octeti or b"").decode("utf-8", "replace").split("\n")

	def rand(i):
		return randuri[i].rstrip("\r") if i < len(randuri) else ""

	def numar(i):
		try:
			return max(0, int(rand(i).strip() or "0"))
		except ValueError:
			return 0

	return {"ref": rand(0).strip(), "titlu": rand(1), "descriere": rand(2), "ora": numar(3),
		"etichete": rand(4).split(), "pts": numar(5), "marime": numar(6)}


def _prefixDvb(b):
	"""How many bytes from the front of a DVB text choose the character set (ETSI EN 300 468, annex A)."""
	if not b or b[0] >= 0x20:
		return 0
	return {0x10: 3, 0x1F: 2}.get(b[0], 1)


def eit(octeti, titlu, text_dvb):
	"""<recording>.eit (an EIT event: 12-byte header, then descriptors; lib/service/event.cpp) -> {"title",
	"short", "long"}, or None. Language: the one from .meta (chosen at recording), otherwise the first
	one. Long description: concatenated 0x4E descriptor texts, with the character set written only once."""
	b = octeti or b""
	if len(b) <= 12:
		return None
	sfarsit = min(len(b), 12 + ((b[10] & 0x0F) << 8 | b[11]))
	scurte, lungi, limbi = {}, {}, []
	i = 12
	while i + 2 <= sfarsit:
		eticheta, n = b[i], b[i + 1]
		d = b[i + 2:i + 2 + n]
		i += 2 + n
		if len(d) < n:
			break
		if eticheta == 0x4D and n >= 5:
			limba = d[0:3]
			rest = d[4 + d[3]:]
			scurte.setdefault(limba, (d[4:4 + d[3]], rest[1:1 + rest[0]] if rest else b""))
		elif eticheta == 0x4E and n >= 6:
			limba = d[1:4]
			j = 5 + d[4]
			lungi.setdefault(limba, []).append(d[j + 1:j + 1 + d[j]] if j < len(d) else b"")
		else:
			continue
		if limba not in limbi:
			limbi.append(limba)
	if not limbi:
		return None
	dorit = " ".join((titlu or "").split())
	alese = limbi[0]
	if dorit:
		for limba in limbi:
			if limba in scurte and text_dvb(scurte[limba][0], MAX_NUME) == dorit:
				alese = limba
				break
	nume, scurt = scurte.get(alese, (b"", b""))
	parti = lungi.get(alese, [])
	lung = b""
	if parti:
		p = _prefixDvb(parti[0])
		lung = parti[0] + b"".join(x[p:] if p and x[:p] == parti[0][:p] else x for x in parti[1:])
	return {"titlu": text_dvb(nume, MAX_NUME), "scurt": text_dvb(scurt, MAX_DESCRIERE),
		"lung": text_dvb(lung, MAX_DESCRIERE)}


def _datePeDisc(cale, marime, text_dvb):
	"""On the file thread: what is read next to a .ts recording (.meta, .eit, .ap). Length from .meta only when the size written
	there matches the current file size (like enigma2, lib/service/servicedvb.cpp), otherwise from .ap. Next to a movie (mkv,
	mp4...) there is nothing to read: length remains 0."""
	if not cale.lower().endswith(".ts"):
		return {"meta": None, "eit": None, "lungime": 0}
	m = meta(_fisierMic(cale + ".meta"))
	try:
		ev = eit(_fisierMic(cale[:-3] + ".eit"), m["titlu"], text_dvb)
	except (IndexError, ValueError, TypeError, LookupError):
		ev = None
	lungime = m["pts"] // 90000 if m["pts"] and m["marime"] == marime else 0
	if not lungime:
		lungime = _lungimeAp(cale + ".ap") or m["pts"] // 90000
	return {"meta": m, "eit": ev, "lungime": lungime if lungime <= DURATA_MAX_TEMPORIZATOR_S else 0}


def _subdosare(dosar):
	"""On the file thread: names of subfolders (excluding hidden ones like .Trash, and no symlinks), for
	"bookmarks"."""
	fw = _fw()
	rez = []
	try:
		with os.scandir(dosar) as intrari:
			for x in intrari:
				if x.name.startswith("."):
					continue
				try:
					if not x.is_dir(follow_symlinks=False):
						continue
				except OSError:
					continue
				rez.append(fw._afisat(x.name))
				if len(rez) >= MAX_DOSARE:
					break
	except OSError:
		return []
	return sorted(rez, key=lambda n: n.lower())


def citesteDosar(citeste, dosar, locuri, etichete, text_dvb, maxim=None):
	"""On the file thread. `citeste` is the panel list (M.lista_filme), `dosar` and `locuri` are disk paths. ->
	{"status": "foreign"} (real folder is not in a location), {"status": "unread"} (folder missing: disk removed),
	{"status": "failed"} (folder exists, but panel list could not read it: disk error; filme_web.citesteLista catches
	OSError and gives None) or {"status": "good", "movies": [(list entry, data from disk)], "folders": [...],
	"truncated": bool}."""
	maxim = maxim or MAX_FILME_APLICATII
	radacina = _radacina(dosar, locuri)
	if radacina is None:
		return {"stare": "strain"}
	if not os.path.isdir(dosar):
		return {"stare": "necitit"}
	intrari = citeste(dosar)
	if intrari is None:
		return {"stare": "cazut"}
	fw = _fw()
	cerute = set(etichete or ())
	taiat = len(intrari) >= getattr(fw, "MAX_FILME", len(intrari) + 1)
	filme = []
	for e in intrari:
		cale = fw._caleDisc(e.get("cale") or "")
		if not (os.path.realpath(cale).rstrip(os.sep) + os.sep).startswith(radacina):
			continue
		d = _datePeDisc(cale, e.get("marime"), text_dvb)
		if cerute and not cerute.issubset((d["meta"] or {}).get("etichete") or ()):
			continue
		if len(filme) >= maxim:
			taiat = True
			break
		filme.append((e, d))
	return {"stare": "bun", "filme": filme, "dosare": _subdosare(dosar), "taiat": taiat}


def _codeazaCale(cale):
	"""Path in reference, as per eServiceReference::toString: ":", "%" and characters below 0x20 as %xx."""
	return "".join("%%%02x" % ord(ch) if ch in ":%" or ord(ch) < 0x20 else ch for ch in cale)


def _canalInregistrarii(M, ref):
	"""Recording channel name: from the channel list, using the reference from .meta (only the first 10 fields, no path),
	otherwise the name written in the reference, otherwise ""."""
	c = _campuri(ref)
	if c is None or c[0][0] != 1:
		return ""
	parti = ref.split(":")
	scurta = ":".join(parti[:10]) + ":"
	nume = ""
	if ref_buna(scurta):
		try:
			nume = curat(M.nume_serviciu(scurta))
		except Exception:
			nume = ""
	if not nume and len(parti) > 11:
		nume = curat(":".join(parti[11:]))
	return nume


def _textLungime(secunde):
	""""M:SS" (minutes exceeding 60: "224:57"), as read by Kodi and dreamDroid."""
	secunde = max(0, int(secunde or 0))
	return "%d:%02d" % (secunde // 60, secunde % 60)


def _oraFilm(t):
	""""9.10., 22:15", local time; "" if no time."""
	if not t:
		return ""
	try:
		x = time.localtime(int(t))
	except (ValueError, OverflowError, OSError):
		return ""
	return "%d.%d., %02d:%02d" % (x.tm_mday, x.tm_mon, x.tm_hour, x.tm_min)


def _film(M, e, d):
	"""A movie for the response (enigma2 thread): the panel list entry and the data read next to it."""
	cale = e.get("cale") or ""
	nume_fisier = cale.replace("\\", "/").rsplit("/", 1)[-1]
	m = d.get("meta") or {}
	ev = d.get("eit") or {}
	titlu = (curat(m.get("titlu")) or curat(ev.get("titlu")) or curat(nume_fisier.rsplit(".", 1)[0])
		or curat(nume_fisier) or "-")
	lungime = max(0, int(d.get("lungime") or 0))
	loc = e.get("loc")
	try:
		ora = int(m.get("ora") or e.get("data") or 0)
	except (TypeError, ValueError):
		ora = 0
	etichete = [x for x in (curat(t, 40) for t in (m.get("etichete") or [])[:MAX_ETICHETE]) if x]
	return {"ref": (REF_INREGISTRARE if cale.lower().endswith(".ts") else REF_FILM) + _codeazaCale(cale),
		"titlu": titlu, "scurt": curat(m.get("descriere"), MAX_DESCRIERE, True) or curat(ev.get("scurt"), MAX_DESCRIERE,
		True), "lung": curat(ev.get("lung"), MAX_DESCRIERE, True), "canal": _canalInregistrarii(M, m.get("ref") or ""),
		"ora": max(0, ora), "lungime": lungime, "etichete": " ".join(etichete), "cale": cale, "nume_fisier": nume_fisier,
		"marime": max(0, int(e.get("marime") or 0)),
		"vazut": min(100, int(loc) * 100 // lungime) if loc and lungime else 0}


def _filmXml(f):
	return ("e2movie", [("e2servicereference", f["ref"]), ("e2title", f["titlu"]), ("e2description", f["scurt"]),
		("e2descriptionextended", f["lung"]), ("e2servicename", f["canal"]), ("e2time", f["ora"]),
		("e2length", _textLungime(f["lungime"])), ("e2tags", f["etichete"]), ("e2filename", f["cale"]),
		("e2filesize", f["marime"])])


def _filmJson(f):
	return {"serviceref": f["ref"], "fullname": f["ref"], "filename": f["cale"], "filename_stripped": f["nume_fisier"],
		"eventname": f["titlu"], "description": f["scurt"], "descriptionExtended": f["lung"], "servicename": f["canal"],
		"begintime": _oraFilm(f["ora"]), "recordingtime": f["ora"], "length": _textLungime(f["lungime"]),
		"filesize": f["marime"], "tags": f["etichete"], "lastseen": f["vazut"]}


def _filmeGoale(c, dosar, mesaj):
	"""No movies (foreign location, missing folder): empty list in XML (this is how an empty folder looks), "result": false and the
	message in JSON."""
	if c.fel == "web":
		return _xml(c.r, "e2movielist", [])
	return _json(c.r, {"result": False, "message": mesaj, "directory": dosar, "movies": [], "bookmarks": []})


def _filmeDiscOprit(c, dosar, eroare):
	"""Thread work did not return (timeout, thread hung on an unresponsive disk) or failed with a disk error: 503
	with Retry-After in XML (Kodi keeps the old list; an empty one would delete it), "result": false in JSON."""
	_jurnal("lista filmelor din %s: %s %s" % (dosar, type(eroare).__name__, eroare))
	if not (isinstance(eroare, (OSError, IOError)) or type(eroare).__name__ in ("TermenDepasit", "FirAgatat")):
		return _refuz(c.r, (500, _t("Eroare pe receptor."), None))
	return _filmeIndisponibile(c, dosar, _t(TXT_DISC_INCET))


def _filmeIndisponibile(c, dosar, mesaj):
	"""Disk did not provide the list (unresponsive or failed during read): 503 with Retry-After in XML, "result": false in
	JSON."""
	if c.fel == "web":
		return _refuz(c.r, (503, mesaj, {b"retry-after": str(TERMEN_FILME_S).encode("ascii")}))
	return _json(c.r, {"result": False, "message": mesaj, "directory": dosar, "movies": [], "bookmarks": []})


def _filmeRaspuns(c, dosar, rez):
	stare = (rez or {}).get("stare")
	if stare == "strain":
		return _filmeGoale(c, dosar, _t(TXT_LOC_STRAIN))
	if stare == "cazut":
		_jurnal("lista filmelor din %s: dosarul nu s-a putut citi" % dosar)
		return _filmeIndisponibile(c, dosar, _t(TXT_DOSAR_NECITIT))
	if stare != "bun":
		return _filmeGoale(c, dosar, _t(TXT_DOSAR_NECITIT))
	filme = [_film(c.M, e, d) for e, d in rez.get("filme") or []]
	if c.fel == "web":
		return _xml(c.r, "e2movielist", [_filmXml(f) for f in filme])
	raspuns = {"result": True, "directory": dosar, "movies": [_filmJson(f) for f in filme],
		"bookmarks": list(rez.get("dosare") or [])}
	if rez.get("taiat"):
		raspuns["message"] = _t(TXT_LISTA_TAIATA) % MAX_FILME_APLICATII
	return _json(c.r, raspuns)


def h_movielist(c):
	"""/web/movielist and /api/movielist[?dirname=&tag=]: movies in a recording location (or a folder within it). The
	disk is read only on thread FIR_INREGISTRARI; the response leaves from here, on thread enigma2, in `dupa`."""
	M = c.M
	request = c.r
	cerut = c.arg("dirname", maxim=MAX_CALE + 1)
	dosar = dosarCerut(cerut if cerut.strip() else _locImplicit(M))
	if dosar is None:
		return _filmeGoale(c, curat(cerut, MAX_CALE), _t(TXT_LOC_STRAIN))
	etichete = curat(c.arg("tag"), MAX_NUME).split()[:MAX_ETICHETE]
	fw = _fw()
	locuri = [fw._caleDisc(x) for x in _locuri(M)]
	dosar_disc = fw._caleDisc(dosar)
	citeste = M.lista_filme()
	text_dvb = _textDvb()

	def lucru():
		return citesteDosar(citeste, dosar_disc, locuri, etichete, text_dvb)

	def dupa(rez, eroare):
		try:
			if eroare is not None:
				corp = _filmeDiscOprit(c, dosar, eroare)
			else:
				corp = _filmeRaspuns(c, dosar, rez)
		except Exception as e:
			_jurnal("lista filmelor: %s" % e)
			corp = _refuz(request, (500, _t("Eroare pe receptor."), None))
		try:
			if request.method != b"HEAD":
				request.write(corp)
			request.finish()
		except Exception as e:
			_jurnal("lista filmelor nu a plecat (aplicatie plecata?): %s" % e)

	M.in_fir(lucru, dupa, TERMEN_FILME_S, FIR_INREGISTRARI)
	return c.NOT_DONE_YET


# ---------------------------------------------------------------- tags (gettags)
# /web/gettags and /api/gettags (0.2.8): tags that applications show as a filter for the recording
# list (dreamDroid takes them from here and then requests /web/movielist?tag=). Like on the TV, where the
# recording list shows tags of movies in the opened folder: tags from .meta of recordings in the current location
# (same list as /web/movielist without dirname: panel list, same guards for location and links, at most MAX_FILME_APLICATII
# movies, disk read only on thread FIR_INREGISTRARI, with TERMEN_FILME_S), plus timer tags (in memory, on
# thread enigma2). The image does not have the movietags file of other images. Response: alphabetical, no duplicates,
# at most MAX_ETICHETE_LISTA; XML <e2tags><e2tag>...</e2tag></e2tags>, JSON {"result": true, "tags": [...]}.
# Missing location (disk removed) or foreign: only timer tags. Disk not responding or failing during read: like
# for the list, XML 503 with Retry-After (application keeps what it had), JSON "result": false with the message.

MAX_ETICHETE_LISTA = 200


def citesteEtichete(citeste, dosar, locuri, maxim=None):
	"""On the file thread: tags from .meta of recordings in `dosar` (disk path), on the panel list, with citesteDosar
	guards, without .eit and .ap. -> {"status": "foreign" | "unread" | "failed"} or {"status": "good",
	"tags": [...]} (in order of encounter, no duplicates)."""
	maxim = maxim or MAX_FILME_APLICATII
	radacina = _radacina(dosar, locuri)
	if radacina is None:
		return {"stare": "strain"}
	if not os.path.isdir(dosar):
		return {"stare": "necitit"}
	intrari = citeste(dosar)
	if intrari is None:
		return {"stare": "cazut"}
	fw = _fw()
	etichete = []
	for e in intrari[:maxim]:
		cale = fw._caleDisc(e.get("cale") or "")
		if not cale.lower().endswith(".ts"):
			continue
		if not (os.path.realpath(cale).rstrip(os.sep) + os.sep).startswith(radacina):
			continue
		for x in meta(_fisierMic(cale + ".meta"))["etichete"]:
			if x not in etichete:
				etichete.append(x)
	return {"stare": "bun", "etichete": etichete}


def _eticheteTemporizatoare(M):
	"""Timer tags (pending and finished), from memory."""
	rez = []
	try:
		lista = _temporizatoare(M)
	except Exception as e:
		_jurnal("etichetele temporizatoarelor: %s" % e)
		return rez
	for t, _terminat in lista:
		for x in (getattr(t, "tags", None) or []):
			rez.append(x)
	return rez


def _eticheteRaspuns(c, etichete, mesaj=None):
	# no duplicates only for identical tags: list filter (/web/movielist?tag=) is case-sensitive.
	vazute = set()
	for x in etichete:
		x = curat(x, 40)
		if x:
			vazute.add(x)
	lista = sorted(vazute, key=lambda x: (x.lower(), x))[:MAX_ETICHETE_LISTA]
	if c.fel == "web":
		return _xml(c.r, "e2tags", [("e2tag", x) for x in lista])
	raspuns = {"result": mesaj is None, "tags": lista}
	if mesaj is not None:
		raspuns["message"] = mesaj
	return _json(c.r, raspuns)


def _eticheteDiscOprit(c, din_temporizatoare, mesaj):
	if c.fel == "web":
		return _refuz(c.r, (503, mesaj, {b"retry-after": str(TERMEN_FILME_S).encode("ascii")}))
	return _eticheteRaspuns(c, din_temporizatoare, mesaj)


def h_gettags(c):
	"""/web/gettags and /api/gettags: recording labels in the current location and timers. The disk is read
	only on thread FIR_INREGISTRARI; the response leaves on thread enigma2, in `dupa`."""
	M = c.M
	request = c.r
	din_temporizatoare = _eticheteTemporizatoare(M)
	dosar = dosarCerut(_locImplicit(M))
	if dosar is None:
		return _eticheteRaspuns(c, din_temporizatoare)
	fw = _fw()
	locuri = [fw._caleDisc(x) for x in _locuri(M)]
	dosar_disc = fw._caleDisc(dosar)
	citeste = M.lista_filme()

	def lucru():
		return citesteEtichete(citeste, dosar_disc, locuri)

	def dupa(rez, eroare):
		try:
			stare = (rez or {}).get("stare")
			if eroare is not None:
				_jurnal("etichetele din %s: %s %s" % (dosar, type(eroare).__name__, eroare))
				if not (isinstance(eroare, (OSError, IOError)) or type(eroare).__name__ in ("TermenDepasit", "FirAgatat")):
					corp = _refuz(request, (500, _t("Eroare pe receptor."), None))
				else:
					corp = _eticheteDiscOprit(c, din_temporizatoare, _t(TXT_DISC_INCET))
			elif stare == "cazut":
				_jurnal("etichetele din %s: dosarul nu s-a putut citi" % dosar)
				corp = _eticheteDiscOprit(c, din_temporizatoare, _t(TXT_DOSAR_NECITIT))
			elif stare == "bun":
				corp = _eticheteRaspuns(c, list(rez.get("etichete") or []) + din_temporizatoare)
			else:
				corp = _eticheteRaspuns(c, din_temporizatoare)
		except Exception as e:
			_jurnal("etichetele: %s" % e)
			corp = _refuz(request, (500, _t("Eroare pe receptor."), None))
		try:
			if request.method != b"HEAD":
				request.write(corp)
			request.finish()
		except Exception as e:
			_jurnal("etichetele nu au plecat (aplicatie plecata?): %s" % e)

	M.in_fir(lucru, dupa, TERMEN_FILME_S, FIR_INREGISTRARI)
	return c.NOT_DONE_YET


# ---------------------------------------------------------------- m3u lists

def _m3u(request, randuri, nume_fisier):
	"""#EXTM3U, then #EXTINF and address for each channel; only `\\n` (Kodi takes the line with getline)."""
	request.setResponseCode(200)
	request.setHeader(b"content-type", b"audio/x-mpegurl; charset=utf-8")
	request.setHeader(b"content-disposition", ('attachment; filename="%s"' % nume_fisier).encode("ascii"))
	request.setHeader(b"cache-control", b"no-store")
	parti = ["#EXTM3U\n"]
	for nume, adresa in randuri:
		parti.append("#EXTINF:-1,%s\n%s\n" % (curat(nume).replace(",", " "), adresa))
	return "".join(parti).encode("utf-8")


def ipPentruFlux(c):
	"""Receiver address in m3u lists (0.7.8): the one the request came on, if it is an IPv4 address in the house (the client has
	already reached it, so VLC or Kodi will too). Previously it was the default gateway address, i.e., Wi-Fi when the receiver has
	both cable and Wi-Fi, even if the user entered via cable (or a Wi-Fi network the phone doesn't see). A request from the
	receiver (127.0.0.1), from outside the house, or without an address: as before, M.ip()."""
	try:
		h = str(c.r.getHost().host or "")
	except Exception:
		h = ""
	o, _g = _formaAdresei(h)
	if o is not None and esteReteaLocala(h) and not esteReceptorul(h):
		return "%d.%d.%d.%d" % tuple(o)
	return c.M.ip()


def h_streamm3u(c):
	M = c.M
	ref = (c.arg("ref", maxim=MAX_REF) or c.arg("sRef", maxim=MAX_REF)).strip()
	adresa = adresaFlux(ref, ipPentruFlux(c)) if eCanal(ref) else None
	if adresa is None:
		return _m3u(c.r, [], "stream.m3u")
	nume = curat(c.arg("name")) or curat(M.nume_serviciu(ref)) or ref
	return _m3u(c.r, [(nume, adresa)], "stream.m3u")


def h_servicesm3u(c):
	M = c.M
	b = _bref(c)
	ip = ipPentruFlux(c)
	randuri = []
	for r, n in (_canale(M, b) if b else []):
		adresa = adresaFlux(r, ip)
		if adresa:
			randuri.append((n, adresa))
	return _m3u(c.r, randuri, "services.m3u")


def h_streamcurrentm3u(c):
	M = c.M
	ref = M.ref_acum() or ""
	adresa = adresaFlux(ref, ipPentruFlux(c)) if eCanal(ref) else None
	return _m3u(c.r, [(curat(M.nume_serviciu(ref)) or ref, adresa)] if adresa else [], "stream.m3u")


# ---------------------------------------------------------------- logos (/picon, /file), capture (/grab)

def _caleSigla(M, nume):
	"""Path of the <name>.png file in the picon folders (same as Renderer/Picon.py); None if it doesn't exist."""
	if not _NUME_SIGLA.match(nume or ""):
		return None
	for d in M.cai_sigle():
		cale = os.path.join(d, nume + ".png")
		if os.path.isfile(cale):
			return cale
	return None


def _siglaDinFisier(M, cale):
	"""/file?file=: only a PNG from a picon folder (no .. and no symlinks exiting the folder)."""
	if not cale or "\x00" in cale or not cale.lower().endswith(".png"):
		return None
	reala = os.path.realpath(cale)
	for d in M.cai_sigle():
		baza = os.path.realpath(d).rstrip(os.sep) + os.sep
		if reala.startswith(baza) and os.path.isfile(reala):
			return reala
	return None


def _servesteSigla(c, gaseste, NOT_DONE_YET):
	"""Search and read on the file thread (a sleeping USB disk does not hold up the TV); response on the enigma2 thread."""
	request = c.r
	cap = request.method == b"HEAD"

	def lucru():
		cale = gaseste()
		if cale is None:
			return None
		with open(cale, "rb") as f:
			return f.read(MAX_SIGLA + 1)

	def dupa(octeti, eroare):
		try:
			if eroare is not None or not octeti or len(octeti) > MAX_SIGLA:
				request.setResponseCode(404)
				request.setHeader(b"content-type", b"text/plain; charset=utf-8")
				if not cap:
					request.write(b"Not found\n")
			else:
				request.setResponseCode(200)
				request.setHeader(b"content-type", b"image/png")
				request.setHeader(b"cache-control", b"private, max-age=86400")
				request.setHeader(b"x-content-type-options", b"nosniff")
				if not cap:
					request.write(octeti)
			request.finish()
		except Exception as e:
			_jurnal("sigla nu a plecat (aplicatie plecata?): %s" % e)

	c.M.in_fir(lucru, dupa, TERMEN_SIGLA_S)
	return NOT_DONE_YET


# ---------------------------------------------------------------- recording playback (/file, ts.m3u)
# What runs where:
#   thread enigma2: text of path (tipRedare) and Range header (intervalCerut), locations (from settings),
#     limit, response headers and each write to connection (_Stream, Twisted producer);
#   stream thread (_Stream._thread, one for each stream, never the "recordings" thread of the list):
#     realpath, opening and fstat (_openStream), each chunk (_readChunk), closing the file. Results reach thread
#     enigma2 via M.predaPeFir.

_INTERVAL = re.compile(r"^\s*bytes\s*=\s*(\d{0,18})\s*-\s*(\d{0,18})\s*$", re.I)
_FLUXURI = []           # /file streams in progress (enigma2 thread); location is released when the response ends.
_FIRE_FLUX = [0]        # active read threads (and those remaining on an unresponsive disk).


def _extensie(cale):
	nume = (cale or "").replace("\\", "/").rsplit("/", 1)[-1]
	return nume.rsplit(".", 1)[-1].lower() if "." in nume else ""


def tipRedare(cale, locuri):
	"""MIME type of a file requested via /file for playback, or None. Only text, without disk (thread enigma2):
	extension from TIPURI_REDARE and path in a recording location or in a folder within it (fisierPermis:
	absolute path, no "..", no control characters, at most MAX_CALE)."""
	tip = TIPURI_REDARE.get(_extensie(cale))
	if tip is None or not fisierPermis(cale, locuri):
		return None
	return tip


def intervalCerut(antet):
	"""Range header (text) -> (start, end), with None for missing end: (a, None) = "bytes=a-", (None, n) = last n bytes,
	(a, b) = from a to b inclusive. None without header and for one that is ignored (then the whole file is given,
	with 200): different unit, multiple intervals, written differently."""
	m = _INTERVAL.match(antet or "")
	if m is None or not (m.group(1) or m.group(2)):
		return None
	return (int(m.group(1)) if m.group(1) else None, int(m.group(2)) if m.group(2) else None)


def interval(cerut, marime):
	"""(code, start, end) for a file of `marime` bytes: 200 with the whole file, 206 with the interval
	(end included, truncated to size - 1) or 416 when the interval has no bytes in the file (start at the
	end or beyond it, end before start, last 0 bytes)."""
	if cerut is None:
		return 200, 0, marime - 1
	a, b = cerut
	if a is None:
		if not b or not marime:
			return 416, 0, -1
		return 206, max(0, marime - b), marime - 1
	if a >= marime or (b is not None and b < a):
		return 416, 0, -1
	return 206, a, marime - 1 if b is None else min(b, marime - 1)


def _deschideFlux(cale, locuri):
	"""On the stream thread. (fd, size) for the file to be played, or None: real path (realpath, after
	all links) outside recording locations, real path extension unknown, file missing or not regular (link,
	pipe, device: _open, with O_NOFOLLOW and O_NONBLOCK). Size is the current one (fstat): a recording still
	being written is provided up to where it has reached."""
	reala = os.path.realpath(cale)
	if _extensie(reala) not in TIPURI_REDARE or _radacina(os.path.dirname(reala), locuri) is None:
		return None
	x = _deschide(reala)
	if x is None:
		return None
	return x[0], x[1].st_size


def _citesteBucata(fd, pozitie, n):
	"""On the stream thread: at most `n` bytes from `pozitie` (b"" at the end of the file)."""
	os.lseek(fd, pozitie, 0)
	return _citesteFd(fd, n)


def _optiuniTcp():
	"""(level, option, value) for stream link: TCP_USER_TIMEOUT (how long data sent without acknowledgment can
	stay; covers phone disconnection while sending) and keepalive 60 s + 6 probes at 10 s (phone disconnection while
	link is idle), both TERMEN_TCP_S. On Linux, kernel numbers when the socket module does not have them."""
	import socket
	import sys
	linux = sys.platform.startswith("linux")
	rez = []
	for nume, numar_linux, valoare in (("TCP_USER_TIMEOUT", 18, TERMEN_TCP_S * 1000), ("TCP_KEEPIDLE", 4, 60),
			("TCP_KEEPINTVL", 5, 10), ("TCP_KEEPCNT", 6, (TERMEN_TCP_S - 60) // 10)):
		opt = getattr(socket, nume, None)
		if opt is None and linux:
			opt = numar_linux
		if opt is not None:
			rez.append((socket.IPPROTO_TCP, opt, valoare))
	return rez


def _pazesteLegatura(request):
	"""Stream connection guarded (see _tcpOptions). Without TCP transport (probes) it does nothing; an option the kernel
	doesn't have is skipped, the stream runs anyway."""
	t = getattr(request, "transport", None)
	if t is None or not hasattr(t, "getHandle"):
		return
	try:
		t.setTcpKeepAlive(1)
		s = t.getHandle()
	except Exception as e:
		_jurnal("flux: legatura nepazita: %s" % e)
		return
	for nivel, opt, valoare in _optiuniTcp():
		try:
			s.setsockopt(nivel, opt, valoare)
		except Exception as e:
			_jurnal("flux: optiunea tcp %s nepusa: %s" % (opt, e))


class _Flux(object):
	"""A /file response with a recording or movie. On thread enigma2 is the Twisted producer (push) of the request:
	pauseProducing, resumeProducing and stopProducing come from the connection. The file is held by the stream thread (_thread),
	which receives via `coada` a chunk request (position, bytes) or None (done: close file and exit). Throttle: only one
	chunk requested to the thread at a time (in_lucru); the next is requested only after the previous one has been given to the
	connection (request.write) and only as long as the connection has not requested a pause (its buffer is full)."""

	def __init__(self, c, cale_disc, cale, tip, cerut, locuri):
		import queue
		self.r = c.r
		self.M = c.M
		self.cale_disc = cale_disc
		self.cale = cale
		self.tip = tip
		self.cerut = cerut
		self.locuri = locuri
		self.cap = c.r.method == b"HEAD"
		self.coada = queue.Queue()
		self.adresa = c.L.adresaClient(c.r) or "?"
		self.cine = "%s (%s)" % (numeAplicatie(c.L.antet(c.r, b"user-agent")), self.adresa)
		self.oprit = False          # response finished (sent, app left, timeout, error)
		self.raspuns = False        # headers are decided.
		self.pauza = False          # conexiunea a cerut pauza
		self.in_lucru = False       # a chunk requested to the thread, not yet arrived.
		self.producator = False     # registered on request (registerProducer).
		self.termen = None
		self.pozitie = 0
		self.sfarsit = -1
		self.lungime = 0
		self.trimis = 0

	# ------------------------------------------------ thread enigma2
	def porneste(self):
		"""Location, open timeout and thread. True if the thread has started; response comes later from _opened (or from
		_onTimeout)."""
		_FLUXURI.append(self)
		_FIRE_FLUX[0] += 1
		_pazesteLegatura(self.r)
		try:
			self.r.notifyFinish().addErrback(self._plecat)
		except Exception:
			pass
		try:
			self.termen = self.M.ceas(TERMEN_DESCHIDERE_S, self._laTermen)
			self.M.pornesteFir(self._fir, "HdsWebFlux")
		except Exception as e:
			_FIRE_FLUX[0] = max(0, _FIRE_FLUX[0] - 1)
			self._incheie("firul nu a pornit: %s" % e)
			return False
		return True

	def _scurt(self, cod, text, antete=None):
		"""A response without a file (error)."""
		try:
			corp = _refuz(self.r, (cod, text, antete))
			if not self.cap:
				self.r.write(corp)
			self.r.finish()
		except Exception as e:
			_jurnal("raspunsul fluxului nu a plecat (aplicatie plecata?): %s" % e)

	def _laTermen(self):
		"""The disk did not open the file in TERMEN_DESCHIDERE_S: 503 with Retry-After. The thread, when it returns, finds the
		stream stopped and closes the file."""
		self.termen = None
		if self.oprit or self.raspuns:
			return
		self.raspuns = True
		self._scurt(503, _t(TXT_DISC_INCET), {b"retry-after": str(TERMEN_DESCHIDERE_S).encode("ascii")})
		self._incheie("discul nu a raspuns in %d s" % TERMEN_DESCHIDERE_S)

	def _deschis(self, rez):
		"""Result of opening, from the thread: size (int), None (file not provided) or the error."""
		if self.termen is not None:
			try:
				self.termen.cancel()
			except Exception:
				pass
			self.termen = None
		if self.oprit:
			self.coada.put(None)
			return
		self.raspuns = True
		if rez is None or isinstance(rez, bool) or not isinstance(rez, int):
			if rez is None:
				self._scurt(404, "Not found")
				motiv = "fisierul nu se da"
			elif isinstance(rez, (OSError, IOError)):
				self._scurt(503, _t(TXT_DISC_INCET), {b"retry-after": str(TERMEN_DESCHIDERE_S).encode("ascii")})
				motiv = "eroare de disc: %s" % rez
			else:
				self._scurt(500, _t("Eroare pe receptor."))
				motiv = "eroare: %s" % rez
			self._incheie(motiv)
			return
		cod, self.pozitie, self.sfarsit = interval(self.cerut, rez)
		r = self.r
		r.setResponseCode(cod)
		r.setHeader(b"accept-ranges", b"bytes")
		r.setHeader(b"cache-control", b"no-store")
		r.setHeader(b"x-content-type-options", b"nosniff")
		if cod == 416:
			r.setHeader(b"content-type", b"text/plain; charset=utf-8")
			r.setHeader(b"content-range", ("bytes */%d" % rez).encode("ascii"))
			r.setHeader(b"content-length", b"0")
			self._termina("intervalul cerut nu e in fisier (%d octeti)" % rez)
			return
		self.lungime = self.sfarsit - self.pozitie + 1
		r.setHeader(b"content-type", self.tip)
		r.setHeader(b"content-length", str(self.lungime).encode("ascii"))
		if cod == 206:
			r.setHeader(b"content-range", ("bytes %d-%d/%d" % (self.pozitie, self.sfarsit, rez)).encode("ascii"))
		try:
			_jurnal("flux pornit: %s, %s, octetii %d-%d din %d%s" % (self.cine, self.cale, self.pozitie, self.sfarsit,
				rez, " (HEAD)" if self.cap else ""))
		except Exception:
			pass
		if self.cap or self.lungime <= 0:
			self._termina("trimis" if not self.cap else "HEAD")
			return
		try:
			r.registerProducer(self, True)
			self.producator = True
		except Exception as e:
			self._taie("producatorul: %s" % e)
			return
		self._cere()

	def _cere(self):
		"""Next chunk, if there isn't one on the way, if there is no pause and if there is still something to send."""
		if self.oprit or self.pauza or self.in_lucru or self.pozitie > self.sfarsit:
			return
		self.in_lucru = True
		self.coada.put((self.pozitie, min(BUCATA_FLUX, self.sfarsit + 1 - self.pozitie)))

	def _bucata(self, b):
		"""A chunk from the thread: on connection, then the next (or the end)."""
		self.in_lucru = False
		if self.oprit:
			return
		if isinstance(b, Exception) or not b:
			self._taie("fisierul nu s-a mai putut citi: %s" % b if isinstance(b, Exception) else "fisierul s-a scurtat")
			return
		b = b[:self.sfarsit + 1 - self.pozitie]
		self.pozitie += len(b)
		self.trimis += len(b)
		try:
			self.r.write(b)         # Twisted can call pauseProducing here (connection buffer full).
		except Exception as e:
			self._taie("scrierea: %s" % e)
			return
		if self.oprit:
			return
		if self.pozitie > self.sfarsit:
			self._termina("trimis")
		else:
			self._cere()

	# producer (IPushProducer), called by connection
	def pauseProducing(self):
		self.pauza = True

	def resumeProducing(self):
		self.pauza = False
		self._cere()

	def stopProducing(self):
		self.producator = False
		self._incheie("aplicatia a inchis legatura")

	def _plecat(self, _eroare):
		self._incheie("aplicatia a inchis legatura")

	def _termina(self, motiv):
		"""Response is complete: producer removed BEFORE finish (otherwise the next request on the same connection would
		find a remaining producer), then finish."""
		if self.producator:
			self.producator = False
			try:
				self.r.unregisterProducer()
			except Exception:
				pass
		try:
			self.r.finish()
		except Exception as e:
			_jurnal("fluxul nu s-a putut incheia (aplicatie plecata?): %s" % e)
		self._incheie(motiv)

	def _taie(self, motiv):
		"""File no longer provides what was promised in Content-Length (shortened, deleted, disk error): connection closes, and the
		app sees a truncated response, not a complete one with other data."""
		if self.producator:
			self.producator = False
			try:
				self.r.unregisterProducer()
			except Exception:
				pass
		try:
			self.r.loseConnection()
		except Exception:
			try:
				self.r.transport.loseConnection()
			except Exception as e:
				_jurnal("conexiunea fluxului nu s-a inchis: %s" % e)
		self._incheie(motiv)

	def _incheie(self, motiv):
		"""Only once: location is released immediately (Kodi closes one connection and opens another at each jump), thread
		receives None (stops reading, closes file) and the stream enters the log: who, what file, how much it sent."""
		if self.oprit:
			return
		self.oprit = True
		try:
			_FLUXURI.remove(self)
		except ValueError:
			pass
		if self.termen is not None:
			try:
				self.termen.cancel()
			except Exception:
				pass
			self.termen = None
		self.coada.put(None)
		try:
			_jurnal("flux incheiat: %s, %s: %d octeti trimisi din %d (%s)" % (self.cine, self.cale, self.trimis,
				self.lungime, motiv))
		except Exception:
			pass

	def _sigur(self, functie, *a):
		"""On the enigma2 thread: an unforeseen error closes the stream (location is released, thread exits), does not leave it hanging."""
		try:
			functie(*a)
		except Exception as e:
			_jurnal("fluxul: %s" % e)
			self._taie("eroare: %s" % e)

	def _firIesit(self):
		_FIRE_FLUX[0] = max(0, _FIRE_FLUX[0] - 1)

	# ------------------------------------------------ stream thread
	def _fir(self):
		"""Opening, then one chunk for each request from the queue, until None; the file is closed here, on the same thread. It does
		not touch the request or the state on thread enigma2: it hands everything over via M.predaPeFir."""
		preda = self.M.predaPeFir
		fd = None
		try:
			try:
				rez = _deschideFlux(self.cale_disc, self.locuri)
			except Exception as e:
				rez = e
			if isinstance(rez, tuple):
				fd, rez = rez
			preda(lambda: self._sigur(self._deschis, rez))
			while fd is not None:
				cerere = self.coada.get()
				if cerere is None:
					break
				try:
					b = _citesteBucata(fd, cerere[0], cerere[1])
				except Exception as e:
					b = e
				preda(lambda b=b: self._sigur(self._bucata, b))
		finally:
			if fd is not None:
				try:
					os.close(fd)
				except OSError:
					pass
			try:
				preda(self._firIesit)
			except Exception:
				pass


def _adresaFisier(c, cale):
	"""http://<ip>[:port]/file?file=<encoded path> for m3u lists (no password), or None without IP address."""
	from urllib.parse import quote
	ip = c.M.ip()
	if not ip:
		return None
	port = PORT_WEB
	try:
		port = int(c.r.getHost().port)
	except Exception:
		pass
	gazda = ip if port == PORT_WEB else "%s:%d" % (ip, port)
	return "http://%s/file?file=%s" % (gazda, quote(cale, safe="/"))


def _listaFisier(c, cale):
	"""/web/ts.m3u, /web/tsm3u, /api/tsm3u and /file?action=stream: m3u list with the /file address of a recording (VLC,
	m3u players). Only text; the file is verified by /file when played."""
	adresa = None
	if REDARE_INREGISTRARI and tipRedare(cale, _locuri(c.M)) is not None:
		adresa = _adresaFisier(c, cale)
	if adresa is None:
		return _m3u(c.r, [], "file.m3u")
	nume = curat(c.arg("name")) or curat(cale.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]) or "-"
	return _m3u(c.r, [(nume, adresa)], "file.m3u")


def h_tsm3u(c):
	return _listaFisier(c, c.arg("file", maxim=MAX_CALE + 1))


def _servesteFisier(c, NOT_DONE_YET):
	"""/file?file=<path>: a recording or movie from recording locations (playback, _Flux); any other path goes
	as before, to picons (_servePicon: only PNG from picon folders). On the enigma2 thread the disk is not
	touched: path and Range text, locations from settings and limit."""
	request = c.r
	M = c.M
	cale = c.arg("file", maxim=MAX_CALE + 1)
	if not REDARE_INREGISTRARI or _extensie(cale) not in TIPURI_REDARE:
		return _servesteSigla(c, lambda: _siglaDinFisier(M, cale), NOT_DONE_YET)
	cap = request.method == b"HEAD"
	locuri = _locuri(M)
	tip = tipRedare(cale, locuri)
	if tip is None:
		corp = _refuz(request, (404, "Not found", None))
		return b"" if cap else corp
	if c.arg("action").strip().lower() == "stream":
		corp = _listaFisier(c, cale)
		return b"" if cap else corp
	adresa = c.L.adresaClient(request) or "?"
	ale_lui = sum(1 for f in _FLUXURI if f.adresa == adresa)
	if len(_FLUXURI) >= MAX_FLUXURI or ale_lui >= MAX_FLUXURI_APARAT or _FIRE_FLUX[0] >= MAX_FIRE_FLUX:
		_jurnal("flux refuzat: %s (%s), %s: %d fluxuri in lucru (%d ale lui), %d fire de citire" % (
			numeAplicatie(c.L.antet(request, b"user-agent")), adresa, cale, len(_FLUXURI), ale_lui, _FIRE_FLUX[0]))
		# occupied streams (of the device or all), or read threads remaining on an unresponsive disk (released
		# only when the disk returns or on enigma2 restart): then the message is the disk's.
		if len(_FLUXURI) >= MAX_FLUXURI or ale_lui >= MAX_FLUXURI_APARAT:
			text = _t(TXT_FLUXURI_OCUPATE) % (MAX_FLUXURI_APARAT, MAX_FLUXURI)
		else:
			text = _t(TXT_DISC_INCET)
		corp = _refuz(request, (503, text, {b"retry-after": str(PAUZA_FLUX_S).encode("ascii")}))
		return b"" if cap else corp
	cerut = None if c.L.antet(request, b"if-range") else intervalCerut(c.L.antet(request, b"range"))
	fw = _fw()
	flux = _Flux(c, fw._caleDisc(cale), cale, tip, cerut, [fw._caleDisc(x) for x in locuri])
	if not flux.porneste():
		corp = _refuz(request, (503, _t(TXT_DISC_INCET), {b"retry-after": str(PAUZA_FLUX_S).encode("ascii")}))
		return b"" if cap else corp
	return NOT_DONE_YET


# ---------------------------------------------------------------- transcoding to phone (/web/stream, TRC)

def h_stream(c):
	"""/web/stream?StreamService=: channel for transtreamproxy (Vu+ with encoder, port 8002); flux_transcodare_web.py."""
	from . import flux_transcodare_web
	return flux_transcodare_web.h_stream(c)


def _fluxTranscodare(request, L, adresa):
	"""True for transtreamproxy from receiver on /web/stream, without password set in the house (flux_transcodare_web).
	Only without Host header: transtreamproxy doesn't send it, any browser sends it (and a page re-linked via DNS
	to 127.0.0.1, opened in the receiver's browser, would have its Host)."""
	cale = getattr(request, "path", b"") or b""
	if not isinstance(cale, bytes) or not cale.startswith(b"/web/stream") or not esteReceptorul(adresa):
		return False
	if L.antet(request, b"host"):
		return False
	try:
		from . import flux_transcodare_web
		return flux_transcodare_web.treceFaraParola(request, L, adresa, esteReceptorul)
	except Exception as eroare:
		_jurnal("transcodarea: %s" % eroare)
		return False


# ---------------------------------------------------------------- route tables

RUTE_WEB = {
	b"deviceinfo": h_deviceinfo, b"about": h_about, b"currenttime": h_currenttime, b"signal": h_signal,
	b"tunersignal": h_signal, b"settings": h_settings, b"getservices": h_getservices,
	b"getallservices": h_getallservices, b"zap": h_zap, b"remotecontrol": h_remotecontrol, b"vol": h_vol,
	b"powerstate": h_powerstate, b"message": h_message, b"epgservice": h_epgservice,
	b"epgservicenow": h_epgservicenow, b"epgservicenext": h_epgservicenext, b"epgnow": h_epgnow,
	b"epgnext": h_epgnext, b"epgnownext": h_epgnownext, b"getcurrent": h_getcurrent, b"timerlist": h_timerlist,
	b"timeradd": h_timeradd, b"timerchange": h_timerchange, b"timerdelete": h_timerdelete,
	b"timercleanup": h_timercleanup, b"getlocations": h_getlocations, b"getcurrlocation": h_getcurrlocation,
	b"movielist": h_movielist, b"gettags": h_gettags, b"recordnow": h_recordnow, b"moviedelete": h_moviedelete,
	b"stream.m3u": h_streamm3u, b"streamm3u": h_streamm3u, b"services.m3u": h_servicesm3u,
	b"servicesm3u": h_servicesm3u, b"streamcurrentm3u": h_streamcurrentm3u, b"ts.m3u": h_tsm3u, b"tsm3u": h_tsm3u,
	b"servicelistreload": h_servicelistreload, b"subservices": h_subservices, b"streamsubservices": h_streamsubservices,
	b"external": h_external,
	b"epgbouquet": h_epgbouquet, b"epgmulti": h_epgmulti, b"epgsearch": h_epgsearch,
	b"timeraddbyeventid": h_timeraddbyeventid, b"stream": h_stream,
}

RUTE_API = {
	b"statusinfo": h_statusinfo, b"about": h_about, b"deviceinfo": h_deviceinfo, b"currenttime": h_currenttime,
	b"tunersignal": h_signal, b"bouquets": h_bouquets, b"getservices": h_getservices,
	b"getallservices": h_getallservices, b"zap": h_zap, b"remotecontrol": h_remotecontrol, b"vol": h_vol,
	b"powerstate": h_powerstate, b"message": h_message, b"epgnow": h_epgnow, b"epgnext": h_epgnext,
	b"epgnownext": h_epgnownext, b"epgservice": h_epgservice, b"epgservicenow": h_epgservicenow,
	b"epgservicenext": h_epgservicenext, b"timerlist": h_timerlist, b"timeradd": h_timeradd,
	b"timerchange": h_timerchange, b"timerdelete": h_timerdelete, b"timercleanup": h_timercleanup,
	b"getlocations": h_getlocations, b"getcurrlocation": h_getcurrlocation, b"movielist": h_movielist,
	b"gettags": h_gettags, b"streamm3u": h_streamm3u, b"recordnow": h_recordnow, b"moviedelete": h_moviedelete,
	b"servicesm3u": h_servicesm3u, b"tsm3u": h_tsm3u,
	b"servicelistreload": h_servicelistreload, b"subservices": h_subservices, b"streamsubservices": h_streamsubservices,
	b"getcurrent": h_getcurrent, b"signal": h_signal, b"settings": h_settings, b"external": h_external,
	b"epgbouquet": h_epgbouquet, b"epgmulti": h_epgmulti, b"epgsearch": h_epgsearch,
	b"timeraddbyeventid": h_timeraddbyeventid, b"getsatellites": h_getsatellites,
}


class Legaturi(object):
	"""What the module takes from plugin.py: the two settings (active, outside), if the user password is required at home
	(codAcasa), client address, headers, if the Host names the receiver (gazdaProprie, with router suffixes), if the
	request has the interface cookie (areCookie), key for scripts, keys,
	channel start, capture class. Probes provide their own."""

	def __init__(self, **campuri):
		self.__dict__.update(campuri)


def _serveste(request, fel, nume, L, M, NOT_DONE_YET, captura):
	eroare = _poarta(request, L, M)
	if eroare is not None:
		return _refuz(request, eroare)
	c = _Cerere(request, L, M, fel)
	c.NOT_DONE_YET = NOT_DONE_YET          # responses waiting for the disk (movie list).
	if fel == "web":
		nume = request.postpath[0] if getattr(request, "postpath", None) else b""
		h = RUTE_WEB.get(nume)
	elif fel == "api":
		h = RUTE_API.get(nume)
	elif fel == "picon":
		parti = getattr(request, "postpath", None) or [b""]
		text = parti[0].decode("ascii", "replace") if len(parti) == 1 else ""
		if not text.endswith(".png"):
			return _refuz(request, (404, "Not found", None))
		return _servesteSigla(c, lambda: _caleSigla(M, text[:-4]), NOT_DONE_YET)
	elif fel == "file":
		return _servesteFisier(c, NOT_DONE_YET)
	elif fel == "grab":
		return _captura(c, captura)
	else:
		h = None
	if h is None:
		return _refuz(request, (404, "Not found", None))
	try:
		corp = h(c)
	except Exception as e:
		_jurnal("%s/%s: %s" % (fel, nume.decode("ascii", "replace"), e))
		return _refuz(request, (500, _t("Eroare pe receptor."), None))
	if request.method == b"HEAD" and corp is not NOT_DONE_YET:
		return b""
	return corp


def _captura(c, captura):
	"""/grab: app parameters (format, mode or o/v, r) on those of the panel capture (format, mode, width)."""
	if captura is None:
		return _refuz(c.r, (404, "Not found", None))
	fmt = "png" if c.arg("format").strip().lower() == "png" else "jpg"
	mod = c.arg("mode").strip().lower()
	if b"o" in c.r.args:
		mod = "osd"
	elif b"v" in c.r.args:
		mod = "video"
	if mod not in ("all", "osd", "video"):
		mod = "all"
	args = {b"format": [fmt.encode("ascii")], b"mode": [mod.encode("ascii")]}
	latime = c.intreg("r")
	if latime is not None and 0 < latime <= 3840:
		args[b"width"] = [str(latime).encode("ascii")]
	c.r.args = args
	return captura.render_GET(c.r)


def rute(resource, NOT_DONE_YET, L, M=None):
	"""Resources: {"web": /web, "picon": /picon, "file": /file, "grab": /grab, "api": {name: new resource under /api},
	"choose": function(name, old resource) for the three routes that already exist}."""
	_LEG["L"] = L
	_LEG["M"] = M

	captura = None
	Captura = getattr(L, "captura", None)
	if Captura is not None:
		class _CapturaAplicatii(Captura):
			"""Panel capture, after the barrier here (apps don't have cookies)."""

			def _poarta(self, request):
				return "aplicatie", None

		captura = _CapturaAplicatii()

	class _Ruta(resource.Resource):
		isLeaf = True

		def __init__(self, fel, nume=None):
			resource.Resource.__init__(self)
			self.fel = fel
			self.nume = nume

		def render(self, request):
			try:
				return _serveste(request, self.fel, self.nume, L, _m(M), NOT_DONE_YET, captura)
			except Exception as e:
				_jurnal("cererea: %s" % e)
				return _refuz(request, (500, _t("Eroare pe receptor."), None))

	class _Alege(resource.Resource):
		"""/api/statusinfo, /api/zap, /api/remotecontrol: compatible form for apps (Basic, without ?token=),
		route used so far for panel and scripts."""
		isLeaf = True

		def __init__(self, vechi, nou):
			resource.Resource.__init__(self)
			self.vechi = vechi
			self.nou = nou

		def render(self, request):
			if esteCerereAplicatie(request, L):
				return self.nou.render(request)
			return self.vechi.render(request)

	return {
		"web": _Ruta("web"),
		"picon": _Ruta("picon"),
		"file": _Ruta("file"),
		"grab": _Ruta("grab"),
		"api": dict((n, _Ruta("api", n)) for n in NUME_API_NOI),
		"alege": lambda nume, vechi: _Alege(vechi, _Ruta("api", nume)),
	}


# ---------------------------------------------------------------- settings (the screen on the TV and /settings)

def stareSetari(activ, afara=False):
	"""For GET /api/interface-web: the two settings and seen apps. Password for apps NO: it is hidden (dots) and is
	only given by POST /api/interface-web-secrets?what=password, at the "Show" button (plugin.py)."""
	return {"aplicatii": bool(activ), "aplicatii_afara": bool(afara), "aplicatii_vazute": vazute() if activ else []}


def seteaza(cheie, text, aplicatii, afara, salveaza, cod_acasa=False):
	"""POST /api/interface-web-set?apps=0|1 or ?aplicatii_afara=0|1 (`cheie`). `aplicatii` and `afara` are
	config.plugins.hdswebcontrol.apps and .aplicatii_afara, `salveaza` writes settings to disk. `cod_acasa`: the user set
	their password from the home network for the web interface (then apps require it even at home, the message says so)."""
	element = afara if cheie == "aplicatii_afara" else aplicatii
	if text not in ("0", "1"):
		if element is afara:
			return {"result": False, "message": _t("Se alege cu aplicatii_afara=0 sau 1.")}
		return {"result": False, "message": _t("Se alege cu aplicatii=0 sau 1.")}
	element.value = text == "1"
	element.save()
	salveaza()
	if element is afara:
		_jurnal("accesul aplicatiilor din afara casei: %s (din web)" % ("pornit" if element.value else "oprit"))
		if element.value:
			parola(creeaza=True)
			mesaj = _t("Salvat. Din afara casei, aplicațiile intră numai cu utilizatorul root și parola pentru "
				"aplicații (butonul Arată).")
		else:
			mesaj = _t("Salvat. Din afara casei, receptorul nu mai răspunde aplicațiilor.")
	else:
		_jurnal("aplicatiile de telefon: %s (din web)" % ("pornite" if element.value else "oprite"))
		if element.value and cod_acasa:
			mesaj = _t("Salvat. Ai pus parolă pentru interfața web, deci aplicațiile de telefon intră și de acasă cu "
				"utilizatorul root și parola ta.")
		elif element.value:
			mesaj = _t("Salvat. Aplicațiile de telefon din casă intră fără parolă: în aplicație scrii numai adresa "
				"receptorului.")
		else:
			mesaj = _t("Salvat. Aplicațiile de telefon nu mai primesc răspuns de la receptor.")
	rez = {"result": True, "message": mesaj}
	rez.update(stareSetari(aplicatii.value, afara.value))
	return rez


def parolaNouaWeb(activ, afara=False):
	"""POST /api/interface-web-set?parola_aplicatii_noua=1. The response does not have the new password (the "Show" button shows it)."""
	parolaNoua()
	rez = {"result": True, "message": _t("Parola nouă pentru aplicații e făcută. O vezi cu butonul Arată; scrie-o în "
		"aplicațiile pe care le folosești din afara casei.")}
	rez.update(stareSetari(activ, afara))
	return rez
