import pytest

from mission_control import sika_payment_reservations


def test_reservation_schema_is_durable_and_unique_per_payment():
    sql = "\n".join(sika_payment_reservations.SCHEMA_STATEMENTS)
    assert "payment_id TEXT NOT NULL UNIQUE" in sql
    assert "status IN ('ACTIVE','RELEASED','CONSUMED')" in sql
    assert "payer_account_id TEXT NOT NULL" in sql


def test_reservation_schema_init_requires_human_approval():
    with pytest.raises(RuntimeError, match="Explicit human approval required"):
        sika_payment_reservations.init_schema()


def test_reservation_model_tracks_active_state():
    hold = sika_payment_reservations.PaymentHold(
        hold_id="hold-1",
        payment_id="pay-1",
        payer_account_id="acct-1",
        amount=sika_payment_reservations.Decimal("12.00"),
        currency="GBP",
        status="ACTIVE",
    )
    assert hold.active is True
    assert hold.as_dict()["amount"] == "12.00"


def test_reservation_status_is_non_executing():
    status = sika_payment_reservations.status()
    assert status["persistent_holds"] is True
    assert status["payment_id_unique"] is True
    assert status["provider_calling"] is False
    assert status["money_movement"] is False


@pytest.mark.parametrize("amount", ["0.001", "0.009", "1.001", "NaN", "0", "-1"])
def test_hold_rejects_invalid_or_fractional_cent_amount(amount):
    with pytest.raises(sika_payment_reservations.ReservationError, match="hold_amount_invalid"):
        sika_payment_reservations._amount(amount)


@pytest.mark.parametrize("observed,accepted", [("CONSUMED", True), ("RELEASED", False)])
def test_concurrent_terminal_retry(monkeypatch, observed, accepted):
    from unittest.mock import MagicMock
    from decimal import Decimal
    module = sika_payment_reservations
    monkeypatch.setattr(module, "read_hold", lambda _: module.PaymentHold(
        "h", "p", "a", Decimal("12.00"), "GBP", "ACTIVE"))
    connection = MagicMock()
    context = MagicMock()
    context.__enter__.return_value = connection
    monkeypatch.setattr(module.postgres_db, "connect", lambda: context)
    connection.execute.return_value.fetchone.side_effect = [
        None, ("h", "p", "a", Decimal("12.00"), "GBP", observed)]
    if accepted:
        assert module.transition(payment_id="p", target_status="CONSUMED").status == observed
        connection.commit.assert_called_once()
    else:
        with pytest.raises(module.ReservationError, match="hold_state_changed"):
            module.transition(payment_id="p", target_status="CONSUMED")
        connection.commit.assert_not_called()
