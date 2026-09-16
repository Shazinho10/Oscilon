/* ---------------------------------------------------------------
   Talks to src/oscilon/api/routes.py — the bridge that runs the
   real `oscilon "<prompt>"` CLI and reports back on it.
   Field names here match the bridge's pydantic models exactly.
   --------------------------------------------------------------- */

export interface CreateJobOptions {
  chatId: string,
  prompt: string;
  voiceover: boolean;
  visualReview?: boolean;
  quality?: 'l' | 'm' | 'h' | 'k';
  maxDurationSeconds?: number;
}

export interface JobVideo {
  url: string;
  scene_name: string;
  duration_seconds: number;
}

/** Mirrors the bridge's JobStatusResponse. `status` is either one of
 *  Oscilon's real JobStatus values, or one of the bridge's own
 *  "the CLI hasn't gotten that far yet" states below. */
export type BridgeStatus =
  | 'starting'
  | 'crashed'
  | 'queued'
  | 'generating'
  | 'reviewing_code'
  | 'rendering_preview'
  | 'reviewing_visuals'
  | 'rendering_final'
  | 'completed'
  | 'failed';

export interface JobStatusResponse {
  bridge_id: string;
  oscilon_job_id: string | null;
  status: BridgeStatus;
  error: string | null;
  video: JobVideo | null;
}

async function asJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(body || `Request failed: ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export function createJob(opts: CreateJobOptions): Promise<{ bridge_id: string }> {
  return fetch('/api/oscilon/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      chat_id: opts.chatId,
      prompt: opts.prompt,
      voiceover: opts.voiceover,
      visual_review: opts.visualReview ?? false,
      quality: opts.quality ?? 'h',
      max_duration_seconds: opts.maxDurationSeconds ?? 90,
    }),
  }).then((res) => asJson(res));
}

export function getJob(bridgeId: string): Promise<JobStatusResponse> {
  return fetch(`/api/oscilon/jobs/${bridgeId}`).then((res) => asJson(res));
}

/* 
---------------------------------------------------------------
  History & Chat Session API
--------------------------------------------------------------- 
   */

export interface ChatRecord {
id: string,
title: string,
updated_at: string
}

export interface ChatSessionResponse {
chat: ChatRecord,
messages: any[]
}

export function createChat(title: string) {
  return fetch('/api/oscilon/chats', {
    method: "POST",
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ title })
  }).then(asJson)
}

export function listChats() {
  return fetch('api/oscilon/chats').then(asJson)
}

export function getChatSession(chatId: string) {
  return fetch(`/api/oscilon/chats/${chatId}`).then(asJson)
}

export function deleteChatSession(chatId: string) {
  return fetch(`/api/oscilon/chats/${chatId}`, {
      method: "DELETE"
    }
  )
}