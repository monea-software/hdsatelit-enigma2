#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Instantanee limitate pentru asistenta, fara scrieri in drivere sau configurari.

Folosire: hds-proba-driver.py --interval 2 > /tmp/hds-proba-driver.json
Se compara doua stari ale aceluiasi canal/mod, apoi se revine la setarea initiala.
Absenta unui nod ramane absenta; nu devine confirmare a unui format HDMI.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import stat
import time

NODURI = (
    '/proc/device-tree/model', '/proc/device-tree/compatible', '/proc/sys/kernel/osrelease',
    '/sys/class/display/mode', '/sys/class/video/frame_width', '/sys/class/video/frame_height',
    '/sys/class/video/frame_rate', '/sys/class/tsync/pts_video', '/sys/class/tsync/pts_audio',
    '/sys/class/audiodsp/digital_codec',
    '/proc/stb/info/model', '/proc/stb/info/boxtype', '/proc/stb/info/chipset',
    '/proc/stb/video/videomode', '/proc/stb/video/videomode_choices',
    '/proc/stb/video/hdmi_colorspace', '/proc/stb/video/hdmi_colorspace_choices',
    '/proc/stb/video/hdmi_colordepth', '/proc/stb/video/hdmi_colordepth_choices',
    '/proc/stb/video/hdmi_colorimetry', '/proc/stb/video/hdmi_hdrtype',
    '/proc/stb/video/decodermode', '/proc/stb/video/decodermode_choices',
    '/proc/stb/avs/0/colorformat', '/proc/stb/avs/0/colorformat_choices',
    '/proc/stb/fp/fan_pwm', '/proc/stb/fp/fan_vlt', '/proc/stb/fp/fan_speed',
    '/proc/stb/fp/temp_sensor_avs', '/proc/stb/fp/temp_sensor',
    '/sys/class/graphics/fb0/virtual_size', '/sys/class/graphics/fb0/bits_per_pixel',
    '/sys/class/graphics/fb0/blank',
    '/proc/stb/lcd/xres', '/proc/stb/lcd/yres', '/proc/stb/lcd/bpp',
    '/proc/stb/lcd/oled_brightness', '/proc/stb/fp/oled_brightness',
    '/proc/mtd', '/proc/partitions', '/proc/stat',
    '/proc/msp/hdmi0', '/proc/msp/hdmi0_vo', '/proc/msp/hdmi0_sink',
) + tuple('/proc/stb/fb/dst_' + key for key in ('left', 'top', 'width', 'height')) + tuple('/proc/stb/vmpeg/%d/%s' % (i, key) for i in range(4)
          for key in ('dst_left', 'dst_top', 'dst_width', 'dst_height',
                      'xres', 'yres', 'framerate', 'aspect'))
MEMORIE = frozenset(('MemTotal', 'MemFree', 'MemAvailable', 'Buffers', 'Cached',
                    'SwapTotal', 'SwapFree', 'CmaTotal', 'CmaFree'))
PROCESE = frozenset(('enigma2', 'hds-hbbtv', 'hds-browser', 'WPEWebProcess',
                     'WPENetworkProce', 'WebKitWebProces', 'DmxPrivateChanC', 'libreader'))


def descrie_edid(raw):
    """Retine numai capabilitatile, fara seria sau numele afisajului."""
    if (len(raw) < 128 or raw[:8] != b'\x00\xff\xff\xff\xff\xff\xff\x00'
            or len(raw) != (1 + raw[126]) * 128 or len(raw) > 4096
            or any(sum(raw[pos:pos + 128]) % 256 for pos in range(0, len(raw), 128))):
        return {'stare': 'edid-invalid'}
    hdr = set()
    for offset in range(128, len(raw), 128):
        block = raw[offset:offset + 128]
        if block[0] != 2:
            continue
        end = block[2]
        if end == 0:
            continue
        if not 4 <= end <= 127:
            return {'stare': 'cta-invalid'}
        pos = 4
        while pos < end:
            length = block[pos] & 31
            tag = block[pos] >> 5
            data = block[pos + 1:pos + 1 + length]
            if pos + 1 + length > end:
                return {'stare': 'cta-invalid'}
            if tag == 7 and length >= 3 and data[0] == 6:
                hdr.update(name for bit, name in ((0, 'sdr'), (1, 'hdr-traditional'),
                                                  (2, 'pq'), (3, 'hlg')) if data[1] & (1 << bit))
            pos += length + 1
    return {'stare': 'citit', 'sha256': hashlib.sha256(raw).hexdigest(),
            'eotf': sorted(hdr), 'iesire_hdr_confirmata': False}


