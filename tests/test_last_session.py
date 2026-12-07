from claude_panel.core import last_session

ID = "0f8c2a3e-1b2c-4d5e-8f90-123456789abc"


def test_round_trip(tmp_path):
    path = tmp_path / "state/last_session"
    last_session.save(ID, path)
    assert last_session.load(path) == ID


def test_missing_file_is_none(tmp_path):
    assert last_session.load(tmp_path / "nope") is None


def test_forget(tmp_path):
    path = tmp_path / "last_session"
    last_session.save(ID, path)
    last_session.save(None, path)
    assert last_session.load(path) is None


def test_garbage_is_ignored(tmp_path):
    path = tmp_path / "last_session"
    for junk in ("", "hola", "../../etc/passwd", ID + "\nrm -rf x"):
        path.write_text(junk)
        assert last_session.load(path) is None
