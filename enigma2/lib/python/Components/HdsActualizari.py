# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsActualizari.py: "Software update" via opkg packages, from the image feed. The
# screen is Screens/HdsActualizari.py, web page HdsWebControl/actualizari_web.py; both read and start everything
# from here (single status, one job at a time).
#
# The feed: https://stb.hdsatelit.com/feed/<channel>/<base>/<arch>/ (Packages.gz and .ipk) and .../<base>/stare.json, where
# <base> is the image written on the receiver (version= from /etc/hdsatelit-model, set by the image recipe and untouched
# by packages). Opkg sources: /etc/opkg/hdsatelit-feed.conf (public channel, from image) and
# /etc/opkg/hdsatelit-proba-feed.conf (test channel, only on our receivers, set by the kit along with the password from
# /home/root/.netrc). The password does not stay in addresses: opkg would write it in "Downloading ..."; the wget started by opkg
# takes it from $HOME/.netrc (enigma2 has HOME=/, hence the /.netrc link), and stare.json is requested from here with it.
#
# The unique feed (0.7.9, UNF9): the base from addresses (of the feed) and the written base (version= from /etc/hdsatelit-model:
# kernel, modules, base libraries, which never come via feed) are not necessarily the same anymore. A feed with "unique": true in
# stare.json belongs to all bases written since "imagine_minima", on the x.y line of its base. The transition is ordered
# by the signed stare.json of the base feed, with "feed_unic": <unique feed base>: stare_cu_feedul_unic then reads the stare.json
# of the unique feed on the same channel and proceeds only if it is signed, is unique, has all receiver architectures in
# "indexes", imagine_minima is not newer than the written base, and the written base is not in "intoarce_baze"; the transition
# atomically rewrites only the HD Satelit feed lines in CONF_PUBLIC and CONF_PROBA (base from address). "intoarce_baze" from
# the unique feed sends the receiver back to the feed of its written base (address is rebuilt from version=). No texts on screen:
# everything is written to the log. The verdict requires stare.json "base" = base from addresses and, when it is not the written
# base, "unique": true; imagine_minima is compared with the written base.
#
# Anonymous counting (0.7.9, UNF9): each stare.json request has the ANTET_NUMARARE header with a random installation
# number (FISIER_INSTALARE, made once with os.urandom; it is not a MAC, serial or other device sign), the running
# version, written base and model (machinebuild=); the server counts receivers by version
# (tools/stb/numara_receptoare.py).
#
# Search: stare.json (on a separate thread), then `opkg update`, then the plan (on a separate thread): installed
# packages for which the channel's HD Satelit sources have a newer version, with dependencies checked against
# what is installed (and against names given via Provides, like opkg). A base's feed is common to multiple machines (V10,
# SF8008 and MINI): plan packages are searched in stare.json by name AND architecture (of the stanza from the receiver's
# lists, so one from arch.conf), so that the same name made for two machines gives each its own file. Installation: `opkg install <file>` (Signature), only at the user's request and only if the verdict
# allows it; after it, the interface must be restarted (enigma2 files on disk changed under the running interface),
# so nothing else starts from here until then.
#
# Verdict "new image" (not installed, reason given): stare.json requests it, feed base different from
# receiver base, minimum image larger, a kernel package, drivers or base libraries in the plan, a dependency the
# image doesn't have, or more than PRAG_PACHETE packages. There is no "continue anyway".
#
# Versions: the user sees only the version (0.3.2), i.e., the part before "+git"
# from the installed enigma2-hdsatelit package version and the "version" field from stare.json; each update via
# packages has the next number (construieste-pachete.sh). The base (image written from stick, /etc/hdsatelit-model) is only
# for the feed and is shown as a detail ("Base image" in "About" and at the new image warning). The "update" field
# in stare.json is an internal number (increases with each publication): links the web page to the seen result.
#
# Daily check (VerificareZilnica, started from mytest.py at each interface boot, so also after an update
# and at the first boot of a new image): only stare.json, at 5 minutes after boot and then once a day, only with
# active internet (FARA_RETEA_S); announces each new update (or new image) only once; stopped from the screen or
# web page (config.hds_actualizari.daily). From 0.8.0 (AUT1), with Automatic updates on (config.hds_actualizari.automatic,
# Yes), a new version from the feed is no longer announced: it installs itself in standby or at night,
# and at the first use after, what changed is shown briefly (see AUTO_CEAS_S).
#
# "What's new": stare.json also has the "versions" field (written by oe-build/feed_actualizare.py
# from the image log): news of each version published on this base, in Romanian and English. On search, only versions
# newer than the installed one are kept, up to the one on the server (from 0.3.2 to 0.3.5: 0.3.5, 0.3.4 and 0.3.3),
# and the screen and web page show them grouped, in the receiver's language (news, text_noutati). A stare.json
# without the field (older feeds) or with it corrupted shows "ce_e_nou" of the version on the server, as before.
#
# Signature: the receiver installs only what is signed by HD Satelit, even if
# the feed server were hacked. stare.json is received only with stare.json.sig next to it, verified on the received
# bytes with the keys from Components/HdsSemnatura.py; signed stare.json keeps sha256 for each <arch>/Packages
# ("indexes") and for each .ipk. After `opkg update`, the feed lists must be exactly the signed ones (otherwise they are
# deleted). On installation, plan packages are downloaded here, in DOSAR_PACHETE, verified (size and sha256 signed) and
# only then opkg installs them from the file (`opkg install <path>`: local file has priority, so the verified bytes are
# installed, not a newer version from another source). Any mismatch gives the UNSIGNED status ("Update is not signed by
# HD Satelit; not installing.") and nothing reaches opkg. After an `opkg update` of Extensions, pazeste_listele
# deletes HD Satelit lists that are not those from the last signed stare.json. opkg 0.8.0 from the image knows signatures
# only via gpg (not compiled with it), that's why the verification is here.
#
# "Quick update" (web page, actualizeazaRapid): a single click searches, installs if there is an update to install
# and restarts the interface, all here, on the receiver (the page can be closed after pressing). Search and
# installation are exactly search() and install(), with the same checks (signature, packages, verdict); any other
# result (up to date, new image, unsigned, no network, an error) stops the quick mode and leaves the usual message.
# The restart is given by the web page (TryQuitMainloop 3, safe path), only when it wouldn't ask on the TV:
# while a recording is in progress or starts in less than 6 minutes, while a background job is running or while a
# restart question is on screen, it waits and tries again, then the interface restarts itself (like TryQuitMainloop
# when no one answers the question).
#
# Installation success: every plan package has the new version in its opkg status. The opkg exit code alone is not decisive:
# `opkg install` configures at the end ANY other receiver package left unconfigured (a foreign extension whose
# postinst failed during its own installation) and exits with 255 when that one fails again, even though the update installed
# completely. In that case, the installation is successful, and the code and unconfigured packages are written only to the
# log (the web page shows it), not on the TV.
#
# The log (LOG) resides in the log folder on internal memory: it persists after reboot (testers send it from there) and is
# visible in System Logs, on the TV and in the web interface; at most MARIME_JURNAL, then it moves to <name>.1.
#
# The module imports nothing from enigma at load time (PC tests: tests/test_actualizari_pachete_*.py,
# tests/test_semnare_actualizari.py, tests/test_actualizare_rapida.py and tests/test_actualizari_arhitectura_provides.py).

import base64
import gzip
import hashlib
import json
import os
import re
import http.client
import shutil
import socket
import stat
import threading
import time
import zlib
from functools import cmp_to_key

try:
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError, URLError
except ImportError:  # Python 2 (old tests)
	from urllib2 import Request, urlopen, HTTPError, URLError

try:
	from Components import HdsPachete as P
except ImportError:  # PC tests: module loaded alone, from the Components folder
	import HdsPachete as P

try:
	from Components import HdsTransportRezerva as TransportRezerva
except ImportError:
	import HdsTransportRezerva as TransportRezerva


def N_(text):
	"""Mark a text for xgettext (--keyword=N_) without translating it now."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


ADRESA_FEED = 'https://stb.hdsatelit.com/feed'
GAZDA_FEED = 'stb.hdsatelit.com'
FISIER_MODEL = '/etc/hdsatelit-model'
# DHB0412A (04.12.2026): Dreambox DM500HD variant B (variant=nand-mica in FISIER_MODEL): system resides in internal
# memory as squashfs (read-only) with a writable layer of ~8 MiB; a feed update of an image package would copy it
# entirely into the writable layer (enigma2-hdsatelit is tens of MB). Image packages (list made at build,
# classes/hds-nand-mica.bbclass from the layer) change only with the new image (.nfi); what was taken from the feed on
# request (languages, plugins) updates as before.
FISIER_PACHETE_NAND = '/usr/share/hdsatelit/pachete-imagine-nand.txt'
CONF_PUBLIC = '/etc/opkg/hdsatelit-feed.conf'
CONF_PROBA = '/etc/opkg/hdsatelit-proba-feed.conf'
NETRC = ('/home/root/.netrc', '/.netrc')
# opkg lock: opkg 0.10 in the image takes it in /run/opkg.lock (opkg.conf has no lock_file; seen on the test receiver during an
# installation, 11.11.2026). /var/run leads to /var/volatile/run, another folder, where opkg never puts it: with only
# /var/run/opkg.lock, opkg_ocupat saw no installation (Extensions, SSH). The old path remains second (other versions).
LACAT_OPKG = '/run/opkg.lock'
LACATE_OPKG = (LACAT_OPKG, '/var/run/opkg.lock')
JURNAL = P.DOSAR_JURNALE + '/hds-actualizari.log'
MARIME_JURNAL = P.MARIME_JURNAL
PACHET_PRINCIPAL = 'enigma2-hdsatelit'
PRAG_PACHETE = 150
# The packages counted for the free space also have the new dependencies, not only the plan: 72 in the plan of a ZGEMMA H8.2H SE from
# 0.8.0 to 0.8.2, 186 with them. With PRAG_PACHETE there, an update with the sizes in its feed was refused (RCA2212A A4).
PRAG_PACHETE_SPATIU = 1000
# Base feed state (stare.json) grows with each new model (drivers and machine additions, ~15-20 KB per model): 250 KB
# for 13 models in 0.7.4 (12.11.2026). 2 MB is enough for ~90 models; a 2 MB JSON is easily read even on Solo SE. Update
# 7 of 0.8.0 (09.12.2026, UNI0912B, after FDC0912A): the complete feed of published images reaches ~1.9 MB, so the read
# limit increases to 8 MB (feed tool keeps stare.json under 2 MB as long as there are receivers with the old limit).
MARIME_STARE_MAX = 8 * 1024 * 1024
TIMP_STARE = 20
# pazeste_listele requests stare.json on the interface thread, immediately after opkg update: short time
TIMP_STARE_PAZA = 6
PRIMA_VERIFICARE = 300
ZI = 24 * 3600
REINCERCARE = 3 * 3600
# 0.8.0 (AUT1, Eduard 27.11.2026 22:03): verification only with active internet. Without default route (fara_retea, a read
# from /proc) nothing is requested or announced, and verification resumes at FARA_RETEA_S; with route, but no response
# from server (router without internet, DNS down), at PAUZA_SERVER_S, doubled at each failure, at most REINCERCARE.
FARA_RETEA_S = 60
PAUZA_SERVER_S = 300
# Automatic updates (config.hds_actualizari.automat, Yes from factory): a new version from the feed (not a new image) installs
# itself via the quick update path (actualizeazaRapid: signature, verdict, startup and kernel packages refused, interface
# restart with motiv_asteptare), when the receiver is in standby or at night (ORE_NOAPTE, local time, clock set) awake,
# but without any key press for FARA_TASTE_S. Conditions are checked at AUTO_CEAS_S while there is something to
# install. One attempt per version per startup: after a failed one, the usual announcement remains.
AUTO_CEAS_S = 180
# after a failed attempt (network, plan verdict, location), another only at the check after REINCERCARE_AUTO_S; until then, the
# HdsImagineOnline window (and announcement) returns for that version. A receiver that does not stay in standby and is turned
# off at night never gets the chance: after ASTEPTARE_MAX_S from the first sight of the version (config.hds_actualizari.asteptare,
# remains across restarts) today's window also returns, and the automatic installation remains prepared.
REINCERCARE_AUTO_S = 20 * 3600
ASTEPTARE_MAX_S = 2 * ZI
ORE_NOAPTE = (3, 5)
FARA_TASTE_S = 10 * 60
AN_MINIM = 2024
# after a successful automatic installation (or one done in standby): version and a few lines of news; at the first key press after
# startup, with the receiver awake, a short message (NOTA_S seconds, does not block anything), then the sign is deleted
FISIER_NOTA_AUTOMATA = '/etc/enigma2/hds-actualizare-automata.json'
MAX_RANDURI_NOTA = 5
NOTA_S = 30
NOTA_DUPA_TASTA_MS = 3000
TEXT_AUTOMAT_NOTA = N_('Receptorul instalează singur actualizările în standby sau noaptea, apoi arată ce s-a schimbat.')
UA = 'hdsatelit-receptor/1'
FORMAT = 1
RANDURI_JURNAL = 200
# "versiuni" field in stare.json: same margins as in oe-build/feed_actualizare.py (verifica_stare)
MAX_VERSIUNI = 30
MAX_RANDURI_VERSIUNE = 60
MAX_SEMNE_NOUTATE = 400
MAX_DATA = 20
LIMBI_NOUTATI = ('ro', 'en')
# stare.json signature (next to it), packages verified before opkg, and indexes from
# the last signed stare.json (for Extensions, pazeste_listele)
NUME_SEMNATURA = 'stare.json.sig'
MARIME_SEMNATURA_MAX = 8 * 1024
SCOP_STARE = 'stare.json'
DOSAR_PACHETE = '/tmp/hds-actualizare'
LOC_IN_PLUS = 16 * 1024 * 1024
TIMP_PACHET = 60
INDEXURI_SEMNATE = '/etc/enigma2/hds-indexuri-semnate.json'
_LACAT_INDEXURI_SEMNATE = threading.Lock()
# 0.7.5 (FED, TODO 14.11 02:12): copy of HD Satelit lists made just before opkg update (pastreaza_listele). When
# the feed is republished during download (architecture lists come one after another, stare.json separately), a new
# mismatched list is replaced with its old copy, only if the copy is also from a signed stare.json; then a
# single retry, after REINCERCARE_LISTE_MS (Extensions: opkg update; Software update: full search). In RAM, small.
DOSAR_LISTE_VECHI = '/tmp/hds-liste-semnate'
REINCERCARE_LISTE_MS = 45000
# result of the last pazeste_listele (source names): HdsExtensiiLucru reads it for log and retry
ULTIMA_PAZA = {'sterse': [], 'puse_la_loc': []}
# fast update: reboot starts at this many ms after installation (web page manages to see the step before the interface
# crashes); as it would prompt on the TV, it is retried at this many ms.
REPORNIRE_RAPIDA_MS = 3000
REINCERCARE_RAPIDA_MS = 30000
# 0.7.8 (HB7, Catalin Oancea 18.11.2026, Octagon SF8008 Supreme, after 0.7.6 -> 0.7.7 from menu: HbbTV doesn't work,
# satellite cannot be changed during blind scan): update installed with interface not restarted (Not on TV, restart
# from web page not pressed, a recording or background job delaying it while the user uses the receiver) leaves the old
# process with old modules in memory, and what loads only now comes new from disk: the navigator (so HbbTV) does not
# start (new launcher requires HdsDecodorWeb.mediu_fara_placa), blind scan does not open or remains the old one, without
# the Satelit row, although About already shows the new version (reproduced on a Octagon; after restart everything works).
# Therefore: (1) while restart is requested, upon entering standby the interface restarts itself after STANDBY_REPORNIRE_MS
# and returns to standby (HdsImagineOnline.STANDBY_DUPA_REPORNIRE), on the same path as quick restart (no recording
# now or soon, no background job, no other question; otherwise back to STANDBY_REINCERCARE_MS while in standby); (2) a
# screen crashed in this state (mytest.py, handleScreenCrash) restarts the interface on the same path
# (reporneste_dupa_ecran_cazut). The user does nothing and confirms nothing; a recording is not broken.
STANDBY_REPORNIRE_MS = 60000
STANDBY_REINCERCARE_MS = 300000
# update interrupted (0.7.4, LinuxSat 164125 #969426): opkg is a child of enigma2 (Components/Ipkg.py,
# eConsoleAppContainer), and upon any enigma2 exit, the destructor sends it SIGKILL (lib/base/console.cpp). Therefore:
# SEMN_IN_CURS (on internal memory, persists after hard reboot) is written before opkg, with the plan's version and packages,
# and is removed when opkg exits cleanly; tools/hds-actualizare-intrerupta.py (started by enigma2.sh before enigma2)
# finishes what remained at boot and writes REZULTAT_PORNIRE, shown here (starts) on the TV and in the web interface.
# 0.7.8 (STK, forum 1104 and 1258): opkg stopped by an external signal while enigma2 is running (a `killall opkg` from another
# program, out of memory, an opkg crash; oprit_de_semnal) did NOT exit cleanly: its status is not written, and files
# may be inconsistent. Then the flag remains and the interface requests a reboot, so the aforementioned program can
# finish the update before enigma2. On a slow USB stick, decompression takes minutes, so the window is longest there. While
# opkg runs, the watchdog's "busy" flag (CHEIE_PAZNIC, extended by every heartbeat) keeps the watchdog away from enigma2,
# and Screens/Standby.py TryQuitMainloop waits for the installation to end (instalare_in_curs).
SEMN_IN_CURS = '/etc/enigma2/hds-actualizare.in-curs'
REZULTAT_PORNIRE = '/tmp/hds-actualizare-intrerupta.rezultat'
CHEIE_PAZNIC = 'actualizare'
DURATA_PAZNIC_S = 15 * 60
# while installing: the message below the list (screen and web page). On a slow USB stick, decompression takes whole minutes
# without any new line from opkg; the user who thinks it froze and turns off the receiver leaves the files mixed.
TEXT_INSTALARE = N_('Nu opri receptorul până se termină instalarea. Pe un stick USB poate dura câteva minute.')
TEXTE_PORNIRE = {
	'terminata': N_('Actualizarea %s fusese oprită la jumătate; s-a terminat la pornirea receptorului.'),
	'esuata': N_('Actualizarea %s fusese oprită la jumătate și nu s-a putut termina la pornire. Caută din nou în '
		'Actualizare software; detaliile sunt în jurnalul actualizărilor.'),
	# 0.7.5 (CTU, TODO 15.11 07:08): image Python packages replaced by a foreign package (startup-packages module); %s
	# = foreign packages (foreign= from result).
	'pornire-reparata': N_('Interfața nu mai pornea: pachetele Python ale imaginii fuseseră înlocuite de un pachet străin '
		'(%s). Le-am pus la loc din actualizările HD Satelit. Pachetul străin a rămas instalat; dacă îl folosești, cere '
		'autorului varianta pentru imaginea aceasta.'),
	'pornire-nereparata': N_('Interfața nu pornea: pachetele Python ale imaginii fuseseră înlocuite de un pachet străin '
		'(%s), iar punerea lor la loc nu a reușit. Detaliile sunt în jurnalul actualizărilor.'),
}
# Keep the reason for waiting when a full reboot is pending.
TEXTE_ASTEPTARE_RECEPTOR = {
	'flux': N_('Receptorul repornește după ce oprești fluxul de internet.'),
	'inregistrare': N_('Receptorul repornește după înregistrare.'),
	'lucrare': N_('Receptorul repornește după ce se termină lucrarea din fundal.'),
	'timeshift': N_('Receptorul repornește după ce ieși din timeshift.'),
}
TEXTE_ASTEPTARE = {
	'instalari': N_('Actualizarea s-a instalat. Aștept un minut fără alte instalări înainte de repornire.'),
	'flux': N_('Actualizarea s-a instalat. Interfața se repornește singură după ce oprești fluxul de internet.'),
	'inregistrare': N_('Actualizarea s-a instalat. Interfața se repornește singură după înregistrare.'),
	'lucrare': N_('Actualizarea s-a instalat. Interfața se repornește singură după ce se termină lucrarea din fundal.'),
	'intrebare': N_('Actualizarea s-a instalat. Pe televizor se așteaptă un răspuns la întrebarea de repornire.'),
	# 0.7.8 (RIA): the user looks back in timeshift (not just the started buffer).
	'timeshift': N_('Actualizarea s-a instalat. Interfața se repornește singură după ce ieși din timeshift.'),
}
# 0.7.8 (RIA, after HB7: with the interface not restarted after an update some screens crash, and the user doesn't know
# it needs a restart): after ANY installed update (GREEN from menu, web page, quick or Install, feed itself, Extensions
# when the image program changed) the interface restarts itself via the quick mode path (porneste_repornirea), not
# just after a quick update. Alert, before restarting, the window with the already translated text ("Update installed.
# Interface is restarting now.", or the receiver's from HdsMemorieDriver.textRepornire) and the NUMARATOARE_S
# countdown: OK speeds it up, EXIT postpones until the next standby entry (HB7 net below; EXIT is not
# acceptance). When not possible now (motiv_asteptare: recording now or soon, timeshift in use, background task, another
# opkg, an open question) a single short window with the reason (TEXTE_ASTEPTARE, ANUNT_S), then, when freed,
# the same countdown. In standby without any window: the standby return flag
# (HdsImagineOnline.STANDBY_DUPA_REPORNIRE), the restart, the receiver remains in standby. Setting
# config.hds_actualizari.repornire_singura (Yes by default; previous behavior remains on No): on No, instead of
# the countdown, the previous question ("Update installed." / "Restart interface now?"), and on the web page the Restart
# interface button. The code that restarts is the one in memory: the new behavior starts with the update after
# 0.7.8.
NUMARATOARE_S = 10
ANUNT_S = 8
# 0.7.7 (DRV, Eduard 15.11 22:29, TODO 15.11 12:36): board driver also brought via menu update. Driver packages (TIPARE_IMAGINE_NOUA,
# "drivers") remain rejected, except those in the signed key "drivere_placii" of stare.json: there the feed (oe-build/feed_actualizare.py,
# driver_placii) puts only the board driver package that differs from the one in the image only by the patched hi_fb.ko
# for 2K (same modules, same vermagic, same load), and only for the old version given in "de_la" and the kernel given in
# "kernel". The package is NOT in Packages: the code before 0.7.7 does not see it (otherwise it would reject the whole
# update with "Update changes receiver drivers"), so it receives it during the search after installing 0.7.7. Here it is
# added to the plan only when the installed version is in de_la, the running kernel (uname -r) is the required one, and
# hi_fb.ko on disk is the old one (hifb_vechi). The file stays in the architecture folder, like the other packages.
CHEIE_DRIVERE = 'drivere_placii'
# the new driver loads only at receiver startup (/etc/init.d/loadmodules, S05), not at interface reboot: after installation
# the sign holds the boot_id of the current startup; while it is the same, the receiver must be rebooted (even after an
# interface reboot, a No on TV or a recording); at another startup the sign deletes itself.
SEMN_DRIVER_NOU = '/etc/enigma2/hds-driver-nou.json'
BOOT_ID = '/proc/sys/kernel/random/boot_id'
# driver title in the package list (screen and web page), instead of the package name.
TITLU_DRIVER = N_('Driverul plăcii (interfața 2K)')
TEXT_DRIVER_NOU = N_('Actualizarea a schimbat driverul plăcii. Receptorul trebuie repornit ca să-l încarce.')
TEXT_DOLBY_REPORNIRE = N_('Pentru sunetul Dolby, receptorul trebuie repornit complet.')
TEXT_DOLBY_ACUM = N_('Pentru sunetul Dolby, receptorul se repornește complet acum.')
TEXT_DOLBY_ACTUALIZARE = N_('Este disponibilă o actualizare pentru sunetul Dolby. O instalezi din Actualizare software, apoi repornești complet receptorul.')
# 0.7.8 (CM3): same text as in Components/HdsExtensiiLucru.TEXT_IMAGINE_SCHIMBATA (translated from 0.7.7), for the
# restart requested when the image program has changed on disk on a different path than the update (cere_repornirea_imaginii)
TEXT_IMAGINE_SCHIMBATA = N_('Programul imaginii s-a schimbat. Interfața trebuie repornită ca să-l folosească.')
TEXT_DRIVER_DISPONIBIL = N_('Actualizare software: driverul plăcii pentru interfața 2K e gata de instalat. Îl instalezi din '
	'Actualizare software; la sfârșit receptorul se repornește.')
# 0.7.9 (UNF9): unique feed (see file header) and anonymous count.
CHEIE_FEED_UNIC = 'feed_unic'
CHEIE_UNIC = 'unic'
CHEIE_INTOARCE = 'intoarce_baze'
FISIER_INSTALARE = '/etc/hds-instalare.id'
ANTET_NUMARARE = 'X-Hds-Numarare'
_NUMARARE = {}
# daily check and the one from HdsImagineOnline start at the same time: the installation number is handled by a single thread
_LACAT_NUMARARE = threading.Lock()
_LUCRARI_NUMARARE = []

_BAZA = re.compile(r'^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z')
# version seen by the user (and the old x.y.z.N names from before simple versions).
_VERSIUNE = re.compile(r'^[0-9]{1,3}(?:\.[0-9]{1,3}){2,3}\Z')
_ADRESA_FEED = re.compile(r'^https://stb\.hdsatelit\.com/feed/(proba|public)/([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})/'
	r'([a-z0-9][a-z0-9_\-]{0,63})/?\Z')
_SHA256 = re.compile(r'^[0-9a-f]{64}\Z')
_FISIER_IPK = re.compile(r'^[A-Za-z0-9][A-Za-z0-9+._~\-]{0,200}\.ipk\Z')
_ARH = re.compile(r'^[a-z0-9][a-z0-9_\-]{0,63}\Z')

# packages that do not change via update (kernel, drivers, base libraries); the script that makes the
# feed has the same list, so they never reach the feed.
TIPARE_IMAGINE_NOUA = (
	# drivers before kernel: kernel-module-* also starts with kernel-.
	('drivere', re.compile(r'^(kernel-module-|dinobot-|.*-dvb-modules|firmware-|v4l-dvb-)')),
	('nucleu', re.compile(r'^(kernel$|kernel-|linux-|uimage)')),
	('biblioteci', re.compile(r'^(libc6|libc-|glibc|ld-linux|libgcc|libstdc\+\+|busybox|opkg|update-alternatives|'
		r'python3-core|python3$|libpython3|openssl|libssl|libcrypto|base-files|base-passwd|sysvinit|initscripts|'
		r'eudev|udev|netbase|libz1|zlib)')),
)

# reasons for "new image", in the order they are shown.
MOTIVE = (
	('baza', N_('Actualizările de pe server sunt pentru altă imagine decât cea de pe receptor.')),
	('imagine-minima', N_('Actualizarea cere o imagine mai nouă decât cea de pe receptor.')),
	('nucleu', N_('Actualizarea schimbă nucleul Linux.')),
	('drivere', N_('Actualizarea schimbă driverele receptorului.')),
	('biblioteci', N_('Actualizarea cere biblioteci de bază pe care imaginea de acum nu le are.')),
	('prea-multe', N_('Actualizarea are prea multe pachete pentru o instalare din meniu.')),
	# DHB0412A: DM500HD with the entire system in internal memory (FISIER_PACHETE_NAND)
	('nfi', N_('Pe acest receptor sistemul stă întreg în memoria internă, deci versiunea nouă vine ca imagine nouă (.nfi). '
		'O scrii din modul de salvare: pagina web a receptorului, din browser.')),
	# VSO0512A (05.12.2026): Vu+ Solo variant B (same marking variant=small-nand): new image is written from stick (CFE).
	('nand-vuplus', N_('Pe acest receptor sistemul stă întreg în memoria internă, deci versiunea nouă vine ca imagine nouă. '
		'O scrii de pe stick: dosarul vuplus/solo din arhiva HD Satelit pentru Vu+ Solo (varianta pentru memoria internă).')),
	('alt-motiv', N_('Pentru această actualizare trebuie pusă imaginea nouă.')),
)
TEXT_MOTIV = dict(MOTIVE)
TEXT_STATUS_STRICAT = N_('Nu pot verifica versiunea instalată. Nu s-a instalat nimic. Detaliile sunt în jurnalul '
	'actualizărilor.')
# 0.7.5 (JAK, TODO 13.11 11:20): the previous update left image packages half-configured in status (a file collision with
# a foreign package, a stopped opkg): the search adds them to the plan as a reinstall (planul_reinstalarii)
TEXT_REINSTALARE = N_('Actualizarea de dinainte a rămas neterminată. La instalare pachetele ei se pun din nou, din feedul '
	'HD Satelit.')
PREFIX_IMAGINE = 'hdsatelit-'
# 0.7.7 (UPD, TODO 15.11 18:48 FR11): also half-configured (failed postinst), like the boot program
# (tools/hds-actualizare-intrerupta.py). Without it, a half-configured enigma2-hdsatelit (and the boot that gave up after
# 3 attempts) gave "Cannot verify installed version. Nothing installed." at EVERY search, so the receiver never reached
# any update; now the search offers a reinstall from the signed feed (--force-reinstall), and if the postinst fails
# again, its reason is visible during installation and in the log.
STARI_NETERMINATE = ('half-installed', 'unpacked', 'half-configured')
TEXT_IMAGINE_NOUA = N_('Trebuie pusă imaginea nouă de la zero, din „Instalează o imagine de pe USB”. Instalată din meniu peste '
	'imaginea de acum, actualizarea poate face receptorul instabil, de aceea aici nu se instalează.')
# COR2412A: after it, when the list of opkg lost the package of the image (the text of the same installation from a stick)
TEXT_SETARI_PASTRATE = N_('Înainte de instalare, setările și lista de canale se copiază pe stick.')

# search state (result['state']) and its text.
NECAUTAT, LA_ZI, DISPONIBILA, IMAGINE_NOUA, FARA_RETEA, FARA_RASPUNS, FARA_SURSA, FARA_CHEIE, EROARE = (
	'necautat', 'la-zi', 'disponibila', 'imagine-noua', 'fara-retea', 'fara-raspuns', 'fara-sursa', 'fara-cheie',
	'eroare')
# stare.json, the lists or a package are not those signed by HD Satelit
NESEMNATA = 'nesemnata'
TEXTE_STARE = {
	NECAUTAT: N_('Actualizările nu au fost căutate încă.'),
	LA_ZI: N_('Software-ul este la zi.'),
	DISPONIBILA: N_('Este disponibilă o actualizare.'),
	IMAGINE_NOUA: N_('Actualizarea nu se poate instala din meniu.'),
	FARA_RETEA: N_('Receptorul nu este conectat la internet acum, deci actualizările nu se pot căuta.'),
	FARA_RASPUNS: N_('Serverul de actualizări (stb.hdsatelit.com) nu a răspuns.'),
	FARA_SURSA: N_('Imaginea de pe receptor nu are sursa actualizărilor.'),
	FARA_CHEIE: N_('Canalul de probă cere parola receptorului, care lipsește sau nu mai este bună.'),
	NESEMNATA: N_('Actualizarea nu e semnată de HD Satelit; nu se instalează.'),
	EROARE: N_('Căutarea actualizărilor nu a reușit.'),
}
# IMN0512A (06.12.2026, de0095): on a bridge (packages on an x.y line newer than the written base image) "up to date" says
# only that packages are up to date; this row says that the base image has fallen behind and where to put the new one.
TEXT_LA_ZI_PUNTE = N_('Meniurile sunt la zi (%(meniu)s), dar imaginea de bază a receptorului e încă %(baza)s. Pe cea nouă '
	'o pui din „Imagine nouă de pe internet”.')


def _linie_versiunii(versiune):
	"""(x, y) of an x.y.z version, as numbers; None when it does not have the form."""
	m = re.match(r'^([0-9]{1,3})\.([0-9]{1,3})\.[0-9]{1,3}', u'%s' % (versiune or ''))
	return (int(m.group(1)), int(m.group(2))) if m else None


def _pe_punte(img):
	"""The installed menus have crossed a release line but the written base has not."""
	lb = _linie_versiunii(img.get('baza'))
	lv = _linie_versiunii(img.get('versiune'))
	return lb is not None and lv is not None and lv > lb


def text_la_zi_punte(img):
	"""Explain which version is current and how to update the written base."""
	if not img or not _pe_punte(img):
		return ''
	return _t(TEXT_LA_ZI_PUNTE) % {'meniu': img['versiune'], 'baza': img['baza']}


# ---------------------------------------------------------------- texts and cleanup

def curata(text):
	"""An opkg row or an error, whole (including name and password in addresses: RULE 0, ASI7, in the image nothing is masked
	until after 1.0), without control characters."""
	text = u'%s' % (text or '')
	return ''.join(c for c in text if c >= ' ' or c == '\t')[:400]


def motiv_eroare(linii, implicit):
	"""Reason for an opkg error, only from what opkg writes (no assumptions, no references to keys of other screens)."""
	t = '\n'.join(linii).lower()
	if 'no space left' in t or ('only have' in t and 'available' in t):
		return _t('Nu mai este loc în memoria receptorului.')
	if 'could not obtain administrative lock' in t or 'could not lock' in t:
		return _t('Alt program instalează pachete acum.')
	try:
		ceas = P._ceas_scurt(linii)
	except Exception:
		ceas = None
	if ceas:
		return ceas
	# opkg solver: a package added from another feed, with the name of an image package and a higher version (downgrade_straine)
	if 'allow downgrade of' in t:
		return _t('Un pachet pus din alt feed are numele unui pachet al imaginii și o versiune mai mare.')
	if 'unknown package' in t or 'cannot find package' in t or 'no candidates to install' in t:
		return _t('Un pachet nu se mai află pe server.')
	if 'incompatible with the architectures' in t or 'not compatible with' in t:
		return _t('Un pachet nu este făcut pentru acest receptor.')
	if 'mismatch' in t:
		return _t('Un fișier descărcat nu se potrivește cu suma din lista serverului.')
	if 'failed to download' in t or 'wget returned' in t:
		return _t('Un fișier nu s-a putut descărca de pe server.')
	# opkg 0.8.0 (check_data_file_clashes): "But that file is already provided by package Y", "But that path is a
	# symlink", "But that path is currently a directory"
	if 'clash' in t or 'file conflicts' in t or 'already provided by package' in t or 'but that path is' in t:
		return _t('Un pachet ar scrie peste fișierele altui pachet.')
	if 'malformed' in t or 'error unpacking' in t or 'not a valid' in t or 'failed to extract' in t:
		return _t('Un fișier descărcat nu se poate citi.')
	return implicit


def text_eroare_instalare(motiv):
	"""Message of a failed installation, with reason and log. The reason ends with a period, and the text puts one after it:
	the reason's is removed (previously it came out "...failed.. The log")."""
	return _t('Instalarea s-a oprit cu eroare: %s. Jurnalul: %s') % (curata(motiv).rstrip(' .'), JURNAL)


def motiv_imagine_noua(nume):
	for motiv, tipar in TIPARE_IMAGINE_NOUA:
		if tipar.match(nume or ''):
			return motiv
	return None


def versiune_scurta(versiune):
	"""Version and short hash, including +hot1+ats1 tags; without hash, the received form remains."""
	v = (versiune or '').split(':', 1)[-1]
	m = re.match(r'^([0-9.]+)\+git[0-9]*\+([0-9a-f]{7,40})(?:\+[0-9A-Za-z][0-9A-Za-z.~]*)*(?:-.*)?\Z', v)
	if m:
		return '%s (%s)' % (m.group(1), m.group(2)[:10])
	return v


def versiunea_starii(stare):
	"""Version seen by the user from a stare.json: "version" field (0.3.2); for a stare.json without it, base (without
	updates) or base.N, as they were called before simple versions."""
	v = stare.get('versiune')
	if isinstance(v, str) and _VERSIUNE.match(v):
		return v
	n = stare.get('actualizare') or 0
	baza = u'%s' % (stare.get('baza') or '')
	return baza if not n else '%s.%d' % (baza, n)


def versiunea_receptorului(stare, arhitecturi):
	"""Version in stare.json for the receiver with `arhitecturi` (arch.conf): of the image package (enigma2-hdsatelit)
	made for its architecture, when it is older than the feed version. The feed is common to several models, and a model
	left out of a version (24.11.2026: ZGEMMA H8.2H Plus and SE remain on 0.7.8 until 0.8.0, others have 0.7.9) has the whole
	old package there. Without architectures or without their package: versiunea_starii, as before."""
	v = versiunea_starii(stare)
	arh = set(arhitecturi or ())
	if not arh or not isinstance(stare, dict):
		return v
	ale_lui = [versiune_din_pachet(p.get('versiune')) for p in stare.get('pachete') or []
		if isinstance(p, dict) and p.get('nume') == PACHET_PRINCIPAL and p.get('arhitectura') in arh]
	ale_lui = [x for x in ale_lui if x and _VERSIUNE.match(x)]
	if not ale_lui:
		return v
	cea_veche = sorted(ale_lui, key=cmp_to_key(P.compara_versiuni))[0]
	return cea_veche if P.compara_versiuni(cea_veche, v) < 0 else v


