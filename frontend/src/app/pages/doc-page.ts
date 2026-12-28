import { HttpClient } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { firstValueFrom } from 'rxjs';

import { errorMessage } from '../api/api-client';
import { Carousel } from '../carousel/carousel';
import { DOC_MENU } from '../carousel/menu-models';
import { SpeechTextboxComponent } from '../speech-textbox/speech-textbox';
import { HtmlFragment } from '../views/html-fragment';

interface AskResponse {
  answer: string;
  sources: string[];
}

@Component({
  selector: 'app-documentation-page',
  imports: [Carousel, HtmlFragment, MatButtonModule, SpeechTextboxComponent],
  template: `
    <app-carousel [menuItems]="menu">
      <ng-template let-data><app-html-fragment [data]="data" /></ng-template>
    </app-carousel>

    <app-speech-textbox label="Ask about AQL" [(value)]="question" />

    <button
      matButton="filled"
      type="button"
      [disabled]="loading() || !question().trim()"
      (click)="ask()"
    >
      {{ loading() ? 'Asking…' : 'Ask' }}
    </button>

    <div aria-live="polite">
      @if (error()) {
        <p>{{ error() }}</p>
      } @else if (result(); as r) {
        <p style="white-space: pre-wrap">{{ r.answer }}</p>
        @if (r.sources.length) {
          <small>Sources: {{ r.sources.join(', ') }}</small>
        }
      }
    </div>
  `,
})
export class DocumentationPage {
  private readonly http = inject(HttpClient);

  protected readonly menu = DOC_MENU;
  protected readonly question = signal('');
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly result = signal<AskResponse | null>(null);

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
    }
  }
}