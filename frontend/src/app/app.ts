import { Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatDialog } from '@angular/material/dialog';
import { NavigationEnd, Router, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { adminNavigation, appNavigation, askNavigation } from './app-navigation';
import { AuthService } from './auth.service';
import { Navigation, NavModel } from './navigation/navigation';
import { SettingsDialog } from './pages/settings-dialog';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, Navigation],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private readonly auth = inject(AuthService);
  private readonly dialog = inject(MatDialog);

  protected readonly showChrome = toSignal(
    inject(Router).events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map((event) => !event.urlAfterRedirects.startsWith('/login')),
    ),
    { initialValue: false },
  );

  protected readonly navigation = computed<NavModel>(() => {
    const base = this.auth.isAdmin()
      ? adminNavigation
      : this.auth.canAsk()
        ? askNavigation
        : appNavigation;
    return {
      ...base,
      items: [
        ...base.items,
        {
          id: 'settings',
          label: 'Settings',
          visible: this.auth.isAuthenticated(),
          action: () => void this.dialog.open(SettingsDialog, { width: '360px' }),
        },
      ],
    };
  });
}
