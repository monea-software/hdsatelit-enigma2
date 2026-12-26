# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Explicit per-service software video choice shared by the TV and web UI."""
import hashlib
import json
import os
import re
import secrets
import sys
import threading

MARKER = 0x48445356
MARKER_LOW = 0x48445357
MARKER_EXTERNAL = 0x48445358
MARKER_EXTERNAL_LOW = 0x48445359
MARKERS = (MARKER, MARKER_LOW, MARKER_EXTERNAL, MARKER_EXTERNAL_LOW)
# The receiver's own player on the board decoder (lib/service/hdssoftwarevideomode.h HDS_NATIVE_PLAYER), asked by the
# films of HbbTV applications even when ServiceApp replaces servicemp3. Not a software mode: outside MARKERS.
MARKER_NATIVE = 0x48445355
_PLAIN = (0, MARKER_NATIVE)
PATH = os.environ.get('HDS_SOFTWARE_VIDEO_STATE', '/etc/enigma2/hds-video-software.json')
_choices = None
_pending = None
_window = None
_lock = threading.Lock()
_saving = False
_dirty = False
_relay = None
_external_refs = {}
_relay_nav = None
_native_keys = {}


def N_(text):
    return text


def _t(text):
    try:
        return _(text)
    except NameError:
        return text


def _key(ref):
    copy = _source_copy(ref)
    if copy.getData(7) in MARKERS or copy.getData(7) == MARKER_NATIVE:
        copy.setData(7, 0)
    return hashlib.sha256(copy.toString().encode('utf-8', 'surrogateescape')).hexdigest()


def _copy(ref):
    from enigma import eServiceReference
    return eServiceReference(ref.toString())


def _source_copy(ref):
    from enigma import eServiceReference
    original = _external_refs.get(ref.getPath()) if ref.getData(7) in (MARKER_EXTERNAL, MARKER_EXTERNAL_LOW) else None
    return eServiceReference(original) if original else _copy(ref)


def _started_ref(nav):
    # evStart can precede Navigation updating its current reference.
    try:
        from enigma import eServiceReference, iServiceInformation
        service = nav.getCurrentService()
        info = service and service.info()
        serial = info and info.getInfoString(iServiceInformation.sServiceref)
        if serial:
            return eServiceReference(serial)
    except (AttributeError, TypeError):
        pass
    return nav.getCurrentlyPlayingServiceReference()


def _external(session, ref, lower):
    global _relay, _relay_nav
    from Components.HdsSoftwareVideoRelay import Relay
    if _relay is not None:
        _relay.close()
    relay = Relay(ref.getPath(), lower)
    relay.key = _key(ref)
    key = relay.key

    def failed(code):
        # The relay thread never touches the interface: the notice runs on the enigma2 thread.
        try:
            from twisted.internet import reactor
            reactor.callFromThread(_decoder_failed, session, key, code)
        except ImportError:
            pass
    relay.on_failure = failed
    def prepared(height):
        try:
            from twisted.internet import reactor
            reactor.callFromThread(_decoder_prepared, session, key, height)
        except ImportError:
            pass
    relay.on_prepared = prepared
    relay.previous = getattr(session.nav, '_hds_video_previous_ref', None)
    _relay = relay
    _external_refs[relay.url] = ref.toString()
    while len(_external_refs) > 8:
        _external_refs.pop(next(iter(_external_refs)))
    copy = _copy(ref)
    copy.setPath(relay.url)
    copy.setData(7, MARKER_EXTERNAL_LOW if lower else MARKER_EXTERNAL)
    nav = session.nav
    if _relay_nav is not nav and hasattr(nav, 'event'):
        from enigma import iPlayableService
        def changed(event):
            global _relay
            if event == iPlayableService.evStart and _relay is not None:
                current = _started_ref(nav)
                if current is None or current.getData(7) not in (MARKER_EXTERNAL, MARKER_EXTERNAL_LOW) or _key(current) != _relay.key:
                    _relay.close()
                    _relay = None
        nav.event.append(changed)
        _relay_nav = nav
    return copy


