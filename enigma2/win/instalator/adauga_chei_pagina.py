# WIN1112H: adauga in texte.json cheile paginii unice a expertului (dosar, limba, optiuni, buton de licenta, buton de instalare).
# Folosire: py -3.12 adauga_chei_pagina.py   (apoi fa_limbi.py)
import json, os
aici = os.path.dirname(os.path.abspath(__file__))
# ordine: pgSub, lblDir, btnBrowse, lblLang, btnLic, btnAccept, noteAccept, btnClose
N = {
 "en": ["Choose where to install, then click the button below. That is all.", "Installation folder", "Browse...", "Program language", "Terms and conditions / Licence", "Accept the licence and install", "By clicking the install button you accept the licence (GNU GPL v2) and the terms.", "Close"],
 "ro": ["Alege unde se instalează, apoi dă clic pe butonul de mai jos. Atât.", "Dosarul de instalare", "Alege...", "Limba programului", "Termeni și condiții / Licență", "Accept licența și instalez", "Dând clic pe butonul de instalare accepți licența (GNU GPL v2) și termenii.", "Închide"],
 "de": ["Wähle den Installationsort und klicke dann auf die Schaltfläche unten. Mehr ist nicht nötig.", "Installationsordner", "Durchsuchen...", "Sprache des Programms", "Nutzungsbedingungen / Lizenz", "Lizenz akzeptieren und installieren", "Mit einem Klick auf die Installationsschaltfläche akzeptierst du die Lizenz (GNU GPL v2) und die Bedingungen.", "Schließen"],
 "fr": ["Choisissez l'emplacement d'installation, puis cliquez sur le bouton ci-dessous. C'est tout.", "Dossier d'installation", "Parcourir...", "Langue du programme", "Conditions d'utilisation / Licence", "Accepter la licence et installer", "En cliquant sur le bouton d'installation, vous acceptez la licence (GNU GPL v2) et les conditions.", "Fermer"],
 "it": ["Scegli dove installare, poi fai clic sul pulsante qui sotto. Tutto qui.", "Cartella di installazione", "Sfoglia...", "Lingua del programma", "Termini e condizioni / Licenza", "Accetto la licenza e installo", "Facendo clic sul pulsante di installazione accetti la licenza (GNU GPL v2) e i termini.", "Chiudi"],
 "es": ["Elige dónde instalar y haz clic en el botón de abajo. Nada más.", "Carpeta de instalación", "Examinar...", "Idioma del programa", "Términos y condiciones / Licencia", "Acepto la licencia e instalo", "Al hacer clic en el botón de instalación aceptas la licencia (GNU GPL v2) y los términos.", "Cerrar"],
 "pt": ["Escolha onde instalar e clique no botão abaixo. Só isso.", "Pasta de instalação", "Procurar...", "Idioma do programa", "Termos e condições / Licença", "Aceito a licença e instalo", "Ao clicar no botão de instalação aceita a licença (GNU GPL v2) e os termos.", "Fechar"],
 "nl": ["Kies waar je wilt installeren en klik op de knop hieronder. Meer is niet nodig.", "Installatiemap", "Bladeren...", "Taal van het programma", "Voorwaarden / Licentie", "Licentie accepteren en installeren", "Door op de installatieknop te klikken accepteer je de licentie (GNU GPL v2) en de voorwaarden.", "Sluiten"],
 "pl": ["Wybierz miejsce instalacji i kliknij przycisk poniżej. To wszystko.", "Folder instalacji", "Przeglądaj...", "Język programu", "Warunki i postanowienia / Licencja", "Akceptuję licencję i instaluję", "Klikając przycisk instalacji, akceptujesz licencję (GNU GPL v2) i warunki.", "Zamknij"],
 "cs": ["Vyberte, kam instalovat, a klikněte na tlačítko níže. To je vše.", "Složka instalace", "Procházet...", "Jazyk programu", "Podmínky / Licence", "Přijímám licenci a instaluji", "Kliknutím na tlačítko instalace přijímáte licenci (GNU GPL v2) a podmínky.", "Zavřít"],
 "sk": ["Vyberte, kam inštalovať, a kliknite na tlačidlo nižšie. To je všetko.", "Priečinok inštalácie", "Prehľadávať...", "Jazyk programu", "Podmienky / Licencia", "Prijímam licenciu a inštalujem", "Kliknutím na tlačidlo inštalácie prijímate licenciu (GNU GPL v2) a podmienky.", "Zavrieť"],
 "hu": ["Válaszd ki a telepítés helyét, majd kattints az alábbi gombra. Ennyi az egész.", "Telepítési mappa", "Tallózás...", "A program nyelve", "Feltételek / Licenc", "Elfogadom a licencet és telepítek", "A telepítés gombra kattintva elfogadod a licencet (GNU GPL v2) és a feltételeket.", "Bezárás"],
 "ru": ["Выберите папку установки и нажмите кнопку ниже. Это всё.", "Папка установки", "Обзор...", "Язык программы", "Условия и лицензия", "Принимаю лицензию и устанавливаю", "Нажимая кнопку установки, вы принимаете лицензию (GNU GPL v2) и условия.", "Закрыть"],
 "uk": ["Виберіть папку встановлення й натисніть кнопку нижче. Це все.", "Папка встановлення", "Огляд...", "Мова програми", "Умови та ліцензія", "Приймаю ліцензію і встановлюю", "Натискаючи кнопку встановлення, ви приймаєте ліцензію (GNU GPL v2) та умови.", "Закрити"],
 "tr": ["Kurulum yerini seçin, sonra aşağıdaki düğmeye tıklayın. Hepsi bu.", "Kurulum klasörü", "Gözat...", "Program dili", "Şartlar ve koşullar / Lisans", "Lisansı kabul ediyorum ve kuruyorum", "Kur düğmesine tıklayarak lisansı (GNU GPL v2) ve şartları kabul etmiş olursunuz.", "Kapat"],
 "bg": ["Изберете къде да се инсталира и щракнете върху бутона по-долу. Това е всичко.", "Папка за инсталиране", "Преглед...", "Език на програмата", "Условия / Лиценз", "Приемам лиценза и инсталирам", "Като щракнете върху бутона за инсталиране, приемате лиценза (GNU GPL v2) и условията.", "Затвори"],
 "el": ["Επιλέξτε πού θα γίνει η εγκατάσταση και κάντε κλικ στο κουμπί παρακάτω. Αυτό είναι όλο.", "Φάκελος εγκατάστασης", "Αναζήτηση...", "Γλώσσα του προγράμματος", "Όροι και προϋποθέσεις / Άδεια χρήσης", "Αποδέχομαι την άδεια και εγκαθιστώ", "Κάνοντας κλικ στο κουμπί εγκατάστασης αποδέχεστε την άδεια (GNU GPL v2) και τους όρους.", "Κλείσιμο"],
 "hr": ["Odaberite gdje instalirati i kliknite gumb ispod. To je sve.", "Mapa za instalaciju", "Pregledaj...", "Jezik programa", "Uvjeti i odredbe / Licenca", "Prihvaćam licencu i instaliram", "Klikom na gumb za instalaciju prihvaćate licencu (GNU GPL v2) i uvjete.", "Zatvori"],
 "sr": ["Izaberite gde da se instalira i kliknite na dugme ispod. To je sve.", "Fascikla za instalaciju", "Pregledaj...", "Jezik programa", "Uslovi i odredbe / Licenca", "Prihvatam licencu i instaliram", "Klikom na dugme za instalaciju prihvatate licencu (GNU GPL v2) i uslove.", "Zatvori"],
 "ar": ["اختر مكان التثبيت ثم انقر على الزر أدناه. هذا كل شيء.", "مجلد التثبيت", "استعراض...", "لغة البرنامج", "الشروط والأحكام / الترخيص", "أقبل الترخيص وأثبّت", "بالنقر على زر التثبيت فإنك توافق على الترخيص (GNU GPL v2) والشروط.", "إغلاق"],
}
K = ["pgSub", "lblDir", "btnBrowse", "lblLang", "btnLic", "btnAccept", "noteAccept", "btnClose"]
p = os.path.join(aici, "texte.json")
t = json.load(open(p, encoding="utf8"))
for lim, v in N.items():
    assert len(v) == len(K), lim
    for k, x in zip(K, v):
        t[lim][k] = x
    t[lim]["pgTitle"] = {"ro": "Instalare HD Satelit Windows", "en": "Install HD Satelit Windows"}.get(lim, "HD Satelit Windows")
json.dump(t, open(p, "w", encoding="utf8"), ensure_ascii=False, indent=1)
print("ok", len(N), "limbi")
