# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Native Max client. Protocol data and account state are local to the receiver."""
import json
import base64
import os
import re
import tempfile
import threading
import time
import uuid
from xml.etree import ElementTree as ET
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener
from Components.HdsServiciiRedare import Bridge, Error, NoRedirect, address

BASE = "https://default.any-any.prd.api.discomax.com"
ACCOUNT = "/etc/enigma2/hds-streaming-max.json"
VERSION = "5.12.0.71"


def filter_manifest(body):
    """Keep the licensed L3 representations and their Widevine key IDs."""
    root = ET.fromstring(body)
    local = lambda node: node.tag.rsplit("}", 1)[-1]
    periods = [node for node in root if local(node) == "Period"]
    encrypted = lambda node: any(local(child) == "ContentProtection" for child in node.iter())
    if not any(encrypted(node) for node in periods):
        raise Error(N_("Serviciul nu a trimis informațiile de protecție ale filmului."))
    for period in periods:
        if not encrypted(period):
            root.remove(period)
            continue
        for parent in period.iter():
            for child in list(parent):
                if local(child) == "Representation" and int(child.get("height", parent.get("height", "0"))) >= 580:
                    parent.remove(child)
        allowed = set()
        for node in period.iter():
            if local(node) == "ContentProtection":
                for key, value in node.attrib.items():
                    if key.rsplit("}", 1)[-1] == "default_KID":
                        for item in value.split():
                            try:
                                allowed.add(uuid.UUID(item).bytes)
                            except ValueError:
                                raise Error(N_("Manifestul are informații DRM nevalide.")) from None
        for node in period.iter():
            if local(node) != "pssh" or not node.text or not allowed:
                continue
            try:
                raw = base64.b64decode(node.text.strip(), validate=True)
                if len(raw) < 32 or raw[4:8] != b"pssh" or int.from_bytes(raw[:4], "big") != len(raw):
                    raise ValueError()
                if raw[12:28] != uuid.UUID("edef8ba9-79d6-4ace-a3c8-27dcd51d21ed").bytes:
                    continue
                offset = 28
                if raw[8] == 1:
                    count = int.from_bytes(raw[offset:offset+4], "big")
                    offset += 4 + 16 * count
                elif raw[8] != 0:
                    raise ValueError()
                size = int.from_bytes(raw[offset:offset+4], "big")
                payload = raw[offset+4:]
                if len(payload) != size:
                    raise ValueError()
                def varint(pos):
                    result = 0
                    for shift in range(0, 70, 7):
                        byte = payload[pos]
                        pos += 1
                        result |= (byte & 127) << shift
                        if byte < 128:
                            return result, pos
                    raise ValueError()
                kept, pos = [], 0
                while pos < len(payload):
                    start = pos
                    tag, pos = varint(pos)
                    field, wire = tag >> 3, tag & 7
                    retain = True
                    if wire == 0:
                        _value, pos = varint(pos)
                    elif wire == 1:
                        pos += 8
                    elif wire == 5:
                        pos += 4
                    elif wire == 2:
                        length, pos = varint(pos)
                        retain = field != 2 or payload[pos:pos+length] in allowed
                        pos += length
                    else:
                        raise ValueError()
                    if field == 0 or pos > len(payload):
                        raise ValueError()
                    if retain:
                        kept.append(payload[start:pos])
                payload = b"".join(kept)
                normalized = b"pssh" + b"\0\0\0\0" + raw[12:28] + len(payload).to_bytes(4,"big") + payload
                node.text = base64.b64encode((len(normalized)+4).to_bytes(4,"big") + normalized).decode()
            except (ValueError, IndexError):
                raise Error(N_("Manifestul are informații DRM nevalide.")) from None
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def N_(text):
    return text


class Http:
    def request(self, method, url, headers, body=None):
        address(url)
        try:
            response = build_opener(NoRedirect()).open(Request(url, data=body, headers=headers, method=method), timeout=10)
        except HTTPError as error:
            response = error
        except OSError:
            raise Error(N_("Serviciul nu răspunde acum. Încearcă din nou.")) from None
        with response:
            raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise Error(N_("Răspunsul serviciului este prea mare."))
            return response.code, raw


