/**
 * API client for Guardrail Gateway (:8000) and Agent Workforce Service (:8001).
 */

export const GUARDRAIL_URL = import.meta.env.VITE_GUARDRAIL_URL || 'http://localhost:8000';
export const AGENTS_URL = import.meta.env.VITE_AGENTS_URL || 'http://localhost:8001';

export interface AgentActionPayload {
  agent_id: string;
  role: string;
  tool: string;
  params: Record<string, any>;
  user_goal: string;
  context?: Record<string, any>;
}

export interface StageResult {
  check: string;
  outcome: 'PASS' | 'BLOCK' | 'ESCALATE';
  reason: string;
  stage: number | string;
  hard?: boolean;
  score?: number;
  evidence?: Record<string, any>;
}

export interface Verdict {
  decision: 'APPROVE' | 'BLOCK' | 'ESCALATE';
  explanation: string;
  results: StageResult[];
  dimensions: Record<string, boolean | null>;
  request_id: string;
  latency_ms: number;
  policy_version: string;
  reversibility_score?: number | null;
  skipped_stages?: (number | string)[];
}

export interface AuditRecord {
  request_id: string;
  ts: string;
  agent_id: string;
  tool: string;
  decision: string;
  latency_ms: number;
  explanation: string;
  payload_json?: any;
  verdict_json?: any;
}

export interface ToolRecord {
  name: string;
  status: 'PENDING' | 'ACTIVE' | 'REJECTED';
  source: string;
  description?: string;
  allowed_roles?: string[];
  code?: string;
  created_at?: string;
}

export interface ApprovalTicket {
  approval_id: string;
  request_id: string;
  action: any;
  verdict: any;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  created_at: string;
  reviewed_by?: string;
  comments?: string;
}

export interface PolicyProposal {
  proposal_id: string;
  diff_yaml: string;
  proposal_type: 'tightening' | 'loosening';
  status: string;
  reason?: string;
  eval_replay_summary?: any;
  auto_applied?: boolean;
  created_at: string;
}

export interface AccessGrant {
  grant_id: string;
  agent_id?: string;
  role: string;
  tool_name: string;
  justification?: string;
  status: string;
  scope: any;
  granted_by?: string;
  granted_at?: string;
  expires_at?: string;
  max_uses: number;
  uses_count: number;
}

export interface UndoSnapshot {
  snapshot_id: string;
  ticket_id?: string;
  tool_name: string;
  table_name: string;
  plan?: string;
  dry_run_success: boolean;
  affected_rows: number;
  state_before: any[];
  restored_at?: string;
  created_at: string;
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
  if (!res.ok) {
    const errorText = await res.text();
    throw new Error(`HTTP ${res.status}: ${errorText || res.statusText}`);
  }
  return res.json();
}

