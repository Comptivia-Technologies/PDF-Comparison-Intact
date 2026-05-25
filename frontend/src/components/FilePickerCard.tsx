"use client";

import { useId } from "react";

function prettySize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const value = bytes / Math.pow(1024, i);
  return `${value.toFixed(value >= 10 || i === 0 ? 0 : 1)} ${units[i]}`;
}

export function FilePickerCard({
  title,
  hint,
  file,
  onPick,
}: {
  title: string;
  hint: string;
  file: File | null;
  onPick: (file: File | null) => void;
}) {
  const id = useId();

  return (
    <div className="rounded-lg border border-zinc-200 bg-zinc-50/50 p-2.5 sm:p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-xs font-semibold text-zinc-900">{title}</div>
          <div className="text-[11px] text-zinc-500">{hint}</div>
        </div>
        {file ? (
          <span className="shrink-0 rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-emerald-800">
            Ready
          </span>
        ) : null}
      </div>

      <label
        htmlFor={id}
        className={[
          "mt-2 flex cursor-pointer items-center justify-between gap-2 rounded-md border border-dashed px-2.5 py-2 transition-colors",
          file ? "border-emerald-300/80 bg-white" : "border-zinc-300 bg-white hover:border-zinc-400",
        ].join(" ")}
      >
        <div className="min-w-0 flex-1">
          <div className="truncate text-xs font-medium text-zinc-900">{file ? file.name : "Choose PDF…"}</div>
          <div className="truncate text-[10px] text-zinc-500">
            {file ? `${prettySize(file.size)}` : "application/pdf"}
          </div>
        </div>
        <span className="shrink-0 rounded bg-zinc-800 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-white">
          Browse
        </span>
      </label>

      <input
        id={id}
        className="sr-only"
        type="file"
        accept="application/pdf"
        onChange={(e) => onPick(e.target.files?.[0] ?? null)}
      />

      {file ? (
        <button
          type="button"
          onClick={() => onPick(null)}
          className="mt-1.5 text-[11px] font-medium text-zinc-500 hover:text-zinc-800"
        >
          Remove file
        </button>
      ) : null}
    </div>
  );
}
