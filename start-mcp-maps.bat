@echo off
rem start-mcp-maps.bat: arranca el servidor de mapas en primer plano (lo lanza KASAII)
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 server\mcp_server.py %*
