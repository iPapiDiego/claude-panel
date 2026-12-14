"""Los proveedores (core/providers.py): sus datos y el entorno que la CLI recibe con cada uno."""

import json
import os
import subprocess
import sys

import pytest

from claude_panel import config
from claude_panel.core import providers
from claude_panel.core.providers import MANAGED_VARS, provider_env
from conftest import REAL_HOME

KEY = "sk-test-0123456789"
THIRD_PARTIES = ["deepseek", "kimi", "glm", "minimax"]


def test_the_registry_is_in_the_order_of_the_settings():
    ids = ["claude", "claude-api", "gpt", "gpt-api", "deepseek", "kimi", "glm", "minimax"]
    assert [p.id for p in providers.PROVIDERS] == ids
    assert providers.get("deepseek") is providers.DEEPSEEK
    assert providers.get("nope") is providers.CLAUDE and providers.get(None) is providers.CLAUDE


def test_gpt_by_api_key_and_chatgpt_are_both_offered():
    assert providers.CODEX_PROVIDERS == (providers.GPT, providers.GPT_API)
    assert [p.id for p in providers.CODEX_PROVIDERS] == ["gpt", "gpt-api"]
    assert providers.GPT_API in providers.PROVIDERS and providers.GPT in providers.PROVIDERS
    assert providers.get("gpt-api") is providers.GPT_API
    assert providers.get("gpt") is providers.GPT
    assert providers.GPT.chatgpt_login and not providers.GPT_API.chatgpt_login
    assert providers.find("gpt") is providers.GPT and providers.find("deepseek") is providers.DEEPSEEK
    assert providers.find("nope") is None and providers.find(None) is None


def test_every_provider_says_which_engine_runs_it():
    assert {p.id for p in providers.PROVIDERS if p.engine == providers.CODEX_ENGINE} == {"gpt", "gpt-api"}
    assert {p.engine for p in providers.PROVIDERS} == {providers.CLAUDE_ENGINE, providers.CODEX_ENGINE}
    assert {p.engine for p in providers.CODEX_PROVIDERS} == {providers.CODEX_ENGINE} == {"codex"}


def test_only_the_subscription_of_claude_uses_the_claude_login():
    assert providers.CLAUDE.claude_login
    assert not providers.GPT.claude_login  # a subscription too, but of ChatGPT
    others = [p for p in (*providers.PROVIDERS, *providers.CODEX_PROVIDERS) if p is not providers.CLAUDE]
    assert not any(p.claude_login for p in others)


def test_the_data_of_gpt():
    models = [
        "gpt-6.3-astra",
        "gpt-6.2-sol",
        "gpt-6.2-astra",
        "gpt-6.1-terra",
        "gpt-6.1-sol",
        "gpt-6-astra",
        "gpt-6-sol",
        "gpt-6-luna",
        "gpt-5.6-sol",
        "gpt-5.6-terra",
        "gpt-5.6-luna",
        "gpt-5.5",
    ]
    for p in providers.CODEX_PROVIDERS:
        assert p.model_ids() == models and p.vision_models == set(models)
        assert list(p.efforts) == [("Bajo", "low"), ("Medio", "medium"), ("Alto", "high"), ("Muy alto", "xhigh")]
        assert (p.default_model, p.small_model, p.default_effort) == ("gpt-6.3-astra", "gpt-6-luna", "medium")
        assert p.web_search is True and p.auto_mode is False and p.native_models is False
    assert (providers.GPT.name, providers.GPT.auth, providers.GPT.base_url) == ("GPT (ChatGPT)", "subscription", "")
    assert (providers.GPT_API.name, providers.GPT_API.auth) == ("GPT (API key)", "api_key")
    assert providers.GPT_API.base_url == "https://api.openai.com/v1"


@pytest.mark.parametrize("provider", providers.CODEX_PROVIDERS)
def test_the_claude_cli_settings_are_not_for_codex(provider):
    with pytest.raises(ValueError, match="Codex"):
        provider_env(provider, provider.default_model)
    with pytest.raises(ValueError, match="Codex"):
        providers.helper_settings(provider)


def test_gpt_says_it_runs_on_gpt_of_openai():
    for provider in providers.CODEX_PROVIDERS:
        assert "funciona con GPT, de OpenAI;" in providers.identity_prompt(provider)
    assert "funciona con DeepSeek;" in providers.identity_prompt(providers.DEEPSEEK)


