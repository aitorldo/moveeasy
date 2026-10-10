"""Script de la calibración contra una API real (spec 10 §13 bis): sin red, con salvaguardas."""

import importlib.util
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "photo_calibration_run.py"
spec = importlib.util.spec_from_file_location("photo_calibration_run", SCRIPT)
assert spec and spec.loader
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def test_summarize_counts_lines_units_review_and_approximate():
    body = {
        "total_volume_m3": "3.65",
        "warnings": ["NO_ITEMS_DETECTED"],
        "items": [
            {"quantity": 2, "status": "confirmed", "approximate": False},
            {"quantity": 90, "status": "confirmed", "approximate": True},
            {"quantity": 1, "status": "needs_review"},
        ],
    }
    assert run.summarize(body, 4.26, 512 * 1024) == {
        "kb": 512,
        "seconds": 4.3,
        "lines": 3,
        "units": 93,
        "needs_review": 1,
        "approximate": 1,
        "volume_m3": "3.65",
        "warnings": "NO_ITEMS_DETECTED",
    }


def test_summarize_of_an_empty_response():
    assert run.summarize({}, 1.0, 1024)["warnings"] == "-"


@pytest.mark.parametrize(
    ("name", "size"), [("a_1280.jpg", "1280"), ("b_2048.jpg", "2048"), ("c.jpg", "?")]
)
def test_size_comes_from_the_file_name(name, size):
    assert run.size_from_name(Path(name)) == size


def test_it_asks_for_confirmation_and_sends_nothing_if_declined(tmp_path, monkeypatch, capsys):
    photo = tmp_path / "a_1280.jpg"
    photo.write_bytes(b"\xff\xd8\xff")
    monkeypatch.setattr("builtins.input", lambda _="": "no")

    def boom(*_a, **_k):
        raise AssertionError("no debe haber red")

    monkeypatch.setattr(httpx, "Client", boom)
    assert run.main([str(photo), "--email", "a@b.co", "--room-type", "salon"]) == 1
    assert "Cancelado" in capsys.readouterr().out


def test_missing_files_stop_before_asking_anything(tmp_path, capsys):
    assert (
        run.main([str(tmp_path / "no.jpg"), "--email", "a@b.co", "--room-type", "salon", "--yes"])
        == 1
    )


def test_password_is_never_an_argument():
    with pytest.raises(SystemExit):
        run.main(["x.jpg", "--email", "a@b.co", "--room-type", "salon", "--password", "secreto"])


def test_full_run_against_a_fake_api_prints_a_table_without_secrets(tmp_path, monkeypatch, capsys):
    photo = tmp_path / "salon_1600.jpg"
    photo.write_bytes(b"\xff\xd8\xff" + b"0" * 2048)
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"access_token": "TOKEN-SECRETO"})
        if request.url.path == "/api/v1/users/me":
            return httpx.Response(200, json={"analysis_quota": {"used": 1, "limit": 12}})
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content
        return httpx.Response(
            200, json={"total_volume_m3": "1.00", "warnings": [], "items": [{"quantity": 2}]}
        )

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    monkeypatch.setenv(run.PASSWORD_ENV, "pw-de-prueba")
    out = tmp_path / "res"
    assert (
        run.main(
            [str(photo), "--email", "a@b.co", "--room-type", "salon", "--yes", "--out", str(out)]
        )
        == 0
    )
    printed = capsys.readouterr().out
    assert "salon_1600.jpg" in printed and "Cuota antes: 1 de 12" in printed
    assert "TOKEN-SECRETO" not in printed and "pw-de-prueba" not in printed
    assert b'filename="foto.jpg"' in seen["body"] and b"salon_1600" not in seen["body"]  # type: ignore[operator]
    assert (out / "salon_1600.json").is_file()


def test_room_types_match_the_domain_enum():
    from moveeasy.domain.enums import RoomType

    assert set(run.ROOM_TYPES) == {t.value for t in RoomType}
