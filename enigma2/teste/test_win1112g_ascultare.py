# WIN1112G: HD Satelit Windows asculta numai pe 127.0.0.1 cat accesul din retea nu e pornit (HdsWindowsCompat muta bind-ul pe bucla locala).
# Proba ruleaza un Python separat (variabila se citeste la import). Pe codul vechi (fara patch) bind("0.0.0.0") da 0.0.0.0 si proba pica.
import os, subprocess, sys, textwrap

COD = textwrap.dedent('''
    import sys, socket
    sys.path.insert(0, r"%s")
    import HdsWindowsCompat
    out = []
    for adr in ("", "0.0.0.0"):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind((adr, 0)); out.append(s.getsockname()[0]); s.close()   # port 0 (client): neschimbat
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("0.0.0.0", 38417)); out.append(s.getsockname()[0]); s.close()
    print(",".join(out))
''')

def _ruleaza(valoare):
    aici = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "win", "python")
    env = dict(os.environ)
    env.pop("HDS_ACCES_RETEA", None)
    if valoare is not None:
        env["HDS_ACCES_RETEA"] = valoare
    r = subprocess.run([sys.executable, "-c", COD % os.path.abspath(aici)], env=env, capture_output=True, text=True, timeout=60)
    return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr

def test_win1112g_implicit_numai_local():
    if sys.platform != "win32":
        return
    assert _ruleaza("0") == "0.0.0.0,0.0.0.0,127.0.0.1"   # port 0 neschimbat, port hotarat pe 127.0.0.1

if __name__ == "__main__":
    test_win1112g_implicit_numai_local()
    print("ok")
