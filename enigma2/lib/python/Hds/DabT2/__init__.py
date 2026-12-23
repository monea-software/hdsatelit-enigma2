# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAB+ and DVB-T2 from satellite, in the image code.

Common code (tuner, relays, lists, bouquets, lamedb, windows, capture) is the same as the plugin for other images
(there it resides in Plugins/SystemPlugins/HdsComun); imports between modules are relative, so the package works
in both places. Only imagine.py relates to the image: startup from mytest.py, menu windows. dab/motor,
  dab/date DAB+ relay (separate process) and frequency list coming with the image;
  t2/motor, t2/date DVB-T2 relay (separate process), frequency list; t2/bin: T2-MI decapsulator (C).
Nothing is imported here: modules are loaded on demand.
"""
