# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStandbyTv.py: HDMI output and TV while the receiver is in standby (config.hds_standby).
#
# HDMI output: /proc/stb/hdmi/output receives "off" / "on" (without "\n"); it reads empty, so output status is taken from
# the HDMI driver status, /proc/msp/hdmi0: PhyOutputEnable YES / NO (and RunStatus OPEN START / OPEN STOP).
#   - entering standby (Screens/Standby.py, after inStandby is set): first CEC to TV (if chosen), then
#     /proc/stb/power/vfd after the front display ("1" = display remains as is, "0" = display clears and subsequent
#     texts are not shown until "on"), then "off". A flag in /tmp (tmpfs) says the output is turned off by us.
#   - watchdog: the platform restarts the output by itself at every TV connection (turning on the TV lowers and
#     raises HPD), without considering "off". While standby is open and only after an "off" written by us, a eTimer reads
#     hdmi0 at PAZA_MS; if PhyOutputEnable is YES again, it writes vfd and "off" again. At most PAZA_LIMITA
#     rewrites per hour (a TV that does HPD in a loop does not keep the receiver busy), with a row in the log upon
#     exceeding. Without /proc/msp/hdmi0 (another receiver) there is no watchdog.
#   - exiting standby (Screens/Standby.py, before channel startup): guard stopped, "on" (only if "off" is
#     ours), flag deleted, then CEC (if chosen and wake-up is not from a timer) and a quick HdmiColors
#     look (Components/VideoOutput.py), so a YCbCr write falls in the same seconds as output startup.
#   - enigma2 startup (mytest.py): intent to update return to standby enters the existing queue early, with
#     HDMI off. Without this intent, the output left off by the previous instance is restarted.
#   - full shutdown (Screens/Standby.py, TryQuitMainloop with 1, right before quitMainloop; not at reboot): with
#     "Turn off TV (CEC)" chosen, the same message as at standby entry, then at most OPRIRE_ASTEAPTA_S until writing
#     finishes and OPRIRE_LINIE_S while the message leaves the wire (at enigma2 exit the node closes, and
#     close() stops CEC in the driver). From standby nothing: the TV received it at standby entry.
#
# CEC, written here over the /dev/hdmi_cec driver node (a single opener: close() stops CEC in the driver regardless of
# who else keeps it open, so nothing else from the image opens the node):
#   - open() starts CEC in the HDMI driver: the driver searches for a free logical address itself and announces
#     <Report Physical Address> to everyone; close() stops CEC;
#   - write(): [destination, length (code + parameters), code, parameters...], source is set by the driver; returns 0 when
#     CEC is not ready (message not sent, no error), otherwise number of bytes, without knowing if the TV confirmed;
#   - ioctl(fd, 0) clears the received message queue; ioctl(fd, 1, 4 bytes) gives [logical address, physical address (two
#     bytes), logical address];
#   - read(): a stream of bytes with received messages, records [destination, length (code + parameters), code,
#     parameters...]; the first byte is the destination (our address or 0x0F), who sent it is not known; read() returns 0
#     when there is nothing (does not block). poll() is not woken when a message arrives, so messages are read with
#     a eTimer (CITIRE_MS) while the node is open. On libreader family boards (V10, Octagon SF8008 and MINI: manufacturer
#     SDK driver hi_hdmicec) the driver behaves differently (measured on a Octagon SF8008 Supreme, 0.7.1):
#       - read() requesting more than one message (read(fd, 256)) returns EFAULT, writes to kernel log "hdmicec_read:
#         no enough data to receive" (kern.warn) and leaves the message in the queue: this way nothing was received, the
#         queue remained full, poll(0) always showed a message and reading at 100ms gave 10 rows per second;
#       - read() on empty queue waits for a message (ignores O_NONBLOCK; "hdmicec read: receive cmd error" when
#         interrupted), and open, poll, ioctl, write and close on the same node wait for it;
#       - poll(0) correctly shows if there is a message in the queue (nothing on empty queue, POLLIN|POLLPRI with a message);
#       - the first byte of the message is the one that sent it (0 = TV), and for messages to everyone. There,
#     a message is read only when poll(0) shows it, one by one: header (2 bytes), then its exact length; after each message
#     poll(0) again. No "control" reads when poll shows nothing: one would wait in the driver. Also there, the main thread
#     makes NO calls to the driver: on the main thread a read that waits would stop the interface. All calls on the node and reading
#     the address from /proc/msp/hdmi0_sink are made, one by one, by the CEC worker thread (FirCec); the main thread puts
#     requests in the queue and takes the ready results at the read steps, waiting at most CITIRE_ASTEAPTA_S
#     (the read step does not wait: it takes a clock after PRELUARE_MS). A call that does not return in CITIRE_BLOCATA_S,
#     with the worker thread still in the driver, stops CEC until it returns (nothing leaves
#     for the node, not even what was in the queue; the thread left in the driver is background and no one waits for it) and
#     appears on the web page as "not responding". 0.7.5 CEZ (lordjedy, SF8008: CEC stopped after a heavy zap, until
#     interface restart): the state of the worker thread is read from /proc/self/task/<tid>/wchan; in futex (GIL held by the main
#     thread at zap, queue) or running, CEC does not stop, only a "slow" row in the log; a returned call, however long it
#     took, no longer stops CEC; and stopped CEC resumes itself when the call from the driver returns ("resumed" row in
#     the CEC log, announcement leaves again). The physical address is remembered after the first good read. Name:
# the one written in settings (config.hds_standby.nume_tv) or, empty, the model read on the receiver (model= from
# /etc/hdsatelit-model, otherwise /usr/lib/enigma.info), simplified: no diacritics, ASCII only, without the first words
# (brand) if longer than NUME_MAX: "Amiko Viper 4K V20" -> "Viper 4K V20". /proc/stb/info/model is not used:
# the driver here provides a fake compatibility name. The HDMI SPD packet (source name in infoframe) is not
# sent: the driver only sends it with the attribute set by the platform daemon, which keeps
# it off. The node is always open on a receiver that has it: the receiver's name on the TV (HDMI input list)
# comes only via CEC. The part enabled by default is the minimum required for the name and does not change
# anything on the TV: after opening (ANUNT_MS) <Report Physical Address> 0x84 and <Set OSD Name> 0x47
# (repeated at ANUNT_REPETA_MS as long as CEC is not ready), the name again upon setting change, and responses
# only to queries sent to the receiver: <Give OSD Name> 0x46 -> name, <Give Physical Address> 0x83 -> 0x84,
# <Give Device Power Status> 0x8F -> <Report Power Status> 0x90 (on or standby), <Get CEC Version>
# <Give Device Vendor ID> 0x8C -> broadcast <Device Vendor ID> even before TV discovery (see LG exception below).
# Direct replies default to the TV (0) when the sender is unknown. A name query never changes power or routing.
# Source> never leave the name path. TV remote (setting "Control from TV remote", config.hds_standby.cec_telecomanda,
# Yes by default): <User Control Pressed> / <User Control Released> from the TV become receiver remote keys
# (TASTE_CEC: CEC code -> Viper Linux key code) on the usual key path (eRCMapper.inject), so they work in
# all screens and in the HbbTV app; same key again = repeat, and without repeat or release in ELIBERARE_MS
# Key releases itself. Short OK = OK; held OK for OK_LUNG_MS = "More keys" panel (ChoiceBox), with receiver keys
# not present on the TV remote and the key table (TextBox). TV power and volume are not sent to the receiver.
# <Menu Request> -> <Menu Status>; after each of our <Active Source>, <Menu Status> "activated" (receiver
# requests keys). CEC version: 1.4. TV compatibility: see COMPATIBILITATE_TV (vendor ID and link established
# via TV's own commands, while TV keys are enabled). Active source is determined ONLY from messages (Rsen from
# hdmi0 does not show the chosen input: it remains YES even while the TV is on
# its own source), with three states (Cec.activ): True = on us (<Set Stream Path> / <Routing Change> / <Routing
# Information> to our address, a key from the TV), False = known not to be (<Active Source> of someone else, other
# path, <Standby> from TV, our input in standby), None = unknown (at enigma2 startup, until a message arrives). After
# the first successful announcement, once, <Request Active Source> 0x85 to all: the device on screen (or TV, on its
# tuner) responds with <Active Source> and the state becomes False; without response it remains None. <Active Source>
# only when the TV shows our input: at the messages above, at <Request Active Source> if we are the source,
# at human-triggered wake-up if we were the source when entering standby and nothing else said otherwise in the
# meantime; at startup nothing. Does not turn on or move the TV. Logical address is chosen by the driver (Viper 4K
# V20: 4, playback; Octagon SF8008: 3, tuner); type from <Report Physical Address> is that of the address
# (TIP_DUPA_LOGICA, like OE-Alliance; 0.7.5 CEC2, previously always playback). While the setting is on, messages are
# read at CITIRE_RAPIDA_MS.
# Standby settings (Turn off TV, Turn on TV at wake-up) use the same node: <Standby> 0x36 to the TV upon
# entering standby and upon complete shutdown when the receiver is on screen OR unknown (0.7.5: previously
# only when known to be on screen, so after a boot without any TV key it only sent <Inactive Source> and the
# TV remained on, Wlad, forum 948); only when it is known that the TV shows something else, only <Inactive
# Source> 0x9D. <Image View On> 0x04 to the TV and <Active Source> 0x82 to all upon exit. Physical address:
# CECAddr from /proc/msp/hdmi0_sink (TV EDID), otherwise ioctl 1. TV ->
# receiver (0.7.5, wlad-sat request, forum 1209; like handle_tv_standby / handle_tv_wakeup from OE-Alliance,
# without new setting):
#   - receiver in standby and TV chooses its input (<Set Stream Path> / <Routing Change> / <Routing
#     Information> to our address, e.g., when turning on the TV to the receiver input or from the SIMPLINK
#     / Anynet+ list): receiver wakes up, while "Control via TV remote" is Yes (factory); 0.8.0 CRW0: setting
#     "Wake up receiver when TV chooses its input" (config.hds_standby.cec_trezire_cale, factory Yes) can stop
#     it: on No the receiver remains in standby, with "trezire_ignorata" row in the CEC log. At any exit from
#     standby, the row with the reason (noteazaTrezirea: POWER key, CEC and message, web, support, timer) in the
#     interface log, in the CEC log, in hds-zap.log and hds-hdmi.log, and in /api/standby-tv (ultima_trezire);
#   - TV turns off (<Standby> from TV, to all or to us) when the receiver was on screen or unknown: receiver also
#     enters standby, only with "Turn off TV (CEC)" selected (they turn off together). Not while the receiver
#     is already in standby, shutting down, or just woke up (TREZIT_PAUZA_S: TV still turns off), nor while
#     attempting to turn on the TV (at most APRINDERE_TERMEN_S; test on Viper 4K V20 + LG: the LG that had just
#     turned off sent <Standby> 23 s after wake-up, and the receiver woken by human enters standby by itself).
#   - the TV switches from the receiver to another input or to one of its apps (Wlad, forum 948 #2214: YouTube
#     on TV; like handle_tv_input + handle_tv_delaytime from OE-Alliance, but a single setting, Yes/No, "Standby
#     when TV switches to another source (CEC)", config.hds_standby.cec_alta_sursa, No from factory): <Active
#     Source> from someone else, <Set Stream Path> / <Routing Change> / <Routing Information> to another address,
#     as long as receiver was on screen (active True, a <Routing Change> originating from our address, or active None
#     and message is not the answer to our <Request Active Source> from the last RASPUNS_SURSA_S). Receiver enters
#     standby after ALTA_SURSA_PAUZA_S, only if TV hasn't switched back to receiver in the meantime (active still
#     False): a brief switch doesn't stop it. On entering standby only <Inactive Source> is sent (TV shows
#     something else, doesn't turn off). LG sends on switching to an app <Routing Change> 1.0.0.0 -> 0.0.0.0 and
#   <Active Source> 0.0.0.0. On libreader family the first byte of the message is the sender, so a message to
#   all doesn't have 0x0F: <Standby> is treated the same, whatever the first byte. Everything on the main thread
# (_received comes from _takes). TV power-on (0.7.5 b, Wlad, forum 948 #2116/#2118, V10 + LG: "I turned on receiver
# from complete off and TV didn't turn on"): with "Power on TV at wake (CEC)" selected, at human-initiated wake AND
# at real receiver power-on (system booted for at most PORNIRE_UPTIME_S, not UI restart, not wake from timer, not
# when UI starts in standby; first step after PORNIRE_DUPA_MS), <Image View On> + <Active Source> are sent again at
# APRINDERE_REPETA_MS (from second time also <Give Device Power Status>) until <Active Source> has been sent
# with our address and TV says it's on (<Report
# Power Status> on, a key press from it, selection of our input), or HDMI is up (Rsen YES), physical address is
# known and message has been sent; or until APRINDERE_TERMEN_S passes, receiver enters standby or TV shows
# another input. Rsen YES (and the two good sends without /proc/msp/hdmi0) don't stop power-on if TV replied after
# start that it's in standby or just turning on (<Report Power Status> 01/02/03): on LG of test receiver Rsen stays YES even
# with TV off (test on receiver), and power-on stopped after one send, with TV still off. On LG HPD
# drops ~5 s when TV turns on (AS5): a single message sent then would be lost. One log line at start
# and one at end (what was sent, how many times, why it stopped), and the "power-on" entry in the CEC log. TV vendor
# Trust the TV initiator for vendor identification. Destination-only nodes
# still need the SIMPLINK fallback for unsolicited announcements at startup.
#
# All reads and writes are captured; errors go to the log, at most JURNAL_PE_CHEIE lines of the same type. CEC log
# (Cec.jurnalCec, in memory, last JURNAL_CEC_MAX entries, read via jurnalCec() and /api/standby-tv?log=1):
# every message received and sent and every key passed on, with time; plus how many times the driver queue was cleared
# after an incomprehensible start (cleared). Shows what the TV sends on rapid presses, when keys arrive and where they are
# lost, without a second reader of the node (which would steal the messages). 0.7.5: same log (one
# state per line, then the last JURNAL_TMP_RANDURI entries) and in /tmp/hds-cec.txt, written at most once at JURNAL_TMP_MS
# after a new entry (tmpfs). Support reads it with the existing "read" operation (/tmp is in its pattern), so the CEC
# test is done at the user's home, without web, without SSH, without a new operation. 0.7.6 (CVZ): an announcement
# received identical to the previous entry (MESAJE_STRANSE: <Device Vendor ID>, <Report Physical Address>; same message,
# same destination, same data) does not create a new entry: the old entry receives repeat=N and last=time of the last one.
# A turned-off LG sends <Device Vendor ID> to everyone at ~10 s non-stop (Viper 4K V20, 15.11.2026), and the 200 lines of
# the file were filling up only with it in ~34 minutes. It is not a question for the receiver (LG does not send <Give
# Device Vendor ID>, and OE-Alliance does not respond to 0x87), so nothing extra is sent. PRF0212B (interface
# idle, 02.12.2026): on .129 the read clock was ticking 10 times per second while the TV keys are on (factory
# default), even without any message. On the standard node (not the libreader family, where the main thread does
# not touch the node) the read now also comes on demand: a eSocketNotifier on the node (poll, read) calls the step
# of reading when the driver has a message. The header above says that poll() was not woken on the board measured then,
# so the notifier must first prove itself: the clock remains at the previous interval (100 / 400 ms) until the
# notifier has brought EVENIMENT_PROBA messages on its own, without any missed message; only then does the
# clock move to CITIRE_LENTA_MS (safety net) and keys come instantly, without the clock. Data found by the clock resumes
# the test and the fast interval, without stopping the notifier: the 20 ms do not prove a poll round in a busy loop. Only
# EVENIMENT_GOALE wakeups in a row without anything to read stop the notifier (a poll that always shows data
# would spin the loop). Paths can be moved under a folder with HDS_PROBA_STANDBY_TV (emulator and PC tests). The file
# imports nothing from enigma2 at load: PC tests use it directly.

import errno
import io
import os
import re
import sys
import time
try:
	import unicodedata          # in the image it is in lib-dynload; without it, only the Romanian diacritics below
except ImportError:
	unicodedata = None

# Romanian letters (and s, t with cedilla, old spelling) without signs, when unicodedata is missing
FARA_DIACRITICE = dict((ord(a), b) for a, b in zip(
	u"\u0103\u00e2\u00ee\u0219\u021b\u015f\u0163\u0102\u00c2\u00ce\u0218\u021a\u015e\u0162", u"aaiststAAISTST"))

IESIRE_REL = "/proc/stb/hdmi/output"
VFD_REL = "/proc/stb/power/vfd"
HDMI0_REL = "/proc/msp/hdmi0"
SINK_REL = "/proc/msp/hdmi0_sink"
CEC_REL = "/dev/hdmi_cec"
CEC_AML_REL = "/dev/cec"
CEC_DREAM_REL = "/dev/misc/hdmi_cec0"   # Dreambox (DM900/DM920): different node, only ioctl (NodCecDream, below)
SEMN_REL = "/tmp/hds-hdmi-oprit"
MODEL_REL = "/etc/hdsatelit-model"
ENIGMA_INFO_REL = "/usr/lib/enigma.info"
JURNAL_TMP_REL = "/tmp/hds-cec.txt"     # CEC log also for support ("read" op), in tmpfs

OPRIRE_ASTEAPTA_S = 0.5     # complete shutdown: how long the CEC write (CEC work thread) waits before quitMainloop
OPRIRE_LINIE_S = 0.35       # ... and then how long messages take on the wire: 0.7.5 CEC4, two <Standby> (to TV and
                            # to all), ~52 ms on wire each + 17 ms pause, plus retries of ~60 ms; on SF8008 write()
                            # returns in 0-18 ms, before the message leaves (measured on SF8008, ms= in "sent" row)
TEXT_OPRIRE_S = 1.0         # 0.7.7 (OSD): "Receiver is shutting down..." (Screens/Standby.py) stays on screen at least this
                            # long before "off" on HDMI; the CEC time above is included in it. CEC can turn off the TV earlier.
PAZA_MS = 2500
STANDBY_PORNIRE_VALABIL_S = 600  # maximum age of tmpfs intent, not a boot delay
PAZA_LIMITA = 30            # rewrites of "off" on the hour
CULORI_DUPA_MS = 2000       # HdmiColors check after "on"
SURSA_DUPA_TREZIRE_MS = 6000  # after wake-up: <Active Source> again (if we were the source), when the image has started
NUME_DUPA_MS = 2000         # new name goes to the TV at this long after the last setting change
ANUNT_MS = 3000             # CEC announcement after opening the node
ANUNT_REPETA_MS = 5000      # announcement again while CEC is not ready (write = 0)
ANUNT_INCERCARI = 12
CITIRE_MS = 400             # reading received messages, while the node is open
CITIRI_PE_PAS = 8
CITIRE_SIGURA_MS = 5000     # only reading on the main thread with poll (inFir=False, tests): a read even when poll(0) shows
                            # nothing; on the CEC work thread (libreader family) no: there a read on an empty queue
                            # waits in the driver
CITIRE_ASTEAPTA_S = 0.01    # libreader family: how long the main thread waits for a request put to the free CEC work
                            # thread (writes, opening, addresses: their result goes to the caller)
PRELUARE_MS = 10            # libreader family: the read step does not wait; its result is taken by a clock after this long
CITIRE_BLOCATA_S = 1.0      # libreader family: a call in the driver that does not return in this long stops CEC (only while the
                            # work thread is actually in the driver, by wchan; CEC resumes itself when the call returns)
VERIFICA_FIR_S = 0.3        # at most one read of the work thread state (wchan) at this long, while a call is long
FIR_STARE_REL = "/proc/self/task/%d/stat"
FIR_WCHAN_REL = "/proc/self/task/%d/wchan"
JURNAL_PE_CHEIE = 5
JURNAL_APASARI_S = 60       # Separate, renewable budget for key presses in the interface log.
JURNAL_CEC_MAX = 500        # CEC log entries kept in memory (oldest ones exit)
JURNAL_TMP_MS = 2000        # CEC log in JURNAL_TMP_REL: at most one write at this long after a new entry
JURNAL_TMP_RANDURI = 200    # last N entries in file
MESAJE_STRANSE = ("device_vendor_id", "report_physical_address")   # identically repeated announcements: one entry, repeated=N

NUME_MAX = 14               # <Set OSD Name>: max 14 ASCII characters
NUME_REZERVA = "HD Satelit"

CEC_TV = 0x00
CEC_TOTI = 0x0F
CEC_LOGICA_IMPLICITA = 0x04  # Playback 1, the address usually assigned by the driver
CEC_LUNGIME_MAX = 16         # opcode + max 14 parameters (a CEC message has max 16 bytes)
CEC_FEATURE_ABORT = 0x00
CEC_IMAGE_VIEW_ON = 0x04
CEC_STANDBY = 0x36
CEC_GIVE_OSD_NAME = 0x46
CEC_SET_OSD_NAME = 0x47
CEC_ACTIVE_SOURCE = 0x82
CEC_GIVE_PHYSICAL_ADDRESS = 0x83
CEC_REPORT_PHYSICAL_ADDRESS = 0x84
CEC_GIVE_DEVICE_VENDOR_ID = 0x8C
CEC_GIVE_DEVICE_POWER_STATUS = 0x8F
CEC_REPORT_POWER_STATUS = 0x90
CEC_INACTIVE_SOURCE = 0x9D
CEC_CEC_VERSION = 0x9E
CEC_GET_CEC_VERSION = 0x9F
CEC_TIP_PLAYBACK = 0x04
CEC_USER_CONTROL_PRESSED = 0x44
CEC_USER_CONTROL_RELEASED = 0x45
CEC_BARA_SUNET = 0x05        # Audio System
# volume sent via CEC (setting "Volume and MUTE via CEC", config.hds_standby.cec_volum, Not factory default): receiver
# keys (KEY_VOLUMEUP, KEY_VOLUMEDOWN, KEY_MUTE) -> <User Control Pressed> code (Volume Up, Volume Down, Mute), like
# volume_forwarding in OE-Alliance; with setting enabled and CEC active, receiver volume no longer changes
VOLUM_TASTE = {115: 0x41, 114: 0x42, 113: 0x43}
# device type by logical address (CEC standard: 1, 2, 9 recording; 3, 6, 7, 10 tuner; 4, 8, 11 playback; 5 audio). CEC2:
# driver selects logical address itself (on Octagon SF8008: 3, i.e., tuner; on Viper 4K V20: 4), and <Report Physical
# Address> always sent playback type; OE-Alliance sends the type provided by the driver, so for them, address and type match.
TIP_DUPA_LOGICA = {1: 0x01, 2: 0x01, 9: 0x01, 3: 0x03, 6: 0x03, 7: 0x03, 10: 0x03, 4: 0x04, 8: 0x04, 11: 0x04, 5: 0x05}
CEC_VERSIUNE_14 = 0x05
CEC_PORNIT = 0x00
CEC_IN_STANDBY = 0x01
CEC_SPRE_PORNIT = 0x02       # <Report Power Status>: transitioning to on
CEC_MOTIV_COD_NECUNOSCUT = 0x00
CEC_GOLESTE = 0
CEC_ADRESA = 1
CEC_DEVICE_VENDOR_ID = 0x87
CEC_VENDOR_COMMAND = 0x89
CEC_VENDOR_COMMAND_WITH_ID = 0xA0
CEC_GIVE_DECK_STATUS = 0x1A
CEC_DECK_STATUS = 0x1B
CEC_CASETA_ALTA = 0x1F       # <Deck Status>: "other status"
CEC_STARE_CERUTA = (0x01, 0x03)   # <Give Deck Status>: "on", "once" (no response for "off")

# TV compatibility. Some TVs send remote control keys only to a device they have linked via their own
# commands (<Vendor Command>). For these: at <Give Device Vendor ID> we respond with the TV code, and to
# its commands with the responses below (tested on a real TV). TV code: the first <Device Vendor ID> received
# within COD_TV_ASTEPTARE_S after our query to it. LG link (SIMPLINK) only with setting
# "LG SIMPLINK link (all keys)" (config.hds_standby.cec_lg_simplink, Not factory default): an LG receiving its
# code from the receiver adds it to the input list as an LG device ("LG DVD Player", the universal remote device
# found automatically, with LG brand and DVD type) and no longer shows the receiver's name (seen in the LG
# input list next to the test receiver, HDMI 1; Octagon without link, on HDMI 3, appeared with its own name). Without
# setting: <Feature Abort> to <Give Device Vendor ID> and no response to LG commands, so the real name
# and basic LG remote keys (arrows, OK, back; the rest from the "More keys" panel, OK held down).
COMPATIBILITATE_TV = {
	b"\x00\xe0\x91": "lg",       # LG Electronics (IEEE register: 00-E0-91; sent by TV over cable)
}
TREZIT_PAUZA_S = 10.0        # after receiver wakeup, a <Standby> from the TV no longer puts it into standby
ALTA_SURSA_PAUZA_S = 60.0    # TV on another source for this long: receiver enters standby (cec_alta_sursa)
RASPUNS_SURSA_S = 5.0        # an <Active Source> received after our <Request Active Source> is the response, not a switch
# 0.7.5 CEC2 (tamiciav7, LinuxSat 164155, Octagon SF8008 + Samsung UE46F6500, Anynet+: TV remained on at standby):
SURSA_AMANATA_S = 30.0       # a source message (<Active Source>, <Set Stream Path>, <Routing ...>) received while our physical address
                             # was not yet known is retried when the address arrives, at most this long after; before, any address
                             # seemed "other" (even our own), active became False and at standby only <Inactive Source> was sent
