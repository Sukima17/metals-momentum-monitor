@echo off
setlocal
cd /d "%~dp0"
set "CTA_PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%CTA_PY%" (
  "%CTA_PY%" refresh_cta.py %*
) else (
  py -3 refresh_cta.py %*
)
exit /b %errorlevel%
