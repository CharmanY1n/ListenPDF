import { invoke } from '@tauri-apps/api/core';

export type Settings = {
  provider: 'edge' | 'kokoro';
  voice: string;
  speed: number;
  playback_rate: number;
  mode: 'academic' | 'original';
  parser: 'pymupdf' | 'mineru' | 'auto';
  mineru: string;
  theme: 'light' | 'dark' | 'system';
};

export const defaultSettings: Settings = {
  provider: 'edge', voice: 'en-US-GuyNeural', speed: 85, playback_rate: 1,
  mode: 'academic', parser: 'pymupdf', mineru: '', theme: 'system',
};

export const voices = {
  edge: [['en-US-GuyNeural', 'Guy · Male'], ['en-US-JennyNeural', 'Jenny · Female']],
  kokoro: [['am_michael', 'Michael · Male'], ['af_heart', 'Heart · Female']],
};

export type LibraryItem = { id: string; name: string; last_segment: number };

export type Span = { page: number; paragraph_id: number; bbox: [number, number, number, number] };
export type Chunk = { chunk_id: string; original_text: string; speech_text: string; source_spans: Span[] };
export type Document = {
  id: string; profile: string; path: string; name: string; parser: string; pages: number;
  warnings: string[]; chunks: Chunk[]; progress: { position: number; seconds: number };
};

export type ChunkState = {
  index: number;
  status: 'PENDING' | 'GENERATING' | 'READY' | 'FAILED' | 'CANCELLED';
  path: string | null;
  error: string | null;
};

export type Session = { token: string; states: ChunkState[]; active: boolean; revision: number };
export type Operation<T> = {
  status: 'running' | 'done' | 'error' | 'cancelled';
  result?: T; error?: string; done?: number; total?: number;
  name?: string; bytes?: number; total_bytes?: number;
};

export const call = <T>(action: string, args: object = {}) =>
  invoke<T>('library', { action, args });

export async function waitForOperation<T>(token: string, update?: (state: Operation<T>) => void) {
  for (;;) {
    const state = await call<Operation<T>>('operation', { token });
    update?.(state);
    if (state.status === 'done') return state.result;
    if (state.status === 'cancelled') return;
    if (state.status === 'error') throw new Error(state.error);
    await new Promise(resolve => setTimeout(resolve, 300));
  }
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}

export function fileSize(bytes: number) {
  return bytes < 1024 * 1024 ? Math.ceil(bytes / 1024) + ' KB' : (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}
