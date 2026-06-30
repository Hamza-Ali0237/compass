// Thin client for the Compass API. The base URL is configured per
// environment (see .env.example). We keep all fetch logic here so pages
// and components never hardcode the backend address.

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

// Every request carries credentials so the session cookie the backend
// sets rides along. That cookie keys this visitor's isolated document
// store, so each visitor only ever sees their own uploads and answers.
const withSession: RequestInit = { credentials: "include" };

export type HealthResponse = {
  status: string;
  service: string;
};

export type UploadResponse = {
  filename: string;
  pages: number;
  chunks: number;
};

export type DocumentSummary = {
  filename: string;
  chunks: number;
};

export type Citation = {
  id: number;
  filename: string;
  page: number | null;
  section: string | null;
  snippet: string;
  score: number;
};

export type AskResponse = {
  answer: string;
  grounded: boolean;
  citations: Citation[];
  // The standalone query the backend retrieved on, set only when the
  // history-aware rewrite changed a follow-up. Null when no rewrite was
  // needed.
  interpreted_question: string | null;
};

// Pull the API's error detail out of a failed response, falling back to
// the status text so the UI always has something useful to show.
async function errorDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (body && typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // Not JSON, fall through.
  }
  return `Request failed (${res.status})`;
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`, {
    ...withSession,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await errorDetail(res));
  }
  return res.json();
}

export async function uploadDocument(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE_URL}/documents`, {
    ...withSession,
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await errorDetail(res));
  }
  return res.json();
}

// Ingest the prepared sample policy set into this session, so a visitor
// can try Compass without uploading anything.
export async function loadSample(): Promise<UploadResponse[]> {
  const res = await fetch(`${API_BASE_URL}/documents/sample`, {
    ...withSession,
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await errorDetail(res));
  }
  return res.json();
}

export async function getDocuments(): Promise<DocumentSummary[]> {
  const res = await fetch(`${API_BASE_URL}/documents`, {
    ...withSession,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await errorDetail(res));
  }
  return res.json();
}

export async function clearDocuments(): Promise<{ removed: number }> {
  const res = await fetch(`${API_BASE_URL}/documents`, {
    ...withSession,
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await errorDetail(res));
  }
  return res.json();
}

export async function ask(question: string): Promise<AskResponse> {
  const res = await fetch(`${API_BASE_URL}/ask`, {
    ...withSession,
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) {
    throw new Error(await errorDetail(res));
  }
  return res.json();
}
