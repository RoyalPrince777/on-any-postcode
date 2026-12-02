from pathlib import Path


def test_link_message_sync_schema_is_explicit_and_serialized():
    source = Path("mission_control/link_message_sync.py").read_text(encoding="utf-8")

    assert "ALTER TABLE messages ADD COLUMN IF NOT EXISTS client_message_id UUID" in source
    assert "uq_messages_sender_client" in source
    assert "idx_messages_pair_created_id" in source
    assert "pg_advisory_xact_lock" in source


def test_link_send_accepts_client_message_id_for_idempotency():
    routes = Path("mission_control/link_message_routes.py").read_text(encoding="utf-8")
    store = Path("mission_control/product_store.py").read_text(encoding="utf-8")

    assert 'client_message_id=payload.get("client_message_id")' in routes
    assert "client_message_id: object = None" in store
    assert "client_message_id_conflict" in store
    assert "ON CONFLICT (sender_id,client_message_id)" in store


def test_retry_lookup_precedes_rate_limit():
    source = Path("mission_control/product_store.py").read_text(encoding="utf-8")

    lookup = source.index("WHERE sender_id=%s AND client_message_id=%s LIMIT 1")
    rate = source.index("linkup_rate_limit", lookup)
    assert lookup < rate


def test_stable_cursor_uses_timestamp_and_message_id():
    source = Path("mission_control/product_store.py").read_text(encoding="utf-8")
    routes = Path("mission_control/link_message_routes.py").read_text(encoding="utf-8")

    assert "after_id: object = None" in source
    assert "incomplete_message_cursor" in source
    assert "created_at=%s::timestamptz" in source
    assert "id>%s::uuid" in source
    assert "ORDER BY created_at ASC,id ASC" in source
    assert 'after_id=request.args.get("after_id", "")' in routes


def test_browser_reconnect_reuses_same_client_id_without_persistent_body_storage():
    script = Path("static/linkup_messages.js").read_text(encoding="utf-8")

    assert 'typeof crypto !== "undefined"' in script
    assert 'typeof crypto.randomUUID === "function"' in script
    assert "crypto.randomUUID()" in script
    assert "pendingRetries" in script
    assert 'window.addEventListener("online"' in script
    assert "pending.payload" in script
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert "indexedDB" not in script


def test_interrupted_retry_never_falls_back_to_changed_composer():
    script = Path("static/linkup_messages.js").read_text(encoding="utf-8")
    guard = script.split("const sendLink = async (form, fixedPayload = null) => {", 1)[1]
    readiness = guard.split("const textarea = bodyFor(form);", 1)[0]
    assert "if (fixedPayload) {" in readiness
    assert "showRetry(form, fixedPayload," in readiness
    assert "form.submit();" not in readiness
    assert "return;" in readiness
    assert "Messaging unavailable." in readiness
    assert "pending.payload" in script
    assert "localStorage" not in script


def test_sync_rollout_falls_back_before_schema_activation():
    source = Path("mission_control/product_store.py").read_text(encoding="utf-8")
    script = Path("static/linkup_messages.js").read_text(encoding="utf-8")

    assert 'INSERT INTO messages(sender_id,recipient_id,body)' in source
    assert "state.syncReady &&" in script
    assert 'typeof crypto !== "undefined"' in script
    assert 'typeof crypto.randomUUID === "function"' in script
    assert "status.idempotent_send === true && status.stable_cursor === true" in script


def test_explicit_sync_activation_commands_exist():
    source = Path("mission_control/__init__.py").read_text(encoding="utf-8")

    assert "OAP_LINK_MESSAGE_SYNC_MIGRATION_ON_BOOT" in source
    assert "oap-link-message-sync-status" in source
    assert "oap-init-link-message-sync" in source


