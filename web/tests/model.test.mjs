import test from 'node:test'
import assert from 'node:assert/strict'
import { replay, replayEvents, filterRows, histogram } from '../src/model.ts'
test('late scan and duplicate do not reverse delivery', () =>
  assert.deepEqual(replay(replayEvents), { status: 'delivered', scans: 2, duplicates: 1, late: 1 }))
test('conflicting identifier', () =>
  assert.throws(() => replay([replayEvents[0], { ...replayEvents[0], city: 'Уфа' }])))
const row = {
  id: 'DP-105356',
  origin: 'Москва',
  dest: 'Иркутск',
  kind: 'failed',
  state: 'open',
  priority: 'high',
  at: '2026-12-20T12:00:00+03:00',
}
test('queue, filter and search', () =>
  assert.deepEqual(
    filterRows([{ ...row, state: 'closed' }, row, { ...row, kind: null }], true, {
      q: 'ИРК',
      state: 'active',
    }),
    [row],
  ))
test('time intervals are right-inclusive', () =>
  assert.deepEqual(histogram([row, { ...row, at: '2026-12-19T12:00:00+03:00' }], 'at', 24, 2), [0, 1]))
