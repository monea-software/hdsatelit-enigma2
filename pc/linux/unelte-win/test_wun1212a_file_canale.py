import ast,types,sys,unittest
from pathlib import Path
I=Path('$HDS_RADACINA/hdsatelit-image-wun1212a');sys.path.insert(0,str(I/'lib/python'))
from Components import HdsMouseEcran
node=next(n for n in ast.walk(ast.parse((I/'lib/python/Screens/ChannelSelection.py').read_text(encoding='utf-8-sig'))) if isinstance(n,ast.FunctionDef) and n.name=='hdsGestMouse')
ns={'MODE_RADIO':1};exec(compile(ast.Module(body=[node],type_ignores=[]),'header','exec'),ns)
class Inst:
 def __init__(self,x,shown=True):self.x=x;self.shown=shown
 def getAbsolutePosition(self):return types.SimpleNamespace(x=lambda:self.x,y=lambda:0)
 def size(self):return types.SimpleNamespace(width=lambda:90,height=lambda:30)
 def isVisible(self):return self.shown
class Screen(dict):
 hdsGestMouse=ns['hdsGestMouse']
 def __init__(self):
  super().__init__();self.hdsCapPornit=True;self.active=True;self.hdsCap=types.SimpleNamespace(grupe=5);self.mode=0;self.events=[];self.renderer=[]
  for i,key in enumerate(['hdsCapTv','hdsCapRadio','hdsCapCauta']+['hdsCapG%d'%j for j in range(5)]):
   source=object();self[key]=source;self.renderer.append(types.SimpleNamespace(source=source,instance=Inst(i*100)))
 def hdsCapActiv(self):return self.active
 def hdsComutaLista(self):self.mode=1-self.mode;self.events.append('switch')
 def hdsCautare(self):self.events.append('search')
 def hdsAlegeGrupa(self,i):self.events.append(i)
class Header(unittest.TestCase):
 def test_radio_then_tv(self):
  s=Screen();s.hdsGestMouse('clic',110,10);self.assertEqual(s.mode,1);s.hdsGestMouse('clic',10,10);self.assertEqual(s.mode,0)
 def test_current_tab_no_toggle(self):
  s=Screen();s.hdsGestMouse('clic',10,10);self.assertEqual(s.events,[])
 def test_all_groups_existing_actions(self):
  for i in range(5):
   s=Screen();s.hdsGestMouse('clic',310+i*100,10);self.assertEqual(s.events,[i])
 def test_search_existing_action(self):
  s=Screen();s.hdsGestMouse('clic',210,10);self.assertEqual(s.events,['search'])
 def test_hidden_and_edit_no_click(self):
  s=Screen();s.renderer[1].instance.shown=False;self.assertIsNone(s.hdsGestMouse('clic',110,10));s.active=False;self.assertIsNone(s.hdsGestMouse('clic',10,10))
 def test_list_and_wheel_fall_back(self):
  s=Screen();self.assertIsNone(s.hdsGestMouse('clic',1000,100));self.assertIsNone(s.hdsGestMouse('rotita',110,10,pasi=1))
if __name__=='__main__':unittest.main(verbosity=2)
