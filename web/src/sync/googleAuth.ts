const LS_CLIENT_ID_KEY = 'archboard_web_oauth_client_id';
const SS_TOKEN_KEY = 'archboard_web_access_token';
const SS_TOKEN_EXP_KEY = 'archboard_web_access_token_exp';

export const DRIVE_FILE_SCOPE = 'https://www.googleapis.com/auth/drive.file';

// Public Google Web OAuth Client ID (same GCP project as ArchBoard Desktop -> shares drive.file boards)
export const DEFAULT_WEB_CLIENT_ID =
  '87741038366-j17vaturhol10glksdk97lj8ib7i75fr.apps.googleusercontent.com';

interface TokenResponse {
  access_token?: string;
  expires_in?: number;
  error?: string;
  error_description?: string;
}

interface TokenClient {
  requestAccessToken: (overrideConfig?: { prompt?: string }) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2?: {
          initTokenClient: (cfg: {
            client_id: string;
            scope: string;
            callback: (resp: TokenResponse) => void;
            error_callback?: (err: { type?: string; message?: string }) => void;
          }) => TokenClient;
          revoke: (token: string, done?: () => void) => void;
        };
      };
    };
  }
}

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

export function getCachedAccessToken(): string | null {
  try {
    const token = sessionStorage.getItem(SS_TOKEN_KEY);
    const exp = Number(sessionStorage.getItem(SS_TOKEN_EXP_KEY) || '0');
    if (token && Date.now() < exp - 60_000) {
      return token;
    }
    return null;
  } catch {
    return null;
  }
}

export function clearCachedAccessToken(): void {
  try {
    sessionStorage.removeItem(SS_TOKEN_KEY);
    sessionStorage.removeItem(SS_TOKEN_EXP_KEY);
  } catch {
    // ignore
  }
}

export async function requestDriveAccessToken(
  clientId: string,
  opts?: { prompt?: '' | 'consent' | 'select_account' },
): Promise<string> {
  const cid = clientId.trim();
  if (!cid) {
    throw new Error('Missing Google Web OAuth Client ID. Open Settings -> Google Drive to configure it.');
  }
  await loadGisScript();
  const oauth2 = window.google?.accounts?.oauth2;
  if (!oauth2) {
    throw new Error('Google Identity Services failed to initialize.');
  }

  return new Promise<string>((resolve, reject) => {
    const client = oauth2.initTokenClient({
      client_id: cid,
      scope: DRIVE_FILE_SCOPE,
      callback: (resp: TokenResponse) => {
        if (resp.error || !resp.access_token) {
          reject(new Error(resp.error_description || resp.error || 'Google sign-in was cancelled.'));
          return;
        }
        const expiresIn = Number(resp.expires_in || 3500);
        try {
          sessionStorage.setItem(SS_TOKEN_KEY, resp.access_token);
          sessionStorage.setItem(SS_TOKEN_EXP_KEY, String(Date.now() + expiresIn * 1000));
        } catch {
          // ignore
        }
        resolve(resp.access_token);
      },
      error_callback: (err) => {
        reject(new Error(err.message || err.type || 'Google sign-in popup blocked or closed.'));
      },
    });
    client.requestAccessToken({ prompt: opts?.prompt ?? 'select_account' });
  });
}

export function revokeDriveAccessToken(token: string): void {
  clearCachedAccessToken();
  try {
    window.google?.accounts?.oauth2?.revoke(token);
  } catch {
    // ignore
  }
}
