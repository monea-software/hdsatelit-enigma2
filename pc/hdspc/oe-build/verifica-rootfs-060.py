# Verificarile cerute pentru 0.6.0 (verifica-rootfs-060.py): toate cele ale lui 0.5.0 de mai jos (feedul public 0.6.0,
# image-version 0060) plus blocul 0.6.0, imaginea CURATA pentru descarcarea de pe sit: cade la authorized_keys (dropbear,
# .ssh) si chei de gazda gata facute, .netrc, sursa de feed de PROBA (hdsatelit-proba-feed.conf sau "proba" in
# /etc/opkg), chei de traducere sau de subtitrari (Azure, DeepL, Groq, Google si altele, dupa numele fisierului si dupa
# forma cheilor), jetoane web scrise in fisiere, adrese din reteaua de acasa (192.168.1.x) in fisiere de configurare,
# cai ale PC-ului (D:/Programare, /mnt/d, adely, C:/Users), fisiere si valori de amprenta ale lui .122 (machine-id,
# cheia de gazda, amprenta modelului, adresele MAC, citite din copiile de pe PC si niciodata tiparite), upd_path= in
# marcajul de model (AMANAT); scrie in --raport starea parolei root si a SSH-ului la prima pornire (nu o schimba).
# Ce era la 0.5.0:
# Verificarile cerute pentru 0.5.0 (ca verifica-rootfs-040.py, plus blocul 0.5.0: jurnalul sistemului, modprobe.d,
# paznicul r5, avahi strans, scriptul udhcpc, wpa_supplicant.conf fara retea; lotul dash-050: dashdemux, adica
# usr/lib/gstreamer-1.0/libgstdash.so cu bibliotecile lui si tot ce cere el prin NEEDED; lotul hls-050: hlsdemux, adica
# usr/lib/gstreamer-1.0/libgsthls.so si tot ce cere el prin NEEDED, cu libcrypto.so.3; lotul strat-050: paza rutei
# hds-netguard in paznic, showiframe pornit din enigma2.sh fara variabilele de proxy, hds-ipv6 in rcS la S40, fara semnul
# etc/hds-ipv6-pornit, fara randuri ipv6 in sysctl, usr/bin/odhcp6c = poarta semnului si programul ELF in
# usr/libexec/hds-odhcp6c, usr/lib/libdvbcsa.so.1 cu tot ce cere, niciun hds-decodare) pe care
# pregateste-imagine-050.sh nu le face
# (sau le face numai in manifest), direct
# pe rootfs.tar.bz2 scos din zip (numai citire), dupa verifica-rootfs-016.py:
#   - modelele OCR din imagine: exact cele 8 limbi (ron fra pol deu ces hun spa ita) + modele.json + LICENSE;
#   - egalizatorul: siruri HdsEgalizator in usr/bin/enigma2, modulele Python ale lui;
#   - navigatorul web (din 0.2.6): lansatorul, procesele si biblioteca WPE, ICU, fonturile DejaVu, pluginul enigma2 si
#     pagina web, pornirea HbbTV; utilizatorul de sistem hdsnav (fara shell, acasa /var/lib/hds-navigator, in grupul
#     video); Modem si EmulatorMouse lipsa (scoase in 0.2.6); fara decodor AAC nou (faad, fdk-aac); gst-libav si
#     FFmpeg au voie din 0.4.0 (FFmpeg-ul nostru, LGPL, cerut in blocul 0.4.0);
#   - 0.2.7: obiectele HbbTV ale lansatorului (usr/share/hds-navigator/hds-hbbtv.js, H3), favoritele dintr-o apasare
#     (Components/HdsFavorite), ecranul vechi Screens/HdsHbbTV lipsa (scos in H3), semnul rosu (Components/Sources/
#     CurrentService cu evHBBTVInfo), drepturile nodurilor din /dev (etc/init.d/hds-noduri 0755, fara CR, cu asteptarea
#     dupa mdev si cele trei liste exacte; etc/rcS.d/S42hds-noduri spre ../init.d/hds-noduri; grupul tty);
#     usr/bin/hds-navigator cu puntea HbbTV (H3) si optiunile chenarului reglabil (chenar-027; PV 0.5.0);
#   - 0.2.8: lansatorul 0.6.0 (usr/bin/hds-navigator cu marire-la-copiere, MARIRE-LA-COPIERE 1.5 si VIZIBIL %d: h4-h6),
#     Components/HdsFunctii (lista unica a functiilor), HdsNavigator/intrare_cam (cam-pe-tv-028), Screens/HDMICEC lipsa
#     (scos in marunte-028), usr/bin/enigma2.sh instalat, regula udev etc/udev/rules.d/90-hds-noduri.rules (0644, un
#     singur rand de regula), skinul cu ecranul HdsCautaSetari, HdsHbbtvPornire cu ROSU_DUPA_ARATA_MS, mytest.py care o
#     porneste, HdsMotorPozitie cu semnul din /home/root, HdsTraducereSubtitrari cu textNetradus, usr/bin/enigma2 cu
#     setarea HbbTV citita de nucleu si coada subtitrarilor traduse, GeoNames in lista licentelor;
#   - 0.2.9: modulele noi (8 in Components, 3 in Screens, 9 in HdsWebControl) si cele doua ale pluginului HdsSkinSetari
#     (grila.py, ecrane_culoare.py), baza de canale de pornire usr/share/enigma2/hds-baza-pornire.jsonl.gz (gzip; la fel
#     cu cea din comiterea data la --sha), fonturile interfetei si licentele lor OFL in usr/share/fonts, skinul cu cele 7
#     ecrane noi, keymap.xml cu HdsTeletextActions, menu.xml cu hds_font_interfata si hds_calitate_imagine si fara
#     av_setup, epg_selection, epg_setup, plugin_manager, shutdown_normal (meniu-perechi), setup.xml cu
#     config.usage.hds_baza_stb, usr/bin/enigma2 cu jurnalul widgetului de teletext, enigma.py cu eHdsTeletext si
#     eHdsTeletextWidget, mytest.py cu HdsCalitateImagine, lista licentelor cu Atkinson Hyperlegible, Barlow si PT Sans;
#   - 0.3.0 (loturile codecuri-030 si marunte-030; niciun modul nou): usr/bin/enigma2 cu sirurile cauzei opririlor
#     (main/bsod.cpp: calea /tmp/hds-cadere.motiv si jurnalul semnalului "[bsod] semnalul %d, PC in %s, LR in %s, placa
#     2D in lucru: %s") si cu pistele fara decodor in SWIG (iServiceInformation_ENUMS_sPisteNecunoscute), enigma.py cu
#     sPisteNecunoscute, usr/bin/enigma2.sh cu hds-cadere.motiv si "; cauza:", skinul cu culoarea hdsRadioBack in
#     <colors> si HdsSkinSetari/paleta cu rolul ei, HdsWebControl/plugin cu _REGISTRU_PAGINI si ruta
#     /api/cautare-actualizeaza-sari, HdsEcranNegru cu sPisteNecunoscute, HdsAnalizaFlux cu pistele numite de nucleu
#     (video_necunoscut_din_nucleu; numele formatelor H.266 VVC, AVS2, AVS3 erau deja in 0.2.9 si raman cerute),
#     HdsModSigur cu cauza opririlor (cauzaDinRand); reparatiile de dupa probele 0.2.9 pe .122: R1 (teletextul:
#     usr/bin/enigma2 cu "pagina %d primita din nou, neschimbata", HdsTeletextCopie cu HD oprit din fabrica si montarea
#     pe calea reala, Tools/Directories cu isMount pe calea reala) si R2 (ecranele: HdsInformatiiTabel cu celulele
#     scurtate cu "...", mesajul canalelor care nu se pot inregistra in HdsInregistrariProgramate si InfoBarGenerics,
#     fara fraza veche cu referinta bruta, menu.xml fara stare= la hds_copie_setari si hds_traducere_subtitrari);
#   - 0.4.0 (lotul imagine-040; inventar.md A2-A5, B1, B2, B4-B6, C2, C9): fara libdvdcss, libaacs, libbluray (A4);
#     FFmpeg-ul nostru: usr/lib/libavcodec.so.62* cu "libavcodec license: LGPL version 2.1 or later", nonfree numai ca
#     nume de optiune in sirul de configurare, cu ultima --disable-nonfree, bibliotecile libav*/libsw* fara NEEDED spre
#     libssl, libcrypto, librtmp, libxml2, libbluray, libx264, libx265, libfreetype, libdav1d, libsrt, fara usr/bin/ffmpeg
#     (B2); libdvdread.so.8* fara dvdcss (B5); pluginurile GStreamer libav, asf, dvdsub, mpegpsdemux, mpegtsdemux,
#     opusparse, videoparsersbad; libdvdread, libdvdnav, libdreamdvd; exFAT (mount.exfat-fuse, mkfs.exfat, fsck.exfat);
#     openvpn, wg, tun.ko; python3 cryptography; etc/opkg/hdsatelit-feed.conf cu feedul public 0.4.0 pe fiecare
#     arhitectura si fara @; fara libsoup 2.4, fara pluginul HdsSubtitleDownloader, fara modulul WireGuard din afara
#     nucleului, fara openresolv (usr/bin/fusermount numai de stiut); versiunile pachetelor cu CVE din opkg status (A5);
#     in TEXTE_MO trei texte iesite din cod prin actualizarile 0.3.x (Aplicații de telefon (compatibil OpenWebif) din
#     0.2.4, Teletextul HD si Schimbă tema din 0.2.9) trec de la 'tradus' la 'lipsa' (0.4.0);
#     etc/sysctl.conf cu un singur rand kernel.sysrq activ, kernel.sysrq = 0 (recipes-local/procps/procps_%.bbappend:
#     tastele SysRq ale unei tastaturi USB oprite; o imagine facuta fara reteta, ca 0.4.0, are aici o nepotrivire);
#   - hdsatelit-ssh si hdsatelit-nume-local (fisierele lor), fara telnet si inetd pornite;
#   - root fara parola goala (/etc/shadow `*`, /etc/passwd fara camp gol), niciun cont cu parola goala;
#   - bootlogo 0.5.0: backdrop.mvi, 34 de ecrane .mvi, 34 de previzualizari, ecrane.json; lista licentelor;
#   - de la 0.1.7 (raman in 0.4.0): catalogele .mo (usr/share/enigma2/po/<limba>/LC_MESSAGES/enigma2.mo) au textele din
#     lista TEXTE_MO de mai jos (o singura lista, de completat cu textele noi ale meniului): „Din țara ta (%s)”, textul
#     „În lucru: ...” al scanerului DVB-T2, ro cu „Return to Flash” tradus, vechiul „Din țara dumneavoastră (%s)”
#     disparut; textele noi ale meniului 0.1.8: „Standby și televizorul”, „Traducerea subtitrărilor” (traduse in toate
#     limbile) si „Power & Restart” tradus in ro „Standby și repornire”; textele noi 0.1.9: „Tradu EPG”, „Configurează
#     de pe telefon”, „Tradu automat din orice subtitrare disponibilă” (traduse in toate limbile); textele noi
#     0.2.0: „Tradu bara de jos”, randul cheii „trebuie pusă din nou (OK o scrie)” si fraza scanarii DAB+ oprite
#     (traduse in toate limbile); textele noi 0.2.1 (multistream): „Fluxul (ISI, 0-255)”, „Secvența PLS”, „Codul PLS”
#     (traduse in toate limbile), iar „(după o actualizare)” si „(multistream, după o actualizare)”, iesite din cod,
#     nu mai sunt in catalog; textele noi 0.2.2 (meniul copiei setarilor, randul rezervei DAB+ si DVB-T2,
#     avertismentul copiei): traduse in toate limbile; textele noi 0.2.3 (personajul afisajului din fata,
#     „Fă-l principal” al traducerii): traduse in toate limbile; textele noi 0.2.4 (intrarea „Caută setări” din
#     Setări, randurile aplicatiilor de telefon din ecranul interfetei web): traduse in toate limbile; textele noi
#     0.2.5 (numele „Scanare detaliată” al ecranului adus de 0.2.2, cerut de aici inainte numai cu numele nou;
#     „Locul antenei”, mesajul ceasului la HTTPS, lista inregistrarilor si limita fluxurilor pe telefon, punctele
#     cardinale ale coordonatelor): traduse in toate limbile; textele noi 0.2.6 (navigatorul web si setarile lui,
#     meniul Media, importul canalelor, setarile skinului, semnul rosu HbbTV): traduse in toate limbile, iar textele
#     extensiei Modem, scoase, nu mai sunt in catalog; textele noi 0.2.7 (scrisul si indicatorul navigatorului,
#     favoritele, stergerea datelor HbbTV, aplicatia HbbTV care nu se arata): traduse in toate limbile; textele noi
#     0.2.8 (setarea HbbTV si pornirea automata, Timpul de citire al subtitrarilor, (netradus), interfata web a camului,
#     lista functiilor receptorului, mesajul DVB-I): traduse in toate limbile, iar descrierea veche a chenarului, scoasa din
#     cod, nu mai e in catalog; textele noi 0.2.9 (baza de canale de pornire, teletextul, interfata web pe grupe, ecranele
#     refacute, calitatea imaginii): traduse in toate limbile, iar doua nume vechi ale meniului, scoase de meniu-perechi,
#     nu mai sunt in catalog; textele noi 0.3.0 (numele formatului fara decodor, saritul peste satelit si cat mai
#     dureaza la Actualizeaza pistele, cauza opririlor, reimprospatarea copiei de teletext, canalele care nu se pot
#     inregistra): traduse in toate limbile, cel cu plural cu toate formele, iar fraza veche "Couldn't record due to
#     invalid service %s", iesita din cod, nu mai e in catalog;
#     e2reactor.py din imagine = cel din comiterea imaginii data la --sha (md5 fata de git), iar e2reactor.pyc are numele
#     (_armTimeout, _timeoutReached, _in_poll);
#     termenii interzisi, TOTI (si cei trecuti pe comentariu cu „#D:”, pe care pregateste-imagine-050.sh nu ii mai cauta),
#     numai in fisierele pachetelor noastre (enigma2-hdsatelit*, enigma2-plugin-extensions-hds*, hds-*, hdsatelit-*) si in
#     usr/bin/timerTask.py (al nostru, pus de dinobot-hihalt-u57.bbappend); raportul arata numai numarul termenului;
#     „oscam” in continutul fisierelor noastre: numai lista fisierelor (de stiut, nu e greseala: ecranele de stil din
#     skin, lista care refuza arhivele CAM la import).
#   - de la 0.2.1: etc/image-version = version=00<versiunea fara puncte> urmat de 12 cifre (la 0.4.0: version=0040);
#     in usr/bin/enigma2 sursa http locala
#     ([eHdsFluxHttp]) si alegerea fluxului multistream („multistream %s, DVB API”);
#   - de la 0.2.3: in usr/bin/enigma2 citirea din nou a demuxului unei inregistrari („reading again”,
#     lib/base/filepush.cpp).
# Arhiva se citeste si se desface o data, in memorie (~0,5 GB cat ruleaza): cu 'r:bz2' fiecare citire inapoi relua
# decomprimarea de la inceput, iar pasul dura ~50 de minute (la 0.2.0 si peste 2 ore; oe-build/verifica-rootfs-rapid.py
# facea acelasi lucru din afara).
# Rulare (WSL): python3 verifica-rootfs-060.py <rootfs.tar.bz2> --sha <sha-hdsatelit-image> --termeni-kit <fisier>
#   [--raport <fisier>] [--machine-id-122 <f>] [--kh-122 <f>] [--receptor-122 <f>] [--mac-122 <f>] (copiile de pe PC)
import sys, tarfile, subprocess, tempfile, os, re, hashlib, io, gettext, argparse, bz2
# Textele cautate in catalogele .mo (enigma2.mo din fiecare limba), intr-o singura lista. Un rand:
#   (versiunea care l-a adus, msgid, limbile (None = toate din LIMBI), felul verificarii), felul fiind:
#   'tradus'            msgid-ul are o traducere negoala in catalog;
#   'lipsa'             msgid-ul nu mai e in catalog;
#   'unul-cu-inceputul' exact un msgid din catalog incepe cu textul dat;
#   ('egal', text)      traducerea e exact text;
#   'plural'            msgid-ul are forme de plural (msgid_plural), toate traduse negol (gettext le tine ca
#                       (msgid, n), deci cat.get(msgid) nu le vede; din 0.3.0).
# Textele noi se adauga la sfarsitul listei, cu versiunea care le aduce si aceleasi feluri.
LIMBI = 'cs de en es fr hu it nl pl pt ro ru tr'.split()       # po/*.po din hdsatelit-image
TEXTE_MO = [
    ('0.1.7', 'Din țara ta (%s)', None, 'tradus'),
    ('0.1.7', 'În lucru: scanarea și ascultarea DVB-T2 prin satelit', None, 'unul-cu-inceputul'),
    ('0.1.7', 'Din țara dumneavoastră (%s)', None, 'lipsa'),
    ('0.1.7', 'Return to Flash', ['ro'], ('egal', 'Înapoi la imaginea din memoria internă')),
    ('0.1.8', 'Standby și televizorul', None, 'tradus'),
    ('0.1.8', 'Traducerea subtitrărilor', None, 'tradus'),
    ('0.1.8', 'Power & Restart', ['ro'], ('egal', 'Standby și repornire')),
    ('0.1.9', 'Tradu EPG', None, 'tradus'),
    ('0.1.9', 'Configurează de pe telefon', None, 'tradus'),
    ('0.1.9', 'Tradu automat din orice subtitrare disponibilă', None, 'tradus'),
    ('0.2.0', 'Tradu bara de jos', None, 'tradus'),
    ('0.2.0', 'trebuie pusă din nou (OK o scrie)', None, 'tradus'),
    ('0.2.0', 'Scanarea s-a oprit inainte de sfarsit si nu a salvat nimic. Incearca din nou.', None, 'tradus'),
    ('0.2.1', 'Fluxul (ISI, 0-255)', None, 'tradus'),
    ('0.2.1', 'Secvența PLS', None, 'tradus'),
    ('0.2.1', 'Codul PLS', None, 'tradus'),
    ('0.2.1', '(după o actualizare)', None, 'lipsa'),
    ('0.2.1', '(multistream, după o actualizare)', None, 'lipsa'),
    ('0.2.2', 'Copia setărilor', None, 'tradus'),
    ('0.2.2', 'Rezerva la pornirea postului', None, 'tradus'),
    ('0.2.2', 'Copia are parolele Wi-Fi și setările modulelor de acces condiționat: ține stickul la tine.', None, 'tradus'),
    ('0.2.3', 'Personaj', None, 'tradus'),
    ('0.2.3', 'Personajul pe afișaj', None, 'tradus'),
    ('0.2.3', 'Expresii la întâmplare', None, 'tradus'),
    ('0.2.3', 'Fă-l principal', None, 'tradus'),
    ('0.2.4', 'Caută setări', None, 'tradus'),
    ('0.2.4', 'Acces din afara casei', None, 'tradus'),
    ('0.2.4', 'Parolă nouă pentru aplicații', None, 'tradus'),
    ('0.2.5', 'Scanare detaliată', None, 'tradus'),
    ('0.2.5', 'Locul antenei', None, 'tradus'),
    ('0.2.5', 'Ora se sincronizează acum prin Internet.', None, 'tradus'),
    ('0.2.5', 'Dosarul cerut nu este printre locurile înregistrărilor.', None, 'tradus'),
    ('0.2.5', 'Receptorul trimite deja cât poate deodată: %d înregistrări aceluiași aparat, %d în total. Încearcă din nou după ce se oprește una.', None, 'tradus'),
    ('0.2.5', '%s N (latitudine nordică)', ['ro'], ('egal', '%s N')),
    ('0.2.6', 'Navigator web', None, 'tradus'),
    ('0.2.6', 'Setări navigator web', None, 'tradus'),
    ('0.2.6', 'Navigatorul lipsește din această imagine.', None, 'tradus'),
    ('0.2.6', 'Poze', None, 'tradus'),
    ('0.2.6', 'Setări skin', None, 'tradus'),
    ('0.2.6', 'Semnul roșu HbbTV în bară', None, 'tradus'),
    ('0.2.6', 'Aplicațiile HbbTV nu pornesc cât timeshift-ul e pornit.', None, 'tradus'),
    ('0.2.6', 'Dialing:', None, 'lipsa'),
    ('0.2.7', 'Niciun câmp de scris pe ecran', None, 'tradus'),
    ('0.2.7', 'Indicatorul (ALBASTRU)', None, 'tradus'),
    ('0.2.7', 'Adaugă la Favorite', None, 'tradus'),
    ('0.2.7', 'Scoate din Favorite', None, 'tradus'),
    ('0.2.7', 'Șterge datele HbbTV', None, 'tradus'),
    ('0.2.7', 'Aplicația HbbTV a canalului nu s-a arătat pe ecran.', None, 'tradus'),
    ('0.2.8', 'HbbTV (aplicațiile canalelor)', None, 'tradus'),
    ('0.2.8', 'Pornirea automată a aplicațiilor HbbTV', None, 'tradus'),
    ('0.2.8', 'Aplicația HbbTV a canalului nu s-a arătat încă. Apasă din nou ROȘU.', None, 'tradus'),
    ('0.2.8', 'HbbTV e oprit din setări (Setări navigator web).', None, 'tradus'),
    ('0.2.8', 'Timpul de citire', None, 'tradus'),
    ('0.2.8', '(netradus)', None, 'tradus'),
    ('0.2.8', 'Funcțiile principale ale receptorului', None, 'tradus'),
    ('0.2.8', 'Interfața web', None, 'tradus'),
    ('0.2.8', 'Nicio listă DVB-I nu s-a putut descărca. Canalele DVB-I de dinainte rămân.', None, 'tradus'),
    ('0.2.8', 'Un chenar galben care pulsează arată elementul ales în pagină, chiar dacă situl îl ascunde.', None, 'lipsa'),
    ('0.2.9', 'Ia baza de canale de pe stb.hdsatelit.com', None, 'tradus'),
    ('0.2.9', 'Baza de canale din imagine: %s (canale: %d)', None, 'tradus'),
    ('0.2.9', 'Copiile de teletext', None, 'tradus'),
    ('0.2.9', 'Meniul receptorului', None, 'tradus'),
    ('0.2.9', 'Fontul interfeței', None, 'tradus'),
    ('0.2.9', 'Mărimea tuturor textelor', None, 'tradus'),
    ('0.2.9', 'Latura de sus', None, 'tradus'),
    ('0.2.9', 'Calitatea imaginii', None, 'tradus'),
    ('0.2.9', 'Ieșire HDR', None, 'tradus'),
    ('0.2.9', 'Pătrățelele compresiei', None, 'tradus'),
    ('0.2.9', 'Resolution & Aspect Ratio', None, 'lipsa'),
    ('0.2.9', 'TV Guide Settings', None, 'lipsa'),
    ('0.3.0', 'Imagine în formatul %s', None, 'tradus'),
    ('0.3.0', 'Canalul trimite imaginea în formatul %s, pe care acest receptor nu îl poate reda.', None, 'tradus'),
    ('0.3.0', 'mai e mai puțin de un minut', None, 'tradus'),
    ('0.3.0', 'mai durează cam %d minut', None, 'plural'),
    ('0.3.0', 'GALBEN: sari peste satelitul acesta', None, 'tradus'),
    ('0.3.0', 'GALBEN: sari peste %s', None, 'tradus'),
    ('0.3.0', 'Sărite la cererea ta: %s.', None, 'tradus'),
    ('0.3.0', 'Sărit peste %s. Trec la poziția următoare.', None, 'tradus'),
    ('0.3.0', 'eroare în codul Python al interfeței', None, 'tradus'),
    ('0.3.0', 'cădere în programul interfeței', None, 'tradus'),
    ('0.3.0', 'cădere în placa 2D (accelerarea s-a oprit singură)', None, 'tradus'),
    ('0.3.0', 'eroare fatală în programul interfeței', None, 'tradus'),
    ('0.3.0', 'oprită la cerere, nu e o cădere', None, 'tradus'),
    ('0.3.0', 'oprită de sistem: memoria s-a terminat', None, 'tradus'),
    ('0.3.0', 'oprită fără raport de eroare', None, 'tradus'),
    ('0.3.0', 'Locul erorii: %s', None, 'tradus'),
    ('0.3.0', 'Locul căderii: %s', None, 'tradus'),
    ('0.3.0', 'Placa 2D lucra în acel moment, dar oprirea nu e pusă pe seama ei.', None, 'tradus'),
    ('0.3.0', 'Copia nu s-a reîmprospătat: în %(minute)d minute teletextul canalului nu s-a strâns tot. Pagini strânse: %(pagini)d.', None, 'tradus'),
    ('0.3.0', 'Copia nu s-a reîmprospătat: în %(secunde)d de secunde canalul nu a trimis nicio pagină de teletext (fără semnal sau fără teletext).', None, 'tradus'),
    ('0.3.0', 'Copia nu s-a reîmprospătat: receptorul nu a putut trece pe canal.', None, 'tradus'),
    ('0.3.0', 'Acest canal nu poate fi înregistrat.', None, 'tradus'),
    ('0.3.0', 'Înregistrarea programelor DVB-T2 din satelit nu e încă posibilă.', None, 'tradus'),
    ('0.3.0', 'Înregistrarea posturilor DAB+ din satelit nu e încă posibilă.', None, 'tradus'),
    ('0.3.0', 'Alege alt canal din listă.', None, 'tradus'),
    ('0.3.0', "Couldn't record due to invalid service %s", None, 'lipsa'),
    ('0.4.0', 'Aplicații de telefon (compatibil OpenWebif)', None, 'lipsa'),
    ('0.4.0', 'Teletextul HD', None, 'lipsa'),
    ('0.4.0', 'Schimbă tema', None, 'lipsa'),
]
for _r in TEXTE_MO:
    _cum = _r[3]
    if not (len(_r) == 4 and isinstance(_r[1], str) and _r[1] and (_r[2] is None or set(_r[2]) <= set(LIMBI)) and
            (_cum in ('tradus', 'lipsa', 'unul-cu-inceputul', 'plural') or
             (isinstance(_cum, tuple) and len(_cum) == 2 and _cum[0] == 'egal'))):
        sys.exit('TEXTE_MO: rand gresit %r' % (_r,))
