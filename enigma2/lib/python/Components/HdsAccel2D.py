# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAccel2D.py: "2D acceleration on video board" setting.
#
# Screen rendering can use the board's 2D engine (TDE HiSilicon, via libhiaccel): large
# rectangle fills and simple 32 bit copies. The C++ part (lib/gdi/accel.cpp) decides at interface boot:
#   - First what exists: /dev/hi_tde, u4/u5 receiver, libhiaccel.so library (loaded with dlopen only when used;
#     an image without it boots the same); if anything is missing, drawing remains on the CPU without any message,
#     and the setting is not shown (neither on TV nor on web);
#   - Acceleration is ON by default: a new image has no file and tries the card. The only off switch is
#     /etc/enigma2/hds-fara-accel, placed by the "Off" choice here, by C++ after a crash with the card on, by tools/enigma2.sh
#     after 3 unexpected stops in 10 minutes, or by hand from ssh (touch, when the screen is no longer visible);
#     its first line is the reason. /etc/enigma2/hds-cu-accel (the file of images where acceleration had to be
#     on) no longer means anything: with or without it, acceleration is on; it is deleted at the next choice;
#   - It performs a test (fill and copy into invisible memory, read back), and during use, it verifies
#     every call; upon any failure, it draws with the CPU;
#   - While the card draws, it holds the /tmp/hds-accel.activ sign, deleted at clean enigma2 exit; found at boot (an
#     interface crash with the card used, put back by tools/enigma2.sh after a signal exit, except for the stop
#     requested by the watchdog, which is not a crash: after it, enigma2.sh deletes the sign and the one on disk) =
#     writes hds-fara-accel and draws with the CPU ("crash-in-progress" code), so a library crash does not restart the
#     interface in a loop;
#   - In the first 10 minutes with the card used, it also holds the /etc/enigma2/hds-accel.lucru sign (on disk,
#     survives a receiver reboot, which /tmp does not see: kernel lock and watchdog, or power outage); found at the
#     second consecutive boot = writes hds-fara-accel ("reboot" code), so a card that locks the kernel does not
#     restart the receiver in a loop;
#   - logs what happened in /tmp/hds-accel.stare: "started"/"stopped"/"waiting", a code and details.
# Here: the config.usage.hds_accel_2d setting sets or removes the stop file. THE FILE is the truth, and the
# setting follows it at boot. The change is visible at the next interface boot. The same functions are used by the
# web page (HdsWebControl/accel_web.py). Also here, after 10 minutes with the interface alive (a main loop
# clock), the hds-accel.work flag is cleared: board boot succeeded, restart counting resets.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import os



