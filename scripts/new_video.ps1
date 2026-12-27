<#
.SYNOPSIS
    Scaffolds a new isolated video folder under yt-coding/videos/ from _template/.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Slug,

    [ValidateSet('instagram', 'youtube-shorts', 'youtube')]
    [string]$Platform = 'instagram',

    [string]$Topic = 'TBD',
    [string]$Reference = 'TBD',
    [int]$DurationSec = 0,
    [string]$Language = 'English'
)

$ErrorActionPreference = 'Stop'

$rootDir = Split-Path -Parent $PSScriptRoot
$templateDir = Join-Path $rootDir '_template'
$videosDir = Join-Path $rootDir 'videos'

if (-not (Test-Path $templateDir)) {
    throw "Template directory not found: $templateDir"
}

$cleanSlug = ($Slug.ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim('-')
if ([string]::IsNullOrWhiteSpace($cleanSlug)) {
    throw "Slug '$Slug' produced an empty folder name after sanitization."
}

$datePrefix = Get-Date -Format 'yyyy-MM-dd'
$folderName = "${datePrefix}_${cleanSlug}"
$targetDir = Join-Path $videosDir $folderName

if (Test-Path $targetDir) {
    $stamp = Get-Date -Format 'HHmmss'
    $folderName = "${datePrefix}_${cleanSlug}_${stamp}"
    $targetDir = Join-Path $videosDir $folderName
}

New-Item -ItemType Directory -Path $videosDir -Force | Out-Null
Copy-Item -Path $templateDir -Destination $targetDir -Recurse -Force

$aspect = '9:16'
$resolution = '1080x1920'
$defaultDur = 30
if ($Platform -eq 'youtube') {
    $aspect = '16:9'
    $resolution = '1920x1080'
    $defaultDur = 60
}
if ($DurationSec -le 0) { $DurationSec = $defaultDur }

$replacements = @{
    '{{TOPIC}}'      = $Topic
    '{{REFERENCE}}'  = $Reference
    '{{PLATFORM}}'   = $Platform
    '{{ASPECT}}'     = $aspect
    '{{RESOLUTION}}' = $resolution
    '{{DURATION}}'   = "$DurationSec seconds"
    '{{LANGUAGE}}'   = $Language
    '{{CREATED}}'    = (Get-Date -Format 'yyyy-MM-dd')
    '{{SLUG}}'       = $folderName
}

foreach ($relPath in @('plan.md', 'research\rnd_brief.md', 'sources.md', 'licenses.md')) {
    $fullPath = Join-Path $targetDir $relPath
    if (Test-Path $fullPath) {
        $content = Get-Content -Path $fullPath -Raw -Encoding UTF8
        foreach ($kv in $replacements.GetEnumerator()) {
            $content = $content.Replace($kv.Key, $kv.Value)
        }
        Set-Content -Path $fullPath -Value $content -Encoding UTF8
    }
}

Write-Host "Created isolated video workspace: $targetDir" -ForegroundColor Green
Write-Host "Platform: $Platform | Aspect: $aspect ($resolution) | Target Duration: ${DurationSec}s" -ForegroundColor Cyan

