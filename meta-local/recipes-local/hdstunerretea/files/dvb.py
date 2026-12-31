# -*- coding: utf-8 -*-
"""API-ul Linux DVB pentru pluginul HdsTunerRetea: numerele ioctl, structurile si nucleul real.

Facut de Monea Software pentru HD Satelit. Contractul: CONTRACT-TUNER.md, sectiunile 8 si 10.

Numerele ioctl nu se scriu de mana: se calculeaza dupa arhitectura (ARM, AArch64 si x86 au 2 biti de sens;
MIPS si PowerPC au 3) si dupa marimea structurilor pe cutia pe care ruleaza (pointer de 4 sau 8 octeti).
Doua numere sunt dovedite pe Viper 4K V20 (ARM): FE_READ_STATUS = 0x80046F45, FE_GET_INFO = 0x80A86F3D.

Tot ce atinge sistemul (open, ioctl, read, select) sta in `NucleuReal`. Probele de pe PC folosesc un nucleu
fals cu aceleasi metode. Modulul se importa si pe Windows (fcntl se importa doar in metode).
"""
from __future__ import absolute_import, division

import array
import errno
import os
import struct

O_NONBLOCK = getattr(os, 'O_NONBLOCK', 0o4000)
O_CLOEXEC = getattr(os, 'O_CLOEXEC', 0o2000000)
O_RDONLY = getattr(os, 'O_RDONLY', 0)
O_RDWR = getattr(os, 'O_RDWR', 2)


# ---------------------------------------------------------------- codarea numerelor ioctl
def arhitectura():
    try:
        return os.uname()[4].lower()
    except Exception:
        return ''


class Codare(object):
    """Bitii numerelor ioctl pentru o arhitectura."""

    def __init__(self, masina=None):
        m = arhitectura() if masina is None else masina.lower()
        if m.startswith('mips') or m.startswith('ppc') or m.startswith('powerpc') or m.startswith('sparc'):
            self.biti_marime, self.nimic, self.citire, self.scriere = 13, 1, 2, 4
        else:
            self.biti_marime, self.nimic, self.citire, self.scriere = 14, 0, 2, 1
        self.pozitie_sens = 16 + self.biti_marime

    def ioc(self, sens, tip, nr, marime):
        return ((sens << self.pozitie_sens) | ((marime & ((1 << self.biti_marime) - 1)) << 16) |
                (ord(tip) << 8) | nr) & 0xFFFFFFFF

    def IO(self, tip, nr):
        return self.ioc(self.nimic, tip, nr, 0)

    def IOR(self, tip, nr, marime):
        return self.ioc(self.citire, tip, nr, marime)

    def IOW(self, tip, nr, marime):
        return self.ioc(self.scriere, tip, nr, marime)


# ---------------------------------------------------------------- structuri
FE_INFO = struct.Struct('=128sIIIIIIIIII')        # struct dvb_frontend_info, 168 octeti
DISEQC_MASTER = struct.Struct('@6sB')              # struct dvb_diseqc_master_cmd, 7
DISEQC_REPLY = struct.Struct('@4sBi')              # struct dvb_diseqc_slave_reply, 12
SCT_FILTER = struct.Struct('@H16s16s16sII')        # struct dmx_sct_filter_params, 60
PES_FILTER = struct.Struct('@HiiiI')               # struct dmx_pes_filter_params, 20
U16 = struct.Struct('@H')
U32 = struct.Struct('@I')

DMX_IN_FRONTEND = 0
DMX_OUT_DECODER, DMX_OUT_TAP, DMX_OUT_TS_TAP, DMX_OUT_TSDEMUX_TAP = 0, 1, 2, 3
DMX_PES_OTHER = 20
DMX_CHECK_CRC, DMX_ONESHOT, DMX_IMMEDIATE_START = 1, 2, 4

CAMPURI_FE_INFO = ('type', 'frequency_min', 'frequency_max', 'frequency_stepsize', 'frequency_tolerance',
                   'symbol_rate_min', 'symbol_rate_max', 'symbol_rate_tolerance', 'notifier_delay', 'caps')


