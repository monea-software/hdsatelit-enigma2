# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Collision-safe rename shared with external file-manager integrations."""
import os
from Plugins.Extensions.HdsWebControl.fisiere_core import FisiereCore


def faraSuprascriere(source, target):
	"""Use the same guarded operation as TV/web, including old FAT filesystems."""
	if os.path.dirname(source) != os.path.dirname(target):
		raise ValueError("rename requires one parent directory")
	result = FisiereCore().operate("rename", [source], name=os.path.basename(target))
	if result.get("errors"):
		raise OSError(result["errors"][0]["message"])
	if not result.get("results"):
		raise OSError("rename did not complete")