def _decoder_failed(session, key, code):
    """Tell the viewer why the picture stopped, only while that channel is still the one playing."""
    global _relay
    try:
        current = session.nav.getCurrentlyPlayingServiceReference()
        if current is None or current.getData(7) not in (MARKER_EXTERNAL, MARKER_EXTERNAL_LOW) or _key(current) != key:
            return
        if code in (-9, 137):
            text = _t(N_('Imaginea acestui canal este prea mare pentru memoria receptorului și nu poate fi decodată de procesor.'))
        else:
            text = _t(N_('Decodarea imaginii prin procesor s-a oprit pe acest canal.'))
        relay, _relay = _relay, None
        previous = getattr(relay, 'previous', None)
        if relay is not None:
            relay.close()
        session.nav.stopService()
        if previous is not None and _key(previous) != key:
            session.nav.playService(_copy(previous))
        from Tools import Notifications
        from Screens.MessageBox import MessageBox
        Notifications.RemovePopup(id='HdsFilm')
        Notifications.AddPopup(text=text, type=MessageBox.TYPE_ERROR, timeout=10, id='HdsVideoFailure')
    except Exception as error:
        print('[HdsSoftwareVideo] failure notice: %s' % type(error).__name__)


def _decoder_prepared(session, key, height):
    current = session.nav.getCurrentlyPlayingServiceReference()
    if current is None or current.getData(7) not in (MARKER_EXTERNAL, MARKER_EXTERNAL_LOW) or _key(current) != key:
        return
    from Tools import Notifications
    from Screens.MessageBox import MessageBox
    text = _t(N_('Memoria disponibilă este redusă. Redarea prin procesor a fost aleasă automat la %dp.')) % height
    Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=10, id='HdsVideoMemory')


def _load():
    global _choices
    if _choices is not None:
        return
    _choices = {}
    try:
        with open(PATH, encoding='utf-8') as source:
            data = json.loads(source.read(128 * 1024))
        if isinstance(data, dict):
            _choices = {k: v for k, v in data.items() if re.fullmatch(r'[0-9a-f]{64}', k) and v in ('play', 'lower', 'stop')}
    except (OSError, ValueError, TypeError):
        pass
    while len(_choices) > 500:
        _choices.pop(next(iter(_choices)))


def _save():
    global _saving, _dirty
    while True:
        with _lock:
            data = dict(_choices or {})
            _dirty = False
        try:
            parent = os.path.dirname(PATH)
            os.makedirs(parent, exist_ok=True)
            temporary = PATH + '.tmp'
            with open(temporary, 'w', encoding='utf-8') as target:
                json.dump(data, target, sort_keys=True)
                target.write('\n')
            os.replace(temporary, PATH)
        except OSError:
            pass
        with _lock:
            if not _dirty:
                _saving = False
                return


def _remember(key, action):
    global _saving, _dirty
    _load()
    with _lock:
        if action is None:
            _choices.pop(key, None)
        else:
            _choices.pop(key, None)
            _choices[key] = action
        while len(_choices) > 500:
            _choices.pop(next(iter(_choices)))
        _dirty = True
        if _saving:
            return
        _saving = True
    threading.Thread(target=_save, name='hds-video-choice', daemon=True).start()


