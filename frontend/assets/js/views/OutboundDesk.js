(function () {
  window.OutboundDesk = {
    data() {
      return { lots: [], slips: [], wdCases: [], lotId: null, err: "", ok: "" };
    },
    computed: {
      activeWdCases() {
        return (this.wdCases || []).filter((c) =>
          ["reported", "shadow", "detained"].includes(c.status)
        );
      },
    },
    methods: {
      async refresh() {
        try {
          const [c, s, w] = await Promise.all([
            YarnApi.listCones(),
            YarnApi.listSlips(),
            YarnApi.listWrongDyeCases().catch(() => ({ items: [] })),
          ]);
          this.lots = (c.items || []).filter((l) => l.status === "finished" || l.status === "dyed");
          this.slips = s.items || [];
          this.wdCases = w.items || [];
        } catch (e) {
          this.err = e.message;
        }
      },
      wdStateText(c) {
        if (c.status === "reported") return "错染待裁决 · 禁签";
        if (c.status === "shadow") return "影子扣留 · 待班长升正 · 禁签";
        if (c.status === "detained") return "正式扣留 · 禁签";
        if (c.status === "rolled_back") return "已整缸回退（甲）";
        return c.status;
      },
      async sign() {
        this.err = "";
        this.ok = "";
        if (!this.lotId) {
          this.err = "请选择可出库纱批";
          return;
        }
        try {
          const r = await YarnApi.signOutbound(this.lotId);
          this.ok = "出库签 " + r.slip_code;
          await this.refresh();
        } catch (e) {
          this.err = e.message;
        }
      },
    },
    mounted() {
      this.refresh();
    },
    template: `
      <div class="panel">
        <div class="panel-head">出库签台 · 错染硬闸</div>
        <div style="padding:16px;display:flex;gap:12px;flex-wrap:wrap">
          <select v-model="lotId" style="padding:8px;border-radius:8px;min-width:220px">
            <option :value="null">选择纱批</option>
            <option v-for="l in lots" :key="l.id" :value="l.id">{{ l.lot_code }} · {{ l.color_name }}</option>
          </select>
          <button class="btn btn-primary" @click="sign">盖出库签</button>
          <span class="err" v-if="err">{{ err }}</span>
          <span style="color:var(--ok)" v-if="ok">{{ ok }}</span>
        </div>

        <div style="padding:0 16px 12px" v-if="activeWdCases.length">
          <div class="wd-intercept-head">错染拦截：以下纱批在裁决/扣留态，出库签服务一律拒签（前端禁用不等于放行）</div>
          <div class="table-wrap">
            <table class="data">
              <thead><tr><th>错染案号</th><th>纱批</th><th>染缸</th><th>实测错色</th><th>单一裁决口径</th><th>出库</th></tr></thead>
              <tbody>
                <tr v-for="c in activeWdCases" :key="c.id" class="wd-row-blocked">
                  <td>{{ c.case_code }}</td>
                  <td>{{ c.lot_code || c.lot_id }}</td>
                  <td>{{ c.vat_code }}</td>
                  <td>{{ c.actual_color }}</td>
                  <td>{{ c.mode_label || (c.resolution === 'jia_rollback' ? '整缸回退（甲）' : '影子扣留（乙）') }}</td>
                  <td><span class="badge badge-warn">禁盖出库签</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="table-wrap">
          <table class="data">
            <thead><tr><th>签号</th><th>纱批</th><th>捻度印</th><th>放行</th></tr></thead>
            <tbody>
              <tr v-for="s in slips" :key="s.id">
                <td>{{ s.slip_code }}</td>
                <td>{{ s.lot_id }}</td>
                <td>{{ s.twist_printed ? s.twist_value : '未印' }}</td>
                <td>{{ s.released ? '是' : '否' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    `,
  };
})();
