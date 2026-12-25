import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AIAnalystPage } from '../AIAnalystPage';
import { ApiError } from '@/services/apiClient';
import { AIChatResponse, aiService } from '@/services/aiService';

vi.mock('@/services/aiService', () => ({
  aiService: {
    getAnalysis: vi.fn(),
    sendChat: vi.fn(),
    listConversations: vi.fn(),
    getConversation: vi.fn(),
    deleteConversation: vi.fn(),
  },
}));

const SAMPLE_CHAT_RESPONSE: AIChatResponse = {
  conversation_id: 'conv-1',
  message_id: 'msg-2',
  symbol: 'AAPL',
  actual_data: {
    symbol: 'AAPL',
    quote: {
      price: 224.23,
      change: 1.85,
      volume: 48291000,
    },
  },
  calculated_values: {
    previous_close: 222.38,
    percentage_change: 0.83,
  },
  ai_interpretation: {
    message: 'AAPL traded modestly higher than its previous close. Further macro context is needed.',
    disclaimer:
      'This analysis is provided for decision-support purposes only and does not constitute financial advice or a guarantee of future performance.',
  },
  context_sources: [
    {
      service: 'market-service',
      type: 'stock_quote',
      symbol: 'AAPL',
      retrieved_at: '2026-12-25T10:00:00Z',
    },
  ],
};