def test_the_limitations_of_gpt():
    subscription = providers.limitations(providers.GPT)
    api = providers.limitations(providers.GPT_API)
    restart = "Cuando cierres la aplicación y vuelvas a abrir Estrela, empezarás un chat nuevo."
    usage = "Verás los tokens y el contexto. Los límites de la suscripción de ChatGPT no se aplican a la API."
    assert restart in subscription and restart not in api
    assert usage in api and usage not in subscription


@pytest.mark.parametrize("provider", providers.CODEX_PROVIDERS, ids=[p.id for p in providers.CODEX_PROVIDERS])
def test_gpt_says_it_has_no_tools_of_the_panel_and_that_its_web_search_does_not_ask(provider):
    limits = providers.limitations(provider)
    assert "GPT todavía no puede mirar tu pantalla, escribir en otras apps ni crear skills." in limits
    (web,) = [line for line in limits if "búsqueda web" in line]
    assert web == "OpenAI realiza la búsqueda web sin pedir permiso en el panel."
    assert "El modo Auto no está disponible. Puedes usar Preguntar, Aceptar ediciones, Plan y Bypass." in limits
    assert not any("No ve imágenes" in line for line in limits)  # you can attach and paste them


@pytest.mark.parametrize("provider", providers.CODEX_PROVIDERS, ids=[p.id for p in providers.CODEX_PROVIDERS])
def test_gpt_sees_images_but_cannot_look_at_the_screen_yet(provider):
    for _label, model in provider.models:
        capabilities = providers.capabilities(provider, model)
        assert capabilities.images and not capabilities.screen, model


def test_the_helper_argv_is_the_command_as_a_list(monkeypatch):
    argv = providers.helper_argv(providers.GPT_API)
    assert argv == [sys.executable, "-P", "-E", "-m", "claude_panel.keyhelper", "gpt-api"]
    monkeypatch.setattr(providers.config, "FROZEN", True)
    assert providers.helper_argv(providers.GPT_API) == [sys.executable, "--key-helper", "gpt-api"]


def test_claude_keeps_the_models_and_efforts_of_the_config():
    for provider in (providers.CLAUDE, providers.CLAUDE_API):
        assert list(provider.models) == config.MODELS and list(provider.efforts) == config.EFFORTS
        assert provider.small_model == "haiku" and provider.auto_mode is True
        assert all(provider.sees_images(value) for _, value in config.MODELS)
    assert providers.CLAUDE.auth == "subscription" and providers.CLAUDE_API.auth == "api_key"
    assert providers.CLAUDE_API.base_url == "https://api.anthropic.com"


@pytest.mark.parametrize(
    ("provider_id", "url", "models", "small", "efforts", "window", "vision", "search"),
    [
        (
            "deepseek",
            "https://api.deepseek.com/anthropic",
            ["deepseek-flash", "deepseek-v4-pro"],
            "deepseek-flash",
            ["low", "high", "max"],
            786432,
            {"deepseek-flash"},
            True,
        ),
        (
            "kimi",
            "https://api.moonshot.ai/anthropic",
            ["kimi-k3.1-pro", "kimi-k3.1-pro-highspeed", "kimi-k3"],
            "kimi-k3",
            ["low", "high", "max"],
            1000000,
            {"kimi-k3.1-pro", "kimi-k3.1-pro-highspeed", "kimi-k3"},
            False,
        ),
        (
            "glm",
            "https://api.z.ai/api/anthropic",
            ["glm-5.4", "glm-5.3", "glm-5.3-flash", "glm-5.3-flashx"],
            "glm-5.3-flash",
            ["low", "max"],
            1000000,
            set(),
            False,
        ),
        (
            "minimax",
            "https://api.minimax.io/anthropic",
            ["MiniMax-M4", "MiniMax-M3.1-Flash", "MiniMax-M3"],
            "MiniMax-M3.1-Flash",
            ["low", "medium", "high", "max"],
            524288,
            {"MiniMax-M4", "MiniMax-M3.1-Flash", "MiniMax-M3"},
            False,
        ),
    ],
)
def test_the_data_of_each_third_party(provider_id, url, models, small, efforts, window, vision, search):
    p = providers.get(provider_id)
    assert (p.base_url, p.model_ids(), p.small_model, p.compact_window) == (url, models, small, window)
    assert [value for _, value in p.efforts] == efforts
    assert p.vision_models == vision and p.web_search is search
    assert p.auth == "api_key" and p.auto_mode is False  # «Auto» only after it is tried
    assert p.default_model in models and p.small_model in models and p.default_effort in efforts


