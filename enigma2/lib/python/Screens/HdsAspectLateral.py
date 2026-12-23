# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional lateral programme cards for the native TV list and second information bar."""
from time import localtime, strftime
from enigma import eTimer
from Components import HdsDespreFilm as D, HdsPostere as P
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.ScrollLabel import ScrollLabel
from Components.config import config
from Screens.Screen import Screen
from Screens.HdsPanouriPostere import titluPeRanduri, puneAfis, evenimente


class Prognoza(Screen):
    """Today and the next five local dates between the two side posters."""
    def __init__(self, session):
        Screen.__init__(self, session)
        xml = ['<screen resolution="1920,1080" position="0,0" size="1092,224" flags="wfNoBorder" backgroundColor="#10233978" zPosition="4">']
        for i in range(6):
            x = i * 182
            for key, y, h, font in (("zi", 4, 38, 21), ("grade", 120, 56, 18)):
                name = key + str(i)
                xml.append('<widget name="%s" position="%d,%d" size="176,%d" font="Regular;%d" halign="center" valign="center" foregroundColor="#00ffffff" transparent="1" />' %
                           (name, x+3, y, h, font))
                self[name] = Label("")
            xml.append('<widget name="poza%d" position="%d,42" size="76,76" alphatest="blend" scale="1" />' % (i, x+53))
            self["poza%d" % i] = Pixmap()
        xml.append('<widget name="conditii" position="14,176" size="1064,44" font="Regular;19" halign="center" valign="center" foregroundColor="#00ffffff" transparent="1" />')
        self["conditii"] = Label("")
        self.skin = "".join(xml) + "</screen>"

    def afiseaza(self, bar, data, unit):
        from enigma import ePoint, getDesktop
        from Components import HdsVremea as V
        from Screens.HdsVremea import _poza, _textScurt
        from Screens.HdsPoster import spatiuPostere
        desktop = getDesktop(0).size()
        left, top, right, bottom = spatiuPostere(bar, desktop)
        size = self.instance.size()
        margin = int(280 * min(desktop.height()/1080., (bottom-top)/420., (right-left)/600.))
        if not data or bottom-top < size.height() or right-left < size.width()+2*margin:
            self.hide()
            return
        model = V.baraOrizontala(data, unit, zile_viitoare=5)
        for i, day in enumerate([model] + model["zile"]):
            title = day["nume"] if i else model["oras"]
            temp = "%s / %s" % (day["minim"], day["maxim"]) if i else model["temperatura"]
            _textScurt(self["zi%d" % i], title)
            _textScurt(self["grade%d" % i], temp.replace(_("Indisponibil"), _("N/D")))
            _poza(self["poza%d" % i], day["pictograma"])
        details = "   ·   ".join((_("Resimțită: %s") % model["resimtita"],
                                  _("Umiditate: %s") % model["umiditate"],
                                  _("Vânt: %s %s") % (model["vant"], model["directie"])))
        _textScurt(self["conditii"], details.replace(_("Indisponibil"), _("N/D")))
        self.instance.move(ePoint((left + right - size.width()) // 2, top))
        self.show()


def skinLista():
    xml = ['<screen resolution="1920,1080" position="60,37" size="1132,976" flags="wfNoBorder" backgroundColor="#0809090b">',
           '<widget source="screen_path" render="Label" position="36,12" size="1060,82" font="Regular;36" foregroundColor="#00e4b757" transparent="1" valign="center" />',
           '<widget name="list" position="38,102" size="1056,792" serviceItemHeight="44" serviceNameFont="Regular;24" serviceInfoFont="Regular;23" serviceNumberFont="Regular;24" foregroundColor="#00eeeeee" foregroundColorSelected="#00ffe099" backgroundColorSelected="#00233978" scrollbarMode="showOnDemand" transparent="1" />']
    for i, (name, color) in enumerate((("red", "fa4545"), ("green", "4fc76a"), ("yellow", "ffda41"), ("blue", "398dff"))):
        x = 26 + 270*i
        xml.append('<eLabel position="%d,914" size="9,54" backgroundColor="#00%s" />' % (x, color))
        xml.append('<widget name="key_%s" position="%d,914" size="246,54" font="Regular;25" foregroundColor="#00ffffff" transparent="1" valign="center" />' % (name, x+18))
    return "".join(xml) + "</screen>"


class Carduri(Screen):
    def __init__(self, session, count, cascade=False):
        Screen.__init__(self, session)
        layout = 'position="1192,37" size="668,976"' if count == 4 else 'position="90,100" size="1740,880"'
        # Cascade reserves 588 x 780 at (1272,150) in its 1080p design. Fit the
        # whole card grid there at 80%, keeping both navigation panes and keys.
        if cascade:
            layout = 'resolution="2400,1350" position="1590,188" size="735,975"'
        else:
            layout = 'resolution="1920,1080" ' + layout
        xml = ['<screen %s flags="wfNoBorder" zPosition="6" backgroundColor="#00102038">' % layout]
        offset = 33 if cascade else 0

        def text(name, x, y, w, h, font, scroll=False):
            style = 'scrollbarMode="showOnDemand"' if scroll else 'valign="center" halign="center"'
            xml.append('<widget name="%s" position="%d,%d" size="%d,%d" font="Regular;%d" %s transparent="1" foregroundColor="#00ffffff" zPosition="2" />' %
                       (name, x+offset, y, w, h, font, style))
            self[name] = ScrollLabel("") if scroll else Label("")

        def poster(i, x, y, w):
            xml.append('<widget name="afis%d" position="%d,%d" size="%d,%d" scale="1" alphatest="blend" zPosition="3" />' % (i, x+offset, y, w, w*3//2))
            self["afis%d" % i] = Pixmap()
            text("lipsa%d" % i, x+4, y+w//2, w-8, w//2, 18)

        width = 668 if count == 4 else 1740
        text("canal", 15, 8, width-284, 76, 22)
        xml.append('<widget source="global.CurrentTime" render="Label" position="%d,8" size="244,78" font="Regular;24" foregroundColor="#00ffd36a" valign="center" halign="center" transparent="1"><convert type="ClockToText">Format:%%d.%%m  %%H:%%M</convert></widget>' % (width-258+offset))
        if count == 4:
            text("titlu0", 18, 84, 632, 110, 30)
            text("ora0", 18, 194, 632, 44, 23)
            text("descriere0", 20, 248, 360, 360, 23, True)
            poster(0, 396, 248, 240)
            for i in range(1, 4):
                x = 12 + (i-1)*216
                poster(i, x+18, 612, 174)
                text("titlu%d" % i, x, 875, 210, 66, 18)
                text("ora%d" % i, x, 943, 210, 30, 16)
        else:
            xml.append('<eLabel position="870,94" size="870,632" backgroundColor="#00233978" zPosition="0" />')
            for i in range(2):
                x = i*870
                text("ora%d" % i, x+18, 96, 834, 56, 27)
                text("descriere%d" % i, x+18, 164, 510, 450, 27, True)
                poster(i, x+550, 164, 300)
                text("titlu%d" % i, x+18, 619, 834, 106, 29)
            for kind, x, width in (("OrbitalPosition", 20, 260), ("Video", 300, 410),
                                   ("Audio", 730, 340), ("Access", 1090, 620)):
                xml.append('<widget source="session.CurrentService" render="Label" position="%d,740" size="%d,54" font="Regular;23" foregroundColor="#00ffd36a" valign="center" halign="center" transparent="1"><convert type="HdsInfo">%s</convert></widget>' % (x, width, kind))
            text("ajutor", 16, 802, 1708, 66, 22)
        self.skin = "".join(xml) + "</screen>"


def programe(nav, ref, count):
    """Snapshot native values before the next EPG lookup can reuse the event."""
    rows = []
    for event in evenimente(nav, ref, count):
        try:
            if not event:
                rows.append(None)
                continue
            last = event.getBeginTime()
            hours = " - ".join(strftime("%H:%M", localtime(t)) for t in (last, last+event.getDuration()))
            parts = (event.getShortDescription(), event.getExtendedDescription())
            description = "\n\n".join(dict.fromkeys(p for p in parts if p))
            rows.append((event.getEventName(), hours, description, D.dinEveniment(event)))
        except (AttributeError, IndexError, TypeError, ValueError, RuntimeError, OverflowError, OSError):
            rows.append(None)
    return rows


class BandaPrograme(Screen):
    """Four equal cards inside the original list bounds, leaving the skin's other panes intact."""
    def __init__(self, session, width, height):
        Screen.__init__(self, session)
        self.dimensions = width, height
        xml = ['<screen position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="6" backgroundColor="#00102038">' % self.dimensions]
        cell = width // 4
        scale = min(height / 352., cell / 244.)
        w = int(148*scale)
        for i in range(4):
            center = cell*i + cell//2
            xml.append('<widget name="afis%d" position="%d,%d" size="%d,%d" scale="1" alphatest="blend" />' %
                       (i, center-w//2, int(40*scale), w, w*3//2))
            self["afis%d" % i] = Pixmap()
            for field, top, size, font, color in (("ora", 0, 40, 18, "#0059d5fa"),
                                                   ("lipsa", 82, 124, 19, "#00aebed0"),
                                                   ("titlu", 264, 88, 21, "#00ffffff")):
                name = field + str(i)
                xml.append('<widget name="%s" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" transparent="1" foregroundColor="%s" />' %
                           (name, cell*i+3, int(top*scale), cell-6, int(size*scale), max(1, int(font*scale)), color))
                self[name] = Label("")
        self.skin = "".join(xml) + "</screen>"


class Lateral:
    def __init__(self, owner, lista):
        self.owner, self.lista = owner, lista
        self.mode = P.aspect()
        self.closed = False
        self.viewport = None
        self.dialog = self.job = self.last = None
        self.active = self.technical = False
        self.focus = self.version = 0
        self.queue = []
        self.timer = eTimer()
        self.timer.callback.append(self.refresh)
        self.options = [getattr(config.usage, key, None) for key in
                        ("hds_postere", "hds_aspect_postere", "hds_adaugiri_alte_teme", "hds_lista_postere")]
        for opt in self.options:
            if opt is not None:
                opt.addNotifier(self.schimba, initial_call=False)
        if lista:
            owner.servicelist.connectSelChanged(self.schimba)
        else:
            self.keys = ActionMap(["DirectionActions", "ColorActions", "OkCancelActions"], {
                "left": lambda: self.select(0), "right": lambda: self.select(1),
                "up": lambda: self.scroll(-1), "upRepeated": lambda: self.scroll(-1),
                "down": lambda: self.scroll(1), "downRepeated": lambda: self.scroll(1),
                "red": self.tehnic, "blue": self.arata,
                "cancel": self.close, "ok": self.close}, -10)

    def arata(self):
        if self.closed or not self.owner.shown or P.panouri(self.lista) != self.mode:
            return 0
        self.active = True
        self.technical = False
        if not self.lista:
            self.keys.doBind()
        self.schimba()
        return 1

    def _stop(self):
        self.version += 1
        self.timer.stop()
        if self.job is not None:
            self.job.opreste()
            self.job = None
        self.queue.clear()
        self.last = None

    def schimba(self, *args):
        self._stop()
        mode = P.panouri(self.lista)
        if mode and (not self.lista or getattr(self.owner, "hdsCascada", None)):
            self.mode = mode
        if mode != self.mode:
            if self.active and not self.lista and self.owner.shown:
                self.owner.instance.show()
            self.ascunde()
        elif not self.active and not self.technical and self.owner.shown:
            self.arata()
        elif self.active and self.lista:
            if self.dialog is not None:
                self.dialog.hide()
            self.timer.start(90, True)
        elif self.active:
            self.refresh()

    def _ref(self):
        return self.owner.getCurrentSelection() if self.lista else self.owner.session.nav.getCurrentlyPlayingServiceReference()

    def _band(self):
        from enigma import ePoint, eSize, getDesktop
        widget = self.owner.servicelist.instance
        if widget is None:
            return None
        pos, origin = widget.position(), self.owner.instance.position()
        width, height = widget.size().width(), widget.size().height()
        if self.viewport and widget is self.viewport[0] and height == self.viewport[2]:
            height = self.viewport[1]
        space = min(height // 2, round(360 * getDesktop(0).size().height() / 1080))
        if space < 2 or width < 32:
            return None
        reduced = height - space
        self.viewport = widget, height, reduced
        if widget.size().height() != reduced:
            widget.resize(eSize(width, reduced))
        return (width, space), ePoint(origin.x()+pos.x(), origin.y()+pos.y()+reduced)

    def refresh(self):
        if not self.active or not self.owner.shown:
            return
        cascade = self.lista and bool(getattr(self.owner, "hdsCascada", None))
        if self.lista and not cascade and self.mode == "acum_urmeaza":
            band = self._band()
            if band is None:
                self.ascunde()
                return
            size, point = band
            if self.dialog is None or self.dialog.dimensions != size:
                if self.dialog is not None:
                    self.owner.session.deleteDialog(self.dialog)
                self.dialog = self.owner.session.instantiateDialog(BandaPrograme, *size)
                self.last = None
            self.dialog.instance.move(point)
        ref = self._ref()
        count = 4 if self.lista else 2
        rows = programe(self.owner.session.nav, ref, count)
        key = (ref.toString() if ref else "", rows)
        if key != self.last:
            self._stop()
            if self.dialog is None:
                self.dialog = self.owner.session.instantiateDialog(Carduri, count, cascade)
            d = self.dialog
            tp = getattr(self.owner.get("hdsTpAles"), "text", "")
            if "canal" in d and not tp and ref:
                from enigma import eServiceCenter
                center = eServiceCenter.getInstance()
                info = center.info(ref) if center else None
                tp = info.getName(ref) if info else ""
            if "canal" in d:
                d["canal"].setText(tp or "")
            for i, row in enumerate(rows):
                title, hours, desc, data = row or ("", "", "", None)
                label = d["titlu%d" % i]
                label.setText(titluPeRanduri(label, title or _("No information")))
                when = (_("Now") if not i else _("Next")) + "   " if i < 2 else ""
                d["ora%d" % i].setText(when + hours)
                if "descriere%d" % i in d:
                    d["descriere%d" % i].setText(desc)
                d["afis%d" % i].hide()
                placeholder = d["lipsa%d" % i]
                placeholder.setText("…" if data else _("No information"))
                placeholder.show()
                if data:
                    self.queue.append((i, data))
            if not self.lista:
                self.select(self.focus)
                self.owner.instance.hide()
            d.show()
            self.last = key
        self.timer.start(15000, True)
        self._next()

    def _next(self):
        if not self.queue or self.job is not None:
            return
        i, data = self.queue[0]
        version = self.version

        def done(result):
            if version != self.version or not self.active or not self.owner.shown:
                return
            self.job = None
            ref = self._ref()
            if (ref.toString() if ref else "") != self.last[0]:
                self.schimba()
                return
            if result is None:
                self.timer.start(800, True)
                return
            placeholder = self.dialog["lipsa%d" % i]
            if puneAfis(self.dialog, i, result):
                placeholder.hide()
            else:
                placeholder.setText(_("Niciun afiș disponibil"))
            self.queue.pop(0)
            self._next()
        self.job = D.Cautare(done)
        self.job.porneste(P.cauta, data)

    def select(self, i):
        if not self.active:
            return 0
        self.focus = i
        self.dialog["ajutor"].setText(_("← → emisiune   ↑ ↓ derulează %s   Roșu detalii tehnice   Albastru afișe   EXIT închide") % (_("Now") if i == 0 else _("Next")))
        return 1

    def scroll(self, direction):
        if not self.active:
            return 0
        desc = self.dialog["descriere%d" % self.focus]
        desc.pageUp() if direction < 0 else desc.pageDown()
        return 1

    def tehnic(self):
        if not self.active:
            return 0
        self._stop()
        self.active = False
        self.technical = True
        self.dialog.hide()
        if self.owner.shown:
            self.owner.instance.show()
        return 1

    def close(self):
        if not self.active:
            return 0
        self.owner.closeScreen()
        return 1

    def ascunde(self):
        self.active = self.technical = False
        self._stop()
        if not self.lista:
            self.keys.doUnbind()
        if self.viewport:
            widget, initial, reduced = self.viewport
            self.viewport = None
            if (self.owner.servicelist.instance is widget and widget.size().height() == reduced):
                from enigma import eSize
                widget.resize(eSize(widget.size().width(), initial))
        if self.dialog is not None:
            self.dialog.hide()
            self.owner.session.deleteDialog(self.dialog)
            self.dialog = None

    def inchide(self):
        self.closed = True
        self.ascunde()
        if self.lista:
            self.owner.servicelist.disconnectSelChanged(self.schimba)
        for opt in self.options:
            if opt is not None:
                opt.removeNotifier(self.schimba)
        self.timer.callback.remove(self.refresh)


def detaliiLaterale(owner, aspect="lateral"):
    # Connect even while "our additions on other skins" is off: arata() then leaves the bar, its keys and the EPG alone,
    # and a change from the TV or the web menu applies to the bar already open.
    if P.aspect() != aspect:
        return
    if not hasattr(owner, "hdsDetaliiLaterale"):
        def release():
            if owner.hdsDetaliiLaterale is not None:
                owner.hdsDetaliiLaterale.inchide()
                owner.hdsDetaliiLaterale = None
        owner.onHide.append(release)
        owner.onClose.append(release)
        owner.hdsDetaliiLaterale = None
    if owner.hdsDetaliiLaterale is None:
        owner.hdsDetaliiLaterale = Lateral(owner, False)
    owner.hdsDetaliiLaterale.arata()
