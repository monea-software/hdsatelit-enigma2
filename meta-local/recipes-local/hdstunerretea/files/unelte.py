# -*- coding: utf-8 -*-
"""Mici ajutoare comune pentru HdsTunerRetea: ceasul monoton, scrierea atomica, textul.

Facut de Monea Software pentru HD Satelit. Merge pe Python 2.7 si 3.x.
"""
from __future__ import absolute_import

import os
import time

# Python 2.7 nu are time.monotonic. Toti timpii de siguranta (motor, tacere) trec pe aici.
monoton = getattr(time, 'monotonic', time.time)

try:
    TEXT = unicode                   # Python 2
except NameError:
    TEXT = str                       # Python 3


def scrie_atomic(cale, octeti, mod=0o600):
    """Scrie in cale.tmp cu drepturile date, apoi inlocuieste fisierul. Pe Python 2.7 rename nu inlocuieste
    un fisier existent pe Windows, de aceea se sterge intai (doar la probele de pe PC)."""
    dosar = os.path.dirname(cale)
    if dosar and not os.path.isdir(dosar):
        os.makedirs(dosar, 0o700)
    tmp = cale + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_BINARY', 0), mod)
    try:
        os.write(fd, octeti)
        try:
            os.fsync(fd)
        except (OSError, AttributeError):
            pass
    finally:
        os.close(fd)
    try:
        os.chmod(tmp, mod)
    except OSError:
        pass
    inlocuieste = getattr(os, 'replace', None)
    if inlocuieste is not None:
        inlocuieste(tmp, cale)
    else:
        try:
            os.rename(tmp, cale)
        except OSError:
            os.remove(cale)
            os.rename(tmp, cale)


def citeste(cale, maxim=1048576):
    try:
        with open(cale, 'rb') as f:
            return f.read(maxim)
    except (OSError, IOError):
        return None


def text_utf8(octeti):
    if octeti is None:
        return None
    if isinstance(octeti, TEXT):
        return octeti
    return octeti.decode('utf-8', 'replace')


def pentru_enigma2(text):
    """Pe Python 2 widget-urile enigma2 vor str (octeti UTF-8), pe Python 3 vor str."""
    if TEXT is not str and isinstance(text, TEXT):
        return text.encode('utf-8')
    return text
