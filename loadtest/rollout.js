// Trafic constant sur deal-service pendant une mise à jour progressive : chaque requête lit la liste
// des affaires, puis le détail de l'une d'elles. Une requête en échec pendant le changement de version
// apparaîtrait dans http_req_failed.
import http from 'k6/http';
import { check } from 'k6';

const BASE = __ENV.BASE_URL || 'http://localhost:8088/api';

export const options = {
  scenarios: {
    constant: {
      executor: 'constant-arrival-rate',
      rate: 20, timeUnit: '1s', duration: __ENV.DURATION || '280s',
      preAllocatedVUs: 20, maxVUs: 60,
    },
  },
  thresholds: { http_req_failed: ['rate<0.01'] },
};

export function setup() {
  const res = http.post(`${BASE}/auth/login`,
    JSON.stringify({ username: __ENV.CRM_USER, password: __ENV.CRM_PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } });
  const token = res.json('accessToken');
  const deals = http.get(`${BASE}/deals`, { headers: { Authorization: `Bearer ${token}` } }).json();
  return { token, ids: deals.map((d) => d.id) };
}

export default function (data) {
  const h = { headers: { Authorization: `Bearer ${data.token}` } };
  const id = data.ids[Math.floor(Math.random() * data.ids.length)];
  const res = http.get(`${BASE}/deals/${id}`, h);
  check(res, { 'statut 200': (r) => r.status === 200 });
}
