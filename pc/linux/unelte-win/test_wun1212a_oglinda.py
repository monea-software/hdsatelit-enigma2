# Native regression: same-version payload changes must rebuild the private usr mirror.
from pathlib import Path
import subprocess,os,tempfile,json
I=Path('$HDS_RADACINA/hdsatelit-image-wun1212a');B=Path('$HDS_RADACINA/tools/win-build/wun1212a');R=Path('$HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013/WUN1212A')
env=dict(os.environ);env['PATH']='$HDS_RADACINA/tools/msys64/ucrt64/bin;'+env['PATH']
code=r'''
#define WinMain hdsLauncherMain
#include "SOURCE"
#undef WinMain
int main(int argc, char **argv) {
 char root[MAX_PATH], target[MAX_PATH+8], drive[3], prog[MAX_PATH]; char letter=0;
 snprintf(root,sizeof root,"%s\\radacina",argv[1]);
 if(!pickLetter(&letter,NULL,0)) return 8;
 snprintf(target,sizeof target,"\\??\\%s",root);drive[0]=letter;drive[1]=':';drive[2]=0;
 if(!DefineDosDeviceA(DDD_RAW_TARGET_PATH,drive,target))return 9;
 chooseProgram(argv[1],root,letter,prog,sizeof prog);
 char p[MAX_PATH];snprintf(p,sizeof p,"%s\\usr\\new-module.py",root);
 int ok=GetFileAttributesA(p)!=INVALID_FILE_ATTRIBUTES;
 DefineDosDeviceA(DDD_REMOVE_DEFINITION|DDD_RAW_TARGET_PATH|DDD_EXACT_MATCH_ON_REMOVE,drive,target);
 printf("new_module_visible=%d\n",ok);
 return ok?0:1;
}
'''
code=code.replace(chr(92)*4,chr(92)*2)
old=B/'launcher-before.c';old.write_bytes(subprocess.check_output(['git','-C',str(I),'show','8fb592eea:win/launcher/hdsatelit.c']))
result=[]
for label,source in [('before',old),('after',I/'win/launcher/hdsatelit.c')]:
 c=B/('test-mirror-'+label+'.c');c.write_text(code.replace('SOURCE',source.as_posix()),encoding='utf-8');exe=c.with_suffix('.exe')
 subprocess.run(['$HDS_RADACINA/tools/msys64/ucrt64/bin/gcc.exe','-O1','-s',str(c),'-o',str(exe),'-luser32'],env=env,check=True)
 with tempfile.TemporaryDirectory(prefix='oglinda-',dir=B) as tmp:
  d=Path(tmp);src=d/'versiuni/0.8.1/usr';mirror=d/'radacina/usr';src.mkdir(parents=True);mirror.mkdir(parents=True)
  (d/'versiuni/0.8.1/bin').mkdir();(d/'versiuni/0.8.1/bin/enigma2.exe').write_bytes(b'test');(d/'versiuni/curent.txt').write_text('0.8.1');(src/'.hds-constructie').write_text('0.8.1+new-payload')
  (src/'new-module.py').write_text('fresh');(mirror/'.hds-usr-versiune').write_text('0.8.1');(mirror/'old-module.py').write_text('old')
  e=src/'share/enigma2';e.mkdir(parents=True);(e/'encoding.conf').write_text('test')
  settings=d/'radacina/etc/enigma2/settings';settings.parent.mkdir(parents=True);settings.write_bytes(b'preserved-test-setting=42\n')
  run=subprocess.run([str(exe),str(d)],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
  preserved=settings.read_bytes()==b'preserved-test-setting=42\n'
  result.append(dict(build=label,exit=run.returncode,output=run.stdout.strip(),settings_preserved=preserved))
  assert preserved
  # TemporaryDirectory never follows this junction outside the owned temp tree.
  if mirror.is_junction():mirror.rmdir()
assert result[0]['exit']==1 and result[1]['exit']==0,result
(R/'oglinda-nativ.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
