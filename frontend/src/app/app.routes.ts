import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'meetings' },
  {
    path: 'meetings',
    loadComponent: () => import('./meetings/meeting-list').then((m) => m.MeetingList),
    title: 'Meetings',
  },
  {
    path: 'meetings/:id',
    loadComponent: () => import('./meetings/meeting-detail').then((m) => m.MeetingDetail),
    title: 'Meeting',
  },
  { path: '**', redirectTo: 'meetings' },
];
