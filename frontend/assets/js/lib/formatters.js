(function () {
  const STATUS = {
    queued: "待排缸",
    dyeing: "染色中",
    dyed: "染毕",
    wound: "已络筒",
    finished: "成品",
    shipped: "已出库",
  };

  function statusLabel(code) {
    return STATUS[code] || code;
  }

  function moistureBadge(pct) {
    if (pct > 7.5) return { text: pct + "% 偏高", cls: "badge badge-warn" };
    return { text: pct + "%", cls: "badge" };
  }

  function formatDate(iso) {
    if (!iso) return "";
    try {
      const d = new Date(iso);
      return d.toLocaleString("zh-CN", { hour12: false });
    } catch (e) {
      return iso;
    }
  }

  function timelineKindIcon(kind) {
    const map = {
      intake: "收",
      dye_start: "染",
      dye_close: "封",
      winding: "络",
      twist: "捻",
      vat_hang: "挂",
      finish: "成",
      archive: "档",
    };
    return map[kind] || "·";
  }

  function truncate(str, n) {
    if (!str) return "";
    return str.length > n ? str.slice(0, n) + "…" : str;
  }

  function outboundScoreLabel(score) {
    if (score >= 80) return "可放行业务";
    if (score >= 50) return "需复核";
    return "阻塞";
  }

  window.YarnFormat = {
    statusLabel,
    moistureBadge,
    formatDate,
    timelineKindIcon,
    truncate,
    outboundScoreLabel,
  };
})();