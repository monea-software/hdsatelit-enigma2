; HD Satelit Windows: scriptul instalatorului (Inno Setup 6), scris de noi, 11.12.2026 (WIN1112F).
; Compilare: ISCC.exe /DVersiune=0.8.1 /DSursa=<dosarul dist> /DIesire=<dosar> hdsatelit.iss   (inainte: py -3.12 fa_limbi.py <Inno> limbi.iss; py -3.12 fa_poze.py <imagine> poze)
; Instalatorul: un singur .exe pentru Windows 10 si 11 pe 64 de biti (si pe ARM prin emularea x64), fara cerere de administrator (implicit pentru utilizatorul curent).
; Windows 7, 8 si 8.1 nu sunt acceptate: mesajul trimite la HD Satelit OS (imaginea de pe stick).
#ifndef Versiune
  #define Versiune "0.8.1"
#endif
#ifndef Sursa
  #define Sursa "dist"
#endif
#ifndef Iesire
  #define Iesire "."
#endif

#ifdef Proba
  #define Scurtatura "HD Satelit Windows " + Proba
#else
  #define Scurtatura "HD Satelit Windows"
#endif

[Setup]
#ifdef Proba
; a test build (ISCC /DProba=name): its own key and shortcuts, so the program installed on the computer of the tests stays as it is
AppId=HDSatelitWindows-{#Proba}
#else
AppId={{7A3C5E19-52B4-4C8D-9F01-3E6B2D4A8C77}
#endif
AppName=HD Satelit Windows
AppVersion={#Versiune}
AppPublisher=Monea Software / HD Satelit
AppPublisherURL=https://hdsatelit.com
AppSupportURL=https://hdsatelit.com
DefaultDirName={autopf}\HD Satelit Windows
DefaultGroupName={#Scurtatura}
OutputDir={#Iesire}
OutputBaseFilename=HDSatelit-{#Versiune}-Windows-x64
#ifdef Rapid
Compression=none
#else
Compression=lzma2/max
#endif
; WIN1112H: fara compresie solida (cu ea, fisierele din grupele [Files] se instalau in alta ordine decat cea stocata: ~6 s de CPU pe fisier, ore intregi)
SolidCompression=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; fara UAC: implicit instalare pentru utilizatorul curent ({localappdata}\Programs); pentru toti: /ALLUSERS in linia de comanda (valoarea dialog agata instalarea tacuta)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
; Restart Manager (CloseApplications) cerceta toate cele ~4500 de fisiere si agata pornirea: oprit
; WIN3012A: the program that runs is closed by us, before the first file (PrepareToInstall, HDSatelit.exe --inchide): over an open program every library gave its own box "DeleteFile, code 5"
CloseApplications=no
RestartApplications=no
UninstallDisplayName=HD Satelit Windows
UninstallDisplayIcon={app}\HDSatelit.exe
WizardStyle=modern
WizardImageFile=poze\mare-100.bmp,poze\mare-150.bmp,poze\mare-200.bmp
WizardSmallImageFile=poze\mica-100.bmp,poze\mica-150.bmp,poze\mica-200.bmp
SetupIconFile=poze\hdsatelit.ico
; WIN1112H: un singur ecran (pagina din [Code]): dosar, limba programului, optiuni, buton de licenta si butonul unic de instalare; fara pagina de bun venit, licenta, dosar, pregatire
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
UsePreviousLanguage=no
DisableDirPage=yes
DisableWelcomePage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes

#include "limbi.iss"

[Files]
; grupele sunt separate ca sa arate pe bara de progres ce se instaleaza (procedurile Pas* de mai jos); fiecare fisier in exact o grupa
Source: "{#Sursa}\HDSatelit.exe"; DestDir: "{app}"; Flags: ignoreversion; BeforeInstall: PasApp
; HSE1312A: HD Satelit Editor (liste de canale), un singur .exe pus de impacheteaza.sh; lipseste = instalatorul iese fara el
#if FileExists(AddBackslash(Sursa) + "HDSatelitEditor.exe")
Source: "{#Sursa}\HDSatelitEditor.exe"; DestDir: "{app}"; Flags: ignoreversion; BeforeInstall: PasApp
#endif
Source: "{#Sursa}\versiuni\{#Versiune}\bin\enigma2.exe"; DestDir: "{app}\versiuni\{#Versiune}\bin"; Flags: ignoreversion; BeforeInstall: PasApp
Source: "{#Sursa}\versiuni\{#Versiune}\bin\*"; Excludes: "enigma2.exe"; DestDir: "{app}\versiuni\{#Versiune}\bin"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasCodecs
Source: "{#Sursa}\versiuni\{#Versiune}\lib\*"; DestDir: "{app}\versiuni\{#Versiune}\lib"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasCodecs
Source: "{#Sursa}\versiuni\{#Versiune}\python\*"; DestDir: "{app}\versiuni\{#Versiune}\python"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasPython
Source: "{#Sursa}\versiuni\{#Versiune}\usr\lib\enigma2\python\Plugins\*"; DestDir: "{app}\versiuni\{#Versiune}\usr\lib\enigma2\python\Plugins"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasPlug
Source: "{#Sursa}\versiuni\{#Versiune}\usr\*"; Excludes: "lib\enigma2\python\Plugins\*"; DestDir: "{app}\versiuni\{#Versiune}\usr"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasUi
Source: "{#Sursa}\versiuni\{#Versiune}\tuner\*"; DestDir: "{app}\versiuni\{#Versiune}\tuner"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasTuner
Source: "{#Sursa}\versiuni\{#Versiune}\licente\*"; DestDir: "{app}\versiuni\{#Versiune}\licente"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasLic
Source: "{#Sursa}\versiuni\{#Versiune}\libexec\*"; DestDir: "{app}\versiuni\{#Versiune}\libexec"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PasLic
; radacina: setarile, listele de canale, pluginurile si inregistrarile omului; la actualizare nu se suprascrie nimic
Source: "{#Sursa}\radacina\*"; Excludes: "usr,usr\*,tmp\*,home\root\logs\*,etc\localtime,etc\hds-instalare.id,etc\fake-hwclock.data,etc\hds-ora-sigura.data,etc\enigma2\settings,etc\enigma2\hds-*,etc\enigma2\profile"; DestDir: "{app}\radacina"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs; BeforeInstall: PasLic
Source: "{#Sursa}\versiuni\curent.txt"; DestDir: "{app}\versiuni"; Flags: ignoreversion; BeforeInstall: PasLic
; setarile de pornire curate (fara jetonul panoului web si fara urmele unei rulari): se pun numai daca omul nu are deja setari
Source: "settings-sablon"; DestDir: "{app}\radacina\etc\enigma2"; DestName: "settings"; Flags: onlyifdoesntexist
Source: "reguli-firewall.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "descoperire-firewall.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Sursa}\THIRD-PARTY.txt"; DestDir: "{app}"; Flags: ignoreversion
; textul licentei GPLv2 (copie a LICENSE.GPLv2, nume unic: ExtractTemporaryFile cauta dupa numele sursei): se deschide numai cand omul apasa butonul de licenta
Source: "poze\hds-licenta-gpl2.txt"; Flags: dontcopy
; bannerele de pe pagina de progres, cate unul pe limba si pe DPI (banner-<limba>-<100|150|200>.bmp): numai in instalator
Source: "poze\banner-*.bmp"; Flags: dontcopy

[InstallDelete]
; Modul de depanare exclus deja din pachet; o actualizare peste 0.8.1 il poate lasa fara dependente.
; Numai fisierul distribuit anterior, niciun plugin sau reglaj al utilizatorului.
Type: files; Name: "{app}\versiuni\{#Versiune}\lib\gstreamer-1.0\libgstcodec2json.dll"

[Dirs]
Name: "{app}\radacina"
Name: "{app}\versiuni"

[Icons]
Name: "{group}\{#Scurtatura}"; Filename: "{app}\HDSatelit.exe"
#if FileExists(AddBackslash(Sursa) + "HDSatelitEditor.exe")
Name: "{group}\HD Satelit Editor"; Filename: "{app}\HDSatelitEditor.exe"
#endif
Name: "{group}\{cm:UninstallProgram,HD Satelit Windows}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Scurtatura}"; Filename: "{app}\HDSatelit.exe"; Check: BifaIconita

[Run]
; FWL1312A: fara cererea de administrator la instalare (regula mDNS a cautarii aparatelor o pune reguli-firewall.cmd, la bifa de mai jos
; sau la Setari > Retea > Acces din retea la program = Da; raspunsurile unicast la intrebarea mDNS trec si fara ea).
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command ""Start-Process -FilePath '{app}\reguli-firewall.cmd' -ArgumentList '{#Versiune}' -Verb RunAs -WindowStyle Hidden -Wait"""; Flags: runhidden waituntilterminated; Check: BifaFirewall
Filename: "{app}\HDSatelit.exe"; Description: "{cm:LaunchProgram,HD Satelit Windows}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (mDNS)"""; Flags: runhidden; RunOnceId: "fw-mdns"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (lansator)"""; Flags: runhidden; RunOnceId: "fw3"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (tunere)"""; Flags: runhidden; RunOnceId: "fw4"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows"""; Flags: runhidden; RunOnceId: "fw1"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (iesire)"""; Flags: runhidden; RunOnceId: "fw2"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (oscam)"""; Flags: runhidden; RunOnceId: "fw-oscam"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (oscam-emu)"""; Flags: runhidden; RunOnceId: "fw-oscam-emu"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (oscam-retuned)"""; Flags: runhidden; RunOnceId: "fw-oscam-retuned"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (oscam-smod)"""; Flags: runhidden; RunOnceId: "fw-oscam-smod"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""HD Satelit Windows (ncam)"""; Flags: runhidden; RunOnceId: "fw-ncam"

[UninstallDelete]
; the versions brought by the update from the menu, and the launcher it replaced (WIN3012A): until 0.8.2.1 they stayed on the disk
Type: filesandordirs; Name: "{app}\versiuni"
Type: files; Name: "{app}\HDSatelit.exe.vechi"
; dezinstalarea sterge si radacina (datele omului); la actualizare radacina ramane neatinsa
Type: filesandordirs; Name: "{app}\radacina"

[Code]
function GetTickCount: Cardinal; external 'GetTickCount@kernel32.dll stdcall';
function FindWindowEx(Parent, After: HWND; ClassName, WindowName: String): HWND; external 'FindWindowExW@user32.dll stdcall';
function GetWindowTextLength(Wnd: HWND): Integer; external 'GetWindowTextLengthW@user32.dll stdcall';
function GetWindowText(Wnd: HWND; Text: String; Max: Integer): Integer; external 'GetWindowTextW@user32.dll stdcall';
function IsWindowVisible(Wnd: HWND): Integer; external 'IsWindowVisible@user32.dll stdcall';
function GetLastActivePopup(Wnd: HWND): HWND; external 'GetLastActivePopup@user32.dll stdcall';
function ShowWindowAsync(Wnd: HWND; Cmd: Integer): Integer; external 'ShowWindowAsync@user32.dll stdcall';
function SetForegroundWindow(Wnd: HWND): Integer; external 'SetForegroundWindow@user32.dll stdcall';

const
  MutexInstalator = 'HDSatelitWindowsInstalator';   { also in win/launcher/fereastra.h: the program does not start under a running installer }

var
  Poza: TBitmapImage;
  Stare: TNewStaticText;
  Dh: Integer;
  Mare: Boolean;
  TickPornit, UltimaSchimbare, UltimaActualizare, UltimTick: Cardinal;
  UltimPoz: Integer;
  Viteza: Extended;
  Grupa: String;
  PaginaUnica: TWizardPage;
  EditDir: TNewEdit;
  ComboLimba: TNewComboBox;
  CasetaIconita, CasetaFirewall: TNewCheckBox;
  ButonLicenta: TNewButton;
  NotaAccept: TNewStaticText;
  Extra0, NextL0, NextW0: Integer;
  LimbaSchimbata: Boolean;
  SetariExistau: Boolean;

{ WIN1112H: casetele paginii unice (la instalarea tacuta raman pe valorile implicite: iconita da, firewall nu, pornire nu se face) }
function BifaIconita: Boolean;  begin Result := (CasetaIconita = nil) or CasetaIconita.Checked; end;
function BifaFirewall: Boolean; begin Result := (CasetaFirewall <> nil) and CasetaFirewall.Checked; end;

procedure SchimbaLimbaProgramului(Sender: TObject);
begin
  LimbaSchimbata := True;
end;

procedure DeschideLicenta(Sender: TObject);
var F: TSetupForm;
    M: TNewMemo;
    Intro: TNewStaticText;
    B: TNewButton;
    Linii: TArrayOfString;
    I: Integer;
    T: String;
begin
  F := CreateCustomForm(ScaleX(560), ScaleY(420), False, False);
  try
    F.Caption := CustomMessage('btnLic');
    Intro := TNewStaticText.Create(F);
    Intro.Parent := F;
    Intro.AutoSize := False;
    Intro.WordWrap := True;
    Intro.Left := ScaleX(10);
    Intro.Top := ScaleY(10);
    Intro.Width := F.ClientWidth - ScaleX(20);
    Intro.Height := ScaleY(62);
    Intro.Caption := CustomMessage('licIntro');
    M := TNewMemo.Create(F);
    M.Parent := F;
    M.Left := ScaleX(10);
    M.Top := ScaleY(80);
    M.Width := F.ClientWidth - ScaleX(20);
    M.Height := F.ClientHeight - ScaleY(80) - ScaleY(50);
    M.ReadOnly := True;
    M.ScrollBars := ssVertical;
    M.WordWrap := True;
    M.Font.Name := 'Consolas';
    M.Font.Size := 10;
    M.Anchors := [akLeft, akTop, akRight, akBottom];
    T := '';
    try
      ExtractTemporaryFile('hds-licenta-gpl2.txt');
      if LoadStringsFromFile(ExpandConstant('{tmp}\hds-licenta-gpl2.txt'), Linii) then
        for I := 0 to GetArrayLength(Linii) - 1 do T := T + Linii[I] + #13#10;
    except
      Log('WIN1112H licenta: ' + GetExceptionMessage);
    end;
    if T = '' then T := 'GNU General Public License, version 2: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html';
    M.Text := T;
    B := TNewButton.Create(F);
    B.Parent := F;
    B.Caption := CustomMessage('btnClose');
    B.Width := ScaleX(100);
    B.Height := ScaleY(26);
    B.Left := F.ClientWidth - B.Width - ScaleX(10);
    B.Top := F.ClientHeight - ScaleY(38);
    B.Anchors := [akRight, akBottom];
    B.ModalResult := mrOk;
    B.Default := True;
    B.Cancel := True;
    F.ActiveControl := B;
    F.FlipAndCenterIfNeeded(True, WizardForm, False);
    F.ShowModal;
  finally
    F.Free;
  end;
end;

procedure AlegeDosar(Sender: TObject);
var D: String;
begin
  D := EditDir.Text;
  if BrowseForFolder(CustomMessage('lblDir'), D, True) then EditDir.Text := D;
end;

procedure FaPaginaUnica;
var
    Eticheta: TNewStaticText;
    Browse: TNewButton;
    L, W, Y: Integer;
begin
  PaginaUnica := CreateCustomPage(wpWelcome, CustomMessage('pgTitle'), CustomMessage('pgSub'));
  L := 0;
  W := PaginaUnica.SurfaceWidth;
  Y := 0;
  Eticheta := TNewStaticText.Create(PaginaUnica);
  Eticheta.Parent := PaginaUnica.Surface;
  Eticheta.Left := L; Eticheta.Top := Y;
  Eticheta.Caption := CustomMessage('lblDir');
  Y := Y + ScaleY(18);
  Browse := TNewButton.Create(PaginaUnica);
  Browse.Parent := PaginaUnica.Surface;
  Browse.Caption := CustomMessage('btnBrowse');
  Browse.Width := ScaleX(90);
  Browse.Height := ScaleY(24);
  Browse.Left := W - Browse.Width;
  Browse.Top := Y;
  Browse.OnClick := @AlegeDosar;
  EditDir := TNewEdit.Create(PaginaUnica);
  EditDir.Parent := PaginaUnica.Surface;
  EditDir.Left := L; EditDir.Top := Y;
  EditDir.Width := W - Browse.Width - ScaleX(8);
  EditDir.Text := WizardForm.DirEdit.Text;
  Y := Y + ScaleY(24) + ScaleY(16);
  Eticheta := TNewStaticText.Create(PaginaUnica);
  Eticheta.Parent := PaginaUnica.Surface;
  Eticheta.Left := L; Eticheta.Top := Y;
  Eticheta.Caption := CustomMessage('lblLang');
  Y := Y + ScaleY(18);
  ComboLimba := TNewComboBox.Create(PaginaUnica);
  ComboLimba.Parent := PaginaUnica.Surface;
  ComboLimba.Left := L; ComboLimba.Top := Y;
  ComboLimba.Width := ScaleX(220);
  ComboLimba.Style := csDropDownList;
  UmpleLimbi(ComboLimba);
  ComboLimba.ItemIndex := IdxLimbaActiva(ActiveLanguage);
  ComboLimba.OnChange := @SchimbaLimbaProgramului;
  Y := Y + ScaleY(21) + ScaleY(14);
  CasetaIconita := TNewCheckBox.Create(PaginaUnica);
  CasetaIconita.Parent := PaginaUnica.Surface;
  CasetaIconita.Left := L; CasetaIconita.Top := Y; CasetaIconita.Width := W;
  CasetaIconita.Caption := CustomMessage('CreateDesktopIcon');
  CasetaIconita.Checked := True;
  Y := Y + ScaleY(22);
  CasetaFirewall := TNewCheckBox.Create(PaginaUnica);
  CasetaFirewall.Parent := PaginaUnica.Surface;
  CasetaFirewall.Left := L; CasetaFirewall.Top := Y; CasetaFirewall.Width := W;
  CasetaFirewall.Caption := CustomMessage('taskFw');
  CasetaFirewall.Checked := False;
  Y := Y + ScaleY(22) + ScaleY(14);
  ButonLicenta := TNewButton.Create(PaginaUnica);
  ButonLicenta.Parent := PaginaUnica.Surface;
  ButonLicenta.Caption := CustomMessage('btnLic');
  ButonLicenta.Left := L; ButonLicenta.Top := Y;
  ButonLicenta.Height := ScaleY(26);
  ButonLicenta.Width := W div 2 + ScaleX(40);
  ButonLicenta.OnClick := @DeschideLicenta;
  Y := Y + ScaleY(26) + ScaleY(8);
  NotaAccept := TNewStaticText.Create(PaginaUnica);
  NotaAccept.Parent := PaginaUnica.Surface;
  NotaAccept.AutoSize := False;
  NotaAccept.WordWrap := True;
  NotaAccept.Left := L; NotaAccept.Top := Y; NotaAccept.Width := W; NotaAccept.Height := ScaleY(32);
  NotaAccept.Caption := CustomMessage('noteAccept');
end;

procedure InitializeWizard;
var Pagina: TWizardPage;
    Latime: Integer;
begin
  Dh := 0;   { WIN1112H: pagina unica are deja +70; la instalare creste cu atat in plus (in total ca inainte) }
  Mare := False;
  { WIN1112H: fereastra mai inalta pentru pagina unica; la instalare creste cu Dh in plus }
  Extra0 := ScaleY(70);
  WizardForm.Height := WizardForm.Height + Extra0;
  WizardForm.Top := WizardForm.Top - Extra0 div 2;
  if WizardForm.Top < 0 then WizardForm.Top := 0;
  NextL0 := WizardForm.NextButton.Left;
  NextW0 := WizardForm.NextButton.Width;
  FaPaginaUnica;
  Latime := WizardForm.InstallingPage.Width;
  Stare := TNewStaticText.Create(WizardForm);
  Stare.Parent := WizardForm.InstallingPage;
  Stare.Left := WizardForm.ProgressGauge.Left;
  Stare.Top := WizardForm.ProgressGauge.Top + WizardForm.ProgressGauge.Height + ScaleY(6);
  Stare.Width := WizardForm.ProgressGauge.Width;
  Stare.Caption := '';
  WizardForm.FilenameLabel.Top := Stare.Top + ScaleY(22);
  Poza := TBitmapImage.Create(WizardForm);
  Poza.Parent := WizardForm.InstallingPage;
  Poza.Left := 0;
  Poza.Width := Latime;
  Poza.Height := Latime * 525 div 1650;   { bannerul are raportul 1650:525 }
  Poza.Top := WizardForm.FilenameLabel.Top + WizardForm.FilenameLabel.Height + ScaleY(12);
  Poza.Stretch := True;
end;

{ fereastra creste numai cat ruleaza instalarea (loc pentru pozele demo); pe celelalte pagini ramane de marimea obisnuita }
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = PaginaUnica.ID then begin
    WizardForm.NextButton.Caption := CustomMessage('btnAccept');
    WizardForm.NextButton.Width := ScaleX(230);
    WizardForm.NextButton.Left := WizardForm.CancelButton.Left - ScaleX(10) - WizardForm.NextButton.Width;
  end else if NextL0 > 0 then begin
    WizardForm.NextButton.Width := NextW0;
    WizardForm.NextButton.Left := NextL0;
  end;
  if (CurPageID = wpInstalling) and (not Mare) then begin
    WizardForm.Height := WizardForm.Height + Dh;
    WizardForm.Top := WizardForm.Top - Dh div 2;
    if WizardForm.Top < 0 then WizardForm.Top := 0;
    Mare := True;
  end else if (CurPageID <> wpInstalling) and Mare then begin
    WizardForm.Height := WizardForm.Height - Dh;
    WizardForm.Top := WizardForm.Top + Dh div 2;
    Mare := False;
  end;
end;

{ bannerul se alege dupa limba instalatorului (ro / en) si dupa latimea zonei (100/150/200%) }
procedure ArataPoza;
var N, L, D: String;
begin
  L := ActiveLanguage;   { bannerul exista pentru toate cele 21 de limbi ale instalatorului }
  if ScaleX(100) >= 175 then D := '200'
  else if ScaleX(100) >= 113 then D := '150'
  else D := '100';
  N := 'banner-' + L + '-' + D + '.bmp';
  try
    ExtractTemporaryFile(N);
    Poza.Bitmap.LoadFromFile(ExpandConstant('{tmp}\') + N);
  except
    Log('WIN1112H banner ' + N + ': ' + GetExceptionMessage);
  end;
end;

function FormatEta(Ms: Extended): String;
var S, M: Integer;
begin
  S := Round(Ms / 1000);
  if S < 5 then S := 5;
  if S >= 60 then begin
    S := (S + 2) div 5 * 5;
    M := S div 60;
    Result := FmtMessage(CustomMessage('etaMin'), [IntToStr(M), IntToStr(S mod 60)]);
  end else begin
    S := (S + 2) div 5 * 5;
    Result := FmtMessage(CustomMessage('etaSec'), [IntToStr(S)]);
  end;
end;

procedure Pas(Cheie: String);
var Acum: Cardinal;
    P, Mn, Mx, Pct: Integer;
    Inst: Extended;
    Text: String;
begin
  if Cheie <> Grupa then begin
    Grupa := Cheie;
    WizardForm.StatusLabel.Caption := CustomMessage(Cheie) + '...';
  end;
  Acum := GetTickCount;
  if Acum - UltimaActualizare < 400 then Exit;
  UltimaActualizare := Acum;
  Mn := WizardForm.ProgressGauge.Min;
  Mx := WizardForm.ProgressGauge.Max;
  P := WizardForm.ProgressGauge.Position;
  if Mx > Mn then Pct := Round((P - Mn) * 100.0 / (Mx - Mn)) else Pct := 0;
  { viteza: octeti pe ms, netezita pe ultimele secunde (factor 0,07 la fiecare 0,4 s ~ 5-6 s) }
  if (UltimTick <> 0) and (Acum > UltimTick) and (P >= UltimPoz) then begin
    Inst := 1.0 * (P - UltimPoz) / (Acum - UltimTick);   { WIN1112G: fara 1.0 * impartirea intreaga da 0 (unitatile barei sunt putine, ex. 871) si timpul ramas nu aparea niciodata }
    if Viteza <= 0 then Viteza := Inst else Viteza := Viteza * 0.93 + Inst * 0.07;
  end;
  UltimTick := Acum;
  UltimPoz := P;
  if (Acum - TickPornit < 3000) or (Viteza <= 0) or (Mx <= P) then
    Text := CustomMessage('etaCalc')
  else
    Text := FormatEta((Mx - P) / Viteza);
  Stare.Caption := IntToStr(Pct) + '%  -  ' + Text;
  Log('Progres: ' + IntToStr(Pct) + '% ' + Text);   { in jurnalul instalarii (/LOG): se vede ce a aratat expertul }
end;

procedure PasApp;     begin Pas('pApp'); end;
procedure PasCodecs;  begin Pas('pCodecs'); end;
procedure PasPython;  begin Pas('pPython'); end;
procedure PasUi;      begin Pas('pUi'); end;
procedure PasPlug;    begin Pas('pPlug'); end;
procedure PasTuner;   begin Pas('pTuner'); end;
procedure PasLic;     begin Pas('pLic'); end;

procedure PuneLimbaProgramului;
var Fisier, Cod: String;
    Linii: TArrayOfString;
    Noi: TStringList;
    I: Integer;
begin
  if ComboLimba.ItemIndex >= 0 then Cod := CodLimbaIdx(ComboLimba.ItemIndex) else Cod := CodLimbaProgram(ActiveLanguage);
  Fisier := ExpandConstant('{app}\radacina\etc\enigma2\settings');
  if SetariExistau and (not LimbaSchimbata) then Exit;
  Noi := TStringList.Create;
  try
    if FileExists(Fisier) and LoadStringsFromFile(Fisier, Linii) then
      for I := 0 to GetArrayLength(Linii) - 1 do
        if Pos('config.osd.language=', Linii[I]) <> 1 then Noi.Add(Linii[I]);
    Noi.Add('config.osd.language=' + Cod);
    ForceDirectories(ExtractFileDir(Fisier));
    Noi.SaveToFile(Fisier);
  finally
    Noi.Free;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then begin
    SetariExistau := FileExists(ExpandConstant('{app}\radacina\etc\enigma2\settings'));
    TickPornit := GetTickCount;
    UltimaActualizare := 0;
    UltimTick := 0;
    Viteza := 0;
    Stare.Caption := CustomMessage('etaCalc');
    ArataPoza;
  end;
  { tacut: numai cu /LANG scris; altfel programul ia limba calculatorului la prima pornire (Components/HdsLimbaTara.py) }
  if (CurStep = ssPostInstall) and ((not WizardSilent) or (ExpandConstant('{param:LANG|}') <> '')) then
    try PuneLimbaProgramului; except end;
end;

{ butonul unic: dosarul ales pe pagina unica devine dosarul de instalare }
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = PaginaUnica.ID then begin
    if Trim(EditDir.Text) = '' then begin
      MsgBox(CustomMessage('lblDir'), mbError, MB_OK);
      Result := False;
    end else
      WizardForm.DirEdit.Text := Trim(EditDir.Text);
  end;
end;

{ WIN3012A (0.8.2.1, as a tester saw it): the installer started twice was two installers over the same files, and one of them stayed behind the other windows. Now the second click brings
  the first one to the front, with the question it may have on the screen, and ends without a word. True = there was one with a window. }
function AlDoileaInstalator: Boolean;
var W: HWND;
    T: String;
    N: Integer;
begin
  Result := False;
  W := FindWindowEx(0, 0, 'TWizardForm', '');
  while W <> 0 do begin
    N := GetWindowTextLength(W);
    SetLength(T, N + 1);
    N := GetWindowText(W, T, N + 1);
    SetLength(T, N);
    if (IsWindowVisible(W) <> 0) and (Pos('HD Satelit Windows', T) > 0) then begin
      ShowWindowAsync(W, 9);
      SetForegroundWindow(GetLastActivePopup(W));
      Result := True;
      Exit;
    end;
    W := FindWindowEx(0, W, 'TWizardForm', '');
  end;
end;

{ closes the program of this folder and waits for it: as a person does it, so its settings and channel list are written; by force only what does not go.
  The new HDSatelit.exe does it from the temporary folder: the installed one, up to 0.8.2.1, does not know how. }
procedure InchideProgramul(Exe, Dosar: String);
var R: Integer;
begin
  if not Exec(Exe, '--inchide "' + Dosar + '"', '', SW_HIDE, ewWaitUntilTerminated, R) then R := -1;
  Log('WIN3012A: programul inchis, procese ramase: ' + IntToStr(R));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var P: TOutputProgressWizardPage;
begin
  Result := '';
  if not FileExists(ExpandConstant('{app}\HDSatelit.exe')) then Exit;
  P := CreateOutputProgressPage(CustomMessage('pgTitle'), CustomMessage('pClose'));
  P.SetText(CustomMessage('pClose'), '');
  P.SetProgress(0, 0);
  P.Show;
  try
    ExtractTemporaryFile('HDSatelit.exe');
    InchideProgramul(ExpandConstant('{tmp}\HDSatelit.exe'), ExpandConstant('{app}'));
  except
    Log('WIN3012A: ' + GetExceptionMessage);
  end;
  P.Hide;
end;

{ after the person said Yes, before the first file is deleted }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    InchideProgramul(ExpandConstant('{app}\HDSatelit.exe'), ExpandConstant('{app}'));
end;

{ WIN3012A: the X and "Cancel". Before the copying nothing is lost: the installer closes at once, without a question. While it copies, the question can be closed with its X or with Esc,
  which mean "go on": the one of Inno Setup has only Yes and No, its X is grey, and a person could not get rid of it. }
procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  Confirm := False;
  if CurPageID = wpInstalling then
    Cancel := MsgBox(SetupMessage(msgExitSetupMessage), mbConfirmation, MB_OKCANCEL or MB_DEFBUTTON2) = IDOK;
end;

function InitializeSetup(): Boolean;
var V: TWindowsVersion;
begin
  GetWindowsVersionEx(V);
  Result := True;
  if CheckForMutexes(MutexInstalator) and AlDoileaInstalator then begin
    Result := False;
    Exit;
  end;
  CreateMutex(MutexInstalator);
  if V.Major < 10 then begin
    MsgBox(CustomMessage('oldWin'), mbError, MB_OK);
    Result := False;
  end;
end;
