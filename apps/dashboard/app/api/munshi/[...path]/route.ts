// Server-side proxy to the FastAPI service — keeps MUNSHI_API_KEY off the client.
import { NextRequest, NextResponse } from 'next/server';

const API = process.env.MUNSHI_API_URL ?? 'http://localhost:8000';
const KEY = process.env.MUNSHI_API_KEY ?? '';

async function proxy(req: NextRequest, { params }: { params: { path: string[] } }) {
  const url = `${API}/api/v1/${params.path.join('/')}${req.nextUrl.search}`;
  const init: RequestInit = {
    method: req.method,
    headers: { 'X-API-Key': KEY, 'Content-Type': 'application/json' },
  };
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    init.body = await req.text();
  }
  const resp = await fetch(url, init);
  const body = await resp.text();
  return new NextResponse(body, {
    status: resp.status,
    headers: { 'Content-Type': 'application/json' },
  });
}

export { proxy as GET, proxy as POST, proxy as PATCH, proxy as PUT, proxy as DELETE };