def document(raw):
    try:
        data = json.loads(raw) if raw else {}
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (ValueError, UnicodeError):
        raise Error(N_("Serviciul a trimis date într-un format neașteptat.")) from None


def api_address(url):
    address(url)
    host = urlsplit(url).hostname
    if not (host == "api.discomax.com" or host.endswith(".api.discomax.com")):
        raise Error(N_("Adresa serviciului nu este validă."))
    return url


def rows(data):
    """Resolve JSON:API once per (type,id), with bounded shared relationships.

    The private graph may contain cycles; the UI projection walks it with an
    identity set. Cutting a cycle while expanding an unrelated artwork branch
    would otherwise hide the same show's episode rail later in the response.
    """
    source = data.get("data", [])
    if isinstance(source, dict):
        source = [source]
    if not isinstance(source,list):
        raise Error(N_("Serviciul a trimis date într-un format neașteptat."))
    records={}
    for row in list(data.get("included",[]))+source:
        if isinstance(row,dict):
            key=(row.get("type"),row.get("id"))
            if key not in records and len(records)>=10000:
                raise Error(N_("Catalogul serviciului este prea mare."))
            records[key]=row
    nodes={key:{"id":key[1],"type":key[0],"_meta":row.get("meta",{}),**row.get("attributes",{})}
        for key,row in records.items()}
    def related(row):
        key=(row.get("type"),row.get("id"))
        if key not in nodes:
            if len(nodes)>=10000:
                raise Error(N_("Catalogul serviciului este prea mare."))
            nodes[key]={"type":key[0],"id":key[1]}
        return nodes[key]
    for key,row in records.items():
        output=nodes[key]
        for field, relationship in row.get("relationships", {}).items():
            value = relationship.get("data")
            if isinstance(value, list):
                output[field] = [related(x) for x in value if isinstance(x, dict)]
            elif isinstance(value, dict):
                output[field] = related(value)
    return [related(row) for row in source if isinstance(row, dict)]


class CatalogPage(list):
    def __init__(self, values, source):
        super().__init__(values)
        self.next = None
        if len(values) == 1 and values[0].get("type") == "collection":
            meta = values[0].get("_meta") or {}
            try:
                current, total = int(meta.get("itemsCurrentPage",1)),int(meta.get("itemsTotalPages",1))
                if 1 <= current < total <= 1000:
                    self.next = dict(source,page=current+1)
            except (TypeError,ValueError):
                pass


