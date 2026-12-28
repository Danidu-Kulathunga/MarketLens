import React, { useCallback, useEffect, useState } from 'react';
import { AlertCircle, Bot, RefreshCw } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { ApiError } from '@/services/apiClient';
import {
  AIConversationSummary,
  AIMessage,
  aiService,
} from '@/services/aiService';

import { AIChatComposer } from './components/AIChatComposer';
import { AIChatMessageCard } from './components/AIChatMessageCard';
import { ConversationSidebar } from './components/ConversationSidebar';
import { ModelRiskDisclaimer } from './components/ModelRiskDisclaimer';

interface ChatErrorState {
  code: string;
  title: string;
  message: string;
  retryable: boolean;
}

const SPRINT1_LIMITATIONS = [
  'All AI responses are decision-support interpretations only — predictions or trends are never guaranteed.',
  'Sprint 1 context is grounded in MarketLens quotes, technical indicators, and history summaries only (portfolio, news sentiment, and ML prediction context are deferred to Sprint 2).',
  'Verify all figures directly against primary market feeds and exchange filings before making investment decisions.',
];

function mapChatError(err: unknown): ChatErrorState {
  if (err instanceof ApiError) {
    switch (err.code) {
      case 'AI_TIMEOUT':
        return {
          code: err.code,
          title: 'Request Timed Out',
          message:
            'The AI provider did not respond in time. Please retry your question.',
          retryable: true,
        };
      case 'AI_MISSING_CONTEXT':
        return {
          code: err.code,
          title: 'Missing Market Context',
          message:
            err.message ||
            'Could not find a supported stock symbol or live market quote. Try including a ticker such as AAPL, MSFT, or NVDA.',
          retryable: true,
        };
      case 'AI_RATE_LIMITED':
        return {
          code: err.code,
          title: 'AI Rate Limit Reached',
          message:
            'Too many AI requests were sent recently. Wait a moment and click Retry.',
          retryable: true,
        };
      case 'UNAUTHENTICATED':
      case 'TOKEN_EXPIRED':
        return {
          code: err.code,
          title: 'Authentication Required',
          message: 'Your session is missing or expired. Please sign in again.',
          retryable: false,
        };
      case 'FORBIDDEN':
        return {
          code: err.code,
          title: 'Access Restricted',
          message:
            err.message ||
            'You do not have permission to access this AI conversation.',
          retryable: false,
        };
      default:
        return {
          code: err.code,
          title: 'AI Request Failed',
          message:
            err.message ||
            'The AI service could not complete your request. Please retry.',
          retryable: true,
        };
    }
  }

  return {
    code: 'NETWORK_ERROR',
    title: 'AI Request Failed',
    message: 'An unexpected error occurred while contacting the AI service. Please retry.',
    retryable: true,
  };
}