def test_permission_denials_cannot_be_retried_or_queued_after_reconnect():
    script = Path("static/linkup_messages.js").read_text(encoding="utf-8")
    denied = script.split('if (error.status === 401 || error.status === 403 || code === "link_blocked" || code === "accepted_link_required") {', 1)[1]
    terminal = denied.split("} else if (", 1)[0]
    retry = denied.split("} else if (", 1)[1]
    assert "state.pendingRetries.delete(payload.client_message_id)" in terminal
    assert "localStatus.textContent = message;" in terminal
    assert "showRetry(" not in terminal
    assert "state.pendingRetries.clear()" in terminal
    assert "state.sessionInvalid = true" in terminal
    assert "active.abort()" in terminal
    assert "state.ready = false" in terminal
    assert "state.pendingRetries.set(payload.client_message_id" in retry
    assert "showRetry(form, payload, message)" in retry
    assert 'code === "link_blocked"' in script
    assert 'code === "accepted_link_required"' in script
    assert 'window.addEventListener("online"' in script


def test_live_acceptance_receipt_is_owner_scoped_and_content_free():
    store = Path("mission_control/product_store.py").read_text(encoding="utf-8")
    routes = Path("mission_control/link_message_routes.py").read_text(encoding="utf-8")

    assert "def message_acceptance_receipt(" in store
    assert "WHERE id=%s AND sender_id=%s" in store
    assert '"persisted": True' in store
    assert '"landed": True' in store
    assert '"seen": row[1] is not None' in store
    assert '"content_included": False' in store
    assert '"owner_scoped": True' in store
    assert '"body"' not in store.split("def message_acceptance_receipt(", 1)[1].split("def peer_messages_since(", 1)[0]
    assert '@bp.get("/linkup/messages/<message_id>/acceptance")' in routes
    assert "@web_security.login_required(api=True)" in routes
    assert "product_store.message_acceptance_receipt(identity, message_id)" in routes


def test_acceptance_receipt_does_not_fake_reconnect_proof():
    store = Path("mission_control/product_store.py").read_text(encoding="utf-8")

    receipt = store.split("def message_acceptance_receipt(", 1)[1].split("def peer_messages_since(", 1)[0]
    assert '"reconnect_readback_capable": row[3] is not None' in receipt
    assert "reconnect_proven" not in receipt


def test_recovery_receipt_is_scoped_to_authenticated_sender(monkeypatch):
    from contextlib import contextmanager

    from mission_control import product_store

    owner = "00000000-0000-0000-0000-000000000001"
    other = "00000000-0000-0000-0000-000000000002"
    client_id = "00000000-0000-0000-0000-000000000003"
    message_id = "00000000-0000-0000-0000-000000000004"

    class Connection:
        def execute(self, sql, params):
            assert "WHERE sender_id=%s AND client_message_id=%s" in sql
            assert "body" not in sql
            self.row = (message_id, None) if params == (owner, client_id) else None
            return self

        def fetchone(self):
            return self.row

    @contextmanager
    def connect(*, readonly):
        assert readonly is True
        yield Connection()

    monkeypatch.setattr(product_store.postgres_db, "connect", connect)
    assert product_store.recover_sent_message(owner, client_id) == {
        "message_id": message_id, "state": "landed", "seen": False,
    }
    assert product_store.recover_sent_message(other, client_id) is None


def test_recovery_endpoint_requires_authentication(anonymous_client):
    response = anonymous_client.get(
        "/linkup/messages/recovery/00000000-0000-0000-0000-000000000003"
    )
    assert response.status_code in (401, 403)


def test_automatic_retry_and_stale_poll_guards():
    script = Path("static/linkup_messages.js").read_text(encoding="utf-8")
    online = script.split('window.addEventListener("online"', 1)[1].split('window.addEventListener("pagehide"', 1)[0]
    assert "!pending.autoRetry" in online
    assert script.count("autoRetry: true") == 1
    assert "!error.status || error.status >= 500 || error.status === 429" in script
    assert "if (!form || state.polling || state.sessionInvalid)" in script
    assert script.count("state.activeForm !== form || recipientFor(form) !== peerId") == 2
    assert "window.clearInterval(state.pollTimer)" in script


def test_messaging_event_behaviour():
    import subprocess

    harness = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/linkup_messages.js", "utf8");
