# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Citirea regulilor nu cere elevare. Scrierea Windows cere o singura confirmare UAC.
param([string]$Versiune)
$ErrorActionPreference = 'Stop'
try {
    $program = Join-Path $PSScriptRoot "versiuni\$Versiune\bin\enigma2.exe"
    $politica = New-Object -ComObject HNetCfg.FwPolicy2
    foreach ($regula in $politica.Rules) {
        if ($regula.Enabled -and $regula.Direction -eq 1 -and $regula.Action -eq 1 -and
            $regula.ApplicationName -eq $program -and $regula.Protocol -in @(17, 256) -and
            $regula.Profiles -eq 2147483647 -and
            ($regula.Protocol -eq 256 -or $regula.RemotePorts -in @('*', '5353'))) { exit 0 }
    }
    Start-Process -FilePath (Join-Path $PSScriptRoot 'reguli-firewall.cmd') `
        -ArgumentList @($Versiune, 'descoperire') -Verb RunAs -WindowStyle Hidden -Wait
} catch {
    # Cautarea TCP locala ramane disponibila si cand confirmarea este anulata.
    exit 1
}