def candidate(info, verdict):
    """Software video after a hardware refusal, within the tested memory limits."""
    if verdict is None or getattr(verdict, 'fel', '') not in ('lipsa', 'video', 'componenta', 'negociere'):
        return None
    # RBX2212A: HK1 RBOX R1 (HDS_ECRAN_FB) has no DVB decoder device to take these pictures, and what its processor can follow is already
    # played without asking (lib/dvb/hdsdrmsink.cpp): only the message is shown
    if os.environ.get('HDS_ECRAN_FB'):
        return None
    text = getattr(verdict, 'tehnic', '') or ''
    codec = 'AVS3' if re.search(r'video/x-(?:gst-fourcc-)?avs3\b', text, re.I) else 'H.266 (VVC)' if re.search(r'video/x-h266\b', text, re.I) else 'AV1' if re.search(r'video/x-av1\b', text, re.I) else 'Theora' if re.search(r'video/x-theora\b', text, re.I) else None
    mime = re.search(r'\bvideo/[a-zA-Z0-9_.+-]+', text)
    if not codec and mime and mime.group(0).lower() != 'video/x-raw':
        try:
            from Components.HdsFilmRedare import numeFormat
            codec = numeFormat(text)
        except ImportError:
            pass
        codec = codec or mime.group(0)
    if not codec:
        try:
            from enigma import iServiceInformation as I
            tag = info.getInfoString(I.sTagVideoCodec).lower()
            codec = next((label for names, label in ((('vvc', 'h.266', 'h266'), 'H.266 (VVC)'),
                (('avs3',), 'AVS3'), (('av1',), 'AV1'), (('theora',), 'Theora'))
                if any(name in tag for name in names)), None)
            if not codec and tag:
                try:
                    from Components.HdsFilmRedare import IMAGINE_CU_DRUM
                    hardware = IMAGINE_CU_DRUM
                except ImportError:
                    hardware = ('h.264', 'h264', 'avc', 'h.265', 'h265', 'hevc', 'mpeg', 'vc-1', 'vc1', 'divx', 'xvid')
                if not any(name in tag for name in hardware):
                    codec = info.getInfoString(I.sTagVideoCodec).strip()[:64]
        except (ImportError, AttributeError, TypeError):
            pass
    if not codec:
        return None
    dimensions = []
    for name in ('width', 'height'):
        match = re.search(r'\b%s\s*=\s*(?:\(int\))?\s*(\d+)\b' % name, text)
        dimensions.append(int(match.group(1)) if match else 0)
    try:
        from enigma import iServiceInformation as I
        for index, field in enumerate((I.sVideoWidth, I.sVideoHeight)):
            if not dimensions[index]:
                dimensions[index] = info.getInfo(field)
    except (ImportError, AttributeError, TypeError):
        pass
    if dimensions[0] > 8192 or dimensions[1] > 8192:
        return None
    # DASH/HLS: the missing caps often carry no size (measured on SF8008 with the DVB-I AVS3 and H.266 channels) and
    # the board shows no picture yet. The separate FFmpeg process reads the size itself, accepts any size and keeps
    # the large frames outside the interface, so an unknown size goes there.
    known = dimensions[0] > 0 and dimensions[1] > 0
    return {'format': codec, 'width': dimensions[0] if known else 0, 'height': dimensions[1] if known else 0,
        'external': not known or dimensions[0] > 1920 or dimensions[1] > 1088}


def _matches_playback(session, key):
    # A web response can arrive after a restart on the same URL, before
    # the deferred TV prompt has had a chance to check the generation.
    bridge = getattr(session.nav, '_hds_codec_bridge', None)
    return (_pending is not None and _pending['key'] == key
        and _pending['generation'] == getattr(bridge, 'generation', None))


def state(session):
    ref = session.nav.getCurrentlyPlayingServiceReference()
    if ref is None:
        return {'pending': False, 'active': False, 'remembered': False}
    _load()
    key = _key(ref)
    pending = _matches_playback(session, key)
    data = dict(_pending['data']) if pending else {}
    data.update(pending=pending, active=ref.getData(7) in MARKERS, channel=key,
        remembered=key in _choices)
    data['output_height'] = 576 if ref.getData(7) in (MARKER_LOW, MARKER_EXTERNAL_LOW) else 720
    if _relay is not None and ref.getData(7) in (MARKER_EXTERNAL, MARKER_EXTERNAL_LOW) and _relay.key == key:
        data['output_height'] = getattr(_relay, 'output_height', data['output_height'])
    if pending:
        data['text'] = _pending['text']
        data['id'] = _pending['id']
    return data


