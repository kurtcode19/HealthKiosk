/* Citizen portal logic. Each page sets <body data-page="...">. */
(function () {
  'use strict';
  const HK = window.HK;

  function el(id) { return document.getElementById(id); }
  function spinner(on) { const s = el('loading'); if (s) s.classList.toggle('hidden', !on); }
  function busy(btn, on) { if (btn) { btn.disabled = on; btn.style.opacity = on ? .6 : ''; } }

  // classification mirrors the kiosk's health_classifier (visual only here)
  function vitals(l) {
    function one(cond, label, tone) { return { label: label, tone: tone, bad: cond }; }
    return [
      one(l.temperature >= 37.9, 'High temp', true),
      one(l.systolic_bp >= 140 || l.diastolic_bp >= 90, 'BP Stage 2', true),
      one(l.systolic_bp >= 130 || l.diastolic_bp >= 80, 'BP caution', false),
      one(l.spo2 != null && l.spo2 < 90, 'Low SpO₂', true),
      one(l.pulse_rate != null && (l.pulse_rate > 100 || l.pulse_rate < 60), 'Heart rate', false),
    ].filter(Boolean);
  }
  function readingBadge(l) {
    const v = vitals(l);
    if (v.some(function (x) { return x.bad; })) return HK.badge('Alert');
    if (v.length) return HK.badge('Caution');
    return HK.badge('Normal');
  }

  const PAGES = {

    // -------------------------------------------------------------- login
    login: function () {
      const form = el('loginForm');
      const btn = el('loginBtn');
      form.addEventListener('submit', function (ev) {
        ev.preventDefault();
        el('err').textContent = '';
        if (!el('username').value.trim() || !el('password').value) {
          el('err').textContent = 'Please enter your username and password.';
          return;
        }
        busy(btn, true);
        HK.api('/api/login', { json: { username: el('username').value.trim(), password: el('password').value } })
          .then(function (d) {
            busy(btn, false);
            if (!d.token) { el('err').textContent = d.error || 'Invalid username or password.'; return; }
            if (d.role !== 'citizen') { el('err').textContent = 'This account is for Barangay Health Workers. Please use the BHW dashboard.'; return; }
            if (HK.demo) localStorage.setItem('hk_demo', '1');
            localStorage.setItem(HK.TOKEN_KEY, d.token);
            location.replace(HK.demo ? '/citizen/dashboard.html?demo=1&token=' + d.token : '/citizen/dashboard.html');
          });
      });
    },

    // ---------------------------------------------------------- dashboard
    dashboard: function (me) {
      el('hello').textContent = 'Hello, ' + me.full_name.split(' ')[0] + '!';
      el('who').textContent = me.full_name;
      el('pName').textContent = me.full_name;
      el('pAge').textContent = HK.age(me.birthdate) + ' years';
      el('pGender').textContent = me.gender || '-';
      el('pSince').textContent = HK.fmt(me.created_at);
      HK.api('/api/health-data').then(function (d) {
        const logs = d.logs || [];
        spinner(false);
        if (!logs.length) {
          el('recent').innerHTML = '<div class="empty">You haven\'t taken any measurements yet. Visit the kiosk to get started!</div>';
          return;
        }
        const last5 = logs.slice(0, 5);
        el('recent').innerHTML = '<table><thead><tr><th>When</th><th>BMI</th><th>Temp</th><th>BP</th><th>SpO₂</th><th></th></tr></thead><tbody>' +
          last5.map(function (l) {
            return '<tr><td>' + HK.fmt(l.timestamp) + '</td><td>' + (l.bmi ?? '-') + '</td><td>' +
              (l.temperature ?? '-') + '°C</td><td>' + (l.systolic_bp ? l.systolic_bp + '/' + l.diastolic_bp : '-') +
              '</td><td>' + (l.spo2 ?? '-') + '</td><td>' + readingBadge(l) + '</td></tr>';
          }).join('') + '</tbody></table>';
        const count = last5.filter(function (l) { return readingBadge(l).indexOf('Alert') >= 0; }).length;
        el('summary').innerHTML = count
          ? '<p class="attention">You have ' + count + ' reading' + (count > 1 ? 's' : '') + ' that need attention.</p>' +
            '<p>Visit the barangay health center soon.</p>'
          : '<p class="good">✅ Your readings look good!</p><p>Keep it up. Check back after your next kiosk visit.</p>';
      });
    },

    // ------------------------------------------------------------ history
    history: function (me) {
      let logs = [];
      let filtered = [];
      let page = 1, perPage = 15, sortKey = 'timestamp', sortDir = -1;

      function badgeTone(l) { return readingBadge(l); }

      function apply() {
        const from = el('fromDate').value, to = el('toDate').value;
        filtered = logs.filter(function (l) {
          const day = HK.day(l.timestamp);
          return (!from || day >= from) && (!to || day <= to);
        }).sort(function (a, b) {
          const x = a[sortKey], y = b[sortKey];
          return (x == null ? -1 : y == null ? 1 : x === y ? 0 : x > y ? 1 : -1) * sortDir;
        });
        page = 1;
        render();
      }

      function render() {
        const pages = Math.max(1, Math.ceil(filtered.length / perPage));
        if (page > pages) page = pages;
        const rows = filtered.slice((page - 1) * perPage, page * perPage);
        if (!filtered.length) {
          el('tbody').innerHTML = '';
          el('empty').classList.remove('hidden');
          el('pager').textContent = '';
        } else {
          el('empty').classList.add('hidden');
          el('tbody').innerHTML = rows.map(function (l) {
            return '<tr><td>' + HK.fmt(l.timestamp) + '</td><td>' + (l.weight ?? '-') + '</td><td>' +
              (l.height ?? '-') + '</td><td>' + (l.bmi ?? '-') + '</td><td>' + (l.temperature ?? '-') +
              '</td><td>' + (l.pulse_rate ?? '-') + '</td><td>' + (l.spo2 ?? '-') + '</td><td>' +
              (l.systolic_bp ? l.systolic_bp + '/' + l.diastolic_bp : '-') + '</td><td>' + badgeTone(l) + '</td></tr>';
          }).join('');
          el('pager').innerHTML = '<button type="button" class="page-btn" id="prev">‹ Prev</button> Page ' +
            page + ' of ' + pages + ' <button type="button" class="page-btn" id="next">Next ›</button>';
          el('prev').onclick = function () { if (page > 1) { page--; render(); } };
          el('next').onclick = function () { if (page < pages) { page++; render(); } };
        }
        el('count').textContent = filtered.length + ' reading' + (filtered.length === 1 ? '' : 's');
      }

      el('filterBtn').onclick = apply;
      el('csvBtn').onclick = function () {
        const rows = [['DateTime', 'Weight kg', 'Height cm', 'BMI', 'Temperature C', 'Pulse bpm', 'SpO2 %', 'BP', 'Status']]
          .concat(filtered.map(function (l) {
            return [l.timestamp, l.weight, l.height, l.bmi, l.temperature, l.pulse_rate, l.spo2,
              l.systolic_bp ? l.systolic_bp + '/' + l.diastolic_bp : '', ''];
          }));
        HK.downloadCSV('my_health_history.csv', rows.map(function (r) { return r.join(','); }).join('\n'));
      };
      document.querySelectorAll('th[data-sort]').forEach(function (th) {
        th.addEventListener('click', function () {
          const k = th.dataset.sort;
          sortDir = sortKey === k ? -sortDir : -1;
          sortKey = k;
          document.querySelectorAll('th[data-sort]').forEach(function (t) { t.classList.remove('sorted'); });
          th.classList.add('sorted');
          filtered = filtered.sort(function (a, b) {
            const x = a[sortKey], y = b[sortKey];
            return (x == null ? -1 : y == null ? 1 : x === y ? 0 : x > y ? 1 : -1) * sortDir;
          });
          render();
        });
      });

      HK.api('/api/health-data').then(function (d) {
        logs = d.logs || [];
        el('who').textContent = me.full_name;
        spinner(false);
        if (!logs.length) {
          el('empty').classList.remove('hidden');
          return;
        }
        el('empty').classList.add('hidden');
        el('charts').classList.remove('hidden');
        apply();
        drawCharts(logs);
      });
    },

    // ------------------------------------------------------------ consent
    consent: function (me) {
      HK.api('/api/consent').then(function (d) {
        spinner(false);
        setToggle(!!d.consent_granted, true);
        loadHistory();
      });
      function setToggle(granted, silent) {
        el('toggle').checked = granted;
        el('state').innerHTML = granted
          ? '<span class="on">✅ Allowed</span> Barangay Health Workers can view your health records.'
          : '<span class="off">❌ Not Allowed</span> BHWs cannot view your health records.';
      }
      function loadHistory() {
        HK.api('/api/citizen/consent-history').then(function (d) {
          el('tbody').innerHTML = (d.history || []).map(function (r) {
            return '<tr><td>' + HK.fmt(r.timestamp) + '</td><td>' +
              (r.action === 'granted' ? 'Granted' : 'Revoked') + '</td><td>' + HK.esc(r.ip_address || '-') +
              '</td></tr>';
          }).join('') || '<tr><td colspan="3" class="empty">No consent changes recorded yet.</td></tr>';
        });
      }
      el('toggle').addEventListener('change', function () {
        const target = el('toggle').checked;
        el('toggle').checked = !target;  // don't flip until confirmed
        const del = el('confirm');
        del.classList.remove('hidden');
        el('confirmYes').onclick = function () {
          del.classList.add('hidden');
          busy(el('confirmYes'), true);
          HK.api('/api/consent', { method: 'POST', json: { consent_granted: target } }).then(function () {
            busy(el('confirmYes'), false);
            setToggle(target);
            loadHistory();
            HK.toast('Saved. Your consent change is recorded for your protection.');
          });
        };
        el('confirmNo').onclick = function () { del.classList.add('hidden'); };
      });
    },

    // ------------------------------------------------------------- profile
    profile: function (me) {
      el('who').textContent = me.full_name;
      el('fullname').value = me.full_name || '';
      el('username').value = me.username || '';
      el('birthdate').value = me.birthdate || '';
      el('gender').value = me.gender || 'other';
      spinner(false);

      el('profileForm').addEventListener('submit', function (ev) {
        ev.preventDefault();
        el('msg').textContent = '';
        if (!el('fullname').value.trim()) { el('msg').textContent = 'Full name is required.'; return; }
        busy(el('saveBtn'), true);
        HK.api('/api/citizen/profile', { method: 'PUT', json: {
          full_name: el('fullname').value.trim(),
          birthdate: el('birthdate').value,
          gender: el('gender').value,
        } }).then(function (r) {
          busy(el('saveBtn'), false);
          if (r.error) { el('msg').textContent = r.error; return; }
          HK.toast('Profile updated.');
        });
      });

      el('pwForm').addEventListener('submit', function (ev) {
        ev.preventDefault();
        el('pwMsg').textContent = '';
        const cur = el('curPw').value, nw = el('newPw').value, cf = el('conPw').value;
        if (nw.length < 8) { el('pwMsg').textContent = 'New password must be at least 8 characters.'; return; }
        if (nw !== cf) { el('pwMsg').textContent = 'Passwords do not match.'; return; }
        busy(el('pwBtn'), true);
        HK.api('/api/citizen/password', { method: 'PUT', json: {
          current_password: cur, new_password: nw } }).then(function (r) {
          busy(el('pwBtn'), false);
          if (r.error) { el('pwMsg').textContent = r.error; return; }
          HK.toast('Password changed.');
          el('curPw').value = el('newPw').value = el('conPw').value = '';
        });
      });
    },
  };

  // History page charts (weight, BMI, BP, temperature) + per-chart range pickers.
  function drawCharts(logs) {
    const RR = { '7': 7, '30': 30, '90': 90, 'all': 36500 };
    function windows(el) {
      return function () {
        const node = el.value == null ? 3650 : Number(RR[el.value] || 36500);
        const cut = Date.now() - node * 86400000;
        return logs.filter(function (l) { return new Date(l.timestamp) >= new Date(cut); })
          .slice().reverse();  // oldest first for trend lines
      };
    }
    function bind(sel, fn) { document.querySelectorAll(sel).forEach(function (s) { s.onchange = function () { fn(); }; }); }
    const las = windows(el('rWeight')), lbi = windows(el('rBmi')), lbp = windows(el('rBp')), lte = windows(el('rTemp'));
    function draw() {
      HKcharts.line(el('cWeight'), 'Weight (kg)', las().map(function (l) { return l.weight; }), las().map(function (l) { return HK.day(l.timestamp); }), { legend: true, beginAtZero: false });
      HKcharts.line(el('cBmi'), 'BMI', lbi().map(function (l) { return l.bmi; }), lbi().map(function (l) { return HK.day(l.timestamp); }), { legend: true });
      HKcharts.dualLine(el('cBp'), [
        { label: 'Systolic', data: lbp().map(function (l) { return l.systolic_bp; }), borderColor: HKcharts.palette('systolic'), tension: .3, pointRadius: 2 },
        { label: 'Diastolic', data: lbp().map(function (l) { return l.diastolic_bp; }), borderColor: HKcharts.palette('diastolic'), tension: .3, pointRadius: 2 },
      ], lbp().map(function (l) { return HK.day(l.timestamp); }));
      HKcharts.line(el('cTemp'), 'Temperature (°C)', lte().map(function (l) { return l.temperature; }), lte().map(function (l) { return HK.day(l.timestamp); }), { legend: true, color: HKcharts.palette('temp') });
    }
    bind('.range', draw);
    draw();
  }

  document.addEventListener('DOMContentLoaded', function () {
    const page = document.body.dataset.page;
    const lo = el('logoutLink');
    if (lo) lo.addEventListener('click', function (ev) { ev.preventDefault(); HK.logout(); });
    if (!page) return;
    let me = null;
    const require = page === 'login' ? Promise.resolve(null) : HK.requireLogin(['citizen']).then(function (m) { me = m; return m; });
    require.then(function (m) {
      if (!m) return;
      const who = el('who');
      if (who) who.textContent = me.full_name;
      PAGES[page](m);
    });
  });
})();
