@echo off
rem Lance le traducteur (Windows) : double-clic sur ce fichier.
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
set PORT=8000

rem 1. Python 3.10 ou plus récent
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (
  echo Python 3.10+ est necessaire : https://www.python.org/downloads/
  echo Pendant l'installation, coche "Add python.exe to PATH".
  pause & exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || (
  echo Python 3.10+ est necessaire : https://www.python.org/downloads/
  pause & exit /b 1
)

rem 2. Dependances (premiere fois, ou quand elles changent)
if not exist .venv (
  echo Premiere installation, une ou deux minutes...
  %PY% -m venv .venv || (pause & exit /b 1)
)
set VPY=.venv\Scripts\python.exe
fc /b backend\requirements.txt .venv\.installed >nul 2>nul || (
  %VPY% -m pip install --quiet --upgrade pip
  %VPY% -m pip install --quiet -r backend\requirements.txt || (pause & exit /b 1)
  copy /y backend\requirements.txt .venv\.installed >nul
)

rem 3. Cle Groq gratuite (demandee une seule fois)
findstr /r /c:"^GROQ_API_KEY=..*" .env >nul 2>nul || (
  echo.
  echo Il faut une cle Groq, gratuite et sans carte bancaire :
  echo   1. va sur https://console.groq.com/keys
  echo   2. connecte-toi ^(Google suffit^) puis "Create API Key"
  echo.
  set /p KEY="Colle ta cle ici puis Entree : "
  if not exist .env copy .env.example .env >nul
  findstr /v /b /c:"GROQ_API_KEY=" .env > .env.tmp
  echo GROQ_API_KEY=!KEY!>> .env.tmp
  move /y .env.tmp .env >nul
)

rem 4. Adresse a ouvrir sur le telephone
for /f "delims=" %%i in ('%VPY% -c "import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(('10.255.255.255',1));print(s.getsockname()[0])" 2^>nul') do set IP=%%i

echo.
echo ------------------------------------------------
echo   Sur cet ordinateur : http://localhost:%PORT%
if defined IP echo   Sur ton telephone  : http://%IP%:%PORT%   (meme Wi-Fi)
echo   Pour arreter : ferme cette fenetre
echo ------------------------------------------------
echo.
echo Si Windows demande l'autorisation du pare-feu, accepte "reseaux prives".
start "" http://localhost:%PORT%
%VPY% -m uvicorn backend.app.main:app --host 0.0.0.0 --port %PORT% --log-level warning
pause
