"""Tests for the drive decision and gamepad button mapping."""

from innex_ladder.ladder_logic import decide_drive, pick_command
from innex_ladder.ladder_rules import LadderState


def test_stops_when_command_is_too_old():
    """No command for longer than 0.25 s means stop both."""
    assert decide_drive('lower', 0.3, LadderState.UP) == ('stop', 'stop')


def test_fresh_command_still_works():
    """A command heard 0.2 s ago is still obeyed."""
    assert decide_drive('lower', 0.2, LadderState.UP) == ('lower', 'stop')


def test_no_command_means_stop():
    """Before any command has arrived, both machines are told to stop."""
    assert decide_drive(None, 0.0, LadderState.UP) == ('stop', 'stop')


def test_chain_runs_when_in_position():
    """The chain runs when the ladder is in position."""
    result = decide_drive('chain', 0.1, LadderState.IN_POSITION)
    assert result == ('stop', 'run')


def test_chain_blocked_unless_in_position():
    """The chain is told to stop in every state except in position."""
    for state in LadderState:
        if state != LadderState.IN_POSITION:
            assert decide_drive('chain', 0.1, state) == ('stop', 'stop')


def test_pick_command_requires_rb_held():
    """Action buttons do nothing unless RB is held."""
    buttons = [0] * 15
    buttons[0] = 1
    assert pick_command(buttons, 10, 0, 3, 14) is None

    buttons[10] = 1
    assert pick_command(buttons, 10, 0, 3, 14) == 'lower'


def test_pick_command_handles_raise_chain_and_short_list():
    """RB+Y raises, RB+chain runs chain, and short button lists return None."""
    buttons = [0] * 15
    buttons[10] = 1
    buttons[3] = 1
    assert pick_command(buttons, 10, 0, 3, 14) == 'raise'

    buttons[3] = 0
    buttons[14] = 1
    assert pick_command(buttons, 10, 0, 3, 14) == 'chain'

    assert pick_command([1, 1], 10, 0, 3, 14) is None
