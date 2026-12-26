# res.ps1 - resolution of the desktop session, in real pixels: "<width> <height>"
Add-Type -A System.Windows.Forms
Add-Type 'using System.Runtime.InteropServices; public class ResDpi { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }'
[void][ResDpi]::SetProcessDPIAware()
$b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; "$($b.Width) $($b.Height)"
