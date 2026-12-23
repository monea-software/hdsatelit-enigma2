# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The place where HdsDab and HdsT2mi meet when both are installed. Made by hdsatelit.com.

Common code can exist in the same process in multiple copies (e.g., an old layout, with the common code copied into
each plugin). Two copies mean two sets of global variables, which do not see each other. That is why the common state
stays in a single object put in sys.modules under a fixed name (NUME_MODUL): the first one that asks for it creates
it, the others find it. Other parts of the image (Signal finding, antenna rotation) also find it by this name.

What it holds:
  - who holds the unique satellite tuner (a single owner; a plugin's request makes the other yield first,
    synchronously, before allocating the tuner);
  - which plugin registered the OSD capture (entry from Extensions and key), so it appears only once;
  - active controllers, so capture knows which station is playing now, regardless of the plugin.

Interface is small and does not change between versions; `protocol` increases only for compatible changes.
"""
import sys

NUME_MODUL = 'hdsatelit_hds_coordonator'
PROTOCOL = 1


class Coordonator(object):
    protocol = PROTOCOL

    def __init__(self):
        self.detinator = None          # controller holding the tuner
        self.captura_la = None         # name of the plugin that registered the capture
        self.tasta_legata = False
        self.controlori = {}           # plugin name -> controller
        self.captura = None            # active capture object (only one)

    # ---- unique tuner
    def cere_tuner(self, cine):
        """`cine` wants the tuner. If someone else holds it, they yield it now. Does not throw."""
        vechi = self.detinator
        if vechi is not None and vechi is not cine:
            try:
                vechi.cedeaza('tunerul e cerut de %s' % getattr(cine, 'nume', '?'))
            except Exception:
                pass
        self.detinator = cine

    def elibereaza_tuner(self, cine):
        if self.detinator is cine:
            self.detinator = None

    # ---- unique recordings
    def inregistreaza_controlor(self, nume, controlor):
        self.controlori[nume] = controlor

    def ia_captura(self, nume):
        """True if the `nume` plugin must show the capture (the first one that asks gets it)."""
        if self.captura_la is None:
            self.captura_la = nume
        return self.captura_la == nume

    def controlor_activ(self):
        """Controller currently playing one of our stations, or None."""
        for c in list(self.controlori.values()):
            try:
                if c.activ():
                    return c
            except Exception:
                pass
        return None


def obtine():
    """Common process coordinator. Creates it on the first call."""
    m = sys.modules.get(NUME_MODUL)
    c = getattr(m, 'coordonator', None) if m is not None else None
    if c is None:
        import types
        m = types.ModuleType(NUME_MODUL)
        c = Coordonator()
        m.coordonator = c
        sys.modules[NUME_MODUL] = m
    return c


def uita():
    """For testing only: delete the common coordinator."""
    sys.modules.pop(NUME_MODUL, None)
