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

function Nodes { return $window.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition) }
function Snapshot([string]$Name,[bool]$Image=$false) {
 $rows=@();$elements=Nodes
 for($i=0;$i -lt $elements.Count;$i++) {
  $n=$elements.Item($i);$c=$n.Current;$rect=$c.BoundingRectangle
  $v=$null; $p=$null
  if($n.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern,[ref]$p)) { $v=$p.Current.Value }
  $rows += [pscustomobject]@{index=$i;name=$c.Name;type=$c.ControlType.ProgrammaticName;help=$c.HelpText;enabled=$c.IsEnabled;value=$v;rect=@($rect.Left,$rect.Top,$rect.Width,$rect.Height)}
 }
 $rows | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutputDirectory ($Name+'.json')) -Encoding UTF8
 if($Image) {
  $screen=[Windows.Forms.SystemInformation]::VirtualScreen
  $bitmap=New-Object Drawing.Bitmap $screen.Width,$screen.Height
  $graphics=[Drawing.Graphics]::FromImage($bitmap)
  $graphics.CopyFromScreen($screen.Left,$screen.Top,0,0,$bitmap.Size)
  $bitmap.Save((Join-Path $OutputDirectory ($Name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
  $graphics.Dispose();$bitmap.Dispose()
 }
 return $rows
}
function FindName([string]$Name) {
 return $window.FindFirst([Windows.Automation.TreeScope]::Descendants,(New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::NameProperty,$Name)))
}
function InvokeName([string]$Name) {
 $element=FindName $Name
 if($null -eq $element -or -not $element.Current.IsEnabled) { throw ('Missing or disabled: '+$Name) }
 $element.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
 Start-Sleep -Seconds 2
}
function WaitName([string]$Name,[int]$Seconds,[string]$Prefix) {
 $end=[DateTime]::UtcNow.AddSeconds($Seconds);$step=0
 do {
  $rows=Snapshot ($Prefix+'-'+$step)
  $summary=@($rows | Where-Object {$_.name} | ForEach-Object {$_.name}) -join ' | '
  Write-Output ($Prefix+': '+$summary)
  $element=FindName $Name
  if($null -ne $element -and $element.Current.IsEnabled) { return }
  if($summary -match 'Geographic clues need attention|Recording download needs attention|Action needed') { throw $summary }
  Start-Sleep -Seconds 15;$step++
 } while([DateTime]::UtcNow -lt $end)
 throw ('Timed out waiting for '+$Name)
}

function PasteText($Element,[string]$Text) {
 $Element.SetFocus();Start-Sleep -Milliseconds 500
 [Windows.Forms.Clipboard]::SetText($Text)
 [Windows.Forms.SendKeys]::SendWait('^a');Start-Sleep -Milliseconds 300
 [Windows.Forms.SendKeys]::SendWait('^v');Start-Sleep -Seconds 2
 $actual=$Element.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
 if($actual -ne $Text) { throw ('Input did not match: '+$actual) }
 [Windows.Forms.SendKeys]::SendWait('{TAB}');Start-Sleep -Seconds 1
}
function FindHelp([string]$Text) {
 return $window.FindFirst([Windows.Automation.TreeScope]::Descendants,(New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::HelpTextProperty,$Text)))
}
function SaveReport([string]$Button,[string]$File) {
 InvokeName $Button
 Start-Sleep -Seconds 3
 [Windows.Forms.Clipboard]::SetText((Join-Path $OutputDirectory $File))
 [Windows.Forms.SendKeys]::SendWait('%n');Start-Sleep -Milliseconds 500
 [Windows.Forms.SendKeys]::SendWait('^a');Start-Sleep -Milliseconds 500
 [Windows.Forms.SendKeys]::SendWait('^v');Start-Sleep -Seconds 2
 [Windows.Forms.SendKeys]::SendWait('{ENTER}');Start-Sleep -Seconds 5
 if(-not (Test-Path -LiteralPath (Join-Path $OutputDirectory $File))) { throw ('Report was not saved: '+$File) }
}
try {
 Snapshot ($Stage+'-initial') $true | Out-Null
 if($Stage -eq 'import') {
  InvokeName 'Choose recording…'
  Start-Sleep -Seconds 3
  $media=Join-Path (Split-Path $OutputDirectory -Parent) 'guide-cache/recording.mkv'
  [Windows.Forms.Clipboard]::SetText($media)
  [Windows.Forms.SendKeys]::SendWait('%n');Start-Sleep -Milliseconds 500
  [Windows.Forms.SendKeys]::SendWait('^a');Start-Sleep -Milliseconds 500
  [Windows.Forms.SendKeys]::SendWait('^v');Start-Sleep -Seconds 2
  [Windows.Forms.SendKeys]::SendWait('{ENTER}');Start-Sleep -Seconds 3
  Snapshot 'file-selected' $true | Out-Null
  WaitName 'Recheck recording' 300 'readiness'
  Snapshot 'minimums-before-method-change' $true | Out-Null
  $combos=$window.FindAll([Windows.Automation.TreeScope]::Descendants,(New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ControlTypeProperty,[Windows.Automation.ControlType]::ComboBox)))
  $method=$null
  for($i=0;$i -lt $combos.Count;$i++) {
   $candidate=$combos.Item($i)
   if($candidate.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value -eq 'Doppler curves') {$method=$candidate;break}
  }
  if($null -eq $method) { throw 'Sound matching method selector not found' }
  $method.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
  Start-Sleep -Seconds 2
  InvokeName 'Flight passage timing'
  [Windows.Forms.SendKeys]::SendWait('{ESC}');Start-Sleep -Seconds 1
  WaitName 'Recheck recording' 300 'timing-readiness'
  InvokeName 'Advanced audio & search'
  Snapshot 'timing-options-before' $true | Out-Null
  $elements=Nodes;$grid=$null;$found=$false
  for($i=0;$i -lt $elements.Count;$i++) {
   $node=$elements.Item($i)
   if($node.Current.Name -eq 'Grid spacing (m)') {$found=$true;continue}
   if($found) {
    $pattern=$null
    if($node.TryGetCurrentPattern([Windows.Automation.RangeValuePattern]::Pattern,[ref]$pattern)) {
     $grid=$node;$pattern.SetValue(500);break
    }
   }
  }
  if($null -eq $grid) {throw 'Grid spacing numeric control not found'}
  Start-Sleep -Seconds 2
  if($grid.GetCurrentPattern([Windows.Automation.RangeValuePattern]::Pattern).Current.Value -ne 500) {throw 'Grid spacing did not update'}
  Snapshot 'timing-options-after' $true | Out-Null
  InvokeName 'Advanced audio & search'
  Snapshot 'download-ready' $true | Out-Null
  $fileEdit=$window.FindFirst([Windows.Automation.TreeScope]::Descendants,(New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ControlTypeProperty,[Windows.Automation.ControlType]::Edit)))
  $selectedPath=$fileEdit.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
  if([IO.Path]::GetFullPath($selectedPath) -ne [IO.Path]::GetFullPath($media)) { throw 'Selected recording does not match frozen input' }
  $selectedPath | Set-Content -LiteralPath (Join-Path $OutputDirectory 'media-path.txt') -Encoding UTF8
 }
 if($Stage -eq 'visual') {
  InvokeName 'Video clues (optional)'
  Snapshot 'video-clues-open' $true | Out-Null
  InvokeName 'Inspect frames only'
  Snapshot 'visual-working' $true | Out-Null
  WaitName 'Save geographic clue report…' 3500 'visual'
  Snapshot 'visual-review' $true | Out-Null
  SaveReport 'Save geographic clue report…' 'geographic-clues.json'
  Snapshot 'visual-saved' $true | Out-Null
 }
 if($Stage -eq 'review') {
  PasteText (FindHelp 'First date, or blank to find dates') '2026-07-15'
  $elements=Nodes;$selected=$false;$found=$false
  for($i=0;$i -lt $elements.Count;$i++) {
   $node=$elements.Item($i)
   if($node.Current.Name -eq $env:SG_REVIEW_LABEL) {$found=$true}
   elseif($found -and $node.Current.Name -eq 'Use reviewed area') {
    $node.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    $selected=$true;break
   }
  }
  if(-not $selected) { throw 'Reviewed catalog feature not found in the current visual report' }
  Start-Sleep -Seconds 2
  InvokeName 'Search area & terrain'
  (FindName 'Download missing terrain from free sources').GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Toggle()
  Start-Sleep -Seconds 2
  Snapshot 'analysis-ready' $true | Out-Null
 }
 if($Stage -eq 'analyze') {
  InvokeName 'Analyze recording'
  Snapshot 'analysis-working' $true | Out-Null
  WaitName 'Export report…' 17400 'analysis'
  Snapshot 'analysis-finished' $true | Out-Null
  SaveReport 'Export report…' 'location-report.json'
  Snapshot 'analysis-saved' $true | Out-Null
 }
} catch {
 Snapshot ($Stage+'-failure-ui') $true | Out-Null
 throw
}
