# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Program zilnic VPN. Executia foloseste exclusiv lucratorul VPN existent."""
import datetime
import json
import os
import threading
import time


def interval(s, acum):
    if not s.get('program'):
        return None
    try:
        h, m = map(int, s['program_ora'].split(':'))
        minute = int(s['program_minute'])
        if not (0 <= h < 24 and 0 <= m < 60 and 1 <= minute <= 1440):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    zi = datetime.datetime.fromtimestamp(acum).date()
    inceput = datetime.datetime.combine(zi, datetime.time(h, m)).timestamp()
    if acum < inceput:
        inceput = datetime.datetime.combine(zi - datetime.timedelta(days=1), datetime.time(h, m)).timestamp()
    return str(int(inceput)) if 0 <= acum - inceput < minute * 60 else None


class Program:
    def __init__(self, vpn, citeste, scrie, ceas=time.time):
        self.vpn, self.citeste, self.scrie, self.ceas = vpn, citeste, scrie, ceas
        self.lacat = threading.RLock()
        self.generatie = 0
        self.cheie = None
        self.in_curs = False

    def manual(self):
        with self.lacat:
            self.generatie += 1
            self.scrie({'interval': interval(self.vpn.setari(), self.ceas()), 'detinut': False})

    def pas(self):
        with self.lacat:
            s = self.vpn.setari()
            cheie = tuple(s.get(k) for k in ('program', 'program_ora', 'program_minute'))
            activ = interval(s, self.ceas())
            st = self.citeste() or {}
            if self.in_curs or self.vpn.LUCRARI.stare().get('lucreaza'):
                return
            if st.get('detinut') and (not activ or activ != st.get('interval')):
                porneste = False
            elif activ and (st.get('interval') != activ or (st.get('detinut') and not s.get('pornit') and not self.vpn.vpnViu())):
                if s.get('pornit') or self.vpn.vpnViu():
                    # Un VPN pornit de utilizator nu este oprit de program.
                    self.scrie({'interval': activ, 'detinut': False})
                    return
                porneste = True
            else:
                return
            generatie = self.generatie
            self.in_curs = True

            def lucru():
                try:
                    with self.lacat:
                        actual = self.vpn.setari()
                        if (generatie != self.generatie or
                                tuple(actual.get(k) for k in ('program', 'program_ora', 'program_minute')) != cheie or
                                (porneste and interval(actual, self.ceas()) != activ)):
                            return False, ''
                    rez = self.vpn._jobPorneste() if porneste else self.vpn._jobOpreste()
                    with self.lacat:
                        if rez[0] and generatie == self.generatie:
                            # Pastreaza proprietarul chiar daca optiunea a fost schimbata in timpul pornirii.
                            # Pasul urmator elibereaza numai tunelul pornit de acest program.
                            self.scrie({'interval': activ if porneste else st.get('interval'), 'detinut': porneste})
                    return rez
                finally:
                    with self.lacat:
                        self.in_curs = False
            n = self.vpn.LUCRARI.porneste(self.vpn.LUCRARE_PORNESTE if porneste else self.vpn.LUCRARE_OPRESTE, lucru)
            if n is None:
                self.in_curs = False


_program = None


def instaleaza(vpn):
    global _program
    if _program is not None:
        return _program
    def citeste():
        return vpn._citesteJson(os.path.join(vpn.DOSAR, 'program.json')) or {}
    def scrie(st):
        vpn._dosar(vpn.DOSAR)
        vpn._scrieAtomic(os.path.join(vpn.DOSAR, 'program.json'), json.dumps(st), 0o600)
    _program = Program(vpn, citeste, scrie)
    def bucla():
        while True:
            try:
                _program.pas()
            except Exception as e:
                vpn.jurnal('program VPN: %s' % type(e).__name__)
            time.sleep(15)
    threading.Thread(target=bucla, name='hds-vpn-program', daemon=True).start()
    return _program


def manual():
    if _program is not None:
        _program.manual()
