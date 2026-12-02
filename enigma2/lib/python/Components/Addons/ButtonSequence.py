# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Sir de pictograme pentru tastele realmente disponibile in ecran."""
from Components.Addons.GUIAddon import GUIAddon, OR_HORIZONTAL, OR_VERTICAL, OR_GRID
from Components.MultiContent import MultiContentEntryPixmapAlphaBlend
from enigma import eListbox


class ButtonSequence(GUIAddon):
    orientations = {'orHorizontal': OR_HORIZONTAL, 'orVertical': OR_VERTICAL}

    def __init__(self):
        GUIAddon.__init__(self)
        self.pixmaps = {}
        self.spacing = 10
        self.alignment = 'left'
        self.orientation = OR_HORIZONTAL
        self.sequence = []

    def onContainerShown(self):
        self.constructButtonSequence()


    def constructButtonSequence(self):
        sequence = []
        for name, source in self.sources.items():
            if not getattr(source, 'visible', True):
                continue
            value = getattr(source, 'text', None)
            available = bool(value) if value is not None else bool(getattr(source, 'boolean', False))
            if available:
                sequence.append(name)
        self.updateAddon(sequence)

    def updateAddon(self, sequence):
        self.sequence = list(sequence)
        self._setContent(self.buildEntry(self.sequence))

    def buildEntry(self, sequence):
        vertical = self.orientation == OR_VERTICAL
        width, height = self._dimensions()
        items = []
        for name in sequence:
            pixmap = self.pixmaps.get(name)
            if pixmap is not None:
                size = pixmap.size()
                items.append((pixmap, max(1, size.width()), max(1, size.height())))
        total = sum(h if vertical else w for _, w, h in items) + self.spacing * max(0, len(items) - 1)
        extent = height if vertical else width
        offset = max(0, (extent - total) // 2 if self.alignment == 'center' else extent - total if self.alignment == 'right' else 0)
        entries = []
        for pixmap, w, h in items:
            x, y = ((width - w) // 2, offset) if vertical else (offset, (height - h) // 2)
            entries.append(MultiContentEntryPixmapAlphaBlend(pos=(max(0, x), max(0, y)), size=(w, h), png=pixmap))
            offset += (h if vertical else w) + self.spacing
        return entries

    def applySkin(self, desktop, parent):
        from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
        from Tools.LoadPixmap import LoadPixmap
        remaining = []
        for name, value in self.skinAttributes or []:
            if name == 'pixmaps':
                self.pixmaps = {}
                for pair in value.split(','):
                    key, separator, path = pair.partition(':')
                    if separator and key.strip() and path.strip():
                        self.pixmaps[key.strip()] = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, path.strip()), cached=True)
            elif name == 'spacing':
                self.spacing = max(0, self.parseScale(value))
            elif name == 'alignment':
                self.alignment = value
            elif name == 'orientation':
                self.orientation = self.orientations.get(value, OR_HORIZONTAL)
            else:
                remaining.append((name, value))
        self.skinAttributes = remaining
        return GUIAddon.applySkin(self, desktop, parent)