STANDBY_INAINTE_DE_HDMI_S = 0.5  # standby entry: how long to wait for <Standby> (CEC worker thread) before turning off HDMI output
COD_FARA_PRODUCATOR = b"\x00\x00\x00"  # Generic receiver ID, independent of TV discovery.
COD_TV_ASTEPTARE_S = 2.0
ANYNET_MENIU_S = 2.0         # Only match a prompt power reply during input selection.
APRINDERE_REPETA_MS = 3000   # TV power on: step (Image View On + Active Source again)
APRINDERE_TERMEN_S = 45.0    # ... at most this long from the start
PORNIRE_DUPA_MS = 4000       # at receiver startup, the first power-on step after this long (CEC node and address)
PORNIRE_UPTIME_S = 300.0     # “receiver startup” = system on for at most this long (not interface restart)
COD_TV_REINTREBARE_S = 60.0
LEGATURA_INCEPUT, LEGATURA_CONFIRMARE, LEGATURA_PORNIRE, LEGATURA_CERERE, LEGATURA_MOD = 0x01, 0x02, 0x03, 0x04, 0x05
LEGATURA_RECONECTARE, LEGATURA_STARE = 0x0B, 0xA0
LEGATURA_TIP = 0x05          # in confirmation of the start of the link

NUME_MESAJ = {CEC_STANDBY: "standby", CEC_INACTIVE_SOURCE: "inactive_source", CEC_IMAGE_VIEW_ON: "image_view_on",
	CEC_ACTIVE_SOURCE: "active_source", CEC_REPORT_PHYSICAL_ADDRESS: "report_physical_address",
	CEC_SET_OSD_NAME: "set_osd_name", CEC_GIVE_OSD_NAME: "give_osd_name",
	CEC_GIVE_PHYSICAL_ADDRESS: "give_physical_address", CEC_GIVE_DEVICE_VENDOR_ID: "give_device_vendor_id",
	CEC_GIVE_DEVICE_POWER_STATUS: "give_device_power_status", CEC_REPORT_POWER_STATUS: "report_power_status",
	CEC_GET_CEC_VERSION: "get_cec_version", CEC_CEC_VERSION: "cec_version", CEC_FEATURE_ABORT: "feature_abort",
	0x80: "routing_change", 0x85: "request_active_source", 0x86: "set_stream_path", 0x87: "device_vendor_id",
	0x44: "user_control_pressed", 0x45: "user_control_released", 0x81: "routing_information",
	0x8D: "menu_request", 0x8E: "menu_status", 0x89: "vendor_command", 0xA0: "vendor_command_with_id",
	0x1A: "give_deck_status", 0x1B: "deck_status"}

# ---------------------------------------------------------------- TV remote via CEC

CITIRE_RAPIDA_MS = 100      # reading while the TV remote is on (keys respond quickly)
CITIRE_LENTA_MS = 2000      # PRF0212B: read clock when driver announces messages (notifier proved)
EVENIMENT_PROBA = 3         # PRF0212B: messages brought by notifier, without any missed, before the clock slows down
EVENIMENT_GOALE = 5         # PRF0212B: consecutive wakeups with nothing to read after which the notifier stops
VERIFICARE_NOTIFICARE_MS = 20   # delay for notifier, then backup read even if loop was busy
ELIBERARE_MS = 600          # a key without repeat or release for this long is considered released (standard: 550 ms)
OK_LUNG_MS = 900            # OK held for this long on TV remote opens "More keys" panel
STEAG_APASARE, STEAG_RIDICARE, STEAG_REPETARE = 0, 1, 2
CEC_USER_CONTROL_PRESSED = 0x44
CEC_USER_CONTROL_RELEASED = 0x45
CEC_ROUTING_CHANGE = 0x80
CEC_ROUTING_INFORMATION = 0x81
CEC_REQUEST_ACTIVE_SOURCE = 0x85
CEC_SET_STREAM_PATH = 0x86
CEC_MENU_REQUEST = 0x8D
CEC_MENU_STATUS = 0x8E
CEC_MENU_ACTIV = 0x00
CEC_MENU_INACTIV = 0x01
CEC_MENU_INTREBARE = 0x02
CEC_UI_SELECT = 0x00

# The libreader node omits the destination. Infer it only for opcodes with
# a single addressing mode. Standby and vendor commands with ID allow both.
CEC_DIFUZATE = (CEC_ACTIVE_SOURCE, CEC_REQUEST_ACTIVE_SOURCE, CEC_SET_STREAM_PATH,
	CEC_ROUTING_CHANGE, CEC_ROUTING_INFORMATION, CEC_REPORT_PHYSICAL_ADDRESS, CEC_DEVICE_VENDOR_ID)
CEC_DIRECTE = (CEC_GIVE_OSD_NAME, CEC_SET_OSD_NAME, CEC_GIVE_PHYSICAL_ADDRESS, CEC_GIVE_DEVICE_VENDOR_ID,
	CEC_GIVE_DEVICE_POWER_STATUS, CEC_GET_CEC_VERSION, CEC_CEC_VERSION, CEC_FEATURE_ABORT, CEC_INACTIVE_SOURCE,
	CEC_USER_CONTROL_PRESSED, CEC_USER_CONTROL_RELEASED, CEC_MENU_REQUEST, CEC_MENU_STATUS,
	CEC_VENDOR_COMMAND, CEC_GIVE_DECK_STATUS, CEC_DECK_STATUS, CEC_IMAGE_VIEW_ON)

# receiver remote keys (Linux codes, as in Components/HdsTelecomenziDate.BUTOANE_VIPER)
T_OK, T_SUS, T_JOS, T_STANGA, T_DREAPTA = 352, 103, 108, 105, 106
T_MENU, T_EXIT, T_EPG, T_INFO, T_AUDIO, T_TTX, T_SUBT, T_HELP, T_FAV = 139, 174, 365, 358, 392, 388, 370, 138, 364
T_CH_PLUS, T_CH_MINUS, T_ANTERIOR, T_URMATOR = 402, 403, 412, 407
T_ROSU, T_VERDE, T_GALBEN, T_ALBASTRU = 398, 399, 400, 401
T_REDARE, T_PAUZA, T_STOP, T_INREGISTRARE = 207, 119, 128, 167
T_DERULARE_INAPOI, T_DERULARE_INAINTE, T_SALT_INAPOI, T_SALT_INAINTE = 168, 208, 165, 163
T_EMC, T_MPLAY, T_PORTAL, T_TIMER, T_TV, T_RADIO = 393, 395, 150, 359, 377, 385
T_ECRAN1, T_ECRAN2, T_ECRAN3 = 373, 227, 438
T_CIFRE = (11, 2, 3, 4, 5, 6, 7, 8, 9, 10)          # 0, 1, ... 9

# code from <User Control Pressed> (HDMI-CEC 1.4 standard, code table) -> receiver key. Power, volume
# and MUTE are not here: the TV (or soundbar) handles them, and power does not put the receiver in standby.
TASTE_CEC = {
	0x00: T_OK,             # Select
	0x01: T_SUS, 0x02: T_JOS, 0x03: T_STANGA, 0x04: T_DREAPTA,
	0x09: T_MENU,           # Root Menu
	0x0A: T_MENU,           # Setup Menu
	0x0B: T_EMC,            # Contents Menu: recordings
	0x0C: T_FAV,            # Favorite Menu
	0x0D: T_EXIT,           # Exit (BACK on TV remotes)
	0x2B: T_OK,             # Enter
	0x30: T_CH_PLUS, 0x31: T_CH_MINUS,
	0x32: T_ANTERIOR,       # Previous Channel: previous channel
	0x33: T_AUDIO,          # Sound Select
	0x35: T_INFO,           # Display Information
	0x36: T_HELP,
	0x44: T_REDARE, 0x45: T_STOP, 0x46: T_PAUZA, 0x47: T_INREGISTRARE,
	0x48: T_DERULARE_INAPOI, 0x49: T_DERULARE_INAINTE,
	0x4B: T_SALT_INAINTE,   # Forward
	0x4C: T_SALT_INAPOI,    # Backward
	0x51: T_SUBT,           # Sub Picture
	0x53: T_EPG,            # Electronic Program Guide
	0x60: T_REDARE,         # Play Function
	0x61: T_PAUZA,          # Pause-Play Function
	0x62: T_INREGISTRARE,   # Record Function
	0x64: T_STOP,           # Stop Function
	0x71: T_ALBASTRU,       # F1 (Blue)
	0x72: T_ROSU,           # F2 (Red)
	0x73: T_VERDE,          # F3 (Green)
	0x74: T_GALBEN,         # F4 (Yellow)
	0x76: T_TTX,            # Data
}
for _i, _cod in enumerate(T_CIFRE):
	TASTE_CEC[0x20 + _i] = _cod

# "More keys" panel (OK held on TV remote): all receiver keys except those every TV
# remote has (arrows, OK, digits, CH+ / CH-) and those of the TV (POWER, VOL, MUTE),
# in the order on the receiver remote
PANOU_TASTE = (T_MENU, T_EXIT, T_ECRAN1, T_ECRAN2, T_ECRAN3, T_ANTERIOR, T_URMATOR, T_EPG, T_INFO, T_AUDIO, T_TTX, T_SUBT,
	T_ROSU, T_VERDE, T_GALBEN, T_ALBASTRU, T_EMC, T_PORTAL, T_MPLAY, T_TIMER, T_SALT_INAPOI, T_DERULARE_INAPOI,
	T_DERULARE_INAINTE, T_SALT_INAINTE, T_PAUZA, T_STOP, T_REDARE, T_INREGISTRARE, T_TV, T_HELP, T_FAV, T_RADIO)
# receiver keys handled by the TV (not sent to receiver via CEC)
TASTE_TELEVIZOR = (116, 113, 115, 114)          # POWER, MUTE, VOL+, VOL-

RADACINA = None
IESIRE = VFD = HDMI0 = SINK = CEC = SEMN = MODEL = ENIGMA_INFO = JURNAL_TMP = None


def folosesteRadacina(radacina=None):
	"""Driver paths; `radacina` (or HDS_PROBA_STANDBY_TV) moves all paths under one folder."""
	global RADACINA, IESIRE, VFD, HDMI0, SINK, CEC, SEMN, MODEL, ENIGMA_INFO, JURNAL_TMP, CEC_DREAM, CEC_AML
	if radacina is None:
		radacina = os.environ.get("HDS_PROBA_STANDBY_TV") or ""
	RADACINA = radacina.rstrip("/\\")
	if "_TV_STINS" in globals():
		_TV_STINS[:] = [None, False]

	def p(rel):
		return RADACINA + rel if RADACINA else rel
	IESIRE, VFD, HDMI0, SINK, CEC, SEMN = (p(IESIRE_REL), p(VFD_REL), p(HDMI0_REL), p(SINK_REL), p(CEC_REL),
		p(SEMN_REL))
	MODEL, ENIGMA_INFO, JURNAL_TMP = p(MODEL_REL), p(ENIGMA_INFO_REL), p(JURNAL_TMP_REL)
	# Prefer the existing drivers. AOCEC exposes a separate character device and sysfs class.
	clasic = os.path.exists(CEC)
	CEC_DREAM = not clasic and os.path.exists(p(CEC_DREAM_REL))
	CEC_AML = not (clasic or CEC_DREAM) and os.path.exists(p(CEC_AML_REL)) and os.path.isdir(p("/sys/class/cec"))
	if CEC_DREAM:
		CEC = p(CEC_DREAM_REL)
	elif CEC_AML:
		CEC = p(CEC_AML_REL)


folosesteRadacina()

_SPUSE = {}


def _jurnal(text, cheie=None):
	"""A log line (ASCII); with `cheie`, at most JURNAL_PE_CHEIE lines of that type per boot."""
	if cheie is not None:
		n = _SPUSE.get(cheie, 0) + 1
		_SPUSE[cheie] = n
		if n > JURNAL_PE_CHEIE:
			return
		if n == JURNAL_PE_CHEIE:
			text += " (mai departe nu se mai scrie)"
	try:
		print("[HdsStandbyTv] %s" % text)
	except Exception:
		pass


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def citeste_direct(cale):
	"""Text of a small file (/proc), or None."""
	try:
		with io.open(cale, "r", encoding="latin-1") as f:
			return f.read()
	except (IOError, OSError, ValueError):
		return None


def citeste(cale):
	"""Like citeste_direct; reads driver files (/proc/msp, /proc/hisi) on the background thread."""
	return _procFundal(citeste_direct, cale)


def scrie(cale, valoare, cheie=None):
	"""Writes `valoare` without "\\n"; True if successful. Error goes to log (limited by `cheie`)."""
	try:
		with io.open(cale, "w", encoding="ascii") as f:
			f.write(u"%s" % valoare)
		return True
	except (IOError, OSError, ValueError) as e:
		_jurnal("nu pot scrie %s in %s: %s" % (valoare, cale, e), cheie or ("scrie", cale))
		return False


def camp(text, cheie):
	"""First value of `cheie` in a /proc/msp text ("Key : value", one or two pairs per line)."""
	if not text:
		return None
	m = re.search(r"(?:^|\s)%s\s*:\s*(\S+(?: (?:START|STOP))?)" % re.escape(cheie), text, re.M)
	return m.group(1) if m else None


def iesirePornita(text=None):
	"""True / False based on PhyOutputEnable from hdmi0 (read now if `text` is None); None without file or field."""
	if text is None:
		if _mesonActiv():
			from Components import HdsIesireMeson
			return HdsIesireMeson.iesirePornita(RADACINA)
		text = citeste(HDMI0)
	v = camp(text, "PhyOutputEnable")
	if v is None:
		return None
	return v.upper() == "YES"


def tvPeIntrare(text=None):
	"""Rsen from hdmi0: True = TV holds termination on our link (on); False = off or no termination;
	None = unknown. Does NOT show chosen input (remains YES even while TV is on its own source), so it is
	not used for active source."""
	if text is None:
		text = citeste(HDMI0)
	v = camp(text, "Rsen")
	if v is None:
		return None
	return v.upper() == "YES"


# tvStins: hdmi0 read at most once every this many seconds; (time of last read on monotonic clock, response)
TV_STINS_S = 5.0
TV_CEC_EXPIRA_S = 90.0
TV_CEC_INTREABA_S = 30.0
_TV_STINS = [None, False]


def tvStins(acum=None):
	"""True only when HDMI driver is certain the TV does not hold the link with the receiver (Rsen NO: off
	or in standby, or cable unplugged); False when on or unknown (no file or field, e.g., in emulator).
	For work that is useless with screen off (subtitle recognition and translation). Read at most once
	every TV_STINS_S seconds."""
	if acum is None:
		acum = time.monotonic()
	# CEC can confirm standby even with Rsen YES; some boards have no MSP. We use
	# only the already started reader, without another descriptor or request from this call.
	stins = None
	cec = getattr(_tv, "cec", None)
	if cec is not None and getattr(cec, "radacinaPutereTv", None) == RADACINA:
		cec.putereTvConsumataLa = cec.ceasLucru()
		cand = getattr(cec, "putereTvLa", None)
		if cand is not None and 0 <= cec.ceasLucru() - cand < TV_CEC_EXPIRA_S:
			stins = getattr(cec, "putereTvStinsa", None)
	if _TV_STINS[0] is None or acum < _TV_STINS[0] or acum - _TV_STINS[0] >= TV_STINS_S:
		_TV_STINS[0] = acum
		_TV_STINS[1] = tvPeIntrare() is False
	return _TV_STINS[1] or stins is True


def seUitaPrinEcran():
	"""True while somebody has the screen of the receiver open on another television or device (/ecran, HD Satelit Mirror). The one
	place that says it: the count of its open pages (HdsWebControl/osd_flux.py), nothing is loaded or kept for it here."""
	F = sys.modules.get("Plugins.Extensions.HdsWebControl.osd_flux")
	return bool(F is not None and F._FLUX and F._FLUX[0].pagini())


def nimeniNuSeUita():
	"""The TV is off and nobody has the screen open elsewhere: what is only read on the screen (translation, recognition of the
	subtitles) is not worth its work. The voices and CEC ask tvStins: they are about the TV itself."""
	return tvStins() and not seUitaPrinEcran()


def contorHpd(text=None):
	"""Connections seen by driver (HPD column in WR row of event table), or None."""
	if text is None:
		text = citeste(HDMI0)
	if not text:
		return None
	cap = re.search(r"^\s*CNT\|(.*)$", text, re.M)
	wr = re.search(r"^\s*WR:\|(.*)$", text, re.M)
	if not cap or not wr:
		return None
	nume = [x.strip() for x in cap.group(1).split("|")]
	valori = [x.strip() for x in wr.group(1).split("|")]
	try:
		return int(valori[nume.index("HPD")])
	except (ValueError, IndexError):
		return None


def adresaDinSink(text=None):
	"""Receiver physical address from TV EDID (CECAddr „03.00.00.00” = 3.0.0.0), as two bytes, or None
	(invalid EDID, address 0.0.0.0, missing file)."""
	if text is None:
		text = citeste(SINK)
	valid = camp(text, "CECAddrIsValid")
	if valid is not None and valid.upper() != "YES":
		return None
	v = camp(text, "CECAddr")
	if not v:
		return None
	parti = v.split(".")
	try:
		cifre = [int(x, 16) for x in parti]
	except ValueError:
		return None
	if len(cifre) != 4 or any(c < 0 or c > 15 for c in cifre) or not any(cifre):
		return None
	return bytes(bytearray([(cifre[0] << 4) | cifre[1], (cifre[2] << 4) | cifre[3]]))


def textAdresa(adresa):
	if not adresa or len(adresa) != 2:
		return None
	a, b = bytearray(adresa)
	return "%d.%d.%d.%d" % (a >> 4, a & 15, b >> 4, b & 15)


def cadru(destinatie, cod, parametri=b""):
	"""Bytes for write(): [destination, length (opcode + parameters), opcode, parameters...]."""
	parametri = bytes(bytearray(parametri))
	return bytes(bytearray([destinatie & 0x0F, 1 + len(parametri), cod & 0xFF])) + parametri


def hexa(date):
	return " ".join("%02x" % x for x in bytearray(date))


# ---------------------------------------------------------------- name on TV

def textAscii(text):
	"""`text` without diacritics, only printable ASCII characters (others become space), spaces collapsed."""
	if not text:
		return u""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	text = u"%s" % text
	if unicodedata is not None:
		text = u"".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
	else:
		text = text.translate(FARA_DIACRITICE)
	rez = [c if 0x20 <= ord(c) <= 0x7E else u" " for c in text]
	return u" ".join(u"".join(rez).split())


def simplificaModel(model, maxim=NUME_MAX):
	"""Model that fits in `maximum` characters: without diacritics, without first words (brand) if too long, then
	truncated. "Amiko Viper 4K V20" -> "Viper 4K V20"."""
	cuvinte = [c for c in textAscii(model).split(u" ") if c]
	while len(cuvinte) > 1 and len(u" ".join(cuvinte)) > maxim:
		cuvinte.pop(0)
	return u" ".join(cuvinte)[:maxim].strip()


def _valoareDin(text, chei):
	"""First value of one of `chei` (in their order) in a key=value text, without quotes; "" if missing."""
	gasite = {}
	for rand in (text or u"").splitlines():
		rand = rand.strip()
		if not rand or rand.startswith(u"#") or u"=" not in rand:
			continue
		k, v = rand.split(u"=", 1)
		k = k.strip().lower()
		if k in chei and k not in gasite:
			gasite[k] = v.strip().strip(u"'\"").strip()
	for k in chei:
		if gasite.get(k):
			return gasite[k]
	return u""


def areDate(fd):
	"""True when driver has a message in queue (poll with time 0), False when not, None when poll() doesn't work on node"""
	try:
		import select
		p = select.poll()
		p.register(fd, select.POLLIN | select.POLLPRI)
		r = p.poll(0)
		return bool(r) and any(ev & (select.POLLIN | select.POLLPRI) for _f, ev in r)
	except Exception:
		return None


def citireDupaPoll():
	"""True on boards whose CEC driver writes to kernel log on every empty read (libreader family)"""
	try:
		try:
			from Components import HdsPlatforma
		except ImportError:  # PC tests: module loaded alone, from the Components folder
			import HdsPlatforma
		return bool(HdsPlatforma.familiaLibreader())
	except Exception:
		return False


def modelReceptor():
	"""Model read on receiver: model= from /etc/hdsatelit-model (written by image recipe), otherwise displaymodel
	or model from /usr/lib/enigma.info; "" if unknown."""
	for cale, chei in ((MODEL, ("model",)), (ENIGMA_INFO, ("displaymodel", "model"))):
		try:
			with io.open(cale, "r", encoding="utf-8", errors="replace") as f:
				text = f.read(16384)
		except (IOError, OSError, ValueError):
			continue
		v = _valoareDin(text, chei)
		if v:
			return v
	return u""


def numeImplicit():
	"""Name when setting is empty: simplified model, otherwise "HD Satelit"."""
	return simplificaModel(modelReceptor()) or NUME_REZERVA


def numeAles(text):
	"""Name written by human, as received by TV: without diacritics, max NUME_MAX; "" if empty."""
	return textAscii(text)[:NUME_MAX].strip()


def numeTv(text=None):
	"""Name sent to TV: the one from settings or, if empty, numeImplicit()."""
	if text is None:
		try:
			text = _cfg().nume_tv.value
		except Exception:
			text = u""
	return numeAles(text) or numeImplicit()


def _inStandby():
	import sys
	m = sys.modules.get("Screens.Standby")
	return getattr(m, "inStandby", None) is not None


def _seOpreste():
	"""True while the shutdown / reboot window (TryQuitMainloop) is open."""
	import sys
	m = sys.modules.get("Screens.Standby")
	return bool(getattr(m, "inTryQuitMainloop", False))


def _uptime():
	"""Seconds since system boot (/proc/uptime), or None."""
	if not RADACINA:
		try:
			return time.clock_gettime(time.CLOCK_BOOTTIME)
		except (AttributeError, OSError, ValueError):
			pass
	try:
		with io.open((RADACINA or "") + "/proc/uptime", "r", encoding="ascii") as f:
			return float(f.read(64).split()[0])
	except Exception:
		return None


def _trezitDeCeas():
	"""True when receiver started itself, from clock (timer); reading kept by Tools.StbHardware."""
	try:
		from Tools.StbHardware import getFPWasTimerWakeup
		return bool(getFPWasTimerWakeup())
	except Exception:
		return False


def _standbyReceptor():
	"""Receiver in standby, like POWER key: via notification queue (a window open on TV is not broken; at
	wakeup Screens/Standby.stergeStandbyDinCoada removes a remaining request)."""
	if _inStandby():
		return False
	from Tools import Notifications
	from Screens.Standby import Standby
	if any(n[1] is Standby for n in Notifications.notifications):
		return False
	Notifications.AddNotification(Standby)
	return True


def _trezesteReceptorul():
	"""Exit from standby, like POWER key on standby screen."""
	import sys
	m = sys.modules.get("Screens.Standby")
	ecran = getattr(m, "inStandby", None)
	if ecran is None:
		tv = _tv
		if tv is not None and tv._standbyPornire:
			tv.laIesire()
			return True
		return False
	ecran.Power()
	return True


# the page /ecran (HdsWebControl/ecran_web.py) shows the receiver on ANOTHER television: the one connected to it is neither turned on
# nor off. Only for the next exit or entry, and only if it comes at once.
FARA_TV_S = 5.0


def trezesteFaraTv(motiv):
	"""Exit from standby without turning the TV on. -> True when the receiver was in standby."""
	tv = instanta()
	motivTrezire(motiv)
	tv.faraTvLa = time.monotonic()
	return _trezesteReceptorul()


def standbyFaraTv():
	"""Standby without turning the TV off. -> True when it was asked for."""
	instanta().faraTvLa = time.monotonic()
	return _standbyReceptor()


def _faTimer(functie):
	from enigma import eTimer
	t = eTimer()
	t.callback.append(functie)
	return t


_POLLIN, _POLLPRI = 0x001, 0x002   # Linux values of poll() (eSocketNotifier passes them to kernel)


def _faNotificator(fd, functie):
	"""PRF0212B: function(what) on main thread when `fd` node has something to read (poll, POLLIN or
	POLLPRI). Both events remain for different drivers; on ZGEMMA H8.2H Plus messages wake POLLIN. A read done by
	clock before notifier does not prove driver doesn't announce messages."""
	from enigma import eSocketNotifier
	n = eSocketNotifier(fd, _POLLIN | _POLLPRI)
	n.callback.append(functie)
	return n


# ---------------------------------------------------------------- settings

_disponibilitate = None
_disponibilitateCai = None
_disponibilitateDate = None
_disponibilitateLa = -1000.0


def _mesonActiv():
	try:
		from Components import HdsIesireMeson
	except ImportError:
		return False
	return HdsIesireMeson.activ(RADACINA or "")


def _areIesire():
	return os.path.exists(IESIRE) or _mesonActiv()


def _noduriDisponibile(cai):
	return cai, (os.path.exists(cai[0]) or _mesonActiv(), os.path.exists(cai[1]))


def _puneDisponibilitatea(date, eroare=None):
	global _disponibilitateDate
	if eroare is not None:
		_jurnal("detectarea nodurilor: %s" % eroare)
		return
	if date[0] != _disponibilitateCai:
		return
	_disponibilitateDate = date
	from Components.SystemInfo import SystemInfo
	a, b = date[1]
	SystemInfo.update(HdsHdmiStandby=a, HdsCec=b, HdsStandbyTv=a or b)


def _pregatesteDisponibilitatea():
	global _disponibilitate, _disponibilitateCai, _disponibilitateDate, _disponibilitateLa
	cai = (IESIRE, CEC)
	if _disponibilitateDate is not None and _disponibilitateDate[0] == cai:
		_puneDisponibilitatea(_disponibilitateDate)
		return
	if _disponibilitateCai != cai:
		if _disponibilitate is not None:
			_disponibilitate.inchide()
		_disponibilitate = None
		_disponibilitateCai = cai
		_disponibilitateLa = -1000.0
	if _disponibilitate is not None and _disponibilitate.cerere is not None:
		return
	if time.monotonic() - _disponibilitateLa < 1.0:
		return
	_disponibilitateLa = time.monotonic()
	try:
		if _disponibilitate is None:
			from Components.HdsDateFundal import Citire
			_disponibilitate = Citire(_noduriDisponibile, _puneDisponibilitatea)
	except (ImportError, AttributeError):
		# Tools without enigma2 loop keep their result synchronous.
		_puneDisponibilitatea(_noduriDisponibile(cai))
		return
	_disponibilitate.cere(cai)