def edid(root):
    result = []
    for path in sorted(glob.glob(os.path.join(root, 'sys/class/drm/card*-HDMI-A-*/edid')))[:8]:
        real = os.path.realpath(path)
        if os.path.commonpath((os.path.realpath(root), real)) != os.path.realpath(root):
            result.append({'stare': 'cale-refuzata'})
            continue
        try:
            fd = os.open(real, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0))
            try:
                row = descrie_edid(os.read(fd, 4097)) if stat.S_ISREG(os.fstat(fd).st_mode) else {'stare': 'tip-refuzat'}
            finally:
                os.close(fd)
        except OSError as error:
            row = {'stare': 'necitit', 'errno': error.errno}
        row['nod'] = '/' + os.path.relpath(path, root).replace(os.sep, '/')
        result.append(row)
    return result or [{'stare': 'nod-absent', 'iesire_hdr_confirmata': False}]


def compara(first, last, ticks):
    """Un proces disparut/reutilizat nu produce CPU zero sau delta negativa."""
    elapsed = last['monotonic'] - first['monotonic']
    result = {'interval_s': elapsed, 'cpu': [], 'absente': [], 'noi': []}
    if elapsed <= 0 or ticks <= 0:
        result['stare'] = 'interval-invalid'
        return result
    for kind in ('procese', 'fire'):
        def identity(row):
            return (row.get('tgid', row['pid']), row['pid'], row['starttime'], row['nume'])
        before = {identity(row): row for row in first.get(kind, [])}
        after = {identity(row): row for row in last.get(kind, [])}
        for key in sorted(before.keys() - after.keys()):
            result['absente'].append({'tip': kind, 'pid': key[1], 'nume': key[3]})
        for key in sorted(after.keys() - before.keys()):
            result['noi'].append({'tip': kind, 'pid': key[1], 'nume': key[3]})
        for key in sorted(before.keys() & after.keys()):
            a, b = before[key], after[key]
            delta = b['utime'] + b['stime'] - a['utime'] - a['stime']
            row = {'tip': kind, 'pid': key[1], 'nume': key[3], 'starttime': key[2]}
            if delta < 0:
                row['stare'] = 'contor-regresat'
            else:
                row.update(stare='comparabil', procent_nucleu=round(100.0 * delta / ticks / elapsed, 3))
            for counter in ("voluntary_ctxt_switches","nonvoluntary_ctxt_switches","rchar","wchar","syscr","syscw"):
                if counter in a and counter in b and b[counter]>=a[counter]:
                    row[counter+"_delta"]=b[counter]-a[counter]
                    row[counter+"_pe_secunda"]=round((b[counter]-a[counter])/elapsed,3)
            if "wchan" in b: row["wchan_final"]=b["wchan"]
            result['cpu'].append(row)
    result['stare'] = 'comparat'
    return result


def geometrie(nodes):
    """Keep the two independent planes together; a grab is not an HDMI observation."""
    result = {'spatiu': [720, 576], 'confirmare_hdmi': False}
    for name, prefix in [('osd', '/proc/stb/fb')] + [('video%d' % i, '/proc/stb/vmpeg/%d' % i) for i in range(4)]:
        values = []
        for key in ('left', 'top', 'width', 'height'):
            row = nodes.get(prefix + '/dst_' + key, {})
            try:
                value = int(row['valoare'], 16) if row.get('stare') == 'citit' else None
            except (KeyError, ValueError):
                value = None
            values.append(value)
        result[name] = values if all(v is not None and 0 <= v <= 0x7fffffff for v in values) else None
    osd = result['osd']
    result['osd_redimensionat'] = None if osd is None else osd not in ([0, 0, 720, 576], [0, 0, 0, 0])
    return result


def quadpip(nodes):
    geometry = geometrie(nodes)
    current = nodes.get('/proc/stb/video/decodermode', {})
    choices = nodes.get('/proc/stb/video/decodermode_choices', {})
    mode = current.get('valoare') if current.get('stare') == 'citit' else None
    offered = choices.get('valoare', '').split() if choices.get('stare') == 'citit' else None
    return {'confirmat': False, 'mod_citit': mode, 'moduri_declarate': offered,
            'ferestre_citite': [geometry.get('video%d' % i) for i in range(4)],
            'mod_declarat': None if mode is None or offered is None else mode in offered}


