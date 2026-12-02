import pytest

from mission_control import sika_double_entry, sika_journal_store


def _batch():
    return sika_double_entry.validate_batch(
        journal_id="journal-1",
        reference="proof-1",
        lines=[
            sika_double_entry.line(
                account_id="cash",
                side="debit",
                amount="100.00",
                currency="GBP",
            ),
            sika_double_entry.line(
                account_id="customer-liability",
                side="credit",
                amount="100.00",
                currency="GBP",
            ),
        ],
    )


def test_reversal_batch_is_equal_and_opposite():
    original = _batch()
    reversal = sika_double_entry.reversal_batch(
        original=original,
        journal_id="journal-2",
        reference="reverse-proof-1",
    )
    assert reversal.balanced is True
    assert reversal.lines[0].side is sika_double_entry.Side.CREDIT
    assert reversal.lines[1].side is sika_double_entry.Side.DEBIT
    assert reversal.lines[0].amount == original.lines[0].amount
    assert reversal.lines[1].amount == original.lines[1].amount


def test_journal_store_schema_enforces_database_immutability():
    sql = "\n".join(sika_journal_store.SCHEMA_STATEMENTS)
    assert "BEFORE UPDATE OR DELETE ON oap_sika_journals" in sql
    assert "BEFORE UPDATE OR DELETE ON oap_sika_journal_lines" in sql
    assert "sika_journal_is_immutable" in sql


def test_journal_store_requires_explicit_human_schema_approval():
    with pytest.raises(RuntimeError, match="Explicit human approval required"):
        sika_journal_store.init_schema()


def test_journal_store_dry_run_moves_no_money():
    state = sika_journal_store.init_schema(assume_yes=True, dry_run=True)
    assert state["schema_ready"] is False
    assert state["human_authority_final"] is True


def test_journal_store_status_is_append_only_and_non_settling():
    status = sika_journal_store.status()
    assert status["append_only"] is True
    assert status["database_mutation_protection"] is True
    assert status["supports_compensating_reversals"] is True
    assert status["in_place_update_allowed"] is False
    assert status["in_place_delete_allowed"] is False
    assert status["settlement_execution"] is False
    assert status["external_money_movement"] is False


def test_post_rejects_forged_balanced_flag(monkeypatch):
    original = _batch()
    forged = sika_double_entry.JournalBatch(
        journal_id=original.journal_id, reference=original.reference,
        lines=(original.lines[0], sika_double_entry.line(
            account_id="customer-liability", side="credit",
            amount="99.00", currency="GBP")),
        balanced=True,
    )
    def forbidden(*args, **kwargs):
        pytest.fail("Invalid journal reached database")
    monkeypatch.setattr(sika_journal_store.postgres_db, "connect", forbidden)
    with pytest.raises(sika_double_entry.LedgerError, match="journal_not_balanced"):
        sika_journal_store.post_batch(forged)


@pytest.mark.parametrize("periods", [[], [("CLOSED",)], [("OPEN",), ("OPEN",)]])
def test_post_rejects_missing_closed_or_ambiguous_period(monkeypatch, periods):
    from unittest.mock import MagicMock
    connection = MagicMock()
    context = MagicMock()
    context.__enter__.return_value = connection
    monkeypatch.setattr(sika_journal_store.postgres_db, "connect", lambda: context)
    connection.execute.return_value.fetchone.return_value = ("GB",)
    connection.execute.return_value.fetchall.return_value = periods
    with pytest.raises(sika_double_entry.LedgerError, match="accounting_period_not_open"):
        sika_journal_store.post_batch(_batch())
    connection.commit.assert_not_called()
    assert not any("INSERT INTO" in call.args[0] for call in connection.execute.call_args_list)
