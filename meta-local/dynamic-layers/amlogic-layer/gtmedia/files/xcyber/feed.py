# SPDX-License-Identifier: GPL-2.0-only
"""Incremental X-CYBER packages using only the public HDS root and the new radio build."""
import hashlib, os, tarfile, subprocess, shutil, gzip, re
from pathlib import Path
from kit import owner, out, r, fingerprint
base=Path('packages-xc')
feed=Path('feed/xcyber')
feed.mkdir(parents=True,exist_ok=True)
info=r/'var/lib/opkg/info'
radio='hds-xcyber-radio'
packages=['gtx-rc-keymap','gtx-unisoc',radio]
taken=set()
index=''
for pkg in packages:
    d=base/pkg
    ctl=d/'control'
    data=d/'data'
    ctl.mkdir(parents=True,exist_ok=True)
    data.mkdir(parents=True,exist_ok=True)
    if pkg!=radio:
        control=(info/(pkg+'.control')).read_text()
        assert 'Architecture: xcyber\n' in control
        control=re.sub(r'(?m)^(Version: .*|Depends: .*)$',lambda m:m[1]+('.xcy7' if m[1].startswith('Version') else ', '+radio),control)
        for name in ['prerm','postinst','postrm']:
            f=info/(pkg+'.'+name)
            if f.exists(): shutil.copy2(f,ctl/name)
        members=[line.split('\t')[0][1:] for line in (info/(pkg+'.list')).read_text().splitlines() if not line.endswith('\t040755')]
        taken.update(members)
        if pkg=='gtx-rc-keymap':
            helper=data/'usr/lib/hds-xcyber/xc_keys.py'
            helper.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(Path(__file__).with_name('xc_keys.py'),helper)
            control=control.replace(', '+radio+'\n',', '+radio+', python3-core, python3-shell\n')
            for phase in ('preinst','postinst'):
                script=ctl/phase
                script.write_text('#!/bin/sh\nset -e\n'+Path(__file__).with_name(phase+'.keys').read_text())
                script.chmod(0o755)
    else:
        members=[str(f.relative_to(out)) for f in out.rglob('*') if (f.is_symlink() or f.is_file()) and str(f.relative_to(out)) not in taken]
        control="""Package: hds-xcyber-radio
Version: 1.0-r0.xcy7
Architecture: xcyber
Priority: optional
Section: base
Maintainer: Monea Software pentru HD Satelit
License: GPL-2.0-only & GPL-2.0-or-later & LicenseRef-LICENCE.rtlwifi_firmware.txt
Depends: bluez5, eudev, eudev-hwdb, ir-keytable, kernel-module-cfg80211, kernel-module-hci-uart, kmod
Description: X-CYBER SDIO radio selection, H5 and infrared fallback
"""
        script=ctl/'postinst'
        script.write_text('#!/bin/sh\nset -e\nif [ -z "$D" ]; then udevadm hwdb --update; fi\n')
        script.chmod(0o755)
    size=helper.stat().st_size if pkg=='gtx-rc-keymap' else 0
    for name in sorted(members):
        src=out/name if os.path.lexists(out/name) else r/name
        dst=data/name
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.unlink(missing_ok=True)
        shutil.copy2(src,dst,follow_symlinks=False)
        size+=dst.lstat().st_size
    control+='Installed-Size: %d\n'%size
    (ctl/'control').write_text(control)
    version=re.search('Version: (.+)',control)[1]
    name=pkg+'_'+version+'_xcyber.ipk'
    (d/'debian-binary').write_bytes(b'2.0\n')
    for folder in (ctl,data):
        with tarfile.open(d/(folder.name+'.tar'),'w',format=tarfile.GNU_FORMAT) as tar:
            for x in sorted(folder.iterdir()):
                tar.add(x,'./'+x.name,filter=owner)
    (d/'control.tar.gz').write_bytes(gzip.compress((d/'control.tar').read_bytes(),mtime=0))
    subprocess.run(['zstd','-q','-f','-10','data.tar'],cwd=d,check=True)
    path=feed/name
    path.unlink(missing_ok=True)
    subprocess.run(['ar','rcD',path.resolve(),'debian-binary','control.tar.gz','data.tar.zst'],cwd=d,check=True)
    index+=control+'Filename: '+name+'\nSize: '+str(path.stat().st_size)+'\nSHA256sum: '+fingerprint(path)+'\n\n'
    print(name,path.stat().st_size)
(feed/'Packages').write_text(index)
(feed/'Packages.gz').write_bytes(gzip.compress(index.encode(),mtime=0))
