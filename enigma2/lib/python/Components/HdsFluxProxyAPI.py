# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Public contracts of the stream proxy, on the HDSatelit service itself."""
import atexit
from collections import OrderedDict
from contextlib import contextmanager
import os
import shutil
import sys
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit
import uuid
from weakref import WeakSet
from Tools import HdsFluxProxy as Core

PROXY_HOST = Core.HOST
PROXY_PORT = Core.PORT
_registry = None
_navigation = None
_hooks = None
_recorders = WeakSet()
_record_results = OrderedDict()
_startup = None
_startup_enabled = False
_startup_adapters = []
_startup_navigation = None


def startupState(request):
    """Same numeric verdict and same text for TV and local web route."""
    data = request.snapshot()
    data['text'] = ''
    if data['state'] == 'failed':
        code = data['http']
        if data['reason'] == 'frame':
            data['text'] = _("Proxy-ul a trimis lista HLS, dar redarea nu a confirmat primul cadru în 20 de secunde. Cauza nu este cunoscută.")
        elif code is not None and 400 <= code <= 599:
            data['text'] = _("Pornirea canalului a fost oprită: proxy-ul a răspuns cu HTTP %d. Motivul din amonte nu este cunoscut.") % code
        elif code == 200:
            data['text'] = _("Pornirea canalului a fost oprită: răspunsul HTTP 200 nu conține o listă HLS validă.")
        else:
            data['text'] = _("Canalul nu a pornit la timp. Nu s-a primit un răspuns complet de la proxy; cauza nu este cunoscută.")
    return data


def startupMessage(nav, text):
    """channel_error field existing in statusinfo and in the web panel."""
    runner = getattr(nav, '_hdsChannelZapRunner', None)
    if runner is None:
        from Components.HdsEnigmaCompat import ChannelZapRunner
        runner = nav._hdsChannelZapRunner = ChannelZapRunner()
    runner.motiv = text


def startupRequest(path):
    return _startup.find(path) if _startup is not None else None


def _observe(reference):
    global _startup
    if not _startup_enabled or reference is None:
        return reference
    value = _path(reference)
    path, marker, suffix = value.partition('|')
    if not marker:
        path, marker, suffix = value.partition('#')
    try:
        parsed = urlsplit(path)
        port = _registry.port if _registry is not None else PROXY_PORT
        if parsed.scheme != 'http' or parsed.hostname != PROXY_HOST or parsed.port != port or not parsed.path.startswith('/auto/') or not parsed.path.endswith('.m3u8'):
            return reference
        if _startup is None:
            _startup = Core.StartupRelay()
            _startup.describe = startupState
        from enigma import eServiceReference
        changed = eServiceReference(reference.toString())
        changed.setPath(_startup.wrap(path) + (marker + suffix if marker else ''))
        return changed
    except (ValueError, TypeError):
        return reference


def instaleazaObservare():
    """Image adapter keeps the position and unique call of the original extension."""
    global _startup_enabled, _startup_navigation
    _startup_enabled = True
    try:
        from Navigation import Navigation
    except ImportError:
        return
    entries = Navigation.playServiceExtensions
    if _observeExtension not in entries:
        entries.append(_observeExtension)
    _startup_navigation = Navigation
    for callback in tuple(entries):
        if getattr(callback, '__module__', '') != 'Plugins.SystemPlugins.StreamProxyCockpit.StreamProxy' or getattr(callback, '__name__', '') != 'playServiceExtension':
            continue
        if any(original is callback and adapter in entries for _, adapter, original in _startup_adapters):
            entries.remove(callback)
            continue
        def adapter(nav, reference, *args, _original=callback, **kwargs):
            old = startupRequest(_path(getattr(nav, 'hdsRefDinainteDeZap', None)))
            if old is not None:
                old.cancel()
            result = _original(nav, reference, *args, **kwargs)
            if isinstance(result, tuple):
                if len(result) > 1 and result[1]:
                    return result
                return (_observe(result[0]),) + result[1:]
            return _observe(result)
        entries[entries.index(callback)] = adapter
        _startup_adapters.append((entries, adapter, callback))
    records = Navigation.recordServiceExtensions
    for callback in tuple(records):
        if getattr(callback, '__module__', '') != 'Plugins.SystemPlugins.StreamProxyCockpit.StreamProxy' or getattr(callback, '__name__', '') != 'recordServiceExtension':
            continue
        if any(original is callback and adapter in records for _, adapter, original in _startup_adapters):
            records.remove(callback)
            continue
        def recording(nav, reference, *args, _original=callback, **kwargs):
            path = _path(reference)
            request = startupRequest(path)
            if request is not None:
                from enigma import eServiceReference
                changed = eServiceReference(reference.toString())
                marker = '|' if '|' in path else '#'
                _, found, suffix = path.partition(marker)
                changed.setPath(request.source + (found + suffix if found else ''))
                reference = changed
            return _original(nav, reference, *args, **kwargs)
        records[records.index(callback)] = recording
        _startup_adapters.append((records, recording, callback))


