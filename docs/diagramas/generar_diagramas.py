#!/usr/bin/env python3
# ruff: noqa: E501, S311, B905  (script de dibujo: líneas largas con textos; la semilla del azar es fija a propósito)
"""Genera los tres diagramas de Excalidraw de la documentación (spec 15, §3).

    python3 docs/diagramas/generar_diagramas.py

Solo usa la biblioteca estándar. Escribe, junto a este script:

    01-arquitectura-stack.excalidraw
    02-desarrollo-despliegue.excalidraw
    03-recorrido-usuario.excalidraw

Las imágenes PNG se exportan desde Excalidraw (excalidraw.com, Exportar imagen, PNG, «Incrustar
escena» activo, escala 2x, fondo blanco) y se guardan con el mismo nombre y extensión .png. Las
del repositorio se exportaron con un navegador sin interfaz sobre Excalidraw 0.18, sin añadir
ninguna dependencia al proyecto.

Estilo (spec 15, §3.2): fuente Excalifont (fontFamily 5) en todos los textos, trazo a mano
(roughness 1, strokeWidth 2, esquinas redondeadas), paleta de marca y una zona de color por capa,
con la misma asignación en los tres diagramas. Los anchos de texto salen de la medición real de
Excalifont (tabla _W, en em), así que ninguna caja recorta su texto. Al terminar, el script
comprueba que ningún texto baja de 16 px, que no hay cajas solapadas y que ninguna flecha
atraviesa una caja ajena; si algo falla, no escribe el fichero.

Solo se dibuja lo que existe en el repositorio (módulos, comandos, workflows y pantallas reales).
Sin URLs, identificadores de proyecto ni nombres reales de servicios (spec 15, §2.2).
"""

import json
import random
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent

INK = "#0F2D5B"  # azul oscuro de marca: títulos y trazos principales
ACCENT = "#2863EB"  # azul de marca: destacados
EXT_STROKE = "#B7791F"  # trazo de los servicios externos
FILL = {
    "client": "#DCEBFF",  # navegador y frontend
    "api": "#E6E0FF",  # API (FastAPI)
    "ia": "#FFE5CC",  # IA
    "data": "#D5F5E8",  # datos
    "platform": "#EFEAE0",  # plataforma y CI
    "external": "#FFF1B8",  # servicio externo
    "local": "#E3F5D8",  # entorno local (diagrama 2)
}
LINE_HEIGHT = 1.25
MIN_FONT = 16

# Ancho de cada carácter de Excalifont, en em (medido en Chrome). Sin otros símbolos: lo que no
# está aquí no se usa en los textos (se vería con una fuente de reserva).
_W = {
    " ": 0.4,
    "!": 0.31,
    '"': 0.37,
    "#": 0.78,
    "$": 0.72,
    "%": 0.93,
    "&": 0.72,
    "'": 0.22,
    "(": 0.44,
    ")": 0.4,
    "*": 0.52,
    "+": 0.55,
    ",": 0.26,
    "-": 0.41,
    ".": 0.27,
    "/": 0.56,
    "0": 0.66,
    "1": 0.43,
    "2": 0.7,
    "3": 0.61,
    "4": 0.58,
    "5": 0.62,
    "6": 0.64,
    "7": 0.56,
    "8": 0.64,
    "9": 0.63,
    ":": 0.26,
    ";": 0.3,
    "<": 0.55,
    "=": 0.55,
    ">": 0.55,
    "?": 0.47,
    "@": 0.83,
    "A": 0.68,
    "B": 0.76,
    "C": 0.63,
    "D": 0.78,
    "E": 0.71,
    "F": 0.66,
    "G": 0.78,
    "H": 0.57,
    "I": 0.54,
    "J": 0.57,
    "K": 0.61,
    "L": 0.54,
    "M": 0.77,
    "N": 0.63,
    "O": 0.77,
    "P": 0.7,
    "Q": 0.77,
    "R": 0.74,
    "S": 0.62,
    "T": 0.86,
    "U": 0.73,
    "V": 0.59,
    "W": 0.79,
    "X": 0.63,
    "Y": 0.56,
    "Z": 0.83,
    "[": 0.47,
    "\\": 0.59,
    "]": 0.5,
    "^": 0.51,
    "_": 0.67,
    "`": 0.6,
    "a": 0.58,
    "b": 0.55,
    "c": 0.5,
    "d": 0.6,
    "e": 0.54,
    "f": 0.5,
    "g": 0.55,
    "h": 0.57,
    "i": 0.24,
    "j": 0.33,
    "k": 0.53,
    "l": 0.22,
    "m": 0.66,
    "n": 0.53,
    "o": 0.6,
    "p": 0.54,
    "q": 0.54,
    "r": 0.41,
    "s": 0.54,
    "t": 0.55,
    "u": 0.55,
    "v": 0.52,
    "w": 0.69,
    "x": 0.59,
    "y": 0.53,
    "z": 0.57,
    "{": 0.5,
    "|": 0.3,
    "}": 0.54,
    "~": 0.67,
    "¡": 0.29,
    "¿": 0.45,
    "Á": 0.68,
    "É": 0.71,
    "Í": 0.54,
    "Ñ": 0.63,
    "Ó": 0.77,
    "Ú": 0.73,
    "Ü": 0.73,
    "á": 0.54,
    "é": 0.55,
    "í": 0.24,
    "ñ": 0.53,
    "ó": 0.56,
    "ú": 0.51,
    "ü": 0.51,
}


