@echo off
rem Abre el juego en una ventana. Tarda alrededor de un minuto en salir la portada.
set "UE=%USERPROFILE%\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe"
if not exist "%UE%" (
  echo No encuentro Unreal 5.9 en "%UE%".
  pause
  exit /b 1
)
start "" "%UE%" "%~dp0LatinaSur.uproject" /Game/LatinaSur/Mapas/L_LatinaSur -game -windowed -ResX=1600 -ResY=900 -WinX=160 -WinY=60 -NoVSync "-abslog=%~dp0Saved\Logs\juego_usuario.log" "-ExecCmds=DisableAllScreenMessages,t.MaxFPS 75"
