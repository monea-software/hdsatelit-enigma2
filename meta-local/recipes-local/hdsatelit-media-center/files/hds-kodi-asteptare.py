"""Dialoguri proprii H8, aplicate dupa instalarea temei pentru randare software."""
# Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

TEXTE = {
    'en': 'Please wait, loading the menu...',
    'ro': 'Așteptați, se încarcă meniul...',
    'de': 'Bitte warten, das Menü wird geladen...',
    'ar': 'يرجى الانتظار، جارٍ تحميل القائمة...',
    'ca': 'Espereu, s’està carregant el menú...',
    'hr': 'Pričekajte, izbornik se učitava...',
    'cs': 'Čekejte prosím, načítá se nabídka...',
    'da': 'Vent venligst, menuen indlæses...',
    'nl': 'Even geduld, het menu wordt geladen...',
    'et': 'Palun oodake, menüü laadimine...',
    'fi': 'Odota, valikkoa ladataan...',
    'fr': 'Veuillez patienter, chargement du menu...',
    'el': 'Περιμένετε, γίνεται φόρτωση του μενού...',
    'hu': 'Kérjük, várjon, a menü betöltése folyamatban...',
    'lt': 'Palaukite, įkeliamas meniu...',
    'lv': 'Lūdzu, uzgaidiet, tiek ielādēta izvēlne...',
    'is': 'Vinsamlegast bíðið, verið er að hlaða valmyndinni...',
    'it': 'Attendere, caricamento del menu...',
    'no': 'Vennligst vent, menyen lastes inn...',
    'nb': 'Vennligst vent, menyen lastes inn...',
    'pl': 'Proszę czekać, trwa wczytywanie menu...',
    'pt': 'Aguarde, a carregar o menu...',
    'ru': 'Подождите, загружается меню...',
    'sr': 'Сачекајте, мени се учитава...',
    'sk': 'Počkajte, načítava sa ponuka...',
    'sl': 'Počakajte, nalaganje menija...',
    'es': 'Espere, se está cargando el menú...',
    'sv': 'Vänta, menyn läses in...',
    'tr': 'Lütfen bekleyin, menü yükleniyor...',
    'uk': 'Зачекайте, завантажується меню...',
    'uz': 'Iltimos, kuting, menyu yuklanmoqda...',
    'sq': 'Ju lutemi prisni, menyja po ngarkohet...',
    'bg': 'Моля, изчакайте, менюто се зарежда...',
    'fy': 'Wachtsje efkes, it menu wurdt laden...',
}
TARI = {'en': 'gb', 'ar': 'sa', 'ca': 'es', 'cs': 'cz', 'da': 'dk',
        'el': 'gr', 'et': 'ee', 'sv': 'se', 'uk': 'ua', 'sq': 'al',
        'sr': 'rs', 'sl': 'si', 'fy': 'nl', 'nb': 'no'}
ID = 31991


def dialog():
    root = ET.Element('window')
    ET.SubElement(root, 'zorder').text = '100'
    controls = ET.SubElement(root, 'controls')
    group = ET.SubElement(controls, 'control', type='group')
    # CMediaWindow cere busy dupa100ms. Afisarea grupului dupa inca200ms evita clipirea.
    ET.SubElement(group, 'animation', effect='fade', start='0', end='100',
                  time='0', delay='200').text = 'WindowOpen'

    def control(parent, kind, left, top, width, height):
        node = ET.SubElement(parent, 'control', type=kind)
        for name, value in (('left', left), ('top', top), ('width', width), ('height', height)):
            ET.SubElement(node, name).text = str(value)
        return node

    panel = control(group, 'image', 180, 330, 1560, 360)
    ET.SubElement(panel, 'texture', colordiffuse='F0101823').text = 'colors/white.png'
    spinner = control(group, 'group', 928, 385, 64, 64)
    ET.SubElement(spinner, 'animation', effect='rotate', start='0', end='360',
                  center='auto', time='1000', loop='true', condition='true').text = 'Conditional'
    for left, top, color in ((28, 0, 'FFFFFFFF'), (56, 28, 'FF99CFFF'),
                             (28, 56, 'FF4488BB'), (0, 28, 'FF225577')):
        dot = control(spinner, 'image', left, top, 8, 8)
        ET.SubElement(dot, 'texture', colordiffuse=color).text = 'colors/white.png'
    label = control(group, 'label', 240, 490, 1440, 140)
    for name, value in (('font', 'font45'), ('textcolor', 'FFFFFFFF'),
                        ('align', 'center'), ('aligny', 'center'),
                        ('wrapmultiline', 'true'), ('label', '$LOCALIZE[%s]' % ID)):
        ET.SubElement(label, name).text = value
    return ET.ElementTree(root)


def aplica(skin):
    skin = Path(skin)
    xml = skin / 'xml'
    paths = set((skin / 'language').glob('resource.language.*/strings.po'))
    for lang in TEXTE:
        paths.add(skin / 'language' / ('resource.language.%s_%s' % (lang, TARI.get(lang, lang))) / 'strings.po')
    traduceri = []
    for path in sorted(paths):
        lang = path.parent.name.removeprefix('resource.language.').split('_')[0]
        text = TEXTE.get(lang, TEXTE['en'])
        content = path.read_text(encoding='utf-8') if path.exists() else 'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
        marker = 'msgctxt "#%s"' % ID
        if marker in content:
            # Nu suprascriem o traducere straina care ar putea avea acelasi identificator.
            if '\nmsgid "Please wait, loading the menu..."' not in content.split(marker, 1)[1].split('\n\n', 1)[0]:
                raise ValueError('Identificator ocupat: %s in %s' % (ID, path))
            continue
        content += '\n\n%s\nmsgid %s\nmsgstr %s\n' % (
            marker, json.dumps(TEXTE['en'], ensure_ascii=False),
            json.dumps(text, ensure_ascii=False) if lang != 'en' else '""')
        traduceri.append((path, content))
    # Verificam toate coliziunile inainte de a modifica vreun dialog sau traducere.
    for path, content in traduceri:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    xml.mkdir(parents=True, exist_ok=True)
    data = ET.tostring(dialog().getroot(), encoding='utf-8', xml_declaration=True)
    for name in ('DialogBusy.xml', 'DialogBusyNoCancel.xml'):
        path = xml / name
        if not path.exists() or path.read_bytes() != data:
            nou = path.with_suffix('.xml.hds-nou')
            nou.write_bytes(data)
            nou.replace(path)


if __name__ == '__main__':
    aplica(sys.argv[1])
