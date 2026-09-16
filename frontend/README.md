# Oscilon frontend

The React and TypeScript web client for Oscilon. The API is provided by the
FastAPI bridge in the repository root.

## Development

From this directory:

```bash
npm install
npm run dev
```

Vite proxies `/api` to `http://localhost:8001` by default. Start the backend
with `make up` from the repository root, or set `VITE_API_PROXY_TARGET` to a
different backend URL.

For a production-style check:

```bash
npm run build
npm run preview
```

## What lives where

```
index.html              page shell + Google Fonts links
src/
  main.tsx              starts React
  index.css             every style (copied from the HTML prototype)
  types.ts              the shapes of your data
  App.tsx               ALL the memory + the flow logic
  lib/
    api.ts              bridge API client
    helpers.ts          small UI helpers
    flow.ts             the workflow steps shown in the right rail
    progress.ts         progress display helpers
  components/
    Logo.tsx            the Oscilon mark (shared SVG)
    Sidebar.tsx         left column
    TopBar.tsx          breadcrumb + restart
    FlowRail.tsx        right column
    Hero.tsx            empty state
    Thread.tsx          the message list + which card to draw
    Composer.tsx        textarea + send
    ChoiceRow.tsx       Yes / No style buttons
    ProgressCard.tsx    the animated step list
    VideoCard.tsx        video result and refine controls
    Toast.tsx           the little black pill
```

## The one big idea

`App.tsx` holds the memory. Every component below it is *dumb*: it receives
props, draws them, and calls a function when clicked. Nothing else in the app
stores anything important.

Read `App.tsx` first. Everything else is decoration.
