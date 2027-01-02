#!/usr/bin/env python3
# Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba de humo del servidor ya instalado (Linux, macOS y Windows).

Arranca el servidor con su lanzador, como lo hace KASAII (en primer plano, sin terminal), comprueba lo esencial y lo
para como lo hace KASAII (SIGTERM al grupo de procesos, o `taskkill /T /F` en Windows).
Uso: python3 scripts/smoke_test.py <carpeta instalada>
"""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

# La consola de Windows usa cp1252 y no sabe imprimir «→», «✓»…: salida siempre en UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

WIN = os.name == "nt"
RESULTS: list[bool] = []


def check(name: str, ok: bool, extra: str = "") -> None:
    RESULTS.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra and not ok else ""), flush=True)


def http(url: str, method: str = "GET", body: bytes | None = None, headers: dict | None = None) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except OSError as e:
        return 0, str(e)


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    target = Path(sys.argv[1]).resolve()
    launcher = target / ("start-mcp-maps.bat" if WIN else "start-mcp-maps.sh")
    check("existe el lanzador", launcher.is_file())
    check("no hay servicios ni pausas en el lanzador", "pause" not in launcher.read_text(errors="ignore").lower())
    if not launcher.is_file():
        return 1
    mcp = json.loads((target / "mcp.json").read_text(encoding="utf-8"))
    mcp_port = urlparse(mcp["url"]).port
    log = open(target / "smoke.log", "w", encoding="utf-8")
    env = dict(os.environ, PYTHONUNBUFFERED="1", KASAII="1", KASAII_LANG="fr")
    kw = dict(cwd=str(target), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env)
    if WIN:
        proc = subprocess.Popen(["cmd", "/c", str(launcher)], creationflags=0x00000200 | 0x08000000, **kw)  # nuevo grupo, sin ventana
    else:
        proc = subprocess.Popen(["/bin/sh", str(launcher)], start_new_session=True, **kw)
    try:
        t0 = time.time()
        while time.time() - t0 < 60 and not port_open(mcp_port) and proc.poll() is None:
            time.sleep(0.5)
        check("el puerto MCP responde en menos de 60 s", port_open(mcp_port), f"salió con {proc.poll()}")
        mcp = json.loads((target / "mcp.json").read_text(encoding="utf-8"))
        base, web = mcp["url"].rsplit("/mcp", 1)[0], mcp.get("webui_url", "").rstrip("/")
        check("mcp.json trae url y webui_url", bool(base) and bool(web), json.dumps(mcp)[:200])
        hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        init = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1"}}}).encode()
        st, body = http(mcp["url"], "POST", init, hdr)
        check("MCP initialize", st == 200 and "serverInfo" in body, f"{st} {body[:120]}")
        check("visor (/) y configuración (/setup)", http(web + "/")[0] == 200 and http(web + "/setup")[0] == 200)
        st, js = http(web + "/i18n.js")
        check("/i18n.js trae las traducciones de i18n/*.json", st == 200 and '"fr"' in js and "/*__TR__*/" not in js)
        out = {}
        for tool, args in (("route", {"origin": "zzz", "destination": "yyy"}), ("gps_position", {})):
            call = json.dumps({"name": tool, "arguments": args}).encode()
            out[tool] = {lang: http(base + "/mcp/tools/call", "POST", call, {"Content-Type": "application/json", "X-Kasaii-Lang": lang})
                         for lang in ("es", "fr")}
            check(f"{tool}: el texto sale en el idioma de cada llamada", out[tool]["es"][0] == 200 and out[tool]["es"][1] != out[tool]["fr"][1],
                  f"{out[tool]['es'][1][:70]!r} / {out[tool]['fr'][1][:70]!r}")
        st, body = http(base + "/mcp/tools/call", "POST",
                        json.dumps({"name": "warnings_at", "arguments": {"lat": 39.49, "lon": -1.1}}).encode(),
                        {"Content-Type": "application/json"})
        check("sin servidor de avisos: «no_data», nunca «no hay avisos»",
              st == 200 and '"status": "no_data"' in body and "Do NOT say there are no warnings" in body, body[:160])
        st, body = http(web + "/api/layers")
        check("/api/layers responde (lista vacía sin otros servidores)", st == 200 and '"layers"' in body, body[:120])
        call = json.dumps({"name": "gps_position", "arguments": {}}).encode()
        st, _ = http(base + "/mcp/tools/call", "POST", call, {"Content-Type": "text/plain", "Origin": "https://evil.example"})
        check("POST con Origin ajeno → 403 (puerto MCP)", st == 403, str(st))
        st, _ = http(web + "/api/reset", "POST", b"{}", {"Content-Type": "text/plain", "Origin": "https://evil.example"})
        check("POST con Origin ajeno → 403 (visor)", st == 403, str(st))
        st, _ = http(web + "/api/health", "GET", None, {"Host": "evil.example"})
        check("Host ajeno → 403 (anti DNS-rebinding)", st == 403, str(st))
        st, _ = http(web + "/api/health")
        check("petición local sin Origin → 200", st == 200, str(st))
    finally:
        if WIN:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
    time.sleep(1)
    check("al parar, el puerto queda libre", not port_open(mcp_port))
    if not all(RESULTS):
        print("---- smoke.log (final) ----")
        print((target / "smoke.log").read_text(encoding="utf-8", errors="replace")[-2500:])
    print(f"{sum(RESULTS)}/{len(RESULTS)} comprobaciones correctas")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
