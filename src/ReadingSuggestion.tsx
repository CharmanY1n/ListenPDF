import { useEffect, useRef, useState } from 'react';
import { translator, type Language } from './i18n';
import { call, waitForOperation, type Document } from './library';

type Topics = { title: string; index: number }[];

export function ReadingSuggestion({ pdf, index, kind, language, model, destination, jump }: {
  pdf: Document; index: number; kind: 'caption' | 'outline'; language: Language;
  model: string; destination: string; jump: (index: number) => void;
}) {
  const t = translator(language);
  const request = useRef<{ token?: string }>();
  const [answer, setAnswer] = useState<string | Topics>();
  const [waiting, setWaiting] = useState(false);
  const [failed, setFailed] = useState(false);

  function cancel() {
    const token = request.current?.token;
    request.current = undefined;
    if (token) void call('cancel_operation', { token }).catch(() => {});
  }
  useEffect(() => {
    setAnswer(undefined);
    setWaiting(false);
    setFailed(false);
    return cancel;
  }, [pdf.id, pdf.profile, kind, kind === 'caption' ? index : null, model, destination, language]);

  async function ask() {
    if (destination && !window.confirm(t('Send this text to {host}?', { host: destination }))) return;
    const job: { token?: string } = {};
    request.current = job;
    setWaiting(true);
    setFailed(false);
    setAnswer(undefined);
    try {
      job.token = await call<string>('reading_suggestion', { doc: pdf.id, profile: pdf.profile, index, kind });
      if (request.current !== job) { await call('cancel_operation', { token: job.token }); return; }
      const value = await waitForOperation<string | Topics>(job.token);
      if (request.current === job) setAnswer(value);
    } catch {
      if (request.current === job) setFailed(true);
    } finally {
      if (request.current === job) { request.current = undefined; setWaiting(false); }
    }
  }
  return <div className="reading-excerpt">
    {kind === 'outline' && <span>{t('Next 12 segments · previews only')}</span>}
    {waiting ? <button onClick={() => { cancel(); setWaiting(false); }}>{t('Cancel model request')}</button>
      : <button onClick={() => void ask()}>{t(kind === 'caption' ? 'Explain caption' : 'Suggest topics')}</button>}
    {failed && <span className="error-text">{t('Model request failed. Check the service, model and key.')}</span>}
    {answer && <span>{t('Model explanation · {model}', { model })}</span>}
    {typeof answer === 'string' ? <p>{answer}</p> : answer?.map(item =>
      <button key={item.index} onClick={() => jump(item.index)}>{item.index + 1} · {item.title}</button>)}
  </div>;
}
