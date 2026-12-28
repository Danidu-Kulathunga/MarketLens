import React from 'react';
import { Bot, Calculator, Database, Info, Sparkles, User } from 'lucide-react';
import { Badge, Card } from '@/components/ui';
import { AIMessage } from '@/services/aiService';

interface AIChatMessageCardProps {
  message: AIMessage;
}

const DEFAULT_DISCLAIMER =
  'This analysis is provided for decision-support purposes only and does not constitute financial advice or a guarantee of future performance.';

function formatLabel(rawKey: string): string {
  return rawKey
    .replace(/_/g, ' ')
    .replace(/\bpct\b/gi, '(%)')
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatValue(key: string, value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'number') {
    const lowerKey = key.toLowerCase();
    if (lowerKey.includes('pct') || lowerKey.includes('percent')) {
      const sign = value > 0 ? '+' : '';
      return `${sign}${value.toFixed(2)}%`;
    }
    if (lowerKey.includes('volume') || lowerKey.includes('count')) {
      return value.toLocaleString();
    }
    return value.toLocaleString(undefined, { maximumFractionDigits: 4 });
  }
  return String(value);
}

function flattenRecord(
  record: Record<string, unknown>,
  prefix = ''
): Array<{ label: string; key: string; value: unknown }> {
  const entries: Array<{ label: string; key: string; value: unknown }> = [];
  for (const [key, value] of Object.entries(record)) {
    const fullKey = prefix ? `${prefix}_${key}` : key;
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      entries.push(...flattenRecord(value as Record<string, unknown>, key));
    } else if (!Array.isArray(value)) {
      entries.push({ label: formatLabel(fullKey), key: fullKey, value });
    }
  }
  return entries;
}

export const AIChatMessageCard: React.FC<AIChatMessageCardProps> = ({ message }) => {
  const formattedTime = new Date(message.created_at).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });

  if (message.role === 'user') {
    return (
      <div className="flex justify-end" data-testid="user-message">
        <div className="max-w-2xl rounded-2xl rounded-tr-sm bg-gray-900 text-white px-4 py-3 shadow-sm">
          <div className="flex items-center justify-end gap-1.5 text-[11px] text-gray-300 mb-1">
            <User className="w-3.5 h-3.5" aria-hidden="true" />
            <span>You</span>
            <span aria-hidden="true">•</span>
            <time dateTime={message.created_at}>{formattedTime}</time>
          </div>
          <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
        </div>
      </div>
    );
  }

  const actualEntries = message.actual_data ? flattenRecord(message.actual_data) : [];
  const calculatedEntries = message.calculated_values
    ? flattenRecord(message.calculated_values)
    : [];
  const interpretationText = message.ai_interpretation?.message || message.content;
  const disclaimerText = message.ai_interpretation?.disclaimer || DEFAULT_DISCLAIMER;
  const sources = message.context_sources || [];

  return (
    <Card className="p-4 sm:p-5 space-y-4 border-gray-200" data-testid="assistant-message">
      {/* Assistant Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-gray-100">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center">
            <Bot className="w-4 h-4" aria-hidden="true" />
          </div>
          <span className="text-sm font-bold text-gray-900">MarketLens AI Assistant</span>
          <Badge variant="neutral" size="sm">
            Decision Support
          </Badge>
        </div>
        <time className="text-xs text-gray-400" dateTime={message.created_at}>
          {formattedTime}
        </time>
      </div>

      {/* Section 1: Actual MarketLens Data */}
      {actualEntries.length > 0 && (
        <section
          aria-label="Actual MarketLens Data"
          data-testid="actual-data-section"
          className="rounded-lg border border-blue-200 bg-blue-50/40 p-3.5 space-y-2.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-blue-950">
              <Database className="w-3.5 h-3.5 text-blue-600" aria-hidden="true" />
              <span>Actual MarketLens Data</span>
            </div>
            <Badge variant="info" size="sm">
              Verified Source Data
            </Badge>
          </div>
          <dl className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {actualEntries.map((item) => (
              <div
                key={item.key}
                className="rounded-md bg-white/90 border border-blue-100 px-2.5 py-2"
              >
                <dt className="text-[11px] text-gray-500 truncate">{item.label}</dt>
                <dd className="text-xs font-semibold text-gray-900 mt-0.5 break-all">
                  {formatValue(item.key, item.value)}
                </dd>
              </div>
            ))}
          </dl>
          {sources.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              <span className="text-[11px] font-medium text-blue-800">Sources:</span>
              {sources.map((src, idx) => (
                <Badge key={`${src.service}-${src.type}-${idx}`} variant="outline" size="sm">
                  {src.service} • {src.type} ({src.symbol})
                </Badge>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Section 2: Calculated Values */}
      {calculatedEntries.length > 0 && (
        <section
          aria-label="Calculated Values"
          data-testid="calculated-values-section"
          className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-3.5 space-y-2.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-950">
              <Calculator className="w-3.5 h-3.5 text-emerald-600" aria-hidden="true" />
              <span>Calculated Values</span>
            </div>
            <Badge variant="success" size="sm">
              Deterministic Metrics
            </Badge>
          </div>
          <dl className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {calculatedEntries.map((item) => (
              <div
                key={item.key}
                className="rounded-md bg-white/90 border border-emerald-100 px-2.5 py-2"
              >
                <dt className="text-[11px] text-gray-500 truncate">{item.label}</dt>
                <dd className="text-xs font-semibold text-gray-900 mt-0.5">
                  {formatValue(item.key, item.value)}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {/* Section 3: AI Interpretation */}
      <section
        aria-label="AI Interpretation"
        data-testid="ai-interpretation-section"
        className="rounded-lg border border-amber-200 bg-amber-50/30 p-3.5 space-y-2.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-bold text-amber-950">
            <Sparkles className="w-3.5 h-3.5 text-amber-600" aria-hidden="true" />
            <span>AI Interpretation</span>
          </div>
          <Badge variant="warning" size="sm">
            Not Guaranteed • Decision Support
          </Badge>
        </div>
        <p className="text-sm text-gray-800 leading-relaxed whitespace-pre-wrap">
          {interpretationText}
        </p>
        <div className="flex items-start gap-1.5 pt-2 border-t border-amber-200/70 text-[11px] text-amber-900">
          <Info className="w-3.5 h-3.5 text-amber-700 mt-0.5 flex-shrink-0" aria-hidden="true" />
          <span>{disclaimerText}</span>
        </div>
      </section>
    </Card>
  );
};