# SPDX-License-Identifier: GPL-2.0-only
"""Build a test kit from the HD Satelit X-CYBER root and locally compiled files."""
from pathlib import Path
import json,shutil,os,tarfile,sys
from install import fingerprint
p=Path(__file__).resolve().parent
r=Path('root')
kit=Path('xc-radio-082')
out=kit/'payload'
doc='usr/share/doc/hds-xcyber'
def put(src,name,mode=0o644):
    dst=out/name
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dst)
    dst.chmod(mode)
def link(run,service):
    dst=out/('etc/rc'+run+'.d')/service
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.unlink(missing_ok=True)
    dst.symlink_to('../init.d/'+service[3:])
for name in ['xc-wireless','xc-rtl8822cs-bt']:
    put(p/name,'etc/init.d/'+name,0o755)
for name in ['61-xc-bt-remote.hwdb','81-xc-bt-remote.rules']:
    put(p/name,'etc/udev/'+name.split('.')[-1]+'.d/'+name)
put(p/'xcyber.toml','etc/rc_keymaps/xcyber.toml')
gtx='etc/init.d/gtx-wireless'
put(r/gtx,gtx,0o755)
g=out/gtx
g.write_text(g.read_text().replace('#!/bin/sh\n','#!/bin/sh\nif [ "$1" = start ] && /etc/init.d/xc-wireless rtl; then exit 0; fi\n',1))
(kit/'gtx.sha256').write_text(fingerprint(r/gtx)+'\n')
link('S','S40xc-wireless')
for n in '2345': link(n,'S19xc-rtl8822cs-bt')
for n in '016': link(n,'K81xc-rtl8822cs-bt')
private='usr/lib/hds-xcyber/'
for name in ['ir-nec-decoder','ir-rc5-decoder','ir-rc6-decoder','meson-ir']:
    put(r/('lib/modules/5.15.196/kernel/drivers/media/rc/'+name+'.ko'),private+name+'.ko')
put('bin/rtk_hciattach','usr/bin/rtk_hciattach',0o755)
put('bin/88x2cs.ko',private+'88x2cs.ko')
fw=Path('linux-firmware-20261019')
for name in ['rtl8822cs_config','rtl8822cs_fw']:
    put(fw/('rtl_bt/'+name+'.bin'),'lib/firmware/rtlbt/'+name)
put(fw/'LICENSES/LICENCE.rtlwifi_firmware.txt',doc+'/LICENCE.rtlwifi_firmware.txt')
put('/usr/share/common-licenses/GPL-2',doc+'/GPL-2')
put(p/'SOURCES',doc+'/SOURCES')
shutil.copyfile(p/'xc_keys.py',kit/'xc_keys.py')
shutil.copyfile(p/'install.py',kit/'install.py')
shutil.copyfile(p/'README.txt',kit/'README.txt')
files=sorted(x for x in out.rglob('*') if x.is_symlink() or x.is_file())
(kit/'manifest.json').write_text(json.dumps({str(x.relative_to(out)):fingerprint(x) for x in files},indent=2))
def owner(x):
    x.uid=x.gid=0
    x.uname=x.gname='root'
    x.mtime=1798588800
    return x
with tarfile.open('xc-radio-082.tar.gz','w:gz') as f:
    f.add(kit,filter=owner)
print(len(files),'payload files',fingerprint(Path('xc-radio-082.tar.gz')))
