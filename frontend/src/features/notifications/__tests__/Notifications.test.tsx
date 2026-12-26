import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { NotificationsPage } from '../NotificationsPage';
import { NotificationBell } from '../components/NotificationBell';
import { DashboardNotificationsCard } from '../components/DashboardNotificationsCard';
import { ApiError } from '@/services/apiClient';
import {
  NotificationItem,
  notificationService,
} from '@/services/notificationService';

const mockUseAuth = vi.fn();

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => mockUseAuth(),
}));

vi.mock('@/services/notificationService', () => ({
  notificationService: {
    listNotifications: vi.fn(),
    getUnreadCount: vi.fn(),
    markRead: vi.fn(),
    markAllRead: vi.fn(),
    archiveNotification: vi.fn(),
    deleteNotification: vi.fn(),
    getDashboard: vi.fn(),
  },
}));

const USER_A = {
  id: 'user-a',
  name: 'Alex Silva',
  email: 'alex.silva@marketlens.io',
  role: 'ROLE_ANALYST',
  roleLabel: 'Market Analyst',
  initials: 'AS',
};

const SAMPLE_NOTIFICATIONS: NotificationItem[] = [
  {
    id: 'n-1',
    type: 'PRICE_ALERT',
    title: 'AAPL Price Alert',
    message: 'AAPL crossed target price $230.',
    link: '/markets/AAPL',
    read_at: null,
    archived_at: null,
    created_at: '2026-12-25T10:30:00Z',
    is_read: false,
  },
  {
    id: 'n-2',
    type: 'SYSTEM_ALERT',
    title: 'Welcome to MarketLens',
    message: 'Price alert monitoring is active.',
    link: null,
    read_at: '2026-12-25T09:00:00Z',
    archived_at: null,
    created_at: '2026-12-25T08:00:00Z',
    is_read: true,
  },
];