class Structuri(object):
    """Marimile care depind de pointer: dtv_property (packed) si dtv_properties (aliniat)."""

    def __init__(self, pointer=None):
        self.pointer = struct.calcsize('P') if pointer is None else pointer
        # struct dtv_property: cmd, reserved[3], union u, result. Uniunea: cel mai mare membru e `buffer`
        # (data[32], len, reserved1[3], void *reserved2) aliniat natural: 52 pe 32 de biti, 56 pe 64.
        self.uniune = 32 + 4 + 12 + self.pointer
        if self.pointer == 8:
            self.uniune = (self.uniune + 7) // 8 * 8
        self.dtv_property = 16 + self.uniune + 4       # 72 sau 76
        if pointer is None:
            self.dtv_properties = struct.Struct('@IP')
        else:
            self.dtv_properties = struct.Struct('=IxxxxQ' if self.pointer == 8 else '=II')
        self.marime_properties = self.dtv_properties.size  # 8 sau 16


class Numere(object):
    """Toate numerele ioctl pentru o arhitectura si o marime de pointer."""

    def __init__(self, masina=None, pointer=None):
        c = Codare(masina)
        s = Structuri(pointer)
        self.structuri = s
        o = 'o'
        self.FE_GET_INFO = c.IOR(o, 61, FE_INFO.size)
        self.FE_DISEQC_RESET_OVERLOAD = c.IO(o, 62)
        self.FE_DISEQC_SEND_MASTER_CMD = c.IOW(o, 63, DISEQC_MASTER.size)
        self.FE_DISEQC_RECV_SLAVE_REPLY = c.IOR(o, 64, DISEQC_REPLY.size)
        self.FE_DISEQC_SEND_BURST = c.IO(o, 65)
        self.FE_SET_TONE = c.IO(o, 66)
        self.FE_SET_VOLTAGE = c.IO(o, 67)
        self.FE_ENABLE_HIGH_LNB_VOLTAGE = c.IO(o, 68)
        self.FE_READ_STATUS = c.IOR(o, 69, 4)
        self.FE_READ_BER = c.IOR(o, 70, 4)
        self.FE_READ_SIGNAL_STRENGTH = c.IOR(o, 71, 2)
        self.FE_READ_SNR = c.IOR(o, 72, 2)
        self.FE_READ_UNCORRECTED_BLOCKS = c.IOR(o, 73, 4)
        self.FE_SET_FRONTEND_TUNE_MODE = c.IO(o, 81)
        self.FE_SET_PROPERTY = c.IOW(o, 82, s.marime_properties)
        self.FE_GET_PROPERTY = c.IOR(o, 83, s.marime_properties)
        self.DMX_START = c.IO(o, 41)
        self.DMX_STOP = c.IO(o, 42)
        self.DMX_SET_FILTER = c.IOW(o, 43, SCT_FILTER.size)
        self.DMX_SET_PES_FILTER = c.IOW(o, 44, PES_FILTER.size)
        self.DMX_SET_BUFFER_SIZE = c.IO(o, 45)
        self.DMX_ADD_PID = c.IOW(o, 51, 2)
        self.DMX_REMOVE_PID = c.IOW(o, 52, 2)


# ---------------------------------------------------------------- impachetarea proprietatilor (functii pure)
def impacheteaza_proprietati(structuri, perechi):
    """perechi = [(cmd, data), ...] -> octetii vectorului de dtv_property (ordinea octetilor a cutiei)."""
    s = structuri
    iesire = bytearray(s.dtv_property * len(perechi))
    for i, (cmd, data) in enumerate(perechi):
        struct.pack_into('=I', iesire, i * s.dtv_property, cmd & 0xFFFFFFFF)
        struct.pack_into('=I', iesire, i * s.dtv_property + 16, data & 0xFFFFFFFF)
    return bytes(iesire)


