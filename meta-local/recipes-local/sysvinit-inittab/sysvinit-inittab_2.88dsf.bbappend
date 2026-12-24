# HDSatelit, 21.09.2026 (AGENTS.md, "Decizie a proprietarului... flash direct"; STADIU-PROIECT-IMAGINE.md,
# sectiunea 21.09.2026 "plasa de siguranta pentru pornirea NATIVA"): adauga un proces separat, supravegheat
# direct de init, care hraneste watchdogul hardware (/dev/watchdog) cat timp enigma2 e sanatos -- daca
# enigma2 (sau tot sistemul) se blocheaza complet pe pornirea nativa de pe flash, contorul hardware
# forteaza singur o repornire dura, fara sa mai fie nevoie ca userul sa scoata receptorul din priza.
#
# Folosit STRICT do_install:append() (NU o redefinire completa a do_install) -- reteta de baza e deja
# suprascrisa complet de meta-oe-alliance/meta-oe/recipes-core/sysvinit/sysvinit-inittab_2.88dsf.bbappend
# (fisier comun, citit doar pentru intelegere, nimic copiat -- cf. AGENTS.md regula #0), care instaleaza
# linia "gui:3:respawn:/usr/bin/enigma2.sh". O redefinire completa aici, in stratul nostru (prioritate 100,
# cea mai mare), ar fi INLOCUIT acea functie in loc sa se adauge la ea, pierzand linia "gui" -- do_install
# se aplica in ordinea layerelor, dar :append lucreaza pe orice a rezultat deja din reteta + celelalte
# bbappend-uri, deci e sigur indiferent de ordinea de incarcare a layerelor.

do_install:append() {
    echo "" >> ${D}${sysconfdir}/inittab
    echo "# HDSatelit: paznic watchdog hardware, independent de enigma2 (STADIU-PROIECT-IMAGINE.md, 21.09.2026)" >> ${D}${sysconfdir}/inittab
    echo "wdg:3:respawn:/usr/bin/hds-watchdog.py" >> ${D}${sysconfdir}/inittab
}

# HDSatelit: init4 opreste numai interfata, fara SIGKILL de la init in DVB.
PR:append = ".hdsrli1"

python hds_gui_nivel() {
    import pathlib
    import re

    cale = pathlib.Path(d.getVar("D")) / d.getVar("sysconfdir").lstrip("/") / "inittab"
    text = cale.read_text(encoding="utf-8")
    vechi = "gui:3:respawn:/usr/bin/enigma2.sh"
    gui = "gui:34:respawn:/usr/bin/enigma2.sh"
    controale = ("hg3:3:wait:/usr/bin/enigma2.sh --nivel3\n"
                 "hg4:4:wait:/usr/bin/enigma2.sh --nivel4")
    unic = len(re.findall(r"(?m)^gui:", text)) == 1
    rc3 = "l3:3:wait:/etc/init.d/rc 3"
    rc4 = "l4:4:wait:/etc/init.d/rc 4"
    if any(len(re.findall(r"(?m)^" + re.escape(linie) + r"$", text)) != 1 for linie in (rc3, rc4)):
        bb.fatal("HDSatelit: intrarile rc3/rc4 din inittab nu sunt cele asteptate")
    if (gui in text and controale in text and unic
            and len(re.findall(r"(?m)^hg[34]:", text)) == 2
            and text.index(controale) < min(text.index(rc3), text.index(rc4))):
        return
    if not unic or len(re.findall(r"(?m)^" + re.escape(vechi) + r"$", text)) != 1:
        bb.fatal("HDSatelit: intrarea gui din inittab nu este cea asteptata")
    if re.search(r"(?m)^hg[34]:", text):
        bb.fatal("HDSatelit: identificator de control runlevel deja ocupat")
    # Oprirea DVB precede scripturile rc4, care pot opri servicii ale platformei.
    pozitie = min(text.index(rc3), text.index(rc4))
    text = text[:pozitie] + controale + "\n" + text[pozitie:]
    text = re.sub(r"(?m)^" + re.escape(vechi) + r"$", lambda m: gui, text)
    cale.write_text(text, encoding="utf-8", newline="\n")
}

do_install[postfuncs] += " hds_gui_nivel"
