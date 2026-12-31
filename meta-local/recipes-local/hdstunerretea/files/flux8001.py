# -*- coding: utf-8 -*-
"""Calea TS prin portul 8001 al enigma2 (streamserver). Facut de Monea Software pentru HD Satelit.

De ce: pe receptoarele HiSilicon (masurat pe Amiko Viper 4K V20, OpenATV 7.6, 15.09.2026) demuxul nu da TS
altui cititor decat enigma2: TSDEMUX_TAP, TS_TAP si dvr dau 0 octeti in toate combinatiile, desi secventa de
ioctl e aceeasi cu a enigma2 (lib/dvb/demux.cpp, eDVBTSRecorder::start). TS intreg vine doar prin portul 8001.

Cum: portul 8001 da doar un serviciu pe care enigma2 il stie din lamedb. Pentru tunerul imprumutat scriem un
serviciu temporar:
  - transponderul, cu parametrii pe care PC-ul i-a pus prin FE_SET_PROPERTY - cablu, terestru SAU satelit
    (`parametri_satelit()`, cu pozitia orbitala gasita prin cautare in lamedb real, `_cauta_pozitie_orbitala`).
    **Satelitul MERGE, inclusiv cu miscare de motor** (dovedit 19.09.2026, 4 probe reale pe Amiko Viper 4K V20,
    ambele sensuri intre 13,0°E si 19,2°E, TS curat de fiecare data): pentru ca serviciul temporar ajunge in
    lamedb si e reincarcat inainte de `GET 127.0.0.1:8001/<ref>`, ACORDAREA o face enigma2 insusi, cu tot codul
    lui `sec.cpp` (asteptari, reincercari pana la 360 s, comenzi DiSEqC corecte pentru pozitioner) - exact ca la
    un zap normal de pe telecomanda sau din OpenWebif (`session.nav.playService`). PC-ul NU trebuie sa trimita
    nicio comanda DiSEqC directa (`FE_DISEQC_SEND_MASTER_CMD`) pentru asta: un cadru DiSEqC brut, trimis o
    singura data, fara reincercari, prin frontend-ul imprumutat, NU e calea buna pentru motor (probat separat,
    esuat de 3 ori) - PC-ul trimite doar parametrii de acord prin `FE_SET_PROPERTY` si cere direct `DMX_PIDURI`
    cu PID-uri reale; restul (inclusiv motorul) il face enigma2, prin calea de mai jos;
  - serviciul tip 1, SID 0x5400 + slot, furnizorul „HDSatelit Tuner Retea", ONID 0xFF54 (zona de folosire
    privata), a treia linie `p:HDSatelit Tuner Retea,c:00PPPP,c:01PPPP,...,f:04`: PID-urile cerute puse in
    cache, iar f:04 (dxNoDVB) spune enigma2 sa nu caute PMT si sa dea PID-urile din cache (recordCachedPids in
    lib/service/servicedvbstream.cpp adauga singur PAT 0 si TDT 0x14).
Sloturile de cache folosite: 0-4, 10-18, 20-21 si 9 (5-8 sunt sarite de enigma2, 19 e PMT; 9 e cSUBTITLE, din
care streamserver-ul ia PID-ul din bitii 16-31, deci il scriem deplasat), deci cel mult 17 PID-uri pe serviciu.
PAT 0 si TDT 0x14 vin oricum, fara slot.

Scurgerea de pe HiSilicon (plugin 0.1.2): fiecare sesiune 8001 lasa ~4 MB vmalloc in driver pana la repornirea
completa. De aceea o sesiune se tine cat de mult se poate: schimbarile de PID-uri ale PC-ului schimba doar filtrul din
plugin, iar Poarta8001 hotaraste cand se poate deschide o sesiune noua.
Plugin 0.1.3: tabelele (PAT, PMT-urile, SDT, NIT, EIT, TDT/TOT, CAT) merg DOAR prin filtrele de sectiuni din demux
(pe HiSilicon merg, masurat pe Viper 4K V20); sesiunea 8001 duce doar fluxurile elementare ale serviciului decodat
(alege_piduri), deci lista de canale si EPG-ul nu mai cer sesiuni noi. Sesiune noua doar cand PC-ul decodeaza alt
serviciu, ale carui PID-uri nu sunt in sesiune.

Formatele (lib/dvb/db.cpp, 7.6):
  lamedb  (4): transponder „ns:tsid:onid", „\\tc frecventa_khz:sr:inversiune:modulatie:fec:steaguri:sistem",
               „/"; terestru „\\tt frecventa_hz:banda:hp:lp:modulatie:mod_transmisie:garda:ierarhie:inversiune:
               steaguri:sistem:plp". Serviciu „sid:ns:tsid:onid:tip:0:0", nume, „p:...,c:..,f:04".
  lamedb5    : „t:ns:tsid:onid,c:..." si „s:sid:ns:tsid:onid:tip:0:0,"nume",p:...,c:NNpid,f:4".
7.6 citeste doar lamedb; lamedb5 se tine la zi doar daca exista.

Editarea e sigura (dupa hdsdabt2/comun/lamedb.py): ale noastre se recunosc dupa furnizor (servicii) si dupa
ONID-ul 0xFF54 fara alte servicii pe el (transpondere); restul ramane neatins. Un fisier care nu se intelege
nu se atinge; un lamedb lipsa nu se creeaza. Inainte de scriere: copie `lamedb.hds-copie`, apoi fisier temporar
si inlocuire. enigma2 rescrie lamedb din memorie la oprire, deci scoaterea e mereu editare + reincarcare.
"""
from __future__ import absolute_import, division

import errno
import select
import socket
import time

from . import jurnal
from .unelte import scrie_atomic

ET = 'flux8001'
FURNIZOR = 'HDSatelit Tuner Retea'
ONID = 0xFF54
SID_BAZA = 0x5400
NS_CABLU = 0xFFFF0000
NS_TERESTRU = 0xEEEE0000
CALE4 = '/etc/enigma2/lamedb'
CALE5 = '/etc/enigma2/lamedb5'
SLOTURI_CACHE = (0, 1, 2, 3, 4, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 9)
SLOT_DEPLASAT = 9                          # cSUBTITLE: servicedvbstream.cpp citeste (valoare & 0xFFFF0000) >> 16
MAX_PIDURI = len(SLOTURI_CACHE)
PIDURI_GRATUITE = frozenset([0x00, 0x14])  # recordCachedPids le adauga mereu (EIT/SDT doar dupa setari)
# PAT, CAT, TSDT, NIT, SDT/BAT, EIT, RST, TDT/TOT: prin sectiuni din demux, niciodata in setul 8001 (plugin 0.1.3)
PIDURI_PSI = frozenset([0x00, 0x01, 0x02, 0x10, 0x11, 0x12, 0x13, 0x14])

# ---------------------------------------------------------------- constante globale — linux/dvb/frontend.h
DTV_CLEAR          = 2
DTV_FREQUENCY      = 3
DTV_MODULATION     = 4
DTV_BANDWIDTH_HZ   = 5
DTV_INVERSION      = 6
DTV_SYMBOL_RATE    = 8
DTV_INNER_FEC      = 9
DTV_DELIVERY_SYSTEM = 17
DTV_STREAM_ID      = 42

# --- sisteme cablu ---
SYS_DVBC_ANNEX_A = 1    # DVB-C J.83 Annex A   (Europa, Africa, Asia, America Latina)
SYS_DVBC_ANNEX_C = 18   # DVB-C J.83 Annex C   (Japonia)
SYS_DVBC2        = 19   # DVB-C2                (Europa, retele noi)
SYS_ISDBC        = 25   # ISDB-C                (Japonia cablu)
# J.83 Annex B (SUA cablu QAM) = SYS_ATSC pe unele kernel-uri -> gestionat PC-side

