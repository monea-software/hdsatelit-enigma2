@echo off
rem HD Satelit Windows: regulile de firewall (se ruleaza cu drepturi de administrator, din instalator sau de mana).
rem Folosire: reguli-firewall.cmd [versiune]   (implicit citeste versiuni\curent.txt)
setlocal
set "APP=%~dp0"
if "%~1"=="" (set /p V=<"%APP%versiuni\curent.txt") else (set "V=%~1")
set "E=%APP%versiuni\%V%\bin\enigma2.exe"
set "P=%APP%versiuni\%V%\python\pythonw.exe"
if /I "%~2"=="descoperire" goto descoperire
for %%N in ("HD Satelit Windows" "HD Satelit Windows (iesire)" "HD Satelit Windows (lansator)" "HD Satelit Windows (tunere)") do netsh advfirewall firewall delete rule name=%%N >nul 2>&1
netsh advfirewall firewall add rule name="HD Satelit Windows" dir=in action=allow program="%E%" enable=yes profile=any >nul
netsh advfirewall firewall add rule name="HD Satelit Windows (iesire)" dir=out action=allow program="%E%" enable=yes profile=any >nul
netsh advfirewall firewall add rule name="HD Satelit Windows (lansator)" dir=in action=allow program="%APP%HDSatelit.exe" enable=yes profile=any >nul
netsh advfirewall firewall add rule name="HD Satelit Windows (tunere)" dir=in action=allow program="%P%" enable=yes profile=any >nul
rem FWL1312A: emulatoarele asculta in retea numai cu "Acces din retea la program" = Da (altfel numai pe 127.0.0.1).
rem Regula merge si inainte ca emulatorul sa fie instalat din Extensii, pe calea lui din versiunea curenta.
rem Programul il porneste prin radacina\usr (jonctiune spre versiuni\%V%\usr): regula pe ambele cai.
for %%M in (oscam oscam-emu oscam-retuned oscam-smod ncam) do (
  netsh advfirewall firewall delete rule name="HD Satelit Windows (%%M)" >nul 2>&1
  netsh advfirewall firewall add rule name="HD Satelit Windows (%%M)" dir=in action=allow program="%APP%versiuni\%V%\usr\bin\hds-cam\%%M\%%M.exe" enable=yes profile=any >nul
  netsh advfirewall firewall add rule name="HD Satelit Windows (%%M)" dir=in action=allow program="%APP%radacina\usr\bin\hds-cam\%%M\%%M.exe" enable=yes profile=any >nul
)
:descoperire
netsh advfirewall firewall delete rule name="HD Satelit Windows (mDNS)" >nul 2>&1
netsh advfirewall firewall add rule name="HD Satelit Windows (mDNS)" dir=in action=allow program="%E%" protocol=UDP remoteport=5353 remoteip=LocalSubnet enable=yes profile=any >nul
endlocal
