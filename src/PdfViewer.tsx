import { convertFileSrc } from '@tauri-apps/api/core';
import type { PDFDocumentProxy, PageViewport, RenderTask } from 'pdfjs-dist';
import workerURL from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { useEffect, useMemo, useRef, useState } from 'react';
import { message, type Document, type Span } from './library';
import { translator, type Language } from './i18n';

type Props = {
  document: Document;
  spans: Span[];
  location?: Span[];
  jump: number;
  canPlay: boolean;
  language: Language;
  onPlay: (index: number) => void;
};

export function PdfViewer({ document, spans, location, jump, canPlay, language, onPlay }: Props) {
  const [pdf, setPdf] = useState<PDFDocumentProxy>();
  const [page, setPage] = useState(spans[0]?.page ?? 1);
  const [follow, setFollow] = useState(true);
  const [located, setLocated] = useState<Span[]>();
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(0);
  const [error, setError] = useState('');
  const [projection, setProjection] = useState<{ page: number; viewport: PageViewport; view: number[] }>();
  const canvas = useRef<HTMLCanvasElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const highlighted = useRef<HTMLDivElement>(null);
  const t = translator(language);
  const targetsByPage = useMemo(() => {
    const pages = new Map<number, { span: Span; index: number; first: boolean }[]>();
    const firstChunk = new Map<string, number>();
    const seenBoxes = new Set<string>();
    document.chunks.forEach((chunk, index) => {
      for (const span of chunk.source_spans) {
        const paragraph = span.page + ':' + span.paragraph_id;
        const box = paragraph + ':' + span.bbox.join(',');
        if (seenBoxes.has(box)) continue;
        seenBoxes.add(box);
        const first = !firstChunk.has(paragraph);
        if (first) firstChunk.set(paragraph, index);
        if (!pages.has(span.page)) pages.set(span.page, []);
        pages.get(span.page)!.push({ span, index: firstChunk.get(paragraph)!, first });
      }
    });
    return pages;
  }, [document.chunks]);

  useEffect(() => {
    let alive = true;
    setPdf(undefined);
    setError('');
    let task: ReturnType<typeof import('pdfjs-dist')['getDocument']> | undefined;
    void import('pdfjs-dist').then(({ GlobalWorkerOptions, getDocument }) => {
      if (!alive) return;
      GlobalWorkerOptions.workerSrc = workerURL;
      const assets = new URL('pdfjs/', window.document.baseURI);
      task = getDocument({
        url: convertFileSrc(document.path), isEvalSupported: false,
        cMapUrl: new URL('cmaps/', assets).href, cMapPacked: true,
        standardFontDataUrl: new URL('standard_fonts/', assets).href,
        useSystemFonts: true,
      });
      return task.promise;
    }).then(result => {
      if (alive && result) setPdf(result);
    }).catch(reason => { if (alive) setError(message(reason)); });
    return () => {
      alive = false;
      void task?.destroy().catch(() => {});
    };
  }, [document.path]);

  useEffect(() => {
    if (follow && spans[0]) setPage(spans[0].page);
  }, [follow, spans]);

  useEffect(() => { setFollow(true); setLocated(undefined); }, [jump]);

  useEffect(() => {
    if (!location?.[0]) return;
    setFollow(false);
    setLocated(location);
    setPage(location[0].page);
  }, [location]);

  useEffect(() => {
    const node = scroller.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const target = canvas.current;
    if (!pdf || !target || width < 80) return;
    let alive = true;
    let render: RenderTask | undefined;
    setProjection(undefined);
    setError('');
    void (async () => {
      const source = await pdf.getPage(page);
      if (!alive) return;
      const unit = source.getViewport({ scale: 1 });
      const viewport = source.getViewport({ scale: Math.min((width - 32) / unit.width, 1.4) * zoom });
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      target.width = Math.round(viewport.width * ratio);
      target.height = Math.round(viewport.height * ratio);
      target.style.width = viewport.width + 'px';
      target.style.height = viewport.height + 'px';
      const context = target.getContext('2d');
      if (!context) throw new Error('PDF canvas is unavailable.');
      render = source.render({
        canvasContext: context, viewport, transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0],
      });
      await render.promise;
      if (!alive) return;
      setProjection({ page, viewport, view: source.view });
    })().catch(reason => { if (alive) setError(message(reason)); });
    return () => { alive = false; render?.cancel(); };
  }, [pdf, page, width, zoom]);

  function boxStyles({ bbox: [x0, y0, x1, y1] }: Span, pageProjection: NonNullable<typeof projection>) {
    const [leftEdge, , , topEdge] = pageProjection.view;
    const [a, b, c, d] = pageProjection.viewport.convertToViewportRectangle([leftEdge + x0, topEdge - y0, leftEdge + x1, topEdge - y1]);
    return { left: Math.min(a, c), top: Math.min(b, d), width: Math.abs(c - a), height: Math.abs(d - b) };
  }
  const rendered = projection?.page === page ? projection : undefined;
  const visibleSpans = located ?? spans;

  useEffect(() => {
    const marker = highlighted.current;
    const pane = scroller.current;
    if ((follow || located) && marker && pane) {
      const offset = marker.getBoundingClientRect().top - pane.getBoundingClientRect().top;
      if (offset < 20 || offset > pane.clientHeight - 60) {
        pane.scrollTo({ top: pane.scrollTop + offset - pane.clientHeight / 3, behavior: 'smooth' });
      }
    }
  }, [visibleSpans, projection, follow, located]);

  function navigate(target: number) {
    setFollow(false);
    setLocated(undefined);
    setPage(target);
    scroller.current?.scrollTo(0, 0);
  }

  return <div className="pdf-view">
    <div className="pdf-toolbar">
      <div className="button-row">
        <button aria-label={t('Previous page')} title={t('Previous page')} onClick={() => navigate(page - 1)} disabled={page <= 1}>‹</button>
        <span>{t('Page {page} / {total}', { page, total: document.pages })}</span>
        <button aria-label={t('Next page')} title={t('Next page')} onClick={() => navigate(page + 1)} disabled={page >= document.pages}>›</button>
      </div>
      <div className="button-row">
        <label className="check"><input type="checkbox" checked={follow} onChange={e => {
          setFollow(e.target.checked);
          setLocated(undefined);
        }} /> {t('Follow audio')}</label>
        <select aria-label={t('PDF zoom')} value={zoom} onChange={e => setZoom(+e.target.value)}>
          <option value={1}>{t('Fit width')}</option><option value={1.25}>125%</option><option value={1.5}>150%</option><option value={2}>200%</option>
        </select>
      </div>
    </div>
    <div className="pdf-scroll" ref={scroller}>
      {error && <p role="alert" className="error">{t('Unable to open PDF preview.')} {error}</p>}
      {!pdf && !error && <p className="quiet">{t('Opening PDF…')}</p>}
      <div className="pdf-page" hidden={!pdf || Boolean(error)}>
        <canvas ref={canvas} aria-label={t('Page {page}', { page })} />
        {rendered && visibleSpans.filter(span => span.page === page).map((span, i) =>
          <div key={i} ref={i === 0 ? highlighted : undefined} className="highlight" style={boxStyles(span, rendered)} />)}
        {rendered && targetsByPage.get(page)?.map(({ span, index, first }, i) =>
          <button key={i} type="button" className="pdf-play-area" style={boxStyles(span, rendered)}
            tabIndex={first ? 0 : -1} title={t('Play this paragraph')}
            aria-label={t('Play paragraph starting at segment {segment}', { segment: index + 1 })}
            disabled={!canPlay} onClick={() => onPlay(index)} />)}
      </div>
    </div>
  </div>;
}