def initConfig():
	"""config.hds_standby and SystemInfo HdsHdmiStandby / HdsCec (rows from setup.xml)."""
	from Components.config import config
	if "hds_standby" not in config.content.items:
		from Components.config import ConfigSubsection, ConfigYesNo, ConfigText
		c = ConfigSubsection()
		config.hds_standby = c
		c.hdmi_oprit = ConfigYesNo(default=True)      # “Turn off HDMI in standby”
		c.text_oprire_pana_iesire = ConfigYesNo(default=False)
		c.intreaba_dupa_recovery = ConfigYesNo(default=False)
		c.cec_stinge = ConfigYesNo(default=False)     # “Turn off TV too (CEC)”
		c.cec_porneste = ConfigYesNo(default=False)   # “Turn on TV at wakeup (CEC)”
		c.cec_alta_sursa = ConfigYesNo(default=False)  # “Standby when TV switches to another source (CEC)”
		c.nume_tv = ConfigText(default="", fixed_size=False)   # "Receiver name on TV" (empty = model)
		c.cec_telecomanda = ConfigYesNo(default=True)  # "Command from TV remote" (keys via CEC) 0.8.0
		# CRW0: "Turn on receiver when TV selects its input" (Yes by default = previous behavior)
		c.cec_trezire_cale = ConfigYesNo(default=True)
		c.cec_lg_simplink = ConfigYesNo(default=False)  # “LG SIMPLINK link (all keys)” (see COMPATIBILITATE_TV)
		from Components.config import ConfigSelection
		# "Volume and MUTE via CEC": no (receiver volume), at TV (0) or at soundbar (5)
		c.cec_volum = ConfigSelection(default="nu", choices=[("nu", _t("Nu")), (str(CEC_TV), _t("la televizor")),
			(str(CEC_BARA_SUNET), _t("la bara de sunet"))])
		# for /settings (setari_web.py): text can also be changed from web, max NUME_MAX characters; empty shows
		# default name
		c.nume_tv.web_text_max = NUME_MAX
		c.nume_tv.web_text_gol = numeImplicit
		try:
			_migreaza(config, c)
		except Exception as e:
			_jurnal("setarile vechi CEC: %r" % (e,))
	if not hasattr(config.hds_standby, "cec_stinge_orice_sursa"):
		from Components.config import ConfigYesNo
		config.hds_standby.cec_stinge_orice_sursa = ConfigYesNo(default=False)
	if not hasattr(config.hds_standby, "cec_pornit"):
		# 0.8.2 IRS1312A (Emi2027, forum 683): "HDMI-CEC", Yes by default (previous behavior). No: CEC node does not
		# open, so enigma2 no longer sends or responds to anything, like images with HDMI-CEC off. On Octagon SF8008
		# (.134) driver shows CECEnable YES even then in /proc/msp/hdmi0 (started at boot, not by enigma2)
		from Components.config import ConfigYesNo
		config.hds_standby.cec_pornit = ConfigYesNo(default=True)
	try:
		from Components.SystemInfo import SystemInfo
		_pregatesteDisponibilitatea()
		# "Standby and TV" menu (menu.xml): any of the two. Vu+ 4K don't have /proc/stb/hdmi/output, but have CEC
		# (/dev/hdmi_cec); without this the whole menu was hidden, including CEC rows (0.7.4)
		for nume in ("HdsHdmiStandby", "HdsCec", "HdsStandbyTv"):
			SystemInfo.setdefault(nume, False)
	except Exception as e:
		_jurnal("SystemInfo: %r" % (e,))


def stingeOriceSursa():
	try:
		return bool(_cfg().cec_stinge_orice_sursa.value)
	except AttributeError:
		return False


def _salvateVechi(config):
	"""Saved values of old CEC preferences screen (config.hds_hdmicec), as text."""
	vechi = config.content.items.get("hds_hdmicec")
	if vechi is not None:
		rez = {}
		for nume in ("activ", "porneste_tv"):
			el = vechi.content.items.get(nume)
			if el is not None and el.saved_value is not None:
				rez[nume] = str(el.saved_value)
		return rez
	rez = {}
	for k, v in (config.content.stored_values.get("hds_hdmicec") or {}).items():
		if isinstance(v, tuple):
			v = v[0] if v else None
		if v is not None and not isinstance(v, dict):
			rez[k] = str(v)
	return rez


def _migreaza(config, c):
	"""Whoever turned on “Enable HDMI-CEC” with “Turn on TV too at standby exit” in the old screen receives
	“Turn on TV at wakeup (CEC)”, until they save something else (nothing is written here)."""
	if c.cec_porneste.saved_value is not None:
		return
	vechi = _salvateVechi(config)
	da = ("true", "1", "yes")
	if vechi.get("activ", "").strip().lower() in da and vechi.get("porneste_tv", "true").strip().lower() in da:
		c.cec_porneste.value = True


def _cfg():
	from Components.config import config
	initConfig()
	return config.hds_standby


def cecPornit():
	"""Setting "HDMI-CEC" (IRS1312A): False = CEC node remains closed, receiver sends and responds to nothing."""
	try:
		return bool(_cfg().cec_pornit.value)
	except Exception:
		return True


def telecomandaPornita():
	"""Setting "Command from TV remote" (TV keys via CEC)."""
	try:
		return bool(_cfg().cec_telecomanda.value)
	except Exception:
		return False


def tintaVolum():
	"""CEC address receiving volume and MUTE (0 TV, 5 soundbar), or None with setting on No."""
	try:
		v = str(_cfg().cec_volum.value)
	except Exception:
		return None
	return int(v) if v in (str(CEC_TV), str(CEC_BARA_SUNET)) else None


def mesajVolum(cod, steag):
	"""(CEC code, parameters) for volume key code with enigma2 flag (0 press, 2 repeat, 1 release), or
	None (other key, long key)."""
	if cod not in VOLUM_TASTE:
		return None
	if steag in (0, 2):
		return CEC_USER_CONTROL_PRESSED, bytes(bytearray([VOLUM_TASTE[cod]]))
	if steag == 1:
		return CEC_USER_CONTROL_RELEASED, b""
	return None


def _laTastaVolum(cod, steag):
	"""Bound in eActionMap before all screens (StandbyTv.leaga): 1 = key taken (volume went via
	CEC), 0 = proceeds as before."""
	if cod not in VOLUM_TASTE or _tv is None:
		return 0
	try:
		return _tv.laTastaVolum(cod, steag)
	except Exception as e:
		_jurnal("volumul prin CEC: %r" % (e,), "cec-volum")
		return 0


def legaturaPornita(fel):
	"""TV's own link (COMPATIBILITATE_TV) chosen by human: for LG the setting “LG SIMPLINK link (all keys)”,
	No by default (with it LG shows receiver as LG device, not with its name)."""
	if fel != "lg":
		return True
	try:
		return bool(_cfg().cec_lg_simplink.value)
	except Exception:
		return False


def standbyLaAltaSursa():
	"""Setting “Standby when TV switches to another source (CEC)”."""
	try:
		return bool(_cfg().cec_alta_sursa.value)
	except Exception:
		return False


def trezireLaAlegere():
	"""0.8.0 CRW0: setting "Turn on receiver when TV selects its input" (Yes by default)."""
	try:
		return bool(_cfg().cec_trezire_cale.value)
	except Exception:
		return True


# ---------------------------------------------------------------- wake reason (0.8.0 CRW0) At
# every exit from standby a line with the reason: in the interface log, in the CEC log (entry "trezire_motiv"), in
# hds-zap.log and hds-hdmi.log (tester log packets) and in /api/standby-tv (ultima_trezire). The reason is set by
# whoever wakes it (CEC: input selection; timer: trezitDeTemporizator; assistant: tastaDeLaEchipa), otherwise laPower()
# (from Screens/Standby.Power, called on the spot by whoever wakes it) finds it from the call stack: key, web,
# assistant. A reason set older than MOTIV_VALABIL_S no longer counts.

MOTIV_VALABIL_S = 5.0
_MOTIV = {"motiv": None, "cand": 0.0}


def motivTrezire(motiv):
	"""Reason for next standby exit (if it arrives within MOTIV_VALABIL_S)."""
	_MOTIV["motiv"] = motiv
	_MOTIV["cand"] = time.monotonic()


def _motivCerut(acum=None):
	m = _MOTIV.get("motiv")
	if not m:
		return None
	acum = time.monotonic() if acum is None else acum
	if not 0 <= acum - _MOTIV.get("cand", 0.0) <= MOTIV_VALABIL_S:
		return None
	return m


def _uitaMotivul():
	_MOTIV["motiv"] = None
	_MOTIV["cand"] = 0.0


def motivDinStiva(cadre):
	"""Wake reason after Standby.Power call stack: `cadre` = [(file, function)], from oldest to
	newest (traceback.extract_stack). Searched from newest to oldest."""
	for fisier, functie in reversed(list(cadre)):
		nume = os.path.basename(fisier or "")
		if nume.startswith("Standby.") or (nume.startswith("HdsStandbyTv.") and functie == "laPower"):
			continue
		if nume.startswith("HdsStandbyTv."):
			return "CEC"
		if nume.startswith("HdsAsistenta") or "/HdsAsistenta" in (fisier or ""):
			return "asistenta"
		if "HdsWebControl" in (fisier or ""):
			return "interfata web (%s)" % nume
		if nume.startswith("ActionMap."):
			return "tasta POWER (telecomanda receptorului, tasta din fata sau telecomanda din web)"
		if nume.startswith(("Screen.", "GlobalActions.", "mytest.", "Notifications.")):
			continue
		return "alta cale: %s %s" % (nume, functie)
	return None


def _tastaDeLaAsistenta():
	"""True while assistance delivers a key (HdsAsistentaControl.apasaTasta passes immediately through eActionMap, so in ActionMap
	stack it is newer than assistance)."""
	m = sys.modules.get("Components.HdsAsistentaControl")
	try:
		return bool(m is not None and m.tastaDeLaEchipa())
	except Exception:
		return False


def laPower():
	"""From Screens/Standby.Power, before close: wakeup reason, if not already set by whoever wakes it."""
	if _motivCerut() is not None:
		return
	if _tastaDeLaAsistenta():
		motivTrezire("asistenta (tasta POWER trimisa de echipa)")
		return
	try:
		import traceback
		m = motivDinStiva([(c[0], c[2]) for c in traceback.extract_stack()])
	except Exception:
		m = None
	if m:
		motivTrezire(m)


def vfdDorit():
	"""“1” if front display shows something in standby (time, time and date, recording), “0” if “nothing” is chosen.
	Without our display: “1” (display remains as driver left it)."""
	try:
		from Components import HdsAfisaj
		if HdsAfisaj.tineCipAprins():
			return "1"
		return "1" if HdsAfisaj.arataInAsteptare() else "0"
	except Exception:
		return "1"


# ---------------------------------------------------------------- CEC

class CerereCec(object):
	"""A request for the CEC worker thread: function(*arguments) there, after(result, error) on the main thread. `ce`
	logs what remained in the driver; on and duration are on the thread clock."""

	def __init__(self, ce, functie, argumente, dupa):
		self.ce, self.functie, self.argumente, self.dupa = ce, functie, argumente, dupa
		self.pornit = None
		self.durata = 0.0
		self.rezultat = self.eroare = self.raspuns = None
		self.sarita = False          # 0.7.5 CEZ: set before CEC stop: worker thread no longer does it
		self.lenta = False           # 0.7.5 CEZ: call passed CITIRE_BLOCATA_S without being in driver (noted once)
		self.verificatLa = None      # 0.7.5 CEZ: when thread status was last read for it
		import threading
		self.gata = threading.Event()


class CecNefacut(OSError):
	"""0.7.5 CEZ: request set before CEC stop, skipped by worker thread (did not reach driver)."""


class FirCec(object):
	"""libreader family: CEC worker thread. A single background thread (daemon) performs, one by one, requests placed by
	Cec._cere: all calls on CEC node and address reading from HDMI driver. A call remaining in driver holds the thread; Cec
	then stops CEC (opreste(): remaining requests are not performed, after them it receives CecNefacut), and no one waits for
	the thread, not even at interface exit. When the call returns, Cec resumes CEC (reia()). tid = thread number in kernel
	(its wchan says if it is in driver)."""

	def __init__(self, ceas):
		import queue
		self.ceas = ceas
		self.oprit = False
		self.coada = queue.Queue()
		from Tools.HdsFirFundal import FirFundal
		self.tid = None
		self.fir = FirFundal(target=self._lucreaza, name="HdsCecLucru")
		self.fir.start()

	def pune(self, cerere):
		self.coada.put(cerere)

	def opreste(self):
		self.oprit = True

	def reia(self):
		self.oprit = False

	def incheie(self, laFinal):
		"""Run cleanup on the device thread even if the watchdog suspended normal requests."""
		self.laFinal = laFinal
		self.coada.put(None)
		self.fir.join(OPRIRE_ASTEAPTA_S)
		if self.fir.is_alive():
			_jurnal("AOCEC: driverul nu a terminat la iesire", "cec-aml-timeout")

	def _lucreaza(self):
		import threading
		self.tid = threading.get_native_id()
		while True:
			c = self.coada.get()
			if c is None:
				try:
					self.laFinal()
				except OSError as e:
					_jurnal("AOCEC close: %s" % e, "cec-aml-close")
				return
			if not self.oprit and not c.sarita:
				c.pornit = self.ceas()
				try:
					c.rezultat = c.functie(*c.argumente)
				except Exception as e:
					c.eroare = e
				c.durata = self.ceas() - c.pornit
			else:
				c.eroare = CecNefacut(errno.EIO, "CEC oprit: cererea nu s-a facut")
			c.gata.set()


def stareFir(tid):
	"""0.7.5 CEZ: (status, wchan) of the interface `tid` thread, from /proc/self/task/<tid>/ (under ROOT in probes),
	or None if unreadable."""
	if tid is None:
		return None
	try:
		with open(RADACINA + (FIR_WCHAN_REL % tid)) as f:
			wchan = f.read().strip()
	except (IOError, OSError, ValueError):
		return None
	stare = ""
	try:
		with open(RADACINA + (FIR_STARE_REL % tid)) as f:
			s = f.read()
		stare = s[s.rindex(")") + 1:].split()[0]
	except (IOError, OSError, ValueError, IndexError):
		pass
	return stare, wchan


stareFir_ = stareFir


def firInDriver(stare):
	"""0.7.5 CEZ (FR2, measured on Octagon: at 7 motor zaps the worker thread stayed only in futex): False only when
	certain the worker thread is NOT waiting for the driver: running (R) or waiting in futex (GIL held by the main thread
	during a heavy zap, its queue). Otherwise (hdmicec_*, poll, D state, other wchan, unread state) True: CEC stops, as
	before, and resumes itself when the call returns."""
	if not stare:
		return True
	s, wchan = stare
	return not (s == "R" or wchan.startswith("futex"))


# the functions below run on the CEC worker thread (in the interface stacks their names indicate where the thread remained)

def _deschideNodul(deschide, ioctl, cale):
	"""open() on node (starts CEC in driver), then flush queue. Returns (fd, flush error or None)."""
	fd = deschide(cale, os.O_RDWR | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0))
	try:
		ioctl(fd, CEC_GOLESTE, 0)
	except Exception as e:
		return fd, e
	return fd, None


def _scrieNodReincearca(scrie, fd, date, oprit):
	"""Only on CEC thread: at most five attempts, with 40 ms interruptible pauses (on Dreambox 20, ~0.8 s: ioctl 3 gives
	EAGAIN while the driver is still sending the previous message, with TV responses on the wire; measured on DM920, AS186:
	with 5 attempts give_device_vendor_id and cec_version failed after ~230 ms)."""
	incercari = 20 if CEC_DREAM else 5
	for i in range(incercari):
		if oprit.is_set():
			return 0
		try:
			return scrie(fd, date)
		except OSError as e:
			if e.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR) or i == incercari - 1:
				raise
		if oprit.wait(0.040):
			return 0


def _adreseNod(ioctl, fd):
	"""Physical address from TV EDID (/proc/msp/hdmi0_sink, read directly: not the main thread) and ioctl
	1 bytes (or its error)."""
	sink = adresaDinSink()
	buf = bytearray(4)
	try:
		ioctl(fd, CEC_ADRESA, buf)
	except Exception as e:
		return sink, e
	return sink, buf


def _citesteMesajNod(citeste, fd):
	"""A message from the libreader family driver: header (first byte, length), then exactly its length (driver gives EFAULT
	and leaves the message in the queue for a request larger than the message). b"" if nothing."""
	antet = bytearray(citeste(fd, 2) or b"")
	if len(antet) < 2 or not 1 <= antet[1] <= CEC_LUNGIME_MAX:
		return bytes(antet)      # empty, or an incomprehensible start: _register flushes the queue
	return bytes(antet) + bytes(bytearray(citeste(fd, antet[1]) or b""))


def _pasCitireNod(citeste, poll, ioctl, fd, cuPoll, adrese, fir, citesteCadru=None):
	"""A read step on the CEC worker thread (libreader family). With cuPoll a message is read only when poll(0) shows it, then
	poll(0) again before the next: a read on an empty queue waits in the driver. At most CITIRI_PE_PAS messages (_readNodeMessage).
	Without cuPoll or with a poll that doesn't work (None), message after message until the first empty one. With `adrese`
	and read messages, also the addresses (_nodeAddresses), so that responses to them leave with the correct logical address.
	Returns (data, read() error, addresses)."""
	date = bytearray()
	eroare = None
	for _i in range(CITIRI_PE_PAS):
		if fir.oprit or (cuPoll and poll(fd) is False):
			break
		try:
			if citesteCadru:
				d = citesteCadru(fd)
				if d is None:  # Consumed a poll or an unrelated frame. Count it against the step limit.
					continue
			else:
				d = _citesteMesajNod(citeste, fd)
		except (IOError, OSError) as e:
			eroare = e
			break
		if not d:
			break
		date.extend(bytearray(d))
	if adrese and date and not fir.oprit:
		return bytes(date), eroare, _adreseNod(ioctl, fd)
	return bytes(date), eroare, None


class NodCecDream(object):
	"""Dreambox CEC node (/dev/misc/hdmi_cec0, Dream 3.14 kernel), shown to the rest of the code as the usual node
	(/dev/hdmi_cec). The Dream driver has no read()/write(), only ioctl (like the DREAMBOX branch of hdmi_cec.cpp OE-Alliance),
	measured on a DM920 (AS186, 24.11.2026, Samsung TV):
	  - ioctl 4 (an int) after open() and after each received message; returns the logical address (03) in the int;
	  - ioctl 1 -> 3 bytes [physical address (two bytes), logical address] (30 00 03 = 3.0.0.0, tuner);
	  - ioctl 2 -> a received message, 19 bytes [source, destination, data (16), length]; on empty queue EAGAIN immediately;
	  - ioctl 3 <- a message to send, 19 bytes [destination, data (16), length, 1]; source is set by the driver;
	  - poll() shows POLLIN when there is a message in
	CEC_GOLESTE drains pending messages. CEC_ADRESA returns [logical, physical, logical].
	Writes use ioctl 3. Reads preserve both logical addresses in the CEC header byte."""

	MESAJ = 19
	PE_CITIRE = 8

	def __init__(self, ioctl=None, poll=None):
		self.ioctlFd = ioctl
		self.poll = poll or areDate

	def _io(self, fd, cerere, buf):
		if self.ioctlFd is not None:
			return self.ioctlFd(fd, cerere, buf)
		import fcntl
		return fcntl.ioctl(fd, cerere, buf, True)

	def _reactiveaza(self, fd):
		try:
			self._io(fd, 4, bytearray(4))
		except (IOError, OSError):
			pass

	def deschide(self, cale, steaguri):
		fd = os.open(cale, steaguri)
		self._reactiveaza(fd)
		return fd

	def _unMesaj(self, fd):
		"""Return (CEC header, payload) or None for an empty queue."""
		if self.poll(fd) is False:
			return None
		b = bytearray(self.MESAJ)
		try:
			self._io(fd, 2, b)
		except (IOError, OSError) as e:
			if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
				return None
			raise
		self._reactiveaza(fd)
		lung = b[18]
		if not 1 <= lung <= CEC_LUNGIME_MAX:
			return (b[1] & 0x0F, b"")
		antet = ((b[0] & 0x0F) << 4) | (b[1] & 0x0F)
		return antet, bytes(b[2:2 + lung])

	def ioctl(self, fd, cerere, arg=0):
		if cerere == CEC_GOLESTE:
			for _i in range(64):
				if self._unMesaj(fd) is None:
					break
			return 0
		if cerere == CEC_ADRESA:
			b = bytearray(8)
			self._io(fd, 1, b)
			if isinstance(arg, bytearray) and len(arg) >= 4:
				arg[0], arg[1], arg[2], arg[3] = b[2], b[0], b[1], b[2]
			return 0
		return self._io(fd, cerere, arg)

	def scrie(self, fd, date):
		date = bytearray(date)
		if len(date) < 3:
			return 0
		corp = date[2:2 + date[1]]
		b = bytearray(self.MESAJ)
		b[0] = date[0] & 0x0F
		b[1:1 + len(corp)] = corp
		b[17] = len(corp)
		b[18] = 1
		self._io(fd, 3, b)
		return len(date)

	def citeste(self, fd, n):
		iesire = bytearray()
		for _i in range(self.PE_CITIRE):
			if len(iesire) + 2 + CEC_LUNGIME_MAX > max(n, 2 + CEC_LUNGIME_MAX):
				break
			m = self._unMesaj(fd)
			if m is None:
				break
			antet, corp = m
			if corp:
				iesire.extend(bytearray([antet, len(corp)]) + bytearray(corp))
		return bytes(iesire)


class NodCecAml:
	"""Amlogic AOCEC. Only the CEC worker owns the device and its logical address."""

	GET_PHYS = 0x80024300
	SYS_CTRL = 0x40044308
	ADD_LA = 0x4004430B
	CLR_LA = 0x4004430C
	SET_TYPE = 0x4004430D

	def __init__(self, ioctl=None, poll=None, deschide=None, inchide=None, citeste=None, scrie=None):
		self.control = ioctl
		self.poll = poll or areDate
		self.open = deschide or os.open
		self.close = inchide or os.close
		self.read = citeste or os.read
		self.write = scrie or os.write
		self.logica = None
		self.fd = None

	def deschide(self, cale, steaguri):
		if self.control is None:
			from fcntl import ioctl
			self.control = ioctl
		fd = self.open(cale, steaguri)
		try:
			self.control(fd, self.SYS_CTRL, 1)
		except Exception:
			self.close(fd)
			raise
		try:
			self.control(fd, self.SET_TYPE, CEC_TIP_PLAYBACK)
			self.control(fd, self.CLR_LA, 0)
			for adresa in (4, 8, 11):
				try:
					self.control(fd, self.ADD_LA, adresa)
				except OSError:
					if adresa == 11:
						raise
					continue
				self.logica = adresa
				self.fd = fd
				return fd
		except Exception:
			self.inchide(fd)
			raise

	def incheie(self):
		# The GUI may have stopped before collecting the result of open().
		if self.fd is not None:
			self.inchide(self.fd)

	def inchide(self, fd):
		try:
			for cerere in (self.CLR_LA, self.SYS_CTRL):
				try:
					self.control(fd, cerere, 0)
				except OSError as e:
					_jurnal("AOCEC ioctl %#x: %s" % (cerere, e), "cec-aml-close")
		finally:
			self.logica = None
			self.fd = None
			self.close(fd)

	def ioctl(self, fd, cerere, arg=0):
		if cerere == CEC_GOLESTE:
			for _ in range(64):
				if not self._cadru(fd):
					break
		elif cerere == CEC_ADRESA:
			fizica = bytearray(2)
			self.control(fd, self.GET_PHYS, fizica)
			arg[:] = bytes((self.logica, fizica[1], fizica[0], self.logica))
		else:
			raise OSError(errno.ENOTTY, "AOCEC ioctl")
		return 0

	def _cadru(self, fd):
		# One read consumes an entire frame, even when the caller asks for just the header.
		if self.poll(fd) is not True:
			return b""
		return self.read(fd, 16)

	def citeste(self, fd):
		cadru = self._cadru(fd)
		if not cadru:
			return b""
		sursa, destinatie = divmod(cadru[0], 16)
		if len(cadru) < 2 or sursa == self.logica or destinatie not in (self.logica, CEC_TOTI):
			return None
		# The worker parser uses the initiator to route replies and identify TV commands.
		return bytes((sursa, len(cadru) - 1)) + cadru[1:]

	def scrie(self, fd, date):
		if not 3 <= len(date) <= 17 or len(date) != date[1] + 2:
			raise OSError(errno.EINVAL, "AOCEC frame")
		antet = (self.logica << 4) | (date[0] & 15)
		stare = self.write(fd, bytes((antet,)) + date[2:])
		# AOCEC returns a bus status, not a byte count. Only BUSY is retryable.
		if stare == 2:
			raise OSError(errno.EAGAIN, "AOCEC busy")
		if stare != 0:
			raise OSError({1: errno.ENXIO, 3: errno.ETIMEDOUT}.get(stare, errno.EIO), "AOCEC status %s" % stare)
		return len(date)