def test_deepseek_labels_and_defaults():
    p = providers.DEEPSEEK
    assert list(p.models) == [("DeepSeek Flash", "deepseek-flash"), ("DeepSeek V4 Pro", "deepseek-v4-pro")]
    assert list(p.efforts) == [("Bajo", "low"), ("Alto", "high"), ("Máximo", "max")]
    assert p.default_model == "deepseek-flash" and not p.sees_images("deepseek-v4-pro")


def test_an_unknown_model_or_effort_falls_back_to_the_default():
    p = providers.DEEPSEEK
    assert p.valid_model("opus") == "deepseek-flash" and p.valid_model("deepseek-v4-pro") == "deepseek-v4-pro"
    assert p.valid_effort("xhigh") == "high" and p.valid_effort(None) == "high"


# ------------------------------------------------------------ the environment
@pytest.mark.parametrize("provider_id", THIRD_PARTIES)
def test_a_third_party_gets_its_address_and_models_but_never_a_key(provider_id):
    p = providers.get(provider_id)
    chosen = p.models[-1][1]
    env = provider_env(p, chosen, "linux")
    assert env["ANTHROPIC_BASE_URL"] == p.base_url
    assert env["ANTHROPIC_AUTH_TOKEN"] == "" and env["ANTHROPIC_API_KEY"] == ""  # the key comes from the helper
    assert env["ANTHROPIC_MODEL"] == chosen
    assert env["ANTHROPIC_DEFAULT_OPUS_MODEL"] == env["ANTHROPIC_DEFAULT_SONNET_MODEL"] == chosen
    assert env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == p.small_model
    assert env["CLAUDE_CODE_SUBAGENT_MODEL"] == chosen
    assert env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] == str(p.compact_window)
    assert set(env) == set(MANAGED_VARS)  # nothing else, and nothing of the shell left uncovered


def test_deepseek_environment_in_full():
    env = provider_env(providers.DEEPSEEK, "deepseek-v4-pro", "linux")
    assert {k: v for k, v in env.items() if v} == {
        "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic",
        "ANTHROPIC_MODEL": "deepseek-v4-pro",
        "ANTHROPIC_DEFAULT_OPUS_MODEL": "deepseek-v4-pro",
        "ANTHROPIC_DEFAULT_SONNET_MODEL": "deepseek-v4-pro",
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": "deepseek-flash",
        "CLAUDE_CODE_SUBAGENT_MODEL": "deepseek-v4-pro",
        "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "786432",
    }


def test_macos_fixes_bash_next_to_the_provider():
    env = provider_env(providers.DEEPSEEK, "deepseek-flash", "macos")
    assert env[providers.SHELL_VAR] == "/bin/bash" and env["ANTHROPIC_AUTH_TOKEN"] == ""
    settings = json.loads(providers.helper_settings(providers.DEEPSEEK, "deepseek-flash", "macos"))
    assert settings["env"] == env  # the inline copy wins over a project settings.json too
    assert providers.SHELL_VAR not in provider_env(providers.DEEPSEEK, "deepseek-flash", "linux")


def test_macos_fixes_the_shell_for_the_subscription_too():
    env = provider_env(providers.CLAUDE, "opus", "macos")
    assert env[providers.SHELL_VAR] == "/bin/bash" and {k: v for k, v in env.items() if v} == {
        providers.SHELL_VAR: "/bin/bash"
    }
    settings = json.loads(providers.helper_settings(providers.CLAUDE, "opus", "macos"))
    assert settings["env"][providers.SHELL_VAR] == "/bin/bash"


def test_a_model_of_another_provider_is_not_sent():
    assert provider_env(providers.DEEPSEEK, "opus")["ANTHROPIC_MODEL"] == "deepseek-flash"


