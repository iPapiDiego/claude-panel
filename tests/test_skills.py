"""Skills de serie y propias: lectura, validación, copia, creación y borrado (core/skills.py)."""

import pytest

from claude_panel import config
from claude_panel.core import skills
from claude_panel.core.skills import SkillError

DESC = "Ordenar las fotos del usuario por fecha"


def write_skill(folder, name=None, description=DESC, systems=None, extra=""):
    folder.mkdir(parents=True, exist_ok=True)
    lines = ["---", f"name: {name or folder.name}"]
    if description is not None:
        lines.append(f"description: {description}")
    if systems is not None:
        lines.append(systems)
    (folder / "SKILL.md").write_text("\n".join([*lines, "---", "", "Pasos." + extra]) + "\n", encoding="utf-8")
    return folder


@pytest.fixture
def roots(tmp_path):
    builtin = tmp_path / "templates"
    write_skill(builtin / "common/organizar", description="Ordenar carpetas y archivos")
    write_skill(builtin / "linux/kde", description="Ajustes de KDE Plasma")
    write_skill(builtin / "linux/diagnostico", description="Diagnosticar Fedora")
    write_skill(builtin / "macos/brew", description="Instalar con Homebrew")
    write_skill(builtin / "macos/diagnostico", description="Diagnosticar la Mac")
    return builtin, tmp_path / "mine"


@pytest.fixture
def kw(roots):
    builtin, mine = roots
    return {"builtin_root": builtin, "user_root": mine}


def test_it_reads_the_name_description_and_systems(tmp_path):
    folder = write_skill(tmp_path / "recetas", description="Recetas de cocina", systems="sistemas: linux")
    skill = skills.read_skill(folder)
    assert (skill.name, skill.description, skill.systems) == ("recetas", "Recetas de cocina", ("linux",))
    assert skill.path == folder and skill.builtin is False and skill.has_scripts is False


def test_platforms_is_accepted_as_the_systems_field(tmp_path):
    skill = skills.read_skill(write_skill(tmp_path / "a", systems="platforms: macos"))
    assert skill.systems == ("macos",)
    skill = skills.read_skill(write_skill(tmp_path / "b", systems="sistemas: linux, macos"))
    assert skill.systems == ("linux", "macos")


def test_a_skill_without_a_system_is_for_both(tmp_path):
    skill = skills.read_skill(write_skill(tmp_path / "a"))
    assert skill.systems == ("linux", "macos")
    assert skill.applies_to("linux") and skill.applies_to("macos")


def test_the_frontmatter_accepts_quotes_and_ignores_the_body(tmp_path):
    folder = tmp_path / "q"
    folder.mkdir()
    (folder / "SKILL.md").write_text('---\nname: q\ndescription: "Con comillas"\n---\ndescription: no\n')
    assert skills.read_skill(folder).description == "Con comillas"
    assert skills.parse_frontmatter("sin frontmatter") == {}
    assert skills.parse_frontmatter("---\nname: x\nnunca se cierra") == {}


def test_a_folder_without_skill_md_is_not_a_skill(tmp_path):
    assert skills.read_skill(tmp_path) is None


@pytest.mark.parametrize("name", ["Mayusculas", "con espacio", "../fuera", "a/b", "", "-guion", "ñu", "x" * 41])
def test_an_invalid_name_is_rejected(kw, name):
    assert skills.validate(name, DESC, **kw)


def test_a_name_of_40_characters_is_fine(kw):
    assert skills.validate("x" * 40, DESC, **kw) == []


@pytest.mark.parametrize("description", ["", "   ", None, "x" * 251])
def test_a_missing_or_too_long_description_is_rejected(kw, description):
    assert skills.validate("nueva", description, **kw)


def test_a_description_of_250_characters_is_fine(kw):
    assert skills.validate("nueva", "x" * config.SKILL_DESCRIPTION_MAX, **kw) == []


