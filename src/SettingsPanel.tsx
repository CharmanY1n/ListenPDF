import { useState } from 'react';
import { call, fileSize, message, voices, waitForOperation, type Operation, type Settings } from './library';
import { VoiceSelect } from './VoiceSelect';
import { translator } from './i18n';

type Props = {
  settings: Settings;
  modelReady: boolean;
  apply: (settings: Settings) => Promise<void>;
  clearCache: () => Promise<void>;
  setModelReady: (ready: boolean) => void;
  close: () => void;
};

function KeyInput({ kind, base, t, onKey }: {
  kind: string; base: string; t: ReturnType<typeof translator>; onKey: (key: string) => void;
}) {
  const [notice, setNotice] = useState('');
  const [input, setInput] = useState('');
  return <div className="api-key">
    <label>{t('API key (optional)')}
      <input type="password" autoComplete="new-password" placeholder={t('Keep saved key')} maxLength={1024}
        value={input} onChange={event => { setInput(event.target.value); onKey(event.target.value); setNotice(''); }} />
    </label>
    <button type="button" onClick={() => {
      if (window.confirm(t('Forget key') + ' · ' + base + '?')) {
        void call('service_key', { kind, base, key: '' }).then(() => {
          setNotice(t('Key removed')); onKey(''); setInput('');
        })
          .catch(reason => setNotice(message(reason)));
      }
    }}>{t('Forget key')}</button>
    <p className="quiet">{notice || t('Keys are saved in Windows Credential Manager for this service address.')}</p>
  </div>;
}

