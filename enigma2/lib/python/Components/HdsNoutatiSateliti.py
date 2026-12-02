# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Noutatile SatBase filtrate dupa antenele configurate, fara schimbarea listei de canale."""
from urllib.parse import urlencode

def N_(text): return text

TITLU = N_("Noutățile de pe sateliții mei")
OPTIUNE = N_("Numai sateliții configurați")
NOTA = N_("SatBase arată canalele noi, schimbate și dispărute, grupate pe zile. Nu modifică lista de canale.")

def initConfig():
    from Components.config import config, ConfigSubsection, ConfigYesNo
    try:
        return config.hds_noutati_sateliti.numai
    except (KeyError, AttributeError):
        config.hds_noutati_sateliti = ConfigSubsection()
        config.hds_noutati_sateliti.numai = ConfigYesNo(default=False)
        return config.hds_noutati_sateliti.numai

def slug(pozitie):
    if isinstance(pozitie, bool) or not isinstance(pozitie, int) or not 0 <= pozitie < 3600:
        raise ValueError("pozitie")
    vest = pozitie > 1800
    grade = 3600 - pozitie if vest else pozitie
    return (str(grade // 10) + ("-" + str(grade % 10) if grade % 10 else "") + ("w" if vest else "e"))

def pozitii(manager=None):
    if manager is None:
        from Components.NimManager import nimmanager
        manager = nimmanager
    # Citire pe firul interfetei. Nu se ia intreaga lista satellites.xml.
    return sorted(set(slug(p) for p in manager.getConfiguredSats()))

def stare(element=None, manager=None):
    element = initConfig() if element is None else element
    numai = bool(element.value)
    alese = pozitii(manager) if numai else []
    # Lista goala filtrata nu inseamna toti satelitii. Serverul trateaza explicit niciunul.
    query = {"tv": "1", "zile": "30"}
    if numai:
        query["pozitii"] = ",".join(alese) if alese else "niciunul"
    return {"numai": numai, "pozitii": alese,
        "url": "https://satbase.hdsatelit.com/noutati/?" + urlencode(query),
        "titlu": TITLU, "optiune": OPTIUNE, "nota": NOTA}

def seteaza(valoare, element=None, manager=None):
    if valoare not in ("da", "nu"):
        raise ValueError("numai")
    element = initConfig() if element is None else element
    element.value = valoare == "da"
    element.save()
    from Components.config import configfile
    configfile.save()
    return stare(element, manager)

def deschide(session, element=None):
    from Components import HdsAplicatii as A
    a = dict(next(a for a in A.SCURTATURI_IMAGINE if a["id"] == "satbase"))
    a.update(id="satbase-noutati", titlu=TITLU, url=stare(element)["url"])
    return A.porneste(session, A.scurtaturaBuna(a))