def citeste(root, path):
    full = os.path.realpath(os.path.join(root, path.lstrip('/')))
    base = os.path.realpath(root)
    if os.path.commonpath((base, full)) != base:
        return {'stare': 'cale-refuzata'}
    try:
        fd = os.open(full, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0))
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return {'stare': 'tip-refuzat'}
            raw = os.read(fd, 4097)
        finally:
            os.close(fd)
        if len(raw) > 4096:
            return {'stare': 'prea-lung'}
        return {'stare': 'citit', 'valoare': raw.decode('utf-8', 'replace').strip()}
    except OSError as error:
        return {'stare': 'necitit', 'errno': error.errno}


def contoare(row):
    if row.get('stare') != 'citit':
        return None
    match = re.fullmatch(r'(\d+) \(([^\n]*)\) (.*)', row['valoare'])
    if not match or match[2] not in PROCESE:
        return None
    fields = match[3].split()
    try:
        return {'pid': int(match[1]), 'nume': match[2],
                'utime': int(fields[11]), 'stime': int(fields[12]),
                'starttime': int(fields[19]), 'rss_pagini': int(fields[21])}
    except (ValueError, IndexError):
        return None


def ventilator(nodes):
    result = {'rotire_fizica': None, 'reglare_termica': None}
    for name in ('pwm', 'vlt'):
        row = nodes.get('/proc/stb/fp/fan_' + name, {})
        try:
            value = int(row['valoare'], 16) if row.get('stare') == 'citit' else None
        except (KeyError, ValueError):
            value = None
        result[name] = value if value is not None and 0 <= value <= 255 else None
    row = nodes.get('/proc/stb/fp/fan_speed', {})
    match = re.fullmatch(r'\s*([0-9]{1,6})(?:\s+rpm)?\s*', row.get('valoare', ''), re.I) if row.get('stare') == 'citit' else None
    result['rpm'] = int(match[1]) if match else None
    result['tahometru'] = 'neconfirmat' if not match else ('pozitiv' if result['rpm'] else 'zero-neconfirmat')
    return result
def asteptari(root, prefix):
    """Numai simbolul de asteptare si contoare numerice, niciun descriptor sau text al aplicatiei."""
    out={}
    for file,keys in (("status",("voluntary_ctxt_switches","nonvoluntary_ctxt_switches")),
                      ("io",("rchar","wchar","syscr","syscw"))):
        row=citeste(root,prefix+"/"+file)
        if row.get("stare")!="citit":
            continue
        for line in row["valoare"].splitlines():
            name,sep,value=line.partition(":")
            if sep and name in keys and value.strip().isdigit():
                out[name]=int(value.strip())
    row=citeste(root,prefix+"/wchan")
    if row.get("stare")=="citit" and re.fullmatch(r"[a-zA-Z0-9_.+]{1,160}",row["valoare"]):
        out["wchan"]=row["valoare"]
    return out


STAT_NUMERE=frozenset(("running","seconds","bytes","mbit_s","reads","writes","gathers","eagain","eoverflow",
    "read_errors","last_errno","resync","write_ms","write_max_ms","loop_full","loop_dropped","loop_slow",
    "loop_retries","filter_ms","filter_max_ms","filter_pct","read_ms","read_max_ms","pauses","pause_ms"))

def statistici_ts(root):
    """Contoarele deja produse de filepush; nu deschide TS, filtre sau fisierele modulelor de acces."""
    paths=sorted(glob.glob(os.path.join(root,"tmp/hds-inregistrare-[0-9]*.stat")))[:16]
    last=os.path.join(root,"tmp/hds-inregistrare-ultima.stat")
    if os.path.isfile(last): paths.append(last)
    out=[]
    for path in paths:
        name=os.path.basename(path)
        if not re.fullmatch(r"hds-inregistrare-(?:[0-9]+|ultima)\.stat",name): continue
        row=citeste(root,"/tmp/"+name)
        if row.get("stare")!="citit": continue
        data={"fisier":name}
        for line in row["valoare"].splitlines():
            key,sep,value=line.partition("=")
            if key=="target" and value in ("dvr","file","pipe","socket","other"):
                data[key]=value
            elif sep and key in STAT_NUMERE and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",value):
                data[key]=float(value) if "." in value else int(value)
        seconds=data.get("seconds",0)
        reads=data.get("reads",0)
        if seconds>0 and reads>0 and "bytes" in data:
            data["octeti_per_citire"]=round(data["bytes"]/reads,2)
            data["citiri_per_secunda"]=round(reads/seconds,2)
        out.append(data)
    return out