# --- sisteme terestre ---
SYS_DVBT   = 3    # DVB-T                 (Europa, Australia, Africa, Asia, Orientul Mijlociu)
SYS_DVBT2  = 16   # DVB-T2                (Europa, Asia de Sud-Est, Africa)
SYS_ISDBT  = 11   # ISDB-T                (Japonia, Brazilia, America de Sud, Filipine)
SYS_DTMB   = 13   # DTMB / DMB-TH         (China, Hong Kong, Cuba, Pakistan)
SYS_ATSC   = 8    # ATSC 1.0              (SUA, Canada, Mexic, Coreea de Sud)
SYS_ATSC3  = 46   # ATSC 3.0              (SUA nou, Coreea de Sud, Brazilia viitor)
# T-DMB si DAB/DAB+ nu au SYS in linux DVB API standard; gestionate prin plugin propriu HdsDab

# --- sisteme satelit (definite complet mai jos, dupa clasa Refuz) ---

# --- grupuri logice ---
SISTEME_CABLU         = (SYS_DVBC_ANNEX_A, SYS_DVBC_ANNEX_C)   # gestionate direct (legacy)
SISTEME_CABLU_EXTINSE = (SYS_DVBC_ANNEX_A, SYS_DVBC_ANNEX_C, SYS_DVBC2)
SISTEME_TERESTRU      = (SYS_DVBT, SYS_DVBT2)                   # gestionate direct (legacy)
SISTEME_TERESTRU_GLOB = (SYS_DVBT, SYS_DVBT2, SYS_ISDBT, SYS_DTMB)
SISTEME_ATSC          = (SYS_ATSC, SYS_ATSC3)                   # PC-side via BDA
SISTEME_PC_SIDE       = (SYS_ATSC, SYS_ATSC3, SYS_ISDBC)        # nu trec prin receptor

# --- tabele de mapare cablu ---
# Linux fe_code_rate -> enigma2 eDVBFrontendParametersCable::FEC_* (frontendparms.h)
FEC_CABLU = {0: 15, 1: 1, 2: 2, 3: 3, 4: 8, 5: 4, 6: 10, 7: 5, 8: 6, 9: 0, 10: 7, 11: 9}
# Linux fe_modulation -> enigma2 cablu (Auto=0, QAM16=1..QAM256=5) si terestru (QPSK=0, 16QAM=1, 64QAM=2, Auto=3, 256QAM=4)
MOD_CABLU    = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
MOD_TERESTRU = {0: 0, 1: 1, 3: 2, 5: 4}
# Latime de banda DVB-T/T2/ISDB-T: Hz -> enigma2 (0=8M, 1=7M, 2=6M, 3=auto, 4=5M, 5=1.7M, 6=10M)
BANDA_TERESTRU = {8000000: 0, 7000000: 1, 6000000: 2, 5000000: 4, 1712000: 5, 10000000: 6}
# Sistem terestru enigma2 lamedb: 0=DVB-T, 1=DVB-T2, 2=rezervat, 3=ISDB-T, 4=DTMB
SIS_TERESTRU = {SYS_DVBT: 0, SYS_DVBT2: 1, SYS_ISDBT: 3, SYS_DTMB: 4}
# NS terestru per sistem (biti 12-15 = tip sistem, pentru a evita coliziunile)
NS_TERESTRU_ISDBT = NS_TERESTRU | 0x00110000
NS_TERESTRU_DTMB  = NS_TERESTRU | 0x00220000


class Refuz(Exception):
    """Calea 8001 nu se poate folosi pentru acest acord (motiv scurt, in engleza-romana simpla, pentru PC)."""


# ---------------------------------------------------------------- parametrii de acord
def parametri(acord):
    """acord: dict DTV_* -> valoare, adunat din FE_SET_PROPERTY. -> dict pentru lamedb. Ridica Refuz.
    Suporta: DVB-S/S2/S2X/TURBO/ISDB-S (satelit), DVB-C/C2/J.83A/J.83C (cablu),
             DVB-T/T2/ISDB-T/DTMB (terestru). ATSC si ISDB-C sunt gestionate PC-side.
    DAB+/T2-MI au plugin propriu HDSatelit — ridica Refuz cu cod specific."""
    sistem = acord.get(DTV_DELIVERY_SYSTEM)
    frecventa = acord.get(DTV_FREQUENCY)
    if sistem is None:
        raise Refuz('fara_sistem')
    if not frecventa:
        raise Refuz('fara_frecventa')

    # --- SATELIT: DVB-S, DVB-S2, DVB-S2X, TURBO, ISDB-S ---
    # (definite dupa Refuz, disponibile deja)
    if sistem in SISTEME_SATELIT:
        return parametri_satelit(acord)

    # --- PC-SIDE: ATSC / ISDB-C / J.83 Annex B ---
    # Receptorul nu are aceste tunere; BDA pe PC le gestioneaza
    if sistem in SISTEME_PC_SIDE:
        raise Refuz('sistem_pc_side_%d' % sistem)

    inversiune = acord.get(DTV_INVERSION, 2)
    if inversiune not in (0, 1, 2):
        inversiune = 2

    # --- CABLU: DVB-C J.83 Annex A (Europa), J.83 Annex C (Japonia) ---
    if sistem in SISTEME_CABLU:
        sr = acord.get(DTV_SYMBOL_RATE)
        if not sr:
            raise Refuz('cablu_fara_simboluri')
        return {'fel': 'c', 'ns': NS_CABLU, 'frecventa': int(frecventa) // 1000, 'sr': int(sr),
                'inversiune': inversiune,
                'modulatie': MOD_CABLU.get(acord.get(DTV_MODULATION), 0),
                'fec': FEC_CABLU.get(acord.get(DTV_INNER_FEC, 9), 0),
                'sistem': 1 if sistem == SYS_DVBC_ANNEX_C else 0}

    # --- CABLU: DVB-C2 (SYS=19) ---
    if sistem == SYS_DVBC2:
        sr = acord.get(DTV_SYMBOL_RATE)
        if not sr:
            raise Refuz('cablu_c2_fara_simboluri')
        return {'fel': 'c', 'ns': NS_CABLU, 'frecventa': int(frecventa) // 1000, 'sr': int(sr),
                'inversiune': inversiune,
                'modulatie': MOD_CABLU.get(acord.get(DTV_MODULATION), 0),
                'fec': FEC_CABLU.get(acord.get(DTV_INNER_FEC, 9), 0),
                'sistem': 2}   # enigma2: 0=J83A, 1=J83C, 2=DVB-C2

    # --- TERESTRU: DVB-T / DVB-T2 ---
    if sistem in (SYS_DVBT, SYS_DVBT2):
        plp = acord.get(DTV_STREAM_ID, 0) or 0
        if not (0 <= plp <= 255):
            plp = 0
        return {'fel': 't', 'ns': NS_TERESTRU, 'frecventa': int(frecventa),
                'banda': BANDA_TERESTRU.get(acord.get(DTV_BANDWIDTH_HZ), 3),
                'hp': 5, 'lp': 5,
                'modulatie': MOD_TERESTRU.get(acord.get(DTV_MODULATION), 3),
                'transmisie': 2, 'garda': 4, 'ierarhie': 4,
                'inversiune': inversiune,
                'sistem': SIS_TERESTRU[sistem],
                'plp': plp if sistem == SYS_DVBT2 else 0}

    # --- TERESTRU: ISDB-T (Japonia, Brazilia, America de Sud, Filipine, Africa) ---
    if sistem == SYS_ISDBT:
        plp = acord.get(DTV_STREAM_ID, 0) or 0
        if not (0 <= plp <= 255):
            plp = 0
        return {'fel': 't', 'ns': NS_TERESTRU_ISDBT, 'frecventa': int(frecventa),
                'banda': BANDA_TERESTRU.get(acord.get(DTV_BANDWIDTH_HZ), 3),
                'hp': 5, 'lp': 5,
                'modulatie': MOD_TERESTRU.get(acord.get(DTV_MODULATION), 3),
                'transmisie': 2, 'garda': 4, 'ierarhie': 4,
                'inversiune': inversiune,
                'sistem': SIS_TERESTRU[SYS_ISDBT],   # 3
                'plp': plp}

    # --- TERESTRU: DTMB / DMB-TH (China, Hong Kong, Cuba, Pakistan) ---
    if sistem == SYS_DTMB:
        return {'fel': 't', 'ns': NS_TERESTRU_DTMB, 'frecventa': int(frecventa),
                'banda': BANDA_TERESTRU.get(acord.get(DTV_BANDWIDTH_HZ), 3),
                'hp': 5, 'lp': 5,
                'modulatie': MOD_TERESTRU.get(acord.get(DTV_MODULATION), 3),
                'transmisie': 2, 'garda': 4, 'ierarhie': 4,
                'inversiune': inversiune,
                'sistem': SIS_TERESTRU[SYS_DTMB],    # 4
                'plp': 0}

    raise Refuz('sistem_nesuportat_%d' % (sistem or -1,))