def _cache_parent():
    try:
        from Components.config import config
        candidates = list(config.movielist.videodirs.value)
        candidates.insert(0, config.usage.default_path.value)
    except (ImportError, AttributeError, TypeError):
        candidates = []
    for path in candidates:
        try:
            if path and os.path.isdir(path) and os.access(path, os.W_OK) and shutil.disk_usage(path).free >= 256 * 1024 * 1024:
                return path
        except OSError:
            continue
    return None


def registry():
    global _registry
    if _registry is None:
        _registry = Core.ProxyRegistry(cache_parent=_cache_parent)
        def reference(text):
            if text is None:
                return None
            from enigma import eServiceReference
            return eServiceReference(text)
        _registry.reference_factory = reference
    return _registry


def _install_hooks():
    global _hooks
    if _hooks is not None:
        return
    try:
        from Navigation import Navigation
    except ImportError:
        return
    if playServiceExtension not in Navigation.playServiceExtensions:
        Navigation.playServiceExtensions.append(playServiceExtension)
    if recordServiceExtension not in Navigation.recordServiceExtensions:
        Navigation.recordServiceExtensions.append(recordServiceExtension)
    factories = getattr(Navigation, 'recordServiceFactories', None)
    if factories is not None and _record_service_factory not in factories:
        factories.append(_record_service_factory)
    _hooks = Navigation


def registerProvider(scheme, resolve):
    registry().register_provider(scheme, resolve)
    _install_hooks()


def _source(url, headers):
    values = dict(headers or {})
    if url and '|' in url:
        url, suffix = url.rsplit('|', 1)
        values.update(parse_qsl(suffix, keep_blank_values=True))
    return url, values


def registerChannel(scheme, channel_id, master_url='', url_refresher=None, headers=None, refresh_on_failure=False, session_param='sid'):
    if not Core._SCHEME.fullmatch(str(scheme)):
        raise ValueError('furnizor de flux nevalid')
    if not isinstance(session_param, str) or len(session_param) > 80 or any(c in session_param for c in '\r\n\x00'):
        raise ValueError('parametru de sesiune nevalid')
    url, values = _source(master_url, headers)
    # FFmpeg receives the full address, including the session parameter; we do not rebuild the query.
    return registry().register(channel_id, url, provider=scheme, refresher=url_refresher, headers=values,
        refresh_on_failure=refresh_on_failure, vod=bool(master_url))


def register_channel(channel_id, real_master_url, url_refresher=None, headers=None, refresh_on_failure=False, session_param='sid'):
    if not isinstance(session_param, str) or len(session_param) > 80 or any(c in session_param for c in '\r\n\x00'):
        raise ValueError('parametru de sesiune nevalid')
    url, values = _source(real_master_url, headers)
    return registry().register(channel_id, url, refresher=url_refresher, headers=values, refresh_on_failure=refresh_on_failure)


def start():
    return registry().start()


def active_channel_url(channel_id):
    return registry().active_url(channel_id)


def close_channel(channel_id):
    if _registry is not None:
        _registry.close_channel(channel_id)


def drop_channel(channel_id):
    if _registry is not None:
        _registry.close_channel(channel_id, drop=True)


def header_suffix(headers):
    values = Core.http_headers(headers)
    return '|' + urlencode(values) if values else ''


def _path(reference):
    reference = getattr(reference, 'ref', reference)
    if callable(getattr(reference, 'getPath', None)):
        return reference.getPath()
    value = reference.toString() if callable(getattr(reference, 'toString', None)) else str(reference or '')
    if '://' not in value and value.count(':') >= 10:
        value = value.split(':', 10)[10].split(':', 1)[0]
    return unquote(value)


def channelId(sref):
    try:
        value = _path(sref)
        request = startupRequest(value)
        parsed = urlsplit(request.source if request is not None else value)
        if _registry is not None and parsed.scheme in _registry.providers:
            return Core.identifier((parsed.netloc + parsed.path).strip('/'))
        if parsed.scheme == 'http' and parsed.hostname == PROXY_HOST and parsed.port == (_registry.port if _registry else PROXY_PORT):
            if parsed.path.startswith('/auto/') and parsed.path.endswith('.m3u8'):
                return Core.identifier(unquote(parsed.path[6:-5]))
    except (ValueError, TypeError):
        pass
    return None


def _nav():
    if _navigation is not None:
        return _navigation
    try:
        import NavigationInstance
        return NavigationInstance.instance
    except ImportError:
        return None


def live_channel_id():
    nav = _nav()
    if nav is None:
        return None
    getter = getattr(nav, 'getCurrentServiceReferenceOriginal', None)
    if not callable(getter):
        getter = getattr(nav, 'getCurrentlyPlayingServiceReference', None)
    return channelId(getter()) if callable(getter) else None


