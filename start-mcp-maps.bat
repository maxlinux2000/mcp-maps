@echo off
rem Copyright (C) 2026 maxlinux2000
rem SPDX-License-Identifier: GPL-3.0-or-later
rem start-mcp-maps.bat: arranca el servidor de mapas en primer plano (lo lanza KASAII)
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 server\mcp_server.py %*
