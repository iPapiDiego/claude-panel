"""core/chat_providers.py: the file that says which provider each chat had, written safely."""

import json
import os

import pytest

from claude_panel.core import chat_providers, fileio, providers

CHAT = "0123abcd-4567-89ab-cdef-0123456789ab"
OTHER = "aaaabbbb-4567-89ab-cdef-0123456789ab"


@pytest.fixture
def file(tmp_path):
    return tmp_path / "state" / "chat_providers.json"


def test_start_and_remember_write_the_file(file):
    chat_providers.start(file)
    first = chat_providers.since(file)
    assert first is not None
    chat_providers.remember(CHAT, "kimi", file)
    chat_providers.start(file)  # once
    assert chat_providers.since(file) == first and chat_providers.load(file) == {CHAT: "kimi"}
    chat_providers.remember(CHAT, "glm", file)  # a chat never changes provider
    assert chat_providers.load(file) == {CHAT: "kimi"}


@pytest.mark.parametrize("content", ["{no es json", "[1, 2]", "", "\0\0\0"])
def test_a_file_that_cannot_be_read_is_not_written_over(file, content):
    """A new `since` would turn every chat before now into Claude's (they would be unknown, which is the truth)."""
    file.parent.mkdir(parents=True)
    file.write_text(content)
    chat_providers.start(file)
    chat_providers.remember(CHAT, "kimi", file)
    assert file.read_text() == content
    assert chat_providers.since(file) is None and chat_providers.load(file) == {}
    assert chat_providers.provider_of(CHAT, 1.0, chat_providers._read(file)) is None  # unknown, not Claude's


def test_a_file_that_cannot_be_opened_is_not_written_over(file, monkeypatch):
    chat_providers.start(file)
    chat_providers.remember(CHAT, "kimi", file)
    before = file.read_text()

    def denied(self, *args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(type(file), "read_text", denied)
    chat_providers.start(file)
    chat_providers.remember(OTHER, "glm", file)
    monkeypatch.undo()
    assert file.read_text() == before


def test_the_first_version_of_the_file_is_still_read(file):
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps({CHAT: "deepseek"}))
    assert chat_providers.load(file) == {CHAT: "deepseek"} and chat_providers.since(file) is None
    chat_providers.start(file)  # it had no `since`: now it does, and the records stay
    assert chat_providers.since(file) is not None and chat_providers.load(file) == {CHAT: "deepseek"}
    assert chat_providers.provider_of(CHAT, None, chat_providers._read(file)) is providers.DEEPSEEK


def test_a_failed_write_leaves_the_old_file_whole(file, monkeypatch):
    chat_providers.remember(CHAT, "kimi", file)
    before = file.read_text()

    def broken(source, destination):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken)
    chat_providers.remember(OTHER, "glm", file)  # does not raise
    monkeypatch.undo()
    assert file.read_text() == before
    assert [p.name for p in file.parent.iterdir()] == [file.name]  # no temporary file left


def test_write_text_atomic(tmp_path):
    target = tmp_path / "a" / "b.json"
    fileio.write_text_atomic(target, "uno")
    fileio.write_text_atomic(target, "dos ñ")
    assert target.read_text(encoding="utf-8") == "dos ñ" and [p.name for p in target.parent.iterdir()] == ["b.json"]


def test_write_text_atomic_keeps_the_file_private(tmp_path):
    target = tmp_path / "prefs.json"
    fileio.write_text_atomic(target, "{}")
    assert target.stat().st_mode & 0o777 == 0o600  # mkstemp's mode survives the replace: nobody else reads it


def test_write_text_atomic_keeps_a_symbolic_link(tmp_path):
    real = tmp_path / "dotfiles" / "prefs.json"
    real.parent.mkdir()
    real.write_text("viejo")
    link = tmp_path / "config" / "prefs.json"
    link.parent.mkdir()
    link.symlink_to(real)
    fileio.write_text_atomic(link, "nuevo")
    assert link.is_symlink() and link.resolve() == real.resolve()
    assert real.read_text() == "nuevo" and link.read_text() == "nuevo"
    assert [p.name for p in real.parent.iterdir()] == ["prefs.json"]  # the temporary file lived next to the target
    assert [p.name for p in link.parent.iterdir()] == ["prefs.json"]


def test_write_text_atomic_through_a_link_to_a_file_that_does_not_exist_yet(tmp_path):
    link = tmp_path / "enlace.json"
    link.symlink_to(tmp_path / "destino" / "nuevo.json")
    fileio.write_text_atomic(link, "hola")
    assert link.is_symlink() and (tmp_path / "destino" / "nuevo.json").read_text() == "hola"
