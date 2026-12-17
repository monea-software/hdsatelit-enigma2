# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsCautareOarba.py: creierul comun al cautarii oarbe pe satelit, folosit de ecran (Screens/ScanerOarba.py), de
interfata web (HdsWebControl/oarba_web.py) si de probele de pe PC (teste/test_cautare_oarba.py), ca sa nu existe doua
adevaruri.

Scris de la zero.

Cautarea o face CIPUL demodulator, prin programul nostru hds-blindscan (un proces separat, vezi antetul lui
hds-blindscan.c pentru protocol): el cauta singur purtatoarele pe banda data, la orice rata intre 1 si 50 MSym/s, si
scrie transponderele gasite cu frecventa reala pe satelit. Aici sunt:
  - benzile LNB-ului (din oscilatoarele lui, aceleasi ca Components/HdsLnb.oscilatoareKhz) si trecerile cerute
    (banda x polarizare), toate intr-o SINGURA chemare a programului (o singura pornire a cipului);
  - citirea randurilor programului;
  - transponderele cunoscute ale satelitului (satellites.xml): arata ce trebuie sa existe, iar la sfarsit a doua
    trecere cauta NUMAI in ferestre inguste in jurul celor cunoscute pe care prima nu le-a gasit (masurat pe Astra
    19,2E: 89 din 89 cunoscute + 4 noi in ~195 s); dublurile unite;
  - satelitul pe care sta antena, aflat din ce s-a gasit (programul nu misca motorul: cauta unde sta antena);
  - comutatorul DiSEqC / toneburst al satelitului aratat (comutare_din_lnb), dat programului: dupa oprirea canalului
    enigma2 inchide frontend-ul si taie tensiunea LNB-ului, iar comutatorul ramas fara curent porneste pe portul A
    (Wlad, Viper 4K V10, asistenta 499376, 14.11.2026: arata 13E pe B, cauta 4,8E pe A); programul trimite deci
    comanda portului inainte de fiecare trecere, ca enigma2 la acordare;
  - Cautare: o cautare (una singura pe receptor, pornita din ecran sau din web), cu programul pornit printr-un
    'pornitor' dat din afara (pe receptor eConsoleAppContainer, la probe un proces obisnuit);
  - partea de receptor (la sfarsitul fisierului, importurile enigma2 numai la folosire): antena, oprirea si repunerea
    canalului, semnul paznicului, oprirea curata (SIGINT, nu SIGKILL), ServiceScan-ul de la sfarsit.

