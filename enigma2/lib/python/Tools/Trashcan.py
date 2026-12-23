# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Trashcan.py: .Trash folder next to movies, names required by plugins. The image has no trash bin for movies: the folder is only created and shown, nothing is deleted automatically.
import os


def getTrashFolder(path=None):
	if not path or not os.path.isdir(path):
		return None
	return os.path.join(path, ".Trash")


def createTrashFolder(path=None):
	cale = getTrashFolder(path)
	if cale is None:
		return None
	os.makedirs(cale, exist_ok=True)
	return cale
