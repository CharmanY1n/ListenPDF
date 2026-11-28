import { useState } from 'react';
import { call, fileSize, message, voices, waitForOperation, type Operation, type Settings } from './library';

type Props = {
  settings: Settings;
  modelReady: boolean;
  apply: (settings: Settings) => Promise<void>;
  clearCache: () => Promise<void>;
  setModelReady: (ready: boolean) => void;
  close: () => void;
};

export function SettingsPanel({ settings, modelReady, apply, clearCache, setModelReady, close }: Props) {
  const [draft, setDraft] = useState(settings);
  const [model, setModel] = useState<Operation<{ ready: boolean }>>();
  const [task, setTask] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const patch = (changes: Partial<Settings>) => setDraft(previous => ({ ...previous, ...changes }));

  async function download() {
    setBusy(true);
    setNotice('');
    try {
      const token = await call<string>('download_model');
      setTask(token);
      const result = await waitForOperation<{ ready: boolean }>(token, setModel);
      if (result) setModelReady(result.ready);
    } catch (error) { setNotice(message(error)); }
    finally { setTask(undefined); setBusy(false); }
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setNotice('');
    try { await action(); }
    catch (error) { setNotice(message(error)); }
    finally { setBusy(false); }
  }

  return <div className="settings-shade" onClick={() => { if (!busy) close(); }}>
    <form className="settings card" aria-label="Settings" onClick={e => e.stopPropagation()}
      onSubmit={e => { e.preventDefault(); void run(async () => { await apply(draft); close(); }); }}>
      <div className="heading-row"><h2>Settings</h2><button type="button" onClick={close} disabled={busy}>Close</button></div>
      <div className="fields">
        <label>Speech engine<select value={draft.provider} onChange={e => {
          const provider = e.target.value as Settings['provider'];
          patch({ provider, voice: voices[provider][0][0] });
        }}><option value="edge">Edge · Online</option><option value="kokoro">Kokoro · Local</option></select></label>
        <label>Voice<select value={draft.voice} onChange={e => patch({ voice: e.target.value })}>
          {voices[draft.provider].map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></label>
        <label>Generation speed · {(draft.speed / 100).toFixed(2)}×
          <input type="range" min="60" max="120" step="5" value={draft.speed} onChange={e => patch({ speed: +e.target.value })} />
        </label>
        <label>Theme<select value={draft.theme} onChange={e => patch({ theme: e.target.value as Settings['theme'] })}>
          <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
        </select></label>
        <label>Reading mode<select value={draft.mode} onChange={e => patch({ mode: e.target.value as Settings['mode'] })}>
          <option value="academic">Academic</option><option value="original">Original</option>
        </select></label>
        <label>PDF parser<select value={draft.parser} onChange={e => patch({ parser: e.target.value as Settings['parser'] })}>
          <option value="pymupdf">PyMuPDF</option><option value="auto">PyMuPDF with MinerU fallback</option><option value="mineru">MinerU 2.x</option>
        </select></label>
      </div>
      {draft.parser !== 'pymupdf' && <label>MinerU executable (optional)
        <input value={draft.mineru} placeholder="Use mineru from PATH" onChange={e => patch({ mineru: e.target.value })} />
      </label>}
      <p className="quiet">{draft.provider === 'edge' ? 'Edge sends reading text to the online speech service.' : 'Kokoro synthesizes speech on your computer after model download.'}</p>
      <div className="setting-line">
        <div><strong>Kokoro voice model</strong><p className="quiet">{modelReady ? 'Installed' : model?.status === 'running'
          ? (model.name ?? 'Connecting…') + (model.bytes ? ' · ' + fileSize(model.bytes) : '')
          : 'Download about 136 MB'}</p></div>
        {task ? <button type="button" onClick={() => void call('cancel_operation', { token: task }).catch(e => setNotice(message(e)))}>Cancel download</button>
          : modelReady ? <button type="button" disabled={busy} onClick={() => void run(async () => {
            await call('remove_model'); setModelReady(false);
          })}>Remove model</button>
          : <button type="button" disabled={busy} onClick={() => void download()}>Download</button>}
      </div>
      <div className="setting-line"><strong>Audio cache</strong><div className="button-row">
        <button type="button" disabled={busy} onClick={() => void run(async () => setNotice(fileSize(await call<number>('cache_size')) + ' cached'))}>Check size</button>
        <button type="button" disabled={busy} onClick={() => {
          if (window.confirm('Clear downloaded audio? Documents and playback progress will be kept.')) void run(clearCache);
        }}>Clear</button>
      </div></div>
      {notice && <p role="status">{notice}</p>}
      <button className="primary" disabled={busy} type="submit">Apply settings</button>
    </form>
  </div>;
}
