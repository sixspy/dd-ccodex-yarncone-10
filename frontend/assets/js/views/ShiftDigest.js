(function () {
  window.ShiftDigest = {
    data() {
      return { board: null, cuts: [], err: "" };
    },
    methods: {
      async load() {
        try {
          const [b, p] = await Promise.all([YarnApi.shiftBoard(), YarnApi.pendingCuts()]);
          this.board = b;
          this.cuts = p.items || [];
        } catch (e) {
          this.err = e.message;
        }
      },
      wdLabel(c) {
        const map = {
          reported: "错色待裁决",
          shadow: "影子扣留·待升正",
          detained: "正式扣留中",
          rolled_back: "已整缸回退（甲）",
        };
        return map[c.status] || c.status;
      },
    },
    mounted() {
      this.load();
    },
    template: `
      <div class="panel">
        <div class="panel-head">班次摘要与裁切口</div>
        <p class="err" v-if="err" style="padding:0 16px">{{ err }}</p>
        <div class="detail-grid" v-if="board">
          <div>
            <h3>在制概况</h3>
            <div class="kv" v-for="(cnt, st) in board.digest.by_status" :key="st">
              <span class="k">{{ st }}</span><span>{{ cnt }} 批</span>
            </div>
            <p>含水偏高 {{ board.digest.moist_high }} 批 · 色牢待回 {{ board.digest.colorfast_wait }} 批</p>
          </div>
          <div>
            <h3>错染裁决（yarncone-10 · 择一）</h3>
            <p v-if="!board.wrong_dye || !board.wrong_dye.items.length" style="font-size:0.85rem;color:var(--muted)">
              本班暂无错染案底
            </p>
            <table class="data" v-else style="font-size:0.85rem">
              <thead><tr><th>案号</th><th>缸/批</th><th>实测色</th><th>唯一结果</th></tr></thead>
              <tbody>
                <tr v-for="c in board.wrong_dye.items" :key="c.id">
                  <td>{{ c.case_code }}</td>
                  <td>{{ c.vat_code }} / {{ c.lot_code || c.lot_id }}</td>
                  <td>{{ c.actual_color }}</td>
                  <td>
                    <span class="badge" :class="{ 'badge-warn': ['reported','shadow','detained'].includes(c.status) }">
                      {{ wdLabel(c) }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
            <p style="font-size:0.8rem;color:var(--muted)">
              回退账与扣留簿不得叠记：同一缸账上只留甲回退或乙扣留一种结果。
            </p>
          </div>
          <div>
            <h3>待实现裁切（{{ cuts.length }}）</h3>
            <ul style="font-size:0.85rem;max-height:360px;overflow:auto;padding-left:18px">
              <li v-for="c in cuts" :key="c.id">{{ c.label }}</li>
            </ul>
          </div>
        </div>
      </div>
    `,
  };
})();
