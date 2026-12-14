"""La prueba de una key (core/key_check.py), contra un servidor HTTP local."""

import dataclasses
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from claude_panel.core import key_check, providers

KEY = "sk-test-0123456789"


def test_https_on_macos_verifies_with_the_cas_that_travel_with_the_app(monkeypatch):
    monkeypatch.setattr(key_check.config, "PLATFORM", "macos")
    monkeypatch.setattr(key_check.certifi, "where", lambda: "/bundle/cacert.pem")
    seen = {}
    real = key_check.ssl.create_default_context

    def fake(**kwargs):
        seen.update(kwargs)
        return real()

    monkeypatch.setattr(key_check.ssl, "create_default_context", fake)
    key_check._tls_context()
    assert seen == {"cafile": "/bundle/cacert.pem"}


def test_https_on_linux_keeps_the_system_trust_store(monkeypatch):
    monkeypatch.setattr(key_check.config, "PLATFORM", "linux")
    seen = {}
    real = key_check.ssl.create_default_context

    def fake(**kwargs):
        seen.update(kwargs)
        return real()

    monkeypatch.setattr(key_check.ssl, "create_default_context", fake)
    key_check._tls_context()
    assert seen == {}


@pytest.fixture
def server():
    """A server that answers what `answer` says: (status, body) or None to cut the connection."""
    state = {"answer": (200, {}), "requests": [], "methods": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.respond(None)

        def do_POST(self):
            self.respond(json.loads(self.rfile.read(int(self.headers["content-length"]))))

        def respond(self, body):
            state["methods"].append(self.command)
            state["requests"].append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
            answer = state["answer"]
            if answer is None:
                self.connection.shutdown(socket.SHUT_RDWR)  # cut without a word
                return
            status, payload = answer
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(raw)))
            if status in (301, 302):
                self.send_header("location", "http://127.0.0.1:1/elsewhere")
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True).start()
    state["url"] = f"http://127.0.0.1:{httpd.server_port}/anthropic"
    yield state
    httpd.shutdown()
    httpd.server_close()


def local(provider, server):
    return dataclasses.replace(provider, base_url=server["url"])


def error(kind, message):
    return {"type": "error", "error": {"type": kind, "message": message}}


def test_a_good_key(server):
    server["answer"] = (200, {"type": "message", "content": []})
    result = key_check.check_key(local(providers.DEEPSEEK, server), KEY)
    assert result.ok and "DeepSeek" in result.message
    path, headers, body = server["requests"][0]
    assert path == "/anthropic/v1/messages"
    assert body["max_tokens"] == 1 and body["model"] == "deepseek-flash"  # the cheapest model, one token
    assert headers["authorization"] == f"Bearer {KEY}" and "x-api-key" not in headers


def test_claude_by_api_key_sends_x_api_key_and_the_id_the_api_knows(server):
    server["answer"] = (200, {})
    assert key_check.check_key(local(providers.CLAUDE_API, server), KEY).ok
    _, headers, body = server["requests"][0]
    assert headers["x-api-key"] == KEY and "authorization" not in headers
    assert body["model"] == "claude-haiku-5-5"  # «haiku» is a name of the CLI, not of the API


@pytest.mark.parametrize(
    ("status", "payload", "message"),
    [
        (401, error("authentication_error", "invalid x-api-key"), "La key no es válida"),
        (403, error("permission_error", "forbidden"), "La key no es válida"),
        (402, error("billing", "payment required"), "La cuenta no tiene saldo"),
        (400, error("invalid_request_error", "Your credit balance is too low"), "La cuenta no tiene saldo"),
        (429, error("rate_limit_error", "slow down"), "Límite de peticiones; prueba en un minuto"),
        (
            404,
            error("not_found_error", "model: deepseek-flash"),
            "El modelo deepseek-flash no existe en este proveedor",
        ),
        (400, error("invalid_request_error", "unknown model"), "El modelo deepseek-flash no existe en este proveedor"),
        (500, error("api_error", "boom"), "tiene un problema ahora (HTTP 500)"),
        (418, {}, "rechazó la prueba (HTTP 418)"),
    ],
)
def test_each_failure_says_what_is_wrong(server, status, payload, message):
    server["answer"] = (status, payload)
    result = key_check.check_key(local(providers.DEEPSEEK, server), KEY)
    assert not result.ok and message in result.message


