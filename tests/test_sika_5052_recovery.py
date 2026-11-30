"""Local SIKA 5052 upgrade recovery must stay idempotent and fail closed."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "apply_sika_5052.py"
SPEC = spec_from_file_location("sika_5052_local_repair", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
repair = module_from_spec(SPEC)
SPEC.loader.exec_module(repair)


def test_current_integrated_source_is_idempotent():
    root = Path(__file__).resolve().parents[1]
    for relative, transform in repair.FILES.items():
        current = (root / relative).read_text(encoding="utf-8")
        assert repair.TRANSFORMS[transform](current) == current


def test_missing_anchor_fails_closed():
    with pytest.raises(ValueError):
        repair.apply_store("from . import other_modules\n")
    with pytest.raises(ValueError):
        repair.apply_bank_html("<html>not an OAP bank page</html>")


def test_legacy_bank_page_removes_unverified_install_button():
    old = """{% set oap_app_name = 'OAP Bank' %}
<header class="top"><div class="brand">👑 OAP BANK</div><a class="pill" href="/pay">OAP Pay</a></header>
<div class="install-row">
<button class="pill" type="button" data-oap-install hidden>Install OAP Bank</button>
<div class="meta" data-oap-install-status role="status">Checking install support</div>
</div>
<a class="nav" href="/pay/bank/accounts"><strong>▤</strong>Accounts</a>"""
    upgraded = repair.apply_bank_html(old)
    assert "Install OAP Bank" not in upgraded
    assert "Browser access available" in upgraded
    assert "{% set oap_install_script = false %}" in upgraded
    assert 'href="/pay/bank/me"' in upgraded
    assert repair.apply_bank_html(upgraded) == upgraded


def test_current_header_with_missing_or_duplicate_account_link_fails_closed():
    root = Path(__file__).resolve().parents[1]
    current = (root / "mission_control/templates/oap_pay_bank.html").read_text(encoding="utf-8")
    account = '<a class="pill primary" href="/pay/bank/me">My SIKA Account · Sign in</a>'
    with pytest.raises(ValueError, match="incomplete"):
        repair.apply_bank_html(current.replace(account, ""))
    with pytest.raises(ValueError, match="ambiguous"):
        repair.apply_bank_html(current.replace(account, account + account))


def _load_deployment_checker():
    path = SCRIPT.with_name("check_sika_browser_5052.py")
    spec = spec_from_file_location("sika_deployment_checker", path)
    assert spec is not None and spec.loader is not None
    checker = module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker


def test_deployment_checker_preserves_hq_evidence_when_public_unreachable(monkeypatch):
    from urllib.error import URLError

    checker = _load_deployment_checker()

    def unavailable():
        raise URLError("public unavailable")

    monkeypatch.setattr(checker, "_checks", lambda: iter([
        ("public", unavailable), ("hq", lambda: [("HQ boundary", True)]),
        ("other", lambda: [("Lock", False)]),
    ]))
    assert checker.collect_checks() == [
        {"check": "public", "state": "UNKNOWN", "error": "URLError"},
        {"check": "HQ boundary", "state": "PASS"},
        {"check": "Lock", "state": "FAIL"},
    ]
    assert checker.main() == 1


def test_deployment_checker_never_passes_missing_financial_locks(monkeypatch):
    import json

    checker = _load_deployment_checker()
    status = {"money_movement_enabled": False, "regulated_execution_enabled": False,
              "capabilities": {}}
    monkeypatch.setattr(checker, "fetch", lambda *args, **kwargs: (
        200, {"Cache-Control": "no-store"}, json.dumps(status).encode(),
    ))
    groups = dict(checker._checks())
    rows = groups[f"Financial locks {checker.HQ}"]()
    assert rows[-1][1] is False
    assert rows[1][1] is True
