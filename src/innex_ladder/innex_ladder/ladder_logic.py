"""Pure logic for bucket ladder drive and gamepad mapping."""

from innex_ladder.ladder_rules import can_run_chain

COMMAND_TIMEOUT_S = 0.25


def decide_drive(command, age, ladder):
    """Return the (ladder_drive, chain_drive) words to publish."""
    if command is None or age > COMMAND_TIMEOUT_S:
        return ('stop', 'stop')
    if command == 'lower':
        return ('lower', 'stop')
    if command == 'raise':
        return ('raise', 'stop')
    if command == 'chain':
        if can_run_chain(ladder):
            return ('stop', 'run')
        return ('stop', 'stop')
    return ('stop', 'stop')


def pick_command(buttons, rb_index, lower_index, raise_index, chain_index):
    """Turn a gamepad button list into a ladder command, or None."""
    if len(buttons) <= max(rb_index, lower_index, raise_index, chain_index):
        return None
    if not buttons[rb_index]:
        return None
    if buttons[lower_index]:
        return 'lower'
    if buttons[raise_index]:
        return 'raise'
    if buttons[chain_index]:
        return 'chain'
    return None
