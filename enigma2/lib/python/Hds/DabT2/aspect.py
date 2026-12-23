# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HDSatelit look of the windows: clean, light, without any image. Made by hdsatelit.com.

Windows are described once, in 1280x720 units, and scaled to the real interface resolution
(getDesktop(0).size().width(): 1280 HD, 1920 FHD, 2560/3840 on UHD boxes that have a large interface).
position, size, font, itemHeight and borderWidth are scaled.

Simple layout as requested: colors and text only. Panel is a color with alpha, title bar is solid
color, blue accent line below it, no logo, no site name. Costs zero image memory and looks the same on any image. Only
attributes common to all images (verified in Enigma2 skin.py): position, size, font, foregroundColor,
backgroundColor, transparent, zPosition, halign, valign, itemHeight, scrollbarMode,
backgroundColorSelected, foregroundColorSelected, flags. Font is "Regular" only, available in any skin.

enigma2 colors are #AARRGGBB, with AA = 00 opaque and FF transparent.
"""
import re

from .limba import IN_IMAGINE

CULORI = {
    'fond': '#1A0B1526',          # very dark blue, ~90% opaque
    'titlu': '#000E2440',
    'accent': '#002E9BE0',        # hdsatelit blue
    'text': '#00F2F6FC',
    'text2': '#0099BAD6',
    'verde': '#00B2E0B4',
    'selectie': '#00245A8C',
    'rosu': '#00D0453A',
    'verde_buton': '#0033A457',
    'galben': '#00D9A21B',
    'albastru': '#002E86DE',
    'bara_fond': '#00182238',
}

_ATRIBUTE = re.compile(r'\b(position|size|itemHeight|borderWidth)="([0-9, ]+)"')
_FONT = re.compile(r'font="Regular;(\d+)"')


def factor():
    # HDSatelit: downwards too, not just upwards; below 1280 points (1024x576,
    # 720x576) windows remained at 1280 and went off-screen. On 1280x720 it stays 1.0, on 1920x1080 1.5, as before.
    try:
        from enigma import getDesktop
        latime = getDesktop(0).size().width()
        if latime > 0:
            return latime / 1280.0
    except Exception:
        pass
    return 1.0


def scaleaza(xml, f=None):
    if f is None:
        f = factor()
    if f == 1.0:
        return _culori(xml)

    def numere(m):
        valori = [v.strip() for v in m.group(2).split(',')]
        return '%s="%s"' % (m.group(1), ','.join(str(int(round(int(v) * f))) if v.isdigit() else v
                                                  for v in valori))
    xml = _ATRIBUTE.sub(numere, xml)
    xml = _FONT.sub(lambda m: 'font="Regular;%d"' % int(round(int(m.group(1)) * f)), xml)
    return _culori(xml)


def _culori(xml):
    for nume, valoare in CULORI.items():
        xml = xml.replace('{%s}' % nume, valoare)
    return xml


def _cadru(latime, inaltime):
    """Common background: panel, title bar, accent line, and title (without site name on screen)."""
    return (
        '<eLabel position="0,0" size="{w},{h}" backgroundColor="{{fond}}" zPosition="-2" />'
        '<eLabel position="0,0" size="{w},52" backgroundColor="{{titlu}}" zPosition="-1" />'
        '<eLabel position="0,52" size="{w},3" backgroundColor="{{accent}}" zPosition="0" />'
        '<widget source="Title" render="Label" position="22,8" size="{tw},38" font="Regular;28" '
        'foregroundColor="{{text}}" backgroundColor="{{titlu}}" transparent="1" valign="center" noWrap="1" />'
    ).format(w=latime, h=inaltime, tw=latime - 44)


def _butoane(y, latime):
    """Four colored buttons at the bottom: text + 4px colored bar below it."""
    pas = (latime - 40) // 4
    bucati = []
    for i, (nume, culoare) in enumerate((('key_red', 'rosu'), ('key_green', 'verde_buton'),
                                         ('key_yellow', 'galben'), ('key_blue', 'albastru'))):
        x = 20 + i * pas
        bucati.append('<widget source="%s" render="Label" position="%d,%d" size="%d,30" font="Regular;20" '
                      'halign="center" valign="center" foregroundColor="{text}" backgroundColor="{fond}" '
                      'transparent="1" />' % (nume, x, y, pas - 12))
        bucati.append('<eLabel position="%d,%d" size="%d,4" backgroundColor="{%s}" />'
                      % (x, y + 32, pas - 12, culoare))
    return ''.join(bucati)


def principal():
    # wide: a feed row contains the transponder, name, learned channels, and verification status
    w, h = 1180, 580
    return scaleaza(
        '<screen position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="{fond}">' % (w, h)
        + _cadru(w, h)
        + '<widget name="lista" position="20,68" size="1140,380" itemHeight="38" font="Regular;24" '
          'scrollbarMode="showOnDemand" foregroundColor="{text}" backgroundColor="{fond}" '
          'foregroundColorSelected="{text}" backgroundColorSelected="{selectie}" transparent="1" />'
        + '<eLabel position="20,458" size="1140,1" backgroundColor="{bara_fond}" />'
        + '<widget name="stare" position="20,466" size="1140,56" font="Regular;20" foregroundColor="{text2}" '
          'backgroundColor="{fond}" transparent="1" valign="top" />'
        + _butoane(528, w)
        + '</screen>')


def configurare():
    w, h = 900, 560
    # in the HDSatelit image, the settings list also receives the value letter (secondfont, known by the image's skin.py); on
    # other images the attribute may be missing from skin.py, so it remains only in the image
    valori = ' secondfont="Regular;24"' if IN_IMAGINE else ''
    return scaleaza(
        '<screen position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="{fond}">' % (w, h)
        + _cadru(w, h)
        + ('<widget name="config" position="20,68" size="860,380" itemHeight="38" font="Regular;24"%s '
           'scrollbarMode="showOnDemand" foregroundColor="{text}" backgroundColor="{fond}" '
           'foregroundColorSelected="{text}" backgroundColorSelected="{selectie}" transparent="1" />' % valori)
        + '<widget name="ajutor" position="20,456" size="860,50" font="Regular;19" foregroundColor="{text2}" '
          'backgroundColor="{fond}" transparent="1" />'
        + _butoane(508, w)
        + '</screen>')


def despre():
    w, h = 760, 300
    return scaleaza(
        '<screen position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="{fond}">' % (w, h)
        + _cadru(w, h)
        + '<widget name="text" position="30,80" size="700,150" font="Regular;24" foregroundColor="{text}" '
          'backgroundColor="{fond}" transparent="1" valign="top" />'
        + '<widget name="versiune" position="30,240" size="700,30" font="Regular;18" foregroundColor="{text2}" '
          'backgroundColor="{fond}" transparent="1" />'
        + '</screen>')


def mesaj():
    """Status message (tuning, rotating, starting): top right, below the volume window, small, no keys. Does not
    stay in the middle, where it would cover the open channel list title; text has two lines so long stream names are
    not truncated."""
    w, h = 400, 110
    return scaleaza(
        '<screen position="816,93" size="%d,%d" flags="wfNoBorder" backgroundColor="{fond}" zPosition="10">'
        % (w, h)
        + '<eLabel position="0,0" size="%d,%d" backgroundColor="{fond}" zPosition="-2" />' % (w, h)
        + '<eLabel position="0,0" size="5,%d" backgroundColor="{accent}" />' % h
        + '<widget name="titlu" position="20,8" size="366,28" font="Regular;21" foregroundColor="{text2}" '
          'backgroundColor="{fond}" transparent="1" noWrap="1" />'
        + '<widget name="text" position="20,38" size="366,66" font="Regular;23" foregroundColor="{text}" '
          'backgroundColor="{fond}" transparent="1" />'
        + '</screen>')


def notita():
    """HdsRecoveryNotice when the skin doesn't have it: top right, below the volume window, colors
    only. In HDSatelit skin (1920): 1224,140 600x150; here in 1280 units, slightly taller for two-line messages."""
    w, h = 400, 120
    return scaleaza(
        '<screen position="816,93" size="%d,%d" flags="wfNoBorder" backgroundColor="{fond}" zPosition="15">' % (w, h)
        + '<eLabel position="0,0" size="%d,%d" backgroundColor="{fond}" zPosition="-2" />' % (w, h)
        + '<eLabel position="0,0" size="4,%d" backgroundColor="{accent}" />' % h
        + '<widget name="titlu" position="16,6" size="300,28" font="Regular;21" foregroundColor="{text}" '
          'backgroundColor="{fond}" transparent="1" noWrap="1" />'
        + '<widget name="ora" position="316,8" size="70,26" font="Regular;16" halign="right" foregroundColor="{text2}" '
          'backgroundColor="{fond}" transparent="1" />'
        + '<widget name="mesaj" position="16,38" size="372,76" font="Regular;18" foregroundColor="{text}" '
          'backgroundColor="{fond}" transparent="1" valign="top" />'
        + '</screen>')


def osd():
    """Capture bar: bottom, full width. Two bars (Signal, Quality) and fields on rows."""
    w, h = 1220, 230
    return scaleaza(
        '<screen position="30,466" size="%d,%d" flags="wfNoBorder" backgroundColor="#80081022" zPosition="20">'
        % (w, h)
        + '<eLabel position="0,0" size="%d,%d" backgroundColor="#50081022" zPosition="-2" />' % (w, h)
        + '<eLabel position="0,%d" size="%d,1" backgroundColor="#6078A0D7" />' % (h - 1, w)
        + '<widget name="titlu" position="18,10" size="1184,32" font="Regular;24" foregroundColor="{text}" '
          'backgroundColor="#50081022" transparent="1" />'
        + '<widget name="et_semnal" position="18,50" size="90,24" font="Regular;18" foregroundColor="{text2}" '
          'backgroundColor="#50081022" transparent="1" />'
        + '<eLabel position="110,56" size="380,12" backgroundColor="{bara_fond}" />'
        + '<widget name="plin_semnal" position="110,56" size="380,12" backgroundColor="{verde_buton}" zPosition="1" />'
        + '<widget name="semnal" position="500,50" size="70,24" font="Regular;18" foregroundColor="{text}" '
          'backgroundColor="#50081022" transparent="1" />'
        + '<widget name="et_calitate" position="600,50" size="100,24" font="Regular;18" foregroundColor="{text2}" '
          'backgroundColor="#50081022" transparent="1" />'
        + '<eLabel position="702,56" size="380,12" backgroundColor="{bara_fond}" />'
        + '<widget name="plin_calitate" position="702,56" size="380,12" backgroundColor="{verde_buton}" zPosition="1" />'
        + '<widget name="calitate" position="1092,50" size="80,24" font="Regular;18" foregroundColor="{text}" '
          'backgroundColor="#50081022" transparent="1" />'
        + '<widget name="campuri" position="18,84" size="1184,138" font="Regular;19" foregroundColor="{text}" '
          'backgroundColor="#50081022" transparent="1" valign="top" />'
        + '</screen>')


def text():
    w, h = 1100, 620
    return scaleaza(
        '<screen position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="{fond}">' % (w, h)
        + _cadru(w, h)
        + '<widget name="text" position="20,68" size="1060,540" font="Regular;20" foregroundColor="{text}" '
          'backgroundColor="{fond}" transparent="1" />'
        + '</screen>')
