import { HttpClient, HttpEvent } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { ActionItem, ActionItemUpdate, Insights, Meeting, Speaker, Transcript } from './models';

@Injectable({ providedIn: 'root' })
export class MeetingsApi {
  private readonly http = inject(HttpClient);
  private readonly base = '/api/meetings';

  list(): Observable<Meeting[]> {
    return this.http.get<Meeting[]>(this.base);
  }

  get(id: string): Observable<Meeting> {
    return this.http.get<Meeting>(`${this.base}/${id}`);
  }

  upload(file: File, title?: string, meetingDate?: string): Observable<HttpEvent<Meeting>> {
    const form = new FormData();
    form.append('file', file);
    if (title) form.append('title', title);
    if (meetingDate) form.append('meeting_date', meetingDate);
    return this.http.post<Meeting>(this.base, form, { reportProgress: true, observe: 'events' });
  }

  transcript(id: string): Observable<Transcript> {
    return this.http.get<Transcript>(`${this.base}/${id}/transcript`);
  }

  renameSpeaker(meetingId: string, speakerId: string, displayName: string): Observable<Speaker> {
    return this.http.patch<Speaker>(`${this.base}/${meetingId}/speakers/${speakerId}`, {
      display_name: displayName,
    });
  }

  reprocess(id: string): Observable<Meeting> {
    return this.http.post<Meeting>(`${this.base}/${id}/reprocess`, {});
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/${id}`);
  }

  insights(id: string): Observable<Insights> {
    return this.http.get<Insights>(`${this.base}/${id}/insights`);
  }

  regenerateInsights(id: string): Observable<Insights> {
    return this.http.post<Insights>(`${this.base}/${id}/insights`, {});
  }

  updateActionItem(id: string, itemId: string, body: ActionItemUpdate): Observable<ActionItem> {
    return this.http.patch<ActionItem>(`${this.base}/${id}/action-items/${itemId}`, body);
  }

  minutesUrl(id: string, format: 'pdf' | 'docx' | 'md', transcript = false): string {
    return `${this.base}/${id}/minutes?format=${format}&transcript=${transcript}`;
  }

  audioUrl(id: string): string {
    return `${this.base}/${id}/audio`;
  }
}
