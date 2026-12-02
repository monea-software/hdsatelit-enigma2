# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bara de taste colorate si actiuni, impartita in regiuni fara suprapunere."""
from Components.Addons.ColorButtonsSequence import ColorButtonsSequence, _text
from Components.Addons.GUIAddon import OR_HORIZONTAL, OR_VERTICAL, OR_GRID
from enigma import eListbox

_COLOR_KEYS = ('key_red', 'key_green', 'key_yellow', 'key_blue')


class ScreenButtonsBar(ColorButtonsSequence):
    def __init__(self):
        ColorButtonsSequence.__init__(self)
        self.layoutStyle = 'fluidfull'
        self.actionButtonsPosition = 'farRight'
        self.spacingButtonsTight = 10
        self.spacing = 10
        self.spacingBetweenActionAndColorGroups = 40
        self.colorButtonSources = {}
        self.actionButtonSources = {}
        self.sequenceAction = []

    def onContainerShown(self):
        self.constructButtonSequence()

    def constructButtonSequence(self):
        visible = {key: source for key, source in self.sources.items() if getattr(source, 'visible', True)}
        self.colorButtonSources = {key: source for key, source in visible.items() if key in _COLOR_KEYS}
        self.actionButtonSources = {key: source for key, source in visible.items() if key not in _COLOR_KEYS}
        self.updateAddon(self.colorButtonSources, list(self.actionButtonSources.values()))

    def updateAddon(self, sequenceColor, sequenceAction):
        self.sequence = dict(sequenceColor)
        self.sequenceAction = list(sequenceAction)
        self._setContent(self.buildEntry(self.sequence, self.sequenceAction))

    def getDesktopWidth(self):
        return self.getDesktopWith()

    def _naturalExtent(self, sequence, spacing):
        vertical = self.orientation == OR_VERTICAL
        sizes = []
        for key, source in sequence.items():
            if self._available(key, source):
                text = _text(source)
                pixmap = self.pixmaps.get(key)
                icon_width = pixmap.size().width() if pixmap is not None else 0
                sizes.append(int(self.font.pointSize) + 8 if vertical else self._calcTextWidth(text) + icon_width +
                    (self.spacingPixmapText if icon_width and text else 0) + (16 if self.renderType != 'ImageTextRight' else 0))
        return sum(max(1, size) for size in sizes) + spacing * max(0, len(sizes) - 1)

    def buildEntry(self, sequence, sequenceAction):
        actions = {}
        for index, source in enumerate(sequenceAction):
            key = next((key for key, value in self.actionButtonSources.items() if value is source), 'action_%d' % index)
            actions[key] = source
        colors_active = any(self._available(key, source) for key, source in sequence.items())
        actions_active = any(self._available(key, source) for key, source in actions.items())
        width, height = self._dimensions()
        vertical = self.orientation == OR_VERTICAL
        extent = height if vertical else width
        color_gap = self.spacingButtons
        if colors_active and actions_active:
            separation = min(self.spacingBetweenActionAndColorGroups, max(0, extent // 4))
            free = max(0, extent - separation)
            natural_actions = self._naturalExtent(actions, self.spacing)
            natural_colors = self._naturalExtent(sequence, color_gap)
            if natural_actions + natural_colors > free:
                color_gap = min(color_gap, self.spacingButtonsTight)
                natural_colors = self._naturalExtent(sequence, color_gap)
            action_extent = min(max(1, natural_actions), max(1, free - min(natural_colors, free // 2)))
            color_extent = max(0, free - action_extent)
            if self.actionButtonsPosition == 'right' and self.layoutStyle == 'fluid':
                color_extent = min(color_extent, natural_colors)
            actions_first = self.actionButtonsPosition not in ('right', 'farRight')
            color_start = action_extent + separation if actions_first else 0
            action_start = 0 if actions_first else extent - action_extent if self.actionButtonsPosition == 'farRight' else color_extent + separation
        else:
            color_extent = extent if colors_active else 0
            action_extent = extent if actions_active else 0
            color_start = action_start = 0
            if actions_active and not colors_active and self.actionButtonsPosition == 'farRight':
                action_extent = min(extent, self._naturalExtent(actions, self.spacing))
                action_start = extent - action_extent
        def region(start, size):
            return (0, start, width, size) if vertical else (start, 0, size, height)
        entries = []
        if colors_active and color_extent > 0:
            entries += self._buildRegion(sequence, region(color_start, color_extent), spacing=color_gap)
        if actions_active and action_extent > 0:
            entries += self._buildRegion(actions, region(action_start, action_extent), spacing=self.spacing, style='fluid')
        return entries

    def applySkin(self, desktop, parent):
        remaining = []
        spacing_names = {'spacingColor': 'spacingButtons', 'spacingColorTight': 'spacingButtonsTight',
            'spacingAction': 'spacing', 'spacingActionColorGroups': 'spacingBetweenActionAndColorGroups'}
        for name, value in self.skinAttributes or []:
            if name == 'actionButtonsPos':
                self.actionButtonsPosition = value
            elif name in spacing_names:
                setattr(self, spacing_names[name], max(0, self.parseScale(value)))
            else:
                remaining.append((name, value))
        self.skinAttributes = remaining
        return ColorButtonsSequence.applySkin(self, desktop, parent)