def timer_records(channel_id):
    nav = _nav()
    timers = getattr(getattr(nav, 'RecordTimer', None), 'timer_list', ())
    result = []
    for timer in tuple(timers or ()):
        if getattr(timer, 'justplay', False) or channelId(getattr(timer, 'service_ref', None)) != str(channel_id):
            continue
        running = timer.isRunning() if callable(getattr(timer, 'isRunning', None)) else getattr(timer, 'state', None) == getattr(timer, 'StateRunning', object())
        if running:
            result.append(timer)
    return result


def vod_recording_seconds(channel_id):
    records = [record for record in _recorders if record.started and record.channel_id == str(channel_id) and not record._disposed]
    if records:
        return min(record.written_seconds for record in records)
    result = _record_results.get(str(channel_id))
    if result is not None:
        return result['seconds']
    channel = _registry.channels.get(str(channel_id)) if _registry is not None else None
    return channel.seconds() if channel is not None else 0


def vod_recording_complete(channel_id):
    records = [record for record in _recorders if record.started and record.channel_id == str(channel_id) and not record._disposed]
    if records:
        return all(record.done and record.complete and not record.error for record in records)
    result = _record_results.get(str(channel_id))
    if result is not None:
        return result['complete']
    channel = _registry.channels.get(str(channel_id)) if _registry is not None else None
    return channel.recording_complete() if channel is not None else False


@contextmanager
def recording_client(channel_id):
    with registry().recording_client(channel_id) as channel:
        yield channel


def is_recording_active(channel_id):
    channel = _registry.channels.get(str(channel_id)) if _registry is not None else None
    own = any(record.channel_id == str(channel_id) and record.isRunning() for record in _recorders)
    return bool(own or (channel is not None and channel.record_clients) or timer_records(channel_id))


def _record_result(record):
    _record_results[record.channel_id] = dict(seconds=record.written_seconds, complete=bool(record.complete and not record.error), error=record.error)
    _record_results.move_to_end(record.channel_id)
    while len(_record_results) > 128:
        _record_results.popitem(last=False)


def _record_service_factory(nav, reference, simulate=False):
    key = channelId(reference)
    if key is None:
        return None
    from enigma import eServiceReference
    from Components.HdsInregistrareFlux import InregistrareFlux
    copied = eServiceReference(reference.toString())
    def source():
        _record_results.pop(key, None)
        changed = _rewrite(nav, copied, record=True)
        if changed is None:
            raise ValueError('referinta inregistrarii nu mai este disponibila')
        return changed.getPath()
    record = InregistrareFlux(nav, copied, key, source, simulate, _record_result)
    _recorders.add(record)
    return record


def _rewrite(nav, reference, record=False):
    global _navigation
    _navigation = nav
    key = channelId(reference)
    if key is None:
        return None
    reg = registry()
    path = urlsplit(_path(reference))
    record_key = uuid.uuid4().hex if record else None
    if path.scheme in reg.providers:
        url = reg.lazy_url(path.scheme, key, reference.toString(), record_key)
    elif record:
        url = reg.local_url(key, record_key)
    else:
        return None
    from enigma import eServiceReference
    changed = eServiceReference(reference.toString())
    changed.setPath(url)
    return changed


def playServiceExtension(_nav, sref, *_args, **_kwargs):
    old = startupRequest(_path(getattr(_nav, 'hdsRefDinainteDeZap', None)))
    if old is not None:
        old.cancel()
    changed = _rewrite(_nav, sref)
    if changed is not None:
        return _observe(changed)
    return _observeExtension(_nav, sref)


def _observeExtension(nav, reference, *_args, **_kwargs):
    old = startupRequest(_path(getattr(nav, 'hdsRefDinainteDeZap', None)))
    if old is not None:
        old.cancel()
    changed = _observe(reference)
    return changed if changed is not reference else None


def recordServiceExtension(_nav, sref, *_args, **_kwargs):
    # Navigation documents the simulate variable within the frame that calls the extension.
    if _kwargs.get('simulate', sys._getframe(1).f_locals.get('simulate', False)):
        return None
    return _rewrite(_nav, sref, record=True)


def shutdown():
    global _registry, _hooks, _navigation, _startup, _startup_enabled, _startup_navigation
    if _startup_navigation is not None and _observeExtension in _startup_navigation.playServiceExtensions:
        _startup_navigation.playServiceExtensions.remove(_observeExtension)
    _startup_navigation = None
    for entries, adapter, original in _startup_adapters:
        if adapter in entries:
            entries[entries.index(adapter)] = original
    _startup_adapters[:] = []
    if _startup is not None:
        _startup.shutdown()
    _startup = None
    _startup_enabled = False
    if _hooks is not None:
        for entries, callback in ((_hooks.playServiceExtensions, playServiceExtension), (_hooks.recordServiceExtensions, recordServiceExtension)):
            if callback in entries:
                entries.remove(callback)
        factories = getattr(_hooks, 'recordServiceFactories', ())
        if _record_service_factory in factories:
            factories.remove(_record_service_factory)
    for record in tuple(_recorders):
        record.destroy(wait=True)
    _recorders.clear()
    _record_results.clear()
    if _registry is not None:
        _registry.shutdown()
    _registry = None
    _hooks = None
    _navigation = None


atexit.register(shutdown)
