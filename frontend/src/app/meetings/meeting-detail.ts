import {
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  signal,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { InsightsPanel } from './insights-panel';
import { MeetingsApi } from '../core/meetings-api';
import { Speaker, Transcript, TranscriptSegment } from '../core/models';
import { formatClock, speakerColor } from '../core/format';

@Component({
  selector: 'app-meeting-detail',
  imports: [RouterLink, InsightsPanel],
  templateUrl: './meeting-detail.html',
  styleUrl: './meeting-detail.scss',
})
export class MeetingDetail {
  private readonly api = inject(MeetingsApi);
  private readonly destroyRef = inject(DestroyRef);

  /** Bound from the :id route parameter. */
  readonly id = input.required<string>();

  protected readonly data = signal<Transcript | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly currentTime = signal(0);
  protected readonly filter = signal('');
  protected readonly editing = signal<string | null>(null);
  protected readonly revision = signal(0);
  protected readonly clock = formatClock;
  protected readonly audio = viewChild<ElementRef<HTMLAudioElement>>('audio');
  private pollTimer: ReturnType<typeof setTimeout> | undefined;

  protected readonly meeting = computed(() => this.data()?.meeting ?? null);
  protected readonly audioUrl = computed(() => this.api.audioUrl(this.id()));

  protected readonly speakerIndex = computed(() => {
    const map = new Map<string, number>();
    this.data()?.speakers.forEach((s, i) => map.set(s.id, i));
    return map;
  });

  /** Talk time per speaker, a first taste of the analytics dashboard. */
  protected readonly talkTime = computed(() => {
    const d = this.data();
    if (!d) return [];
    const totals = new Map<string, number>();
    for (const s of d.segments) {
      if (s.speaker_id)
        totals.set(s.speaker_id, (totals.get(s.speaker_id) ?? 0) + (s.end - s.start));
    }
    const all = [...totals.values()].reduce((a, b) => a + b, 0) || 1;
    return d.speakers.map((sp) => ({
      speaker: sp,
      seconds: totals.get(sp.id) ?? 0,
      share: (totals.get(sp.id) ?? 0) / all,
    }));
  });

  protected readonly segments = computed(() => {
    const q = this.filter().trim().toLowerCase();
    const segs = this.data()?.segments ?? [];
    return q ? segs.filter((s) => s.text.toLowerCase().includes(q)) : segs;
  });

  protected readonly activeIdx = computed(() => {
    const t = this.currentTime();
    return this.data()?.segments.find((s) => t >= s.start && t < s.end)?.idx ?? -1;
  });

  constructor() {
    effect(() => this.load(this.id()));
    this.destroyRef.onDestroy(() => clearTimeout(this.pollTimer));
  }

  private load(id: string): void {
    clearTimeout(this.pollTimer);
    this.api.transcript(id).subscribe({
      next: (t) => {
        this.data.set(t);
        if (t.meeting.status === 'uploaded' || t.meeting.status === 'processing') {
          this.pollTimer = setTimeout(() => this.load(id), 3000);
        }
      },
      error: () => this.error.set('Meeting not found.'),
    });
  }

  color(speakerId: string | null): string {
    return speakerId ? speakerColor(this.speakerIndex().get(speakerId) ?? 0) : 'var(--muted)';
  }

  name(sp: Speaker): string {
    return sp.display_name || sp.label;
  }

  seek(seg: TranscriptSegment): void {
    const el = this.audio()?.nativeElement;
    if (!el) return;
    el.currentTime = seg.start;
    void el.play();
  }

  seekIdx(idx: number): void {
    const seg = this.data()?.segments.find((s) => s.idx === idx);
    if (seg) this.seek(seg);
  }

  onTimeUpdate(): void {
    this.currentTime.set(this.audio()?.nativeElement.currentTime ?? 0);
  }

  saveName(sp: Speaker, value: string): void {
    this.editing.set(null);
    const next = value.trim();
    if (next === (sp.display_name ?? '')) return;
    this.api.renameSpeaker(this.id(), sp.id, next).subscribe(() => {
      this.load(this.id());
      this.revision.update((v) => v + 1);
    });
  }

  reprocess(): void {
    this.api.reprocess(this.id()).subscribe(() => this.load(this.id()));
  }
}