export function SettingsPanel({ settings, modelReady, apply, clearCache, setModelReady, close }: Props) {
  const [draft, setDraft] = useState(settings);
  const [speechKey, setSpeechKey] = useState('');
  const [analysisKey, setAnalysisKey] = useState('');
  const [model, setModel] = useState<Operation<{ ready: boolean }>>();
  const [task, setTask] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const t = translator(draft.ui_language);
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
    catch (error) {
      const reason = message(error);
      const known = (['Enter a valid Ollama model name and port.', 'Use an HTTPS API base URL or a local loopback address.',
        'Enter a valid API model and voice.', 'Stop active audio before changing speech services.'] as const).find(key => key === reason);
      setNotice(known ? t(known) : reason);
    }
    finally { setBusy(false); }
  }

  return <div className="settings-shade" onClick={() => { if (!busy) close(); }}>
    <form className="settings card" aria-label={t('Settings')} onClick={e => e.stopPropagation()}
      onSubmit={e => { e.preventDefault(); void run(async () => {
        if (draft.provider === 'api' && (settings.provider !== 'api' || settings.speech_base !== draft.speech_base)
            && !window.confirm(t('Allow this speech service to receive reading text for playback and export?') + '\n' + draft.speech_base)) return;
        if (draft.provider === 'api' && speechKey) await call('service_key', { kind: 'speech', base: draft.speech_base, key: speechKey });
        if (draft.analysis_api !== 'ollama' && analysisKey) await call('service_key', {
          kind: draft.analysis_api, base: draft.analysis_base, key: analysisKey,
        });
        await apply(draft); close();
      }); }}>
      <div className="heading-row"><h2>{t('Settings')}</h2><button type="button" onClick={close} disabled={busy}>{t('Close')}</button></div>
      <div className="fields">
        <label>{t('Language / 界面语言')}<select value={draft.ui_language}
          onChange={e => patch({ ui_language: e.target.value as Settings['ui_language'] })}>
          <option value="en">English</option><option value="zh">简体中文</option>
        </select></label>
        <label>{t('Speech engine')}<select value={draft.provider} onChange={e => {
          const provider = e.target.value as Settings['provider'];
          setSpeechKey('');
          patch({ provider, voice: voices[provider][0][0] });
        }}><option value="edge">{t('Edge · Online')}</option>
          <option value="windows">{t('Windows · Local')}</option>
          <option value="api">{t('OpenAI-compatible speech')}</option>
          <option value="kokoro">{t('Kokoro · Local')}</option></select></label>
        {draft.provider === 'api' ? <label>{t('Custom voice ID')}<input required value={draft.speech_voice}
          onChange={e => patch({ speech_voice: e.target.value.trim() })} /></label>
          : <label>{t('Voice')}<VoiceSelect provider={draft.provider} language={draft.ui_language} value={draft.voice}
            onChange={e => patch({ voice: e.target.value })} /></label>}
        <label>{t('Generation speed · {speed}×', { speed: (draft.speed / 100).toFixed(2) })}
          <input type="range" min="60" max="120" step="5" value={draft.speed} onChange={e => patch({ speed: +e.target.value })} />
        </label>
        <label>{t('Theme')}<select value={draft.theme} onChange={e => patch({ theme: e.target.value as Settings['theme'] })}>
          <option value="system">{t('System')}</option><option value="light">{t('Light')}</option><option value="dark">{t('Dark')}</option>
        </select></label>
        <label>{t('Reading mode')}<select value={draft.mode} onChange={e => patch({ mode: e.target.value as Settings['mode'] })}>
          <option value="academic">{t('Academic')}</option><option value="original">{t('Original')}</option>
        </select></label>
        <label>{t('PDF parser')}<select value={draft.parser} onChange={e => patch({ parser: e.target.value as Settings['parser'] })}>
          <option value="pymupdf">PyMuPDF</option><option value="auto">{t('PyMuPDF with MinerU fallback')}</option><option value="mineru">MinerU 2.x</option>
        </select></label>
      </div>
      {draft.provider === 'api' && <div className="api-settings">
        <label>{t('API base URL')}<input required value={draft.speech_base} onChange={e => {
          setSpeechKey(''); patch({ speech_base: e.target.value.trim() });
        }} /></label>
        <label>{t('Model name')}<input required value={draft.speech_model} onChange={e => patch({ speech_model: e.target.value.trim() })} /></label>
        <KeyInput key={draft.speech_base} kind="speech" base={draft.speech_base} t={t} onKey={setSpeechKey} />
      </div>}
      {(draft.provider === 'edge' || draft.provider === 'windows') && <label className="setting-check">
        <input type="checkbox" checked={draft.auto_voice} onChange={e => patch({ auto_voice: e.target.checked })} />
        {t('Match English or Mandarin voice to each segment')}
      </label>}
      <label className="setting-check">
        <input type="checkbox" checked={draft.inline_captions} onChange={e => patch({ inline_captions: e.target.checked })} />
        {t('Read each caption after its first reference, including in exports')}
      </label>
      {draft.parser !== 'pymupdf' && <div className="fields">
        <label>{t('MinerU executable (optional)')}
          <input value={draft.mineru} placeholder={t('Use mineru from PATH')} onChange={e => patch({ mineru: e.target.value })} />
        </label>
        <label>{t('Scan language')}<select value={draft.ocr_language}
          onChange={e => patch({ ocr_language: e.target.value as Settings['ocr_language'] })}>
          <option value="en">{t('English')}</option><option value="ch">{t('Simplified Chinese and English')}</option>
        </select></label>
      </div>}
      <p className="quiet">{t(draft.provider === 'edge'
        ? 'Edge sends reading text to the online speech service.'
        : draft.provider === 'api' ? 'Reading text goes to this API for synthesis, including previews, prefetch and exports. Charges may apply.'
        : draft.provider === 'windows' ? 'Uses installed Windows voices for offline English and Mandarin speech.'
        : 'Kokoro synthesizes speech on your computer after model download.')}</p>
      <details className="api-settings">
        <summary>{t('Interpretation model')}</summary>
        <select aria-label={t('Interpretation model')} value={draft.analysis_api} onChange={event => {
          const api = event.target.value as Settings['analysis_api'];
          setAnalysisKey('');
          patch({ analysis_api: api, ...(api === 'ollama' ? {} : {
            analysis_base: api === 'openai' ? 'https://api.openai.com/v1' : 'https://api.anthropic.com/v1', analysis_model: '',
          }) });
        }}>
          <option value="ollama">Ollama</option><option value="openai">OpenAI / Compatible</option>
          <option value="anthropic">Anthropic</option>
        </select>
        {draft.analysis_api === 'ollama' ? <>
        <div className="fields model-fields">
          <label>{t('Downloaded Ollama model')}<input value={draft.ollama_model} maxLength={120}
            onChange={event => patch({ ollama_model: event.target.value.trim() })} /></label>
          <label>{t('Ollama port')}<input value={draft.ollama_port || ''} inputMode="numeric" maxLength={5}
            onChange={event => {
              const value = event.target.value;
              if (/^\d{0,5}$/.test(value)) patch({ ollama_port: Number(value) });
            }} /></label>
        </div>
        <p className="quiet">{t('Use the name from ollama list. Leave it blank to turn off model explanations.')}</p>
        </> : <>
          <label>{t('API base URL')}<input value={draft.analysis_base} onChange={e => {
            setAnalysisKey(''); patch({ analysis_base: e.target.value.trim() });
          }} /></label>
          <label>{t('Model name')}<input value={draft.analysis_model} onChange={e => patch({ analysis_model: e.target.value.trim() })} /></label>
          <KeyInput key={draft.analysis_base} kind={draft.analysis_api} base={draft.analysis_base} t={t} onKey={setAnalysisKey} />
          <p className="quiet">{t('Requests send only the selected term and context, a caption or up to 12 short excerpts. Charges may apply.')}</p>
        </>}
      </details>
      <div className="setting-line">
        <div><strong>{t('Kokoro voice model')}</strong><p className="quiet">{modelReady ? t('Installed') : model?.status === 'running'
          ? (model.name ?? t('Connecting…')) + (model.bytes ? ' · ' + fileSize(model.bytes) : '')
          : t('Download about 136 MB')}</p></div>
        {task ? <button type="button" onClick={() => void call('cancel_operation', { token: task }).catch(e => setNotice(message(e)))}>{t('Cancel download')}</button>
          : modelReady ? <button type="button" disabled={busy} onClick={() => void run(async () => {
            await call('remove_model'); setModelReady(false);
          })}>{t('Remove model')}</button>
          : <button type="button" disabled={busy} onClick={() => void download()}>{t('Download')}</button>}
      </div>
      <div className="setting-line"><strong>{t('Audio cache')}</strong><div className="button-row">
        <button type="button" disabled={busy} onClick={() => void run(async () => {
          setNotice(t('{size} cached', { size: fileSize(await call<number>('cache_size')) }));
        })}>{t('Check size')}</button>
        <button type="button" disabled={busy} onClick={() => {
          if (window.confirm(t('Clear downloaded audio? Documents and playback progress will be kept.'))) void run(clearCache);
        }}>{t('Clear')}</button>
      </div></div>
      {notice && <p role="status">{notice}</p>}
      <button className="primary" disabled={busy} type="submit">{t('Apply settings')}</button>
    </form>
  </div>;
}
