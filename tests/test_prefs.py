import pytest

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


@pytest.mark.parametrize(
    ("data", "mode"),
    [
        ({}, "default"),
        ({"permission_mode": "acceptEdits"}, "acceptEdits"),
        ({"permission_mode": "plan", "bypass_accepted": "2026-12-08"}, "plan"),
        ({"permission_mode": "bypassPermissions", "bypass_accepted": "2026-12-08"}, "bypassPermissions"),
        ({"bypass_accepted": "2026-12-08"}, "default"),
        ({"permission_mode": "bypassPermissions"}, "default"),
        ({"permission_mode": "bypassPermissions", "bypass_accepted": ""}, "default"),
        ({"permission_mode": "bypassPermissions", "bypass_accepted": True}, "default"),
        ({"permission_mode": "bypassPermissions", "bypass_accepted": "ayer"}, "default"),
        ({"permission_mode": "yolo"}, "default"),
        ({"permission_mode": ["bypassPermissions"]}, "default"),
    ],
)
def test_startup_mode(data, mode):
    assert prefs.startup_mode(data) == mode


def test_save_is_atomic(tmp_path, monkeypatch):
    import os

    f = tmp_path / "prefs.json"
    prefs.save({"model": "sonnet"}, f)

    def broken(source, destination):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken)
    prefs.save({"model": "haiku"}, f)  # does not raise
    monkeypatch.undo()
    assert prefs.load(f, legacy=None) == {"model": "sonnet"}  # the old preferences, whole
    assert [p.name for p in tmp_path.iterdir()] == ["prefs.json"]  # and no temporary file
