@echo off
setlocal
chcp 65001 >nul

for /f %%A in ('echo prompt $E ^| cmd') do set "ESC=%%A"
set "C_GOLD=%ESC%[38;5;220m"
set "C_AMBER=%ESC%[38;5;214m"
set "C_ORANGE=%ESC%[38;5;208m"
set "C_DIM=%ESC%[38;5;242m"
set "C_WHITE=%ESC%[97m"
set "C_RESET=%ESC%[0m"

echo.
echo %C_DIM%  ───────────────────────────────────────────────────────────────%C_RESET%
echo %C_GOLD%   ███████╗ ███████╗  ██████╗ ██████╗  ██╗ ██████╗   █████╗ %C_RESET%
echo %C_GOLD%   ██╔════╝ ██╔════╝ ██╔════╝ ██╔══██╗ ██║ ██╔══██╗ ██╔══██╗%C_RESET%
echo %C_AMBER%   █████╗   ███████╗ ██║      ██████╔╝ ██║ ██████╔╝ ███████║%C_RESET%
echo %C_AMBER%   ██╔══╝   ╚════██║ ██║      ██╔══██╗ ██║ ██╔══██╗ ██╔══██║%C_RESET%
echo %C_ORANGE%   ███████╗ ███████║ ╚██████╗ ██║  ██║ ██║ ██████╔╝ ██║  ██║%C_RESET%
echo %C_ORANGE%   ╚══════╝ ╚══════╝  ╚═════╝ ╚═╝  ╚═╝ ╚═╝ ╚═════╝  ╚═╝  ╚═╝%C_RESET%
echo %C_DIM%  ───────────────────────────────────────────────────────────────%C_RESET%
echo %C_WHITE%   Suite de Productividad con IA%C_DIM%  ·  %C_AMBER%Build ^& Deploy Launcher%C_RESET%
echo %C_DIM%  ───────────────────────────────────────────────────────────────%C_RESET%
echo.

call "%~dp0build_exe.bat" %*
set "EXIT_CODE=%errorlevel%"

endlocal & exit /b %EXIT_CODE%
