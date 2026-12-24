# Sigla animata a sistemului HD Satelit

Acest pachet nu atinge sigla bootloaderului, partitii sau drivere. Nu este instalat automat pe niciun model pana la validarea profilului sau pe `hdsflashmic`. Nu exista modele validate implicit in aceasta ramura.

Filmele se refac pe PC cu `tools/fa_sigla_animata.py` (uneltele noastre), din `recipes-local/hdsatelit-bootlogo/files/backdrop.mvi` al bazei `237e3aa71c`. Sursa SHA256: `6e940777c0cdd2acde2ec1ad63afdea788e27557f8617ef95c6436ea4f19f80e`. Grafica apartine HD Satelit; nu exista text, fete sau grafica noua. Generarea completa si capetele decodate sunt in `R/BLA1012A/filme/probe-bucla.json`.

- MPEG-2: 720x576, 16:9 anamorfic, 25 fps, 4 s, numai intra, 1.745.496 octeti. Candidat pentru decodoare LinuxTV ARM/MIPS/SH4, fara compatibilitate hardware declarata prin simpla extensie.
- H.264: 1280x720, 16:9, 25 fps, 4 s, numai intra, fara audio, 1.401.065 octeti. Candidat HiSilicon; acelasi film poate fi folosit pe Amlogic numai dupa verificarea playerului nativ.

Se instaleaza UN SINGUR film: `/usr/share/bootvideo.mp4` (`HDS_SIGLA_ANIMATA_FORMAT = "h264"`, implicit) sau `/usr/share/bootvideo.m2v` (`"mpeg2"`). Este langa sigla fixa si poate fi inlocuit de utilizator; opkg il trateaza ca fisier de configurare. Nu se ruleaza ffmpeg si nu se genereaza cadre pe receptor.

Profilul de constructie `HDS_SIGLA_ANIMATA_MODELE` este un obiect JSON indexat prin boxtype. Campurile unui profil sunt `machine` (numele OE, daca difera), `chip` (exact ca in proc), `familie` (`bcm`, `hisi`, `amlogic`, `sh4`), `player` (`/usr/bin/exteplayer3`), `film` (una dintre caile de mai sus), `validat` si `proba`. `proba` trebuie sa aiba `redare`, `bucla`, `predare` adevarate, `referinta` si numere pozitive `prima_tasta_inainte_ms`, `prima_tasta_dupa_ms`, cu dupa <= inainte. Nu se completeaza cu rezultate simulate. Sablonul implicit este `{}`. Setarea trebuie definita comun pentru reteta acestui pachet si cea a siglei fixe.

Playerul foloseste bucla sa nativa si prioritate 19. Canalul de comenzi ramane deschis; `q` cere oprirea normala, apoi exista termene pentru TERM/KILL. Supervizorul si copilul tin lacatul pana la eliberare. Predarea la primul serviciu este serializata cu pornirea; la o oprire neconfirmata numai prima redare asteapta, prin eTimer, fara blocarea tastelor. La eroare sau expirare se incearca sigla fixa prin utilitarul existent al placii, fara oprirea daemonilor existenti.

Verificari ramase coordonatorului: constructie dupa seria A7, instalare optionala, redare HDMI si continuitatea buclei, lipsa unui negru lung la predare, profil/kernel/player exact, masuratori repetate de boot rece pana la prima tasta raspunsa (implicit Da numai daca nu cresc), loc liber pe fiecare familie. Pe daemonii persistenti ai placii trebuie verificata separat si calea de rezerva. Probele PC nu dovedesc aceste proprietati fizice.
