# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Componente de tema legate de surse, cu durata de viata controlata de ecran."""
from Components.GUIComponent import GUIComponent
from enigma import eListbox, eListboxPythonMultiContent, gFont

# Orientarea desenului propriu nu cere aranjarea nativa in grila.
OR_HORIZONTAL = getattr(eListbox, 'orHorizontal', 2)
OR_VERTICAL = getattr(eListbox, 'orVertical', 1)
OR_GRID = getattr(eListbox, 'orGrid', 3)


class GUIAddon(GUIComponent):
    GUI_WIDGET = eListbox

    def __init__(self):
        GUIComponent.__init__(self)
        self.source = None
        self.sources = {}
        self.relatedScreen = None
        self._bindings = []
        self._active = True
        self._dead = False
        self.l = eListboxPythonMultiContent()
        self.l.setFont(0, gFont('Regular', 20))

    def parseScale(self, value):
        from skin import parseScale
        return parseScale(value)

    def _bind(self, callbacks, callback):
        if isinstance(callbacks, list) and callback not in callbacks:
            callbacks.append(callback)
            self._bindings.append((callbacks, callback))

    def _detach(self):
        for callbacks, callback in self._bindings:
            if callback in callbacks:
                callbacks.remove(callback)
        self._bindings = []

    def connectRelatedElement(self, relatedElementName, container):
        names = [name.strip() for name in relatedElementName.split(',') if name.strip()]
        if not names:
            raise ValueError('connection fara nume')
        sources = {}
        for name in names:
            sources[name] = container.session if name == 'session' else container[name]
        self._detach()
        self.sources = sources
        self.source = next(iter(sources.values())) if len(sources) == 1 else None
        self.relatedScreen = container
        for source in sources.values():
            self._bind(getattr(source, 'onChanged', None), self._sourceChanged)
            self._bind(getattr(source, 'onVisibilityChange', None), self.onSourceVisibleChanged)
        self._bind(getattr(container, 'onShow', None), self._shown)
        self._bind(getattr(container, 'onHide', None), self._hidden)

    def _shown(self):
        self._active = True
        self.onContainerShown()

    def _hidden(self):
        self._active = False

    def _sourceChanged(self):
        if not self._dead and self._active:
            self.onContainerShown()

    def onContainerShown(self):
        self._setContent([])

    def onSourceVisibleChanged(self, *args):
        self._sourceChanged()

    def _dimensions(self):
        if self.instance is not None:
            size = self.instance.size()
            return max(1, size.width()), max(1, size.height())
        return 1, 1

    def _setContent(self, entries):
        if self.l is not None:
            self.l.setItemHeight(self._dimensions()[1])
            self.l.setList([[None] + entries] if entries else [])

    def postWidgetCreate(self, instance):
        instance.setSelectionEnable(False)
        instance.setScrollbarMode(eListbox.showNever)
        instance.setContent(self.l)
        self.onContainerShown()

    def preWidgetRemove(self, instance):
        if instance is not None:
            instance.setContent(None)

    def applySkin(self, desktop, parent):
        result = GUIComponent.applySkin(self, desktop, parent)
        self.onContainerShown()
        return result

    def destroy(self):
        if getattr(self, '_dead', False):
            return
        self._detach()
        if self.l is not None:
            self.l.setList([])
        self.source = None
        self.sources.clear()
        self.relatedScreen = None
        GUIComponent.destroy(self)
        self._dead = True
