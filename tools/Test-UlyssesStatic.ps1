[CmdletBinding()]
param(
    [string]$ModRoot = (Join-Path $PSScriptRoot '..\mod\2985041246'),
    [string]$ReferenceGameRoot,
    [string]$BaselineRoot
)

$ErrorActionPreference = 'Stop'
$scriptHost = if ($PSVersionTable.PSEdition -eq 'Core') { Join-Path $PSHOME 'pwsh.exe' } else { Join-Path $PSHOME 'powershell.exe' }
if (-not (Test-Path -LiteralPath $scriptHost -PathType Leaf)) { throw "Could not locate the current PowerShell host executable: $scriptHost" }
$validator = Join-Path $PSScriptRoot 'Validate-UlyssesMap.ps1'
$arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $validator, '-ModRoot', $ModRoot, '-Json')
if ($ReferenceGameRoot) { $arguments += @('-ReferenceGameRoot', $ReferenceGameRoot) }
$jsonText = (& $scriptHost @arguments | Out-String)
$validatorExitCode = $LASTEXITCODE
if ($validatorExitCode -ne 0) {
    Write-Error "Static map validator exited with code $validatorExitCode.`n$jsonText"
    exit $validatorExitCode
}
$report = $jsonText | ConvertFrom-Json

$failures = New-Object System.Collections.Generic.List[string]
foreach ($property in @(
    @{ Name = 'Errors'; Expected = 0 },
    @{ Name = 'UnassignedNonLakeLandDefinitions'; Expected = 0 },
    @{ Name = 'ExtraRasterColors'; Expected = 0 },
    @{ Name = 'OutOfBoundsBuildingCoordinates'; Expected = 0 },
    @{ Name = 'InvalidBuildingProvinceAssociations'; Expected = 0 },
    @{ Name = 'OutOfBoundsUnitStackCoordinates'; Expected = 0 }
)) {
    $actual = [int]$report.Summary.($property.Name)
    if ($actual -ne $property.Expected) {
        [void]$failures.Add("$($property.Name) expected $($property.Expected), got $actual")
    }
}

$continuationEvent = Join-Path $ModRoot 'events\ac_world_events.txt'
$outcomeEffect = Join-Path $ModRoot 'common\scripted_effects\ac_campaign_effects.txt'
$belkaEvents = Join-Path $ModRoot 'events\Belka.txt'
$wonFocus = Join-Path $ModRoot 'common\national_focus\BLK_war_won.txt'
if (-not (Test-Path -LiteralPath $continuationEvent -PathType Leaf)) {
    [void]$failures.Add('events/ac_world_events.txt is missing')
} else {
    $worldEventText = Get-Content -LiteralPath $continuationEvent -Raw
    if ($worldEventText -match '(?s)id\s*=\s*world_event\.2.*?country_event\s*=\s*\{\s*id\s*=\s*ac_continuation\.1') {
        [void]$failures.Add('world_event.2 still dispatches ac_continuation.1')
    }
    if ($worldEventText -notmatch '(?s)id\s*=\s*world_event\.2.*?hidden\s*=\s*yes') {
        [void]$failures.Add('world_event.2 is not a hidden retired demo popup')
    }
}
if (-not (Test-Path -LiteralPath $outcomeEffect -PathType Leaf)) {
    [void]$failures.Add('ac_campaign_effects.txt is missing')
} elseif ((Get-Content -LiteralPath $outcomeEffect -Raw) -notmatch '(?s)ac_dispatch_belkan_war_outcome\s*=\s*\{.*?set_global_flag\s*=\s*ac_continuation_active.*?id\s*=\s*ac_continuation\.1') {
    [void]$failures.Add('ac_dispatch_belkan_war_outcome does not hand off through ac_continuation.1')
}
foreach ($scheduled in @($belkaEvents, $wonFocus)) {
    if ((Test-Path -LiteralPath $scheduled -PathType Leaf) -and ((Get-Content -LiteralPath $scheduled -Raw) -match 'id\s*=\s*world_event\.2')) {
        [void]$failures.Add("$(Split-Path -Leaf $scheduled) still schedules world_event.2")
    }
}

