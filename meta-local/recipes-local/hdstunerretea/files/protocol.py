# -*- coding: utf-8 -*-
"""Protocolul HDS-TR, versiunea 1: tunerul receptorului prin retea.

Facut de Monea Software pentru HD Satelit. Contractul: CONTRACT-TUNER.md.

Modul comun pentru receptor si PC. Doar biblioteca standard, merge pe Python 2.7 si 3.x.
Nu importa nimic din enigma2. Aici sunt: cadrele, JSON-ul, cheile (imperechere, autentificare, MAC),
codurile de eroare, numele operatiilor si listele de proprietati DVB permise.
"""
from __future__ import absolute_import, division

import binascii
import hashlib
import hmac
import json
import os
import struct

VERSIUNE_PLUGIN = '0.1.5'
PROTO_MIN = 1
PROTO_MAX = 1
PORT = 39715

# ---------------------------------------------------------------- cadrul
MAGIC = b'HT'
ANTET = struct.Struct('>2sBBBBHII')       # magic, versiune, tip, canal, steaguri, rezervat, secventa, lungime
LUNGIME_ANTET = ANTET.size                # 16
LUNGIME_MAC = 16
STEAG_MAC = 0x01
CANAL_FARA = 0xFF
MAX_CONTROL = 262144
MAX_DATE = 1048576
PACHETE_PE_CADRU_TS = 348                 # 65 424 de octeti

DIRECTIE_PC = b'C'                        # de la PC la receptor
DIRECTIE_RECEPTOR = b'R'                  # de la receptor la PC

SALUT = 0x01
SALUT_RASPUNS = 0x02
IMPERECHERE_START = 0x03
IMPERECHERE_PIN = 0x04
IMPERECHERE_DOVADA = 0x05
IMPERECHERE_OK = 0x06
AUTENTIFICARE = 0x07
AUTENTIFICARE_OK = 0x08
VIATA = 0x09
LA_REVEDERE = 0x0A
CERERE = 0x10
RASPUNS = 0x11
ANUNT = 0x12
EROARE = 0x13
DATE_SALUT = 0x20
DATE_SALUT_OK = 0x21
TS = 0x22
SECTIUNE = 0x23
DATE_STARE = 0x24

NUME_TIP = {
    SALUT: 'SALUT', SALUT_RASPUNS: 'SALUT_RASPUNS', IMPERECHERE_START: 'IMPERECHERE_START',
    IMPERECHERE_PIN: 'IMPERECHERE_PIN', IMPERECHERE_DOVADA: 'IMPERECHERE_DOVADA', IMPERECHERE_OK: 'IMPERECHERE_OK',
    AUTENTIFICARE: 'AUTENTIFICARE', AUTENTIFICARE_OK: 'AUTENTIFICARE_OK', VIATA: 'VIATA',
    LA_REVEDERE: 'LA_REVEDERE', CERERE: 'CERERE', RASPUNS: 'RASPUNS', ANUNT: 'ANUNT', EROARE: 'EROARE',
    DATE_SALUT: 'DATE_SALUT', DATE_SALUT_OK: 'DATE_SALUT_OK', TS: 'TS', SECTIUNE: 'SECTIUNE',
    DATE_STARE: 'DATE_STARE',
}
TIPURI_BINARE = (TS, SECTIUNE)
TIPURI_DATE = (DATE_SALUT, DATE_SALUT_OK, TS, SECTIUNE, DATE_STARE)
TIPURI_INAINTE_DE_AUTENTIFICARE = (SALUT, IMPERECHERE_START, IMPERECHERE_DOVADA, AUTENTIFICARE, VIATA, LA_REVEDERE)

# ---------------------------------------------------------------- timpi (secunde)
VIATA_S = 1.0
VIATA_DATE_S = 2.0
TACERE_MOTOR_S = 3.0
TACERE_INCHIDE_S = 15.0
PC_LEGATURA_CAZUTA_S = 5.0
SALUT_TERMEN_S = 10.0
AUTENTIFICARE_TERMEN_S = 15.0
IMPERECHERE_TERMEN_S = 150.0
PIN_VALABIL_S = 120
PIN_INCERCARI = 3
PIN_PAUZA_S = 30
IMPERECHERI_PE_ORA = 10
DATE_FARA_CITIRE_S = 15.0
PLAFON_MISCARE_CONTINUA_S = 60.0
TERMEN_GOTO_S = 120.0
TERMEN_PASI_S = 10.0
INREGISTRARE_AVERTISMENT_S = 600
INREGISTRARE_ELIBERARE_S = 120