def despacheteaza_proprietati(structuri, octeti, cmds, prop_statistici, prop_buffer):
    """Citeste vectorul intors de FE_GET_PROPERTY. Intoarce lista de dict-uri ca in contract (8.1)."""
    s = structuri
    octeti = bytes(octeti)
    rez = []
    for i, cmd in enumerate(cmds):
        baza = i * s.dtv_property
        rezultat = struct.unpack_from('=i', octeti, baza + 16 + s.uniune)[0]
        el = {'cmd': cmd, 'result': rezultat}
        if cmd in prop_statistici:
            n = min(struct.unpack_from('=B', octeti, baza + 16)[0], 4)
            stats = []
            for k in range(n):
                scale, valoare = struct.unpack_from('=Bq', octeti, baza + 17 + 9 * k)
                stats.append([scale, valoare])
            el['stats'] = stats
        elif cmd in prop_buffer:
            lungime = min(struct.unpack_from('=I', octeti, baza + 16 + 32)[0], 32)
            el['buffer'] = list(bytearray(octeti[baza + 16:baza + 16 + lungime]))
        else:
            el['data'] = struct.unpack_from('=I', octeti, baza + 16)[0]
        rez.append(el)
    return rez


def rezultate_proprietati(structuri, octeti, n):
    s = structuri
    return [struct.unpack_from('=i', bytes(octeti), i * s.dtv_property + 16 + s.uniune)[0] for i in range(n)]


def fe_info_din_octeti(octeti):
    valori = FE_INFO.unpack(bytes(octeti)[:FE_INFO.size])
    nume = valori[0].split(b'\0', 1)[0]
    try:
        nume = nume.decode('utf-8')
    except Exception:
        nume = nume.decode('latin-1')
    rez = {'name': nume}
    for k, v in zip(CAMPURI_FE_INFO, valori[1:]):
        rez[k] = v
    return rez


def filtru_sectiuni(pid, flags=DMX_IMMEDIATE_START, timeout=0):
    zero = b'\0' * 16
    return SCT_FILTER.pack(pid & 0x1FFF, zero, zero, zero, timeout, flags)


def pid_nucleu(pid):
    """8192 (0x2000) inseamna tot transponderul la driverele care il suporta: nu se taie la 13 biti."""
    return 0x2000 if pid == 0x2000 else pid & 0x1FFF


def filtru_pes(pid, iesire, flags=0):
    return PES_FILTER.pack(pid_nucleu(pid), DMX_IN_FRONTEND, iesire, DMX_PES_OTHER, flags)


def octeti_array(a):
    return a.tobytes() if hasattr(a, 'tobytes') else a.tostring()


# ---------------------------------------------------------------- erori
class EroareNucleu(Exception):
    def __init__(self, err, text=''):
        Exception.__init__(self, '%s %s' % (err, text))
        self.errno = err
        self.text = text or os.strerror(err) if err else text


def errno_din(exc):
    return getattr(exc, 'errno', None) or errno.EIO


