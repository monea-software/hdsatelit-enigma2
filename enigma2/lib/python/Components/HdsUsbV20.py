# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""USB V20 cu nucleul gazdei. Alegerea este consumata inaintea initului USB."""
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
    """Traducere la folosire, inclusiv dupa schimbarea limbii meniului."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)


def N_(text):
    """Marcaj de catalog pentru textele traduse abia la afisare."""
    return text

TITLU = N_("Imagini pe stick")
OPTIUNE = N_("Permite pornirea de pe stick")
NOTA = N_("Pornirea de pe stick este o singură dată. Următoarea pornire revine în HD Satelit. MENU: activare, imagine nouă sau pregătirea stickului.")
CERERE = 'etc/hds-stick-o-data'
COMUTATOR = '/usr/bin/hds-pornire-stick'
MANIFEST = '.hds-usb-v20.json'
RX_UUID = re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
RX_SUB = re.compile(r'^linuxrootfs([1-9][0-9]?)$')
_inapoi = [False]

def _b():
    from Components import HdsPornireStick
    return HdsPornireStick

def __getattr__(name):
    return getattr(_b(), name)

def _path(root, name):
    """Rezolva legaturile absolute in radacina aleasa, fara a le urma in gazda."""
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

def disponibil(radacina=None):
    data=_text(radacina,'etc/hdsatelit-model')
    return bool(re.search(r'(?m)^machine=u57\s*$',data))

def initConfig():
    from Components.config import config, ConfigSubsection, ConfigYesNo
    try:
        return config.hds_usb_v20.pornit
    except (KeyError,AttributeError):
        config.hds_usb_v20=ConfigSubsection()
        config.hds_usb_v20.pornit=ConfigYesNo(default=False)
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

def verifica(dosar, radacina=None, nucleu=None):
    """Diagnosticul nu citeste conturi. Verifica identitatea reala a modulelor, nu doar numele dosarului."""
    host=radacina or '/'
    release=nucleu or os.uname().release
    try:
        with open(_path(dosar,MANIFEST),encoding='utf-8') as f: manifest=json.load(f)
        if manifest.get('format')!=1 or manifest.get('machine')!='u57' or manifest.get('kernel')!=release:
            raise ValueError('manifest-sau-nucleu')
        if _text(host,'etc/hostname').strip()!='viper4kv20' or _text(dosar,'etc/hostname')!=_text(host,'etc/hostname'):
            raise ValueError('identitate-model')
        machine=_text(dosar,'etc/hdsatelit-model')+_text(dosar,'usr/lib/enigma.info')
        if not re.search(r'(?m)^(?:machine|machinebuild)=[\x22\x27]?(?:u57|viper4kv20)[\x22\x27]?\s*$',machine):
            raise ValueError('alt-model')
        if _elf(host,'sbin/init.sysvinit')!=_elf(dosar,'sbin/init'):
            raise ValueError('abi-init')
        if _elf(host,'lib/ld-linux-armhf.so.3')!=_elf(dosar,'lib/ld-linux-armhf.so.3'):
            raise ValueError('abi-loader')
        expected=_modules(host,release); actual=_modules(dosar,release)
        if not expected or actual!=expected or manifest.get('modules')!=expected:
            raise ValueError('module-diferite')
        if manifest.get('boot')!=_boot_files(dosar): raise ValueError('pornire-modificata')
        for name in ('dev','proc','sys','run','tmp'):
            path=os.path.join(dosar,name)
            if os.path.islink(path) or not os.path.isdir(path): raise ValueError('dosar-sistem')
        if radacina is None: _dependinte(dosar)
        return dict(ok=True, motiv='', module=len(expected), kernel=release)
    except (OSError, ValueError, TypeError, KeyError) as error:
        return dict(ok=False,motiv=str(error) if isinstance(error,ValueError) else 'fisier-incomplet')

def _atomic(path,data):
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path+'.hds-nou','wb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(path+'.hds-nou',path)
    if os.name=='posix':
        fd=os.open(os.path.dirname(path),os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)

def pregatesteImagine(dosar,radacina=None,nucleu=None):
    """Numai copia de pe USB. Scripturile care scriu eMMC sunt scoase din pornire."""
    host=radacina or '/'; release=nucleu or os.uname().release
    if _text(dosar,'etc/hostname')!=_text(host,'etc/hostname') or _text(host,'etc/hostname').strip()!='viper4kv20':
        raise ValueError('identitate-model')
    src=_path(host,'lib/modules/'+release); dst=_path(dosar,'lib/modules/'+release)
    expected=_modules(host,release)
    if not expected: raise ValueError('module-gazda-absente')
    if os.path.exists(dst): os.rename(dst,dst+'.hds-inainte')
    shutil.copytree(src,dst,symlinks=True,ignore=shutil.ignore_patterns('build','source'))
    # showiframe este cel verificat al gazdei, cu acelasi nume de model.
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
            if name in ('flash-apploader','partitions-by-name') or unsafe.search(_text(dosar,'etc/init.d/'+name,1024*1024)):
                os.rename(file,file+'.hds-inainte');disabled.add(name)
        for rel in ('etc/rcS.d','etc/rc0.d','etc/rc6.d'):
            folder=_path(dosar,rel)
            if os.path.isdir(folder):
                for name in os.listdir(folder):
                    file=os.path.join(folder,name)
                    if os.path.islink(file) and os.path.basename(os.readlink(file)) in disabled: os.unlink(file)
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
    manifest=dict(format=1,machine='u57',kernel=release,modules=expected,boot=_boot_files(dosar))
    _atomic(_path(dosar,MANIFEST),(json.dumps(manifest,sort_keys=True)+'\n').encode())
    result=verifica(dosar,host,release)
    if not result['ok']: raise ValueError(result['motiv'])
    return result

def _stickuri(radacina=None):
    B=_b(); result=[]
    usb={x['disc']:x for x in B.discuri(radacina)}
    for source,point,mountroot,kind in B._montari(radacina):
        match=re.fullmatch(r'/dev/(sd[a-z]+)[1-9][0-9]*',source)
        if not match or match[1] not in usb or kind!='ext4' or mountroot!='/': continue
        uuid=B.blkid(source,radacina).get('UUID','')
        if RX_UUID.fullmatch(uuid):
            result.append(dict(usb[match[1]],p2=source,montare=B._cale(radacina,point),uuid=uuid))
    return sorted(result,key=lambda x:x['p2'])

def locuri(radacina=None,monteaza=None,element=None):
    B=_b(); enabled=bool((initConfig() if element is None else element).value)
    disks=_stickuri(radacina); st=disks[0] if disks else None
    current=pornitAcum(radacina)['loc']
    result=dict(disponibil=disponibil(radacina),activat=enabled,optiune=OPTIUNE,o_data_numai=True,
        stick=st,discuri=B.discuri(radacina),locuri=[],liber='',acum=current,implicit='flash',o_data='',eroare=False,liber_octeti=0)
    result['locuri'].append(dict(loc='flash',imagine='HD Satelit',acum=current=='flash',implicit=True,
        o_data=False,porneste=current!='flash',sterge=False,strica=False))
    if st:
        for name in sorted(os.listdir(st['montare'])):
            m=RX_SUB.fullmatch(name)
            if not m or os.path.islink(os.path.join(st['montare'],name)): continue
            path=os.path.join(st['montare'],name); checked=verifica(path,radacina)
            result['locuri'].append(dict(loc=m[1],imagine=B._numeImagine(path),acum=current==m[1],implicit=False,
                o_data=False,porneste=enabled and checked['ok'] and current=='flash',sterge=current!=m[1],
                strica=not checked['ok'],motiv=checked['motiv']))
        occupied={row['loc'] for row in result['locuri']}
        result['liber']=next((str(n) for n in range(1,100) if str(n) not in occupied),'')
        try:
            v=os.statvfs(st['montare']);result['liber_octeti']=v.f_bavail*v.f_frsize
        except (AttributeError,OSError): pass
    return result

def randuri(stare): return _b().randuri(stare)
def nota(stare):
    return ('%s: %s. ' % (_(OPTIUNE),_('Da') if stare.get('activat') else _('Nu')))+_(NOTA)
def publice(stare):
    result=_b().publice(stare)
    result.update(activat=stare['activat'],optiune=_(OPTIUNE),o_data_numai=True,nota=nota(stare))
    return result

def alege(loc,o_data=True,radacina=None,monteaza=None,element=None):
    if str(loc)=='flash' and pornitAcum(radacina)['loc']!='flash': return True,'HD Satelit'
    enabled=bool((initConfig() if element is None else element).value)
    if not enabled or not disponibil(radacina): return False,_('Activează mai întâi pornirea de pe stick.')
    state=locuri(radacina,element=element); st=state['stick']
    if not st or not re.fullmatch(r'[1-9][0-9]?',str(loc)): return False,_('Imaginea aleasă nu mai este pe stick.')
    path=os.path.join(st['montare'],'linuxrootfs'+str(loc)); checked=verifica(path,radacina)
    if not checked['ok']: return False,_('Imaginea are nevoie de refacere: ')+checked['motiv']
    # Nu se urmeaza legatura init pentru schimbarea ei.
    init=os.path.join(radacina or '/','sbin/init')
    target=os.readlink(init) if os.path.islink(init) else ''
    if os.path.basename(target)!='init.sysvinit' or not os.path.isfile(_path(radacina,COMUTATOR)):
        return False,_('Pornirea obișnuită nu este cea așteptată. Păstrez imaginea de acum.')
    request=('root=UUID=%s rootsubdir=linuxrootfs%s rootfstype=ext4\n'%(st['uuid'].lower(),loc)).encode()
    try:
        _atomic(_path(radacina,CERERE),request)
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
            temp=init+'.hds-inapoi';os.symlink('init.sysvinit',temp);os.replace(temp,init)
        for name in (CERERE,'sbin/init.hds-nou'):
            file=os.path.join(root,name)
            if os.path.lexists(file): os.unlink(file)
        if hasattr(os,'sync'): os.sync()
        _inapoi[0]=False
        return True
    except OSError: return False

def pornitAcum(radacina=None): return _b().pornitAcum(radacina)

def reporneste(sesiune,loc,o_data=True,dupa_ms=0,fabrica_ceas=None,radacina=None,monteaza=None,Standby=None):
    if sesiune is None: return False,_('Sesiunea receptorului nu este pornită.')
    ok,text=alege(loc,True,radacina,monteaza)
    if not ok: return ok,text
    def start():
        try:
            if Standby is None:
                from Screens import Standby as S
            else: S=Standby
            sesiune.openWithCallback(lambda *args:inapoi(radacina),S.TryQuitMainloop,2)
        except Exception:
            inapoi(radacina)
    if dupa_ms:
        from Components import HdsAlimentare
        HdsAlimentare.programeaza(start,dupa_ms,fabrica_ceas,nume='usb-v20')
    else: start()
    return True,_('Receptorul pornește o dată în %s. Apoi revine în HD Satelit.')%text

def _extract(archive,member,target):
    """Toate destinatiile sunt verificate inainte de prima scriere."""
    with archive.open(member) as stream,tarfile.open(fileobj=stream,mode='r:*') as tar:
        members=tar.getmembers(); names={};links=set();total=0
        for m in members:
            name=posixpath.normpath(m.name)
            if name=='.' and m.isdir(): continue
            if name.startswith(('/','../')) or name=='..' or '\\' in name: raise ValueError('cale-arhiva')
            if name in names and not (m.isdir() and names[name].isdir()): raise ValueError('duplicat-arhiva')
            names[name]=m
            if m.issym(): links.add(name)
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
        # Validarea de mai sus pastreaza legaturile Linux absolute din imagine.
        tar.extractall(target,members=safe,numeric_owner=True,filter='fully_trusted')

def instaleaza(sursa,loc='',setari=True,radacina=None,monteaza=None,**kwargs):
    B=_b();state=locuri(radacina);st=state['stick']
    if not st: return False,_('Pregătește un stick USB ext4 din același meniu.')
    loc=str(loc or state['liber'])
    if not re.fullmatch(r'[1-9][0-9]?',loc): return False,_('Nu mai este un loc liber pe stick.')
    final=os.path.join(st['montare'],'linuxrootfs'+loc)
    if os.path.lexists(final): return False,_('Locul ales este deja ocupat.')
    stage=tempfile.mkdtemp(prefix='.hds-v20-',dir=st['montare'])
    try:
        kind=sursa.get('fel');file=sursa.get('cale','')
        if kind=='adresa':
            address=sursa.get('adresa','')
            if not B.RX_ADRESA.fullmatch(address): raise ValueError('adresa')
            cache=os.path.join(st['montare'],B.DOSAR_ZIP);os.makedirs(cache,exist_ok=True)
            file=B._descarcaAdresa(address,os.path.join(cache,'v20-descarcare.zip'),lambda *args:None)
        elif kind=='feed':
            cache=os.path.join(st['montare'],B.DOSAR_ZIP);os.makedirs(cache,exist_ok=True)
            file,why=B._zipFeed(cache,lambda *args:None)
            if not file: raise ValueError(why)
        elif kind!='zip': raise ValueError('sursa')
        with zipfile.ZipFile(file) as archive:
            candidates=[n for n in archive.namelist() if n.endswith(('rootfs.tar.bz2','rootfs.tar.xz','rootfs.tar.gz'))]
            valid=[n for n in candidates if n.startswith(('amiko/viper4kv20/','dinobot/u57/','e2/update/'))]
            if len(valid)!=1: raise ValueError('arhiva-model')
            _extract(archive,valid[0],stage)
        if setari: B.copiazaSetari(stage,radacina)
        pregatesteImagine(stage,radacina)
        os.rename(stage,final);stage=None
        return True,_('Imaginea este pe stick, în locul %s. O poți porni o singură dată.')%loc
    except (OSError,ValueError,tarfile.TarError,zipfile.BadZipFile) as e:
        return False,_('Imaginea nu a fost adăugată: ')+(str(e) if isinstance(e,ValueError) else _('arhivă incompletă'))
    finally:
        if stage and os.path.isdir(stage): shutil.rmtree(stage)

def stergeLoc(loc,radacina=None,monteaza=None,**kwargs):
    if not re.fullmatch(r'[1-9][0-9]?',str(loc)): return False,_('Loc necunoscut.')
    state=locuri(radacina);st=state['stick']
    if not st: return False,_('Stickul nu este prezent.')
    path=os.path.join(st['montare'],'linuxrootfs'+str(loc))
    if os.path.islink(path) or not os.path.isdir(path): return False,_('Locul nu mai există.')
    if os.path.ismount(path) or pornitAcum(radacina)['loc']==str(loc): return False,_('Imaginea aleasă este folosită acum.')
    shutil.rmtree(path)
    return True,_('Locul %s este liber.')%loc

def pregatesteStick(disc,radacina=None,ruleaza=None):
    B=_b();disks=B.discuri(radacina)
    if not re.fullmatch(r'sd[a-z]+',disc or '') or not any(d['disc']==disc for d in disks):
        return False,_('Stick necunoscut.')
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
