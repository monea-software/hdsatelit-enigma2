# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""SDL gestures use the image mouse engine, including custom widget grids."""
from enigma import eActionMap, eRCInput, eTimer
from Components.HdsMouseEcran import MouseEcran, dinMouse, apasaTasta
from Plugins.Plugin import PluginDescriptor

FIFO = "/tmp/e2mouse"


def jurnal(text):
 print("[EmulatorMouse] %s" % text)


def apasa(cod):
 with dinMouse():
  apasaTasta(cod)


class Mouse:
 def __init__(self, session):
  self.session = session
  self.buf = b""
  self.poz = 0
  self.inceput = None
  self.motor = MouseEcran(lambda: session.current_dialog, apasa=apasa, un_clic=True,
   setare=lambda nume: "obisnuit" if nume == "hds_mouse_rotita" else "meniu")
  with open(FIFO, "wb"):
   pass
  self.timer = eTimer()
  self.timer.callback.append(self.citeste)
  self.timer.start(30, False)
  jurnal("pornit: motorul comun al imaginii")

 def citeste(self):
  try:
   with open(FIFO, "rb") as f:
    f.seek(self.poz)
    nou = f.read(65536)
   self.poz += len(nou)
   self.buf += nou
   while b"\n" in self.buf:
    linie, self.buf = self.buf.split(b"\n", 1)
    try:
     self.eveniment(linie.decode("ascii").split())
    except Exception as e:
     jurnal("gest: %r" % e)
  except OSError as e:
   jurnal("citire: %s" % e)

 def eveniment(self, parti):
  if not parti:
   return
  fel = parti[0]
  if fel == "reincarca_canale":
   from enigma import eDVBDB
   eDVBDB.getInstance().reloadServicelist()
   eDVBDB.getInstance().reloadBouquets()
   return
  if eRCInput.getInstance().islocked():
   return
  if fel == "tasta" and len(parti) == 3:
   eActionMap.getInstance().keyPressed("SDL", int(parti[1]), 0 if parti[2] == "1" else 1)
   return
  if fel == "mousekey" and len(parti) == 2:
   apasa(int(parti[1]))
   return
  if len(parti) < 3:
   return
  x, y = int(parti[1]), int(parti[2])
  opt = dict(x=x, y=y)
  if fel == "click" and len(parti) == 4:
   fel = "clic"
   opt["clicuri"] = int(parti[3])
   self.inceput = (x, y)
  elif fel == "wheel" and len(parti) == 4:
   fel = "rotita"
   opt["pasi"] = int(parti[3])
  elif fel == "drag":
   if self.inceput is not None:
    opt.update(x0=self.inceput[0], y0=self.inceput[1])
  elif fel == "dragend":
   self.inceput = None
  elif fel not in ("dreapta", "mijloc"):
   return
  rez = self.motor.gest(fel, **opt)
  if fel != "dragend":
   jurnal("%s %d,%d: %s" % (fel, x, y, rez))


mouse = None


def sessionstart(reason, session=None, **kwargs):
 global mouse
 if reason == 0 and session is not None and mouse is None:
  try:
   mouse = Mouse(session)
  except Exception as e:
   jurnal("nu pot porni: %r" % e)


def Plugins(**kwargs):
 return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, needsRestart=True, fnc=sessionstart)]
