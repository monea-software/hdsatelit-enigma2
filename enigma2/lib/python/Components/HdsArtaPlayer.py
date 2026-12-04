# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Fotografia geometriei playerului; redimensionarea fara widgeturi pe lucrator."""
import hashlib
import threading
import types
import weakref

SHA_PLAYER = '39821a773a4b4ad10c534059ad1cedb3cd0dbedef29a0e5eb1608ec48ac481eb'
WIDGETURI = ('statusIcon', 'loopIcon', 'logoIcon', 'subSynchroIcon', 'playbackInfoBaner',
	'goToSeekPointer', 'progressBar', 'bufferingCBar', 'bufferingBar')


class _Foto:
	def __getitem__(self, nume):
		return self.widgets[nume]


def adapteaza(modul):
	if modul.__name__ != 'Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer':
		return False
	cls = getattr(modul, 'IPTVExtMoviePlayer', None)
	if cls is None or getattr(cls, '_hdsImaginiFundal', False):
		return False
	try:
		cale = modul.__file__
		if cale.endswith('.pyc'):
			cale = cale[:-1]
		with open(cale, 'rb') as f:
			date = f.read(512 * 1024 + 1)
		if hashlib.sha256(date).hexdigest() != SHA_PLAYER:
			return False
		original, scalata = cls._prescaleSkinPixmaps, cls._prescaledPixmap
	except (AttributeError, OSError, TypeError):
		return False
	from Components.HdsArtaGt import _Lucrare
	principal = threading.get_ident()

	def fotografie(owner):
		marimi = []
		for n in WIDGETURI:
			instance = owner[n].instance
			if instance is None:
				marimi.append((n, None, 0, 0))
			else:
				size = instance.size()
				marimi.append((n, id(instance), size.width(), size.height()))
		dw = modul.getDesktop(0).size().width()
		return (owner.playerSkinFolder, owner.player, bool(owner.skinUsesRefCanvas), owner.REF_W,
			tuple(owner.progressBarFiles), dw, tuple(marimi))

	def inchide(s):
		s['inchis'] = True
		s['timer'].stop()
		if s.get('job') is not None:
			s['job'].inchide()

	def cere(owner):
		if threading.get_ident() != principal:
			return original(owner)
		s = getattr(owner, '_hdsImagini', None)
		if s is None:
			from enigma import eTimer
			ref = weakref.ref(owner)
			s = {'inchis': False, 'timer': eTimer(), 'job': None, 'cheie': None}
			s['timer'].callback.append(lambda: cere(ref()) if ref() is not None else None)
			owner._hdsImagini = s
			owner.onClose.append(lambda: inchide(s))
		if s['inchis']:
			return
		cheie = fotografie(owner)
		job = s.get('job')
		if job is not None and not job.inchis.is_set():
			if s['cheie'] == cheie:
				return
			job.inchide()
		s['cheie'] = cheie
		ref = weakref.ref(owner)
		def publica(date):
			owner = ref()
			if owner is None or s['inchis']:
				return
			if fotografie(owner) != cheie:
				s['timer'].start(20, True)
				return
			owner.playback['statusIcons'].update(date['status'])
			owner.playback['loopIcons'].update(date['loop'])
			if date['logo'] is not None:
				owner.playback['logoIcon'] = date['logo']
				owner['logoIcon'].setPixmap(date['logo'])
			if date['sub'] is not None:
				owner.subHandler['synchro']['icon'] = date['sub']
				owner['subSynchroIcon'].setPixmap(date['sub'])
			for n, png in date['widgets'].items():
				if owner[n].instance is not None:
					owner[n].instance.setPixmap(png)
			if date['banner'] is not None:
				owner.bannerBackdrop['default'] = date['banner']
			status = owner.playback.get('Status') or 'Play'
			owner['statusIcon'].setPixmap(owner.playback['statusIcons'].get(status))
			owner['loopIcon'].setPixmap(owner.playback['loopIcons'].get('On' if owner.playback.get('IsLoop') else 'Off'))
			owner.updateBackdrop()
		def lucru(writer):
			folder, player, canvas, ref_w, files, dw, marimi = cheie
			foto = _Foto()
			foto.playerSkinFolder, foto.player, foto.skinUsesRefCanvas, foto.REF_W = folder, player, canvas, ref_w
			foto.progressBarFiles = files
			foto.playback = {'statusIcons': {'FastForward': None}, 'loopIcons': {}, 'logoIcon': None}
			foto.subHandler = {'synchro': {'icon': None}}
			foto.bannerBackdrop = {'default': None}
			foto.widgets, schimbari = {}, {}
			for n, _ident, w, h in marimi:
				marime = types.SimpleNamespace(width=lambda w=w: w, height=lambda h=h: h)
				instance = types.SimpleNamespace(size=lambda v=marime: v,
					setPixmap=lambda png, n=n: schimbari.__setitem__(n, png))
				foto.widgets[n] = types.SimpleNamespace(instance=instance)
			globale = dict(scalata.__globals__, LoadPixmap=writer.copiaza,
				getDesktop=lambda _n: types.SimpleNamespace(size=lambda: types.SimpleNamespace(width=lambda: dw)))
			f = types.FunctionType(scalata.__code__, globale, scalata.__name__, scalata.__defaults__, scalata.__closure__)
			foto._prescaledPixmap = types.MethodType(f, foto)
			original(foto)
			return {'status': {k: v for k, v in foto.playback['statusIcons'].items() if v is not None},
				'loop': foto.playback['loopIcons'], 'logo': foto.playback['logoIcon'],
				'sub': foto.subHandler['synchro']['icon'], 'banner': foto.bannerBackdrop['default'], 'widgets': schimbari}
		try:
			s['job'] = _Lucrare(lucru, publica)
		except Exception:
			s['job'] = None
			s['timer'].start(200, True)

	cls._prescaleSkinPixmaps = cere
	cls._hdsImaginiFundal = True
	return True
