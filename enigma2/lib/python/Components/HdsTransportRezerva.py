# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Temporary HTTPS routes. The public package mirror never handles private services."""
import http.client
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener, urlopen

PRINCIPAL = 'stb.hdsatelit.com'
REZERVA = 'r.hdsatelit.com'
GITHUB = 'https://raw.githubusercontent.com/monea-software/hdsatelit-feed/main'
_PUBLIC = re.compile(r'/feed/(?:public/[0-9]+\.[0-9]+\.[0-9]+|externe/feed-070)'
                     r'(?:/[a-zA-Z0-9][a-zA-Z0-9._+~-]*){1,2}/?')
PASTRARE_S = 300
_stari = {}
_lacat = threading.Lock()
_ASISTENTA = ('', 'inregistreaza', 'stare', 'cereri', 'raspuns', 'raspuns-bucata', 'durata', 'inchide')


def adrese_directe(gazda, port):
    """Authorized transport IP; HTTPS identity remains the RESERVE, not the IP.

    IPv6 is taken from the same host's AAAA record. We do not invent an IPv6 address and do
    not accept addresses sent by the server. The certificate is verified on every TLS connection.
    """
    if gazda != REZERVA or port != 443:
        return []
    import socket
    return [(socket.AF_INET, socket.SOCK_STREAM, 0, '', ('167.235.202.179', 443))]


def serviciu(adresa):
    try:
        p = urlsplit(adresa)
        if (p.scheme != 'https' or p.netloc != PRINCIPAL or p.fragment or
                '%' in p.path or '\\' in p.path or any(x in ('.', '..') for x in p.path.split('/'))):
            return ''
        if p.path.startswith(('/feed/public/', '/feed/externe/feed-070/', '/extensii/public/')):
            return 'feed'
        if p.path.startswith('/asistenta/v1/') and p.path[len('/asistenta/v1/'):] in _ASISTENTA:
            return 'asistenta'
    except (ValueError, TypeError):
        pass
    return ''


def github(adresa):
    """Map only plain public feed paths, never queries, credentials or other services."""
    if serviciu(adresa) == 'feed':
        path = urlsplit(adresa).path
        if _PUBLIC.fullmatch(path) and adresa == 'https://' + PRINCIPAL + path:
            return GITHUB + path
    return ''


def activeaza_github():
    with _lacat:
        _stari['github'] = (0, time.monotonic() + PASTRARE_S)


def _rezerva(adresa):
    p = urlsplit(adresa)
    return urlunsplit((p.scheme, REZERVA, p.path, p.query, ''))


def canonica(adresa):
    if isinstance(adresa, str) and adresa.startswith(GITHUB + '/'):
        tinta = 'https://' + PRINCIPAL + adresa[len(GITHUB):]
        if github(tinta) == adresa:
            return tinta
    try:
        p = urlsplit(adresa)
    except (ValueError, TypeError):
        return adresa
    if p.scheme == 'https' and p.netloc == REZERVA:
        tinta = urlunsplit((p.scheme, PRINCIPAL, p.path, p.query, p.fragment))
        if serviciu(tinta):
            return tinta
    return adresa


def adresa(canonica, permite_github=True):
    cheie = serviciu(canonica)
    with _lacat:
        pana = _stari.get(cheie, (0, 0))[1] if cheie else 0
        oglinda = _stari.get('github', (0, 0))[1]
    if permite_github and cheie == 'feed' and oglinda > time.monotonic():
        tinta = github(canonica)
        if tinta:
            return tinta
    return _rezerva(canonica) if pana > time.monotonic() else canonica


def ratat(canonica):
    cheie = serviciu(canonica)
    if not cheie:
        return
    with _lacat:
        n, pana = _stari.get(cheie, (0, 0))
        if pana > time.monotonic():
            return
        n = min(n + 1, 2)
        _stari[cheie] = (n, time.monotonic() + PASTRARE_S if n >= 2 else 0)
        if n == 2:
            print('[HdsTransportRezerva] %s: doua caderi, folosesc rezerva HTTPS pentru %d s' % (cheie, PASTRARE_S))


def reusit(canonica):
    with _lacat:
        _stari.pop(serviciu(canonica), None)


def cod_cazut(cod):
    return cod in (0, 403) or cod >= 500


