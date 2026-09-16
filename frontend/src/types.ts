/* ---------------------------------------------------------------
   The shapes of everything in the app.
   Read this file first — it is the vocabulary for all the others.
   --------------------------------------------------------------- */

/** The steps in the flow, in order. */
export type Stage = 'topic' | 'voice' | 'video' | 'refine';

/** Everything a button click can mean. */
export type ChoiceAction = 'voice-yes' | 'voice-no' | 'brief-skip' | 'restart';

export interface ChoiceOption {
  label: string;
  action: ChoiceAction;
  sub?: boolean; // draw it as the quieter, secondary style
}

/** What the finished render looks like, once the real backend has it. */
export interface VideoResult {
  videoUrl: string;
  sceneName: string;
  durationSeconds: number;
}

/* ---------------------------------------------------------------
   A Message is ONE thing in the chat thread.

   Notice each option below has a different `kind`. That word is the
   name tag. Once you write `if (msg.kind === 'video')`, TypeScript
   knows for certain that msg.video exists and msg.text does not.

   This pattern is called a DISCRIMINATED UNION and it is the most
   useful TypeScript idea in this whole app.
   --------------------------------------------------------------- */

export type Message =
  | { id: string; kind: 'user'; text: string; tick?: string }
  | { id: string; kind: 'assistant'; text: string }
  | {
      id: string;
      kind: 'choices';
      options: ChoiceOption[];
      resolved: boolean; // true once clicked — greys the row out
    }
  | {
      id: string;
      kind: 'progress';
      title: string;
      steps: string[];
      active: number; // -1 = not started, steps.length = finished
    }
  | {
      id: string;
      kind: 'video';
      video: VideoResult;
      voiceover: boolean;
      resolved: boolean;
    };

/** One dot in the right-hand flow rail. */
export interface FlowNode {
  id: Stage;
  label: string;
  kind: 'u' | 'o'; // u = you decide (coral), o = Oscilon makes (green)
  hint: string;
}

/** The short summaries shown under each rail node, e.g. voice: "Silent". */
export type FlowValues = Partial<Record<Stage, string>>;

/** Session interface */
export interface ChatSession {
  id: string;
  title: string;
  messages: Message[];
  stage: Stage;
  values: FlowValues;
  updatedAt: number
}