def dispozitive_decodor(root):
    """Inventar lstat, fara open/ioctl pe decodor. Existenta dispozitivului nu dovedeste redarea."""
    result=[]
    for path in ("/dev/dvb/adapter0/video0","/dev/dvb/adapter0/audio0","/dev/dvb/adapter0/demux0",
                 "/dev/dvb/adapter0/frontend0","/dev/dvb/adapter0/dvr0","/dev/amvideo","/dev/tsync"):
        full=os.path.join(root,path.lstrip("/"))
        if os.path.commonpath((os.path.realpath(root),os.path.realpath(full))) != os.path.realpath(root):
            result.append({"nod":path,"stare":"cale-refuzata"})
            continue
        try:
            mode=os.lstat(full).st_mode
            result.append({"nod":path,"stare":"caracter" if stat.S_ISCHR(mode) else "alt-tip"})
        except OSError as e:
            result.append({"nod":path,"stare":"absent" if e.errno==2 else "necitit"})
    return {"redare_confirmata":False,"dispozitive":result}


def instantaneu(root='/'):
    nodes = {path: citeste(root, path) for path in NODURI}
    for path in sorted(glob.glob(os.path.join(root, 'sys/class/thermal/thermal_zone*/temp')))[:8]:
        relative = '/' + os.path.relpath(path, root).replace(os.sep, '/')
        nodes[relative] = citeste(root, relative)
    for pattern in ('proc/stb/sensors/temp*/name', 'proc/stb/sensors/temp*/value',
                    'proc/stb/sensors/temp*/unit', 'sys/class/hwmon/hwmon*/temp[0-9]*_input',
                    'sys/class/hwmon/hwmon*/fan[0-9]*_input'):
        for path in sorted(glob.glob(os.path.join(root, pattern)))[:8]:
            relative = '/' + os.path.relpath(path, root).replace(os.sep, '/')
            nodes[relative] = citeste(root, relative)
    mem = citeste(root, '/proc/meminfo')
    if mem.get('stare') == 'citit':
        mem['valoare'] = '\n'.join(line for line in mem['valoare'].splitlines()
                                  if line.split(':', 1)[0] in MEMORIE)
    nodes['/proc/meminfo'] = mem
    tasks = []
    threads = []
    # Niciun cmdline, environ, fd, settings, URL, PID list de modul ori fisier de cont.
    for path in sorted(glob.glob(os.path.join(root, 'proc/[0-9]*/stat')))[:4096]:
        row = citeste(root, '/' + os.path.relpath(path, root).replace(os.sep, '/'))
        counters = contoare(row)
        if counters is None:
            continue
        counters.update(asteptari(root,"/"+os.path.relpath(os.path.dirname(path),root).replace(os.sep,"/")))
        tasks.append(counters)
        if counters['nume'] == 'enigma2':
            for thread in sorted(glob.glob(os.path.join(os.path.dirname(path), 'task/[0-9]*/stat')))[:256]:
                row = citeste(root, '/' + os.path.relpath(thread, root).replace(os.sep, '/'))
                item = contoare(row)
                if item is not None and item['pid'] != counters['pid']:
                    item['tgid'] = counters['pid']
                    item.update(asteptari(root,"/"+os.path.relpath(os.path.dirname(thread),root).replace(os.sep,"/")))
                    # RSS este al procesului comun; nu se aduna inca o data pentru fiecare fir.
                    item.pop('rss_pagini', None)
                    threads.append(item)
    return {'monotonic': time.monotonic(), 'noduri': nodes, 'geometrie': geometrie(nodes), 'quadpip': quadpip(nodes), 'ventilator': ventilator(nodes), 'edid': edid(root),
            'procese': tasks[:64], 'fire': threads[:64], 'statistici_ts': statistici_ts(root), 'decodor': dispozitive_decodor(root)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--radacina', default='/')
    parser.add_argument('--interval', type=float, default=2)
    args = parser.parse_args()
    if not 0.1 <= args.interval <= 10:
        parser.error('intervalul trebuie sa fie intre 0.1 si 10 secunde')
    first = instantaneu(args.radacina)
    time.sleep(args.interval)
    result = {'format': 1, 'ceas_ticuri': os.sysconf('SC_CLK_TCK'),
              'pagina_octeti': os.sysconf('SC_PAGE_SIZE'),
              'instantanee': [first, instantaneu(args.radacina)],
              'limita': 'Valorile brute nu confirma singure HDMI, temperatura sau decodarea.'}
    result['comparatie'] = compara(*result['instantanee'], result['ceas_ticuri'])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
