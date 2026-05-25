export type WordChange = {
  old?: string | null;
  new?: string | null;
};

export type Change = {
  type: "added" | "removed" | "modified" | "style_changed" | string;
  old?: string | null;
  new?: string | null;
  change_label?: string;
  line?: number | null;
  old_font?: string | null;
  new_font?: string | null;
  old_size?: number | null;
  new_size?: number | null;
  word_changes?: WordChange[];
};

export type PageDiff = {
  page: number;
  changes: Change[];
};

export type ImageChange = {
  page: number;
  image_index: number;
  source: string;
  is_logo: boolean;
  logo_confidence: number;
  has_changes: boolean;
  similarity_score: number;
  analysis: string;
  status: string;
  change_categories: string[];
  base_width: number | null;
  base_height: number | null;
  new_width: number | null;
  new_height: number | null;
};

export type ImageSummary = {
  status: string;
  total_images_base: number;
  total_images_new: number;
  images_changed: number;
  logos_detected: number;
  embedded_count_base?: number;
  embedded_count_new?: number;
  page_render_count_base?: number;
  page_render_count_new?: number;
  warnings?: string[];
  error?: string | null;
};

export type CompareResponse = {
  summary: {
    total_pages: number;
    pages_with_changes: number;
  };
  differences: PageDiff[];
  images?: ImageChange[];
  image_summary?: ImageSummary;
};

export async function comparePdfs(params: {
  file1: File;
  file2: File;
  ignoreWords?: string;
  ignoreFields?: string;
  ignoreRegex?: string;
  apiBaseUrl: string;
  signal?: AbortSignal;
}): Promise<CompareResponse> {
  const fd = new FormData();
  fd.append("file1", params.file1);
  fd.append("file2", params.file2);
  if (params.ignoreWords && params.ignoreWords.trim().length > 0) fd.append("ignore_words", params.ignoreWords);
  if (params.ignoreFields && params.ignoreFields.trim().length > 0) fd.append("ignore_fields", params.ignoreFields);
  if (params.ignoreRegex && params.ignoreRegex.trim().length > 0) fd.append("ignore_regex", params.ignoreRegex);

  const res = await fetch(`${params.apiBaseUrl}/compare`, {
    method: "POST",
    body: fd,
    signal: params.signal,
  });

  if (!res.ok) {
    let message = `API error (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) message = body.detail;
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  return (await res.json()) as CompareResponse;
}

