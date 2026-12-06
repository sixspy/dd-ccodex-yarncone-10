(function () {
  window.VatDeck = {
    data() {
      return { vats: [], lots: [], lotPick: null, err: "", msg: "" };
    },
    methods: {
      async load() {
        this.err = "";
        try {
          const [v, c] = await Promise.all([YarnApi.listVats(), YarnApi.listCones()]);
          this.vats = v.items || [];
          this.lots = c.items || [];
        } catch (e) {
          this.err = e.message;
        }
      },
      async start(vat) {
        if (!this.lotPick) {
          this.err = "请选择纱批";
          return;
        }
        this.err = "";
        this.msg = "";
        try {
          await YarnApi.startVat(vat.vat_code, this.lotPick);
          this.msg = "已开染程 " + vat.vat_code;
          await this.load();
        } catch (e) {
          this.err = e.message;
        }
      },
      async close(vat) {
        if (!vat.occupied_lot_id) return;
        try {
          await YarnApi.closeVat(vat.vat_code, vat.occupied_lot_id);
          this.msg = "已结案 " + vat.vat_code;
          await this.load();
        } catch (e) {
          this.err = e.message;
        }
      },
    },
    mounted() {
      this.load();
    },
    template: `
      <div class="panel">
        <div class="panel-head">染缸控制台</div>
        <div style="padding:12px 16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap">
          <label>挂批纱批 ID</label>
          <select v-model="lotPick" style="padding:8px;border-radius:8px">
            <option :value="null">—</option>
            <option v-for="l in lots" :key="l.id" :value="l.id">{{ l.lot_code }} ({{ l.id }})</option>
          </select>
          <span class="err" v-if="err">{{ err }}</span>
          <span style="color:var(--ok)" v-if="msg">{{ msg }}</span>
        </div>
        <div class="vat-grid">
          <div v-for="v in vats" :key="v.vat_code" class="vat-tile" :class="{ occupied: v.occupied_lot_id }">
            <strong>{{ v.vat_code }}</strong>
            <div>容量 {{ v.capacity_kg }} kg</div>
            <div>阀反馈 {{ v.valve_feedback_ok ? '正常' : '中断' }}</div>
            <div v-if="v.occupied_lot">占用 {{ v.occupied_lot.lot_code }}</div>
            <div style="margin-top:10px;display:flex;gap:8px">
              <button class="btn btn-primary" @click="start(v)">开染程</button>
              <button class="btn" style="background:var(--cream-200)" @click="close(v)" v-if="v.occupied_lot_id">结案</button>
            </div>
          </div>
        </div>
      </div>
    `,
  };
})();