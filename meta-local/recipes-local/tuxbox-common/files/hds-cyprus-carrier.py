#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Add the confirmed Cyprus carrier to the installed scan list, preserving all other data."""
import re
from pathlib import Path
import xml.etree.ElementTree as ET

FIELDS = {'frequency':'11760000','symbol_rate':'16515000','polarization':'0','fec_inner':'4',
          'system':'1','modulation':'2','is_id':'0','pls_mode':'1','pls_code':'242133'}

def update(path):
    path=Path(path)
    text=path.read_text(encoding='utf-8')
    root=ET.fromstring(text)
    sat=next((s for s in root.findall('sat') if s.get('position')=='390'),None)
    if sat is None:
        raise ValueError('satellite 390 is missing')
    if any(all(t.get(k)==v for k,v in FIELDS.items()) for t in sat.findall('transponder')):
        return False
    block=re.search(r'<sat\b[^>]*\bposition="390"[^>]*>.*?</sat>',text,re.S)
    if block is None:
        raise ValueError('satellite 390 block is not readable')
    line='\t\t<transponder '+ ' '.join('%s="%s"'%(k,v) for k,v in FIELDS.items())+' />\n'
    end=text.rfind('</sat>',block.start(),block.end())
    text=text[:end]+line+text[end:]
    ET.fromstring(text)
    path.write_text(text,encoding='utf-8')
    return True

if __name__=='__main__':
    import sys
    update(sys.argv[1])