def text_width(text: str, size: float) -> float:
    missing = {c for c in text if c not in _W}
    if missing:
        raise ValueError(f"carácter sin medir en Excalifont: {sorted(missing)} en {text!r}")
    return sum(_W[c] for c in text) * size


def wrap(text: str, size: float, max_width: float) -> list[str]:
    """Ajuste de línea por palabras. Respeta los saltos de línea explícitos."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split(" "):
            candidate = word if not current else f"{current} {word}"
            if text_width(candidate, size) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    for line in lines:
        if text_width(line, size) > max_width + 0.5:
            raise ValueError(f"la palabra no cabe en {max_width:.0f}px: {line!r}")
    return lines


class Scene:
    def __init__(self, name: str) -> None:
        self.name = name
        self.elements: list[dict] = []
        self.shapes: dict[str, dict] = {}  # key -> {x, y, w, h, kind}
        self.texts: list[dict] = []  # {x, y, w, h, group} (para detectar solapes)
        self.arrows: list[dict] = []
        self._rng = random.Random(name)

    # --- base ---------------------------------------------------------------------------------
    def _base(self, kind: str, key: str, x: float, y: float, w: float, h: float, **kw) -> dict:
        el = {
            "id": key,
            "type": kind,
            "x": round(x, 1),
            "y": round(y, 1),
            "width": round(w, 1),
            "height": round(h, 1),
            "angle": 0,
            "strokeColor": INK,
            "backgroundColor": "transparent",
            "fillStyle": "solid",
            "strokeWidth": 2,
            "strokeStyle": "solid",
            "roughness": 1,
            "opacity": 100,
            "groupIds": [],
            "frameId": None,
            "roundness": None,
            "seed": self._rng.randrange(1, 2**31),
            "version": 1,
            "versionNonce": self._rng.randrange(1, 2**31),
            "isDeleted": False,
            "boundElements": [],
            "updated": 1700000000000,
            "link": None,
            "locked": False,
        }
        el.update(kw)
        if any(k2 in self._ids() for k2 in [key]):
            raise ValueError(f"id repetido: {key}")
        self.elements.append(el)
        return el

    def _ids(self) -> set[str]:
        return {e["id"] for e in self.elements}

    # --- texto --------------------------------------------------------------------------------
    def _text(
        self,
        key: str,
        x: float,
        y: float,
        lines: list[str],
        size: float,
        color: str,
        align: str = "left",
        container: str | None = None,
        group: list[str] | None = None,
    ) -> dict:
        if size < MIN_FONT:
            raise ValueError(f"fuente de {size}px por debajo de {MIN_FONT}px: {lines}")
        width = max(text_width(line, size) for line in lines)
        height = len(lines) * size * LINE_HEIGHT
        text = "\n".join(lines)
        el = self._base(
            "text",
            key,
            x,
            y,
            width,
            height,
            strokeColor=color,
            groupIds=group or [],
            text=text,
            originalText=text,
            fontSize=size,
            fontFamily=5,
            textAlign=align,
            verticalAlign="middle" if container else "top",
            containerId=container,
            autoResize=True,
            lineHeight=LINE_HEIGHT,
        )
        if not container:
            self.texts.append(
                {"x": x, "y": y, "w": width, "h": height, "group": tuple(group or ())}
            )
        return el

    def label(
        self,
        key: str,
        x: float,
        y: float,
        text: str,
        size: float = 16,
        color: str = INK,
        max_width: float | None = None,
        align: str = "left",
    ) -> float:
        """Texto suelto. `x` es el borde izquierdo (o el centro si align='center'). Devuelve su alto."""
        lines = wrap(text, size, max_width) if max_width else text.split("\n")
        width = max(text_width(line, size) for line in lines)
        left = x - width / 2 if align == "center" else x
        el = self._text(key, left, y, lines, size, color, align)
        return el["height"]

    def title(self, text: str, center_x: float) -> None:
        self.label("titulo", center_x, 0, text, 28, INK, align="center")

    # --- formas -------------------------------------------------------------------------------
    def zone(
        self,
        key: str,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        title: str | None = None,
        stroke: str = INK,
        dashed: bool = False,
    ) -> None:
        self._base(
            "rectangle",
            key,
            x,
            y,
            w,
            h,
            backgroundColor=fill,
            strokeColor=stroke,
            strokeStyle="dashed" if dashed else "solid",
            strokeWidth=1,
            roundness={"type": 3},
            opacity=70,
        )
        self.shapes[key] = {"x": x, "y": y, "w": w, "h": h, "kind": "zone"}
        if title:
            self.label(f"{key}_titulo", x + 12, y + 8, title, 18, INK)

    def fit_zone(self, key: str, bottom: float) -> None:
        """Ajusta la altura de una zona (creada antes que su contenido, para quedar detrás)."""
        shape = self.shapes[key]
        shape["h"] = bottom - shape["y"]
        for el in self.elements:
            if el["id"] == key:
                el["height"] = round(shape["h"], 1)

    def box(
        self,
        key: str,
        x: float,
        y: float,
        w: float,
        text: str,
        fill: str,
        h: float | None = None,
        stroke: str = INK,
        size: float = 16,
        pad: float = 12,
        heading: str | None = None,
        dashed: bool = False,
        stroke_width: float = 2,
    ) -> float:
        """Caja redondeada con texto centrado. Con `heading`, un título de 18 px y el texto debajo
        (grupo). Alto automático si no se indica. Devuelve el borde inferior."""
        inner = w - 2 * pad - 8
        body = wrap(text, size, inner) if text else []
        head = wrap(heading, 18, inner) if heading else []
        text_h = (
            len(head) * 18 * LINE_HEIGHT
            + len(body) * size * LINE_HEIGHT
            + (6 if head and body else 0)
        )
        height = h if h is not None else text_h + 2 * pad
        if text_h > height - 2 * pad + 0.5:
            raise ValueError(
                f"el texto de {key!r} no cabe: necesita {text_h + 2 * pad:.0f}px y hay {height:.0f}px"
            )
        rect = self._base(
            "rectangle",
            key,
            x,
            y,
            w,
            height,
            backgroundColor=fill,
            strokeColor=stroke,
            strokeWidth=stroke_width,
            strokeStyle="dashed" if dashed else "solid",
            roundness={"type": 3},
        )
        self.shapes[key] = {"x": x, "y": y, "w": w, "h": height, "kind": "box"}
        if not head:
            tid = f"{key}_t"
            lines = body
            tw_ = max(text_width(line, size) for line in lines)
            th = len(lines) * size * LINE_HEIGHT
            self._text(
                tid,
                x + (w - tw_) / 2,
                y + (height - th) / 2,
                lines,
                size,
                INK,
                "center",
                container=key,
            )
            rect["boundElements"].append({"type": "text", "id": tid})
        else:
            group = [f"{key}_g"]
            rect["groupIds"] = group
            cursor = y + (height - text_h) / 2
            hw = max(text_width(line, 18) for line in head)
            self._text(f"{key}_h", x + (w - hw) / 2, cursor, head, 18, INK, "center", group=group)
            cursor += len(head) * 18 * LINE_HEIGHT + 6
            if body:
                bw = max(text_width(line, size) for line in body)
                self._text(
                    f"{key}_t", x + (w - bw) / 2, cursor, body, size, INK, "center", group=group
                )
        return y + height

    def badge(self, key: str, cx: float, cy: float, number: int) -> None:
        d = 34
        group = [f"{key}_g"]
        el = self._base(
            "ellipse",
            key,
            cx - d / 2,
            cy - d / 2,
            d,
            d,
            backgroundColor=ACCENT,
            strokeColor=INK,
            groupIds=group,
            roundness={"type": 2},
        )
        label = str(number)
        lw = text_width(label, 16)
        tid = f"{key}_t"
        self._text(
            tid, cx - lw / 2, cy - 10, [label], 16, "#FFFFFF", "center", container=key, group=group
        )
        el["boundElements"].append({"type": "text", "id": tid})
        self.shapes[key] = {"x": cx - d / 2, "y": cy - d / 2, "w": d, "h": d, "kind": "badge"}

    # --- flechas ------------------------------------------------------------------------------
    def _point(self, key: str, side: str, at: float = 0.5) -> tuple[float, float]:
        s = self.shapes[key]
        if side == "R":
            return s["x"] + s["w"], s["y"] + s["h"] * at
        if side == "L":
            return s["x"], s["y"] + s["h"] * at
        if side == "T":
            return s["x"] + s["w"] * at, s["y"]
        return s["x"] + s["w"] * at, s["y"] + s["h"]

    def arrow(
        self,
        key: str,
        a: str,
        side_a: str,
        b: str,
        side_b: str,
        at_a: float = 0.5,
        at_b: float = 0.5,
        mid: float | None = None,
        dashed: bool = False,
        color: str = INK,
        both: bool = False,
    ) -> None:
        p = self._point(a, side_a, at_a)
        q = self._point(b, side_b, at_b)
        if mid is None:
            pts = [p, q]
        elif side_a in "LR":
            pts = [p, (mid, p[1]), (mid, q[1]), q]
        else:
            pts = [p, (p[0], mid), (q[0], mid), q]
        xs = [pt[0] for pt in pts]
        ys = [pt[1] for pt in pts]
        rel = [[round(pt[0] - p[0], 1), round(pt[1] - p[1], 1)] for pt in pts]
        el = self._base(
            "arrow",
            key,
            p[0],
            p[1],
            max(xs) - min(xs),
            max(ys) - min(ys),
            strokeColor=color,
            strokeStyle="dashed" if dashed else "solid",
            roundness={"type": 2},
            points=rel,
            lastCommittedPoint=None,
            startArrowhead="arrow" if both else None,
            endArrowhead="arrow",
            elbowed=False,
            startBinding={"elementId": a, "focus": 0, "gap": 1},
            endBinding={"elementId": b, "focus": 0, "gap": 1},
        )
        for shape_key in (a, b):
            for el2 in self.elements:
                if el2["id"] == shape_key:
                    el2["boundElements"].append({"type": "arrow", "id": key})
        self.arrows.append({"key": key, "pts": pts, "a": a, "b": b})
        _ = el

    # --- comprobaciones y salida --------------------------------------------------------------
    def check(self) -> None:
        problems: list[str] = []
        boxes = {k: s for k, s in self.shapes.items() if s["kind"] == "box"}
        keys = list(boxes)
        for i, ka in enumerate(keys):
            for kb in keys[i + 1 :]:
                if _overlap(boxes[ka], boxes[kb]):
                    problems.append(f"cajas solapadas: {ka} y {kb}")
        for t in self.texts:
            for k, s in boxes.items():
                if _overlap(t, s) and not any(g.startswith(k) for g in t["group"]):
                    problems.append(
                        f"texto suelto solapado con la caja {k}: {t['x']:.0f},{t['y']:.0f}"
                    )
        for i, ta in enumerate(self.texts):
            for tb in self.texts[i + 1 :]:
                if _overlap(ta, tb):
                    problems.append(
                        f"textos solapados: {ta['x']:.0f},{ta['y']:.0f} y {tb['x']:.0f},{tb['y']:.0f}"
                    )
        for arrow in self.arrows:
            for (x1, y1), (x2, y2) in zip(arrow["pts"], arrow["pts"][1:]):
                for k, s in boxes.items():
                    if k in (arrow["a"], arrow["b"]):
                        continue
                    if _segment_hits(x1, y1, x2, y2, s):
                        problems.append(f"la flecha {arrow['key']} atraviesa la caja {k}")
                for t in self.texts:
                    if _segment_hits(
                        x1,
                        y1,
                        x2,
                        y2,
                        {**t, "x": t["x"] + 1, "y": t["y"] + 1, "w": t["w"] - 2, "h": t["h"] - 2},
                    ):
                        problems.append(
                            f"la flecha {arrow['key']} atraviesa un texto en {t['x']:.0f},{t['y']:.0f}"
                        )
        for el in self.elements:
            if el["type"] == "text" and (el["fontFamily"] != 5 or el["fontSize"] < MIN_FONT):
                problems.append(f"texto {el['id']} sin Excalifont o menor de {MIN_FONT}px")
        if problems:
            raise SystemExit(f"[{self.name}] " + f"\n[{self.name}] ".join(problems))

    def write(self) -> Path:
        self.check()
        doc = {
            "type": "excalidraw",
            "version": 2,
            "source": "https://excalidraw.com",
            "elements": self.elements,
            "appState": {
                "gridSize": None,
                "viewBackgroundColor": "#ffffff",
                "currentItemFontFamily": 5,
                "currentItemRoughness": 1,
                "currentItemStrokeWidth": 2,
                "currentItemRoundness": "round",
            },
            "files": {},
        }
        path = OUT / f"{self.name}.excalidraw"
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return path


def _overlap(a: dict, b: dict) -> bool:
    return (
        a["x"] < b["x"] + b["w"]
        and b["x"] < a["x"] + a["w"]
        and a["y"] < b["y"] + b["h"]
        and b["y"] < a["y"] + a["h"]
    )


def _segment_hits(x1: float, y1: float, x2: float, y2: float, s: dict) -> bool:
    """¿El segmento (horizontal, vertical o diagonal) entra en el rectángulo? Muestreo fino."""
    steps = 200
    for i in range(steps + 1):
        x = x1 + (x2 - x1) * i / steps
        y = y1 + (y2 - y1) * i / steps
        if s["x"] + 1 < x < s["x"] + s["w"] - 1 and s["y"] + 1 < y < s["y"] + s["h"] - 1:
            return True
    return False


def legend(
    scene: Scene,
    y: float,
    items: list[tuple[str, str, str]],
    width: float = 840,
    arrows: list[tuple[str, bool]] | None = None,
) -> float:
    """Leyenda en filas de dos columnas. items = (clave, relleno, texto). Devuelve el borde inferior."""
    scene.label("leyenda_t", 0, y, "Leyenda", 18, INK)
    y += 30
    col_w = width / 2
    for i, (key, fill, text) in enumerate(items):
        x = (i % 2) * col_w
        row_y = y + (i // 2) * 34
        stroke = EXT_STROKE if fill == FILL["external"] else INK
        scene._base(
            "rectangle",
            f"leg_{key}",
            x,
            row_y,
            30,
            22,
            backgroundColor=fill,
            strokeColor=stroke,
            strokeWidth=2,
            roundness={"type": 3},
        )
        scene.label(f"leg_{key}_t", x + 40, row_y, text, 16, INK)
    y += ((len(items) + 1) // 2) * 34 + 4
    for i, (text, dashed) in enumerate(arrows or []):
        row_y = y + i * 34
        scene._base(
            "arrow",
            f"leg_a{i}",
            0,
            row_y + 11,
            52,
            0,
            strokeStyle="dashed" if dashed else "solid",
            roundness={"type": 2},
            points=[[0, 0], [52, 0]],
            lastCommittedPoint=None,
            startBinding=None,
            endBinding=None,
            startArrowhead=None,
            endArrowhead="arrow",
            elbowed=False,
        )
        scene.label(f"leg_a{i}_t", 66, row_y, text, 16, INK)
    return y + len(arrows or []) * 34


# ==============================================================================================
# Diagrama 1: arquitectura completa del stack
# ==============================================================================================
def diagram_architecture() -> Path:
    s = Scene("01-arquitectura-stack")
    s.title("MoveEasy: arquitectura del stack", 420)

    # Usuario y mapa
    s.zone("z_user", 0, 56, 840, 128, FILL["client"], "Usuario")
    s.box("pc", 24, 96, 190, "Navegador en PC", FILL["client"], h=56)
    s.box("mobile", 232, 90, 250, "Navegador en el móvil (con cámara)", FILL["client"], h=68)
    s.box(
        "maps",
        650,
        90,
        170,
        "Google Maps Embed (iframe)",
        FILL["external"],
        h=68,
        stroke=EXT_STROKE,
    )
    s.arrow("a_maps", "mobile", "R", "maps", "L", dashed=True, color=ACCENT)
    s.label("a_maps_t", 492, 130, "iframe directo,\nsin pasar por la API", 16, INK)

    # Frontend
    s.zone("z_front", 0, 214, 840, 140, FILL["client"], "Frontend")
    s.box(
        "front",
        24,
        252,
        792,
        "Next.js 16 (App Router) + React 19 + TypeScript + Tailwind 4, servicio en Cloud Run\nEl navegador solo habla con el frontend, que reenvía /api/* a la API",
        FILL["client"],
        h=80,
    )
    s.arrow("a_pc", "pc", "B", "front", "T", at_a=0.97, at_b=0.2323)
    s.arrow("a_mobile", "mobile", "B", "front", "T", at_a=0.5, at_b=0.4205)
    s.label("a_https_t", 366, 196, "HTTPS", 16, INK)

    # API
    s.zone(
        "z_api", 0, 384, 840, 536, FILL["api"], "API: FastAPI (Python 3.11+), servicio en Cloud Run"
    )
    s.label(
        "api_sub", 12, 418, "Clean Architecture: las dependencias apuntan hacia el dominio", 16, INK
    )
    s.arrow("a_front_api", "front", "B", "z_api", "T", at_a=0.5, at_b=0.5)
    s.label("a_api_t", 428, 360, "/api/*", 16, INK)
    layer_x, layer_w = 24, 280
    s.box(
        "l_infra",
        layer_x,
        452,
        layer_w,
        "Infraestructura e interfaces: FastAPI, SQLAlchemy, Gemini, ReportLab",
        "#EDE9FF",
        h=106,
    )
    s.box(
        "l_app",
        layer_x,
        582,
        layer_w,
        "Casos de uso: orquestan las reglas y definen los puertos",
        "#E1DAFF",
        h=106,
    )
    s.box(
        "l_dom",
        layer_x,
        712,
        layer_w,
        "Dominio: reglas puras (volumen, cajas, presupuesto, plan)",
        "#D3C9FF",
        h=106,
    )
    s.arrow("a_l1", "l_infra", "B", "l_app", "T")
    s.arrow("a_l2", "l_app", "B", "l_dom", "T")
    modules = [
        ("m1", "Autenticación y registro (control de registro y captcha)"),
        ("m2", "Análisis de habitaciones (visión con IA)"),
        ("m3", "Objetos y cajas (catálogo de volúmenes)"),
        ("m4", "Etiquetas PDF con código QR"),
        ("m5", "Planificador y checklist por fases"),
        ("m6", "Presupuesto orientativo"),
        ("m7", "Asistente de chat (RAG y herramientas de lectura)"),
    ]
    for i, (key, text) in enumerate(modules):
        col, row = divmod(i, 4)
        s.box(key, 330 + col * 250, 452 + row * 92, 236, text, FILL["api"], h=84, stroke=INK)
    s.box(
        "controls",
        24,
        836,
        792,
        "Controles de coste y abuso: cuota diaria por usuario, tope global diario y registro cerrado o abierto (conmutable)",
        "#FFFFFF",
        h=64,
        stroke=ACCENT,
    )

    # IA y datos
    s.zone("z_ia", 0, 950, 540, 190, FILL["ia"], "IA")
    s.box(
        "gemini",
        24,
        990,
        236,
        "Gemini (Google AI Studio): visión, texto y embeddings",
        FILL["external"],
        h=124,
        stroke=EXT_STROKE,
    )
    s.box(
        "langgraph",
        280,
        990,
        244,
        "LangGraph y RAG: orquestan el asistente (se ejecutan dentro de la API)",
        FILL["ia"],
        h=124,
    )
    s.zone("z_data", 560, 950, 280, 190, FILL["data"], "Datos")
    s.box(
        "supabase",
        584,
        990,
        232,
        "PostgreSQL con pgvector en Supabase (session pooler)",
        FILL["external"],
        h=124,
        stroke=EXT_STROKE,
    )
    s.arrow("a_gemini", "z_api", "B", "gemini", "T", at_a=0.169, at_b=0.5)
    s.arrow("a_lg", "z_api", "B", "langgraph", "T", at_a=0.481, at_b=0.5)
    s.arrow("a_db", "z_api", "B", "supabase", "T", at_a=0.833, at_b=0.5)
    s.label("a_gemini_t", 150, 926, "HTTPS", 16, INK)
    s.label("a_db_t", 708, 926, "SQL con TLS", 16, INK)

    # Lema, privacidad, plataforma
    s.box(
        "lema",
        0,
        1170,
        840,
        "La IA propone, las reglas calculan: el volumen sale del catálogo propio, no del modelo",
        "#FFFFFF",
        h=64,
        stroke=ACCENT,
        size=18,
        stroke_width=3,
    )
    s.box(
        "privacidad",
        0,
        1256,
        840,
        "Privacidad: las fotos se descartan tras el análisis y el chat no se persiste",
        "#FFFFFF",
        h=52,
    )
    s.box(
        "plataforma",
        0,
        1330,
        840,
        "Plataforma: Docker, Cloud Run, Artifact Registry y GitHub Actions (el detalle está en el diagrama 2)",
        FILL["platform"],
        h=64,
    )

    legend(
        s,
        1424,
        [
            ("c", FILL["client"], "Cliente: navegador y frontend"),
            ("a", FILL["api"], "API: FastAPI"),
            ("i", FILL["ia"], "IA propia del sistema"),
            ("d", FILL["data"], "Datos"),
            ("p", FILL["platform"], "Plataforma"),
            ("e", FILL["external"], "Servicio externo"),
        ],
        arrows=[
            ("Línea continua: llamada síncrona", False),
            ("Línea discontinua: acceso directo del navegador", True),
        ],
    )
    return s.write()


# ==============================================================================================
# Diagrama 2: desarrollo, pruebas y despliegue
# ==============================================================================================
def diagram_deploy() -> Path:
    s = Scene("02-desarrollo-despliegue")
    s.title("MoveEasy: desarrollo, pruebas y despliegue", 420)
    c1, c2, c3, cw, bw = 0, 300, 600, 240, 220  # columnas, ancho de zona y de caja
    top = 56

    # --- 1. Desarrollo ---
    s.zone("z_dev", c1, top, cw, 100, FILL["client"], "Desarrollo")
    y = s.box(
        "a1", c1 + 10, 108, bw, "Spec en Markdown, preparada en el chat con Claude", FILL["client"]
    )
    y = s.box(
        "a2", c1 + 10, y + 56, bw, "Claude Code en VS Code implementa la spec", FILL["client"]
    )
    y = s.box(
        "a3",
        c1 + 10,
        y + 56,
        bw,
        "Rama feat/* con commits pequeños (Conventional Commits)",
        FILL["client"],
    )
    y = s.box(
        "a4", c1 + 10, y + 56, bw, "Tests y lint en local: make test y make lint", FILL["client"]
    )
    y = s.box(
        "sdd",
        c1 + 10,
        y + 40,
        bw,
        "Ciclo SDD: spec, Claude Code, tests, PR y CI",
        "#FFFFFF",
        stroke=ACCENT,
        stroke_width=3,
    )
    s.fit_zone("z_dev", y + 16)
    for i, (a, b) in enumerate((("a1", "a2"), ("a2", "a3"), ("a3", "a4")), start=1):
        s.arrow(f"f{i}", a, "B", b, "T")
        mid = (s.shapes[a]["y"] + s.shapes[a]["h"] + s.shapes[b]["y"]) / 2
        s.badge(f"n{i}", c1 + 10 + bw / 2 + 40, mid, i)

    # --- 2. Pruebas en local ---
    s.zone("z_local", c2, top, cw, 100, FILL["local"], "Pruebas en local")
    y = s.box(
        "b1",
        c2 + 10,
        108,
        bw,
        "make dev: entorno local con Docker (frontend, API y Postgres, con la IA simulada)",
        FILL["local"],
    )
    y = s.box(
        "b3",
        c2 + 10,
        y + 36,
        bw,
        "ngrok: túnel HTTPS temporal que expone el entorno local al móvil",
        FILL["local"],
    )
    y = s.box(
        "b4",
        c2 + 10,
        y + 40,
        bw,
        "Móvil: prueba la cámara, la subida de fotos y la experiencia móvil",
        FILL["local"],
    )
    y = s.box(
        "b2",
        c2 + 10,
        y + 36,
        bw,
        "make pro-supabase: API y frontend en modo pro, contra Supabase y con Gemini real",
        FILL["local"],
    )
    s.fit_zone("z_local", y + 16)
    s.arrow("f_ngrok", "b3", "B", "b4", "T")
    local_bottom = y + 16

    # --- servicios gestionados (externos) ---
    ext_top = local_bottom + 56
    s.zone(
        "z_ext", c2, ext_top, cw, 100, FILL["external"], "Externos", stroke=EXT_STROKE, dashed=True
    )
    y = s.box(
        "supabase",
        c2 + 10,
        ext_top + 44,
        bw,
        "Supabase: PostgreSQL con pgvector (session pooler)",
        FILL["external"],
        stroke=EXT_STROKE,
    )
    y = s.box(
        "gemini",
        c2 + 10,
        y + 30,
        bw,
        "Gemini (Google AI Studio)",
        FILL["external"],
        stroke=EXT_STROKE,
    )
    s.fit_zone("z_ext", y + 16)
    ext_bottom = y + 16
    s.arrow("e_local", "b2", "B", "supabase", "T")

    # --- 3. CI y producción ---
    s.zone("z_ci", c3, top, cw, 100, FILL["platform"], "CI en GitHub Actions")
    y = s.box(
        "c1",
        c3 + 10,
        108,
        bw,
        "GitHub: push o pull request. La PR ejecuta solo el CI; el push a main, CI y despliegue",
        FILL["platform"],
    )
    y = s.box(
        "c2",
        c3 + 10,
        y + 56,
        bw,
        "CI: lint, tests, seguridad (pip-audit y npm audit), build y escaneo de imágenes (Trivy)",
        FILL["platform"],
    )
    s.fit_zone("z_ci", y + 16)
    s.arrow("f6", "c1", "B", "c2", "T")
    badge_x = c3 + 10 + bw / 2 + 40
    s.badge("n6", badge_x, (s.shapes["c1"]["y"] + s.shapes["c1"]["h"] + s.shapes["c2"]["y"]) / 2, 6)
    prod_top = y + 16 + 56
    s.zone("z_prod", c3, prod_top, cw, 100, FILL["api"], "Producción")
    y = s.box(
        "c3",
        c3 + 10,
        prod_top + 50,
        bw,
        "Push a main y CI en verde: construye las imágenes de la API y del frontend",
        FILL["api"],
    )
    y = s.box("c4", c3 + 10, y + 56, bw, "Artifact Registry", FILL["platform"])
    y = s.box(
        "c5",
        c3 + 10,
        y + 56,
        bw,
        "Cloud Run: migración, servicio API y servicio frontend, con smoke y promoción",
        FILL["api"],
    )
    y = s.box(
        "c6",
        c3 + 10,
        y + 40,
        bw,
        "Secretos: variables de GitHub (sin claves, con Workload Identity) y Secret Manager de Cloud Run",
        FILL["platform"],
        dashed=True,
    )
    s.fit_zone("z_prod", y + 16)
    prod_bottom = y + 16
    s.arrow("f7", "c2", "B", "c3", "T")
    s.arrow("f8", "c3", "B", "c4", "T")
    s.arrow("f9", "c4", "B", "c5", "T")
    for n, (a, b) in ((7, ("c2", "c3")), (8, ("c3", "c4")), (9, ("c4", "c5"))):
        s.badge(f"n{n}", badge_x, (s.shapes[a]["y"] + s.shapes[a]["h"] + s.shapes[b]["y"]) / 2, n)
    s.arrow("e_prod_db", "c5", "L", "supabase", "R", mid=c3 - 30)
    s.arrow("e_prod_ia", "c5", "L", "gemini", "R", at_a=0.8, mid=c3 - 18)

    # flechas entre columnas (alineadas con la caja de destino); el número va encima de la flecha
    def zone_at(zone: str, target: str) -> float:
        z, t = s.shapes[zone], s.shapes[target]
        return (t["y"] + t["h"] / 2 - z["y"]) / z["h"]

    s.arrow("f4", "a4", "R", "z_local", "L", at_b=zone_at("z_local", "a4"))
    s.badge("n4", c1 + cw + 30, s.shapes["a4"]["y"] + s.shapes["a4"]["h"] / 2 - 30, 4)
    s.arrow("f5", "z_local", "R", "c1", "L", at_a=zone_at("z_local", "c1"))
    s.badge("n5", c2 + cw + 30, s.shapes["c1"]["y"] + s.shapes["c1"]["h"] / 2 - 30, 5)

    legend(
        s,
        max(prod_bottom, ext_bottom) + 44,
        [
            ("d", FILL["client"], "Desarrollo"),
            ("l", FILL["local"], "Entorno local"),
            ("c", FILL["platform"], "CI y plataforma"),
            ("p", FILL["api"], "Producción"),
            ("e", FILL["external"], "Servicio externo"),
        ],
        arrows=[("Flechas numeradas: orden del flujo completo", False)],
    )
    return s.write()


# ==============================================================================================
# Diagrama 3: recorrido del usuario
# ==============================================================================================
def diagram_user_journey() -> Path:
    s = Scene("03-recorrido-usuario")
    s.title("MoveEasy: recorrido del usuario", 420)
    bw, bh, gap = 180, 210, 24
    xs = [0, bw + gap, 2 * (bw + gap)]
    ys = [78, 78 + bh + 52, 78 + 2 * (bh + 52)]
    steps = [
        (
            "1",
            "Cuenta",
            "Crear cuenta (registro cerrado o abierto con captcha) e Iniciar sesión",
            "client",
        ),
        (
            "2",
            "Mis mudanzas",
            "Desde Inicio, crea una mudanza: nombre y, si ya la sabes, la fecha",
            "client",
        ),
        (
            "3",
            "Datos de la mudanza",
            "Fecha, municipio y planta de origen y destino, y ascensor",
            "client",
        ),
        (
            "4",
            "Habitaciones",
            "Añade una habitación y sube una foto: Hacer foto o Elegir foto",
            "client",
        ),
        (
            "5",
            "Análisis con IA",
            "Gemini detecta los objetos, también los pequeños; lo no catalogado queda por revisar",
            "ia",
        ),
        (
            "6",
            "Habitación",
            "Revisa y edita los objetos, añade otros a mano o identifica los que están por revisar",
            "client",
        ),
        (
            "7",
            "Cajas y materiales",
            "Volumen desde el catálogo, plan de cajas, objetos delicados y etiquetas PDF con QR",
            "client",
        ),
        (
            "8",
            "Presupuesto",
            "Elige entre tres escenarios y consulta el mapa de empresas o de alquiler de furgonetas",
            "client",
        ),
        ("9", "Planificador", "Checklist por fases según la fecha de la mudanza", "client"),
    ]
    # recorrido en serpiente: fila 1 de izquierda a derecha, fila 2 al revés, fila 3 otra vez
    layout = {
        1: (0, 0),
        2: (1, 0),
        3: (2, 0),
        4: (2, 1),
        5: (1, 1),
        6: (0, 1),
        7: (0, 2),
        8: (1, 2),
        9: (2, 2),
    }
    for num, head, body, kind in steps:
        col, row = layout[int(num)]
        s.box(
            f"p{num}",
            xs[col],
            ys[row],
            bw,
            body,
            FILL[kind],
            h=bh,
            heading=head,
            stroke=ACCENT if kind == "ia" else INK,
            stroke_width=3 if kind == "ia" else 2,
        )
        s.badge(f"b{num}", xs[col] + 2, ys[row] - 4, int(num))
    for n in range(1, 9):
        (c_a, r_a), (c_b, r_b) = layout[n], layout[n + 1]
        if r_a == r_b:
            side_a, side_b = ("R", "L") if c_b > c_a else ("L", "R")
        else:
            side_a, side_b = "B", "T"
        s.arrow(f"f{n}", f"p{n}", side_a, f"p{n + 1}", side_b)

    band_x = xs[2] + bw + 72
    band_w = 840 - band_x
    band_h = ys[2] + bh - ys[0]
    s.box(
        "asistente",
        band_x,
        ys[0],
        band_w,
        "Botón flotante, disponible en todas las pantallas. Responde con los datos de la mudanza activa: habitaciones, objetos, cajas y checklist.",
        FILL["ia"],
        h=band_h,
        heading="Asistente de chat",
        stroke=ACCENT,
        stroke_width=3,
    )
    for n in (3, 4, 9):
        row_center = s.shapes[f"p{n}"]["y"] + s.shapes[f"p{n}"]["h"] / 2
        s.arrow(
            f"as{n}",
            f"p{n}",
            "R",
            "asistente",
            "L",
            at_b=(row_center - ys[0]) / band_h,
            dashed=True,
            color=ACCENT,
            both=True,
        )

    legend(
        s,
        ys[2] + bh + 36,
        [("p", FILL["client"], "Pantalla de la app"), ("i", FILL["ia"], "Interviene la IA")],
        arrows=[
            ("Línea continua: siguiente paso", False),
            ("Línea discontinua: el asistente responde en cada pantalla", True),
        ],
    )
    return s.write()


if __name__ == "__main__":
    written = [diagram_architecture(), diagram_deploy(), diagram_user_journey()]
    for path in written:
        print("escrito:", path.relative_to(OUT.parent.parent))
    sys.exit(0)
