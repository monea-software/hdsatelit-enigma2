# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerMaiMultiSateliti.py: 3 type of satellite scan, "Multiple satellites".

It is the multisatellite mechanism from Screens/ScanSetup.py (a checkmark on each antenna satellite, then
all their transponders from satellites.xml, with optional network scan), turned off there by permiteMultisat = False. The screen
here turns it on, without any line written in ScanSetup.py:
  - permiteMultisat = True and type set directly to multisatellite: "Single transponder" or "One satellite" no
    longer appear, which have their types in the Satelit list;
  - In the "Tuner" row, only satellite tuners remain (otherwise choosing the cable or terrestrial tuner would
    have transformed the screen into a second path to the cable scan);
  - "all checked" and the list of checkmarks come from ScanerSatelit.sateliti_de_bifat (Gpiupiu, forum 801 #2502): with the DiSEqC
    1.2 motor with saved positions (or USALS on satellite) the list has only the positions set in Tuner settings and is offered; with
    the motor everywhere satellites.xml (206) it is offered only with the antenna location established: the list has satellites above
    the horizon, and "all checked" checks only those that already have channels in the list (ScanerSatelit.sateliti_si_bife, DSP
    decision 14.11 20:49; createSetup from here sets the checkmarks, ScanSetup would check them all); without location it is not offered
    (a start would move the antenna even to positions it doesn't see). Hidden satellites leave the list through Satexists,
    the only place where ScanSetup calls it (checkmarks loop from createSetup);
  - Does not start towards a satellite to which the antenna does not rotate (USALS motor with location not established or
    satellite below the horizon, ScanerSatelit.refuz_pozitii): window says why, and at location not established OK opens location
    selection (assistance 289712: otherwise a scan of 1 h 40 min only with "no signal");
  - With motor, scan goes row by row: one pass per satellite (ScanerSatelit.treceri_pe_satelit), so the antenna
    finishes one satellite before rotating to the next;
  - Before starting, each transponder passes through motiv_refuz (Screens/ScanerSatelit.py), the same gate as for
    other types: getInitialTransponderList from ScanSetup filters nothing, and a DVB-S2 with FEC Auto or a rate
    below the driver limit ("symbol rate 990000 out of range" in dmesg) would have been silently discarded by the
    kernel;
  - Keys have the same names as in other scanners ("Back", "Scan now"), set after ScanSetup.__init__.
"""
from Screens.ScanSetup import ScanSetup
from Screens.MessageBox import MessageBox
from Screens.ScanerSatelit import motiv_refuz, sateliti_si_bife, roteste, treceri_pe_satelit, refuz_pozitii, _citeste_config, _scrie_config, _da
from Components.config import ConfigSelection
from Components.NimManager import nimmanager

# Fields of eDVBFrontendParametersSatellite that motiv_refuz reads.
CAMPURI_TP = ('frequency', 'symbol_rate', 'polarisation', 'fec', 'inversion', 'orbital_position', 'system',
              'modulation', 'rolloff', 'pilot')


# Stream of a multistream transponder, with default structure values (no filter, Gold 0): motiv_refuz also verifies that the stream
# is DVB-S2 and the PLS code is within its limits.
CAMPURI_FLUX = (('is_id', -1), ('pls_mode', 1), ('pls_code', 0))


def din_parametri(parm):
    """eDVBFrontendParametersSatellite -> dict with the same names (what motiv_refuz receives), including the stream."""
    rez = dict((c, getattr(parm, c, 0)) for c in CAMPURI_TP)
    rez.update((c, getattr(parm, c, implicit)) for c, implicit in CAMPURI_FLUX)
    return rez


def filtreaza(tlist):
    """(good, skipped): skipped = [(parameters, reason)], those that the kernel would not receive."""
    bune, sarite = [], []
    for parm in tlist:
        motiv = motiv_refuz(din_parametri(parm))
        if motiv:
            sarite.append((parm, motiv))
        else:
            bune.append(parm)
    return bune, sarite


def tunere_satelit():
    """[(slot as text, description)]: usable satellite tuners, following the same rules as ScanSetup.createConfig (without
    those set to "nothing", without advanced ones without satellites, without those linked to a tuner of the same type).
    0.7.7 (SCN): rules are in ScanerSatelit.sloturi_satelit, so the "Tuner" row on the web page has the same tuners."""
    from Screens.ScanerSatelit import sloturi_satelit, tunere_alegere
    return tunere_alegere(nimmanager, sloturi_satelit(nimmanager))


def are_motor(slot):
    try:
        return bool(nimmanager.getRotorSatListForNim(int(slot)))
    except Exception:
        return False


class ScanerMaiMultiSateliti(ScanSetup):
    permiteMultisat = True
    hdsFel = 'satelit/mai_multi'    # Scan type in /api/scan-latest (ScanSetup.startScan puts it in the list).

    def __init__(self, session):
        ScanSetup.__init__(self, session)
        # Without its own screen in the skin: takes that of ScanSetup (same pattern as DefaultSatLists).
        self.skinName = ['ScanerMaiMultiSateliti', 'ScanSetup']
        self.setTitle(_('Mai mulți sateliți'))
        for tasta, text in (('key_red', _('Înapoi')), ('key_green', _('Caută acum'))):
            try:
                self[tasta].setText(text)
            except (KeyError, AttributeError):
                pass
        try:
            if self.scan_nims.value == '':
                from Screens.ScanerSatelit import avertizare_model_satelit
                text = avertizare_model_satelit(nimmanager) or _(
                    'Niciun tuner de satelit configurat. Configurează antena în „Setări tuner”.')
            elif self._roteste(self.scan_nims.value):
                text = _('Bifează sateliții de căutat cu stânga sau dreapta, apoi apasă OK. Antena se rotește pe '
                         'rând spre fiecare satelit bifat.')
                pozitii, bife = self._de_bifat(self.scan_nims.value)
                if bife and len(bife) < len(pozitii):
                    text += ' ' + _('Bifați din oficiu: numai sateliții care au deja canale în listă (%d din %d); '
                                    'pe ceilalți îi poți bifa tu.') % (len(bife), len(pozitii))
            else:
                text = _('Bifează sateliții de căutat cu stânga sau dreapta, apoi apasă OK.')
            self['introduction'].setText(text)
        except Exception:
            pass

    @staticmethod
    def _roteste(slot):
        try:
            return roteste(nimmanager, int(slot))
        except (ValueError, TypeError):
            return False

    def _de_bifat(self, slot):
        """(positions in the checkmark list, positions checked by "all checked") for the slot tuner, remembered while the
        screen stays open; second set empty = "all checked" is not offered."""
        slot = str(slot)
        if slot not in self._bife:
            sateliti, bife = sateliti_si_bife(nimmanager, int(slot))
            self._bife[slot] = (set(p for p, _n in sateliti), set(bife))
        return self._bife[slot]

    def createSetup(self):
        """ScanSetup.createSetup checks each satellite in the list at "all checked"; here only those from sateliti_si_bife remain
        checked (for USALS motor everywhere: those that already have channels), the others remain to be checked by the user."""
        # ScanSetup remakes rows and always sets NIT to Yes on multisatellite.
        # We retain the choice even when changing the tuner or checkmark type.
        retea = self.scan_networkScan.value
        ScanSetup.createSetup(self)
        self.scan_networkScan.value = retea
        for i, rand in enumerate(self.list):
            if rand[1] is self.scan_networkScan:
                self.list[i] = (_('Căutare în rețea'),) + tuple(rand[1:])
        self['config'].list = self.list
        self['config'].l.setList(self.list)
        try:
            if not self.scan_type.value.endswith('_yes'):
                return
            _pozitii, bife = self._de_bifat(self.scan_nims.value)
        except (AttributeError, ValueError, TypeError):
            return
        schimbat = False
        for pozitie, bifa in getattr(self, 'multiscanlist', []):
            da = pozitie in bife
            if bool(bifa.value) != da:
                bifa.value = da
                schimbat = True
        if schimbat:
            try:
                self['config'].l.setList(self.list)
            except (KeyError, AttributeError, TypeError):
                pass

    def Satexists(self, tlist, pos):
        """ScanSetup.createSetup puts a satellite in the checkmark list only when Satexists gives 0: here positions that
        sateliti_de_bifat does not give are also hidden (below horizon, stopped by location not established)."""
        if ScanSetup.Satexists(self, tlist, pos):
            return 1
        try:
            pozitii, _permis = self._de_bifat(self.scan_nims.value)
        except (ValueError, TypeError):
            return 0
        return 0 if pos in pozitii else 1

    def createConfig(self, frontendData):
        self._bife = {}     # Before ScanSetup.createConfig: Satexists uses it whenever it is called.
        rez = ScanSetup.createConfig(self, frontendData)
        self.scan_networkScan.value = _da(_citeste_config().get('retea_satelit', '1'))
        tunere = tunere_satelit()
        self.scan_nims = ConfigSelection(choices=tunere)
        alegeri = [('multisat', _('Bifez eu sateliții'))]
        # "all checked" only when possible on each tuner (the choice is a single one for the screen).
        if tunere and all(self._de_bifat(slot)[1] for slot, _d in tunere):
            if any(self._roteste(slot) for slot, _d in tunere):
                alegeri.append(('multisat_yes', _('Toți sateliții motorului, bifați, pe rând')))
            else:
                alegeri.append(('multisat_yes', _('Toți sateliții antenei, bifați')))
        self.scan_type = ConfigSelection(default='multisat', choices=alegeri)
        return rez

    def startScan(self, tlist, flags, feid):
        if not tlist:
            self.session.open(MessageBox, _('Nu e bifat niciun satelit. Bifează cu stânga sau dreapta sateliții de '
                                            'căutat, apoi apasă OK.'), MessageBox.TYPE_ERROR)
            return
        pozitie, refuz = refuz_pozitii(getattr(parm, 'orbital_position', None) for parm in tlist)
        if refuz:
            self._refuza(refuz)
            return
        bune, sarite = filtreaza(tlist)
        if not bune:
            text = _('Sateliții bifați au %d transpondere în lista receptorului, dar niciunul cu parametri pe care '
                     'tunerul îi primește (%s).') % (len(tlist), sarite[0][1])
            self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)
            return
        config = _citeste_config()
        config['retea_satelit'] = '1' if self.scan_networkScan.value else '0'
        _scrie_config(config)
        if self._roteste(feid):
            lista = treceri_pe_satelit(bune, feid, flags, self.hdsFel)
            if len(lista) > 1:
                print('[ScanerMaiMultiSateliti] cu motor: %d treceri, cate una pe satelit' % len(lista))
                self._porneste_treceri(lista, sarite)
                return
        self._noteaza_sarite(sarite)
        ScanSetup.startScan(self, bune, flags, feid)

    def _refuza(self, text):
        """Reason window; if antenna location is not set, OK opens location selection directly (1f rule)."""
        try:
            from Components import HdsLocul
            fara_loc = not HdsLocul.stabilit()
        except Exception:
            fara_loc = False
        if fara_loc:
            self.session.openWithCallback(self._alegeLocul, MessageBox, text, MessageBox.TYPE_INFO)
        else:
            self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)

    def _alegeLocul(self, rezultat=True):
        if rezultat is False:
            return      # EXIT on window: user does not want location selection now
        try:
            from Screens.HdsLocul import deschide
            deschide(self.session, self._locAles)
        except Exception as e:
            print('[ScanerMaiMultiSateliti] alegerea locului: %s' % e)

    def _locAles(self, schimbat):
        if schimbat:
            # checkbox list depends on location (horizon, USALS satellites off): recalculating
            self._bife = {}
            self.createSetup()

    def _porneste_treceri(self, lista, sarite):
        """Like ScanSetup.startScan, with the pass list already prepared."""
        self._noteaza_sarite(sarite)
        from Screens.ServiceScan import ServiceScan
        if self.finished_cb:
            self.session.openWithCallback(self.finished_cb, ServiceScan, lista)
        else:
            self.session.open(ServiceScan, lista)

    @staticmethod
    def _noteaza_sarite(sarite):
        if sarite:
            # the reason is a translated text (with ș, ț); ascii() writes it with codes, so the log line cannot stop the
            # search from starting on a non-UTF-8 console (UnicodeEncodeError)
            print('[ScanerMaiMultiSateliti] sarite %d transpondere pe care nucleul nu le primeste, primul: %s'
                  % (len(sarite), ascii(sarite[0][1])))