def choose(session, action, remember=False, choice_id=None):
    global _pending, _window
    ref = session.nav.getCurrentlyPlayingServiceReference()
    if ref is None:
        return False
    key = _key(ref)
    if action == 'reset':
        _remember(key, None)
        if ref.getData(7) in MARKERS:
            copy = _source_copy(ref)
            # an HbbTV film goes back to the receiver's player, not to the one that replaces it
            copy.setData(7, MARKER_NATIVE if key in _native_keys else 0)
            session.nav.stopService()
            session.nav.playService(copy)
        return True
    if action not in ('play', 'lower', 'stop') or not _matches_playback(session, key) or (choice_id is not None and choice_id != _pending['id']):
        return False
    pending, _pending = _pending, None
    window, _window = _window, None
    if window:
        window.close(None)
    # A zap after opening the dialog never changes the newly selected service.
    current = session.nav.getCurrentlyPlayingServiceReference()
    if current is None or _key(current) != pending['key']:
        return False
    copy = None
    if action in ('play', 'lower') and ref.getData(7) == MARKER_NATIVE:
        _native_keys[key] = True
        while len(_native_keys) > 16:
            _native_keys.pop(next(iter(_native_keys)))
    if action in ('play', 'lower'):
        if pending['data'].get('external'):
            try:
                copy = _external(session, ref, action == 'lower')
            except (ImportError, OSError) as error:
                print('[HdsSoftwareVideo] decoder process could not start: %s' % type(error).__name__)
                callback = pending.get('on_choice')
                if callback is not None:
                    callback('cancel', None)
                return False
        else:
            copy = _copy(ref)
            copy.setData(7, MARKER_LOW if action == 'lower' else MARKER)
    callback = pending.get('on_choice')
    if callback is not None and callback(action, copy) is False:
        if pending['data'].get('external') and _relay is not None:
            _relay.close()
        return False
    if remember:
        _remember(key, action)
    if action == 'stop':
        bridge = getattr(session.nav, '_hds_codec_bridge', None)
        if bridge is not None:
            bridge.decline(key)
    session.nav.stopService()
    if copy is not None:
        session.nav.playService(copy)
    return True


def ask_enabled():
    try:
        from Components.config import config
        return bool(config.usage.hds_video_software_intreaba.value)
    except (ImportError, AttributeError):
        return True


def _screen_taken():
    """A browser (HbbTV application) has the screen and the remote control: a question under it is neither seen nor answered."""
    browser = sys.modules.get('Plugins.Extensions.HdsNavigator.lansator')
    page = browser.activ() if browser is not None else None
    return page is not None and page.stare == browser.ARATAT


