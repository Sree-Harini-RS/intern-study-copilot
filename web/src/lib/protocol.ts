// Types for the service protocol. To support a new event: add it here, then handle it in pages/Chat.tsx.

export interface Usage {
  prompt_tokens: number
  completion_tokens: number
  cost_usd: number
}

export interface ConfirmReply {
  id: string
  approved: boolean
}

export interface ChatRequest {
  student_id: string
  conversation_id?: string
  message: string
  confirm?: ConfirmReply
}

export type ChatEvent =
  | { event: 'start'; data: { conversation_id: string; trace_id: string } }
  | { event: 'token'; data: { text: string } }
  | { event: 'tool_call'; data: { id: string; name: string; args: Record<string, unknown> } }
  | { event: 'tool_result'; data: { id: string; name: string; ok: boolean; summary: string } }
  | { event: 'confirm'; data: { id: string; action: string; summary: string } }
  | { event: 'done'; data: { trace_id: string; usage: Usage } }
  | { event: 'error'; data: { message: string } }

export interface ConversationSummary {
  id: string
  title?: string
  updated_at?: string
}

export interface StoredMessage {
  role: string
  content: string
}

export interface Conversation {
  id: string
  messages: StoredMessage[]
}

export interface TraceSummary {
  id: string
  conversation_id?: string
  student_id?: string
  status?: string
  started_at?: string
  duration_ms?: number
  tool_names?: string[]
  has_failed_tool?: boolean
}

export interface ModelCall {
  provider?: string
  messages: StoredMessage[]
  output_text?: string
  tool_calls?: unknown[]
  usage?: { prompt_tokens?: number; completion_tokens?: number }
  ms?: number
}

export interface ToolCallTrace {
  id?: string
  name: string
  args: Record<string, unknown>
  result?: unknown
  ok?: boolean
  ms?: number
}

export interface Trace extends TraceSummary {
  model_calls: ModelCall[]
  tool_calls: ToolCallTrace[]
}
