# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Saved video-only geometry; OSD, PiG and browser windows retain their owners."""
import os
from functools import lru_cache


NAMES = ('left', 'top', 'width', 'height')
BASE = 'proc/stb/vmpeg/0/dst_'
_applied = False
_error = None
# FLK1312A: (wanted rectangle, what the driver read right after writing it); a driver with its own form is not written again
_readback = None


def number(value):
    """A dst_* value as a number in any form a driver reads it back ("000002d0", "2d0", "2D0", "0x2d0")."""
    text = (value or '').strip().lower().replace(' ', '')
    if text.startswith('0x'):
        text = text[2:]
    try:
        return int(text, 16) & 0xffffffff
    except ValueError:
        return text


def readRectangle(values, wanted):
    """Prefer hex. Accept plain decimal only for an exact, unambiguous rectangle."""
    read = tuple(number(value) for value in values)
    if read == wanted or not all(isinstance(v, int) for v in read):
        return read
    # A digit-only hex dimension can look decimal. Keep it if it fits
    # the 200% video window range, and never mix bases across fields.
    if read[2] <= 2 * 720 and read[3] <= 2 * 576:
        return read
    for value, target in zip(values, wanted):
        if target >= 0x80000000 and value.startswith('-'):
            target -= 0x100000000
        if value != str(target):
            return read
    return wanted


def _read_numbers(root, wanted):
    result = []
    for name in NAMES:
        with open(os.path.join(root, BASE + name)) as stream:
            result.append(stream.read().strip())
    return readRectangle(result, wanted)


@lru_cache(maxsize=4)
def _driver(root):
    """Only the node layout is stable. Always read live coordinates when adjusting."""
    for name in NAMES:
        if not os.path.exists(os.path.join(root, BASE + name)):
            return False, None
    commit = os.path.join(root, BASE + 'apply')
    return True, commit if os.path.exists(commit) else None


def supported(root='/'):
    return _driver(root)[0]


def initConfig(video_root='/proc/stb/video/'):
    from Components.config import config, ConfigYesNo, ConfigInteger
    from Components.SystemInfo import SystemInfo
    root = os.path.abspath(os.path.join(video_root, '..', '..', '..'))
    _driver.cache_clear()
    SystemInfo['HdsVideoWindow'] = supported(root)
    for name, element in (
            ('hds_video_window', ConfigYesNo(default=False)),
            ('hds_video_width', ConfigInteger(default=100, limits=(50, 200))),
            ('hds_video_height', ConfigInteger(default=100, limits=(50, 200))),
            ('hds_video_left', ConfigInteger(default=0, limits=(-49, 49))),
            ('hds_video_top', ConfigInteger(default=0, limits=(-49, 49)))):
        if name not in config.av.dict():
            setattr(config.av, name, element)
            element.addNotifier(changed, initial_call=False)


def settings():
    try:
        from Components.config import config
        av = config.av
        if not av.hds_video_window.value:
            return None
        return rectangle(av.hds_video_left.value, av.hds_video_top.value,
                         av.hds_video_width.value, av.hds_video_height.value)
    except (ImportError, AttributeError, TypeError, ValueError):
        return None


def rectangle(left, top, width, height):
    left, top = max(-49, min(49, int(left))), max(-49, min(49, int(top)))
    width, height = max(50, min(200, int(width))), max(50, min(200, int(height)))
    return (720 * left // 100, 576 * top // 100, 720 * width // 100, 576 * height // 100)


def compose(window, base=None):
    base = settings() if base is None else base
    if base is None:
        return window
    x, y, w, h = base
    if window == (0, 0, 0, 0):
        return base
    left, top, width, height = window
    return (x + left * w // 720, y + top * h // 576, width * w // 720, height * h // 576)


def apply(root='/', wide_film=False):
    global _applied, _error, _readback
    if wide_film:
        return False
    base = settings()
    if base is None and not _applied:
        return False
    available, commit = _driver(root)
    if not available:
        return False
    rectangle = base or (0, 0, 0, 0)
    # Driver coordinates are 32-bit hexadecimal, including negative translations.
    values = tuple('%08x' % (value & 0xffffffff) for value in rectangle)
    wanted = tuple(value & 0xffffffff for value in rectangle)
    current = []
    try:
        for name in NAMES:
            with open(os.path.join(root, BASE + name)) as stream:
                current.append(stream.read().strip().lower())
        # FLK1312A: compared as numbers; what the driver read right after our write of this rectangle counts as done
        read = readRectangle(current, wanted)
        if read != wanted and _readback != (wanted, read):
            # A driver may refuse a value on the first pass (DM920: top while the old
            # height still fills the screen); one more pass, never more.
            for attempt in (0, 1):
                for name, value in zip(NAMES, values):
                    with open(os.path.join(root, BASE + name), 'w') as stream:
                        stream.write(value)
                if commit:
                    with open(commit, 'w') as stream:
                        stream.write('1')
                try:
                    _readback = (wanted, _read_numbers(root, wanted))
                except OSError:
                    _readback = None
                    break
                if attempt or wanted == (0, 0, 0, 0) or _readback[1] == wanted:
                    break
        _applied, _error = base is not None, None
        return True
    except OSError as error:
        # A driver may accept a shift and then refuse a size. Restore the full
        # previous rectangle so a rejected adjustment cannot leave half a change.
        if len(current) == len(NAMES):
            for name, value in zip(NAMES, current):
                try:
                    with open(os.path.join(root, BASE + name), 'w') as stream:
                        stream.write(value)
                except OSError:
                    pass
            try:
                if commit:
                    with open(commit, 'w') as stream:
                        stream.write('1')
            except OSError:
                pass
        reason = (root, values, type(error).__name__)
        if reason != _error:
            print('[HdsVideoWindow] adjustment refused: %s' % type(error).__name__)
        _error = reason
        return False


def changed(element=None):
    try:
        from NavigationInstance import instance
        from Components import HdsAspectFilm
        if instance is not None:
            # Start the same light timer even while the settings screen is open.
            HdsAspectFilm._pornesteCeas(instance)
            HdsAspectFilm.pasNavigatie(instance)
    except (ImportError, AttributeError):
        pass
