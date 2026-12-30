@echo off
rem AstroHactar - copy N.I.N.A. and PHD2 logs to a folder that AstroHactar reads.
rem
rem It only copies. Logs are never changed or deleted. Unchanged files are skipped, so it is safe to run
rem often: as the last instruction of a N.I.N.A. sequence ("External Script") and/or daily with the
rem Windows Task Scheduler. PHD2_DebugLog files are not copied (large and not needed).
rem Guide: docs/collect-logs.md
rem
rem Adjust TARGET. It should lie inside a source that you scan with AstroHactar, e.g. the archive on the NAS.
setlocal
set "TARGET=\\NAS-01\Astro\N.I.N.A\_Logs"
set "NINA_LOGS=%LOCALAPPDATA%\NINA\Logs"
set "PHD2_LOGS=%USERPROFILE%\Documents\PHD2"

robocopy "%NINA_LOGS%" "%TARGET%\NINA" *.log /XO /R:2 /W:5 /NP /NDL /NJH /NJS
set "RC_NINA=%ERRORLEVEL%"
robocopy "%PHD2_LOGS%" "%TARGET%\PHD2" PHD2_GuideLog_*.txt /XO /R:2 /W:5 /NP /NDL /NJH /NJS
set "RC_PHD2=%ERRORLEVEL%"

rem robocopy: exit codes below 8 mean success
if %RC_NINA% GEQ 8 exit /b 1
if %RC_PHD2% GEQ 8 exit /b 1
exit /b 0
