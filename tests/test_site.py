import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
site_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_build)


def test_builds_from_repo_data(tmp_path):
    site_build.build(ROOT / "data", tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "<h1>evosoc</h1>" in page and "Round 0" in page
    assert 'id="baseline_v2"' in page and 'id="baseline_v1"' not in page
    # A team has entered: the stage shows the challenger, not Round 0's Baseline.
    assert "New challenger!" in page and "Meet the Baseline" not in page
    assert 'id="registrar_v1"' in page and "The Control Room" in page
    # Both teams have entered: both challengers are on stage.
    assert 'id="open_ledger_v1"' in page and "The Free Agents" in page
    assert "Both teams have entered" in page
    assert "{{" not in page
    assert (tmp_path / "out" / "style.css").exists()


def test_escapes_and_lists_matches(tmp_path):
    data = tmp_path / "data"
    (data / "contestants").mkdir(parents=True)
    (data / "matches").mkdir()
    (data / "contestants" / "x_v1.json").write_text(json.dumps({
        "id": "x_v1", "name": "<X>", "version": 1, "team": "centralizers",
        "idea": "a & b", "battle_cry": "go"}))
    (data / "contestants" / "y_v1.json").write_text(json.dumps({
        "id": "y_v1", "name": "Y", "version": 1, "team": "decentralizers", "idea": "y"}))
    (data / "matches" / "001.json").write_text(json.dumps({
        "match": 1, "contestants": {"a": "x_v1", "b": "y_v1", "baseline": "baseline_v1"},
        "winner": "a", "score": "2-1"}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "&lt;X&gt;" in page and "a &amp; b" in page
    assert 'id="match-1"' in page and "&lt;X&gt; v1 wins" in page and "over Y v1" in page and ">1</span>" in page
