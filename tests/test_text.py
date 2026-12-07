from claude_panel.core.text import ZWSP, soft_breaks, strip_soft_breaks


def test_long_path_gets_break_points():
    out = soft_breaks("/home/diego/.local/state")
    assert out.count(ZWSP) >= 4
    assert strip_soft_breaks(out) == "/home/diego/.local/state"


def test_command_separators_break():
    assert ZWSP in soft_breaks("a,b;c=d|e")


def test_plain_words_untouched():
    assert soft_breaks("hola mundo") == "hola mundo"


def test_round_trip_keeps_text():
    cmd = "nvidia-smi --query-gpu=temperature.gpu,memory.used --format=csv"
    assert strip_soft_breaks(soft_breaks(cmd)) == cmd
