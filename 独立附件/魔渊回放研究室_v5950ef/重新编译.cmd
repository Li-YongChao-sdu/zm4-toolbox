@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" goto usage
if not exist build mkdir build
call "%~1" -importScript "original\v5950ef.swf" "build\v5950ef.moyuan_json_lab.swf" "patched_as"
if errorlevel 1 goto failed
call "%~1" -selectclass controllers.battle.qc2.SimulateServerFrame,controllers.battle.qc2.PlayPvpVideoCmd,controllers.battle.qc2.PlayVideoServerFrame,controllers.battle.qc2.maplogic.MapZhuXie,org.idream.pomelo.Pomelo -export script "build\readback_rebuilt" "build\v5950ef.moyuan_json_lab.swf"
if errorlevel 1 goto failed
echo 编译和导出完成，仍需核对读回代码与游戏内运行。
goto end
:usage
echo 用法：重新编译.cmd "本机FFDec目录\ffdec.bat"
goto end
:failed
echo 编译或导出失败。
:end
pause
