import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Insights, Speaker } from '../core/models';
import { InsightsPanel } from './insights-panel';

const speakers: Speaker[] = [
  { id: 's0', label: 'SPEAKER_00', display_name: 'Ali' },
  { id: 's1', label: 'SPEAKER_01', display_name: null },
];

const insights: Insights = {
  status: 'completed',
  error: null,
  model: 'claude-opus-5-5',
  created_at: '2026-12-14T00:00:00Z',
  data: {
    title: 'Kickoff',
    summary: 'The team agreed to start.',
    key_points: ['Start now'],
    topics: [{ title: 'Start', summary: 'Agreed', start_segment: 0 }],
    decisions: [{ text: 'Start the project.', decided_by: ['SPEAKER_00'], segment: 0 }],
    open_questions: [],
    overall_sentiment: 'positive',
    overall_sentiment_score: 0.7,
    speaker_sentiment: [],
    speaker_names: [{ speaker: 'SPEAKER_01', name: 'Dana', evidence: 'seg 1' }],
  },
  action_items: [
    {
      id: 'a1',
      idx: 0,
      task: 'Send the agenda',
      owner_speaker_id: 's0',
      owner_name: null,
      owner: 'Ali',
      deadline_text: 'by Friday',
      deadline_date: '2026-12-18',
      priority: 'high',
      status: 'open',
      segment_idx: 1,
    },
  ],
};

describe('InsightsPanel', () => {
  it('renders insights and toggles an action item', async () => {
    TestBed.configureTestingModule({
      imports: [InsightsPanel],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(InsightsPanel);
    fixture.componentRef.setInput('meetingId', 'm1');
    fixture.componentRef.setInput('speakers', speakers);
    fixture.detectChanges();

    http.expectOne('/api/meetings/m1/insights').flush(insights);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('The team agreed to start.');
    expect(el.textContent).toContain('Start the project.');
    expect(el.textContent).toContain('Ali'); // decided_by label resolved to name
    expect(el.textContent).toContain('may be');
    expect(el.textContent).toContain('1 open');

    (el.querySelector('input[type=checkbox]') as HTMLInputElement).click();
    const req = http.expectOne('/api/meetings/m1/action-items/a1');
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ status: 'done' });
    req.flush({ ...insights.action_items[0], status: 'done' });
    await fixture.whenStable();
    expect(el.textContent).toContain('0 open');
    http.verify();
  });
});
