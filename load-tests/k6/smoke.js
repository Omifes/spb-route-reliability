import http from 'k6/http';
import encoding from 'k6/encoding';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080';
const USER = __ENV.USER || 'load1@spb.local';
const PASS = __ENV.PASS || 'secret';

const AUTH = 'Basic ' + encoding.b64encode(`${USER}:${PASS}`);
const HEADERS = { Authorization: AUTH };

export const options = {
  vus: 1,
  iterations: 5,
  thresholds: {
    http_req_failed: ['rate==0'],
  },
};

export default function () {
  const health = http.get(`${BASE_URL}/actuator/health`);
  check(health, { 'health 200': (r) => r.status === 200 });

  const list = http.get(`${BASE_URL}/api/trips`, { headers: HEADERS });
  check(list, { 'trips 200': (r) => r.status === 200 });

  const trips = list.json('trips') || [];
  if (trips.length > 0) {
    const id = trips[0].id;

    const status = http.get(`${BASE_URL}/api/trips/${id}/status`, { headers: HEADERS });
    check(status, { 'status 200': (r) => r.status === 200 });

    const reliability = http.get(
      `${BASE_URL}/api/trips/${id}/reliability?periodDays=30`,
      { headers: HEADERS },
    );
    check(reliability, { 'reliability 200': (r) => r.status === 200 });
  }

  const updates = http.get(`${BASE_URL}/api/transport/updates?limit=50`, { headers: HEADERS });
  check(updates, { 'updates 200': (r) => r.status === 200 });

  sleep(1);
}