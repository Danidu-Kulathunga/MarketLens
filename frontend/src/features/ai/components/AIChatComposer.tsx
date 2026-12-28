import React from 'react';
import { Send } from 'lucide-react';
import { Button, Card } from '@/components/ui';

interface AIChatComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: (overrideText?: string) => void;
  isSending: boolean;
  maxLength?: number;
}

const SUGGESTED_PROMPTS = [
  'Analyze recent AAPL price performance and momentum.',
  'How is MSFT trading compared to its 50-day SMA?',
  'Summarize NVDA intraday range and volume.',
];

export const AIChatComposer: React.FC<AIChatComposerProps> = ({
  value,
  onChange,
  onSend,
  isSending,
  maxLength = 1000,
}) => {
  const trimmed = value.trim();
  const isOverLimit = value.length > maxLength;
  const canSend = !isSending && trimmed.length > 0 && !isOverLimit;

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (canSend) {
      onSend();
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      if (canSend) {
        onSend();
      }
    }
  };

  return (
    <Card className="p-4 space-y-3">
      <form onSubmit={handleSubmit} className="space-y-3" aria-busy={isSending}>
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label
              htmlFor="ai-chat-input"
              className="text-xs font-semibold text-gray-700"
            >
              Ask the AI Financial Assistant
            </label>
            <span
              className={`text-[11px] ${
                isOverLimit ? 'text-red-600 font-semibold' : 'text-gray-400'
              }`}
              aria-live="polite"
            >
              {value.length} / {maxLength}
            </span>
          </div>

          <div className="flex flex-col sm:flex-row gap-2">
            <textarea
              id="ai-chat-input"
              rows={2}
              value={value}
              onChange={(e) => onChange(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isSending}
              placeholder="Ask about a stock symbol (e.g., 'Analyze AAPL recent performance') — press Enter to send"
              className="flex-1 resize-none rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-gray-900 disabled:bg-gray-50"
            />
            <Button
              type="submit"
              variant="primary"
              size="md"
              loading={isSending}
              disabled={!canSend}
              icon={<Send className="w-4 h-4" aria-hidden="true" />}
              className="sm:self-end"
            >
              {isSending ? 'Generating...' : 'Send'}
            </Button>
          </div>
          <p className="text-[11px] text-gray-400 mt-1">
            Press <kbd className="px-1 py-0.5 rounded bg-gray-100 text-gray-600">Enter</kbd> to
            send, <kbd className="px-1 py-0.5 rounded bg-gray-100 text-gray-600">Shift+Enter</kbd>{' '}
            for a new line. Include a ticker symbol (e.g., AAPL, MSFT, NVDA).
          </p>
        </div>
      </form>

      <div className="pt-2 border-t border-gray-100">
        <div className="text-[11px] font-semibold text-gray-500 mb-1.5">Quick Prompts:</div>
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={isSending}
              onClick={() => {
                onChange(prompt);
                onSend(prompt);
              }}
              className="text-left text-xs bg-gray-50 hover:bg-gray-100 text-gray-700 border border-gray-200 px-2.5 py-1.5 rounded-lg transition-colors disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>
    </Card>
  );
};