def test_claude_by_api_key_has_its_address_and_no_key_and_its_own_models():
    env = provider_env(providers.CLAUDE_API, "opus")
    assert env["ANTHROPIC_API_KEY"] == "" and env["ANTHROPIC_AUTH_TOKEN"] == ""
    assert env["ANTHROPIC_BASE_URL"] == "https://api.anthropic.com"
    assert not any(env[name] for name in providers.MODEL_VARS)  # the CLI resolves opus, sonnet… by itself


CLAUDE_ENGINE_PROVIDERS = [p for p in providers.PROVIDERS if p.engine == providers.CLAUDE_ENGINE]


@pytest.mark.parametrize("provider", CLAUDE_ENGINE_PROVIDERS, ids=[p.id for p in CLAUDE_ENGINE_PROVIDERS])
def test_no_provider_puts_a_credential_in_the_environment(provider):
    env = provider_env(provider, provider.default_model)
    assert env["ANTHROPIC_AUTH_TOKEN"] == "" and env["ANTHROPIC_API_KEY"] == ""
    assert "key" not in " ".join(env.values()).lower()


def test_the_subscription_neutralizes_everything(monkeypatch):
    for name in MANAGED_VARS:  # a shell that exports all of them
        monkeypatch.setenv(name, "from-the-shell")
    env = provider_env(providers.CLAUDE, "opus", "linux")
    assert set(env) == set(MANAGED_VARS) and set(env.values()) == {""}


@pytest.mark.parametrize(
    "name",
    [
        "ANTHROPIC_UNIX_SOCKET",  # it took every request away from the provider (checked with the CLI)
        "CLAUDE_CODE_ASSUME_FIRST_PARTY_BASE_URL",
        "CLAUDE_CODE_USE_ANTHROPIC_AWS",
        "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD",
        "CLAUDE_CODE_USE_GATEWAY",
        "CLAUDE_CODE_USE_MANTLE",  # it left the CLI without models (checked with the CLI)
    ],
)
def test_the_shell_cannot_route_the_requests_somewhere_else(monkeypatch, name):
    monkeypatch.setenv(name, "from-the-shell")
    for provider in (providers.CLAUDE, providers.DEEPSEEK):
        assert provider_env(provider, "deepseek-flash")[name] == ""


def test_the_shell_cannot_override_each_claude_model(monkeypatch):
    for name in ("ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL"):
        monkeypatch.setenv(name, "from-the-shell")
    monkeypatch.setenv("ANTHROPIC_DEFAULT_FABLE_MODEL", "from-the-shell")
    env = provider_env(providers.CLAUDE, "opus")
    assert not any(env[name] for name in providers.MODEL_VARS)


def test_the_environment_never_goes_to_os_environ(monkeypatch):
    before = dict(os.environ)
    provider_env(providers.DEEPSEEK, "deepseek-flash")
    providers.helper_settings(providers.DEEPSEEK)
    assert dict(os.environ) == before


# ------------------------------------------------------------ the key helper (apiKeyHelper)
def test_the_subscription_has_no_helper_but_still_gets_its_environment_inline():
    settings = json.loads(providers.helper_settings(providers.CLAUDE))
    assert "apiKeyHelper" not in settings
    assert settings["env"] == providers.provider_env(providers.CLAUDE)


@pytest.mark.parametrize("provider_id", ["claude-api", *THIRD_PARTIES])
def test_a_provider_with_a_key_gets_a_helper_command_with_only_its_id(provider_id):
    import shlex

    provider = providers.get(provider_id)
    settings = json.loads(providers.helper_settings(provider))
    assert set(settings) == {"env", "apiKeyHelper"}
    assert settings["env"] == providers.provider_env(provider)
    argv = shlex.split(settings["apiKeyHelper"])
    assert argv[0] == sys.executable and argv[-1] == provider_id
    assert argv[1:-1] == ["-P", "-E", "-m", "claude_panel.keyhelper"]  # -P: no session folder; -E: no PYTHONPATH


def test_the_settings_repeat_the_environment_so_a_project_cannot_override_it():
    settings = json.loads(providers.helper_settings(providers.DEEPSEEK, "deepseek-v4-pro"))
    assert settings["env"] == providers.provider_env(providers.DEEPSEEK, "deepseek-v4-pro")
    assert settings["env"]["ANTHROPIC_BASE_URL"] == providers.DEEPSEEK.base_url
    assert settings["env"]["ANTHROPIC_AUTH_TOKEN"] == ""


