# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Taste colorate din textul real, randate cu primitivele native ale imaginii."""
from math import sqrt
from Components.Addons.ButtonSequence import ButtonSequence
from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
from Components.Addons.GUIAddon import OR_HORIZONTAL, OR_VERTICAL, OR_GRID
from enigma import BT_SCALE, eListbox, eSize, gFont, getDesktop, RT_BLEND, RT_HALIGN_LEFT, RT_HALIGN_CENTER, RT_VALIGN_CENTER

_COLORS = {'key_red': 0xc62828, 'key_green': 0x287d32, 'key_yellow': 0xd29c00, 'key_blue': 0x205bbb}


def _text(source):
    value = source if isinstance(source, str) else getattr(source, 'text', '')
    if isinstance(value, bytes):
        return value.decode('utf-8', 'replace')
    return str(value) if value is not None else ''


class ColorButtonsSequence(ButtonSequence):
    def __init__(self):
        ButtonSequence.__init__(self)
        self.font = gFont('Regular', 20)
        self.foreColor = 0xffffff
        self.colors = {}
        self.spacingButtons = 40
        self.spacingPixmapText = 10
        self.layoutStyle = 'fluid'
        self.renderType = 'ImageTextRight'
        self.cornerRadius = 0
        self.colorIndicatorStyle = 'pixmap'
        self.sequence = {}

    def onContainerShown(self):
        self.constructColorButtonSequence()

    def constructColorButtonSequence(self):
        self.updateAddon({key: source for key, source in self.sources.items() if getattr(source, 'visible', True)})

    def updateAddon(self, sequence):
        self.sequence = dict(sequence)
        self._setContent(self.buildEntry(self.sequence))

    def getDesktopWith(self):
        return getDesktop(0).size().width()

    def _calcTextWidth(self, text, font=None, size=None):
        font = font or self.font
        if self.instance is not None:
            from Tools.TextBoundary import getTextBoundarySize
            return getTextBoundarySize(self.instance, font, size or eSize(max(1, self.getDesktopWith()), 0), text).width()
        return len(text) * max(1, int(font.pointSize)) * 3 // 5

    def _available(self, key, source):
        return bool(_text(source)) or bool(getattr(source, 'boolean', False))

    def _rounded(self, x, y, w, h, color):
        radius = min(max(0, self.cornerRadius), w // 2, h // 2)
        rows = []
        def rectangle(px, py, pw, ph):
            if pw > 0 and ph > 0:
                rows.append(MultiContentEntryText(pos=(px, py), size=(pw, ph), text='', backcolor=color))
        if radius == 0:
            rectangle(x, y, w, h)
        else:
            rectangle(x, y + radius, w, h - radius * 2)
            for row in range(radius):
                inset = radius - int(sqrt(max(0, radius * radius - (radius - row - 0.5) ** 2)))
                rectangle(x + inset, y + row, w - inset * 2, 1)
                rectangle(x + inset, y + h - row - 1, w - inset * 2, 1)
        return rows

    def _cell(self, key, source, x, y, w, h):
        text = _text(source)
        pixmap = self.pixmaps.get(key)
        color = self.colors.get(key, _COLORS.get(key, 0x444444))
        entries = []
        overlay = self.renderType in ('ColorTextOver', 'ImageTextOver')
        if self.renderType == 'ColorTextOver':
            entries += self._rounded(x, y, w, h, color)
        text_x, text_w = x, w
        if pixmap is not None and self.renderType != 'ColorTextOver':
            size = pixmap.size()
            if overlay:
                px, py, pw, ph = x, y, w, h
            else:
                factor = min(1.0, h / max(1, size.height()), w / max(1, size.width()))
                pw, ph = max(1, int(size.width() * factor)), max(1, int(size.height() * factor))
                px, py = x, y + (h - ph) // 2
                text_x = x + pw + (self.spacingPixmapText if text else 0)
                text_w = max(0, w - (text_x - x))
            entries.append(MultiContentEntryPixmapAlphaBlend(pos=(px, py), size=(pw, ph), png=pixmap, flags=BT_SCALE))
        if text and text_w > 0:
            entries.append(MultiContentEntryText(pos=(text_x, y), size=(text_w, h), font=0,
                flags=RT_BLEND | RT_VALIGN_CENTER | (RT_HALIGN_CENTER if overlay else RT_HALIGN_LEFT),
                text=text, color=self.foreColor if overlay else self.colors.get(key, self.foreColor)))
        return entries

    def buildEntry(self, sequence):
        return self._buildRegion(sequence, (0, 0) + self._dimensions())

    def _buildRegion(self, sequence, region, spacing=None, style=None):
        self.l.setFont(0, self.font)
        start_x, start_y, width, height = region
        style = self.layoutStyle if style is None else style
        vertical = self.orientation == OR_VERTICAL
        active = [(key, source) for key, source in sequence.items() if self._available(key, source)]
        if not active:
            return []
        items = list(sequence.items()) if style == 'fixed' else active
        extent = height if vertical else width
        gap = min(self.spacingButtons if spacing is None else spacing, extent // max(1, len(items)))
        available = max(0, extent - gap * (len(items) - 1))
        sizes = []
        for key, source in items:
            pixmap = self.pixmaps.get(key)
            icon_width = pixmap.size().width() if pixmap is not None else 0
            text = _text(source)
            natural = max(1, int(self.font.pointSize) + 8) if vertical else self._calcTextWidth(text) + icon_width + (self.spacingPixmapText if icon_width and text else 0) + (16 if self.renderType != 'ImageTextRight' else 0)
            sizes.append(max(1, natural))
        if style in ('fixed', 'fluidfull') or sum(sizes) > available:
            sizes = [available // len(items)] * len(items)
        used = sum(sizes) + gap * (len(items) - 1)
        offset = max(0, (extent - used) // 2 if self.alignment == 'center' else extent - used if self.alignment == 'right' else 0)
        entries = []
        for (key, source), size in zip(items, sizes):
            if self._available(key, source) and size > 0:
                entries += self._cell(key, source, start_x + (0 if vertical else offset), start_y + (offset if vertical else 0),
                    width if vertical else size, size if vertical else height)
            offset += size + gap
        return entries

    def applySkin(self, desktop, parent):
        from skin import parseFont, parseColor
        remaining = []
        for name, value in self.skinAttributes or []:
            if name == 'font':
                self.font = parseFont(value, parent.scale)
            elif name == 'foregroundColor':
                self.foreColor = parseColor(value).argb()
            elif name == 'textColors':
                self.colors = {}
                for pair in value.split(','):
                    key, sep, color = pair.partition(':')
                    if sep:
                        self.colors[key.strip()] = parseColor(color.strip()).argb()
            elif name in ('spacing', 'spacingPixmapText', 'buttonCornerRadius'):
                target = {'spacing': 'spacingButtons', 'spacingPixmapText': 'spacingPixmapText', 'buttonCornerRadius': 'cornerRadius'}[name]
                setattr(self, target, max(0, self.parseScale(value)))
            elif name in ('renderType', 'layoutStyle'):
                setattr(self, name, value)
            else:
                remaining.append((name, value))
        self.skinAttributes = remaining
        return ButtonSequence.applySkin(self, desktop, parent)
