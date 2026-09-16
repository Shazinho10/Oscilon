import type { FlowNode } from '../types';

/** The steps drawn in the right-hand rail, in order. */
export const NODES: FlowNode[] = [
  { id: 'topic', label: 'Topic', kind: 'u', hint: 'You type' },
  { id: 'voice', label: 'Voice over', kind: 'u', hint: 'Toggle before you send' },
  { id: 'video', label: 'Video', kind: 'o', hint: 'Directing → reviewing → rendering' },
  { id: 'refine', label: 'Done', kind: 'u', hint: 'Download or restart' },
];
