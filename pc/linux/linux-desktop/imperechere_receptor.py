# -*- coding: utf-8 -*-
"""HD Satelit Linux: imperecherea cu un receptor real (plugin HdsTunerRetea) pentru proba tunerului din retea.
Cere PIN-ul (afisat pe ecranul receptorului): salveaza o captura (/grab) in dosarul de iesire si asteapta PIN-ul in fisierul
<iesire>/pin.txt (scris de cel care il citeste de pe captura), apoi scrie cheia de imperechere in <iesire>/cheie.json (0600).
Folosire: py -3.12 imperechere_receptor.py <ip> <port> <dosar-iesire>"""
import json, os, sys, time, urllib.request
AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AICI, '..', 'emulator', 'receptoare'))
import client_hdstr as C  # noqa: E402
P = C.P
ip, port, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
os.makedirs(out, exist_ok=True)
fpin = os.path.join(out, 'pin.txt')
if os.path.exists(fpin): os.remove(fpin)


def cere_pin(_r):
    try:
        open(os.path.join(out, 'grab-pin.jpg'), 'wb').write(urllib.request.urlopen('http://%s/grab?format=jpg' % ip, timeout=15).read())
    except Exception as e:
        print('grab esuat', e)
    print('captura pentru PIN gata, astept', fpin, flush=True)
    for _ in range(1100):
        if os.path.exists(fpin) and open(fpin).read().strip():
            return open(fpin).read().strip()
        time.sleep(0.1)
    return None


cid = P.aleator(16)
sid, k = C.imperecheaza(ip, cid, 'HD-Satelit-Linux', cere_pin, port)
fd = os.open(os.path.join(out, 'cheie.json'), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.write(fd, json.dumps({'client_id': P.hex_din(cid), 'cheie': P.hex_din(k), 'nume_client': 'HD-Satelit-Linux', 'server_id': sid}).encode())
os.close(fd)
print('imperecheat cu', sid, flush=True)
