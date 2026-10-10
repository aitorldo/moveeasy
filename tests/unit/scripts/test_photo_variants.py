"""Script de variantes de la calibración (spec 10 §13 bis): misma lógica de tamaño que el cliente"""

import importlib.util
import io
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "photo_variants.py"
spec = importlib.util.spec_from_file_location("photo_variants", SCRIPT)
assert spec and spec.loader
photo_variants = importlib.util.module_from_spec(spec)
spec.loader.exec_module(photo_variants)

ORIENTATION = 0x0112
GPS_IFD = 0x8825


@pytest.mark.parametrize(
    ("w", "h", "target", "expected"),
    [  # misma tabla que frontend/src/lib/photo/preprocess.test.ts
        (4000, 3000, 1600, (1600, 1200)),
        (3000, 4000, 1600, (1200, 1600)),
        (1000, 800, 1600, (1000, 800)),
        (1, 4000, 1600, (1, 1600)),
        (4000, 1, 1600, (1600, 1)),
        (10000, 1000, 1600, (1600, 160)),
        (4000, 3000, 1280, (1280, 960)),
        (4000, 3000, 2048, (2048, 1536)),
    ],
)
def test_target_size_matches_the_client_table(w, h, target, expected):
    assert photo_variants.target_size(w, h, target) == expected


def test_invalid_dimensions_raise():
    with pytest.raises(ValueError):
        photo_variants.target_size(0, 10, 1600)


def photo(tmp_path, size=(3000, 2000), orientation=None, gps=False) -> Path:
    exif = Image.Exif()
    if orientation:
        exif[ORIENTATION] = orientation
    if gps:
        exif[0x010F] = "CamaraSecreta"
        exif.get_ifd(GPS_IFD)[1] = "N"
    buf = io.BytesIO()
    Image.effect_noise(size, 60).convert("RGB").save(buf, "JPEG", exif=exif)
    path = tmp_path / "IMG_original.jpg"
    path.write_bytes(buf.getvalue())
    return path


def test_variants_are_scaled_oriented_and_without_metadata(tmp_path):
    source = photo(tmp_path, size=(300, 200), orientation=6, gps=True)
    destination, weight, size = photo_variants.make_variant(source, 150, 0.8, tmp_path / "out")
    assert destination.name == "IMG_original_150.jpg" and weight == destination.stat().st_size
    assert size == (100, 150)  # girada (6) y con el lado largo en 150
    with Image.open(destination) as out:
        assert out.size == (100, 150)
        assert len(out.getexif()) == 0
    assert b"CamaraSecreta" not in destination.read_bytes()


def test_small_photos_are_not_enlarged(tmp_path):
    source = photo(tmp_path, size=(200, 100))
    _, _, size = photo_variants.make_variant(source, 1600, 0.8, tmp_path / "out")
    assert size == (200, 100)


def test_png_with_transparency_gets_a_white_background(tmp_path):
    path = tmp_path / "t.png"
    Image.new("RGBA", (20, 20), (0, 0, 0, 0)).save(path)
    destination, _, _ = photo_variants.make_variant(path, 1600, 0.9, tmp_path / "out")
    with Image.open(destination) as out:
        assert out.getpixel((10, 10))[0] > 240  # blanco, no negro


def test_main_prints_a_weight_table_and_refuses_missing_files(tmp_path, capsys):
    source = photo(tmp_path, size=(2000, 1000))
    assert (
        photo_variants.main([str(source), "--sizes", "640", "1280", "--out", str(tmp_path / "o")])
        == 0
    )
    out = capsys.readouterr().out
    assert "IMG_original_640.jpg" in out and "IMG_original_1280.jpg" in out and "KB" in out
    assert photo_variants.main([str(tmp_path / "no-existe.jpg"), "--out", str(tmp_path / "o")]) == 1


def test_the_output_folder_is_git_ignored():
    ignore = (SCRIPT.parents[1] / ".gitignore").read_text("utf-8")
    assert "calibracion-fotos/" in ignore
