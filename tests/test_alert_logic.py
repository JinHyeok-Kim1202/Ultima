from app.alert_logic import AlertState, ColorState, evaluate_alert


def test_first_yellow_sends_immediately() -> None:
    decision = evaluate_alert(
        AlertState(None, True, 0), ColorState.YELLOW, 100.0, 600, 3
    )
    assert decision.should_send is True
    assert decision.new_state == AlertState(100.0, False, 0)


def test_continuous_yellow_never_resends_without_white_reset() -> None:
    state = AlertState(100.0, False, 0)
    assert evaluate_alert(state, ColorState.YELLOW, 500.0, 600, 3).reason == "cooldown"
    assert evaluate_alert(state, ColorState.YELLOW, 900.0, 600, 3).reason == "waiting-for-white"


def test_white_requires_three_consecutive_checks() -> None:
    state = AlertState(100.0, False, 0)
    first = evaluate_alert(state, ColorState.WHITE, 200.0, 600, 3)
    second = evaluate_alert(first.new_state, ColorState.WHITE, 205.0, 600, 3)
    third = evaluate_alert(second.new_state, ColorState.WHITE, 210.0, 600, 3)

    assert first.reason == "white-confirming"
    assert first.new_state.white_seen_after_alert is False
    assert second.new_state.white_seen_after_alert is False
    assert third.reason == "white-reset"
    assert third.new_state.white_seen_after_alert is True


def test_yellow_breaks_white_confirmation_sequence() -> None:
    state = AlertState(100.0, False, 2)
    yellow = evaluate_alert(state, ColorState.YELLOW, 200.0, 600, 3)
    assert yellow.new_state.white_consecutive_count == 0
    assert yellow.new_state.white_seen_after_alert is False


def test_unknown_breaks_white_confirmation_sequence() -> None:
    state = AlertState(100.0, False, 2)
    unknown = evaluate_alert(state, ColorState.UNKNOWN, 200.0, 600, 3)
    assert unknown.new_state.white_consecutive_count == 0


def test_confirmed_white_then_yellow_sends_after_cooldown() -> None:
    state = AlertState(100.0, False, 0)
    for now in (200.0, 205.0, 210.0):
        state = evaluate_alert(state, ColorState.WHITE, now, 600, 3).new_state
    late = evaluate_alert(state, ColorState.YELLOW, 701.0, 600, 3)
    assert late.should_send is True