# ---------------------------------------------------------------- constante satelit — toate sistemele DVB-S*
# linux/dvb/frontend.h — SYS_*
SYS_DVBS   = 5
SYS_DVBS2  = 6
SYS_TURBO  = 7    # North American satellite (FEC Turbo)
SYS_ISDBS  = 20   # Japanese BS/CS
SYS_DVBS2X = 23   # DVB-S2X (extensie S2 cu mai multe modulatii)
SISTEME_SATELIT = (SYS_DVBS, SYS_DVBS2, SYS_TURBO, SYS_ISDBS, SYS_DVBS2X)

DTV_VOLTAGE       = 10   # SEC_VOLTAGE_13=0 (V/R), SEC_VOLTAGE_18=1 (H/L), SEC_VOLTAGE_OFF=2
DTV_TONE          = 11   # SEC_TONE_ON=0 (high band), SEC_TONE_OFF=1 (low band)
DTV_PILOT         = 12   # linux fe_pilot: 0=OFF, 1=ON, 2=AUTO
DTV_ROLLOFF       = 13   # linux fe_rolloff: 0=0.35, 1=0.20, 2=0.25, 3=0.15 (S2X)
DTV_STREAM_ID_SAT = 42   # MIS/SIS: IS-ID pentru DVB-S2 MultiStream; pentru S2X și T2-MI diferit
DTV_SCRAMBLING_SEQUENCE_INDEX = 68  # PLS code / Gold sequence (S2X, S2 multi)

# LOF LNB universal standard (kHz) — enigma2 trimite frecventa intermediara (IF)
LOF_JOS, LOF_SUS = 9750000, 10600000   # low: sub 11700 MHz, high: peste
LIMITA_BANDA_MHZ  = 11700              # sub aceasta: ton OFF (low), peste: ton ON (high)
SEC_TONE_ON    = 0
SEC_VOLTAGE_18 = 1   # 18V = Horizontal sau Left circular

# Linux fe_code_rate -> enigma2 eDVBFrontendParametersSatellite::FEC_*
# Auto=0, 1/2=1, 2/3=2, 3/4=3, 5/6=4, 7/8=5, 8/9=6, 3/5=7, 4/5=8, 9/10=9, 6/7=10
# S2X: 13/45=11, 9/20=12, 11/20=13, 23/36=14, 25/36=15, 13/18=16, 26/45=17, 28/45=18,
#      7/9=19, 77/90=20, 32/45=21, 11/15=22, 1/5=23, 2/9=24, 11/45=25, 4/15=26,
#      14/45=27, 7/15=28, 8/15=29, 32/45(S2X-alt)=30, FEC_S2X=29..30
FEC_SAT = {
    0: 0,    # AUTO
    1: 1,    # 1/2
    2: 2,    # 2/3
    3: 3,    # 3/4
    4: 4,    # 5/6
    5: 5,    # 7/8
    6: 6,    # 8/9
    7: 7,    # 3/5 (S2)
    8: 8,    # 4/5 (S2)
    9: 9,    # 9/10 (S2)
    10: 10,  # 6/7 (S2X)
    11: 11,  # 13/45 (S2X)
    12: 12,  # 9/20 (S2X)
    13: 13,  # 11/20 (S2X)
}
# Linux fe_modulation -> enigma2 satelit
# QPSK=0, 8PSK=1, QAM16=2, 16APSK=3, 32APSK=4,
# S2X aditional: 64APSK=5, 128APSK=6, 256APSK=7, 8APSK=8, 4+12APSK=9, 4+8+4APSK=10
MOD_SAT = {
    0: 0,    # QPSK
    9: 1,    # 8PSK
    1: 2,    # QAM16  (rar pe satelit, Turbo)
    12: 3,   # 16APSK (S2)
    13: 4,   # 32APSK (S2)
    14: 5,   # 64APSK  (S2X)
    15: 6,   # 128APSK (S2X)
    16: 7,   # 256APSK (S2X)
    11: 8,   # 8APSK   (S2X)
}
# Linux fe_rolloff -> enigma2: 0.35=0, 0.20=1, 0.25=2, 0.15=3, 0.10=4, 0.05=5 (S2X)
ROLLOFF_SAT = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
# Linux fe_pilot -> enigma2: OFF=0, ON=1, AUTO=2
PILOT_SAT = {0: 1, 1: 0, 2: 2}

# enigma2 sistem satelit in lamedb: 0=DVB-S, 1=DVB-S2, 2=DVB-S2X, 3=TURBO, 4=DSS
SIS_LAMEDB = {
    SYS_DVBS: 0,
    SYS_DVBS2: 1,
    SYS_DVBS2X: 2,
    SYS_TURBO: 3,
    SYS_ISDBS: 0,    # ISDB-S in lamedb ca S
}

# NS satelit enigma2: bits 31-16 = pozitia orbitala West≥32768 (= 65536-pos_east*10)
# East: pos*10, West: 65536-pos*10; 0xDDDD0000 = pozitie necunoscuta (fallback)
NS_SAT_NECUNOSCUT = 0xDDDD0000


# ---------------------------------------------------------------- cautare pozitie orbitala in lamedb real
import re as _re

_SPATIU_FREQ = 2500   # +/- kHz: cat de aproape trebuie sa fie frecventa (2.5 MHz, standard)
_SPATIU_SR   = 1000   # +/- simboluri/s: toleranta rata simboluri (lamedb tine sr intreg, nu in ksps)


