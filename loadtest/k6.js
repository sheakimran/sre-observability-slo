import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  scenarios: {
    steady: {
      executor: 'constant-vus',
      vus: 5,
      duration: '45s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500', 'p(99)<1000'],
    checks: ['rate>0.99'],
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://app:8000';

export default function () {
  const response = http.get(`${BASE_URL}/api/orders`);
  check(response, {
    'status is 200': (r) => r.status === 200,
    'order has id': (r) => Boolean(r.json('id')),
    'order is confirmed': (r) => r.json('status') === 'confirmed',
  });
  sleep(0.3);
}

export function handleSummary(data) {
  return {
    'stdout': JSON.stringify({
      metrics: {
        http_req_duration_p95: data.metrics.http_req_duration.values['p(95)'],
        http_req_failed_rate: data.metrics.http_req_failed.values.rate,
        checks_rate: data.metrics.checks.values.rate,
      },
    }, null, 2),
  };
}
