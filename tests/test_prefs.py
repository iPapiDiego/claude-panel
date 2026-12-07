from claude_panel.core import prefs


def test_roundtrip(tmp_path):
    f = tmp_path / "sub" / "prefs.json"
    prefs.save({"model": "sonnet"}, f)
    assert prefs.load(f, legacy=None) == {"model": "sonnet"}


def test_falls_back_to_legacy(tmp_path):
    legacy = tmp_path / "old.json"
    legacy.write_text('{"modelo": "haiku"}')
    assert prefs.load(tmp_path / "missing.json", legacy) == {"modelo": "haiku"}


def test_broken_file_gives_empty(tmp_path):
    f = tmp_path / "prefs.json"
    f.write_text("[1, 2]")
    assert prefs.load(f, legacy=None) == {}
