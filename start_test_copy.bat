@echo off
rem Starts the TEST COPY of the application: a sample centre of its own, on http://127.0.0.1:8010
rem Nothing it sends leaves this computer, and your real data is never touched.
rem Sign in with your own admin email and password. Add --fresh for a new sample centre.
cd /d "%~dp0"
echo.
echo   The test copy is starting (about a minute). Then open http://127.0.0.1:8010
echo   Everything it would send is on its page "Test copy" (What it sent).
echo.
python -m app.sandbox_run %*
pause
