import { apiClient } from './apiClient';
import { MOCK_AI_REPORTS, AIAnalysisReport } from '@/data/mock/aiData';

export interface PaginationMeta {
  limit: number;
  offset: number;
  total: number;
  has_more: boolean;
}

export interface AIInterpretation {
  message: string;
  disclaimer: string;
}

export interface ContextSource {
  service: string;
  type: string;
  symbol: string;
  retrieved_at: string;
}

export interface AIChatRequest {
  conversation_id: string | null;
  message: string;
}

export interface AIChatResponse {
  conversation_id: string;
  message_id: string;
  symbol: string;
  actual_data: Record<string, unknown>;
  calculated_values: Record<string, unknown>;
  ai_interpretation: AIInterpretation;
  context_sources: ContextSource[];
}

export interface AIMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | string;
  content: string;
  actual_data?: Record<string, unknown> | null;
  calculated_values?: Record<string, unknown> | null;
  ai_interpretation?: AIInterpretation | null;
  context_sources?: ContextSource[] | null;
  created_at: string;
}

export interface AIConversationSummary {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface AIConversationDetail {
  conversation: AIConversationSummary;
  messages: AIMessage[];
}

export interface AIConversationList {
  items: AIConversationSummary[];
  pagination: PaginationMeta;
}

export const aiService = {
  async getAnalysis(symbol: string): Promise<AIAnalysisReport> {
    const sym = symbol.toUpperCase();
    const fallback = MOCK_AI_REPORTS[sym] || MOCK_AI_REPORTS.AAPL;
    return apiClient.get<AIAnalysisReport>(`/ai/predict/${sym}`, fallback);
  },

  async sendChat(payload: AIChatRequest): Promise<AIChatResponse> {
    return apiClient.post<AIChatResponse>('/ai/chat', payload);
  },

  async listConversations(limit = 20, offset = 0): Promise<AIConversationList> {
    return apiClient.get<AIConversationList>(
      `/ai/conversations?limit=${limit}&offset=${offset}`
    );
  },

  async getConversation(conversationId: string): Promise<AIConversationDetail> {
    return apiClient.get<AIConversationDetail>(`/ai/conversations/${conversationId}`);
  },

  async deleteConversation(
    conversationId: string
  ): Promise<{ deleted: boolean; id: string }> {
    return apiClient.delete<{ deleted: boolean; id: string }>(
      `/ai/conversations/${conversationId}`
    );
  },
};