param([int]$Pid0,[string]$Captura='', [int]$Tasta=0,[switch]$AltEnter,[switch]$Inchide,[int]$X=-1,[int]$Y=-1,[switch]$Dublu,[switch]$DoarMisca,[switch]$Setari,[switch]$TitluDublu,[switch]$MeniuSistem)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public class Wfs {
 public delegate bool EP(IntPtr h,IntPtr l);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EP p,IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out R r);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out R r);
 [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h,ref P p);
 [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint c,uint t);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint f); [DllImport("user32.dll")] public static extern IntPtr GetWindowDC(IntPtr h); [DllImport("user32.dll")] public static extern int ReleaseDC(IntPtr h,IntPtr dc); [DllImport("gdi32.dll")] public static extern IntPtr CreateCompatibleDC(IntPtr dc); [DllImport("gdi32.dll")] public static extern IntPtr CreateCompatibleBitmap(IntPtr dc,int w,int h); [DllImport("gdi32.dll")] public static extern IntPtr SelectObject(IntPtr dc,IntPtr o); [DllImport("gdi32.dll")] public static extern bool DeleteObject(IntPtr o); [DllImport("gdi32.dll")] public static extern bool DeleteDC(IntPtr dc);
 [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
 public struct R { public int L,T,Right,B; }
 public struct P { public int x,y; }
 public static IntPtr Find(uint pid){IntPtr found=IntPtr.Zero;EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid && IsWindowVisible(h)){found=h;return false;}return true;},IntPtr.Zero);return found;}
}
"@
[void][Wfs]::SetProcessDPIAware();[void][Wfs]::SetThreadDpiAwarenessContext([IntPtr](-4))
$p=Get-Process -Id $Pid0 -ErrorAction Stop
if(-not $p.Path.StartsWith('E:\hds-wfs1212a\',[StringComparison]::OrdinalIgnoreCase)){throw 'Procesul nu este al probei WFS1212A'}
$h=[Wfs]::Find($Pid0); if($h -eq [IntPtr]::Zero){throw 'Fara fereastra proprie'}
$r=New-Object Wfs+R;[void][Wfs]::GetWindowRect($h,[ref]$r)
if($Inchide){[void][Wfs]::PostMessage($h,0x10,[IntPtr]::Zero,[IntPtr]::Zero)}
if($Setari){[void][Wfs]::PostMessage($h,0xA1,[IntPtr]5,[IntPtr]::Zero)}
if($TitluDublu){[void][Wfs]::PostMessage($h,0xA3,[IntPtr]2,[IntPtr]::Zero)}
if($MeniuSistem){[void][Wfs]::PostMessage($h,0x104,[IntPtr]0x20,[IntPtr]0x20390001)}
if($Tasta){$scan=[Wfs]::MapVirtualKey($Tasta,0);$lp=1 -bor ($scan -shl 16);[void][Wfs]::PostMessage($h,0x100,[IntPtr]$Tasta,[IntPtr]$lp);Start-Sleep -Milliseconds 80;[void][Wfs]::PostMessage($h,0x101,[IntPtr]$Tasta,[IntPtr]($lp -bor 0xC0000000))}
if($AltEnter){[void][Wfs]::PostMessage($h,0x104,[IntPtr]0x12,[IntPtr]0x20380001);[void][Wfs]::PostMessage($h,0x104,[IntPtr]0x0D,[IntPtr]0x201C0001);Start-Sleep -Milliseconds 80;[void][Wfs]::PostMessage($h,0x105,[IntPtr]0x0D,[IntPtr]0xE01C0001);[void][Wfs]::PostMessage($h,0x105,[IntPtr]0x12,[IntPtr]0xE0380001)}
if($X -ge 0 -and $Y -ge 0){[void][Wfs]::SetForegroundWindow($h);Start-Sleep -Milliseconds 150;$pt=New-Object Wfs+P;$pt.x=$X;$pt.y=$Y;[void][Wfs]::ClientToScreen($h,[ref]$pt);[void][Wfs]::SetCursorPos($pt.x,$pt.y);$lp=($Y -shl 16) -bor $X;[void][Wfs]::PostMessage($h,0x200,[IntPtr]::Zero,[IntPtr]$lp);if(-not $DoarMisca){for($i=0;$i -lt $(if($Dublu){2}else{1});$i++){[void][Wfs]::PostMessage($h,0x201,[IntPtr]1,[IntPtr]$lp);Start-Sleep -Milliseconds 55;[void][Wfs]::PostMessage($h,0x202,[IntPtr]::Zero,[IntPtr]$lp);Start-Sleep -Milliseconds 60}}}
Start-Sleep -Milliseconds 700
[void][Wfs]::GetWindowRect($h,[ref]$r);$cr=New-Object Wfs+R;[void][Wfs]::GetClientRect($h,[ref]$cr)
if($Captura){$windowDc=[Wfs]::GetWindowDC($h);$dc=[Wfs]::CreateCompatibleDC($windowDc);$b=[Wfs]::CreateCompatibleBitmap($windowDc,($r.Right-$r.L),($r.B-$r.T));$old=[Wfs]::SelectObject($dc,$b);[void][Wfs]::PrintWindow($h,$dc,2);$bmp=[Drawing.Image]::FromHbitmap($b);$bmp.Save($Captura);$bmp.Dispose();[void][Wfs]::SelectObject($dc,$old);[void][Wfs]::DeleteObject($b);[void][Wfs]::DeleteDC($dc);[void][Wfs]::ReleaseDC($h,$windowDc)}
"pid=$Pid0 hwnd=$h window=$($r.Right-$r.L)x$($r.B-$r.T) client=$($cr.Right)x$($cr.B) max=$([Wfs]::IsZoomed($h))"
