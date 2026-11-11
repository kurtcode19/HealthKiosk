/* Offline demo dataset + fake API for ?demo=1 panels/demos (capstone).
   Shapes intentionally mirror the real Flask endpoints in web/app.py. */
(function () {
  'use strict';

  // ----- generator helpers -------------------------------------------------
  function ts(daysAgo, hour, min) {
    const d = new Date();
    d.setHours(hour || 9, min || 0, 0, 0);
    d.setDate(d.getDate() - daysAgo);
    return d.toISOString();
  }

  const rnd = function (lo, hi) { return lo + Math.random() * (hi - lo); };
  function bpFor(kind) {
    return { Normal: [114, 74], Elevated: [124, 76], 'Stage 1': [132, 84],
      'Stage 2': [148, 94], Crisis: [182, 118] }[kind];
  }

  function makeLogs(userId, n, profile) {
    const logs = [];
    for (let i = 0; i < n; i++) {
      const bmi = profile.bmi || rnd(18.5, 27.9);
      const bp = profile.bp || 'Normal';
      let temp = rnd(36.3, 37.0);
      let spo2 = Math.round(rnd(96, 99));
      if (profile.alerts && i % 3 === 1) temp = rnd(38.0, 39.1);      // fever spell
      if (profile.lowSpo2 && i % 4 === 1) spo2 = Math.round(rnd(88, 91));
      const s = bpFor(bp);
      logs.push({
        id: userId * 100 + i,
        timestamp: ts(i * 9, 9 + (i % 6)),
        weight: Math.round(50 + (bmi - 22) * 8 * 10) / 10,
        height: profile.height || 160,
        bmi: Math.round(bmi * 10) / 10,
        temperature: Math.round(temp * 10) / 10,
        pulse_rate: Math.round(rnd(62, 88)),
        spo2: spo2,
        systolic_bp: s[0], diastolic_bp: s[1],
        is_guest: 0,
      });
    }
    return logs;
  }

  // 5 sample citizens, one intentionally without consent
  const USERS = [
    { id: 11, full_name: 'Maria Santos', username: 'maria', birthdate: '1988-04-12',
      gender: 'female', role: 'citizen', created_at: ts(400), consent: true,
      logs: makeLogs(11, 14, { bmi: 27.5, bp: 'Elevated', height: 158 }) },
    { id: 12, full_name: 'Juan Dela Cruz', username: 'juan', birthdate: '1990-10-02',
      gender: 'male', role: 'citizen', created_at: ts(380), consent: true,
      logs: makeLogs(12, 8, { bmi: 23.0, height: 168 }) },
    { id: 13, full_name: 'Rosa Bautista', username: 'rosa', birthdate: '1972-01-15',
      gender: 'female', role: 'citizen', created_at: ts(700), consent: true,
      logs: makeLogs(13, 12, { bmi: 31.2, bp: 'Stage 2', lowSpo2: true, height: 152 }) },
    { id: 14, full_name: 'Pedro Reyes', username: 'pedro', birthdate: '2001-06-30',
      gender: 'male', role: 'citizen', created_at: ts(150), consent: true,
      logs: makeLogs(14, 6, { bmi: 17.9, height: 172 }) },
    { id: 15, full_name: 'Ana Torres', username: 'ana', birthdate: '1980-02-11',
      gender: 'female', role: 'citizen', created_at: ts(60), consent: false,
      logs: makeLogs(15, 4, { bmi: 24.6, height: 160 }) },  // consent NOT granted
  ];

  // anonymous guest readings (kiosk-side, uploadable via /api/kiosk/guest-data)
  const GUESTS = [];
  for (let i = 0; i < 24; i++) {
    const fever = i % 6 === 0;
    const s = bpFor(i % 7 === 0 ? 'Stage 1' : 'Normal');
    GUESTS.push({
      id: 900 + i, timestamp: ts(i + 1, 10 + (i % 8)),
      weight: Math.round(rnd(45, 85)), height: Math.round(rnd(150, 175)),
      bmi: Math.round(rnd(17.6, 32.4) * 10) / 10,
      temperature: Math.round((fever ? rnd(37.9, 39.0) : rnd(36.3, 37.1)) * 10) / 10,
      pulse_rate: Math.round(rnd(60, 95)), spo2: i % 9 === 0 ? 89 : Math.round(rnd(95, 99)),
      systolic_bp: s[0], diastolic_bp: s[1],
      is_guest: 1,
      age_group: ['18-30', '31-45', '46-60', '60+'][i % 4],
      gender: i % 2 ? 'male' : 'female',
    });
  }

  // 10 sample audit entries (join of AccessAudit + names, as the API returns)
  const AUDIT = [];
  const actions = ['view_health_data', 'add_note', 'refer_to_rhu', 'view_notes'];
  for (let i = 0; i < 10; i++) {
    AUDIT.push({
      time: ts(i, 8 + (i % 9)), bhw: 21, bhw_name: 'Maria BHW',
      citizen: USERS[i % 4].id, citizen_name: USERS[i % 4].full_name,
      action: actions[i % 4], ip: '192.168.1.' + (20 + i),
    });
  }

  const BHW = [
    { id: 21, full_name: 'Maria BHW', username: 'bhw1', role: 'bhw', password: 'bhw12345' },
    { id: 1, full_name: 'Barangay Admin', username: 'admin', role: 'admin', password: 'admin123' },
  ];

  // aggregate helpers (mirror web/app.py logic)
  function clsBMI(v) { return v < 18.5 ? 'Underweight' : v < 25 ? 'Normal' : v < 30 ? 'Overweight' : 'Obese'; }
  function clsBP(s, d) {
    if (s >= 180 || d >= 120) return 'Crisis';
    if (s >= 140 || d >= 90) return 'Stage 2';
    if (s >= 130 || d >= 80) return 'Stage 1';
    if (s >= 120) return 'Elevated';
    return 'Normal';
  }
  function clsSpo2(v) { return v < 90 ? 'Critical' : v < 95 ? 'Low' : 'Normal'; }
  function allLogs() { return USERS.reduce(function (a, u) { return a.concat(u.logs); }, []).concat(GUESTS); }

  function dashboard(days) {
    const cut = Date.now() - days * 86400000;
    const rows = allLogs().filter(function (l) { return new Date(l.timestamp) >= new Date(cut); });
    const dists = { bmi: {}, bp: {}, spo2: {} };
    const fever = {}; let alerts = 0;
    rows.forEach(function (l) {
      if (l.bmi != null) dists.bmi[clsBMI(l.bmi)] = (dists.bmi[clsBMI(l.bmi)] || 0) + 1;
      const b = clsBP(l.systolic_bp, l.diastolic_bp); dists.bp[b] = (dists.bp[b] || 0) + 1;
      const s = clsSpo2(l.spo2); dists.spo2[s] = (dists.spo2[s] || 0) + 1;
      if (l.temperature >= 37.9) { alerts++; const d = l.timestamp.slice(0, 10); fever[d] = (fever[d] || 0) + 1; }
      if ((l.systolic_bp >= 130 || l.diastolic_bp >= 80) || l.spo2 <= 90) alerts++;
    });
    const recent = allLogs().filter(function (l) { return new Date(l.timestamp) >= new Date(Date.now() - 30 * 86400000); });
    const concerns = [
      ['Stage 2 Hypertension', recent.filter(function (l) { return clsBP(l.systolic_bp, l.diastolic_bp) === 'Stage 2'; }).length],
      ['High Fever', recent.filter(function (l) { return l.temperature >= 37.9; }).length],
      ['Low SpO2', recent.filter(function (l) { return l.spo2 < 90; }).length],
      ['Obesity (BMI 30+)', recent.filter(function (l) { return clsBMI(l.bmi) === 'Obese'; }).length],
      ['Underweight', recent.filter(function (l) { return clsBMI(l.bmi) === 'Underweight'; }).length],
    ];
    return {
      totals: {
        measurements: allLogs().length, users: USERS.length,
        consent_grants: USERS.filter(function (u) { return u.consent; }).length,
        guest_measurements: GUESTS.length, alerts: alerts,
      },
      distributions: dists,
      fever_trend: Object.keys(fever).sort().map(function (d) { return [d, fever[d]]; }),
      top_concerns: concerns.filter(function (c) { return c[1] > 0; }),
    };
  }

  // ----- fake API ----------------------------------------------------------
  function ok(data) { return Promise.resolve(data); }
  function deny(msg, status) { return ok({ error: msg, status: status || 403 }); }

  window.DEMO_API = function (path, opts) {
    opts = opts || {};
    const token = HK.TOKEN || '';
    const me = HK.jwt(token);
    const user = USERS.find(function (u) { return u.username === me.sub; });
    const qs = path.split('?');
    const p = qs[0], args = new URLSearchParams(qs[1] || '');

    // auth
    if (p === '/api/login') {
      const body = opts.json || {};
      const bhw = BHW.find(function (b) { return b.username === body.username && b.password === body.password; });
      if (bhw) return ok({ token: 'demo:' + bhw.role + ':' + bhw.username, role: bhw.role, full_name: bhw.full_name });
      const c = USERS.find(function (u) { return u.username === body.username && body.password === 'citizen123'; });
      if (c) return ok({ token: 'demo:citizen:' + c.username, role: 'citizen', full_name: c.full_name });
      return ok({ error: 'invalid credentials', status: 401 });
    }
    if (p === '/api/me') {
      if (user) return ok({ id: user.id, username: user.username, full_name: user.full_name,
        birthdate: user.birthdate, gender: user.gender, role: 'citizen', created_at: user.created_at });
      const b = BHW.find(function (x) { return x.username === me.sub; });
      return b ? ok({ id: b.id, username: b.username, full_name: b.full_name, role: b.role, birthdate: '1990-01-01', created_at: ts(500) })
        : ok({ error: 'bad token', status: 401 });
    }
    if (p === '/api/logout') return ok({ ok: true });

    // citizen
    if (user && p === '/api/health-data') return ok({ logs: user.logs });
    if (user && p === '/api/consent' && opts.method === 'POST') {
      user.consent = !!(opts.json && opts.json.consent_granted);
      return ok({ consent_granted: user.consent });
    }
    if (user && p === '/api/consent') return ok({ consent_granted: user.consent });
    if (user && p === '/api/citizen/consent-history') return ok({ history: [
      { timestamp: ts(6), action: 'granted', ip_address: '192.168.1.44' },
      { timestamp: ts(31), action: 'revoked', ip_address: '192.168.1.44' },
      { timestamp: ts(40), action: 'granted', ip_address: '192.168.1.44' }] });
    if (user && p === '/api/citizen/profile' && opts.method === 'PUT') {
      user.full_name = (opts.json && opts.json.full_name) || user.full_name;
      return ok({ ok: true });
    }
    if (user && p === '/api/citizen/password' && opts.method === 'PUT') {
      return (opts.json && opts.json.current_password === 'citizen123'
        && (opts.json.new_password || '').length >= 8)
        ? ok({ ok: true }) : ok({ error: 'current password is incorrect', status: 403 });
    }

    const isBHW = (me.role === 'bhw' || me.role === 'admin');
    if (!isBHW) return deny('forbidden', 403);

    // bhw
    if (p === '/api/bhw/dashboard') {
      const d = args.get('days') === 'all' ? 100000 : Number(args.get('days') || 30);
      return ok(dashboard(d));
    }
    if (p === '/api/bhw/citizens') {
      const q = (args.get('search') || '').toLowerCase();
      return ok({ citizens: USERS.map(function (u) {
        if (q && u.full_name.toLowerCase().indexOf(q) < 0 && u.username.toLowerCase().indexOf(q) < 0) return null;
        const last = u.logs.length ? u.logs[0].timestamp : null;
        return { id: u.id, full_name: u.full_name, username: u.username, birthdate: u.birthdate,
          gender: u.gender, last_measurement: last, consent: u.consent };
      }).filter(Boolean) });
    }
    const m = p.match(/^\/api\/bhw\/citizen\/(\d+)\/health-logs$/);
    if (m) {
      const c = USERS.find(function (u) { return u.id === Number(m[1]); });
      if (!c) return deny('unknown citizen', 404);
      if (!c.consent) return deny('citizen has not granted consent', 403);
      AUDIT.unshift({ time: new Date().toISOString(), bhw: me.id || 21, bhw_name: 'you',
        citizen: c.id, citizen_name: c.full_name, action: 'view_health_data', ip: 'demo' });
      const ls = c.logs;
      return ok({ citizen: { id: c.id, full_name: c.full_name, username: c.username,
        birthdate: c.birthdate, gender: c.gender },
        consent: { granted: true, timestamp: ts(6) }, logs: ls });
    }
    const nm = p.match(/^\/api\/bhw\/citizen\/(\d+)\/notes$/);
    if (nm) {
      const c = USERS.find(function (u) { return u.id === Number(nm[1]); });
      if (!c.consent) return deny('citizen has not granted consent', 403);
      window.DEMO_NOTES = window.DEMO_NOTES || {};
      if (opts.method === 'POST' && opts.json && opts.json.note) {
        window.DEMO_NOTES[c.id] = (window.DEMO_NOTES[c.id] || []).concat([
          { note: opts.json.note, bhw: 'you', timestamp: new Date().toISOString() }]);
        globalAudit('add_note', c.id);
      }
      return ok({ notes: (window.DEMO_NOTES[c.id] || []).slice().reverse() });
    }
    const rf = p.match(/^\/api\/bhw\/citizen\/(\d+)\/refer$/);
    if (rf) { globalAudit('refer_to_rhu', Number(rf[1])); return ok({ ok: true }); }
    if (p === '/api/bhw/audit-trail') {
      return ok({ audit: AUDIT.map(function (a) {
        return Object.assign({}, a, { citizen_name: a.citizen_name || '?' });
      }) });
    }
    if (p === '/api/bhw/reports') {
      const type = args.get('type') || 'summary';
      const d = dashboard(args.get('from') ? 90 : 30);
      let rows;
      if (type === 'consent') rows = [['category', 'count'],
        ['citizens_with_consent', d.totals.consent_grants],
        ['citizens_without_consent', d.totals.users - d.totals.consent_grants]];
      else if (type === 'audit') rows = [['time', 'bhw', 'citizen_accessed', 'action', 'ip']]
        .concat(AUDIT.map(function (a) { return [a.time, a.bhw_name, a.citizen_name, a.action, a.ip]; }));
      else if (type === 'alerts') rows = [['time', 'who', 'alert_type', 'value']]
        .concat(allLogs().filter(function (l) { return l.temperature >= 37.9 || l.systolic_bp >= 130 || l.spo2 <= 90; })
          .map(function (l) {
            const u = USERS.find(function (x) { return x.logs.indexOf(l) >= 0; });
            const who = l.is_guest ? 'Guest (Anonymous)' : (u && u.consent ? u.full_name : 'Withheld (no consent)');
            const v = l.temperature >= 37.9 ? l.temperature : (l.systolic_bp >= 130 ? l.systolic_bp + '/' + l.diastolic_bp : l.spo2);
            const t = l.temperature >= 37.9 ? 'High fever' : (l.systolic_bp >= 130 ? 'Blood pressure' : 'Low SpO2');
            return [l.timestamp, who, t, v];
          }));
      else rows = [['metric', 'value'], ['period', 'demo'],
        ['total_measurements', d.totals.measurements],
        ['citizens_with_consent', d.totals.consent_grants],
        ['guest_measurements', d.totals.guest_measurements], ['alerts', d.totals.alerts]];
      const csv = rows.map(function (r) { return r.join(','); }).join('\n');
      return ok(csv);
    }
    return ok({ error: 'demo: unhandled ' + p, status: 404 });
  };

  function globalAudit(action, citizenId) {
    const c = USERS.find(function (u) { return u.id === citizenId; });
    AUDIT.unshift({ time: new Date().toISOString(), bhw: 21, bhw_name: 'you',
      citizen: citizenId, citizen_name: c ? c.full_name : '?', action: action, ip: 'demo' });
  }
})();
