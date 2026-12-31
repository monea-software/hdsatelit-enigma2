#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Isolate the optional display from preparation, recovery writes and slot boot."""
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

import amlx3sd as sd

RUN = Path(sd.RUN)


def journal(stage):
    subprocess.run(["/usr/lib/amlx3sd/x96-journal", stage], check=False)


def menu(select, seconds):
    # A C framebuffer call can hang or crash. Only this process group is
    # disposable. Never put partition growth or a recovery operation in it.
    result = RUN / "selection"
    result.unlink(missing_ok=True)
    end = time.monotonic() + seconds
    pid = os.fork()
    if pid == 0:
        try:
            os.setsid()
            choice = select()
            result.write_text(str(choice))
            os._exit(0)
        except BaseException:
            traceback.print_exc()
            os._exit(1)
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            if status == 0:
                value = result.read_text()
                if value in ("1", "2", "3", "4"):
                    return int(value)
                if value in ("android", "off", "recovery", "menu", "learn", "sd"):
                    return value
            print("X96: menu failed, status", status)
            break
        # Allow screen setup a small grace period beyond the countdown.
        if time.monotonic() >= end + 2:
            print("X96: menu deadline expired")
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                os.kill(pid, signal.SIGKILL)
            # A task in uninterruptible driver I/O may not reap immediately.
            os.waitpid(pid, os.WNOHANG)
            break
        time.sleep(0.1)
    time.sleep(max(0, end - time.monotonic()))
    return None


class CardBoot(sd.App):
    def __init__(self):
        super().__init__()
        (RUN / "boot-device").write_text(sd.device(self.layout.boot) + "\n")
        journal("before-prepare")

    def showProblems(self):
        # The BSP normally opens the UI here, even before the menu.
        for issue in self.problems:
            print("X96: preparation:", issue)

    def openScreen(self):
        # E2OSD may provide fb0 even without a connected HDMI sink.
        ports = list(Path("/sys/class/drm").glob("card*-HDMI-A-*/status"))
        if ports and all(p.read_text().strip() == "disconnected" for p in ports):
            raise OSError("HDMI disconnected")
        return super().openScreen()

    def bootMenu(self):
        journal("before-menu")
        once = self.startup.slotOf(self.startup.read("STARTUP_ONCE"))
        default = self.startup.default()
        try:
            seconds = min(30, max(0, int(self.startup.settings()["timeout"])))
        except (ValueError, KeyError):
            seconds = 5
        try:
            choice = menu(super().bootMenu, seconds)
        except OSError:
            traceback.print_exc()
            choice = None
        if choice is None:
            choice = once or default
            if isinstance(choice, int) and not sd.slotInfo(self.dataRoot, choice):
                choice = next((s for s in sd.SLOTS if sd.slotInfo(self.dataRoot, s)), "recovery")
            print("X96: automatic choice", choice)
        journal(f"after-menu choice={choice}")
        return choice

    def recovery(self, section=1):
        journal("recovery")
        if not Path("/dev/fb0").exists():
            raise OSError("no display for interactive recovery")
        return super().recovery(section)


if __name__ == "__main__":
    sd.App = CardBoot
    sys.exit(sd.main())
