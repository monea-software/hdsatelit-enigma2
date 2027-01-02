# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The texts of Components/HdsPredare.py (PNT2212A). Not in the catalogs of the image: the small update brings them to a 0.8.0 receiver, whose
catalogs do not have them. {language: (question before the start; %d = minutes, what it waits for, stopped by the internet; %d of %d packages,
no room; %d MB free, %d MB needed)}"""

TEXTE = {
	"ro": (
		"Memoria receptorului nu ajunge pentru această actualizare cât merge interfața, așa că se instalează cu interfața oprită.\n"
		"Durează cam %d minute. Pe televizor apare alt ecran, cu numărul pachetelor instalate, iar la sfârșit interfața pornește singură. Nu opri receptorul până atunci.\n"
		"Începi acum?",
		"Actualizarea începe singură după ce receptorul termină ce face acum (o înregistrare, timeshift sau altă lucrare).",
		"Internetul nu merge sau e foarte lent, așa că actualizarea s-a oprit la %d din %d pachete. Poți folosi receptorul. Actualizarea continuă singură la următoarea pornire a interfeței.",
		"Actualizarea nu a pornit: în memoria internă sunt %d MB liberi și trebuie %d MB. Interfața nu s-a schimbat.\n"
		"Ai două căi: scoate un plugin mare și caută din nou, sau instalează imaginea întreagă, cu pașii de pe pagina receptorului. Dacă faci întâi Copia setărilor pe un stick, imaginea nouă le pune singură la loc."),
	"en": (
		"The receiver does not have enough memory for this update while the interface is running, so it is installed with the interface stopped.\n"
		"It takes about %d minutes. The TV shows another screen, with the number of packages installed, and at the end the interface starts by itself. Do not turn the receiver off until then.\n"
		"Start now?",
		"The update starts by itself after the receiver finishes what it is doing now (a recording, timeshift or another job).",
		"The internet does not work or is very slow, so the update stopped at %d of %d packages. You can use the receiver. The update continues by itself the next time the interface starts.",
		"The update did not start: the internal memory has %d MB free and %d MB are needed. The interface has not changed.\n"
		"You can do one of two things: remove a large plugin and search again, or install the full image with the steps on the page of your receiver. If you make a Settings copy on a USB stick first, the new image puts your settings back by itself."),
	"ar": (
		"لا يحتوي جهاز الاستقبال على ذاكرة كافية لهذا التحديث أثناء تشغيل الواجهة، لذا يتم تثبيته مع إيقاف الواجهة.\n"
		"يستغرق الأمر حوالي %d دقائق. يعرض التلفاز شاشة أخرى، مع عدد الحزم المثبتة، وفي النهاية تبدأ الواجهة من تلقاء نفسها. لا توقف تشغيل جهاز الاستقبال حتى ذلك الحين.\n"
		"ابدأ الآن؟",
		"يبدأ التحديث من تلقاء نفسه بعد أن ينتهي جهاز الاستقبال مما يفعله الآن (تسجيل، تايم شيفت أو مهمة أخرى).",
		"الإنترنت لا يعمل أو بطيء جداً، لذا توقف التحديث عند %d من أصل %d حزمة. يمكنك استخدام جهاز الاستقبال. سيستمر التحديث من تلقاء نفسه في المرة القادمة التي تبدأ فيها الواجهة.",
		"لم يبدأ التحديث: في الذاكرة الداخلية %d ميجابايت فارغة والمطلوب %d ميجابايت. لم تتغير الواجهة.\n"
		"أمامك حلان: احذف إضافة كبيرة وابحث من جديد، أو ثبّت صورة النظام الكاملة باتباع الخطوات الموجودة في صفحة جهازك. إذا أنشأت أولاً النسخة الاحتياطية للإعدادات على ذاكرة USB، فستعيد الصورة الجديدة إعداداتك من تلقاء نفسها."),
	"bg": (
		"Приемникът няма достатъчно памет за тази актуализация, докато интерфейсът работи, затова тя се инсталира при спрян интерфейс.\n"
		"Това отнема около %d минути. Телевизорът показва друг екран с броя на инсталираните пакети, а накрая интерфейсът се стартира сам. Не изключвайте приемника дотогава.\n"
		"Да започне ли сега?",
		"Актуализацията започва сама, след като приемникът приключи това, което прави в момента (запис, timeshift или друга задача).",
		"Интернетът не работи или е много бавен, затова актуализацията спря на %d от %d пакета. Можете да използвате приемника. Актуализацията продължава сама при следващото стартиране на интерфейса.",
		"Актуализацията не започна: във вътрешната памет има %d MB свободни, а са нужни %d MB. Интерфейсът не е променен.\n"
		"Имате две възможности: премахнете голям плъгин и потърсете отново, или инсталирайте целия имидж по стъпките от страницата на вашия приемник. Ако първо направите Копие на настройките на USB флашка, новият имидж сам ще върне настройките ви."),
	"ca": (
		"El receptor no té prou memòria per a aquesta actualització mentre la interfície s'està executant, així que s'instal·la amb la interfície aturada.\n"
		"Triga uns %d minuts. La TV mostra una altra pantalla, amb el nombre de paquets instal·lats, i al final la interfície s'inicia sola. No apaguis el receptor fins aleshores.\n"
		"Comencem ara?",
		"L'actualització comença sola després que el receptor acabi el que està fent ara (un enregistrament, timeshift o una altra tasca).",
		"Internet no funciona o va molt lent, així que l'actualització s'ha aturat a %d de %d paquets. Pots utilitzar el receptor. L'actualització continua sola la propera vegada que s'iniciï la interfície.",
		"L'actualització no ha començat: la memòria interna té %d MB lliures i calen %d MB. La interfície no ha canviat.\n"
		"Tens dues opcions: elimina un plugin gran i torna a cercar, o instal·la la imatge completa amb els passos de la pàgina del teu receptor. Si abans fas una Còpia de la configuració en una memòria USB, la imatge nova torna a posar la teva configuració tota sola."),
	"cs": (
		"Přijímač nemá dost paměti na tuto aktualizaci, když běží rozhraní, proto se instaluje se zastaveným rozhraním.\n"
		"Trvá to asi %d minut. Na televizi se zobrazí jiná obrazovka s počtem nainstalovaných balíčků a na konci se rozhraní spustí samo. Do té doby přijímač nevypínej.\n"
		"Spustit teď?",
		"Aktualizace se spustí sama, až přijímač dokončí to, co teď dělá (nahrávání, timeshift nebo jinou úlohu).",
		"Internet nefunguje nebo je velmi pomalý, proto se aktualizace zastavila na %d z %d balíčků. Přijímač můžeš používat. Aktualizace bude pokračovat sama při příštím spuštění rozhraní.",
		"Aktualizace se nespustila: ve vnitřní paměti je volných %d MB a je potřeba %d MB. Rozhraní se nezměnilo.\n"
		"Máš dvě možnosti: odstraň velký plugin a hledej znovu, nebo nainstaluj celý image podle kroků na stránce svého přijímače. Když si předtím uděláš Kopii nastavení na USB disk, nový image ti nastavení sám vrátí."),
	"da": (
		"Modtageren har ikke nok hukommelse til denne opdatering, mens grænsefladen kører, så den installeres med grænsefladen stoppet.\n"
		"Det tager ca. %d minutter. TV'et viser en anden skærm, med antallet af installerede pakker, og til sidst starter grænsefladen af sig selv. Sluk ikke for modtageren, før det sker.\n"
		"Start nu?",
		"Opdateringen starter af sig selv, når modtageren er færdig med, hvad den laver nu (en optagelse, timeshift eller en anden opgave).",
		"Internettet virker ikke eller er meget langsomt, så opdateringen stoppede ved %d af %d pakker. Du kan bruge modtageren. Opdateringen fortsætter af sig selv næste gang, grænsefladen starter.",
		"Opdateringen startede ikke: der er %d MB ledig i den interne hukommelse, og der skal bruges %d MB. Grænsefladen er uændret.\n"
		"Du har to muligheder: fjern et stort plugin og søg igen, eller installer hele imaget ved at følge trinnene på siden for din modtager. Hvis du først laver en Kopi af indstillinger på en USB-nøgle, lægger det nye image selv dine indstillinger tilbage."),
	"de": (
		"Der Receiver hat nicht genug Speicher für dieses Update, während die Oberfläche läuft, daher wird es mit gestoppter Oberfläche installiert.\n"
		"Es dauert ca. %d Minuten. Der Fernseher zeigt einen anderen Bildschirm mit der Anzahl der installierten Pakete, und am Ende startet die Oberfläche von selbst. Schalte den Receiver bis dahin nicht aus.\n"
		"Jetzt starten?",
		"Das Update startet von selbst, sobald der Receiver mit dem fertig ist, was er gerade tut (eine Aufnahme, Timeshift oder eine andere Aufgabe).",
		"Das Internet funktioniert nicht oder ist sehr langsam, daher wurde das Update bei %d von %d Paketen gestoppt. Du kannst den Receiver nutzen. Das Update wird beim nächsten Start der Oberfläche von selbst fortgesetzt.",
		"Das Update wurde nicht gestartet: Im internen Speicher sind %d MB frei, gebraucht werden %d MB. Die Oberfläche wurde nicht verändert.\n"
		"Du hast zwei Möglichkeiten: Entferne ein großes Plugin und suche erneut, oder installiere das komplette Image mit den Schritten auf der Seite deines Receivers. Wenn du vorher eine Kopie der Einstellungen auf einem USB-Stick machst, stellt das neue Image deine Einstellungen von selbst wieder her."),
	"el": (
		"Ο δέκτης δεν έχει αρκετή μνήμη για αυτή την ενημέρωση όσο η διεπαφή εκτελείται, γι' αυτό εγκαθίσταται με τη διεπαφή σταματημένη.\n"
		"Διαρκεί περίπου %d λεπτά. Η τηλεόραση εμφανίζει άλλη οθόνη, με τον αριθμό των εγκατεστημένων πακέτων, και στο τέλος η διεπαφή ξεκινά μόνη της. Μην απενεργοποιείς τον δέκτη μέχρι τότε.\n"
		"Έναρξη τώρα;",
		"Η ενημέρωση ξεκινά μόνη της αφού ο δέκτης τελειώσει αυτό που κάνει τώρα (εγγραφή, timeshift ή άλλη εργασία).",
		"Το ίντερνετ δεν λειτουργεί ή είναι πολύ αργό, γι' αυτό η ενημέρωση σταμάτησε στα %d από %d πακέτα. Μπορείς να χρησιμοποιείς τον δέκτη. Η ενημέρωση συνεχίζεται μόνη της την επόμενη φορά που θα ξεκινήσει η διεπαφή.",
		"Η ενημέρωση δεν ξεκίνησε: η εσωτερική μνήμη έχει %d MB ελεύθερα και χρειάζονται %d MB. Η διεπαφή δεν άλλαξε.\n"
		"Έχεις δύο επιλογές: αφαίρεσε ένα μεγάλο πρόσθετο και ψάξε ξανά, ή εγκατάστησε ολόκληρο το image με τα βήματα στη σελίδα του δέκτη σου. Αν κάνεις πρώτα Αντίγραφο ρυθμίσεων σε στικάκι USB, το νέο image βάζει μόνο του πίσω τις ρυθμίσεις σου."),
	"es": (
		"El receptor no tiene suficiente memoria para esta actualización mientras la interfaz está en marcha, así que se instala con la interfaz detenida.\n"
		"Tarda unos %d minutos. La tele muestra otra pantalla, con el número de paquetes instalados, y al final la interfaz arranca sola. No apagues el receptor hasta entonces.\n"
		"¿Empezar ahora?",
		"La actualización empieza sola cuando el receptor termine lo que está haciendo ahora (una grabación, timeshift u otra tarea).",
		"Internet no funciona o va muy lento, así que la actualización se paró en %d de %d paquetes. Puedes usar el receptor. La actualización continúa sola la próxima vez que arranque la interfaz.",
		"La actualización no ha empezado: la memoria interna tiene %d MB libres y hacen falta %d MB. La interfaz no ha cambiado.\n"
		"Tienes dos opciones: elimina un plugin grande y busca de nuevo, o instala la imagen completa con los pasos de la página de tu receptor. Si antes haces una Copia de los ajustes en una memoria USB, la imagen nueva vuelve a poner tus ajustes sola."),
	"et": (
		"Vastuvõtjal pole selle uuenduse jaoks piisavalt mälu, kui liides töötab, seetõttu installitakse see peatatud liidesega.\n"
		"See võtab umbes %d minutit. Teleris on näha teine ekraan installitud pakettide arvuga ja lõpus käivitub liides ise. Ära lülita vastuvõtjat enne seda välja.\n"
		"Kas alustada kohe?",
		"Uuendus algab iseenesest, kui vastuvõtja on lõpetanud selle, mida ta praegu teeb (salvestamine, ajanihe või mõni muu ülesanne).",
		"Internet ei tööta või on väga aeglane, seetõttu uuendus peatus: installitud on %d paketti %d-st. Saad vastuvõtjat kasutada. Uuendus jätkub iseenesest järgmisel korral, kui liides käivitatakse.",
		"Uuendus ei alanud: sisemälus on vaba %d MB, aga vaja on %d MB. Liides ei muutunud.\n"
		"Sul on kaks võimalust: eemalda mõni suur plugin ja otsi uuesti või installi kogu image oma vastuvõtja lehel olevate juhiste järgi. Kui teed enne Seadete koopia USB-mälupulgale, paneb uus image su seaded ise tagasi."),
	"fi": (
		"Vastaanottimessa ei ole tarpeeksi muistia tähän päivitykseen käyttöliittymän ollessa käynnissä, joten se asennetaan käyttöliittymä pysäytettynä.\n"
		"Se kestää noin %d minuuttia. Televisiossa näkyy toinen näyttö, jossa on asennettujen pakettien määrä, ja lopuksi käyttöliittymä käynnistyy itsestään. Älä sammuta vastaanotinta ennen sitä.\n"
		"Aloitetaanko nyt?",
		"Päivitys käynnistyy itsestään, kun vastaanotin on saanut nykyisen tehtävänsä valmiiksi (tallennus, ajansiirto tai jokin muu tehtävä).",
		"Internet ei toimi tai yhteys on erittäin hidas, joten päivitys pysähtyi, kun paketteja oli asennettu %d / %d. Voit käyttää vastaanotinta. Päivitys jatkuu itsestään, kun käyttöliittymä käynnistyy seuraavan kerran.",
		"Päivitys ei käynnistynyt: sisäisessä muistissa on vapaana %d MB ja tarvitaan %d MB. Käyttöliittymä ei ole muuttunut.\n"
		"Sinulla on kaksi vaihtoehtoa: poista jokin suuri lisäosa ja hae uudelleen, tai asenna koko järjestelmäkuva vastaanottimesi sivulla olevien ohjeiden mukaan. Jos teet ensin Asetusten kopion USB-muistitikulle, uusi järjestelmäkuva palauttaa asetuksesi itse."),
	"fr": (
		"Le récepteur n'a pas assez de mémoire pour cette mise à jour pendant que l'interface fonctionne, elle est donc installée avec l'interface arrêtée.\n"
		"Cela prend environ %d minutes. La télé affiche un autre écran, avec le nombre de paquets installés, et à la fin l'interface redémarre toute seule. N'éteins pas le récepteur avant cela.\n"
		"Commencer maintenant ?",
		"La mise à jour démarre toute seule après que le récepteur a fini ce qu'il fait en ce moment (un enregistrement, le timeshift ou une autre tâche).",
		"Internet ne fonctionne pas ou est très lent, donc la mise à jour s'est arrêtée à %d sur %d paquets. Tu peux utiliser le récepteur. La mise à jour continuera toute seule au prochain démarrage de l'interface.",
		"La mise à jour n'a pas démarré : la mémoire interne a %d Mo libres et il en faut %d Mo. L'interface n'a pas changé.\n"
		"Tu as deux possibilités : supprime un gros plugin et relance la recherche, ou installe l'image complète avec les étapes de la page de ton récepteur. Si tu fais d'abord une Copie des réglages sur une clé USB, la nouvelle image remet tes réglages toute seule."),
	"fy": (
		"De ûntfanger hat net genôch ûnthâld foar dizze fernijing wylst de ynterface draait, dus wurdt er ynstallearre mei de ynterface stoppe.\n"
		"It duurt sa'n %d minuten. De TV toant in oar skerm, mei it oantal ynstallearre pakketten, en oan 'e ein start de ynterface fan sels op 'e nij. Set de ûntfanger oant dan net út.\n"
		"No begjinne?",
		"De fernijing begjint fan sels as de ûntfanger klear is mei wat er no dwaan is (in opname, timeshift of in oare taak).",
		"It ynternet wurket net of is tige stadich, dus de fernijing is stoppe by %d fan %d pakketten. Do kinst de ûntfanger brûke. De fernijing giet fan sels wer troch de oare kear dat de ynterface start.",
		"De fernijing is net begûn: yn it ynterne ûnthâld is %d MB frij en der is %d MB nedich. De ynterface is net feroare.\n"
		"Do kinst ien fan twa dingen dwaan: in grutte plugin fuorthelje en op 'e nij sykje, of it folsleine image ynstallearje mei de stappen op de side fan dyn ûntfanger. Asto earst in Kopy fan de ynstellingen op in USB-stick makkest, set it nije image dyn ynstellingen fan sels werom."),
	"hr": (
		"Prijamnik nema dovoljno memorije za ovo ažuriranje dok je sučelje aktivno, pa će se instalirati uz zaustavljeno sučelje.\n"
		"Trajat će oko %d minuta. TV će prikazati drugi zaslon s brojem instaliranih paketa, a na kraju će se sučelje samo pokrenuti. Ne isključuj prijamnik do tada.\n"
		"Pokrenuti sada?",
		"Ažuriranje će započeti samo nakon što prijamnik završi trenutne zadatke (snimanje, timeshift ili neki drugi posao).",
		"Internet ne radi ili je vrlo spor, pa je ažuriranje zastalo na %d od %d paketa. Možeš koristiti prijamnik. Ažuriranje će se nastaviti samo sljedeći put kada se sučelje pokrene.",
		"Ažuriranje nije započelo: u unutarnjoj memoriji slobodno je %d MB, a potrebno je %d MB. Sučelje se nije promijenilo.\n"
		"Imaš dvije mogućnosti: ukloni neki veliki dodatak i ponovno potraži ažuriranje, ili instaliraj cijeli image prema koracima na stranici svog prijamnika. Ako prije toga napraviš Kopiju postavki na USB memoriji, novi image sam će vratiti tvoje postavke."),
	"hu": (
		"A beltéri egységnek nincs elég memóriája ehhez a frissítéshez, amíg a felület fut, ezért leállított felülettel települ.\n"
		"Körülbelül %d percig tart. A TV egy másik képernyőt mutat, a telepített csomagok számával, és a végén a felület magától elindul. Ne kapcsold ki a beltéri egységet, amíg ez be nem fejeződik.\n"
		"Elindítjuk most?",
		"A frissítés magától elindul, amint a beltéri egység befejezi az éppen folyamatban lévő műveletet (felvétel, timeshift vagy egy másik feladat).",
		"Az internet nem működik vagy nagyon lassú, ezért a frissítés megállt: %d csomag települt, összesen %d van. A beltéri egységet használhatod. A frissítés magától folytatódik, amikor a felület legközelebb elindul.",
		"A frissítés nem indult el: a belső memóriában %d MB szabad hely van, de %d MB kell. A felület nem változott.\n"
		"Két lehetőséged van: távolíts el egy nagy bővítményt, és keress újra, vagy telepítsd a teljes image-et a beltéri egységed oldalán leírt lépésekkel. Ha előbb elkészíted a Beállítások másolatát egy pendrive-ra, az új image magától visszateszi a beállításaidat."),
	"is": (
		"Móttakarinn hefur ekki nægt minni fyrir þessa uppfærslu meðan viðmótið er í gangi, svo hún er sett upp meðan viðmótið er stöðvað.\n"
		"Það tekur um %d mínútur. Sjónvarpið sýnir annan skjá með fjölda uppsettra pakka og í lokin ræsist viðmótið af sjálfu sér. Ekki slökkva á móttakaranum fyrr en þá.\n"
		"Byrja núna?",
		"Uppfærslan byrjar af sjálfsdáðum eftir að móttakarinn klárar það sem hann er að gera núna (upptöku, tímaflutning eða annað verkefni).",
		"Netið virkar ekki eða er mjög hægt, svo uppfærslan stöðvaðist við %d af %d pökkum. Þú getur notað móttakarann. Uppfærslan heldur áfram af sjálfsdáðum næst þegar viðmótið ræsist.",
		"Uppfærslan byrjaði ekki: í innra minninu eru %d MB laus en %d MB þarf. Viðmótið hefur ekki breyst.\n"
		"Þú hefur tvo kosti: fjarlægðu stóra viðbót og leitaðu aftur, eða settu upp alla kerfismyndina með skrefunum á síðu móttakarans þíns. Ef þú gerir fyrst Afrit af stillingum á USB-lykil setur nýja kerfismyndin stillingarnar þínar sjálf inn aftur."),
	"it": (
		"Il ricevitore non ha memoria sufficiente per questo aggiornamento mentre l'interfaccia è in esecuzione, quindi viene installato con l'interfaccia ferma.\n"
		"Richiede circa %d minuti. La TV mostra un'altra schermata, con il numero di pacchetti installati, e alla fine l'interfaccia si avvia da sola. Non spegnere il ricevitore fino ad allora.\n"
		"Avviare ora?",
		"L'aggiornamento si avvia da solo dopo che il ricevitore termina ciò che sta facendo ora (una registrazione, timeshift o un'altra operazione).",
		"Internet non funziona o è molto lento, quindi l'aggiornamento si è fermato a %d di %d pacchetti. Puoi usare il ricevitore. L'aggiornamento continua da solo la prossima volta che l'interfaccia si avvia.",
		"L'aggiornamento non è iniziato: la memoria interna ha %d MB liberi e ne servono %d MB. L'interfaccia non è cambiata.\n"
		"Hai due possibilità: rimuovi un plugin grande e cerca di nuovo, oppure installa l'immagine completa seguendo i passaggi sulla pagina del tuo ricevitore. Se prima fai una Copia delle impostazioni su una chiavetta USB, la nuova immagine ripristina le tue impostazioni da sola."),
	"ka": (
		"მიმღებს არ აქვს საკმარისი მეხსიერება ამ განახლებისთვის ინტერფეისის მუშაობისას, ამიტომ ის ინსტალირდება ინტერფეისის შეჩერებით.\n"
		"ეს დაახლოებით %d წუთს მოითხოვს. ტელევიზორი სხვა ეკრანს აჩვენებს, ინსტალირებული პაკეტების რაოდენობით, და ბოლოს ინტერფეისი თავად გაეშვება. არ გამორთოთ მიმღები მანამდე.\n"
		"დავიწყოთ ახლა?",
		"განახლება ავტომატურად დაიწყება, როდესაც მიმღები დაასრულებს მიმდინარე პროცესს (ჩანაწერს, ტაიმშიფტს ან სხვა დავალებას).",
		"ინტერნეტი არ მუშაობს ან ძალიან ნელაა, ამიტომ განახლება შეჩერდა: დაყენებულია %d პაკეტი, სულ %d. შეგიძლიათ გამოიყენოთ მიმღები. განახლება ავტომატურად გაგრძელდება ინტერფეისის შემდეგ ჩატვირთვისას.",
		"განახლება არ დაიწყო: შიდა მეხსიერებაში თავისუფალია %d MB, საჭიროა %d MB. ინტერფეისი არ შეცვლილა.\n"
		"ორი გზა გაქვთ: წაშალეთ დიდი პლაგინი და ხელახლა მოძებნეთ, ან დააინსტალირეთ სრული იმიჯი თქვენი მიმღების გვერდზე მოცემული ნაბიჯებით. თუ წინასწარ გააკეთებთ პარამეტრების ასლს USB მეხსიერებაზე, ახალი იმიჯი თქვენს პარამეტრებს ავტომატურად დააბრუნებს."),
	"lt": (
		"Imtuvui nepakanka atminties šiam atnaujinimui, kol veikia sąsaja, todėl jis diegiamas sustabdžius sąsają.\n"
		"Tai užtruks apie %d min. Televizoriuje matysi kitą ekraną su įdiegtų paketų skaičiumi, o pabaigoje sąsaja pasileis pati. Iki tol neišjunk imtuvo.\n"
		"Pradėti dabar?",
		"Atnaujinimas pats prasidės, kai imtuvas baigs tai, ką dabar daro (įrašymą, laiko poslinkį ar kitą užduotį).",
		"Internetas neveikia arba yra labai lėtas, todėl atnaujinimas sustojo: įdiegta %d iš %d paketų. Gali naudotis imtuvu. Atnaujinimas tęsis pats, kai sąsaja bus paleista kitą kartą.",
		"Atnaujinimas neprasidėjo: vidinėje atmintyje laisva %d MB, o reikia %d MB. Sąsaja nepasikeitė.\n"
		"Turi dvi galimybes: pašalink didelį įskiepį ir ieškok iš naujo arba įdiek visą atvaizdą pagal veiksmus savo imtuvo puslapyje. Jei pirma padarysi Nustatymų kopiją USB atmintuke, naujas atvaizdas pats grąžins tavo nustatymus."),
	"lv": (
		"Uztvērējam nepietiek atmiņas šim atjauninājumam, kamēr darbojas saskarne, tāpēc to instalē ar apturētu saskarni.\n"
		"Tas aizņem aptuveni %d minūtes. Televizorā būs redzams cits ekrāns ar instalēto pakotņu skaitu, un beigās saskarne palaidīsies pati. Līdz tam neizslēdz uztvērēju.\n"
		"Vai sākt tagad?",
		"Atjauninājums pats sāksies, kad uztvērējs pabeigs to, ko tas dara tagad (ierakstu, laika nobīdi vai citu darbu).",
		"Internets nedarbojas vai ir ļoti lēns, tāpēc atjaunināšana apstājās pie %d no %d pakotnēm. Vari lietot uztvērēju. Atjaunināšana pati turpināsies, kad saskarne nākamreiz palaidīsies.",
		"Atjaunināšana nesākās: iekšējā atmiņā brīvi ir %d MB, bet vajag %d MB. Saskarne nav mainījusies.\n"
		"Tev ir divas iespējas: noņem kādu lielu spraudni un meklē vēlreiz vai instalē pilno sistēmas attēlu pēc norādēm sava uztvērēja lapā. Ja vispirms izveidosi Iestatījumu kopiju USB zibatmiņā, jaunais sistēmas attēls pats atjaunos tavus iestatījumus."),
	"nl": (
		"De ontvanger heeft niet genoeg geheugen voor deze update terwijl de interface actief is, dus wordt deze geïnstalleerd met de interface gestopt.\n"
		"Het duurt ongeveer %d minuten. De TV toont een ander scherm met het aantal geïnstalleerde pakketten, en aan het einde start de interface vanzelf opnieuw. Zet de ontvanger niet uit totdat dat gebeurt.\n"
		"Nu starten?",
		"De update start vanzelf nadat de ontvanger klaar is met wat hij nu doet (een opname, timeshift of een andere taak).",
		"Het internet werkt niet of is erg traag, dus de update stopte bij %d van de %d pakketten. Je kunt de ontvanger gebruiken. De update gaat vanzelf verder de volgende keer dat de interface start.",
		"De update is niet gestart: het interne geheugen heeft %d MB vrij en er is %d MB nodig. De interface is niet gewijzigd.\n"
		"Je hebt twee mogelijkheden: verwijder een grote plugin en zoek opnieuw, of installeer het volledige image met de stappen op de pagina van je ontvanger. Als je eerst een Kopie van de instellingen op een USB-stick maakt, zet het nieuwe image je instellingen vanzelf terug."),
	"no": (
		"Mottakeren har ikke nok minne til denne oppdateringen mens grensesnittet kjører, så den installeres med grensesnittet stoppet.\n"
		"Det tar ca. %d minutter. TV-en viser et annet skjermbilde, med antall installerte pakker, og til slutt starter grensesnittet av seg selv. Ikke slå av mottakeren før da.\n"
		"Start nå?",
		"Oppdateringen starter av seg selv etter at mottakeren er ferdig med det den gjør nå (et opptak, timeshift eller en annen jobb).",
		"Internettforbindelsen fungerer ikke eller er veldig treg, så oppdateringen stoppet på %d av %d pakker. Du kan bruke mottakeren. Oppdateringen fortsetter av seg selv neste gang grensesnittet starter.",
		"Oppdateringen startet ikke: det interne minnet har %d MB ledig, og det trengs %d MB. Grensesnittet er ikke endret.\n"
		"Du har to muligheter: fjern en stor utvidelse og søk igjen, eller installer hele imaget med trinnene på siden til mottakeren din. Hvis du først lager en Innstillingskopi på en minnepinne, legger det nye imaget innstillingene dine tilbake av seg selv."),
	"pl": (
		"Odbiornik nie ma wystarczającej ilości pamięci na tę aktualizację podczas pracy interfejsu, dlatego instaluje się ona z zatrzymanym interfejsem.\n"
		"Trwa to około %d minut. Na telewizorze pojawi się inny ekran z liczbą zainstalowanych pakietów, a na końcu interfejs uruchomi się sam. Nie wyłączaj odbiornika do tego momentu.\n"
		"Rozpocząć teraz?",
		"Aktualizacja rozpocznie się sama, gdy odbiornik skończy to, co robi teraz (nagrywanie, timeshift lub inne zadanie).",
		"Internet nie działa lub działa bardzo wolno, dlatego aktualizacja zatrzymała się na %d z %d pakietów. Możesz korzystać z odbiornika. Aktualizacja dokończy się sama przy następnym uruchomieniu interfejsu.",
		"Aktualizacja się nie rozpoczęła: w pamięci wewnętrznej jest wolne %d MB, a potrzeba %d MB. Interfejs się nie zmienił.\n"
		"Masz dwie możliwości: usuń dużą wtyczkę i wyszukaj ponownie albo zainstaluj cały image według kroków na stronie swojego odbiornika. Jeśli najpierw zrobisz Kopię ustawień na pendrivie, nowy image sam przywróci twoje ustawienia."),
	"pt": (
		"O recetor não tem memória suficiente para esta atualização enquanto a interface está a correr, por isso é instalada com a interface parada.\n"
		"Demora cerca de %d minutos. A TV mostra outro ecrã, com o número de pacotes instalados, e no fim a interface arranca sozinha. Não desligues o recetor até lá.\n"
		"Começar agora?",
		"A atualização começa sozinha depois de o recetor terminar o que está a fazer agora (uma gravação, timeshift ou outra tarefa).",
		"A internet não funciona ou está muito lenta, por isso a atualização parou em %d de %d pacotes. Podes usar o recetor. A atualização continua sozinha da próxima vez que a interface arrancar.",
		"A atualização não começou: a memória interna tem %d MB livres e são precisos %d MB. A interface não mudou.\n"
		"Tens duas opções: remove um plugin grande e procura outra vez, ou instala a imagem completa com os passos da página do teu recetor. Se fizeres primeiro uma Cópia das definições numa pen USB, a nova imagem repõe as tuas definições sozinha."),
	"ru": (
		"У ресивера недостаточно памяти для этого обновления, пока работает интерфейс, поэтому оно устанавливается с остановленным интерфейсом.\n"
		"Это займёт около %d минут. На телевизоре появится другой экран с количеством установленных пакетов, а в конце интерфейс запустится сам. Не выключай ресивер до этого момента.\n"
		"Начать сейчас?",
		"Обновление начнётся само, когда ресивер закончит то, что делает сейчас (запись, таймшифт или другую задачу).",
		"Интернет не работает или очень медленный, поэтому обновление остановилось на %d из %d пакетов. Ресивером можно пользоваться. Обновление продолжится само при следующем запуске интерфейса.",
		"Обновление не запустилось: во внутренней памяти свободно %d МБ, а нужно %d МБ. Интерфейс не изменился.\n"
		"Есть два пути: удали большой плагин и поищи снова или установи полный имидж по шагам на странице твоего ресивера. Если сначала сделаешь Копию настроек на флешке, новый имидж сам вернёт твои настройки."),
	"sk": (
		"Prijímač nemá dosť pamäte na túto aktualizáciu, kým beží rozhranie, preto sa inštaluje so zastaveným rozhraním.\n"
		"Trvá to asi %d minút. Na televízore sa zobrazí iná obrazovka s počtom nainštalovaných balíčkov a na konci sa rozhranie spustí samo. Dovtedy prijímač nevypínaj.\n"
		"Spustiť teraz?",
		"Aktualizácia sa spustí sama, keď prijímač dokončí to, čo teraz robí (nahrávanie, timeshift alebo inú úlohu).",
		"Internet nefunguje alebo je veľmi pomalý, preto sa aktualizácia zastavila na %d z %d balíčkov. Prijímač môžeš používať. Aktualizácia bude pokračovať sama pri ďalšom spustení rozhrania.",
		"Aktualizácia sa nespustila: vo vnútornej pamäti je voľných %d MB a treba %d MB. Rozhranie sa nezmenilo.\n"
		"Máš dve možnosti: odstráň veľký plugin a hľadaj znova, alebo nainštaluj celý image podľa krokov na stránke svojho prijímača. Ak si predtým urobíš Kópiu nastavení na USB kľúč, nový image ti nastavenia sám vráti."),
	"sl": (
		"Sprejemnik nima dovolj pomnilnika za to posodobitev, medtem ko vmesnik teče, zato se namesti z ustavljenim vmesnikom.\n"
		"To traja približno %d minut. Na televizorju se prikaže drug zaslon s številom nameščenih paketov, na koncu pa se vmesnik zažene sam. Do takrat ne izklapljaj sprejemnika.\n"
		"Začnem zdaj?",
		"Posodobitev se sama začne, ko sprejemnik konča s tem, kar dela zdaj (snemanje, timeshift ali drugo nalogo).",
		"Internet ne deluje ali je zelo počasen, zato se je posodobitev ustavila pri %d od %d paketov. Sprejemnik lahko uporabljaš. Posodobitev se bo ob naslednjem zagonu vmesnika nadaljevala sama.",
		"Posodobitev se ni začela: v notranjem pomnilniku je prostih %d MB, potrebnih pa je %d MB. Vmesnik se ni spremenil.\n"
		"Imaš dve možnosti: odstrani kakšen velik vtičnik in išči znova ali namesti celotno sliko sistema po korakih na strani svojega sprejemnika. Če prej narediš Kopijo nastavitev na ključku USB, bo nova slika sistema sama vrnila tvoje nastavitve."),
	"sq": (
		"Marrësi nuk ka memorie të mjaftueshme për këtë përditësim ndërsa ndërfaqja është në punë, prandaj instalohet me ndërfaqen të ndalur.\n"
		"Zgjat rreth %d minuta. Në TV shfaqet një ekran tjetër me numrin e paketave të instaluara dhe në fund ndërfaqja niset vetë. Mos e fik marrësin deri atëherë.\n"
		"Të filloj tani?",
		"Përditësimi nis vetvetiu pasi marrësi të përfundojë atë që po bën tani (një regjistrim, timeshift ose një punë tjetër).",
		"Interneti nuk funksionon ose është shumë i ngadaltë, prandaj përditësimi u ndal në %d nga %d paketa. Mund ta përdorësh marrësin. Përditësimi vazhdon vetë herën tjetër që niset ndërfaqja.",
		"Përditësimi nuk filloi: memoria e brendshme ka %d MB të lira dhe duhen %d MB. Ndërfaqja nuk ka ndryshuar.\n"
		"Ke dy mundësi: hiq një shtojcë të madhe dhe kërko përsëri, ose instalo imazhin e plotë me hapat në faqen e marrësit tënd. Nëse bën më parë Kopjen e cilësimeve në një USB, imazhi i ri i kthen vetë cilësimet e tua."),
	"sr": (
		"Risiver nema dovoljno memorije za ovo ažuriranje dok je interfejs pokrenut, zato se instalira sa zaustavljenim interfejsom.\n"
		"Traje oko %d minuta. TV prikazuje drugi ekran, sa brojem instaliranih paketa, a na kraju interfejs se sam pokreće. Ne isključuj risiver do tada.\n"
		"Počinjemo sad?",
		"Ažuriranje se automatski pokreće kada risiver završi sa onim što trenutno radi (snimanje, timeshift ili neki drugi posao).",
		"Internet ne radi ili je veoma spor, zato se ažuriranje zaustavilo na %d od %d paketa. Možeš da koristiš risiver. Ažuriranje se samo nastavlja kada se interfejs sledeći put pokrene.",
		"Ažuriranje se nije pokrenulo: u unutrašnjoj memoriji slobodno je %d MB, a potrebno je %d MB. Interfejs se nije promenio.\n"
		"Imaš dve mogućnosti: ukloni neki veliki dodatak i potraži ponovo, ili instaliraj ceo image prema koracima na stranici svog risivera. Ako pre toga napraviš Kopiju podešavanja na USB flešu, novi image će sam vratiti tvoja podešavanja."),
	"sv": (
		"Mottagaren har inte tillräckligt med minne för den här uppdateringen medan gränssnittet körs, så den installeras med gränssnittet stoppat.\n"
		"Det tar ungefär %d minuter. TV:n visar en annan skärm, med antalet installerade paket, och till slut startar gränssnittet av sig själv. Stäng inte av mottagaren förrän då.\n"
		"Starta nu?",
		"Uppdateringen startar av sig själv när mottagaren har klart det den gör just nu (en inspelning, timeshift eller ett annat jobb).",
		"Internet fungerar inte eller är mycket långsamt, så uppdateringen stannade vid %d av %d paket. Du kan använda mottagaren. Uppdateringen fortsätter av sig själv nästa gång gränssnittet startar.",
		"Uppdateringen startade inte: det interna minnet har %d MB ledigt och %d MB behövs. Gränssnittet har inte ändrats.\n"
		"Du har två möjligheter: ta bort ett stort tillägg och sök igen, eller installera hela imagen med stegen på sidan för din mottagare. Om du först gör en Kopia av inställningarna på ett USB-minne lägger den nya imagen själv tillbaka dina inställningar."),
	"tr": (
		"Arayüz çalışırken alıcının bu güncelleme için yeterli belleği yok, bu yüzden güncelleme arayüz durdurularak kurulur.\n"
		"Yaklaşık %d dakika sürer. TV'de kurulan paket sayısını gösteren başka bir ekran görünür ve sonunda arayüz kendiliğinden başlar. O zamana kadar alıcıyı kapatma.\n"
		"Şimdi başlatılsın mı?",
		"Alıcı şu an ne yapıyorsa bitsin (kayıt, timeshift veya başka bir iş), güncelleme sonra kendiliğinden başlar.",
		"İnternet çalışmıyor veya çok yavaş, bu yüzden güncelleme %d / %d pakette durdu. Alıcıyı kullanabilirsin. Güncelleme, arayüz bir sonraki açılışında kendiliğinden devam eder.",
		"Güncelleme başlamadı: dahili bellekte %d MB boş yer var, %d MB gerekiyor. Arayüz değişmedi.\n"
		"İki yolun var: büyük bir eklentiyi kaldırıp yeniden ara ya da alıcının sayfasındaki adımlarla imajın tamamını kur. Önce bir USB belleğe Ayarların kopyasını alırsan yeni imaj ayarlarını kendisi geri koyar."),
	"uk": (
		"У ресивера недостатньо пам'яті для цього оновлення, поки працює інтерфейс, тому воно встановлюється при зупиненому інтерфейсі.\n"
		"Це займе близько %d хвилин. На телевізорі з'явиться інший екран із кількістю встановлених пакетів, а в кінці інтерфейс запуститься сам. Не вимикай ресивер до цього моменту.\n"
		"Почати зараз?",
		"Оновлення почнеться самостійно, коли ресивер завершить те, що зараз робить (запис, таймшифт або інше завдання).",
		"Інтернет не працює або дуже повільний, тому оновлення зупинилося на %d з %d пакетів. Ресивером можна користуватися. Оновлення продовжиться самостійно при наступному запуску інтерфейсу.",
		"Оновлення не розпочалося: у внутрішній пам'яті вільно %d MB, а потрібно %d MB. Інтерфейс не змінився.\n"
		"Є два шляхи: видали великий плагін і пошукай знову або встанови повний імідж за кроками на сторінці твого ресивера. Якщо спочатку зробиш Копію налаштувань на флешці, новий імідж сам поверне твої налаштування."),
	"uz": (
		"Interfeys ishlayotganda resiverda bu yangilanish uchun yetarli xotira yo‘q, shuning uchun u interfeys to‘xtatilganda o‘rnatiladi.\n"
		"Bu taxminan %d daqiqa vaqt oladi. TV ekranida o‘rnatilgan paketlar soni ko‘rsatiladigan boshqa ekran paydo bo‘ladi va oxirida interfeys o‘zi ishga tushadi. Shunga qadar resiverni o‘chirmang.\n"
		"Hozir boshlaymizmi?",
		"Yangilanish resiver hozir bajarayotgan ishni (yozib olish, timeshift yoki boshqa vazifa) tugatgach, o‘zi boshlanadi.",
		"Internet ishlamayapti yoki juda sekin, shuning uchun yangilanish %d/%d paketda to‘xtadi. Resiverni ishlatishingiz mumkin. Keyingi marta interfeys ishga tushganda yangilanish o‘zi davom etadi.",
		"Yangilanish boshlanmadi: ichki xotirada %d MB bo‘sh joy bor, %d MB kerak. Interfeys o‘zgarmadi.\n"
		"Ikki yo‘l bor: katta plaginni olib tashlab, qaytadan qidiring yoki resiveringiz sahifasidagi bosqichlar bo‘yicha to‘liq proshivkani o‘rnating. Agar avval USB fleshkada Sozlamalar nusxasini yaratsangiz, yangi proshivka sozlamalaringizni o‘zi qaytaradi."),
	"zh": (
		"接收机在界面运行时内存不足，无法进行此更新，因此将在界面停止的情况下安装。\n"
		"大约需要 %d 分钟。电视将显示另一个画面，显示已安装的软件包数量，最后界面会自动启动。在此之前请勿关闭接收机。\n"
		"现在开始？",
		"接收机完成当前任务（录制、时移或其他作业）后，更新将自动开始。",
		"网络不通或速度过慢，更新已停止：已安装 %d 个软件包，共 %d 个。您仍可使用接收机。下次界面启动时，更新将自动继续。",
		"更新未能开始：内部存储剩余 %d MB，需要 %d MB。界面没有变化。\n"
		"有两种办法：卸载一个较大的插件后重新搜索，或按您接收机页面上的步骤安装完整镜像。如果您先在 USB 闪存盘上创建“设置副本”，新镜像会自动恢复您的设置。"),
}


def limba():
	try:
		from Components.Language import language
		return language.getLanguage()[:2].lower()
	except Exception:
		return "en"


def text(care, *numere):
	"""care: 0 to 3 as above; in the language of the receiver, otherwise English"""
	return TEXTE.get(limba(), TEXTE["en"])[care] % numere if numere else TEXTE.get(limba(), TEXTE["en"])[care]
