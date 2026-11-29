import { convertFileSrc, invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { open, save } from '@tauri-apps/plugin-dialog';
import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ImportDialog } from './ImportDialog';
import { PdfViewer } from './PdfViewer';
import { SettingsPanel } from './SettingsPanel';
import { TermLookup } from './TermLookup';
import { VoiceSelect } from './VoiceSelect';
import { translator } from './i18n';
import { call, defaultSettings, message, voices, waitForOperation,
  type Caption, type Document, type ImportRequest, type LibraryItem, type Operation, type Session, type Settings, type Span } from './library';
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
  const [exporting, setExporting] = useState(false);
  const [exportToken, setExportToken] = useState<string>();
  const [exportState, setExportState] = useState<Operation<string>>();
  const [exported, setExported] = useState('');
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
    close: async () => {},
    saveAndStop: async () => {},
  });

  const current = doc?.chunks[index];
  const state = session?.states[index];
  const audioPath = state?.status === 'READY' ? state.path : null;
  const audioUrl = audioPath ? convertFileSrc(audioPath) : undefined;
  const nextState = session?.states[index + 1];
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
    const action = 'value' in args ? 'import_link' : 'key' in args ? 'import_zotero' : 'prepare';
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
  handlers.current.close = async () => {
    try { await saveProgress(); }
    catch (reason) { console.warn(message(reason)); }
  };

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
    void call<{ documents: LibraryItem[]; settings: Settings; model_ready: boolean }>('bootstrap').then(data => {
      if (!alive) return;
      setDocuments(data.documents);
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
      await handlers.current.close();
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
    if (opening || showImport || showSettings || !zoteroImports.length) return;
    const [source, ...remaining] = zoteroImports;
    setZoteroImports(remaining);
    void openDocument({ source });
  }, [opening, showImport, showSettings, zoteroImports]);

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

  async function startPlayback(position: number) {
    if (!doc?.chunks[position] || startRequest.current || openingRef.current || changingVoice) return;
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
      id: doc.id, profile: doc.profile, token: next, index: position,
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

  function jumpTo(position: number) {
    if (!doc?.chunks[position] || openingRef.current || startRequest.current || changingVoice) return;
    setJump(previous => previous + 1);
    if (position === index) {
      resume.current = 0;
      setElapsed(0);
      if (audio.current && Number.isFinite(audio.current.duration)) seek(0);
      else void saveProgress(position, 0).catch(report);
    }
    else {
      audio.current?.pause();
      resume.current = 0;
      setIndex(position);
      setElapsed(0);
      setDuration(0);
      void saveProgress(position, 0).catch(report);
    }
    void startPlayback(position);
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
      || (next.provider === 'edge' && next.auto_voice !== settings.auto_voice);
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
      setDocuments(items);
      setError('');
    } catch (reason) { report(reason); }
  }

  async function exportAudio() {
    if (!doc || exporting) return;
    setError('');
    setExported('');
    try {
      const destination = await save({ defaultPath: doc.name.replace(/\.pdf$/i, '.mp3'),
        filters: [{ name: 'MP3', extensions: ['mp3'] }] });
      if (!destination) return;
      setExporting(true);
      setExportState(undefined);
      const operation = await call<string>('export', {
        destination, id: doc.id, profile: doc.profile,
        provider: settings.provider, voice: settings.voice, speed: settings.speed,
      });
      setExportToken(operation);
      const result = await waitForOperation<string>(operation, setExportState);
      if (result) setExported(result);
    } catch (reason) { report(reason); }
    finally { setExportToken(undefined); setExporting(false); }
  }

  const ready = session?.states.filter(item => item.status === 'READY').length ?? 0;
  const voice = voices[settings.provider].find(item => item[0] === settings.voice)?.[1].split(' · ')[0] ?? settings.voice;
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
        <h2>{t('Library')}</h2>
        {documents.length === 0 && <p className="quiet">{t('No documents yet')}</p>}
        {documents.map(item => <button key={item.id} className={'library-item' + (doc?.id === item.id ? ' selected' : '')}
          title={item.name} disabled={opening} onClick={() => void openDocument({ doc: item.id })}>
          <span>{item.name}</span>{item.last_segment > 0 && <small>{t('Last played · Segment {segment}', { segment: item.last_segment })}</small>}
        </button>)}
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
          <button disabled={opening || exporting || !doc.chunks.length} onClick={() => void exportAudio()}>{t('Export MP3')}</button>
          <button disabled={opening || exporting} onClick={() => void removeDocument()}>{t('Remove')}</button>
        </div>
      </header>}
      {(error || opening || exporting || exported) && <div className="notices" aria-live="polite">
        {error && <div className="error heading-row" role="alert"><span>{error}</span><button aria-label={t('Dismiss error')} onClick={() => setError('')}>×</button></div>}
        {opening && !showImport && <p>{t('Preparing PDF…')}</p>}
        {exporting && <div className="heading-row"><span>{exportState?.total
          ? t('Exporting audio · {done} / {total}', { done: exportState.done ?? 0, total: exportState.total })
          : t('Preparing export…')}</span>
          {exportToken && <button onClick={() => void call('cancel_operation', { token: exportToken }).catch(report)}>{t('Cancel export')}</button>}</div>}
        {exported && <div className="heading-row"><span>{t('MP3 saved to {path}', { path: exported })}</span><button aria-label={t('Dismiss export message')} onClick={() => setExported('')}>×</button></div>}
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
              <TermLookup key={doc.id + ':' + doc.profile} pdf={doc} index={index}
                text={original ? current.original_text : current.speech_text} language={settings.ui_language}
                model={settings.ollama_model} modelPort={settings.ollama_port} onLocate={locate} />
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
                  </div>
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
              ? t(state.error) : state.error}</span> : <span>{
              play && !audioUrl ? t('Generating segment {segment}…', { segment: index + 1 })
                : t('Segment {segment} / {total}', { segment: index + 1, total: doc.chunks.length })
            }</span>}
            <span>{session ? t('{ready} / {total} audio ready', { ready, total: doc.chunks.length }) : doc.parser === 'mineru' ? 'MinerU' : 'PyMuPDF'}</span>
          </div>
          <div className="heading-row player-controls">
            <div className="button-row">
              <button disabled={opening || index === 0 || starting} onClick={() => advance(index - 1)}>{t('Previous')}</button>
              <button aria-label={t('Back 15 seconds')} disabled={!audioPath} onClick={() => seek((audio.current?.currentTime ?? 0) - 15)}>−15s</button>
              <button className="primary play" disabled={opening || starting || changingVoice} onClick={() => void playAudio()}>{t(failed ? 'Retry' : play ? 'Pause' : 'Play')}</button>
              <button aria-label={t('Forward 15 seconds')} disabled={!audioPath} onClick={() => seek((audio.current?.currentTime ?? 0) + 15)}>+15s</button>
              <button disabled={opening || index + 1 === doc.chunks.length || starting} onClick={() => advance(index + 1)}>{t('Next')}</button>
            </div>
            <div className="button-row">
              <VoiceSelect aria-label={t('Voice')} provider={settings.provider} language={settings.ui_language} value={settings.voice}
                disabled={opening || starting || changingVoice} onChange={e => void selectVoice(e.target.value)} />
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
            key={url + (index + offset)} src={url} preload="auto" data-segment={index + offset}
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
              if (index + 1 < doc.chunks.length) advance(index + 1);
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
    {showImport && <ImportDialog language={settings.ui_language} busy={opening} chooseFile={choose}
      importPdf={openDocument} close={() => setShowImport(false)} />}
    {showSettings && <SettingsPanel settings={settings} modelReady={modelReady} apply={applySettings}
      clearCache={clearCache} setModelReady={setModelReady} close={() => setShowSettings(false)} />}
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
