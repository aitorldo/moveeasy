#!/usr/bin/env python3
"""Lanza las variantes de la calibración contra una API REAL y resume el resultado (spec 10).

    python scripts/photo_calibration_run.py calibracion-fotos/*.jpg \
        --email cuenta-de-pruebas@example.com --room-type salon [--base-url http://localhost:8080]

GASTA UN ANÁLISIS (cuota y Gemini real) POR CADA ARCHIVO. Pide confirmación antes de empezar
(`--yes` la omite). Sube cada archivo TAL CUAL, sin pasar por el preprocesado del navegador: así se
compara exactamente 1280, 1600 y 2048 px (el cliente de pro nunca sube más de 1600). La contraseña
se pide por prompt oculto o por la variable MOVEEASY_CALIBRATION_PASSWORD; nunca por argumento. No
imprime tokens ni contraseñas. Solo desarrollo.
"""

import argparse
import getpass
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

PASSWORD_ENV = "MOVEEASY_CALIBRATION_PASSWORD"  # noqa: S105 - nombre de variable
ROOM_TYPES = (
    "salon", "dormitorio", "cocina", "bano", "comedor",
    "despacho", "infantil", "trastero", "terraza", "otro",
)  # fmt: skip


def summarize(body: dict[str, Any], seconds: float, weight: int) -> dict[str, Any]:
    """Resumen de una respuesta de `POST /rooms/analyze` para la tabla de la calibración."""
    items = body.get("items", [])
    return {
        "kb": round(weight / 1024),
        "seconds": round(seconds, 1),
        "lines": len(items),
        "units": sum(int(i.get("quantity", 0)) for i in items),
        "needs_review": sum(1 for i in items if i.get("status") == "needs_review"),
        "approximate": sum(1 for i in items if i.get("approximate")),
        "volume_m3": body.get("total_volume_m3"),
        "warnings": ",".join(body.get("warnings", [])) or "-",
    }


def size_from_name(path: Path) -> str:
    match = re.search(r"_(\d{3,4})$", path.stem)
    return match.group(1) if match else "?"


def login(client: httpx.Client, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if response.status_code != 200:
        raise SystemExit(
            f"Login fallido ({response.status_code}). Revisa el email y la contraseña."
        )
    return str(response.json()["access_token"])


def quota(client: httpx.Client, token: str) -> str:
    response = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    data = response.json().get("analysis_quota", {}) if response.status_code == 200 else {}
    return f"{data.get('used', '?')} de {data.get('limit', '?')}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lanza variantes de la calibración contra la API (gasta cuota)."
    )
    parser.add_argument("photos", nargs="+", type=Path)
    parser.add_argument("--email", required=True, help="cuenta de PRUEBAS (nunca la del TFM)")
    parser.add_argument("--room-type", required=True, choices=ROOM_TYPES)
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument("--out", type=Path, default=Path("calibracion-fotos/resultados"))
    parser.add_argument("--yes", action="store_true", help="no pedir confirmación")
    args = parser.parse_args(argv)

    missing = [p for p in args.photos if not p.is_file()]
    if missing:
        print(f"No existe: {missing[0].name}", file=sys.stderr)
        return 1
    if not args.yes:
        print(f"Se harán {len(args.photos)} análisis REALES contra {args.base_url} (gastan cuota).")
        if input("Escribe 'si' para continuar: ").strip().lower() != "si":
            print("Cancelado: no se ha enviado nada.")
            return 1
    password = os.environ.get(PASSWORD_ENV) or getpass.getpass(
        "Contraseña de la cuenta de pruebas: "
    )
    args.out.mkdir(parents=True, exist_ok=True)

    with httpx.Client(base_url=args.base_url, timeout=120) as client:
        token = login(client, args.email, password)
        print(f"Cuota antes: {quota(client, token)}\n")
        print(
            f"{'archivo':32} {'lado':>6} {'KB':>6} {'seg':>6} {'líneas':>6} {'uds':>5} "
            f"{'revisar':>7} {'aprox':>5} aviso"
        )
        for photo in args.photos:
            data = photo.read_bytes()
            started = time.monotonic()
            response = client.post(
                "/api/v1/rooms/analyze",
                headers={"Authorization": f"Bearer {token}"},
                files={"file": ("foto.jpg", data, "image/jpeg")},
                data={"room_type": args.room_type},
            )
            seconds = time.monotonic() - started
            if response.status_code != 200:
                code = (
                    response.json().get("error", {}).get("code", "?") if response.content else "?"
                )
                print(f"{photo.name:32} ERROR {response.status_code} {code}")
                continue
            body = response.json()
            (args.out / f"{photo.stem}.json").write_text(
                json.dumps(body, ensure_ascii=False, indent=2), "utf-8"
            )
            row = summarize(body, seconds, len(data))
            cells = (size_from_name(photo), row["kb"], row["seconds"], row["lines"], row["units"])
            cells += (row["needs_review"], row["approximate"])
            print(f"{photo.name:32} " + " ".join(f"{c:>7}" for c in cells) + f" {row['warnings']}")
        print(
            f"\nCuota después: {quota(client, token)}\n"
            f"Respuestas completas en {args.out}/ (no se versionan)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
