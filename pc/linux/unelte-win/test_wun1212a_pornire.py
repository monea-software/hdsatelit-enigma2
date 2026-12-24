import ast,types,os,unittest
from pathlib import Path
from unittest.mock import patch,Mock
I=Path('$HDS_RADACINA/hdsatelit-image-wun1212a')
src=ast.parse((I/'lib/python/Screens/InfoBarGenerics.py').read_text(encoding='utf-8-sig'))
cls=next(n for n in src.body if isinstance(n,ast.ClassDef) and n.name=='InfoBarChannelSelection');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='startupService')
config=types.SimpleNamespace(usage=types.SimpleNamespace(hds_pornire=types.SimpleNamespace(value='favorite')),tv=types.SimpleNamespace(lastservice=types.SimpleNamespace(value='')))
ns={'config':config};exec(compile(ast.Module(body=[fn],type_ignores=[]),'startupService','exec'),ns)
class Startup(unittest.TestCase):
 def screen(self):
  class S:startupService=ns['startupService']
  s=S();s.onShown=[s.startupService];s.mainMenu=Mock();s._hdsIncercarePornire=Mock();return s
 def test_windows_main_menu_no_config_write(self):
  s=self.screen()
  with patch.dict(os.environ,{'HDS_PC':'1'}),patch.object(os,'name','nt'):s.startupService()
  s.mainMenu.assert_called_once();s._hdsIncercarePornire.assert_not_called();self.assertEqual(config.usage.hds_pornire.value,'favorite');self.assertEqual(s.onShown,[])
 def test_receiver_keeps_startup_choice(self):
  s=self.screen()
  with patch.dict(os.environ,{'HDS_PC':'1'}),patch.object(os,'name','posix'):s.startupService()
  s.mainMenu.assert_not_called();s._hdsIncercarePornire.assert_called_once_with(0);self.assertEqual(s._hdsLantPornire[0],'favorite')
if __name__=='__main__':unittest.main(verbosity=2)
