# Exercise payload staging in a temporary folder without touching shortcuts or processes.
$ErrorActionPreference='Stop'
$source=Join-Path $PSScriptRoot '..\packaging\Install.ps1'
$tokens=$null
$errors=$null
$tree=[Management.Automation.Language.Parser]::ParseFile((Resolve-Path $source),[ref]$tokens,[ref]$errors)
if ($errors) {throw $errors[0]}
$definitions=$tree.FindAll({param($node)
    $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -in @('Install-Payload','Confirm-Payload')
},$true)
$tempRoot=[IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
$test=New-Item -ItemType Directory -Path (Join-Path $tempRoot ('MADE90-test-'+[guid]::NewGuid().ToString('N')))
try {
    $root=Join-Path $test.FullName 'Programs'
    $required=@('example.bin')
    $sample=Join-Path $test.FullName $required[0]
    [IO.File]::WriteAllText($sample,'test payload')
    $digest=(Get-FileHash $sample).Hash
    $manifest=[pscustomobject]@{version='1.0.1';files=[pscustomobject]@{'example.bin'=$digest}}
    $library=Join-Path $test.FullName 'functions.ps1'
    [IO.File]::WriteAllText($library,($definitions.Extent.Text -join [Environment]::NewLine))
    . $library
    $first=Install-Payload $null
    if ($first -ne (Join-Path $root 'v1.0.1')) {throw 'Incorrect first install path'}
    Remove-Item -LiteralPath (Join-Path $first $required[0])
    $record=[pscustomobject]@{version=$manifest.version;path=$first}
    $repair=Install-Payload $record
    if ($first -eq $repair) {throw 'Damaged install reused'}
    Confirm-Payload $repair
    $record.path=$repair
    if ((Install-Payload $record) -ne $repair) {throw 'Repaired installation was not reused'}
    Write-Output 'First install, missing file repair, and repeat repair OK'
} finally {
    if ([IO.Path]::GetDirectoryName($test.FullName) -eq $tempRoot -and $test.Name -match '^MADE90-test-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $test.FullName -Recurse -Force
    }
}