ap = argparse.ArgumentParser()
ap.add_argument('rootfs')
ap.add_argument('--sha', required=True, help='comiterea hdsatelit-image din SRCREV')
ap.add_argument('--termeni-kit', default='', help='lista termenilor interzisi (in afara depozitelor)')
ap.add_argument('--depozit', default='$HDS_RADACINA/hdsatelit-image')
ap.add_argument('--raport', default='', help='raportul imaginii curate (parola root, SSH, ce s-a cautat)')
ap.add_argument('--reguli-model', default=os.environ.get('HDS_REGULI_MODEL', ''),
                help='hdsatelit-modele/<model> din copia stratului (la alt model decat V20: upd_path asteptat)')
ap.add_argument('--model', default=os.environ.get('HDS_MODEL', 'viper4kv20'),
                help='MACHINEBUILD (implicit HDS_MODEL sau viper4kv20): arhitectura numelui receptorului din feed')
ap.add_argument('--masina', default=os.environ.get('HDS_MASINA', 'u57'),
                help='MACHINE (implicit HDS_MASINA sau u57; la V40 u571): arhitectura masinii din feed')
C161 = '$HDS_RADACINA/copii-receptor-161/'
ap.add_argument('--machine-id-122', default=C161 + 'trusa-050/machine-id')
ap.add_argument('--kh-122', default=C161 + 'trusa-050/kh-receptor')
ap.add_argument('--receptor-122', default=C161 + '20261021-1721-inainte-de-0.5.0/receptor.txt')
ap.add_argument('--mac-122', default=C161 + 'imagine-060-privat/amprente-122.txt')
a = ap.parse_args()
with open(a.rootfs, 'rb') as _f:
    _brut = _f.read()
print('== %s: md5 %s, desfacut o data in memorie' % (a.rootfs, hashlib.md5(_brut).hexdigest()))
t = tarfile.open(fileobj=io.BytesIO(bz2.decompress(_brut)), mode='r:')
del _brut
membri = t.getmembers()
dupa = {m.name.lstrip('./').rstrip('/'): m for m in membri}
n = set(dupa)
probleme = []
def problema(x):
    probleme.append(x); print('   NEPOTRIVIRE:', x)
def citeste(k):
    m = dupa.get(k)
    f = t.extractfile(m) if m is not None and m.isfile() else None
    return f.read() if f else b''
def git(*arg):
    return subprocess.run(['git', '-c', 'safe.directory=' + a.depozit, '-C', a.depozit] + list(arg),
                          capture_output=True).stdout
print('== %d intrari in %s' % (len(n), a.rootfs))
# modelele OCR
td = sorted(x.rsplit('/', 1)[1][:-len('.traineddata')] for x in n
            if x.startswith('usr/share/hds-ocr/tessdata/') and x.endswith('.traineddata'))
print('== modelele OCR in imagine (%d): %s' % (len(td), ' '.join(td)))
if td != sorted('ron fra pol deu ces hun spa ita'.split()):
    problema('modelele OCR din imagine nu sunt exact cele 8: %s' % ' '.join(td))
for k in ('usr/share/hds-ocr/modele.json', 'usr/share/hds-ocr/LICENSE', 'usr/bin/hds-ocr'):
    print('   %s: %s' % (k, 'DA' if k in n else 'LIPSESTE'))
    if k not in n:
        problema('lipseste ' + k)
# egalizatorul
b = citeste('usr/bin/enigma2')
tmp = tempfile.NamedTemporaryFile(delete=False); tmp.write(b); tmp.close()
sir = subprocess.run(['strings', '-a', tmp.name], capture_output=True, text=True, errors='replace').stdout.splitlines()
os.unlink(tmp.name)
eg = [l for l in sir if 'HdsEgalizator' in l]
hd = [l for l in sir if '[hdsdemux]' in l]
print('== egalizatorul: %d siruri HdsEgalizator in usr/bin/enigma2; [hdsdemux]: %d' % (len(eg), len(hd)))
if not eg:
    problema('usr/bin/enigma2 fara egalizator (niciun sir HdsEgalizator)')
if len(hd) != 3:
    problema('usr/bin/enigma2: [hdsdemux] de %d ori (astept 3)' % len(hd))
# sursa http locala (0.2.0) si alegerea fluxului multistream (0.2.1, lib/dvb/frontend.cpp)
fh = [l for l in sir if '[eHdsFluxHttp]' in l]
ms = [l for l in sir if 'multistream %s, DVB API' in l]
print('== usr/bin/enigma2: [eHdsFluxHttp] %d, multistream %d' % (len(fh), len(ms)))
if not fh:
    problema('usr/bin/enigma2 fara sursa http locala (niciun sir [eHdsFluxHttp])')
if not ms:
    problema('usr/bin/enigma2 fara alegerea fluxului multistream (niciun sir „multistream %s, DVB API”)')
# citirea din nou a demuxului unei inregistrari dupa o eroare (0.2.3, lib/base/filepush.cpp)
ra = [l for l in sir if 'reading again' in l]
print('== usr/bin/enigma2: reading again %d' % len(ra))
if not ra:
    problema('usr/bin/enigma2 fara citirea din nou a demuxului (niciun sir „reading again”)')
P = 'usr/lib/enigma2/python/'
for k in (P + 'Components/HdsEgalizator.pyc', P + 'Screens/HdsEgalizator.pyc', P + 'Plugins/Extensions/HdsWebControl/egalizator_web.pyc'):
    ok = k in n or k[:-1] in n
    print('   %s: %s' % (k, 'DA' if ok else 'LIPSESTE'))
    if not ok:
        problema('lipseste ' + k)
