(function () {
  const base = "";

  async function request(path, options) {
    const res = await fetch(base + path, {
      credentials: "include",
      headers: { "Content-Type": "application/json", ...(options && options.headers) },
      ...options,
    });
    const text = await res.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (e) {
      data = { raw: text };
    }
    if (!res.ok) {
      const msg = (data && data.detail) || res.statusText || "请求失败";
      throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    }
    return data;
  }

  window.YarnApi = {
    login(username, password) {
      return request("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
    },
    logout() {
      return request("/api/auth/logout", { method: "POST" });
    },
    me() {
      return request("/api/auth/me");
    },
    listCones(q) {
      const qs = new URLSearchParams(q || {}).toString();
      return request("/api/cones" + (qs ? "?" + qs : ""));
    },
    getCone(id) {
      return request("/api/cones/" + id);
    },
    getTimeline(id) {
      return request("/api/cones/" + id + "/timeline");
    },
    listVats() {
      return request("/api/vats");
    },
    startVat(vat, lotId) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/start", {
        method: "POST",
        body: JSON.stringify({ lot_id: lotId }),
      });
    },
    closeVat(vat, lotId) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/close", {
        method: "POST",
        body: JSON.stringify({ lot_id: lotId }),
      });
    },
    reportWrongDye(vat, lotId, actualColor, note) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/wrong-dye/report", {
        method: "POST",
        body: JSON.stringify({ lot_id: lotId, actual_color: actualColor || "青瓷色", note: note || "" }),
      });
    },
    rollbackWrongDye(vat, lotId) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/wrong-dye/rollback", {
        method: "POST",
        body: JSON.stringify({ lot_id: lotId }),
      });
    },
    shadowWrongDye(vat, lotId, note) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/wrong-dye/shadow", {
        method: "POST",
        body: JSON.stringify({ lot_id: lotId, note: note || "" }),
      });
    },
    confirmWrongDye(vat, shadowCode) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/wrong-dye/confirm", {
        method: "POST",
        body: JSON.stringify({ shadow_code: shadowCode }),
      });
    },
    wrongDyeState(vat) {
      return request("/api/vats/" + encodeURIComponent(vat) + "/wrong-dye");
    },
    listWrongDyeCases() {
      return request("/api/vats/wrong-dye/cases");
    },
    signOutbound(lotId) {
      return request("/api/outbound/sign", {
        method: "POST",
        body: JSON.stringify({ lot_id: lotId }),
      });
    },
    listSlips() {
      return request("/api/outbound/slips");
    },
    shiftBoard() {
      return request("/api/shift-board");
    },
    pendingCuts() {
      return request("/api/pending-cuts");
    },
    postMeters(id, upper, lower) {
      return request("/api/cones/" + id + "/meters", {
        method: "POST",
        body: JSON.stringify({
          upper_meters: upper,
          lower_meters: lower,
          bobbin_aligned: true,
        }),
      });
    },
  };
})();