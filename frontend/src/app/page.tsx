"use client";
import { DifferencesPanel } from "@/components/DifferencesPanel";
import { FilePickerCard } from "@/components/FilePickerCard";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { comparePdfs, type CompareResponse } from "@/lib/api";
import { env } from "@/lib/env";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

const PdfViewer = dynamic(() => import("@/components/PdfViewer"), { ssr: false });

function joinItems(items: string[]): string {
  return items.join("\n");
}

function RuleListEditor({
  title,
  helper,
  placeholder,
  items,
  onChange,
  addLabel = "Add",
}: {
  title: string;
  helper: string;
  placeholder: string;
  items: string[];
  onChange: (next: string[]) => void;
  addLabel?: string;
}) {
  const [input, setInput] = useState("");

  function addCurrent() {
    const v = input.trim();
    if (!v) return;
    if (items.some((x) => x.toLowerCase() === v.toLowerCase())) {
      setInput("");
      return;
    }
    onChange([...items, v]);
    setInput("");
  }

  return (
    <div>
      <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">{title}</div>
      <div className="mt-1 text-xs text-zinc-600">{helper}</div>

      <div className="mt-3 flex items-center gap-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={placeholder}
          className="h-9 w-full rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-900 shadow-sm outline-none ring-1 ring-transparent focus:border-zinc-300 focus:ring-zinc-400/20"
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addCurrent();
            }
          }}
        />
        <Button type="button" variant="secondary" className="h-9 shrink-0 px-3 text-xs" onClick={addCurrent}>
          {addLabel}
        </Button>
      </div>

      {items.length > 0 ? (
        <div className="mt-3 flex max-h-32 flex-wrap gap-1.5 overflow-y-auto">
          {items.map((it) => (
            <div
              key={it}
              className="inline-flex max-w-full items-center gap-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-xs font-medium text-zinc-800"
            >
              <span className="max-w-[200px] truncate">{it}</span>
              <button
                type="button"
                className="rounded px-0.5 text-zinc-400 hover:text-zinc-800"
                onClick={() => onChange(items.filter((x) => x !== it))}
                aria-label={`Remove ${it}`}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      ) : (
        <div className="mt-3 text-xs text-zinc-400">No items added.</div>
      )}
    </div>
  );
}

export default function Home() {
  const [file1, setFile1] = useState<File | null>(null);
  const [file2, setFile2] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [ignoreWordsDraft, setIgnoreWordsDraft] = useState<string[]>([]);
  const [ignoreFieldsDraft, setIgnoreFieldsDraft] = useState<string[]>([]);
  const [ignoreRegexDraft, setIgnoreRegexDraft] = useState<string[]>([]);
  const [ignoreWords, setIgnoreWords] = useState<string[]>([]);
  const [ignoreFields, setIgnoreFields] = useState<string[]>([]);
  const [ignoreRegex, setIgnoreRegex] = useState<string[]>([]);
  const [dynamicModalOpen, setDynamicModalOpen] = useState(false);
  const [resultsModalOpen, setResultsModalOpen] = useState(false);

  const canCompare = useMemo(() => Boolean(file1 && file2 && !loading), [file1, file2, loading]);
  const dynamicCount = useMemo(
    () => ignoreWords.length + ignoreFields.length + ignoreRegex.length,
    [ignoreWords, ignoreFields, ignoreRegex],
  );

  const statusLine = useMemo(() => {
    if (!file1 && !file2) return "No documents loaded";
    const a = file1?.name ?? "—";
    const b = file2?.name ?? "—";
    return `${a} · ${b}`;
  }, [file1, file2]);

  async function onCompare() {
    if (!file1 || !file2) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await comparePdfs({
        file1,
        file2,
        ignoreWords: joinItems(ignoreWords),
        ignoreFields: joinItems(ignoreFields),
        ignoreRegex: joinItems(ignoreRegex),
        apiBaseUrl: env.apiBaseUrl,
      });
      setResult(data);
      setResultsModalOpen(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-[100dvh] flex-col overflow-hidden bg-zinc-100 text-zinc-900">
      <header className="flex h-11 shrink-0 items-center gap-2 border-b border-zinc-200 bg-white px-2 shadow-[0_1px_0_rgba(0,0,0,0.03)] sm:gap-3 sm:px-3">
        <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
          <div
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-zinc-900 text-[10px] font-bold text-white"
            aria-hidden
          >
            PDF
          </div>
          <div className="min-w-0 leading-tight">
            <div className="truncate text-sm font-semibold tracking-tight">Document compare</div>
            <div className="hidden truncate text-[11px] text-zinc-500 sm:block" title={statusLine}>
              {statusLine}
            </div>
          </div>
        </div>

        <div className="mx-1 hidden h-5 w-px shrink-0 bg-zinc-200 sm:block" aria-hidden />

        <div className="min-w-0 flex-1 truncate text-xs text-zinc-500 sm:hidden">{statusLine}</div>

        <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
          {loading ? <Spinner label="Comparing…" className="hidden sm:inline-flex" /> : null}
          {loading ? <Spinner className="sm:hidden" /> : null}
          <Button
            type="button"
            variant="secondary"
            className="h-8 px-2.5 text-xs sm:h-9 sm:px-3 sm:text-sm"
            onClick={() => {
              setIgnoreWordsDraft(ignoreWords);
              setIgnoreFieldsDraft(ignoreFields);
              setIgnoreRegexDraft(ignoreRegex);
              setDynamicModalOpen(true);
            }}
            disabled={loading}
          >
            <span className="hidden sm:inline">{dynamicCount > 0 ? `Ignore rules (${dynamicCount})` : "Ignore rules"}</span>
            <span className="sm:hidden">Rules{dynamicCount > 0 ? ` (${dynamicCount})` : ""}</span>
          </Button>
          {result ? (
            <Button
              type="button"
              variant="secondary"
              className="h-8 px-2.5 text-xs sm:h-9 sm:px-3 sm:text-sm"
              onClick={() => setResultsModalOpen(true)}
              disabled={loading}
            >
              Results
            </Button>
          ) : null}
          <Button onClick={onCompare} disabled={!canCompare} className="h-8 px-3 text-xs sm:h-9 sm:px-4 sm:text-sm">
            Compare
          </Button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col">
        <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-zinc-100">
          <div className="shrink-0 border-b border-zinc-200 bg-white px-2 py-2 sm:px-3">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <FilePickerCard title="Baseline" hint="Reference PDF" file={file1} onPick={setFile1} />
              <FilePickerCard title="Revised" hint="Updated PDF" file={file2} onPick={setFile2} />
            </div>
            {error ? (
              <div className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>
            ) : null}
          </div>

          <div className="min-h-0 flex-1 p-2 sm:p-3">
            <div className="grid h-full min-h-[280px] grid-cols-1 gap-2 md:min-h-0 md:grid-cols-2 md:gap-3">
              <div className="flex min-h-[240px] min-w-0 flex-col rounded-lg border border-zinc-200 bg-zinc-200/40 shadow-sm md:min-h-0">
                <PdfViewer file={file1} title="Baseline" />
              </div>
              <div className="flex min-h-[240px] min-w-0 flex-col rounded-lg border border-zinc-200 bg-zinc-200/40 shadow-sm md:min-h-0">
                <PdfViewer file={file2} title="Revised" />
              </div>
            </div>
          </div>
        </section>
      </div>

      {resultsModalOpen && result ? (
        <div
          className="fixed inset-0 z-[60] flex items-end justify-center bg-black/45 p-0 sm:items-center sm:p-6"
          role="dialog"
          aria-modal="true"
          aria-labelledby="results-dialog-title"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setResultsModalOpen(false);
          }}
        >
          <div
            className="flex max-h-[92vh] w-full max-w-4xl flex-col rounded-t-xl border border-zinc-200 bg-white shadow-2xl sm:max-h-[88vh] sm:rounded-xl"
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="flex shrink-0 items-center justify-between gap-3 border-b border-zinc-200 px-4 py-3 sm:px-5">
              <div>
                <h2 id="results-dialog-title" className="text-sm font-semibold text-zinc-900">
                  Comparison results
                </h2>
                <p className="mt-0.5 text-xs text-zinc-500">
                  {result.summary.pages_with_changes} page{result.summary.pages_with_changes === 1 ? "" : "s"} with
                  differences out of {result.summary.total_pages} total.
                </p>
              </div>
              <button
                type="button"
                className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900"
                onClick={() => setResultsModalOpen(false)}
                aria-label="Close results"
              >
                <span className="text-lg leading-none">×</span>
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-3 py-3 sm:px-4 sm:py-4">
              <DifferencesPanel result={result} />
            </div>
          </div>
        </div>
      ) : null}

      {dynamicModalOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/45 p-0 sm:items-center sm:p-6"
          role="dialog"
          aria-modal="true"
          aria-labelledby="rules-dialog-title"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setDynamicModalOpen(false);
          }}
        >
          <div
            className="flex max-h-[92vh] w-full max-w-3xl flex-col rounded-t-xl border border-zinc-200 bg-white shadow-2xl sm:max-h-[85vh] sm:rounded-xl"
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="flex shrink-0 items-center justify-between gap-3 border-b border-zinc-200 px-4 py-3 sm:px-5">
              <div>
                <h2 id="rules-dialog-title" className="text-sm font-semibold text-zinc-900">
                  Ignore rules
                </h2>
                <p className="mt-0.5 text-xs text-zinc-500">Optional filters before diffing. Leave empty to report all text changes.</p>
              </div>
              <button
                type="button"
                className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900"
                onClick={() => setDynamicModalOpen(false)}
                aria-label="Close"
              >
                <span className="text-lg leading-none">×</span>
              </button>
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-5">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-zinc-200 bg-zinc-50/80 p-3">
                  <RuleListEditor
                    title="Ignore fields"
                    helper={'Full lines like "Label: value".'}
                    placeholder="Customer Name"
                    items={ignoreFieldsDraft}
                    onChange={setIgnoreFieldsDraft}
                  />
                </div>
                <div className="rounded-lg border border-zinc-200 bg-zinc-50/80 p-3">
                  <RuleListEditor
                    title="Ignore words"
                    helper="Exact word or phrase anywhere."
                    placeholder="Confidential"
                    items={ignoreWordsDraft}
                    onChange={setIgnoreWordsDraft}
                  />
                </div>
                <div className="rounded-lg border border-zinc-200 bg-zinc-50/80 p-3">
                  <RuleListEditor
                    title="Ignore regex"
                    helper="One pattern at a time."
                    placeholder="\\b\\d{2}/\\d{2}/\\d{4}\\b"
                    items={ignoreRegexDraft}
                    onChange={setIgnoreRegexDraft}
                  />
                </div>
              </div>
            </div>

            <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-zinc-200 bg-zinc-50/50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
              <Button
                type="button"
                variant="secondary"
                className="h-9 text-xs sm:text-sm"
                onClick={() => {
                  setIgnoreWordsDraft([]);
                  setIgnoreFieldsDraft([]);
                  setIgnoreRegexDraft([]);
                }}
              >
                Clear all
              </Button>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="secondary" className="h-9 text-xs sm:text-sm" onClick={() => setDynamicModalOpen(false)}>
                  Cancel
                </Button>
                <Button
                  type="button"
                  className="h-9 text-xs sm:text-sm"
                  onClick={() => {
                    setIgnoreWords(ignoreWordsDraft);
                    setIgnoreFields(ignoreFieldsDraft);
                    setIgnoreRegex(ignoreRegexDraft);
                    setDynamicModalOpen(false);
                  }}
                >
                  Apply
                </Button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