# interzise: AAC nou (navigatorul web, WPE, libepoxy si woff2 au voie din 0.2.6; gst-libav si bibliotecile FFmpeg-ului
# nostru din 0.4.0, cerute mai jos; programul ffmpeg e cerut lipsa in blocul 0.4.0)
rx = re.compile(r'(?i)((^|/)cog($|/)|faad|fdk-aac|libfdk)')
# usr/share/mime/ sunt numai descrierile tipurilor MIME din shared-mime-info (de ex. font/woff2.xml, si in 0.1.6), nu biblioteci
rele = sorted(x for x in n if rx.search(x) and not x.lstrip('./').startswith('usr/share/mime/'))
print('== fisiere AAC in imagine: %d' % len(rele))
nf = sorted(x for x in n if 'avigator' in x)
print('   (navigatoarele de fisiere, de dinainte de 0.1.6: %d intrari cu „navigator” in nume)' % len(nf))
for x in rele[:20]:
    print('     ', x)
if rele:
    problema('%d fisiere AAC in imagine' % len(rele))
# navigatorul web (0.2.6, etapele N1, N2 si H2): fisierele cerute, cautate dupa forma caii (caile WPE si ale fonturilor
# vin din retetele oe-core, deci nu se scriu intregi)
for nume, rx_ in (('lansatorul usr/bin/hds-navigator', r'^usr/bin/hds-navigator$'),
                  ('WPEWebProcess', r'/WPEWebProcess$'), ('WPENetworkProcess', r'/WPENetworkProcess$'),
                  ('biblioteca libWPEWebKit-2.0.so.1', r'^usr/lib/libWPEWebKit-2\.0\.so\.1'),
                  ('ICU libicudata.so.77', r'^usr/lib/libicudata\.so\.77'),
                  ('fontul DejaVuSans.ttf', r'^usr/share/fonts/.*/DejaVuSans\.ttf$'),
                  ('fontul DejaVuSerif.ttf', r'^usr/share/fonts/.*/DejaVuSerif\.ttf$'),
                  ('pluginul enigma2 HdsNavigator', r'^usr/lib/enigma2/python/Plugins/Extensions/HdsNavigator/plugin\.pyc?$'),
                  ('Screens/HdsNavigatorWeb', r'^usr/lib/enigma2/python/Screens/HdsNavigatorWeb\.pyc?$'),
                  ('HdsWebControl/navigator_web', r'^usr/lib/enigma2/python/Plugins/Extensions/HdsWebControl/navigator_web\.pyc?$'),
                  ('Components/HdsHbbtvPornire', r'^usr/lib/enigma2/python/Components/HdsHbbtvPornire\.pyc?$')):
    g = sorted(x for x in n if re.search(rx_, x))
    print('   navigatorul web: %s: %s' % (nume, g[0] if g else 'LIPSESTE'))
    if not g:
        problema('lipseste %s (navigatorul web, 0.2.6)' % nume)
# Modem (fara modem pe receptor, cadea la deschidere) si EmulatorMouse (numai pentru emulatorul de pe PC), scoase in 0.2.6
scoase = sorted(x for x in n if re.match(r'usr/lib/enigma2/python/Plugins/(Extensions/Modem|SystemPlugins/EmulatorMouse)(/|$)', x))
print('== Modem si EmulatorMouse (scoase in 0.2.6): %d fisiere' % len(scoase))
if scoase:
    problema('Modem sau EmulatorMouse in imagine: ' + ', '.join(scoase[:5]))
# 0.2.7: obiectele HbbTV ale lansatorului (H3, pus de reteta hds-navigator 0.5.0), favoritele dintr-o apasare
# (favorite-027), ecranul vechi HbbTV scos (H3), semnul rosu (receptor-027: CurrentService trimite si evHBBTVInfo
# convertoarelor; fisierul .py e si el in imagine)
for nume, rx_ in (('obiectele HbbTV usr/share/hds-navigator/hds-hbbtv.js', r'^usr/share/hds-navigator/hds-hbbtv\.js$'),
                  ('Components/HdsFavorite', r'^usr/lib/enigma2/python/Components/HdsFavorite\.pyc?$')):
    g = sorted(x for x in n if re.search(rx_, x))
    print('   0.2.7: %s: %s' % (nume, g[0] if g else 'LIPSESTE'))
    if not g:
        problema('lipseste %s (0.2.7)' % nume)
hj = citeste('usr/share/hds-navigator/hds-hbbtv.js')
print('   hds-hbbtv.js: %d octeti, oipfApplicationManager %s' % (len(hj), 'DA' if b'oipfApplicationManager' in hj else 'LIPSESTE'))
if hj and b'oipfApplicationManager' not in hj:
    problema('usr/share/hds-navigator/hds-hbbtv.js fara oipfApplicationManager (nu e stratul HbbTV al lui H3)')
# lansatorul 0.6.0 al lui 0.2.8 (h4-h6; PV 0.6.0 fata de 0.5.0 al lui 0.2.7): se cauta in binar sirurile lui, ca un
# lansator vechi sa nu treaca: puntea HbbTV (H3, 0.2.7), optiunile stilului chenarului (chenar-027, 0.2.7) si cele noi
# ale lui h4-h6: optiunea marire-la-copiere, raspunsul MARIRE-LA-COPIERE 1.5 si comanda vizibil (VIZIBIL %d)
hb = citeste('usr/bin/hds-navigator')
for s in (b'script-message-received::hdshbbtv', b'--chenar-culoare', b'marire-la-copiere', b'MARIRE-LA-COPIERE 1.5',
          b'VIZIBIL %d'):
    print('   usr/bin/hds-navigator cu %s: %s' % (s.decode(), 'DA' if s in hb else 'LIPSESTE'))
    if hb and s not in hb:
        problema('usr/bin/hds-navigator fara %s (nu e lansatorul 0.6.0 al lui 0.2.8)' % s.decode())
vh = sorted(x for x in n if re.match(r'usr/lib/enigma2/python/Screens/HdsHbbTV\.pyc?$', x))
print('== ecranul vechi Screens/HdsHbbTV (scos in 0.2.7): %d fisiere' % len(vh))
if vh:
    problema('ecranul vechi HbbTV e inca in imagine: ' + ', '.join(vh))
cs = citeste(P + 'Components/Sources/CurrentService.py') or citeste(P + 'Components/Sources/CurrentService.pyc')
print('   semnul rosu: Components/Sources/CurrentService cu evHBBTVInfo: %s' % ('DA' if b'evHBBTVInfo' in cs else 'LIPSESTE'))
if b'evHBBTVInfo' not in cs:
    problema('Components/Sources/CurrentService fara evHBBTVInfo (semnul rosu din bara nu s-ar aprinde, 0.2.7)')
gst = sorted(x.rsplit('/', 1)[1] for x in n if x.startswith('usr/lib/gstreamer-1.0/') and x.endswith('.so'))
print('   pluginuri gstreamer: %d; aac/faad/libav/fdk printre ele: %s' % (len(gst), [g for g in gst if re.search('(?i)aac|faad|libav|fdk', g)]))
# ssh si numele local
for k in ('etc/init.d/hds-ssh', 'usr/sbin/hds-ssh-parola', 'usr/sbin/hds-ssh-stick', 'etc/rc3.d/S09hds-ssh',
          'etc/init.d/hds-nume-local', 'etc/rc3.d/S22hds-nume-local', 'usr/bin/avahi-publish', 'etc/init.d/dropbear'):
    print('   %s: %s' % (k, 'DA' if k in n else 'LIPSESTE'))
    if k not in n:
        problema('lipseste ' + k)
hp = citeste('usr/sbin/hds-ssh-parola')
print('   hds-ssh-parola: openssl rand -hex %s, od %s' % ('DA' if b'openssl rand -hex 16' in hp else 'LIPSESTE',
      'DA' if re.search(rb'(?m)^[^#]*\| *od ', hp) else 'nu'))
if b'openssl rand -hex 16' not in hp or re.search(rb'(?m)^[^#]*\| *od ', hp):
    problema('usr/sbin/hds-ssh-parola nu e cel de la 0.1.7 incoace (openssl rand -hex, fara od)')
tel = sorted(x for x in n if re.search(r'^etc/(init\.d|rc\d\.d)/.*(telnet|inetd)', x) or x == 'etc/inetd.conf')
print('== telnet / inetd pornite (init.d, rc?.d, etc/inetd.conf): %d %s' % (len(tel), tel[:10]))
if tel:
    problema('telnet sau inetd pornite in imagine: ' + ', '.join(tel[:10]))
app = [(k, dupa[k].linkname if dupa[k].issym() else 'fisier') for k in ('usr/sbin/telnetd', 'usr/sbin/inetd') if k in dupa]
print('   de stiut: applet-uri busybox fara nimic care sa le porneasca: %s' % app)
# root
sh = citeste('etc/shadow').decode(errors='replace').splitlines()
pw = citeste('etc/passwd').decode(errors='replace').splitlines()
rs = [l for l in sh if l.startswith('root:')]
rp = [l for l in pw if l.startswith('root:')]
print('== root: shadow %s, passwd %s' % ([l.split(':')[1] for l in rs], [l.split(':')[1] for l in rp]))
if not rs or rs[0].split(':')[1] == '':
    problema('root are parola goala in /etc/shadow')
if rp and rp[0].split(':')[1] == '':
    problema('root are parola goala in /etc/passwd')
goale = [l.split(':')[0] for l in sh if len(l.split(':')) > 1 and l.split(':')[1] == '']
print('   conturi cu parola goala in shadow: %s' % (goale or 'niciunul'))
if goale:
    problema('conturi cu parola goala: ' + ', '.join(goale))
# utilizatorul de sistem hdsnav (0.2.6, H2: navigatorul in modul HbbTV ruleaza fara root): fara shell, acasa
# /var/lib/hds-navigator, in grupul video (placa video)
hn = [l.split(':') for l in pw if l.startswith('hdsnav:')]
gr = citeste('etc/group').decode(errors='replace').splitlines()
vid = [l.split(':') for l in gr if l.startswith('video:')]
print('== hdsnav: passwd %s, grupul video %s' % (':'.join(hn[0][5:]) if hn else 'LIPSESTE', vid[0][3] if vid and len(vid[0]) > 3 else 'LIPSESTE'))
if not hn or len(hn[0]) < 7 or hn[0][5] != '/var/lib/hds-navigator' or hn[0][6] not in ('/bin/false', '/sbin/nologin', '/usr/sbin/nologin'):
    problema('/etc/passwd fara utilizatorul de sistem hdsnav (acasa /var/lib/hds-navigator, fara shell)')
if not vid or len(vid[0]) < 4 or 'hdsnav' not in vid[0][3].split(','):
    problema('hdsnav nu e in grupul video (/etc/group)')
# drepturile nodurilor din /dev (0.2.7, lotul hbbtv-receptor-027): scriptul rcS al pachetului hdsatelit-noduri
NS = 'etc/init.d/hds-noduri'
ns = citeste(NS)
mns = dupa.get(NS)
print('== hds-noduri: %s, drepturi %s, CR %s, pidof mdev %s' % ('DA' if ns else 'LIPSESTE',
      oct(mns.mode & 0o7777) if mns is not None else '-', 'DA' if b'\r' in ns else 'nu', 'DA' if b'pidof mdev' in ns else 'nu'))
if not ns:
    problema('lipseste etc/init.d/hds-noduri (drepturile nodurilor din /dev, 0.2.7)')
else:
    if mns.mode & 0o7777 != 0o755:
        problema('etc/init.d/hds-noduri nu are drepturile 0755: %o' % (mns.mode & 0o7777))
    if b'\r' in ns:
        problema('etc/init.d/hds-noduri are CR (nu ar porni pe receptor)')
    if b'pidof mdev' not in ns:
        problema('etc/init.d/hds-noduri fara asteptarea dupa mdev')
    rnd = ns.decode(errors='replace').splitlines()
    for r in ('NODURI_TOTI="null zero full random urandom"', 'NODURI_TTY="tty ptmx"', 'NODURI_VIDEO="fb0 mali"'):
        if r not in rnd:
            problema('etc/init.d/hds-noduri fara randul exact %s' % r)
s42 = dupa.get('etc/rcS.d/S42hds-noduri')
print('   etc/rcS.d/S42hds-noduri -> %s' % (s42.linkname if s42 is not None and s42.issym() else 'LIPSESTE'))
if s42 is None or not s42.issym() or s42.linkname != '../init.d/hds-noduri':
    problema('etc/rcS.d/S42hds-noduri nu e legatura spre ../init.d/hds-noduri')
print('   de stiut: alte scripturi pe S42 in rcS.d: %s; S06hotplug.sh (mdev -s, dupa care se pun drepturile): %s' % (
      sorted(x for x in n if x.startswith('etc/rcS.d/S42') and x != 'etc/rcS.d/S42hds-noduri') or 'niciunul',
      'DA' if 'etc/rcS.d/S06hotplug.sh' in n else 'nu (hds-noduri ramane fara rost, dar nu strica)'))
tty = [l.split(':') for l in gr if l.startswith('tty:')]
print('   grupurile: tty %s, video %s' % (tty[0][2] if tty and len(tty[0]) > 2 else 'LIPSESTE', vid[0][2] if vid and len(vid[0]) > 2 else 'LIPSESTE'))
if not tty:
    problema('/etc/group fara grupul tty (hds-noduri pune tty si ptmx pe el)')
# ---- 0.2.8 (loturile h4-h6, motor-dupa-flash-028, subtitrari-traduse-028, marunte-028, asistent-despre-028, cam-pe-tv-028)
# regula udev pentru /dev/mali facut dupa S42 (marunte-028, hdsatelit-noduri 0.1.1): un singur rand de regula, fara CR, 0644
RU = 'etc/udev/rules.d/90-hds-noduri.rules'
ru = citeste(RU)
mru = dupa.get(RU)
print('== regula udev %s: %s, drepturi %s' % (RU, 'DA' if ru else 'LIPSESTE', oct(mru.mode & 0o7777) if mru is not None else '-'))
if not ru:
    problema('lipseste %s (regula udev pentru /dev/mali, 0.2.8)' % RU)
else:
    activ = [r for r in ru.decode(errors='replace').splitlines() if r.strip() and not r.lstrip().startswith('#')]
    if activ != ['KERNEL=="mali", GROUP="video", MODE="0660"']:
        problema('%s nu are exact regula pentru /dev/mali: %r' % (RU, activ))
    if b'\r' in ru:
        problema('%s are CR' % RU)
    if mru.mode & 0o7777 != 0o644:
        problema('%s nu are drepturile 0644: %o' % (RU, mru.mode & 0o7777))
# module noi (fisierul .py si/sau .pyc) si modulul scos
for nume, rx_ in (('Components/HdsFunctii (lista functiilor, asistent-despre-028)', r'^usr/lib/enigma2/python/Components/HdsFunctii\.pyc?$'),
                  ('HdsNavigator/intrare_cam (cam-pe-tv-028)', r'^usr/lib/enigma2/python/Plugins/Extensions/HdsNavigator/intrare_cam\.pyc?$')):
    g = sorted(x for x in n if re.search(rx_, x))
    print('   0.2.8: %s: %s' % (nume, g[0] if g else 'LIPSESTE'))
    if not g:
        problema('lipseste %s (0.2.8)' % nume)
hm = sorted(x for x in n if re.match(r'usr/lib/enigma2/python/Screens/HDMICEC\.pyc?$', x))
print('== ecranul vechi Screens/HDMICEC (scos in 0.2.8): %d fisiere' % len(hm))
if hm:
    problema('ecranul vechi HDMICEC e inca in imagine: ' + ', '.join(hm))
print('   usr/bin/enigma2.sh (instalat din tools/enigma2.sh.in; din radacina depozitului s-a scos numai o copie veche): %s' % (
      'DA' if 'usr/bin/enigma2.sh' in n else 'LIPSESTE'))
if 'usr/bin/enigma2.sh' not in n:
    problema('lipseste usr/bin/enigma2.sh')
