"use client";

import type { Change, CompareResponse, ImageChange } from "@/lib/api";

function Stat({ label, value, title }: { label: string; value: string | number; title?: string }) {
  return (
    <div className="rounded-md border border-zinc-200 bg-zinc-50 px-1.5 py-1.5 sm:px-2" title={title}>
      <div className="text-[9px] font-medium uppercase leading-tight tracking-wide text-zinc-500 sm:text-[10px]">
        {label}
      </div>
      <div className="font-mono text-sm font-semibold tabular-nums text-zinc-900">{value}</div>
    </div>
  );
}

function countChanges(result: CompareResponse): number {
  return result.differences.reduce((n, pd) => n + pd.changes.length, 0);
}

function cellText(value: string | null | undefined, empty: string) {
  const s = value?.trim() ?? "";
  return s.length > 0 ? s : empty;
}

function rowClass(c: Change): string {
  if (c.type === "removed") return "border-b border-zinc-100 bg-rose-50/40 last:border-b-0";
  if (c.type === "added") return "border-b border-zinc-100 bg-emerald-50/35 last:border-b-0";
  return "border-b border-zinc-100 last:border-b-0";
}

function formatWordChanges(c: Change): { text: string; title?: string } {
  const list = c.word_changes;
  if (!list || list.length === 0) {
    if (c.type === "style_changed") return { text: "—", title: "No word edits; formatting only." };
    return { text: "—" };
  }
  const parts = list.map((w) => {
    if (w.old != null && w.new != null) return `${w.old} → ${w.new}`;
    if (w.old != null) return `− ${w.old}`;
    if (w.new != null) return `+ ${w.new}`;
    return "";
  }).filter(Boolean);
  const text = parts.join("; ");
  return { text, title: text.length > 120 ? text : undefined };
}

function styleDetailTitle(c: Change): string | undefined {
  if (c.type !== "style_changed") return undefined;
  const bits: string[] = [];
  if ((c.old_font || c.new_font) && c.old_font !== c.new_font) {
    bits.push(`Font: ${c.old_font ?? "—"} → ${c.new_font ?? "—"}`);
  }
  if (c.old_size != null && c.new_size != null && c.old_size !== c.new_size) {
    bits.push(`Size: ${c.old_size}pt → ${c.new_size}pt`);
  }
  return bits.length > 0 ? bits.join(" · ") : "Typography differs (bold/italic/color, etc.)";
}

