@echo off
setlocal
cd /d "%~dp0"

echo [1/6] Environnement Python et dependances
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || goto failed
)
set "MEETING_PYTHON=%CD%\.venv\Scripts\python.exe"
set "MEETING_TEST_FAILED=0"
"%MEETING_PYTHON%" -m pip install -r backend/requirements-audio.txt httpx websocket-client || goto failed

echo [2/6] Telechargement et chargement du modele Whisper local
"%MEETING_PYTHON%" -c "import os; from faster_whisper import WhisperModel; model = WhisperModel(os.getenv('WHISPER_MODEL','base'), device='cpu', compute_type='int8'); print('Whisper charge avec succes')" || goto failed

echo [3/6] Test de la reconnaissance vocale reelle sur les quatre formats
"%MEETING_PYTHON%" -m backend.tests.verify_whisper %* || set "MEETING_TEST_FAILED=1"

echo [4/6] Tests backend et modeles existants
"%MEETING_PYTHON%" -m unittest discover -s backend/tests -v || set "MEETING_TEST_FAILED=1"
"%MEETING_PYTHON%" -m unittest discover -s ml/tests -v || set "MEETING_TEST_FAILED=1"

echo [5/6] Installation et compilation frontend
pushd frontend
call npm.cmd install --no-package-lock || goto frontend_failed
call npm.cmd test || set "MEETING_TEST_FAILED=1"
call npm.cmd run build || goto frontend_failed
popd

echo [6/6] Test navigateur
"%MEETING_PYTHON%" -m frontend.tests.browser_smoke || set "MEETING_TEST_FAILED=1"
if "%MEETING_TEST_FAILED%"=="1" goto failed

echo Installation et verification terminees.
exit /b 0

:frontend_failed
popd
:failed
echo Une etape a echoue. Le message ci-dessus indique la cause.
exit /b 1
