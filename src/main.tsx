import { convertFileSrc } from '@tauri-apps/api/core';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { open, save } from '@tauri-apps/plugin-dialog';
import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { PdfViewer } from './PdfViewer';
import { SettingsPanel } from './SettingsPanel';
import { call, defaultSettings, message, voices, waitForOperation,
  type Document, type LibraryItem, type Operation, type Session, type Settings } from './library';
import './style.css';

type Snapshot = Omit<Session, 'token'>;
const NO_SPANS: never[] = [];

function clock(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds || 0));
  return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
}

function App() {
  const [documents, setDocuments] = useState<LibraryItem[]>([]);
  const [doc, setDoc] = useState<Document>();
  const [settings, setSettings] = useState(defaultSettings);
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
  const audio = useRef<HTMLAudioElement>(null);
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
  });

  const current = doc?.chunks[index];
  const state = session?.states[index];
  const audioPath = state?.status === 'READY' ? state.path : null;
  const audioUrl = audioPath ? convertFileSrc(audioPath) : undefined;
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

  async function openDocument(args: { doc: string } | { source: string }) {
    if (openingRef.current) return;
    openingRef.current = true;
    setOpening(true);
    setError('');
    try {
      await saveProgress();
      await stopAudio();
      const operation = await call<string>('prepare', args);
      const opened = await waitForOperation<Document>(operation);
      if (!opened) return;
      setDoc(opened);
      setIndex(Math.min(opened.progress.position, Math.max(0, opened.chunks.length - 1)));
      resume.current = opened.progress.seconds;
      setElapsed(resume.current);
      setOriginal(false);
      setDocuments(await call<LibraryItem[]>('documents'));
    } catch (reason) { report(reason); }
    finally { openingRef.current = false; setOpening(false); }
  }

  handlers.current.import = paths => {
    setDragging(false);
    const path = paths.find(candidate => candidate.toLowerCase().endsWith('.pdf'));
    if (path) void openDocument({ source: path });
    else setError('Drop an English PDF to add it to the library.');
  };
  handlers.current.close = async () => {
    try { await saveProgress(); }
    catch (reason) { console.warn(message(reason)); }
  };

  useEffect(() => {
    let alive = true;
    const desktop = getCurrentWindow();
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
      void drag.then(unlisten => unlisten()).catch(() => {});
      void close.then(unlisten => unlisten()).catch(() => {});
    };
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = settings.theme;
  }, [settings.theme]);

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

  useEffect(() => {
    const element = audio.current;
    if (!element || !audioUrl) return;
    element.playbackRate = settings.playback_rate;
    if (element.readyState >= 1) {
      if (play) void element.play().catch(reason => {
        if (element === audio.current && reason.name !== 'AbortError') {
          setPlaying(false);
          report(reason);
        }
      });
      else element.pause();
    }
  }, [audioUrl, play, settings.playback_rate, index]);

  async function choose() {
    try {
      const path = await open({ multiple: false, filters: [{ name: 'PDF', extensions: ['pdf'] }] });
      if (typeof path === 'string') await openDocument({ source: path });
    } catch (reason) { report(reason); }
  }

  async function playAudio() {
    if (!doc || !current || starting) return;
    if (state?.status === 'FAILED' && token.current) {
      setPlaying(true);
      try { await updateFocus('retry', index); }
      catch (reason) { setPlaying(false); report(reason); }
      return;
    }
    if (wanted.current) {
      setPlaying(false);
      void saveProgress().catch(report);
      return;
    }
    setError('');
    setPlaying(true);
    const existing = token.current;
    try {
      if (existing && session?.active) return;
      const next = crypto.randomUUID();
      token.current = next;
      setStarting(true);
      startRequest.current = call<Snapshot>('start', {
        id: doc.id, profile: doc.profile, token: next, index,
        provider: settings.provider, voice: settings.voice, speed: settings.speed,
      });
      acceptSnapshot(next, await startRequest.current);
    } catch (reason) {
      setPlaying(false);
      token.current = undefined;
      report(reason);
    } finally { startRequest.current = undefined; setStarting(false); }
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

  function seek(seconds: number) {
    const media = audio.current;
    if (!media || !Number.isFinite(media.duration)) return;
    media.currentTime = Math.max(0, Math.min(media.duration, seconds));
    setElapsed(media.currentTime);
    void saveProgress(index, media.currentTime).catch(report);
  }

  async function applySettings(next: Settings) {
    const parseChanged = next.mode !== settings.mode || next.parser !== settings.parser || next.mineru !== settings.mineru;
    const voiceChanged = next.provider !== settings.provider || next.voice !== settings.voice || next.speed !== settings.speed;
    if (voiceChanged || parseChanged) {
      await saveProgress(index, voiceChanged && !parseChanged ? 0 : undefined);
      await stopAudio();
      if (voiceChanged) { resume.current = 0; setElapsed(0); }
    }
    const saved = await call<Settings>('settings', next);
    setSettings(saved);
    if (doc && parseChanged) await openDocument({ doc: doc.id });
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
    if (!doc || !window.confirm('Remove this PDF from the ListenPDF library?')) return;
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
  const voice = voices[settings.provider].find(item => item[0] === settings.voice)?.[1].split(' · ')[0];
  const failed = state?.status === 'FAILED';
  const name = doc?.name.replace(/\.pdf$/i, '');
  return <main className="shell">
    <aside className="sidebar">
      <div className="brand"><img src="/listenpdf.png" alt="" /><strong>ListenPDF</strong></div>
      <button className="primary import" disabled={opening} onClick={() => void choose()}><span aria-hidden="true">＋</span> Import PDF</button>
      <div className="library">
        <h2>Library</h2>
        {documents.length === 0 && <p className="quiet">No documents yet</p>}
        {documents.map(item => <button key={item.id} className={'library-item' + (doc?.id === item.id ? ' selected' : '')}
          title={item.name} disabled={opening} onClick={() => void openDocument({ doc: item.id })}>
          <span>{item.name}</span>{item.last_segment > 0 && <small>Last played · Segment {item.last_segment}</small>}
        </button>)}
      </div>
      <button className="settings-button" onClick={() => setShowSettings(true)} disabled={opening}>⚙ <span>Settings</span></button>
    </aside>
    <section className="workspace">
      {doc && <header className="document-header">
        <div><h1>{name}</h1><p>{doc.pages} {doc.pages === 1 ? 'page' : 'pages'} · {doc.chunks.length} {doc.chunks.length === 1 ? 'segment' : 'segments'} · {voice} · {(settings.speed / 100).toFixed(2)}× synthesis</p></div>
        <div className="button-row">
          <button disabled={opening || exporting || !doc.chunks.length} onClick={() => void exportAudio()}>Export MP3</button>
          <button disabled={opening || exporting} onClick={() => void removeDocument()}>Remove</button>
        </div>
      </header>}
      {(error || opening || exporting || exported) && <div className="notices" aria-live="polite">
        {error && <div className="error heading-row" role="alert"><span>{error}</span><button aria-label="Dismiss error" onClick={() => setError('')}>×</button></div>}
        {opening && <p>Preparing PDF…</p>}
        {exporting && <div className="heading-row"><span>{exportState?.total
          ? 'Exporting audio · ' + (exportState.done ?? 0) + ' / ' + exportState.total : 'Preparing export…'}</span>
          {exportToken && <button onClick={() => void call('cancel_operation', { token: exportToken }).catch(report)}>Cancel export</button>}</div>}
        {exported && <div className="heading-row"><span>MP3 saved to {exported}</span><button aria-label="Dismiss export message" onClick={() => setExported('')}>×</button></div>}
      </div>}
      {doc ? <>
        <div className="reading-grid">
          <PdfViewer key={doc.id} document={doc} spans={current?.source_spans ?? NO_SPANS} />
          <section className="transcript card">
            <div className="heading-row"><h2>Reading text</h2>
              {current && <button onClick={() => setOriginal(!original)}>{original ? 'Spoken text' : 'Source text'}</button>}
            </div>
            {current ? <>
              <p className="quiet">Page {[...new Set(current.source_spans.map(span => span.page))].join(', ')} · Segment {index + 1} of {doc.chunks.length}</p>
              <article>{original ? current.original_text : current.speech_text}</article>
            </> : <p>This PDF has no readable segments. Try Original mode or MinerU in Settings.</p>}
            {doc.warnings.length > 0 && <details><summary>Parsing notes ({doc.warnings.length})</summary>
              <ul>{doc.warnings.map(note => <li key={note}>{note}</li>)}</ul></details>}
          </section>
        </div>
        {current && <div className="player">
          <div className="player-status" aria-live="polite">
            {failed ? <span className="error-text">{state.error}</span> : <span>{
              play && !audioUrl ? 'Generating segment ' + (index + 1) + '…' : 'Segment ' + (index + 1) + ' / ' + doc.chunks.length
            }</span>}
            <span>{session ? ready + ' / ' + doc.chunks.length + ' audio ready' : doc.parser === 'mineru' ? 'MinerU' : 'PyMuPDF'}</span>
          </div>
          <div className="heading-row player-controls">
            <div className="button-row">
              <button disabled={opening || index === 0 || starting} onClick={() => advance(index - 1)}>Previous</button>
              <button aria-label="Back 15 seconds" disabled={!audioPath} onClick={() => seek((audio.current?.currentTime ?? 0) - 15)}>−15s</button>
              <button className="primary play" disabled={opening || starting} onClick={() => void playAudio()}>{failed ? 'Retry' : play ? 'Pause' : 'Play'}</button>
              <button aria-label="Forward 15 seconds" disabled={!audioPath} onClick={() => seek((audio.current?.currentTime ?? 0) + 15)}>+15s</button>
              <button disabled={opening || index + 1 === doc.chunks.length || starting} onClick={() => advance(index + 1)}>Next</button>
            </div>
            <div className="button-row">
              <select value={settings.playback_rate} aria-label="Playback rate" onChange={e => void playbackRate(+e.target.value)}>
                {[.5, .75, 1, 1.25, 1.5, 1.75, 2].map(rate => <option value={rate} key={rate}>{rate}× playback</option>)}
              </select>
              {(active || starting) && <button disabled={starting} onClick={() => {
                const time = audio.current?.currentTime ?? resume.current;
                resume.current = time;
                void saveProgress(index, time).then(stopAudio).catch(report);
              }}>Stop</button>}
            </div>
          </div>
          <label className="timeline"><span>{clock(elapsed)}</span>
            <input type="range" aria-label="Segment playback position" min="0" max={duration || 1} step=".1"
              disabled={!duration} value={Math.min(elapsed, duration)} onChange={e => seek(+e.target.value)} />
            <span>{clock(duration)}</span>
          </label>
          {audioUrl && <audio ref={audio} key={audioUrl + index} src={audioUrl} preload="auto"
            onLoadedMetadata={e => {
              const media = e.currentTarget;
              setDuration(Number.isFinite(media.duration) ? media.duration : 0);
              const offset = Math.min(resume.current, Math.max(0, media.duration - .1));
              media.currentTime = Number.isFinite(offset) ? offset : 0;
              media.playbackRate = settings.playback_rate;
              if (wanted.current) void media.play().catch(reason => {
                if (media === audio.current && reason.name !== 'AbortError') { setPlaying(false); report(reason); }
              });
            }}
            onTimeUpdate={e => {
              const seconds = e.currentTarget.currentTime;
              setElapsed(seconds);
              resume.current = seconds;
              if (Date.now() - lastSaved.current > 1500) {
                lastSaved.current = Date.now();
                void saveProgress(index, seconds).catch(report);
              }
            }}
            onError={() => { setPlaying(false); setError('The cached segment could not play. Clear the audio cache and try again.'); }}
            onEnded={() => {
              if (index + 1 < doc.chunks.length) advance(index + 1);
              else {
                setPlaying(false);
                resume.current = 0;
                if (audio.current) audio.current.currentTime = 0;
                void saveProgress(index, 0).catch(report);
              }
            }} />}
        </div>}
      </> : <div className="empty">
        <img src="/listenpdf.png" alt="" />
        <h1>Listen to an English PDF</h1>
        <p>Import a paper or book to read along with the audio.</p>
        <button className="primary" disabled={opening} onClick={() => void choose()}>Choose a PDF</button>
        <p className="quiet">You can also drag a PDF into this window.</p>
      </div>}
    </section>
    {dragging && <div className="drop-indicator">Drop to import PDF</div>}
    {showSettings && <SettingsPanel settings={settings} modelReady={modelReady} apply={applySettings}
      clearCache={clearCache} setModelReady={setModelReady} close={() => setShowSettings(false)} />}
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
