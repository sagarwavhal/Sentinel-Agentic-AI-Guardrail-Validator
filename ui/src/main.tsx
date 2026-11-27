import React from 'react';
import ReactDOM from 'react-dom/client';
import { App } from './App';
import { GuardrailProvider } from './state/GuardrailContext';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <GuardrailProvider>
      <App />
    </GuardrailProvider>
  </React.StrictMode>,
);