def propose(session, ref, info, verdict, on_choice=None):
    global _pending, _window
    if ref.type not in (4097, 5001, 5002) or ref.getData(7) not in _PLAIN:
        return False
    data = candidate(info, verdict)
    if data is None:
        return False
    if ref.type in (5001, 5002) or getattr(verdict, 'external', False):
        data['external'] = True
    try:
        import os.path
        if not os.path.exists('/usr/share/hdsatelit/software-video-codecs') or not os.path.exists('/usr/lib/gstreamer-1.0/libgstlibav.so'):
            return False
        if data.get('external') and not os.path.exists('/usr/libexec/hds-software-video'):
            return False
    except OSError:
        return False
    key = _key(ref)
    bridge = getattr(session.nav, '_hds_codec_bridge', None)
    if bridge is not None and bridge.declined_key == key:
        return False
    if _matches_playback(session, key):
        if on_choice is not None:
            _pending['on_choice'] = on_choice
        return True
    _load()
    if ask_enabled() and key not in _choices and _screen_taken():
        return False
    text = _t(N_('Placa receptorului nu are decodor pentru %s. Procesorul poate reda imaginea la 720p, dar redarea poate merge sacadat. Alegi să o redai așa?')) % data['format']
    if _window:
        _window.close(None)
        _window = None
    prompt_id = secrets.token_hex(8)
    _pending = {'key': key, 'data': data, 'text': text, 'id': prompt_id, 'on_choice': on_choice,
        'generation': getattr(bridge, 'generation', None)}
    action = _choices.get(_pending['key'])
    if action:
        return choose(session, action)
    if not ask_enabled():
        return choose(session, 'play')
    from Screens.ChoiceBox import ChoiceBox
    def selected(answer):
        global _pending, _window
        if not _pending or _pending['id'] != prompt_id:
            return
        _window = None
        if answer is None:
            callback = _pending.get('on_choice')
            _pending = None
            if callback is not None:
                callback('cancel', None)
            return
        action, remember = answer[1]
        choose(session, action, remember, choice_id=prompt_id)
    choices = [(_t(N_('Redă așa, sacadat')), ('play', False)),
        (_t(N_('Redă așa și ține minte pentru acest canal')), ('play', True)),
        (_t(N_('Nu reda canalul')), ('stop', False)),
        (_t(N_('Nu reda și ține minte pentru acest canal')), ('stop', True)),
        (_t(N_('Redă la rezoluție mai mică (576p)')), ('lower', False)),
        (_t(N_('Redă la 576p și ține minte pentru acest canal')), ('lower', True))]

    def show():
        global _window
        _window = session.openWithCallback(selected, ChoiceBox, title=text, list=choices, selection=2)

    # A probe can finish between Session.close and processDelay. Closing the
    # previous choice above can itself create that gap.
    if hasattr(session, 'in_exec'):
        from Components.HdsDeschidereAmanata import poateDeschide
        if not poateDeschide(session):
            _defer_choice(session, ref.toString(), prompt_id, show, selected, getattr(verdict, 'external', False))
            return True
    show()
    return True


def _defer_choice(session, serial, prompt_id, show, selected, probe):
    from Components.HdsDeschidereAmanata import INCERCARI, PAS_MS, poateDeschide
    from enigma import eTimer, iServiceInformation

    bridge = getattr(session.nav, '_hds_codec_bridge', None)
    generation = _pending['generation']
    attempts = 0

    def retry():
        nonlocal attempts
        # A web answer or a newer offer supersedes this TV prompt.
        if not _pending or _pending['id'] != prompt_id or 'timer' not in _pending:
            return
        timer = _pending.pop('timer')
        current = session.nav.getCurrentlyPlayingServiceReference()
        if current is None or current.toString() != serial or (bridge is not None and bridge.generation != generation):
            selected(None)
            return
        if not poateDeschide(session):
            attempts += 1
            if attempts >= INCERCARI:
                selected(None)
            else:
                _pending['timer'] = timer
                timer.start(PAS_MS, True)
            return
        if probe and _pending['on_choice'] is None:
            service = session.nav.getCurrentService()
            info = service and service.info()
            if info is not None and info.getInfo(iServiceInformation.sVideoWidth) > 0:
                selected(None)
                return
        show()

    timer = _pending['timer'] = eTimer()
    timer.callback.append(retry)
    timer.start(PAS_MS, True)


def watch(session):
    nav = session.nav
    if not hasattr(nav, '_hds_video_last_ref'):
        from enigma import iPlayableService
        nav._hds_video_last_ref = nav.getCurrentlyPlayingServiceReference()
        nav._hds_video_previous_ref = None
        def remember_channel(event):
            if event != iPlayableService.evStart:
                return
            current = _started_ref(nav)
            if current is None or current.getData(7) in MARKERS:
                return
            last = nav._hds_video_last_ref
            if last is not None and _key(last) != _key(current):
                nav._hds_video_previous_ref = _source_copy(last)
            nav._hds_video_last_ref = _source_copy(current)
        nav.event.append(remember_channel)
    if not hasattr(session.nav, '_hds_codec_bridge'):
        from Components.HdsCodecBridge import Bridge
        session.nav._hds_codec_bridge = Bridge(session)
