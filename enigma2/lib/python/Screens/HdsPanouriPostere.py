# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Two independent programme cards attached to the existing channel info bar."""
from enigma import ePoint, getDesktop
from Screens.Screen import Screen
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components import HdsDespreFilm as D, HdsPostere as P


def titluPeRanduri(label, text):
    """Keep the start of the title visible even for unbroken EPG strings."""
    text = ' '.join((text or '').split())
    if not text:
        return ''
    from enigma import eLabel, eSize
    font = label.instance.getFont()
    width = label.instance.size().width() - 2
    area = eSize(32767, 200)

    def fits(s):
        return eLabel.calculateTextSize(font, s, area, True).width() <= width

    def prefix(s, suffix=''):
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(s[:mid] + suffix):
                lo = mid
            else:
                hi = mid - 1
        return lo

    if width <= 0 or not font or fits(text):
        return text
    end = prefix(text)
    split = text.rfind(' ', 0, end + 1)
    if split <= 0:
        split = end
    second = text[split:].lstrip()
    if not fits(second):
        second = second[:prefix(second, '…')].rstrip() + '…'
    return text[:split] + '\n' + second


def evenimente(nav, ref, count, playing_bar=False):
    """Consume each native event before advancing. Other channels use only their own EPG."""
    playing = nav.getCurrentlyPlayingServiceReference()
    same = ref and playing and playing.toString() == ref.toString()
    service = nav.getCurrentService() if same or (playing_bar and not ref) else None
    info = service.info() if service and hasattr(service, "info") else None
    last = -1
    for i in range(count):
        try:
            event = info.getEvent(i) if info and i < 2 else None
        except (AttributeError, IndexError, RuntimeError):
            event = None
        try:
            if not event or (ref and event.getBeginTime() <= last):
                event = None
                if ref and (not i or last >= 0):
                    from enigma import eEPGCache
                    cache = eEPGCache.getInstance()
                    if cache:
                        event = cache.lookupEventTime(ref, last, int(i > 0))
                    if event and event.getBeginTime() <= last:
                        event = None
            last = event.getBeginTime() if event else -1
        except (AttributeError, TypeError, RuntimeError, ValueError, OverflowError, OSError):
            event, last = None, -1
        yield event


def puneAfis(dialog, index, result):
    if not result.get("cale"):
        return False
    from Tools.LoadPixmap import LoadPixmap
    try:
        pix = LoadPixmap(result["cale"])
    except (OSError, RuntimeError, ValueError):
        return False
    if pix is None:
        return False
    image = dialog["afis%d" % index]
    image.instance.setPixmap(pix)
    image.show()
    return True


class HdsPanouriPostere(Screen):
    """The native bar remains in charge of its own clock, weather and keys."""
    def __init__(self, session, aspect, width, height):
        self.geometrie = aspect, width, height
        self.previous = self.worker = None
        self.pending = []
        self.panouri = aspect == "acum_urmeaza"
        total = 544 if self.panouri else 420
        f = min(getDesktop(0).size().height() / 1080.0, height / total, width / 600.0)
        self.inaltime = int(total * f)
        card = int((300 if self.panouri else 280) * f)
        parts = ['<screen position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="4" backgroundColor="transparent">' % (width, self.inaltime)]
        Screen.__init__(self, session)
        for i, x in enumerate((0, width - card)):
            if self.panouri:
                parts.append('<widget name="fundal%d" position="%d,0" size="%d,%d" backgroundColor="#10101828" />' % (i, x, card, self.inaltime))
                self["fundal%d" % i] = Label("")
                for name, y, h, font, color in (("eticheta", 4, 30, 23, "#0059d5fa"),
                                               ("titlu", 462, 56, 23, "#00ffffff"),
                                               ("sursa", 522, 18, 15, "#00aebed0")):
                    key = name + str(i)
                    parts.append('<widget name="%s" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="%s" transparent="1" halign="center" valign="center" />' %
                                 (key, x + int(10*f), int(y*f), card-int(20*f), int(h*f), max(10, int(font*f)), color))
                    self[key] = Label("")
                self["eticheta%d" % i].setText(_("Now") if i == 0 else _("Next"))
            offset = int(38*f) if self.panouri else 0
            parts.append('<widget name="afis%d" position="%d,%d" size="%d,%d" scale="1" alphatest="blend" />' %
                         (i, x + (card-int(280*f))//2, offset, int(280*f), int(420*f)))
            self["afis%d" % i] = Pixmap()
        self.skin = "".join(parts) + "</screen>"

    def opreste(self):
        if self.worker is not None:
            self.worker.opreste()
            self.worker = None
        self.pending.clear()
        self.previous = None

    def actualizeaza(self, link, left, top, bottom):
        nav = link.ecran.session.nav
        ref = nav.getCurrentlyPlayingServiceReference()
        channel = ref.toString() if ref else ""
        rows = [(event.getEventName(), D.dinEveniment(event)) if event else ("", None)
                for event in evenimente(nav, ref, 2, playing_bar=True)]
        self.instance.move(ePoint(left, (top + bottom - self.inaltime) // 2))
        # A pinned bar may outlive the programme. Avoid repainting unchanged cards.
        link.ceas.start(15000, True)
        if self.previous == (link.versiune, channel, rows):
            self._next(link, channel)
            return
        self.opreste()
        link.versiune += 1
        self.previous = link.versiune, channel, rows
        for i, (program, data) in enumerate(rows):
            self["afis%d" % i].hide()
            if self.panouri:
                for name in ("fundal", "eticheta", "titlu", "sursa"):
                    widget = self[name + str(i)]
                    widget.show() if data else widget.hide()
                title = self["titlu%d" % i]
                title.setText(titluPeRanduri(title, program) if data else "")
                self["sursa%d" % i].setText("")
            if data:
                self.pending.append((i, data))
        if not self.pending:
            self.hide()
            return
        self.show()
        self._next(link, channel)

    def _next(self, link, channel):
        # A busy worker retries only its own card, without blanking a completed one.
        if self.worker is not None or not self.pending:
            return
        version = link.versiune
        i, data = self.pending[0]

        def done(result):
            if version != link.versiune or not link.viu or link.dialog is not self:
                return
            self.worker = None
            current = link.ecran.session.nav.getCurrentlyPlayingServiceReference()
            if (current.toString() if current else "") != channel:
                link.schimba()
                return
            if result is None:
                link.ceas.start(800, True)
                return
            found = puneAfis(self, i, result)
            if self.panouri:
                self["sursa%d" % i].setText(result.get("surse", "") if found else _("Niciun afiș disponibil"))
            self.pending.pop(0)
            self._next(link, channel)

        self.worker = D.Cautare(done)
        self.worker.porneste(P.cauta, data)
