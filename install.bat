@echo off
rem Copyright (C) 2026 maxlinux2000
rem SPDX-License-Identifier: GPL-3.0-or-later
rem MCP Maps: atajo de install.ps1 (mismo comportamiento, sin permisos de administrador ni preguntas)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
exit /b %errorlevel%
