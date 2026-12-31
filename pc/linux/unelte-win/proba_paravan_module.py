# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""FWL1312A: ce asculta fiecare emulator pe Windows si daca Windows a pus vreo regula de paravan.

Porneste pe rand oscam, oscam-emu, oscam-retuned, oscam-smod si ncam cu configurarea de pornire a lui
HdsAccesWindows (din arborele imaginii dat cu --imagine), apoi citeste toate soclurile procesului (TCP Listen si
UDP) si regulile/evenimentele paravanului pentru calea executabilului.

  --radacina R   radacina HD Satelit (R/usr/bin/hds-cam/<modul>/<modul>.exe trebuie sa existe; se copiaza din
                 --exe-din daca lipsesc). O cale noua, fara regula, e singura proba valida pentru „nicio fereastra”.
  --exe-din D    dosarul hds-cam de unde se copiaza executabilele si runtime-ul (daca lipsesc in radacina).
  --prin-hds     porneste prin HdsAccesWindows.executa (calea din program), altfel direct.
  --module ...   numai aceste variante.

Iesire: JSON pe ecran si in --iesire. Codul 0 numai cand toate soclurile sunt pe loopback si nu a aparut nicio
regula noua de paravan pentru executabile.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

MODULE = ('oscam', 'oscam-emu', 'oscam-retuned', 'oscam-smod', 'ncam')
LOOPBACK = ('127.0.0.1', '::1', '::ffff:127.0.0.1')


def ps(cmd):
    out = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=120)
    return out.stdout.strip()


def pidurile(exe):
    """Toate procesele cu acest executabil (Cygwin se bifurca: pid-ul din Popen nu e mereu cel care asculta)."""
    exe = str(exe).replace('/', '\\').lower().replace("'", "''")
    text = ps("Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
        "$_.ExecutablePath.ToLower() -eq '%s' } | ForEach-Object { $_.ProcessId }" % exe)
    return [int(x) for x in text.split() if x.isdigit()]


def socluri(pids):
    if not pids:
        return []
    lista = ','.join(str(p) for p in pids)
    text = ps("$t=@(Get-NetTCPConnection -State Listen -OwningProcess %s -ErrorAction SilentlyContinue | "
        "ForEach-Object { 'tcp ' + $_.LocalAddress + ' ' + $_.LocalPort + ' ' + $_.OwningProcess }); "
        "$u=@(Get-NetUDPEndpoint -OwningProcess %s -ErrorAction SilentlyContinue | "
        "ForEach-Object { 'udp ' + $_.LocalAddress + ' ' + $_.LocalPort + ' ' + $_.OwningProcess }); "
        "($t+$u) -join \"`n\"" % (lista, lista))
    return [line.split() for line in text.splitlines() if line.strip()]


def opreste_tot(exe):
    for pid in pidurile(exe):
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True)


def reguli(cale):
    cale = str(cale).lower().replace('/', '\\')
    text = ps("$p=New-Object -ComObject HNetCfg.FwPolicy2; $p.Rules | Where-Object { $_.ApplicationName -and "
        "$_.ApplicationName.ToLower().StartsWith('%s') } | ForEach-Object { $_.Name + ' | ' + $_.ApplicationName }"
        % cale.replace("'", "''"))
    return [line for line in text.splitlines() if line.strip()]


def evenimente(cale, de_la):
    cale = str(cale).lower().replace('/', '\\')
    text = ps("Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Firewall With Advanced "
        "Security/Firewall'; StartTime=[datetime]'%s'} -ErrorAction SilentlyContinue | ForEach-Object { "
        "$x=[xml]$_.ToXml(); $d=@{}; foreach($e in $x.Event.EventData.Data){$d[$e.Name]=$e.'#text'}; "
        "if ($d['ApplicationPath'] -and $d['ApplicationPath'].ToLower().StartsWith('%s')) "
        "{ [string]$_.Id + ' ' + $d['ApplicationPath'] } }" % (de_la, cale.replace("'", "''")))
    return [line for line in text.splitlines() if line.strip()]


def pregateste(radacina, exe_din, nume):
    tinta = radacina / 'usr/bin/hds-cam' / nume / (nume + '.exe')
    if not tinta.is_file():
        if not exe_din:
            raise SystemExit('lipseste %s si nu e dat --exe-din' % tinta)
        tinta.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(exe_din) / nume / (nume + '.exe'), tinta)
    runtime = radacina / 'usr/bin/hds-cam/runtime'
    if not runtime.is_dir():
        shutil.copytree(Path(exe_din) / 'runtime', runtime)
    marcaj = radacina / 'usr/share/hdsatelit/acces-windows'
    marcaj.parent.mkdir(parents=True, exist_ok=True)
    marcaj.write_text('1')
    return tinta


