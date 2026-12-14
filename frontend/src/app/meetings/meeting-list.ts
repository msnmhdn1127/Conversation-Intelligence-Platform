import { HttpEventType } from '@angular/common/http';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { MeetingsApi } from '../core/meetings-api';
import { Meeting } from '../core/models';
import { formatClock } from '../core/format';

const ACCEPT =
  '.wav,.mp3,.m4a,.aac,.flac,.ogg,.opus,.wma,.webm,.mp4,.mov,.mkv,.avi,.m4v,audio/*,video/*';

@Component({
  selector: 'app-meeting-list',
  imports: [RouterLink, DatePipe],
  templateUrl: './meeting-list.html',
  styleUrl: './meeting-list.scss',
})
export class MeetingList implements OnInit {
  private readonly api = inject(MeetingsApi);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly accept = ACCEPT;
  protected readonly meetings = signal<Meeting[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly file = signal<File | null>(null);
  protected readonly title = signal('');
  protected readonly meetingDate = signal(new Date().toISOString().slice(0, 10));
  protected readonly progress = signal<number | null>(null);
  protected readonly dragging = signal(false);
  protected readonly clock = formatClock;
  private pollTimer: ReturnType<typeof setTimeout> | undefined;

  ngOnInit(): void {
    this.refresh();
    this.destroyRef.onDestroy(() => clearTimeout(this.pollTimer));
  }

  refresh(): void {
    this.api.list().subscribe({
      next: (rows) => {
        this.meetings.set(rows);
        this.loading.set(false);
        this.schedulePoll(rows);
      },
      error: () => {
        this.loading.set(false);
        this.error.set('Could not reach the API. Is the backend running on port 8000?');
      },
    });
  }

  /** Poll while anything is still being processed. */
  private schedulePoll(rows: Meeting[]): void {
    clearTimeout(this.pollTimer);
    if (rows.some((m) => m.status === 'uploaded' || m.status === 'processing')) {
      this.pollTimer = setTimeout(() => this.refresh(), 3000);
    }
  }

  onFileInput(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.pick(input.files?.[0] ?? null);
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(false);
    this.pick(event.dataTransfer?.files?.[0] ?? null);
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(true);
  }

  private pick(file: File | null): void {
    this.file.set(file);
    if (file && !this.title()) this.title.set(file.name.replace(/\.[^.]+$/, ''));
  }

  upload(): void {
    const file = this.file();
    if (!file) return;
    this.error.set(null);
    this.progress.set(0);
    this.api.upload(file, this.title() || undefined, this.meetingDate() || undefined).subscribe({
      next: (event) => {
        if (event.type === HttpEventType.UploadProgress && event.total) {
          this.progress.set(Math.round((100 * event.loaded) / event.total));
        } else if (event.type === HttpEventType.Response) {
          this.progress.set(null);
          this.file.set(null);
          this.title.set('');
          this.refresh();
        }
      },
      error: (err) => {
        this.progress.set(null);
        this.error.set(err?.error?.detail ?? 'Upload failed.');
      },
    });
  }

  remove(meeting: Meeting, event: Event): void {
    event.preventDefault();
    event.stopPropagation();
    if (!confirm(`Delete "${meeting.title}"? This removes its audio and transcript.`)) return;
    this.api.delete(meeting.id).subscribe(() => this.refresh());
  }
}