sk = citeste('usr/share/enigma2/HDSatelit/skin.xml')
print('   skinul HDSatelit: %d octeti, ecranul HdsCautaSetari %s' % (len(sk), 'DA' if b'<screen name="HdsCautaSetari"' in sk else 'LIPSESTE'))
if b'<screen name="HdsCautaSetari"' not in sk:
    problema('usr/share/enigma2/HDSatelit/skin.xml fara ecranul HdsCautaSetari (skinul canonic al uneltelor, marunte-028, exportul skinului)')
# cuvinte care nu erau in 0.2.7 (sunt in .py si in .pyc: nume si constante)
for nume, fis, cuvinte in (('HdsHbbtvPornire (ROSU dupa show(), pornirea automata, fereastra video)', 'Components/HdsHbbtvPornire',
                           (b'ROSU_DUPA_ARATA_MS', b'ROSU_FARA_ARATA_MS', b'video_intreg_la_pornire', b'setari_salvate')),
                          ('mytest.py porneste HdsHbbtvPornire', 'mytest', (b'HdsHbbtvPornire', b'porneste')),
                          ('HdsMotorPozitie (semnul din /home/root)', 'Components/HdsMotorPozitie', (b'hds-motor-pozitie.semn',)),
                          ('HdsTraducereSubtitrari (timpul de citire)', 'Components/HdsTraducereSubtitrari', (b'textNetradus', b'timpCitire')),
                          ('HdsFunctii (lista functiilor)', 'Components/HdsFunctii', (b'toateTextele', b'randuriContact'))):
    cont = citeste(P + fis + '.py') or citeste(P + fis + '.pyc')
    lipsa = [c.decode() for c in cuvinte if c not in cont]
    print('   0.2.8: %s: %s' % (nume, 'DA' if cont and not lipsa else 'LIPSESTE ' + ' '.join(lipsa)))
    if not cont or lipsa:
        problema('%s: fisierul lipseste sau nu are %s (0.2.8)' % (fis, ' '.join(lipsa) or '?'))
# nucleul 0.2.8: setarea HbbTV citita in servicedvb.cpp si coada de afisare a subtitrarilor traduse (esubtitle.cpp)
for s in ('config.plugins.hdsnavigator.hbbtv', '[eSubtitleWidget] the subtitle display queue is full'):
    k = [l for l in sir if s in l]
    print('   usr/bin/enigma2 cu %r: %s' % (s, 'DA' if k else 'LIPSESTE'))
    if not k:
        problema('usr/bin/enigma2 fara sirul %r (nucleul 0.2.8: servicedvb.cpp / esubtitle.cpp)' % s)
gl = citeste('usr/share/hdsatelit/licente/lista.json')
print('   lista licentelor: %d octeti, GeoNames %s' % (len(gl), 'DA' if b'GeoNames' in gl else 'LIPSESTE'))
if b'GeoNames' not in gl:
    problema('usr/share/hdsatelit/licente/lista.json fara GeoNames (marunte-028)')
# ---- 0.2.9 (loturile baza-pornire, teletext-1, web-meniu-teme, ecrane-vechi-2, calitate-hdr, meniu-perechi)
# modulele noi ale imaginii (fisierul .py si/sau .pyc) si cele doua ale pluginului HdsSkinSetari (din skinul canonic)
COMP029 = ['HdsBazaPornire', 'HdsCalitateImagine', 'HdsFontInterfata', 'HdsInformatiiTabel', 'HdsMargini', 'HdsMarimeText', 'HdsTeletext', 'HdsTeletextCopie']
ECR029 = ['HdsCalitateImagine', 'HdsFontInterfata', 'HdsTeletext']
WEB029 = ['aspect_web', 'cadru_web', 'calitate_imagine_web', 'culori_web', 'font_interfata_web', 'informatii_tabel_web', 'margini_web', 'marime_text_web', 'teletext_web']
NOI029 = (['Components/' + x for x in COMP029] + ['Screens/' + x for x in ECR029] +
          ['Plugins/Extensions/HdsWebControl/' + x for x in WEB029] +
          ['Plugins/Extensions/HdsSkinSetari/grila', 'Plugins/Extensions/HdsSkinSetari/ecrane_culoare'])
lm = [x for x in NOI029 if P + x + '.py' not in n and P + x + '.pyc' not in n]
print('== 0.2.9: modulele noi: %d din %d%s' % (len(NOI029) - len(lm), len(NOI029), (', lipsa: ' + ' '.join(lm)) if lm else ''))
for x in lm:
    problema('lipseste %s.py(c) (0.2.9)' % x)
# baza de canale de pornire (baza-pornire): gzip, aceeasi cu data/hds-baza-pornire.jsonl.gz din comiterea data la --sha
BP = 'usr/share/enigma2/hds-baza-pornire.jsonl.gz'
bp = citeste(BP)
gbp = git('show', a.sha + ':data/hds-baza-pornire.jsonl.gz')
print('   0.2.9: %s: %s' % (BP, ('%d octeti, gzip %s, %s' % (len(bp), 'DA' if bp[:2] == b'\x1f\x8b' else 'NU',
      'la fel cu comiterea' if gbp and bp == gbp else ('alta decat comiterea' if gbp else 'fara pereche in comitere'))) if bp else 'LIPSESTE'))
if not bp or bp[:2] != b'\x1f\x8b':
    problema('lipseste %s sau nu e gzip (baza-pornire, FILES al retetei enigma2-hdsatelit)' % BP)
elif gbp and bp != gbp:
    problema('%s nu e cea din comiterea %s' % (BP, a.sha[:10]))
# fonturile interfetei (ecrane-vechi-2) si licentele lor OFL, direct in usr/share/fonts (data/fonts/Makefile.am)
FONTURI029 = ('AtkinsonHyperlegible-Regular.ttf', 'AtkinsonHyperlegible-Bold.ttf', 'AtkinsonHyperlegible-OFL.txt',
              'Barlow-Regular.ttf', 'Barlow-Bold.ttf', 'BarlowSemiCondensed-Regular.ttf', 'Barlow-OFL.txt',
              'PT_Sans-Web-Regular.ttf', 'PT_Sans-Web-Bold.ttf', 'PT_Sans-Narrow-Web-Regular.ttf', 'PT_Sans-OFL.txt')
lf = [f for f in FONTURI029 if not (('usr/share/fonts/' + f) in dupa and dupa['usr/share/fonts/' + f].isfile() and dupa['usr/share/fonts/' + f].size > 0)]
print('   0.2.9: fonturile interfetei si licentele lor in usr/share/fonts: %d din %d%s' % (len(FONTURI029) - len(lf), len(FONTURI029),
      (', lipsa: ' + ' '.join(lf)) if lf else ''))
for f in lf:
    problema('lipseste usr/share/fonts/%s (fonturile interfetei, 0.2.9)' % f)
# skinul canonic: ecranele noi ale loturilor 0.2.9 (sk citit mai sus)
le = [e for e in ('HdsTeletext', 'HdsMarimeText', 'HdsMarginiEcran', 'HdsFontInterfata', 'HdsFonturi', 'HdsInformatiiTabel',
                  'HdsCalitateImagine') if ('<screen name="%s"' % e).encode() not in sk]
print('   0.2.9: skinul HDSatelit cu cele 7 ecrane noi: %s' % ('DA' if not le else 'LIPSESC ' + ' '.join(le)))
for e in le:
    problema('usr/share/enigma2/HDSatelit/skin.xml fara ecranul %s (skinul canonic, 0.2.9)' % e)
# tastele teletextului, meniul fara dubluri, setarea bazei de pe stb
km = citeste('usr/share/enigma2/keymap.xml')
mx = citeste('usr/share/enigma2/menu.xml')
sx = citeste('usr/share/enigma2/setup.xml')
print('   0.2.9: keymap.xml cu HdsTeletextActions: %s; setup.xml cu config.usage.hds_baza_stb: %s' % (
      'DA' if b'<map context="HdsTeletextActions">' in km else 'LIPSESTE', 'DA' if b'config.usage.hds_baza_stb' in sx else 'LIPSESTE'))
if b'<map context="HdsTeletextActions">' not in km:
    problema('usr/share/enigma2/keymap.xml fara HdsTeletextActions (teletext-1)')
if b'config.usage.hds_baza_stb' not in sx:
    problema('usr/share/enigma2/setup.xml fara config.usage.hds_baza_stb (baza-pornire)')
for i in ('hds_font_interfata', 'hds_calitate_imagine'):
    if ('entryID="%s"' % i).encode() not in mx:
        problema('usr/share/enigma2/menu.xml fara intrarea %s (0.2.9)' % i)
sc = [i for i in ('av_setup', 'epg_selection', 'epg_setup', 'plugin_manager', 'shutdown_normal') if ('entryID="%s"' % i).encode() in mx]
print('   0.2.9: menu.xml: intrarile noi %s; intrarile scoase de meniu-perechi inca in meniu: %s' % (
      ' '.join(i for i in ('hds_font_interfata', 'hds_calitate_imagine') if ('entryID="%s"' % i).encode() in mx) or 'NICIUNA',
      ' '.join(sc) or 'niciuna'))
for i in sc:
    problema('usr/share/enigma2/menu.xml are inca intrarea %s (scoasa in 0.2.9, meniu-perechi)' % i)
# nucleul 0.2.9: teletextul (lib/gui/ehdsteletext.cpp: jurnalul widgetului, eDebug cu --with-debug) si legatura SWIG
ts = '[eHdsTeletextWidget] pagina %d compusa in %d ms'
kt = [l for l in sir if ts in l]
print('   0.2.9: usr/bin/enigma2 cu %r: %s' % (ts, 'DA' if kt else 'LIPSESTE'))
if not kt:
    problema('usr/bin/enigma2 fara sirul %r (nucleul teletextului, 0.2.9)' % ts)
for nume, fis, cuvinte in (('enigma.py cu teletextul (SWIG)', 'enigma', (b'eHdsTeletext', b'eHdsTeletextWidget')),
                          ('mytest.py porneste HdsCalitateImagine', 'mytest', (b'HdsCalitateImagine',))):
    cont = citeste(P + fis + '.py') or citeste(P + fis + '.pyc')
    lipsa = [c.decode() for c in cuvinte if c not in cont]
    print('   0.2.9: %s: %s' % (nume, 'DA' if cont and not lipsa else 'LIPSESTE ' + ' '.join(lipsa)))
    if not cont or lipsa:
        problema('%s: fisierul lipseste sau nu are %s (0.2.9)' % (fis, ' '.join(lipsa) or '?'))
lfa = [f for f in (b'Atkinson Hyperlegible', b'Barlow', b'PT Sans') if f not in gl]
print('   0.2.9: lista licentelor cu fonturile interfetei: %s' % ('DA' if not lfa else 'LIPSESC ' + ' '.join(f.decode() for f in lfa)))
for f in lfa:
    problema('usr/share/hdsatelit/licente/lista.json fara %s (fonturile interfetei, 0.2.9)' % f.decode())
# ---- 0.3.0 (loturile codecuri-030 si marunte-030; niciun modul nou, numai fisiere de dinainte schimbate)
# nucleul: cauza opririlor scrisa de bsodFatal (main/bsod.cpp: calea fisierului si jurnalul semnalului, eDebug cu
# --with-debug) si pistele fara decodor ale PMT-ului in SWIG (lib/service/iservice.h: sPisteNecunoscute); simbolul lui
# accel.cpp (hds_tde_in_lucru) poate lipsi din binarul curatat, deci nu se cere
# R1 (reparatia teletextului): o pagina primita din nou, neschimbata, nu se mai recompune (lib/gui/ehdsteletext.cpp,
# eDebug)
for s in ('/tmp/hds-cadere.motiv', '[bsod] semnalul %d, PC in %s, LR in %s, placa 2D in lucru: %s',
          'iServiceInformation_ENUMS_sPisteNecunoscute',
          '[eHdsTeletextWidget] pagina %d primita din nou, neschimbata: nu se recompune'):
    k = [l for l in sir if s in l]
    print('   0.3.0: usr/bin/enigma2 cu %r: %s' % (s, 'DA' if k else 'LIPSESTE'))
    if not k:
        problema('usr/bin/enigma2 fara sirul %r (nucleul 0.3.0: bsod.cpp / iservice.h / ehdsteletext.cpp)' % s)
# enigma2.sh (tools/enigma2.sh.in): cauza fiecarei opriri, din fisierul lui bsodFatal, la sfarsitul randului din
# /home/root/logs/hds-caderi.log
e2s = citeste('usr/bin/enigma2.sh')
for s in (b'hds-cadere.motiv', b'; cauza:'):
    print('   0.3.0: usr/bin/enigma2.sh cu %s: %s' % (s.decode(), 'DA' if s in e2s else 'LIPSESTE'))
    if s not in e2s:
        problema('usr/bin/enigma2.sh fara %s (cauza opririlor, marunte-030)' % s.decode())
# skinul canonic: culoarea fixa a ecranului radio in blocul <colors> (sk citit mai sus); paleta pluginului
# HdsSkinSetari rescrie <colors> la alegerea unei palete, deci rolul ei se cere si acolo (mai jos)
cl = re.search(rb'(?s)<colors>.*?</colors>', sk)
rb_ = bool(cl and b'<color name="hdsRadioBack"' in cl.group(0))
print('   0.3.0: skin.xml cu hdsRadioBack in <colors>: %s' % ('DA' if rb_ else 'LIPSESTE'))
if not rb_:
    problema('usr/share/enigma2/HDSatelit/skin.xml fara culoarea hdsRadioBack in <colors> (marunte-030)')
# modulele schimbate (fisierul .py sau .pyc): cuvinte care nu erau in 0.2.9 (numele formatelor din HdsAnalizaFlux erau
# deja; raman cerute)
for nume, fis, cuvinte in (('enigma.py cu pistele fara decodor (SWIG)', 'enigma', (b'sPisteNecunoscute',)),
                          ('HdsSkinSetari/paleta cu hdsRadioBack', 'Plugins/Extensions/HdsSkinSetari/paleta', (b'hdsRadioBack',)),
                          ('HdsWebControl/plugin cu registrul paginilor si ruta sari', 'Plugins/Extensions/HdsWebControl/plugin',
                           (b'_REGISTRU_PAGINI', b'/api/cautare-actualizeaza-sari')),
                          ('HdsEcranNegru cu pistele numite de nucleu', 'Components/HdsEcranNegru', (b'sPisteNecunoscute',)),
                          ('HdsAnalizaFlux cu pistele numite de nucleu', 'Components/HdsAnalizaFlux',
                           (b'video_necunoscut_din_nucleu', b'H.266 VVC', b'AVS2', b'AVS3')),
                          ('HdsModSigur cu cauza opririlor', 'Components/HdsModSigur', (b'cauzaDinRand',)),
                          ('HdsTeletextCopie cu HD oprit din fabrica si montarea pe calea reala (R1)', 'Components/HdsTeletextCopie',
                           (b's.hd = ConfigYesNo(default=False)', b'os.path.ismount(os.path.realpath(cale))')),
                          ('Tools/Directories cu isMount pe calea reala (R1)', 'Tools/Directories',
                           (b'os_path.ismount(os_path.realpath(path))',)),
                          ('HdsInformatiiTabel cu celulele scurtate (R2)', 'Components/HdsInformatiiTabel', (b'def scurtat(', b'_latimeText')),
                          ('HdsInregistrariProgramate cu mesajul canalelor neinregistrabile (R2)', 'Components/HdsInregistrariProgramate',
                           (b'def mesajNeinregistrabil(', b'def felNeinregistrabil(')),
                          ('InfoBarGenerics cu mesajul nou (R2)', 'Screens/InfoBarGenerics', (b'HIP.mesajNeinregistrabil(',))):
    cont = citeste(P + fis + '.py') or citeste(P + fis + '.pyc')
    lipsa = [c.decode() for c in cuvinte if c not in cont]
    print('   0.3.0: %s: %s' % (nume, 'DA' if cont and not lipsa else 'LIPSESTE ' + ' '.join(lipsa)))
    if not cont or lipsa:
        problema('%s: fisierul lipseste sau nu are %s (0.3.0)' % (fis, ' '.join(lipsa) or '?'))
