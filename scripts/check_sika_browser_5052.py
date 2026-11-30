#!/usr/bin/env python3
"""Read-only SIKA checks: public discovery on 5052, private HQ/account on 5000.

No provisioning, payment execution, service restart, or data modification.
Run: python scripts/check_sika_browser_5052.py
"""
from __future__ import annotations

import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "http://127.0.0.1:5052"
HQ = "http://127.0.0.1:5000"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(path: str, *, base: str = BASE):
    request = Request(base + path, headers={"Accept": "text/html,application/json"})
    try:
        with build_opener(NoRedirect).open(request, timeout=5) as response:
            return response.status, response.headers, response.read(300_000)
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read(300_000)


def _checks():
    """Each check group is independent, so a failed port does not hide the other."""
    def bank_page():
        code, headers, body = fetch("/pay/bank")
        return [
            ("Bank page loads", code == 200),
            ("Bank page not cached", "no-store" in headers.get("Cache-Control", "").lower()),
            ("Account navigation available", b'href="/pay/bank/me"' in body or
             ('href="' + HQ + '/pay/bank/me"').encode() in body),
        ]

    def store_page():
        code, _, body = fetch("/store")
        return [("OAP Store loads", code == 200),
                ("Store browser choice", b"Open in Browser" in body)]

    def store_catalogue():
        code, _, body = fetch("/oap-store/apps")
        item = None
        if code == 200:
            catalogue = json.loads(body)
            item = next((x for x in catalogue.get("apps", ())
                         if x.get("app_id") == "oap.usa_royalty_bank"), None)
        return [
            ("SIKA appears in Store", item is not None),
            ("Browser routes point to SIKA", bool(item) and
             item.get("browser_url") == "/pay/bank" and
             item.get("browser_account_url") == "/pay/bank/me"),
            ("Install remains blocked", bool(item) and
             item.get("install_enabled") is False and item.get("install_url") is None),
        ]

    def account_handoff():
        code, headers, _ = fetch("/pay/bank/me")
        return [
            ("Public account door hands off to HQ 5000",
             code == 302 and headers.get("Location") == HQ + "/pay/bank/me"),
            ("Public account handoff not cached",
             "no-store" in headers.get("Cache-Control", "").lower()),
        ]

    def boundary(path, base, codes):
        code, headers, _ = fetch(path, base=base)
        return [(f"{base} boundary {path}",
                 code in codes and "no-store" in headers.get("Cache-Control", "").lower())]

    def financial_locks(base):
        code, headers, body = fetch("/pay/bank/status", base=base)
        if code != 200:
            return [(f"{base} bank status reachable", False)]
        status = json.loads(body)
        capabilities = status.get("capabilities")
        expected = {
            "accept_deposits", "bank_accounts", "cash_out", "execute_payments",
            "foreign_exchange", "hold_customer_funds", "issue_payment_cards",
            "issue_redeemable_sika",
        }
        return [
            (f"{base} bank status not cached",
             "no-store" in headers.get("Cache-Control", "").lower()),
            (f"{base} money movement locked", status.get("money_movement_enabled") is False),
            (f"{base} regulated execution locked", status.get("regulated_execution_enabled") is False),
            (f"{base} all regulated capabilities explicitly locked",
             isinstance(capabilities, dict) and set(capabilities) == expected and
             all(value is False for value in capabilities.values())),
        ]

    yield "Public bank page", bank_page
    yield "Public Store page", store_page
    yield "Public Store catalogue", store_catalogue
    yield "Public account handoff", account_handoff
    for path in ("/pay/bank/me/status", "/pay/bank/me/activity", "/pay/bank/me/transactions",
                 "/pay/bank/control-center", "/pay/bank/founder/provision", "/mission/brain/status"):
        yield f"Public boundary {path}", lambda path=path: boundary(path, BASE, (404,))
    for path in ("/pay/bank/me", "/pay/bank/control-center"):
        yield f"HQ boundary {path}", lambda path=path: boundary(path, HQ, (302, 303, 401, 403))
    for base in (BASE, HQ):
        yield f"Financial locks {base}", lambda base=base: financial_locks(base)


def collect_checks():
    results = []
    for label, check in _checks():
        try:
            results.extend({"check": name, "state": "PASS" if passed else "FAIL"}
                           for name, passed in check())
        except (URLError, TimeoutError, OSError, ValueError, TypeError, AttributeError) as exc:
            results.append({"check": label, "state": "UNKNOWN", "error": type(exc).__name__})
    return results


def main() -> int:
    results = collect_checks()
    counts = {state: sum(row["state"] == state for row in results)
              for state in ("PASS", "FAIL", "UNKNOWN")}
    if "--json" in sys.argv[1:]:
        print(json.dumps({"scope": "local_read_only_boundary_checks", "checks": results,
                          "counts": counts, "authenticated_founder_assessed": False,
                          "physical_device_assessed": False, "production_assessed": False}))
    else:
        for row in results:
            print(f"{row['state']}  {row['check']}")
        print(f"Local SIKA checks: {counts}; authenticated Founder/device/production readiness NOT assessed.")
    return 1 if counts["FAIL"] else 2 if counts["UNKNOWN"] or not results else 0


if __name__ == "__main__":
    sys.exit(main())