describe('AIAnalystPage (M4-07)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(aiService.listConversations).mockResolvedValue({
      items: [],
      pagination: { limit: 20, offset: 0, total: 0, has_more: false },
    });
  });

  it('renders accessible query input, disclaimer, and empty states', async () => {
    render(<AIAnalystPage />);

    expect(
      screen.getByRole('heading', { name: /AI Financial Assistant/i })
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText(/Ask the AI Financial Assistant/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/decision-support interpretations only/i)
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/No conversations yet/i)).toBeInTheDocument();
    });
  });

  it('sends query on Enter, shows loading state, and visually separates actual data, calculated values, and AI interpretation', async () => {
    const user = userEvent.setup();
    let resolveSend!: (value: AIChatResponse) => void;
    vi.mocked(aiService.sendChat).mockImplementation(
      () =>
        new Promise<AIChatResponse>((resolve) => {
          resolveSend = resolve;
        })
    );

    render(<AIAnalystPage />);
    await waitFor(() => expect(aiService.listConversations).toHaveBeenCalled());

    const input = screen.getByLabelText(/Ask the AI Financial Assistant/i);
    await user.type(input, 'Analyze AAPL recent performance{Enter}');

    // Generating / loading state visible while request is in flight
    expect(screen.getByRole('status', { name: /Generating AI response/i })).toBeInTheDocument();

    resolveSend(SAMPLE_CHAT_RESPONSE);

    await waitFor(() => {
      expect(screen.getByTestId('actual-data-section')).toBeInTheDocument();
    });

    const actualSection = screen.getByTestId('actual-data-section');
    const calculatedSection = screen.getByTestId('calculated-values-section');
    const interpretationSection = screen.getByTestId('ai-interpretation-section');

    expect(within(actualSection).getByText(/Actual MarketLens Data/i)).toBeInTheDocument();
    expect(within(actualSection).getByText('224.23')).toBeInTheDocument();
    expect(within(actualSection).getByText(/market-service • stock_quote \(AAPL\)/i)).toBeInTheDocument();

    expect(within(calculatedSection).getByText(/Calculated Values/i)).toBeInTheDocument();
    expect(within(calculatedSection).getByText('+0.83%')).toBeInTheDocument();

    expect(within(interpretationSection).getByText(/AI Interpretation/i)).toBeInTheDocument();
    expect(
      within(interpretationSection).getByText(/AAPL traded modestly higher/i)
    ).toBeInTheDocument();
    expect(
      within(interpretationSection).getByText(/not constitute financial advice/i)
    ).toBeInTheDocument();
  });

  it('displays timeout error state and recovers cleanly when Retry is clicked', async () => {
    const user = userEvent.setup();
    vi.mocked(aiService.sendChat)
      .mockRejectedValueOnce(new ApiError(504, 'AI_TIMEOUT', 'Provider timed out.'))
      .mockResolvedValueOnce(SAMPLE_CHAT_RESPONSE);

    render(<AIAnalystPage />);
    await waitFor(() => expect(aiService.listConversations).toHaveBeenCalled());

    const input = screen.getByLabelText(/Ask the AI Financial Assistant/i);
    await user.type(input, 'Analyze AAPL');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    const alert = await screen.findByTestId('chat-error-alert');
    expect(within(alert).getByText(/Request Timed Out/i)).toBeInTheDocument();
    expect(within(alert).getByText('AI_TIMEOUT')).toBeInTheDocument();

    await user.click(within(alert).getByRole('button', { name: /Retry/i }));

    await waitFor(() => {
      expect(screen.getByTestId('ai-interpretation-section')).toBeInTheDocument();
    });
    expect(aiService.sendChat).toHaveBeenCalledTimes(2);
  });

  it('displays missing-context and failed-request error states clearly', async () => {
    const user = userEvent.setup();
    vi.mocked(aiService.sendChat)
      .mockRejectedValueOnce(
        new ApiError(422, 'AI_MISSING_CONTEXT', 'No ticker detected.')
      )
      .mockRejectedValueOnce(
        new ApiError(502, 'AI_PROVIDER_ERROR', 'Upstream LLM failed.')
      );

    render(<AIAnalystPage />);
    await waitFor(() => expect(aiService.listConversations).toHaveBeenCalled());

    const input = screen.getByLabelText(/Ask the AI Financial Assistant/i);
    await user.type(input, 'Hello there');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    let alert = await screen.findByTestId('chat-error-alert');
    expect(within(alert).getByText(/Missing Market Context/i)).toBeInTheDocument();
    expect(within(alert).getByText('AI_MISSING_CONTEXT')).toBeInTheDocument();

    await user.click(within(alert).getByRole('button', { name: /Retry/i }));

    alert = await screen.findByTestId('chat-error-alert');
    expect(within(alert).getByText(/AI Request Failed/i)).toBeInTheDocument();
    expect(within(alert).getByText('AI_PROVIDER_ERROR')).toBeInTheDocument();
  });

  it('loads conversation history, selects a conversation, and deletes it', async () => {
    const user = userEvent.setup();
    vi.mocked(aiService.listConversations).mockResolvedValue({
      items: [
        {
          id: 'conv-1',
          title: 'AAPL: Recent momentum',
          created_at: '2026-12-25T09:00:00Z',
          updated_at: '2026-12-25T10:00:00Z',
        },
      ],
      pagination: { limit: 20, offset: 0, total: 1, has_more: false },
    });
    vi.mocked(aiService.getConversation).mockResolvedValue({
      conversation: {
        id: 'conv-1',
        title: 'AAPL: Recent momentum',
        created_at: '2026-12-25T09:00:00Z',
        updated_at: '2026-12-25T10:00:00Z',
      },
      messages: [
        {
          id: 'msg-1',
          conversation_id: 'conv-1',
          role: 'user',
          content: 'Analyze AAPL',
          created_at: '2026-12-25T09:59:00Z',
        },
        {
          id: 'msg-2',
          conversation_id: 'conv-1',
          role: 'assistant',
          content: SAMPLE_CHAT_RESPONSE.ai_interpretation.message,
          actual_data: SAMPLE_CHAT_RESPONSE.actual_data,
          calculated_values: SAMPLE_CHAT_RESPONSE.calculated_values,
          ai_interpretation: SAMPLE_CHAT_RESPONSE.ai_interpretation,
          context_sources: SAMPLE_CHAT_RESPONSE.context_sources,
          created_at: '2026-12-25T10:00:00Z',
        },
      ],
    });
    vi.mocked(aiService.deleteConversation).mockResolvedValue({
      deleted: true,
      id: 'conv-1',
    });

    render(<AIAnalystPage />);

    const convButton = await screen.findByRole('button', {
      name: /^AAPL: Recent momentum/i,
    });
    await user.click(convButton);

    await waitFor(() => {
      expect(screen.getByTestId('user-message')).toBeInTheDocument();
      expect(screen.getByTestId('assistant-message')).toBeInTheDocument();
    });

    const deleteButton = screen.getByRole('button', {
      name: /Delete conversation AAPL: Recent momentum/i,
    });
    await user.click(deleteButton);

    await waitFor(() => {
      expect(aiService.deleteConversation).toHaveBeenCalledWith('conv-1');
      expect(screen.getByText(/No conversations yet/i)).toBeInTheDocument();
    });
  });
});