Nimic din acest fisier nu importa enigma2 la incarcare.
"""
from __future__ import absolute_import, unicode_literals

import bisect
import codecs
import json
import time


def _t(text):
    """Traducerea enigma2 (functia _ din builtins), sau textul insusi (probele de pe PC)."""
    try:
        import builtins
        return builtins._(text)
    except (AttributeError, ImportError, NameError):
        return text


def modul_avansata():
    try:
        from Components import HdsOarbaAvansata
    except ImportError:
        try:
            import HdsOarbaAvansata
        except ImportError:
            # NEU1212A: modulul incarcat singur (probele de pe PC, fara pachetul Components): vecinul din acelasi dosar
            import importlib.util
            import os
            import sys
            cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'HdsOarbaAvansata.py')
            spec = importlib.util.spec_from_file_location('HdsOarbaAvansata', cale)
            HdsOarbaAvansata = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(HdsOarbaAvansata)
            sys.modules['HdsOarbaAvansata'] = HdsOarbaAvansata
    return HdsOarbaAvansata


def N_(text):
    """Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textul se traduce la afisare, cu _t."""
    return text


# ---------------------------------------------------------------- constante
PROGRAM = '/usr/bin/hds-blindscan'
# Vu+ Solo SE (AVL6211): programul inchis al producatorului, nemodificat, din feed (pachetul de mai jos), chemat prin
# Components/HdsOarbaVuplus.py, care vorbeste acelasi protocol ca hds-blindscan; se instaleaza singur la prima cautare
PYTHON = '/usr/bin/python3'
PACHET_VUPLUS = 'vuplus-blindscan-dvbs-utils'
MODELE_VUPLUS = ('solose', 'vusolose')
VUMODEL = '/proc/stb/info/vumodel'
TUNER_USED = '/proc/stb/parameters/tuner_used'

# semnul 'ocupat' al paznicului (Components/HdsPaznic): cuvant scurt, fara spatii
MOTIV_OARBA = 'oarba'
CHEIE_PAZNIC = 'cautare-oarba'
DURATA_OARBA_S = 30 * 60

IF_MIN_KHZ = 950000
IF_MAX_KHZ = 2150000
# benzile LNB-ului se suprapun cu atat de fiecare parte a pragului, ca un transponder de langa prag sa nu cada intre ele
MARGINE_PRAG_KHZ = 20000
# sub atat oscilatorul e de banda C (frecventa reala = LO - IF)
LO_BANDA_C_KHZ = 7500000
# (jos, sus, prag) in kHz: LNB-ul universal, cand setarile antenei nu dau altceva
LNB_UNIVERSAL = (9750000, 10600000, 11700000)

BENZI = ('toata', 'joasa', 'inalta')
POLARIZARI = ('H', 'V', 'L', 'R')         # pozitia = codul enigma2 (Polarisation_Horizontal = 0 ...)
# rata minima: numai filtru la afisare si la 'Scanează canalele' (cipul cauta oricum de la 1 MSym/s in sus si a gasit
# si 0,94 MSym/s pe un V20); 0 = oricare
RATE_MIN = (0, 1000, 2000, 5000)

TIMP_MAX_S = 1500                          # paznicul de timp al programului, pe o chemare (4 treceri: ~190 s masurat)
GRATIE_OPRIRE_S = 90                       # dupa EXIT programul termina felia in curs (cea mai lunga masurata: 42 s)
# estimarea de pe ecran, pe trecere (banda x polarizare), dupa treptele alese; masurat pe Astra 19,2E (4 treceri):
# treapta 1 ~195 s, cu golurile (2) ~430 s, cu golurile de doua ori (3) ~654 s
SECUNDE_PE_TREAPTA = {1: 50, 2: 110, 3: 165}
# cu "Si sub 1 MSym/s" (podeaua coborata, --rata-min sub RATA_MIC_KSYM): masurat pe un SF8008, 19,2E, 4 treceri (WLD, o
# rulare): treapta 1 ~1230 s, 2 ~2340 s, 3 2626 s, fata de ~158 / ~405 / 652 s fara (estimarea spunea "cam 11 minute"
# la amandoua)
SECUNDE_PE_TREAPTA_SUB1 = {1: 310, 2: 585, 3: 660}

# a doua trecere: fereastra in jurul unui transponder cunoscut negasit, ±max(6 MHz, 0,7 x rata)
FEREASTRA_MIN_KHZ = 6000
FEREASTRA_ZECIMI = 7                       # 0,7 x rata, socotit in numere intregi
# si GOLURILE: tot ce nu acopera nicio purtatoare gasita (rata x 1,35, rolloff 0,35) se cauta din nou, in ferestre de
# 40 MHz suprapuse pe jumatate (masurat pe un V20: ferestrele inguste au prins toate ratarile primei treceri); un gol mai
# ingust de 3 MHz nu poate ascunde o purtatoare (1 MSym/s ocupa 1,35 MHz). Daca o trecere a golurilor mai gaseste
# ceva, inca una, cu ferestrele decalate cu 10 MHz (alte margini); cel mult ETAPE_MAX in total.
GOL_MIN_KHZ = 3000
FEREASTRA_GOL_KHZ = 40000
PAS_GOL_KHZ = 20000
MARGINE_GOL_KHZ = 2000
ETAPE_MAX = 3
# programul primeste cel mult 64 de treceri pe chemare (MAX_TRECERI in hds-blindscan.c): ferestrele merg in grupe
TRECERI_PE_CHEMARE = 60
# doua transpondere pe aceeasi polarizare, mai apropiate de max(2 MHz, rata/4), sunt acelasi
TOLERANTA_MIN_KHZ = 2000
# satelitul ales se schimba cu cel aflat numai cand acela se potriveste clar mai bine
POTRIVITE_MIN = 3

# 0.8.0 (BSH1): calea "pasi" a programului, pe tunerele fara cautarea oarba a producatorului (ZGEMMA H8.2H Plus si orice
# tuner de satelit fara biblioteca sau /dev/hife): acordari una dupa alta prin API-ul DVB. Masurat pe H8.2H Plus: o
# acordare se blocheaza in ~0,1 s, una fara nimic se lasa dupa 0,2 s; o rata ceruta prinde rate adevarate de la ea pana la
# ~3% peste, deci listele de mai jos au valori putin sub cele obisnuite (27000 prinde 27500, 21800 prinde 22000, 29200
# prinde 29500-30000). Programul incearca intai transponderele cunoscute ale satelitului, apoi ratele treptei, din pas in
# pas, numai prin locurile in care mai incape o purtatoare; golurile le face el, deci o singura etapa.
FEL_PASI = 'pasi'
RATE_PASI = {
    1: (27000, 21800, 29200),
    2: (27000, 21800, 29200, 23000, 19600, 24400, 25900, 28100, 30300),
    3: (27000, 21800, 29200, 23000, 19600, 24400, 25900, 28100, 30300, 20200, 20800, 21300, 22400, 23700, 25150, 26700,
        27800, 28900, 31200, 32100, 33000, 34000),
}
PASI_SECUNDE_ACORDARE = 0.18            # masurat pe H8.2H Plus: 171 s pentru 933 de acordari (19,2E, treapta 1)
PASI_SECUNDE_CUNOSCUT = 0.15            # un transponder cunoscut (de obicei blocat in ~0,1 s)
PASI_SECUNDE_TRECERE = 1.0              # LNB-ul si comutatorul, pe trecere
PASI_PRINDERE_KHZ = 7000
PASI_PAS_MAX_KHZ = 12000
# paznicul de timp al programului pe calea pasi: estimarea de doua ori, cel putin TIMP_MAX_S, cel mult o ora
PASI_TIMP_MAX_S = 3600
# BSC0512A: in banda C treapta 3 tine pe un tuner lent (avl62x1, 600 ms) ~55-60 min: cel mult doua ore, ca sa nu fie taiata
PASI_TIMP_MAX_C_S = 7200
# BSC0512A (05.12.2026): termenul unei acordari nu mai e fix (hds-blindscan.c, ASTEPTARE_TUNER): pragul tunerului il spune
# sonda programului ("JURNAL pasi-asteptare-ms N"), iar timpii de mai sus, masurati cu 200 ms, se socotesc din el. Pe Novaler
# 4K PRO (avl62x1, banda C pe 3,0E, AS528) blocarea vine in 350-450 ms: cu 200 ms fixe nu se gasea nimic.
PASI_ASTEPTARE_MS = 200                 # termenul cu care s-au masurat timpii de mai sus (si cel al unui tuner necunoscut)
PASI_ASTEPTARE_MAX_MS = 2000            # plafonul programului, si la ratele mici
PASI_CALIBRARE_S = 3 * 1.5              # primele trei cunoscute se asteapta 1,5 s (masoara tunerul), in cel mai rau caz
# programul poate lungi termenul pana la de atatea ori pragul de pornire (hds-blindscan.c, PASI_CRESTERE_MAX): paznicul de
# timp al programului e estimarea (facuta cu pragul) inmultita cu atat, ca o cautare cu termenul lungit sa nu fie taiata
PASI_CRESTERE_MAX = 3
# BSC0512A: in banda C ratele europene de mai sus nu prind aproape nimic (3,0E C: purtatoare de 1-17 MS, 26-30 MS si rate
# neobisnuite ca 16833, 4833, 33900). O rata ceruta prinde rate adevarate de la ea pana la ~3% peste (masurat numai pe
# hi3716), deci toate ratele intre 1 si 45 MS (~130 de rate, fiecare pe toata banda, cu pasi tot mai mici la ratele mici)
# nu incap in timp. In banda C se incearca ratele tipice benzii plus ratele distincte din catalogul satelitului (cele mari
# intai; cele mai mici numai la treptele mai mari). Socotit pe 3,0E C (catalogul de pe receptorul lui Renard, 2 treceri L/R,
# termen 600 ms): o rata de 27-34 MS costa ~2 min pe toata banda, 13-14 MS ~3,5 min, 7 MS ~11 min, 6 MS ~15 min, 4,4 MS
# ~33 min, 3,3 MS ~74 min, 2,5 MS ~160 min; deci sub 5 MS raman numai cunoscutele satelitului (incercate oricum intai, la
# frecventa si rata lor): treapta 1 ~20 min, 2 ~35 min, 3 ~60 min.
RATE_PASI_C = {
    1: (29200, 28100, 27000, 26000),
    2: (29200, 28100, 27000, 26000, 14000, 13000),
    3: (29200, 28100, 27000, 26000, 14000, 13000, 7000, 6000),
}
# de la ce rata (kSym/s) intra in pasi ratele catalogului satelitului, pe treapta, in banda C
RATA_CATALOG_MIN_C = {1: 10000, 2: 7000, 3: 5000}

# sistemul transponderului nu vine de la cip (masurat: frecventa, rata, polarizarea si calitatea, atat); pentru
# 'Scanează canalele' un transponder nou merge ca DVB-S cu FEC si modulatia Auto, singura forma primita de nucleu fara
# FEC stiut (ScanerSatelit.motiv_refuz); cele cunoscute merg cu datele lor din satellites.xml
SISTEM_DVB_S, SISTEM_DVB_S2 = 0, 1
FEC_AUTO, MODULATIE_QPSK = 0, 1

# fazele cautarii
NIMIC, CAUTA, A_DOUA, OPRESTE, GATA, OPRIT, EROARE = 'nimic', 'cauta', 'a_doua', 'opreste', 'gata', 'oprit', 'eroare'
# 0.7.7 (M30): la antena cu motor, rotirea spre satelitul ales, inaintea programului
ROTIRE = 'rotire'
IN_CURS = (ROTIRE, CAUTA, A_DOUA, OPRESTE)

# codurile scurte ale programului -> ce afla omul (fara amanunte interne pe televizor)
MESAJE_EROARE = {
    'frontend-ocupat': N_('Tunerul de satelit e folosit acum (o înregistrare sau alt ecran). Încearcă după ce se '
                          'eliberează.'),
    'alt-proces': N_('O căutare oarbă e deja în curs pe acest receptor.'),
    'placa-necunoscuta': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'proc-tuner-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'biblioteca-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'simboluri-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'tuner-used-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'blocat': N_('Tunerul nu a mai răspuns, așa că am oprit căutarea.'),
}
MESAJ_EROARE_ALTA = N_('Căutarea nu a putut porni.')
CALE_JURNAL = '/home/root/logs/hds-blindscan.log'


# ---------------------------------------------------------------- frecventa si benzile LNB-ului
def e_banda_c(lo_khz):
    return int(lo_khz) < LO_BANDA_C_KHZ


def real_din_if(if_khz, lo_khz):
    """Frecventa reala pe satelit (kHz): LO + IF in banda Ku, LO - IF in banda C."""
    return int(lo_khz) - int(if_khz) if e_banda_c(lo_khz) else int(lo_khz) + int(if_khz)


def if_din_real(real_khz, lo_khz):
    return int(lo_khz) - int(real_khz) if e_banda_c(lo_khz) else int(real_khz) - int(lo_khz)


def _banda(cheie, lo, ton, if_start, if_stop):
    a, b = real_din_if(if_start, lo), real_din_if(if_stop, lo)
    return {'cheie': cheie, 'lo': int(lo), 'ton': int(ton), 'if_start': int(if_start), 'if_stop': int(if_stop),
            'real_start': min(a, b), 'real_stop': max(a, b)}


def benzi_lnb(osc=None):
    """Benzile pe care le poate cauta LNB-ul, din oscilatoarele lui (jos, sus, prag) in kHz (None = universal).
    Doua oscilatoare: banda joasa (ton oprit) pana la prag + 20 MHz si banda inalta (ton pornit) de la prag - 20 MHz,
    fiecare taiata la ce primeste tunerul (IF 950-2150 MHz); universal: joasa IF 950-1970, inalta IF 1080-2150. Un
    oscilator (sau pragul peste banda): o singura banda, IF 950-2150."""
    jos, sus, prag = (int(x) for x in (osc or LNB_UNIVERSAL))
    if jos <= 0 or sus <= 0:
        return []
    if getattr(osc, 'dupa_polarizare', False):
        benzi = []
        for pol, lo in ((('H', sus), ('V', jos), ('L', sus), ('R', jos)) if getattr(osc, 'circular', False) else (('H', sus), ('V', jos))):
            b = _banda('unica', lo, 0, IF_MIN_KHZ, IF_MAX_KHZ)
            b['pol'] = pol
            benzi.append(b)
        return benzi
    if jos == sus or prag - jos >= IF_MAX_KHZ or prag <= 0:
        return [_banda('unica', jos, 0, IF_MIN_KHZ, IF_MAX_KHZ)]
    benzi = []
    a, b = IF_MIN_KHZ, min(IF_MAX_KHZ, prag - jos + MARGINE_PRAG_KHZ)
    if a < b:
        benzi.append(_banda('joasa', jos, 0, a, b))
    a, b = max(IF_MIN_KHZ, prag - sus - MARGINE_PRAG_KHZ), IF_MAX_KHZ
    if a < b:
        benzi.append(_banda('inalta', sus, 1, a, b))
    return benzi


def are_doua_benzi(osc=None):
    return not getattr(osc, 'dupa_polarizare', False) and len(benzi_lnb(osc)) > 1


def _banda_polarizare(banda, pol):
    return banda.get('pol', pol) == pol


def benzi_alese(benzi, banda):
    if banda == 'joasa':
        return [b for b in benzi if b['cheie'] in ('joasa', 'unica')]
    if banda == 'inalta':
        return [b for b in benzi if b['cheie'] in ('inalta', 'unica')]
    return list(benzi)


def intervale_din(text):
    """Intervale RF in MHz, libere, cu precizie de un kHz. Nu inverseaza capetele gresite."""
    import re
    from decimal import Decimal
    parti = str(text or '').split(';')
    if not 1 <= len(parti) <= 32:
        raise ValueError()
    rez = []
    for p in parti:
        m = re.fullmatch(r'\s*(\d{1,5}(?:[.,]\d{1,3})?)\s*-\s*(\d{1,5}(?:[.,]\d{1,3})?)\s*', p)
        if m is None:
            raise ValueError()
        a, b = (int(Decimal(v.replace(',', '.')) * 1000) for v in m.groups())
        if not 0 < a < b <= 40000000:
            raise ValueError()
        rez.append((a, b))
    unite = []
    for a, b in sorted(rez):
        if unite and a <= unite[-1][1]:
            unite[-1] = (unite[-1][0], max(b, unite[-1][1]))
        else:
            unite.append((a, b))
    return unite


def benzi_manuale(benzi, text):
    rez = []
    for a, z in intervale_din(text):
        gasit = False
        for b in benzi:
            start, stop = max(a, b['real_start']), min(z, b['real_stop'])
            if start >= stop:
                continue
            i, j = if_din_real(start, b['lo']), if_din_real(stop, b['lo'])
            nou = dict(b, real_start=start, real_stop=stop, if_start=min(i, j), if_stop=max(i, j), manual=True)
            rez.append(nou)
            gasit = True
        if not gasit:
            raise ValueError()
    return rez


def _polarizari(cerute):
    if cerute is None:
        cerute = ['H', 'V']
    rez = []
    for p in cerute:
        if p in POLARIZARI and p not in rez:
            rez.append(p)
    return rez


# ---------------------------------------------------------------- trecerile si chemarea programului
def treceri(cerere, osc=None):
    """Trecerile cautarii din cerere, toate pentru O SINGURA chemare a programului.

    cerere: {"tuner": slot, "banda": 'toata'|'joasa'|'inalta', "polarizari": ['H', 'V']}. osc: (jos, sus, prag) kHz.
    Intoarce {"treceri": [...], "benzi": [...], "polarizari": [...], "argv": [...]} sau {"eroare": text}."""
    benzi = benzi_lnb(osc)
    if not benzi:
        return {'eroare': _t('Oscilatorul LNB-ului nu e cunoscut. Verifică LNB-ul în Configurare LNB.')}
    banda = cerere.get('banda') or 'toata'
    if banda not in BENZI:
        return {'eroare': _t('Bandă necunoscută.')}
    pol = _polarizari(cerere.get('polarizari'))
    if getattr(osc, 'dupa_polarizare', False) and not getattr(osc, 'circular', False):
        pol = [p for p in pol if p in ('H', 'V')]
    if not pol:
        return {'eroare': _t('Alege cel puțin o polarizare.')}
    alese = benzi_alese(benzi, banda)
    if cerere.get('manual'):
        try:
            alese = benzi_manuale(alese, cerere.get('intervale'))
        except ValueError:
            return {'eroare': _t('Scrie intervale din banda LNB-ului, în MHz: 11700-12200; 12500-12700.')}
    av = cerere.get('avansata')
    if av:
        A = modul_avansata()
        try:
            av = A.valideaza(av)
        except (ValueError, KeyError, TypeError):
            return {'eroare': _t('Verifică plajele și filtrele căutării.')}
        alese = A.benzi(av, alese, real_din_if, if_din_real)
        pol = av['polarizari']
        if not alese:
            return {'eroare': _t('Plajele alese nu se suprapun cu banda LNB-ului.')}
    lista = []
    for b in alese:
        for p in pol:
            if not _banda_polarizare(b, p):
                continue
            lista.append({'pol': p, 'cod_pol': POLARIZARI.index(p), 'banda': b['cheie'], 'lo': b['lo'],
                          'ton': b['ton'], 'if_start': b['if_start'], 'if_stop': b['if_stop']})
    tuner = int(cerere.get('tuner') or 0)
    return {'treceri': lista, 'benzi': alese, 'polarizari': pol,
            'argv': argv_program(lista, osc, tuner, cerere.get('timp_max'), cerere.get('vuplus'),
                                 cerere.get('rata_min'), cerere.get('comutare'))}


# commitedDiseqcCommand (NimManager): AA, AB, BA, BB = porturile A..D ale unui comutator DiSEqC 1.0; '240'..'255' = octetul
# comenzii scris de om, trimis asa cum e
PORT_DISEQC = {'AA': 0, 'AB': 1, 'BA': 2, 'BB': 3}
# commandOrder / commandOrder1_0 (NimManager): t = toneburst, c = comanda comisa, u = comanda necomisa; "ct" = ce
# trimitea programul si pana acum (comisa, apoi toneburst)
ORDINI_DISEQC = ('ct', 'tc', 'cut', 'tcu', 'uct', 'tuc')
REPETARI_DISEQC = {'none': 0, 'one': 1, 'two': 2, 'three': 3}
# (config.sec, argument suffix, SEC default). Only overrides travel to C so
# missing/default config preserves the existing blindscan timing and argv.
PAUZE_DISEQC = (
    ('delay_between_diseqc_repeats', 'intre-comenzi', 120),
    ('delay_after_last_diseqc_command', 'dupa-comanda', 50),
    ('delay_after_toneburst', 'dupa-toneburst', 50),
    ('delay_before_sequence_repeat', 'inainte-secventa', 70),
    ('delay_after_change_voltage_before_switch_command', 'dupa-tensiune', 20),
    ('delay_after_enable_voltage_before_switch_command', 'dupa-alimentare', 200),
    ('delay_after_diseqc_reset_cmd', 'dupa-reset', 50),
    ('delay_after_diseqc_peripherial_poweron_cmd', 'dupa-pornire', 150),
    ('delay_after_continuous_tone_disable_before_diseqc', 'dupa-ton-oprit', 25),
    ('delay_after_final_continuous_tone_change', 'dupa-ton', 10),
)


def _pauze_diseqc():
    """Read only the existing SEC config in RAM, tolerating missing fields."""
    try:
        from Components.config import config
        sec = config.sec
    except Exception:
        return {}
    rez = {}
    for nume, argument, implicit in PAUZE_DISEQC:
        try:
            valoare = getattr(sec, nume).value
            if type(valoare) is int and 0 <= valoare <= 9999 and valoare != implicit:
                rez[argument] = valoare
        except Exception:
            continue
    return rez


def _octet_necomis(valoare):
    """uncommittedDiseqcCommand ('0' = nimic, '1'..'16' = intrarea) -> octetul trimis (0xF0 | (intrarea - 1)), ca
    NimManager (setUncommittedCommand); None fara comanda sau la o valoare necunoscuta."""
    try:
        n = int(valoare)
    except (TypeError, ValueError):
        return None
    return 0xF0 | (n - 1) if 1 <= n <= 16 else None


def completeaza_diseqc(nim, slot, model):
    """0.7.8 (D11T4): pune in LNB-urile modelului (Components/HdsLnb.citeste, modul avansat) ce HdsLnb nu citeste si
    trebuie programului pentru DiSEqC 1.1: 'necomis' (octetul comenzii necomise sau None), 'ordine', 'repetari',
    'secventa_dubla', din config.Nims[slot].advanced.lnb[N] (setarile din memorie, fara disc). slot = tunerul cu
    setarile (la tunerul "equal", cel de care tine). Modul simplu nu are aceste comenzi avansate. Pauzele schimbate
    din config.sec se citesc in ambele moduri. O cheie deja pusa nu se schimba; lipsa pastreaza purtarea veche."""
    if not model:
        return model
    pauze = _pauze_diseqc()
    for lnb in model.get('lnburi') or []:
        if lnb.get('diseqc') in ('1_0', '1_1') and pauze:
            lnb.setdefault('pauze', dict(pauze))
    if model.get('mod') != 'advanced':
        return model
    try:
        from Components import HdsLnb
        lnburi_cfg = HdsLnb._copil(HdsLnb._copil(nim.getNimConfig(slot), 'advanced'), 'lnb')
    except Exception as e:
        print('[HdsCautareOarba] setarile DiSEqC ale tunerului %s: %s' % (slot, e))
        return model
    if lnburi_cfg is None:
        return model
    for lnb in model.get('lnburi') or []:
        mod = lnb.get('diseqc')
        if mod not in ('1_0', '1_1') or lnb.get('numar') is None:
            continue
        try:
            sectiune = HdsLnb._copil(lnburi_cfg, str(lnb['numar']))
            if sectiune is None:
                continue
            v = HdsLnb._valoare
            if mod == '1_1':
                lnb.setdefault('necomis', _octet_necomis(v(sectiune, 'uncommittedDiseqcCommand', '0')))
                lnb.setdefault('ordine', v(sectiune, 'commandOrder', 'ct'))
                lnb.setdefault('repetari', REPETARI_DISEQC.get(v(sectiune, 'diseqcRepeats', 'none'), 0))
            else:
                lnb.setdefault('ordine', v(sectiune, 'commandOrder1_0', 'ct'))
                lnb.setdefault('repetari', 0)
            lnb.setdefault('secventa_dubla', bool(v(sectiune, 'sequenceRepeat', False)))
        except Exception as e:
            print('[HdsCautareOarba] setarile DiSEqC ale LNB-ului %s: %s' % (lnb.get('numar'), e))
    return model


def comutare_din_lnb(lnb):
    """Comutarea LNB-ului unui satelit (Components/HdsLnb: modul simplu si cel avansat dau acelasi dictionar) ->
    {'port': 0-3} sau {'octet': 0xF0-0xFF} si/sau {'toneburst': 'A'|'B'}; None cand nu e nimic de comutat (un singur
    LNB, motor sau Unicable: acolo programul nu trimite nimic, ca pana acum).
    0.7.8 (D11T4), din completeaza_diseqc: la DiSEqC 1.1 si 'necomis' (octetul comenzii necomise), 'repetari' (1-3);
    la 1.0 si 1.1 'ordine' (cand nu e "ct"), 'secventa_dubla' si 'pauze'. Fara ele, exact ca pana acum."""
    if not lnb or lnb.get('diseqc') in (None, '', 'none', '1_2'):
        return None
    rez = {}
    comanda = str(lnb.get('comanda') or 'none')
    if comanda in PORT_DISEQC:
        rez['port'] = PORT_DISEQC[comanda]
    elif comanda.isdigit() and 0xF0 <= int(comanda) <= 0xFF:
        rez['octet'] = int(comanda)
    if lnb.get('diseqc') == '1_1' and isinstance(lnb.get('necomis'), int) and 0xF0 <= lnb['necomis'] <= 0xFF:
        rez['necomis'] = lnb['necomis']
    if lnb.get('toneburst') in ('A', 'B'):
        rez['toneburst'] = lnb['toneburst']
    if not rez:
        return None
    if lnb.get('ordine') in ORDINI_DISEQC and lnb['ordine'] != 'ct':
        rez['ordine'] = lnb['ordine']
    if lnb.get('diseqc') == '1_1' and lnb.get('repetari') in (1, 2, 3):
        rez['repetari'] = lnb['repetari']
    if lnb.get('secventa_dubla') is True:
        rez['secventa_dubla'] = True
    if isinstance(lnb.get('pauze'), dict):
        rez['pauze'] = dict(lnb['pauze'])
    return rez


def argv_comutare(comutare):
    """Argumentele comutarii pentru hds-blindscan (numai programul nostru, nu adaptorul Vu+). Argumentele DiSEqC 1.1
    si ale ordinii apar numai cand comutarea le are (altfel argv-ul e cel de pana acum)."""
    if not comutare:
        return []
    argv = []
    if comutare.get('port') in (0, 1, 2, 3):
        argv += ['--diseqc-port', str(int(comutare['port']))]
    elif isinstance(comutare.get('octet'), int) and 0xF0 <= comutare['octet'] <= 0xFF:
        argv += ['--diseqc-octet', str(int(comutare['octet']))]
    if isinstance(comutare.get('necomis'), int) and 0xF0 <= comutare['necomis'] <= 0xFF:
        argv += ['--diseqc-necomis', str(int(comutare['necomis']))]
    if comutare.get('toneburst') in ('A', 'B'):
        argv += ['--toneburst', comutare['toneburst']]
    if comutare.get('ordine') in ORDINI_DISEQC and comutare['ordine'] != 'ct':
        argv += ['--diseqc-ordine', comutare['ordine']]
    if comutare.get('repetari') in (1, 2, 3):
        argv += ['--diseqc-repetari', str(int(comutare['repetari']))]
    if comutare.get('secventa_dubla') is True:
        argv += ['--diseqc-secventa-dubla']
    pauze = comutare.get('pauze')
    if isinstance(pauze, dict):
        for _nume, argument, _implicit in PAUZE_DISEQC:
            valoare = pauze.get(argument)
            if type(valoare) is int and 0 <= valoare <= 9999:
                argv += ['--diseqc-pauza-' + argument, str(valoare)]
    return argv


# ---------------------------------------------------------------- satelitul ales in ecran (0.7.7, WLD)
def _lnb_fix(lnb):
    """LNB-ul la care programul ajunge fara sa miste antena: nu cel al motorului (DiSEqC 1.2 sau "toti satelitii") si nu
    Unicable (cautarea oarba nu merge prin el)."""
    return bool(lnb) and not lnb.get('toti') and lnb.get('diseqc') != '1_2' and lnb.get('tip') != 'unicable'


def alegeri_satelit(modele, slot_acum, poz_acum, cu_comanda=True):
    """Satelitii randului "Satelit" al cautarii oarbe -> [(pozitie, slot)], in ordinea tunerelor si a porturilor.

    De ce: Wlad (forum 948 #2339/#2359, Amiko Viper 4K V10, comutator DiSEqC A=4,8E, B=13E, C=19,2E, D=4W): pana in
    0.7.6 se cauta numai pe satelitul canalului pornit, iar pentru altul trebuia pornit intai un canal de pe el.
    modele: [(slot, modelul tunerului din Components/HdsLnb.citeste)], tunerul cautarii intai. Intra satelitii la care
    programul ajunge fara sa miste antena: serviti de un LNB fix (_lnb_fix), pe un tuner cu un singur LNB (nimic de
    comutat) sau cu comutarea stiuta (comutare_din_lnb: portul DiSEqC 1.0, octetul scris de om, toneburst), pe care
    hds-blindscan o trimite inainte de fiecare trecere; DiSEqC 1.1 pe un tuner cu mai multe LNB-uri numai cand comanda
    necomisa e citita (completeaza_diseqc pune cheia 'necomis'; 0.7.8, D11T4), altfel numai pe un tuner cu un singur
    LNB, ca pana acum. cu_comanda=False (adaptorul Vu+, care nu trimite DiSEqC): numai
    tunerele cu un singur LNB. Pozitia de acum (poz_acum pe slot_acum; None = nestiuta: motor sau mai multi sateliti
    fara canal de satelit pornit) e mereu in lista, cu tunerul cautarii, ca implicitul sa ramana cautarea de pana
    acum; cand nu e printre cei fixi (motorul), e prima."""
    rez, vazute = [], set()
    for slot, model in modele or []:
        model = model or {}
        if model.get('motiv'):
            continue
        lnburi = list(model.get('lnburi') or [])
        # satelitul e al primului LNB anume care il are (ca HdsLnb.lnbPentruSatelit); "toti satelitii" nu intra
        al_cui = {}
        for i, lnb in enumerate(lnburi):
            if not lnb.get('toti'):
                for p in lnb.get('sateliti') or []:
                    al_cui.setdefault(p, i)
        for i, lnb in enumerate(lnburi):
            if not _lnb_fix(lnb):
                continue
            # DiSEqC 1.1 poate cere si comanda necomisa: pe un tuner cu mai multe LNB-uri numai cand e citita din setari
            nestiut_11 = lnb.get('diseqc') == '1_1' and 'necomis' not in lnb
            if len(lnburi) > 1 and (nestiut_11 or not (cu_comanda and comutare_din_lnb(lnb))):
                continue
            for p in lnb.get('sateliti') or []:
                if al_cui.get(p) == i and p not in vazute:
                    vazute.add(p)
                    rez.append((int(p), slot))
    if poz_acum in vazute:
        rez = [(p, slot_acum if p == poz_acum else s) for p, s in rez]
    else:
        rez.insert(0, (poz_acum, slot_acum))
    return rez


def text_cerere(cerere, orbpos):
    """Randul 'cerere' din jurnalul cautarii: tuner=N pozitie=P comutare=port:2 (sau nimic) vuplus=da|nu."""
    cerere = cerere or {}
    comutare = cerere.get('comutare') or {}
    text = ','.join('%s:%s' % (k, comutare[k]) for k in sorted(comutare)) or 'nimic'
    return 'tuner=%s pozitie=%s comutare=%s vuplus=%s' % (cerere.get('tuner') or 0, orbpos, text,
                                                          'da' if cerere.get('vuplus') else 'nu')


def prag_rata(rata_min=0, tuner=''):
    """Podeaua efectiva in kSym/s. Oricare pastreaza limita programului, 1 MSym/s."""
    cerut = int(rata_min or 0) or RATA_MIC_KSYM
    return max(800 if 'AVL62' in str(tuner).upper() else 100, cerut)


def peste_prag(lista, rata_min=0, tuner=''):
    prag = prag_rata(rata_min, tuner) * 1000
    return [tp for tp in lista if int(tp.get('symbol_rate') or 0) >= prag]


def argv_program(lista, osc=None, tuner=0, timp_max=None, vuplus=None, rata_min=0, comutare=None, pasi=None):
    """Chemarea programului pentru trecerile date: oscilatoarele in MHz, fiecare trecere 'POL,TON,START,STOP'.
    vuplus: {'adaptor', 'program', 'i2c'} pe Vu+ Solo SE (vezi vuplus_pentru): acelasi protocol, prin HdsOarbaVuplus.
    comutare: comutare_din_lnb() a satelitului aratat (portul DiSEqC / toneburst), trimisa de program inainte de
    fiecare trecere."""
    jos, sus, _prag = (int(x) for x in (osc or LNB_UNIVERSAL))
    standard = bool(vuplus and vuplus.get('standard'))
    if standard:
        from Components.HdsOarbaVuplus import rate_standard
        argv = [PYTHON, vuplus['adaptor'], '--standard', '1', '--frontend', vuplus['frontend'],
                '--rata-min', str(max(100, int(rata_min or 1000))),
                '--rate', ','.join(str(r) for r in (pasi or {}).get('rate_avansata') or rate_standard((pasi or {}).get('trepte', 3)))]
        if comutare:
            argv += ['--comutare', json.dumps(comutare, separators=(',', ':'))]
    elif vuplus:
        argv = [PYTHON, vuplus['adaptor'], '--program', vuplus['program'], '--i2c', str(int(vuplus['i2c'])),
                '--rata-min', str(max(1, int(rata_min or 0) // 1000))]
        if vuplus.get('frontend'):
            argv += ['--frontend', vuplus['frontend']]
    else:
        argv = [PROGRAM]
        # Limita aleasa merge si la program; zero pastreaza podeaua lui de 1000 kSym/s.
        if int(rata_min or 0) > 0:
            argv += ['--rata-min', str(int(rata_min))]
    argv += ['--tuner', str(int(tuner)), '--lo-jos', str(jos // 1000), '--lo-sus', str(sus // 1000),
             '--timp-max', str(int(timp_max or TIMP_MAX_S))]
    if getattr(osc, 'dupa_polarizare', False):
        argv += ['--lo-circular', '1'] if getattr(osc, 'circular', False) else ['--lo-polarizare', '1']
    if not vuplus:
        argv += argv_comutare(comutare)
    for t in lista:
        argv += ['--trecere', '%s,%d,%d,%d' % (t['pol'], t['ton'], t['if_start'], t['if_stop'])]
    # 0.8.0 (BSH1): calea pasi: ratele treptei si cunoscutele satelitului (incercate intai), numai pe tunerele ei
    if pasi and (not vuplus or standard):
        if not standard:
            argv += ['--rate', ','.join(str(int(r)) for r in pasi.get('rate') or RATE_PASI[1])]
        for tp in pasi.get('cunoscute') or []:
            r = int(tp.get('symbol_rate') or 0) // 1000
            if prag_rata(rata_min) <= r <= 70000 and 1000000 <= int(tp['frequency']) <= 30000000:
                cun = '%d,%d,%s' % (int(tp['frequency']), r, POLARIZARI[int(tp['polarisation']) % 4])
                coduri = tuple(_cod_catalog(tp, k) for k in PARAMETRI_CUNOSCUT)
                if not standard and coduri[0] >= 0:
                    # BSC0512A: si parametrii din catalog (sistemul, modulatia, FEC, roll-off, pilotul; -1 nestiut), ca
                    # programul sa acordeze ca enigma2 (AS554: 4007/4024/3831/4004 L ratate cu acordarea automata);
                    # fara sistemul stiut si la adaptorul Vu+ ramane forma veche
                    cun += ',%d,%d,%d,%d,%d' % coduri
                argv += ['--cunoscut', cun]
    return argv


# BSC0512A: parametrii unei cunoscute dati programului, in codurile enigma2, cu marginile primite de el
PARAMETRI_CUNOSCUT = (('system', 0, 1), ('modulation', 0, 5), ('fec', 0, 15), ('rolloff', 0, 3), ('pilot', 0, 2))


def _cod_catalog(tp, cheie):
    nume, jos, sus = cheie
    try:
        v = int(tp.get(nume))
    except (TypeError, ValueError):
        return -1
    return v if jos <= v <= sus else -1


def estimare_s(nr_treceri, trepte=3, rata_min=0, tuner=''):
    """Cat dureaza cautarea, dupa treceri, trepte si rata minima aleasa (sub 1 MSym/s e de ~4 ori mai lunga)."""
    try:
        sub1 = 0 < int(rata_min or 0) < RATA_MIC_KSYM
    except (TypeError, ValueError):
        sub1 = False
    tabel = SECUNDE_PE_TREAPTA_SUB1 if sub1 else SECUNDE_PE_TREAPTA
    secunde = tabel.get(int(trepte), tabel[3])
    if 'AVL62' in str(tuner).upper():
        # AS174: patru treceri, 432 s; o trecere 95-127 s. Fara schimbarea treptei alese.
        secunde = max(secunde, {1: 127, 2: 254, 3: 381}.get(int(trepte), 381))
    return int(nr_treceri) * secunde


def _prindere_khz(r):
    return min(PASI_PRINDERE_KHZ, int(r) * 3 // 10)


def _pas_pasi_khz(r):
    p = 2 * _prindere_khz(r)
    p = p - 1000 if p > 1500 else 500
    return min(PASI_PAS_MAX_KHZ, p)


def banda_c_in(lista):
    """BSC0512A: trecerile sunt toate in banda C (oscilatorul sub 7,5 GHz)."""
    return bool(lista) and all(e_banda_c(t['lo']) for t in lista)


def rate_pasi(trepte, lista=None, cunoscute=None):
    """Ratele (kSym/s) incercate din pas in pas, in ordinea data programului. In banda Ku ratele treptei (RATE_PASI), ca
    pana acum; in banda C (BSC0512A) ratele tipice benzii (RATE_PASI_C) si ratele distincte ale catalogului satelitului
    (cunoscute, de la RATA_CATALOG_MIN_C in sus), fiecare ceruta cu 1% sub ea, cele mari intai."""
    t = trepte_din(trepte)
    if not banda_c_in(lista):
        return RATE_PASI.get(t, RATE_PASI[3])
    rate = list(RATE_PASI_C[t])
    prag = RATA_CATALOG_MIN_C[t]
    for tp in sorted(cunoscute or [], key=lambda x: -int(x.get('symbol_rate') or 0)):
        r = int(tp.get('symbol_rate') or 0) // 1000
        if r < prag or r > 45000 or any(x <= r <= x * 103 // 100 for x in rate):
            continue
        rate.append(r * 99 // 100)
    return tuple(sorted(set(rate), reverse=True)[:64])


def asteptare_pasi_ms(r, asteptare_ms=None):
    """Termenul unei acordari la rata r (kSym/s), ca asteptare_ms() din hds-blindscan.c: baza la 10 MS si peste, mai lung
    la ratele mici, cel mult PASI_ASTEPTARE_MAX_MS."""
    baza = int(asteptare_ms or PASI_ASTEPTARE_MS)
    ms = baza if int(r) >= 10000 else baza * 10000 // max(1, int(r))
    return min(ms, PASI_ASTEPTARE_MAX_MS)


def _acordari_pe_rata(lista, cunoscute, rate):
    n_cun, pe_rata = 0, {}
    for t in lista or []:
        lo = int(t['lo'])
        a0, a1 = int(t['if_start']), int(t['if_stop'])
        ocupat = []
        for tp in cunoscute or []:
            if POLARIZARI[int(tp['polarisation']) % 4] != t['pol']:
                continue
            i = if_din_real(int(tp['frequency']), lo)
            if a0 <= i <= a1:
                n_cun += 1
                j = int(tp.get('symbol_rate') or 0) // 2000
                ocupat.append((i - j, i + j))
        ocupat.sort()
        goluri_if, cur = [], a0
        for x, y in ocupat:
            if x > cur:
                goluri_if.append((cur, x))
            cur = max(cur, y)
        if a1 > cur:
            goluri_if.append((cur, a1))
        for r in rate:
            j, p, pas = int(r) * 9 // 20, _prindere_khz(r), _pas_pasi_khz(r)
            for x, y in goluri_if:
                loc = (y - x) - 2 * j
                if loc < 0:
                    continue
                pe_rata[r] = pe_rata.get(r, 0) + (loc + 2 * p) // pas + 1
    return n_cun, pe_rata


def acordari_pasi(lista, cunoscute=None, trepte=3, rate=None):
    """0.8.0 (BSH1): cate acordari face programul pe calea pasi, cu cunoscutele satelitului presupuse active (ocupa loc):
    (cunoscute incercate, acordari pe rate). Ca merita() din hds-blindscan.c, pe golurile dintre cunoscute: o purtatoare
    de rata r incape intr-un gol de cel putin 0,9 x r, iar golul se strabate din pas in pas. rate: lista data programului
    (implicit rate_pasi pentru treapta, banda trecerilor si cunoscute)."""
    if rate is None:
        rate = rate_pasi(trepte, lista, cunoscute)
    n_cun, pe_rata = _acordari_pe_rata(lista, cunoscute, rate)
    return n_cun, sum(pe_rata.values())


def estimare_pasi_s(lista, cunoscute=None, trepte=3, rate=None, asteptare_ms=None):
    """0.8.0 (BSH1): cat dureaza cautarea pe pasi, in secunde (estimarea de pe ecran, din acordarile socotite).
    BSC0512A: fiecare acordare costa cat termenul ei (asteptare_ms = pragul tunerului spus de sonda; la 200 ms si rate de
    la 10 MS in sus, ca pana acum, 0,18 s), iar ratele sunt cele date programului (rate_pasi, si in banda C)."""
    if rate is None:
        rate = rate_pasi(trepte, lista, cunoscute)
    n_cun, pe_rata = _acordari_pe_rata(lista, cunoscute, rate)
    baza = int(asteptare_ms or PASI_ASTEPTARE_MS)
    echivalent = sum(n * asteptare_pasi_ms(r, baza) for r, n in pe_rata.items()) / float(PASI_ASTEPTARE_MS)
    return int(len(lista or []) * PASI_SECUNDE_TRECERE + n_cun * PASI_SECUNDE_CUNOSCUT * max(1.0, baza / 200.0) +
               echivalent * PASI_SECUNDE_ACORDARE)


# BSC0512A (05.12.2026): polarizarea circulara. Satelitii cu L/R (banda C pe 3,0E si altii) cadeau toti: fereastra avea numai
# H/V, deci cunoscutele L/R erau taiate (in_benzi, "cunoscute 0") si purtatoarele gasite se scriau H/V. L se acordeaza cu
# tensiunea lui H (18 V), R cu a lui V (13 V), ca enigma2 (lib/dvb/sec.cpp) si programul (pune_lnb); deci trecerile raman
# doua pe banda, numai eticheta lor se potriveste cu catalogul satelitului: "ambele" inseamna perechea satelitului, iar in
# fereastra randul spune "circulara" cand "ambele" trece pe L si R (catalogul n-are H si V, dar are L si R).
PERECHE_POL = {'H': 'L', 'V': 'R', 'L': 'H', 'R': 'V'}
ALEGERI_POL_CIRCULARE = (('ambele', N_('Circulară stângă și dreaptă')), ('H', N_('Numai circulară stângă')),
                         ('V', N_('Numai circulară dreaptă')))


def polarizari_catalog(cunoscute):
    """Literele polarizarilor din catalogul satelitului (cunoscute in forma scanerului)."""
    return set(POLARIZARI[int(tp.get('polarisation') or 0) % 4] for tp in cunoscute or [])


def e_circular(cunoscute):
    """Satelitul e circular: "ambele" trece pe L si R (aceeasi regula ca polarizari_potrivite, ca randul ferestrei si
    cautarea sa spuna acelasi lucru si pe un catalog amestecat)."""
    return polarizari_potrivite(['H', 'V'], cunoscute) == ['L', 'R']


def polarizari_potrivite(cerute, cunoscute):
    """Polarizarile cerute, puse pe cele ale satelitului: o polarizare pe care catalogul nu o are, dar are perechea ei de
    aceeasi tensiune (H-L, V-R), trece pe pereche. Fara catalog sau cand satelitul o are, ramane cum a fost ceruta."""
    are = polarizari_catalog(cunoscute)
    rez = []
    for p in _polarizari(cerute):
        q = PERECHE_POL[p] if are and p not in are and PERECHE_POL[p] in are else p
        if q not in rez:
            rez.append(q)
    return rez


_CATALOG_POL = {}


def alegeri_polarizari(antena=None):
    """Randul "Polarizarile" (ecranul si pagina web): pe un satelit circular aceleasi valori ('ambele', 'H', 'V') se numesc
    circulara stanga si dreapta; altfel ca pana acum."""
    poz = (antena or {}).get('pozitie')
    if poz is not None:
        if poz not in _CATALOG_POL:
            _CATALOG_POL[poz] = e_circular(_cunoscute_pentru(poz))
        if _CATALOG_POL[poz]:
            return [(c, _t(n)) for c, n in ALEGERI_POL_CIRCULARE]
    return alegeri_traduse('polarizari')


def text_rotire(secunde):
    """Cat poate dura rotirea antenei, ca la scanarile prin satelit ("30 de secunde", "un minut": ScanerSatelit)."""
    secunde = int(secunde or 0) or 60
    try:
        from Screens import ScanerSatelit as S
        return S.text_durata(secunde)
    except Exception:
        return text_durata(secunde)


def text_durata(secunde):
    """'cam un minut' / 'cam 4 minute' (la singular fara cifra)."""
    minute = max(1, (int(secunde) + 59) // 60)
    return _t('cam un minut') if minute == 1 else _t('cam %d minute') % minute


# ---------------------------------------------------------------- alegerile omului (aceleasi pe televizor si in web)
ALEGERI = {
    'golire': (('no', N_('Nu')), ('yes', N_('Da')), ('yes_hold_feeds', N_('Da (păstrează sursele)'))),
    'curata': (('0', N_('Nu')), ('1', N_('Da'))),
    'banda': (('toata', N_('Toată banda (joasă și înaltă)')), ('joasa', N_('Numai banda joasă')),
              ('inalta', N_('Numai banda înaltă'))),
    'polarizari': (('ambele', N_('Orizontală și verticală')), ('H', N_('Numai orizontală')),
                   ('V', N_('Numai verticală'))),
    # '100': si ratele sub 1 MSym/s (Silviu, SF8008: 285 kSym/s pe 19,2E), numai pe tunerele care le declara; mai lent
    'rata_min': (('0', N_('Oricare')), ('100', N_('Și sub 1 MSym/s (mai lent)')), ('1000', N_('1 MSym/s')),
                 ('2000', N_('2 MSym/s')), ('5000', N_('5 MSym/s'))),
    # treptele: omul alege cat de amanuntit; implicit cea mai sigura
    'trepte': (('1', N_('1: toată banda o dată')), ('2', N_('2: și golurile benzii')),
               ('3', N_('3: golurile de două ori'))),
}
# ce face treapta aleasa, pe scurt, sub alegeri
TEXTE_TREPTE = {
    1: N_('Treapta 1: toată banda o dată, apoi numai unde lipsește un transponder cunoscut.'),
    2: N_('Treapta 2: și toate golurile benzii, căutate din nou în ferestre înguste.'),
    3: N_('Treapta 3: golurile încă o dată, cu alte margini. Cea mai sigură și cea mai lungă.'),
}
# 0.8.0 (BSH1): pe un tuner fara cautarea oarba a producatorului treptele inseamna cate rate se incearca
TEXTE_TREPTE_PASI = {
    1: N_('Treapta 1: transponderele cunoscute, apoi ratele cele mai folosite (27500, 22000, 30000).'),
    2: N_('Treapta 2: și alte șase rate obișnuite, între 20000 și 31000.'),
    3: N_('Treapta 3: aproape toate ratele între 19600 și 34000. Cea mai sigură și cea mai lungă.'),
}
# BSC0512A: in banda C ratele sunt altele (RATE_PASI_C si catalogul satelitului)
TEXTE_TREPTE_PASI_C = {
    1: N_('Treapta 1: transponderele cunoscute, apoi ratele mari din banda C (26000-30000) și ale satelitului peste 10000.'),
    2: N_('Treapta 2: și ratele 13000-14400 și ale satelitului peste 7000.'),
    3: N_('Treapta 3: și ratele 6000-7200 și ale satelitului peste 5000. Cea mai sigură și cea mai lungă.'),
}
TEXT_PASI = N_('Tunerul acestui receptor nu are căutare oarbă proprie, așa că o fac pas cu pas.')
TEXT_DRIVER = N_('Tunerul declară căutare oarbă proprie. Încerc driverul și fără catalog; dacă nu găsește purtătoare, continui pas cu pas.')
# sub aceasta rata (kSym/s) cautarea oarba cere programului podeaua coborata (--rata-min)
RATA_MIC_KSYM = 1000
# ultimele alegeri, cat merge interfata (ecranul si pagina web pornesc de la ele)
ULTIMELE = {'banda': 'toata', 'polarizari': 'ambele', 'rata_min': '0', 'trepte': '3', 'golire': 'no', 'curata': '0',
            'manual': '0', 'intervale': ''}
ALEGERI['manual'] = (('0', N_('Nu')), ('1', N_('Da')))


def alegeri_traduse(cheie):
    return [(c, _t(n)) for c, n in ALEGERI[cheie]]


def valoare_buna(cheie, valoare):
    if cheie == 'intervale':
        return isinstance(valoare, str) and len(valoare) <= 2048
    return valoare in [c for c, _n in ALEGERI.get(cheie, ())]


def cerere_din(config):
    """Alegerile (ecranul sau pagina web) -> cererea cautarii (treceri). 0.7.7 (WLD): config['pozitie'] = satelitul ales
    in randul "Satelit" (pozitia_din), dus in cerere ca porneste_pe_receptor sa-l dea lui antena()."""
    pol = config.get('polarizari') or 'ambele'
    rez = {'banda': config.get('banda') or 'toata', 'polarizari': ['H', 'V'] if pol == 'ambele' else [pol],
           'rata_min': int(config.get('rata_min') or 0), 'trepte': trepte_din(config.get('trepte')),
           'golire': config.get('golire', 'no')}
    rez['curata'] = str(config.get('curata', '0')) == '1'
    rez['manual'] = str(config.get('manual', '0')) == '1'
    rez['intervale'] = str(config.get('intervale', ''))
    poz = pozitie_din(config.get('pozitie'))
    if poz is not None:
        rez['pozitie'] = poz
    A = modul_avansata()
    av = A.citeste()
    if av['activ']:
        rez.update(avansata=av, polarizari=av['polarizari'], rata_min=av['rata_min'], trepte=A.MODURI[av['mod']])
    return rez


def pozitie_din(valoare):
    """Satelitul ales (pozitia orbitala in zecimi de grad, 0-3599) din ecran sau din pagina web; None = niciunul ales
    (gol, nestiut), adica satelitul de pana acum: cel pe care sta antena (al canalului pornit)."""
    try:
        poz = int(valoare)
    except (TypeError, ValueError):
        return None
    return poz if 0 <= poz < 3600 else None


def trepte_din(valoare):
    try:
        return max(1, min(3, int(valoare)))
    except (TypeError, ValueError):
        return 3


def text_satelit(antena):
    return antena.get('nume') or _t('cel pe care stă antena acum')


def text_previzualizare(antena, config):
    """Ce se va cauta si cat dureaza, sau de ce nu se poate (acelasi text pe televizor si in pagina)."""
    if antena.get('motiv'):
        return antena['motiv']
    cerere = cerere_din(config)
    # BSC0512A: pe un satelit circular "ambele" inseamna L si R (aceleasi treceri, alta eticheta)
    catalog = _cunoscute_pentru(antena.get('pozitie'))
    cerere['polarizari'] = polarizari_potrivite(cerere['polarizari'], catalog)
    pregatit = treceri(cerere, antena.get('osc'))
    if pregatit.get('eroare'):
        return pregatit['eroare']
    n = len(pregatit['treceri'])
    trepte = trepte_din(config.get('trepte'))
    if (antena.get('vuplus') or {}).get('standard'):
        text = _t(N_('Căutare prin acord DVB, cel mult %s. La limita de timp păstrezi rezultatele parțiale. '
                     'Sunt afișate numai purtătoarele prinse de tuner.')) % text_durata(PASI_TIMP_MAX_S)
    elif antena.get('fel') == FEL_PASI:
        # 0.8.0 (BSH1): durata socotita din acordari, cu cunoscutele satelitului
        cunoscute = cunoscute_in_cautare([] if str(config.get('curata', '0')) == '1' else catalog, pregatit['benzi'],
                                         pregatit['polarizari'])
        text = _t('Treceri (bandă × polarizare): %d. Durata: %s.') % (
            n, text_durata(estimare_pasi_s(pregatit['treceri'], cunoscute, trepte,
                                           asteptare_ms=antena.get('asteptare_ms'))))
        trepte_text = TEXTE_TREPTE_PASI_C if banda_c_in(pregatit['treceri']) else TEXTE_TREPTE_PASI
        text += ' ' + _t(trepte_text[trepte]) + ' ' + _t(TEXT_DRIVER if antena.get('driver_oarba') else TEXT_PASI)
    else:
        text = _t('Treceri (bandă × polarizare): %d. Durata: %s.') % (
            n, text_durata(estimare_s(n, trepte, config.get('rata_min'), antena.get('tuner_descriere', ''))))
        text += ' ' + _t(TEXTE_TREPTE[trepte])
    if str(config.get('curata', '0')) == '1':
        text += ' ' + _t(N_('Căutare oarbă curată: numai purtătoarele măsurate, fără catalog. Ratele sub 1 MSym/s se caută numai dacă le alegi separat.'))
    # 0.7.7 (WLD): satelitii din spatele unui comutator se aleg in randul "Satelit"; nota ramane la motor (antena nu se
    # roteste) si cand niciun alt satelit nu se poate alege (comutare necunoscuta, adaptorul Vu+)
    # 0.7.7 (M30): la motor satelitul se alege si el in rand; antena se roteste inainte de cautare
    if antena.get('rotire'):
        text += ' ' + _t('Antena se rotește spre %s (până la %s).') % (antena.get('nume') or text_satelit({}),
                                                                       text_rotire(antena.get('secunde_rotire')))
    elif len(antena.get('sateliti') or []) > 1 and len(antena.get('alegeri') or []) < 2:
        text += ' ' + _t('Antena nu se mișcă: pentru alt satelit, pornește întâi un canal de pe el.')
    if config.get('golire') in ('yes', 'yes_hold_feeds'):
        text += ' ' + _t('La scanarea canalelor se înlocuiește lista veche numai de pe satelitul căutat.')
    return text


# ---------------------------------------------------------------- transponderele: aceleasi, cunoscute, negasite
def toleranta_khz(a, b):
    rate = [int(x.get('symbol_rate') or 0) for x in (a, b) if int(x.get('symbol_rate') or 0) > 0]
    r = min(rate) if rate else 0
    if 0 < r < 4000000:
        return max(50, r // 2000)
    return max(TOLERANTA_MIN_KHZ, r // 4000)


def la_fel(a, b):
    """Potriveste polarizarea, rata si frecventa; pastreaza purtatoarele inguste vecine."""
    ra, rb = int(a.get('symbol_rate') or 0), int(b.get('symbol_rate') or 0)
    if a.get('driver_centru_if') and b.get('driver_centru_if'):
        r = min(ra, rb)
        return r > 0 and int(a['polarisation']) == int(b['polarisation']) and \
            abs(ra - rb) * 100 <= r and abs(int(a['frequency']) - int(b['frequency'])) * 100000 < r * 135
    if ra > 0 and rb > 0 and abs(ra - rb) > max(100000, min(ra, rb) // 10):
        return False
    return int(a['polarisation']) == int(b['polarisation']) and \
        abs(int(a['frequency']) - int(b['frequency'])) <= toleranta_khz(a, b)


def corecteaza_circular(tp, osc, catalog):
    """Perechea masurata cu LO5150 se reclasifica numai cu sprijinul catalogului R."""
    if not getattr(osc, 'circular', False) or int(tp['polarisation']) != 2:
        return tp
    if any(la_fel(tp, c) for c in catalog):
        return tp
    candidat = dict(tp, frequency=int(tp['frequency']) + 600000, polarisation=3)
    if any(la_fel(candidat, c) for c in catalog):
        return candidat
    return tp


class _Index(object):
    """Cautare rapida 'e in lista?' (pe receptor: ~100 de sateliti x ~100 de transpondere)."""

    def __init__(self, lista):
        self._pe_pol = {}
        for t in lista:
            self._pe_pol.setdefault(int(t['polarisation']), []).append(t)
        self._chei = {}
        for p, l in self._pe_pol.items():
            l.sort(key=lambda x: int(x['frequency']))
            self._chei[p] = [int(x['frequency']) for x in l]

    def gaseste(self, tp):
        p = int(tp['polarisation'])
        chei = self._chei.get(p)
        if not chei:
            return None
        f = int(tp['frequency'])
        i = bisect.bisect_left(chei, f - 13000)    # toleranta cea mai mare: 50 MSym/s / 4 = 12,5 MHz
        lista = self._pe_pol[p]
        cel_mai_bun, dif = None, None
        while i < len(chei) and chei[i] <= f + 13000:
            if la_fel(tp, lista[i]):
                d = abs(chei[i] - f)
                if dif is None or d < dif:
                    cel_mai_bun, dif = lista[i], d
            i += 1
        return cel_mai_bun


def in_benzi(tp, benzi, polarizari):
    """Transponderul cade in benzile si polarizarile cautate (la cel putin 2 MHz de margine)."""
    if POLARIZARI[int(tp['polarisation']) % 4] not in polarizari:
        return False
    f = int(tp['frequency'])
    pol = POLARIZARI[int(tp['polarisation']) % 4]
    return any(_banda_polarizare(b, pol) and
               b['real_start'] + (0 if b.get('manual') else 2000) <= f <=
               b['real_stop'] - (0 if b.get('manual') else 2000) for b in benzi)


def cunoscute_in_cautare(cunoscute, benzi, polarizari):
    """Cunoscutele (dict-uri in forma scanerului) care cad in ce se cauta, fara dubluri, dupa frecventa."""
    rez = []
    for tp in sorted(cunoscute or [], key=lambda x: (int(x['frequency']), int(x['polarisation']))):
        if in_benzi(tp, benzi, polarizari) and not any(la_fel(tp, r) for r in rez[-4:]):
            rez.append(tp)
    return rez


# BSC0512A (AS554): aceeasi purtatoare vazuta si pe polarizarea circulara pereche (scurgerea dintre L si R): la +-r/2 si
# rata +-2% de una gasita pe cealalta polarizare. Se tine una singura: cea cu calitatea mai buna cu cel putin
# CALITATE_SCURGERE (pe 0-255, ca programul); o cunoscuta din catalog pe polarizarea ei se tine mereu. Numai L-R: in Ku
# liniar exista transpondere reale pe aceeasi frecventa si rata pe H si pe V.
CALITATE_SCURGERE = 24


def geaman_pol(tp, gasite):
    """Indexul purtatoarei din gasite de pe polarizarea pereche care e probabil aceeasi cu tp, sau None."""
    pol = int(tp['polarisation']) % 4
    if pol < 2:
        return None
    f, r = int(tp['frequency']), int(tp.get('symbol_rate') or 0)
    for i, g in enumerate(gasite):
        if int(g['polarisation']) % 4 != pol ^ 1:
            continue
        rg = int(g.get('symbol_rate') or 0)
        rm = max(r, rg)
        if rm > 0 and 2 * abs(int(g['frequency']) - f) <= rm // 1000 and abs(r - rg) * 50 <= rm:
            return i
    return None


def negasite(cunoscute, gasite):
    idx = _Index(gasite)
    return [c for c in cunoscute if idx.gaseste(c) is None]


def ferestre_a_doua(lipsa, benzi):
    """A doua trecere: fereastra ±max(6 MHz, 0,7 x rata) in jurul fiecarui cunoscut negasit, in IF-ul benzii lui,
    taiata la 950-2150; ferestrele care se ating (aceeasi polarizare, aceeasi banda) unite. Intoarce trecerile."""
    pe_cheie = {}
    for tp in lipsa:
        f = int(tp['frequency'])
        # banda in care transponderul sta cel mai departe de margini (in suprapunerea de la prag, oricare)
        pol = POLARIZARI[int(tp['polarisation']) % 4]
        potrivite = [b for b in benzi if _banda_polarizare(b, pol) and b['real_start'] <= f <= b['real_stop']]
        if not potrivite:
            continue
        b = max(potrivite, key=lambda x: min(f - x['real_start'], x['real_stop'] - f))
        jumatate = max(FEREASTRA_MIN_KHZ, int(tp.get('symbol_rate') or 0) * FEREASTRA_ZECIMI // 10000)
        a1, a2 = if_din_real(f - jumatate, b['lo']), if_din_real(f + jumatate, b['lo'])
        a, c = max(IF_MIN_KHZ, min(a1, a2)), min(IF_MAX_KHZ, max(a1, a2))
        if a >= c:
            continue
        pol = POLARIZARI[int(tp['polarisation']) % 4]
        pe_cheie.setdefault((b['cheie'], pol), (b, []))[1].append((a, c))
    rez = []
    for (cheie, pol), (b, intervale) in sorted(pe_cheie.items()):
        unite = []
        for a, c in sorted(intervale):
            if unite and a <= unite[-1][1]:
                unite[-1] = (unite[-1][0], max(unite[-1][1], c))
            else:
                unite.append((a, c))
        for a, c in unite:
            rez.append({'pol': pol, 'cod_pol': POLARIZARI.index(pol), 'banda': cheie, 'lo': b['lo'], 'ton': b['ton'],
                        'if_start': a, 'if_stop': c})
    return rez


def jumatate_ocupata_khz(tp):
    """Jumatate din latimea ocupata de purtatoare: rata x 1,35 / 2 (rolloff 0,35), in kHz; cel putin 0,7 MHz."""
    return max(700, int(tp.get('symbol_rate') or 0) * 27 // 40000)


def goluri(gasite, benzi, polarizari):
    """Locurile din benzile si polarizarile cautate pe care nu le acopera nicio purtatoare gasita: [(banda, pol,
    real_start, real_stop)] in kHz, numai cele mai late de GOL_MIN_KHZ."""
    rez = []
    for b in benzi:
        for pol in polarizari:
            if not _banda_polarizare(b, pol):
                continue
            cod = POLARIZARI.index(pol)
            ocupat = sorted((int(t['frequency']) - jumatate_ocupata_khz(t), int(t['frequency']) + jumatate_ocupata_khz(t))
                            for t in gasite if int(t['polarisation']) == cod)
            cur = b['real_start']
            for a, c in ocupat:
                if c <= cur:
                    continue
                if a - cur >= GOL_MIN_KHZ and a > cur:
                    rez.append((b, pol, cur, min(a, b['real_stop'])))
                cur = max(cur, c)
                if cur >= b['real_stop']:
                    break
            if b['real_stop'] - cur >= GOL_MIN_KHZ:
                rez.append((b, pol, cur, b['real_stop']))
    return [g for g in rez if g[3] - g[2] >= GOL_MIN_KHZ]


def ferestre_goluri(lista_goluri, decalaj_khz=0):
    """Trecerile care acopera golurile: ferestre de FEREASTRA_GOL_KHZ, din PAS_GOL_KHZ in PAS_GOL_KHZ (fiecare loc vazut
    de doua ori, cu margini diferite), cu MARGINE_GOL_KHZ peste purtatoarele vecine, in IF-ul benzii, taiate la
    950-2150 MHz. decalaj_khz muta inceputul ferestrelor (a treia trecere)."""
    rez = []
    vazute = set()
    for b, pol, a, c in lista_goluri:
        a, c = a - MARGINE_GOL_KHZ, c + MARGINE_GOL_KHZ
        if c - a <= FEREASTRA_GOL_KHZ:
            bucati = [(a, c)]
        else:
            bucati = []
            x = a - (decalaj_khz % PAS_GOL_KHZ if decalaj_khz else 0)
            while x < c:
                bucati.append((max(a, x), min(c, x + FEREASTRA_GOL_KHZ)))
                if x + FEREASTRA_GOL_KHZ >= c:
                    break
                x += PAS_GOL_KHZ
        for r1, r2 in bucati:
            i1, i2 = if_din_real(r1, b['lo']), if_din_real(r2, b['lo'])
            s, e = max(IF_MIN_KHZ, b['if_start'], min(i1, i2)), min(IF_MAX_KHZ, b['if_stop'], max(i1, i2))
            if e - s < GOL_MIN_KHZ or (b['cheie'], pol, s, e) in vazute:
                continue
            vazute.add((b['cheie'], pol, s, e))
            rez.append({'pol': pol, 'cod_pol': POLARIZARI.index(pol), 'banda': b['cheie'], 'lo': b['lo'],
                        'ton': b['ton'], 'if_start': s, 'if_stop': e})
    return rez


def treceri_etapa(etapa, cunoscute, gasite, benzi, polarizari):
    """Trecerile etapei 2 (ferestrele cunoscutelor negasite + toate golurile) sau 3 (golurile ramase, cu ferestrele
    decalate), in ordinea benzii, a polarizarii si a frecventei (cat mai putine comutari ale LNB-ului)."""
    lista = []
    if etapa == 2:
        lista += ferestre_a_doua(negasite(cunoscute, gasite), benzi)
    lista += ferestre_goluri(goluri(gasite, benzi, polarizari), PAS_GOL_KHZ // 2 if etapa >= 3 else 0)
    ordine = dict((b['cheie'], i) for i, b in enumerate(benzi))
    lista.sort(key=lambda t: (ordine.get(t['banda'], 0), t['pol'], t['if_start']))
    # Pastreaza marginile diferite pentru purtatoarele slabe; elimina numai ferestrele identice.
    vazute, unice = set(), []
    for t in lista:
        cheie = (t['pol'], t['ton'], t['lo'], t['if_start'], t['if_stop'])
        if cheie not in vazute:
            vazute.add(cheie)
            unice.append(t)
    return unice


def identifica_satelit(gasite, candidati, ales=None):
    """Satelitul pe care sta antena, din transponderele gasite: cel ale carui cunoscute se potrivesc cu cele mai multe.
    candidati: {pozitie: [cunoscute]}. Intoarce (pozitie, potrivite, clasament [(potrivite, pozitie)]). Satelitul ales
    ramane cand nu e altul clar mai bun (de doua ori mai multe potriviri si cel putin POTRIVITE_MIN)."""
    clasament = []
    for poz, lista in (candidati or {}).items():
        idx = _Index(lista)
        clasament.append((sum(1 for g in gasite if idx.gaseste(g) is not None), poz))
    clasament.sort(key=lambda x: (-x[0], x[1]))
    pe_poz = dict((p, n) for n, p in clasament)
    if not clasament:
        return ales, 0, clasament
    n_bun, poz_bun = clasament[0]
    n_ales = pe_poz.get(ales, 0) if ales is not None else 0
    if ales is not None and (n_bun < POTRIVITE_MIN or n_bun < 2 * max(1, n_ales)):
        return ales, n_ales, clasament
    if n_bun < POTRIVITE_MIN:
        return ales, n_ales, clasament
    return poz_bun, n_bun, clasament


# ---------------------------------------------------------------- citirea randurilor programului
def citeste_eveniment(linie):
    """Un rand al protocolului -> dict cu 'tip' si campurile lui, sau None cand randul nu e al nostru (biblioteca
    platformei scrie si ea pe aceeasi iesire). Tipuri: profil, pornit, trecere, progres, tp, jurnal, gata, oprit,
    eroare, sonda."""
    parti = (linie or '').split()
    if not parti:
        return None
    cap = parti[0]
    try:
        if cap == 'TP' and len(parti) >= 7:
            pol = parti[4]
            if pol not in POLARIZARI:
                return None
            ev = {'tip': 'tp', 'frecventa': int(parti[1]), 'rata_ksym': int(parti[2]), 'sistem': int(parti[3]),
                  'pol': pol, 'if_khz': int(parti[5]), 'calitate': int(parti[6])}
            if len(parti) == 9 and parti[7] == 'DRIVER' and int(parti[8]) > 0:
                ev['driver_centru_if'] = int(parti[8])
            if len(parti) == 13 and parti[7] == 'DVB' and ev['sistem'] in (0, 1):
                valori = [int(x) for x in parti[8:]]
                if (valori[0] in range(10) and valori[1] in (1, 2) and valori[2] in (0, 1, 2)
                        and valori[3] in (0, 1, 2, 3) and valori[4] in (0, 1, 2)):
                    ev['parametri_dvb'] = dict(zip(('fec', 'modulation', 'inversion', 'rolloff', 'pilot'), valori))
                    ev['parametri_dvb']['system'] = ev['sistem']
            return ev
        if cap == 'PROGRES' and len(parti) >= 3:
            return {'tip': 'progres', 'procent': max(0, min(100, int(parti[1]))), 'gasite': int(parti[2])}
        if cap == 'FRECVENTA' and len(parti) == 2:
            return {'tip': 'frecventa', 'khz': int(parti[1])}
        if cap == 'TRECERE' and len(parti) >= 6:
            return {'tip': 'trecere', 'nr': int(parti[1]), 'pol': parti[2], 'ton': int(parti[3]),
                    'if_start': int(parti[4]), 'if_stop': int(parti[5])}
        if cap == 'PORNIT' and len(parti) >= 3:
            return {'tip': 'pornit', 'treceri': int(parti[1]), 'latime_khz': int(parti[2])}
        if cap == 'JURNAL' and len(parti) >= 2:
            return {'tip': 'jurnal', 'cuvant': parti[1], 'valori': parti[2:]}
        if cap in ('GATA', 'OPRIT') and len(parti) >= 3:
            return {'tip': cap.lower(), 'gasite': int(parti[1]), 'durata_ms': int(parti[2])}
        if cap == 'EROARE' and len(parti) >= 2:
            return {'tip': 'eroare', 'cod': parti[1], 'text': ' '.join(parti[2:])}
        if cap == 'SONDA' and len(parti) >= 2:
            return {'tip': 'sonda', 'cod': int(parti[1]), 'text': ' '.join(parti[2:])}
        if cap == 'PROFIL' and len(parti) >= 7:
            return {'tip': 'profil', 'port': int(parti[1]), 'i2c': int(parti[2]), 'adr_demod': parti[3],
                    'tuner': parti[4], 'adr_tuner': parti[5], 'gpio': parti[6]}
    except (ValueError, IndexError):
        return None
    return None


def transponder_gasit(ev, orbpos):
    """Un eveniment 'tp' -> transponderul gasit, in forma scanerului (frequency kHz, symbol_rate Sym/s, polarisation
    0..3), plus calitatea. 0.8.0 (AMR4): si sistemul spus de program ('sistem_cautare': 0 DVB-S, 1 DVB-S2, -1 nestiut;
    pe calea /dev/hife si la adaptorul Vu+ il da cipul, pe calea bibliotecii nu). Extensia DVB a acordului standard
    pastreaza separat parametrii cititi; protocolul vechi ramane fara FEC/modulatie masurate."""
    rez = {'frequency': int(ev['frecventa']), 'symbol_rate': int(ev['rata_ksym']) * 1000,
            'polarisation': POLARIZARI.index(ev['pol']), 'orbital_position': int(orbpos) if orbpos is not None else 0,
            'calitate': int(ev.get('calitate') or 0), 'sistem_cautare': int(ev.get('sistem', -1))}
    if ev.get('parametri_dvb'):
        rez['parametri_cautare'] = dict(ev['parametri_dvb'])
    if ev.get('driver_centru_if'):
        rez['driver_centru_if'] = int(ev['driver_centru_if'])
        rez['driver_if'] = int(ev['if_khz'])
    return rez


def mesaj_eroare(cod):
    return _t(MESAJE_EROARE.get(cod, MESAJ_EROARE_ALTA))


# ---------------------------------------------------------------- lista de la sfarsit
CHEI_SCANARE = ('frequency', 'symbol_rate', 'polarisation', 'fec', 'inversion', 'orbital_position', 'system',
                'modulation', 'rolloff', 'pilot', 'is_id', 'pls_mode', 'pls_code', 't2mi_plp_id', 't2mi_pid')
NIT_INFORMATIV = 128  # eComponentScan.hdsNitInformativ: citire NIT fara extinderea cautarii


def _curat(tp):
    return dict((k, tp[k]) for k in CHEI_SCANARE if k in tp)


def din_cautare(tp, orbpos):
    """Parametrii masurati ai acordului standard, sau forma DVB-S Auto a protocolului vechi fara FEC."""
    rez = {'frequency': int(tp['frequency']), 'symbol_rate': int(tp['symbol_rate']),
            'polarisation': int(tp['polarisation']), 'fec': FEC_AUTO, 'inversion': 2,
            'orbital_position': int(orbpos), 'system': SISTEM_DVB_S, 'modulation': MODULATIE_QPSK, 'rolloff': 0,
            'pilot': 2}
    rez.update(tp.get('parametri_cautare') or {})
    return rez


def masurata(tp, index):
    gasita = index.gaseste(tp)
    if gasita is not None:
        return gasita
    # Catalogul poate avea chiar rata gresita. O singura masuratoare la aceeasi frecventa/polarizare o inlocuieste.
    vecine = [g for g in index._pe_pol.get(int(tp['polarisation']), ())
              if abs(int(g['frequency']) - int(tp['frequency'])) <= 500]
    return vecine[0] if len(vecine) == 1 else None


def randuri(cunoscute, gasite, rata_min=0, gata=False, oprita=False):
    """Lista de pe ecran si din pagina, dupa frecventa: [{"tp", "stare"}], stare = 'gasit' (cunoscut, gasit),
    'nou' (gasit, nu e in lista), 'cunoscut' (inca negasit), la sfarsit 'negasit', iar dupa o cautare oprita
    'neverificat' (poate nu s-a ajuns la el). Cele noi sub rata minima nu se arata."""
    idx = _Index(gasite)
    lipsa = 'neverificat' if oprita else ('negasit' if gata else 'cunoscut')
    rez = []
    for c in cunoscute:
        g = masurata(c, idx)
        if int((g if g is not None else c)['symbol_rate']) < prag_rata(rata_min) * 1000:
            continue
        rez.append({'tp': g if g is not None else c, 'tp_lista': c,
                    'provenienta': 'cautare+lista' if g is not None else 'lista',
                    'stare': 'gasit' if g is not None else lipsa})
    idx_c = _Index([r['tp'] for r in rez])
    for g in gasite:
        if idx_c.gaseste(g) is None and int(g['symbol_rate']) >= prag_rata(rata_min) * 1000:
            rez.append({'tp': g, 'stare': 'nou', 'provenienta': 'cautare'})
    rez.sort(key=lambda r: (int(r['tp']['frequency']), int(r['tp']['polarisation'])))
    return rez


def pentru_scanare(cunoscute, gasite, orbpos, rata_min=0, lasate=()):
    """Ce primeste 'Scanează canalele': cunoscutele si cele noi peste podeaua cautarii.
    Frecventa si rata masurate castiga fata de catalog. Forma scanerului Screens/ScanerSatelit.in_parametri.
    0.8.0 (AMR4): lasate = cheile (cheie_tp) celor noi pe care omul nu le pastreaza in raport; din fabrica niciuna,
    deci lista e cea de pana acum."""
    lasate = set(lasate or ())
    rez = []
    idx_g = _Index(gasite)
    for c in cunoscute:
        tp = _curat(c)
        g = masurata(c, idx_g)
        if g is not None:
            for k in ('frequency', 'symbol_rate', 'polarisation'):
                tp[k] = int(g[k])
            tp.update(g.get('parametri_cautare') or {})
        if int(tp['symbol_rate']) >= prag_rata(rata_min) * 1000:
            rez.append(tp)
    idx_c = _Index(rez)
    for g in gasite:
        if idx_c.gaseste(g) is None and int(g['symbol_rate']) >= prag_rata(rata_min) * 1000 and \
                cheie_tp(g) not in lasate:
            rez.append(din_cautare(g, orbpos))
    for tp in rez:
        tp['orbital_position'] = int(orbpos)
    # Unele drivere lasa FEC_AUTO in readback chiar dupa lock S2. Nu il numim FEC masurat si nu trimitem Auto
    # nucleului care cere FEC real: dam variante legale de acord la aceeasi purtatoare masurata, o singura data in raport.
    de_completat = set(cheie_tp(g) for g in gasite if (g.get('parametri_cautare') or {}).get('system') == 1
                       and (g.get('parametri_cautare') or {}).get('fec') == 0)
    scanare = []
    for tp in rez:
        if cheie_tp(tp) in de_completat and tp.get('system') == 1 and tp.get('fec') == 0:
            variante = (7, 2, 3, 4, 6, 9) if tp.get('modulation') == 2 else (1, 7, 2, 3, 8, 4, 6, 9)
            for fec in variante:
                incercare = dict(tp)
                incercare['fec'] = fec
                scanare.append(incercare)
        else:
            scanare.append(tp)
    return scanare


def text_tp(tp):
    return _t('%d MHz, %s, %d kSym/s') % (int(tp['frequency']) // 1000, POLARIZARI[int(tp['polarisation']) % 4],
                                         int(tp['symbol_rate']) // 1000)


TEXTE_STARE = {'gasit': N_('găsit prin căutare, și în listă'), 'nou': N_('găsit prin căutare, nou'),
               'cunoscut': N_('din listă, se caută'), 'negasit': N_('din listă, negăsit'),
               'neverificat': N_('neverificat')}


def text_stare(stare):
    return _t(TEXTE_STARE.get(stare, stare))


# ---------------------------------------------------------------- raportul pe sectiuni (0.8.0, AMR4)
# Cat merge cautarea, NUMAI purtatoarele gasite pana atunci (cea mai noua sus,
# cu sistemul); la sfarsit, separat si numarate: cele noi (omul alege ce pastreaza; din fabrica toate), cele gasite care
# erau deja in lista, cele cazute la acordare (acordate de "Scanează canalele" si fara semnal; cautarea oarba insasi nu
# acordeaza) si, jos, cunoscutele din lista pe care cautarea nu le-a gasit. Aceleasi pe televizor si in pagina /blind.
SISTEM_TEXT = {0: 'DVB-S', 1: 'DVB-S2', 2: 'DVB-S2X'}
SECTIUNI = ('noi', 'in_lista', 'cazute', 'negasite')
TITLURI_SECTIUNI = {'noi': N_('Noi: %d'), 'in_lista': N_('Deja în listă: %d'), 'cazute': N_('Căzute la acordare: %d'),
                    'negasite': N_('Din listă, negăsite: %d'), 'neverificate': N_('Din listă, neverificate: %d'),
                    'incarcate': N_('Încărcate în lista de canale: %d')}
TEXT_PASTRAT = N_('se păstrează')
TEXT_LASAT = N_('nu se păstrează')
# cat merge cautarea, pe televizor: starea scurta a unei purtatori gasite (randul are loc putin, in orice limba)
TEXTE_GASITA = {'nou': N_('nou'), 'gasit': N_('în listă')}
# felul scanarii pornite din raport (scaneaza_canalele -> Components/HdsScanareUltima, "fel")
FEL_SCANARE = 'satelit/oarba'
# cronometrul: cat mai tine treapta in curs, din procentul ei (feliile facute de program) si timpul scurs in ea; numai
# dupa ce s-a strans destul ca socoteala sa spuna ceva
PROCENT_MIN_ESTIMARE = 3
SECUNDE_MIN_ESTIMARE = 10


def cheie_tp(tp):
    """Cheia unei purtatoare (frecventa in kHz si polarizarea): aceeasi pe televizor, in pagina si in alegerea omului."""
    return '%d:%s' % (int(tp['frequency']), POLARIZARI[int(tp['polarisation']) % 4])


def text_sistem(tp):
    """'DVB-S' / 'DVB-S2' cand programul l-a spus, altfel '' (pe calea bibliotecii cipul nu-l da)."""
    try:
        return SISTEM_TEXT.get(int(tp.get('sistem_cautare', -1)), '')
    except (TypeError, ValueError):
        return ''


def gasite_pe_rand(cunoscute, gasite, rata_min=0):
    """Cat merge cautarea: numai purtatoarele gasite pana acum, cea mai noua sus -> [{'tp', 'stare' ('nou' | 'gasit'),
    'cheie', 'sistem'}]. Cele noi sub rata minima nu se arata (ca in randuri())."""
    idx_c = _Index(cunoscute)
    rez = []
    for g in reversed(gasite):
        nou = idx_c.gaseste(g) is None
        if nou and int(g['symbol_rate']) < int(rata_min or 0) * 1000:
            continue
        rez.append({'tp': g, 'stare': 'nou' if nou else 'gasit', 'cheie': cheie_tp(g), 'sistem': text_sistem(g)})
    return rez


def sectiuni(cunoscute, gasite, rata_min=0, gata=False, oprita=False, lasate=(), cazute=(), randuri_gata=None):
    """Raportul de la sfarsit: [(cheie, [randuri])] in ordinea SECTIUNI (cele goale raman, cu 0 randuri), fiecare rand
    {'tp', 'stare', 'provenienta', 'cheie', 'sistem', 'alege', 'pastrat'} dupa frecventa ('alege' numai la cele noi,
    singurele pe care omul le poate lasa deoparte). Impartirea se face la fiecare chemare,
    din cunoscutele de acum (dupa prima treapta satelitul aflat le poate schimba). lasate: cheile celor noi pe care omul
    nu le pastreaza; cazute: cheile celor gasite acordate fara semnal (cazute_la_acordare), care trec in sectiunea lor
    din oricare alta. randuri_gata: randuri() deja socotite cu aceleasi date (sa nu se socoteasca de doua ori)."""
    lasate, cazute = set(lasate or ()), set(cazute or ())
    rez = dict((k, []) for k in SECTIUNI)
    if randuri_gata is None:
        randuri_gata = randuri(cunoscute, gasite, rata_min, gata=gata, oprita=oprita)
    for r in randuri_gata:
        rand = dict(r, cheie=cheie_tp(r['tp']), sistem='', pastrat=False, alege=False)
        if r['provenienta'] == 'lista':
            rez['negasite'].append(rand)
            continue
        rand['sistem'] = text_sistem(r['tp'])
        if rand['cheie'] in cazute:
            rez['cazute'].append(rand)
        elif r['stare'] == 'nou':
            rand['pastrat'] = rand['cheie'] not in lasate
            rand['alege'] = True
            rez['noi'].append(rand)
        else:
            rez['in_lista'].append(rand)
    return [(k, rez[k]) for k in SECTIUNI]


def titlu_sectiune(cheie, numar, oprita=False):
    """'Noi: 3' ...; dupa o cautare oprita cunoscutele ramase sunt 'neverificate' (poate nu s-a ajuns la ele)."""
    if cheie == 'negasite' and oprita:
        cheie = 'neverificate'
    return _t(TITLURI_SECTIUNI[cheie]) % int(numar)


def text_gasita(stare):
    """'nou' / 'în listă': starea scurta a unei purtatori gasite, pe televizor, cat merge cautarea."""
    return _t(TEXTE_GASITA.get(stare, stare))


def text_pastrat(pastrat):
    return _t(TEXT_PASTRAT if pastrat else TEXT_LASAT)


def ora_iso(secunde):
    """Ora locala ISO la secunda, fara fus, ca orele din Components/HdsScanareUltima (ora())."""
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(secunde))


def cazute_la_acordare(scanare, gasite, orbpos=None, dupa=''):
    """Cheile purtatoarelor gasite pe care "Scanează canalele" le-a acordat FARA semnal, din rezultatul ultimei scanari
    (Components/HdsScanareUltima: fiecare transponder incercat, cu 'semnal'). Numai scanarea pornita din acest raport:
    fel FEL_SCANARE, inceputa dupa sfarsitul cautarii (dupa: ora_iso a sfarsitului), pe satelitul cautarii. Cautarea
    oarba nu acordeaza, deci inainte de scanare nu e nicio cazuta. Una incercata o data fara semnal si o data cu semnal
    (doua treceri) nu e cazuta."""
    if not isinstance(scanare, dict) or scanare.get('fel') != FEL_SCANARE or not gasite:
        return set()
    if dupa and str(scanare.get('inceput') or '') < dupa:
        return set()
    fara, cu = [], []
    for t in scanare.get('transpondere') or []:
        try:
            pol = t.get('pol')
            if pol not in POLARIZARI or not t.get('f_khz'):
                continue
            if orbpos is not None and t.get('poz') is not None and int(t['poz']) != int(orbpos):
                continue
            tp = {'frequency': int(t['f_khz']), 'symbol_rate': int(t.get('sr') or 0) * 1000,
                  'polarisation': POLARIZARI.index(pol)}
        except (TypeError, ValueError, AttributeError):
            continue
        (cu if t.get('semnal') else fara).append(tp)
    if not fara:
        return set()
    idx_fara, idx_cu = _Index(fara), _Index(cu)
    return set(cheie_tp(g) for g in gasite if idx_fara.gaseste(g) is not None and idx_cu.gaseste(g) is None)


def ceas_text(secunde):
    """'3:07' (minute:secunde), pentru cronometru."""
    secunde = max(0, int(secunde or 0))
    return '%d:%02d' % (secunde // 60, secunde % 60)


def incarcate_la_scanare(scanare, orbpos, dupa):
    """Purtatoarele scrise de scanarea de canale, separat de detectia oarba.
    Un ID propriu de transponder exista in raport numai pentru m_new_channels.
    La incheierea fara eroare acestea au trecut prin insertInto si flush.
    Semnalul singur sau intentia de a pastra nu dovedesc incarcarea."""
    if (not isinstance(scanare, dict) or scanare.get('fel') != FEL_SCANARE or
            scanare.get('stare') != 'terminata' or scanare.get('eroare') or
            str(scanare.get('inceput') or '') < dupa or orbpos is None):
        return []
    rez, vazute = [], set()
    for t in scanare.get('transpondere') or []:
        try:
            if not t.get('tp') or not t.get('semnal') or int(t.get('poz')) != int(orbpos):
                continue
            tp = {'frequency': int(t['f_khz']), 'symbol_rate': int(t['sr']) * 1000,
                  'polarisation': POLARIZARI.index(t['pol'])}
            if tp['frequency'] <= 0 or tp['symbol_rate'] <= 0:
                continue
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        cheie = cheie_tp(tp)
        if cheie not in vazute:
            vazute.add(cheie)
            sistem = t.get('sistem_sat', -1)
            if sistem in (SISTEM_DVB_S, SISTEM_DVB_S2):
                tp['system'] = sistem
            rez.append({'tp': tp, 'cheie': cheie, 'stare': 'gasit', 'provenienta': 'scanare',
                        'sistem': SISTEM_TEXT.get(sistem, ''), 'alege': False, 'pastrat': False})
    return sorted(rez, key=lambda r: (r['tp']['frequency'], r['tp']['polarisation']))


def casete(st):
    """DSG2 (14.11.2026): casetele cautarii, pe televizor (Screens/ScanerOarba) si in pagina /blind:
    [(cheie, cifra, eticheta, randul mic)] din stare(): Transpondere (gasite, cu cele noi), Progres, Durata. [] cand nu
    s-a pornit nicio cautare sau la eroare (atunci ramane numai randul de stare, care spune de ce). Aceleasi numere ca
    randul de stare, care ramane intreg sub casete. 0.8.0 (AMR4): Durata e cronometrul (m:ss), iar randul ei mic spune
    cat mai tine treapta in curs, cand se poate socoti (ramas_s)."""
    if not st or st.get('faza') in (None, NIMIC, EROARE):
        return []
    n = st.get('numere') or {}
    noi = int(n.get('noi') or 0)
    gasite = noi + int(n.get('gasite_cunoscute') or 0)
    ramas = st.get('ramas_s')
    return [('transp', '%d' % gasite, _t('Transpondere'), _t('new: %d') % noi),
            ('progres', '%d%%' % int(st.get('procent') or 0), _t(N_('Progres')), ''),
            ('durata', ceas_text(st.get('durata_s')), _t('Durata'),
             _t(N_('mai e %s')) % ceas_text(ramas) if ramas is not None else '')]


# ---------------------------------------------------------------- cautarea
class Cautare(object):
    """O cautare oarba: prima chemare a programului (toate trecerile), apoi, numai daca trebuie, a doua (ferestrele
    inguste in jurul cunoscutelor negasite). Starea o citesc ecranul si pagina web (stare(), randuri_acum());
    ascultatorii (adauga_ascultator) sunt chemati la orice schimbare.

    pornitor(argv, la_rand, la_iesire) -> proces cu opreste() (cerere de oprire curata: SIGINT) si omoara();
    la_rand(linie) primeste fiecare rand, la_iesire(cod) iesirea. candidati: functie () -> {pozitie: [cunoscute]}
    pentru aflarea satelitului (chemata o data, la sfarsitul primei treceri).

    0.8.0 (AMR4): scanare_ultima: functie () -> rezultatul ultimei scanari de canale (octetii JSON sau dictionarul din
    Components/HdsScanareUltima), pentru cazutele la acordare; ascultatorii ceasului (adauga_ascultator_ceas) sunt
    chemati in fiecare secunda cat merge cautarea (verifica), ca cronometrul sa mearga si cand programul tace."""

    def __init__(self, pornitor, ceas=None, scanare_ultima=None):
        self._pornitor = pornitor
        self._ceas = ceas or time.time
        self._scanare_ultima = scanare_ultima
        self._ascultatori = []
        self._ascultatori_ceas = []
        self._proces = None
        self.faza = NIMIC
        self._goleste()

    def _goleste(self):
        self._proces_jeton = getattr(self, '_proces_jeton', 0) + 1
        self.frecventa_curenta = None
        self._cazute_tinute = (None, None, set())
        self._incarcate_tinute = []
        self.etapa = 0
        self.trepte = 3
        self.cerere = {}
        self.osc = None
        self.orbpos = None
        self.orbpos_ales = None
        self.nume_satelit = ''
        self.benzi = []
        self.polarizari = []
        self.treceri1 = []
        self.treceri2 = []
        self.treceri_etapa = []
        self._lot = []
        self._facute = 0
        self.cunoscute_toate = []
        self.cunoscute = []
        self.gasite = []
        self.procent = 0
        self.trecere = None
        self.nr_trecere = 0
        self.jurnal = []
        self.cod_eroare = ''
        self.mesaj = ''
        self.t_inceput = 0.0
        self.t_sfarsit = 0.0
        self.t_oprire = 0.0
        self.t_etapa = 0.0                # 0.8.0 (AMR4): cand a pornit treapta in curs (cronometrul)
        self.lasate = set()               # 0.8.0 (AMR4): cheile celor noi pe care omul nu le pastreaza
        self.durata_program_ms = 0
        self.satelit_schimbat = False
        self._candidati = None
        self._nume_pozitii = {}
        self.secunde_rotire = 0
        self.opreste_rotirea = None       # pus de partea de receptor in faza ROTIRE: da tunerul rotirii inapoi

    # ---- ascultatori
    def adauga_ascultator(self, f):
        if f not in self._ascultatori:
            self._ascultatori.append(f)

    def scoate_ascultator(self, f):
        if f in self._ascultatori:
            self._ascultatori.remove(f)

    def _anunta(self):
        for f in list(self._ascultatori):
            try:
                f(self)
            except Exception as e:
                print('[HdsCautareOarba] ascultatorul: %s' % e)

    def adauga_ascultator_ceas(self, f):
        """0.8.0 (AMR4): f(cautare) in fiecare secunda cat merge cautarea (cronometrul de pe ecran)."""
        if f not in self._ascultatori_ceas:
            self._ascultatori_ceas.append(f)

    def scoate_ascultator_ceas(self, f):
        if f in self._ascultatori_ceas:
            self._ascultatori_ceas.remove(f)

    def _anunta_ceas(self):
        for f in list(self._ascultatori_ceas):
            try:
                f(self)
            except Exception as e:
                print('[HdsCautareOarba] ascultatorul ceasului: %s' % e)

    # ---- pornire
    def in_curs(self):
        return self.faza in IN_CURS

    def porneste(self, cerere, osc=None, orbpos=None, cunoscute=None, nume_satelit='', candidati=None,
                 nume_pozitii=None):
        """Porneste cautarea. nume_pozitii: {pozitie: nume} pentru satelitul aflat. Intoarce None sau textul
        refuzului. Din faza ROTIRE (antena a ajuns pe satelitul ales) porneste ca de obicei."""
        if self.in_curs() and self.faza != ROTIRE:
            return _t('O căutare oarbă e deja în curs pe acest receptor.')
        cerere = dict(cerere)
        if cerere.get('avansata'):
            A = modul_avansata()
            try:
                av = A.valideaza(cerere['avansata'])
            except (ValueError, KeyError, TypeError):
                return _t('Verifică plajele și filtrele căutării.')
            cerere.update(avansata=av, polarizari=av['polarizari'], rata_min=av['rata_min'], trepte=A.MODURI[av['mod']])
        # BSC0512A: polarizarile puse pe ale satelitului (H-L, V-R); fara efect cand vin deja potrivite
        if cunoscute and not cerere.get('avansata'):
            cerere['polarizari'] = polarizari_potrivite(cerere.get('polarizari'), cunoscute)
        pregatit = treceri(cerere, osc)
        if pregatit.get('eroare'):
            return pregatit['eroare']
        self._goleste()
        self.cerere = dict(cerere)
        self.cerere['rata_min'] = prag_rata(cerere.get('rata_min'), cerere.get('tuner_descriere', ''))
        self.trepte = trepte_din(cerere.get('trepte'))
        self.osc = osc
        self.orbpos = self.orbpos_ales = orbpos
        self.nume_satelit = nume_satelit or ''
        self.benzi = pregatit['benzi']
        self.polarizari = pregatit['polarizari']
        self.treceri1 = pregatit['treceri']
        self.cunoscute_toate = [] if cerere.get('curata') else list(cunoscute or [])
        self.cunoscute = peste_prag(cunoscute_in_cautare(self.cunoscute_toate, self.benzi, self.polarizari),
                                   self.cerere.get('rata_min'))
        if cerere.get('avansata'):
            A = modul_avansata()
            self.cunoscute = [t for t in self.cunoscute if A.accepta(t, cerere['avansata'])]
        self._candidati = None if cerere.get('curata') else candidati
        self._nume_pozitii = dict(nume_pozitii or {})
        self.t_inceput = self._ceas()
        # 0.7.8 (OB7): tunerul, satelitul si comutarea cererii, primul rand din jurnalul cautarii (CALE_JURNAL), ca la
        # asistenta sa se vada pe ce tuner si cu ce comanda a mers cautarea
        self.jurnal.append((0, 'cerere', text_cerere(self.cerere, orbpos)))
        print('[HdsCautareOarba] cautarea: %s' % text_cerere(self.cerere, orbpos))
        return self._porneste_etapa(1, self.treceri1)

    def roteste(self, orbpos, nume_satelit='', secunde=0):
        """0.7.7 (M30): antena cu motor se roteste intai spre satelitul ales (rotirea o face partea de receptor, prin
        acordul enigma2); ecranul si pagina arata faza ROTIRE, iar porneste() urmeaza cand antena a ajuns. Intoarce None
        sau textul refuzului."""
        if self.in_curs():
            return _t('O căutare oarbă e deja în curs pe acest receptor.')
        self._goleste()
        self.faza = ROTIRE
        self.orbpos = self.orbpos_ales = orbpos
        self.nume_satelit = nume_satelit or ''
        self.secunde_rotire = int(secunde or 0)
        self.t_inceput = self._ceas()
        self._anunta()
        return None

    def renunta(self, mesaj):
        """Cautarea nu mai porneste (rotirea n-a putut lua tunerul, programul a refuzat): EROARE cu mesajul dat."""
        self.opreste_rotirea = None
        self.faza = EROARE
        self.mesaj = mesaj or mesaj_eroare('')
        self.t_sfarsit = self._ceas()
        self._anunta()

    def _porneste_etapa(self, etapa, lista):
        """O etapa = o lista de treceri, data programului in grupe de cel mult TRECERI_PE_CHEMARE."""
        self.etapa = etapa
        self.faza = CAUTA if etapa == 1 else A_DOUA
        self.t_etapa = self._ceas()
        self.treceri_etapa = list(lista)
        if etapa >= 2:
            self.treceri2 += list(lista)
        self._facute = 0
        self.procent = 0
        return self._porneste_lot()

    def _porneste_lot(self):
        self._lot = self.treceri_etapa[self._facute:self._facute + TRECERI_PE_CHEMARE]
        self.trecere = None
        self.nr_trecere = 0
        pasi = None
        if self.cerere.get('fel') == FEL_PASI:
            pasi = {'rate': rate_pasi(self.trepte, self._lot, self.cunoscute), 'cunoscute': self.cunoscute,
                    'trepte': self.trepte}
            if self.cerere.get('avansata'):
                av = self.cerere['avansata']
                rates = [r for r in pasi['rate'] if av['rata_min'] <= r <= av['rata_max']]
                pasi['rate'] = list(dict.fromkeys(rates + [av['rata_min'], av['rata_max']]))
                # NEU1212A: numai cautarea avansata da ratele ei si modului Vu+ standard; altfel acesta ramane pe lista lui
                # standard (contractul BFC0412A: ratele treptelor obisnuite nu inlocuiesc rate_standard)
                pasi['rate_avansata'] = pasi['rate']
        argv = argv_program(self._lot, self.osc, self.cerere.get('tuner') or 0, self.cerere.get('timp_max'),
                            self.cerere.get('vuplus'), self.cerere.get('rata_min'), self.cerere.get('comutare'), pasi)
        if self.cerere.get('avansata'):
            A = modul_avansata()
            argv += A.argv(self.cerere['avansata'])
        try:
            self._proces_jeton += 1
            jeton = self._proces_jeton
            self._proces = self._pornitor(argv, lambda rand: self._rand_proces(jeton, rand),
                                         lambda cod=0: self._iesire_proces(jeton, cod))
        except Exception as e:
            print('[HdsCautareOarba] pornirea programului: %s' % e)
            self._proces = None
        if self._proces is None:
            self._termina(EROARE, cod='pornire')
            return self.mesaj
        self._anunta()
        return None

    # ---- randurile programului
    def _nu_e_scurgere(self, tp):
        """BSC0512A: False cand tp e scurgerea unei purtatoari gasite pe polarizarea pereche (geaman_pol); cand tp e clar mai
        buna, ea o inlocuieste pe cealalta (care era scurgerea), afara de o cunoscuta din catalog pe polarizarea ei."""
        if getattr(self.osc, 'circular', False):
            return True
        i = geaman_pol(tp, self.gasite)
        if i is None:
            return True
        idx = _Index(self.cunoscute_toate)
        if idx.gaseste(tp) is not None:
            return True
        g = self.gasite[i]
        if int(tp.get('calitate') or 0) >= int(g.get('calitate') or 0) + CALITATE_SCURGERE and idx.gaseste(g) is None:
            self.jurnal.append((self.etapa, 'scurgere-inlocuita', '%d %s' % (int(g['frequency']),
                                                                             POLARIZARI[int(g['polarisation']) % 4])))
            del self.gasite[i]
            return True
        if len(self.jurnal) < 400:
            self.jurnal.append((self.etapa, 'scurgere-pol', '%d %s din %d %s' % (
                int(tp['frequency']), POLARIZARI[int(tp['polarisation']) % 4], int(g['frequency']),
                POLARIZARI[int(g['polarisation']) % 4])))
        return False

    def _rand_proces(self, jeton, linie):
        if jeton == self._proces_jeton and self.faza in (CAUTA, A_DOUA, OPRESTE):
            self._la_rand(linie)

    def _iesire_proces(self, jeton, cod):
        if jeton == self._proces_jeton:
            self._proces_jeton += 1
            self._la_iesire(cod)

    def _la_rand(self, linie):
        ev = citeste_eveniment(linie)
        if not ev:
            # 0.8.0 (BSH1): "PROFIL <port> pasi <driver>": cautarea merge pe pasi si cand sonda n-a raspuns inca la
            # pornire; programul face singur golurile, deci fara etapele celorlalte cai
            parti = (linie or '').split()
            if len(parti) >= 3 and parti[0] == 'PROFIL' and parti[2] == FEL_PASI:
                self.cerere['fel'] = FEL_PASI
            return
        tip = ev['tip']
        if tip == 'tp':
            tp = transponder_gasit(ev, self.orbpos)
            tp = corecteaza_circular(tp, self.osc, self.cunoscute_toate)
            if self.cerere.get('manual') and not in_benzi(tp, self.benzi, self.polarizari):
                return
            av = self.cerere.get('avansata')
            if av:
                A = modul_avansata()
                if not A.accepta(tp, av):
                    return
            # TUR1212D: cu „fara dubluri” oprit, aceeasi purtatoare gasita din nou se pastreaza si ea
            dubluri = bool(av and not av['fara_dubluri'])
            i = next((i for i, g in enumerate(self.gasite) if la_fel(tp, g)), None)
            if i is not None and not dubluri and tp.get('driver_centru_if') and self.gasite[i].get('driver_centru_if'):
                vechi = self.gasite[i]
                if abs(tp['driver_if'] - tp['driver_centru_if']) < abs(vechi['driver_if'] - vechi['driver_centru_if']):
                    self.gasite[i] = tp
                    self._anunta()
            elif (i is None or dubluri) and self._nu_e_scurgere(tp):
                self.gasite.append(tp)
                self._anunta()
        elif tip == 'frecventa':
            self.frecventa_curenta = ev['khz']
            self._anunta()
        elif tip == 'progres':
            # procentul programului e pe grupa lui; aici, pe toata etapa
            total = max(1, len(self.treceri_etapa))
            self.procent = min(99, int((self._facute + ev['procent'] / 100.0 * len(self._lot)) * 100 / total))
            self._anunta()
        elif tip == 'trecere':
            self.nr_trecere = self._facute + ev['nr']
            self.trecere = self._lot[ev['nr'] - 1] if 0 < ev['nr'] <= len(self._lot) else None
            self._anunta()
        elif tip == 'jurnal':
            if ev['cuvant'] not in ('tp-brut',) and len(self.jurnal) < 400:
                self.jurnal.append((self.etapa, ev['cuvant'], ' '.join(ev['valori'])))
        elif tip in ('gata', 'oprit'):
            self.durata_program_ms += ev['durata_ms']
        elif tip == 'eroare':
            # 'EROARE <cod> <cuvant>': cuvantul scurt spune ce s-a intamplat (frontend-ocupat, init, blocat...)
            self.cod_eroare = ev['text'].split()[0] if ev['text'] else ev['cod']
            self.jurnal.append((self.etapa, 'eroare', '%s %s' % (ev['cod'], ev['text'])))

    def _la_iesire(self, cod=0):
        self._proces = None
        if self.faza == OPRESTE:
            self._termina(OPRIT)
            return
        if self.faza not in (CAUTA, A_DOUA):
            return
        if self.cod_eroare:
            # o eroare dupa ce s-a gasit ceva (de pilda paznicul de timp) lasa ce s-a gasit; altfel cautarea a cazut
            self._termina(OPRIT if self.gasite else EROARE, cod=self.cod_eroare)
            return
        if cod == 3:
            self._termina(OPRIT, cod='timp')
            return
        self._facute += len(self._lot)
        if self._facute < len(self.treceri_etapa):
            self._porneste_lot()
            return
        if self.etapa == 1:
            self._afla_satelitul()
            if not self.gasite:
                # nimic pe toata banda: antena nu primeste nimic aici; golurile ar fi toata banda, fara folos
                self._termina(GATA)
                return
        urmatoarea = self._urmatoarea_etapa()
        if urmatoarea:
            self._porneste_etapa(self.etapa + 1, urmatoarea)
            return
        self._termina(GATA)

    def _urmatoarea_etapa(self):
        """Dupa treptele alese: la 1, numai ferestrele cunoscutelor negasite (cateva secunde); la 2 si golurile; la 3
        golurile inca o data, cu ferestrele decalate. 0.8.0 (BSH1): pe calea pasi programul a incercat deja cunoscutele si
        golurile, deci nicio etapa in plus."""
        if self.cerere.get('avansata'):
            # Ferestrele suplimentare se taie din nou la plajele active.
            av = self.cerere['avansata']
            if av['mod'] == 'rapid':
                return []
        if self.cerere.get('fel') == FEL_PASI:
            return []
        if self.etapa == 1 and self.trepte == 1:
            return ferestre_a_doua(negasite(self.cunoscute, self.gasite), self.benzi)
        if self.etapa < min(self.trepte, ETAPE_MAX):
            return treceri_etapa(self.etapa + 1, self.cunoscute, self.gasite, self.benzi, self.polarizari)
        return []

    def _afla_satelitul(self):
        """Dupa prima trecere: daca gasitele se potrivesc clar mai bine cu alt satelit al antenei, acela e."""
        if self._candidati is None or len(self.gasite) < POTRIVITE_MIN:
            return
        try:
            candidati = self._candidati()
        except Exception as e:
            print('[HdsCautareOarba] satelitii antenei: %s' % e)
            return
        poz, _n, _clasament = identifica_satelit(self.gasite, candidati, self.orbpos_ales)
        # 0.7.8 (OB7): ce satelit arata transponderele gasite, in jurnalul cautarii
        self.jurnal.append((self.etapa, 'satelit-aflat', 'ales=%s aflat=%s potrivite=%s clasament=%s' % (
            self.orbpos_ales, poz, _n, ','.join('%s:%s' % (p, n) for n, p in _clasament[:4]))))
        if poz is not None and poz != self.orbpos and poz in candidati:
            self.orbpos = poz
            self.nume_satelit = self._nume_pozitii.get(poz) or self.nume_satelit
            self.satelit_schimbat = True
            self.cunoscute_toate = list(candidati[poz])
            self.cunoscute = peste_prag(cunoscute_in_cautare(self.cunoscute_toate, self.benzi, self.polarizari),
                                       self.cerere.get('rata_min'))
            for g in self.gasite:
                g['orbital_position'] = int(poz)
            if self.cerere.get('avansata'):
                A = modul_avansata()
                self.cunoscute = [t for t in self.cunoscute if A.accepta(t, self.cerere['avansata'])]

    def _salveaza_jurnal(self):
        """Randurile programului de la ultima cautare, de citit dupa aceea: in memorie se pierd la repornirea interfetei."""
        try:
            with open(CALE_JURNAL, 'w') as f:
                for etapa, cuvant, valori in self.jurnal:
                    f.write('%s %s %s\n' % (etapa, cuvant, valori))
        except (IOError, OSError):
            pass

    def _termina(self, faza, cod=''):
        self.faza = faza
        self.t_sfarsit = self._ceas()
        self._salveaza_jurnal()
        if cod and not self.cod_eroare:
            self.cod_eroare = cod
        if faza == EROARE:
            self.mesaj = mesaj_eroare(self.cod_eroare)
        elif faza == OPRIT and self.cod_eroare == 'blocat':
            self.mesaj = mesaj_eroare('blocat')
        elif faza == OPRIT and self.cod_eroare == 'timp':
            self.mesaj = _t('Căutarea a durat prea mult și s-a oprit. Rămân transponderele găsite până atunci.')
        else:
            self.mesaj = ''
        if faza in (GATA, OPRIT):
            self.procent = 100 if faza == GATA else self.procent
        self._anunta()

    # ---- oprire
    def opreste(self):
        """Cere oprirea curata (programul termina felia in curs). True daca era ceva de oprit. In faza ROTIRE programul
        nu ruleaza inca: cautarea se socoteste oprita, iar rotirea, cand se termina, nu mai porneste nimic."""
        if self.faza == ROTIRE:
            f, self.opreste_rotirea = self.opreste_rotirea, None
            try:
                if f is not None:
                    f()
            except Exception as e:
                print('[HdsCautareOarba] oprirea rotirii: %s' % e)
            self._termina(OPRIT)
            return True
        if self.faza not in (CAUTA, A_DOUA):
            return False
        self.faza = OPRESTE
        self.t_oprire = self._ceas()
        try:
            if self._proces is not None:
                self._proces.opreste()
        except Exception as e:
            print('[HdsCautareOarba] oprirea: %s' % e)
        self._anunta()
        return True

    def verifica(self, acum=None):
        """Chemata din secunda in secunda de receptor: dupa gratie, un program care nu s-a oprit e omorat (iar partea
        de receptor pune tuner_used inapoi). True daca l-a omorat. 0.8.0 (AMR4): cat merge cautarea, bataia ajunge si
        la ascultatorii ceasului (cronometrul ecranului merge si cand programul nu scrie nimic)."""
        if self.in_curs():
            self._anunta_ceas()
        if self.faza != OPRESTE or self._proces is None:
            return False
        acum = self._ceas() if acum is None else acum
        if acum - self.t_oprire < GRATIE_OPRIRE_S:
            return False
        try:
            self._proces.omoara()
        except Exception as e:
            print('[HdsCautareOarba] omorarea: %s' % e)
        self._proces = None
        self.cod_eroare = 'blocat'
        self._termina(OPRIT, cod='blocat')
        return True

    # ---- ce se arata
    def durata_s(self):
        if not self.t_inceput:
            return 0
        return int((self.t_sfarsit or self._ceas()) - self.t_inceput)

    def rata_min(self):
        return int(self.cerere.get('rata_min') or 0)

    def randuri_acum(self):
        return randuri(self.cunoscute, self.gasite, self.rata_min(), gata=self.faza == GATA,
                       oprita=self.faza in (OPRIT, EROARE))

    def lista_scanare(self):
        """Cunoscutele din benzile si polarizarile cautate + cele noi (ca DVB-S Auto) pe care omul le pastreaza (din
        fabrica toate); [] fara satelit stiut."""
        if self.orbpos is None or not (self.gasite or self.cunoscute):
            return []
        return pentru_scanare(self.cunoscute, self.gasite, self.orbpos, self.rata_min(), self.lasate)

    # ---- raportul pe sectiuni si cronometrul (0.8.0, AMR4)
    def gata_sau_oprita(self):
        return self.faza in (GATA, OPRIT)

    def gasite_acum(self):
        """Cat merge cautarea: purtatoarele gasite pana acum, cea mai noua sus (gasite_pe_rand)."""
        return gasite_pe_rand(self.cunoscute, self.gasite, self.rata_min())

    def cazute(self):
        """Cheile celor gasite pe care "Scanează canalele" le-a acordat fara semnal (cazute_la_acordare); set() inainte
        de scanare. Rezultatul scanarii se citeste o data pe fiecare scanare noua (aceiasi octeti = acelasi raspuns)."""
        if not self.gata_sau_oprita() or self._scanare_ultima is None:
            self._cazute_tinute = (None, None, set())
            self._incarcate_tinute = []
            return set()
        try:
            brut = self._scanare_ultima()
        except Exception as e:
            print('[HdsCautareOarba] rezultatul scanarii: %s' % e)
            self._cazute_tinute = (None, None, set())
            self._incarcate_tinute = []
            return set()
        if not brut:
            self._cazute_tinute = (None, None, set())
            self._incarcate_tinute = []
            return set()
        semn = (self.orbpos, len(self.gasite), self.t_sfarsit)
        tinut, semn_tinut, rez = self._cazute_tinute
        if tinut is brut and semn_tinut == semn:
            return set(rez)
        try:
            scanare = json.loads(brut.decode('utf-8')) if isinstance(brut, (bytes, bytearray)) else brut
        except (ValueError, UnicodeDecodeError) as e:
            print('[HdsCautareOarba] rezultatul scanarii nu se poate citi: %s' % e)
            scanare = None
        rez = cazute_la_acordare(scanare, self.gasite, self.orbpos, ora_iso(self.t_sfarsit) if self.t_sfarsit else '')
        self._incarcate_tinute = incarcate_la_scanare(scanare, self.orbpos,
                                                    ora_iso(self.t_sfarsit) if self.t_sfarsit else '')
        self._cazute_tinute = (brut, semn, set(rez))
        return rez

    def incarcate(self):
        self.cazute()
        return list(self._incarcate_tinute)

    def sectiuni_acum(self, r=None):
        """Raportul de la sfarsit (sectiuni()); [] cat merge cautarea sau fara cautare. r: randuri_acum() deja socotite."""
        if not self.gata_sau_oprita():
            return []
        rez = sectiuni(self.cunoscute, self.gasite, self.rata_min(), gata=self.faza == GATA,
                       oprita=self.faza == OPRIT, lasate=self.lasate, cazute=self.cazute(), randuri_gata=r)
        return rez + [('incarcate', list(self._incarcate_tinute))]

    def pastreaza(self, cheie, da=None):
        """Alegerea omului in raport: purtatoarea noua `cheie` se pastreaza (merge la "Scanează canalele", ca pana acum)
        sau nu. da: True / False, None = schimba. Numai dupa cautare si numai pe cele din sectiunea Noi. Intoarce
        True daca s-a schimbat ceva; televizorul si pagina vad aceeasi alegere (ascultatorii)."""
        if not self.gata_sau_oprita():
            return False
        noi = [r['cheie'] for r in dict(self.sectiuni_acum()).get('noi', [])]
        if cheie not in noi:
            return False
        pastrat = cheie not in self.lasate
        vrea = (not pastrat) if da is None else bool(da)
        if vrea == pastrat:
            return False
        if vrea:
            self.lasate.discard(cheie)
        else:
            self.lasate.add(cheie)
        self._anunta()
        return True

    def ramas_s(self, acum=None):
        """Cat mai tine treapta in curs, in secunde, din procentul ei (feliile facute de program) si timpul scurs in ea;
        None la rotire, la oprire si cat e prea devreme ca sa se poata socoti."""
        if self.faza not in (CAUTA, A_DOUA) or not self.t_etapa:
            return None
        scurs = (self._ceas() if acum is None else acum) - self.t_etapa
        p = int(self.procent or 0)
        if p < PROCENT_MIN_ESTIMARE or scurs < SECUNDE_MIN_ESTIMARE:
            return None
        return max(0, int(round(scurs * (100 - p) / float(p))))

    def numere(self, r=None):
        r = self.randuri_acum() if r is None else r
        return {'noi': sum(1 for x in r if x['stare'] == 'nou'),
                'gasite_cunoscute': sum(1 for x in r if x['stare'] == 'gasit'),
                'cunoscute': len(self.cunoscute),
                'negasite': sum(1 for x in r if x['stare'] in ('negasit', 'cunoscut', 'neverificat'))}

    def text_stare(self, n=None):
        """Randul de stare, acelasi pe televizor si in pagina. n: numere() deja socotite."""
        n = self.numere() if n is None else n
        if self.faza == NIMIC:
            return ''
        if self.faza == ROTIRE:
            return _t('Antena se rotește spre %s (până la %s).') % (self.nume_satelit or text_satelit({}),
                                                                       text_rotire(self.secunde_rotire))
        if self.faza in (CAUTA, A_DOUA):
            text = _t('Treapta %d din %d: %d%%. Găsite: %d, noi: %d.') % (
                min(self.etapa, self.trepte), self.trepte, self.procent, len(self.gasite), n['noi'])
            if self.frecventa_curenta is not None:
                text += ' ' + _t('Frecvența curentă: %s MHz.') % ('%.3f' % (self.frecventa_curenta / 1000.0))
            ramas = self.ramas_s()
            if ramas is not None:
                # 0.8.0 (AMR4): si pe skinurile fara casete se vede cat mai tine treapta
                text += ' ' + _t('Treapta aceasta mai ține %s.') % text_durata(ramas)
            return text
        if self.faza == OPRESTE:
            return _t('Se oprește după bucata de bandă în curs...')
        if self.faza == EROARE:
            return self.mesaj
        text = _t('Gata în %d s. Găsite: %d din %d cunoscute, noi: %d.') % (
            self.durata_s(), n['gasite_cunoscute'], n['cunoscute'], n['noi'])
        if self.faza == OPRIT:
            text = (self.mesaj + ' ' if self.mesaj else _t('Oprită.') + ' ') + text
        return text

    def stare(self):
        """Starea, ca dict simplu (pentru pagina web). 0.8.0 (AMR4), chei noi (cele vechi raman la fel): 'ramas_s' si
        'ceas' (cronometrul: scurs, ramas), 'gasite_acum' (cat merge cautarea, cea mai noua sus), 'sectiuni' (la
        sfarsit: [{cheie, titlu, numar, randuri}]), 'lasate' (cate noi nu se pastreaza)."""
        ramas = self.ramas_s()
        # randurile o singura data (le cer si numaratorile, randul de stare si sectiunile): pe receptoarele slabe starea
        # se cere si din secunda in secunda (cronometrul)
        r = self.randuri_acum()
        n = self.numere(r)
        return {'faza': self.faza, 'in_curs': self.in_curs(), 'etapa': self.etapa, 'trepte': self.trepte,
                'procent': self.procent, 'frecventa_curenta': self.frecventa_curenta,
                'text': self.text_stare(n), 'mesaj': self.mesaj, 'durata_s': self.durata_s(),
                'pozitie': self.orbpos, 'satelit': self.nume_satelit, 'satelit_schimbat': self.satelit_schimbat,
                'numere': n, 'poate_scana': self.faza in (GATA, OPRIT) and bool(self.lista_scanare()),
                'randuri': [{'mhz': int(x['tp']['frequency']) // 1000,
                             'pol': POLARIZARI[int(x['tp']['polarisation']) % 4],
                             'ksym': int(x['tp']['symbol_rate']) // 1000, 'stare': x['stare'],
                             'provenienta': x['provenienta'],
                             'text_stare': text_stare(x['stare'])} for x in r],
                'ramas_s': ramas,
                'ceas': {'scurs': ceas_text(self.durata_s()), 'ramas': ceas_text(ramas) if ramas is not None else ''},
                'gasite_acum': [_rand_web(g) for g in self.gasite_acum()] if self.faza != NIMIC else [],
                'sectiuni': [{'cheie': k, 'titlu': titlu_sectiune(k, len(lista), self.faza == OPRIT), 'numar': len(lista),
                              'randuri': [_rand_web(x) for x in lista]} for k, lista in self.sectiuni_acum(r)],
                'lasate': len(self.lasate)}


def _rand_web(r):
    """Un rand al raportului pentru pagina web: frecventa (MHz si kHz), polarizarea, rata, sistemul, starea, cheia
    alegerii si, la cele noi, daca se pastreaza."""
    tp = r['tp']
    return {'mhz': int(tp['frequency']) // 1000, 'khz': int(tp['frequency']),
            'pol': POLARIZARI[int(tp['polarisation']) % 4], 'ksym': int(tp['symbol_rate']) // 1000,
            'sistem': r.get('sistem') or '', 'stare': r['stare'], 'text_stare': text_stare(r['stare']),
            'cheie': r.get('cheie') or cheie_tp(tp), 'alege': bool(r.get('alege')), 'pastrat': bool(r.get('pastrat')),
            'text_pastrat': text_pastrat(r.get('pastrat')) if r.get('alege') else ''}


# ---------------------------------------------------------------- pe receptor (enigma2 importat la folosire)
_COMUNA = {'cautare': None, 'ceas': None, 'sesiune': None, 'repune': None, 'standby': False}


class _ProcesReceptor(object):
    """Programul pornit cu eConsoleAppContainer. Oprirea: sendCtrlC (SIGINT pe grup; programul termina felia si pune
    tuner_used inapoi). kill() al containerului e SIGKILL (lib/base/console.cpp), deci numai dupa gratie, cu
    tuner_used pus inapoi de aici."""

    def __init__(self, argv, la_rand, la_iesire):
        from enigma import eConsoleAppContainer
        self._la_rand = la_rand
        self._la_iesire = la_iesire
        self._rest = ''
        # eConsoleAppContainer da octeti: decodati pe masura ce vin (un caracter taiat intre doua citiri iese intreg)
        self._decodor = codecs.getincrementaldecoder('utf-8')('replace')
        self.c = eConsoleAppContainer()
        self.c.dataAvail.append(self._date)
        self.c.appClosed.append(self._inchis)
        if self.c.execute(argv[0], *argv):
            raise RuntimeError('execute')

    def _date(self, data):
        if isinstance(data, (bytes, bytearray)):
            data = self._decodor.decode(data)
        self._rest += data
        while '\n' in self._rest:
            linie, self._rest = self._rest.split('\n', 1)
            self._la_rand(linie)

    def _inchis(self, cod):
        self._rest += self._decodor.decode(b'', True)
        if self._rest:
            self._la_rand(self._rest)
            self._rest = ''
        try:
            del self.c.dataAvail[:]
            del self.c.appClosed[:]
        except Exception:
            pass
        self._la_iesire(cod)

    def opreste(self):
        self.c.sendCtrlC()

    def omoara(self):
        try:
            del self.c.dataAvail[:]
            del self.c.appClosed[:]
        except Exception:
            pass
        self.c.kill()
        tuner_used_inapoi()


def tuner_used_inapoi():
    try:
        with open(TUNER_USED, 'w') as f:
            f.write('0\n')
    except (IOError, OSError) as e:
        print('[HdsCautareOarba] tuner_used: %s' % e)


def _scanare_ultima():
    """0.8.0 (AMR4): octetii JSON ai ultimei scanari de canale (Components/HdsScanareUltima.raspuns: acelasi obiect pana
    la scanarea urmatoare), pentru cazutele la acordare din raport; None fara scanare."""
    from Components import HdsScanareUltima
    return HdsScanareUltima.raspuns()


def cautare():
    """Cautarea comuna a receptorului (ecranul si pagina web vad aceeasi)."""
    if _COMUNA['cautare'] is None:
        c = Cautare(_ProcesReceptor, scanare_ultima=_scanare_ultima)
        c.adauga_ascultator(_dupa_schimbare)
        _COMUNA['cautare'] = c
    return _COMUNA['cautare']


def _in_standby():
    try:
        from Screens import Standby
        return Standby.inStandby is not None
    except Exception:
        return False


def _porneste_ceasul():
    """Secunda de verificare (gratia opririi), cat ruleaza programul."""
    if _COMUNA['ceas'] is None:
        from enigma import eTimer
        t = eTimer()
        try:
            t.callback.append(lambda: cautare().verifica())
        except AttributeError:
            t.timeout.get().append(lambda: cautare().verifica())
        _COMUNA['ceas'] = t
    _COMUNA['ceas'].start(1000, False)


def _dupa_schimbare(c):
    if c.in_curs():
        return
    # 0.7.8 (SBT): ce a gasit cautarea pleaca la SatBase, cu bifa "Trimit ce găsesc la SatBase" (o singura data pe cautare)
    if c.faza in (GATA, OPRIT) and getattr(c, '_satbase_trimis', None) != c.t_inceput:
        c._satbase_trimis = c.t_inceput
        try:
            from Components import HdsSatbaseContributii
            HdsSatbaseContributii.dupa_cautarea_oarba(c)
        except Exception as e:
            print('[HdsCautareOarba] SatBase: %s' % e)
    if _COMUNA['ceas'] is not None:
        _COMUNA['ceas'].stop()
    try:
        from Components import HdsPaznic
        HdsPaznic.liber(CHEIE_PAZNIC)
    except Exception as e:
        print('[HdsCautareOarba] paznicul: %s' % e)
    _repune_canalul()


def _serviciul_curent(sesiune):
    nav = sesiune.nav
    f = getattr(nav, 'getCurrentlyPlayingServiceOrGroup', None) or nav.getCurrentlyPlayingServiceReference
    return f()


def _repune_canalul():
    """Canalul de dinainte, pornit din nou la sfarsit (nu in standby si nu daca omul a pornit intre timp altul)."""
    sesiune, ref = _COMUNA['sesiune'], _COMUNA['repune']
    _COMUNA['repune'] = None
    if sesiune is None or ref is None or _in_standby() or _COMUNA['standby']:
        return
    try:
        if _serviciul_curent(sesiune) is None:
            sesiune.nav.playService(ref)
    except Exception as e:
        print('[HdsCautareOarba] repunerea canalului: %s' % e)


def tuner_cautare(S, nim, sesiune):
    """Tunerul cautarii oarbe (0.7.7, SCN; tfrc LinuxSat 164155: pana acum mereu primul tuner de satelit). Antena nu se
    misca, deci se cauta acolo unde sta antena canalului pornit: tunerul canalului de satelit pornit acum, cand e unul
    cu antena pusa (ScanerSatelit.slot_serviciu); altfel tunerul care are pozitia de acum (ultima pozitie a motorului,
    ScanerSatelit.pozitie_curenta), daca se stie; altfel primul (slot_satelit), ca pana acum. Cat merge o cautare
    (canalul e oprit) si cat ii stau rezultatele pe ecran fara alt canal pornit, tunerul ramane al ei (cerere["tuner"]),
    ca ecranul, pagina si "Scaneaza canalele" sa nu treaca pe alt tuner. ScanerSatelit = S."""
    sloturi = S.sloturi_satelit(nim)
    try:
        c = cautare()
        al_cautarii = (getattr(c, 'cerere', None) or {}).get('tuner')
        in_curs, ramasa = c.in_curs(), getattr(c, 'faza', NIMIC) != NIMIC
    except Exception as e:
        print('[HdsCautareOarba] tunerul cautarii: %s' % e)
        al_cautarii, in_curs, ramasa = None, False, False
    if al_cautarii not in sloturi:
        al_cautarii = None
    if al_cautarii is not None and in_curs:
        return al_cautarii
    slot, _pozitie = S.slot_serviciu(sesiune)
    if slot is not None and slot in sloturi:
        return slot
    if al_cautarii is not None and ramasa:
        return al_cautarii
    poz = S.pozitie_curenta(sesiune)
    slot = S.slot_pentru(nim, poz) if poz is not None else None
    return slot if slot is not None else S.slot_satelit(nim)


def slot_fizic(nim, slot):
    """Intrarea cu cablu a unui demodulator virtual FBC. Al doilea cablu ramane o radacina independenta.

    Topologia si connectedTo sunt deja validate de backendul propriu, fara deducerea mufei din numele cipului.
    """
    try:
        tuner = nim.nim_slots[slot]
        rol = getattr(tuner, 'fbc_role', 0)
        if rol == 3:
            return None
        mod = getattr(getattr(getattr(tuner, 'config', None), 'configMode', None), 'value', None)
        if rol != 2 and not (rol == 1 and mod == 'loopthrough'):
            return slot
        cap = nim.sec.hdsCapFbc(slot)
        if cap is None:
            return None
        radacina = nim.nim_slots[cap]
        if getattr(radacina, 'fbc_role', 0) != 1 or radacina.fbc_set_id != tuner.fbc_set_id:
            return None
        return cap
    except (AttributeError, IndexError, KeyError, TypeError):
        return None


def ocupat_fbc(nim, slot, sesiune):
    """Nu schimbam LNB-ul intrarii fizice folosite de o inregistrare, inclusiv de un demodulator virtual."""
    try:
        for serviciu in sesiune.nav.getRecordings():
            date = serviciu.frontendInfo().getFrontendData()
            altul = date.get('tuner_number')
            if altul is not None and slot_fizic(nim, int(altul)) == slot:
                return True
    except (AttributeError, TypeError, ValueError):
        pass
    return False


def _modele_tunere(S, nim, slot):
    """[(slot, modelul tunerului din Components/HdsLnb.citeste)]: tunerul cautarii intai, apoi celelalte tunere de
    satelit cu antena pusa (S.sloturi_satelit), fiecare citit o singura data."""
    try:
        from Components import HdsLnb
        sloturi = [slot] + [s for s in S.sloturi_satelit(nim) if s != slot]
    except Exception as e:
        print('[HdsCautareOarba] tunerele: %s' % e)
        return []
    rez = []
    for s in sloturi:
        try:
            rez.append((s, completeaza_diseqc(nim, s, HdsLnb.citeste(s, nim))))
        except Exception as e:
            print('[HdsCautareOarba] setarile tunerului %s: %s' % (s, e))
    return rez


def _model_tuner(HdsLnb, nim, slot):
    """Modelul tunerului (HdsLnb.citeste), pentru LNB-ul si comanda satelitului cautat. 0.7.8 (OB7, receptoarele cu
    doua tunere de satelit): tunerul pus "la fel ca" altul (equal; asa il pune singur HdsTunerB cand al doilea tuner are
    cablul lui) are cablul lui, dar LNB-urile si porturile celuilalt (ca NimManager.getSatListForNim, un singur pas pe
    connectedTo). HdsLnb da pentru el numai "foloseste setarile tunerului A", fara LNB-uri: cu canalul pornit pe el,
    satelitul canalului se cauta pe el fara comanda comutatorului, iar comutatorul, pornit din nou dupa inchiderea
    tunerului, ramanea pe primul port. Alegerile (alegeri_satelit) raman ca pana acum: ceilalti sateliti, pe tunerul de
    care tine."""
    model = HdsLnb.citeste(slot, nim)
    if model.get('mod') != 'equal':
        return model
    try:
        spre = HdsLnb._intSauNimic(HdsLnb._valoare(nim.getNimConfig(slot), 'connectedTo', ''))
    except Exception as e:
        print('[HdsCautareOarba] tunerul de care tine %s: %s' % (slot, e))
        return model
    if spre is None or spre == slot:
        return model
    # DiSEqC 1.1 (D11T4): setarile LNB-urilor sunt ale tunerului de care tine
    radacina = completeaza_diseqc(nim, spre, HdsLnb.citeste(spre, nim))
    if radacina.get('motiv') or not radacina.get('lnburi'):
        return model
    rez = dict(radacina)
    rez.update(slot=slot, litera=model.get('litera'), nume=model.get('nume'))
    return rez


def _model_cautare(nim, modele, slot):
    """Modelul tunerului slot din modele (_modele_tunere); la tunerul "equal", cel al tunerului de care tine (_model_tuner)."""
    model = dict(modele or []).get(slot)
    if (model or {}).get('mod') != 'equal':
        return model
    try:
        from Components import HdsLnb
        return _model_tuner(HdsLnb, nim, slot)
    except Exception as e:
        print('[HdsCautareOarba] tunerul %s: %s' % (slot, e))
        return model


def comutator(model):
    """Tunerul are mai multe LNB-uri fixe (comutator DiSEqC sau toneburst). Dupa ce enigma2 inchide tunerul (oprirea
    canalului), comutatorul ramane fara tensiune si porneste din nou pe primul port: acolo "cel pe care sta antena
    acum" nu inseamna nimic, iar o cautare fara comanda ajunge pe satelitul portului A (AS11, OB7)."""
    model = model or {}
    if model.get('motiv'):
        return False
    return len([l for l in model.get('lnburi') or [] if _lnb_fix(l)]) > 1


def pozitie_ultimul_canal():
    """Satelitul ultimului canal TV pornit (config.tv.lastservice: spatiul de nume DVB-S are pozitia in cei 16 biti de
    sus), sau None (canal de pe internet, cablu, terestru, nimic)."""
    try:
        from Components.config import config
        parti = (config.tv.lastservice.value or '').split(':')
        poz = int(parti[6], 16) >> 16 if len(parti) > 6 and parti[6] else 0
    except Exception:
        return None
    return poz if 0 < poz < 3600 else None


def pozitie_implicita(alegeri, slot):
    """La comutator, fara satelit stiut acum (canal de pe internet sau din cablu, nimic pornit, dupa "Scanează
    canalele"): satelitul ultimului canal TV, daca e pe acest tuner, altfel primul port; cu comanda lui, ca satelitul
    aratat sa fie cel cautat. alegeri = [(pozitie, slot)] din alegeri_satelit. Intoarce (pozitie, slot) sau None."""
    toate = [(p, s) for p, s in alegeri or [] if p is not None]
    # tunerul "equal" n-are alegeri ale lui: atunci ale tunerului de care tine
    fixe = [(p, s) for p, s in toate if s == slot] or toate
    if not fixe:
        return None
    ultimul = pozitie_ultimul_canal()
    for p, s in fixe:
        if p == ultimul:
            return p, s
    return fixe[0]


def alegeri_motor(S, nim, slot, sateliti, alegeri):
    """0.7.7 (M30): la tunerul cautarii cu motor (USALS sau DiSEqC 1.2) randul "Satelit" are si
    satelitii la care antena se poate roti: ai tunerului, in ordinea lui, fara cei spre care nucleul nu trimite comanda
    (locul antenei nestabilit, sub orizont: HdsLocul.refuzUsals) si fara cei deja in alegeri -> [(pozitie, slot)].
    Pana acum la motor ramanea numai pozitia de acum, cu nota "Antena nu se misca"."""
    try:
        if not S.are_motor(nim, slot):
            return []
    except Exception:
        return []
    try:
        from Components import HdsLocul
        refuz = HdsLocul.refuzUsals
    except Exception:
        refuz = None
    vazute = set(p for p, _s in alegeri or [])
    rez = []
    for p, _n in sateliti or []:
        if p is None or p in vazute:
            continue
        try:
            if refuz is not None and refuz(slot, p):
                continue
        except Exception:
            pass
        vazute.add(p)
        rez.append((int(p), slot))
    return rez


def secunde_rotire(de_la, la):
    """Cat poate dura cel mult rotirea antenei de pe de_la pe la: termenul acordului care o roteste
    (Hds/DabT2/tuner.Tuner: asezarea dupa arc + 45 s, cel mult 180 s); cu semnal la sosire se termina mai devreme."""
    try:
        from Hds.DabT2 import tuner as hds_tuner
        return min(int(hds_tuner.secunde_asezare(hds_tuner.arc_grade(de_la, la))) + 45, 180)
    except Exception:
        return 60


FEC_TEXT = {0: 'auto', 1: '1/2', 2: '2/3', 3: '3/4', 4: '5/6', 5: '7/8', 6: '8/9', 7: '3/5', 8: '4/5', 9: '9/10'}
MODULATIE_TEXT = {1: 'QPSK', 2: '8PSK', 3: 'QAM16', 4: '16APSK', 5: '32APSK'}
ROLLOFF_TEXT = {0: '0.35', 1: '0.25', 2: '0.20'}


def tp_rotire(poz, cunoscute):
    """Transponderul acordului care roteste antena (forma lui Hds/DabT2/tuner.parametri): cunoscutul cel mai lat al
    satelitului (rata de simbol cea mai mare: de obicei se prinde cel mai usor, iar cu semnal acordul se termina cand
    antena a ajuns; pe Octagonul de proba un 4000 kSym/s neprins a tinut rotirea 70 s in loc de ~20), cu FEC-ul,
    modulatia si roll-off-ul lui; fara cunoscute, unul oarecare pe pozitie: comanda motorului pleaca oricum."""
    bune = sorted(cunoscute or [], key=lambda t: (-int(t.get('symbol_rate') or 0),
                                                  int(t.get('system') or 0) != SISTEM_DVB_S))
    if bune:
        t = bune[0]
        s2 = int(t.get('system') or 0) == SISTEM_DVB_S2
        return {'frecventa': int(t.get('frequency') or 0), 'sr': int(t.get('symbol_rate') or 0),
                'pol': POLARIZARI[int(t.get('polarisation') or 0) % 4], 'pozitie': int(poz),
                'sistem': 'DVB-S2' if s2 else 'DVB-S',
                'modulatie': MODULATIE_TEXT.get(int(t.get('modulation') or 1), 'QPSK'),
                'fec': FEC_TEXT.get(int(t.get('fec') or 0), 'auto'),
                'rolloff': ROLLOFF_TEXT.get(int(t.get('rolloff') or 0), '0.35')}
    return {'frecventa': 11766000, 'sr': 27500000, 'pol': 'H', 'pozitie': int(poz), 'sistem': 'DVB-S',
            'modulatie': 'QPSK', 'fec': 'auto'}


# H8B9 (0.8.0): sonda programului (hds-blindscan --sonda: numai citiri, fara frontend, ~0,3 s) inaintea oricarei rotiri. Pe
# ZGEMMA H8.2H Plus si SE driverul tunerului lucreaza prin programul producatorului, fara libhi_msp.so si fara /proc/msp/tuner
# ("SONDA 1 proc-tuner-lipsa"): pana acum omul afla abia dupa ce antena cu motor se rotise pana la un minut. Sonda merge pe un
# fir separat (nicio asteptare pe firul interfetei), pornita de prima citire a antenei (deschiderea ecranului sau a paginii
# /blind); la pornirea cautarii raspunsul e de obicei gata, iar un tuner fara cautare oarba primeste mesajul pe loc, fara
# rotire si fara oprirea canalului. Raspunsul se tine minte pe tuner pana la repornirea interfetei (placa nu se schimba). Cat
# sonda nu a raspuns (sau n-a putut porni) nu se opreste nimic: cautarea merge ca inainte, iar programul isi spune singur
# eroarea.
_SONDA = {}
_SONDA_IN_LUCRU = set()
# 0.8.0 (BSH1): felul cautarii aflat de sonda: FEL_PASI ("SONDA 0 pasi": fara cautarea producatorului, acordari pe pasi)
_FEL = {}
# BSC0512A: pragul de pornire al unei acordari pe pasi, spus de sonda ("JURNAL pasi-asteptare-ms N ..."), in ms
_ASTEPTARE = {}
_DRIVER = {}


def _sonda_ruleaza(slot):
    import subprocess
    motiv = ''
    try:
        p = subprocess.run([PROGRAM, '--sonda', '--tuner', str(int(slot))], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        for linie in p.stdout.decode('utf-8', 'replace').splitlines():
            ev = citeste_eveniment(linie)
            if ev and ev.get('tip') == 'sonda' and ev.get('cod') == 1:
                motiv = ev.get('text', '').strip() or 'necunoscut'
            elif ev and ev.get('tip') == 'sonda' and ev.get('cod') == 0 and ev.get('text', '').strip() == FEL_PASI:
                _FEL[slot] = FEL_PASI
            parti = linie.split()
            if len(parti) >= 3 and parti[:2] == ['JURNAL', 'pasi-asteptare-ms'] and parti[2].isdigit():
                _ASTEPTARE[slot] = int(parti[2])
            if len(parti) == 3 and parti[:2] == ['JURNAL', 'pasi-driver-capabil']:
                _DRIVER[slot] = parti[2] == '1'
        _SONDA[slot] = motiv
        print('[HdsCautareOarba] sonda tunerului %s: %s' % (slot, motiv or 'merge'))
    except Exception as e:
        print('[HdsCautareOarba] sonda tunerului %s: %s' % (slot, e))
    finally:
        _SONDA_IN_LUCRU.discard(slot)


def porneste_sonda(slot):
    """Porneste sonda pe tunerul `slot` pe un fir separat (o singura data pe tuner); nimic pe Vu+ (alt program) sau fara
    programul nostru."""
    import os
    if slot is None or slot in _SONDA or slot in _SONDA_IN_LUCRU:
        return
    if model_vuplus() is not None or not os.path.exists(PROGRAM):
        return
    import threading
    _SONDA_IN_LUCRU.add(slot)
    fir = threading.Thread(target=_sonda_ruleaza, args=(slot,), name='HdsSondaOarba')
    fir.daemon = True
    fir.start()


def fel_sonda(slot):
    """0.8.0 (BSH1): FEL_PASI cand tunerul cauta pe pasi (dupa sonda), altfel ''."""
    return _FEL.get(slot, '')


def motiv_sonda(slot):
    """'' cand programul poate cauta pe tunerul `slot` sau nu stim inca; altfel textul pentru om (mesaj_eroare)."""
    cod = _SONDA.get(slot, '')
    return mesaj_eroare(cod) if cod else ''


def antena(sesiune, pozitie=None):
    """Ce stie receptorul despre antena tunerului de satelit: {"slot", "pozitie", "nume", "osc", "motor",
    "sateliti", "comutare", "alegeri", "motiv"}; motiv = de ce nu se poate cauta (text), altfel ''. comutare: portul
    DiSEqC / toneburst al satelitului aratat (comutare_din_lnb), numai cand satelitul e stiut.

    0.7.7 (WLD): alegeri = [(pozitie, nume, slot)], satelitii randului "Satelit" (alegeri_satelit; pozitia None =
    "cel pe care sta antena acum"); `pozitie` = satelitul ales acolo: cand e printre alegeri, tot ce intoarce (tunerul,
    oscilatoarele, comutarea, numele) e al lui; altfel ramane satelitul de pana acum (al canalului pornit)."""
    from Screens import ScanerSatelit as S
    rez = {'slot': None, 'pozitie': None, 'nume': '', 'osc': None, 'motor': False, 'sateliti': [], 'comutare': None,
           'alegeri': [], 'motiv': '', 'rotire': False, 'de_la': None, 'secunde_rotire': 0, 'fel': ''}
    nim = S._nimmanager()
    slot = tuner_cautare(S, nim, sesiune) if nim is not None else None
    if slot is not None:
        slot = slot_fizic(nim, slot)
    if slot is None:
        rez['motiv'] = _t('Receptorul nu are tuner de satelit.')
        return rez
    sateliti = S.sateliti_tuner(nim, slot)
    poz = S.pozitie_curenta(sesiune) if sateliti else None
    pozitii = [p for p, _n in sateliti]
    if poz not in pozitii:
        poz = pozitii[0] if len(pozitii) == 1 else None
    poz_antena, slot_antena = poz, slot
    modele = _modele_tunere(S, nim, slot) if sateliti else []
    if sateliti:
        try:
            nume = dict(S.sateliti_receptor(nim))
        except Exception:
            nume = {}
        nume.update(sateliti)
        alegeri = alegeri_satelit(modele, slot, poz, cu_comanda=model_vuplus() is None)
        # 0.7.8 (OB7): la comutator, fara satelit stiut, nu "cel pe care sta antena acum" (cautarea fara comanda ajungea
        # pe portul A), ci un satelit anume, cu comanda lui
        if poz is None and comutator(_model_cautare(nim, modele, slot)):
            implicit = pozitie_implicita(alegeri, slot)
            if implicit is not None:
                poz, slot = implicit
                poz_antena = poz
                alegeri = [(p, s) for p, s in alegeri if p is not None]
                sateliti = S.sateliti_tuner(nim, slot)
                pozitii = [x for x, _n in sateliti]
        alegeri += alegeri_motor(S, nim, slot, sateliti, alegeri)
        rez['alegeri'] = [(p, (nume.get(p) or S.text_pozitie(p)) if p is not None else text_satelit({}), s)
                          for p, s in alegeri]
        ales = pozitie_din(pozitie)
        if ales is not None and ales != poz:
            for p, s in alegeri:
                if p == ales:
                    slot, poz = s, p
                    sateliti = S.sateliti_tuner(nim, slot)
                    pozitii = [x for x, _n in sateliti]
                    break
    slot = slot_fizic(nim, slot)
    if slot is None:
        rez['motiv'] = mesaj_eroare('placa-necunoscuta')
        return rez
    rez['slot'] = slot
    try:
        rez['tuner_descriere'] = nim.nim_slots[slot].description
    except (AttributeError, IndexError, KeyError, TypeError):
        rez['tuner_descriere'] = ''
    rez['sateliti'] = sateliti
    rez['motor'] = bool(S.are_motor(nim, slot))
    # 0.7.7 (M30): satelitul ales nu e cel pe care sta antena cu motor: se roteste intai (porneste_pe_receptor)
    rez['de_la'] = poz_antena
    rez['rotire'] = bool(rez['motor'] and poz is not None and poz != poz_antena and slot == slot_antena)
    rez['secunde_rotire'] = secunde_rotire(poz_antena, poz) if rez['rotire'] else 0
    if not rez['sateliti']:
        rez['motiv'] = _t('Tunerul de satelit nu are niciun satelit configurat. Configurează antena în „Setări tuner”.')
        return rez
    rez['pozitie'] = poz
    if poz is not None:
        rez['nume'] = dict(rez['sateliti']).get(poz) or S.text_pozitie(poz)
    # H8B9: tunerul fara cautare oarba (sonda): mesajul pe loc, fara rotire
    vu = vuplus_pentru(slot)
    if vu is not None:
        rez['vuplus'] = vu
        rez['fel'] = FEL_PASI if vu.get('standard') else ''
        if vu.get('standard') and ocupat_fbc(nim, slot, sesiune):
            rez['motiv'] = mesaj_eroare('frontend-ocupat')
    else:
        porneste_sonda(slot)
        rez['motiv'] = motiv_sonda(slot)
        rez['fel'] = fel_sonda(slot)
        rez['driver_oarba'] = _DRIVER.get(slot, False)
        if slot in _ASTEPTARE:
            rez['asteptare_ms'] = _ASTEPTARE[slot]
    if rez['motiv']:
        return rez
    osc = None
    try:
        from Components import HdsLnb
        model = _model_cautare(nim, modele, slot)
        lnb = HdsLnb.lnbPentruSatelit(slot, poz if poz is not None else pozitii[0], nim, model=model)
        if lnb is not None:
            osc = HdsLnb.oscilatoareKhz(lnb)
            if osc is None:
                rez['motiv'] = _t('Căutarea oarbă nu merge printr-un LNB Unicable.')
                return rez
            if poz is not None:
                rez['comutare'] = comutare_din_lnb(lnb)
    except Exception as e:
        print('[HdsCautareOarba] LNB-ul: %s' % e)
    rez['osc'] = osc
    return rez


def _cunoscute_satelit(poz):
    from Screens import ScanerSatelit as S
    nim = S._nimmanager()
    try:
        bune, _sarite = S.transpondere_satelit(poz, nim.getTransponders(poz))
    except Exception as e:
        print('[HdsCautareOarba] transponderele satelitului %s: %s' % (poz, e))
        return []
    return bune


def _cunoscute_pentru(poz):
    """Cunoscutele satelitului pentru estimarea de pe ecran; [] fara satelit stiut sau fara receptor (probe)."""
    if poz is None:
        return []
    try:
        return _cunoscute_satelit(poz)
    except Exception as e:
        print('[HdsCautareOarba] cunoscutele pentru estimare: %s' % e)
        return []


def porneste_pe_receptor(sesiune, cerere):
    """Pornirea comuna (ecranul si pagina web): antena, cunoscutele, oprirea canalului, semnul paznicului, programul.
    Intoarce None sau textul refuzului."""
    c = cautare()
    if c.in_curs():
        return _t('O căutare oarbă e deja în curs pe acest receptor.')
    import os
    pe_vuplus = model_vuplus() is not None
    # 0.7.7 (WLD): satelitul ales in randul "Satelit" (cerere["pozitie"]); fara el, cel pe care sta antena
    a = antena(sesiune, cerere.get('pozitie'))
    if a['motiv']:
        return a['motiv']
    # Cipul si Frontend_Device au prioritate fata de fisierul modelului, care poate lipsi.
    vu = a.get('vuplus') or vuplus_pentru(a['slot'])
    if vu is not None:
        if vu.get('standard'):
            from Components import HdsOarbaVuplus as V
            motiv = V.verifica_standard(vu['frontend'])
            if motiv:
                return mesaj_eroare(motiv)
        elif not os.path.exists(vu['program']):
            return _instaleaza_vuplus(sesiune, cerere, vu)
    elif pe_vuplus:
        return mesaj_eroare('placa-necunoscuta')
    elif not os.path.exists(PROGRAM):
        return _t('Programul de căutare oarbă nu e instalat pe acest receptor. Îl aduce actualizarea software.')
    cerere = dict(cerere)
    cerere['tuner'] = a['slot']
    cerere['tuner_descriere'] = a.get('tuner_descriere', '')
    cerere['rata_min'] = prag_rata(cerere.get('rata_min'), cerere['tuner_descriere'])
    # satelitul aratat e si cel cautat: comutatorul lui se pune din nou (enigma2 a taiat tensiunea LNB-ului)
    cerere['comutare'] = a.get('comutare')
    if vu is not None:
        cerere['vuplus'] = vu
    poz = a['pozitie']
    # BSC0512A: catalogul satelitului da si polarizarile (L/R pe satelitii circulari), si la cautarea curata
    catalog = _cunoscute_satelit(poz) if poz is not None else []
    cerere['polarizari'] = polarizari_potrivite(cerere.get('polarizari'), catalog)
    cunoscute = catalog if not cerere.get('curata') else []
    sateliti = [p for p, _n in a['sateliti']]
    durata_paznic = DURATA_OARBA_S
    if (vu and vu.get('standard')) or (a.get('fel') == FEL_PASI and not vu):
        # 0.8.0 (BSH1): pe pasi cautarea poate tine mai mult decat paznicul de timp de pe celelalte cai
        cerere['fel'] = FEL_PASI
        pregatit = treceri(cerere, a.get('osc'))
        if not pregatit.get('eroare'):
            # cel mai rau caz: cunoscutele nu raspund (fara semnal, antena pe alt satelit) si se strabate toata banda
            cun = cunoscute_in_cautare(cunoscute, pregatit['benzi'], pregatit['polarizari'])
            trepte = trepte_din(cerere.get('trepte'))
            # BSC0512A: cu termenul tunerului (sonda) si ratele date programului (si in banda C); cunoscutele la termenul lor
            baza = a.get('asteptare_ms') or PASI_ASTEPTARE_MS
            est = (estimare_pasi_s(pregatit['treceri'], [], trepte, rate_pasi(trepte, pregatit['treceri'], cun), baza) +
                   len(cun) * PASI_SECUNDE_CUNOSCUT * max(1.0, baza / 200.0) + (PASI_CALIBRARE_S if cun else 0))
            plafon = PASI_TIMP_MAX_C_S if banda_c_in(pregatit['treceri']) else PASI_TIMP_MAX_S
            cerere['timp_max'] = min(plafon, max(TIMP_MAX_S, int(max(2, PASI_CRESTERE_MAX) * est)))
            if vu and vu.get('standard'):
                # Alte rate si timpi de acord decat profilul HiSi. Termen explicit, nu o estimare de viteza RF.
                cerere['timp_max'] = PASI_TIMP_MAX_S
            durata_paznic = max(DURATA_OARBA_S, int(cerere['timp_max']) + 300)

    def candidati():
        return dict((p, _cunoscute_satelit(p)) for p in sateliti)

    # canalul de pe tunerul de satelit se opreste (enigma2 inchide frontend-ul dupa ~3 s; programul asteapta 15 s)
    _COMUNA['sesiune'] = sesiune
    _COMUNA['standby'] = _in_standby()
    _COMUNA['repune'] = None
    try:
        if not _COMUNA['standby'] and sesiune is not None:
            ref = _serviciul_curent(sesiune)
            if ref is not None:
                _COMUNA['repune'] = ref
                sesiune.nav.stopService()
    except Exception as e:
        print('[HdsCautareOarba] oprirea canalului: %s' % e)
    try:
        from Components import HdsPaznic
        HdsPaznic.ocupat(CHEIE_PAZNIC, MOTIV_OARBA, durata_paznic)
    except Exception as e:
        print('[HdsCautareOarba] paznicul: %s' % e)
    from Screens import ScanerSatelit as S
    # stopService nu trece prin extensiile de zap: un program DVB-T2 sau un post DAB+ prin satelit si-ar tine releul si
    # sesiunea 8001 (deci tunerul) pana la ~20 s, mai mult decat asteapta programul. Cedeaza acum, ca la ServiceScan,
    # impreuna cu o scanare DVB-T2 / DAB+ care tine inca purtatorul.
    try:
        from Hds.DabT2 import imagine as hds_imagine
        hds_imagine.inainte_de_scanare(_t('Tunerul a fost dat căutării oarbe.'))
        S.elibereaza_cautarile()
    except Exception as e:
        print('[HdsCautareOarba] tunerul pentru cautare (DAB+ / DVB-T2): %s' % e)
    nume = dict((p, n or S.text_pozitie(p)) for p, n in a['sateliti'])
    if a.get('rotire'):
        refuz = _roteste_apoi_cauta(c, a, cerere, poz, cunoscute, candidati if len(sateliti) > 1 else None, nume)
    else:
        refuz = c.porneste(cerere, a['osc'], poz, cunoscute, a['nume'], candidati if len(sateliti) > 1 else None, nume)
    if refuz:
        _dupa_schimbare(c)
        return refuz
    _porneste_ceasul()
    return None


def _roteste_apoi_cauta(c, a, cerere, poz, cunoscute, candidati, nume_pozitii):
    """0.7.7 (M30): antena cu motor, satelit ales altul decat cel pe care sta: acord enigma2 pe un transponder al
    satelitului ales (SEC trimite comanda motorului, Hds/DabT2/tuner.Tuner asteapta oprirea si semnalul, cel mult
    termenul lui), apoi tunerul dat inapoi si programul pornit ca de obicei. Faza ROTIRE pe ecran si in pagina; EXIT o
    opreste (tunerul rotirii se da inapoi imediat). Fara semnal la sosire cautarea porneste totusi: antena a ajuns cat a
    putut, iar programul isi afla singur satelitul dupa prima treapta."""
    try:
        from Hds.DabT2 import tuner as hds_tuner
        if (cerere.get('vuplus') or {}).get('standard'):
            t = tuner_rotire_pe_slot(hds_tuner, a['slot'])
        else:
            t = hds_tuner.Tuner('oarba')
    except Exception as e:
        print('[HdsCautareOarba] tunerul rotirii: %s' % e)
        return mesaj_eroare('')
    refuz = c.roteste(poz, a.get('nume'), a.get('secunde_rotire'))
    if refuz:
        return refuz
    c.opreste_rotirea = t.elibereaza

    def gata(ok, mesaj):
        alocat = bool(getattr(t, 'alocari', 0))
        try:
            t.elibereaza()
        except Exception as e:
            print('[HdsCautareOarba] eliberarea tunerului rotirii: %s' % e)
        if c.faza != ROTIRE:
            return                          # oprita in timpul rotirii
        c.opreste_rotirea = None
        if not alocat:
            # acordul n-a pornit (tunerul ocupat): antena nu s-a miscat, deci nu se cauta pe alt satelit
            c.renunta(mesaj)
            return
        print('[HdsCautareOarba] rotirea spre %s gata (%s): pornesc cautarea' % (poz, 'semnal' if ok else mesaj))
        refuz2 = c.porneste(cerere, a['osc'], poz, cunoscute, a['nume'], candidati, nume_pozitii)
        if refuz2:
            c.renunta(refuz2)
        else:
            _porneste_ceasul()

    t.acordeaza(tp_rotire(poz, cunoscute), gata)
    return None


def tuner_rotire_pe_slot(T, slot):
    """Adaptor local pentru Tuner.acordeaza, al carui API alege implicit primul tuner al satelitului.

    Fixam intrarea si repregatim termenele motorului INAINTEA oricarei alocari sau tune, inclusiv la reincercari.
    Alocarea, urmarirea si anularea raman cele comune. Nu schimbam alegerea globala a slotului.
    """
    class RotirePeSlot(T.Tuner):
        def _aloca_si_acordeaza(self):
            self.slot, self._rotor = int(slot), True
            ultima = T.pozitie_motor_stiuta(self.slot)
            self._motor_la = ultima
            self._necunoscuta = ultima is None or T.pozitie_necunoscuta(ultima)
            arc = T.arc_grade(ultima, self._poz) if ultima != self._poz else 0.0
            self._asezare = T.secunde_asezare(arc)
            self._termen = min(self._asezare + 45, 180) if self._asezare else 20
            return super(RotirePeSlot, self)._aloca_si_acordeaza()

    return RotirePeSlot('oarba')


# ---------------------------------------------------------------- Vu+ Solo SE: programul producatorului, adus la cerere
def model_vuplus(cale=VUMODEL):
    """Modelul Vu+ cu drum de cautare oarba (MODELE_VUPLUS), din /proc/stb/info/vumodel, sau None."""
    try:
        with open(cale) as f:
            model = f.read(64).strip().lower()
    except (IOError, OSError):
        return None
    return model if model in MODELE_VUPLUS else None


def vuplus_pentru(slot, **unde):
    """{'adaptor', 'program', 'i2c', 'cip'} pentru tunerul din slot (HdsOarbaVuplus.program_pentru), sau None."""
    from Components import HdsOarbaVuplus as V
    vu = V.program_pentru(slot, **unde)
    if vu is not None:
        vu['adaptor'] = V.__file__
    return vu


def _arata(text):
    """Un mesaj pe televizor dupa o lucrare in fundal (instalarea programului Vu+), cand ecranul cautarii e inchis."""
    try:
        from Tools import Notifications
        from Screens.MessageBox import MessageBox
        Notifications.AddPopup(text, MessageBox.TYPE_INFO, 15, 'HdsCautareOarba')
    except Exception as e:
        print('[HdsCautareOarba] %s (%s)' % (text, e))


class _CeasSecunda(object):
    """Bataia de o secunda a instalarii programului Vu+ (eTimer), una singura pentru toti pasii."""

    def __init__(self, f):
        from enigma import eTimer
        self._t = eTimer()
        try:
            self._t.callback.append(f)
        except AttributeError:
            self._t.timeout.get().append(f)

    def start(self):
        self._t.start(1000, False)

    def stop(self):
        self._t.stop()


def _pe_fir(lucru, gata):
    """lucru() pe un fir separat, gata(rezultat, eroare) pe firul interfetei."""
    import threading
    from twisted.internet import reactor

    def alearga():
        rez, err = None, None
        try:
            rez = lucru()
        except Exception as e:
            err = e
        reactor.callFromThread(gata, rez, err)
    threading.Thread(target=alearga, name='HdsCautareOarba', daemon=True).start()


# 0.7.7 (BSC, e-mailul 6525, Vu+ Solo SE 0.7.6): fiecare pas al aducerii programului Vu+ are o limita de timp; pana atunci
# ecranul putea ramane pe „se descarca” fara sfarsit, iar esecul aparea numai ca fereastra, abia dupa inchiderea ecranelor.
# Acum pasul curent, cu timpul scurs, si motivul esecului se vad pe ecranul cautarii oarbe si in pagina web.
LIMITE_S = {'citesc': 120, 'lista': 300, 'astept': 300, 'instalare': 300}
TEXTE_PAS = {
    'citesc': N_('Pregătesc căutarea oarbă: citesc lista de programe (%s).'),
    'lista': N_('Pregătesc căutarea oarbă: descarc lista de programe de pe internet (%s).'),
    'astept': N_('Pregătesc căutarea oarbă: aștept să se termine altă instalare (%s).'),
    'instalare': N_('Pregătesc căutarea oarbă: instalez programul Vu+ (%s). Căutarea pornește singură după aceea.'),
}
TEXTE_TERMEN = {
    'citesc': N_('Lista de programe nu s-a putut citi în %d minute. Încearcă din nou.'),
    'lista': N_('Lista de programe de pe internet nu s-a descărcat în %d minute. Verifică legătura la internet și '
                'încearcă din nou.'),
    'astept': N_('Altă instalare ține receptorul ocupat de %d minute. Încearcă din nou după ce se termină.'),
    'instalare': N_('Instalarea programului Vu+ pentru căutarea oarbă nu s-a terminat în %d minute. Verifică legătura '
                    'la internet și încearcă din nou.'),
}
# cat timp se mai arata un esec (ecranul cautarii, pagina web), daca omul nu incearca din nou
ESEC_ARATAT_S = 600


def _ceas_text(secunde):
    secunde = max(0, int(secunde))
    return '%d:%02d' % (secunde // 60, secunde % 60)


class InstalareVuplus(object):
    """Aduce o singura data programul Vu+ (PACHET_VUPLUS) din feed, pe drumul Extensiilor (catalogul; lista de pe
    internet reimprospatata daca pachetul nu e in ea; lucrarea opkg), apoi cheama dupa() (care intoarce None sau textul
    unui refuz). Numai pe firul interfetei. Faze: nimic, citesc, lista, astept (alta lucrare opkg), instalare, gata, eroare.
    text(): pasul curent cu timpul scurs sau, dupa un esec, ce a cazut; il arata ecranul cautarii (ascultatorii) si pagina
    web (stare()). Fara ascultator (ecranul inchis), esecul vine si ca fereastra. Fiecare pas are limita lui (LIMITE_S)."""

    def __init__(self, X=None, pe_fir=None, ceas=None, arata=None, timp=None):
        self._x = X
        self._pe_fir = pe_fir or _pe_fir
        self._fabrica_ceas = ceas or _CeasSecunda
        self._ceas = None
        self._arata = arata or _arata
        self._timp = timp or time.time
        self.faza = 'nimic'
        self.dupa = None
        self.lucrare = None
        self.eroare = ''
        self._cand_eroare = 0
        self._din = 0                 # cand a inceput pasul curent
        self._citire = 0              # numarul citirii: raspunsul unei citiri ramase dupa termen nu mai conteaza
        self._lista_ceruta = False    # descarcarea listei pornita de noi (abia dupa ea lipsa pachetului e un raspuns)
        self._descarcare_veche = None  # STARE['descarcare'] dinaintea descarcarii noastre (motivul nu se ia de acolo)
        self._ascultatori = []

    def X(self):
        if self._x is None:
            from Components import HdsExtensiiLucru
            self._x = HdsExtensiiLucru
        return self._x

    # ---------------------------------------------------------------- starea, pentru ecran si pagina
    def in_curs(self):
        return self.faza in ('citesc', 'lista', 'astept', 'instalare')

    def esec_recent(self):
        return self.faza == 'eroare' and self._timp() - self._cand_eroare < ESEC_ARATAT_S

    def text(self):
        if self.in_curs():
            return _t(TEXTE_PAS[self.faza]) % _ceas_text(self._timp() - self._din)
        if self.esec_recent():
            return self.eroare
        return ''

    def stare(self):
        return {'faza': self.faza, 'in_curs': self.in_curs(), 'eroare': self.esec_recent(), 'text': self.text()}

    def adauga_ascultator(self, f):
        if f not in self._ascultatori:
            self._ascultatori.append(f)

    def scoate_ascultator(self, f):
        if f in self._ascultatori:
            self._ascultatori.remove(f)

    def _anunta(self):
        for f in list(self._ascultatori):
            try:
                f(self)
            except Exception as e:
                print('[HdsCautareOarba] ascultatorul instalarii: %s' % e)

    # ---------------------------------------------------------------- pasii
    def porneste(self, dupa):
        self.dupa = dupa
        if self.in_curs():
            return
        self._lista_ceruta = False
        self.eroare = ''
        self._citeste()

    def _pas(self, faza):
        self.faza = faza
        self._din = self._timp()
        if self._ceas is None:
            self._ceas = self._fabrica_ceas(self._bataie)
        self._ceas.start()
        self._anunta()

    def _opreste_ceasul(self):
        if self._ceas is not None:
            self._ceas.stop()

    def _citeste(self):
        self._citire += 1
        n = self._citire
        self._pas('citesc')
        self._pe_fir(self.X().incarcaCatalog, lambda catalog, eroare: self._catalog(catalog, eroare, n))

    def _esec(self, text):
        self.faza = 'eroare'
        self.eroare = text
        self._cand_eroare = self._timp()
        self.dupa = None
        self._opreste_ceasul()
        print('[HdsCautareOarba] programul Vu+: %s' % text)
        if not self._ascultatori:
            self._arata(text)
        self._anunta()

    def _ocupat(self):
        """o descarcare a listei sau o alta lucrare opkg (televizor sau pagina) in curs, ori rezerva feedului programata"""
        X = self.X()
        return bool(X.descarcareInCurs() or X.lucrareInCurs() or X.rezervaAsteapta())

    def _stare_descarcare(self):
        return (getattr(self.X(), 'STARE', None) or {}).get('descarcare')

    def _motiv_lista(self):
        """motivul dat de opkg pentru descarcarea listei pornita de noi, cand a cazut, sau '' (nu al uneia mai vechi)"""
        d = self._stare_descarcare()
        if not d or d is self._descarcare_veche or d.get('cod') in (0, None):
            return ''
        return d.get('motiv') or ''

    def _descarca_lista(self):
        """opkg update, pornit de noi, numai cand receptorul e liber; altfel bataia il porneste cand se elibereaza"""
        if self._ocupat():
            return False
        self._descarcare_veche = self._stare_descarcare()
        self._lista_ceruta = True
        self.X().pornesteDescarcarea()
        return True

    def _catalog(self, catalog, eroare, n=None):
        if (n is not None and n != self._citire) or self.faza != 'citesc':
            return
        if eroare is not None or catalog is None:
            return self._esec(_t('Nu am putut citi lista de programe. Încearcă din nou.'))
        X = self.X()
        p = catalog._toate.get(PACHET_VUPLUS)
        if p is None:
            if self._lista_ceruta:
                motiv = self._motiv_lista()
                if motiv:
                    return self._esec(_t('Lista de programe de pe internet nu s-a descărcat: %s') % motiv)
                return self._esec(_t('Programul Vu+ pentru căutarea oarbă nu e în lista de pe internet. Verifică '
                                     'legătura la internet și încearcă din nou.'))
            self._descarca_lista()
            # lista se citeste din nou la prima bataie dupa sfarsitul descarcarii (sau o porneste bataia, daca acum
            # lucra alt opkg)
            self._pas('lista')
            return
        if self._ocupat():
            self._pas('astept')
            return
        ocupat = X.motivOcupat()
        if ocupat is not None:
            return self._esec(ocupat[0])
        plan, eroare_plan = X.planInstalare(catalog, p)
        if plan is None:
            return self._esec(eroare_plan[0])
        from Components.PluginComponent import plugins
        # un program, nu o extensie: fara „Reporneste interfata” in rezultatul lucrarii
        plan['repornire'] = False
        self._pas('instalare')
        self.lucrare = X.pornesteLucrarea(plan, plugins=plugins, din_web=False)
        self.lucrare.asculta(self._lucrare)

    def _bataie(self):
        """o data pe secunda, cat ruleaza un pas: sfarsitul asteptarii, limita de timp, textul cu secundele"""
        if not self.in_curs():
            self._opreste_ceasul()
            return
        if self._timp() - self._din >= LIMITE_S[self.faza]:
            return self._termen()
        if self.faza in ('lista', 'astept') and not self._ocupat():
            if self.faza == 'lista' and not self._lista_ceruta:
                self._descarca_lista()
            else:
                return self._citeste()
        self._anunta()

    def _termen(self):
        faza = self.faza
        l, self.lucrare = self.lucrare, None
        if faza == 'instalare' and l is not None:
            l.lasa(self._lucrare)
            # opkg tacut de un minut (retea blocata): oprit, ca la EXIT in Extensii; altfel isi termina treaba singur
            try:
                if l.poateOpri():
                    l.opreste()
            except Exception as e:
                print('[HdsCautareOarba] oprirea instalarii: %s' % e)
        self._esec(_t(TEXTE_TERMEN[faza]) % (LIMITE_S[faza] // 60))

    def _lucrare(self, fel, *date):
        if fel != 'gata' or self.faza != 'instalare':
            return
        l, self.lucrare = self.lucrare, None
        rez = getattr(l, 'rezultat', None) or {}
        if rez and not rez.get('reusit'):
            motiv = rez.get('stare') or ''
            if motiv:
                return self._esec(_t('Programul Vu+ pentru căutarea oarbă nu s-a instalat: %s') % motiv)
            return self._esec(_t('Programul Vu+ pentru căutarea oarbă nu s-a putut instala.'))
        self.faza = 'gata'
        self._opreste_ceasul()
        dupa, self.dupa = self.dupa, None
        refuz = dupa() if dupa is not None else None
        if refuz:
            return self._esec(refuz)
        self._anunta()


_INSTALARE = []


def instalare_vuplus():
    if not _INSTALARE:
        _INSTALARE.append(InstalareVuplus())
    return _INSTALARE[0]


def _instaleaza_vuplus(sesiune, cerere, vu, i=None):
    """Porneste aducerea programului Vu+ si, la sfarsit, cautarea ceruta (fara alt pas al omului). Intoarce textul de aratat
    (pasul curent sau esecul); ecranul cautarii si pagina web il urmaresc apoi prin instalare_vuplus()."""
    import os
    i = i or instalare_vuplus()

    def dupa():
        if not os.path.exists(vu['program']):
            return _t('Instalarea programului Vu+ pentru căutarea oarbă nu a reușit. Verifică legătura la internet '
                      'și încearcă din nou.')
        return porneste_pe_receptor(sesiune, cerere)
    i.porneste(dupa)
    return i.text() or _t('Programul Vu+ pentru căutarea oarbă se instalează. Căutarea pornește singură după instalare.')


def scaneaza_canalele(sesiune):
    """'Scanează canalele': ServiceScan obisnuit pe cunoscute + noi. Intoarce None sau textul refuzului."""
    c = cautare()
    lista = c.lista_scanare()
    if c.in_curs() or not lista:
        return _t('Nu e nimic de scanat încă.')
    try:
        from enigma import eDVBFrontendParametersSatellite
        from Screens.ServiceScan import ServiceScan
        from Screens import ScanerSatelit as S
        # pe tunerul pe care s-a cautat (0.7.7, SCN), nu pe cel al canalului pornit intre timp
        slot = (c.cerere or {}).get('tuner')
        if slot is None:
            slot = antena(sesiune)['slot']
        parametri = [S.in_parametri(eDVBFrontendParametersSatellite, tp) for tp in lista
                     if not S.motiv_refuz(tp)]
        if not parametri:
            return _t('Nu e nimic de scanat încă.')
        flags = NIT_INFORMATIV | S.steag_golire(c.cerere)
        sesiune.open(ServiceScan, [{"transponders": parametri, "feid": slot, "flags": flags,
                                    "hds_fel": "satelit/oarba"}])
    except Exception as e:
        print('[HdsCautareOarba] ServiceScan: %s' % e)
        return _t('Scanarea canalelor nu a putut porni.')
    return None
