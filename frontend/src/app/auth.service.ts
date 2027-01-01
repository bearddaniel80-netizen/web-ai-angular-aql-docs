import { Injectable, computed, signal } from '@angular/core';

const TOKEN_KEY = 'aql_access_token';
const REFRESH_KEY = 'aql_refresh_token';
const EXPIRES_KEY = 'aql_token_expires';
const LAST_LOGIN_KEY = 'aql_last_login';
const CLIENT_ID = 'aql-web';
const ISSUER =
  (typeof window !== 'undefined' && (window as any).__KEYCLOAK_ISSUER__) ||
  `${window.location.origin}/realms/aql`;
const TOKEN_URL = `${ISSUER}/protocol/openid-connect/token`;
const FULL_SCOPE = 'openid docs:read docs:write';
const READ_SCOPE = 'openid docs:read';
const ASK_USERS = new Set(['dev', 'prod', 'test', 'admin']);
const READ_ONLY_USERS = new Set(['guest', 'prod']);

interface TokenResponse {
  access_token: string;
  refresh_token?: string;
  expires_in: number;
  token_type: string;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly accessToken = signal<string | null>(this.read(TOKEN_KEY));
  private readonly expiresAt = signal<number>(Number(this.read(EXPIRES_KEY) || 0));
  private readonly lastLoginAt = signal<number | null>(this.readLastLogin());

  readonly isAuthenticated = computed(
    () => !!this.accessToken() && Date.now() < this.expiresAt() - 5_000,
  );
  readonly isGuest = computed(() => this.getUsername() === 'guest');
  readonly canAsk = computed(
    () => this.isAuthenticated() && ASK_USERS.has(this.getUsername()),
  );
  readonly isAdmin = computed(() => this.isAuthenticated() && this.getUsername() === 'admin');

  getToken(): string | null {
    return this.isAuthenticated() ? this.accessToken() : null;
  }

  getUsername(): string {
    const token = this.accessToken();
    if (!token) return '';
    try {
      const p = this.decode(token);
      return p['preferred_username'] || p['sub'] || '';
    } catch {
      return '';
    }
  }

  getScopes(): string[] {
    const token = this.accessToken();
    if (!token) return [];
    try {
      const scope = this.decode(token)['scope'];
      return typeof scope === 'string' ? scope.split(/\s+/).filter(Boolean) : [];
    } catch {
      return [];
    }
  }

  getScopeLabel(): string {
    const s = this.getScopes().filter((x) => x !== 'openid');
    return s.length ? s.join(' ') : '—';
  }

  getLastLoginLabel(): string {
    const ms = this.lastLoginAt();
    if (ms == null) return 'Never';
    return new Date(ms).toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    });
  }

  async login(username: string, password: string): Promise<boolean> {
    const scope = READ_ONLY_USERS.has(username) ? READ_SCOPE : FULL_SCOPE;
    return this.tokenRequest({
      grant_type: 'password',
      client_id: CLIENT_ID,
      username,
      password,
      scope,
    });
  }

  async loginAsGuest(): Promise<boolean> {
    return this.login('guest', 'guest');
  }

  async logout(): Promise<void> {
    this.clearTokens();
  }

  landingPath(): string {
    return this.isAdmin() ? '/admin' : '/home';
  }

  private async tokenRequest(params: Record<string, string>): Promise<boolean> {
    const response = await fetch(TOKEN_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams(params),
    });
    if (!response.ok) {
      if (response.status === 401) return false;
      const text = await response.text().catch(() => '');
      throw new Error(`Keycloak token request failed (${response.status}): ${text}`);
    }
    this.storeTokens((await response.json()) as TokenResponse);
    this.markLogin();
    return true;
  }

  private markLogin(): void {
    const now = Date.now();
    try {
      localStorage.setItem(LAST_LOGIN_KEY, String(now));
    } catch {}
    this.lastLoginAt.set(now);
  }

  private readLastLogin(): number | null {
    try {
      const n = Number(localStorage.getItem(LAST_LOGIN_KEY));
      return Number.isFinite(n) && n > 0 ? n : null;
    } catch {
      return null;
    }
  }

  private decode(token: string): Record<string, any> {
    return JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
  }

  private storeTokens(data: TokenResponse): void {
    const expires = Date.now() + data.expires_in * 1000;
    sessionStorage.setItem(TOKEN_KEY, data.access_token);
    sessionStorage.setItem(EXPIRES_KEY, String(expires));
    if (data.refresh_token) sessionStorage.setItem(REFRESH_KEY, data.refresh_token);
    this.accessToken.set(data.access_token);
    this.expiresAt.set(expires);
  }

  private clearTokens(): void {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
    sessionStorage.removeItem(EXPIRES_KEY);
    this.accessToken.set(null);
    this.expiresAt.set(0);
  }

  private read(key: string): string | null {
    try {
      return sessionStorage.getItem(key);
    } catch {
      return null;
    }
  }
}
