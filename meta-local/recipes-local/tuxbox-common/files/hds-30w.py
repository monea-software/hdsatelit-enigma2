# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pastreaza reparatia MIS1 si cand lista instalata vine din SatBase."""
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as E


def update(raw):
    E.fromstring(raw)
    satellites=list(re.finditer(rb'<sat\s[^>]*\bposition="-300"[^>]*>.*?</sat>',raw,re.S))
    if len(satellites)!=1:raise ValueError('30W: expected one satellite block')
    satellite=satellites[0]
    block=satellite.group()
    candidates=[]
    for match in re.finditer(rb'<transponder\s[^>]*/>',block):
        attrs=E.fromstring(match.group()).attrib
        if attrs.get('frequency') in ('11330000','11329500') and attrs.get('polarization')=='0':
            candidates.append((match,attrs))
    if len(candidates)!=1:raise ValueError('30W: expected one 11329.5H carrier')
    match,attrs=candidates[0]
    expected={'symbol_rate':'9140000','fec_inner':'3','system':'1','modulation':'2','pls_mode':'1','pls_code':'174526'}
    if any(attrs.get(key)!=value for key,value in expected.items()):
        raise ValueError('30W: carrier parameters changed; review required')
    if attrs['frequency']=='11329500' and 'is_id' not in attrs:return raw
    if attrs['frequency']!='11330000' or attrs.get('is_id')!='1':
        raise ValueError('30W: unexpected stream selection; review required')
    tag=match.group().replace(b'frequency="11330000"',b'frequency="11329500"',1)
    tag,n=re.subn(rb'\s+is_id="1"',b'',tag,count=1)
    if n!=1:raise ValueError('30W: stream selection not found')
    start=satellite.start()+match.start()
    end=satellite.start()+match.end()
    result=raw[:start]+tag+raw[end:]
    E.fromstring(result)
    return result


if __name__=='__main__':
    path=Path(sys.argv[1])
    path.write_bytes(update(path.read_bytes()))
