import zipfile

from market_agents.cli import main
from market_agents.config import get_settings
from tests.conftest import SAMPLE


def test_cli_setup_review_export_offline(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "ws"))
    get_settings.cache_clear()
    imgs = [str(p) for p in sorted((SAMPLE / "images").glob("*.jpg"))]
    assert main(["init-company", "--company", "lumen-oak", "--brand", str(SAMPLE / "brand.json")]) == 0
    assert "mk_" in capsys.readouterr().out
    assert main(["add-product", "--company", "lumen-oak", "--product-file", str(SAMPLE / "product.json"),
                 "--images", *imgs]) == 0
    assert main(["review", "--company", "lumen-oak"]) == 0
    out = tmp_path / "approved.zip"
    assert main(["export", "--company", "lumen-oak", "--out", str(out)]) == 0
    assert "manifest.json" in zipfile.ZipFile(out).namelist()
    get_settings.cache_clear()


def test_cli_reports_errors_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "ws"))
    get_settings.cache_clear()
    assert main(["init-company", "--company", "../evil", "--brand", str(SAMPLE / "brand.json")]) == 1
    assert "error:" in capsys.readouterr().err
    get_settings.cache_clear()