# ---------------------------------------------------------------- nucleul real
class NucleuReal(object):
    """Operatiile pe dispozitivele DVB. Toate arunca EroareNucleu la eroare."""

    def __init__(self):
        self.nr = Numere()
        self.s = self.nr.structuri

    # -- fisiere
    def deschide(self, cale, scriere=False, neblocant=True):
        flags = (O_RDWR if scriere else O_RDONLY) | O_CLOEXEC
        if neblocant:
            flags |= O_NONBLOCK
        try:
            return os.open(cale, flags)
        except (OSError, IOError) as e:
            raise EroareNucleu(errno_din(e), 'open %s' % cale)

    def inchide(self, fd):
        try:
            os.close(fd)
        except (OSError, IOError):
            pass

    def exista(self, cale):
        return os.path.exists(cale)

    def citeste_fisier(self, cale, maxim=65536):
        try:
            with open(cale, 'rb') as f:
                return f.read(maxim)
        except (OSError, IOError):
            return None

    def _ioctl(self, fd, cerere, arg, muta=False):
        import fcntl
        try:
            if muta:
                return fcntl.ioctl(fd, cerere, arg, True)
            return fcntl.ioctl(fd, cerere, arg)
        except (OSError, IOError) as e:
            raise EroareNucleu(errno_din(e), 'ioctl %08x' % cerere)

    # -- frontend
    def fe_info(self, fd):
        return fe_info_din_octeti(self._ioctl(fd, self.nr.FE_GET_INFO, b'\0' * FE_INFO.size))

    def fe_citeste(self, fd, nume):
        """nume: FE_READ_STATUS, FE_READ_BER, FE_READ_SNR, FE_READ_SIGNAL_STRENGTH, FE_READ_UNCORRECTED_BLOCKS."""
        cerere = getattr(self.nr, nume)
        fmt = U16 if nume in ('FE_READ_SNR', 'FE_READ_SIGNAL_STRENGTH') else U32
        return fmt.unpack(self._ioctl(fd, cerere, b'\0' * fmt.size))[0]

    def fe_int(self, fd, nume, valoare):
        """Ioctl-urile _IO cu argument intreg: FE_SET_TONE, FE_SET_VOLTAGE, FE_ENABLE_HIGH_LNB_VOLTAGE,
        FE_DISEQC_SEND_BURST, FE_SET_FRONTEND_TUNE_MODE, FE_DISEQC_RESET_OVERLOAD."""
        self._ioctl(fd, getattr(self.nr, nume), int(valoare))

    def fe_diseqc(self, fd, mesaj):
        mesaj = bytes(bytearray(mesaj))
        self._ioctl(fd, self.nr.FE_DISEQC_SEND_MASTER_CMD, DISEQC_MASTER.pack(mesaj.ljust(6, b'\0'), len(mesaj)))

    def fe_diseqc_raspuns(self, fd, timeout_ms):
        buf = array.array('B', DISEQC_REPLY.pack(b'\0' * 4, 0, int(timeout_ms)))
        self._ioctl(fd, self.nr.FE_DISEQC_RECV_SLAVE_REPLY, buf, True)
        msg, lungime, _t = DISEQC_REPLY.unpack(octeti_array(buf))
        return list(bytearray(msg[:min(lungime, 4)]))

    def _proprietati(self, fd, cerere, vector_octeti, n):
        vector = array.array('B', vector_octeti)
        adresa = vector.buffer_info()[0]
        antet = array.array('B', self.s.dtv_properties.pack(n, adresa))
        self._ioctl(fd, cerere, antet, True)
        return octeti_array(vector)

    def fe_get_property(self, fd, cmds, prop_statistici, prop_buffer):
        brut = impacheteaza_proprietati(self.s, [(c, 0) for c in cmds])
        dupa = self._proprietati(fd, self.nr.FE_GET_PROPERTY, brut, len(cmds))
        return despacheteaza_proprietati(self.s, dupa, cmds, prop_statistici, prop_buffer)

    def fe_set_property(self, fd, perechi):
        brut = impacheteaza_proprietati(self.s, perechi)
        dupa = self._proprietati(fd, self.nr.FE_SET_PROPERTY, brut, len(perechi))
        return rezultate_proprietati(self.s, dupa, len(perechi))

    # -- demux
    def dmx_buffer(self, fd, marime):
        self._ioctl(fd, self.nr.DMX_SET_BUFFER_SIZE, int(marime))

    def dmx_sectiuni(self, fd, pid):
        self._ioctl(fd, self.nr.DMX_SET_FILTER, filtru_sectiuni(pid))

    def dmx_pes(self, fd, pid, iesire):
        self._ioctl(fd, self.nr.DMX_SET_PES_FILTER, filtru_pes(pid, iesire))

    def dmx_start(self, fd):
        self._ioctl(fd, self.nr.DMX_START, 0)

    def dmx_stop(self, fd):
        self._ioctl(fd, self.nr.DMX_STOP, 0)

    def dmx_adauga_pid(self, fd, pid):
        self._ioctl(fd, self.nr.DMX_ADD_PID, U16.pack(pid_nucleu(pid)))

    def dmx_scoate_pid(self, fd, pid):
        self._ioctl(fd, self.nr.DMX_REMOVE_PID, U16.pack(pid_nucleu(pid)))

    # -- citire
    def citeste(self, fd, n):
        """Octeti, sau None daca nu e nimic acum (EAGAIN). EOVERFLOW -> EroareNucleu(EOVERFLOW)."""
        try:
            return os.read(fd, n)
        except (OSError, IOError) as e:
            if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
                return None
            raise EroareNucleu(errno_din(e), 'read')

    def asteapta(self, fds, timeout_s):
        """fd-urile gata de citit, dupa cel mult timeout_s."""
        if not fds:
            import time
            time.sleep(timeout_s)
            return []
        import select
        try:
            gata, _s, _e = select.select(list(fds), [], [], timeout_s)
            return gata
        except (OSError, IOError, select.error, ValueError):
            return []
