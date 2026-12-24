import sys,pathlib,tempfile,unittest,hashlib,io,gzip,os,tarfile,subprocess,time,ctypes
IMAGE=pathlib.Path(os.environ.get('HDS_IMAGINE', str(pathlib.Path(__file__).resolve().parents[3] / 'hdsatelit-image')))
sys.path.insert(0,str(IMAGE/'lib/python'))
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import feed_pluginuri as F
from Components import HdsOpkgWindows as W
class PackageTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);W.prepare(self.root)
  self.m=W.Manager(self.root,emit=lambda _:None)
 def tearDown(self):self.tmp.cleanup()
 def package(self,name='enigma2-plugin-extensions-demo',version='1',files=None,depends='',scripts=None):
  m={'package':name,'version':version,'architecture':'all','depends':depends}
  c=dict(scripts or {});c['control']=W.serialize([m]).encode();p=self.root/(name+'_'+version+'.ipk')
  F.ipk(F.tar_bytes(c),F.tar_bytes(files or {'usr/lib/demo.py':b'value=1'}),p);return p
 def test_install_remove(self):
  p=self.package();self.m.install([str(p)]);self.assertEqual((self.root/'usr/lib/demo.py').read_bytes(),b'value=1');self.assertIn('demo',next(iter(x for x in self.m.installed if 'demo' in x)))
  self.m.remove(['enigma2-plugin-extensions-demo']);self.assertFalse((self.root/'usr/lib/demo.py').exists())
 def test_noaction(self):
  p=self.package();self.m.install([str(p)],['--noaction']);self.assertFalse((self.root/'usr/lib/demo.py').exists())
 def test_native_in_all_refused(self):
  p=self.package(files={'usr/lib/native.so':b'\x7fELF\0'})
  with self.assertRaisesRegex(RuntimeError,'Windows'):self.m.install([str(p)])
  self.assertFalse((self.root/'usr/lib/native.so').exists())
 def test_dependency_missing(self):
  p=self.package(depends='missing-library (>= 2)')
  with self.assertRaisesRegex(RuntimeError,'missing-library'):self.m.install([str(p)])
 def test_dependency_version(self):
  p=self.package(depends='python3-core (>= 99)')
  with self.assertRaises(RuntimeError):self.m.install([str(p)])
 def test_postinst_rollback(self):
  p=self.package(scripts={'postinst':b'#!/bin/sh\nexit 7\n'})
  with self.assertRaisesRegex(RuntimeError,'status 7'):self.m.install([str(p)])
  self.assertFalse((self.root/'usr/lib/demo.py').exists());self.assertNotIn('enigma2-plugin-extensions-demo',self.m.installed)
 def test_config_preserved(self):
  dest=self.root/'etc/demo';dest.parent.mkdir(exist_ok=True);dest.write_bytes(b'local')
  p=self.package(files={'etc/demo':b'new'},scripts={'conffiles':b'/etc/demo\n'});self.m.install([str(p)]);self.assertEqual(dest.read_bytes(),b'local')
 def test_upgrade_removes_obsolete(self):
  self.m.install([str(self.package())]);self.m.install([str(self.package(version='2',files={'usr/lib/new.py':b'new'}))]);self.assertFalse((self.root/'usr/lib/demo.py').exists())
 def test_lock(self):
  with self.m.locked():
   with self.assertRaises(RuntimeError):
    with self.m.locked():pass
  with self.m.locked():pass
 def test_hash_refused(self):
  p=self.package();item={'package':'a','filename':p.name,'size':str(p.stat().st_size),'sha256sum':'0'*64,'_url':self.root.as_uri()}
  with self.assertRaisesRegex(RuntimeError,'Suma'):self.m.fetch(item)
 def test_traversal(self):
  p=self.package(files={'../escape':b'bad'})
  with self.assertRaises(ValueError):self.m.install([str(p)])
 def test_restore_after_version_change(self):
  self.m.install([str(self.package())]);(self.root/'usr/lib/demo.py').unlink();W.restore(self.root);self.assertTrue((self.root/'usr/lib/demo.py').exists())

 def linked(self,hard=False,directory=False,scripts=None):
  buff=io.BytesIO()
  with tarfile.open(fileobj=buff,mode='w') as archive:
   info=tarfile.TarInfo('usr/lib/original/target' if directory else 'usr/lib/target');info.size=4;archive.addfile(info,io.BytesIO(b'data'))
   info=tarfile.TarInfo('usr/lib/alias');info.type=tarfile.LNKTYPE if hard else tarfile.SYMTYPE;info.linkname='usr/lib/target' if hard else ('original' if directory else 'target');archive.addfile(info)
  metadata={'package':'enigma2-plugin-extensions-linked','version':'1','architecture':'all'}
  control=dict(scripts or {});control['control']=W.serialize([metadata]).encode();p=self.root/'linked.ipk';F.ipk(F.tar_bytes(control),gzip.compress(buff.getvalue()),p);return p
 def test_hardlink(self):
  self.m.install([str(self.linked(hard=True))]);self.assertEqual((self.root/'usr/lib/alias').read_bytes(),b'data')
 def test_symlink_restore(self):
  self.m.install([str(self.linked())]);(self.root/'usr/lib/alias').unlink();W.restore(self.root);self.assertEqual((self.root/'usr/lib/alias').read_bytes(),b'data')
 def test_directory_link_rollback(self):
  p=self.linked(directory=True,scripts={'postinst':b'exit 7\n'})
  with self.assertRaises(RuntimeError):self.m.install([str(p)])
  self.assertFalse((self.root/'usr/lib/alias/target').exists())
 def test_invalid_control_name(self):
  p=self.package();m,c,d=W.read_ipk(p);m['package']='../../outside';c['control']=W.serialize([m]).encode();F.ipk(F.tar_bytes(c),d,p)
  with self.assertRaises(ValueError):self.m.install([str(p)])
 def test_control_backslash(self):
  p=self.package(scripts={'..\\escaped':b'exit 1'});self.m.install([str(p)]);self.assertFalse((self.root/'var/lib/opkg/escaped').exists())
 def test_old_script_not_reused(self):
  self.m.install([str(self.package(scripts={'postinst':b'exit 0\n'}))]);self.m.install([str(self.package(version='2'))]);self.assertFalse((self.m.info/'enigma2-plugin-extensions-demo.postinst').exists())
 def test_remove_rolls_back_postrm(self):
  self.m.install([str(self.package(scripts={'postrm':b'exit 7\n'}))])
  with self.assertRaises(RuntimeError):self.m.remove(['enigma2-plugin-extensions-demo'])
  self.assertTrue((self.root/'usr/lib/demo.py').exists());self.assertIn('enigma2-plugin-extensions-demo',self.m.installed)
 def test_shared_file_retained(self):
  self.m.install([str(self.package())]);self.m.install([str(self.package(name='enigma2-plugin-extensions-other'))],['--force-overwrite']);self.m.remove(['enigma2-plugin-extensions-demo']);self.assertTrue((self.root/'usr/lib/demo.py').exists())
 def test_conflict_rolls_back(self):
  self.m.install([str(self.package())]);p=self.package(name='enigma2-plugin-extensions-other')
  with self.assertRaisesRegex(RuntimeError,'already owned'):self.m.install([str(p)])
  self.assertNotIn('enigma2-plugin-extensions-other',self.m.installed)
 def test_native_pending_remove(self):
  native=os.environ.get('HDS_TEST_PYD')
  if os.name!='nt' or not native:self.skipTest('Set HDS_TEST_PYD to a built extension')
  for directory in os.environ.get('HDS_TEST_DLL_DIR','').split(os.pathsep):
   if directory:os.add_dll_directory(directory)
  p=self.package(files={'usr/lib/native.pyd':pathlib.Path(native).read_bytes()});self.m.install([str(p)])
  library=ctypes.WinDLL(str(self.root/'usr/lib/native.pyd'))
  self.m.remove(['enigma2-plugin-extensions-demo']);self.assertTrue(list((self.root/'var/lib/opkg/pending').glob('*.json')))
  ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(library._handle));W.apply_pending(self.root);self.assertFalse((self.root/'usr/lib/native.pyd').exists())
 def test_f_prefix(self):
  config=self.root/'chosen.conf';config.write_text('arch all 1\n',encoding='utf-8');self.assertEqual(W.main(['--root',str(self.root),'-f',str(config),'list']),0)
 def test_negative_ar(self):
  p=self.root/'bad.ipk';p.write_bytes(b'!<arch>\n'+('%-16s%-12s%-6s%-6s%-8s%-10s`\n'%('control.tar.gz/',0,0,0,'100644',-60)).encode())
  with self.assertRaises(ValueError):W.parts(p)

 def test_alternative_windows(self):
  self.m.available={'a':{'package':'a','version':'1','architecture':'all','depends':'native | pure'},'native':{'package':'native','version':'1','architecture':'arm'},'pure':{'package':'pure','version':'1','architecture':'all'}}
  self.assertEqual([p['package'] for p in self.m.plan(['a'])],['pure','a'])
 def test_builder_preserves_links(self):
  p=self.linked(hard=True);m,c,d=W.read_ipk(p);replacement=self.root/'target.pyd';replacement.write_bytes(b'MZnative')
  changed=F.replace_native(d,{'usr/lib/target':str(replacement)},W.open_tar)
  with W.open_tar(changed) as archive:self.assertTrue(any(x.islnk() for x in archive))
 def test_autoremove(self):
  dep=self.package(name='enigma2-plugin-extensions-dep',files={'usr/lib/dep.py':b'dep'});m,c,d=W.read_ipk(dep);self.m.available[m['package']]=dict(m,_local=str(dep))
  parent=self.package(depends=m['package']);self.m.install([str(parent)]);self.assertEqual(self.m.installed[m['package']]['auto-installed'],'yes')
  self.m.remove(['enigma2-plugin-extensions-demo'],['--autoremove']);self.assertNotIn(m['package'],self.m.installed)
 def test_remove_preserves_configuration(self):
  p=self.package(files={'etc/demo':b'value'},scripts={'conffiles':b'/etc/demo\n'});self.m.install([str(p)]);self.m.remove(['enigma2-plugin-extensions-demo']);self.assertEqual((self.root/'etc/demo').read_bytes(),b'value')
 def test_readonly_usr_mirror(self):
  if os.name!='nt':self.skipTest('Windows junction')
  source=self.root/'version/usr';source.mkdir(parents=True);(source/'file').write_bytes(b'old')
  subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(self.root/'usr'),str(source)],check=True,stdout=subprocess.DEVNULL)
  W.writable_usr(self.root,probe=lambda path:False);self.assertFalse(os.path.isjunction(self.root/'usr'));W.atomic(self.root/'usr/file',b'new');self.assertEqual((source/'file').read_bytes(),b'old')
 def test_killed_process_lock_released(self):
  code="import sys,time;sys.path.insert(0,sys.argv[1]);from Components.HdsOpkgWindows import Manager;m=Manager(sys.argv[2]);\nwith m.locked():\n print('locked',flush=True)\n time.sleep(120)"
  process=subprocess.Popen([sys.executable,'-c',code,str(IMAGE/'lib/python'),str(self.root)],stdout=subprocess.PIPE)
  try:
   self.assertEqual(process.stdout.readline().strip(),b'locked');process.kill();process.wait(timeout=10)
   with self.m.locked():pass
  finally:
   if process.poll() is None:process.kill();process.wait()

if __name__=='__main__':unittest.main(verbosity=2)
