# WIN1112B: trimite taste unei ferestre (si cand e in afara ecranului) prin PostMessage WM_KEYDOWN/WM_KEYUP. Folosire:
#   taste_fereastra.ps1 -Proces enigma2 -Taste 0x28,0x28,0x0D   (coduri virtuale de tasta Windows; 0x28 = sageata jos, 0x0D = Enter, 0x1B = Esc)
param([string]$Proces = "enigma2", [string[]]$Taste = @(), [int]$Pauza = 400, [int]$Pid0 = 0, [string]$Text = "")
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public class Tk {
 public delegate bool EnumProc(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint c, uint t);
}
"@
$Taste = $Taste -split ","
$p = if ($Pid0) { Get-Process -Id $Pid0 -ErrorAction SilentlyContinue } else { @(Get-Process $Proces -ErrorAction SilentlyContinue) }
if (@($p).Count -gt 1) { throw 'Mai multe procese: da PID-ul probei prin -Pid0.' }
if (-not $p) { "fara proces"; exit 1 }
$script:h = [IntPtr]::Zero
$cb = [Tk+EnumProc]{ param($hw, $l) $pid2 = 0; [void][Tk]::GetWindowThreadProcessId($hw, [ref]$pid2); if ($pid2 -eq $p.Id -and [Tk]::IsWindowVisible($hw)) { $script:h = $hw; return $false }; return $true }
[void][Tk]::EnumWindows($cb, [IntPtr]::Zero)
if ($script:h -eq [IntPtr]::Zero) { "fara fereastra"; exit 1 }
# WM_CHAR trece prin SDL_TEXTINPUT, inclusiv perechile UTF-16 ale semnelor Unicode.
# WM_KEYDOWN singur nu produce caractere intr-o fereastra din fundal.
foreach ($c in $Text.ToCharArray()) {
  [void][Tk]::PostMessage($script:h, 0x102, [IntPtr][int]$c, [IntPtr]1)
  Start-Sleep -Milliseconds 15
}
if ($Text.Length) { Start-Sleep -Milliseconds $Pauza }
foreach ($t in $Taste) {
  if (-not $t) { continue }
  $vk = [Convert]::ToInt32($t, 16)
  $scan = [Tk]::MapVirtualKey($vk, 4)
  $extins = if (($scan -band 0xFF00) -or ($vk -ge 0x21 -and $vk -le 0x28) -or $vk -in 0x2D,0x2E,0x6F,0xA3,0xA5) { 0x01000000 } else { 0 }
  $lp = [IntPtr](1 -bor (($scan -band 0xFF) -shl 16) -bor $extins)
  [void][Tk]::PostMessage($script:h, 0x100, [IntPtr]$vk, $lp)
  Start-Sleep -Milliseconds 60
  [void][Tk]::PostMessage($script:h, 0x101, [IntPtr]$vk, [IntPtr]($lp.ToInt64() -bor 0xC0000000))
  Start-Sleep -Milliseconds $Pauza
}
"trimise $($Taste.Count)"
