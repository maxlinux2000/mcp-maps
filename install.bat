@echo off
rem MCP Maps: atajo de install.ps1 (mismo comportamiento, sin permisos de administrador ni preguntas)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
exit /b %errorlevel%
