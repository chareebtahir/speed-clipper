param(
    [Parameter(Mandatory = $true)][string]$Hwnd,
    [Parameter(Mandatory = $true)][string]$Name
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient
$root = [System.Windows.Automation.AutomationElement]::FromHandle((New-Object IntPtr ([Int64]$Hwnd)))
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$pending = New-Object System.Collections.ArrayList
[void]$pending.Add($root)
$seen = 0
$hit = $null
while ($pending.Count -gt 0 -and $seen -lt 2500) {
    $el = [System.Windows.Automation.AutomationElement]$pending[0]
    $pending.RemoveAt(0)
    $seen++
    $name = ""
    try { $name = [string]$el.Current.Name } catch { $name = "" }
    if ($name -eq $Name) { $hit = $el; break }
    try { $child = $walker.GetFirstChild($el) } catch { $child = $null }
    while ($null -ne $child) {
        [void]$pending.Add($child)
        try { $child = $walker.GetNextSibling($child) } catch { break }
    }
}
if ($null -eq $hit) { Write-Output "NOT_FOUND"; exit 1 }
try {
    $hit.SetFocus()
    Write-Output "FOCUSED"
} catch {
    Write-Output "NO_FOCUS"
}
try {
    $legacy = $hit.GetCurrentPattern([System.Windows.Automation.LegacyIAccessiblePattern]::Pattern)
    $legacy.DoDefaultAction()
    Write-Output "OK Legacy"
    exit 0
} catch {
    Write-Output ("LEGACY " + $_.Exception.Message)
}
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.SendKeys]::SendWait(" ")
Write-Output "OK SendKeys"
