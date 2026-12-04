# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Termen pentru comenzile de stare ale unui convertor extern observat pe interfata."""
import os
import subprocess
import sys
import threading

TERMEN_S = 1.0
_originalRun = getattr(subprocess.run, '_hdsOriginal', subprocess.run)
_FUNCTII = frozenset(('_check_wireguard', '_check_openvpn'))


def _verificareVpn():
	if threading.current_thread() is not threading.main_thread():
		return False
	cadru = sys._getframe(1)
	try:
		for _ in range(24):
			if cadru is None:
				break
			if (cadru.f_globals.get('__name__') == 'Components.Converter.LukaVpn'
				and cadru.f_code.co_name in _FUNCTII):
				return True
			cadru = cadru.f_back
	finally:
		del cadru
	return False


def _comandaDeStare(cmd, shell):
	if isinstance(cmd, str):
		if not shell or any(c in cmd for c in '|;&><\n\r`$*?['):
			return None
		try:
			import shlex
			cmd = shlex.split(cmd)
		except ValueError:
			return None
	if not isinstance(cmd, (list, tuple)) or not cmd or any(not isinstance(x, str) for x in cmd):
		return None
	p = os.path.basename(cmd[0])
	args = cmd[1:]
	if p in ('pidof', 'pgrep', 'ps'):
		return list(cmd)
	if p == 'wg' and (not args or args[0] == 'show'):
		return list(cmd)
	if p == 'ip' and args and args[0] in ('link', 'address', 'addr', 'route') and (len(args) == 1 or args[1] in ('show', 'list')):
		return list(cmd)
	if p == 'ifconfig' and (not args or (len(args) == 1 and (args[0] == '-a' or not args[0].startswith('-')))):
		return list(cmd)
	return None


def _ruleaza(*args, **kwargs):
	if kwargs.get('executable') is not None or not _verificareVpn():
		return _originalRun(*args, **kwargs)
	cmd = args[0] if args else kwargs.get('args')
	argv = _comandaDeStare(cmd, kwargs.get('shell', False))
	if argv is None:
		return _originalRun(*args, **kwargs)
	kw = dict(kwargs)
	termen = kw.get('timeout')
	if termen is None or termen > TERMEN_S:
		kw['timeout'] = TERMEN_S
	if kw.get('shell'):
		kw['shell'] = False
	if args:
		args = (argv,) + args[1:]
	else:
		kw['args'] = argv
	r = _originalRun(*args, **kw)
	r.args = cmd
	return r


def instaleaza():
	if not getattr(subprocess.run, '_hdsStareVpn', False):
		_ruleaza._hdsStareVpn = True
		_ruleaza._hdsOriginal = _originalRun
		subprocess.run = _ruleaza