# ---------------------------------------------------------------- limite
MAX_CONEXIUNI = 4
MAX_NEAUTENTIFICATE = 2
MAX_CLIENTI = 16
MAX_PROPRIETATI = 16
MAX_PASI_SEC = 32
MAX_ASTEPTARE_PAS_MS = 1000
MAX_ASTEPTARE_SEC_MS = 5000
LIMITA_TS_PIDURI = 64
LIMITA_SECTIUNI = 16
COADA_TS_OCTETI = 2 * 1024 * 1024
COADA_SECTIUNI_OCTETI = 512 * 1024
BUFFER_DEMUX_TS = 1024 * 1024             # niciodata peste 1 MB (decodorul video al receptorului ramane fara memorie)
BUFFER_DEMUX_SECTIUNI = 256 * 1024

# ---------------------------------------------------------------- erori
ERORI = {
    1: 'PROTOCOL_NECUNOSCUT', 2: 'CADRU_INVALID', 3: 'NEAUTENTIFICAT', 4: 'AUTENTIFICARE_ESUATA',
    5: 'IMPERECHERE_NECESARA', 6: 'PIN_GRESIT', 7: 'PIN_EXPIRAT', 8: 'PREA_MULTE_INCERCARI',
    9: 'CLIENT_NEPERMIS', 10: 'SERVER_OCUPAT', 11: 'IMPERECHERE_OCUPATA', 12: 'MAC_GRESIT',
    20: 'TUNER_INEXISTENT', 21: 'TUNER_OCUPAT', 22: 'TUNER_NEIMPRUMUTAT', 23: 'TUNER_TINUT_DE_ALT_CLIENT',
    24: 'INREGISTRARE_CURAND', 25: 'TUNER_PIERDUT', 26: 'EROARE_FRONTEND',
    30: 'OP_NECUNOSCUTA', 31: 'PARAMETRI_INVALIZI', 32: 'PROPRIETATE_INTERZISA', 33: 'IOCTL_ESUAT',
    34: 'NU_SUPORTAT', 35: 'TIMP_DEPASIT',
    40: 'DISEQC_INTERZIS', 41: 'MOTOR_REGLAJ_DEZACTIVAT', 42: 'MOTOR_BLOCAT_PROBA',
    50: 'DEMUX_LIMITA', 51: 'DEMUX_EROARE', 52: 'CALE_TS_INDISPONIBILA', 53: 'CALE_PRIN_CI', 54: 'CALE_8001_ACTIVA',
    55: 'REPORNIRE_NECESARA',             # contorul 8001 a ajuns la prag (plugin 0.1.2, contract 10.4.2)
    60: 'EROARE_INTERNA',
}
COD = dict((nume, cod) for cod, nume in ERORI.items())


class EroareProtocol(Exception):
    """Eroare cu nume din ERORI. `inchide` = conexiunea nu mai poate continua."""

    def __init__(self, nume, text='', detalii=None, inchide=False):
        Exception.__init__(self, '%s: %s' % (nume, text))
        self.nume = nume
        self.cod = COD.get(nume, 60)
        self.text = text
        self.detalii = detalii or {}
        self.inchide = inchide

    def ca_obiect(self):
        rez = {'cod': self.cod, 'eroare': self.nume}
        if self.detalii:
            rez['detalii'] = self.detalii
        if self.text:
            rez['text'] = self.text
        return rez


# ---------------------------------------------------------------- operatii
OP_SESIUNE = ('INFO', 'SETARI_TUNER', 'STARE', 'TUNER_CERE', 'TUNER_ELIBEREAZA')
OP_CITIRE = ('FE_GET_INFO', 'FE_READ_STATUS', 'FE_READ_BER', 'FE_READ_SNR', 'FE_READ_SIGNAL_STRENGTH',
             'FE_READ_UNCORRECTED_BLOCKS', 'FE_READ_TOATE', 'FE_GET_PROPERTY', 'LNB_SENSE')
