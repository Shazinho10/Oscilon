import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App';

// This runs once. It finds <div id="root"> in index.html and puts <App /> inside it.
// StrictMode is a development-only helper: it runs some code twice on purpose
// to expose bugs (especially forgotten timer cleanups). It does nothing in production.
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
