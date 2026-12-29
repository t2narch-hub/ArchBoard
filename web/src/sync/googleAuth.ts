const LS_CLIENT_ID_KEY = 'archboard_web_oauth_client_id';
export const LS_TOKEN_KEY = 'archboard_web_access_token';
export const LS_TOKEN_EXP_KEY = 'archboard_web_access_token_exp';
export const LS_DRIVE_EMAIL_KEY = 'archboard_web_drive_email';

// Legacy sessionStorage keys (migrated/cleaned automatically)
const LEGACY_SS_TOKEN_KEY = 'archboard_web_access_token';
const LEGACY_SS_TOKEN_EXP_KEY = 'archboard_web_access_token_exp';

export const DRIVE_FILE_SCOPE = 'https://www.googleapis.com/auth/drive.file';

// Treat tokens with less than 60s left as expired so API requests never race expiry
export const TOKEN_EXPIRY_BUFFER_MS = 60_000;

// Proactively refresh ~5 minutes before expiry while the tab stays open
export const TOKEN_PROACTIVE_REFRESH_LEAD_MS = 5 * 60_000;

interface TokenResponse {
  access_token?: string;
  expires_in?: number;
  error?: string;
  error_description?: string;
}

interface TokenClient {
  requestAccessToken: (overrideConfig?: { prompt?: string; hint?: string }) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2?: {
          initTokenClient: (cfg: {
            client_id: string;
            scope: string;
            hint?: string;
            callback: (resp: TokenResponse) => void;
            error_callback?: (err: { type?: string; message?: string }) => void;
          }) => TokenClient;
          revoke: (token: string, done?: () => void) => void;
        };
      };
    };
  }
}

// Public Google Web OAuth Client ID (same GCP project as ArchBoard Desktop -> shares drive.file boards)
export const DEFAULT_WEB_CLIENT_ID =
  '87741038366-j17vaturhol10glksdk97lj8ib7i75fr.apps.googleusercontent.com';

let _gisScriptPromise: Promise<void> | null = null;

export function loadGisScript(): Promise<void> {
  if (typeof window === 'undefined') return Promise.reject(new Error('Browser environment required'));
  if (window.google?.accounts?.oauth2) return Promise.resolve();
  if (_gisScriptPromise) return _gisScriptPromise;

  _gisScriptPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>('script[src*="accounts.google.com/gsi/client"]');
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true });
      existing.addEventListener('error', () => reject(new Error('Failed to load Google Identity Services')), {
        once: true,
      });
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.async = true;
    script.defer = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error('Failed to load Google Identity Services script'));
    document.head.appendChild(script);
  });
  return _gisScriptPromise;
}

export function getSavedClientId(): string {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get('client_id')?.trim();
    if (fromQuery) {
      localStorage.setItem(LS_CLIENT_ID_KEY, fromQuery);
      return fromQuery;
    }
    return localStorage.getItem(LS_CLIENT_ID_KEY)?.trim() || DEFAULT_WEB_CLIENT_ID;
  } catch {
    return DEFAULT_WEB_CLIENT_ID;
  }
}

export function saveClientId(clientId: string): void {
  try {
    const cleaned = clientId.trim();
    if (cleaned) localStorage.setItem(LS_CLIENT_ID_KEY, cleaned);
    else localStorage.removeItem(LS_CLIENT_ID_KEY);
  } catch {
    // ignore storage errors
  }
}

export function getSavedDriveEmail(): string | null {
  try {
    const email = localStorage.getItem(LS_DRIVE_EMAIL_KEY)?.trim();
    return email || null;
  } catch {
    return null;
  }
}

export function saveDriveEmail(email: string): void {
  try {
    const cleaned = email.trim();
    if (cleaned) localStorage.setItem(LS_DRIVE_EMAIL_KEY, cleaned);
    else localStorage.removeItem(LS_DRIVE_EMAIL_KEY);
  } catch {
    // ignore storage errors
  }
}

export function clearSavedDriveEmail(): void {
  try {
    localStorage.removeItem(LS_DRIVE_EMAIL_KEY);
  } catch {
    // ignore
  }
}

export interface CachedTokenInfo {
  token: string;
  expiresAt: number;
  remainingMs: number;
}

export function saveCachedAccessToken(token: string, expiresInSec = 3500, nowMs = Date.now()): number {
  const expiresAt = nowMs + Math.max(60, expiresInSec) * 1000;
  try {
    localStorage.setItem(LS_TOKEN_KEY, token);
    localStorage.setItem(LS_TOKEN_EXP_KEY, String(expiresAt));
    // Clean legacy sessionStorage copies so all tabs share localStorage as single source of truth
    sessionStorage.removeItem(LEGACY_SS_TOKEN_KEY);
    sessionStorage.removeItem(LEGACY_SS_TOKEN_EXP_KEY);
  } catch {
    // Fallback to sessionStorage if localStorage quota/mode is restricted
    try {
      sessionStorage.setItem(LEGACY_SS_TOKEN_KEY, token);
      sessionStorage.setItem(LEGACY_SS_TOKEN_EXP_KEY, String(expiresAt));
    } catch {
      // ignore
    }
  }
  return expiresAt;
}

