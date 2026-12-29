param(
    [switch]$Uninstall,
    [string]$Version = "",
    [string]$Method = "auto"
)

$ErrorActionPreference = "Stop"

if (-not $Uninstall -and $env:TERMVANE_UNINSTALL -eq "1") {
    $Uninstall = $true
}
if ([string]::IsNullOrWhiteSpace($Version) -and -not [string]::IsNullOrWhiteSpace($env:TERMVANE_VERSION)) {
    $Version = $env:TERMVANE_VERSION
}
if ($Method -eq "auto" -and -not [string]::IsNullOrWhiteSpace($env:TERMVANE_METHOD)) {
    $Method = $env:TERMVANE_METHOD
}

if ($Method -notin @("auto", "binary", "source")) {
    throw "Invalid Method '$Method'. Expected: auto, binary, or source."
}

$Repo = if ($env:TERMVANE_REPO) { $env:TERMVANE_REPO } else { "faridl29/Termvane" }
$LocalBase = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME "AppData\Local" }
$InstallRoot = Join-Path $LocalBase "Termvane"
$BinDir = Join-Path $InstallRoot "bin"
$AppDir = Join-Path $InstallRoot "app"
$DbPath = if ($env:TERMVANE_DB) { $env:TERMVANE_DB } else { Join-Path $InstallRoot "termvane.db" }

