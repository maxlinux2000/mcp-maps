#!/usr/bin/env python3
# Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Comprueba las traducciones (contrato KASAII, «Reglas de los cuatro idiomas»).

Falla (código 1) si:
  · i18n/en.json, fr.json e it.json no tienen exactamente las mismas claves;
  · a algún idioma le falta una frase que el código usa, o le sobra una que ya no se usa;
  · una traducción está vacía o sus marcadores ({0}, {name}) no coinciden con los del español.
La clave de cada fichero es la frase en español. Uso: python3 scripts/check_i18n.py
"""
from __future__ import annotations

import ast
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

# La consola de Windows usa cp1252 y no sabe imprimir «→», «✓»…: salida siempre en UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("en", "fr", "it", "de")
PH = re.compile(r"\{[A-Za-z0-9_]*\}")


def dict_values(path: Path, name: str) -> list[str]:
    """Valores de un diccionario literal `NAME = {...}` (o `NAME: ... = {...}`) de un .py o .html."""
    src = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        for node in ast.walk(ast.parse(src)):
            tgt = getattr(node, "target", None) or (node.targets[0] if isinstance(node, ast.Assign) else None)
            if isinstance(tgt, ast.Name) and tgt.id == name and getattr(node, "value", None) is not None:
                return list(ast.literal_eval(node.value).values())
        raise SystemExit(f"no encuentro {name} en {path}")
    m = re.search(r"const " + name + r"=(\{.*?\});[^\n]*\n", src, re.S)
    if not m:
        raise SystemExit(f"no encuentro {name} en {path}")
    return list(json.loads(m.group(1)).values())


class Html(HTMLParser):
    """Frases de index.html marcadas con data-i18n, data-i18n-title, data-i18n-ph y data-i18n-html."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._stack: list[tuple[str, str | None, list[str]]] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in ("data-i18n-title", "data-i18n-ph"):
            if a.get(k):
                self.out.append(a[k])
        if "data-i18n" in a:
            self._stack.append((tag, a["data-i18n"] or None, []))

    def handle_data(self, data):
        for _, _, buf in self._stack:
            buf.append(data)

    def handle_endtag(self, tag):
        if self._stack and self._stack[-1][0] == tag:
            _, key, buf = self._stack.pop()
            if key and key != "\0html":
                self.out.append(key)
            else:
                text = "".join(buf).strip()
                if text:
                    self.out.append(text)


def html_inner(path: Path) -> list[str]:
    """Contenido HTML (con etiquetas) de los elementos con data-i18n-html."""
    src = path.read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"<(\w+)[^>]*\bdata-i18n-html\b[^>]*>(.*?)</\1>", src, re.S) for m in [re.match(r"(.*)", m.group(2), re.S)]]


def js_literals(path: Path) -> list[str]:
    """Primer argumento literal de cada llamada `_("…")` de app.js."""
    src = path.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"""(?<![\w$.])_\(\s*(["'`])((?:\\.|(?!\1).)*?)\1""", src, re.S):
        q, body = m.group(1), m.group(2)
        out.append(bytes(body, "utf-8").decode("unicode_escape").encode("latin-1", "ignore").decode("utf-8", "ignore")
                   if "\\" in body and q != "`" else body)
    return out


def main() -> int:
    err: list[str] = []
    tabs = {}
    for l in LANGS:
        try:
            tabs[l] = json.loads((ROOT / "i18n" / f"{l}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            err.append(f"{l}.json: {e}")
    if err:
        print("\n".join(err)); return 1
    ref = set(tabs["en"])
    for l in LANGS[1:]:
        for k in sorted(ref - set(tabs[l])):
            err.append(f"{l}.json: falta «{k[:70]}»")
        for k in sorted(set(tabs[l]) - ref):
            err.append(f"{l}.json: sobra «{k[:70]}» (no está en en.json)")
    used: set[str] = set()
    sys.path.insert(0, str(ROOT / "server"))
    used |= set(dict_values(ROOT / "server" / "i18n.py", "ES"))
    used |= set(dict_values(ROOT / "install.py", "ES"))
    used |= set(dict_values(ROOT / "webui" / "setup.html", "ES"))
    h = Html(); h.feed((ROOT / "webui" / "index.html").read_text(encoding="utf-8")); used |= set(h.out)
    used |= set(html_inner(ROOT / "webui" / "index.html"))
    used |= {s for s in js_literals(ROOT / "webui" / "app.js")}
    used.discard("")
    for k in sorted(used - ref):
        err.append(f"sin traducir en el código: «{k[:70]}»")
    for k in sorted(ref - used):
        err.append(f"sobra en i18n/*.json (ya no se usa): «{k[:70]}»")
    for l, tab in tabs.items():
        for k, v in tab.items():
            if not str(v).strip():
                err.append(f"{l}.json: traducción vacía de «{k[:60]}»")
            elif sorted(PH.findall(k)) != sorted(PH.findall(v)):
                err.append(f"{l}.json: marcadores distintos en «{k[:60]}» ({PH.findall(k)} ≠ {PH.findall(v)})")
    # README en los cinco idiomas: misma barra de banderas y mismas secciones
    flags = None
    counts = set()
    for f in ("README.md", "README.en.md", "README.fr.md", "README.it.md", "README.de.md"):
        try:
            txt = (ROOT / f).read_text(encoding="utf-8")
        except OSError:
            err.append(f"falta {f}"); continue
        first = txt.splitlines()[0] if txt else ""
        flags = flags or first
        if first != flags or "README.de.md" not in first:
            err.append(f"{f}: la primera línea debe ser la misma barra de banderas en los cinco README")
        counts.add(len(re.findall(r"^## ", txt, re.M)))
    if len(counts) > 1:
        err.append(f"los README no tienen el mismo número de secciones: {sorted(counts)}")
    if err:
        print(f"{len(err)} problema(s) de traducciones:")
        print("\n".join("  - " + e for e in err[:80]))
        return 1
    print(f"Traducciones correctas: {len(ref)} frases × {len(LANGS)} idiomas (en, fr, it, de) + es de origen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
