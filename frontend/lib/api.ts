// On Render the Blueprint passes the backend's bare host name (e.g. invoiceiq-api.onrender.com).
const RAW_API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const API_URL = /^https?:\/\//.test(RAW_API_URL) ? RAW_API_URL : `https://${RAW_API_URL}`;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: any) => `${d.loc?.slice(-1)[0] ?? ""} ${d.msg}`.trim()).join("; ");
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export async function apiGet<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  } catch {
    throw new ApiError(0, `Cannot reach the InvoiceIQ API at ${API_URL}. Is the backend running?`);
  }
  return handle<T>(res);
}

export async function apiSend<T>(path: string, method: "POST" | "PUT", body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, `Cannot reach the InvoiceIQ API at ${API_URL}. Is the backend running?`);
  }
  return handle<T>(res);
}

export async function uploadInvoice(file: File): Promise<{ id: number }> {
  const form = new FormData();
  form.append("file", file);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/invoices/upload`, { method: "POST", body: form });
  } catch {
    throw new ApiError(0, `Cannot reach the InvoiceIQ API at ${API_URL}. Is the backend running?`);
  }
  return handle(res);
}

export const fileUrl = (id: number) => `${API_URL}/api/invoices/${id}/file`;
export const previewUrl = (id: number, page = 1) => `${API_URL}/api/invoices/${id}/preview?page=${page}`;
export const sampleUrl = (name: string) => `${API_URL}/api/samples/${encodeURIComponent(name)}/file`;
