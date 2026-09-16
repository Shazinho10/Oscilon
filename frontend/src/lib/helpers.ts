/** A unique id for each message. React needs one per list item. */
export function uid(): string {
  return Math.random().toString(36).slice(2, 10);
}

/** Pause inside an async function: `await wait(400)`. */
export function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** 51 -> "0:51",  75 -> "1:15" */
export function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

/** Cut long text down for the chat bubble. */
export function shorten(text: string, max = 180): string {
  return text.length > max ? text.slice(0, max) + '…' : text;
}

/** True if the first message is too thin to treat as a full brief. */
export function isShortPrompt(text: string): boolean {
  const trimmed = text.trim();
  return trimmed.length < 80 && !trimmed.includes('\n');
}

/** True if the person asked their computer to reduce animation. */
export const prefersReducedMotion =
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;
