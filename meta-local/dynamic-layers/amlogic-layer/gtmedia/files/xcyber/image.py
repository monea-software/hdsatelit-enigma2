# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild only the guest archive from the public root, HDS correction 6 and local IPKs."""
import os,sys,stat,subprocess,re,shutil,hashlib,tarfile,zipfile,runpy,json,io
from pathlib import Path
from install import fingerprint
base=Path('root')
target=Path('image')
dest=Path('complete')
dest.mkdir(exist_ok=True)
target.mkdir(exist_ok=True)
changed=set()
removed=set()
def place(name,source,mode=None):
    dst=target/name
    assert dst.parent.resolve()==dst.parent.absolute()
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.unlink(missing_ok=True)
    shutil.copy2(source,dst,follow_symlinks=False)
    if mode: dst.chmod(mode)
    changed.add(name)
def write(name,data,mode=0o644):
    dst=target/name
    dst.parent.mkdir(parents=True,exist_ok=True)
    assert not dst.is_symlink()
    dst.write_text(data)
    dst.chmod(mode)
    changed.add(name)
def ar(file,member):
    return subprocess.check_output(['ar','p',file,member])
def parse(s):
    return dict(re.findall('(?m)^([A-Za-z0-9-]+): (.*)$',s))
statusfile='var/lib/opkg/status'
status={parse(s)['Package']:s for s in (base/statusfile).read_text().split('\n\n') if s.strip()}
feed=Path('feed/xcyber')
ipks=sorted(feed.glob('*.ipk'))
assert len(ipks)==3
assert fingerprint(Path('cor6.ipk'))=='ccb6cb5e833c6b72df9f55171a5e3c6466ed1abbf761d0328be1f864051a8e9e'
for i,ipk in enumerate([Path('cor6.ipk')]+ipks):
    work=Path('repack')/str(i)
    for d,kind in [('control','gz'),('data','zst')]:
        folder=work/d
        folder.mkdir(parents=True,exist_ok=True)
        raw=ar(ipk,d+'.tar.'+kind)
        if kind=='zst': raw=subprocess.check_output(['zstd','-dc'],input=raw)
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for x in archive:
                assert not x.name.startswith('/') and '..' not in x.name.split('/')
                archive.extract(x,folder,filter='fully_trusted')
    control=(work/'control/control').read_text()
    fields=parse(control)
    pkg=fields['Package']
    assert fields['Architecture']==('all' if i==0 else 'xcyber')
    print(ipk,fields['Version'],flush=True)
    pref='var/lib/opkg/info/'+pkg+'.'
    lines=[]
    for f in sorted((work/'data').rglob('*')):
        path=str(f.relative_to(work/'data'))
        lines.append('/'+path+'\t0%o\n'%f.lstat().st_mode)
        if f.is_symlink() or f.is_file(): place(path,f)
    for f in (work/'control').iterdir(): place(pref+f.name,f)
    write(pref+'list',''.join(lines))
    status[pkg]=control.strip()+'\nStatus: install ok installed\nInstalled-Time: 1798588800\nAuto-Installed: yes'
write(statusfile,'\n\n'.join(status.values())+'\n\n')
c='usr/share/hdsatelit/corectura'
table=json.loads((target/c/'tabel.json').read_text())
assert table['imagine'].startswith('12777f60a')
for x in table['fisiere']:
    for path in (x['cale'],x['cale']+'c'):
        if (base/path).is_file(): place(path,base/path)
        else: (target/path).parent.mkdir(parents=True,exist_ok=True)
mod=runpy.run_path(str(target/'usr/libexec/hds-corectura.py'))
mod['aplica'].__globals__['JURNAL']=str(Path('correction.log').resolve())
assert mod['aplica'](str(target.resolve())) is True
assert mod['aplica'](str(target.resolve())) is True
mod['carlig'](str(target.resolve()))
changed.add('usr/bin/enigma2_pre_start.sh')
for x in table['fisiere']:
    for path in (x['cale'],x['cale']+'c'):
        if (target/path).is_file(): changed.add(path)
        elif (base/path).is_file():
            removed.add(path)
            changed.discard(path)
