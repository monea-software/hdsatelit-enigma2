# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""PNT2212A: the small update of 0.8.0 and the first one of 0.8.2, for receivers with little memory. At the start of the interface it puts
in HdsActualizari the hand-over of an update that does not fit in RAM (HdsPredare.py, the same file the image has from 0.8.3, where this does
nothing); from then on the update from the menu works. No name, so it is in no menu."""
from Plugins.Plugin import PluginDescriptor


def porneste(reason=0, **kwargs):
	if reason == 0:
		try:
			from Components import HdsActualizari
			from .HdsPredare import leaga
			print("[HdsPredare] legat: %s" % leaga(HdsActualizari))
		except Exception as e:
			print("[HdsPredare] %r" % (e,))


def Plugins(**kwargs):
	return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=porneste)]
