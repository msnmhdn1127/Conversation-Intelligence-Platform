export type MeetingStatus = 'uploaded' | 'processing' | 'completed' | 'failed';

export interface Meeting {
  id: string;
  title: string;
  original_filename: string;
  status: MeetingStatus;
  language: string | null;
  duration_s: number | null;
  timings: Record<string, number | null> | null;
  error: string | null;
  meeting_date: string | null;
  insights_status: InsightsStatus;
  insights_error: string | null;
  created_at: string;
}

export interface Speaker {
  id: string;
  label: string;
  display_name: string | null;
}

export interface TranscriptSegment {
  id: string;
  idx: number;
  start: number;
  end: number;
  text: string;
  speaker_id: string | null;
  speaker: string | null;
}

export interface Transcript {
  meeting: Meeting;
  speakers: Speaker[];
  segments: TranscriptSegment[];
}

export type InsightsStatus = 'pending' | 'processing' | 'completed' | 'failed' | 'skipped';
export type Sentiment = 'positive' | 'neutral' | 'negative' | 'mixed';

export interface MeetingInsightsData {
  title: string;
  summary: string;
  key_points: string[];
  topics: { title: string; summary: string; start_segment: number }[];
  decisions: { text: string; decided_by: string[]; segment: number }[];
  open_questions: string[];
  overall_sentiment: Sentiment;
  overall_sentiment_score: number;
  speaker_sentiment: { speaker: string; sentiment: Sentiment; score: number; note: string }[];
  speaker_names: { speaker: string; name: string; evidence: string }[];
}

export interface ActionItem {
  id: string;
  idx: number;
  task: string;
  owner_speaker_id: string | null;
  owner_name: string | null;
  owner: string | null;
  deadline_text: string | null;
  deadline_date: string | null;
  priority: 'high' | 'medium' | 'low';
  status: 'open' | 'done';
  segment_idx: number | null;
}

export interface Insights {
  status: InsightsStatus;
  error: string | null;
  model: string | null;
  created_at: string | null;
  data: MeetingInsightsData | null;
  action_items: ActionItem[];
}

export interface ActionItemUpdate {
  task?: string;
  status?: 'open' | 'done';
  owner_speaker_id?: string;
  owner_name?: string;
  deadline_date?: string;
  clear_deadline?: boolean;
  clear_owner?: boolean;
}
