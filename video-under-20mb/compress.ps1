[CmdletBinding(PositionalBinding = $false)]
param(
    [ValidateSet('Manual', 'Recent')]
    [string]$Mode = 'Manual',
    [string]$SettingsPath,
    [string]$HomeDir,
    [switch]$InitSettings,
    [Parameter(ValueFromRemainingArguments)]
    [string[]]$InputPaths
)

$ErrorActionPreference = 'Stop'
if (-not $HomeDir) { $HomeDir = $PSScriptRoot }
$invariant = [Globalization.CultureInfo]::InvariantCulture
$extensions = @('.mp4', '.mov', '.mkv', '.avi', '.webm', '.m4v', '.mts', '.m2ts')
$generatedName = '\.under[0-9]+(?:\.[0-9]+)?mb(?:\.[0-9]+)?\.mp4$'

function Resolve-ToolPath([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { throw 'Folder paths must not be blank.' }
    if (-not [IO.Path]::IsPathRooted($Path)) { $Path = Join-Path $HomeDir $Path }
    return [IO.Path]::GetFullPath($Path)
}

function Get-Setting($Object, [string]$Name, $Default) {
    $property = $Object.PSObject.Properties[$Name]
    if ($property) {
        if ($null -eq $property.Value) { throw "Setting $Name must have a value." }
        return $property.Value
    }
    return $Default
}

function Get-PositiveNumber($Value, [string]$Name) {
    $valueText = [Convert]::ToString($Value, $invariant)
    $number = [decimal]0
    if (-not [decimal]::TryParse($valueText, [Globalization.NumberStyles]::Float, $invariant, [ref]$number) -or $number -le 0) {
        throw "Setting $Name must be a positive number."
    }
    return $number
}

function Get-MediaInfo([string]$Path) {
    $probe = & $ffprobe -v error -show_entries 'format=duration:stream=codec_type,width,height,avg_frame_rate:stream_disposition=attached_pic' -of json $Path
    if ($LASTEXITCODE -ne 0) { throw 'ffprobe could not read the video.' }
    $info = ($probe -join "`n") | ConvertFrom-Json
    $video = $info.streams | Where-Object { $_.codec_type -eq 'video' -and $_.disposition.attached_pic -ne 1 } | Select-Object -First 1
    if (-not $video) { throw 'No video stream was found.' }
    $duration = 0.0
    if (-not [double]::TryParse($info.format.duration, [Globalization.NumberStyles]::Float, $invariant, [ref]$duration) -or
        $duration -le 0 -or [double]::IsNaN($duration) -or [double]::IsInfinity($duration)) {
        throw 'Cannot read a positive video duration.'
    }
    return @{
        Duration = $duration
        Video = $video
        HasAudio = [bool]($info.streams | Where-Object codec_type -eq 'audio' | Select-Object -First 1)
    }
}

function Test-Playback([string]$Path) {
    $result = Get-Item -LiteralPath $Path
    if ($result.Length -le 0 -or $result.Length -ge $limitBytes) {
        throw "The result is outside the under-$targetLabel-MB limit."
    }
    $null = Get-MediaInfo $Path
    $progress = & $ffmpeg -hide_banner -nostdin -v error -xerror -i $Path -map '0:V:0' -map '0:a:0?' -progress pipe:1 -f null NUL
    if ($LASTEXITCODE -ne 0 -or -not ($progress -match '^frame=\s*[1-9]\d*\s*$')) {
        throw 'The result did not pass the playback check.'
    }
}

function New-EncodedVideo($File, [string]$TempOut, [string]$PassLog) {
    $media = Get-MediaInfo $File.FullName
    $totalBitrate = [math]::Floor($budgetBytes * 8 / $media.Duration)
    $audioBitrate = 0
    $audioOptions = @('-an')
    if ($media.HasAudio) {
        $audioBitrate = [math]::Min(96000, [math]::Max(32000, [math]::Floor($totalBitrate * 0.20)))
        $audioOptions = @('-map', '0:a:0', '-c:a', 'aac', '-b:a', $audioBitrate.ToString($invariant), '-ac', '2')
        if ($audioBitrate -lt 48000) {
            Write-Warning "$($File.Name): Audio quality may be poor at $audioBitrate bps. Try a larger target or a shorter clip."
        }
    }
    $videoBitrate = $totalBitrate - $audioBitrate
    $minVideoBitrate = 10000
    $rate = $media.Video.avg_frame_rate -split '/'
    $warningBitrate = 100000
    if ($rate.Count -eq 2 -and [double]$rate[1] -gt 0) {
        $fps = [double]$rate[0] / [double]$rate[1]
        $warningBitrate = [math]::Max($warningBitrate, 0.04 * $media.Video.width * $media.Video.height * $fps)
    }
    $warned = $false
    for ($attempt = 1; $attempt -le 4 -and $videoBitrate -ge $minVideoBitrate; $attempt++) {
        if (-not $warned -and $videoBitrate -lt $warningBitrate) {
            Write-Warning "$($File.Name): Video quality may be poor at this bitrate. Try a larger target or a shorter clip."
            $warned = $true
        }
        Write-Host "Compressing $($File.Name) - attempt $attempt of 4 to fit under $targetLabel MB"
        $common = @(
            '-y', '-hide_banner', '-nostdin', '-loglevel', 'error', '-xerror',
            '-i', $File.FullName, '-map', '0:V:0',
            '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2',
            '-c:v', 'libx264', '-preset', 'medium',
            '-pix_fmt', 'yuv420p', '-b:v', $videoBitrate.ToString($invariant),
            '-passlogfile', $PassLog
        )
        & $ffmpeg @common -pass 1 -an -f null NUL
        if ($LASTEXITCODE -ne 0) { throw 'First encoding pass failed.' }
        & $ffmpeg @common -pass 2 @audioOptions -movflags +faststart $TempOut
        if ($LASTEXITCODE -ne 0) { throw 'Second encoding pass failed.' }
        if ((Get-Item -LiteralPath $TempOut).Length -lt $limitBytes) { return }
        $videoBitrate = [math]::Floor($videoBitrate * 0.85)
    }
    if ($videoBitrate -lt $minVideoBitrate) {
        throw "The bitrate budget cannot fit this video under $targetLabel MB. Choose a larger target or trim the clip."
    }
    throw "Could not fit this video under $targetLabel MB after 4 attempts. Choose a larger target or trim the clip."
}

function Get-CurrentSource([string]$Path, $Expected) {
    $current = Get-Item -LiteralPath $Path
    if ($current.Length -ne $Expected.Length -or $current.LastWriteTimeUtc.Ticks.ToString($invariant) -ne $Expected.ModifiedUtcTicks) {
        throw 'The source changed during processing. Run again to process the latest version.'
    }
    return $current
}

function Get-ContentHash([IO.Stream]$Stream) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [Convert]::ToBase64String($sha.ComputeHash($Stream)) }
    finally { $sha.Dispose() }
}

