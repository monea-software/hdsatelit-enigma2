# Pluginuri in HD Satelit Linux

Linux si Windows folosesc acelasi motor IPK propriu, `Components/HdsOpkgWindows.py`
(numele este pastrat pentru compatibilitatea cu WPL1212A), acelasi ecran Extensii
si aceeasi pagina web. Linux il activeaza prin `HDS_PROGRAM=linux`.

Configurarea este `root/etc/opkg/hds-pc.conf`, in datele personale deja alese
de lansator: XDG pentru .deb, respectiv datele portabile pentru AppImage.
Sursele se gestioneaza din Extensii > Surse. Se citesc Packages(.gz), IPK ar/tar,
Depends cu versiuni/alternative, status si liste opkg. Nu necesita root.

Sursele implicite, identice cu Windows pentru catalog si pachetele independente:

- `https://stb.hdsatelit.com/feed/public/0.8.0/all`
- `https://stb.hdsatelit.com/feed/public/0.8.0/cortexa15hf-neon-vfpv4` (catalog)
- `https://stb.hdsatelit.com/feed/externe/feed-070/cortexa15hf-neon-vfpv4` (catalog)
- `https://stb.hdsatelit.com/feed/public/0.8.0/x86_64`
- `https://stb.hdsatelit.com/feed/public/0.8.0/hdspc`

Arhitecturile instalabile sunt all/noarch/any/x86_64/hdspc. Varianta nativa
compatibila are prioritate fata de catalogul receptorului, chiar daca acesta are
o versiune mai noua. Pachetele fara varianta x86_64 sau fara dependinte compatibile
raman vizibile cu motivul. Fisierele ELF ARM/MIPS sau Windows dintr-un pachet all
sunt refuzate. Pentru bytecode fara sursa se verifica ABI-ul Python.

La 12.12.2026 adresele publice x86_64 si hdspc raspund 404. Acest lucru nu opreste
folosirea sursei all. Feedul nativ trebuie construit/publicat de coordonator;
aceasta sarcina nu publica si nu ruleaza bitbake. Pentru ABI-ul OE complet,
produsul se asambleaza din rootfs-ul hdspc prin `fa_din_rootfs.sh`.

`instaleaza_pluginuri.sh APP [ARBORE_IMAGINE]` include motorul si lansatorul lui.
Este chemat de constructia clasica si de cea din rootfs. `HDS_IMAGINE` poate indica
arborele reunit cand se probeaza un rezultat deja construit. Ambalarea .deb si
AppImage preia aceeasi aplicatie. Python 3.13 foloseste libzstd inclus pentru IPK
zstd; Python 3.14 poate folosi `compression.zstd`.

La pornire, directoarele enigma2 si modulele Python sunt pregatite in stratul
personal. Actualizarea aplicatiei inlocuieste numai fisierele incluse care nu au
fost schimbate de utilizator sau de manager. Pluginurile si setarile raman in
acelasi loc. Nu se scrie in AppImage-ul montat sau in /usr al gazdei.

Scripturile IPK raman neschimbate si primesc IPKG_INSTROOT, OPKG_OFFLINE_ROOT si D.
Se pastreaza permisiunile executabile. Instalarea si stergerea refac fisierele si
starea la esecul scripturilor; efectele externe ale unui script nu sunt o
tranzactie generala a sistemului gazda.

Probe WSL: `test_lxp1212a_pluginuri.py`, `test_lxp1212a_overlay.py`, cu
`HDS_PROGRAM=linux HDS_IMAGINE=/cale/arbore`. `proba_pluginuri.py install`, apoi
`restart`, apoi `delete`, foloseste API-ul Extensii al copiei proprii (adresa din
HDS_PROBA_WEB si jurnalele in HDS_PROBA_IESIRE). Cele trei IPK originale sunt
HdsAvioane, tvManager si HdsRuteVechi.