function Remove-FromUserPath([string]$TargetDir) {
    $current = [Environment]::GetEnvironmentVariable("Path", "User")
    if ([string]::IsNullOrEmpty($current)) { return }
    $parts = $current.Split(";") | Where-Object { $_ -and ($_.TrimEnd("\") -ine $TargetDir.TrimEnd("\")) }
    [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

function Add-ToUserPath([string]$TargetDir) {
    $current = [Environment]::GetEnvironmentVariable("Path", "User")
    $parts = if ($current) { $current.Split(";") | Where-Object { $_ } } else { @() }
    $exists = $parts | Where-Object { $_.TrimEnd("\") -ie $TargetDir.TrimEnd("\") }
    if (-not $exists) {
        $newPath = (@($parts) + $TargetDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
        Write-Host "Added $TargetDir to your User PATH (restart your terminal if 'termvane' is not found)."
    }
}

function Find-Python {
    $candidates = @(
        @{ Exe = "py"; Args = @("-3") },
        @{ Exe = "python"; Args = @() },
        @{ Exe = "python3"; Args = @() }
    )
    foreach ($c in $candidates) {
        if (Get-Command $c.Exe -ErrorAction SilentlyContinue) {
            try {
                & $c.Exe @($c.Args) -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" | Out-Null
                if ($LASTEXITCODE -eq 0) {
                    return $c
                }
            } catch {
                continue
            }
        }
    }
    return $null
}

if ($Uninstall) {
    if (Test-Path $BinDir) {
        Remove-Item -Recurse -Force $BinDir
        Write-Host "Removed $BinDir"
    }
    if (Test-Path $AppDir) {
        Remove-Item -Recurse -Force $AppDir
        Write-Host "Removed $AppDir"
    }
    Remove-FromUserPath $BinDir
    Write-Host "Your local database was preserved at: $DbPath"
    exit 0
}

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
} catch {
}

$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("termvane-install-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TempDir | Out-Null

try {
    $InstalledExe = $null

    if ($Method -in @("auto", "binary")) {
        $asset = "termvane-windows-x86_64.zip"
        $baseUrl = if ($Version) {
            "https://github.com/$Repo/releases/download/$Version"
        } else {
            "https://github.com/$Repo/releases/latest/download"
        }
        $zipPath = Join-Path $TempDir $asset
        $checksumsPath = Join-Path $TempDir "checksums.txt"

        Write-Host "Checking for prebuilt Windows binary..."
        $gotBinary = $false
        try {
            Invoke-WebRequest -Uri "$baseUrl/$asset" -OutFile $zipPath -UseBasicParsing
            $gotBinary = $true
        } catch {
            if ($Method -eq "binary") {
                throw "No prebuilt release binary found at $baseUrl/$asset."
            }
        }

        if ($gotBinary) {
            try {
                Invoke-WebRequest -Uri "$baseUrl/checksums.txt" -OutFile $checksumsPath -UseBasicParsing
                $line = Get-Content $checksumsPath | Where-Object { $_ -match "\s+\*?$([Regex]::Escape($asset))$" } | Select-Object -First 1
                if ($line) {
                    $expected = ($line -split "\s+")[0].ToLowerInvariant()
                    $actual = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
                    if ($expected -ne $actual) {
                        throw "SHA256 checksum mismatch for $asset (expected $expected, got $actual)."
                    }
                    Write-Host "Checksum verified ($asset)."
                } else {
                    Write-Warning "$asset not listed in checksums.txt; skipping verification."
                }
            } catch {
                if ($_.Exception.Message -like "SHA256 checksum mismatch*") { throw }
                Write-Warning "checksums.txt unavailable; skipping verification."
            }

            $extractDir = Join-Path $TempDir "bin-extract"
            Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
            $srcExe = Join-Path $extractDir "termvane.exe"
            if (-not (Test-Path $srcExe)) {
                throw "Archive $asset did not contain termvane.exe."
            }

            New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
            if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
            $destExe = Join-Path $BinDir "termvane.exe"
            Copy-Item -Path $srcExe -Destination $destExe -Force
            $InstalledExe = $destExe
            Write-Host "Installed standalone binary to $destExe"
            Write-Host "Note: On first launch, Windows SmartScreen may ask to allow this unsigned binary."
        }
    }

    if (-not $InstalledExe) {
        if ($Method -eq "auto") {
            Write-Host "No prebuilt release binary found yet; falling back to zero-dependency Python source install..."
        }
        $py = Find-Python
        if (-not $py) {
            throw "Python 3.10+ is required for source installation. Install Python from https://www.python.org/downloads/ and retry."
        }

        $zipUrl = if ($Version) {
            "https://github.com/$Repo/archive/refs/tags/$Version.zip"
        } else {
            "https://github.com/$Repo/archive/refs/heads/main.zip"
        }
        $srcZip = Join-Path $TempDir "termvane-src.zip"
        $srcExtract = Join-Path $TempDir "src-extract"
        Write-Host "Downloading Termvane source from $zipUrl..."
        Invoke-WebRequest -Uri $zipUrl -OutFile $srcZip -UseBasicParsing
        Expand-Archive -Path $srcZip -DestinationPath $srcExtract -Force

        $root = Get-ChildItem -Path $srcExtract -Directory | Where-Object {
            (Test-Path (Join-Path $_.FullName "app.py")) -and (Test-Path (Join-Path $_.FullName "termvane"))
        } | Select-Object -First 1
        if (-not $root) {
            throw "Could not find app.py and termvane/ in downloaded source archive."
        }

        New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
        if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
        New-Item -ItemType Directory -Path $AppDir -Force | Out-Null
        Copy-Item -Path (Join-Path $root.FullName "app.py") -Destination (Join-Path $AppDir "app.py") -Force
        Copy-Item -Path (Join-Path $root.FullName "termvane") -Destination (Join-Path $AppDir "termvane") -Recurse -Force
        foreach ($extra in @("README.md", "LICENSE")) {
            $extraPath = Join-Path $root.FullName $extra
            if (Test-Path $extraPath) {
                Copy-Item -Path $extraPath -Destination (Join-Path $AppDir $extra) -Force
            }
        }

        New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
        $pyExe = (Get-Command $py.Exe).Source
        $pyArgs = ($py.Args -join " ")
        $appEntry = Join-Path $AppDir "app.py"
        $wrapperCmd = Join-Path $BinDir "termvane.cmd"
        $invoke = if ($pyArgs) { "`"$pyExe`" $pyArgs `"$appEntry`" %*" } else { "`"$pyExe`" `"$appEntry`" %*" }
        Set-Content -Path $wrapperCmd -Value "@echo off`r`n$invoke`r`n" -Encoding ASCII
        $InstalledExe = $wrapperCmd
        Write-Host "Installed Termvane (pure Python source) to $AppDir"
        Write-Host "Installed command wrapper to $wrapperCmd"
    }

    Add-ToUserPath $BinDir
    & $InstalledExe --version
    Write-Host ""
    Write-Host "Done! Run 'termvane' to launch at http://127.0.0.1:8000/"
} finally {
    if (Test-Path $TempDir) {
        Remove-Item -Recurse -Force $TempDir
    }
}
