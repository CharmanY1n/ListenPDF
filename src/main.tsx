import { convertFileSrc, invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { open, save } from '@tauri-apps/plugin-dialog';
import { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ImportDialog } from './ImportDialog';
import { NarrationDialog } from './NarrationDialog';
import { ReadingSuggestion } from './ReadingSuggestion';
import { PdfViewer } from './PdfViewer';
import { SettingsPanel } from './SettingsPanel';
import { TermLookup } from './TermLookup';
import { VoiceSelect } from './VoiceSelect';
import { translator } from './i18n';
import { call, defaultSettings, message, voices, waitForOperation,
  type Caption, type Document, type ImportRequest, type LibraryItem, type Narration, type Operation, type Session, type Settings, type Span } from './library';
import './style.css';

type Snapshot = Omit<Session, 'token'>;
type PreviewRequest = { id?: string; key: 'voice' | number; resumeBody: boolean };
const NO_SPANS: never[] = [];

function clock(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds || 0));
  return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
}

function App() {
  const [documents, setDocuments] = useState<LibraryItem[]>([]);
  const [queue, setQueue] = useState<string[]>([]);
  const [later, setLater] = useState(false);
  const [sorting, setSorting] = useState(false);
  const visibleDocuments = useMemo(() => {
    const items = new Map(documents.map(item => [item.id, item]));
    return later ? queue.flatMap(id => items.get(id) ?? []) : documents;
  }, [documents, queue, later]);
  const [doc, setDoc] = useState<Document>();
  const [settings, setSettings] = useState(defaultSettings);
  const [showImport, setShowImport] = useState(false);
  const [zoteroImports, setZoteroImports] = useState<string[]>([]);
  const [showSettings, setShowSettings] = useState(false);
  const [modelReady, setModelReady] = useState(false);
  const [opening, setOpening] = useState(true);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState('');
  const [session, setSession] = useState<Session>();
  const [starting, setStarting] = useState(false);
  const [index, setIndex] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [duration, setDuration] = useState(0);
  const [play, setPlay] = useState(false);
  const [original, setOriginal] = useState(false);
  const [editing, setEditing] = useState(false);
  const resumeAfterEdit = useRef(false);
  const [exporting, setExporting] = useState(false);
  const exportDialog = useRef<HTMLDialogElement>(null);
  const [exportToken, setExportToken] = useState<string>();
  const [exportState, setExportState] = useState<Operation<string>>();
  const [exported, setExported] = useState('');
  const [caching, setCaching] = useState(false);
  const [cachedName, setCachedName] = useState('');
  const [changingVoice, setChangingVoice] = useState(false);
  const [previewing, setPreviewing] = useState<PreviewRequest['key']>();
  const [location, setLocation] = useState<Span[]>();
  const [jump, setJump] = useState(0);
  const audio = useRef<HTMLAudioElement>(null);
  const preparedAudio = useRef<HTMLAudioElement>();
  const previewAudio = useRef<HTMLAudioElement>();
  const previewRequest = useRef<PreviewRequest>();
  const token = useRef<string>();
  const latest = useRef<Session>();
  const startRequest = useRef<Promise<Snapshot>>();
  const wanted = useRef(false);
  const resume = useRef(0);
  const saveQueue = useRef(Promise.resolve());
  const lastSaved = useRef(0);
  const openingRef = useRef(false);
  const handlers = useRef({
    import: (_paths: string[]) => {},
    saveCurrent: async () => {},
    saveAndStop: async () => {},
  });

  const current = doc?.chunks[index];
  const state = session?.states[index];
  const audioPath = state?.status === 'READY' ? state.path : null;
  const audioUrl = audioPath ? convertFileSrc(audioPath) : undefined;
  const changes = useMemo(() => doc?.chunks.flatMap((chunk, position) =>
    chunk.skipped || chunk.override ? [position] : []) ?? [], [doc]);
  const playable = useMemo(() => doc?.chunks.filter(chunk => !chunk.skipped).length ?? 0, [doc]);
  const order = useMemo(() => settings.inline_captions ? doc?.citation_order : undefined, [doc, settings.inline_captions]);
  function adjacent(direction: 1 | -1) {
    let rank = (order ? order.indexOf(index) : index) + direction;
    while (doc && rank >= 0 && rank < doc.chunks.length) {
      const position = order ? order[rank] : rank;
      if (!doc.chunks[position].skipped) return position;
      rank += direction;
    }
    return -1;
  }
  const nextIndex = adjacent(1);
  const previousIndex = adjacent(-1);
  const nextState = session?.states[nextIndex];
  const nextAudioUrl = nextState?.status === 'READY' && nextState.path ? convertFileSrc(nextState.path) : undefined;
  const t = translator(settings.ui_language);
  const report = (reason: unknown) => setError(message(reason));

  function setPlaying(value: boolean) {
    wanted.current = value;
    setPlay(value);
    if (!value) audio.current?.pause();
  }

  function saveProgress(position = index, seconds?: number) {
    if (!doc?.chunks[position]) return Promise.resolve();
    const media = audio.current;
    const now = seconds ?? (media && media.readyState >= 1 ? media.currentTime : resume.current);
    const args = { doc: doc.id, profile: doc.profile, position, seconds: now };
    saveQueue.current = saveQueue.current.catch(() => {}).then(async () => {
      await call<void>('save', args);
      setDocuments(items => items.some(item => item.id === args.doc && item.last_segment !== position + 1)
        ? items.map(item => item.id === args.doc ? { ...item, last_segment: position + 1 } : item)
        : items);
    });
    return saveQueue.current;
  }

  async function stopAudio() {
    stopPreview();
    setPlaying(false);
    const previous = token.current;
    token.current = undefined;
    latest.current = undefined;
    setSession(undefined);
    setStarting(false);
    setDuration(0);
    if (previous) {
      await startRequest.current?.catch(() => {});
      await call('stop', { token: previous });
    }
  }

  function acceptSnapshot(currentToken: string, snapshot: Snapshot) {
    if (token.current !== currentToken) return;
    const previous = latest.current;
    if (previous?.token === currentToken && previous.revision >= snapshot.revision) return;
    const states = previous?.token === currentToken ? previous.states.slice() : [];
    for (const item of snapshot.states) states[item.index] = item;
    latest.current = { ...snapshot, token: currentToken, states };
    setSession(latest.current);
  }

  async function openDocument(args: { doc: string } | { source: string } | ImportRequest) {
    if (openingRef.current) return;
    openingRef.current = true;
    setOpening(true);
    setError('');
    const action = 'value' in args ? 'import_link' : 'key' in args ? 'import_zotero'
      : 'text' in args || 'url' in args ? 'import_text' : 'prepare';
    const fromDialog = action !== 'prepare';
    try {
      if (!fromDialog) await handlers.current.saveAndStop();
      const operation = await call<string>(action, args);
      const opened = await waitForOperation<Document | { source_url: string }>(operation);
      if (!opened) return;
      if ('source_url' in opened) return opened.source_url;
      const alreadyOpen = fromDialog && doc?.id === opened.id && doc.profile === opened.profile;
      if (!alreadyOpen) {
        if (fromDialog) await handlers.current.saveAndStop();
        setDoc(opened);
        setIndex(Math.min(opened.progress.position, Math.max(0, opened.chunks.length - 1)));
        resume.current = opened.progress.seconds;
        setElapsed(resume.current);
        setOriginal(false);
        setLocation(undefined);
      }
      setDocuments(await call<LibraryItem[]>('documents'));
      if (fromDialog) setShowImport(false);
    } catch (reason) {
      if (fromDialog) throw reason;
      report(reason);
    }
    finally { openingRef.current = false; setOpening(false); }
  }

  handlers.current.import = paths => {
    setDragging(false);
    if (editing || exportDialog.current?.open) return;
    const path = paths.find(candidate => candidate.toLowerCase().endsWith('.pdf'));
    if (path) {
      if (openingRef.current) return;
      setShowImport(false);
      void openDocument({ source: path });
    }
    else setError(t('Drop a PDF to add it to the library.'));
  };
  handlers.current.saveAndStop = async () => {
    await saveProgress();
    await stopAudio();
  };
  handlers.current.saveCurrent = () => saveProgress();

  useEffect(() => {
    let alive = true;
    const desktop = getCurrentWindow();
    const receiveZoteroImports = async () => {
      try {
        const paths = await invoke<string[]>('take_zotero_imports');
        if (alive && paths.length) setZoteroImports(previous => [...new Set([...previous, ...paths])]);
      } catch (reason) { if (alive) report(reason); }
    };
    const zotero = listen('zotero-import', () => void receiveZoteroImports());
    void zotero.then(receiveZoteroImports).catch(report);
    void call<{ documents: LibraryItem[]; queue: string[]; settings: Settings; model_ready: boolean }>('bootstrap').then(data => {
      if (!alive) return;
      setDocuments(data.documents);
      setQueue(data.queue);
      setSettings(data.settings);
      setModelReady(data.model_ready);
      if (data.documents[0]) void openDocument({ doc: data.documents[0].id });
      else setOpening(false);
    }).catch(reason => { if (alive) { report(reason); setOpening(false); } });
    const drag = desktop.onDragDropEvent(({ payload }) => {
      if (payload.type === 'enter') setDragging(true);
      if (payload.type === 'leave') setDragging(false);
      if (payload.type === 'drop') handlers.current.import(payload.paths);
    });
    const close = desktop.onCloseRequested(async event => {
      event.preventDefault();
      await handlers.current.saveCurrent().catch(reason => console.warn(message(reason)));
      await desktop.destroy();
    });
    void drag.catch(report);
    void close.catch(report);
    return () => {
      alive = false;
      void zotero.then(unlisten => unlisten()).catch(() => {});
      void drag.then(unlisten => unlisten()).catch(() => {});
      void close.then(unlisten => unlisten()).catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (opening || showImport || showSettings || editing || !zoteroImports.length) return;
    const [source, ...remaining] = zoteroImports;
    setZoteroImports(remaining);
    void openDocument({ source });
  }, [opening, showImport, showSettings, editing, zoteroImports]);

  useEffect(() => {
    document.documentElement.dataset.theme = settings.theme;
    document.documentElement.lang = settings.ui_language === 'zh' ? 'zh-CN' : 'en';
  }, [settings.theme, settings.ui_language]);

  const sessionToken = session?.token;
  const active = Boolean(session?.active);
  useEffect(() => {
    if (!sessionToken || !active) return;
    let disposed = false;
    let timeout: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const snapshot = await call<Snapshot | null>('states', { token: sessionToken, since: latest.current?.revision });
        if (disposed || token.current !== sessionToken) return;
        if (!snapshot) {
          await stopAudio();
          return;
        }
        acceptSnapshot(sessionToken!, snapshot);
        if (snapshot.active) timeout = setTimeout(poll, 300);
      } catch (reason) {
        if (!disposed) { report(reason); await stopAudio().catch(() => {}); }
      }
    }
    timeout = setTimeout(poll, 300);
    return () => { disposed = true; clearTimeout(timeout); };
  }, [sessionToken, active]);

  function preparePlayer(element: HTMLAudioElement) {
    if (element !== audio.current || element.readyState < 1) return;
    element.playbackRate = settings.playback_rate;
    if (preparedAudio.current !== element) {
      preparedAudio.current = element;
      setDuration(Number.isFinite(element.duration) ? element.duration : 0);
      const seekTo = Math.min(resume.current, Math.max(0, element.duration - .1));
      if (Number.isFinite(seekTo) && seekTo !== element.currentTime) element.currentTime = seekTo;
    }
    if (wanted.current && element.paused) {
      void element.play().catch(reason => {
        if (element === audio.current && wanted.current && reason.name !== 'AbortError') {
          setPlaying(false);
          report(reason);
        }
      });
    } else if (!wanted.current && !element.paused) element.pause();
  }

  useEffect(() => {
    if (audio.current && audioUrl) preparePlayer(audio.current);
  }, [audioUrl, play, settings.playback_rate, index]);

  async function choose() {
    try {
      const path = await open({ multiple: false, filters: [{ name: 'PDF', extensions: ['pdf'] }] });
      if (typeof path === 'string') {
        setShowImport(false);
        await openDocument({ source: path });
      }
    } catch (reason) { report(reason); }
  }

  async function playAudio() {
    if (!doc || !current || startRequest.current || changingVoice) return;
    if (wanted.current && state?.status !== 'FAILED') {
      setPlaying(false);
      void saveProgress().catch(report);
      return;
    }
    await startPlayback(index);
  }

  async function startPlayback(position: number, source = doc) {
    if (!source?.chunks[position] || source.chunks[position].skipped || startRequest.current || openingRef.current || changingVoice) return;
    stopPreview();
    setError('');
    setPlaying(true);
    const existing = token.current;
    if (existing && latest.current?.active) {
      try {
        const action = latest.current.states[position]?.status === 'FAILED' ? 'retry' : 'focus';
        await updateFocus(action, position);
      } catch (reason) {
        if (token.current === existing) { setPlaying(false); report(reason); }
      }
      return;
    }
    const next = crypto.randomUUID();
    token.current = next;
    setStarting(true);
    const request = call<Snapshot>('start', {
      id: source.id, profile: source.profile, token: next, index: position,
      provider: settings.provider, voice: settings.voice, speed: settings.speed,
    });
    startRequest.current = request;
    try {
      acceptSnapshot(next, await request);
    } catch (reason) {
      if (token.current === next) {
        setPlaying(false);
        token.current = undefined;
        report(reason);
      }
    } finally {
      if (startRequest.current === request) { startRequest.current = undefined; setStarting(false); }
    }
  }

  async function updateFocus(action: 'focus' | 'retry', position: number) {
    const currentToken = token.current;
    if (!currentToken) return;
    const snapshot = await call<Snapshot | null>(action, {
      token: currentToken, index: position, since: latest.current?.revision,
    });
    if (snapshot) acceptSnapshot(currentToken, snapshot);
  }

  function advance(position: number) {
    if (!doc || !doc.chunks[position] || position === index) return;
    audio.current?.pause();
    resume.current = 0;
    setIndex(position);
    setElapsed(0);
    setDuration(0);
    void saveProgress(position, 0).catch(report);
    void updateFocus('focus', position).catch(report);
  }

  async function updateQueue(id: string, op: 'add' | 'remove' | 'up' | 'down') {
    setSorting(true);
    try { setQueue(await call<string[]>('queue', { id, op })); }
    catch (reason) { report(reason); }
    finally { setSorting(false); }
  }

  async function bookmark(position: number) {
    if (!doc) return;
    const seconds = position in doc.bookmarks ? null : position === index ? audio.current?.currentTime ?? elapsed : 0;
    try {
      const bookmarks = await call<Document['bookmarks']>('bookmark', {
        id: doc.id, profile: doc.profile, index: position, seconds,
      });
      setDoc(previous => previous?.id === doc.id && previous.profile === doc.profile ? { ...previous, bookmarks } : previous);
    } catch (reason) { report(reason); }
  }

  function jumpTo(position: number, seconds = 0) {
    if (!doc?.chunks[position] || openingRef.current || startRequest.current || changingVoice) return;
    setJump(previous => previous + 1);
    resume.current = seconds;
    setElapsed(seconds);
    if (position === index && audio.current && Number.isFinite(audio.current.duration)) seek(seconds);
    else {
      audio.current?.pause();
      setIndex(position);
      setDuration(0);
      void saveProgress(position, seconds).catch(report);
    }
    if (doc.chunks[position].skipped) void stopAudio().catch(report);
    else void startPlayback(position);
  }

  function editNarration() {
    resumeAfterEdit.current = wanted.current && !failed;
    stopPreview();
    setPlaying(false);
    setEditing(true);
  }

  async function applyNarration(text: string | null, skipped: boolean) {
    if (!doc || !current) return;
    await stopAudio();
    await saveQueue.current.catch(() => {});
    const { citation_order, ...edit } = await call<Narration & { citation_order: number[] }>(
      'edit_narration', { id: doc.id, profile: doc.profile, index, text, skipped });
    const chunks = doc.chunks.slice();
    chunks[index] = { ...current, ...edit };
    const bookmarks = { ...doc.bookmarks };
    if (index in bookmarks) bookmarks[index] = 0;
    const updated = { ...doc, chunks, bookmarks, citation_order };
    const next = settings.inline_captions
      ? citation_order.slice(citation_order.indexOf(index) + 1).find(i => !chunks[i].skipped) : nextIndex;
    const position = skipped && next !== undefined && next >= 0 ? next : index;
    setDoc(updated);
    setOriginal(false);
    setError('');
    setIndex(position);
    resume.current = 0;
    setElapsed(0);
    setEditing(false);
    void saveProgress(position, 0).catch(report);
    if (resumeAfterEdit.current && !chunks[position].skipped) void startPlayback(position, updated);
  }

  function seek(seconds: number) {
    const media = audio.current;
    if (!media || !Number.isFinite(media.duration)) return;
    media.currentTime = Math.max(0, Math.min(media.duration, seconds));
    setElapsed(media.currentTime);
    void saveProgress(index, media.currentTime).catch(report);
  }

  async function applySettings(next: Settings) {
    const parseChanged = next.mode !== settings.mode || next.parser !== settings.parser || next.mineru !== settings.mineru
      || (next.parser !== 'pymupdf' && next.ocr_language !== settings.ocr_language);
    const voiceChanged = next.provider !== settings.provider || next.voice !== settings.voice || next.speed !== settings.speed
      || next.inline_captions !== settings.inline_captions
      || (next.provider === 'api' && (next.speech_base !== settings.speech_base || next.speech_model !== settings.speech_model || next.speech_voice !== settings.speech_voice))
      || (next.provider !== 'kokoro' && next.auto_voice !== settings.auto_voice);
    if (voiceChanged || parseChanged) {
      await saveProgress(index, voiceChanged && !parseChanged ? 0 : undefined);
      await stopAudio();
      if (voiceChanged) { resume.current = 0; setElapsed(0); }
    }
    const saved = await call<Settings>('settings', next);
    setSettings(saved);
    if (doc && parseChanged) await openDocument({ doc: doc.id });
  }

  async function selectVoice(voice: string) {
    setChangingVoice(true);
    try { await applySettings({ ...settings, voice }); }
    catch (reason) { report(reason); }
    finally { setChangingVoice(false); }
  }

  function stopPreview() {
    const request = previewRequest.current;
    previewRequest.current = undefined;
    if (request?.id) void call('cancel_operation', { token: request.id }).catch(report);
    previewAudio.current?.pause();
    previewAudio.current = undefined;
    setPreviewing(undefined);
  }

  async function playPreview(caption?: Caption) {
    const key = caption?.index ?? 'voice';
    function finish(request: PreviewRequest) {
      if (previewRequest.current !== request) return;
      stopPreview();
      if (request.resumeBody) setPlaying(true);
    }
    const existing = previewRequest.current;
    if (existing) {
      if (!caption || existing.key === key) finish(existing);
      return;
    }
    if (caption && !doc) return;
    const request: PreviewRequest = { key, resumeBody: Boolean(caption && wanted.current) };
    previewRequest.current = request;
    setPreviewing(key);
    setPlaying(false);
    try {
      request.id = await call<string>(caption ? 'caption_preview' : 'voice_preview', {
        provider: settings.provider, voice: settings.voice, speed: settings.speed,
        ...(caption && { doc: doc?.id, profile: doc?.profile, index: caption.index }),
      });
      if (previewRequest.current !== request) {
        await call('cancel_operation', { token: request.id });
        return;
      }
      const path = await waitForOperation<string>(request.id);
      if (!path || previewRequest.current !== request) return;
      request.id = undefined;
      const media = new Audio(convertFileSrc(path));
      if (caption) media.playbackRate = settings.playback_rate;
      previewAudio.current = media;
      media.addEventListener('ended', () => finish(request), { once: true });
      await media.play();
    } catch (reason) {
      if (previewRequest.current === request) {
        finish(request);
        report(reason);
      }
    } finally {
      if (!previewAudio.current) finish(request);
    }
  }

  async function playbackRate(rate: number) {
    setSettings(previous => ({ ...previous, playback_rate: rate }));
    try { await call('settings', { playback_rate: rate }); }
    catch (reason) { report(reason); }
  }

  async function clearCache() {
    if (audio.current) {
      audio.current.pause();
      audio.current.removeAttribute('src');
      audio.current.load();
    }
    await stopAudio();
    await call('clear_cache');
  }

  async function removeDocument() {
    if (!doc || !window.confirm(t('Remove this PDF from the ListenPDF library?'))) return;
    try {
      await stopAudio();
      const items = await call<LibraryItem[]>('delete', { id: doc.id });
      setDoc(undefined);
      setQueue(previous => previous.filter(id => id !== doc.id));
      setDocuments(items);
      setError('');
    } catch (reason) { report(reason); }
  }

  async function importProgress(file?: File) {
    if (!doc || !file) return;
    try {
      if (file.size > 4096) throw new Error();
      const [position, seconds] = await call<[number, number]>('check_progress', {
        id: doc.id, profile: doc.profile, state: JSON.parse(await file.text()),
      });
      if (window.confirm(t('Resume at segment {segment} · {time}?', { segment: position + 1, time: clock(seconds) }))) {
        exportDialog.current?.close();
        jumpTo(position, seconds);
      }
    } catch {
      exportDialog.current?.close();
      setError(t('Progress does not match this document or narration.'));
    }
  }

  async function exportAudio(pack: boolean, cacheOnly = false) {
    if (!doc || exporting) return;
    exportDialog.current?.close();
    setError('');
    setExported('');
    setCachedName('');
    try {
      const extension = pack ? 'zip' : 'mp3';
      const destination = cacheOnly ? undefined : await save({ defaultPath: doc.name.replace(/\.pdf$/i, '') + '.' + extension,
        filters: [{ name: extension.toUpperCase(), extensions: [extension] }] });
      if (!cacheOnly && !destination) return;
      setCaching(cacheOnly);
      setExporting(true);
      setExportState(undefined);
      if (pack) await handlers.current.saveCurrent();
      const operation = await call<string>(cacheOnly ? 'prepare_audio' : 'export', {
        destination, pack, id: doc.id, profile: doc.profile,
        provider: settings.provider, voice: settings.voice, speed: settings.speed,
      });
      setExportToken(operation);
      const result = await waitForOperation<string>(operation, setExportState);
      if (result && cacheOnly) setCachedName(doc.name);
      else if (result) setExported(result);
    } catch (reason) { report(reason); }
    finally { setExportToken(undefined); setExporting(false); setCaching(false); }
  }

  const ready = session?.states.filter(item => item.status === 'READY').length ?? 0;
  const voice = settings.provider === 'api' ? settings.speech_voice
    : voices[settings.provider].find(item => item[0] === settings.voice)?.[1].split(' · ')[0] ?? settings.voice;
  const model = settings.analysis_api === 'ollama' ? settings.ollama_model : settings.analysis_model;
  const destination = settings.analysis_api === 'ollama' ? '' : settings.analysis_base;
  const failed = state?.status === 'FAILED';
  const name = doc?.name.replace(/\.pdf$/i, '');
  const activeSection = doc?.sections.reduce((selected, section) => section.index <= index ? section.index : selected, -1);
  const captions = doc?.caption_references[index]?.map(target => doc.captions[target]) ?? [];
  const locate = (spans: Span[]) => setLocation([...spans]);
  return <main className="shell">
    <aside className="sidebar">
      <div className="brand"><img src="/listenpdf.png" alt="" /><strong>ListenPDF</strong></div>
      <button className="primary import" disabled={opening} onClick={() => setShowImport(true)}><span aria-hidden="true">＋</span> {t('Import PDF')}</button>
      <div className="library">
        <div className="library-tabs">
          <button aria-pressed={!later} onClick={() => setLater(false)}>{t('Library')}</button>
          <button aria-pressed={later} onClick={() => setLater(true)}>{t('Listen later')} · {queue.length}</button>
        </div>
        {visibleDocuments.length === 0 && <p className="quiet">{t(later ? 'Queue is empty' : 'No documents yet')}</p>}
        {visibleDocuments.map((item, ordinal) => <div className="library-row" key={item.id}>
          <button className={'library-item' + (doc?.id === item.id ? ' selected' : '')}
          title={item.name} disabled={opening} onClick={() => void openDocument({ doc: item.id })}>
          <span>{item.name}</span>{item.last_segment > 0 && <small>{t('Last played · Segment {segment}', { segment: item.last_segment })}</small>}
          </button>
          <div className="order-buttons">
            {later && <>
              <button title={t('Move up')} disabled={sorting || !ordinal} onClick={() => void updateQueue(item.id, 'up')}>↑</button>
              <button title={t('Move down')} disabled={sorting || ordinal === visibleDocuments.length - 1}
                onClick={() => void updateQueue(item.id, 'down')}>↓</button>
            </>}
            <button title={t(queue.includes(item.id) ? 'Remove from queue' : 'Add to queue')} disabled={sorting || opening}
              onClick={() => void updateQueue(item.id, queue.includes(item.id) ? 'remove' : 'add')}>
              {queue.includes(item.id) ? later ? '×' : '✓' : '＋'}
            </button>
          </div>
        </div>)}
      </div>
      <button className="settings-button" onClick={() => setShowSettings(true)} disabled={opening || changingVoice}>⚙ <span>{t('Settings')}</span></button>
    </aside>
    <section className="workspace">
      {doc && <header className="document-header">
        <div><h1>{name}</h1><p>{t('{pages} · {segments} · {voice} · {speed}× synthesis', {
          pages: doc.pages === 1 ? t('1 page') : t('{count} pages', { count: doc.pages }),
          segments: doc.chunks.length === 1 ? t('1 segment') : t('{count} segments', { count: doc.chunks.length }),
          voice, speed: (settings.speed / 100).toFixed(2),
        })}</p></div>
        <div className="button-row">
          <button disabled={opening || starting || changingVoice || exporting || !playable} onClick={() => exportDialog.current?.showModal()}>{t('Export')}</button>
          <button disabled={opening || exporting} onClick={() => void removeDocument()}>{t('Remove')}</button>
        </div>
      </header>}
      {(error || opening || exporting || exported || cachedName) && <div className="notices" aria-live="polite">
        {cachedName && <div className="heading-row"><span>{t('Audio cached for {name}', { name: cachedName })}</span>
          <button aria-label={t('Close')} onClick={() => setCachedName('')}>×</button></div>}
        {error && <div className="error heading-row" role="alert"><span>{error}</span><button aria-label={t('Dismiss error')} onClick={() => setError('')}>×</button></div>}
        {opening && !showImport && <p>{t('Preparing PDF…')}</p>}
        {exporting && <div className="heading-row"><span>{exportState?.packing ? t('Preparing timed text and ZIP…') : exportState?.total
          ? t(caching ? 'Caching audio · {done} / {total}' : 'Exporting audio · {done} / {total}', { done: exportState.done ?? 0, total: exportState.total })
          : t('Preparing export…')}</span>
          {exportToken && <button onClick={() => void call('cancel_operation', { token: exportToken }).catch(report)}>{t(caching ? 'Cancel' : 'Cancel export')}</button>}</div>}
        {exported && <div className="heading-row"><span>{t(/\.zip$/i.test(exported) ? 'Listening pack saved to {path}' : 'MP3 saved to {path}', { path: exported })}</span><button aria-label={t('Dismiss export message')} onClick={() => setExported('')}>×</button></div>}
      </div>}
      {doc ? <>
        <div className="reading-grid">
          <PdfViewer key={doc.id + ':' + doc.profile} document={doc} spans={current?.source_spans ?? NO_SPANS} location={location}
            jump={jump} language={settings.ui_language} canPlay={!opening && !starting && !changingVoice} onPlay={jumpTo} />
          <section className="transcript card">
            <div className="heading-row"><h2>{t('Reading text')}</h2>
              {current && <button onClick={() => setOriginal(!original)}>{t(original ? 'Spoken text' : 'Source text')}</button>}
            </div>
            {doc.sections.length > 0 && <details className="sections">
              <summary>{t('Sections')}</summary>
              <nav aria-label={t('Document sections')}>
                {doc.sections.map(section => <button key={section.index} title={t('Page {page}', { page: section.page })}
                  style={{ paddingInlineStart: Math.min(section.level, 4) * 10 }}
                  aria-current={activeSection === section.index ? 'location' : undefined}
                  disabled={opening || starting || changingVoice} onClick={() => jumpTo(section.index)}>
                  {section.title}
                </button>)}
              </nav>
            </details>}
            {current ? <>
              <p className="quiet">{t('Page {page} · Segment {segment} of {total}', {
                page: [...new Set(current.source_spans.map(span => span.page))].join(', '),
                segment: index + 1, total: doc.chunks.length,
              })}</p>
              <div className="button-row narration-tools">
                <button disabled={opening || starting || changingVoice || exporting} onClick={editNarration}>{t('Edit narration')}</button>
                <button disabled={opening} onClick={() => void bookmark(index)}>{t(index in doc.bookmarks ? 'Remove bookmark' : 'Bookmark')}</button>
                {current.skipped ? t('Skipped') : current.override ? t('Edited') : null}
              </div>
              {Object.keys(doc.bookmarks).length > 0 && <details className="sections changes">
                <summary>{t('Bookmarks ({count})', { count: Object.keys(doc.bookmarks).length })}</summary>
                <nav>{Object.entries(doc.bookmarks).map(([key, seconds]) => {
                  const item = doc.chunks[+key];
                  return <button key={key} disabled={opening || starting || changingVoice}
                    onClick={() => jumpTo(+key, seconds)}>{t('Page {page}', { page: item.source_spans[0].page })} · {clock(seconds)} · {item.override ?? item.speech_text}</button>;
                })}</nav>
              </details>}
              {!playable && <p className="quiet">{t('All segments are skipped. Restore a segment to play or export.')}</p>}
              <TermLookup key={doc.id + ':' + doc.profile} pdf={doc} index={index}
                text={original ? current.original_text : current.override ?? current.speech_text} language={settings.ui_language}
                model={model} destination={destination} modelPort={settings.ollama_port} onLocate={locate} />
              {model && !doc.sections.length && <details className="reading-aid">
                <summary>{t('Suggest topics')}</summary>
                <ReadingSuggestion pdf={doc} index={index} kind="outline" model={model} destination={destination}
                  language={settings.ui_language} jump={jumpTo} />
              </details>}
              {changes.length > 0 && <details className="sections changes">
                <summary>{t('Narration changes ({count})', { count: changes.length })}</summary>
                <nav>{changes.map(position => {
                  const item = doc.chunks[position];
                  return <button key={position} disabled={opening || starting || changingVoice}
                    aria-current={position === index ? 'location' : undefined} onClick={() => jumpTo(position)}>
                    {position + 1} · {t(item.skipped ? 'Skipped' : 'Edited')} · {item.override ?? item.speech_text}
                  </button>;
                })}</nav>
              </details>}
              {captions.length > 0 && <details className="reading-aid">
                <summary>{t('Referenced figures and tables')}</summary>
                {captions.map(caption => <div className="reading-excerpt" key={caption.index}>
                  <p>{caption.text}</p>
                  <div className="button-row">
                    <button type="button" onClick={() => locate(caption.source_spans)}>
                      {t('Locate {label} · Page {page}', { label: caption.label, page: caption.page })}
                    </button>
                    <button type="button" disabled={opening || starting || changingVoice
                      || (previewing !== undefined && previewing !== caption.index)} onClick={() => void playPreview(caption)}>
                      {t(previewing === caption.index ? 'Stop caption' : 'Listen to caption')}
                    </button>
                    <button type="button" disabled={opening} onClick={() => void bookmark(caption.index)}>
                      {t(caption.index in doc.bookmarks ? 'Remove caption bookmark' : 'Bookmark caption')}
                    </button>
                  </div>
                  {model && <ReadingSuggestion pdf={doc} index={caption.index} kind="caption" model={model}
                    destination={destination} language={settings.ui_language} jump={jumpTo} />}
                </div>)}
              </details>}
            </> : <p>{t('This PDF has no readable segments. Try Original mode or MinerU in Settings.')}</p>}
            {doc.warnings.length > 0 && <details><summary>{t('Parsing notes ({count})', { count: doc.warnings.length })}</summary>
              <ul>{doc.warnings.map(note => <li key={note}>{note}</li>)}</ul></details>}
          </section>
        </div>
        {current && <div className="player">
          <div className="player-status" aria-live="polite">
            {failed ? <span className="error-text">{state.error === 'Kokoro currently reads English. Select Edge for Mandarin speech.'
              || state.error === 'Install the selected Windows speech language or switch to Edge.'
              ? t(state.error) : state.error}</span> : <span>{
              play && !audioUrl ? t('Generating segment {segment}…', { segment: index + 1 })
                : t('Segment {segment} / {total}', { segment: index + 1, total: doc.chunks.length })
            }</span>}
            <span>{session ? t('{ready} / {total} audio ready', { ready, total: playable }) : doc.parser === 'mineru' ? 'MinerU' : 'PyMuPDF'}</span>
          </div>
          <div className="heading-row player-controls">
            <div className="button-row">
              <button disabled={opening || previousIndex < 0 || starting} onClick={() => advance(previousIndex)}>{t('Previous')}</button>
              <button aria-label={t('Back 15 seconds')} disabled={!audioPath} onClick={() => seek((audio.current?.currentTime ?? 0) - 15)}>−15s</button>
              <button className="primary play" disabled={opening || starting || changingVoice || current.skipped} onClick={() => void playAudio()}>{t(failed ? 'Retry' : play ? 'Pause' : 'Play')}</button>
              <button aria-label={t('Forward 15 seconds')} disabled={!audioPath} onClick={() => seek((audio.current?.currentTime ?? 0) + 15)}>+15s</button>
              <button disabled={opening || nextIndex < 0 || starting} onClick={() => advance(nextIndex)}>{t('Next')}</button>
            </div>
            <div className="button-row">
              {settings.provider === 'api' ? <button disabled={opening || starting} onClick={() => setShowSettings(true)}>{voice}</button>
                : <VoiceSelect aria-label={t('Voice')} provider={settings.provider} language={settings.ui_language} value={settings.voice}
                  disabled={opening || starting || changingVoice} onChange={e => void selectVoice(e.target.value)} />}
              <button disabled={opening || starting || changingVoice} onClick={() => void playPreview()}>
                {t(previewing !== undefined ? 'Stop preview' : 'Preview voice')}
              </button>
              <select value={settings.playback_rate} aria-label={t('Playback rate')} onChange={e => void playbackRate(+e.target.value)}>
                {[.5, .75, 1, 1.25, 1.5, 1.75, 2].map(rate => <option value={rate} key={rate}>{t('{rate}× playback', { rate })}</option>)}
              </select>
              {(active || starting) && <button disabled={starting} onClick={() => {
                const time = audio.current?.currentTime ?? resume.current;
                resume.current = time;
                void saveProgress(index, time).then(stopAudio).catch(report);
              }}>{t('Stop')}</button>}
            </div>
          </div>
          <label className="timeline"><span>{clock(elapsed)}</span>
            <input type="range" aria-label={t('Segment playback position')} min="0" max={duration || 1} step=".1"
              disabled={!duration} value={Math.min(elapsed, duration)} onChange={e => seek(+e.target.value)} />
            <span>{clock(duration)}</span>
          </label>
          {[audioUrl, nextAudioUrl].map((url, offset) => url && <audio ref={offset === 0 ? audio : undefined}
            key={url + (offset ? nextIndex : index)} src={url} preload="auto" data-segment={offset ? nextIndex : index}
            onLoadedMetadata={e => preparePlayer(e.currentTarget)}
            onTimeUpdate={e => {
              if (e.currentTarget !== audio.current) return;
              const seconds = e.currentTarget.currentTime;
              setElapsed(seconds);
              resume.current = seconds;
              if (Date.now() - lastSaved.current > 1500) {
                lastSaved.current = Date.now();
                void saveProgress(index, seconds).catch(report);
              }
            }}
            onError={e => {
              if (e.currentTarget === audio.current) {
                setPlaying(false);
                setError(t('The cached segment could not play. Clear the audio cache and try again.'));
              }
            }}
            onEnded={e => {
              if (e.currentTarget !== audio.current) return;
              if (nextIndex >= 0) advance(nextIndex);
              else {
                setPlaying(false);
                resume.current = 0;
                if (audio.current) audio.current.currentTime = 0;
                void saveProgress(index, 0).catch(report);
              }
            }} />)}
        </div>}
      </> : <div className="empty">
        <img src="/listenpdf.png" alt="" />
        <h1>{t('Listen to a PDF')}</h1>
        <p>{t('Import a paper or book to read along with the audio.')}</p>
        <button className="primary" disabled={opening} onClick={() => setShowImport(true)}>{t('Import PDF')}</button>
        <p className="quiet">{t('You can also drag a PDF into this window.')}</p>
      </div>}
    </section>
    {dragging && <div className="drop-indicator">{t('Drop to import PDF')}</div>}
    <dialog ref={exportDialog} className="card import-dialog" aria-labelledby="export-title">
      <form method="dialog">
        <div className="heading-row"><h2 id="export-title">{t('Export')}</h2><button aria-label={t('Close')}>×</button></div>
        <button className="export-option" type="button" onClick={() => void exportAudio(false)}>
          <strong>{t('Export MP3')}</strong><span className="quiet">{t('One audio file for any MP3 player.')}</span>
        </button>
        <button className="export-option" type="button" onClick={() => void exportAudio(true)}>
          <strong>{t('Offline listening pack')} · ZIP</strong>
          <span className="quiet">{t('Unzip and open index.html for audio with timed text, chapters and your current position. Includes MP3 and LRC.')}</span>
        </button>
        {settings.provider === 'kokoro' && <button className="export-option" type="button" disabled={!modelReady}
          onClick={() => void exportAudio(false, true)}>
          <strong>{t('Prepare offline audio')}</strong>
          <span className="quiet">{t('Fill the Kokoro cache for continuous playback without creating a second file.')}</span>
        </button>}
        <label className="export-option"><strong>{t('Import listening progress')}</strong>
          <span className="quiet">{t('Choose ListenPDF-progress.json saved from the offline player.')}</span>
          <input type="file" accept=".json" onChange={event => {
            void importProgress(event.target.files?.[0]); event.target.value = '';
          }} />
        </label>
      </form>
    </dialog>
    {editing && current && <NarrationDialog chunk={current} language={settings.ui_language} apply={applyNarration}
      close={() => { setEditing(false); if (resumeAfterEdit.current) void startPlayback(index); }} />}
    {showImport && <ImportDialog language={settings.ui_language} busy={opening} chooseFile={choose}
      importPdf={openDocument} close={() => setShowImport(false)} />}
    {showSettings && <SettingsPanel settings={settings} modelReady={modelReady} apply={applySettings}
      clearCache={clearCache} setModelReady={setModelReady} close={() => setShowSettings(false)} />}
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
