# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""A single local MPEG-TS stream, with the large decoder outside the interface."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from Components.HdsResursePC import pePC
import re
import secrets
import select
import subprocess
import threading

WRAPPER = '/usr/libexec/hds-software-video'
PROBE = '/usr/libexec/hds-software-probe'


def smaller_representation(source, target=576):
    """Select an existing smaller HLS/DASH representation without rewriting its URL or timeline."""
    try:
        result = subprocess.run([PROBE, '-v', 'error', '-probesize', '1048576', '-analyzeduration', '1000000',
            '-show_programs', '-show_entries',
            'stream=index,codec_type,width,height,bit_rate:program=program_id:program_stream=index,codec_type:format=format_name',
            '-of', 'json', source], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=15, check=False)
        if result.returncode or len(result.stdout) > 512 * 1024:
            return None
        data = json.loads(result.stdout)
        if not set(data.get('format', {}).get('format_name', '').split(',')) & {'hls', 'dash'}:
            return None
        videos = [s for s in data.get('streams', []) if s.get('codec_type') == 'video'
            and type(s.get('index')) is int and 0 <= s['index'] <= 4095
            and type(s.get('height')) is int and 0 < s['height'] <= 8192
            and type(s.get('width')) is int and 0 < s['width'] <= 8192]
        if len(videos) < 2:
            return None
        first = videos[0]
        smaller = [s for s in videos[1:] if s['height'] < first['height'] and s['width'] <= first['width']]
        if not smaller:
            return None
        below = [s for s in smaller if s['height'] <= target]
        chosen = max(below, key=lambda s: (s['height'], s['width'])) if below else min(smaller, key=lambda s: (s['height'], s['width']))
        audio = '0:a:0?'
        for program in data.get('programs', []):
            streams = program.get('streams', [])
            if any(s.get('index') == chosen['index'] for s in streams):
                indices = [s['index'] for s in streams if s.get('codec_type') == 'audio'
                    and type(s.get('index')) is int and 0 <= s['index'] <= 4095]
                if indices:
                    audio = '0:%d?' % indices[0]
                    break
        return {'video': '0:%d' % chosen['index'], 'audio': audio, 'height': chosen['height']}
    except (OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired):
        return None


def source_height(source):
    """Three decoder threads up to 1080p, one above it or when the size cannot be read.

    Measured on SF8008 (29.11): AVS3 2160p with three threads was stopped by the kernel for lack of memory (490 MB),
    while up to 1080p three threads are the fastest setting (see command). Reading a live DASH manifest with its first
    fragments took more than 7 s there (fragment retries), so the probe gets 15 s; the player waits 60 s for the relay."""
    try:
        result = subprocess.run([PROBE, '-v', 'error', '-probesize', '1048576', '-analyzeduration', '1000000',
            '-select_streams', 'v:0', '-show_entries', 'stream=height', '-of', 'csv=p=0', source],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=False)
        # The last number is the height: a decoder library may print its own text first (libuavs3d did on stdout).
        numbers = [int(word) for word in result.stdout.split() if word.isdigit()]
        height = numbers[-1] if result.returncode == 0 and numbers else 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        height = 0
    return height


def decoder_threads(source):
    height = source_height(source)
    return '3' if 0 < height <= 1088 else '1'


def available_memory(path='/proc/meminfo'):
    try:
        with open(path, encoding='ascii') as source:
            for line in source:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def low_memory_output(height, available):
    # VVC UHD was killed at 548 MiB RSS on SF8008. Leave 128 MiB to the interface and drivers.
    return not pePC() and height > 1088 and available is not None and available < 768 * 1024 * 1024


def command(source, lower=False, threads='3'):
    size = '1024:576' if lower else '1280:720'
    # Measured on SF8008 (29.11, DVB-I samples, 1080p25 to 720p MPEG-2): one decoder thread, bicubic scaling and one
    # encoder thread gave AVS3 0.41x and H.266 0.105x; three decoder threads (one core stays for the interface),
    # fast_bilinear and two encoder threads give 0.63x and 0.22x. The memory limit of the wrapper still applies.
    return [WRAPPER, '-hide_banner', '-nostdin', '-loglevel', 'error',
        '-threads', threads, '-i', source, '-map', '0:v:0', '-map', '0:a:0?',
        '-sn', '-dn', '-vf', 'scale=' + size + ':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=fast_bilinear,format=yuv420p',
        '-c:v', 'mpeg2video', '-threads:v', '2', '-r', '25', '-b:v', '3500k', '-bf', '0',
        '-af', 'aresample=48000', '-c:a', 'mp2', '-ac', '2', '-ar', '48000', '-b:a', '192k',
        '-max_muxing_queue_size', '128', '-f', 'mpegts', 'pipe:1']