def _cauta_pozitie_orbitala(frecv_rf_khz, sr, pol_e2, cale4=None):
    """Cauta pozitia orbitala in lamedb real dupa frecventa RF, rata simboluri si polarizare.
    pol_e2: 0=H, 1=V, 2=L, 3=R (ca in enigma2).
    Returneaza pozitia orbitala (int, tenths of degree, East pozitiv) sau None."""
    if cale4 is None:
        cale4 = CALE4   # citit la fiecare apel (nu legat la valoarea CALE4 de la definirea functiei), ca sa poata
                         # fi schimbat la proba (module-level CALE4 = ...) fara sa fie ignorat
    try:
        with open(cale4, 'rb') as f:
            text = f.read().decode('latin-1')
    except (IOError, OSError):
        return None
    linii = text.split('\n')
    i = 0
    while i < len(linii):
        r = linii[i]
        # linia transponderului: "ns_hex:tsid_hex:onid_hex"
        if _re.match(r'^[0-9a-fA-F]{8}:[0-9a-fA-F]{4}:[0-9a-fA-F]{4}$', r.strip()):
            try:
                ns = int(r.strip().split(':')[0], 16)
            except ValueError:
                i += 1
                continue
            # linia de parametri: "\ts freq:sr:pol:fec:pos:inv[:flags...]"
            if i + 1 < len(linii) and linii[i + 1].startswith('\ts '):
                parti = linii[i + 1].strip()[2:].split(':')
                try:
                    f_db = int(parti[0])     # kHz in lamedb
                    sr_db = int(parti[1])
                    pol_db = int(parti[2])
                    pos_db = int(parti[4]) if len(parti) > 4 else (ns >> 16) & 0xFFFF
                except (ValueError, IndexError):
                    i += 3
                    continue
                if (abs(f_db - frecv_rf_khz) <= _SPATIU_FREQ and
                        abs(sr_db - sr) <= _SPATIU_SR and
                        pol_db == pol_e2):
                    # pozitia e in bits 31-16 ai NS, sau direct in parti[4]
                    return pos_db
            i += 3
        else:
            i += 1
    return None


def parametri_satelit(acord):
    """Calculeaza parametrii satelit din acord DTV_* + cautare pozitie in lamedb real.
    Suporta: toate benzile LNB (Ku universal/standard, C-band, Ka, S-band),
             polarizare liniara (H/V) si circulara (L/R), toate sistemele (S/S2/S2X/TURBO/ISDB-S).
    Returneaza dict cu 'fel':'s' si toti parametrii pentru lamedb. Ridica Refuz."""
    sistem = acord.get(DTV_DELIVERY_SYSTEM)
    frecv_if = acord.get(DTV_FREQUENCY)
    if not frecv_if:
        raise Refuz('satelit_fara_frecventa')
    sr = acord.get(DTV_SYMBOL_RATE)
    if not sr:
        raise Refuz('satelit_fara_simbol_rate')

    ton      = acord.get(DTV_TONE, 1)          # SEC_TONE_ON=0, OFF=1
    tensiune = acord.get(DTV_VOLTAGE, SEC_VOLTAGE_18)  # 18V=H/L=0, 13V=V/R=1

    # -------------------------------------------------------------------
    # Detectare frecventa RF si polarizare prin testare multi-banda LNB.
    # Ordinea: Ku universal (cel mai comun global) -> Ku standard ->
    #           C-band high-side (Africa/Asia/Americas) -> Ka -> S-band.
    # Pentru fiecare configurare LNB incercam si polarizarile circulare (L/R)
    # in plus fata de H/V, cautand in lamedb real.
    #
    # Configurare: (lof_jos_khz, lof_sus_khz, prag_rf_mhz, high_side_injection)
    #   high_side_injection=True: C-band (LOF > RF, spectru inversat)
    # -------------------------------------------------------------------
    LNB_CONFIGS = [
        # Banda Ku
        (9750000,  10600000, 11700000, False),   # Ku universal (Europa, Africa, Asia, Orientul Mijlociu)
        (10750000, 10750000, 12750000, False),   # Ku standard single (sisteme mai vechi)
        (9750000,  10750000, 11700000, False),   # Ku enhanced universal
        (10700000, 10700000, 12750000, False),   # Ku wideband (Astra 19.2E, SES wideband)
        # Banda C
        (5150000,   5150000,  4200000, True),    # C-band high-side (Africa, Asia, Americas - cel mai comun)
        (5750000,   5750000,  4200000, True),    # C-band high-side varianta 5750
        (3400000,   3400000,  4200000, False),   # C-band low-side (rar)
        # Banda Ka
        (19200000, 19200000, 27500000, False),   # Ka european (Astra 2/3, Eutelsat Ka)
        (20200000, 20200000, 31000000, False),   # Ka american (ViaSat, EchoStar, SES-17)
        (18200000, 18200000, 30000000, False),   # Ka asiatic (AsiaSat, Measat, Intelsat)
        (21200000, 21200000, 30000000, False),   # Ka varianta (Yamal, Express AM)
        # Banda S
        (3400000,   3400000,  2700000, False),   # S-band (rar, regional)
    ]

    frecv_rf = None
    pol_gasit = None
    pozitie  = None

    # Polarizarile de incercat: H(0), V(1), L(2), R(3)
    # Ordinea: prima polarizare din tensiune (H sau V), apoi varianta opusa,
    # apoi circulare L/R (pentru sateliti japonezi, americani care folosesc circular)
    pol_prim = 0 if tensiune == SEC_VOLTAGE_18 else 1
    pol_opus = 1 - pol_prim
    polarizari = [pol_prim, pol_opus, 2, 3]   # H/V liniar, apoi L/R circular

    for lof_jos, lof_sus, _prag, high_side in LNB_CONFIGS:
        ton_pornit = (ton == SEC_TONE_ON)
        lof = lof_sus if ton_pornit else lof_jos
        if high_side:
            rf = lof - int(frecv_if)        # C-band: LOF - IF (spectru inversat)
        else:
            rf = int(frecv_if) + lof        # Ku/Ka: IF + LOF
        if rf <= 0:
            continue
        # BUG gasit 19.09.2026: lamedb tine rata de simboluri intreaga (27500000), nu in ksps; impartirea la
        # 1000 de mai jos facea ca nicio cautare sa nu gaseasca vreodata pozitia (comparatie gresita de unitati),
        # deci orice acord satelit real cadea pe fallback-ul "pozitie necunoscuta" si portul 8001 refuza serviciul.
        sr_intreg = int(sr)
        for pol in polarizari:
            poz = _cauta_pozitie_orbitala(rf, sr_intreg, pol)
            if poz is not None:
                frecv_rf  = rf
                pol_gasit = pol
                pozitie   = poz
                break
        if frecv_rf is not None:
            break

    # Fallback: Ku universal cu polarizare din tensiune (fara confirmare din lamedb)
    if frecv_rf is None:
        ton_pornit = (ton == SEC_TONE_ON)
        lof = LOF_SUS if ton_pornit else LOF_JOS
        frecv_rf  = int(frecv_if) + lof
        pol_gasit = pol_prim
        pozitie   = None

    inversiune = acord.get(DTV_INVERSION, 2)
    if inversiune not in (0, 1, 2):
        inversiune = 2

    fec     = FEC_SAT.get(acord.get(DTV_INNER_FEC, 0), 0)
    mod     = MOD_SAT.get(acord.get(DTV_MODULATION, 0), 0)
    sis_e2  = SIS_LAMEDB.get(sistem, 1)
    pilot   = PILOT_SAT.get(acord.get(DTV_PILOT, 2), 2)
    rolloff = ROLLOFF_SAT.get(acord.get(DTV_ROLLOFF, 0), 0)

    # MIS/PLS (DVB-S2 MultiStream, DVB-S2X)
    is_id    = acord.get(DTV_STREAM_ID_SAT)      # None = nu e multistream
    pls_code = acord.get(DTV_SCRAMBLING_SEQUENCE_INDEX, 0) or 0
    pls_mode = 0   # ROOT=0 (implicit); GOLD=1, ZADOFF-CHU=2

    # T2-MI (DVB-T2 incapsulat in transponder satelit — plugin propriu HdsT2mi)
    # Conventie interna: is_id > 255 inseamna T2-MI (plp_id in biti 8-15, pid in 0-7)
    t2mi_plp_id = None
    t2mi_pid    = None
    if is_id is not None and is_id > 255:
        t2mi_plp_id = (is_id >> 8) & 0xFF
        t2mi_pid    = is_id & 0xFF
        is_id = None

    # NS enigma2: bits 31-16 = pozitia orbitala (East pozitiv; West = 65536 - abs*10)
    if pozitie is not None:
        ns = (pozitie & 0xFFFF) << 16
    else:
        ns = NS_SAT_NECUNOSCUT | (_crc16('%d:%d:%d' % (frecv_rf, sr, pol_gasit)) & 0xFFFF)

    return {
        'fel':         's',
        'ns':          ns,
        'frecventa':   frecv_rf,        # kHz RF absolut
        'sr':          int(sr),
        'pol':         pol_gasit,       # 0=H, 1=V, 2=L, 3=R
        'fec':         fec,
        'pozitie':     pozitie or 0,
        'inversiune':  inversiune,
        'sistem':      sis_e2,          # 0=DVB-S, 1=DVB-S2, 2=DVB-S2X, 3=TURBO
        'modulatie':   mod,
        'rolloff':     rolloff,
        'pilot':       pilot,
        'is_id':       is_id,           # None sau int (MIS IS-ID)
        'pls_code':    pls_code,        # 0 sau codul Gold sequence
        'pls_mode':    pls_mode,        # 0=ROOT, 1=GOLD, 2=ZADOFF
        't2mi_plp_id': t2mi_plp_id,    # None sau PLP ID pentru T2-MI
        't2mi_pid':    t2mi_pid,        # None sau PID T2-MI
    }


