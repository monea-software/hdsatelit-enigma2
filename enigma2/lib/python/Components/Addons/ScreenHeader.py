# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Screen header: title and path from actual sources, with independent fonts."""
from Components.Addons.GUIAddon import GUIAddon
from Components.MultiContent import MultiContentEntryText
from enigma import gFont, RT_BLEND, RT_HALIGN_LEFT, RT_VALIGN_CENTER


class ScreenHeader(GUIAddon):
    def __init__(self):
        GUIAddon.__init__(self)
        self.titleFont = gFont('Regular', 22)
        self.titleSingleFont = gFont('Regular', 24)
        self.pathFont = gFont('Regular', 16)
        self.titleForeground = 0xffffff
        self.pathForeground = 0xffffff
        self.backgroundColor = 0
        self.sequence = []

    def onContainerShown(self):
        self.constructTitleItem()

    def constructTitleItem(self):
        self.updateAddon([source for source in self.sources.values() if hasattr(source, 'text')])

    def updateAddon(self, sequence):
        self.sequence = list(sequence)
        self._setContent(self.buildEntry(self.sequence))

    def buildEntry(self, sequence):
        width, height = self._dimensions()
        texts = [str(getattr(source, 'text', source) or '') if getattr(source, 'visible', True) else '' for source in sequence]
        title = texts[0] if texts else ''
        path = ' / '.join(text for text in texts[1:] if text)
        self.l.setFont(0, self.titleFont if path else self.titleSingleFont)
        self.l.setFont(1, self.pathFont)
        entries = []
        flags = RT_BLEND | RT_HALIGN_LEFT | RT_VALIGN_CENTER
        title_height = (height * 3 // 5) if path and title else height if not path else 0
        if title:
            entries.append(MultiContentEntryText(pos=(0, 0), size=(width, max(1, title_height)), font=0,
                flags=flags, text=title, color=self.titleForeground, backcolor=self.backgroundColor))
        if path:
            entries.append(MultiContentEntryText(pos=(0, title_height), size=(width, max(1, height - title_height)), font=1,
                flags=flags, text=path, color=self.pathForeground, backcolor=self.backgroundColor))
        return entries

    def applySkin(self, desktop, parent):
        from skin import parseFont, parseColor
        fonts = {'titleFont': 'titleFont', 'titleSingleFont': 'titleSingleFont', 'pathFont': 'pathFont'}
        colors = {'titleForegroundColor': 'titleForeground', 'pathForegroundColor': 'pathForeground', 'backgroundColor': 'backgroundColor'}
        remaining = []
        for name, value in self.skinAttributes or []:
            if name in fonts:
                setattr(self, fonts[name], parseFont(value, parent.scale))
            elif name in colors:
                setattr(self, colors[name], parseColor(value).argb())
                if name == 'backgroundColor':
                    remaining.append((name, value))
            else:
                remaining.append((name, value))
        self.skinAttributes = remaining
        return GUIAddon.applySkin(self, desktop, parent)