$report.Summary.PSObject.Properties | ForEach-Object { '{0}={1}' -f $_.Name, $_.Value }
if ($report.Warnings.Count -gt 0) {
    Write-Output 'WARNINGS:'
    $report.Warnings | ForEach-Object { "- $_" }
}
if ($report.Notes.Count -gt 0) {
    Write-Output 'NOTES:'
    $report.Notes | ForEach-Object { "- $_" }
}
if ($failures.Count -gt 0) {
    Write-Error ("Static regression checks failed:`n- " + ($failures -join "`n- "))
    exit 1
}

$belkanLocalization = Join-Path $ModRoot 'localisation\english\country_BLK_continuation_l_english.yml'
if (Test-Path -LiteralPath $belkanLocalization -PathType Leaf) {
    $bytes = [IO.File]::ReadAllBytes($belkanLocalization)
    if ($bytes.Length -lt 3 -or $bytes[0] -ne 0xEF -or $bytes[1] -ne 0xBB -or $bytes[2] -ne 0xBF) {
        Write-Error "Belkan continuation localization is missing a UTF-8 BOM: $belkanLocalization"
        exit 1
    }
} else {
    Write-Error "Belkan continuation localization is missing: $belkanLocalization"
    exit 1
}

$referenceValidator = Join-Path $PSScriptRoot 'Validate-UlyssesReferences.ps1'
$referenceJson = (& $scriptHost -NoProfile -ExecutionPolicy Bypass -File $referenceValidator -ModRoot $ModRoot -Json | Out-String)
$referenceExitCode = $LASTEXITCODE
if ($referenceExitCode -ne 0) {
    Write-Error "Reference validator exited with code $referenceExitCode.`n$referenceJson"
    exit $referenceExitCode
}
$referenceReport = $referenceJson | ConvertFrom-Json
Write-Output "Reference audit: $($referenceReport.Summary.FocusDefinitions) focus definitions, $($referenceReport.Summary.EventDefinitions) event definitions, $($referenceReport.Summary.Warnings) warnings."
foreach ($property in @('DuplicateEventDefinitions', 'MalformedEventReferences')) {
    if ([int]$referenceReport.Summary.$property -ne 0) {
        Write-Error "Reference audit regression: $property expected 0, got $($referenceReport.Summary.$property)."
        exit 1
    }
}

$technologyValidator = Join-Path $PSScriptRoot 'Validate-UlyssesTechnologies.ps1'
$technologyJson = (& $scriptHost -NoProfile -ExecutionPolicy Bypass -File $technologyValidator -ModRoot $ModRoot -Json | Out-String)
$technologyExitCode = $LASTEXITCODE
if ($technologyExitCode -ne 0) {
    Write-Error "Technology validator exited with code $technologyExitCode.`n$technologyJson"
    exit $technologyExitCode
}
$technologyReport = $technologyJson | ConvertFrom-Json
Write-Output "Technology audit: $($technologyReport.Summary.DateLiterals) date literals, $($technologyReport.Summary.StartYearLiterals) start years, $($technologyReport.Summary.Warnings) warnings."

$definesFile = Join-Path $ModRoot 'common\defines\ac_defines.lua'
if (-not (Test-Path -LiteralPath $definesFile -PathType Leaf)) {
    Write-Error "Campaign defines file is missing: $definesFile"
    exit 1
}
$definesText = Get-Content -LiteralPath $definesFile -Raw
if ($definesText -notmatch '(?m)^\s*NDefines\.NGame\.END_DATE\s*=\s*"2066\.1\.1\.1"\s*$') {
    Write-Error 'Campaign end boundary must be 2066.1.1.1 so the inclusive 2065-12-31 cutoff remains playable.'
    exit 1
}
Write-Output 'Campaign horizon: END_DATE=2066.1.1.1 (permits through 2065-12-31).'