@pytest.mark.parametrize("name", ["organizar", "kde", "brew", "diagnostico"])
def test_a_built_in_name_is_rejected_whatever_the_system(kw, name):
    """«kde» is a Linux skill and «brew» a Mac one: neither can be taken on the other system either."""
    assert skills.validate(name, DESC, **kw)


def test_the_16th_skill_is_rejected(kw):
    for number in range(config.USER_SKILLS_MAX):
        skills.create_skill(f"skill-{number}", DESC, "Pasos", None, **kw)
    assert len(skills.list_skills("linux", **kw)) == 3 + config.USER_SKILLS_MAX  # 3 built-in ones for Linux
    problems = skills.validate("una-mas", DESC, **kw)
    assert problems and "15" in " ".join(problems)
    with pytest.raises(SkillError):
        skills.create_skill("una-mas", DESC, "Pasos", None, **kw)


def test_a_name_that_already_exists_is_rejected(kw):
    skills.create_skill("mia", DESC, "Pasos", None, **kw)
    with pytest.raises(SkillError):
        skills.create_skill("mia", "Otra cosa distinta", "Pasos", None, **kw)


def test_create_skill_writes_a_valid_skill_md(kw, roots):
    skill = skills.create_skill("fotos", "Ordenar  las fotos\npor fecha", "  1. Mirar\n2. Mover  ", "linux", **kw)
    text = (skill.path / "SKILL.md").read_text(encoding="utf-8")
    assert skills.parse_frontmatter(text) == {
        "name": "fotos",
        "description": "Ordenar las fotos por fecha",  # one line, whatever it was given
        "sistemas": "linux",
    }
    assert text.endswith("---\n\n1. Mirar\n2. Mover\n")
    assert [p.name for p in skill.path.iterdir()] == ["SKILL.md"]  # never scripts
    assert (skill.name, skill.systems, skill.builtin) == ("fotos", ("linux",), False)
    assert skill.path == roots[1] / "fotos"


def test_create_skill_always_writes_the_systems_field(kw):
    assert skills.create_skill("ambas", DESC, "x", None, **kw).systems == ("linux", "macos")
    text = (kw["user_root"] / "ambas/SKILL.md").read_text(encoding="utf-8")
    assert "sistemas: linux, macos" in text


def test_create_skill_with_a_bad_name_writes_nothing(kw):
    with pytest.raises(SkillError):
        skills.create_skill("../fuera", DESC, "x", None, **kw)
    assert not kw["user_root"].exists() or not any(kw["user_root"].iterdir())


def test_import_skill_copies_the_folder(tmp_path, kw):
    src = write_skill(tmp_path / "descargada", name="recetas", description="Recetas de cocina")
    (src / "extra.md").write_text("más notas")
    skill = skills.import_skill(src, **kw)
    assert skill.path == kw["user_root"] / "recetas" and not skill.path.is_symlink()
    assert (skill.path / "extra.md").read_text() == "más notas"
    assert skill.has_scripts is False
    (src / "SKILL.md").write_text("cambiado")  # a copy, not a link
    assert "Recetas de cocina" in (skill.path / "SKILL.md").read_text()


def test_import_skill_marks_the_folders_with_scripts(tmp_path, kw):
    src = write_skill(tmp_path / "con-script", description="Hace algo")
    (src / "run.py").write_text("print(1)")
    assert skills.import_skill(src, **kw).has_scripts is True


def test_hidden_files_are_not_scripts(tmp_path):
    folder = write_skill(tmp_path / "a")
    (folder / ".DS_Store").write_text("")
    assert skills.read_skill(folder).has_scripts is False


def test_import_skill_applies_the_same_rules(tmp_path, kw):
    with pytest.raises(SkillError):  # no SKILL.md
        skills.import_skill(tmp_path, **kw)
    with pytest.raises(SkillError):  # a built-in name
        skills.import_skill(write_skill(tmp_path / "d", name="diagnostico"), **kw)
    with pytest.raises(SkillError):  # no description
        skills.import_skill(write_skill(tmp_path / "e", description=None), **kw)
    assert not kw["user_root"].exists() or not any(kw["user_root"].iterdir())


