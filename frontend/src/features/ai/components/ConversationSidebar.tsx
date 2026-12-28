import React from 'react';
import { MessageSquare, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { AIConversationSummary } from '@/services/aiService';

interface ConversationSidebarProps {
  conversations: AIConversationSummary[];
  activeConversationId: string | null;
  isLoading: boolean;
  error: string | null;
  deletingId: string | null;
  onSelect: (conversationId: string) => void;
  onNewChat: () => void;
  onDelete: (conversationId: string) => void;
  onRetryLoad: () => void;
}

export const ConversationSidebar: React.FC<ConversationSidebarProps> = ({
  conversations,
  activeConversationId,
  isLoading,
  error,
  deletingId,
  onSelect,
  onNewChat,
  onDelete,
  onRetryLoad,
}) => {
  return (
    <Card className="p-4 flex flex-col gap-3 h-full" aria-label="Conversation history">
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-gray-100">
        <h2 className="text-sm font-bold text-gray-900">Conversations</h2>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onNewChat}
          icon={<Plus className="w-3.5 h-3.5" aria-hidden="true" />}
        >
          New Chat
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-2" role="status" aria-label="Loading conversation history">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : error ? (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800 space-y-2"
        >
          <p>{error}</p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onRetryLoad}
            icon={<RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />}
          >
            Retry
          </Button>
        </div>
      ) : conversations.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="w-5 h-5" aria-hidden="true" />}
          title="No conversations yet"
          description="Ask a question about a stock ticker (e.g., AAPL) to start your first grounded research thread."
          className="p-5"
        />
      ) : (
        <ul className="space-y-1.5 overflow-y-auto max-h-[420px] lg:max-h-[600px]" role="list">
          {conversations.map((conv) => {
            const title = conv.title || 'Untitled Research';
            const isActive = conv.id === activeConversationId;
            const updatedLabel = new Date(conv.updated_at).toLocaleDateString([], {
              month: 'short',
              day: 'numeric',
            });

            return (
              <li
                key={conv.id}
                className={`group flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 transition-colors ${
                  isActive
                    ? 'border-gray-900 bg-gray-900 text-white'
                    : 'border-gray-200 bg-white hover:bg-gray-50 text-gray-800'
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelect(conv.id)}
                  aria-current={isActive ? 'true' : undefined}
                  className="flex-1 text-left min-w-0 focus:outline-none focus:underline"
                >
                  <div className="text-xs font-semibold truncate">{title}</div>
                  <div
                    className={`text-[10px] mt-0.5 ${
                      isActive ? 'text-gray-300' : 'text-gray-400'
                    }`}
                  >
                    Updated {updatedLabel}
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => onDelete(conv.id)}
                  disabled={deletingId === conv.id}
                  aria-label={`Delete conversation ${title}`}
                  className={`p-1.5 rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-red-500 ${
                    isActive
                      ? 'text-gray-300 hover:text-white hover:bg-gray-800'
                      : 'text-gray-400 hover:text-red-600 hover:bg-red-50'
                  }`}
                >
                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
};