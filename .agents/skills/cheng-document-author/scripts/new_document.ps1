param(
    [Parameter(Mandatory = $true)]
    [string]$Title,

    [string]$OutDir = (Get-Location).Path,

    [switch]$Force
)

$safeTitle = ($Title -replace "\s+", "_") -replace "[^A-Za-z0-9_]", ""
if ($safeTitle -eq "") {
    throw "Title must contain at least one letter or digit."
}

$path = Join-Path $OutDir ("D_" + $safeTitle + ".txt")
if ((Test-Path -LiteralPath $path) -and -not $Force) {
    throw "File already exists: $path. Use -Force to overwrite."
}

$stamp = Get-Date -Format "yyyyMMddHHmmss"
$content = @"
D_$safeTitle.$stamp;
G:T='$safeTitle',
dT=0,
Vw=drag?Vw-(lMx-Mx)/4!Vw,
Vo=drag?Vo+(lMy-My)/4!Vo;
F:Scene=Dot*-24*.3u*v±.5*7a;
http://localhost/eddie/V.html
"@

Set-Content -LiteralPath $path -Value $content -Encoding UTF8
Write-Output $path
