# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel bar guard (0.7.4, OEA1): the user never loses the bar due to a plugin.

Some plugins written for other images change bar classes on load (InfoBarShowHide.__init__ replaced with their function, which
puts their element on the bar). If their function crashes (e.g., calls something the image lacks), the channel bar fails to
build entirely, and after three attempts the interface restarts uselessly.

What it does: before plugins load (mytest.py), instant() remembers the methods of the bar classes (Screens.InfoBar.InfoBar
and all classes it is made of, plus InfoBar* classes from Screens.InfoBarGenerics). When bar building crashes with a
plugin frame in the stack, repair() restores only what plugins changed (functions in Plugins.* modules), logs the guilty
plugin and what was restored, and returns True: Session.open builds the bar again, ours, without the plugin element.
Once per boot; for other screens and crashes without a plugin in the stack it does nothing (works as before)."""

_originale = {}		# class -> {name: value before plugins}
_reparat = []


def _clase():
	import Screens.InfoBar
	import Screens.InfoBarGenerics
	clase = []
	for c in Screens.InfoBar.InfoBar.__mro__:
		if c is not object:
			clase.append(c)
	for nume in dir(Screens.InfoBarGenerics):
		c = getattr(Screens.InfoBarGenerics, nume)
		if isinstance(c, type) and nume.startswith("InfoBar") and c not in clase:
			clase.append(c)
	return clase


def instantaneu():
	"""bar class methods, before plugins; an error here leaves the guard off (boot does not depend on it)"""
	try:
		for c in _clase():
			_originale[c] = dict(vars(c))
	except Exception as e:
		print("[HdsPazaBara] instantaneu:", e)


def _dinPlugin(v):
	f = getattr(v, "__func__", v)
	return (getattr(f, "__module__", None) or "").startswith("Plugins.")


def schimbate():
	"""[(class, name, este_noua)] for what plugins have put over the bar classes"""
	rez = []
	for c, vechi in _originale.items():
		for nume, v in list(vars(c).items()):
			if nume in vechi and vechi[nume] is v:
				continue
			if _dinPlugin(v):
				rez.append((c, nume, nume not in vechi))
	return rez


def repara(screen, error):
	"""True when the bar crashed from a plugin and plugin-changed methods were restored (bar can be built again)"""
	try:
		import Screens.InfoBar
		if screen is not Screens.InfoBar.InfoBar or _reparat or not _originale:
			return False
		from Components import HdsPluginExtern
		vinovat = HdsPluginExtern._pluginSiCadru(getattr(error, "__traceback__", None))
		if vinovat is None:
			return False
		puse = []
		for c, nume, noua in schimbate():
			if noua:
				delattr(c, nume)
			else:
				setattr(c, nume, _originale[c][nume])
			puse.append("%s.%s" % (c.__name__, nume))
		_reparat.append(vinovat)
		if not puse:
			print("[HDS-SAFE] bara canalului a cazut din pluginul %s/%s, dar pluginul n-a schimbat clasele barei" % (vinovat[0], vinovat[1]))
			return False
		print("[HDS-SAFE] bara canalului a cazut din pluginul %s/%s (%s, randul %s): %s; se construieste bara fara schimbarile "
			"pluginurilor (puse la loc: %s)" % (vinovat[0], vinovat[1], vinovat[2], vinovat[3], error, ", ".join(puse) or "nimic"))
		return True
	except Exception as e:
		print("[HdsPazaBara] repara:", e)
		return False
