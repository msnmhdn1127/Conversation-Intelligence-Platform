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
