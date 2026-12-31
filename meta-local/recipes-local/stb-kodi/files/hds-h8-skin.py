"""Apply the H8 software-rendering profile to the installed upstream Kodi skin."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

skin = Path(sys.argv[1])
for path in sorted((skin / 'xml').glob('*.xml')):
    tree = ET.parse(path)
    for definition in tree.findall("include[@name='DefaultBackground']/definition"):
        for control in list(definition):
            if control.tag == 'control' and (control.get('type') == 'group' or control.get('id') == '29990'):
                definition.remove(control)
        background = ET.Element('control', type='image', id='29990')
        ET.SubElement(background, 'include').text = 'FullScreenDimensions'
        ET.SubElement(background, 'texture', colordiffuse='FF101823').text = 'colors/white.png'
        ET.SubElement(background, 'visible').text = '!Player.HasVideo + ![Player.HasAudio + Visualisation.Enabled]'
        definition.insert(0, background)
    for parent in tree.iter():
        for node in list(parent):
            if node.tag == 'animation':
                parent.remove(node)
            elif node.tag in ('scrolltime', 'fadetime'):
                node.text = '0'
            elif node.tag == 'backgroundcolor' and node.text == 'background':
                node.text = 'FF101823'
    tree.write(path, encoding='utf-8', xml_declaration=True)
