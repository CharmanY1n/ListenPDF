import type { Narration } from './library';

// Playback may move captions, but the PDF, bookmarks and audio cache use source
// indices. Build both directions once, including targets for skipped passages
// that the reader can still select in the PDF or the narration editor.
export function buildPlaybackNavigation(
  chunks: readonly Narration[],
  order?: readonly number[],
) {
  const previous = new Array<number>(chunks.length);
  const next = new Array<number>(chunks.length);
  let playable = 0;
  let before = -1;
  let after = -1;

  for (let rank = 0; rank < chunks.length; rank++) {
    const index = order?.[rank] ?? rank;
    previous[index] = before;
    if (!chunks[index].skipped) {
      before = index;
      playable++;
    }
  }
  for (let rank = chunks.length - 1; rank >= 0; rank--) {
    const index = order?.[rank] ?? rank;
    next[index] = after;
    if (!chunks[index].skipped) after = index;
  }
  return { previous, next, playable };
}
