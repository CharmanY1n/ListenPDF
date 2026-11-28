import { useEffect, useRef, useState } from 'react';
import { translator, type Language } from './i18n';
import { call, message, waitForOperation, type ImportRequest, type PaperResult } from './library';

const importErrors = [
  'Enter a public PDF link or DOI.', 'Only public links can be imported.',
  'The link redirects too many times.', 'This PDF is larger than 100 MB.',
  'Could not download this link. Check the address or try again.', 'Could not open the source in your browser.',
  'Enter a paper title, author, or arXiv ID.', 'arXiv could not complete the search. Try again later.',
  'Enter a title or author in your Zotero library.', 'Enable local app access in Zotero under Settings → Advanced.',
  'Could not connect to Zotero. Start Zotero and try again.', 'Zotero could not read this library or attachment.',
  'Select a PDF attachment from the Zotero results.', 'This Zotero PDF is not available locally. Download it in Zotero first.',
] as const;

const sources = [['file', 'File or link'], ['arxiv', 'arXiv'], ['zotero', 'Zotero']] as const;
type Source = typeof sources[number][0];

type Props = {
  language: Language;
  busy: boolean;
  chooseFile: () => Promise<void>;
  importPdf: (request: ImportRequest) => Promise<string | undefined>;
  close: () => void;
};

export function ImportDialog({ language, busy, chooseFile, importPdf, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<Source>('file');
  const [value, setValue] = useState('');
  const [source, setSource] = useState<string>();
  const [searching, setSearching] = useState(false);
  const [results, setResults] = useState<PaperResult[]>();
  const [error, setError] = useState('');
  const t = translator(language);
  const pending = busy || searching;
  const knownError = importErrors.find(item => item === error);
  const inputLabel = mode === 'file' ? 'Public PDF link or DOI'
    : mode === 'arxiv' ? 'Title, author, or arXiv ID' : 'Title or author in My Library';

  useEffect(() => {
    const modal = dialog.current;
    modal?.showModal();
    modal?.querySelector('input')?.focus();
    return () => modal?.close();
  }, []);

  function resetInput(nextValue: string) {
    setValue(nextValue);
    setResults(undefined);
    setError('');
    setSource(undefined);
  }

  async function importSelection(request: ImportRequest, arxivPage?: string) {
    setError('');
    setSource(undefined);
    try { setSource(await importPdf(request)); }
    catch (reason) { setError(message(reason)); setSource(arxivPage); }
  }

  async function submit() {
    const query = value.trim();
    if (!query || pending) return;
    if (mode === 'file') {
      await importSelection({ value: query });
      return;
    }
    setError('');
    setSource(undefined);
    setResults(undefined);
    setSearching(true);
    try {
      const operation = await call<string>(mode === 'arxiv' ? 'search_arxiv' : 'search_zotero', { value: query });
      setResults(await waitForOperation<PaperResult[]>(operation));
    } catch (reason) { setError(message(reason)); }
    finally { setSearching(false); }
  }

  return <dialog ref={dialog} className="card import-dialog" aria-labelledby="import-title" onCancel={event => {
    event.preventDefault();
    if (!pending) close();
  }}>
    <form onSubmit={event => { event.preventDefault(); void submit(); }}>
      <div className="heading-row">
        <h2 id="import-title">{t('Import PDF')}</h2>
        <button type="button" disabled={pending} onClick={close}>{t('Close')}</button>
      </div>
      <div className="button-row source-options" role="group" aria-label={t('Import source')}>
        {sources.map(([key, label]) => <button key={key} type="button" aria-pressed={key === mode} disabled={pending}
          onClick={() => { if (key !== mode) { setMode(key); resetInput(''); } }}>{t(label)}</button>)}
      </div>
      {mode === 'file' && <button type="button" disabled={pending} onClick={() => void chooseFile()}>{t('Choose a PDF file')}</button>}
      <div className="import-link">
        <label htmlFor="pdf-link">{t(inputLabel)}</label>
        <div className="button-row">
          <input id="pdf-link" value={value} spellCheck={false} autoComplete="off" disabled={pending}
            onChange={event => resetInput(event.target.value)} />
          <button type="submit" className="primary" disabled={pending || !value.trim()}>{t(mode === 'file' ? 'Import link' : 'Search')}</button>
        </div>
      </div>
      {searching && <p className="quiet" role="status">{t('Searching…')}</p>}
      {busy && <p className="quiet" role="status">{t(mode === 'file' ? 'Checking link and preparing PDF…' : 'Preparing PDF…')}</p>}
      {error && <p className="error-text" role="alert">{knownError ? t(knownError) : error}</p>}
      {results && (results.length ? <ul className="import-results" aria-label={t('Search results')}>
        {results.map(item => <li key={item.id}>
          <div>
            <strong>{item.title}</strong>
            <p className="quiet">{mode === 'arxiv'
              ? ['arXiv ' + item.id, ...(item.authors?.slice(0, 3) ?? [])].join(' · ')
              : item.attachment}</p>
          </div>
          <button type="button" disabled={pending} aria-label={t('Import {title}', { title: item.title })}
            onClick={() => void (mode === 'arxiv'
              ? importSelection({ value: 'https://arxiv.org/pdf/' + item.id }, 'https://arxiv.org/abs/' + item.id)
              : importSelection({ key: item.id }))}>
            {t('Import')}
          </button>
        </li>)}
      </ul> : <p className="quiet" role="status">{t('No matching PDFs found.')}</p>)}
      {source && <div className="source-fallback">
        <p className="quiet">{t(error ? 'Open the source to view or download it.' : 'No public PDF found. Open the source to view or download it.')}</p>
        <button type="button" title={source} onClick={() => {
          void call('open_import_source', { url: source }).catch(reason => setError(message(reason)));
        }}>{t('Open source in browser')}</button>
      </div>}
    </form>
  </dialog>;
}
