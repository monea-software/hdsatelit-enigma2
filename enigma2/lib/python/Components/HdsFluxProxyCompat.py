# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Numele proxy-ului absent; un pachet real instalat are intaietate."""
from importlib.machinery import ModuleSpec
import sys

_PACKAGE = 'Plugins.SystemPlugins.StreamProxyCockpit'
_PUBLIC = {
    'StreamProxy': ('registerProvider', 'registerChannel', 'channelId', 'live_channel_id', 'timer_records',
        'vod_recording_seconds', 'vod_recording_complete', 'playServiceExtension', 'recordServiceExtension'),
    'LiveProxyUnmuxed': ('PROXY_HOST', 'PROXY_PORT', 'register_channel', 'active_channel_url', 'close_channel',
        'drop_channel', 'start', 'header_suffix', 'recording_client', 'is_recording_active'),
}


class _MissingProxy:
    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        if fullname == _PACKAGE:
            return ModuleSpec(fullname, cls, is_package=True)
        parent, _, name = fullname.rpartition('.')
        if parent == _PACKAGE and name in _PUBLIC and getattr(sys.modules.get(parent), '_hds_own_proxy', False):
            return ModuleSpec(fullname, cls)
        return None

    @classmethod
    def create_module(cls, spec):
        return None

    @classmethod
    def exec_module(cls, module):
        if module.__name__ == _PACKAGE:
            module._hds_own_proxy = True
            return
        from Components import HdsFluxProxyAPI as api
        module.__all__ = _PUBLIC[module.__name__.rsplit('.', 1)[1]]
        for name in module.__all__:
            setattr(module, name, getattr(api, name))
        module.__file__ = api.__file__
        module.__doc__ = api.__doc__


def instaleaza():
    if _MissingProxy not in sys.meta_path:
        sys.meta_path.append(_MissingProxy)
