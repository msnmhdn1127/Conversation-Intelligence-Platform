import { Component } from '@angular/core';
import { RouterLink, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink],
  template: `
    <header class="topbar">
      <a routerLink="/meetings" class="brand">Conversation Intelligence</a>
    </header>
    <main class="page"><router-outlet /></main>
  `,
  styleUrl: './app.scss',
})
export class App {}
