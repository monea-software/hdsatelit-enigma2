# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""USB V20 with host kernel. Choice is consumed before USB init."""
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile



def _(text):
    """Translation upon use, including after changing the menu language."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)


def N_(text):
    """Catalog marker for texts translated only at display time."""
    return text

TITLU = N_("Imagini pe stick")
OPTIUNE = N_("Permite pornirea de pe stick")
NOTA = N_("Apasă OK pe o arhivă pentru instalare sau pe o imagine pentru pornire. La repornire revii în HD Satelit. Scoate stickul numai cu receptorul oprit.")
CERERE = 'etc/hds-stick-o-data'
COMUTATOR = '/usr/bin/hds-pornire-stick'
MANIFEST = '.hds-usb-v20.json'
RX_UUID = re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
# The native switch accepts a 31-byte directory name (11-byte prefix).
RX_SUB = re.compile(r'linuxrootfs([1-9][0-9]{0,19})')
_inapoi = [False]

def _b():
    from Components import HdsPornireStick
    return HdsPornireStick

def __getattr__(name):
    return getattr(_b(), name)

def _path(root, name):
    """Resolves absolute links in the chosen root, without following them in the host."""
    root = os.path.abspath(root or '/')
    pending = name.strip('/').split('/')
    done = []
    links = 0
    while pending:
        part = pending.pop(0)
        if part in ('', '.'): continue
        if part == '..':
            if not done: raise ValueError('cale-externa')
            done.pop(); continue
        current = os.path.join(root, *done, part)
        if os.path.islink(current):
            links += 1
            if links > 40: raise ValueError('legaturi-in-bucla')
            target = os.readlink(current)
            if target.startswith('/'): done=[]
            pending = target.split('/') + pending
        else: done.append(part)
    return os.path.join(root, *done)

def _text(root, name, limit=65536):
    try:
        with open(_path(root, name), 'rb') as f:
            data=f.read(limit+1)
        return data.decode('utf-8','replace') if len(data)<=limit else ''
    except (OSError, ValueError): return ''

def _sha(path):
    digest=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''): digest.update(block)
    return digest.hexdigest()

USB_O_DATA = True
MASINI = ('u57', 'u53', 'viper4kv20')

def _placa(root):
    data = _text(root, 'etc/hdsatelit-model')
    m = re.search(r'(?m)^machine=([a-z0-9]+)\s*$', data)
    return m[1] if m else ''

def _model(root):
    """The commercial model: the rules of the image, otherwise the network name, which the user may change."""
    build = re.findall(r'(?m)^machinebuild=(\S+)', _text(root, 'etc/hdsatelit-model'))
    return build[0] if build else _text(root, 'etc/hostname').strip()

def _partitie(root, nume):
    """mmcblk0pN of this name, when the memory really has it (the last ones may not fit), or ''. Also read by the check before init,
    which has only this file."""
    m = re.search(r'\bblkdevparts=(mmcblk[0-9]+):(\S+)', _text(root, 'proc/cmdline'))
    names = re.findall(r'\(([A-Za-z0-9_]+)\)', m[2]) if m else []
    part = '%sp%d' % (m[1], names.index(nume) + 1) if nume in names else ''
    return part if part and re.search(r'(?m)\s%s$' % part, _text(root, 'proc/partitions')) else ''

def _din_loc(root):
    """The system runs from a place of the memory (linuxrootfsN), as its initramfs mounts it: not in the command line, only as the
    root of the last mount on /. A guest of the stick is not one."""
    rez = False
    for line in _text(root, 'proc/self/mountinfo', 1048576).splitlines():
        a, _sep, b = line.partition(' - ')
        a, b = a.split(), b.split()
        if len(a) >= 5 and len(b) >= 2 and a[4] == '/' and b[0] != 'rootfs':
            rez = a[3] != '/' and not b[1].startswith('/dev/sd')
    return rez

def disponibil(radacina=None):
    # A u57 is sold under many names. The memory decides: with places of its own, the images go there (KXV2012A). An image at the root
    # of the memory cannot make places without moving itself, so there the stick stays, as in 0.8.0.
    if _placa(radacina) not in MASINI:
        return False
    cmd = _text(radacina, 'proc/cmdline')
    if '(bootoptions)' in cmd or 'rootsubdir=' in cmd or 'kexec=1' in cmd:
        return False
    # Without a readable table, a partition after the systems of a u57 may be the one with the places.
    return not (_din_loc(radacina) and (
        any(_partitie(radacina, n) for n in ('others', 'startup', 'other2')) or
        os.path.exists(_path(radacina, 'dev/block/by-name/others')) or
        not _partitie(radacina, 'rootfs') and re.search(r'\bmmcblk0p11\b', _text(radacina, 'proc/partitions'))))

def _identitate(host, dosar):
    placa = _placa(host)
    nume = _model(host)
    if not disponibil(host) or not re.fullmatch('[a-z0-9_-]+', nume) or _text(dosar,'etc/hostname').strip() != nume:
        raise ValueError('identitate-model')
    data = '\n'.join(_text(dosar, p) for p in ('etc/hdsatelit-model','usr/lib/enigma.info','etc/image-version'))
    modele = re.findall(r'(?m)^(?:machine|machinebuild)=[\x22\x27]?([a-zA-Z0-9_-]+)',data)
    if not modele or any(m.lower() not in (placa,nume) for m in modele):
        raise ValueError('alt-model')
    return placa

def initConfig():
    from Components.config import config, ConfigSubsection, ConfigYesNo
    try:
        return config.hds_usb_v20.pornit
    except (KeyError,AttributeError):
        config.hds_usb_v20=ConfigSubsection()
        config.hds_usb_v20.pornit=ConfigYesNo(default=disponibil())
    return config.hds_usb_v20.pornit

def seteaza(value, element=None):
    if value not in ('da','nu'): raise ValueError('activare')
    element=initConfig() if element is None else element
    if value=='nu': inapoi()
    element.value=value=='da'; element.save()
    from Components.config import configfile
    configfile.save()
    return bool(element.value)

def _modules(root, release):
    base=_path(root,'lib/modules/'+release)
    found={}
    if not os.path.isdir(base): return found
    for folder, dirs, files in os.walk(base, followlinks=False):
        dirs[:]=sorted(d for d in dirs if not os.path.islink(os.path.join(folder,d)))
        for name in sorted(files):
            if name.endswith(('.ko','.ko.xz','.ko.gz','.ko.zst')):
                full=os.path.join(folder,name)
                if os.path.islink(full) or not os.path.isfile(full): raise ValueError('modul-legatura')
                found[os.path.relpath(full,base).replace(os.sep,'/')]=_sha(full)
                if len(found)>20000: raise ValueError('prea-multe-module')
    return found

def _elf(root, name):
    path=_path(root,name)
    with open(path,'rb') as f: head=f.read(64)
    if len(head)<24 or head[:4]!=b'\x7fELF' or head[5] not in (1,2): raise ValueError('init-fara-elf')
    endian='<' if head[5]==1 else '>'
    return head[4],head[5],struct.unpack(endian+'H',head[18:20])[0]

def _dependinte(dosar):
    path=_path(dosar,'sbin/init')
    with open(path,'rb') as f:
        head=f.read(64)
        endian='<' if head[5]==1 else '>'
        if head[4]==1:
            offset=struct.unpack(endian+'I',head[28:32])[0]
            size,count=struct.unpack(endian+'HH',head[42:46])
        else:
            offset=struct.unpack(endian+'Q',head[32:40])[0]
            size,count=struct.unpack(endian+'HH',head[54:58])
        if count>256 or size>256 or offset>1024*1024: raise ValueError('elf-incomplet')
        dynamic=False
        for i in range(count):
            f.seek(offset+i*size);segment=f.read(size)
            if len(segment)<4: raise ValueError('elf-incomplet')
            if struct.unpack(endian+'I',segment[:4])[0]==3: dynamic=True
    if dynamic:
        command=next((p for p in ('/usr/sbin/chroot','/usr/bin/chroot','/sbin/chroot') if os.path.isfile(p)),None)
        if not command: raise ValueError('verificator-dependinte-absent')
        try:
            p=subprocess.run([command,dosar,'/lib/ld-linux-armhf.so.3','--list','/sbin/init'],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C'})
        except (OSError,subprocess.TimeoutExpired): raise ValueError('dependinte-init')
        if p.returncode: raise ValueError('dependinte-init')

def _boot_files(root):
    result={}
    for rel in ('etc/init.d','etc/rcS.d'):
        folder=_path(root,rel)
        if not os.path.isdir(folder): continue
        for name in sorted(os.listdir(folder)):
            if name.endswith('.hds-inainte'): continue
            path=_path(root,rel+'/'+name)
            if os.path.isfile(path): result[rel+'/'+name]=_sha(path)
    for rel in ('usr/bin/showiframe','etc/hostname','usr/lib/enigma.info','etc/fstab'):
        path=_path(root,rel)
        if os.path.isfile(path): result[rel]=_sha(path)
    return result

def verifica(dosar, radacina=None, nucleu=None, *, inventar=False):
    """Diagnostic does not read accounts. Checks real module identity, not just folder name."""
    host=radacina or '/'
    release=nucleu or os.uname().release
    try:
        with open(_path(dosar,MANIFEST),encoding='utf-8') as f: manifest=json.load(f)
        if manifest.get('format')!=1 or manifest.get('machine')!=_placa(host) or manifest.get('kernel')!=release:
            raise ValueError('manifest-sau-nucleu')
        _identitate(host, dosar)

        if _elf(host,'sbin/init.sysvinit')!=_elf(dosar,'sbin/init'):
            raise ValueError('abi-init')
        if _elf(host,'lib/ld-linux-armhf.so.3')!=_elf(dosar,'lib/ld-linux-armhf.so.3'):
            raise ValueError('abi-loader')
        # Listing a large drive must not hash every kernel module for every guest.
        # Selection, the installer and PID 1 always use the full verification below.
        if inventar:
            return dict(ok=True, motiv='')
        expected=_modules(host,release); actual=_modules(dosar,release)
        if not expected or actual!=expected or manifest.get('modules')!=expected:
            raise ValueError('module-diferite')
        # The two first-boot actions uninstall themselves. We
        # only accept removal, never a replacement or a new file.
        expected_boot = dict(manifest['boot'])
        for rel in ('etc/rcS.d/S99run-postinsts','etc/rcS.d/S15early-configure.sh'):
            if not os.path.lexists(os.path.join(_path(dosar,'etc/rcS.d'),os.path.basename(rel))):
                expected_boot.pop(rel,None)
        if expected_boot!=_boot_files(dosar): raise ValueError('pornire-modificata')
        for name in ('dev','proc','sys','run','tmp'):
            path=os.path.join(dosar,name)
            if os.path.islink(path) or not os.path.isdir(path): raise ValueError('dosar-sistem')
        if radacina is None: _dependinte(dosar)
        return dict(ok=True, motiv='', module=len(expected), kernel=release)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, struct.error) as error:
        return dict(ok=False,motiv=str(error) if isinstance(error,ValueError) else 'fisier-incomplet')

def _atomic(path,data):
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path+'.hds-nou','xb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(path+'.hds-nou',path)
    if os.name=='posix':
        fd=os.open(os.path.dirname(path),os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)

def pregatesteImagine(dosar,radacina=None,nucleu=None):
    """Only the USB copy. Scripts that write eMMC are removed from boot."""
    host=radacina or '/'; release=nucleu or os.uname().release
    placa = _identitate(host, dosar)
    if placa in MASINI:
        loader = _path(dosar, 'usr/share/apploader.bin')
        if os.path.isfile(loader):
            with open(loader,'rb') as f, open(_path(host,'dev/'+(_partitie(host,'loader') or 'mmcblk0p7')) if not radacina else
                    _path(host,'usr/share/apploader.bin'),'rb') as original:
                chunk = f.read(4194304)
                if len(chunk) != 4194304 or original.read(4194304) != chunk:
                    raise ValueError('apploader-diferit')

    src=_path(host,'lib/modules/'+release); dst=_path(dosar,'lib/modules/'+release)
    expected=_modules(host,release)
    if not expected: raise ValueError('module-gazda-absente')
    if not os.path.exists(dst+'.hds-inainte') or _modules(dosar,release)!=expected:
        if os.path.exists(dst): os.rename(dst,dst+'.hds-inainte')
        shutil.copytree(src,dst,symlinks=True,ignore=shutil.ignore_patterns('build','source'))
    # showiframe is the verified host one, with the same model name.
    show=_path(host,'usr/bin/showiframe')
    if os.path.isfile(show):
        target=_path(dosar,'usr/bin/showiframe')
        os.makedirs(os.path.dirname(target),exist_ok=True);shutil.copy2(show,target)
    info=_text(dosar,'usr/lib/enigma.info')
    if info:
        _atomic(_path(dosar,'usr/lib/enigma.info'), ('\n'.join(line for line in info.splitlines()
            if not re.match(r'\s*imagedir\s*=',line))+'\n').encode())
    unsafe=re.compile(r'(?:\bflash-apploader\b|\bflash_erase\b|\bofgwrite\b|force_ro|\bdd\s+[^\n]*of=[^\n]*(?:mmcblk|/dev/block))')
    init=_path(dosar,'etc/init.d')
    disabled=set()
    if os.path.isdir(init):
        for name in os.listdir(init):
            file=os.path.join(init,name)
            if name.endswith('.hds-inainte') or not os.path.isfile(file) or os.path.islink(file): continue
            if name in ('flash-apploader','partitions-by-name','resizerootfs','settings-restore') or unsafe.search(_text(dosar,'etc/init.d/'+name,1024*1024)):
                os.rename(file,file+'.hds-inainte');disabled.add(name)
        for rel in ('etc/rcS.d','etc/rc0.d','etc/rc6.d'):
            folder=_path(dosar,rel)
            if os.path.isdir(folder):
                for name in os.listdir(folder):
                    file=os.path.join(folder,name)
                    if os.path.islink(file) and os.path.basename(os.readlink(file)) in disabled: os.unlink(file)
    # We retain the host network rule before the board programs start.
    guard = _path(host,'etc/init.d/hds-netguard')
    if os.path.isfile(guard):
        target = _path(dosar,'etc/init.d/hds-netguard')
        with open(guard,'rb') as guard_file:
            _atomic(target,guard_file.read())
        os.chmod(target,0o755)
        link = os.path.join(_path(dosar,'etc/rcS.d'),'S41hds-netguard')
        if not os.path.lexists(link):
            os.symlink('../init.d/hds-netguard',link)
        if _path(dosar,'etc/rcS.d/S41hds-netguard') != target:
            raise ValueError('netguard')
    fstab=_text(dosar,'etc/fstab')
    if fstab:
        _atomic(_path(dosar,'etc/fstab'), ('\n'.join(line for line in fstab.splitlines()
            if not re.search(r'(?:mmcblk|/dev/block/by-name/(?:kernel|rootfs|loader))',line))+'\n').encode())
    for name in ('usr/lib/opkg/status','var/lib/opkg/status'):
        status=_text(dosar,name,16*1024*1024)
        if not status: continue
        output=[];package=''
        for line in status.splitlines():
            if line.startswith('Package:'): package=line.partition(':')[2].strip()
            if line.startswith('Status:') and re.search(r'(?:^kernel|driver|dvb-modules|dinobot|partitions-by-name|ofgwrite)',package):
                parts=line.split()
                if len(parts)==4: line='Status: %s hold %s'%(parts[1],parts[3])
            output.append(line)
        _atomic(_path(dosar,name),('\n'.join(output)+'\n').encode())
    for name in ('dev','proc','sys','run','tmp'):
        path=os.path.join(dosar,name)
        if os.path.islink(path): raise ValueError('dosar-sistem')
        os.makedirs(path,exist_ok=True)
    _atomic(_path(dosar,'.multinfo'),b'USB HDSatelit\n')
    _atomic(_path(dosar,'etc/.disableChkroot'), b'')
    manifest=dict(format=1,machine=placa,kernel=release,modules=expected,boot=_boot_files(dosar))
    _atomic(_path(dosar,MANIFEST),(json.dumps(manifest,sort_keys=True)+'\n').encode())
    result=verifica(dosar,host,release)
    if not result['ok']: raise ValueError(result['motiv'])
    return result

def _mixt(disc, radacina):
    return sum(bool(re.fullmatch(re.escape(disc)+r'[0-9]+', rand.split()[-1]))
               for rand in _text(radacina,'proc/partitions').splitlines() if rand.strip()) > 1

def _stickuri(radacina=None):
    B = _b()
    usb = {x['disc']:x for x in B.discuri(radacina)}
    selectate = {}
    for source,point,mountroot,kind in B._montari(radacina):
        match = re.fullmatch(r'/dev/(sd[a-z]+)[1-9][0-9]*',source)
        if not match or match[1] not in usb or kind!='ext4' or mountroot!='/' or point=='/':
            continue
        if source in selectate:
            continue
        path = B._cale(radacina,point)
        if not os.path.isdir(path) or os.path.islink(path):
            continue
        if not radacina:
            try:
                dev = os.stat(path).st_dev
                if dev != os.stat(source).st_rdev or dev == os.stat('/').st_dev or not os.access(path,os.W_OK):
                    continue
            except OSError:
                continue
        info = B.blkid(source,radacina)
        uuid = info.get('UUID','')
        dedicat = info.get('LABEL') in ('HDSFLASH','HDS-USB')
        if not RX_UUID.fullmatch(uuid) or (not dedicat and _mixt(match[1],radacina)):
            continue
        if any(os.path.lexists(os.path.join(path,f)) for f in ('sbin/init','etc/fstab','boot/uEnv.txt')):
            continue
        selectate[source] = dict(usb[match[1]],p2=source,montare=path,uuid=uuid,dedicat=dedicat)
    return sorted(selectate.values(),key=lambda x:(not x['dedicat'],x['p2']))

def _propriu(path):
    tag = os.path.join(path, MANIFEST)
    return not os.path.islink(path) and not os.path.islink(tag) and os.path.isfile(tag)

def descopera(radacina=None, monteaza=None, element=None):
    """The host consumes the single-use request before starting the guest."""
    state = locuri(radacina, monteaza, element)
    if state['stick'] and state['acum'] == 'flash':
        host = _b()
        base = state['stick']['montare']
        for row in state['locuri']:
            slot = row['loc']
            if slot != 'flash' and not row['strica']:
                host._revenire().inspect_slot(os.path.join(base, 'linuxrootfs' + slot), slot, None, True)
        host._revenire().instructions(base, _(NOTA))
    return state


def locuri(radacina=None,monteaza=None,element=None):
    B=_b(); enabled=bool((initConfig() if element is None else element).value)
    disks=_stickuri(radacina); st=disks[0] if disks else None
    current=pornitAcum(radacina)['loc']
    result=dict(disponibil=disponibil(radacina),activat=enabled,optiune=OPTIUNE,o_data_numai=True,
        stick=st,discuri=[d for d in B.discuri(radacina) if not _mixt(d['disc'],radacina)],locuri=[],liber='',acum=current,implicit='flash',o_data='',eroare=False,liber_octeti=0)
    result['locuri'].append(dict(loc='flash',imagine='HD Satelit',acum=current=='flash',implicit=True,
        o_data=False,porneste=current!='flash',sterge=False,strica=False))
    if st:
        names = os.listdir(st['montare'])
        result['liber'] = B.primulLiber(names)
        for name in sorted(names, key=lambda n: (len(n), n)):
            m=RX_SUB.fullmatch(name)
            if not m or os.path.islink(os.path.join(st['montare'],name)): continue
            path=os.path.join(st['montare'],name)
            if not _propriu(path): continue
            checked=verifica(path,radacina,inventar=True)
            result['locuri'].append(dict(loc=m[1],imagine=B._numeImagine(path),acum=current==m[1],implicit=False,
                o_data=False,porneste=enabled and checked['ok'] and current=='flash',sterge=current!=m[1],
                strica=not checked['ok'],motiv=checked['motiv']))
        try:
            v=os.statvfs(st['montare']);result['liber_octeti']=v.f_bavail*v.f_frsize
        except (AttributeError,OSError): pass
    return result

def randuri(stare):
    return [_('Instalează %s') % x['imagine'] if x.get('zip') else text
            for x,text in zip(stare['locuri'],_b().randuri(stare))]

def zipuri(radacina=None, monteaza=None):
    disks = _stickuri(radacina)
    if not disks: return []
    B = _b()
    base = disks[0]['montare']
    result = []
    for sub in ('', B.DOSAR_ZIP, 'images', 'imagini'):
        folder = os.path.normpath(os.path.join(base,sub))
        if os.path.realpath(folder) != folder: continue
        try:
            for n in sorted(os.listdir(folder)):
                f = os.path.join(folder,n)
                if n.lower().endswith('.zip') and not os.path.islink(f) and os.path.isfile(f):
                    result.append(dict(cale=f,nume=n,marime=B._marimeText(os.path.getsize(f))))
        except OSError:
            continue
    return result

def listaTV(stare):
    if stare.get('stick') and stare.get('liber') and stare.get('acum')=='flash':
        for z in zipuri():
            stare['locuri'].append(dict(loc='zip:'+z['nume'],imagine=z['nume'],zip=z['cale']))
    return stare

def nota(stare):
    if not stare.get('stick'):
        return _('Conectează un stick ext4. Dacă are mai multe partiții, folosește eticheta HDSFLASH pe cea pentru imagini.')
    return ('%s. ' % stare['stick']['p2']) + ('%s: %s. ' % (_(OPTIUNE),_('Da') if stare.get('activat') else _('Nu')))+_(NOTA) + ' ' + _b().spatiuStick(stare)
def publice(stare):
    result=_b().publice(stare)
    result.update(uuid=(stare.get('stick') or {}).get('uuid',''),activat=stare['activat'],
                  optiune=_(OPTIUNE),o_data_numai=True,nota=nota(stare))
    return result

def alege(loc,o_data=True,radacina=None,monteaza=None,element=None,uuid=None):
    if str(loc)=='flash' and pornitAcum(radacina)['loc'].isdigit(): return True,'HD Satelit'
    if _b().stareLucrare()['lucreaza']: return False,_(_b().OCUPAT)
    enabled=bool((initConfig() if element is None else element).value)
    if not enabled or not disponibil(radacina): return False,_('Activează mai întâi pornirea de pe stick.')
    state=locuri(radacina,element=element); st=state['stick']
    if uuid is not None and (not st or st['uuid']!=uuid):
        return False,_('Stickul ales nu mai este conectat.')
    if not st or not RX_SUB.fullmatch('linuxrootfs'+str(loc)): return False,_('Imaginea aleasă nu mai este pe stick.')
    path=os.path.join(st['montare'],'linuxrootfs'+str(loc)); checked=verifica(path,radacina)
    if not checked['ok']: return False,_('Imaginea are nevoie de refacere: ')+checked['motiv']
    # Init link is not followed for its change.
    init=os.path.join(radacina or '/','sbin/init')
    target=os.readlink(init) if os.path.islink(init) else ''
    if target not in ('init.sysvinit','/sbin/init.sysvinit') or not os.path.isfile(_path(radacina,COMUTATOR)) or (
            not radacina and (not os.access(COMUTATOR,os.X_OK) or state['acum']!='flash' or not _propriu(path))):
        return False,_('Pornirea obișnuită nu este cea așteptată. Păstrez imaginea de acum.')
    request=('root=UUID=%s rootsubdir=linuxrootfs%s rootfstype=ext4\n'%(st['uuid'].lower(),loc)).encode()
    try:
        _atomic(_path(radacina,CERERE),request)
        if os.path.islink(init+'.hds-original') and os.readlink(init+'.hds-original') in ('init.sysvinit','/sbin/init.sysvinit'):
            os.unlink(init+'.hds-original')
        os.symlink(target,init+'.hds-original')
        os.symlink(COMUTATOR,init+'.hds-nou');os.replace(init+'.hds-nou',init)
        if hasattr(os,'sync'): os.sync()
        _inapoi[0]=True
    except OSError:
        inapoi(radacina); return False,_('Alegerea nu s-a păstrat. Receptorul rămâne în HD Satelit.')
    return True,_b()._numeImagine(path)

def inapoi(radacina=None,monteaza=None):
    root=radacina or '/';init=os.path.join(root,'sbin/init')
    try:
        if os.path.islink(init) and os.path.basename(os.readlink(init))=='hds-pornire-stick':
            temp=init+'.hds-original'
            if not os.path.islink(temp): os.symlink('/sbin/init.sysvinit',temp)
            if os.readlink(temp) not in ('init.sysvinit','/sbin/init.sysvinit'): return False
            os.replace(temp,init)
        for name in (CERERE,'sbin/init.hds-nou','sbin/init.hds-original'):
            file=os.path.join(root,name)
            if os.path.lexists(file): os.unlink(file)
        if hasattr(os,'sync'): os.sync()
        _inapoi[0]=False
        return True
    except OSError: return False

def pornitAcum(radacina=None):
    for source,point,root,kind in _b()._montari(radacina):
        if point != '/' or kind != 'ext4': continue
        if source == '/dev/root' or re.fullmatch(r'/dev/mmcblk[0-9]+p[0-9]+',source):
            return dict(loc='flash',dev=source)
        slot = RX_SUB.fullmatch(root.lstrip('/'))
        if slot and source.startswith('/dev/sd'):
            return dict(loc=slot[1],dev=source)
    return dict(loc='',dev='')

def reporneste(sesiune,loc,o_data=True,dupa_ms=0,fabrica_ceas=None,radacina=None,monteaza=None,Standby=None,uuid=None):
    if sesiune is None: return False,_('Sesiunea receptorului nu este pornită.')
    ok,text=alege(loc,True,radacina,monteaza,uuid=uuid)
    if not ok: return ok,text
    def start():
        try:
            if Standby is None:
                from Screens import Standby as S
            else: S=Standby
            sesiune.openWithCallback(lambda *args:inapoi(radacina),S.TryQuitMainloop,2)
            return True
        except Exception:
            inapoi(radacina)
            return False
    try:
        if dupa_ms:
            from Components import HdsAlimentare
            HdsAlimentare.programeaza(start,dupa_ms,fabrica_ceas,nume='usb-v20')
        elif not start():
            return False,_('Repornirea a fost anulată.')
    except Exception:
        inapoi(radacina)
        return False,_('Repornirea a fost anulată.')
    return True,_('Receptorul pornește o dată în %s. Apoi revine în HD Satelit.')%text

def _extract(archive,member,target,progres=None):
    """All destinations are verified before the first write."""
    with archive.open(member) as stream,tarfile.open(fileobj=stream,mode='r:*') as tar:
        members=[]; names={};links=set();total=0
        for item in tar:
            if len(members)>=150000: raise ValueError('arhiva-prea-mare')
            members.append(item)
            if progres and len(members)%500==0:
                progres(_('Verific arhiva. Am citit %d fișiere.') % len(members))
        for m in members:
            if '..' in m.name.split('/') or (m.islnk() and '..' in m.linkname.split('/')):
                raise ValueError('cale-arhiva')
            name=posixpath.normpath(m.name)
            if name=='.' and m.isdir(): continue
            if name.startswith(('/','../')) or name=='..' or '\\' in name: raise ValueError('cale-arhiva')
            if name in names and not (m.isdir() and names[name].isdir()): raise ValueError('duplicat-arhiva')
            names[name]=m
            if m.issym() or m.islnk(): links.add(name)
            if m.isfile():
                total+=m.size
                if m.size>2*1024**3 or total>8*1024**3: raise ValueError('arhiva-prea-mare')
            elif not (m.isdir() or m.issym() or m.islnk() or m.ischr() or m.isblk() or m.isfifo()):
                raise ValueError('tip-arhiva')
        for name,m in names.items():
            parent=posixpath.dirname(name)
            while parent:
                if parent in links: raise ValueError('scriere-prin-legatura')
                parent=posixpath.dirname(parent)
            if m.islnk():
                dest=posixpath.normpath(m.linkname)
                if dest not in names or not names[dest].isfile(): raise ValueError('legatura-tare')
        if hasattr(os,'statvfs'):
            v=os.statvfs(target)
            if total+64*1024**2>v.f_bavail*v.f_frsize: raise ValueError('spatiu-insuficient')
        safe=[m for m in members if not (m.ischr() or m.isblk() or m.isfifo())]
        # The above validation keeps absolute Linux links from the image.
        def files():
            for i, member in enumerate(safe):
                if progres and i%500==0:
                    progres(_('Instalez imaginea. %d%%') % (100*i//len(safe)))
                yield member
        tar.extractall(target,members=files(),numeric_owner=True,filter='fully_trusted')

def instaleaza(sursa,loc='',setari=True,radacina=None,monteaza=None,**kwargs):
    if not disponibil(radacina): return False, _('Stick necunoscut.')
    B=_b();state=locuri(radacina);st=state['stick']
    if not st: return False,nota(state)
    if state['acum']!='flash': return False,_('Pornește mai întâi HD Satelit din memoria internă.')
    if os.path.lexists(os.path.join(radacina or '/', CERERE)): return False,_(B.OCUPAT)
    if sursa.get('uuid',st['uuid']) != st['uuid']: return False,_('Stickul ales nu mai este conectat.')
    loc=str(loc or state['liber'])
    if not RX_SUB.fullmatch('linuxrootfs'+loc): return False,_('Nu mai este un loc liber pe stick.')
    final=os.path.join(st['montare'],'linuxrootfs'+loc)
    if os.path.lexists(final): return False,_('Locul ales este deja ocupat.')
    cache=None
    stage=tempfile.mkdtemp(prefix='.hds-v20-',dir=st['montare'])
    try:
        kind=sursa.get('fel');file=sursa.get('cale','')
        def progres(n, total):
            B._progres(_(B.DESCARC) % ("%d%%" % (n * 100 // total) if total else B._marimeText(n)))
        if kind in ('adresa','feed'):
            cache=tempfile.mkdtemp(prefix='.hds-zip-',dir=st['montare'])
        if kind=='adresa':
            address=sursa.get('adresa','')
            if not B.RX_ADRESA.fullmatch(address): raise ValueError('adresa')
            file=B._descarcaAdresa(address,os.path.join(cache,'v20-descarcare.zip'),progres)
        elif kind=='feed':
            file,why=B._zipFeed(cache,progres)
            if not file: raise ValueError(why)
        elif kind!='zip' or file not in {z['cale'] for z in zipuri(radacina)}: raise ValueError('sursa')
        with zipfile.ZipFile(file) as archive:
            candidates=[n for n in archive.namelist() if n.endswith(('rootfs.tar.bz2','rootfs.tar.xz','rootfs.tar.gz'))]
            model=_model(radacina)
            dirs=((B.model(radacina).get('upd_path') or 'e2/update').strip('/'),'amiko/'+model,'dinobot/'+_placa(radacina),'dinobot/'+model,'e2/update',model)
            valid=[n for n in candidates if posixpath.dirname(n.removeprefix('./')) in dirs and
                   posixpath.basename(n) in ('rootfs.tar.bz2','rootfs.tar.xz','rootfs.tar.gz')]
            # Our archives have the same image in the folder of every loader.
            if len({(archive.getinfo(n).CRC,archive.getinfo(n).file_size) for n in valid})!=1: raise ValueError('arhiva-model')
            B._progres(_('Desfac imaginea pe stick.'))
            _extract(archive,valid[0],stage,B._progres)
        pregatesteImagine(stage,radacina)
        if not all(os.path.isfile(_path(stage,f)) for f in ('sbin/ldconfig','usr/bin/enigma2')):
            raise ValueError('sistem-incomplet')
        if os.path.lexists(final): raise ValueError('loc-ocupat')
        B._revenire().inspect_slot(stage, loc, None, True)
        os.rename(stage,final);stage=None
        B._revenire().instructions(st['montare'], _(NOTA))
        return True,_('Imaginea este în locul %s. Apasă OK pentru pornire. La repornire revii în HD Satelit.')%loc
    except (OSError,ValueError,tarfile.TarError,zipfile.BadZipFile) as e:
        return False,_('Imaginea nu a fost adăugată: ')+(str(e) if isinstance(e,ValueError) else _('arhivă incompletă'))
    finally:
        if cache and os.path.isdir(cache): shutil.rmtree(cache)
        if stage and os.path.isdir(stage): shutil.rmtree(stage)

def stergeLoc(loc,radacina=None,monteaza=None,**kwargs):
    if not disponibil(radacina) or not RX_SUB.fullmatch('linuxrootfs'+str(loc)): return False,_('Loc necunoscut.')
    state=locuri(radacina);st=state['stick']
    if not st: return False,_('Stickul nu este prezent.')
    if os.path.lexists(os.path.join(radacina or '/', CERERE)): return False,_(_b().OCUPAT)
    if kwargs.get('uuid',st['uuid'])!=st['uuid']: return False,_('Stickul ales nu mai este conectat.')
    path=os.path.join(st['montare'],'linuxrootfs'+str(loc))
    if not _propriu(path) or not os.path.isdir(path): return False,_('Locul nu mai există.')
    if any(point==path or point.startswith(path+'/') for src,point,root,kind in _b()._montari(radacina)):
        return False,_('Imaginea aleasă este folosită acum.')
    if os.path.ismount(path) or pornitAcum(radacina)['loc']==str(loc): return False,_('Imaginea aleasă este folosită acum.')
    shutil.rmtree(path)
    return True,_('Locul %s este liber.')%loc

def pregatesteStick(disc,radacina=None,ruleaza=None):
    if not disponibil(radacina): return False, _('Stick necunoscut.')
    B=_b();disks=B.discuri(radacina)
    if not re.fullmatch(r'sd[a-z]+',disc or '') or not any(d['disc']==disc for d in disks):
        return False,_('Stick necunoscut.')
    if os.path.lexists(os.path.join(radacina or '/', CERERE)): return False,_(B.OCUPAT)
    if _mixt(disc,radacina): return False,_('Păstrez partițiile acestui disc. Alege partiția ext4 cu eticheta HDSFLASH.')
    dev='/dev/'+disc
    mounts=[(source,point,root,kind) for source,point,root,kind in B._montari(radacina)
        if re.fullmatch(re.escape(dev)+r'[0-9]*',source)]
    if any(point=='/' for source,point,root,kind in mounts):
        return False,_('Receptorul folosește acum acest stick pentru pornire. Îl păstrez.')
    if any(line.split() and re.fullmatch(re.escape(dev)+r'[0-9]*',line.split()[0])
           for line in _text(radacina,'proc/swaps').splitlines()[1:]):
        return False,_('Stickul este folosit ca memorie suplimentară.')
    run=ruleaza or B._ruleaza
    for source,point,root,kind in sorted(mounts,key=lambda row:-len(row[1])):
        code,_iesire=run(['umount',point])
        if code:return False,_('Stickul este folosit. Îl păstrez așa cum este.')
    code,_iesire=run(['sfdisk','--wipe','always',dev],intrare=b'label: dos\n,,L\n')
    if code: return False,_('Partiția stickului nu a putut fi pregătită.')
    run(['blockdev','--rereadpt',dev])
    code,_iesire=run(['mkfs.ext4','-F','-L','HDS-USB',dev+'1'])
    if code: return False,_('Formatarea stickului nu a reușit.')
    run(['udevadm','trigger','--action=add','--subsystem-match=block'])
    return True,_('Stickul este pregătit pentru imagini.')

if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1]!='--check': raise SystemExit(2)
    report=verifica(sys.argv[2])
    print(json.dumps(report,ensure_ascii=True))
    raise SystemExit(0 if report['ok'] else 1)