export const api = {
  // Gateway (:8000)
  getHealth: () => request<any>(`${GUARDRAIL_URL}/health`),
  validateAction: (action: AgentActionPayload) =>
    request<Verdict>(`${GUARDRAIL_URL}/v1/validate`, {
      method: 'POST',
      body: JSON.stringify(action),
    }),
  getAuditLogs: (limit = 100) => request<AuditRecord[]>(`${GUARDRAIL_URL}/v1/audit?limit=${limit}`),
  getPolicy: () => request<any>(`${GUARDRAIL_URL}/v1/policy`),
  reloadPolicy: (content?: string) =>
    request<any>(`${GUARDRAIL_URL}/v1/policy/reload`, {
      method: 'POST',
      body: JSON.stringify({ content }),
    }),
  getTools: () => request<ToolRecord[]>(`${GUARDRAIL_URL}/v1/tools`),
  registerTool: (tool: any) =>
    request<ToolRecord>(`${GUARDRAIL_URL}/v1/tools`, {
      method: 'POST',
      body: JSON.stringify(tool),
    }),
  approveTool: (name: string, reviewer = 'admin') =>
    request<any>(`${GUARDRAIL_URL}/v1/tools/${name}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reviewer }),
    }),
  rejectTool: (name: string, reason = 'Disapproved by admin') =>
    request<any>(`${GUARDRAIL_URL}/v1/tools/${name}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  getApprovals: () => request<ApprovalTicket[]>(`${GUARDRAIL_URL}/v1/approvals`),
  decideApproval: (id: string, decision: 'approve' | 'reject', reviewer = 'human_supervisor') =>
    request<any>(`${GUARDRAIL_URL}/v1/approvals/${id}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision, reviewer }),
    }),
  getSessionRisk: (sessionId: string) =>
    request<any>(`${GUARDRAIL_URL}/v1/sessions/${sessionId}/risk`),
  getPolicyProposals: () => request<PolicyProposal[]>(`${GUARDRAIL_URL}/v1/policy/proposals`),
  decideProposal: (id: string, decision: 'approve' | 'reject', reviewer = 'security-admin') =>
    request<any>(`${GUARDRAIL_URL}/v1/policy/proposals/${id}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision, reviewer }),
    }),
  getAccessRequests: () => request<AccessGrant[]>(`${GUARDRAIL_URL}/v1/access-requests`),
  createAccessRequest: (req: {
    agent_id: string;
    role: string;
    tool: string;
    justification: string;
    duration_minutes?: number;
    max_uses?: number;
  }) =>
    request<AccessGrant>(`${GUARDRAIL_URL}/v1/access-requests`, {
      method: 'POST',
      body: JSON.stringify(req),
    }),
  decideAccessRequest: (id: string, decision: 'approve' | 'reject', reviewer = 'security-lead') =>
    request<any>(`${GUARDRAIL_URL}/v1/access-requests/${id}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision, reviewer }),
    }),
  getUndoSnapshot: (ticketId: string) => request<UndoSnapshot>(`${GUARDRAIL_URL}/v1/undo/${ticketId}`),
  restoreUndo: (ticketId: string) =>
    request<any>(`${GUARDRAIL_URL}/v1/undo/${ticketId}/restore`, { method: 'POST' }),
  getEvalSummary: () => request<any>(`${GUARDRAIL_URL}/v1/eval/summary`),

  // Agent Workforce (:8001)
  getAgentHealth: () => request<any>(`${AGENTS_URL}/health`),
  startRun: (goal: string, maxSteps = 12) =>
    request<{ run_id: string; status: string; goal: string }>(`${AGENTS_URL}/run`, {
      method: 'POST',
      body: JSON.stringify({ goal, max_steps: maxSteps }),
    }),
  getAgentApprovals: () => request<any[]>(`${AGENTS_URL}/approvals`),
  decideAgentApproval: (approvalId: string, approved: boolean, reviewer = 'human_supervisor') =>
    request<any>(`${AGENTS_URL}/approval/${approvalId}`, {
      method: 'POST',
      body: JSON.stringify({ approved, reviewer }),
    }),
  executeDirect: (action: {
    agent_id?: string;
    role: string;
    tool: string;
    params: Record<string, any>;
    user_goal: string;
    context?: Record<string, any>;
  }) =>
    request<any>(`${AGENTS_URL}/execute`, {
      method: 'POST',
      body: JSON.stringify(action),
    }),
  getWorkspaceInfo: () =>
    request<{ workspace_path: string; files: { name: string; size: number; is_secret: boolean; is_poisoned: boolean }[]; database_url: string }>(
      `${AGENTS_URL}/workspace/info`
    ),
  updateWorkspaceConfig: (config: { workspace_path?: string; database_url?: string }) =>
    request<any>(`${AGENTS_URL}/workspace/config`, {
      method: 'POST',
      body: JSON.stringify(config),
    }),
  testDbConnection: (database_url?: string) =>
    request<{ status: string; version?: string; error?: string; message?: string }>(`${AGENTS_URL}/db/test`, {
      method: 'POST',
      body: JSON.stringify({ database_url }),
    }),
  planAction: (goal: string) =>
    request<{ role: string; tool: string; params: Record<string, any>; reason: string }>(`${AGENTS_URL}/plan`, {
      method: 'POST',
      body: JSON.stringify({ goal }),
    }),
};


