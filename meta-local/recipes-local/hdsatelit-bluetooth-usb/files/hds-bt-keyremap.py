#!/usr/bin/python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: MIT
"""Reconectare HoG si remap Jio proprii HDS. Fara acces la baza de chei BlueZ."""
import errno
import os
import re
import signal
import stat
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

ADDRESS = r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}"
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
MAP = {0xC0041: 352, 0x70041: 358, 0x70045: 398,
       0x70044: 399, 0x70043: 400, 0x70042: 401}
POLL = 0.25
LIMIT = 58
COOLDOWN = 25


def is_jio(info, alias=""):
    # devices lists the user alias. Name may arrive later than the HID UUID,
    # and Modalias may be missing altogether after a reboot.
    return bool(re.search(r"^[ \t]*Name:[ \t]+JIO BLE\b", info, re.I | re.M)
                or "v057ap0062" in info.lower()
                or re.search(r"\bJIO BLE\b", alias, re.I))


def remap(path, ioctl=None):
    if ioctl is None:
        import fcntl
        ioctl = fcntl.ioctl
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        for scan, key in MAP.items():
            data = struct.pack("=II", scan, key)
            ioctl(fd, 0x40084504, data)
            check = bytearray(struct.pack("=II", scan, 0))
            ioctl(fd, 0x80084504, check, True)
            if struct.unpack("=II", check)[1] != key:
                raise OSError(errno.EIO, "keymap")
    finally:
        os.close(fd)


def inputs(text, dev="/dev/input", stat_fn=os.stat):
    """Numai evdev Bluetooth Jio, corelat cu adresa, nu primul event din lista."""
    result = {}
    for block in text.split("\n\n"):
        if not re.search(r"Bus=0005 Vendor=057[aA] Product=0062\b", block):
            continue
        address = re.search(r"^U: Uniq=(" + ADDRESS + r")\s*$", block, re.M)
        event = re.search(r"^H: Handlers=.*\b(event[0-9]+)\b", block, re.M)
        syspath = re.search(r"^S: Sysfs=(.+)$", block, re.M)
        if not (address and event and syspath):
            continue
        path = str(Path(dev) / event[1]).replace("\\", "/")
        try:
            info = stat_fn(path)
        except OSError:
            continue
        if stat.S_ISCHR(info.st_mode):
            result[address[1].upper()] = (path, (syspath[1], info.st_rdev, info.st_ino))
    return result


def external_client(own=0, proc="/proc"):
    # Meniul TV/web porneste bluetoothctl pentru cautare/asociere. Cedam si
    # clientilor lansati manual, fara a deveni agentul implicit al sistemului.
    for path in Path(proc).glob("[0-9]*/cmdline"):
        if path.parent.name == str(own):
            continue
        try:
            args = path.read_bytes().split(b"\0")
            if args and os.path.basename(os.fsdecode(args[0])) == "bluetoothctl":
                return True
        except OSError:
            pass
    return False


