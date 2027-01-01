import { HttpClient } from '@angular/common/http';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { firstValueFrom } from 'rxjs';

import { errorMessage } from '../api/api-client';
import { DynamicTable } from '../dynamic-table/dynamic-table';
import type { QueryResults } from '../models';
import { SpeechTextboxComponent } from '../speech-textbox/speech-textbox';

interface AskResponse {
  answer: string;
  sources: string[];
  citations?: { exact_quote: string; source_id: string }[];
}

@Component({
  selector: 'app-ask-page',
  imports: [DynamicTable, MatButtonModule, SpeechTextboxComponent],
  template: `
    <app-speech-textbox label="Ask about AQL" [(value)]="question" />
    @if (modelStatus()) {
      <p role="status">{{ modelStatus() }}</p>
    }
    <button
      matButton="filled"
      type="button"
      [disabled]="!modelsReady() || loading() || !question().trim()"
      (click)="ask()"
    >
      {{ loading() ? 'Asking…' : 'Ask' }}
    </button>

    <div aria-live="polite">
      @if (error()) {
        <p>{{ error() }}</p>
      } @else if (result(); as r) {
        <p style="white-space: pre-wrap">{{ r.answer }}</p>
        @for (c of r.citations; track $index) {
          <blockquote>“{{ c.exact_quote }}” <small>{{ c.source_id }}</small></blockquote>
        }
        @if (r.sources.length) {
          <small>Sources: {{ r.sources.join(', ') }}</small>
        }
      }
    </div>

    @if (historyError()) {
      <p>{{ historyError() }}</p>
    } @else if (history(); as h) {
      <button matButton="outlined" type="button"
        [disabled]="clearing() || !h.results.length" (click)="clearHistory()">
        {{ clearing() ? 'Clearing…' : 'Clear' }}
      </button>
      <app-dynamic-table caption="Search History" [columns]="h.columns" [rows]="h.results" />
    }
  `,
  styles: `
    :host { display: block; }

    /* speech box follows the window width */
    app-speech-textbox { display: block; width: 100%; }
    :host ::ng-deep app-speech-textbox > * { max-width: 100%; }
    :host ::ng-deep app-speech-textbox :is(mat-form-field, textarea, input) {
      width: 100%;
      box-sizing: border-box;
    }

    /* make the speech buttons look like buttons */
:host ::ng-deep app-speech-textbox button {
  margin: 4px;
  width: 40px;
  height: 40px;
  padding: 8px;
  border: 1px solid var(--mat-sys-outline, #79747e);
  border-radius: 50%;
  background: var(--mat-sys-secondary-container, #e8def8);
  color: var(--mat-sys-on-secondary-container, #1d192b);
  cursor: pointer;
}
    :host ::ng-deep app-speech-textbox button:disabled {
      opacity: 0.5;
      cursor: default;
    }
  `,
})
export class AskPage implements OnInit {
  private readonly http = inject(HttpClient);
  protected readonly modelsReady = signal(false);
  protected readonly modelStatus = signal('Checking the AI models…');
  private statusTimer?: ReturnType<typeof setTimeout>;
  private destroyed = false;
  protected readonly question = signal('');
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly result = signal<AskResponse | null>(null);

  protected readonly history = signal<QueryResults | null>(null);
  protected readonly historyError = signal('');

  protected readonly clearing = signal(false);

  private readonly destroyRef = inject(DestroyRef);

  ngOnInit(): void {
    void this.loadHistory();
    void this.checkModels();
    this.destroyRef.onDestroy(() => {
      this.destroyed = true;
      clearTimeout(this.statusTimer);
    });
  }

  private async checkModels(): Promise<void> {
    try {
      const s = await firstValueFrom(
        this.http.get<{ ready: boolean; missing: string[] }>('/api/rag/status'),
      );
      this.modelsReady.set(s.ready);
      this.modelStatus.set(
        s.ready ? '' : `Model download in progress. Waiting for: ${s.missing.join(', ')}`,
      );
    } catch {
      this.modelStatus.set('Waiting for the AI service to start…');
    }
    if (!this.modelsReady() && !this.destroyed) {
      this.statusTimer = setTimeout(() => void this.checkModels(), 5000);
    }
  }
  private async loadHistory(): Promise<void> {
    try {
      this.history.set(await firstValueFrom(this.http.get<QueryResults>('/api/rag/history')));
      this.historyError.set('');
    } catch (error) {
      this.historyError.set(errorMessage(error));
    }
  }

  protected async clearHistory(): Promise<void> {
    if (!confirm('Clear the search history?')) return;

    this.clearing.set(true);
    try {
      await firstValueFrom(this.http.delete('/api/rag/history'));
      await this.loadHistory();
    } catch (error) {
      this.historyError.set(errorMessage(error));
    } finally {
      this.clearing.set(false);
    }
  }

  protected async ask(): Promise<void> {
    const question = this.question().trim();
    if (!question || this.loading()) return;

    this.loading.set(true);
    this.error.set('');
    this.result.set(null);
    try {
      this.result.set(
        await firstValueFrom(
          this.http.post<AskResponse>('/api/rag/ask', { question }),
        ),
      );
    } catch (error) {
      this.error.set(errorMessage(error));
    } finally {
      this.loading.set(false);
      void this.loadHistory();
    }
  }
}