def _crc16(text):
    c = 0xFFFF
    for b in bytearray(text.encode('utf-8')):
        c ^= b << 8
        for _i in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def _fe_text_sat(p):
    """Genereaza linia de parametri satelit pentru lamedb4/5.
    Format DVB-S:  s freq_khz:sr:pol:fec:pos:inv:flags
    Format DVB-S2: s freq_khz:sr:pol:fec:pos:inv:flags:sys:mod:rolloff:pilot[,MIS/PLS:...][,T2MI:...]
    Pozitia (pos) in lamedb: East=pozitiv (ex. 192 = 19.2E), West=negativ (ex. -50 = 5W).
    Nota: enigma2 stocheaza West ca valoare negativa in parti[:4], nu ca two's complement."""
    # Pozitia in format lamedb: East > 0, West < 0
    # enigma2 foloseste int cu semn in lamedb (ex. -50 pentru 5W)
    pos = p['pozitie']
    if pos > 32767:            # two's complement 16 bit → negativ = West
        pos = pos - 65536
    baza = 's %d:%d:%d:%d:%d:%d:0' % (
        p['frecventa'], p['sr'], p['pol'], p['fec'], pos, p['inversiune'])
    # DVB-S simplu (sistem=0): nu adauga campuri extra
    if p['sistem'] == 0 and p.get('is_id') is None and p.get('t2mi_plp_id') is None:
        return baza
    # DVB-S2 / DVB-S2X / TURBO / ISDB-S: adauga :sys:mod:rolloff:pilot
    baza += ':%d:%d:%d:%d' % (p['sistem'], p['modulatie'], p['rolloff'], p['pilot'])
    # Suffix MIS/PLS (DVB-S2 MultiStream, DVB-S2X)
    if p.get('is_id') is not None:
        baza += ',MIS/PLS:%d:%d:%d' % (p['is_id'], p.get('pls_code', 0), p.get('pls_mode', 0))
    # Suffix T2-MI (plugin propriu HdsT2mi)
    if p.get('t2mi_plp_id') is not None:
        baza += ',T2MI:%d:%d' % (p['t2mi_plp_id'], p.get('t2mi_pid', 4096))
    return baza


def _fe_text(p):
    if p['fel'] == 'c':
        return 'c %d:%d:%d:%d:%d:0:%d' % (p['frecventa'], p['sr'], p['inversiune'],
                                            p['modulatie'], p['fec'], p['sistem'])
    if p['fel'] == 's':
        return _fe_text_sat(p)
    return 't %d:%d:%d:%d:%d:%d:%d:%d:%d:0:%d:%d' % (p['frecventa'], p['banda'], p['hp'], p['lp'],
                                                       p['modulatie'], p['transmisie'], p['garda'],
                                                       p['ierarhie'], p['inversiune'],
                                                       p['sistem'], p['plp'])



_SERIE_SID = [int(time.time()) % 2000]   # numarul sesiunii in acest proces: pornit la intamplare, ca sa nu nimereasca un serviciu ramas in lamedb de la un proces mai vechi


def serie_noua():
    """Seria urmatorului serviciu temporar. enigma2 tine in memorie cache-ul de PID-uri al unui serviciu cu aceeasi referinta si
    NU il inlocuieste cand lista se reincarca (eDVBDB::addService ignora referintele existente): fara un SID nou pentru fiecare set
    de PID-uri, a doua sesiune pe acelasi transponder primea PID-urile primeia (canalele urmatoare ramaneau fara imagine)."""
    _SERIE_SID[0] = (_SERIE_SID[0] + 1) % 2700
    return _SERIE_SID[0]


def intrare(slot, param, piduri, serie=0):
    """Serviciul temporar pentru un tuner. piduri: cel mult MAX_PIDURI, 0-8191. serie: vezi serie_noua()."""
    piduri = sorted(set(int(x) for x in piduri))
    if not piduri or len(piduri) > MAX_PIDURI or piduri[0] < 0 or piduri[-1] > 8191:
        raise ValueError('piduri %r' % (piduri,))
    fe = _fe_text(param)
    tsid = _crc16('tp:' + fe) or 1
    sid = SID_BAZA + int(slot) + 16 * int(serie)
    ns = param['ns']
    return {'slot': slot, 'fe': fe, 'ns': ns, 'tsid': tsid, 'onid': ONID, 'sid': sid, 'piduri': piduri, 'serie': int(serie),
            'nume': 'HDSatelit Tuner %d' % slot,
            'ref': '1:0:1:%X:%X:%X:%X:0:0:0:' % (sid, tsid, ONID, ns)}


def bloc_transponder4(x):
    return ['%08x:%04x:%04x' % (x['ns'], x['tsid'], x['onid']), '\t' + x['fe'], '/']


def _cache(x, lat):
    return ''.join(',c:%02d%0*x' % (slot, lat, (pid << 16) if slot == SLOT_DEPLASAT else pid)
                   for slot, pid in zip(SLOTURI_CACHE, x['piduri']))


def bloc_serviciu4(x):
    return ['%04x:%08x:%04x:%04x:1:0:0' % (x['sid'], x['ns'], x['tsid'], x['onid']), x['nume'],
            'p:%s%s,f:04' % (FURNIZOR, _cache(x, 4))]


def linie_transponder5(x):
    return 't:%08x:%04x:%04x,%s' % (x['ns'], x['tsid'], x['onid'], x['fe'].replace(' ', ':', 1))


def linie_serviciu5(x):
    return 's:%04x:%08x:%04x:%04x:1:0:0,"%s",p:%s%s,f:4' % (x['sid'], x['ns'], x['tsid'], x['onid'], x['nume'],
                                                           FURNIZOR, _cache(x, 1))


# ---------------------------------------------------------------- lamedb (4)
class Stricat(ValueError):
    pass