OP_SCRIERE = ('FE_SET_PROPERTY', 'FE_SET_TONE', 'FE_SET_VOLTAGE', 'FE_ENABLE_HIGH_LNB_VOLTAGE',
              'FE_DISEQC_SEND_MASTER_CMD', 'FE_DISEQC_SEND_BURST', 'FE_DISEQC_RECV_SLAVE_REPLY',
              'FE_DISEQC_RESET_OVERLOAD', 'FE_SET_FRONTEND_TUNE_MODE', 'SEC_SECVENTA', 'MOTOR_STOP')
OP_DEMUX = ('DMX_PIDURI', 'DMX_TS_PROBA')
OP_URMARIRE = ('FE_URMARESTE',)           # statistici trimise singure (adaugat 15.09.2026)
URMARIRE_MIN_MS = 100
URMARIRE_MAX_MS = 5000
OP_IN_SECVENTA = ('FE_SET_TONE', 'FE_SET_VOLTAGE', 'FE_ENABLE_HIGH_LNB_VOLTAGE', 'FE_DISEQC_SEND_MASTER_CMD',
                  'FE_DISEQC_SEND_BURST', 'FE_SET_PROPERTY', 'ASTEAPTA')

# Proprietati DTV_* (linux/dvb/frontend.h)
DTV_TUNE = 1
DTV_CLEAR = 2
DTV_FREQUENCY = 3
DTV_DISEQC_MASTER = 7
DTV_VOLTAGE = 10
DTV_TONE = 11
DTV_DELIVERY_SYSTEM = 17
DTV_API_VERSION = 35
DTV_ENUM_DELSYS = 44
DTV_STAT_SIGNAL_STRENGTH = 62
DTV_STAT_CNR = 63

PROP_STATISTICI = frozenset(range(62, 70))
PROP_BUFFER = frozenset([DTV_ENUM_DELSYS])
PROP_CITIRE = frozenset([3, 4, 5, 6, 8, 9, 12, 13, 17] + list(range(35, 45)) + list(range(60, 71)) +
                        list(range(71, 80)))
PROP_SCRIERE = frozenset([1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 17] + list(range(36, 44)) + [60, 61, 70] +
                         list(range(71, 80)))

SEC_TONE_ON, SEC_TONE_OFF = 0, 1
SEC_VOLTAGE_13, SEC_VOLTAGE_18, SEC_VOLTAGE_OFF = 0, 1, 2
SEC_MINI_A, SEC_MINI_B = 0, 1
FE_HAS_LOCK = 0x10

# ---------------------------------------------------------------- octeti, hex, JSON
try:
    _TIP_TEXT = (str, unicode)                # Python 2
except NameError:                             # Python 3
    _TIP_TEXT = (str,)


def hex_din(b):
    return binascii.hexlify(bytes(b)).decode('ascii')


def octeti_din_hex(text, lungime=None):
    """Hex -> octeti. Arunca EroareProtocol PARAMETRI_INVALIZI daca nu e hex bun sau lungimea difera."""
    try:
        if not isinstance(text, _TIP_TEXT):
            raise ValueError('nu e text')
        b = binascii.unhexlify(text.encode('ascii') if not isinstance(text, bytes) else text)
    except Exception:
        raise EroareProtocol('PARAMETRI_INVALIZI', 'hex gresit')
    if lungime is not None and len(b) != lungime:
        raise EroareProtocol('PARAMETRI_INVALIZI', 'lungime %d in loc de %d' % (len(b), lungime))
    return b


def json_octeti(obiect):
    return json.dumps(obiect, separators=(',', ':'), ensure_ascii=True, sort_keys=True).encode('ascii')


def json_din_octeti(date):
    try:
        obiect = json.loads(bytes(date).decode('utf-8'))
    except Exception:
        raise EroareProtocol('CADRU_INVALID', 'JSON stricat', inchide=True)
    if not isinstance(obiect, dict):
        raise EroareProtocol('CADRU_INVALID', 'JSON-ul nu e obiect', inchide=True)
    return obiect


