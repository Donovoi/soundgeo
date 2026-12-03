param([string]$OutputDirectory,[string]$Stage)
$ErrorActionPreference='Stop'
if ($env:GITHUB_ACTIONS -ne 'true') { throw 'Windows VM only' }
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class GuideWindow { [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int n); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); }'
$condition=New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::NameProperty,'SoundGeo')
$window=$null
$limit=[DateTime]::UtcNow.AddSeconds(120)
while ($null -eq $window -and [DateTime]::UtcNow -lt $limit) {
 $window=[Windows.Automation.AutomationElement]::RootElement.FindFirst([Windows.Automation.TreeScope]::Children,$condition)
 if ($null -eq $window) { Start-Sleep -Seconds 2 }
}
if ($null -eq $window) { throw 'Released EXE window did not appear' }
[GuideWindow]::ShowWindow([IntPtr]$window.Current.NativeWindowHandle,3) | Out-Null
[GuideWindow]::SetForegroundWindow([IntPtr]$window.Current.NativeWindowHandle) | Out-Null
Start-Sleep -Seconds 3
$nodes=$window.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)
$rows=@()
for($i=0;$i -lt $nodes.Count;$i++) {
 $node=$nodes.Item($i);$current=$node.Current
 $rect=$current.BoundingRectangle
 $patterns=@($node.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName})
 $rows += [pscustomobject]@{index=$i;name=$current.Name;type=$current.ControlType.ProgrammaticName;help=$current.HelpText;enabled=$current.IsEnabled;offscreen=$current.IsOffscreen;automationId=$current.AutomationId;rect=@($rect.Left,$rect.Top,$rect.Width,$rect.Height);patterns=$patterns}
}
$rows | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutputDirectory ($Stage+'.json')) -Encoding UTF8
$screen=[Windows.Forms.SystemInformation]::VirtualScreen
$bitmap=New-Object Drawing.Bitmap $screen.Width,$screen.Height
$graphics=[Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen($screen.Left,$screen.Top,0,0,$bitmap.Size)
$bitmap.Save((Join-Path $OutputDirectory ($Stage+'.png')),[Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose();$bitmap.Dispose()
$names=@($rows | ForEach-Object {$_.name})
if ($names -notcontains 'Recording requirements') { throw 'Recording requirements are missing at startup' }
Write-Output ('Captured '+$rows.Count+' accessible elements')