def test_delete_skill_only_deletes_the_users_own(kw, roots):
    skills.create_skill("mia", DESC, "x", None, **kw)
    assert skills.delete_skill("mia", user_root=kw["user_root"]) is True
    assert not (kw["user_root"] / "mia").exists()
    assert skills.delete_skill("mia", user_root=kw["user_root"]) is False
    assert skills.delete_skill("diagnostico", user_root=kw["user_root"]) is False  # built-in
    assert (roots[0] / "linux/diagnostico/SKILL.md").is_file()
    assert skills.delete_skill("../templates", user_root=kw["user_root"]) is False
    assert (roots[0] / "common/organizar/SKILL.md").is_file()


def test_list_skills_shows_the_built_in_ones_of_the_system_and_the_users(kw):
    skills.create_skill("solo-linux", "Cosas de Fedora", "x", "linux", **kw)
    skills.create_skill("solo-mac", "Cosas de la Mac", "x", "macos", **kw)
    skills.create_skill("las-dos", "Cosas de ambos", "x", None, **kw)
    mac = {s.name: s for s in skills.list_skills("macos", **kw)}
    assert set(mac) == {"organizar", "brew", "diagnostico", "solo-mac", "las-dos"}
    assert mac["organizar"].builtin and not mac["solo-mac"].builtin
    assert set(s.name for s in skills.list_skills("linux", **kw)) == {
        "organizar",
        "kde",
        "diagnostico",
        "solo-linux",
        "las-dos",
    }


def test_list_user_skills_has_all_of_them_whatever_the_system(kw):
    skills.create_skill("solo-linux", "Cosas de Fedora", "x", "linux", **kw)
    skills.create_skill("solo-mac", "Cosas de la Mac", "x", "macos", **kw)
    assert [s.name for s in skills.list_user_skills(user_root=kw["user_root"])] == ["solo-linux", "solo-mac"]
    assert skills.list_user_skills(user_root=kw["user_root"] / "nada") == []


def test_list_skills_leaves_out_the_disabled_ones(kw):
    skills.create_skill("mia", DESC, "x", None, **kw)
    names = [s.name for s in skills.list_skills("linux", ["mia", "kde"], **kw)]
    assert "mia" not in names and "kde" in names  # only the user's own can be turned off


def test_similar_to_warns_about_descriptions_that_look_alike(kw):
    skills.create_skill("fotos", "Ordenar las fotos del usuario por fecha", "x", None, **kw)
    assert skills.similar_to("Ordenar las fotos del usuario por fecha y lugar", "linux", **kw) == ["fotos"]
    assert skills.similar_to("Preparar recetas de cocina vegana", "linux", **kw) == []
    assert skills.similar_to("Ordenar las fotos del usuario por fecha", "linux", exclude="fotos", **kw) == []
    assert skills.similar_to("", "linux", **kw) == []


def test_the_defaults_come_from_the_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USER_SKILLS_DIR", tmp_path / "mias")
    monkeypatch.setattr(config, "SKILLS_DIR", tmp_path / "serie")
    write_skill(tmp_path / "serie/common/base")
    skills.create_skill("nueva", DESC, "x", None)
    assert (tmp_path / "mias/nueva/SKILL.md").is_file()
    assert [s.name for s in skills.list_skills("linux")] == ["base", "nueva"]


def test_the_config_has_the_new_paths_and_limits(monkeypatch):
    monkeypatch.undo()  # the tests point those folders to a temporary one
    assert config.USER_SKILLS_DIR == config.CONFIG_DIR / "skills"
    assert config.MEMORY_DIR == config.CONFIG_DIR / "memory"
    assert (config.USER_SKILLS_MAX, config.SKILL_DESCRIPTION_MAX) == (15, 250)
