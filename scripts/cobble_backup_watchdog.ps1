#requires -Version 5.1
<#
Read-only, configuration-driven Cobble backup observer.
Archive payloads are never opened, hashed, hydrated or modified.
Provider sync metadata is not independent proof of recovery.
#>
[CmdletBinding()]
param(
    [string]$Config,
    [string]$StatusDirectory = (Join-Path $env:LOCALAPPDATA 'Cobble\backup-watchdog'),
    [datetime]$AsOf = (Get-Date),
    [switch]$SelfTest,
    [switch]$NoBalloon
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-CobbleCloudState {
    param([string]$Path)
    if (-not ('CobbleCloudFileStatus' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class CobbleCloudFileStatus {
    [StructLayout(LayoutKind.Sequential)]
    public struct FileTagInfo {
        public uint FileAttributes;
        public uint ReparseTag;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern SafeFileHandle CreateFile(
        string filename, uint access, uint share, IntPtr security,
        uint disposition, uint flags, IntPtr templateFile);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool GetFileInformationByHandleEx(
        SafeFileHandle handle, int infoClass, out FileTagInfo info, uint size);
    [DllImport("CldApi.dll")]
    static extern uint CfGetPlaceholderStateFromAttributeTag(
        uint attributes, uint reparseTag);

    public static string Check(string path) {
        using (SafeFileHandle h = CreateFile(
            path, 0x80, 7, IntPtr.Zero, 3, 0x00200000, IntPtr.Zero)) {
            if (h.IsInvalid) return "unknown-open-" + Marshal.GetLastWin32Error();
            FileTagInfo info;
            if (!GetFileInformationByHandleEx(h, 9, out info, 8))
                return "unknown-metadata-" + Marshal.GetLastWin32Error();
            uint state = CfGetPlaceholderStateFromAttributeTag(
                info.FileAttributes, info.ReparseTag);
            if (state == 0xffffffff) return "unknown-invalid";
            if ((state & 1) == 0) return "unknown-not-placeholder";
            return (state & 8) != 0 ? "synced" : "pending";
        }
    }
}
'@
    }
    try {
        return [CobbleCloudFileStatus]::Check($Path)
    } catch {
        return 'unknown-api-error'
    }
}

function Get-CobbleEvidence {
    param($Target, [datetime]$Day, [bool]$Latest, [string]$LocalDir)
    $date = $Day.ToString('yyyy-MM-dd')
    if ($Target.evidence.kind -eq 'success_log') {
        $logDir = Join-Path $LocalDir $Target.evidence.directory
        if (Test-Path -LiteralPath $logDir -PathType Container) {
            foreach ($log in @(Get-ChildItem -LiteralPath $logDir -Filter "backup-$date-*.log" -File)) {
                if (Select-String -LiteralPath $log.FullName -Pattern '^SUCCESS:' -Quiet) {
                    return 'confirmed'
                }
            }
        }
        return 'failed-or-missing'
    }
    if ($Target.evidence.kind -eq 'scheduled_task') {
        # Task Scheduler exposes the most recent run only. Do not infer
        # historical success from it, or from an archive's existence.
        if (-not $Latest) { return 'historical-not-available' }
        $task = Get-ScheduledTaskInfo -TaskName $Target.evidence.task_name
        if ($task.LastRunTime.Date -eq $Day.Date -and $task.LastTaskResult -eq 0) {
            return 'confirmed'
        }
        return 'failed-or-missing'
    }
    throw 'Unsupported evidence adapter'
}

function Get-CobbleTargetHealth {
    param($Target, [datetime]$Now, [scriptblock]$CloudReader, [scriptblock]$EvidenceReader)
    $alerts = [System.Collections.Generic.List[string]]::new()
    $pending = [System.Collections.Generic.List[string]]::new()
    $archives = [System.Collections.Generic.List[object]]::new()
    $localDir = [Environment]::ExpandEnvironmentVariables([string]$Target.local_directory)
    $cloudDir = [Environment]::ExpandEnvironmentVariables([string]$Target.cloud_directory)
    $first = [datetime]::ParseExact($Target.first_expected_date, 'yyyy-MM-dd',
        [Globalization.CultureInfo]::InvariantCulture)
    $nominal = [int]$Target.nominal_hour
    $grace = [int]$Target.grace_hours
    $localDays = [int]$Target.local_days
    $cloudDays = [int]$Target.cloud_days
    if ($Target.name -notmatch '^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$' -or
        $Target.archive_prefix -notmatch '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$' -or
        $nominal -lt 0 -or $nominal -gt 23 -or $grace -lt 1 -or $grace -gt 168 -or
        $localDays -lt 1 -or $localDays -gt 60 -or $cloudDays -lt $localDays -or $cloudDays -gt 365 -or
        $Target.cloud_provider -ne 'windows_cloud_files' -or
        $Target.evidence.kind -notin @('success_log', 'scheduled_task')) {
        throw 'Invalid watchdog target configuration'
    }
    if ($Target.evidence.kind -eq 'success_log' -and
        ($Target.evidence.directory -notmatch '^[A-Za-z0-9_-]+$')) {
        throw 'Invalid evidence log directory'
    }
    if ($Target.evidence.kind -eq 'scheduled_task' -and
        [string]::IsNullOrWhiteSpace($Target.evidence.task_name)) {
        throw 'Missing evidence task name'
    }
    if (-not (Test-Path -LiteralPath $localDir -PathType Container)) {
        $alerts.Add('Local backup directory unavailable')
    }
    if (-not (Test-Path -LiteralPath $cloudDir -PathType Container)) {
        $alerts.Add('Cloud backup directory unavailable')
    }
    $latest = $Now.Date
    if ($Now -lt $latest.AddHours($nominal)) { $latest = $latest.AddDays(-1) }
    if ($latest -lt $first) { $alerts.Add('No backup yet due in configured observation period') }

    # Enumerate expected days, not just files that happen to exist. This
    # detects holes in retained history even if both copies are missing.
    for ($i = 0; $i -lt $cloudDays; $i++) {
        $day = $latest.AddDays(-$i)
        if ($day -lt $first) { break }
        $date = $day.ToString('yyyy-MM-dd')
        $name = "$($Target.archive_prefix)-$date-full.tar.gz.age"
        $local = Join-Path $localDir $name
        $cloud = Join-Path $cloudDir $name
        $hasLocal = Test-Path -LiteralPath $local -PathType Leaf
        $hasCloud = Test-Path -LiteralPath $cloud -PathType Leaf
        $bytes = $null
        $sameLength = $null
        $evidence = 'outside-local-retention'
        if ($hasLocal) {
            $bytes = (Get-Item -LiteralPath $local).Length
            if ($bytes -le 0) { $alerts.Add("Empty local archive: $date") }
        } elseif ($i -lt $localDays) {
            $alerts.Add("Missing local backup: $date")
        }
        if ($i -lt $localDays) {
            try { $evidence = & $EvidenceReader $Target $day ($i -eq 0) $localDir }
            catch { $evidence = 'inspection-failed' }
            if ($evidence -ne 'confirmed' -and $evidence -ne 'historical-not-available') {
                $alerts.Add("Backup success evidence $($evidence): $date")
            }
        }

        $state = 'missing'
        if ($hasCloud) {
            $cloudBytes = (Get-Item -LiteralPath $cloud).Length
            if ($cloudBytes -le 0) { $alerts.Add("Empty cloud archive: $date") }
            if ($hasLocal) { $sameLength = ($cloudBytes -eq $bytes) }
            if ($sameLength -eq $false) {
                $state = 'size-mismatch'
            } else {
                try { $state = & $CloudReader $cloud }
                catch { $state = 'unknown-api-error' }
                if ([string]::IsNullOrWhiteSpace([string]$state)) { $state = 'unknown-empty' }
            }
        }
        $ageHours = ($Now - $day.AddHours($nominal)).TotalHours
        if ($state -eq 'size-mismatch') {
            $alerts.Add("Cloud copy has different length: $date")
        } elseif ($state -ne 'synced') {
            $message = "Cloud delivery unconfirmed ($state): $date"
            if ($ageHours -ge $grace) { $alerts.Add($message) }
            else { $pending.Add($message) }
        }
        $archives.Add([pscustomobject]@{
            date = $date
            file = $name
            local_bytes = $bytes
            cloud_state = [string]$state
            cloud_length_matches = $sameLength
            success_evidence = $evidence
        })
    }
    $status = if ($alerts.Count) { 'WARNING' } elseif ($pending.Count) { 'PENDING' } else { 'OK' }
    [pscustomobject]@{
        name = [string]$Target.name
        status = $status
        alerts = @($alerts.ToArray())
        pending = @($pending.ToArray())
        archives = @($archives.ToArray())
    }
}

function Get-CobbleWatchdogReport {
    param($Targets, [datetime]$Now, [scriptblock]$CloudReader, [scriptblock]$EvidenceReader)
    $results = @()
    $names = @{}
    foreach ($target in @($Targets)) {
        if ($null -eq $target -or $target.name -notmatch '^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$' -or
            $names.ContainsKey($target.name)) { throw 'Missing, invalid or duplicate target name' }
        $names[$target.name] = $true
        try {
            $results += Get-CobbleTargetHealth $target $Now $CloudReader $EvidenceReader
        } catch {
            $results += [pscustomobject]@{
                name = [string]$target.name
                status = 'WARNING'
                alerts = @('Target inspection failed: ' + $_.Exception.GetType().Name)
                pending = @()
                archives = @()
            }
        }
    }
    if ($results.Count -eq 0) { throw 'No targets configured' }
    $status = if (@($results | Where-Object status -eq 'WARNING').Count) { 'WARNING' }
              elseif (@($results | Where-Object status -eq 'PENDING').Count) { 'PENDING' }
              else { 'OK' }
    [pscustomobject]@{
        schema = 'cobble.backup-watchdog.v1'
        checked_at_local = $Now.ToString('o')
        status = $status
        qualification = 'Local file and sync-provider metadata only; no independent retrieval, decryption or restoration established'
        targets = @($results)
        alerts = @($results | ForEach-Object { $n = $_.name; $_.alerts | ForEach-Object { "$($n): $_" } })
    }
}

function Invoke-CobbleSelfTest {
    $root = Join-Path ([IO.Path]::GetTempPath()) ('cobble-watchdog-' + [guid]::NewGuid().ToString('N'))
    $now = [datetime]'2026-12-05T07:00:00'
    $states = @{}
    $targets = @()
    try {
        foreach ($prefix in @('alpha','beta')) {
            $local = Join-Path $root "$prefix-local"
            $cloud = Join-Path $root "$prefix-cloud"
            New-Item -ItemType Directory -Path (Join-Path $local 'logs'), $cloud -Force | Out-Null
            $target = [pscustomobject]@{
                name = $prefix; archive_prefix = $prefix
                local_directory = $local; cloud_directory = $cloud
                first_expected_date = '2026-12-03'; nominal_hour = 1
                grace_hours = 24; local_days = 3; cloud_days = 3
                cloud_provider = 'windows_cloud_files'
                evidence = [pscustomobject]@{kind='success_log';directory='logs'}
            }
            $targets += $target
            foreach ($i in 0..2) {
                $date = $now.Date.AddDays(-$i).ToString('yyyy-MM-dd')
                $name = "$prefix-$date-full.tar.gz.age"
                Set-Content -LiteralPath (Join-Path $local $name) -Value 'fixture'
                Set-Content -LiteralPath (Join-Path $cloud $name) -Value 'fixture'
                Set-Content -LiteralPath (Join-Path $local "logs/backup-$date-010001.log") -Value 'SUCCESS: fixture'
                $states[$name] = 'synced'
            }
        }
        $reader = { param($path) $states[[IO.Path]::GetFileName($path)] }
        $evidence = { param($t,$d,$l,$p) Get-CobbleEvidence $t $d $l $p }
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if ($r.status -ne 'OK' -or @($r.targets | Where-Object status -ne 'OK').Count) { throw 'Clean fixture failed' }
        # Exercise the installed wrapper's actual invocation: a fresh process,
        # no -Config argument, with a config beside the copied script.
        $child = Join-Path $root 'watchdog.ps1'
        Copy-Item -LiteralPath $PSCommandPath -Destination $child
        $childTarget = $targets[0] | ConvertTo-Json -Depth 5 | ConvertFrom-Json
        $childTarget.local_days = 1
        $childTarget.cloud_days = 1
        [pscustomobject]@{
            schema = 'cobble.backup-watchdog.config.v1'
            targets = @($childTarget)
        } | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath (Join-Path $root 'backup-watchdog-targets.json') -Encoding UTF8
        $childReports = Join-Path $root 'child-reports'
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $child -StatusDirectory $childReports -AsOf '2026-12-05T07:00:00' -NoBalloon
        if ($LASTEXITCODE -ne 0) { throw 'Default config invocation failed' }
        $childReport = Get-Content -LiteralPath (Join-Path $childReports 'latest.json') -Raw | ConvertFrom-Json
        if ($childReport.status -ne 'PENDING' -or $childReport.targets.Count -ne 1 -or
            $childReport.targets[0].name -ne 'alpha' -or
            $childReport.targets[0].archives[0].cloud_state -ne 'unknown-not-placeholder') {
            throw 'Default config invocation produced unexpected report'
        }
        foreach ($prefix in @('alpha','beta')) { $states["$prefix-2026-12-05-full.tar.gz.age"] = 'pending' }
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if ($r.status -ne 'PENDING' -or @($r.targets | Where-Object status -ne 'PENDING').Count) { throw 'Symmetrical pending failed' }
        $states['alpha-2026-12-04-full.tar.gz.age'] = 'pending'
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if ($r.status -ne 'WARNING' -or $r.targets[0].status -ne 'WARNING' -or $r.targets[1].status -ne 'PENDING') { throw 'Overdue fixture failed' }
        $states['alpha-2026-12-04-full.tar.gz.age'] = 'synced'
        Remove-Item -LiteralPath (Join-Path $targets[1].local_directory 'beta-2026-12-05-full.tar.gz.age')
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if ($r.targets[1].status -ne 'WARNING' -or -not ($r.targets[1].alerts -match 'Missing local backup')) { throw 'Missing local fixture failed' }
        Set-Content -LiteralPath (Join-Path $targets[0].cloud_directory 'alpha-2026-12-05-full.tar.gz.age') -Value 'different length'
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if ($r.targets[0].status -ne 'WARNING' -or -not ($r.targets[0].alerts -match 'different length')) { throw 'Size mismatch fixture failed' }
        # Retained cloud-only records are checked, but their lengths cannot
        # be compared with a local archive that has been pruned.
        $targets[0].local_days = 1
        Remove-Item -LiteralPath (Join-Path $targets[0].local_directory 'alpha-2026-12-03-full.tar.gz.age')
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if ($null -ne $r.targets[0].archives[2].cloud_length_matches) { throw 'Invented length comparison' }
        Remove-Item -LiteralPath (Join-Path $targets[0].cloud_directory 'alpha-2026-12-03-full.tar.gz.age')
        $r = Get-CobbleWatchdogReport $targets $now $reader $evidence
        if (-not ($r.targets[0].alerts -match '2026-12-03')) { throw 'Missing historical cloud fixture failed' }
        $plain = Join-Path $root 'plain.txt'
        Set-Content -LiteralPath $plain -Value 'fixture'
        if ((Get-CobbleCloudState $plain) -ne 'unknown-not-placeholder') { throw 'Native cloud API fixture failed' }
        Write-Output 'SHARED BACKUP WATCHDOG SELF-TEST PASS'
    } finally {
        Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($SelfTest) { Invoke-CobbleSelfTest; exit 0 }

try {
    # Windows PowerShell 5.1 may not populate PSScriptRoot during parameter binding.
    if (-not $PSBoundParameters.ContainsKey('Config')) {
        $Config = Join-Path $PSScriptRoot 'backup-watchdog-targets.json'
    }
    $configuration = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
    if ($configuration.schema -ne 'cobble.backup-watchdog.config.v1') { throw 'Unsupported configuration schema' }
    $reader = { param($path) Get-CobbleCloudState $path }
    $evidence = { param($t,$d,$l,$p) Get-CobbleEvidence $t $d $l $p }
    $report = Get-CobbleWatchdogReport $configuration.targets $AsOf $reader $evidence
} catch {
    $report = [pscustomobject]@{
        schema = 'cobble.backup-watchdog.v1'
        checked_at_local = $AsOf.ToString('o')
        status = 'WARNING'
        qualification = 'Watchdog inspection failed; no recovery established'
        targets = @()
        alerts = @('Watchdog configuration or inspection failed: ' + $_.Exception.GetType().Name)
    }
}
New-Item -ItemType Directory -Path $StatusDirectory -Force | Out-Null
$encoded = $report | ConvertTo-Json -Depth 9 -Compress
$latestPath = Join-Path $StatusDirectory 'latest.json'
Set-Content -LiteralPath $latestPath -Value $encoded -Encoding UTF8
Add-Content -LiteralPath (Join-Path $StatusDirectory 'history.jsonl') -Value $encoded -Encoding UTF8
Write-Output ("Cobble backup watchdog: " + $report.status)
foreach ($target in $report.targets) { Write-Output ("  " + $target.name + ": " + $target.status) }
foreach ($warning in $report.alerts) { Write-Warning $warning }
if ($report.status -eq 'WARNING') { exit 2 }
# PENDING is a reported state, not a process failure; existing wrapper
# accepts 0 and 2, and the sender must render PENDING explicitly.
exit 0
