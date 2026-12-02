#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Rezumat numeric al jurnalului zap pentru asistenta, fara nume, conturi sau URL."""
import argparse
import json
import re

MARCAJE = ('acordare', 'program', 'imagine', 'pmt', 'decodor', 'ca_pmt',
           'comanda_tuner', 'sec', 'blocare', 'eveniment_video', 'cadre', 'acordare_ceruta')
RX = re.compile(r'(?<![\w])(' + '|'.join(MARCAJE) + r') (-?\d+) ms\b')


def diferenta(values, first, last):
    a, b = values.get(first), values.get(last)
    return b-a if a is not None and b is not None and b >= a else None


def rezumat(lines):
    rows = {}
    for line in lines:
        if len(line) > 32768 or '[zap]' not in line:
            continue
        identity = re.search(r'\bzap_t0 (\d+) ms\b', line)
        if not identity:
            continue
        t0 = int(identity[1])
        # Coada canalului nu se parseaza: numele unui canal poate imita un marcaj.
        numeric = line.split(' | canal:', 1)[0]
        values = {key: int(value) if int(value) >= 0 else None for key,value in RX.findall(numeric)}
        if not values:
            continue
        row = rows.setdefault(t0, {'zap_t0_ms':t0, 'timpi_ms':{}})
        row['timpi_ms'].update(values)
        row['stare'] = ('imagine-tarzie' if 'imagine tarzie' in numeric else
                        'reusit' if 'reusit:' in numeric else
                        'fara-imagine' if 'fara imagine' in numeric else row.get('stare','incomplet'))
        if len(rows)>120:
            del rows[min(rows)]
    for row in rows.values():
        v=row['timpi_ms']
        row['intervale_ms'] = {
            'cerere_la_comanda_tuner': v.get('comanda_tuner'),
            'comanda_la_blocare': diferenta(v,'comanda_tuner','blocare'),
            'pmt_la_ca_pmt': diferenta(v,'pmt','ca_pmt'),
            'ca_pmt_la_imagine': diferenta(v,'ca_pmt','imagine'),
        }
        # Ultimul interval include modulul si decodarea, nu este timpul ECM.
        row['ecm_ms'] = None
        row['limita'] = 'CA PMT pana la imagine include accesul si decodarea; ECM se masoara separat.'
    return list(sorted(rows.values(),key=lambda r:r['zap_t0_ms']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('jurnal',nargs='?',default='/home/root/logs/hds-zap.log')
    args=parser.parse_args()
    # Ultimii 4 MiB, fara incarcare nelimitata a istoricului.
    with open(args.jurnal,'rb') as source:
        source.seek(0,2)
        offset=max(0,source.tell()-4*1024*1024)
        source.seek(offset)
        if offset: source.readline()
        text=source.read(4*1024*1024).decode('utf-8','replace')
    print(json.dumps({'format':1,'zapuri':rezumat(text.splitlines())},ensure_ascii=False,indent=2))


if __name__=='__main__': main()