def imagine_noua_pentru(stare, arhitecturi):
	"""VAN0 (0.8.0): stare.json requests the new image (imagine_noua) for this receiver too. A model left out of a version
	(versiunea_receptorului older than the feed's: the image package for its architecture remained the old one) has no
	new image to install: neither the daily announcement, nor the IMAGINE_NOUA verdict. Without architectures or without
	their package in stare.json: as before (imagine_noua as is)."""
	if not isinstance(stare, dict) or not stare.get('imagine_noua'):
		return False
	return P.compara_versiuni(versiunea_receptorului(stare, arhitecturi), versiunea_starii(stare)) >= 0


# ---------------------------------------------------------------- receiver

def _cale(radacina, cale):
	return P._cale(radacina, cale)


def baza_receptorului(radacina='/'):
	"""Image written on the receiver (version= from /etc/hdsatelit-model), '' if unknown"""
	try:
		with open(_cale(radacina, FISIER_MODEL), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f:
				if rand.startswith('version='):
					v = rand.split('=', 1)[1].strip()
					return v if _BAZA.match(v) else ''
	except (IOError, OSError):
		pass
	return ''


def instalate(radacina='/', conf=None, tinute=None):
	"""Read installed versions and optionally collect held names in the same pass."""
	conf = conf or P.citeste_configurarea(radacina)
	rez = {}
	for s in P.citeste_strofe(_cale(radacina, conf.status_file)):
		n = s.get('package', '')
		st = s.get('status', '').split()
		if n and 'installed' in st and 'not-installed' not in st:
			rez[n] = s.get('version', '')
			if tinute is not None and 'hold' in st:
				tinute.add(n)
	return rez


def de_configurat_dupa_255(planificate, radacina='/', conf=None):
	"""Packages of this update unpacked at the requested version, not yet configured."""
	conf = conf or P.citeste_configurarea(radacina)
	tinte = {p['nume']: p['la'] for p in planificate}
	return sorted({s['package'] for s in P.citeste_strofe(_cale(radacina, conf.status_file))
		if s.get('package') in tinte and s.get('version') == tinte[s['package']]
		and s.get('status', '').split() == ['install', 'ok', 'unpacked']})


def pachete_tinute(radacina='/', conf=None):
	"""RPA0612A (AS572, Lanus, SF8008 f0469813, 06.12.2026): names of installed packages kept with `opkg flag hold` (Status
	field of the stanza in opkg status has "hold"). opkg does not change them ("do not ask to lock"), and the search still
	added them to the plan when the feed had a different version (for him NCam r1 kept, feed with r7): the quick update stopped
	every time with an install-error. Now they do not enter the plan (rezultat_din_liste)."""
	conf = conf or P.citeste_configurarea(radacina)
	rez = set()
	for s in P.citeste_strofe(_cale(radacina, conf.status_file)):
		st = s.get('status', '').split()
		if 'hold' in st and 'installed' in st and 'not-installed' not in st and s.get('package'):
			rez.add(s.get('package'))
	return rez


def _furnizari(text):
	"""Provides field of a stanza: [(name, version)], version '' when not given ("Provides: libdvdread" vs
	"Provides: foo (= 1.2)")."""
	rez = []
	for parte in (text or '').split(','):
		m = re.match(r'^\s*([A-Za-z0-9+.\-]+)\s*(?:\(\s*=\s*([^)\s]+)\s*\))?\s*$', parte)
		if m:
			rez.append((m.group(1), m.group(2) or ''))
	return rez


def furnizate(radacina='/', conf=None):
	"""{name: [(version, package)]}: names given through Provides by installed packages (opkg status), for example libdvdread
	(given by libdvdread8) or showiframe (given by the board manufacturer's program); version '' when Provides does not state
	it. opkg counts them as installed for dependencies, so the search does too."""
	conf = conf or P.citeste_configurarea(radacina)
	rez = {}
	for s in P.citeste_strofe(_cale(radacina, conf.status_file)):
		n = s.get('package', '')
		st = s.get('status', '').split()
		if n and 'installed' in st and 'not-installed' not in st:
			for virtual, v in _furnizari(s.get('provides')):
				rez.setdefault(virtual, []).append((v, n))
	return rez


def versiune_din_pachet(versiune):
	"""Version seen by the user from the package version: 0.3.2+git0+ab-r0 -> 0.3.2 (0.3.0+git0+.. -> 0.3.0, image
	without updates); None when the package is not made from git (unknown)."""
	v = (versiune or '').split(':', 1)[-1]
	m = re.match(r'^([0-9]{1,3}(?:\.[0-9]{1,3}){2,3})\+git', v)
	return m.group(1) if m else None


def imaginea(radacina='/', conf=None, inst=None):
	"""Report base, display version, package version and architectures from the same installed snapshot."""
	conf = conf or P.citeste_configurarea(radacina)
	baza = baza_receptorului(radacina)
	v = (inst if inst is not None else instalate(radacina, conf)).get(PACHET_PRINCIPAL, '')
	rez = {'baza': baza, 'versiune': versiune_din_pachet(v), 'pachet': v,
		'arhitecturi': list(getattr(conf, 'arhitecturi', None) or [])}
	# DHB0412A: only on DM500HD variant B (on other receivers the dictionary remains the one until now).
	nfi = pachete_nfi(radacina)
	if nfi:
		rez['pachete_nfi'] = nfi
		# VSO0512A: the reason tells the user how the new image is written on their board (Dreambox .nfi or Vu+ Solo from stick).
		rez['motiv_nfi'] = motiv_imagine_nand(radacina)
	return rez


# VSO0512A (05.12.2026): receivers with the whole system in internal memory that write the new image from stick (CFE Vu+).
MODELE_NAND_VUPLUS = ('vusolo',)


def motiv_imagine_nand(radacina='/'):
	"""VSO0512A: reason for new image on a small-nand receiver: 'nand-vuplus' on Vu+ Solo (from stick), otherwise
	'nfi' (Dreambox DM500HD/DM800SE, from save mode)."""
	return 'nand-vuplus' if _model_scris(radacina) in MODELE_NAND_VUPLUS else 'nfi'


def este_nand_mica(radacina='/'):
	"""DHB0412A: receiver has variant=nand-small in FISIER_MODEL (Dreambox DM500HD, entire system in internal memory)"""
	try:
		with open(_cale(radacina, FISIER_MODEL), 'r', encoding='utf-8', errors='replace') as f:
			return any(r.strip() == 'varianta=nand-mica' for r in f)
	except (IOError, OSError):
		return False


def pachete_nfi(radacina='/'):
	"""DHB0412A: packages that change only with the new image (.nfi), on a nand-small receiver (este_nand_mica); []
	on any other receiver or without list"""
	if not este_nand_mica(radacina):
		return []
	try:
		with open(_cale(radacina, FISIER_PACHETE_NAND), 'r', encoding='utf-8', errors='replace') as f:
			return sorted({r.strip() for r in f if r.strip()})
	except (IOError, OSError):
		return []


def baza_pentru_despre(radacina='/'):
	"""Base image, for the "Base image" row in "About": only when it differs from the running version
	(updates installed via packages; version is shown by the "HD Satelit Version" row); '' otherwise"""
	i = imaginea(radacina)
	if not i['baza'] or not i['versiune'] or i['versiune'] == i['baza']:
		return ''
	return i['baza']


def fara_retea(radacina='/'):
	"""True when the receiver has no default route (IPv4 or IPv6): no network or no router."""
	try:
		with open(_cale(radacina, '/proc/net/route'), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f.readlines()[1:]:
				c = rand.split()
				if len(c) > 3 and c[1] == '00000000' and int(c[3], 16) & 2:
					return False
	except (IOError, OSError, ValueError):
		pass
	try:
		with open(_cale(radacina, '/proc/net/ipv6_route'), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f:
				c = rand.split()
				if len(c) > 9 and c[0] == '0' * 32 and c[1] == '00' and c[9] != 'lo' and int(c[8], 16) & 2:
					return False
	except (IOError, OSError, ValueError):
		pass
	return True


def opkg_ocupat(radacina='/'):
	"""True when another opkg is running (has its lock, lockf on one of LACATE_OPKG); without file, nothing is running"""
	tinute = lacate_tinute(_cale(radacina, '/proc/locks'))
	return any(_lacat_tinut(_cale(radacina, cale), tinute) for cale in LACATE_OPKG)


def lacate_tinute(cale='/proc/locks'):
	"""(major, minor, inode) of files with a POSIX/OFD/flock lock currently held (/proc/locks), or None when
	unreadable"""
	try:
		with open(cale, 'r', encoding='ascii', errors='replace') as f:
			text = f.read(1 << 16)
	except (IOError, OSError):
		return None
	rez = set()
	for rand in text.splitlines():
		p = rand.replace('->', ' ').split()
		if len(p) >= 6 and p[1] in ('POSIX', 'OFDLCK', 'FLOCK'):
			d = p[5].split(':')
			try:
				rez.add((int(d[0], 16), int(d[1], 16), int(d[2])))
			except (ValueError, IndexError):
				pass
	return rez


def _lacat_tinut(cale, tinute=None):
	"""With /proc/locks read (held), without taking the lock: a lockf test takes it for a moment, and an opkg started
	right then would fail with "Could not lock" (and the file left after an opkg stopped with SIGKILL would be held
	at every query). Only without /proc/locks (PC tests), with lockf."""
	if not os.path.exists(cale):
		return False
	if tinute is not None and hasattr(os, 'major'):
		try:
			st = os.stat(cale)
		except OSError:
			return False
		return (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino) in tinute
	try:
		import fcntl
		fd = os.open(cale, os.O_RDWR)
	except (ImportError, OSError):
		return False
	try:
		try:
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			return True
		fcntl.lockf(fd, fcntl.LOCK_UN)
		return False
	finally:
		os.close(fd)


def instalare_in_curs(radacina='/'):
	"""True while an update is being installed from here or while an opkg is running (any installation, including Extensions):
	then enigma2 output would stop opkg halfway (Screens/Standby.py TryQuitMainloop, mytest.py at protected screens)"""
	try:
		if actualizari.faza == 'instalez':
			return True
	except NameError:
		pass
	return opkg_ocupat(radacina)


def mesaj_ecran_actualizat(ecran=None):
	"""Loaded modules remain in the current process until reboot. We do not
	build new HDS screens over them while files are being replaced. The
	update itself remains accessible, including its reboot. Without
	screen: same announcement for the web page.
	"""
	if ecran is not None:
		modul = getattr(ecran, '__module__', '')
		if not modul.startswith('Screens.Hds') or modul in ('Screens.HdsActualizari', 'Screens.HdsSoftwareUpdate'):
			return ''
	if actualizari.faza != 'instalez':
		# installed, only the restart is missing (the user stopped its countdown with EXIT, for example): nothing is in progress any more
		return _t(TEXT_IMAGINE_SCHIMBATA) if actualizari.repornire else ''
	return _t(N_('Actualizarea este în curs. Ecranul se poate deschide după repornirea interfeței.'))


def scrie_semnul_in_curs(versiune, planificate, radacina='/'):
	"""SEMN_IN_CURS before opkg: version and {package: new version} of the plan, atomic and with fsync (must remain
	after a hard reboot). False when it cannot be written (installation proceeds anyway, as before)."""
	cale = _cale(radacina, SEMN_IN_CURS)
	d = {'versiune': u'%s' % (versiune or ''), 'ora': int(time.time()),
		'pachete': dict((p['nume'], p['la']) for p in planificate if P.nume_valid(p.get('nume', '')) and p.get('la'))}
	try:
		with open(cale + '.nou', 'w', encoding='utf-8') as f:
			json.dump(d, f, sort_keys=True)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + '.nou', cale)
		return True
	except (IOError, OSError, TypeError, ValueError) as e:
		print('[HdsActualizari] semnul instalarii: %s' % e)
		return False


def sterge_semnul_in_curs(radacina='/'):
	try:
		os.remove(_cale(radacina, SEMN_IN_CURS))
	except OSError:
		pass


def oprit_de_semnal(cod):
	"""opkg did not exit on its own: it was stopped by an external signal. lib/base/console.cpp then gives 128 +
	signal (137 for SIGKILL, 143 for SIGTERM, 139 for a crash); 255 is the usual opkg exit with error, and -1 means opkg
	did not start or enigma2 itself stopped it (Ipkg.stop, unused here), so no signals."""
	return isinstance(cod, int) and not isinstance(cod, bool) and 128 < cod <= 128 + 64


def rezultat_pornire(radacina='/'):
	"""Result of tools/hds-actualizare-intrerupta.py from this boot ({status, version, remaining, detail}),
	read only once (file is deleted), or None"""
	cale = _cale(radacina, REZULTAT_PORNIRE)
	try:
		with open(cale, 'r', encoding='utf-8', errors='replace') as f:
			text = f.read(4096)
	except (IOError, OSError):
		return None
	try:
		os.remove(cale)
	except OSError:
		pass
	d = {}
	for rand in text.splitlines():
		k, semn, v = rand.partition('=')
		if semn:
			d[k.strip()] = curata(v.strip())
	return d if d.get('stare') in TEXTE_PORNIRE else None


def text_rezultat_pornire(rez):
	if rez['stare'].startswith('pornire-'):
		return _t(TEXTE_PORNIRE[rez['stare']]) % (rez.get('straine') or '?')
	return _t(TEXTE_PORNIRE[rez['stare']]) % (rez.get('versiune') or '?')


# ---------------------------------------------------------------- sources and password

def citeste_netrc(radacina='/'):
	"""(name, password) for stb.hdsatelit.com from /home/root/.netrc or /.netrc; None if missing.
	Image Python lacks netrc.py: tokens are read manually (machine, login, password, default)."""
	for cale in NETRC:
		try:
			with open(_cale(radacina, cale), 'r', encoding='utf-8', errors='replace') as f:
				jetoane = f.read().split()
		except (IOError, OSError):
			continue
		intrari = []
		i = 0
		while i < len(jetoane):
			j = jetoane[i]
			if j == 'default':
				intrari.append({'gazda': '*'})
				i += 1
			elif j in ('machine', 'login', 'password', 'account') and i + 1 < len(jetoane):
				if j == 'machine':
					intrari.append({'gazda': jetoane[i + 1]})
				elif intrari:
					intrari[-1][j] = jetoane[i + 1]
				i += 2
			else:
				i += 1
		for x in intrari:
			if x.get('gazda') == GAZDA_FEED and x.get('login') and x.get('password'):
				return x['login'], x['password']
	return None


def surse_feed(radacina='/', conf=None):
	"""{'test': [(name, address, arch)], 'public': [...]}: HD Satelit feed opkg sources, by channel, only with addresses
	of the form https://stb.hdsatelit.com/feed/<channel>/<base>/<arch>"""
	conf = conf or P.citeste_configurarea(radacina)
	rez = {'proba': [], 'public': []}
	for nume, adresa in conf.surse:
		m = _ADRESA_FEED.match(adresa or '')
		if m:
			rez[m.group(1)].append((nume, adresa, m.group(3), m.group(2)))
	return rez


def canalul(radacina='/', conf=None):
	"""(channel, sources, baza_feedului): test channel when it has sources and password, otherwise the public one, otherwise (None, [], '')"""
	if conf is None:
		try:
			from Components.HdsFeedMigratie import repair
		except ImportError:
			pass
		else:
			repair(radacina)
	s = surse_feed(radacina, conf)
	if s['proba']:
		if citeste_netrc(radacina) is None:
			return 'proba-fara-cheie', s['proba'], s['proba'][0][3]
		return 'proba', s['proba'], s['proba'][0][3]
	if s['public']:
		return 'public', s['public'], s['public'][0][3]
	return None, [], ''


def adresa_stare(canal, baza):
	return '%s/%s/%s/stare.json' % (ADRESA_FEED, canal, baza)


# ---------------------------------------------------------------- unique feed (0.7.9, UNF9)

def linia(baza):
	"""x.y of an x.y.z base, '' when it is not a base"""
	baza = u'%s' % (baza or '')
	return baza.rsplit('.', 1)[0] if _BAZA.match(baza) else ''


# PUB2112A (22.12.2026): the receivers written with 0.7.x go to 0.8.2 from the menu too, without writing an image: the bridge feed
# public/0.7.x orders them there (feed_unic). The signed state still decides (imagine_minima, architectures).
FEED_PENTRU_0_7 = '0.8.1'


def baza_feed_potrivita(baza_feed, baza_scrisa):
	"""Before stare.json: the feed from addresses can be the receiver's (base written) or a unique feed on the same x.y
	line (then stare.json decides, motiv_baza)"""
	if not _BAZA.match(u'%s' % (baza_feed or '')) or not _BAZA.match(u'%s' % (baza_scrisa or '')):
		return False
	return baza_feed == baza_scrisa or linia(baza_feed) == linia(baza_scrisa) or \
		(linia(baza_scrisa) == '0.7' and baza_feed == FEED_PENTRU_0_7)


def motiv_baza(stare, baza_feed, baza_scrisa):
	"""'' when the signed stare.json of the feed in addresses matches the written image; otherwise 'base' (different image,
	or feed of another base without "unique") or 'minimal-image' (feed requires a newer written image)"""
	bf = baza_feed or baza_scrisa
	if not baza_scrisa or stare.get('baza') != bf or (bf != baza_scrisa and stare.get(CHEIE_UNIC) is not True):
		return 'baza'
	if P.compara_versiuni(stare.get('imagine_minima') or baza_scrisa, baza_scrisa) > 0:
		return 'imagine-minima'
	return ''


def intoarce_baze(stare):
	"""Bases written from "intoarce_baze" of a unique feed (only x.y.z ones); [] otherwise"""
	x = (stare or {}).get(CHEIE_INTOARCE) if (stare or {}).get(CHEIE_UNIC) is True else None
	return [b for b in x if isinstance(b, str) and _BAZA.match(b)] if isinstance(x, list) else []


def feed_unic_potrivit(unica, baza_unica, canal, baza_scrisa, arhitecturi):
	"""'' when the receiver can switch to the unique feed `baza_unica` (its signed stare.json, `unica`); otherwise the reason, for
	the log"""
	if unica.get('baza') != baza_unica:
		return 'stare.json are baza %s, nu %s' % (curata(unica.get('baza')), baza_unica)
	if unica.get(CHEIE_UNIC) is not True:
		return 'feedul %s nu e unic' % baza_unica
	if unica.get('canal') and unica.get('canal') != canal:
		return 'stare.json e al canalului %s, nu %s' % (curata(unica.get('canal')), canal)
	if not baza_scrisa:
		return 'baza scrisa nu se stie'
	if baza_scrisa in intoarce_baze(unica):
		return 'baza %s e in %s' % (baza_scrisa, CHEIE_INTOARCE)
	if P.compara_versiuni(unica.get('imagine_minima') or baza_unica, baza_scrisa) > 0:
		return 'cere imaginea %s, receptorul are %s' % (curata(unica.get('imagine_minima')), baza_scrisa)
	indexuri = unica.get('indexuri')
	lipsa = sorted(set(arhitecturi) - set(indexuri if isinstance(indexuri, dict) else ()))
	if not arhitecturi or lipsa:
		return 'feedul unic nu are arhitecturile %s' % (', '.join(lipsa) or '?')
	return ''


def rescrie_baza_feedului(radacina, de_la, la):
	"""In CONF_PUBLIC and CONF_PROBA, the src rows of the HD Satelit feed with base `de_la` in the address switch to `la`,
	atomic (.nou file, fsync, rename); the other rows remain as they are. Number of changed rows."""
	if not _BAZA.match(u'%s' % de_la) or not _BAZA.match(u'%s' % la) or de_la == la:
		return 0
	schimbate = 0
	for conf in (CONF_PUBLIC, CONF_PROBA):
		cale = _cale(radacina, conf)
		try:
			with open(cale, 'r', encoding='utf-8', errors='surrogateescape', newline='') as f:
				randuri = f.read().splitlines(True)
		except (IOError, OSError):
			continue
		noi, aici = [], 0
		for rand in randuri:
			p = rand.split()
			m = _ADRESA_FEED.match(p[2]) if len(p) >= 3 and p[0] in ('src', 'src/gz') else None
			if m and m.group(2) == de_la:
				adresa = '%s/%s/%s/%s' % (ADRESA_FEED, m.group(1), la, m.group(3))
				rand = rand.replace(p[2], adresa, 1)
				aici += 1
			noi.append(rand)
		if not aici:
			continue
		try:
			with open(cale + '.nou', 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
				f.write(''.join(noi))
				f.flush()
				os.fsync(f.fileno())
			try:
				os.chmod(cale + '.nou', os.stat(cale).st_mode & 0o7777)
			except OSError:
				pass
			os.replace(cale + '.nou', cale)
			schimbate += aici
		except (IOError, OSError) as e:
			print('[HdsActualizari] sursele %s: %s' % (conf, e))
	return schimbate


def stare_cu_feedul_unic(radacina, canal, baza_feed, credentiale=None, muta=True, deschide=None):
	"""stare.json of the feed from addresses, with the switch to the unique feed or return from it (file header). On a separate
	thread (network requests). (stare, code, baza_feedului_dupa, note): code as in descarca_stare; note ('' when
	nothing happened) is for the log. move=False (another opkg is working): read only."""
	stare, cod = descarca_stare(adresa_stare(canal, baza_feed), credentiale, deschide=deschide)
	if cod or not muta or canal not in ('proba', 'public'):
		return stare, cod, baza_feed, ''
	# Local migration recognizes the unique feed from the signed status, including after reboot.
	if stare.get('baza') == baza_feed and (not stare.get('canal') or stare.get('canal') == canal):
		tine_minte_indexurile(radacina, canal, baza_feed, stare)
	baza_scrisa = baza_receptorului(radacina)
	if not baza_scrisa:
		return stare, cod, baza_feed, ''
	if stare.get(CHEIE_UNIC) is True and P.compara_versiuni(baza_scrisa, baza_feed) < 0 and \
			baza_scrisa in intoarce_baze(stare):
		if not rescrie_baza_feedului(radacina, baza_feed, baza_scrisa):
			return stare, cod, baza_feed, 'intoarcerea pe baza %s: sursele nu s-au putut rescrie' % baza_scrisa
		veche, cod_v = descarca_stare(adresa_stare(canal, baza_scrisa), credentiale, deschide=deschide)
		return veche, cod_v, baza_scrisa, 'intors de pe feedul unic %s pe feedul bazei %s' % (baza_feed, baza_scrisa)
	tinta = u'%s' % (stare.get(CHEIE_FEED_UNIC) or '')
	if not _BAZA.match(tinta) or tinta == baza_feed or (baza_feed != baza_scrisa and stare.get(CHEIE_UNIC) is not True):
		return stare, cod, baza_feed, ''
	arhitecturi = set(s[2] for s in surse_feed(radacina)[canal])
	if canal == 'public':
		try:
			from Components.HdsFeedMigratie import template_arches
		except ImportError:
			from HdsFeedMigratie import template_arches
		arhitecturi.update(template_arches(radacina))
	unica, cod_u = descarca_stare(adresa_stare(canal, tinta), credentiale, deschide=deschide)
	motiv = curata(unica.get('eroare') or cod_u) if cod_u else \
		feed_unic_potrivit(unica, tinta, canal, baza_scrisa, arhitecturi)
	if not motiv:
		# Before rewrite: channel() re-reads and repairs sources immediately after the switch.
		if not tine_minte_indexurile(radacina, canal, tinta, unica):
			return stare, cod, baza_feed, 'ramane pe feedul bazei %s (starea feedului unic nu s-a putut pastra)' % baza_feed
		if rescrie_baza_feedului(radacina, baza_feed, tinta):
			return unica, None, tinta, 'trecut de pe feedul bazei %s pe feedul unic %s' % (baza_feed, tinta)
		# switched just now by another job (daily check and search at once): sources are already on the unique feed
		if [s[3] for s in surse_feed(radacina)[canal]][:1] == [tinta]:
			return unica, None, tinta, 'sursele erau deja pe feedul unic %s' % tinta
		motiv = 'sursele nu s-au putut rescrie'
	return stare, cod, baza_feed, 'ramane pe feedul bazei %s (feedul unic %s: %s)' % (baza_feed, tinta, motiv)


# ---------------------------------------------------------------- stare.json

def valideaza_stare(d):
	"""List of errors (empty = good); same rules as oe-build/feed_actualizare.verifica_stare"""
	g = []
	if not isinstance(d, dict):
		return ['nu e obiect JSON']
	if d.get('format') != FORMAT:
		g.append('format')
	if not _BAZA.match(u'%s' % d.get('baza', '')):
		g.append('baza')
	n = d.get('actualizare')
	if not isinstance(n, int) or isinstance(n, bool) or n < 0 or n > 999:
		g.append('actualizare')
	if not _BAZA.match(u'%s' % d.get('imagine_minima', '')):
		g.append('imagine_minima')
	if not isinstance(d.get('imagine_noua'), bool):
		g.append('imagine_noua')
	if 'versiune' in d and not _VERSIUNE.match(u'%s' % d.get('versiune')):
		g.append('versiune')
	if not isinstance(d.get('motive'), list) or not all(isinstance(m, str) for m in d.get('motive') or []):
		g.append('motive')
	ce = d.get('ce_e_nou')
	if not isinstance(ce, list) or len(ce) > 40 or not all(isinstance(x, str) and len(x) <= 300 for x in ce):
		g.append('ce_e_nou')
	if 'canal' in d and d.get('canal') not in ('proba', 'public'):
		g.append('canal')
	indexuri = d.get('indexuri')
	if 'indexuri' in d and (not isinstance(indexuri, dict) or not all(isinstance(a, str) and _ARH.match(a) and
			isinstance(x, dict) and _SHA256.match(u'%s' % x.get('sha256', '')) and isinstance(x.get('marime'), int)
			for a, x in indexuri.items())):
		g.append('indexuri')
	pachete = d.get('pachete')
	if not isinstance(pachete, list):
		g.append('pachete')
	else:
		for p in pachete:
			if not isinstance(p, dict) or not P.nume_valid(p.get('nume')) or not isinstance(p.get('versiune'), str):
				g.append('pachete')
				break
	# 0.7.7 (DRV): optional; a bad entry does not break the update, it is left aside (drivere_din_stare)
	if CHEIE_DRIVERE in d and not isinstance(d.get(CHEIE_DRIVERE), list):
		g.append(CHEIE_DRIVERE)
	return g


# ---------------------------------------------------------------- receiver driver (0.7.7, DRV)

def drivere_din_stare(stare):
	"""Good entries from stare.json "drivere_placii" (see CHEIE_DRIVERE): driver package (TIPARE_IMAGINE_NOUA),
	version, architecture, file, size, sha256, de_la (list of old versions), kernel; optional hifb_vechi (md5)."""
	rez = []
	for e in (stare or {}).get(CHEIE_DRIVERE) or []:
		if not isinstance(e, dict) or not P.nume_valid(e.get('nume')) or motiv_imagine_noua(e.get('nume')) != 'drivere':
			continue
		de_la, marime = e.get('de_la'), e.get('marime')
		if not isinstance(e.get('versiune'), str) or not isinstance(e.get('arhitectura'), str) or \
				not _ARH.match(e['arhitectura']) or not isinstance(e.get('fisier'), str) or \
				not _FISIER_IPK.match(e['fisier']) or not isinstance(marime, int) or isinstance(marime, bool) or marime <= 0 or \
				not isinstance(e.get('sha256'), str) or not _SHA256.match(e['sha256']) or not isinstance(de_la, list) or \
				not de_la or not all(isinstance(v, str) for v in de_la) or not isinstance(e.get('nucleu'), str) or \
				not e['nucleu']:
			continue
		rez.append(e)
	return rez


def nucleul_care_ruleaza():
	"""uname -r (e.g., 4.4.35); '' when unknown"""
	try:
		return os.uname()[2]
	except (AttributeError, OSError, IndexError):
		return ''


def _md5_fisier(cale):
	h = hashlib.md5()
	try:
		with open(cale, 'rb') as f:
			for bucata in iter(lambda: f.read(1 << 16), b''):
				h.update(bucata)
	except (IOError, OSError):
		return None
	return h.hexdigest()


def planul_driverelor(stare, inst, arhitecturi=None, radacina='/', nucleu=None):
	"""Plan entries (like plan()) for card drivers in stare.json matching the receiver: its architecture (arch.conf),
	package installed in a de_la version, newer version, kernel running required one, and with hifb_vechi,
	hi_fb.ko from disk actually the old one. Marked driver_placii (verdict doesn't reject them). XCB1712A:
	on the X-CYBER, a guest in the XC chain, the modules belong to the shared kernel of slot 1: no driver from the menu."""
	try:
		from Components import HdsPazaModel as _H
		if getattr(_H, 'oaspeteXC', None) and _H.oaspeteXC(radacina):
			print('[HdsActualizari] oaspete in lantul XC (X-CYBER): driverele placii nu se instaleaza din meniu')
			return []
	except ImportError:
		pass
	nucleu = nucleul_care_ruleaza() if nucleu is None else nucleu
	rez = []
	for e in drivere_din_stare(stare):
		n = e['nume']
		if arhitecturi and e['arhitectura'] not in arhitecturi:
			continue
		if n not in inst or inst[n] not in e['de_la'] or P.compara_versiuni(e['versiune'], inst[n]) <= 0:
			continue
		if not nucleu or nucleu != e['nucleu']:
			continue
		if e.get('hifb_vechi'):
			md5 = _md5_fisier(_cale(radacina, '/lib/modules/%s/extra/hi_fb.ko' % nucleu))
			if md5 != e['hifb_vechi']:
				continue
		rez.append({'nume': n, 'titlu': _t(TITLU_DRIVER), 'de_la': inst[n], 'la': e['versiune'], 'marime': e['marime'], 'depends': '',
			'arhitectura': e['arhitectura'], 'driver_placii': True})
	return rez


def driver_din_stare(stare, nume, arhitectura):
	"""Board driver entry (drivere_din_stare) with the given name and architecture, or None"""
	gasite = [e for e in drivere_din_stare(stare) if e['nume'] == nume and e['arhitectura'] == arhitectura]
	return gasite[0] if len(gasite) == 1 else None


def _boot_id(radacina='/'):
	try:
		with open(_cale(radacina, BOOT_ID)) as f:
			return f.read().strip()
	except (IOError, OSError):
		return ''


_PACHETE_DOLBY = {
	'maxytec-libs-3798mv200': ('multibox', 'multiboxpro', 'multiboxse', 'novaler4k', 'novaler4kpro', 'novaler4kse'),
	'airdigital-libs-3798mv200': ('h8se', 'h9se', 'h9combo', 'h9combose', 'zgemmah8se', 'zgemmah92hse',
		'zgemmah9combo', 'zgemmah9twinse'),
	'airdigital-libs-3716mv430': ('h8', 'zgemmah82hplus'),
	'airdigital-libs-3798mv310': ('h11', 'zgemmah11s', 'zgemmah112h'),
	'abcom-libs-3798mv200': ('pulse4k', 'pulse4kmini'),
}


def _schimba_biblioteca_audio(p):
	# The driver keeps its own copy until reboot, even after the Dolby fix.
	return (p.get('nume') in _PACHETE_DOLBY and bool(p.get('de_la') and p.get('la'))
		and p['de_la'] != p['la'])


def scrie_semnul_driverului(nume, radacina='/'):
	"""After installing a board driver: sign with the current boot_id (receiver must be rebooted)"""
	try:
		cale = _cale(radacina, SEMN_DRIVER_NOU)
		with open(cale + '.tmp', 'w') as f:
			json.dump({'boot_id': _boot_id(radacina), 'pachete': list(nume), 'ora': int(time.time())}, f)
		os.rename(cale + '.tmp', cale)
		return True
	except (IOError, OSError, ValueError):
		return False


def repornire_receptor_ceruta(radacina='/'):
	"""Keep the verified driver change even if the marker or boot ID is unavailable.
	After a GUI restart only a marker from the current kernel boot still applies."""
	if getattr(actualizari, '_driver_instalat', False) and actualizari.radacina == radacina:
		boot = _boot_id(radacina)
		if not boot or not actualizari._boot_driver or actualizari._boot_driver == boot:
			return True
		actualizari._driver_instalat = ()
	cale = _cale(radacina, SEMN_DRIVER_NOU)
	try:
		with open(cale) as f:
			semn = json.load(f)
	except (IOError, OSError, ValueError):
		return False
	acum = _boot_id(radacina)
	if not acum:
		return False
	if isinstance(semn, dict) and semn.get('boot_id') == acum:
		return True
	try:
		os.remove(cale)
	except OSError:
		pass
	return False


def text_driver_nou(radacina='/', numaratoare=False, doar_dolby=False):
	"""Shared TV/web reason for a pending reboot in the current boot.
	Prefer the current transaction, then the marker left by a previous GUI session."""
	pachete = ()
	if repornire_receptor_ceruta(radacina):
		if getattr(actualizari, '_driver_instalat', ()) and actualizari.radacina == radacina:
			pachete = actualizari._driver_instalat
		if not pachete:
			try:
				with open(_cale(radacina, SEMN_DRIVER_NOU)) as f:
					pachete = json.load(f).get('pachete', [])
			except (IOError, OSError, ValueError, AttributeError):
				pass
	if isinstance(pachete, (list, tuple)) and any(isinstance(p, str) and p in _PACHETE_DOLBY for p in pachete):
		return _t(TEXT_DOLBY_ACUM if numaratoare else TEXT_DOLBY_REPORNIRE)
	if doar_dolby:
		return ''
	return _t('Actualizarea s-a instalat. Receptorul se repornește acum, ca să încarce driverul nou al plăcii.') \
		if numaratoare else _t(TEXT_DRIVER_NOU)


def _dolby_pe_disc(radacina='/', schimbare=False):
	"""Return the SDK package only when the running HA process still lacks MULTI."""
	model = _model_scris(radacina)
	pachet = next((p for p, modele in _PACHETE_DOLBY.items() if model in modele), None)
	# Outside Novaler, postinst already handles startup. Only infer a missing
	# marker after a live update, never on every boot of an unsupported decoder.
	if not pachet or (not schimbare and pachet != 'maxytec-libs-3798mv200'):
		return False
	if not os.path.isfile(_cale(radacina, '/usr/lib/hisilicon/libHA.AUDIO.MULTI.decode.so')):
		return False
	from Components.HdsSunet import multiIncarcat, multiSeIncarca
	if multiSeIncarca(radacina, numaiOEM=True) and multiIncarcat(radacina) is False:
		return pachet
	return False


_driver_pornire_generatie = 0
_lucrari_driver_pornire = []


def verifica_driver_la_pornire(radacina='/', confirma_schimbarea=None):
	"""Check for an audio driver update at startup or after an external install."""
	global _driver_pornire_generatie
	from Components.HdsPazaModel import LucrareFundal
	_driver_pornire_generatie += 1
	generatie = _driver_pornire_generatie
	boot = _boot_id(radacina)
	pastrata = []

	def lucru():
		if not boot:
			return False
		if repornire_receptor_ceruta(radacina):
			return confirma_schimbarea is not None and bool(text_driver_nou(radacina, doar_dolby=True))
		return _dolby_pe_disc(radacina, confirma_schimbarea is not None)

	def gata(rezultat, eroare):
		for lucrare in pastrata:
			if lucrare in _lucrari_driver_pornire:
				_lucrari_driver_pornire.remove(lucrare)
		if eroare or generatie != _driver_pornire_generatie or boot != _boot_id(radacina):
			return
		if confirma_schimbarea is not None and not confirma_schimbarea():
			return
		if not rezultat:
			return
		a = actualizari
		if repornire_receptor_ceruta(radacina):
			if confirma_schimbarea is None or a.repornire or not text_driver_nou(radacina, doar_dolby=True):
				return
		elif not isinstance(rezultat, str) or not scrie_semnul_driverului([rezultat], radacina):
			return
		a.repornire = True
		text_driver = globals().get('text_driver_nou')
		text = text_driver(radacina) if text_driver is not None else _t(TEXT_DRIVER_NOU)
		a.mesaj = text
		a._armeaza_repornirea_in_standby()
		a._schimbat()
		a._jurnal('MULTI pe disc, absent din procesul HA: repornirea receptorului este necesara')
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox

			def raspuns(da):
				if da and generatie == _driver_pornire_generatie and boot == _boot_id(radacina) and repornire_receptor_ceruta(radacina):
					a.porneste_repornirea('driver-terminal')

			Notifications.AddNotificationWithCallback(raspuns, MessageBox,
				text + '\n' + _t('Repornești receptorul acum?'),
				type=MessageBox.TYPE_YESNO, default=False, title=_t('Actualizare software'))
		except Exception as e:
			a._jurnal('intrebarea driverului la pornire: %s' % curata(e))

	lucrare = LucrareFundal(lucru, gata)
	pastrata.append(lucrare)
	_lucrari_driver_pornire.append(lucrare)
	return lucrare


def _urmareste_driverul(radacina='/'):
	"""Reuse the GUI heartbeat. Only inspect ELF/maps after a file change."""
	baza = _cale(radacina, '/usr/lib/hisilicon')
	if not os.path.isdir(baza):
		return
	from Components.HdsPaznic import bataie
	cai = [os.path.join(baza, nume) for nume in ('libssl.so.1.0.0', 'libcrypto.so.1.0.0',
		'libssl.so', 'libcrypto.so', 'libHA.AUDIO.MULTI.decode.so')]
	cai.append(_cale(radacina, SEMN_DRIVER_NOU))

	def versiune(cale):
		try:
			info = os.stat(cale)
			return info.st_ino, info.st_ctime_ns, info.st_mtime_ns
		except OSError:
			return None

	ultima = tuple(map(versiune, cai))

	def pas():
		nonlocal ultima
		try:
			acum = tuple(map(versiune, cai))
			if acum == ultima or _lucrari_driver_pornire or actualizari.ocupat() or opkg_ocupat(radacina):
				return
			if actualizari.repornire and repornire_receptor_ceruta(radacina):
				ultima = acum
				return

			def confirma():
				# Discard stale results if another install started during the scan.
				nonlocal ultima
				if actualizari.ocupat() or opkg_ocupat(radacina) or acum != tuple(map(versiune, cai)):
					return False
				ultima = acum
				return True

			verifica_driver_la_pornire(radacina, confirma)
		except Exception as e:
			actualizari._jurnal('verificarea driverului dupa instalare: %s' % curata(e))

	bataie().timer.callback.append(pas)


def numar_instalare(radacina='/'):
	"""The installation random number (FISIER_INSTALARE, 32 in hex digits), generated on first request via os.urandom and stored there
	(outside /etc/enigma2, so it is not included in the settings backup); '' when it cannot be read or written."""
	cale = _cale(radacina, FISIER_INSTALARE)
	try:
		with open(cale, 'r', encoding='ascii', errors='replace') as f:
			v = f.read(64).strip()
		if re.match(r'^[0-9a-f]{32}\Z', v):
			return v
	except (IOError, OSError):
		pass
	v = ''.join('%02x' % b for b in bytearray(os.urandom(16)))
	try:
		with open(cale + '.nou', 'w', encoding='ascii') as f:
			f.write(v + '\n')
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + '.nou', cale)
		# the sent number is exactly the one in the file
		with open(cale, 'r', encoding='ascii', errors='replace') as f:
			citit = f.read(64).strip()
	except (IOError, OSError) as e:
		print('[HdsActualizari] numarul instalarii: %s' % e)
		return ''
	return citit if re.match(r'^[0-9a-f]{32}\Z', citit) else ''


def _model_scris(radacina='/'):
	"""machinebuild= from /etc/hdsatelit-model (only lowercase letters, digits, _ and -), '' when unknown"""
	try:
		with open(_cale(radacina, FISIER_MODEL), 'r', encoding='utf-8', errors='replace') as f:
			for rand in f:
				if rand.startswith('machinebuild='):
					v = rand.split('=', 1)[1].strip()
					return v if re.match(r'^[a-z0-9][a-z0-9_\-]{0,31}\Z', v) else ''
	except (IOError, OSError):
		pass
	return ''


def _versiunea_care_ruleaza(radacina='/'):
	"""x.y.z from /etc/image-version (Components/HdsJurnalVersiuni), without opkg status; '' when unknown"""
	try:
		try:
			from Components import HdsJurnalVersiuni as J
		except ImportError:
			import HdsJurnalVersiuni as J
		return J.versiune_din_build(J.build_curent(_cale(radacina, J.IMAGE_VERSION))) or ''
	except Exception:
		return ''


def antet_numarare(radacina='/'):
	"""The value of ANTET_NUMARARE: i=<numar_instalare>;v=<version>;b=<written base>;m=<model>, unknown is "-"; '' without
	the installation number. It is retrieved once per process (after an update, the interface restarts)."""
	if radacina in _NUMARARE:
		return _NUMARARE[radacina]
	with _LACAT_NUMARARE:
		if radacina not in _NUMARARE:
			numar = numar_instalare(radacina)
			_NUMARARE[radacina] = '' if not numar else 'i=%s;v=%s;b=%s;m=%s' % (numar,
				_versiunea_care_ruleaza(radacina) or '-', baza_receptorului(radacina) or '-', _model_scris(radacina) or '-')
	return _NUMARARE[radacina]


def _cereDirect(adresa, credentiale=None, timp=TIMP_STARE, deschide=None, maxim=MARIME_STARE_MAX, accept='application/json',
		antete_in_plus=None):
	"""(body, None) or (None, (code, error)) for a GET request of at most `maxim` bytes; code: FARA_CHEIE (401,
	403), FARA_RASPUNS (network, 5xx) or ERROR."""
	antete = {'User-Agent': UA, 'Accept': accept, 'Cache-Control': 'no-cache'}
	antete.update(antete_in_plus or {})
	if credentiale:
		antete['Authorization'] = 'Basic ' + base64.b64encode(('%s:%s' % credentiale).encode('utf-8')).decode('ascii')
	try:
		cerere = Request(adresa, headers=antete)
		r = TransportRezerva.deschide(cerere, timeout=timp, opener=deschide or urlopen)
		try:
			corp = r.read(maxim + 1)
			TransportRezerva.verifica_lungime(r, len(corp), maxim + 1)
		finally:
			try:
				r.close()
			except Exception:
				pass
	except HTTPError:
		# The route selector needs the precise status, including a missing mirror.
		raise
	except (URLError, socket.timeout, socket.error, OSError, ValueError) as e:
		return None, (FARA_RASPUNS, curata(getattr(e, 'reason', e)))
	if len(corp) > maxim:
		return None, (EROARE, 'prea mare')
	return corp, None


def _cere(adresa, credentiale=None, timp=TIMP_STARE, deschide=None, maxim=MARIME_STARE_MAX, accept='application/json',
		antete_in_plus=None):
	# Signature is verified after full reading, on any path.
	try:
		return TransportRezerva.executa(adresa,
			lambda tinta: _cereDirect(tinta, credentiale, timp, deschide, maxim, accept, antete_in_plus),
			esec=lambda rez: bool(rez[1] and (rez[1][0] == FARA_RASPUNS or rez[1][1] == 'HTTP 403')),
			public=not credentiale)
	except HTTPError as e:
		if e.code in (401, 403):
			return None, (FARA_CHEIE, 'HTTP %d' % e.code)
		return None, (FARA_RASPUNS if e.code >= 500 else EROARE, 'HTTP %d' % e.code)
	except http.client.HTTPException as e:
		return None, (FARA_RASPUNS, curata(e))


def _semnatura():
	"""Components/HdsSemnatura (trust keys and verification); on PC, the module from the same folder"""
	try:
		from Components import HdsSemnatura as S
	except ImportError:
		import HdsSemnatura as S
	return S


def descarca_stare(adresa, credentiale=None, timp=TIMP_STARE, deschide=None):
	"""(status, code): code None = good: stare.json signed by HD Satelit (stare.json.sig next to it, verified on
	received bytes with keys from Components/HdsSemnatura.py) and well-formed; otherwise FARA_RASPUNS, FARA_CHEIE,
	UNSIGNED or ERROR (with text in status['error']). A signature mismatch triggers a retry, along with
	stare.json: the publication may change between the two requests. `deschide` (probes) replaces urlopen."""
	S = _semnatura()
	motiv = ''
	# 0.7.9 (UNF9): anonymous counting, only at stare.json request (not at signature)
	try:
		semn = antet_numarare()
	except Exception as e:
		print('[HdsActualizari] numaratoarea: %r' % (e,))
		semn = ''
	in_plus = {ANTET_NUMARARE: semn} if semn else None
	for _incercare in range(2):
		# A stalled public manifest can stop the update before opkg even starts.
		principal = TransportRezerva.adresa(adresa) == adresa
		corp, problema = _cere(adresa, credentiale, timp, deschide, antete_in_plus=in_plus)
		if (problema and principal and timp > TIMP_STARE_PAZA and not credentiale and TransportRezerva.github(adresa)
				and (problema[0] == FARA_RASPUNS or problema[1] == 'HTTP 403')):
			corp, problema = _cere(adresa, credentiale, timp, deschide, antete_in_plus=in_plus)
		if problema:
			return {'eroare': 'stare.json prea mare' if problema[1] == 'prea mare' else problema[1]}, problema[0]
		semnatura, problema = _cere(adresa + '.sig', credentiale, timp, deschide, MARIME_SEMNATURA_MAX, 'text/plain')
		if problema and problema[1] != 'HTTP 404':
			return {'eroare': '%s: %s' % (NUME_SEMNATURA, problema[1])}, problema[0]
		bun, cod_motiv, ident = S.verifica(corp, semnatura, SCOP_STARE)
		if bun:
			break
		motiv = S.text_motiv(cod_motiv, ident)
		if cod_motiv == S.FARA_VERIFICARE:
			break
	if not bun:
		print('[HdsActualizari] stare.json refuzat: %s' % motiv)
		return {'eroare': motiv}, NESEMNATA
	try:
		d = json.loads(corp.decode('utf-8'))
	except (ValueError, UnicodeDecodeError):
		return {'eroare': 'stare.json nu e JSON'}, EROARE
	g = valideaza_stare(d)
	if g:
		return {'eroare': 'stare.json: %s' % ', '.join(g)}, EROARE
	return descarca_noutati_limba(d, adresa, credentiale, deschide=deschide), None


# ---------------------------------------------------------------- "What's new" by version

def _randuri_bune(randuri):
	return isinstance(randuri, list) and len(randuri) <= MAX_RANDURI_VERSIUNE and \
		all(isinstance(t, str) and len(t) <= MAX_SEMNE_NOUTATE for t in randuri)


def versiuni_stare(stare):
	"""The "versions" field from stare.json, verified: [{version, date, ro, en}], from the newest version; None
	when missing or not following feed rules (oe-build/feed_actualizare.verifica_stare: at most MAX_VERSIUNI
	versions, each once, newer than the base and not newer than the stare.json version, text lines at most
	MAX_RANDURI_VERSIUNE of at most MAX_SEMNE_NOUTATE characters). A corrupted field does not stop the search:
	"ce_e_nou" is shown, like an old feed."""
	brute = stare.get('versiuni') if isinstance(stare, dict) else None
	if not isinstance(brute, list) or len(brute) > MAX_VERSIUNI:
		return None
	baza = u'%s' % (stare.get('baza') or '')
	pe_server = versiunea_starii(stare)
	rez = []
	vazute = set()
	for x in brute:
		if not isinstance(x, dict):
			return None
		v = x.get('versiune')
		if not isinstance(v, str) or not _VERSIUNE.match(v) or v in vazute:
			return None
		if P.compara_versiuni(v, baza) <= 0 or P.compara_versiuni(v, pe_server) > 0:
			return None
		data = x.get('data', '')
		if not isinstance(data, str) or len(data) > MAX_DATA:
			return None
		intrare = {'versiune': v, 'data': data}
		for limba in set(LIMBI_NOUTATI) | {k for k in x if isinstance(k, str) and re.fullmatch(r'[a-z]{2,3}', k)}:
			randuri = x.get(limba, [])
			if not _randuri_bune(randuri):
				return None
			intrare[limba] = [t.strip() for t in randuri if t.strip()]
		vazute.add(v)
		rez.append(intrare)
	rez.sort(key=cmp_to_key(lambda a, b: P.compara_versiuni(b['versiune'], a['versiune'])))
	return rez


def versiuni_noi(stare, instalata, pana_la=None):
	"""Versions in stare.json newer than the installed one (all, when unknown), up to the one on the server (or
	up to `pana_la`, versiunea_receptorului), from the newest; None when stare.json lacks version updates (or they
	are corrupted)."""
	toate = versiuni_stare(stare)
	if toate is None:
		return None
	return _versiuni_dupa(toate, instalata, pana_la or versiunea_starii(stare))


def _versiuni_dupa(toate, instalata, pe_server):
	return [v for v in toate if P.compara_versiuni(v['versiune'], pe_server) <= 0 and
		(not instalata or P.compara_versiuni(v['versiune'], instalata) > 0)]


def _traduceri_rezerva(stare, istoric, instalata):
	"""Keep translations for same-version package updates excluded from new history."""
	explicite = stare.get('ce_e_nou_traduse')
	traduse = dict(explicite) if isinstance(explicite, dict) else {}
	if istoric and istoric[0]['versiune'] == instalata == versiunea_starii(stare):
		# Multiple updates may share the same version. Only reuse translations
		# for the exact same notes. The downloaded language takes precedence.
		sursa = stare.get('ce_e_nou_limba') or 'ro'
		if isinstance(sursa, str) and stare.get('ce_e_nou') and istoric[0].get(sursa) == stare['ce_e_nou']:
			for limba, randuri in istoric[0].items():
				if isinstance(randuri, list) and len(randuri) == len(stare['ce_e_nou']):
					traduse.setdefault(limba, randuri)
	return traduse


def limba_noutati():
	"""The menu language, using the same language keys as the version journal."""
	try:
		from Components.Language import language
		limba = language.getLanguage()
	except Exception:
		try:
			from Components.config import config
			limba = config.osd.language.value
		except Exception:
			limba = 'en'
	return str(limba or 'en').replace('-', '_').split('_')[0].lower()


def descarca_noutati_limba(stare, adresa, credentiale=None, limba=None, deschide=None):
	"""Load the menu language on the update worker, authenticated by the signed state.

	Separate files keep the state within the limit of older receivers. Missing notes
	never prevent an update. Only the current language is downloaded.
	"""
	limba = limba or limba_noutati()
	meta = (stare.get('noutati_limbi') or {}).get(limba) if isinstance(stare.get('noutati_limbi', {}), dict) else None
	if not isinstance(meta, dict) or not re.fullmatch(r'[a-z]{2,3}', limba):
		return stare
	sha = meta.get('sha256')
	marime = meta.get('marime')
	if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{64}', sha) or \
			not isinstance(marime, int) or isinstance(marime, bool) or not 0 < marime <= 256 * 1024 or \
			meta.get('fisier') != 'noutati-%s.json' % sha:
		return stare
	corp, eroare = _cere(adresa.rsplit('/', 1)[0] + '/' + meta['fisier'], credentiale,
		timp=5, deschide=deschide, maxim=marime)
	if eroare or len(corp) != marime or hashlib.sha256(corp).hexdigest() != sha:
		print('[HdsActualizari] translated release notes unavailable or invalid: %s' % limba)
		return stare
	try:
		date = json.loads(corp.decode('utf-8'))
		if not isinstance(date, dict) or len(date) > MAX_VERSIUNI or \
				any(not isinstance(v, str) or not _VERSIUNE.fullmatch(v) or not _randuri_bune(r)
					for v, r in date.items()):
			return stare
	except (ValueError, UnicodeDecodeError):
		return stare
	nou = dict(stare)
	nou['versiuni'] = [dict(v, **{limba: date[v['versiune']]}) if v.get('versiune') in date else dict(v)
		for v in stare.get('versiuni') or []]
	# Updates on the same base do not have a newer version in history.
	# Language of the backup list comes from the same file verified by fingerprint.
	if date.get(stare.get('versiune')):
		nou['ce_e_nou_traduse'] = {limba: list(date[stare['versiune']])}
	return nou


def noutati(server, limba=None):
	"""What's new, grouped by version, for screen and web page: [(version, [lines])], from the newest. From
	server['versions'] (chosen at search), in menu language, then English. Old list without declared language
	is in Romanian and shown only in the Romanian menu."""
	server = server or {}
	if server.get('aceeasi_versiune'):
		return []            # a correction of the version the receiver already has: the pages of that version are not its news
	limba = limba or limba_noutati()
	rez = []
	for v in server.get('versiuni') or []:
		randuri = v.get(limba) or v.get('en') or []
		if randuri:
			rez.append((v.get('versiune', ''), list(randuri)))
	if not rez:
		traduse = server.get('ce_e_nou_traduse')
		traduse = traduse if isinstance(traduse, dict) else {}
		limba_rezerva = server.get('ce_e_nou_limba') or 'ro'
		# The original list may match the menu after a language change.
		for cod in (limba, 'en'):
			randuri = traduse.get(cod)
			if not randuri and limba_rezerva == cod:
				randuri = server.get('ce_e_nou')
			if randuri and _randuri_bune(randuri):
				rez = [(server.get('versiune', ''), list(randuri))]
				break
	return rez


def text_noutati(server, limba=None):
	"""news() as text: "What's new in 0.3.5:", bulleted lines, an empty line between versions"""
	return '\n\n'.join(_t('Ce e nou în %s:') % v + '\n' + '\n'.join(u'• %s' % r for r in randuri)
		for v, randuri in noutati(server, limba))


# ---------------------------------------------------------------- plan and verdict

def _dependinte(text):
	rez = []
	for parte in (text or '').split(','):
		alternative = []
		for alt in parte.split('|'):
			m = re.match(r'^\s*([A-Za-z0-9+.\-]+)\s*(?:\(\s*(<<|<=|>=|>>|=|<|>)\s*([^)\s]+)\s*\))?\s*$', alt)
			if m:
				alternative.append((m.group(1), m.group(2) or '', m.group(3) or ''))
		if alternative:
			rez.append(alternative)
	return rez


def _satisface(versiune, operator, ceruta):
	r = P.compara_versiuni(versiune, ceruta)
	return {'<<': r < 0, '<=': r <= 0, '<': r <= 0, '=': r == 0, '>=': r >= 0, '>': r >= 0, '>>': r > 0}.get(operator, False)


def pachete_din_feed(radacina, surse, conf=None):
	"""{name: stanza} with the newest version from feed source lists (those downloaded by opkg update)"""
	conf = conf or P.citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	rez = {}
	for nume_sursa, _adresa, _arh, _b in surse:
		for s in P.citeste_strofe(os.path.join(dosar, nume_sursa)):
			n = s.get('package', '')
			if not P.nume_valid(n):
				continue
			arh = s.get('architecture', '')
			if conf.arhitecturi and arh not in conf.arhitecturi:
				continue
			vechi = rez.get(n)
			if vechi is None or P.compara_versiuni(s.get('version', ''), vechi.get('version', '')) > 0:
				rez[n] = s
	return rez


def titlu_strain(nume, versiune=''):
	"""Title of a package that is not ours in the update list: its name, except for the satellite list in SatBase
	(tuxbox-common package with "+sb" in version, from 0.7.8), which appears as "Satellite list (SatBase)"."""
	if nume == 'tuxbox-common':
		try:
			from Components.HdsSatbaseContributii import TITLU_ACTUALIZARE, versiune_satbase
			if versiune_satbase(versiune):
				return _(TITLU_ACTUALIZARE)
		except Exception:
			return nume
	return nume


def jurnal_satbase(plan):
	"""Called only after every planned package is confirmed installed."""
	return [titlu_strain(p['nume'], p.get('la', '')) + ': ' + p.get('la', '') for p in plan
		if p.get('nume') == 'tuxbox-common' and titlu_strain(p['nume'], p.get('la', '')) != p['nume']]


def planul(feed, inst, al_nostru=None):
	"""Installed packages for which the feed has a newer version: [{name, title, de_la, at, size, depends, architecture}],
	by name. Uninstalled ones (extensions only in feed) are excluded: they are added via Extensions. The architecture is
	that of the stanza in the receiver lists (pachete_din_feed takes only those of its architectures): it is used to select
	the entry from stare.json when the feed has the same name for two machines (pachet_din_stare).
	NCM0712A: a third-party softcam (NCam V16.0 installed by user, without /usr/share/hdsatelit/cam/<module>.json) is not
	replaced by our version which wins only by epoch (P.coboara_softcam_strain); al_nostru(name) -> True when the installed
	one is ours (None: each softcam is considered third-party, so only a newer version without epoch passes)."""
	rez = []
	for n, s in feed.items():
		if n in inst and P.versiune_de_actualizat(n, s.get('version', ''), inst[n]) and not P.coboara_softcam_strain(
				n, s.get('version', ''), inst[n], (lambda n=n: al_nostru(n)) if al_nostru is not None else None):
			rez.append({'nume': n, 'titlu': P.nume_scurt(n) if n.startswith(P.PREFIX) else titlu_strain(n, s.get('version', '')), 'de_la': inst[n],
				'la': s.get('version', ''), 'marime': P._int(s.get('size')), 'depends': s.get('depends', ''),
				'arhitectura': s.get('architecture', '')})
	rez.sort(key=lambda x: x['nume'])
	return rez


def pluginuri_in_conflict(feed, inst, radacina, conf, furn):
	"""Keeps the chosen plugin and postpones only packages that conflict with it."""
	instalate_plugin = {}
	for s in P.citeste_strofe(_cale(radacina, conf.status_file)):
		n = s.get('package', '')
		if n.startswith(P.PREFIX) and n in inst:
			instalate_plugin[n] = s

	def identitati(n, s):
		return [(n, s.get('version', ''))] + _furnizari(s.get('provides'))

	def atinge(text, date):
		return any(n == tinta and (not op or (v and _satisface(v, op, ceruta)))
			for alternative in _dependinte(text) for tinta, op, ceruta in alternative for n, v in date)

	sarite = {}
	for n, s in feed.items():
		if not n.startswith(P.PREFIX):
			continue
		# Keep the installed provider, including when another plugin requires the feed version.
		if n == P.NCAM and n in instalate_plugin and P.compara_versiuni(s.get('version', ''), inst[n]) > 0 and \
				P.schimba_sursa_ncam(instalate_plugin[n], s, _cale(radacina, conf.info_dir),
					P.softcam_al_nostru(n, radacina, conf)):
			sarite[n] = [n]
			continue
		for alt, instalat in instalate_plugin.items():
			if n != alt and (atinge(s.get('conflicts'), identitati(alt, instalat)) or
					atinge(instalat.get('conflicts'), identitati(n, s))):
				sarite.setdefault(n, []).append(alt)
	filtrat = {n: s for n, s in feed.items() if n not in sarite}
	# A hard dependency must not bring back the omitted package. We also postpone
	# extensions that need the new version; the base remains verified normally.
	while sarite:
		noi = {}
		for n, s in filtrat.items():
			if not n.startswith(P.PREFIX):
				continue
			p = {'nume': n, 'la': s.get('version', ''), 'depends': s.get('depends', '')}
			lipsa = dependinte_lipsa([p], inst, filtrat, furn)
			if lipsa and lipsa != dependinte_lipsa([p], inst, feed, furn):
				cerute = {t for alternative in _dependinte(p['depends']) for t, _op, _v in alternative}
				noi[n] = sorted({c for omis, cauze in sarite.items()
					if cerute.intersection(t for t, _v in identitati(omis, feed[omis])) for c in cauze})
		if not noi:
			break
		sarite.update(noi)
		filtrat = {n: s for n, s in filtrat.items() if n not in noi}
	return filtrat, {n: sorted(set(v)) for n, v in sarite.items()}


def text_conflicte_pluginuri(rezultat):
	sarite = rezultat.get('conflicte_pluginuri') or {}
	if not sarite:
		return ''
	return _t('Păstrez pluginurile instalate. Pachete amânate din cauza conflictelor: %s.') % \
		'; '.join(n if v == [n] else '%s (%s)' % (n, ', '.join(v)) for n, v in sorted(sarite.items()))


def dependinte_lipsa(plan, inst, feed, furn=None):
	"""Plan dependencies that are neither installed, nor in the feed, or do not have the required version: ['name requires ...'].
	A name given by Provides (prov = provided(), of installed packages, and Provides from feed) satisfies a dependency
	without version, and one with version only when Provides states the version; the installed Provides of a package in the
	plan is no longer counted (after installation the one from the feed remains)."""
	disponibile = dict(inst)
	for n, s in feed.items():
		if n not in disponibile or P.compara_versiuni(s.get('version', ''), disponibile[n]) > 0:
			disponibile[n] = s.get('version', '')
	for x in plan:
		disponibile[x['nume']] = x['la']
	in_plan = set(x['nume'] for x in plan)
	virtuale = {}
	for virtual, date in (furn or {}).items():
		for v, pachet in date:
			if pachet not in in_plan:
				virtuale.setdefault(virtual, []).append(v)
	for s in feed.values():
		for virtual, v in _furnizari(s.get('provides')):
			virtuale.setdefault(virtual, []).append(v)

	def satisfacuta(n, op, v):
		if n in disponibile and (not op or _satisface(disponibile[n], op, v)):
			return True
		return any(not op or (dat and _satisface(dat, op, v)) for dat in virtuale.get(n, ()))
	rez = []
	for x in plan:
		for alternative in _dependinte(x.get('depends')):
			if not any(satisfacuta(n, op, v) for n, op, v in alternative):
				rez.append('%s: %s' % (x['nume'], ' | '.join('%s%s' % (n, ' (%s %s)' % (op, v) if op else '')
					for n, op, v in alternative)))
	return rez


def verdict(stare, baza, plan, lipsa=(), baza_feed=None, arhitecturi=None, pachete_nfi=(), motiv_nfi='nfi'):
	"""{'reasons': [...], 'details': [...], 'imagine_noua': bool, 'poate_instala': bool}. base = written base, baza_feed
	= base from feed addresses (default same; different only for a unique feed, motiv_baza); architectures:
	receiver's (VAN0: imagine_noua only when it is also for it, imagine_noua_pentru)."""
	motive = []
	detalii = []

	def adauga(m, detaliu=None):
		if m not in motive:
			motive.append(m)
		if detaliu:
			detalii.append(detaliu)
	m_baza = motiv_baza(stare, baza_feed or baza, baza)
	if m_baza == 'baza':
		adauga('baza', '%s / %s' % (stare.get('baza'), baza))
	elif m_baza:
		adauga('imagine-minima', stare.get('imagine_minima'))
	if imagine_noua_pentru(stare, arhitecturi):
		for m in stare.get('motive') or ['alt-motiv']:
			adauga(m if m in TEXT_MOTIV else 'alt-motiv')
		for d in stare.get('detalii') or []:
			detalii.append(u'%s' % d)
	for x in plan:
		m = motiv_imagine_noua(x['nume'])
		# 0.7.7 (DRV): tuner driver signed in "drivere_placii" and suitable for the receiver (planul_driverelor).
		if m and not (m == 'drivere' and x.get('driver_placii')):
			adauga(m, x['nume'])
	# DHB0412A: on DM500HD variant B, image packages (from squashfs) come only with the new image (pachete_nfi).
	nfi = set(pachete_nfi or ())
	for x in plan:
		if x['nume'] in nfi:
			# VSO0512A: on Vu+ Solo B reason 'nand-vuplus' (new image from stick), on Dreambox 'nfi'
			adauga(motiv_nfi if motiv_nfi in TEXT_MOTIV else 'nfi', x['nume'])
	if lipsa:
		adauga('biblioteci')
		detalii.extend(lipsa)
	if len(plan) > PRAG_PACHETE:
		adauga('prea-multe', '%d' % len(plan))
	ordine = [m for m, _t in MOTIVE]
	motive.sort(key=lambda m: ordine.index(m) if m in ordine else len(ordine))
	return {'motive': motive, 'detalii': detalii[:20], 'imagine_noua': bool(motive),
		'poate_instala': bool(plan) and not motive}


def stare_pachet_principal(radacina='/', conf=None):
	"""What opkg status says about enigma2-hdsatelit: 'installed', its status when not fully installed (e.g.,
	'install ok unpacked' after an opkg stopped halfway) or 'missing'; plus status size (bytes, -1 without file).
	For log and for the guard below."""
	conf = conf or P.citeste_configurarea(radacina)
	cale = _cale(radacina, conf.status_file)
	try:
		marime = os.path.getsize(cale)
	except OSError:
		marime = -1
	for s in P.citeste_strofe(cale):
		if s.get('package') == PACHET_PRINCIPAL:
			st = s.get('status', '').split()
			if 'installed' in st and 'not-installed' not in st:
				return 'instalat', marime
			return ' '.join(st) or 'fara stare', marime
	return 'lipsa', marime


def neterminate_imagine(radacina='/', conf=None):
	"""{name: version} of image packages (enigma2-hdsatelit, hdsatelit-*) requested at installation and left in half-installed,
	unpacked or half-configured status; a removed package (deinstall, config-files) does not enter"""
	conf = conf or P.citeste_configurarea(radacina)
	rez = {}
	for s in P.citeste_strofe(_cale(radacina, conf.status_file)):
		n = s.get('package', '')
		st = s.get('status', '').split()
		if (n == PACHET_PRINCIPAL or n.startswith(PREFIX_IMAGINE)) and st[:1] == ['install'] and st[-1:] and \
				st[-1] in STARI_NETERMINATE and s.get('version'):
			rez[n] = s['version']
	return rez


def planul_reinstalarii(feed, neterminate):
	"""Plan entries (like plan()) for image packages left halfway, with version from feed when it is at least the one in
	status; 'reinstall' when it is exactly the same: opkg 0.10 with libsolv considers it installed and does nothing
	without --force-reinstall (JAK on test receiver, 13.11; AJU, from path, 15.11)"""
	rez = []
	for n, v in sorted(neterminate.items()):
		s = feed.get(n)
		if s is None or P.compara_versiuni(s.get('version', ''), v) < 0:
			continue
		rez.append({'nume': n, 'titlu': P.nume_scurt(n) if n.startswith(P.PREFIX) else n, 'de_la': v,
			'la': s.get('version', ''), 'marime': P._int(s.get('size')), 'depends': s.get('depends', ''),
			'arhitectura': s.get('architecture', ''), 'reinstaleaza': P.compara_versiuni(s.get('version', ''), v) == 0})
	return rez


# ---------------------------------------------------------------- 0.7.8 (RPR8): "Repair image"
# Image package files deleted from disk (e.g., a plugin deleted manually from Plugins/Extensions: it is not a separate
# package, it comes in enigma2-hdsatelit, and opkg considers it installed and does not reinstall it) are restored by reinstalling
# their package from the signed feed, with the same version (--force-reinstall, via the reinstall path above). Only
# files and links in info/<package>.list that are missing are searched: opkg 0.10 does not keep sums for regular files
# (only for conffiles, which remain as the user set them). Custom plugin.py entries are also checked for Plugins
# definitions, without execution; the rest of the existing files do not have a content check.
# Excluded: folders, folders emptied at boot or user folders (DOSARE_FARA_REPARATIE), conffiles, boot links in
# /etc/rc*.d (stopped services remain stopped), a .pyc with a .py nearby (test packages delete it to run the patched
# .py), a file under a link to a removed stick (second part), and files that are still missing after a reinstall of the
# same version (FISIER_REPARA: the package itself deletes them; otherwise, it would reinstall on every search). Kernel,
# driver, and base library packages (TIPARE_IMAGINE_NOUA), and those with files in /boot or whose scripts write to boot
# partitions are skipped and logged. Packages installed by the user from other sources are not in the signed feed with
# the same version, so they are not touched. Before opkg, /etc files of reinstalled packages and files placed by an
# active test (DOSAR_PROBE/*/stare.json) are backed up, and after opkg, they are restored; missing .pyc files next to
# .py are deleted again. The repair is scheduled under "Repair image" (screen, web page, operation)
# update-repair of the assistant) and alone at any update that already has packages to install; a search without
# update remains "up to date".
FISIER_REPARA = '/etc/enigma2/hds-repara-imaginea.json'
DOSAR_OCROTITE = '/tmp/hds-repara-ocrotite'
DOSAR_PROBE = '/usr/lib/hds-proba'
# while opkg runs for a repair that reinstalls enigma2-hdsatelit with the same version: its preinst (PRB8, enigma2-hdsatelit.bb
# recipe) no longer removes tests, because it is not a new version (at a real update it removes them, as until now)
MEDIU_REPARA = 'HDS_REPARA_IMAGINEA'
DOSARE_FARA_REPARATIE = ('/tmp/', '/var/volatile/', '/run/', '/var/run/', '/var/lock/', '/var/cache/', '/var/log/',
	'/var/tmp/', '/media/', '/mnt/', '/home/', '/proc/', '/sys/', '/dev/', '/boot/')
_RC_PORNIRE = re.compile(r'^/etc/rc[0-6S]\.d/')
_NUME_PORNIRE = re.compile(r'^(u-?boot|.*bootlogo|.*-bootargs|.*-loader|.*-fastboot|.*-partitions|.*-dtb|.*devicetree|'
	r'.*-recovery|.*-initrd)')
_SCRIPT_PORNIRE = re.compile(r'mmcblk|/dev/mtd|/dev/block/|by-partlabel|by-name|flash_erase|nandwrite|flashcp|ofgwrite|'
	r'flash-kernel|/boot/')
_PLUGIN_DIN_CALE = re.compile(r'/Plugins/[^/]+/([^/]+)/')
MAX_CAI_REPARATIE = 30
MAX_NUME_REPARATIE = 6
TITLU_REPARA = N_('Repară imaginea')
TEXT_REPARA_NOTA = N_('Pune la loc fișierele imaginii care au fost șterse. Setările tale rămân cum sunt.')
TEXT_REPARA_CAUT = N_('Verific fișierele imaginii')
TEXT_REPARA_PUN = N_('Pun la loc fișierele lipsă')
TEXT_REPARA_INTREAGA = N_('Imaginea e întreagă.')
TEXT_REPARA_PUSE = N_('Am pus la loc: %s.')
TEXT_REPARA_NEPUSE = N_('Nu am putut pune la loc: %s.')
TEXT_REPARA_EXTERNE = N_('Fișiere lipsă ale extensiilor externe: %s.')
TEXT_REPARA_RESTURI = N_('Inventar rămas fără pachet instalat: %s.')
TEXT_REPARA_NECONCLUDENTA = N_('Verificarea imaginii nu este concludentă: %s.')


def _intrare_proprie(cale):
	"""Only own extension entries, neither __init__.py, nor external code."""
	return bool(re.match(r'^/usr/lib/enigma2/python/Plugins/(Extensions|SystemPlugins)/Hds[^/]+/plugin\.py[co]?$', cale))


def _octeti_inventar(f, cooperare):
	"""Reading is sliced; parse/compile/marshal remain indivisible native calls."""
	bucati = []
	while True:
		cooperare()
		bucata = f.read(65536)
		if not bucata:
			break
		bucati.append(bucata)
	cooperare()
	return b''.join(bucati)


def _pasi_inventar(elemente, cooperare):
	for element in elemente:
		if cooperare is not None:
			cooperare()
		yield element


def _intrare_utila(disc, cooperare=None):
	"""Verify Plugins definition without importing or executing the extension."""
	try:
		if cooperare is not None:
			cooperare()
		if disc.endswith('.py'):
			import ast
			with open(disc, 'rb') as f:
				sursa = f.read() if cooperare is None else _octeti_inventar(f, cooperare)
			# Internal-memory images (hds-nand-mica.py) replace the source with a short loader; the program is the .pyc
			# next to it. Judging the loader itself reported complete extensions as missing (H8.2H Plus canary, 22.12.2026).
			if len(sursa) < 1024 and b'open(__file__ + "c", "rb")' in sursa and b'exec(_hds_c, globals())' in sursa:
				return _intrare_utila(disc + 'c', cooperare)
			arbore = ast.parse(sursa, filename=disc)
			if cooperare is not None:
				cooperare()
			compile(arbore, disc, 'exec')
			# We do not accept a nested function within a class or another function.
			de_vazut = list(_pasi_inventar(arbore.body, cooperare))
			while de_vazut:
				if cooperare is not None:
					cooperare()
				nod = de_vazut.pop()
				if isinstance(nod, ast.FunctionDef) and nod.name == 'Plugins':
					return True
				if not isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
					for copil in _pasi_inventar(ast.iter_child_nodes(nod), cooperare):
						de_vazut.append(copil)
		else:
			import dis
			import importlib.util
			import marshal
			import types
			with open(disc, 'rb') as f:
				antet = f.read(16)
				if antet[:4] != importlib.util.MAGIC_NUMBER or len(antet) != 16 or int.from_bytes(antet[4:8], 'little') & ~3:
					return False
				cod = marshal.load(f) if cooperare is None else marshal.loads(_octeti_inventar(f, cooperare))
			if cooperare is not None:
				cooperare()
			return isinstance(cod, types.CodeType) and any(isinstance(c, types.CodeType) and c.co_name == 'Plugins'
				for c in _pasi_inventar(cod.co_consts, cooperare)) and any(i.opname == 'STORE_NAME' and i.argval == 'Plugins'
				for i in _pasi_inventar(dis.get_instructions(cod), cooperare))
	except (OSError, ValueError, SyntaxError, EOFError, TypeError):
		pass
	return False


def text_limite_reparatie(rep):
	"""Same diagnostic for TV and web, including after a partial repair."""
	lipsa = rep.get('lipsa') or {}
	externe = rep.get('externe') or []
	nepuse = [c for n in (rep.get('sarite') or []) + (rep.get('fara_feed') or []) if n not in externe
		for c in lipsa.get(n, [])]
	texte = [text_reparatie((), nepuse)] if nepuse else []
	if externe:
		texte.append(_t(TEXT_REPARA_EXTERNE) % nume_din_cai([c for n in externe for c in lipsa.get(n, [])]))
	if rep.get('resturi'):
		texte.append(_t(TEXT_REPARA_RESTURI) % ', '.join(sorted(rep['resturi'])))
	if rep.get('eroare'):
		texte.append(_t(TEXT_REPARA_NECONCLUDENTA) % rep['eroare'])
	return ' '.join(texte)


def _sub_legatura_rupta(cale, radacina='/', cooperare=None):
	"""True when a folder above the path is a link to something missing (second part stick, removed)."""
	oprire = os.path.abspath(radacina or '/')
	d = os.path.dirname(cale)
	while d and d != oprire and d != os.path.dirname(d):
		if cooperare is not None:
			cooperare()
		if os.path.islink(d) and not os.path.exists(d):
			return True
		d = os.path.dirname(d)
	return False


def _randuri_cu_pauze(f, cooperare):
	rez, rest = [], []
	while True:
		cooperare()
		bucata = f.read(65536)
		if not bucata:
			break
		for rand in bucata.splitlines(keepends=True):
			cooperare()
			if rand.endswith(('\n', '\r', '\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')):
				rez.append((''.join(rest) + rand).splitlines()[0])
				rest = []
			else:
				rest.append(rand)
	if rest:
		rez.append(''.join(rest))
	return rez


def _semn_inventar(cale, cooperare):
	"""Same opkg inventory identity, with a checkpoint at every block."""
	try:
		cooperare()
		with open(cale, 'rb') as f:
			meta = P._metadate_strofe(os.fstat(f.fileno()))
			digest = None
			for _ in range(2):
				f.seek(0)
				h = hashlib.sha256()
				while True:
					cooperare()
					bloc = f.read(65536)
					if not bloc:
						break
					h.update(bloc)
				curent = h.digest()
				if digest is not None and digest != curent:
					raise P._InventarSchimbat()
				digest = curent
			if meta != P._metadate_strofe(os.fstat(f.fileno())):
				raise P._InventarSchimbat()
		if meta[:2] != P._metadate_strofe(os.stat(cale))[:2]:
			raise P._InventarSchimbat()
		return meta + (digest,)
	except FileNotFoundError:
		return None


def _lista_stabila_inventar(cale, cooperare):
	# We do not modify the package manager cache or locks. The local
	# snapshot has the same content checks, generation, and three retries.
	import io
	generatie = P._generatie_strofe
	for _ in range(3):
		try:
			inainte = _semn_inventar(cale, cooperare)
			if inainte is None:
				return []
			if generatie != P._generatie_strofe:
				raise OSError()
			try:
				with open(cale, 'rb') as f:
					octeti = _octeti_inventar(f, cooperare)
			except FileNotFoundError:
				continue
			if hashlib.sha256(octeti).digest() != inainte[-1]:
				continue
			text = octeti.decode('utf-8', errors='surrogateescape').replace('\r\n', '\n').replace('\r', '\n')
			del octeti
			rez = _randuri_cu_pauze(io.StringIO(text), cooperare)
			if generatie != P._generatie_strofe:
				raise OSError()
			if inainte == _semn_inventar(cale, cooperare):
				if generatie != P._generatie_strofe:
					raise OSError()
				return rez
		except P._InventarSchimbat:
			continue
	raise OSError()


def _randuri_info(radacina, conf, nume, fel, cooperare=None):
	cale = os.path.join(_cale(radacina, conf.info_dir), '%s.%s' % (nume, fel))
	if cooperare is None:
		return P._randuri(cale)
	try:
		cooperare()
		if fel == 'list' and hasattr(P, 'randuri_lista'):
			return _lista_stabila_inventar(cale, cooperare)
		with open(cale, 'r', encoding='utf-8', errors='replace') as f:
			return _randuri_cu_pauze(f, cooperare)
	except OSError:
		return []


def fisiere_lipsa(radacina, conf, nume, ignorate=(), cooperare=None):
	"""Files and links of the installed package `nume` (info/<name>.list) that are missing from disk, excluding those not included
	in the repair (see above) and excluding `ignorate`."""
	lista = os.path.join(conf.info_dir, nume + '.list')
	# One snapshot per call; no full re-read just to verify existence.
	randuri = _randuri_info(radacina, conf, nume, 'list', cooperare)
	if nume == 'enigma2-hdsatelit' and not randuri:
		# Without the program inventory, we cannot declare the image complete.
		return [lista]
	conffiles = set()
	for r in _randuri_info(radacina, conf, nume, 'conffiles', cooperare):
		if cooperare is not None:
			cooperare()
		if r.strip():
			conffiles.add(r.split()[0])
	try:
		from Components.HdsPluginPolicy import ignoredPaths
	except ImportError:
		from HdsPluginPolicy import ignoredPaths
	if cooperare is not None:
		cooperare()
	ignored_prefixes = ignoredPaths(radacina)
	if cooperare is not None:
		cooperare()
	utila = _intrare_utila if cooperare is None else lambda disc: _intrare_utila(disc, cooperare)
	legatura_rupta = _sub_legatura_rupta if cooperare is None else lambda disc, rad: _sub_legatura_rupta(disc, rad, cooperare)
	# DHB0412A: on DM500HD variant B, the .py source is intentionally missing (only .pyc, so the system fits in internal memory); the
	# adjacent .pyc is the program, and a reinstall from the feed would fill the writable layer.
	fara_py = este_nand_mica(radacina)
	rez = []
	vazute = set()
	intrari = set()
	if nume in ('enigma2-plugin-extensions-hdsfisiere', 'enigma2-plugin-extensions-hdscutlisteditor'):
		intrari.add('/usr/lib/enigma2/python/Plugins/Extensions/%s/plugin.py' %
			('HdsFisiere' if nume.endswith('-hdsfisiere') else 'HdsCutListEditor'))
	for r in randuri:
		if cooperare is not None:
			cooperare()
		parti = r.split('\t')
		cale = parti[0].strip()
		mod = parti[1].strip() if len(parti) > 1 else ''
		if '/Hds' in cale:
			m = re.match(r'^(/usr/lib/enigma2/python/Plugins/(?:Extensions|SystemPlugins)/Hds[^/]+)(?:/|$)', cale)
			if m:
				intrari.add(m.group(1) + '/plugin.py')
		proprie = '/Hds' in cale and _intrare_proprie(cale)
		if not cale.startswith('/') or mod.startswith('04') or cale in conffiles or (cale in ignorate and not proprie) or cale.startswith(ignored_prefixes):
			continue
		if cale.startswith(DOSARE_FARA_REPARATIE) or _RC_PORNIRE.match(cale) or '/__pycache__/' in cale:
			continue
		# Optional translation sources removed by disk cleanup do not require a package reinstall.
		if cale.endswith('.po') and re.fullmatch(
				r'/usr/lib/enigma2/python/Plugins/(?:Extensions|SystemPlugins)/[^/]+/locale/'
				r'(?!en)[a-z]{2}(?:[_-][A-Za-z]{2})?(?:/LC_MESSAGES/[^/]+)?\.po', cale):
			continue
		disc = _cale(radacina, cale)
		if proprie and cale.endswith(('.pyc', '.pyo')) and os.path.exists(disc[:-1]):
			if not utila(disc[:-1]) and cale[:-1] not in vazute:
				rez.append(cale[:-1])
				vazute.add(cale[:-1])
			continue
		if os.path.lexists(disc):
			# Existing source takes precedence. An old .pyc does not save an emptied source.
			if proprie and (cale.endswith('.py') or not os.path.exists(disc[:-1])) and not utila(disc) and cale not in vazute:
				rez.append(cale)
				vazute.add(cale)
			continue
		if proprie and cale.endswith('.py') and any(utila(disc + c) for c in ('c', 'o')):
			continue
		if cale.endswith(('.pyc', '.pyo')) and os.path.lexists(disc[:-1]):
			continue
		if fara_py and cale.endswith('.py') and os.path.lexists(disc + 'c'):
			continue
		if legatura_rupta(disc, radacina):
			continue
		rez.append(cale)
		vazute.add(cale)
	for cale in sorted(intrari):
		if cooperare is not None:
			cooperare()
		if cale in conffiles or cale.startswith(ignored_prefixes):
			continue
		disc = _cale(radacina, cale)
		if legatura_rupta(disc, radacina):
			continue
		buna = utila(disc) if os.path.exists(disc) else any(utila(disc + c) for c in ('c', 'o'))
		if not buna and not any(c in vazute for c in (cale, cale + 'c', cale + 'o')):
			rez.append(cale)
			vazute.add(cale)
	if not rez and nume.startswith(('enigma2-plugin-extensions-hds', 'enigma2-plugin-systemplugins-hds')) and not randuri:
		rez.append(lista)
	return rez


def pachet_de_pornire(radacina, conf, nume):
	"""True when the package relates to receiver boot (kernel, bootloader, logo, partitions), has files in /boot, or
	one of its scripts writes to boot partitions: repair does not reinstall it."""
	if _NUME_PORNIRE.match(nume) or motiv_imagine_noua(nume) == 'nucleu':
		return True
	for r in _randuri_info(radacina, conf, nume, 'list'):
		if r.startswith('/boot/'):
			return True
	for fel in ('preinst', 'postinst', 'prerm', 'postrm'):
		if any(_SCRIPT_PORNIRE.search(r) for r in _randuri_info(radacina, conf, nume, fel)):
			return True
	return False


def citeste_reparatia(radacina='/'):
	"""FISIER_REPARA: {'ignored': {name: {'version', 'paths'}}, 'last': {'when', 'put', 'not_put'}}"""
	try:
		with open(_cale(radacina, FISIER_REPARA), 'r', encoding='utf-8') as f:
			d = json.load(f)
	except (IOError, OSError, ValueError):
		d = {}
	if not isinstance(d, dict):
		d = {}
	if not isinstance(d.get('ignorate'), dict):
		d['ignorate'] = {}
	return d


def scrie_reparatia(d, radacina='/'):
	cale = _cale(radacina, FISIER_REPARA)
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + '.nou', 'w', encoding='utf-8') as f:
			json.dump(d, f, ensure_ascii=False, sort_keys=True)
		os.replace(cale + '.nou', cale)
	except (IOError, OSError) as e:
		print('[HdsActualizari] reparatia: %s' % e)


def reparatia(radacina, conf, feed, inst, stare, in_plan=(), toate=False, ignorate=None):
	"""Installed packages with missing files (fisiere_lipsa) -> {'plan': reinstallation entries (like planul_reinstalarii,
	'reinstall'), 'update': [name] (already in the update plan, with another version: only it restores them), 'missing':
	{name: [paths]}, 'skipped': [name] (boot, kernel, drivers, base libraries), 'fara_feed': [name] (signed feed
	does not have them with the same version)}. It searches in packages that the signed feed has with the installed
	version (and in stare.json, with their architecture) and in those from `in_plan`; all=True (Repair image):
	in all installed packages, to report what cannot be restored."""
	if ignorate is None:
		ignorate = citeste_reparatia(radacina)['ignorate']
	rez = {'plan': [], 'actualizare': [], 'lipsa': {}, 'sarite': [], 'fara_feed': [], 'externe': [], 'resturi': {}}
	if toate and getattr(conf, 'status_file', None):
		# .list is not proof of installation. Remnants are reported, without implicit reinstall.
		try:
			stari = {s.get('package'): s.get('status', '') for s in P.citeste_strofe(_cale(radacina, conf.status_file))}
			for f in os.listdir(_cale(radacina, conf.info_dir)):
				if f.endswith('.list') and f[:-5] not in inst:
					rez['resturi'][f[:-5]] = stari.get(f[:-5], 'lipsa')
		except (OSError, IOError, AttributeError) as e:
			rez['eroare'] = curata(e)
	for n, v in sorted(inst.items()):
		if n in in_plan:
			lipsa = [] if motiv_imagine_noua(n) else fisiere_lipsa(radacina, conf, n)
			if lipsa:
				rez['lipsa'][n] = lipsa
				rez['actualizare'].append(n)
			continue
		s = feed.get(n)
		din_feed = s is not None and s.get('version') == v and \
			(pachet_din_stare(stare, n, s.get('architecture')) or {}).get('versiune') == v
		if not din_feed and not toate:
			continue
		ign = ignorate.get(n) if isinstance(ignorate.get(n), dict) else {}
		lipsa = fisiere_lipsa(radacina, conf, n, ign.get('cai') or () if ign.get('versiune') == v else ())
		if not lipsa:
			continue
		rez['lipsa'][n] = lipsa
		if motiv_imagine_noua(n) or pachet_de_pornire(radacina, conf, n):
			rez['sarite'].append(n)
		elif not din_feed:
			rez['fara_feed'].append(n)
			if n.startswith('enigma2-plugin-') and not n.startswith(('enigma2-plugin-extensions-hds', 'enigma2-plugin-systemplugins-hds')):
				rez['externe'].append(n)
		else:
			rez['plan'].append({'nume': n, 'titlu': P.nume_scurt(n) if n.startswith(P.PREFIX) else n, 'de_la': v,
				'la': v, 'marime': P._int(s.get('size')), 'depends': s.get('depends', ''),
				'arhitectura': s.get('architecture', ''), 'reinstaleaza': True})
	return rez


def nume_din_cai(cai, cu_fisierul=()):
	"""What the user sees from the restored files: plugin name (Plugins/<type>/<Name>/...) or filename, without
	duplicates, at most MAX_NUME_REPARATIE and "(+N)" for the rest; for plugins from `cu_fisierul`, the filename."""
	nume = []
	for c in cai:
		m = _PLUGIN_DIN_CALE.search(c)
		n = m.group(1) if m and m.group(1) not in cu_fisierul else os.path.basename(c)
		if n and n not in nume:
			nume.append(n)
	text = ', '.join(nume[:MAX_NUME_REPARATIE])
	if len(nume) > MAX_NUME_REPARATIE:
		text += ' (+%d)' % (len(nume) - MAX_NUME_REPARATIE)
	return text


def text_reparatie(puse, nepuse=()):
	""""Replaced: PicturePlayer, MediaScanner." (and what could not be), translated; '' when nothing."""
	texte = []
	if puse:
		texte.append(_t(TEXT_REPARA_PUSE) % nume_din_cai(puse))
	if nepuse:
		# a plugin replaced only in part: what is still missing is reported by file.
		pluginuri = set(m.group(1) for m in (_PLUGIN_DIN_CALE.search(c) for c in puse) if m)
		texte.append(_t(TEXT_REPARA_NEPUSE) % nume_din_cai(nepuse, pluginuri))
	return ' '.join(texte)


def copiaza_ocrotite(radacina, conf, pachete, dosar=None):
	"""Before reinstallation of `pachete` packages: copies of their files in /etc and their files placed by an active
	probe -> {'copies': [(path, copy)], 'pyc': [.pyc missing next to .py], 'probes': [(stare.json, its text,
	[(target, nou_sha256)])] of active probes}."""
	dosar = dosar or _cale(radacina, DOSAR_OCROTITE)
	shutil.rmtree(dosar, ignore_errors=True)
	ale_probelor = set()
	probe = []
	for st in sorted(_glob_stari_probe(radacina)):
		try:
			with open(st, 'r', encoding='utf-8') as f:
				text = f.read()
			s = json.loads(text)
		except (IOError, OSError, ValueError):
			continue
		if isinstance(s, dict) and s.get('activa'):
			tinte = [(x['tinta'], x.get('nou_sha256') or '') for x in s.get('fisiere') or []
				if isinstance(x, dict) and x.get('tinta')]
			ale_probelor.update(c for c, _h in tinte)
			probe.append((st, text, tinte))
	rez = {'copii': [], 'pyc': [], 'probe': probe}
	for n in pachete:
		for r in _randuri_info(radacina, conf, n, 'list'):
			parti = r.split('\t')
			cale = parti[0].strip()
			if not cale.startswith('/') or (len(parti) > 1 and parti[1].strip().startswith('04')):
				continue
			disc = _cale(radacina, cale)
			if cale.endswith('.pyc') and not os.path.lexists(disc) and os.path.lexists(disc[:-1]):
				rez['pyc'].append(disc)
				continue
			if not (cale.startswith('/etc/') or cale in ale_probelor):
				continue
			if os.path.islink(disc) or not os.path.isfile(disc):
				continue
			copie = os.path.join(dosar, cale.lstrip('/'))
			try:
				os.makedirs(os.path.dirname(copie), exist_ok=True)
				shutil.copy2(disc, copie)
				rez['copii'].append((disc, copie))
			except (IOError, OSError) as e:
				print('[HdsActualizari] copia %s: %s' % (cale, e))
	return rez


def _glob_stari_probe(radacina):
	dosar = _cale(radacina, DOSAR_PROBE)
	try:
		return [os.path.join(dosar, d, 'stare.json') for d in os.listdir(dosar)
			if os.path.isfile(os.path.join(dosar, d, 'stare.json'))]
	except OSError:
		return []


def _la_fel(a, b):
	try:
		if os.path.getsize(a) != os.path.getsize(b):
			return False
		with open(a, 'rb') as fa, open(b, 'rb') as fb:
			return fa.read() == fb.read()
	except (IOError, OSError):
		return False


def pune_inapoi_ocrotite(ocrotite, radacina='/'):
	"""After opkg: files copied by copiaza_ocrotite put back, when opkg changed them; missing .pyc files deleted
	again -> how many files were restored."""
	puse = 0
	for disc, copie in (ocrotite or {}).get('copii') or []:
		if _la_fel(disc, copie):
			continue
		try:
			shutil.copy2(copie, disc)
			puse += 1
		except (IOError, OSError) as e:
			print('[HdsActualizari] punerea inapoi %s: %s' % (disc, e))
	for pyc in (ocrotite or {}).get('pyc') or []:
		try:
			os.unlink(pyc)
		except OSError:
			pass
	# The guard of a still-running probe (test packages in tools/proba_receptor, paza.py) monitors, while opkg runs, all
	# its changed files and sets its status to "restored / replaced-by-other-version", without touching the files;
	# when they are again the probe's (restored above), the previous status is written back.
	for st, text, tinte in (ocrotite or {}).get('probe') or []:
		try:
			with open(st, 'r', encoding='utf-8') as f:
				s = json.load(f)
			if s.get('activa') or s.get('motiv') != 'inlocuit-de-alta-versiune' or not tinte:
				continue
			if all(h and _sha256_simplu(_cale(radacina, c)) == h for c, h in tinte):
				with open(st + '.nou', 'w', encoding='utf-8') as f:
					f.write(text)
				os.replace(st + '.nou', st)
				print('[HdsActualizari] starea probei pusa la loc: %s' % st)
		except (IOError, OSError, ValueError, AttributeError) as e:
			print('[HdsActualizari] starea probei %s: %s' % (st, e))
	shutil.rmtree(_cale(radacina, DOSAR_OCROTITE), ignore_errors=True)
	return puse


def _sha256_simplu(cale):
	try:
		h = hashlib.sha256()
		with open(cale, 'rb') as f:
			for bucata in iter(lambda: f.read(1024 * 1024), b''):
				h.update(bucata)
		return h.hexdigest()
	except (IOError, OSError):
		return ''


def verifica_reparatia(radacina, conf, lipsa_inainte, inst):
	"""After reinstallation: what was restored and what is still missing, from repaired packages (lipsa_inainte = {name: [paths]},
	at most MAX_CAI_REPARATIE per package); everything still missing after reinstallation of the same version goes into FISIER_REPARA
	(it is no longer reinstalled for it), and the result in 'last' (web page shows it even after interface restart) -> (restored,
	not_restored)."""
	d = citeste_reparatia(radacina)
	puse, nepuse = [], []
	for n, inainte in sorted((lipsa_inainte or {}).items()):
		vechi = d['ignorate'].get(n) if isinstance(d['ignorate'].get(n), dict) else {}
		stiute = set(vechi.get('cai') or ()) if vechi.get('versiune') == inst.get(n) else set()
		acum = fisiere_lipsa(radacina, conf, n)
		multime = set(acum)
		puse.extend(c for c in inainte if c not in multime)
		nepuse.extend(c for c in acum if c not in stiute or _intrare_proprie(c))
		if acum and inst.get(n):
			# A mandatory own entry does not become healthy by memorizing a failure.
			d['ignorate'][n] = {'versiune': inst[n], 'cai': sorted(c for c in multime if not _intrare_proprie(c))}
		else:
			d['ignorate'].pop(n, None)
	d['ultima'] = {'cand': int(time.time()), 'puse': puse[:MAX_CAI_REPARATIE * 4], 'nepuse': nepuse[:MAX_CAI_REPARATIE * 4]}
	scrie_reparatia(d, radacina)
	return puse, nepuse


def rezultat_din_liste(radacina, surse, stare, conf=None, repara=False):
	"""Plan and verdict of the search from feed source lists downloaded by `opkg update` (verified beforehand against signed
	stare.json), against installed packages and names given by Provides. Without enigma2-hdsatelit installed in status (a
	status broken by a hard reboot right after opkg, an installation stopped halfway), the plan would come out empty and the
	search would say "up to date" on the old version (09.11.2026, darog69, Ustym): then the search is an error with the
	stated reason, not "up to date". From 0.7.5 (JAK): image packages left halfway in status (and enigma2-hdsatelit) enter
	the plan as reinstall, when the signed feed has them; the error remains only when the status lacks the main package
	or the feed cannot put it back. From 0.7.8 (RPR8): packages with deleted files (repair) enter the plan as reinstall
	when repair=True (Repair image) or when the plan already has an update to install; with repair=True and an update that
	cannot be installed from the menu, the plan has only the repair (same versions, already installed)."""
	conf = conf or P.citeste_configurarea(radacina)
	principal, marime = stare_pachet_principal(radacina, conf)
	feed = pachete_din_feed(radacina, surse, conf)
	reinstalare = planul_reinstalarii(feed, neterminate_imagine(radacina, conf))
	if principal == 'lipsa' and marime >= 0:
		# COR2412A (CAN2212A on a receiver, 24.12.2026): a power cut tore the list of opkg (159 packages of 891) before a copy of it was
		# kept. "Cannot verify the installed version" left the user nowhere; the way out is the one for a list with 300 packages missing.
		rez = rezultat_cautare(stare, imaginea(radacina, conf), [], (), baza_feed=surse[0][3] if surse else None)
		rez.update(stare=IMAGINE_NOUA, punte=False, poate_instala=False, motive=['biblioteci'], texte_motive=[TEXT_MOTIV['biblioteci']],
			lista_rupta=True, status='%s, status %d octeti' % (principal, marime))
		return rez
	if principal != 'instalat' and PACHET_PRINCIPAL not in [x['nume'] for x in reinstalare]:
		return {'stare': EROARE, 'eroare': _t(TEXT_STATUS_STRICAT), 'status': '%s, status %d octeti' % (principal, marime)}
	inst = instalate(radacina, conf)
	furn = furnizate(radacina, conf)
	feed, conflicte = pluginuri_in_conflict(feed, inst, radacina, conf, furn)
	reinstalare = [p for p in reinstalare if p['nume'] not in conflicte]
	# 0.7.7 (DRV): board driver is not in lists (old code must not see it), but in signed stare.json.
	plan = planul(feed, inst, lambda n: P.softcam_al_nostru(n, radacina, conf)) + reinstalare
	in_plan = set(x['nume'] for x in plan)
	plan += [x for x in planul_driverelor(stare, inst, conf.arhitecturi, radacina) if x['nume'] not in in_plan]
	# RPA0612A (AS572): a new version of a held package (opkg hold flag) does not enter the plan, like in opkg upgrade; without
	# anything else, the search says "up to date". Reinstalling the same version (package left halfway) remains.
	tinute = pachete_tinute(radacina, conf)
	sarite_tinute = sorted(x['nume'] for x in plan if x['nume'] in tinute and x['nume'] not in
		set(r['nume'] for r in reinstalare))
	if sarite_tinute:
		print('[HdsActualizari] pachete tinute (opkg flag hold), sarite din actualizare: %s' % ', '.join(sarite_tinute))
		plan = [x for x in plan if x['nume'] not in sarite_tinute]
	plan = sorted(plan, key=lambda x: x['nume'])
	if repara:
		# Even an update found during repair cannot write to boot.
		plan = [p for p in plan if not pachet_de_pornire(radacina, conf, p['nume'])]
	img = imaginea(radacina, conf)
	# 0.7.9 (UNF9): base from source addresses (of the unique feed, after transition), for verdict.
	bf = surse[0][3] if surse else None
	rez = rezultat_cautare(stare, img, plan, dependinte_lipsa(plan, inst, feed, furn), baza_feed=bf)
	if reinstalare:
		rez['reinstalare'] = [x['nume'] for x in reinstalare]
	if sarite_tinute:
		rez['tinute'] = sarite_tinute
	try:
		rep = reparatia(radacina, conf, feed, inst, stare, set(x['nume'] for x in plan), toate=repara)
		rep['plan'] = [p for p in rep['plan'] if p['nume'] not in conflicte]
		rep['actualizare'] = [n for n in rep['actualizare'] if n not in conflicte]
	except Exception as e:
		print('[HdsActualizari] reparatia: %s' % e)
		rep = {'plan': [], 'actualizare': [], 'lipsa': {}, 'sarite': [], 'fara_feed': [], 'eroare': curata(e)}
	actualizare = rez['stare'] == DISPONIBILA and rez['poate_instala']
	# "all": update and repair in the same installation (automatic step for any update; for Repair image only when a
	# package with missing files has a different version in the feed, so only the update puts it back); "repair":
	# only reinstalls with the same version (Repair image does not bring other new packages, e.g., a library held
	# by the user at a different
	# version) repair='all' (repair-update assistant operation) and an update left halfway (reinstall): full
	# plan, as before RPR8, plus repair.
	tot = repara == 'tot' or bool(rez.get('reinstalare'))
	if repara:
		mod = 'tot' if actualizare and (tot or rep['actualizare']) else ('reparatia' if rep['plan'] else None)
		if not actualizare:
			rep['fara_feed'] = rep['fara_feed'] + rep['actualizare']
			rep['actualizare'] = []
	else:
		mod = 'tot' if actualizare and (rep['plan'] or rep['actualizare']) else None
	if mod == 'tot':
		plan_tot = sorted(plan + rep['plan'], key=lambda x: x['nume'])
		nou = rezultat_cautare(stare, img, plan_tot, dependinte_lipsa(plan_tot, inst, feed, furn), baza_feed=bf)
		if rep['plan'] and not (nou['stare'] == DISPONIBILA and nou['poate_instala']):
			# repair is not allowed to stop an update that could be installed: the update remains alone.
			print('[HdsActualizari] reparatia nu intra in actualizare: %s' % ', '.join(x['nume'] for x in rep['plan']))
			nou = rez
			rep['fara_feed'] = rep['fara_feed'] + [x['nume'] for x in rep['plan']]
			rep['plan'] = []
	elif mod == 'reparatia':
		# repair only: same versions, already installed, so the update verdict (new image, different base) does
		# not stop it; kernel and boot packages are not in it.
		nou = rezultat_cautare(stare, img, rep['plan'], (), baza_feed=bf)
		nou.update(stare=DISPONIBILA, motive=[], texte_motive=[], detalii=[], repornire_receptor=False,
			poate_instala=not nou['nepotrivite'])
	if mod:
		for cheie in ('reinstalare', 'tinute'):
			if cheie in rez:
				nou[cheie] = rez[cheie]
		rez = nou
	if rep['lipsa'] or rep.get('eroare') or rep.get('resturi'):
		puse = [x['nume'] for x in rep['plan']] + (rep['actualizare'] if mod == 'tot' else []) if mod else []
		rez['reparatie'] = {'pachete': sorted(puse), 'reinstalate': [x['nume'] for x in rep['plan']] if mod else [],
			'lipsa': dict((n, c[:MAX_CAI_REPARATIE]) for n, c in rep['lipsa'].items()),
			'numar': sum(len(c) for c in rep['lipsa'].values()), 'sarite': rep['sarite'], 'fara_feed': rep['fara_feed'],
			'eroare': rep.get('eroare', ''), 'externe': rep.get('externe', []), 'resturi': rep.get('resturi', {})}
	# Snapshot calculated in the background. We do not re-read opkg status on the interface thread for notification.
	rez['_anunt_important_date'] = date_anunt_important(stare, img, bf)
	if conflicte:
		rez['conflicte_pluginuri'] = conflicte
	return rez


def pachet_din_stare(stare, nume, arhitectura=None):
	"""Package entry `nume` from stare.json ("packages"). A base feed is shared by multiple machines (V10, SF8008 and MINI), so
	the same name can be there on two architectures: only the entry for the given architecture (of the stanza in the receiver
	lists) is taken; without architecture, only when the name appears once. An entry without an "architecture" field (old
	format) is taken only when it is the only one with that name; one with another architecture, never. None when it is missing or
	cannot be chosen."""
	gasite = [p for p in (stare or {}).get('pachete') or [] if isinstance(p, dict) and p.get('nume') == nume]
	if arhitectura:
		ale_ei = [p for p in gasite if p.get('arhitectura') == arhitectura]
		if not ale_ei and len(gasite) == 1 and not gasite[0].get('arhitectura'):
			ale_ei = gasite
		gasite = ale_ei
	return gasite[0] if len(gasite) == 1 else None


def rezultat_cautare(stare, img, plan, lipsa, cand=None, baza_feed=None):
	"""Result of a successful search, as shown on the screen and web page."""
	v = verdict(stare, img['baza'], plan, lipsa, baza_feed, img.get('arhitecturi'), img.get('pachete_nfi'),
		img.get('motiv_nfi', 'nfi'))
	# ZGO9 (0.8.0): version for the receiver architecture; a model left out does not see the number and news of
	# the others' version.
	v_rec = versiunea_receptorului(stare, img.get('arhitecturi'))
	pe_dinafara = P.compara_versiuni(v_rec, versiunea_starii(stare)) < 0
	istoric = versiuni_stare(stare)
	instalata = img.get('versiune')
	# An exhausted bridge feed cannot deliver updates for the next base.
	# Preserve package upgrades and explicit reasons for a clean install.
	# PUB2112A: a receiver that left the bridge for the feed of the new line gets its updates there: up to date is up to date.
	punte = not plan and not v['imagine_noua'] and _pe_punte(img) and linia(baza_feed or img['baza']) == linia(img['baza'])
	if v['imagine_noua'] or punte:
		cod = IMAGINE_NOUA
	elif plan:
		cod = DISPONIBILA
	else:
		cod = LA_ZI
	pachete = [{'nume': x['nume'], 'titlu': x['titlu'], 'de_la': x['de_la'], 'la': x['la'], 'marime': x['marime'],
		'de_la_scurt': versiune_scurta(x['de_la']), 'la_scurt': versiune_scurta(x['la']),
		'arhitectura': x.get('arhitectura') or '', 'reinstaleaza': bool(x.get('reinstaleaza')),
		'driver_placii': bool(x.get('driver_placii'))} for x in plan]
	# The plan must be the actual update from stare.json (name, architecture, and version): otherwise lists and
	# stare.json come from different publications; tuner driver, from "drivere_placii" (0.7.7, DRV).
	nepotrivite = [x['nume'] for x in plan
		if ((driver_din_stare(stare, x['nume'], x.get('arhitectura')) if x.get('driver_placii') else
			pachet_din_stare(stare, x['nume'], x.get('arhitectura'))) or {}).get('versiune') != x['la']]
	r = {
		'stare': cod,
		'punte': punte,
		'server': {'baza': stare.get('baza'), 'actualizare': stare.get('actualizare'),
			'versiune': v_rec,
			'data': '' if pe_dinafara else stare.get('data') or '', 'ce_e_nou': [] if pe_dinafara else list(stare.get('ce_e_nou') or []),
			'ce_e_nou_limba': stare.get('ce_e_nou_limba') or 'ro',
			'ce_e_nou_traduse': {} if pe_dinafara else _traduceri_rezerva(stare, istoric, instalata),
			# Keep the versions selected before installation for subsequent redraws.
			'versiuni': _versiuni_dupa(istoric, instalata, v_rec) if istoric is not None else None,
			'imagine_recomandata': stare.get('imagine_recomandata') or ''},
		'pachete': pachete,
		'marime': sum(x['marime'] for x in plan),
		'motive': v['motive'],
		'texte_motive': [TEXT_MOTIV.get(m, TEXT_MOTIV['alt-motiv']) for m in v['motive']],
		'detalii': v['detalii'],
		'poate_instala': v['poate_instala'] and not nepotrivite,
		'nepotrivite': nepotrivite,
		'cautat_la': int(cand or time.time()),
		'repornire_receptor': any(x.get('driver_placii') for x in plan),
	}
	r['server']['aceeasi_versiune'] = bool(plan) and v_rec == img.get('versiune')
	# A regular library update must not use the board driver download path.
	if any(_schimba_biblioteca_audio(x) for x in plan):
		r['repornire_receptor'] = True
		r['nota_dolby'] = _t(TEXT_DOLBY_REPORNIRE)
	return r


# ---------------------------------------------------------------- signature: lists and packages

def _sha256_fisier(cale):
	"""(sha256, size) of a file; a list kept compressed by opkg (.gz) is counted decompressed."""
	h = hashlib.sha256()
	n = 0
	if cale.endswith('.gz'):
		import gzip
		f = gzip.open(cale, 'rb')
	else:
		f = open(cale, 'rb')
	with f:
		while True:
			bucata = f.read(1 << 16)
			if not bucata:
				break
			h.update(bucata)
			n += len(bucata)
	return h.hexdigest(), n


def _lista(dosar, nume):
	"""path of the downloaded list of a source (and .gz, when opkg has compress_list_files), None when missing."""
	for cale in (os.path.join(dosar, nume), os.path.join(dosar, nume + '.gz')):
		if os.path.isfile(cale):
			return cale
	return None


def verifica_listele(radacina, surse, stare, conf=None):
	"""Feed source lists downloaded by `opkg update` (Packages, byte by byte) against "indexes" from signed stare.json:
	list of errors (empty = good). A stare.json without indexes or a source without a list or signed index is an
	error: nothing unsigned enters the plan."""
	conf = conf or P.citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	indexuri = stare.get('indexuri') if isinstance(stare, dict) else None
	if not isinstance(indexuri, dict):
		return ['stare.json nu are indexurile semnate ale listelor']
	g = []
	for nume, _adresa, arh, _baza in surse:
		x = indexuri.get(arh)
		cale = _lista(dosar, nume)
		if not isinstance(x, dict) or cale is None:
			g.append('lista %s nu are index semnat' % arh)
			continue
		try:
			bun = _sha256_fisier(cale) == (x.get('sha256'), x.get('marime'))
		except (IOError, OSError, EOFError, ValueError):
			bun = False
		if not bun:
			g.append('lista pachetelor %s nu e cea semnata' % arh)
	return g


def sterge_listele(radacina, surse, conf=None):
	"""Delete downloaded lists of given sources (and .gz): their packages are no longer seen in opkg."""
	conf = conf or P.citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	for nume, _a, _arh, _b in surse:
		for cale in (os.path.join(dosar, nume), os.path.join(dosar, nume + '.gz')):
			try:
				os.remove(cale)
			except OSError:
				pass


def _amprente_tinute(radacina):
	"""fingerprints from the last signed stare.json remembered ({channel, base, indexes}), {} when missing."""
	try:
		with open(_cale(radacina, INDEXURI_SEMNATE), 'r', encoding='utf-8') as f:
			tinute = json.load(f)
	except (IOError, OSError, ValueError):
		return {}
	return tinute if isinstance(tinute, dict) else {}


def pastreaza_listele(radacina='/', conf=None):
	"""Just before opkg update: copy of the downloaded lists of the HD Satelit feed sources (as opkg keeps them, and
	.gz), in DOSAR_LISTE_VECHI, so a republication caught mid-download does not leave Extensions without our
	packages. A copy is restored only if it is indeed the one from a signed stare.json (pune_la_loc_sau_sterge); a source
	without a list now keeps its previous copy. Returns the copied names."""
	try:
		conf = conf or P.citeste_configurarea(radacina)
		dosar = _cale(radacina, conf.lists_dir)
		tinta = _cale(radacina, DOSAR_LISTE_VECHI)
		surse = [s for lista in surse_feed(radacina, conf).values() for s in lista]
	except Exception as e:
		print('[HdsActualizari] copia listelor: %s' % e)
		return []
	copiate = []
	for nume, _a, _arh, _b in surse:
		cale = _lista(dosar, nume)
		if cale is None or os.path.islink(cale):
			continue
		try:
			if not os.path.isdir(tinta):
				os.makedirs(tinta, 0o700)
			copie = os.path.join(tinta, os.path.basename(cale))
			shutil.copyfile(cale, copie + '.nou')
			os.replace(copie + '.nou', copie)
			# one copy per source: the simple one or the .gz one, as opkg keeps it now.
			alta = copie[:-3] if copie.endswith('.gz') else copie + '.gz'
			if os.path.isfile(alta):
				os.remove(alta)
			copiate.append(nume)
		except (IOError, OSError) as e:
			print('[HdsActualizari] copia listei %s: %s' % (nume, e))
	return copiate


def _pune_copia_la_loc(radacina, dosar, nume, arh, stari):
	"""Old copy of list `nume` (pastreaza_listele) in place of the downloaded one, only if sha256 and its size are the
	`arh` index from one of the `stari` (signed stare.json or remembered fingerprints, each {'indexes': ...}). True when
	it restored it."""
	copie = _lista(_cale(radacina, DOSAR_LISTE_VECHI), nume)
	if copie is None:
		return False
	try:
		amprenta = _sha256_fisier(copie)
	except (IOError, OSError, EOFError, ValueError):
		return False
	semnata = False
	for s in stari:
		ix = s.get('indexuri') if isinstance(s, dict) else None
		x = ix.get(arh) if isinstance(ix, dict) else None
		if isinstance(x, dict) and amprenta == (x.get('sha256'), x.get('marime')):
			semnata = True
			break
	if not semnata:
		return False
	tinta = os.path.join(dosar, os.path.basename(copie))
	try:
		shutil.copyfile(copie, tinta + '.vechi')
		for cale in (os.path.join(dosar, nume), os.path.join(dosar, nume + '.gz')):
			if cale != tinta and os.path.lexists(cale):
				os.remove(cale)
		os.replace(tinta + '.vechi', tinta)
	except (IOError, OSError) as e:
		print('[HdsActualizari] lista %s nu s-a putut pune la loc: %s' % (nume, e))
		return False
	return True


def pune_la_loc_sau_sterge(radacina, surse, stari, conf=None):
	"""Mismatched lists of `surse` ([(name, address, arch, base)]): the old signed copy is restored
	(_restore_copy, with `stari`), otherwise the list is deleted (sterge_listele). Returns (deleted, puse_la_loc)."""
	conf = conf or P.citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	stari = [s for s in stari if isinstance(s, dict)]
	sterse, puse = [], []
	for nume, a, arh, baza in surse:
		if _pune_copia_la_loc(radacina, dosar, nume, arh, stari):
			puse.append(nume)
		else:
			sterge_listele(radacina, [(nume, a, arh, baza)], conf)
			sterse.append(nume)
	return sterse, puse


def tine_minte_indexurile(radacina, canal, baza, stare):
	"""Indexes from signed stare.json (channel, base, sha256 and size of each list), for pazeste_listele."""
	indexuri = stare.get('indexuri') if isinstance(stare, dict) else None
	if canal not in ('proba', 'public') or not _BAZA.match(u'%s' % baza) or not isinstance(indexuri, dict) or \
			stare.get('baza') != baza or (stare.get('canal') and stare.get('canal') != canal):
		return False
	cale = _cale(radacina, INDEXURI_SEMNATE)
	with _LACAT_INDEXURI_SEMNATE:
		tinute = _amprente_tinute(radacina)
		public = tinute.get('feed_public')
		if not isinstance(public, dict):
			public = {k: v for k, v in tinute.items() if k != 'feed_public'} if tinute.get('canal') == 'public' else None
		noi = {'canal': canal, 'baza': baza, 'actualizare': stare.get('actualizare'), 'indexuri': indexuri,
			'unic': stare.get(CHEIE_UNIC) is True, 'imagine_minima': stare.get('imagine_minima'),
			'intoarce_baze': intoarce_baze(stare)}
		# Keep the signed per-ABI file digests alongside the index fingerprints.
		if isinstance(stare.get('libasound_md5'), dict):
			noi['libasound_md5'] = stare['libasound_md5']
		# The guard can read the other channel or another base. Only the public state
		# of the unique feed itself can revoke the confirmation already kept for it.
		if canal == 'public' and stare.get('baza') == baza and (not stare.get('canal') or stare.get('canal') == canal) and \
				(noi['unic'] or not public or public.get('baza') == baza):
			public = dict(noi)
		if public:
			noi['feed_public'] = public
		try:
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			with open(cale + '.nou', 'w', encoding='utf-8') as f:
				json.dump(noi, f, sort_keys=True)
			os.replace(cale + '.nou', cale)
		except (IOError, OSError, TypeError, ValueError) as e:
			print('[HdsActualizari] indexurile semnate: %s' % e)
			return False
	return True


def _stare_pentru_paza(radacina, canal, baza, deschide=None):
	"""Signed stare.json of the channel and base, requested now for pazeste_listele (None when impossible: no test channel
	key, no response, unsigned, different channel). Short time: the guard runs on the interface thread, at the end of
	opkg update, when the server has just responded."""
	if canal not in ('proba', 'public'):
		return None
	credentiale = citeste_netrc(radacina) if canal == 'proba' else None
	if canal == 'proba' and credentiale is None:
		return None
	noua, cod = descarca_stare(adresa_stare(canal, baza), credentiale, TIMP_STARE_PAZA, deschide)
	if cod is not None or noua.get('canal') not in (None, canal):
		print('[HdsActualizari] paza listelor: stare.json %s/%s nu s-a putut lua (%s)' % (canal, baza,
			noua.get('eroare') or cod))
		return None
	return noua


def pazeste_listele(radacina='/', deschide=None):
	"""After an `opkg update` started elsewhere (Extensions): HD feed source lists Satelit that are not exactly those from
	the last signed stare.json (remembered by tine_minte_indexurile during search and daily check) are deleted, so that a
	package put on the server by someone else is not seen and not installed from there. Returns the names of the
	deleted sources.

	0.7.4: before deletion, the signed stare.json of the channel and base is requested once (Wlad, Amiko V10,
	11.11.2026: after restoring the settings copy and changing the feed base 0.7.1 -> 0.7.0, the cached fingerprints
	were from another base and every Extensions opkg update deleted all HD Satelit lists, so the feed appeared empty).
	Only lists that do not match the freshly signed stare.json are deleted; when they match, its fingerprints
	are cached. `deschide` (probes) replaces urlopen.

	0.7.5 (FED, TODO 14.11 02:12; man 945555, 13.11: lists deleted while the feed is being republished): instead of a list
	that does not match, its copy from before the opkg update (pastreaza_listele) is used, only when the copy is the
	signed one (cached fingerprints or fresh stare.json); otherwise it is deleted, as before. ULTIMA_PAZA says what was
	restored and what was deleted (Extensions retries opkg update once)."""
	ULTIMA_PAZA['sterse'], ULTIMA_PAZA['puse_la_loc'] = [], []
	conf = P.citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	tinute = _amprente_tinute(radacina)

	def semnata(nume, arh, canal, baza, amprente):
		cale = _lista(dosar, nume)
		x = None
		if amprente.get('canal') == canal and amprente.get('baza') == baza and isinstance(amprente.get('indexuri'), dict):
			x = amprente['indexuri'].get(arh)
		try:
			return isinstance(x, dict) and _sha256_fisier(cale) == (x.get('sha256'), x.get('marime'))
		except (IOError, OSError, EOFError, ValueError):
			return False

	sterse, puse = [], []
	for canal, surse in surse_feed(radacina, conf).items():
		# by bases (feed/<channel>/<base>/<arch>): each base has its own stare.json.
		pe_baze = {}
		for nume, _a, arh, baza in surse:
			if _lista(dosar, nume) is not None and not semnata(nume, arh, canal, baza, tinute):
				pe_baze.setdefault(baza, []).append((nume, arh))
		for baza, rele in pe_baze.items():
			noua = _stare_pentru_paza(radacina, canal, baza, deschide)
			# signed states with which the old copy can match: remembered fingerprints (of this base) and fresh ones.
			stari = [tinute] if tinute.get('canal') == canal and tinute.get('baza') == baza else []
			if noua is not None:
				stari.append(noua)
				proaspete = {'canal': canal, 'baza': baza, 'indexuri': noua.get('indexuri')}
				bune = [(n, a) for n, a in rele if semnata(n, a, canal, baza, proaspete)]
				if bune and tine_minte_indexurile(radacina, canal, baza, noua):
					tinute = dict(proaspete, actualizare=noua.get('actualizare'))
					print('[HdsActualizari] paza listelor: amprentele %s/%s luate din nou, liste pastrate: %s' % (
						canal, baza, ', '.join(n for n, _a in bune)))
					rele = [x for x in rele if x not in bune]
			s, p = pune_la_loc_sau_sterge(radacina, [(nume, '', arh, baza) for nume, arh in rele], stari, conf)
			sterse.extend(s)
			puse.extend(p)
	if puse:
		print('[HdsActualizari] liste HD Satelit nepotrivite, puse la loc cele semnate de dinainte: %s' % ', '.join(puse))
	if sterse:
		print('[HdsActualizari] liste HD Satelit nesemnate, sterse: %s' % ', '.join(sterse))
	ULTIMA_PAZA['sterse'], ULTIMA_PAZA['puse_la_loc'] = list(sterse), list(puse)
	return sterse


def pachete_semnate(semnat, rezultat):
	"""([{name, version, architecture, file, size, sha256}], None) for the plan packages, from the search's signed stare.json;
	(None, reason) when one does not have exactly the version, file, size, and sum from the plan. The entry is chosen
	by name and architecture (pachet_din_stare); the receiver architectures are then verified by pachete_straine."""
	stare = (semnat or {}).get('stare')
	if not isinstance(stare, dict) or stare.get('actualizare') != (rezultat.get('server') or {}).get('actualizare'):
		return None, 'starea semnata a cautarii lipseste'
	arhitecturi = stare.get('arhitecturi') or []
	rez = []
	for x in rezultat.get('pachete') or []:
		# 0.7.7 (DRV): the board driver has the entry in "drivere_placii", not in "packages"
		p = driver_din_stare(stare, x.get('nume'), x.get('arhitectura')) if x.get('driver_placii') else \
			pachet_din_stare(stare, x.get('nume'), x.get('arhitectura'))
		if not p or p.get('versiune') != x.get('la'):
			return None, 'pachetul %s nu e in stare.json semnat' % x.get('nume')
		fisier, arh, marime, sha = p.get('fisier'), p.get('arhitectura'), p.get('marime'), p.get('sha256')
		if not isinstance(fisier, str) or not _FISIER_IPK.match(fisier) or not isinstance(arh, str) or \
				not _ARH.match(arh) or arh not in arhitecturi or not isinstance(marime, int) or isinstance(marime, bool) or \
				marime <= 0 or not isinstance(sha, str) or not _SHA256.match(sha):
			return None, 'pachetul %s nu are fisierul, marimea sau suma semnate' % x.get('nume')
		rez.append({'nume': x['nume'], 'versiune': p['versiune'], 'arhitectura': arh, 'fisier': fisier, 'marime': marime,
			'sha256': sha})
	if not rez:
		return None, 'niciun pachet de instalat'
	return rez, None


def pachete_straine(intrari, arhitecturi_receptor):
	"""The reason for refusal when a signed package (pachete_semnate) is for an architecture that the receiver does not have in
	arch.conf (a package of another machine from the common feed is not its own); None when all are its own or when
	the receiver architectures are unknown"""
	if not arhitecturi_receptor:
		return None
	for x in intrari or []:
		if x.get('arhitectura') not in arhitecturi_receptor:
			return 'pachetul %s e pentru %s, nu pentru arhitecturile receptorului' % (x.get('nume'), x.get('arhitectura'))
	return None


def goleste_dosarul(dosar=None):
	"""delete downloaded package folder (after installation or on error)."""
	try:
		shutil.rmtree(dosar or DOSAR_PACHETE)
	except OSError:
		pass


def loc_liber(dosar):
	"""free bytes in the folder's file system, None when unknown."""
	try:
		s = os.statvfs(dosar)
	except (AttributeError, OSError):
		return None
	return s.f_bavail * s.f_frsize


def _marime_instalarii(p):
	"""Field added compatibly in feed; its absence does not mean zero growth."""
	x = p.get('instalare')
	if not isinstance(x, dict) or type(x.get('format')) is not int or x['format'] != 1 or x.get('unitate') != 'octeti':
		return None
	if type(x.get('octeti')) is not int or not 0 <= x['octeti'] <= 2 * 1024 * 1024 * 1024 or \
			type(x.get('intrari')) is not int or not 0 <= x['intrari'] <= 100000:
		return None
	if not x['intrari'] and x['octeti']:
		return None
	return x


def _candidatii_spatiului(stare, radacina, conf):
	"""Lists of all sources, not just the signed update feed."""
	semnate = [p for p in stare.get('pachete') or [] if isinstance(p, dict) and
		p.get('arhitectura') in conf.arhitecturi]
	disponibile = list(semnate)
	dosar = _cale(radacina, conf.lists_dir)
	try:
		for sursa, _adresa in conf.surse:
			# If both forms exist, neither proves absence from the other.
			for nume_lista in (sursa, sursa + '.gz'):
				cale = os.path.join(dosar, nume_lista)
				try:
					os.lstat(cale)
				except FileNotFoundError:
					continue
				# Do not use memorized inventory: lists can change after download.
				with (gzip.open(cale, 'rb') if cale.endswith('.gz') else open(cale, 'rb')) as f:
					date = f.read(32 * 1024 * 1024 + 1)
				if len(date) > 32 * 1024 * 1024:
					return None
				for s in P.strofe_din_text(date.decode('utf-8')):
					if s.get('architecture') not in conf.arhitecturi or not P.nume_valid(s.get('package')):
						continue
					q = {'nume': s['package'], 'versiune': s.get('version', ''),
						'arhitectura': s['architecture'], 'provides': s.get('provides', ''),
						'depends': ', '.join(s[c] for c in ('pre-depends', 'depends') if s.get(c)),
						'recommends': s.get('recommends', '')}
					# opkg Installed-Size is in bytes, not KiB. Only that of the version in this list remains.
					try:
						octeti = int(s.get('installed-size', ''))
						if 0 <= octeti <= 2 * 1024 * 1024 * 1024:
							q['instalare'] = {'format': 1, 'unitate': 'octeti', 'octeti': octeti, 'intrari': 1}
					except (ValueError, TypeError):
						pass
					# A version or a provision from another feed does not inherit the signed size.
					if not any(p['nume'] == q['nume'] and p['versiune'] == q['versiune'] and
							p['arhitectura'] == q['arhitectura'] and p.get('sha256') == s.get('sha256sum') and
							p.get('sha256') and p.get('depends') == ', '.join(s[c] for c in
							('pre-depends', 'depends') if s.get(c)) and p.get('provides') == q['provides'] and
							p.get('recommends') == s.get('recommends', '') for p in semnate):
						disponibile.append(q)
	except (OSError, EOFError, ValueError, zlib.error):
		return None
	# The same dependency can be in multiple sources. Source order must not choose a smaller old version.
	alese = {}
	for q in disponibile:
		cheie = (q['nume'], q['arhitectura'])
		vechi = alese.get(cheie)
		cmp = P.compara_versiuni(q['versiune'], vechi['versiune']) if vechi else 1
		if cmp > 0:
			alese[cheie] = q
		elif cmp == 0 and any(q.get(c) != vechi.get(c) for c in ('instalare', 'depends', 'provides', 'recommends')):
			# Same version, two different contents: we do not have a proven size.
			return None
	return list(alese.values())


def _pachetele_spatiului(stare, rezultat, radacina, conf):
	"""Include dependinte si recomandari, recursiv, cu toate alternativele posibile."""
	rez, coada = {}, list(rezultat.get('pachete') or [])
	inst = instalate(radacina, conf)
	furn = furnizate(radacina, conf)
	programate = {p['nume']: p['la'] for p in coada}
	stari_vazute = {tuple(sorted(programate.items()))}
	analizate, planuri, generatie = {}, {}, 0
	din_stare = {}      # each package is looked at again after every new dependency: thousands of walks through the whole feed
	disponibile = _candidatii_spatiului(stare, radacina, conf)
	if disponibile is None:
		return None
	while coada:
		p = coada.pop(0)
		cautat = (p.get('nume'), p.get('arhitectura'), bool(p.get('driver_placii')))
		if cautat not in din_stare:
			din_stare[cautat] = (driver_din_stare if cautat[2] else pachet_din_stare)(stare, cautat[0], cautat[1])
		x = din_stare[cautat]
		if not x or x.get('versiune') != p.get('la'):
			# Dependency chosen from another opkg source: size of that version, without inheritance from the signed feed.
			x = next((q for q in disponibile if q['nume'] == p.get('nume') and q['versiune'] == p.get('la') and
				q.get('arhitectura') == p.get('arhitectura')), None)
		if not x or x.get('versiune') != p.get('la') or _marime_instalarii(x) is None or \
				any(not isinstance(x.get(c), str) for c in ('depends', 'provides', 'recommends')):
			return None
		cheie = (x['nume'], x.get('arhitectura'))
		if analizate.get(cheie) == generatie:
			continue
		analizate[cheie] = generatie
		cerinte = []
		for camp in ('depends', 'recommends'):
			if not x[camp].strip():
				continue
			for grup in x[camp].split(','):
				alternative = []
				for alt in grup.split('|'):
					citita = _dependinte(alt)
					if len(citita) != 1 or len(citita[0]) != 1:
						return None
					alternative.extend(citita[0])
				cerinte.append((camp == 'recommends', alternative))
		rez[cheie] = x
		planuri[cheie] = dict(p)
		if len(rez) > PRAG_PACHETE_SPATIU:
			return None
		for optionala, alternative in cerinte:
			def satisfacuta(n, op, v):
				versiune = programate.get(n, inst.get(n))
				if versiune and (not op or _satisface(versiune, op, v)):
					return True
				return any(not op or (dat and _satisface(dat, op, v)) for dat, sursa in furn.get(n, ())
					if sursa not in programate)
			if any(satisfacuta(n, op, v) for n, op, v in alternative):
				continue
			gasite = []
			for n, op, v in alternative:
				for q in disponibile:
					potrivit = q['nume'] == n and (not op or _satisface(q['versiune'], op, v))
					if not potrivit:
						potrivit = any(nume == n and (not op or (dat and _satisface(dat, op, v)))
							for nume, dat in _furnizari(q.get('provides', '')))
					if potrivit:
						if _marime_instalarii(q) is None:
							return None
						gasite.append({'nume': q['nume'], 'la': q['versiune'], 'arhitectura': q['arhitectura']})
			if not gasite:
				if optionala:
					continue
				return None
			nou = dict(programate)
			nou.update((q['nume'], q['la']) for q in gasite)
			if nou != programate:
				stare_noua = tuple(sorted(nou.items()))
				# A version conflict must not keep the job blocked.
				if stare_noua in stari_vazute or len(stari_vazute) > PRAG_PACHETE_SPATIU:
					return None
				stari_vazute.add(stare_noua)
				programate = nou
				generatie += 1
				# A new dependency can replace a provision already considered installed.
				coada.extend(planuri.values())
			coada.extend(gasite)
	return list(rez.values())


def _feed_fara_dimensiuni(stare):
	"""True when stare.json is made without installation fields (no package has 'installation'): bases feeds 0.7.0,
	0.7.1 and 0.7.3, where stare.json must remain under 256 KiB for their code (MARIME_STARE_MAX since then)."""
	pachete = [p for p in stare.get('pachete') or [] if isinstance(p, dict)]
	return bool(pachete) and not any('instalare' in p for p in pachete)


def noteaza_module_dependinte(pachete, radacina='/'):
	"""Diagnostic only: a dependency cannot establish which kernel was booted."""
	try:
		with open(_cale(radacina, '/proc/sys/kernel/osrelease'), encoding='ascii') as f:
			pornit = f.read(256).strip()
	except (OSError, UnicodeError):
		return []
	if not pornit or 'microsoft' in pornit.lower():
		return []
	avertismente = []
	for p in pachete:
		if not p['nume'].startswith('kernel-module-'):
			continue
		cerute = {n[7:] for grup in _dependinte(p.get('depends')) for n, _op, _v in grup
			if re.match(r'^kernel-[0-9][A-Za-z0-9+._-]*$', n)}
		if cerute and pornit not in cerute:
			avertismente.append({'modul': p['nume'], 'cerut': sorted(cerute), 'pornit': pornit})
	cale = _cale(radacina, '/var/run/hds-module-actualizare.json')
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + '.nou', 'w', encoding='utf-8') as f:
			json.dump(avertismente, f, sort_keys=True)
		os.replace(cale + '.nou', cale)
	except OSError as e:
		print('[HdsActualizari] diagnostic module: %s' % type(e).__name__)
	for x in avertismente:
		print('[HdsActualizari] kernel-module dependency: %s requires %s; running %s; module cannot be loaded by this kernel' %
			(x['modul'], ','.join(x['cerut']), pornit))
	return avertismente