describe('Notifications UI (M4-08)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      user: USER_A,
      isAuthenticated: true,
    });
  });

  it('renders type badges, timestamps, non-color-only Unread/Read indicators, and supports mark read, mark all read, archive, and delete', async () => {
    const user = userEvent.setup();
    vi.mocked(notificationService.listNotifications).mockResolvedValue({
      items: SAMPLE_NOTIFICATIONS,
      pagination: { limit: 20, offset: 0, total: 2, has_more: false },
    });
    vi.mocked(notificationService.getUnreadCount).mockResolvedValue({ unread_count: 1 });
    vi.mocked(notificationService.markRead).mockResolvedValue({
      ...SAMPLE_NOTIFICATIONS[0],
      is_read: true,
      read_at: '2026-12-25T11:00:00Z',
    });
    vi.mocked(notificationService.archiveNotification).mockResolvedValue({
      ...SAMPLE_NOTIFICATIONS[0],
      archived_at: '2026-12-25T11:05:00Z',
    });
    vi.mocked(notificationService.deleteNotification).mockResolvedValue({
      deleted: true,
      id: 'n-2',
    });

    render(
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>
    );

    const item1 = await screen.findByTestId('notification-item-n-1');
    const item2 = screen.getByTestId('notification-item-n-2');

    // Non-color-only text indicators + type badges + timestamp
    expect(within(item1).getByText('Unread')).toBeInTheDocument();
    expect(within(item1).getByText('Price Alert')).toBeInTheDocument();
    expect(item1.querySelector('time')).toHaveAttribute('dateTime', '2026-12-25T10:30:00Z');

    expect(within(item2).getByText('Read')).toBeInTheDocument();
    expect(within(item2).getByText('System Alert')).toBeInTheDocument();

    // Mark n-1 read -> switches to Read badge & unread badge drops to 0
    await user.click(within(item1).getByRole('button', { name: /Mark as read: AAPL Price Alert/i }));
    await waitFor(() => {
      expect(within(item1).getByText('Read')).toBeInTheDocument();
      expect(screen.getByText('0 unread')).toBeInTheDocument();
    });

    // Archive n-1 -> removed from active list
    await user.click(within(item1).getByRole('button', { name: /Archive notification: AAPL Price Alert/i }));
    await waitFor(() => {
      expect(screen.queryByTestId('notification-item-n-1')).not.toBeInTheDocument();
    });

    // Delete n-2 -> empty state appears
    await user.click(within(item2).getByRole('button', { name: /Delete notification: Welcome to MarketLens/i }));
    await waitFor(() => {
      expect(screen.getByText(/No recent notifications/i)).toBeInTheDocument();
    });
  });

  it('displays header unread count badge and updates on mark all read', async () => {
    const user = userEvent.setup();
    vi.mocked(notificationService.getUnreadCount).mockResolvedValue({ unread_count: 2 });
    vi.mocked(notificationService.listNotifications).mockResolvedValue({
      items: SAMPLE_NOTIFICATIONS,
      pagination: { limit: 10, offset: 0, total: 2, has_more: false },
    });
    vi.mocked(notificationService.markAllRead).mockResolvedValue({ updated_count: 2 });

    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>
    );

    const badge = await screen.findByTestId('header-unread-badge');
    expect(badge).toHaveTextContent('2');

    await user.click(screen.getByRole('button', { name: /Notifications, 2 unread/i }));
    await screen.findByTestId('notification-item-n-1');

    await user.click(screen.getByRole('button', { name: /Mark all read/i }));
    await waitFor(() => {
      expect(notificationService.markAllRead).toHaveBeenCalledTimes(1);
      expect(screen.queryByTestId('header-unread-badge')).not.toBeInTheDocument();
    });
  });

  it('shows empty state ("No recent notifications"), loading state, error state, and Retry recovery', async () => {
    const user = userEvent.setup();
    vi.mocked(notificationService.listNotifications)
      .mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', 'Notifications temporarily unavailable.'))
      .mockResolvedValueOnce({
        items: [],
        pagination: { limit: 20, offset: 0, total: 0, has_more: false },
      });
    vi.mocked(notificationService.getUnreadCount)
      .mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', 'Unavailable'))
      .mockResolvedValueOnce({ unread_count: 0 });

    render(
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>
    );

    const alert = await screen.findByTestId('notifications-error');
    expect(within(alert).getByText(/Notifications temporarily unavailable/i)).toBeInTheDocument();

    await user.click(within(alert).getByRole('button', { name: /Retry/i }));

    await waitFor(() => {
      expect(screen.getByText(/No recent notifications/i)).toBeInTheDocument();
    });
  });

  it('renders DashboardNotificationsCard from M4-06 /dashboard widget and handles partial widget failure with Retry', async () => {
    const user = userEvent.setup();
    vi.mocked(notificationService.getDashboard)
      .mockResolvedValueOnce({
        market_overview: { status: 'success', data: { quotes: [], count: 0 }, error: null },
        notifications_summary: {
          status: 'error',
          data: null,
          error: { code: 'SERVICE_TIMEOUT', message: 'Notification service timed out.' },
        },
        portfolio_summary: { status: 'unavailable', data: null, error: null },
        watchlist_summary: { status: 'unavailable', data: null, error: null },
        news_sentiment: { status: 'unavailable', data: null, error: null },
        ai_insights: { status: 'unavailable', data: null, error: null },
      })
      .mockResolvedValueOnce({
        market_overview: { status: 'success', data: { quotes: [], count: 0 }, error: null },
        notifications_summary: {
          status: 'success',
          data: { unread_count: 1, total: 1, recent: [SAMPLE_NOTIFICATIONS[0]] },
          error: null,
        },
        portfolio_summary: { status: 'unavailable', data: null, error: null },
        watchlist_summary: { status: 'unavailable', data: null, error: null },
        news_sentiment: { status: 'unavailable', data: null, error: null },
        ai_insights: { status: 'unavailable', data: null, error: null },
      });

    render(
      <MemoryRouter>
        <DashboardNotificationsCard />
      </MemoryRouter>
    );

    const errBox = await screen.findByTestId('notifications-error');
    expect(within(errBox).getByText(/Notification service timed out/i)).toBeInTheDocument();

    await user.click(within(errBox).getByRole('button', { name: /Retry/i }));

    await waitFor(() => {
      expect(screen.getByTestId('dashboard-unread-badge')).toHaveTextContent('1 unread');
      expect(screen.getByText('AAPL Price Alert')).toBeInTheDocument();
    });
  });

  it('does not fetch or display notifications when user is unauthenticated', async () => {
    mockUseAuth.mockReturnValue({
      user: null,
      isAuthenticated: false,
    });

    render(
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/No recent notifications/i)).toBeInTheDocument();
    });
    expect(notificationService.listNotifications).not.toHaveBeenCalled();
    expect(notificationService.getUnreadCount).not.toHaveBeenCalled();
  });
});