# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Shared native service actions and a credential-free TV/web projection."""
import importlib
import secrets
import threading
from collections import deque
from Components.HdsServiciiRedare import Error

# Services with a native client, in the order shown on the TV and on the web.
# Each module has client() and a Client with service/title/auth.
SERVICES = (("max", "Max", "Components.HdsServiciiMax"), ("disney", "Disney+", "Components.HdsServiciiDisney"))


def N_(text):
    return text


def text(value, limit):
    return "".join(c for c in value if c >= " " or c == "\n")[:limit] if isinstance(value, str) else ""


class Controller:
    def __init__(self, client):
        self.client = client
        self.io, self.lock = threading.Lock(), threading.Lock()
        self.entries, self.targets = [], {}
        self.history = deque(maxlen=16)
        self.selected = ""
        self.version = 0

    def state(self):
        with self.lock:
            return {"result":True, "service":getattr(self.client, "service", "max"), "title":getattr(self.client, "title", "Max"),
                "auth":getattr(self.client, "auth", "code"), "services":[{"id":id_, "title":title} for id_, title, _module in SERVICES],
                "account":self.client.state(),
                "entries":[dict(entry) for entry in self.entries], "can_back":bool(self.history),
                "selected":self.selected,"version":self.version}

    def _entries(self, data, profiles=False, skip=None):
        entries, targets, seen = [], {}, set()
        pending = deque(data)
        visited = set()
        while pending and len(visited) < 20000 and len(entries) < 500:
            row = pending.popleft()
            if not isinstance(row, dict) or id(row) in visited:
                continue
            visited.add(id(row))
            kind, id_ = row.get("type"), row.get("id")
            title = text(row.get("name") or row.get("title") or row.get("profileName"), 250)
            edit = row.get("edit") if isinstance(row.get("edit"),dict) else {}
            target={"kind":kind,"id":id_,"edit":edit.get("id")}
            if kind == "show" and row.get("showType") in ("MOVIE","STANDALONE"):
                kind="video"
                target.update(kind=kind,resolve_show=True)
            elif kind == "video" and row.get("videoType") == "EPISODE" and not edit.get("id"):
                show=row.get("show") or {}
                if isinstance(show,dict) and show.get("id"):
                    kind,id_="show",show["id"]
                    title=text(show.get("name"),250) or title
                    target.update(kind=kind,id=id_)
            elif kind == "season":
                target.update(show=row.get("_hds_show"),number=row.get("seasonNumber"))
                title=title or text(str(row.get("displayName") or row.get("seasonNumber") or ""),250)
            if isinstance(id_, str) and title and kind in (("profile",) if profiles else ("collection", "show", "video", "season")):
                key = (kind, id_)
                if key not in seen and key != skip:
                    seen.add(key)
                    token = secrets.token_hex(16)
                    entries.append({"id":token,"kind":kind,"title":title,"description":text(row.get("description"),2000),
                        "pin":bool(row.get("isPinProtected") or row.get("hasPin")) if kind == "profile" else False})
                    targets[token] = target
                # Collections and shows are opened on demand, not flattened into
                # a second list of all episodes and rails.
                if key != skip:
                    continue
            for value in row.values():
                if isinstance(value, list):
                    pending.extend(value)
                elif isinstance(value, dict):
                    pending.append(value)
        continuation=getattr(data,"next",None)
        if continuation:
            token=secrets.token_hex(16)
            entries.append({"id":token,"kind":"page","title":N_("Mai multe..."),"description":"","pin":False})
            targets[token]={"kind":"page","id":"","source":continuation}
        with self.lock:
            self.entries, self.targets = entries, targets
            self.selected = ""
            self.version += 1

    def action(self, action, id_="", query="", pin=None, value=""):
        with self.io:
            try:
                if action == "start":
                    self.client.start()
                elif action in ("email", "code"):
                    # Sign-in by e-mail and a one-time code. The address and the
                    # code stay in this call; state() never returns them.
                    if getattr(self.client, "auth", "code") != "email":
                        raise Error(N_("Comanda aleasă nu este validă."))
                    if action == "email":
                        self.client.send_email(value)
                    else:
                        self.client.submit_otp(value)
                elif action == "poll":
                    self.client.poll()
                elif action == "disconnect":
                    self.client.disconnect()
                    with self.lock:
                        self.history.clear()
                    self._entries([])
                elif action == "profiles":
                    data = self.client.profiles()
                    self._entries(data, profiles=True)
                    with self.lock:
                        self.history.clear()
                elif action in ("home", "my-stuff", "search"):
                    data = self.client.catalog(action, query=query)
                    skip = ("collection",data[0].get("id")) if action == "search" and len(data) == 1 and data[0].get("type") == "collection" else None
                    self._entries(data, skip=skip)
                    with self.lock:
                        self.history.clear()
                elif action == "back":
                    with self.lock:
                        if self.history:
                            self.entries,self.targets,self.selected = self.history.pop()
                            self.version += 1
                elif action == "open":
                    with self.lock:
                        target = self.targets.get(id_)
                    if target is None:
                        raise Error(N_("Lista s-a schimbat. Alege din nou."))
                    kind, target_id = target["kind"],target["id"]
                    if kind == "profile":
                        self.client.profile(target_id, pin)
                        self._entries(self.client.catalog())
                    elif kind == "video":
                        edit=target.get("edit")
                        if target.get("resolve_show"):
                            edit=self.client.edit(target_id)
                        if not edit:
                            raise Error(N_("Serviciul nu a trimis informațiile de redare ale filmului. Încearcă din nou."))
                        bridge = self.client.play(edit)
                        return {**self.state(), "play":bridge}
                    else:
                        with self.lock:
                            previous = (self.entries,self.targets,id_)
                        if kind == "page":
                            source=target["source"]
                            if source["kind"] == "season":
                                data=self.client.season(source["show"],source["number"],page=source["page"])
                            else:
                                data=self.client.catalog(source["kind"],id_=source.get("id_",""),query=source.get("query",""),page=source["page"])
                            skip=("collection",data[0].get("id")) if len(data)==1 and data[0].get("type")=="collection" else None
                        elif kind == "season":
                            data=self.client.season(target.get("show") or "",target.get("number"))
                            skip=("collection",data[0].get("id")) if len(data)==1 and data[0].get("type")=="collection" else None
                        else:
                            data=self.client.catalog(kind,id_=target_id)
                            skip=(kind,target_id)
                        self._entries(data,skip=skip)
                        with self.lock:
                            self.history.append(previous)
                else:
                    raise Error(N_("Comanda aleasă nu este validă."))
                return self.state()
            except Error:
                raise
            except Exception:
                # Do not expose a provider response, URL, token or account name
                # through exception text in either UI or assistance logs.
                raise Error(N_("Serviciul a trimis date într-un format neașteptat. Încearcă din nou.")) from None


# The first service keeps its historical module attribute; the others are
# created on first use, one controller and one client per service.
_controller = None
_others = {}
_lock = threading.Lock()


def controller(service="max"):
    global _controller
    row = next((row for row in SERVICES if row[0] == service), None)
    if row is None:
        raise Error(N_("Serviciul ales nu este disponibil."))
    with _lock:
        current = _controller if service == SERVICES[0][0] else _others.get(service)
        if current is None:
            current = Controller(importlib.import_module(row[2]).client())
            if service == SERVICES[0][0]:
                _controller = current
            else:
                _others[service] = current
        return current
