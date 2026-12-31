# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Regresii Windows: identitate, pagini, metadata si proces CAM fara interpretori."""
import builtins
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, mock_open

ROOT = Path(os.environ.get('HDS_IMAGINE', '$HDS_RADACINA/hdsatelit-image-wcs1212b'))
sys.path.insert(0, str(ROOT / 'lib/python'))
builtins._ = lambda x: x
from Components import About as A, HdsInterfeteCam as I, HdsModuleAcces as H


class Windows(unittest.TestCase):
    def test_build_metadata(self):
        d = {'version': '0.8.1', 'build': 'test-build', 'enigma': '0.8.0 2026-12-12 (test-build)'}
        with patch('builtins.open', mock_open(read_data=json.dumps(d))):
            self.assertEqual(A.about.getImageVersionString(), '0.8.1 (test-build)')
            self.assertEqual(A.about.getEnigmaVersionString(), d['enigma'])

    def test_native_process(self):
        from Components import HdsWindowsInfo as W
        p = W.proces(os.getpid())
        self.assertEqual(p['pid'], os.getpid())
        self.assertEqual(W.proces(os.getpid())['identitate'], p['identitate'])
        self.assertGreater(W.uptime(), 0)
        self.assertIn(os.getpid(), [x['pid'] for x in W.procese()])
        self.assertIn('Windows', A.about.getKernelVersionString())
        self.assertNotIn('unknown', A.about.getUptimeString())

    def test_windows_version_without_manifest(self):
        from Components import HdsWindowsInfo as W
        with patch.object(sys, 'getwindowsversion', return_value=SimpleNamespace(major=6, build=9200, platform_version=(10, 0, 26100))):
            self.assertEqual(W.sistem(), 'Windows 11 (26100)')

    def test_native_pages(self):
        from Components import HdsWindowsInfo as W
        for page in ('receptor', 'memorie', 'stocare', 'retea', 'hdmi'):
            text = W.textPagina(page)
            self.assertTrue(text, page)
            for bad in ('/proc', 'unavailable', 'necunoscut', 'senzor lipsă', 'Nucleu Linux'):
                self.assertNotIn(bad, text, page)

    def test_hdmi_same_for_tv_web(self):
        from Components import HdsHdmiDate as D
        d = D.citeste()
        self.assertTrue(d.gasit)
        self.assertIn('Afișaj Windows', str(D.coloane(d)))
        self.assertNotIn('/proc', str(D.pagini_brute(d)))

    def test_cam_does_not_match_shell(self):
        from Components import HdsWindowsInfo as W
        s = SimpleNamespace(nume='softcam.proba', interpretor='/bin/sh.exe',
                            cai={'/bin/sh.exe': '/bin/sh.exe', '/usr/softcams/proba.exe': '/usr/softcams/proba.exe'})
        with patch.object(W, 'procese', return_value=[{'pid': 42, 'nume': 'SH.EXE'}]), \
             patch.object(W, 'proces', return_value={'exe': '/bin/sh.exe'}):
            self.assertEqual(H.pornite(H.SistemAcces(), [s]), {})
        with patch.object(W, 'procese', return_value=[{'pid': 43, 'nume': 'proba.exe'}]), \
             patch.object(W, 'proces', return_value={'exe': '/usr/softcams/proba.exe'}):
            self.assertEqual(H.pornite(H.SistemAcces(), [s]), {'softcam.proba': [43]})

    def test_card_state_native_identity(self):
        from Components import HdsDiagnosticAcces as D, HdsWindowsInfo as W
        self.assertEqual(D._identitate_carduri(H.SistemAcces(), os.getpid()), W.proces(os.getpid())['identitate'])
        with patch.object(H, 'feluri_de_aratat', return_value=[]):
            self.assertEqual(D._citeste_carduri(), ({'stare': 'neinstalat'}, []))
        self.assertNotIn('cunoscute', D.text_carduri({'stare': 'neinstalat'}))

    def test_no_sensor_refresh_overwrites_card_state(self):
        from Components import HdsProcesor as P
        with patch.object(P, 'citireFundal', side_effect=AssertionError('Linux sensor read')):
            e = SimpleNamespace(procesorVii=SimpleNamespace(text=lambda *a: 'stale'))
            self.assertEqual(P.textEcranInformatii(e, ['current'], ['end']), 'current\nend')

    def test_card_refresh_keeps_last_identified_state(self):
        from Components import HdsDiagnosticAcces as D
        cache = D.CacheCarduri()
        cache.semn = (0, False)
        cache.citit_la = 100
        cache.date = {'stare': 'neinstalat'}
        with patch.object(D, '_semn_carduri', return_value=cache.semn), \
             patch.object(D.time, 'monotonic', return_value=106), \
             patch.object(D.threading, 'Thread'):
            self.assertEqual(cache.stare()['stare'], 'neinstalat')
            self.assertTrue(cache.in_lucru)


if __name__ == '__main__':
    unittest.main()
