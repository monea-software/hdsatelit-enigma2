# Paza locului pe D: in timpul unei constructii OE (din 04.10.2026, constructia 0.2.0).
# De ce: discul WSL (D:\WSL\Ubuntu\ext4.vhdx) creste pe D: in timpul constructiei; pe 02.10 D: s-a umplut si a stricat
# ext4-ul din WSL. Ce se sterge in WSL nu se intoarce pe D: (vhdx nerar), deci locul liber de pe D: e plafonul.
# Ce face: la fiecare -Pas secunde scrie in -Jurnal ora, locul liber pe D: si marimea vhdx; daca locul liber scade sub
# -PragGB, opreste containerul de constructie (docker stop pe numele care incep cu -Container, in WSL) si iese.
# Un bitbake oprit se reia; un D: plin strica ext4-ul. Nu porneste si nu sterge nimic.
# Se opreste singur dupa -Ore ore, sau cand gaseste fisierul -Stop.
# Rulare (PowerShell 7, in fundal, inaintea constructiei):
#   pwsh -File paza-loc-d.ps1 -Jurnal D:\...\paza-loc.log [-PragGB 10] [-Pas 60] [-Container hds-oe020-] [-Ore 4]
param(
  [Parameter(Mandatory = $true)][string]$Jurnal,
  [double]$PragGB = 10,
  [int]$Pas = 60,
  [string]$Container = 'hds-oe020-',
  [double]$Ore = 4,
  [string]$Vhdx = 'D:\WSL\Ubuntu\ext4.vhdx',
  [string]$Stop = ''
)
$ErrorActionPreference = 'Continue'
if (-not $Stop) { $Stop = "$Jurnal.stop" }
$dir = Split-Path -Parent $Jurnal
if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
$sfarsit = (Get-Date).AddHours($Ore)
$min = [double]::MaxValue
"$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') paza pornita: prag $PragGB GB, pas $Pas s, container $Container*, pana la $($sfarsit.ToString('HH:mm'))" | Add-Content $Jurnal
while ((Get-Date) -lt $sfarsit) {
  if (Test-Path $Stop) { "$(Get-Date -Format 'HH:mm:ss') oprita (fisierul $Stop)" | Add-Content $Jurnal; break }
  $liber = [math]::Round((Get-PSDrive D).Free / 1GB, 2)
  $v = if (Test-Path $Vhdx) { [math]::Round((Get-Item $Vhdx).Length / 1GB, 2) } else { -1 }
  if ($liber -lt $min) { $min = $liber }
  "$(Get-Date -Format 'HH:mm:ss') D: $liber GB liberi, vhdx $v GB (minim $min)" | Add-Content $Jurnal
  if ($liber -lt $PragGB) {
    "$(Get-Date -Format 'HH:mm:ss') SUB PRAG: opresc containerele $Container*" | Add-Content $Jurnal
    $ids = wsl -e docker ps -q --filter "name=$Container"
    foreach ($id in $ids) { if ($id) { wsl -e docker stop $id 2>&1 | Add-Content $Jurnal } }
    "$(Get-Date -Format 'HH:mm:ss') oprit; paza iese" | Add-Content $Jurnal
    exit 3
  }
  Start-Sleep -Seconds $Pas
}
"$(Get-Date -Format 'HH:mm:ss') paza gata (minim D: $min GB)" | Add-Content $Jurnal