def desparte4(text):
    """-> (antet, transpondere[[3 randuri]], servicii[[3 randuri]], coada). Ridica Stricat."""
    randuri = text.split('\n')
    if randuri and randuri[-1] == '':
        randuri.pop()
    if not randuri or randuri[0].strip() != 'eDVB services /4/':
        raise Stricat('antet necunoscut')
    i = 1
    if i >= len(randuri) or randuri[i] != 'transponders':
        raise Stricat('lipseste transponders')
    i += 1
    tp = []
    while i < len(randuri) and randuri[i] != 'end':
        if i + 2 >= len(randuri) or randuri[i + 2] != '/' or not randuri[i + 1].startswith('\t'):
            raise Stricat('bloc de transponder stricat la randul %d' % (i + 1))
        tp.append(randuri[i:i + 3])
        i += 3
    if i >= len(randuri):
        raise Stricat('lipseste end dupa transpondere')
    i += 1
    if i >= len(randuri) or randuri[i] != 'services':
        raise Stricat('lipseste services')
    i += 1
    sv = []
    while i < len(randuri) and randuri[i] != 'end':
        if i + 2 >= len(randuri):
            raise Stricat('bloc de serviciu taiat la randul %d' % (i + 1))
        if len(randuri[i].split(':')) < 6:
            raise Stricat('cheie de serviciu stricata la randul %d' % (i + 1))
        sv.append(randuri[i:i + 3])
        i += 3
    if i >= len(randuri):
        raise Stricat('lipseste end dupa servicii')
    return randuri[0], tp, sv, randuri[i + 1:]


def _al_nostru4(bloc):
    r = bloc[2]
    return r == 'p:' + FURNIZOR or r.startswith('p:%s,' % FURNIZOR)


def _sid4(bloc):
    try:
        return int(bloc[0].split(':')[0], 16)
    except ValueError:
        return -1


def _cheie_tp_din_serviciu4(cheie):
    parti = cheie.split(':')
    return '%s:%s:%s' % (parti[1].lower(), parti[2].lower(), parti[3].lower())


def compune4(text, puse, scoase):
    """puse: intrarile de scris; scoase: SID-urile noastre de scos (pe langa cele din puse). None = toate."""
    antet, tp, sv, coada = desparte4(text)
    sid_scoase = None if scoase is None else set(scoase) | set(x['sid'] for x in puse)
    ramase = [b for b in sv if not (_al_nostru4(b) and (sid_scoase is None or _sid4(b) in sid_scoase))]
    folosite = set(_cheie_tp_din_serviciu4(b[0]) for b in ramase)
    noi_tp = [bloc_transponder4(x) for x in puse]
    chei_noi = set(b[0].lower() for b in noi_tp)
    tp_pastrate = []
    for b in tp:
        k = b[0].lower()
        if k in chei_noi or (k.endswith(':%04x' % ONID) and k not in folosite):
            continue
        tp_pastrate.append(b)
    if not puse and len(ramase) == len(sv) and len(tp_pastrate) == len(tp):
        return text
    randuri = [antet, 'transponders']
    for b in tp_pastrate + noi_tp:
        randuri += b
    randuri += ['end', 'services']
    for b in ramase + [bloc_serviciu4(x) for x in puse]:
        randuri += b
    randuri += ['end'] + coada
    return '\n'.join(randuri) + '\n'


def compune5(text, puse, scoase):
    """Pastreaza ordinea si forma tuturor randurilor straine (inclusiv comentariile de la coada); ale noastre
    noi intra dupa ultimul rand t:, respectiv dupa ultimul rand s:. Fara nimic de pus sau de scos: acelasi text."""
    randuri = text.split('\n')
    if randuri and randuri[-1] == '':
        randuri.pop()
    if not randuri or not randuri[0].startswith('eDVB services /5/'):
        raise Stricat('antet lamedb5 necunoscut')
    sid_scoase = None if scoase is None else set(scoase) | set(x['sid'] for x in puse)
    scoase_idx = set()
    folosite = set()
    for i, r in enumerate(randuri):
        if i == 0 or not r.startswith('s:'):
            continue
        if (',p:%s,' % FURNIZOR) in r or r.endswith(',p:%s' % FURNIZOR):
            try:
                sid = int(r[2:].split(':', 1)[0], 16)
            except ValueError:
                sid = -1
            if sid_scoase is None or sid in sid_scoase:
                scoase_idx.add(i)
                continue
        parti = r[2:].split(',', 1)[0].split(':')
        if len(parti) >= 4:
            folosite.add('%s:%s:%s' % (parti[1].lower(), parti[2].lower(), parti[3].lower()))
    chei_noi = set(linie_transponder5(x).split(',', 1)[0][2:] for x in puse)
    for i, r in enumerate(randuri):
        if i and r.startswith('t:'):
            k = r[2:].split(',', 1)[0].lower()
            if k in chei_noi or (k.endswith(':%04x' % ONID) and k not in folosite):
                scoase_idx.add(i)
    if not puse and not scoase_idx:
        return text
    ultim_t = ultim_s = None
    pastrate = []
    for i, r in enumerate(randuri):
        if i in scoase_idx:
            continue
        pastrate.append(r)
        if i and r.startswith('t:'):
            ultim_t = len(pastrate)
        elif i and r.startswith('s:'):
            ultim_s = len(pastrate)
    noi_t = [linie_transponder5(x) for x in puse]
    noi_s = [linie_serviciu5(x) for x in puse]
    if ultim_s is None:
        ultim_s = len(pastrate)
    pastrate[ultim_s:ultim_s] = noi_s
    if ultim_t is None:
        ultim_t = min([j for j, r in enumerate(pastrate) if j and r.startswith('s:')] or [len(pastrate)])
    elif ultim_t > ultim_s:
        ultim_t += len(noi_s)
    pastrate[ultim_t:ultim_t] = noi_t
    return '\n'.join(pastrate) + '\n'


# ---------------------------------------------------------------- scriere
def _citeste(cale):
    """latin-1: fiecare octet devine un caracter si inapoi, fara pierderi, pe Python 2 si 3 (numele din lamedb
    pot fi UTF-8 sau altceva; noi scriem doar ASCII)."""
    try:
        with open(cale, 'rb') as f:
            return f.read().decode('latin-1')
    except (IOError, OSError):
        return None


def _octeti(text):
    return text.encode('latin-1')


def _scrie(cale, vechi, nou):
    scrie_atomic(cale + '.hds-copie', _octeti(vechi), 0o644)
    scrie_atomic(cale, _octeti(nou), 0o644)


def actualizeaza(puse, scoase, cale4=CALE4, cale5=CALE5):
    """Pune intrarile `puse` si scoate SID-urile `scoase` (None = toate ale noastre). Nu arunca.
    -> {'schimbat': bool, 'eroare': text sau None}"""
    rez = {'schimbat': False, 'eroare': None}
    try:
        vechi4 = _citeste(cale4)
        if vechi4 is None:
            rez['eroare'] = 'lamedb lipseste'
            return rez
        try:
            nou4 = compune4(vechi4, puse, scoase)
        except Stricat as e:
            rez['eroare'] = 'lamedb nu se intelege (%s), nu il ating' % e
            jurnal.noteaza(ET, rez['eroare'])
            return rez
        if nou4 != vechi4:
            _scrie(cale4, vechi4, nou4)
            rez['schimbat'] = True
        vechi5 = _citeste(cale5)
        if vechi5 is not None:
            try:
                nou5 = compune5(vechi5, puse, scoase)
                if nou5 != vechi5:
                    _scrie(cale5, vechi5, nou5)
                    rez['schimbat'] = True
            except Stricat as e:
                jurnal.noteaza(ET, 'lamedb5 nu se intelege (%s), nu il ating' % e)
    except Exception as e:
        jurnal.eroare(ET, 'actualizarea lamedb')
        rez['eroare'] = 'eroare interna: %s' % e
    return rez


# ---------------------------------------------------------------- clientul portului 8001
class EroareFlux(Exception):
    pass


