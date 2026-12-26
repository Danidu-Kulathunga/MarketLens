import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import { Badge, Button } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { ApiError } from '@/services/apiClient';
import {
  NotificationItem,
  notificationService,
} from '@/services/notificationService';
import { NotificationList } from './NotificationList';

export const NotificationBell: React.FC = () => {
  const { user, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  const [isOpen, setIsOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadUnreadCount = useCallback(async () => {
    if (!isAuthenticated || !user) {
      setUnreadCount(0);
      setItems([]);
      return;
    }
    try {
      const res = await notificationService.getUnreadCount();
      setUnreadCount(res.unread_count);
    } catch {
      // Keep header quiet on background badge poll; detailed error shows when dropdown opens
    }
  }, [isAuthenticated, user]);

  const loadDropdownItems = useCallback(async () => {
    if (!isAuthenticated || !user) {
      setItems([]);
      setUnreadCount(0);
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const [listRes, countRes] = await Promise.all([
        notificationService.listNotifications(10, 0, false),
        notificationService.getUnreadCount(),
      ]);
      setItems(listRes.items);
      setUnreadCount(countRes.unread_count);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load notifications. Please retry.'
      );
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated, user]);

  useEffect(() => {
    setIsOpen(false);
    setItems([]);
    setUnreadCount(0);
    void loadUnreadCount();
  }, [loadUnreadCount, user?.id]);

  const handleToggle = () => {
    const nextOpen = !isOpen;
    setIsOpen(nextOpen);
    if (nextOpen) {
      void loadDropdownItems();
    }
  };

  const handleMarkRead = async (id: string) => {
    setBusyId(id);
    try {
      const updated = await notificationService.markRead(id);
      setItems((prev) => prev.map((item) => (item.id === id ? updated : item)));
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to mark notification as read.'
      );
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
      setError(
        err instanceof ApiError ? err.message : 'Failed to mark all as read.'
      );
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
      setError(
        err instanceof ApiError ? err.message : 'Failed to archive notification.'
      );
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
      setError(
        err instanceof ApiError ? err.message : 'Failed to delete notification.'
      );
    } finally {
      setBusyId(null);
    }
  };

  const badgeLabel = unreadCount > 99 ? '99+' : String(unreadCount);

  return (
    <div className="relative">
      <button
        type="button"
        onClick={handleToggle}
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        aria-label={
          unreadCount > 0
            ? `Notifications, ${unreadCount} unread`
            : 'Notifications, no unread'
        }
        className="p-2 rounded-full text-gray-600 hover:text-gray-900 hover:bg-gray-100 transition-colors relative focus:outline-none focus:ring-2 focus:ring-gray-900"
      >
        <Bell className="w-5 h-5" aria-hidden="true" />
        {unreadCount > 0 && (
          <span
            data-testid="header-unread-badge"
            className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-red-600 text-white text-[10px] font-bold flex items-center justify-center leading-none"
          >
            {badgeLabel}
          </span>
        )}
      </button>

      {isOpen && (
        <div
          role="dialog"
          aria-label="Notifications panel"
          className="absolute right-0 mt-2 w-80 sm:w-[420px] bg-white rounded-2xl shadow-xl border border-gray-200 p-4 z-50 space-y-3"
        >
          <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-gray-100">
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-bold text-gray-900">Notifications</h4>
              <Badge variant={unreadCount > 0 ? 'info' : 'neutral'} size="sm">
                {unreadCount} unread
              </Badge>
            </div>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={unreadCount === 0 || isLoading}
                onClick={() => void handleMarkAllRead()}
                icon={<CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />}
              >
                Mark all read
              </Button>
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                className="text-xs text-gray-500 hover:text-gray-900"
              >
                Close
              </button>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto pr-0.5">
            <NotificationList
              items={items}
              isLoading={isLoading}
              error={error}
              busyId={busyId}
              compact
              onMarkRead={handleMarkRead}
              onArchive={handleArchive}
              onDelete={handleDelete}
              onNavigate={(link) => {
                setIsOpen(false);
                navigate(link);
              }}
              onRetry={() => void loadDropdownItems()}
            />
          </div>

          <div className="pt-2 border-t border-gray-100 flex justify-end">
            <button
              type="button"
              onClick={() => {
                setIsOpen(false);
                navigate('/notifications');
              }}
              className="text-xs font-semibold text-indigo-700 hover:underline"
            >
              View all notifications
            </button>
          </div>
        </div>
      )}
    </div>
  );
};