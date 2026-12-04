# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Native account, profiles, catalog and receiver playback."""
import threading
from queue import Queue, Empty
from enigma import eTimer, eServiceReference
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.HdsServicii import SERVICES, controller
from Components.HdsServiciiRedare import Error


def play(session, bridge, title="Max"):
    from Screens.InfoBar import MoviePlayer
    from Components.HdsServiciiPozitie import player_class
    reference = eServiceReference(4097, 0, bridge.link())
    reference.setName(title)
    try:
        player = session.openWithCallback(lambda *args: bridge.close(), player_class(MoviePlayer, eTimer), reference, bridge)
        if player is None:
            raise Error(_("Redarea nu a pornit. Încearcă din nou."))
    except Exception:
        bridge.close()
        raise


class HdsServiciiAlege(Screen):
    """The menu entry: the services with a native client, one OK away."""
    skin = '''<screen name="HdsServiciiAlege" position="center,center" size="700,420" resolution="1920,1080" title="Servicii cu cont">
        <widget name="list" position="25,20" size="650,300" scrollbarMode="showOnDemand" />
        <widget name="keys" position="25,335" size="650,70" font="Regular;23" />
    </screen>'''

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_("Servicii cu cont"))
        self["list"] = MenuList([(title, id_) for id_, title, _module in SERVICES])
        self["keys"] = Label(_("OK: deschide serviciul   EXIT: închide"))
        self["actions"] = ActionMap(["OkCancelActions"], {"ok":self.open, "cancel":self.close}, -2)

    def open(self):
        row = self["list"].getCurrent()
        if row:
            self.session.open(HdsServicii, row[1])


