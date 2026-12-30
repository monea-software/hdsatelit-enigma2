# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCopieSetari.py: copying receiver settings to a stick or disk and restoring them, manually or automatically
# at the first boot after writing a new image. A single logic for the "Settings backup" screen
# (Screens/HdsCopieSetari.py), for the web page /settings-backup (Plugins/Extensions/HdsWebControl/copie_setari_web.py)
# and for tools/enigma2.sh.in, which runs the file as a program ("python3 ... HdsCopieSetari.py boot") before
# enigma2. Upon loading, nothing is imported from enigma2 (PC tests and enigma2.sh use it directly).
#
# Backup: the <medium>/hdsatelit/copii-setari/<YYYYMMDD-hhmmss>-<model> folder, written first as .<name>.part
# (skipped by import and the backup list) and renamed at the end, after fsync on each
#   file: setari.tar.gz all of etc/enigma2 (channels, bouquets, hds_* files, hdsatelit/ with encrypted translation keys,
#                             network locations and their encrypted passwords (retea-locuri.json, retea-parole.bin,
#                             Components/HdsStocareRetea.py), hdsdab/ and hdst2mi/ = DAB+ and DVB-T2 lists, timers.xml,
#                             hds-motor-pozitie.json,
#                             hdswebcontrol-browsere.json, hdswebcontrol-aplicatii.json = password for applications)
#                             and etc/tuxbox/*.xml, with copie-de-mana.sh exclusions
#                             (settings* at any depth, guard marker, .nou files, SEMNE_PORNIRE = markers for an
#                             ongoing boot or test, conditional access module names: _nume_de_modul, except image
#                             markers with kind in name: SEMNE_ALEGERE_MODUL), without links; plus
#                             etc/enigma2/settings-fara-token:
#                             settings without the web interface token and without config.crash.enabledebug
#                             (the import recognizes it), with SETARI_FIXE written (see below); plus
#                             etc/enigma2/hds-pachete-copie.json (PACHETE_COPIE, REI0712A): packages installed by the
#                             user or updates, reinstalled from the feed by HdsReinstalare.porneste_pachete;
#   retea.tar.gz: etc/network/interfaces, etc/resolv.conf, etc/wpa_supplicant.conf (with Wi-Fi passwords), brute,
#                             with their permissions (permissions are not preserved on FAT, but are in
#   the archive); machine-id: /etc/machine-id (the translation key file placed under 0.1.9 is linked to
#   it); authorized_keys: /home/root/.ssh/authorized_keys;
#   dropbear-host-keys.tar.gz: SSH host keys (/etc/dropbear/dropbear_{rsa,ecdsa,ed25519}_host_key, 0600), restored only
#                             on the same receiver so that SSH clients do not see "host key changed" after a new image;
#   sistem.json: user settings outside /etc/enigma2 (stare_sistem): password rules for SSH and FTP, user-added
#                             package sources (from Extensions and others: surse_alte), default interface when two are
#                             configured (/etc/default_gw); only verified values, no passwords; written when something
#                             changes;
#   parola-locala.json: local password choice and checkboxes; only when set, the text and root hash (0600). Only
#                             on the same receiver; the rest of /etc/shadow is not included in the
#   backup; profil-tester.json: registration ID and key home/root/hds-beta/key (0600), only on the same receiver;
#                             the pair is verified against settings, the key is placed before the
#   ID; acces-conditionat.tar.gz: installed conditional access modules, found by package convention (files in
#                             /usr/<type>s or a script /etc/init.d/<type>.<x>, types by form: feluri_acces):
#                             .ipk package if on the receiver, otherwise its files according to the
#                             opkg list (info/<package>.list = "opkg files"), opkg package information, /etc/tuxbox/config
#                             and startup links; no module or type name is written in the file; plus packages
#                             required by modules that do not come with the image, only as .ipk (MODULE
#                             DEPENDENCIES, CPS0612A); ciplus.tar.gz:
#   device CI+ certificates placed by the user in /etc/ciplus (param, root.pem, customer.pem, device.pem; 0600),
#                             without remembered authentications (ci_auth_slot_N.bin, the module recreates them); restored
#                             only on the backup receiver and only those that are missing (nothing overwritten);
#   chei-module.tar.gz: module keys from common folders (/usr/keys, /var/keys: SoftCam.Key and other user files, like
#                             those in /etc/tuxbox/config), restored only on the backup receiver, after module packages
#                             and before they start; separate archive, so an older image does not refuse it due to
#                             acces-conditionat.tar.gz (the unknown file is skipped there); ghid-cron.tar.gz:
#   guide sources and channel maps the user or his plugins wrote in /etc/epgimport (not those of the packages) and the cron
#                             table; the sources move to another receiver too, together with the channels; pluginuri.tar.gz:
#   modified configurations and data created in user-added extension folders, according to .list and
#                             .conffiles; without access modules, links, pyc or __pycache__; at most 8 MiB
#                             per data file, with total limits of the other archives; and the .ipk of
#                             the installed version, if it remained on the stick or in cache;
#   copie.txt: format, date, type (manual / automatic), model, receiver fingerprint (sha256 of the MAC
#                             address of eth0, lowercase, no line break, calculated here as in
#                             copie-de-mana.sh; the address is not written), image version and md5 of each file.
# Values (token, passwords, keys, machine-id, module settings) are not printed and do not enter logs.
#
# Restoration (pune_la_loc), only with enigma2 stopped, same rules as the post-flash kit
# (scripts/trusa-dupa-flash-021.sh, hook enigma2_pre_start.sh):
#   - the backup is verified in its entirety before any writing: md5s from copie.txt, the form of each archive
#     (only regular files and folders under permitted paths, no links outside module startup links, no "..", size
#     limits); any deviation = nothing written;
#   - channels (all etc/enigma2 from copy) on any receiver; settings, network, receiver files
#     (FISIERE_PROPRII: associated browsers, password for phone apps, motor position and speed, timers,
#     chosen disk, tested processor step and files encrypted with receiver identity: translation keys, subtitle
#     accounts; None chosen for access modules: SEMNE_ALEGERE_MODUL), machine-id, SSH keys, sistem.json,
#     access modules and their keys ONLY on the copy's receiver (same fingerprint and same model); from sistem.json,
#     "No password on local network" disabled is set only when it is the user's choice (regula_ssh_aleasa:
#     copy from VERSIUNE_FARA_PAROLA_PORNITA onwards), and repara_regula_ssh (from boot) starts the
#     disabled rule once only with restoration proof and without a personal choice;
#   - IPTV lists and accounts, radio and unencrypted plugin data follow the stick to another receiver; hds_iptv
#     remains 0700, files 0600, including when the backup is on FAT; plugin data is placed after installation;
#   - settings are merged as in the kit: starts from backup, keeps current settings KEEP and web token, remove
#     REMOVE; snapshot settings.before-backup and guard flag (.hds-setari-din-copie, seconds from /proc/uptime
#     and boot id) are used by the crash guard in enigma2.sh;
#   - DAB+ pass marks once (SEMNE_O_DATA, same names as SIGN_* from Hds/DabT2/imagine.py) are removed after
#     unzipping, so that passes also reach the copy's bouquets; FISIERE_NEPUSE (signs of 2D and video
#     boards, their automatic shutdown, processor test, motor test lock) are never put;
#   - network: <name>.new next to target, the one made by the image kept once as <name>.from-image, wpa_supplicant.conf
#     0600, resolv.conf without "nameserver 0.0.0.0"; nothing restarts the network: the address from the backup
#     comes at receiver startup, which the interface does itself once (rezultat.json, "restart") when a file has changed;
#   - "done" sign in /home/root/hds-restaurare (same as the kit's, outside /etc/enigma2: a factory reset brings
#     nothing back); result in rezultat.json (only names and numbers), for the message on the TV; its
#     notes and untranslated (note_forma, see Note), because here the language is not yet loaded;
#   - the log (hds-restaurare.log) states at the end what was restored and what was not, with the reason; service and
#     translation reserves from the backup (or if missing: then the factory value of the image remains); which SETARI_FIXE
#     were in the backup; if files encrypted with the receiver identity (translation keys, subtitle accounts) can be read
#     now, after machine-id is restored (only the names of services that have a key, never a value).
#
# SETARI_FIXE: enigma2 writes to settings only values different from the factory one (ConfigElement.save). When a new version
# changes the factory value, a choice equal to the old value disappears without a trace: after flash (backup, kit) and at an
# update without flash. Settings in the list receive save_forced and are written along with the current value
# (fixeaza_setari): at interface startup (starts; translation ones are written by Components/HdsTraducereSubtitrari.py in
# legaNucleul, after key verification, because mutaServiciulVechi looks at the missing row) and before config.pickle()
# at backup. What is not in the backup and why: inventory from test_copie_setari_audit_023.py. startup()
# (from enigma2.sh) works only if there is a request (from menu or web) or if the first-startup mark is missing (first-startup);
# the mark inceputa.json first resumes an interrupted restoration, even with settings present. At first startup, it
# looks for a backup only if settings is missing and "ready" does not exist: the backup identified in scriere.json, otherwise
# the newest one of this receiver, otherwise the newest one of the same model (unencrypted channels and accounts). Without
# any, only the mark for another image's backup (Components/HdsImportAltaImagine.py): after session startup (starts),
# it searches for another image's backup and asks if it should be imported.
#
# Variables HDS_RADACINA, HDS_ETH0, HDS_BOXTYPE, HDS_BOOT_ID, HDS_UPTIME, HDS_OPKG and HDS_COPIE_MEDII are only
# for tests (HDS_COPIE_MEDII: "<folder>|<stick or disk>|<label>;...", because in emulator and on PC a linked folder
# does not appear as /dev/sd* in /proc/mounts); init sets none.

import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import threading
import time

FORMAT = 1
DOSAR_PE_MEDIU = "hdsatelit/copii-setari"
TIPAR_NUME = re.compile(r"^(\d{8})-(\d{6})-([A-Za-z0-9_.-]{0,32})(-\d{1,3})?$")
DESCRIERE = "copie.txt"
ARH_SETARI = "setari.tar.gz"
ARH_RETEA = "retea.tar.gz"
ARH_ACCES = "acces-conditionat.tar.gz"
ARH_PLUGINURI = "pluginuri.tar.gz"
META_PLUGINURI = "hds-pluginuri.json"
# sign (in the restoration folder) that data and plugin .ipks are from a copy on another image base: programs and
# their libraries (ELF) are no longer put, and the package is taken first from the feed (HdsReinstalare)
SEMN_PLUGINURI_ALTA_BAZA = "pluginuri-alta-baza"
MAX_FISIER_PLUGIN = 8 * 1024 * 1024
FIS_MASINA = "machine-id"
FIS_CHEI = "authorized_keys"
FIS_SISTEM = "sistem.json"
FIS_PAROLA = "parola-locala.json"
# Registration pair: ID from settings and key outside /etc/enigma2.
FIS_PROFIL_TESTER = "profil-tester.json"
CHEIE_PROFIL_TESTER = "home/root/hds-beta/cheie"
ID_PROFIL_TESTER = "config.hds_beta.id"
MAX_PROFIL_TESTER = 1024
# SSH host keys (TODO 09.11 05:05): feed updates keep them (dropbear_%.bbappend, hdsatelit-ssh r5), but a new image (flash,
# other boot location) starts with an empty /etc/dropbear and dropbear makes new keys; anyone who logged in via SSH received
# "REMOTE HOST IDENTIFICATION HAS CHANGED". DSS does not: it is removed from dropbear 2026. Values do not enter logs.
ARH_CHEI_GAZDA = "chei-gazda-dropbear.tar.gz"
# Access module keys from common folders, where modules look for them after their configuration folder (like
# Components/HdsCheiPublice.DOSARE_COMUNE, without etc/tuxbox/config, which enters acces-conditionat.tar.gz): SoftCam.Key brought with
# an OK or put by the user and other files there. Before they did not enter the copy, and after a new image they had to be brought
# again. A folder that is a link (or has one on the way) is skipped at copy: its files enter once, through the true folder.
# Archive is separate from acces-conditionat.tar.gz: _access_allowed of an older image would not know the location and would
# refuse the whole module copy.
ARH_CHEI_MODULE = "chei-module.tar.gz"
DOSARE_CHEI_MODULE = ("usr/keys", "var/keys")
MAX_FISIER_CHEI = 4 * 1024 * 1024
MAX_FISIERE_CHEI = 500
CHEI_GAZDA = ("etc/dropbear/dropbear_rsa_host_key", "etc/dropbear/dropbear_ecdsa_host_key",
	"etc/dropbear/dropbear_ed25519_host_key")
# RSA backup kept by hds-ssh (hdsatelit-ssh r5) for dropbear's old postrm: updated along with the key
COPIE_RSA_GAZDA = "etc/dropbear/.dropbear_rsa_host_key.pastrata"
MAX_CHEIE_GAZDA = 16 * 1024
# App CI+ certificates (TODO 25.11 00:34, support: CI+ module unrecognized after a new image): the user puts them (FTP or
# Common Interface web page), the image does not have them, and without a copy they were lost at every new image (the copy made
# before the new image is still fa_copia). Like in settings copies of other images, which take /etc/ciplus when it exists.
# ci_auth_slot_N.bin does not enter: it is the module's remembered authentication, remade by it upon insertion.
ARH_CIPLUS = "ciplus.tar.gz"
DOSAR_CIPLUS = "etc/ciplus"
FISIERE_CIPLUS = tuple(DOSAR_CIPLUS + "/" + n for n in ("param", "root.pem", "customer.pem", "device.pem"))
MAX_FISIER_CIPLUS = 64 * 1024
# What is made on the receiver for the guide from the internet (TODO 06.12 13:10 AS566, 21.12 23:40 AS1409): the copy had only
# the choice (epgimport.conf), so after a new image or on another receiver the ticked source did not exist any more. Only
# sources and channel maps: the downloaded guides (tens of MB) stay out. The cron table (Components/HdsCron.py) goes along.
ARH_GHID = "ghid-cron.tar.gz"
DOSAR_GHID = "etc/epgimport"
TIPAR_GHID = re.compile(r"^etc/epgimport/[^./][^/]{0,120}\.(?:sources\.xml|channels\.xml(?:\.gz|\.xz)?)\Z")
FIS_CRON = "etc/cron/crontabs/root"
MAX_FISIER_GHID = 2 * 1024 * 1024
MAX_GHID = 8 * 1024 * 1024
MAX_FISIERE_GHID = 200
MAX_CRON = 64 * 1024
# an older image skips the md5 row of a file it does not know (citeste_descriere): the copy remains good there
FISIERE_COPIE = (ARH_SETARI, ARH_RETEA, ARH_ACCES, ARH_PLUGINURI, FIS_MASINA, FIS_CHEI, FIS_SISTEM, FIS_PAROLA,
	ARH_CHEI_GAZDA, ARH_CHEI_MODULE, ARH_CIPLUS, ARH_GHID, FIS_PROFIL_TESTER)
SETTINGS_COPIE = "etc/enigma2/settings-fara-token"
# list of packages put by the user or by updates (REI0712A, 07.12.2026; same name as HdsReinstalare.PACHETE_COPIE):
# member of setari.tar.gz, so an older restoration (image 0.8.0 from 27.11) writes it in /etc/enigma2 like any file
# there; HdsReinstalare.porneste_pachete reads it. The one on disk does not enter the copy (it is written again).
PACHETE_COPIE = "etc/enigma2/hds-pachete-copie.json"

DOSAR_RESTAURARE = "home/root/hds-restaurare"
SEMN_GATA = "gata"
SEMN_PRIMA = "prima-pornire"
CERERE = "cerere"
REZULTAT = "rezultat.json"
SEMN_INCEPUT = "inceputa.json"
# RCA2212A A5: a restore that cannot end (memory full, a module that cannot be placed) was done again at EVERY start of the interface,
# over what the person had changed since. Once the lists and settings are in place ("mutat" in the mark) only the rest is tried
# again, and after RELUARI_MAX resumes it ends with what is there.
RELUARI_MAX = 2

JETON = "config.plugins.hdswebcontrol.token"
# like in the kit: from current settings remain the video mode chosen after flash and the version seen in "What's new";
# debugging and 2D acceleration switch do not pass from the copy (acceleration starts after flash, automatic shutdown remains),
# nor IPv6 setting (follows receiver's /etc/hds-ipv6-pornit sign, Components/HdsIpv6.py; after flash IPv6 is off)
PASTREZ = ("config.av.hds_videomode", "config.hdsatelit.jurnal.ultimaVazuta", "config.usage.hds_import_copii")
SCOT = ("config.crash.enabledebug", "config.usage.hds_accel_2d", "config.usage.hds_ipv6")
CHEI_SCOASE_DIN_COPIE = (JETON, "config.crash.enabledebug")
# pass signs once of Hds/DabT2/imagine.py (SEMN_PORT, SEMN_PORT_FORMA, SEMN_MARCAJE), under etc/enigma2;
# a test compares the name with those there
SEMNE_O_DATA = ("hdsdab/port-8898", "hdsdab/port-8898-ts", "hdsdab/marcaje-mux", "hdst2mi/marcaje-mux")
# receiver files (paths under etc/enigma2): only on the copy's receiver. Those encrypted with the receiver's identity
# (translation keys, subtitle accounts, network location passwords) cannot be read on another: put there it would
# take the place of its file (at a menu request) and would ask for keys again; chosen disk (UUID), tested processor step and measured motor
# speed are the device's. Password for phone apps and seen apps (hdswebcontrol-aplicatii.json,
# Plugins/Extensions/HdsWebControl/aplicatii_web.py, 0600) remain after a new version on the same receiver (apps from outside
# the house do not need to be written again), but do not pass to another.
FISIERE_PROPRII = ("hdswebcontrol-browsere.json", "hdswebcontrol-aplicatii.json", "hds-motor-pozitie.json",
	"hds-youtube-account.json", "hds-youtube-oauth-client.json", "hds-forum-cont.json", "traducere-aparat",
	"timers.xml", "hdsatelit/traducere-chei.bin", "hdsatelit/subtitrari-conturi.bin", "hds-disc-hdd",
	"hds-procesor.probat", "hds-motor-viteza.json", "hdsatelit/retea-parole.bin",
	# ZTT2112A: the identity of this receiver in the user's Tailscale and ZeroTier networks; on another receiver it would be a double
	"hdsatelit/tailscale.conf", "hdsatelit/tailscale.state", "hdsatelit/zerotier.conf")
# DUB1912A (Eduard 18.12 19:47): the service keys (translation, speech, voice) are encrypted with this receiver's identity;
# on another receiver they cannot be read, so the restore says so in a note instead of leaving them silently unusable.
CHEI_SERVICII = ("hdsatelit/traducere-chei.bin", "hdsatelit/dublaj-chei.bin")
# image signs that have in the name the type of a conditional access module: None chosen by the user for a type
# (Components/HdsModuleAcces.py, SEMN_NICIUNUL + type, remembered across reboots, as a guard so it doesn't choose a new module by itself).
# The type (softcam) has the form of module names (_module_name), but the full name PREFIX + type is the image's, not a module's:
# it enters the copy and is put back, only on the copy's receiver, like modules and their choice (acces-conditionat.tar.gz); on another
# receiver it would stop the automatic choice of a new module without the user there having chosen None. A test compares the
# prefix with the one in HdsModuleAcces.
SEMNE_ALEGERE_MODUL = (".hds-modul-niciunul.",)
# user bouquets (userbouquet.<name>.tv/.radio, subbouquet.*), directly in etc/enigma2: the name comes from what the user
# wrote (Webcams, Live cam), so it can have the form of module names, but the file is a channel list, not a module's
TIPAR_BUCHET = re.compile(r"^(?:userbouquet|subbouquet)\.[A-Za-z0-9_.+-]{1,200}\.(?:tv|radio)$")
# flags of a startup or test in progress: 2D board (hds-accel.*), video board (hds-gpu.startup, lib/gdi/hdsgpu.cpp: remaining
# = "last time's startup did not finish"), CPU test (hds-procesor.test with boot_id: different boot_id = a crashed
# startup with accelerated CPU, Components/HdsProcesor.py); the Dreambox memory startup
# flag via ION (hds-dreambox-ion.startup, Components/HdsDreamboxIon.py) does not enter the backup
SEMNE_PORNIRE = ("hds-accel.pornire", "hds-accel.lucru", "hds-gpu.pornire", "hds-procesor.proba",
	"hds-dreambox-ion.pornire")
# on no receiver (not even from older backups): SEMNE_PORNIRE, automatic board shutdown (hds-fara-accel, hds-fara-gpu),
# old acceleration switch, motor test lock (hds-fara-motor, Components/HdsMotorTuner.py) and watchdog
# event (hds-paznic.event, shown once at session start, Hds/DabT2/bataie.py): they state what happened on the
# old image, not what the user chose. Likewise, feed list fingerprints (hds-indexuri-semnate.json,
# Components/HdsActualizari.tine_minte_indexurile): they belong to the channel and database from that time; when placed back
# on another database, the list guard deleted all HD Satelit lists after every opkg update (Wlad, Amiko V10, 11.11.2026).
# Without them, the first guard or search fetches them again from the signed stare.json.
FISIERE_NEPUSE = SEMNE_PORNIRE + ("hds-fara-accel", "hds-cu-accel", "hds-fara-gpu", "hds-fara-motor",
	"hds-paznic.eveniment", "hds-indexuri-semnate.json",
	# PRN0712A (REV-PRN0712A G4): the boot file list (Tools/HdsPreincarcare.py) belongs to the image and the model that wrote it.
	"hds-pornire-fisiere.txt",
	# CAN2112B: what the user has seen about the additions missing from the old image. The new one lacks them again and says so once.
	"hds-completari-stick-anunt.json")
FISIERE_RETEA = ("etc/network/interfaces", "etc/resolv.conf", "etc/wpa_supplicant.conf")
# user settings outside /etc/enigma2 (sistem.json): "No password on local network" rule (Components/HdsAccesSsh.py),
# added package sources (Components/HdsPachete.py), default interface (Screens/NetworkSetup.py, without newline)
FIS_REGULA_SSH = "etc/security/hds-ssh-retea-locala.conf"
FIS_REGULA_FTP = "etc/security/hds-ftp-retea-locala.conf"
DOSAR_PAROLA = "etc/hdsatelit-ssh"
FIS_ALEGERE_PAROLA = DOSAR_PAROLA + "/parola-locala.json"
FIS_PLUGINURI_PAROLA = DOSAR_PAROLA + "/parola-locala-pluginuri.json"
MAX_PAROLA_COPIE = 64 * 1024
TIPAR_HASH_PAROLA = re.compile(r"^\$6\$(?:rounds=[0-9]{1,9}\$)?[A-Za-z0-9./]{1,16}\$[A-Za-z0-9./]{86}$")
# "No password on local network" off is only assumed from backups made since this version. Until 0.6.18, off was the
# factory default (not user-selected); from 0.6.19 (hdsatelit-ssh r3 package), the rule comes on, but restoring
# a backup from before 0.7.0 wrote it as off from an old copy, and subsequent backups (including daily automatic ones)
# carried it forward. Off in an older backup is not restored: the image default (on) remains. On an
# updated receiver, repairing an existing rule preserves the user's choice or any uncertain trace. From backups
# made since this version onwards, it is applied.
VERSIUNE_FARA_PAROLA_PORNITA = (0, 7, 1)
# the mark (in DOSAR_RESTAURARE) of the check performed once after update: disabled rule restored from an old
# copy of an image that still applied it (repara_regula_ssh).
SEMN_REGULA_SSH = "regula-ssh-verificata"
# Sources added by the user from Extensions > Sources (sistem.json, surse_pachete). Upon restoration, the copy's list MERGES with the
# current one (pune_surse_pachete): all current sources remain; from the copy, only those whose name and address are not already in
# etc/opkg and which are not a feed added by the image itself are added (sursa_feed_imagine). Until 0.7.7, the copy's list replaced
# the file: restored from the menu, an older copy deleted sources added after it (forum 1267).
FIS_SURSE = "etc/opkg/hds-surse-utilizator.conf"
# Package sources added by the user other than from Extensions (a plugin author's install script, or manually): an etc/opkg/<name>.conf
# file that belongs to no installed package and is not written by the image (FISIERE_SURSE_IMAGINII and names starting
# with hds: hds-surse-utilizator.conf, hds-pluginuri-externe.conf, hdsatelit-*.conf). After a new image, they were lost, and the
# plugins within them could no longer be installed from the feed. Only src / src/gz lines with verified names and
# addresses enter sistem.json (surse_alte) (no password or parameters in the address, no other options, no image sources:
# GAZDE_IMAGINII); they are restored with the same filename, only on the copy's receiver, only when the image does not have the
# file, and only sources whose name and address are not already in etc/opkg (opkg does not accept two sources with the same name).
DOSAR_SURSE = "etc/opkg"
FISIERE_SURSE_IMAGINII = ("opkg.conf", "arch.conf", "all-feed.conf")
# image source domains (Components/HdsPachete.DOMENIU_HDS, Components/HdsPluginuriExterne.HOST; a test compares them).
GAZDE_IMAGINII = ("hdsatelit.com", "moneasoftware.com")
TIPAR_FISIER_SURSE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\.conf\Z")
TIPAR_NUME_SURSA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\Z")
TIPAR_ADRESA_SURSA = re.compile(r"^https?://([A-Za-z0-9][A-Za-z0-9.-]{0,252})(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~%/+-]*)?\Z")
MAX_FISIERE_SURSE = 20
ANTET_SURSE_ALTE = "# Pus la loc din copia setarilor: sursele de pachete de dinainte de imaginea noua."
FIS_POARTA = "etc/default_gw"
TIPAR_INTERFATA = re.compile(r"^[A-Za-z0-9._-]{1,15}\n?\Z")
MAX_SURSE = 50

MAX_DESCRIERE = 64 * 1024
MAX_ARHIVA = 64 * 1024 * 1024
MAX_MEMBRI = 5000
MAX_DECOMPRIMAT = 256 * 1024 * 1024
MAX_RETEA = 1024 * 1024
MAX_CHEI = 64 * 1024
MAX_SISTEM = 64 * 1024
REZERVA_SPATIU = 2 * 1024 * 1024
PRAG_SPATIU = 100 * 1024 * 1024
SPATIU_DIN_NOU_S = 30 * 86400
PASTRATE_IMPLICIT = 5
PASTRATE_MAXIM = 10
ASTEPTARE_MEDII_S = 20     # Wait time for sticks not yet mounted at first boot.
UPTIME_MEDII_S = 30        # Additional wait time for a stick that has not yet appeared within this many seconds from boot.
ZI_S = 24 * 3600
TOLERANTA_ZI_S = 1800

# conditional access modules (OE-A convention, as in Components/HdsModuleAcces.py), without any name written here:
# types are identified by the form on the receiver (feluri_acces: in etc/init.d a name N with empty spot N.None or
# with link N to a script N.<x>, same rule as HdsInterfeteCam.feluri_din_nume, also written here because the
# module runs alone at boot); for each type: programs in usr/<type>s/, scripts in etc/init.d/<type>.<x>, chosen link
# etc/init.d/<type> and rc links to it; settings in etc/tuxbox/config.
DOSAR_CONFIG_ACCES = "etc/tuxbox/config/"
# CAN2112A: the lines the user adds in the web page (HdsWebControl/acces_conditionat_web.py) go to this file, read by the
# modules at start; it enters the copy also when no module package owns it, otherwise a new image would lose the lines.
FISIERE_CONFIG_ACCES = ("etc/CCcam.cfg",)
SUFIX_GOL_ACCES = "None"
INIT_D_ABSOLUT = "/etc/init.d/"
_FEL =r"[A-Za-z][A-Za-z0-9_-]{0,31}"
_NUME_FEL_ACCES = re.compile(r"^%s$" % _FEL)
TIPAR_FEL_PRINCIPAL = re.compile(r"cam$", re.I)
TIPAR_SCRIPT_ACCES = re.compile(r"^etc/init\.d/(%s)\.([A-Za-z0-9][A-Za-z0-9._+-]{0,63})$" % _FEL)
TIPAR_LEGATURA_ALEASA = re.compile(r"^etc/init\.d/(%s)$" % _FEL)
TIPAR_LEGATURA_RC = re.compile(r"^etc/rc[0-6S]\.d/[SK][0-9]{2}(%s)$" % _FEL)
TIPAR_CUVANT_ACCES = re.compile(r"cams?d?[0-9]*$")   # see _nume_de_modul
TIPAR_PACHET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$")
SUFIXE_INFO_OPKG = ("control", "list", "conffiles", "postinst", "prerm", "postrm", "preinst", "md5sums")
DOSARE_PACHET_PERMISE = ("usr/bin/", "usr/lib/", "usr/share/", "usr/sbin/")
DOSARE_PACHET_OPRITE = ("usr/lib/enigma2/",)
DOSARE_IPK = ("var/cache/opkg", "home/root", "tmp")
# Rebuilt package (0.7.4). A plugin added by the user from an .ipk file, which is not in any feed and whose .ipk is no longer
# on the stick or in cache, could not be restored after a new image: HdsReinstalare marked it as "does not exist" (09.11.2026,
# darog69, Ustym 4K PRO: its plugins were not in the image feeds, and after a new image they did not return). The backup made
# just before writing an image (fa_copia with reface_pachete, from Components/HdsImagineOnline.py and
# Screens/HdsSoftwareUpdate.py) then creates the package from what opkg installed: the control (info/<name>.control or
# status stanza), opkg scripts, and files from info/<name>.list, as they are now on the receiver. It enters plugin.tar.gz
# as a found .ipk (hds-ipk/), so restoring it installs it the same way (ipk_din_copie). Daily and manual backups do not do
# this (CPU time). Limits: MAX_IPK_REFACUT per plugin; BUGET_IPK for all .ipk files in the backup, because the entire
# plugin.tar.gz exceeds MAX_ARHIVA = failed backup, and without a backup the image is not written.
FA_COPIA_REFACE_PACHETE = True
DOSAR_IPK_REFACUTE = ".ipk-refacute"
MAX_IPK_REFACUT = 48 * 1024 * 1024
BUGET_IPK = 40 * 1024 * 1024
CAMPURI_CONTROL = ("Package", "Version", "Architecture", "Maintainer", "Depends", "Pre-Depends", "Recommends", "Suggests",
	"Provides", "Conflicts", "Replaces", "Section", "Priority", "Source", "License", "Homepage", "Description")
SCRIPTURI_OPKG = ("preinst", "postinst", "prerm", "postrm")
META_ACCES = "hds-copie/"
PACHETE_ACCES = META_ACCES + "pachete.json"
# MODULE DEPENDENCIES (CPS0612A, 06.12.2026): see _dependinte_module
CAMPURI_DEPENDINTE = ("Depends", "Pre-Depends")
DOSARE_BIBLIOTECI = ("lib/", "usr/lib/")
MAX_DEPENDINTE = 20
BUGET_IPK_DEPENDINTE = 8 * 1024 * 1024
DOSAR_PANOURI = "etc/hdsatelit/module-panou.d/"
PANOURI_MAXIM = 32
TIPAR_PROGRAM_PANOU = re.compile(r"usr/(?:bin|sbin|softcams|cams)/[A-Za-z0-9_.+-]{1,80}")
PROGRAME_SISTEM_PANOU = ("busybox", "enigma2", "python", "python3", "sh", "bash", "opkg", "init")
SCRIPTURI_SISTEM_PANOU = ("rc", "rcS", "enigma2", "networking", "mountall", "reboot", "halt", "bootmisc")
# HOT0212A (TDN0112S no. 196, b): manifest written by the image for a module started by another program, found by process
# (_module_from_processes). Distinguished by ID; the validator does not accept new fields, so a new backup can also be applied to
# an image with the TDR6 engine used until now.
PREFIX_PANOU_IMAGINE = "imagine-"
MAX_SCRIPT_PROCES = 64 * 1024
MAX_CONFIG_PANOU = 128


def _manifest_panou(date):
	"""A panel declares its complete installation without exposing configuration contents."""
	if len(date) > 16384:
		raise ValueError("panel manifest size")
	p = json.loads(date.decode("utf-8"))
	if not isinstance(p, dict) or set(p) - {"format", "id", "program", "script", "config", "porneste"}:
		raise ValueError("panel manifest fields")
	if p.get("format") != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", str(p.get("id", ""))):
		raise ValueError("panel identity")
	program, script, config = p.get("program"), p.get("script"), p.get("config", [])
	if not isinstance(program, str) or not TIPAR_PROGRAM_PANOU.fullmatch(program):
		raise ValueError("panel program")
	if os.path.basename(program) in PROGRAME_SISTEM_PANOU:
		raise ValueError("panel program kind")
	if p["id"] in ("ssh", "dropbear", "enigma2", "network", "init.d", "hdsatelit", "opkg"):
		raise ValueError("panel reserved identity")
	if not isinstance(script, str) or not re.fullmatch(r"etc/init\.d/[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}", script):
		raise ValueError("panel service")
	if os.path.basename(script) in SCRIPTURI_SISTEM_PANOU:
		raise ValueError("panel system service")
	# HOT0212A (Rule 0): the list can be empty (module without "-c", or all declared files are now missing): files in
	# etc/tuxbox/config enter the backup anyway, and the program and script are restored together.
	if not isinstance(config, list) or len(config) > MAX_CONFIG_PANOU or len(set(config)) != len(config):
		raise ValueError("panel configuration list")
	for name in config:
		if not isinstance(name, str) or _normalizat(name) != name or not name.startswith((DOSAR_CONFIG_ACCES, "etc/" + p["id"] + "/", "usr/keys/", "var/keys/")):
			raise ValueError("panel configuration path")
	if type(p.get("porneste", False)) is not bool:
		raise ValueError("panel start choice")
	return dict(p, config=config, porneste=p.get("porneste", False))


def _fisiere_panou(p):
	return [DOSAR_PANOURI + p["id"] + ".json", p["program"], p["script"]] + p["config"]


def _text_manifest(p):
	"""Panel manifest as bytes (form 1), with keys always in the same order."""
	return json.dumps({"format": 1, "id": p["id"], "program": p["program"], "script": p["script"],
		"config": list(p["config"]), "porneste": bool(p.get("porneste", False))}, sort_keys=True).encode("utf-8")


def _fisier_panou_bun(rad, rel):
	file = _c(rad, rel)
	return os.path.isfile(file) and os.path.realpath(file) == os.path.abspath(file)


def _panouri_copie(rad, manifeste=None):
	"""The panel installations on disk. Discovery never runs a panel.
	HOT0212A (Regula 0, TDN0112S nr 196 c): a wrong or incomplete manifest no longer stops the whole backup. A manifest
	that cannot be read is skipped, a panel whose program or start script is missing is skipped, and a declared
	configuration file that is missing is left out; each case is logged. A panel kept with a shorter list gets its
	corrected manifest in `manifeste` ({rel: bytes}), so the archive declares exactly the files it holds."""
	d = _c(rad, DOSAR_PANOURI.rstrip("/"))
	if not os.path.isdir(d):
		return []
	panouri = []
	for name in sorted(os.listdir(d)):
		if not name.endswith(".json"):
			continue
		if len(panouri) >= PANOURI_MAXIM:
			_jurnal("panel manifests: only the first %d are backed up" % PANOURI_MAXIM)
			break
		try:
			p = _manifest_panou(_citeste_mic(os.path.join(d, name), 16384) or b"")
		except (ValueError, TypeError, UnicodeDecodeError) as eroare:
			_jurnal("panel manifest %s skipped: %s" % (name, eroare))
			continue
		if name != p["id"] + ".json":
			_jurnal("panel manifest %s skipped: the file name is not its id" % name)
			continue
		if not _fisier_panou_bun(rad, p["program"]) or not _fisier_panou_bun(rad, p["script"]):
			_jurnal("panel %s skipped: its program or start script is missing" % p["id"])
			continue
		config = [rel for rel in p["config"] if _fisier_panou_bun(rad, rel)]
		if config != p["config"]:
			_jurnal("panel %s: %d declared configuration files are missing and stay out of the backup"
				% (p["id"], len(p["config"]) - len(config)))
			p = dict(p, config=config)
			if manifeste is not None:
				manifeste[DOSAR_PANOURI + p["id"] + ".json"] = _text_manifest(p)
		panouri.append(p)
	return panouri


def _panouri_arhiva(membri):
	panouri = []
	files = {n: (m, data) for n, m, data in membri}
	for name, m, data in membri:
		if name.startswith(DOSAR_PANOURI) and not m.isdir():
			if not m.isreg() or data is None:
				raise ValueError("panel manifest type")
			p = _manifest_panou(data)
			if name != DOSAR_PANOURI + p["id"] + ".json" or len(panouri) >= 32:
				raise ValueError("panel manifest filename")
			for rel in _fisiere_panou(p):
				if rel not in files or not files[rel][0].isreg() or files[rel][1] is None:
					raise ValueError("incomplete panel archive")
			panouri.append(p)
	return panouri

ANTET_LAMEDB = "eDVB services /4/"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCopieSetari] %s" % text)


def ngettext(unu, multe, n):
	try:
		from Components.HdsImportSurse import ngettext as ng
	except ImportError:
		return unu if n == 1 else multe
	return ng(unu, multe, n)


# ---------------------------------------------------------------- restore notes, translated on display

# 0.7.7 (assistance 594572, SF8008 in Italian: "Settings backup" window shows two notes in Romanian, even though it.po has
# them translated). pune_la_loc runs from enigma2.sh, before enigma2: the language is not loaded, so _() and ngettext() return
# the Romanian text. The notes (and the reasons in their parentheses) are therefore kept untranslated: the base
# Romanian text, arguments, and plural number (Note.form, "note_forma" in rezultat.json), and the text is generated only
# at display time (texte_note: TV window, "Settings backup" row, and web page), in the interface language of that moment.
MAX_ADANCIME_NOTA = 4


def _forma_argument(a):
	"""A note argument, as it enters rezultat.json: the form of a Note (the reason in parentheses, also translated
	at display), a number as a number, otherwise its text (filenames, error names: remain as is)."""
	if isinstance(a, Nota):
		return a.forma
	if isinstance(a, (int, float)) and not isinstance(a, bool):
		return a
	return str(a)


class Nota(str):
	"""The text of a note or reason, with its untranslated form (like Components/HdsPlural.Form). The value is the current
	translation, so whoever uses it as text sees what they saw before (from enigma2.sh: Romanian); .form = {"t": Romanian
	text, "a": [arguments], "p": plural, "n": number} is written to rezultat.json and translated at display (text_nota).
	They are created only via Note.N_ and Note.ngettext: the names are xgettext keywords (N_ from po/Makefile.am
	and ngettext, also recognized after the dot), so the texts remain in enigma2.pot with their translations."""

	def __new__(cls, text, forma):
		o = str.__new__(cls, text)
		o.forma = forma
		return o

	def __reduce__(self):
		# copy and pickle: text and form (str would only give the text, while __new__ also requires the form).
		return (Nota, (str(self), self.forma))

	@staticmethod
	def N_(text, *argumente):
		forma = {"t": text}
		if argumente:
			forma["a"] = [_forma_argument(a) for a in argumente]
		try:
			sablon = _(text)
			valoare = sablon % argumente if argumente else sablon
		except (TypeError, ValueError, KeyError):
			valoare = text % argumente if argumente else text
		return Nota(valoare, forma)

	@staticmethod
	def ngettext(unu, multe, n):
		forma = {"t": unu, "p": multe, "n": int(n)}
		try:
			valoare = ngettext(unu, multe, n) % n
		except (TypeError, ValueError, KeyError):
			valoare = (unu if n == 1 else multe) % n
		return Nota(valoare, forma)


def _text_nota(forma, adancime):
	if isinstance(forma, str):
		return _(forma)
	if adancime > MAX_ADANCIME_NOTA or not isinstance(forma, dict) or not isinstance(forma.get("t"), str):
		raise ValueError("forma notei")
	argumente = tuple(_text_nota(a, adancime + 1) if isinstance(a, dict) else a for a in forma.get("a") or ())
	if isinstance(forma.get("p"), str):
		n = forma.get("n")
		if type(n) is not int:
			raise ValueError("numarul notei")
		return ngettext(forma["t"], forma["p"], n) % (argumente or (n,))
	sablon = _(forma["t"])
	return sablon % argumente if argumente else sablon


def text_nota(forma, rezerva=""):
	"""A note's text in the current language, from its form (Note.form; an element from note_forma). Simple text is translated
	when it is actually an image Romanian text (reinstall queue note, notes from a rezultat.json from before 0.7.7). For a
	broken form or a translation that does not receive arguments: `rezerva` (the text written at restoration)."""
	try:
		return _text_nota(forma, 0)
	except Exception:
		return rezerva


def texte_note(rez):
	"""Notes of a restoration result, in the current language: from note_forma when there is one for each note,
	otherwise from notes (Note kept in memory, or text of a rezultat.json from before 0.7.7: translated only when it is
	a full image text; those with numbers or reasons remain as they were written)."""
	note = rez.get("note") or []
	forme = rez.get("note_forma")
	if not isinstance(forme, list) or len(forme) != len(note):
		forme = None
	texte = []
	for i, n in enumerate(note):
		rezerva = n if isinstance(n, str) else ""
		if forme is not None:
			forma = forme[i]
		elif isinstance(n, Nota):
			forma = n.forma
		else:
			forma = rezerva
		t = text_nota(forma, rezerva)
		if t:
			texte.append(t)
	return texte


# ---------------------------------------------------------------- caile

def radacina(rad=None):
	if rad:
		return rad
	return os.environ.get("HDS_RADACINA") or "/"


def _c(rad, rel):
	return os.path.join(rad, *rel.split("/"))


def mediu_asistenta():
	"""The backup made by Remote Assistance when the team enters ("Restore as it was", 0.6.21) also appears in the backup
	list here (the user sees it, restores it, or deletes it), but not as a location where a new backup is made (internal
	memory does not fill up with manual backups). The location and name come from Components/HdsAsistenta.mediuCopie (a single
	source). -> environment (for backups(), sterge_copia, cere_punerea) or None without backup."""
	try:
		from Components import HdsAsistenta
		m = HdsAsistenta.mediuCopie()
	except Exception:
		return None
	return m if os.path.isdir(m.get("punct") or "") else None


def dosar_restaurare(rad=None):
	return _c(radacina(rad), DOSAR_RESTAURARE)


def cale_jurnal(rad=None):
	return _c(radacina(rad), "home/root/logs/hds-restaurare.log")


def _citeste_mic(cale, maxim=4096):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim)
	except (OSError, IOError):
		return None


def _scrie_atomic(cale, date, mod=None):
	"""Write `date` (bytes) next to target (.new), fsync, then os.replace; `mod` permissions set before moving."""
	nou = cale + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		if mod is not None:
			os.chmod(nou, mod)
		os.replace(nou, cale)
	except Exception:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _sincronizeaza():
	try:
		os.sync()
	except AttributeError:
		pass


def _md5(cale):
	h = hashlib.md5()
	with open(cale, "rb") as f:
		for bucata in iter(lambda: f.read(65536), b""):
			h.update(bucata)
	return h.hexdigest()


# ---------------------------------------------------------------- receiver

def amprenta_aici(rad=None):
	"""sha256 of the MAC address of eth0 (lowercase, no line end), as in copie-de-mana.sh; "" without eth0."""
	rad = radacina(rad)
	cale = os.environ.get("HDS_ETH0") or _c(rad, "sys/class/net/eth0/address")
	date = _citeste_mic(cale, 256)
	if not date:
		return ""
	adresa = date.split(b"\n", 1)[0].replace(b"\r", b"").strip().lower()
	if not adresa:
		return ""
	return hashlib.sha256(adresa).hexdigest()


def model_aici(rad=None):
	rad = radacina(rad)
	cale = os.environ.get("HDS_BOXTYPE") or _c(rad, "proc/stb/info/boxtype")
	date = _citeste_mic(cale, 128)
	if not date:
		return ""
	rand = date.split(b"\n", 1)[0].decode("ascii", "ignore")
	return re.sub(r"[^A-Za-z0-9_.-]", "", rand)[:32]


def versiune_imagine(rad=None):
	"""(version= line from /etc/image-version, version written "0.2.1"), as in HdsCommon.image_version_text:
	16 digits, or 19 when a version part has two digits ("0.3.10", each part on two digits)."""
	date = _citeste_mic(_c(radacina(rad), "etc/image-version"), 4096) or b""
	for rand in date.decode("ascii", "ignore").splitlines():
		if rand.startswith("version="):
			v = re.sub(r"[^0-9]", "", rand[8:])
			if len(v) == 19:
				return v, ("%d.%d.%d" % (int(v[1:3]), int(v[3:5]), int(v[5:7]))) if v[0] == "0" else v[7:15]
			v = v[:16]
			if len(v) == 16:
				return v, ("%s.%s.%s" % (v[1], v[2], v[3])) if v[0] == "0" else v[4:12]
			return v, v
	return "", ""


def baza_versiunii(versiune):
	"""Image base of a version seen by the user: the first two parts ("0.7.0" -> "0.7"). A new base (different OpenEmbedded, different
	Python, different OpenSSL) comes only with a different middle version (0.6.x on Python 3.13 and libssl.so.3, 0.7.x on
	Python 3.14 and OpenSSL 4): binaries of a backup from a different base do not work here. "" when unknown."""
	m = re.match(r"^(\d{1,3})\.(\d{1,3})\.\d{1,3}$", versiune or "")
	return "%d.%d" % (int(m.group(1)), int(m.group(2))) if m else ""


def versiune_tuplu(versiune):
	"""(0, 6, 19) from "0.6.19"; None when the version does not have this form."""
	m = re.match(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})$", versiune or "")
	return tuple(int(x) for x in m.groups()) if m else None


def regula_ssh_aleasa(versiune, pornita):
	"""True when "No password on local network" from the backup (enabled or not) is the user's choice and is being restored: enabled
	anytime; disabled only in a backup from VERSIUNE_FARA_PAROLA_PORNITA onwards (before, disabled could be the factory default
	or one inherited from a restoration). A backup without a good version: disabled is not applied (the image's default
	remains)."""
	if pornita:
		return True
	v = versiune_tuplu(versiune)
	return v is not None and v >= VERSIUNE_FARA_PAROLA_PORNITA


def alta_baza(d, rad=None):
	"""True when the backup (its description) is from a different image base than the current one; a backup without a good version is
	treated as a different base (it is unknown what it was made on); without the current version (probes), the same base."""
	acum = baza_versiunii(versiune_imagine(rad)[1])
	return bool(acum) and baza_versiunii(d.get("versiune", "")) != acum


def _uptime():
	u = os.environ.get("HDS_UPTIME")
	if u:
		try:
			return int(float(u))
		except ValueError:
			pass
	try:
		with open("/proc/uptime", "r", encoding="ascii") as f:
			return int(float(f.read().split()[0]))
	except (OSError, ValueError, IndexError):
		return int(time.time())


def _boot_id(rad):
	cale = os.environ.get("HDS_BOOT_ID") or _c(rad, "proc/sys/kernel/random/boot_id")
	date = _citeste_mic(cale, 128) or b""
	return re.sub(r"[^0-9a-f-]", "", date.split(b"\n", 1)[0].decode("ascii", "ignore"))[:40]


def _data_text(t):
	try:
		return time.strftime("%d.%m.%Y %H:%M", time.localtime(int(t)))
	except (ValueError, OverflowError, OSError):
		return ""


# ---------------------------------------------------------------- environments

def _dosar_recuperare(rad):
	"""Folders where Maintenance Mode searches for the image on the stick (Components/HdsRecuperare.py,
	showiframe calculation), e.g., ["amiko/viper4kv20/", "dinobot/u57/"]; [] when unknown."""
	try:
		from Components import HdsRecuperare
	except ImportError:
		return []
	try:
		return HdsRecuperare.dosarePeStick(HdsRecuperare.calculeaza(rad))
	except Exception:
		return []


def este_stick_de_actualizare(punct, dosar_recuperare=""):
	"""The stick from which the image is written: it has one of the Maintenance Mode folders or e2/update/ (update
	screen from the menu)."""
	dosare = [dosar_recuperare] if isinstance(dosar_recuperare, str) else (dosar_recuperare or [])
	for dosar in dosare:
		if dosar and os.path.isdir(os.path.join(punct, *dosar.strip("/").split("/"))):
			return True
	return os.path.isdir(os.path.join(punct, "e2", "update"))


def _medii_de_proba():
	rez = []
	for parte in (os.environ.get("HDS_COPIE_MEDII") or "").split(";"):
		if not parte.strip():
			continue
		bucati = parte.split("|")
		punct = bucati[0]
		fel = bucati[1] if len(bucati) > 1 and bucati[1] in ("stick", "disc") else "stick"
		eticheta = bucati[2] if len(bucati) > 2 else os.path.basename(punct.rstrip("/\\"))
		rez.append({"punct": punct, "dispozitiv": "", "fel": fel, "eticheta": eticheta})
	return rez


def nume_mediu(mediu):
	fel = mediu.get("fel")
	if fel == "intern":
		# MIG0312A: internal location of writing without a stick (userdata partition, outside the written area).
		return _("Memoria receptorului (copia de la instalarea fără stick)")
	nume = mediu.get("eticheta") or mediu.get("punct") or ""
	try:
		from Components.Harddisk import storagePathName
		place = mediu.get("punct") or ""
		text = storagePathName(place)
		if text != place:
			nume = text
	except ImportError:
		pass
	if fel == "disc":
		text = _("Disc „%s”") % nume
	elif (mediu.get("dispozitiv") or "").startswith("/dev/mmcblk"):
		text = _("Card de memorie „%s”") % nume
	else:
		text = _("Stick USB „%s”") % nume
	if mediu.get("actualizare"):
		text += " " + _("(stickul de actualizare)")
	return text


# INTERNAL LOCATION (MIG0312A, 03.12.2026): "New image" without a stick puts the backup and scriere.json in the userdata partition of the
# memory, outside the written location (Tools/MediuImagine, INTERNAL LOCATION), mounted entirely at its point (/media/hds-loc-intern).
# At the first boot of the written image, the backup is searched for there too: boot() mounts the location when needed (first boot,
# or a request or interrupted restore that points there), and media() provides it, at the end, as long as it is mounted. Without scriere.json
# there, the location does not remain mounted after boot(), so an older backup from memory is not chosen alone. HDS_LOC_INTERN (tests
# only): the fake point under HDS_RADACINA counts as mounted when it exists, and mounting/unmounting does not run.

def _mediu_imagine():
	try:
		from Tools import MediuImagine as M
	except ImportError:
		return None
	return M if hasattr(M, "locIntern") and hasattr(M, "monteazaLocIntern") else None


def punct_intern(rad=None):
	"""The internal location point (under the probes root, when different), or None without new MediuImagine."""
	M = _mediu_imagine()
	if M is None:
		return None
	rad = radacina(rad)
	return M.PUNCT_LOC_INTERN if rad == "/" else _c(rad, M.PUNCT_LOC_INTERN.lstrip("/"))


def loc_intern_montat(rad=None):
	"""The internal location point if currently mounted, otherwise None."""
	p = punct_intern(rad)
	if not p:
		return None
	if os.environ.get("HDS_LOC_INTERN"):
		return p if os.path.isdir(p) else None
	try:
		with open("/proc/mounts", "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				c = rand.split()
				if len(c) >= 2 and c[1].replace("\\040", " ") == p:
					return p
	except (OSError, IOError):
		pass
	return None


def _are_scriere(punct):
	return bool(punct) and os.path.isfile(os.path.join(punct, "hdsatelit", "imagine-noua", "scriere.json"))


def monteaza_loc_intern(rad=None):
	"""Mounts the internal location, when the receiver has it; its point or None. Do not throw."""
	rad = radacina(rad)
	M = _mediu_imagine()
	if M is None:
		return None
	if os.environ.get("HDS_LOC_INTERN"):
		return loc_intern_montat(rad)
	try:
		cmdline = (_citeste_mic(_c(rad, "proc/cmdline"), 8192) or b"").decode("utf-8", "surrogateescape")
		li = M.locIntern(cmdline=cmdline, sysBlock=_c(rad, "sys/class/block"))
		if not li:
			return None
		punct, motiv = M.monteazaLocIntern(li, punct=punct_intern(rad))
		if not punct:
			_jurnal("locul intern din memorie nu s-a montat: %s" % motiv)
		return punct
	except Exception as eroare:
		_jurnal("locul intern din memorie: %s" % eroare.__class__.__name__)
		return None


def demonteaza_loc_intern(rad=None):
	"""Unmounts the internal location (only ours). Do not throw."""
	M = _mediu_imagine()
	if M is None or os.environ.get("HDS_LOC_INTERN"):
		return
	try:
		M.demonteazaLocIntern(punct=punct_intern(rad))
	except Exception as eroare:
		_jurnal("demontarea locului intern: %s" % eroare.__class__.__name__)


def medii(rad=None, cale_mounts=None):
	"""Where a backup can be made: mounted sticks and disks (HdsImportSurse.media: via /proc/mounts), excluding
	internal memory. Update stick first, then other sticks, then disks. Each: {"id" (mount point),
	"point", "type", "label", "update", "name"}. At the end, while mounted, the internal location of writing
	without a stick (MIG0312A, type "internal")."""
	rad = radacina(rad)
	lista = _medii_de_proba()
	if not lista and not os.environ.get("HDS_COPIE_MEDII"):
		try:
			from Components import HdsImportSurse
			# AS366: and the entire partition of the stick or disk from which the image boots (Vu+ location on the stick).
			lista = HdsImportSurse.medii(cale_mounts or HdsImportSurse.CALE_MOUNTS, discul_pornirii=True)
		except Exception as eroare:
			_jurnal("mediile: %s" % eroare.__class__.__name__)
			lista = []
	dosar = _dosar_recuperare(rad)
	rez = []
	for m in lista:
		if m.get("fel") not in ("stick", "disc") or not os.path.isdir(m.get("punct", "")):
			continue
		m = dict(m)
		m["actualizare"] = m["fel"] == "stick" and este_stick_de_actualizare(m["punct"], dosar)
		m["id"] = m["punct"]
		m["nume"] = nume_mediu(m)
		rez.append(m)
	rez.sort(key=lambda m: (0 if m["actualizare"] else 1, 0 if m["fel"] == "stick" else 1))
	intern = loc_intern_montat(rad)
	if intern and os.path.isdir(intern) and intern not in [m["punct"] for m in rez]:
		m = {"punct": intern, "dispozitiv": "", "fel": "intern", "eticheta": "", "actualizare": False, "id": intern}
		m["nume"] = nume_mediu(m)
		rez.append(m)
	return rez


def mediu_dupa_id(id_mediu, lista):
	for m in lista:
		if m["id"] == id_mediu:
			return m
	return None


def mediu_implicit(lista):
	"""The update stick if inserted (flash is done from it), otherwise the first stick, otherwise the disk. Never the internal location
	of writing without a stick (MIG0312A): it is mounted only as long as the writing or first boot lasts."""
	for m in lista or []:
		if m.get("fel") != "intern":
			return m
	return None


# ---------------------------------------------------------------- creating the backup

def _nume_de_modul(nume):
	"""A word from `nume` (split at any non-alphanumeric sign) has the form of conditional access module
	names: ends in cam, cams, or camd, with or without trailing digits. No name list; same rule as in
	Components/HdsImportSurse.py (_module_name), also written here so the module works alone (boot)."""
	return any(TIPAR_CUVANT_ACCES.search(c) for c in re.split(r"[^a-z0-9]+", nume.lower()))


def semn_alegere_modul(rel):
	"""`rel` (path under etc/enigma2) is actually one of SEMNE_ALEGERE_MODUL: the prefix and a type, directly in etc/enigma2."""
	for prefix in SEMNE_ALEGERE_MODUL:
		if rel.startswith(prefix) and _NUME_FEL_ACCES.match(rel[len(prefix):]):
			return True
	return False


# AS556 (06.12.2026, Lanus, SF8008): the memory of our independent DVB-I plugin logos (HdsDvbIIndependent, CacheSigle in
# /etc/enigma2/hds-dvbi-independent-picon: 266 MB, 2933 of pictures) rebuilds itself and is not a setting. With it in the
# backup, settings.tar.gz exceeded MAX_ARHIVA, the backup failed, and "New image from internet" stopped every time (T_FARA_COPIE).
DOSARE_MEMORIE_SIGLE = ("hds-dvbi-independent-picon",)
SIGLE_IN_COPIE = tuple("etc/enigma2/%s/" % x for x in DOSARE_MEMORIE_SIGLE)          # older copies still have them
# Any other large logo or cache folder in etc/enigma2, of another plugin (_large_memories): over PRAG_MEMORIE_MARE
# and with the memory name or almost only pictures. The one with "cache" in the name is always skipped (it rebuilds); logos
# (picon, logo, pictures) are skipped only when, with them, the backup would exceed its limits (i.e., it would fail anyway),
# largest first: settings.tar.gz estimated over BUGET_SETARI (full logos, because pictures don't compress, the rest at one
# third; the true limit is MAX_ARHIVA compressed), raw bytes over MAX_DECOMPRIMAT or entries over BUGET_MEMBRI. Otherwise,
# it enters as before. Each skipped folder has a line in the log.
PRAG_MEMORIE_MARE = 16 * 1024 * 1024
# CCS2312A: a folder with this many files is a candidate too, however small: over MAX_MEMBRI the restore refuses the whole copy
PRAG_MEMORIE_FISIERE = 1000
BUGET_SETARI = 48 * 1024 * 1024
BUGET_MEMBRI = MAX_MEMBRI - 1000
TIPAR_NUME_CACHE = re.compile(r"cache", re.I)
TIPAR_NUME_SIGLE = re.compile(r"picon|logo", re.I)
SUFIXE_POZE = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp")


def _exclus_setari(rel):
	"""Members of etc/enigma2 that do not enter the backup, per each name in the path (like --exclude from copie-de-mana.sh,
	but module names are recognized by the general rule _module_name, broader than the two script names). Image
	signs with the type in the name (SEMNE_ALEGERE_MODUL) and user bouquets (TIPAR_BUCHET) enter."""
	if rel.startswith(".hds-google-") and "/" not in rel:
		return True
	# FLH2112A: the search index and its working files are rebuilt from the lists; ~65 forgotten snapshots (150 MB) came
	# back on a receiver from such a copy
	if rel.startswith(".hds-index-") and "/" not in rel:
		return True
	# the journal of a disk exchange and the one put aside (.nerecuperat) hold the whole settings, token too, and the disks of now
	if rel.startswith("hds-hdd-transactie.json") and "/" not in rel:
		return True
	if rel.split("/", 1)[0] in DOSARE_MEMORIE_SIGLE:
		return True
	if semn_alegere_modul(rel) or TIPAR_BUCHET.match(rel):
		return False
	for nume in rel.split("/"):
		if nume.startswith("settings") or nume in (".hds-setari-din-copie", ".hds-fat-referinte"):
			return True
		if nume.endswith(".nou") or re.search(r"\.nou\.[0-9]+$", nume):
			return True
		if nume in SEMNE_PORNIRE:
			return True
		if _nume_de_modul(nume):
			return True
	return False


def _info_tar(nume, st, fel=tarfile.REGTYPE):
	ti = tarfile.TarInfo(nume)
	ti.type = fel
	ti.mode = stat.S_IMODE(st.st_mode) if st is not None else 0o644
	ti.mtime = int(st.st_mtime) if st is not None else int(time.time())
	ti.uid = ti.gid = 0
	ti.uname = ti.gname = "root"
	if nume == "etc/enigma2/hds_iptv" or nume.startswith("etc/enigma2/hds_iptv/"):
		ti.mode = 0o700 if fel == tarfile.DIRTYPE else 0o600
	return ti


def _adauga_fisier(tf, cale, nume, st=None, maxim=None):
	st = st or os.lstat(cale)
	ti = _info_tar(nume, st)
	with open(cale, "rb") as f:
		date = f.read() if maxim is None else f.read(maxim + 1)
	if maxim is not None and len(date) > maxim:
		raise LimitaCopie("fisier prea mare")
	ti.size = len(date)
	tf.addfile(ti, io.BytesIO(date))
	return len(date)


def _adauga_date(tf, nume, date, mod=0o644):
	ti = _info_tar(nume, None)
	ti.mode = mod
	ti.size = len(date)
	tf.addfile(ti, io.BytesIO(date))


def _adauga_dosar(tf, nume, st=None):
	ti = _info_tar(nume, st, tarfile.DIRTYPE)
	if st is None:
		ti.mode = 0o755
	tf.addfile(ti)


def _adauga_setari(tf, fisiere):
	"""The listed files of etc/enigma2 and etc/tuxbox (_fisiere_setari). The listing can be minutes old on a slow stick, and
	the working files of lists and guides live for a moment: a file that is gone is tried once more at the end (a bouquet
	being replaced just then), then left out with a log line, without refusing the whole copy (AS352)."""
	rand = list(fisiere)
	for ultima in (False, True):
		lipsa = []
		for c, n, este_dosar in rand:
			try:
				if este_dosar:
					_adauga_dosar(tf, n, os.lstat(c))
				else:
					_adauga_fisier(tf, c, n)
			except FileNotFoundError:
				lipsa.append((c, n, este_dosar))
				if ultima:
					_jurnal("%s a disparut in timpul copiei; copia merge fara el" % n)
		rand = lipsa


def _deschide_tar_scriere(cale):
	f = open(cale, "wb")
	tf = tarfile.open(fileobj=f, mode="w:gz", format=tarfile.GNU_FORMAT, compresslevel=6)
	return f, tf


def _inchide_tar_scriere(f, tf):
	tf.close()
	f.flush()
	os.fsync(f.fileno())
	f.close()


def _marime_dosar(cale):
	"""(bytes, bytes in pictures, files) of regular files in the folder, without following links."""
	total = poze = nr = 0
	for dosar, _dosare, fisiere in os.walk(cale):
		for n in fisiere:
			try:
				st = os.lstat(os.path.join(dosar, n))
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				total += st.st_size
				nr += 1
				if n.lower().endswith(SUFIXE_POZE):
					poze += st.st_size
	return total, poze, nr


def _memorie(cale, rel, sus):
	"""None for a regular folder in etc/enigma2. "cache": large memory (over PRAG_MEMORIE_MARE) with "cache" in the name, skipped
	by backup (the plugin rebuilds it). (bytes, rel): large logo folder (names with picon/logo or, directly in etc/enigma2,
	at least 80% of bytes in pictures), skipped only if otherwise the backup wouldn't fit (_without_large_logos)."""
	nume = rel.rsplit("/", 1)[-1]
	cache = bool(TIPAR_NUME_CACHE.search(nume))
	sigle = bool(TIPAR_NUME_SIGLE.search(nume))
	if not (cache or sigle or sus):
		return None
	total, poze, nr = _marime_dosar(cale)
	if total <= PRAG_MEMORIE_MARE and nr <= PRAG_MEMORIE_FISIERE:
		return None
	if cache and total > PRAG_MEMORIE_MARE:
		_jurnal("copia sare etc/enigma2/%s: memorie (cache) de %d MB, se reface singura" % (rel, total >> 20))
		return "cache"
	if cache or sigle or poze * 5 >= total * 4:
		return (total, rel)
	return None


def _fara_sigle_mari(rez, sigle):
	"""Removes large logo folders from the backup list, largest first, only as long as the backup would exceed its limits
	(with them it would fail anyway, and without a backup the new image is not written): estimated compressed size (logos left
	full, rest at one third) over BUGET_SETARI, raw bytes over MAX_DECOMPRIMAT without a reserve, or entries over
	BUGET_MEMBRI."""
	if not sigle:
		return rez
	marimi = {}
	for c, n, este_dosar in rez:
		if not este_dosar:
			try:
				marimi[n] = os.lstat(c).st_size
			except OSError:
				marimi[n] = 0
	def in_sigle(n):
		return any(n == "etc/enigma2/" + r or n.startswith("etc/enigma2/" + r + "/") for _o, r in sigle)

	def incape():
		total = sum(marimi.values())
		poze = sum(v for n, v in marimi.items() if in_sigle(n))
		return (poze + (total - poze) // 3 <= BUGET_SETARI and total <= MAX_DECOMPRIMAT - 16 * 1024 * 1024
			and len(rez) <= BUGET_MEMBRI)

	for _octeti, rel in sorted(sigle, reverse=True):
		if incape():
			break
		prefix = "etc/enigma2/" + rel
		scos = [x for x in rez if x[1] == prefix or x[1].startswith(prefix + "/")]
		if not scos:
			continue
		rez = [x for x in rez if not (x[1] == prefix or x[1].startswith(prefix + "/"))]
		octeti = sum(marimi.pop(x[1], 0) for x in scos if not x[2])
		_jurnal("copia sare etc/enigma2/%s: %d MB de sigle (%d intrari); cu ele copia setarilor nu incapea"
			% (rel, octeti >> 20, len(scos)))
	return rez


def _nume_de_nepus(nume):
	"""CCS2312A: a name with a control sign or a backslash (a \\r left by a script written on Windows) makes the restore refuse the
	whole archive (_parcurge): that file alone stays out."""
	if _normalizat(nume) is not None:
		return False
	_jurnal("copia sare %r: numele are semne pe care punerea la loc le refuza" % nume)
	return True


def _fisiere_setari(rad):
	"""[(path, name in archive, este_dosar)]: all of etc/enigma2 (without exclusions, links, and large logo or
	plugin cache memories, _memory) and etc/tuxbox/*.xml."""
	rez = []
	sigle = []
	e2 = _c(rad, "etc/enigma2")
	if os.path.isdir(e2) and not os.path.islink(e2):
		rez.append((e2, "etc/enigma2", True))
		for dosar, dosare, fisiere in os.walk(e2):
			rel_dosar = os.path.relpath(dosar, e2).replace("\\", "/")
			rel_dosar = "" if rel_dosar == "." else rel_dosar + "/"
			pastrate = []
			for d in sorted(dosare):
				cale = os.path.join(dosar, d)
				if os.path.islink(cale) or _exclus_setari(rel_dosar + d) or _nume_de_nepus("etc/enigma2/" + rel_dosar + d):
					continue
				fel = _memorie(cale, rel_dosar + d, rel_dosar == "")
				if fel == "cache":
					continue
				if fel:
					sigle.append(fel)
				pastrate.append(d)
				rez.append((cale, "etc/enigma2/" + rel_dosar + d, True))
			dosare[:] = pastrate
			for n in sorted(fisiere):
				cale = os.path.join(dosar, n)
				if _exclus_setari(rel_dosar + n) or "etc/enigma2/" + rel_dosar + n == PACHETE_COPIE or \
						_nume_de_nepus("etc/enigma2/" + rel_dosar + n):
					continue
				try:
					st = os.lstat(cale)
				except OSError:
					continue
				if stat.S_ISREG(st.st_mode):
					rez.append((cale, "etc/enigma2/" + rel_dosar + n, False))
		rez = _fara_sigle_mari(rez, sigle)
	tux = _c(rad, "etc/tuxbox")
	if os.path.isdir(tux) and not os.path.islink(tux):
		xml = []
		for n in sorted(os.listdir(tux)):
			cale = os.path.join(tux, n)
			if n.endswith(".xml") and os.path.isfile(cale) and not os.path.islink(cale):
				xml.append((cale, "etc/tuxbox/" + n, False))
		if xml:
			rez.append((tux, "etc/tuxbox", True))
			rez.extend(xml)
	return rez


def text_settings_fara_token(text):
	"""settings without the web interface token and without config.crash.enabledebug, without CR."""
	randuri = []
	for rand in (text or "").splitlines():
		rand = rand.rstrip("\r")
		if rand.split("=", 1)[0].strip() in CHEI_SCOASE_DIN_COPIE:
			continue
		randuri.append(rand)
	return "\n".join(randuri) + ("\n" if randuri else "")


def _text_settings_de_pe_disc(rad):
	date = _citeste_mic(_c(rad, "etc/enigma2/settings"), 4 * 1024 * 1024)
	return None if date is None else date.decode("utf-8", "surrogateescape")


def curata_resolv(text):
	"""resolv.conf without "nameserver 0.0.0.0" (written by udhcpc) and without empty "nameserver"; empty lines:
	none at start and end, at most one between two lines (like curata_resolv from copie-de-mana.sh). None if
	no nameserver remains."""
	iesire = []
	gol = False
	for rand in (text or "").splitlines():
		r = rand.rstrip("\r")
		if re.match(r"^\s*nameserver\s+0\.0\.0\.0\s*$", r) or re.match(r"^\s*nameserver\s*$", r):
			continue
		if not r.strip():
			gol = True
			continue
		if gol and iesire:
			iesire.append("")
		gol = False
		iesire.append(r)
	if not any(re.match(r"^\s*nameserver\s", r) for r in iesire):
		return None
	return "\n".join(iesire) + "\n"


def _lista_opkg(cale):
	"""Paths in info/<package>.list (what "opkg files" shows), relative to root, without ".."."""
	rez = []
	date = _citeste_mic(cale, 1024 * 1024) or b""
	for rand in date.decode("utf-8", "replace").splitlines()[:MAX_MEMBRI]:
		cale_fisier = rand.split("\t", 1)[0].strip()
		if not cale_fisier.startswith("/"):
			continue
		norm = _normalizat(cale_fisier.lstrip("/"))
		if norm:
			rez.append(norm)
	return rez


def _strofe_status(rad):
	"""{package: stanza from /var/lib/opkg/status}."""
	rez = {}
	date = _citeste_mic(_c(rad, "var/lib/opkg/status"), 8 * 1024 * 1024) or b""
	for strofa in re.split(r"\n\s*\n", date.decode("utf-8", "replace")):
		m = re.search(r"^Package:\s*(\S+)", strofa, re.M)
		if m:
			rez[m.group(1)] = strofa.strip("\n") + "\n"
	return rez


def _camp(strofa, nume):
	m = re.search(r"^%s:\s*(.*)$" % re.escape(nume), strofa or "", re.M)
	return m.group(1).strip() if m else ""


def feluri_din_nume_acces(nume, legatura):
	"""Types of access modules from names found in etc/init.d (same rule as HdsInterfeteCam.feluri_din_nume):
	a name N with empty spot N.None or with link N to a script N.<x>; type ending in "cam" first.
	`legatura(n)`: link target n or None."""
	toate = set(nume)
	candidati = set()
	for n in toate:
		c = n.split(".", 1)[0]       # prefix of a script N.<x> or the link N itself
		if _NUME_FEL_ACCES.match(c):
			candidati.add(c)
	rez = []
	for c in candidati:
		if c + "." + SUFIX_GOL_ACCES in toate:
			rez.append(c)
			continue
		t = legatura(c)
		if t:
			b = os.path.basename(t)
			if b.startswith(c + ".") and len(b) > len(c) + 1:
				rez.append(c)
	rez.sort(key=lambda f: (not TIPAR_FEL_PRINCIPAL.search(f), f.lower(), f))
	return rez


def feluri_acces(rad=None):
	"""Types of access modules from the receiver in `rad` (etc/init.d); [] when the folder is not read."""
	initd = _c(radacina(rad), "etc/init.d")
	try:
		nume = os.listdir(initd)
	except OSError:
		return []
	return feluri_din_nume_acces(nume, lambda n: _citeste_legatura(os.path.join(initd, n)))


def _dosare_programe(feluri):
	"""usr/<type>s/ for each type: folders where packages place their programs (OE-A convention)"""
	return tuple("usr/%ss/" % f for f in feluri)


def _e_fisier_de_acces(rel, feluri):
	"""a program from a type's program folder or a script <type>.<x> (other than the empty slot)"""
	if feluri and rel.startswith(_dosare_programe(feluri)):
		return True
	m = TIPAR_SCRIPT_ACCES.match(rel)
	return bool(m and m.group(1) in feluri and m.group(2) != SUFIX_GOL_ACCES)


def module_acces(rad=None, sistem=None):
	"""What enters the conditional access module backup: {"packages": [{"name", "version", "architecture", "files",
	"info", "stanza", "ipk"}], "free": [rel], "config": [rel], "links": [rel], "types": [type],
	"manifests": {rel: bytes}}. "manifests" = panel manifests written by the image only in the archive (HOT0212A:
	those of modules started by another program and those matching found files). `sistem`: reading /proc (probes give a
	fake one); without it, HdsModuleAcces.SistemAcces on root `rad`. Read-only."""
	rad = radacina(rad)
	feluri = feluri_acces(rad)
	rez = {"pachete": [], "libere": [], "config": [], "legaturi": [], "feluri": feluri, "manifeste": {}}
	info = _c(rad, "var/lib/opkg/info")
	strofe = _strofe_status(rad)
	ale_pachetelor = set()
	toate_pachetele = set()
	al_cui = {}   # path of a library (lib/, usr/lib/) -> the package that contains it (_dependinte_module)
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		liste = []
	for n in liste:
		pachet = n[:-5]
		if not TIPAR_PACHET.match(pachet):
			continue
		fisiere = _lista_opkg(os.path.join(info, n))
		toate_pachetele.update(fisiere)
		for f in fisiere:
			if f.startswith(DOSARE_BIBLIOTECI):
				al_cui.setdefault(f, pachet)
		if not any(_e_fisier_de_acces(f, feluri) for f in fisiere):
			continue
		strofa = strofe.get(pachet, "")
		# FAE1612S: a package known only by its opkg lists (an earlier restore wrote its files without a status stanza)
		# takes its version and architecture from info/<pkg>.control, so the copy does not say "" for them
		control = strofa or (_citeste_mic(os.path.join(info, pachet + ".control"), 64 * 1024) or b"").decode(
			"utf-8", "replace")
		p = {
			"nume": pachet,
			"versiune": _camp(control, "Version"),
			"arhitectura": _camp(control, "Architecture"),
			"fisiere": [f for f in fisiere if os.path.lexists(_c(rad, f))],
			"info": [],
			"strofa": strofa,
			"ipk": None,
		}
		for sufix in SUFIXE_INFO_OPKG:
			rel = "var/lib/opkg/info/%s.%s" % (pachet, sufix)
			if os.path.isfile(_c(rad, rel)) and not os.path.islink(_c(rad, rel)):
				p["info"].append(rel)
		p["ipk"] = _gaseste_ipk(rad, p)
		ale_pachetelor.update(fisiere)
		rez["pachete"].append(p)
	# programs and scripts installed without opkg
	for dosar_programe in _dosare_programe(feluri):
		prog = _c(rad, dosar_programe.rstrip("/"))
		if os.path.isdir(prog) and not os.path.islink(prog):
			for n in sorted(os.listdir(prog)):
				rel = dosar_programe + n
				if rel not in ale_pachetelor and os.path.isfile(_c(rad, rel)) and not os.path.islink(_c(rad, rel)):
					rez["libere"].append(rel)
	initd = _c(rad, "etc/init.d")
	try:
		scripturi = sorted(os.listdir(initd))
	except OSError:
		scripturi = []
	for n in scripturi:
		rel = "etc/init.d/" + n
		cale = _c(rad, rel)
		if _e_fisier_de_acces(rel, feluri) and rel not in ale_pachetelor and os.path.isfile(cale) \
				and not os.path.islink(cale):
			rez["libere"].append(rel)
		elif TIPAR_LEGATURA_ALEASA.match(rel) and _legatura_buna(rel, _citeste_legatura(cale), feluri):
			rez["legaturi"].append(rel)
	for nivel in "0123456S":
		d = _c(rad, "etc/rc%s.d" % nivel)
		try:
			nume = sorted(os.listdir(d))
		except OSError:
			continue
		for n in nume:
			rel = "etc/rc%s.d/%s" % (nivel, n)
			if TIPAR_LEGATURA_RC.match(rel) and _legatura_buna(rel, _citeste_legatura(_c(rad, rel)), feluri):
				rez["legaturi"].append(rel)
	cfg = _c(rad, DOSAR_CONFIG_ACCES.rstrip("/"))
	if os.path.isdir(cfg) and not os.path.islink(cfg):
		for dosar, dosare, fisiere in os.walk(cfg):
			dosare[:] = sorted(d for d in dosare if not os.path.islink(os.path.join(dosar, d)))
			rel_dosar = os.path.relpath(dosar, _c(rad, "")).replace("\\", "/")
			for n in sorted(fisiere):
				cale = os.path.join(dosar, n)
				if os.path.isfile(cale) and not os.path.islink(cale):
					rez["config"].append(rel_dosar + "/" + n)
	for rel in FISIERE_CONFIG_ACCES:
		cale = _c(rad, rel)
		if rel not in ale_pachetelor and rel not in rez["libere"] and os.path.isfile(cale) and not os.path.islink(cale):
			rez["config"].append(rel)
	for panel in _panouri_copie(rad, rez["manifeste"]):
		rez["libere"].extend(n for n in _fisiere_panou(panel) if n not in rez["libere"] and n not in rez["config"])
	_module_din_procese(rad, rez, toate_pachetele, sistem)
	_alese_din_procese(rad, rez, sistem)
	rez["pachete"] = _dependinte_module(rad, rez, strofe, al_cui) + rez["pachete"]
	return rez


def _alese_din_procese(rad, rez, sistem=None):
	"""RSC2012A (Viper .129, 19.12 22:46): OSCam from its package was running (oscam.ccache written 21:42, oscam.srvid2
	22:10), but the copy had no chosen link etc/init.d/softcam, so after the new image the module stayed on softcam.None
	and the Panel had no module web button. For a type without a usable chosen link (missing, or pointing to the empty
	script while the user did not choose None), a running module of that type whose script is in the list becomes the
	choice stored in the copy: res["legaturi_proces"] = {"etc/init.d/<type>": "<type>.<x>"}, written in the archive as
	a link, so any image that restores links (0.7.6 and newer) starts it. Read-only; nothing is discarded."""
	rez.setdefault("legaturi_proces", {})
	try:
		M = _hm()
		sistem = sistem or M.SistemAcces(radacina=rad)
		stari = M.feluri_de_aratat(sistem, pregateste=False)
	except Exception as eroare:
		_jurnal("running module without a chosen link: %s" % textEroare(eroare))
		return
	for st in stari:
		fel = getattr(st, "fel", None)
		if not fel or not _NUME_FEL_ACCES.match(fel):
			continue
		rel = "etc/init.d/" + fel
		tinta = _citeste_legatura(_c(rad, rel)) if rel in rez["legaturi"] else None
		if tinta and not tinta.endswith("." + SUFIX_GOL_ACCES):
			continue
		if tinta and os.path.lexists(_c(rad, "etc/enigma2/" + SEMNE_ALEGERE_MODUL[0] + fel)):
			continue   # the user chose None for this type: the running module was started outside the choice
		pornite = [e for e in getattr(st, "emulatoare", []) if getattr(e, "pids", None)
			and getattr(e, "sufix", "") not in ("", SUFIX_GOL_ACCES)]
		if len(pornite) != 1:
			continue   # none running, or two at once: no single choice to remember
		script = "%s.%s" % (fel, pornite[0].sufix)
		if not _legatura_buna(rel, script, [fel]) or not os.path.isfile(_c(rad, "etc/init.d/" + script)):
			continue
		rez["legaturi_proces"][rel] = script
		_jurnal("module running without a chosen link: the copy remembers %s -> %s" % (rel, script))


# ---------------------------------------------------------------- module dependencies (CPS0612A, 06.12.2026) Test
# on .122 (Amiko Viper 4K V20, 06.12, IMN0512A): after step (image 0.8.0 written from "New image", copy restored on the same base)
# oscam, ncam, oscam-emu and oscam-smod would not start: "libpcsclite.so.1: cannot open shared object file". The copy restored
# module files and their opkg stanzas, but not the packages they need (pcsc-lite-lib is not in image 0.8.0 from 27.11). Now
# the copy also takes module dependencies not included with the image: closing the Depends and Pre-Depends fields of module
# packages (with Provides) and packages providing libraries required by module programs (DT_NEEDED, read with
# HdsBibliotecaLipsa.citesteElf; and for programs added without opkg), excluding those needed by packages that come with the
# image (image installation time, as HdsReinstalare.pluginuri_puse_de_om): libc, OpenSSL and others also come with the new image.
# Each enters pachete.json with "dependency": true and "libraries" (what it provides from DT_NEEDED), ONLY with its .ipk (from
# opkg memory or rebuilt from installed files: _ipk_dependencies), without files, without opkg info and without stanza. Thus any
# restore of this format (and that of image 0.8.0 from 27.11, which doesn't know about the field) performs "opkg install" on .ipk,
# without network (opkg does not downgrade and does not reinstall an equal version, so nothing is overwritten), and if it fails
# the package remains uninstalled and enters the reinstallation queue from feed (_missing_module_queue), without a stanza saying it
# is installed. Dependencies stay before modules in the list: a module with .ipk finds them installed.

def _nume_din_camp(text):
	"""Package names from a Depends, Pre-Depends or Provides field ("a (>= 1), b | c"), without versions; for "a |
	b" both."""
	rez = []
	for parte in re.split(r"[,|]", text or ""):
		n = re.split(r"[\s(]", parte.strip(), 1)[0]
		if TIPAR_PACHET.match(n):
			rez.append(n)
	return rez


def _strofa_instalata(strofa):
	stare = _camp(strofa, "Status").split()
	return "installed" in stare and "not-installed" not in stare


def _hbl():
	try:
		from Components import HdsBibliotecaLipsa as BL
	except ImportError:  # probes on PC: module loaded alone, from the Components folder
		import HdsBibliotecaLipsa as BL
	return BL


def _biblioteci_cerute(rad, rel):
	"""DT_NEEDED libraries of file `rel` when it is a dynamic ELF (of this receiver's processor, on the real root);
	[] otherwise. Header only, nothing executed."""
	cale = _c(rad, rel)
	try:
		if not os.path.isfile(cale) or os.path.islink(cale) or os.path.getsize(cale) > MAX_ARHIVA:
			return []
		BL = _hbl()
		elf = BL.citesteElf(open(cale, "rb"))
		if not elf:
			return []
		noi = BL.masinaNoastra() if rad == "/" else None
		if noi is not None and elf[0] != noi:
			return []
		return [b for b in elf[2] if b and "/" not in b]
	except Exception:
		return []


def _dependinte_module(rad, rez, strofe, al_cui):
	""""dependency" entries for rez["packages"] (result of module_acces), see above. `strofe`: _status_stanzas;
	`al_cui`: {library path: package}. Read-only; do not discard."""
	try:
		module = set(p["nume"] for p in rez["pachete"])
		if not module and not rez["libere"]:
			return []
		instalate = dict((n, s) for n, s in strofe.items() if _strofa_instalata(s))
		ofera = {}
		for n, s in instalate.items():
			ofera.setdefault(n, set()).add(n)
			for v in _nume_din_camp(_camp(s, "Provides")):
				ofera.setdefault(v, set()).add(n)

		def cerute(n):
			gasite = set()
			for camp in CAMPURI_DEPENDINTE:
				for d in _nume_din_camp(_camp(instalate.get(n, ""), camp)):
					gasite.update(ofera.get(d, ()))
			return gasite

		directe = set()
		biblioteci = {}
		for rel in [f for p in rez["pachete"] for f in p["fisiere"]] + list(rez["libere"]):
			if not rel.startswith(("usr/", "bin/", "sbin/")):
				continue
			for b in _biblioteci_cerute(rad, rel):
				for d in DOSARE_BIBLIOTECI:
					n = al_cui.get(d + b)
					if n in instalate:
						directe.add(n)
						biblioteci.setdefault(n, set()).add(b)
						break
		for n in module:
			directe |= cerute(n)
		candidati = set()
		coada = sorted(directe - module)
		while coada:
			n = coada.pop()
			if n in candidati or n in module:
				continue
			candidati.add(n)
			coada.extend(sorted(cerute(n) - candidati - module))
		if not candidati:
			return []
		# what packages coming with the image require (all have build time: the most common one) comes with the new image too
		ore = {}
		for s in instalate.values():
			t = _camp(s, "Installed-Time")
			ore[t] = ore.get(t, 0) + 1
		ora = max(sorted(ore), key=lambda t: ore[t]) if ore else ""
		imagine = set(n for n, s in instalate.items() if not ora or _camp(s, "Installed-Time") == ora)
		necesare = set()
		coada = sorted(imagine - module - candidati)
		while coada:
			for d in cerute(coada.pop()):
				if d not in necesare:
					necesare.add(d)
					coada.append(d)
		intrari = []
		for n in sorted(candidati - necesare)[:MAX_DEPENDINTE]:
			s = instalate[n]
			p = {"nume": n, "versiune": _camp(s, "Version"), "arhitectura": _camp(s, "Architecture"), "fisiere": [],
				"info": [], "strofa": "", "ipk": None, "dependinta": True, "biblioteci": sorted(biblioteci.get(n, ()))}
			p["ipk"] = _gaseste_ipk(rad, p)
			intrari.append(p)
		if intrari:
			_jurnal("dependintele modulelor de acces care nu vin cu imaginea: %s" % ", ".join(p["nume"] for p in intrari))
		return intrari
	except Exception as eroare:
		_jurnal("dependintele modulelor de acces: %s" % eroare.__class__.__name__)
		return []


def _ipk_dependinte(rad, module, punct):
	"""The .ipk of each module dependency (module_acces) that does not have it in opkg memory, rebuilt from installed files
	(_rebuilt_ipk) in the rebuilt package folder on the medium (fa_copia deletes it at the end); at most BUGET_IPK_DEPENDINTE for all.
	One without .ipk remains in the list: restoration then requests it from the feed. Do not discard."""
	total = 0
	for p in module.get("pachete") or []:
		if not p.get("dependinta"):
			continue
		try:
			if not p.get("ipk"):
				p["ipk"] = _ipk_refacut(rad, p["nume"], dosar_ipk_refacute(punct))
			if p["ipk"]:
				marime = os.path.getsize(p["ipk"])
				if total + marime > BUGET_IPK_DEPENDINTE:
					_jurnal("dependinta %s fara .ipk in copie (peste %d KiB); se pune din feed" % (p["nume"],
						BUGET_IPK_DEPENDINTE // 1024))
					p["ipk"] = None
				else:
					total += marime
		except Exception as eroare:
			_jurnal("dependinta %s: %s" % (p["nume"], eroare.__class__.__name__))
			p["ipk"] = None


# ---------------------------------------------------------------- module started by another program (HOT0212A, no
# 196 b) A panel can add a module without opkg and without manifest: program in /usr/bin, script from /etc/init.d with
# any name, configuration in a folder given with "-c". While the module runs, the image recognizes it by process (same
# sign as Access Modules screen: HdsModuleAcces.pornite_de_alt_program) and writes a panel manifest for it ONLY in the
# copy archive (id "image-<program>"), not on the receiver. Restore treats it like any panel (engine TDR6):
# program, script, configuration and manifest together, on the same base; startup with existing choice. Nothing is
# started, stopped or sent to the process; only /proc/<pid>/exe and /proc/<pid>/cmdline are read.

def _hm():
	try:
		from Components import HdsModuleAcces as M
	except ImportError:  # probes on PC: module loaded alone, from the Components folder
		import HdsModuleAcces as M
	return M


def _dosar_din_argumente(argumente):
	"""Configuration folder from the command line (-c FOLDER, -cDOSAR, --config-dir FOLDER, --config-dir=FOLDER), relative
	to root, or ""."""
	dosar = ""
	for i, a in enumerate(argumente):
		if a in ("-c", "--config-dir") and i + 1 < len(argumente):
			dosar = argumente[i + 1]
		elif a.startswith("--config-dir="):
			dosar = a.split("=", 1)[1]
		elif a.startswith("-c") and not a.startswith("--") and len(a) > 2:
			dosar = a[2:]
	if not dosar.startswith("/"):
		return ""
	return _normalizat(dosar.strip().strip("/")) or ""


def _script_care_porneste(rad, exe, ocupate):
	"""Script in etc/init.d that starts program `exe`: first one that writes the full path, then one that writes the
	program name as a word. Links, scripts already in the backup and system ones are not included. "" if none."""
	initd = _c(rad, "etc/init.d")
	try:
		nume = sorted(os.listdir(initd))
	except OSError:
		return ""
	cuvant = re.compile(r"(?<![\w.-])%s(?![\w.-])" % re.escape(exe.rsplit("/", 1)[-1]))
	dupa_nume = ""
	for n in nume:
		rel = "etc/init.d/" + n
		cale = _c(rad, rel)
		if rel in ocupate or n in SCRIPTURI_SISTEM_PANOU or os.path.islink(cale) or not os.path.isfile(cale):
			continue
		if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}", n):
			continue
		text = (_citeste_mic(cale, MAX_SCRIPT_PROCES) or b"").decode("utf-8", "replace")
		if exe in text:
			return rel
		if not dupa_nume and cuvant.search(text):
			dupa_nume = rel
	return dupa_nume


def _fisiere_config_proces(rad, dosar):
	"""Regular files in the config folder (no symlinks), at most MAX_CONFIG_PANOU, only in locations
	accepted by the manifest (etc/tuxbox/config, usr/keys, var/keys)."""
	rez = []
	if not dosar or not (dosar + "/").startswith((DOSAR_CONFIG_ACCES, "usr/keys/", "var/keys/")):
		if dosar:
			_jurnal("module started by another program: configuration directory /%s is not backed up with it" % dosar)
		return rez
	baza = _c(rad, dosar)
	if not os.path.isdir(baza) or os.path.islink(baza):
		return rez
	for d, dosare, fisiere in os.walk(baza):
		dosare[:] = sorted(x for x in dosare if not os.path.islink(os.path.join(d, x)))
		for n in sorted(fisiere):
			cale = os.path.join(d, n)
			rel = _normalizat(os.path.relpath(cale, _c(rad, "")).replace("\\", "/"))
			if rel and os.path.isfile(cale) and not os.path.islink(cale):
				rez.append(rel)
				if len(rez) >= MAX_CONFIG_PANOU:
					return sorted(rez)
	return sorted(rez)


def _module_din_procese(rad, rez, toate_pachetele, sistem=None):
	"""Add to `rez` (result of module_acces) modules started by another program, with the program on the receiver and not installed
	by opkg: files in res["free"], manifest created by the image in res["manifests"]. Do not discard."""
	try:
		M = _hm()
		sistem = sistem or M.SistemAcces(radacina=rad)
		alte = M.pornite_de_alt_program(sistem, M.feluri_de_aratat(sistem, pregateste=False), descriptori=False)
	except Exception as eroare:
		_jurnal("modules started by another program: %s" % textEroare(eroare))
		return
	iduri = set(n.rsplit("/", 1)[-1][:-5] for n in rez["manifeste"])
	d = _c(rad, DOSAR_PANOURI.rstrip("/"))
	try:
		iduri.update(n[:-5] for n in os.listdir(d) if n.endswith(".json"))
	except OSError:
		pass
	for a in alte:
		try:
			exe = sistem.legatura("/proc/%d/exe" % a["pids"][0])
			text = sistem.citeste("/proc/%d/cmdline" % a["pids"][0], 8192)
		except (OSError, IOError, ValueError, IndexError):
			continue
		program = _normalizat(exe.lstrip("/")) or ""
		if exe.endswith(" (deleted)") or not program:
			continue
		if program in toate_pachetele or program in rez["libere"]:
			continue
		if not TIPAR_PROGRAM_PANOU.fullmatch(program) or program.rsplit("/", 1)[-1] in PROGRAME_SISTEM_PANOU \
				or not _fisier_panou_bun(rad, program):
			_jurnal("module started by another program: %s is not backed up (not a program file in /usr/bin, /usr/sbin, "
				"/usr/softcams or /usr/cams of the receiver)" % exe)
			continue
		script = _script_care_porneste(rad, exe, set(rez["libere"]))
		if not script:
			_jurnal("module started by another program: no script in /etc/init.d starts %s" % exe)
			continue
		baza = re.sub(r"[^a-z0-9_-]+", "-", program.rsplit("/", 1)[-1].lower()).strip("-_") or "modul"
		ident = (PREFIX_PANOU_IMAGINE + baza)[:44]
		nr = 1
		while ident in iduri:
			nr += 1
			ident = "%s-%d" % ((PREFIX_PANOU_IMAGINE + baza)[:40], nr)
		p = {"id": ident, "program": program, "script": script, "porneste": True,
			"config": _fisiere_config_proces(rad, _dosar_din_argumente([x for x in text.split("\x00") if x]))}
		date = _text_manifest(p)
		try:
			_manifest_panou(date)
		except (ValueError, TypeError) as eroare:
			_jurnal("module started by another program: %s not backed up: %s" % (exe, eroare))
			continue
		iduri.add(ident)
		rel = DOSAR_PANOURI + ident + ".json"
		rez["manifeste"][rel] = date
		rez["libere"].extend(n for n in _fisiere_panou(p) if n != rel and n not in rez["libere"] and n not in rez["config"])
		_jurnal("module started by another program backed up as panel %s: %s, %s, %d configuration files"
			% (ident, program, script, len(p["config"])))


def _citeste_legatura(cale):
	try:
		tinta = os.readlink(cale) if os.path.islink(cale) else None
	except OSError:
		return None
	# RSC2012A (Viper .129, 19.12): a chosen link written with an absolute target (/etc/init.d/softcam.oscam, as other
	# module managers and manual setups write it; HdsModuleAcces already reads it with removeprefix) was refused by
	# _legatura_buna and silently left out of the copy, so the restore kept softcam.None. A link directly in an
	# etc/init.d folder that points to a script in /etc/init.d is read in the relative form the copy stores.
	if tinta and tinta.startswith(INIT_D_ABSOLUT) and "/" not in tinta[len(INIT_D_ABSOLUT):] \
			and os.path.basename(os.path.dirname(os.path.normpath(cale))) == "init.d" \
			and os.path.basename(os.path.dirname(os.path.dirname(os.path.normpath(cale)))) == "etc":
		return tinta[len(INIT_D_ABSOLUT):]
	return tinta


def _legatura_buna(rel, tinta, feluri):
	"""Module startup links, only for given types: etc/init.d/<type> to a script <type>.<x> in the
	same folder, rc links of the type to ../init.d/<type>."""
	if not tinta:
		return False
	m = TIPAR_LEGATURA_ALEASA.match(rel)
	if m:
		return m.group(1) in feluri and bool(re.match(r"^%s\.[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$" % re.escape(m.group(1)),
			tinta))
	m = TIPAR_LEGATURA_RC.match(rel)
	if m:
		return m.group(1) in feluri and tinta in ("../init.d/%s" % m.group(1), "/etc/init.d/%s" % m.group(1))
	return False


def _gaseste_ipk(rad, p):
	"""The .ipk package of the installed version, if it remained on the receiver (opkg memory, /home/root, /tmp)."""
	if not p["versiune"]:
		return None
	versiune = p["versiune"].split(":", 1)[-1]
	nume = "%s_%s_%s.ipk" % (p["nume"], versiune, p["arhitectura"]) if p["arhitectura"] else None
	for d in DOSARE_IPK:
		dosar = _c(rad, d)
		try:
			fisiere = os.listdir(dosar)
		except OSError:
			continue
		for n in fisiere:
			if (n == nume or (n.startswith("%s_%s_" % (p["nume"], versiune)) and n.endswith(".ipk"))):
				cale = os.path.join(dosar, n)
				if os.path.isfile(cale) and not os.path.islink(cale) and os.path.getsize(cale) <= MAX_ARHIVA:
					return cale
	return None


def _scrie_acces(rad, cale, module):
	"""access-conditionat.tar.gz: (number of files, number of packages) or (0, 0) if there is nothing to back up."""
	if not (module["pachete"] or module["libere"] or module["config"] or module.get("manifeste")):
		return 0, 0
	feluri = module["feluri"] if "feluri" in module else feluri_acces(rad)
	f, tf = _deschide_tar_scriere(cale)
	n = 0
	vazute = set()
	try:
		meta = []
		for p in module["pachete"]:
			intrare = {"nume": p["nume"], "versiune": p["versiune"], "arhitectura": p["arhitectura"],
				"strofa": p["strofa"], "ipk": None}
			if p["ipk"]:
				intrare["ipk"] = META_ACCES + "ipk/" + os.path.basename(p["ipk"])
				_adauga_fisier(tf, p["ipk"], intrare["ipk"])
				n += 1
			if p.get("dependinta"):
				# CPS0612A: an older image does not know the fields; empty stanza = no opkg state written without installed .ipk
				intrare["dependinta"] = True
				intrare["biblioteci"] = list(p.get("biblioteci") or [])
			meta.append(intrare)
		_adauga_date(tf, PACHETE_ACCES, json.dumps(meta, ensure_ascii=True, indent=1).encode("ascii"))
		# HOT0212A: panel manifests written by the image (module_acces) enter from memory, instead of those on disk
		for rel in sorted(module.get("manifeste") or {}):
			_adauga_date(tf, rel, module["manifeste"][rel])
			vazute.add(rel)
			n += 1
		toate = []
		for p in module["pachete"]:
			toate.extend(p["fisiere"])
			toate.extend(p["info"])
		toate.extend(module["libere"])
		toate.extend(module["config"])
		toate.extend(module["legaturi"])
		# RSC2012A: the choice taken from the running module (_alese_din_procese) goes before the link on disk (absent
		# or the empty script), as a link member the restore of any image already knows
		for rel, tinta in sorted((module.get("legaturi_proces") or {}).items()):
			if rel in vazute or not _legatura_buna(rel, tinta, feluri):
				continue
			vazute.add(rel)
			ti = _info_tar(rel, None, tarfile.SYMTYPE)
			ti.mode = 0o777
			ti.linkname = tinta
			tf.addfile(ti)
			n += 1
		for rel in toate:
			if rel in vazute:
				continue
			vazute.add(rel)
			c = _c(rad, rel)
			try:
				st = os.lstat(c)
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				_adauga_fisier(tf, c, rel, st)
				n += 1
			elif stat.S_ISLNK(st.st_mode) and _legatura_buna(rel, _citeste_legatura(c), feluri):
				ti = _info_tar(rel, st, tarfile.SYMTYPE)
				ti.linkname = _citeste_legatura(c)
				tf.addfile(ti)
				n += 1
	finally:
		_inchide_tar_scriere(f, tf)
	return n, len([p for p in module["pachete"] if not p.get("dependinta")])


def _spatiu_liber(dosar):
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (AttributeError, OSError):
		return None


def _nume_copie(dosar_copii, acum, model):
	baza = time.strftime("%Y%m%d-%H%M%S", time.localtime(acum)) + "-" + (model or "receptor")
	nume = baza
	nr = 1
	while os.path.exists(os.path.join(dosar_copii, nume)) or os.path.exists(os.path.join(dosar_copii, "." + nume + ".part")):
		nr += 1
		nume = "%s-%d" % (baza, nr)
	return nume


# CCS2312A: the folders being written now by this process
_IN_LUCRU = set()
TAIATA_DUPA_S = 6 * 3600      # no copy takes that long


def _scoate_taiate(dosar_copii):
	"""The folders of copies cut by a power cut or by the stick pulled out: nothing lists them, and they only filled the stick. Only the old
	ones: on a network disk another receiver may be writing its copy right now."""
	try:
		nume = os.listdir(dosar_copii)
	except OSError:
		return
	for n in nume:
		cale = os.path.join(dosar_copii, n)
		if n[:1] == "." and n.endswith(".part") and TIPAR_NUME.match(n[1:-5]) and cale not in _IN_LUCRU:
			try:
				varsta = time.time() - max(os.lstat(x).st_mtime for x in [cale] + [os.path.join(cale, f) for f in os.listdir(cale)])
			except OSError:
				continue
			if varsta < TAIATA_DUPA_S:
				continue
			shutil.rmtree(cale, ignore_errors=True)
			_jurnal("copie neterminata scoasa: %s" % n)


def _reinstalare():
	try:
		from Components import HdsReinstalare as R
	except ImportError:  # probes on PC: module loaded alone, from the Components folder
		import HdsReinstalare as R
	return R


def text_ultima_punere(rad=None):
	"""Last restoration: what was restored from backup and, after it, what the plugin reinstallation did (or that it is
	still working), as text; "" if no restoration. Same text on TV (line in Screens/HdsCopieSetari.py) and on the web page
	(copie_setari_web.py): after a new image the user sees what returned even after the 20s windows closed."""
	try:
		rez = citeste_rezultat(rad)
	except Exception:
		rez = None
	return "\n".join(t for t in (mesaj_rezultat(rez) if rez else "", mesaj_reinstalare(rad)) if t)


def mesaj_reinstalare(rad=None):
	"""Message of the last package reinstallation from backup (Components/HdsReinstalare.py), for the web page; "" if none."""
	try:
		R = _reinstalare()
		rez = R._citeste_json(os.path.join(R.dosar(radacina(rad)), R.REZULTAT))
		return R.mesaj(rez) if rez else ""
	except Exception:
		return ""


def _pluginuri_de_pus(rad, module):
	"""Names of plugins installed by the user (excluding access module packages, which have their own archive); [] on error."""
	try:
		R = _reinstalare()
		exclus = set(p["nume"] for p in module["pachete"])
		puse = R.pluginuri_puse_de_om(rad, exclus=exclus)
		# RSC2012A: plugins of the restored copy that are not reinstalled yet stay in the list (pluginuri_neterminate)
		try:
			neterminate = [n for n in getattr(R, "pluginuri_neterminate", lambda _r: [])(rad) if n not in exclus]
		except Exception as eroare:
			_jurnal("plugins not reinstalled yet: %s" % eroare.__class__.__name__)
			neterminate = []
		if neterminate:
			_jurnal("plugins of the restored copy not reinstalled yet, kept in the list: %s" % ", ".join(neterminate))
		return sorted(set(n for n in puse + neterminate if not _nume_de_modul(n)))
	except Exception as eroare:
		_jurnal("lista pluginurilor: %s" % eroare.__class__.__name__)
		return []


def _lista_pachete(rad, pluginuri, module, acum=None):
	"""Content of PACHETE_COPIE (HdsReinstalare.lista_pachete_copie), excluding copy plugins and access module
	packages (they have their own queue), with copy time; None if no packages or on error (copy continues without the
	list)."""
	try:
		exclus = set(pluginuri) | set(p["nume"] for p in module["pachete"])
		return _reinstalare().lista_pachete_copie(rad, model_aici(rad), amprenta_aici(rad), exclus, acum)
	except Exception as eroare:
		_jurnal("lista pachetelor: %s" % textEroare(eroare))
		return None


# ---------------------------------------------------------------- plugin data

def _cale_plugin(rel):
	"""Only extension data locations, without system identity and startup."""
	if _normalizat(rel) != rel or ":" in rel:
		return False
	parti = rel.split("/")
	if any(p == "__pycache__" or p.endswith(".pyc") or _nume_de_modul(p) for p in parti):
		return False
	if rel.startswith("usr/lib/enigma2/python/Plugins/"):
		return len(parti) >= 8 and all(re.match(r"^[A-Za-z0-9_.+-]+$", p) for p in parti[5:7])
	if rel.startswith("etc/") and len(parti) >= 2:
		oprite = ("enigma2", "tuxbox", "opkg", "ssh", "ssl", "pki", "dropbear", "security", "pam.d", "init.d",
			"network", "default", "systemd", "udev", "cron.d", "cron.daily", "cron.hourly", "cron.weekly", "cron.monthly",
			"crontabs", "modules-load.d", "modprobe.d", "rcS.d", "passwd", "shadow", "group", "gshadow", "sudoers",
			"sudoers.d", "machine-id", "fstab", "mtab", "hostname", "hosts", "resolv.conf", "wpa_supplicant.conf",
			"profile", "profile.d", "environment", "inittab", "ld.so.conf", "ld.so.conf.d", "ld.so.preload",
			"image-version", "os-release", "hdsatelit-model", "default_gw", "hdsatelit-ssh")
		return parti[1] not in oprite and not re.match(r"^rc[0-6S]\.d$", parti[1]) and (
			len(parti) > 2 or parti[1].endswith((".conf", ".json", ".xml", ".ini", ".cfg")))
	if rel.startswith("home/root/") and len(parti) >= 3:
		return parti[2] not in (".ssh", ".gnupg", "hds-restaurare", "logs", ".profile", ".bashrc", ".bash_profile",
			".bash_history", ".ash_history", ".netrc")
	return False


def _radacina_plugin(rel):
	parti = rel.split("/")
	if rel.startswith("usr/lib/enigma2/python/Plugins/") and len(parti) >= 7:
		return "/".join(parti[:7])
	if rel.startswith("etc/") and len(parti) >= 2 and _cale_plugin(rel if len(parti) > 2 else rel + "/.date"):
		return "/".join(parti[:2])
	if rel.startswith("home/root/") and _cale_plugin(rel):
		n = 4 if parti[2] in (".config", ".cache") else 5 if parti[2:4] == [".local", "share"] else 3
		return "/".join(parti[:n]) if len(parti) >= n else None
	return None


def _fara_legaturi(rad, rel):
	cale = rad
	for p in rel.split("/"):
		cale = os.path.join(cale, p)
		if os.path.islink(cale):
			return False
	return True


def _configurari_plugin(rad, nume):
	"""Declared configuration paths and original md5, when opkg kept it."""
	date = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.conffiles" % nume), 1024 * 1024) or b""
	strofa = _strofe_status(rad).get(nume, "")
	m = re.search(r"^Conffiles:\s*\n((?:[ \t].*\n?)*)", strofa, re.M)
	text = date.decode("utf-8", "replace") + "\n" + (m.group(1) if m else "")
	rez = {}
	for linie in text.splitlines()[:MAX_MEMBRI]:
		p = linie.split()
		if p and p[0].startswith("/"):
			rel = _normalizat(p[0][1:])
			if rel and _cale_plugin(rel):
				rez[rel] = p[1].lower() if len(p) > 1 and re.match(r"^[a-fA-F0-9]{32}$", p[1]) else None
	# Some versions keep the sum only in md5sums.
	date = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.md5sums" % nume), 1024 * 1024) or b""
	for linie in date.decode("utf-8", "replace").splitlines()[:MAX_MEMBRI]:
		p = linie.split()
		if len(p) == 2 and re.match(r"^[a-fA-F0-9]{32}$", p[0]):
			rel = p[1].lstrip("/*")
			if rel in rez and rez[rel] is None:
				rez[rel] = p[0].lower()
	return rez


def _index_ipk(rad, punct):
	"""{nume.ipk: path} from locations where plugin packages are searched (DOSARE_IPK, copy environment, then
	mounted media), each location traversed ONLY ONCE per copy, with previous search rules: up to depth 5, no
	copy-settings, dot folders, or symlinks, at most 10000 entries per location; for the same name, the first found wins
	(previous location, then traversal order), only regular files of at most MAX_ARHIVA. ASI7 (22.11.2026, support
	190608, stick with 25 mounted slots): until now each plugin traversed all locations again, and the copy at the
	team entry took minutes (on PC, 30 plugins and 25 small media: 83 s, 99% here)."""
	index = {}
	dosare = [_c(rad, d) for d in DOSARE_IPK] + [punct]
	dosare += [m["punct"] for m in medii(rad)]
	for baza in dict.fromkeys(dosare):
		if not os.path.isdir(baza) or os.path.islink(baza):
			continue
		vazute = 0
		for d, sub, fisiere in os.walk(baza, followlinks=False):
			adancime = os.path.relpath(d, baza).replace("\\", "/").count("/")
			sub[:] = sorted(n for n in sub if n != "copii-setari" and not n.startswith(".")
				and not os.path.islink(os.path.join(d, n))) if adancime < 5 else []
			vazute += len(fisiere) + len(sub)
			if vazute > 10000:
				break
			for f in fisiere:
				if not f.endswith(".ipk") or f in index:
					continue
				cale = os.path.join(d, f)
				if not os.path.islink(cale) and os.path.isfile(cale) and os.path.getsize(cale) <= MAX_ARHIVA:
					index[f] = cale
	return index


def _ipk_plugin(rad, nume, punct, index=None, strofe=None):
	"""The .ipk package of the plugin (name, version and architecture from status), or None. index (_index_ipk) and stanzas
	(_strofe_status) are provided by _date_pluginuri, made once per backup; without them they are made here, for a single plugin."""
	strofa = (strofe if strofe is not None else _strofe_status(rad)).get(nume, "")
	versiune = _camp(strofa, "Version").split(":", 1)[-1]
	arh = _camp(strofa, "Architecture")
	if not versiune or not arh or not re.match(r"^[A-Za-z0-9.+_~-]+$", versiune + arh):
		return None
	cautat = "%s_%s_%s.ipk" % (nume, versiune, arh)
	if index is None:
		index = _index_ipk(rad, punct)
	return index.get(cautat)


def dosar_ipk_refacute(punct):
	"""Where rebuilt packages are made, on the backup medium, in the backups folder (name with dot does not appear in the backups list);
	fa_copia deletes it at the end."""
	return os.path.join(punct, *(DOSAR_PE_MEDIU.split("/") + [DOSAR_IPK_REFACUTE]))


def _campuri_strofa(text):
	"""[[field, value]] from an opkg stanza, with continuation lines (those starting with space) attached to the field."""
	rez = []
	for rand in text.splitlines():
		if rand[:1] in (" ", "\t"):
			if rez:
				rez[-1][1] += "\n" + rand
			continue
		k, doua, v = rand.partition(":")
		if doua and k.strip():
			rez.append([k.strip(), v.strip()])
	return rez


def _control_refacut(rad, nume, strofa):
	"""Text of the control file of the rebuilt package: info/<name>.control when it is its own, otherwise package fields from the
	status stanza (excluding Status, Installed-Time, Auto-Installed, Conffiles). None without good Package, Version
	and Architecture."""
	campuri = None
	date = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.control" % nume), MAX_DESCRIERE + 1)
	if date and len(date) <= MAX_DESCRIERE:
		c = _campuri_strofa(date.decode("utf-8", "replace"))
		if dict((k, v) for k, v in c).get("Package") == nume:
			campuri = c
	if campuri is None:
		campuri = [x for x in _campuri_strofa(strofa) if x[0] in CAMPURI_CONTROL]
	d = dict((k, v) for k, v in campuri)
	if d.get("Package") != nume or not re.match(r"^[A-Za-z0-9.+_~:-]+$", d.get("Version", "")) or \
			not re.match(r"^[A-Za-z0-9_-]+$", d.get("Architecture", "")):
		return None
	if "Description" not in d:
		campuri.append(["Description", nume])
	return "".join("%s: %s\n" % (k, v) for k, v in campuri)


def _membru_ar(nume, marime):
	"""Header of an ar archive member (as in OE .ipks: name/, date 0, root, 644)."""
	return ("%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (nume + "/", 0, 0, 0, "644", marime)).encode("ascii")


def _ipk_refacut(rad, nume, dosar_tmp):
	""".ipk package of an installed plugin, made from what opkg put on the receiver (see FA_COPIA_REFACE_PACHETE), in
	dosar_tmp; its path or None (opkg info missing, files pass MAX_IPK_REFACUT, one cannot be read). Do not discard: a
	package that does not exit does not stop the copy."""
	cale_ipk = None
	try:
		control = _control_refacut(rad, nume, _strofe_status(rad).get(nume, ""))
		if control is None:
			return None
		d = dict((k, v) for k, v in _campuri_strofa(control))
		versiune = d["Version"].split(":", 1)[-1]
		if not re.match(r"^[A-Za-z0-9.+_~-]+$", versiune + d["Architecture"]):
			return None
		membri, total = [], 0
		for rel in _lista_opkg(_c(rad, "var/lib/opkg/info/%s.list" % nume)):
			cale = _c(rad, rel)
			parinte = os.path.dirname(rel)
			if parinte and not _fara_legaturi(rad, parinte):
				continue
			try:
				st = os.lstat(cale)
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				total += st.st_size
			elif not (stat.S_ISLNK(st.st_mode) or stat.S_ISDIR(st.st_mode)):
				continue
			membri.append((rel, cale, st))
		if not any(stat.S_ISREG(st.st_mode) for _r, _c2, st in membri) or total > MAX_IPK_REFACUT:
			return None
		cale_ipk = os.path.join(dosar_tmp, "%s_%s_%s.ipk" % (nume, versiune, d["Architecture"]))
		return _scrie_ipk(rad, nume, cale_ipk, membri, control)
	except Exception as eroare:
		return _fara_ipk(nume, cale_ipk, eroare)


def _fara_ipk(nume, cale_ipk, eroare):
	_jurnal("pachetul extensiei %s nu s-a putut reface: %s" % (nume, eroare.__class__.__name__))
	for cale in (cale_ipk, (cale_ipk or "") + ".date"):
		if cale:
			try:
				os.remove(cale)
			except OSError:
				pass
	return None


def _scrie_ipk(rad, nume, cale_ipk, membri, control):
	"""The .ipk itself: membri = [(path in the package, path on disk, lstat)]; the scripts and conffiles are those opkg keeps for `nume`."""
	try:
		os.makedirs(os.path.dirname(cale_ipk), exist_ok=True)
		cale_date = cale_ipk + ".date"
		with open(cale_date, "wb") as f:
			with tarfile.open(fileobj=f, mode="w:gz", format=tarfile.GNU_FORMAT, compresslevel=6) as tf:
				for rel, cale, st in membri:
					if stat.S_ISREG(st.st_mode):
						ti = _info_tar("./" + rel, st)
						ti.size = st.st_size
						with open(cale, "rb") as sursa:
							tf.addfile(ti, sursa)
					elif stat.S_ISLNK(st.st_mode):
						ti = _info_tar("./" + rel, st, tarfile.SYMTYPE)
						ti.linkname = os.readlink(cale)
						tf.addfile(ti)
					else:
						tf.addfile(_info_tar("./" + rel, st, tarfile.DIRTYPE))
		ctl = io.BytesIO()
		with tarfile.open(fileobj=ctl, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
			_adauga_date(tf, "./control", control.encode("utf-8"), 0o644)
			conffiles = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.conffiles" % nume), 1024 * 1024)
			if conffiles:
				_adauga_date(tf, "./conffiles", conffiles, 0o644)
			for s in SCRIPTURI_OPKG:
				script = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.%s" % (nume, s)), 1024 * 1024)
				if script:
					_adauga_date(tf, "./" + s, script, 0o755)
		ctl = ctl.getvalue()
		marime_date = os.path.getsize(cale_date)
		with open(cale_ipk, "wb") as f:
			f.write(b"!<arch>\n" + _membru_ar("debian-binary", 4) + b"2.0\n")
			f.write(_membru_ar("control.tar.gz", len(ctl)) + ctl + (b"\n" if len(ctl) % 2 else b""))
			f.write(_membru_ar("data.tar.gz", marime_date))
			with open(cale_date, "rb") as sursa:
				shutil.copyfileobj(sursa, f, 1024 * 1024)
			if marime_date % 2:
				f.write(b"\n")
			f.flush()
			os.fsync(f.fileno())
		os.remove(cale_date)
		if os.path.getsize(cale_ipk) > MAX_ARHIVA:
			raise IOError("pachet prea mare")
		_jurnal("pachetul extensiei %s refacut din fisierele instalate (%d fisiere, %d KiB)" % (nume, len(membri),
			os.path.getsize(cale_ipk) // 1024))
		return cale_ipk
	except Exception as eroare:
		return _fara_ipk(nume, cale_ipk, eroare)


DOSARE_EXTENSII = ("Extensions", "SystemPlugins")


def dosare_fara_pachet(rad=None):
	"""REP2612P (AS1892): {package name: folder} of the extensions put on the receiver without opkg (an archive of the author, an install script, FTP).
	They were in no list, so a new image lost them without a word: 15 folders at once. Not those of the image, not a link (an extension moved to a
	card), not an access module. The name is the one a package of that extension usually has, so that a later one from a feed goes over it."""
	rad = rad or "/"
	baza = "usr/lib/enigma2/python/Plugins"
	gasite = {}
	for fel in DOSARE_EXTENSII:
		try:
			nume = sorted(os.listdir(_c(rad, "%s/%s" % (baza, fel))))
		except OSError:
			continue
		for n in nume:
			cale = _c(rad, "%s/%s/%s" % (baza, fel, n))
			if not re.match(r"^[A-Za-z0-9_.+-]+$", n) or os.path.islink(cale) or _nume_de_modul(n) or \
					not any(os.path.isfile(os.path.join(cale, "plugin" + e)) for e in (".py", ".pyc", ".so")):
				continue
			gasite["%s/%s" % (fel, n)] = None
	if not gasite:
		return {}
	info = _c(rad, "var/lib/opkg/info")
	inceput = "/%s/" % baza
	pachete = set()
	for f in os.listdir(info):
		if not f.endswith(".list"):
			continue
		pachete.add(f[:-5])
		try:
			with open(os.path.join(info, f), encoding="utf-8", errors="replace") as lista:
				text = lista.read()
		except OSError:
			continue
		if inceput in text:
			for rand in text.splitlines():
				if rand.startswith(inceput):
					gasite.pop("/".join(rand.split("\t", 1)[0][len(inceput):].split("/", 2)[:2]), None)
	try:
		from Components.HdsPluginuriImagine import pluginImagine
	except ImportError:
		from HdsPluginuriImagine import pluginImagine
	rez = {}
	for cheie in sorted(gasite):
		if pluginImagine("/%s/%s" % (baza, cheie), "" if rad == "/" else rad):
			continue
		fel, n = cheie.split("/")
		pachet = "enigma2-plugin-%s-%s" % (fel.lower(), re.sub(r"[^a-z0-9+.-]+", "-", n.lower()).strip("-."))
		if TIPAR_PACHET.fullmatch(pachet) and pachet not in pachete and pachet not in rez and not _nume_de_modul(pachet):
			rez[pachet] = "%s/%s" % (baza, cheie)
	return rez


def _ipk_din_dosar(rad, nume, dosar, dosar_tmp):
	"""A package made from the folder of an extension that has none; version 0, so that any package of a feed is newer. None when it cannot be made."""
	cale_ipk = os.path.join(dosar_tmp, "%s_0_all.ipk" % nume)
	try:
		membri, total = [(dosar, _c(rad, dosar), os.lstat(_c(rad, dosar)))], 0
		for d, sub, fisiere in os.walk(_c(rad, dosar), followlinks=False):
			sub[:] = sorted(s for s in sub if s != "__pycache__")
			for f in sub + sorted(fisiere):
				cale = os.path.join(d, f)
				st = os.lstat(cale)
				if not (stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or stat.S_ISDIR(st.st_mode)):
					continue
				total += st.st_size if stat.S_ISREG(st.st_mode) else 0
				if total > MAX_IPK_REFACUT or len(membri) > MAX_MEMBRI:
					_jurnal("extensia fara pachet %s e prea mare pentru copie" % dosar)
					return None
				membri.append((dosar + "/" + os.path.relpath(cale, _c(rad, dosar)).replace(os.sep, "/"), cale, st))
	except OSError as eroare:
		return _fara_ipk(nume, cale_ipk, eroare)
	return _scrie_ipk(rad, nume, cale_ipk, membri, "Package: %s\nVersion: 0\nArchitecture: all\nMaintainer: HD Satelit\nSection: extra\nPriority: optional\n"
		"Description: %s, copied from the receiver by the settings copy\n" % (nume, dosar.rsplit("/", 1)[1]))


def _scoate_refacute(meta, surse, punct):
	"""Remove rebuilt packages from the plugin inventory (those in dosar_ipk_refacute); moves them to "skipped". Returns
	how many it removed."""
	dosar = os.path.normcase(os.path.abspath(dosar_ipk_refacute(punct)))
	scoase = 0
	for rel, sursa in list(surse.items()):
		if rel.startswith("hds-ipk/") and isinstance(sursa, str) and \
				os.path.normcase(os.path.dirname(os.path.abspath(sursa))) == dosar:
			del surse[rel]
			scoase += 1
			for p in meta:
				if p.get("ipk") == rel:
					p["ipk"] = None
					p["sarite"] = p.get("sarite", 0) + 1
	return scoase


def _date_pluginuri(rad, nume_pluginuri, punct, reface_pachete=False, dosare=None):
	"""Inventory without content: opkg list, settings, subsequently created files, remaining ipk. With reface_pachete
	(copy before a new image), a plugin without a found .ipk that is not in the feed lists receives the rebuilt package
	(_ipk_rebuilt). All .ipks together remain under BUGET_IPK; those over are marked as "skipped". dosare = dosare_fara_pachet(): in the copy as a
	package made from their folder."""
	meta, surse = [], {}
	total = 0
	total_ipk = 0
	in_feeduri = set()
	# a single read of status and a single traversal of .ipk locations per backup (ASI7, _index_ipk)
	strofe = _strofe_status(rad) if nume_pluginuri else {}
	index_ipk = None
	if reface_pachete and nume_pluginuri:
		try:
			in_feeduri = set(_reinstalare()._in_liste(rad))
		except Exception as eroare:
			_jurnal("listele feedurilor: %s" % eroare.__class__.__name__)
	for nume in nume_pluginuri:
		# 0.7.7 (support 321045, TODO 15.11 17:52): an error at a single extension (a file deleted just then, a broken opkg
		# list, an unreadable .ipk) no longer stops the whole backup ("plugin inventory: OSError" and the team entry backup
		# was missing): the extension remains in the inventory without files (it is reinstalled from feed), what it had gathered
		# is removed, and the log tells the whole error, with the file
		inainte = (total, total_ipk, set(surse))
		try:
			lista = _c(rad, "var/lib/opkg/info/%s.list" % nume)
			livrate = set(_lista_opkg(lista))
			config = _configurari_plugin(rad, nume)
			candidati = set(config)
			radacini = set(filter(None, (_radacina_plugin(p) for p in livrate)))
			for rel in sorted(radacini):
				cale = _c(rad, rel)
				if not _fara_legaturi(rad, rel) or not os.path.isdir(cale):
					continue
				for d, sub, fisiere in os.walk(cale, followlinks=False):
					sub[:] = sorted(n for n in sub if n != "__pycache__" and not _nume_de_modul(n)
						and not os.path.islink(os.path.join(d, n)))
					for f in sorted(fisiere):
						r = os.path.relpath(os.path.join(d, f), rad).replace("\\", "/")
						if r not in livrate and _cale_plugin(r):
							candidati.add(r)
					if len(candidati) > MAX_MEMBRI:
						break
				if len(candidati) > MAX_MEMBRI:
					break
			intrare = {"nume": nume, "fisiere": [], "ipk": None, "fara_lista": not bool(livrate), "sarite": 0}
			if len(candidati) > MAX_MEMBRI:
				# 14.11.2026 (support 423813, IPTVPlayer): an extension that wrote thousands of files itself no longer stops the whole
				# backup; its files are skipped ("skipped files" message), and the extension remains in the list to be reinstalled
				_jurnal("extensia %s: peste %d fisiere scrise dupa instalare; copia le sare" % (nume, MAX_MEMBRI))
				intrare["sarite"] = len(candidati)
				candidati = set()
			for rel in sorted(candidati):
				cale = _c(rad, rel)
				if not _fara_legaturi(rad, rel):
					continue
				try:
					st = os.lstat(cale)
				except OSError:
					continue
				if not stat.S_ISREG(st.st_mode):
					continue
				if st.st_size > MAX_FISIER_PLUGIN or total + st.st_size > MAX_DECOMPRIMAT - MAX_DESCRIERE \
						or len(surse) >= MAX_MEMBRI - 2:
					intrare["sarite"] += 1
					continue
				if config.get(rel) and _md5(cale) == config[rel]:
					continue
				intrare["fisiere"].append(rel)
				if rel not in surse:
					surse[rel] = cale
					total += st.st_size
			if index_ipk is None:
				index_ipk = _index_ipk(rad, punct)
			ipk = _ipk_plugin(rad, nume, punct, index_ipk, strofe)
			refacut = False
			if not ipk and reface_pachete and nume not in in_feeduri and not intrare["fara_lista"]:
				ipk = _ipk_refacut(rad, nume, dosar_ipk_refacute(punct))
				refacut = bool(ipk)
			if ipk:
				rel = "hds-ipk/" + os.path.basename(ipk)
				marime = os.path.getsize(ipk)
				# BUGET_IPK only when rebuilding packages: a manual or daily copy remains as it was.
				if total + marime <= MAX_DECOMPRIMAT - MAX_DESCRIERE and len(surse) < MAX_MEMBRI - 2 and \
						(not reface_pachete or total_ipk + marime <= BUGET_IPK):
					intrare["ipk"] = rel
					surse[rel] = ipk
					total += marime
					total_ipk += marime
				else:
					intrare["sarite"] += 1
					if refacut:
						_jurnal("pachetul refacut al extensiei %s nu mai incape in copie" % nume)
						try:
							os.remove(ipk)
						except OSError:
							pass
		except Exception as eroare:
			total, total_ipk, chei = inainte
			for rel in [r for r in surse if r not in chei]:
				del surse[rel]
			_jurnal("extensia %s: %s; copia merge fara fisierele ei" % (nume, textEroare(eroare)))
			intrare = {"nume": nume, "fisiere": [], "ipk": None, "fara_lista": False, "sarite": 0}
		meta.append(intrare)
	for nume, dosar in sorted((dosare or {}).items()):
		ipk = _ipk_din_dosar(rad, nume, dosar, dosar_ipk_refacute(punct))
		rel, marime = ("hds-ipk/" + os.path.basename(ipk), os.path.getsize(ipk)) if ipk else (None, 0)
		if ipk and (total + marime > MAX_DECOMPRIMAT - MAX_DESCRIERE or len(surse) >= MAX_MEMBRI - 2 or total_ipk + marime > BUGET_IPK):
			_jurnal("extensia fara pachet %s nu mai incape in copie" % nume)
			os.remove(ipk)
			rel = None
		if rel:
			surse[rel] = ipk
			total += marime
			total_ipk += marime
		meta.append({"nume": nume, "fisiere": [], "ipk": rel, "fara_lista": False, "sarite": 0 if rel else 1})
	return meta, surse


def textEroare(eroare):
	"""The whole error for the log: its name and text (at OSError and the file), not just "OSError" (support 321045,
	15.11.2026: the log only said the class and the file could not be found)."""
	try:
		text = str(eroare)
	except Exception:
		text = ""
	return "%s: %s" % (eroare.__class__.__name__, text) if text else eroare.__class__.__name__


class LimitaCopie(IOError):
	"""A copy limit, without errno (str = reason, for log; textMotiv gives text for human). Until 14.11.2026 there were
	simple IOErrors: the human only saw "(OSError)" (support 423813)."""


def textMotiv(eroare):
	"""Reason for a backup write error, for the human: limit text, strerror, otherwise error name."""
	motiv = str(eroare) if isinstance(eroare, LimitaCopie) else ""
	if motiv in ("inventar prea mare", "arhiva prea mare", "limitele arhivei pluginurilor"):
		return _("pluginurile au prea multe fișiere pentru copie")
	if motiv == "fisier schimbat in timpul copiei":
		return _("un fișier s-a schimbat în timpul copiei")
	if motiv == "fisier prea mare":
		return _("un fișier e prea mare pentru copie")
	return getattr(eroare, "strerror", None) or motiv or eroare.__class__.__name__


def _scrie_pluginuri(cale, meta, surse):
	if not meta:
		return
	date = json.dumps({"format": 1, "pluginuri": meta}, ensure_ascii=True).encode("ascii")
	if len(date) > MAX_DESCRIERE:
		# read limit (_permis_pluginuri, also on older images): it does not increase, files are removed (_scoate_cel_mai_mare)
		raise LimitaCopie("inventar prea mare")
	f, tf = _deschide_tar_scriere(cale)
	try:
		_adauga_date(tf, META_PLUGINURI, date, 0o600)
		for rel, sursa in sorted(surse.items()):
			limita = MAX_ARHIVA if rel.startswith("hds-ipk/") else MAX_FISIER_PLUGIN
			st = os.lstat(sursa)
			if not stat.S_ISREG(st.st_mode) or st.st_size > limita:
				raise LimitaCopie("fisier schimbat in timpul copiei")
			_adauga_fisier(tf, sursa, rel, st, limita)
	finally:
		_inchide_tar_scriere(f, tf)
	if os.path.getsize(cale) > MAX_ARHIVA:
		raise LimitaCopie("arhiva prea mare")
	if _parcurge(cale, _permis_pluginuri):
		raise LimitaCopie("limitele arhivei pluginurilor")


def _scoate_disparute(meta, surse):
	"""Files of extensions deleted since the inventory (working files) leave both the archive and its list; the reader refuses
	an archive where the two differ. Returns True when something was removed."""
	duse = [rel for rel, sursa in surse.items() if not os.path.lexists(sursa)]
	for rel in duse:
		del surse[rel]
		_jurnal("%s a disparut in timpul copiei; copia merge fara el" % rel)
	for p in meta if duse else ():
		p["fisiere"] = [rel for rel in p["fisiere"] if rel not in duse]
		if p["ipk"] in duse:
			p["ipk"] = None
	return bool(duse)


def _scoate_cel_mai_mare(meta, surse):
	"""Plugin archive exceeds a limit: removes files of the extension with the most files (or, when no one has files, the
	largest .ipk package). The extension remains in the inventory and in the plugins= row (it is reinstalled from feed),
	and removed files are counted as "skipped". Returns its name, or None when there is nothing left to remove."""
	cu_fisiere = [p for p in meta if p.get("fisiere")]
	if cu_fisiere:
		p = max(cu_fisiere, key=lambda x: len(x["fisiere"]))
		folosite = set(r for q in meta if q is not p for r in (q.get("fisiere") or ()))
		for rel in p["fisiere"]:
			if rel not in folosite:
				surse.pop(rel, None)
		p["sarite"] = p.get("sarite", 0) + len(p["fisiere"])
		p["fisiere"] = []
		return p["nume"]

	def marime(p):
		try:
			return os.path.getsize(surse[p["ipk"]])
		except (OSError, TypeError):
			return 0
	cu_ipk = [p for p in meta if p.get("ipk") and p["ipk"] in surse]
	if cu_ipk:
		p = max(cu_ipk, key=marime)
		surse.pop(p["ipk"], None)
		p["ipk"] = None
		p["sarite"] = p.get("sarite", 0) + 1
		return p["nume"]
	return None


def _permis_pluginuri(nume, m):
	if not m.isreg():
		return False
	if nume == META_PLUGINURI:
		return m.size <= MAX_DESCRIERE
	if re.match(r"^hds-ipk/enigma2-plugin-[a-z0-9+.-]+_[A-Za-z0-9.+_~-]+\.ipk$", nume):
		return m.size <= MAX_ARHIVA
	return _cale_plugin(nume) and m.size <= MAX_FISIER_PLUGIN


def _citeste_pluginuri(cale, nume_pluginuri=None):
	if os.path.islink(cale) or os.path.getsize(cale) > MAX_ARHIVA:
		return None, None, Nota.N_("Arhiva pluginurilor e prea mare sau nu e un fișier obișnuit.")
	membri, eroare = _citeste_arhiva(cale, _permis_pluginuri, MAX_DECOMPRIMAT)
	if membri is None:
		return None, None, eroare
	try:
		date = dict((n, (m, d)) for n, m, d in membri)
		if len(date) != len(membri):
			raise ValueError()
		meta = json.loads(date[META_PLUGINURI][1].decode("ascii"))
		if meta.get("format") != 1 or not isinstance(meta.get("pluginuri"), list) or len(meta["pluginuri"]) > 200:
			raise ValueError()
		vazute, folosite = set(), {META_PLUGINURI}
		for p in meta["pluginuri"]:
			n = p["nume"]
			if not isinstance(n, str) or not n.startswith("enigma2-plugin-") or not TIPAR_PACHET.fullmatch(n) or _nume_de_modul(n) or n in vazute \
					or (nume_pluginuri is not None and n not in nume_pluginuri):
				raise ValueError()
			vazute.add(n)
			if not isinstance(p["fisiere"], list) or len(p["fisiere"]) != len(set(p["fisiere"])):
				raise ValueError()
			for rel in p["fisiere"]:
				if not isinstance(rel, str) or not _cale_plugin(rel) or rel not in date:
					raise ValueError()
				folosite.add(rel)
			ipk = p.get("ipk")
			if ipk is not None:
				if not isinstance(ipk, str) or not ipk.startswith("hds-ipk/" + n + "_") or ipk not in date:
					raise ValueError()
				folosite.add(ipk)
		if folosite != set(date):
			raise ValueError()
		return meta["pluginuri"], date, None
	except (ValueError, KeyError, TypeError, AttributeError, UnicodeError):
		return None, None, Nota.N_("Lista datelor pluginurilor nu e bună.")


def pregateste_pluginuri(dosar, rad, baza_alta=False):
	tinta = os.path.join(dosar_restaurare(rad), ARH_PLUGINURI)
	os.makedirs(os.path.dirname(tinta), exist_ok=True)
	semn = os.path.join(dosar_restaurare(rad), SEMN_PLUGINURI_ALTA_BAZA)
	if baza_alta:
		_scrie_atomic(semn, b"1\n", 0o600)
	elif os.path.exists(semn):
		os.remove(semn)
	sursa = os.path.join(dosar, ARH_PLUGINURI)
	if os.path.isfile(sursa):
		date = _citeste_mic(sursa, MAX_ARHIVA + 1)
		if date is None or len(date) > MAX_ARHIVA:
			raise IOError("arhiva pluginurilor")
		_scrie_atomic(tinta, date, 0o600)
	elif os.path.exists(tinta):
		os.remove(tinta)


def pluginuri_de_pe_alta_baza(rad=None):
	"""True when plugin data to be backed up is from a backup on another image base (sign of pregateste_pluginuri)."""
	return os.path.isfile(os.path.join(dosar_restaurare(rad), SEMN_PLUGINURI_ALTA_BAZA))


def _modul_vecin(nume):
	"""A module from Components, even when the file runs as a program (enigma2.sh: python3 HdsCopieSetari.py startup)."""
	try:
		return __import__("Components." + nume, fromlist=[nume])
	except ImportError:
		pass
	try:
		return __import__(nume)
	except ImportError:
		return None


def _modul_alt_python():
	return _modul_vecin("HdsAltPython")


def fisier_de_sarit(date, baza_alta):
	"""Why a file from plugin data is not backed up, or "" (it is backed up): a program or library (ELF) from
	a backup on another image base (made for other libraries, like access modules), or one linked to a different
	Python than the image's (a .so module for Python 3.7 makes enigma2 crash, report 919342)."""
	if date[:4] != b"\x7fELF":
		return ""
	if baza_alta:
		return "alta baza"
	A = _modul_alt_python()
	try:
		v = A.altPythonOcteti(date) if A is not None else None
	except Exception:
		v = None
	return ("Python %s" % v) if v else ""


def ipk_de_sarit(cale, baza_alta):
	"""Why the .ipk saved in the backup is not installed, or "": it has a .so module linked to a different Python, or
	(backup from another base) programs or libraries made for that base. An unreadable .ipk is skipped, as before."""
	HdsPython2 = _modul_vecin("HdsPython2")
	if HdsPython2 is None:
		return ""
	try:
		v = HdsPython2.din_ipk(cale, cu_control=False)
	except Exception:
		return ""
	if getattr(v, "altpy", None):
		return "Python %s in %s" % (v.altpy[1], v.altpy[0])
	if baza_alta and getattr(v, "nativ", ""):
		return "alta baza, %s" % v.nativ
	return ""


def ipk_din_copie(rad, nume):
	cale = os.path.join(dosar_restaurare(rad), ARH_PLUGINURI)
	if not os.path.isfile(cale):
		return None
	meta, date, eroare = _citeste_pluginuri(cale)
	if eroare:
		raise IOError("arhiva pluginurilor")
	for p in meta:
		if p["nume"] == nume and p.get("ipk"):
			d = os.path.join(dosar_restaurare(rad), "ipk-pluginuri")
			os.makedirs(d, mode=0o700, exist_ok=True)
			tinta = os.path.join(d, os.path.basename(p["ipk"]))
			_scrie_atomic(tinta, date[p["ipk"]][1], 0o600)
			motiv = ipk_de_sarit(tinta, pluginuri_de_pe_alta_baza(rad))
			if motiv:
				_jurnal("pachetul salvat al extensiei %s nu se instaleaza (%s)" % (nume, motiv))
				try:
					os.remove(tinta)
				except OSError:
					pass
				return None
			return tinta
	return None


def pune_date_plugin(rad, nume):
	cale = os.path.join(dosar_restaurare(rad), ARH_PLUGINURI)
	if not os.path.isfile(cale):
		return 0
	meta, date, eroare = _citeste_pluginuri(cale)
	if eroare:
		raise IOError("arhiva pluginurilor")
	fisiere = next((p["fisiere"] for p in meta if p["nume"] == nume), [])
	baza_alta = pluginuri_de_pe_alta_baza(rad)
	sarite, de_pus = {}, []
	for rel in fisiere:
		motiv = fisier_de_sarit(date[rel][1], baza_alta)
		if motiv:
			sarite[motiv] = sarite.get(motiv, 0) + 1
		else:
			de_pus.append(rel)
	if sarite:
		fisiere = de_pus
		_jurnal("datele extensiei %s: %d programe sau biblioteci nepuse (%s)" % (nume, sum(sarite.values()),
			", ".join("%s: %d" % m for m in sorted(sarite.items()))))
	# All targets are verified before the first write.
	for rel in fisiere:
		if not _fara_legaturi(rad, rel) or not _fara_legaturi(rad, rel + ".hds-nou") or os.path.isdir(_c(rad, rel)):
			raise IOError("tinta pluginului")
	preg = _Pregatire()
	try:
		for rel in fisiere:
			m, continut = date[rel]
			preg.scrie(_c(rad, rel), continut, _mod_fisier(m, 0o600))
		return preg.muta()
	except Exception:
		preg.curata()
		raise


def fa_copia(punct, text_setari=None, fel="manuala", rad=None, acum=None, reface_pachete=False):
	"""Settings backup (_fa_copia). reface_pachete: backup made just before writing a new image; plugins installed by the
	user from files, which are not in feeds, receive the rebuilt package (FA_COPIA_REFACE_PACHETE). The working folder of
	rebuilt packages is deleted at the end, and after an error."""
	try:
		return _fa_copia(punct, text_setari, fel, rad, acum, reface_pachete)
	finally:
		_IN_LUCRU.clear()
		# and rebuilt packages of module dependencies (_ipk_dependinte), at any backup
		shutil.rmtree(dosar_ipk_refacute(punct), ignore_errors=True)


def _fa_copia(punct, text_setari=None, fel="manuala", rad=None, acum=None, reface_pachete=False):
	"""Settings copy on the medium mounted in `punct`. `text_setari`: current settings (config.pickle() on thread enigma2);
	without it, the file on disk. Returns {"ok", "messages", "path", "name", "size", "has"}. Runs on a separate
	thread (the stick can be slow); writes nothing on the receiver."""
	rad = radacina(rad)
	acum = int(time.time() if acum is None else acum)
	mesaje = []
	rez = {"ok": False, "mesaje": mesaje, "cale": None, "nume": None, "marime": 0, "are": []}
	if not os.path.isdir(punct):
		mesaje.append(_("Mediul ales nu mai este montat."))
		return rez
	try:
		parola = _parola_locala_de_pe_disc(rad)
	except (ValueError, UnicodeError):
		mesaje.append(_("Parola din rețeaua de acasă nu s-a putut copia. Pune parola din nou, apoi fă copia."))
		return rez
	dosar_copii = os.path.join(punct, *DOSAR_PE_MEDIU.split("/"))
	fisiere = _fisiere_setari(rad)
	module = module_acces(rad)
	_ipk_dependinte(rad, module, punct)
	chei_module = fisiere_chei_module(rad)
	pluginuri = _pluginuri_de_pus(rad, module)
	lista_pachete = _lista_pachete(rad, pluginuri, module, acum)
	try:
		from Components.HdsPluginPolicy import snapshot, option
	except ImportError:
		from HdsPluginPolicy import snapshot, option
	pluginuri_exacte = None
	if option("hds_pluginuri_exacte", rad):
		try:
			pluginuri_exacte = snapshot(rad, _reinstalare().instalate(rad))
		except Exception as error:
			_jurnal("exact plugin snapshot: %s" % error)
			mesaje.append(_("The exact plugin selection could not be saved. The backup was not created."))
			return rez
	dosare = {}
	if reface_pachete:
		try:
			dosare = dict((n, d) for n, d in dosare_fara_pachet(rad).items() if n not in pluginuri)
		except Exception as eroare:
			_jurnal("extensiile fara pachet: %s" % textEroare(eroare))
		dosare = dict(sorted(dosare.items())[:max(0, _reinstalare().MAX_PACHETE - len(pluginuri))])
		if dosare:
			_jurnal("extensii fara pachet, din dosarul lor: %s" % ", ".join(sorted(d.rsplit("/", 1)[1] for d in dosare.values())))
			pluginuri = sorted(pluginuri + list(dosare))
	try:
		meta_pluginuri, surse_pluginuri = _date_pluginuri(rad, [n for n in pluginuri if n not in dosare], punct, reface_pachete, dosare)
	except Exception as eroare:
		_jurnal("inventarul pluginurilor: %s" % textEroare(eroare))
		mesaje.append(_("Datele pluginurilor nu s-au putut copia. Încearcă din nou."))
		return rez
	necesar = REZERVA_SPATIU
	marimi = [cale for cale, _n, este_dosar in fisiere if not este_dosar]
	marimi.extend(surse_pluginuri.values())
	for p in module["pachete"]:
		marimi.extend(_c(rad, rel) for rel in p["fisiere"])
		if p["ipk"]:
			marimi.append(p["ipk"])
	marimi.extend(_c(rad, rel) for rel in chei_module)
	for cale in marimi:
		try:
			necesar += os.path.getsize(cale)
		except OSError:
			pass
	liber = _spatiu_liber(punct)
	if liber is not None and liber < necesar:
		rez["necesar"] = necesar
		mesaje.append(_("Pe mediul ales nu e destul loc (trebuie cam %d MB).") % (necesar // (1024 * 1024) + 1))
		return rez
	model = model_aici(rad)
	amprenta = amprenta_aici(rad)
	imagine, versiune = versiune_imagine(rad)
	try:
		os.makedirs(dosar_copii, exist_ok=True)
	except OSError as eroare:
		rez["eroare_mediu"] = True
		mesaje.append(_("Dosarul copiilor nu s-a putut face pe mediu (%s).") % (eroare.strerror or eroare))
		return rez
	_scoate_taiate(dosar_copii)
	nume = _nume_copie(dosar_copii, acum, model)
	part = os.path.join(dosar_copii, "." + nume + ".part")
	_IN_LUCRU.add(part)
	are = []
	md5 = []
	try:
		os.makedirs(part)
		# channels, lists, hds files and settings without token
		if text_setari is None:
			text_setari = _text_settings_de_pe_disc(rad)
		profil_tester = _profil_tester_de_pe_disc(rad, text_setari)
		if profil_tester is not None:
			_scrie_atomic(os.path.join(part, FIS_PROFIL_TESTER),
				json.dumps(profil_tester, ensure_ascii=True).encode("ascii"), 0o600)
		cale = os.path.join(part, ARH_SETARI)
		f, tf = _deschide_tar_scriere(cale)
		try:
			_adauga_setari(tf, fisiere)
			if text_setari is not None:
				if not any(n == "etc/enigma2" for _c2, n, _d in fisiere):
					_adauga_dosar(tf, "etc/enigma2")
				_adauga_date(tf, SETTINGS_COPIE, text_settings_fara_token(text_setari).encode("utf-8", "surrogateescape"),
					0o600)
			if lista_pachete:
				if text_setari is None and not any(n == "etc/enigma2" for _c2, n, _d in fisiere):
					_adauga_dosar(tf, "etc/enigma2")
				_adauga_date(tf, PACHETE_COPIE, lista_pachete, 0o644)
		finally:
			_inchide_tar_scriere(f, tf)
		# CCS2312A: what the restore refuses (_parcurge, verifica_copia) is said now; it used to say "ready", and nothing came back
		if len(fisiere) + 3 > MAX_MEMBRI or os.path.getsize(cale) > MAX_ARHIVA:
			_jurnal("etc/enigma2: %d fisiere, %d MB in arhiva; punerea la loc le-ar refuza" % (len(fisiere), os.path.getsize(cale) >> 20))
			raise LimitaCopie("arhiva prea mare")
		are.append("setari")
		lamedb = _c(rad, "etc/enigma2/lamedb")
		if os.path.isfile(lamedb):
			from_lamedb = _citeste_mic(lamedb, 64) or b""
			if not from_lamedb.startswith(ANTET_LAMEDB.encode("ascii")):
				mesaje.append(_("Lista de canale de acum nu are forma obișnuită; a intrat în copie așa cum e."))
		# network and Wi-Fi: only regular, non-empty files
		retea = [rel for rel in FISIERE_RETEA if os.path.isfile(_c(rad, rel)) and not os.path.islink(_c(rad, rel))
			and os.path.getsize(_c(rad, rel)) > 0]
		if retea:
			f, tf = _deschide_tar_scriere(os.path.join(part, ARH_RETEA))
			try:
				for rel in retea:
					_adauga_fisier(tf, _c(rad, rel), rel)
			finally:
				_inchide_tar_scriere(f, tf)
			are.append("retea")
		# machine-id: 32 small hex signs and a new line
		mid = _citeste_mic(_c(rad, "etc/machine-id"), 64)
		if mid is not None and re.match(rb"^[0-9a-f]{32}\n$", mid):
			_scrie_atomic(os.path.join(part, FIS_MASINA), mid)
			are.append("masina")
		chei = _citeste_mic(_c(rad, "home/root/.ssh/authorized_keys"), MAX_CHEI + 1)
		if chei and len(chei) <= MAX_CHEI and chei_bune(chei):
			_scrie_atomic(os.path.join(part, FIS_CHEI), chei)
			are.append("chei")
		if _scrie_chei_gazda(rad, os.path.join(part, ARH_CHEI_GAZDA)) and "chei" not in are:
			are.append("chei")
		if _scrie_ciplus(rad, os.path.join(part, ARH_CIPLUS)):
			are.append("ciplus")
		are.extend(_scrie_ghid(rad, os.path.join(part, ARH_GHID)))
		nr_acces, nr_pachete = _scrie_acces(rad, os.path.join(part, ARH_ACCES), module)
		if nr_acces:
			are.append("acces")
		elif os.path.exists(os.path.join(part, ARH_ACCES)):
			os.remove(os.path.join(part, ARH_ACCES))
		# keys in /usr/keys and /var/keys belong to access modules: on screen they appear under the same module row
		if _scrie_chei_module(rad, os.path.join(part, ARH_CHEI_MODULE), chei_module) and "acces" not in are:
			are.append("acces")
		while True:
			try:
				_scrie_pluginuri(os.path.join(part, ARH_PLUGINURI), meta_pluginuri, surse_pluginuri)
				break
			except Exception as eroare:
				if isinstance(eroare, FileNotFoundError) and _scoate_disparute(meta_pluginuri, surse_pluginuri):
					continue
				# 0.7.4: with rebuilt packages the plugin archive exceeded limits; without them the backup exits as it would have
				# before (a crashed backup would stop image writing)
				if _scoate_refacute(meta_pluginuri, surse_pluginuri, punct):
					_jurnal("arhiva pluginurilor (%s) prea mare cu pachetele refacute; o scriu fara ele" % eroare)
					continue
				# 14.11.2026 (support 423813): an extension with thousands of files (IPTVPlayer) exceeded the inventory limit and
				# the whole backup crashed with "OSError"; now it exits without its files ("skipped files" message below)
				nume_scos = _scoate_cel_mai_mare(meta_pluginuri, surse_pluginuri) \
					if isinstance(eroare, LimitaCopie) else None
				if not nume_scos:
					raise
				_jurnal("arhiva pluginurilor: %s; o scriu fara fisierele extensiei %s" % (eroare, nume_scos))
		if meta_pluginuri:
			are.append("pluginuri")
			for p in meta_pluginuri:
				if p["fara_lista"]:
					mesaje.append(_("%s: lipsesc informațiile extensiei; s-au copiat doar configurările declarate.")
						% _reinstalare()._scurt(p["nume"]))
				if p["sarite"]:
					mesaje.append(_("%s: %d fișiere depășesc limitele copiei și au fost sărite.")
						% (_reinstalare()._scurt(p["nume"]), p["sarite"]))
		# user settings outside /etc/enigma2
		if parola is not None:
			_scrie_atomic(os.path.join(part, FIS_PAROLA), json.dumps(parola, ensure_ascii=True,
				sort_keys=True).encode("ascii"), 0o600)
		sistem = stare_sistem(rad)
		from Components import HdsLimbaRestaurare
		sistem["limba"] = HdsLimbaRestaurare.stare(rad, text_setari)
		if sistem:
			_scrie_atomic(os.path.join(part, FIS_SISTEM), json.dumps(sistem, ensure_ascii=True, sort_keys=True,
				indent=1).encode("ascii"))
			are.append("sistem")
		for n in FISIERE_COPIE:
			if os.path.isfile(os.path.join(part, n)):
				md5.append((n, _md5(os.path.join(part, n))))
		randuri = [
			"# Copia setarilor receptorului HD Satelit. Are parolele Wi-Fi si setarile modulelor de acces conditionat:",
			"# tine stickul la tine.",
			"format=%d" % FORMAT,
			"data=%d" % acum,
			"data_text=%s" % _data_text(acum),
			"fel=%s" % ("automata" if fel == "automata" else "manuala"),
			"model=%s" % model,
			"amprenta=%s" % amprenta,
			"imagine=%s" % imagine,
			"versiune=%s" % versiune,
			"are=%s" % ",".join(are),
			"pachete_acces=%d" % nr_pachete,
			# User-added plugins, to be reinstalled from feeds after a new image (Components/HdsReinstalare.py)
			"pluginuri=%s" % ",".join(pluginuri),
		]
		if pluginuri_exacte is not None:
			randuri.append("pluginuri_exacte=" + ",".join(pluginuri_exacte))
		randuri += ["md5 %s %s" % (n, h) for n, h in md5]
		_scrie_atomic(os.path.join(part, DESCRIERE), ("\n".join(randuri) + "\n").encode("ascii", "replace"))
		_sincronizeaza()
		final = os.path.join(dosar_copii, nume)
		os.rename(part, final)
		_sincronizeaza()
	except Exception as eroare:
		shutil.rmtree(part, ignore_errors=True)
		# Full reason in log (copy limit or errno with file), not just the error name (support 423813)
		_jurnal("copia: %s: %s" % (eroare.__class__.__name__, str(eroare)[:300]))
		rez["eroare_mediu"] = isinstance(eroare, OSError)
		mesaje.append(_("Copia nu s-a putut scrie pe mediu (%s). Pe receptor nu s-a schimbat nimic.")
			% textMotiv(eroare))
		return rez
	marime = 0
	for n, _h in md5:
		try:
			marime += os.path.getsize(os.path.join(final, n))
		except OSError:
			pass
	rez.update(ok=True, cale=final, nume=nume, marime=marime, are=are)
	mesaje.insert(0, _("Copia e gata: %s.") % _data_text(acum))
	return rez


def _scrie_chei_gazda(rad, cale):
	"""SSH host keys archive: only regular files that exist, are not empty, and have at most MAX_CHEIE_GAZDA (no symlinks),
	0600 in the archive. Returns how many keys entered; without any key, the archive is not written."""
	gasite = []
	for rel in CHEI_GAZDA:
		try:
			st = os.lstat(_c(rad, rel))
		except OSError:
			continue
		if stat.S_ISREG(st.st_mode) and 0 < st.st_size <= MAX_CHEIE_GAZDA:
			gasite.append((rel, st))
	if not gasite:
		return 0
	n = 0
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel, _st in gasite:
			with open(_c(rad, rel), "rb") as fc:
				date = fc.read(MAX_CHEIE_GAZDA + 1)
			if date and len(date) <= MAX_CHEIE_GAZDA:
				_adauga_date(tf, rel, date, 0o600)
				n += 1
	finally:
		_inchide_tar_scriere(f, tf)
	if not n:
		os.remove(cale)
	return n


def _permis_chei_gazda(nume, m):
	return m.isreg() and nume in CHEI_GAZDA and 0 < m.size <= MAX_CHEIE_GAZDA


def _scrie_ciplus(rad, cale):
	"""CI+ certificates archive from /etc/ciplus: only the four regular files (no symlinks), non-empty, at most MAX_FISIER_CIPLUS,
	0600 in the archive. Returns how many entered; without any, the archive is not written."""
	date_gasite = []
	for rel in FISIERE_CIPLUS:
		try:
			st = os.lstat(_c(rad, rel))
		except OSError:
			continue
		if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= MAX_FISIER_CIPLUS:
			continue
		try:
			with open(_c(rad, rel), "rb") as fc:
				date = fc.read(MAX_FISIER_CIPLUS + 1)
		except (IOError, OSError):
			continue
		if date and len(date) <= MAX_FISIER_CIPLUS:
			date_gasite.append((rel, date))
	if not date_gasite:
		return 0
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel, date in date_gasite:
			_adauga_date(tf, rel, date, 0o600)
	finally:
		_inchide_tar_scriere(f, tf)
	return len(date_gasite)


def _permis_ciplus(nume, m):
	return m.isreg() and nume in FISIERE_CIPLUS and 0 < m.size <= MAX_FISIER_CIPLUS


def _fisiere_ghid(rad):
	"""Guide sources and channel maps in /etc/epgimport that no installed package brings, within limits."""
	d = _c(rad, DOSAR_GHID)
	if not os.path.isdir(d) or not _fara_legaturi(rad, DOSAR_GHID):
		return []
	gasite = [DOSAR_GHID + "/" + n for n in sorted(os.listdir(d))]
	gasite = [rel for rel in gasite if TIPAR_GHID.match(rel)]
	ale_pachetelor = _cai_ale_pachetelor(rad, gasite) if gasite else ()
	rez, total = [], 0
	for rel in gasite:
		if rel in ale_pachetelor:
			continue
		try:
			st = os.lstat(_c(rad, rel))
		except OSError:
			continue
		if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= MAX_FISIER_GHID:
			continue
		total += st.st_size
		if total > MAX_GHID or len(rez) >= MAX_FISIERE_GHID:
			_jurnal("sursele ghidului: peste limita copiei; restul raman pe dinafara")
			break
		rez.append(rel)
	return rez


def _scrie_ghid(rad, cale):
	"""ARH_GHID -> what entered: "ghid" (sources), "cron" (the user's table); without any, the archive is not written."""
	surse = _fisiere_ghid(rad)
	cron = _citeste_mic(_c(rad, FIS_CRON), MAX_CRON + 1)
	cron = cron if cron and len(cron) <= MAX_CRON and cron.strip() and not os.path.islink(_c(rad, FIS_CRON)) else None
	if not surse and cron is None:
		return []
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel in surse:
			_adauga_fisier(tf, _c(rad, rel), rel)
		if cron is not None:
			_adauga_date(tf, FIS_CRON, cron, 0o600)
	finally:
		_inchide_tar_scriere(f, tf)
	return (["ghid"] if surse else []) + (["cron"] if cron is not None else [])


def _permis_ghid(nume, m):
	return m.isreg() and (nume == FIS_CRON and 0 < m.size <= MAX_CRON
		or bool(TIPAR_GHID.match(nume)) and 0 < m.size <= MAX_FISIER_GHID)


def _pregateste_ghid(rad, membri, acest, rest):
	"""Puts the members of ARH_GHID next to their places -> (sources, cron rows). A file of an installed package stays; the
	cron table, only on the receiver of the copy, gets the rows it does not have."""
	surse = cron = 0
	ale_pachetelor = _cai_ale_pachetelor(rad, [n for n, _m, _d in membri])
	for nume, _m, date in membri:
		tinta = _c(rad, nume)
		if not date or nume in ale_pachetelor or not _fara_legaturi(rad, nume) or os.path.isdir(tinta):
			continue
		if nume == FIS_CRON:
			if not acest:
				continue
			acum = (_citeste_mic(tinta, MAX_CRON) or b"").splitlines()
			are = set(r.strip() for r in acum)
			noi = [r for r in date.splitlines() if r.strip() and r.strip() not in are]
			if noi:
				rest.scrie(tinta, b"".join(r + b"\n" for r in acum + noi), 0o600)
				cron = len(noi)
		elif _citeste_mic(tinta, MAX_FISIER_GHID + 1) != date:
			rest.scrie(tinta, date, 0o644)
			surse += 1
	return surse, cron


def _reporneste_ssh(rad):
	"""After host keys are restored: dropbear had already started with the image's fresh keys; restart forces it to
	read the restored ones (open sessions remain: dropbear keeps a process on the link). Receiver only."""
	script = "/etc/init.d/dropbear"
	if rad != "/" or not os.path.isfile(script):
		return False
	try:
		import subprocess
		subprocess.run([script, "restart"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
		return True
	except Exception as eroare:
		_jurnal("SSH: restartul lui dropbear: %s" % eroare.__class__.__name__)
		return False


# ---------------------------------------------------------------- module keys (chei-module.tar.gz)

def fisiere_chei_module(rad=None):
	"""Files from DOSARE_CHEI_MODULE entering the copy: [rel], only regular files of at most MAX_FISIER_CHEI, no
	symlinks; a folder that is a symlink or has one on the way is skipped (its files enter through the real
	folder). Content is not read. Read-only."""
	rad = radacina(rad)
	rez = []
	sarite = 0
	for rel_d in DOSARE_CHEI_MODULE:
		d = _c(rad, rel_d)
		if not _fara_legaturi(rad, rel_d) or not os.path.isdir(d):
			continue
		for dosar, dosare, fisiere in os.walk(d):
			dosare[:] = sorted(x for x in dosare if not os.path.islink(os.path.join(dosar, x)))
			rel_dosar = os.path.relpath(dosar, _c(rad, "")).replace("\\", "/")
			for n in sorted(fisiere):
				try:
					st = os.lstat(os.path.join(dosar, n))
				except OSError:
					continue
				if not stat.S_ISREG(st.st_mode):
					continue
				if st.st_size > MAX_FISIER_CHEI or len(rez) >= MAX_FISIERE_CHEI:
					sarite += 1
					continue
				rez.append(rel_dosar + "/" + n)
	if sarite:
		_jurnal("cheile modulelor: %d fisiere sarite (peste %d MiB sau peste %d fisiere)" % (sarite,
			MAX_FISIER_CHEI // (1024 * 1024), MAX_FISIERE_CHEI))
	return rez


def _scrie_chei_module(rad, cale, gasite=None):
	"""keys-modules.tar.gz: `gasite` files (default fisiere_chei_module), byte by byte, with their permissions. Returns how many
	entered; without any, the archive is not written. A file that can no longer be read or has grown over the limit is
	skipped."""
	if gasite is None:
		gasite = fisiere_chei_module(rad)
	if not gasite:
		return 0
	n = 0
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel in gasite:
			c = _c(rad, rel)
			try:
				st = os.lstat(c)
				if stat.S_ISREG(st.st_mode):
					_adauga_fisier(tf, c, rel, st, MAX_FISIER_CHEI)
					n += 1
			except (OSError, LimitaCopie) as eroare:
				_jurnal("cheile modulelor: un fisier sarit (%s)" % eroare.__class__.__name__)
	finally:
		_inchide_tar_scriere(f, tf)
	if not n:
		os.remove(cale)
	return n


def _permis_chei_module(nume, m):
	"""Allowed locations in keys-modules.tar.gz: only regular files (and their folders) under DOSARE_CHEI_MODULE."""
	if m.isdir():
		return nume in ("usr", "var") or any(nume == d or nume.startswith(d + "/") for d in DOSARE_CHEI_MODULE)
	return m.isreg() and m.size <= MAX_FISIER_CHEI and any(nume.startswith(d + "/") for d in DOSARE_CHEI_MODULE)


def _dosar_chei_bun(rad, rel):
	"""The folder of the `rel` file in key-modules.tar.gz is writable: no symlinks in path, or with a symlink that
	leads to a key folder or module config folder, under the same root and existing (an image with /var/keys
	linked to /usr/keys receives keys there, where modules look for them)."""
	dosar = rel.rsplit("/", 1)[0]
	if _fara_legaturi(rad, dosar):
		return True
	try:
		baza = os.path.realpath(_c(rad, ""))
		real = os.path.realpath(_c(rad, dosar))
		if not os.path.isdir(real):
			return False
		rel_real = os.path.relpath(real, baza).replace("\\", "/")
	except (OSError, ValueError):
		return False
	if rel_real == ".." or rel_real.startswith("../"):
		return False
	locuri = DOSARE_CHEI_MODULE + (DOSAR_CONFIG_ACCES.rstrip("/"),)
	return any(rel_real == d or rel_real.startswith(d + "/") for d in locuri)


def _pune_chei_module(rad, membri):
	"""Module keys from copy restored over current ones, byte-by-byte (like etc/tuxbox/config), with their permissions.
	Returns (restored, skipped); a file whose location is a symlink or folder, or whose folder leads outside key
	locations (_good_key_folder), is skipped."""
	pus = sarite = 0
	for nume, m, date in membri:
		if not m.isreg() or date is None:
			continue
		tinta = _c(rad, nume)
		if not _dosar_chei_bun(rad, nume) or os.path.islink(tinta) or os.path.isdir(tinta):
			sarite += 1
			continue
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		_scrie_atomic(tinta, date, _mod_fisier(m, 0o644))
		pus += 1
	return pus, sarite


def chei_bune(date):
	"""authorized_keys: text, no private key, each non-empty line is a public key (with or without options)."""
	try:
		text = date.decode("ascii")
	except UnicodeDecodeError:
		return False
	if "PRIVATE KEY" in text:
		return False
	randuri = [r for r in text.splitlines() if r.strip() and not r.lstrip().startswith("#")]
	if not randuri:
		return False
	tipar = re.compile(r"(^|\s)(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|"
		r"sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]+=*")
	return all(tipar.search(r) for r in randuri)


# ---------------------------------------------------------------- external settings /etc/enigma2 (sistem.json)

def _modul_imagine(nume):
	"""An image module (e.g., "Components.HdsPachete") or None. Modules used here do not import enigma2 on load: they
	work from enigma2.sh as well, when the engine runs as a program."""
	try:
		return __import__(nume, fromlist=[nume.rsplit(".", 1)[-1]])
	except Exception as eroare:
		_jurnal("%s nu se poate incarca: %s" % (nume, eroare.__class__.__name__))
		return None


def fisier_surse_al_imaginii(nume):
	"""Name of a file in etc/opkg written by the image (or opkg), not by human: FISIERE_SURSE_IMAGINII and those starting with
	hds."""
	return nume in FISIERE_SURSE_IMAGINII or nume.lower().startswith("hds")


def sursa_imaginii(adresa):
	"""Address of an image source (GAZDE_IMAGINII and their subdomains): those are placed by the new image itself."""
	m = TIPAR_ADRESA_SURSA.match(adresa or "")
	gazda = m.group(1).lower().rstrip(".") if m else ""
	return any(gazda == g or gazda.endswith("." + g) for g in GAZDE_IMAGINII)


def sursa_alta_buna(s):
	"""[type, name, address] has the form of a user-added source: src or src/gz, name and address following patterns (no
	spaces, no password or parameters in address), not an image source."""
	return (isinstance(s, list) and len(s) == 3 and all(isinstance(x, str) for x in s) and s[0] in ("src", "src/gz")
		and bool(TIPAR_NUME_SURSA.match(s[1])) and len(s[2]) <= 300 and bool(TIPAR_ADRESA_SURSA.match(s[2]))
		and not sursa_imaginii(s[2]))


def randuri_surse(text):
	"""[[type, name, address]] from the text of an opkg source file: only src / src/gz lines with three words that
	pass sursa_alta_buna; comments, options (arch, option, dest) and bad lines remain out."""
	rez = []
	for rand in (text or "").splitlines():
		parti = rand.split()
		if len(parti) == 3 and sursa_alta_buna(parti):
			rez.append(parti)
	return rez


def _cai_ale_pachetelor(rad, cai):
	"""Which of the `cai` paths (relative to root) are in the list of any installed package (var/lib/opkg/info/*.list)."""
	cautate = set(cai)
	gasite = set()
	info = _c(rad, "var/lib/opkg/info")
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return gasite
	for n in liste:
		for rel in _lista_opkg(os.path.join(info, n)):
			if rel in cautate:
				gasite.add(rel)
		if gasite == cautate:
			break
	return gasite


def surse_alte(rad=None):
	"""Package sources added by human other than from Extensions (see DOSAR_SURSE): [[file, [[type, name, address]]]],
	in name order; at most MAX_FISIERE_SURSE files and MAX_SURSE sources; [] when there is none. Read-only."""
	rad = radacina(rad)
	if not _fara_legaturi(rad, DOSAR_SURSE):
		return []
	dosar = _c(rad, DOSAR_SURSE)
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return []
	candidati = []
	for n in nume:
		cale = os.path.join(dosar, n)
		if TIPAR_FISIER_SURSE.match(n) and not fisier_surse_al_imaginii(n) and os.path.isfile(cale) \
				and not os.path.islink(cale):
			candidati.append(n)
	if not candidati:
		return []
	ale_pachetelor = _cai_ale_pachetelor(rad, [DOSAR_SURSE + "/" + n for n in candidati])
	rez = []
	total = 0
	for n in candidati:
		if DOSAR_SURSE + "/" + n in ale_pachetelor or len(rez) >= MAX_FISIERE_SURSE:
			continue
		date = _citeste_mic(os.path.join(dosar, n), 64 * 1024)
		randuri = randuri_surse(date.decode("utf-8", "replace") if date else "")[:MAX_SURSE - total]
		if randuri:
			rez.append([n, randuri])
			total += len(randuri)
	return rez


def pune_surse_alte(rad, alte):
	"""Restores files of sources added otherwise by human (sistem.json, surse_alte), with the same name, only when the image does not
	have the file (not even as a symlink) and only sources whose name and address are not already in etc/opkg (and not higher in the
	copy). Returns (files placed, sources placed, sources skipped)."""
	P = _modul_imagine("Components.HdsPachete")
	toate = sum(len(r) for _f, r in alte)
	if P is None or not _fara_legaturi(rad, DOSAR_SURSE):
		return 0, 0, toate
	conf = P.citeste_configurarea(rad)
	nume_acum = set(n for n, _a in conf.surse)
	adrese_acum = set(a.rstrip("/") for _n, a in conf.surse)
	dosar = _c(rad, DOSAR_SURSE)
	fisiere = puse = 0
	for fisier, randuri in alte:
		tinta = os.path.join(dosar, fisier)
		if os.path.lexists(tinta):
			continue
		de_scris = []
		for tip, nume, adresa in randuri:
			if nume in nume_acum or adresa.rstrip("/") in adrese_acum:
				continue
			nume_acum.add(nume)
			adrese_acum.add(adresa.rstrip("/"))
			de_scris.append("%s %s %s" % (tip, nume, adresa))
		if not de_scris:
			continue
		os.makedirs(dosar, exist_ok=True)
		_scrie_atomic(tinta, ("\n".join([ANTET_SURSE_ALTE] + de_scris) + "\n").encode("ascii"), 0o644)
		fisiere += 1
		puse += len(de_scris)
	return fisiere, puse, toate - puse


def sursa_feed_imagine(adresa):
	"""Address of a feed that the image adds itself, in its file: update feed
	(https://stb.hdsatelit.com/feed/<channel>/<base>/<arch>, Components/HdsActualizari) and external plugin feed, both with the
	address up to 0.7.7 and the 0.6.x bases (Components/HdsPluginuriExterne). Hand-written in Sources and brought from a copy on
	another base, such a source would hold back the update from the menu and Extensions on packages of another base."""
	A = _modul_imagine("Components.HdsActualizari")
	tipar = getattr(A, "_ADRESA_FEED", None)
	if tipar is not None and tipar.match(adresa or ""):
		return True
	E = _modul_imagine("Components.HdsPluginuriExterne")
	return E is not None and bool(E.e_feed_extern(adresa) or E.e_feed_extern_vechi(adresa))


def pune_surse_pachete(rad, din_copie):
	"""Places sources added by human from Extensions (sistem.json, surse_pachete) OVER current ones (see FIS_SURSE): current
	ones all remain, in their order; from the copy, only sources whose name and address are not already in any file in etc/opkg
	(opkg does not accept two sources with the same name) and which are not an image feed (sursa_feed_imagine) are
	added after them, at most MAX_SURSE in total. Without anything to add, the file is not written.
	Returns (placed, skipped) or None when the file could not be written."""
	P = _modul_imagine("Components.HdsPachete")
	if P is None:
		return None
	acum = list(P.citeste_surse_utilizator(rad))
	conf = P.citeste_configurarea(rad)
	nume_acum = set(n for n, _a in conf.surse)
	adrese_acum = set(a.rstrip("/") for _n, a in conf.surse)
	noi = []
	for nume, adresa in din_copie:
		if nume in nume_acum or adresa.rstrip("/") in adrese_acum or len(acum) + len(noi) >= MAX_SURSE \
				or sursa_feed_imagine(adresa):
			continue
		nume_acum.add(nume)
		adrese_acum.add(adresa.rstrip("/"))
		noi.append((nume, adresa))
	if noi and P.scrie_surse_utilizator(acum + noi, rad) is not None:
		return None
	return len(noi), len(din_copie) - len(noi)


def stare_sistem(rad=None):
	"""Human settings outside /etc/enigma2, for sistem.json; {} when there is nothing to place. Read-only.
	  ssh_fara_parola, ftp_fara_parola: when the rule file exists, True = a rule - (no password in house);
	  surse_pachete [[name, address]]: sources added by human, only lines passing verification
						(citeste_surse_utilizator from Components/HdsPachete.py: no spaces, no passwords in address);
	  surse_alte [[file, [[type, name, address]]]]: sources placed by human other than from Extensions (surse_alte);
	  poarta_implicita interface from /etc/default_gw, byte by byte (Screens/NetworkSetup.py writes it without newline)."""
	rad = radacina(rad)
	rez = {}
	for nume, cale in (("ssh_fara_parola", FIS_REGULA_SSH), ("ftp_fara_parola", FIS_REGULA_FTP)):
		regula = _citeste_mic(_c(rad, cale), 64 * 1024)
		if regula is not None and not os.path.islink(_c(rad, cale)):
			rez[nume] = any(r.startswith("-") for r in regula.decode("utf-8", "replace").splitlines())
	if os.path.isfile(_c(rad, FIS_SURSE)):
		pachete = _modul_imagine("Components.HdsPachete")
		if pachete is not None:
			surse = [[n, a] for n, a in pachete.citeste_surse_utilizator(rad)][:MAX_SURSE]
			if surse:
				rez["surse_pachete"] = surse
	alte = surse_alte(rad)
	if alte:
		rez["surse_alte"] = alte
	poarta = _citeste_mic(_c(rad, FIS_POARTA), 64)
	if poarta is not None:
		text = poarta.decode("ascii", "replace")
		if TIPAR_INTERFATA.match(text):
			rez["poarta_implicita"] = text
	return rez


def _sistem_din_copie(dosar):
	"""(status, None) from sistem.json, each value verified again as when reading from the receiver; (None,
	reason) when the file is not good. Unknown keys (from a newer version) are left aside."""
	date = _citeste_mic(os.path.join(dosar, FIS_SISTEM), MAX_SISTEM + 1)
	if not date or len(date) > MAX_SISTEM:
		return None, "lipseste sau e prea mare"
	try:
		d = json.loads(date.decode("ascii"))
	except (ValueError, UnicodeDecodeError):
		return None, "nu e JSON"
	if not isinstance(d, dict):
		return None, "nu e un obiect JSON"
	rez = {}
	if "limba" in d:
		try:
			from Components import HdsLimbaRestaurare
			rez["limba"] = HdsLimbaRestaurare.verifica(d["limba"])
		except (ValueError, ImportError):
			return None, "limba si pachetele ei nu au o forma buna"
	for nume in ("ssh_fara_parola", "ftp_fara_parola"):
		if nume in d:
			if not isinstance(d[nume], bool):
				return None, "%s nu e da / nu" % nume
			rez[nume] = d[nume]
	if "poarta_implicita" in d:
		if not isinstance(d["poarta_implicita"], str) or not TIPAR_INTERFATA.match(d["poarta_implicita"]):
			return None, "interfata implicita nu are forma unui nume de interfata"
		rez["poarta_implicita"] = d["poarta_implicita"]
	if "surse_pachete" in d:
		surse = d["surse_pachete"]
		if not isinstance(surse, list) or len(surse) > MAX_SURSE:
			return None, "sursele de pachete nu sunt o lista buna"
		pachete = _modul_imagine("Components.HdsPachete")
		if pachete is not None:
			vazute = []
			for s in surse:
				if (not isinstance(s, list) or len(s) != 2 or not all(isinstance(x, str) for x in s)
						or pachete.verifica_sursa(s[0], s[1], vazute) is not None):
					return None, "o sursa de pachete nu trece verificarea"
				vazute.append(s[0])
			rez["surse_pachete"] = [list(s) for s in surse]
	if "surse_alte" in d:
		alte = d["surse_alte"]
		if not isinstance(alte, list) or len(alte) > MAX_FISIERE_SURSE:
			return None, "sursele puse altfel nu sunt o lista buna"
		bune = []
		for x in alte:
			if (not isinstance(x, list) or len(x) != 2 or not isinstance(x[0], str) or not TIPAR_FISIER_SURSE.match(x[0])
					or fisier_surse_al_imaginii(x[0]) or x[0] in [f for f, _r in bune] or not isinstance(x[1], list)
					or not x[1] or not all(sursa_alta_buna(s) for s in x[1])):
				return None, "o sursa pusa altfel nu trece verificarea"
			bune.append([x[0], [list(s) for s in x[1]]])
		if sum(len(r) for _f, r in bune) > MAX_SURSE:
			return None, "sursele puse altfel sunt prea multe"
		rez["surse_alte"] = bune
	return rez, None


def _verifica_parola_locala(d):
	"""Choice and, only when set, user password and its hash. No values in errors or log."""
	from Components.HdsParolaLocala import SERVICII, MAX_PAROLA
	if not isinstance(d, dict) or not isinstance(d.get("pusa"), bool):
		raise ValueError("alegerea parolei")
	unde = d.get("unde")
	if (not isinstance(unde, list) or len(unde) > len(SERVICII)
			or any(not isinstance(s, str) or s not in SERVICII for s in unde) or len(set(unde)) != len(unde)):
		raise ValueError("locurile parolei")
	rez = {"pusa": d["pusa"], "unde": [s for s in SERVICII if s in unde]}
	if "pluginuri" in d:
		pluginuri = d["pluginuri"]
		if (not isinstance(pluginuri, list) or len(pluginuri) > 256
				or any(not isinstance(n, str) or not re.fullmatch(r"[A-Z][A-Za-z0-9_]{0,99}", n) for n in pluginuri)):
			raise ValueError("pluginurile parolei")
		rez["pluginuri"] = sorted(set(pluginuri))
	if d["pusa"]:
		parola, amprenta = d.get("parola"), d.get("hash")
		if (not isinstance(parola, str) or not parola or len(parola.encode("utf-8")) > MAX_PAROLA
				or any(c in parola for c in ("\n", "\r", "\x00"))
				or not isinstance(amprenta, str) or not TIPAR_HASH_PAROLA.fullmatch(amprenta)):
			raise ValueError("parola incompleta")
		rez.update(parola=parola, hash=amprenta)
	return rez


def _shadow_parola(rad, amprenta=None):
	"""Read only the root hash or prepare that field, keeping the rest of the file byte-by-byte."""
	cale = _c(rad, "etc/shadow")
	date = _citeste_mic(cale, 64 * 1024 + 1)
	if os.path.islink(cale) or not date or len(date) > 64 * 1024:
		raise ValueError("fisierul parolelor")
	randuri = date.splitlines(keepends=True)
	gasite = [i for i, r in enumerate(randuri) if r.startswith(b"root:")]
	if len(gasite) != 1:
		raise ValueError("contul root")
	i = gasite[0]
	campuri = randuri[i].split(b":")
	if len(campuri) != 9:
		raise ValueError("contul root")
	if amprenta is None:
		return campuri[1].decode("ascii")
	campuri[1] = amprenta.encode("ascii")
	randuri[i] = b":".join(campuri)
	return b"".join(randuri)


def _parola_locala_de_pe_disc(rad):
	"""No random image-generated password: only the user-saved choice and the still-valid password."""
	cale = _c(rad, FIS_ALEGERE_PAROLA)
	if not os.path.lexists(cale):
		return None
	if os.path.islink(_c(rad, DOSAR_PAROLA)) or os.path.islink(cale):
		raise ValueError("legatura la parola")
	date = _citeste_mic(cale, MAX_PAROLA_COPIE + 1)
	if not date or len(date) > MAX_PAROLA_COPIE:
		raise ValueError("alegerea parolei")
	d = json.loads(date.decode("utf-8"))
	if isinstance(d, dict) and os.path.lexists(_c(rad, FIS_PLUGINURI_PAROLA)):
		cale_pluginuri = _c(rad, FIS_PLUGINURI_PAROLA)
		date_pluginuri = _citeste_mic(cale_pluginuri, MAX_PAROLA_COPIE + 1)
		if os.path.islink(cale_pluginuri) or not date_pluginuri or len(date_pluginuri) > MAX_PAROLA_COPIE:
			raise ValueError("pluginurile parolei")
		d["pluginuri"] = json.loads(date_pluginuri.decode("utf-8"))
	if isinstance(d, dict) and d.get("pusa") is True:
		for nume in ("parola", "hash"):
			if os.path.islink(_c(rad, DOSAR_PAROLA + "/" + nume)):
				raise ValueError("legatura la parola")
		text = _citeste_mic(_c(rad, DOSAR_PAROLA + "/parola"), MAX_PAROLA_COPIE + 1)
		tinut = _citeste_mic(_c(rad, DOSAR_PAROLA + "/hash"), 512)
		d["parola"] = text.decode("utf-8").rstrip("\r\n") if text is not None else None
		d["hash"] = _shadow_parola(rad)
		if tinut is not None and tinut.decode("ascii").strip() != d["hash"]:
			raise ValueError("parola schimbata pe alta cale")
		# The helper changes shadow first, then the text and hash: we do not mix two passwords if they work at the same time.
		if text != _citeste_mic(_c(rad, DOSAR_PAROLA + "/parola"), MAX_PAROLA_COPIE + 1):
			raise ValueError("parola schimbata in timpul copiei")
	return _verifica_parola_locala(d)


def _parola_locala_din_copie(dosar):
	date = _citeste_mic(os.path.join(dosar, FIS_PAROLA), MAX_PAROLA_COPIE + 1)
	if not date or len(date) > MAX_PAROLA_COPIE:
		raise ValueError("alegerea parolei")
	return _verifica_parola_locala(json.loads(date.decode("ascii")))


def _pregateste_parola_locala(rad, parola, pregatire):
	"""Same password after new image. The rest of the accounts or fields from shadow are not copied."""
	from Components import HdsParolaLocala as P
	dosar = _c(rad, DOSAR_PAROLA)
	if os.path.islink(dosar):
		raise ValueError("legatura la parola")
	for rel in (FIS_ALEGERE_PAROLA, FIS_PLUGINURI_PAROLA, DOSAR_PAROLA + "/parola", DOSAR_PAROLA + "/hash",
			DOSAR_PAROLA + "/facuta", FIS_REGULA_SSH, FIS_REGULA_FTP):
		if os.path.islink(_c(rad, rel)):
			raise ValueError("legatura la parola")
	os.makedirs(dosar, mode=0o700, exist_ok=True)
	os.chmod(dosar, 0o700)
	if parola["pusa"]:
		shadow = _c(rad, "etc/shadow")
		pregatire.scrie(shadow, _shadow_parola(rad, parola["hash"]), stat.S_IMODE(os.stat(shadow).st_mode))
		pregatire.scrie(_c(rad, DOSAR_PAROLA + "/parola"), (parola["parola"] + "\n").encode("utf-8"), 0o600)
		pregatire.scrie(_c(rad, DOSAR_PAROLA + "/hash"), (parola["hash"] + "\n").encode("ascii"), 0o600)
		pregatire.scrie(_c(rad, DOSAR_PAROLA + "/facuta"), b"", 0o600)
	alegere = {"pusa": parola["pusa"], "unde": parola["unde"]}
	pregatire.scrie(_c(rad, FIS_ALEGERE_PAROLA), (json.dumps(alegere, sort_keys=True) + "\n").encode("ascii"), 0o600)
	# The list says which plugin password checkboxes we turned on; unchecking must work even after flash.
	pregatire.scrie(_c(rad, FIS_PLUGINURI_PAROLA), (json.dumps(parola.get("pluginuri", [])) + "\n").encode("ascii"), 0o600)
	for serviciu, cale, nume in ((P.SSH, FIS_REGULA_SSH, "SSH, SFTP si Telnet"), (P.FTP, FIS_REGULA_FTP, "FTP")):
		liber = not (parola["pusa"] and serviciu in parola["unde"])
		pregatire.scrie(_c(rad, cale), P.textRegula(liber, nume).encode("utf-8"), 0o644)


# ---------------------------------------------------------------- found copies

def citeste_descriere(dosar):
	"""Fields from copie.txt ({"format", "data", ..., "md5": {file: hex}}), or None if not a good copy."""
	date = _citeste_mic(os.path.join(dosar, DESCRIERE), MAX_DESCRIERE + 1)
	if not date or len(date) > MAX_DESCRIERE:
		return None
	d = {"md5": {}}
	for rand in date.decode("ascii", "replace").splitlines():
		if rand.startswith("#"):
			continue
		if rand.startswith("md5 "):
			parti = rand.split()
			if len(parti) == 3 and parti[1] in FISIERE_COPIE and re.match(r"^[0-9a-f]{32}$", parti[2]):
				d["md5"][parti[1]] = parti[2]
			continue
		k, egal, v = rand.partition("=")
		if egal:
			d[k.strip()] = v.strip()
	try:
		if int(d.get("format", "0")) != FORMAT:
			return None
		d["data"] = int(d.get("data", "0"))
	except ValueError:
		return None
	if ARH_SETARI not in d["md5"]:
		return None
	if not re.match(r"^([0-9a-f]{64})?$", d.get("amprenta", "")):
		return None
	d["model"] = re.sub(r"[^A-Za-z0-9_.-]", "", d.get("model", ""))[:32]
	d["versiune"] = re.sub(r"[^0-9A-Za-z.]", "", d.get("versiune", ""))[:16]
	d["fel"] = "automata" if d.get("fel") == "automata" else "manuala"
	d["are"] = [a for a in d.get("are", "").split(",") if a]
	if 'pluginuri_exacte' in d:
		try:
			from Components.HdsPluginPolicy import removable
		except ImportError:
			from HdsPluginPolicy import removable
		names = d['pluginuri_exacte'].split(',') if d['pluginuri_exacte'] else []
		if len(names) > 200 or not all(removable(n) for n in names):
			return None
		d['pluginuri_exacte'] = sorted(set(names))
	d["pluginuri"] = [n for n in d.get("pluginuri", "").split(",") if TIPAR_PACHET.match(n)
		and n.startswith("enigma2-plugin-")][:200]
	return d


def _e_acest_receptor(d, amprenta, model):
	return bool(amprenta) and d.get("amprenta") == amprenta and d.get("model", "") == model


def copii(lista_medii=None, rad=None):
	"""Copies from mounted media, newest first: [{"id" (folder path), "name", "medium", "mediu_nume",
	"date", "data_text", "version", "model", "this", "type", "has", "size"}]. Read-only."""
	rad = radacina(rad)
	lista_medii = medii(rad) if lista_medii is None else lista_medii
	amprenta = amprenta_aici(rad)
	model = model_aici(rad)
	rez = []
	for m in lista_medii:
		dosar_copii = os.path.join(m["punct"], *DOSAR_PE_MEDIU.split("/"))
		try:
			nume = os.listdir(dosar_copii)
		except OSError:
			continue
		for n in nume:
			cale = os.path.join(dosar_copii, n)
			if not TIPAR_NUME.match(n) or os.path.islink(cale) or not os.path.isdir(cale):
				continue
			d = citeste_descriere(cale)
			if d is None:
				continue
			marime = 0
			for f in d["md5"]:
				try:
					marime += os.path.getsize(os.path.join(cale, f))
				except OSError:
					pass
			rez.append({
				"id": cale, "nume": n, "mediu": m["id"], "mediu_nume": m.get("nume") or nume_mediu(m),
				"data": d["data"], "data_text": d.get("data_text") or _data_text(d["data"]),
				"versiune": d["versiune"], "model": d["model"], "acest": _e_acest_receptor(d, amprenta, model),
				"fel": d["fel"], "are": d["are"], "marime": marime,
			})
	rez.sort(key=lambda c: (-c["data"], c["id"]))
	return rez


def copie_dupa_id(id_copie, lista):
	for c in lista:
		if c["id"] == id_copie:
			return c
	return None


def sterge_copia(id_copie, lista=None, rad=None):
	"""Delete only a copy folder that is in the list of copies found now. (ok, message)."""
	lista = copii(rad=rad) if lista is None else lista
	c = copie_dupa_id(id_copie, lista)
	if c is None:
		return False, _("Copia nu mai este pe mediu.")
	try:
		shutil.rmtree(c["id"])
		_sincronizeaza()
	except OSError as eroare:
		return False, _("Copia nu s-a putut șterge (%s).") % (eroare.strerror or eroare.__class__.__name__)
	return True, _("Copia din %s a fost ștearsă.") % c["data_text"]


def curata_automate(punct, pastrate, rad=None):
	"""Keep on `punct` medium only the newest `pastrate` automatic copies of this receiver; manual ones remain.
	Returns how many were deleted."""
	rad = radacina(rad)
	m = {"punct": punct, "id": punct, "fel": "stick", "eticheta": ""}
	automate = [c for c in copii([m], rad) if c["fel"] == "automata" and c["acest"]]
	sterse = 0
	for c in automate[max(1, int(pastrate)):]:
		try:
			shutil.rmtree(c["id"])
			sterse += 1
		except OSError:
			pass
	if sterse:
		_sincronizeaza()
	return sterse


def descriere_copie(c):
	"""Text below the list for the chosen copy: where from, since when, what it has, whose receiver."""
	parti = []
	are = c.get("are") or []
	if "setari" in are:
		parti.append(_("canalele, buchetele, listele DAB+ și DVB-T2, setările"))
	if "retea" in are:
		parti.append(_("rețeaua și Wi-Fi"))
	if "acces" in are:
		parti.append(_("modulele de acces condiționat"))
	if "chei" in are:
		parti.append(_("cheile SSH"))
	if "ciplus" in are:
		parti.append(_("certificatele CI+"))
	if "ghid" in are:
		parti.append(_("sursele ghidului TV din internet"))
	if "cron" in are:
		parti.append(_("sarcinile periodice"))
	receptor = _("acest receptor") if c.get("acest") else _("alt receptor (se pun la loc numai canalele)")
	fel = _("automată") if c.get("fel") == "automata" else _("făcută de mână")
	return _("%s, copia din %s (%s, imaginea %s), %s.\nAre: %s.") % (c.get("mediu_nume", ""), c.get("data_text", ""),
		fel, c.get("versiune") or "?", receptor, "; ".join(parti) or _("nimic"))


def text_avertisment():
	return _("Copia poate avea parole și chei: ține stickul la tine.")


def text_intrebare_punere(c):
	"""Question before restoration (TV and web; chosen answer is "No"). Message box has room for
	three lines, so text is short."""
	if c.get("acest"):
		return _("Pui la loc copia din %s? Interfața repornește și o pune la loc. Dacă rețeaua din copie e alta, "
			"receptorul mai repornește o dată, singur.") % c.get("data_text", "")
	return _("Copia din %s e de pe alt receptor. Se mută canalele, ghidul și preferințele aplicațiilor. "
		"Modulul de acces se reinstalează pentru acest model. Interfața repornește acum. Continui?") % c.get("data_text", "")


def text_intrebare_stergere(c):
	return _("Ștergi copia din %s de pe %s? Nu se mai poate aduce înapoi.") % (c.get("data_text", ""),
		c.get("mediu_nume", ""))


def cerere_in_asteptare(rad=None):
	"""A chosen copy awaits interface restart (request written, enigma2.sh has not restored it yet)."""
	return os.path.isfile(os.path.join(dosar_restaurare(rad), CERERE))


# ---------------------------------------------------------------- copy verification

def _profil_tester_valid(profil):
	return (isinstance(profil, dict) and set(profil) == {"id", "cheie"} and
		isinstance(profil["id"], str) and re.fullmatch(r"[0-9a-f]{32}", profil["id"]) and
		isinstance(profil["cheie"], str) and re.fullmatch(r"[0-9a-f]{64}", profil["cheie"]))


def _profil_tester_de_pe_disc(rad, settings):
	identificator = dict(_perechi(settings or "")).get(ID_PROFIL_TESTER, "")
	if not re.fullmatch(r"[0-9a-f]{32}", identificator):
		return None
	cale = _c(rad, CHEIE_PROFIL_TESTER)
	if not os.path.lexists(cale):
		# Old copies may already have an id without a key. We do not invent one during the copy.
		return None
	date = _citeste_mic(cale, 130) if _fara_legaturi(rad, CHEIE_PROFIL_TESTER) and os.path.isfile(cale) else None
	profil = {"id": identificator, "cheie": (date or b"").decode("ascii", "replace").strip()}
	if date is None or len(date) > 129 or not _profil_tester_valid(profil):
		# RCA2212A A8: an empty or cut key stopped every settings copy, so the image could not be written from the menu either
		_jurnal("cheia profilului de tester nu e buna; copia se face fara ea")
		return None
	return profil


def _setari_fara_cheie_profil(rad, acum, copie):
	"""Keep a local registration intact if a legacy backup only has a different ID."""
	if not acum or ID_PROFIL_TESTER not in acum or ID_PROFIL_TESTER not in copie:
		return copie
	id_copie = next((v for k, v in _perechi(copie) if k == ID_PROFIL_TESTER), None)
	if id_copie is None:
		return copie
	try:
		local = _profil_tester_de_pe_disc(rad, acum)
	except (ValueError, OSError):
		# A broken local key must not prevent a legacy settings restore.
		return copie
	if not local or local["id"] == id_copie:
		return copie
	# Consent and public profile fields belong to the same registration as the key.
	return "".join("%s=%s\n" % (k, v) for k, v in _perechi(copie) if not k.startswith("config.hds_beta."))


def _profil_tester_din_copie(dosar, d):
	if FIS_PROFIL_TESTER not in d["md5"]:
		return None
	date = _citeste_mic(os.path.join(dosar, FIS_PROFIL_TESTER), MAX_PROFIL_TESTER + 1)
	try:
		profil = json.loads(date.decode("ascii")) if date else None
	except (ValueError, UnicodeError):
		profil = None
	if not _profil_tester_valid(profil):
		raise ValueError("profile backup format")
	settings = []
	def citeste(nume, membru, date):
		if nume == SETTINGS_COPIE and membru.isreg():
			settings.append(date.decode("utf-8", "surrogateescape"))
	eroare = _parcurge(os.path.join(dosar, ARH_SETARI), _permis_setari, citeste)
	if eroare or len(settings) != 1 or dict(_perechi(settings[0])).get(ID_PROFIL_TESTER) != profil["id"]:
		raise ValueError("profile backup identity")
	return profil


def _normalizat(nume):
	if not nume or nume.startswith("/") or "\\" in nume or any(ord(ch) < 32 for ch in nume):
		return None
	parti = [p for p in nume.split("/") if p not in ("", ".")]
	if not parti or ".." in parti:
		return None
	return "/".join(parti)


def verifica_copia(dosar, d=None):
	"""None if copy files are intact (md5 from copie.txt), otherwise the reason."""
	d = d or citeste_descriere(dosar)
	if d is None:
		return Nota.N_("copia nu are o descriere bună (copie.txt)")
	for n, h in d["md5"].items():
		cale = os.path.join(dosar, n)
		if not os.path.isfile(cale) or os.path.islink(cale):
			return Nota.N_("lipsește %s din copie", n)
		maxim = {ARH_RETEA: MAX_RETEA, FIS_MASINA: 64, FIS_CHEI: MAX_CHEI, FIS_SISTEM: MAX_SISTEM,
			FIS_PAROLA: MAX_PAROLA_COPIE, FIS_PROFIL_TESTER: MAX_PROFIL_TESTER, ARH_CHEI_GAZDA: 8 * MAX_CHEIE_GAZDA,
			ARH_CIPLUS: 8 * MAX_FISIER_CIPLUS, ARH_GHID: 2 * MAX_GHID,
			ARH_SETARI: 8 * MAX_ARHIVA}.get(n, MAX_ARHIVA)          # with the logos of DVB-I (SIGLE_IN_COPIE); what is read from it has its own limits
		if os.path.getsize(cale) > maxim:
			return Nota.N_("%s e prea mare", n)
		if _md5(cale) != h:
			return Nota.N_("%s nu mai e cum a fost scris (md5)", n)
	return None


def verifica_punerea(dosar, d=None):
	"""None if restoration (pune_la_loc) would receive the copy: same reads, without any write. For the copy made
	just before a new image (Components/HdsImagineOnline.py): md5 alone does not say that at first boot the channel
	archive exceeds limits and allowed places (_traverse), and a refused copy then means lost settings. Otherwise
	the reason, like at pune_la_loc."""
	d = d or citeste_descriere(dosar)
	motiv = verifica_copia(dosar, d)
	if motiv:
		return motiv
	try:
		_profil_tester_din_copie(dosar, d)
	except (ValueError, UnicodeError):
		return Nota.N_("Profilul de tester din copie nu corespunde înscrierii.")
	eroare = _parcurge(os.path.join(dosar, ARH_SETARI), _permis_setari)
	if eroare:
		return eroare
	if ARH_PLUGINURI in d["md5"]:
		_meta, _date, eroare = _citeste_pluginuri(os.path.join(dosar, ARH_PLUGINURI), d["pluginuri"] or None)
		del _date
		if eroare:
			return eroare
	if ARH_RETEA in d["md5"]:
		retea, eroare = _citeste_arhiva(os.path.join(dosar, ARH_RETEA), _permis_retea, MAX_RETEA * 4)
		if retea is None:
			return eroare
	return None


def _parcurge(cale, permis, functie=None, max_decomprimat=MAX_DECOMPRIMAT, omite=None):
	"""One pass through the archive: each member verified (clean path, allowed type: file, folder or symlink, location
	allowed by `allowed(name, ti)`, limits); `function(name, ti, data)` receives members in order, with file content
	(None for folders and symlinks). Returns None if it worked, otherwise the reason; a single bad member = whole archive
	refused. No extractall and no paths taken from the archive."""
	total = 0
	try:
		with tarfile.open(cale, "r:gz") as t:
			membri = 0
			for m in t:
				if membri >= MAX_MEMBRI:
					return Nota.N_("arhiva are prea multe fișiere")
				nume = _normalizat(m.name)
				if nume is None:
					return Nota.N_("arhiva are o cale nepermisă")
				if not (m.isreg() or m.isdir() or m.issym()):
					return Nota.N_("arhiva are un fișier de un fel nepermis")
				if not permis(nume, m):
					return Nota.N_("arhiva are un fișier în afara locurilor permise")
				if nume.startswith(SIGLE_IN_COPIE):
					continue          # AS1616: 168 MB of pictures in a copy made by 0.8.0; they are made again, and counted they had the whole copy refused
				membri += 1
				date = None
				if m.isreg():
					total += max(0, m.size)
					if total > max_decomprimat:
						return Nota.N_("arhiva e prea mare după decomprimare")
					if omite is not None and omite(nume):
						continue
					if functie is not None:
						f = t.extractfile(m)
						date = f.read() if f is not None else b""
						if len(date) != m.size:
							return Nota.N_("arhiva e tăiată")
				if functie is not None:
					functie(nume, m, date)
	except Exception as eroare:  # tarfile.TarError, EOFError, OSError, zlib.error
		return Nota.N_("arhiva nu se poate citi (%s)", eroare.__class__.__name__)
	return None


def _citeste_arhiva(cale, permis, max_decomprimat=MAX_DECOMPRIMAT):
	"""All members of a small archive (network, modules), with content: ([(name, ti, data)], None) or (None, reason)."""
	membri = []
	motiv = _parcurge(cale, permis, lambda n, m, date: membri.append((n, m, date)), max_decomprimat)
	return (None, motiv) if motiv else (membri, None)


def _permis_setari(nume, m):
	if m.issym():
		return False
	if nume in ("etc", "etc/enigma2", "etc/tuxbox"):
		return m.isdir()
	if nume.startswith("etc/enigma2/"):
		return True
	return bool(re.match(r"^etc/tuxbox/[^/]+\.xml$", nume)) and m.isreg()


def _permis_retea(nume, m):
	return (m.isreg() and nume in FISIERE_RETEA) or (m.isdir() and nume in ("etc", "etc/network"))


def _pachete_din_meta(membri):
	for nume, _m, date in membri:
		if nume == PACHETE_ACCES and date is not None:
			try:
				lista = json.loads(date.decode("ascii"))
			except (ValueError, UnicodeDecodeError):
				return None
			if not isinstance(lista, list):
				return None
			bune = []
			for p in lista:
				if not isinstance(p, dict) or not TIPAR_PACHET.match(str(p.get("nume", ""))):
					return None
				bune.append(p)
			return bune
	return []


def _permis_acces(feluri):
	"""Allowed locations in module copy (packages are then verified by their list, in _verify_access), for
	receiver types on which the copy is placed (feluri_acces): a copy cannot bring scripts or startup
	symlinks of other programs. Returns function (name, member) -> bool for _read_archive."""
	feluri = tuple(feluri)
	programe = _dosare_programe(feluri)

	def permis(nume, m):
		if m.isdir():
			return True
		if m.issym():
			return _legatura_buna(nume, m.linkname, feluri)
		s = TIPAR_SCRIPT_ACCES.match(nume)
		return ((bool(programe) and nume.startswith(programe)) or nume.startswith(DOSAR_CONFIG_ACCES)
			or nume.startswith(("etc/", "usr/keys/", "var/keys/"))
			or (s is not None and s.group(1) in feluri) or nume.startswith(META_ACCES)
			or nume.startswith("var/lib/opkg/info/")
			or (nume.startswith(DOSARE_PACHET_PERMISE) and not nume.startswith(DOSARE_PACHET_OPRITE)))
	return permis


def _fisierele_pachetelor(membri, nume_pachete):
	"""{path: package} from opkg lists (info/<package>.list) found in the copy, only for packages in the list."""
	rez = {}
	for nume, _m, date in membri:
		mm = re.match(r"^var/lib/opkg/info/(.+)\.list$", nume)
		if mm and mm.group(1) in nume_pachete and date is not None:
			for rand in date.decode("utf-8", "replace").splitlines():
				norm = _normalizat(rand.split("\t", 1)[0].strip().lstrip("/"))
				if norm:
					rez[norm] = mm.group(1)
	return rez


def _verifica_acces(membri):
	"""(packages, None) if each member is in its place: opkg info only for packages in the list, programs in usr/
	only if they are in that package's opkg list; otherwise (None, reason)."""
	pachete = _pachete_din_meta(membri)
	if pachete is None:
		return None, Nota.N_("lista pachetelor din copie nu e bună")
	try:
		panouri = _panouri_arhiva(membri)
	except (ValueError, TypeError, UnicodeDecodeError):
		return None, Nota.N_("copia modulelor are un fișier necunoscut")
	de_panou = set(n for p in panouri for n in _fisiere_panou(p))
	nume_pachete = set(p["nume"] for p in pachete)
	ale_pachetelor = _fisierele_pachetelor(membri, nume_pachete)
	for nume, m, _date in membri:
		if m.isdir():
			continue
		if nume in de_panou or nume in FISIERE_CONFIG_ACCES:
			continue
		if (nume.startswith("etc/") and not nume.startswith(DOSAR_CONFIG_ACCES) and not TIPAR_SCRIPT_ACCES.match(nume) and not m.issym()) or nume.startswith(("usr/keys/", "var/keys/")):
			return None, Nota.N_("copia modulelor are un fișier necunoscut")
		mm = re.match(r"^var/lib/opkg/info/(.+)\.([a-z0-9]+)$", nume)
		if nume.startswith("var/lib/opkg/info/"):
			if not mm or mm.group(1) not in nume_pachete or mm.group(2) not in SUFIXE_INFO_OPKG:
				return None, Nota.N_("copia modulelor are informații opkg străine")
		elif nume.startswith(META_ACCES):
			if nume != PACHETE_ACCES and not re.match(r"^hds-copie/ipk/[A-Za-z0-9][A-Za-z0-9.+_~-]*\.ipk$", nume):
				return None, Nota.N_("copia modulelor are un fișier necunoscut")
		elif nume.startswith(DOSARE_PACHET_PERMISE) and nume not in ale_pachetelor:
			return None, Nota.N_("copia modulelor are un program care nu e al niciunui pachet")
	for p in pachete:
		if p.get("ipk") and not any(n == p["ipk"] for n, _m, _d in membri):
			return None, Nota.N_("lista pachetelor din copie nu e bună")
	return pachete, None


# FAE1612S (AS1034, assistance 561542, viper4k 0.8.0, 13.12.2026): after a reinstall the whole module copy was refused,
# because the packages of cccam and mgcamd own /etc/CCcam.cfg and /usr/keys/SoftCam.Key (_scrie_acces puts every file of a
# module package in the archive, _verifica_acces refused etc/ files outside etc/tuxbox/config and anything in the key
# folders); the receiver was left with no module and the reason was not in hds-restaurare.log. The restore now reads
# acces-conditionat.tar.gz with _citeste_acces: nothing refuses the whole copy any more (only an archive that cannot be
# read at all); a member that is not part of the modules is left out on its own, with its reason in the journal.
# _verifica_acces stays the strict check (the tests of the writer use it to prove the archive it makes is clean).

def _pachete_din_liste(membri):
	"""The packages of a copy whose pachete.json cannot be read: the names of its info/<pkg>.list files."""
	rez = []
	for nume, _m, _date in membri:
		mm = re.match(r"^var/lib/opkg/info/(.+)\.list$", nume)
		if mm and TIPAR_PACHET.match(mm.group(1)) and mm.group(1) not in [p["nume"] for p in rez]:
			rez.append({"nume": mm.group(1), "versiune": "", "arhitectura": "", "strofa": "", "ipk": None})
	return rez


def _panouri_arhiva_bune(membri):
	"""(panels, [(member, reason)]): the panel manifests of the copy that are valid and complete; a bad one is left out
	on its own (its files are then judged like any other member)."""
	panouri = []
	sarite = []
	files = dict((n, (m, data)) for n, m, data in membri)
	for name, m, data in membri:
		if not name.startswith(DOSAR_PANOURI) or m.isdir():
			continue
		try:
			if not m.isreg() or data is None:
				raise ValueError("panel manifest type")
			p = _manifest_panou(data)
			if name != DOSAR_PANOURI + p["id"] + ".json" or len(panouri) >= PANOURI_MAXIM:
				raise ValueError("panel manifest filename")
			for rel in _fisiere_panou(p):
				if rel not in files or not files[rel][0].isreg() or files[rel][1] is None:
					raise ValueError("incomplete panel archive")
		except (ValueError, TypeError, UnicodeDecodeError) as eroare:
			sarite.append((name, "panel manifest left out: %s" % eroare))
			continue
		panouri.append(p)
	return panouri, sarite


def _conffiles_copie(membri, nume_pachete):
	"""The configuration files declared by the module packages of the copy (info/<pkg>.conffiles)."""
	rez = set()
	for nume, _m, date in membri:
		mm = re.match(r"^var/lib/opkg/info/(.+)\.conffiles$", nume)
		if mm and mm.group(1) in nume_pachete and date is not None:
			for rand in date.decode("utf-8", "replace").splitlines():
				norm = _normalizat(rand.strip().lstrip("/"))
				if norm:
					rez.add(norm)
	return rez


def _e_config_modul(nume, ale_pachetelor, conffiles, de_panou=()):
	"""A configuration of the modules: etc/tuxbox/config, the key folders, a conffile of a module package, a file of a
	module package in etc/ (not a start script or link), a configuration declared by a panel. The user's copy wins over
	what the image or a feed install wrote there."""
	if nume.startswith(DOSAR_CONFIG_ACCES) or nume in FISIERE_CONFIG_ACCES or nume.startswith(tuple(d + "/" for d in DOSARE_CHEI_MODULE)):
		return True
	if nume.startswith("etc/") and not nume.startswith(("etc/init.d/", "etc/rc")) and (nume in conffiles
			or nume in ale_pachetelor):
		return True
	return nume in de_panou and not nume.startswith(("etc/init.d/", "usr/"))


def _alege_acces(membri, feluri):
	"""(kept members, packages, [(member, reason)]) for the module copy: every member that belongs to the modules is
	kept, the rest is left out one by one (see FAE1612S above). `feluri`: the module kinds of the receiver."""
	feluri = tuple(feluri)
	sarite = []
	pachete = _pachete_din_meta(membri)
	if pachete is None:
		pachete = _pachete_din_liste(membri)
		sarite.append((PACHETE_ACCES, "package list unreadable; names taken from the opkg lists: %s"
			% (", ".join(p["nume"] for p in pachete) or "-")))
	nume_pachete = set(p["nume"] for p in pachete)
	panouri, rele = _panouri_arhiva_bune(membri)
	sarite.extend(rele)
	de_panou = set(n for p in panouri for n in _fisiere_panou(p))
	ale_pachetelor = _fisierele_pachetelor(membri, nume_pachete)
	programe = _dosare_programe(feluri)
	cu_ipk = set(n for n, m, _d in membri if m.isreg() and re.match(r"^hds-copie/ipk/[A-Za-z0-9][A-Za-z0-9.+_~-]*\.ipk$", n))
	pastrate = []
	for nume, m, date in membri:
		motiv = None
		if m.isdir():
			pass
		elif nume.startswith(DOSAR_PANOURI):
			if nume not in de_panou:
				continue   # already in sarite, from _panouri_arhiva_bune
		elif m.issym():
			if not _legatura_buna(nume, m.linkname, feluri):
				motiv = "link that is not a start link of an access module (-> %s)" % m.linkname
		elif nume in de_panou:
			pass
		elif nume.startswith(META_ACCES):
			if nume != PACHETE_ACCES and nume not in cu_ipk:
				motiv = "unknown file of the copy metadata"
		elif nume.startswith("var/lib/opkg/info/"):
			mm = re.match(r"^var/lib/opkg/info/(.+)\.([a-z0-9]+)$", nume)
			if not mm or mm.group(1) not in nume_pachete or mm.group(2) not in SUFIXE_INFO_OPKG:
				motiv = "opkg information of a package that is not in the copy"
		elif _e_config_modul(nume, ale_pachetelor, (), de_panou):
			pass
		elif TIPAR_SCRIPT_ACCES.match(nume):
			if TIPAR_SCRIPT_ACCES.match(nume).group(1) not in feluri and nume not in ale_pachetelor:
				motiv = "start script of a module kind this receiver does not have"
		elif programe and nume.startswith(programe):
			pass
		elif nume in ale_pachetelor:
			if nume.startswith(DOSARE_PACHET_OPRITE) or nume.startswith("var/lib/opkg/"):
				motiv = "file of a module package in a place of the image"
		else:
			motiv = "not a file of a module package"
		if motiv:
			sarite.append((nume, motiv))
		else:
			pastrate.append((nume, m, date))
	bune = []
	for p in pachete:
		if p.get("ipk") and p["ipk"] not in cu_ipk:
			sarite.append((p["ipk"], "the .ipk named in the package list is not in the copy"))
			p = dict(p, ipk=None)
		bune.append(p)
	return pastrate, bune, sarite


def _citeste_acces(cale, feluri):
	"""acces-conditionat.tar.gz for the restore: (members, packages, [(member, reason)], None), or (None, [], [], reason)
	only when the archive cannot be read at all (broken, too big)."""
	membri, motiv = _citeste_arhiva(cale, lambda _nume, _m: True)
	if membri is None:
		return None, [], [], motiv
	pastrate, pachete, sarite = _alege_acces(membri, feluri)
	return pastrate, pachete, sarite, None


# ---------------------------------------------------------------- restore

def _perechi(text):
	for rand in (text or "").splitlines():
		rand = rand.rstrip("\r")
		i = rand.find("=")
		if i < 1:
			continue
		yield rand[:i], rand[i + 1:]


def _semn_tasta(cheie, valoare):
	# Consequently, the setting content is not included. If the user changed it in the
	# meantime, the signature no longer matches at the end of reinstallation.
	return hashlib.sha256((cheie + "=" + valoare).encode("utf-8", "surrogateescape")).hexdigest()


# The TV clock uses normalized coordinates, independent of the receiver and resolution.
SETARI_CEAS_TV = ("config.usage.hds_ceas_permanent", "config.usage.hds_ceas_x", "config.usage.hds_ceas_y")


def setari_portabile(text):
	"""Preferences without board dependency, used for a manually requested move."""
	prefixe = ("config.epg.", "config.epgselection.", "config.autolanguage.",
		"config.plugins.hdsaplicatii.", "config.plugins.hdsiptv.", "config.plugins.epgimport.")
	return "".join("%s=%s\n" % (k, v) for k, v in _perechi(text)
		if k == "config.osd.language" or k in SETARI_CEAS_TV or k.startswith(prefixe))


def unire_setari(acum_text, copie_text):
	"""Settings merged as in the kit (the awk from enigma2_pre_start.sh): keys from copy, in their order, with copy
	values, except KEEP (current value, if it exists) and REMOVE and token (skipped); then current keys that were not in the
	copy (current web token remains), without REMOVE. Lines without "=" or with empty key are skipped; CR removed."""
	acum = {}
	ordine = []
	for k, v in _perechi(acum_text):
		if k not in acum:
			ordine.append(k)
		acum[k] = v
	iesire = []
	vazute = set()
	for k, v in _perechi(copie_text):
		if k in SCOT or k in vazute or k == JETON:
			continue
		if k in PASTREZ and k in acum:
			v = acum[k]
		iesire.append("%s=%s" % (k, v))
		vazute.add(k)
	for k in ordine:
		if k not in vazute and k not in SCOT:
			iesire.append("%s=%s" % (k, acum[k]))
			vazute.add(k)
	return "".join(r + "\n" for r in iesire)


class _Pregatire(object):
	"""Files written next to targets (<target>.hds-nou), verified after writing, before any move; move() puts
	them over targets (rename in the same folder), clean() deletes them all."""

	def __init__(self):
		self.de_mutat = []

	def scrie(self, tinta, date, mod):
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		nou = tinta + ".hds-nou"
		self.de_mutat.append((nou, tinta))
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(nou, mod)
		if _citeste_mic(nou, len(date) + 1) != date:
			raise IOError("scriere nepotrivita")

	def muta(self):
		n = 0
		for nou, tinta in self.de_mutat:
			os.replace(nou, tinta)
			n += 1
		self.de_mutat = []
		return n

	def curata(self):
		for nou, _tinta in self.de_mutat:
			try:
				os.remove(nou)
			except OSError:
				pass
		self.de_mutat = []


def _mod_fisier(m, implicit=0o644):
	return (m.mode & 0o755) if m is not None and m.mode else implicit


def _forma_retea(nume, date):
	if not date:
		return False
	text = date.decode("utf-8", "replace")
	if nume.endswith("interfaces"):
		return re.search(r"^iface ", text, re.M) is not None
	if nume.endswith("resolv.conf"):
		return re.search(r"^\s*nameserver\s", text, re.M) is not None
	return re.search(r"^(ctrl_interface=|\s*network=)", text, re.M) is not None


def _randuri_retea(date):
	"""What a network file says, without comments and empty rows."""
	randuri = [r.strip() for r in (date or b"").decode("utf-8", "replace").splitlines()]
	return [r for r in randuri if r and not r.startswith("#")]


def _retea_cere_repornirea(schimbate, interfete):
	"""RET2212: which of the replaced files enters only at a reboot; "" = none. schimbate = {name: (before, now)}, interfete = the
	/etc/network/interfaces now in place. resolv.conf is read at every name lookup, and the Wi-Fi file counts only when an interface
	uses it."""
	for nume in ("etc/network/interfaces", "etc/wpa_supplicant.conf"):
		inainte, acum = [_randuri_retea(d) for d in schimbate.get(nume, (b"", b""))]
		if inainte != acum and (nume.endswith("interfaces") or any("wpa" in r for r in _randuri_retea(interfete))):
			return nume
	return ""


def _rezultat_gol(motiv):
	return {"ok": False, "acest": False, "pus": [], "note": [], "repornire": "nu", "aratat": False, "motiv": motiv,
		"cand": int(time.time()), "copie": {}}


# CAN2112C (canary 0.8.2): the user's Emby and Jellyfin servers live in the IPTV folder, but they are a setting, not a channel list:
# they always come back. The rest of the folder is lists, accounts, and what is computed from them.
SETARI_IN_IPTV = ("hds_iptv/servere-media.json",)


def _fisier_iptv(rel):
	return rel not in SETARI_IN_IPTV and (rel.split("/")[0] in ("hds_iptv", "iptv.txt") or
		rel.startswith(("userbouquet.hdsiptv.", "subbouquet.hdsiptv_")) or
		rel.lower().endswith((".m3u", ".m3u8")))


# ACD2212A (24.12.2026; Eduard saw a list with 53 empty countries out of 71): without the user's Yes only IPTV accounts and lists stay in the
# copy: the image's own IPTV application and the bouquets written by IPTV players. Radio, the streams the user put in his bouquets, Legal Online
# TV and DVB-I always come back. The rule before took every row with a direct address out of every bouquet and left the titles.
BUCHETE_PLAYERE = ("hdsiptv", "bouquetmakerxtream_", "jedimakerxtream_", "jmx_", "suls_iptv_", "e2m3u2bouquet", "xstreamity", "m3uiptv", "vavoo_")
BUCHET_LEGAL = "userbouquet.legal_online_tv.tv"
# an address with an account in it: http://host/live/user/password/12.ts, http://host/user/password/12, ...?username=..&password=.., a portal's MAC.
# A camera or a server in the house (rtsp, private addresses) is the user's own, also with a password.
_ADRESA_CONT = re.compile(rb"https?://(?!(?:[^/@]*@)?(?:127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|localhost\b))[^/]+/(?:(?:live|movie|series|timeshift)/[^/]+/[^/]+/|[^/:?]+/[^/:?]+/\d+(?:\.ts)?(?::|$)|[^:]*[?&](?:username|user|login|mac|play_token)=)")


def _servicii_buchet(date):
	"""The channels of a bouquet, lower case, addresses readable; without titles and links to other bouquets."""
	for line in date.splitlines():
		if re.match(rb"#SERVICE:?\s+(?!1:(?:64|320|832|7):)\S", line):
			yield line[8:].lstrip(b" :").lower().replace(b"%3a", b":").replace(b"%2f", b"/")


def _buchet_de_player(rel, date):
	"""A whole bouquet written by an IPTV player: by its name, or only internet channels and more than half with an account in the address."""
	nume = rel.partition(".")[2].lower()
	if not rel.startswith(("userbouquet.", "subbouquet.")) or rel == BUCHET_LEGAL or nume.startswith(("favourites.", "lastscanned.", "hdsdvbi.")):
		return False
	if nume.startswith(BUCHETE_PLAYERE):
		return True
	n = cont = 0
	for ref in _servicii_buchet(date or b""):
		if b"://" not in ref:
			return False
		n += 1
		cont += _ADRESA_CONT.search(ref) is not None
	return n > 2 and cont * 2 > n


def _fara_iptv(rel, date, eliminate=()):
	"""Everything except IPTV accounts and lists, or None for a file which is one. A title left without any channel goes with its channels; in the
	list of Legal Online TV a title without channels is always a leftover (copies made after the rule of 16.12 already have them)."""
	if _fisier_iptv(rel) or rel in eliminate or (rel.endswith((".tv", ".radio")) and _buchet_de_player(rel, date)):
		return None
	if not rel.endswith((".tv", ".radio")) or not date:
		return date
	out = []
	titlu = None		# [position in out, a channel stayed, a channel left] of the title in force
	skip = False

	def incheie():
		if titlu and not titlu[1] and (titlu[2] or rel == BUCHET_LEGAL):
			del out[titlu[0]:]
	for line in date.splitlines(True):
		if line.startswith(b"#SERVICE"):
			ref = line[8:].lstrip(b" :").lower()
			if ref.startswith(b"1:64:"):
				incheie()
				# the last row of the list without Streamlink is a note, not a country
				titlu, skip = [len(out), rel == BUCHET_LEGAL and ref.startswith(b"1:64:ffff:"), False], False
			else:
				skip = b"bouquet.hdsiptv" in ref or b"://127.0.0.1:8897/tv/" in ref.replace(b"%3a", b":")
				if not skip and eliminate and b'from bouquet "' in ref:
					target = line.split(b'"', 2)[1].decode("utf-8", "surrogateescape")
					skip = target in eliminate
				if titlu:
					titlu[2 if skip else 1] = True
			if skip:
				continue
		elif skip and line.startswith(b"#DESCRIPTION"):
			continue
		out.append(line)
	incheie()
	return b"".join(out)


def _canale_ramase(intreg, date):
	"""True when channels stay in the copy (for the message); a title without channels that goes is nothing lost."""
	return date is None or sum(1 for _r in _servicii_buchet(intreg)) != sum(1 for _r in _servicii_buchet(date))


def _setare_iptv(valoare, eliminate):
	"""The last channel or bouquet watched (config.tv, config.radio) belongs to what stays in the copy."""
	v = valoare.lower().replace("%3a", ":").replace("%2f", "/")
	return "hdsiptv" in v or "://127.0.0.1:8897/tv/" in v or any(n.lower() in v for n in eliminate) or _ADRESA_CONT.search(v.encode("utf-8", "surrogateescape")) is not None


def _citeste_cerere(cale):
	# A legacy request contains only the path and never implies IPTV consent.
	path, _, option = (_citeste_mic(cale, 4096) or b"").decode("utf-8", "surrogateescape").partition("\n")
	return path.strip(), option.strip() == "IPTV"


def _indexuri_scrise(scrise):
	return [i for i in ("bouquets.tv", "bouquets.radio") if i in scrise]


def _copie_lista_inainte(E, scrise):
	"""BQI1912A (forum 588): before the copy's indexes replace the receiver's, the list now on the receiver goes into an
	import copy (hds-backup-setari-*, the same as before an import), so its bouquets can be brought back from Import with
	OK. -> (folder, copied names) or None (no index in the copy, or the copy could not be made: nothing is removed then)."""
	if not _indexuri_scrise(scrise):
		return None
	try:
		from Components import HdsImportSurse as I
		# pastrate=0: no rotation here. The files of the settings copy already wait as <target>.hds-nou, some of them in the
		# import copies it carries; deleting the oldest one now stopped the whole restore halfway (H8.2H Plus, 22.12.2026)
		folder, fisiere, eroare = I.copie_de_siguranta(E, pastrate=0)
	except Exception as e:
		_jurnal("copia listei de dinainte: %s" % e.__class__.__name__)
		return None
	if eroare or not folder:
		_jurnal("copia listei de dinainte nu s-a facut (%s); buchetele vechi raman pe disc" % eroare)
		return None
	return folder, fisiere


def _roteste_copiile_de_import(E):
	"""The rotation _copie_lista_inainte left for later: only the newest import copies stay. Never stops the restore."""
	try:
		from Components import HdsImportSurse as I
		vechi = I.copii_vechi_de_sters(E)
		for folder in vechi:
			shutil.rmtree(folder, ignore_errors=True)
		if vechi:
			_jurnal("copii vechi de import scoase: %d" % len(vechi))
	except Exception as e:
		_jurnal("rotirea copiilor de import: %s" % e.__class__.__name__)


def _scoate_buchetele_vechi(E, scrise, lista_veche, rez):
	"""BQI1912A: after the copy's list is in place, the receiver's bouquets the restored indexes no longer reach are removed
	(only those proven in the copy made by _copie_lista_inainte), so the bouquet guard does not mix them back into the
	restored list. Never stops the restore."""
	if not lista_veche:
		return
	try:
		from Components import HdsImportSurse as I
		aduse = set(r for r in scrise if "/" not in r)
		scoase = I.scoate_buchetele_vechi(E, _indexuri_scrise(scrise), lista_veche[1], aduse)
	except Exception as e:
		_jurnal("buchetele listei de dinainte: %s" % e.__class__.__name__)
		return
	if scoase:
		rez["buchete_vechi_scoase"] = scoase
		_jurnal("buchetele listei de dinainte scoase (sunt in %s): %d" % (os.path.basename(lista_veche[0]), len(scoase)))


class _DejaMutate(Exception):
	pass


def _scrie_inceputul(rad, semn):
	_scrie_atomic(os.path.join(dosar_restaurare(rad), SEMN_INCEPUT), json.dumps(semn, ensure_ascii=True).encode("ascii"), 0o600)
	_sincronizeaza()


def pune_la_loc(dosar, rad=None, motiv="cerere", porneste_modulele=None, cu_iptv=False, reluare=None):
	"""Restore copy from `dosar`, with enigma2 stopped (enigma2.sh). Order as in the kit hook: everything prepared
	and verified near targets, then channels, guard sign and settings, then network, machine-id and keys; conditional
	access modules at the end. Returns {"ok", "this", "placed", "notes", "reboot" (required / not), "copy", ...};
	the log (on standard output, in hds-restaurare.log) has only file names and numbers.
	`reluare`: {"reluari", "mutat"} of the mark, for a restore resumed at start."""
	rad = radacina(rad)
	if porneste_modulele is None:
		porneste_modulele = rad == "/"
	rez = _rezultat_gol(motiv)
	note = rez["note"]
	pus = rez["pus"]
	d = citeste_descriere(dosar)
	if d is None:
		_jurnal("copia nu are copie.txt bun, nu scriu nimic")
		note.append(Nota.N_("Copia nu are o descriere bună; nu s-a pus nimic la loc."))
		return rez
	rez["copie"] = {"nume": os.path.basename(dosar.rstrip("/\\")), "data_text": d.get("data_text") or _data_text(d["data"]),
		"versiune": d["versiune"]}
	motiv_rau = verifica_copia(dosar, d)
	if motiv_rau:
		_jurnal("copia nu e intreaga, nu scriu nimic")
		note.append(Nota.N_("Copia nu e întreagă (%s); nu s-a pus nimic la loc.", motiv_rau))
		return rez
	acest = _e_acest_receptor(d, amprenta_aici(rad), model_aici(rad))
	rez["acest"] = acest
	portabil = not acest and motiv == "cerere"
	rez["portabil"] = portabil
	try:
		profil_tester = _profil_tester_din_copie(dosar, d) if acest else None
	except (ValueError, UnicodeError):
		note.append(Nota.N_("Profilul de tester din copie nu corespunde înscrierii."))
		return rez
	if not acest:
		_jurnal("copia e de pe alt receptor: mutare portabila ceruta" if portabil else
			"copia e de pe alt receptor: numai canalele la restaurarea automata")
	arh_setari = os.path.join(dosar, ARH_SETARI)
	# Detect stream-only bouquets before writing their parents, in any archive order.
	eliminate = set()
	# what stays in the copy without the user's Yes, for the message and the log
	iptv = {"surse": 0, "liste": set(), "buchete": set()}
	def fara_date(nume):
		rel = nume.removeprefix("etc/enigma2/")
		if not _fisier_iptv(rel):
			return False
		if rel == "iptv.txt" or rel.lower().endswith((".m3u", ".m3u8")) or rel.startswith("hds_iptv/liste/"):
			iptv["liste"].add(rel)
		return rel != "hds_iptv/surse.json"
	def verifica_buchet(nume, m, date):
		if not date:
			return
		rel = nume.removeprefix("etc/enigma2/")
		if rel in ("bouquets.tv", "bouquets.radio"):
			return
		rest = _fara_iptv(rel, date)
		if rest is None or (rest != date and not re.search(rb"^#SERVICE\s+\d+:(?!64:|832:)", rest, re.M)):
			eliminate.add(rel)
	if cu_iptv:
		eroare = _parcurge(arh_setari, _permis_setari)
	else:
		eroare = _parcurge(arh_setari, _permis_setari, verifica_buchet,
			omite=lambda name: not name.endswith((".tv", ".radio")) or fara_date(name))
	if eroare:
		_jurnal("arhiva canalelor refuzata, nu scriu nimic")
		note.append(Nota.N_("Arhiva canalelor din copie nu e bună (%s); nu s-a pus nimic la loc.", eroare))
		return rez
	from Components import HdsImportCopii as copii
	filtrate = {}
	if copii.activ(rad):
		try:
			filtrate = copii.arhiva(arh_setari)
		except (OSError, ValueError, tarfile.TarError) as e:
			_jurnal("filtrul importului: %s" % type(e).__name__)
			note.append(Nota.N_("The channel list could not be filtered. Nothing was restored."))
			return rez
	meta_pluginuri = []
	if ARH_PLUGINURI in d["md5"]:
		# An archive of plugins with forbidden paths or symlinks is a sign of a broken copy or one made by someone else: nothing
		# is placed (test_copie_pluginuri_070). The copy made before a new image goes through the same read before write
		# (verifica_punerea), so there the human finds out before losing anything.
		meta_pluginuri, _date_plugin, eroare = _citeste_pluginuri(os.path.join(dosar, ARH_PLUGINURI), d["pluginuri"] or None)
		if eroare:
			_jurnal("datele pluginurilor refuzate, nu scriu nimic")
			note.append(Nota.N_("Datele pluginurilor din copie nu sunt bune (%s); nu s-a pus nimic la loc.", eroare))
			return rez
		del _date_plugin
	retea = None
	if acest and ARH_RETEA in d["md5"]:
		retea, eroare = _citeste_arhiva(os.path.join(dosar, ARH_RETEA), _permis_retea, MAX_RETEA * 4)
		if retea is None:
			_jurnal("arhiva retelei refuzata, nu scriu nimic")
			note.append(Nota.N_("Arhiva rețelei din copie nu e bună (%s); nu s-a pus nimic la loc.", eroare))
			return rez
	acces = None
	pachete = []
	if (acest or portabil) and ARH_ACCES in d["md5"]:
		# FAE1612S: a member that is not part of the modules is left out on its own, never the whole module copy
		acces, pachete, sarite_acces, eroare = _citeste_acces(os.path.join(dosar, ARH_ACCES), feluri_acces(rad))
		if acces is None:
			_jurnal("copia modulelor de acces conditionat refuzata (%s); restul se pune" % eroare)
			note.append(Nota.N_("Copia modulelor de acces condiționat nu e bună (%s); nu s-a pus la loc.", eroare))
		elif sarite_acces:
			_jurnal("copia modulelor de acces conditionat: %d fisiere lasate deoparte, restul se pune" % len(sarite_acces))
			for nume_sarit, motiv_sarit in sarite_acces[:100]:
				_jurnal("  lasat deoparte %s: %s" % (nume_sarit, motiv_sarit))
	chei_module = None
	if acest and ARH_CHEI_MODULE in d["md5"]:
		chei_module, eroare = _citeste_arhiva(os.path.join(dosar, ARH_CHEI_MODULE), _permis_chei_module)
		if chei_module is None:
			_jurnal("copia cheilor modulelor refuzata (%s); restul se pune" % eroare)
			note.append(Nota.N_("Copia modulelor de acces condiționat nu e bună (%s); nu s-a pus la loc.", eroare))
	sistem = None
	sistem_refuzat = False
	if acest and FIS_SISTEM in d["md5"]:
		sistem, eroare = _sistem_din_copie(dosar)
		if sistem is None:
			sistem_refuzat = True
			_jurnal("sistem.json refuzat (%s); restul se pune" % eroare)
	parola_locala = None
	if acest and FIS_PAROLA in d["md5"]:
		try:
			parola_locala = _parola_locala_din_copie(dosar)
		except (ValueError, UnicodeError):
			_jurnal("parola locala din copie nu are o forma buna; nu scriu nimic")
			note.append(Nota.N_("Parola din copia setărilor nu e întreagă; nu s-a pus nimic la loc."))
			return rez
	E = _c(rad, "etc/enigma2")
	S = os.path.join(E, "settings")
	canale = _Pregatire()     # etc/enigma2 and settings snapshot
	rest = _Pregatire()       # network, machine-id, keys: moved after settings
	profil = _Pregatire()     # profile key must arrive before id
	stare_canale = {"n": 0, "settings": None}
	retea_puse = {}           # name: (what the image had, what comes from the copy)
	masina = False
	chei_noi = 0
	gazda_puse = 0
	ciplus_puse = 0
	ghid_puse = cron_puse = 0
	nou_settings = None
	sistem_puse = []
	# what was not restored, for the log summary: etc/tuxbox (like the kit, image ones remain), signs, receiver
	# files on another receiver
	nepus = {"tuxbox": 0, "semne": 0, "proprii": 0}
	chei_spuse = []
	# The mark reaches the disk before settings or any move.
	try:
		os.makedirs(dosar_restaurare(rad), exist_ok=True)
		marcaj = dict({"copie": os.path.abspath(dosar), "descriere": _md5(os.path.join(dosar, DESCRIERE)),
			"motiv": rez["motiv"], "cu_iptv": cu_iptv, "reluari": 0}, **(reluare or {}))
		_scrie_inceputul(rad, marcaj)
	except OSError:
		note.append(Nota.N_("Restaurarea nu a putut începe. Se reia la pornirea următoare."))
		rez["reincearca"] = True
		return rez

	def pune_membru(nume, m, date):
		rel_filtru = nume.removeprefix("etc/enigma2/")
		if rel_filtru in filtrate:
			date = filtrate[rel_filtru]
			if date is None:
				return
		if not cu_iptv and nume.startswith("etc/enigma2/"):
			if m.isdir():
				if rel_filtru.split("/")[0] == "hds_iptv":
					return
			else:
				if rel_filtru == "hds_iptv/surse.json":
					try:
						iptv["surse"] = sum(1 for s in json.loads(date.decode("utf-8"))["surse"] if s.get("fel") != "demo")
					except (ValueError, KeyError, TypeError, AttributeError):
						iptv["surse"] = 1
				intreg, date = date, _fara_iptv(rel_filtru, date, eliminate)
				if rel_filtru.startswith("userbouquet.") and not _fisier_iptv(rel_filtru) and date != intreg and _canale_ramase(intreg, date):
					iptv["buchete"].add(rel_filtru)
				if date is None:
					return
		if m.isdir():
			if nume.startswith("etc/enigma2/") and not _exclus_setari(nume[len("etc/enigma2/"):]):
				if not _fara_legaturi(rad, nume):
					raise IOError("legatura in tinta")
				tinta = _c(rad, nume)
				os.makedirs(tinta, exist_ok=True)
				os.chmod(tinta, 0o700 if nume == "etc/enigma2/hds_iptv" or nume.startswith("etc/enigma2/hds_iptv/")
					else _mod_fisier(m, 0o755))
			return
		if nume.startswith("etc/tuxbox/"):
			nepus["tuxbox"] += 1
			return
		if not nume.startswith("etc/enigma2/"):
			return
		rel = nume[len("etc/enigma2/"):]
		if nume == SETTINGS_COPIE:
			stare_canale["settings"] = date.decode("utf-8", "surrogateescape")
			return
		if _exclus_setari(rel) or rel.split("/")[-1] in FISIERE_NEPUSE:
			nepus["semne"] += 1
			return
		if not acest and (rel in FISIERE_PROPRII or rel in CHEI_SERVICII or semn_alegere_modul(rel)):
			nepus["proprii"] += 1
			if rel in CHEI_SERVICII and not chei_spuse:
				chei_spuse.append(rel)
				note.append(Nota.N_("Cheile serviciilor (traducere, subtitrări din vorbire, voce) sunt legate de receptorul "
					"de pe care e copia și nu trec pe acesta. Pune-le din nou în Meniu › Setări › Sunet și subtitrări."))
			return
		if rel == "lamedb" and not date.startswith(ANTET_LAMEDB.encode("ascii")):
			note.append(Nota.N_("Lista de canale din copie nu are forma obișnuită; a rămas cea de acum."))
			return
		tinta = os.path.join(E, *rel.split("/"))
		if os.path.islink(tinta) or os.path.isdir(tinta):
			return
		if rel.startswith("hds_iptv/"):
			if not _fara_legaturi(rad, nume):
				raise IOError("legatura in tinta")
			os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
			os.chmod(_c(rad, "etc/enigma2/hds_iptv"), 0o700)
		canale.scrie(tinta, date, 0o600 if rel.startswith("hds_iptv/") else _mod_fisier(m))
		stare_canale["n"] += 1
		scrise_canale.add(rel)

	scrise_canale = set()
	try:
		os.makedirs(E, exist_ok=True)
		# 1. files from etc/enigma2, next to targets (second pass through archive, member by member)
		eroare = _parcurge(arh_setari, _permis_setari, pune_membru, omite=None if cu_iptv else fara_date)
		if eroare:
			raise IOError(eroare)
		# 2. merged settings (on this receiver only), with snapshot of current ones for crash guard
		settings_copie = stare_canale["settings"]
		if (acest or portabil) and settings_copie is not None:
			if not cu_iptv:
				settings_copie = "".join("%s=%s\n" % (k, v) for k, v in _perechi(settings_copie)
					if not k.startswith(("config.plugins.hdsiptv.", "config.plugins.hds_iptv."))
					and not (k.startswith(("config.tv.", "config.radio.")) and _setare_iptv(v, eliminate)))
			if portabil:
				settings_copie = setari_portabile(settings_copie)
			acum_text = _text_settings_de_pe_disc(rad)
			if acest and profil_tester is None:
				settings_copie = _setari_fara_cheie_profil(rad, acum_text, settings_copie)
			unit = unire_setari(acum_text, settings_copie)
			if profil_tester is not None:
				if dict(_perechi(unit)).get(ID_PROFIL_TESTER) != profil_tester["id"]:
					raise ValueError("profile restore identity")
				if not _fara_legaturi(rad, CHEIE_PROFIL_TESTER) or not _fara_legaturi(rad, CHEIE_PROFIL_TESTER + ".hds-nou"):
					raise IOError("profile key target")
				tinta = _c(rad, CHEIE_PROFIL_TESTER)
				os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
				os.chmod(os.path.dirname(tinta), 0o700)
				profil.scrie(tinta, profil_tester["cheie"].encode("ascii"), 0o600)
			asteptate = len(set(k for k, _v in _perechi(settings_copie) if k not in SCOT and k != JETON))
			nn = unit.count("\n")
			if nn < asteptate:
				raise IOError("unire prea scurta")
			nou_settings = unit.encode("utf-8", "surrogateescape")
			_jurnal("chei: in copie %d, dupa unire %d" % (asteptate, nn))
			_jurnal_setari(settings_copie, acum_text)
			if acum_text is not None and not os.path.exists(os.path.join(E, ".hds-setari-din-copie")):
				canale.scrie(os.path.join(E, "settings.inainte-de-copie"), _citeste_mic(S, 8 * 1024 * 1024), 0o600)
		# 3. network: one identical to the one in the image or a symlink in the image is not touched; the one in the image kept
		# once as <name>.from-image
		for nume, m, date in retea or []:
			if m.isdir():
				continue
			if nume == "etc/resolv.conf":
				curat = curata_resolv(date.decode("utf-8", "replace"))
				if curat is None:
					_jurnal("reteaua: resolv.conf fara nameserver real, ramane cel al imaginii")
					continue
				date = curat.encode("utf-8")
			if not _forma_retea(nume, date):
				raise IOError("forma retelei")
			tinta = _c(rad, nume)
			if os.path.islink(tinta):
				_jurnal("reteaua: %s e o legatura in imagine, nu il schimb" % nume)
				continue
			if os.path.isfile(tinta) and _citeste_mic(tinta, MAX_RETEA) == date:
				_jurnal("reteaua: %s e la fel ca in copie" % nume)
				continue
			if os.path.isfile(tinta) and not os.path.exists(tinta + ".din-imagine"):
				shutil.copy2(tinta, tinta + ".din-imagine")
				if _citeste_mic(tinta, MAX_RETEA) != _citeste_mic(tinta + ".din-imagine", MAX_RETEA):
					raise IOError("copia din imagine")
			retea_puse[nume] = (_citeste_mic(tinta, MAX_RETEA) if os.path.isfile(tinta) else b"", date)
			rest.scrie(tinta, date, 0o600 if nume.endswith("wpa_supplicant.conf") else 0o644)
		# 4. machine-id and SSH keys (on this receiver only)
		if acest and FIS_MASINA in d["md5"]:
			mid = _citeste_mic(os.path.join(dosar, FIS_MASINA), 64)
			tinta = _c(rad, "etc/machine-id")
			if mid and re.match(rb"^[0-9a-f]{32}\n$", mid) and _citeste_mic(tinta, 64) != mid:
				# permissions of the one made by the image (0644 on receiver), 0444 if missing
				try:
					mod = stat.S_IMODE(os.stat(tinta).st_mode)
				except OSError:
					mod = 0o444
				rest.scrie(tinta, mid, mod)
				masina = True
		if acest and FIS_CHEI in d["md5"]:
			chei = _citeste_mic(os.path.join(dosar, FIS_CHEI), MAX_CHEI + 1)
			if chei and len(chei) <= MAX_CHEI and chei_bune(chei):
				tinta = _c(rad, "home/root/.ssh/authorized_keys")
				vechi = [r for r in (_citeste_mic(tinta, MAX_CHEI) or b"").decode("ascii", "replace").splitlines() if r.strip()]
				noi = [r for r in chei.decode("ascii").splitlines() if r.strip() and not r.startswith("#") and r not in vechi]
				if noi:
					ssh = os.path.dirname(tinta)
					if not os.path.isdir(ssh):
						os.makedirs(ssh)
					os.chmod(ssh, 0o700)
					rest.scrie(tinta, "".join(r + "\n" for r in vechi + noi).encode("ascii"), 0o600)
					chei_noi = len(noi)
			else:
				note.append(Nota.N_("Cheile SSH din copie nu au forma obișnuită; nu s-au pus la loc."))
		# SSH host keys: a bad archive does not stop the rest (image's fresh keys remain)
		if acest and ARH_CHEI_GAZDA in d["md5"]:
			gazda, eroare = _citeste_arhiva(os.path.join(dosar, ARH_CHEI_GAZDA), _permis_chei_gazda,
				8 * MAX_CHEIE_GAZDA)
			if gazda is None:
				_jurnal("cheile gazdei SSH din copie nu se pot citi; raman cele ale imaginii")
				note.append(Nota.N_("Cheile SSH din copie nu au forma obișnuită; nu s-au pus la loc."))
			else:
				for nume, _m, date in gazda:
					tinta = _c(rad, nume)
					if not date or len(date) > MAX_CHEIE_GAZDA or os.path.islink(tinta):
						continue
					if _citeste_mic(tinta, MAX_CHEIE_GAZDA + 1) != date:
						rest.scrie(tinta, date, 0o600)
						gazda_puse += 1
					copie_rsa = _c(rad, COPIE_RSA_GAZDA)
					if nume == CHEI_GAZDA[0] and os.path.isfile(copie_rsa) and not os.path.islink(copie_rsa) 							and _citeste_mic(copie_rsa, MAX_CHEIE_GAZDA + 1) != date:
						rest.scrie(copie_rsa, date, 0o600)
		# CI+ certificates: only those missing now (those added by the user after new image remain); a bad archive does not
		# stop the rest
		if acest and ARH_CIPLUS in d["md5"]:
			ciplus, eroare = _citeste_arhiva(os.path.join(dosar, ARH_CIPLUS), _permis_ciplus, 8 * MAX_FISIER_CIPLUS)
			if ciplus is None:
				_jurnal("certificatele CI+ din copie nu se pot citi; nu le pun la loc")
				note.append(Nota.N_("Certificatele CI+ din copie nu au forma obișnuită; nu s-au pus la loc."))
			else:
				for nume, _m, date in ciplus:
					tinta = _c(rad, nume)
					if not date or len(date) > MAX_FISIER_CIPLUS or os.path.lexists(tinta):
						continue
					rest.scrie(tinta, date, 0o600)
					ciplus_puse += 1
		# guide sources go with the channels, on another receiver too (AS1409: only the tick had moved)
		if (acest or portabil) and ARH_GHID in d["md5"]:
			ghid, eroare = _citeste_arhiva(os.path.join(dosar, ARH_GHID), _permis_ghid, MAX_GHID + MAX_CRON)
			if ghid is None:
				_jurnal("sursele ghidului din copie nu se pot citi; restul se pune")
				note.append(Nota.N_("Sursele ghidului TV din copie nu s-au putut citi; restul s-a pus la loc."))
			else:
				ghid_puse, cron_puse = _pregateste_ghid(rad, ghid, acest, rest)
		# 5. user settings outside /etc/enigma2 (on this receiver only; package sources after move, by
		# writing HdsPachete)
		if parola_locala is not None:
			_pregateste_parola_locala(rad, parola_locala, rest)
			sistem_puse.append("parola")
		elif sistem and "ssh_fara_parola" in sistem and not regula_ssh_aleasa(d.get("versiune"), sistem["ssh_fara_parola"]):
			_jurnal("SSH: regula 'Fara parola in reteaua locala' oprita in copia %s, mai veche decat %s (nealeasa sigur de "
				"om): ramane cea a imaginii" % (d.get("versiune") or "?", ".".join(str(x) for x in VERSIUNE_FARA_PAROLA_PORNITA)))
		elif sistem and "ssh_fara_parola" in sistem:
			ssh = _modul_imagine("Components.HdsAccesSsh")
			tinta = _c(rad, FIS_REGULA_SSH)
			if ssh is not None and not os.path.islink(tinta):
				date = ssh.textRegula(sistem["ssh_fara_parola"]).encode("utf-8")
				vechi = _citeste_mic(tinta, 64 * 1024)
				# no PAM file asks for password: same as disabled rule
				if vechi != date and not (vechi is None and not sistem["ssh_fara_parola"]):
					rest.scrie(tinta, date, 0o644)
					sistem_puse.append("ssh")
		if parola_locala is None and sistem and "ftp_fara_parola" in sistem:
			P = _modul_imagine("Components.HdsParolaLocala")
			tinta = _c(rad, FIS_REGULA_FTP)
			if P is not None and not os.path.islink(tinta):
				date = P.textRegula(sistem["ftp_fara_parola"], "FTP").encode("utf-8")
				if _citeste_mic(tinta, 64 * 1024) != date:
					rest.scrie(tinta, date, 0o644)
					sistem_puse.append("ftp")
		if sistem and "poarta_implicita" in sistem:
			tinta = _c(rad, FIS_POARTA)
			date = sistem["poarta_implicita"].encode("ascii")
			if not os.path.islink(tinta) and _citeste_mic(tinta, 64) != date:
				rest.scrie(tinta, date, 0o644)
				sistem_puse.append("poarta")
	except Exception as eroare:
		canale.curata()
		rest.curata()
		profil.curata()
		_jurnal("pregatirea a cazut (%s), nu scriu nimic" % eroare.__class__.__name__)
		note.append(Nota.N_("Copia nu s-a putut pregăti pe receptor (memoria plină sau copia stricată); nu s-a pus nimic "
			"la loc."))
		return rez
	try:
		if marcaj.get("mutat"):
			raise _DejaMutate()
		# BQI1912A: a copy of the list now on the receiver, before the copy's list replaces it (it stays a source in Import)
		lista_veche = _copie_lista_inainte(E, scrise_canale)
		# channels (and snapshot), then DAB+ signs of passes only once
		canale.muta()
		_jurnal("lista de canale si fisierele din etc/enigma2 scoase din copie: %d" % stare_canale["n"])
		_scoate_buchetele_vechi(E, scrise_canale, lista_veche, rez)
		if lista_veche:
			_roteste_copiile_de_import(E)
		if scrise_canale:
			# BQI1912A: a copy from another image (OpenATV) can carry Latin-1 rows; enigma2 is stopped, it reads them converted
			try:
				from Components import HdsReparaBuchete
				utf8 = HdsReparaBuchete.liste_in_utf8(E)
			except ImportError:
				utf8 = []
			if utf8:
				rez["utf8"] = utf8
				_jurnal("liste aduse in UTF-8: %d" % len(utf8))
		if stare_canale["n"]:
			pus.append("canale")
		for s in SEMNE_O_DATA:
			cale = os.path.join(E, *s.split("/"))
			if os.path.exists(cale):
				os.remove(cale)
				_jurnal("DAB+: semnul %s scos; trecerea lui se face din nou la pornirea care urmeaza, si peste buchetele "
					"copiei" % s)
		if nou_settings is not None:
			# Enigma2 is stopped; durable intent resumes the pair after an interruption.
			profil.muta()
			_sincronizeaza()
			# guard sign before settings: a power outage between them does not leave merged settings without guard
			A = _uptime()
			B = _boot_id(rad)
			semn = os.path.join(E, ".hds-setari-din-copie")
			_scrie_atomic(semn, ("%d\n%s\n" % (A, B) if B else "%d\n" % A).encode("ascii"), 0o644)
			if (_citeste_mic(semn, 64) or b"").split(b"\n", 1)[0] != str(A).encode("ascii"):
				raise IOError("semnul garzii")
			_sincronizeaza()
			_scrie_atomic(S, nou_settings, 0o644)
			pus.append("setari")
			# The action inventory is available only after the interface starts.
			taste = [_semn_tasta(k, v.strip()) for k, v in _perechi(settings_copie)
				if (k.startswith("config.misc.ButtonSetup.") and "Plugins/" in v)
				or (k.startswith("config.hds_buttons.") and v.strip().startswith("plugin:"))]
			if taste:
				rez["taste_de_verificat"] = taste[:256]
			_jurnal("setarile puse")
		rest.muta()
		if parola_locala is not None:
			for nume in (("eroare",) if parola_locala["pusa"] else ("parola", "hash")):
				cale = _c(rad, DOSAR_PAROLA + "/" + nume)
				if os.path.isfile(cale) and not os.path.islink(cale):
					os.remove(cale)
			from Components import HdsParolaLocala
			HdsParolaLocala.uitaAlegerea()
			_jurnal("parola din reteaua de acasa si bifele puse la loc")
		if retea_puse:
			pus.append("retea")
			difera = _retea_cere_repornirea(retea_puse, _citeste_mic(_c(rad, "etc/network/interfaces"), MAX_RETEA))
			if difera:
				rez["repornire"] = "ceruta"
				_jurnal("reteaua: %d fisiere puse la loc; adresa din copie vine la repornirea receptorului (difera %s; nimic "
					"repornit acum)" % (len(retea_puse), difera))
			else:
				_jurnal("reteaua: puse la loc %s; legatura e aceeasi, fara repornire" % ", ".join(sorted(retea_puse)))
		if masina:
			pus.append("masina")
			_jurnal("machine-id pus la loc")
		if chei_noi:
			pus.append("chei")
			_jurnal("cheile SSH: %d puse la loc" % chei_noi)
		if gazda_puse:
			if "chei" not in pus:
				pus.append("chei")
			_jurnal("cheile gazdei SSH: %d puse la loc (acelasi receptor)" % gazda_puse)
			if _reporneste_ssh(rad):
				_jurnal("SSH: dropbear repornit cu cheile din copie")
		if ciplus_puse:
			try:
				os.chmod(_c(rad, DOSAR_CIPLUS), 0o700)
			except OSError:
				pass
			pus.append("ciplus")
			_jurnal("certificatele CI+: %d puse la loc in /etc/ciplus (acelasi receptor)" % ciplus_puse)
		if ghid_puse:
			pus.append("ghid")
			_jurnal("sursele ghidului: %d fisiere puse la loc in /etc/epgimport" % ghid_puse)
		if cron_puse:
			pus.append("cron")
			_jurnal("sarcinile periodice: %d randuri puse la loc" % cron_puse)
			try:
				from Components import HdsCron
				HdsCron._notifica(os.path.dirname(_c(rad, FIS_CRON)))
			except (ImportError, OSError) as eroare:
				_jurnal("cron: %s; tabelul se citeste la pornire" % eroare.__class__.__name__)
		if "ssh" in sistem_puse:
			_jurnal("SSH: regula 'Fara parola in reteaua locala' pusa la loc: %s" % ("PORNITA (din reteaua de acasa se intra "
				"ca root fara parola)" if sistem["ssh_fara_parola"] else "oprita"))
		if "ftp" in sistem_puse:
			_jurnal("FTP: regula parolei din reteaua de acasa pusa la loc")
		if "poarta" in sistem_puse:
			_jurnal("reteaua: interfata implicita pusa la loc (/etc/default_gw)")
		if sistem and sistem.get("surse_pachete"):
			# merged with current ones: a source added after copy remains (forum 1267)
			try:
				rez_surse = pune_surse_pachete(rad, [tuple(s) for s in sistem["surse_pachete"]])
			except Exception as eroare:
				rez_surse = None
				_jurnal("sursele de pachete adaugate de om: %s" % eroare.__class__.__name__)
			if rez_surse is None:
				_jurnal("sursele de pachete nu s-au scris")
			else:
				if rez_surse[0]:
					sistem_puse.append("surse")
				_jurnal("sursele de pachete adaugate de om: %d puse la loc, %d sarite (numele sau adresa exista deja, "
					"sau e un feed pus de imagine)" % rez_surse)
		if sistem and sistem.get("surse_alte"):
			try:
				fisiere_surse, surse_puse, surse_sarite = pune_surse_alte(rad, sistem["surse_alte"])
				if surse_puse and "surse" not in sistem_puse:
					sistem_puse.append("surse")
				_jurnal("sursele de pachete puse altfel de om: %d surse puse la loc in %d fisiere, %d sarite (fisierul, "
					"numele sau adresa exista deja)" % (surse_puse, fisiere_surse, surse_sarite))
			except Exception as eroare:
				_jurnal("sursele de pachete puse altfel de om nu s-au scris (%s)" % eroare.__class__.__name__)
		if sistem_puse:
			pus.append("sistem")
		try:
			_scrie_inceputul(rad, dict(marcaj, mutat=True))
		except OSError:
			_jurnal("memoria e plina: restaurarea nu se mai reia")
			rez["fara_reluare"] = True
	except _DejaMutate:
		for p in (canale, rest, profil):
			p.curata()
		_jurnal("canalele si setarile sunt puse de la o pornire dinainte; raman cum sunt acum")
	except Exception as eroare:
		canale.curata()
		rest.curata()
		_jurnal("mutarea s-a oprit (%s)" % eroare.__class__.__name__)
		profil.curata()
		note.append(Nota.N_("Punerea la loc s-a întrerupt. Se reia la pornirea următoare."))
		return rez
	if (acest or portabil) and stare_canale["settings"] is not None:
		try:
			from Components import HdsLimbaRestaurare
			date_limba = dict((sistem or {}).get("limba") or
				HdsLimbaRestaurare.stare(rad, stare_canale["settings"]))
			date_limba["limba"] = HdsLimbaRestaurare._limba(rad, stare_canale["settings"])
			HdsLimbaRestaurare.pregateste(rad, date_limba)
		except Exception as eroare:
			# language can also be chosen from menu: a failed preparation no longer stops modules and plugins
			# (before, restoration remained unfinished and resumed at every boot)
			_jurnal("pregatirea limbii: %s; restul merge mai departe" % eroare.__class__.__name__)
	# conditional access modules, at the end (opkg can take time); from another image base only configurations and
	# symlinks, packages enter the reinstallation queue
	baza_alta = portabil or alta_baza(d, rad)
	if baza_alta:
		_jurnal("copia e de pe alta baza a imaginii (%s, acum %s): binarele ei nu se copiaza, pachetele se pun din nou "
			"din feeduri" % (d.get("versiune") or "?", versiune_imagine(rad)[1] or "?"))
	# module is started after its keys (key-modules.tar.gz), so it reads them from the first boot
	if acces:
		try:
			n, motive = _pune_acces(rad, acces, pachete, False, baza_alta)
			if n:
				pus.append("acces")
				_jurnal("modulele de acces conditionat: %d fisiere puse la loc" % n)
			note.extend(motive)
		except Exception as eroare:
			_jurnal("modulele de acces conditionat: %s" % eroare.__class__.__name__)
			note.append(Nota.N_("Modulele de acces condiționat nu s-au putut pune la loc."))
			return rez
	if chei_module:
		try:
			n, sarite = _pune_chei_module(rad, chei_module)
			if n and "acces" not in pus:
				pus.append("acces")
			_jurnal("cheile modulelor (/usr/keys, /var/keys): %d fisiere puse la loc, %d sarite" % (n, sarite))
		except Exception as eroare:
			_jurnal("cheile modulelor nu s-au pus la loc (%s); restul merge mai departe" % eroare.__class__.__name__)
	if acces and porneste_modulele and not baza_alta:
		_porneste_modulul(rad)
	# Unencrypted data and plugin accounts follow the stick.
	if d.get("pluginuri") and (acest or any(p["fisiere"] for p in meta_pluginuri)):
		try:
			pregateste_pluginuri(dosar, rad, baza_alta)
			n = _reinstalare().adauga(rad, [(p, "plugin") for p in d["pluginuri"]])
			pus.append("pluginuri")
			_jurnal("pluginurile din copie: %d, in coada reinstalarii: %d" % (len(d["pluginuri"]), n))
		except Exception as eroare:
			_jurnal("coada pluginurilor: %s" % eroare.__class__.__name__)
			note.append(Nota.N_("Pluginurile nu au putut fi pregătite. Se reia la pornirea următoare."))
			return rez
	if d.get('pluginuri_exacte') is not None:
		if acest:
			_reinstalare().adauga_exacta(rad, d['pluginuri_exacte'])
		else:
			# AS1409: a copy from another receiver only adds; it says nothing about what the person installed on this one
			_reinstalare().adauga(rad, [(p, "plugin") for p in d['pluginuri_exacte']])
			_jurnal("selectia exacta e a altui receptor: extensiile de aici raman")
	try:
		nota = _reinstalare().nota_coada(rad)
		if nota:
			note.insert(0, nota)
	except Exception:
		pass
	if iptv["surse"] or iptv["liste"] or iptv["buchete"]:
		# the rule stays (IPTV only with the user's Yes), but it is said: on the canary the servers and lists vanished in silence
		_jurnal("IPTV: %d conturi si liste, %d fisiere cu canale si canalele din %d buchete au ramas in copie, NU s-au pus; se pun din "
			"Meniu > Setari > Software & Firmware > Copia setarilor > Pune la loc, cu Da la intrebarea despre IPTV"
			% (iptv["surse"], len(iptv["liste"]), len(iptv["buchete"])))
		rez["iptv_in_copie"] = True
		nota = Nota.N_("Listele și conturile IPTV din copie nu s-au pus la loc. Le pui din %s > %s > %s > %s: alegi copia, apeși "
			"„Pune la loc” și răspunzi Da la întrebarea despre IPTV.", Nota.N_("Menu"), Nota.N_("Settings"),
			Nota.N_("Software & Firmware"), Nota.N_("Copia setărilor"))
		# Always, also after a No from the menu (the coordinator, 24.12.2026: nothing is left out in silence). Second place: the window shows
		# only the first three, and the reinstallation queue stays above.
		note.insert(min(1, len(note)), nota)
	_sincronizeaza()
	rez["ok"] = bool(pus)
	rez["incheiata"] = True
	try:
		from Components import HdsBluetoothRestaurare
		HdsBluetoothRestaurare.importa(rad or "/", fortat=True)
	except ImportError:
		pass
	_jurnal("randuri lamedb: %d; chei settings: %d" % (_numara_randuri(os.path.join(E, "lamedb")), _numara_chei(S)))
	try:
		if acest:
			_jurnal_criptate(rad)
		rez["nepus"] = _jurnal_rezumat(pus, nepus, acest, d, stare_canale["settings"], acces, sistem_refuzat, portabil)
	except Exception as eroare:
		_jurnal("rezumatul: %s" % eroare.__class__.__name__)
	return rez


def _curat_jurnal(valoare):
	"""A setting value that is not secret (a service code, a list of codes), without strange signs, for the log."""
	return re.sub(r"[^A-Za-z0-9,_.-]", "", valoare or "")[:80]


def _jurnal_setari(copie_text, acum_text):
	"""In log: service and translation reserves from copy settings (missing = remains factory value of current image),
	which SETARI_FIXE have a line in the copy and what I KEEP remains from current settings. Only codes and names."""
	valori = dict(_perechi(copie_text))
	serviciu = valori.get("config.hds_traducere.serviciu")
	if serviciu is None:
		T = _modul_imagine("Components.HdsTraducereSubtitrari")
		_jurnal("traducerea: serviciul nu e in copie, ramane cel din fabrica al imaginii (%s)"
			% _curat_jurnal(getattr(T, "SERVICIU_IMPLICIT", "?")))
	else:
		_jurnal("traducerea: serviciul din copie: %s" % _curat_jurnal(serviciu))
	if "config.hds_traducere.rezerve" in valori:
		_jurnal("traducerea: rezervele din copie: %s" % (_curat_jurnal(valori["config.hds_traducere.rezerve"]) or "niciuna"))
	lipsa = [c for c, _m in SETARI_FIXE if c not in valori]
	_jurnal("setarile scrise mereu: %d din %d in copie%s" % (len(SETARI_FIXE) - len(lipsa), len(SETARI_FIXE),
		(" (fara rand, raman cele din fabrica ale imaginii: %s)" % ", ".join(lipsa)) if lipsa else ""))
	acum = dict(_perechi(acum_text))
	pastrate = [k for k in PASTREZ if k in acum]
	if pastrate:
		_jurnal("din setarile de acum raman: %s" % ", ".join(pastrate))


def _jurnal_criptate(rad):
	"""In log: if files encrypted with receiver identity can be read now, after machine-id restored:
	translation keys (envelope version and services that have a key) and subtitle accounts (how many
	fields). Never a value or identity."""
	retea = _c(rad, "sys/class/net")
	cale = _c(rad, "etc/enigma2/hdsatelit/traducere-chei.bin")
	if not os.path.isfile(cale):
		_jurnal("cheile de traducere: nu sunt pe receptor")
	else:
		T = _modul_imagine("Components.HdsTraducereSubtitrari")
		if T is not None:
			chei = T.Chei(cale=cale, identitate=T.identitateAparat(retea, _c(rad, "sys/bus/mmc/devices")),
				identitate_veche=T.identitateVeche(retea, _c(rad, "etc/machine-id")))
			v = T.versiunePlic(_citeste_mic(cale, 64 * 1024) or b"")
			plic = ("plicul v%d" % v) if v else "fisierul nu e un plic al cheilor"
			servicii = sorted(chei.citeste())
			if servicii:
				_jurnal("cheile de traducere: se citesc pe acest receptor (%s); au cheie: %s" % (plic, ", ".join(servicii)))
			else:
				_jurnal("cheile de traducere: NU se citesc pe acest receptor (%s): la pornire se pun deoparte si trebuie "
					"puse din nou" % plic)
	cale = _c(rad, "etc/enigma2/hdsatelit/subtitrari-conturi.bin")
	if os.path.isfile(cale):
		K = _modul_imagine("Components.HdsSubtitrariInternet.conturi")
		if K is not None:
			campuri = K.Conturi(cale=cale, identitate=K.identitateAparat(retea, _c(rad, "etc/machine-id"))).citeste()
			_jurnal("conturile subtitrarilor: %s" % ("se citesc (%d campuri)" % len(campuri) if campuri
				else "NU se citesc pe acest receptor"))
	cale = _c(rad, "etc/enigma2/hdsatelit/retea-parole.bin")
	if os.path.isfile(cale):
		S = _modul_imagine("Components.HdsStocareRetea")
		T = _modul_imagine("Components.HdsTraducereSubtitrari")
		if S is not None and T is not None:
			ident = T.identitateAparat(retea, _c(rad, "sys/bus/mmc/devices"))
			n = len(S.Parole(cale=cale, identitate=(S.ETICHETA_PAROLE + ident) if ident else "").citeste())
			_jurnal("parolele locurilor din retea: %s" % ("se citesc (%d)" % n if n else "NU se citesc pe acest receptor: "
				"se scriu din nou la Locuri din retea"))


def _jurnal_rezumat(pus, nepus, acest, d, settings_copie, acces, sistem_refuzat, portabil=False):
	"""Restoration summary in log: what was restored and what not, with reason. Returns codes of non-restored items (rezultat.json:
	name only)."""
	_jurnal("pus la loc: %s" % (", ".join(pus) or "nimic"))
	coduri = []
	randuri = []
	if nepus["tuxbox"]:
		coduri.append("tuxbox")
		randuri.append("etc/tuxbox: %d fisiere xml in copie, raman cele din imagine (ca trusa)" % nepus["tuxbox"])
	if nepus["semne"]:
		coduri.append("semne")
		randuri.append("%d semne ale imaginii vechi (porniri, probe, opriri automate)" % nepus["semne"])
	if not acest:
		coduri.append("alt-receptor")
		if portabil:
			randuri.append("mutare portabila: raman reteaua, identitatea, setarile hardware si cheile legate de receptor")
		else:
			randuri.append("copia e de pe alt receptor: setarile, reteaua, machine-id, cheile SSH, sistem.json, modulele de "
				"acces conditionat si %d fisiere ale receptorului" % nepus["proprii"])
	scoase = [k for k in SCOT if k in dict(_perechi(settings_copie))]
	if acest and scoase:
		coduri.append("setari-scoase")
		randuri.append("din setari: %s" % ", ".join(scoase))
	if acest and ARH_ACCES in d["md5"] and not acces:
		coduri.append("acces")
		randuri.append("modulele de acces conditionat (copia lor refuzata)")
	if sistem_refuzat:
		coduri.append("sistem")
		randuri.append("sistem.json (refuzat)")
	_jurnal("nepus: %s" % ("; ".join(randuri) or "nimic"))
	return coduri


def _numara_randuri(cale):
	date = _citeste_mic(cale, 64 * 1024 * 1024)
	return date.count(b"\n") if date else 0


def _numara_chei(cale):
	date = _citeste_mic(cale, 8 * 1024 * 1024)
	return sum(1 for r in (date or b"").splitlines() if b"=" in r)


def _pune_acces(rad, membri, pachete, porneste_modulele, baza_alta=False):
	"""Restore conditional access modules. Returns (number of files placed, notes for screen). baza_alta:
	the copy is from another image base; then only module configurations are placed (byte by byte, without being
	read) and startup symlinks, and package names enter the reinstallation queue (Components/HdsReinstalare.py);
	neither the old .ipk, nor its programs, scripts, or opkg information are placed."""
	if baza_alta:
		return _pune_acces_alta_baza(rad, membri, pachete)
	panouri = _panouri_arhiva(membri)
	de_panou = set(n for p in panouri for n in _fisiere_panou(p))
	for name in de_panou:
		if os.path.realpath(_c(rad, name)) != os.path.abspath(_c(rad, name)):
			raise ValueError("panel restore symlink")
	note = []
	pus = 0
	feluri = feluri_acces(rad)
	programe = _dosare_programe(feluri)
	opkg = os.environ.get("HDS_OPKG") or (_c(rad, "usr/bin/opkg") if rad == "/" else "")
	instalate = set()
	date_dupa_nume = dict((n, (m, date)) for n, m, date in membri)
	# CPS0612A: module dependencies (only .ipk) that the new image already has are not touched
	dependinte = [p for p in pachete if p.get("dependinta")]
	module_copie = [p for p in pachete if not p.get("dependinta")]
	deja = set()
	if dependinte:
		try:
			deja = _reinstalare().instalate(rad) & set(p["nume"] for p in dependinte)
		except Exception as eroare:
			_jurnal("dependintele modulelor: starea opkg: %s" % eroare.__class__.__name__)
	for p in pachete:
		ipk = p.get("ipk")
		if p["nume"] in deja:
			continue
		if ipk and ipk in date_dupa_nume and opkg and os.path.isfile(opkg):
			d = os.path.join(dosar_restaurare(rad), "ipk")
			os.makedirs(d, exist_ok=True)
			cale = os.path.join(d, os.path.basename(ipk))
			_scrie_atomic(cale, date_dupa_nume[ipk][1], 0o600)
			try:
				import subprocess
				r = _reinstalare()._cu_lista([opkg, "install", cale], lambda a: subprocess.run(a, stdout=subprocess.DEVNULL,
					stderr=subprocess.DEVNULL, timeout=180), rad)         # COR2412A
				if r.returncode == 0:
					instalate.add(p["nume"])
			except Exception:
				pass
			try:
				os.remove(cale)
			except OSError:
				pass
	# files of packages not installed via opkg: only where the image does not already have a file (except
	# module programs and scripts and package opkg info)
	pachet_al = {}
	for nume, _m, date in membri:
		mm = re.match(r"^var/lib/opkg/info/(.+)\.list$", nume)
		if mm and date is not None:
			for rand in date.decode("utf-8", "replace").splitlines():
				norm = _normalizat(rand.split("\t", 1)[0].strip().lstrip("/"))
				if norm:
					pachet_al[norm] = mm.group(1)
	# FAE1612S: a module package of the copy without a status stanza and without an installed .ipk gets its stanza from
	# its info/<pkg>.control (so opkg knows the files put back now); without a control too, only its configurations
	# and start links are put back and the package goes to the reinstall queue (feed, by name), as the assistance did by
	# hand on AS1034: no program or opkg list without a status stanza is left behind (that state gave the empty versions)
	pachete = [_cu_strofa_din_control(p, date_dupa_nume) if p["nume"] not in instalate else p for p in pachete]
	module_copie = [p for p in pachete if not p.get("dependinta")]
	fara_stare = set(p["nume"] for p in module_copie if p["nume"] not in instalate and not p.get("strofa"))
	conffiles = _conffiles_copie(membri, set(p["nume"] for p in module_copie))
	config_puse = []
	sarite = 0
	for nume, m, date in membri:
		if nume.startswith(META_ACCES):
			continue
		pachet = pachet_al.get(nume)
		mm = re.match(r"^var/lib/opkg/info/(.+)\.[a-z0-9]+$", nume)
		if mm:
			pachet = mm.group(1)
		e_config = not m.isdir() and not m.issym() and _e_config_modul(nume, pachet_al, conffiles, de_panou)
		if pachet in instalate and not e_config:
			continue
		if pachet in fara_stare and not e_config and not m.isdir() and not m.issym():
			continue
		if e_config and not nume.startswith(DOSAR_CONFIG_ACCES):
			config_puse.append(nume)
		tinta = _c(rad, nume)
		# A copy may already contain configuration text in place of the program.
		# Only programs or scripts with an interpreter are restored.
		if nume.startswith("usr/softcams/") and m.isfile() and not (date or b"").startswith((b"\x7fELF", b"#!")):
			_jurnal("program omis din copie, antet invalid: %s" % nume)
			continue
		if nume.startswith(DOSAR_CONFIG_ACCES) and os.path.realpath(os.path.dirname(tinta)) != os.path.abspath(os.path.dirname(tinta)):
			sarite += 1
			continue
		if m.isdir():
			if not os.path.isdir(tinta) and not os.path.lexists(tinta):
				os.makedirs(tinta)
			continue
		if m.issym():
			if os.path.lexists(tinta) and not os.path.islink(tinta):
				continue
			d = os.path.dirname(tinta)
			if not os.path.isdir(d):
				os.makedirs(d)
			nou = tinta + ".hds-nou"
			try:
				os.remove(nou)
			except OSError:
				pass
			os.symlink(m.linkname, nou)
			os.replace(nou, tinta)
			pus += 1
			continue
		e_program = bool(programe) and nume.startswith(programe)
		s = TIPAR_SCRIPT_ACCES.match(nume)
		# Installation declared by panel returns complete to the verified copy, including program and script.
		suprascrie = (e_program or nume in de_panou or e_config
			or (s is not None and s.group(1) in feluri) or nume.startswith("var/lib/opkg/info/"))
		if os.path.lexists(tinta) and (not suprascrie or os.path.islink(tinta) or os.path.isdir(tinta)):
			sarite += 1
			continue
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		_scrie_atomic(tinta, date, _mod_fisier(m, 0o755 if e_program else 0o644))
		pus += 1
	if sarite:
		note.append(Nota.ngettext("%d fișier al modulelor exista deja în imagine și a rămas al imaginii.",
			"%d fișiere ale modulelor existau deja în imagine și au rămas ale imaginii.", sarite))
	# packages from files: set to opkg state, so opkg recognizes them
	status = _c(rad, "var/lib/opkg/status")
	if os.path.isdir(os.path.dirname(status)):
		vechi = (_citeste_mic(status, 8 * 1024 * 1024) or b"").decode("utf-8", "replace")
		adaugat = vechi
		for p in pachete:
			if p["nume"] in instalate or not p.get("strofa"):
				continue
			if re.search(r"^Package:\s*%s\s*$" % re.escape(p["nume"]), adaugat, re.M):
				continue
			adaugat = adaugat.rstrip("\n") + ("\n\n" if adaugat.strip() else "") + str(p["strofa"]).strip("\n") + "\n"
		if adaugat != vechi:
			_scrie_atomic(status, adaugat.encode("utf-8"), 0o644)
	# module programs or scripts from copy (modules installed without opkg): module is on the receiver, no prompt
	are_programe = any(_e_fisier_de_acces(n, feluri) for n, m, _d in membri if not m.isdir())
	if fara_stare:
		_jurnal("modulele de acces din copie fara stare opkg si fara control: %s; puse numai configurarile, pachetele "
			"se pun din feed" % ", ".join(sorted(fara_stare)))
	_coada_module_lipsa(rad, membri, module_copie, [p["nume"] for p in module_copie], intrebari=not are_programe,
		fisiere_config=config_puse)
	if dependinte:
		_jurnal("dependintele modulelor din copie: %s; deja in imagine: %s; puse acum din copie: %s" % (
			", ".join(p["nume"] for p in dependinte), ", ".join(sorted(deja)) or "-",
			", ".join(sorted(instalate & set(p["nume"] for p in dependinte))) or "-"))
	_verifica_dependinte(rad, membri, pachete)
	if porneste_modulele:
		_porneste_modulul(rad)
	return pus, note


def _cu_strofa_din_control(p, date_dupa_nume):
	"""FAE1612S: `p` with a status stanza made from info/<pkg>.control of the copy when it has none (a module package
	whose status stanza was lost); `p` unchanged otherwise (dependencies, a control of another package, no Version)."""
	if p.get("strofa") or p.get("dependinta"):
		return p
	control = (date_dupa_nume.get("var/lib/opkg/info/%s.control" % p["nume"]) or (None, None))[1]
	if not control:
		return p
	text = control.decode("utf-8", "replace")
	if _camp(text, "Package") != p["nume"] or not _camp(text, "Version"):
		return p
	randuri = [r for r in text.splitlines() if r.strip() and not re.match(r"^(Status|Installed-Time):", r)]
	strofa = "\n".join(randuri) + "\nStatus: install user installed\nInstalled-Time: %d\n" % int(time.time())
	return dict(p, strofa=strofa, versiune=p.get("versiune") or _camp(text, "Version"),
		arhitectura=p.get("arhitectura") or _camp(text, "Architecture"))


def _harta_biblioteci(rad):
	"""{library: package} without network: image map (the "libraries" field in HdsModuleLipsa.HARTA, created at build
	time from feed packages) and HdsModuleLipsa.BIBLIOTECI on top. {} when unreadable."""
	h = {}
	try:
		try:
			from Components import HdsModuleLipsa as M
		except ImportError:  # probes on PC
			import HdsModuleLipsa as M
		date = json.loads((_citeste_mic(_c(rad, M.HARTA.lstrip("/")), 1024 * 1024) or b"{}").decode("utf-8"))
		if isinstance(date, dict) and isinstance(date.get("biblioteci"), dict):
			h.update((b, p) for b, p in date["biblioteci"].items()
				if isinstance(b, str) and isinstance(p, str) and TIPAR_PACHET.match(p))
		h.update(M.BIBLIOTECI)
	except Exception as eroare:
		_jurnal("harta bibliotecilor: %s" % eroare.__class__.__name__)
	return h


def _verifica_dependinte(rad, membri, pachete):
	"""CPS0612A: after restoring to the same base, do module programs and libraries from copy (ELF files in usr/ of the archive,
	header only, nothing executed) have everything they require (DT_NEEDED, in lib/ or usr/lib/)? Each missing library is
	logged; the package providing it (dependency from copy, image map, HdsModuleLipsa.BIBLIOTECI) enters the reinstall queue
	as HdsReinstalare.FEL_DEPENDINTA: after the interface starts, it is installed from the feed, then the chosen module
	starts. If no network then, it retries on subsequent boots (HdsReinstalare). Nothing extra shown on screen. Returns
	queued names; does not throw."""
	try:
		lipsa = {}
		for nume, m, _d in membri:
			if not m.isreg() or nume.startswith(META_ACCES) or not nume.startswith("usr/"):
				continue
			for b in _biblioteci_cerute(rad, nume):
				if not any(os.path.exists(_c(rad, d + b)) for d in DOSARE_BIBLIOTECI):
					lipsa.setdefault(b, []).append(nume)
		if not lipsa:
			if any(p.get("dependinta") for p in pachete):
				_jurnal("modulele de acces din copie au toate bibliotecile")
			return []
		harta = _harta_biblioteci(rad)
		for p in pachete:
			if p.get("dependinta") and TIPAR_PACHET.match(p.get("nume") or ""):
				for b in p.get("biblioteci") or []:
					if isinstance(b, str):
						harta[b] = p["nume"]
		R = _reinstalare()
		acum = R.instalate(rad)
		de_pus = []
		for b in sorted(lipsa):
			p = harta.get(b)
			cine = ", ".join("/" + n for n in sorted(lipsa[b])[:4])
			if not p:
				_jurnal("modulele de acces din copie: lipseste biblioteca %s (cerut de %s); nu stiu ce pachet o da" % (b, cine))
			elif p in acum:
				_jurnal("modulele de acces din copie: lipseste biblioteca %s (cerut de %s), desi pachetul %s e instalat"
					% (b, cine, p))
			else:
				_jurnal("modulele de acces din copie: lipseste biblioteca %s (cerut de %s); pachetul %s se pune din feed"
					% (b, cine, p))
				if p not in de_pus:
					de_pus.append(p)
		if de_pus:
			R.adauga(rad, [(p, R.FEL_DEPENDINTA) for p in de_pus])
		return de_pus
	except Exception as eroare:
		_jurnal("verificarea bibliotecilor modulelor: %s" % eroare.__class__.__name__)
		return []


def _legaturi_alese(membri):
	"""{rel: target} for module startup links from copy (etc/init.d/<type>, etc/rcN.d)."""
	return dict((n, m.linkname) for n, m, _d in membri
		if m.issym() and (TIPAR_LEGATURA_ALEASA.match(n) or TIPAR_LEGATURA_RC.match(n)))


def _coada_module_lipsa(rad, membri, pachete, de_verificat, intrebari=True, fisiere_config=()):
	"""0.7.6 (RSC, support 430032: 23 module files restored, but no module installed). After restoration: copy packages
	in `de_verificat` that are still not installed (copy without stanza or without .ipk, opkg failed) enter the reinstall
	queue (from feed, and under our name: HdsReinstalare.tinta_acces); modules that the copy has only via configurations
	(etc/tuxbox/config/<module>.conf ..., without any module package in the copy; e.g., placed by a panel) only enter
	the prompt (Yes on TV and web page), if the feed has them and no package of the same module is installed.
	When the copy has module packages, they are the user's modules: other modules' configurations remain just files.
	intrebari=False: the copy brought the module programs (installed without opkg, same base), so the module is on
	the receiver and nothing is prompted. Returns how many names were queued."""
	try:
		R = _reinstalare()
		acum = R.instalate(rad)
		lipsa = [n for n in de_verificat if TIPAR_PACHET.match(n or "") and n not in acum]
		familii_instalate = set(R.familie_modul(n) for n in acum)
		familii = set()
		for nume, m, _d in ([] if pachete or not intrebari else membri):
			# key files (*.key) belong to all modules, they do not specify which module was used
			if nume.startswith(DOSAR_CONFIG_ACCES) and not m.isdir() and not m.issym() \
					and not nume.lower().endswith(".key"):
				f = R.familie_modul(os.path.basename(nume))
				if f and f not in familii_instalate:
					familii.add(f)
		# module name only: HdsReinstalare.pachet_din_feed finds its package from the feed
		de_intrebat = [f for f in sorted(familii) if TIPAR_PACHET.match(f)]
		if not lipsa and not de_intrebat:
			return 0
		# FAE1612S: the module configurations outside etc/tuxbox/config (CCcam.cfg, keys) are kept over the feed install
		n = R.adauga(rad, [(x, R.FEL_ACCES) for x in lipsa] + [(x, R.FEL_ACCES_INTREBARE) for x in de_intrebat],
			_legaturi_alese(membri), fisiere_config=list(fisiere_config))
		_jurnal("modulele de acces din copie: %d pachete neinstalate dupa punere, %d module numai cu configurari (%s); "
			"in coada reinstalarii: %d" % (len(lipsa), len(de_intrebat), ", ".join(sorted(familii)) or "-", n))
		return n
	except Exception as eroare:
		_jurnal("coada modulelor de acces: %s" % eroare.__class__.__name__)
		return 0


def _pune_acces_alta_baza(rad, membri, pachete):
	"""_pune_acces for a copy from a different image base: configurations (etc/tuxbox/config) written as is,
	chosen links and package names in the reinstall queue. Returns (configuration files placed, notes)."""
	pus = 0
	legaturi = {}
	sarite = 0
	# FAE1612S: besides etc/tuxbox/config, the other module configurations of the copy (CCcam.cfg, the keys, conffiles)
	nume_pachete = set(p["nume"] for p in pachete if not p.get("dependinta"))
	ale_pachetelor = _fisierele_pachetelor(membri, nume_pachete)
	conffiles = _conffiles_copie(membri, nume_pachete)
	try:
		de_panou = set(n for p in _panouri_arhiva(membri) for n in _fisiere_panou(p))
	except (ValueError, TypeError, UnicodeDecodeError):
		de_panou = set()
	config_puse = []
	for nume, m, date in membri:
		if nume.startswith(META_ACCES) or m.isdir():
			continue
		if m.issym():
			if TIPAR_LEGATURA_ALEASA.match(nume) or TIPAR_LEGATURA_RC.match(nume):
				legaturi[nume] = m.linkname
			continue
		if not _e_config_modul(nume, ale_pachetelor, conffiles, de_panou) or date is None:
			sarite += 1
			continue
		if not nume.startswith(DOSAR_CONFIG_ACCES):
			config_puse.append(nume)
		tinta = _c(rad, nume)
		if os.path.islink(tinta) or os.path.isdir(tinta) or os.path.realpath(os.path.dirname(tinta)) != os.path.abspath(os.path.dirname(tinta)):
			continue
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		_scrie_atomic(tinta, date, _mod_fisier(m, 0o644))
		pus += 1
	# CPS0612A: module dependencies do not enter as modules; installing the module from the feed brings the ones suitable for the base
	nume_pachete = [p["nume"] for p in pachete if TIPAR_PACHET.match(p.get("nume") or "") and not p.get("dependinta")]
	n = _reinstalare().adauga(rad, [(p, "acces") for p in nume_pachete], legaturi, fisiere_config=config_puse)
	_jurnal("modulele de acces de pe alta baza: %d fisiere de configurare puse ca atare, %d fisiere ale pachetelor "
		"lasate (binarele bazei vechi), %d pachete in coada reinstalarii" % (pus, sarite, n))
	_coada_module_lipsa(rad, membri, [p for p in pachete if not p.get("dependinta")], [])
	return pus, []


def _porneste_modulul(rad):
	"""The chosen script for each type (/etc/init.d/<type>, types in feluri_acces order: regular modules
	first), started directly with "start", without shell, with timeout; only if the link points to a <type>.<x>
	script that is not the empty one."""
	import subprocess
	feluri = feluri_acces(rad)
	pornite = set()
	for fel in feluri:
		legatura = _c(rad, "etc/init.d/" + fel)
		tinta = _citeste_legatura(legatura)
		if not tinta or not _legatura_buna("etc/init.d/" + fel, tinta, feluri) or tinta.endswith("." + SUFIX_GOL_ACCES):
			continue
		script = _c(rad, "etc/init.d/" + tinta)
		if os.path.isfile(script) and os.access(script, os.X_OK):
			pornite.add("etc/init.d/" + tinta)
			try:
				subprocess.run([script, "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
					start_new_session=True)
			except Exception:
				pass

	for p in _panouri_copie(rad):
		if not p["porneste"] or p["script"] in pornite:
			continue
		pornite.add(p["script"])
		try:
			subprocess.run([_c(rad, p["script"]), "start"], timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
		except (OSError, subprocess.SubprocessError) as error:
			_jurnal("panel start: %s" % type(error).__name__)


# ---------------------------------------------------------------- startup (from enigma2.sh)

def _scrie_rezultat(rad, rez):
	note = rez.get("note")
	if isinstance(note, list) and any(isinstance(n, Nota) for n in note):
		# next to note text and their untranslated form, one for each (texte_note); a rewrite of the result read from
		# disk (simple notes, as in _arata_rezultatul) preserves the note_forma from then
		rez = dict(rez, note_forma=[n.forma if isinstance(n, Nota) else str(n) for n in note])
	d = dosar_restaurare(rad)
	os.makedirs(d, exist_ok=True)
	_scrie_atomic(os.path.join(d, REZULTAT), json.dumps(rez, ensure_ascii=True, sort_keys=True).encode("ascii"), 0o600)


def citeste_rezultat(rad=None):
	date = _citeste_mic(os.path.join(dosar_restaurare(rad), REZULTAT), 64 * 1024)
	if not date:
		return None
	try:
		rez = json.loads(date.decode("ascii"))
	except (ValueError, UnicodeDecodeError):
		return None
	return rez if isinstance(rez, dict) else None


def _atinge(cale):
	with open(cale, "ab"):
		pass


def cere_punerea(id_copie, lista=None, rad=None, cu_iptv=False):
	"""Restore request, made at the next interface boot (enigma2.sh). (ok, message)."""
	rad = radacina(rad)
	lista = copii(rad=rad) if lista is None else lista
	c = copie_dupa_id(id_copie, lista)
	if c is None or citeste_descriere(c["id"]) is None:
		return False, _("Copia nu mai este pe mediu.")
	d = dosar_restaurare(rad)
	try:
		os.makedirs(d, exist_ok=True)
		_scrie_atomic(os.path.join(d, CERERE), (c["id"] + ("\nIPTV\n" if cu_iptv else "\n")).encode("utf-8", "surrogateescape"), 0o600)
	except OSError as eroare:
		return False, _("Cererea nu s-a putut scrie (%s).") % (eroare.strerror or eroare.__class__.__name__)
	return True, _("Copia se pune la loc la repornirea interfeței.")


def anuleaza_cererea(rad=None):
	try:
		os.remove(os.path.join(dosar_restaurare(rad), CERERE))
	except OSError:
		pass


def _blocuri_nemontate():
	"""USB drives (sd*) seen by the kernel that do not have any mounted partition yet."""
	try:
		discuri = [n for n in os.listdir("/sys/block") if n.startswith("sd")]
	except OSError:
		return False
	try:
		with open("/proc/mounts", "r", encoding="utf-8", errors="replace") as f:
			montate = f.read()
	except OSError:
		montate = ""
	for disc in discuri:
		if "/dev/" + disc not in montate:
			return True
	return False


def _cea_mai_noua(rad):
	"""Online backup copy, otherwise old rule: this receiver, then same model. The copy named in a scriere.json
	(made just before image writing) comes with "din_scriere": True: only it stops waiting for sticks
	at first boot (boot)."""
	toate = copii(rad=rad)
	model = model_aici(rad)
	versiune = versiune_imagine(rad)[1]
	# During online update, the clock does not choose the copy: the identity in scriere.json does it.
	scrieri = []
	for m in medii(rad):
		date = _citeste_mic(os.path.join(m["punct"], "hdsatelit", "imagine-noua", "scriere.json"), MAX_DESCRIERE + 1)
		try:
			s = json.loads(date.decode("utf-8")) if date and len(date) <= MAX_DESCRIERE else {}
			if isinstance(s, dict) and isinstance(s.get("copie"), dict) and isinstance(s.get("cand"), int) \
					and (not versiune or s.get("versiune") == versiune):
				scrieri.append(s)
		except (ValueError, UnicodeError):
			pass
	for s in sorted(scrieri, key=lambda s: s["cand"], reverse=True):
		for c in toate:
			try:
				if c["acest"] and identitate_copie(c["id"]) == s["copie"]:
					return dict(c, din_scriere=True), toate
			except (OSError, ValueError):
				continue
	for c in toate:
		if c["acest"]:
			return c, toate
	for c in toate:
		if c["model"] == model:
			return c, toate
	return None, toate


def identitate_copie(dosar):
	d = citeste_descriere(dosar)
	if d is None:
		raise ValueError("copie fara descriere")
	return {"nume": os.path.basename(dosar.rstrip("/\\")), "descriere": _md5(os.path.join(dosar, DESCRIERE)),
		"amprenta": d["amprenta"], "model": d["model"]}


def _ultima_incercare(rez):
	"""An unfinished restore that is not resumed any more ends with what was placed, and says so."""
	rez["incheiata"] = True
	note = [n for n in rez["note"] if not (getattr(n, "forma", None) or {}).get("t", "").endswith("Se reia la pornirea următoare.")]
	if len(note) < len(rez["note"]) or not note:
		note.insert(0, Nota.N_("Punerea la loc a copiei nu s-a putut încheia. O poți porni din nou din Copia setărilor."))
	rez["note"] = note


def _incheie_restaurarea(rad, rez):
	if rez.pop("fara_reluare", False) and not rez.get("incheiata"):
		_ultima_incercare(rez)
	d = dosar_restaurare(rad)
	# On a full memory none of these files can be written, but the mark still has to go.
	try:
		_scrie_rezultat(rad, rez)
		if rez.get("incheiata"):
			_atinge(os.path.join(d, SEMN_GATA))
			_atinge(os.path.join(d, SEMN_PRIMA))
	except OSError as eroare:
		_jurnal("rezultatul restaurarii nu s-a scris: %s" % eroare.__class__.__name__)
	if not rez.get("incheiata"):
		return
	_sincronizeaza()
	try:
		os.remove(os.path.join(d, SEMN_INCEPUT))
	except FileNotFoundError:
		pass
	_sincronizeaza()


def _anuleaza_cererea_copiei(rad, copie):
	if _citeste_cerere(os.path.join(dosar_restaurare(rad), CERERE))[0] == copie:
		anuleaza_cererea(rad)


def _reia_restaurarea(rad, asteapta):
	cale = os.path.join(dosar_restaurare(rad), SEMN_INCEPUT)
	if not os.path.exists(cale):
		return False
	try:
		date = _citeste_mic(cale, MAX_DESCRIERE) or b""
		semn = json.loads(date.decode("ascii"))
		if not isinstance(semn, dict) or not isinstance(semn.get("copie"), str) or not re.fullmatch(r"[0-9a-f]{32}", semn.get("descriere", "")):
			raise ValueError()
	except (ValueError, TypeError, UnicodeError):
		_jurnal("marcajul restaurarii nu e bun; il scot")
		try:
			os.remove(cale)
		except OSError:
			pass
		return False
	inainte = citeste_rezultat(rad) or {}
	if inainte.get("incheiata") is True or \
			(inainte.get("copie") or {}).get("nume") != os.path.basename(semn["copie"].rstrip("/\\")):
		inainte = {}              # the result of another restore
	if "reluari" not in semn and "setari" in (inainte.get("pus") or ()) and not any(isinstance(f, dict) and
			str(f.get("t", "")).startswith("Punerea la loc s-a întrerupt.") for f in inainte.get("note_forma") or ()):
		semn["mutat"] = True      # a mark of 0.8.0: all the files of this copy had been moved (the note: the move broke after the settings)
	reluari = semn.get("reluari") if type(semn.get("reluari")) is int else 0
	ultima = reluari + 1 >= RELUARI_MAX
	try:
		if reluari >= RELUARI_MAX:
			raise OSError()
		semn["reluari"] = reluari + 1
		_scrie_inceputul(rad, semn)
	except OSError:
		# used up, or a resume that cannot be counted: it would go on for ever
		_jurnal("restaurarea intrerupta nu se mai reia; ramane ce s-a pus")
		rez = dict(_rezultat_gol(str(semn.get("motiv", "automat"))), copie=inainte.get("copie") or {}, pus=inainte.get("pus") or [])
		rez["ok"] = bool(rez["pus"])
		_ultima_incercare(rez)
		_incheie_restaurarea(rad, rez)
		_anuleaza_cererea_copiei(rad, semn["copie"])
		return False
	reluare = {c: semn[c] for c in ("reluari", "mutat") if c in semn}
	inceput = time.time()
	while True:
		candidati = [semn["copie"]] + [c["id"] for c in copii(rad=rad)]
		for dosar in dict.fromkeys(candidati):
			if os.path.isfile(os.path.join(dosar, DESCRIERE)) and _md5(os.path.join(dosar, DESCRIERE)) == semn["descriere"]:
				_jurnal("reiau restaurarea intrerupta inainte de scurtatura settings")
				rez = pune_la_loc(dosar, rad, semn.get("motiv", "automat"), cu_iptv=semn.get("cu_iptv") is True, reluare=reluare)
				if semn.get("mutat"):
					rez["pus"] = [p for p in inainte.get("pus") or () if p not in rez["pus"]] + rez["pus"]
					rez["ok"] = bool(rez["pus"])
				if ultima and not rez.get("incheiata"):
					_jurnal("restaurarea nu s-a incheiat nici la a doua reluare; ramane ce s-a pus")
					_ultima_incercare(rez)
				_incheie_restaurarea(rad, rez)
				if rez.get("incheiata"):
					_anuleaza_cererea_copiei(rad, semn["copie"])
				return True
		if not asteapta or time.time() - inceput >= ASTEPTARE_MEDII_S:
			_jurnal("copia restaurarii intrerupte nu e pe mediu; reiau cand revine")
			return True
		time.sleep(1)


def _marcheaza_alta_imagine(rad):
	"""First boot without HD Satelit copy: after session start, it searches for another image copy
	and asks if it should be brought (Components/HdsImportAltaImagine.py). Here only the flag, without further
	searching, so boot does not drag on."""
	try:
		from Components import HdsImportAltaImagine
		if HdsImportAltaImagine.marcheaza_cautarea(rad):
			_jurnal("dupa pornirea interfetei se cauta o copie a altei imagini si setarile antenei din celelalte locuri")
	except Exception as eroare:
		_jurnal("semnul copiei altei imagini: %s" % eroare.__class__.__name__)


_TIPAR_OPRITA = "SSH: regula 'Fara parola in reteaua locala' pusa la loc: oprita"
_TIPAR_BAZA = re.compile(r"copia e de pe alta baza a imaginii \((\d{1,3}\.\d{1,3}\.\d{1,3}),")


def _parola_ssh_automata(rad, ssh):
	"""True only without password set or with proof of password created at first boot."""
	shadow = _citeste_mic(_c(rad, ssh.CALE_SHADOW.lstrip("/")), 64 * 1024)
	if shadow is None:
		return False
	for rand in shadow.decode("utf-8", "replace").splitlines():
		parti = rand.split(":")
		if parti[0] == "root" and len(parti) > 1:
			hash_root = parti[1]
			break
	else:
		return False
	if hash_root in ("", "*"):
		return True
	# A locked hash can still be the user's chosen password.
	if hash_root[:1] in ("!", "*"):
		return False
	tinut = _citeste_mic(_c(rad, ssh.CALE_HASH.lstrip("/")), 512)
	if tinut is None or tinut.decode("utf-8", "replace").strip() != hash_root:
		return False
	try:
		with open(_c(rad, ssh.CALE_JURNAL.lstrip("/")), "rb") as f:
			f.seek(0, 2)
			f.seek(max(0, f.tell() - 1024 * 1024))
			jurnal = f.read().decode("utf-8", "replace")
	except (OSError, IOError):
		return False
	prima = jurnal.rfind("parola lui root facuta la prima pornire (era:")
	aleasa = max(jurnal.rfind("parola lui root schimbata ("),
		jurnal.rfind("root are deja o parola; nu fac alta"))
	return prima >= 0 and prima > aleasa


def repara_regula_ssh(rad=None):
	"""Repairs only once the rule proven to be written by the last old restore. A choice from
	TV or web, a custom password or an insecure trace keeps the rule disabled. After the SEMN_REGULA_SSH
	flag, it only does a status check. Returns True when the rule started; does not throw."""
	rad = radacina(rad)
	semn = os.path.join(dosar_restaurare(rad), SEMN_REGULA_SSH)
	if os.path.exists(semn):
		return False
	pornita = False
	try:
		jurnal = ""
		try:
			with open(cale_jurnal(rad), "rb") as f:
				f.seek(0, 2)
				f.seek(max(0, f.tell() - 1024 * 1024))
				jurnal = f.read().decode("utf-8", "replace")
		except (OSError, IOError):
			pass
		poz = jurnal.rfind(_TIPAR_OPRITA)
		if poz >= 0:
			inceput = jurnal.rfind("=== ", 0, poz)
			sfarsit = jurnal.find("=== ", poz)
			bloc = jurnal[max(inceput, 0):sfarsit if sfarsit >= 0 else len(jurnal)]
			rezultat = citeste_rezultat(rad) or {}
			m = _TIPAR_BAZA.search(bloc)
			if m:
				versiune = m.group(1)
			else:
				versiune = str((rezultat.get("copie") or {}).get("versiune") or "")
			ssh = _modul_imagine("Components.HdsAccesSsh")
			tinta = _c(rad, FIS_REGULA_SSH)
			# A subsequent block might not have reached SSH. The text alone does not prove who wrote it.
			dovada_scrierii = False
			if sfarsit < 0 and inceput >= 0 and rezultat.get("incheiata") is True:
				try:
					cale_rezultat = os.path.join(dosar_restaurare(rad), REZULTAT)
					dovada_scrierii = (not os.path.islink(cale_rezultat)
						and os.stat(tinta).st_mtime_ns < os.stat(cale_rezultat).st_mtime_ns)
				except OSError:
					pass
			if (versiune_tuplu(versiune) is not None and not regula_ssh_aleasa(versiune, False)
					and ssh is not None and not os.path.islink(tinta)
					and dovada_scrierii and not os.path.lexists(_c(rad, ssh.CALE_ALEGERE.lstrip("/")))
					and _parola_ssh_automata(rad, ssh)
					and _citeste_mic(tinta, 64 * 1024) == ssh.textRegula(False).encode("utf-8")):
				_scrie_atomic(tinta, ssh.textRegula(True).encode("utf-8"), 0o644)
				pornita = True
				_jurnal("SSH: regula 'Fara parola in reteaua locala' oprita la punerea copiei %s (nealeasa sigur de om): "
					"PORNITA, ca in imagine" % (_curat_jurnal(versiune) or "?"))
		os.makedirs(os.path.dirname(semn), exist_ok=True)
		_atinge(semn)
	except Exception as eroare:
		_jurnal("regula SSH: %s" % eroare.__class__.__name__)
	return pornita


def _arata_spre_intern(rad, d):
	"""True when a request or an interrupted restore shows a copy from the internal location (MIG0312A)."""
	p = punct_intern(rad)
	if not p:
		return False
	for nume in (CERERE, SEMN_INCEPUT):
		date = (_citeste_mic(os.path.join(d, nume), MAX_DESCRIERE) or b"").decode("utf-8", "surrogateescape")
		if p + "/" in date:
			return True
	return False


def _cere_locul_intern(rad, d):
	"""True when boot() needs the internal location (MIG0312A): image first boot (its flag is missing), or a
	request or interrupted restore showing a copy from there."""
	if not punct_intern(rad):
		return False
	return not os.path.exists(os.path.join(d, SEMN_PRIMA)) or _arata_spre_intern(rad, d)


def pornire(rad=None, asteapta=True):
	"""Called from enigma2.sh before enigma2: request from menu or web, otherwise image first boot. Always
	returns 0 (receiver boot does not depend on the copy). The internal write location without stick (MIG0312A) is
	mounted only when needed and remains mounted only when it has a scriere.json (interface checks it, HdsImagineOnline)."""
	rad = radacina(rad)
	d = dosar_restaurare(rad)
	try:
		os.makedirs(d, exist_ok=True)
	except OSError:
		return 0
	intern = None
	try:
		if _cere_locul_intern(rad, d):
			intern = monteaza_loc_intern(rad)
			if intern and not _are_scriere(intern) and not _arata_spre_intern(rad, d):
				# no write without stick to verify: an older copy from there is not chosen automatically at first boot
				demonteaza_loc_intern(rad)
				intern = None
			elif intern:
				_jurnal("locul intern din memorie montat in %s (scrierea fara stick)" % intern)
	except Exception as eroare:
		_jurnal("locul intern din memorie: %s" % eroare.__class__.__name__)
	try:
		return _pornire(rad, d, asteapta)
	finally:
		if intern and not _are_scriere(intern):
			demonteaza_loc_intern(rad)


def _pornire(rad, d, asteapta):
	if _reia_restaurarea(rad, asteapta):
		return 0
	cerere = os.path.join(d, CERERE)
	if os.path.isfile(cerere):
		dosar, cu_iptv = _citeste_cerere(cerere)
		if not os.path.isfile(os.path.join(dosar, DESCRIERE)):
			anuleaza_cererea(rad)
			_jurnal("cererea arata spre o copie care nu mai e pe mediu, nu scriu nimic")
			_scrie_rezultat(rad, {"ok": False, "pus": [], "note": [Nota.N_("Copia aleasă nu mai era pe mediu la repornire; "
				"nu s-a pus nimic la loc.")], "repornire": "nu", "aratat": False, "motiv": "cerere",
				"cand": int(time.time()), "copie": {}})
			return 0
		_jurnal("=== %s, cererea din meniu sau web" % time.strftime("%Y-%m-%d %H:%M:%S"))
		rez = pune_la_loc(dosar, rad, "cerere", cu_iptv=cu_iptv)
		_incheie_restaurarea(rad, rez)
		# CCS2312A: a refused copy (damaged) was tried and announced again at every start; one that has begun has its own mark
		if rez.get("incheiata") or not (rez.get("reincearca") or os.path.exists(os.path.join(d, SEMN_INCEPUT))):
			anuleaza_cererea(rad)
		return 0
	prima = os.path.join(d, SEMN_PRIMA)
	if os.path.exists(prima):
		return 0
	gata = os.path.join(d, SEMN_GATA)
	if os.path.exists(gata) or os.path.exists(_c(rad, "etc/enigma2/settings")):
		_atinge(prima)
		return 0
	_jurnal("=== %s, prima pornire a imaginii, caut o copie a setarilor" % time.strftime("%Y-%m-%d %H:%M:%S"))
	reincearca = False
	try:
		inceput = time.time()
		anuntat = False
		while True:
			aleasa, toate = _cea_mai_noua(rad)
			# only the copy made just before image writing (scriere.json) stops waiting on location. Another older receiver
			# copy from a faster mounted drive, no: the stick with scriere.json can come after it, and an old copy
			# placed now would remain (09.11.2026, darog69: a USB drive with many partitions and a stick)
			if aleasa is not None and (aleasa.get("din_scriere") or not asteapta):
				break
			if not asteapta:
				break
			if time.time() - inceput >= ASTEPTARE_MEDII_S:
				break
			if not _blocuri_nemontate() and _uptime() >= UPTIME_MEDII_S:
				break
			if aleasa is not None and not anuntat:
				anuntat = True
				_jurnal("am gasit copia %s; astept si stickurile inca nemontate, poate e acolo copia facuta inainte de "
					"instalare" % os.path.basename(aleasa["id"]))
			time.sleep(1)
		if aleasa is None:
			_jurnal("nicio copie a acestui model pe mediile montate (%d copii gasite)" % len(toate))
			_marcheaza_alta_imagine(rad)
			return 0
		_jurnal("copia aleasa: %s (%s%s)" % (os.path.basename(aleasa["id"]), "acest receptor" if aleasa["acest"]
			else "alt receptor", ", facuta inainte de instalarea imaginii" if aleasa.get("din_scriere") else ""))
		rez = pune_la_loc(aleasa["id"], rad, "automat")
		# CCS2312A: the newest copy is damaged (refused before anything was written): the one before it, of the same kind
		for c in toate:
			if rez.get("incheiata") or rez.get("reincearca") or os.path.exists(os.path.join(d, SEMN_INCEPUT)):
				break
			if c["id"] != aleasa["id"] and c["model"] == model_aici(rad) and (c["acest"] or not aleasa["acest"]):
				_jurnal("incerc copia dinainte: %s" % os.path.basename(c["id"]))
				rez = dict(pune_la_loc(c["id"], rad, "automat"), copie_stricata=aleasa["nume"])
		reincearca = rez.get("reincearca", False)
		_incheie_restaurarea(rad, rez)
		return 0
	finally:
		# first boot flag is written even after an uncaught error (a stick or a strange copy): otherwise the search would
		# resume at every boot
		try:
			if not reincearca and not os.path.exists(os.path.join(d, SEMN_INCEPUT)):
				_atinge(prima)
		except OSError:
			pass


# ---------------------------------------------------------------- result texts

def texte_puse(pus):
	nume = {
		"canale": _("canalele, buchetele și listele DAB+ și DVB-T2"),
		"setari": _("setările"),
		"retea": _("rețeaua și Wi-Fi"),
		"masina": _("cheile de traducere ale receptorului"),
		"chei": _("cheile SSH"),
		"acces": _("modulele de acces condiționat"),
		"pluginuri": _("pluginurile, pregătite pentru reinstalare"),
		"ciplus": _("certificatele CI+"),
		"ghid": _("sursele ghidului TV din internet"),
		"cron": _("sarcinile periodice"),
	}
	return [nume[p] for p in pus if p in nume]


def _nota_taste(rez):
	from Components import HdsTasteRapide as T
	etichete = dict(T.SCURTE + T.BUTOANE)
	randuri = []
	for cheie, pluginuri in rez["taste_lipsa"]:
		text = T.text_tasta(cheie, etichete.get(cheie, cheie))
		randuri.append("%s (%s)" % (text, pluginuri) if pluginuri else text)
	return _("Pluginuri indisponibile pentru %s. Tastele fără altă acțiune au revenit la funcția implicită.") % ", ".join(randuri)


def parti_rezultat(rez):
	"""Result of restoration, in pieces: (phrase above, what was placed, capitalized, notes). The phrase comes from the translation
	of the full text, cut at the list location, to remain the same in all languages."""
	c = rez.get("copie") or {}
	puse = [t[:1].upper() + t[1:] for t in texte_puse(rez.get("pus") or [])]
	if puse:
		semn = "\x01"
		fraza = _("Am pus la loc din copia din %s (imaginea %s): %s.") % (c.get("data_text", ""), c.get("versiune") or "?", semn)
		sus = fraza.split(semn)[0].rstrip() or fraza.replace(semn, "").strip()
	else:
		sus = _("Copia setărilor nu s-a pus la loc.")
	note = []
	if rez.get("pus") and rez.get("portabil"):
		note.append(_("Mutare pe alt receptor: canale, ghid și preferințe portabile; modulul de acces vine din feedul modelului nou.")
			if rez.get("iptv_in_copie") else
			_("Mutare pe alt receptor: canale, IPTV, ghid și preferințe portabile; modulul de acces vine din feedul modelului nou."))
	elif rez.get("pus") and not rez.get("acest"):
		note.append(_("Copia era de pe alt receptor, deci numai canalele."))
	# notes written before the language was loaded (enigma2.sh), translated now (texte_note)
	note.extend(texte_note(rez)[:3])
	if rez.get("taste_lipsa"):
		note.append(_nota_taste(rez))
	return sus, puse, note


def mesaj_rezultat(rez):
	"""Message after a restoration, as text: phrase, then one thing at a time, then notes (web page and skins without
	line breaks)."""
	sus, puse, note = parti_rezultat(rez)
	return "\n".join([sus] + ["\u2022 " + t for t in puse] + note)


def fereastra_rezultat(rez, nota=None):
	"""What MessageBox receives for the restoration result, on TV: phrase, list of what was placed, notes below it. nota (the
	restart that follows) comes first: a long list goes on several pages, and only the first one is surely seen (RET2212)."""
	sus, puse, note = parti_rezultat(rez)
	puncte = list(puse) + [("nota", n) for n in note]
	return {"text": "\n".join([nota, sus] if nota else [sus]), "titlu": _("Copia setărilor"), "fel": "succes" if puse else "avertisment", "puncte": puncte}


# ---------------------------------------------------------------- on receiver: settings, common status, clock

def config_copie():
	"""config.hds_copie_setari: automatic (off / daily), kept (automatic copies on media), last (seconds)."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigInteger
	# hasattr(config, ...) does not work: ConfigSubsection.__getattr__ throws KeyError for a missing key, and hasattr()
	# catches only AttributeError; search in content.items, as in Components/HdsJurnalVersiuni.py
	if "hds_copie_setari" not in config.content.items:
		config.hds_copie_setari = ConfigSubsection()
		c = config.hds_copie_setari
		c.automat = ConfigSelection(default="oprita", choices=[("oprita", _("Oprită")), ("zilnic", _("Zilnic"))])
		c.pastrate = ConfigSelection(default=str(PASTRATE_IMPLICIT),
			choices=[(str(i), str(i)) for i in range(1, PASTRATE_MAXIM + 1)])
		c.ultima = ConfigInteger(default=0)
		# RET2212: the last answered low-space question: when, and how many MB were free
		c.spatiu_intrebat = ConfigInteger(default=0)
		c.spatiu_liber = ConfigInteger(default=0)
	return config.hds_copie_setari


def seteaza_automat(automat=None, pastrate=None):
	"""Change automatic copy (screen and web). (ok, message)."""
	c = config_copie()
	if automat is not None:
		if automat not in ("oprita", "zilnic"):
			return False, _("Alegere necunoscută.")
		c.automat.value = automat
	if pastrate is not None:
		try:
			n = int(pastrate)
		except (TypeError, ValueError):
			return False, _("Numărul copiilor păstrate trebuie să fie între 1 și %d.") % PASTRATE_MAXIM
		if not 1 <= n <= PASTRATE_MAXIM:
			return False, _("Numărul copiilor păstrate trebuie să fie între 1 și %d.") % PASTRATE_MAXIM
		c.pastrate.value = str(n)
	c.save()
	from Components.config import configfile
	configfile.save()
	return True, text_automat()


def text_automat():
	c = config_copie()
	if c.automat.value != "zilnic":
		return _("Copia automată e oprită.")
	text = _("Copia automată se face zilnic; se păstrează ultimele %s pe mediu.") % c.pastrate.value
	if c.ultima.value:
		text += " " + _("Ultima: %s.") % _data_text(c.ultima.value)
	return text


# Settings always written to settings (save_forced), with reason: their factory value changed between published
# versions (since 0.1.0) or it
# is the most visible choice. Excluded: Gemini model (follows factory value, changed when Google releases a
# model), 2D acceleration (SCOT, decided by image), antenna location from Nims (changed before 0.1.0,
# and created on tuner), boot assistant flags (state, not choice).
SETARI_FIXE = (
	("config.hds_traducere.serviciu", "0.1.9: azure in locul lui gemini"),
	("config.hds_traducere.rezerve", "lantul rezervelor, ales impreuna cu serviciul (din 0.1.9)"),
	("config.osd.language", "17.09.2026: ro_RO in locul lui en_EN; limba meniului"),
	("config.usage.infobar_timeout", "0.1.5: 8 secunde in locul lui 5"),
	("config.av.aspectratio", "23.09.2026: 16_9_always in locul lui 4_3_letterbox"),
	("config.plugins.hdswebcontrol.port", "0.1.6: 80 in locul lui 8080"),
) + tuple((key, "Restore clock off and reset coordinates over existing preferences") for key in SETARI_CEAS_TV)
PREFIX_TRADUCERE = "config.hds_traducere."


def _element_config(cale, radacina_config):
	"""Configuration element at `cale` ("config.a.b") from `radacina_config` tree, or None if it does not exist
	(yet). No getattr on ConfigSubsection: __getattr__ raises KeyError for a missing key."""
	obiect = radacina_config
	for nume in cale.split(".")[1:]:
		try:
			copii = obiect.dict()
		except AttributeError:
			return None
		if nume not in copii:
			return None
		obiect = copii[nume]
	return obiect


def fixeaza_setari(prefix=None, fara=None, radacina_config=None):
	"""save_forced on SETARI_FIXE that exist now (those with `prefix`, without those with `fara`) and save() once on
	those without a line in settings (saved_value None): current value enters config.pickle() (copy) and settings at
	next save (any changed setting, exit from enigma2). No configfile.save() here. Skips elements that are not
	settings (ConfigNothing, sections). -> names written now."""
	if radacina_config is None:
		from Components.config import config as radacina_config
	scrise = []
	for cale, _motiv in SETARI_FIXE:
		if (prefix and not cale.startswith(prefix)) or (fara and cale.startswith(fara)):
			continue
		el = _element_config(cale, radacina_config)
		if el is None or not hasattr(el, "save_forced") or el.__class__.__name__ == "ConfigNothing":
			continue
		el.save_forced = True
		if el.saved_value is None:
			el.save()
			scrise.append(cale)
	if scrise:
		_jurnal("setarile scrise mereu, randul pus acum: %s" % ", ".join(scrise))
	return scrise


_STARE = {"cauta": False, "lucreaza": None, "medii": [], "copii": [], "cand": 0, "ultimul": None}
_ZAVOR = threading.Lock()
_VII = []


def semn_medii():
	"""Manager list identity, from memory only, without reading disks."""
	try:
		from Components.Harddisk import harddiskmanager
		return tuple((id(p), p.mountpoint, getattr(p, "device", None))
			for p in harddiskmanager.partitions)
	except (ImportError, AttributeError):
		return ()


def medii_schimbate():
	return _STARE.get("semn_medii") != semn_medii()


def stare():
	return _STARE


def ocupat():
	return bool(_STARE["lucreaza"])


def _porneste_lucrare(functie, la_sfarsit):
	from Components.HdsImportSurse import Lucrare
	lucrare = []
	terminat = []

	def _gata(rez, eroare):
		terminat.append(True)
		for l in lucrare:
			if l in _VII:
				_VII.remove(l)
		la_sfarsit(rez, eroare)

	l = Lucrare(functie, _gata)
	if not terminat:
		lucrare.append(l)
		_VII.append(l)
	return l


def porneste_cautarea(la_sfarsit=None):
	"""Media and copies, read on a separate thread; result in common state (screen and web)."""
	with _ZAVOR:
		if _STARE["cauta"]:
			return False
		_STARE["cauta"] = True
	semn = semn_medii()

	def lucru():
		m = medii()
		# support copy only in copy list, not in the list of media on which a copy is made
		asistenta = mediu_asistenta()
		return m, copii(m + ([asistenta] if asistenta else []))

	def gata(rez, eroare):
		if eroare or not rez:
			_jurnal("cautarea copiilor: %s" % eroare)
			rez = ([], [])
		_STARE.update(medii=rez[0], copii=rez[1], cauta=False, cand=time.time(), semn_medii=semn)
		if la_sfarsit is not None:
			la_sfarsit()

	try:
		_porneste_lucrare(lucru, gata)
	except Exception:
		_STARE["cauta"] = False
		raise
	return True


def text_setari_acum():
	"""current settings, from config tree (what enigma2 would write on exit), on enigma2 thread; first SETARI_FIXE
	placed with current value (fixeaza_setari), so a choice equal to the factory value also enters the copy."""
	modul = sys.modules.get("Components.config")
	if modul is not None:
		try:
			fixeaza_setari(radacina_config=modul.config)
		except Exception as eroare:
			_jurnal("setarile scrise mereu: %s" % eroare.__class__.__name__)
		try:
			text = modul.config.pickle()
			if text:
				return text
		except Exception as eroare:
			_jurnal("config.pickle: %s" % eroare.__class__.__name__)
	return None


def porneste_copia(id_mediu, fel="manuala", la_sfarsit=None):
	"""On enigma2 thread: take current settings and start copy on a separate thread. (started, message)."""
	with _ZAVOR:
		if _STARE["lucreaza"]:
			return False, _("O copie se face deja. Așteaptă să se termine.")
		_STARE["lucreaza"] = "copie"
	m = mediu_dupa_id(id_mediu, _STARE["medii"] or [])
	if m is None or not os.path.isdir(m.get("punct") or ""):
		# R10 (analysis "as simple as possible", 09.11.2026): a stick inserted after the last search no longer asks "Search again";
		# location list is rebuilt here, from /proc/mounts (without reading copies), and without a chosen location (empty id) or with
		# one no longer mounted, the copy goes to the default location
		lista = medii()
		_STARE["medii"] = lista
		m = mediu_dupa_id(id_mediu, lista) or mediu_implicit(lista)
	if m is None:
		_STARE["lucreaza"] = None
		return False, _("Bagă un stick sau un disc și apasă din nou „Fă copia”.")
	text = text_setari_acum()

	def lucru():
		rez = fa_copia(m["punct"], text, fel)
		if rez.get("ok") and fel == "automata":
			try:
				sterse = curata_automate(m["punct"], int(config_copie().pastrate.value))
				if sterse:
					rez["mesaje"].append(ngettext("%d copie automată veche ștearsă.", "%d copii automate vechi șterse.",
						sterse) % sterse)
			except Exception as eroare:
				_jurnal("curatarea copiilor automate: %s" % eroare.__class__.__name__)
		return rez

	def gata(rez, eroare):
		if not isinstance(rez, dict):
			rez = {"ok": False, "mesaje": [_("Copia s-a oprit: %s.") % (eroare or "?")]}
		_STARE["lucreaza"] = None
		_STARE["ultimul"] = rez
		if rez.get("ok") and fel == "automata":
			try:
				c = config_copie()
				c.ultima.value = int(time.time())
				c.ultima.save()
				from Components.config import configfile
				configfile.save()
			except Exception as e:
				_jurnal("ultima copie automata: %s" % e.__class__.__name__)
		porneste_cautarea()
		if la_sfarsit is not None:
			la_sfarsit(rez)

	try:
		_porneste_lucrare(lucru, gata)
	except Exception:
		_STARE["lucreaza"] = None
		raise
	return True, _("Se face copia pe %s…") % m["nume"]


def avertizare_spatiu():
	free = _spatiu_liber("/")
	if free is None or free >= PRAG_SPATIU:
		return ""
	return _("Mai ai %d MB liberi în memoria internă. Muți siglele și extensiile mari compatibile pe USB? Lasă discul conectat după mutare.") % (free // (1024 * 1024))


def _spatiu_de_intrebat():
	"""RET2212: an answered question (also by nobody, at the end of its time) comes back only when half of the space left then is
	gone, or after SPATIU_DIN_NOU_S. Without a clock it waits for the next check."""
	acum = int(time.time())
	if acum < 1704067200:
		return False
	try:
		c = config_copie()
		cand, liber = int(c.spatiu_intrebat.value), int(c.spatiu_liber.value)
	except Exception:
		return True
	return not cand or abs(acum - cand) >= SPATIU_DIN_NOU_S or (_spatiu_liber("/") or 0) // (1024 * 1024) <= liber // 2


def _spatiu_raspuns():
	"""Keeps the answer over restarts. True if it is kept."""
	try:
		c = config_copie()
		c.spatiu_intrebat.value = int(time.time())
		c.spatiu_liber.value = (_spatiu_liber("/") or 0) // (1024 * 1024)
		c.save()
		from Components.config import configfile
		configfile.save()
		return True
	except Exception as eroare:
		_jurnal("intrebarea de spatiu nu s-a putut tine minte: %s" % eroare.__class__.__name__)
		return False


def porneste_mutarea():
	"""One user action, never enable scheduled migration or block the UI."""
	with _ZAVOR:
		if ocupat():
			return False, _("Așteaptă să se termine operația în curs.")
		if not avertizare_spatiu():
			return False, _("Avertizarea de spațiu nu mai este activă.")
		_STARE.update(lucreaza="mutare", mesaj_mutare=_("Se mută fișierele. Lasă discul conectat."))

	def lucru():
		from Components import HdsAplicatiiStick
		return HdsAplicatiiStick.elibereaza(manual=True)

	def gata(point, error):
		if error:
			_jurnal("USB migration: %s" % error)
		text = (_("Am mutat fișiere pe %s. Lasă discul conectat.") % point if point else
			_("Nu am găsit fișiere de mutat sau un disc USB potrivit. Pentru extensii ai nevoie de un disc cu sistem de fișiere Linux."))
		_STARE.update(lucreaza=None, mesaj_mutare=text)
		try:
			from Tools import Notifications
			Notifications.showInfo(text, timeout=8)
		except (ImportError, AttributeError):
			pass

	try:
		_porneste_lucrare(lucru, gata)
	except Exception as error:
		gata(None, error)
		return False, _STARE["mesaj_mutare"]
	return True, _STARE["mesaj_mutare"]


class _Ceas(object):
	"""Share the daily backup clock with the low-storage warning."""

	def __init__(self):
		from enigma import eTimer
		self.t = eTimer()
		try:
			self._legatura = self.t.timeout.connect(self.verifica)
		except AttributeError:
			self.t.callback.append(self.verifica)
		self._first = True
		self.t.start(60 * 1000, True)

	def verifica(self):
		try:
			# Check space early while keeping the first scheduled backup at ten minutes.
			self._avertizeaza()
			if not self._first:
				self._verifica()
		finally:
			self.t.start((9 if self._first else 15) * 60 * 1000, True)
			self._first = False

	_avertizat = False

	def _avertizeaza(self):
		# Use the existing clock, even without daily backups. One question at a time; after the answer, _spatiu_de_intrebat decides.
		try:
			text = avertizare_spatiu()
			if not text:
				self._avertizat = False
			elif not self._avertizat and not ocupat() and _spatiu_de_intrebat():
				from Tools import Notifications
				from Screens.MessageBox import MessageBox

				# A close() without a value means "no" (RPC1812A: TypeError and enigma2 exit 137 on H8.2H SE).
				def ales(da=False):
					if da:
						ok, mesaj = porneste_mutarea()
						if not ok:
							Notifications.showInfo(mesaj)
							return
					self._avertizat = not _spatiu_raspuns()

				Notifications.AddNotificationWithCallback(ales, MessageBox, text, MessageBox.TYPE_YESNO,
					timeout=15, default=False, timeout_default=False)
				self._avertizat = True
		except Exception as error:
			_jurnal("space check: %s" % error)

	def _verifica(self):
		c = config_copie()
		acum = int(time.time())
		if c.automat.value != "zilnic" or acum < 1704067200 or ocupat():
			return
		# CCS2312A: a last copy in the future (the clock was ahead then) does not stop the next ones
		if c.ultima.value and 0 <= acum - int(c.ultima.value) < ZI_S - TOLERANTA_ZI_S:
			return
		lista = medii()
		m = mediu_implicit(lista)
		if m is None:
			return
		_STARE["medii"] = lista
		porneste_copia(m["id"], "automata")


_CEAS = []


def porneste(session):
	"""From mytest.py, after session start: SETARI_FIXE (excluding translation ones), message after restoration (with
	receiver reboot once, when network from copy enters only at boot) and automatic copy clock. Does not
	throw."""
	try:
		config_copie()
	except Exception as eroare:
		_jurnal("setarile copiei: %s" % eroare.__class__.__name__)
	# once: disabled SSH rule restored from an old copy (on a receiver updated from feed, enigma2.sh no longer
	# calls boot(), so the check is done here; repara_regula_ssh does not throw)
	repara_regula_ssh()
	try:
		# translation ones are written by legaNucleul, after key verification (Components/HdsTraducereSubtitrari.py)
		fixeaza_setari(fara=PREFIX_TRADUCERE)
	except Exception as eroare:
		_jurnal("setarile scrise mereu: %s" % eroare.__class__.__name__)
	rez_copie = None
	try:
		rez_copie = citeste_rezultat()
		_arata_rezultatul(session)
	except Exception as eroare:
		_jurnal("mesajul punerii la loc: %s" % eroare.__class__.__name__)
	try:
		from Components import HdsLimbaRestaurare
		HdsLimbaRestaurare.porneste(session, rez_copie)
	except Exception as eroare:
		_jurnal("refacerea limbii: %s" % eroare.__class__.__name__)
	try:
		# plugins and access modules from copy, from feeds (not before reboot required for network)
		_reinstalare().porneste(session, rez_copie)
	except Exception as eroare:
		_jurnal("reinstalarea pachetelor: %s" % eroare.__class__.__name__)
	try:
		# packages placed by user or updates, from copy list (REI0712A), after plugin queue; and when restoration
		# was done by an older image, which left the list in /etc/enigma2
		_reinstalare().porneste_pachete(session, rez_copie, amprenta_aici(), model_aici())
	except Exception as eroare:
		_jurnal("pachetele din copie: %s" % eroare.__class__.__name__)
	try:
		# first boot without HD Satelit copy: other image copy, with prompt (flag set by boot())
		from Components import HdsImportAltaImagine
		HdsImportAltaImagine.porneste(session)
	except Exception as eroare:
		_jurnal("copia altei imagini: %s" % eroare.__class__.__name__)
	try:
		if not _CEAS:
			_CEAS.append(_Ceas())
	except Exception as eroare:
		_jurnal("ceasul copiei automate: %s" % eroare.__class__.__name__)


def verifica_taste_restaurate(rez=None):
	"""On the interface thread, after loading plugins, including those from the copy."""
	try:
		if rez is None:
			rez = citeste_rezultat()
		if not rez or not rez.get("taste_de_verificat") or not rez.get("ok"):
			return
		rad = radacina()
		if rez.get("repornire") == "ceruta" or _reinstalare().asteapta_pluginuri(rad):
			return
		from Components.PluginComponent import plugins
		if getattr(plugins, "restartRequired", False):
			return
		from Components import HdsTasteRapide as T
		from Components.config import config, configfile
		semne = set(rez["taste_de_verificat"])
		inventar = plugins.pluginuriDeDeschis()
		disponibile = T.pluginuri_alocabile(inventar)
		vechi = T.taste_vechi(config)
		lipsa = []
		for key, v in list(vechi.items()):
			if not isinstance(v, str) or _semn_tasta("config.misc.ButtonSetup." + key, v) not in semne:
				continue
			ramase, nume = T.separa_tinte(v, inventar)
			if nume:
				if ramase:
					vechi[key] = ramase
				else:
					del vechi[key]
				lipsa.append((T.CHEI_VECHI.get(key, key), ", ".join(nume)))
		b = T.initConfigButtonSetup(config)
		for key, implicit in T.VALORI_IMPLICITE.items():
			el = getattr(b, key)
			if el.value.startswith("plugin:") and el.value not in disponibile and _semn_tasta(
					"config.hds_buttons." + key, el.value) in semne:
				el.value = implicit
				el.save()
				lipsa.append((key, ""))
		if lipsa:
			configfile.saveInBackground()
			rez["taste_lipsa"] = lipsa
		del rez["taste_de_verificat"]
		_scrie_rezultat(rad, rez)
		if lipsa and rez.get("aratat"):
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(_nota_taste(rez), MessageBox.TYPE_INFO, 15, "HdsTasteRestaurate")
	except Exception as eroare:
		_jurnal("tastele din copie: %s" % eroare.__class__.__name__)


def _arata_rezultatul(session):
	rez = citeste_rezultat()
	if not rez:
		return
	verifica_taste_restaurate(rez)
	if rez.get("repornire") == "ceruta":
		rez["repornire"] = "facuta"
		_scrie_rezultat(radacina(), rez)
		from Components import HdsRepornireHotarata
		HdsRepornireHotarata.anunta(session, 2, fereastra_rezultat(rez,
			_("Receptorul repornește o dată acum, ca să intre rețeaua din copie.")))
		return
	if not rez.get("aratat"):
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		rez["aratat"] = True
		_scrie_rezultat(radacina(), rez)
		fereastra = fereastra_rezultat(rez)
		Notifications.AddPopup(fereastra.pop("text"), MessageBox.TYPE_INFO, 20, "HdsCopieSetari", **fereastra)


if __name__ == "__main__":
	# from enigma2.sh: python3 -E -s -B .../Components/HdsCopieSetari.py boot
	sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	if len(sys.argv) > 1 and sys.argv[1] == "pornire":
		try:
			pornire()
		except Exception as eroare:
			_jurnal("pornirea s-a oprit: %s" % eroare.__class__.__name__)
	sys.exit(0)
