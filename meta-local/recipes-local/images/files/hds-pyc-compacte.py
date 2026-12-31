# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Micsoreaza compilatele existente, pastrand sursele si instructiunile Python."""
import importlib.util
import dis
import marshal
import os
from pathlib import Path
import sys
import tempfile
import types


def instructiuni(cod):
    # Compilatorul poate uni constante egale cand dispar coloanele. Comparam
    # valorile folosite de instructiuni, nu pozitiile lor in tabela constanta.
    lista = list(dis.get_instructions(cod))
    pozitii = {i.offset: n for n, i in enumerate(lista)}
    pozitii[len(cod.co_code)] = len(lista)
    operatii = []
    for i in lista:
        if i.opcode in dis.hasconst:
            valoare = instructiuni(i.argval) if isinstance(i.argval, types.CodeType) else i.argval
        elif i.opcode in dis.hasjabs or i.opcode in dis.hasjrel:
            valoare = pozitii[i.argval]
        else:
            valoare = i.argrepr
        operatii.append((i.opname, valoare))
    exceptii = tuple((pozitii[e.start], pozitii[e.end], pozitii[e.target], e.depth, e.lasti)
        for e in dis.Bytecode(cod).exception_entries)
    doc = cod.co_consts[0] if cod.co_consts and isinstance(cod.co_consts[0], str) else None
    return (tuple(operatii), doc, cod.co_names, cod.co_varnames,
        cod.co_filename, cod.co_name, cod.co_qualname, cod.co_firstlineno,
        exceptii, cod.co_freevars, cod.co_cellvars,
        cod.co_argcount, cod.co_posonlyargcount, cod.co_kwonlyargcount,
        cod.co_nlocals, cod.co_stacksize, cod.co_flags)


def compacteaza(radacina, versiune):
    if '%d.%d' % sys.version_info[:2] != versiune:
        raise ValueError('versiunea Python nu corespunde imaginii')
    if any(p[2] is not None for p in compile('a = 1\n', '', 'exec').co_positions()):
        raise ValueError('este necesar -X no_debug_ranges')
    baza = Path(radacina).resolve()
    dosar = baza / 'usr/lib/enigma2/python'
    if not dosar.is_dir() or not dosar.resolve().is_relative_to(baza):
        raise ValueError('dosarul Python lipseste din radacina')
    numar = castig = pastrate = 0
    for sursa in sorted(dosar.rglob('*.py')):
        cache = sursa.with_suffix('.pyc')
        if sursa.is_symlink() or cache.is_symlink():
            continue
        if not sursa.resolve().is_relative_to(dosar) or not cache.is_file():
            continue
        vechi = cache.read_bytes()
        if vechi[:4] != importlib.util.MAGIC_NUMBER:
            raise ValueError('compilat pentru alta versiune Python: %s' % cache)
        cod = marshal.loads(vechi[16:])
        nou = compile(sursa.read_bytes(), cod.co_filename, 'exec', optimize=1,
            dont_inherit=True)
        if instructiuni(cod) != instructiuni(nou):
            pastrate += 1
            continue
        # Antetul si datele raman cele ale pachetului. Nu schimbam validarea
        # cache-ului, sursa, docstringurile sau numerele randurilor din erori.
        date = vechi[:16] + marshal.dumps(nou)
        if len(date) > len(vechi):
            pastrate += 1
            continue
        stare = cache.stat()
        fd, nume = tempfile.mkstemp(prefix='.hds-pyc-', suffix='.tmp', dir=cache.parent)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(date)
            os.chmod(nume, stare.st_mode & 0o7777)
            if hasattr(os, 'chown'):
                os.chown(nume, stare.st_uid, stare.st_gid)
            os.utime(nume, ns=(stare.st_atime_ns, stare.st_mtime_ns))
            os.replace(nume, cache)
        finally:
            if os.path.exists(nume):
                os.unlink(nume)
        castig += len(vechi) - len(date)
        numar += 1
    print('compilate compacte: %d module, %d octeti recuperati, %d pastrate' % (numar, castig, pastrate))
    return numar, castig


if __name__ == '__main__':
    compacteaza(*sys.argv[1:])