class HdsServicii(Screen):
    skin = '''<screen name="HdsServicii" position="center,center" size="1100,650" resolution="1920,1080" title="Servicii cu cont">
        <widget name="status" position="25,20" size="1050,130" font="Regular;25" />
        <widget name="list" position="25,165" size="1050,340" scrollbarMode="showOnDemand" />
        <widget name="description" position="25,515" size="1050,65" font="Regular;23" />
        <widget name="keys" position="25,590" size="1050,45" font="Regular;23" />
    </screen>'''

    def __init__(self, session, service="max"):
        Screen.__init__(self, session)
        self.C = controller(service)
        self.title_text = self.C.state()["title"]
        self.setTitle(self.title_text)
        self.closed, self.busy, self.message = False, False, ""
        self.last_action = ""
        self.results = Queue()
        self.work_lock = threading.Lock()
        self.entries = []
        self.version = -1
        self["status"], self["description"] = Label(""), Label("")
        self["list"] = MenuList([])
        self["list"].onSelectionChanged.append(self.selection)
        self["keys"] = Label(_("Roșu: cont   Verde: catalog   Galben: caută   Albastru: profil   MENU: opțiuni"))
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "MenuActions"],
            {"cancel":self.back,"ok":self.open,"red":self.account,"green":lambda:self.work("home"),
             "yellow":self.search,"blue":lambda:self.work("profiles"),"menu":self.menu},-2)
        self.timer=eTimer()
        self.timer.callback.append(self.tick)
        self.onLayoutFinish.append(self.load)
        self.onClose.append(self.stop)

    def load(self):
        self.work("home")
        self.tick()

    def stop(self):
        with self.work_lock:
            self.closed=True
        self.timer.stop()
        while True:
            try:
                value=self.results.get_nowait()
                if value.get("play"):
                    value["play"].close()
            except Empty:
                break

    def work(self, action, **args):
        if self.busy or self.closed:
            return
        self.busy=True
        self.last_action=action
        self.message=_("Se încarcă...")
        def run():
            try:
                result=self.C.action(action,**args)
            except Error as error:
                result={"error":str(error)}
            except Exception:
                result={"error":_("Serviciul nu răspunde acum. Încearcă din nou.")}
            with self.work_lock:
                if self.closed:
                    if result.get("play"):
                        result["play"].close()
                else:
                    self.results.put(result)
        try:
            threading.Thread(target=run,name="HdsNativeService",daemon=True).start()
        except (RuntimeError,MemoryError):
            self.busy=False
            self.message=_("Serviciul nu răspunde acum. Încearcă din nou.")

    def tick(self):
        if self.closed:
            return
        try:
            result=self.results.get_nowait()
        except Empty:
            result=None
        if result is not None:
            self.busy=False
            message=result.get("error") or ""
            self.message=_(message) if message else ""
            if result.get("play"):
                try:
                    play(self.session,result["play"],self.title_text)
                except Exception:
                    self.message=_("Redarea nu a pornit. Încearcă din nou.")
            elif (self.last_action=="email" and not message
                    and (result.get("account") or {}).get("auth_stage")=="otp"):
                # The code was sent: ask for it right away, no extra key press.
                self.ask_code()
        state=self.C.state()
        if self.version != state["version"]:
            self.version=state["version"]
            self.entries=state["entries"]
            self["list"].setList([(row["title"],row["id"]) for row in self.entries])
            selected=next((i for i,row in enumerate(self.entries) if row["id"]==state["selected"]),0)
            self["list"].moveToIndex(selected)
        auth=state.get("auth","code")
        state=state["account"]
        lines=[_("Cont conectat.") if state["linked"] else _("Conectează contul cu butonul roșu.")]
        if auth=="email":
            if not state["linked"] and state.get("auth_stage")=="otp":
                lines=[_("Am cerut codul. Scrie codul primit prin e-mail cu butonul roșu.")]
        elif state["pending"]:
            lines=[_("Deschide această adresă pe telefon sau calculator:"),state["url"],state["code"]]
            if not self.busy and state["poll_after"]<=0:
                self.work("poll")
        if self.message:
            lines.append(self.message)
        elif self.version > 0 and not self.entries and not state["pending"]:
            lines.append(_("Serviciul nu a trimis titluri pentru această listă."))
        self["status"].setText("\n".join(lines))
        self.timer.start(500,True)

    def selection(self):
        current=self["list"].getCurrent()
        entry=next((x for x in self.entries if current and x["id"]==current[1]),{})
        self["description"].setText(entry.get("description", ""))

    def back(self):
        if not self.busy and self.C.state()["can_back"]:
            self.work("back")
        else:
            self.close()

    def open(self):
        row=self["list"].getCurrent()
        if row:
            entry=next((x for x in self.entries if x["id"]==row[1]),{})
            if entry.get("pin"):
                from Screens.InputBox import InputBox
                from Components.Input import Input
                self.session.openWithCallback(lambda pin:self.work("open",id_=row[1],pin=pin) if pin else None,
                    InputBox,title=_("PIN-ul profilului"),type=Input.PIN)
            else:
                self.work("open",id_=row[1])

    def search(self):
        from Screens.VirtualKeyBoard import VirtualKeyBoard
        self.session.openWithCallback(lambda value:self.work("search",query=value) if value else None,
            VirtualKeyBoard,title=_("Caută"),text="")

    def account(self):
        state=self.C.state()
        if state["account"]["linked"]:
            from Screens.MessageBox import MessageBox
            self.session.openWithCallback(lambda yes:self.work("disconnect") if yes else None,
                MessageBox,_("Deconectezi contul?"),type=MessageBox.TYPE_YESNO,default=False)
        elif state.get("auth")=="email":
            if state["account"].get("auth_stage")=="otp":
                self.ask_code()
            else:
                from Screens.VirtualKeyBoard import VirtualKeyBoard
                self.session.openWithCallback(lambda value:self.work("email",value=value.strip()) if value else None,
                    VirtualKeyBoard,title=_("Adresa de e-mail a contului"),text="")
        else:
            self.work("start")

    def ask_code(self):
        from Screens.InputBox import InputBox
        from Components.Input import Input
        self.session.openWithCallback(lambda value:self.work("code",value=value.strip()) if value else None,
            InputBox,title=_("Codul primit prin e-mail"),windowTitle=self.title_text,type=Input.NUMBER)

    def menu(self):
        from Screens.ChoiceBox import ChoiceBox
        options=[(_("Lista mea"),"my-stuff"),(_("Catalog"),"home"),(_("Profiluri"),"profiles"),
            (_("Instalează modulul Widevine"),"widevine")]
        def selected(value):
            if value and value[1]=="widevine":
                from Components.HdsWidevine import instaleaza
                instaleaza(self.session)
            elif value:
                self.work(value[1])
        self.session.openWithCallback(selected,ChoiceBox,title=self.title_text,list=options)
