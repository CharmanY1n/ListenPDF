import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

// Use the script embedded in the exported HTML. Simulate losing a tab without
// a pause or pagehide event, including a caption played out of document order.
const player = readFileSync(0, 'utf8');
let saved;
const storage = {
  getItem() { return saved; },
  setItem(key, value) {
    assert.equal(key, 'listenpdf:paper');
    saved = value;
  }
};
function openPlayer(readyState = 1) {
  const audio = { readyState, dataset: { key: 'paper', resume: '1' }, currentTime: 0, duration: 32 };
  const rows = [0, 4, 2].map((index, i) => ({
    dataset: { index: String(index), time: String(i * 10) },
    setAttribute() { this.active = true; },
    removeAttribute() { this.active = false; },
    scrollIntoView() {}
  }));
  const picker = { querySelector: () => ({}) };
  const document = {
    hidden: true, addEventListener() {}, getElementById: () => ({}),
    querySelector: name => ({ audio, '#picker': picker })[name],
    querySelectorAll: () => rows
  };
  runInNewContext(player, { window: { addEventListener() {} }, navigator: {}, document, localStorage: storage });
  return { audio, rows };
}
const { audio, rows } = openPlayer();
assert.equal(audio.currentTime, 1);
audio.currentTime = 3;
audio.ontimeupdate();
assert.equal(saved, undefined);
audio.currentTime = 14.5;
audio.ontimeupdate();
assert.equal(rows[1].active, true);
assert.deepEqual(JSON.parse(saved), { version: 1, key: 'paper', index: 4, seconds: 4.5 });
openPlayer(0).audio.onpause();
assert.equal(openPlayer().audio.currentTime, 14.5);
audio.currentTime = 10;
audio.onpause();
assert.equal(openPlayer().audio.currentTime, 10);
saved = JSON.stringify({ version: 1, key: 'paper', index: 4, seconds: 16 });
assert.equal(openPlayer().audio.currentTime, 1);
