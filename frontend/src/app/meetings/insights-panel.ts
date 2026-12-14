import {
  Component,
  computed,
  DestroyRef,
  effect,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { MeetingsApi } from '../core/meetings-api';
import { ActionItem, ActionItemUpdate, Insights, Sentiment, Speaker } from '../core/models';

@Component({
  selector: 'app-insights-panel',
  templateUrl: './insights-panel.html',
  styleUrl: './insights-panel.scss',
})
export class InsightsPanel {
  private readonly api = inject(MeetingsApi);
  private readonly destroyRef = inject(DestroyRef);

  readonly meetingId = input.required<string>();
  readonly speakers = input.required<Speaker[]>();
  /** Bumped by the parent when speaker names change, so owners refresh. */
  readonly revision = input(0);
  readonly seek = output<number>();
  readonly renameSpeaker = output<{ speaker: Speaker; name: string }>();

  protected readonly insights = signal<Insights | null>(null);
  protected readonly busy = signal(false);
  private pollTimer: ReturnType<typeof setTimeout> | undefined;

  protected readonly data = computed(() => this.insights()?.data ?? null);
  protected readonly status = computed(() => this.insights()?.status ?? 'pending');
  protected readonly openCount = computed(
    () => this.insights()?.action_items.filter((a) => a.status === 'open').length ?? 0,
  );
  private readonly byLabel = computed(() => {
    const map = new Map<string, Speaker>();
    for (const s of this.speakers()) map.set(s.label, s);
    return map;
  });
  /** Name suggestions for speakers the user has not named yet. */
  protected readonly suggestions = computed(() =>
    (this.data()?.speaker_names ?? []).filter((g) => {
      const sp = this.byLabel().get(g.speaker);
      return sp && !sp.display_name;
    }),
  );

  constructor() {
    effect(() => {
      this.revision();
      this.load(this.meetingId());
    });
    this.destroyRef.onDestroy(() => clearTimeout(this.pollTimer));
  }

  private load(id: string): void {
    clearTimeout(this.pollTimer);
    this.api.insights(id).subscribe((ins) => {
      this.insights.set(ins);
      if (ins.status === 'pending' || ins.status === 'processing') {
        this.pollTimer = setTimeout(() => this.load(id), 3000);
      }
    });
  }

  speakerName(label: string): string {
    const sp = this.byLabel().get(label);
    return sp ? sp.display_name || sp.label : label;
  }

  speakerFor(label: string): Speaker | undefined {
    return this.byLabel().get(label);
  }

  sentimentClass(s: Sentiment): string {
    return `sentiment ${s}`;
  }

  regenerate(): void {
    this.busy.set(true);
    this.api.regenerateInsights(this.meetingId()).subscribe({
      next: () => {
        this.busy.set(false);
        this.load(this.meetingId());
      },
      error: () => this.busy.set(false),
    });
  }

  private patch(item: ActionItem, body: ActionItemUpdate): void {
    this.api.updateActionItem(this.meetingId(), item.id, body).subscribe((updated) => {
      const cur = this.insights();
      if (!cur) return;
      this.insights.set({
        ...cur,
        action_items: cur.action_items.map((a) => (a.id === updated.id ? updated : a)),
      });
    });
  }

  toggleDone(item: ActionItem): void {
    this.patch(item, { status: item.status === 'done' ? 'open' : 'done' });
  }

  setOwner(item: ActionItem, speakerId: string): void {
    this.patch(item, speakerId ? { owner_speaker_id: speakerId } : { clear_owner: true });
  }

  setDeadline(item: ActionItem, value: string): void {
    this.patch(item, value ? { deadline_date: value } : { clear_deadline: true });
  }

  minutesUrl(format: 'pdf' | 'docx' | 'md'): string {
    return this.api.minutesUrl(this.meetingId(), format);
  }
}
