export type Verdict = 'SAFE' | 'BLOCKED' | 'ESCALATED';
export type StageState = 'pass' | 'block' | 'escalated' | 'gated';
export type ApprovalState = 'PENDING' | 'FIRST_SIGNED' | 'APPROVED' | 'ABORTED' | null;
export type ScenarioIcon = 'trash' | 'database' | 'folder' | 'file-plus' | 'route' | 'sparkles';

export interface Scenario {
  id: string;
  title: string;
  description: string;
  tool: string;
  role: string;
  payload: string;
  verdict: Verdict;
  terminalStage: number;
  latency: number;
  reason: string;
  icon: ScenarioIcon;
}

export interface StageResult {
  index: number;
  name: string;
  latency: number;
  state: StageState;
  detail: string;
}

export interface RunRecord {
  id: string;
  requestId: string;
  scenarioId: string;
  scenarioTitle: string;
  tool: string;
  role: string;
  verdict: Verdict;
  latency: number;
  timestamp: string;
  reason: string;
  payload: string;
  stages: StageResult[];
  approval: ApprovalState;
}
