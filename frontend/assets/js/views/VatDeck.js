(function () {
  window.VatDeck = {
    data() {
      return { vats: [], lots: [], lotPick: null, err: "", msg: "", busy: "" };
    },
    methods: {
      async load() {
        this.err = "";
        try {
          const [v, c] = await Promise.all([YarnApi.listVats(), YarnApi.listCones()]);
          this.vats = (v.items || []).map((x) =>
            Object.assign({ actualInput: "青瓷色" }, x)
          );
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
      wd(vat) {
        return vat.wrong_dye || null;
      },
      wdLampClass(wd) {
        if (!wd) return "";
        // 直接消费后端唯一页态：rollback_done 与 detention_lamp 互斥
        if (wd.rollback_done) return "wd-lamp-rollback";
        if (wd.detention_lamp && wd.status === "detained") return "wd-lamp-detained";
        if (wd.detention_lamp) return "wd-lamp-shadow";
        return "wd-lamp-report";
      },
      wdLampText(wd) {
        if (!wd) return "";
        if (wd.rollback_done) return "已整缸回退 · 回退账 " + (wd.rollback_code || "");
        if (wd.status === "detained") return "扣留灯亮 · 正式扣留 " + (wd.detention_code || "");
        if (wd.status === "shadow") return "扣留灯亮 · 影子簿 " + (wd.shadow_code || "") + "（待班长升正）";
        return "错色待裁决 · 实测 " + wd.actual_color;
      },
      activeWd(vat) {
        const w = this.wd(vat);
        return w && (w.status === "reported" || w.status === "shadow" || w.status === "detained");
      },
      async reportWrong(vat) {
        if (!vat.occupied_lot_id) {
          this.err = vat.vat_code + " 当前无占用批，无法登记错染";
          return;
        }
        this.err = "";
        this.msg = "";
        this.busy = vat.vat_code + "-report";
        try {
          const r = await YarnApi.reportWrongDye(
            vat.vat_code,
            vat.occupied_lot_id,
            vat.actualInput || "青瓷色",
            "染缸页登记：缸沿滴色，复现错染"
          );
          this.msg = "错染已出账 " + r.case_code + "：错色仍留在 " + vat.vat_code + "，请择一裁决";
          await this.load();
        } catch (e) {
          this.err = e.message;
        } finally {
          this.busy = "";
        }
      },
      async rollbackWrong(vat) {
        const w = this.wd(vat);
        if (!window.confirm("甲写法：将把 " + vat.vat_code + " 的染程占用与错色在同一事务内整缸撤回，中途失败则回退账零增。确认整缸倒回？")) {
          return;
        }
        this.err = "";
        this.msg = "";
        this.busy = vat.vat_code + "-rollback";
        try {
          const r = await YarnApi.rollbackWrongDye(vat.vat_code, vat.occupied_lot_id || w.lot_id);
          this.msg = "甲·整缸回退完成：正式回退账 " + r.ledger_code + "（占用与错色同事务撤回）";
          await this.load();
        } catch (e) {
          this.err = e.message;
        } finally {
          this.busy = "";
        }
      },
      async shadowWrong(vat) {
        this.err = "";
        this.msg = "";
        this.busy = vat.vat_code + "-shadow";
        try {
          const r = await YarnApi.shadowWrongDye(vat.vat_code, vat.occupied_lot_id);
          this.msg = "乙·已记影子扣留簿 " + r.shadow_code + "：正式染程栏零改，待班长确认升正";
          await this.load();
        } catch (e) {
          this.err = e.message;
        } finally {
          this.busy = "";
        }
      },
      async confirmWrong(vat) {
        const w = this.wd(vat);
        if (!w || !w.shadow_code) return;
        if (!window.confirm("班长确认：将影子扣留 " + w.shadow_code + " 原子升正为正式扣留态，确认？")) {
          return;
        }
        this.err = "";
        this.msg = "";
        this.busy = vat.vat_code + "-confirm";
        try {
          const r = await YarnApi.confirmWrongDye(vat.vat_code, w.shadow_code);
          this.msg = "乙·已原子升正：正式扣留 " + r.detention_code + "，出库签同步硬闸";
          await this.load();
        } catch (e) {
          this.err = e.message;
        } finally {
          this.busy = "";
        }
      },
    },
    mounted() {
      this.load();
    },
    template: `
      <div class="panel">
        <div class="panel-head">染缸控制台 · 错染裁决（甲整缸回退 / 乙影子扣留，择一不混用）</div>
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
          <div v-for="v in vats" :key="v.vat_code" class="vat-tile"
               :class="{ occupied: v.occupied_lot_id, 'wd-active': activeWd(v), 'wd-done': wd(v) && wd(v).rollback_done }">
            <strong>{{ v.vat_code }}</strong>
            <div>容量 {{ v.capacity_kg }} kg</div>
            <div>阀反馈 {{ v.valve_feedback_ok ? '正常' : '中断' }}</div>
            <div v-if="v.occupied_lot">占用 {{ v.occupied_lot.lot_code }}（目标色 {{ v.occupied_lot.color_name }}）</div>

            <div class="wd-box" v-if="wd(v)">
              <div class="wd-lamp" :class="wdLampClass(wd(v))" :data-state="wd(v).status"
                   :data-detention-lamp="wd(v).detention_lamp ? 'on' : 'off'"
                   :data-rollback-done="wd(v).rollback_done ? 'on' : 'off'">
                <span class="wd-dot"></span><span>{{ wdLampText(wd(v)) }}</span>
              </div>
              <div class="wd-meta">案号 {{ wd(v).case_code }} · 实测错色 {{ wd(v).actual_color }} · 口径 {{ wd(v).mode_label }}</div>
              <div class="wd-actions">
                <button class="btn btn-danger" v-if="wd(v).can_rollback"
                        :disabled="busy === v.vat_code + '-rollback'"
                        @click="rollbackWrong(v)">甲 · 整缸回退（同事务撤占用+错色）</button>
                <button class="btn" v-if="wd(v).can_shadow"
                        :disabled="busy === v.vat_code + '-shadow'"
                        @click="shadowWrong(v)">乙 · 影子扣留（先簿后正）</button>
                <button class="btn btn-primary" v-if="wd(v).can_confirm"
                        :disabled="busy === v.vat_code + '-confirm'"
                        @click="confirmWrong(v)">班长确认 · 原子升正扣留</button>
                <span class="badge badge-warn" v-if="wd(v).status === 'detained'">正式扣留中 · 出库禁签</span>
                <span class="badge" v-if="wd(v).rollback_done">回退账已记 · 缸已倒空</span>
              </div>
            </div>
            <div class="wd-box wd-report-box" v-else-if="v.occupied_lot_id">
              <input v-model="v.actualInput" class="wd-input" placeholder="实测错色，如 青瓷色" />
              <button class="btn" :disabled="busy === v.vat_code + '-report'" @click="reportWrong(v)">登记错染出账（复现）</button>
            </div>

            <div style="margin-top:10px;display:flex;gap:8px">
              <button class="btn btn-primary" @click="start(v)">开染程</button>
              <button class="btn" style="background:var(--cream-200)" @click="close(v)"
                      v-if="v.occupied_lot_id && !activeWd(v)">结案</button>
            </div>
          </div>
        </div>
      </div>
    `,
  };
})();
