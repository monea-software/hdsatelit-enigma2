# -*- coding: utf-8 -*-
"""Jurnalul pluginului HdsTunerRetea: /tmp/hdstunerretea.log, cel mult 256 KB, plus o copie .1.

Facut de Monea Software pentru HD Satelit. Codul PIN si cheile nu se scriu niciodata aici: cine cheama
`noteaza` da doar text deja curatat.
"""
from __future__ import absolute_import

import os
import sys
import threading
import time
import traceback

CALE = '/tmp/hdstunerretea.log'
MAXIM = 256 * 1024

_zavor = threading.Lock()
_stare = {'cale': CALE, 'ecou': False}


def seteaza(cale=None, ecou=None):
    if cale is not None:
        _stare['cale'] = cale
    if ecou is not None:
        _stare['ecou'] = ecou


def _scrie(rand):
    cale = _stare['cale']
    with _zavor:
        if _stare['ecou']:
            try:
                sys.stderr.write(rand)
            except Exception:
                pass
        if not cale:
            return
        try:
            if os.path.exists(cale) and os.path.getsize(cale) > MAXIM:
                vechi = cale + '.1'
                try:
                    if os.path.exists(vechi):
                        os.remove(vechi)
                    os.rename(cale, vechi)
                except OSError:
                    pass
            with open(cale, 'ab') as f:
                f.write(rand.encode('utf-8', 'replace') if not isinstance(rand, bytes) else rand)
        except Exception:
            pass


def noteaza(eticheta, text):
    try:
        acum = time.time()
        rand = '%s.%03d [%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(acum)),
                                      int(acum * 1000) % 1000, eticheta, text)
    except Exception:
        rand = '[%s] %r\n' % (eticheta, text)
    _scrie(rand)


def eroare(eticheta, text):
    try:
        urma = traceback.format_exc()
    except Exception:
        urma = ''
    noteaza(eticheta, '%s\n%s' % (text, urma.rstrip()))