class Cec(object):
	"""The driver's CEC node (open all the time on a receiver that has it): name on TV, responses
	to TV queries, sending and status of the last message."""

	def __init__(self, deschide=None, scrieFd=None, inchide=None, ioctl=None, ceas=None, timer=None, citesteFd=None,
			nume=None, inStandby=None, telecomanda=None, injecteaza=None, panou=None, poll=None, dupaPoll=None,
			inFir=None, stareFir=None, notificator=None):
		self.aml = None
		self._finalizat = False
		dream = NodCecDream(ioctl=ioctl) if CEC_DREAM else None
		self.antetComplet = dream is not None and citesteFd is None
		if dream is not None:
			deschide = deschide or dream.deschide
			scrieFd = scrieFd or dream.scrie
			citesteFd = citesteFd or dream.citeste
			ioctl = dream.ioctl
		elif CEC_AML:
			self.aml = NodCecAml(ioctl, poll, deschide, inchide, citesteFd, scrieFd)
			deschide, inchide = self.aml.deschide, self.aml.inchide
			ioctl, scrieFd = self.aml.ioctl, self.aml.scrie
			# AOCEC writes wait for acknowledgment. The frame reader polls the device itself.
			inFir, dupaPoll = True, False
		self.deschideFd = deschide or os.open
		self.pollFd = poll or areDate
		self.dupaPoll = dupaPoll     # None = found at opening (citireDupaPoll); False after a poll that lied
		self.citireSigura = None     # when the last control read was performed (libreader family)
		self.inFir = inFir           # None = like dupaPoll, found once: calls on the node in the CEC worker thread
		self.blocat = False          # a call in the driver did not return: CEC stopped until it returns (0.7.5 CEZ: then resumes)
		self.stareFir = stareFir or stareFir_   # (status, wchan) of the CEC worker thread; probes provide another
		self._deInchis = None        # 0.7.5 CEZ: node closed while CEC was stopped; close() is done upon resume
		self._blocataLa = None       # 0.7.5 CEZ: request left in the driver when CEC stopped
		self.reluari = 0             # 0.7.5 CEZ: how many times CEC resumed itself after stopping
		self._lucru = None           # CEC worker thread (FirCec), started at the first request
		self._cereri = []            # requests placed to the worker thread, with the result not yet taken (in order)
		self._iau = False            # _getResults in progress (a after(...) that places another request does not resume it)
		self._citireInCoada = False  # a read step is on the worker thread (at most one)
		self._seDeschide = False     # opening is on the worker thread
		self.scrieFd = scrieFd or os.write
		self.inchideFd = inchide or os.close
		self.citesteFd = citesteFd or os.read
		self.ioctl = ioctl
		self.ceas = ceas or time.time
		self.ceasLucru = ceas or time.monotonic   # how long a call stays in the driver (a time jump does not stop CEC)
		self.faceTimer = timer or _faTimer
		# PRF0212B: read on demand (eSocketNotifier on node); only with true enigma2 clocks or when the probe provides
		# a false notifier; old probes (their clock, without notifier) work as before. PRF0212C:
		# StandbyTv always gives a clock (timer or _makeTimer), so "timer is None" was never true on the receiver
		# and the notifier was not created (measured on .129: read at 100 ms, notifier False); the true enigma2
		# clock (_makeTimer) also receives the notifier
		self.faceNotificator = notificator if notificator is not None else (
			_faNotificator if (timer is None or timer is _faTimer) else None)
		self.notificator = None
		self.modCitire = "ceas"      # "clock" (interval so far) or "event" (proven notifier)
		self.octetiCititi = 0        # bytes read from the node on the main thread (who took them: notifier or clock)
		self.aduseNotificator = 0    # reads with data performed at notifier wakeup
		self.rateNotificator = 0     # backup reads with data (do not prove a notifier defect)
		self.goaleNotificator = 0    # consecutive wakeups with nothing to read
		self.notificatorRefuzat = None   # reason why the notifier stopped (until interface restart)
		self.timerVerificare = None
		self._verificaDeLa = None    # octetiCititi when the clock saw a message (poll(0)) and left it to the notifier
		self.nume = nume or numeTv
		self.inStandby = inStandby or _inStandby
		self.fd = None
		import threading
		self._scriereOprita = threading.Event()
		self._jurnalLacat = threading.Lock()
		self._jurnalScriere = threading.Lock()
		self._jurnalUltim = None
		self._jurnalFir = False
		self._jurnalGeneratie = 0
		self._jurnalPublicat = 0
		self._deschidereRestanta = False
		self._redeschideDupa = False
		self.timerAnunt = None
		self.timerCitire = None
		self.incercariAnunt = 0
		self.tampon = bytearray()
		self.ultimul = None          # {"message", "when", "sent"}
		self.raspunde = None         # True = last write sent, False = returned 0 or failed
		self.adresa = None
		self.logica = None           # logical address given by the driver (ioctl 1)
		self.primite = 0             # messages received since opening
		self.apasariPrimite = 0
		self.ultimaApasarePrimita = None
		self._inceputJurnalApasari = None
		self._apasariScrise = 0
		self.ultimaPrimire = None    # {"message", "when"}
		self.numeTrimis = None       # {"name", "when", "sent"}
		self.numeCerut = None        # when the TV last asked for the name (<Give OSD Name>)
		self.telecomanda = telecomanda or telecomandaPornita
		self.injecteaza = injecteaza or _injecteaza
		self.panou = panou or deschidePanou
		self._activ = None           # TV shows receiver input: True, False (known not to) or None (unknown: at
		                             # startup, until a message arrives); from CEC messages or our response; read
		                             # and written via active property (each change, one line in the CEC log)
		self.sursaAmanata = None     # (source message, when): arrived while our physical address was unknown (SURSA_AMANATA_S)
		self.sursaIntrebata = False  # <Request Active Source> sent after the first good announcement (once)
		self.raspunsTunerInitial = False  # 0.0.0.0 at first query, before power command activation
		self.trezitLa = None         # when the receiver last woke up (monotonic clock; pause at <Standby>)
		self.standbyTv = None        # function that puts the receiver in standby (probes replace it)
		self.trezesteReceptorul = None   # function that wakes up the receiver (probes replace it)
		self.activLaStandby = False  # we were the source at standby entry, and nothing said otherwise in the meantime
		self.meniuActiv = True       # <Menu Status> sent to the TV
		self._meniuLaPornireTv = None
		self.codTv = None            # TV manufacturer code (3 bytes), when known
		self.codTvIntrebat = None    # when we last asked it
		self.tastaTinuta = None      # receiver key currently pressed from the TV remote
		self.tvRidica = False        # SMG1512A: the TV has sent at least once <User Control Released> (press)
		self.okAsteapta = False      # OK pressed, still undecided: short (OK) or held (panel)
		self.okLung = False
		self.timerOk = None
		self.timerEliberare = None
		self.ultimaTasta = None      # {"ui", "code", "when"}
		self.stareTv = None          # last <Report Power Status> of the TV (0 on, 1 standby, 2/3 in transition)
		self.putereTvStinsa = None
		self.radacinaPutereTv = RADACINA
		self.putereTvLa = self.putereTvConsumataLa = self.putereTvIntrebataLa = None
		self.tvPornitLa = None       # monotonic clock of the last sign that the TV is on (status, key, our choice)
		self.tvNepornitLa = None     # monotonic clock of the last <Report Power Status> "not on" (standby, in transition)
		self.altaSursaLa = None      # monotonic clock of the last message that said the TV shows something else (or turned off)
		self.aprindereActiva = False  # StandbyTv is now trying to turn on the TV (a <Standby> from it does not turn us off)
		self.sursaAprindere = None    # address and time of successful write from last step in pornesteTv
		self.aprinsLaPornireLa = None  # end of successful power-on at receiver boot
		self.sursaIntrebataLa = None  # monotonic clock of the last <Request Active Source> sent by us
		self.altaSursaPlanificata = None  # {"when", "reason"}: standby after TV switched to another source
		self.timerAltaSursa = None
		self.jurnalCec = []          # CEC log, at most JURNAL_CEC_MAX entries (oldest exit)
		self.golite = 0              # driver queue flushes after an incomprehensible start
		self.timerJurnalTmp = None   # writing the CEC log to JURNAL_TMP (support), at most one at JURNAL_TMP_MS
		self.jurnalTmpAsteapta = False

	@property
	def activ(self):
		return self._activ

	@activ.setter
	def activ(self, valoare):
		"""Active source (True / False / None); switch to False ("known that TV shows something else") is noted in the CEC log
		("active from=... to=False"), next to the message that caused it: in support one can see why only <Inactive Source>
		left at standby. Switches to True / None are seen from received and sent messages."""
		vechi = self._activ
		self._activ = valoare
		self.raspunsTunerInitial = False
		if valoare is False and vechi is not False:
			self._noteaza("activ", din=vechi, la=valoare)

	def _noteaza(self, fel, **campuri):
		"""A CEC log entry: time, type (received, sent, key, cleared) and data fields. An announcement received like the
		previous entry (MESAJE_STRANSE) increments repeat and moves the last one to the old entry."""
		try:
			acum = round(self.ceas(), 3)
			u = self.jurnalCec[-1] if self.jurnalCec else None
			if (fel == "primit" and campuri.get("mesaj") in MESAJE_STRANSE and u is not None and u.get("fel") == "primit"
					and all(u.get(k) == campuri.get(k) for k in ("initiator", "dest", "mesaj", "date", "activ"))):
				u["repetat"] = u.get("repetat", 1) + 1
				u["ultima"] = acum
				self._jurnalTmpCurand()
				return
			campuri["t"] = acum
			campuri["fel"] = fel
			self.jurnalCec.append(campuri)
			if len(self.jurnalCec) > JURNAL_CEC_MAX:
				del self.jurnalCec[:len(self.jurnalCec) - JURNAL_CEC_MAX]
		except Exception:
			pass
		self._jurnalTmpCurand()

	def _jurnalTmpCurand(self):
		"""CEC log in JURNAL_TMP at JURNAL_TMP_MS after the first new entry (a burst of keys = one write)."""
		if self.jurnalTmpAsteapta:
			return
		try:
			if self.timerJurnalTmp is None:
				self.timerJurnalTmp = self.faceTimer(self.cereJurnalTmp)
			self.timerJurnalTmp.start(JURNAL_TMP_MS, True)
			self.jurnalTmpAsteapta = True
		except Exception as e:
			_jurnal("jurnalul CEC in %s: %r" % (JURNAL_TMP, e), "cec-jurnal-tmp")

	def fotografieJurnal(self):
		"""Status and copies of lines, taken on the interface; formatting does not touch the CEC object."""
		setari = {}
		try:
			c = _cfg()
			setari = {"stinge": bool(c.cec_stinge.value), "porneste": bool(c.cec_porneste.value),
				"telecomanda": bool(c.cec_telecomanda.value), "stinge_orice_sursa": stingeOriceSursa()}
			setari["hdmi_oprit"] = bool(c.hdmi_oprit.value)
			if hasattr(c, "cec_alta_sursa"):
				setari["alta_sursa"] = bool(c.cec_alta_sursa.value)
		except Exception:
			pass
		u = self.ultimul or {}
		stare = [("deschis", self.fd is not None), ("blocat", bool(self.blocat)), ("libreader", self.inFir and not self.aml),
			("logica", self.logica), ("adresa", textAdresa(self.adresaStiuta())),
			("activ", self.activ), ("cod_tv", hexa(bytearray(self.codTv)) if self.codTv else None),
			("primite", self.primite), ("golite", self.golite), ("raspunde", self.raspunde),
			("ultimul", ("%s/%s" % (u.get("mesaj"), "trimis" if u.get("trimis") else "netrimis")) if u else None),
			("pid", os.getpid())] + sorted(setari.items())
		# pid = interface process that wrote the file (0.7.5 ASY): a file left by another process (an older
		# interface, without writer, or a probe with linked files) is seen after it (TODO 14.11 19:13)
		# Keep evidence of reception even after the corresponding frame has rolled out.
		stare.append(("apasari", self.apasariPrimite))
		if self.ultimaApasarePrimita is not None:
			ui, activ, cand = self.ultimaApasarePrimita
			stare.extend((("ultima_ui", "0x%02x" % ui), ("activ_la_apasare", activ), ("apasare_la", cand)))
		return self.ceas(), stare, [dict(x) for x in self.jurnalCec[-JURNAL_TMP_RANDURI:]]

	def textJurnal(self):
		"""Explicit synchronous API for reading full text."""
		return self._textJurnalFotografie(self.fotografieJurnal())

	@staticmethod
	def _textJurnalFotografie(fotografie):
		acum, stare, jurnal = fotografie
		def ora(t):
			try:
				return time.strftime("%H:%M:%S", time.localtime(t)) + (".%03d" % int(round((t % 1) * 1000) % 1000))
			except Exception:
				return str(t)
		randuri = [u"# HD Satelit: jurnalul CEC (ultimele %d intrari), scris la %s" % (JURNAL_TMP_RANDURI, ora(acum)),
			u"stare: " + u" ".join(u"%s=%s" % (k, v) for k, v in stare)]
		for x in jurnal:
			campuri = u" ".join(u"%s=%s" % (k, ora(x[k]) if k == "ultima" else x[k]) for k in sorted(x) if k not in ("t", "fel"))
			randuri.append(u"%s %s %s" % (ora(x.get("t", 0)), x.get("fel", u"?"), campuri))
		return u"\n".join(randuri) + u"\n"

	def scrieJurnalTmp(self):
		"""Explicit synchronous API for tools; interface uses cereJurnalTmp."""
		self.jurnalTmpAsteapta = False
		try:
			text = self.textJurnal()
			with self._jurnalLacat:
				self._jurnalGeneratie += 1
				generatie = self._jurnalGeneratie
			return self._scrieJurnalText(generatie, text)
		except Exception as e:
			_jurnal("jurnalul CEC in %s: %r" % (JURNAL_TMP, e), "cec-jurnal-tmp")
			return False

	def _scrieJurnalText(self, generatie, text):
		try:
			with self._jurnalScriere:
				if generatie <= self._jurnalPublicat:
					return True
				nou = JURNAL_TMP + ".nou"
				with io.open(nou, "w", encoding="utf-8") as f:
					f.write(text)
				os.replace(nou, JURNAL_TMP)
				self._jurnalPublicat = generatie
			return True
		except Exception as e:
			_jurnal("jurnalul CEC in %s: %r" % (JURNAL_TMP, e), "cec-jurnal-tmp")
			return False

	def cereJurnalTmp(self):
		"""Snapshot on the interface, formatting and atomic writing on the single worker."""
		self.jurnalTmpAsteapta = False
		pornire = False
		try:
			fotografie = self.fotografieJurnal()
			with self._jurnalLacat:
				self._jurnalGeneratie += 1
				self._jurnalUltim = (self._jurnalGeneratie, fotografie)
				if self._jurnalFir:
					return True
				self._jurnalFir = True
				pornire = True
			import _thread
			_thread.start_new_thread(self._scrieJurnalInFir, ())
			return True
		except Exception as e:
			if pornire:
				with self._jurnalLacat:
					self._jurnalFir = False
			_jurnal("lucratorul jurnalului CEC: %r" % (e,), "cec-jurnal-tmp")
			return False

	def _scrieJurnalInFir(self):
		import threading
		threading.current_thread().name = "HdsCecJurnal"
		while True:
			with self._jurnalLacat:
				cerere, self._jurnalUltim = self._jurnalUltim, None
				if cerere is None:
					self._jurnalFir = False
					return
			try:
				self._scrieJurnalText(cerere[0], self._textJurnalFotografie(cerere[1]))
			except Exception as e:
				_jurnal("formatarea jurnalului CEC: %s" % type(e).__name__, "cec-jurnal-tmp")

	def _jurnalPrimire(self, dest, cod, parametri, mesaj):
		"""Keep startup traffic from exhausting the key diagnostics budget."""
		detalii = ""
		cheie = "cec-primit"
		if cod == CEC_USER_CONTROL_PRESSED and parametri:
			# Capture the source before dispatch, even if remote control is disabled.
			self.apasariPrimite += 1
			self.ultimaApasarePrimita = (parametri[0], self.activ, self.ultimaPrimire["cand"])
			acum = self.ceasLucru()
			if self._inceputJurnalApasari is None or acum - self._inceputJurnalApasari >= JURNAL_APASARI_S:
				self._inceputJurnalApasari = acum
				self._apasariScrise = 0
			if self._apasariScrise >= JURNAL_PE_CHEIE:
				return
			self._apasariScrise += 1
			cheie = None
			detalii = " ui=0x%02x activ=%s apasari=%d" % (parametri[0], self.activ, self.apasariPrimite)
		date = hexa(bytearray([dest, cod]) + bytearray(parametri))
		_jurnal("CEC primit: %s (%s)%s" % (mesaj, date, detalii), cheie)

	def _tasta(self, cod, steag):
		"""A receiver key passed along (inject), also entered in the log."""
		self._noteaza("tasta", cod=cod, steag=steag)
		self.injecteaza(cod, steag)

	def _ioctlPe(self, fd, cerere, arg=0):
		if self.ioctl is not None:
			return self.ioctl(fd, cerere, arg)
		import fcntl
		return fcntl.ioctl(fd, cerere, arg)

	def _ioctl(self, cerere, arg=0):
		return self._ioctlPe(self.fd, cerere, arg)

	def deschis(self):
		return self.fd is not None

	def deschide(self, pe_fir=False):
		if self._finalizat:
			return False
		if self.fd is not None:
			return True
		if pe_fir:
			return self._deschideInFir()
		if not os.path.exists(CEC):
			return False
		# Reopening waits for the old close placed after an EAGAIN write.
		if self._cuFir() or self._cereri or self.blocat or self._deInchis is not None:
			return self._deschideInFir()
		try:
			self.fd = self.deschideFd(CEC, os.O_RDWR | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0))
		except OSError as e:
			_jurnal("nu pot deschide %s: %s" % (CEC, e), "cec-deschide")
			self.fd = None
			return False
		_jurnal("CEC pornit (%s)" % CEC, "cec-pornit")
		import threading
		self._scriereOprita = threading.Event()
		self.tampon = bytearray()
		self.incercariAnunt = 0
		try:
			self._ioctl(CEC_GOLESTE)
		except Exception as e:
			_jurnal("golirea cozii CEC: %r" % (e,), "cec-goleste")
		self._pornesteAnuntul()
		self._pornesteNotificatorul()
		self._pornesteCitirea()
		# 0.7.5 ASY: file left by another process (an interface without writer, a probe with linked files) is now rewritten, not
		# just at the first message: two lines in tmpfs (TODO 14.11 19:13)
		self.cereJurnalTmp()
		return True

	def _deschideInFir(self):
		"""open() on libreader family: open() and queue flush are done by the CEC worker thread. Read clock starts now (its
		steps take the response, and stop CEC if open() remains in the driver), announcement when node is open.
		Returns True / False if response came immediately, otherwise None."""
		if self._deschidereRestanta:
			# A cancelled open must first be retrieved and closed, then the new one.
			if not self._seDeschide:
				self._redeschideDupa = True
			self._pornesteCitirea()
			return None
		if self._seDeschide:
			return None
		if self.fd is not None:
			return True
		self._seDeschide = True
		self._deschidereRestanta = True
		self._redeschideDupa = False
		self._pornesteCitirea()
		result = self._cere("deschiderea lui", _deschideNodul, (self.deschideFd, self._ioctlPe, CEC), self._deschisInFir, asteapta=False)
		if self.blocat:
			# No open was queued. Resume only after the previous close, unless cancelled.
			self._seDeschide = self._deschidereRestanta = False
			self._redeschideDupa = True
			self._preiaDupa(CITIRE_MS)
		return result

	def _deschisInFir(self, rezultat, eroare):
		self._deschidereRestanta = False
		if not self._seDeschide:
			# close() in the meantime: node opened now closes back
			if eroare is None:
				self._inchideInFir(rezultat[0])
			if self._redeschideDupa:
				self._redeschideDupa = False
				return self._deschideInFir()
			return False
		self._seDeschide = False
		if isinstance(eroare, CecNefacut):
			return self._deschideInFir()     # 0.7.5 CEZ: skipped while CEC was stopped: again, after resume
		if eroare is not None:
			if getattr(eroare, "errno", None) not in (errno.ENOENT, errno.ENOTDIR):
				_jurnal("nu pot deschide %s: %s" % (CEC, eroare), "cec-deschide")
			self._opresteTimer(self.timerCitire)
			return False
		self.fd, eroareGolire = rezultat
		if self.aml:
			# Reopening the node can claim a different playback address.
			self.logica, self.adresa = self.aml.logica, None
		import threading
		self._scriereOprita = threading.Event()
		_jurnal("CEC pornit (%s)" % CEC, "cec-pornit")
		self.tampon = bytearray()
		self.incercariAnunt = 0
		if eroareGolire is not None:
			_jurnal("golirea cozii CEC: %r" % (eroareGolire,), "cec-goleste")
		self._pornesteAnuntul()
		if not self._cuFir():
			# PRF0212B: usual node (opened also via worker thread, then read on main thread): read on demand
			self._pornesteNotificatorul()
		self.cereJurnalTmp()
		return True

	def _pornesteAnuntul(self):
		try:
			if self.timerAnunt is None:
				self.timerAnunt = self.faceTimer(self.anunta)
			self.timerAnunt.start(ANUNT_MS, True)
		except Exception as e:
			_jurnal("anuntul CEC: %r" % (e,), "cec-anunt")

	def _pornesteCitirea(self):
		try:
			if self.timerCitire is None:
				self.timerCitire = self.faceTimer(self._pasCitire)
			self.timerCitire.start(self.intervalCitire(), False)
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")

	def incheieAml(self, repornire):
		"""No event loop remains. Never dispatch stale callbacks or close over a running write."""
		if not self.aml or self._finalizat:
			return
		self._finalizat = True
		if self._lucru is None:
			return
		self.fd = self._deInchis = None
		self._seDeschide = self._deschidereRestanta = self._redeschideDupa = False
		self._cereri.clear()
		if repornire:
			# Drop obsolete traffic on restart. On power-off keep the final standby frames.
			self._scriereOprita.set()
			self._lucru.opreste()
		self._lucru.incheie(self.aml.incheie)

	def inchide(self):
		# Delayed source changes and the previous active input belong to this session.
		self._opresteAltaSursa("CEC oprit")
		self.sursaAmanata = None
		self.activ = None
		self.activLaStandby = self.sursaIntrebata = False
		self.putereTvStinsa = None
		self.putereTvLa = self.putereTvConsumataLa = self.putereTvIntrebataLa = None
		self._scriereOprita.set()
		self._redeschideDupa = False
		self.opresteTastele()
		self._opresteNotificatorul()
		for t in (self.timerAnunt, self.timerCitire, self.timerVerificare):
			if t is not None:
				try:
					t.stop()
				except Exception:
					pass
		self.tampon = bytearray()
		self._seDeschide = False
		if self._cereri:
			# A queued open can still be cancelled. A running one is closed on return.
			for request in self._cereri:
				if request.functie is _deschideNodul and request.pornit is None:
					request.sarita = True
			# The read timer is stopped. Collect any late open or blocked operation.
			self._preiaDupa(CITIRE_MS if self.blocat else PRELUARE_MS)
		if self.fd is None:
			return
		fd, self.fd = self.fd, None
		if self._cuFir() or self._cereri:
			self._inchideInFir(fd)
		else:
			try:
				self.inchideFd(fd)
			except OSError as e:
				_jurnal("inchiderea CEC: %s" % e, "cec-inchide")
		_jurnal("CEC oprit", "cec-oprit")

	def _inchideInFir(self, fd):
		# Retry only a skipped close, never a syscall that actually ran.
		def inchis(rezultat, eroare):
			if isinstance(eroare, CecNefacut):
				self._inchideInFir(fd)
			elif eroare is not None:
				_jurnal("inchiderea CEC: %s" % eroare, "cec-inchide")
		self._cere("inchiderea lui", self.inchideFd, (fd,), inchis, asteapta=False)
		if self.blocat:
			# _cere could not enqueue the close while the worker was suspended.
			self._deInchis = fd
			self._preiaDupa(CITIRE_MS)

	def _dinIoctl(self, buf):
		"""ioctl 1 bytes: [logical address, physical address (two bytes), logical address]. Remembers logical address;
		returns physical address (two bytes) or None."""
		if 0x01 <= buf[0] <= 0x0E:     # 0 is TV, 0x0F no address: driver hasn't found one yet
			self.logica = buf[0]
		if (buf[1] or buf[2]) and not (buf[1] == 0xFF and buf[2] == 0xFF):     # 0.0.0.0 and f.f.f.f: no address
			return bytes(buf[1:3])
		return None

	def _adreseDinDriver(self):
		"""ioctl 1: remembers logical address; returns physical address (two bytes) or None. On libreader family nothing here:
		addresses are read by the CEC worker thread (at announcement and with received messages while unknown)."""
		if self.fd is None or self._cuFir():
			return None
		try:
			buf = bytearray(4)
			self._ioctl(CEC_ADRESA, buf)
		except Exception as e:
			_jurnal("adresa CEC din driver: %r" % (e,), "cec-adresa")
			return None
		return self._dinIoctl(buf)

	def _adreseVenite(self, adrese):
		"""(address from EDID, ioctl 1 bytes or its error), from worker thread: logical address and physical address
		remembered. Returns known physical address."""
		a, buf = adrese
		if isinstance(buf, Exception):
			_jurnal("adresa CEC din driver: %r" % (buf,), "cec-adresa")
		elif buf is not None:
			dinDriver = self._dinIoctl(buf)
			if a is None:
				a = dinDriver
		if a is not None:
			self.adresa = a
			if self.sursaAmanata is not None:
				self._reiaSursaAmanata()      # a source message arrived while address was unknown (CEC2)
		return self.adresa

	def _cereAdresele(self, dupa=None):
		"""Libreader family: addresses read by the CEC worker thread; after(physical address) when they arrive. Returns what after returns
		(without after, physical address) if they arrived immediately, otherwise None."""
		def venite(adrese, eroare):
			if eroare is not None:
				_jurnal("adresa CEC: %r" % (eroare,), "cec-adresa")
				a = self.adresa
			else:
				a = self._adreseVenite(adrese)
			return dupa(a) if dupa is not None else a
		return self._cere("citirea adreselor din", _adreseNod, (self._ioctlPe, self.fd), venite)

	def adresaFizica(self):
		"""Physical address (two bytes): from TV EDID, otherwise driver ioctl 1; None if unknown. On libreader
		family, the remembered one; until the first good read it asks the worker thread (arrives immediately or
		later)."""
		if self._cuFir():
			if self.adresa is None and self.fd is not None and not self.blocat:
				return self._cereAdresele()
			return self.adresa
		a = adresaDinSink()
		if a is None:
			a = self._adreseDinDriver()
		if a is not None:
			self.adresa = a
			if self.sursaAmanata is not None:
				self._reiaSursaAmanata()
		return a

	def tipAparat(self):
		"""Type from <Report Physical Address>: the one matching the logical address taken by the driver (TIP_DUPA_LOGICA),
		playback while logical address is unknown."""
		return TIP_DUPA_LOGICA.get(self.logica, CEC_TIP_PLAYBACK)

	def _amanaSursa(self, mesaj):
		"""A source message (type, address, old) arrived while our physical address is unknown: no conclusion now (not "other
		source"), resumed by _resumePostponedSource when address arrives. Only the last one remains."""
		try:
			self.sursaAmanata = (mesaj, self.ceasLucru())
		except Exception:
			self.sursaAmanata = None
			return
		self._noteaza("sursa_amanata", motiv="adresa noastra nu se stie inca", adresa=textAdresa(mesaj[1]))

	def _reiaSursaAmanata(self):
		"""Our address arrived: the deferred source message is judged now (if not older than SURSA_AMANATA_S)."""
		p, self.sursaAmanata = self.sursaAmanata, None
		if p is None or self.adresa is None:
			return
		(fel, adresa, vechi), cand = p
		try:
			if self.ceasLucru() - cand > SURSA_AMANATA_S:
				self._noteaza("sursa_amanata_veche", adresa=textAdresa(adresa))
				return
			if fel == "sursa":
				if adresa != self.adresa and not self._raspunsVechi(adresa, cand):
					self._altaSursaActiva(adresa, cand)
			else:
				self._caleNoua(adresa, vechi)
		except Exception as e:
			_jurnal("mesajul de sursa amanat: %r" % (e,), "cec-sursa-amanata")

	def adresaStiuta(self):
		"""For web page: physical address remembered; on other families, if missing, the one from EDID, read now."""
		if self.adresa is not None or self._cuFir():
			return self.adresa
		return adresaDinSink()

	def trimite(self, destinatie, cod, parametri=b"", dupa=None):
		"""A message; True if driver sent it (write > 0). Received message queue is not flushed here: a TV query
		arrived between two read steps must receive a response. after(sent), if given, is called with the result
		(and when node is closed or CEC stopped: False) and send returns what it returns. On libreader family
		writing is done by the CEC worker thread: while still there, send returns None, and the result is noted (and
		after is called) at a subsequent read step."""
		if self.fd is None or self._oprit():
			return dupa(False) if dupa is not None else False
		date = cadru(destinatie, cod, parametri)
		oprit = self._scriereOprita
		def rezultat(n, eroare):
			if oprit is not self._scriereOprita or oprit.is_set():
				return False
			return self._scris(destinatie, cod, date, n, eroare, dupa)
		if self._cuFir() or self._cereri:
			return self._cere("scrierea in", _scrieNodReincearca, (self.scrieFd, self.fd, date, oprit),
				rezultat, asteapta=self.aml is None)
		try:
			n, eroare = self.scrieFd(self.fd, date), None
		except OSError as e:
			if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
				return self._cere("scrierea in", _scrieNodReincearca, (self.scrieFd, self.fd, date, oprit),
					rezultat, asteapta=False)
			n, eroare = 0, e
		return self._scris(destinatie, cod, date, n, eroare, dupa)

	def _scris(self, destinatie, cod, date, n, eroare=None, dupa=None):
		"""Result of writing a message (n bytes written or error), noted in the log and in the last message status."""
		if eroare is not None:
			_jurnal("trimiterea CEC %s: %s" % (NUME_MESAJ.get(cod, hex(cod)), eroare), "cec-trimite")
			n = 0
		trimis = bool(n and n > 0)
		campuri = {}
		durata = getattr(self, "_durataCerere", None)
		if durata is not None:
			# libreader family (0.7.5 CEC4): how long write() stayed in the driver; shows if driver is waiting for the CEC line
			campuri["ms"] = int(round(durata * 1000))
		self._noteaza("trimis", catre=destinatie & 0x0F, mesaj=NUME_MESAJ.get(cod, "%02x" % cod),
			date=hexa(bytearray(date)[2:]), ok=trimis, **campuri)
		self.ultimul = {"mesaj": NUME_MESAJ.get(cod, "%02x" % cod), "cand": self.ceas(), "trimis": trimis}
		self.raspunde = trimis
		if not trimis:
			motiv = "driverul a ramas ocupat" if getattr(eroare, "errno", None) in (
				errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR) else "televizorul nu raspunde la CEC"
			_jurnal("CEC: mesajul %s nu s-a trimis (%s)" % (self.ultimul["mesaj"], motiv),
				"cec-netrimis")
		return dupa(trimis) if dupa is not None else trimis

	def trimiteNumele(self, destinatie=CEC_TV, dupa=None):
		"""<Set OSD Name> with current name (numeTv: from settings or simplified model); after(sent) as in
		send."""
		try:
			nume = self.nume() or NUME_REZERVA
		except Exception as e:
			_jurnal("numele pe televizor: %r" % (e,), "cec-nume")
			nume = NUME_REZERVA
		nume = numeAles(nume) or NUME_REZERVA

		def trimis(ok):
			self.numeTrimis = {"nume": nume, "cand": self.ceas(), "trimis": ok}
			if ok:
				_jurnal("numele pe televizor: %s" % nume, "cec-nume-trimis")
			return dupa(ok) if dupa is not None else ok
		return self.trimite(destinatie, CEC_SET_OSD_NAME, nume.encode("ascii", "replace"), dupa=trimis)

	def anunta(self):
		"""After opening: <Report Physical Address> to all and name to TV; again at ANUNT_REPETA_MS as long as CEC is not
		ready (write = 0), at most ANUNT_INCERCARI times. On the libreader family, addresses are read by the CEC worker thread,
		and the announcement leaves after them."""
		if self.fd is None or self._oprit():
			return
		if self._cuFir():
			self._cereAdresele(self._anuntaLa)
			return
		self._adreseDinDriver()
		self._anuntaLa(self.adresaFizica())

	def _anuntaLa(self, a):
		"""Announcement with physical address `a` (None: without <Report Physical Address>); rest after name writing."""
		if a is not None:
			self.trimite(CEC_TOTI, CEC_REPORT_PHYSICAL_ADDRESS, a + bytes(bytearray([self.tipAparat()])))
		self.trimiteNumele(dupa=self._dupaAnunt)

	def _dupaAnunt(self, ok):
		"""Name left (ok) or not (CEC still denied): announcement again, then TV code and active source.
		Nothing after CEC stop or node close (announcement clock remains stopped)."""
		if self.fd is None or self.blocat:
			return
		if not ok and self.incercariAnunt < ANUNT_INCERCARI:
			self.incercariAnunt += 1
			try:
				self.timerAnunt.start(ANUNT_REPETA_MS, True)
			except Exception as e:
				_jurnal("anuntul CEC: %r" % (e,), "cec-anunt")
			return
		try:
			if self.codTv is None and self.telecomanda():
				self.intreabaCodTv()        # TV might not ask anymore (it remembered the device)
		except Exception as e:
			_jurnal("codul televizorului: %r" % (e,), "cec-cod-tv")
		self.intreabaSursa()
		self.sursaDacaTvPeNoi()

	def intreabaSursa(self):
		"""Once, after the first good announcement, while it is unknown what the TV shows: <Request Active Source> to all.
		The device on screen (or TV, on its tuner) responds with <Active Source>; an address that is not ours says
		TV shows something else (active = False), so at standby and shutdown only <Inactive Source> leaves."""
		if self.sursaIntrebata or self.activ is not None or self.fd is None:
			return False
		self.sursaIntrebata = True
		try:
			self.sursaIntrebataLa = self.ceasLucru()
		except Exception:
			pass
		try:
			return self.trimite(CEC_TOTI, CEC_REQUEST_ACTIVE_SOURCE)
		except Exception as e:
			_jurnal("intrebarea sursei active: %r" % (e,), "cec-sursa")
			return False

	def sursaDacaTvPeNoi(self):
		"""<Active Source> only when messages say TV is on receiver input (source now, or at standby
		entry without another message since) and TV keys are on: TV finds out to whom it sends keys,
		without being turned on or moved. At startup, without messages, nothing."""
		try:
			era = self.activ or self.activLaStandby
			self.activLaStandby = False
			if self.fd is not None and self.telecomanda() and not self.inStandby() and era:
				return self.anuntaSursaActiva()
		except Exception as e:
			_jurnal("sursa activa: %r" % (e,), "cec-sursa")
		return False

	# ---- received messages

	def _pasCitire(self):
		try:
			# Only while protection has consumers. Same node and same worker
			# confirm power; without response, old observation expires.
			acum = self.ceasLucru()
			if (self.fd is not None and self.putereTvConsumataLa is not None
				and 0 <= acum - self.putereTvConsumataLa < TV_CEC_INTREABA_S
				and (self.putereTvIntrebataLa is None or not 0 <= acum - self.putereTvIntrebataLa < TV_CEC_INTREABA_S)):
				self.putereTvIntrebataLa = acum
				self.trimite(CEC_TV, CEC_GIVE_DEVICE_POWER_STATUS)
			if self.notificator is not None and self.fd is not None:
				self._pasCuNotificator()
			else:
				self.citeste()
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	# ---- PRF0212B: read on demand (notifier), with clock as safety net

	def stareCitire(self):
		"""How received messages are read: {"mode": "event" / "clock", "ms": clock interval, "brought", "missed",
		"refused": reason for notifier stop or None}."""
		return {"mod": self.modCitire if self.notificator is not None else "ceas", "ms": self.intervalCitire(),
			"notificator": self.notificator is not None, "aduse": self.aduseNotificator, "ratate": self.rateNotificator,
			"refuzat": self.notificatorRefuzat}

	def _pornesteNotificatorul(self):
		"""Notifier on the open node (usual node, main thread), at test: clock stays at the interval until
		now until the notifier brings EVENIMENT_PROBA messages without missing any."""
		if self.faceNotificator is None or self.notificatorRefuzat or self.fd is None or self.notificator is not None:
			return
		self.modCitire = "ceas"
		self.aduseNotificator = self.rateNotificator = self.goaleNotificator = 0
		self._verificaDeLa = None
		try:
			self.notificator = self.faceNotificator(self.fd, self._laNotificare)
		except Exception as e:
			self.notificator = None
			_jurnal("CEC: fara notificator pe nod (%r); citirea ramane la ceas" % (e,), "cec-eveniment")

	def _opresteNotificatorul(self):
		"""Notifier stopped (at node close or after it missed). Object remains held: it can stop even from its own
		call, and enigma2 is not allowed to delete it then."""
		n, self.notificator = self.notificator, None
		self.modCitire = "ceas"
		self._verificaDeLa = None
		self._opresteTimer(self.timerVerificare)
		if n is not None:
			try:
				n.stop()
			except Exception:
				pass
			self._notificatorOprit = n

	def _renuntaLaNotificator(self, motiv):
		aduse, ratate, era = self.aduseNotificator, self.rateNotificator, self.modCitire
		self.notificatorRefuzat = motiv
		self._opresteNotificatorul()
		self._repornesteCeasulCitirii()
		_jurnal("CEC: %s; notificatorul oprit, citirea ramane la ceas, %d ms (aduse de el %d, ratate %d, era %s)" % (
			motiv, self.intervalCitire(), aduse, ratate, era), "cec-eveniment")

	def _repornesteCeasulCitirii(self):
		if self.fd is not None and self.timerCitire is not None:
			try:
				self.timerCitire.start(self.intervalCitire(), False)
			except Exception as e:
				_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")

	def _laNotificare(self, _ce=None):
		"""The driver has something to read: current read step. After EVENIMENT_PROBA, if reads have data and no missed messages,
		the clock switches to CITIRE_LENTA_MS; EVENIMENT_GOALE consecutive wakeups without data stop the notifier."""
		try:
			if self.notificator is None or self.fd is None:
				return
			inainte = self.octetiCititi
			self.citeste()
			if self.octetiCititi != inainte:
				self.goaleNotificator = 0
				self.aduseNotificator += 1
				if (self.modCitire != "eveniment" and self.aduseNotificator >= EVENIMENT_PROBA
						and self.notificator is not None):
					self.modCitire = "eveniment"
					self._repornesteCeasulCitirii()
					_jurnal("CEC: driverul anunta mesajele primite (%d aduse consecutiv); citirea la cerere, ceasul de "
						"siguranta la %d ms" % (self.aduseNotificator, CITIRE_LENTA_MS), "cec-eveniment")
			elif self.notificator is not None:
				self.goaleNotificator += 1
				if self.goaleNotificator >= EVENIMENT_GOALE:
					self._renuntaLaNotificator("poll() arata date de %d ori la rand fara nimic de citit" % self.goaleNotificator)
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	def _pasCuNotificator(self):
		"""Clock step with the notifier enabled. A message shown by poll(0) is left to the notifier: _verificaNotificarea
		comes after VERIFICARE_NOTIFICARE_MS. Timers are before poll(), and a busy loop might reach the check before the
		notifier. The backup read does not stop it: it resumes its probe with the fast clock. Without a shown
		message, the read so far remains the safety net."""
		if self._verificaDeLa is not None:
			return
		if self.pollFd(self.fd) is True:
			self._verificaDeLa = self.octetiCititi
			try:
				if self.timerVerificare is None:
					self.timerVerificare = self.faceTimer(self._verificaNotificarea)
				self.timerVerificare.start(VERIFICARE_NOTIFICARE_MS, True)
				return
			except Exception as e:
				self._verificaDeLa = None
				_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")
		inainte = self.octetiCititi
		self.citeste()
		if self.octetiCititi != inainte:
			self._ratat("poll(0) nu a aratat un mesaj primit")

	def _verificaNotificarea(self):
		try:
			de_la, self._verificaDeLa = self._verificaDeLa, None
			if de_la is None or self.fd is None or self.notificator is None or self.octetiCititi != de_la:
				return       # the notifier took the message in the meantime (or stopped)
			self.citeste()
			if self.octetiCititi != de_la:
				self._ratat("poll() nu a trezit bucla la un mesaj primit")
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	def _ratat(self, motiv):
		"""The clock read data. This does not prove a notifier defect: it might not have received a turn yet. A
		driver that does not wake up remains on the fast clock; a good one can prove reading on demand again."""
		self.rateNotificator += 1
		self.aduseNotificator = 0
		self.goaleNotificator = 0
		if self.modCitire != "ceas":
			self.modCitire = "ceas"
			self._repornesteCeasulCitirii()

	def citeste(self):
		"""Everything currently in the driver queue, split into records; each receives its response. Returns how many records
		were read. Does not block: read() returns 0 when the queue is empty (on the libreader family, reading is done by the CEC
		worker thread, see _citesteInFir)."""
		if self.blocat and not self._incearcaReluarea():
			return 0
		if self._cereri or (self.fd is not None and self._cuFir()):
			return self._citesteInFir()
		if self.fd is None:
			return 0
		control = False
		if self.dupaPoll:
			are = self.pollFd(self.fd)
			if are is False:
				acum = self.ceas()
				if self.citireSigura is not None and 0 <= (acum - self.citireSigura) * 1000 < CITIRE_SIGURA_MS:
					return 0
				self.citireSigura = acum
				control = True
		inainte = len(self.tampon)
		for _i in range(CITIRI_PE_PAS):
			try:
				date = self.citesteFd(self.fd, 256)
			except (IOError, OSError) as e:
				if getattr(e, "errno", None) not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
					_jurnal("citirea CEC: %s" % e, "cec-citeste")
				break
			if not date:
				break
			self.octetiCititi += len(date)
			self.tampon.extend(bytearray(date))
		if control and len(self.tampon) > inainte:
			self.dupaPoll = False
			_jurnal("CEC: poll() nu a aratat un mesaj primit; citirea revine la fiecare pas", "cec-poll")
		return self._imparte()

	def _imparte(self):
		"""The complete records from the buffer, each with its response; returns how many there were."""
		n = 0
		while True:
			r = self._inregistrare()
			if r is None:
				break
			n += 1
			try:
				self._primit(*r)
			except Exception as e:
				_jurnal("raspunsul CEC: %r" % (e,), "cec-raspuns")
		return n

	def _citesteInFir(self):
		"""read() on the libreader family. The read step (poll, read, addresses while unknown) is performed by the CEC worker thread,
		at most one at a time; here, ready results (and the open response) are retrieved, it is checked if a call remained in
		the driver, and records are split. The main thread does not touch the node."""
		self._iaRezultatele()
		if self._oprit():
			return 0
		if self.fd is not None and not self._citireInCoada:
			adrese = self.logica is None or self.adresa is None
			self._citireInCoada = True
			self._cere("citirea din", _pasCitireNod, (self.citesteFd, self.pollFd, self._ioctlPe, self.fd,
				bool(self.dupaPoll), adrese, self._firDeLucru(), self.aml.citeste if self.aml else None),
				self._citit, asteapta=False)
		return self._imparte()

	def _citit(self, rezultat, eroare):
		"""The result of a read step performed by the CEC worker thread: data in the buffer, addresses."""
		self._citireInCoada = False
		if eroare is not None:
			_jurnal("citirea CEC: %r" % (eroare,), "cec-citire")
			return
		date, eroareCitire, adrese = rezultat
		if eroareCitire is not None and getattr(eroareCitire, "errno", None) not in (errno.EAGAIN, errno.EWOULDBLOCK,
				errno.EINTR):
			_jurnal("citirea CEC: %s" % eroareCitire, "cec-citeste")
		if adrese is not None:
			self._adreseVenite(adrese)
		if date and self.fd is not None:
			self.tampon.extend(bytearray(date))

	def _cuFir(self):
		"""libreader family: all calls on the node pass through the CEC worker thread (inFir, initialized once, before
		the first call)."""
		if self.inFir is None:
			if self.dupaPoll is None:
				self.dupaPoll = citireDupaPoll()
			self.inFir = bool(self.dupaPoll)
		return self.inFir

	def _firDeLucru(self):
		if self._lucru is None:
			self._lucru = FirCec(self.ceasLucru)
		return self._lucru

	def _cere(self, ce, functie, argumente, dupa, asteapta=True):
		"""libreader family: function(*arguments) on the CEC worker thread, after requests placed earlier; after(result,
		error) on the main thread, when finished. With the thread free, the main thread waits at most CITIRE_ASTEAPTA_S (a
		standard call takes under a millisecond); otherwise, the result is retrieved at a subsequent read step. Returns what
		after returns, or None when the request is not finished yet (or CEC is stopped and it was
		not placed). With asteapta=False (read step, at CITIRE_MS, the result does not go to the caller), the main thread does
		not wait at all: the result is retrieved by a clock after PRELUARE_MS (_preia), so received messages (and
		TV remote control keys) also arrive in a few milliseconds, not at the next step. Report 388460 (SF8008, CPU busy with
		a plugin): the 10 ms wait held the main thread for 10-19 ms per step on average, with peaks of 90-170 ms, because after
		it, the main thread regains the GIL late (measured on Linux with Python 3.14 and 1-3 busy threads)."""
		if self._oprit():
			return None
		c = CerereCec(ce, functie, argumente, dupa)
		liber = not self._cereri
		self._cereri.append(c)
		self._firDeLucru().pune(c)
		if liber and not self._iau:
			if asteapta or not self._preiaDupa(PRELUARE_MS):
				c.gata.wait(CITIRE_ASTEAPTA_S)
				self._iaRezultatele()
		return c.raspuns

	def _preiaDupa(self, ms):
		"""The clock (a single one) that retrieves CEC worker thread results after `ms`. False if a clock cannot be
		created (no eTimer, old probes): then _cere waits as before."""
		try:
			t = getattr(self, "timerPreluare", None)
			if t is None:
				t = self.timerPreluare = self.faceTimer(self._preia)
			if t is None:
				return False
			t.start(ms, True)
			return True
		except Exception as e:
			_jurnal("preluarea CEC: %r" % (e,), "cec-preluare")
			return False

	def _preia(self):
		"""Ready results of the CEC worker thread (read step) and records arrived with them, on the main thread. If the worker
		thread has not finished yet, the result is retrieved by the next read step (which also checks for calls remaining
		in the driver)."""
		try:
			self._iaRezultatele()
			if not self._oprit():
				self._imparte()
				if self._cereri:
					self._preiaDupa(PRELUARE_MS)
			elif self.fd is None and (self._scriereOprita.is_set() or self._redeschideDupa):
				# No periodic reads while disabled. Only finish the outstanding close.
				self._preiaDupa(CITIRE_MS)
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	def asteaptaScrierile(self, secunde):
		"""Full shutdown: at most `secunde`, until the CEC worker thread finishes the submitted requests (libreader family),
		then their results. On other boards, writes are already done. Returns True if nothing is left in progress."""
		termen = time.monotonic() + secunde
		for c in list(self._cereri):
			ramas = termen - time.monotonic()
			if ramas <= 0 or not c.gata.wait(ramas):
				break
		self._iaRezultatele()
		return not self._cereri

	def _iaRezultatele(self):
		"""libreader family: results of requests finished by the CEC worker thread, in order, until the first
		unfinished one; after(...) of each, on the main thread. 0.7.5 CEZ: a call that lasted CITIRE_BLOCATA_S or more,
		but returned, no longer stops CEC (duration is measured by the worker thread after it regains the GIL, so during a
		heavy zap it includes waiting for the main thread, lordjedy SF8008): only one line in the log."""
		if self._iau:
			return
		self._iau = True
		try:
			while self._cereri and self._cereri[0].gata.is_set() and not self.blocat:
				c = self._cereri.pop(0)
				if c.durata >= CITIRE_BLOCATA_S and not c.lenta:
					self._lent(c, c.durata, None, intors=True)
				self._durataCerere = c.durata     # 0.7.5 CEC4: how long the call stayed in the driver (line "sent", ms=)
				try:
					c.raspuns = c.dupa(c.rezultat, c.eroare)
				except Exception as e:
					_jurnal("CEC: %r" % (e,), "cec-rezultat")
				finally:
					self._durataCerere = None
		finally:
			self._iau = False

	def _oprit(self):
		"""True when CEC is stopped; on the libreader family, it stops it now if the call the worker thread is on has not returned
		for CITIRE_BLOCATA_S and the thread is actually in the driver (0.7.5 CEZ: wchan, firInDriver; in futex it only waits for
		the GIL or queue, during a heavy zap: one line in the log, CEC continues). Stopped CEC resumes here when the call remaining
		in the driver has returned (_incearcaReluarea). Thread state is read from /proc, not from the CEC node: the main thread
		still does not touch the node."""
		if self._finalizat:
			return True
		if self.blocat:
			return not self._incearcaReluarea()
		for c in self._cereri:
			if c.gata.is_set():
				continue
			if c.pornit is not None:
				acum = self.ceasLucru()
				durata = acum - c.pornit
				if durata >= CITIRE_BLOCATA_S and (c.verificatLa is None or not 0 <= acum - c.verificatLa < VERIFICA_FIR_S):
					c.verificatLa = acum
					stare = None
					try:
						stare = self.stareFir(getattr(self._lucru, "tid", None))
					except Exception:
						pass
					if firInDriver(stare):
						self._blocheaza(c, durata, stare)
						return True
					if not c.lenta:
						self._lent(c, durata, stare)
			break
		return False

	def _lent(self, c, durata, stare, intors=False):
		"""0.7.5 CEZ: a call that passed CITIRE_BLOCATA_S without being in the driver (or returned in the meantime): one line
		in the interface log and one in the CEC log (once per request); CEC does not stop."""
		c.lenta = True
		wchan = stare[1] if stare else ""
		campuri = {"ce": c.ce, "s": round(durata, 1)}
		if wchan:
			campuri["wchan"] = wchan
		if intors:
			campuri["intors"] = True
		self._noteaza("lent", **campuri)
		if intors:
			_jurnal("CEC: %s %s a durat %.1f s, dar s-a intors (firul de lucru a asteptat dupa firul principal); CEC "
				"merge mai departe" % (c.ce, CEC, durata), "cec-lent")
		else:
			_jurnal("CEC: %s %s dureaza de %.1f s, dar firul de lucru nu e in driver (%s); CEC merge mai departe" % (
				c.ce, CEC, durata, wchan or "ruleaza"), "cec-lent")

	def _blocheaza(self, c, durata, stare=None):
		"""A call in the driver made by the CEC worker thread did not return within CITIRE_BLOCATA_S: CEC stopped until it returns,
		without other calls, which would wait for the same driver (those in the queue are skipped: after them it receives
		CecNefacut); the thread remaining in the driver is background and no one waits for it. The read clock remains on: its steps see
		the call return and resume CEC (0.7.5 CEZ; previously CEC remained stopped until interface restart)."""
		if self._lucru is not None:
			self._lucru.opreste()    # first: a call that returns right now no longer takes the next request
		self.blocat = True
		self.raspunde = False
		self._blocataLa = c
		for alta in self._cereri:
			if alta is not c and alta.pornit is None:
				alta.sarita = True
		if self.timerAnunt is not None:
			try:
				self.timerAnunt.stop()
			except Exception:
				pass
		wchan = stare[1] if stare else ""
		campuri = {"ce": c.ce, "s": round(durata, 1)}
		if wchan:
			campuri["wchan"] = wchan
		self._noteaza("blocat", **campuri)
		_jurnal("CEC: %s %s nu s-a intors de %.1f s (driverul asteapta%s); CEC oprit pana se intoarce" % (
			c.ce, CEC, durata, (", " + wchan) if wchan else ""), "cec-blocat")

	def _incearcaReluarea(self):
		"""0.7.5 CEZ (lordjedy, TODO 13.11 20:00 and 21:05): stopped CEC resumes itself when the call remaining in the driver
		has returned and the worker thread has passed the skipped requests. The call result goes to its after (as with any
		request), skipped requests receive CecNefacut; the node closed in the meantime is closed now; with the node open, the
		announcement (address and name) leaves again, and reading continues. True if CEC is running now."""
		if not self.blocat:
			return True
		if any(not x.gata.is_set() for x in self._cereri):
			return False
		c = self._blocataLa
		ce = c.ce if c is not None else "apelul"
		durata = c.durata if c is not None and c.pornit is not None else 0.0
		if c is not None:
			c.lenta = True               # the "resumed" line already says how long it took
		self.blocat = False
		self._blocataLa = None
		self.reluari += 1
		if self._lucru is not None:
			self._lucru.reia()
		self._noteaza("reluat", ce=ce, s=round(durata, 1))
		_jurnal("CEC: %s %s s-a intors dupa %.1f s; CEC merge din nou" % (ce, CEC, durata), "cec-reluat")
		self._iaRezultatele()
		if self._deInchis is not None:
			fd, self._deInchis = self._deInchis, None
			self._inchideInFir(fd)
		if self._redeschideDupa and not self._deschidereRestanta:
			self._redeschideDupa = False
			self._deschideInFir()
		if self.fd is not None:
			self.incercariAnunt = 0
			self._pornesteAnuntul()
			self._pornesteCitirea()
		return not self.blocat

	def _inregistrare(self):
		"""Read a complete (driver header, opcode, operands) record, flushing malformed data."""
		b = self.tampon
		if len(b) < 2:
			return None
		antet, lung = b[0], b[1]
		if (not self.antetComplet and antet > 0x0F) or lung < 1 or lung > CEC_LUNGIME_MAX:
			_jurnal("CEC: mesaj de neinteles (%s), coada golita" % hexa(b[:4]), "cec-stricat")
			self.golite += 1
			self._noteaza("golit", date=hexa(b[:8]))
			self.tampon = bytearray()
			try:
				if self._cuFir():
					self._cere("golirea cozii din", self._ioctlPe, (self.fd, CEC_GOLESTE, 0), lambda r, e: None)
				else:
					self._ioctl(CEC_GOLESTE)
			except Exception:
				pass
			return None
		if len(b) < 2 + lung:
			return None
		cod = b[2]
		parametri = bytes(b[3:2 + lung])
		del b[:2 + lung]
		return antet, cod, parametri

	def _destinatieRaspuns(self, dest):
		"""Where the response goes: the driver gives the message destination (us), not the source, so to the TV; if the first
		byte is not our address, it is the one who asked."""
		noi = self.logica if self.logica is not None else CEC_LOGICA_IMPLICITA
		return CEC_TV if dest == noi else dest

	def _adresePrimite(self, antet, cod):
		"""Return (initiator, destination), leaving unavailable addresses unknown."""
		if self.antetComplet:
			return divmod(antet, 16)
		if not self.inFir:
			return None, antet
		if cod in CEC_DIFUZATE:
			return antet, CEC_TOTI
		return antet, self.logica if cod in CEC_DIRECTE else None

	def _primit(self, dest, cod, parametri):
		self.primite += 1
		mesaj = NUME_MESAJ.get(cod, "%02x" % cod)
		initiator, destinatie = self._adresePrimite(dest, cod)
		campuri = {}
		if cod == CEC_USER_CONTROL_PRESSED and parametri:
			campuri["ui"] = parametri[0]
		self._noteaza("primit", initiator=initiator, dest=destinatie, activ=self.activ,
			mesaj=mesaj, date=hexa(bytearray([cod]) + bytearray(parametri)), **campuri)
		# Keep foreign frames in the trace, but never count them as local commands.
		if self.antetComplet and destinatie != CEC_TOTI:
			if self.logica is None:
				self._adreseDinDriver()
			if self.logica is not None and destinatie != self.logica:
				return
		self.ultimaPrimire = {"mesaj": mesaj, "cand": self.ceas()}
		self._jurnalPrimire(dest, cod, parametri, mesaj)
		if cod in (CEC_SET_STREAM_PATH, CEC_ROUTING_CHANGE, CEC_ROUTING_INFORMATION) and len(parametri) >= 2:
			# <Routing Change>: [old address, new address]; the old one says if the TV is leaving us
			vechi = bytes(parametri[:2]) if cod == CEC_ROUTING_CHANGE and len(parametri) >= 4 else None
			self._caleNoua(bytes(parametri[-2:]), vechi, mesaj)
			return
		if cod == CEC_ACTIVE_SOURCE and len(parametri) >= 2:
			noi = self.adresaFizica()
			if noi is None:
				# our address is not known yet (libreader family: first seconds after opening): no conclusion
				self._amanaSursa(("sursa", bytes(parametri[:2]), None))
			elif bytes(parametri[:2]) != noi and not self._raspunsVechi(bytes(parametri[:2])):
				self._altaSursaActiva(bytes(parametri[:2]))
			return
		if cod == CEC_REQUEST_ACTIVE_SOURCE:
			# only those on screen respond: us, only if messages say so (0.7.5 CEC2: and with TV keys disabled,
			# like OE-Alliance; otherwise the TV never finds out the receiver is the active source)
			try:
				if not self.inStandby() and self.activ:
					self.anuntaSursaActiva()
			except Exception as e:
				_jurnal("sursa activa: %r" % (e,), "cec-sursa")
			return
		if cod == CEC_DEVICE_VENDOR_ID and len(parametri) >= 3:
			self._codPrimit(bytes(bytearray(parametri)[:3]), initiator)
			return
		if cod == CEC_VENDOR_COMMAND_WITH_ID and len(parametri) >= 3 and initiator == CEC_TV:
			self._codPrimit(bytes(bytearray(parametri)[:3]), initiator)
			return
		if cod == CEC_REPORT_POWER_STATUS and parametri:
			if initiator not in (None, CEC_TV):
				return
			# TV response to <Give Device Power Status> (to us; on libreader the first byte is the TV)
			self.stareTv = bytearray(parametri)[0]
			self.putereTvStinsa = self.stareTv in (CEC_IN_STANDBY, 0x03) if self.stareTv in (0, 1, 2, 3) else None
			self.putereTvLa = self.ceasLucru()
			selectat, self._meniuLaPornireTv = self._meniuLaPornireTv, None
			if self.stareTv == CEC_PORNIT:
				self._tvPornit()
				# Anynet+ can still be switching inputs during the initial Menu Status.
				# Repeat only the menu announcement, never the source or power query.
				if (selectat is not None and 0 <= self.putereTvLa - selectat <= ANYNET_MENIU_S
						and self.codTv == b"\x00\x00\xf0" and self.activ and self.meniuActiv and not self.inStandby()):
					self._meniuActivat()
			else:
				# standby (01) or transitioning (02, 03): Rsen YES no longer means power-on succeeded
				try:
					self.tvNepornitLa = self.ceasLucru()
				except Exception:
					pass
			return
		if cod == CEC_STANDBY:
			if initiator not in (None, CEC_TV):
				return
			# TV turns off: to all (V20: first byte 0x0F) or, on libreader family, with the first
			# byte of the sender (0); same thing to us
			self._tvStins()
			return
		# No directed replies to an unregistered sender or a broadcast.
		if initiator == CEC_TOTI:
			return
		dest = destinatie
		if dest == CEC_TOTI:
			return       # to all: no response
		if (cod in (CEC_USER_CONTROL_PRESSED, CEC_USER_CONTROL_RELEASED, CEC_MENU_REQUEST)
				or (cod == CEC_FEATURE_ABORT and parametri and parametri[0] == CEC_MENU_STATUS)):
			self._meniuLaPornireTv = None
		if self.logica is None:
			self._adreseDinDriver()     # a question arrived before the announcement: our address from the driver
		catre = initiator if initiator is not None else self._destinatieRaspuns(dest)
		if cod == CEC_GIVE_OSD_NAME:
			self.numeCerut = self.ceas()
			self.trimiteNumele(catre)
		elif cod == CEC_GIVE_PHYSICAL_ADDRESS:
			a = self.adresaFizica()
			if a is not None:
				self.trimite(CEC_TOTI, CEC_REPORT_PHYSICAL_ADDRESS, a + bytes(bytearray([self.tipAparat()])))
		elif cod == CEC_GIVE_DEVICE_POWER_STATUS:
			self.trimite(catre, CEC_REPORT_POWER_STATUS,
				bytes(bytearray([CEC_IN_STANDBY if self.inStandby() else CEC_PORNIT])))
		elif cod == CEC_GET_CEC_VERSION:
			self.trimite(catre, CEC_CEC_VERSION, bytes(bytearray([CEC_VERSIUNE_14])))
		elif cod == CEC_GIVE_DEVICE_VENDOR_ID:
			if self.felTv() is not None:
				self.trimite(CEC_TOTI, CEC_DEVICE_VENDOR_ID, self.codTv)
			elif self.codTv in COMPATIBILITATE_TV:
				self.trimite(catre, CEC_FEATURE_ABORT, bytes(bytearray([cod, CEC_MOTIV_COD_NECUNOSCUT])))
			else:
				# TVs can query us several times before announcing their own ID at cold start.
				self.trimite(CEC_TOTI, CEC_DEVICE_VENDOR_ID, COD_FARA_PRODUCATOR)
				if self.codTv is None and self.telecomanda():
					self.intreabaCodTv()
		elif cod == CEC_GIVE_DECK_STATUS and parametri:
			if bytearray(parametri)[0] in CEC_STARE_CERUTA:
				self.trimite(catre, CEC_DECK_STATUS, bytes(bytearray([CEC_CASETA_ALTA])))
		elif cod == CEC_VENDOR_COMMAND and parametri:
			if self.felTv() == "lg":
				self._legatura(catre, bytearray(parametri))
		elif cod == CEC_USER_CONTROL_PRESSED and parametri:
			self._tvPornit()
			if self.telecomanda():
				self.activ = True
				self.apasa(bytearray(parametri)[0])
		elif cod == CEC_USER_CONTROL_RELEASED:
			self.tvRidica = True
			if self.telecomanda():
				self.ridica()
		elif cod == CEC_MENU_REQUEST and parametri:
			if self.telecomanda():
				fel = bytearray(parametri)[0]
				if fel == CEC_MENU_ACTIV:
					self.meniuActiv = True
				elif fel == CEC_MENU_INACTIV:
					self.meniuActiv = False
				stare = CEC_MENU_ACTIV if self.meniuActiv and not self.inStandby() else CEC_MENU_INACTIV
				self.trimite(catre, CEC_MENU_STATUS, bytes(bytearray([stare])))

	# ---- TV remote control

	def intervalCitire(self):
		"""Reading at 100 ms while TV keys are on (they respond fast), otherwise at 400 ms. PRF0212B: with the
		notifier proven (messages arrive on demand), the clock is only a safety net, at CITIRE_LENTA_MS."""
		if self.modCitire == "eveniment" and self.notificator is not None:
			return CITIRE_LENTA_MS
		try:
			return CITIRE_RAPIDA_MS if self.telecomanda() else CITIRE_MS
		except Exception:
			return CITIRE_MS

	def potrivesteCitirea(self):
		"""Read clock after setting keys; stopping the setting lifts a held key."""
		if self.fd is not None and self.timerCitire is not None:
			try:
				self.timerCitire.start(self.intervalCitire(), False)
			except Exception as e:
				_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")
		try:
			if not self.telecomanda():
				self.opresteTastele()
			elif self.fd is not None and self.activ and self.meniuActiv and not self.inStandby():
				# Enabling remote control on the current input has no new Set Stream Path.
				self._meniuActivat()
		except Exception as e:
			_jurnal("telecomanda televizorului: %r" % (e,), "cec-tasta")

	def opresteTastele(self):
		"""Cancel pending menu activation and release keys when leaving this input."""
		self._meniuLaPornireTv = None
		self._opresteTimer(self.timerOk)
		self.okAsteapta = False
		self.okLung = False
		self._elibereaza()

	def _opresteTimer(self, t):
		if t is not None:
			try:
				t.stop()
			except Exception:
				pass

	def _pornesteTimer(self, nume, functie, ms):
		t = getattr(self, nume)
		if t is None:
			t = self.faceTimer(functie)
			setattr(self, nume, t)
		t.start(ms, True)

	def anuntaSursaActiva(self):
		"""<Active Source> to all: the receiver is on the TV screen, so TV keys come to it. With
		TV keys on, after it <Menu Status> "activated" (TV finds out the receiver wants the keys)
		and, upon switching to us, TV status query."""
		a = self.adresaFizica()
		if a is None:
			return False
		era = self.activ
		self.activ = True
		ok = self.trimite(CEC_TOTI, CEC_ACTIVE_SOURCE, a)
		self._meniuActivat(intreabaStarea=not era)
		return ok

	def _meniuActivat(self, intreabaStarea=False):
		try:
			if not self.telecomanda():
				return
		except Exception:
			return
		self.meniuActiv = True
		self.trimite(CEC_TV, CEC_MENU_STATUS, bytes(bytearray([CEC_MENU_ACTIV])))
		if intreabaStarea:
			self.trimite(CEC_TV, CEC_GIVE_DEVICE_POWER_STATUS)

	# ---- TV compatibility

	def felTv(self):
		"""TV type from COMPATIBILITATE_TV, or None (unknown code, no special needs, keys off, or its link not
		understood by human: for LG the "LG SIMPLINK link" setting, see legaturaPornita)."""
		if self.codTv is None:
			return None
		try:
			if not self.telecomanda():
				return None
		except Exception:
			return None
		fel = COMPATIBILITATE_TV.get(self.codTv)
		if fel is not None and not legaturaPornita(fel):
			return None
		return fel

	def intreabaCodTv(self):
		"""<Give Device Vendor ID> to the TV, at most once per COD_TV_REINTREBARE_S."""
		acum = self.ceas()
		if self.codTvIntrebat is not None and acum - self.codTvIntrebat < COD_TV_REINTREBARE_S:
			return False
		self.codTvIntrebat = acum
		return self.trimite(CEC_TV, CEC_GIVE_DEVICE_VENDOR_ID)

	def _codPrimit(self, cod, dest=None):
		"""Only use timing or known brands when the driver cannot tell us the sender."""
		initiator = dest  # Keep the legacy keyword for callers supplying the first libreader byte.
		if self.codTv is not None or initiator not in (None, CEC_TV):
			return
		sigur = initiator == CEC_TV or cod in COMPATIBILITATE_TV
		if not sigur and (self.codTvIntrebat is None or self.ceas() - self.codTvIntrebat > COD_TV_ASTEPTARE_S):
			return
		self.codTv = cod
		_jurnal("codul televizorului: %s" % hexa(bytearray(cod)), "cec-cod-tv")

	def _tvPornit(self):
		"""A sign that the TV is on (its status, a key, choosing our input): power-on can stop."""
		self.putereTvStinsa = False
		self.putereTvLa = self.ceasLucru()
		try:
			self.tvPornitLa = self.ceasLucru()
		except Exception:
			pass

	def _altaSursa(self):
		"""A message says the TV is showing something else or turned off: a power-on started earlier stops (the human chose
		something else); a "known as no" older than the power-on does not stop it."""
		try:
			self.altaSursaLa = self.ceasLucru()
		except Exception:
			pass

	def _legatura(self, catre, p):
		"""The TV's own commands for linking with the device (responses tested on the TV)."""
		c = p[0]
		if c == LEGATURA_INCEPUT and len(p) == 1:
			self.trimite(catre, CEC_VENDOR_COMMAND, bytes(bytearray([LEGATURA_CONFIRMARE, LEGATURA_TIP])))
		elif c == LEGATURA_CERERE and len(p) == 2:
			# our type (Playback): with it the TV sends keys
			self.trimite(catre, CEC_VENDOR_COMMAND, bytes(bytearray([LEGATURA_MOD, CEC_TIP_PLAYBACK])))
			if self.activ:
				self._meniuActivat()
				self.trimite(catre, CEC_REPORT_POWER_STATUS, bytes(bytearray([CEC_PORNIT])))
		elif c in (LEGATURA_RECONECTARE, LEGATURA_STARE) and len(p) == 1:
			self.trimite(catre, CEC_REPORT_POWER_STATUS, bytes(bytearray([CEC_SPRE_PORNIT])))
			self.trimite(catre, CEC_REPORT_POWER_STATUS, bytes(bytearray([CEC_PORNIT])))
		# LEGATURA_PORNIRE and others: no response (keys come anyway)

	def _caleNoua(self, adresa, vechi=None, mesaj=None):
		"""<Set Stream Path> / <Routing Change> / <Routing Information>: TV shows input `adresa` (`vechi`: where it
		left from, only at <Routing Change>). While our address is unknown, the message is deferred (_deferSource):
		before, any address, even ours, seemed "other", and standby then sent only <Inactive Source> (CEC2)."""
		noi = self.adresaFizica()
		if noi is None:
			self._amanaSursa(("cale", adresa, vechi))
			return
		if adresa == noi:
			self._opresteAltaSursa("televizorul a trecut din nou pe receptor")
			self._tvPornit()
			if self.telecomanda() and self.inStandby():
				# the TV chose the receiver input (powered on to it or from the SIMPLINK / Anynet+ list): wake-up; upon
				# exiting standby, <Active Source> leaves (laIesire). 0.8.0 CRW0: only with "Power on receiver when TV chooses
				# its input" set to Yes (factory default); if No, it remains in standby, with the "ignored" line.
				self.activ = True
				motiv = "CEC %s catre %s (televizorul a ales intrarea receptorului)" % (mesaj or "alegerea intrarii",
					textAdresa(adresa))
				if trezireLaAlegere():
					self._trezeste(motiv)
				else:
					self._noteaza("trezire_ignorata", motiv=motiv)
					_jurnal("CEC: %s; ignorat, receptorul ramane in standby (Porneste receptorul cand televizorul ii "
						"alege intrarea = Nu)" % motiv, "cec-trezire-ignorata")
			elif self.telecomanda() and not self.inStandby():
				if not self.activ:
					# Only a transition to this input sends Give Device Power Status.
					self._meniuLaPornireTv = self.ceasLucru()
				self.anuntaSursaActiva()
			else:
				self.activ = True
		else:
			era = self.activ
			self.activ = False
			self._altaSursa()
			self.activLaStandby = False
			self.opresteTastele()
			deLaNoi = vechi is not None and vechi == noi
			self._planificaAltaSursa(era, "televizorul a trecut pe %s" % textAdresa(adresa), deLaNoi)

	def _altaSursaActiva(self, adresa, cand=None):
		"""<Active Source> of another device (or the TV itself), with our address known and different."""
		era = self.activ
		self.activ = False      # another device (or the TV itself) is on screen
		if era is None and adresa == b"\x00\x00" and self.trezitLa is None and self._raspunsLaIntrebare(cand):
			self.raspunsTunerInitial = True
		self._altaSursa()
		self.activLaStandby = False
		self.opresteTastele()
		self._planificaAltaSursa(era, "alt aparat e pe ecran (Active Source %s)" % textAdresa(adresa))

	def _raspunsVechi(self, adresa, cand=None):
		"""Return True for an <Active Source> response within RASPUNS_SURSA_S of our query during TV power-on.

		The response predates the TV switching to the receiver, so it must not change activ or stop the power-on loop.
		During a cold boot, Samsung can send Active Source 0.0.0.0 just after that loop ends. Keep the response window
		for that specific case; another input remains a real source change. `cand` is the monotonic receive time for a
		deferred message, or the current time when omitted.
		"""
		if not self._raspunsLaIntrebare(cand):
			return False
		try:
			t = self.ceasLucru() if cand is None else cand
			if not self.aprindereActiva and not (adresa == b"\x00\x00" and self.activ is True and
					self.aprinsLaPornireLa is not None and 0 <= t - self.aprinsLaPornireLa < RASPUNS_SURSA_S):
				return False
		except Exception:
			return False
		self._noteaza("raspuns_vechi", adresa=textAdresa(adresa),
			motiv="raspunsul la Request Active Source de la aprindere")
		_jurnal("CEC: raspuns_vechi: Active Source %s venit dupa intrebarea noastra de la aprindere; nu schimba "
			"sursa activa si nu opreste aprinderea" % textAdresa(adresa), "cec-raspuns-vechi")
		return True

	# ---- TV on other source -> standby (cec_alta_sursa)

	def _raspunsLaIntrebare(self, cand=None):
		"""True as long as a message can be the response to our <Request Active Source> (RASPUNS_SURSA_S)."""
		try:
			t = self.ceasLucru() if cand is None else cand
			return self.sursaIntrebataLa is not None and 0 <= t - self.sursaIntrebataLa < RASPUNS_SURSA_S
		except Exception:
			return False

	def _planificaAltaSursa(self, era, motiv, deLaNoi=False):
		"""The TV switched to another source: with "Standby when TV switches to other source (CEC)" chosen and only if
		the receiver was on screen (it was True, `deLaNoi`, or it was None without being the response to our query),
		standby comes after ALTA_SURSA_PAUZA_S (_standbyAltaSursa). Returns True if it scheduled it now."""
		try:
			if self.adresaFizica() is None:
				return False      # our address is not known yet: any address might seem "other" (even ours)
			if not (era is True or deLaNoi or (era is None and not self._raspunsLaIntrebare())):
				return False
			if not standbyLaAltaSursa() or self.inStandby() or _seOpreste():
				return False
			if self.altaSursaPlanificata is not None:
				return False      # it is already counting from the first switch (LG: Routing Change, then Active Source)
			self.altaSursaPlanificata = {"cand": self.ceasLucru(), "motiv": motiv}
			_jurnal("CEC: %s; receptorul intra in standby peste %d s daca televizorul ramane acolo" % (
				motiv, ALTA_SURSA_PAUZA_S), "cec-alta-sursa")
			self._noteaza("standby_planificat", motiv=motiv, peste=ALTA_SURSA_PAUZA_S)
			self._pornesteTimer("timerAltaSursa", self._standbyAltaSursa, int(ALTA_SURSA_PAUZA_S * 1000))
			return True
		except Exception as e:
			_jurnal("standby la alta sursa: %r" % (e,), "cec-alta-sursa")
			return False

	def _opresteAltaSursa(self, motiv):
		"""The scheduled standby no longer comes (TV returned to the receiver, receiver enters standby)."""
		p, self.altaSursaPlanificata = self.altaSursaPlanificata, None
		self._opresteTimer(self.timerAltaSursa)
		if p is not None:
			_jurnal("CEC: standby-ul la alta sursa nu mai vine: %s" % motiv, "cec-alta-sursa-oprit")
			self._noteaza("standby_anulat", motiv=motiv)

	def standbyPeste(self):
		"""Seconds until the scheduled standby (web page), or None."""
		p = self.altaSursaPlanificata
		if p is None:
			return None
		try:
			return max(0, int(round(ALTA_SURSA_PAUZA_S - (self.ceasLucru() - p["cand"]))))
		except Exception:
			return None

	def _standbyAltaSursa(self):
		"""Pause passed: standby only if the TV still shows something else (active False; a TV key, choosing our input,
		or wake-up changed the state), the setting is still Yes, and the TV is not powering on right now."""
		p, self.altaSursaPlanificata = self.altaSursaPlanificata, None
		if p is None:
			return False
		try:
			if not standbyLaAltaSursa() or self.inStandby() or _seOpreste():
				return False
			if self.activ is not False or self.aprindereActiva:
				_jurnal("CEC: standby-ul la alta sursa nu mai vine: televizorul arata iar receptorul", "cec-alta-sursa-oprit")
				return False
			_jurnal("CEC: televizorul arata alta sursa de %d s, receptorul intra in standby" % ALTA_SURSA_PAUZA_S,
				"cec-alta-sursa-standby")
			self._noteaza("standby", motiv="televizorul a trecut pe alta sursa")
			(self.standbyTv or _standbyReceptor)()
			return True
		except Exception as e:
			_jurnal("standby la alta sursa: %r" % (e,), "cec-alta-sursa")
			return False

	def apasa(self, ui):
		"""<User Control Pressed>: receiver key on the usual key path; short OK = OK, held OK =
		"More keys" panel; same key again = repeat (held key)."""
		cod = TASTE_CEC.get(ui)
		self.ultimaTasta = {"ui": ui, "cod": cod, "cand": self.ceas()}
		if cod is None:
			_jurnal("telecomanda televizorului: codul CEC %02x nu are tasta pe receptor" % ui, "cec-tasta-fara")
			return
		if cod == T_OK:
			if self.okAsteapta:
				self._pornesteTimer("timerEliberare", self._laEliberare, ELIBERARE_MS)
				return
			self._elibereaza()
			self.okAsteapta = True
			self.okLung = False
			self._pornesteTimer("timerOk", self._laOkLung, OK_LUNG_MS)
			self._pornesteTimer("timerEliberare", self._laEliberare, ELIBERARE_MS)
			return
		if self.okAsteapta:
			self._okGata()
		if self.tastaTinuta == cod and cod in T_CIFRE and not self.tvRidica:
			# SMG1512A (forum 683): a TV that never sends <User Control Released> sends the same digit twice in a
			# row (2-2-0, 7-3-3) exactly like a held digit; as a repeat, NumberZap discards it (digits only work
			# on press), so 220 became 20. For it, a digit arriving again is a new press, like in OE-Alliance
			# images (there any <User Control Pressed> is a press) and like libcec when the device does not lift
			# keys. TVs that send Released (tvRidica) remain as before: same key without Released = held.
			_jurnal("telecomanda televizorului: cifra %02x din nou fara <User Control Released>: apasare noua" % ui,
				"cec-cifra-din-nou")
			self._elibereaza()
			self._tasta(cod, STEAG_APASARE)
			self.tastaTinuta = cod
		elif self.tastaTinuta == cod:
			self._tasta(cod, STEAG_REPETARE)
		else:
			self._elibereaza()
			self._tasta(cod, STEAG_APASARE)
			self.tastaTinuta = cod
		self._pornesteTimer("timerEliberare", self._laEliberare, ELIBERARE_MS)

	def ridica(self):
		"""<User Control Released>."""
		if self.okAsteapta:
			self._okGata()
		else:
			self._elibereaza()

	def _elibereaza(self):
		self._opresteTimer(self.timerEliberare)
		if self.tastaTinuta is not None:
			cod, self.tastaTinuta = self.tastaTinuta, None
			self._tasta(cod, STEAG_RIDICARE)

	def _okGata(self):
		"""OK lifted: short = OK on receiver; after panel, nothing."""
		self._opresteTimer(self.timerOk)
		self._opresteTimer(self.timerEliberare)
		self.okAsteapta = False
		if not self.okLung:
			self._tasta(T_OK, STEAG_APASARE)
			self._tasta(T_OK, STEAG_RIDICARE)
		self.okLung = False

	def _laOkLung(self):
		if self.okAsteapta and not self.okLung:
			self.okLung = True
			try:
				self.panou()
			except Exception as e:
				_jurnal("panoul Mai multe taste: %r" % (e,), "cec-panou")

	def _laEliberare(self):
		"""No repeat and no lift in ELIBERARE_MS: key is considered lifted."""
		if self.okAsteapta:
			self._okGata()
		else:
			self._elibereaza()

	# ---- TV -> receiver

	def _tvStins(self):
		"""<Standby> from TV: keys off; with "Turn off TV too (CEC)" chosen, the receiver also enters standby if
		it was on screen or unknown (not when the TV shows something else), except for cases in seStingeCuTv."""
		self.putereTvStinsa = True
		self.putereTvLa = self.ceasLucru()
		era = self.activ
		self.activ = False
		self._altaSursa()
		self.activLaStandby = False
		self.opresteTastele()
		try:
			if era is not False and self.seStingeCuTv():
				_jurnal("CEC: televizorul s-a stins, receptorul intra in standby", "cec-tv-stins")
				self._noteaza("standby", motiv="televizorul s-a stins")
				(self.standbyTv or _standbyReceptor)()
		except Exception as e:
			_jurnal("standby dupa televizor: %r" % (e,), "cec-tv-stins")

	def seStingeCuTv(self):
		"""True if the receiver follows the TV into standby now: setting chosen, receiver on, no shutdown
		or restart in progress, no wake-up in the last TREZIT_PAUZA_S (TV turning off right then), and
		no TV power-on in progress (at most APRINDERE_TERMEN_S: TV that just turns off when we turn it on)."""
		try:
			if not _cfg().cec_stinge.value:
				return False
		except Exception:
			return False
		if self.inStandby() or _seOpreste():
			return False
		if self.trezitLa is not None and self.ceasLucru() - self.trezitLa < TREZIT_PAUZA_S:
			return False
		if self.aprindereActiva:
			_jurnal("CEC: <Standby> de la televizor cat il aprindem; receptorul ramane pornit", "cec-tv-stins-aprindere")
			return False
		return True

	def _trezeste(self, motiv="televizorul a ales intrarea receptorului"):
		try:
			_jurnal("CEC: televizorul a ales intrarea receptorului, receptorul se trezeste", "cec-trezire")
			self._noteaza("trezire", motiv="televizorul a ales intrarea receptorului")
			motivTrezire(motiv)
			(self.trezesteReceptorul or _trezesteReceptorul)()
		except Exception as e:
			_jurnal("trezirea de la televizor: %r" % (e,), "cec-trezire")

	# ---- standby

	def stingeTv(self, peIntrare, dupa=None):
		"""Entering standby: <Standby> to TV, or only <Inactive Source> when it is known the receiver was not the active
		source (peIntrare False: so we don't turn off the TV of someone watching something else). None (unknown)
		= <Standby>. after(sent) as in send."""
		if peIntrare is False:
			a = self.adresaFizica()
			if a is None:
				return dupa(False) if dupa is not None else False
			return self.trimite(CEC_TV, CEC_INACTIVE_SOURCE, a, dupa=dupa)
		return self.trimite(CEC_TV, CEC_STANDBY, dupa=dupa)

	def stingeToti(self, dupa=None):
		"""0.7.5 CEC4: <Standby> also to all (0x0F), called only after <Standby> to the TV, like OE-Alliance
		(HdmiCec.py: onEnterDeepStandby and messagesWithBroadcastStandby, "to ensure TV standby"). tamiciav7's
		Samsung turned on at <Image View On>, but remained on after <Standby> to address 0. All CEC devices that
		listen enter standby (soundbar, second receiver), like OE-Alliance factory default. after(sent) as in send."""
		return self.trimite(CEC_TOTI, CEC_STANDBY, dupa=dupa)

	def pornesteTv(self):
		"""Exiting standby: <Image View On> to TV, then <Active Source> to all (our input)."""
		self.sursaAprindere = None
		ok = self.trimite(CEC_TV, CEC_IMAGE_VIEW_ON)
		a = self.adresaFizica()
		if a is None:
			_jurnal("CEC: adresa fizica nu se stie, fara Active Source", "cec-fara-adresa")
			return ok
		era = self.activ
		self.activ = True
		# Result may come later from the CEC thread. Each step has its own confirmation:
		# neither an old write nor <Menu Status> confirms this <Active Source>
		self.sursaAprindere = sursa = {"adresa": a, "trimisaLa": None}

		def trimisa(reusit):
			if reusit:
				sursa["trimisaLa"] = self.ceasLucru()
			return reusit

		ok = self.trimite(CEC_TOTI, CEC_ACTIVE_SOURCE, a, dupa=trimisa) and ok
		self._meniuActivat(intreabaStarea=not era)
		return ok


