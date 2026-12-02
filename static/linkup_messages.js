(() => {
  "use strict";

  const csrfToken = document.querySelector('meta[name="oap-csrf-token"]')?.content || "";
  const forms = Array.from(document.querySelectorAll("form[data-oap-link-composer]"));

  if (!forms.length) {
    return;
  }

  const state = {
    ready: false,
    activityReady: false,
    syncReady: false,
    activeForm: null,
    pollTimer: null,
    polling: false,
    sending: new Set(),
    sendControllers: new Set(),
    sessionInvalid: false,
    cursors: new Map(),
    pendingRetries: new Map(),
    renderedMessageIds: new Set(
      Array.from(document.querySelectorAll("[data-link-message-id]"))
        .map((node) => node.dataset.linkMessageId)
        .filter(Boolean),
    ),
  };

  const recipientFor = (form) => {
    const field = form.querySelector('[name="recipient_id"]');
    return field?.value || "";
  };

  const bodyFor = (form) => form.querySelector('textarea[name="body"]');

  const ensureStatusNode = (form, attribute, className) => {
    let node = form.querySelector(`[${attribute}]`);
    if (node) {
      return node;
    }
    node = document.createElement("p");
    node.className = className;
    node.setAttribute(attribute, "");
    node.setAttribute("role", "status");
    form.appendChild(node);
    return node;
  };

  const localStatusFor = (form) =>
    ensureStatusNode(form, "data-oap-composer-status", "oap-runtime-note");

  const apiJson = async (path, options = {}) => {
    const method = options.method || "GET";
    const headers = new Headers(options.headers || {});
    headers.set("Accept", "application/json");
    if (method !== "GET") {
      headers.set("Content-Type", "application/json");
      headers.set("X-OAP-CSRF", csrfToken);
    }
    const response = await fetch(path, {
      ...options,
      method,
      headers,
      credentials: "same-origin",
      cache: "no-store",
    });
    let payload = {};
    try {
      payload = await response.json();
    } catch (_error) {
      payload = {};
    }
    if (!response.ok) {
      const error = new Error(payload?.error?.code || `http_${response.status}`);
      error.code = payload?.error?.code || "request_failed";
      error.status = response.status;
      throw error;
    }
    return payload;
  };

  const initialCursorFor = (form) => {
    const panel = form.closest("[data-linkup-panel]");
    const nodes = Array.from(
      panel?.querySelectorAll("[data-created-at][data-link-message-id]") || [],
    );
    const cursors = nodes
      .map((node) => ({
        createdAt: node.dataset.createdAt || "",
        messageId: node.dataset.linkMessageId || "",
      }))
      .filter((cursor) => cursor.createdAt && cursor.messageId)
      .sort((a, b) =>
        a.createdAt === b.createdAt
          ? a.messageId.localeCompare(b.messageId)
          : a.createdAt.localeCompare(b.createdAt),
      );
    return cursors.at(-1) || { createdAt: "", messageId: "" };
  };

  const renderLiveLinks = (form, messages) => {
    const panel = form.closest("[data-linkup-panel]");
    const host = panel?.querySelector(".linkup-messages");
    if (!host) return;
    for (const message of messages || []) {
      if (!message.message_id || state.renderedMessageIds.has(message.message_id)) continue;
      state.renderedMessageIds.add(message.message_id);

      const item = document.createElement("div");
      item.className = `linkup-message ${message.direction === "sent" ? "outgoing" : "incoming"}`;
      item.dataset.linkMessageId = message.message_id;
      item.dataset.createdAt = message.created_at || "";

      const body = document.createElement("p");
      body.textContent = message.body || "";
      item.appendChild(body);

      const meta = document.createElement("div");
      meta.className = "linkup-meta";
      const time = document.createElement("span");
      time.textContent = message.created_at || "now";
      meta.appendChild(time);

      if (message.direction === "sent") {
        const stateNode = document.createElement("span");
        stateNode.dataset.oapMessageState = "";
        stateNode.dataset.messageId = message.message_id;
        stateNode.dataset.state = message.state || "landed";
        stateNode.textContent = message.state === "seen" ? "Lit" : "Landed";
        meta.appendChild(stateNode);
      } else {
        const seenButton = document.createElement("button");
        seenButton.type = "button";
        seenButton.className = "linkup-icon-btn";
        seenButton.textContent = "Lit";
        seenButton.addEventListener("click", async () => {
          try {
            const result = await apiJson(
              `/linkup/messages/${encodeURIComponent(message.message_id)}/seen`,
              { method: "POST", body: "{}" },
            );
            if (result.state === "seen") {
              seenButton.replaceWith(document.createTextNode("Lit"));
            }
          } catch (_error) {
            seenButton.textContent = "Try again";
          }
        });
        meta.appendChild(seenButton);
      }
      item.appendChild(meta);
      host.appendChild(item);
      host.scrollTop = host.scrollHeight;
    }
  };

  const updateRenderedStates = (messages) => {
    for (const message of messages || []) {
      const node = document.querySelector(
        `[data-oap-message-state][data-message-id="${CSS.escape(message.message_id)}"]`,
      );
      if (!node) {
        continue;
      }
      node.dataset.state = message.state;
      node.textContent = message.state === "seen" ? "Lit" : "Landed";
    }
  };

  const pollPeer = async () => {
    const form = state.activeForm;
    if (!form || state.polling || state.sessionInvalid) {
      return;
    }
    const peerId = recipientFor(form);
    if (!peerId) {
      return;
    }
    state.polling = true;
    try {
      const receipts = await apiJson(`/linkup/messages/state?peer_id=${encodeURIComponent(peerId)}`);
      if (state.sessionInvalid || state.activeForm !== form || recipientFor(form) !== peerId) {
        state.polling = false;
        return;
      }
      const messages = receipts.messages || [];
      updateRenderedStates(messages);
      const local = localStatusFor(form);
      if (messages.length && !local.querySelector("button")) {
        local.textContent = `Latest Link: ${messages[0].state === "seen" ? "Lit" : "Landed"}`;
      }
    } catch (_error) {
      // Existing persisted receipts remain valid if polling is unavailable.
    }

    try {
      const cursor = state.cursors.get(peerId) ?? initialCursorFor(form);
      if (!state.cursors.has(peerId)) state.cursors.set(peerId, cursor);
      const query = new URLSearchParams({ peer_id: peerId });
      if (cursor.createdAt) query.set("after", cursor.createdAt);
      if (cursor.messageId) query.set("after_id", cursor.messageId);
      const delta = await apiJson(`/linkup/messages/incoming?${query.toString()}`);
      if (state.sessionInvalid || state.activeForm !== form || recipientFor(form) !== peerId) return;
      const incoming = delta.messages || [];
      renderLiveLinks(form, incoming);
      if (incoming.length) {
        const newest = incoming[incoming.length - 1];
        state.cursors.set(peerId, {
          createdAt: newest?.created_at || cursor.createdAt,
          messageId: newest?.message_id || cursor.messageId,
        });
        const local = localStatusFor(form);
        if (!local.querySelector("button")) local.textContent = "New Link landed";
      }
    } catch (_error) {
      // Conversation remains usable if live delta sync temporarily degrades.
    } finally {
      state.polling = false;
    }
  };

  const startPolling = (form) => {
    if (state.sessionInvalid) return;
    state.activeForm = form;
    if (state.pollTimer) {
      window.clearInterval(state.pollTimer);
    }
    pollPeer();
    state.pollTimer = window.setInterval(pollPeer, 2500);
  };

  const ensureLocalReceipt = (form, payload, messageId) => {
    const panel = form.closest("[data-linkup-panel]");
    const host = panel?.querySelector(".linkup-messages");
    if (!host || !messageId || state.renderedMessageIds.has(messageId)) {
      return;
    }

    // The next live-delta poll can legitimately return the message we just sent.
    // Mark it rendered immediately so optimistic UI never duplicates a landed Link.
    state.renderedMessageIds.add(messageId);

    const item = document.createElement("div");
    item.className = "linkup-message outgoing";
    item.dataset.linkMessageId = messageId;

    const body = document.createElement("p");
    body.textContent = payload.body;
    item.appendChild(body);

    const meta = document.createElement("div");
    meta.className = "linkup-meta";

    const time = document.createElement("span");
    time.textContent = "just now";
    meta.appendChild(time);

    const receipt = document.createElement("span");
    receipt.dataset.oapMessageState = "";
    receipt.dataset.messageId = messageId;
    receipt.dataset.state = "landed";
    receipt.textContent = "Landed";
    meta.appendChild(receipt);

    item.appendChild(meta);
    host.appendChild(item);
    host.scrollTop = host.scrollHeight;
  };

  const showRetry = (form, payload, message) => {
    const node = localStatusFor(form);
    node.replaceChildren();
    const text = document.createElement("span");
    text.textContent = `${message} `;
    node.appendChild(text);
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "mc-secondary";
    retry.textContent = "Retry";
    retry.addEventListener("click", () => sendLink(form, payload));
    node.appendChild(retry);
  };

  const sendLink = async (form, fixedPayload = null) => {
    if (!state.ready) {
      if (fixedPayload) {
        // Never replace an interrupted idempotent retry with the current composer.
        showRetry(form, fixedPayload, "Link not ready. Retry when messaging is ready.");
        return;
      }
      localStatusFor(form).textContent = "Messaging unavailable. Reload to check your secure session.";
      return;
    }
    if (state.sending.has(form)) return;
    const textarea = bodyFor(form);
    const pending = [...state.pendingRetries.values()].find((entry) =>
      entry.form === form && entry.payload.recipient_id === recipientFor(form) &&
      entry.payload.body === (textarea?.value.trim() || ""));
    const payload = fixedPayload || pending?.payload || {
      recipient_id: recipientFor(form),
      body: textarea?.value.trim() || "",
      ...(state.syncReady &&
      typeof crypto !== "undefined" &&
      typeof crypto.randomUUID === "function"
        ? { client_message_id: crypto.randomUUID() }
        : {}),
    };
    if (!payload.recipient_id || !payload.body) {
      return;
    }
    if (!state.syncReady || !payload.client_message_id) {
      localStatusFor(form).textContent = "Safe messaging unavailable. Your draft has been kept.";
      return;
    }
    const controller = new AbortController();
    const deadline = window.setTimeout(() => controller.abort(), 15000);
    state.sendControllers.add(controller);
    state.sending.add(form);
    const submit = form.querySelector('button[type="submit"]');
    const localStatus = localStatusFor(form);
    if (submit) {
      submit.disabled = true;
    }
    localStatus.textContent = "Landing…";
    try {
      const result = await apiJson("/linkup/messages", {
        method: "POST",
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (state.sessionInvalid) return;
      if (result.state !== "landed" || !result.message_id) {
        const error = new Error("missing_landed_receipt");
        error.code = "missing_landed_receipt";
        throw error;
      }
      if (textarea && textarea.value.trim() === payload.body) {
        textarea.value = "";
      }
      localStatus.textContent = "Landed";
      state.pendingRetries.delete(payload.client_message_id);
      ensureLocalReceipt(form, payload, result.message_id);
      startPolling(form);
    } catch (error) {
      if (state.sessionInvalid) return;
      const code = error.code || "link_not_landed";
      const message =
        code === "link_blocked"
          ? "Link blocked. Nothing landed."
          : code === "accepted_link_required"
            ? "Accepted Link required. Nothing landed."
            : "Link did not land.";
      if (error.status === 401 || error.status === 403 || code === "link_blocked" || code === "accepted_link_required") {
        // Permission denials are terminal, never queued or offered for replay.
        if (payload.client_message_id) {
          state.pendingRetries.delete(payload.client_message_id);
        }
        if (error.status === 401 || error.status === 403) {
          state.sessionInvalid = true;
          window.clearInterval(state.pollTimer);
          state.pendingRetries.clear();
          state.ready = false;
          for (const active of state.sendControllers) active.abort();
          forms.forEach((composer) => {
            localStatusFor(composer).textContent = "Session or permission changed. Reload and sign in before sending.";
          });
        } else {
          localStatus.textContent = message;
        }
      } else if (
        state.syncReady &&
        payload.client_message_id &&
        (!error.status || error.status >= 500 || error.status === 429)
      ) {
        state.pendingRetries.set(payload.client_message_id, { form, payload, autoRetry: true });
        showRetry(form, payload, "Offline or interrupted. Safe retry queued.");
      } else {
        state.pendingRetries.set(payload.client_message_id, { form, payload });
        showRetry(form, payload, message);
      }
    } finally {
      window.clearTimeout(deadline);
      state.sendControllers.delete(controller);
      state.sending.delete(form);
      if (submit) {
        submit.disabled = false;
      }
    }
  };

  forms.forEach((form) => {
    const textarea = bodyFor(form);
    localStatusFor(form);
    form.addEventListener("submit", (event) => {
      if (!state.ready) {
        event.preventDefault();
        localStatusFor(form).textContent = "Messaging unavailable. Reload to check your secure session.";
        return;
      }
      event.preventDefault();
      sendLink(form);
    });
    textarea?.addEventListener("focus", () => startPolling(form));
    const recipient = form.querySelector('[name="recipient_id"]');
    recipient?.addEventListener("change", () => {
      startPolling(form);
    });
  });

  window.addEventListener("oap:linkup-engaged", (event) => {
    const panelId = String(event.detail?.panel || "");
    if (!panelId) return;
    const panel = document.querySelector(
      `[data-linkup-panel="${CSS.escape(panelId)}"]`,
    );
    const form = panel?.querySelector("form[data-oap-link-composer]");
    if (form) startPolling(form);
  });

  window.addEventListener("online", () => {
    pollPeer();
    for (const [clientId, pending] of state.pendingRetries.entries()) {
      if (!state.ready || !pending.autoRetry || state.sending.has(pending.form)) continue;
      sendLink(pending.form, pending.payload);
    }
  });

  window.addEventListener("pagehide", () => {
    if (state.pollTimer) {
      window.clearInterval(state.pollTimer);
    }
  });

  document.querySelectorAll("[data-oap-delete-link]").forEach((button) => {
    button.addEventListener("click", async () => {
      const messageId = button.dataset.messageId || "";
      if (!messageId || button.disabled) return;
      button.disabled = true;
      try {
        const result = await apiJson(`/linkup/messages/${encodeURIComponent(messageId)}`, { method: "DELETE", body: "{}" });
        if (result.deleted !== true) throw new Error("Delete unavailable");
        document.querySelector(`[data-link-message-id="${CSS.escape(messageId)}"]`)?.remove();
      } catch (error) {
        button.disabled = false;
      }
    });
  });
  apiJson("/linkup/messages/status")
    .then((status) => {
      state.ready = !state.sessionInvalid && status.ready === true && status.first_party === true;
      state.activityReady = status.activity_ready === true;
      state.syncReady =
        status.idempotent_send === true && status.stable_cursor === true;
      if (state.ready) {
        forms.forEach((form) => {
          localStatusFor(form).textContent = "Landing → Landed → Lit";
        });
      }
    })
    .catch(() => {
      state.ready = false;
      state.activityReady = false;
    });
})();
