import { inject } from '@angular/core';
import { ResolveFn, Routes } from '@angular/router';
import { catchError, of } from 'rxjs';

import { ApiClient, errorMessage } from './api/api-client';
import { adminGuard, askGuard, authGuard, guestOnlyGuard } from './auth.guard';
import { AdminPage } from './pages/admin-page';
import { AskPage } from './pages/ask-page';
import { DocumentationPage } from './pages/doc-page';
import { Login } from './pages/login';
import { HtmlFragment } from './views/html-fragment';

const title = 'AQL Docs';
const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

const remoteHtml =
  (endpoint: string): ResolveFn<string> =>
  () =>
    inject(ApiClient)
      .fetchResource<string>(endpoint)
      .pipe(
        catchError((error) =>
          of(`<p role="alert">Error: ${escapeHtml(errorMessage(error))}</p>`),
        ),
      );

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'login' },
  {
    path: 'login',
    title: 'Sign in',
    component: Login,
    canActivate: [guestOnlyGuard],
  },
  {
    path: 'home',
    title,
    component: HtmlFragment,
    canActivate: [authGuard],
    resolve: { data: remoteHtml('/api/getting-started') },
  },
  {
    path: 'language',
    title,
    component: HtmlFragment,
    canActivate: [authGuard],
    resolve: { data: remoteHtml('/api/query-language') },
  },
  {
    path: 'samples',
    title,
    component: DocumentationPage,
    canActivate: [authGuard],
  },
  {
    path: 'ask',
    title: 'Ask',
    component: AskPage,
    canActivate: [askGuard],
  },
  {
    path: 'admin',
    title: 'Admin',
    component: AdminPage,
    canActivate: [adminGuard],
  },
  { path: '**', redirectTo: 'login' },
];
