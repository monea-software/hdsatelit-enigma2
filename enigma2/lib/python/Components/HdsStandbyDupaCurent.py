# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Standby optional dupa revenirea alimentarii, o singura data pe pornirea nucleului."""
import os
import time

RULAT = '/run/hds-standby-dupa-curent'
PLANIFICAT = '/etc/enigma2/hds-oprire-planificata'
BOOT = '/proc/sys/kernel/random/boot_id'


def boot_id():
    with open(BOOT, encoding='ascii') as f:
        return f.read(80).strip()


def oprirePlanificata(cod):
    """Repornirea interfetei nu schimba motivul urmatoarei porniri a nucleului."""
    if cod not in (1, 2):
        return
    try:
        with open(PLANIFICAT, 'w', encoding='ascii') as f:
            f.write(boot_id())
            f.flush()
            os.fsync(f.fileno())
    except OSError as e:
        print('[HdsStandbyDupaCurent] semnul opririi: %s' % type(e).__name__)


def primaPornire():
    """Semn in tmpfs: o cadere sau repornire GUI nu rearmeaza standby-ul."""
    try:
        fd = os.open(RULAT, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    except FileExistsError:
        return False
    except OSError:
        return False
    try:
        with open(PLANIFICAT, encoding='ascii') as f:
            plan = f.read(80).strip()
        os.unlink(PLANIFICAT)
        return not (plan and plan != boot_id())
    except FileNotFoundError:
        return True
    except OSError:
        return False


class Asteptare:
    def __init__(self, session, secunde):
        from enigma import eTimer, eActionMap
        self.session = session
        self.termen = time.monotonic() + secunde + 300
        self.ceas = eTimer()
        self.ceas.callback.append(self.pas)
        self.taste = eActionMap.getInstance()
        self.activa = True
        self.taste.bindAction('', -0x7ffffffe, self.tasta)
        self.ceas.start(int(secunde * 1000), True)

    def opreste(self):
        if self.activa:
            self.activa = False
            self.ceas.stop()
            self.taste.unbindAction('', self.tasta)

    def tasta(self, *args):
        self.opreste()
        return 0

    def pas(self):
        from Components.config import config
        from Screens import Standby
        if not self.activa:
            return
        if not config.usage.hds_standby_dupa_curent.value or Standby.inStandby or Standby.inTryQuitMainloop:
            self.opreste()
            return
        dialog = self.session.current_dialog
        if not self.session.in_exec or dialog is None or not getattr(dialog, 'ALLOW_SUSPEND', False):
            if time.monotonic() < self.termen:
                self.ceas.start(5000, True)
            else:
                self.opreste()
            return
        self.opreste()
        self.session.open(Standby.Standby)


_asteptare = None


def porneste(session):
    global _asteptare
    from Components.config import config
    if not primaPornire() or not config.usage.hds_standby_dupa_curent.value:
        return
    # Semnul driverului a fost deja memorat de Navigation, inainte sa fie sters.
    if session.nav.wasTimerWakeup():
        return
    _asteptare = Asteptare(session, int(config.usage.hds_standby_dupa_curent_secunde.value))
