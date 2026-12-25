@echo off
rem Sends the simulated robot to a rack slot. Nothing is sent to the MES or ERP, and no real robot is involved.
rem   run_robot.cmd                          check slot R2C1
rem   run_robot.cmd R3C3 R1C4                check these slots
rem   run_robot.cmd R2C1 --obstacle wall     close the aisle (or: detour, view:R2C1, lost)
rem   run_robot.cmd test                     full test, about 25 minutes
setlocal
cd /d "%~dp0"
docker info >nul 2>&1 || (echo Docker Desktop is not running. Start it, wait until it is ready, then run this again. & exit /b 1)
echo.
echo 1. Building
docker build -q -t zebline-lidar .. || goto failed
docker build -q -t zebline-robot . || goto failed
echo.
echo 2. Robot software
docker run --rm --init -v zebline-ros:/opt/mamba --entrypoint sh zebline-robot /opt/robot/setup_ros.sh || goto failed
if not exist results mkdir results
set RUN=docker run --rm --init --shm-size=512m -v zebline-ros:/opt/mamba -v "%cd%\results:/data" zebline-robot
echo.
if /i "%~1"=="test" goto test
echo 3. The robot is on its way
if "%~1"=="" (%RUN% /opt/robot/run_robot.py R2C1) else (%RUN% /opt/robot/run_robot.py %*)
if errorlevel 1 goto failed
echo.
echo    Pictures: robot\results\robot-run
if exist results\robot-run\check_%~1.png start "" results\robot-run\check_%~1.png
if "%~1"=="" start "" results\robot-run\check_R2C1.png
echo.
echo DONE
exit /b 0

:test
echo 3. Testing 36 slots and 4 obstacle cases. This takes about 25 minutes
%RUN% /opt/robot/exam_robot.py 3 || goto failed
echo.
echo RESULT: PASS
exit /b 0

:failed
echo.
echo RESULT: STOPPED at the step above.
exit /b 1
