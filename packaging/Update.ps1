$ErrorActionPreference='Stop'
$latest=Invoke-RestMethod 'https://api.github.com/repos/Yaolo86/made90-lighting-studio/releases/latest' -Headers @{'User-Agent'='MADE90-Lighting-Studio'}
if ($latest.tag_name -notmatch '^v(\d+\.\d+\.\d+)$') {throw 'Unsupported release tag'}
$version=$Matches[1]
$record=Join-Path $env:LOCALAPPDATA 'Programs\MADE90 Lighting Studio\installed.json'
if (Test-Path -LiteralPath $record) {
    $installed=Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
    if ([version]$installed.version -ge [version]$version) {Write-Output "Already up to date: v$($installed.version)";return}
}
$name="MADE90-Lighting-Studio-v$version-Windows-x64.zip"
$asset=@($latest.assets | Where-Object name -eq $name)
if ($asset.Count -ne 1 -or $asset[0].digest -notmatch '^sha256:([0-9a-fA-F]{64})$') {throw 'Missing release archive or GitHub asset digest'}
$digest=$Matches[1]
$tempRoot=[IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
$stage=New-Item -ItemType Directory -Path (Join-Path $tempRoot ('MADE90-update-'+[guid]::NewGuid().ToString('N')))
try {
    $zip=Join-Path $stage.FullName $name
    Invoke-WebRequest -UseBasicParsing -Uri $asset[0].browser_download_url -OutFile $zip
    if ((Get-FileHash -LiteralPath $zip).Hash -ne $digest) {throw 'Download verification failed'}
    Expand-Archive -LiteralPath $zip -DestinationPath $stage.FullName
    & (Join-Path $stage.FullName 'Install.ps1')
} finally {
    if ([IO.Path]::GetDirectoryName($stage.FullName) -eq $tempRoot -and $stage.Name -match '^MADE90-update-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $stage.FullName -Recurse -Force
    }
}