py='usr/lib/enigma2/python/Components/HdsBluetooth.py'
assert not any(x['cale']==py for x in table['fisiere'])
place(py,Path(sys.argv[1])/'lib/python/Components/HdsBluetooth.py',0o644)
place(py+'c','verify/HdsBluetooth.pyc',0o644)
assert (target/(py+'c')).read_bytes()[:4]==(base/(py+'c')).read_bytes()[:4]
place('etc/udev/hwdb.bin','verify/etc/udev/hwdb.bin',0o444)
assert b'ace800bt' in (target/'etc/udev/hwdb.bin').read_bytes()
version=(base/'etc/image-version').read_text().replace('constructie=oficiala','constructie=proba')
write('etc/image-version',version+'xcyber_revision=7\n')
assert not any(x.startswith('boot/') for x in changed)
if '--stage' in sys.argv: sys.exit(0)
old=Path('xcyber')
image='hdsatelit-0.8.2-xcyber-20261230-xcy7'
root=Path('rootfs.tar.bz2')
seen=set()
def normal(name): return name.removeprefix('./').rstrip('/')
def owner(t):
    t.uid=t.gid=0
    t.uname=t.gname='root'
    return t
with tarfile.open(old/'rootfs.tar.bz2','r:bz2') as src, tarfile.open(root,'w:bz2',compresslevel=7,format=tarfile.GNU_FORMAT) as dst:
    for m in src:
        name=normal(m.name)
        if name in removed: continue
        if name in changed:
            dst.add(target/name,m.name,recursive=False,filter=owner)
        else:
            dst.addfile(m,src.extractfile(m) if m.isfile() else None)
        seen.add(name)
    for path in sorted(changed-seen):
        for parent in reversed(Path(path).parents):
            if str(parent) not in ('.','') and str(parent) not in seen:
                dst.add(target/parent,'./'+str(parent),recursive=False,filter=owner)
                seen.add(str(parent))
        dst.add(target/path,'./'+path,recursive=False,filter=owner)
        seen.add(path)
print('tar',len(seen),'entries',len(changed),'updated',len(removed),'removed',flush=True)
marker=(old/'hdsatelit-model').read_text()
assert 'kernel_sha256='+fingerprint(old/'kernel.bin') in marker
marker=re.sub(r'(?m)^rootfs_sha256=.*','rootfs_sha256='+fingerprint(root),marker)
marker=re.sub(r'(?m)^imageversion=.*','imageversion='+image,marker)
file=dest/(image+'_multiboot.zip')
with zipfile.ZipFile(file,'w',compression=zipfile.ZIP_STORED) as z:
    z.write(old/'kernel.bin','xcyber/kernel.bin')
    z.write(root,'xcyber/rootfs.tar.bz2')
    z.writestr('xcyber/imageversion',image+'\n')
    z.writestr('xcyber/hdsatelit-model',marker)
with zipfile.ZipFile(file) as z:
    assert z.testzip() is None
    with z.open('xcyber/rootfs.tar.bz2') as f, tarfile.open(fileobj=f,mode='r|bz2') as t:
        checked=set()
        for m in t:
            name=normal(m.name)
            assert name not in removed
            if name in changed:
                if m.isfile(): assert hashlib.sha256(t.extractfile(m).read()).hexdigest()==fingerprint(target/name),name
                else: assert m.issym() and os.readlink(target/name)==m.linkname
                checked.add(name)
        assert checked==changed,changed-checked
(dest/'SHA256SUMS').write_text(fingerprint(file)+'  '+file.name+'\n')
(dest/'opkg-status.txt').write_text((target/statusfile).read_text())
(dest/'hdsatelit-model').write_text(marker)
print('validated',file,flush=True)
