# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Observator exclusiv pentru copia de proba. Se copiaza ca plugin WmsProbe.
Nu intra in pachetul produsului. Citeste numai starea vizibila, fara configurari.
"""
import json
import os
import time
from enigma import eTimer, eActionMap
from Plugins.Plugin import PluginDescriptor

class Proba:
 def __init__(self, session):
  self.session = session
  self.timer = eTimer()
  self.timer.callback.append(self.pas)
  self.timer.start(150, False)
  self.anterior = None
  eActionMap.getInstance().bindAction('', -2147483648, self.tasta)

 def tasta(self, key, flag):
  with open('/tmp/wms-taste.jsonl', 'a') as f: f.write(json.dumps(dict(key=key, flag=flag, ecran=type(self.session.current_dialog).__name__)) + '\n')
  return 0

 def stare(self):
  from Components.HdsMouseEcran import _widgeturi, _dreptunghi
  s = self.session.current_dialog
  r = dict(ecran=type(s).__name__, timp=time.time(), widgeturi=[])
  for n in ('ales', 'sel', 'index', '_dalaAles', '_dalaInceput', 'focus', 'filaCurenta', 'grilaActiva', 'currPage'):
   v = getattr(s, n, None)
   if isinstance(v, (str, int, float, bool)):
    r[n] = v
  gr = getattr(s, 'grila', None)
  if gr is not None and hasattr(gr, 'r'):
   r['youtube'] = dict(rand=gr.r, coloana=gr.c, sus=gr.sus, randuri=len(gr.randuri))
  if hasattr(s, 'aplicatii'):
   r['aplicatii'] = [a['id'] for a in s.aplicatii]
  for n, c, inst in _widgeturi(s):
   try:
    if not inst.isVisible(): continue
    w = dict(nume=n, dreptunghi=_dreptunghi(inst))
    if hasattr(inst, 'getCurrentIndex'): w['index'] = inst.getCurrentIndex()
    if hasattr(inst, 'getItemHeight'): w['inaltime'] = inst.getItemHeight()
    if hasattr(c, 'getText') and n not in ('config',): w['text'] = c.getText()[:200]
    r['widgeturi'].append(w)
   except Exception: pass
  try:
   from Screens.InfoBar import InfoBar
   r['bulina'] = bool(InfoBar.instance.unhandledKeyDialog.instance.isVisible())
  except Exception: pass
  return r

 def deschide(self, nume):
  if nume == 'clip-public':
   s = self.session.current_dialog
   s.porneste(dict(id='aqz-KE-bpKQ', titlu='Big Buck Bunny', fel='film'))
  elif nume == 'canal':
   from enigma import eServiceReference
   ref = eServiceReference(4097, 0, '/media/hdd/wms1212a/proba.ts')
   ref.setName('Proba WMS1212A')
   self.session.nav.playService(ref)
   from Screens.InfoBar import InfoBar
   InfoBar.instance.show()
  elif nume == 'aplicatii':
   from Screens.HdsAplicatii import HdsAplicatii
   self.session.open(HdsAplicatii)
  elif nume == 'extensii':
   from Screens.HdsExtensii import HdsExtensii
   self.session.open(HdsExtensii)
  elif nume == 'youtube':
   from Screens.HdsYouTube import HdsYouTube
   self.session.open(HdsYouTube)
  elif nume == 'filme':
   from Screens.HdsFilmeSeriale import deschide
   from Components import HdsVodDisc
   HdsVodDisc.RADACINI = ['/media/hdd']
   deschide(self.session)
  elif nume == 'galerie':
   from Plugins.Extensions.PicturePlayer.plugin import picshow
   from Components.config import config
   config.pic.lastDir.value = '/media/hdd/wms1212a/'
   self.session.open(picshow)
  elif nume == 'epg':
   from Screens.HdsGhidGrafic import HdsGhidGrafic
   from enigma import eServiceCenter, eServiceReference
   root = eServiceReference('1:7:1:0:0:0:0:0:0:0:(type == 1) ORDER BY name')
   refs = eServiceCenter.getInstance().list(root).getContent('R')[:30]
   from enigma import eEPGCache
   now = int(time.time())
   for i, ref in enumerate(refs):
    eEPGCache.getInstance().importEvents(ref.toString(), [(now-600,1800,'Emisiune de proba %d' % i, 'Proba mouse','Eveniment exclusiv in copia WMS1212A',i+100), (now+1200,1800,'Urmeaza %d' % i,'Proba mouse','Eveniment viitor pentru clic',i+200)])
   self.session.open(HdsGhidGrafic, refs)
  elif nume == 'meniu':
   from Screens.Menu import MainMenu, mdom
   self.session.open(MainMenu, mdom.getroot().find(".//menu[@key='mainmenu']"))

 def pas(self):
  try:
   if os.path.exists('/tmp/wms-cere.json'):
    with open('/tmp/wms-cere.json') as f: q = json.load(f)
    os.unlink('/tmp/wms-cere.json')
    self.deschide(q['deschide'])
   r = self.stare()
   with open('/tmp/wms-stare.tmp', 'w', encoding='utf-8') as f: json.dump(r, f, ensure_ascii=False)
   os.replace('/tmp/wms-stare.tmp', '/tmp/wms-stare.json')
   cmp = dict(r); cmp.pop('timp', None)
   if cmp != self.anterior:
    self.anterior = cmp
    with open('/tmp/wms-istoric.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(r, ensure_ascii=False) + '\n')
  except Exception as e:
   print('[WmsProbe] %r' % e)

proba = None

def start(reason, session=None, **kw):
 global proba
 if reason == 0 and session is not None: proba = Proba(session)

def Plugins(**kw):
 return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=start)]