# ---------------------------------------------------------------- TV keys: injection, panel, table

NUME_NATIV = "dreambox advanced remote control (native)"


def _injecteaza(cod, steag):
	"""A key on the standard path, like from the receiver remote (eRCMapper.inject, like the web remote):
	works in all screens and in the HbbTV app. Without eRCMapper (old binary): eActionMap.keyPressed."""
	try:
		from enigma import eRCMapper
		m = eRCMapper.getInstance()
	except Exception:
		m = None
	if m is not None:
		m.inject(cod, steag)
		return
	from enigma import eActionMap
	eActionMap.getInstance().keyPressed(NUME_NATIV, cod, steag)


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		import builtins
		return builtins.__dict__["_"](text) if "_" in builtins.__dict__ else text
	except Exception:
		return text


def N_(text):
	return text


# TV remote key names, based on the CEC code sent (as usually labeled on TV
# remotes); lowercase ones are translated.
NUME_TASTA_TV = {0x00: "OK", 0x01: N_("sus"), 0x02: N_("jos"), 0x03: N_("stânga"), 0x04: N_("dreapta"), 0x09: "MENU",
	0x0A: "SETTINGS", 0x0B: "LIST", 0x0C: "FAV", 0x0D: "BACK", 0x2B: "ENTER", 0x30: "CH +", 0x31: "CH -", 0x32: "FLASHBK",
	0x33: "AUDIO", 0x35: "INFO", 0x36: "HELP", 0x44: "PLAY", 0x45: "STOP", 0x46: "PAUSE", 0x47: "REC", 0x48: "REW",
	0x49: "FF", 0x4B: ">>|", 0x4C: "|<<", 0x51: "SUBTITLE", 0x53: "GUIDE", 0x60: "PLAY", 0x61: "PLAY/PAUSE", 0x62: "REC",
	0x64: "STOP", 0x71: N_("albastru"), 0x72: N_("roșu"), 0x73: N_("verde"), 0x74: N_("galben"), 0x76: "TEXT"}
