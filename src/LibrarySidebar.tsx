import { useMemo, useState } from 'react';
import { translator, type Language } from './i18n';
import type { LibraryItem } from './library';

export type QueueAction = 'add' | 'remove' | 'up' | 'down';

type Props = {
  documents: LibraryItem[];
  queue: string[];
  selectedId?: string;
  language: Language;
  opening: boolean;
  sorting: boolean;
  changingVoice: boolean;
  onImport: () => void;
  onOpen: (id: string) => void;
  onQueue: (id: string, action: QueueAction) => void;
  onSettings: () => void;
};

export function LibrarySidebar({
  documents, queue, selectedId, language, opening, sorting, changingVoice,
  onImport, onOpen, onQueue, onSettings,
}: Props) {
  const t = translator(language);
  const [later, setLater] = useState(false);
  const queued = useMemo(() => new Set(queue), [queue]);
  const visible = useMemo(() => {
    if (!later) return documents;
    const byId = new Map(documents.map(item => [item.id, item]));
    return queue.flatMap(id => byId.get(id) ?? []);
  }, [documents, queue, later]);

  return <aside className="sidebar">
    <div className="brand"><img src="/listenpdf.png" alt="" /><strong>ListenPDF</strong></div>
    <button className="primary import" disabled={opening} onClick={onImport}>
      <span aria-hidden="true">＋</span> {t('Import PDF')}
    </button>
    <div className="library">
      <div className="library-tabs">
        <button aria-pressed={!later} onClick={() => setLater(false)}>{t('Library')}</button>
        <button aria-pressed={later} onClick={() => setLater(true)}>{t('Listen later')} · {queue.length}</button>
      </div>
      {!visible.length && <p className="quiet">{t(later ? 'Queue is empty' : 'No documents yet')}</p>}
      {visible.map((item, ordinal) => {
        const selected = selectedId === item.id;
        const inQueue = queued.has(item.id);
        const action = t(inQueue ? 'Remove from queue' : 'Add to queue');
        const disabled = sorting || opening;
        return <div className="library-row" key={item.id}>
          <button className={'library-item' + (selected ? ' selected' : '')} aria-current={selected || undefined}
            title={item.name} disabled={opening} onClick={() => onOpen(item.id)}>
            <span>{item.name}</span>
            {item.last_segment > 0 && <small>{t('Last played · Segment {segment}', { segment: item.last_segment })}</small>}
          </button>
          <div className="order-buttons">
            {later && <>
              <button title={t('Move up')} aria-label={t('Move up') + ' · ' + item.name}
                disabled={disabled || ordinal === 0} onClick={() => onQueue(item.id, 'up')}>↑</button>
              <button title={t('Move down')} aria-label={t('Move down') + ' · ' + item.name}
                disabled={disabled || ordinal === visible.length - 1} onClick={() => onQueue(item.id, 'down')}>↓</button>
            </>}
            <button title={action} aria-label={action + ' · ' + item.name} disabled={disabled}
              onClick={() => onQueue(item.id, inQueue ? 'remove' : 'add')}>
              {inQueue ? (later ? '×' : '✓') : '＋'}
            </button>
          </div>
        </div>;
      })}
    </div>
    <button className="settings-button" onClick={onSettings} disabled={opening || changingVoice}>
      ⚙ <span>{t('Settings')}</span>
    </button>
  </aside>;
}
