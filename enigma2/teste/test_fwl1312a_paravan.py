# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# FWL1312A (13.12.2026): fara ferestrele Windows Firewall pentru emulatoare si fara cererea de administrator la instalare.
# Emulatoarele asculta pe 127.0.0.1 din binar (unelte/win/acces_windows_compat.h, proba reala: unelte/win/proba_paravan_module.py);
# aici: instalatorul nu mai cere drepturi la instalare, „Acces din retea” pune si regulile emulatoarelor, dezinstalarea le
# sterge, iar fisierele de pornire ale modulului nu rescriu configurarea omului.
import os, sys, tempfile

AICI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.join(AICI, "..", "win", "instalator")
MODULE = ("oscam", "oscam-emu", "oscam-retuned", "oscam-smod", "ncam")


def _citeste(nume):
    with open(os.path.join(INST, nume), encoding="utf-8") as f:
        return f.read()


def test_instalarea_fara_cerere_de_administrator():
    iss = _citeste("hdsatelit.iss")
    run = iss.split("[Run]", 1)[1].split("\n[", 1)[0]
    activ = [r for r in run.splitlines() if r.strip() and not r.lstrip().startswith(";")]
    assert not any("descoperire-firewall" in r for r in activ), activ
    # singura cerere ramasa e bifa de paravan, din fabrica Nu
    assert [r for r in activ if "RunAs" in r] and all("Check: BifaFirewall" in r for r in activ if "RunAs" in r)
    assert "CasetaFirewall.Checked := False;" in iss


def test_acces_din_retea_pune_si_sterge_regulile_emulatoarelor():
    cmd = _citeste("reguli-firewall.cmd")
    assert "for %%M in (" + " ".join(MODULE) + ") do (" in cmd
    assert 'program="%APP%versiuni\\%V%\\usr\\bin\\hds-cam\\%%M\\%%M.exe"' in cmd
    assert 'program="%APP%radacina\\usr\\bin\\hds-cam\\%%M\\%%M.exe"' in cmd
    assert cmd.index("hds-cam") < cmd.index(":descoperire")   # nu si in modul numai-mDNS
    iss = _citeste("hdsatelit.iss")
    for m in MODULE:
        assert 'delete rule name=""HD Satelit Windows (%s)""' % m in iss


def test_fisierele_de_pornire_nu_rescriu_configurarea():
    sys.path.insert(0, os.path.join(AICI, "..", "lib", "python"))
    if sys.platform != "win32":
        return
    from Components import HdsAccesWindows as W
    with tempfile.TemporaryDirectory() as r:
        d = W.pregateste_configurarea(r, "oscam-retuned")
        assert d.name == "oscam" and (d / "oscam.conf").is_file()
        (d / "oscam.conf").write_text("[global]\n# al omului\n", encoding="utf-8")
        W.pregateste_configurarea(r, "oscam-retuned")
        assert (d / "oscam.conf").read_text(encoding="utf-8") == "[global]\n# al omului\n"
        assert (W.pregateste_configurarea(r, "ncam") / "ncam.server").is_file()


if __name__ == "__main__":
    test_instalarea_fara_cerere_de_administrator()
    test_acces_din_retea_pune_si_sterge_regulile_emulatoarelor()
    test_fisierele_de_pornire_nu_rescriu_configurarea()
    print("ok")