for _i in range(10):
	NUME_TASTA_TV[0x20 + _i] = str(_i)

T_PANOU = N_("Mai multe taste")
T_TABELUL = N_("Ce tastă a televizorului face ce")
T_CALE_PANOU = N_("Mai multe taste (ține apăsat OK)")
T_CALE_TELEVIZOR = N_("o face televizorul")
T_OK_TINUT = N_("ține apăsat: Mai multe taste")


def etichetaTastei(cod):
	"""Receiver key name (Viper remote label, translated)."""
	try:
		from Components import HdsTelecomenziDate as D
		b = D.DUPA_COD.get(cod)
		if b is not None:
			return _t(b[1])
	except Exception:
		pass
	return str(cod)


def tabelTaste():
	"""Receiver key table: [(code, label, TV remote key press)], in the order of the receiver
	remote. For the screen (TextBox in panel) and for the /remote-tv web page."""
	try:
		from Components import HdsTelecomenziDate as D
		coduri = [b[2] for b in D.BUTOANE_VIPER]
	except Exception:
		coduri = list(dict.fromkeys(list(TASTE_CEC.values()) + list(PANOU_TASTE) + list(TASTE_TELEVIZOR)))
	rez = []
	for cod in coduri:
		tv = []
		for ui in sorted(TASTE_CEC):
			if TASTE_CEC[ui] == cod:
				n = _t(NUME_TASTA_TV.get(ui, "%02x" % ui))
				if n not in tv:
					tv.append(n)
		if cod in TASTE_TELEVIZOR:
			cale = _t(T_CALE_TELEVIZOR)
		elif tv:
			cale = " / ".join(tv)
			if cod == T_OK:
				cale += " (%s)" % _t(T_OK_TINUT)
			if cod in PANOU_TASTE:
				cale += "; " + _t(T_CALE_PANOU)
		else:
			cale = _t(T_CALE_PANOU)
		rez.append((cod, etichetaTastei(cod), cale))
	return rez


