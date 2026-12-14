import { HttpClient, HttpEvent } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { Meeting, Speaker, Transcript } from './models';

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

  upload(file: File, title?: string): Observable<HttpEvent<Meeting>> {
    const form = new FormData();
    form.append('file', file);
    if (title) form.append('title', title);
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

  audioUrl(id: string): string {
    return `${this.base}/${id}/audio`;
  }
}
