# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Receiver file manager, using the same filesystem operations as /fisiere."""
import posixpath
import threading

try:
    _
except NameError:
    from gettext import gettext as _
from enigma import eTimer
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.InputBox import InputBox


def sort_entries(entries, order="name"):
    def key(e):
        value = -e.get("size", 0) if order == "size" else -e.get("mtime", 0) if order == "date" else e["name"].casefold()
        return (not (e["type"] == "directory" or e.get("is_directory")), value, e["name"])
    return sorted(entries, key=key)


class FileManager(Screen):
    closed = True
    skin = '''<screen name="HdsFisiere" resolution="1920,1080" position="center,center" size="1160,660" title="File manager">
        <widget name="path" position="20,15" size="1120,45" font="Regular;28" />
        <widget name="files" position="20,70" size="1120,440" scrollbarMode="showOnDemand" font="Regular;28" itemHeight="44" />
        <widget name="status" position="20,520" size="1120,40" font="Regular;24" />
        <widget name="keys" position="20,568" size="1120,72" font="Regular;24" />
    </screen>'''

    def __init__(self, session, core=None):
        Screen.__init__(self, session)
        if core is None:
            from Plugins.Extensions.HdsWebControl.fisiere_core import FisiereCore
            core = FisiereCore()
        self.core = core
        self.path, self.order, self.clipboard = "/media", "name", None
        self._selection_after_refresh = None
        self.closed, self.job, self.after = False, None, None
        self.cancelled = threading.Event()
        self["path"], self["status"] = Label(""), Label("")
        self["keys"] = Label(_("OK: Open   MENU: More   EXIT: Back\nRED: Delete   GREEN: Copy   YELLOW: Move   BLUE: Rename"))
        self["files"] = MenuList([], enableWrapAround=True)
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "MenuActions", "DirectionActions"], {
            "ok": self.open_entry, "cancel": self.back, "red": self.delete,
            "up": self["files"].up, "down": self["files"].down,
            "left": self["files"].pageUp, "right": self["files"].pageDown,
            "green": lambda: self.remember("copy"), "yellow": lambda: self.remember("move"),
            "blue": self.rename, "menu": self.more}, -1)
        self.timer = eTimer()
        self.timer.callback.append(self.poll)
        self.onClose.append(self.cleanup)
        self.onLayoutFinish.append(self.refresh)
        self.setTitle(_("File manager"))

    def cleanup(self):
        self.closed = True
        self.cancelled.set()
        self.timer.stop()
        if self.job is None:
            self.core.close()

    def work(self, action, after):
        if self.closed or self.job is not None:
            return
        box = {}
        core, cancelled = self.core, self.cancelled
        self.job, self.after = box, after
        self["status"].setText(_("Working..."))
        def run():
            try:
                box["result"] = action(core)
            except Exception as e:
                box["error"] = str(e)
            finally:
                box["done"] = True
                if cancelled.is_set():
                    core.close()
        threading.Thread(target=run, daemon=True, name="HdsFiles").start()
        self.timer.start(100, False)

    def poll(self):
        if self.closed or self.job is None or not self.job.get("done"):
            return
        self.timer.stop()
        box, after = self.job, self.after
        self.job, self.after = None, None
        self["status"].setText("")
        if "error" in box:
            self.session.open(MessageBox, box["error"], MessageBox.TYPE_ERROR)
        else:
            after(box.get("result"))

    def refresh(self, unused=None):
        path = self.path
        def read(core):
            page = core.list_directory(path, _all=True)
            return page["path"], page["entries"]
        self.work(read, self.show_entries)

    def show_entries(self, result):
        self.path, entries = result
        self["path"].setText(self.path)
        rows = []
        if self.path != "/":
            rows.append(("[..]", {"path": posixpath.dirname(self.path), "type": "directory", "parent": True}))
        for e in sort_entries(entries, self.order):
            directory = e["type"] == "directory" or e.get("is_directory")
            detail = "" if directory else "  %.1f MiB" % (e["size"] / 1048576.0)
            rows.append((("[" + e["name"] + "]") if directory else e["name"] + detail, e))
        self["files"].setList(rows)
        if self._selection_after_refresh is not None:
            for index, row in enumerate(rows):
                if row[1]["path"] == self._selection_after_refresh:
                    self["files"].moveToIndex(index)
                    break
            self._selection_after_refresh = None
        self["status"].setText(_("Items: %d") % len(entries))

    def current(self):
        row = self["files"].getCurrent()
        return row[1] if row else None

    def open_entry(self):
        if self.job is not None:
            return
        e = self.current()
        if not e:
            return
        if e["type"] == "directory" or e.get("is_directory"):
            self.path = e["path"]
            self.refresh()
        elif e["path"].lower().endswith(".ipk"):
            self.install(e["path"])

    def back(self):
        if self.job is not None:
            self.close()
            return
        if self.path == "/":
            self.close()
        else:
            self.path = posixpath.dirname(self.path)
            self.refresh()

    def remember(self, action):
        e = self.current()
        if self.job is None and e and not e.get("parent"):
            self.clipboard = action, e["path"]
            self["status"].setText(_("Open the destination folder, then MENU > Paste here."))

    def paste(self):
        if self.clipboard:
            action, path = self.clipboard
            destination = self.path
            cancelled = self.cancelled.is_set
            self.work(lambda core: core.operate(action, [path], destination=destination,
                      cancelled=cancelled), self.operation_done)

    def operation_done(self, result):
        if result and result.get("errors"):
            self.session.open(MessageBox, "\n".join(str(e.get("message", e)) for e in result["errors"]), MessageBox.TYPE_ERROR)
        elif result and result.get("action") == "move":
            self.clipboard = None
        elif result and result.get("action") == "rename" and result.get("results"):
            self._selection_after_refresh = result["results"][0]["destination"]
        self.refresh()

    def rename(self):
        e = self.current()
        if self.job is not None or not e or e.get("parent"):
            return
        path = e["path"]
        def renamed(name):
            if name and name != e["name"]:
                self._selection_after_refresh = path
                self.work(lambda core: core.operate("rename", [path], name=name), self.operation_done)
        self.session.openWithCallback(renamed, InputBox,
            title=_("New name (LEFT/RIGHT: cursor, TEXT: keyboard)"), windowTitle=_("Rename"), text=e["name"])

    def delete(self):
        e = self.current()
        if self.job is not None or not e or e.get("parent"):
            return
        def planned(plan):
            def confirmed(yes):
                if yes:
                    cancelled = self.cancelled.is_set
                    self.work(lambda core: core.execute_delete(plan["token"], cancelled=cancelled), self.operation_done)
            self.session.openWithCallback(confirmed, MessageBox, _("Delete %s?") % e["name"] + "\n" + plan["warning"],
                                          MessageBox.TYPE_YESNO, default=False)
        self.work(lambda core: core.plan_delete([e["path"]]), planned)

    def more(self):
        if self.job is not None:
            return
        choices = [(_("Sort by name"), "name"), (_("Sort by date"), "date"), (_("Sort by size"), "size"),
                   (_("Go to root folder"), "root"), (_("Close"), "close")]
        if self.clipboard:
            choices.insert(0, (_("Paste here"), "paste"))
        def chosen(row):
            if not row:
                return
            action = row[1]
            if action == "paste":
                self.paste()
            elif action == "close":
                self.close()
            else:
                if action == "root":
                    self.path = "/"
                else:
                    self.order = action
                self.refresh()
        self.session.openWithCallback(chosen, ChoiceBox, title=_("File manager"), list=choices)

    def install(self, path):
        def plan(core):
            from Components import HdsPachete as P, HdsExtensiiLucru as L
            return L.planFisier(P.FisierIpk(path), catalog=P.incarca())
        def ready(result):
            from Screens.HdsExtensii import HdsExtensiiActiune
            plan_, error = result
            if plan_:
                self.session.openWithCallback(self.refresh, HdsExtensiiActiune, plan_)
            else:
                self.session.open(MessageBox, str(error[0]) if error else _("The package could not be prepared."), MessageBox.TYPE_ERROR)
        self.work(plan, ready)


def main(session, **kwargs):
    session.open(FileManager)


def menu(menuid, **kwargs):
    return [(_("File manager"), main, "hds_fisiere", 60)] if menuid == "hds_media" else []


def Plugins(**kwargs):
    return [PluginDescriptor(name=_("File manager"), description=_("Copy, move, rename and sort files; install packages."),
                             where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main),
            PluginDescriptor(where=PluginDescriptor.WHERE_MENU, fnc=menu)]
