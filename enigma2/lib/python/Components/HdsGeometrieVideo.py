# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Saved video-only geometry; OSD, PiG and browser windows retain their owners."""
import os


NAMES = ('left', 'top', 'width', 'height')
BASE = 'proc/stb/vmpeg/0/dst_'
_applied = False
_error = None


def supported(root='/'):
    return all(os.path.exists(os.path.join(root, BASE + name)) for name in NAMES)


def initConfig(video_root='/proc/stb/video/'):
    from Components.config import config, ConfigYesNo, ConfigInteger
    from Components.SystemInfo import SystemInfo
    root = os.path.abspath(os.path.join(video_root, '..', '..', '..'))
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
    global _applied, _error
    if wide_film or not supported(root):
        return False
    base = settings()
    if base is None and not _applied:
        return False
    rectangle = base or (0, 0, 0, 0)
    # Driver coordinates are 32-bit hexadecimal, including negative translations.
    values = tuple('%08x' % (value & 0xffffffff) for value in rectangle)
    current = []
    try:
        for name in NAMES:
            with open(os.path.join(root, BASE + name)) as stream:
                current.append(stream.read().strip().lower())
        if tuple(current) != values:
            for name, value in zip(NAMES, values):
                with open(os.path.join(root, BASE + name), 'w') as stream:
                    stream.write(value)
            commit = os.path.join(root, BASE + 'apply')
            if os.path.exists(commit):
                with open(commit, 'w') as stream:
                    stream.write('1')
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
                commit = os.path.join(root, BASE + 'apply')
                if os.path.exists(commit):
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
