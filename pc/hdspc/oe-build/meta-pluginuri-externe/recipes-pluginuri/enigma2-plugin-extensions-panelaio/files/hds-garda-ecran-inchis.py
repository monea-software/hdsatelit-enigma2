#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-3.0-only (as AIO Panel)
#
# HD Satelit fix for AIO Panel 18.0.0-hds2, applied by the recipe to the audited edition (after its sha256 manifest
# matched), in the style of the author's change_once (tools/build_hdsatelit.py): every change must match exactly once,
# otherwise nothing is written and the build stops.
#
# runtime.py, PanelAIO.update_function_description: post_initial_setup (onShown) calls it through
# reactor.callLater(0.5, ...). When the screen is closed within that half second, Screen.doClose has already emptied the
# screen (its items and __dict__): self.tabs raised AttributeError and the except branch then raised
# KeyError: 'function_description' (runtime.py line 4968 of the edition, seen by a user on 14.11.2026). The screen sets
# self._closed = True in onClose (_stop_health_timer); a closed screen has nothing to describe, so the method returns.
#
# Usage: hds-garda-ecran-inchis.py <directory of the edition>   (exit 0 = applied, 1 = an anchor did not match)
import os
import sys

FILE = 'runtime.py'
CHANGES = (
    ('    def update_function_description(self):\n'
     '        """Aktualizuje opis funkcji na podstawie zaznaczonego elementu"""\n'
     '        try:\n',
     '    def update_function_description(self):\n'
     '        """Aktualizuje opis funkcji na podstawie zaznaczonego elementu"""\n'
     '        # HD Satelit: called by reactor.callLater; a closed screen (Screen.doClose empties it) has nothing to show\n'
     '        if getattr(self, "_closed", False) or "function_description" not in self:\n'
     '            return\n'
     '        try:\n'),
    ('            self["function_description"].setText(description)\n'
     '\n'
     '        except Exception as e:\n'
     '            # W przypadku b\u0142\u0119du po prostu wyczy\u015b\u0107 opis\n'
     '            self["function_description"].setText("")\n',
     '            self["function_description"].setText(description)\n'
     '\n'
     '        except Exception as e:\n'
     '            # W przypadku b\u0142\u0119du po prostu wyczy\u015b\u0107 opis\n'
     '            try:\n'
     '                self["function_description"].setText("")\n'
     '            except Exception:\n'
     '                pass\n'),
)


def apply(text):
    """the fixed text; ValueError when an anchor is missing or not unique"""
    for old, new in CHANGES:
        n = text.count(old)
        if n != 1:
            raise ValueError('anchor found %d times (expected 1): %r' % (n, old.splitlines()[0]))
        text = text.replace(old, new)
    return text


def main(argv):
    if len(argv) != 2:
        sys.stderr.write('usage: %s <edition directory>\n' % argv[0])
        return 2
    path = os.path.join(argv[1], FILE)
    with open(path, 'rb') as f:
        text = f.read().decode('utf-8')
    try:
        new = apply(text)
    except ValueError as e:
        sys.stderr.write('hds-garda-ecran-inchis: %s: %s\n' % (path, e))
        return 1
    compile(new, path, 'exec')
    with open(path, 'wb') as f:
        f.write(new.encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