def int_din_octeti(b):
    return int(binascii.hexlify(bytes(b)), 16) if len(b) else 0


def octeti_din_int(n, lungime):
    text = '%x' % n
    if len(text) > 2 * lungime:
        raise ValueError('numar prea mare')
    return binascii.unhexlify(text.rjust(2 * lungime, '0'))


# ---------------------------------------------------------------- chei
# RFC 3526, grupul 14: MODP 2048 de biti, generator 2.
P_HEX = (
    'FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DD'
    'EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED'
    'EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F'
    '83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B'
    'E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA0510'
    '15728E5A8AACAA68FFFFFFFFFFFFFFFF')
P = int(P_HEX, 16)
G = 2
Q = (P - 1) // 2
LUNGIME_DH = 256
METODA_IMPERECHERE = 'dh-pin-v1'

ET_TRANSCRIPT = b'HDS-TR dh-pin-v1'
ET_PIN = b'pin:'
ET_CONF_CLIENT = b'confirmare client'
ET_CONF_SERVER = b'confirmare server'
ET_PERECHE = b'cheie pereche'
ET_AUT_CLIENT = b'HDS-TR autentificare client'
ET_AUT_SERVER = b'HDS-TR autentificare server'
ET_SESIUNE = b'HDS-TR sesiune'
ET_DATE = b'HDS-TR date'


def hmac256(cheie, mesaj):
    return hmac.new(bytes(cheie), bytes(mesaj), hashlib.sha256).digest()


def egal(a, b):
    """Comparatie in timp constant."""
    try:
        return hmac.compare_digest(bytes(a), bytes(b))
    except AttributeError:                    # Python 2.7 foarte vechi
        a, b = bytearray(a), bytearray(b)
        if len(a) != len(b):
            return False
        rez = 0
        for x, y in zip(a, b):
            rez |= x ^ y
        return rez == 0


def aleator(n):
    return os.urandom(n)


def pin_nou():
    """6 cifre, uniform (fara partinire de modulo)."""
    while True:
        n = struct.unpack('>I', os.urandom(4))[0]
        if n < 4294000000:
            return '%06d' % (n % 1000000)


def dh_secret(octeti=None):
    b = octeti if octeti is not None else os.urandom(40)
    x = int_din_octeti(b) | (1 << (8 * len(b) - 1))
    return x


def dh_public(secret):
    return pow(G, secret, P)


def dh_valid(y):
    """2 <= y <= p-2 si y in subgrupul de ordin q."""
    return isinstance(y, (int, type(P))) and 2 <= y <= P - 2 and pow(y, Q, P) == 1


def transcript(client_id, server_id, nonce_c, nonce_s, c_pub, s_pub):
    return b''.join([ET_TRANSCRIPT, bytes(client_id), bytes(server_id), bytes(nonce_c), bytes(nonce_s),
                     octeti_din_int(c_pub, LUNGIME_DH), octeti_din_int(s_pub, LUNGIME_DH)])


def chei_imperechere(z, t, pin):
    """z = secretul DH (int), t = transcriptul, pin = 6 cifre (text).
    Intoarce dict cu k_pin, conf_c, conf_s, k_pereche (octeti)."""
    k = hmac256(octeti_din_int(z, LUNGIME_DH), t)
    k_pin = hmac256(k, ET_PIN + str(pin).encode('ascii'))
    return {'k': k, 'k_pin': k_pin, 'conf_c': hmac256(k_pin, ET_CONF_CLIENT),
            'conf_s': hmac256(k_pin, ET_CONF_SERVER), 'k_pereche': hmac256(k_pin, ET_PERECHE)}


def chei_autentificare(k_pereche, client_id, server_id, nonce_c, nonce_s):
    """Intoarce dict cu dovada_c, dovada_s, k_sesiune (octeti)."""
    a = bytes(client_id) + bytes(server_id) + bytes(nonce_c) + bytes(nonce_s)
    return {'dovada_c': hmac256(k_pereche, ET_AUT_CLIENT + a),
            'dovada_s': hmac256(k_pereche, ET_AUT_SERVER + a),
            'k_sesiune': hmac256(k_pereche, ET_SESIUNE + bytes(nonce_c) + bytes(nonce_s))}


