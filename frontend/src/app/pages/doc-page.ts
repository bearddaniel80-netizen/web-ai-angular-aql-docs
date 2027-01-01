import { Component } from '@angular/core';

import { Carousel } from '../carousel/carousel';
import { DOC_MENU } from '../carousel/menu-models';
import { HtmlFragment } from '../views/html-fragment';

@Component({
  selector: 'app-documentation-page',
  imports: [Carousel, HtmlFragment],
  template: `
    <app-carousel [menuItems]="menu">
      <ng-template let-data><app-html-fragment [data]="data" /></ng-template>
    </app-carousel>
  `,
  styles: `
    :host { display: block; }

    /* make the carousel buttons look like buttons */
    :host ::ng-deep app-carousel button {
      margin: 4px;
      min-height: 36px;
      padding: 0 16px;
      border: 1px solid var(--mat-sys-outline, #79747e);
      border-radius: 18px;
      background: var(--mat-sys-secondary-container, #e8def8);
      color: var(--mat-sys-on-secondary-container, #1d192b);
      cursor: pointer;
    }
    :host ::ng-deep app-carousel button:disabled {
      opacity: 0.5;
      cursor: default;
    }
  `,
})
export class DocumentationPage {
  protected readonly menu = DOC_MENU;
}
