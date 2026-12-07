from types import SimpleNamespace as NS

from claude_panel.core.history import TranscriptItem, messages_to_items


def msg(kind, content):
    return NS(type=kind, message={"content": content})


def test_user_and_assistant_text():
    items = messages_to_items([msg("user", "hola"), msg("assistant", [{"type": "text", "text": "¡Hola!"}])])
    assert items == [TranscriptItem("user", "hola"), TranscriptItem("assistant", "¡Hola!")]


def test_images_counted_and_internal_messages_skipped():
    items = messages_to_items(
        [
            msg("user", [{"type": "image"}, {"type": "text", "text": "¿qué es?"}]),
            msg("user", "<command-name>/clear</command-name>"),
        ]
    )
    assert items == [TranscriptItem("user", "[1 imagen(es)]\n¿qué es?")]


def test_tool_use_becomes_tool_item():
    items = messages_to_items(
        [
            msg(
                "assistant",
                [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}, {"type": "text", "text": "  "}],
            )
        ]
    )
    assert items == [TranscriptItem("tool", tool_name="Bash", tool_input={"command": "ls"})]


def test_empty_message():
    assert messages_to_items([NS(type="user", message=None)]) == []