export const AIAnalystPage: React.FC = () => {
  const [conversations, setConversations] = useState<AIConversationSummary[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AIMessage[]>([]);
  const [isLoadingThread, setIsLoadingThread] = useState(false);

  const [query, setQuery] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [chatError, setChatError] = useState<ChatErrorState | null>(null);
  const [lastFailedQuery, setLastFailedQuery] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadConversations = useCallback(async () => {
    setIsLoadingHistory(true);
    setHistoryError(null);
    try {
      const result = await aiService.listConversations(20, 0);
      setConversations(result.items);
    } catch (err) {
      const mapped = mapChatError(err);
      setHistoryError(mapped.message);
    } finally {
      setIsLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  const handleSelectConversation = async (conversationId: string) => {
    setActiveConversationId(conversationId);
    setChatError(null);
    setLastFailedQuery(null);
    setIsLoadingThread(true);
    try {
      const detail = await aiService.getConversation(conversationId);
      setMessages(detail.messages);
    } catch (err) {
      setMessages([]);
      setChatError(mapChatError(err));
    } finally {
      setIsLoadingThread(false);
    }
  };

  const handleNewChat = () => {
    setActiveConversationId(null);
    setMessages([]);
    setChatError(null);
    setLastFailedQuery(null);
  };

  const handleDeleteConversation = async (conversationId: string) => {
    setDeletingId(conversationId);
    try {
      await aiService.deleteConversation(conversationId);
      setConversations((prev) => prev.filter((c) => c.id !== conversationId));
      if (activeConversationId === conversationId) {
        handleNewChat();
      }
    } catch (err) {
      setChatError(mapChatError(err));
    } finally {
      setDeletingId(null);
    }
  };

  const handleSend = async (overrideText?: string) => {
    const textToSend = (overrideText ?? query).trim();
    if (!textToSend || isSending) return;

    setIsSending(true);
    setChatError(null);
    setLastFailedQuery(null);

    const nowIso = new Date().toISOString();
    try {
      const response = await aiService.sendChat({
        conversation_id: activeConversationId,
        message: textToSend,
      });

      const userMessage: AIMessage = {
        id: `user-${response.message_id}`,
        conversation_id: response.conversation_id,
        role: 'user',
        content: textToSend,
        created_at: nowIso,
      };

      const assistantMessage: AIMessage = {
        id: response.message_id,
        conversation_id: response.conversation_id,
        role: 'assistant',
        content: response.ai_interpretation.message,
        actual_data: response.actual_data,
        calculated_values: response.calculated_values,
        ai_interpretation: response.ai_interpretation,
        context_sources: response.context_sources,
        created_at: new Date().toISOString(),
      };

      setActiveConversationId(response.conversation_id);
      setMessages((prev) => [...prev, userMessage, assistantMessage]);
      setQuery('');
      void loadConversations();
    } catch (err) {
      setChatError(mapChatError(err));
      setLastFailedQuery(textToSend);
    } finally {
      setIsSending(false);
    }
  };

  const handleRetry = () => {
    if (lastFailedQuery) {
      void handleSend(lastFailedQuery);
    } else if (activeConversationId) {
      void handleSelectConversation(activeConversationId);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-black text-gray-900 tracking-tight">
              AI Financial Assistant
            </h1>
            <Badge variant="info" size="sm">
              Grounded Decision Support
            </Badge>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Separates verified MarketLens data, deterministic calculations, and cautious AI interpretation
          </p>
        </div>
      </div>

      {/* Responsive 2-Column Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Conversation History Sidebar */}
        <aside className="lg:col-span-4 xl:col-span-3">
          <ConversationSidebar
            conversations={conversations}
            activeConversationId={activeConversationId}
            isLoading={isLoadingHistory}
            error={historyError}
            deletingId={deletingId}
            onSelect={handleSelectConversation}
            onNewChat={handleNewChat}
            onDelete={handleDeleteConversation}
            onRetryLoad={loadConversations}
          />
        </aside>

        {/* Main Conversation Area */}
        <div className="lg:col-span-8 xl:col-span-9 space-y-4">
          {/* Messages Feed */}
          <div
            aria-live="polite"
            aria-label="AI conversation messages"
            className="space-y-4 min-h-[260px]"
          >
            {isLoadingThread ? (
              <Card className="p-5 space-y-3" role="status" aria-label="Loading conversation">
                <Skeleton className="h-5 w-48" />
                <Skeleton className="h-24 w-full" />
                <Skeleton className="h-24 w-full" />
              </Card>
            ) : messages.length === 0 && !isSending ? (
              <EmptyState
                icon={<Bot className="w-6 h-6" aria-hidden="true" />}
                title="Start a Grounded Research Conversation"
                description="Ask about any stock ticker (e.g., AAPL, MSFT, NVDA). MarketLens pulls live data first, computes deterministic metrics, and clearly separates AI interpretation."
              />
            ) : (
              messages.map((msg) => <AIChatMessageCard key={msg.id} message={msg} />)
            )}

            {/* Generating / Loading State */}
            {isSending && (
              <Card
                className="p-5 space-y-3 border-indigo-200 bg-indigo-50/30"
                role="status"
                aria-label="Generating AI response"
              >
                <div className="flex items-center gap-2 text-xs font-semibold text-indigo-900">
                  <span className="w-3.5 h-3.5 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
                  <span>Fetching MarketLens data &amp; generating decision-support analysis...</span>
                </div>
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-12 w-3/4" />
              </Card>
            )}
          </div>

          {/* Error Alert with Retry */}
          {chatError && (
            <div
              role="alert"
              data-testid="chat-error-alert"
              className="rounded-xl border border-red-200 bg-red-50 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
            >
              <div className="flex items-start gap-2.5 text-red-900">
                <AlertCircle className="w-4 h-4 text-red-600 mt-0.5 flex-shrink-0" aria-hidden="true" />
                <div className="space-y-0.5">
                  <div className="text-xs font-bold flex items-center gap-2">
                    <span>{chatError.title}</span>
                    <Badge variant="error" size="sm">
                      {chatError.code}
                    </Badge>
                  </div>
                  <p className="text-xs text-red-800">{chatError.message}</p>
                </div>
              </div>
              {chatError.retryable && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleRetry}
                  icon={<RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />}
                  className="self-start sm:self-center flex-shrink-0"
                >
                  Retry
                </Button>
              )}
            </div>
          )}

          {/* Query Input & Send Composer */}
          <AIChatComposer
            value={query}
            onChange={setQuery}
            onSend={handleSend}
            isSending={isSending}
          />

          {/* Decision-Support Disclaimer & Limitations */}
          <ModelRiskDisclaimer risks={SPRINT1_LIMITATIONS} />
        </div>
      </div>
    </div>
  );
};