class ClientFlux(object):
    """GET http://127.0.0.1:8001/<ref>. Citirea nu blocheaza: citeste(timeout) -> octeti sau None."""

    def __init__(self, adresa, ref, termen=3.0):
        self.octeti = 0
        self._antet = bytearray()
        self._inceput = None
        try:
            self.sock = socket.create_connection(adresa, termen)
        except (socket.error, OSError) as e:
            raise EroareFlux('portul 8001 nu raspunde: %s' % e)
        try:
            cerere = 'GET /%s HTTP/1.0\r\nHost: %s\r\nUser-Agent: HdsTunerRetea\r\n\r\n' % (ref, adresa[0])
            self.sock.sendall(cerere.encode('ascii'))
            self.sock.setblocking(False)
            try:
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
            except (socket.error, OSError):
                pass
        except (socket.error, OSError) as e:
            self.inchide()
            raise EroareFlux('cererea spre 8001: %s' % e)

    def fileno(self):
        return self.sock.fileno()

    def citeste(self, timeout, maxim=262144):
        try:
            gata, _s, _e = select.select([self.sock], [], [], timeout)
        except (select.error, OSError, ValueError) as e:
            raise EroareFlux('select: %s' % (e,))
        if not gata:
            return None
        try:
            d = self.sock.recv(maxim)
        except (socket.error, OSError) as e:
            if getattr(e, 'errno', None) in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
                return None
            raise EroareFlux('citirea din 8001: %s' % e)
        if not d:
            if self._antet is None and self._inceput is not None and self._inceput.startswith(b'HTTP/'):
                raise EroareFlux('tunerul_ocupat: enigma2 a raspuns %s'
                                 % bytes(self._inceput.split(b'\r\n')[0]).decode('ascii', 'replace'))
            raise EroareFlux('enigma2 a inchis fluxul dupa %d octeti' % self.octeti)
        if self._antet is not None:
            self._antet.extend(d)
            i = self._antet.find(b'\r\n\r\n')
            if i < 0:
                if len(self._antet) > 8192:
                    raise EroareFlux('antet HTTP prea lung')
                return None
            prima = bytes(self._antet[:self._antet.find(b'\r\n')])
            if b' 200' not in prima:
                raise EroareFlux('enigma2 a raspuns %s' % prima.decode('ascii', 'replace'))
            d = bytes(self._antet[i + 4:])
            self._antet = None
            self._inceput = bytearray()
            if not d:
                return None
        if self._inceput is not None:
            # dupa „200" enigma2 poate scrie in corp „HTTP/1.0 400 Bad Request" (tunerul e ocupat): nu e TS
            self._inceput.extend(d)
            if len(self._inceput) < 5:
                return None
            if self._inceput.startswith(b'HTTP/'):
                if len(self._inceput) > 256:
                    raise EroareFlux('raspuns in corp in loc de TS')
                return None
            d = bytes(self._inceput)
            self._inceput = None
        self.octeti += len(d)
        return d

    def inchide(self):
        s, self.sock = getattr(self, 'sock', None), None
        if s is None:
            return
        try:
            s.shutdown(socket.SHUT_RDWR)
        except (socket.error, OSError):
            pass
        try:
            s.close()
        except (socket.error, OSError):
            pass


# ---------------------------------------------------------------- TS: PID-uri si sectiuni
def piduri_din(bucata):
    """PID-urile pachetelor dintr-o bucata aliniata (multiplu de 188)."""
    b1 = bytearray(bucata[1::188])
    b2 = bytearray(bucata[2::188])
    return set(((a & 0x1F) << 8) | b for a, b in zip(b1, b2))


def pastreaza(bucata, permise):
    """Doar pachetele cu PID in `permise` (bucata aliniata)."""
    d = bytearray(bucata)
    parti = []
    for i in range(0, len(d) - 187, 188):
        if (((d[i + 1] & 0x1F) << 8) | d[i + 2]) in permise:
            parti.append(bytes(d[i:i + 188]))
    return b''.join(parti)


class SectiuniDinTS(object):
    """Reasambleaza sectiunile PSI/SI ale unui PID din pachete TS (pointer_field, payload_unit_start, CC)."""
    MAXIM = 8192

    def __init__(self):
        self.tampon = bytearray()
        self.activ = False
        self.cc = None
        self.pierderi = 0

    def pachet(self, p):
        p = bytearray(p)
        if len(p) != 188 or p[0] != 0x47 or p[1] & 0x80:
            self._rupe()
            return []
        afc = (p[3] >> 4) & 3
        cc = p[3] & 0x0F
        if not afc & 1:
            return []
        if self.cc is not None:
            if cc == self.cc:
                return []                         # pachet repetat
            if cc != (self.cc + 1) & 0x0F:
                self.pierderi += 1
                self._rupe()
        self.cc = cc
        inceput = 4
        if afc & 2:
            inceput += 1 + p[4]
        if inceput >= 188:
            return []
        sarcina = p[inceput:]
        iesire = []
        if p[1] & 0x40:
            pointer = sarcina[0]
            if 1 + pointer > len(sarcina):
                self._rupe()
                return []
            if self.activ and pointer:
                self.tampon.extend(sarcina[1:1 + pointer])
                iesire.extend(self._scoate())
            self.tampon = bytearray(sarcina[1 + pointer:])
            self.activ = True
        elif self.activ:
            self.tampon.extend(sarcina)
        else:
            return []
        iesire.extend(self._scoate())
        if len(self.tampon) > self.MAXIM:
            self._rupe()
        return iesire

    def _rupe(self):
        self.tampon = bytearray()
        self.activ = False

    def _scoate(self):
        iesire = []
        t = self.tampon
        while len(t) >= 3:
            if t[0] == 0xFF:
                self._rupe()                      # umplutura: pana la urmatorul inceput
                return iesire
            lungime = 3 + (((t[1] & 0x0F) << 8) | t[2])
            if len(t) < lungime:
                break
            iesire.append(bytes(t[:lungime]))
            del t[:lungime]
        return iesire


# ---------------------------------------------------------------- harta transponderului (PAT, CAT, PMT)
TIPURI_VIDEO = frozenset([0x01, 0x02, 0x10, 0x1B, 0x24, 0x42, 0xD1, 0xEA])
TIPURI_AUDIO = frozenset([0x03, 0x04, 0x0F, 0x11, 0x1C, 0x81, 0x87])


def _piduri_ca(d, inceput, sfarsit):
    """PID-urile din descriptorii CA (0x09) dintre inceput si sfarsit. Datele CA trec ca date (contract 9.6)."""
    rez = []
    i = inceput
    while i + 2 <= sfarsit:
        eticheta, lungime = d[i], d[i + 1]
        if i + 2 + lungime > sfarsit:
            break
        if eticheta == 0x09 and lungime >= 4:
            rez.append(((d[i + 4] & 0x1F) << 8) | d[i + 5])
        i += 2 + lungime
    return rez


