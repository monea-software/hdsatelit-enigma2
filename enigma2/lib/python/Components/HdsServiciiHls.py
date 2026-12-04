# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""HLS with fMP4 segments (CMAF) as one static DASH manifest for the native player.

The native player and its license path read DASH only (manifest.mpd). Services
that publish their films as HLS for Widevine (fMP4 segments, SAMPLE-AES-CTR or
SAMPLE-AES with the Widevine KEYFORMAT) are described here as DASH: one video
rendition within the height limit, one audio rendition of its group, and each
discontinuity as its own period, with the decode time read from the segments.
MPEG-TS segments, live playlists and playlists without Widevine are refused
with a clear message instead of a black screen.
"""
import base64
import re
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
from Components.HdsServiciiRedare import Error, address

WIDEVINE = "urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed"
WIDEVINE_ID = bytes.fromhex("edef8ba979d64acea3c827dcd51d21ed")
NS = "urn:mpeg:dash:schema:mpd:2011"
CENC = "urn:mpeg:cenc:2013"
MAX_PLAYLIST = 4 * 1024 * 1024
MAX_SEGMENTS = 8000
MAX_PERIODS = 16
PROBE = 65536
SEGMENT = 32 * 1024 * 1024
VIDEO = ("avc1", "avc3")
_ATTRIBUTE = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)(?:,|$)')
_RANGE = re.compile(r"([0-9]{1,15})(?:@([0-9]{1,15}))?\Z")


def N_(text):
    return text


def attributes(text):
    result = {}
    for match in _ATTRIBUTE.finditer(text):
        value = match.group(2)
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]
        result[match.group(1)] = value
    return result


def lines(body):
    try:
        text = body.decode("utf-8-sig")
    except UnicodeError:
        raise Error(N_("Serviciul nu a trimis o listă HLS validă.")) from None
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    if not rows or rows[0] != "#EXTM3U":
        raise Error(N_("Serviciul nu a trimis o listă HLS validă."))
    return rows


def byte_range(value, previous_end=0):
    """'length[@offset]' -> (first, last) inclusive."""
    match = _RANGE.fullmatch(value or "")
    if not match or int(match[1]) <= 0:
        raise Error(N_("Serviciul nu a trimis o listă HLS validă."))
    start = int(match[2]) if match[2] is not None else previous_end
    return start, start + int(match[1]) - 1


def master(body, url):
    """Variants and renditions, or None when the body is already a media playlist."""
    variants, media, pending = [], [], None
    for line in lines(body):
        if line.startswith("#EXTINF:") or line.startswith("#EXT-X-TARGETDURATION:"):
            return None
        if line.startswith("#EXT-X-STREAM-INF:"):
            pending = attributes(line[len("#EXT-X-STREAM-INF:"):])
        elif line.startswith("#EXT-X-MEDIA:"):
            value = attributes(line[len("#EXT-X-MEDIA:"):])
            if value.get("URI"):
                value["URI"] = address(urljoin(url, value["URI"]))
            media.append(value)
        elif not line.startswith("#") and pending is not None:
            pending["URI"] = address(urljoin(url, line))
            variants.append(pending)
            pending = None
    return variants, media


def pssh_box(key):
    """The Widevine pssh box of an EXT-X-KEY data URI (full box or bare data)."""
    uri = key.get("URI", "")
    if not uri.startswith("data:") or ";base64," not in uri:
        raise Error(N_("Serviciul nu a trimis datele de licență ale filmului."))
    try:
        data = base64.b64decode(uri.split(";base64,", 1)[1], validate=True)
    except ValueError:
        raise Error(N_("Serviciul nu a trimis datele de licență ale filmului.")) from None
    if len(data) >= 32 and data[4:8] == b"pssh" and int.from_bytes(data[:4], "big") == len(data):
        if data[12:28] != WIDEVINE_ID:
            raise Error(N_("Serviciul nu a trimis datele de licență ale filmului."))
        return data
    if not 0 < len(data) <= 16384:
        raise Error(N_("Serviciul nu a trimis datele de licență ale filmului."))
    body = bytes(4) + WIDEVINE_ID + len(data).to_bytes(4, "big") + data
    return (len(body) + 8).to_bytes(4, "big") + b"pssh" + body


def key_id(value):
    value = (value or "").lower()
    value = value[2:] if value.startswith("0x") else value
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        return None
    return "%s-%s-%s-%s-%s" % (value[:8], value[8:12], value[12:16], value[16:20], value[20:])


def playlist(body, url):
    """Sections of fMP4 segments, split at EXT-X-DISCONTINUITY."""
    sections, segments = [], []
    keys, init, duration, span, ends = {}, None, None, None, {}
    ended = False
    for line in lines(body):
        if line.startswith("#EXTINF:"):
            try:
                duration = float(line[len("#EXTINF:"):].split(",", 1)[0])
            except ValueError:
                raise Error(N_("Serviciul nu a trimis o listă HLS validă.")) from None
            if not 0 < duration <= 600:
                raise Error(N_("Serviciul nu a trimis o listă HLS validă."))
        elif line.startswith("#EXT-X-BYTERANGE:"):
            span = line[len("#EXT-X-BYTERANGE:"):]
        elif line.startswith("#EXT-X-MAP:"):
            value = attributes(line[len("#EXT-X-MAP:"):])
            if not value.get("URI"):
                raise Error(N_("Serviciul nu a trimis o listă HLS validă."))
            init = (address(urljoin(url, value["URI"])), byte_range(value["BYTERANGE"]) if value.get("BYTERANGE") else None)
        elif line.startswith("#EXT-X-KEY:"):
            value = attributes(line[len("#EXT-X-KEY:"):])
            method = value.get("METHOD", "NONE")
            if method == "NONE":
                keys = {}
            else:
                keys[value.get("KEYFORMAT", "identity").lower()] = dict(value, METHOD=method)
        elif line == "#EXT-X-DISCONTINUITY":
            if segments:
                sections.append(segments)
                segments = []
        elif line == "#EXT-X-ENDLIST":
            ended = True
        elif not line.startswith("#"):
            if duration is None:
                raise Error(N_("Serviciul nu a trimis o listă HLS validă."))
            if init is None:
                raise Error(N_("Filmul vine în segmente MPEG-TS; pe receptor merge aici numai formatul fMP4."))
            target = address(urljoin(url, line))
            limits = None
            if span is not None:
                limits = byte_range(span, ends.get(target, 0))
                ends[target] = limits[1] + 1
            protection = None
            if keys:
                widevine = keys.get(WIDEVINE)
                if widevine is None:
                    raise Error(N_("Filmul are o protecție pe care receptorul nu o poate folosi."))
                if widevine["METHOD"] not in ("SAMPLE-AES-CTR", "SAMPLE-AES"):
                    raise Error(N_("Filmul are o protecție pe care receptorul nu o poate folosi."))
                protection = {"scheme":"cenc" if widevine["METHOD"] == "SAMPLE-AES-CTR" else "cbcs",
                    "pssh":pssh_box(widevine), "kid":key_id(widevine.get("KEYID"))}
            if segments and segments[-1]["init"] != init:
                # A new initialization belongs to a new part, marked by EXT-X-DISCONTINUITY.
                raise Error(N_("Filmul are o structură pe care receptorul nu o poate reda încă."))
            segments.append({"url":target, "range":limits, "duration":duration, "init":init, "protection":protection})
            if sum(len(x) for x in sections) + len(segments) > MAX_SEGMENTS:
                raise Error(N_("Filmul are prea multe segmente."))
            duration, span = None, None
    if not ended:
        raise Error(N_("Transmisiunile în direct HLS nu sunt încă pregătite pe receptor."))
    if segments:
        sections.append(segments)
    if not sections:
        raise Error(N_("Serviciul nu a trimis o listă HLS validă."))
    if len(sections) > MAX_PERIODS:
        raise Error(N_("Filmul are prea multe părți separate."))
    return sections


def boxes(data, start=0, end=None):
    end = len(data) if end is None else end
    position = start
    while position + 8 <= end:
        size, header = int.from_bytes(data[position:position + 4], "big"), 8
        if size == 1:
            if position + 16 > end:
                return
            size, header = int.from_bytes(data[position + 8:position + 16], "big"), 16
        elif size == 0:
            size = end - position
        if size < header:
            return
        yield data[position + 4:position + 8], position + header, min(position + size, end)
        position += size


def child(data, start, end, path):
    for kind, inner, stop in boxes(data, start, end):
        if kind == path[0]:
            return (inner, stop) if len(path) == 1 else child(data, inner, stop, path[1:])
    return None


def timescale(init):
    found = child(init, 0, len(init), (b"moov", b"trak", b"mdia", b"mdhd"))
    if not found:
        raise Error(N_("Serviciul a trimis un început de film fără informații de timp."))
    inner, stop = found
    offset = inner + (20 if init[inner] == 1 else 12)
    if offset + 4 > stop:
        raise Error(N_("Serviciul a trimis un început de film fără informații de timp."))
    value = int.from_bytes(init[offset:offset + 4], "big")
    if not 0 < value <= 10000000:
        raise Error(N_("Serviciul a trimis un început de film fără informații de timp."))
    return value


def decode_time(segment):
    found = child(segment, 0, len(segment), (b"moof", b"traf", b"tfdt"))
    if not found:
        return 0
    inner, stop = found
    size = 8 if segment[inner] == 1 else 4
    if inner + 4 + size > stop:
        return 0
    return int.from_bytes(segment[inner + 4:inner + 4 + size], "big")


def fetch(transport, target):
    """The first bytes of an init or media segment (a server without ranges sends it whole)."""
    url, span = target
    first, last = (span[0], min(span[1], span[0] + PROBE - 1)) if span else (0, PROBE - 1)
    return transport.get(url, "bytes=%d-%d" % (first, last), limit=SEGMENT)[1][:PROBE]


def timeline(transport, section):
    """(timescale, first decode time, durations in that timescale) of one section."""
    first = section[0]
    scale = timescale(fetch(transport, first["init"]))
    start = decode_time(fetch(transport, (first["url"], first["range"])))
    return scale, start, [max(1, round(row["duration"] * scale)) for row in section]


def _q(name, ns=NS):
    return "{%s}%s" % (ns, name)


def _duration(seconds):
    return "PT%.3fS" % max(0.0, seconds)


def _protection(parent, protection):
    if not protection:
        return
    node = ET.SubElement(parent, _q("ContentProtection"), {"schemeIdUri":"urn:mpeg:dash:mp4protection:2011",
        "value":protection["scheme"]})
    if protection["kid"]:
        node.set(_q("default_KID", CENC), protection["kid"])
    node = ET.SubElement(parent, _q("ContentProtection"), {"schemeIdUri":WIDEVINE})
    ET.SubElement(node, _q("pssh", CENC)).text = base64.b64encode(protection["pssh"]).decode("ascii")


def _segment_list(parent, section, scale, start, durations):
    # One constant @duration, the most frequent segment length, never a SegmentTimeline:
    # the legacy dashdemux of the receivers (gst-plugins-bad 1.28, under playbin v2)
    # restarts the timestamps at every segment of a SegmentList that has a timeline
    # (measured on the SF8008 rootfs: 3.96 s at most for a 12 s film, 2 restarts),
    # while @duration keeps them continuous (11.96 s). The decoded times come from tfdt.
    common = max(set(durations), key=lambda value: (durations.count(value), value))
    listing = ET.SubElement(parent, _q("SegmentList"), {"timescale":str(scale), "duration":str(common),
        "presentationTimeOffset":str(start)})
    init_url, init_span = section[0]["init"]
    node = ET.SubElement(listing, _q("Initialization"), {"sourceURL":init_url})
    if init_span:
        node.set("range", "%d-%d" % init_span)
    for row in section:
        node = ET.SubElement(listing, _q("SegmentURL"), {"media":row["url"]})
        if row["range"]:
            node.set("mediaRange", "%d-%d" % row["range"])


def _codec(codecs, kinds):
    return next((value.strip() for value in codecs.split(",") if value.strip().split(".")[0] in kinds), "")


def choose(variants, media, max_height=None, language=""):
    """The best video variant within the limit and the audio rendition of its group."""
    usable = []
    for row in variants:
        codecs = row.get("CODECS", "")
        video = _codec(codecs, VIDEO)
        try:
            width, height = (int(x) for x in row.get("RESOLUTION", "0x0").lower().split("x", 1))
            bandwidth = int(row.get("BANDWIDTH", "0"))
        except ValueError:
            continue
        if not video or row.get("VIDEO-RANGE", "SDR") != "SDR" or (max_height and height > max_height):
            continue
        aac = _codec(codecs, ("mp4a",))
        usable.append(((height, bool(aac), bandwidth), row, video, width, height, bandwidth))
    if not usable:
        raise Error(N_("Serviciul nu a trimis o variantă de film pe care receptorul o poate reda."))
    _rank, row, video, width, height, bandwidth = max(usable, key=lambda item: item[0])
    audio = None
    group = row.get("AUDIO")
    if group:
        options = [x for x in media if x.get("TYPE") == "AUDIO" and x.get("GROUP-ID") == group and x.get("URI")]
        if options:
            prefix = (language or "")[:2].lower()
            audio = max(options, key=lambda x: (bool(prefix) and x.get("LANGUAGE", "").lower().startswith(prefix),
                x.get("DEFAULT") == "YES", -options.index(x)))
    audio_codec = _codec(row.get("CODECS", ""), ("mp4a", "ec-3", "ac-3"))
    return {"uri":row["URI"], "codecs":video, "width":width, "height":height, "bandwidth":bandwidth,
        "audio":audio, "audio_codecs":audio_codec}


def manifest(transport, url, max_height=None, language=""):
    """Fetch the HLS playlists through the playback transport and return (mpd bytes, base url)."""
    _status, body, _meta, final = transport.get(address(url), limit=MAX_PLAYLIST)
    parsed = master(body, final)
    if parsed is None:
        video_sections, choice = playlist(body, final), {"uri":final, "codecs":"", "width":0, "height":0,
            "bandwidth":0, "audio":None, "audio_codecs":""}
    else:
        choice = choose(parsed[0], parsed[1], max_height, language)
        _status, body, _meta, final = transport.get(choice["uri"], limit=MAX_PLAYLIST)
        video_sections = playlist(body, final)
    audio_sections = None
    if choice["audio"]:
        _status, body, _meta, final = transport.get(choice["audio"]["URI"], limit=MAX_PLAYLIST)
        audio_sections = playlist(body, final)
        if len(audio_sections) != len(video_sections):
            raise Error(N_("Sunetul și imaginea filmului nu au aceleași părți."))
    root = ET.Element(_q("MPD"), {"type":"static", "profiles":"urn:mpeg:dash:profile:isoff-main:2011", "minBufferTime":"PT2S"})
    total = 0.0
    for index, section in enumerate(video_sections):
        seconds = sum(row["duration"] for row in section)
        period = ET.SubElement(root, _q("Period"), {"id":str(index), "start":_duration(total), "duration":_duration(seconds)})
        total += seconds
        streams = [("video", section, choice)]
        if audio_sections:
            streams.append(("audio", audio_sections[index], choice["audio"]))
        for kind, rows, info in streams:
            scale, start, durations = timeline(transport, rows)
            group = ET.SubElement(period, _q("AdaptationSet"), {"contentType":kind, "mimeType":kind + "/mp4",
                "segmentAlignment":"true"})
            if kind == "audio" and info.get("LANGUAGE"):
                group.set("lang", info["LANGUAGE"][:16])
            _protection(group, next((row["protection"] for row in rows if row["protection"]), None))
            attrs = {"id":kind + str(index), "bandwidth":str(choice["bandwidth"] or 1000000) if kind == "video" else "128000"}
            if kind == "video":
                if choice["codecs"]:
                    attrs["codecs"] = choice["codecs"]
                if choice["width"]:
                    attrs.update(width=str(choice["width"]), height=str(choice["height"]))
            elif choice["audio_codecs"]:
                attrs["codecs"] = choice["audio_codecs"]
            representation = ET.SubElement(group, _q("Representation"), attrs)
            _segment_list(representation, rows, scale, start, durations)
    root.set("mediaPresentationDuration", _duration(total))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), final
