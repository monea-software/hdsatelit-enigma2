# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# TextBoundary.py: how much space a text written with a font takes, when the width is given (size given by targetSize). The names and arguments are those
# required by other image plugins (file manager, graphical EPG). It is measured with a hidden label, child of the given window, which is removed immediately.
from enigma import eLabel


def getTextBoundarySize(instance, font, targetSize, text):
	eticheta = eLabel(instance)
	try:
		eticheta.hide()
		eticheta.setFont(font)
		eticheta.resize(targetSize)
		eticheta.setText(text)
		return eticheta.calculateSize()
	finally:
		eticheta.hide()
