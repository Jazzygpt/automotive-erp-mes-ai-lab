@echo off
rem Step 4: tests the detector on real warehouse lidar scans.
rem Does not touch the MES or ERPNext.
setlocal
cd /d "%~dp0"
if not exist downloads mkdir downloads
if not exist results mkdir results
set PART=downloads\warehouse.part
set FULL=3156167437

if exist downloads\*.zip goto build
echo.
echo 1. Downloading the real scans into real-data\downloads (3.2 GB, one time only)
echo    If it stops, run this again and it carries on from where it was.
call :getsize
if "%SIZE%"=="%FULL%" goto downloaded
curl.exe -L --fail --retry 5 --retry-delay 5 -C - -o "%PART%" "https://drive.usercontent.google.com/download?id=1guehR8XpF8i71Gof0yLbFkrzraZ6RW4V&export=download&confirm=t"
call :getsize
if "%SIZE%"=="%FULL%" goto downloaded
if %SIZE% LSS 10000000 goto refused
echo.
echo The download stopped early at %SIZE% of %FULL% bytes. Run this again to carry on.
exit /b 1

:downloaded
ren "%PART%" warehouse.zip || goto failed

:build
echo.
echo 2. Building
docker build -q -t zebline-real . || goto failed
echo.
echo 3. Marking the detector on real scans
docker run --rm -v "%cd%\downloads:/zips:ro" -v "%cd%\results:/results" zebline-real /zips /results || goto failed
echo.
echo DONE. Pictures and full results are in real-data\results
exit /b 0

:getsize
set SIZE=0
if exist "%PART%" for %%A in ("%PART%") do set SIZE=%%~zA
exit /b 0

:refused
if exist "%PART%" del "%PART%"
echo.
echo Google did not hand over the file..
exit /b 1

:failed
echo.
echo STOPPED at the step above..
exit /b 1
