# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Versiunea declarata local, fara importarea sau executarea pluginului."""
import ast
from functools import lru_cache
import os
import re

MAXIM = 256 * 1024
CHEI = ("PLUGIN_VERSION", "__version__")
VERSIUNE = re.compile(r"[0-9]+(?:\.[0-9]+){1,4}(?:[-+~][a-zA-Z0-9._-]+)?\Z")


@lru_cache(maxsize=128)
def _din_fisier(cale, timp, marime):
    if marime > MAXIM:
        return ""
    try:
        with open(cale, "rb") as stream:
            data = stream.read(MAXIM + 1)
        if len(data) > MAXIM:
            return ""
        if not cale.endswith(".py"):
            value = data.decode("utf-8-sig").strip()
            return value if VERSIUNE.fullmatch(value) else ""
        tree = ast.parse(data)
        found = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in CHEI:
                        value = node.value.value.strip()
                        if VERSIUNE.fullmatch(value):
                            found[target.id] = value
        return next((found[key] for key in CHEI if key in found), "")
    except (OSError, UnicodeError, ValueError, SyntaxError, RecursionError):
        return ""


def versiune(dosar):
    if not dosar:
        return ""
    for name in ("plugin.py", "__init__.py", "version.txt", "version"):
        cale = os.path.join(dosar, name)
        try:
            info = os.stat(cale)
        except OSError:
            continue
        value = _din_fisier(cale, info.st_mtime_ns, info.st_size)
        if value:
            return value
    return ""


def diferita(dosar, pachet):
    value = versiune(dosar)
    if not value or re.match(re.escape(value) + r"(?:[+~_-]|$)", pachet or ""):
        return ""
    return value
