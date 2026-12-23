# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HbbTV application of the played channel, started on RED key, with OIPF/HbbTV objects in
the page.

RED in bar (Screens/InfoBar.py, action "hbbtvRosu" from HdsInfobarActions, data/keymap.xml) calls apasaRosu(bar):
  - channel has no application to start in AIT: returns 0, key proceeds as before (nothing new);
  - immediately after a zap, PMT has the AIT PID but the table is not read yet (ait_in_asteptare): RED is remembered
    and the decision above is taken when AIT arrives (_waitAit, at most ROSU_ASTEAPTA_AIT_MS); before, the key was
    lost with "Unused key", and the user had to press again;
  - timeshift started: a message, application does not start (in timeshift HbbTV stops, plan's decision C3);
  - application has DSM-CC carousel only (no HTTP address): carousel is read from signal, then browser starts at
    application's local address (see CAROUSEL below);
  - otherwise the web browser starts in HbbTV mode (Plugins/Extensions/HdsNavigator/lansator.py, MOD_HBBTV) with the
    full address of the application (HdsHbbtv.url_complet). An AUTOSTART application receives a RED (VK_RED), to
    move from its sign to the menu (with layer H3: only if its key mask has RED), once, only when ready: at
    ROSU_DUPA_ARATA_MS after Application.show() or, if it doesn't show itself, at ROSU_FARA_ARATA_MS after the first
    page (0.2.8: sent at 1 s after the first page was lost on slow applications, for example ProSieben and SAT.1, which
    requested a second press); with the application on screen, tracked (TRACKED RED below) and sent once more if lost;
  - recording (OPRESTE_LA_INREGISTRARE): a message, does not start; memory (with swap) below MEMORIE_ROSU_KB: starts anyway, with
    the announcement for the stick
(NAV10). Memory: while running, a check at VERIFICARE_MS: below MEMORIE_OPRIRE_KB (with swap) the application closes with a short
message. Application cache (DOSAR_CACHE, in memory) over CACHE_MAXIM_KB is cleared at the start of the next one (curata_cache).

WHAT WAS FIXED AFTER TRAVERSING ALL SATELLITES:
  - VK_RED sent by receiver that closes the application: if it requests closing (destroyApplication, window.close) at most
    INCHISA_DUPA_ROSU_S after it, it loads again once, without it (_resumeWithoutRed; REIA_FARA_ROSU);
  - closing message says what happened: "did not start" only without the first page, "closed" after it (with the
    reason), "closed itself, before showing" at destroyApplication without any showing; "did not show on screen"
    (TERMEN_ARATA_MS) no longer requests a second RED: applications without show() are usually background only.

TRACKED RED (VK_RED sent by receiver with layer, application on screen and readable screen, Medium.semn_ecran):
  - Some apps call show() before they are ready for RED: SUPER RTL shows its RED sign (bottom-right corner) 2-4 s
    after show() and ignores keys until then, so the user sees the sign and has to press RED a second time. Others
    (sixx and those from redbutton.de) draw nothing until RED, but are ready from show(), and ARD has its sign on
    screen right at show(). Therefore, VK_RED is sent at ROSU_DUPA_ARATA_MS, then the screen is monitored at
    ROSU_PAS_MS, as it was at the time of sending (urmare_rosu): with something
      on screen: a reaction is a changed screen; nothing changed in ROSU_REACTIE_MS -> another VK_RED;
      empty screen: a reaction is large content (ROSU_SEMN_MARE on screen: a menu, a portal); small content
                   (app sign, at least ROSU_DESEN_MINIM pixels) seen twice in a row -> another VK_RED, now that the
                   app has shown it is ready; nothing in ROSU_SEMN_MAXIM_MS -> another VK_RED (the app showed itself
                   before setting key listeners and missed the first VK_RED: measured on receiver, an app
                   responded only at the second press, 6 s and 9 s after the first); while nothing is drawn,
                   the key is sent again every ROSU_SEMN_MAXIM_MS, at most ROSU_GOL_REPETARI times (measured
                   on receiver: an app responds to the second key only 4-9 s after show(), until then the
                   key is lost); a new mask on an empty screen is not a reaction (an app sets its keys
                   ~2 s after VK_RED and draws nothing), it is only remembered: a new mask followed by a small
                   sign is the reaction (app bar), without another key;
    At any time, reactions are also a new page (launcher says INCARCARE: laIncarcare), another key mask with something
    on screen (ARD goes from 13 to 63 at RED), show, hide, destroy, app, channel, next, previous. Video/broadcast
    binding, window and a mask set again with the same value come on their own while the app is preparing, so they are
    not reactions. With something on screen, the second VK_RED is sent only once; any key sent to the app by the user
    stops the tracking;
  - Start key: apps that open with BLUE (HdsHbbtvAplicatii.tasta_pornire, "blue" list) receive
    VK_BLUE instead of VK_RED, with the same rules (mask, tracking, re-sending);
  - Screen: the page displayed on /dev/fb0 (while the app is on screen only the browser draws there, enigma2 has the
    lock), one row from SEMN_PAS and one pixel from SEMN_PAS per row (alpha > 0) and crc32 of the read rows
    (semn_ecran, like the web layer Plugins/Extensions/HdsWebControl/osd_strat.py; ~14 ms on Amiko Viper 4K V20);
  - Without a readable screen (emulator, test media without semn_ecran) everything is as before: a single VK_RED, untracked;
  - SLOW receiver (JavaScript on interpreter: ARM without NEON, ZGEMMA H8.2H Plus, or the fallback interpreter after JIT crashes,
    procesor_lent): ZDF receives the first VK_RED, but draws its bar only 8-15 s after it, and RED is a toggle on ZDF. VK_RED
    sent again at 8 s (or at the first small sign, which on H8 is the half-drawn bar) closed the bar: with two VK_REDs
    the screen remained empty (ZDF 3 out of 6, 27.11.2026). On the slow receiver: the small sign no longer triggers another
    VK_RED and the receiver does NOT send the key a second time: tracking stops after ROSU_SEMN_MAXIM_LENT_MS (empty screen) or
    ROSU_REACTIE_LENT_MS (with something on screen); on .129 the bar came even 9-16 s after VK_RED (27.11.2026).

COMPATIBILITY AND REASON (Components/HdsHbbtvAplicatii.py):
  - The HbbTV part of the User-Agent and localSystem come from Mediu.agent_pentru(address) (compatibility with apps in
    the list);
  - When the app did not start (no first page), closed itself before showing, or did not show within TERMEN_ARATA_MS,
    the message states the true reason when known (HdsHbbtvAplicatii.motiv): address lookup on a separate thread
    (Mediu.cercetare), waited at most MOTIV_ASTEPTARE_S, plus lists from the data file and encrypted channel;
    otherwise the previous message. The reason remains for web (ultima(), /api/browser) and in the browser
    error log. An environment without lookup (old tests) gives the previous message, immediately.

H3 LAYER (hds-hbbtv.js, placed by launcher in the page; "HDS-NAV HBBTV layer 1"): OIPF objects talk to this
controller via "HBBTV <command> ..." lines (Controlor.laHbbtv), and the controller replies with state parts
(app, channel, config, list, programs, keys: Navigator.hbbtvParte) and events (Navigator.hbbtvEv):
  - Application.show()/hide(): app starts HIDDEN (ETSI TS 102 796 ch. 6.2.2.4) and takes the screen only at
    show(); without show() within TERMEN_ARATA_MS after the first page a short message, and the app remains started,
    hidden (the next RED reaches it; until it shows once it only receives colors). hide(): launcher clears
    what it drew, enigma2 takes back fb0 (bar and menus work), app remains started;
  - Keyset.setValue: key mask; enigma2 sends the page ONLY keys from the mask (Table 12 of the standard,
    bits from OIPF DAE 7.2.5; without setValue: all supported, as in DAE), see fel_tasta;
  - video/broadcast: current channel (ccid with namespace, as a reference so it can be restored), EIT now/next,
    setChannel / nextChannel / prevChannel via zap in enigma2, stop / release (channel stopped and started again),
    setFullScreen and window position/size (only remembered here; the image is moved by the video window part);
  - createApplication: dvb://current.ait/<org>.<app> (an app from the channel's AIT) or http(s)
    (channel-independent app: channel stops, ch. 6.2.2.6); destroyApplication and window.close() = EXIT;
  - setChannel(null): app becomes channel-independent (channel stops).
Without layer (script file missing) everything works as in H2: app shows at the first page, all
app keys go to it.

WHILE THE APPLICATION IS RUNNING:
  - browser runs as non-root user UTILIZATOR (created by hds-navigator recipe), if it exists: launcher opens
    /dev/fb0 as root, then drops to it (--utilizator); its folders are created and assigned by Mediu.dosare;
  - channel remains running; browser draws on /dev/fb0 with transparent background (areas without content let the
    channel show through), with fbClass lock like the regular browser; remote control remains enigma2's (without
    eRCInput.lock and without EVIOCGRAB): a link on all keys (eActionMap, highest priority) splits them
      by fel_tasta: app keys in the mask (without layer: arrows, OK, colors, digits, BACK): sent to browser;
      receiver volume, MUTE, P+/P-, POWER: go further to enigma2 (P+/P- change channel, and the change made
                 by the user closes the app; volume bar is not seen while the app is on screen);
      close EXIT: app closes, channel remains, remote is free immediately (it wasn't grabbed); nothing
      rest (MENU, INFO, EPG ... outside the mask): no action while the app is on screen (enigma2 cannot draw over
                 it). While loading
    (until the first page and until show()) EXIT belongs to the app (it quits), and colors no longer reach
    enigma2 (tasta_la_incarcare: BLUE opened the extensions list and window closed the app): those in the
    mask go to the app after the first page, start key and the rest are kept; other keys go to enigma2 as
    before. While the app is hidden (hide()), keys in the mask reach it only when the bar (TV) is
    on screen, not a menu; EXIT closes it and also goes to enigma2.
  - closes itself on: channel change made by user (evStart / evEnd), standby, timeshift started, low
    memory, browser crash, a channel change requested by the app to a channel where the app is not
    signaled (AUTOSTART/PRESENT with the same org/app, ch. 6.2.2.2). After closing, a transparent full-screen
    window shows and hides, so enigma2 redraws its screen over what the page left; a channel stopped
    by the app starts again.

TRANSLATION ("Tradu HbbTV", Components/HdsTraducereTexte.py): at each start a new key (secrets); when the setting
is on, the "config" part sent on stdin (_trimite, after "HBBTV layer 1") also has "translation": {port, key} (port
0 when web interface is not listening), for the page script (hds-hbbtv.js). With hds-navigator 0.7.0 the
script requests translations through the launcher bridge: "HBBTV tradu <id> <base64>" line (launcher verified
id, signs and bitrate), response goes back as event {"ev": "traducere", "id", "result", "t" | "oprit"} (raspuns_traducere,
same as web interface), so it also works on https pages. With an older launcher the script requests translations
at HdsWebControl/traducere_hbbtv_web.py; there the key is verified (cheieTraducere). The command line (start
state) never has the key. A changed translation setting sends "config" again (on: texts are translated; off:
originals are put back).

VIDEO WINDOW: bound video/broadcast sends its position and size ("fereastra x y l i", CSS points of the
1280x720 page) and setFullScreen ("ecran-intreg"). While the app is on screen, the channel image moves into that
rectangle via /proc/stb/vmpeg/0/dst_left|top|width|height (hex, 720x576, like lib/gui/evideo.cpp) + dst_apply
(fereastra_vmpeg, scrie_fereastra_video; measured on receiver: driver keeps it even after zap). Full screen is
written as the full rectangle ECRAN_INTREG = 0/0/720/576 (YTV0412A, from AS435), not 0/0/0/0: on HiSilicon width
or height 0 means full screen (measured on test receiver), but on Broadcom 4K (Vu+ Solo4K, page movie on dvbvideosink) 0/0/0/0
leaves the movie at its size (720p small, top-left); 0/0/720/576 is the whole screen on all families (driver
coordinate system, same as evideo.cpp writes for a Pig window as big as the whole screen). Image returns MANDATORILY
to full screen on: app hide, release(), setChannel(null), a
hidden or too small object, any closing (EXIT, zap, crash, standby, memory, laOprit) and on enigma2 start, if it
remained small after an interface crash (starts -> video_intreg_la_pornire).

MAIN HbbTV SETTING (config.plugins.hdsnavigator.hbbtv, 0.2.8, ON by default since 0.7.3; user can turn it off
completely if they feel it slows down the receiver): off, RED and Portal start nothing
(rosu() returns 0), autostart does not happen, an opened app closes immediately (laSetareaHbbtv), red sign does not
show (HdsHbbtv.arata_semn) and kernel no longer requests AIT filter (lib/service/servicedvb.cpp, at next zap).

AUTOSTART (setting config.plugins.hdsnavigator.hbbtv_autostart, "HbbTV app autostart",
off by default; channel listening starts it(session), from mytest.py):
  - with setting on, at the AIT of the played channel the AUTOSTART app (with HTTP address) starts automatically,
    HIDDEN (ETSI TS 102 796 ch. 6.2.2.4): no "starting" window, no keys (remote remains entirely enigma2's), page
    made invisible to WebKit ("visible 0": does not draw), show() remembered. RED shows it immediately (and sends it
    VK_RED, if its mask has RED); from there it is like an app started by the user;
  - zap made by user: app bound to channel remains started (hidden) until the new channel's AIT comes and remains only
    if it is signaled there (same org_id and app_id, AUTOSTART or PRESENT); otherwise it closes, and the new
    channel's AUTOSTART app starts hidden; on a channel without HbbTV nothing remains;
  - guard: does not start and stops (no message while invisible) in standby, in timeshift, while a recording is running
    (OPRESTE_LA_INREGISTRARE) or with MemAvailable below MEMORIE_AUTOSTART_KB (start) / MEMORIE_FUNDAL_KB (while
    invisible); after a crash or guard stop it is not tried again on the same channel until the next zap;
  - RED pressed by user when guard stops start: a clear message (recording, memory, timeshift);
  - regular browser, cam interface and "Delete HbbTV data" take the place of a hidden app (yields: stop
    immediately), not refused;
  - with setting off everything is as in H3 (start only at RED, close at zap).

CAROUSEL (apps that come only through the channel's DSM-CC carousel, Components/HdsCaruselServer.py): at RED,
after the same guard (recording, memory), Mediu.carusel gives the carousel session (reader on TV demux, only section
filters, and local HTTP server, only on 127.0.0.1). While loading, a small window says the app is loading
from satellite, with parts arrived; EXIT quits, a zap stops it. At CARUSEL_PAS_MS, _verificaCarusel
looks at state: start file (initial path from AIT) on disk and entire carousel (or TERMEN_CARUSEL_S passed)
-> browser starts at local address, and page receives "carousel" in config (hds-hbbtv.js rewrites
dvb:// carousel addresses towards server); otherwise a message: track without data (encrypted or no signal), weak
signal, carousel too large, no start file, carousel on another service (CARUSEL). While the app runs, the
reader keeps the carousel up to date; at any closing (laOprit), at zap and at quit, reader and server stop and folder
is deleted (also on enigma2 start, starts). A carousel app does not remain after a zap (not even after one requested
by it), autostart does not start it, and a crashed start is not researched on the internet.

The top part (hotarare_rosu, ait_in_asteptare, fel_tasta, taste_din_masca, canal_hbbtv, programe_hbbtv, config_hbbtv, adresa_dvb,
fereastra_valida, fereastra_vmpeg, text_mesaj, text_carusel, semn_ecran, urmare_rosu) does not import enigma2, and Controller receives
everything through an Environment, so it is tested on PC (test_hbbtv_h2.py, test_hbbtv_h3.py, test_hbbtv_h4_h6.py,
test_hbbtv_rosu_auto.py)."""

from __future__ import absolute_import

import json
import os
from Components.HdsResursePC import pePC
import re
import secrets
import shutil
import sys
import time
import zlib
from threading import Lock

PORNESTE, NIMIC, TIMESHIFT, CARUSEL, FARA_ADRESA = "porneste", "nimic", "timeshift", "carusel", "fara_adresa"
APLICATIE, RECEPTOR, INCHIDE = "aplicatie", "receptor", "inchide"

# key codes (linux/input-event-codes.h), as provided by enigma2 to eActionMap bindings
KEY_1, KEY_0, KEY_ENTER = 2, 11, 28
KEY_UP, KEY_PAGEUP, KEY_LEFT, KEY_RIGHT, KEY_DOWN, KEY_PAGEDOWN = 103, 104, 105, 106, 108, 109
KEY_MUTE, KEY_VOLUMEDOWN, KEY_VOLUMEUP, KEY_POWER = 113, 114, 115, 116
KEY_PAUSE, KEY_STOP, KEY_PLAYPAUSE, KEY_REWIND, KEY_PLAY, KEY_FASTFORWARD = 119, 128, 164, 168, 207, 208
KEY_BACK, KEY_EXIT, KEY_OK, KEY_SELECT, KEY_INFO = 158, 174, 352, 353, 358
KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE = 398, 399, 400, 401
KEY_CHANNELUP, KEY_CHANNELDOWN, KEY_NEXT, KEY_PREVIOUS = 402, 403, 407, 412

TASTE_APLICATIE = frozenset([KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_OK, KEY_ENTER, KEY_SELECT, KEY_RED, KEY_GREEN,
	KEY_YELLOW, KEY_BLUE, KEY_BACK] + list(range(KEY_1, KEY_0 + 1)))
TASTE_RECEPTOR = frozenset([KEY_MUTE, KEY_VOLUMEDOWN, KEY_VOLUMEUP, KEY_POWER, KEY_CHANNELUP, KEY_CHANNELDOWN])
TASTE_CULORI = frozenset([KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE])

# Keyset (OIPF DAE 7.2.5.1): mask bits and remote control keys for each. ALPHA (0x200) has no remote
# keys, OTHER (0x400) is not in HbbTV 1.5 (appendix A): the largest mask is 0x1FF.
MASCA_RED, MASCA_GREEN, MASCA_YELLOW, MASCA_BLUE = 0x1, 0x2, 0x4, 0x8
MASCA_NAVIGATION, MASCA_VCR, MASCA_SCROLL, MASCA_INFO, MASCA_NUMERIC = 0x10, 0x20, 0x40, 0x80, 0x100
MASCA_MAXIM = 0x1FF
TASTE_PE_BIT = {
	MASCA_RED: (KEY_RED,),
	MASCA_GREEN: (KEY_GREEN,),
	MASCA_YELLOW: (KEY_YELLOW,),
	MASCA_BLUE: (KEY_BLUE,),
	# VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, VK_ENTER, VK_BACK
	MASCA_NAVIGATION: (KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_OK, KEY_ENTER, KEY_SELECT, KEY_BACK),
	# VK_PLAY, VK_PAUSE, VK_STOP, VK_NEXT, VK_PREV, VK_FAST_FWD, VK_REWIND, VK_PLAY_PAUSE
	MASCA_VCR: (KEY_PLAY, KEY_PAUSE, KEY_STOP, KEY_NEXT, KEY_PREVIOUS, KEY_FASTFORWARD, KEY_REWIND, KEY_PLAYPAUSE),
	MASCA_SCROLL: (KEY_PAGEUP, KEY_PAGEDOWN),
	MASCA_INFO: (KEY_INFO,),
	MASCA_NUMERIC: tuple(range(KEY_1, KEY_0 + 1)),
}

# enigma2 flags (press, release, repeat) -> evdev value sent to the browser; long press and ASCII are not sent
VALOARE_TASTA = {0: 1, 1: 0, 2: 2}
PRIORITATE_TASTE = -0x7FFFFFFF

VERIFICARE_MS = 2000
MEMORIE_OPRIRE_KB = 50 * 1024
EXIT_TINUT_S = 1.5          # EXIT held this long closes the application, whatever it does with Back
ROSU_DUPA_MS = 1000         # without layer (H2): VK_RED right after the application is on
# screen AUTOSTART with layer: VK_RED only when the application is ready, i.e., at ROSU_DUPA_ARATA_MS after Application.show()
# (ARD and ZDF call show() after reading their configuration and setting their Keyset; an earlier VK_RED is lost, measured
# on the receiver with ProSieben and SAT.1), or, if the application waits for RED to show itself, at ROSU_FARA_ARATA_MS after
# the first page. Once only: ARD toggles hidden/shown on every RED.
ROSU_DUPA_ARATA_MS = 500
ROSU_FARA_ARATA_MS = 6000
# RED pressed immediately after a zap, while the channel PMT has the AIT PID, but the AIT table is not yet read (ait_in_asteptare):
# the key is remembered and the application starts when the AIT arrives, looking at ROSU_AIT_PAS_MS, at most ROSU_ASTEAPTA_AIT_MS
# (measured on Octagon SF8008: AIT arrives ~2 s after zap; RED pressed at 1 s gave "Unused key" and nothing). If the AIT does
# not arrive, the key is no longer remembered on that channel (proceeds as before) until its AIT is read once; with another
# window opened in the meantime over the bar (MENU, OK...), the remembered key is dropped.
ROSU_ASTEAPTA_AIT_MS = 4000
ROSU_AIT_PAS_MS = 250
# Some applications open directly in full screen and treat RED as "close" (Anixe LinearToVOD: Anixe+ showed itself
# and closed itself on the RED above). If the application closes itself (destroyApplication, window.close) at most
# INCHISA_DUPA_ROSU_S after VK_RED sent by the receiver, it is loaded again, once only, without it.
REIA_FARA_ROSU = True
INCHISA_DUPA_ROSU_S = 3
# tracked RED (see above): measured on the receiver, SUPER RTL sign = 272 pixels out of 32400 (0.8%), ARD sign 11%,
# ARD Startleiste, SUPER RTL guide, and sixx portal 72-100%
ROSU_PAS_MS = 250            # how often the screen is read after VK_RED sent by the receiver
ROSU_DESEN_MINIM = 20        # opaque pixels (from the sample) from which "something is" on the screen
ROSU_SEMN_MARE = 0.25        # from this much of the screen onwards, an open menu is present (a reaction), not the RED sign
ROSU_REACTIE_MS = 2500       # the screen had something: unchanged this long after VK_RED -> another VK_RED
ROSU_SEMN_MAXIM_MS = 8000    # the screen was empty: how long to wait for the application sign, then another
# VK_RED empty screen and nothing drawn: how many more times the start key is sent, at every ROSU_SEMN_MAXIM_MS (measured on
# receiver: an application responds to the second key only 4-9 s after show(); with three repeats the key is sent up to ~25 s)
ROSU_GOL_REPETARI = 3
# slow receiver (procesor_lent): ZDF drew the bar 2-15 s after the first VK_RED on ZGEMMA H8.2H Plus (27.11.2026)
ROSU_SEMN_MAXIM_LENT_MS = 25000
ROSU_REACTIE_LENT_MS = 12000
CPUINFO = "/proc/cpuinfo"
FISIER_JIT_CADERI = "/etc/enigma2/hds-navigator-jit-cazut"
SEMN_PAS = 8                 # semn_ecran: one row out of this many and one pixel out of this many per row
CURAT_MS = 150
TERMEN_ARATA_MS = 10000      # from the first page to Application.show()
TERMEN_ZAP_S = 8             # after a zap requested by the application: until the new channel's AIT
IGNORA_ZAP_S = 3             # channel events after a stop/start/zap requested by the application do not close it
DISTRUGE_DUPA_APLICATIE_S = 5  # destroyApplication() of the old document, immediately after accepted createApplication()
LISTA_MAXIM = 500            # channels of the current bouquet given to the page (ChannelConfig.channelList)

# autostart and its guard
AUTOMAT_DUPA_MS = 1500       # after channel AIT (or close): autostart check closes given
# by the channel, after which an autostarted application (unseen) can start again
INCHIDERI_DE_CANAL = ("canalul schimbat", "nesemnalata in canalul nou", "fara AIT in canalul nou",
	"nesemnalata in canalul cerut de ea", "fara AIT in canalul cerut de ea")
MEMORIE_AUTOSTART_KB = 250 * 1024   # autostart only with this much free memory (an application takes ~110-200 MB)
MEMORIE_FUNDAL_KB = 120 * 1024      # unseen application stops below this (frees memory, before MEMORIE_OPRIRE_KB)
MEMORIE_ROSU_KB = 150 * 1024        # RED pressed by user: below this (with swap) it starts anyway, with the notification
# for the NAV10 stick (0.8.0, weak receivers): RED and the carousel no longer refuse due to low memory;
# the threshold is calculated including swap (Mediu.memorie_memorie_cu_swap_kb) and below it the user is informed once that a
# stick provides swap memory (lansator.anuntaMemoriePutina). The guard for the visible application (MEMORIE_OPRIRE_KB) also counts
# swap: with swap on a stick it no longer closes at 50 MB of real memory, but only when swap is also exhausted. Autostart
# (MEMORIE_AUTOSTART_KB) and unseen application (MEMORIE_FUNDAL_KB) remain on real memory: on a 334 MB receiver an application starting
# alone on every channel would fill the swap while the user watches TV.
OPRESTE_LA_INREGISTRARE = True      # while an HbbTV recording is running, NAV10 does not start and
# stops: launcher reasons when hds-navigator is missing (Solo SE on NAND): their direct message, without investigation
MOTIVE_NAVIGATOR_LIPSA = ("lipsa", "se-instaleaza")

# DSM-CC carousel (applications via carousel only)
TERMEN_CARUSEL_S = 30        # from RED: how long to wait for the complete carousel (then starts with what is available, if it has startup)
CARUSEL_PAS_MS = 400         # carousel check while loading
ADRESA_LOCALA = "http://127.0.0.1:"   # local carousel server addresses

# video window (HbbTV application coordinates and decoder 0 nodes)
VIDEO_LATIME_CSS, VIDEO_INALTIME_CSS = 1280, 720
VIDEO_MINIM_CSS = 32         # a smaller rectangle (or hidden, 0x0) = full screen image
VMPEG = "/proc/stb/vmpeg/0"
# When closing an application with a video window: after the channel image has been placed in full screen, the browser clears
# its layer only after this many ms. The decoder changes the window to a subsequent image (at 50 frames per second, 20 ms
# each), and the cleared layer is seen immediately; without waiting, the small image could remain visible for a frame or two.
INCHIDERE_ASTEAPTA_MS = 60

# application movies (A/V object, OIPF DAE 7.14): playState states and error codes of the object
AV_OPRIT, AV_REDA, AV_PAUZA, AV_CONECTARE, AV_ASTEAPTA, AV_GATA, AV_EROARE = 0, 1, 2, 3, 4, 5, 6
AV_ACTIV = (AV_REDA, AV_PAUZA, AV_CONECTARE, AV_ASTEAPTA)
AV_E_FORMAT, AV_E_LEGATURA, AV_E_NESTIUTA, AV_E_RESURSE = 0, 1, 2, 3
# received movie types (type attribute of the object); receiver player (service 4097) plays all of them
AV_TIPURI = frozenset(["video/mp4", "audio/mp4", "video/mpeg", "audio/mpeg", "audio/mp3", "application/dash+xml",
	"application/vnd.apple.mpegurl", "application/x-mpegurl"])
AV_TIP_SERVICIU = 4097
# HBB0612A (AS555, missile, SF8008): the flag in data[7] of the reference that requests the receiver player (servicemp3,
# with board decoder; lib/service/hdssoftwarevideomode.h HDS_NATIVE_PLAYER). With ServiceApp set to "replace servicemp3",
# service 4097 belongs to ServiceApp, which does not seek in a live DASH (Restart from RaiPlay started from the live
# edge); user choice remains for IPTV channels, application movies always run on the receiver player.
AV_PLAYER_NATIV = 0x48445355
AV_ADRESA_MAXIM = 2048
AV_PAS_MS = 500              # how often player position and state are read while the movie is playing
AV_POZITIE_PAS_MS = 1000     # position sent to the page at most once per this interval (a new state is sent immediately)
AV_TERMEN_CONECTARE_S = 30   # movie that did not start within this interval: error "cannot
# connect" Temporarily refused seek remains until received by the player, at most AV_TERMEN_CONECTARE_S.
# After acceptance it is not repeated: native player already keeps the jump up to
# preroll. highest position requested by page: live DASH counts from availabilityStartTime (Rai: ~2.8 billion ms,
# above 2^31); GStreamer receives 64-bit signed ns (AS404). Track indices remain below 2^31.
AV_CAUTA_MAXIM_MS = 9223372036854
AV_BLOCAT_S = 2              # AS191: started movie transitions to buffering (4) only when position stands still this long
AV_BUFER_GATA = 100          # buffer percentage from which the movie resumes playback (evBuffering)
AV_PISTE_MAXIM = 16

UTILIZATOR = "hdsnav"
DOSAR_ACASA = "/var/lib/hds-navigator"
DOSAR_DATE = "/var/lib/hds-navigator/hbbtv"
DOSAR_CACHE = "/tmp/hds-hbbtv-cache"
# WebKit application cache resides in /tmp (tmpfs, i.e., in receiver memory) and grows with each application (82
# MB after ~400 applications during satellite scanning on receiver): upon application startup, above this it is cleared
CACHE_MAXIM_KB = 32 * 1024
# HBQ0312A (PRB0212C, ZGEMMA H8.2H SE: a Rai 1 session of ~4 minutes left 4.9 MB in DOSAR_DATE, on flash, of which 3.8 MB
# was local storage WAL): application data has a ceiling. At application startup, only with the data owner stopped (no process
# with `--date DOSAR_DATE` in command line), on the worker: large WALs are checkpointed into their databases (SQLite
# checkpoint, nothing deleted); above the ceiling, on the UI, after re-verifying the browser, the largest entries are
# detached atomically (rename) and deleted in the background. Cookies always remain (connections and application consents).
DATE_MAXIM_KB = 8 * 1024
DATE_MINIM_KB = 1024
DATE_PARTE_DIN_LIBER = 10          # the ceiling does not exceed one tenth of the partition free space (small flash)
WAL_MAXIM_KB = 256                 # larger WALs are checkpointed into the database at the next startup
DATE_NUMAR_MAXIM = 20000           # at most this many counted files (lstat, without following symlinks)
DATE_PASTRATE = ("cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm", "cookies.sqlite-journal")
PRODUCATOR = "HD Satelit"


def N_(text):
	return text


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


TEXTE = {
	TIMESHIFT: N_("Aplicațiile HbbTV nu pornesc cât timeshift-ul e pornit."),
	CARUSEL: N_("Aplicația HbbTV a acestui canal vine din semnalul altui canal și receptorul nu o poate încărca de aici."),
	# DSM-CC carousel: loading duration (small window) and why it did not start
	"carusel-incarca": N_("HbbTV: se încarcă aplicația din satelit..."),
	"carusel-progres": N_("HbbTV: se încarcă aplicația din satelit (%(gata)d din %(toate)d părți)..."),
	"carusel-criptat": N_("Aplicația HbbTV a acestui canal nu vine din satelit: pista ei e criptată sau semnalul lipsește."),
	"carusel-semnal": N_("Aplicația HbbTV a acestui canal nu s-a încărcat întreagă din satelit: semnalul e prea slab."),
	"carusel-prea-mare": N_("Aplicația HbbTV a acestui canal e prea mare pentru memoria receptorului."),
	"carusel-fara-pornire": N_("Aplicația HbbTV din satelit nu are pagina de pornire anunțată de canal."),
	"carusel-eroare": N_("Aplicația HbbTV din satelit nu se poate citi acum din semnalul canalului."),
	FARA_ADRESA: N_("Aplicația HbbTV a acestui canal nu are o adresă pe internet."),
	"memorie-oprire": N_("Memoria liberă a receptorului a scăzut, așa că aplicația HbbTV s-a închis."),
	"drm-refuzat": N_("Programul cere un sistem DRM pe care această cale de redare nu îl are încă. Apasă EXIT ca să revii la canal. Lucrez la redarea protejată în imagine. :)"),
	# HBL1 (Lanus, TRIS on DVB-T): PMT announces AIT, but nothing arrives on its PID within ROSU_ASTEAPTA_AIT_MS
	"ait-lipsa": N_("Canalul anunță o aplicație HbbTV, dar nu o trimite în semnal, așa că nu are ce porni. Nu e de la receptorul tău."),
	# HBL1 (Lanus, Video Regione): movie started by application crashed before the first frame (in page, application remains open)
	"film-sursa": N_("Filmul aplicației nu a pornit: fluxul lui nu vine de la serverul postului (poate lipsește acum la post). Încearcă mai târziu."),
	"film-format": N_("Filmul aplicației nu a pornit: receptorul nu poate reda formatul lui."),
	"film-nepornit": N_("Filmul aplicației nu a pornit: nu a venit nicio imagine. Încearcă mai târziu."),
	# AS136: decoder belongs to page movie, but image has not arrived yet (may take up to half a minute)
	"film-incarca": N_("Se încarcă filmul, poate dura până la jumătate de minut..."),
	"nu-a-pornit": N_("Aplicația HbbTV nu a pornit."),
	# application had started (first page had arrived, usually also visible) and browser stopped after: not "did not start"
	"s-a-inchis": N_("Aplicația HbbTV s-a închis."),
	# destroyApplication or window.close() before first show (Anixe, Aristo TV on 19.2E)
	"s-a-inchis-singura": N_("Aplicația HbbTV a canalului s-a închis singură, înainte să se arate."),
	"ocupat": N_("Navigatorul web e deschis. Închide-l, apoi apasă din nou ROȘU."),
	# scanning all satellites (51 channels): applications that do not call show() are usually background-only (audience
	# measurement) or blank pages on the station; second RED does not show them
	"nu-s-a-aratat": N_("Aplicația HbbTV a canalului nu s-a arătat pe ecran. Unele aplicații lucrează numai în fundal, fără nimic de arătat."),
	# auto-start watchdog
	"inregistrare": N_("Aplicațiile HbbTV nu pornesc cât rulează o înregistrare."),
	"inregistrare-oprire": N_("A început o înregistrare, așa că aplicația HbbTV s-a închis."),
	"memorie-pornire": N_("Memoria liberă a receptorului nu ajunge acum pentru aplicația HbbTV."),
	# reason (Components/HdsHbbtvAplicatii.motiv), "motiv-" + code
	"motiv-audienta": N_("Aplicația HbbTV a acestui canal e folosită numai pentru măsurarea audienței și nu are nimic de arătat pe ecran."),
	"motiv-pagina-goala": N_("Aplicația HbbTV a acestui canal e o pagină goală: postul nu a pus nimic în ea."),
	"motiv-pagina-mutata": N_("Aplicația HbbTV a acestui canal nu mai este la adresa anunțată de post: pagina a fost mutată sau ștearsă."),
	"motiv-adresa-inexistenta": N_("Adresa aplicației HbbTV a acestui canal nu mai există pe internet."),
	"motiv-fara-internet": N_("Receptorul nu are acces la internet, iar aplicațiile HbbTV vin de pe internet."),
	"motiv-numai-televizoare": N_("Aplicația HbbTV a acestui canal se deschide numai pe anumite televizoare și nu a primit receptorul."),
	"motiv-albastru": N_("Aplicația HbbTV a acestui canal pornește cu tasta ALBASTRU. Apasă ALBASTRU."),
	"motiv-consimtamant": N_("Aplicația HbbTV a acestui canal începe cu o întrebare de consimțământ care nu se vede pe ecran. De obicei trece singură în jumătate de minut."),
	"motiv-criptat": N_("Canalul e criptat și receptorul nu îl poate decripta acum, iar aplicația lui HbbTV nu s-a deschis."),
	"motiv-certificat-expirat": N_("Certificatul de securitate al aplicației HbbTV a acestui canal a expirat, deci pagina nu se poate deschide în siguranță. Postul trebuie să îl reînnoiască; televizoarele o refuză la fel."),
	"motiv-certificat": N_("Certificatul de securitate al aplicației HbbTV a acestui canal nu este valid, deci pagina nu se poate deschide în siguranță. Postul trebuie să îl repare."),
}

# how long reason investigation waits (on its thread); then what is known is shown, and the rest goes to web only
MOTIV_ASTEPTARE_S = 4.0
MOTIV_TOTAL_S = 25.0
MOTIV_PAS_MS = 250


def _jurnal(text):
	print("[HdsHbbtvPornire] %s" % text)


def hotarare_rosu(rez, timeshift=False):
	"""What RED does on the played channel, after HdsHbbtv.rezumat(): (PORNESTE, address), (NIMIC, "") when there
	is no application to start (RED stays as it was), (TIMESHIFT, ""), (CARUSEL, "") when the application comes only via
	carousel (or has a dvb:// address: Controller.rosu then starts the carousel, if on this service), (FARA_ADRESA, "")."""
	if not rez or rez.get("are_hbbtv") is not True or rez.get("aleasa") is None:
		return NIMIC, ""
	if timeshift:
		return TIMESHIFT, ""
	url = rez.get("url") or ""
	if rez.get("numai_carusel") or url.lower().startswith("dvb:"):
		return CARUSEL, ""
	if not url.lower().startswith(("http://", "https://")):
		return FARA_ADRESA, ""
	return PORNESTE, url


def ait_in_asteptare(rez):
	"""PMT of played channel has AIT PID, but AIT table is not read yet (HdsHbbtv summary with are_hbbtv None and
	pid > 0): RED pressed now is remembered until AIT arrives (Controller.rosu). Without PID (an internet stream,
	unread PMT) or without AIT in PMT (pid 0): False, key proceeds as before."""
	if not rez or rez.get("are_hbbtv") is not None:
		return False
	return _intreg(rez.get("pid"), -1) > 0


def taste_din_masca(masca):
	"""Remote control keys (evdev codes) that the Keyset mask gives to the application."""
	rez = set()
	for bit, taste in TASTE_PE_BIT.items():
		if masca & bit:
			rez.update(taste)
	return frozenset(rez)


def fel_tasta(cod, aratat, masca=None, ascunsa=False):
	"""Where a key goes while the application is open: APLICATIE, RECEPTOR, INCHIDE or NIMIC (see header). mask
	None (without H3 layer): application keys from H2 (TASTE_APLICATIE); otherwise only keys from the mask. shown:
	application is on screen; hidden: application runs hidden (after hide()): keys in the mask go to it, the rest
	to enigma2. While loading (neither shown nor hidden) only EXIT belongs to the application."""
	if cod == KEY_EXIT:
		return INCHIDE
	if cod in TASTE_RECEPTOR:
		return RECEPTOR
	if masca is None:
		if not aratat:
			return RECEPTOR
		return APLICATIE if cod in TASTE_APLICATIE else NIMIC
	if cod in taste_din_masca(masca):
		return APLICATIE if (aratat or ascunsa) else RECEPTOR
	return NIMIC if aratat else RECEPTOR


def cod_inapoi(cod, aratat, masca=None, inapoi=True):
	"""Visible application receives the same Back for EXIT and Back.
	Without a claimed navigation key, returning belongs to the receiver.
	Application claiming it requests its own exit via destroyApplication.
	"""
	if not aratat or cod not in (KEY_EXIT, KEY_BACK):
		return cod
	if cod == KEY_EXIT and not inapoi:
		return KEY_EXIT
	return KEY_BACK if masca is None or KEY_BACK in taste_din_masca(masca) else KEY_EXIT


def tasta_la_incarcare(cod, masca=None, pornita=False, tasta_pornire=KEY_RED):
	"""A colored key pressed while an application started by the user is loading (from RED to show() or until
	TERMEN_ARATA_MS): None for other keys (proceeds according to fel_tasta); APLICATIE when the first page has arrived
	and its mask has it; NIMIC otherwise: key is held, no longer reaches enigma2. Measured on receiver: BLUE pressed in
	the first few seconds opened the extensions list, and the window opened over the bar closed the application. Start
	key (RED or BLUE) is always held: receiver sends it itself when the application is ready (see TRACKED RED)."""
	if cod not in TASTE_CULORI:
		return None
	if cod != tasta_pornire and pornita and masca is not None and cod in taste_din_masca(masca):
		return APLICATIE
	return NIMIC


def text_mesaj(fel, traducere=None):
	t = traducere or (lambda s: s)
	return t(TEXTE[fel]) if fel in TEXTE else ""


def text_carusel(gata, toate, traducere=None):
	"""Small window while application is loading from carousel: parts (modules) received out of total, when total is known,
	then "EXIT: cancel"."""
	t = traducere or (lambda s: s)
	x = t(TEXTE["carusel-incarca"])
	if isinstance(toate, int) and toate > 0 and isinstance(gata, int):
		valori = {"gata": min(max(gata, 0), toate), "toate": toate}
		try:
			x = t(TEXTE["carusel-progres"]) % valori
		except (TypeError, ValueError, KeyError):
			x = TEXTE["carusel-progres"] % valori
	return x + "\n" + t("EXIT: renunță")


def text_motiv(fel, cod, baza="", traducere=None, text=None):
	"""Message with reason: type "did-not-show" = only reason (or text so far); "did-not-start" and
	"closed-itself" = their phrase, then reason (or `baza`, browser error text, already translated). `text`: reason text
	given already translated (receiver clock, from Components/HdsCeasHttps), instead of the one in TEXTS."""
	t = traducere or (lambda s: s)
	motiv = text or (text_mesaj("motiv-" + cod, t) if cod else "")
	if fel == "nu-s-a-aratat":
		return motiv or text_mesaj(fel, t)
	inceput = text_mesaj(fel, t)
	rest = motiv or baza
	return inceput + ("\n\n" + rest if rest else "")


# ---------------------------------------------------------------- page state (clean, without enigma2)

# OIPF DAE 7.13.11.1: Channel.idType and channelType
ID_DVB_C, ID_DVB_S, ID_DVB_T = 10, 11, 12
TYPE_TV, TYPE_RADIO = 0, 1
TIPURI_RADIO = frozenset([0x02, 0x0A])
TIPURI_HD = frozenset([0x11, 0x19, 0x1F, 0x20])
ID_DVB_EVENT = 1

LIMBA_3 = {"ro": "ron", "en": "eng", "de": "deu", "fr": "fra", "it": "ita", "es": "spa", "pt": "por", "hu": "hun",
	"cs": "ces", "pl": "pol", "nl": "nld", "ru": "rus", "tr": "tur", "bg": "bul", "el": "ell", "uk": "ukr", "sk": "slk",
	"sr": "srp", "hr": "hrv", "sl": "slv", "sv": "swe", "da": "dan", "fi": "fin", "no": "nor", "ar": "ara",
	"ca": "cat", "et": "est", "fy": "fry", "is": "isl", "lt": "lit", "lv": "lav"}
TARA_3 = {"RO": "ROU", "MD": "MDA", "DE": "DEU", "AT": "AUT", "CH": "CHE", "GB": "GBR", "IE": "IRL", "FR": "FRA",
	"BE": "BEL", "IT": "ITA", "ES": "ESP", "PT": "PRT", "HU": "HUN", "CZ": "CZE", "SK": "SVK", "PL": "POL", "NL": "NLD",
	"RU": "RUS", "TR": "TUR", "BG": "BGR", "GR": "GRC", "UA": "UKR", "US": "USA",
	"RS": "SRB", "HR": "HRV", "SI": "SVN", "SE": "SWE", "DK": "DNK", "FI": "FIN", "NO": "NOR", "EE": "EST", "LT": "LTU",
	"LV": "LVA", "IS": "ISL", "AD": "AND", "AE": "ARE"}
# Country by menu language, when language does not come with a known country (in TARA_3), for all image languages (po/). Country is the
# one from Components/Language.py (ar_AE, ca_AD), except Serbian (there YU, country that no longer exists: Serbia) and Frisian (x-FY:
# Netherlands). A missing language here would give HbbTV pages Romania as country.
TARA_LIMBII = {"ro": "RO", "en": "GB", "de": "DE", "fr": "FR", "it": "IT", "es": "ES", "pt": "PT", "hu": "HU",
	"cs": "CZ", "pl": "PL", "nl": "NL", "ru": "RU", "tr": "TR",
	"bg": "BG", "el": "GR", "uk": "UA", "sk": "SK", "sr": "RS", "hr": "HR", "sl": "SI", "sv": "SE", "da": "DK",
	"fi": "FI", "no": "NO", "et": "EE", "lt": "LT", "lv": "LV", "is": "IS", "ca": "AD", "fy": "NL", "ar": "AE"}


def parte_ref(ref):
	"""Reference of a DVB channel ("1:0:19:283D:3FB:1:C00000:0:0:0:") -> {"tip", "sid", "tsid", "onid", "ns"}, or
	None for anything else (folders, markers, network streams, files)."""
	p = (ref or "").split(":")
	if len(p) < 10 or p[0] != "1":
		return None
	try:
		v = [int(x or "0", 16) for x in p[1:7]]
	except ValueError:
		return None
	steaguri, tip, sid, tsid, onid, ns = v
	if steaguri & (0x07 | 0x40 | 0x80) or not sid or (len(p) > 10 and p[10]):
		return None
	return {"tip": tip, "sid": sid, "tsid": tsid, "onid": onid, "ns": ns}


def ccid_ref(ref):
	"""ccid of a channel (Channel.ccid): namespace, onid, tsid, sid in hex, so reference can be reconstructed."""
	r = parte_ref(ref)
	return "ccid:%x.%x.%x.%x" % (r["ns"], r["onid"], r["tsid"], r["sid"]) if r else None


def canal_hbbtv(ref, nume="", numar=None):
	"""Channel for the page (Channel properties in OIPF DAE 7.13.11), or None for non-DVB channel."""
	r = parte_ref(ref)
	if r is None:
		return None
	sus = r["ns"] >> 16
	c = {"channelType": TYPE_RADIO if r["tip"] in TIPURI_RADIO else TYPE_TV,
		"idType": ID_DVB_C if sus == 0xFFFF else ID_DVB_T if sus == 0xEEEE else ID_DVB_S,
		"ccid": ccid_ref(ref), "onid": r["onid"], "tsid": r["tsid"], "sid": r["sid"],
		"name": str(nume or "")[:80], "isHD": r["tip"] in TIPURI_HD}
	if isinstance(numar, int) and numar > 0:
		c["majorChannel"] = numar
	return c


def programe_hbbtv(evenimente, ref):
	"""EIT now/next (dictionaries {"nume", "scurt", "lung", "inceput", "durata", "id", "varsta"}) -> Programme
	(OIPF DAE 7.16.2: programmeIDType ID_DVB_EVENT, programmeID = dvb://onid.tsid.sid;event in hex)."""
	r = parte_ref(ref)
	rez = []
	for e in evenimente or ():
		if not isinstance(e, dict) or not e.get("nume"):
			continue
		p = {"name": str(e.get("nume"))[:200], "description": str(e.get("scurt") or "")[:500],
			"longDescription": str(e.get("lung") or "")[:2000], "programmeIDType": ID_DVB_EVENT,
			"channelID": ccid_ref(ref), "varsta": e.get("varsta") if isinstance(e.get("varsta"), int) else 0}
		for k, d in (("inceput", "startTime"), ("durata", "duration")):
			if isinstance(e.get(k), int):
				p[d] = e[k]
		if r is not None and isinstance(e.get("id"), int):
			p["programmeID"] = "dvb://%x.%x.%x;%x" % (r["onid"], r["tsid"], r["sid"], e["id"])
		rez.append(p)
	return rez[:2]


def limbi_preferate(preferinte, limba3):
	"""Sound/subtitle preferences (Components/HdsPisteLimbi: ISO 639-2 codes, "receptor", "canal", "nimic")
	-> "ron,eng" (OIPF DAE 7.3.2: comma-separated list of ISO 639-2 codes)."""
	rez = []
	for p in preferinte or ():
		cod = limba3 if p == "receptor" else p
		if isinstance(cod, str) and re.match(r"^[a-z]{3}$", cod) and cod not in rez:
			rez.append(cod)
	return ",".join(rez)


def config_hbbtv(limba, audio=(), subtitrari=(), model="", versiune="", memorie_kb=None, livrare=("DVB_S",),
		producator=PRODUCATOR):
	"""Configuration and LocalSystem for the page: preferred languages, country (ISO 3166 alpha-3), manufacturer,
	model, version, free memory (getFreeMem, bytes), reception systems (ui_profile from xmlCapabilities)."""
	limba = str(limba or "ro")
	lb = limba.split("_")[0].lower()[:2]
	tara2 = limba.split("_")[1].upper() if "_" in limba else ""
	if tara2 not in TARA_3:
		tara2 = TARA_LIMBII.get(lb, "RO")
	limba3 = LIMBA_3.get(lb, "eng")
	return {"preferredAudioLanguage": limbi_preferate(audio, limba3) or limba3,
		"preferredSubtitleLanguage": limbi_preferate(subtitrari, limba3) or limba3,
		"preferredUILanguage": limba3, "countryId": TARA_3[tara2], "tara2": tara2,
		"vendorName": producator, "familyName": producator, "modelName": str(model or "")[:40],
		"softwareVersion": str(versiune or "")[:40], "hardwareVersion": "",
		"memorie": int(memorie_kb) * 1024 if isinstance(memorie_kb, int) and memorie_kb > 0 else 0,
		"livrare": [x for x in livrare if x in ("DVB_S", "DVB_C", "DVB_T")] or ["DVB_S"]}


def lipeste_url(baza, interogare, fragment):
	"""ETSI TS 102 796 ch. 9.2: query from dvb:// is appended with "&" to that from AIT (or replaces it when AIT
	has none), fragment from dvb:// replaces that from AIT."""
	baza, _d, frag_ait = baza.partition("#")
	if interogare:
		baza += ("&" if "?" in baza else "?") + interogare
	f = fragment if fragment else frag_ait
	return baza + ("#" + f if f else "")


# carousel folder (same as HdsCaruselServer.DOSAR_CARUSEL; test run test_fz2_hbbtv_pornire_075 compares them), here so that
# pornire() does not import the server just to see if anything was left from a crash
DOSAR_CARUSEL_RAMAS = "/tmp/hds-carusel"


def _server():
	try:
		from Components import HdsCaruselServer as S
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import HdsCaruselServer as S
	return S


def adresa_dvb(url, aplicatii, carusel=None):
	"""createApplication("dvb://current.ait/<org>.<app>[?q][#f]", hex numbers): (HTTP address of the application from
	channel AIT, with query and fragment appended, application) or (None, None) if not in AIT, cannot start (KILL,
	DISABLED) or comes via carousel only. carousel: info() of currently served carousel (current application comes from it):
	an application only via the same carousel gives its local address, and a full dvb:// address of the carousel
	(dvb://<onid>.<tsid>.<sid>.<tag>/<path>) gives (local address, None)."""
	m = re.match(r"^dvb://current\.ait/([0-9a-fA-F]{1,8})\.([0-9a-fA-F]{1,4})(?:\?([^#]*))?(?:#(.*))?$", url or "", re.I)
	if not m:
		local = _server().din_dvb(url, carusel) if carusel else None
		return (local, None) if local else (None, None)
	org, app = int(m.group(1), 16), int(m.group(2), 16)
	try:
		from Components import HdsHbbtv as H
	except ImportError:
		import HdsHbbtv as H
	for a in aplicatii or ():
		if a.get("org") == org and a.get("id") == app and a.get("cod") in (H.COD_AUTOSTART, H.COD_PRESENT):
			baza = H.url_complet(a)
			if not baza.lower().startswith(("http://", "https://")):
				baza = _server().adresa_aplicatie(a, carusel) if carusel else None
				if not baza:
					return None, None
			return lipeste_url(baza, m.group(3), m.group(4)), a
	return None, None


def de_pornit_prin_dvb(aplicatii, carusel=None):
	"""[[org, app], ...] of applications from AIT that createApplication("dvb://current.ait/<org>.<app>") can
	start now (same rule as adresa_dvb), for JS layer (app.ait): a dvb address to an application missing from here
	receives null immediately, like on TV, and the application moves itself to its http address (ARD bar on Das
	Erste starts media library with "dvb://current.ait/13.14?...", application not in the channel's AIT). None when
	AIT has no application to start (then JS layer leaves the response to adresa_dvb, as before)."""
	lista = []
	for a in aplicatii or ():
		org, app = a.get("org"), a.get("id")
		if not isinstance(org, int) or not isinstance(app, int) or [org, app] in lista:
			continue
		if adresa_dvb("dvb://current.ait/%x.%x" % (org, app), aplicatii, carusel)[0]:
			lista.append([org, app])
	return lista or None


def semnalata(stare_ait, aplicatie):
	"""The application (org, id) is in the AIT read with AUTOSTART or PRESENT (ch. 6.2.2.2/6.2.2.3: only org and app matter)."""
	if not aplicatie:
		return False
	return any(a.get("org") == aplicatie[0] and a.get("id") == aplicatie[1] and a.get("cod") in (0x01, 0x02)
		for a in (stare_ait or {}).get("aplicatii") or ())


def cauta_in_lista(lista, onid, tsid, sid):
	"""Channel reference with onid/sid (and tsid, if provided, >= 0) from the list [(reference, name)], or None."""
	for ref, _nume in lista or ():
		r = parte_ref(ref)
		if r and r["onid"] == onid and r["sid"] == sid and (tsid < 0 or r["tsid"] == tsid):
			return ref
	return None


# ---------------------------------------------------------------- video window (clean, without enigma2)

def fereastra_valida(argumente):
	"""Page command arguments "window x y w h" -> (x, y, w, h) integers (1280x720 page CSS points), or None if
	there are not exactly 4 integers within limits (x, y between -1 and 2 screens, w, h between 0 and 2 screens).
	Nothing else from the page reaches the decoder."""
	if not argumente or len(argumente) != 4:
		return None
	v = []
	for a in argumente:
		if not isinstance(a, str) or not re.match(r"^-?[0-9]{1,5}$", a):
			return None
		v.append(int(a))
	x, y, l, i = v
	w, h = VIDEO_LATIME_CSS, VIDEO_INALTIME_CSS
	if not (-w <= x <= 2 * w and -h <= y <= 2 * h and 0 <= l <= 2 * w and 0 <= i <= 2 * h):
		return None
	return x, y, l, i


def fereastra_vmpeg(fereastra):
	"""(x, y, w, h) in 1280x720 CSS points -> (left, top, width, height) in 720x576 for /proc/stb/vmpeg/0/dst_*,
	with rounding from lib/gui/evideo.cpp (margins to the nearest point), cropped to screen. None = full-screen
	image: no window, part on screen smaller than VIDEO_MINIM_CSS, or as large as the whole screen. Width and height
	never result in 0 (for the driver, 0 means full screen)."""
	if not fereastra:
		return None
	x, y, l, i = fereastra
	w, h = VIDEO_LATIME_CSS, VIDEO_INALTIME_CSS
	x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + l, w), min(y + i, h)
	if x1 - x0 < VIDEO_MINIM_CSS or y1 - y0 < VIDEO_MINIM_CSS:
		return None
	left, top = (x0 * 720 + w // 2) // w, (y0 * 576 + h // 2) // h
	right, bottom = (x1 * 720 + w // 2) // w, (y1 * 576 + h // 2) // h
	if left <= 0 and top <= 0 and right >= 720 and bottom >= 576:
		return None
	return left, top, max(1, right - left), max(1, bottom - top)


# YTV0412A (AS435, Vu+ Solo4K 0.8.0, YouTube for TV): full screen as a solid rectangle in 720x576 coordinates, not 0/0/0/0.
# On Broadcom 4K, the page movie (dvbvideosink, 1280x720) stayed at 0/0/0/0 at its size, top-left; with 0/0/2d0/240
# it filled the screen (confirmed by user). On HiSilicon (dst_apply -> showiframe, rectangle scaled to virtual screen)
# and on MIPS (driver applies on write) 0/0/720/576 is the whole screen, like any full Pig window from evideo.cpp.
ECRAN_INTREG = (0, 0, 720, 576)


def scrie_fereastra_video(f, cale=VMPEG):
	"""(left, top, width, height) in 720x576, or None = full screen (ECRAN_INTREG, 0 0 720 576), in
	path/dst_left|top|width|height (hex, "%08x", like lib/gui/evideo.cpp), then path/dst_apply. False without nodes (emulator)
	or when write fails."""
	if not os.path.isdir(cale):
		return False
	try:
		for nume, x in zip(("left", "top", "width", "height"), f or ECRAN_INTREG):
			with open(os.path.join(cale, "dst_" + nume), "w", encoding="utf-8") as fisier:
				fisier.write("%08x\n" % x)
		with open(os.path.join(cale, "dst_apply"), "w", encoding="utf-8") as fisier:
			fisier.write("%08x\n" % 1)
		return True
	except (IOError, OSError) as e:
		_jurnal("fereastra video: %s" % e)
		return False


def decodor_cu_imagine(cale=VMPEG):
	"""AS136: does the video decoder already have frames (xres/yres read by kernel, hex as in /proc/stb/vmpeg/0/xres)? True/False,
	or None when the node is missing or cannot be read (emulator, other drivers): then the notification does not stop on the image."""
	try:
		valori = []
		for nume in ("xres", "yres"):
			with open(os.path.join(cale, nume), encoding="utf-8") as fisier:
				valori.append(int(fisier.read().strip() or "0", 16))
	except (IOError, OSError, ValueError):
		return None
	return all(v > 0 for v in valori)


def video_intreg_la_pornire(cale=VMPEG):
	"""At enigma2 boot: a video window left small (an HbbTV application open during an interface crash; the driver keeps
	it even after enigma2 restart) is set to full screen. True if it was necessary. 0/0 (written by evideo.cpp) and
	720x576 (ECRAN_INTREG, written by us) are already full screen."""
	try:
		marimi = []
		for nume in ("width", "height"):
			with open(os.path.join(cale, "dst_" + nume), encoding="utf-8") as fisier:
				marimi.append(int(fisier.read().strip() or "0", 16))
	except (IOError, OSError, ValueError):
		return False
	if not any(marimi) or tuple(marimi) == ECRAN_INTREG[2:]:
		return False
	_jurnal("fereastra video ramasa mica (%dx%d din 720x576) pusa pe tot ecranul" % tuple(marimi))
	return scrie_fereastra_video(None, cale)


# ---------------------------------------------------------------- application movies (clean, without enigma2)

_AV_ADRESA = re.compile(r"^https?://[^\s/?#@]+(?:[/?#]\S*)?$", re.I)


def av_adresa_buna(url):
	"""Address of a movie requested by the page: http or https, at most AV_ADRESA_MAXIM characters, no spaces, control characters, or
	username and password in the host."""
	if not url or len(url) > AV_ADRESA_MAXIM or not _AV_ADRESA.match(url):
		return False
	return not any(ord(c) < 0x21 or ord(c) == 0x7F for c in url)


def av_tip(tip):
	"""Movie type (A/V object type attribute), if the player plays it; otherwise None."""
	t = (tip or "").strip().lower()
	return t if t in AV_TIPURI else None


# HBL1: types of player reason (HdsFilmRedare.desparte, sUser+15) that mean a format the receiver does not play;
# "file" for a stream = server does not provide the stream (404, broken link); otherwise (no reason, term) no image.
FELURI_FORMAT = frozenset(["lipsa", "componenta", "video", "sunet", "negociere", "format", "nimic"])
ANUNT_FILM_MS = 2500     # how long to wait after movie crash, so an ad or an application resume can cancel it.
ANUNT_PAGINA_MS = 8000   # how long the notification stays
# on the AS136 page (Giallo, SF8008, TODO 23.11 09:48): HbbTV movie can stay up to 30 s without image (user exited with EXIT at 31 s). While
# the decoder is borrowed to the browser and does not yet have an image, the page receives a short notification (movie loading).
FILM_INCARCA_MS = 4000       # how long to wait after borrowing the decoder, before the first notification.
FILM_INCARCA_PAS_MS = 7000   # between notifications (the notification stays ANUNT_FILM_INCARCA_MS in the page, less than the step).
ANUNT_FILM_INCARCA_MS = 6500
FILM_INCARCA_MAXIM = 5       # maximum number of notifications (~32 s), then only the log.


def av_cheie_anunt(eroare, fel_player):
	"""Key from TEXTE for the application movie that crashed before the first image (HBL1)."""
	if eroare == AV_E_FORMAT or fel_player in FELURI_FORMAT:
		return "film-format"
	if fel_player == "fisier":
		return "film-sursa"
	return "film-nepornit"


def av_eroare(cod_player, pornit):
	"""Error code of the A/V object after player error (evUser+10/+11: codec refused, +12: missing element, +16: any other
	error) and depending on whether the movie had started or not."""
	if cod_player in (10, 11, 12):
		return AV_E_FORMAT
	return AV_E_NESTIUTA if pornit else AV_E_LEGATURA


_AV_DESCRIERE_AD = re.compile(r"audiodes|audio ?descr|deskription|\bAD\b|\bqad\b", re.I)


def av_piste_pagina(piste):
	"""Movie audio tracks for the page (AVAudioComponent): [{index, language, ad, channels, codec, active}]; language
	as in track (usually ISO 639-2 code), audio description after "qad" language or description."""
	rez = []
	for p in (piste or [])[:AV_PISTE_MAXIM]:
		try:
			i = int(p.get("index"))
		except (TypeError, ValueError, AttributeError):
			continue
		limba = re.sub(r"[^A-Za-z-]", "", str(p.get("limba") or ""))[:8].lower()
		descriere = str(p.get("descriere") or "")[:40]
		cod = re.sub(r"[^A-Za-z0-9 .+-]", "", descriere)[:16]
		ad = limba == "qad" or bool(_AV_DESCRIERE_AD.search(descriere))
		canale = 6 if re.search(r"5\.1|6ch|ac-?3|e-?ac-?3|dts", descriere, re.I) else 2
		rez.append({"index": i, "limba": limba, "ad": ad, "canale": canale, "cod": cod, "activa": bool(p.get("activa"))})
	return rez


def av_comanda(a):
	"""Page command arguments "av <sub> ..." -> (sub, clean arguments) or None. sub: start <id> <base64>
	<type>, speed <0|1>, seek <ms>, stop, window <x> <y> <w> <h>, full-screen <0|1>, track <index>."""
	if not a:
		return None
	sub = a[0]
	if sub == "porneste" and len(a) == 4:
		ident = _intreg(a[1])
		return (sub, [ident, a[2], a[3]]) if ident is not None and ident >= 0 else None
	if sub in ("viteza", "ecran-intreg") and len(a) == 2 and a[1] in ("0", "1"):
		return sub, [int(a[1])]
	if sub in ("calitate", "text") and len(a) == 3:
		ident, index = _intreg(a[1]), _intreg(a[2])
		return (sub, [ident, index]) if ident is not None and ident >= 0 and index is not None and -1 <= index < 256 else None
	if sub in ("cauta", "pista") and len(a) == 2:
		v = _intreg(a[1])
		maxim = AV_CAUTA_MAXIM_MS if sub == "cauta" else 0x7FFFFFFF
		return (sub, [v]) if v is not None and 0 <= v <= maxim else None
	if sub == "opreste" and len(a) == 1:
		return sub, []
	if sub == "fereastra" and len(a) == 5:
		v = fereastra_valida(a[1:])
		return (sub, [v]) if v is not None else None
	return None


def semn_ecran(fb, geometrie, pas=SEMN_PAS):
	"""What the screen shows, briefly, for the tracked RED: (opaque points, crc32, points) on the displayed
	page of the framebuffer, a row from `pas` and on each row a point from `pas` (alpha > 0); crc32 over the rows
	read entirely, so it changes at any change in them. `geometrie` = (width, height, stride, bits, y_pagina), like
	osd_strat.geometrieDinSys; `fb.row(y, stride, bytes)` like osd_strat.Framebuffer. None without geometry, at a format
	other than 32 bits (BGRA) or at a row read halfway."""
	if not geometrie or pas < 1:
		return None
	latime, inaltime, stride, biti, y_pagina = geometrie
	if biti != 32 or latime <= 0 or inaltime <= 0 or stride < latime * 4:
		return None
	opaci = puncte = crc = 0
	for y in range(0, inaltime, pas):
		rand = fb.rand(y_pagina + y, stride, latime * 4)
		if len(rand) < latime * 4:
			return None
		alfa = rand[3::4 * pas]
		puncte += len(alfa)
		opaci += len(alfa) - alfa.count(0)
		crc = zlib.crc32(rand, crc)
	return (opaci, crc, puncte)


# what follows after a step of the tracked RED.
ASTEAPTA, REACTIE, REPETA, RENUNTA = "asteapta", "reactie", "repeta", "renunta"
# page requests showing the application received VK_RED (different visibility, closing, different application, different
# channel); key mask only when its value changes. No: bind, release, stop, window, full-screen, translate (they come on their
# own, while the application is preparing).
REACTII_ROSU = ("arata", "ascunde", "distruge", "aplicatie", "canal", "urmator", "anterior")
# page requests after which the application movie stops (channel or another application takes the decoder).
AV_OPRIT_DE = ("leaga", "canal", "urmator", "anterior", "aplicatie")


def urmare_rosu(gol, semn0, semn, vazut, trecut_ms, lent=False):
	"""A step of the tracked RED (see TRACKED RED): (fact, seen). empty: screen had nothing at sending; semn0, sign:
	semn_ecran then and now; seen: how many times in a row the application sign was already seen (on empty screen);
	trecut_ms: from sending; slow: slow receiver (procesor_lent). Fact: WAIT, REACTION (application received key), REPEAT
	(another VK_RED) or GIVE UP. New page, mask and page requests are seen by the controller, not this function."""
	if semn is None or semn0 is None:
		return RENUNTA, vazut
	if not gol:
		if semn[:2] != semn0[:2]:
			return REACTIE, 0
		if lent:
			return (RENUNTA if trecut_ms >= ROSU_REACTIE_LENT_MS else ASTEAPTA), 0
		return (REPETA if trecut_ms >= ROSU_REACTIE_MS else ASTEAPTA), 0
	opaci, puncte = semn[0], semn[2]
	if puncte and opaci >= puncte * ROSU_SEMN_MARE:
		return REACTIE, 0
	vazut = vazut + 1 if opaci >= ROSU_DESEN_MINIM else 0
	if lent:
		# on a slow receiver the small sign can be the response itself, half-drawn, and the bar can come even at 13 s: another
		# VK_RED would close it. Nothing else is sent; after ROSU_SEMN_MAXIM_LENT_MS tracking is abandoned (user has RED).
		return (RENUNTA if trecut_ms >= ROSU_SEMN_MAXIM_LENT_MS else ASTEAPTA), vazut
	if vazut >= 2:
		return REPETA, vazut
	if trecut_ms >= ROSU_SEMN_MAXIM_MS:
		return REPETA, vazut
	return ASTEAPTA, vazut


_procesor_fara_neon = {}


def procesor_lent(cpuinfo=CPUINFO, fisier_jit=FISIER_JIT_CADERI):
	"""True when the browser's JavaScript runs on the interpreter: ARM without NEON (ZGEMMA H8.2H Plus: hds-navigator
	starts then with JSC_useJIT=0) or the fallback interpreter (first digit 2 in FISIER_JIT_CADERI, see
	hds-navigator.c). Processor is read once; fallback file at each request (a digit, changes after crashes)."""
	if cpuinfo not in _procesor_fara_neon:
		fara = False
		try:
			with open(cpuinfo) as f:
				for rand in f:
					if rand.lower().startswith("features"):
						steaguri = rand.split(":", 1)[-1].split()
						fara = "vfp" in steaguri and "neon" not in steaguri and "asimd" not in steaguri
						break
		except (IOError, OSError, ValueError):
			fara = False
		_procesor_fara_neon[cpuinfo] = fara
	if _procesor_fara_neon[cpuinfo]:
		return True
	try:
		with open(fisier_jit) as f:
			return f.read(1) == "2"
	except (IOError, OSError, ValueError):
		return False


_cacheDesprinse = []
_cacheFir = None
_cacheActiv = False
_cacheLacat = Lock()


def _cereStergereaCache(cale=None):
	global _cacheFir, _cacheActiv
	with _cacheLacat:
		if cale is not None:
			_cacheDesprinse.append(cale)
		if not _cacheDesprinse or _cacheActiv:
			return
		_cacheActiv = True
	def sterge():
		global _cacheActiv
		esuate = []
		while True:
			with _cacheLacat:
				if not _cacheDesprinse:
					_cacheDesprinse.extend(esuate)
					_cacheActiv = False
					return
				cale = _cacheDesprinse.pop(0)
			try:
				if os.path.islink(cale):
					os.unlink(cale)
				else:
					shutil.rmtree(cale)
			except FileNotFoundError:
				pass
			except OSError:
				esuate.append(cale)
	from Tools.HdsFirScurt import FirScurt
	try:
		_cacheFir = FirScurt(sterge, nume='HdsHbbtvCache')
	except Exception:
		_cacheFir = None
		with _cacheLacat:
			_cacheActiv = False


def curata_cache(dosar=DOSAR_CACHE, maxim_kb=CACHE_MAXIM_KB, sterge=True):
	"""Application cache HbbTV over maxim_kb (files counted with lstat, without following links) is cleared
	completely; folder remains, with its owner. Called only when no browser is running (Controller._starts,
	after checking active()). Symbolic links are deleted as links. -> kB counted until overflow (at
	least maxim_kb), or 0 if not needed."""
	try:
		intrari = os.listdir(dosar)
	except OSError:
		return 0
	# counting stops at the first overflow (enigma2 thread, at RED: not the whole cache every time).
	total, prag = 0, maxim_kb * 1024
	for radacina, _dosare, fisiere in os.walk(dosar):
		for nume in fisiere:
			try:
				total += os.lstat(os.path.join(radacina, nume)).st_size
			except OSError:
				pass
			if total > prag:
				break
		if total > prag:
			break
	if total <= prag:
		return 0
	if not sterge:
		return (total + 1023) // 1024
	for nume in intrari:
		cale = os.path.join(dosar, nume)
		try:
			if os.path.isdir(cale) and not os.path.islink(cale):
				shutil.rmtree(cale, ignore_errors=True)
			else:
				os.unlink(cale)
		except OSError:
			pass
	_jurnal("cache-ul aplicatiilor HbbTV golit (peste %d kB)" % maxim_kb)
	return total // 1024


def plafonDate(liber_kb, maxim_kb=None, minim_kb=None):
	"""application data ceiling, in kB: DATE_MAXIM_KB, but not over the DATE_PARTE_DIN_LIBER-th part of the partition's
	free space (small flash) and not below DATE_MINIM_KB; free space unknown -> DATE_MAXIM_KB."""
	maxim_kb = DATE_MAXIM_KB if maxim_kb is None else maxim_kb
	minim_kb = DATE_MINIM_KB if minim_kb is None else minim_kb
	if liber_kb is None:
		return maxim_kb
	return max(minim_kb, min(maxim_kb, int(liber_kb) // DATE_PARTE_DIN_LIBER))


def locLiberKb(cale):
	"""free space (kB) of the partition on which `cale` sits (or its first parent that exists), None if unknown"""
	while cale and not os.path.exists(cale) and os.path.dirname(cale) != cale:
		cale = os.path.dirname(cale)
	try:
		s = os.statvfs(cale)
	except (OSError, AttributeError):
		return None
	return s.f_bavail * s.f_frsize // 1024


def marimiDate(dosar, limita=None, copii=False):
	"""{top folder entry: bytes}, counted with lstat (a symbolic link is the size of the link, not its target, and
	it is not entered), at most `limita` files (over, the rest is not counted). children=True: top folder
	entries appear each, as "folder/entry" (e.g., origins from storage), so that only large ones are detached,
	not the whole storage. On worker."""
	limita = DATE_NUMAR_MAXIM if limita is None else limita
	if copii:
		rez = {}
		for nume, marime in marimiDate(dosar, limita).items():
			cale = os.path.join(dosar, nume)
			if os.path.isdir(cale) and not os.path.islink(cale):
				interior = marimiDate(cale, limita)
				rez.update((nume + "/" + c, m) for c, m in interior.items())
				if not interior:
					rez[nume] = marime
			else:
				rez[nume] = marime
		return rez
	rez, numar = {}, 0
	try:
		intrari = sorted(os.listdir(dosar))
	except OSError:
		return rez
	for nume in intrari:
		cale = os.path.join(dosar, nume)
		try:
			st = os.lstat(cale)
		except OSError:
			continue
		total = st.st_size
		if os.path.isdir(cale) and not os.path.islink(cale):
			total = 0
			for radacina, _dosare, fisiere in os.walk(cale):
				for f in fisiere:
					numar += 1
					if numar > limita:
						break
					try:
						total += os.lstat(os.path.join(radacina, f)).st_size
					except OSError:
						pass
				if numar > limita:
					break
		rez[nume] = total
		if numar > limita:
			break
	return rez


# WPE engine processes that keep databases open, without `--data` in their line (network process writes cookies and
# local storage): as long as one lives, data is not touched.
PROCESE_MOTOR = (b"WPENetworkProcess", b"WPEWebProcess", b"WPEGPUProcess")


def posesorViu(dosar, proc="/proc"):
	"""True when a process has `--data <folder>` in the command line (or `--data=<folder>`, with or without trailing
	/): browser that keeps SQLite databases open, and the one still closing; or when a WPE engine process lives (PROCESE_MOTOR),
	which keeps databases without having the folder in the line. Without /proc it cannot be known: True, so nothing is
	touched."""
	dosar = dosar.rstrip("/") or "/"
	tinte = [b"\0--date\0" + d.encode("utf-8") + b"\0" for d in (dosar, dosar + "/")]
	tinte += [b"\0--date=" + d.encode("utf-8") + b"\0" for d in (dosar, dosar + "/")]
	try:
		pids = [p for p in os.listdir(proc) if p.isdigit()]
	except OSError:
		return True
	for pid in pids:
		try:
			with open(os.path.join(proc, pid, "cmdline"), "rb") as f:
				linie = b"\0" + f.read(65536)
		except (IOError, OSError):
			continue
		if any(t in linie for t in tinte):
			return True
		program = os.path.basename(linie[1:].split(b"\0", 1)[0])
		if program.startswith(PROCESE_MOTOR):
			return True
	return False


def treceWal(dosar, posesor=None, maxim_kb=None):
	"""WALs larger than `maxim_kb` in the folder moved into their databases (PRAGMA wal_checkpoint(TRUNCATE)): data
	remains, WAL is emptied. Only with owner stopped (checked before each database); no symbolic links. On worker, never
	on UI. -> how many databases were moved."""
	posesor = posesorViu if posesor is None else posesor
	maxim_kb = WAL_MAXIM_KB if maxim_kb is None else maxim_kb
	try:
		import sqlite3
	except ImportError:
		return 0
	trecute = 0
	for radacina, _dosare, fisiere in os.walk(dosar):
		for nume in sorted(fisiere):
			if not nume.endswith("-wal"):
				continue
			wal, baza = os.path.join(radacina, nume), os.path.join(radacina, nume[:-4])
			try:
				if os.path.islink(wal) or os.path.islink(baza) or not os.path.isfile(baza) or \
						os.lstat(wal).st_size <= maxim_kb * 1024:
					continue
			except OSError:
				continue
			if posesor(dosar):
				return trecute
			try:
				c = sqlite3.connect(baza, timeout=1.0, isolation_level=None)
				try:
					# (busy, pages in WAL, pages moved): busy != 0 = another connection holds it, not moved.
					rand = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
				finally:
					c.close()
				if rand and rand[0] == 0:
					trecute += 1
				else:
					_jurnal("WAL-ul %s e tinut de alta conexiune, ramane" % nume)
			except Exception as e:
				_jurnal("WAL-ul %s nu s-a trecut in baza: %s" % (nume, type(e).__name__))
	return trecute


def pregatesteDate(dosar=None, posesor=None, liber_kb=None):
	"""On worker, before starting an application: (kB now, kB ceiling, [entries to detach]). With active owner nothing
	is done. Large WALs are moved to databases; over ceiling the largest entries are chosen (top files and top folder
	entries, e.g., one origin from storage; never DATE_PASTRATE), until below ceiling. Detachment is done by
	desprindeDate, on UI, after re-verifying the browser."""
	dosar = DOSAR_DATE if dosar is None else dosar
	posesor = posesorViu if posesor is None else posesor
	marimi = marimiDate(dosar, copii=True)
	plafon = plafonDate(locLiberKb(dosar) if liber_kb is None else liber_kb)
	if not marimi or posesor(dosar):
		return (sum(marimi.values()) // 1024, plafon, [])
	if treceWal(dosar, posesor):
		marimi = marimiDate(dosar, copii=True)
	total = sum(marimi.values())
	de_desprins = []
	for nume, marime in sorted(marimi.items(), key=lambda x: (-x[1], x[0])):
		if total <= plafon * 1024:
			break
		if nume in DATE_PASTRATE or nume.split("/", 1)[0] in DATE_PASTRATE:
			continue
		de_desprins.append(nume)
		total -= marime
	return (sum(marimi.values()) // 1024, plafon, de_desprins)


def desprindeDate(dosar, nume, acasa=None):
	"""On UI, with verified browser stopped: `nume` entries from folder ("x" or "folder/x") are moved (atomic rename)
	into a hidden folder next to the real folder (same partition, even when the folder is a link to another medium),
	deleted in background like old cache (links as links, without following them). Only simple names, at most one level;
	DATE_PASTRATE never. -> how many were moved"""
	def bun(n):
		parti = n.split("/") if n else []
		return (0 < len(parti) <= 2 and all(p and p not in (".", "..") for p in parti) and
			parti[0] not in DATE_PASTRATE and n not in DATE_PASTRATE)
	nume = [n for n in nume if bun(n)]
	if not nume:
		return 0
	import tempfile
	vechi = tempfile.mkdtemp(prefix=".hds-hbbtv-date-", dir=acasa or os.path.dirname(os.path.realpath(dosar)))
	mutate = 0
	for i, n in enumerate(nume):
		try:
			os.replace(os.path.join(dosar, n), os.path.join(vechi, "%d-%s" % (i, n.replace("/", "_"))))
			mutate += 1
		except OSError as e:
			_jurnal("datele aplicatiilor HbbTV: %s nu s-a desprins: %s" % (n, type(e).__name__))
	_cereStergereaCache(vechi)
	if mutate:
		_jurnal("datele aplicatiilor HbbTV peste plafon: %d intrari desprinse, se sterg in fundal" % mutate)
	return mutate


def _textCeas(cod, rez):
	"""Reason "clock": common help text (Components/HdsCeasHttps), already translated, from research; otherwise None."""
	return (rez or {}).get("ceas") if cod == "ceas" else None


def _aplicatii():
	try:
		from Components import HdsHbbtvAplicatii as A
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import HdsHbbtvAplicatii as A
	return A


def _hbbtv():
	try:
		from Components import HdsHbbtv as H
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import HdsHbbtv as H
	return H


class Mediu(object):
	"""Link with enigma2 (session, service, screens); on PC tests it is replaced."""

	def __init__(self, session):
		self.session = session
		# Only native keys, without keeping players alive through SWIG proxies.
		self._inregistrari = None
		self._inregistrari_necunoscute = True
		self._inregistrari_sesiune = None
		self._inregistrari_nav = None
		self._inregistrari_callback = None
		self._inregistrari_generatie = None
		self._inregistrari_delta = None
		self._inregistrari_delta_eroare = False
		self._inregistrari_ceas = None

	def lansator(self):
		from Plugins.Extensions.HdsNavigator import lansator
		return lansator

	def setari_navigator(self):
		"""Drawing chosen in browser settings (video card or only processor) and "Clear HbbTV" setting."""
		try:
			from Plugins.Extensions.HdsNavigator import setari as S
			c = S.initConfig()
			return {"desen": c.desen.value, "hbbtv_clar": bool(c.hbbtv_clar.value),
				"bara_fara_animatie": bool(c.bara_fara_animatie.value), "hbbtv_cadre_reduse": bool(c.hbbtv_cadre_reduse.value)}
		except Exception:
			return {}

	def rezumat_canal(self):
		"""(AIT summary of the played channel, its reference as text)."""
		H = _hbbtv()
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return H.rezumat(self.stare_ait()), (ref.toString() if ref is not None else "")

	def stare_ait(self):
		"""AIT status of the played channel (HdsHbbtv.din_info): pid, version, applications."""
		from enigma import iServiceInformation
		service = self.session.nav.getCurrentService()
		return _hbbtv().din_info(service.info() if service is not None else None, iServiceInformation)

	def ref_curent(self):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else ""

	def canal_virtual(self):
		from Plugins.Extensions.HdsNavigator import setari as S
		if not S.initConfig().hbbtv_virtual.value:
			return False
		service = self.session.nav.getCurrentService()
		info = service.info() if service is not None else None
		nume = info.getName() if info is not None else ""
		return "".join(str(nume).replace("\x86", "").replace("\x87", "").upper().split()) in ("TVPABC2", "TVPHISTORIA2", "TVPKULTURA2")

	def timp(self):
		return time.time()

	def in_timeshift(self, bara=None):
		if bara is None:
			from Screens.InfoBar import InfoBar
			bara = InfoBar.instance
		return bool(getattr(bara, "timeshift_enabled", 0))

	def in_standby(self):
		try:
			from Screens import Standby
			return Standby.inStandby is not None
		except Exception:
			return False

	def bara_libera(self):
		"""Bar is the top window (no other window opened in the meantime over it)."""
		try:
			cadru = getattr(self, "_cadru_extern", None)
			fereastra = cadru() if cadru is not None else None
			if fereastra is not None and fereastra is self.session.current_dialog:
				return True
			from Screens.InfoBar import InfoBar
			return InfoBar.instance is not None and self.session.current_dialog is InfoBar.instance
		except Exception:
			return False

	def ascunde_bara(self):
		try:
			from Screens.InfoBar import InfoBar
			if InfoBar.instance is not None:
				InfoBar.instance.hide()
		except Exception as e:
			_jurnal("bara: %s" % e)

	def agent(self):
		H = _hbbtv()
		model = versiune = ""
		try:
			from Components.About import about
			model = about.getModel()
			versiune = about.getImageVersionString()
		except Exception:
			pass
		return H.agent_hbbtv(PRODUCATOR, model, versiune)

	def date_aplicatii(self):
		return _aplicatii().citeste_date()

	def tasta_pornire(self, url):
		"""HdsHbbtvAplicatii.TASTA_ROSU or TASTA_ALBASTRU: key sent to the application from the url to the user's RED."""
		A = _aplicatii()
		return A.tasta_pornire(url, A.citeste_date())

	def agent_pentru(self, url):
		"""(HbbTV part of the User-Agent, profile or None) for the application from the url."""
		A = _aplicatii()
		return A.alege_agent(url, self.agent(), A.citeste_date())

	def cercetare(self, url, agent):
		"""Reason research, on its thread (Components/HdsHbbtvAplicatii.Cercetare), with the browser's full agent."""
		A = _aplicatii()
		return A.Cercetare(url, A.PREFIX_WEBKIT + " " + agent)

	def canal_criptat(self):
		"""The played channel is encrypted and not visible (black screen verdict, Components/HdsEcranNegru.py)."""
		try:
			from Components import HdsEcranNegru as E
			v = (E.ultima_stare() or {}).get("verdict") or {}
			return v.get("cod") == E.CRIPTAT
		except Exception:
			return False

	def jurnal_motiv(self, rand):
		"""A line in the browser error log (/home/root/logs/hds-navigator.log)."""
		try:
			return self.lansator().Mediu().jurnal_erori(rand + "\n")
		except Exception as e:
			_jurnal("jurnalul erorilor: %s" % e.__class__.__name__)
			return False

	def ceas(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def harta_taste(self):
		from enigma import eActionMap
		return eActionMap.getInstance()

	def evenimente(self):
		from enigma import iPlayableService
		return tuple(x for x in (getattr(iPlayableService, n, None) for n in ("evStart", "evEnd")) if x is not None)

	def evenimente_info(self):
		"""(events after which AIT is re-read, EIT events now/next)."""
		from enigma import iPlayableService
		ait = tuple(x for x in (getattr(iPlayableService, n, None) for n in ("evUpdatedInfo", "evHBBTVInfo"))
			if x is not None)
		eit = tuple(x for x in (getattr(iPlayableService, "evUpdatedEventInfo", None),) if x is not None)
		return ait, eit

	def asculta_nav(self, functie, da):
		lista = self.session.nav.event
		if da and functie not in lista:
			lista.append(functie)
		elif not da and functie in lista:
			lista.remove(functie)

	def memorie_libera_kb(self):
		return self.lansator().Mediu().memorie_libera_kb()

	def memorie_cu_swap_kb(self):
		"""NAV10: MemAvailable + SwapFree (kB), None without MemAvailable."""
		return self.lansator().Mediu().memorie_cu_swap_kb()

	def anunta_memorie_putina(self):
		"""NAV10: announcement for stick, once per interface start (launcher.anuntaMemoriePutina)."""
		self.lansator().anuntaMemoriePutina()

	# ------------------------------------------------ H4 and H6 stages

	def fereastra_video(self, f):
		"""Video window of decoder 0 ((left, top, width, height) in 720x576; None: full screen)."""
		return scrie_fereastra_video(f)

	def asteapta_ms(self, ms):
		"""A short wait on the enigma2 thread (closing with video window, INCHIDERE_ASTEAPTA_MS)."""
		time.sleep(ms / 1000.0)

	def semn_ecran(self):
		"""Screen briefly for tracked RED (semn_ecran), from /dev/fb0 with web layer reader (osd_strat: read-only,
		size and page displayed from /sys); None without framebuffer (emulator)."""
		from Plugins.Extensions.HdsWebControl import osd_strat as O
		fb = O.Framebuffer()
		try:
			return semn_ecran(fb, O.geometrieDinSys())
		finally:
			fb.inchide()

	def cere_semn_ecran(self, gata):
		"""Frame reading on a single worker; after term we give up on automatic repetition."""
		vechi = getattr(self, "_semnCerere", None)
		if vechi is not None and not vechi["gata"]:
			return False
		job = {"gata": False, "callback": gata, "inceput": time.monotonic()}
		self._semnCerere = job
		def preia():
			if job["gata"] or time.monotonic() - job["inceput"] >= 1.5:
				callback, job["callback"] = job["callback"], None
				if callback is not None:
					callback(job.get("rezultat"))
				return
			job["ceas"].start(30, True)
		job["ceas"] = self.ceas(preia)
		def lucru():
			try:
				job["rezultat"] = self.semn_ecran()
			except Exception:
				job["rezultat"] = None
			finally:
				job["gata"] = True
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			job["gata"] = True
			job["callback"] = None
			return False
		job["ceas"].start(30, True)
		return True

	# ------------------------------------------------ application movies (A/V object)

	def _serviciu(self):
		return self.session.nav.getCurrentService()

	def av_reda(self, url):
		"""Movie from url on the receiver player (service 4097, GStreamer: MP4, TS, DASH, HLS), instead of the channel, on
		the same decoder and in the same video window. -> its reference as text ("" if it didn't start)."""
		from enigma import eServiceReference
		self.av_text_stop()
		previous = getattr(self, "_hbb_hls_public", None)
		self._hbb_hls_public = None
		if previous is not None:
			previous.close()
		from Components import HdsHlsPublic as H
		if H.activ() and H.candidat(url):
			try:
				self._hbb_hls_public = H.Bridge(url)
				url = self._hbb_hls_public.link()
			except (OSError, ValueError, RuntimeError, MemoryError) as error:
				if self._hbb_hls_public is not None:
					self._hbb_hls_public.close()
					self._hbb_hls_public = None
				_jurnal("public HLS unavailable: %s" % type(error).__name__)
		r = eServiceReference(AV_TIP_SERVICIU, 0, url)
		r.setData(7, AV_PLAYER_NATIV)          # HBB0612A: receiver player and when ServiceApp replaces it.
		r.setName("HbbTV")
		self.session.nav.playService(r, checkParentalControl=False)
		cur = self.session.nav.getCurrentlyPlayingServiceReference()
		if cur is not None and cur.type == AV_TIP_SERVICIU:
			return cur.toString()
		# HBT2 (0.8.0): with a plugin that listens for channel change (WHERE_CHANNEL_ZAP: StreamlinkWrapper, YTDLPWrapper) playService
		# only requests start, and the player starts when plugins have responded (on another thread, Navigation._pluginuriChannelZap).
		# The pending request is the movie itself: it is started, not crashed (before: "movie crashed (3)" and
		# channel started back over the movie, on any application, on any receiver with such a plugin).
		if getattr(self.session.nav, "_hdsChannelZapCerere", None) == r:
			return r.toString()
		return ""

	def av_text(self):
		s = self._serviciu()
		sub = s.subtitle() if s is not None else None
		tracks = (sub.getSubtitleList() or []) if sub is not None else []
		selected = getattr(self, "_hbb_text", None)
		ref = self.ref_curent()
		return [{"index": i, "limba": str(track[4] or "und")[:40],
			"activa": bool(selected and selected[0] == ref and selected[2] == tuple(track))}
			for i, track in enumerate(tracks[:AV_PISTE_MAXIM]) if len(track) >= 5 and track[0] == 2]

	def av_text_select(self, index):
		if index == -1:
			self.av_text_stop()
			return True
		s = self._serviciu()
		sub = s.subtitle() if s is not None else None
		tracks = (sub.getSubtitleList() or []) if sub is not None else []
		if not 0 <= index < min(len(tracks), AV_PISTE_MAXIM) or len(tracks[index]) < 5 or tracks[index][0] != 2:
			return False
		track = tuple(tracks[index])
		previous = getattr(self, "_hbb_text", None)
		if previous and previous[0] != self.ref_curent():
			self.av_text_stop()
			previous = None
		if previous and previous[2] == track:
			return True
		from Screens.SubtitleDisplay import SubtitleDisplay
		window = previous[1] if previous else self.session.instantiateDialog(SubtitleDisplay)
		try:
			if sub.enableSubtitles(window.instance, track) != 0:
				if not previous:
					self.session.deleteDialog(window)
				return False
			self._hbb_text = (self.ref_curent(), window, track)
			window.show()
			return True
		except Exception:
			self._hbb_text = (self.ref_curent(), window, track)
			self.av_text_stop()
			raise

	def av_text_stop(self):
		previous = getattr(self, "_hbb_text", None)
		self._hbb_text = None
		if previous is None:
			return
		try:
			if previous[0] == self.ref_curent():
				s = self._serviciu()
				sub = s.subtitle() if s is not None else None
				if sub is not None:
					sub.disableSubtitles(previous[1].instance)
		except Exception as e:
			_jurnal("HbbTV subtitles: %s" % e.__class__.__name__)
		finally:
			try:
				try:
					previous[1].hide()
				finally:
					self.session.deleteDialog(previous[1])
			except Exception as e:
				_jurnal("HbbTV subtitle window: %s" % e.__class__.__name__)

	def av_dash(self, url):
		from Components.HdsDashChoices import Choices
		from Components.HdsHlsPublic import activ
		if activ():
			return Choices(url, prefer_hls=True)
		return Choices(url)

	def av_video(self):
		from enigma import iServiceInformation as I
		s = self._serviciu()
		info = s.info() if s is not None else None
		return (info.getInfo(I.sVideoWidth), info.getInfo(I.sVideoHeight)) if info is not None else (0, 0)

	def av_in_asteptare(self, ref):
		"""HBT2: video with given reference is requested and not yet started (plugins listening for channel change have not
		responded yet; see av_reda)."""
		c = getattr(self.session.nav, "_hdsChannelZapCerere", None)
		return bool(ref) and c is not None and c.toString() == ref

	def av_opreste(self):
		self.av_text_stop()
		previous = getattr(self, "_hbb_hls_public", None)
		if previous is not None:
			previous.close()
			self._hbb_hls_public = None
		self.session.nav.stopService()

	def av_software(self, ales):
		from Components import HdsFilmRedare, HdsSoftwareVideo
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		service = self._serviciu()
		info = service and service.info()
		if ref is None or info is None:
			return False
		verdict = HdsFilmRedare.verdictDinInfo(info, ref.getPath(), canal=True)
		return HdsSoftwareVideo.propose(self.session, ref, info, verdict, on_choice=ales)

	def av_pozitie(self):
		"""(position, length) of the played movie, in ms (length 0 when unknown, e.g., a live stream), or None."""
		s = self._serviciu()
		seek = s.seek() if s is not None else None
		if seek is None:
			return None
		p, l = seek.getPlayPosition(), seek.getLength()
		if not p or p[0]:
			return None
		lung = l[1] // 90 if l and not l[0] and l[1] > 0 else 0
		return max(0, int(p[1] // 90)), max(0, int(lung))

	def av_pauza(self, da):
		s = self._serviciu()
		p = s.pause() if s is not None else None
		if p is None:
			return False
		return (p.pause() if da else p.unpause()) == 0

	def av_cauta(self, ms):
		s = self._serviciu()
		seek = s.seek() if s is not None else None
		if seek is None or not seek.isCurrentlySeekable():
			return False
		return seek.seekTo(int(ms) * 90) == 0

	def av_bufer(self):
		"""Percentage of buffer full (evBuffering), or None."""
		s = self._serviciu()
		st = s.streamed() if s is not None else None
		try:
			return int(st.getBufferCharge()[0]) if st is not None else None
		except Exception:
			return None

	def av_piste(self):
		"""Movie audio tracks: [{index, language, description, active}]."""
		s = self._serviciu()
		a = s.audioTracks() if s is not None else None
		if a is None:
			return []
		rez, cur = [], a.getCurrentTrack()
		for i in range(min(a.getNumberOfTracks(), AV_PISTE_MAXIM)):
			info = a.getTrackInfo(i)
			rez.append({"index": i, "limba": info.getLanguage() or "", "descriere": info.getDescription() or "",
				"activa": i == cur})
		return rez

	def av_alege_pista(self, i):
		s = self._serviciu()
		a = s.audioTracks() if s is not None else None
		if a is None or not 0 <= i < a.getNumberOfTracks():
			return False
		return a.selectTrack(i) == 0

	def broadcast_componente(self):
		"""Read live service tracks only; omit metadata not exposed by the service API."""
		s = self._serviciu()
		if s is None:
			return None
		from enigma import iServiceInformation as I
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		info = s.info()
		def stiut(nume):
			cod = getattr(I, nume, None)
			v = info.getInfo(cod) if info is not None and cod is not None else -1
			return v if isinstance(v, int) and v >= 0 else None
		def limba(v):
			v = str(v or "").split("/")[0].lower()
			return v if re.fullmatch("[a-z]{3}", v) else "und"
		rez = []
		criptat = stiut("sIsCrypted")
		vpid = stiut("sVideoPID")
		if vpid is not None and 0 < vpid < 8191:
			p = {"id": "v", "type": 0, "pid": vpid, "active": True}
			vtype = stiut("sVideoType")
			if vtype in (0, 6):
				p["encoding"] = "video/mpeg"
			elif vtype in (1, 4, 7):
				p["encoding"] = "video/mp4"
			rez.append(p)
		a = s.audioTracks()
		if a is not None:
			cur = a.getCurrentTrack()
			formate = {"MPEG": "audio/mpeg", "AC3": "audio/ac3", "AC3+": "audio/eac3",
				"AAC": "audio/mp4", "AAC-HE": "audio/mp4", "DTS": "audio/vnd.dts", "DTS-HD": "audio/vnd.dts.hd"}
			for i in range(min(a.getNumberOfTracks(), AV_PISTE_MAXIM)):
				t = a.getTrackInfo(i)
				p = {"id": "a%d" % i, "type": 1, "language": limba(t.getLanguage()), "active": i == cur}
				pid = t.getPID()
				if 0 < pid < 8191:
					p["pid"] = pid
				codec = str(t.getDescription() or "").split(" ")[0]
				if codec in formate:
					p["encoding"] = formate[codec]
				rez.append(p)
		sub = s.subtitle()
		selectata = getattr(bara, "selected_subtitle", None) if bara is not None else None
		pornita = bool(getattr(bara, "subtitles_enabled", False))
		for i, t in enumerate((sub.getSubtitleList() if sub is not None else []) or []):
			if i >= AV_PISTE_MAXIM:
				break
			if len(t) < 5 or t[0] not in (0, 1):
				continue
			p = {"id": "s%d" % i, "type": 2, "language": limba(t[4]),
				"encoding": "DVB-SUBT" if t[0] == 0 else "EBU-SUBT",
				"active": pornita and bool(selectata) and tuple(selectata[:4]) == tuple(t[:4])}
			if 0 < t[1] < 8191:
				p["pid"] = t[1]
			rez.append(p)
		for p in rez:
			if criptat is not None:
				p["encrypted"] = bool(criptat)
		return rez if rez else None

	def av_evenimente(self):
		"""Player events: {"eof", "buffer", "info", "errors": {event: code}} (errors: evUser+10/11/12/16)."""
		from enigma import iPlayableService as E
		u = getattr(E, "evUser", None)
		erori = dict((u + c, c) for c in (10, 11, 12, 16)) if u is not None else {}
		return {"eof": getattr(E, "evEOF", None), "bufer": getattr(E, "evBuffering", None),
			"info": getattr(E, "evUpdatedInfo", None), "erori": erori}

	def av_motiv(self):
		"""Type of reason given by the player for the current movie (sUser+15, HdsFilmRedare.desparte: "file", "format"...),
		or "" (HBL1: reason for application movie crashed before first image)."""
		try:
			from enigma import iServiceInformation
			from Components import HdsFilmRedare
			s = self.session.nav.getCurrentService()
			info = s and s.info()
			if info is None:
				return ""
			return HdsFilmRedare.desparte(info.getInfoString(iServiceInformation.sUser + 15))[0]
		except Exception as e:
			_jurnal("motivul filmului: %s" % e.__class__.__name__)
			return ""

	def hbbtv_pornit(self):
		"""Main setting "HbbTV" (config.plugins.hdsnavigator.hbbtv; HdsHbbtv.hbbtv_pornit)."""
		return _hbbtv().hbbtv_pornit()

	def autostart_pornit(self):
		"""Setting "Automatic HbbTV application start" (config.plugins.hdsnavigator.hbbtv_autostart)."""
		try:
			from Plugins.Extensions.HdsNavigator import setari as S
			return bool(S.initConfig().hbbtv_autostart.value)
		except Exception:
			return False

	def inregistrare_pornita(self):
		if self._inregistrari_sesiune is not self.session or self._inregistrari_nav is not self.session.nav:
			self._leagaInregistrari()
		return self._inregistrari_necunoscute or bool(self._inregistrari)

	def _leagaInregistrari(self):
		# New session does not inherit the state and callbacks of the old one.
		generatie = object()
		self._inregistrari_generatie = generatie
		if self._inregistrari_ceas is not None:
			self._inregistrari_ceas.stop()
			self._inregistrari_ceas = None
		if self._inregistrari_callback is not None:
			try:
				self._inregistrari_nav.record_event.remove(self._inregistrari_callback)
			except (AttributeError, ValueError):
				pass
		sesiune, nav = self.session, self.session.nav
		self._inregistrari_sesiune, self._inregistrari_nav = sesiune, nav
		self._inregistrari_callback = None
		self._inregistrari = set()
		self._inregistrari_necunoscute = True
		self._inregistrari_delta = None
		if nav is None:
			return

		def laInregistrare(serviciu, eveniment):
			if (self._inregistrari_generatie is generatie and self.session is sesiune and
					self.session.nav is nav):
				self._laInregistrare(serviciu, eveniment)

		self._inregistrari_callback = laInregistrare
		nav.record_event.append(laInregistrare)
		self._citesteInregistrari()

	def _citesteInregistrari(self):
		# Reentrant events apply AFTER the native snapshot, without re-reading.
		if self._inregistrari_nav is None or self._inregistrari_delta is not None:
			return
		generatie = self._inregistrari_generatie
		delta = {}
		self._inregistrari_delta = delta
		self._inregistrari_delta_eroare = False
		try:
			stare = set(s.getPtrString() for s in (self._inregistrari_nav.getRecordings() or ()))
			necunoscute = False
		except Exception:
			stare = set(self._inregistrari)
			necunoscute = True
		if self._inregistrari_generatie is not generatie:
			return
		if self._inregistrari_sesiune is not self.session or self._inregistrari_nav is not self.session.nav:
			self._leagaInregistrari()
			return
		for cheie, prezenta in delta.items():
			if prezenta:
				stare.add(cheie)
			else:
				stare.discard(cheie)
		self._inregistrari = stare
		self._inregistrari_necunoscute = necunoscute or self._inregistrari_delta_eroare
		self._inregistrari_delta = None
		if self._inregistrari_necunoscute:
			self._reiaInregistrari()
		elif self._inregistrari_ceas is not None:
			self._inregistrari_ceas.stop()
			self._inregistrari_ceas = None

	def _reiaInregistrari(self):
		# Only after error: a rare re-read on the interface thread, not at every HbbTV tick.
		if self._inregistrari_ceas is None:
			generatie = self._inregistrari_generatie
			sesiune, nav = self._inregistrari_sesiune, self._inregistrari_nav

			def reia():
				if (self._inregistrari_ceas is ceas and self._inregistrari_generatie is generatie and self.session is sesiune and
						self.session.nav is nav and self._inregistrari_necunoscute):
					self._citesteInregistrari()

			ceas = self.ceas(reia)
			self._inregistrari_ceas = ceas
		self._inregistrari_ceas.start(5000, True)

	def _laInregistrare(self, serviciu, eveniment):
		# Navigation sends only real services. evEnd comes after removal from the list; other
		# events come while the service still occupies the tuner, including after stop().
		if self._inregistrari is None:
			return
		try:
			from enigma import iRecordableService
			cheie = serviciu.getPtrString()
			if self._inregistrari_delta is not None:
				self._inregistrari_delta[cheie] = eveniment != iRecordableService.evEnd
				return
			if eveniment == iRecordableService.evEnd:
				self._inregistrari.discard(cheie)
			else:
				self._inregistrari.add(cheie)
			if self._inregistrari_necunoscute:
				self._citesteInregistrari()
		except Exception:
			self._inregistrari_necunoscute = True
			if self._inregistrari_delta is not None:
				self._inregistrari_delta_eroare = True
			else:
				self._reiaInregistrari()

	def utilizator(self):
		"""(name, uid, gid) of the non-root user, or None if the image does not have it."""
		try:
			import pwd
			p = pwd.getpwnam(UTILIZATOR)
		except (ImportError, KeyError):
			return None
		return (UTILIZATOR, p.pw_uid, p.pw_gid) if p.pw_uid != 0 else None

	def dosare(self, utilizator=None, curata=True):
		"""Data folder (cookies and application data, on disk) and cache (in memory), created as needed and
		given to the non-root user, if any. Cache over CACHE_MAXIM_KB is cleared (no browser is running
		now: Controller._start checked)."""
		if curata:
			curata_cache(DOSAR_CACHE)
		for d in (DOSAR_ACASA, DOSAR_DATE, DOSAR_CACHE):
			try:
				if not os.path.isdir(d):
					os.makedirs(d, 0o700)
				if utilizator is not None:
					os.chown(d, utilizator[1], utilizator[2])
			except OSError as e:
				_jurnal("dosarul %s: %s" % (d, e))
		return DOSAR_DATE, DOSAR_CACHE

	def datePornire(self):
		"""System reads only on worker; active cache is not cleared here. HBQ0312A: application data is measured here too,
		and with the browser stopped, large WALs are moved to databases; what needs to be detached waits for the UI."""
		self._dateWalGeneratie = None
		try:
			self._datePeste = pregatesteDate(DOSAR_DATE)
		except Exception as e:
			_jurnal("datele aplicatiilor HbbTV nu s-au masurat: %s" % type(e).__name__)
			self._datePeste = None
		return self.utilizator(), curata_cache(DOSAR_CACHE, CACHE_MAXIM_KB, sterge=False)

	def dateOprire(self):
		"""Moves remaining WALs after exit, including the forced one, without SQLite work on the interface."""
		from Tools.HdsFirScurt import FirScurt
		generatie = self._dateWalGeneratie = object()
		dosar = DOSAR_DATE

		def ocupat(cale):
			return self._dateWalGeneratie is not generatie or posesorViu(cale)

		def lucru():
			try:
				if not ocupat(dosar):
					treceWal(dosar, posesor=ocupat, maxim_kb=0)
			except Exception as e:
				_jurnal("WAL HbbTV dupa iesire: %s" % type(e).__name__)

		try:
			self._dateWalFir = FirScurt(lucru, nume="HdsHbbtvWal")
		except Exception as e:
			_jurnal("WAL HbbTV lucrator: %s" % type(e).__name__)

	def dosarePornire(self, utilizator, marime):
		"""On UI, after browser re-verification: detach old cache atomically."""
		_cereStergereaCache()
		if marime > CACHE_MAXIM_KB and os.path.isdir(DOSAR_CACHE):
			with _cacheLacat:
				if len(_cacheDesprinse) >= 2:
					raise OSError('curatarea anterioara a cache-ului nu s-a terminat')
			import tempfile
			vechi = tempfile.mkdtemp(prefix='.hds-hbbtv-cache-', dir=os.path.dirname(DOSAR_CACHE))
			try:
				os.rmdir(vechi)
				os.replace(DOSAR_CACHE, vechi)
			except OSError:
				if os.path.isdir(vechi):
					os.rmdir(vechi)
				raise
			_cereStergereaCache(vechi)
		# HBQ0312A: data over limit, selected on worker; here the browser has just been re-verified as stopped.
		peste, self._datePeste = getattr(self, "_datePeste", None), None
		if peste and peste[2]:
			try:
				desprindeDate(DOSAR_DATE, peste[2])
			except OSError as e:
				_jurnal("datele aplicatiilor HbbTV: %s" % type(e).__name__)
		return self.dosare(utilizator, curata=False)

	# ------------------------------------------------ state for H3 layer

	def canal_curent(self):
		"""(reference of the played channel as text, its name) or ("", "")."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return "", ""
		nume = ""
		try:
			from enigma import eServiceCenter
			info = eServiceCenter.getInstance().info(ref)
			nume = info.getName(ref) if info is not None else ""
		except Exception:
			pass
		return ref.toString(), (nume or "").replace("\x86", "").replace("\x87", "")

	def lista_canale(self, limita=LISTA_MAXIM):
		"""Channels of the current bouquet from the channel list ([(reference, name)]), without folders and markers."""
		rez = []
		try:
			from enigma import eServiceCenter
			from Screens.InfoBar import InfoBar
			sl = getattr(InfoBar.instance, "servicelist", None) if InfoBar.instance is not None else None
			root = sl.getRoot() if sl is not None else None
			lst = eServiceCenter.getInstance().list(root) if root is not None else None
			for ref, nume in (lst.getContent("SN", True) if lst is not None else None) or ():
				if parte_ref(ref) is not None:
					rez.append((ref, nume or ""))
					if len(rez) >= limita:
						break
		except Exception as e:
			_jurnal("lista canalelor: %s" % e)
		return rez

	def programe_canal(self):
		"""EIT now and next for the played channel."""
		rez = []
		try:
			service = self.session.nav.getCurrentService()
			info = service.info() if service is not None else None
			for i in (0, 1):
				ev = info.getEvent(i) if info is not None else None
				if ev is None:
					continue
				varsta = 0
				try:
					p = ev.getParentalData()
					r = p.getRating() if p is not None else 0
					varsta = r + 3 if 0 < r <= 0x0F else 0
				except Exception:
					pass
				rez.append({"nume": ev.getEventName() or "", "scurt": ev.getShortDescription() or "",
					"lung": ev.getExtendedDescription() or "", "inceput": int(ev.getBeginTime()),
					"durata": int(ev.getDuration()), "id": int(ev.getEventId()), "varsta": varsta})
		except Exception as e:
			_jurnal("EIT: %s" % e)
		return rez

	def config_hbbtv(self):
		limba, audio, sub, model, versiune = "ro_RO", (), (), "", ""
		try:
			from Components.Language import language
			limba = language.getLanguage() or limba
		except Exception:
			pass
		try:
			from Components import HdsPisteLimbi as PL
			audio, sub = PL.preferinteAudio(), PL.preferinteSubtitrare()
		except Exception:
			pass
		try:
			from Components.About import about
			model, versiune = about.getModel(), about.getImageVersionString()
		except Exception:
			pass
		livrare = ["DVB_S"]
		try:
			from Components.NimManager import nimmanager
			for tip, nume in (("DVB-C", "DVB_C"), ("DVB-T", "DVB_T")):
				if nimmanager.hasNimType(tip):
					livrare.append(nume)
		except Exception:
			pass
		return config_hbbtv(limba, audio, sub, model, versiune, self.memorie_libera_kb(), livrare)

	def zap_la(self, ref):
		"""Channel requested by the application, via the channel list (so the last channel and its history remain up to date) when it is in it."""
		from enigma import eServiceReference
		r = eServiceReference(ref)
		try:
			from Screens.InfoBar import InfoBar
			sl = getattr(InfoBar.instance, "servicelist", None) if InfoBar.instance is not None else None
			if sl is not None:
				sl.setCurrentSelection(r)
				ales = sl.getCurrentSelection()
				if ales is not None and ales.toString() == r.toString():
					sl.zap()
					return True
		except Exception as e:
			_jurnal("zap prin lista: %s" % e)
		self.session.nav.playService(r)
		return True

	def zap_urmator(self, inainte=True):
		"""nextChannel/prevChannel: like P+/P- in the bar (next/previous channel in the bouquet)."""
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is None:
			return False
		if inainte:
			InfoBar.instance.zapDown()
		else:
			InfoBar.instance.zapUp()
		return True

	# ------------------------------------------------ <video> HTML5: decoder loan (Components/HdsDecodorWeb.py)

	def _notificator(self, fd, functie):
		from enigma import eSocketNotifier
		n = eSocketNotifier(fd, 1)       # POLLIN
		n.callback.append(lambda *_: functie())
		return n

	def decodor_porneste(self, asculta):
		"""Loan server -> socket path, or None (image without hdsnav or server not starting)."""
		self.decodor_opreste()
		u = self.utilizator()
		if u is None:
			return None
		from Components import HdsDecodorWeb as D
		if D.webkit_cu_video(numai_stiut=True) is False:
			return None                  # WebKit without video (or without /usr/bin/env): browser starts as before
		# None (startup search still works): server starts; on a WebKit without video no one requests it.
		s = D.Server(asculta, self._notificator, u[1], u[2])
		cale = s.porneste()
		self._decodor = s if cale else None
		return cale

	def decodor_citeste_ramase(self):
		server = getattr(self, "_decodor", None)
		if server is not None:
			server.citeste_ramase()

	def decodor_cere_oprire(self):
		server = getattr(self, "_decodor", None)
		return server.cere_oprire() if server is not None else False

	def decodor_opreste(self):
		"""Server stopped, devices back to root, hdsnav processes left with them open are stopped."""
		s, self._decodor = getattr(self, "_decodor", None), None
		if s is not None:
			s.opreste()
		from Components import HdsDecodorWeb as D
		u = self.utilizator()
		D.ia_inapoi(u[1] if u else None)

	def decodor_drept(self, da):
		u = self.utilizator()
		if u is None:
			return False
		from Components import HdsDecodorWeb as D
		if da:
			return D.da_drept(True, u[2])
		D.ia_inapoi(u[1])
		return True

	def decodor_memorie_ok(self):
		"""On HiSilicon boards with showiframe (lib/dvb/hdspazavideo.h): False only when vmallocinfo shows ES memory
		mapping is missing (first write to video0/audio0 would be an Oops). On other boards: True."""
		if not os.path.isdir("/proc/hisi/msp"):        # HdsEcranNegru.HISI_DIR: not HiSilicon.
			return True
		from Components import HdsPlatforma, HdsMemorieDriver
		if not HdsPlatforma.cuMemorieEs() or HdsPlatforma.familiaLibreader():
			return True               # libreader family (SF8008 and others) does not have Dinobot's showiframe mapping.
		return HdsMemorieDriver.mapareEs() != 0

	def decodor_cu_imagine(self):
		"""AS136: does the decoder have frames? True/False or None (unreadable node); see decodor_cu_imagine above."""
		return decodor_cu_imagine()

	def decodor_la_pornire(self):
		"""At enigma2 startup (after an interface crash): video0/audio0 back to root; WebKit with video is searched on a separate
		thread (~0.9 s), so that for the first application the response is ready."""
		from Components import HdsDecodorWeb as D
		u = self.utilizator()
		D.recupereazaLaPornire(u[1] if u else None)

	def decodor_pregatit(self):
		from Components import HdsDecodorWeb as D
		return D.recuperareGata()

	def opreste_serviciu(self):
		"""video/broadcast stop(), setChannel(null), an application independent of the channel: the channel stops. -> reference."""
		ref = self.ref_curent()
		if ref:
			self.session.nav.stopService()
		return ref

	def porneste_serviciu(self, ref):
		from enigma import eServiceReference
		self.session.nav.playService(eServiceReference(ref))

	def mesaj(self, text):
		from Screens.MessageBox import MessageBox
		try:
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=6)
		except Exception as e:
			_jurnal("mesaj: %s; queued after the current dialog" % e.__class__.__name__)
			try:
				from Tools import Notifications
				Notifications.AddPopup(text, MessageBox.TYPE_INFO, 6, id="hds-hbbtv-status")
			except Exception as pending:
				_jurnal("queued HbbTV message: %s" % pending.__class__.__name__)

	def arata_incarcare(self, da, text=None):
		"""Small "application starting" window (non-modal: bar and its keys remain active); text:
		other (loading carousel), None = the usual one."""
		if da:
			if getattr(self, "_incarcare", None) is None:
				self._incarcare = self.session.instantiateDialog(_ecrane()[0])
			try:
				self._incarcare["text"].setText(text or (_("HbbTV: se pornește aplicația canalului...") + "\n" +
					_("EXIT: renunță")))
			except Exception as e:
				_jurnal("fereastra mica: %s" % e)
			self._incarcare.show()
		elif getattr(self, "_incarcare", None) is not None:
			d, self._incarcare = self._incarcare, None
			d.hide()
			self.session.deleteDialog(d)

	def text_incarcare(self, text):
		"""Small window with the given text (loading carousel)."""
		self.arata_incarcare(True, text)

	def carusel(self, aplicatie, ref):
		"""Application carousel session on the played channel (Components/HdsCaruselServer.SesiuneCarusel, not started):
		demux and PMT PID of the played service (HdsAnalizaFlux.parametri), onid/tsid/sid from reference."""
		from Components import HdsAnalizaFlux as AF
		r = parte_ref(ref)
		if r is None:
			return None
		p = AF.parametri(self.session.nav.getCurrentService(), ref)
		return _server().SesiuneCarusel(p.get("demux"), p.get("pmt_pid"), r["onid"], r["tsid"], r["sid"], aplicatie)

	def redeseneaza(self):
		"""After enigma2 took back fb0: a transparent window over the whole screen, shown and hidden after
		CURAT_MS (two drawings, so both screen pages), so that nothing from the page remains on screen. A window
		from a previous redraw, still shown, is hidden first."""
		if getattr(self, "_curat", (None, None))[0] is not None:
			self._curat[1].stop()
			self._dupaCurat()
		try:
			d = self.session.instantiateDialog(_ecrane()[1])
			d.show()
		except Exception as e:
			_jurnal("redesenare: %s" % e)
			return
		# clock and window remain held here until hidden (an eTimer without reference would be deleted before).
		self._curat = (d, self.ceas(self._dupaCurat))
		self._curat[1].start(CURAT_MS, True)

	def _dupaCurat(self):
		d = getattr(self, "_curat", (None, None))[0]
		try:
			if d is not None:
				d.hide()
				self.session.deleteDialog(d)
		except Exception as e:
			_jurnal("redesenare: %s" % e)
		self._curat = (None, None)


_ECRANE = []


def _ecrane():
	"""Windows (made once, at first use): HdsHbbtvIncarcare (small, top right) and HdsHbbtvCurat (transparent,
	full screen). The skin can provide them; otherwise those from here, based on screen size."""
	if _ECRANE:
		return _ECRANE
	from enigma import getDesktop
	from Screens.Screen import Screen
	from Components.Label import Label
	s = getDesktop(0).size()
	latime, inaltime = s.width(), s.height()
	k = latime / 1920.0
	lw, lh = int(820 * k), int(140 * k)

	class HdsHbbtvIncarcare(Screen):
		skin = """<screen name="HdsHbbtvIncarcare" position="%d,%d" size="%d,%d" backgroundColor="#20101820" flags="wfNoBorder">
			<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00f0f0f0" transparent="1" valign="center" />
		</screen>""" % (latime - lw - int(60 * k), int(50 * k), lw, lh, int(20 * k), int(10 * k), lw - int(40 * k),
			lh - int(20 * k), int(28 * k))

		def __init__(self, session):
			Screen.__init__(self, session)
			self["text"] = Label(_("HbbTV: se pornește aplicația canalului...") + "\n" + _("EXIT: renunță"))

	class HdsHbbtvCurat(Screen):
		skin = """<screen name="HdsHbbtvCurat" position="0,0" size="%d,%d" backgroundColor="#ff000000" flags="wfNoBorder" />""" % (
			latime, inaltime)

	_ECRANE[:] = [HdsHbbtvIncarcare, HdsHbbtvCurat]
	return _ECRANE


def _intreg(text, implicit=None):
	try:
		return int(text)
	except (TypeError, ValueError):
		return implicit


class Controlor(object):
	"""HbbTV application started on RED (only one). It is also the browser listener (launcher.Listener)."""

	def __init__(self, mediu):
		self.m = mediu
		self.nav = None
		self.ref = ""
		self.autostart = False
		self.aratat = False
		self._taste = False
		self._mesaj = None
		self._ceas = mediu.ceas(self._verifica)
		self._recuperareCeruta = None
		self._ceas_recuperare = mediu.ceas(self._verificaRecuperare)
		self._ceas_rosu = mediu.ceas(self._trimiteRosu)
		self._ceas_rosu_urma = mediu.ceas(self._urmaresteRosu)   # Tracked RED, at ROSU_PAS_MS
		self._ceas_arata = mediu.ceas(self._termenArata)
		self._ceas_automat = mediu.ceas(self._verificaAutomat)
		# RED pressed before channel AIT (ait_in_asteptare): {"ref", "at", "bar"} while waiting; channels on which AIT
		# did not arrive in ROSU_ASTEAPTA_AIT_MS (there the key is not held until their AIT is read once)
		self._rosu_ait = None
		self._ait_lipsa = set()
		self._ceas_rosu_ait = mediu.ceas(self._verificaRosuAit)
		self._rosu_dupa_oprire = None
		self._ceas_rosu_oprire = mediu.ceas(self._verificaRosuDupaOprire)
		self._ev_canal = mediu.evenimente()
		self._ev_ait, self._ev_eit = self._din_mediu("evenimente_info", ((), ()))
		self._video_pus = None            # video window written by us (720x576); None = full screen.
		self._automat_refuzat = None      # channel on which autostart is no longer attempted (until next zap).
		self._ascultare_automata = False
		self._desen_procesor = False      # GL crashed once: subsequent applications start directly on the processor
		# reason: research on its thread, message waiting for it, last reason (web).
		self._diag = None
		self._motiv_asteapta = None
		self._ceas_motiv = mediu.ceas(self._verificaMotiv)
		self._ultima = None
		# carousel (application only via DSM-CC): session lasts as long as it loads and runs (not in _void).
		self._car = None
		self._car_asteapta = None      # {"res", "ref", "start"} while waiting for the startup file.
		self._pregatirePornire = None
		self._car_text = None
		self._ceas_carusel = mediu.ceas(self._verificaCarusel)
		# application movies (A/V object): position clock and player events.
		self._ceas_av = mediu.ceas(self._avPas)
		self._av_ev = self._din_mediu("av_evenimente", {}) or {}
		self._ceas_anunt = mediu.ceas(self._anuntFilm)   # HBL1: reason for crashed video, in page, after ANUNT_FILM_MS
		self._ceas_incarca = mediu.ceas(self._filmSeIncarca)   # AS136: movie is loading, while decoder has no image.
		self._film_anunturi = 0
		self._gol()

	def _gol(self):
		"""State of H3 layer (application, mask, channel stopped by it, zap requested by it)."""
		self.strat = False             # JS layer is in the page ("HBBTV layer 1")
		self._bc_stare = None
		self.masca = None              # Keyset mask (None: no layer, keys as in H2).
		self.pornita = False           # first page arrived
		self._refuz_decodor_spus = None  # HBW1: last decoder refusal written in log (_refuzDecodor).
		self._asteapta_arata = False   # first page arrived hidden, waiting for show()
		self._arata_cerut = False      # show() arrived before first page or while bar was not free.
		self._rosu_in_asteptare = False
		self._rosu_de_trimis = False    # AUTOSTART: VK_RED still to be sent (once).
		self._aratata_vreodata = False  # called show() at least once (otherwise, hidden, receives only colors).
		self.aplicatie = None          # (org, id) from AIT; None for an independent application started from http.
		self.legata = True             # broadcast-related
		self.serviciu_oprit = None     # reference of the channel stopped by the application
		self._zap = None               # zap requested by application, waiting for new channel AIT.
		self._ignora_pana = 0
		self.fereastra = None          # position and size of video/broadcast (1280x720 CSS points).
		self.ecran_intreg = False
		self._inchidere = False        # close() requested: full screen image, before clearing the layer.
		self.video_legat = False       # video/broadcast bound to channel (bindToCurrentChannel / setChannel), without release.
		self.fundal = False            # started automatically, not yet seen (no keys, no screen, show() remembered).
		self._zap_om = None            # zap done by human with application kept, waiting for new channel AIT.
		self._programe = None
		self._ccid = {}
		self._url = ""                 # startup address (for reloading without VK_RED).
		self._tasta_pornire, self._masca_tasta = KEY_RED, MASCA_RED   # start key sent by receiver (tasta_pornire)
		self._rosu_trimis_la = None    # when VK_RED sent by receiver left (not by human).
		self._aplicatie_noua_la = None # when createApplication() started a new application, until its document.
		self._reluata = False         # reloaded without VK_RED (only once).
		self._rosu_urmarit = None      # VK_RED sent by receiver, tracked on screen: {void, sign, steps, seen}.
		self._agent = ""               # HbbTV part of the current application's User-Agent.
		self._profil = None            # profile (HdsHbbtvAplicatii.alege_agent), or None.
		self._cheie_trad = None        # startup key for text translation (traducere_hbbtv_web.py).
		self._av = None                # movie started by the application (A/V object), see _avPorneste
		self._av_fereastra = None      # position and size of A/V object (1280x720 CSS points).
		self._av_ecran_intreg = False
		self._av_piste = None          # last audio tracks sent to page
		# <video> HTML5 (HVA-075): decoder lent to WebKit, see laDecodorCere
		self._decodor_imprumutat = False
		self._dec_fereastra = None     # rectangle of the <video> element (1280x720 CSS points)
		self._canal_dupa_decodor = False  # release() arrived while <video> held the decoder: channel starts at "ready".
		self._anunt_film = None        # HBL1: {"key", "url"} reason for movie crash before first image, to be announced.
		self._anuntate = set()         # addresses of movies whose reason has been announced (once per address, as long as the application lasts).

	def _din_mediu(self, nume, implicit, *argumente):
		"""A method of the Environment that might be missing (Test environments in H2 do not have the H3 part)."""
		f = getattr(self.m, nume, None)
		if f is None:
			return implicit
		try:
			return f(*argumente)
		except Exception as e:
			_jurnal("%s: %s" % (nume, e))
			return implicit

	def _timp(self):
		return self._din_mediu("timp", time.time())

	def _agentPentru(self, url):
		"""(HbbTV part of User-Agent, profile or None); Old test environments: receiver agent."""
		r = self._din_mediu("agent_pentru", None, url)
		if isinstance(r, tuple) and len(r) == 2 and r[0]:
			return r[0], r[1]
		return self.m.agent(), None

	def _config(self):
		"""Configuration/LocalSystem for the page (with profile values, if any)."""
		c = self._din_mediu("config_hbbtv", {})
		c = _aplicatii().config_cu_profil(c, self._profil) if self._profil else c
		info = self._infoCarusel()
		c = dict(c, broadcast=self._broadcast())
		return dict(c, carusel=info) if info else c

	def _configPagina(self):
		"""_config, with "translation" ({port, key}) when "Translate HbbTV" is on; only for stdin (_send)."""
		c = self._config()
		t = traducere_pagina(self._cheie_trad)
		return dict(c, traducere=t) if t else c

	def _laTraducere(self, element=None):
		"""a translation setting has changed (Components/HdsTraducereTexte.ascultaSchimbarile): config again."""
		if self.nav is not None and self.strat:
			self._trimite("config")

	# ------------------------------------------------ RED

	def pornesteAdresa(self, adresa, ecran):
		"""Application requested by a plugin via URL, on the same HbbTV engine of the image."""
		from urllib.parse import urlsplit
		import weakref
		if not isinstance(adresa, str) or not adresa or len(adresa) > 8192 or any(ord(c) < 32 for c in adresa):
			self.m.mesaj(_("Adresa aplicației HbbTV nu este validă."))
			return None
		try:
			url = urlsplit(adresa)
			buna = url.scheme.lower() in ("http", "https") and bool(url.hostname) and url.port != 0
		except ValueError:
			buna = False
		if not buna:
			self.m.mesaj(_("Adresa aplicației HbbTV nu este validă."))
			return None
		if not self._din_mediu("hbbtv_pornit", True):
			self.m.mesaj(_("HbbTV este oprit din setările navigatorului."))
			return None
		if self._din_mediu("in_standby", False):
			return None
		if (self.nav is not None or self.inPregatire() or self._car_asteapta is not None or self._rosu_ait is not None or
				self.m.lansator().activ() is not None):
			self.m.mesaj(_("Navigatorul web e deschis. Închide-l, apoi deschide din nou aplicația."))
			return None
		if self.m.in_timeshift():
			self.m.mesaj(text_mesaj(TIMESHIFT, _))
			return None
		motiv = self._pazaRosu()
		if motiv:
			self.m.mesaj(text_mesaj(motiv, _))
			return None
		self.m._cadru_extern = weakref.ref(ecran)
		try:
			self._porneste(adresa, {"autostart": False}, self._din_mediu("ref_curent", ""))
		except Exception:
			if self.nav is not None:
				self.inchide(motiv="pornire externa esuata")
			else:
				self.laOprit("pornire")
			raise
		return self.nav

	def rosu(self, bara=None):
		"""RED key on live TV: 1 if it did something (starts, shows the autostarted application or says why
		not), 0 otherwise. With HbbTV off in settings: 0 (key continues, nothing starts)."""
		if not self._din_mediu("hbbtv_pornit", True):
			return 0
		if self._pregatirePornire is not None:
			return 1
		if self._car_asteapta is not None:
			return 1                               # application is already loading from carousel.
		if self._rosu_ait is not None:
			return 1                               # RED remembered until channel AIT arrives.
		if self.nav is not None:
			if self._inchidere:
				if self._rosu_dupa_oprire is None:
					ref = self._din_mediu("ref_curent", "")
					if ref:
						self._rosu_dupa_oprire = {"ref": ref, "la": self._timp(), "bara": bara}
						self._ceas_rosu_oprire.start(ROSU_AIT_PAS_MS, False)
						_jurnal("ROSU asteapta inchiderea navigatorului anterior")
			elif self.fundal:
				self._dezvaluie()
			elif self.strat and self.pornita and not self.aratat and not self._asteapta_arata:
				# application hidden (has not shown or called hide()) with mask without RED: human's RED still to it.
				self._rosu_trimis_la = None
				self.nav.tasta(KEY_RED, 1)
				self.nav.tasta(KEY_RED, 0)
			return 1
		try:
			rez, ref = self.m.rezumat_canal()
		except Exception as e:
			_jurnal("AIT-ul canalului: %s" % e)
			return 0
		if self._asteaptaAit(rez, ref, bara):
			return 1
		fel, url = hotarare_rosu(rez, self.m.in_timeshift(bara))
		if fel == NIMIC:
			return 0
		if fel in (PORNESTE, CARUSEL):
			fel = self._pazaRosu() or fel
		if fel == CARUSEL:
			fel = self._pornesteCarusel(rez, ref)
			if fel is None:
				return 1                           # carousel is loading; browser starts from _verifyCarousel.
		if fel != PORNESTE:
			_jurnal("ROSU: %s" % fel)
			self.m.mesaj(text_mesaj(fel, _))
			if fel == CARUSEL or fel.startswith("carusel-"):
				self._noteazaUltima(fel, TEXTE[fel])
			return 1
		self._porneste(url, rez, ref)
		return 1

	def _asteaptaAit(self, rez, ref, bara):
		"""RED pressed while played channel AIT is not read yet (ait_in_asteptare): key is remembered and
		_checkRosuAit starts the application when AIT arrives. False (as before) in timeshift and on the channel where AIT
		did not arrive last time in ROSU_ASTEAPTA_AIT_MS (until it reads it once)."""
		if not ait_in_asteptare(rez):
			self._ait_lipsa.discard(ref)           # AIT arrived eventually: next time key is held again.
			return False
		if not ref or ref in self._ait_lipsa or self.m.in_timeshift(bara):
			return False
		self._rosu_ait = {"ref": ref, "la": self._timp(), "bara": bara}
		_jurnal("ROSU inainte de AIT-ul canalului (PID %s): tinut minte" % rez.get("pid"))
		self._ceas_rosu_ait.start(ROSU_AIT_PAS_MS, False)
		return True

	def _verificaRosuAit(self):
		"""At ROSU_AIT_PAS_MS while RED is remembered: AIT read -> rosu() again (starts application, or shows the one started
		automatically); other channel, standby, HbbTV stopped or another window opened over the bar (user pressed MENU,
		OK... in the meantime) -> give up; ROSU_ASTEAPTA_AIT_MS passed without AIT -> give up, and on this channel the key
		is not held until its AIT is read once."""
		w = self._rosu_ait
		if w is None:
			self._ceas_rosu_ait.stop()
			return
		motiv = None
		if self._din_mediu("ref_curent", w["ref"]) != w["ref"]:
			motiv = "canalul schimbat"
		elif self._din_mediu("in_standby", False):
			motiv = "standby"
		elif not self._din_mediu("hbbtv_pornit", True):
			motiv = "HbbTV oprit din setari"
		elif not self._din_mediu("bara_libera", True):
			motiv = "alta fereastra peste bara"
		rez = None
		if motiv is None:
			try:
				rez = self.m.rezumat_canal()[0]
			except Exception as e:
				_jurnal("AIT-ul canalului: %s" % e)
				motiv = "eroare"
		trecut = self._timp() - w["la"]
		if motiv is None and ait_in_asteptare(rez):
			if trecut * 1000 < ROSU_ASTEAPTA_AIT_MS:
				return
			self._ait_lipsa.add(w["ref"])
			motiv = "AIT-ul nu a venit in %d s" % (ROSU_ASTEAPTA_AIT_MS // 1000)
		self._ceas_rosu_ait.stop()
		self._rosu_ait = None
		if motiv is not None:
			_jurnal("ROSU tinut minte: renuntat (%s)" % motiv)
			if w["ref"] in self._ait_lipsa and motiv.startswith("AIT-ul"):
				# HBL1: PMT (read, so signal is coming) announces application, but AIT does not arrive; human finds out why.
				self.m.mesaj(text_mesaj("ait-lipsa", _))
				self._noteazaUltima("ait-lipsa", TEXTE["ait-lipsa"])
			return
		_jurnal("AIT-ul canalului citit dupa %.1f s: ROSU-ul tinut minte merge mai departe" % trecut)
		self.rosu(w["bara"])

	def _anuleazaRosuDupaOprire(self):
		self._ceas_rosu_oprire.stop()
		self._rosu_dupa_oprire = None

	def _verificaRosuDupaOprire(self):
		"""A single press, at most four seconds; starts only after releasing the old browser."""
		w = self._rosu_dupa_oprire
		if w is None:
			self._ceas_rosu_oprire.stop()
			return
		motiv = None
		if self._din_mediu("ref_curent", "") != w["ref"]:
			motiv = "canalul schimbat"
		elif self._din_mediu("in_standby", False) or self._din_mediu("in_timeshift", False):
			motiv = "standby sau timeshift"
		elif not self._din_mediu("hbbtv_pornit", True):
			motiv = "HbbTV oprit din setari"
		elif not self._din_mediu("bara_libera", True):
			motiv = "alta fereastra peste bara"
		elif not 0 <= self._timp() - w["la"] < 4:
			motiv = "termenul inchiderii depasit"
		if motiv is None and self.nav is not None and self._inchidere:
			return
		self._anuleazaRosuDupaOprire()
		if motiv is not None:
			_jurnal("ROSU dupa inchidere: renuntat (%s)" % motiv)
			return
		self.rosu(w["bara"])

	def _pazaRosu(self):
		"""RED pressed by user: running recording or too little memory stop start with a clear
		message (timeshift is told by hotarare_rosu). None: can start."""
		if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
			return "inregistrare"
		self._memoriePutina()
		return None

	def _memoriePutina(self):
		"""NAV10: below MEMORIE_ROSU_KB (with swap) application starts anyway; only announcement for stick."""
		if pePC():
			return
		mem = self._din_mediu("memorie_cu_swap_kb", None)
		if mem is None:
			mem = self._din_mediu("memorie_libera_kb", None)
		if isinstance(mem, int) and mem < MEMORIE_ROSU_KB:
			_jurnal("memorie %d kB (cu swap), sub pragul de pornire: porneste oricum" % mem)
			self._din_mediu("anunta_memorie_putina", None)

	# ------------------------------------------------ DSM-CC carousel

	def _infoCarusel(self):
		""""carousel" for page configuration (HdsCaruselServer.SesiuneCarusel.info), or None."""
		car = getattr(self, "_car", None)
		if car is None:
			return None
		try:
			return car.info()
		except Exception as e:
			_jurnal("caruselul: %s" % e)
			return None

	def _pornesteCarusel(self, rez, ref):
		"""RED on an application only via carousel: carousel session starts (reader and server), small window says
		it's loading, EXIT and zap give up; _verifyCarousel starts browser. -> None when started, otherwise message
		key (CAROUSEL: carousel is on another service or application has no transport via carousel)."""
		if self.m.lansator().activ() is not None:
			return "ocupat"
		a = rez.get("aleasa") or {}
		t = ([x for x in a.get("transporturi") or () if x.get("protocol") == _hbbtv().PROTOCOL_CARUSEL] or [None])[0]
		if t is None or t.get("la_distanta"):
			return CARUSEL
		car = self._din_mediu("carusel", None, a, ref)
		if car is None:
			return "carusel-eroare"
		try:
			car.porneste()
		except Exception as e:
			_jurnal("caruselul nu a pornit: %s" % e)
			return "carusel-eroare"
		self._car = car
		self._car_asteapta = {"rez": rez, "ref": ref, "inceput": self._timp()}
		self._car_text = None
		_jurnal("ROSU: aplicatia se incarca din carusel")
		self._legaTaste(True)                  # EXIT renunta
		self.m.asculta_nav(self._evenimentCanal, True)
		self._textCarusel({})
		self._ceas_carusel.start(CARUSEL_PAS_MS, False)
		return None

	def _textCarusel(self, st):
		text = text_carusel(st.get("module_gata"), st.get("module"), _)
		if text != self._car_text:
			self._car_text = text
			self._din_mediu("text_incarcare", None, text)

	def _verificaCarusel(self):
		"""At CARUSEL_PAS_MS while application loads from carousel (thread enigma2): text with parts arrived; start
		file ready -> browser; otherwise, at what doesn't work, a message and carousel stops."""
		w = self._car_asteapta
		if w is None or self._car is None:
			self._ceas_carusel.stop()
			return
		try:
			r = self._pasCarusel(w)
		except Exception as e:
			_jurnal("caruselul: %s" % e)
			r = ("carusel-eroare", "eroare")
		if r is None:
			return
		self._ceas_carusel.stop()
		if r != PORNESTE:
			self._anuleazaCarusel(r[0], r[1])
			return
		if self.m.lansator().activ() is not None:
			self._anuleazaCarusel("ocupat", "alt navigator deschis")
			return
		self._car_asteapta = None
		_jurnal("caruselul are pornirea (%.1f s); navigatorul porneste" % (self._timp() - w["inceput"]))
		self._porneste(self._car.adresa(), w["rez"], w["ref"])

	def _pasCarusel(self, w):
		"""A step of waiting: None (waiting), STARTS, or (message key or None, reason from log)."""
		if self._din_mediu("ref_curent", w["ref"]) != w["ref"]:
			return None, "canalul schimbat"
		if self._din_mediu("in_standby", False) or self._din_mediu("in_timeshift", False):
			return None, "standby sau timeshift"
		if not self._din_mediu("hbbtv_pornit", True):
			return None, "HbbTV oprit din setari"
		if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
			return "inregistrare", "inregistrare"
		st = self._car.stare() or {}
		trecut = self._timp() - w["inceput"]
		nu_vine = "carusel-semnal" if st.get("sectiuni") else "carusel-criptat"
		if st.get("faza") == "eroare":
			return "carusel-eroare", "eroare la citire"
		if st.get("prea_mare"):
			return "carusel-prea-mare", "prea mare"
		if st.get("faza") == "fara_carusel":
			if st.get("motiv") in ("pmt", "pista"):
				return "carusel-eroare", "fara " + st.get("motiv")
			return nu_vine, "fara DSI"
		if st.get("pornire") and (st.get("complet") or trecut >= TERMEN_CARUSEL_S):
			return PORNESTE
		if st.get("complet"):
			return "carusel-fara-pornire", "fara fisierul de pornire"
		if trecut >= TERMEN_CARUSEL_S:
			return nu_vine, "termen"
		self._textCarusel(st)
		return None

	def _anuleazaCarusel(self, mesaj=None, motiv=""):
		"""Loading from carousel stops before browser: session (reader, server, folder), keys, channel
		listening, small window; message (key from TEXTS) is shown and remains for web."""
		self._ceas_carusel.stop()
		self._car_asteapta = None
		self._opresteCarusel()
		if self.nav is None:
			self._legaTaste(False)
			self.m.asculta_nav(self._evenimentCanal, False)
			self.m.arata_incarcare(False)
		_jurnal("caruselul oprit inainte de pornire (%s)" % (motiv or mesaj or "-"))
		if mesaj:
			self.m.mesaj(text_mesaj(mesaj, _))
			self._noteazaUltima(mesaj, TEXTE.get(mesaj, ""))

	def _opresteCarusel(self):
		car, self._car = self._car, None
		self._car_text = None
		if car is not None:
			try:
				car.opreste()
			except Exception as e:
				_jurnal("oprirea caruselului: %s" % e)

	def inPregatire(self):
		"""An application was asked for and its browser has not started yet."""
		return self._pregatirePornire is not None or self._recuperareCeruta is not None

	def _anuleazaPregatirea(self):
		stare, self._pregatirePornire = self._pregatirePornire, None
		if stare is not None:
			if stare.get('lucrare') is not None:
				stare['lucrare'].opreste()
			self.m.asculta_nav(self._evenimentCanal, False)
			self._legaTaste(False)
			self.m.arata_incarcare(False)

	def _porneste(self, url, rez, ref, automat=False):
		if not self._din_mediu("decodor_pregatit", True):
			self._recuperareCeruta = (url, rez, ref, automat, self._timp())
			self._ceas_recuperare.start(100, True)
			if not automat:
				self.m.arata_incarcare(True)
				self._legaTaste(True)
			return
		prepara = getattr(self.m, 'datePornire', None)
		if not callable(prepara):
			return self._pornestePregatit(url, rez, ref, automat)
		if self._pregatirePornire is not None:
			return
		if self.m.lansator().activ() is not None:
			return self._pornestePregatit(url, rez, ref, automat)
		from Components.HdsPazaModel import LucrareFundal
		stare = self._pregatirePornire = {}
		def gata(date, eroare):
			if self._pregatirePornire is not stare:
				return
			self._anuleazaPregatirea()
			if eroare:
				if not automat:
					self.m.mesaj(_("Nu am putut pregăti fișierele aplicației HbbTV. Încearcă din nou."))
				return
			if (self.m.lansator().activ() is not None or self._din_mediu('ref_curent', '') != ref or
					not self._din_mediu('hbbtv_pornit', True) or self._din_mediu('in_standby', False)):
				return
			try:
				u, marime = date
				dosare = self.m.dosarePornire(u, marime)
				self._pornestePregatit(url, rez, ref, automat, (u,) + tuple(dosare))
			except Exception as e:
				_jurnal('pregatirea HbbTV: %s' % type(e).__name__)
				if not automat:
					self.m.mesaj(_("Nu am putut pregăti fișierele aplicației HbbTV. Încearcă din nou."))
		try:
			if not automat:
				self._legaTaste(True)
				self.m.arata_incarcare(True)
			self.m.asculta_nav(self._evenimentCanal, True)
			stare['lucrare'] = LucrareFundal(prepara, gata)
		except Exception as e:
			gata(None, type(e).__name__)

	def _pornestePregatit(self, url, rez, ref, automat=False, pregatite=None):
		if not self._din_mediu("decodor_pregatit", True):
			self._recuperareCeruta = (url, rez, ref, automat, self._timp())
			self._ceas_recuperare.start(100, True)
			if not automat:
				self.m.arata_incarcare(True)
				self._legaTaste(True)
			return
		L = self.m.lansator()
		if L.activ() is not None:
			if not automat:
				self.m.mesaj(text_mesaj("ocupat", _))
			return
		if pregatite is None:
			utilizator = self.m.utilizator()
			date, cache = self.m.dosare(utilizator)
		else:
			utilizator, date, cache = pregatite
		self._gol()
		if self._motiv_asteapta is not None:
			self._motiv_asteapta["arata"] = False   # previous application message no longer appears over the new one.
		self.fundal = bool(automat)
		self.ref = ref
		self._url = url
		self._cheie_trad = secrets.token_urlsafe(18)
		_asculta_traducerea(self)
		self._agent, self._profil = self._agentPentru(url)
		albastru = self._din_mediu("tasta_pornire", "rosu", url) == "albastru"
		self._tasta_pornire, self._masca_tasta = (KEY_BLUE, MASCA_BLUE) if albastru else (KEY_RED, MASCA_RED)
		self.autostart = bool(rez.get("autostart"))
		self.aratat = False
		self._mesaj = None
		a = rez.get("aleasa") or {}
		self.aplicatie = (a.get("org"), a.get("id")) if a else None
		self._nume = a.get("nume") or ""
		setari = dict(self.m.setari_navigator() or {})
		if self._desen_procesor:
			setari["desen"] = "procesor"   # GL crashed at a previous application (P1c h4-h6): directly on processor.
		hbbtv = {"agent": self._agent, "utilizator": utilizator[0] if utilizator else ""}
		if setari.pop("hbbtv_clar", False):
			# "HbbTV clear": WebKit draws at full size, without scaling on copy; stopped, nothing changes
			# (launcher remains at HBBTV_MARIRE_LA_COPIERE)
			hbbtv["marire_copiere"] = False
		cale_decodor = self._decodorPorneste()
		if cale_decodor:
			hbbtv["decodor"] = cale_decodor   # <video> on board (HVA-075): server path, in browser environment.
		self.nav = L.Navigator(self, L.MOD_HBBTV, url, setari=setari, dosar_date=date,
			dosar_cache=cache, hbbtv=hbbtv, stare_hbbtv=self._parti(lista=False))
		_jurnal("pornire (%s%s, prioritatea %s)" % ("AUTOSTART" if self.autostart else "PRESENT",
			", automata, ascunsa" if automat else "", a.get("prioritate", "-")))
		if not automat:
			self._legaTaste(True)   # started automatically: remote control remains entirely with enigma2 until RED.
		self.m.asculta_nav(self._evenimentCanal, True)
		self._ceas.start(VERIFICARE_MS, False)
		nav = self.nav
		if not nav.porneste() and self.nav is nav:
			# starts() refused without laOprit (e.g., other browser opened in the meantime).
			self.laOprit("pornire")

	def _verificaRecuperare(self):
		cerere = self._recuperareCeruta
		if cerere is None:
			return
		url, rez, ref, automat, inceput = cerere
		anulat = self._din_mediu("ref_curent", ref) != ref or not self._din_mediu("hbbtv_pornit", True)
		anulat = anulat or self._din_mediu("in_standby", False)
		gata = self._din_mediu("decodor_pregatit", True)
		termen = self._timp() - inceput >= 10.0
		if not anulat and not gata and not termen:
			self._ceas_recuperare.start(100, True)
			return
		self._recuperareCeruta = None
		if not automat:
			self.m.arata_incarcare(False)
			self._legaTaste(False)
		if anulat:
			return
		if not gata:
			_jurnal("decodorul nu a terminat recuperarea la pornire")
			if not automat:
				self.m.mesaj(text_mesaj("ocupat", _))
			return
		self._porneste(url, rez, ref, automat)

	# ------------------------------------------------ automatic startup

	def porneste_ascultarea(self):
		"""Once, at enigma2 startup (starts): played channel events for autostart."""
		if not self._ascultare_automata:
			self._ascultare_automata = True
			self.m.asculta_nav(self._evenimentAutomat, True)

	def _evenimentAutomat(self, ev):
		# called from Navigation.dispatchEvent: no exception exits.
		try:
			if ev in self._ev_canal:
				self._automat_refuzat = None   # new channel: autostart is attempted again.
				self._ceas_automat.stop()
			elif ev in self._ev_ait:
				self._ceas_automat.start(AUTOMAT_DUPA_MS, True)
		except Exception as e:
			_jurnal("pornirea automata: %s" % e)

	def laSetareaHbbtv(self, pornita):
		"""Main "HbbTV" setting changed: off -> any HbbTV application closes immediately; on -> autostart
		(if it is also on) is checked on current channel."""
		if not pornita:
			self._ceas_rosu_ait.stop()
			self._rosu_ait = None
			self._anuleazaPregatirea()
			self._ceas_automat.stop()
			if self._car_asteapta is not None:
				self._anuleazaCarusel(motiv="HbbTV oprit din setari")
			if self.nav is not None:
				self.inchide(motiv="HbbTV oprit din setari")
		else:
			self._automat_refuzat = None
			self._ceas_automat.start(AUTOMAT_DUPA_MS, True)

	def laSetareaAutomata(self, pornita):
		"""Setting changed (on TV or from web): on -> check on current channel; off -> autostarted
		application still unseen closes."""
		if pornita:
			self._automat_refuzat = None
			self._ceas_automat.start(AUTOMAT_DUPA_MS, True)
		elif self.nav is not None and self.fundal:
			self.inchide(motiv="pornirea automata oprita din setari")

	def _paza(self):
		"""Why an invisible application cannot start (or remain): "standby", "timeshift", "recording", "memory", or None.
		Memory threshold: MEMORIE_AUTOSTART_KB at startup, MEMORIE_FUNDAL_KB while running invisible."""
		if self._din_mediu("in_standby", False):
			return "standby"
		if self._din_mediu("in_timeshift", False):
			return "timeshift"
		if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
			return "inregistrare"
		mem = self._din_mediu("memorie_libera_kb", None)
		prag = MEMORIE_FUNDAL_KB if self.nav is not None else MEMORIE_AUTOSTART_KB
		if not pePC() and isinstance(mem, int) and mem < prag:
			return "memorie"
		return None

	def _verificaAutomat(self):
		"""Played channel has in AIT an AUTOSTART application with HTTP address and setting is on: starts hidden."""
		try:
			if self._pregatirePornire is not None:
				return
			virtual = self._din_mediu("canal_virtual", False)
			if self.nav is not None or not (virtual or self._din_mediu("autostart_pornit", False)):
				return
			if not self._din_mediu("hbbtv_pornit", True):
				return
			if self.m.lansator().activ() is not None:
				return                          # usual browser or CAM interface is open.
			rez, ref = self.m.rezumat_canal()
			if not ref or ref == self._automat_refuzat or not (rez or {}).get("autostart"):
				return
			fel, url = hotarare_rosu(rez, False)
			if fel != PORNESTE:
				return
			motiv = self._paza()
			if motiv:
				_jurnal("pornirea automata nu se face (%s)" % motiv)
				return
			if virtual:
				self._automat_refuzat = ref  # one visible launch per zap; EXIT keeps the application closed
			self._porneste(url, rez, ref, automat=not virtual)
		except Exception as e:
			_jurnal("pornirea automata: %s" % e)

	def _vizibil(self, da):
		f = getattr(self.nav, "vizibil", None) if self.nav is not None else None
		if f is not None:
			f(da)

	def _dezvaluie(self):
		"""RED on an autostarted application: shows immediately (if it called show()) and receives VK_RED; from here it is
		like an application started by human (keys, show() term, closing)."""
		self.fundal = False
		self._automat_refuzat = None
		self._legaTaste(True)
		self._vizibil(True)
		_jurnal("ROSU: aplicatia pornita automat se arata")
		if not self.pornita:
			# still loading: like a manual startup, laPrimaPaginaAscunsa does the rest (and RED after 1 s)
			self.autostart = True
			self.m.arata_incarcare(True)
			return
		self._rosu_de_trimis = True
		if self._arata_cerut:
			self._cereArata()                  # VK_RED to ROSU_DUPA_ARATA_MS after showing
		else:
			self._asteapta_arata = True        # application shows itself at RED (show()), otherwise closes with message.
			self._ceas_arata.start(TERMEN_ARATA_MS, True)
			self._trimiteRosu()

	def _treciInFundal(self):
		"""Zap done by human with autostart on: application hides (enigma2 takes screen and remote back,
		full screen image) and remains started, unseen, until new channel AIT."""
		if self.aratat:
			self.aratat = False
			self._arata_cerut = True           # at RED it shows again as it was.
			self.nav.ascunde()
			self._trimite("app")
			self._ev({"ev": "vizibil", "v": False})
		self.fundal = True
		self._asteapta_arata = False
		self._rosu_in_asteptare = False
		self._rosu_de_trimis = False
		self._ceas_arata.stop()
		self._ceas_rosu.stop()
		self._opresteUrmarirea()
		self._legaTaste(False)
		self.m.arata_incarcare(False)
		self._vizibil(False)
		self._aplicaFereastra()

	def _pastreazaLaZap(self):
		"""Zap done by human: True if application remains started until new channel AIT (autostart on, application
		bound to channel, from AIT, already loaded)."""
		if not (self.legata and self.aplicatie and self.pornita and not self.serviciu_oprit):
			return False
		if self._car is not None:
			return False                       # carousel is from the previous channel.
		if not self._din_mediu("autostart_pornit", False):
			return False
		if self._zap_om is None:
			_jurnal("zap facut de om: aplicatia ramane ascunsa pana la AIT-ul canalului nou")
		self._zap_om = {"inceput": self._timp()}
		self._treciInFundal()
		return True

	def _verificaZapOm(self):
		if self._zap_om is None or self.nav is None:
			return
		st = self._din_mediu("stare_ait", {}) or {}
		pid, versiune = st.get("pid", -1), st.get("versiune", -1)
		if pid == 0 or (versiune >= 0 and not semnalata(st, self.aplicatie)):
			self._zap_om = None
			self.inchide(motiv="nesemnalata in canalul nou")
			return
		if versiune >= 0:
			self._zap_om = None
			self.ref = self._din_mediu("ref_curent", self.ref)
			self._automat_refuzat = None
			_jurnal("aplicatia ramane pe canalul nou (semnalata in AIT)")
			self._trimite("app", "canal", "programe")
			self._ev({"ev": "canal-reusit"})
			return
		if self._timp() - self._zap_om["inceput"] > TERMEN_ZAP_S:
			self._zap_om = None
			self.inchide(motiv="fara AIT in canalul nou")

	def _verificaAitAcum(self):
		"""A new AIT on the same channel (other version): application bound to channel that is no longer signaled (KILL,
		removed) closes (ETSI TS 102 796 ch. 6.2.2.3)."""
		if self.nav is None or not self.legata or not self.aplicatie or self.serviciu_oprit:
			return
		st = self._din_mediu("stare_ait", {}) or {}
		if st.get("pid", -1) > 0 and st.get("versiune", -1) >= 0 and not semnalata(st, self.aplicatie):
			self.inchide(motiv="oprita de AIT (nu mai e semnalata)")

	def cedeaza(self):
		"""Usual browser, CAM interface or "Clear HbbTV data" want the place (launcher.yields): autostarted
		application still unseen stops immediately. True if place is free."""
		if self.nav is None or not self.fundal:
			return self.nav is None
		f = getattr(self.nav, "opresteAcum", None)
		self._automat_refuzat = self.ref       # does not start again on the same channel until next zap.
		self._motiv = "loc pentru alt navigator"
		if f is None:
			self.nav.opreste()
			return False
		f()
		return self.nav is None

	# ------------------------------------------------ application movies (A/V object)
	#
	# The page requests the movie via the A/V object (hds-hbbtv.js, only with a launcher that allows the "av" command): "av
	# starts <id> <base64 address> <type>". The movie runs on the receiver's player (Mediu.av_reda: 4097 service,
	# GStreamer), on the same decoder as the channel: the channel stops as in video/broadcast stop() (serviciu_oprit) and starts
	# again at bindToCurrentChannel, release, at the zap requested by the application or at its exit. Position and
	# status are read at AV_PAS_MS and sent to the page as event {"ev": "av", "id", "joc", "poz", "lung", "viteza",
	# "eroare"?}; audio tracks as {"ev": "av-piste", "id", "piste"}. Service events while the movie is running
	# (start, end, buffer, errors, missing AIT) belong to the movie, not a zap; another service started over it (zap
	# made by the user) closes the application as before, without restarting the old channel.

	def _avActiv(self):
		return self._av is not None and self._av["joc"] in AV_ACTIV

	def _avStare(self, **k):
		"""Movie state to page, with its request id (page does not mix old movies with current one)."""
		a = self._av
		if a is None:
			return
		ev = {"ev": "av", "id": a["id"], "joc": a["joc"], "poz": a["poz"], "lung": a["lung"], "viteza": a["viteza"]}
		if a["joc"] == AV_EROARE:
			ev["eroare"] = a["eroare"]
		ev.update(k)
		a["trimis_poz"], a["trimis_la"] = a["poz"], self._timp()
		self._ev(ev)

	def _laAv(self, a):
		c = av_comanda(a)
		if c is None:
			_jurnal("cererea av gresita, nefolosita")
			return
		sub, v = c
		if sub == "porneste":
			self._avPorneste(v[0], self.m.lansator().din_b64(v[1]) if v[1] != "-" else "", v[2])
		elif sub == "viteza":
			self._avViteza(v[0])
		elif sub == "cauta":
			self._avCauta(v[0])
		elif sub == "opreste":
			self._avOpreste(anunta=True)
		elif sub == "pista":
			self._avPista(v[0])
		elif sub == "calitate":
			self._avQuality(v[0], v[1])
		elif sub == "text":
			self._avText(v[0], v[1])
		elif sub == "fereastra":
			# window comes from active object and takes into account its setFullScreen (full screen: 0 0 1280 720).
			if v[0] != self._av_fereastra or self._av_ecran_intreg:
				self._av_fereastra, self._av_ecran_intreg = v[0], False
				self._aplicaFereastra()
		elif sub == "ecran-intreg":
			self._av_ecran_intreg = bool(v[0])
			self._aplicaFereastra()

	def _avPorneste(self, ident, url, tip):
		if self._decodor_imprumutat:
			# ETSI TS 102 796 A.2.1: decoder belongs to <video> element, so A/V object receives playState 6, error 3.
			_jurnal("film cerut prin obiectul A/V cat <video> tine decodorul: refuzat")
			self._ev({"ev": "av", "id": ident, "joc": AV_EROARE, "eroare": AV_E_RESURSE, "poz": 0, "lung": 0, "viteza": 0})
			return
		t = av_tip(tip)
		if self._avActiv():
			self._avOpreste(anunta=True)
		if t is None or not av_adresa_buna(url):
			_jurnal("film cerut de aplicatie: %s" % ("tip nesustinut" if t is None else "adresa nefolosibila"))
			self._ev({"ev": "av", "id": ident, "joc": AV_EROARE, "eroare": AV_E_FORMAT, "poz": 0, "lung": 0, "viteza": 0})
			return
		oprit_acum = not self.serviciu_oprit
		self._opresteServiciu()                # single decoder: channel stops, like at video/broadcast stop().
		self._av = {"id": ident, "tip": t, "joc": AV_CONECTARE, "eroare": None, "poz": 0, "lung": 0, "viteza": 1,
			"ref": "", "inceput": self._timp(), "pornit": False, "trimis_poz": 0, "trimis_la": 0, "url": url}
		self._anunt_film = None                # new movie requested: reason for previous one is no longer announced.
		self._av_piste = None
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		ref = self._din_mediu("av_reda", "", url)
		if self._av is None:
			return                             # stopped in the meantime (a service event).
		if not ref:
			self._avGata(AV_EROARE, AV_E_RESURSE)
			if oprit_acum:
				self._pornesteServiciu()       # player did not start at all: channel stopped now starts back.
			return
		self._av["ref"] = ref
		if t == "application/dash+xml":
			self._av["dash"] = self._din_mediu("av_dash", None, url)
		_jurnal("film pornit de aplicatie (%s)" % t)
		self._avStare()
		self._ceas_av.start(AV_PAS_MS, False)
		self._aplicaFereastra()

	def _avGata(self, joc, eroare=None, anunta=True):
		"""Movie finished (AV_GATA), crashed (AV_EROARE) or stopped (AV_OPRIT): player stops (decoder is free),
		page learns the status; channel starts again only at bindToCurrentChannel, release or exit."""
		a = self._av
		if a is None:
			return
		self._ceas_av.stop()
		if a.get("dash") is not None:
			a["dash"].close()
		self._din_mediu("av_text_stop", None)
		if joc == AV_EROARE and not a["pornit"]:
			# HBL1: reason is read before player stop (after it, service information is gone).
			self._pregatesteAnunt(a, eroare)
		# HBT2: The movie whose start is pending (av_in_asteptare) also stops; otherwise, it would start after being paused.
		if a["ref"] and (self._din_mediu("ref_curent", "") == a["ref"] or self._din_mediu("av_in_asteptare", False, a["ref"])):
			self._ignora_pana = self._timp() + IGNORA_ZAP_S
			self._din_mediu("av_opreste", None)
		a["joc"], a["eroare"] = joc, eroare
		if anunta:
			self._avStare()
		self._av = None
		self._av_fereastra = None
		self._av_ecran_intreg = False
		self._aplicaFereastra()
		_jurnal("film %s" % ("terminat" if joc == AV_GATA else "oprit" if joc == AV_OPRIT else "cazut (%s)" % eroare))

	def _avOpreste(self, anunta=False):
		if self._av is not None:
			self._avGata(AV_OPRIT, anunta=anunta)

	# HBL1 (0.8.0; Lanus, Video Regione HD): The movie requested by the application crashes before the first frame (stream missing at source:
	# main list arrived, variants returned 404), the application returns to the channel, and the user is not informed why. The reason
	# is announced on the page (ev "anunt", hds-hbbtv.js anuntPagina; an enigma2 window over the browser would hide it and intercept
	# keys), after ANUNT_FILM_MS, only if the application hasn't requested another movie in the meantime (ad, resume), once per address.

	def _pregatesteAnunt(self, a, eroare):
		url = a.get("url") or ""
		if not url or url in self._anuntate or self.nav is None or not self.strat or self.fundal:
			return
		if eroare == AV_E_RESURSE:
			return                                 # The player did not start at all (av_reda ""): this is not related to the channel stream.
		cheie = av_cheie_anunt(eroare, self._din_mediu("av_motiv", ""))
		self._anunt_film = {"cheie": cheie, "url": url}
		self._ceas_anunt.start(ANUNT_FILM_MS, True)

	def _anuntFilm(self):
		w, self._anunt_film = self._anunt_film, None
		if w is None or self.nav is None or not self.strat or self._av is not None:
			return
		self._anuntate.add(w["url"])
		text = text_mesaj(w["cheie"], _)
		_jurnal("motivul filmului cazut, anuntat in pagina (%s)" % w["cheie"])
		self._noteazaUltima(w["cheie"], TEXTE[w["cheie"]])
		self._ev({"ev": "anunt", "text": text, "ms": ANUNT_PAGINA_MS})

	def _avViteza(self, v):
		a = self._av
		if not self._avActiv():
			return
		accepted = v == a["viteza"]
		if v != a["viteza"] and self._din_mediu("av_pauza", False, v == 0):
			accepted = True
			a["viteza"] = v
			a["joc"] = AV_PAUZA if v == 0 else AV_REDA if a["pornit"] else AV_CONECTARE
			if v and not a["pornit"]:
				a["inceput"] = self._timp()
			# HBB9: On resume, the blocking timer restarts; otherwise, after a pause longer than AV_BLOCAT_S, the next
			# step (position still stuck) would put it in pending (2 -> 1 -> 4 towards the page), like a full buffer.
			a["poz_miscat"] = self._timp()
		if accepted and a.get("quality_restore"):
			a["quality_restore"]["paused"] = False
			a["quality_restore"].get("checkpoint", {})["paused"] = v == 0
		self._avStare()

	def _avCauta(self, ms):
		a = self._av
		if self._inchidere or not self._avActiv():
			return
		a.pop("cauta_amanat", None)          # The latest request replaces the old one, including currentTime = 0.
		ok = bool(self._din_mediu("av_cauta", False, ms))
		if self._av is not a:
			return
		if not ok and ms > 0:
			# AS555: Even the first read position does not guarantee that the service is already receiving
			# jumps. The same mechanism covers the A/V object and <video>, without a second jump after success.
			a["cauta_amanat"] = {"ms": ms, "pana": self._timp() + AV_TERMEN_CONECTARE_S}
			_jurnal("cautare amanata pana cand playerul e gata")
			return
		if ok:
			self._avCautat(a, ms)
		self._avStare(cautat=ok)

	def _avCautat(self, a, ms):
		a["poz"] = min(ms, a["lung"]) if a["lung"] else ms
		if a.get("quality_restore"):
			a["quality_restore"]["position"] = 0
			a["quality_restore"].get("checkpoint", {})["position"] = a["poz"]

	def _avText(self, ident, index):
		a = self._av
		if not self._avActiv() or a["id"] != ident:
			return
		if self._din_mediu("av_text_select", False, index):
			if a.get("quality_restore"):
				a["quality_restore"].pop("text", None)
				checkpoint = a["quality_restore"].get("checkpoint", {})
				selected = [t for t in (self._din_mediu("av_text", []) or []) if t.get("index") == index]
				if selected:
					checkpoint["text"] = dict(selected[0])
				else:
					checkpoint.pop("text", None)
			self._avTextSent()

	def _avTextSent(self):
		a = self._av
		tracks = self._din_mediu("av_text", None)
		if tracks is None or a.get("text_sent") == tracks:
			return
		a["text_sent"] = tracks
		self._ev({"ev": "av-text", "id": a["id"], "piste": tracks})

	def _avQuality(self, ident, index):
		a = self._av
		if not self._avActiv() or a["id"] != ident or a.get("dash") is None:
			return
		if a.get("quality", -1) == index:
			return
		try:
			url = a["url"] if index == -1 else a["dash"].link(index)
		except ValueError:
			return
		pending = a.get("quality_restore")
		checkpoint = dict(pending["checkpoint"]) if pending and "checkpoint" in pending else None
		if checkpoint is None:
			checkpoint = {"position": a["poz"] if a["lung"] and not a.get("dash_info", {}).get("dynamic") else 0,
				"paused": a["viteza"] == 0}
			selected_text = [t for t in (self._din_mediu("av_text", []) or []) if t.get("activa")]
			if selected_text:
				checkpoint["text"] = dict(selected_text[0])
			selected_audio = [t for t in (self._din_mediu("av_piste", []) or []) if t.get("activa")]
			if selected_audio:
				checkpoint["audio"] = dict(selected_audio[0])
		restore = dict(checkpoint, checkpoint=dict(checkpoint), deadline=self._timp() + 15)
		a["switching"] = True
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		try:
			ref = self._din_mediu("av_reda", "", url)
		finally:
			a["switching"] = False
		if self._av is not a:
			return
		if not ref:
			self._avGata(AV_EROARE, AV_E_RESURSE)
			return
		a.pop("cauta_amanat", None)            # HBB0612A: The old target no longer requests jumps after a quality change.
		a.update(ref=ref, quality=index, quality_restore=restore, pornit=False,
			joc=AV_CONECTARE, inceput=self._timp(), poz=0, trimis_poz=0, viteza=1)
		self._av_piste = None
		self._avStare()

	def _avDashPoll(self):
		a = self._av
		choices = a.get("dash")
		if choices is None:
			return
		result = choices.poll()
		if result is not None:
			a["dash_info"] = result
			if result.get("unavailable"):
				status = result.get("http_status")
				why = "HTTP %d" % status if isinstance(status, int) and 100 <= status <= 599 else result.get("error", "unknown")
				cause = result.get("http_cause")
				if cause in ("session-invalid", "origin-parameters"):
					why += "; " + cause
				_jurnal("DASH track metadata unavailable (%s); native playback continues" % why)
		info = a.get("dash_info")
		if info is None:
			return
		width, height = self._din_mediu("av_video", (0, 0))
		items = info.get("items", [])
		matches = [i for i, item in enumerate(items) if item["width"] == width and item["height"] == height and height > 0]
		selected = a.get("quality", -1)
		current = selected if selected in matches else matches[0] if len(matches) == 1 else -1
		signature = (id(info), current)
		if a.get("dash_sent") != signature:
			a["dash_sent"] = signature
			self._ev(dict(info, ev="av-dash", id=a["id"], current=current))

	def _avQualityRestore(self, a, position=None):
		restore = a.get("quality_restore")
		if not restore:
			return
		if self._timp() > restore["deadline"]:
			a.pop("quality_restore", None)
			_jurnal("DASH quality: resume deadline reached")
			return
		if restore["position"]:
			if not self._din_mediu("av_cauta", False, restore["position"]):
				return
			restore["position"] = 0
		if restore["paused"]:
			if not self._din_mediu("av_pauza", False, True):
				return
			restore["paused"] = False
			a["viteza"], a["joc"] = 0, AV_PAUZA
			self._avStare()
		audio = restore.get("audio")
		if audio:
			tracks = self._din_mediu("av_piste", []) or []
			matching = [t for t in tracks if t.get("index") == audio.get("index") and t.get("limba") == audio.get("limba")]
			if not matching or not self._din_mediu("av_alege_pista", False, matching[0]["index"]):
				return
			restore.pop("audio", None)
		text = restore.get("text")
		if text:
			tracks = self._din_mediu("av_text", []) or []
			matching = [t for t in tracks if t.get("index") == text.get("index") and t.get("limba") == text.get("limba")]
			if not matching or not self._din_mediu("av_text_select", False, matching[0]["index"]):
				return
		target = restore.get("checkpoint", {}).get("position", 0)
		if target and abs((a["poz"] if position is None else position) - target) > 3000:
			return
		a.pop("quality_restore", None)

	def _avPista(self, i):
		if self._avActiv() and self._din_mediu("av_alege_pista", False, i):
			a = self._av
			if a.get("quality_restore"):
				a["quality_restore"].pop("audio", None)
				checkpoint = a["quality_restore"].get("checkpoint", {})
				selected = [t for t in (self._din_mediu("av_piste", []) or []) if t.get("index") == i]
				if selected:
					checkpoint["audio"] = dict(selected[0])
				else:
					checkpoint.pop("audio", None)
			self._avPisteTrimise(mereu=True)

	def _avPisteTrimise(self, mereu=False):
		if self._av is None:
			return
		p = av_piste_pagina(self._din_mediu("av_piste", []) or [])
		if mereu or p != self._av_piste:
			self._av_piste = p
			self._ev({"ev": "av-piste", "id": self._av["id"], "piste": p})

	def _avPas(self):
		"""At AV_PAS_MS while the movie is playing: position, start (first position above 0), binding term."""
		a = self._av
		if a is None or self.nav is None or a["joc"] not in AV_ACTIV:
			self._ceas_av.stop()
			return
		if a.get("software_waiting"):
			return
		try:
			acum = self._timp()
			self._avDashPoll()
			self._avTextSent()
			p = self._din_mediu("av_pozitie", None)
			if self._avCautaAmanata(a, acum, p):
				return
			if p is not None:
				self._avQualityRestore(a, p[0])
				if a["pornit"] and a["joc"] in (AV_REDA, AV_ASTEAPTA):
					# AS191: Pending (4) only when the position is stuck for at least AV_BLOCAT_S; back to 1 when it moves.
					if p[0] != a["poz"]:
						a["poz_miscat"] = acum
						if a["joc"] == AV_ASTEAPTA:
							a["poz"], a["lung"] = p
							a["joc"] = AV_REDA
							self._avStare()
							return
					elif a["joc"] == AV_REDA and acum - a.get("poz_miscat", acum) >= AV_BLOCAT_S:
						a["joc"] = AV_ASTEAPTA
						self._avStare()
				a["poz"], a["lung"] = p
				if p[0] > 0 and not a["pornit"]:
					a["pornit"] = True
					a["poz_miscat"] = acum
					if a["joc"] == AV_CONECTARE:
						a["joc"] = AV_REDA
					_jurnal("filmul aplicatiei a inceput (%d s de la cerere)" % int(acum - a["inceput"]))
					self._avStare()
					self._avPisteTrimise()
					return
			if not a["pornit"] and a["viteza"] != 0 and acum - a["inceput"] > AV_TERMEN_CONECTARE_S:
				if self._avReincearcaTimeout(a):
					return
				self._avGata(AV_EROARE, AV_E_LEGATURA)
				return
			if a["joc"] == AV_REDA and a["poz"] != a["trimis_poz"] and (acum - a["trimis_la"]) * 1000 >= AV_POZITIE_PAS_MS:
				self._avStare()
		except Exception as e:
			_jurnal("film: %s" % e.__class__.__name__)
			# No metadata callback or failed position extends the binding indefinitely.
			if self._av is a and not a["pornit"] and a["viteza"] != 0 and self._timp() - a["inceput"] > AV_TERMEN_CONECTARE_S:
				self._avGata(AV_EROARE, AV_E_LEGATURA)

	def _avReincearcaTimeout(self, a):
		"""TVP: one fresh connection before reporting the initial no-data timeout."""
		from urllib.parse import urlsplit
		try:
			host = (urlsplit(self._url).hostname or "").lower()
		except ValueError:
			return False
		if not (host == "tvp.pl" or host.endswith(".tvp.pl")) or a.get("timeout_retried") or \
				a.get("pornit") or a.get("viteza") == 0 or self._av is not a:
			return False
		current = self._din_mediu("ref_curent", "")
		if current and current != a["ref"]:
			return False
		a["timeout_retried"] = True
		a["switching"] = True
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		try:
			self._din_mediu("av_opreste", None)
			if self._av is not a:
				return True
			ref = self._din_mediu("av_reda", "", a["url"])
		finally:
			a["switching"] = False
		if self._av is not a:
			return True
		if not ref:
			self._avGata(AV_EROARE, AV_E_RESURSE)
			return True
		a.update(ref=ref, inceput=self._timp(), joc=AV_CONECTARE)
		self._avStare()
		_jurnal("TVP: reiau o data conexiunea filmului fara date")
		return True

	def _avCautaAmanata(self, a, acum, p):
		"""Last target temporarily refused; after the first success, it is ignored, even if the read position is still old."""
		c = a.get("cauta_amanat")
		if c is None:
			return False
		if acum >= c["pana"]:
			a.pop("cauta_amanat", None)
			_jurnal("termenul cautarii amanate a expirat")
			self._avStare(cautat=False)
			return True
		ok = bool(self._din_mediu("av_cauta", False, c["ms"]))
		if self._av is not a or a.get("cauta_amanat") is not c:
			return True
		if not ok:
			return False
		a.pop("cauta_amanat", None)
		self._avCautat(a, c["ms"])
		a["poz_miscat"] = acum
		_jurnal("cautarea amanata a fost primita de player")
		self._avStare(cautat=True)
		return True

	def _avSoftware(self):
		a = self._av
		if a is None:
			return False
		if a.get("software_waiting"):
			return True
		def ales(action, ref):
			if self._av is not a:
				return False
			a["software_waiting"] = False
			if ref is None:
				self._avGata(AV_OPRIT)
			else:
				a["ref"] = ref.toString()
				a["inceput"] = self._timp()
				self._ignora_pana = self._timp() + IGNORA_ZAP_S
			return True
		a["software_waiting"] = True
		try:
			if self._din_mediu("av_software", False, ales):
				return True
		except Exception as error:
			_jurnal("redarea prin procesor: %s" % type(error).__name__)
		a["software_waiting"] = False
		return False

	def _avEveniment(self, ev):
		"""A service event while an application movie is playing. True: it belongs to the movie (not a zap). Another service started over
		the movie (zap performed by user, timer): the movie is gone, the channel stopped by the application does not restart (the user chose
		another one); False, as a standard guard to close the application."""
		a, e = self._av, self._av_ev
		if a.get("switching"):
			return True
		if ev in self._ev_canal:
			ref = self._din_mediu("ref_curent", "")
			if not a["ref"] or ref in ("", a["ref"]) or self._timp() < self._ignora_pana:
				return True
			_jurnal("alt serviciu pornit peste filmul aplicatiei")
			self._ceas_av.stop()
			a["joc"] = AV_OPRIT
			self._avStare()
			if a.get("dash") is not None:
				a["dash"].close()
			self._din_mediu("av_text_stop", None)
			self._av = None
			self.serviciu_oprit = None
			return False
		if a["joc"] not in AV_ACTIV:
			return True
		if ev is not None and ev == e.get("eof"):
			self._avGata(AV_GATA)
		elif ev in (e.get("erori") or {}):
			if self._avSoftware():
				return True
			error = av_eroare(e["erori"][ev], a["pornit"])
			if error == AV_E_LEGATURA and self._timp() - a["inceput"] >= AV_TERMEN_CONECTARE_S and \
					self._avReincearcaTimeout(a):
				return True
			self._avGata(AV_EROARE, error)
		elif ev is not None and ev == e.get("bufer") and a["joc"] == AV_ASTEAPTA:
			# AS191: A full buffer takes the movie out of pending; emptying it alone DOES NOT put it in pending (GStreamer
			# sends evBuffering below 100% even when the movie is playing, and applications like Persidera jump start the movie
			# again at any state other than 1 after seeing 1): state 4 comes from _avPas, when the position is stuck.
			b = self._din_mediu("av_bufer", None)
			if b is not None and b >= AV_BUFER_GATA:
				a["joc"] = AV_REDA
				# VOL9: The blocking timer restarts; otherwise, the next step, with the position still stuck (the player is just
				# starting after the buffer), sees the previous block and puts it in pending again (4 -> 1 -> 4 towards the page).
				a["poz_miscat"] = self._timp()
				self._avStare()
		elif ev is not None and ev == e.get("info") and a["pornit"]:
			self._avPisteTrimise()
		return True                            # The AIT and EIT of the movie service do not belong to the application.

	# ------------------------------------------------ <video> HTML5: decoder lent to WebKit (HVA-075)
	#
	# Components/HdsDecodorWeb.py: the loan server starts with the application (its path goes into the browser environment, lansator.py)
	# and stops at its exit. At "request" (WebKit creates the board's first sink): the A/V object movie stops, the channel stops
	# (as with the A/V object), the right to video0/audio0 is granted, "ok". As long as the loan lasts (ETSI TS 102 796 A.2.1):
	# bindToCurrentChannel, setChannel and the zap requested by the application receive onChannelChangeError 11, A/V object playState
	# 6 with error 3. At "ready" (or closed connection): right back; the channel does NOT start by itself (video decision
	# HTML5), but at a release() received in the meantime, at bindToCurrentChannel or at exit. Known deviation: A.2.1 does not let
	# <video> take the decoder while the channel is running; here it takes it and stops the channel, like the A/V object and TVs.

	def _decodorPorneste(self):
		"""Loan server for the current application -> socket path (for the browser environment) or None."""
		self._decodorOpreste()
		return self._din_mediu("decodor_porneste", None, self)

	def _decodorOpreste(self):
		self._din_mediu("decodor_opreste", None)
		self._ceas_incarca.stop()
		self._decodor_imprumutat = False
		self._dec_fereastra = None
		self._canal_dupa_decodor = False

	def _decodorLaCanal(self):
		"""Channel requested by the application while <video> holds the decoder: onChannelChangeError 11 (A.2.1). True = refused."""
		if not self._decodor_imprumutat:
			return False
		_jurnal("canal cerut de aplicatie cat <video> tine decodorul: refuzat (11)")
		self._ev({"ev": "canal-eroare", "cod": 11})
		return True

	def _refuzDecodor(self, motiv, text):
		"""HBW1 (AS244, Lanus): Decoder refusal for <video> is written to the log, once per changed reason (a page requesting
		in a loop does not fill the log). Previously, it left no line, and it wasn't clear why dash.js received
		MEDIA_ERR_DECODE ("The receiver decoder is not available"). -> the reason."""
		if getattr(self, "_refuz_decodor_spus", None) != motiv:
			self._refuz_decodor_spus = motiv
			_jurnal("<video>: decodorul refuzat (%s): %s" % (motiv, text))
		return motiv

	def laDecodorCere(self):
		"""HdsDecodorWeb.Ascultator: True (decoder belongs to the browser) or the refusal reason (one word)."""
		if self._inchidere:
			return self._refuzDecodor("aplicatie", "navigatorul se inchide")
		if self.nav is None or not self.pornita:
			return self._refuzDecodor("aplicatie", "aplicatia n-a trimis inca prima pagina" if self.nav is not None
				else "navigatorul nu e pornit")
		if self._decodor_imprumutat:
			return self._refuzDecodor("ocupat", "alt element <video> tine decodorul")
		if not self._din_mediu("decodor_memorie_ok", True):
			_jurnal("<video>: memoria decodorului lipseste (pozele si filmele), refuzat")
			return "memorie"
		inceput = self._timp()
		self._avOpreste(anunta=True)
		durata = self._timp() - inceput
		if durata >= 0.25:
			_jurnal("decoder prepare player-stop: %d ms" % int(durata * 1000))
		oprit_acum = not self.serviciu_oprit
		inceput = self._timp()
		self._opresteServiciu()
		durata = self._timp() - inceput
		if durata >= 0.25:
			_jurnal("decoder prepare channel-stop: %d ms" % int(durata * 1000))
		inceput = self._timp()
		drept = self._din_mediu("decodor_drept", False, True)
		durata = self._timp() - inceput
		if durata >= 0.25:
			_jurnal("decoder prepare device-permissions: %d ms" % int(durata * 1000))
		if not drept:
			_jurnal("<video>: dreptul pe decodor nu s-a putut da")
			if oprit_acum:
				self._pornesteServiciu()
			return "drept"
		self._decodor_imprumutat = True
		self._refuz_decodor_spus = None
		self._dec_fereastra = None
		self._aplicaFereastra()
		_jurnal("decodorul dat navigatorului (<video>)")
		self._filmIncarcaPorneste()
		return True

	def _filmIncarcaPorneste(self):
		self._film_anunturi = 0
		self._ceas_incarca.start(FILM_INCARCA_MS, True)

	def _filmSeIncarca(self):
		"""AS136: The decoder belongs to the browser for FILM_INCARCA_MS and still has no image: a short announcement on the page (movie loading), repeated from FILM_INCARCA_PAS_MS
		to FILM_INCARCA_PAS_MS (the announcement disappears on its own) until the image arrives, the movie is closed, or FILM_INCARCA_MAXIM
		announcements are reached. No announcement when the page has no layer or the application is in the background."""
		if not self._decodor_imprumutat or self.nav is None:
			return
		if self._din_mediu("decodor_cu_imagine", None) is True:
			self._film_anunturi = 0
			return
		if self.strat and not self.fundal:
			self._ev({"ev": "anunt", "text": text_mesaj("film-incarca", _), "ms": ANUNT_FILM_INCARCA_MS})
		self._film_anunturi += 1
		_jurnal("filmul din pagina nu are imagine (anunt %d)" % self._film_anunturi)
		if self._film_anunturi < FILM_INCARCA_MAXIM:
			self._ceas_incarca.start(FILM_INCARCA_PAS_MS, True)

	def laDecodorFereastra(self, argumente):
		v = fereastra_valida(list(argumente))
		if v is None or not self._decodor_imprumutat or v == self._dec_fereastra:
			return
		self._dec_fereastra = v
		self._aplicaFereastra()

	def laDecodorOpreste(self):
		return self._din_mediu("decodor_cere_oprire", False)

	def laDecodorTinut(self):
		"""The launcher waits for the page to release the decoder before signalling it."""
		self._din_mediu("decodor_citeste_ramase", None)
		return self._decodor_imprumutat

	def laDecodorGata(self):
		if not self._decodor_imprumutat:
			return
		self._decodor_imprumutat = False
		self._dec_fereastra = None
		self._ceas_incarca.stop()
		eliberat = getattr(self.nav, "decodorEliberat", None)
		if eliberat is not None:
			eliberat()
		self._din_mediu("decodor_drept", False, False)
		_jurnal("decodorul inapoi de la navigator")
		if self._canal_dupa_decodor:
			self._canal_dupa_decodor = False
			self._pornesteServiciu()
		self._aplicaFereastra()

	# ------------------------------------------------ video window

	def _fereastraDorita(self):
		"""Current video window (720x576) or None = full screen: only with the application on screen, video/broadcast bound, without
		setFullScreen and without channel stopped by the application. While an application movie is playing: A/V object window."""
		if self.nav is None or self._inchidere or not self.aratat or self.fundal:
			return None
		if self._decodor_imprumutat:
			return fereastra_vmpeg(self._dec_fereastra) if self._dec_fereastra else None
		if self._avActiv():
			return None if self._av_ecran_intreg else fereastra_vmpeg(self._av_fereastra)
		if self.ecran_intreg:
			return None
		if not self.video_legat or self.serviciu_oprit or not self.legata:
			return None
		return fereastra_vmpeg(self.fereastra)

	def _aplicaFereastra(self, mereu=False):
		f = self._fereastraDorita()
		if f == self._video_pus and not mereu:
			return
		if self._din_mediu("fereastra_video", False, f) is False and f is not None:
			return
		self._video_pus = f
		if f is None:
			_jurnal("imaginea canalului pe tot ecranul")
		else:
			_jurnal("imaginea canalului in fereastra %d,%d %dx%d (720x576)" % f)

	# ------------------------------------------------ state for page (H3 layer)

	def _canal(self):
		ref, nume = self._din_mediu("canal_curent", ("", ""))
		c = canal_hbbtv(ref, nume) if self.legata and not self.serviciu_oprit else None
		if c:
			try:
				from Components import HdsRetele
				retea = HdsRetele.pentru_ref(ref)
				if retea and retea.get("lcn"):
					c["hdsLcn"] = int(retea["lcn"])
			except (ImportError, ValueError, TypeError, OSError):
				pass
			self._ccid[c["ccid"]] = ref
		return c

	def _broadcast(self):
		"""Read a snapshot only while the application owns the current broadcast service."""
		ref = self._din_mediu("ref_curent", "")
		p = None
		if self.legata and not self.serviciu_oprit and not self._avActiv() and not self._decodor_imprumutat and not self._zap and not self._zap_om and ref == self.ref:
			p = self._din_mediu("broadcast_componente", None)
		return {"piste": p}

	def _broadcastTrimite(self):
		if self.nav is None or not self.strat:
			return
		if not callable(getattr(self.m, "broadcast_componente", None)):
			return
		p = self._broadcast()
		if p != self._bc_stare:
			self._bc_stare = p
			self._ev(dict(p, ev="broadcast"))

	def _lista(self):
		rez = []
		for i, (ref, nume) in enumerate(self._din_mediu("lista_canale", [], LISTA_MAXIM) or []):
			c = canal_hbbtv(ref, nume, i + 1)
			if c:
				self._ccid[c["ccid"]] = ref
				rez.append(c)
		return rez

	def _programe_acum(self):
		ref = self._din_mediu("ref_curent", "")
		return programe_hbbtv(self._din_mediu("programe_canal", []), ref) if self.legata else []

	def _app(self):
		org, ident = self.aplicatie if self.aplicatie else (None, None)
		p = {"org": org, "id": ident, "legat": self.legata, "vizibil": self.aratat, "nume": str(getattr(self, "_nume", "") or "")[:40]}
		try:
			ait = de_pornit_prin_dvb((self._din_mediu("stare_ait", {}) or {}).get("aplicatii"), self._infoCarusel())
		except Exception as e:
			_jurnal("lista aplicatiilor din AIT: %s" % e.__class__.__name__)
			ait = None
		if ait:
			p["ait"] = ait
		return p

	def _parti(self, lista=True):
		p = {"app": self._app(), "canal": self._canal(), "config": self._config(),
			"programe": self._programe_acum(), "taste": {"value": MASCA_MAXIM if self.masca is None else self.masca}}
		self._programe = p["programe"]
		if lista:
			p["lista"] = self._lista()
		return p

	def _trimite(self, *chei):
		if self.nav is None or not self.strat:
			return
		for cheie in chei:
			if cheie == "app":
				self.nav.hbbtvParte("app", self._app())
			elif cheie == "canal":
				self.nav.hbbtvParte("canal", self._canal())
			elif cheie == "programe":
				self._programe = self._programe_acum()
				self.nav.hbbtvParte("programe", self._programe)
			elif cheie == "taste":
				self.nav.hbbtvParte("taste", {"value": MASCA_MAXIM if self.masca is None else self.masca})
			elif cheie == "lista":
				self.nav.hbbtvParte("lista", self._lista())
			elif cheie == "config":
				self.nav.hbbtvParte("config", self._configPagina())

	def _ev(self, ev):
		if self.nav is not None and self.strat:
			self.nav.hbbtvEv(ev)

	# ------------------------------------------------ page requests (launcher.Listener.laHbbtv)

	def laHbbtv(self, comanda, argumente):
		# The transport can deliver commands remaining in the queue after EXIT, until the web process exits.
		if self.nav is None or self._inchidere:
			return
		try:
			self._laHbbtv(comanda, argumente)
		except Exception as e:
			_jurnal("cererea %s: %s" % (comanda, e.__class__.__name__))

	def _laHbbtv(self, comanda, a):
		if comanda == "strat":
			self.strat = bool(a) and a[0] == "1"
			self._drm_anuntat = False
			self._aplicatie_noua_la = None     # from here, destroyApplication comes from the new application
			self._avOpreste()                  # the new document no longer has the A/V object that started it
			if self.strat:
				if self.masca is None:
					self.masca = MASCA_MAXIM
				# at startup and after a launcher restart (on processor): full state, including channel list
				self._trimite("app", "canal", "config", "programe", "taste", "lista")
				if self.fundal and self.pornita:
					self._vizibil(False)       # restarted launcher is visible to WebKit again
			return
		if comanda == "eroare-incarcare":
			_jurnal("aplicatia pornita din alta nu s-a incarcat")
			self.inchide("nu-a-pornit")
			return
		if not self.strat:
			return
		if comanda == "drm-refuzat":
			if len(a) != 1 or not a[0].isdigit() or not 0 <= int(a[0]) <= 65535:
				return
			if not getattr(self, "_drm_anuntat", False):
				self._drm_anuntat = True
				_jurnal("DRM indisponibil, sistem=%d; explicatia anuntata in pagina" % int(a[0]))
				self._noteazaUltima("drm-refuzat", TEXTE["drm-refuzat"])
				self._ev({"ev": "anunt", "text": text_mesaj("drm-refuzat", _), "ms": 15000})
			return
		if comanda == "distruge" and self._aplicatie_noua_la is not None and \
				self._timp() - self._aplicatie_noua_la < DISTRUGE_DUPA_APLICATIE_S:
			# "if (app.createApplication(url, false)) app.destroyApplication()": the previous application closes itself,
			# not the browser, otherwise the new application (ARD media library, RTL clips) won't manage to start
			_jurnal("destroyApplication al aplicatiei de dinainte, dupa pornirea celei noi: lasat")
			return
		if comanda in REACTII_ROSU:
			self._reactieRosu(comanda)
		if comanda == "av":
			self._laAv(a)
			return
		if comanda in AV_OPRIT_DE and not (comanda == "canal" and a == ["-"]):
			# single decoder: the channel requested again (or another application) takes the place of the movie; setChannel(null) does not
			self._avOpreste(anunta=True)
		if comanda == "arata":
			self._cereArata()
		elif comanda == "ascunde":
			self._cereAscunde()
		elif comanda == "taste":
			v = _intreg(a[0] if a else None)
			if v is not None:
				if (v & MASCA_MAXIM) != self.masca:
					u = self._rosu_urmarit
					if u is not None and u["gol"]:
						# on the empty screen, the new mask can only be the application preparation (an application sets its
						# keys ~2s after VK_RED and still draws nothing): kept in memory, see _urmaresteRosu
						u["masca"] = True
					else:
						self._reactieRosu("masca")
				self.masca = v & MASCA_MAXIM
				self._trimite("taste")
				if self._rosu_in_asteptare and self.masca & self._masca_tasta:
					self._rosu_in_asteptare = False
					self._trimiteRosu()
		elif comanda == "distruge":
			if self._reiaFaraRosu():
				return
			self.inchide(motiv="destroyApplication")
		elif comanda == "aplicatie":
			self._aplicatieNoua(self.m.lansator().din_b64(a[0]) if a else "")
		elif comanda == "leaga":
			self.video_legat = True
			if self._decodorLaCanal():
				return
			self._pornesteServiciu()
			self._aplicaFereastra()
		elif comanda == "elibereaza":
			self.video_legat = False
			if self._avActiv():
				return                         # release() on video/broadcast does not stop the movie (the channel starts after it)
			if self._decodor_imprumutat:
				self._canal_dupa_decodor = True   # the channel starts when <video> returns the decoder
				return
			self._pornesteServiciu()
			self._aplicaFereastra()
		elif comanda == "opreste":
			if not self._avActiv():            # the channel is already stopped while the movie is playing
				self._opresteServiciu()
		elif comanda == "canal":
			if a and a[0] != "-" or len(a) > 1:
				self.video_legat = True        # setChannel(channel) binds the object (DAE 7.13.1)
			self._cereCanal(a)
			self._aplicaFereastra()
		elif comanda in ("urmator", "anterior"):
			inainte = comanda == "urmator"
			self._zapAplicatie(lambda: self._din_mediu("zap_urmator", False, inainte))
		elif comanda == "ecran-intreg":
			self.ecran_intreg = bool(a) and a[0] == "1"
			_jurnal("video pe tot ecranul: %s" % ("da" if self.ecran_intreg else "nu"))
			self._aplicaFereastra()
		elif comanda == "tradu":
			self._tradu(a)
		elif comanda == "fereastra":
			v = fereastra_valida(a)
			if v is None:
				_jurnal("fereastra video ceruta gresit, nefolosita")
			elif v != self.fereastra or self.ecran_intreg:
				self.fereastra = v
				self.video_legat = True        # the page sends the window only for the bound object; the
				# window comes from the active object and already accounts for its setFullScreen (for full screen it sends 0
				# 0 1280 720); a "full-screen 1" left over from another object (ProSieben makes a second video/broadcast for the
				# menu, measured on the receiver) no longer covers it
				self.ecran_intreg = False
				_jurnal("fereastra video ceruta %d,%d %dx%d (puncte CSS)" % v)
				self._aplicaFereastra()

	def _tradu(self, a):
		"""page translation request via bridge ("translate <id> <base64 of {t: [texts]}>"): the response goes back as a
		"translation" event with the same id"""
		if len(a) != 2 or not TRADU_ID.match(a[0] or ""):
			return
		try:
			cerere = json.loads(self.m.lansator().din_b64(a[1]))
		except ValueError:
			cerere = None
		r = raspuns_traducere(cerere)
		r.update(ev="traducere", id=a[0])
		self._ev(r)

	def _cereArata(self):
		if self.nav is None or self.aratat:
			return
		if self.fundal:
			self._arata_cerut = True           # started automatically: shown only at RED (_dezvaluie)
			return
		if not self.pornita:
			self._arata_cerut = True       # show() before the first page: done at the first page
			return
		if not self.m.bara_libera():
			if self._asteapta_arata:
				# like in H2: another enigma2 window over the bar, the application is not shown
				self.inchide(motiv="alta fereastra peste bara")
				return
			self._arata_cerut = True       # shown when the bar is free again (_verifica)
			self._ev({"ev": "vizibil", "v": False})
			return
		self._arata_cerut = False
		self._aratata_vreodata = True
		self.m.arata_incarcare(False)
		self.m.ascunde_bara()
		self._asteapta_arata = False
		self._ceas_arata.stop()
		self.aratat = True
		self.nav.reia()
		self._trimite("app")
		self._ev({"ev": "vizibil", "v": True})
		self._aplicaFereastra()
		if self._rosu_de_trimis:
			self._ceas_rosu.start(ROSU_DUPA_ARATA_MS, True)   # application is ready: now it receives the user's RED

	def _cereAscunde(self):
		self._arata_cerut = False
		if self.nav is None or not self.aratat:
			return
		self.aratat = False
		self.nav.ascunde()
		self._trimite("app")
		self._ev({"ev": "vizibil", "v": False})
		self._aplicaFereastra()                # application hidden: channel image on full screen

	def _termenArata(self):
		"""The application did not show within TERMEN_ARATA_MS: a short message, but it remains running, hidden (ETSI TS
		102 796 ch. 6.2.2.4: a channel-bound application can stay hidden); the next RED reaches it, zap or EXIT close it."""
		if self.nav is not None and self._asteapta_arata:
			_jurnal("aplicatia nu a chemat show() in %d s; ramane pornita, ascunsa" % (TERMEN_ARATA_MS // 1000))
			self._asteapta_arata = False
			self.m.arata_incarcare(False)
			if not self._spuneMotivul("nu-s-a-aratat", self._url, self._agent, nav=self.nav):
				self.m.mesaj(text_mesaj("nu-s-a-aratat", _))

	# ------------------------------------------------ reason

	def _spuneMotivul(self, fel, url, agent, baza="", nav=None):
		"""Message with the real reason (HdsHbbtvAplicatii.motiv): research starts on its thread, and _verificaMotiv
		shows the message when it finishes or after MOTIV_ASTEPTARE_S. False when the Environment doesn't know (old tests):
		then the caller shows the message so far."""
		date = self._din_mediu("date_aplicatii", None)
		if date is None or not url or url.startswith(ADRESA_LOCALA):
			return False                       # carousel application: nothing to research on the internet
		if self._motiv_asteapta is not None:
			self._inchideMotivul()
		self._diag = self._din_mediu("cercetare", None, url, agent)
		acum = self._timp()
		self._motiv_asteapta = {"fel": fel, "url": url, "baza": baza, "date": date, "nav": nav, "arata": True,
			"ref": self._din_mediu("ref_curent", ""), "pana_la": acum + MOTIV_ASTEPTARE_S, "capat": acum + MOTIV_TOTAL_S}
		self._ceas_motiv.start(MOTIV_PAS_MS, False)
		self._verificaMotiv()
		return True

	def _verificaMotiv(self):
		a = self._motiv_asteapta
		if a is None:
			self._ceas_motiv.stop()
			return
		c = self._diag
		gata = c is None or bool(c.gata())
		acum = self._timp()
		if not gata and acum < a["pana_la"]:
			return
		inchide = gata or acum >= a["capat"]
		if not a["arata"] and not inchide:
			return                                 # message shown; waiting only for the end of the research
		rez = c.rezultat() if c is not None and gata else None
		cod = _aplicatii().motiv(a["fel"], a["url"], rez, a["date"], bool(self._din_mediu("canal_criptat", False)))
		if a["arata"]:
			a["arata"] = False
			self._arataMotivul(a, cod, rez)
		if inchide:
			self._inchideMotivul(cod)

	def _arataMotivul(self, a, cod, rez=None):
		"""Message on TV, only if nothing changed in the meantime: same application (or none), same channel, and
		the application that didn't show still hasn't shown."""
		if self.nav is not None and self.nav is not a["nav"]:
			return
		if a["fel"] == "nu-s-a-aratat" and (self.aratat or self.nav is None):
			return
		if a["ref"] and self._din_mediu("ref_curent", a["ref"]) != a["ref"]:
			return
		self.m.mesaj(text_motiv(a["fel"], cod, a["baza"], _, text=_textCeas(cod, rez)))

	def _inchideMotivul(self, cod=None):
		"""Research finished (or took too long): the reason remains for the web and enters the error log."""
		a, self._motiv_asteapta = self._motiv_asteapta, None
		self._ceas_motiv.stop()
		c, self._diag = self._diag, None
		if a is None:
			return
		rez = c.rezultat() if c is not None and c.gata() else None
		if cod is None:
			cod = _aplicatii().motiv(a["fel"], a["url"], rez, a["date"], False)
		text = _textCeas(cod, rez) or (TEXTE["motiv-" + cod] if cod else TEXTE.get(a["fel"], ""))
		self._noteazaUltima(cod or a["fel"], text)
		self._din_mediu("jurnal_motiv", False, _aplicatii().rand_jurnal(a["fel"], a["url"], cod, rez))

	def _noteazaUltima(self, motiv, text):
		self._ultima = {"motiv": motiv, "text": text, "ora": time.strftime("%H:%M")}

	def _reiaFaraRosu(self):
		"""Application requests to close (destroyApplication, window.close) at most INCHISA_DUPA_ROSU_S after
		VK_RED sent by the receiver: our RED closed it (see REIA_FARA_ROSU). It hides and reloads from the
		start address, once, without VK_RED; if it doesn't show, the usual term and message. True if done (then
		the application does not close)."""
		la = self._rosu_trimis_la
		if not REIA_FARA_ROSU or la is None or self._reluata or not self._url or self.nav is None:
			return False
		if self._timp() - la > INCHISA_DUPA_ROSU_S:
			return False
		self._reluata = True
		self._rosu_trimis_la = None
		self._rosu_de_trimis = self._rosu_in_asteptare = False
		self._ceas_rosu.stop()
		_jurnal("aplicatia s-a inchis la ROSU-ul trimis de receptor; se incarca din nou, fara el")
		if self.aratat:
			self._cereAscunde()
		self._arata_cerut = False
		self.masca = MASCA_MAXIM
		self.video_legat, self.fereastra, self.ecran_intreg = False, None, False
		self._refuz_decodor_spus = None  # HBW1: decoder refusal is written again for the next application
		self._aplicaFereastra()
		self._trimite("app", "taste")
		self._asteapta_arata = True
		self._ceas_arata.start(TERMEN_ARATA_MS, True)
		if not self.fundal:
			self.m.arata_incarcare(True)
		self.nav.url(self._url)
		return True

	def _opresteServiciu(self):
		if self.serviciu_oprit:
			return
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		self.serviciu_oprit = self._din_mediu("opreste_serviciu", "") or None
		if self.serviciu_oprit:
			_jurnal("canalul oprit de aplicatie")

	def _pornesteServiciu(self):
		ref, self.serviciu_oprit = self.serviciu_oprit, None
		if ref:
			self._ignora_pana = self._timp() + IGNORA_ZAP_S
			self._din_mediu("porneste_serviciu", None, ref)
			self.ref = ref
			_jurnal("canalul pornit din nou")

	def _cereCanal(self, a):
		if not a:
			return
		if a[0] == "-" and len(a) == 1:
			# setChannel(null): the application becomes channel-independent (ch. 6.2.2.6); while a movie is playing, the channel is already
			# stopped
			self.legata = False
			if not self._avActiv():
				self._opresteServiciu()
			self._trimite("app", "canal", "programe")
			return
		ref = self._ccid.get(a[0]) if a[0] != "-" else None
		if ref is None and len(a) >= 5:
			onid, tsid, sid = _intreg(a[2], -1), _intreg(a[3], -1), _intreg(a[4], -1)
			if onid >= 0 and sid > 0:
				ref = cauta_in_lista(self._din_mediu("lista_canale", [], LISTA_MAXIM), onid, tsid, sid)
		if ref is None:
			self._ev({"ev": "canal-eroare", "cod": 5})
			return
		self._zapAplicatie(lambda: self._din_mediu("zap_la", False, ref))

	def _zapAplicatie(self, functie):
		"""Zap requested by the application: does not close it; remains only if signaled in the new channel (_verificaZap)."""
		if self.nav is None:
			return
		if self._decodorLaCanal():
			return
		self.serviciu_oprit = None
		self._zap = {"inceput": self._timp()}
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		ok = False
		try:
			ok = functie()
		except Exception as e:
			_jurnal("zap: %s" % e)
		if not ok:
			self._zap = None
			self._ev({"ev": "canal-eroare", "cod": 100})
			return
		self.ref = self._din_mediu("ref_curent", self.ref)
		if self._car is not None:
			# carousel tracks belong to the previous channel: carousel application closes after zap
			self._zap = None
			self.inchide(motiv="zap cerut de aplicatia din carusel")
			return
		self._verificaZap()

	def _verificaZap(self):
		if self._zap is None or self.nav is None:
			return
		st = self._din_mediu("stare_ait", {}) or {}
		pid, versiune = st.get("pid", -1), st.get("versiune", -1)
		if pid == 0 or (versiune >= 0 and not semnalata(st, self.aplicatie)):
			self._zap = None
			self.inchide(motiv="nesemnalata in canalul cerut de ea")
			return
		if versiune >= 0:
			self._zap = None
			self.legata = True
			self._trimite("app", "canal", "programe")
			self._ev({"ev": "canal-reusit"})
			return
		if self._timp() - self._zap["inceput"] > TERMEN_ZAP_S:
			self._zap = None
			self.inchide(motiv="fara AIT in canalul cerut de ea")

	def _aplicatieNoua(self, url):
		url = (url or "").strip()
		low = url.lower()
		if low.startswith("dvb:"):
			adresa, a = adresa_dvb(url, (self._din_mediu("stare_ait", {}) or {}).get("aplicatii"), self._infoCarusel())
			if not adresa:
				self._ev({"ev": "aplicatie-eroare"})
				return
			self._pornesteServiciu()
			if a is not None:
				self.aplicatie, self._nume = (a.get("org"), a.get("id")), a.get("nume") or ""
			self.legata = True
			if self.aratat:
				self._cereAscunde()       # new application, bound to the channel, starts hidden (ch. 6.2.2.4)
			self._asteapta_arata = True
			self._ceas_arata.start(TERMEN_ARATA_MS, True)
		elif low.startswith(("http://", "https://")) and len(url) <= 2048 and not any(c in url for c in "\r\n "):
			adresa = url
			self.aplicatie, self.legata, self._nume = None, False, ""
			self._opresteServiciu()        # channel independence: the channel is no longer selected (ch. 6.2.2.6)
		else:
			self._ev({"ev": "aplicatie-eroare"})
			return
		_jurnal("aplicatie noua din cea de acum (%s)" % ("din AIT" if self.legata else "independenta de canal"))
		self._rosu_trimis_la = None        # closing the new application is not related to the VK_RED sent to the previous one
		self.masca = MASCA_MAXIM
		# new document starts with unbound video/broadcast: image on full screen until it requests something else
		self.video_legat, self.fereastra, self.ecran_intreg = False, None, False
		self._refuz_decodor_spus = None  # HBW1: decoder refusal is written again for the next application
		self._aplicaFereastra()
		self._trimite("app", "canal", "programe", "taste")
		self.nav.url(adresa)
		self._aplicatie_noua_la = self._timp()
		if not self.legata and not self.aratat:
			self._cereArata()              # independent applications are visible without show() (ch. 6.2.2.4)

	# ------------------------------------------------ keys

	def _legaTaste(self, da):
		if da == self._taste:
			return
		try:
			h = self.m.harta_taste()
			if da:
				h.bindAction("", PRIORITATE_TASTE, self._tasta)
			else:
				h.unbindAction("", self._tasta)
			self._taste = da
		except Exception as e:
			_jurnal("legarea tastelor: %s" % e)

	def _ascunsa(self):
		return self.strat and self.pornita and not self.aratat and not self._asteapta_arata

	def _tasta(self, cod, flag):
		if cod in (KEY_EXIT, KEY_BACK):
			apasare = getattr(self, "_inapoiApasat", None)
			if flag == 0:
				self._inapoiApasat = None
				apasare = None
			if flag not in (0, 1) and (self.aratat or apasare is not None):
				# The way out of an application that no longer answers Back (frozen, black screen): one press stays Back.
				if (apasare is not None and apasare[0] == KEY_EXIT and self.nav is apasare[2] and self.nav is not None
						and self._timp() - apasare[3] >= EXIT_TINUT_S):
					self._inapoiApasat = None
					self.inchide(motiv="EXIT tinut")
				return 1
			if flag == 1 and apasare is not None and apasare[0] == cod:
				self._inapoiApasat = None
				if apasare[1] == KEY_BACK and self.nav is apasare[2] and self.nav is not None:
					self.nav.tasta(KEY_BACK, 0)
				return 1
		if cod == KEY_BACK and not self.aratat and not self.fundal and not self._ascunsa():
			cod = KEY_EXIT  # same cancellation of the ongoing startup
		if self.nav is None:
			if self._recuperareCeruta is not None:
				if cod == KEY_EXIT and flag == 0:
					self.inchide(motiv="EXIT")
				return 1
			if self._pregatirePornire is not None and cod == KEY_EXIT:
				if flag == 0:
					self.inchide(motiv="EXIT")
				return 1
			if self._car_asteapta is not None:
				if cod == KEY_EXIT:
					if flag == 0:
						self._anuleazaCarusel(motiv="EXIT")
					return 1                       # carousel is loading: EXIT cancels
				if tasta_la_incarcare(cod) == NIMIC:
					return 1
			return 0
		ascunsa = self._ascunsa()
		if self.aratat and cod in (KEY_EXIT, KEY_BACK):
			if flag == 1:
				return 1
			from Components.HdsAplicatii import exitInapoi
			original = cod
			cod = cod_inapoi(cod, True, self.masca if self.strat else None, exitInapoi())
			self._inapoiApasat = (original, cod, self.nav, self._timp())
		if not self.aratat and not ascunsa and not self.fundal:
			# loading (until show() or TERMEN_ARATA_MS): colors do not open enigma2 screens over the application
			fel = tasta_la_incarcare(cod, self.masca if self.strat else None, self.pornita, self._tasta_pornire)
			if fel == APLICATIE:
				v = VALOARE_TASTA.get(flag)
				if v is not None:
					self.nav.tasta(cod, v)
				return 1
			if fel == NIMIC:
				if flag == 0:
					_jurnal("tasta %d tinuta: aplicatia se incarca" % cod)
				return 1
		fel = fel_tasta(cod, self.aratat, self.masca if self.strat else None, ascunsa)
		if fel == RECEPTOR:
			return 0
		if fel == INCHIDE:
			if flag == 0:
				self.inchide(motiv="EXIT")
			return 0 if ascunsa else 1
		if fel == APLICATIE:
			if ascunsa and not self.m.bara_libera():
				return 0
			if ascunsa and not self._aratata_vreodata and cod not in (KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE):
				return 0                       # not yet seen: OK, arrows, and digits remain enigma2's
			v = VALOARE_TASTA.get(flag)
			if v is not None:
				if cod == KEY_RED:
					self._rosu_trimis_la = None   # user's RED: a closing after it is intentional
				self._reactieRosu("tasta omului")    # user has the remote control: no VK_RED repeated by the receiver
				self.nav.tasta(cod, v)
		return 1

	def _filmPeEcran(self):
		film = getattr(self, "_av", None)
		return self.aratat and (getattr(self, "_decodor_imprumutat", False) or
			film is not None and film.get("joc") in (AV_REDA, AV_PAUZA))

	def _trimiteRosu(self, _semn=None, _pregatit=False):
		if self.nav is None:
			return
		if self.strat and self._filmPeEcran():
			self._rosu_de_trimis = self._rosu_in_asteptare = False
			self._opresteUrmarirea()
			_jurnal("filmul aplicatiei este pe ecran: fara tasta automata")
			return
		if self.strat:
			if not self.pornita or not self._rosu_de_trimis:
				return
			if not (self.masca or 0) & self._masca_tasta:
				self._rosu_in_asteptare = True   # sent when the application puts its key in the mask
				return
		elif not self.aratat:
			return
		# AS281: the application has already started the movie; synthetic RED would change the page or open VOD.
		if self.strat and self.aratat and self._avActiv():
			self._rosu_in_asteptare = False
			self._opresteUrmarirea()
			_jurnal("AS281: aplicatia reda deja filmul; fara ROSU automat")
			return
		cere = getattr(self.m, "cere_semn_ecran", None)
		if not _pregatit and cere is not None and self.strat and self.aratat:
			if getattr(self, "_rosuCerereSemn", None) is not None:
				return
			token, nav, url = object(), self.nav, self._url
			self._rosuCerereSemn = token
			def gata(semn):
				if (getattr(self, "_rosuCerereSemn", None) is token and self.nav is nav
					and self._url == url and self.aratat and not self._inchidere):
					self._rosuCerereSemn = None
					self._trimiteRosu(semn, True)
			if cere(gata):
				return
			self._rosuCerereSemn = None
			_pregatit = True
		if self.strat:
			self._rosu_de_trimis = False
		semn = _semn if _pregatit else (self._din_mediu("semn_ecran", None) if self.strat and self.aratat else None)
		self._rosu_trimis_la = self._timp()
		self.nav.tasta(self._tasta_pornire, 1)
		self.nav.tasta(self._tasta_pornire, 0)
		if semn is not None:
			# tracked RED: an application that wasn't ready yet receives it again (once), see urmare_rosu
			gol = semn[0] < ROSU_DESEN_MINIM
			lent = procesor_lent()
			self._rosu_urmarit = {"gol": gol, "semn": semn, "pasi": 0, "vazut": 0, "lent": lent}
			self._ceas_rosu_urma.start(ROSU_PAS_MS, False)
			_jurnal("%s trimis, urmarit (ecranul %s%s)" % ("VK_BLUE" if self._tasta_pornire == KEY_BLUE else "VK_RED",
				"gol" if gol else "cu ceva", ", receptor lent" if lent else ""))

	def _opresteUrmarirea(self):
		self._rosuCerereSemn = None
		self._rosu_urmarit = None
		self._ceas_rosu_urma.stop()

	def _reactieRosu(self, motiv):
		"""The application did something showing it received VK_RED (or the user took the remote): no repetition."""
		self._rosuCerereSemn = None
		if self._rosu_urmarit is not None:
			_jurnal("VK_RED primit de aplicatie (%s)" % motiv)
			self._opresteUrmarirea()

	def _urmaresteRosu(self):
		u = self._rosu_urmarit
		if u is None or self.nav is None or not self.aratat or self.fundal:
			self._opresteUrmarirea()
			return
		if self._filmPeEcran():
			self._reactieRosu("filmul aplicatiei")
			return
		cere = getattr(self.m, "cere_semn_ecran", None)
		if cere is not None:
			if u.get("citire"):
				return
			u["citire"] = True
			def gata(semn):
				u["citire"] = False
				self._dupaSemnRosu(u, semn)
			if not cere(gata):
				u["citire"] = False
			return
		self._dupaSemnRosu(u, self._din_mediu("semn_ecran", None))

	def _dupaSemnRosu(self, u, semn):
		if u is not self._rosu_urmarit or self.nav is None or not self.aratat or self.fundal or self._inchidere:
			return
		if self._filmPeEcran():
			self._reactieRosu("filmul aplicatiei")
			return
		u["pasi"] += 1
		fapta, u["vazut"] = urmare_rosu(u["gol"], u["semn"], semn, u["vazut"],
			u["pasi"] * ROSU_PAS_MS, u.get("lent", False))
		if fapta == ASTEAPTA:
			return
		self._opresteUrmarirea()
		if fapta == RENUNTA and u.get("lent"):
			_jurnal("receptor lent: nicio reactie vazuta in %d ms; VK_RED nu se mai trimite (ar inchide bara aplicatiei)" %
				(u["pasi"] * ROSU_PAS_MS))
			return
		nimic = u["gol"] and u["vazut"] < 2
		if fapta == REACTIE:
			_jurnal("VK_RED primit de aplicatie (ecranul)")
		elif fapta == REPETA and u["gol"] and not nimic and u.get("masca"):
			# new mask, then its small sign: the application received the key and responded (a small bar), without another key
			_jurnal("VK_RED primit de aplicatie (masca, apoi semnul ei)")
		elif fapta == REPETA:
			u["repetari"] = u.get("repetari", 0) + 1
			_jurnal("%s trimis din nou dupa %d ms (%s)" % ("VK_BLUE" if self._tasta_pornire == KEY_BLUE else "VK_RED",
				u["pasi"] * ROSU_PAS_MS, ("semnul aplicatiei aparut" if not nimic else "nimic desenat, a %d-a oara" %
				u["repetari"]) if u["gol"] else "ecranul neschimbat"))
			self._rosu_trimis_la = self._timp()
			self.nav.tasta(self._tasta_pornire, 1)
			self.nav.tasta(self._tasta_pornire, 0)
			if nimic and u["repetari"] < ROSU_GOL_REPETARI:
				# still nothing on screen: the application is not yet listening for keys (sometimes 4-9s after show());
				# tracking continues and the key goes out again over ROSU_SEMN_MAXIM_MS, until drawing, user key, or end
				u["pasi"], u["vazut"] = 0, 0
				self._rosu_urmarit = u
				self._ceas_rosu_urma.start(ROSU_PAS_MS, False)

	def laIncarcare(self):
		"""Launcher starts a new page (INCARCARE): after VK_RED, the application received it and continues. The
		movie started by the previous page stops (the A/V object leaves with it)."""
		self._reactieRosu("pagina noua")
		self._avOpreste()

	# ------------------------------------------------ guard

	def _evenimentCanal(self, ev):
		# called from Navigation.dispatchEvent: no exception exits.
		try:
			if self.nav is None:
				if self._pregatirePornire is not None and ev in self._ev_canal:
					self._anuleazaPregatirea()
				if self._car_asteapta is not None and ev in self._ev_canal:
					self._anuleazaCarusel(motiv="canalul schimbat")
				return
			self._broadcastTrimite()
			if self._av is not None and self._avEveniment(ev):
				return
			if ev in self._ev_canal:
				if self._zap is not None or self._timp() < self._ignora_pana:
					return                     # change requested by the application (setChannel, stop, release)
				if self._pastreazaLaZap():
					return                     # remains (hidden) if signaled in the new channel as well
				if self.serviciu_oprit and self._din_mediu("ref_curent", "") not in ("", self.serviciu_oprit):
					self.serviciu_oprit = None     # user chose another channel: the one stopped by the application does not restart
				self.inchide(motiv="canalul schimbat")
			elif ev in self._ev_ait:
				if self._zap is not None:
					self._verificaZap()
				elif self._zap_om is not None:
					self._verificaZapOm()
				else:
					self._verificaAitAcum()
					self._trimite("app")           # app.ait (to be started via dvb://current.ait) after the new AIT
			elif ev in self._ev_eit and self.strat and self.legata and self._zap is None and self._zap_om is None:
				p = self._programe_acum()
				if p != self._programe:
					self._programe = p
					self.nav.hbbtvParte("programe", p)
					self._ev({"ev": "programe"})
		except Exception as e:
			_jurnal("eveniment: %s" % e)

	def _verifica(self):
		if self.nav is None:
			self._ceas.stop()
			return
		try:
			self._broadcastTrimite()
			if self.m.in_standby() or self.m.in_timeshift():
				self.inchide(motiv="standby sau timeshift")
				return
			if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
				# recording has priority (unseen: no message)
				self.inchide(None if self.fundal else "inregistrare-oprire", motiv="inregistrare")
				return
			if self.fundal and not self._din_mediu("autostart_pornit", False):
				self.inchide(motiv="pornirea automata oprita din setari")
				return
			if not self._din_mediu("hbbtv_pornit", True):
				self.inchide(motiv="HbbTV oprit din setari")
				return
			if self._zap is not None:
				self._verificaZap()
			elif self._zap_om is not None:
				self._verificaZapOm()
			elif (not self.serviciu_oprit and self._av is None and self._timp() >= self._ignora_pana and
					self.m.ref_curent() != self.ref):
				if not self._pastreazaLaZap():
					self.inchide(motiv="canalul schimbat")
					return
			if self.nav is None:
				return
			if self._arata_cerut and self.pornita and not self._asteapta_arata and not self.fundal and self.m.bara_libera():
				self._cereArata()
			# NAV10: application seen with swap calculated; the unseen one on real memory
			mem = self.m.memorie_libera_kb() if self.fundal else self._din_mediu(
				"memorie_cu_swap_kb", None) or self.m.memorie_libera_kb()
			prag = MEMORIE_FUNDAL_KB if self.fundal else MEMORIE_OPRIRE_KB
			if not pePC() and mem is not None and mem < prag:
				if not self.fundal:
					self._din_mediu("anunta_memorie_putina", None)
				_jurnal("memorie libera %d kB, aplicatia se inchide" % mem)
				self.inchide(None if self.fundal else "memorie-oprire", motiv="memorie")
		except Exception as e:
			_jurnal("verificare: %s" % e)

	def inchide(self, mesaj=None, motiv=None):
		if self._recuperareCeruta is not None:
			self._recuperareCeruta = None
			self._ceas_recuperare.stop()
			self.m.arata_incarcare(False)
			self._legaTaste(False)
		self._anuleazaPregatirea()
		"""Aplicatia se inchide (canalul ramane); `mesaj` (cheie din TEXTE) se arata dupa; `motiv` numai in jurnal."""
		if motiv != "canalul schimbat":
			self._anuleazaRosuDupaOprire()
		if self.nav is None:
			return
		if mesaj and not self._mesaj:
			self._mesaj = mesaj
		if motiv and not getattr(self, "_motiv", None):
			self._motiv = motiv
		# channel image on full screen BEFORE the browser clears its layer: otherwise, between clearing and laOprit
		# (WebKit stop, process exit), the small image from the application window is seen for a moment (measured on
		# receiver: 200 ms)
		mica = self._video_pus is not None
		self._inchidere = True
		if self._av is not None:
			self._av.pop("cauta_amanat", None)
		self._aplicaFereastra()
		if mica and self._video_pus is None:
			self._din_mediu("asteapta_ms", None, INCHIDERE_ASTEAPTA_MS)
		self.nav.opreste()

	# ------------------------------------------------ lansator.Ascultator

	def laPas(self, pas, procent):
		if self.nav is not None and pas == "pornire" and not self.fundal:
			self.m.arata_incarcare(True)

	def poateArata(self):
		"""No layer (H2): the first page is shown immediately, if the bar is free. An automatically started application cannot be
		kept hidden without a layer: it stops (and is no longer attempted on this channel)."""
		self.m.arata_incarcare(False)
		if self.fundal:
			_jurnal("pornirea automata cere stratul HbbTV; aplicatia se opreste")
			self._automat_refuzat = self.ref
			return False
		if not self.m.bara_libera():
			_jurnal("alta fereastra peste bara; aplicatia nu se arata")
			return False
		self.m.ascunde_bara()
		return True

	def laPrimaPaginaAscunsa(self):
		"""With layer: the first page arrived, the application remains hidden until show() (small window remains). Automatically
		started: remains unseen (no frames) until RED, without term and without VK_RED."""
		if self.nav is None:
			return
		self.pornita = True
		self._verificaDesenul()
		if self.fundal:
			self._vizibil(False)
			_jurnal("aplicatia pornita automat e gata, ascunsa (ROSU o arata)")
			return
		self._asteapta_arata = True
		self._ceas_arata.start(TERMEN_ARATA_MS, True)
		if self.autostart:
			self._rosu_de_trimis = True
			self._ceas_rosu.start(ROSU_FARA_ARATA_MS, True)   # reserve: application that shows only at RED
		if self._arata_cerut:
			self._cereArata()

	def laAratat(self):
		self.aratat = True
		self.pornita = True
		_jurnal("aplicatia e pe ecran")
		if self.autostart and not self.strat:
			self._ceas_rosu.start(ROSU_DUPA_MS, True)

	def laEcranInapoi(self):
		self.m.redeseneaza()

	def laCerere(self, fel, date):
		if self.nav is not None:
			self.nav.reia()

	def laFavorit(self, adresa, titlu):
		pass

	def _verificaDesenul(self):
		"""GL crashed in the web process (line "RESERVA procesor proces-web-cazut": Skia doesn't work on Mali-450):
		subsequent applications start directly on the processor, without the lost startup (until enigma2 restart)."""
		rezerva = str(getattr(self.nav, "rezerva", "") or "")
		if "proces-web-cazut" in rezerva and not self._desen_procesor:
			self._desen_procesor = True
			_jurnal("GL a cazut: aplicatiile urmatoare pornesc direct pe procesor")

	def laOprit(self, motiv):
		self._verificaDesenul()
		self._legaTaste(False)
		self._ceas.stop()
		self._ceas_rosu.stop()
		self._ceas_rosu_urma.stop()
		self._ceas_arata.stop()
		self._ceas_anunt.stop()
		self._ceas_incarca.stop()
		self.m.asculta_nav(self._evenimentCanal, False)
		self.m.arata_incarcare(False)
		# application carousel (if it came from it): reader, server, and folder leave at any closing
		self._ceas_carusel.stop()
		self._car_asteapta = None
		self._opresteCarusel()
		nav, self.nav = self.nav, None
		# before _gol(): the application had started (first page arrived) or had been seen on screen at least once
		pornita, vazuta = self.pornita, self.aratat or self._aratata_vreodata
		self.aratat = False
		nevazuta, ref = self.fundal, self.ref
		mesaj, self._mesaj = self._mesaj, None
		motiv_jurnal, self._motiv = getattr(self, "_motiv", None), None
		url, agent = self._url, self._agent
		self._avOpreste()                      # application movie stops with it
		self._decodorOpreste()                 # <video>: decoder rights returned, remaining processes with it stopped
		self._aplicaFereastra()                # channel image on full screen at any closing (and on crash)
		self._pornesteServiciu()
		self._gol()
		if nav is not None:
			curata = getattr(self.m, "dateOprire", None)
			if curata is not None:
				curata()
		_jurnal("inchisa (%s%s)" % (motiv or mesaj or motiv_jurnal or "de om", ", era nevazuta" if nevazuta else ""))
		if nevazuta:
			# automatically started and unseen: no message; restarts only after a closing given by the channel (zap); any
			# other (destroyApplication, error, guard, crash, ceded place) stops it on this channel until the next zap
			if motiv is not None or mesaj or motiv_jurnal not in INCHIDERI_DE_CANAL:
				self._automat_refuzat = ref
		elif mesaj:
			self.m.mesaj(text_mesaj(mesaj, _))
		elif motiv is not None and nav is not None:
			# "did not start" only when it really didn't start; an application that started (SAT.1 Gold: on screen
			# 7s, then browser crash) "closed"
			L = self.m.lansator()
			eroare = L.textEroare(motiv, _)
			# without first page: real reason, if found (non-existent address, moved page, no internet...); NAV10:
			# browser that is missing or installing now has the known reason, without internet research
			if pornita or motiv in MOTIVE_NAVIGATOR_LIPSA or not self._spuneMotivul("nu-a-pornit", url, agent, baza=eroare):
				self.m.mesaj(text_mesaj("s-a-inchis" if pornita else "nu-a-pornit", _) + "\n\n" + eroare)
		elif motiv_jurnal == "destroyApplication" and not vazuta and nav is not None:
			# application closed itself before showing: otherwise the user only sees the "starting" window disappearing
			if not self._spuneMotivul("s-a-inchis-singura", url, agent):
				self.m.mesaj(text_mesaj("s-a-inchis-singura", _))
		if self._ascultare_automata:
			# ETSI TS 102 796 ch. 6.2.2.3: after application exit, the AUTOSTART one starts again (here hidden); after a zap,
			# the new channel's one
			self._ceas_automat.start(AUTOMAT_DUPA_MS, True)


_CONTROLOR = []


def stareAsistenta():
	"""Current snapshot, on the enigma2 thread; reading does not start the application or the controller."""
	if not _CONTROLOR:
		return {"controlor": False, "navigator": False}
	c = _CONTROLOR[0]
	u = c._rosu_urmarit or {}
	return {"controlor": True, "navigator": c.nav is not None,
		"aratata": bool(c.aratat), "pagina_pornita": bool(c.pornita),
		"strat": bool(c.strat), "fundal": bool(c.fundal), "taste": bool(c._taste),
		"masca_taste": c.masca, "asteapta_arata": bool(c._asteapta_arata),
		"rosu_trimis_la": c._rosu_trimis_la, "rosu_de_trimis": bool(c._rosu_de_trimis),
		"rosu_in_asteptare": bool(c._rosu_in_asteptare), "rosu_repetari": u.get("repetari", 0),
		"decodor_imprumutat": bool(c._decodor_imprumutat), "film_av": c._av is not None}
_ASCULTA_TRADUCEREA = []


def traducere_pagina(cheie):
	""""translation" for page config: {port, key} when "Tradu HbbTV" is on (port 0 when web interface is not
	listening: then the page script translates only via the 0.7.0 launcher bridge), otherwise None (no key or no
	translation module: nothing)"""
	if not cheie:
		return None
	try:
		from Components import HdsTraducereTexte
		if not HdsTraducereTexte.poartaDeschisa("hbbtv"):
			return None
		web = sys.modules.get("Plugins.Extensions.HdsWebControl.plugin")
		port = int(web.portFolosit()) if web is not None else 0
	except Exception as e:
		_jurnal("traducerea: %s" % e.__class__.__name__)
		return None
	if not 0 < port < 65536:
		port = 0
	return {"port": port, "cheie": cheie}


TRADU_ID = re.compile(r"^[0-9a-z]{1,16}$")
TRADU_MAX_TEXTE = 60          # like in HdsWebControl/traducere_hbbtv_web.py
TRADU_MAX_TEXT = 1500


def raspuns_traducere(cerere, X=None):
	"""page request ({"t": [texts]}) -> response, like the web interface: {"result": True, "t": [translation | 0 | None]}
	(0 = original remains, None = still translating: page requests again later), {"result": False, "oprit": True}
	when setting is off or no service is ready, {"result": False} for a wrong request. Does not throw."""
	texte = cerere.get("t") if isinstance(cerere, dict) else None
	if not isinstance(texte, list) or len(texte) > TRADU_MAX_TEXTE or not all(isinstance(t, str) and len(t) <= TRADU_MAX_TEXT
			for t in texte):
		return {"result": False}
	try:
		if X is None:
			from Components import HdsTraducereTexte as X
		if not X.poartaDeschisa("hbbtv"):
			return {"result": False, "oprit": True}
		lista, stare = X.traduceri("hbbtv", texte)
	except Exception as e:
		_jurnal("traducerea: %s" % e.__class__.__name__)
		return {"result": False, "oprit": True}
	if stare == X.STARE_OPRIT:
		return {"result": False, "oprit": True}
	rez = []
	for t, v in zip(texte, lista):
		if v is None:
			rez.append(None)
		elif v == t or not v:
			rez.append(0)
		else:
			rez.append(v)
	return {"result": True, "t": rez}


def _asculta_traducerea(c):
	"""once: the controller finds out when translation settings change (config sent again)"""
	if _ASCULTA_TRADUCEREA:
		return
	try:
		from Components import HdsTraducereTexte
		HdsTraducereTexte.ascultaSchimbarile(c._laTraducere)
		_ASCULTA_TRADUCEREA.append(True)
	except Exception as e:
		_jurnal("traducerea: %s" % e.__class__.__name__)


def cheieTraducere():
	"""current HbbTV application key for text translation (HdsWebControl/traducere_hbbtv_web.py), or None
	when no application is running"""
	if not _CONTROLOR or _CONTROLOR[0].nav is None:
		return None
	return _CONTROLOR[0]._cheie_trad


def controlor(session):
	if not _CONTROLOR:
		mediu = Mediu(session)
		c = Controlor(mediu)
		mediu.inregistrare_pornita()
		_CONTROLOR.append(c)
	elif _CONTROLOR[0].m.session is not session:
		c = _CONTROLOR[0]
		vechi = getattr(getattr(c.m.session, "nav", None), "event", ())
		nou = getattr(getattr(session, "nav", None), "event", None)
		if vechi is not nou:
			for functie in tuple(vechi):
				if getattr(functie, "__self__", None) is c:
					vechi.remove(functie)
					if nou is not None and functie not in nou:
						nou.append(functie)
		c.m.session = session
		c.m.inregistrare_pornita()
	return _CONTROLOR[0]


def porneste(session):
	"""Once, at enigma2 startup (mytest.py): video window left small by an HbbTV application before an interface
	crash is set to full screen, remaining carousel folder is deleted, and the controller listens to the played channel for automatic startup
	(does nothing while setting is off)."""
	video_intreg_la_pornire()
	try:
		Mediu(session).decodor_la_pornire()   # <video> (HVA-075): after a crash, video0/audio0 back to root
	except Exception as e:
		_jurnal("decodorul la pornire: %s" % e)
	try:
		# carousel left from an interface crash. Server module (http.server, socketserver, carousel demux)
		# is imported only when something actually remained: the import held the interface thread 5-7s at
		# every startup (guard line get_data <- starts, 0.7.5), so it usually finds nothing to delete
		if os.path.lexists(DOSAR_CARUSEL_RAMAS):
			_server().curata(DOSAR_CARUSEL_RAMAS)
	except Exception as e:
		_jurnal("caruselul ramas: %s" % e)
	c = controlor(session)
	c.porneste_ascultarea()
	return c


def setari_salvate():
	"""After saving navigator settings (TV: ecrane.HdsNavigatorSetari.salveaza; web:
	navigator_web.seteaza): HbbTV off -> any HbbTV application closes immediately; auto-start off -> unseen
	application closes, on -> checks current channel. Config notifications do not reach here on save
	(changedFinal comes from onDeselect, and from web not at all), hence the direct call."""
	# Live DVB can already be reading the AIT before any application is opened.
	h = _hbbtv()
	enabled = h.hbbtv_pornit()
	try:
		from enigma import hdsSetAITReading
	except ImportError:
		pass  # Older bindings and standalone PC tests.
	else:
		hdsSetAITReading(enabled)
	if not enabled:
		watcher = h.urmaritor()
		if watcher is not None:
			watcher.clearAIT()
	if not _CONTROLOR:
		return
	c = _CONTROLOR[0]
	if not c._din_mediu("hbbtv_pornit", True):
		c.laSetareaHbbtv(False)
		return
	c.laSetareaAutomata(c._din_mediu("autostart_pornit", False) or c._din_mediu("canal_virtual", False))


def apasaRosu(bara):
	"""From Screens/InfoBar.py: 1 when RED did something, 0 when the key must proceed."""
	try:
		return controlor(bara.session).rosu(bara)
	except Exception as e:
		_jurnal("ROSU: %s" % e)
		return 0


def deschisa():
	"""HbbTV application is now open (or starting), launched by user or shown with RED (not the one started automatically and still
	unseen)."""
	return bool(_CONTROLOR and _CONTROLOR[0].nav is not None and not _CONTROLOR[0].fundal)


def ultima():
	"""For web (/api/browser): reason for the last HbbTV application that failed to start, closed itself, or did not
	show: {"reason", "text" (untranslated, key from TEXTE), "time"}, or None. No addresses."""
	if not _CONTROLOR or not _CONTROLOR[0]._ultima:
		return None
	return dict(_CONTROLOR[0]._ultima)
