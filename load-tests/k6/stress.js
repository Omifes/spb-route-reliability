import http from 'k6/http';
import encoding from 'k6/encoding';
import { sleep } from 'k6';
import { Trend, Counter } from 'k6/metrics';

// Стресс-профиль: постоянное число VU из ENV.VUS, длительность из ENV.DURATION.
// MIX как в load.js; ONLY=updates|list|status|reliability — точечная нагрузка.
// WRITES — число VU на запись (по умолчанию 0).

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080';
const USER_COUNT = Number(__ENV.USERS || 50);
const PASSWORD = __ENV.PASS || 'secret';
const VUS = Number(__ENV.VUS || 100);
const DURATION = __ENV.DURATION || '45s';
const WRITE_VUS = Number(__ENV.WRITES || 0);
const RAMP = Number(__ENV.RAMP || 0);
const ONLY = __ENV.ONLY || '';

const ENDPOINTS = ['status', 'reliability', 'list', 'updates', 'create', 'delete'];

const trends = {};
const totals = {};
const errors = {};

for (const ep of ENDPOINTS) {
  trends[ep] = new Trend(`ep_${ep}`, true);
  totals[ep] = new Counter(`ep_${ep}_requests`);
  errors[ep] = new Counter(`ep_${ep}_errors`);
}

const resp2xx = new Counter('resp_2xx');
const resp4xx = new Counter('resp_4xx');
const resp5xx = new Counter('resp_5xx');
const resp0 = new Counter('resp_0');

const thresholds = {
  http_req_duration: ['p(99)<60000'],
  resp_5xx: ['count<1e12'],
};
for (const ep of ENDPOINTS) {
  thresholds[`ep_${ep}`] = ['p(99)<60000'];
}

const scenarios = {};

if (RAMP > 0) {
  scenarios.reads = {
    executor: 'ramping-vus',
    exec: 'reads',
    startVUs: 0,
    stages: [
      { duration: `${RAMP}s`, target: VUS },
      { duration: DURATION, target: VUS },
      { duration: '5s', target: 0 },
    ],
    gracefulRampDown: '5s',
  };

  if (WRITE_VUS > 0) {
    scenarios.writes = {
      executor: 'ramping-vus',
      exec: 'writes',
      startVUs: 0,
      startTime: `${RAMP}s`,
      stages: [
        { duration: `${RAMP}s`, target: WRITE_VUS },
        { duration: DURATION, target: WRITE_VUS },
        { duration: '5s', target: 0 },
      ],
      gracefulRampDown: '5s',
    };
  }
} else {
  scenarios.reads = {
    executor: 'constant-vus',
    exec: 'reads',
    vus: VUS,
    duration: DURATION,
    gracefulStop: '10s',
  };

  if (WRITE_VUS > 0) {
    scenarios.writes = {
      executor: 'constant-vus',
      exec: 'writes',
      vus: WRITE_VUS,
      duration: DURATION,
      startTime: '5s',
      gracefulStop: '10s',
    };
  }
}

export const options = { scenarios, thresholds };

function headersFor(userNumber) {
  const email = `load${userNumber}@spb.local`;
  return { Authorization: 'Basic ' + encoding.b64encode(`${email}:${PASSWORD}`) };
}

function currentUser() {
  return ((__VU - 1) % USER_COUNT) + 1;
}

export function setup() {
  const trips = {};
  for (let i = 1; i <= USER_COUNT; i++) {
    const res = http.get(`${BASE_URL}/api/trips`, { headers: headersFor(i) });
    trips[i] = res.status === 200 ? (res.json('trips') || []).map((trip) => trip.id) : [];
  }
  return { trips };
}

function track(endpoint, res, okStatuses) {
  trends[endpoint].add(res.timings.duration);
  totals[endpoint].add(1);
  if (!okStatuses.includes(res.status)) {
    errors[endpoint].add(1);
  }

  if (res.status >= 500) {
    resp5xx.add(1);
  } else if (res.status >= 400) {
    resp4xx.add(1);
  } else if (res.status === 0) {
    resp0.add(1);
  } else {
    resp2xx.add(1);
  }
  return res;
}

function pickTrip(trips) {
  if (!trips || trips.length === 0) {
    return null;
  }
  return trips[Math.floor(Math.random() * trips.length)];
}

export function reads(data) {
  const user = currentUser();
  const headers = headersFor(user);
  const trips = (data && data.trips && data.trips[user]) || [];

  if (ONLY === 'updates') {
    track('updates', http.get(`${BASE_URL}/api/transport/updates?limit=50`, {
      headers,
      tags: { endpoint: 'updates' },
    }), [200]);
  } else if (ONLY === 'list') {
    track('list', http.get(`${BASE_URL}/api/trips`, {
      headers,
      tags: { endpoint: 'list' },
    }), [200]);
  } else if (ONLY === 'status' && trips.length > 0) {
    const id = pickTrip(trips);
    track('status', http.get(`${BASE_URL}/api/trips/${id}/status`, {
      headers,
      tags: { endpoint: 'status' },
    }), [200]);
  } else if (ONLY === 'reliability' && trips.length > 0) {
    const id = pickTrip(trips);
    track('reliability', http.get(`${BASE_URL}/api/trips/${id}/reliability?periodDays=30`, {
      headers,
      tags: { endpoint: 'reliability' },
    }), [200]);
  } else {
    // Смешанный профиль как в load.js:
    // 40% статус, 30% надёжность, 20% список, 10% обновления.
    const roll = Math.random();
    if (roll < 0.4 && trips.length > 0) {
      const id = pickTrip(trips);
      track('status', http.get(`${BASE_URL}/api/trips/${id}/status`, {
        headers,
        tags: { endpoint: 'status' },
      }), [200]);
    } else if (roll < 0.7 && trips.length > 0) {
      const id = pickTrip(trips);
      track('reliability', http.get(`${BASE_URL}/api/trips/${id}/reliability?periodDays=30`, {
        headers,
        tags: { endpoint: 'reliability' },
      }), [200]);
    } else if (roll < 0.9) {
      track('list', http.get(`${BASE_URL}/api/trips`, {
        headers,
        tags: { endpoint: 'list' },
      }), [200]);
    } else {
      track('updates', http.get(`${BASE_URL}/api/transport/updates?limit=50`, {
        headers,
        tags: { endpoint: 'updates' },
      }), [200]);
    }
  }

  sleep(0.5 + Math.random() * 1.5);
}

export function writes() {
  const headers = {
    ...headersFor(currentUser()),
    'Content-Type': 'application/json',
  };

  const payload = JSON.stringify({
    name: `Нагрузочная ${Date.now()}`,
    routeId: '321',
    fromStopId: 'S-321-1',
    toStopId: 'S-321-10',
    requiredArrivalTime: '08:40',
  });

  const created = track('create', http.post(`${BASE_URL}/api/trips`, payload, {
    headers,
    tags: { endpoint: 'create' },
  }), [201]);

  if (created.status === 201) {
    const id = created.json('id');
    track('delete', http.del(`${BASE_URL}/api/trips/${id}`, null, {
      headers,
      tags: { endpoint: 'delete' },
    }), [204]);
  }

  sleep(1 + Math.random() * 2);
}
