param([switch]$NoStartup)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'Programs\MADE90 Lighting Studio'
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw | ConvertFrom-Json
if ($manifest.version -notmatch '^\d+\.\d+\.\d+$') {throw 'Invalid release version'}
$target = Join-Path $root ('v'+$manifest.version)
$required = @('MADE90-Lighting.exe','MADE90-Panel.exe','made90ctl.exe','Update.ps1','README.md','LICENSE')
$shell = New-Object -ComObject WScript.Shell
function Set-Shortcut($path, $program, $arguments) {
    $link=$shell.CreateShortcut($path)
    $link.TargetPath=$program
    $link.Arguments=$arguments
    $link.WorkingDirectory=$target
    $link.Save()
}
function Confirm-Payload($dir) {
    foreach ($name in $required) {
        $expected=$manifest.files.PSObject.Properties[$name]
        if (!$expected -or (Get-FileHash -LiteralPath (Join-Path $dir $name)).Hash -ne $expected.Value) {
            throw "Release verification failed for $name"
        }
    }
}
function Install-Payload($previous) {
    $canonical=Join-Path $root ('v'+$manifest.version)
    $destination=$canonical
    if ($previous -and $previous.version -eq $manifest.version -and $previous.path) {
        $prior=[IO.Path]::GetFullPath($previous.path)
        if ([IO.Path]::GetDirectoryName($prior) -eq $root -and
            [IO.Path]::GetFileName($prior) -match ('^'+[regex]::Escape('v'+$manifest.version)+'(-repair-[a-f0-9]{32})?$')) {
            $destination=$prior
        }
    }
    if (Test-Path -LiteralPath $destination) {
        try {Confirm-Payload $destination; return $destination}
        catch {$destination=$canonical+'-repair-'+[guid]::NewGuid().ToString('N')}
    }
    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $stage=New-Item -ItemType Directory -Path (Join-Path $root ('stage-'+[guid]::NewGuid().ToString('N')))
    try {
        foreach ($name in $required) {Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $stage.FullName}
        Confirm-Payload $stage.FullName
        [IO.Directory]::Move($stage.FullName,$destination)
    } finally {
        if ([IO.Path]::GetDirectoryName($stage.FullName) -eq $root -and $stage.Name -match '^stage-[a-f0-9]{32}$' -and (Test-Path -LiteralPath $stage.FullName)) {
            Remove-Item -LiteralPath $stage.FullName -Recurse -Force
        }
    }
    return $destination
}
$mutex=New-Object System.Threading.Mutex($false,'Local\MADE90.Lighting.Install')
if (!$mutex.WaitOne(0)) {throw 'Another installation is active.'}
try {
    Confirm-Payload $PSScriptRoot
    $record=Join-Path $root 'installed.json'
    $firstInstall=!(Test-Path -LiteralPath $record)
    if (!$firstInstall) {
        $previous=Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
        if ([version]$previous.version -gt [version]$manifest.version) {throw 'A newer version is already installed.'}
    }
    $target=Install-Payload $previous
    $engine=Join-Path $target 'MADE90-Lighting.exe'
    $panel=Join-Path $target 'MADE90-Panel.exe'
    $menu=Join-Path ([Environment]::GetFolderPath('Programs')) 'MADE90 Lighting Studio'
    New-Item -ItemType Directory -Path $menu -Force | Out-Null
    $old=@(Get-Process -Name 'MADE90-Lighting' -ErrorAction SilentlyContinue | Where-Object {$_.SessionId -eq (Get-Process -Id $PID).SessionId})
    if ($old.Count) {
        Start-Process -FilePath $engine -ArgumentList '--stop' -WindowStyle Hidden -Wait
        foreach ($p in $old) {if (!$p.HasExited -and !$p.WaitForExit(12000)) {throw 'Close the previous lighting controller and retry.'}}
    }
    $previousPanels=@(Get-Process -Name 'MADE90-Panel' -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and $_.Path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase) -and $_.Path -ne $panel -and $_.MainWindowHandle -ne 0
    })
    $previousPanels | ForEach-Object {$null=$_.CloseMainWindow()}
    $startup=Join-Path ([Environment]::GetFolderPath('Startup')) 'MADE90 Lighting Studio.lnk'
    if ($NoStartup) {
        if (Test-Path -LiteralPath $startup) {Remove-Item -LiteralPath $startup}
    } elseif ($firstInstall -or (Test-Path -LiteralPath $startup)) {
        Set-Shortcut $startup $engine ''
    }
    Set-Shortcut (Join-Path $menu 'MADE90 Lighting Studio.lnk') $panel ''
    $ps=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    Set-Shortcut (Join-Path $menu 'Check for updates.lnk') $ps ('-NoProfile -ExecutionPolicy Bypass -File "'+(Join-Path $target 'Update.ps1')+'"')
    $tempRecord=$record+'.tmp'
    [IO.File]::WriteAllText($tempRecord,(@{version=$manifest.version;path=$target}|ConvertTo-Json))
    if (Test-Path -LiteralPath $record) {
        [IO.File]::Replace($tempRecord,$record,($record+'.bak'))
    } else {[IO.File]::Move($tempRecord,$record)}
    Start-Process -FilePath $engine -WindowStyle Hidden
    if ($previousPanels.Count) {Start-Process -FilePath $panel}
    Write-Output "Installed v$($manifest.version) in $target"
} finally {$mutex.ReleaseMutex();$mutex.Dispose()}
