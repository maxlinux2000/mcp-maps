# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Detección y lectura de receptores GPS/GNSS USB (GPS, GLONASS, Galileo, BeiDou…) por puerto serie NMEA.

Multiplataforma con pyserial (+ pynmea2). Solo LEE: nunca escribe en el puerto. Pasos:
  1. enumerar puertos serie (serial.tools.list_ports) y quedarse con los que parecen receptores GNSS
     (VID/PID de fabricantes habituales, o palabras clave en la descripción);
  2. comprobar de forma pasiva que emiten frases NMEA válidas (checksum) probando velocidades habituales;
  3. leer en segundo plano RMC/GGA/GSA/GSV y exponer posición, fix, satélites por constelación y HDOP.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any, Callable

import i18n

logger = logging.getLogger("gps")

# (vid) -> fabricante probable. Muchos receptores baratos usan el chip USB-serie de su fabricante.
KNOWN_VIDS = {
    0x1546: "u-blox", 0x067B: "Prolific PL2303 (p. ej. GlobalSat BU-353)", 0x091E: "Garmin",
    0x0403: "FTDI", 0x10C4: "Silicon Labs CP210x", 0x1A86: "QinHeng CH340/CH9102",
    0x1199: "Sierra Wireless", 0x05C6: "Qualcomm", 0x0E8D: "MediaTek", 0x1E0E: "Quectel/Simcom",
    0x2C7C: "Quectel", 0x1BC7: "Telit",
}
GPS_WORDS = ("gps", "gnss", "glonass", "galileo", "beidou", "u-blox", "ublox", "sirf", "globalsat",
             "navilock", "bu-353", "vk-162", "vk-172", "vk162", "vk172", "mediatek", "gt-u7", "neo-6",
             "neo-7", "neo-m8", "neo-m9", "atgm336", "l76", "ag3335", "nmea")
SYSTEMS = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou", "BD": "BeiDou",
           "GQ": "QZSS", "GI": "NavIC", "PQ": "QZSS"}
BAUDS = (9600, 4800, 38400, 115200, 57600)
_NMEA = re.compile(r"^[$!][A-Z0-9]{5,}[^*]*\*([0-9A-Fa-f]{2})\s*$")


def nmea_valid(line: str) -> bool:
    m = _NMEA.match(line)
    if not m:
        return False
    body = line[1:line.rindex("*")]
    c = 0
    for ch in body:
        c ^= ord(ch)
    return c == int(m.group(1), 16)


def _serial():
    try:
        import serial
        import serial.tools.list_ports as lp
        return serial, lp
    except ImportError:
        return None, None


def available() -> bool:
    return _serial()[0] is not None


def list_candidates(probe_all: bool = False) -> list[dict]:
    """Puertos serie del sistema, con una puntuación de lo parecidos que son a un receptor GNSS."""
    serial, lp = _serial()
    if serial is None:
        return []
    out = []
    for p in lp.comports():
        text = " ".join(str(x or "") for x in (p.description, p.manufacturer, p.product, p.hwid)).lower()
        score = 0
        if p.vid in KNOWN_VIDS:
            score += 2
        if any(w in text for w in GPS_WORDS):
            score += 3
        if p.vid is not None:
            score += 1                      # USB
        if score == 0 and not probe_all:
            continue
        if score <= 1 and not probe_all and p.vid is None:
            continue
        out.append({"port": p.device, "description": p.description, "manufacturer": p.manufacturer,
                    "product": p.product, "vid": f"{p.vid:04x}" if p.vid is not None else None,
                    "pid": f"{p.pid:04x}" if p.pid is not None else None,
                    "chip": KNOWN_VIDS.get(p.vid), "score": score})
    out.sort(key=lambda d: -d["score"])
    return out


def _open(port: str, baud: int, timeout: float = 1.0):
    serial, _ = _serial()
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, baud, timeout
    s.dtr = False          # no provocar el reset de placas tipo Arduino al abrir
    s.rts = False
    s.open()
    return s


def probe(port: str, bauds: tuple[int, ...] = BAUDS, seconds: float = 2.5,
          want: int = 2) -> dict | None:
    """Escucha pasivamente: devuelve {'baud', 'talkers'} si ve frases NMEA válidas a alguna velocidad."""
    for baud in bauds:
        try:
            s = _open(port, baud)
        except Exception as e:
            raise PortError(port, e)
        try:
            ok, talkers, end = 0, set(), time.time() + seconds
            while time.time() < end:
                raw = s.readline()
                if not raw:
                    continue
                line = raw.decode("ascii", errors="ignore").strip()
                if nmea_valid(line):
                    ok += 1
                    talkers.add(line[1:3])
                    if ok >= want:
                        return {"baud": baud, "talkers": sorted(talkers)}
        finally:
            s.close()
    return None


