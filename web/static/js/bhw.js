/* BHW dashboard logic. Pages: login, dashboard, search, citizen-view,
   audit-trail, reports. */
(function () {
  'use strict';
  const HK = window.HK;

  function el(id) { return document.getElementById(id); }
  function spinner(on) { const s = el('loading'); if (s) s.classList.toggle('hidden', !on); }

  function demoQS() { return HK.demo ? '?demo=1&token=' + HK.TOKEN : ''; }

  function demoBanner() {
    if (!HK.demo) return;
    const b = document.createElement('div');
    b.className = 'demo-note';
    b.textContent = 'Demo mode — sample data, no backend needed.';
    document.body.appendChild(b);
  }

  const PAGES = {

    login: function () {
      el('loginForm').addEventListener('submit', function (ev) {
        ev.preventDefault();
        el('err').textContent = '';
        const u = el('username').value.trim(), p = el('password').value;
        if (!u || !p) { el('err').textContent = 'Please enter your username and password.'; return; }
        HK.api('/api/login', { json: { username: u, password: p } }).then(function (d) {
          if (!d.token) { el('err').textContent = d.error || 'Invalid username or password.'; return; }
          if (d.role !== 'bhw' && d.role !== 'admin') {
            el('err').textContent = 'Access denied. This area is for Barangay Health Workers only.';
            return;
          }
          if (HK.demo) localStorage.setItem('hk_demo', '1');
          localStorage.setItem(HK.TOKEN_KEY, d.token);
          location.replace(HK.demo ? '/bhw/dashboard.html?demo=1&token=' + d.token : '/bhw/dashboard.html');
        });
      });
    },

    dashboard: function (me) {
      el('who').textContent = me.full_name;
      demoBanner();
      const chips = document.querySelectorAll('.range-chip');
      chips.forEach(function (c) {
        c.onclick = function () {
          chips.forEach(function (x) { x.classList.remove('active'); });
          c.classList.add('active');
          load(c.dataset.days);
        };
      });
      function load(days) {
        spinner(true);
        HK.api('/api/bhw/dashboard?days=' + days).then(function (d) {
          spinner(false);
          const t = d.totals;
          el('gTotal').textContent = t.measurements;
          el('gUsers').textContent = t.users;
          el('gConsent').textContent = t.consent_grants;
          el('gGuest').textContent = t.guest_measurements;
          el('gAlerts').textContent = t.alerts;

          const D = d.distributions;
          HKcharts.dist(el('cBmi'), 'bar', Object.keys(D.bmi), Object.values(D.bmi),
            [HKcharts.palette('neutral'), HKcharts.palette('normal'), HKcharts.palette('warn'), HKcharts.palette('bad')]);
          HKcharts.dist(el('cBp'), 'bar', Object.keys(D.bp), Object.values(D.bp),
            [HKcharts.palette('normal'), HKcharts.palette('warn'), HKcharts.palette('warn'), HKcharts.palette('bad'), HKcharts.palette('bad')]);
          HKcharts.trend(el('cFever'), d.fever_trend);
          HKcharts.dist(el('cSpo2'), 'bar', Object.keys(D.spo2), Object.values(D.spo2),
            [HKcharts.palette('normal'), HKcharts.palette('warn'), HKcharts.palette('bad')]);
          const list = d.top_concerns.length
            ? d.top_concerns.map(function (c) {
              return '<li><span>' + HK.esc(c[0]) + '</span><b>' + c[1] + '</b></li>';
            }).join('')
            : '<li>No flagged readings in this period.</li>';
          el('concerns').innerHTML = '<ul>' + list + '</ul>' +
            '<p class="note">Guests appear as "Guest (Anonymous)" in these totals and are never searchable.</p>';
        });
      }
      load(30);
    },

    search: function (me) {
      el('who').textContent = me.full_name;
      demoBanner();
      let debounce;
      function run() {
        const q = el('q').value.trim();
        spinner(true);
        HK.api('/api/bhw/citizens?search=' + encodeURIComponent(q)).then(function (d) {
          spinner(false);
          const rows = d.citizens || [];
          el('tbody').innerHTML = rows.length ? rows.map(function (c) {
            const btn = c.consent
              ? '<a class="btn green" href="/bhw/citizen-view.html?id=' + c.id + demoQS() + '">View Records</a>'
              : '<span class="badge none">🔒 Consent Required</span>';
            return '<tr><td>' + HK.esc(c.full_name) + '</td><td>' + HK.age(c.birthdate) +
              '</td><td>' + HK.esc(c.gender) + '</td><td>' + HK.fmt(c.last_measurement) +
              '</td><td>' + (c.consent ? HK.badge('Normal').replace('Normal', 'Allowed') :
                HK.badge('Withheld').replace('Withheld', 'Not allowed')) + '</td><td>' + btn + '</td></tr>';
          }).join('') : '<tr><td colspan="6" class="empty">No citizens found. Try a different name.</td></tr>';
        });
      }
      el('q').addEventListener('input', function () { clearTimeout(debounce); debounce = setTimeout(run, 250); });
      run();
    },

    citizenView: function (me) {
      el('who').textContent = me.full_name;
      demoBanner();
      const id = new URLSearchParams(location.search).get('id');
      if (!id || Number(id) !== Number(id)) { location.replace('/bhw/search.html' + demoQS()); return; }
      spinner(true);
      // This request (fetching the health logs) writes the audit-trail entry.
      HK.api('/api/bhw/citizen/' + encodeURIComponent(id) + '/health-logs').then(function (d) {
        spinner(false);
        if (d.error) {
          el('mainx').innerHTML = '<div class="denied"><h2>' + HK.esc(d.error) + '</h2>' +
            '<p>This citizen has not authorized access to their health records. They must grant consent via the kiosk or Citizen Portal.</p>' +
            '<p><a class="btn" href="/bhw/search.html' + demoQS() + '">Back to search</a></p></div>';
          return;
        }
        const c = d.citizen;
        el('cName').textContent = 'Viewing: ' + c.full_name;
        el('pName').textContent = c.full_name;
        el('pAge').textContent = HK.age(c.birthdate) + ' years';
        el('pGender').textContent = c.gender || '-';
        el('pConsent').innerHTML = c.consent && c.consent.timestamp
          ? '✅ Allowed since ' + HK.fmt(c.consent.timestamp) : '✅ Allowed';

        const logs = d.logs || [];
        renderSummary(logs);
        renderTable(logs);
        renderCharts(logs);
        loadNotes(id);
        el('referBtn').onclick = function () {
          busy(el('referBtn'), true);
          HK.api('/api/bhw/citizen/' + id + '/refer', { method: 'POST', json: { note: el('referNote').value.trim() } })
            .then(function (r) {
              busy(el('referBtn'), false);
              if (r.error) { HK.toast(r.error, true); return; }
              HK.toast('Referral logged in the audit trail.');
              loadNotes(id);
            });
        };
        el('noteBtn').onclick = function () {
          if (!el('noteBox').value.trim()) { el('err').textContent = 'Write something first.'; return; }
          busy(el('noteBtn'), true);
          HK.api('/api/bhw/citizen/' + id + '/notes', { method: 'POST', json: { note: el('noteBox').value.trim() } })
            .then(function (r) {
              busy(el('noteBtn'), false);
              el('noteBox').value = '';
              el('err').textContent = '';
              loadNotes(id);
            });
        };
      });
      function busy(b, on) { b.disabled = on; b.style.opacity = on ? .6 : ''; }

      function renderSummary(logs) {
        const l = logs[0];
        if (!l) return;
        el('summary').innerHTML = '<table><thead><tr><th>Vital</th><th>Latest</th><th>Status</th></tr></thead><tbody>' +
          '<tr><td>BMI</td><td>' + (l.bmi ?? '-') + '</td><td>' + (l.bmi < 18.5 ? HK.badge('Underweight') :
            l.bmi < 25 ? HK.badge('Normal') : l.bmi < 30 ? HK.badge('Overweight') : HK.badge('Obese')) + '</td></tr>' +
          '<tr><td>Temperature</td><td>' + (l.temperature ?? '-') + ' °C</td><td>' +
            (l.temperature >= 37.9 ? HK.badge('Fever') : HK.badge('Normal')) + '</td></tr>' +
          '<tr><td>Blood pressure</td><td>' + (l.systolic_bp ?? '-') + ' / ' + (l.diastolic_bp ?? '-') + '</td><td>' + bpBadge(l) + '</td></tr>' +
          '<tr><td>Pulse</td><td>' + (l.pulse_rate ?? '-') + ' bpm</td><td>' +
            (!l.pulse_rate ? '' : l.pulse_rate > 100 ? HK.badge('High') : l.pulse_rate < 60 ? HK.badge('Low') : HK.badge('Normal')) + '</td></tr>' +
          '<tr><td>SpO₂</td><td>' + (l.spo2 ?? '-') + ' %</td><td>' + spo2Badge(l) + '</td></tr>' +
          '</tbody></table>';
      }

      function bpBadge(l) {
        if (l.systolic_bp >= 180 || l.diastolic_bp >= 120) return HK.badge('Crisis');
        if (l.systolic_bp >= 140 || l.diastolic_bp >= 90) return HK.badge('Stage 2');
        if (l.systolic_bp >= 130 || l.diastolic_bp >= 80) return HK.badge('Stage 2').replace('Stage 2', 'Stage 1');
        if (l.systolic_bp >= 120) return HK.badge('Elevated');
        return HK.badge('Normal');
      }
      function spo2Badge(l) {
        if (l.spo2 == null) return '';
        if (l.spo2 < 90) return HK.badge('Critical');
        if (l.spo2 < 95) return HK.badge('Low');
        return HK.badge('Normal');
      }

      function renderTable(logs) {
        el('tbody').innerHTML = logs.length ? logs.map(function (l) {
          return '<tr><td>' + HK.fmt(l.timestamp) + '</td><td>' + (l.weight ?? '-') + '</td><td>' +
            (l.height ?? '-') + '</td><td>' + (l.bmi ?? '-') + '</td><td>' + (l.temperature ?? '-') +
            '</td><td>' + (l.pulse_rate ?? '-') + '</td><td>' + (l.spo2 ?? '-') + '</td><td>' +
            (l.systolic_bp ? l.systolic_bp + '/' + l.diastolic_bp : '-') + '</td></tr>';
        }).join('') : '<tr><td colspan="8" class="empty">No measurements recorded.</td></tr>';
      }

      function renderCharts(logs) {
        const rev = logs.slice().reverse();
        HKcharts.line(el('cWeight'), 'Weight (kg)', rev.map(function (l) { return l.weight; }), rev.map(function (l) { return HK.day(l.timestamp); }), { legend: true });
        HKcharts.line(el('cBmi'), 'BMI', rev.map(function (l) { return l.bmi; }), rev.map(function (l) { return HK.day(l.timestamp); }), { legend: true });
        HKcharts.dualLine(el('cBp'), [
          { label: 'Systolic', data: rev.map(function (l) { return l.systolic_bp; }), borderColor: HKcharts.palette('systolic'), tension: .3, pointRadius: 2 },
          { label: 'Diastolic', data: rev.map(function (l) { return l.diastolic_bp; }), borderColor: HKcharts.palette('diastolic'), tension: .3, pointRadius: 2 },
        ], rev.map(function (l) { return HK.day(l.timestamp); }));
        HKcharts.line(el('cTemp'), 'Temperature (°C)', rev.map(function (l) { return l.temperature; }), rev.map(function (l) { return HK.day(l.timestamp); }), { legend: true, color: HKcharts.palette('temp') });
      }

      function loadNotes(id) {
        HK.api('/api/bhw/citizen/' + id + '/notes').then(function (d) {
          el('notes').innerHTML = (d.notes || []).map(function (n) {
            return '<li><b>' + HK.esc(n.bhw) + '</b> · ' + HK.fmt(n.timestamp) + '<br>' + HK.esc(n.note) + '</li>';
          }).join('') || '<li class="note">No notes yet.</li>';
        });
      }
    },

    auditTrail: function (me) {
      el('who').textContent = me.full_name;
      demoBanner();
      function run() {
        const from = el('from').value, to = el('to').value, bhw = el('bhw').value.trim();
        const qs = '?from=' + from + '&to=' + to + '&bhw=' + encodeURIComponent(bhw);
        spinner(true);
        HK.api('/api/bhw/audit-trail' + qs).then(function (d) {
          spinner(false);
          const rows = d.audit || [];
          el('tbody').innerHTML = rows.length ? rows.map(function (a) {
            return '<tr><td>' + HK.fmt(a.time) + '</td><td>' + HK.esc(a.bhw_name) + '</td><td>' +
              HK.esc(a.citizen_name) + '</td><td>' + HK.esc(a.action) + '</td><td>' + HK.esc(a.ip) + '</td></tr>';
          }).join('') : '<tr><td colspan="5" class="empty">No access logs recorded yet.</td></tr>';
        });
      }
      el('filterBtn').onclick = run;
      el('csvBtn').onclick = function () {
        const from = el('from').value, to = el('to').value, bhw = el('bhw').value.trim();
        HK.api('/api/bhw/reports?type=audit&from=' + from + '&to=' + to + '&bhw=' + encodeURIComponent(bhw), { raw: true })
          .then(function (r) { return r.text(); })
          .then(function (t) { HK.downloadCSV('audit_trail.csv', t); });
      };
      run();
    },

    reports: function (me) {
      el('who').textContent = me.full_name;
      demoBanner();

      function fetchCSV(type, from, to, file) {
        HK.api('/api/bhw/reports?type=' + type + '&from=' + from + '&to=' + to, { raw: true })
          .then(function (resp) { return resp.text(); })
          .then(function (text) { HK.downloadCSV(file, text); });
      }

      document.querySelectorAll('[data-report]').forEach(function (card) {
        const type = card.dataset.report;
        const btn = card.querySelector('button');
        const from = card.querySelector('.from').value;
        const to = card.querySelector('.to').value;
        btn.onclick = function () {
          if (!from || !to || to < from) { HK.toast('Choose a valid date range.', true); return; }
          fetchCSV(type, from, to, type + '_' + from + '_' + to + '.csv');
        };
        // Print-ready PDF view (browser Print > Save as PDF).
        const link = document.createElement('a');
        link.href = '/api/bhw/reports?type=' + type + '&from=' + from + '&to=' + to + '&format=print';
        link.className = 'page-btn';
        link.textContent = 'Print / PDF';
        link.onclick = function (ev) {
          ev.preventDefault();
          HK.api(link.href, { raw: true }).then(function (r) { return r.text(); }).then(function (html) {
            const w = window.open('', '_blank');
            w.document.write(html);
            w.document.close();
            setTimeout(function () { w.print(); }, 400);  // user saves as PDF
          });
        };
        card.appendChild(link);
      });
    },
  };

  document.addEventListener('DOMContentLoaded', function () {
    const page = document.body.dataset.page;
    const lo = el('logoutLink');
    if (lo) lo.addEventListener('click', function (ev) { ev.preventDefault(); HK.logout(); });
    if (!page) return;
    HK.requireLogin(['bhw', 'admin']).then(function (me) {
      if (!me) return;
      PAGES[page](me);
    });
  });
})();
