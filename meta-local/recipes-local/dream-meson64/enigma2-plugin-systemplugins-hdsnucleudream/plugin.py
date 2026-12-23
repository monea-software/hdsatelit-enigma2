# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsNucleuDream (DRK0812A, 08.12.2026): la pornirea interfetei, pe Dreambox Two/One, compara nucleul care ruleaza cu cel din
/boot (nucleu_dream.stare, pe un fir) si spune pe ecran ce e de facut, fara intrebari. Cand imaginea ruleaza chiar din memoria
interna cu alt nucleu, scrie singura nucleul din /boot si reporneste o data. O singura data pe pornire (semn in /tmp)."""
import os
import threading

SEMN_PORNIRE = '/tmp/hds-nucleu-dream.facut'
SEMN_REPORNIT = '/tmp/hds-nucleu-dream.repornit'   # interfata repornita o data dupa legarea modulelor gazdei (fara bucla)
SEMN_SUNET = '/var/lib/hdsatelit/nucleu-dream-sunet-spus'   # nucleul gazdei pentru care s-a spus de sunetul la filme
DREAMAUDIO = '/dev/dvb/adapter0/dreamaudio0'
_sesiune = None
_audio = None


def _jurnal(text):
	print('[HdsNucleuDream] %s' % text)


def _limba():
	try:
		from Components.config import config
		return (config.osd.language.value or 'en')[:2].lower()
	except Exception:
		return 'en'


def _text(cheie, **valori):
	from .texte import TEXTE
	t = TEXTE.get(cheie, {})
	text = t.get(_limba()) or t.get('en') or t.get('ro') or ''
	return text % valori if valori else text


def _mesaj(cheie, placa, callback=None, timeout=60):
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	text = _text(cheie, placa=placa)
	if callback is None:
		Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO, timeout=timeout)
	else:
		Notifications.AddNotificationWithCallback(callback, MessageBox, text, type=MessageBox.TYPE_INFO, timeout=timeout)


def _inFirulPrincipal(f, *a):
	from twisted.internet import reactor
	reactor.callFromThread(f, *a)


def _dupaStare(s):
	from . import nucleu_dream as N
	N.scrieStare(s)
	v = s.get('verdict')
	placa = s.get('placa', 'two')
	_jurnal('verdict %s (ruleaza: %s | /boot: %s | %s)' % (v, s.get('ruleaza', ''), s.get('imagine', ''), s.get('nota', '')))
	if v == 'oaspete':
		_oaspete(s, placa)
	elif v in ('gpt', 'fara_antet'):
		_mesaj('ecran_nepotrivit', placa)
	elif v == 'intern_strain':
		_internStrain(placa)
	elif v == 'incercat':
		_mesaj('ecran_incercat', placa)
	elif v == 'de_scris':
		_mesaj('ecran_scriu', placa, callback=lambda *a: _scrie(placa), timeout=15)


def _areTuner():
	return os.path.exists('/dev/dvb/adapter0')


def _internStrain(placa):
	"""DRF1412A: din memoria interna, cu alt nucleu decat cel din /boot. Mesajul (Rescue Mode scrie si nucleul) numai cand se vede
	urmarea: fara /dev/dvb/adapter0 (modulele n-au mers pe nucleul acela) sau fara dreamaudio0 (dreamaudiod cade, sunetul se
	opreste). Daca nucleul e alt build cu aceleasi simboluri (0.8.0 si 0.8.1 au aceleasi CRC-uri), totul merge: numai jurnalul."""
	if _areTuner() and os.path.exists(DREAMAUDIO):
		_jurnal('din memoria interna cu alt nucleu decat /boot, dar tunerul si dreamaudio0 merg: nimic de spus')
		return
	_jurnal('din memoria interna cu alt nucleu decat /boot: tuner %s, dreamaudio0 %s' % (
		'da' if _areTuner() else 'NU', 'da' if os.path.exists(DREAMAUDIO) else 'NU'))
	_mesaj('ecran_nepotrivit', placa)


def _oaspete(s, placa):
	"""Din multiboot: cu modulele gazdei legate la pornire (S02zz-hds-module-gazda) si /dev/dvb, nimic de spus. Altfel le leg
	acum, le incarc si repornesc interfata o data (enigma2 vede tunerele numai la pornire); fara ele, mesajul."""
	if not s.get('module_gazda'):
		_jurnal('oaspete fara modulele gazdei: %s' % s.get('module_nota', ''))
		_mesaj('ecran_oaspete', placa)
		return
	if s.get('module_legate') and _areTuner():
		_jurnal('oaspete: folosesc modulele gazdei %s' % s['module_gazda'])
		_spuneSunetul(s, placa)
		return
	if os.path.exists(SEMN_REPORNIT):
		_jurnal('oaspete: modulele gazdei legate, dar tot fara /dev/dvb dupa repornirea interfetei')
		_mesaj('ecran_oaspete', placa)
		return
	from . import nucleu_dream as N

	def lucru():
		bun, nota = N.legaModuleGazda(s)
		incarcate, cazute = N.incarcaModule('/') if bun else (0, [])
		_inFirulPrincipal(_dupaModule, bun, '%s; modprobe: %d bune, cazute: %s' % (nota, incarcate, ','.join(cazute) or '-'), placa,
			s.get('ruleaza', ''))
	threading.Thread(target=lucru, name='HdsNucleuDream-module').start()


def _spuneSunetul(s, placa):
	"""Pe nucleul gazdei lipseste de obicei /dev/dvb/adapter0/dreamaudio0 (AS701, 08.12: dreamaudiod reporneste, filmele AAC/AC3
	se opresc): canalele merg, sunetul la filme nu. Se spune o data pentru fiecare nucleu al gazdei (semnul in radacina
	oaspetelui, pe disc), fara intrebari."""
	if os.path.exists(DREAMAUDIO):
		return
	ruleaza = s.get('ruleaza', '')
	try:
		with open(SEMN_SUNET) as f:
			if f.read().strip() == ruleaza:
				return
	except (IOError, OSError):
		pass
	try:
		os.makedirs(os.path.dirname(SEMN_SUNET), exist_ok=True)
		with open(SEMN_SUNET, 'w') as f:
			f.write(ruleaza + '\n')
	except (IOError, OSError):
		pass
	_jurnal('oaspete: fara %s, sunetul la filme nu merge pe nucleul gazdei' % DREAMAUDIO)
	_mesaj('ecran_oaspete_sunet', placa)


def _dupaModule(bun, nota, placa, ruleaza=''):
	_jurnal(nota)
	if bun and _areTuner():
		try:
			with open(SEMN_REPORNIT, 'w') as f:
				f.write('1\n')
		except (IOError, OSError):
			return
		# mesajul repornirii spune deja si de sunetul la filme: nu se mai spune separat pentru acest nucleu
		try:
			os.makedirs(os.path.dirname(SEMN_SUNET), exist_ok=True)
			with open(SEMN_SUNET, 'w') as f:
				f.write(ruleaza + '\n')
		except (IOError, OSError):
			pass
		_mesaj('ecran_oaspete_repornesc', placa, callback=lambda *a: _reporneste(), timeout=10)
	else:
		_mesaj('ecran_oaspete', placa)


def _reporneste():
	from enigma import quitMainloop
	quitMainloop(3)


def _scrie(placa):
	from . import nucleu_dream as N

	def lucru():
		try:
			bun, nota = N.scrieNucleu('/')
		except Exception as e:
			bun, nota = False, 'eroare: %s' % e
		_inFirulPrincipal(_dupaScriere, bun, nota, placa)
	threading.Thread(target=lucru, name='HdsNucleuDream-scrie').start()


def _dupaScriere(bun, nota, placa):
	_jurnal(nota)
	if bun:
		from enigma import quitMainloop
		quitMainloop(2)
	else:
		_mesaj('ecran_eroare', placa)


def _rezultat(session, prima, s):
	global _audio
	if session is not _sesiune:
		return
	if prima:
		_dupaStare(s)
	# Adapter discovery may finish after the boot check. The live service
	# supplies the actual tuner lock when playback starts.
	if (s.get('verdict') == 'oaspete' and s.get('module_legate')
			and not os.path.exists(DREAMAUDIO) and _audio is None):
		from .audio_tv import LiveAudio
		_audio = LiveAudio(session, DREAMAUDIO)


def _verifica(session, prima):
	from . import nucleu_dream as N
	try:
		s = N.stare('/')
	except Exception as e:
		s = {'verdict': 'necunoscut', 'nota': 'eroare: %s' % e}
	_inFirulPrincipal(_rezultat, session, prima, s)


def sessionstart(reason, session=None, **kwargs):
	global _sesiune, _audio
	if reason == 1:
		_sesiune = None
		if _audio is not None:
			_audio.close()
			_audio = None
		return
	if reason != 0 or session is None or _sesiune is not None:
		return
	_sesiune = session
	prima = not os.path.exists(SEMN_PORNIRE)
	if prima:
		try:
			with open(SEMN_PORNIRE, 'w') as f:
				f.write('1\n')
		except OSError:
			prima = False
	threading.Thread(target=lambda: _verifica(session, prima), name='HdsNucleuDream').start()


def Plugins(**kwargs):
	from Plugins.Plugin import PluginDescriptor
	return [PluginDescriptor(where=[PluginDescriptor.WHERE_SESSIONSTART, PluginDescriptor.WHERE_AUTOSTART], fnc=sessionstart)]
