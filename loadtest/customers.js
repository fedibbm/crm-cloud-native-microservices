// Charge sur la recherche de clients, à travers Istio puis la passerelle API.
// Débit imposé (requêtes/s) plutôt qu'un nombre d'utilisateurs : la courbe de charge est la même à chaque exécution.
import http from 'k6/http';
import { check } from 'k6';

const BASE = __ENV.BASE_URL || 'http://localhost:8088/api';

export const options = {
  scenarios: {
    montee: {
      executor: 'ramping-arrival-rate',
      startRate: 10, timeUnit: '1s', preAllocatedVUs: 60, maxVUs: 200,
      stages: [
        { target: 150, duration: '60s' },
        { target: 150, duration: '120s' },
        { target: 0, duration: '30s' },
      ],
    },
  },
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<500'] },
};

export function setup() {
  const res = http.post(`${BASE}/auth/login`,
    JSON.stringify({ username: __ENV.CRM_USER, password: __ENV.CRM_PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } });
  return { token: res.json('accessToken') };
}

const words = ['Sahel', 'Tunis', 'Sfax', 'Huilerie', 'Ben', 'Med', 'Sotu', 'Gharbi'];

export default function (data) {
  const q = words[Math.floor(Math.random() * words.length)];
  const res = http.get(`${BASE}/customers?q=${q}`, { headers: { Authorization: `Bearer ${data.token}` } });
  check(res, { 'statut 200': (r) => r.status === 200 });
}
