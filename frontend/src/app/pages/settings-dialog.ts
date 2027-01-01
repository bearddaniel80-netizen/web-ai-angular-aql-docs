import { Component, inject } from '@angular/core';
import { Router } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialogModule, MatDialogRef } from '@angular/material/dialog';

import { AuthService } from '../auth.service';

@Component({
  selector: 'app-settings-dialog',
  imports: [MatButtonModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title>Settings</h2>
    <mat-dialog-content>
      <dl>
        <dt>User ID</dt>
        <dd>{{ auth.getUsername() }}</dd>
        <dt>Scope</dt>
        <dd>{{ auth.getScopeLabel() }}</dd>
      </dl>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton type="button" mat-dialog-close>Close</button>
      <button matButton="filled" type="button" (click)="logout()">Log out</button>
    </mat-dialog-actions>
  `,
  styles: `
    dt { font-weight: 500; }
    dd { margin: 0 0 12px; }
  `,
})
export class SettingsDialog {
  protected readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly ref = inject(MatDialogRef<SettingsDialog>);

  protected async logout(): Promise<void> {
    this.ref.close();
    await this.auth.logout();
    await this.router.navigate(['/login']);
  }
}