function PageChangesTable({ page, changes }: { page: number; changes: Change[] }) {
  return (
    <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white shadow-sm">
      <div className="border-b border-zinc-200 bg-zinc-100 px-2.5 py-2">
        <div className="text-xs font-semibold text-zinc-900">Page {page}</div>
        <div className="mt-0.5 text-[11px] text-zinc-500">
          Baseline vs revised by PDF text run. <strong>Words changed</strong> lists token-level edits for that row
          (typos, insertions, removals); line numbers are approximate.
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-left text-[11px]">
          <thead>
            <tr className="border-b border-zinc-200 bg-zinc-50/90">
              <th className="w-8 px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">#</th>
              <th className="w-12 px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">Page</th>
              <th className="min-w-[100px] px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">Old</th>
              <th className="min-w-[100px] px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">New</th>
              <th className="min-w-[88px] px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">Change</th>
              <th className="min-w-[120px] max-w-[280px] px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">
                Words changed
              </th>
              <th className="w-14 px-2 py-1.5 font-medium uppercase tracking-wide text-zinc-500">Line</th>
            </tr>
          </thead>
          <tbody>
            {changes.map((c, idx) => {
              const row = idx + 1;
              const label = c.change_label?.trim() || c.type.replace(/_/g, " ");
              const line = c.line != null && c.line > 0 ? String(c.line) : "—";
              const oldCell =
                c.type === "added" ? "—" : cellText(c.old, "—");
              const newCell =
                c.type === "removed" ? "—" : cellText(c.new, "—");
              const hint = styleDetailTitle(c);
              const wc = formatWordChanges(c);

              return (
                <tr key={idx} className={rowClass(c)}>
                  <td className="align-top px-2 py-1.5 font-mono tabular-nums text-zinc-400">{row}</td>
                  <td className="align-top px-2 py-1.5 font-mono tabular-nums text-zinc-600">{page}</td>
                  <td className="max-w-[min(36vw,220px)] align-top break-words px-2 py-1.5 font-mono text-zinc-800 sm:max-w-none">
                    {oldCell}
                  </td>
                  <td className="max-w-[min(36vw,220px)] align-top break-words px-2 py-1.5 font-mono text-zinc-800 sm:max-w-none">
                    {newCell}
                  </td>
                  <td
                    className="align-top px-2 py-1.5 text-zinc-700"
                    title={hint ?? (c.type === "modified" ? "Text differs between PDFs." : undefined)}
                  >
                    {label}
                  </td>
                  <td
                    className="max-w-[280px] align-top break-words px-2 py-1.5 font-mono text-[10px] leading-snug text-zinc-700 sm:text-[11px]"
                    title={wc.title}
                  >
                    {wc.text}
                  </td>
                  <td className="align-top px-2 py-1.5 font-mono tabular-nums text-zinc-500">{line}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ImagesSection({ images, summary }: { images: ImageChange[]; summary: CompareResponse["image_summary"] }) {
  if (!images.length && !summary?.error) {
    return (
      <div className="rounded-lg border border-zinc-200 border-dashed bg-zinc-50/60 px-3 py-4 text-center text-xs text-zinc-500">
        No embedded images were compared. PDFs with vector-only graphics may need page-render fallback on the server.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {summary?.error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          Image comparison failed: {summary.error}
        </div>
      ) : null}
      {summary ? (
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 sm:gap-2">
          <Stat label="Image status" value={summary.status} />
          <Stat label="Slots" value={images.length} />
          <Stat label="Changed" value={summary.images_changed} />
          <Stat label="Logos" value={summary.logos_detected} />
        </div>
      ) : null}
      {summary?.warnings?.map((w) => (
        <p key={w} className="text-xs text-amber-800">
          {w}
        </p>
      ))}
      {images.map((img) => (
        <div
          key={`${img.page}-${img.image_index}`}
          className={`rounded-lg border px-3 py-2.5 text-sm ${
            img.has_changes ? "border-amber-200 bg-amber-50/50" : "border-zinc-200 bg-white"
          }`}
        >
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-semibold text-zinc-900">
              Page {img.page}, image #{img.image_index}
            </span>
            {img.is_logo ? (
              <span className="rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-violet-800">
                Likely logo ({Math.round(img.logo_confidence * 100)}%)
              </span>
            ) : null}
            <span className="text-[11px] text-zinc-500">{img.source}</span>
          </div>
          <p className="mt-1 text-xs text-zinc-600">{img.analysis}</p>
          <p className="mt-0.5 font-mono text-[11px] text-zinc-500" title="Coarse pixel fingerprint (phash), not “same brand”. Different logos often show 30–60%.">
            Visual match {(img.similarity_score * 100).toFixed(1)}% · {img.status}
            {(img.base_width || img.new_width) &&
              ` · ${img.base_width ?? "—"}×${img.base_height ?? "—"} → ${img.new_width ?? "—"}×${img.new_height ?? "—"}`}
          </p>
        </div>
      ))}
    </div>
  );
}

export function DifferencesPanel({ result }: { result: CompareResponse | null }) {
  if (!result) {
    return (
      <div className="rounded-lg border border-zinc-200 border-dashed bg-zinc-50/60 px-3 py-8 text-center">
        <p className="text-sm font-medium text-zinc-700">No comparison yet</p>
        <p className="mt-1 text-xs text-zinc-500">Load two PDFs and run Compare to see page-level changes here.</p>
      </div>
    );
  }

  const changeCount = countChanges(result);

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-3 gap-1.5 sm:gap-2">
        <Stat label="Pages" value={result.summary.total_pages} />
        <Stat
          label="Pages changed"
          value={result.summary.pages_with_changes}
          title="How many pages have at least one difference—not how many rows below."
        />
        <Stat
          label="Changes"
          value={changeCount}
          title="Total rows in the tables (one row per detected difference on a page)."
        />
      </div>

      <div>
        <div className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">Images &amp; logos</div>
        <ImagesSection images={result.images ?? []} summary={result.image_summary} />
      </div>

      {result.differences.length === 0 ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-sm text-emerald-900">
          No differences after applying ignore rules.
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">By page</div>
          {result.differences.map((pd) => (
            <PageChangesTable key={pd.page} page={pd.page} changes={pd.changes} />
          ))}
        </div>
      )}
    </div>
  );
}