def verifica_loc_radacina(semnat, rezultat, radacina='/'):
	"""Returns (required bytes, problem), for root, separate from download."""
	stare = (semnat or {}).get('stare') or {}
	conf = P.citeste_configurarea(radacina)
	pachete = _pachetele_spatiului(stare, rezultat, radacina, conf)
	if not pachete:
		if _feed_fara_dimensiuni(stare):
			# BLD8 (0.7.8): an old base feed (0.7.0, 0.7.1, 0.7.3) lacks installation dimensions: the code of those bases reads
			# at most 256 KiB from stare.json, and the fields would push it over the limit. The previous behavior remains:
			# without root verification (the download location is verified by descarca_pachete), so that update and Repair image
			# work there too. A feed that has the dimensions, but not at the requested package, is refused as before.
			return None, None
		return None, ('dimensiuni', 'metadate de instalare sau dependinte lipsa ori necunoscute')
	noteaza_module_dependinte(pachete, radacina)
	# Reserve for opkg lists, settings, and file system differences.
	nevoie = 4 * 1024 * 1024
	try:
		bloc = max(4096, os.statvfs(radacina).f_frsize)
	except (AttributeError, OSError):
		bloc = 65536
	vechi = _marimi_instalate(pachete, radacina, conf, bloc)
	for x in pachete:
		m = _marime_instalarii(x)
		nou = m['octeti'] + m['intrari'] * bloc
		# We do not spend in advance the space gained by another package that shrinks.
		nevoie += max(0, nou - vechi.get(x['nume'], 0))
	liber = loc_liber(radacina)
	if liber is None:
		return nevoie, ('loc-necunoscut', 'statvfs radacina indisponibil')
	if liber < nevoie:
		return nevoie, ('loc', {'liber': liber, 'necesar': nevoie, 'lipsa': nevoie - liber})
	return nevoie, None


