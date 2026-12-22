import { useEffect, useRef, useState } from 'react';
import { translator, type Language } from './i18n';
import { call, message, waitForOperation, type Document, type ReadingExcerpt, type Span } from './library';

const modelErrors = [
  'Could not connect to Ollama. Check that it is running and verify the port.',
  'Choose a downloaded local Ollama model.', 'Ollama model not found. Download it in Ollama first.',
  'The local model timed out. Try again or choose a smaller model.',
  'The local model did not return an explanation.', 'Ollama could not complete the request.',
] as const;

type Props = {
  pdf: Document;
  index: number;
  text: string;
  language: Language;
  model: string;
  modelPort: number;
  destination: string;
  onLocate: (spans: Span[]) => void;
};

export function TermLookup({ pdf, index, text, language, model, modelPort, destination, onLocate }: Props) {
  const article = useRef<HTMLElement>(null);
  const origin = useRef(index);
  const resultsVersion = useRef(0);
  const modelRequest = useRef<{ token?: string }>();
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<ReadingExcerpt | null>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [modelBusy, setModelBusy] = useState(false);
  const [modelError, setModelError] = useState('');
  const [modelAnswer, setModelAnswer] = useState<{ text: string; model: string }>();
  const t = translator(language);
  const knownModelError = modelErrors.find(key => key === modelError);

  function cancelModel() {
    const request = modelRequest.current;
    modelRequest.current = undefined;
    if (request?.token) void call('cancel_operation', { token: request.token }).catch(() => {});
  }

  useEffect(() => {
    setModelBusy(false);
    setModelError('');
    setModelAnswer(undefined);
    return cancelModel;
  }, [model, modelPort, destination, language]);

  function setTerm(value: string) {
    cancelModel();
    origin.current = index;
    resultsVersion.current++;
    setQuery(value);
    setResult(undefined);
    setError(false);
    setBusy(false);
    setModelBusy(false);
    setModelError('');
    setModelAnswer(undefined);
  }

  useEffect(() => {
    function selectedTerm() {
      const selection = window.getSelection();
      const node = article.current;
      if (!selection?.anchorNode || !selection.focusNode || !node?.contains(selection.anchorNode)
          || !node.contains(selection.focusNode)) return;
      const selected = selection.toString().replace(/\s+/g, ' ').trim();
      if (selected && selected.length <= 80 && (selected !== query || origin.current !== index)) setTerm(selected);
    }
    window.document.addEventListener('selectionchange', selectedTerm);
    return () => window.document.removeEventListener('selectionchange', selectedTerm);
  }, [index, query]);

  async function lookup() {
    const term = query.trim();
    if (!term || busy || modelBusy) return;
    const request = ++resultsVersion.current;
    setBusy(true);
    setError(false);
    setResult(undefined);
    setModelError('');
    setModelAnswer(undefined);
    try {
      const answer = await call<ReadingExcerpt | null>('explain_term', {
        doc: pdf.id, profile: pdf.profile, term, index: origin.current,
      });
      if (request === resultsVersion.current) setResult(answer);
    } catch {
      if (request === resultsVersion.current) setError(true);
    } finally {
      if (request === resultsVersion.current) setBusy(false);
    }
  }

  async function lookupWithModel() {
    if (!model || result !== null || modelRequest.current) return;
    if (destination && !window.confirm(t('Send this text to {host}?', { host: destination }))) return;
    const request: { token?: string } = {};
    modelRequest.current = request;
    setModelBusy(true);
    setModelError('');
    setModelAnswer(undefined);
    try {
      request.token = await call<string>('model_term', {
        doc: pdf.id, profile: pdf.profile, term: query.trim(), index: origin.current,
      });
      if (modelRequest.current !== request) {
        await call('cancel_operation', { token: request.token });
        return;
      }
      const answer = await waitForOperation<string>(request.token);
      if (answer && modelRequest.current === request) setModelAnswer({ text: answer, model });
    } catch (reason) {
      if (modelRequest.current === request) setModelError(message(reason));
    } finally {
      if (modelRequest.current === request) {
        modelRequest.current = undefined;
        setModelBusy(false);
      }
    }
  }

  return <>
    <article ref={article}>{text}</article>
    <details className="reading-aid">
      <summary>{t('Term explanation')}</summary>
      <form className="button-row term-form" onSubmit={event => { event.preventDefault(); void lookup(); }}>
        <input aria-label={t('Term')} value={query} maxLength={80}
          placeholder={t('Select or enter a term')} onChange={event => setTerm(event.target.value)} />
        <button type="submit" disabled={!query.trim() || busy || modelBusy}>{t('Look up')}</button>
      </form>
      {error && <p role="alert" className="error-text">{t('Could not look up this term.')}</p>}
      {result === null && <p role="status">{t('No explicit explanation found in this PDF.')}</p>}
      {result === null && model && <div className="reading-excerpt">
        {modelBusy ? <button type="button" onClick={() => { cancelModel(); setModelBusy(false); }}>{t('Cancel model request')}</button>
          : <button type="button" onClick={() => void lookupWithModel()}>{t(destination ? 'Ask configured model' : 'Ask local Ollama model')}</button>}
        {modelBusy && <p role="status" className="quiet">{t('Generating explanation…')}</p>}
        {modelError && <p role="alert" className="error-text">{knownModelError ? t(knownModelError) : t('Model request failed. Check the service, model and key.')}</p>}
        {modelAnswer && <div role="status">
          <p className="quiet">{t('Model explanation · {model}', { model: modelAnswer.model })}</p>
          <p>{modelAnswer.text}</p>
        </div>}
      </div>}
      {result && <div className="reading-excerpt" role="status">
        <p>{result.text}</p>
        <button type="button" onClick={() => onLocate(result.source_spans)}>{t('Source · Page {page}', { page: result.page })}</button>
      </div>}
    </details>
  </>;
}
