# SPDX-License-Identifier: GPL-2.0-only
"""An ACE800BT in standby retains its bond. No other device gains this exception."""
import runpy
from pathlib import Path
from unittest.mock import patch

def test_ace():
    m = runpy.run_path(str(Path(__file__).resolve().parents[2]/'lib/python/Components/HdsBluetooth.py'))
    info = 'Name: ACE800BT\nPaired: yes\nTrusted: yes\nBonded: yes\nConnected: no\nUUID: 00001812-0000\n'
    assert m['_aceInRepaus'](info)
    for field in ('ACE800BT','Paired','Trusted','Bonded','00001812-','Connected: no'):
        assert not m['_aceInRepaus'](info.replace(field,'other'))
    mgr=m['Manager']()
    mgr._controler=lambda:None
    mgr._verifica_hid=lambda _:None
    mgr._lista=lambda:None
    ident='00:00:00:00:00:00'
    calls=[]
    def command(cmd, **kw):
        calls.append(cmd[0])
        if cmd[0]=='connect': raise RuntimeError('bluez')
        return info
    mgr._cere=command
    with patch('builtins._', lambda x:x,create=True), patch('glob.glob',return_value=[]), patch.dict(mgr._lucreazaRadio.__globals__,{'_omite':lambda *a:None}):
        mgr._lucreazaRadio('asociaza',ident)
        # the correction cannot bring catalogues: English where the text is not translated, Romanian in Romanian
        assert mgr.message == 'The ACE800BT remote is paired. Press a key on it to reconnect.', mgr.message
        with patch.dict(mgr._lucreazaRadio.__globals__,{'_inRomana':lambda:True}):
            mgr._lucreazaRadio('asociaza',ident)
            assert 'reconectare' in mgr.message, mgr.message
        assert 'trust' in calls and 'remove' not in calls
        info=info.replace('Connected: no','Connected: yes')
        mgr._lucreazaRadio('asociaza',ident)
        assert 'și conectată' in mgr.message, mgr.message
if __name__=='__main__': test_ace()