async function scenario() {
  const handlers = {}, events = {}, requests = [], rendered = [];
  const node = () => ({
    dataset: {}, appendChild() {}, replaceChildren() {},
    setAttribute() {}, addEventListener() {}, querySelector() { return null; }
  });
  const status = node(), submit = node(), body = {value: "hello", addEventListener() {}};
  const peer = {value: "peer", addEventListener() {}};
  const host = {appendChild(item) { rendered.push(item); }};
  const form = {
    querySelector(q) {
      if (q.includes("recipient_id")) return peer;
      if (q.includes("textarea")) return body;
      if (q.includes("submit")) return submit;
      return status;
    },
    addEventListener(k, fn) { handlers[k] = fn; },
    closest() { return {querySelector: () => host, querySelectorAll: () => []}; }
  };
  let outcome = 503, sequence = 0, deadline = null, cleared = 0;
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const response = (status, data) => ({ok: status < 400, status, json: async () => data});
  vm.runInNewContext(source, {
    document: {
      querySelector: () => null,
      querySelectorAll: q => q.startsWith("form") ? [form] : [],
      createElement: node
    },
    window: {addEventListener(k, fn) { events[k] = fn; }, setInterval: () => 1, clearInterval() {},
      setTimeout(fn, ms) { assert.equal(ms, 15000); deadline = fn; return 1; },
      clearTimeout() { deadline = null; cleared++; }},
    Headers, AbortController, URLSearchParams, CSS: {escape: x => x},
    navigator: {onLine: true}, crypto: {randomUUID: () => String(++sequence)},
    fetch: async (path, options) => {
      if (path.endsWith("/status")) return response(200, {
        ready: true, first_party: true, idempotent_send: true, stable_cursor: true
      });
      if (options.method !== "POST") return response(200, {messages: []});
      requests.push(JSON.parse(options.body));
      if (outcome === 0) return new Promise((resolve, reject) => {
        options.signal.addEventListener('abort', () => reject(new Error('aborted')), {once: true});
      });
      return response(outcome, outcome === 201 ? {state: "landed", message_id: "receipt"} : {});
    }
  });
  await flush();
  const send = () => handlers.submit({preventDefault() {}});
  send(); send(); await flush();
  assert.equal(requests.length, 1, "double tap");
  send(); await flush();
  assert.equal(requests[0].client_message_id, requests[1].client_message_id, "manual retry");
  outcome = 201; events.online(); await flush();
  assert.equal(requests.length, 3);
  assert.equal(requests[2].client_message_id, requests[0].client_message_id, "online retry");
  assert.equal(rendered.length, 1);
  body.value = "new message"; outcome = 400; send(); await flush();
  assert.notEqual(requests[3].client_message_id, requests[0].client_message_id);
  events.online(); await flush();
  assert.equal(requests.length, 4, "permanent failure not automatically retried");
  body.value = 'stalled message'; outcome = 0; send(); await flush();
  assert.equal(requests.length, 5);
  assert.equal(submit.disabled, true);
  assert.equal(typeof deadline, 'function');
  deadline(); await flush();
  assert.equal(submit.disabled, false);
  assert.equal(deadline, null);
  assert.equal(body.value, 'stalled message');
  outcome = 201; send(); await flush();
  assert.equal(requests.length, 6);
  assert.equal(requests[4].client_message_id, requests[5].client_message_id);
  assert.equal(body.value, '');
  assert.equal(cleared, 6);
  body.value = 'expired'; outcome = 401; send(); await flush();
  events.online(); send(); await flush();
  assert.equal(requests.length, 7, "expired session blocks further sends");
}
scenario().catch(error => { console.error(error); process.exitCode = 1; });
"""
    subprocess.run(["node", "-e", harness], check=True, timeout=30)


def test_send_deadline_cleanup_contract():
    script = Path("static/linkup_messages.js").read_text(encoding="utf-8")
    assert "window.setTimeout(() => controller.abort(), 15000)" in script
    assert "window.clearTimeout(deadline)" in script
