# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Rezerva de transport HTTPS pentru serviciile proprii ale receptorului.

URL-urile canonice, sesiunile si verificarea pachetelor raman la apelant. Numai
gazda transportului se schimba, dupa doua caderi consecutive, pentru cinci minute.
Fara descoperirea unor servere din raspunsuri si fara schimbarea surselor de pe disc.
"""
import http.client
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener, urlopen

PRINCIPAL = 'stb.hdsatelit.com'
REZERVA = 'r.hdsatelit.com'
PASTRARE_S = 300
_stari = {}
_lacat = threading.Lock()
_ASISTENTA = ('', 'inregistreaza', 'stare', 'cereri', 'raspuns', 'durata', 'inchide')


def adrese_directe(gazda, port):
    """IP de transport autorizat; identitatea HTTPS ramane REZERVA, nu IP-ul.

    IPv6 se ia din AAAA al aceleiasi gazde. Nu inventam o adresa IPv6 si nu
    acceptam adrese trimise de server. Certificatul este verificat la fiecare TLS.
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


def _rezerva(adresa):
    p = urlsplit(adresa)
    return urlunsplit((p.scheme, REZERVA, p.path, p.query, ''))


def canonica(adresa):
    try:
        p = urlsplit(adresa)
    except (ValueError, TypeError):
        return adresa
    if p.scheme == 'https' and p.netloc == REZERVA:
        tinta = urlunsplit((p.scheme, PRINCIPAL, p.path, p.query, p.fragment))
        if serviciu(tinta):
            return tinta
    return adresa


def adresa(canonica):
    cheie = serviciu(canonica)
    with _lacat:
        pana = _stari.get(cheie, (0, 0))[1] if cheie else 0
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
    # O rezerva inca neactivata sau indisponibila nu tine receptorul departe de
    # principal cinci minute. Urmatoarea cerere normala probeaza iar principalul.
    with _lacat:
        cheie = serviciu(canonica)
        n, _pana = _stari.get(cheie, (0, 0))
        _stari[cheie] = (n, 0)


def _peRezerva(canonica, operatie, esec):
    try:
        rezultat = operatie(_rezerva(canonica))
    except Exception as e:
        if _exceptie_retea(e) or isinstance(e, HTTPError) and e.code == 404:
            _rezervaCazuta(canonica)
        raise
    if esec is not None and esec(rezultat):
        _rezervaCazuta(canonica)
    return rezultat


def executa(canonica, operatie, esec=None, repetabil=True, confirma=True):
    """Ruleaza operatia INTREAGA. Un POST ambiguu nu se retrimite in acelasi apel.

    Apelantul inchide raspunsul inainte de revenire si reface fisierul partial la
    fiecare incercare. Erorile de semnatura/suma sunt verificate DUPA transport.
    """
    tinta = adresa(canonica)
    if tinta != canonica:
        return _peRezerva(canonica, operatie, esec)
    try:
        rezultat = operatie(tinta)
    except Exception as e:
        if tinta != canonica or not serviciu(canonica):
            raise
        if not _exceptie_retea(e):
            reusit(canonica)
            raise
        ratat(canonica)
        if repetabil and adresa(canonica) != canonica:
            return _peRezerva(canonica, operatie, esec)
        raise
    if tinta == canonica and serviciu(canonica):
        if esec is not None and esec(rezultat):
            ratat(canonica)
            if repetabil and adresa(canonica) != canonica:
                return _peRezerva(canonica, operatie, esec)
        elif confirma:
            reusit(canonica)
    return rezultat


def verifica_lungime(raspuns, cititi, plafon):
    """Citirea cu limita nu ridica mereu IncompleteRead la EOF prematur."""
    antete = getattr(raspuns, 'headers', None)
    lungime = antete.get('Content-Length') if antete is not None else None
    try:
        asteptati = int(lungime)
    except (TypeError, ValueError):
        return
    if cititi < min(asteptati, plafon):
        raise http.client.IncompleteRead(b'', asteptati - cititi)


def redirect_permis(vechi, nou):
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
    # Injectia din probe ramane; in productie contextul TLS este cel verificat implicit.
    if opener is not urlopen:
        return opener(cerere, timeout=timeout)
    return build_opener(_Redirect()).open(cerere, timeout=timeout)
