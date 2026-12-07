from claude_panel.core import animation as an


def test_nothing_pending():
    assert an.reveal_step(0) == 0


def test_small_delta_types_slowly():
    assert an.reveal_step(3) == an.MIN_CHARS_PER_TICK


def test_big_delta_catches_up_fast():
    pending = 600
    shown, ticks = 0, 0
    while shown < pending:
        shown += an.reveal_step(pending - shown)
        ticks += 1
    assert ticks <= 30  # under a second even for a big chunk


def test_never_reveals_more_than_pending():
    assert an.reveal_step(1) == 1


def test_shimmer_band_moves():
    a = an.shimmer_weights(20, 5)
    b = an.shimmer_weights(20, 10)
    assert a.index(max(a)) < b.index(max(b))
    assert all(0 <= w <= 1 for w in a)


def test_shimmer_empty():
    assert an.shimmer_weights(0, 3) == []