def test_the_model_checked_can_be_another_one(server):
    server["answer"] = (404, error("not_found_error", "model"))
    result = key_check.check_key(local(providers.DEEPSEEK, server), KEY, "deepseek-v4-pro")
    assert "deepseek-v4-pro" in result.message and server["requests"][0][2]["model"] == "deepseek-v4-pro"


def test_a_cut_connection_is_no_connection(server):
    server["answer"] = None
    result = key_check.check_key(local(providers.DEEPSEEK, server), KEY)
    assert result == key_check.KeyCheck(False, "Sin conexión con DeepSeek.")


def test_nobody_listening_is_no_connection():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    provider = dataclasses.replace(providers.KIMI, base_url=f"http://127.0.0.1:{port}/anthropic")
    assert key_check.check_key(provider, KEY) == key_check.KeyCheck(False, "Sin conexión con Kimi.")


def test_a_timeout_is_no_connection():
    with socket.socket() as silent:  # accepts the connection (backlog) and never answers
        silent.bind(("127.0.0.1", 0))
        silent.listen(1)
        provider = dataclasses.replace(providers.GLM, base_url=f"http://127.0.0.1:{silent.getsockname()[1]}")
        result = key_check.check_key(provider, KEY, timeout=0.3)
    assert result == key_check.KeyCheck(False, "Sin conexión con GLM.")


def test_a_redirect_is_not_followed_with_the_key(server):
    server["answer"] = (302, {})
    result = key_check.check_key(local(providers.DEEPSEEK, server), KEY)
    assert not result.ok and len(server["requests"]) == 1


def test_an_empty_key_is_not_sent(server):
    assert not key_check.check_key(local(providers.DEEPSEEK, server), "  ").ok and server["requests"] == []


@pytest.mark.parametrize("status", [200, 400, 401, 402, 403, 404, 429, 500])
def test_the_key_is_never_in_the_message(server, status):
    server["answer"] = (status, error("x", f"echo of the key {KEY} and model"))  # even if the server repeats it
    assert KEY not in key_check.check_key(local(providers.DEEPSEEK, server), KEY).message


def test_the_key_is_not_in_the_message_when_the_connection_fails():
    provider = dataclasses.replace(providers.DEEPSEEK, base_url="http://127.0.0.1:1")
    assert KEY not in key_check.check_key(provider, KEY).message


def test_the_request_says_who_makes_it(server):
    from claude_panel import config

    server["answer"] = (200, {"type": "message", "content": []})
    key_check.check_key(local(providers.DEEPSEEK, server), KEY)
    assert server["requests"][0][1]["user-agent"] == f"claude-panel/{config.VERSION}"


def test_a_429_with_the_word_quota_is_the_rate_limit_not_an_empty_account(server):
    server["answer"] = (429, error("rate_limit_error", "quota of requests per minute exceeded"))
    result = key_check.check_key(local(providers.DEEPSEEK, server), KEY)
    assert not result.ok and "Límite de peticiones" in result.message
    server["answer"] = (402, error("billing", "insufficient balance"))
    assert "saldo" in key_check.check_key(local(providers.DEEPSEEK, server), KEY).message


# ------------------------------------------------------------ OpenAI (the key of GPT): the list of models
def test_an_openai_key_is_checked_with_the_list_of_models(server):
    server["answer"] = (200, {"data": []})
    result = key_check.check_key(local(providers.GPT_API, server), KEY)
    assert result == key_check.KeyCheck(True, "La key funciona con GPT (API key).")
    path, headers, body = server["requests"][0]
    assert server["methods"] == ["GET"] and path == "/anthropic/models" and body is None  # under its base URL
    assert headers["authorization"] == f"Bearer {KEY}" and "x-api-key" not in headers
    assert "anthropic-version" not in headers


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "La key no es válida"),
        (429, "Límite de peticiones; prueba en un minuto"),
        (500, "tiene un problema ahora (HTTP 500)"),
        (302, "rechazó la prueba (HTTP 302)"),
    ],
)
def test_each_failure_of_an_openai_key_says_what_is_wrong(server, status, message):
    server["answer"] = (status, error("invalid_request_error", f"echo of {KEY}"))
    result = key_check.check_key(local(providers.GPT_API, server), KEY)
    assert not result.ok and message in result.message and KEY not in result.message
    assert len(server["requests"]) == 1  # a redirect is not followed with the key