class PortError(Exception):
    def __init__(self, port: str, err: Exception):
        self.port, self.err = port, err
        msg = str(err)
        if "13" in msg or "ermission" in msg or "denied" in msg.lower():
            msg = i18n.t("gps_perm", port=port)
        elif "busy" in msg.lower() or "in use" in msg.lower() or "16" in msg:
            msg = i18n.t("gps_busy", port=port)
        super().__init__(msg)


# --------------------------------------------------------------------------
class GPSManager:
    def __init__(self, cfg: dict, on_update: Callable[[dict], None] | None = None):
        self.cfg = cfg
        self.on_update = on_update
        self._stop = threading.Event()
        self._rescan = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._failed: dict[str, float] = {}
        self._last_push = 0.0
        self._reset()
        self.state["status"] = "starting"

    def _reset(self) -> None:
        self.state: dict[str, Any] = {
            "available": available(), "connected": False, "status": "no_device", "message": "",
            "port": None, "baud": None, "device": None, "fix": False, "lat": None, "lon": None,
            "altitude_m": None, "speed_kmh": None, "course_deg": None, "hdop": None,
            "satellites_used": None, "fix_type": None, "utc": None, "fix_age_s": None,
            "constellations_seen": [], "satellites_in_view": {}, "last_sentence_age_s": None,
        }
        self._sys_view: dict[str, int] = {}
        self._talkers: set[str] = set()
        self._t_fix = 0.0
        self._t_sentence = 0.0

    # -- control -------------------------------------------------------
    def start(self) -> None:
        if not self.cfg.get("gps_enabled", True):
            self.state.update(status="disabled", message=("gps_disabled", {}))
            return
        if not available():
            self.state.update(status="unavailable", message=("gps_nolib", {}))
            return
        self._thread = threading.Thread(target=self._run, name="gps", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._rescan.set()
        if self._thread:
            self._thread.join(timeout=4)

    def rescan(self) -> None:
        self._failed.clear()
        self._rescan.set()

    # -- estado --------------------------------------------------------
    def snapshot(self) -> dict:
        with self._lock:
            st = dict(self.state)
            if isinstance(st.get("message"), tuple):      # el texto se traduce al leerlo: idioma de cada llamada
                st["message"] = i18n.t(st["message"][0], **st["message"][1])
            st["satellites_in_view"] = dict(st["satellites_in_view"])
            st["constellations_seen"] = list(st["constellations_seen"])
        now = time.time()
        st["fix_age_s"] = round(now - self._t_fix, 1) if self._t_fix else None
        st["last_sentence_age_s"] = round(now - self._t_sentence, 1) if self._t_sentence else None
        if st["fix"] and (st["fix_age_s"] is None or st["fix_age_s"] > 5):
            st["fix"] = False                      # posición caducada
        return st

    def current_fix(self) -> dict | None:
        st = self.snapshot()
        if st["fix"] and st["lat"] is not None:
            return {"lat": st["lat"], "lon": st["lon"], "altitude_m": st["altitude_m"], "hdop": st["hdop"],
                    "satellites_used": st["satellites_used"], "age_s": st["fix_age_s"]}
        return None

    # -- bucle ---------------------------------------------------------
    def _find(self) -> tuple[str, int, dict] | None:
        want = str(self.cfg.get("gps_port") or "auto").strip()
        bauds = (int(self.cfg["gps_baud"]),) if int(self.cfg.get("gps_baud") or 0) else BAUDS
        if want.lower() not in ("auto", ""):
            cands = [{"port": want, "description": "configurado en mcp.json", "chip": None,
                      "vid": None, "pid": None, "manufacturer": None, "product": None}]
        else:
            cands = list_candidates(bool(self.cfg.get("gps_probe_all_ports")))
        if not cands:
            self.state.update(status="no_device", message=("gps_nodevice", {}))
            return None
        errors = []
        for c in cands:
            if time.time() - self._failed.get(c["port"], 0) < 60:
                continue
            self.state.update(status="probing", message=("gps_probing", {"port": c["port"]}))
            try:
                found = probe(c["port"], bauds)
            except PortError as e:
                errors.append(str(e))
                self._failed[c["port"]] = time.time()
                continue
            if found:
                return c["port"], found["baud"], c
            self._failed[c["port"]] = time.time()
            errors.append(f"{c['port']}: no emite NMEA")
        self.state.update(status="no_device",
                          message="; ".join(errors) if errors else ("gps_noreceiver", {}))
        return None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                found = self._find()
                if not found:
                    self._rescan.wait(10)
                    self._rescan.clear()
                    continue
                port, baud, dev = found
                self._read_loop(port, baud, dev)
            except Exception as e:                                  # nunca tumbar el servidor
                logger.exception("GPS: error inesperado")
                self.state.update(status="error", message=str(e))
                self._stop.wait(5)

    def _read_loop(self, port: str, baud: int, dev: dict) -> None:
        import pynmea2
        s = _open(port, baud)
        with self._lock:
            self._reset()
            self.state.update(connected=True, status="connected", message="", port=port, baud=baud,
                              device={k: dev.get(k) for k in ("description", "manufacturer", "product",
                                                              "vid", "pid", "chip")})
        logger.info("GPS conectado: %s @ %d (%s)", port, baud, dev.get("description"))
        try:
            while not self._stop.is_set():
                raw = s.readline()
                if not raw:
                    if self._t_sentence and time.time() - self._t_sentence > 10:
                        raise IOError("sin datos del receptor durante 10 s")
                    continue
                line = raw.decode("ascii", errors="ignore").strip()
                if not nmea_valid(line):
                    continue
                self._t_sentence = time.time()
                try:
                    self._handle(pynmea2.parse(line, check=False))
                except pynmea2.ParseError:
                    pass
        except Exception as e:
            logger.warning("GPS desconectado: %s", e)
            with self._lock:
                self._reset()
                self.state.update(status="disconnected", message=("gps_lost", {"port": port, "err": str(e)}))
            self._failed[port] = time.time() - 50          # reintento rápido (10 s)
            self._stop.wait(2)
        finally:
            try:
                s.close()
            except Exception:
                pass

    # -- NMEA ----------------------------------------------------------
    def _handle(self, m) -> None:
        talker, kind = m.talker, m.sentence_type
        sysname = SYSTEMS.get(talker)
        with self._lock:
            if sysname:
                self._talkers.add(sysname)
            st = self.state
            if kind == "RMC":
                st["utc"] = f"{m.datestamp} {m.timestamp}" if m.datestamp else None
                if m.status == "A" and m.latitude is not None:
                    st["lat"], st["lon"] = round(m.latitude, 7), round(m.longitude, 7)
                    st["speed_kmh"] = round(float(m.spd_over_grnd or 0) * 1.852, 1)
                    st["course_deg"] = float(m.true_course) if m.true_course not in (None, "") else None
                    st["fix"] = True
                    self._t_fix = time.time()
                else:
                    st["fix"] = False
            elif kind == "GGA":
                q = int(m.gps_qual or 0)
                if q > 0 and m.latitude is not None:
                    st["lat"], st["lon"] = round(m.latitude, 7), round(m.longitude, 7)
                    st["altitude_m"] = float(m.altitude) if m.altitude not in (None, "") else None
                    st["fix"] = True
                    self._t_fix = time.time()
                st["satellites_used"] = int(m.num_sats or 0)
                st["hdop"] = float(m.horizontal_dil) if m.horizontal_dil not in (None, "") else None
            elif kind == "GSA":
                st["fix_type"] = {"1": "none", "2": "2D", "3": "3D"}.get(str(m.mode_fix_type), None)
            elif kind == "GSV" and sysname:
                try:
                    self._sys_view[sysname] = int(m.num_sv_in_view or 0)
                except (TypeError, ValueError):
                    pass
            st["satellites_in_view"] = dict(self._sys_view)
            seen = set(self._talkers) | {k for k, v in self._sys_view.items() if v}
            st["constellations_seen"] = sorted(seen)
        self._push()

    def _push(self) -> None:
        if self.on_update and self.state["fix"] and time.time() - self._last_push >= 1.0:
            self._last_push = time.time()
            try:
                self.on_update(self.snapshot())
            except Exception:
                pass


# -- singleton ---------------------------------------------------------
_manager: GPSManager | None = None


def start(cfg: dict, on_update: Callable[[dict], None] | None = None) -> GPSManager:
    global _manager
    _manager = GPSManager(cfg, on_update)
    _manager.start()
    return _manager


def stop() -> None:
    if _manager:
        _manager.stop()


def snapshot() -> dict:
    return _manager.snapshot() if _manager else {"available": available(), "connected": False,
                                                 "status": "not_started", "message": "GPS no iniciado"}


def current_fix() -> dict | None:
    return _manager.current_fix() if _manager else None


def rescan() -> None:
    if _manager:
        _manager.rescan()
