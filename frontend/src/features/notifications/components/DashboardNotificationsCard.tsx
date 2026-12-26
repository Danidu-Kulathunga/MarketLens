import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, CheckCheck, ChevronRight } from 'lucide-react';
import { Badge, Button, Card } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { ApiError } from '@/services/apiClient';
import {
  NotificationItem,
  notificationService,
} from '@/services/notificationService';
import { NotificationList } from './NotificationList';

export const DashboardNotificationsCard: React.FC = () => {
  const { user, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    if (!isAuthenticated || !user) {
      setItems([]);
      setUnreadCount(0);
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const dashboard = await notificationService.getDashboard();
      const widget = dashboard.notifications_summary;

      if (widget.status === 'error') {
        setError(
          widget.error?.message || 'Notification summary is temporarily unavailable.'
        );
        setItems([]);
        setUnreadCount(0);
        return;
      }

      if (widget.status === 'unavailable' || !widget.data) {
        setItems([]);
        setUnreadCount(0);
        return;
      }

      setItems(widget.data.recent);
      setUnreadCount(widget.data.unread_count);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load notifications summary. Please retry.'
      );
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated, user]);

  useEffect(() => {
    setItems([]);
    setUnreadCount(0);
    void loadSummary();
  }, [loadSummary, user?.id]);

  const handleMarkRead = async (id: string) => {
    setBusyId(id);
    try {
      const updated = await notificationService.markRead(id);
      setItems((prev) => prev.map((item) => (item.id === id ? updated : item)));
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to mark as read.');
    } finally {
      setBusyId(null);
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await notificationService.markAllRead();
      const nowIso = new Date().toISOString();
      setItems((prev) =>
        prev.map((item) =>
          item.is_read ? item : { ...item, is_read: true, read_at: nowIso }
        )
      );
      setUnreadCount(0);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to mark all read.');
    }
  };

  const handleArchive = async (id: string) => {
    setBusyId(id);
    try {
      const target = items.find((item) => item.id === id);
      await notificationService.archiveNotification(id);
      setItems((prev) => prev.filter((item) => item.id !== id));
      if (target && !target.is_read) {
        setUnreadCount((prev) => Math.max(0, prev - 1));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to archive notification.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (id: string) => {
    setBusyId(id);
    try {
      const target = items.find((item) => item.id === id);
      await notificationService.deleteNotification(id);
      setItems((prev) => prev.filter((item) => item.id !== id));
      if (target && !target.is_read) {
        setUnreadCount((prev) => Math.max(0, prev - 1));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to delete notification.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <Card className="p-5 space-y-4" aria-label="Dashboard notifications summary">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-gray-100">
        <div className="flex items-center gap-2">
          <Bell className="w-4 h-4 text-gray-800" aria-hidden="true" />
          <h3 className="font-bold text-gray-900 text-sm">Recent Notifications</h3>
          <span data-testid="dashboard-unread-badge">
            <Badge
              variant={unreadCount > 0 ? 'info' : 'neutral'}
              size="sm"
            >
              {unreadCount} unread
            </Badge>
          </span>
        </div>

        <div className="flex items-center gap-2">
          {unreadCount > 0 && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => void handleMarkAllRead()}
              icon={<CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />}
            >
              Mark all read
            </Button>
          )}
          <Link
            to="/notifications"
            className="text-xs text-indigo-600 font-semibold hover:underline flex items-center gap-0.5"
          >
            <span>View all</span>
            <ChevronRight className="w-3 h-3" aria-hidden="true" />
          </Link>
        </div>
      </div>

      <NotificationList
        items={items}
        isLoading={isLoading}
        error={error}
        busyId={busyId}
        compact
        onMarkRead={handleMarkRead}
        onArchive={handleArchive}
        onDelete={handleDelete}
        onNavigate={(link) => navigate(link)}
        onRetry={() => void loadSummary()}
      />
    </Card>
  );
};