class Relay:
    def __init__(self, source, lower=False, arguments=None):
        self.arguments = command(source, lower) if arguments is None else list(arguments)
        # The decoder threads follow the stream size, read in the request thread, never in the interface.
        self._source = source if arguments is None else None
        self._lower = bool(lower)
        self._path = '/' + secrets.token_urlsafe(24) + '/video.ts'
        self._closed = threading.Event()
        self._busy = threading.Lock()
        self._process_lock = threading.Lock()
        self._process = None
        self.exit_code = None
        self.diagnostic = ''
        # Called from the request thread with the exit code when the decoder stops by itself.
        self.on_failure = None
        self.on_prepared = None
        self.output_height = 576 if lower else 720
        self.memory_exhausted = False
        self._failed = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.0'

            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path != owner._path or owner._closed.is_set() or owner._failed:
                    self.send_error(404)
                    return
                # A player that reconnects (souphttpsrc after its 15 s timeout) may arrive while the previous child is
                # still being stopped; measured on SF8008 this gave "http-503" instead of a restart. Wait briefly.
                if not owner._busy.acquire(timeout=1.5):
                    self.send_error(503)
                    return
                process = None
                sent = False
                try:
                    if owner._source is not None:
                        selection = smaller_representation(owner._source) if owner._lower else None
                        if selection is not None:
                            maps = [i + 1 for i, value in enumerate(owner.arguments) if value == '-map']
                            owner.arguments[maps[0]] = selection['video']
                            owner.arguments[maps[1]] = selection['audio']
                            height = selection['height']
                            print('[HdsSoftwareVideo] smaller adaptive representation: %dp' % height)
                        else:
                            height = source_height(owner._source)
                        threads = '3' if 0 < height <= 1088 else '1'
                        owner.arguments[owner.arguments.index('-threads') + 1] = threads
                        if low_memory_output(height, available_memory()):
                            index = owner.arguments.index('-vf') + 1
                            owner.arguments[index] = owner.arguments[index].replace('1280:720', '1024:576')
                            owner.output_height = 576
                            if owner.on_prepared is not None:
                                owner.on_prepared(owner.output_height)
                        owner._source = None
                    with owner._process_lock:
                        if owner._closed.is_set():
                            return
                        process = subprocess.Popen(owner.arguments, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
                        owner._process = process
                    errors = threading.Thread(target=owner._errors, args=(process,), daemon=True)
                    errors.start()
                    threading.Thread(target=owner._memory_guard, args=(process,), daemon=True).start()
                    self.send_response(200)
                    self.send_header('Content-Type', 'video/MP2T')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    while not owner._closed.is_set():
                        readable, _, _ = select.select([process.stdout, self.connection], [], [], .5)
                        if self.connection in readable:
                            # A media reader sends no more requests on this connection.
                            break
                        if process.stdout in readable:
                            data = os.read(process.stdout.fileno(), 64 * 1024)
                            if not data:
                                break
                            self.wfile.write(data)
                            self.wfile.flush()
                            sent = True
                except (OSError, ValueError):
                    pass
                finally:
                    if process is not None:
                        owner._finish(process, sent, errors)
                    owner._busy.release()

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.url = 'http://127.0.0.1:%d%s' % (self.server.server_port, self._path)
        self.thread = threading.Thread(target=self.server.serve_forever,
            kwargs={'poll_interval': .1}, name='hds-software-video', daemon=True)
        self.thread.start()

    def _errors(self, process):
        tail = b''
        try:
            while True:
                data = process.stderr.read(1024)
                if not data:
                    break
                tail = (tail + data)[-8192:]
        except (OSError, ValueError):
            pass
        finally:
            process.stderr.close()
        text = tail.decode('utf-8', 'replace')
        self.diagnostic = re.sub(r'\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s]+', '<adresa>', text)[-2048:]

    def _memory_guard(self, process):
        if pePC():
            return
        # Scaling reduces the encoder's buffers, but the source decoder still needs its full frames.
        # Stop that child before it consumes the memory needed by enigma2 or the native drivers.
        while not self._closed.wait(.25) and process.poll() is None:
            available = available_memory()
            if available is not None and available < 96 * 1024 * 1024:
                try:
                    with open('/proc/%d/status' % process.pid, encoding='ascii') as status:
                        rss = next((int(line.split()[1]) * 1024 for line in status if line.startswith('VmRSS:')), 0)
                    if rss >= 192 * 1024 * 1024:
                        self.memory_exhausted = True
                        print('[HdsSoftwareVideo] memory guard: available=%d KiB, child=%d KiB' %
                            (available // 1024, rss // 1024))
                        process.kill()
                        return
                except (OSError, ValueError, ProcessLookupError):
                    return

    def _finish(self, process, sent=True, errors=None):
        stopped = False
        if process.poll() is None:
            try:
                process.wait(timeout=.1)
            except subprocess.TimeoutExpired:
                stopped = True
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
        process.wait()
        if errors is not None:
            errors.join(timeout=.5)
        process.stdout.close()
        with self._process_lock:
            if self._process is process:
                self._process = None
        self.exit_code = process.returncode
        if self.exit_code and (not stopped or not sent) and not self._closed.is_set() and not self._failed:
            self._failed = True
            print('[HdsSoftwareVideo] decoder process exited: %d' % self.exit_code)
            callback = self.on_failure
            if callback is not None:
                try:
                    memory_error = self.memory_exhausted or any(word in self.diagnostic.lower()
                        for word in ('cannot allocate memory', 'out of memory', 'memory allocation failed'))
                    callback(-9 if memory_error else self.exit_code)
                except Exception as error:
                    print('[HdsSoftwareVideo] failure notice: %s' % type(error).__name__)

    def close(self):
        if self._closed.is_set():
            return
        self._closed.set()
        with self._process_lock:
            process = self._process
            if process is not None and process.poll() is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
        # Shutdown and waiting for the child never block the receiver event loop.
        threading.Thread(target=self._close, name='hds-software-video-close', daemon=True).start()

    def _close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
