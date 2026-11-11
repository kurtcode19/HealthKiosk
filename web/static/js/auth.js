/* Shared auth + API helper for both portals (vanilla JS).
   Demo mode: add ?demo=1 to any URL (or to the login URL) to run the whole
   site from demo-data.js without a backend. */
(function () {
  'use strict';

  const HK = {
    // demo flag must survive reloads between pages
    demo: new URLSearchParams(location.search).has('demo') ||
      localStorage.getItem('hk_demo') === '1',
    TOKEN_KEY: location.pathname.indexOf('/bhw') === 0 ? 'hk_token_bhw' : 'hk_token',
    TOKEN: null,

    esc(s) {  // XSS guard: always escape before injecting into innerHTML
      return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
      });
    },

    /* Token decode used only for UI routing; the server revalidates everything. */
    jwt(token) {
      try {
        if (token.indexOf('demo:') === 0) {
          const p = token.split(':');
          return { role: p[1], sub: p[2], demo: true };
        }
        const b = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
        return JSON.parse(atob(b) || '{}');
      } catch (e) {
        return {};
      }
    },

    loginPath() {
      return this.TOKEN_KEY.indexOf('bhw') >= 0 ? '/bhw/login.html' : '/citizen/login.html';
    },

    sessionExpired() {
      localStorage.removeItem(this.TOKEN_KEY);
      this.TOKEN = null;
      try {
        sessionStorage.setItem('hk_msg', 'Session expired. Please log in again.');
      } catch (e) {}
      location.replace(this.loginPath());
    },

    /* Single fetch wrapper: demo short-circuit, JWT header, 401 -> login,
       network error toast, non-2xx -> {error}. Callers pass opts.json bodies. */
    async api(path, opts) {
      opts = opts || {};
      if (this.demo && window.DEMO_API) return window.DEMO_API(path, opts);
      const headers = Object.assign({}, opts.headers);
      if (this.TOKEN) headers.Authorization = 'Bearer ' + this.TOKEN;
      let body = opts.body;
      if (opts.json) {
        headers['Content-Type'] = 'application/json';
        body = JSON.stringify(opts.json);
      }
      let resp;
      try {
        resp = await fetch(path, {
          method: opts.method || (opts.json ? 'POST' : 'GET'),
          headers: headers, body: body,
        });
      } catch (e) {
        this.toast('Could not connect. Please check your internet and try again.', true);
        throw e;
      }
      if (resp.status === 401) {
        this.sessionExpired();
        throw new Error('unauthorized');
      }
      if (opts.raw) return resp;  // e.g. CSV blob downloads
      if (!resp.ok) {
        let data = {};
        try { data = await resp.json(); } catch (e) {}
        return { error: data.error || 'HTTP ' + resp.status, status: resp.status };
      }
      const ct = resp.headers.get('content-type') || '';
      return resp.text().then(function (t) {
        return ct.indexOf('json') >= 0 ? JSON.parse(t) : t;
      });
    },

    fmt(ts) {
      const d = ts ? new Date(ts) : null;
      if (!d || isNaN(d)) return '-';
      return d.toLocaleString(undefined, {
        year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
      });
    },

    day(ts) { return ts ? String(ts).slice(0, 10) : ''; },

    age(birthdate) {
      const b = new Date(birthdate);
      if (isNaN(b)) return '-';
      const y = Math.floor((Date.now() - b.getTime()) / 31557600000);
      return y >= 0 ? y : '-';
    },

    /* Vital-sign badge: colour AND icon+word, never colour alone (a11y). */
    badge(label) {
      if (label == null) return '';
      const bad = /Stage 2|Crisis|Critical|Fever|Obese|High/.test(label);
      const warn = /Stage 1|Elevated|Low|Underweight|Overweight|Withheld/.test(label);
      const cls = bad ? 'bad' : warn ? 'warn' : 'ok';
      const icon = cls === 'ok' ? '✅' : cls === 'warn' ? '⚠️' : '⛔';
      return '<span class="badge ' + cls + '">' + icon + ' ' + this.esc(label) + '</span>';
    },

    toast(msg, bad) {
      const t = document.createElement('div');
      t.className = 'toast' + (bad ? ' bad' : '');
      t.textContent = msg;
      document.body.appendChild(t);
      setTimeout(function () { t.remove(); }, 4200);
    },

    downloadCSV(filename, text) {
      const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
    },

    /* Page guard: redirects when logged out or wrong role. Returns /api/me. */
    async requireLogin(roles) {
      this.TOKEN = localStorage.getItem(this.TOKEN_KEY);
      if (this.demo && !this.TOKEN && location.search.indexOf('demo') >= 0) {
        // demo landing straight from a chart page link: give a default user
        this.TOKEN = 'demo:unused:x';
      }
      const sp = new URLSearchParams(location.search);
      if (this.demo && sp.has('token')) {
        this.TOKEN = sp.get('token');
        localStorage.setItem(this.TOKEN_KEY, this.TOKEN);
      }
      if (!this.TOKEN) { location.replace(this.loginPath()); return null; }
      const me = await this.api('/api/me').catch(function () { return null; });
      if (!me) { this.sessionExpired(); return null; }
      if (roles && roles.indexOf(me.role) === -1) {
        document.body.innerHTML = '<div class="denied"><h2>You don\'t have permission to access this page.</h2>' +
          '<p><a href="' + this.loginPath() + '">Log in</a> with the right account.</p></div>';
        return null;
      }
      return me;
    },

    async logout() {
      try { await fetch('/api/logout', { method: 'POST' }); } catch (e) {}
      localStorage.removeItem(this.TOKEN_KEY);
      localStorage.removeItem('hk_demo');
      this.TOKEN = null;
      location.replace(this.loginPath());
    },
  };

  window.HK = HK;
})();
