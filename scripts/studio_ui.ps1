# Read controls from a window, or Invoke a named button via UI Automation.
param(
    [Parameter(Mandatory = $true)][string]$Hwnd,
    [Parameter(Mandatory = $true)][ValidateSet("snapshot", "invoke")][string]$Action,
    [string]$Name = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Write-Trace([string]$msg) {
    try {
        $msg | Out-File D:\speed-clipper\output\uia_trace.txt -Append -ErrorAction SilentlyContinue
    } catch {}
}

try {
    "" | Out-File D:\speed-clipper\output\uia_trace.txt -ErrorAction SilentlyContinue
} catch {}
Write-Trace "start hwnd=$Hwnd action=$Action name=$Name"
Add-Type -AssemblyName UIAutomationClient
Write-Trace "asm"
$ptr = New-Object IntPtr ([Int64]$Hwnd)
Write-Trace "ptr $ptr"
$root = [System.Windows.Automation.AutomationElement]::FromHandle($ptr)
Write-Trace "root"
if ($null -eq $root) {
    @{ ok = $false; error = "window handle is not available" } | ConvertTo-Json -Compress
    exit 1
}

if ($Action -eq "invoke") {
    if ([string]::IsNullOrWhiteSpace($Name)) {
        @{ ok = $false; error = "invoke requires -Name" } | ConvertTo-Json -Compress
        exit 1
    }
    $needle = $Name.ToLowerInvariant()
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
    $pending = New-Object System.Collections.ArrayList
    [void]$pending.Add($root)
    $seen = 0
    $target = $null
    while ($pending.Count -gt 0 -and $seen -lt 3000 -and $null -eq $target) {
        $el = [System.Windows.Automation.AutomationElement]$pending[0]
        $pending.RemoveAt(0)
        $seen++
        $nm = ""
        try { $nm = [string]$el.Current.Name } catch { $nm = "" }
        if (-not [string]::IsNullOrWhiteSpace($nm) -and $nm.ToLowerInvariant().Contains($needle)) {
            $ctype = ""
            try { $ctype = [string]$el.Current.ControlType.ProgrammaticName } catch { $ctype = "" }
            if ($ctype -match "Button|Hyperlink|MenuItem|ListItem|TabItem") {
                $target = $el
                break
            }
        }
        try { $child = $walker.GetFirstChild($el) } catch { $child = $null }
        while ($null -ne $child) {
            [void]$pending.Add($child)
            try { $child = $walker.GetNextSibling($child) } catch { break }
        }
    }
    if ($null -eq $target) {
        @{ ok = $false; error = "control not found: $Name" } | ConvertTo-Json -Compress
        exit 1
    }
    try {
        $inv = $target.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $inv.Invoke()
        @{ ok = $true; name = [string]$target.Current.Name; seen = $seen } | ConvertTo-Json -Compress
        exit 0
    } catch {
        Write-Trace "invoke fail $($_.Exception.Message)"
        @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
        exit 1
    }
}

# snapshot
try {
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
Write-Trace "walker"
$items = New-Object System.Collections.Generic.List[object]
$pending = New-Object System.Collections.ArrayList
[void]$pending.Add($root)
$seen = 0
while ($pending.Count -gt 0 -and $items.Count -lt 300 -and $seen -lt 2500) {
    $el = [System.Windows.Automation.AutomationElement]$pending[0]
    $pending.RemoveAt(0)
    $seen++
    $name = ""
    try { $name = [string]$el.Current.Name } catch { $name = "" }
    if (-not [string]::IsNullOrWhiteSpace($name) -and $name.Length -le 160) {
        try {
            $rect = $el.Current.BoundingRectangle
            $ctype = ""
            try { $ctype = [string]$el.Current.ControlType.ProgrammaticName } catch { $ctype = "" }
            if ($rect.Width -gt 0 -and $rect.Height -gt 0) {
                $items.Add([pscustomobject]@{
                    name = $name
                    type = ($ctype -replace "ControlType\.", "")
                    x    = [int]$rect.X
                    y    = [int]$rect.Y
                    w    = [int]$rect.Width
                    h    = [int]$rect.Height
                })
            }
        } catch {}
    }
    try { $child = $walker.GetFirstChild($el) } catch { Write-Trace "childfail $($_.Exception.Message)"; $child = $null }
    while ($null -ne $child) {
        [void]$pending.Add($child)
        try { $child = $walker.GetNextSibling($child) } catch { break }
    }
}
Write-Trace "walked $seen"
} catch {
  Write-Trace "ERR line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"
  throw
}

$plain = @()
foreach ($it in $items) { $plain += $it }
try {
    @{ ok = $true; seen = $seen; items = $plain } | ConvertTo-Json -Compress -Depth 4
} catch {
    Write-Trace "JSONERR $($_.Exception.Message)"
    $plain | ForEach-Object { "{0}`t{1}`t{2}`t{3}`t{4}`t{5}" -f $_.type, $_.x, $_.y, $_.w, $_.h, $_.name }
}
