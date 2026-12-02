export class ApiHttpError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiHttpError";
  }
}

const configuredApiBase = process.env.NEXT_PUBLIC_API_URL?.trim();
export const API_BASE_URL = (configuredApiBase || "http://localhost:8000").replace(/\/+$/, "");

export function apiUrl(path: string): string {
  return `${API_BASE_URL}/${path.replace(/^\/+/, "")}`;
}

export async function fetchApi(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(apiUrl(path), init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = typeof payload?.detail === "string" ? payload.detail : response.statusText;
    throw new ApiHttpError(response.status, detail || "The API request failed.");
  }
  return response;
}
