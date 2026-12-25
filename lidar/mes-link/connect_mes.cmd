@echo off
rem Step 3a: connects the lidar edge agent to the existing lab MES.
rem Adds two new tables and one new Node-RED tab. Changes nothing else.
setlocal
cd /d "%~dp0"
set DB=automotive-assembly-lab-postgres-1
set BROKER=automotive-assembly-lab-mosquitto-1
set NET=automotive-assembly-lab_default
set COUNT=%~1
if "%COUNT%"=="" set COUNT=20

echo.
echo 1. Building
docker build -q -t zebline-link . || goto failed
echo.
echo 2. Adding the lidar tables to the MES database
docker exec -i %DB% psql -q -U factory -d manufacturing -v ON_ERROR_STOP=1 < 003_lidar.sql || goto failed
echo    done
echo.
echo 3. Adding the lidar tab to Node-RED
docker run --rm zebline-link /opt/link/add_tab.py || goto failed
echo.
echo 4. Sending scans to the MES
docker run --rm --network %NET% -e MQTT_HOST=%BROKER% -e MQTT_PORT=1883 -v zebline-lidar-outbox:/data zebline-link /opt/link/send_scans.py %COUNT% || goto failed
echo.
echo 5. Reading them back from the MES database
docker exec -i %DB% psql -U factory -d manufacturing -v ON_ERROR_STOP=1 < show.sql || goto failed
echo RESULT: PASS
exit /b 0

:failed
echo.
echo RESULT: STOPPED at the step above..
exit /b 1