class Client:
    service, title, auth = "max", "Max", "code"

    def __init__(self, path=ACCOUNT, http=None, clock=time.time):
        self.path, self.http, self.clock = path, http or Http(), clock
        self.io = threading.Lock()
        self.lock = threading.RLock()
        self.generation = 0
        self.pending = None
        self.config = None
        self.playbacks = []
        self.data = {}
        if os.path.islink(path):
            raise Error(N_("Fișierul contului nu este disponibil."))
        try:
            with open(path, "rb") as stream:
                value = document(stream.read(65537))
                if len(json.dumps(value)) <= 65536:
                    self.data = value
        except FileNotFoundError:
            pass
        except (OSError, Error):
            raise Error(N_("Fișierul contului nu este disponibil.")) from None
        self.device = self.data.get("device") or str(uuid.uuid4())
        self.client = self.data.get("client") or str(uuid.uuid4())
        self.access = self.data.get("token", "")

    def _forget(self):
        """Invalidate local authority before touching disk or waiting for HTTP."""
        with self.lock:
            self.generation += 1
            self.pending = None
            self.access, self.config, self.data = "", None, {}
            for bridge in self.playbacks:
                bridge.close()
            self.playbacks.clear()
            try:
                self._save()
            except OSError:
                try:
                    os.unlink(self.path)
                except FileNotFoundError:
                    pass
                except OSError:
                    raise Error(N_("Contul este deconectat acum, dar conectarea salvată nu a putut fi ștearsă de pe receptor.")) from None

    def state(self):
        # Capture dictionary references, never the writer's fsync lock. UI reads
        # only scalar fields; neither tokens nor progress dictionaries escape.
        data, pending = self.data, self.pending or {}
        seconds = max(0, int(pending.get("until", 0) - self.clock()))
        return {"service":"max", "linked":bool(data.get("token")), "pending":bool(seconds),
            "code":pending.get("code", "") if seconds else "", "url":pending.get("url", "") if seconds else "",
            "seconds":seconds, "poll_after":max(0, pending.get("next", 0) - self.clock()) if seconds else 0}

    def _save(self, value=None):
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".hds-max-", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(self.data if value is None else value, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _headers(self):
        result = {"Accept":"application/json", "Content-Type":"application/json",
            "User-Agent":"HD Satelit native/0.8", "x-disco-client":"ANDROIDTV:9:beam:" + VERSION,
            "x-disco-params":"realm=bolt,bid=beam,features=ar",
            "x-device-info":"beam/%s (HDSatelit/Enigma2; linux/armv7; %s/%s)" % (VERSION, self.device, self.client)}
        if self.access:
            result["Authorization"] = "Bearer " + self.access
        return result

    def _call(self, path, body=None, bootstrap=False):
        generation = self.generation
        url = BASE + path if bootstrap else self.endpoint(path)
        method = "GET" if body is None else "POST"
        status, raw = self.http.request(method, api_address(url), self._headers(), json.dumps(body).encode() if body is not None else None)
        if generation != self.generation:
            raise Error(N_("Contul a fost deconectat."))
        if status == 204:
            return status, {}
        if status == 401:
            self._forget()
            raise Error(N_("Conectarea contului a expirat. Conectează-l din nou."))
        data = document(raw)
        if status not in (200, 201) or data.get("errors"):
            code = str((data.get("errors") or [{}])[0].get("code", ""))
            if status == 401 or code == "invalid.token":
                self._forget()
                raise Error(N_("Conectarea contului a expirat. Conectează-l din nou."))
            raise Error(N_("Serviciul a refuzat cererea (HTTP %d).") % status)
        return status, data

    def bootstrap(self):
        generation = self.generation
        if not self.access:
            _, data = self._call("/token?realm=bolt", bootstrap=True)
            with self.lock:
                if generation != self.generation:
                    raise Error(N_("Contul a fost deconectat."))
                self.access = data["data"]["attributes"]["token"]
        if self.config is None:
            _, config = self._call("/session-context/headwaiter/v1/bootstrap", {}, bootstrap=True)
            with self.lock:
                if generation != self.generation:
                    raise Error(N_("Contul a fost deconectat."))
                self.config = config

    def endpoint(self, path):
        self.bootstrap()
        stem = path.split("?", 1)[0]
        matches = [row for row in self.config["endpoints"] if stem == row["path"] or row["path"] == "/" or stem.startswith(row["path"].rstrip("/") + "/")]
        if not matches:
            raise Error(N_("Serviciul nu a anunțat adresa acestei funcții."))
        route = max(matches, key=lambda row: len(row["path"]))
        base = self.config["apiGroups"][route["apiGroup"]]["baseUrl"].format(**self.config["routing"])
        return api_address(base + path)

    def start(self):
        with self.io:
            with self.lock:
                generation = self.generation
                if self.data.get("token") or (self.pending and self.pending["until"] > self.clock()):
                    return self.state()
            _, data = self._call("/authentication/linkDevice/initiate", {})
            value = data["data"]["attributes"]
            url = address(value["targetUrl"])
            code = value["linkingCode"]
            if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9 -]{3,32}", code):
                raise Error(N_("Serviciul nu a trimis un cod de conectare valid."))
            with self.lock:
                if generation == self.generation:
                    self.pending = {"code":code, "url":url, "until":self.clock() + 600, "next":self.clock() + 5}
            return self.state()

    def poll(self):
        with self.io:
            with self.lock:
                generation = self.generation
                if not self.pending or self.pending["until"] <= self.clock() or self.pending["next"] > self.clock():
                    return self.state()
                self.pending["next"] = self.clock() + 5
            try:
                status, value = self._call("/authentication/linkDevice/login", {})
            except Error:
                if generation != self.generation:
                    return self.state()
                raise
            if status == 204:
                return self.state()
            token = value["data"]["attributes"]["token"]
            if not isinstance(token, str) or not 1 <= len(token) <= 32768:
                raise Error(N_("Serviciul nu a confirmat conectarea contului."))
            with self.lock:
                if generation != self.generation:
                    return self.state()
                old_access = self.access
                self.access = token
            try:
                _, user = self._call("/users/me")
                data = {"token":token,"device":self.device,"client":self.client,"user_id":user["data"]["id"]}
                data["profile_id"] = user["data"].get("attributes", {}).get("selectedProfileId", "")
                with self.lock:
                    if generation == self.generation:
                        self._save(data)
                        self.data, self.pending, self.config = data, None, None
            except Exception:
                with self.lock:
                    if generation == self.generation:
                        self.access = old_access
                raise
            return self.state()

    def disconnect(self):
        with self.lock:
            config, headers = self.config, self._headers() if self.data.get("token") else None
        self._forget()
        # A local disconnect succeeds even offline. Revoke the captured session
        # without obtaining a new anonymous token or revoking a later login.
        if headers and config:
            try:
                routes = [r for r in config["endpoints"] if r["path"] in ("/", "/logout")]
                route = max(routes, key=lambda r: len(r["path"]))
                url = config["apiGroups"][route["apiGroup"]]["baseUrl"].format(**config["routing"]) + "/logout"
                with self.io:
                    self.http.request("POST", api_address(url), headers, b"{}")
            except Exception:
                pass

    def _linked(self):
        if not self.data.get("token"):
            raise Error(N_("Conectează contul pentru a continua."))

    def profiles(self):
        with self.io:
            self._linked()
            return rows(self._call("/users/me/profiles")[1])

    def profile(self, id_, pin=None):
        with self.io:
            self._linked()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", id_):
                raise Error(N_("Profilul ales nu este valid."))
            attributes = {"selectedProfileId":id_}
            if pin:
                attributes["profilePin"] = pin
            self._call("/users/me/profiles/switchProfile", {"data":{"type":"user", "id":self.data["user_id"],"attributes":attributes}})
            with self.lock:
                self.generation += 1
                for bridge in self.playbacks:
                    bridge.close()
                self.playbacks.clear()
                self.data["profile_id"] = id_
                self._save()
                self.config = None

    def resume(self, edit):
        with self.lock:
            key = self.data.get("profile_id", "") + ":" + edit
            return self.data.get("positions", {}).get(key, {}).get("position", 0)

    def progress(self, edit, position, duration, generation, ended=False):
        """Persist bounded local progress; never send a guessed provider event."""
        if not isinstance(position, (int, float)) or not isinstance(duration, (int, float)):
            return
        if not (0 <= position <= 7 * 86400 and 0 <= duration <= 7 * 86400):
            return
        with self.lock:
            if generation != self.generation or not self.data.get("token"):
                return
            key = self.data.get("profile_id", "") + ":" + edit
            positions = self.data.setdefault("positions", {})
            if ended or (duration > 0 and duration - position < 30):
                positions.pop(key, None)
            elif position >= 10:
                positions[key] = {"position":int(position), "updated":int(self.clock())}
                while len(positions) > 100:
                    del positions[min(positions, key=lambda k: positions[k].get("updated", 0))]
            self._save()

    def catalog(self, kind="home", id_="", query="", page=1):
        with self.io:
            if kind == "my-stuff":
                self._linked()
            params = {"include":"default", "decorators":"viewingHistory,badges,isFavorite,contentAction",
                "page[items.size]":50, "page[items.number]":max(1,min(1000,int(page)))}
            if kind == "search":
                if not 1 <= len(query) <= 200:
                    raise Error(N_("Scrie ce vrei să cauți."))
                data = rows(self._call("/cms/routes/search/result?include=default")[1])
                target = data[0]["target"]["items"][0]["collection"]["id"]
                path = "/cms/collections/" + target
                params["pf[query]"] = query
            elif kind in ("collection", "show"):
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", id_):
                    raise Error(N_("Catalogul ales nu este valid."))
                path = "/cms/collections/" + id_ if kind == "collection" else "/cms/routes/show/" + id_
            elif kind in ("home", "my-stuff"):
                path = "/cms/routes/" + kind
            else:
                raise Error(N_("Catalogul ales nu este valid."))
            document = self._call(path + "?" + urlencode(params))[1]
            if kind == "show":
                show = next((row for row in document.get("included",[]) if row.get("type") == "show" and row.get("id") == id_), None)
                if show:
                    expanded = rows({"data":show,"included":document.get("included",[])})[0]
                    seasons = expanded.get("seasons",[])
                    if seasons:
                        return [dict(season,_hds_show=id_) for season in seasons
                            if season.get("videoCountByType",{}).get("EPISODE",0)]
            return CatalogPage(rows(document),{"kind":kind,"id_":id_,"query":query,"page":int(page)})

    def season(self, show, number, page=1):
        with self.io:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}",show) or not 0 <= int(number) <= 10000:
                raise Error(N_("Sezonul ales nu este valid."))
            params={"include":"default","decorators":"viewingHistory,badges,isFavorite,contentAction", "pf[show.id]":show,"pf[seasonNumber]":int(number),
                "page[items.size]":50,"page[items.number]":max(1,min(1000,int(page)))}
            return CatalogPage(rows(self._call("/cms/collections/generic-show-page-rail-episodes-tabbed-content?"+urlencode(params))[1]),
                {"kind":"season","show":show,"number":int(number),"page":int(page)})

    def edit(self, video):
        with self.io:
            self._linked()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", video):
                raise Error(N_("Filmul ales nu este valid."))
            data = rows(self._call("/content/videos/%s/activeVideoForShow?include=edit" % video)[1])
            return data[0]["edit"]["id"]

    def play(self, edit):
        with self.io:
            self._linked()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", edit):
                raise Error(N_("Filmul ales nu este valid."))
            generation = self.generation
            payload = {"appBundle":"com.wbd.stream", "applicationSessionId":self.device,
                "playbackSessionId":str(uuid.uuid4()), "editId":edit, "firstPlay":False, "gdpr":False,
                "consumptionType":"streaming", "userPreferences":{},
                "capabilities":{"codecs":{"audio":{"decoders":[{"codec":"aac","profiles":["lc","he"]}]},
                    "video":{"decoders":[{"codec":"h264","profiles":["baseline","main","high"],"maxLevel":"4.1"}]}},
                    "contentProtection":{"contentDecryptionModules":[{"drmKeySystem":"widevine","maxSecurityLevel":"L3"}]},
                    "manifests":{"formats":{"dash":{}}}},
                "deviceInfo":{"player":{"mediaEngine":{"name":"GStreamer","version":"1"},
                    "playerView":{"width":1024,"height":576},"sdk":{"name":"HD Satelit","version":"0.8"}}}}
            _, data = self._call("/playback-orchestrator/any/playback-orchestrator/v1/playbackInfo", payload)
            manifest = address(data["manifest"]["url"])
            license_url = address(data["drm"]["schemes"]["widevine"]["licenseUrl"])
            def license_request(kind, challenge):
                with self.lock:
                    if generation != self.generation or not self.data.get("token"):
                        raise Error(N_("Contul a fost deconectat."))
                # The signed license URL supplies its own authority. Never pass
                # the account Bearer token to a CDN or license origin.
                status, raw = self.http.request("POST",license_url,{"Content-Type":"application/octet-stream"},challenge)
                if status != 200:
                    raise Error(N_("Serviciul a refuzat licența (HTTP %d).") % status)
                return raw
            bridge = Bridge(manifest,license_request,max_height=579,manifest_filter=filter_manifest)
            bridge.resume_position = self.resume(edit)
            bridge.report_progress = lambda position, duration, ended=False: self.progress(edit, position, duration, generation, ended)
            with self.lock:
                if generation != self.generation:
                    bridge.close()
                    raise Error(N_("Contul a fost deconectat."))
                # One film at a time; discarded bridges must release references.
                for old in self.playbacks:
                    old.close()
                self.playbacks = [bridge]
            return bridge


_client = None
_client_lock = threading.Lock()


def client():
    global _client
    with _client_lock:
        if _client is None:
            _client = Client()
        return _client
