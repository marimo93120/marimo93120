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
    $UvVersion = "0.11.32"
    # Python x64 partout, y compris sur les PC ARM (Snapdragon) qui l'emulent :
    # certains composants (deno, ffmpeg) n'existent qu'en x64 pour Windows.
    $PyRequest = "cpython-3.12-windows-x86_64-none"
    $Dir = if ($env:TRADUCTEUR_DIR) { $env:TRADUCTEUR_DIR } else { Join-Path $env:USERPROFILE "Traducteur" }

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

        # 2. uv (version fixe) : installe Python et les dependances, sans droits administrateur
        $UvDir = Join-Path $Dir ".tools\uv-$UvVersion"
        $Uv = Join-Path $UvDir "uv.exe"
        if (-not (Test-Path $Uv)) {
            Write-Host "Telechargement de uv (une seule fois)..."
            $UvZip = Join-Path $Tmp "uv.zip"
            Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip" -OutFile $UvZip
            Expand-Archive -Path $UvZip -DestinationPath $UvDir -Force
        }

        Set-Location $Dir
        $Python = Join-Path $Dir ".venv\Scripts\python.exe"
        if (-not (Test-Path $Python)) {
            Write-Host "Installation de Python 3.12 (une seule fois, 1 a 2 minutes)..."
            $Venv = Join-Path $Dir ".venv"
            if (Test-Path $Venv) { Remove-Item -Recurse -Force $Venv }
            Invoke-Step "Installation de Python" $Uv @("venv", "--quiet", "--python", $PyRequest, ".venv")
        }
        Write-Host "Installation des composants..."
        Invoke-Step "Installation des composants" $Uv @("pip", "install", "--quiet", "--python", $Python, "-r", "backend\requirements.txt")

        # 3. Raccourci sur le bureau pour les fois suivantes (facultatif)
        try {
            $Desktop = [Environment]::GetFolderPath("Desktop")
            $Launcher = Join-Path $Desktop "Traducteur.bat"
            # %USERPROFILE% plutot que le chemin en clair : un accent dans le nom
            # d'utilisateur (C:\Users\Eric avec accent) casserait le .bat.
            $BatDir = if ($env:TRADUCTEUR_DIR) { $Dir } else { "%USERPROFILE%\Traducteur" }
            $Bat = "@echo off`r`ncd /d `"$BatDir`"`r`n`".venv\Scripts\python.exe`" -m backend.app.launch`r`npause`r`n"
            [IO.File]::WriteAllText($Launcher, $Bat, [Text.Encoding]::Default)
            Write-Host "Raccourci cree sur le bureau : Traducteur.bat"
        }
        catch {
            Write-Host "(Raccourci sur le bureau non cree : pour relancer, recolle la meme ligne.)"
        }
    }
    finally {
        Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
    }

    # 4. Lancement (laisser cette fenetre ouverte)
    & $Python -m backend.app.launch
}
