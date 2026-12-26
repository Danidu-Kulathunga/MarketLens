import React from 'react';
import {
  AlertCircle,
  Archive,
  ArrowUpRight,
  BellOff,
  Check,
  Info,
  Mail,
  MailOpen,
  RefreshCw,
  Trash2,
  TrendingUp,
} from 'lucide-react';
import { Badge, Button, EmptyState, Skeleton } from '@/components/ui';
import { NotificationItem } from '@/services/notificationService';

interface NotificationListProps {
  items: NotificationItem[];
  isLoading: boolean;
  error: string | null;
  busyId?: string | null;
  compact?: boolean;
  onMarkRead: (id: string) => void;
  onArchive: (id: string) => void;
  onDelete: (id: string) => void;
  onNavigate?: (link: string) => void;
  onRetry: () => void;
}

function formatNotificationType(type: string): {
  label: string;
  variant: 'warning' | 'info' | 'neutral';
  isPrice: boolean;
} {
  if (type === 'PRICE_ALERT') {
    return { label: 'Price Alert', variant: 'warning', isPrice: true };
  }
  if (type === 'SYSTEM_ALERT') {
    return { label: 'System Alert', variant: 'info', isPrice: false };
  }
  return {
    label: type.replace(/_/g, ' '),
    variant: 'neutral',
    isPrice: false,
  };
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const NotificationList: React.FC<NotificationListProps> = ({
  items,
  isLoading,
  error,
  busyId = null,
  compact = false,
  onMarkRead,
  onArchive,
  onDelete,
  onNavigate,
  onRetry,
}) => {
  if (isLoading) {
    return (
      <div
        className="space-y-2.5"
        role="status"
        aria-label="Loading notifications"
      >
        <Skeleton className={compact ? 'h-16 w-full' : 'h-20 w-full'} />
        <Skeleton className={compact ? 'h-16 w-full' : 'h-20 w-full'} />
        {!compact && <Skeleton className="h-20 w-full" />}
      </div>
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        data-testid="notifications-error"
        className="rounded-xl border border-red-200 bg-red-50 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
      >
        <div className="flex items-start gap-2 text-xs text-red-900">
          <AlertCircle className="w-4 h-4 text-red-600 mt-0.5 flex-shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onRetry}
          icon={<RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />}
          className="self-start sm:self-center flex-shrink-0"
        >
          Retry
        </Button>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <EmptyState
        icon={<BellOff className="w-5 h-5" aria-hidden="true" />}
        title="No recent notifications"
        description="You are all caught up. Price alerts and system updates for your account will appear here."
        className={compact ? 'p-5' : 'p-8'}
      />
    );
  }

  return (
    <ul className="space-y-2.5" role="list" aria-label="Notifications list">
      {items.map((item) => {
        const typeMeta = formatNotificationType(item.type);
        const isBusy = busyId === item.id;
        const isUnread = !item.is_read;

        return (
          <li
            key={item.id}
            data-testid={`notification-item-${item.id}`}
            className={`rounded-xl border p-3.5 transition-colors ${
              isUnread
                ? 'border-indigo-200 border-l-4 border-l-indigo-600 bg-indigo-50/25'
                : 'border-gray-200 bg-white'
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {/* Non-color-only Read / Unread indicator */}
                {isUnread ? (
                  <Badge variant="info" size="sm" dot>
                    <Mail className="w-3 h-3" aria-hidden="true" />
                    <span>Unread</span>
                  </Badge>
                ) : (
                  <Badge variant="neutral" size="sm">
                    <MailOpen className="w-3 h-3" aria-hidden="true" />
                    <span>Read</span>
                  </Badge>
                )}

                {/* Notification Type Badge */}
                <Badge variant={typeMeta.variant} size="sm">
                  {typeMeta.isPrice ? (
                    <TrendingUp className="w-3 h-3" aria-hidden="true" />
                  ) : (
                    <Info className="w-3 h-3" aria-hidden="true" />
                  )}
                  <span>{typeMeta.label}</span>
                </Badge>
              </div>

              <time
                dateTime={item.created_at}
                className="text-[11px] text-gray-500 font-medium"
              >
                {formatTimestamp(item.created_at)}
              </time>
            </div>

            <div className="mt-2">
              <h3
                className={`text-sm text-gray-900 ${
                  isUnread ? 'font-bold' : 'font-medium'
                }`}
              >
                {item.title}
              </h3>
              <p className="text-xs text-gray-600 mt-0.5 leading-relaxed">
                {item.message}
              </p>
            </div>

            <div className="mt-3 pt-2 border-t border-gray-100 flex flex-wrap items-center justify-between gap-2">
              <div>
                {item.link && onNavigate && (
                  <button
                    type="button"
                    onClick={() => onNavigate(item.link!)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 hover:text-indigo-900 hover:underline"
                  >
                    <span>Open details</span>
                    <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                {isUnread && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isBusy}
                    onClick={() => onMarkRead(item.id)}
                    aria-label={`Mark as read: ${item.title}`}
                    icon={<Check className="w-3.5 h-3.5" aria-hidden="true" />}
                  >
                    Mark read
                  </Button>
                )}
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => onArchive(item.id)}
                  aria-label={`Archive notification: ${item.title}`}
                  icon={<Archive className="w-3.5 h-3.5" aria-hidden="true" />}
                >
                  Archive
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => onDelete(item.id)}
                  aria-label={`Delete notification: ${item.title}`}
                  icon={<Trash2 className="w-3.5 h-3.5 text-red-600" aria-hidden="true" />}
                  className="text-red-600 hover:text-red-700 hover:bg-red-50"
                >
                  Delete
                </Button>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
};