def _marimi_instalate(pachete, radacina, conf, bloc):
	"""Replaced size, only for the currently installed version, from lists and lstat. We
	do not follow links, do not subtract common directories, files from other disks, or duplicate paths.
	Without a readable list, Installed-Size from status is the opkg alternative, in bytes.
	"""
	status = {s.get('package'): s for s in P.citeste_strofe(_cale(radacina, conf.status_file))
		if s.get('status', '').split()[-1:] in (['installed'], ['unpacked'], ['half-configured'])}
	try:
		dispozitiv = os.stat(radacina).st_dev
	except OSError:
		return {}
	rez, vazute = {}, set()
	for x in pachete:
		nume = x['nume']
		if nume not in status or not P.nume_valid(nume):
			continue
		marime = 0
		try:
			with open(_cale(radacina, os.path.join(conf.info_dir, nume + '.list')), encoding='utf-8') as f:
				for rand in f:
					rel = rand.split('\t', 1)[0].strip()
					if not rel.startswith('/') or '..' in rel.split('/'):
						continue
					cale = _cale(radacina, rel)
					# Parents can be legitimate links (/var -> /volatile); we verify the resulting device.
					try:
						s = os.lstat(cale)
						if s.st_dev != dispozitiv or not (stat.S_ISREG(s.st_mode) or stat.S_ISLNK(s.st_mode)):
							continue
						if stat.S_ISREG(s.st_mode) and s.st_nlink > 1:
							continue
						cheie = (s.st_dev, s.st_ino)
						if cheie in vazute:
							continue
						vazute.add(cheie)
						marime += s.st_size + bloc
					except FileNotFoundError:
						pass
		except (OSError, UnicodeError):
			# A partially read list does not justify subtracting the entire size from status.
			if not marime:
				try:
					marime = int(status[nume].get('installed-size', '0'))
				except (TypeError, ValueError):
					marime = 0
		rez[nume] = max(0, min(marime, 2 * 1024 * 1024 * 1024))
	return rez


