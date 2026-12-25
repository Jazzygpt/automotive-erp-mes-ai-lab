@echo off
rem Step 3b: compares the lidar scan in the MES with the stock in ERPNext.
rem The comparison only reads. Setup moves a few finished parts once, after you agree.
rem   check_stock.cmd        run the check
rem   check_stock.cmd undo   move the parts back where they were
setlocal
cd /d "%~dp0"
set DB=automotive-assembly-lab-postgres-1
set BROKER=automotive-assembly-lab-mosquitto-1
set NET=automotive-assembly-lab_default
set ERP=docker run --rm --env-file erp.env zebline-check /opt/check/setup_erp.py

if exist erp.env goto ready
copy erp.env.example erp.env >nul || goto failed
echo Opening erp.env. Fill in the API key and secret, save, close Notepad, then run this again.
start "" notepad erp.env
exit /b 1

:ready
echo.
echo 1. Building
docker build -q -t zebline-link ..\mes-link || goto failed
docker build -q -t zebline-check . || goto failed
if /i "%~1"=="undo" goto undo
echo.
echo 2. Is the rack set up in ERPNext?
%ERP% --plan
if errorlevel 4 goto failed
if errorlevel 3 goto add
if errorlevel 1 goto failed
goto scan

:add
echo.
echo    Nothing has been changed yet.
echo    To do this in ERPNext, press any key. To stop, press Ctrl+C.
pause >nul
%ERP% --apply || goto failed

:scan
echo.
echo 3. Scanning the demo rack and sending it to the MES
docker run --rm --network %NET% -e MQTT_HOST=%BROKER% -e MQTT_PORT=1883 -e RACK_SEED=18 -e SOURCE_ID=lidar-demo-rack -v zebline-lidar-outbox:/data zebline-link /opt/link/send_scans.py 1 || goto failed
echo.
echo 4. Comparing the MES scan with ERPNext stock
docker exec -i %DB% psql -qAt -U factory -d manufacturing -v ON_ERROR_STOP=1 < latest_scan.sql > latest_scan.json || goto failed
docker run --rm --env-file erp.env -v "%cd%:/work" zebline-check /opt/check/check_stock.py /work/latest_scan.json /work/stock_check.csv || goto failed
echo    Saved for Excel: erp-check\stock_check.csv
echo.
echo RESULT: PASS
exit /b 0

:undo
echo.
%ERP% --undo || goto failed
exit /b 0

:failed
echo.
echo RESULT: STOPPED at the step above..
exit /b 1
