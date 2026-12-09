# Traducteur - installe (ou met a jour) puis lance. Windows 10 et 11.
# Dans PowerShell :
#   irm https://raw.githubusercontent.com/marimo93120/marimo93120/refs/heads/claude/modest-fermat-rl5v7d/installer/install.ps1 | iex
#
# Rien a installer avant : Python, ffmpeg et le reste sont telecharges dans
# %USERPROFILE%\Traducteur. Relancer cette ligne met a jour sans perdre les reglages.

& {
    $ErrorActionPreference = "Stop"
    $ProgressPreference = "SilentlyContinue"   # sinon les telechargements sont tres lents
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $Repo = "marimo93120/marimo93120"
    $Branch = "claude/modest-fermat-rl5v7d"
    $Dir = if ($env:TRADUCTEUR_DIR) { $env:TRADUCTEUR_DIR } else { Join-Path $env:USERPROFILE "Traducteur" }
    $PyVersion = "3.12"

    # Lance un programme et s'arrete s'il echoue (sans transformer ses messages en erreurs).
    function Invoke-Step([string]$What, [string]$Exe, [string[]]$Arguments) {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & $Exe @Arguments
        $code = $LASTEXITCODE
        $ErrorActionPreference = $previous
        if ($code -ne 0) { throw "$What : echec (code $code)." }
    }

    Write-Host "Traducteur : installation dans $Dir"
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    $Tmp = Join-Path ([IO.Path]::GetTempPath()) ("traducteur-" + [Guid]::NewGuid())
    New-Item -ItemType Directory -Force -Path $Tmp | Out-Null

    try {
        # 1. Code de l'application (reglages, videos et outils deja installes conserves)
        $Zip = Join-Path $Tmp "code.zip"
        Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/$Repo/zip/refs/heads/$Branch" -OutFile $Zip
        Expand-Archive -Path $Zip -DestinationPath (Join-Path $Tmp "code") -Force
        $Src = Get-ChildItem -Directory -Path (Join-Path $Tmp "code") | Select-Object -First 1
        foreach ($part in "backend", "frontend") {
            $old = Join-Path $Dir $part
            if (Test-Path $old) { Remove-Item -Recurse -Force $old }
        }
        Copy-Item -Path (Join-Path $Src.FullName "*") -Destination $Dir -Recurse -Force

        # 2. uv : installe Python et les dependances, sans droits administrateur
        $Uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
        if (-not $Uv) {
            $Uv = Join-Path $Dir ".tools\uv.exe"
            if (-not (Test-Path $Uv)) {
                Write-Host "Telechargement de uv (une seule fois)..."
                $Arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "aarch64" } else { "x86_64" }
                $UvZip = Join-Path $Tmp "uv.zip"
                Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/latest/download/uv-$Arch-pc-windows-msvc.zip" -OutFile $UvZip
                Expand-Archive -Path $UvZip -DestinationPath (Join-Path $Dir ".tools") -Force
            }
        }

        Set-Location $Dir
        $Python = Join-Path $Dir ".venv\Scripts\python.exe"
        if (-not (Test-Path $Python)) {
            Write-Host "Installation de Python $PyVersion (une seule fois, 1 a 2 minutes)..."
            Invoke-Step "Installation de Python" $Uv @("venv", "--quiet", "--python", $PyVersion, ".venv")
        }
        Write-Host "Installation des composants..."
        Invoke-Step "Installation des composants" $Uv @("pip", "install", "--quiet", "--python", $Python, "-r", "backend\requirements.txt")

        # 3. Raccourci sur le bureau pour les fois suivantes
        $Desktop = [Environment]::GetFolderPath("Desktop")
        if ($Desktop -and (Test-Path $Desktop)) {
            $Launcher = Join-Path $Desktop "Traducteur.bat"
            $Bat = "@echo off`r`ncd /d `"%USERPROFILE%\Traducteur`"`r`n`".venv\Scripts\python.exe`" -m backend.app.launch`r`npause`r`n"
            [IO.File]::WriteAllText($Launcher, $Bat, [Text.Encoding]::ASCII)
            Write-Host "Raccourci cree sur le bureau : Traducteur.bat"
        }
    }
    finally {
        Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
    }

    # 4. Lancement (laisser cette fenetre ouverte)
    & $Python -m backend.app.launch
}
