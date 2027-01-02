# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import tempfile, os, subprocess, sys
from unittest.mock import patch
import install

P = Path(__file__).resolve().parent
def put(f,s='',mode=0o644):
    f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(s)
    f.chmod(mode)
def radio(t):
    env=dict(os.environ,PATH=str(t)+':'+os.environ['PATH'],base=str(t))
    dev=t/'bus/sdio/devices/mmc2:0001:1/uevent'
    power=t/'class/aml_wifi/power'
    state=t/'class/rfkill/rfkill7/state'
    put(t/'class/rfkill/rfkill7/type','bluetooth')
    put(t/'class/rfkill/rfkill7/name','bt-dev')
    put(state,'1')
    put(t/'class/net/wlan0')
    put(t/'uart')
    put(t/'modprobe','#!/bin/sh\necho "$1" >>"$base/events"\n[ "$1" != meson_ir ]\n',0o755)
    put(t/'insmod','#!/bin/sh\necho "insmod $1" >>"$base/events"\n',0o755)
    put(t/'meson-ir.ko')
    put(t/'fuser','#!/bin/sh\nexit 1\n',0o755)
    put(t/'hciconfig','#!/bin/sh\nexit 0\n',0o755)
    put(t/'sleep','''#!/bin/sh
if [ "$1" = 0.5 ] && grep -q '^1' "$base/class/aml_wifi/power"; then
    mkdir -p "$base/bus/sdio/devices/mmc2:0001:1"
    echo SDIO_ID=024C:C822 > "$base/bus/sdio/devices/mmc2:0001:1/uevent"
fi
[ "$1" != 2 ] || cat "$base/class/rfkill/rfkill7/state" >> "$base/pulses"
/bin/sleep 0.02
''',0o755)
    put(t/'attach','''#!/bin/sh
echo H5 >>"$base/attempts"
if [ "$(wc -l <"$base/attempts")" -lt 4 ]; then echo OP_H5_SYNC; exit 1; fi
mkdir -p "$base/class/bluetooth/hci0"
''',0o755)
    for name in ['xc-wireless','xc-rtl8822cs-bt']:
        s=(P/name).read_text().replace('sys=/sys','sys="$base"').replace('run=/run','run="$base"').replace('private=/usr/lib/hds-xcyber','private="$base"').replace('uart=/dev/ttyS1','uart="$base/uart"').replace('attach=/usr/bin/rtk_hciattach','attach="$base/attach"').replace('-c "$uart"','-f "$uart"')
        put(t/name,s,0o755)
        subprocess.run(['sh','-n',str(t/name)],check=True)
    def run(name,action):
        return subprocess.run([str(t/name),action],env=env,timeout=10).returncode
    for chip in ('cold','024C:C822','0000:0000'):
        if chip!='cold': put(dev,'SDIO_ID='+chip)
        put(power,'unchanged')
        put(t/'events')
        assert run('xc-wireless','start')==0
        assert power.read_text().strip()==('1' if chip=='cold' else 'unchanged')
        put(power,'again')
        assert run('xc-wireless','start')==0 and power.read_text()=='again'
        events=(t/'events').read_text()
        assert 'insmod '+str(t)+'/meson-ir.ko' in events
        assert ('88x2cs' in events)==(chip!='0000:0000')
        assert (run('xc-wireless','rtl')==0)==(chip!='0000:0000')
        print(chip,'OK')
    assert run('xc-rtl8822cs-bt','attach')==0 and not (t/'attempts').exists()
    put(dev,'SDIO_ID=024C:C822')
    assert run('xc-rtl8822cs-bt','attach')==0
    assert (t/'attempts').read_text().count('H5')==4 and (t/'pulses').read_text().strip()=='0'
    assert state.read_text().strip()=='1' and power.read_text()=='again'
    print('H5 retry and BT-only pulse OK')

def trial(t, kit):
    cmd=t/'proc/cmdline'
    for slot in ('1','', '01'):
        put(cmd,'rootsubdir=linuxrootfs'+slot)
        try: install.validate(t,'5.15.196')
        except RuntimeError as err: assert 'guest' in str(err)
        else: raise AssertionError('unsafe slot')
    put(cmd,'rootsubdir=linuxrootfs5')
    paths=[t/n for n in __import__('json').loads((kit/'manifest.json').read_text())]
    original=[install.fingerprint(p) for p in paths]
    def check(mode, cb=lambda:None):
        with patch.object(install.os,'sync'):
            install.run(t,kit,mode,'5.15.196',cb)
    check('install')
    assert any(p.name=='88x2cs.ko' and p.exists() for p in paths)
    check('undo')
    assert original==[install.fingerprint(p) for p in paths]
    def failure(): raise OSError('simulated hwdb error')
    try: check('install',failure)
    except OSError: pass
    else: raise AssertionError('rollback')
    assert original==[install.fingerprint(p) for p in paths]
    print('Guest guards, install, undo, failed update: original content restored')
if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        radio(Path(tmp).resolve())
    if len(sys.argv)==3:
        trial(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())

# Exercise the exact guarded GTX service from the trial payload with the vendor
# transport and the daemon replaced by event recorders.
def dispatch(t,kit):
    path=kit/'payload/etc/init.d'
    env=dict(os.environ,PATH=str(t)+':'+os.environ['PATH'],base=str(t))
    put(t/'xc-wireless',(path/'xc-wireless').read_text().replace('sys=/sys','sys="$base"'),0o755)
    put(t/'gtx',(path/'gtx-wireless').read_text().replace('/etc/init.d/xc-wireless','"$base/xc-wireless"').replace('/sys/','$base/').replace('-c /dev/ttyBT0','-e "$base/ttyBT0"'),0o755)
    put(t/'ttyBT0')
    for exe in ['modprobe','start-stop-daemon']:
        put(t/exe,'#!/bin/sh\necho "$1" >>"$base/events"\n',0o755)
    dev=t/'bus/sdio/devices/mmc2:0001:1/uevent'
    for chip in ('024C:C822','0000:0000'):
        put(t/'events')
        put(dev,'SDIO_ID='+chip+'\n')
        subprocess.run([str(t/'gtx'),'start'],env=env,check=True)
        actions=(t/'events').read_text().splitlines()
        assert actions==([] if chip=='024C:C822' else ['uwe5621_bsp_sdio','sprdwl_ng','sprdbt_tty','hci_uart','-S']),actions
        print('GTX',chip,actions)

if __name__=='__main__' and len(sys.argv)==3:
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        dispatch(Path(tmp).resolve(),Path(sys.argv[2]))
