(function () {
  window.OutboundDesk = {
    data() {
      return { lots: [], slips: [], lotId: null, err: "", ok: "" };
    },
    methods: {
      async refresh() {
        try {
          const [c, s] = await Promise.all([YarnApi.listCones(), YarnApi.listSlips()]);
          this.lots = (c.items || []).filter((l) => l.status === "finished" || l.status === "dyed");
          this.slips = s.items || [];
        } catch (e) {
          this.err = e.message;
        }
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
        <div class="panel-head">出库签台</div>
        <div style="padding:16px;display:flex;gap:12px;flex-wrap:wrap">
          <select v-model="lotId" style="padding:8px;border-radius:8px;min-width:220px">
            <option :value="null">选择纱批</option>
            <option v-for="l in lots" :key="l.id" :value="l.id">{{ l.lot_code }} · {{ l.color_name }}</option>
          </select>
          <button class="btn btn-primary" @click="sign">盖出库签</button>
          <span class="err" v-if="err">{{ err }}</span>
          <span style="color:var(--ok)" v-if="ok">{{ ok }}</span>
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