export function getCachedAccessTokenInfo(nowMs = Date.now()): CachedTokenInfo | null {
  try {
    let token = localStorage.getItem(LS_TOKEN_KEY);
    let exp = Number(localStorage.getItem(LS_TOKEN_EXP_KEY) || '0');

    // Seamlessly migrate any existing sessionStorage token from prior version
    if (!token || !exp) {
      const ssToken = sessionStorage.getItem(LEGACY_SS_TOKEN_KEY);
      const ssExp = Number(sessionStorage.getItem(LEGACY_SS_TOKEN_EXP_KEY) || '0');
      if (ssToken && ssExp > nowMs + TOKEN_EXPIRY_BUFFER_MS) {
        token = ssToken;
        exp = ssExp;
        localStorage.setItem(LS_TOKEN_KEY, ssToken);
        localStorage.setItem(LS_TOKEN_EXP_KEY, String(ssExp));
        sessionStorage.removeItem(LEGACY_SS_TOKEN_KEY);
        sessionStorage.removeItem(LEGACY_SS_TOKEN_EXP_KEY);
      }
    }

    if (token && exp > nowMs + TOKEN_EXPIRY_BUFFER_MS) {
      return { token, expiresAt: exp, remainingMs: exp - nowMs };
    }
    return null;
  } catch {
    return null;
  }
}

export function getCachedAccessToken(nowMs = Date.now()): string | null {
  return getCachedAccessTokenInfo(nowMs)?.token ?? null;
}

export function clearCachedAccessToken(): void {
  try {
    localStorage.removeItem(LS_TOKEN_KEY);
    localStorage.removeItem(LS_TOKEN_EXP_KEY);
  } catch {
    // ignore
  }
  try {
    sessionStorage.removeItem(LEGACY_SS_TOKEN_KEY);
    sessionStorage.removeItem(LEGACY_SS_TOKEN_EXP_KEY);
  } catch {
    // ignore
  }
}

export interface RequestTokenOptions {
  prompt?: '' | 'consent' | 'select_account' | 'none';
  loginHint?: string;
  timeoutMs?: number;
}

export async function requestDriveAccessToken(
  clientId: string,
  opts?: RequestTokenOptions,
): Promise<{ token: string; expiresAt: number }> {
  const cid = clientId.trim();
  if (!cid) {
    throw new Error('Missing Google Web OAuth Client ID. Open Settings -> Google Drive to configure it.');
  }
  await loadGisScript();
  const oauth2 = window.google?.accounts?.oauth2;
  if (!oauth2) {
    throw new Error('Google Identity Services failed to initialize.');
  }

  const hint = opts?.loginHint?.trim() || undefined;
  const prompt = opts?.prompt ?? (hint ? '' : 'select_account');

  return new Promise<{ token: string; expiresAt: number }>((resolve, reject) => {
    let settled = false;
    let timer: number | undefined;

    const finishResolve = (val: { token: string; expiresAt: number }) => {
      if (settled) return;
      settled = true;
      if (timer !== undefined) window.clearTimeout(timer);
      resolve(val);
    };

    const finishReject = (err: Error) => {
      if (settled) return;
      settled = true;
      if (timer !== undefined) window.clearTimeout(timer);
      reject(err);
    };

    if (opts?.timeoutMs && opts.timeoutMs > 0) {
      timer = window.setTimeout(() => {
        finishReject(new Error('Google silent refresh timed out'));
      }, opts.timeoutMs);
    }

    const client = oauth2.initTokenClient({
      client_id: cid,
      scope: DRIVE_FILE_SCOPE,
      ...(hint ? { hint } : {}),
      callback: (resp: TokenResponse) => {
        if (resp.error || !resp.access_token) {
          finishReject(new Error(resp.error_description || resp.error || 'Google sign-in was cancelled.'));
          return;
        }
        const expiresIn = Number(resp.expires_in || 3500);
        const expiresAt = saveCachedAccessToken(resp.access_token, expiresIn);
        finishResolve({ token: resp.access_token, expiresAt });
      },
      error_callback: (err) => {
        finishReject(new Error(err.message || err.type || 'Google sign-in popup blocked or closed.'));
      },
    });

    client.requestAccessToken({
      prompt,
      ...(hint ? { hint } : {}),
    });
  });
}

// Single-flight guard so overlapping timers/401s never open duplicate silent refreshes
let _silentRefreshInFlight: Promise<{ token: string; expiresAt: number } | null> | null = null;

/**
 * Attempt a non-interactive silent token renewal using the saved login_hint.
 * Returns null gracefully if the browser blocks background auth or Google requires interaction.
 */
export async function trySilentDriveRefresh(
  clientId: string,
  loginHint?: string | null,
): Promise<{ token: string; expiresAt: number } | null> {
  const hint = loginHint?.trim() || getSavedDriveEmail();
  if (!clientId.trim() || !hint) return null;
  if (_silentRefreshInFlight) return _silentRefreshInFlight;

  _silentRefreshInFlight = requestDriveAccessToken(clientId, {
    prompt: 'none',
    loginHint: hint,
    timeoutMs: 8000,
  })
    .catch(() => null)
    .finally(() => {
      _silentRefreshInFlight = null;
    });

  return _silentRefreshInFlight;
}

export function revokeDriveAccessToken(token: string): void {
  clearCachedAccessToken();
  clearSavedDriveEmail();
  try {
    window.google?.accounts?.oauth2?.revoke(token);
  } catch {
    // ignore
  }
}