# R2: InfoBarGenerics fara fraza veche cu referinta bruta a canalului (textul e arhivat la "#~")
ib = citeste(P + 'Screens/InfoBarGenerics.py') or citeste(P + 'Screens/InfoBarGenerics.pyc')
vechi_ib = b"Couldn't record due to invalid service"
print('   0.3.0: Screens/InfoBarGenerics fara fraza veche: %s' % ('DA' if ib and vechi_ib not in ib else 'NU'))
if not ib or vechi_ib in ib:
    problema('Screens/InfoBarGenerics lipseste sau are inca fraza veche %r (R2)' % vechi_ib.decode())
# R2: meniul fara semnul (netestat) la Copia setarilor si Traducerea subtitrarilor (probate pe .122)
for i in ('hds_copie_setari', 'hds_traducere_subtitrari'):
    m = re.search(('<item [^>]*entryID="%s"[^>]*>' % i).encode(), mx)
    print('   0.3.0: menu.xml: %s %s' % (i, 'LIPSESTE' if not m else ('cu stare=' if b'stare=' in m.group(0) else 'fara stare=')))
    if not m or b'stare=' in m.group(0):
        problema('usr/share/enigma2/menu.xml: intrarea %s lipseste sau are inca stare= (R2)' % i)
# ---- 0.4.0 (lotul imagine-040; inventar.md A2, A3, A4, A5, B1, B2, B4, B5, B6, C2, C9). Constantele de mai jos se
# schimba usor, dupa ce le confirma coordonatorul.
# A4: fara bibliotecile de decriptare a discurilor (CSS, AACS) si fara libbluray, care le cere
INTERZISE_040 = re.compile(r'(^|/)(libdvdcss|libaacs|libbluray)[^/]*$')
# B2: FFmpeg-ul nostru (LGPL, fara OpenSSL): licenta din libavcodec si bibliotecile pe care nu le are voie sa le ceara
# nicio biblioteca libav*/libsw* (NEEDED, numele de dinaintea lui .so)
LICENTA_AVCODEC_040 = 'libavcodec license: LGPL version 2.1 or later'
NEEDED_INTERZISE_040 = ('libssl', 'libcrypto', 'librtmp', 'libxml2', 'libbluray', 'libx264', 'libx265', 'libfreetype',
                        'libdav1d', 'libsrt')
# pluginurile GStreamer noi (B4, B5, B6; gstreamer1.0-libav peste FFmpeg-ul nostru)
GST_040 = ('libgstlibav.so', 'libgstasf.so', 'libgstdvdsub.so', 'libgstmpegpsdemux.so', 'libgstmpegtsdemux.so',
           'libgstopusparse.so', 'libgstvideoparsersbad.so')
# lotul dash-050: dashdemux clasic si bibliotecile lui (legaturile .so.0 se urmeaza), plus dashdemux2, care ramane
DASH_050 = ('usr/lib/gstreamer-1.0/libgstdash.so', 'usr/lib/libgstadaptivedemux-1.0.so.0',
            'usr/lib/libgsturidownloader-1.0.so.0', 'usr/lib/libgstisoff-1.0.so.0',
            'usr/lib/gstreamer-1.0/libgstadaptivedemux2.so')
# lotul hls-050: hlsdemux clasic; bibliotecile lui (libgstadaptivedemux, libgsturidownloader) sunt deja in DASH_050,
# libcrypto.so.3 (descifrarea segmentelor AES-128) se cere prin NEEDED mai jos
HLS_050 = ('usr/lib/gstreamer-1.0/libgsthls.so',)
# fisierele cerute (forma caii): DVD (B5), VPN (C2), python3-cryptography (A3)
CERUTE_040 = (('libdvdread 8 (B5)', r'^usr/lib/libdvdread\.so\.8'),
              ('libdvdnav 4 (B5)', r'^usr/lib/libdvdnav\.so\.4'),
              ('libdreamdvd (B5)', r'^usr/lib/libdreamdvd\.so\.'),
              ('openvpn (C2)', r'^usr/sbin/openvpn$'),
              ('wg (C2)', r'^usr/bin/wg$'),
              ('modulul tun (C2)', r'^lib/modules/4\.4\.35/kernel/drivers/net/tun\.ko$'),
              ('python3 cryptography (A3)', r'^usr/lib/python3\.\d+/site-packages/cryptography/__init__\.pyc?$'))
# exFAT (B1): caile exacte le confirma coordonatorul (fuse-exfat pune mount.exfat-fuse in base_sbindir, exfatprogs pune
# mkfs.exfat si fsck.exfat in sbindir)
EXFAT_040 = ('sbin/mount.exfat-fuse', 'usr/sbin/mkfs.exfat', 'usr/sbin/fsck.exfat')
# A2: feedul public al imaginii, un rand src/gz pe fiecare arhitectura a lui opkg
FEED_040 = 'etc/opkg/hdsatelit-feed.conf'
# ultima arhitectura e numele receptorului (MACHINEBUILD): viper4kv20, la V30 viper4kv30 (--model)
FEED_ARH_040 = ('all', 'cortexa15hf-neon-vfpv4', 'u57', 'viper4kv20')
# 0.6.0: feedul public al imaginii 0.6.0 (DISTRO_VERSION); pe server trebuie sa existe macar gol inainte de lansare.
# Versiunea pe model (oe-build/model-060.sh, HDS_VERSIUNE): 0.6.0 la V20, V30, V40; lotul imagine-060-v10: V10 0.6.6,
# deci feedul lui e feed/public/0.6.6
VERSIUNE = os.environ.get('HDS_VERSIUNE', '0.6.0')
FEED_URL_040 = 'https://stb.hdsatelit.com/feed/public/%s/' % VERSIUNE
# fisierele care nu au voie in imagine: libsoup 2.4 (A5), pluginul de descarcare (C9), modulul WireGuard din afara
# nucleului si openresolv (C2: nucleul are WireGuard, ecranul VPN scrie singur DNS-ul), programul ffmpeg (B2)
LIPSA_040 = (('libsoup 2.4 (A5)', r'^usr/lib/libsoup-2\.4\.so'),
             ('pluginul HdsSubtitleDownloader (C9)', r'^usr/lib/enigma2/python/Plugins/Extensions/HdsSubtitleDownloader(/|$)'),
             ('modulul wireguard.ko din afara nucleului (C2)', r'(^|/)wireguard\.ko$'),
             ('sbin/resolvconf, openresolv (C2)', r'^sbin/resolvconf$'),
             ('programul ffmpeg (B2)', r'^usr/bin/(ffmpeg|ffprobe|ffplay)$'))
# numai avertisment, nu nepotrivire, pana confirma coordonatorul
AVERTISMENT_040 = (('usr/bin/fusermount (utilitarele FUSE cu setuid)', r'^usr/bin/fusermount3?$'),)
# A5: versiunile din var/lib/opkg/status (versiunile construite in hds040p): '==', '>=' si 'incepe' pe versiunea din
# amonte (fara epoca si fara -r...), 'intreaga-incepe' pe versiunea intreaga (avahi ramane 0.8 cu peticele noastre CVE,
# .hds); 'cerut' opreste, 'avertisment' numai scrie
VERSIUNI_040 = (('libssl3', '==', '3.6.5', 'cerut'),
                ('libexpat1', '>=', '2.9.0', 'cerut'),
                ('libpng16-16', '==', '1.6.59', 'cerut'),
                ('ntfs-3g', '==', '2026.9.28', 'cerut'),
                ('dropbear', '==', '2026.94', 'cerut'),
                ('avahi-daemon', 'intreaga-incepe', '0.8-r0.hds', 'cerut'),
                ('libsoup', 'incepe', '3.8.', 'cerut'))
def strings_si_needed(k):
    b_ = citeste(k)
    tmp_ = tempfile.NamedTemporaryFile(delete=False); tmp_.write(b_); tmp_.close()
    s_ = subprocess.run(['strings', '-a', tmp_.name], capture_output=True, text=True, errors='replace').stdout.splitlines()
    d_ = subprocess.run(['readelf', '-d', '-W', tmp_.name], capture_output=True, text=True, errors='replace').stdout
    os.unlink(tmp_.name)
    return s_, [l.split('[', 1)[1].split(']', 1)[0] for l in d_.splitlines() if '(NEEDED)' in l]
print('== 0.4.0 (lotul imagine-040)')
x = sorted(k for k in n if INTERZISE_040.search(k))
print('   A4: fisiere libdvdcss, libaacs, libbluray: %d %s' % (len(x), x[:5]))
for k in x:
    problema('%s in imagine (A4: fara decriptarea discurilor)' % k)
# B2: libavcodec cu licenta LGPL; nonfree numai ca nume de optiune in sirul de configurare, cu ultima --disable-nonfree
av = sorted(k for k in n if re.match(r'usr/lib/lib(av(codec|format|util|filter|device)|sw(resample|scale))\.so\.', k) and dupa[k].isfile())
avc = [k for k in av if k.startswith('usr/lib/libavcodec.so.')]
print('   B2: biblioteci libav*/libsw*: %s' % (' '.join(k.rsplit('/', 1)[1] for k in av) or 'NICIUNA'))
if not avc:
    problema('lipseste usr/lib/libavcodec.so.* (FFmpeg-ul nostru, B2)')
for k in av:
    s_, nd_ = strings_si_needed(k)
    print('     %s NEEDED: %s' % (k.rsplit('/', 1)[1], ' '.join(nd_)))
    for x in nd_:
        if x.split('.so', 1)[0] in NEEDED_INTERZISE_040:
            problema('%s cere %s (B2: FFmpeg-ul nostru nu are voie)' % (k, x))
    if k in avc:
        lic = [l for l in s_ if 'libavcodec license:' in l]
        print('     %s' % (lic[:2] or 'fara randul libavcodec license:'))
        if not any(LICENTA_AVCODEC_040 in l for l in lic):
            problema('%s fara %r (B2)' % (k, LICENTA_AVCODEC_040))
        for l in s_:
            if 'nonfree' not in l.lower():
                continue
            u = re.findall(r'(?i)--(enable|disable)-nonfree', l)
            if u:
                print('     sirul de configurare: ultima optiune --%s-nonfree' % u[-1].lower())
                if u[-1].lower() != 'disable':
                    problema('%s configurat cu --enable-nonfree (B2)' % k)
            else:
                problema('%s are un sir cu nonfree: %r (B2)' % (k, l[:120]))
for k in sorted(x for x in n if re.match(r'usr/lib/libdvdread\.so\.8', x) and dupa[x].isfile()):
    s_, nd_ = strings_si_needed(k)
    c_ = [l for l in s_ if 'dvdcss' in l.lower()]
    print('   B5: %s: siruri cu dvdcss: %d (trebuie 0)' % (k, len(c_)))
    if c_:
        problema('%s pomeneste dvdcss (B5: %r)' % (k, c_[:3]))
# fisierele cerute
gs = set(k.rsplit('/', 1)[1] for k in n if k.startswith('usr/lib/gstreamer-1.0/'))
lg = [g for g in GST_040 if g not in gs]
print('   B4/B5/B6: pluginurile GStreamer noi: %d din %d%s' % (len(GST_040) - len(lg), len(GST_040), (', lipsa: ' + ' '.join(lg)) if lg else ''))
for g in lg:
    problema('lipseste usr/lib/gstreamer-1.0/%s (0.4.0)' % g)
for nume, rx_ in CERUTE_040:
    g = sorted(k for k in n if re.search(rx_, k))
    if not g and a.masina == 'sf8008' and 'tun' in nume:
        # lotul imagine-060-sf8008: nucleul linux-octagon (defconfig sf8008) are CONFIG_TUN=y, deci tun e in nucleu, nu
        # modul: se cere randul lui din modules.builtin (hdsatelit-base.bbappend scoate kernel-module-tun pe sf8008)
        mb_ = citeste('lib/modules/4.4.35/modules.builtin')
        if re.search(rb'(?m)^kernel/drivers/net/tun\.ko$', mb_):
            print('   %s: in nucleu (modules.builtin: kernel/drivers/net/tun.ko)' % nume)
            continue
    print('   %s: %s' % (nume, g[0] if g else 'LIPSESTE'))
    if not g:
        problema('lipseste %s (0.4.0)' % nume)
for k in EXFAT_040:
    print('   B1 exFAT: %s: %s' % (k, 'DA' if k in n else 'LIPSESTE'))
    if k not in n:
        problema('lipseste %s (exFAT, B1)' % k)
for nume, rx_ in LIPSA_040:
    g = sorted(k for k in n if re.search(rx_, k))
    if a.masina in ('viper4k', 'sf8008', 'sf8008m') and 'wireguard' in rx_:
        # lotul imagine-060-v10: nucleul V10 (linux-amiko, defconfig viper4k) NU are WireGuard inauntru, deci pe viper4k
        # modulul din afara nucleului (wireguard-module, kernel-module-wireguard) TREBUIE sa fie in imagine; lotul
        # imagine-060-sf8008: la fel pe sf8008 (nucleul linux-octagon, defconfig sf8008)
        # lotul imagine-060-sf8008m: la fel pe sf8008m (nucleul linux-octagon, defconfig sf8008m; acolo tun e modul)
        et_, nu_ = {'viper4k': ('V10', 'linux-amiko'), 'sf8008': ('SF8008', 'linux-octagon')}.get(a.masina, ('SF8008 MINI', 'linux-octagon'))
        print('   %s: modulul wireguard.ko din afara nucleului: %s' % (et_, ' '.join(g[:3]) if g else 'LIPSESTE'))
        if not g:
            problema('%s: lipseste modulul wireguard.ko (nucleul %s nu are WireGuard; ecranul VPN)' % (et_, nu_))
        continue
    print('   fara %s: %s' % (nume, 'bun' if not g else 'GASIT ' + ' '.join(g[:3])))
    if g:
        problema('%s in imagine (0.4.0: nu are voie): %s' % (nume, ' '.join(g[:3])))
for nume, rx_ in AVERTISMENT_040:
    g = sorted(k for k in n if re.search(rx_, k))
    print('   de stiut (avertisment, nu nepotrivire): %s: %s' % (nume, ' '.join(g) if g else 'nu e'))
# A2: feedul public, fara nume sau parola in adrese; nicio alta sursa opkg (nicio adresa a altei echipe)
fc = citeste(FEED_040).decode(errors='replace')
rs = [l.strip() for l in fc.splitlines() if l.strip() and not l.lstrip().startswith('#')]
print('   A2: %s: %s' % (FEED_040, rs if fc else 'LIPSESTE'))
if not fc:
    problema('lipseste %s (feedul public, A2)' % FEED_040)
else:
    if '@' in fc:
        problema('%s are @ (nume sau parola in adresa)' % FEED_040)
    arh_ = []
    for l in rs:
        m = re.fullmatch(r'src/gz hdsatelit-(\S+) (\S+)', l)
        if m and m.group(2) == FEED_URL_040 + m.group(1):
            arh_.append(m.group(1))
        else:
            problema('%s: rand nepotrivit %r (astept src/gz hdsatelit-<arh> %s<arh>)' % (FEED_040, l, FEED_URL_040))
    # arhitecturile: all, a procesorului, a masinii (u57; la V40 u571) si numele receptorului (MACHINEBUILD)
    for a_ in FEED_ARH_040[:2] + (a.masina, a.model):
        if a_ not in arh_:
            problema('%s fara sursa pentru arhitectura %s' % (FEED_040, a_))
for k in sorted(x for x in n if x.startswith('etc/opkg/') and x.endswith('.conf') and x != FEED_040):
    alte = [l for l in citeste(k).decode(errors='replace').splitlines() if re.match(r'\s*src(/gz)?\s', l)]
    if alte:
        problema('%s are surse opkg in afara feedului nostru: %r' % (k, alte[:3]))
# A5: versiunile pachetelor din var/lib/opkg/status
stv = {}
for bloc in citeste('var/lib/opkg/status').decode(errors='replace').split('\n\n'):
    c_ = dict(l.split(': ', 1) for l in bloc.splitlines() if ': ' in l and not l.startswith(' '))
    if 'Package' in c_:
        stv[c_['Package']] = c_.get('Version', '')
