"use client";

import { useMemo } from "react";
import { Document, Page, pdfjs } from "react-pdf";

pdfjs.GlobalWorkerOptions.workerSrc = `//unpkg.com/pdfjs-dist@${pdfjs.version}/build/pdf.worker.min.mjs`;

export function PdfViewer({
  file,
  title,
}: {
  file: File | null;
  title: string;
}) {
  const objectUrl = useMemo(() => {
    if (!file) return null;
    return URL.createObjectURL(file);
  }, [file]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-8 shrink-0 items-center justify-between gap-2 border-b border-zinc-300/80 bg-zinc-100 px-2">
        <span className="truncate text-xs font-medium text-zinc-700">{title}</span>
        <span className="shrink-0 font-mono text-[10px] text-zinc-500">p.1</span>
      </div>
      <div className="min-h-0 flex-1 overflow-auto bg-zinc-300/30 p-2">
        {!objectUrl ? (
          <div className="flex h-full min-h-[120px] items-center justify-center rounded border border-dashed border-zinc-300 bg-white/50 text-xs text-zinc-500">
            No document
          </div>
        ) : (
          <div className="mx-auto w-fit max-w-full rounded-sm border border-zinc-300/90 bg-white shadow-md">
            <Document
              file={objectUrl}
              loading={<div className="p-6 text-center text-xs text-zinc-500">Loading…</div>}
              error={<div className="p-6 text-center text-xs text-red-600">Could not open PDF.</div>}
            >
              <Page pageNumber={1} renderTextLayer={false} renderAnnotationLayer={false} className="!bg-white" />
            </Document>
          </div>
        )}
      </div>
    </div>
  );
}

export default PdfViewer;
