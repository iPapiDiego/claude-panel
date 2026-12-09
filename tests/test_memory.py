"""La memoria del panel: datos, perfil, notas, secretos y escritura atómica (core/memory.py)."""

import json
import os
from datetime import date

import pytest

from claude_panel import config
from claude_panel.core import memory
from claude_panel.core.memory import MemoryStore

DAY = date(2026, 12, 1)


@pytest.fixture
def store(tmp_path):
    return MemoryStore(tmp_path / "memory/memoria.json")


def op(key="trabajo-diseno", category="trabajo", text="Es diseñador gráfico", **extra):
    return {"key": key, "category": category, "text": text, **extra}


def test_the_default_path_is_in_the_config(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MEMORY_DIR", tmp_path / "m")
    assert MemoryStore().path == tmp_path / "m" / "memoria.json"


def test_apply_joins_the_facts_by_key_and_adds_to_the_count(store):
    store.apply([op()], DAY)
    store.apply([op(text="Es diseñador y ilustrador")], date(2026, 12, 3))
    [fact] = store.facts
    assert (fact.count, fact.text) == (2, "Es diseñador y ilustrador")  # the text is replaced
    assert (fact.first_seen, fact.last_seen) == ("2026-12-01", "2026-12-03")


def test_one_review_counts_a_fact_once(store):
    store.apply([op(), op(text="Otra forma de decirlo")], DAY)
    assert store.facts[0].count == 1 and store.facts[0].text == "Otra forma de decirlo"


def test_a_fact_goes_up_to_the_profile_with_two_appearances_or_if_explicit(store):
    store.apply([op("a", "programas", "Usa Figma"), op("b", "programas", "Usa Blender", explicit=True)], DAY)
    assert store.profile_text() == "Programas: Usa Blender"  # explicit: at once; the other one has been seen once
    new = store.apply([op("a", "programas", "Usa Figma")], DAY)
    assert new == ["Usa Figma"]  # the note «Aprendí…» says only what just came in
    assert store.profile_text() == "Programas: Usa Figma; Usa Blender"


def test_apply_returns_only_what_is_new_in_the_profile(store):
    assert store.apply([op(explicit=True)], DAY) == ["Es diseñador gráfico"]
    assert store.apply([op(explicit=True)], DAY) == []  # the same text again: nothing new


def test_notes_are_read_on_demand_and_never_in_the_profile(store):
    store.apply([op("ana", "personas", "Ana es su socia", explicit=True), op("x", "proyectos", "Panel de Claude")], DAY)
    assert store.profile_text() == ""
    assert store.notes_text("ana") == "- personas: Ana es su socia"
    assert store.notes_text("proyectos") == "- proyectos: Panel de Claude"
    assert store.notes_text("nada") == ""
    assert store.notes_text().count("\n") == 1  # all of them without a topic


def test_borrar_removes_the_fact(store):
    store.apply([op(explicit=True)], DAY)
    store.apply([{"key": "trabajo-diseno", "borrar": True}], DAY)
    assert store.facts == [] and store.profile_text() == ""


def test_an_observation_expires_after_60_days_without_being_repeated(store):
    store.apply(
        [op("viejo", "rutina", "Se levanta temprano"), op("fijo", "rutina", "Hace deporte", explicit=True)], DAY
    )
    store.apply([], date(2027, 1, 30))  # 60 days later: still there
    assert {f.key for f in store.facts} == {"viejo", "fijo"}
    store.apply([], date(2027, 1, 31))  # 61 days
    assert {f.key for f in store.facts} == {"fijo"}  # what the user asked for does not expire


def test_a_repeated_observation_does_not_expire(store):
    store.apply([op("a", "rutina", "Hace deporte")], DAY)
    store.apply([op("a", "rutina", "Hace deporte")], date(2027, 1, 20))
    store.apply([], date(2027, 2, 25))  # 36 days after the last time it was seen
    assert [f.key for f in store.facts] == ["a"]


def test_the_profile_is_at_most_300_words_and_drops_the_least_seen_and_oldest_first(store):
    for number in range(40):
        store.apply(
            [op(f"dato-{number}", "programas", " ".join(f"p{number}x{i}" for i in range(12)), explicit=True)], DAY
        )
    store.apply([op("favorito", "programas", "Usa Figma todos los días", explicit=True)] * 1, DAY)
    store.apply([op("favorito", "programas", "Usa Figma todos los días", explicit=True)], date(2026, 12, 2))
    text = store.profile_text()
    assert 0 < len(text.split()) <= 300
    assert "Usa Figma todos los días" in text  # seen more often: it stays
    assert "p0x0" not in text  # an old one seen once is cut
    assert len(store.profile_text(max_words=20).split()) <= 20 and store.profile_text(max_words=0) == ""


def test_the_profile_goes_by_category_in_order(store):
    store.apply(
        [op("a", "rutina", "Madruga", explicit=True), op("b", "identidad", "Vive en Quito", explicit=True)], DAY
    )
    assert store.profile_text() == "Identidad: Vive en Quito\nRutina: Madruga"


@pytest.mark.parametrize(
    "text",
    [
        "Su clave es sk-ant-api03-AbCdEfGhIjKlMnOp",
        "mi contraseña es hunter2",
        "mi password es 1234",
        "El token de GitHub es ghp_abcdefghijklmnop1234",
        "Guarda esto: QWxhZGRpbjpvcGVuIHNlc2FtZTEyMw12345678",
        "Su tarjeta es 4111111111111111",
        "x" * 121,
        "",
        "   ",
        None,
        42,
    ],
)
def test_secrets_and_long_texts_are_dropped(store, text):
    store.apply([op(text=text, explicit=True)], DAY)
    assert store.facts == []


@pytest.mark.parametrize(
    "text",
    [
        "Su correo es ana@empresa.com",
        "Escribe a ana.lopez+trabajo@mail.co.uk siempre",
        "ana@x.io",
        "Su teléfono es 0991234567",
        "Llámale al +593 99 123 4567",
        "Su móvil: 099-123-4567",
        "Tel 09 9123 4567 por las tardes",
        "123456789",
    ],
)
def test_emails_and_phones_are_dropped(store, text):
    assert memory.looks_secret(text) is True
    store.apply([op(text=text, explicit=True)], DAY)
    assert store.facts == []


@pytest.mark.parametrize(
    "text",
    [
        "Es diseñador desde 2019",
        "Trabaja 8 horas al día, de 9 a 17",
        "Tiene 2 gatos y 3 perros",
        "Usa Figma 12 y Blender 4.2",
        "Ana es su socia desde el 12-03-2020",
        "Vive en el piso 12345678",
        "Habla de arroba y punto com",
    ],
)
def test_ordinary_numbers_and_words_are_kept(store, text):
    assert memory.looks_secret(text) is False
    store.apply([op(text=text, explicit=True)], DAY)
    assert len(store.facts) == 1


def test_a_key_that_looks_like_a_secret_is_dropped_but_a_long_slug_is_fine(store):
    store.apply([op(key="password-de-wifi", text="Es largo", explicit=True)], DAY)
    assert store.facts == []
    store.apply([op(key="programa-favorito-de-diseno-grafico", text="Figma", explicit=True)], DAY)
    assert len(store.facts) == 1


def test_a_text_of_exactly_120_characters_is_fine(store):
    store.apply([op(text="a " * 59 + "a", explicit=True)], DAY)
    assert len(store.facts[0].text) == 119
    store.apply([op("b", text="a" * 120, explicit=True)], DAY)
    assert len(store.facts) == 2


def test_invalid_ops_do_not_break_anything(store):
    store.apply([None, "x", {}, {"key": "k"}, op(category="otra"), op(key=""), op(key=7)], DAY)
    store.apply("no es una lista", DAY)
    assert store.facts == []


def test_there_is_a_limit_on_the_number_of_facts(store):
    store.apply([op(f"k{n}", "rutina", f"dato {n}") for n in range(memory.MAX_FACTS + 20)], DAY)
    assert len(store.facts) == memory.MAX_FACTS


def test_forget_edit_and_clear(store):
    store.apply([op(), op("b", "identidad", "Vive en Quito")], DAY)
    assert store.edit("b", "Vive en Cuenca") is True
    assert "Vive en Cuenca" in store.profile_text()  # corrected by the user: always in the profile
    assert store.edit("b", "su contraseña es 1") is False and store.edit("nada", "x") is False
    assert store.forget("trabajo-diseno") is True and store.forget("trabajo-diseno") is False
    store.clear()
    assert store.facts == [] and MemoryStore(store.path).facts == []


def test_it_survives_a_restart(store):
    store.apply([op(explicit=True)], DAY)
    store.mark_reviewed("sesion-1", 4)
    store.add_pending("sesion-2")
    again = MemoryStore(store.path)
    assert again.facts == store.facts and again.reviewed == {"sesion-1": 4} and again.pending == ["sesion-2"]


def test_the_write_is_atomic(store, monkeypatch):
    store.apply([op(explicit=True)], DAY)
    good = store.path.read_text(encoding="utf-8")
    assert [p.name for p in store.path.parent.iterdir()] == ["memoria.json"]  # no temporary file left

    def broken(*_):
        raise OSError("disco lleno")

    monkeypatch.setattr(os, "replace", broken)
    store.apply([op("otro", "rutina", "Madruga", explicit=True)], DAY)
    assert store.path.read_text(encoding="utf-8") == good  # the file is as it was, whole
    assert [p.name for p in store.path.parent.iterdir()] == ["memoria.json"]


def test_a_broken_file_gives_an_empty_memory(tmp_path):
    path = tmp_path / "memoria.json"
    path.write_text("{no es json")
    assert MemoryStore(path).facts == []
    path.write_text(json.dumps({"facts": [{"key": "a"}, "x", {"key": "b", "category": "rutina"}], "reviewed": 3}))
    loaded = MemoryStore(path)
    assert loaded.facts == [] and loaded.reviewed == {} and loaded.pending == []


def test_reviewed_and_pending(store):
    assert store.reviewed_count("s1") == 0
    store.add_pending("s1")
    store.add_pending("s1")
    assert store.pending == ["s1"]
    store.mark_reviewed("s1", 3)  # reading it takes it off the pending list
    assert store.reviewed_count("s1") == 3 and store.pending == []
    store.add_pending("s2")
    store.drop_pending("s2")
    store.drop_pending("s2")
    assert store.pending == []
