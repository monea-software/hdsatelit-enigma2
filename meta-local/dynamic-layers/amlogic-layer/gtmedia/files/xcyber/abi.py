# SPDX-License-Identifier: GPL-2.0-only
"""Compare exported kernel CRCs and the second board's observed imports."""
import subprocess, sys
from pathlib import Path
base=Path('root/lib/modules/5.15.196')
def records(cmd):
    for line in cmd.splitlines():
        a,b,*_=line.split()
        yield b,int(a,16)
def dump(flag,ko):
    result=subprocess.run(['modprobe',flag,str(ko.resolve())],text=True,capture_output=True)
    if result.returncode and not (flag=='--show-exports' and 'No data available' in result.stderr): raise ValueError(result.stderr)
    return dict(records(result.stdout))
refs={k:int(v,16) for k,v in (line.split() for line in Path(sys.argv[1]).read_text().splitlines() if len(line.split())==2)}
symbols=dict(records(Path('package/boot/Module.symvers-5.15.196').read_text()))
modules=sorted(base.rglob('*.ko'))
if Path('bin/88x2cs.ko').exists(): modules.append(Path('bin/88x2cs.ko'))
extra={}
for ko in modules:
    for name,val in dump('--show-exports',ko).items():
        if name not in symbols or name=='aml_get_dvb_adapter': extra[name]=val
# The shipped demux is aml_hardware_dmx, not the unused amlogic-dvb-demux.
assert 'aml_hardware_dmx' in subprocess.check_output(['modinfo','-F','depends',str(base/'extra/gtx_vtuner.ko')],text=True)
bad=0
foreign=0
total=0
unknown=set()
for ko in modules:
    imports=dump('--show-modversions',ko)
    assert imports and 'module_layout' in imports
    total+=len(imports)
    miss=[n for n in imports if n not in symbols and n not in extra]
    wrong=[n for n,v in imports.items() if n not in miss and extra.get(n,symbols.get(n))!=v]
    other=[n for n,v in imports.items() if n in refs and refs[n]!=v]
    unknown.update(miss)
    if wrong or miss: print('16b721e',ko.name,len(wrong),len(miss),wrong[:4],miss[:4])
    if other: print('AS1737',ko.name,len(other),other[:3])
    bad+=bool(wrong)
    foreign+=bool(other)
    if ko.name in ('meson-ir.ko','ir-nec-decoder.ko','88x2cs.ko','hci_uart.ko'):
        print(ko.name, 'imports',len(imports),'AS1737 known',len(refs.keys()&imports.keys()),'16b721e known',len(symbols.keys()&imports.keys()))
print('modules',len(modules),'imports',total,'16b721e mismatches',bad,'unresolved',len(unknown),'AS1737 mismatching modules',foreign)
assert not bad and not unknown