def asteapta_port(exe, secunde=8):
    gasit = []
    for _ in range(int(secunde)):
        gasit = socluri(pidurile(exe))
        if any(s[0] == 'tcp' for s in gasit):
            time.sleep(1.5)
            return socluri(pidurile(exe))
        time.sleep(1)
    return gasit


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--imagine', required=True)
    a.add_argument('--radacina', required=True)
    a.add_argument('--exe-din')
    a.add_argument('--exe-aprobat', help='ia executabilele direct din acest hds-cam (cai deja aprobate), fara copie; '
        'numai pentru masurarea soclurilor, fara --prin-hds')
    a.add_argument('--prin-hds', action='store_true')
    a.add_argument('--module', nargs='*', default=list(MODULE))
    a.add_argument('--iesire')
    a.add_argument('--dvbapi-oprit', action='store_true', help='configurarea de pornire cu [dvbapi] enabled = 0 '
        '(cand ruleaza alt HD Satelit pe 19006: modulul nu se leaga de el)')
    a.add_argument('--fara-pmt', action='store_true', help='nu deschide 127.0.0.1:19006 (cand ruleaza HD Satelit)')
    o = a.parse_args()
    sys.path.insert(0, str(Path(o.imagine) / 'lib/python'))
    from Components import HdsAccesWindows as W
    radacina = Path(o.radacina).resolve()
    radacina.mkdir(parents=True, exist_ok=True)
    de_la = time.strftime('%Y-%m-%dT%H:%M:%S')
    reguli_inainte = reguli(radacina)
    rezultate = []
    pmt = None
    if not o.fara_pmt:
        try:
            pmt = socket.socket()
            pmt.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            pmt.bind(('127.0.0.1', 19006))
            pmt.listen(4)
        except OSError:
            pmt = None
    if pmt is None and not o.dvbapi_oprit:
        # alt HD Satelit tine 127.0.0.1:19006: emulatorul de proba s-ar lega de el
        raise SystemExit('19006 e ocupat de alt HD Satelit: foloseste --dvbapi-oprit')
    for nume in o.module:
        if o.exe_aprobat:
            tinta = Path(o.exe_aprobat) / nume / (nume + '.exe')
            (radacina / 'usr/share/hdsatelit').mkdir(parents=True, exist_ok=True)
            (radacina / 'usr/share/hdsatelit/acces-windows').write_text('1')
        else:
            tinta = pregateste(radacina, o.exe_din, nume)
        r = {'modul': nume, 'exe': str(tinta)}
        if o.dvbapi_oprit:
            conf = radacina / 'etc/tuxbox/config' / ('oscam' if nume == 'oscam-retuned' else nume)
            conf.mkdir(parents=True, exist_ok=True)
            prefix = 'ncam' if nume == 'ncam' else 'oscam'
            if not (conf / (prefix + '.conf')).exists():
                (conf / (prefix + '.conf')).write_text('[global]\nlogfile = stdout\n\n[dvbapi]\nenabled = 0\n'
                    'boxtype = pc-nodmx\n\n[webif]\nhttpport = 8888\nhttpallowed = 127.0.0.1,'
                    '192.168.0.0-192.168.255.255\n', encoding='utf-8')
        proces = None
        try:
            if o.prin_hds:
                W.executa(radacina, nume, 'start')
                pid = next(p for p, n in W.active(radacina).items() if n == nume)
            else:
                W.pregateste_configurarea(radacina, nume)
                conf = 'oscam' if nume == 'oscam-retuned' else nume
                env = dict(os.environ)
                env['PATH'] = os.pathsep.join((str(tinta.parent), str(tinta.parent.parent / 'runtime'),
                    env.get('PATH', '')))
                proces = subprocess.Popen([str(tinta), '-c', (radacina / 'etc/tuxbox/config' / conf).as_posix()],
                    cwd=str(radacina), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                pid = proces.pid
            r['pid'] = pid
            if pmt is not None:
                # dvbapi pc-nodmx iese spre 127.0.0.1:19006 (ca la HD Satelit): legatura si raspunsul la protocolul 3
                import struct
                pmt.settimeout(10)
                try:
                    legatura, adresa = pmt.accept()
                    with legatura:
                        legatura.settimeout(5)
                        legatura.sendall(struct.pack('!IHB', 0xffff0001, 3, 7) + b'Enigma2')
                        date = legatura.recv(4096)
                        r['dvbapi'] = adresa[0] == '127.0.0.1' and b'\xff\xff\x00\x02' in date
                except OSError as e:
                    r['dvbapi'] = False
                    r['dvbapi_eroare'] = str(e)
            r['socluri'] = asteapta_port(tinta)
            r['pe_retea'] = [s for s in r['socluri'] if s[1] not in LOOPBACK]
            r['panou'] = False
            for s in r['socluri']:
                if s[0] == 'tcp' and s[1] in LOOPBACK:
                    try:
                        from urllib.request import urlopen
                        with urlopen('http://127.0.0.1:%s/' % s[2], timeout=3) as raspuns:
                            r['panou'] = raspuns.status == 200
                    except OSError as e:
                        r['panou_eroare'] = str(e)
        except Exception as e:
            r['eroare'] = '%s: %s' % (type(e).__name__, e)
        finally:
            if o.prin_hds:
                try:
                    W.executa(radacina, nume, 'stop')
                except Exception as e:
                    r['oprire'] = str(e)
            elif proces is not None:
                proces.terminate()
                proces.wait(timeout=10)
            opreste_tot(tinta)
            r['ramase'] = pidurile(tinta)
        rezultate.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    if pmt is not None:
        pmt.close()
    time.sleep(3)
    reguli_dupa = reguli(radacina)
    final = {'radacina': str(radacina), 'de_la': de_la, 'module': rezultate,
        'reguli_inainte': reguli_inainte, 'reguli_dupa': reguli_dupa,
        'reguli_noi': [x for x in reguli_dupa if x not in reguli_inainte],
        'evenimente_paravan': evenimente(radacina, de_la)}
    final['bun'] = (all(not r.get('pe_retea') and not r.get('eroare') and r.get('socluri') is not None
        and (r.get('dvbapi') is True or o.dvbapi_oprit) for r in rezultate)
        and not final['reguli_noi'] and not final['evenimente_paravan'])
    final['dvbapi_probat'] = not o.dvbapi_oprit
    text = json.dumps(final, ensure_ascii=False, indent=2)
    print(text)
    if o.iesire:
        Path(o.iesire).write_text(text, encoding='utf-8')
    return 0 if final['bun'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