class HartaTransponder(object):
    """Ce stim despre transponder din sectiunile care trec oricum. Nu arunca: o sectiune stricata se ignora."""

    def __init__(self):
        self.programe = {}                 # numar program -> PID PMT
        self.nit = None
        self.pmt = {}                      # PID PMT -> {'program', 'pcr', 'es': [(tip, pid)], 'ca': [pid]}
        self.emm = set()
        self.vazut_pat = False
        self.vazut_cat = False
        self._versiune_pat = None

    def sectiune(self, pid, sectiune):
        """-> True daca harta s-a schimbat."""
        try:
            d = bytearray(sectiune)
            if len(d) < 12:
                return False
            lungime = 3 + (((d[1] & 0x0F) << 8) | d[2])
            if lungime > len(d) or lungime < 12:
                return False
            sfarsit = lungime - 4
            tabel = d[0]
            if pid == 0 and tabel == 0x00:
                return self._pat(d, sfarsit)
            if pid == 1 and tabel == 0x01:
                vechi = set(self.emm)
                self.emm.update(_piduri_ca(d, 8, sfarsit))
                nou = not self.vazut_cat or self.emm != vechi
                self.vazut_cat = True
                return nou
            if tabel == 0x02 and (pid in self.programe.values() or not self.vazut_pat):
                return self._pmt(pid, d, sfarsit)
        except Exception:
            pass
        return False

    def _pat(self, d, sfarsit):
        versiune = (d[5] >> 1) & 0x1F
        if self._versiune_pat is not None and versiune != self._versiune_pat:
            self.programe = {}
            self.pmt = {}
            self.nit = None
        self._versiune_pat = versiune
        vechi = dict(self.programe)
        i = 8
        while i + 4 <= sfarsit:
            program = (d[i] << 8) | d[i + 1]
            pid = ((d[i + 2] & 0x1F) << 8) | d[i + 3]
            if program == 0:
                self.nit = pid
            else:
                self.programe[program] = pid
            i += 4
        nou = not self.vazut_pat or self.programe != vechi
        self.vazut_pat = True
        return nou

    def _pmt(self, pid, d, sfarsit):
        if len(d) < 16:
            return False
        pcr = ((d[8] & 0x1F) << 8) | d[9]
        info = ((d[10] & 0x0F) << 8) | d[11]
        ca = _piduri_ca(d, 12, min(12 + info, sfarsit))
        es = []
        i = 12 + info
        while i + 5 <= sfarsit:
            tip = d[i]
            pid_es = ((d[i + 1] & 0x1F) << 8) | d[i + 2]
            lung = ((d[i + 3] & 0x0F) << 8) | d[i + 4]
            es.append((tip, pid_es))
            ca.extend(_piduri_ca(d, i + 5, min(i + 5 + lung, sfarsit)))
            i += 5 + lung
        nou = {'program': (d[3] << 8) | d[4], 'pcr': pcr, 'es': es, 'ca': ca}
        schimbat = self.pmt.get(pid) != nou
        self.pmt[pid] = nou
        return schimbat

    def pmturi(self):
        return [self.programe[p] for p in sorted(self.programe)]

    def complet(self):
        return self.vazut_pat and all(p in self.pmt for p in self.programe.values())

    def servicii_cu(self, piduri):
        """PMT-urile serviciilor care au macar un PID din `piduri`, in ordinea programelor."""
        rez = []
        for pmt in self.pmturi() + [p for p in sorted(self.pmt) if p not in self.programe.values()]:
            info = self.pmt.get(pmt)
            if info and any(p in piduri for _t, p in info['es']) and pmt not in rez:
                rez.append(pmt)
        return rez

    def tabele(self):
        """PID-urile de tabele stiute ale transponderului: PSI/SI fix, NIT-ul din PAT si toate PMT-urile."""
        rez = set(PIDURI_PSI)
        rez.update(self.programe.values())
        rez.update(self.pmt)
        if self.nit is not None:
            rez.add(self.nit)
        return rez


def alege_piduri(ts, harta, maxim=MAX_PIDURI, gratuite=PIDURI_GRATUITE):
    """Setul unei sesiuni 8001 (plugin 0.1.3), cel mult `maxim`, fara cele gratuite:
    1. PID-urile TS cerute de PC, in ordinea lor (orice PID cerut la ts, si o tabela, daca PC-ul o vrea ca TS);
    2. restul serviciului lor, din PMT: PCR, toate ES-urile (video, audio, subtitrari, teletext), ECM ca date.
    Nimic altceva: tabelele merg prin sectiuni din demux, iar fluxurile altor servicii ar incarca degeaba procesorul
    receptorului (pluginul le citeste si le arunca). EMM doar daca PC-ul le cere la ts."""
    rez = []
    vazute = set(gratuite)
    tabele = harta.tabele()

    def pune(p, cerut=False):
        if len(rez) < maxim and p not in vazute and 0 <= p < 0x1FFF and (cerut or p not in tabele):
            vazute.add(p)
            rez.append(p)

    for p in ts:
        pune(p, True)
    for pmt in harta.servicii_cu(set(ts)):
        info = harta.pmt[pmt]
        pune(info['pcr'])
        for t, p in info['es']:
            if t in TIPURI_VIDEO or t in TIPURI_AUDIO:
                pune(p)
        for _t, p in info['es']:
            pune(p)
        for p in info['ca']:
            pune(p)
    if not rez:
        # doar PID-uri gratuite cerute: enigma2 vrea macar un PID in cache, altfel cauta PMT
        rez = sorted(set(p for p in ts if 0 <= p < 0x1FFF))[:maxim]
    return rez


# ---------------------------------------------------------------- cand se poate deschide o sesiune 8001
class Poarta8001(object):
    """Regulile de timp pentru sesiunile 8001 ale unui imprumut. Pura: timpul (secunde, monoton) vine din afara.

    - primul acord al imprumutului nu asteapta; dupa o schimbare de transponder, o sesiune se deschide doar dupa
      PAUZA_ACORD_S de acord neschimbat (zapari rapide si scanari nu deschid sesiuni);
    - intre doua deschideri: cel putin INTERVAL_MINIM_S;
    - un PID TS cerut care nu e in sesiune (PC-ul decodeaza alt serviciu) o redeschide doar daca ramane cerut
      LIPSA_STABIL_S si au trecut INTERVAL_LIPSA_S de la ultima deschidere (zaparile prin canale nu deschid nimic);
      sectiunile nu conteaza (plugin 0.1.3: merg din demux);
    - dupa un esec: reincercari la REINCERCARI_S, apoi renunta pana la alt acord."""
    PAUZA_ACORD_S = 2.0
    INTERVAL_MINIM_S = 2.0
    LIPSA_STABIL_S = 1.5
    INTERVAL_LIPSA_S = 5.0
    REINCERCARI_S = (3.0, 6.0, 12.0, 24.0, 48.0)

    def __init__(self):
        self.primul_acord = True
        self.acord_la = None
        self.deschis_la = None
        self.esecuri = 0
        self.reincearca_la = None
        self.renuntat = False
        self.lipsa = {}

    def acord_schimbat(self, acum):
        if self.primul_acord:
            self.primul_acord = False
        else:
            self.acord_la = acum
        self.esecuri = 0
        self.reincearca_la = None
        self.renuntat = False
        self.lipsa = {}

    def poate_deschide(self, acum):
        """-> (True, None) sau (False, motiv)."""
        if self.renuntat:
            return False, 'renuntat_pana_la_alt_acord'
        if self.acord_la is not None and acum - self.acord_la < self.PAUZA_ACORD_S:
            return False, 'acord_recent'
        if self.deschis_la is not None and acum - self.deschis_la < self.INTERVAL_MINIM_S:
            return False, 'prea_des'
        if self.reincearca_la is not None and acum < self.reincearca_la:
            return False, 'asteapta_reincercarea'
        return True, None

    def deschis(self, acum):
        self.deschis_la = acum
        self.lipsa = {}

    def reusit(self):
        self.esecuri = 0
        self.reincearca_la = None

    def esec(self, acum):
        self.esecuri += 1
        if self.esecuri > len(self.REINCERCARI_S):
            self.renuntat = True
            self.reincearca_la = None
        else:
            self.reincearca_la = acum + self.REINCERCARI_S[self.esecuri - 1]

    def lipsesc(self, piduri, acum):
        """piduri: cerute acum si care nu sunt in sesiune. -> True daca e vremea unei sesiuni noi pentru ele."""
        self.lipsa = dict((p, self.lipsa.get(p, acum)) for p in piduri)
        if not self.lipsa:
            return False
        if self.deschis_la is not None and acum - self.deschis_la < self.INTERVAL_LIPSA_S:
            return False
        if not any(acum - t >= self.LIPSA_STABIL_S for t in self.lipsa.values()):
            return False
        return self.poate_deschide(acum)[0]
