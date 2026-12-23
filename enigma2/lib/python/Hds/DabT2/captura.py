# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Screen capture with HDSatelit.com banner. Made by hdsatelit.com.

There is no PIL on the receiver, so the banner cannot be drawn over a picture like on a computer (unelte/fa_osd.py). What
is realistic and what we do:
  1. We display the banner as an enigma2 window (skin without images, aspect.osd), then, after 400 ms, we run `grab` without -v and
     without -o: grab merges the video plane with the OSD itself, so the COMPOSED picture comes out directly on the box.
  2. Immediately after, `grab -v` takes the RAW frame (without banner). The raw frame is watched before publication
     (AdSense rule) and, if needed, the banner is recomposed on PC from JSON.
  3. Next to them, a JSON is written with all data (signal, transponder, station, bitrate, capture time in
UTC). `grab` is the usual Enigma2 image capture tool (aio-grab); it runs in eConsoleAppContainer, without
blocking.

Banner rules (same as in fa_osd.py): write HDSatelit.com; location (county) does NOT appear; SNR is not
converted to dB, because the card gives a relative value: “Quality” appears in percent.

Capture is registered only once when both plugins are installed: the coordinator holds the object and
key; the second plugin uses the same one.
"""
import json
import os
import time

from . import buchete, compat, fundal, jurnal, tuner
from .limba import N_, _

TITLU = N_('Receptie realizata de HDSatelit.com in Romania')
KEY_INFO = 358
FLAG_LUNG = 3
ASTEPTARE_OSD_MS = 400
TERMEN_GRAB_S = 20
DOSARE = ('/media/hdd/hdsatelit', '/media/usb/hdsatelit', '/tmp/hdsatelit')

POL_TEXT = {'H': N_('Orizontala'), 'V': N_('Verticala'), 'L': N_('Circulara stanga'), 'R': N_('Circulara dreapta')}
TRANSPORT = {'edi': N_('EDI prin MPE'), 'ts2na': N_('ETI-NA in TS'), 'ts2na12': N_('ETI-NA in TS'),
             'tsniv2ni': N_('ETI-NI in TS'), 't2mi': 'T2-MI'}


def _are(sectiune, nume):
    """Does the config subsection already have `nume`? hasattr is not safe: ConfigSubsection.__getattr__ can throw
    KeyError (not AttributeError) for a missing key, and hasattr from Python 3 catches only AttributeError. Read the
    internal dictionary (content.items); where it does not exist, hasattr with KeyError caught."""
    try:
        return nume in sectiune.content.items
    except (AttributeError, TypeError):
        pass
    try:
        return hasattr(sectiune, nume)
    except KeyError:
        return False


# boot reserve (ms): “none”, then seconds with comma
REZERVE_MS = ('0', '200', '400', '600', '800', '1000')


def variante_rezerva():
    return [(v, _('fara') if v == '0' else '%s s' % ('%g' % (int(v) / 1000.0)).replace('.', ',')) for v in REZERVE_MS]


# DAB+ audio decoding played via board (0.7.4): automatic = board on HiSilicon, software receiver on others
# (Broadcom/Vu+ does not support 960 DAB+ frames); decision made by relay (sunet_software.alege)
SUNET = ('automat', 'placa', 'software')


def variante_sunet():
    return [('automat', _('automat')), ('placa', _('placa')), ('software', _('software'))]


def configureaza():
    """config.plugins.hdscomun, common to both plugins (defined only once)."""
    from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigSelection
    if not _are(config.plugins, 'hdscomun'):
        config.plugins.hdscomun = ConfigSubsection()
        config.plugins.hdscomun.paznic = ConfigYesNo(default=True)
        config.plugins.hdscomun.tasta = ConfigYesNo(default=False)
        config.plugins.hdscomun.dosar = ConfigSelection(default='auto', choices=[
            ('auto', _('automat'))] + [(d, d) for d in DOSARE])
        config.plugins.hdscomun.latime = ConfigSelection(default='1920', choices=[
            ('1920', '1920'), ('1280', '1280')])
    if not _are(config.plugins.hdscomun, 'nedecodabile'):
        # 0.1.3: feeds verified "nu_se_decodeaza" are hidden from lists and bouquets, as long as the setting is on no.
        # Defined separately: an old plugin loaded first already created the subsection without it.
        config.plugins.hdscomun.nedecodabile = ConfigYesNo(default=False)
    if not _are(config.plugins.hdscomun, 'liste_zilnic'):
        # 0.2.2: daily download of lists from stb.hdsatelit.com, only if the user starts it (liste.Zilnic)
        config.plugins.hdscomun.liste_zilnic = ConfigYesNo(default=False)
    if not _are(config.plugins.hdscomun, 'rezerva'):
        # 0.2.2: reserve at the start of a DAB+ or DVB-T2 station played via board, in milliseconds (read by
        # lib/service/servicedvb.cpp, createTsSource -> eHdsFluxHttp::setStartReserve)
        config.plugins.hdscomun.rezerva = ConfigSelection(default='400', choices=variante_rezerva())
    if not _are(config.plugins.hdscomun, 'sunet'):
        # 0.7.4: who decodes DAB+ station audio (relay receives it in feed, and on change via /audio/<setting>)
        config.plugins.hdscomun.sunet = ConfigSelection(default='automat', choices=variante_sunet())
    return config.plugins.hdscomun


def _zecimal(x, cifre=1):
    return ('%.*f' % (cifre, x)).replace('.', ',')


def campuri(date):
    """Collected data -> (list of text fields, signal %, quality %). Pure function, tested on PC."""
    c = []

    def pune(eticheta, valoare):
        if valoare not in (None, '', 'N/A'):
            # on 2.7: translated label is UTF-8 bytes, name from JSON unicode; everything in the same form
            c.append('%s: %s' % (compat.text_nativ(eticheta), compat.text_nativ(valoare)))

    ctx = date.get('context') or {}
    feed = ctx.get('feed') or {}
    tp = ctx.get('transponder') or date.get('transponder') or {}
    releu = ctx.get('releu') or {}
    semnal = ctx.get('semnal') or date.get('semnal') or {}

    pune(_('Post') if ctx.get('tip') == 'dab' else _('Serviciu'), date.get('serviciu'))
    if ctx.get('tip') == 'dab':
        pune(_('Ansamblu'), feed.get('nume'))
        pune('EId', feed.get('ansamblu'))
    elif ctx.get('tip') == 't2':
        pune(_('Multiplex DVB-T2'), feed.get('nume'))
    if tp:
        p = tuner.parametri(tp)
        satelit = tp.get('satelit')
        poz = tuner.text_pozitie(p['orbital_position'])
        pune(_('Satelit'), '%s (%s)' % (satelit, poz) if satelit else poz)
        if p['frequency']:
            pune(_('Frecventa'), '%s MHz' % _zecimal(p['frequency'] / 1000.0, 1 if p['frequency'] % 1000 else 0))
        pol = POL_TEXT.get(str(tp.get('pol', '')).upper()[:1])
        pune(_('Polarizare'), _(pol) if pol else None)
        if p['symbol_rate']:
            pune('SR', '%d kS/s' % (p['symbol_rate'] // 1000))
    if feed:
        t = TRANSPORT.get(feed.get('fel'), feed.get('fel') or '?')
        t = _(t) if feed.get('fel') in TRANSPORT and feed.get('fel') != 't2mi' else t
        if feed.get('pid') is not None:
            t = '%s, PID %s' % (t, feed.get('pid'))
        if ctx.get('tip') == 't2' and feed.get('plp') is not None:
            t = '%s, PLP %s' % (t, feed.get('plp'))
        pune(_('Transport'), t)
    debit = releu.get('debit_kbit') or releu.get('kbit') or releu.get('debit')
    if isinstance(debit, (int, float)) and debit > 0:
        pune(_('Debit masurat'), '%s kbit/s' % _zecimal(debit, 0) if debit < 10000
             else '%s Mbit/s' % _zecimal(debit / 1000.0, 2))
    if semnal.get('ber') is not None:
        pune('BER', semnal.get('ber'))
    pune(_('Moment'), time.strftime('%d.%m.%Y %H:%M UTC', time.gmtime(date.get('moment_utc') or time.time())))
    return c, semnal.get('semnal_la_suta'), semnal.get('calitate_la_suta')


def dosar_capturi(ales='auto'):
    if ales and ales != 'auto':
        candidati = [ales]
    else:
        candidati = list(DOSARE)
    for d in candidati:
        parinte = os.path.dirname(d)
        # /media/hdd can be a link to /run/media/...: ismount on link gives False, so use real path
        if d.startswith('/tmp') or os.path.ismount(os.path.realpath(parinte)):
            try:
                if not os.path.isdir(d):
                    os.makedirs(d)
                if os.access(d, os.W_OK):
                    return d
            except OSError:
                continue
    return '/tmp'


class Captura(object):

    def __init__(self, coord):
        self.coord = coord
        self.sesiune = None
        self.fereastra = None
        self.fundal = fundal.Fundal('captura')
        self._container = None
        self._timer = None
        self._termen = None
        self._conexiuni = []          # capture timer handlers (signal-objects: kept here)
        self._legatura_grab = None    # appClosed handler of the grab container
        self._legatura_tasta = None
        self._pasi = []
        self._date = None
        self._nume = None
        self.in_lucru = False
        self._legat = False

    # ---- long INFO key, only if requested in Settings
    def leaga_tasta(self):
        try:
            cfg = configureaza()
            from enigma import eActionMap
            if cfg.tasta.value and not self._legat:
                eActionMap.getInstance().bindAction('', -0x7FFFFFFF, self._tasta)
                self._legat = True
            elif not cfg.tasta.value and self._legat:
                eActionMap.getInstance().unbindAction('', self._tasta)
                self._legat = False
        except Exception:
            jurnal.eroare('captura', 'legarea tastei')

    def _tasta(self, tasta, steag):
        try:
            if tasta == KEY_INFO and steag == FLAG_LUNG and not self.in_lucru:
                from enigma import eTimer
                self._timer_tasta = eTimer()
                self._legatura_tasta = compat.conecteaza_timer(self._timer_tasta, self.porneste)
                self._timer_tasta.start(0, True)
        except Exception:
            pass
        return 0

    # ---- captura
    def porneste(self, sesiune=None):
        try:
            self._porneste(sesiune)
        except Exception:
            jurnal.eroare('captura', 'pornire')
            self._termina(_('Captura nu a mers. Vezi /tmp/hdsdabt2.log.'))

    def _porneste(self, sesiune):
        if sesiune is not None:
            self.sesiune = sesiune
        if self.in_lucru or self.sesiune is None:
            return
        self.in_lucru = True
        ctrl = self.coord.controlor_activ()
        date = {'moment_utc': int(time.time()), 'serviciu': self._nume_serviciu()}
        url = slot = None
        if ctrl is not None:
            date['context'] = ctrl.context()
            url = ctrl.profil.url_releu('/stare')
            slot = date['context'].pop('frontend_slot', None)
        else:
            date['transponder'] = self._transponder_serviciu()
            date['latime_video'] = latime_serviciu(self.sesiune)
        # in background: relay /status, ioctl on frontend, folder (may wake up disk); nothing from enigma2
        self.fundal.lanseaza(_aduna_in_fundal, lambda ok, r: self._date_venite(date, ctrl, ok, r), url, slot,
                             ctrl is None, configureaza().dosar.value)

    def _date_venite(self, date, ctrl, ok, rez):
        rez = rez if ok and isinstance(rez, dict) else {}
        if ctrl is not None:
            if isinstance(rez.get('releu'), dict):
                date['context']['releu'] = rez['releu']
                ctrl.ultima_stare_releu = rez['releu']
            if rez.get('semnal') is not None:
                date['context']['semnal'] = rez['semnal']
        elif rez.get('semnal') is not None:
            date['semnal'] = rez['semnal']
        self._dosar = rez.get('dosar') or '/tmp'
        self._arata(date)

    def _nume_serviciu(self):
        try:
            s = self.sesiune.nav.getCurrentService()
            info = s and s.info()
            return info.getName() if info else None
        except Exception:
            return None

    def _transponder_serviciu(self):
        from . import scanare
        tp = scanare.transponder_curent(self.sesiune)
        if tp:
            tp.pop('feeduri', None)
            tp.pop('id', None)
        return tp

    @staticmethod
    def _semnal_serviciu():
        """In background: first satellite frontend caught."""
        for f in range(4):
            cale = '/dev/dvb/adapter0/frontend%d' % f
            if os.path.exists(cale) and tuner.e_satelit(cale):
                m = tuner.citeste_semnal(cale)
                if m.get('lock'):
                    return m
        return {}

    def _arata(self, date):
        self._date = date
        lista, semnal, calitate = campuri(date)
        if self.fereastra is None:
            from .ecrane import EcranOsd
            self.fereastra = self.sesiune.instantiateDialog(EcranOsd)
        self.fereastra.seteaza(_(TITLU), lista, semnal, calitate)
        self.fereastra.show()
        cfg = configureaza()
        dosar = getattr(self, '_dosar', None) or '/tmp'
        self._nume = os.path.join(dosar, 'hdsatelit-%s' % time.strftime('%Y%m%d-%H%M%S'))
        latime = cfg.latime.value
        self._pasi = [('grab -j 92 -r %s %s.jpg' % (latime, self._nume), True),
                      ('grab -v -j 92 -r %s %s-brut.jpg' % (latime, self._nume), False)]
        from enigma import eTimer
        compat.deconecteaza_toate(self._conexiuni)
        self._timer = eTimer()
        self._conexiuni.append(compat.conecteaza_timer(self._timer, self._urmatorul_pas))
        self._timer.start(ASTEPTARE_OSD_MS, True)
        self._termen = eTimer()
        self._conexiuni.append(compat.conecteaza_timer(self._termen,
                                                       lambda: self._termina(_('Programul grab nu a raspuns.'))))
        self._termen.start(TERMEN_GRAB_S * 1000, True)

    def _urmatorul_pas(self):
        try:
            if not self._pasi:
                self._scrie_json()
                self._termina(_('Captura salvata: %s') % (self._nume + '.jpg'))
                return
            comanda, cu_osd = self._pasi.pop(0)
            if not cu_osd and self.fereastra is not None:
                self.fereastra.hide()
            from enigma import eConsoleAppContainer
            c = eConsoleAppContainer()
            # handler separate from timers: at the end of a step only the container link is released
            self._legatura_grab = compat.conecteaza(c.appClosed, self._pas_gata)
            self._container = c
            if c.execute(comanda):
                self._termina(_('Programul grab lipseste pe acest receptor.'))
        except Exception:
            jurnal.eroare('captura', 'pas')
            self._termina(_('Captura nu a mers. Vezi /tmp/hdsdabt2.log.'))

    def _pas_gata(self, cod=None):
        self._container = None
        self._legatura_grab = compat.deconecteaza(self._legatura_grab)
        self._urmatorul_pas()

    def _scrie_json(self):
        try:
            date = dict(self._date or {})
            date['camp_text'], date['semnal_la_suta'], date['calitate_la_suta'] = campuri(date)
            date['titlu'] = _(TITLU)
            # image marker is width from service info, not picture: grab may output black on HiSilicon
            latime = (date.get('context') or {}).get('latime_video', date.get('latime_video', -1))
            date['imagine_confirmata'] = isinstance(latime, int) and latime > 0
            if not date['imagine_confirmata']:
                jurnal.noteaza('captura', 'latimea video e %s: cadrul poate fi negru' % latime)
            buchete.scrie_atomic(self._nume + '.json', _json_utf8(date))
        except Exception:
            jurnal.eroare('captura', 'json')

    def _termina(self, mesaj):
        for t in (self._timer, self._termen):
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass
        self._timer = self._termen = None
        compat.deconecteaza_toate(self._conexiuni)
        self._legatura_grab = compat.deconecteaza(self._legatura_grab)
        c, self._container = self._container, None
        if c is not None:
            try:
                if c.running():
                    c.kill()
            except Exception:
                pass
        try:
            if self.fereastra is not None:
                self.fereastra.hide()
        except Exception:
            pass
        self._pasi = []
        was = self.in_lucru
        self.in_lucru = False
        if was:
            jurnal.noteaza('captura', mesaj)
            try:
                from Tools.Notifications import AddPopup
                from Screens.MessageBox import MessageBox
                AddPopup(mesaj, MessageBox.TYPE_INFO, 6, 'hdscaptura')
            except Exception:
                pass


def _json_utf8(date):
    """dict -> JSON bytes in UTF-8, on Python 3 and 2.7. On 2.7 translated texts come as UTF-8 bytes and
    json.dumps(ensure_ascii=False) cannot mix them with unicode; then JSON comes out with \\u (still valid)."""
    try:
        text = json.dumps(date, ensure_ascii=False, indent=1, default=str)
        return text if isinstance(text, bytes) else text.encode('utf-8')
    except UnicodeError:
        text = json.dumps(date, indent=1, default=str)
        return text if isinstance(text, bytes) else text.encode('ascii')


def _aduna_in_fundal(url, slot, fara_controlor, dosar_ales):
    """Capture background thread: network, ioctl, and disk reads. -> dict. Does not touch enigma2."""
    rez = {}
    if url:
        try:
            # no connection kept: capture may belong to the other plugin, and its reserve is not closed by anyone
            rez['releu'] = fundal.cere_json(url, tine=False)
        except Exception as e:
            rez['releu_eroare'] = '%s' % e
    try:
        if slot is not None:
            rez['semnal'] = tuner.citeste_semnal(tuner.cale_frontend(slot))
        elif fara_controlor:
            rez['semnal'] = Captura._semnal_serviciu()
    except Exception:
        pass
    rez['dosar'] = dosar_capturi(dosar_ales)
    return rez


def obtine(coord):
    """The process's unique capture object (held by coordinator)."""
    if coord.captura is None:
        coord.captura = Captura(coord)
    return coord.captura


def latime_serviciu(sesiune):
    """Video width of current service (image marker), -1 if unknown."""
    try:
        from enigma import iServiceInformation
        s = sesiune.nav.getCurrentService()
        info = s and s.info()
        return int(info.getInfo(iServiceInformation.sVideoWidth)) if info else -1
    except Exception:
        return -1


def video_asteptat(sesiune):
    """True if current service should have an image (has video PID)."""
    try:
        from enigma import iServiceInformation
        s = sesiune.nav.getCurrentService()
        info = s and s.info()
        return bool(info) and int(info.getInfo(iServiceInformation.sVideoPID)) > 0
    except Exception:
        return False