function Get-FileContentHash([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try { return Get-ContentHash $stream }
    finally { $stream.Dispose() }
}

function Invoke-Video($File) {
    $source = $null
    $workDir = $null
    try {
        try {
            $exclusive = [IO.File]::Open($File.FullName, 'Open', 'Read', 'None')
            $exclusive.Dispose()
            $source = [IO.File]::Open($File.FullName, 'Open', 'Read', 'Read')
        }
        catch {
            throw "Cannot open the source for reading. Close any application using it and try again. $($_.Exception.Message)"
        }
        $current = Get-Item -LiteralPath $File.FullName
        $identity = [ordered]@{
            Path = $current.FullName
            Length = $current.Length
            ModifiedUtcTicks = $current.LastWriteTimeUtc.Ticks.ToString($invariant)
            SourceHash = Get-ContentHash $source
        }
        $source.Position = 0
        $null = Get-CurrentSource $File.FullName $identity

        $baseName = $File.Name
        if ($Mode -eq 'Recent') { $baseName = $File.BaseName }
        $outputStem = "$baseName.under${targetLabel}mb"
        $alreadyDone = $false
        $recordNamePattern = '^' + [regex]::Escape($outputStem) + '(?:\.[0-9]+)?\.mp4\.json$'
        foreach ($recordFile in Get-ChildItem -LiteralPath $stateDir -File -Filter "$outputStem*.mp4.json") {
            if ($recordFile.Name -notmatch $recordNamePattern) { continue }
            $outputName = $recordFile.BaseName
            $outputPath = Join-Path $outputDir $outputName
            if (-not [IO.File]::Exists($outputPath)) { continue }
            try {
                $record = Get-Content -LiteralPath $recordFile.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
                $alreadyDone = $record.Path -ieq $identity.Path -and
                    $record.Length -eq $identity.Length -and
                    $record.ModifiedUtcTicks -eq $identity.ModifiedUtcTicks -and
                    $record.SourceHash -ceq $identity.SourceHash -and
                    $record.OutputHash -ceq (Get-FileContentHash $outputPath)
            }
            catch {
                Write-Warning "Could not read the previous result or its record for $outputName. A new name will be used."
            }
            if ($alreadyDone) { break }
        }

        if ($alreadyDone) {
            Write-Host "Already processed: $($File.Name) -> $outputName"
        }
        else {
            $outputName = "$outputStem.mp4"
            $outputPath = Join-Path $outputDir $outputName
            $slot = 2
            while (Test-Path -LiteralPath $outputPath) {
                $outputName = "$outputStem.$slot.mp4"
                $outputPath = Join-Path $outputDir $outputName
                $slot++
            }
            $recordPath = Join-Path $stateDir "$outputName.json"
            $workDir = Join-Path $stateDir ([guid]::NewGuid().ToString('N'))
            $null = [IO.Directory]::CreateDirectory($workDir)
            $tempOut = Join-Path $workDir 'encoded.mp4'
            if ($identity.Length -lt $limitBytes -and $File.Extension -ieq '.mp4') {
                $destination = [IO.File]::Open($tempOut, 'CreateNew', 'Write', 'None')
                try { $source.CopyTo($destination) } finally { $destination.Dispose() }
                Write-Host "Copied without encoding: $($File.Name)"
            }
            else {
                New-EncodedVideo $File $tempOut (Join-Path $workDir 'pass')
            }
            Test-Playback $tempOut
            $null = Get-CurrentSource $File.FullName $identity
            $identity.OutputHash = Get-FileContentHash $tempOut
            $tempRecord = Join-Path $workDir 'record.json'
            $identity | ConvertTo-Json | Set-Content -LiteralPath $tempRecord -Encoding UTF8
            if ([IO.File]::Exists($recordPath)) {
                [IO.File]::Replace($tempRecord, $recordPath, (Join-Path $workDir 'previous-record.json'))
            }
            else {
                [IO.File]::Move($tempRecord, $recordPath)
            }
            [IO.File]::Move($tempOut, $outputPath)
            $size = [math]::Round((Get-Item -LiteralPath $outputPath).Length / 1000000, 6)
            Write-Host "Saved: $outputName ($size MB)" -ForegroundColor Green
        }

        if ($originalAction -eq 'Recycle') {
            # Hold the result against changes or deletion until the original is recycled.
            $resultLock = [IO.File]::Open($outputPath, 'Open', 'Read', 'Read')
            try {
                $outputHash = Get-ContentHash $resultLock
                if ($alreadyDone) {
                    if ($outputHash -cne $record.OutputHash) { throw 'The saved result changed.' }
                    Test-Playback $outputPath
                }
                elseif ($outputHash -cne $identity.OutputHash) {
                    throw 'The saved result changed.'
                }
                $latest = Get-CurrentSource $File.FullName $identity
                if ($latest.IsReadOnly -or ($latest.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    throw 'The original is read-only or a link. It was kept.'
                }
                # Anywhere else Windows deletes the file for good instead of recycling it.
                $root = [IO.Path]::GetPathRoot($File.FullName)
                # A linked or mounted folder can lead from a local drive to another one.
                for ($dir = $File.Directory; $dir -and $dir.Parent; $dir = $dir.Parent) {
                    if ((Get-Item -LiteralPath $dir.FullName -Force).LinkType) { $root = $null }
                }
                if (-not [Environment]::UserInteractive -or $root -notmatch '^[A-Za-z]:\\$' -or
                    ([IO.DriveInfo]$root).DriveType -ne 'Fixed') {
                    throw 'The Recycle Bin is not available for this file. The original was kept.'
                }
                # Let the Recycle Bin rename the source while continuing to deny writes.
                $recycleGuard = [IO.File]::Open($File.FullName, 'Open', 'Read', 'Read, Delete')
                try {
                    $source.Dispose()
                    $source = $null
                    $null = Get-CurrentSource $File.FullName $identity
                    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($File.FullName, 'OnlyErrorDialogs', 'SendToRecycleBin')
                    if ([IO.File]::Exists($File.FullName)) { throw 'Windows did not recycle the original.' }
                }
                finally {
                    $recycleGuard.Dispose()
                }
                Write-Host 'Original moved to Recycle Bin.'
            }
            finally {
                $resultLock.Dispose()
            }
        }
        return $true
    }
    catch {
        Write-Warning "$($File.Name): $($_.Exception.Message)"
        return $false
    }
    finally {
        if ($source) { $source.Dispose() }
        if ($workDir -and [IO.Directory]::Exists($workDir)) {
            Get-ChildItem -LiteralPath $workDir -File -Force | Remove-Item -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath $workDir -ErrorAction SilentlyContinue
        }
    }
}

$mutex = $null
$hasMutex = $false
try {
    if (-not $SettingsPath) { $SettingsPath = 'compress.settings.json' }
    $SettingsPath = Resolve-ToolPath $SettingsPath
    if ($InitSettings) {
        [IO.File]::Copy((Join-Path $PSScriptRoot 'compress.settings.example.json'), $SettingsPath)
        Write-Host "Settings created: $SettingsPath"
        exit 0
    }
    $settings = [pscustomobject]@{}
    if (Test-Path -LiteralPath $SettingsPath) {
        $settings = Get-Content -LiteralPath $SettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($settings -isnot [pscustomobject]) { throw 'The settings file must contain a JSON object.' }
    }
    elseif ($PSBoundParameters.ContainsKey('SettingsPath')) {
        throw "Settings file not found: $SettingsPath"
    }
    $modeSettings = Get-Setting $settings $Mode ([pscustomobject]@{})
    if ($modeSettings -isnot [pscustomobject]) { throw "Setting $Mode must contain a JSON object." }
    $target = Get-PositiveNumber (Get-Setting $settings 'TargetMB' 20) 'TargetMB'
    if ($target -lt 0.000001 -or $target -gt ([decimal]([long]::MaxValue) / 1000000)) {
        throw 'TargetMB is outside the supported byte range.'
    }
    $limitBytes = [long][math]::Floor($target * 1000000)
    $budgetBytes = [double][math]::Floor($limitBytes * [decimal]0.95)
    $targetLabel = ([decimal]$limitBytes / 1000000).ToString('0.######', $invariant)
    $inputDefault = 'originals'
    if ($Mode -eq 'Recent') { $inputDefault = 'C:\Medal\Edits' }
    $inputDir = Resolve-ToolPath (Get-Setting $modeSettings 'InputDir' $inputDefault)
    $outputDir = Resolve-ToolPath (Get-Setting $modeSettings 'OutputDir' '.')
    $originalAction = Get-Setting $modeSettings 'OriginalAction' 'Keep'
    if ($originalAction -notin @('Keep', 'Recycle')) { throw 'OriginalAction must be Keep or Recycle.' }
    if ($originalAction -eq 'Recycle') { Add-Type -AssemblyName Microsoft.VisualBasic }

    if ($InputPaths) {
        $items = foreach ($path in $InputPaths) {
            $item = Get-Item -LiteralPath $path
            if ($item.PSIsContainer) { Get-ChildItem -LiteralPath $item.FullName -File }
            else { $item }
        }
    }
    else {
        if ($Mode -eq 'Manual') { $null = [IO.Directory]::CreateDirectory($inputDir) }
        $items = Get-ChildItem -LiteralPath $inputDir -File
    }
    $files = @($items | Where-Object { $_.Extension -in $extensions -and $_.Name -notmatch $generatedName } |
        Sort-Object FullName -Unique)
    if ($Mode -eq 'Recent') {
        $hours = Get-PositiveNumber (Get-Setting $modeSettings 'WithinHours' 1) 'WithinHours'
        $since = [datetime]::UtcNow.AddHours(-[double]$hours)
        $files = @($files | Where-Object LastWriteTimeUtc -ge $since | Sort-Object LastWriteTimeUtc)
    }
    if ($files.Count -eq 0) {
        Write-Host 'No matching videos. Check the input folder and, in Recent mode, the modification time range.'
        exit 0
    }

    $ffmpegDir = 'C:\ffmpeg\bin'
    if ([IO.Directory]::Exists($ffmpegDir)) { $env:Path += ";$ffmpegDir" }
    $ffmpeg = (Get-Command ffmpeg.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    $ffprobe = (Get-Command ffprobe.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $ffmpeg -or -not $ffprobe) {
        throw 'FFmpeg and ffprobe are required. Install them with winget install --id Gyan.FFmpeg -e, then reopen your terminal or File Explorer.'
    }

    $mutex = New-Object Threading.Mutex($false, 'Global\VideoUnder20MB.Engine')
    try { $hasMutex = $mutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $hasMutex = $true }
    if (-not $hasMutex) {
        Write-Warning 'Another compression run is active. Try again after it finishes.'
        exit 2
    }
    $stateDir = Join-Path $outputDir '.video-under-size'
    $null = [IO.Directory]::CreateDirectory($stateDir)
    $failureCount = 0
    foreach ($file in $files) {
        if (-not (Invoke-Video $file)) { $failureCount++ }
    }
    Write-Host "Finished. Results are in: $outputDir"
    if ($failureCount -gt 0) { exit 1 }
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
finally {
    if ($hasMutex) { $mutex.ReleaseMutex() }
    if ($mutex) { $mutex.Dispose() }
}