def amonte(v):
    m = re.match(r'^(?:\d+:)?([^-]+)', v or '')
    return m.group(1) if m else ''
def cifre(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r'[.+~]', v))
for p, op, v, fel in VERSIUNI_040:
    a_ = stv.get(p)
    if a_ is None:
        print('   A5: %s: nu e in imagine' % p)
        if fel == 'cerut':
            problema('%s lipseste din var/lib/opkg/status (A5)' % p)
        continue
    u = amonte(a_)
    bun = ((u == v) if op == '==' else (cifre(u) >= cifre(v)) if op == '>=' else a_.startswith(v) if op == 'intreaga-incepe'
           else u.startswith(v))
    print('   A5: %s %s (astept %s %s): %s' % (p, a_, op, v, 'bun' if bun else ('NEPOTRIVIT' if fel == 'cerut' else 'de stiut')))
    if not bun and fel == 'cerut':
        problema('%s e %s, astept %s %s (A5, CVE)' % (p, a_, op, v))
# kernel.sysrq = 0 in etc/sysctl.conf (procps-sysctl cu recipes-local/procps/procps_%.bbappend): bootmisc.sh (S55)
# aplica fisierul la fiecare pornire (sysctl -p), deci trebuie un singur rand kernel.sysrq activ, cu 0
SYSCTL_040 = 'etc/sysctl.conf'
sysctl_ = citeste(SYSCTL_040).decode(errors='replace')
sysrq_ = [l.strip() for l in sysctl_.splitlines() if re.match(r'\s*kernel\.sysrq\s*=', l)]
print('   SysRq: %s: %s' % (SYSCTL_040, sysrq_ if sysctl_ else 'LIPSESTE'))
if not sysctl_:
    problema('lipseste %s (kernel.sysrq = 0)' % SYSCTL_040)
elif [re.sub(r'\s', '', l) for l in sysrq_] != ['kernel.sysrq=0']:
    problema('%s: astept un singur rand kernel.sysrq = 0, gasit %r' % (SYSCTL_040, sysrq_))
# bootlogo 0.5.0
E = 'usr/share/hdsatelit/ecrane-pornire/'
mvi = sorted(x for x in n if x.startswith(E) and x.endswith('.mvi') and '/mici/' not in x)
mici = sorted(x for x in n if x.startswith(E + 'mici/') and x.endswith('.jpg'))
print('== bootlogo: backdrop.mvi %s, ecrane .mvi %d, mici %d, ecrane.json %s' % (
    'DA' if 'usr/share/backdrop.mvi' in n else 'LIPSESTE', len(mvi), len(mici), 'DA' if E + 'ecrane.json' in n else 'LIPSESTE'))
if 'usr/share/backdrop.mvi' not in n or len(mvi) != 34 or len(mici) != 34 or E + 'ecrane.json' not in n:
    problema('bootlogo: nu e 0.5.0 (backdrop, 34 ecrane, 34 mici, ecrane.json)')
lic = sorted(x for x in n if x.startswith('usr/share/hdsatelit/licente'))
print('== lista licentelor: %d intrari sub usr/share/hdsatelit/licente' % len(lic))
if not lic:
    problema('lipseste usr/share/hdsatelit/licente (lista licentelor)')
# ---- 0.5.0 (lotul imagine-050): jurnalul sistemului si schimbarile stratului lasate la 0.4.x pentru imaginea urmatoare
print('== 0.5.0 (lotul imagine-050)')
def tinta(k, adanc=0):
    """calea la care duce k (legaturile simbolice urmate in arhiva), sau None"""
    m = dupa.get(k)
    if m is None or adanc > 8:
        return None
    if m.issym():
        l = m.linkname
        d = l.lstrip('/') if l.startswith('/') else os.path.normpath(os.path.join(os.path.dirname(k), l))
        return tinta(d, adanc + 1)
    return k
def executabil(k):
    m = dupa.get(tinta(k) or '')
    return m is not None and m.isfile() and bool(m.mode & 0o111)
ss_ = citeste('etc/syslog-startup.conf').decode(errors='replace')
val = dict(re.findall(r'^(LOGFILE|ROTATESIZE|ROTATEGENS)=(\S+)', ss_, re.M))
print('   jurnalul: etc/syslog-startup.conf %s' % (val if ss_ else 'LIPSESTE'))
if val != {'LOGFILE': '/home/root/logs/messages', 'ROTATESIZE': '1024', 'ROTATEGENS': '4'}:
    problema('etc/syslog-startup.conf: astept LOGFILE=/home/root/logs/messages, ROTATESIZE=1024, ROTATEGENS=4; gasit %r' % val)
for k in ('etc/init.d/hds-jurnal', 'usr/sbin/hds-wifi-jurnal'):
    print('   %s: %s' % (k, 'executabil' if executabil(k) else 'LIPSESTE sau neexecutabil'))
    if not executabil(k):
        problema('%s lipseste sau nu e executabil (0.5.0)' % k)
for k in ('etc/rcS.d/S38hds-jurnal', 'etc/rc0.d/S39hds-jurnal', 'etc/rc6.d/S39hds-jurnal'):
    tk = tinta(k)
    print('   %s -> %s' % (k, tk))
    if tk != 'etc/init.d/hds-jurnal':
        problema('%s nu duce la etc/init.d/hds-jurnal (%s)' % (k, tk))
hj = citeste('etc/init.d/hds-jurnal').decode(errors='replace')
if 'SEMN=$D/.oprire-curata' not in hj or 'for f in messages.0 messages; do' not in hj:
    problema('etc/init.d/hds-jurnal nu e scriptul lotului imagine-050')
mp = citeste('etc/modprobe.d/hds-rtl8188fu.conf').decode(errors='replace')
rmp = [l for l in mp.splitlines() if l.strip() and not l.startswith('#')]
print('   etc/modprobe.d/hds-rtl8188fu.conf: %r' % rmp)
if rmp != ['install rtl8188fu /sbin/modprobe --ignore-install rtl8188fu $CMDLINE_OPTS && /usr/sbin/hds-wifi-jurnal']:
    problema('etc/modprobe.d/hds-rtl8188fu.conf: randul install nu e cel asteptat: %r' % rmp)
modp = tinta('sbin/modprobe')
print('   sbin/modprobe -> %s' % modp)
if not modp or 'kmod' not in modp:
    problema('sbin/modprobe nu e cel din kmod (%s): randul install cere --ignore-install si $CMDLINE_OPTS' % modp)
rk = 'lib/modules/4.4.35/kernel/drivers/net/wireless/rtl8188fu.ko'
print('   %s: %s' % (rk, 'DA' if rk in n else 'LIPSESTE'))
if rk not in n:
    problema('lipseste %s (driverul pe care il atinge randul install)' % rk)
al = citeste('lib/modules/4.4.35/modules.alias').decode(errors='replace')
if not re.search(r'^alias usb:\S+ rtl8188fu$', al, re.M):
    problema('modules.alias fara aliasul usb al lui rtl8188fu (incarcarea dupa modalias)')
wd = citeste('usr/bin/hds-watchdog.py')
print('   paznicul: memorie_es in usr/bin/hds-watchdog.py: %s' % ('DA' if b'memorie_es' in wd else 'NU'))
if b'memorie_es' not in wd:
    problema('usr/bin/hds-watchdog.py nu e r5 (fara memorie_es)')
av = citeste('etc/avahi/avahi-daemon.conf').decode(errors='replace').splitlines()
for r_ in ('allow-interfaces=eth0,eth1,wlan0,wlan1', 'disallow-other-stacks=yes', 'enable-wide-area=no', 'rlimit-nproc=3'):
    if r_ not in av:
        problema('etc/avahi/avahi-daemon.conf fara %s (configurarea stransa)' % r_)
print('   avahi: configurarea stransa %s' % ('DA' if 'enable-wide-area=no' in av else 'NU'))
ud = citeste('etc/udhcpc.d/50default').decode(errors='replace')
print('   etc/udhcpc.d/50default al nostru: %s' % ('DA' if 'ip route del default dev "$interface"' in ud else 'NU'))
if 'ip route del default dev "$interface"' not in ud or 'dev "$interface" metric' not in ud:
    problema('etc/udhcpc.d/50default nu e scriptul nostru (ruta pe placa raspunsului, retea-049)')
wp = citeste('etc/wpa_supplicant.conf').decode(errors='replace')
if 'key_mgmt=NONE' in wp or 'network=' in wp:
    problema('etc/wpa_supplicant.conf are o retea pusa din fabrica (reteaua deschisa straina)')
for k in ('usr/lib/enigma2/python/Components/HdsSoftcam.pyc', 'usr/lib/enigma2/python/Components/HdsSoftcam.py'):
    if k in n:
        problema('%s in imagine (scos in neutru-acces-044)' % k)
rec = sorted(k for k in n if 'recupereaza' in k.lower())
if rec:
    problema('modulul de recuperare in imagine (nu intra in 0.5.0 fara proba cu Eduard): %s' % ' '.join(rec[:3]))
# lotul dash-050: dashdemux clasic (gstreamer1.0-plugins-bad-dash) pentru canalele DVB-I .mpd: playbin v2 din servicemp3
# nu poate folosi dashdemux2 (cere parinte "streams-aware"); bibliotecile lui si libxml2 trebuie sa fie langa el, iar
# libgstadaptivedemux2.so ramane (nu se scoate)
for k in DASH_050:
    tk = tinta(k)
    m_ = dupa.get(tk or '')
    print('   dash: %s: %s' % (k, 'DA' if m_ is not None and m_.isfile() else 'LIPSESTE'))
    if m_ is None or not m_.isfile():
        problema('lipseste %s (dashdemux, lotul dash-050)' % k)
if 'usr/lib/gstreamer-1.0/libgstdash.so' in n:
    _, nd_ = strings_si_needed('usr/lib/gstreamer-1.0/libgstdash.so')
    print('     libgstdash.so NEEDED: %s' % ' '.join(nd_))
    for x in nd_:
        if not any(re.match(r'(usr/)?lib/%s$' % re.escape(x), k) for k in n):
            problema('libgstdash.so cere %s, care nu e in imagine (lotul dash-050)' % x)
# lotul hls-050: hlsdemux clasic (gstreamer1.0-plugins-bad-hls) pentru canalele DVB-I si fluxurile IPTV .m3u8: playbin v2
# din servicemp3 nu poate folosi hlsdemux2 (cere parinte "streams-aware"); tot ce cere libgsthls.so trebuie sa fie in
# imagine (libcrypto.so.3 are voie aici: lista NEEDED_INTERZISE_040 e numai pentru FFmpeg-ul nostru)
for k in HLS_050:
    tk = tinta(k)
    m_ = dupa.get(tk or '')
    print('   hls: %s: %s' % (k, 'DA' if m_ is not None and m_.isfile() else 'LIPSESTE'))
    if m_ is None or not m_.isfile():
        problema('lipseste %s (hlsdemux, lotul hls-050)' % k)
if 'usr/lib/gstreamer-1.0/libgsthls.so' in n:
    _, nd_ = strings_si_needed('usr/lib/gstreamer-1.0/libgsthls.so')
    print('     libgsthls.so NEEDED: %s' % ' '.join(nd_))
    for x in nd_:
        if not any(re.match(r'(usr/)?lib/%s$' % re.escape(x), k) for k in n):
            problema('libgsthls.so cere %s, care nu e in imagine (lotul hls-050)' % x)
# ---- lotul strat-050: paza rutei, showiframe fara proxy, IPv6 oprit din fabrica, libdvbcsa, fara hds-decodare
print('== 0.5.0 (lotul strat-050)')
for b_, n_ in ((b'def verifica_netguard(acum):', 'verifica_netguard'), (b'\nNETGUARD_INTERVAL_S = 180 ', 'la 3 minute'),
               (b'"replace", "blackhole"', 'repunerea'), (b'netguard: ruta blackhole spre %s pusa la loc', 'randul din jurnal')):
    if b_ not in wd:
        problema('usr/bin/hds-watchdog.py fara paza rutei hds-netguard (%s)' % n_)
print('   paznicul: paza rutei hds-netguard (nivelul 4): %s' % ('DA' if b'def verifica_netguard(acum):' in wd else 'NU'))
if not executabil('etc/init.d/hds-netguard') or tinta('etc/rcS.d/S41hds-netguard') != 'etc/init.d/hds-netguard':
    problema('hds-netguard lipseste sau nu e in rcS la S41 (regula pe care o pazeste paznicul)')
e2 = citeste('usr/bin/enigma2.sh').decode(errors='replace')
E2_UNSET = '\t\tunset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY\n' \
           '\t\texec /usr/bin/showiframe /usr/share/backdrop.mvi\n'
print('   enigma2.sh: showiframe pornit fara variabilele de proxy: %s' % ('DA' if E2_UNSET in e2 else 'NU'))
if E2_UNSET not in e2:
    problema('usr/bin/enigma2.sh nu porneste showiframe fara variabilele de proxy (tools/enigma2.sh.in necomis?)')
if re.search(r'^\s*/usr/bin/showiframe /usr/share/backdrop\.mvi\s*$', e2, re.M):
    problema('usr/bin/enigma2.sh porneste showiframe si direct, cu mediul intreg')
for k in ('etc/init.d/hds-ipv6',):
    print('   %s: %s' % (k, 'executabil' if executabil(k) else 'LIPSESTE sau neexecutabil'))
    if not executabil(k):
        problema('%s lipseste sau nu e executabil (IPv6 oprit din fabrica)' % k)
t6 = tinta('etc/rcS.d/S40hds-ipv6')
print('   etc/rcS.d/S40hds-ipv6 -> %s' % t6)
if t6 != 'etc/init.d/hds-ipv6':
    problema('etc/rcS.d/S40hds-ipv6 nu duce la etc/init.d/hds-ipv6 (%s)' % t6)
h6 = citeste('etc/init.d/hds-ipv6').decode(errors='replace')
if 'SEMN=${HDS_IPV6_SEMN:-/etc/hds-ipv6-pornit}' not in h6 or '\tfor c in all default; do' not in h6:
    problema('etc/init.d/hds-ipv6 nu e scriptul lotului strat-050')
semn6 = sorted(k for k in n if k.rsplit('/', 1)[-1].startswith('hds-ipv6-pornit'))
print('   semnul etc/hds-ipv6-pornit in imagine: %s' % (' '.join(semn6) or 'NU (IPv6 oprit din fabrica)'))
if semn6:
    problema('semnul IPv6 vine din imagine (%s): IPv6 ar fi pornit din fabrica' % ' '.join(semn6))
sy = citeste('etc/sysctl.conf').decode(errors='replace')
for k in sorted(x for x in n if re.match(r'(etc|usr/lib|lib)/sysctl\.d/[^/]+\.conf$', x)):
    sy += '\n' + citeste(k).decode(errors='replace')
r6_ = [l.strip() for l in sy.splitlines() if 'ipv6' in l and not l.strip().startswith('#')]
print('   randuri ipv6 in sysctl.conf si sysctl.d: %s' % (r6_ or 'niciunul'))
if r6_:
    problema('sysctl.conf sau sysctl.d schimba IPv6 dupa hds-ipv6: %r' % r6_)
od = citeste('usr/bin/odhcp6c').decode(errors='replace')
odm = dupa.get(tinta('usr/libexec/hds-odhcp6c/odhcp6c') or '')
odr = citeste(tinta('usr/libexec/hds-odhcp6c/odhcp6c') or '')
print('   usr/bin/odhcp6c: %s; usr/libexec/hds-odhcp6c/odhcp6c: %s' % (
    'poarta' if od.startswith('#!/bin/sh') else 'NU e poarta',
    'ELF executabil' if odr[:4] == b'\x7fELF' and odm is not None and odm.mode & 0o111 else 'LIPSESTE'))
