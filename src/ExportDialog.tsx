import type { RefObject } from 'react';
import { translator, type Language } from './i18n';
import type { Settings } from './library';

export type ExportMode = 'mp3' | 'pack' | 'cache';

type Props = {
  dialogRef: RefObject<HTMLDialogElement>;
  language: Language;
  provider: Settings['provider'];
  modelReady: boolean;
  onExport: (mode: ExportMode) => void;
  onImportProgress: (file?: File) => void;
};

export function ExportDialog({ dialogRef, language, provider, modelReady, onExport, onImportProgress }: Props) {
  const t = translator(language);
  return <dialog ref={dialogRef} className="card import-dialog" aria-labelledby="export-title">
    <form method="dialog">
      <div className="heading-row"><h2 id="export-title">{t('Export')}</h2><button aria-label={t('Close')}>×</button></div>
      <button className="export-option" type="button" onClick={() => onExport('mp3')}>
        <strong>{t('Export MP3')}</strong><span className="quiet">{t('One audio file for any MP3 player.')}</span>
      </button>
      <button className="export-option" type="button" onClick={() => onExport('pack')}>
        <strong>{t('Offline listening pack')} · ZIP</strong>
        <span className="quiet">{t('Unzip and open index.html for audio with timed text, chapters and your current position. Includes MP3 and LRC.')}</span>
      </button>
      {provider === 'kokoro' && <button className="export-option" type="button" disabled={!modelReady}
        onClick={() => onExport('cache')}>
        <strong>{t('Prepare offline audio')}</strong>
        <span className="quiet">{t('Fill the Kokoro cache for continuous playback without creating a second file.')}</span>
      </button>}
      <label className="export-option"><strong>{t('Import listening progress')}</strong>
        <span className="quiet">{t('Choose ListenPDF-progress.json saved from the offline player.')}</span>
        <input type="file" accept=".json" onChange={event => {
          onImportProgress(event.target.files?.[0]); event.target.value = '';
        }} />
      </label>
    </form>
  </dialog>;
}
