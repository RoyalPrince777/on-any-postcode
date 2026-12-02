"""Isolated PostgreSQL acceptance; no external payment calls."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep
from uuid import uuid4

import pytest

from mission_control import (
    postgres_db,
    sika_accounting_controls,
    sika_double_entry,
    sika_journal_store,
    sika_payment_reservations,
    sika_treasury_controls,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("OAP_REAL_POSTGRES_PROOF") != "1",
    reason="explicit isolated PostgreSQL proof only",
)


@pytest.fixture(autouse=True)
def isolated_database():
    assert os.environ.get("OAP_PRIMARY_DATABASE_URL") == (
        "postgresql://postgres:postgres@127.0.0.1:5432/oap_ci"
    )
    sika_accounting_controls.init_schema(assume_yes=True)
    sika_journal_store.init_schema(assume_yes=True)
    sika_payment_reservations.init_schema(assume_yes=True)


def test_period_closure_blocks_concurrent_journal():
    key = uuid4().hex
    for suffix, klass in (("a", "asset"), ("b", "equity")):
        sika_accounting_controls.record_account(sika_double_entry.account(
            account_id=key + suffix, name=suffix, account_class=klass,
            currency="GBP", jurisdiction=key))
    with postgres_db.connect() as conn:
        conn.execute(
            """INSERT INTO oap_sika_accounting_periods
            (period_id,jurisdiction,start_date,end_date,status)
            VALUES (%s,%s,CURRENT_DATE,CURRENT_DATE,'OPEN')""", (key, key))
        conn.commit()
    batch = sika_double_entry.validate_batch(
        journal_id=key, reference=key, lines=[
            sika_double_entry.line(account_id=key+"a", side="debit", amount="1", currency="GBP"),
            sika_double_entry.line(account_id=key+"b", side="credit", amount="1", currency="GBP"),
        ])
    with ThreadPoolExecutor(max_workers=1) as pool:
        with postgres_db.connect() as conn:
            conn.execute(
                """UPDATE oap_sika_accounting_periods SET status='CLOSED',
                closed_by='ci',closed_at=CURRENT_TIMESTAMP WHERE period_id=%s""", (key,))
            blocker = conn.execute("SELECT pg_backend_pid()").fetchone()[0]
            started = monotonic()
            future = pool.submit(sika_journal_store.post_batch, batch)
            with postgres_db.connect() as observer:
                while True:
                    waiting = observer.execute(
                        """SELECT EXISTS (
                            SELECT 1 FROM pg_locks
                            WHERE NOT granted AND relation =
                                'oap_sika_accounting_periods'::regclass
                            AND %s = ANY(pg_blocking_pids(pid))
                        )""", (blocker,)).fetchone()[0]
                    if waiting:
                        break
                    assert monotonic() - started < 10, "journal never waited on period lock"
                    sleep(0.02)
            assert not future.done()
            print(f"SIKA observed lock wait after {monotonic() - started:.6f}s")
            conn.commit()
        with pytest.raises(sika_double_entry.LedgerError, match="accounting_period_not_open"):
            future.result(timeout=15)
    with postgres_db.connect(readonly=True) as conn:
        assert conn.execute("SELECT count(*) FROM oap_sika_journals WHERE journal_id=%s",
                            (key,)).fetchone()[0] == 0


@pytest.mark.parametrize("targets", [("CONSUMED", "CONSUMED"), ("CONSUMED", "RELEASED")])
def test_concurrent_reservation_recovery(monkeypatch, targets):
    key = uuid4().hex
    with postgres_db.connect() as conn:
        conn.execute(
            """INSERT INTO oap_sika_payment_holds
            (hold_id,payment_id,payer_account_id,amount,currency,status)
            VALUES (%s,%s,%s,1,'GBP','ACTIVE')""", (key,key,key))
        conn.commit()
    original = sika_payment_reservations.read_hold
    barrier = Barrier(2, timeout=10)

    def synchronized_read(payment_id):
        hold = original(payment_id)
        barrier.wait()
        return hold

    monkeypatch.setattr(sika_payment_reservations, "read_hold", synchronized_read)

    def attempt(target):
        try:
            return sika_payment_reservations.transition(payment_id=key, target_status=target).status
        except sika_payment_reservations.ReservationError:
            return "REJECTED"

    started = monotonic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt, target) for target in targets]
        results = [future.result(timeout=20) for future in futures]
    durable = original(key).status
    print(f"SIKA concurrent recovery and readback: {monotonic() - started:.6f}s")
    if targets[0] == targets[1]:
        assert results == ["CONSUMED", "CONSUMED"]
    else:
        assert sorted(results) == sorted([durable, "REJECTED"])
    assert durable in targets


def test_uncommitted_hold_rolls_back_on_disconnect():
    key = uuid4().hex
    started = monotonic()
    with pytest.raises(RuntimeError, match="interrupt"), postgres_db.connect() as conn:
        conn.execute(
            """INSERT INTO oap_sika_payment_holds
            (hold_id,payment_id,payer_account_id,amount,currency,status)
            VALUES (%s,%s,%s,1,'GBP','ACTIVE')""", (key,key,key))
        raise RuntimeError("interrupt")
    assert sika_payment_reservations.read_hold(key) is None
    print(f"SIKA rollback and readback: {monotonic() - started:.6f}s")


def test_prize_claim_is_durable_but_cannot_fund_reservation():
    key = uuid4().hex
    sika_treasury_controls.init_prize_schema(assume_yes=True)
    with pytest.raises(sika_treasury_controls.TreasuryError, match="customer_or_non_treasury"):
        sika_treasury_controls.record_prize_funding_claim(
            evidence_reference=key, company_account_reference=key,
            amount="100", fund_class="customer")
    sika_treasury_controls.record_prize_funding_claim(
        evidence_reference=key, company_account_reference=key,
        amount="100", fund_class="company_treasury")
    with pytest.raises(sika_treasury_controls.TreasuryError, match="authenticated_company"):
        sika_treasury_controls.reserve_prize(
            tournament_reference=key, evidence_reference=key, amount="50")
    with postgres_db.connect(readonly=True) as conn:
        assert conn.execute(
            "SELECT claimed_amount FROM oap_sika_prize_funding_evidence WHERE evidence_reference=%s",
            (key,),
        ).fetchone()[0] == 100
        assert conn.execute(
            "SELECT count(*) FROM oap_sika_prize_reservations WHERE tournament_reference=%s",
            (key,),
        ).fetchone()[0] == 0
