# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Public name of the image's own analog converter."""
from Components.Converter.AnalogClock import AnalogClock


class EtAnalogClock(AnalogClock):
	"""Source hour/minute/second, in the format of the hand drawn on the canvas."""
