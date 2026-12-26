const assert = require('node:assert/strict');
const { test } = require('node:test');
const axios = require('axios');

test('Axios keeps slash-only base URLs on the current origin with absolute URLs disabled', () => {
  const origin = 'https://app.example.test/page';
  const paths = [
    'users', '/users', '//attacker.example.test/users',
    '\\\\attacker.example.test/users', '/\\attacker.example.test/users',
    '\t/attacker.example.test/users', '/\t/attacker.example.test/users',
    '\n//attacker.example.test/users', '\r\n/attacker.example.test/users',
  ];
  for (const baseURL of ['/', '//', '///']) {
    const client = axios.create({ baseURL, allowAbsoluteUrls: false });
    for (const url of paths) {
      const resolved = new URL(client.getUri({ url }), origin);
      assert.equal(resolved.origin, new URL(origin).origin, JSON.stringify({ baseURL, url }));
    }
  }
});

test('Axios preserves ordinary API paths, query parameters, and explicitly allowed absolute URLs', () => {
  const client = axios.create({ baseURL: 'https://api.example.test/v1/', allowAbsoluteUrls: false });
  assert.equal(client.getUri({ url: '/users', params: { limit: 2 } }), 'https://api.example.test/v1/users?limit=2');
  assert.equal(axios.getUri({ baseURL: '/', url: '/users' }), '/users');
  assert.equal(axios.getUri({ baseURL: '/api', url: '/users' }), '/api/users');
  assert.equal(axios.getUri({ baseURL: '/', url: 'https://other.example.test/users', allowAbsoluteUrls: true }), 'https://other.example.test/users');
});
