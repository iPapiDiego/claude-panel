"""La imagen del enlace del repositorio (GitHub › Social preview): sus medidas, su peso y que no viaja en el .dmg."""

import re
import struct

from claude_panel import config

ROOT = config.ROOT
PICTURE = ROOT / "docs" / "img" / "social-preview.png"


def test_the_picture_of_the_link_is_1280_by_640():
    header = PICTURE.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR"
    assert struct.unpack(">II", header[16:24]) == (1280, 640)


def test_the_picture_of_the_link_weighs_less_than_github_takes():
    assert PICTURE.stat().st_size < 1_000_000


def test_the_picture_of_the_link_stays_out_of_the_dmg():
    spec = (ROOT / "scripts" / "claude-panel.spec").read_text(encoding="utf-8")
    assert set(re.findall(r'\(str\(ROOT / "([^"]+)"\), "', spec)) == {"assets", "templates"}  # all the folders it packs
    assert '"docs"' not in spec