class Client:
    """Un singur client cu scan LE si agent propriu, iesirea consumata continuu."""
    def __init__(self):
        env = dict(os.environ, LC_ALL="C", LANG="C", XDG_CACHE_HOME="/run/hds-btreconnect")
        self.process = subprocess.Popen(["bluetoothctl", "--agent", "NoInputNoOutput"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, text=True, bufsize=1)
        self.lines = []
        self.lock = threading.Lock()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        self.send("scan le")

    @property
    def pid(self):
        return self.process.pid

    def _read(self):
        try:
            for line in self.process.stdout:
                with self.lock:
                    # RSSI poate fi frecvent; memoria ramane marginita.
                    self.lines.append(ANSI.sub("", line).strip())
                    del self.lines[:-512]
        except (OSError, ValueError):
            pass

    def drain(self):
        with self.lock:
            lines, self.lines = self.lines, []
        return lines

    def send(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()

    def close(self):
        # Inchiderea clientului elibereaza doar scanarea/agentul sau.
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.reader.join(timeout=1)
        self.process.stdin.close()
        self.process.stdout.close()


class System:
    def __init__(self, runtime="/run/hds-btreconnect"):
        self.client = None
        self.runtime = Path(runtime)
        self.radio_lock = None
        self.watches = {}
        self.pending_file = Path("/var/lib/hdsatelit/btreconnect-pending")

    def omitted(self):
        directory = Path("/var/lib/hdsatelit/btreconnect-omise")
        try:
            return {":".join(p.name.upper()[i:i+2] for i in range(0, 12, 2))
                    for p in directory.iterdir() if re.fullmatch(r"[0-9A-Fa-f]{12}", p.name)}
        except FileNotFoundError:
            return set()

    def saved(self):
        try:
            return {line.upper() for line in self.pending_file.read_text(encoding="ascii").splitlines()
                    if re.fullmatch(ADDRESS, line)}
        except (OSError, UnicodeError):
            return set()

    def remember(self, address, enabled=True):
        saved = self.saved()
        if (address in saved) == enabled:
            return
        if enabled:
            saved.add(address)
        else:
            saved.discard(address)
        self.pending_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = self.pending_file.with_suffix(".nou")
        temporary.write_text("".join(value + "\n" for value in sorted(saved)), encoding="ascii")
        os.chmod(temporary, 0o600)
        temporary.replace(self.pending_file)

    def manual(self):
        # Fisierul ramane pe disc; numai lacatul tinut indica un meniu activ.
        menu = singleton(str(self.runtime / "meniu.lock"))
        if menu is None:
            return True
        os.close(menu)
        return external_client(self.client.pid if self.client else 0)

    def scan(self, enabled):
        if not enabled:
            try:
                if self.client:
                    self.client.close()
            finally:
                self.client = None
                if self.radio_lock is not None:
                    os.close(self.radio_lock)
                    self.radio_lock = None
        elif enabled and (not self.client or self.client.process.poll() is not None):
            self.scan(False)
            self.radio_lock = singleton(str(self.runtime / "radio.lock"))
            if self.radio_lock is None:
                return
            try:
                # Cererea meniului poate sosi intre manual() si luarea radioului.
                if self.manual():
                    self.scan(False)
                    return
                self.client = Client()
            except BaseException:
                self.scan(False)
                raise

    def events(self):
        return self.client.drain() if self.client else []

    def command(self, command, address):
        if not re.fullmatch(ADDRESS, address):
            raise ValueError("address")
        if self.manual() or self.client is None:
            return False
        self.client.send(command + " " + address)
        return True

    def query(self, *args):
        try:
            p = subprocess.run(["bluetoothctl", "--timeout", "1", *args],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=2,
                env=dict(os.environ, LC_ALL="C", LANG="C"))
            return ANSI.sub("", p.stdout.decode("utf-8", "replace")) if p.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def devices(self):
        return re.findall(r"^Device (" + ADDRESS + r") (.+)$", self.query("devices"), re.M)

    def info(self, address):
        return self.query("info", address)

    def evdev(self):
        try:
            return inputs(Path("/proc/bus/input/devices").read_text())
        except OSError:
            return {}

    def remap(self, path):
        remap(path)

    def watch(self, address, path, now):
        self.unwatch(address)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            self.watches[address] = (fd, now + 30)
        except OSError:
            pass

    def unwatch(self, address):
        item = self.watches.pop(address, None)
        if item:
            os.close(item[0])

    def keys(self, now):
        pressed = []
        event = struct.Struct("@llHHi")
        for address, (fd, deadline) in list(self.watches.items()):
            try:
                data = os.read(fd, event.size * 32)
                for offset in range(0, len(data) - event.size + 1, event.size):
                    _, _, kind, _, value = event.unpack_from(data, offset)
                    if kind == 1 and value == 1:
                        pressed.append(address)
                        break
                if not data or address in pressed or now >= deadline:
                    self.unwatch(address)
            except BlockingIOError:
                if now >= deadline:
                    self.unwatch(address)
            except OSError:
                self.unwatch(address)
        return pressed

    def close(self):
        self.scan(False)
        for address in list(self.watches):
            self.unwatch(address)


class Recovery:
    def __init__(self, io, clock=time.monotonic, log=None):
        self.io, self.clock = io, clock
        self.log = log or (lambda *args: None)
        self.targets = {address: {"jio": True, "removed": True, "start": self.clock(),
            "phase": "idle", "cooldown": 0} for address in io.saved()}
        self.mapped = {}
        self.refresh = 0

    def note(self, address, phase, **values):
        now = self.clock()
        state = self.targets.get(address, {})
        self.log(address, phase, now, max(0, now - state.get("start", now)), values)

    def discover(self):
        for address, name in self.io.devices():
            address = address.upper()
            if address in self.targets:
                continue
            info = self.io.info(address)
            if "Paired: yes" in info and "00001812-" in info.lower():
                self.targets[address] = {"jio": is_jio(info, name),
                    "start": self.clock(), "phase": "idle", "cooldown": 0}

    def step(self):
        now = self.clock()
        omitted = getattr(self.io, "omitted", lambda: set())()
        for address in omitted:
            self.targets.pop(address, None)
            self.mapped.pop(address, None)
            self.io.remember(address, False)
        if self.io.manual():
            self.io.scan(False)
            # The menu holds the radio lock throughout pairing. Rediscover new
            # devices on the first free poll, even if discovery just ran.
            self.refresh = 0
            for address, state in self.targets.items():
                if state["phase"] not in ("idle", "manual"):
                    self.note(address, "meniu")
                state.update(phase="manual", connected=False, link_at=None, drop_at=None, adv=0)
                state.pop("last_adv", None)
                state.pop("resolved", None)
            return
        self.io.scan(True)
        if now >= self.refresh:
            self.discover()
            self.refresh = now + 5
        for line in self.io.events():
            match = re.search(r"\[(?:NEW|CHG)\] Device (" + ADDRESS + r") (.+)", line)
            if not match:
                continue
            address, change = match[1].upper(), match[2]
            state = self.targets.get(address)
            if state is None:
                continue
            if "RSSI:" in change or "ManufacturerData" in change or "[NEW]" in line:
                state["last_adv"] = now
                if not state.get("adv"):
                    state["adv"] = now
                    self.note(address, "ADV")
            if change == "Connected: yes":
                state.update(link_at=now, drop_at=None)
            elif change in ("Connected: no", "Paired: no"):
                # A whole failed connection can fit between polls. BlueZ may
                # report both edges without any RSSI change on a known device.
                if change == "Paired: no":
                    state.update(link_at=None, drop_at=None)
                elif state.get("link_at") is not None and now - state["link_at"] <= 10:
                    state["drop_at"] = now
                state.pop("resolved", None)
            elif change in ("ServicesResolved: yes", "ServicesResolved: no"):
                # Some bluetoothctl versions only print this in the CHG stream.
                state["resolved"] = change.endswith("yes")
                if state["resolved"]:
                    state.update(link_at=None, drop_at=None)
        evdev = self.io.evdev()
        for address, state in self.targets.items():
            if address in omitted:
                continue
            info = self.io.info(address)
            # A failed query is not evidence that the bond or link went away.
            paired_field = re.search(r"^\s*Paired: (yes|no)\s*$", info, re.M)
            connected_field = re.search(r"^\s*Connected: (yes|no)\s*$", info, re.M)
            if not paired_field or not connected_field:
                if state["phase"] not in ("idle", "manual") and now - state["start"] >= LIMIT:
                    self.expire(address, state, now)
                continue
            paired = paired_field[1] == "yes"
            connected = connected_field[1] == "yes"
            if not state["jio"] and is_jio(info):
                state["jio"] = True
            current = evdev.get(address)
            if not current or not connected:
                self.mapped.pop(address, None)
            if not connected:
                state.pop("resolved", None)
            elif "ServicesResolved:" in info:
                state["resolved"] = "ServicesResolved: yes" in info
            # At boot or after manual pairing the scan client may have missed
            # CHG. A matching live HID input can then prove readiness. Never
            # override an explicit negative, and require successful readback.
            inferred = "resolved" not in state and current is not None and paired and connected
            services = state.get("resolved", inferred)
            if state["phase"] == "manual":
                state.update(start=now, attempts=0)
            # Losing services before a normal disconnect is not a new link.
            if services or current or "ServicesResolved: yes" in info:
                state.update(link_at=None, drop_at=None)
            elif connected and not state.get("connected"):
                state.update(link_at=now, drop_at=None)
            state["connected"] = connected
            if paired and not state.get("paired"):
                self.note(address, "pair")
            state["paired"] = paired
            if not inferred:
                if services and not state.get("services"):
                    self.note(address, "servicii")
                state["services"] = services
            if current and not state.get("evdev"):
                self.note(address, "evdev")
            state["evdev"] = bool(current)
            if state["phase"] == "pairing" and paired:
                self.io.command("trust", address)
                if not connected:
                    self.io.command("connect", address)
                state["phase"] = "waiting"
            if paired and connected and services and (current or not state["jio"]):
                if current and self.mapped.get(address) != current[1]:
                    path, identity = current
                    try:
                        self.io.remap(path)
                    except OSError:
                        self.note(address, "remap_esec")
                        continue
                    self.mapped[address] = identity
                    if inferred:
                        self.note(address, "servicii", sursa="evdev")
                        state["services"] = True
                    self.note(address, "remap")
                    self.io.watch(address, path, now)
                self.io.remember(address, False)
                if state["phase"] != "idle":
                    self.note(address, "gata", incercari=state.get("attempts", 0))
                state.update(phase="idle", adv=0, removed=False)
                continue
            phase = state["phase"]
            if phase == "manual":
                # Wait for a live manual link, but resume a disconnected
                # remote after a search or pairing of another device.
                state["phase"] = "waiting" if paired and connected else "connect"
                if paired and not connected:
                    self.io.command("connect", address)
                continue
            if phase == "idle" and now >= state["cooldown"]:
                state.update(phase="connect", start=now, attempts=0, next_pair=now)
                self.note(address, "conectare")
                if not connected:
                    self.io.command("connect", address)
                continue
            if phase == "idle":
                continue
            if now - state["start"] >= LIMIT:
                self.expire(address, state, now)
                continue
            # Dupa pair reusit asteptam separat servicii si evdev, fara alta stergere.
            if phase in ("pairing", "waiting"):
                if paired:
                    continue
                if phase == "pairing" and now >= state["next_pair"] and state["attempts"] < 24:
                    if self.io.command("pair", address):
                        state["attempts"] += 1
                        state["next_pair"] = now + 2
                continue
            # Confirm removal before pairing. Never restart the Bluetooth daemon.
            if phase == "removing":
                if not paired:
                    state.update(phase="pairing", next_pair=now, attempts=0)
                continue
            if (state.get("removed") and not paired and state.get("last_adv") is not None
                    and now - state["last_adv"] <= 10):
                state.update(phase="pairing", next_pair=now, attempts=0)
                continue
            dropped = state.get("drop_at") is not None and now - state["drop_at"] <= 10
            advertised = state.get("last_adv") is not None and now - state["last_adv"] <= 10
            recent_link = state.get("link_at") is not None and now - state["link_at"] <= 10
            if (state["jio"] and paired and not connected and not services and not current
                    and (dropped or (recent_link and advertised and now - state["start"] >= 6))):
                # Persist only the address so a restart can resume our removal.
                self.io.remember(address)
                if self.io.command("remove", address):
                    if dropped:
                        # Time asleep before the key press is not pairing time.
                        state["start"] = now
                    self.note(address, "reasociere")
                    state.update(phase="removing", next_pair=now, attempts=0, removed=True,
                                 link_at=None, drop_at=None)
            elif now - state["start"] >= 6 and not connected and not state["jio"]:
                state.update(phase="idle", cooldown=now + COOLDOWN)
        for address in self.io.keys(now):
            self.note(address, "prima_tasta")

    def expire(self, address, state, now):
        self.note(address, "expirare", incercari=state.get("attempts", 0))
        state.update(phase="idle", cooldown=now + COOLDOWN, adv=0, link_at=None, drop_at=None)


def singleton(path):
    import fcntl
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def main():
    if len(sys.argv) == 2 and sys.argv[1] != "--reconnect":
        remap(sys.argv[1])
        return 0
    if sys.argv[1:] != ["--reconnect"]:
        return 2
    os.makedirs("/run/hds-btreconnect", mode=0o700, exist_ok=True)
    lock = singleton("/run/hds-btreconnect/lock")
    if lock is None:
        return 0
    pidfile = Path("/run/hds-btreconnect.pid")
    pidfile.write_text(str(os.getpid()) + "\n", encoding="ascii")
    io = System()
    running = True
    def stop(*unused):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    def log(address, phase, now, elapsed, values):
        with open("/tmp/hds-btreconnect.log", "a", encoding="utf-8") as f:
            f.write("%s mono=%.3f durata=%.3f faza=%s dispozitiv=%s %s\n" %
                (time.strftime("%Y-%m-%dT%H:%M:%S%z"), now, elapsed, phase, address,
                 " ".join("%s=%s" % item for item in sorted(values.items()))))
    recovery = Recovery(io, log=log)
    try:
        while running:
            try:
                recovery.step()
            except (OSError, subprocess.SubprocessError):
                io.scan(False)
                time.sleep(2)
            time.sleep(POLL)
    finally:
        io.close()
        pidfile.unlink(missing_ok=True)
        os.close(lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
