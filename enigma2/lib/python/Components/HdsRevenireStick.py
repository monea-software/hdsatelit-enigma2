# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""On-demand return support for USB root directories on NAND receivers."""

import os
from pathlib import Path
import re
import tempfile


# Keep the payload self-contained. The guest may use Python 2.7 and has no host modules.
PAYLOAD = r'''# -*- coding: utf-8 -*-
# HD Satelit USB return v1
# SPDX-License-Identifier: GPL-2.0-only
import os
import re
import subprocess
import tempfile
from Plugins.Plugin import PluginDescriptor

FLASH = @FLASH@
SLOT = @SLOT@


def tr(ro, en):
    try:
        from Components.Language import language
        lang = language.getLanguage()
    except Exception:
        lang = os.environ.get("LANG", "")
    return ro if lang.lower().startswith("ro") else en


def _device(lines):
    for line in lines:
        left, sep, right = line.partition(" - ")
        fields = left.split()
        if sep and len(fields) >= 5 and fields[4] == "/" and fields[3] == "/linuxrootfs" + SLOT:
            dev = right.split()
            if len(dev) >= 2 and dev[0] == "ext4" and re.match(r"^/dev/sd[a-d]2$", dev[1]):
                return dev[1][:-1] + "1"
    raise IOError("USB root not identified")


def _read(folder, name):
    with open(os.path.join(folder, name), "rb") as stream:
        return stream.read(4097)


def _replace(folder, data=None, expected=None):
    if _read(folder, "STARTUP_FLASH") != FLASH:
        raise IOError("Unexpected flash profile")
    old = _read(folder, "STARTUP")
    if not old or len(old) > 4096 or (expected is not None and old != expected):
        raise IOError("Unexpected startup")
    if data is None:
        data = FLASH
    if old == data:
        return old
    fd, path = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.rename(path, os.path.join(folder, "STARTUP"))
        subprocess.check_call(["sync"])
        if _read(folder, "STARTUP") != data:
            raise IOError("USB write failed")
    finally:
        if os.path.exists(path):
            os.unlink(path)
    return old


def _switch(data=None, expected=None):
    with open("/proc/self/mountinfo") as stream:
        device = _device(stream)
    folder = tempfile.mkdtemp()
    try:
        subprocess.check_call(["mount", "-t", "vfat", device, folder])
        try:
            return _replace(folder, data, expected)
        finally:
            subprocess.check_call(["umount", folder])
    finally:
        try:
            os.rmdir(folder)
        except OSError:
            pass


def main(session, **kwargs):
    from Screens.MessageBox import MessageBox

    def error():
        session.open(MessageBox, tr("Nu am putut restabili pornirea din memoria internă.",
            "Could not restore internal boot.") + "\n" + tr(
            "Oprește complet receptorul, scoate stickul și pornește receptorul.",
            "Power off the receiver, remove the USB drive and power it back on."), MessageBox.TYPE_ERROR)

    def confirmed(yes):
        if not yes:
            return
        try:
            from Screens.Standby import TryQuitMainloop
            if FLASH is None:
                # The single-use host has already restored its normal boot.
                session.open(TryQuitMainloop, 2)
                return
            old = _switch()
        except Exception:
            error()
            return

        def cancelled(*args):
            try:
                _switch(old, FLASH)
            except Exception:
                error()
        try:
            session.openWithCallback(cancelled, TryQuitMainloop, 2)
        except Exception:
            cancelled()
            error()

    session.openWithCallback(confirmed, MessageBox, tr("Revin la HD Satelit și repornesc?",
        "Return to HD Satelit and reboot?"), MessageBox.TYPE_YESNO, default=False)


def menu(menuid, **kwargs):
    if menuid in ("mainmenu", "shutdown", "standby", "standby_restart_menu", "shutdown_menu"):
        return [(tr("Revino la HD Satelit", "Return to HD Satelit"), main, "hds_return", 50)]
    return []


def Plugins(**kwargs):
    name = tr("Revino la HD Satelit", "Return to HD Satelit")
    return [PluginDescriptor(name=name, where=PluginDescriptor.WHERE_MENU, fnc=menu),
            PluginDescriptor(name=name, where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=main),
            PluginDescriptor(name=name, where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main)]
'''


def _local(root, relative):
    """Reject links in any path component, including links back into the host."""
    path = root
    device = root.stat().st_dev
    for part in Path(relative).parts:
        path = path / part
        if path.is_symlink() or (path.exists() and path.stat().st_dev != device):
            raise OSError("Non-local USB path")
    return path


def _read(path, limit=262144):
    if not path.is_symlink() and path.is_file():
        with path.open("rb") as stream:
            return stream.read(limit)
    return b""


def _modules(folder):
    for suffix in (".py", ".pyc", ".pyo"):
        yield folder.with_suffix(suffix)
    cache = folder.parent / "__pycache__"
    if not cache.is_symlink() and cache.is_dir():
        yield from cache.glob(folder.name + ".*.pyc")


def _host_title():
    try:
        return _("Imagini pe stick")
    except NameError:
        return "Imagini pe stick"


def _menu_label(root, name):
    """Only use a selector label, never a setup or partitioning command."""
    try:
        menu = _read(_local(root, "usr/share/enigma2/menu.xml"), 524288)
    except OSError:
        menu = b""
    for label in re.findall(rb'\btext="([^"]{1,80})"', menu):
        if re.fullmatch(rb"multiboot(?: image)? (?:manager|selector)", label, re.I):
            return label.decode("ascii")
    return name if "MultiBoot" in name else name + " / MultiBoot"


def _selector(root):
    # Read only fixed, bounded paths. Never import or execute a guest module.
    base = "usr/lib/enigma2/python/"
    try:
        own = _local(root, base + "Screens/HdsPornireMultipla")
        if any(_read(p, 1) for p in _modules(own)):
            return "HD Satelit / " + _host_title()
    except OSError:
        pass
    for name in ("MultiBootSelector", "MultiBootManager", "MultiBoot", "ImageManager", "FlashImage"):
        for rel in ("Screens/" + name, "Plugins/SystemPlugins/" + name + "/plugin",
                    "Plugins/Extensions/" + name + "/plugin"):
            try:
                for path in _modules(_local(root, base + rel)):
                    content = _read(path, 1 if "MultiBoot" in name else 262144)
                    if content and ("MultiBoot" in name or b"multiboot" in content.lower()):
                        return _menu_label(root, name)
            except OSError:
                continue
    return ""


def _install(root, slot, flash, write):
    path = _local(root, "usr/lib/enigma2/python/Plugins/Extensions/HdsReturn")
    if not path.parent.is_dir():
        return False
    source = PAYLOAD.replace("@SLOT@", repr(slot)).replace("@FLASH@", repr(flash)).encode("utf-8")
    if path.exists():
        return (_read(path / "plugin.py") == source and
                _local(path, "__init__.py").is_file())
    if not write:
        return False
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".hds-return-") as tmp:
        folder = Path(tmp)
        folder.chmod(0o755)
        (folder / "__init__.py").touch()
        (folder / "plugin.py").write_bytes(source)
        folder.rename(path)
    return True


def inspect_slot(directory, slot, flash, write=False):
    root = Path(directory)
    if root.is_symlink() or not re.fullmatch(r"[1-9][0-9]*", slot):
        return False, ""
    try:
        installed = _install(root, slot, flash, write)
    except OSError:
        installed = False
    return installed, _selector(root) if flash else ""


def instructions(folder, text):
    try:
        with (Path(folder) / "INAPOI-LA-HD-SATELIT.txt").open("x", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(text + "\n")
    except OSError:
        pass
