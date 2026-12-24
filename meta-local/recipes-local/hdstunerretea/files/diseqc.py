# -*- coding: utf-8 -*-
"""Filtrul DiSEqC si starea motorului pentru HdsTunerRetea. Contractul: CONTRACT-TUNER.md, sectiunea 9.

Facut de Monea Software pentru HD Satelit. Functii pure: timpul se da din afara (secunde monotone), deci se
probeaza pe PC fara ceas adevarat.
"""
from __future__ import absolute_import, division

ADRESE_FARA_MOTOR = frozenset([0x00, 0x10, 0x11, 0x12, 0x14, 0x15, 0x18])
ADRESE_POZITIONER = frozenset([0x30, 0x31, 0x32])
COMENZI_FARA_MOTOR = frozenset([0x00, 0x01, 0x02, 0x03, 0x10, 0x11, 0x38, 0x39] + list(range(0x20, 0x30)) +
                               list(range(0x5A, 0x5E)))

STOP = 0x60
LIMITE_OPRITE = 0x63
STARE_POZITIE = 0x64
LIMITA_EST = 0x66
LIMITA_VEST = 0x67
SPRE_EST = 0x68
SPRE_VEST = 0x69
MEMOREAZA = 0x6A
GOTO = 0x6B
GOTOX = 0x6E
RECALCULEAZA = 0x6F

# comanda -> (lungimea ceruta, cere bifa)
POZITIONER = {
    STOP: (3, False),
    STARE_POZITIE: (3, False),
    GOTO: (4, False),
    GOTOX: (5, False),
    LIMITE_OPRITE: (3, True),
    LIMITA_EST: (3, True),
    LIMITA_VEST: (3, True),
    SPRE_EST: (4, True),
    SPRE_VEST: (4, True),
    RECALCULEAZA: (6, True),
    MEMOREAZA: (4, None),        # 6A 00 = limite pornite (fara bifa), 6A nn = memoreaza (cu bifa)
}

TERMEN_CONTINUA_S = 60.0
TERMEN_GOTO_S = 120.0
TERMEN_PASI_S = 10.0

MESAJ_STOP = (0xE0, 0x31, STOP)
MESAJ_LIMITE_PORNITE = (0xE0, 0x31, MEMOREAZA, 0x00)


class Refuz(Exception):
    """nume = PARAMETRI_INVALIZI, DISEQC_INTERZIS, MOTOR_REGLAJ_DEZACTIVAT sau MOTOR_BLOCAT_PROBA."""

    def __init__(self, nume, text=''):
        Exception.__init__(self, nume)
        self.nume = nume
        self.text = text


def octeti_mesaj(msg):
    """Lista de intregi 0-255, lungime 3-6. Arunca Refuz PARAMETRI_INVALIZI."""
    try:
        m = [int(x) for x in msg]
    except Exception:
        raise Refuz('PARAMETRI_INVALIZI', 'msg nu e lista de octeti')
    if not 3 <= len(m) <= 6 or any(x < 0 or x > 255 for x in m):
        raise Refuz('PARAMETRI_INVALIZI', 'msg are %d octeti' % len(m))
    return m


def e_pozitioner(msg):
    m = list(msg)
    return len(m) >= 3 and 0xE0 <= m[0] <= 0xE3 and m[1] in ADRESE_POZITIONER


def verifica(msg, bifa_motor, fara_motor):
    """Intoarce lista de octeti daca mesajul poate pleca, altfel arunca Refuz."""
    m = octeti_mesaj(msg)
    incadrare, adresa, comanda = m[0], m[1], m[2]
    if incadrare in (0x70, 0x71):
        if 4 <= len(m) <= 6:
            return m
        raise Refuz('DISEQC_INTERZIS', 'JESS cu lungime gresita')
    if not 0xE0 <= incadrare <= 0xE3:
        raise Refuz('DISEQC_INTERZIS', 'incadrare %02X' % incadrare)
    if adresa in ADRESE_FARA_MOTOR:
        if comanda in COMENZI_FARA_MOTOR:
            return m
        raise Refuz('DISEQC_INTERZIS', 'comanda %02X la adresa %02X' % (comanda, adresa))
    if adresa not in ADRESE_POZITIONER:
        raise Refuz('DISEQC_INTERZIS', 'adresa %02X' % adresa)
    regula = POZITIONER.get(comanda)
    if regula is None:
        raise Refuz('DISEQC_INTERZIS', 'comanda de motor %02X' % comanda)
    lungime, cere_bifa = regula
    if len(m) != lungime:
        raise Refuz('DISEQC_INTERZIS', 'comanda %02X cu %d octeti' % (comanda, len(m)))
    if comanda == MEMOREAZA:
        cere_bifa = m[3] != 0
    sigura = comanda == STOP or (comanda == MEMOREAZA and m[3] == 0)
    if fara_motor and not sigura:
        raise Refuz('MOTOR_BLOCAT_PROBA', 'fisierul fara_motor exista')
    if cere_bifa and not bifa_motor:
        raise Refuz('MOTOR_REGLAJ_DEZACTIVAT', 'reglajul motorului din retea e oprit din setari')
    return m


class StareMotor(object):
    """Ce tine minte receptorul despre motorul unui tuner (9.2)."""

    def __init__(self):
        self.poate_misca = False
        self.fel = None               # 'continua', 'goto', 'pasi'
        self.termen = 0.0
        self.limite_oprite = False
        self.comenzi_motor = False
        self.adrese = set()

    def dupa_trimitere(self, msg, acum):
        """Se cheama dupa ce un mesaj a plecat cu bine spre frontend."""
        m = list(msg)
        if not e_pozitioner(m):
            return
        comanda = m[2]
        self.comenzi_motor = True
        self.adrese.add(m[1])
        if comanda == STOP:
            self.poate_misca = False
            self.fel = None
        elif comanda in (SPRE_EST, SPRE_VEST):
            if len(m) > 3 and m[3] == 0:
                self._porneste('continua', acum + TERMEN_CONTINUA_S, inlocuieste=True)
            else:
                self._porneste('pasi', acum + TERMEN_PASI_S)
        elif comanda in (GOTO, GOTOX):
            self._porneste('goto', acum + TERMEN_GOTO_S)
        elif comanda == LIMITE_OPRITE:
            self.limite_oprite = True
        elif comanda == MEMOREAZA and len(m) > 3 and m[3] == 0:
            self.limite_oprite = False

    def _porneste(self, fel, termen, inlocuieste=False):
        if self.poate_misca and self.fel == 'continua' and fel != 'continua':
            termen = max(termen, self.termen)
            fel = 'continua'
        elif self.poate_misca and not inlocuieste:
            termen = max(termen, self.termen)
        self.poate_misca = True
        self.fel = fel
        self.termen = termen

    def la_termen(self, acum):
        """None, sau 'plafon_60s' daca trebuie trimis STOP acum. Termenele fara STOP doar sterg starea."""
        if not self.poate_misca or acum < self.termen:
            return None
        fel = self.fel
        self.poate_misca = False
        self.fel = None
        return 'plafon_60s' if fel == 'continua' else None

    def dupa_stop(self):
        self.poate_misca = False
        self.fel = None

    def mesaje_stop(self):
        """Adresele la care se trimite STOP: 31 mereu, plus cele folosite in sesiune."""
        adrese = [0x31] + sorted(a for a in self.adrese if a != 0x31)
        return [(0xE0, a, STOP) for a in adrese]
