import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/ConsoleUI';
import { Overview } from './pages/Overview';
import { Playground } from './pages/Playground';
import { Traces } from './pages/Traces';
import { Approvals } from './pages/Approvals';
import { Audit } from './pages/Audit';
import { Benchmarks } from './pages/Benchmarks';
import { Workforce } from './pages/Workforce';

export function App() {
  return <BrowserRouter>
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Overview />} />
        <Route path="playground" element={<Playground />} />
        <Route path="traces" element={<Traces />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="audit" element={<Audit />} />
        <Route path="benchmarks" element={<Benchmarks />} />
        <Route path="workforce" element={<Workforce />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  </BrowserRouter>;
}
