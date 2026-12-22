$ErrorActionPreference = "Stop"
$name = "PodRebalancer-CodexUsage"
if ((Get-TimeZone).Id -ne "Korea Standard Time") { throw "Check KST timezone" }
$python = (& python -c "import sys; print(sys.executable)").Trim()
$pythonw = Join-Path (Split-Path $python) "pythonw.exe"
if (!(Test-Path -LiteralPath $pythonw)) { throw "pythonw not found" }
$kubectl = (Get-Command kubectl.exe).Source
$folder = Join-Path $env:LOCALAPPDATA "JeongSoftware\PodRebalancer"
$script = Join-Path $folder "codex_snapshot.py"
$null = New-Item -ItemType Directory -Force -Path $folder
Copy-Item -LiteralPath "$PSScriptRoot\codex_snapshot.py" -Destination $script
$action = New-ScheduledTaskAction -Execute $pythonw -Argument ('-I -B "{0}" --publish "{1}"' -f $script,$kubectl)
$triggers = foreach ($at in "00:55","08:55","16:55") {
    New-ScheduledTaskTrigger -Daily -At $at
}
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Select-Object TaskName,State
