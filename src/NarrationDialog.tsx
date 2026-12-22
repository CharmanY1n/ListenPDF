import { useEffect, useRef, useState } from 'react';
import { translator, type Language } from './i18n';
import { message, type Chunk } from './library';

type Props = {
  chunk: Chunk;
  language: Language;
  apply: (text: string | null, skipped: boolean) => Promise<void>;
  close: () => void;
};

function spokenFormula(text: string) {
  const zh = /[\u3400-\u9fff]/.test(text);
  const symbols: Record<string, [string, string]> = {
    '²': [' squared', '的平方'], '³': [' cubed', '的立方'], '±': [' plus or minus ', '正负'],
    '≥': [' greater than or equal to ', '大于等于'], '≤': [' less than or equal to ', '小于等于'],
    '≈': [' approximately equals ', '约等于'], '≠': [' does not equal ', '不等于'],
    '×': [' times ', '乘以'], '÷': [' divided by ', '除以'], '=': [' equals ', '等于'],
  };
  return text.replace(/([a-z0-9)])\^([23])(?![.0-9])/gi, (_, base, power) => base + (power === '2' ? '²' : '³'))
    .replace(/[²³±≥≤≈≠×÷=]/g, symbol => symbols[symbol][zh ? 1 : 0]).replace(/ {2,}/g, ' ');
}

export function NarrationDialog({ chunk, language, apply, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [text, setText] = useState(chunk.override ?? chunk.speech_text);
  const [skip, setSkip] = useState(Boolean(chunk.skipped));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const t = translator(language);
  const value = text.trim() === chunk.speech_text.trim() ? null : text.trim();
  const unchanged = value === (chunk.override ?? null) && skip === Boolean(chunk.skipped);

  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => modal.close();
  }, []);

  async function save() {
    setBusy(true);
    try { await apply(value, skip); }
    catch (reason) { setError(message(reason)); setBusy(false); }
  }

  return <dialog className="card import-dialog narration-dialog" ref={dialog} aria-labelledby="edit-title"
    onCancel={event => { event.preventDefault(); if (!busy) close(); }}>
    <form onSubmit={event => { event.preventDefault(); void save(); }}>
      <h2 id="edit-title">{t('Edit narration')}</h2>
      <p className="quiet">{t('Only affects narration in the current reading mode. The PDF stays unchanged.')}</p>
      <textarea aria-label={t('Spoken text')} rows={7} maxLength={4000} value={text} disabled={busy || skip}
        onChange={event => setText(event.target.value)} />
      {/[²³±≥≤≈≠×÷=]|\^[23]/.test(text) && <button type="button" disabled={busy || skip || spokenFormula(text).length > 4000}
        onClick={() => setText(spokenFormula(text))}>{t('Spell out formulas')}</button>}
      <label className="check"><input type="checkbox" checked={skip} disabled={busy}
        onChange={event => { setSkip(event.target.checked); if (!text.trim()) setText(chunk.speech_text); }} />
        {t('Skip in playback and export')}</label>
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="button-row">
        <button type="button" disabled={busy || (!skip && value === null)}
          onClick={() => { setText(chunk.speech_text); setSkip(false); }}>{t('Restore default')}</button>
        <button type="button" disabled={busy} onClick={close}>{t('Cancel')}</button>
        <button className="primary" disabled={busy || unchanged || value === ''}>{t('Save changes')}</button>
      </div>
    </form>
  </dialog>;
}
