#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Proba celor trei IPK originale prin Extensii, in copia de test Linux.

Ruleaza in containerul/WSL care gazduieste copia proprie, cu HDS_PROBA_WEB
si HDS_PROBA_IESIRE. Nu foloseste vreun receptor sau publicarea feedului.
"""
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = os.environ.get('HDS_PROBA_WEB', 'http://127.0.0.1')
OUT = Path(os.environ.get('HDS_PROBA_IESIRE', '.'))
PACKAGES = ('enigma2-plugin-extensions-hdsavioane', 'enigma2-plugin-extensions-tvmanager',
            'enigma2-plugin-systemplugins-hdsrutevechi')


def call(path, arguments=None):
    data = urlencode(arguments).encode() if arguments is not None else None
    request = Request(BASE + path, data=data, headers={'Origin': BASE})
    with urlopen(request, timeout=40) as response:
        return json.load(response)


def save(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (name + '.json')).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def action(kind, package):
    question = call('/api/extensions-' + kind, {'pas': 'intreaba', 'pachet': package})
    if not question.get('confirmare'):
        raise RuntimeError(question)
    answer = call('/api/extensions-' + kind, {'cod': question['confirmare']['cod'], 'pachet': package})
    save(kind + '-' + package, answer)
    if not answer.get('result'):
        raise RuntimeError(answer)
    for _ in range(90):
        state = call('/api/extensions?fila=instalate')
        work = state.get('lucrare') or {}
        if work.get('faza') == 'gata':
            save(kind + '-rezultat-' + package, state)
            if (work.get('rezultat') or {}).get('cod_opkg') != 0:
                raise RuntimeError(work)
            print(kind, package, 'cod=0', flush=True)
            return state
        time.sleep(1)
    raise RuntimeError('Lucrarea nu s-a incheiat: ' + package)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'restart':
        question = call('/api/extensions-restart', {'pas': 'intreaba'})
        answer = call('/api/extensions-restart', {'cod': question['confirmare']['cod']})
        save('repornire', answer)
        print('Repornire ceruta prin Extensii', flush=True)
        sys.exit(0)
    if mode == 'open':
        state = call('/api/extensions?fila=instalate')
        row = next(r for r in state['randuri'] if any(a.get('pachet') == sys.argv[2] for a in r['actiuni']))
        opening = next(a for a in row['actiuni'] if a['f'] == 'deschide')
        answer = call('/api/extensions-open', {'plugin': opening['plugin'], 'nume': opening['nume']})
        save('deschidere-' + sys.argv[2], answer)
        print(answer, flush=True)
        sys.exit(0)
    save('stare-' + mode + '-inainte', call('/api/extensions?fila=disponibile'))
    for package in PACKAGES:
        action(mode, package)
    save('stare-' + mode + '-dupa', call('/api/extensions?fila=instalate'))
