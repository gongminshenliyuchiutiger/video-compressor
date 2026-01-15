$ErrorActionPreference = "Stop"

$url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
$zipPath = "ffmpeg.zip"
$extractPath = "ffmpeg_temp"
$binDir = "bin"

# Create bin directory
if (!(Test-Path -Path $binDir)) {
    New-Item -ItemType Directory -Path $binDir | Out-Null
    Write-Host "Created $binDir directory."
}

# Download
if (!(Test-Path -Path "$binDir/ffmpeg.exe")) {
    Write-Host "Downloading FFmpeg from $url..."
    Invoke-WebRequest -Uri $url -OutFile $zipPath
    
    Write-Host "Extracting..."
    Expand-Archive -Path $zipPath -DestinationPath $extractPath -Force
    
    # Find ffmpeg.exe (it will be in a subfolder like ffmpeg-5.0-essentials_build/bin)
    $ffmpegExe = Get-ChildItem -Path $extractPath -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    
    if ($ffmpegExe) {
        Write-Host "Found ffmpeg at $($ffmpegExe.FullName)"
        Move-Item -Path $ffmpegExe.FullName -Destination "$binDir/ffmpeg.exe" -Force
        Write-Host "Moved ffmpeg.exe to $binDir"
    } else {
        Write-Error "Could not find ffmpeg.exe in the downloaded zip."
    }
    
    # Cleanup
    Remove-Item -Path $zipPath -Force
    Remove-Item -Path $extractPath -Recurse -Force
    Write-Host "Cleanup done."
} else {
    Write-Host "ffmpeg.exe already exists in $binDir"
}
