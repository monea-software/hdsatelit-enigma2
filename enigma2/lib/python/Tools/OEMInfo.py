# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The web interface requests the make and model; we read the same data as boxbranding.


def getOEMShowDisplayModel():
	from boxbranding import getDisplayModel
	return getDisplayModel()


def getOEMShowDisplayBrand():
	from boxbranding import getMachineBrand
	return getMachineBrand()


def getOEMShowModel():
	from boxbranding import getBoxType
	return getBoxType()