def test_the_packaged_app_is_its_own_helper(monkeypatch):
    import shlex

    monkeypatch.setattr(providers.config, "FROZEN", True)
    command = json.loads(providers.helper_settings(providers.DEEPSEEK))["apiKeyHelper"]
    assert shlex.split(command) == [sys.executable, "--key-helper", "deepseek"]


def test_the_packaged_app_quotes_its_own_executable_inside_the_bundle(monkeypatch):
    import shlex

    executable = "/Applications/Mi App.app/Contents/MacOS/claude-panel"
    monkeypatch.setattr(providers.config, "FROZEN", True)
    monkeypatch.setattr(providers.sys, "executable", executable)
    command = providers.helper_command(providers.DEEPSEEK)
    assert command.startswith(f"'{executable}' --key-helper deepseek")  # it is inside a bundle with spaces
    assert shlex.split(command) == [executable, "--key-helper", "deepseek"]


def test_scrub_hides_what_looks_like_a_key():
    for text in (
        f"401 for {KEY} at the server",
        "Authorization: Bearer abcdef0123456789",
        "x-api-key: abcdef0123456789",
    ):
        assert providers.scrub(text).count("«key»") == 1
    assert providers.scrub("nothing here") == "nothing here"
    assert providers.scrub("model deepseek-flash not found") == "model deepseek-flash not found"


# ------------------------------------------------------------ what each model can do
def test_capabilities_per_provider_and_model():
    deepseek = providers.capabilities(providers.DEEPSEEK, "deepseek-flash")
    assert deepseek.images and deepseek.screen and deepseek.web_search and not deepseek.auto_mode
    assert not providers.capabilities(providers.DEEPSEEK, "deepseek-v4-pro").images
    assert not providers.capabilities(providers.DEEPSEEK, "deepseek-v4-pro").screen
    for label, model in providers.GLM.models:
        assert not providers.capabilities(providers.GLM, model).images, label
    claude = providers.capabilities(providers.CLAUDE, "opus")
    assert claude.images and claude.screen and claude.auto_mode


def test_capabilities_of_an_unknown_model_are_those_of_the_default():
    assert providers.capabilities(providers.DEEPSEEK, "opus") == providers.capabilities(providers.DEEPSEEK, None)
    assert providers.capabilities(providers.DEEPSEEK, None).images is providers.DEEPSEEK.sees_images(
        providers.DEEPSEEK.default_model
    )


def test_limitations_name_what_each_provider_lacks():
    deepseek = " ".join(providers.limitations(providers.DEEPSEEK))
    assert "imágenes" in deepseek and "Auto" in deepseek and "suscripción" in deepseek
    assert " ".join(providers.limitations(providers.GLM)).startswith("No ve imágenes:")
    assert providers.limitations(providers.CLAUDE) == []


# ------------------------------------------------------------ the CLI really reads an empty variable as absent
def _cli_auth_status(claude: str, env_overrides: dict[str, str]) -> dict:
    import json

    env = {**os.environ, "HOME": REAL_HOME, **env_overrides}  # it asks about the real login: only reads
    env.pop("CLAUDE_CONFIG_DIR", None)
    out = subprocess.run([claude, "auth", "status", "--json"], env=env, capture_output=True, timeout=60, text=True)
    return json.loads(out.stdout)


@pytest.mark.slow
def test_the_installed_cli_reads_empty_credentials_as_none(real_cli):
    """What provider_env relies on: «» in options.env overrides the shell and counts as not set."""
    base = _cli_auth_status(real_cli, {})
    if not base.get("loggedIn") or base.get("authMethod") != "claude.ai":
        pytest.skip("la CLI no tiene una sesión de suscripción")
    shell = {"ANTHROPIC_API_KEY": "sk-ant-not-real-000", "ANTHROPIC_AUTH_TOKEN": "not-real-000"}
    assert _cli_auth_status(real_cli, shell)["authMethod"] != "claude.ai"  # the shell variables do take over...
    neutral = provider_env(providers.CLAUDE)
    assert _cli_auth_status(real_cli, {**shell, **neutral})["authMethod"] == "claude.ai"  # ...unless it empties them
