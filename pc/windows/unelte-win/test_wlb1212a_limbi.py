# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Probe PC pentru cataloage reale, IPK, metadate si reimprospatarea feedului."""
import gettext
import builtins
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

IMAGE = Path(os.environ['HDS_IMAGINE'])
sys.path.insert(0, str(IMAGE / 'lib/python'))
sys.path.insert(0, str(Path(__file__).parent))
from Components import HdsOpkgWindows as W, HdsPachete as P, HdsVarianteExtensii as V


class Languages(unittest.TestCase):
    def test_installed_saved_language_becomes_active(self):
        import feed_pluginuri as F
        from Components import HdsLimbaRestaurare as R
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalogs = root / 'usr/share/enigma2/po'
            for code in ('en', 'de'):
                target = Path(tmp) / (code + '.mo')
                __import__('subprocess').run([os.environ['HDS_MSGFMT'], '-o', str(target),
                    str(IMAGE / ('po/%s.po' % code))], check=True)
            W.atomic(catalogs / 'en/LC_MESSAGES/enigma2.mo', (root / 'en.mo').read_bytes())
            directories = types.ModuleType('Tools.Directories')
            directories.SCOPE_LANGUAGE = 1
            directories.resolveFilename = lambda *a, **k: str(catalogs) + os.sep
            spec = importlib.util.spec_from_file_location('Components.Language', IMAGE / 'lib/python/Components/Language.py')
            module = importlib.util.module_from_spec(spec)
            old_gettext = getattr(builtins, '_', None)
            try:
                builtins._ = lambda text: text
                with patch.dict(sys.modules, {'Tools.Directories': directories, 'Components.Language': module}):
                    spec.loader.exec_module(module)
                    module.language.activateLanguage('de_DE')
                    self.assertEqual(module.language.getActiveLanguage(), 'en_EN')
                    metadata = {'package': 'enigma2-hdsatelit-po-de', 'version': '1',
                                'architecture': 'all', 'license': 'GPL-2.0-only'}
                    path = root / 'de.ipk'
                    F.ipk(F.tar_bytes({'control': W.serialize([metadata]).encode()}),
                          F.tar_bytes({'usr/share/enigma2/po/de/LC_MESSAGES/enigma2.mo':
                                       (root / 'de.mo').read_bytes()}), path)
                    W.Manager(root, emit=lambda line: None).install([str(path)])
                    with patch.object(R, '_politica', return_value=types.SimpleNamespace(restaureazaCatalog=lambda: None)), \
                         patch.object(R, '_aleasa', return_value='de_DE'), \
                         patch.object(R, '_catalog', return_value=str(catalogs / 'de/LC_MESSAGES/enigma2.mo')):
                        R._activeaza(refa=True)
                    self.assertEqual(module.language.getActiveLanguage(), 'de_DE')
                    self.assertEqual(builtins._('Meniu principal'), 'Hauptmenü')
            finally:
                if old_gettext is None:
                    del builtins._
                else:
                    builtins._ = old_gettext

    def test_native_names_have_glyphs_in_shipped_fallback(self):
        from fontTools.ttLib import TTFont
        font = TTFont(Path(__file__).parent / 'resurse/fonturi/unifont-16.0.04.otf')
        self.addCleanup(font.close)
        self.assertTrue(all(ord(c) in font.getBestCmap() for c in 'ქართული中文'))

    def test_license_from_feed_and_installed_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            W.prepare(root)
            index = root / 'var/lib/opkg/lists/hds-pc-bundled'
            index.write_text(W.serialize([{'package': 'enigma2-hdsatelit-po-de',
                'version': '1', 'architecture': 'all', 'license': 'GPL-2.0-only'}]))
            (root / 'etc/opkg/hds-pc-bundled.conf').write_text('src hds-pc-bundled file:///unused\n')
            with patch.dict(os.environ, {'HDS_PC': '0'}):
                p = P.incarca(str(root)).pachete['enigma2-hdsatelit-po-de']
                self.assertEqual(V.eticheta(p), 'GPL-2.0-only')
                # The cached metadata must retain License as well.
                self.assertEqual(V.eticheta(P.incarca(str(root)).pachete[p.nume]), 'GPL-2.0-only')
                W.atomic(root / 'var/lib/opkg/status', W.serialize([{'package': p.nume,
                    'version': '1', 'license': 'MIT', 'status': 'install ok installed'}]))
                index.unlink()
                self.assertEqual(V.eticheta(P.incarca(str(root)).pachete[p.nume]), 'MIT')

    def test_names_and_distinct_origins(self):
        self.assertIn('ქართული', P.numeLimba('libfontconfig-locale-ka'))
        self.assertIn('中文', P.numeLimba('libfontconfig-locale-zh-cn'))
        self.assertNotEqual(P.numeLimba('avahi-locale'),
                            P.numeLimba('gstreamer1.0-plugins-bad-locale'))

    def test_refresh_reads_current_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            feed = root / 'usr/share/hds-windows-feed'
            feed.mkdir(parents=True)
            (feed / 'Packages').write_text('Package: enigma2-hdsatelit-po-ro\nVersion: 1\n\n')
            W.prepare(root)
            index = root / 'var/lib/opkg/lists/hds-pc-bundled'
            os.utime(index, (1, 1))
            W.prepare(root, refresh=True)
            self.assertGreater(index.stat().st_mtime, time.time() - 3)
            (feed / 'Packages').write_text('Package: enigma2-hdsatelit-po-de\nVersion: 2\n\n')
            W.prepare(root, refresh=True)
            self.assertIn('po-de', index.read_text())
            # Normal polling does not rewrite the list and invalidate its own cache.
            stamp = index.stat().st_mtime_ns
            W.prepare(root)
            self.assertEqual(stamp, index.stat().st_mtime_ns)

    def test_real_catalogs_ipks_install_remove(self):
        import limbi_feed_windows as F
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            feed = root / 'usr/share/hds-windows-feed'
            rows = F.build(IMAGE, feed, msgfmt=os.environ['HDS_MSGFMT'])
            self.assertEqual(len(rows), 33)
            W.prepare(root)
            manager = W.Manager(root, emit=lambda line: None)
            for item in rows:
                with self.subTest(package=item['package']):
                    metadata, control, payload = W.read_ipk(feed / item['filename'])
                    self.assertEqual(metadata['license'], 'GPL-2.0-only')
                    self.assertEqual(metadata['license'], item['license'])
                    language = item['package'].rsplit('-', 1)[1]
                    filename = root / ('usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo' % language)
                    manager.install([item['package']])
                    with filename.open('rb') as stream:
                        catalog = gettext.GNUTranslations(stream)
                    self.assertTrue(catalog.info())
                    manager.remove([item['package']])
                    self.assertFalse(filename.exists())
            # Merge keeps unrelated packages and does not duplicate language packages.
            other = {'package': 'enigma2-plugin-softcams-fixture', 'version': '1', 'license': 'GPL-3.0-only'}
            W.atomic(feed / 'Packages', W.serialize(rows + [other]))
            again = F.build(IMAGE, feed, msgfmt=os.environ['HDS_MSGFMT'])
            all_rows = W.records((feed / 'Packages').read_text(encoding='utf-8'))
            self.assertEqual(len(all_rows), 34)
            self.assertIn(other, all_rows)

    def test_shipped_catalog_owned_and_deletion_stays_deleted(self):
        import feed_pluginuri as F
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            relative = 'usr/share/enigma2/po/de/LC_MESSAGES/enigma2.mo'
            data = b'preinstalled fixture'
            W.atomic(root / relative, data)
            W.atomic(root / 'usr/share/hds-windows-feed/Packages', W.serialize([{
                'package': 'enigma2-hdsatelit-po-de', 'version': '1', 'license': 'GPL-2.0-only',
                'hds-catalog-sha256': __import__('hashlib').sha256(data).hexdigest()}]))
            manager = W.Manager(root, emit=lambda line: None)
            self.assertIn('enigma2-hdsatelit-po-de', manager.installed)
            manager.remove(['enigma2-hdsatelit-po-de'])
            W.prepare(root)
            self.assertFalse((root / relative).exists())
            self.assertNotIn('enigma2-hdsatelit-po-de', W.Manager(root, emit=lambda line: None).installed)
            # A new factory mirror must respect the user's removal, even when
            # the application keeps the same product version and usr-target.
            W.atomic(root / relative, data)
            W.restore(root)
            self.assertFalse((root / relative).exists())
            W.atomic(root / relative, data)
            W.restore(root)
            self.assertFalse((root / relative).exists())


if __name__ == '__main__':
    unittest.main()
