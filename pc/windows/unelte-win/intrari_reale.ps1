# Proba SendInput: PID si instalare explicite, scancoduri cu EXTENDEDKEY.
param([Parameter(Mandatory=$true)][int]$Pid0,
 [Parameter(Mandatory=$true)][string]$Radacina,
 [string[]]$Taste=@(), [string]$Mouse='', [int]$X=960, [int]$Y=540,
 [int]$Rotita=-120, [int]$Pauza=350, [string]$Captura='')
$ErrorActionPreference='Stop'
$proc=Get-Process -Id $Pid0
$rad=[IO.Path]::GetFullPath($Radacina).TrimEnd('\')+'\'
if (-not $proc.Path.StartsWith($rad,[StringComparison]::OrdinalIgnoreCase)) { throw 'PID-ul nu apartine instalarii de proba' }
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public class WmsInput {
 [StructLayout(LayoutKind.Sequential)] public struct POINT { public int x,y; }
 [StructLayout(LayoutKind.Sequential)] public struct RECT { public int l,t,r,b; }
 [StructLayout(LayoutKind.Sequential)] public struct MOUSEINPUT { public int dx,dy; public uint data,flags,time; public UIntPtr extra; }
 [StructLayout(LayoutKind.Sequential)] public struct KEYBDINPUT { public ushort vk,scan; public uint flags,time; public UIntPtr extra; }
 [StructLayout(LayoutKind.Explicit)] public struct UNION { [FieldOffset(0)] public MOUSEINPUT mouse; [FieldOffset(0)] public KEYBDINPUT key; }
 [StructLayout(LayoutKind.Sequential)] public struct INPUT { public uint type; public UNION u; }
 [DllImport("user32.dll")] public static extern uint SendInput(uint n, INPUT[] p, int cb);
 [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint c,uint t);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h,ref POINT p);
 [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint f);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 public static void Key(uint vk,bool up) { uint scan=MapVirtualKey(vk,4); INPUT i=new INPUT(); i.type=1;
  bool extended=(scan&0xff00)!=0 || (vk>=0x21 && vk<=0x28) || vk==0x2d || vk==0x2e || vk==0x6f || vk==0xa3 || vk==0xa5;
  i.u.key.scan=(ushort)(scan&255); i.u.key.flags=8u | (up?2u:0u) | (extended?1u:0u);
  if(SendInput(1,new[]{i},Marshal.SizeOf<INPUT>())!=1) throw new Exception("SendInput key failed"); }
 public static void Mouse(uint flags,int data) { INPUT i=new INPUT(); i.u.mouse.flags=flags; i.u.mouse.data=unchecked((uint)data);
  if(SendInput(1,new[]{i},Marshal.SizeOf<INPUT>())!=1) throw new Exception("SendInput mouse failed"); }
}
'@
[void][WmsInput]::SetProcessDPIAware()
$hw=$proc.MainWindowHandle
if ($hw -eq 0) { throw 'Procesul nu are fereastra' }
function Test-FocusProba {
 $fgpid=[uint32]0; [void][WmsInput]::GetWindowThreadProcessId([WmsInput]::GetForegroundWindow(),[ref]$fgpid)
 if ($fgpid -ne $Pid0) { throw "Fereastra de proba nu are focus (pid $fgpid)" }
}
if ($Taste.Count -or $Mouse) {
 [void][WmsInput]::SetForegroundWindow($hw)
 Start-Sleep -Milliseconds 180
 Test-FocusProba
}
foreach($t in ($Taste -split ',' | Where-Object { $_ })) {
 $vk=[Convert]::ToUInt32($t,16)
 Test-FocusProba
 [WmsInput]::Key($vk,$false); Start-Sleep -Milliseconds 70; [WmsInput]::Key($vk,$true)
 Test-FocusProba
 Start-Sleep -Milliseconds $Pauza
}
if($Mouse) {
 $rc=New-Object WmsInput+RECT; [void][WmsInput]::GetClientRect($hw,[ref]$rc)
 $sc=[Math]::Min(($rc.r-$rc.l)/1920.0,($rc.b-$rc.t)/1080.0)
 $pt=New-Object WmsInput+POINT
 $pt.x=[int](($rc.r-1920*$sc)/2+$X*$sc); $pt.y=[int](($rc.b-1080*$sc)/2+$Y*$sc)
 [void][WmsInput]::ClientToScreen($hw,[ref]$pt); [void][WmsInput]::SetCursorPos($pt.x,$pt.y)
 Start-Sleep -Milliseconds 80
 Test-FocusProba
 switch($Mouse) {
  'clic' { [WmsInput]::Mouse(2,0); Start-Sleep -Milliseconds 60; [WmsInput]::Mouse(4,0) }
  'dreapta' { [WmsInput]::Mouse(8,0); Start-Sleep -Milliseconds 60; [WmsInput]::Mouse(16,0) }
  'mijloc' { [WmsInput]::Mouse(32,0); Start-Sleep -Milliseconds 60; [WmsInput]::Mouse(64,0) }
  'rotita' { [WmsInput]::Mouse(2048,$Rotita) }
  'misca' {}
  default { throw 'Gest necunoscut' }
 }
 Start-Sleep -Milliseconds $Pauza
}
if($Captura) {
 $rc=New-Object WmsInput+RECT; [void][WmsInput]::GetWindowRect($hw,[ref]$rc)
 $bmp=New-Object Drawing.Bitmap ($rc.r-$rc.l),($rc.b-$rc.t)
 $g=[Drawing.Graphics]::FromImage($bmp); $dc=$g.GetHdc()
 [void][WmsInput]::PrintWindow($hw,$dc,2); $g.ReleaseHdc($dc); $g.Dispose()
 $bmp.Save($Captura); $bmp.Dispose()
}
"OK PID=$Pid0 taste=$($Taste -join ',') mouse=$Mouse"