if not od.startswith('#!/bin/sh') or '[ -e "${HDS_IPV6_SEMN:-/etc/hds-ipv6-pornit}" ] || exit 0\n' not in od \
        or 'exec /usr/libexec/hds-odhcp6c/odhcp6c "$@"' not in od or not executabil('usr/bin/odhcp6c'):
    problema('usr/bin/odhcp6c nu e poarta semnului /etc/hds-ipv6-pornit')
if odr[:4] != b'\x7fELF' or odm is None or not odm.mode & 0o111:
    problema('usr/libexec/hds-odhcp6c/odhcp6c lipseste sau nu e program ELF executabil')
if '[ -e /etc/hds-ipv6-pornit ] || exit 0' not in citeste('etc/network/if-up.d/odhcp6c').decode(errors='replace'):
    problema('etc/network/if-up.d/odhcp6c fara poarta semnului /etc/hds-ipv6-pornit')
csa = [k for k in n if re.match(r'usr/lib/libdvbcsa\.so\.1(\.|$)', k)]
print('   libdvbcsa: %s' % (' '.join(sorted(csa)) or 'LIPSESTE'))
tcsa = tinta('usr/lib/libdvbcsa.so.1')
if not tcsa or not dupa[tcsa].isfile():
    problema('lipseste usr/lib/libdvbcsa.so.1 (lotul strat-050)')
else:
    _, nd_ = strings_si_needed(tcsa)
    print('     libdvbcsa.so.1 NEEDED: %s' % ' '.join(nd_))
    for x in nd_:
        if not any(re.match(r'(usr/)?lib/%s$' % re.escape(x), k) for k in n):
            problema('libdvbcsa.so.1 cere %s, care nu e in imagine' % x)
dec = sorted(k for k in n if 'hds-decodare' in k.rsplit('/', 1)[-1])
print('   hds-decodare in imagine: %s' % (' '.join(dec) or 'NU (alegerea ramane ascunsa)'))
if dec:
    problema('hds-decodare in imagine (alegerea Decodeaza mai tarziu ar aparea): %s' % ' '.join(dec))
# ---- catalogele .mo: textele din TEXTE_MO
print('== catalogele .mo (%d texte in TEXTE_MO)' % len(TEXTE_MO))
for l in LIMBI:
    k = 'usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo' % l
    d = citeste(k)
    if not d:
        problema('lipseste ' + k); continue
    cat = gettext.GNUTranslations(io.BytesIO(d))._catalog
    ids = [i for i in cat if isinstance(i, str)]
    print('   %s: %d mesaje' % (l, len(ids)))
    for ver, msgid, limbi, cum in TEXTE_MO:
        if limbi is not None and l not in limbi:
            continue
        if cum == 'tradus':
            v = cat.get(msgid)
            print('      %r -> %r' % (msgid, v))
            if not v:
                problema('%s: catalogul .mo fara traducere pentru %r (%s)' % (l, msgid, ver))
        elif cum == 'lipsa':
            print('      %r: %s' % (msgid, 'INCA IN CATALOG' if msgid in cat else 'disparut'))
            if msgid in cat:
                problema('%s: catalogul .mo are inca %r (%s)' % (l, msgid, ver))
        elif cum == 'plural':
            fp = [cat[(msgid, i)] for i in range(6) if (msgid, i) in cat]
            print('      %r (plural) -> %r' % (msgid, fp))
            if not fp or not all(fp):
                problema('%s: catalogul .mo fara toate formele de plural pentru %r (%s)' % (l, msgid, ver))
        elif cum == 'unul-cu-inceputul':
            nr = len([i for i in ids if i.startswith(msgid)])
            print('      %r...: %d' % (msgid, nr))
            if nr != 1:
                problema('%s: catalogul .mo are %r... de %d ori (astept 1; %s)' % (l, msgid, nr, ver))
        else:
            v = cat.get(msgid)
            print('      %r -> %r' % (msgid, v))
            if v != cum[1]:
                problema('%s: %r nu e tradus %r: %r (%s)' % (l, msgid, cum[1], v, ver))
# ---- de la 0.1.7: e2reactor.py din comiterea data la --sha
print('== e2reactor.py (comiterea %s)' % a.sha[:10])
g = git('show', a.sha + ':e2reactor.py')
ei = citeste(P + 'e2reactor.py')
ec = citeste(P + 'e2reactor.pyc')
print('   git %d octeti md5 %s; imagine .py %d octeti md5 %s; .pyc %d octeti' % (
    len(g), hashlib.md5(g).hexdigest()[:12], len(ei), hashlib.md5(ei).hexdigest()[:12], len(ec)))
if not g:
    problema('nu pot citi e2reactor.py din comiterea %s' % a.sha)
elif ei != g:
    problema('e2reactor.py din imagine nu e cel din comiterea %s' % a.sha[:10])
for nume in (b'_armTimeout', b'_timeoutReached', b'_in_poll'):
    print('   e2reactor.pyc: %s %s' % (nume.decode(), 'DA' if nume in ec else 'LIPSESTE'))
    if nume not in ec:
        problema('e2reactor.pyc fara %s (nu e cel nou)' % nume.decode())
# ---- termenii interzisi in fisierele noastre (toti, si cei #D)
print('== termenii interzisi in fisierele noastre (toti, si cei trecuti pe comentariu; se arata numai numarul)')
termeni = []
if a.termeni_kit:
    try:
        for l in open(a.termeni_kit, encoding='utf-8'):
            l = l.rstrip('\n')
            if l.startswith('#D:'):
                l = l[3:]
            if l and not l.startswith('#') and ':' in l:
                c, tt = l.split(':', 1)
                if tt.strip():
                    termeni.append((c.strip(), tt.lower().encode()))
    except OSError as e:
        problema('lista termenilor nu se poate citi (%s)' % e.__class__.__name__)
if not termeni:
    problema('lista termenilor interzisi e goala sau nedata (--termeni-kit)')
proprietar = {}
for m in membri:
    k = m.name.lstrip('./')
    if k.startswith('var/lib/opkg/info/') and k.endswith('.list'):
        pk = k[len('var/lib/opkg/info/'):-5]
        for l in t.extractfile(m).read().decode(errors='replace').splitlines():
            p = l.split('\t')[0].strip().lstrip('/')
            if p:
                proprietar[p] = pk
def al_nostru(pk):
    return pk is not None and pk.startswith(('enigma2-hdsatelit', 'enigma2-plugin-extensions-hds', 'hds-', 'hdsatelit-'))
nostre = [k for k in n if dupa[k].isfile() and (al_nostru(proprietar.get(k)) or k == 'usr/bin/timerTask.py')]
print('   termeni: %d; fisiere ale noastre (pachetele noastre + usr/bin/timerTask.py): %d; timerTask.py %s' % (
    len(termeni), len(nostre), 'DA' if 'usr/bin/timerTask.py' in nostre else 'LIPSESTE'))
gasite = 0
cu_oscam = []
for k in sorted(nostre):
    d = citeste(k).lower()
    nk = k.lower().encode()
    for i, (c, tt) in enumerate(termeni):
        if tt in d or tt in nk:
            gasite += 1
            problema('termenul interzis #%d in fisierul nostru %s (%s)' % (i + 1, k, proprietar.get(k, 'fara pachet')))
    if b'oscam' in d:
        cu_oscam.append(k)
print('   potriviri in fisierele noastre: %d' % gasite)
print('   de stiut: „oscam” in continutul a %d fisiere ale noastre (niciunul nu e OScam):' % len(cu_oscam))
for k in cu_oscam:
    print('     ', k)
# ---- 0.6.0: imaginea CURATA (o descarca oricine de pe site, pentru Amiko Viper 4K V20; la fel pentru V30, --model)
# Cade daca gaseste in rootfs: authorized_keys (dropbear, .ssh) si chei de gazda gata facute, .netrc, sursa de feed de
# PROBA, chei de traducere sau de subtitrari (Azure, DeepL, Groq, Google si altele; dupa numele fisierului si dupa forma
# cheii), jetoane web scrise in fisiere, adrese din reteaua de acasa (192.168.1.x) in fisiere de configurare, cai ale
# PC-ului (D:/Programare, /mnt/d, adely, C:/Users), fisiere si valori de amprenta ale lui .122 (machine-id, cheia de
# gazda, amprenta modelului, adresele MAC; citite din fisierele date, niciodata tiparite). Scrie in raport (--raport)
# starea parolei root si a SSH-ului la prima pornire, fara sa schimbe ceva. Nicio valoare gasita nu se tipareste: numai
# calea, felul si numarul.
print('== 0.6.0: imaginea curata (pentru descarcarea de pe sit)')
RAPORT = []
def rap(x):
    RAPORT.append(x); print('   ' + x)
NR_INAINTE_CURAT = len(probleme)
TOATE = [k for k in sorted(n) if dupa[k].isfile()]
COD = re.compile(r'\.(py|pyc|pyo|so(\.\d+)*|mo|ko|a|o|bin|mvi|jpg|png|svg|ttf|otf|woff2?|gz|bz2|xz|zst|dat|traineddata)$')
def e_cod(k):
    return bool(COD.search(k)) or k.startswith(('usr/lib/python3', 'usr/share/doc/', 'usr/share/man/'))
def e_config(k):
    if e_cod(k):
        return False
    return k.startswith(('etc/', 'home/', 'var/', 'root/')) or bool(re.search(r'\.(conf|cfg|ini|json|xml|txt|rules|list)$', k))
# 1. chei SSH: authorized_keys, dosare .ssh, chei de gazda gata facute (toate receptoarele ar avea aceeasi cheie)
ak = sorted(k for k in n if re.search(r'(^|/)authorized_keys2?$', k) or re.search(r'(^|/)\.ssh(/|$)', k))
for k in ak:
    problema('cheie SSH in imagine: %s' % k)
hk = sorted(k for k in TOATE if re.match(r'etc/dropbear/', k) or re.match(r'etc/ssh/ssh_host_', k) or
            re.search(r'(^|/)(dropbear_\w+_host_key|ssh_host_\w+_key)(\.pub)?$', k))
for k in hk:
    problema('cheie de gazda gata facuta in imagine: %s' % k)
rap('chei SSH (authorized_keys, .ssh): %d; chei de gazda gata facute: %d' % (len(ak), len(hk)))
# 2. .netrc
nr_ = sorted(k for k in n if re.search(r'(^|/)\.?netrc$', k))
for k in nr_:
    problema('.netrc in imagine: %s' % k)
# 3. sursa de feed de PROBA (dupa nume; dupa continut in trecerea de mai jos)
pf = sorted(k for k in n if re.search(r'(?i)proba[-_]?feed|hdsatelit-proba', k))
for k in pf:
    problema('fisier al feedului de proba in imagine: %s' % k)
# 4. chei de traducere, de subtitrari si alte chei de API: dupa numele fisierului (in afara codului) si dupa forma lor
# numele generale (api-key, cheie, secret, token, .pem, .key) oriunde in afara codului; numele furnizorilor numai in
# locurile cu date ale receptorului (etc, home, var, root): in usr/share sunt nume de placi (de pilda ALSA Google-Eve)
NUME_CHEIE = re.compile(r'(?i)(api[_-]?key|apikey|cheie|cheia|secret|credential|token|\.pem$|\.key$)')
NUME_FURNIZOR = re.compile(r'(?i)(azure|deepl|groq|google|gemini|openai|elevenlabs|opensubtitles|subdl)[^/]*\.(json|txt|conf|cfg|ini|key)$')
nume_ch = sorted(k for k in TOATE if not e_cod(k) and (NUME_CHEIE.search(k.rsplit('/', 1)[-1]) or
                 (k.startswith(('etc/', 'home/', 'var/', 'root/')) and NUME_FURNIZOR.search(k.rsplit('/', 1)[-1]))))
# fisierele de certificate ale sistemului (autoritatile, publice) nu sunt chei
nume_ch = [k for k in nume_ch if not k.startswith(('etc/ssl/certs/', 'usr/share/ca-certificates/'))]
# cheia aplicatiei OpenSubtitles (reteta hdsatelit-opensubtitles, SBR 15.11.2026): cheia de consumator a aplicatiei,
# facuta ca sa stea in client (receptorul o trimite in antetul Api-Key, la fel ca orice aplicatie OpenSubtitles); nu e a
# omului si nici a unui server. Numai calea aceasta; orice alt fisier .key ramane problema.
CHEI_APLICATIE = ('usr/share/hdsatelit/opensubtitles-aplicatie.key',)
nume_ch = [k for k in nume_ch if k not in CHEI_APLICATIE]
nume_gol = []
for k in nume_ch:
    c_ = [l for l in citeste(k).decode(errors='replace').splitlines() if l.strip() and not l.lstrip().startswith('#')]
    if c_:
        problema('fisier cu nume de cheie sau jeton, cu continut, in imagine: %s' % k)
    else:
        nume_gol.append(k)
FORME = (('Groq', rb'gsk_[A-Za-z0-9]{40,}'),
         ('Google', rb'AIza[0-9A-Za-z_\-]{35}'),
         ('DeepL', rb'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:fx'),
         ('OpenAI', rb'sk-(?:proj-)?[A-Za-z0-9_\-]{32,}'),
         ('ElevenLabs', rb'sk_[0-9a-f]{48}'),
         ('GitHub', rb'gh[pousr]_[A-Za-z0-9]{36}'),
         ('Azure', rb'(?i)(?:ocp-apim-subscription-key|azure[_\-. ]?(?:key|cheie|subscription))["\']?\s*[:=]\s*["\']?[0-9A-Za-z]{32,84}'),
         # o cheie privata adevarata: antetul PEM urmat de corpul ei (bibliotecile au numai antetul, ca text de cautat)
         ('cheie privata', rb'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/=]{40,}'))
FORME = [(nume, re.compile(rx_)) for nume, rx_ in FORME]
# chei de proba publice ale bibliotecilor straine (scrise in sursa lor din amonte, pentru propriile probe): se spun, nu cad
CHEI_PROBA = (('usr/lib/libgnutls.so.', 'cheie privata',
               'cheile de proba ale GnuTLS (lib/crypto-selftests-pk.c din sursa 3.8.13, publice; probele de la pornirea bibliotecii)'),)
chei_proba = []
# setarile enigma2 puse in imagine: niciun rand cu cheie, jeton sau parola cu valoare
st_ = [k for k in TOATE if re.match(r'etc/enigma2/settings', k)]
for k in st_:
    for l in citeste(k).decode(errors='replace').splitlines():
        if re.search(r'(?i)(key|cheie|token|jeton|parola|password|secret)[^=]*=\S', l):
            problema('rand cu cheie, jeton sau parola in %s: %s=...' % (k, l.split('=', 1)[0][:80]))
# 5-7: jetoanele web, adresele din reteaua de acasa, caile PC-ului; in trecerea unica de mai jos
IP = re.compile(rb'(?<![0-9.])192\.168\.1\.(\d{1,3})(?![0-9])')
# aparatele din casa (CLAUDE.md, aparatele de proba; .111 calculatorul cu Ollama, .122 receptorul de proba): intr-un fisier
# de configurare cad; in cod se spun separat (de curatat in imaginea urmatoare: continutul 0.6.0 = ce ruleaza pe .122)
IP_ACASA = (b'102', b'107', b'111', b'115', b'118', b'120', b'122', b'124')
# caile anume ale PC-ului cad oriunde; C:/Users e o cale generala de Windows (exemple in documentatii straine): cade numai
# in fisierele noastre
CALE_PC = re.compile(rb'(?i)(d:[/\\]{1,2}programare|/mnt/d/|\badely\b)')
CALE_WIN = re.compile(rb'(?i)c:[/\\]{1,2}users[/\\]')
JETON = re.compile(rb'(?i)(^|\n)\s*(token|jeton|cookie|sesiune)\s*[=:]\s*["\']?[A-Za-z0-9_\-]{16,}')
def numai_comentarii(d, rx_):
    # True daca fiecare potrivire e pe un rand de comentariu (# sau ;), ca exemplele din openssl.cnf
    for m_ in rx_.finditer(d):
        inc = d.rfind(b'\n', 0, m_.start()) + 1
        if not d[inc:m_.start()].lstrip().startswith((b'#', b';')):
            return False
    return True
