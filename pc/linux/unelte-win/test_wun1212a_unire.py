from pathlib import Path
import subprocess,os,json,tempfile,sys,unittest,xml.etree.ElementTree as ET
I=Path(os.environ.get('HDS_IMAGINE','$HDS_RADACINA/hdsatelit-image-wun1212a'))
sys.path.insert(0,str(I/'lib/python'))
from Components import HdsOpkgWindows as W, HdsPachete as P
from unittest.mock import patch
class Unire(unittest.TestCase):
 def test_feed_relocat_si_setari_pastrate(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'instalare unu'; W.prepare(root)
   conf=root/'etc/opkg/hds-pc.conf';before=conf.read_bytes()
   feed=root/'usr/share/hds-windows-feed';feed.mkdir(parents=True)
   (feed/'Packages').write_text(W.serialize([{'package':'enigma2-plugin-extensions-demo','version':'1','architecture':'win-x64','filename':'demo.ipk'}]))
   m=W.Manager(root,emit=lambda _:None)
   with patch.dict(os.environ,{'HDS_PC':'1'}):
    catalog=P.incarca(str(root))
   self.assertIn('enigma2-plugin-extensions-demo',catalog._toate)
   self.assertEqual(m.available['enigma2-plugin-extensions-demo']['_url'],feed.resolve().as_uri())
   new=root.with_name('instalare mutata');root.rename(new)
   m=W.Manager(new,emit=lambda _:None);self.assertEqual(m.available['enigma2-plugin-extensions-demo']['_url'],(new/'usr/share/hds-windows-feed').resolve().as_uri())
   self.assertEqual((new/'etc/opkg/hds-pc.conf').read_bytes(),before)
 def test_exit_pe_structura_reala_windows(self):
  base=subprocess.check_output(['git','-C',str(I),'show','8fb592eea:data/setup.xml'],encoding='utf-8')
  key='config.usage.hds_aplicatii_exit_inapoi'
  rows=lambda s:[n for n in ET.fromstring(s).iter('item') if (n.text or '').strip()==key]
  current=ET.parse(I/'data/setup.xml').getroot()
  found=[n for n in current.iter('item') if (n.text or '').strip()==key]
  self.assertEqual(len(found),len(rows(base)))
  for n in found:self.assertIn('revine un pas',n.get('text'));self.assertIn('primul ei ecran',n.get('description'))
  self.assertFalse([n for n in current.iter('item') if (n.text or '').strip()=='config.usage.hds_exit_lista'])
 def test_sintaxa_delta(self):
  files=subprocess.check_output(['git','-C',str(I),'diff','--name-only','8fb592eea','--','*.py'],encoding='utf-8').splitlines()
  for name in files:compile((I/name).read_text(encoding='utf-8-sig'),name,'exec')
 def test_instalator_scanner_in_versiune(self):
  s=(I/'win/instalator/hdsatelit.iss').read_text(encoding='utf-8')
  self.assertIn('Source: "{#Sursa}\\versiuni\\{#Versiune}\\libexec\\*"',s)
if __name__=='__main__':unittest.main(verbosity=2)