def dovada_date(k_sesiune, sesiune, tuner):
    return hmac256(k_sesiune, ET_DATE + bytes(sesiune) + struct.pack('>B', tuner & 0xFF))


def mac_cadru(cheie, directie, antet, sarcina):
    return hmac256(cheie, bytes(directie) + bytes(antet) + bytes(sarcina))[:LUNGIME_MAC]


# ---------------------------------------------------------------- codare si citire de cadre
class Cadru(object):
    __slots__ = ('tip', 'canal', 'steaguri', 'secventa', 'sarcina')

    def __init__(self, tip, canal, steaguri, secventa, sarcina):
        self.tip = tip
        self.canal = canal
        self.steaguri = steaguri
        self.secventa = secventa
        self.sarcina = sarcina

    def json(self):
        return json_din_octeti(self.sarcina)

    def __repr__(self):
        return '<Cadru %s canal %d secv %d %d octeti>' % (NUME_TIP.get(self.tip, hex(self.tip)), self.canal,
                                                          self.secventa, len(self.sarcina))


def codeaza(tip, sarcina, secventa, canal=CANAL_FARA, cheie=None, directie=None):
    """Un cadru intreg ca octeti. Cu `cheie` se pune MAC (si steagul)."""
    sarcina = bytes(sarcina)
    steaguri = STEAG_MAC if cheie is not None else 0
    antet = ANTET.pack(MAGIC, PROTO_MAX, tip, canal & 0xFF, steaguri, 0, secventa & 0xFFFFFFFF, len(sarcina))
    if cheie is None:
        return antet + sarcina
    return antet + sarcina + mac_cadru(cheie, directie, antet, sarcina)


class Legatura(object):
    """Starea cadrelor pe o conexiune: secventele si cheia MAC, pentru un rol ('receptor' sau 'pc').

    Citirea e pas cu pas: `adauga(octeti)` pune in tampon, `urmatorul()` da un cadru verificat sau None.
    Asa cheia se poate schimba intre doua cadre (dupa AUTENTIFICARE_OK), fara sa se verifice gresit
    cadrele deja primite."""

    def __init__(self, rol, date=False):
        if rol not in ('receptor', 'pc'):
            raise ValueError('rol')
        self.rol = rol
        self.date = date
        self.dir_iesire = DIRECTIE_RECEPTOR if rol == 'receptor' else DIRECTIE_PC
        self.dir_intrare = DIRECTIE_PC if rol == 'receptor' else DIRECTIE_RECEPTOR
        self.cheie = None
        self.secv_iesire = 0
        self.secv_intrare = 0
        self._tampon = bytearray()
        self.octeti_primiti = 0

    def seteaza_cheie(self, cheie):
        self.cheie = bytes(cheie)

    def codeaza(self, tip, sarcina, canal=CANAL_FARA):
        self.secv_iesire = (self.secv_iesire + 1) & 0xFFFFFFFF
        mac = self.cheie if (self.cheie is not None and tip not in TIPURI_DATE) else None
        return codeaza(tip, sarcina, self.secv_iesire, canal, mac, self.dir_iesire)

    def codeaza_json(self, tip, obiect, canal=CANAL_FARA):
        return self.codeaza(tip, json_octeti(obiect), canal)

    def adauga(self, octeti):
        self._tampon.extend(octeti)
        self.octeti_primiti += len(octeti)

    def in_tampon(self):
        return len(self._tampon)

    def urmatorul(self):
        t = self._tampon
        if len(t) < LUNGIME_ANTET:
            return None
        magic, versiune, tip, canal, steaguri, _rez, secventa, lungime = ANTET.unpack_from(bytes(t[:LUNGIME_ANTET]))
        if magic != MAGIC:
            raise EroareProtocol('CADRU_INVALID', 'magic gresit', inchide=True)
        if versiune != PROTO_MAX:
            raise EroareProtocol('PROTOCOL_NECUNOSCUT', 'versiunea cadrului %d' % versiune, inchide=True)
        maxim = MAX_DATE if (self.date or tip in TIPURI_BINARE) else MAX_CONTROL
        if lungime > maxim:
            raise EroareProtocol('CADRU_INVALID', 'sarcina prea mare: %d' % lungime, inchide=True)
        are_mac = bool(steaguri & STEAG_MAC)
        total = LUNGIME_ANTET + lungime + (LUNGIME_MAC if are_mac else 0)
        if len(t) < total:
            return None
        antet = bytes(t[:LUNGIME_ANTET])
        sarcina = bytes(t[LUNGIME_ANTET:LUNGIME_ANTET + lungime])
        mac = bytes(t[LUNGIME_ANTET + lungime:total])
        del t[:total]
        asteptat = (self.secv_intrare + 1) & 0xFFFFFFFF
        if secventa != asteptat:
            raise EroareProtocol('CADRU_INVALID', 'secventa %d in loc de %d' % (secventa, asteptat), inchide=True)
        self.secv_intrare = secventa
        if self.cheie is not None and not self.date:
            if not are_mac:
                raise EroareProtocol('MAC_GRESIT', 'cadru fara MAC dupa autentificare', inchide=True)
            if not egal(mac, mac_cadru(self.cheie, self.dir_intrare, antet, sarcina)):
                raise EroareProtocol('MAC_GRESIT', 'MAC gresit', inchide=True)
        elif are_mac and self.cheie is None:
            raise EroareProtocol('CADRU_INVALID', 'MAC inainte de autentificare', inchide=True)
        return Cadru(tip, canal, steaguri, secventa, sarcina)


