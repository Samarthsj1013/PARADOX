$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$directory = Join-Path (Get-Location) 'data\raw\uci'
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$destination = Join-Path $directory 'online_retail_ii.zip'
$temporary = Join-Path $directory ('download-' + [guid]::NewGuid().ToString() + '.partial')
if (Test-Path -LiteralPath $destination) { throw 'Raw archive already exists; refusing to overwrite it.' }
try {
    Invoke-WebRequest -UseBasicParsing -Uri 'https://archive.ics.uci.edu/static/public/502/online%2Bretail%2Bii.zip' -OutFile $temporary
    Move-Item -LiteralPath $temporary -Destination $destination
    $sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $destination).Hash.ToLowerInvariant()
    $record = @{ source_url = 'https://archive.ics.uci.edu/static/public/502/online%2Bretail%2Bii.zip'; retrieved_at_utc = [DateTime]::UtcNow.ToString('o'); sha256 = $sha; license = 'CC BY 4.0' }
    $record | ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $directory 'source.json')
    Write-Output "UCI archive SHA-256: $sha"
} finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
}
