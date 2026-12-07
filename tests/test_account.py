import json

from claude_panel.core.account import parse_status


def test_logged_in():
    s = parse_status(
        json.dumps(
            {
                "loggedIn": True,
                "email": "ana@example.com",
                "orgName": "Casa",
                "subscriptionType": "max",
                "loginExpiresAt": "2026-12-30T20:52:02.922Z",
            }
        )
    )
    assert s.logged_in
    assert (s.email, s.organization, s.plan) == ("ana@example.com", "Casa", "Max")
    assert s.expires_at is not None and s.expires_at.year == 2026
    assert s.summary == "ana@example.com · Max"


def test_logged_out():
    s = parse_status('{"loggedIn": false}')
    assert not s.logged_in
    assert s.summary == "Sin sesión"
    assert s.error == ""


def test_garbage_is_logged_out_with_error():
    s = parse_status("Error: something")
    assert not s.logged_in
    assert s.error


def test_unknown_plan_and_bad_date():
    s = parse_status('{"loggedIn": true, "subscriptionType": "student", "loginExpiresAt": "nope"}')
    assert s.plan == "Student"
    assert s.expires_at is None
