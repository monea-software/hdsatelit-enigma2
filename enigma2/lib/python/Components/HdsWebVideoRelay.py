# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Keep a browser video in its page when the board cannot decode its format."""
import json
import subprocess
import threading
from urllib.parse import urlsplit

from Components.HdsSoftwareVideoRelay import PROBE, Relay, command, available_memory, low_memory_output


def profile(source):
    result = subprocess.run([PROBE, '-v', 'error', '-probesize', '1048576', '-analyzeduration', '1000000',
        '-select_streams', 'v:0', '-show_entries', 'stream=codec_name,width,height', '-of', 'json', source],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=False)
    if result.returncode:
        return None
    streams = json.loads(result.stdout).get('streams', [])
    return streams[0] if streams else None


def valid_source(source):
    if not isinstance(source, str) or len(source) > 16384 or any(c in source for c in '\r\n\x00'):
        return False
    try:
        parts = urlsplit(source)
        return parts.scheme in ('http', 'https') and bool(parts.hostname)
    except ValueError:
        return False


def thread_budget(info):
    height = int(info.get('height', 0))
    return '3' if 0 < height <= 1088 else '1'


class BrowserRelay:
    def __init__(self, dispatch):
        self.dispatch = dispatch
        self.relay = None
        self.generation = 0
        self.preparing = False

    def close(self):
        self.generation += 1
        self.preparing = False
        relay, self.relay = self.relay, None
        if relay is not None:
            relay.close()

    def status(self):
        relay = self.relay
        if relay is None:
            return {}
        code = relay.exit_code
        return {'code': code, 'memory': relay.memory_exhausted or code in (-9, 137),
            'height': relay.output_height}

    def prepare(self, source, done):
        if not valid_source(source) or self.preparing:
            done({})
            return
        self.close()
        self.preparing = True
        generation = self.generation

        def ready(info):
            if generation != self.generation:
                done({})
                return
            self.preparing = False
            if not info:
                done({})
                return
            height = int(info.get('height', 0))
            available = available_memory()
            lower = low_memory_output(height, available)
            args = command(source, lower, thread_budget(info))
            self.relay = Relay(source, lower, arguments=args)
            print('[HdsWebVideoRelay] codec=%s source-height=%d output=%dp' %
                (str(info.get('codec_name', ''))[:32], height, self.relay.output_height))
            done({'url': self.relay.url, 'height': self.relay.output_height})

        def probe():
            try:
                info = profile(source)
            except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
                info = None
            self.dispatch(ready, info)

        threading.Thread(target=probe, name='hds-browser-video', daemon=True).start()