def _text_refuz_loc(fel, detaliu=None):
	if fel == "personalizari":
		return _t("Nu am putut salva personalizările înainte de actualizare.")
	if fel == 'loc':
		if isinstance(detaliu, dict) and detaliu.get('lipsa', 0) > 0:
			return _t('Pentru actualizare mai lipsesc %d MiB din memoria receptorului. Poți șterge copii de siguranță sau fișiere descărcate din memoria internă ori dezinstala extensii nefolosite, apoi încearcă din nou.') % \
				((detaliu['lipsa'] + 1048575) // 1048576)
		return _t('Nu mai este loc în memoria receptorului.')
	if fel == 'dimensiuni':
		return _t('Actualizarea nu are dimensiunile de instalare necesare verificării spațiului. Instalarea este oprită. Încearcă din nou după actualizarea feedului.')
	if fel == 'loc-necunoscut':
		return _t('Nu se poate verifica spațiul liber din memoria receptorului. Instalarea este oprită.')
	return _t('Un fișier nu s-a putut descărca de pe server.')


def descarca_pachete(intrari, adresa_baza, credentiale=None, dosar=None, deschide=None, timp=TIMP_PACHET):
	"""Downloads the packages (pachete_semnate) into `dosar` (emptied first) and verifies them: (paths, None) or (None, (type,
	detail)); type: 'unsigned' (a package is not exactly the signed one: different size or different sum), 'space' (they don't
	fit) or 'download'. Each package is written to <file>.partial, with sha256 calculated on the fly and at most the signed size plus
	one byte, and remains only if it is exactly the signed one; on any error the folder is emptied."""
	dosar = dosar or DOSAR_PACHETE
	goleste_dosarul(dosar)
	try:
		os.makedirs(dosar, 0o700)
	except OSError as e:
		return None, ('descarcare', curata(e))
	nevoie = sum(x['marime'] for x in intrari) + LOC_IN_PLUS
	liber = loc_liber(dosar)
	if liber is not None and liber < nevoie:
		# PUB2112A (22.12.2026, H8.2H Plus): packages that opkg downloaded for an earlier installation still in RAM (60 MB, from the
		# plugins of a restored copy); without them there is room, so the user is not told to delete anything
		from Components import HdsCuratenie
		if HdsCuratenie.golesteCacheOpkg()[0]:
			liber = loc_liber(dosar)
	if liber is not None and liber < nevoie:
		goleste_dosarul(dosar)
		return None, ('loc', '%d MB liberi, trebuie %d MB' % (liber // 1048576, nevoie // 1048576 + 1))
	antete = {'User-Agent': UA, 'Accept': 'application/octet-stream', 'Cache-Control': 'no-cache'}
	if credentiale:
		antete['Authorization'] = 'Basic ' + base64.b64encode(('%s:%s' % credentiale).encode('utf-8')).decode('ascii')
	cai = []
	for x in intrari:
		cale = os.path.join(dosar, x['fisier'])
		def descarca(tinta):
			h = hashlib.sha256()
			n = 0
			r = TransportRezerva.deschide(Request(tinta, headers=antete),
				timeout=timp, opener=deschide or urlopen)
			try:
				with open(cale + '.partial', 'wb') as f:
					while n <= x['marime']:
						bucata = r.read(min(1 << 16, x['marime'] + 1 - n))
						if not bucata:
							break
						n += len(bucata)
						h.update(bucata)
						f.write(bucata)
				TransportRezerva.verifica_lungime(r, n, x['marime'] + 1)
				if n < x['marime']:
					raise http.client.IncompleteRead(b'', x['marime'] - n)
			finally:
				try:
					r.close()
				except Exception:
					pass
			return n, h
		try:
			n, h = TransportRezerva.executa('%s/%s/%s' % (adresa_baza, x['arhitectura'], x['fisier']),
				descarca, public=not credentiale)
		except HTTPError as e:
			goleste_dosarul(dosar)
			return None, ('descarcare', '%s: HTTP %d' % (x['fisier'], e.code))
		except (URLError, socket.timeout, socket.error, OSError, ValueError, http.client.HTTPException) as e:
			goleste_dosarul(dosar)
			return None, ('descarcare', '%s: %s' % (x['fisier'], curata(getattr(e, 'reason', e))))
		if n != x['marime'] or h.hexdigest() != x['sha256']:
			goleste_dosarul(dosar)
			return None, ('nesemnat', 'pachetul %s nu e cel semnat (%s)' % (x['nume'], 'alta marime' if n != x['marime']
				else 'alta suma'))
		os.replace(cale + '.partial', cale)
		cai.append(cale)
	return cai, None


def argumente_instalare(cai, dosar=None, reinstaleaza=False, downgrade=False, radacina="/", ignorate=()):
	"""Opkg arguments for verified packages (install <path>...), received only from their folder: on the receiver /tmp is a
	link to /var/volatile/tmp, and the default roots from Components/Ipkg.py would not receive the real path. None when
	a path is refused. reinstall: the plan has a package left halfway with the same version (planul_reinstalarii), which opkg
	would refuse from the path ("matches the installed version") without --force-reinstall. downgrade: second attempt,
	when opkg requested to downgrade a foreign package to the version in the HD Satelit feed (downgrade_straine)."""
	from Components.Ipkg import opkgArguments
	# AS540: package folder in its variable; previously it overwrote the root parameter, so recommendationOptions (TD5B)
	# read settings and flags from the package folder, not from the receiver, and returned nothing.
	dosar_pachete = os.path.join(os.path.realpath(dosar or DOSAR_PACHETE), '')
	# --force-overwrite (12.11.2026, after TM): a foreign skin installed like in OE-Alliance (--force-overwrite) can take an image
	# file into its list; without the option, the image update would fail on the same collision. Image packages are signed
	# and verified above, so they take the file back.
	optiuni = ['--force-overwrite']
	try:
		from Components.HdsPluginPolicy import recommendationOptions
	except ImportError:
		from HdsPluginPolicy import recommendationOptions
	# AS540: and the web browser removed by the user (hds-navigator-scos flag) does not return as a recommendation of hdsatelit-base.
	optiuni.extend(recommendationOptions(radacina))
	optiuni.extend('--add-ignore-recommends=' + n for n in sorted(ignorate) if P.nume_valid(n))
	if reinstaleaza:
		optiuni.append('--force-reinstall')
	if downgrade:
		optiuni.append('--force-downgrade')
	return opkgArguments('install', list(cai), tuple(optiuni), (dosar_pachete,))


# Foreign packages with the name of an image package and a higher version (14.11.2026, Vu+ Uno 4K SE, packages 2081 and 2150):
# ffmpeg-182.all and exteplayer3-182.all, placed from another feed, stopped the quick update with code 1 three times in a row ("problem
# with installed package ffmpeg-182.all", "Solution 1: allow downgrade of ffmpeg-182.all to ffmpeg-9.0.2-r0.hds1.<arch>").
# opkg does not downgrade the version on its own, and --force-downgrade is an option for the entire command, so it is not
# set from the beginning: only the second attempt has it, and only when ALL downgrades requested by opkg are foreign packages
# (the installed version is not in our feed and is higher) brought exactly to the version in the HD Satelit lists.
_COBORARE = re.compile(r'allow downgrade of (\S+) to (\S+)')


def downgrade_cerute(linii):
	"""[(de_la, to)] from opkg solver rows ("allow downgrade of <name>-<version>.<arch> to ..."), without duplicates"""
	rez = []
	for linie in linii or []:
		for m in _COBORARE.finditer(linie or ''):
			if m.groups() not in rez:
				rez.append(m.groups())
	return rez


def _potriveste(text, nume, versiune, arhitecturi):
	"""True when text is exactly <name>-<version>.<arch> (that is how the opkg solver writes a package), with arch being one of the architectures."""
	inceput = '%s-%s.' % (nume, versiune)
	return bool(versiune) and text.startswith(inceput) and text[len(inceput):] in arhitecturi


def downgrade_straine(linii, feed, inst, arhitecturi):
	"""Downgrades requested by opkg that are foreign packages placed over the name of an HD Satelit package: ([(name, de_la, to)],
	None) when each downgrade leads an installed package, with a version higher than in the feed, exactly to the version
	in our feed's signed lists (feed = pachete_din_feed); (None, reason) otherwise (nothing requested, other package, other
	version), and then the second attempt is not made."""
	cerute = downgrade_cerute(linii)
	if not cerute:
		return None, 'opkg nu cere nicio coborare de versiune'
	arh = set(arhitecturi or ()) | set(('all', 'noarch'))
	rez = []
	for de_la, la in cerute:
		gasit = None
		for nume, s in feed.items():
			v = s.get('version', '')
			if _potriveste(la, nume, v, arh) and nume in inst and _potriveste(de_la, nume, inst[nume], arh) and \
					P.compara_versiuni(inst[nume], v) > 0:
				gasit = (nume, inst[nume], v)
				break
		if gasit is None:
			return None, 'coborarea %s -> %s nu e a unui pachet strain spre feedul HD Satelit' % (de_la, la)
		rez.append(gasit)
	return rez, None


def text_inlocuite(inlocuite):
	"""What the user finds out when the update has placed HD Satelit packages over those from another feed (on the TV and on the web page)."""
	return _t('Pachetele %s puse din alt feed au fost înlocuite cu cele HD Satelit.') % ', '.join(
		'%s %s' % (n, versiune_scurta(de_la)) for n, de_la, _la in inlocuite[:5])


# ---------------------------------------------------------------- config

def config_actualizari():
	"""config.hds_actualizari: daily (daily check, started from factory), announced (what has already been announced) and,
	from 0.7.8 (RIA), repornire_singura (interface restarts itself after an update, Yes from factory)"""
	from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigText
	# not hasattr(config, ...): Config.__getattr__ from enigma2 throws KeyError, not AttributeError, and hasattr from
	# Python 3 catches only AttributeError (found in emulator during 0.3.0.2 integration); like HdsAfisaj and HdsCalitateImagine
	if 'hds_actualizari' not in config.content.items:
		config.hds_actualizari = ConfigSubsection()
		config.hds_actualizari.zilnic = ConfigYesNo(default=True)
		config.hds_actualizari.anuntat = ConfigText(default='', fixed_size=False)
	# separate: the section may already be created by code in memory from before 0.7.8, without the new key.
	if 'repornire_singura' not in config.hds_actualizari.content.items:
		config.hds_actualizari.repornire_singura = ConfigYesNo(default=True)
	# 0.8.0 (AUT1): Automatic updates (Yes from factory); separately, like repornire_singura
	if 'automat' not in config.hds_actualizari.content.items:
		config.hds_actualizari.automat = ConfigYesNo(default=True)
	if 'asteptare' not in config.hds_actualizari.content.items:
		# "<version key> <time it was first seen>" (ASTEPTARE_MAX_S)
		config.hds_actualizari.asteptare = ConfigText(default='', fixed_size=False)
	if 'anunt_important' not in config.hds_actualizari.content.items:
		config.hds_actualizari.anunt_important = ConfigYesNo(default=True)
		config.hds_actualizari.anunt_important_stare = ConfigText(default='', fixed_size=False)
	return config.hds_actualizari


def automat_pornit():
	"""0.8.0 (AUT1): True = new versions from the feed install themselves (standby or at night). Without setting: True."""
	try:
		return bool(config_actualizari().automat.value)
	except Exception:
		return True


def seteaza_automat(pornit):
	c = config_actualizari()
	c.automat.value = bool(pornit)
	c.automat.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception:
		pass
	return bool(c.automat.value)


def zilnic_pornit():
	try:
		return bool(config_actualizari().zilnic.value)
	except Exception:
		return True


def seteaza_zilnic(pornit):
	c = config_actualizari()
	c.zilnic.value = bool(pornit)
	c.zilnic.save()
	try:
		from Components.config import configfile
		configfile.saveInBackground()
	except Exception:
		pass
	return bool(c.zilnic.value)


def repornire_singura():
	"""0.7.8 (RIA): True = after update the interface reboots itself (countdown); False = the previous question. Without
	setting (an error): True, as by default."""
	try:
		return bool(config_actualizari().repornire_singura.value)
	except Exception:
		return True


def seteaza_repornire_singura(pornit):
	c = config_actualizari()
	c.repornire_singura.value = bool(pornit)
	c.repornire_singura.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception:
		pass
	return bool(c.repornire_singura.value)


# ---- 0.7.8 (RIA): auto-reboot after any installed update (see NUMARATOARE_S)
def _sesiune_globala():
	"""enigma2 session, from anywhere (web page, Extensions, update): the one given to HdsImagineOnline at boot, otherwise the
	channel bar's; None when it cannot be found"""
	try:
		from Components.HdsImagineOnline import imagine_online
		if getattr(imagine_online, 'session', None) is not None:
			return imagine_online.session
	except Exception:
		pass
	try:
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is not None:
			return InfoBar.instance.session
	except Exception:
		pass
	return None


def _reporneste_implicit(sesiune_f):
	"""Fast mode restart function (Plugins/Extensions/HdsWebControl/actualizari_web.reporneste_rapid), or None without
	web page (then the old path remains: the question, the button, the standby grid)"""
	try:
		from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
	except Exception:
		return None
	return reporneste_rapid(sesiune_f)


def _timeshift_folosit():
	"""True when the user is looking back in timeshift (playback from the timeshift file, not just the started buffer)."""
	try:
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		ts = bara.getTimeshift() if bara is not None else None
		return bool(ts is not None and ts.isTimeshiftActive())
	except Exception:
		return False


def motiv_asteptare(sesiune, radacina='/', actualizare=None):
	"""Why it waits for restart after update ('recording', 'job', 'question', 'timeshift') or '' when it can
	now. Same rules as actualizari_web.reporneste_rapid (Components/HdsAlimentare.stareReceptor: recording now
	or in 6 minutes, background jobs, an open restart question), plus another opkg or an installation in progress
	(interface exit would stop it halfway) and timeshift used. Without session (PC probes) only opkg."""
	a = actualizare if actualizare is not None else actualizari
	try:
		if a.faza == 'instalez' or opkg_ocupat(radacina):
			if a.repornire:
				a._repornire_ultimul_opkg = time.monotonic()
			return 'lucrare'
	except Exception:
		pass
	ultimul = getattr(a, '_repornire_ultimul_opkg', None)
	liniste = a.repornire and ultimul is not None and time.monotonic() - ultimul < 60
	if sesiune is None:
		return 'instalari' if liniste else ''
	try:
		from Components.HdsAlimentare import stareReceptor
		st = stareReceptor(sesiune)
	except Exception:
		st = {}
	if st.get('intrebare_pe_tv'):
		return 'intrebare'
	if st.get('inregistrari') or st.get('curand'):
		return 'inregistrare'
	if st.get('lucrari'):
		return 'lucrare'
	if _timeshift_folosit():
		return 'timeshift'
	if liniste:
		return 'instalari'
	if a.repornire and not e_in_standby():
		try:
			ref = sesiune.nav.getCurrentlyPlayingServiceReference()
			cale = ref.getPath() if ref is not None else ''
			if cale.lower().startswith(('http://', 'https://', 'rtsp://', 'rtmp://', 'rtp://', 'udp://')):
				return 'flux'
		except (AttributeError, TypeError):
			pass
	return ''


def _cod_repornire(sesiune):
	"""3 (interface) or 2 (receiver: new board driver or corrupted decoder memory), without a line in the log."""
	try:
		from Components.HdsMemorieDriver import codRepornireDupaActualizare
		return codRepornireDupaActualizare(sesiune, jurnal=lambda text: None)
	except Exception:
		return 3


def _ultima_repornire_receptor():
	"""Report the decision made for TryQuitMainloop without sampling memory again."""
	try:
		from Components import HdsMemorieDriver
		return HdsMemorieDriver.ultimulCod() == HdsMemorieDriver.COD_RECEPTOR
	except Exception:
		return False


def _text_asteptare(a, motiv):
	if motiv in TEXTE_ASTEPTARE_RECEPTOR and repornire_receptor_ceruta(a.radacina):
		return _t(TEXTE_ASTEPTARE_RECEPTOR[motiv])
	return _t(TEXTE_ASTEPTARE[motiv])


def _text_repornire(cod):
	"""Countdown text, already translated (Components/HdsMemorieDriver.textRepornire)"""
	try:
		from Components.HdsMemorieDriver import textRepornire
		return textRepornire(cod)
	except Exception:
		return _t('Actualizarea s-a instalat. Interfața se repornește acum.')


def _cale_semnului_standby():
	try:
		if _dream_oaspete():
			from Components.HdsMemorieDriver import CALE_NOAPTE
			return CALE_NOAPTE + ".actualizare"
		from Components import HdsImagineOnline as I
		return os.path.join(I._rad(), I.STANDBY_DUPA_REPORNIRE.lstrip('/'))
	except Exception:
		return None


def _scrie_semnul_standby():
	"""A GUI restart keeps RAM. A Dream guest needs the timestamped, one-shot boot marker."""
	cale = _cale_semnului_standby()
	if not cale:
		return None
	try:
		if _dream_oaspete():
			from Components.HdsMemorieDriver import scrieNoaptea, bootId
			data = {"ora": int(time.time()), "boot": bootId(), "standby": 1}
			return cale if scrieNoaptea(data, cale) else None
		with open(cale, 'w') as f:
			f.write('1\n')
		return cale
	except Exception:
		return None


def _sterge_semnul_standby(cale):
	if cale:
		try:
			os.remove(cale)
		except OSError:
			pass


def _dream_oaspete():
	try:
		from Components.HdsPlatforma import dreamOaspete
	except ImportError:
		return False
	return dreamOaspete()


def _text_instalata(acum=False):
	if _dream_oaspete():
		return _t('Actualizarea s-a instalat.') + ' ' + (_t('Receptorul repornește...') if acum else _t('Repornește receptorul'))
	if acum:
		return _t('Actualizarea s-a instalat. Interfața se repornește acum.')
	return _t('Actualizarea s-a instalat. Interfața trebuie repornită ca să o folosească.')


def text_pana_la_repornire(a=None):
	"""0.7.8 (RIA): the row in Information > About image (and /information/about web page) how long an installed update waits for
	the interface to restart: why it waits (TEXTE_ASTEPTARE) or that it must be restarted; '' otherwise. Texts are those
	already translated."""
	a = a or actualizari
	if not a.repornire:
		return ''
	if repornire_receptor_ceruta(a.radacina):
		return text_driver_nou(a.radacina)
	if a.rapid and a.rapid_pas in TEXTE_ASTEPTARE:
		return _t(TEXTE_ASTEPTARE[a.rapid_pas])
	return _text_instalata(a.rapid)


def reporneste_dupa_extensii():
	"""0.7.8 (RIA): Extensions (Components/HdsExtensiiLucru.Job, TV and web page) changed the image program on disk:
	same self-restart as after Software update. True when it started here or was already started (fast
	mode)."""
	return actualizari.porneste_repornirea('extensii') or actualizari.rapid


# ---------------------------------------------------------------- task (once, for screen and web)

class Actualizari(object):
	"""Common state of the screen and web page. All methods run on the enigma2 thread; network and file reads
	run on separate threads (HdsPazaModel.LucrareFundal), opkg via Components/Ipkg.py (argument list)."""

	def __init__(self, radacina='/'):
		self.radacina = radacina
		self.faza = 'liber'          # liber | caut | instalez
		self.pas = ''
		self.progres = (0, 0)
		self.rezultat = {'stare': NECAUTAT}
		self.mesaj = ''
		self.jurnal = []
		self.repornire = False
		self._driver_instalat = ()
		self._boot_driver = ''
		self._repornire_ultimul_opkg = None
		self.canal = None
		self.ascultatori = []
		self._lucrari = []
		self._ipkg = None
		self._lista_ipkg = []
		self._de_instalat = []
		# foreign packages replaced at second attempt (_try_downgrade): [(name, de_la, to)] or None
		self._inlocuite = None
		self._neconfigurate_inainte = None
		self._partea_doua_detasa = False
		self._partea_doua_lacat = None
		# signed stare.json of the last search (packages are verified with it during installation),
		# its address and the feed base.
		self._semnat = None
		self._adresa = ''
		self._baza_feed = ''
		# fast update: fast as it goes (from press until interface falls, or until it stops), rapid_pas where it
		# reached (search, install, restart, recording, job, question, refused); remains after stop, so the
		# page can see where
		self.rapid = False
		self.rapid_pas = ''
		self._reporneste_rapid = None
		self._ceas_rapid = None
		self._legatura_rapid = None
		self.fabrica_ceas = None        # eTimer; PC probes give another
		# 0.7.8 (HB7): interface restart in standby left un-restarted after installation (STANDBY_REPORNIRE_MS)
		self._ceas_standby = None
		self._legatura_standby = None
		self._standby_armat = False
		self.reporneste_standby = None  # reboot function from standby; PC tests give another
		# 0.7.8 (RIA): the session for the window before reboot (countdown or question) and the open window;
		# PC tests give their session.
		self.sesiune = None
		self._fereastra = None
		# a single search retry when lists do not match (0.7.5, FED, _retry_search).
		self._reincercare_liste = False
		self._ceas_liste = None
		self._legatura_liste = None
		self._generatie_cautare = 0
		self._rezerva_incercata = False
		# result of tools/hds-actualizare-intrerupta.py from this boot (rezultat_pornire), or None
		self.reparare = None
		# image() cached for stare_publica (_public_image): opkg status key when read, its path and if a
		# re-read is already on its thread
		self._img = None
		self._img_cheie = None
		self._img_status = None
		self._img_citire = False
		# 0.7.8 (RPR8): "Repair image" in progress (from press until restart or stop), what was restored (put in front
		# of the text from before restart) and copies of protected files while opkg runs (copiaza_ocrotite)
		self.repara = ''
		self._nota_reparatie = ''
		self._ocrotite = None
		self._repara_principal = False
		# 0.8.0 (AUT1): fast update started by automatic updates (VerificareZilnica._try_auto)
		self._automat = False

	# ---- listeners (screen and web page refresh automatically)
	def _schimbat(self):
		for f in self.ascultatori[:]:
			try:
				f()
			except Exception as e:
				print('[HdsActualizari] ascultator: %s' % e)

	def _jurnal(self, rand):
		rand = curata(rand)
		self.jurnal.append(rand)
		del self.jurnal[:-RANDURI_JURNAL]
		# with fsync, so rows remain even after a hard restart; from 0.7.5 (ASM, TODO 15.11 00:02 (HdsPachete in thread))
		# fsync is on a separate thread: at every row written by opkg during installation, the enigma2 thread stayed
		# 2,8-4 s in it on Solo SE (keys delayed up to 1,4 s)
		P.scrie_jurnal_fundal(JURNAL, '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), rand), MARIME_JURNAL,
			sincron=P.SINCRON_FUNDAL)

	def _cheie_status(self):
		"""(inode, size, mtime) of the opkg status, or None when it does not exist; the path is found once."""
		if self._img_status is None:
			try:
				self._img_status = _cale(self.radacina, P.citeste_configurarea(self.radacina).status_file)
			except Exception:
				return None
		try:
			st = os.stat(self._img_status)
		except OSError:
			return None
		return (st.st_ino, st.st_size, getattr(st, 'st_mtime_ns', st.st_mtime))

	def _imaginea_publica(self):
		"""image() for stare_publica without opkg status read on enigma2 thread at every refresh (0.7.5 ASM,
		TODO 15.11 00:02 (HdsPachete in thread)): during installation, every row written by opkg refreshed the screen,
		which read and parsed the whole status (citeste_strofe, strofe_din_text: 2,8-3,5 s on Solo SE). First time
		it is read on the spot, as before; then only when status changed (inode, size, time), on a separate thread,
		and until then the previous value remains; when opkg works (search or install phase) status is half-written
		and not read at all. After reading the screen and page refresh (_changed)."""
		if self._img is None:
			self._img_cheie = self._cheie_status()
			self._img = imaginea(self.radacina)
			return self._img
		if self.faza != 'liber' or self._img_citire:
			return self._img
		cheie = self._cheie_status()
		if cheie == self._img_cheie:
			return self._img
		self._img_citire = True
		radacina = self.radacina

		def gata(rez, eroare):
			self._img_citire = False
			if rez is None or eroare:
				# it is retried only when the status changes again, not at every refresh.
				self._img_cheie = cheie
				print('[HdsActualizari] versiunea instalata: %s' % eroare)
				return
			self._img, self._img_cheie = rez, cheie
			self._schimbat()
		self._lucrare(lambda: imaginea(radacina), gata)
		return self._img

	def ocupat(self):
		return self.faza != 'liber'

	def poate_porni(self):
		"""('' if a search or installation can be started, otherwise the text why not)."""
		try:
			from Components import HdsParteaDoua
			if HdsParteaDoua.lucrare.ocupat:
				return _t('Asteapta sa se termine instalarea partii a doua pe stick.')
		except ImportError:
			pass
		if self.repornire:
			if repornire_receptor_ceruta(self.radacina):
				return text_driver_nou(self.radacina)
			if _dream_oaspete():
				return _text_instalata()
			return _t('Actualizarea s-a instalat. Repornește interfața înainte de altceva.')
		if self.faza != 'liber':
			return _t('Așteaptă să se termine operația de acum.')
		if opkg_ocupat(self.radacina):
			return _t('Alt program instalează sau descarcă pachete acum. Încearcă după ce termină.')
		from Components.Ipkg import opkgProgram
		if not opkgProgram():
			return _t('Instalarea pachetelor nu este disponibilă în această imagine.')
		return ''

	def _lucrare(self, functie, gata):
		from Components.HdsPazaModel import LucrareFundal
		pastrata = []

		def la_sfarsit(rez, eroare):
			for x in pastrata:
				if x in self._lucrari:
					self._lucrari.remove(x)
			gata(rez, eroare)
		lucrare = LucrareFundal(functie, la_sfarsit)
		pastrata.append(lucrare)
		self._lucrari.append(lucrare)

	# ---- search
	def cauta(self):
		motiv = self.poate_porni()
		if motiv:
			self.mesaj = motiv
			self._schimbat()
			return False
		self.mesaj = ''
		canal, surse, baza_feed = canalul(self.radacina)
		self.canal = canal
		if canal is None:
			self.rezultat = {'stare': FARA_SURSA}
			self._schimbat()
			return False
		if canal == 'proba-fara-cheie':
			self.rezultat = {'stare': FARA_CHEIE}
			self._schimbat()
			return False
		self._generatie_cautare += 1
		generatie = self._generatie_cautare
		if not self._reincercare_liste:
			self._rezerva_incercata = False
		self.faza, self.pas, self.progres = 'caut', _t('Se citește starea actualizărilor de pe server...'), (1, 3)
		self._schimbat()
		credentiale = citeste_netrc(self.radacina) if canal == 'proba' else None
		# only base (/etc/hdsatelit-model), not image(): that read and parsed the whole opkg status on enigma2 thread
		# at every search, 2-3 s on Solo SE (0.7.5 THREAD, TODO 15.11 05:08 (ASM, search in thread)); installed version
		# is read by rezultat_din_liste, in the job after opkg update
		baza = baza_feed or baza_receptorului(self.radacina)
		adresa = adresa_stare(canal, baza)
		self._semnat, self._adresa, self._baza_feed = None, adresa, baza
		radacina = self.radacina

		def citeste():
			# 0.7.9 (UNF9): with the switch to the unique feed (or return), when stare.json requires it.
			return stare_cu_feedul_unic(radacina, canal, baza, credentiale), fara_retea(radacina)

		def gata(rez, eroare):
			if generatie != self._generatie_cautare or self.faza != 'caut':
				return
			if eroare or rez is None:
				return self._cautare_gata({'stare': EROARE, 'eroare': curata(eroare)})
			(stare, cod, baza_dupa, nota), fara = rez
			if nota:
				self._jurnal('feedul: %s' % nota)
			if baza_dupa != baza:
				# sources were rewritten: opkg update and list verification run on the new feed.
				self._adresa, self._baza_feed = adresa_stare(canal, baza_dupa), baza_dupa
				surse[:] = [s for s in canalul(radacina)[1] if s[3] == baza_dupa]
			if cod == FARA_RASPUNS and fara:
				return self._cautare_gata({'stare': FARA_RETEA})
			if cod:
				return self._cautare_gata({'stare': cod, 'eroare': curata(stare.get('eroare'))})
			# signed, but for another channel (for example a test release given to receivers on the public channel).
			if stare.get('canal') and stare.get('canal') != canal:
				return self._cautare_gata({'stare': NESEMNATA, 'eroare': 'stare.json e al canalului %s, nu %s' % (
					curata(stare.get('canal')), canal)})
			self._opkg_update(stare, surse)
		self._lucrare(citeste, gata)
		return True

	def _opkg_update(self, stare, surse):
		from Components.Ipkg import IpkgComponent
		self.pas, self.progres = _t('Se descarcă lista pachetelor (opkg update)...'), (2, 3)
		self._schimbat()
		self._lista_ipkg = []
		ipkg = self._ipkg = IpkgComponent()
		generatie = self._generatie_cautare
		inceput = time.time()

		def eveniment(e, param):
			if generatie != self._generatie_cautare or self.faza != 'caut' or self._ipkg is not ipkg:
				return
			if e == IpkgComponent.EVENT_LINE:
				if isinstance(param, str) and param.startswith(P.PREFIX_NOTA):
					# OPK1: a skipped dead source or the wait for another opkg, shown as the step on the screen
					self.pas = curata(param[len(P.PREFIX_NOTA):])
					self._schimbat()
				else:
					self._lista_ipkg.append(curata(param))
				self._jurnal(param)
			elif e == IpkgComponent.EVENT_DONE:
				ipkg.removeCallback(eveniment)
				self._ipkg = None
				self._dupa_update(stare, surse, param, inceput)
		ipkg.addCallback(eveniment)
		# current lists, so we can put them back if the feed is republished during download (_after_update).
		pastreaza_listele(self.radacina)
		self._jurnal('opkg update')
		ipkg.startCmd(IpkgComponent.CMD_UPDATE)

	def _dupa_update(self, stare, surse, cod, inceput, rezerva_verificata=False):
		generatie = self._generatie_cautare
		if cod and not rezerva_verificata and not self._rezerva_incercata:
			# Same decision as in Extensions; reading and changing the source remain in the background.
			self._rezerva_incercata = True
			linii, radacina = list(self._lista_ipkg), self.radacina

			def verifica_rezerva():
				if generatie != self._generatie_cautare or self.faza != 'caut':
					return False
				from Components import HdsPluginuriExterne
				return HdsPluginuriExterne.dupa_update(linii, radacina)

			def dupa_rezerva(reia, eroare):
				if generatie != self._generatie_cautare or self.faza != 'caut':
					return
				if reia and not eroare:
					self._jurnal('reincerc opkg update dupa trecerea feedului extern pe rezerva')
					return self._opkg_update(stare, surse)
				if eroare:
					self._jurnal('rezerva feedului extern: %s' % curata(eroare))
				self._dupa_update(stare, surse, cod, inceput, rezerva_verificata=True)
			self._lucrare(verifica_rezerva, dupa_rezerva)
			return
		# opkg update gives code 255 even when only a user source fails: our feed lists matter.
		conf = P.citeste_configurarea(self.radacina)
		dosar = _cale(self.radacina, conf.lists_dir)
		proaspete = []
		for nume, _a, _arh, _b in surse:
			try:
				proaspete.append(os.path.getmtime(os.path.join(dosar, nume)) >= inceput - 2)
			except OSError:
				proaspete.append(False)
		if not proaspete or not all(proaspete):
			motiv = motiv_eroare(self._lista_ipkg, implicit=_t('Lista pachetelor nu s-a putut descărca.'))
			return self._cautare_gata({'stare': EROARE if not fara_retea(self.radacina) else FARA_RETEA,
				'eroare': curata(motiv)})
		self.pas, self.progres = (_t(TEXT_REPARA_CAUT) + '...') if self.repara else _t('Se compară pachetele...'), (3, 3)
		self._schimbat()
		radacina = self.radacina
		canal, adresa, baza = self.canal, self._adresa, self._baza_feed
		repara = self.repara

		def calculeaza():
			c = P.citeste_configurarea(radacina)
			semnata = stare
			# lists downloaded by opkg must be exactly those from the signed stare.json (indexes).
			g = verifica_listele(radacina, surse, semnata, c)
			stari = [stare]
			if g:
				# the publication could have changed between stare.json and opkg update: stare.json (signed) is requested once more.
				noua, cod = descarca_stare(adresa, citeste_netrc(radacina) if canal == 'proba' else None)
				if cod is None and noua.get('canal') in (None, canal):
					stari.append(noua)
					if not verifica_listele(radacina, surse, noua, c):
						semnata, g = noua, []
			if g:
				# 0.7.5 (FED): lists are put back to the signed ones from before (copy from _opkg_update), they are not
				# deleted; the remembered fingerprints of this base are also from a signed stare.json.
				tinute = _amprente_tinute(radacina)
				if tinute.get('canal') == canal and tinute.get('baza') == baza:
					stari.append(tinute)
				sterse, puse = pune_la_loc_sau_sterge(radacina, surse, stari, c)
				return {'stare': NESEMNATA, 'eroare': curata('; '.join(g[:3])), 'sterse': sterse, 'puse_la_loc': puse}, None
			tine_minte_indexurile(radacina, canal, baza, semnata)
			if repara:
				try:
					from Components import HdsOpkgOrfane, HdsPluginuriImagine
					from Components.HdsPluginPolicy import PROTECTED
					protejate = set(HdsPluginuriImagine.pacheteImagine(radacina))
					if not protejate:
						raise OSError('inventarul pachetelor imaginii lipseste')
					protejate.update(PROTECTED)
					scoase = HdsOpkgOrfane.repara(radacina, c.status_file, c.info_dir, protejate,
						(c.lock_file,) + LACATE_OPKG)
					if scoase:
						self._jurnal('repara imaginea: intrari externe fara fisiere info scoase: ' + ', '.join(scoase))
				except (ImportError, OSError) as exc:
					self._jurnal('repara imaginea: intrarile opkg au ramas neschimbate: %s' % type(exc).__name__)
			return rezultat_din_liste(radacina, surse, semnata, c, repara=repara), semnata

		def gata(rez, eroare):
			if generatie != self._generatie_cautare or self.faza != 'caut':
				return
			if rez and not eroare:
				rezultat, semnata = rez
				if rezultat.get('stare') == NESEMNATA and 'puse_la_loc' in rezultat:
					sterse, puse = rezultat.pop('sterse'), rezultat.pop('puse_la_loc')
					self._jurnal('listele nu sunt cele semnate (%s); puse la loc cele de dinainte: %s; sterse: %s' % (
						rezultat.get('eroare'), ', '.join(puse) or '-', ', '.join(sterse) or '-'))
					if self._reincearca_cautarea(rezultat):
						return
				self._semnat = {'stare': semnata} if semnata is not None else None
				return self._cautare_gata(rezultat)
			self._cautare_gata({'stare': EROARE, 'eroare': curata(eroare)})
		self._lucrare(calculeaza, gata)

	def _reincearca_cautarea(self, rezultat):
		"""0.7.5 (FED): lists did not match signed stare.json (feed is usually being republished right now): once
		per search, the whole search resumes after REINCERCARE_LISTE_MS, with the signed lists from before on disk;
		until then the step is visible, not "unsigned". False when already retried or cannot be scheduled."""
		if self._reincercare_liste:
			return False
		fabrica = self.fabrica_ceas
		if fabrica is None:
			try:
				from enigma import eTimer as fabrica
			except ImportError:
				return False

		def acum():
			self._ceas_liste = None
			self.faza = 'liber'
			if not self.cauta():
				# could not be started (another opkg is working): the result of the first attempt remains.
				self._cautare_gata(rezultat)
		t = fabrica()
		try:
			self._legatura_liste = t.timeout.connect(acum)
		except AttributeError:
			t.callback.append(acum)
		self._ceas_liste = t
		self._reincercare_liste = True
		self.pas = _t('Lista pachetelor se schimbă chiar acum pe server. Se reîncearcă în mai puțin de un minut...')
		self._jurnal('reincerc cautarea peste %d s' % (REINCERCARE_LISTE_MS // 1000))
		self._schimbat()
		t.start(REINCERCARE_LISTE_MS, True)
		return True

	def _cautare_gata(self, rezultat):
		self._reincercare_liste = False
		rezultat.setdefault('cautat_la', int(time.time()))
		self.rezultat = rezultat
		self.faza, self.pas, self.progres = 'liber', '', (0, 0)
		if rezultat.get('stare') == DISPONIBILA:
			nota_sunet = text_plan_sunet(rezultat.get('pachete') or [])
			if nota_sunet:
				self.mesaj = nota_sunet
		if self._semnat and rezultat.get('stare') in (DISPONIBILA, LA_ZI, IMAGINE_NOUA):
			anunturi.primeste_date(rezultat.pop('_anunt_important_date', None))
		# the reason for a failed search also enters the log (address without name and password, clean); without it, from a tester's
		# log one could only see "search: error".
		eroare = rezultat.get('eroare')
		self._jurnal('cautare: %s%s' % (rezultat.get('stare'), (' (%s)' % curata(eroare)[:200]) if eroare else ''))
		if rezultat.get('status'):
			# enigma2-hdsatelit is not installed in the opkg status: its state and status size, for whoever reads
			# the sent log.
			self._jurnal('pachetul principal: %s' % curata(rezultat['status'])[:200])
		self._schimbat()
		if self.rapid:
			self._rapid_dupa_cautare(rezultat)

	# ---- installation
	def instaleaza(self, actualizare=None):
		"""Install search plan: packages are downloaded and verified here (size and sha256 from signed stare.json,
		descarca_pachete), then `opkg install <file>`. `actualizare` (internal publication number, sent by the webpage
		along with the version it displays) must match the result, so an old browser page doesn't install
		something other than what it saw."""
		motiv = self.poate_porni()
		r = self.rezultat
		if not motiv and not r.get('poate_instala'):
			motiv = _t('Nu este nimic de instalat sau actualizarea nu se poate instala din meniu.')
		if not motiv and actualizare is not None and actualizare != (r.get('server') or {}).get('actualizare'):
			motiv = _t('Starea s-a schimbat între timp. Caută din nou.')
		nume = [p['nume'] for p in r.get('pachete') or [] if P.nume_valid(p['nume'])]
		from Components.Ipkg import opkgArguments
		if not motiv and (not nume or opkgArguments('upgrade', nume) is None):
			motiv = _t('Un nume de pachet nu este valid. Nu se instalează.')
		if motiv:
			self.mesaj = motiv
			self._schimbat()
			return False
		intrari, problema = pachete_semnate(self._semnat, r)
		if not problema:
			problema = pachete_straine(intrari, P.citeste_configurarea(self.radacina).arhitecturi)
		if problema:
			self._jurnal('instalare refuzata: %s' % problema)
			self.mesaj = ''
			self.rezultat = dict(r, stare=NESEMNATA, poate_instala=False, eroare=curata(problema))
			self._schimbat()
			return False
		self.mesaj = _t(TEXT_INSTALARE)
		self._de_instalat = list(r.get('pachete') or [])
		self.faza, self.pas, self.progres = 'instalez', _t('Se descarcă și se verifică pachetele...'), (0, len(nume))
		self._lista_ipkg = []
		self._schimbat()
		canal = self.canal
		credentiale = citeste_netrc(self.radacina) if canal == 'proba' else None
		adresa = '%s/%s/%s' % (ADRESA_FEED, canal, self._baza_feed)
		# for the log sent by testers: what is installed over what, on which image and channel.
		img = imaginea(self.radacina)
		self._jurnal('actualizarea %s (publicarea %s, canalul %s) peste %s, imaginea de baza %s' % (
			(r.get('server') or {}).get('versiune') or '?', (r.get('server') or {}).get('actualizare'), canal,
			img.get('versiune') or '?', img.get('baza') or '?'))
		# packages left unconfigured from before (None = unknown): only they can be the reason for a non-zero opkg code after
		# an installation whose packages all have the new version.
		try:
			self._neconfigurate_inainte = P.pachete_neconfigurate(self.radacina)
		except Exception as e:
			self._neconfigurate_inainte = None
			self._jurnal('pachetele neconfigurate nu se pot citi: %s' % curata(e))
		if self._neconfigurate_inainte:
			self._jurnal('pachete neconfigurate in receptor (opkg le configureaza din nou la sfarsit): %s' %
				', '.join(self._neconfigurate_inainte))
		self._jurnal('descarc si verific: %s' % ' '.join('%s %s' % (x['nume'], x['versiune']) for x in intrari))
		# 0.7.8 (RPR8): packages reinstalled for deleted files and what was missing from them.
		rep = r.get('reparatie') or {}
		reparate = [n for n in rep.get('pachete') or [] if n in nume]
		# only those reinstalled with the same version keep the protected files (updated ones receive the new files).
		reinstalate = [n for n in rep.get('reinstalate') or [] if n in nume]
		self._ocrotite = None
		self._repara_principal = PACHET_PRINCIPAL in reinstalate
		if reparate:
			self._jurnal('repara imaginea: pun la loc %s (reinstalate: %s); lipseau %s fisiere: %s' % (', '.join(reparate),
				', '.join(reinstalate) or '-', rep.get('numar'),
				', '.join(c for n in reparate for c in (rep.get('lipsa') or {}).get(n, [])[:10])))
		radacina = self.radacina

		def descarca():
			_nevoie, problema = verifica_loc_radacina(self._semnat, r, radacina)
			if problema:
				return None, problema
			rez = descarca_pachete(intrari, adresa, credentiale)
			if rez[1] is None and (PACHET_PRINCIPAL in nume or "hdsatelit-skin" in nume):
				try:
					from Components import HdsPersonalizari
					HdsPersonalizari.pregateste(radacina)
				except ImportError:
					pass
				except Exception as error:
					self._jurnal("personalizari: %s" % type(error).__name__)
					return None, ("personalizari", type(error).__name__)
			if reinstalate and rez[1] is None:
				# settings from /etc of reinstalled packages and test repairs remain as they are (after opkg they are put back).
				self._ocrotite = copiaza_ocrotite(radacina, P.citeste_configurarea(radacina), reinstalate)
			return rez

		def gata(rez, eroare):
			cai, problema = rez if rez and not eroare else (None, ('descarcare', curata(eroare)))
			if problema:
				return self._descarcare_cazuta(problema, nume)
			if self._ocrotite is not None:
				self._jurnal('repara imaginea: %d fisiere ocrotite (din /etc si ale probelor), %d .pyc lipsa raman lipsa' % (
					len(self._ocrotite['copii']), len(self._ocrotite['pyc'])))
			self._porneste_opkg(cai, nume)
		self._lucrare(descarca, gata)
		return True

	def _descarcare_cazuta(self, problema, nume):
		"""Packages do not reach opkg: one is not the signed one (UNSIGNED), they do not fit or did not download."""
		fel, detaliu = problema
		goleste_dosarul()
		if self._ocrotite is not None:
			# opkg did not start: copies of protected files are no longer needed.
			pune_inapoi_ocrotite(self._ocrotite, self.radacina)
			self._ocrotite = None
		self._jurnal('pachetele nu se instaleaza (%s): %s' % (fel, detaliu))
		self.faza, self.pas, self.progres = 'liber', '', (0, 0)
		if fel == 'nesemnat':
			self.mesaj = ''
			self.rezultat = dict(self.rezultat, stare=NESEMNATA, poate_instala=False, eroare=curata(detaliu))
		else:
			motiv = _text_refuz_loc(fel, detaliu)
			self.rezultat = dict(self.rezultat, stare='eroare-instalare', poate_instala=False, ramase=list(nume))
			self.mesaj = text_eroare_instalare(motiv)
		self._sfarsit_rapid('pachetele nu s-au instalat (%s)' % fel)
		self._schimbat()

	def _porneste_opkg(self, cai, nume):
		"""opkg install on verified packages (files from DOSAR_PACHETE)"""
		from Components.Ipkg import IpkgComponent
		if any(p.get('reinstaleaza') for p in self._de_instalat or []):
			argumente = argumente_instalare(cai, reinstaleaza=True, radacina=self.radacina,
				ignorate=self.rezultat.get('conflicte_pluginuri') or ())
		else:
			argumente = argumente_instalare(cai, radacina=self.radacina,
				ignorate=self.rezultat.get('conflicte_pluginuri') or ())
		if argumente is None:
			return self._descarcare_cazuta(('descarcare', 'opkg nu primeste pachetele descarcate'), nume)
		try:
			from Components import HdsLimbaRestaurare
			# Before any package disappears, remember what the user had.
			HdsLimbaRestaurare.pastreaza(self.radacina, HdsLimbaRestaurare._aleasa())
		except Exception as e:
			return self._descarcare_cazuta(('descarcare', 'Limba nu se poate pastra: %s' % e), nume)
		try:
			from Components import HdsParteaDoua
			if HdsParteaDoua.citesteConf(self.radacina) and HdsParteaDoua.radacinaNand(self.radacina):
				self._partea_doua_lacat = HdsParteaDoua.ocupaOperatia(self.radacina)
				if self._partea_doua_lacat is None:
					return self._descarcare_cazuta(('descarcare', _t('Partea a doua de pe stick este in lucru.')), nume)
			self._partea_doua_detasa = HdsParteaDoua.detaseazaPentruBaza(self.radacina)
		except ImportError:
			pass
		except Exception as e:
			try:
				HdsParteaDoua.dupaActualizareaBazei(self.radacina, actualizeaza=False)
			except Exception as eroare:
				self._jurnal('refacerea legaturilor spre stick: %s' % eroare)
			self._elibereaza_lacatul_partii_doua()
			return self._descarcare_cazuta(('descarcare', 'Legaturile spre stick nu se pot detasa: %s' % e), nume)
		self.pas = _t('Se pregătește instalarea...')
		self._schimbat()
		self._inlocuite = None
		self._verifica_si_ruleaza_opkg(cai, nume, argumente, a_doua=False)

	def _verifica_si_ruleaza_opkg(self, cai, nume, argumente, a_doua):
		"""Read lists in the background and verify the root before each attempt."""
		semnat, radacina = self._semnat, self.radacina
		plan = {'pachete': [dict(p) for p in self._de_instalat]}

		def gata(rez, eroare):
			_necesar, problema = rez if rez and not eroare else (None, ('loc-necunoscut', curata(eroare)))
			if problema:
				return self._refuz_loc_inainte_opkg(problema, nume, a_doua)
			if a_doua:
				self._ruleaza_opkg(cai, nume, argumente, a_doua)
			else:
				self._descarca_dependintele(cai, nume, argumente)
		self._lucrare(lambda: verifica_loc_radacina(semnat, plan, radacina), gata)

	def _descarca_dependintele(self, cai, nume, argumente, coborare=False, reluat=False):
		"""Opkg also brings dependencies into cache before the first write of the update.

		Ipkg can resume interrupted download, without repeating any postinst.
		Main packages are already local and verified by the signed download.
		reluat: this is the single retry after a stale install request was dropped.
		"""
		from Components.Ipkg import IpkgComponent
		ipkg = self._ipkg = IpkgComponent()
		linii = []
		self.pas = _t('Se descarcă pachetele...')
		self._schimbat()

		def eveniment(e, param):
			if self._ipkg is not ipkg:
				return
			if e == IpkgComponent.EVENT_LINE:
				linii.append(curata(param))
				self._jurnal(param)
			elif e == IpkgComponent.EVENT_DONE:
				ipkg.removeCallback(eveniment)
				self._ipkg = None
				if param:
					if not coborare and not oprit_de_semnal(param) and downgrade_cerute(linii):
						self._lista_ipkg = linii
						return self._incearca_coborarea(cai, nume, param, descarcare=True)
					refuz = ('descarcare', motiv_eroare(linii, implicit=_t('Nu s-au putut descărca pachetele.')))
					if not reluat and not oprit_de_semnal(param) and self._scoate_cererea_veche(linii, nume,
							lambda: self._descarca_dependintele(cai, nume, argumente, coborare, reluat=True),
							lambda: self._refuz_loc_inainte_opkg(refuz, nume, False)):
						return
					return self._refuz_loc_inainte_opkg(refuz, nume, False)
				self._ruleaza_opkg(cai, nume, argumente, False)
		ipkg.addCallback(eveniment)
		ipkg.setCurrentCommand(IpkgComponent.CMD_INSTALL)
		try:
			ipkg.runCmd([argumente[0], '--download-only'] + list(argumente[1:]))
		except Exception as e:
			ipkg.removeCallback(eveniment)
			self._ipkg = None
			self._refuz_loc_inainte_opkg(('descarcare', curata(e)), nume, False)

	def _scoate_cererea_veche(self, linii, nume, reia, renunta):
		"""A failed install from outside our menu leaves its request in the opkg status (install prefer not-installed).
		When its dependency or its source is missing, libsolv refuses every later transaction, this update included
		(LOT2212F, AS748). Nothing was written yet: drop only the request opkg named, never a package of the update, and
		download once more. False when opkg failed for another reason."""
		try:
			from Components import HdsOpkgOrfane as O
		except ImportError:
			return False
		cereri, blocaje = O.fara_sursa(linii, nume), O.cereri_blocate(linii)
		if not cereri and not blocaje:
			return False
		radacina = self.radacina
		self._lucrare(lambda: O.curata_cereri(radacina, cereri, self._jurnal, blocaje, tuple(nume)),
			lambda scoase, eroare: reia() if scoase and not eroare else renunta())
		return True

	def _ruleaza_opkg(self, cai, nume, argumente, a_doua):
		"""Run opkg with the given arguments; at the end verify the installation (_after_installation) or, only once, when
		opkg requests to downgrade a foreign package to the version from the HD Satelit feed, run the same verified
		packages again with --force-downgrade (_try_downgrade). The installation in progress and guard flags remain between
		the two attempts."""
		from Components.Ipkg import IpkgComponent
		ipkg = self._ipkg = IpkgComponent()
		facute = set()
		self._lista_ipkg = []
		configurare = [False]
		self._configurare_cazuta = False
		token_configurare = self._configurare_255_token = object()
		plan_configurare = [dict(p) for p in self._de_instalat]

		def eveniment(e, param):
			if e == IpkgComponent.EVENT_LINE:
				self._lista_ipkg.append(curata(param))
				self._jurnal(param)
				fel, text = P.linie_jurnal(curata(param))
				# the step shows only what opkg does (installing, configuring); an error (and of another package in the
				# receiver) remains in the log, and the result is stated by the message at the end.
				if text and fel == 'pas':
					self.pas = curata(text)
				m = re.match(r'^(?:Upgrading|Installing|Configuring) (\S+?)\.?(?:\s|$)', param or '')
				if m and m.group(1) in nume and param.startswith('Configuring'):
					facute.add(m.group(1))
				self.progres = (len(facute), len(nume))
				self._schimbat()
			elif e == IpkgComponent.EVENT_DONE:
				ipkg.removeCallback(eveniment)
				self._ipkg = None
				if param == 255 and not configurare[0] and not downgrade_cerute(self._lista_ipkg):
					configurare[0] = True
					def pregatit(pachete, eroare):
						if self._configurare_255_token is not token_configurare:
							return
						if eroare is not None or not pachete:
							self._sfarsit_opkg()
							return self._dupa_instalare(param)
						self._jurnal('opkg configure dupa cod 255: %s' % ', '.join(pachete))
						self._ipkg = ipkg
						ipkg.addCallback(eveniment)
						try:
							ipkg.runCmd(['configure'] + pachete)
						except Exception as eroare:
							ipkg.removeCallback(eveniment)
							self._ipkg = None
							self._configurare_cazuta = True
							self._jurnal('opkg configure: %s' % curata(eroare))
							self._sfarsit_opkg()
							self._dupa_instalare(255)
					self._lucrare(lambda: de_configurat_dupa_255(plan_configurare, self.radacina), pregatit)
					return
				if configurare[0]:
					self._configurare_cazuta = param != 0
					# The verdict also keeps the errors of the first installation, after re-reading the status.
					if param == 0:
						param = 255
				# opkg requested a package downgrade: it might be a foreign package over an HD package name
				# Satelit (downgrade_straine); signs remain until the second attempt is decided. Not after a signal:
				# then files can be mixed, and the sign must remain (below)
				if not a_doua and param != 0 and not oprit_de_semnal(param) and downgrade_cerute(self._lista_ipkg):
					return self._incearca_coborarea(cai, nume, param)
				# opkg exited on its own: the result is confirmed by the check below, so the flag is no longer needed. Stopped
				# by an external signal (oprit_de_semnal): the flag remains, the startup program finishes the update.
				if oprit_de_semnal(param):
					self._sfarsit_opkg(pastreaza_semnul=param)
				else:
					self._sfarsit_opkg()
				self._dupa_instalare(param)
		ipkg.addCallback(eveniment)
		if not a_doua:
			self._inceput_opkg()
		self._jurnal('opkg %s' % ' '.join(argumente))
		ipkg.setCurrentCommand(IpkgComponent.CMD_INSTALL)
		try:
			ipkg.runCmd(argumente)
		except Exception as e:
			ipkg.removeCallback(eveniment)
			self._ipkg = None
			self._sfarsit_opkg()
			self._refa_legaturile_partii_doua()
			self._elibereaza_lacatul_partii_doua()
			self._partea_doua_detasa = False
			return self._descarcare_cazuta(('descarcare', curata(e)), nume)

	def _refuz_loc_inainte_opkg(self, problema, nume, a_doua):
		"""Rebuilds links and releases locks even after the second attempt."""
		if a_doua:
			self._sfarsit_opkg()
			self._jurnal('a doua incercare oprita: %s' % problema[1])
			# The first attempt may have changed packages; keep its result.
			return self._dupa_instalare(255, refuz_spatiu=problema[0])
		self._refa_legaturile_partii_doua()
		self._elibereaza_lacatul_partii_doua()
		self._partea_doua_detasa = False
		return self._descarcare_cazuta(problema, nume)

	def _incearca_coborarea(self, cai, nume, cod, descarcare=False):
		"""opkg exited with `code` and requested a downgrade: on a thread, verify in the signed feed lists that all
		downgrades are foreign packages brought to the HD Satelit version (downgrade_straine); then, the same verified
		packages are reinstalled with --force-downgrade, otherwise the first attempt's result remains."""
		radacina = self.radacina
		linii = list(self._lista_ipkg)

		def calculeaza():
			conf = P.citeste_configurarea(radacina)
			_canal, surse, _baza = canalul(radacina, conf)
			return downgrade_straine(linii, pachete_din_feed(radacina, surse, conf), instalate(radacina, conf),
				conf.arhitecturi)

		def gata(rez, eroare):
			inlocuite, motiv = rez if rez and not eroare else (None, curata(eroare))
			argumente = None
			if inlocuite:
				argumente = argumente_instalare(cai, reinstaleaza=any(p.get('reinstaleaza') for p in self._de_instalat or []),
					downgrade=True, radacina=self.radacina, ignorate=self.rezultat.get('conflicte_pluginuri') or ())
				if argumente is None:
					motiv = 'opkg nu primeste pachetele descarcate'
			if not argumente:
				self._jurnal('fara a doua incercare: %s' % motiv)
				if descarcare:
					return self._refuz_loc_inainte_opkg(('descarcare', motiv), nume, False)
				self._sfarsit_opkg()
				return self._dupa_instalare(cod)
			self._inlocuite = inlocuite
			self._jurnal('pachete puse din alt feed peste numele unor pachete HD Satelit, cu versiunea mai mare: %s; '
				'a doua incercare cu --force-downgrade' % ', '.join('%s %s -> %s' % x for x in inlocuite))
			self.pas = _t('Se pregătește instalarea...')
			self._schimbat()
			if descarcare:
				return self._descarca_dependintele(cai, nume, argumente, coborare=True)
			self._verifica_si_ruleaza_opkg(cai, nume, argumente, a_doua=True)
		self._lucrare(calculeaza, gata)

	def _inceput_opkg(self):
		"""Before opkg: flag on internal memory (tools/hds-actualizare-intrerupta.py finishes a stopped installation at
		boot) and the watchdog "busy" flag (do not restart the interface, long threshold for kernel freezes)."""
		try:
			from Components.HdsPluginPolicy import remember
			remember(self.radacina)
		except Exception as error:
			self._jurnal('optional plugin choices: %s' % error)
		if not scrie_semnul_in_curs((self.rezultat.get('server') or {}).get('versiune'), self._de_instalat, self.radacina):
			self._jurnal('semnul instalarii in curs nu se poate scrie')
		if getattr(self, '_repara_principal', False):
			# 0.7.8 (RPR8): opkg (eConsoleAppContainer) inherits the interface environment; preinst reads it.
			os.environ[MEDIU_REPARA] = '1'
			self._jurnal('repara imaginea: enigma2-hdsatelit cu aceeasi versiune, probele raman')
		try:
			from Components import HdsPaznic
			HdsPaznic.ocupat(CHEIE_PAZNIC, HdsPaznic.MOTIV_ACTUALIZARE, DURATA_PAZNIC_S)
		except Exception as e:
			print('[HdsActualizari] paznicul: %r' % (e,))

	def _sfarsit_opkg(self, pastreaza_semnul=None):
		"""The watchdog is free. The installation-in-progress flag is removed, unless opkg was stopped by a signal
		(pastreaza_semnul = its code): then it remains for tools/hds-actualizare-intrerupta.py."""
		os.environ.pop(MEDIU_REPARA, None)
		self._repara_principal = False
		if pastreaza_semnul:
			self._jurnal('opkg oprit de semnalul %d (nu a iesit singur): semnul instalarii ramane; actualizarea se '
				'termina la urmatoarea pornire a interfetei' % (pastreaza_semnul - 128))
		else:
			sterge_semnul_in_curs(self.radacina)
		try:
			from Components import HdsPaznic
			HdsPaznic.liber(CHEIE_PAZNIC)
		except Exception as e:
			print('[HdsActualizari] paznicul: %r' % (e,))

	def _refa_legaturile_partii_doua(self):
		if self._partea_doua_detasa:
			try:
				from Components import HdsParteaDoua
				return HdsParteaDoua.dupaActualizareaBazei(self.radacina, actualizeaza=False)
			except Exception as e:
				self._jurnal('refacerea legaturilor spre stick: %s' % curata(e))

	def _elibereaza_lacatul_partii_doua(self):
		if self._partea_doua_lacat is not None:
			try:
				from Components import HdsParteaDoua
				HdsParteaDoua.elibereazaOperatia(self._partea_doua_lacat)
			finally:
				self._partea_doua_lacat = None

	def _dupa_instalare(self, cod, refuz_spatiu=None):
		radacina = self.radacina
		planificate = self._de_instalat
		inainte = self._neconfigurate_inainte
		# 0.7.8 (RPR8): what was missing from the reinstalled packages for deleted files and copies of protected files.
		rep = self.rezultat.get('reparatie') or {}
		lipsa_rep = dict((n, (rep.get('lipsa') or {}).get(n, [])) for n in rep.get('pachete') or []
			if n in [p['nume'] for p in planificate])
		ocrotite, self._ocrotite = self._ocrotite, None

		def verifica():
			# Settings from /etc and test repairs back even after a crashed opkg.
			inapoi = None
			if ocrotite is not None:
				try:
					inapoi = pune_inapoi_ocrotite(ocrotite, radacina)
				except Exception as e:
					inapoi = curata(e)
			# Interrupted installs resume at startup, after package recovery.
			if not oprit_de_semnal(cod):
				try:
					from Components import HdsPersonalizari
					HdsPersonalizari.aplica(radacina)
				except ImportError:
					pass
				except Exception as error:
					self._jurnal("personalizari: %s" % type(error).__name__)
			# opkg status and new files on eMMC before any reboot: a hard reboot (watchdog, power) right after opkg
			# otherwise leaves an old or empty status, and after it, the search reported "up to date" on the old
			# version (09.11.2026, darog69, Ustym).
			try:
				os.sync()
			except (AttributeError, OSError):
				pass
			try:
				from Components.HdsPluginPolicy import apply
				apply(radacina)
			except Exception as error:
				self._jurnal('optional plugin removals: %s' % error)
			conf = P.citeste_configurarea(radacina)
			inst = instalate(radacina, conf)
			reparatie = None
			if lipsa_rep:
				try:
					reparatie = verifica_reparatia(radacina, conf, lipsa_rep, inst) + (inapoi,)
				except Exception as e:
					reparatie = ([], [], curata(e))
			elif inapoi is not None:
				reparatie = ([], [], inapoi)
			ramase = [p['nume'] for p in planificate if inst.get(p['nume']) != p['la']]
			try:
				straine = [n for n in P.pachete_neconfigurate(radacina, conf) if n not in ramase]
			except Exception:
				straine = None
			parte2 = (True, '')
			if self._partea_doua_detasa:
				try:
					from Components import HdsParteaDoua
					parte2 = HdsParteaDoua.dupaActualizareaBazei(radacina, actualizeaza=not ramase,
						lacat=self._partea_doua_lacat)
				except Exception as e:
					parte2 = (False, curata(e))
			return ramase, straine, parte2, reparatie

		def gata(rez, eroare):
			ramase, straine, parte2, reparatie = rez if rez and not eroare else (None, None, (False, ''), None)
			nota_rep = ''
			if reparatie is not None:
				puse, nepuse, inapoi = reparatie
				self._jurnal('repara imaginea: fisiere ocrotite puse inapoi: %s' % (inapoi if inapoi is not None else '-'))
				if lipsa_rep:
					self._jurnal('repara imaginea: puse la loc %d (%s); lipsesc inca %d (%s)' % (len(puse),
						', '.join(puse[:20]) or '-', len(nepuse), ', '.join(nepuse[:20]) or '-'))
					nota_rep = text_reparatie(puse, nepuse)
			limite = text_limite_reparatie(rep)
			if limite:
				nota_rep = (nota_rep + ' ' + limite).strip()
			# Even the status check can fail after a partial installation.
			self._refa_legaturile_partii_doua()
			self._elibereaza_lacatul_partii_doua()
			self._partea_doua_detasa = False
			# A package left unconfigured NOW, which was not so before (a dependency brought by installation, whose
			# postinst failed), is an installation error, not a foreign package.
			noi = None if straine is None or inainte is None else [n for n in straine if n not in inainte]
			straine = straine or []
			goleste_dosarul()
			# Packages downloaded by opkg (feed dependencies) are no longer needed: cache is in RAM (0.6.6).
			try:
				n = P.curata_cache(radacina)
				if n:
					self._jurnal('cache opkg: %s pachete sterse' % n)
			except Exception as e:
				self._jurnal('cache opkg: %s' % e)
			schimbat = len(ramase or []) < len(planificate)
			self.faza, self.progres = 'liber', (0, 0)
			# opkg progress can omit the revision. Trust only verified versions,
			# including when a different package failed.
			drivere = [p for p in planificate if (p.get('driver_placii') or _schimba_biblioteca_audio(p)) and
				ramase is not None and p['nume'] not in ramase]
			if drivere:
				self._driver_instalat = tuple(p['nume'] for p in drivere)
				self._boot_driver = _boot_id(radacina)
				if not scrie_semnul_driverului(self._driver_instalat, radacina):
					self._jurnal('nu am putut salva semnul driverului pe disc')
				for p in drivere:
					tip = 'driverul placii schimbat' if p.get('driver_placii') else 'biblioteca audio schimbata'
					self._jurnal('%s (%s %s -> %s): receptorul trebuie repornit' %
						(tip, p['nume'], p.get('de_la', '?'), p['la']))
			# Success = all plan packages at the new version (opkg status) and, when opkg does not exit with 0, only previously
			# unconfigured packages: opkg exits with 255 also when only the configuration of another package in the
			# receiver (foreign) fails, left that way from a previous installation, not the update.
			if eroare is None and ramase == [] and (cod == 0 or noi == []) and not getattr(self, '_configurare_cazuta', False):
				for line in jurnal_satbase(planificate):
					self._jurnal(line)
				self.pas = ''
				self.repornire = True
				self._repornire_ultimul_opkg = time.monotonic()
				self.rezultat = dict(self.rezultat, stare='instalata', poate_instala=False,
					avertismente=list(straine) if cod != 0 else [])
				self.mesaj = _text_instalata()
				if drivere:
					self.mesaj = text_driver_nou(radacina)
				if self._inlocuite:
					self.rezultat['inlocuite'] = [{'nume': n, 'de_la': d, 'la': l} for n, d, l in self._inlocuite]
					self.rezultat['nota_inlocuite'] = text_inlocuite(self._inlocuite)
					self.mesaj += ' ' + self.rezultat['nota_inlocuite']
				if not parte2[0]:
					self.mesaj += ' ' + _t('Partea a doua de pe stick nu s-a actualizat: %s') % parte2[1]
					self._jurnal('partea a doua: ' + parte2[1])
				if nota_rep:
					# 0.7.8 (RPR8): what the repair put back, and in the window before reboot.
					self.rezultat['nota_reparatie'] = nota_rep
					self._nota_reparatie = nota_rep
					self.mesaj = nota_rep + ' ' + self.mesaj if self.repara else self.mesaj + ' ' + nota_rep
				if cod != 0:
					self._jurnal('opkg a iesit cu %s, dar toate pachetele actualizarii au versiunea noua: instalarea e '
						'reusita; pachete neconfigurate in receptor (nu ale actualizarii): %s' % (cod,
						', '.join(straine) or 'niciunul'))
					# No. 105 (5), TODO 1094: "installation: code 255" comes from the installation script of a user-added
					# extension (the texts "No emu script to this image now", "Broken boxbranding..." are not in the
					# image nor in the OE layers), left unconfigured; opkg runs it again at the end of any installation.
					# The user finds out which extension it is, to remove or reinstall it; the update is not to blame.
					if straine:
						nota = _t('Extensia %s nu se poate configura pe această imagine; nu ține de actualizare.') % \
							', '.join(P.nume_scurt(n) if n.startswith(P.PREFIX) else n for n in straine[:3])
						self.rezultat['nota_straine'] = nota
						self.mesaj += ' ' + nota
			else:
				motiv = _text_refuz_loc(refuz_spatiu) if refuz_spatiu else \
					motiv_eroare(self._lista_ipkg, implicit=_t('Instalarea nu a reușit.'))
				self.pas = ''
				# Some package files have changed: the interface must be restarted anyway, before another operation. opkg
				# stopped by a signal did not write its status (packages appear unchanged), but files may be mixed:
				# reboot first starts the program that finishes the update (the flag remained).
				self.repornire = schimbat or oprit_de_semnal(cod)
				self.rezultat = dict(self.rezultat, stare='eroare-instalare', poate_instala=False,
					ramase=list(ramase or []))
				self.mesaj = text_eroare_instalare(motiv)
				if eroare is not None:
					self._jurnal('verificarea dupa opkg: %s' % curata(eroare))
				if noi:
					self._jurnal('pachete ramase neconfigurate dupa instalare (nu erau inainte): %s' % ', '.join(noi))
				vechi = [n for n in straine if n not in (noi or [])]
				if vechi:
					self._jurnal('pachete neconfigurate in receptor (nu ale actualizarii): %s' % ', '.join(vechi))
			self._jurnal('instalare: cod %s, ramase %s' % (cod, ramase))
			if self.rezultat.get('stare') == 'instalata':
				# 0.8.0 (AUT1): installed alone (or in standby): what changed is shown at the first use afterwards.
				nota_dupa_instalare(self)
			if self.repornire:
				self._armeaza_repornirea_in_standby()
			if self.rapid:
				# Only after a successful installation; a failed one (even with requested reboot) stops the fast mode.
				if self.rezultat.get('stare') == 'instalata':
					self.rapid_pas = 'repornesc'
					self.mesaj = text_driver_nou(radacina) if repornire_receptor_ceruta(radacina) else \
						_text_instalata(True)
					if self.rezultat.get('nota_inlocuite'):
						self.mesaj += ' ' + self.rezultat['nota_inlocuite']
					if self.rezultat.get('nota_straine'):
						self.mesaj += ' ' + self.rezultat['nota_straine']
					if nota_rep:
						self.mesaj = nota_rep + ' ' + self.mesaj
					self._programeaza_repornirea(REPORNIRE_RAPIDA_MS)
				else:
					self._sfarsit_rapid('instalare: %s' % self.rezultat.get('stare'))
			elif self.rezultat.get('stare') == 'instalata':
				# 0.7.8 (RIA): and after an installation started differently (web page Install, screen without web page).
				if self.porneste_repornirea('instalare'):
					# Text as on the fast mode path: board driver and installation notes (replaced packages, foreign
					# extension) are not lost under the reboot text.
					if repornire_receptor_ceruta(radacina):
						self.mesaj = text_driver_nou(radacina)
					if self.rezultat.get('nota_inlocuite'):
						self.mesaj += ' ' + self.rezultat['nota_inlocuite']
					if self.rezultat.get('nota_straine'):
						self.mesaj += ' ' + self.rezultat['nota_straine']
			self._schimbat()
		self._lucrare(verifica, gata)

	# ---- quick update (web page: quick update button)
	def actualizeazaRapid(self, reporneste):
		"""Search; if an update is to be installed, it installs it (publication number found by search) and restarts
		the interface with restart(la_refuz), all here. restart returns 'started' (TryQuitMainloop open; la_refuz()
		is called if it doesn't restart, i.e., the TV answered No), 'recording', 'working' or 'question'
		(restarting would ask the TV: retry at REINCERCARE_RAPIDA_MS) or '' (not possible). False, with message,
		when it doesn't start: another operation in progress, an installed update waiting for restart, fast mode
		already started."""
		if self.rapid:
			self.mesaj = _t('Actualizarea rapidă este deja în lucru.')
			self._schimbat()
			return False
		self.rapid, self.rapid_pas, self._reporneste_rapid = True, 'caut', reporneste
		self._jurnal('actualizare rapida: caut')
		# With synchronous test jobs, the whole path can finish before search() returns: nothing
		# changes here after it.
		if not self.cauta():
			self._sfarsit_rapid('cautarea nu a pornit')
			self._schimbat()
			return False
		return True

	def reparaImaginea(self, reporneste, tot=False):
		"""0.7.8 (RPR8) "Repair image" (screen, web page, assistant's repair-update operation): fast update with repair
		in plan (rezultat_din_liste, repara=True): search, reinstall from the signed feed the packages with deleted files
		(and the update, when one is to be installed), say what was put back and restart the interface with the
		usual countdown. Without anything to put back: "Image is intact." (or what cannot be put back), without
		installation and without reboot. tot=True (assistant's repair-update operation): and the update found, as before RPR8
		(actualizeazaRapid), plus missing files. False, with message, when it doesn't start (like actualizeazaRapid)."""
		if self.rapid:
			self.mesaj = _t('Actualizarea rapidă este deja în lucru.')
			self._schimbat()
			return False
		try:
			# RPT2212A: a broken theme file is put aside first, only missing files are put back
			from Components.HdsTemaRezerva import pregatesteRepararea
			pregatesteRepararea()
		except Exception as e:
			self._jurnal('repara imaginea: fisierul temei: %r' % (e,))
		self.repara, self._nota_reparatie = 'tot' if tot else 'imagine', ''
		self._jurnal('repara imaginea: pornita%s' % (' (cu actualizarea, asistenta)' if tot else ''))
		if not self.actualizeazaRapid(reporneste):
			self.repara = ''
			return False
		return True

	def _rapid_dupa_cautare(self, rezultat):
		rep = rezultat.get('reparatie') or {}
		# Assistant operation (repara='tot') and an update left halfway installs the full plan and without missing files.
		de_instalat = rezultat.get('stare') == DISPONIBILA and rezultat.get('poate_instala') and \
			(self.repara == 'tot' or bool(rezultat.get('reinstalare')))
		if self.repara and rezultat.get('stare') in (LA_ZI, DISPONIBILA, IMAGINE_NOUA) and not rep.get('pachete') and \
				not de_instalat and not rezultat.get('lista_rupta'):
			# Nothing to put back from the signed feed: nothing is installed (not even an update found in the meantime).
			nepuse = [c for n in (rep.get('sarite') or []) + (rep.get('fara_feed') or [])
				for c in (rep.get('lipsa') or {}).get(n, [])]
			if rep.get('sarite'):
				self._jurnal('repara imaginea: sarite (pornirea, nucleul, driverele, bibliotecile de baza): %s' %
					', '.join(rep['sarite']))
			if rep.get('fara_feed'):
				self._jurnal('repara imaginea: nu sunt in feedul semnat cu aceeasi versiune: %s' % ', '.join(rep['fara_feed']))
			limite = text_limite_reparatie(rep)
			self.mesaj = limite or _t(TEXT_REPARA_INTREAGA)
			self.rapid_pas = 'nepusa' if limite else 'intreaga'
			self._jurnal('repara imaginea: %s' % (limite if limite else 'imaginea e intreaga'))
			self._sfarsit_rapid('repara imaginea: nimic de pus la loc')
			self._schimbat()
			return
		if self.repara and rep.get('sarite'):
			self._jurnal('repara imaginea: sarite (pornirea, nucleul, driverele, bibliotecile de baza): %s' %
				', '.join(rep['sarite']))
		if rezultat.get('stare') != DISPONIBILA or not rezultat.get('poate_instala'):
			self._sfarsit_rapid('cautare: %s' % rezultat.get('stare'))
			self._schimbat()
			return
		if self._automat and rezultat.get('repornire_receptor'):
			# 0.8.0 (AUT1): board driver requires a full receiver reboot, and after it the standby return flag (from /tmp)
			# is lost: the receiver would start awake at night. It does not install alone; the notice remains.
			self._sfarsit_rapid('actualizarea automata: driverul placii cere repornirea receptorului, ramane anuntul')
			self._schimbat()
			return
		self.rapid_pas = 'instalez'
		if not self.instaleaza((rezultat.get('server') or {}).get('actualizare')):
			self._sfarsit_rapid('instalarea nu a pornit')
			self._schimbat()

	def _sfarsit_rapid(self, motiv):
		"""Fast mode stops, without reboot; rapid_pas remains."""
		if self.rapid:
			self._jurnal('actualizare rapida oprita: %s' % motiv)
		self.rapid, self._reporneste_rapid = False, None
		self.repara = ''
		self._automat = False
		if self._ceas_rapid is not None:
			self._ceas_rapid.stop()

	def _programeaza_repornirea(self, ms):
		"""A single timer for reboot, kept here (started again and from its call)."""
		if self._ceas_rapid is None:
			fabrica = self.fabrica_ceas
			if fabrica is None:
				from enigma import eTimer as fabrica
			t = fabrica()
			try:
				self._legatura_rapid = t.timeout.connect(self._incearca_repornirea)
			except AttributeError:
				t.callback.append(self._incearca_repornirea)
			self._ceas_rapid = t
		self._ceas_rapid.stop()
		self._ceas_rapid.start(int(ms), True)

	def _incearca_repornirea(self, fara_fereastra=False):
		if not self.rapid or self._fereastra is not None:
			return
		# 0.7.8 (RIA): first the wait reasons that the restart function doesn't see (timeshift, other opkg); awake,
		# window before restart (countdown or, on No, the question), which calls again with fara_fereastra
		motiv = motiv_asteptare(self.sesiunea(), self.radacina, self)
		if motiv:
			self._asteapta(motiv)
			self._schimbat()
			return
		if not fara_fereastra and self._fereastra_inainte():
			self._schimbat()
			return
		# In standby: standby return flag (without it the new interface started awake after a recording wait); awake: without
		# it, even when the update started from standby put it (HdsImagineOnline._feed_in_standby), and the user woke the
		# receiver in the meantime and saw the countdown (otherwise the new interface would return to standby by itself).
		if e_in_standby():
			semn = _scrie_semnul_standby()
		else:
			semn = None
			_sterge_semnul_standby(_cale_semnului_standby())
		f = self._reporneste_rapid

		def la_refuz(*a):
			_sterge_semnul_standby(semn)
			self._repornire_refuzata(*a)
		try:
			rez = f(la_refuz) if f is not None else ''
		except Exception as e:
			print('[HdsActualizari] repornirea rapida: %s' % e)
			rez = ''
		if rez != 'pornita':
			_sterge_semnul_standby(semn)
		if rez == 'pornita':
			self.rapid_pas = 'repornesc'
			receptor = _ultima_repornire_receptor()
			self.mesaj = ((self._nota_reparatie + ' ') if self._nota_reparatie else '') + \
				_text_repornire(2 if receptor else 3)
			self._jurnal('actualizare rapida: repornesc %s' % ('receptorul' if receptor else 'interfata'))
		elif rez in TEXTE_ASTEPTARE:
			self._asteapta(rez)
		else:
			self._sfarsit_rapid('repornirea nu s-a putut porni')
			self.mesaj = text_pana_la_repornire(self)
		self._schimbat()

	def _asteapta(self, motiv):
		"""Reboot waits (TEXTE_ASTEPTARE): text on screen and web, again at REINCERCARE_RAPIDA_MS; 0.7.8 (RIA):
		at a new reason, once, and on TV (awake, not over an open question)."""
		nou = motiv != self.rapid_pas
		if nou:
			self._jurnal('actualizare rapida: repornirea asteapta (%s)' % motiv)
		self.rapid_pas = motiv
		self.mesaj = _text_asteptare(self, motiv)
		if nou and motiv != 'intrebare' and not e_in_standby():
			s = self.sesiunea()
			if s is not None:
				try:
					from Screens.MessageBox import MessageBox
					s.open(MessageBox, self.mesaj, type=MessageBox.TYPE_INFO, timeout=ANUNT_S,
						title=_t('Actualizare software'))
				except Exception as e:
					self._jurnal('anuntul asteptarii: %s' % curata(e))
		self._programeaza_repornirea(REINCERCARE_RAPIDA_MS)

	# ---- 0.7.8 (RIA): auto-reboot after any installed update (see NUMARATOARE_S)
	def sesiunea(self):
		"""enigma2 session for windows on the TV; None on PC (tests provide self.session)"""
		return self.sesiune if self.sesiune is not None else _sesiune_globala()

	def porneste_repornirea(self, motiv, reporneste=None):
		"""After an update installed other than via fast mode (reason: 'installation', 'extensions'): same path as
		the fast mode reboot step (web page follows it the same way). True when it started; False when fast mode is
		already working or there is no reboot function (then what was there remains: button, question, standby net)."""
		self._repornire_ultimul_opkg = time.monotonic()
		if self.rapid:
			return False
		f = reporneste or _reporneste_implicit(self.sesiunea)
		if f is None:
			return False
		self.repornire = True
		if not self._standby_armat:
			# HB7 net for a refused reboot (No, EXIT); after Software Update it is already armed.
			self._armeaza_repornirea_in_standby()
		self.rapid, self.rapid_pas, self._reporneste_rapid = True, 'repornesc', f
		self.mesaj = _text_instalata(True)
		self._jurnal('repornirea singura dupa actualizare (%s)' % motiv)
		self._programeaza_repornirea(REPORNIRE_RAPIDA_MS)
		self._schimbat()
		return True

	def _fereastra_inainte(self):
		"""Awake, with session: countdown (Yes) or question (No) before reboot; True when it opened. In
		standby or without session (old tests): False, reboot continues as before."""
		if e_in_standby():
			return False
		s = self.sesiunea()
		if s is None:
			return False
		cod = _cod_repornire(s)
		try:
			from Screens.MessageBox import MessageBox
			# 0.7.8 (RPR8): above, what the repair put back.
			nota = self._nota_reparatie + '\n' if self._nota_reparatie else ''
			if repornire_singura():
				text = nota + _text_repornire(cod)
				self.rapid_pas, self.mesaj = 'repornesc', text
				# Screen title (translated) instead of "Message": the user sees where the reboot comes from.
				self._fereastra = s.openWithCallback(self._dupa_numaratoare, MessageBox, text, type=MessageBox.TYPE_INFO,
					timeout=NUMARATOARE_S, title=_t('Actualizare software'))
				self._jurnal('actualizare rapida: numaratoarea de %s s inainte de repornire' % NUMARATOARE_S)
			else:
				intrebare = _t('Repornești receptorul acum?') if cod == 2 else _t('Repornești interfața acum?')
				self.rapid_pas, self.mesaj = 'intrebare', _t(TEXTE_ASTEPTARE['intrebare'])
				explicatie = text_driver_nou(self.radacina) if cod == 2 and repornire_receptor_ceruta(self.radacina) \
					else _t('Actualizarea s-a instalat.')
				if cod == 2 and repornire_receptor_ceruta(self.radacina):
					self.mesaj = nota + explicatie + '\n' + intrebare
				self._fereastra = s.openWithCallback(self._dupa_intrebare, MessageBox, nota + explicatie +
					'\n' + intrebare, type=MessageBox.TYPE_YESNO, default=True, title=_t('Actualizare software'))
				self._jurnal('actualizare rapida: intreb pe televizor (repornirea singura e oprita din setari)')
		except Exception as e:
			self._fereastra = None
			self._jurnal('fereastra dinaintea repornirii: %s' % curata(e))
			return False
		if self._fereastra is None:
			# An openWithCallback without returned window (tests) takes the place with a flag.
			self._fereastra = True
		return True

	def _dupa_numaratoare(self, raspuns=None, *_a):
		"""OK or time passed: reboot now (waiting reasons are checked again). EXIT: like No to question
		(rapid_pas 'refused', which enigma2-hdsatelit's postinst also knows): reboot remains for the next
		entry into standby (HB7 net, armed at installation), without another window."""
		self._fereastra = None
		if not self.rapid:
			return
		if raspuns is False:
			self._jurnal('actualizare rapida: numaratoarea oprita pe televizor (EXIT)')
			self._repornire_refuzata()
			return
		self._incearca_repornirea(fara_fereastra=True)

	def _dupa_intrebare(self, da=None, *_a):
		self._fereastra = None
		if not self.rapid:
			return
		if not da:
			self._repornire_refuzata()
			return
		self._incearca_repornirea(fara_fereastra=True)

	def _repornire_refuzata(self, *_a):
		"""TryQuitMainloop closed without reboot: No was answered on TV."""
		if not self.rapid:
			return
		self._sfarsit_rapid('repornirea refuzata pe televizor')
		self.rapid_pas = 'refuzata'
		self.mesaj = _t('Repornirea a fost refuzată pe televizor. Actualizarea se folosește după ce repornești interfața.')
		if repornire_receptor_ceruta(self.radacina):
			self.mesaj = text_driver_nou(self.radacina)
		elif _dream_oaspete():
			self.mesaj = _text_instalata()
		self._schimbat()

	# ---- 0.7.8 (HB7): interface not restarted after installation is restarted in standby
	def _armeaza_repornirea_in_standby(self):
		"""After an installation that requires reboot: at every entry into standby (a single link on boot), as long
		as reboot is still requested, its timer starts. Installed even in standby (HdsImagineOnline._feed_in_standby):
		timer starts now; fast mode restarts anyway earlier, and the timer leaves it alone (_repornire_in_standby)."""
		if not self._standby_armat:
			try:
				from Components.config import config
				config.misc.standbyCounter.addNotifier(self._la_standby, initial_call=False)
				self._standby_armat = True
			except Exception as e:
				self._jurnal('repornirea in standby: %s' % curata(e))
		if e_in_standby():
			self._programeaza_standby(STANDBY_REPORNIRE_MS)

	def _la_standby(self, *_a):
		if self.repornire:
			self._programeaza_standby(STANDBY_REPORNIRE_MS)

	def _programeaza_standby(self, ms):
		if self._ceas_standby is None:
			fabrica = self.fabrica_ceas
			if fabrica is None:
				from enigma import eTimer as fabrica
			t = fabrica()
			try:
				self._legatura_standby = t.timeout.connect(self._repornire_in_standby)
			except AttributeError:
				t.callback.append(self._repornire_in_standby)
			self._ceas_standby = t
		self._ceas_standby.stop()
		self._ceas_standby.start(int(ms), True)

	def _repornire_in_standby(self):
		"""Standby timer: interface unrestarted after an update restarts here and returns to standby. Woken
		in the meantime: nothing (next entry into standby starts the timer again)."""
		if not self.repornire or not e_in_standby():
			return
		if motiv_asteptare(self.sesiunea(), self.radacina, self):
			self._programeaza_standby(STANDBY_REINCERCARE_MS)
			return
		# 0.7.8 (RIA): fast mode with window before reboot left open under standby (user entered standby during
		# countdown or question): standby timer restarts it, without message.
		if self.ocupat() or (self.rapid and self._fereastra is None):
			self._programeaza_standby(STANDBY_REINCERCARE_MS)
			return
		f = self.reporneste_standby or reporneste_din_standby
		try:
			rez = f()
		except Exception as e:
			self._jurnal('repornirea in standby: %s' % curata(e))
			rez = ''
		if rez == 'pornita':
			self._jurnal('actualizarea instalata asteapta repornirea: repornesc %s in standby' %
				('receptorul' if _ultima_repornire_receptor() else 'interfata'))
		elif rez in TEXTE_ASTEPTARE:
			self._jurnal('repornirea in standby asteapta (%s)' % rez)
			self._programeaza_standby(STANDBY_REINCERCARE_MS)
		else:
			self._jurnal('repornirea in standby nu s-a putut porni')

	# ---- for screen and web
	def _text_stare_public(self, img):
		"""Shared status for the receiver and web UI."""
		st = self.rezultat.get('stare')
		if st not in TEXTE_STARE:
			return ''
		text = _t(TEXTE_STARE[st])
		if st == IMAGINE_NOUA and self.rezultat.get('punte'):
			return text_la_zi_punte(img) or text
		if st == LA_ZI and linia((self.rezultat.get('server') or {}).get('baza')) == linia(img.get('baza')):
			punte = text_la_zi_punte(img)
			if punte:
				text = '%s %s' % (text, punte)
		return text

	def stare_publica(self):
		"""Status as JSON dict (web page and tests): no addresses, no passwords."""
		img = self._imaginea_publica()
		return {
			'faza': self.faza,
			'pas': self.pas,
			'progres': list(self.progres),
			'canal': self.canal if self.canal else canalul(self.radacina)[0],
			'imagine': img,
			'imagine_text': img['versiune'] or img['baza'] or '',
			'rezultat': self.rezultat,
			'text_stare': self._text_stare_public(img),
			'mesaj': self.mesaj,
			'personalizari': text_personalizari(self.radacina),
			'text_conflicte_pluginuri': text_conflicte_pluginuri(self.rezultat),
			'repornire': self.repornire,
			# Keep the driver's installation marker independent of the guest restart policy.
			'repornire_receptor': bool(self.repornire and (repornire_receptor_ceruta(self.radacina) or _dream_oaspete())),
			# Result of an update stopped halfway, finished (or not) at boot.
			'reparare': self.reparare,
			'rapid': self.rapid,
			'rapid_pas': self.rapid_pas,
			# 0.7.8 (RPR8): "Repair image" in progress and result of last repair (FISIER_REPARA, remains after reboot).
			'repara': self.repara,
			'reparatie_ultima': citeste_reparatia(self.radacina).get('ultima'),
			'zilnic': zilnic_pornit(),
			# 0.8.0 (AUT1)
			'automat': automat_pornit(),
			'anunt_important': anunt_important_pornit(),
			'anunt': anunturi.public(),
			'jurnal': self.jurnal[-30:],
		}


actualizari = Actualizari()


# ---- 0.7.8 (HB7): restart of interface not restarted after installation (see STANDBY_REPORNIRE_MS)
def e_in_standby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def _repornire_sigura(sesiune, la_refuz=None):
	"""Reboot on fast mode path (Plugins/Extensions/HdsWebControl/actualizari_web.reporneste_rapid): 'started',
	why it waits ('recording', 'working', 'question') or '' when not possible."""
	from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
	return reporneste_rapid(lambda: sesiune)(la_refuz or (lambda *_a: None))


def reporneste_din_standby():
	"""Keep the return-to-standby marker only for an accepted restart."""
	from Screens import Standby
	sesiune = getattr(Standby.inStandby, 'session', None)
	if sesiune is None:
		return ''
	cale = _scrie_semnul_standby()

	def sterge(*_a):
		_sterge_semnul_standby(cale)
	rez = _repornire_sigura(sesiune, sterge)
	if rez != 'pornita':
		sterge()
	return rez


def reporneste_dupa_ecran_cazut(sesiune, nume='', repornire=None):
	"""mytest.py (handleScreenCrash): a screen that could not open while an installed update waits for reboot
	(new files on disk do not match old modules in memory). True = handled here: reboot started or waits for
	a recording, a job, or a question (its message, already translated); False = as before."""
	a = actualizari
	if not a.repornire or a.ocupat():
		return False
	try:
		rez = (repornire or _repornire_sigura)(sesiune)
	except Exception as e:
		a._jurnal('repornirea dupa ecranul cazut: %s' % curata(e))
		return False
	a._jurnal('ecranul %s a cazut cu actualizarea instalata si interfata nerepornita: repornirea %s' %
		(nume, rez or 'nu a pornit'))
	if rez == 'pornita':
		return True
	if rez in TEXTE_ASTEPTARE:
		a.mesaj = _text_asteptare(a, rez)
		try:
			from Screens.MessageBox import MessageBox
			sesiune.open(MessageBox, a.mesaj, type=MessageBox.TYPE_INFO, timeout=8)
		except Exception:
			pass
		a._schimbat()
		return True
	return False


def cere_repornirea_imaginii(motiv=''):
	"""0.7.8 (CM3): image program (enigma2-hdsatelit) changed on disk under the interface running on a different
	path than the menu update (an extension pulling it, with screen closed before reboot or from web page; a foreign
	panel that installs and re-reads plugins; assistant; command line): same state as after an installed
	update. Reboot is requested (screen and web page show and offer it, no other installation until then), interface
	restarts itself in standby and after a crashed screen (HB7). From Components/PluginComponent.py and
	Components/HdsExtensiiLucru.reincarcaPluginuri. True when state was set now. Do not discard."""
	a = actualizari
	try:
		a._repornire_ultimul_opkg = time.monotonic()
		if a.repornire:
			return False
		a.repornire = True
		if not a.mesaj:
			a.mesaj = _t(TEXT_IMAGINE_SCHIMBATA)
		a._jurnal('programul imaginii s-a schimbat pe disc sub interfata (%s): interfata trebuie repornita' % curata(motiv))
		a._armeaza_repornirea_in_standby()
		# 0.7.8 (RIA): and here the self-reboot after an installed update (awake window with countdown or, on
		# Self-reboot = No, question; wait after recording, timeshift or other opkg; in standby without message). Not
		# while a search or installation from Software Update is running: its end starts the reboot. Without reboot
		# function (no web page) or with fast mode already started, the above state remains.
		if a.faza == 'liber':
			a.porneste_repornirea('imagine')
		a._schimbat()
		return True
	except Exception as e:
		print('[HdsActualizari] repornirea dupa schimbarea programului imaginii: %r' % (e,))
		return False


# ---------------------------------------------------------------- daily check (notification only)

def anunt_important_pornit():
	try:
		return bool(config_actualizari().anunt_important.value)
	except Exception:
		return True


def _salveaza_anunt(nume, valoare):
	c = getattr(config_actualizari(), nume)
	c.value = valoare
	c.save()
	from Components.config import configfile
	configfile.save()


def seteaza_anunt_important(pornit):
	_salveaza_anunt('anunt_important', bool(pornit))
	anunturi.armeaza()
	actualizari._schimbat()
	return bool(pornit)


def date_anunt_important(stare, img, baza_feed):
	"""Only data from the already verified and signed state. New package for model,
	even if displayed version remained the same; never a reinstall announcement."""
	if not isinstance(stare, dict) or stare.get('important') is not True:
		return None
	texte = stare.get('anunt')
	if not isinstance(texte, dict) or not 1 <= len(texte) <= 40:
		return None
	if any(not isinstance(k, str) or not re.match(r'^[a-z]{2,3}$', k) or
			not isinstance(v, str) or not v.strip() or len(v) > 700 or
			any(ord(ch) < 32 and ch != '\n' for ch in v) for k, v in texte.items()):
		return None
	n = stare.get('actualizare')
	if type(n) is not int or not 1 <= n <= 999 or not img.get('pachet') or not img.get('baza'):
		return None
	if motiv_baza(stare, baza_feed or img['baza'], img['baza']) or imagine_noua_pentru(stare, img.get('arhitecturi')):
		return None
	arh = set(img.get('arhitecturi') or [])
	pachete = [p for p in stare.get('pachete') or [] if isinstance(p, dict) and
		p.get('nume') == PACHET_PRINCIPAL and p.get('arhitectura') in arh and isinstance(p.get('versiune'), str)]
	if not pachete or any(P.compara_versiuni(p['versiune'], img['pachet']) <= 0 for p in pachete):
		return None
	cheie = '%s/%d/%s' % (stare.get('baza'), n, sorted(p['versiune'] for p in pachete)[0])
	return cheie, dict(texte)


class AnuntImportant(object):
	"""One announcement per release; only Later brings it back after a day.
	The timer checks viewing availability, without network and without zap binding."""
	def __init__(self):
		self.cheie = ''
		self.texte = {}
		self.ceas = None
		self._legatura = None
		self.fereastra = None
		self._pornita = ''

	def primeste(self, stare, img, baza_feed=None):
		self.primeste_date(date_anunt_important(stare, img, baza_feed))

	def primeste_date(self, date):
		self.cheie, self.texte = date if date else ('', {})
		self.armeaza()

	def _memorie(self):
		try:
			d = json.loads(config_actualizari().anunt_important_stare.value or '{}')
			return d if isinstance(d, dict) else {}
		except (ValueError, TypeError):
			return {}

	def _tine_minte(self, revino=0):
		_salveaza_anunt('anunt_important_stare', json.dumps({'cheie': self.cheie, 'revino': int(revino)}))

	def public(self):
		if not self.cheie or not anunt_important_pornit() or actualizari.repornire or self._pornita == self.cheie:
			return {}
		memorie = self._memorie()
		if memorie.get('cheie') == self.cheie:
			revino = memorie.get('revino')
			# After display, the web banner remains; postponement hides it here too for 24h.
			if isinstance(revino, (int, float)) and revino > _acum():
				return {}
		limba = (limba_noutati() or 'en').replace('-', '_').split('_')[0].lower()
		text = self.texte.get(limba) or self.texte.get('en')
		if not text:
			return {}
		return {'cheie': self.cheie, 'text': text, 'titlu': _t('Actualizare importantă'),
			'acum': _t('Actualizează acum'), 'amanare': _t('Mai târziu')}

	def armeaza(self):
		if self.ceas is not None:
			self.ceas.stop()
		if not self.cheie or not anunt_important_pornit() or self._pornita == self.cheie:
			return
		memorie = self._memorie()
		if memorie.get('cheie') == self.cheie and not memorie.get('revino'):
			return
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			try:
				self._legatura = self.ceas.timeout.connect(self.incearca)
			except AttributeError:
				self.ceas.callback.append(self.incearca)
		self.ceas.startLongTimer(30)

	def incearca(self):
		if self.ceas is not None:
			self.ceas.stop()
		memorie = self._memorie()
		if self.fereastra is not None or (memorie.get('cheie') == self.cheie and not memorie.get('revino')):
			return
		date = self.public()
		s = actualizari.sesiunea()
		try:
			from Screens.InfoBar import InfoBar
			poate = s is not None and s.current_dialog is InfoBar.instance and InfoBar.instance is not None and \
				getattr(s, 'in_exec', False) and s.nav.getCurrentlyPlayingServiceReference() is not None
			# PRIM2212: it is marked as seen when it opens, so a decided restart must not cut it
			import sys
			repornire = sys.modules.get('Components.HdsRepornireHotarata')
			if not date or not poate or e_in_standby() or actualizari.ocupat() or actualizari.rapid or \
					(repornire is not None and repornire.hotarata()) or motiv_asteptare(s, actualizari.radacina):
				return self.armeaza()
			from Screens.HdsActualizari import HdsAnuntActualizare
			cheie = self.cheie
			def inchis(*_args):
				self.fereastra = None
				self.armeaza()
			self.fereastra = s.openWithCallback(inchis, HdsAnuntActualizare, date['text'], cheie)
			if self.fereastra is not None:
				self._tine_minte()
			else:
				self.armeaza()
		except Exception as e:
			print('[HdsActualizari] anunt important: %r' % (e,))
			self.armeaza()

	def raspunde(self, actiune, cheie):
		if not cheie or cheie != self.cheie or not self.public():
			return False
		if actiune == 'amanare':
			self._tine_minte(_acum() + ZI)
			self.armeaza()
			return True
		if actiune != 'instaleaza':
			return False
		s = actualizari.sesiunea()
		if s is None or actualizari.ocupat() or actualizari.rapid or motiv_asteptare(s, actualizari.radacina):
			return False
		reporneste = _reporneste_implicit(actualizari.sesiunea)
		if reporneste is None or not actualizari.actualizeazaRapid(reporneste):
			return False
		self._pornita = self.cheie
		self._tine_minte()
		self.armeaza()
		return True


anunturi = AnuntImportant()


def text_anunt(stare, img, baza_feed=None):
	"""Daily announcement text, or None when there is nothing new to say; its key (announced only once). A version is
	new when it is higher (like in opkg) than the running version. baza_feed: of addresses (unique feed, motiv_baza)."""
	if motiv_baza(stare, baza_feed or img['baza'], img['baza']) == 'baza' or not img['versiune']:
		return None, None
	v = versiunea_receptorului(stare, img.get('arhitecturi'))
	if imagine_noua_pentru(stare, img.get('arhitecturi')):
		cheie = '%s/%s/imagine' % (stare['baza'], v)
		return _t('Actualizare software: pentru noutățile HD Satelit trebuie pusă imaginea nouă de la zero. Detalii '
			'în Actualizare software.'), cheie
	if P.compara_versiuni(v, img['versiune']) > 0:
		cheie = '%s/%s' % (stare['baza'], v)
		return _t('Actualizare software: este disponibilă versiunea %s. O instalezi din Actualizare software.') % v, cheie
	return None, None


def text_plan_sunet(plan):
	"""Old Novaler package has an offer with sound decoder repair."""
	prag = '1.0-20200622.r1.hds2'
	for p in plan:
		if p.get('nume') == 'maxytec-libs-3798mv200' and p.get('de_la') and p.get('la') and \
				P.compara_versiuni(p['de_la'], prag) < 0 and P.compara_versiuni(p['la'], prag) >= 0:
			return _t(TEXT_DOLBY_ACTUALIZARE)
	return ''


def text_anunt_sunet(stare, radacina='/', conf=None):
	"""From daily check on thread, only the signed offer of the known model."""
	if _model_scris(radacina) not in ('multibox', 'multiboxpro', 'multiboxse',
			'novaler4k', 'novaler4kpro', 'novaler4kse'):
		return None, None
	conf = conf or P.citeste_configurarea(radacina)
	oferte = [p for p in stare.get('pachete') or [] if p.get('nume') == 'maxytec-libs-3798mv200'
		and p.get('arhitectura') in conf.arhitecturi]
	if not oferte:
		return None, None
	vechi = instalate(radacina, conf).get('maxytec-libs-3798mv200')
	for p in oferte:
		nota = text_plan_sunet([{'nume': p['nume'], 'de_la': vechi, 'la': p.get('versiune')}])
		if nota:
			return nota, '%s/sunet/%s=%s' % (stare.get('baza'), p['nume'], p['versiune'])
	return None, None


def text_anunt_driver(stare, radacina='/', conf=None):
	"""0.7.7 (DRV): daily announcement for board driver, when version is already up to date (driver comes at search
	after 0.7.7 installation, without new version); (text, key) or (None, None). opkg status is read only when
	stare.json has a driver on the receiver architectures."""
	sunet = text_anunt_sunet(stare, radacina, conf)
	if sunet[0]:
		return sunet
	drv = drivere_din_stare(stare)
	if not drv:
		return None, None
	conf = conf or P.citeste_configurarea(radacina)
	if conf.arhitecturi and not any(e['arhitectura'] in conf.arhitecturi for e in drv):
		return None, None
	plan = planul_driverelor(stare, instalate(radacina, conf), conf.arhitecturi, radacina)
	if not plan:
		return None, None
	return _t(TEXT_DRIVER_DISPONIBIL), '%s/%s/drivere/%s' % (stare.get('baza'), versiunea_starii(stare),
		','.join(sorted('%s=%s' % (x['nume'], x['la']) for x in plan)))


def _acum():
	"""Current time (PC tests give another)"""
	return time.time()


def _monoton():
	"""Monotonic clock (time corrected at boot doesn't break it); tests give another."""
	try:
		return time.monotonic()
	except AttributeError:
		return time.time()


# 0.8.0 (AUT1): last key (any key, listener before all maps, which stops nothing) and message after an automatic
# installation, while waiting for the first key.
_TASTE = {'ultima': _monoton(), 'legat': False, 'nota': None, 'ceas': None, 'legatura': None}
# Listener priority: next to screen saver (Screens/ScreenSaver.py, Components/HdsOprireAutomata.py).
PRIO_TASTE = -0x7FFFFFFF


def leaga_tastele():
	"""Key listener (once per boot); without enigma (PC) nothing."""
	if _TASTE['legat']:
		return
	try:
		from enigma import eActionMap
		eActionMap.getInstance().bindAction('', PRIO_TASTE, _tasta)
		_TASTE['legat'] = True
	except Exception as e:
		print('[HdsActualizari] tastele: %r' % (e,))


def _tasta(key, flag):
	"""Remember time; with a message after an automatic installation pending, show it at NOTA_DUPA_TASTA_MS (so
	standby wake-up finishes). Do not stop key (0)."""
	_TASTE['ultima'] = _monoton()
	if _TASTE['nota'] is not None:
		try:
			if _TASTE['ceas'] is None:
				from enigma import eTimer
				t = eTimer()
				try:
					_TASTE['legatura'] = t.timeout.connect(arata_nota_automata)
				except AttributeError:
					t.callback.append(arata_nota_automata)
				_TASTE['ceas'] = t
			_TASTE['ceas'].start(NOTA_DUPA_TASTA_MS, True)
		except Exception as e:
			print('[HdsActualizari] mesajul actualizarii automate: %r' % (e,))
	return 0


def fara_taste_de():
	"""Seconds since last key (or since boot)."""
	return max(0, _monoton() - _TASTE['ultima'])


def noaptea(acum=None):
	"""True between ORE_NOAPTE (local time), only with clock set (year at least AN_MINIM)."""
	t = time.localtime(_acum() if acum is None else acum)
	return t.tm_year >= AN_MINIM and ORE_NOAPTE[0] <= t.tm_hour < ORE_NOAPTE[1]


def instalare_automata_posibila(a=None):
	"""Automatic updates started and fast update path available (web page reboot function)."""
	a = a or actualizari
	return automat_pornit() and _reporneste_implicit(a.sesiunea) is not None


def tine_minte_asteptarea(cheie):
	"""Time when version `cheie` was first seen (only with clock set), in config: remains across restarts"""
	try:
		c = config_actualizari().asteptare
		if (c.value or '').split(' ')[0] == cheie:
			return
		acum = _acum()
		if time.localtime(acum).tm_year < AN_MINIM:
			return
		c.value = '%s %d' % (cheie, int(acum))
		c.save()
	except Exception as e:
		print('[HdsActualizari] asteptarea actualizarii automate: %r' % (e,))


def asteapta_de_prea_mult():
	"""True when version to install alone waits for more than ASTEPTARE_MAX_S (opportunity doesn't come)."""
	try:
		cheie, cand = config_actualizari().asteptare.value.split(' ')
		v = _verificare[0] if _verificare else None
		if v is not None and v.de_instalat and v.de_instalat != cheie:
			return False
		return _acum() - int(cand) > ASTEPTARE_MAX_S
	except Exception:
		return False


def fereastra_feed_ascunsa():
	"""0.8.0 (AUT1): Components/HdsImagineOnline no longer opens window awake for a version from feed (it would
	ask): it installs automatic updates. Window returns when single installation failed for that version
	or waits too long (asteapta_de_prea_mult). Window for a new image remains."""
	try:
		if anunturi.cheie and anunt_important_pornit():
			return True
		if not instalare_automata_posibila():
			return False
		v = _verificare[0] if _verificare else None
		if v is not None and v.cazuta:
			return False
		return not asteapta_de_prea_mult()
	except Exception:
		return False


def text_nota_automata(versiune, randuri):
	""""I updated the receiver to version 0.8.1:" and at most MAX_RANDURI_NOTA lines from news, with bullets."""
	randuri = [r for r in randuri or [] if r][:MAX_RANDURI_NOTA]
	if not randuri:
		return _t('Am actualizat receptorul la versiunea %s.') % versiune
	return _t('Am actualizat receptorul la versiunea %s:') % versiune + '\n' + '\n'.join(u'• %s' % r for r in randuri)


def scrie_nota_automata(versiune, server, radacina='/', limba=None):
	"""Flag after auto-install: version and first lines of release notes (in receiver language), written
	atomically to internal memory (persists after reboot). True if written."""
	randuri = []
	for _v, rs in noutati(server or {}, limba):
		randuri.extend(rs)
		if len(randuri) >= MAX_RANDURI_NOTA:
			break
	d = {'versiune': curata(versiune or ''), 'randuri': [curata(r) for r in randuri[:MAX_RANDURI_NOTA]],
		'cand': int(_acum())}
	cale = _cale(radacina, FISIER_NOTA_AUTOMATA)
	try:
		dosar = os.path.dirname(cale)
		if not os.path.isdir(dosar):
			os.makedirs(dosar)
		with open(cale + '.nou', 'w', encoding='utf-8') as f:
			json.dump(d, f, ensure_ascii=False)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + '.nou', cale)
		return True
	except Exception as e:
		print('[HdsActualizari] semnul actualizarii automate: %r' % (e,))
		return False


def nota_dupa_instalare(a, versiune=None):
	"""From _after_install, on successful install: message flag when auto-update started or
	receiver is in standby (unattended). True if written."""
	automata, a._automat = a._automat, False
	if not automata and not e_in_standby():
		return False
	server = (a.rezultat or {}).get('server') or {}
	v = versiune or server.get('versiune') or ''
	if not v:
		return False
	a._jurnal('actualizarea %s instalata singura; ce s-a schimbat se arata la prima folosire' % v)
	return scrie_nota_automata(v, server, a.radacina)


def pregateste_nota_automata(radacina='/'):
	"""At boot: flag after auto-install waits for first key press (receiver awake). True if one exists."""
	try:
		with open(_cale(radacina, FISIER_NOTA_AUTOMATA), 'r', encoding='utf-8') as f:
			d = json.load(f)
		v = curata(d.get('versiune') or '')
		randuri = [curata(r) for r in d.get('randuri') or [] if isinstance(r, str)]
	except (IOError, OSError, ValueError, AttributeError, TypeError):
		return False
	if not v:
		return False
	_TASTE['nota'] = (radacina, text_nota_automata(v, randuri))
	leaga_tastele()
	return True


def arata_nota_automata(radacina=None):
	"""Short message after auto-install (AddPopup with timeout, non-blocking), once, only when awake; in
	standby waits for next key press. Flag cleared after."""
	nota = _TASTE['nota']
	if nota is None or e_in_standby():
		return False
	_TASTE['nota'] = None
	rad, text = nota
	try:
		os.remove(_cale(radacina or rad, FISIER_NOTA_AUTOMATA))
	except OSError:
		pass
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, NOTA_S, 'HdsActualizariAutomate')
	except Exception as e:
		print('[HdsActualizari] mesajul actualizarii automate: %r' % (e,))
	return True


def _stareZilnicaPeFir(radacina, canal, baza, credentiale, muta):
	rez = stare_cu_feedul_unic(radacina, canal, baza, credentiale, muta)
	stare, cod, baza_dupa, _nota = rez
	if not cod and (not stare.get('canal') or stare.get('canal') == canal):
		tine_minte_indexurile(radacina, canal, baza_dupa, stare)
	return rez


def _cheie_pachete(stare, img, baza, surse, inst, tinute, radacina, conf):
	"""Detect a package-only release. Quick update still refreshes and verifies the actual plan."""
	if not img['versiune'] or P.compara_versiuni(versiunea_receptorului(stare, img['arhitecturi']), img['versiune']):
		return None
	arh = set(img['arhitecturi']).intersection(s[2] for s in surse)
	feed = {}
	for p in stare.get('pachete') or ():
		n, v = p['nume'], p['versiune']
		if n not in inst or n in tinute or not isinstance(p.get('arhitectura'), str) or p['arhitectura'] not in arh:
			continue
		if n not in feed or P.compara_versiuni(v, feed[n]['version']) > 0:
			feed[n] = {'version': v, 'architecture': p['arhitectura']}
	plan = planul(feed, inst, lambda n: P.softcam_al_nostru(n, radacina, conf))
	if not plan or not verdict(stare, img['baza'], plan, baza_feed=baza, arhitecturi=img['arhitecturi'],
			pachete_nfi=img.get('pachete_nfi'))['poate_instala']:
		return None
	# Keep the retry key stable across manifest reordering and unrelated model releases.
	date = [(p['nume'], p['la'], p['arhitectura']) for p in plan]
	return '%s/pachete/%s' % (baza, hashlib.sha256(json.dumps(date).encode('utf-8')).hexdigest()[:16])


def _verificareZilnicaPeFir(radacina, permite_mutarea):
	canal, surse, baza_feed = canalul(radacina)
	if canal not in ('proba', 'public'):
		return {'pas': 'oprit'}
	if fara_retea(radacina):
		return {'pas': 'fara_retea'}
	conf = P.citeste_configurarea(radacina)
	tinute = set()
	inst = instalate(radacina, conf, tinute)
	img = imaginea(radacina, conf, inst)
	credentiale = citeste_netrc(radacina) if canal == 'proba' else None
	baza = baza_feed or img['baza']
	muta = permite_mutarea and not opkg_ocupat(radacina)
	rez = _stareZilnicaPeFir(radacina, canal, baza, credentiale, muta)
	cheie_pachete = None
	if not rez[1] and rez[0].get('canal', canal) == canal:
		cheie_pachete = _cheie_pachete(rez[0], img, rez[2], surse, inst, tinute, radacina, conf)
	try:
		anunt_driver = text_anunt_driver(rez[0], radacina) if not rez[1] else (None, None)
	except Exception:
		anunt_driver = (None, None)
	return {'pas': 'gata', 'canal': canal, 'img': img, 'baza': baza, 'rez': rez, 'cheie_pachete': cheie_pachete,
		'anunt_driver': anunt_driver, 'fara_retea': rez[1] == FARA_RASPUNS and fara_retea(radacina)}


class VerificareZilnica(object):
	"""At 5 minutes after boot and then once a day, only with internet active: channel's stare.json; an
	announcement for each new update (only once). Does not start opkg. From 0.8.0 (AUT1), with Automatic updates
	on, a new version from the feed is remembered (de_instalat) and installs itself when the receiver is in
	standby or at night, unused (_try_auto)."""

	def __init__(self, radacina='/'):
		from enigma import eTimer
		self.radacina = radacina
		self.ceas = eTimer()
		self.ceas_auto = eTimer()
		try:
			self._legatura = self.ceas.timeout.connect(self.verifica)
			self._legatura_auto = self.ceas_auto.timeout.connect(self._incearca_auto)
		except AttributeError:
			self.ceas.callback.append(self.verifica)
			self.ceas_auto.callback.append(self._incearca_auto)
		self._lucrare = None
		# Pause after server failure (with default route), doubled on each failure.
		self._pauza = 0
		self._fara_retea = False
		# key of the self-installing version (like the announced one); that of the last failed attempt and its time (a new
		# attempt only after REINCERCARE_AUTO_S, so a network drop at night doesn't stop the automatic update forever)
		self.de_instalat = None
		self.cazuta = None
		self.cazuta_la = 0

	def porneste(self, intarziere=PRIMA_VERIFICARE):
		self.ceas.startLongTimer(int(intarziere))

	def _fara_internet(self):
		"""No default route: nothing requested, nothing announced, back to FARA_RETEA_S (a read from /proc)"""
		if not self._fara_retea:
			self._fara_retea = True
			print('[HdsActualizari] verificarea zilnica: fara internet; reiau cand vine')
		self.porneste(FARA_RETEA_S)

	def verifica(self):
		self.ceas.stop()
		if self._lucrare is not None:
			return
		if not zilnic_pornit():
			return self.porneste(ZI)
		radacina = self.radacina
		# 0.7.9 (UNF9): switch to unique feed (or return) only while no other opkg or search is running from here.
		permite_mutarea = actualizari.faza == 'liber'
		from Components.HdsPazaModel import LucrareFundal

		def gata(foto, eroare):
			self._lucrare = None
			if eroare or not foto:
				return self.porneste(REINCERCARE)
			if foto['pas'] == 'oprit':
				return self.porneste(ZI)
			if foto['pas'] == 'fara_retea':
				return self._fara_internet()
			self._fara_retea = False
			canal, img, baza, rez = foto['canal'], foto['img'], foto['baza'], foto['rez']
			stare, cod, baza_dupa, nota = rez if rez and not eroare else ({}, EROARE, baza, '')
			if nota:
				actualizari._jurnal('verificarea zilnica, feedul: %s' % nota)
			if not cod and stare.get('canal') and stare.get('canal') != canal:
				stare, cod = {'eroare': 'stare.json e al canalului %s' % curata(stare.get('canal'))}, NESEMNATA
			if cod == FARA_RASPUNS:
				# 0.8.0 (AUT1): internet lost in the meantime, or route exists but internet does not (server unresponsive).
				if foto['fara_retea']:
					return self._fara_internet()
				self._pauza = min(REINCERCARE, self._pauza * 2 if self._pauza else PAUZA_SERVER_S)
				print('[HdsActualizari] verificarea zilnica: %s; reiau peste %d s' % (curata(stare.get('eroare')) or cod,
					self._pauza))
				return self.porneste(self._pauza)
			if cod:
				print('[HdsActualizari] verificarea zilnica: %s (%s)' % (
					curata(stare.get('eroare')) or cod, adresa_stare(canal, baza_dupa)))
				return self.porneste(REINCERCARE)
			self._pauza = 0
			anunturi.primeste(stare, img, baza_dupa)
			text, cheie = text_anunt(stare, img, baza_dupa)
			c = config_actualizari()
			# New version has its own window on the standard screen (Components/HdsImagineOnline.py); announcement
			# remains for new image when image list has none for this receiver.
			imagine_noua = imagine_noua_pentru(stare, img.get('arhitecturi'))
			# Package-only updates do not need a new image announcement.
			oferta = cheie if text else foto.get('cheie_pachete')
			self.de_instalat = None
			if self.cazuta and (oferta != self.cazuta or _acum() - self.cazuta_la >= REINCERCARE_AUTO_S):
				self.cazuta = None
			if oferta and not imagine_noua and oferta != self.cazuta and instalare_automata_posibila():
				self.de_instalat = oferta
				text = None
				tine_minte_asteptarea(oferta)
				actualizari._jurnal('actualizarea automata: oferta noua (%s) se instaleaza singura in standby sau '
					'noaptea' % oferta)
				self.ceas_auto.start(AUTO_CEAS_S * 1000, True)
			if FEREASTRA_ACTIVA and not imagine_noua:
				text = None
			# Keep the existing driver and audio restart notices on package-only releases.
			if not text and not imagine_noua and not actualizari.repornire and (not self.de_instalat or foto.get('cheie_pachete')):
				try:
					text, cheie = foto['anunt_driver']
					if text and cheie and '/sunet/' in cheie and actualizari.faza == 'liber' and not actualizari.mesaj:
						actualizari.mesaj = text
						actualizari._schimbat()
				except Exception as e:
					print('[HdsActualizari] anuntul driverului: %r' % (e,))
					text, cheie = None, None
			if text and cheie != c.anuntat.value:
				c.anuntat.value = cheie
				c.anuntat.save()
				try:
					from Tools import Notifications
					from Screens.MessageBox import MessageBox
					Notifications.AddPopup(text, MessageBox.TYPE_INFO, 20, 'HdsActualizari')
				except Exception as e:
					print('[HdsActualizari] anuntul: %s' % e)
			self.porneste(ZI)
		cerere = object()
		self._lucrare = cerere
		try:
			lucrare = LucrareFundal(lambda: _verificareZilnicaPeFir(radacina, permite_mutarea), gata)
		except Exception as e:
			self._lucrare = None
			print('[HdsActualizari] verificarea zilnica asteapta lucrator: %s' % type(e).__name__)
			return self.porneste(REINCERCARE)
		if self._lucrare is cerere:
			self._lucrare = lucrare

	# ---- 0.8.0 (AUT1): auto-installation
	def motiv_auto(self):
		"""Why it doesn't install itself now, or '' when it can: other work, an update waiting for restart, an
		image being written, a recording (now or soon), timeshift, an open question (motiv_asteptare); then
		standby, or at night without FARA_TASTE_S keys."""
		a = actualizari
		if a.rapid or a.ocupat() or a.repornire:
			return 'ocupat'
		try:
			if a.poate_porni():
				return 'ocupat'
		except Exception:
			return 'ocupat'
		try:
			from Components.HdsImagineOnline import imagine_online
			if imagine_online.ocupat():
				return 'imagine'
		except Exception:
			pass
		s = a.sesiunea()
		if s is None:
			return 'fara sesiune'
		m = motiv_asteptare(s, a.radacina)
		if m:
			return m
		if e_in_standby():
			return ''
		if not noaptea():
			return 'ziua'
		if fara_taste_de() < FARA_TASTE_S:
			return 'folosit'
		return ''

	def _incearca_auto(self):
		self.ceas_auto.stop()
		if not self.de_instalat or not automat_pornit():
			self.de_instalat = None
			return
		if self.motiv_auto():
			self.ceas_auto.start(AUTO_CEAS_S * 1000, True)
			return
		a = actualizari
		f = _reporneste_implicit(a.sesiunea)
		cheie, self.de_instalat = self.de_instalat, None
		if f is None:
			return
		a._jurnal('actualizarea automata: instalez %s (%s)' % (cheie, 'standby' if e_in_standby() else 'noaptea'))

		def cazuta(motiv):
			# today's window and announcement return for this version (fereastra_feed_ascunsa); another attempt in a day
			a._automat = False
			self.cazuta, self.cazuta_la = cheie, _acum()
			a._jurnal('actualizarea automata nu s-a instalat (%s); ramane anuntul' % motiv)

		def urmareste():
			if a.rapid or a.ocupat():
				return
			if urmareste in a.ascultatori:
				a.ascultatori.remove(urmareste)
			if (a.rezultat or {}).get('stare') != 'instalata':
				cazuta((a.rezultat or {}).get('stare'))
		a.ascultatori.append(urmareste)
		a._automat = True
		try:
			pornita = a.actualizeazaRapid(f)
		except Exception as e:
			print('[HdsActualizari] actualizarea automata: %r' % (e,))
			pornita = False
		if not pornita:
			if urmareste in a.ascultatori:
				a.ascultatori.remove(urmareste)
			cazuta('nu a pornit')


_verificare = []
FEREASTRA_ACTIVA = False


def text_personalizari(radacina="/"):
	try:
		from Components import HdsPersonalizari as H
		with open(_cale(radacina, "/" + H.AVIZ), encoding="utf-8") as handle:
			names = handle.read().strip()
		return _t("După actualizare, nu am putut aplica personalizările din %s.") % names
	except (OSError, ImportError, UnicodeError):
		return ""


def arata_personalizari(radacina="/"):
	text = text_personalizari(radacina)
	if text:
		from Components import HdsPersonalizari as H
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		path = _cale(radacina, "/" + H.AVIZ)
		if os.path.exists(path + ".vazut"):
			return
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, 30, "HdsPersonalizari")
		with open(path + ".vazut", "w"):
			pass


def arata_rezultatul_pornirii(radacina='/'):
	"""Update stopped halfway, finished (or not) at boot by tools/hds-actualizare-intrerupta.py: text
	remains in update message (Software Update screen and web page) and appears once on TV."""
	rez = rezultat_pornire(radacina)
	if rez is None:
		return None
	text = text_rezultat_pornire(rez)
	actualizari.reparare = dict(rez, text=text)
	actualizari.mesaj = text
	actualizari._jurnal('la pornire: actualizarea %s %s (%s)' % (rez.get('versiune') or '?', rez['stare'],
		rez.get('detaliu') or ''))
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO if rez['stare'] == 'terminata' else MessageBox.TYPE_ERROR, 30,
			'HdsActualizariPornire')
	except Exception as e:
		print('[HdsActualizari] rezultatul pornirii: %s' % e)
	return rez


def porneste():
	import sys
	semn = getattr(sys.modules.get("Components.HdsPaznic"), "lucruLung", None)
	return (semn(_pornesteCuSemn) if semn else _pornesteCuSemn)()


def fara_feedul_testerilor(radacina='/'):
	"""There is one feed for everybody (24.12.2026): the source of the old separate feed for testers goes away with its lists, else
	every opkg update fails at an address that is no longer there."""
	cale = _cale(radacina, '/etc/opkg/hdsatelit-testeri-feed.conf')
	if not os.path.lexists(cale):
		return False
	surse = [(s[0], '', '', '') for s in P.citeste_configurarea(radacina).surse if s[0].startswith('hdsatelit-testeri-')]
	sterge_listele(radacina, surse)
	os.remove(cale)
	return True


def _pornesteCuSemn():
	"""From mytest.py, after session created: config, result of update finished at boot and daily check.
	Boot does not depend on it."""
	# COR2412A: an opkg stopped by a power cut. Of an update, tools/hds-actualizare-intrerupta.py speaks.
	P.termina_la_pornire(spune=not os.path.exists(SEMN_IN_CURS))
	try:
		fara_feedul_testerilor()
	except Exception as e:
		print('[HdsActualizari] feedul vechi al testerilor: %r' % (e,))
	config_actualizari()
	if not _verificare:
		try:
			_urmareste_driverul(actualizari.radacina)
		except Exception as e:
			print('[HdsActualizari] urmarirea driverului: %r' % (e,))
	try:
		verifica_driver_la_pornire()
	except Exception as e:
		print('[HdsActualizari] verificarea Dolby la pornire: %r' % (e,))
	try:
		arata_rezultatul_pornirii()
		arata_personalizari()
	except Exception as e:
		print('[HdsActualizari] rezultatul pornirii: %r' % (e,))
	# 0.7.7 (DRV): driver installed at this boot (interface restarted, a No on TV) still awaits receiver
	# reboot: screen and web page request it again.
	try:
		if repornire_receptor_ceruta():
			actualizari.repornire = True
			actualizari.mesaj = text_driver_nou()
			actualizari._armeaza_repornirea_in_standby()
	except Exception as e:
		print('[HdsActualizari] driverul placii: %r' % (e,))
	if not _verificare:
		v = VerificareZilnica()
		_verificare.append(v)
		v.porneste()
	# 0.8.0 (AUT1): last key (at night installs only on unused receiver) and message after auto-install,
	# shown at first key press.
	try:
		leaga_tastele()
		pregateste_nota_automata()
	except Exception as e:
		print('[HdsActualizari] actualizarile automate: %r' % (e,))
	# 0.7.9 (UNF9): counter header (and install number, at first boot) on a separate thread.
	try:
		from Components.HdsPazaModel import LucrareFundal
		_LUCRARI_NUMARARE.append(LucrareFundal(antet_numarare, lambda rez, eroare: None))
	except Exception as e:
		print('[HdsActualizari] numaratoarea: %r' % (e,))
	# NVR0612A (AS536): WebKit guard (GStreamer element without factory, GNF0312A) placed automatically in installed library.
	try:
		from Components import HdsGardaWebkit
		HdsGardaWebkit.porneste()
	except Exception as e:
		print('[HdsActualizari] garda WebKit: %r' % (e,))
