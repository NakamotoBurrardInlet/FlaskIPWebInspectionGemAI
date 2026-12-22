(() => {
  "use strict";

  const THEME_STORAGE_KEY = "ipwizard.theme";
  const HISTORY_STORAGE_KEY = "ipwizard.history";
  const SESSION_KEY_STORAGE = "ipwizard.gemini_api_key";

  const state = {
    currentDossier: null,
    lastAiText: "",
    abortStream: null,
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  const escapeHtml = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");

  const displayVal = (val, fallback = "—") =>
    val === null || val === undefined || val === "" ? fallback : String(val);

  let toastTimer = null;
  function toast(message, duration = 3000) {
    const el = $("toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), duration);
  }

  // -------------------------------------------------------------------------
  // Theme Switcher: Light / Dark / Rainbow
  // -------------------------------------------------------------------------
  function applyTheme(theme) {
    const valid = ["light", "dark", "rainbow"].includes(theme) ? theme : "dark";
    document.documentElement.setAttribute("data-theme", valid);
    localStorage.setItem(THEME_STORAGE_KEY, valid);
    document.querySelectorAll("[data-theme-set]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.themeSet === valid);
    });
  }

  document.querySelectorAll("[data-theme-set]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTheme(btn.dataset.themeSet);
      toast(`Theme switched to ${btn.textContent} mode.`);
    });
  });

  applyTheme(localStorage.getItem(THEME_STORAGE_KEY) || "dark");

  // -------------------------------------------------------------------------
  // History Management
  // -------------------------------------------------------------------------
  function loadHistory() {
    try {
      return JSON.parse(localStorage.getItem(HISTORY_STORAGE_KEY) || "[]");
    } catch {
      return [];
    }
  }

  function pushHistory(ip) {
    const next = [ip, ...loadHistory().filter((item) => item !== ip)].slice(0, 5);
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next));
    renderHistory();
  }

  function renderHistory() {
    const container = $("recentHistory");
    const items = loadHistory();
    if (!items.length) {
      container.innerHTML = "";
      return;
    }
    container.innerHTML =
      `<span class="chip-label">Recent:</span>` +
      items
        .map(
          (ip) =>
            `<button type="button" class="chip" data-ip="${escapeHtml(ip)}">${escapeHtml(ip)}</button>`
        )
        .join("");
    container.querySelectorAll("[data-ip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("ipInput").value = btn.dataset.ip;
        runLookup(btn.dataset.ip, false);
      });
    });
  }

  // -------------------------------------------------------------------------
  // Gemini API Key Widget (session-only)
  // -------------------------------------------------------------------------
  function updateApiKeyPill() {
    const pill = $("apiKeyStatusPill");
    const hasInput = Boolean($("geminiApiKey").value.trim());
    const envReady = pill.textContent.includes("Env Key Ready");
    if (hasInput) {
      pill.classList.add("ready");
      pill.querySelector("span:last-child").textContent = "Key Entered";
    } else if (envReady) {
      pill.classList.add("ready");
    } else {
      pill.classList.remove("ready");
      pill.querySelector("span:last-child").textContent = "Key Needed";
    }
  }

  const savedSessionKey = sessionStorage.getItem(SESSION_KEY_STORAGE);
  if (savedSessionKey) {
    $("geminiApiKey").value = savedSessionKey;
    $("rememberKeyToggle").checked = true;
  }
  updateApiKeyPill();

  $("geminiApiKey").addEventListener("input", () => {
    if ($("rememberKeyToggle").checked) {
      sessionStorage.setItem(SESSION_KEY_STORAGE, $("geminiApiKey").value.trim());
    }
    updateApiKeyPill();
  });

  $("rememberKeyToggle").addEventListener("change", () => {
    if ($("rememberKeyToggle").checked) {
      sessionStorage.setItem(SESSION_KEY_STORAGE, $("geminiApiKey").value.trim());
    } else {
      sessionStorage.removeItem(SESSION_KEY_STORAGE);
    }
  });

  $("toggleKeyBtn").addEventListener("click", () => {
    const input = $("geminiApiKey");
    const isHidden = input.type === "password";
    input.type = isHidden ? "text" : "password";
    $("toggleKeyBtn").textContent = isHidden ? "Hide" : "Show";
  });

  $("clearKeyBtn").addEventListener("click", () => {
    $("geminiApiKey").value = "";
    sessionStorage.removeItem(SESSION_KEY_STORAGE);
    updateApiKeyPill();
    toast("Gemini API key cleared from browser.");
  });

  // -------------------------------------------------------------------------
  // Rendering IP Dossier
  // -------------------------------------------------------------------------
  function kvItem(k, v, mono = false) {
    return `<div class="kv-item"><span class="k">${escapeHtml(k)}</span><span class="v ${mono ? "mono" : ""}">${escapeHtml(displayVal(v))}</span></div>`;
  }

  function kvRow(k, v, mono = false) {
    return `<div class="kv-row"><span class="k">${escapeHtml(k)}</span><span class="v ${mono ? "mono" : ""}">${escapeHtml(displayVal(v))}</span></div>`;
  }

  function renderDossier(dossier) {
    state.currentDossier = dossier;
    const { query, location, network, rdap, mathematics, discrepancies, providers } = dossier;

    $("heroIpTitle").textContent = `${location.flag_emoji ? location.flag_emoji + " " : ""}${query.ip}`;
    $("heroIpSubtitle").textContent =
      query.resolved_hostname
        ? `Resolved from ${query.resolved_hostname} · Queried ${query.queried_at}`
        : `Queried ${query.queried_at}${query.cached ? " (cached)" : " (live)"}`;

    const clsBadge = $("classificationBadge");
    clsBadge.textContent = network.classification || "Analyzed";
    clsBadge.className = "badge ok";

    // Identity grid
    $("identityGrid").innerHTML = [
      kvItem("IP Address", query.ip, true),
      kvItem("Reverse DNS (PTR)", query.reverse_dns, true),
      kvItem("Resolved Hostname", query.resolved_hostname, true),
      kvItem("All DNS Records", (query.all_resolved_ips || []).join(", "), true),
      kvItem("ISP / Carrier", network.isp),
      kvItem("Organization", network.org),
      kvItem("Autonomous System", network.asn, true),
      kvItem("Domain", network.domain, true),
    ].join("");

    // Location & Time
    $("locationList").innerHTML = [
      kvRow("Continent", location.continent ? `${location.continent} (${location.continent_code || ""})` : null),
      kvRow("Country", location.country ? `${location.country} (${location.country_code || ""})` : null),
      kvRow("Region", location.region),
      kvRow("City / District", [location.city, location.district].filter(Boolean).join(", ") || null),
      kvRow("Postal Code", location.postal, true),
      kvRow("Coordinates", location.latitude != null ? `${location.latitude}, ${location.longitude}` : null, true),
      kvRow("Timezone", location.timezone ? `${location.timezone}${location.timezone_abbr ? " (" + location.timezone_abbr + ")" : ""}` : null),
      kvRow("Local Time", location.current_local_time, true),
      kvRow("Currency", location.currency ? `${location.currency} ${location.currency_name ? "— " + location.currency_name : ""}` : null),
      kvRow("Calling Code", location.calling_code ? `+${location.calling_code}` : null, true),
    ].join("");

    const osmLink = $("osmLink");
    if (location.osm_url) {
      osmLink.href = location.osm_url;
      osmLink.classList.remove("hidden");
    } else {
      osmLink.classList.add("hidden");
    }

    // Network & Signals
    $("asnBadge").textContent = network.asn || "No ASN";
    const signals = network.signals || {};
    $("signalPills").innerHTML = Object.entries({
      Mobile: signals.mobile,
      Proxy: signals.proxy,
      Hosting: signals.hosting,
      Anycast: signals.anycast,
      "EU Member": signals.is_eu,
    })
      .map(([label, val]) => {
        if (val === null || val === undefined) {
          return `<span class="sig-pill">${escapeHtml(label)}: N/A</span>`;
        }
        return `<span class="sig-pill ${val ? "true" : "false"}">${escapeHtml(label)}: ${val ? "YES" : "NO"}</span>`;
      })
      .join("");

    $("networkList").innerHTML = [
      kvRow("Network Class", network.classification),
      kvRow("AS Name (RIR)", network.as_name),
      kvRow("ISP", network.isp),
      kvRow("Organization", network.org),
      kvRow("Global Routable", mathematics.flags.is_global ? "Yes" : "No"),
      kvRow("Private / RFC1918", mathematics.flags.is_private ? "Yes" : "No"),
    ].join("");

    // RDAP section
    if (rdap) {
      $("rdapHandleBadge").textContent = rdap.handle || "RDAP Active";
      $("rdapHandleBadge").className = "badge ok";
      const regEvent = (rdap.events || []).find((e) => e.action === "registration");
      const modEvent = (rdap.events || []).find((e) => e.action === "last changed");
      $("rdapGrid").innerHTML = [
        kvItem("Registry Name", rdap.name),
        kvItem("Allocation Type", rdap.type),
        kvItem("CIDR Blocks", (rdap.cidrs || []).join(", "), true),
        kvItem("Range Start", rdap.start_address, true),
        kvItem("Range End", rdap.end_address, true),
        kvItem("Status", (rdap.status || []).join(", ")),
        kvItem("Registered", regEvent ? regEvent.date : null, true),
        kvItem("Last Changed", modEvent ? modEvent.date : null, true),
        kvItem("Port-43 WHOIS", rdap.port43_whois, true),
        kvItem("Parent Handle", rdap.parent_handle, true),
      ].join("");

      const ents = rdap.entities || [];
      $("rdapEntities").innerHTML = ents
        .map(
          (ent) => `
          <div class="entity-card">
            <span class="entity-roles">${escapeHtml((ent.roles || []).join(" · ") || "entity")}</span>
            <strong>${escapeHtml(ent.name || ent.handle || "Unnamed Entity")}</strong>
            ${ent.email ? `<div class="mono">${escapeHtml(ent.email)}</div>` : ""}
            ${ent.phone ? `<div class="mono">${escapeHtml(ent.phone)}</div>` : ""}
            ${ent.address ? `<div>${escapeHtml(ent.address)}</div>` : ""}
          </div>`
        )
        .join("");
    } else {
      $("rdapHandleBadge").textContent = "Unavailable";
      $("rdapHandleBadge").className = "badge warn";
      $("rdapGrid").innerHTML = kvItem("RDAP Status", "No RIR registration record returned for this IP.");
      $("rdapEntities").innerHTML = "";
    }

    // Binary & CIDR Math
    $("ipVersionBadge").textContent = `IPv${mathematics.version}`;
    $("mathList").innerHTML = [
      kvRow("Compressed", mathematics.compressed, true),
      kvRow("Exploded", mathematics.exploded, true),
      kvRow("Integer Value", mathematics.integer, true),
      kvRow("Hexadecimal", mathematics.hex, true),
      kvRow("Class / Scope", mathematics.legacy_class),
      kvRow("Subnet Block", mathematics.assumed_subnet, true),
      kvRow("Usable Hosts", mathematics.subnet_size, true),
      kvRow("PTR Zone", mathematics.reverse_pointer, true),
    ].join("");
    $("binaryBox").textContent = mathematics.binary;

    // Provider health
    const cacheBadge = $("cacheBadge");
    cacheBadge.textContent = query.cached ? "Cache Hit" : "Fresh Pull";
    cacheBadge.className = `badge ${query.cached ? "warn" : "ok"}`;

    $("providerList").innerHTML = Object.values(providers)
      .map(
        (p) => `
        <div class="provider-row">
          <div>
            <strong>${escapeHtml(p.source)}</strong>
            ${p.error ? `<div class="card-hint">${escapeHtml(p.error)}</div>` : ""}
          </div>
          <span class="badge ${p.ok ? "ok" : "warn"}">${p.ok ? "OK" : "Skipped"}</span>
        </div>`
      )
      .join("");

    // Discrepancies banner
    const banner = $("discrepancyBanner");
    if (discrepancies && discrepancies.length) {
      banner.innerHTML = `<strong>Cross-Database Notice:</strong> ${discrepancies.map(escapeHtml).join(" ")}`;
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }

    $("rawJsonPre").textContent = JSON.stringify(dossier, null, 2);
  }

  // -------------------------------------------------------------------------
  // Wildcard Responder Status & Controls
  // -------------------------------------------------------------------------
  function renderSocketStatus(status) {
    if (!status) return;
    const badge = $("socketStatusBadge");
    badge.textContent = status.active ? (status.wildcard ? "Wildcard Live" : "Scoped Live") : "Stopped";
    badge.className = `badge ${status.active ? "ok" : ""}`;

    const mainBind = status.main_app_bind || {};
    $("mainAppBindVal").textContent =
      mainBind.host && mainBind.port ? `${mainBind.host}:${mainBind.port}` : "Dev Server";
    $("responderBindVal").textContent = status.active
      ? `${status.bound_host}:${status.bound_port}`
      : "Inactive";
    $("responderHitsVal").textContent = String(status.requests_served ?? 0);
    $("responderIpVal").textContent = status.active_ip || "None";
    $("socketCurlCmd").textContent =
      status.curl_command || 'Click "Open & Bind" to launch wildcard JSON responder.';
  }

  async function refreshSocketStatus() {
    try {
      const res = await fetch("/api/socket/status");
      const data = await res.json();
      if (data.ok) renderSocketStatus(data.responder);
    } catch {
      // Ignore transient poll errors
    }
  }

  $("probePortBtn").addEventListener("click", async () => {
    const host = $("bindHost").value.trim();
    const port = Number($("bindPort").value || 0);
    try {
      const res = await fetch("/api/socket/probe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ host, port }),
      });
      const data = await res.json();
      if (!data.ok) {
        toast(data.error || "Probe failed.");
        return;
      }
      if (data.available) {
        toast(`Port ready: ${data.host}:${data.resolved_port}`);
      } else {
        toast(`Port unavailable: ${data.error}`);
      }
    } catch (err) {
      toast(`Probe error: ${err.message}`);
    }
  });

  $("bindSocketBtn").addEventListener("click", async () => {
    const host = $("bindHost").value.trim();
    const port = Number($("bindPort").value || 0);
    $("bindSocketBtn").disabled = true;
    try {
      const res = await fetch("/api/socket/bind", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ host, port }),
      });
      const data = await res.json();
      if (!data.ok) {
        toast(data.error || "Could not bind socket.");
        return;
      }
      renderSocketStatus(data.responder);
      toast(`Wildcard responder bound to ${data.responder.bound_host}:${data.responder.bound_port}`);
    } catch (err) {
      toast(`Bind error: ${err.message}`);
    } finally {
      $("bindSocketBtn").disabled = false;
    }
  });

  $("stopSocketBtn").addEventListener("click", async () => {
    try {
      const res = await fetch("/api/socket/stop", { method: "POST" });
      const data = await res.json();
      if (data.ok) {
        renderSocketStatus(data.responder);
        toast("Wildcard responder stopped.");
      }
    } catch (err) {
      toast(`Stop error: ${err.message}`);
    }
  });

  $("copyCurlBtn").addEventListener("click", () => {
    navigator.clipboard.writeText($("socketCurlCmd").textContent);
    toast("Command copied.");
  });

  // -------------------------------------------------------------------------
  // IP Lookup Flow
  // -------------------------------------------------------------------------
  async function runLookup(target, force = false) {
    const ip = (target || $("ipInput").value).trim();
    if (!ip) {
      toast("Please enter an IP address or domain.");
      return null;
    }
    $("lookupBtn").disabled = true;
    $("lookupBtn").textContent = "Querying…";
    try {
      const res = await fetch("/api/lookup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ip, force }),
      });
      const data = await res.json();
      if (!data.ok) {
        toast(data.error || "Lookup failed.");
        return null;
      }
      renderDossier(data.dossier);
      renderSocketStatus(data.responder);
      pushHistory(data.dossier.query.ip);
      toast(`Loaded attributes for ${data.dossier.query.ip}`);
      return data.dossier;
    } catch (err) {
      toast(`Network error: ${err.message}`);
      return null;
    } finally {
      $("lookupBtn").disabled = false;
      $("lookupBtn").textContent = "Search IP";
    }
  }

  $("lookupForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runLookup($("ipInput").value, false);
  });

  $("myIpBtn").addEventListener("click", async () => {
    $("myIpBtn").disabled = true;
    try {
      const res = await fetch("/api/my-ip");
      const data = await res.json();
      if (data.ok && data.ip) {
        $("ipInput").value = data.ip;
        await runLookup(data.ip, true);
      } else {
        toast(data.error || "Could not detect public IP.");
      }
    } catch (err) {
      toast(`Error detecting IP: ${err.message}`);
    } finally {
      $("myIpBtn").disabled = false;
    }
  });

  document.querySelectorAll(".quick-chips [data-ip]").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("ipInput").value = btn.dataset.ip;
      runLookup(btn.dataset.ip, false);
    });
  });

  // -------------------------------------------------------------------------
  // Gemini Connection Test & Streaming 400-Word Analysis
  // -------------------------------------------------------------------------
  function formatNarrativeHtml(text) {
    const escaped = escapeHtml(text);
    const bolded = escaped.replace(
      /\*\*(Who|What|Where|Why|How|When)(:?)\*\*/gi,
      '<strong class="w-head">$1$2</strong>'
    );
    return bolded
      .split(/\n{2,}/)
      .filter((p) => p.trim())
      .map((p) => `<p>${p.replace(/\n/g, "<br/>")}</p>`)
      .join("");
  }

  function countWords(text) {
    const clean = text.trim();
    return clean ? clean.split(/\s+/).length : 0;
  }

  $("testGeminiBtn").addEventListener("click", async () => {
    const badge = $("geminiLatencyBadge");
    badge.textContent = "Testing…";
    badge.className = "badge warn";
    $("testGeminiBtn").disabled = true;
    try {
      const res = await fetch("/api/gemini/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_key: $("geminiApiKey").value.trim(),
          model: $("geminiModel").value,
        }),
      });
      const data = await res.json();
      if (!data.ok) {
        badge.textContent = "Error";
        badge.className = "badge err";
        toast(data.error || "Gemini check failed.");
        return;
      }
      badge.textContent = `${data.reply || "ONLINE"} · ${data.latency_ms}ms`;
      badge.className = "badge ok";
      toast(`Connected to ${data.model} (${data.latency_ms}ms).`);
    } catch (err) {
      badge.textContent = "Offline";
      badge.className = "badge err";
      toast(`Test failed: ${err.message}`);
    } finally {
      $("testGeminiBtn").disabled = false;
    }
  });

  async function runGeminiAnalysis(dossierOverride = null, force = false) {
    const target = $("ipInput").value.trim();
    if (!dossierOverride && !state.currentDossier && !target) {
      toast("Search or enter an IP address first.");
      return;
    }

    if (state.abortStream) state.abortStream.abort();
    const controller = new AbortController();
    state.abortStream = controller;

    const output = $("aiOutput");
    output.classList.remove("empty-state");
    output.classList.add("streaming-cursor");
    output.textContent = "Synthesizing Who / What / Where / Why / How / When…";
    $("wordCountBadge").textContent = "Streaming…";
    $("wordCountBadge").className = "badge warn";
    $("generateAiBtn").disabled = true;
    $("forceReplyAllBtn").disabled = true;

    let fullText = "";

    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          ip: target,
          dossier: force ? null : dossierOverride || state.currentDossier,
          force,
          api_key: $("geminiApiKey").value.trim(),
          model: $("geminiModel").value,
          tone: $("geminiTone").value,
          thinking_level: $("thinkingLevel").value,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.error || `HTTP ${res.status}`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const chunk of events) {
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const payload = JSON.parse(line.slice(5).trim());
          if (payload.type === "delta") {
            fullText += payload.text;
            output.innerHTML = formatNarrativeHtml(fullText);
            $("wordCountBadge").textContent = `${countWords(fullText)} / 400 words`;
          } else if (payload.type === "done") {
            state.lastAiText = fullText;
            const wc = payload.word_count ?? countWords(fullText);
            $("wordCountBadge").textContent = `${wc} words · ${payload.latency_ms}ms`;
            $("wordCountBadge").className = `badge ${wc >= 350 && wc <= 460 ? "ok" : "warn"}`;
            $("geminiLatencyBadge").textContent = `${payload.model} · ${payload.latency_ms}ms`;
            $("geminiLatencyBadge").className = "badge ok";
            refreshSocketStatus();
          } else if (payload.type === "error") {
            throw new Error(payload.error || "Streaming error.");
          }
        }
      }
    } catch (err) {
      if (err.name !== "AbortError") {
        output.textContent = `Analysis error: ${err.message}`;
        $("wordCountBadge").textContent = "Failed";
        $("wordCountBadge").className = "badge err";
        toast(err.message);
      }
    } finally {
      output.classList.remove("streaming-cursor");
      $("generateAiBtn").disabled = false;
      $("forceReplyAllBtn").disabled = false;
    }
  }

  $("generateAiBtn").addEventListener("click", () => runGeminiAnalysis(null, false));

  $("forceReplyAllBtn").addEventListener("click", async () => {
    const dossier = await runLookup($("ipInput").value, true);
    if (dossier) {
      await runGeminiAnalysis(dossier, false);
    }
  });

  // -------------------------------------------------------------------------
  // Copy & Export helpers
  // -------------------------------------------------------------------------
  $("copyAiBtn").addEventListener("click", () => {
    if (!state.lastAiText) return toast("No AI essay to copy yet.");
    navigator.clipboard.writeText(state.lastAiText);
    toast("400-word analysis copied.");
  });

  $("copyJsonBtn").addEventListener("click", () => {
    if (!state.currentDossier) return toast("Run an IP lookup first.");
    navigator.clipboard.writeText(JSON.stringify(state.currentDossier, null, 2));
    toast("Full IP JSON dossier copied.");
  });

  $("downloadJsonBtn").addEventListener("click", () => {
    if (!state.currentDossier) return toast("Run an IP lookup first.");
    const ipSlug = state.currentDossier.query.ip.replaceAll(":", "_");
    const blob = new Blob([JSON.stringify(state.currentDossier, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `ip-wizard-${ipSlug}.json`;
    link.click();
    URL.revokeObjectURL(url);
  });

  // Boot
  renderHistory();
  renderSocketStatus(window.__INITIAL_RESPONDER__);
  setInterval(refreshSocketStatus, 8000);
})();

