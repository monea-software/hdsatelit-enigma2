# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Direct HTML applications signalled by a DVB-I RelatedMaterial, shared by TV and web."""
import hashlib
from urllib.parse import unquote, urljoin, urlsplit


def _name(element):
    return element.tag.rsplit('}', 1)[-1]


def _http(value, base=''):
    if not isinstance(value, str) or len(value) > 2048:
        return ''
    value = urljoin(base, value.strip())
    try:
        parts = urlsplit(value)
        return value if parts.scheme in ('http', 'https') and parts.hostname and not parts.username and not parts.password else ''
    except ValueError:
        return ''


def din_element(service, instance, base=''):
    """ETSI TS 103 770 linked HTML, restricted to the selected IP instance and service metadata."""
    result = []
    def walk(element):
        if _name(element) == 'ServiceInstance' and element is not instance:
            return
        if _name(element) == 'RelatedMaterial':
            relation = next((x.get('href', '') for x in element.iter() if _name(x) == 'HowRelated'), '')
            if relation not in ('urn:dvb:metadata:cs:LinkedApplicationCS:2019:1.1',
                    'urn:dvb:metadata:cs:LinkedApplicationsCS:2019:1.1'):
                return
            for media in element.iter():
                if _name(media) not in ('MediaUri', 'MediaURI'):
                    continue
                if media.get('contentType', '').split(';', 1)[0].strip().lower() not in (
                        'text/html', 'application/xhtml+xml', 'application/vnd.hbbtv.xhtml+xml'):
                    continue
                url = _http(media.text or '', base)
                if url and url not in result and len(result) < 8:
                    result.append(url)
            return
        for child in element:
            walk(child)
    walk(service)
    return result


def din_info(info, constants, state=None):
    """Only the currently playing IP source can obtain its cached linked application."""
    try:
        serial = info.getInfoString(constants.sServiceref)
        fields = serial.split(':', 11)
        if int(fields[0]) not in (4097, 5001, 5002) or len(fields) < 11:
            return None
        source = unquote(fields[10])
        if not _http(source):
            return None
        if state is None:
            from Components import HdsDvbIDate
            urls = HdsDvbIDate.aplicatiiHbbtv(source)
        else:
            urls = state.get('hbbtv', {}).get(source, [])
        apps = []
        for url in urls[:8] if isinstance(urls, list) else ():
            if not _http(url):
                continue
            digest = hashlib.sha256(url.encode()).digest()
            apps.append({'org': int.from_bytes(digest[:4], 'big'), 'id': int.from_bytes(digest[4:6], 'big'),
                'cod': 2, 'prioritate': 0, 'vizibilitate': 3, 'legat': 1, 'nume': '', 'limba': '',
                'cale': '', 'profile': [], 'etichete': [], 'limite': [], 'varste': [],
                'transporturi': [{'protocol': 3, 'eticheta': 0, 'adrese': [url], 'extensii': []}]})
        return {'pid': -1, 'versiune': 0, 'aplicatii': apps, 'internet': True} if apps else None
    except (AttributeError, IndexError, TypeError, ValueError):
        return None
