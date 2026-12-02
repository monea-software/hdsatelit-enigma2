# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Paginare din cursorul si geometria reale, fara cronometru sau lista substituita."""
from Components.Addons.GUIAddon import GUIAddon, OR_HORIZONTAL, OR_VERTICAL, OR_GRID
from Components.Addons.ColorButtonsSequence import ColorButtonsSequence
from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
from enigma import eListbox, eSize, gFont, getDesktop, BT_SCALE, RT_BLEND, RT_HALIGN_CENTER, RT_VALIGN_CENTER


class Pager(GUIAddon):
    def __init__(self):
        GUIAddon.__init__(self)
        self.orientation = OR_HORIZONTAL
        self.itemWidth = self.itemHeight = 20
        self.spacing = 5
        self.showIcons = 'showAll'
        self.maxPages = 10
        self.currentPageStyle = 'bubbletext'
        self.font = gFont('Regular', 20)
        self.foreColor = 0xffffff
        self.bubbletextBkColor = 0x02444444
        self.bubbletextPadding = 10
        self.bubbletextCornerRadius = 12
        self.cornerRadius = self.bubbletextCornerRadius
        self.picPage = self.picPageCurrent = None
        self.picL = self.picR = self.picU = self.picD = None
        self.currentPage = self.pageCount = 0

    def connectRelatedElement(self, relatedElementName, container):
        GUIAddon.connectRelatedElement(self, relatedElementName, container)
        if self.source is None:
            self._detach()
            raise ValueError('Pager cere o singura sursa')
        for name in ('onSelectionChanged', 'onSelChanged'):
            self._bind(getattr(self.source, name, None), self.initPager)

    def _gui(self):
        queue = [self.source]
        seen = set()
        while queue:
            candidate = queue.pop(0)
            if candidate is None or id(candidate) in seen:
                continue
            seen.add(id(candidate))
            instance = getattr(candidate, 'instance', None)
            if instance is not None:
                return candidate, instance
            queue += [getattr(candidate, 'connectedGuiElement', None), getattr(candidate, 'master', None)]
            queue += list(getattr(candidate, 'downstream_elements', ()))
        return None, None

    def getSourceOrientation(self):
        _, instance = self._gui()
        return instance.getOrientation() if instance is not None and hasattr(instance, 'getOrientation') else OR_VERTICAL

    def getCurrentIndex(self):
        for name in ('index', 'currentIndex'):
            value = getattr(self.source, name, None)
            if isinstance(value, int):
                return max(0, value)
        for candidate in (self.source, getattr(self.source, 'l', None)):
            for name in ('getCurrentIndex', 'getSelectedIndex', 'getCurrentSelectionIndex'):
                method = getattr(candidate, name, None)
                if callable(method):
                    return max(0, int(method()))
        _, instance = self._gui()
        return max(0, instance.getCurrentIndex()) if instance is not None and hasattr(instance, 'getCurrentIndex') else 0

    def getSourceSize(self):
        _, instance = self._gui()
        return instance.size() if instance is not None else eSize(0, 0)

    def getListCount(self):
        for name in ('listCount', 'totalItemsCount'):
            count = getattr(self.source, name, None)
            if isinstance(count, int):
                return max(0, count)
        data = getattr(self.source, 'list', None)
        if data is not None:
            return len(data)
        for candidate in (self.source, getattr(self.source, 'l', None)):
            method = getattr(candidate, 'getListSize', None)
            if callable(method):
                return max(0, int(method()))
        return 0

    def getListItemSize(self):
        gui, instance = self._gui()
        if instance is not None and hasattr(instance, 'getItemHeight'):
            width = instance.getItemWidth() if hasattr(instance, 'getItemWidth') else 0
            return eSize(max(0, width), max(0, instance.getItemHeight()))
        for candidate in (gui, getattr(self.source, 'master', None), self.source):
            for name in ('content', 'l'):
                content = getattr(candidate, name, None)
                method = getattr(content, 'getItemSize', None)
                if callable(method):
                    return method()
        return eSize(0, max(0, getattr(self.source, 'item_height', 0)))

    def onContainerShown(self):
        self.initPager()

    def onSourceVisibleChanged(self, visible=True):
        self.show() if visible else self.hide()
        if visible:
            self.initPager()

    def initPager(self):
        if self._dead or not self._active or not self.visible:
            return
        if hasattr(self.source, 'pageHeight') and hasattr(self.source, 'long_text'):
            height = getattr(self.source, 'pageHeight', 0) or 0
            total = getattr(self.source, 'TotalTextHeight', None) or getattr(self.source, 'total', None) or height
            position = self.source.getPos() if callable(getattr(self.source, 'getPos', None)) else getattr(self.source, 'curPos', 0)
            self.selChange(max(0, int(position)) // height if height > 0 else 0, (total + height - 1) // height if height > 0 else 0)
            return
        count = self.getListCount()
        _, instance = self._gui()
        capacity = instance.getItemsPerPage() if instance is not None and hasattr(instance, 'getItemsPerPage') else 0
        if capacity <= 0:
            size, item = self.getSourceSize(), self.getListItemSize()
            orientation = self.getSourceOrientation()
            columns = size.width() // item.width() if item.width() > 0 else 0
            rows = size.height() // item.height() if item.height() > 0 else 0
            capacity = columns if orientation == OR_HORIZONTAL else columns * rows if orientation == OR_GRID else rows
        pages = (count + capacity - 1) // capacity if capacity > 0 else 0
        current = min(self.getCurrentIndex(), max(0, count - 1)) // capacity if capacity > 0 else 0
        self.selChange(current, pages)

    def selChange(self, currentPage, pagesCount):
        self.pageCount = max(0, int(pagesCount))
        self.currentPage = max(0, min(int(currentPage), max(0, self.pageCount - 1)))
        self._setContent(self.buildEntry(self.currentPage, self.pageCount))

    def getDesktopWith(self):
        return getDesktop(0).size().width()

    def _calcTextWidth(self, text, font=None, size=None):
        return ColorButtonsSequence._calcTextWidth(self, text, font, size)

    def buildEntry(self, currentPage, pageCount):
        if pageCount <= 1:
            return []
        self.l.setFont(0, self.font)
        limit = max(1, min(100, self.maxPages))
        start = max(0, min(currentPage - limit // 2, pageCount - limit))
        models = []
        if currentPage > 0 and self.showIcons in ('showAll', 'onlyFirst'):
            models.append(('arrow', self.picU if self.orientation == OR_VERTICAL else self.picL, '<'))
        for page in range(start, min(pageCount, start + limit)):
            if page == currentPage and self.currentPageStyle == 'bubbletext':
                models.append(('bubble', None, '%d / %d' % (currentPage + 1, pageCount)))
            else:
                models.append(('page', self.picPageCurrent if page == currentPage else self.picPage, '●' if page == currentPage else '·'))
        if currentPage + 1 < pageCount and self.showIcons in ('showAll', 'onlyLast'):
            models.append(('arrow', self.picD if self.orientation == OR_VERTICAL else self.picR, '>'))
        width, height = self._dimensions()
        vertical = self.orientation == OR_VERTICAL
        sizes = [max(self.itemHeight if vertical else self.itemWidth, int(self.font.pointSize) + self.bubbletextPadding if vertical else self._calcTextWidth(text) + self.bubbletextPadding * 2) if kind == 'bubble' else self.itemHeight if vertical else self.itemWidth for kind, _, text in models]
        extent = height if vertical else width
        gap = min(self.spacing, extent // max(1, len(models)))
        available = max(0, extent - gap * (len(models) - 1))
        factor = min(1.0, available / max(1, sum(sizes)))
        sizes = [int(size * factor) for size in sizes]
        offset = max(0, (extent - sum(sizes) - gap * (len(models) - 1)) // 2)
        entries = []
        for (kind, pixmap, text), size in zip(models, sizes):
            if vertical:
                w = min(width, self._calcTextWidth(text) + self.bubbletextPadding * 2 if kind == 'bubble' else self.itemWidth)
                x, y, h = max(0, (width - w) // 2), offset, size
            else:
                h = min(height, int(self.font.pointSize) + self.bubbletextPadding if kind == 'bubble' else self.itemHeight)
                x, y, w = offset, max(0, (height - h) // 2), size
            if w > 0 and h > 0:
                if pixmap is not None:
                    entries.append(MultiContentEntryPixmapAlphaBlend(pos=(x, y), size=(w, h), png=pixmap, flags=BT_SCALE))
                else:
                    if kind == 'bubble':
                        self.cornerRadius = self.bubbletextCornerRadius
                        entries += ColorButtonsSequence._rounded(self, x, y, w, h, self.bubbletextBkColor)
                    entries.append(MultiContentEntryText(pos=(x, y), size=(w, h), font=0,
                        flags=RT_BLEND | RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=text, color=self.foreColor))
            offset += size + gap
        return entries

    def applySkin(self, desktop, parent):
        from skin import parseFont, parseColor
        from Tools.LoadPixmap import LoadPixmap
        from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
        remaining = []
        for name, value in self.skinAttributes or []:
            if name in ('picPage', 'picPageCurrent', 'picL', 'picR', 'picU', 'picD'):
                setattr(self, name, LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, value), cached=True))
            elif name in ('itemWidth', 'itemHeight', 'spacing', 'maxPages', 'bubbletextPadding'):
                setattr(self, name, max(0, self.parseScale(value)))
            elif name in ('showIcons', 'currentPageStyle'):
                setattr(self, name, value)
            elif name == 'orientation':
                self.orientation = OR_VERTICAL if value == 'orVertical' else OR_HORIZONTAL
            elif name == 'bubbletextFont':
                self.font = parseFont(value, parent.scale)
            elif name in ('foregroundColor', 'bubbletextBackgroundColor'):
                setattr(self, 'foreColor' if name == 'foregroundColor' else 'bubbletextBkColor', parseColor(value).argb())
            else:
                remaining.append((name, value))
        self.skinAttributes = remaining
        return GUIAddon.applySkin(self, desktop, parent)
