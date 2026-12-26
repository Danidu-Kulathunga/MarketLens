import { apiClient } from './apiClient';
import { PaginationMeta } from './aiService';

export interface NotificationItem {
  id: string;
  type: 'PRICE_ALERT' | 'SYSTEM_ALERT' | string;
  title: string;
  message: string;
  link?: string | null;
  read_at?: string | null;
  archived_at?: string | null;
  created_at: string;
  is_read: boolean;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  pagination: PaginationMeta;
}

export interface UnreadCountResponse {
  unread_count: number;
}

export interface MarkAllReadResponse {
  updated_count: number;
}

export interface DashboardWidget<T = unknown> {
  status: 'success' | 'error' | 'unavailable';
  data: T | null;
  error: { code: string; message: string } | null;
}

export interface NotificationsSummaryData {
  unread_count: number;
  total: number;
  recent: NotificationItem[];
}

export interface DashboardResponse {
  market_overview: DashboardWidget<{ quotes: unknown[]; count: number }>;
  notifications_summary: DashboardWidget<NotificationsSummaryData>;
  portfolio_summary: DashboardWidget;
  watchlist_summary: DashboardWidget;
  news_sentiment: DashboardWidget;
  ai_insights: DashboardWidget;
}

export const notificationService = {
  async listNotifications(
    limit = 20,
    offset = 0,
    includeArchived = false
  ): Promise<NotificationListResponse> {
    return apiClient.get<NotificationListResponse>(
      `/notifications?limit=${limit}&offset=${offset}&include_archived=${includeArchived}`
    );
  },

  async getUnreadCount(): Promise<UnreadCountResponse> {
    return apiClient.get<UnreadCountResponse>('/notifications/unread-count');
  },

  async markRead(notificationId: string): Promise<NotificationItem> {
    return apiClient.patch<NotificationItem>(`/notifications/${notificationId}/read`);
  },

  async markAllRead(): Promise<MarkAllReadResponse> {
    return apiClient.patch<MarkAllReadResponse>('/notifications/read-all');
  },

  async archiveNotification(notificationId: string): Promise<NotificationItem> {
    return apiClient.patch<NotificationItem>(`/notifications/${notificationId}/archive`);
  },

  async deleteNotification(
    notificationId: string
  ): Promise<{ deleted: boolean; id: string }> {
    return apiClient.delete<{ deleted: boolean; id: string }>(
      `/notifications/${notificationId}`
    );
  },

  async getDashboard(): Promise<DashboardResponse> {
    return apiClient.get<DashboardResponse>('/dashboard');
  },
};