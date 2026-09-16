import { useEffect, useRef, useState } from 'react';
import Sidebar from './components/Sidebar';
import TopBar from './components/TopBar';
import FlowRail from './components/FlowRail';
import Thread from './components/Thread';
import Composer from './components/Composer';
import Toast from './components/Toast';
import { NODES } from './lib/flow';
import { formatTime, isShortPrompt, shorten, uid, wait } from './lib/helpers';
import { createJob, getJob, createChat, listChats, getChatSession, type ChatRecord, deleteChatSession } from './lib/api';
import { activeIndexFor, stepsFor } from './lib/progress';
import type { ChoiceAction, FlowValues, Message, Stage } from './types';

const POLL_MS = 1500;

export default function App() {
  /* ============================================================
     ALL THE MEMORY LIVES HERE.
     Every component below this one is dumb: it gets props, draws
     them, and calls a function when clicked.
     ============================================================ */

  const [messages, setMessages] = useState<Message[]>([]);
  const [stage, setStage] = useState<Stage>('topic');
  const [values, setValues] = useState<FlowValues>({});
  const [title, setTitle] = useState('Untitled video');
  const [started, setStarted] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ChatRecord[]>([])
  const [activeChatId, setActiveChatId] = useState<string | null>(null)

  /* A ref is memory that does NOT redraw the screen when it changes.
     We use one here because the async flow functions below need to read
     the latest values immediately, and state updates arrive later. */
  const flow = useRef({
    chatId: null as string | null,
    topic: '',
    voiceover: false,
    awaitingBrief: false,
  });

  /* The in-flight poll loop, so we can cancel it on restart/unmount. */
  const pollHandle = useRef<ReturnType<typeof setTimeout> | null>(null);

  /* ---------- tiny helpers ---------- */

  // NEVER do messages.push(). React won't notice.
  // Always build a NEW array: [...old, new]
  const push = (msg: Message) => setMessages((prev) => [...prev, msg]);

  const patch = (id: string, change: (msg: Message) => Message) =>
    setMessages((prev) => prev.map((m) => (m.id === id ? change(m) : m)));

  const addUser = (text: string, tick?: string) =>
    push({ id: uid(), kind: 'user', text, tick });

  /** Add an assistant line, then pause roughly as long as it takes to type. */
  async function say(text: string) {
    push({ id: uid(), kind: 'assistant', text });
    await wait(Math.min(2400, text.length * 13 + 250));
  }

  const setValue = (key: Stage, value: string) =>
    setValues((prev) => ({ ...prev, [key]: value }));

  const stopPolling = () => {
    if (pollHandle.current !== null) {
      clearTimeout(pollHandle.current);
      pollHandle.current = null;
    }
  };

  /* ---------- the flow, step by step ---------- */

  async function start(topic: string) {
    try {
      const newChat: any = await createChat(topic)
      flow.current = { chatId: newChat.id, topic, voiceover: false, awaitingBrief: false }
      setSessions((prev: any) => [newChat, ...prev])
      setActiveChatId(newChat.id)
    } catch (error) {
      setStarted(false)
      setToast('failed to start chat session')
      return
    }
    setStarted(true);
    setTitle(topic);
    setValues({ topic: shorten(topic, 22) });
    addUser(topic);
    if (isShortPrompt(topic)) {
      setStage('topic');
      flow.current.awaitingBrief = true;
      await wait(430);
      await say(
        `Got it — ${topic}. Anything we should hit or skip? You can add who it's for, what to show, or what to leave out.`,
      );
      push({
        id: uid(),
        kind: 'choices',
        resolved: false,
        options: [{ label: 'Skip', action: 'brief-skip', sub: true }],
      });
      return;
    }

    await askVoice(topic);
  }

  async function askVoice(topic: string) {
    flow.current.awaitingBrief = false;
    setStage('voice');
    await wait(280);
    await say(`Got it — ${topic}. Do you want a voice over?`);
    push({
      id: uid(),
      kind: 'choices',
      resolved: false,
      options: [
        { label: 'Yes', action: 'voice-yes' },
        { label: 'No', action: 'voice-no' },
      ],
    });
  }

  async function applyBrief(detail: string) {
    const merged = `${flow.current.topic}\n\n${detail}`.trim();
    flow.current.topic = merged;
    flow.current.awaitingBrief = false;
    setTitle(merged);
    setValue('topic', shorten(merged, 22));
    addUser(detail, 'Brief');
    await askVoice(merged);
  }

  async function handleVoice(wantsVoice: boolean) {
    flow.current.voiceover = wantsVoice;
    setValue('voice', wantsVoice ? 'With voice' : 'Silent');
    addUser(wantsVoice ? 'Yes' : 'No', 'Voice over');

    await wait(280);
    await say('Starting your animation now.');
    await runGeneration();
  }

  async function runGeneration() {
    setStage('video');

    const steps = stepsFor();
    const progressId = uid();
    push({ id: progressId, kind: 'progress', title: 'Running Oscilon', steps, active: -1 });

    let bridgeId: string;
    try {
      const created = await createJob({
        chatId: flow.current.chatId as string,
        prompt: flow.current.topic,
        voiceover: flow.current.voiceover,
        visualReview: true,
      });
      bridgeId = created.bridge_id;
    } catch (err) {
      await failGeneration(progressId, describeError(err));
      return;
    }

    pollForCompletion(bridgeId, progressId, steps);
  }

  function pollForCompletion(bridgeId: string, progressId: string, steps: string[]) {
    const tick = async () => {
      let job;
      try {
        job = await getJob(bridgeId);
      } catch (err) {
        await failGeneration(progressId, describeError(err));
        return;
      }

      if (job.status === 'crashed' || job.status === 'failed') {
        await failGeneration(progressId, job.error ?? 'Oscilon failed for an unknown reason.');
        return;
      }

      if (job.status === 'completed' && job.video) {
        patch(progressId, (m) => (m.kind === 'progress' ? { ...m, active: steps.length } : m));
        await wait(200);
        finishVideo(job.video);
        return;
      }

      patch(progressId, (m) =>
        m.kind === 'progress'
          ? { ...m, active: activeIndexFor(job.status) }
          : m,
      );
      pollHandle.current = setTimeout(tick, POLL_MS);
    };

    pollHandle.current = setTimeout(tick, POLL_MS);
  }

  async function failGeneration(progressId: string, error: string) {
    stopPolling();
    patch(progressId, (m) => (m.kind === 'progress' ? { ...m, active: m.steps.length } : m));
    await wait(150);
    await say(`Oscilon hit an error: ${shorten(error, 400)}`);
    console.log('error: ', error)
    push({
      id: uid(),
      kind: 'choices',
      resolved: false,
      options: [{ label: 'Restart', action: 'restart' }],
    });
  }

  function finishVideo(video: { url: string; scene_name: string; duration_seconds: number }) {
    setValue(
      'video',
      `${formatTime(video.duration_seconds)}${flow.current.voiceover ? ' · voiced' : ' · silent'}`,
    );
    setStage('refine');

    push({
      id: uid(),
      kind: 'video',
      video: {
        videoUrl: video.url,
        sceneName: video.scene_name,
        durationSeconds: video.duration_seconds,
      },
      voiceover: flow.current.voiceover,
      resolved: false,
    });
  }

  async function runAgain(videoId: string) {
    patch(videoId, (m) => (m.kind === 'video' ? { ...m, resolved: true } : m));
    addUser('Run again', 'Refine');
    await wait(200);
    await say('Kicking off a fresh run with the same prompt and settings.');
    await runGeneration();
  }

  /* ---------- one place where every button lands ---------- */

  async function handleChoice(messageId: string, action: ChoiceAction) {
    // Grey out the row that was just clicked so it can't fire twice.
    patch(messageId, (m) => (m.kind === 'choices' ? { ...m, resolved: true } : m));

    switch (action) {
      case 'voice-yes':
        return handleVoice(true);
      case 'voice-no':
        return handleVoice(false);
      case 'brief-skip':
        flow.current.awaitingBrief = false;
        addUser('Skip', 'Brief');
        return askVoice(flow.current.topic);
      case 'restart':
        return reset();
    }
  }

  /* ---------- restart ---------- */

  function reset() {
    stopPolling();
    setActiveChatId(null)
    flow.current = { chatId: null, topic: '', voiceover: false, awaitingBrief: false };
    setMessages([]);
    setStage('topic');
    setValues({});
    setTitle('Untitled video');
    setStarted(false);
  }

  useEffect(() => stopPolling, []);

  /* ---------- history ---------- */

  useEffect(() => {
    listChats().then(setSessions).catch(console.error)
  }, [])

  async function handleHistoryLoad(sessionId: string) {
    if (sessionId === activeChatId) {
      setToast('You are already viewing this chat')
      return
    }
    stopPolling()

    try {
      const data: any = await getChatSession(sessionId)
      setTitle(data.chat.title)
      setValues({
        topic: shorten(data.chat.title, 22)
      })
      flow.current = {
        chatId: data.chat.id,
        topic: data.chat.title,
        voiceover: false,
        awaitingBrief: false,
      }
      const uiMessages: Message[] = []
      if (data.messages.length === 0) {
        uiMessages.push({ id: uid(), kind: 'user', text: data.chat.title });
        uiMessages.push({ id: uid(), kind: 'assistant', text: 'You left before we started generating! Do you want a voice over?' });
        uiMessages.push({
          id: uid(),
          kind: 'choices',
          resolved: false,
          options: [
            { label: 'Yes', action: 'voice-yes' },
            { label: 'No', action: 'voice-no' },
          ],
        });
        setStage('voice');
      }
      else {
        data.messages.forEach((row: any) => {
          uiMessages.push({
            id: `u_${row.id}`,
            kind: 'user',
            text: row.user_question
          })

          if (row.assistant_response) {
            if (row.assistant_response.startsWith('Animation completed.')) {
              const lines = row.assistant_response.split('\n');
              let parsedScene = 'Generated Animation';
              
              lines.forEach((line: string) => {
                if (line.startsWith('Scene: ')) parsedScene = line.substring(7);
              });

              uiMessages.push({
                id: `v_${row.id}`,
                kind: 'video',
                video: {
                  videoUrl: `/api/oscilon/videos/${row.job_id}`,
                  sceneName: parsedScene,
                  durationSeconds: 0, 
                },
                voiceover: false,
                resolved: true, 
              });

            } else {
              uiMessages.push({
                id: `a_${row.id}`,
                kind: 'assistant',
                text: row.assistant_response
              });
            }
          }
        })
        setStage('refine');
      }
      setMessages(uiMessages)
      setStarted(true)
      setActiveChatId(sessionId)
    }
    catch (error) {
      setToast('could not laod session history')
      console.error(error)
    }
  }

  async function handleDeleteChat(sessionId: string) {
    try {
      const res = await deleteChatSession(sessionId)
      if (res.ok) {
        setSessions((prev) => prev.filter(chat => chat.id !== sessionId))
        if (sessionId === activeChatId) {
          reset()
          setActiveChatId(null)
        }
        setToast('chat deleted')
      } 
      else
        setToast('failed to delete chat')

    } catch (err) {
      console.error('error deleting chat: ')
      setToast('failed to delete chat')
    }
  }

  /* ---------- toast ---------- */

  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(null), 2200);
    return () => clearTimeout(id); // cleanup, always
  }, [toast]);

  /* ---------- what the top bar and rail say ---------- */

  const stageLabel = NODES.find((n) => n.id === stage)?.label.replace('?', '') ?? 'Start';

  /* ---------- draw ---------- */

  return (
    <div className="app">
      <Sidebar sessions={sessions} activeId={activeChatId} onNew={reset} onHistoryClick={handleHistoryLoad} onDeleteClick={handleDeleteChat} />

      <main className="main">
        <TopBar title={title} stageLabel={stageLabel} onRestart={reset} />

        <Thread
          messages={messages}
          started={started}
          onChoose={handleChoice}
          onRunAgain={runAgain}
          onRestart={reset}
        />

        <Composer
          showSuggestions={!started}
          onSend={(text) => {
            if (!started) {
              start(text);
            } else if (flow.current.awaitingBrief || stage === 'topic' || stage === 'voice') {
              applyBrief(text);
            } else {
              addUser(text);
              say('Use the buttons above to keep moving, or press Restart to start a new animation.');
            }
          }}
        />
      </main>

      <FlowRail stage={stage} values={values} stageLabel={stageLabel} />

      <Toast message={toast} />
    </div>
  );
}

function describeError(err: unknown): string {
  if (err instanceof Error) return err.message;
  return String(err);
}
