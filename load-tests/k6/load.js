import http from 'k6/http';
import encoding from 'k6/encoding';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080';
const USER_COUNT = Number(__ENV.USERS || 50);
const PASSWORD = __ENV.PASS || 'secret';
const SHORT = __ENV.SHORT === '1';

const fullScenarios = {
  reads: {
    executor: 'ramping-vus',
    exec: 'reads',
    startVUs: 0,
    stages: [
      { duration: '30s', target: 20 },
      { duration: '2m', target: 50 },
      { duration: '3m', target: 50 },
      { duration: '30s', target: 0 },
    ],
    gracefulRampDown: '10s',
  },
  writes: {
    executor: 'ramping-vus',
    exec: 'writes',
    startTime: '30s',
    startVUs: 0,
    stages: [
      { duration: '30s', target: 5 },
      { duration: '3m', target: 5 },
      { duration: '30s', target: 0 },
    ],
    gracefulRampDown: '10s',
  },
};

// SHORT=1 — быстрый прогон для проверки стенда.
const shortScenarios = {
  reads: { executor: 'constant-vus', exec: 'reads', vus: 5, duration: '20s' },
  writes: { executor: 'constant-vus', exec: 'writes', vus: 2, duration: '20s' },
};

// Сценарий чтения: 40% статус, 30% надёжность, 20% список, 10% обновления.
export const options = {
  scenarios: SHORT ? shortScenarios : fullScenarios,
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{scenario:reads}': ['p(95)<300', 'p(99)<800'],
    'http_req_duration{scenario:writes}': ['p(95)<500'],
  },
};

let tripIds = null;

function userNumber() {
  return ((__VU - 1) % USER_COUNT) + 1;
}

function authHeaders() {
  const user = `load${userNumber()}@spb.local`;
  return { Authorization: 'Basic ' + encoding.b64encode(`${user}:${PASSWORD}`) };
}

function loadTrips(headers) {
  const response = http.get(`${BASE_URL}/api/trips`, { headers });
  if (response.status !== 200) {
    return [];
  }
  return (response.json('trips') || []).map((trip) => trip.id);
}

export function reads() {
  const headers = authHeaders();
  if (tripIds === null) {
    tripIds = loadTrips(headers);
  }

  const roll = Math.random();
  if (roll < 0.4 && tripIds.length > 0) {
    const id = tripIds[Math.floor(Math.random() * tripIds.length)];
    const response = http.get(`${BASE_URL}/api/trips/${id}/status`, {
      headers,
      tags: { endpoint: 'status' },
    });
    check(response, { 'status 200': (r) => r.status === 200 });
  } else if (roll < 0.7 && tripIds.length > 0) {
    const id = tripIds[Math.floor(Math.random() * tripIds.length)];
    const response = http.get(`${BASE_URL}/api/trips/${id}/reliability?periodDays=30`, {
      headers,
      tags: { endpoint: 'reliability' },
    });
    check(response, { 'reliability 200': (r) => r.status === 200 });
  } else if (roll < 0.9) {
    const response = http.get(`${BASE_URL}/api/trips`, {
      headers,
      tags: { endpoint: 'list' },
    });
    check(response, { 'list 200': (r) => r.status === 200 });
  } else {
    const response = http.get(`${BASE_URL}/api/transport/updates?limit=50`, {
      headers,
      tags: { endpoint: 'updates' },
    });
    check(response, { 'updates 200': (r) => r.status === 200 });
  }

  sleep(0.5 + Math.random() * 1.5);
}

export function writes() {
  const headers = {
    ...authHeaders(),
    'Content-Type': 'application/json',
  };

  const payload = JSON.stringify({
    name: `Нагрузочная ${Date.now()}`,
    routeId: '321',
    fromStopId: 'S-321-1',
    toStopId: 'S-321-10',
    requiredArrivalTime: '08:40',
  });

  const created = http.post(`${BASE_URL}/api/trips`, payload, {
    headers,
    tags: { endpoint: 'create' },
  });
  check(created, { 'create 201': (r) => r.status === 201 });

  if (created.status === 201) {
    const id = created.json('id');
    const deleted = http.del(`${BASE_URL}/api/trips/${id}`, null, {
      headers,
      tags: { endpoint: 'delete' },
    });
    check(deleted, { 'delete 204': (r) => r.status === 204 });
  }

  sleep(1 + Math.random() * 2);
}