# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Keep the current four 13E carriers; restore only the recognized legacy NIT values."""
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as E


def update(raw):
    E.fromstring(raw)
    blocks = list(re.finditer(rb'<sat\s[^>]*\bposition="130"[^>]*>.*?</sat>', raw, re.S))
    if len(blocks) != 1:
        raise ValueError('13E: expected exactly one satellite block')
    block = blocks[0].group()
    changes = []
    for frequency, polarization, rate in ((11804000, 1, 29700000), (11938000, 0, 27500000),
                                         (12130000, 0, 27500000), (12169000, 0, 27500000)):
        matching = []
        for tag in re.findall(rb'<transponder\s[^>]*/>', block):
            attrs = E.fromstring(tag).attrib
            if attrs.get('frequency') == str(frequency) and attrs.get('polarization') == str(polarization):
                matching.append((tag, attrs))
        if len(matching) != 1:
            raise ValueError('13E: expected one transponder at %d' % frequency)
        tag, attrs = matching[0]
        values = (attrs.get('symbol_rate'), attrs.get('fec_inner'), attrs.get('system'), attrs.get('modulation'))
        if values not in (('30000000', '4', '1', '2'), (str(rate), '3', '1', '2')):
            raise ValueError('13E: source parameters changed at %d; review required' % frequency)
        new = tag.replace(('symbol_rate="%d"' % rate).encode(), b'symbol_rate="30000000"').replace(b'fec_inner="3"', b'fec_inner="4"')
        changes.append((tag, new))
    for old, new in changes:
        block = block.replace(old, new, 1)
    result = raw[:blocks[0].start()] + block + raw[blocks[0].end():]
    E.fromstring(result)
    return result


if __name__ == '__main__':
    path = Path(sys.argv[1])
    path.write_bytes(update(path.read_bytes()))
