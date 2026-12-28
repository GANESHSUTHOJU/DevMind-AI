export interface User {
  id: string;
  email: string;
  username: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  slug: string;
  description: string;
  status: string;
  tech_stack: Record<string, unknown>;
  source_type: string;
  github_repo?: string | null;
  default_branch: string;
  autonomy_mode: 'assist' | 'collaborative' | 'autonomous';
  file_count: number;
  created_at: string;
  updated_at: string;
}

export interface FileTreeItem {
  id: string;
  path: string;
  language: string;
  size_bytes: number;
  version: number;
  updated_at: string;
}

export interface ProjectFileDetail extends FileTreeItem {
  project_id: string;
  content: string;
  sha256: string;
}

export interface WorkflowItem {
  id: string;
  project_id: string;
  workflow_type: string;
  execution_mode: string;
  user_request: string;
  status: string;
  current_stage: string;
  requirements_json: Record<string, unknown>;
  acceptance_criteria_json: string[];
  architecture_json: Record<string, unknown>;
  plan_json: Record<string, unknown>;
  plan_approved: boolean;
  total_tokens: number;
  estimated_cost_usd: number;
  retry_count: number;
  error_message: string;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface AgentProfile {
  agent_id: string;
  name: string;
  tier: string;
  role_summary: string;
  allowed_tools: string[];
  permission_boundary: string;
}

export interface DashboardStats {
  total_projects: number;
  active_projects: number;
  completed_projects: number;
  running_workflows: number;
  active_agents: number;
  failed_tasks: number;
  test_success_rate: number;
  total_tokens: number;
  estimated_cost_usd: number;
  recent_activity: Array<{
    id: string;
    action: string;
    project_id?: string;
    resource_type: string;
    created_at: string;
  }>;
}

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  description?: string;
}