def textTabel():
	return "\n".join("%s:  %s" % (e, c) for _cod, e, c in tabelTaste())


_sesiune = None
_panouDeschis = [False]


def deschidePanou(session=None):
	""""More keys" panel (ChoiceBox list in skin): receiver keys without a pair on the TV remote; the
	first row shows the table. Nothing in standby or while the panel is already open."""
	s = session or _sesiune
	if s is None or _inStandby() or _panouDeschis[0]:
		return False
	from Screens.ChoiceBox import ChoiceBox
	lista = [(_t(T_TABELUL), "tabel")] + [(etichetaTastei(cod), cod) for cod in PANOU_TASTE]
	_panouDeschis[0] = True
	try:
		s.openWithCallback(_dinPanou, ChoiceBox, title=_t(T_PANOU), list=lista)
	except Exception:
		_panouDeschis[0] = False
		raise
	return True


_timerPanou = [None, None]


def _dinPanou(ales=None):
	_panouDeschis[0] = False
	if not ales:
		return
	if ales[1] == "tabel":
		if _sesiune is not None:
			from Screens.TextBox import TextBox
			dlg = _sesiune.open(TextBox, textTabel())
			try:
				dlg.setTitle(_t(T_TABELUL))
			except Exception:
				pass
		return
	# Key is released after closing the panel so it reaches the screen underneath.
	_timerPanou[1] = ales[1]
	if _timerPanou[0] is None:
		_timerPanou[0] = _faTimer(_tastaDinPanou)
	_timerPanou[0].start(150, True)


def _tastaDinPanou():
	cod = _timerPanou[1]
	if cod:
		_injecteaza(cod, STEAG_APASARE)
		_injecteaza(cod, STEAG_RIDICARE)



# ---------------------------------------------------------------- HDMI output

