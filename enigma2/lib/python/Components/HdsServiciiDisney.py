# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Native Disney service using public SDK contracts and a local account.

The public web application configuration is read from the service itself.
Device metadata identifies this Linux receiver; no other device is emulated.
"""
import platform
import re
import threading
import time
from urllib.parse import quote, urlencode, urlsplit
from Components.HdsServiciiCont import Account, Http, document
from Components.HdsServiciiRedare import Bridge, Error, address
from Components import HdsServiciiHls

PAGE = "https://www.disneyplus.com/identity/login"
CONFIG = "https://client-sdk-configs.bamgrid.com/bam-sdk/v7.0/disney-svod-3d9324fc/browser/v35.6/linux/chrome/prod.json"
REGISTER = "mutation HdsRegister($device: RegisterDeviceInput!) { registerDevice(registerDevice: $device) { grant { grantType assertion } } }"
REFRESH = "mutation HdsRenew($session: RefreshTokenInput!) { refreshToken(refreshToken: $session) { activeSession { sessionId } } }"
OTP = "mutation HdsEmail($email: RequestOtpInput!) { requestOtp(requestOtp: $email) { accepted } }"
VERIFY = "mutation HdsCode($code: AuthenticateWithOtpInput!) { authenticateWithOtp(authenticateWithOtp: $code) { actionGrant } }"
LOGIN = "mutation HdsLogin($grant: LoginWithActionGrantInput!) { loginWithActionGrant(login: $grant) { account { id } } }"
PROFILES = "query HdsProfiles { me { account { id profiles { id name } } } }"
PROFILE = "mutation HdsProfile($profile: SwitchProfileInput!) { switchProfile(switchProfile: $profile) { account { activeProfile { id name } } } }"
# The service answers "invalid-request" for any version not written vN.N and
# refuses every version to an anonymous device ("explore-not-supported"), so
# the version of a member is found once, in this order, and then kept.
EXPLORE_VERSIONS = ("v1.13", "v1.9", "v1.4")


def N_(text):
    return text


def endpoint(url):
    address(url)
    host = urlsplit(url).hostname
    if not (host == "bamgrid.com" or host.endswith(".bamgrid.com")):
        raise Error(N_("Adresa serviciului nu este validă."))
    return url


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,250}", value):
        raise Error(N_("Catalogul ales nu este valid."))
    return value


def caption(value, limit=250):
    if isinstance(value, str):
        return "".join(c for c in value if c >= " " or c == "\n")[:limit]
    if isinstance(value, dict):
        for key in ("content", "title", "name", "default", "full", "program", "series", "set"):
            found = caption(value.get(key), limit)
            if found:
                return found
    return ""


def catalog_rows(value):
    """Project content cards only; artwork URLs and account data stay private."""
    from collections import deque
    pending, seen, identities, output = deque([value]), set(), set(), []
    while pending and len(seen) < 20000 and len(output) < 500:
        node = pending.popleft()
        if not isinstance(node, dict) or id(node) in seen:
            continue
        seen.add(id(node))
        visuals = node.get("visuals") or {}
        title = caption(visuals.get("title") or node.get("title") or node.get("text") or node.get("name"))
        actions = node.get("actions") or []
        if isinstance(actions, dict):
            actions = list(actions.values())
        target = None
        for action in actions:
            if not isinstance(action, dict):
                continue
            for key, kind in (("resourceId", "res"), ("availId", "avail"), ("pageId", "page"), ("setId", "set"), ("seasonId", "season")):
                if isinstance(action.get(key), str):
                    target = (kind, identifier(action[key]))
                    break
            if target:
                break
        if title and target:
            kind, id_ = target
            key = kind + ":" + id_
            if key not in identities:
                identities.add(key)
                row = {"type":"video" if kind in ("res", "avail") else "collection", "id":key, "name":title,
                    "description":caption(visuals.get("description") or node.get("description"), 2000)}
                if row["type"] == "video":
                    row["edit"] = {"id":key}
                output.append(row)
            continue
        for key, child in node.items():
            if key in ("artwork", "images", "background", "account", "identity", "token"):
                continue
            if isinstance(child, list):
                pending.extend(x for x in child if isinstance(x, dict))
            elif isinstance(child, dict):
                pending.append(child)
    return output


def media_url(data):
    """The film address of a playback answer, by priority; HLS or DASH only."""
    stream = data.get("stream") if isinstance(data, dict) else None
    sources = stream.get("sources") if isinstance(stream, dict) else None
    if isinstance(sources, dict):
        sources = [sources]
    found = []
    for position, row in enumerate(sources if isinstance(sources, list) else []):
        if not isinstance(row, dict):
            continue
        for entry in (row.get("complete"), row):
            for item in (entry if isinstance(entry, list) else [entry]):
                if isinstance(item, dict) and isinstance(item.get("url"), str):
                    path = urlsplit(item["url"]).path
                    if path.endswith(".m3u8") or path.endswith(".mpd"):
                        priority = row.get("priority") if isinstance(row.get("priority"), int) else position
                        found.append((priority, position, item["url"]))
    for _priority, _position, url in sorted(found):
        try:
            return address(url)
        except Error:
            continue
    return None


class Client:
    service, title, auth = "disney", "Disney+", "email"

    def __init__(self, path="/etc/enigma2/hds-streaming-disney.json", http=None, clock=time.time):
        self.account, self.http, self.clock = Account(path), http or Http(), clock
        self.io, self.lock = threading.RLock(), threading.RLock()
        self.generation = 0
        self.options, self.config = None, None
        # UNI0212A (REV0212A D1, PRL1): jetoanele se salveaza ca access_token / refresh_token, chei pe care masca asistentei
        # le recunoaste; un cont salvat inainte cu "access" / "refresh" se citeste mai departe si trece pe cheile noi la
        # urmatoarea salvare
        self.access = self.account.data.get("access_token") or self.account.data.get("access", "")
        self.refresh = self.account.data.get("refresh_token") or self.account.data.get("refresh", "")
        self.until = self.account.data.get("until", 0)
        self.member = bool(self.account.data.get("member"))
        self.identity = self.account.data.get("identity", "")
        self.context = self.account.data.get("context", {})
        self.stage, self.email, self.pending_until = "", "", 0
        self.bridges = []
        self.explore_version = ""

    def state(self):
        pending = self.stage == "otp" and self.pending_until > self.clock()
        return {"service":self.service,"linked":self.member,"auth_stage":self.stage if self.pending_until > self.clock() else "",
            "pending":pending,"code":"","url":"","seconds":max(0,int(self.pending_until-self.clock())),"poll_after":5}

    def _headers(self, token=None, content="application/json", accept=None):
        headers = {"User-Agent":"HD Satelit native/0.8", "Accept":accept or content, "Content-Type":content,
            "X-BAMSDK-Platform-Id":"linux", "X-BAMSDK-Platform":"linux/linux/tv", "X-BAMSDK-Version":"35.6",
            "X-BAMSDK-Client-ID":(self.options or {}).get("clientId", "disney-svod-3d9324fc"),
            "X-Application-Version":"0.8.0", "X-DSS-Edge-Accept":"vnd.dss.edge+json; version=2"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if self.identity:
            headers["X-BAMTech-Identity-Id"] = self.identity
        return headers

    def _raw(self, method, url, body=None, token=None, content="application/json", limit=4*1024*1024, accept=None):
        generation = self.generation
        status, raw, headers = self.http.request(method, address(url), self._headers(token,content,accept), body, limit=limit)
        if generation != self.generation:
            raise Error(N_("Contul a fost deconectat."))
        if status not in (200, 201, 202, 204):
            raise Error(N_("Serviciul a refuzat cererea (HTTP %d).") % status)
        return raw, headers

    def _setup(self):
        if self.options is None:
            raw, _headers = self._raw("GET", PAGE, limit=16*1024*1024)
            text = raw.decode("utf-8")
            match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', text, re.S)
            if not match:
                raise Error(N_("Serviciul nu a trimis configurația aplicației."))
            options = document(match[1])["props"]["pageProps"]["commerceAppConfig"]["feature-configuration"]["sdk"]
            if not isinstance(options.get("clientApiKey"), str) or not 1 <= len(options["clientApiKey"]) <= 32768:
                raise Error(N_("Serviciul nu a trimis configurația aplicației."))
            self.options = options
        if self.config is None:
            self.config = document(self._raw("GET", CONFIG)[0])

    def _url(self, service, name, **values):
        self._setup()
        template = self.config["services"][service]["client"]["endpoints"][name]["href"]
        return endpoint(template.format(**{k:quote(str(v),safe="") for k,v in values.items()}))

    def _graph(self, query, variables, operation="query", app=False):
        self._setup()
        import json
        raw, headers = self._raw("POST", self._url("orchestration", operation),
            json.dumps({"query":query,"variables":variables}).encode(),
            token=self.options["clientApiKey"] if app else self.access)
        data = document(raw)
        if data.get("errors"):
            raise Error(N_("Serviciul nu a acceptat această operație. Verifică datele și încearcă din nou."))
        return data, headers

    def _tokens(self, sdk, generation, member=None):
        token = sdk["token"]
        access, refresh, seconds = token["accessToken"], token["refreshToken"], int(token["expiresIn"])
        if not all(isinstance(v,str) and 1 <= len(v) <= 32768 for v in (access,refresh)) or not 1 <= seconds <= 366*86400:
            raise Error(N_("Serviciul nu a confirmat conectarea contului."))
        with self.lock:
            if generation != self.generation:
                raise Error(N_("Contul a fost deconectat."))
            self.access, self.refresh, self.until = access, refresh, self.clock()+seconds-min(30,seconds/10)
            identity = (sdk.get("session") or {}).get("identity") or {}
            self.identity = identity.get("id") or identity.get("identityId") or self.identity
            session = sdk.get("session") or {}
            if session:
                location = session.get("portabilityLocation") or session.get("location") or {}
                profile = session.get("profile") or {}
                attributes = profile.get("attributes") or {}
                self.context = {"region":location.get("countryCode", ""),
                    "impliedMaturityRating":(session.get("preferredMaturityRating") or {}).get("impliedMaturityRating", 0 if (self.member if member is None else member) else 1850),
                    "kidsModeEnabled":"true" if attributes.get("kidsModeEnabled") else "false",
                    "appLanguage":(attributes.get("languagePreferences") or {}).get("appLanguage", "en-US"),"partner":"disney"}
            if member is not None:
                self.member = member
            if self.member:
                self.account.save({"access_token":access,"refresh_token":refresh,"until":self.until,"member":True,"identity":self.identity,"context":self.context})

    def _ensure(self, member=False):
        self._setup()
        generation = self.generation
        if not self.access:
            device = {"applicationRuntime":"linux","deviceFamily":"linux","deviceProfile":"tv","devicePlatformId":"linux",
                "deviceLanguage":"en","attributes":{"manufacturer":"HD Satelit","model":"Enigma2", "operatingSystem":"Linux",
                    "operatingSystemVersion":platform.release()[:100]}}
            data, _headers = self._graph(REGISTER,{"device":device},"registerDevice",app=True)
            self._tokens(data["extensions"]["sdk"],generation)
        elif self.until <= self.clock():
            data, _headers = self._graph(REFRESH,{"session":{"refreshToken":self.refresh}},"refreshToken",app=True)
            self._tokens(data["extensions"]["sdk"],generation)
        if member and not self.member:
            raise Error(N_("Conectează contul pentru a continua."))

    def start(self):
        with self.io:
            self._ensure()
            with self.lock:
                if not self.member:
                    self.stage, self.pending_until = "email", self.clock()+600
            return self.state()

    def send_email(self, value):
        if not isinstance(value,str) or not re.fullmatch(r"[^\s@\x00-\x1f]{1,128}@[^\s@\x00-\x1f]{1,125}\.[^\s@\x00-\x1f]{1,63}",value):
            raise Error(N_("Scrie adresa de e-mail a contului."))
        with self.io:
            self._ensure()
            generation = self.generation
            data, _headers = self._graph(OTP,{"email":{"email":value,"reason":"Login"}})
            if data.get("data",{}).get("requestOtp",{}).get("accepted") is not True:
                raise Error(N_("Serviciul nu a confirmat trimiterea codului."))
            with self.lock:
                if generation != self.generation:
                    raise Error(N_("Contul a fost deconectat."))
                self.email, self.stage, self.pending_until = value, "otp", self.clock()+600
            return self.state()

    def submit_otp(self, code):
        if not isinstance(code,str) or not re.fullmatch(r"[0-9]{6}",code):
            raise Error(N_("Scrie codul de șase cifre primit prin e-mail."))
        with self.io:
            if self.stage != "otp" or not self.email or self.pending_until <= self.clock():
                raise Error(N_("Codul a expirat. Cere un cod nou."))
            generation = self.generation
            self._ensure()
            data, _headers = self._graph(VERIFY,{"code":{"email":self.email,"passcode":code}})
            grant = data["data"]["authenticateWithOtp"]["actionGrant"]
            data, _headers = self._graph(LOGIN,{"grant":{"actionGrant":grant}})
            self._tokens(data["extensions"]["sdk"],generation,member=True)
            with self.lock:
                self.email, self.stage, self.pending_until = "", "", 0
            return self.state()

    def poll(self):
        return self.state()

    def profiles(self):
        with self.io:
            self._ensure(member=True)
            data, _headers = self._graph(PROFILES,{})
            return [dict(row,type="profile") for row in data["data"]["me"]["account"]["profiles"]]

    def profile(self, id_, pin=None):
        if not isinstance(id_,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}",id_):
            raise Error(N_("Profilul ales nu este valid."))
        with self.io:
            self._ensure(member=True)
            generation = self.generation
            value = {"profileId":id_}
            if pin:
                value["entryPin"] = pin
            data, _headers = self._graph(PROFILE,{"profile":value})
            self._tokens(data["extensions"]["sdk"],generation)

    def _explore(self, operation, values, params):
        """GET one explore operation; returns the JSON document."""
        versions = (self.explore_version,) if self.explore_version else EXPLORE_VERSIONS
        for version in versions:
            generation = self.generation
            url = self._url("explore", operation, version=version, **values) + ("?" + urlencode(params) if params else "")
            status, raw, _headers = self.http.request("GET", address(url), self._headers(self.access), None, limit=8*1024*1024)
            if generation != self.generation:
                raise Error(N_("Contul a fost deconectat."))
            if status == 200:
                self.explore_version = version
                return document(raw)
            try:
                codes = [row.get("code") for row in document(raw).get("errors", []) if isinstance(row, dict)]
            except Error:
                codes = []
            if status == 401:
                raise Error(N_("Conectarea contului a expirat. Conectează-l din nou."))
            if not (status in (400, 404) and set(codes) & {"invalid-request", "explore-not-supported"}):
                raise Error(N_("Serviciul a refuzat cererea (HTTP %d).") % status)
        raise Error(N_("Serviciul nu arată catalogul pentru acest cont. Verifică abonamentul și profilul ales."))

    def catalog(self, kind="home", id_="", query="", page=1):
        with self.io:
            self._ensure(member=True)
            # Only the parameters the official client sends with explore.
            params = {"limit":50}
            if kind in ("home", "my-stuff"):
                operation, values = "getPage", {"pageId":"home" if kind == "home" else "watchlist"}
                params["enhancedContainersLimit"] = 15
            elif kind == "search":
                if not isinstance(query,str) or not 1 <= len(query) <= 200:
                    raise Error(N_("Scrie ce vrei să cauți."))
                operation, values, params = "search", {}, {"query":query}
            elif kind == "collection":
                prefix, _, value = identifier(id_).partition(":")
                operation, variable = {"page":("getPage","pageId"),"set":("getSet","setId"),"season":("getSeason","seasonId")}.get(prefix,(None,None))
                if operation is None:
                    raise Error(N_("Catalogul ales nu este valid."))
                values = {variable:identifier(value)}
                if prefix != "page":
                    params["offset"] = (max(1, min(1000, int(page))) - 1) * 50
            else:
                raise Error(N_("Catalogul ales nu este valid."))
            return catalog_rows(self._explore(operation, values, params))

    def play(self, edit):
        with self.io:
            self._ensure(member=True)
            generation = self.generation
            kind, _, value = identifier(edit).partition(":")
            if kind == "avail":
                experience = self._explore("getPlayerExperience", {"availId":identifier(value)}, {})["data"]["playerExperience"]
                value = experience["playback"]["resourceId"]
            elif kind != "res":
                raise Error(N_("Filmul ales nu este valid."))
            import json
            payload = {"playbackId":identifier(value),"playback":{"attributes":{"protocol":"HTTPS","frameRates":[60],
                "codecs":{"video":["h264"],"supportsMultiCodecMaster":False},"resolution":{"max":["1280x720"]},
                "playbackInitializationContext":"ONLINE","assetInsertionStrategy":"SGAI"}}}
            raw, _headers = self._raw("POST",self._url("media","mediaPayload",scenario="ctr-regular"),json.dumps(payload).encode(),token=self.access,
                accept="application/vnd.media-service+json")
            data = document(raw)
            url = media_url(data)
            if url is None:
                raise Error(N_("Redarea acestui format nu este încă pregătită pe receptor."))
            license_url = self._url("drm","widevineLicense")
            def license_request(kind, challenge):
                with self.io:
                    if generation != self.generation:
                        raise Error(N_("Contul a fost deconectat."))
                    self._ensure(member=True)
                    return self._raw("POST",license_url,challenge,token=self.access,content="application/octet-stream",limit=1024*1024)[0]
            if urlsplit(url).path.endswith(".m3u8"):
                language = str(self.context.get("appLanguage", ""))
                bridge = Bridge(url, license_request, max_height=720,
                    manifest_loader=lambda transport: HdsServiciiHls.manifest(transport, url, 720, language))
            else:
                bridge = Bridge(url, license_request, max_height=720)
            with self.lock:
                if generation != self.generation:
                    bridge.close()
                    raise Error(N_("Contul a fost deconectat."))
                for old in self.bridges:
                    old.close()
                self.bridges = [bridge]
            return bridge

    def disconnect(self):
        with self.lock:
            self.generation += 1
            self.access, self.refresh, self.until, self.member = "", "", 0, False
            self.identity = ""
            self.context = {}
            self.stage, self.email, self.pending_until = "", "", 0
            for bridge in self.bridges:
                bridge.close()
            self.bridges.clear()
            self.account.clear()


_client = None
_client_lock = threading.Lock()


def client():
    global _client
    with _client_lock:
        if _client is None:
            _client = Client()
        return _client