# 8. amprentele lui .122: fisierele dupa nume si valorile citite din copiile de pe PC (nu se tiparesc)
af = sorted(k for k in n if re.search(r'(?i)(^|/)(amprenta[^/]*|kh-receptor[^/]*|kh122[^/]*|receptor\.txt|amprente-122[^/]*)$', k))
for k in af:
    problema('fisier de amprenta in imagine: %s' % k)
mid = citeste('etc/machine-id').strip()
if mid and mid != b'uninitialized':
    problema('etc/machine-id are o valoare (fiecare receptor trebuie sa-si faca una)')
VALORI_122 = []
def adauga_valoare(nume, v):
    v = v.strip()
    if len(v) >= 12:
        VALORI_122.append((nume, v)); VALORI_122.append((nume + ' (litere mari)', v.upper()))
try:
    adauga_valoare('machine-id', open(a.machine_id_122, 'rb').read())
except OSError:
    print('   ATENTIE: machine-id al lui .122 nu se poate citi (%s)' % a.machine_id_122)
try:
    for l in open(a.kh_122, 'rb').read().splitlines():
        p_ = l.split()
        if len(p_) >= 3:
            adauga_valoare('cheia de gazda', p_[2])
except OSError:
    print('   ATENTIE: cheia de gazda a lui .122 nu se poate citi (%s)' % a.kh_122)
try:
    for l in open(a.receptor_122, 'rb').read().splitlines():
        if l.startswith(b'amprenta='):
            adauga_valoare('amprenta modelului', l.split(b'=', 1)[1])
except OSError:
    print('   ATENTIE: amprenta lui .122 nu se poate citi (%s)' % a.receptor_122)
try:
    for l in open(a.mac_122, 'rb').read().splitlines():
        if re.match(rb'(eth|wlan)\d=', l):
            v_ = l.split(b'=', 1)[1].strip()
            adauga_valoare('adresa MAC ' + l.split(b'=', 1)[0].decode(), v_)
            adauga_valoare('adresa MAC fara : ' + l.split(b'=', 1)[0].decode(), v_.replace(b':', b''))
except OSError:
    print('   ATENTIE: adresele MAC ale lui .122 nu se pot citi (%s); verificarea lor e sarita' % a.mac_122)
# trecerea unica peste continutul fiecarui fisier (arhiva e in memorie; fiecare fisier se citeste o data)
po, fp, forme_g, jw, ip_conf, ip_cod, cp_, av_, ip_acasa_cod, ip_coment, win_strain = [], [], [], [], [], [], [], [], [], [], []
for k in TOATE:
    d = citeste(k)
    if k.startswith('etc/opkg/') and re.search(rb'(?i)proba', d):
        po.append(k); problema('cuvantul proba (feedul de proba) in %s' % k)
    if b'feed/proba' in d and not e_cod(k):
        fp.append(k); problema('adresa feedului de proba intr-un fisier de date: %s' % k)
    for nume, rx_ in FORME:
        if rx_.search(d):
            ex_ = [x[2] for x in CHEI_PROBA if k.startswith(x[0]) and nume == x[1]]
            if ex_:
                chei_proba.append((k, ex_[0]))
            else:
                forme_g.append((k, nume)); problema('o cheie %s (dupa forma) in %s (valoarea nu se arata)' % (nume, k))
    # un jeton scris: valoarea de cel putin 16 semne pusa dupa cheie; in cod numele cheii apar fara valoare
    if (not e_cod(k) and re.search(rb'(?i)hdswebcontrol\.token\s*=\s*[A-Za-z0-9_\-]{16,}', d)) or \
            (k.startswith(('etc/', 'home/', 'var/', 'root/')) and not e_cod(k) and JETON.search(d)):
        jw.append(k); problema('jeton web scris in %s (valoarea nu se arata)' % k)
    g = IP.findall(d)
    if g:
        acasa = sorted(set(x.decode() for x in g if x in IP_ACASA))
        if e_config(k) and numai_comentarii(d, IP):
            ip_coment.append((k, len(g)))
        elif e_config(k):
            ip_conf.append(k); problema('adresa din reteaua de acasa (192.168.1.x) intr-un fisier de configurare: %s (%d)' % (k, len(g)))
        else:
            ip_cod.append((k, len(g)))
            if acasa:
                ip_acasa_cod.append((k, ' '.join('.' + x for x in acasa)))
    if CALE_PC.search(d) or CALE_PC.search(k.encode()):
        cp_.append(k); problema('cale a PC-ului (D:/Programare, /mnt/d, adely) in %s' % k)
    if CALE_WIN.search(d):
        if al_nostru(proprietar.get(k)) or proprietar.get(k) is None:
            cp_.append(k); problema('cale Windows C:/Users intr-un fisier al nostru: %s' % k)
        else:
            win_strain.append((k, proprietar.get(k)))
    for nume, v in VALORI_122:
        if v in d:
            av_.append(k); problema('valoare a lui .122 (%s) in %s' % (nume, k))
rap('.netrc: %d; feedul de proba: %d fisiere dupa nume, %d in etc/opkg, %d adrese in date' % (len(nr_), len(pf), len(po), len(fp)))
rap('chei dupa numele fisierului: %d cu continut, %d goale (de stiut: %s); chei dupa forma: %d; fisiere settings in imagine: %d' % (
    len(nume_ch) - len(nume_gol), len(nume_gol), ' '.join(nume_gol) or '-', len(forme_g), len(st_)))
for k, x in chei_proba:
    rap('de stiut, nu cade: %s: %s' % (k, x))
rap('jetoane web scrise in fisiere: %d' % len(jw))
rap('192.168.1.x: %d fisiere de configurare (cad), %d numai in comentarii (exemple), %d fisiere de cod sau date (exemple, de stiut)' % (
    len(ip_conf), len(ip_coment), len(ip_cod)))
for k, c in ip_coment:
    print('     de stiut, numai in comentarii: %s (%d)' % (k, c))
for k, c in ip_cod:
    print('     de stiut, in cod sau date: %s (%d)' % (k, c))
rap('aparatele din casa (192.168.1.%s) in cod: %s' % ('/'.join(x.decode() for x in IP_ACASA),
    '; '.join('%s (%s)' % x for x in ip_acasa_cod) or 'niciunul'))
rap('cai ale PC-ului: %d fisiere; C:/Users in fisiere straine (exemple din documentatie, de stiut): %s' % (
    len(cp_), ' '.join('%s (%s)' % x for x in win_strain) or 'niciunul'))
rap('amprente ale lui .122: %d fisiere dupa nume, %d valori cautate (machine-id, cheia de gazda, amprenta, MAC), %d gasite;'
    ' etc/machine-id %s' % (len(af), len(VALORI_122) // 2, len(av_), 'lipsa sau gol' if not mid else
                            ('uninitialized' if mid == b'uninitialized' else 'CU VALOARE')))
# 9. dosarul de recuperare: pe V20 AMANAT pentru imaginea urmatoare (marcajul din rootfs fara upd_path=); pe alt model
# (V30, V40: alfa, doar pentru testeri) randul trebuie sa fie cel din regulile modelului (--reguli-model; la V30
# /amiko/u57, la V40 /e2/update, ca imaginile publice pentru fiecare), cu confirmat=nu (fara el eticheta ar avea UPD_PATH gol)
hm_ = citeste('etc/hdsatelit-model')
if a.model == 'viper4kv20':
    if re.search(rb'(?m)^upd_path=', hm_):
        problema('etc/hdsatelit-model are upd_path= (AMANAT: nu intra in 0.6.0)')
    if re.search(rb'(?m)^confirmat=', hm_):
        problema('etc/hdsatelit-model are confirmat= (V20 e confirmat)')
elif a.model in ('viper4k', 'sf8008', 'sf8008m'):
    # lotul imagine-060-v10: V10 fara upd_path (driverul nu are /proc/stb/info/upd_path; recuperarea e arhiva
    # producatorului), cu numele partitiilor nucleului si ale sistemului pentru garda (linuxkernel1, userdata); lotul
    # imagine-060-sf8008: la fel pe SF8008 (aceeasi asezare a partitiilor, boxtype sf8008)
    # lotul imagine-060-sf8008m: la fel pe SF8008 MINI (boxtype sf8008m)
    et_ = {'viper4k': 'V10', 'sf8008': 'SF8008'}.get(a.model, 'SF8008 MINI')
    dosar_ = None
    if re.search(rb'(?m)^upd_path=', hm_):
        problema('etc/hdsatelit-model are upd_path= (%s nu are nodul upd_path)' % et_)
    for k_, v_ in (('kernel_name', 'linuxkernel1'), ('rootfs_name', 'userdata'), ('kernel_part', 'mmcblk0p12'),
                   ('rootfs_part', 'mmcblk0p16'), ('boxtype', a.model), ('machine', a.model)):
        if not re.search(rb'(?m)^' + k_.encode() + rb'=' + v_.encode() + rb'$', hm_):
            problema('etc/hdsatelit-model fara %s=%s (%s)' % (k_, v_, et_))
    if not re.search(rb'(?m)^confirmat=nu$', hm_):
        problema('etc/hdsatelit-model fara confirmat=nu (model neprobat pe aparat)')
    if not re.search(rb'(?m)^machinebuild=' + a.model.encode() + rb'$', hm_):
        problema('etc/hdsatelit-model nu e pentru %s' % a.model)
    if not re.search(rb'(?m)^version=' + re.escape(VERSIUNE.encode()) + rb'$', hm_):
        problema('etc/hdsatelit-model nu are version=%s' % VERSIUNE)
    rap('model %s (%s): etc/hdsatelit-model fara upd_path, cu linuxkernel1/userdata, version=%s si confirmat=nu '
        '(imagine alfa, doar pentru testeri)' % (a.model, et_, VERSIUNE))
else:
    dosar_ = re.search(r'(?m)^upd_path=(/amiko/[A-Za-z0-9_.-]+|/e2/update)$', open(a.reguli_model, encoding='utf-8').read()) if a.reguli_model else None
    if not dosar_:
        problema('regulile modelului (--reguli-model) fara upd_path=/amiko/... sau /e2/update')
    elif not re.search(rb'(?m)^upd_path=' + re.escape(dosar_.group(1).encode()) + rb'$', hm_):
        problema('etc/hdsatelit-model fara upd_path=%s (regulile modelului)' % dosar_.group(1))
    if not re.search(rb'(?m)^confirmat=nu$', hm_):
        problema('etc/hdsatelit-model fara confirmat=nu (model neprobat pe aparat)')
    if not re.search(rb'(?m)^machinebuild=' + re.escape(a.model.encode()) + rb'$', hm_):
        problema('etc/hdsatelit-model nu e pentru %s' % a.model)
    rap('model %s: etc/hdsatelit-model cu upd_path=%s si confirmat=nu (imagine alfa, doar pentru testeri)' % (
        a.model, dosar_.group(1) if dosar_ else '?'))
# 10. raportul parolei root si al SSH-ului la prima pornire (numai citire, nu se schimba nimic)
sh_ = citeste('etc/shadow').decode(errors='replace')
rr_ = [l for l in sh_.splitlines() if l.startswith('root:')]
camp = rr_[0].split(':')[1] if rr_ else None
stare_root = ('LIPSESTE' if camp is None else 'goala (GRESEALA)' if camp == '' else
              'blocata (`*`): fara parola pana la prima pornire' if camp in ('*', '!', '!*') else 'are un hash gata pus (GRESEALA)')
if camp is None or camp not in ('*', '!', '!*'):
    problema('etc/shadow: root nu e blocat in imagine (%s)' % stare_root)
pw_ = [l for l in citeste('etc/passwd').decode(errors='replace').splitlines() if l.startswith('root:')]
alte_goale = [l.split(':')[0] for l in sh_.splitlines() if l.count(':') >= 2 and l.split(':')[1] == '']
for u_ in alte_goale:
    problema('etc/shadow: contul %s are parola goala' % u_)
dd_ = citeste('etc/default/dropbear').decode(errors='replace')
args_ = re.findall(r'(?m)^DROPBEAR_EXTRA_ARGS="?([^"\n]*)"?', dd_)
rcd = sorted(k for k in n if re.match(r'etc/rc[2-5]\.d/S\d\ddropbear$', k))
rch = sorted(k for k in n if re.match(r'etc/rc[2-5]\.d/S\d\dhds-ssh$', k))
rl_ = citeste('etc/security/hds-ssh-retea-locala.conf').decode(errors='replace')
rr2 = citeste('etc/security/hds-ssh-retele-locale.conf').decode(errors='replace')
reg2 = [l for l in rr2.splitlines() if l.strip() and not l.startswith('#')]
idr = citeste('etc/init.d/dropbear').decode(errors='replace')
rap('PAROLA ROOT in imagine: %s; shell root: %s; conturi cu parola goala: %s' % (
    stare_root, (pw_[0].split(':')[6] if pw_ and pw_[0].count(':') >= 6 else 'LIPSESTE'), ' '.join(alte_goale) or 'niciunul'))
rap('LA PRIMA PORNIRE: etc/init.d/hds-ssh (%s) cheama hds-ssh-parola prima: parola intamplatoare de 12 semne, numai '
    'hash-ul in /etc/shadow, textul aratat in Setari > Retea > Acces SSH si in interfata web; hds-ssh-stick prima pune o '
    'singura data cheile publice din hdsatelit/ssh/ de pe stick (arhiva publica nu are acest dosar)' % (' '.join(rch) or 'LIPSESTE'))
rap('SSH: dropbear pornit din %s, DROPBEAR_EXTRA_ARGS=%r; cheile de gazda se fac pe fiecare receptor la prima pornire: %s; '
    'fara chei autorizate in imagine' % (' '.join(rcd) or 'NICAIERI', args_[-1] if args_ else None,
                                         'da' if 'dropbearkey' in idr else 'NU SE VEDE in etc/init.d/dropbear'))
rap('SSH: regula "Fara parola in reteaua locala": %s; retelele primite: %d randuri "+ : root", ultimul rand %r' % (
    'oprita (toti dau parola)' if re.search(r'(?m)^\+ : ALL : ALL', rl_) and not re.search(r'(?m)^-', rl_) else 'PORNITA SAU LIPSA',
    sum(1 for l in reg2 if l.startswith('+ : root : ')), reg2[-1] if reg2 else None))
if not rch:
    problema('lipseste pornirea hds-ssh in rc2-5 (parola de la prima pornire)')
NR_CURAT = len(probleme) - NR_INAINTE_CURAT
rap('NEPOTRIVIRI ale imaginii curate: %d' % NR_CURAT)
if a.raport:
    with open(a.raport, 'w', encoding='utf-8') as f_:
        f_.write('Imaginea 0.6.0: verificarea imaginii curate (verifica-rootfs-060.py), %s\n' % a.rootfs)
        f_.write('Nicio valoare gasita nu e scrisa aici: numai caile, felul si numarul.\n\n')
        for l in RAPORT:
            f_.write(l + '\n')
        for p in probleme[NR_INAINTE_CURAT:]:
            f_.write('NEPOTRIVIRE: %s\n' % p)
    print('   raportul: %s' % a.raport)
ivr = citeste('etc/image-version').decode(errors='replace')
print('== imagine: etc/image-version:', ivr.splitlines())
vr = [l for l in ivr.splitlines() if l.startswith('version=')]
# ca in Makefile.am: o cifra pe parte (0.6.0 -> 0060, 16 cifre in tot) sau, cand o parte are doua, doua cifre pe
# fiecare parte (0.6.11 -> 0000611, 19 cifre in tot; lotul versiuni-peste-9)
VNR = '0' + (VERSIUNE.replace('.', '') if re.fullmatch(r'\d\.\d\.\d', VERSIUNE) else
             ''.join('%02d' % int(x) for x in VERSIUNE.split('.')))
if not (vr and re.fullmatch(r'version=' + VNR + r'\d{12}', vr[0])):
    problema('etc/image-version nu are version=%s urmat de 12 cifre (ca in Makefile.am): %r' % (VNR, vr))
print('== NEPOTRIVIRI: %d' % len(probleme))
sys.exit(1 if probleme else 0)
