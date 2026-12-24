"""Optional artwork sizing in the installed Kodi dependency, without bundled skin sources."""
from copy import deepcopy
from pathlib import Path
import re
import xml.etree.ElementTree as ET

SETTING = 'hds_artwork_large'
NAMES = ('InfoWallMovieLayout', 'InfoWallMusicLayout')
COORDINATES = ('left', 'top', 'right', 'bottom', 'width', 'height', 'textoffsetx', 'textoffsety', 'bordersize')


def number(value):
    return str(round(int(value) * 1.25)) if re.fullmatch(r'-?\d+', value or '') else value


def scale(node):
    for child in node.iter():
        if child.tag in COORDINATES:
            child.text = number(child.text)
        for key in ('width', 'height'):
            if key in child.attrib:
                child.set(key, number(child.get(key)))
        if child.tag == 'animation' and 'center' in child.attrib:
            child.set('center', ','.join(number(v.strip()) for v in child.get('center').split(',')))


def prepare(skin):
    paths = sorted((Path(skin) / 'xml').glob('*.xml'))
    trees = {path: ET.parse(path) for path in paths}
    definitions = {}
    for tree in trees.values():
        for node in tree.getroot().findall('include'):
            if node.get('name') in NAMES:
                definitions[node.get('name')] = node
    if set(definitions) != set(NAMES):
        raise ValueError('Media Center: movie/music artwork definitions missing')
    # A second install pass must not compound the dimensions or conditions.
    if any(tree.getroot().find("include[@name='HdsLargeInfoWallMovieLayout']") is not None for tree in trees.values()):
        return 0
    changed = set()
    layouts = 0
    for path, tree in trees.items():
        root = tree.getroot()
        for node in list(root):
            if node.tag == 'include' and node.get('name') in NAMES:
                large = deepcopy(node)
                large.set('name', 'HdsLarge' + node.get('name'))
                scale(large)
                root.append(large)
                changed.add(path)
        for panel in root.iter('control'):
            if panel.get('type') != 'panel':
                continue
            for node in list(panel):
                if node.tag not in ('itemlayout', 'focusedlayout'):
                    continue
                refs = [n for n in node.iter('include') if (n.get('content') or n.text or '').strip() in NAMES]
                if not refs:
                    continue
                large = deepcopy(node)
                # The group's top offset belongs to the window header, not to the artwork cell.
                offsets = [(n, n.text) for n in large.findall('./control/top')]
                scale(large)
                for n, value in offsets:
                    n.text = value
                for n in large.iter('include'):
                    name = (n.get('content') or n.text or '').strip()
                    if name in NAMES:
                        if 'content' in n.attrib:
                            n.set('content', 'HdsLarge' + name)
                        else:
                            n.text = 'HdsLarge' + name
                condition = node.get('condition')
                prefix = '[' + condition + '] + ' if condition else ''
                node.set('condition', prefix + '!Skin.HasSetting(' + SETTING + ')')
                large.set('condition', prefix + 'Skin.HasSetting(' + SETTING + ')')
                panel.insert(list(panel).index(node), large)
                layouts += 1
                changed.add(path)
    if layouts < 4:
        raise ValueError('Media Center: movie/music wall layouts missing')
    for path in sorted(changed):
        trees[path].write(path, encoding='utf-8', xml_declaration=True)
    return layouts


if __name__ == '__main__':
    import sys
    print('Media Center: larger artwork layouts:', prepare(sys.argv[1]))