def sarcina_sectiune(pid, sectiune):
    return struct.pack('>HH', pid & 0x1FFF, 0) + bytes(sectiune)


def citeste_sectiune(sarcina):
    if len(sarcina) < 7:
        raise EroareProtocol('CADRU_INVALID', 'sectiune prea scurta')
    pid, _rez = struct.unpack_from('>HH', bytes(sarcina[:4]))
    return pid, bytes(sarcina[4:])


# ---------------------------------------------------------------- descoperire
DESCOPERIRE_CERERE = b'HDSTR?'
DESCOPERIRE_RASPUNS = b'HDSTR!'
DESCOPERIRE_MAX_CERERE = 512
DESCOPERIRE_MAX_RASPUNS = 1400


def descoperire_cerere(cerere, client_id=None):
    obiect = {'v': 1, 'cerere': int(cerere)}
    if client_id:
        obiect['client_id'] = client_id
    return DESCOPERIRE_CERERE + json_octeti(obiect)


def descoperire_citeste(datagrama):
    """Intoarce ('cerere'|'raspuns', obiect) sau (None, None) pentru orice altceva. Nu arunca."""
    try:
        d = bytes(datagrama)
        if d[:6] == DESCOPERIRE_CERERE and len(d) <= DESCOPERIRE_MAX_CERERE:
            return 'cerere', json_din_octeti(d[6:])
        if d[:6] == DESCOPERIRE_RASPUNS:
            return 'raspuns', json_din_octeti(d[6:])
    except Exception:
        pass
    return None, None


def descoperire_raspuns(obiect):
    date = DESCOPERIRE_RASPUNS + json_octeti(obiect)
    if len(date) > DESCOPERIRE_MAX_RASPUNS:
        obiect = dict(obiect)
        for t in obiect.get('tunere', []):
            t.pop('nume', None)
        date = DESCOPERIRE_RASPUNS + json_octeti(obiect)
    return date


# ---------------------------------------------------------------- adrese permise
def adresa_privata(ip):
    """IPv4 din retelele private, link-local sau loopback."""
    try:
        parti = [int(x) for x in str(ip).split('.')]
        if len(parti) != 4 or any(x < 0 or x > 255 for x in parti):
            return False
    except Exception:
        return False
    a, b = parti[0], parti[1]
    return (a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or
            (a == 169 and b == 254) or a == 127)


def litera_tuner(slot):
    try:
        return 'ABCDEFGHIJKLMNOP'[int(slot)]
    except Exception:
        return '?'