def _exceptie_retea(e):
    if isinstance(e, HTTPError):
        return cod_cazut(e.code)
    return isinstance(e, (OSError, URLError, http.client.HTTPException))


def _rezervaCazuta(canonica):
    # An inactive or unavailable reserve does not keep the receiver away from the
    # primary for five minutes. The next normal request probes the primary again.
    with _lacat:
        cheie = serviciu(canonica)
        if cheie == 'feed':
            _stari.pop('github', None)
        n, _pana = _stari.get(cheie, (0, 0))
        _stari[cheie] = (n, 0)


def _peRezerva(canonica, tinta, operatie, esec, oglinda):
    try:
        rezultat = operatie(tinta)
    except Exception as e:
        if not (_exceptie_retea(e) or isinstance(e, HTTPError) and e.code == 404):
            raise
        _rezervaCazuta(canonica)
        if not oglinda or tinta != _rezerva(canonica):
            raise
    else:
        if esec is None or not esec(rezultat):
            return rezultat
        _rezervaCazuta(canonica)
        if not oglinda or tinta != _rezerva(canonica):
            return rezultat
    # Only public GETs opt in. Repeat the entire transfer, never an install or POST.
    rezultat = operatie(oglinda)
    if esec is None or not esec(rezultat):
        activeaza_github()
    return rezultat


def executa(canonica, operatie, esec=None, repetabil=True, confirma=True, public=False):
    """Run the ENTIRE operation. An ambiguous POST is not retransmitted in the same call.

    The caller closes the response before returning and recreates the partial file
    on every attempt. Signature/checksum errors are verified AFTER transport.
    """
    oglinda = github(canonica) if public and repetabil else ''
    tinta = adresa(canonica, bool(oglinda))
    if tinta != canonica:
        return _peRezerva(canonica, tinta, operatie, esec, oglinda)
    try:
        rezultat = operatie(tinta)
    except Exception as e:
        if tinta != canonica or not serviciu(canonica):
            raise
        if not _exceptie_retea(e):
            reusit(canonica)
            raise
        ratat(canonica)
        tinta = adresa(canonica, bool(oglinda))
        if repetabil and tinta != canonica:
            return _peRezerva(canonica, tinta, operatie, esec, oglinda)
        raise
    if tinta == canonica and serviciu(canonica):
        if esec is not None and esec(rezultat):
            ratat(canonica)
            tinta = adresa(canonica, bool(oglinda))
            if repetabil and tinta != canonica:
                return _peRezerva(canonica, tinta, operatie, esec, oglinda)
        elif confirma:
            reusit(canonica)
    return rezultat


def verifica_lungime(raspuns, cititi, plafon):
    """Limited reading does not always raise IncompleteRead on premature EOF."""
    antete = getattr(raspuns, 'headers', None)
    lungime = antete.get('Content-Length') if antete is not None else None
    try:
        asteptati = int(lungime)
    except (TypeError, ValueError):
        return
    if cititi < min(asteptati, plafon):
        raise http.client.IncompleteRead(b'', asteptati - cititi)


def redirect_permis(vechi, nou):
    if vechi.startswith(GITHUB + '/'):
        return False
    p, q = urlsplit(vechi), urlsplit(nou)
    if p.hostname not in (PRINCIPAL, REZERVA):
        return True
    canonica = urlunsplit(('https', PRINCIPAL, q.path, q.query, q.fragment))
    return q.scheme == 'https' and q.netloc == p.netloc and bool(serviciu(canonica))


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not redirect_permis(req.full_url, newurl):
            raise HTTPError(req.full_url, code, 'redirectionare in afara serviciului', headers, fp)
        return HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def deschide(cerere, timeout, opener=urlopen):
    if cerere.full_url.startswith(GITHUB + '/'):
        # Drop installation counters and any host-specific authentication.
        from urllib.request import Request
        cerere = Request(cerere.full_url, headers={k: v for k, v in cerere.header_items()
                          if k.lower() in ('user-agent', 'accept', 'cache-control')})
    # Probe injection remains; in production, the TLS context is the one verified by default.
    if opener is not urlopen:
        return opener(cerere, timeout=timeout)
    return build_opener(_Redirect()).open(cerere, timeout=timeout)
