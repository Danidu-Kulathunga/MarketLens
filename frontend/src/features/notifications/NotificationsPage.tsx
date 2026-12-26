import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck, RefreshCw } from 'lucide-react';
import { Badge, Button, Card } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { ApiError } from '@/services/apiClient';
import {
  NotificationItem,
  notificationService,
} from '@/services/notificationService';
import { NotificationList } from './components/NotificationList';

export const NotificationsPage: React.FC = () => {
  const { user, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [isMarkingAll, setIsMarkingAll] = useState(false);

  const loadNotifications = useCallback(async () => {
    if (!isAuthenticated || !user) {
      setItems([]);
      setUnreadCount(0);
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const [listRes, countRes] = await Promise.all([
        notificationService.listNotifications(20, 0, false),
        notificationService.getUnreadCount(),
      ]);
      setItems(listRes.items);
      setUnreadCount(countRes.unread_count);
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : 'Unable to load notifications. Please retry.';
      setError(message);
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated, user]);

  // Reload and reset cleanly whenever the authenticated user changes
  useEffect(() => {
    setItems([]);
    setUnreadCount(0);
    void loadNotifications();
  }, [loadNotifications, user?.id]);

  const handleMarkRead = async (id: string) => {
    setBusyId(id);
    setError(null);
    try {
      const updated = await notificationService.markRead(id);
      setItems((prev) => prev.map((item) => (item.id === id ? updated : item)));
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Could not mark notification as read.'
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleMarkAllRead = async () => {
    setIsMarkingAll(true);
    setError(null);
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
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not mark all notifications as read.'
      );
    } finally {
      setIsMarkingAll(false);
    }
  };

  const handleArchive = async (id: string) => {
    setBusyId(id);
    setError(null);
    try {
      const target = items.find((item) => item.id === id);
      await notificationService.archiveNotification(id);
      setItems((prev) => prev.filter((item) => item.id !== id));
      if (target && !target.is_read) {
        setUnreadCount((prev) => Math.max(0, prev - 1));
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Could not archive notification.'
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (id: string) => {
    setBusyId(id);
    setError(null);
    try {
      const target = items.find((item) => item.id === id);
      await notificationService.deleteNotification(id);
      setItems((prev) => prev.filter((item) => item.id !== id));
      if (target && !target.is_read) {
        setUnreadCount((prev) => Math.max(0, prev - 1));
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Could not delete notification.'
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <Bell className="w-6 h-6 text-gray-900" aria-hidden="true" />
            <h1 className="text-2xl font-black text-gray-900 tracking-tight">
              Notifications
            </h1>
            <span data-testid="page-unread-badge">
              <Badge
                variant={unreadCount > 0 ? 'info' : 'neutral'}
                size="md"
              >
                {unreadCount} unread
              </Badge>
            </span>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Personal alerts and updates for{' '}
            <span className="font-semibold text-gray-700">
              {user?.name || 'authenticated user'}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadNotifications()}
            disabled={isLoading}
            icon={<RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />}
          >
            Refresh
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            loading={isMarkingAll}
            disabled={unreadCount === 0 || isLoading}
            onClick={() => void handleMarkAllRead()}
            icon={<CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />}
          >
            Mark all read
          </Button>
        </div>
      </div>

      <Card className="p-4 sm:p-5">
        <NotificationList
          items={items}
          isLoading={isLoading}
          error={error}
          busyId={busyId}
          onMarkRead={handleMarkRead}
          onArchive={handleArchive}
          onDelete={handleDelete}
          onNavigate={(link) => navigate(link)}
          onRetry={() => void loadNotifications()}
        />
      </Card>
    </div>
  );
};