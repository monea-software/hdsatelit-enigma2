# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""Our own trials on the television of the house (Developer Mode): install, start, close, keys, captures, a look inside a trial build.
Environment: LGTV_IP, LGTV_TOOLS (folder of lgtv.py), LGTV_LOCK and LGTV_WHO (who may use the television now).
  tv.py install FILE.ipk ID | list | launch ID | close ID | keys NAME [NAME ...] | press NAME[:long] [+SECONDS ...] | snap OUT.jpg | front | log [e2] | eval 'JS' or @FILE | ssh 'CMD'"""
import asyncio
import hashlib
import json
import os
import pathlib
import queue
import shlex
import ssl
import subprocess as sp
import sys
import threading
import urllib.request

if os.environ.get("LGTV_TOOLS"):
    sys.path.insert(0, os.environ["LGTV_TOOLS"])        # lgtv.py: the pairing with the remote control interface of the television
import lgtv  # noqa: E402

IP = os.environ["LGTV_IP"]
APP = os.environ.get("HDS_APP", "com.hdsatelit.e2/")
LOCK = os.environ.get("LGTV_LOCK")        # the list that says who uses which device of the house; its last row about the television must be ours
WHO = os.environ.get("LGTV_WHO", "")
SSH = ["ssh", "-F", str(pathlib.Path.home() / ".config/lgtv/ssh_config"), "-o", "HostName=" + IP, "lgtv"]


def guard():
    if not LOCK:
        return
    rows = [s for s in pathlib.Path(LOCK).read_text(encoding="utf-8-sig").splitlines() if "." + IP.split(".")[-1] in s and s.strip()]
    if not rows or not rows[-1].startswith("ocupat " + WHO):
        raise SystemExit("the television is not ours: " + (rows[-1] if rows else "-"))


def ssh(cmd, stdin=None, timeout=140):
    return sp.run(SSH + [cmd], stdin=stdin or sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout).stdout.decode(errors="replace").strip()


def luna(uri, params, install=False, wait=20):
    """luna-send-pub ends when its input closes, so it is kept open until the answer comes"""
    p = sp.Popen(SSH + ["luna-send-pub -i luna://com.webos." + uri + " " + shlex.quote(json.dumps(params, separators=(",", ":")))], stdin=sp.PIPE, stdout=sp.PIPE)
    q = queue.Queue()

    def read():
        for l in p.stdout:
            if l.startswith(b"{"):
                q.put(json.loads(l))
        q.put(None)
    threading.Thread(target=read, daemon=True).start()
    try:
        while True:
            d = q.get(timeout=900 if install else wait)
            if d is None:
                raise SystemExit("no answer")
            if not install:
                return d
            state = d.get("details", {}).get("state") or d.get("status")
            print("install", state, d.get("errorCode") or d.get("details", {}).get("errorCode") or "", d.get("details", {}).get("reason") or "", flush=True)
            if state == "installed":
                return d
            if "fail" in json.dumps(d).lower() or d.get("returnValue") is False:
                raise SystemExit(json.dumps(d))
    finally:
        p.terminate()


def install(file, app):
    f = pathlib.Path(file)
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    dest = "/media/developer/temp/lgw2812a.ipk"
    try:
        with f.open("rb") as h:
            ssh("cat > " + dest, h, 900)
        assert ssh("sha256sum " + dest).split()[0] == sha, "transfer"
        luna("appInstallService/dev/install", {"id": app, "ipkUrl": dest, "subscribe": True}, True)
    finally:
        ssh("rm -f " + dest)


async def remote(cmd, args):
    for _i in range(4):  # the television answers late now and then
        try:
            c = await lgtv.client()
            break
        except (TimeoutError, OSError):
            await asyncio.sleep(1)
    try:
        if cmd == "launch":
            print(await c.request("system.launcher/launch", {"id": args[0], **({"params": json.loads(args[1])} if args[1:] else {})}))
        elif cmd == "front":
            print(await c.get_current_app())
        elif cmd == "keys":
            for k in args:
                if k.startswith("+"):
                    await asyncio.sleep(float(k[1:]))
                else:
                    await c.button(k)
                    await asyncio.sleep(.35)
        elif cmd == "snap":
            r = await c.request("tv/executeOneShot")
            with urllib.request.urlopen(r["imageUri"], context=ssl._create_unverified_context(), timeout=15) as f:
                pathlib.Path(args[0]).write_bytes(f.read())
    finally:
        await c.disconnect()


async def inspect(code, app, wait):
    """JavaScript in the page through the inspector of the Developer Mode of the television (port 9998), with its answer"""
    import aiohttp
    async with aiohttp.ClientSession() as s:
        async with s.get("http://%s:9998/json" % IP) as r:
            pages = [p for p in await r.json(content_type=None) if app in p["url"]]
        if not pages:
            raise SystemExit("the page of %s is not open" % app)
        async with s.ws_connect(pages[0]["webSocketDebuggerUrl"], max_msg_size=0) as ws:
            await ws.send_json({"id": 1, "method": "Runtime.evaluate", "params": {"expression": code, "awaitPromise": True, "returnByValue": True}})
            async with asyncio.timeout(wait):
                async for m in ws:
                    d = json.loads(m.data)
                    if d.get("id") == 1:
                        r = d.get("result", {})
                        return r.get("result", {}).get("value", r)


if __name__ == "__main__":
    guard()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "install":
        install(*a)
    elif cmd == "close":
        print(luna("applicationManager/dev/closeByAppId", {"id": a[0]}))
    elif cmd == "list":
        print("\n".join("%s %s" % (x.get("id"), x.get("version")) for x in luna("applicationManager/dev/listApps", {}).get("apps", [])))
    elif cmd == "ssh":
        print(ssh(a[0]))
    elif cmd == "log":
        print(ssh("tail -n %s /tmp/com.hdsatelit.%s.service.log" % (a[1] if a[1:] else "40", a[0] if a else "e2")))
    elif cmd == "eval":
        print(asyncio.run(inspect(pathlib.Path(a[0][1:]).read_text(encoding="utf-8") if a[0].startswith("@") else a[0], APP, 170)))
    elif cmd == "press":
        # keys given to our page only, never to a window of the television
        names = {"UP": 38, "DOWN": 40, "LEFT": 37, "RIGHT": 39, "OK": 13, "BACK": 461, "RED": 403, "GREEN": 404, "YELLOW": 405, "BLUE": 406, "CHUP": 33, "CHDOWN": 34, "MENU": 18, "INFO": 457, "PLAY": 415, "PAUSE": 19, "STOP": 413, "FF": 417, "REW": 412}
        code = "(async()=>{const w=t=>new Promise(r=>setTimeout(r,t));"
        for k in a:
            if k.startswith("+"):
                code += "await w(%d);" % (float(k[1:]) * 1000)
                continue
            n, long_ = k.split(":")[0], ":" in k
            c = names.get(n) or 48 + int(n)
            code += "dispatchEvent(new KeyboardEvent('keydown',{keyCode:%d}));" % c
            code += "for(let i=0;i<9;i++){await w(110);if(i>3)dispatchEvent(new KeyboardEvent('keydown',{keyCode:%d,repeat:true}));}" % c if long_ else "await w(40);"
            code += "dispatchEvent(new KeyboardEvent('keyup',{keyCode:%d}));await w(300);" % c
        print(asyncio.run(inspect(code + "return JSON.stringify([E2.measure.slice(-8).map(Math.round),E2.stats.last])})()", APP, 170)))
    else:
        asyncio.run(remote(cmd, a))
