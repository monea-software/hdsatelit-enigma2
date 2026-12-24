# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Proba izolata WKY1212A. Nu intra in produs.
import os, json, traceback
from enigma import eTimer, eRCInput
from Plugins.Plugin import PluginDescriptor
ROOT=os.environ['HDS_RADACINA']
class Probe:
 def __init__(self, session):
  self.session=session
  self.timer=eTimer(); self.timer.callback.append(self.tick); self.timer.start(200,False)
  self.last=None; self.result=[]
 def tick(self):
  p=ROOT+'/tmp/wky-command.json'
  if os.path.exists(p):
   try:
    with open(p,encoding='utf-8-sig') as f: c=json.load(f)
    os.unlink(p)
    what=c['open']
    if what=='message':
     from Screens.MessageBox import MessageBox
     self.session.openWithCallback(self.done,MessageBox,'Am găsit un buchet care lipsea din listă și l-am pus la loc: Legal Online TV Channels',MessageBox.TYPE_INFO,timeout=c.get('timeout',-1))
    elif what=='text':
     from Screens.InputBox import InputBox
     self.session.openWithCallback(self.done,InputBox,title=c['title'],text='')
    elif what=='setup':
     from Screens.Setup import Setup
     from Components.config import config
     if c.get('alta'): config.usage.hds_tuner_rezerva.value='adresa'
     d=self.session.open(Setup,'hds_tuner_rezerva')
     if c.get('alta'): d['config'].setCurrentIndex(1)
    elif what=='edit':
     from Components.HdsMouseEcran import MouseEcran
     self.result.append(MouseEcran(lambda:self.session.current_dialog).gest('text',text=c['text']))
    elif what=='yellow':
     from Screens.MessageBox import MessageBox
     self.session.openWithCallback(self.done,MessageBox,'Proba butonului galben',MessageBox.TYPE_INFO,
      actiuneGalbena=lambda:self.result.append('yellow'),textGalben='Detalii')
    elif what=='about':
     from Screens.Information import HdsAbout
     self.session.open(HdsAbout)
    elif what=='close':
     self.session.current_dialog.close()
    elif what=='news':
     from Screens.HdsJurnalVersiuni import HdsJurnalVersiuni
     self.session.open(HdsJurnalVersiuni)
   except Exception:
    self.result.append(traceback.format_exc())
  d=self.session.current_dialog
  try:
   from Screens.InfoBar import InfoBar
   info=InfoBar.instance
   out={'pid':os.getpid(),'screen':type(d).__name__,'mode':eRCInput.getInstance().getKeyboardMode(),'unused':bool(info and info.unhandledKeyDialog.shown),'results':self.result,'widgets':{}}
   if 'input' in d: out['text']=d['input'].getText()
   if 'config' in d:
    out['config']=[(row[0],str(row[1].value)) for row in d['config'].list if len(row)>1]
    out['selected']=d['config'].getCurrentIndex()
   from Components.HdsMouseEcran import _widgeturi,_dreptunghi
   for n,comp,i in _widgeturi(d):
    if i.isVisible(): out['widgets'][n]=_dreptunghi(i)
   with open(ROOT+'/tmp/wky-state.json','w',encoding='utf-8') as f: json.dump(out,f,ensure_ascii=False)
  except Exception: pass
 def done(self,*args): self.result.append(args)
probe=None
def sessionstart(reason,session=None,**kw):
 global probe
 if reason==0 and session is not None: probe=Probe(session)
def Plugins(**kw): return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART,fnc=sessionstart)]
