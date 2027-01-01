import type { NavModel } from './navigation/navigation';

export const appNavigation: NavModel = {
  label: 'Main navigation',

  items: [
    { id: 'home', label: 'Home', href: '/home' },
    { id: 'language', label: 'Quick Start', href: '/language' },
    { id: 'sample', label: 'Samples', href: '/samples' },
  ],
};

export const askNavigation: NavModel = {
  ...appNavigation,
  items: [...appNavigation.items, { id: 'ask', label: 'Ask', href: '/ask' }],
};

export const adminNavigation: NavModel = {
  ...askNavigation,
  items: [...askNavigation.items, { id: 'admin', label: 'Admin', href: '/admin' }],
};