class StandbyTv(object):
	"""Status for a running enigma2: output turned off by us, guard, CEC."""

	def __init__(self, ceas=None, timer=None, cec=None):
		self.ceas = ceas or time.time
		self.faceTimer = timer or _faTimer
		# CEC with the given clock (tests) or its own: time for the log, monotonic clock for calls remaining in the driver.
		self.cec = cec if cec is not None else Cec(ceas=ceas, timer=self.faceTimer)
		self.oprit = False                # "off" written by us in the current standby.
		self.dormi = None                 # Short wait after the CEC message at standby (time.sleep; tests replace it).
		self.timerPaza = None
		self.pazaPornita = False
		self.rescrieri = []               # Moments of rewrites in the guard (last time).
		self.limitaSpusa = False
		self.ultimaRescriere = None
		self.trezitTemporizator = False
		self.ultimaTrezire = None          # 0.8.0 CRW0: {"reason", "when"} at the last exit from standby.
		self.timerCulori = None
		self.timerNume = None
		self.timerSursa = None
		self.legat = False
		self.timerAprindere = None
		self.aprindere = None             # {"reason", "start", "sends", "ok" (successful consecutive sends)} while powering on.
		self._standbyPornire = False
		self._timerStandbyPornire = None
		self._semnStandbyRamas = None
		inStandbyCec = getattr(self.cec, "inStandby", _inStandby)
		self.cec.inStandby = lambda: self._standbyPornire or inStandbyCec()

	# ---- settings

	def leaga(self):
		"""Settings notifiers: new name leaves for TV at NUME_DUPA_MS after last change (not at every letter; and
		after a cancel, which restores the saved name), and "No" in standby starts output immediately."""
		if self.legat:
			return
		c = _cfg()
		c.cec_stinge.addNotifier(self._laCec, initial_call=False)
		c.cec_porneste.addNotifier(self._laCec, initial_call=False)
		c.hdmi_oprit.addNotifier(self._laHdmi, initial_call=False)
		# Letters written on the TV (changed), leaving the row and /settings from web (changedFinal), cancel
		# and save (callNotifiersOnSaveAndCancel: cancel restores the saved name, which must also be sent).
		c.nume_tv.addNotifier(self._laNume, initial_call=False)
		c.nume_tv.addNotifier(self._laNume, initial_call=False, immediate_feedback=False)
		c.nume_tv.callNotifiersOnSaveAndCancel = True
		c.cec_telecomanda.addNotifier(self._laTelecomanda, initial_call=False)
		c.cec_pornit.addNotifier(self._laCec, initial_call=False)
		# Volume keys: before all screens (after the key guard in ActionMap, which lets them pass); with the
		# setting on No, the function lets them through, so the receiver volume works as before.
		try:
			from enigma import eActionMap
			try:
				from Components.ActionMap import PRIORITATE_PAZITOR
			except ImportError:
				PRIORITATE_PAZITOR = -0x7FFFFFFF - 1
			eActionMap.getInstance().bindAction("", PRIORITATE_PAZITOR + 1, _laTastaVolum)
		except Exception as e:
			_jurnal("tastele de volum: %r" % (e,), "leaga-volum")
		self.legat = True

	def laTastaVolum(self, cod, steag):
		"""Volume and MUTE to the TV or soundbar, with the setting on and CEC open; 1 = key captured."""
		tinta = tintaVolum()
		# CEC off (worker thread left in driver, blocked): receiver volume, so the key is not lost.
		if tinta is None or not self.cec.deschis() or getattr(self.cec, "blocat", False):
			return 0
		mesaj = mesajVolum(cod, steag)
		if mesaj is not None:
			self.cec.trimite(tinta, mesaj[0], mesaj[1])
		return 1

	def _laTelecomanda(self, element=None):
		try:
			self.cec.potrivesteCitirea()
		except Exception as e:
			_jurnal("telecomanda televizorului: %r" % (e,), "setare-telecomanda")

	def _laCec(self, element=None):
		# AS186: standby after announcement is activated. Samsung had replied with its own
		# tuner before configuration. Any subsequent switch had already cleared this hint
		c = _cfg()
		if (element is c.cec_stinge and element.value and self.cec.raspunsTunerInitial
				and self.cec.codTv == b"\x00\x00\xf0"):
			self.cec.activ = None
		self.potrivesteCec()

	def _laNume(self, element=None):
		try:
			if self.timerNume is None:
				self.timerNume = self.faceTimer(self.trimiteNumeleNou)
			self.timerNume.start(NUME_DUPA_MS, True)
		except Exception as e:
			_jurnal("numele pe televizor: %r" % (e,), "setare-nume")

	def trimiteNumeleNou(self):
		"""Current name, only if it differs from the one sent last time (or if that one was not sent)."""
		try:
			if not self.cec.deschis():
				return False
			u = self.cec.numeTrimis
			if u and u.get("trimis") and u.get("nume") == numeTv():
				return False
			return self.cec.trimiteNumele()
		except Exception as e:
			_jurnal("numele pe televizor: %r" % (e,), "setare-nume")
			return False

	def _laHdmi(self, element=None):
		try:
			if not _cfg().hdmi_oprit.value and self.oprit:
				self._opresteePaza()
				self._pornesteIesirea("setarea a trecut pe Nu")
		except Exception as e:
			_jurnal("setarea HDMI: %r" % (e,), "setare-hdmi")

	def potrivesteCec(self):
		"""CEC node open on any receiver that has it, regardless of standby settings: the name on the TV comes only
		via CEC. Standby settings only decide if <Standby> / <Image View On> are sent. IRS1312A:
		with "HDMI-CEC" on No, the node closes (and does not open): enigma2 no longer sends or responds to anything."""
		try:
			if not cecPornit():
				if self.aprindere is not None:
					self._opresteAprinderea("CEC oprit")
				if self.cec.deschis() or getattr(self.cec, "_seDeschide", False) or \
						getattr(self.cec, "_deschidereRestanta", False) or getattr(self.cec, "_redeschideDupa", False):
					self.cec.inchide()
					if self.timerSursa is not None:
						self.timerSursa.stop()
					_jurnal("CEC oprit din setari (HDMI-CEC pe Nu)", "cec-oprit-setare")
				return
			self.cec.deschide(pe_fir=True) if isinstance(self.cec, Cec) else self.cec.deschide()
		except Exception as e:
			_jurnal("CEC: %r" % (e,), "cec-potriveste")

	# ---- writes

	def _opresteIesirea(self):
		"""VFD after display, then "off"; True if "off" reached the driver."""
		if _mesonActiv():
			from Components import HdsIesireMeson
			return HdsIesireMeson.opreste(RADACINA)
		from Components.HdsAfisajCompat import permite
		vfd = os.path.exists(VFD) and permite("alimentare")
		if vfd:
			try:
				from Components.HdsFunctiiImagine import disponibil as functieImagine
			except ImportError:  # old tests load only this module
				functieImagine = None
			if functieImagine is not None and functieImagine("afisaj"):
				# Manufacturer display keeps its own standby mode.
				vfd = False
		if vfd:
			scrie(VFD, vfdDorit(), "vfd")
		if not scrie(IESIRE, "off", "off"):
			if vfd:
				scrie(VFD, "1", "vfd")  # Output remained on: display does not stay blank.
			return False
		try:
			with io.open(SEMN, "w", encoding="ascii") as f:
				f.write(u"off")
		except (IOError, OSError) as e:
			_jurnal("semnul %s: %s" % (SEMN, e), "semn")
		return True

	def _pornesteIesirea(self, motiv):
		if _mesonActiv():
			from Components import HdsIesireMeson
			ok = HdsIesireMeson.porneste(RADACINA)
			if ok:
				self.oprit = False
			return ok
		ok = scrie(IESIRE, "on", "on")
		try:
			if os.path.exists(SEMN):
				os.remove(SEMN)
		except OSError as e:
			_jurnal("semnul %s: %s" % (SEMN, e), "semn")
		self.oprit = False
		_jurnal("iesirea HDMI pornita (%s)" % motiv, "pornita")
		return ok

	# ---- standby

	def laIntrare(self):
		"""From Screens/Standby.py, after inStandby is set (channel is already stopped)."""
		self._anuleazaPornire()
		if self._semnStandbyRamas:
			self._stergeIntentiaStandby(self._semnStandbyRamas)
		self._incheieStandbyPornire()
		_uitaMotivul()      # A reason set before standby is not for the next wake-up.
		eraActiv = False
		activMesaje = None
		try:
			activMesaje = self.cec.activ        # What the messages say (for log: Rsen NO or a message).
			eraActiv = self.peEcran()           # True, False or None (unknown).
			self.cec._opresteAltaSursa("receptorul a intrat in standby")
			self.cec.sursaAmanata = None        # A postponed source message no longer wakes up the receiver now put in standby.
			self.cec.raspunsTunerInitial = False
			self.cec.aprinsLaPornireLa = None
			self.cec.activLaStandby = eraActiv is True
			self.cec._activ = False             # No "active" row in log: it was not changed by a message.
			self.cec.opresteTastele()
		except Exception as e:
			_jurnal("tastele la standby: %r" % (e,), "cec-tasta")
		self.trezitTemporizator = False
		self.oprit = False
		self.limitaSpusa = False
		if self.aprindere is not None:
			self._opresteAprinderea("receptorul a intrat in standby")
		c = _cfg()
		trimisCec = False
		faraTv = self._faraTv()
		mesaj = "nimic (%s)" % ("ecranul era pe alt televizor" if faraTv else "Stinge si televizorul = Nu")
		if c.cec_stinge.value and not faraTv:
			mesaj = self._noteazaStingerea(eraActiv, activMesaje)
		# 0.7.5 CEC3: in hds-interfata.log (remains after shutdown and restart), not only in /tmp/hds-cec.txt.
		_jurnal("CEC la standby: mesaj=%s activ=%s pe_ecran=%s" % (mesaj, activMesaje, eraActiv), "cec-standby-mesaj")
		if c.cec_stinge.value and not faraTv and self.cec.deschis():
			try:
				# <Standby> if, after messages, the receiver was on screen or unknown; only <Inactive Source> when it is known that
				# the TV is showing something else.
				tinta = None if stingeOriceSursa() else eraActiv
				trimisCec = self.cec.stingeTv(tinta) is not False
				if tinta is not False:
					# 0.7.5 CEC4: after <Standby> to the TV and to all, like OE-Alliance (Samsung); never after
					# <Inactive Source>.
					trimisCec = (self.cec.stingeToti() is not False) or trimisCec
					self.cec.activLaStandby = False     # TV off: upon wake-up it is no longer on us.
			except Exception as e:
				_jurnal("CEC la standby: %r" % (e,), "cec-intrare")
		# 4-digit display in standby (power4x7standby, SF8008 / Ustym 4K PRO) after choosing "Standby", and when HDMI
		# output remains on: otherwise the driver keeps it off (Components/HdsAfisaj.aplicaAfisajInAsteptare).
		try:
			from Components import HdsAfisaj
			HdsAfisaj.aplicaAfisajInAsteptare(forteaza=True)
		except Exception as e:
			_jurnal("afisajul in asteptare: %r" % (e,), "afisaj-asteptare")
		if not c.hdmi_oprit.value or not _areIesire():
			return
		if trimisCec:
			# 0.7.5 CEC2: HDMI output stops only after the CEC message has been sent (on the libreader family it is written by
			# the CEC worker thread, after the main thread), like in full shutdown; before, "off" could reach the driver earlier.
			try:
				self.cec.asteaptaScrierile(STANDBY_INAINTE_DE_HDMI_S)
				(self.dormi or time.sleep)(OPRIRE_LINIE_S)
			except Exception as e:
				_jurnal("CEC la standby: %r" % (e,), "cec-intrare")
		if self._opresteIesirea():
			self.oprit = True
			_jurnal("iesirea HDMI oprita in standby (vfd %s)" % vfdDorit(), "oprita")
			self._pornestePaza()

	faraTvLa = None

	def _faraTv(self):
		"""One time: True when this exit or entry was asked for the screen on another television (trezesteFaraTv, standbyFaraTv)."""
		la, self.faraTvLa = self.faraTvLa, None
		return la is not None and 0 <= time.monotonic() - la <= FARA_TV_S

	def _noteazaStingerea(self, eraActiv, activMesaje=None, laOprire=False):
		"""A line in the CEC log at standby entry with "Turn off TV too" chosen: what the receiver knows (on screen:
		True / False / None; active = what only messages said, so pe_ecran False with active None = Rsen NO; addresses,
		Rsen, node status; raspunde_inainte = result of previous write, of this message is the next "sent" line) and what it sends (<Standby>, <Inactive Source> or
		nothing, with reason). Assistant distinguishes like this: only <Inactive Source> (receiver thought TV
		showed something else), <Standby> sent but TV on (TV ignored it), nothing sent (CEC off or denied). laOprire
		(0.7.5 CEC3): full shutdown line (path=shutdown), where <Standby> always leaves. Returns the message."""
		mesaj = "nimic"
		try:
			cec = self.cec
			if not cec.deschis():
				mesaj, motiv = "nimic", "nodul CEC inchis"
			elif cec.blocat:
				mesaj, motiv = "nimic", "CEC oprit (driverul nu raspunde)"
			elif laOprire:
				mesaj, motiv = "standby", "oprirea completa: <Standby> mereu, ca OE-Alliance"
			elif stingeOriceSursa():
				mesaj, motiv = "standby", "optiunea de stingere indiferent de sursa raportata"
			elif eraActiv is False:
				mesaj, motiv = "inactive_source", "televizorul arata alta sursa (dupa mesajele CEC sau Rsen NO)"
			else:
				mesaj, motiv = "standby", "receptorul pe ecran" if eraActiv else "nu se stie ce arata televizorul"
			try:
				rsen = tvPeIntrare()
			except Exception:
				rsen = None
			cec._noteaza("standby_tv", pe_ecran=eraActiv, activ=activMesaje, mesaj=mesaj, motiv=motiv,
				adresa=textAdresa(cec.adresaStiuta()), logica=cec.logica, rsen=rsen, raspunde_inainte=cec.raspunde, cod_tv=hexa(bytearray(cec.codTv)) if cec.codTv else None,
				drum="oprire" if laOprire else "standby")
		except Exception as e:
			_jurnal("jurnalul CEC la standby: %r" % (e,), "cec-intrare")
		return mesaj

	def peEcran(self):
		"""Cec.active (True, False, None = unknown); None becomes False when the HDMI driver says for sure that the
		TV is not connected (Rsen NO: off, or our input not taken on TVs that leave it without termination)."""
		a = self.cec.activ
		if a is None:
			try:
				if tvStins():
					return False
			except Exception:
				pass
		return a

	def laOprire(self, dormi=None, desenatLa=None, final=False):
		"""From Screens/Standby.py, at full shutdown (TryQuitMainloop 1), just before quitMainloop; at reboot (2, 3 and
		others) Standby.py does not call it. From standby nothing (TV and output were handled at input). 0.7.7 (OSD): desenatLa
		= time (time.monotonic) at which Standby.py drew "Receiver is shutting down..."; "off" on HDMI is written only after
		TEXT_OPRIRE_S from the drawing (waits only as much as remained after CEC), so that the text can be seen. 0.7.5
		CEC3, like OE-Alliance (handle_deepstandby_events and tv_standby_notinputactive = Yes by default): with "Turn off TV
		(CEC)" chosen, <Standby> ALWAYS leaves, whatever the active source is after the messages (before only <Inactive
		Source> when the receiver thought the TV was showing something else: tamiciav7's Samsung remained on), 0.7.5 CEC4:
		then <Standby> and to everyone (OE-Alliance: onEnterDeepStandby), then the short wait for messages to leave. Then,
		with "Turn off HDMI in standby" chosen, "off" on
		/proc/stb/hdmi/output on boards that have it: the TV no longer shows the last frame, frozen, while the system shuts
		down. In hds-interfata.log (remains after shutdown) the line with the sent message, active and pe_ecran. Returns True
		if it sent a CEC message."""
		if _inStandby():
			_jurnal("CEC la oprirea completa: mesaj=nimic (receptorul era in standby)", "cec-oprire-mesaj")
			return False
		c = _cfg()
		trimis = False
		if (not final and desenatLa is not None and _areIesire()
				and getattr(getattr(c, 'text_oprire_pana_iesire', None), 'value', False)):
			self._oprire_amanata = desenatLa
			return False
		activ = pe_ecran = None
		rezultat = {}          # Result of each write to the driver (also from the CEC worker thread): "tv", "all".

		def nota(cheie):
			def scris(ok):
				rezultat[cheie] = ok
				return ok
			return scris
		mesaj = "nimic (Stinge si televizorul = Nu)"
		try:
			activ = self.cec.activ
			pe_ecran = self.peEcran()
		except Exception:
			pass
		if c.cec_stinge.value:
			mesaj = self._noteazaStingerea(pe_ecran, activ, laOprire=True)
			if self.cec.deschis():
				try:
					self.cec.opresteTastele()
					# None = <Standby>, without active source gate; 0.7.5 CEC4: then also to all, like OE-Alliance.
					spreTv = self.cec.stingeTv(None, dupa=nota("tv"))
					spreToti = self.cec.stingeToti(dupa=nota("toti"))
					trimis = spreTv is not False or spreToti is not False
					self.cec.asteaptaScrierile(OPRIRE_ASTEAPTA_S)
					(dormi or time.sleep)(OPRIRE_LINIE_S)
				except Exception as e:
					_jurnal("CEC la oprirea completa: %r" % (e,), "cec-oprire")
		hdmi = "neatins"
		textul = "-"
		try:
			if c.hdmi_oprit.value and _areIesire():
				if desenatLa is not None:
					ramas = TEXT_OPRIRE_S - (time.monotonic() - desenatLa)
					if ramas > 0:
						(dormi or time.sleep)(min(ramas, TEXT_OPRIRE_S))
					textul = "%.2fs" % (time.monotonic() - desenatLa)
				hdmi = "off" if self._opresteIesirea() else "off nescris"
		except Exception as e:
			_jurnal("iesirea HDMI la oprirea completa: %r" % (e,), "cec-oprire")
		# written = <Standby> to TV, broadcast = <Standby> to all (CEC4); None = write did not finish in time; text = how
		# long "Receiver is shutting down..." stayed on screen before "off" (0.7.7, OSD; "-" without text or without off).
		_jurnal("CEC la oprirea completa: mesaj=%s %s scris=%s difuzat=%s activ=%s pe_ecran=%s hdmi=%s textul=%s" % (
			mesaj, "trimis" if trimis else "netrimis", rezultat.get("tv"), rezultat.get("toti"), activ, pe_ecran, hdmi,
			textul), "cec-oprire-mesaj")
		return trimis

	# ---- turning on TV (wake and receiver power on)

	def aprindeTv(self, motiv, intarziere=0, pornire=False):
		"""<Image View On> + <Active Source> now (or after `intarziere` ms) and again at APRINDERE_REPETA_MS, until
		TV is on and received the message (see _pasAprindere). Returns True if turning on started."""
		if self.aprindere is not None:
			self._opresteAprinderea("inlocuita (%s)" % motiv)
		self.aprindere = {"motiv": motiv, "inceput": self.cec.ceasLucru(), "trimiteri": 0, "ok": 0, "pornire": pornire}
		self.cec.sursaAprindere = None
		self.cec.aprinsLaPornireLa = None
		self.cec.aprindereActiva = True
		if self.timerAprindere is None:
			self.timerAprindere = self.faceTimer(self._pasAprindere)
		if intarziere:
			self.timerAprindere.start(intarziere, True)
		else:
			self._pasAprindere()
		return True

	def _opresteAprinderea(self, motiv, reusita=False):
		a, self.aprindere = self.aprindere, None
		self.cec.aprindereActiva = False
		if self.timerAprindere is not None:
			try:
				self.timerAprindere.stop()
			except Exception:
				pass
		if a is None:
			return
		if reusita and a["pornire"]:
			self.cec.aprinsLaPornireLa = self.cec.ceasLucru()
		_jurnal("CEC: aprinderea televizorului (%s) gata: %s; incercari: %d" % (
			a["motiv"], motiv, a["trimiteri"]), "cec-aprindere-gata")
		self.cec._noteaza("aprindere", motiv=a["motiv"], rezultat=motiv, trimiteri=a["trimiteri"])

	def _pasAprindere(self):
		a = self.aprindere
		if a is None:
			return
		cec = self.cec
		try:
			# INT2412A: also with the standby only asked for: after a restart in standby (HdsMemorieDriver) the first step, 4 s after the start,
			# comes out of the "Preparing the interface" stage before the request does, and turned on the TV in the night
			if _inStandby() or self._standbyPornire or (a["pornire"] and self._standbyInCoada()):		# at a wake the window that closes is still in the list
				return self._opresteAprinderea("receptorul e in standby")
			if cec.altaSursaLa is not None and cec.altaSursaLa > a["inceput"]:
				# Only a message received after start: at startup the TV might be on its tuner (response to <Request Active
				# Source>), and that is exactly when it must be switched to the receiver.
				return self._opresteAprinderea("televizorul arata alta intrare")
			if a["trimiteri"]:
				# Result of writes from the previous step (on the libreader family the worker thread does the sends).
				sursa = cec.sursaAprindere
				trimisa = (sursa is not None and sursa["trimisaLa"] is not None and
					sursa["trimisaLa"] >= a["inceput"] and sursa["adresa"] == cec.adresaStiuta())
				if trimisa and cec.tvPornitLa is not None and cec.tvPornitLa > a["inceput"]:
					return self._opresteAprinderea("televizorul a raspuns ca e pornit", reusita=True)
				ok = trimisa and cec.raspunde is True
				a["ok"] = a["ok"] + 1 if ok else 0
				rsen = tvPeIntrare()
				# TV said after start that it is in standby / just turning on: Rsen YES (LG keeps it off too) and
				# successful sends do not prove it turned on; repeats until it says "on" or the deadline passes.
				nepornit = cec.tvNepornitLa is not None and cec.tvNepornitLa >= a["inceput"]
				if ok and rsen is True and not nepornit:
					return self._opresteAprinderea("HDMI sus, adresa fizica luata, mesajul a plecat", reusita=True)
				if rsen is None and a["ok"] >= 2 and not nepornit:
					# Without /proc/msp/hdmi0 (e.g., Vu+ 4K) HDMI is not visible: two successful consecutive sends arrive.
					return self._opresteAprinderea("mesajul a plecat de doua ori (HDMI nu se poate citi)", reusita=True)
			if cec.ceasLucru() - a["inceput"] >= APRINDERE_TERMEN_S:
				return self._opresteAprinderea("termenul de %d s a trecut fara raspunsul televizorului" % APRINDERE_TERMEN_S)
			if cec.deschis() and not cec.blocat:
				if not a["trimiteri"]:
					_jurnal("CEC: aprind televizorul (%s): Image View On + Active Source, din nou la %d s pana raspunde" % (
						a["motiv"], APRINDERE_REPETA_MS // 1000), "cec-aprindere")
				cec.pornesteTv()
				if a["trimiteri"]:
					cec.trimite(CEC_TV, CEC_GIVE_DEVICE_POWER_STATUS)
				a["trimiteri"] += 1
		except Exception as e:
			_jurnal("aprinderea televizorului: %r" % (e,), "cec-aprindere")
		if self.aprindere is a and self.timerAprindere is not None:
			self.timerAprindere.start(APRINDERE_REPETA_MS, True)

	def aprindeLaPornire(self):
		"""From starts (mytest.py): at real receiver power on, with "Turn on TV at wake (CEC)" chosen, TV
		turns on like at wake. Not at interface reboot (system on for more than PORNIRE_UPTIME_S),
		not when clock turned it on (timer), not if interface is in standby."""
		try:
			if not cecPornit() or not _cfg().cec_porneste.value or _inStandby() or self._standbyPornire:
				return False
		except Exception:
			return False
		u = _uptime()
		if u is None or u > PORNIRE_UPTIME_S:
			return False
		if _trezitDeCeas():
			_jurnal("CEC: receptorul pornit de ceas, televizorul nu se aprinde", "cec-aprindere")
			return False
		return self.aprindeTv("pornirea receptorului", PORNIRE_DUPA_MS, pornire=True)

	def _pornestePaza(self):
		if not os.path.exists(HDMI0):
			return
		try:
			if self.timerPaza is None:
				self.timerPaza = self.faceTimer(self.pazeste)
			self.timerPaza.start(PAZA_MS, True)
			self.pazaPornita = True
		except Exception as e:
			_jurnal("paza: %r" % (e,), "paza-timer")

	def _opresteePaza(self):
		self.pazaPornita = False
		if self.timerPaza is not None:
			try:
				self.timerPaza.stop()
			except Exception:
				pass

	def pazeste(self):
		"""A step of the guard: output turned on by the platform (a TV connection) is stopped again."""
		if not self.pazaPornita:
			return
		if not self.oprit or not (_inStandby() or self._standbyPornire):
			self._opresteePaza()
			return
		try:
			text = citeste(HDMI0)
			if text is None:
				self._opresteePaza()
				return
			if iesirePornita(text):
				acum = self.ceas()
				self.rescrieri = [t for t in self.rescrieri if acum - t < 3600]
				if len(self.rescrieri) >= PAZA_LIMITA:
					if not self.limitaSpusa:
						_jurnal("paza: %d reporniri ale iesirii intr-o ora, nu mai scriu off pana se rareste" %
							PAZA_LIMITA, "paza-limita")
						self.limitaSpusa = True
				else:
					self.rescrieri.append(acum)
					self.ultimaRescriere = acum
					self.limitaSpusa = False
					if self._opresteIesirea():
						_jurnal("paza: iesirea pornita de platforma (HPD %s), oprita din nou" % contorHpd(text),
							"paza-rescrie")
		except Exception as e:
			_jurnal("paza: %r" % (e,), "paza")
		if self.pazaPornita and self.timerPaza is not None:
			self.timerPaza.start(PAZA_MS, True)

	def laIesire(self):
		"""From Screens/Standby.py, after inStandby = None and before channel startup."""
		self._anuleazaPornire()
		if self._semnStandbyRamas:
			self._stergeIntentiaStandby(self._semnStandbyRamas)
		if self._standbyPornire:
			from Screens.Standby import stergeStandbyDinCoada
			stergeStandbyDinCoada()
		self._incheieStandbyPornire()
		try:
			self.cec.trezitLa = self.cec.ceasLucru()    # A <Standby> from the TV right now no longer turns it off.
			if self.cec.activ is False:
				# "Known as not" was the status in standby (TV turned off by us or on something else); after wake-up the user
				# can turn on the TV manually to the receiver without any CEC message, so it is unknown again (otherwise
				# the full shutdown afterwards sent only <Inactive Source>, like at Wlad). True (set just now
				# by the TV input choice) remains.
				self.cec.activ = None
				self.cec.sursaIntrebata = False
		except Exception:
			pass
		self._opresteePaza()
		if self.oprit:
			self._pornesteIesirea("iesirea din standby")
		temporizator = self.trezitTemporizator
		self.trezitTemporizator = False
		self.noteazaTrezirea(temporizator)
		try:
			# The module is started by mytest; wake-up does not read a module from disk.
			oprire = sys.modules.get("Components.HdsOprireAutomata")
			if oprire is not None:
				oprire.laTrezire(temporizator)
		except Exception as e:
			_jurnal("oprirea automata la trezire: %r" % (e,), "oprire-auto-trezire")
		try:
			c = _cfg()
			if self._faraTv():
				_jurnal("CEC la trezire: nimic, ecranul e cerut pe alt televizor")
			elif c.cec_porneste.value and not temporizator and self.cec.deschis():
				self.aprindeTv("trezire")      # First step immediately (as before), then again until the TV responds.
			elif not temporizator and self.cec.deschis() and self.cec.telecomanda():
				# After a few seconds, when the image has started: <Active Source> again only if the receiver was the source
				# at standby entry and no message said otherwise (does not turn on and does not move the TV).
				if self.timerSursa is None:
					self.timerSursa = self.faceTimer(self.cec.sursaDacaTvPeNoi)
				self.timerSursa.start(SURSA_DUPA_TREZIRE_MS, True)
			if self.cec.activ is None and not temporizator and not c.cec_porneste.value and \
					not self.cec.activLaStandby and self.cec.deschis():
				# Woken by user, without "Turn on TV" and without sign that we were on screen: a TV on another input
				# says this (<Active Source> of someone else); from timer nothing, as before.
				self.cec.intreabaSursa()
		except Exception as e:
			_jurnal("CEC la trezire: %r" % (e,), "cec-iesire")
		self._culoriCurand()

	def _culoriCurand(self):
		"""A look HdmiColors after CULORI_DUPA_MS (not after a minute)."""
		try:
			if self.timerCulori is None:
				self.timerCulori = self.faceTimer(_privesteCulorile)
			self.timerCulori.start(CULORI_DUPA_MS, True)
		except Exception as e:
			_jurnal("culorile HDMI: %r" % (e,), "culori")

	def _citestePornire(self):
		if not _areIesire():
			return None
		return (iesirePornita(), os.path.exists(SEMN))

	def _incheieStandbyPornire(self):
		self._standbyPornire = False
		if self._timerStandbyPornire is not None:
			self._timerStandbyPornire.stop()

	def _standbyInCoada(self):
		try:
			from Tools import Notifications
			from Screens.Standby import Standby
		except ImportError:		# without the interface (tools, probes) nobody asks for a standby
			return False
		# INT2412A: porneste() runs in the "Preparing the interface" stage, which keeps the request aside until the first screen is there; taken
		# for one cancelled from the web, it turned on the HDMI output and the TV in the night, and the returns were counted from 0 again
		etapa = sys.modules.get("Components.HdsEtapaPornire")
		tinute = etapa.notificariTinute() if etapa is not None else ()
		return (any(n[1] is Standby for n in Notifications.notifications) or any(n[1] is Standby for n in tinute) or
			any(isinstance(n[1], Standby) for n in Notifications.current_notifications))

	def _verificaStandbyPornire(self):
		if not self._standbyPornire:
			return
		if _inStandby():
			self._incheieStandbyPornire()
		elif self._standbyInCoada():
			self._timerStandbyPornire.start(100, True)
		else:
			# Wake-up from web can remove the unfulfilled request without closing a Standby screen.
			motivTrezire("interfata web (anularea standby-ului de la pornire)")
			self.laIesire()

	def _preiaStandbyLaPornire(self):
		"""The same sign written by update, consumed once, through the standard standby queue."""
		if self._standbyPornire:
			return True
		try:
			from Components import HdsImagineOnline as I
			cale = os.path.join(I._rad(), I.STANDBY_DUPA_REPORNIRE.lstrip('/'))
			with io.open(cale, 'r', encoding='ascii') as f:
				text = f.read(16)
				vechime = self.ceas() - os.fstat(f.fileno()).st_mtime
		except (IOError, OSError, ImportError, AttributeError):
			return False
		except UnicodeError:
			text, vechime = '', -1
		if text != '1\n' or not 0 <= vechime <= STANDBY_PORNIRE_VALABIL_S:
			self._stergeIntentiaStandby(cale)
			_jurnal("intentia revenirii in standby este veche sau nevalida", "standby-pornire")
			return False
		self._standbyPornire = True
		try:
			_standbyReceptor()
			if not _inStandby() and not self._standbyInCoada():
				self._incheieStandbyPornire()
				return False
		except Exception:
			self._incheieStandbyPornire()
			raise
		# A request already accepted remains standby even if the sign disappeared between reading and consumption.
		self._stergeIntentiaStandby(cale)
		if self._standbyPornire:
			if _cfg().hdmi_oprit.value and _areIesire():
				self.oprit = self._opresteIesirea()
				if self.oprit:
					self._pornestePaza()
			if self._timerStandbyPornire is None:
				self._timerStandbyPornire = self.faceTimer(self._verificaStandbyPornire)
			self._timerStandbyPornire.start(100, True)
		_jurnal("revenirea in standby preluata la pornire", "standby-pornire")
		return True

	def _stergeIntentiaStandby(self, cale):
		try:
			os.remove(cale)
			self._semnStandbyRamas = None
		except OSError as e:
			if e.errno != errno.ENOENT:
				self._semnStandbyRamas = cale
				_jurnal("semnul revenirii in standby nu s-a sters: %s" % type(e).__name__, "standby-pornire")
			else:
				self._semnStandbyRamas = None

	def _pornirePeFir(self):
		if getattr(self, "_pornireCitire", None) is not None or _inStandby() or self._standbyPornire:
			return None
		job = {"gata": False}
		self._pornireCitire = job
		def gata():
			if self._pornireCitire is not job:
				return
			if not job["gata"]:
				job["ceas"].start(100, True)
				return
			self._pornireCitire = None
			date = job.get("date")
			if date is not None and not _inStandby() and not self._standbyPornire:
				pornita, semn = date
				if pornita is False or semn:
					motiv = "la pornire: %s" % ("iesirea era oprita" if pornita is False else "ramasa oprita de enigma2 de dinainte")
					self._pornesteIesirea(motiv)
		job["ceas"] = self.faceTimer(gata)
		def lucru():
			try:
				job["date"] = self._citestePornire()
			except Exception as e:
				_jurnal("citirea HDMI la pornire: %s" % type(e).__name__)
			finally:
				job["gata"] = True
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			self._pornireCitire = None
			return False
		job["ceas"].start(100, True)
		return None

	def _anuleazaPornire(self):
		job = getattr(self, "_pornireCitire", None)
		self._pornireCitire = None
		if job is not None:
			job["ceas"].stop()

	def laPornire(self, pe_fir=False):
		"""At startup: update intention has priority over HDMI output recovery."""
		if self._preiaStandbyLaPornire():
			return False
		if pe_fir:
			return self._pornirePeFir()
		if not _areIesire() or _inStandby():
			return False
		pornita = iesirePornita()
		semn = os.path.exists(SEMN)
		if pornita is False or semn:
			motiv = "la pornire: %s" % ("iesirea era oprita" if pornita is False else "ramasa oprita de enigma2 de dinainte")
			return self._pornesteIesirea(motiv)
		return False

	def noteazaTrezirea(self, temporizator=False):
		"""0.8.0 CRW0: row with the reason for standby exit (interface log, CEC log, hds-zap.log,
		hds-hdmi.log). Writing to files goes through HdsJurnal (log thread, no disk on main thread)."""
		motiv = _motivCerut()
		if temporizator:
			motiv = "temporizator (schimbarea canalului sau inregistrarea)"
		if not motiv:
			motiv = "necunoscut (nicio tasta, CEC, web sau temporizator stiut)"
		_uitaMotivul()
		try:
			self.ultimaTrezire = {"motiv": motiv, "cand": self.ceas()}
			self.cec._noteaza("trezire_motiv", motiv=motiv)
		except Exception:
			pass
		_jurnal("trezirea din standby: %s" % motiv)
		try:
			from Components import HdsJurnal
			for componenta in ("zap", "hdmi"):
				HdsJurnal.info(componenta, "standby", "trezirea din standby: %s" % motiv)
		except Exception as e:
			_jurnal("motivul trezirii in jurnale: %r" % (e,), "trezire-jurnal")
		return motiv

	def stare(self):
		"""For the web page (standby_tv_web.py)."""
		c = _cfg()
		acum = self.ceas()
		pornita = iesirePornita()
		return {
			"hdmi_disponibil": _areIesire(),
			"hdmi_setare": bool(c.hdmi_oprit.value),
			"in_standby": _inStandby(),
			"oprita_de_noi": bool(self.oprit),
			"iesire": None if pornita is None else ("pornita" if pornita else "oprita"),
			"paza": bool(self.pazaPornita),
			"paza_disponibila": os.path.exists(HDMI0),
			"rescrieri_ora": len([t for t in self.rescrieri if acum - t < 3600]),
			"ultima_rescriere": self.ultimaRescriere,
			"cec_disponibil": os.path.exists(CEC),
			"cec_stinge": bool(c.cec_stinge.value),
			"cec_stinge_orice_sursa": stingeOriceSursa(),
			"cec_porneste": bool(c.cec_porneste.value),
			"cec_alta_sursa": bool(c.cec_alta_sursa.value),
			"cec_standby_peste": self.cec.standbyPeste(),   # Seconds until standby to another source, or None.
			"cec_deschis": self.cec.deschis(),
			"cec_raspunde": self.cec.raspunde,
			"cec_blocat": bool(self.cec.blocat),
			"cec_ultimul": dict(self.cec.ultimul) if self.cec.ultimul else None,
			"cec_primite": self.cec.primite,
			"cec_golite": self.cec.golite,
			"cec_citire": self.cec.stareCitire(),   # PRF0212B: on request (notifier) or by clock, and why.
			"cec_ultima_primire": dict(self.cec.ultimaPrimire) if self.cec.ultimaPrimire else None,
			"nume_tv": numeTv(),
			"nume_implicit": numeImplicit(),
			"nume_trimis": dict(self.cec.numeTrimis) if self.cec.numeTrimis else None,
			"nume_cerut": self.cec.numeCerut,
			"cec_telecomanda": bool(c.cec_telecomanda.value),
			"cec_pornit": bool(getattr(c, "cec_pornit", None) is None or c.cec_pornit.value),
			"cec_trezire_cale": bool(c.cec_trezire_cale.value),
			"ultima_trezire": dict(self.ultimaTrezire) if self.ultimaTrezire else None,
			"cec_activ": self.cec.activ,          # True, False or None (unknown).
			"cec_ultima_tasta": self._ultimaTasta(),
			"adresa_fizica": textAdresa(self.cec.adresaStiuta()),
		}

	def _ultimaTasta(self):
		u = self.cec.ultimaTasta
		if not u:
			return None
		return {"cod": u.get("cod"), "ui": u.get("ui"), "cand": u.get("cand"),
			"eticheta": etichetaTastei(u["cod"]) if u.get("cod") else None}


def _privesteCulorile():
	try:
		from Components import VideoOutput
		culori = VideoOutput.hdmiColors()
		if culori is not None:
			culori.afterStandby()
	except Exception as e:
		_jurnal("culorile HDMI: %r" % (e,), "culori")


# ---------------------------------------------------------------- links in enigma2

_tv = None


def instanta():
	global _tv
	if _tv is None:
		_tv = StandbyTv()
	return _tv


def porneste(session=None):
	"""From mytest.py (runScreenTest): settings, startup safety, CEC node (name on TV)."""
	global _sesiune
	initConfig()
	if session is not None:
		_sesiune = session
	tv = instanta()
	try:
		tv.leaga()
	except Exception as e:
		_jurnal("notificatorii: %r" % (e,), "leaga")
	try:
		tv.laPornire(pe_fir=True)
	except Exception as e:
		_jurnal("siguranta la pornire: %r" % (e,), "pornire")
	tv.potrivesteCec()
	try:
		tv.aprindeLaPornire()
	except Exception as e:
		_jurnal("aprinderea la pornire: %r" % (e,), "cec-aprindere")


def laIntrare():
	try:
		instanta().laIntrare()
	except Exception as e:
		_jurnal("intrarea in standby: %r" % (e,), "intrare")


def laIesire():
	try:
		instanta().laIesire()
	except Exception as e:
		_jurnal("iesirea din standby: %r" % (e,), "iesire")


def laOprire(desenatLa=None):
	"""From Screens/Standby.py (TryQuitMainloop), only at full shutdown, right before quitMainloop; desenatLa = time
	of text drawing for shutdown (0.7.7, OSD), see HdsStandbyTv.laOprire."""
	try:
		return instanta().laOprire(desenatLa=desenatLa)
	except Exception as e:
		_jurnal("oprirea completa: %r" % (e,), "oprire")
		return False


def ascundeCadrulLaRepornire():
	"""Before dismantling the OSD, stop the output supported by the driver.

	Only restarting the entire receiver goes through here. Next startup
	restores output via laPornire, including without a sign kept in /tmp. Does not
	send Standby via CEC and does not change the front panel.
	"""
	if not IESIRE or not os.path.exists(IESIRE):
		return False
	ok = scrie(IESIRE, "off", "repornire")
	_jurnal("iesirea HDMI inaintea repornirii: %s" % ("off" if ok else "off nescris"), "hdmi-repornire")
	return ok


def incheieOprirea():
	"""After settings and timer saves: retain the original CEC then HDMI order."""
	try:
		from Screens import Standby
		if getattr(Standby, "iesireCeruta", None) == 2:
			# The standalone recovery menu never runs our HDMI startup restore.
			# Leave a live link alone, or undo our own standby blanking for a web request.
			if getattr(Standby, "iesireSpreRecuperare", False):
				if not IESIRE or not os.path.exists(IESIRE):
					return False
				if getattr(_tv, "oprit", False) or os.path.exists(SEMN):
					ok = scrie(IESIRE, "on", "recuperare")
					_jurnal("HDMI Recovery: %s" % ("on" if ok else "on nescris"), "hdmi-repornire")
					return ok
				_jurnal("HDMI Recovery: iesire pastrata", "hdmi-repornire")
				return True
			return ascundeCadrulLaRepornire()
		if _tv is None:
			return False
		desenat = getattr(_tv, '_oprire_amanata', None)
		if desenat is None:
			return False
		_tv._oprire_amanata = None
		return _tv.laOprire(desenatLa=desenat, final=True)
	finally:
		cec = getattr(_tv, "cec", None)
		if getattr(cec, "aml", None) is not None:
			try:
				from Screens.Standby import iesireCeruta
			except ImportError:
				iesireCeruta = None
			cec.incheieAml(iesireCeruta in (2, 3))


def trezitDeTemporizator():
	"""From RecordTimer.py, before wake-up for a channel change timer: no CEC at wake-up."""
	instanta().trezitTemporizator = True


def stare():
	try:
		return instanta().stare()
	except Exception as e:
		_jurnal("starea: %r" % (e,), "stare")
		return {}


def jurnalCec():
	"""CEC log (oldest first): [{t, type, ...}], for /api/standby-tv?log=1."""
	try:
		return [dict(x) for x in instanta().cec.jurnalCec]
	except Exception as e:
		_jurnal("jurnalul CEC: %r" % (e,), "jurnal-cec")
		return []

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['initConfig', 'citireDupaPoll', 'Cec.trimite'])
