import pytest

from deckgen.sim import can_pay, mana_value, pay


@pytest.mark.parametrize("cost,value", [("", 0), ("{0}", 0), ("{G}", 1), ("{2}{W}", 3), ("{10}{G}{G}", 12), ("{G/W}", 1)])
def test_mana_value(cost, value):
    assert mana_value(cost) == value


@pytest.mark.parametrize("cost,sources,ok", [
    ("{2}{W}", ["G", "G", "W"], True),
    ("{2}{W}", ["G", "G", "G"], False),
    ("{G}{W}", ["GW", "G"], True),      # the dual has to pay for white
    ("{G}{W}", ["GW"], False),
    ("{G}{G}{W}", ["GW", "GW", "W"], True),
    ("{G}{G}{W}", ["GW", "W", "W"], False),
    ("{G/W}{G/W}", ["G", "W"], True),
    ("{1}", ["C"], True),
    ("{C}", ["G"], False),
    ("{0}", [], True),
])
def test_can_pay(cost, sources, ok):
    assert can_pay(cost, sources) is ok


def test_payment_keeps_flexible_sources():
    assert pay("{1}", ["GW", "G", "W"]) == (1,)
    assert pay("{1}{W}", ["GW", "G", "G"]) == (0, 1)
    assert pay("{1}", ["G", "C"]) == (1,)  # colorless is not a color, so it is spent first
    assert pay("{W}", ["G"]) is None


@pytest.mark.parametrize("cost", ["{X}{G}", "{G/P}", "{2/W}", "{S}", "G"])
def test_unsupported_symbols_are_an_error(cost):
    with pytest.raises(ValueError):
        mana_value(cost)
