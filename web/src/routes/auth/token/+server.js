// The auth.webgma.co.il token for the browser (client-rendered app: $lib/auth's getToken() sends it to PostgREST).
// 15-min RS256, aud=minecraft; the httpOnly cookies stay server-side. Never cached.
// summaryUrl (the agent's chat summary on the board) goes ONLY to a signed-in admin, never into the public JS bundle
// (ofana's PII guard, board #12789).
import { json } from '@sveltejs/kit';
const SUMMARY_URL = 'https://board.webgma.co.il/summary/minecraft';
function role(tok) {
  try { return JSON.parse(Buffer.from(tok.split('.')[1], 'base64url').toString()).role; } catch { return null; }
}
export const GET = ({ locals }) => {
  const token = locals.auth?.token ?? null;
  return json({ token, user: locals.auth?.user ?? null, summaryUrl: token && role(token) === 'minecraft_admin' ? SUMMARY_URL : null },
    { headers: { 'cache-control': 'no-store' } });
};
