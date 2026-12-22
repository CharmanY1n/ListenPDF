import assert from 'node:assert/strict';
import test from 'node:test';
import { buildPlaybackNavigation } from '../src/playback.ts';

test('source order skips consecutive omissions, even when viewing an omitted paragraph', () => {
  const chunks = [{}, { skipped: true }, { skipped: true }, {}];
  const nav = buildPlaybackNavigation(chunks);
  assert.equal(nav.playable, 2);
  assert.deepEqual(nav.previous, [-1, 0, 0, 0]);
  assert.deepEqual(nav.next, [3, 3, 3, -1]);
});

test('caption order uses source indices for playback, bookmarks and edits', () => {
  const chunks = [{}, {}, {}, { skipped: true }, {}];
  const order = [0, 4, 3, 1, 2];
  const nav = buildPlaybackNavigation(chunks, order);
  assert.deepEqual(nav.previous, [-1, 4, 1, 4, 0]);
  assert.deepEqual(nav.next, [4, 2, -1, 1, 1]);
  assert.equal(nav.playable, 4);
  assert.deepEqual(order, [0, 4, 3, 1, 2]);
});

test('skipping the first citation updates the next target when its caption moves', () => {
  const chunks = [{}, {}, {}, {}];
  assert.equal(buildPlaybackNavigation(chunks, [0, 3, 1, 2]).next[0], 3);
  chunks[0].skipped = true;
  const edited = buildPlaybackNavigation(chunks, [0, 1, 3, 2]);
  assert.equal(edited.next[0], 1);
  assert.equal(edited.previous[1], -1);
  assert.equal(edited.next[1], 3);
});

test('empty, single and fully skipped documents have no adjacent targets', () => {
  for (const chunks of [[], [{}], [{ skipped: true }, { skipped: true }]]) {
    const nav = buildPlaybackNavigation(chunks);
    assert.deepEqual(nav.next, chunks.map(() => -1));
    assert.deepEqual(nav.previous, chunks.map(() => -1));
    assert.equal(nav.playable, chunks.length === 1 ? 1 : 0);
  }
});