if ($BaselineRoot) {
    if (-not $ReferenceGameRoot) {
        Write-Error 'BaselineRoot requires ReferenceGameRoot for the no-vanilla-assets audit.'
        exit 1
    }
    $vanillaValidator = Join-Path $PSScriptRoot 'Validate-NoVanillaAssets.ps1'
    Write-Output 'No-vanilla-assets audit:'
    & $scriptHost -NoProfile -ExecutionPolicy Bypass -File $vanillaValidator -ModRoot $ModRoot -ReferenceGameRoot $ReferenceGameRoot -BaselineRoot $BaselineRoot
    $vanillaExitCode = $LASTEXITCODE
    if ($vanillaExitCode -ne 0) {
        Write-Error "No-vanilla-assets validator exited with code $vanillaExitCode."
        exit $vanillaExitCode
    }
}

$previousBytecodeSetting = $env:PYTHONDONTWRITEBYTECODE
try {
$env:PYTHONDONTWRITEBYTECODE = '1'
$pathPython = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$pythonHost = if ($pathPython) {
    $pathPython.Source
} elseif ($env:OS -eq 'Windows_NT' -and (Get-Command py -CommandType Application -ErrorAction SilentlyContinue)) {
    (Get-Command py -CommandType Application | Select-Object -First 1).Source
} else {
    throw 'Could not locate Python for aftermath contract checks.'
}
Write-Output "Python contract host: $pythonHost"
Write-Output 'Ustio continuity: offline chronology and scaffold checks'
& $pythonHost (Join-Path $PSScriptRoot 'Test-UstioContinuity.py') --mod-root $ModRoot
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Ustio continuity contract checks failed.'
    exit $LASTEXITCODE
}
Write-Output 'The Peace We Inherit: offline transition and content checks'
& $pythonHost (Join-Path $PSScriptRoot 'Test-PeaceWeInherit.py') --mod-root $ModRoot
$aftermathExitCode = $LASTEXITCODE
if ($aftermathExitCode -ne 0) {
    Write-Error "Aftermath contract checks failed with exit code $aftermathExitCode."
    exit $aftermathExitCode
}
& $pythonHost (Join-Path $PSScriptRoot 'Test-UseaActors.py') --mod-root $ModRoot; if ($LASTEXITCODE -ne 0) { Write-Error 'Usea actor contract checks failed.'; exit $LASTEXITCODE }
& $pythonHost (Join-Path $PSScriptRoot 'Test-StrangerealProjects.py') --mod-root $ModRoot; if ($LASTEXITCODE -ne 0) { Write-Error 'Strangereal special project checks failed.'; exit 1 }

