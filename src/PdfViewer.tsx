import { convertFileSrc } from '@tauri-apps/api/core';
import type { PDFDocumentProxy, PageViewport, RenderTask } from 'pdfjs-dist';
import workerURL from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { useEffect, useRef, useState } from 'react';
import { message, type Document, type Span } from './library';

export function PdfViewer({ document, spans }: { document: Document; spans: Span[] }) {
  const [pdf, setPdf] = useState<PDFDocumentProxy>();
  const [page, setPage] = useState(spans[0]?.page ?? 1);
  const [follow, setFollow] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(0);
  const [error, setError] = useState('');
  const [projection, setProjection] = useState<{ page: number; viewport: PageViewport; view: number[] }>();
  const canvas = useRef<HTMLCanvasElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const highlighted = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    setPdf(undefined);
    setError('');
    let task: ReturnType<typeof import('pdfjs-dist')['getDocument']> | undefined;
    void import('pdfjs-dist').then(({ GlobalWorkerOptions, getDocument }) => {
      if (!alive) return;
      GlobalWorkerOptions.workerSrc = workerURL;
      task = getDocument({ url: convertFileSrc(document.path), isEvalSupported: false });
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

  const boxes = projection?.page === page ? spans.filter(span => span.page === page).map(({ bbox: [x0, y0, x1, y1] }) => {
    const [leftEdge, , , topEdge] = projection.view;
    const [a, b, c, d] = projection.viewport.convertToViewportRectangle([leftEdge + x0, topEdge - y0, leftEdge + x1, topEdge - y1]);
    return { left: Math.min(a, c), top: Math.min(b, d), width: Math.abs(c - a), height: Math.abs(d - b) };
  }) : [];

  useEffect(() => {
    const marker = highlighted.current;
    const pane = scroller.current;
    if (follow && marker && pane) {
      const offset = marker.getBoundingClientRect().top - pane.getBoundingClientRect().top;
      if (offset < 20 || offset > pane.clientHeight - 60) {
        pane.scrollTo({ top: pane.scrollTop + offset - pane.clientHeight / 3, behavior: 'smooth' });
      }
    }
  }, [spans, projection, follow]);

  function navigate(target: number) {
    setFollow(false);
    setPage(target);
    scroller.current?.scrollTo(0, 0);
  }

  return <div className="pdf-view">
    <div className="pdf-toolbar">
      <div className="button-row">
        <button aria-label="Previous page" title="Previous page" onClick={() => navigate(page - 1)} disabled={page <= 1}>‹</button>
        <span>Page {page} / {document.pages}</span>
        <button aria-label="Next page" title="Next page" onClick={() => navigate(page + 1)} disabled={page >= document.pages}>›</button>
      </div>
      <div className="button-row">
        <label className="check"><input type="checkbox" checked={follow} onChange={e => setFollow(e.target.checked)} /> Follow audio</label>
        <select aria-label="PDF zoom" value={zoom} onChange={e => setZoom(+e.target.value)}>
          <option value={1}>Fit width</option><option value={1.25}>125%</option><option value={1.5}>150%</option><option value={2}>200%</option>
        </select>
      </div>
    </div>
    <div className="pdf-scroll" ref={scroller}>
      {error && <p role="alert" className="error">Unable to open PDF preview. {error}</p>}
      {!pdf && !error && <p className="quiet">Opening PDF…</p>}
      <div className="pdf-page" hidden={!pdf || Boolean(error)}>
        <canvas ref={canvas} aria-label={'PDF page ' + page} />
        {boxes.map((box, i) => <div key={i} ref={i === 0 ? highlighted : undefined} className="highlight" style={box} />)}
      </div>
    </div>
  </div>;
}
