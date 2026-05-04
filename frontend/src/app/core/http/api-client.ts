import { Injectable } from '@angular/core';

export const API_BASE = 'http://localhost:8000';

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
  }
}

@Injectable({ providedIn: 'root' })
export class ApiClient {
  readonly base = API_BASE;

  async get<T>(path: string): Promise<T> {
    const r = await fetch(`${this.base}${path}`);
    if (!r.ok) throw new ApiError(`GET ${path} → HTTP ${r.status}`, r.status);
    return r.json() as Promise<T>;
  }

  async patch<T>(path: string, body: unknown): Promise<T> {
    const r = await fetch(`${this.base}${path}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let detail = `HTTP ${r.status}`;
      try { detail = (await r.json())?.detail ?? detail; } catch {}
      throw new ApiError(detail, r.status);
    }
    return r.json() as Promise<T>;
  }

  async post<T>(path: string, body: unknown): Promise<T> {
    const r = await fetch(`${this.base}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw new ApiError(`POST ${path} → HTTP ${r.status}`, r.status);
    return r.json() as Promise<T>;
  }
}
