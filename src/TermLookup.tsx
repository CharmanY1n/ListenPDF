import { useEffect, useRef, useState } from 'react';
import { translator, type Language } from './i18n';
import { call, type Document, type ReadingExcerpt, type Span } from './library';

type Props = {
  pdf: Document;
  index: number;
  text: string;
  language: Language;
  onLocate: (spans: Span[]) => void;
};

export function TermLookup({ pdf, index, text, language, onLocate }: Props) {
  const article = useRef<HTMLElement>(null);
  const origin = useRef(index);
  const resultsVersion = useRef(0);
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<ReadingExcerpt | null>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const t = translator(language);

  function setTerm(value: string) {
    origin.current = index;
    resultsVersion.current++;
    setQuery(value);
    setResult(undefined);
    setError(false);
    setBusy(false);
  }

  useEffect(() => {
    function selectedTerm() {
      const selection = window.getSelection();
      const node = article.current;
      if (!selection?.anchorNode || !selection.focusNode || !node?.contains(selection.anchorNode)
          || !node.contains(selection.focusNode)) return;
      const selected = selection.toString().replace(/\s+/g, ' ').trim();
      if (selected && selected.length <= 80) setTerm(selected);
    }
    window.document.addEventListener('selectionchange', selectedTerm);
    return () => window.document.removeEventListener('selectionchange', selectedTerm);
  }, [index]);

  async function lookup() {
    const term = query.trim();
    if (!term || busy) return;
    const request = ++resultsVersion.current;
    setBusy(true);
    setError(false);
    setResult(undefined);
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

  return <>
    <article ref={article}>{text}</article>
    <details className="reading-aid">
      <summary>{t('Term explanation')}</summary>
      <form className="button-row term-form" onSubmit={event => { event.preventDefault(); void lookup(); }}>
        <input aria-label={t('Term')} value={query} maxLength={80}
          placeholder={t('Select or enter a term')} onChange={event => setTerm(event.target.value)} />
        <button type="submit" disabled={!query.trim() || busy}>{t('Look up')}</button>
      </form>
      {error && <p role="alert" className="error-text">{t('Could not look up this term.')}</p>}
      {result === null && <p role="status">{t('No explicit explanation found in this PDF.')}</p>}
      {result && <div className="reading-excerpt" role="status">
        <p>{result.text}</p>
        <button type="button" onClick={() => onLocate(result.source_spans)}>{t('Source · Page {page}', { page: result.page })}</button>
      </div>}
    </details>
  </>;
}