& $pythonHost (Join-Path $PSScriptRoot 'usea_depth\run_checks.py'); if ($LASTEXITCODE -ne 0) { Write-Error 'Usea Depth checks failed.'; exit 1 }
& $pythonHost (Join-Path $PSScriptRoot 'Test-WritingStyle.py') --mod-root $ModRoot; if ($LASTEXITCODE -ne 0) { Write-Error 'Writing-style checks failed (docs/WRITING_STYLE.md).'; exit 1 }
$startupArguments = @((Join-Path $PSScriptRoot 'Test-VanillaStartupHazards.py'), '--mod-root', $ModRoot)
if ($ReferenceGameRoot) { $startupArguments += @('--reference-game-root', $ReferenceGameRoot) }
& $pythonHost @startupArguments; if ($LASTEXITCODE -ne 0) { Write-Error 'Vanilla startup hazard checks failed.'; exit 1 }
# Script classes the 28 November 2026 native error.log blamed on the mod (same optional reference root).
$startupArguments[0] = Join-Path $PSScriptRoot 'native_logs/test_native_logs.py'
& $pythonHost @startupArguments; if ($LASTEXITCODE -ne 0) { Write-Error 'Native log regression checks failed.'; exit 1 }
# The 1.19 port invariants (parser-rejected script forms, doctrine IDs, sea-terrain
# dominance, the energy resource) were previously run only by Run-UlyssesCampaignChecks.ps1.
& $pythonHost (Join-Path $PSScriptRoot 'Test-NativeCompatibilityContracts.py') --mod-root $ModRoot; if ($LASTEXITCODE -ne 0) { Write-Error 'Native compatibility contract checks failed.'; exit 1 }
# Country, strategic-region and item captions that replaced raw keys, empty values and literal "xxx".
& $pythonHost (Join-Path $PSScriptRoot 'world_presentation/run_checks.py') --mod-root $ModRoot; if ($LASTEXITCODE -ne 0) { Write-Error 'World presentation caption checks failed.'; exit 1 }
# Restored 1973-2004 land research tree (tools/land_program/build_era1991.py): generated
# files, the pre-restoration capture invariant, the ledger and every land technology reference.
foreach ($landCheck in @(
    @{ Script = 'land_program/build_era1991.py'; Arguments = @('--check'); Reference = $false },
    @{ Script = 'land_program/era1991_baseline.py'; Arguments = @('--check'); Reference = $true },
    @{ Script = 'land_program/era1991_ledger.py'; Arguments = @('--check'); Reference = $false },
    @{ Script = 'Test-LandTreeReferences.py'; Arguments = @('--mod-root', $ModRoot); Reference = $true }
)) {
    $landArguments = @((Join-Path $PSScriptRoot $landCheck.Script)) + $landCheck.Arguments
    if ($ReferenceGameRoot -and $landCheck.Reference) { $landArguments += @('--reference-game-root', $ReferenceGameRoot) }
    & $pythonHost @landArguments; if ($LASTEXITCODE -ne 0) { Write-Error "Restored land tree check failed: $($landCheck.Script)"; exit 1 }
}

Write-Output 'Usean Continental War: offline transition and content checks'
& $pythonHost (Join-Path $PSScriptRoot 'Test-ContinentalWar.py') --mod-root $ModRoot
$continentalExitCode = $LASTEXITCODE
if ($continentalExitCode -ne 0) {
    Write-Error "Continental War contract checks failed with exit code $continentalExitCode."
    exit $continentalExitCode
}

Write-Output 'Expanded AC04/AC5 campaigns: actual-script offline contracts'
& $pythonHost (Join-Path $PSScriptRoot 'ac_campaigns\test_campaigns.py')
if ($LASTEXITCODE -ne 0) { Write-Error 'Expanded AC04/AC5 contract checks failed.'; exit $LASTEXITCODE }
Write-Output 'Usean rebellion: offline contract checks'
& $pythonHost (Join-Path $PSScriptRoot 'Test-UseanRebellion.py') --mod-root $ModRoot
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Usean rebellion contract checks failed.'
    exit $LASTEXITCODE
}
& $pythonHost (Join-Path $PSScriptRoot 'Test-HistoryDataCleanup.py') --mod-root $ModRoot
if ($LASTEXITCODE -ne 0) {
    Write-Error 'History data cleanup checks failed.'
    exit $LASTEXITCODE
}

& $pythonHost (Join-Path $PSScriptRoot 'pr_scan.py') --self-test
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Pull request scan self-test failed.'
    exit $LASTEXITCODE
}

Write-Output 'Focus art and Economy Dashboard visual contract audit'
& $pythonHost (Join-Path $PSScriptRoot 'audit_visual_dependencies.py') --mod-root $ModRoot
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Focus/economy artwork contract audit failed.'
    exit 1
}

Write-Output 'Visual scrub news-picture regressions'
& $pythonHost (Join-Path $PSScriptRoot 'Test-VisualScrub.py')
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Visual scrub news-picture regressions failed.'
    exit 1
}

Write-Output 'Vanilla visual scrub contract'
& $pythonHost (Join-Path $PSScriptRoot 'visual_scrub/build_fallthroughs.py') --check
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Vanilla visual scrub contract failed.'
    exit 1
}

Write-Output 'Static regression checks passed.'
exit 0
} finally {
    $env:PYTHONDONTWRITEBYTECODE = $previousBytecodeSetting
}
