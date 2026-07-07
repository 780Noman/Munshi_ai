// k6 load test (docs/OPS.md): 50 concurrent conversations against the webhook.
// Run with ECHO_MODE=true on the api so no LLM/Meta calls happen — this tests
// infra (signature, dedupe, tenant routing, DB writes) only.
//   k6 run scripts/k6_conversations.js
import http from 'k6/http';
import crypto from 'k6/crypto';
import { check, sleep } from 'k6';

const API = __ENV.MUNSHI_API || 'http://localhost:8000';
const SECRET = __ENV.META_APP_SECRET || 'test-secret';

export const options = {
  vus: 50,
  duration: '2m',
  thresholds: { http_req_duration: ['p(95)<4000'] },
};

export default function () {
  const phone = `92300${String(1000000 + (__VU % 900000)).padStart(7, '0')}`;
  const payload = JSON.stringify({
    object: 'whatsapp_business_account',
    entry: [{
      id: 'WABA_ID',
      changes: [{
        field: 'messages',
        value: {
          messaging_product: 'whatsapp',
          metadata: { phone_number_id: '111111111111111' },
          contacts: [{ profile: { name: 'k6' }, wa_id: phone }],
          messages: [{
            from: phone,
            id: `wamid.K6${__VU}.${__ITER}.${Date.now()}`,
            timestamp: String(Math.floor(Date.now() / 1000)),
            type: 'text',
            text: { body: 'kal 3 bajay haircut?' },
          }],
        },
      }],
    }],
  });
  const sig = 'sha256=' + crypto.hmac('sha256', SECRET, payload, 'hex');
  const res = http.post(`${API}/webhooks/whatsapp`, payload, {
    headers: { 'Content-Type': 'application/json', 'X-Hub-Signature-256': sig },
  });
  check(res, { 'status 200': (r) => r.status === 200 });
  sleep(1);
}
