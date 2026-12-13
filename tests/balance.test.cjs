'use strict';

const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');

const sheet = runInNewContext(
  readFileSync(require.resolve('../ultra/web/balance.js'), 'utf8') + '\nweeklySheet'
);
const sample = {
  start: '2026-12-07T05:00:00+00:00', as_of: '2026-12-14T04:33:00+00:00',
  pending_decisions: 3, deliveries: 2, first_approval: {percent:50}, autonomy: {percent:null}
};

test('La hoja usa la fecha y hora de Bogotá y distingue porcentajes de cifras ausentes', () => {
  const svg = sheet(sample);
  assert.match(svg,/23:33/);
  assert.match(svg,/13 dic/);
  assert.match(svg,/Por decidir, 3. Entregas, 2. A la primera, 50 %. Autonomía, N\/D/);
});

test('Una semana sin entregas distingue cero de N/D', () => {
  const svg = sheet({...sample, deliveries:0, pending_decisions:null, first_approval:{percent:null}});
  assert.match(svg,/Por decidir, N\/D. Entregas, 0. A la primera, N\/D/);
});

test('El balance incluye solo las cifras públicas y ninguna URL externa', () => {
  const svg = sheet({...sample, key:'CONFIDENCIAL', title:'CONFIDENCIAL', pending_decisions:'<script>CONFIDENCIAL</script>'});
  assert.doesNotMatch(svg,/CONFIDENCIAL|<script|href=|https:\/\//);
  assert.ok(svg.endsWith('</svg>'));
});
