from innex_interfaces.action import Dump, Excavate
from innex_interfaces.msg import MechanismCommand, MechanismState


def test_mechanism_command_fields():
    msg = MechanismCommand()
    assert msg.ladder_lift == 0.0
    assert msg.ladder_chain == 0.0
    assert msg.dump_bed == 0.0
    assert msg.dump_door == 0.0
    assert hasattr(msg, 'header')


def test_mechanism_state_fields():
    msg = MechanismState()
    for field in (
        'teensy_armed', 'motor_power_ok', 'estop_latched',
        'ladder_at_up', 'ladder_at_down', 'chain_stalled',
        'bed_at_down', 'bed_at_up', 'door_at_closed', 'door_at_open',
    ):
        assert getattr(msg, field) is False
    assert msg.ladder_position == 0.0
    assert hasattr(msg, 'header')


def test_excavate_action_fields():
    goal = Excavate.Goal()
    result = Excavate.Result()
    feedback = Excavate.Feedback()
    assert (goal.max_duration_s, goal.drive_speed_mps, goal.chain_duty) == (0.0, 0.0, 0.0)
    assert (result.success, result.reason, result.elapsed_s) == (False, '', 0.0)
    assert feedback.STAGE_LOWERING == 0
    assert feedback.STAGE_DIGGING == 1
    assert feedback.STAGE_RAISING == 2
    assert feedback.STAGE_RECOVERING == 3
    assert (feedback.stage, feedback.elapsed_s, feedback.stall_count) == (0, 0.0, 0)


def test_dump_action_fields():
    goal = Dump.Goal()
    result = Dump.Result()
    feedback = Dump.Feedback()
    assert (goal.hold_duration_s, goal.max_duration_s, goal.enable_vibration) == (0.0, 0.0, False)
    assert (result.success, result.reason, result.elapsed_s) == (False, '', 0.0)
    assert feedback.STAGE_OPENING_DOOR == 0
    assert feedback.STAGE_RAISING_BED == 1
    assert feedback.STAGE_HOLDING == 2
    assert feedback.STAGE_LOWERING_BED == 3
    assert feedback.STAGE_CLOSING_DOOR == 4
    assert (feedback.stage, feedback.elapsed_s) == (0, 0.0)