def _(text):
    """Translation upon use, including after changing the menu language."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)


def N_(text):
    """Catalog marker for texts translated only at display time."""
    return text

FISIER_OPRIT = '/etc/enigma2/hds-fara-accel'
# Image file where acceleration was to be enabled: no effect now, deleted at next selection.
FISIER_VECHI = '/etc/enigma2/hds-cu-accel'
FISIER_STARE = '/tmp/hds-accel.stare'
# Mark set by accel.cpp when the board starts drawing (HISI_WORK_MARK); deleted from here after FEREASTRA_MS.
FISIER_LUCRU = '/etc/enigma2/hds-accel.lucru'
FEREASTRA_MS = 10 * 60 * 1000
# First line added to FISIER_OPRIT by the "Off" selection (C++ writes it in the boot state as a detail).
MOTIV_SETARE = 'oprita din setari'
# the beginning of the first row set by automatic shutdown (accel.cpp, tools/enigma2.sh)
MOTIV_AUTOMAT = 'oprita automat'

# Code written by accel.cpp -> what it means, in simple words (web page and log).
TEXTE_COD = {
	'ok': N_('Pornită: umplerile mari se fac pe placa video.'),
	'asteapta-proba': N_('Pornită, dar proba de la pornire nu s-a făcut încă.'),
	'setare': N_('Oprită din setări: totul se desenează cu procesorul.'),
	'cadere': N_('Oprită singură: pornirea plăcii de data trecută nu s-a terminat (interfața sau receptorul s-a oprit '
		'între timp). Se poate porni din nou din setări.'),
	'cadere-in-lucru': N_('Oprită singură: interfața s-a oprit neașteptat cât placa video desena ecranul. '
		'Se poate porni din nou din setări.'),
	'repornire': N_('Oprită singură: receptorul a repornit de două ori la rând în primele 10 minute cât placa video '
		'desena ecranul (blocare sau pană de curent). Se poate porni din nou din setări.'),
	'lipsa-tde': N_('Nu există: receptorul nu are motorul 2D (/dev/hi_tde lipsește).'),
	'alt-receptor': N_('Nu există: receptorul nu este din familia u4/u5.'),
	'lipsa-biblioteca': N_('Nu există: biblioteca plăcii (libhiaccel.so) lipsește din imagine.'),
	'lipsa-showiframe': N_('Oprită: programul de sistem al plăcii (showiframe) nu pornise încă.'),
	'biblioteca': N_('Oprită: biblioteca plăcii (libhiaccel.so) nu s-a putut încărca.'),
	'functie': N_('Oprită: biblioteca plăcii nu are funcțiile cunoscute (altă versiune a ei).'),
	'init': N_('Oprită: biblioteca plăcii nu a pornit motorul 2D.'),
	'proba': N_('Oprită: proba de la pornire a ieșit greșit, totul se desenează cu procesorul.'),
	'memorie': N_('Oprită: nu este memorie pentru probă.'),
	'eroare': N_('Oprită în timpul folosirii: placa a lucrat greșit sau prea încet. '
		'Totul se desenează cu procesorul până '
		'la următoarea pornire a interfeței.'),
}
# Codes indicating the receiver (or image) has no 2D acceleration at all: setting is hidden.
CODURI_INDISPONIBIL = ('lipsa-tde', 'alt-receptor', 'lipsa-biblioteca')
TEXT_NECUNOSCUT = N_('Nu există în interfața pornită acum (versiune fără accelerarea 2D) sau interfața încă pornește.')
# Code "setting" with the reason provided by automatic shutdown (the stop file was not placed by the user).
TEXT_OPRITA_AUTOMAT = (N_('Oprită singură, după o problemă cu placa video: totul se desenează cu procesorul. Se poate '
	'porni din nou din setări.'))


def pornita_in_setari():
	"""True if acceleration is allowed to start at the next interface boot: stop file is missing.
	Default (new image, no files): True."""
	return not os.path.exists(FISIER_OPRIT)


def seteaza(pornita):
	"""started=True: removes the stop file (user choice overrides automatic shutdown); started=False: adds
	the stop file, only if missing (settings screen save also calls the notification: a reason written by
	automatic shutdown remains). Old boot file is deleted if it exists. Returns True if successful."""
	try:
		if pornita:
			if os.path.exists(FISIER_OPRIT):
				os.remove(FISIER_OPRIT)
		elif not os.path.exists(FISIER_OPRIT):
			with open(FISIER_OPRIT, 'w') as f:
				f.write(MOTIV_SETARE + '\n')
		if os.path.exists(FISIER_VECHI):
			os.remove(FISIER_VECHI)
		return True
	except Exception as eroare:
		print('[HdsAccel2D] nu pot schimba %s: %s' % (FISIER_OPRIT, eroare))
		return False


def stare(cale=None):
	"""What the interface decided at boot: {'stare': 'on'|'off'|'wait'|None, 'code', 'text', 'details'}."""
	try:
		with open(cale or FISIER_STARE) as f:
			randuri = f.read(2000).split('\n')
	except Exception:
		return {'stare': None, 'cod': '', 'text': _(TEXT_NECUNOSCUT), 'detalii': ''}
	cuvant = randuri[0].strip() if randuri else ''
	cod = randuri[1].strip() if len(randuri) > 1 else ''
	detalii = randuri[2].strip() if len(randuri) > 2 else ''
	if cuvant not in ('pornit', 'oprit', 'asteapta'):
		return {'stare': None, 'cod': cod, 'text': _(TEXT_NECUNOSCUT), 'detalii': detalii}
	text = TEXTE_COD.get(cod, cuvant)
	if cod == 'setare' and detalii.startswith(MOTIV_AUTOMAT):
		text = TEXT_OPRITA_AUTOMAT
	return {'stare': cuvant, 'cod': cod, 'text': _(text), 'detalii': detalii}


def disponibila(cale=None):
	"""True if the receiver and started interface have 2D acceleration (setting is shown on TV and web): C++ wrote
	the state at boot and did not find a missing board, different receiver, or missing library. Without the
	state file (interface built without acceleration, e.g., PC emulator): False."""
	s = stare(cale)
	return s['stare'] is not None and s['cod'] not in CODURI_INDISPONIBIL


# Last value written to disk by setting (or read at boot); notification changes the file only when the setting value
# is different: saving a screen (all rows) or config.usage.save() does not delete an hds-fara-accel placed in the
# meantime via ssh or elsewhere.
_aplicata = [None]
# Clock that closes the 10-minute window (kept here, otherwise lost).
_fereastra = []


def _aplica(element):
	valoare = bool(element.value)
	if valoare == _aplicata[0]:
		return
	if seteaza(valoare):
		_aplicata[0] = valoare


def inchideFereastra():
	"""Interface has been active for 10 minutes with the board in use: disk mark is deleted, a reboot from now on is not attributed
	to the board. Returns True if the mark no longer exists."""
	try:
		if os.path.exists(FISIER_LUCRU):
			os.remove(FISIER_LUCRU)
		return True
	except Exception as eroare:
		print('[HdsAccel2D] nu pot sterge %s: %s' % (FISIER_LUCRU, eroare))
		return False


def pornesteFereastra():
	"""If the board is drawing (accel.cpp wrote the mark at this boot), start the 10-minute clock. On a receiver without
	a board, or with it off, it does nothing (mark is missing)."""
	del _fereastra[:]
	if not os.path.exists(FISIER_LUCRU):
		return False
	try:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(inchideFereastra)
		ceas.start(FEREASTRA_MS, True)
		_fereastra.append(ceas)
		return True
	except Exception as eroare:
		print('[HdsAccel2D] fereastra de 10 minute: %s' % eroare)
		return False


def initConfig():
	"""From InitUsageConfig: setting follows the stop file (default on); a change from the settings screen adds
	or removes the file immediately, and "Cancel" reverts it to the saved value (notification is called on both
	save and cancel, but changes the file only when the value differs from the last set one).
	SystemInfo["HdsAccel2D"] hides the row in setup.xml (requires) on a receiver without acceleration. Also starts
	the 10-minute hds-accel.lucru clock."""
	from Components.config import config, ConfigYesNo
	element = ConfigYesNo(default=True)
	config.usage.hds_accel_2d = element
	element.value = pornita_in_setari()
	_aplicata[0] = bool(element.value)
	element.save()
	element.callNotifiersOnSaveAndCancel = True
	element.addNotifier(_aplica, initial_call=False)
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsAccel2D"] = disponibila()
	except Exception as eroare:
		print('[HdsAccel2D] SystemInfo: %s' % eroare)
	pornesteFereastra()
