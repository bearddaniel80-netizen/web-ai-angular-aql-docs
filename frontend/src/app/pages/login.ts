import { Component, DestroyRef, computed, inject, output, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { Router } from '@angular/router';
import { AuthService } from '../auth.service';

export interface Credentials {
  username: string;
  password: string;
}

const COOKIE_NAME = 'rememberedUsername';
const COOKIE_SECONDS = 10 * 60;
const LOCKOUT_KEY = 'loginLockedUntil';
const LOCKOUT_MS = 2 * 60 * 1000;

@Component({
  selector: 'app-login',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatCheckboxModule,
    MatFormFieldModule,
    MatInputModule,
    MatSlideToggleModule,
  ],
  templateUrl: './login.html',
  styleUrl: './login.scss',
})
export class Login {
  private readonly fb = inject(NonNullableFormBuilder);

  readonly signIn = output<Credentials>();
  readonly showPassword = signal(false);
  private readonly savedUsername = this.readCookie();
  readonly form = this.fb.group({
    username: [this.savedUsername, Validators.required],
    password: ['', Validators.required],
    rememberMe: [this.savedUsername !== ''],
  });

  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private timer?: ReturnType<typeof setInterval>;

  readonly secondsLeft = signal(0);
  readonly locked = computed(() => this.secondsLeft() > 0);
  readonly countdown = computed(() => {
    const s = this.secondsLeft();
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  });
  readonly busy = signal(false);
  readonly error = signal('');

  constructor() {
    inject(DestroyRef).onDestroy(() => clearInterval(this.timer));
    // Resume a lockout that was running before a page reload.
    const until = Number(localStorage.getItem(LOCKOUT_KEY));
    if (until > Date.now()) this.startCountdown(until);
  }

  async submit(): Promise<void> {
    if (this.locked() || this.busy()) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const { username, password, rememberMe } = this.form.getRawValue();

    this.error.set('');
    this.busy.set(true);
    try {
      if (!(await this.auth.login(username, password))) {
        this.lockOut();
        return;
      }
    } catch {
      this.error.set('Could not reach the server. Try again.');
      return;
    } finally {
      this.busy.set(false);
    }

    // Max-Age=0 deletes the cookie when the box is unchecked.
    this.writeCookie(username, rememberMe ? COOKIE_SECONDS : 0);
    this.signIn.emit({ username, password });
    await this.router.navigateByUrl(this.auth.landingPath());
  }

  private lockOut(): void {
    const until = Date.now() + LOCKOUT_MS;
    localStorage.setItem(LOCKOUT_KEY, String(until));
    this.form.controls.password.reset();
    this.startCountdown(until);
  }

  private startCountdown(until: number): void {
    // Compute from the end time so throttled background tabs stay accurate.
    const tick = () => {
      const left = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      this.secondsLeft.set(left);
      if (left === 0) {
        clearInterval(this.timer);
        localStorage.removeItem(LOCKOUT_KEY);
        this.form.enable();
      }
    };
    clearInterval(this.timer);
    this.form.disable();
    this.timer = setInterval(tick, 250);
    tick();
  }

  private readCookie(): string {
    const prefix = `${COOKIE_NAME}=`;
    const entry = document.cookie.split('; ').find((c) => c.startsWith(prefix));
    return entry ? decodeURIComponent(entry.slice(prefix.length)) : '';
  }

  private writeCookie(value: string, maxAge: number): void {
    const secure = location.protocol === 'https:' ? '; Secure' : '';
    document.cookie =
      `${COOKIE_NAME}=${encodeURIComponent(value)}; Max-Age=${maxAge}; Path=/; SameSite=Strict${secure}`;
  }
}
