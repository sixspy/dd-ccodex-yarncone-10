(function () {
  const { createApp } = Vue;

  createApp({
    components: {
      LoginPane: window.LoginPane,
      MasterDetailBench: window.MasterDetailBench,
      VatDeck: window.VatDeck,
      OutboundDesk: window.OutboundDesk,
      ShiftDigest: window.ShiftDigest,
    },
    data() {
      return { authed: false, user: null, tab: "bench" };
    },
    methods: {
      async trySession() {
        try {
          this.user = await YarnApi.me();
          this.authed = true;
        } catch (e) {
          this.authed = false;
        }
      },
      onLogin() {
        this.trySession();
      },
      async logout() {
        await YarnApi.logout();
        this.authed = false;
        this.user = null;
      },
      setTab(name) {
        this.tab = name;
      },
    },
    mounted() {
      this.trySession();
    },
    template: `
      <div v-if="!authed">
        <LoginPane @success="onLogin" />
      </div>
      <div v-else>
        <header class="shell-header">
          <div>
            <h1>络筒染色纱批台</h1>
            <div class="sub">主从分栏 · 染程垂直时间线 · 端口 13611</div>
          </div>
          <div style="display:flex;gap:10px;align-items:center">
            <span>{{ user && user.display_name }}</span>
            <button class="btn btn-ghost" @click="logout">退出</button>
          </div>
        </header>
        <nav class="nav-tabs">
          <button :class="{ active: tab === 'bench' }" @click="setTab('bench')">纱批工作台</button>
          <button :class="{ active: tab === 'vat' }" @click="setTab('vat')">染缸</button>
          <button :class="{ active: tab === 'out' }" @click="setTab('out')">出库</button>
          <button :class="{ active: tab === 'shift' }" @click="setTab('shift')">班次</button>
        </nav>
        <main class="page-body">
          <MasterDetailBench v-show="tab === 'bench'" />
          <VatDeck v-if="tab === 'vat'" />
          <OutboundDesk v-if="tab === 'out'" />
          <ShiftDigest v-if="tab === 'shift'" />
        </main>
      </div>
    `,
  }).mount("#app");
})();