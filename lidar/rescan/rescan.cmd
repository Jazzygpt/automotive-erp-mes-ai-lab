@echo off
rem Step 2: stock mismatch -> task in the MES -> you approve -> simulated robot checks -> result in the MES.
rem The robot is simulated. ERP is only read. Needs the lab running in Docker.
rem   rescan.cmd                      full run
rem   rescan.cmd --obstacle wall      full run with the aisle closed
rem   rescan.cmd tasks                show the tasks and their history
setlocal
cd /d "%~dp0"
set DB=automotive-assembly-lab-postgres-1
set BROKER=automotive-assembly-lab-mosquitto-1
set NET=automotive-assembly-lab_default
if /i "%~1"=="tasks" goto tasks

(docker exec %DB% true && docker exec %BROKER% true) >nul 2>&1 || (echo The lab is not running. Start it in Docker Desktop, then run this again. & exit /b 1)
echo.
echo ===== A. Stock check =====
call ..\erp-check\check_stock.cmd
if errorlevel 1 exit /b 1
cd /d "%~dp0"

echo.
echo ===== B. Rescan tasks =====
echo 1. Building
docker build -q -t zebline-robot ..\robot || goto failed
docker build -q -t zebline-rescan . || goto failed
echo.
echo 2. Robot software
docker run --rm --init -v zebline-ros:/opt/mamba --entrypoint sh zebline-robot /opt/robot/setup_ros.sh || goto failed
echo.
echo 3. Adding the task tables to the MES database
docker exec -i %DB% psql -q -U factory -d manufacturing -v ON_ERROR_STOP=1 < 004_rescan.sql || goto failed
echo    done
echo.
echo 4. Adding the task tab to Node-RED
docker run --rm zebline-rescan /opt/rescan/add_rescan_tab.py || goto failed
echo.
echo 5. Making a task for each mismatch
docker run --rm -v "%cd%\..\erp-check:/work:ro" zebline-rescan /opt/rescan/rescan.py create /work/stock_check.csv || goto failed
if not exist results mkdir results
echo.
echo 6. Your approval page is opening. Type your name, then choose for each slot.
start "" http://localhost:1880/lidar/rescan
docker rm -f zebline-rescan-worker >nul 2>&1
docker run --rm --init --name zebline-rescan-worker --shm-size=512m --network %NET% --env-file ..\erp-check\erp.env -e MQTT_HOST=%BROKER% -e MQTT_PORT=1883 -v zebline-ros:/opt/mamba -v zebline-robot-outbox:/data -v "%cd%\results:/results" --entrypoint micromamba zebline-rescan run -n ros python -u /opt/rescan/rescan.py work %* || goto failed

:tasks
echo.
echo What the MES has stored:
docker exec -i %DB% psql -U factory -d manufacturing -v ON_ERROR_STOP=1 < show_tasks.sql || goto failed
echo DONE. Pictures: rescan\results
exit /b 0

:failed
echo.
echo RESULT: STOPPED at the step above. Open tasks are kept, so you can run this again.
exit /b 1
