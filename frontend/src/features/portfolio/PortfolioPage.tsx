import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Plus,
  Pencil,
  Trash2,
  RefreshCw,
  FolderPlus,
  AlertCircle,
  CheckCircle2,
  Clock,
} from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { ApiError } from '@/services/apiClient';
import {
  CreateHoldingPayload,
  HoldingDto,
  PortfolioDto,
  PortfolioHoldingsDto,
  portfolioService,
  UpdateHoldingPayload,
} from '@/services/portfolioService';
import { PortfolioMetricsGrid } from './components/PortfolioMetricsGrid';
import { HoldingsTable } from './components/HoldingsTable';
import { AddHoldingModal } from './components/AddHoldingModal';
import { EditHoldingModal } from './components/EditHoldingModal';

function extractFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details)) {
    return {};
  }
  const map: Record<string, string> = {};
  for (const item of error.details) {
    if (item.field) {
      map[item.field] = item.issue;
    }
  }
  return map;
}

function extractMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return error.message || fallback;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

export const PortfolioPage: React.FC = () => {
  const navigate = useNavigate();

  const [portfolios, setPortfolios] = useState<PortfolioDto[]>([]);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<string | null>(null);
  const [holdingsView, setHoldingsView] = useState<PortfolioHoldingsDto | null>(null);

  const [isLoadingPortfolios, setIsLoadingPortfolios] = useState(true);
  const [isLoadingHoldings, setIsLoadingHoldings] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);
  const [feedbackMessage, setFeedbackMessage] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);

  // Portfolio modals (create, rename, delete confirm)
  const [isCreatePortfolioOpen, setIsCreatePortfolioOpen] = useState(false);
  const [isRenamePortfolioOpen, setIsRenamePortfolioOpen] = useState(false);
  const [isDeletePortfolioOpen, setIsDeletePortfolioOpen] = useState(false);
  const [portfolioNameInput, setPortfolioNameInput] = useState('');
  const [portfolioDescInput, setPortfolioDescInput] = useState('');
  const [portfolioCurrencyInput, setPortfolioCurrencyInput] = useState('USD');
  const [portfolioFormError, setPortfolioFormError] = useState<string | null>(null);
  const [isMutatingPortfolio, setIsMutatingPortfolio] = useState(false);

  // Holding modals
  const [isAddHoldingOpen, setIsAddHoldingOpen] = useState(false);
  const [editingHolding, setEditingHolding] = useState<HoldingDto | null>(null);
  const [holdingFormError, setHoldingFormError] = useState<string | null>(null);
  const [holdingFieldErrors, setHoldingFieldErrors] = useState<Record<string, string>>({});
  const [isMutatingHolding, setIsMutatingHolding] = useState(false);

  const selectedPortfolio = portfolios.find((p) => p.id === selectedPortfolioId) || null;

  const loadHoldings = useCallback(async (portfolioId: string) => {
    setIsLoadingHoldings(true);
    setPageError(null);
    try {
      const data = await portfolioService.getHoldings(portfolioId);
      setHoldingsView(data);
      setLastUpdatedAt(new Date().toISOString());
    } catch (err) {
      setPageError(extractMessage(err, 'Failed to load portfolio holdings.'));
      setHoldingsView(null);
    } finally {
      setIsLoadingHoldings(false);
    }
  }, []);

  const loadPortfolios = useCallback(
    async (preferredId?: string | null) => {
      setIsLoadingPortfolios(true);
      setPageError(null);
      try {
        const list = await portfolioService.listPortfolios();
        setPortfolios(list);
        if (list.length === 0) {
          setSelectedPortfolioId(null);
          setHoldingsView(null);
          return;
        }
        const nextId =
          preferredId && list.some((p) => p.id === preferredId)
            ? preferredId
            : list[0].id;
        setSelectedPortfolioId(nextId);
        await loadHoldings(nextId);
      } catch (err) {
        setPageError(extractMessage(err, 'Unable to load portfolios.'));
      } finally {
        setIsLoadingPortfolios(false);
      }
    },
    [loadHoldings]
  );

  useEffect(() => {
    void loadPortfolios();
  }, [loadPortfolios]);

  const handleSelectPortfolio = (id: string) => {
    setSelectedPortfolioId(id);
    setFeedbackMessage(null);
    void loadHoldings(id);
  };

  const openCreatePortfolio = () => {
    setPortfolioNameInput('');
    setPortfolioDescInput('');
    setPortfolioCurrencyInput('USD');
    setPortfolioFormError(null);
    setIsCreatePortfolioOpen(true);
  };

  const openRenamePortfolio = () => {
    if (!selectedPortfolio) return;
    setPortfolioNameInput(selectedPortfolio.name);
    setPortfolioDescInput(selectedPortfolio.description || '');
    setPortfolioCurrencyInput(selectedPortfolio.currency || 'USD');
    setPortfolioFormError(null);
    setIsRenamePortfolioOpen(true);
  };

  const handleCreatePortfolio = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = portfolioNameInput.trim();
    if (!trimmed) {
      setPortfolioFormError('Portfolio name is required.');
      return;
    }
    setIsMutatingPortfolio(true);
    setPortfolioFormError(null);
    try {
      const created = await portfolioService.createPortfolio({
        name: trimmed,
        description: portfolioDescInput.trim() || undefined,
        currency: portfolioCurrencyInput.trim().toUpperCase() || 'USD',
      });
      setIsCreatePortfolioOpen(false);
      setFeedbackMessage(`Created portfolio "${created.name}".`);
      await loadPortfolios(created.id);
    } catch (err) {
      setPortfolioFormError(extractMessage(err, 'Failed to create portfolio.'));
    } finally {
      setIsMutatingPortfolio(false);
    }
  };

  const handleRenamePortfolio = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPortfolio) return;
    const trimmed = portfolioNameInput.trim();
    if (!trimmed) {
      setPortfolioFormError('Portfolio name is required.');
      return;
    }
    setIsMutatingPortfolio(true);
    setPortfolioFormError(null);
    try {
      const updated = await portfolioService.updatePortfolio(selectedPortfolio.id, {
        name: trimmed,
        description: portfolioDescInput.trim() || undefined,
        currency: portfolioCurrencyInput.trim().toUpperCase() || selectedPortfolio.currency,
      });
      setIsRenamePortfolioOpen(false);
      setFeedbackMessage(`Updated portfolio "${updated.name}".`);
      await loadPortfolios(updated.id);
    } catch (err) {
      setPortfolioFormError(extractMessage(err, 'Failed to update portfolio.'));
    } finally {
      setIsMutatingPortfolio(false);
    }
  };

  const handleDeletePortfolio = async () => {
    if (!selectedPortfolio) return;
    setIsMutatingPortfolio(true);
    setPortfolioFormError(null);
    try {
      const deleted = await portfolioService.deletePortfolio(selectedPortfolio.id);
      setIsDeletePortfolioOpen(false);
      setFeedbackMessage(`Deleted portfolio "${deleted.name}".`);
      await loadPortfolios(null);
    } catch (err) {
      setPortfolioFormError(extractMessage(err, 'Failed to delete portfolio.'));
    } finally {
      setIsMutatingPortfolio(false);
    }
  };

  const handleAddHolding = async (payload: CreateHoldingPayload) => {
    if (!selectedPortfolioId) return;
    setIsMutatingHolding(true);
    setHoldingFormError(null);
    setHoldingFieldErrors({});
    try {
      const created = await portfolioService.addHolding(selectedPortfolioId, payload);
      setIsAddHoldingOpen(false);
      setFeedbackMessage(`Added ${created.symbol} holding to portfolio.`);
      await loadHoldings(selectedPortfolioId);
    } catch (err) {
      setHoldingFormError(extractMessage(err, 'Failed to add holding.'));
      setHoldingFieldErrors(extractFieldErrors(err));
    } finally {
      setIsMutatingHolding(false);
    }
  };

  const handleUpdateHolding = async (holdingId: string, payload: UpdateHoldingPayload) => {
    if (!selectedPortfolioId) return;
    setIsMutatingHolding(true);
    setHoldingFormError(null);
    try {
      const updated = await portfolioService.updateHolding(selectedPortfolioId, holdingId, payload);
      setEditingHolding(null);
      setFeedbackMessage(`Updated ${updated.symbol} holding.`);
      await loadHoldings(selectedPortfolioId);
    } catch (err) {
      setHoldingFormError(extractMessage(err, 'Failed to update holding.'));
    } finally {
      setIsMutatingHolding(false);
    }
  };

  const handleRemoveHolding = async (holding: HoldingDto) => {
    if (!selectedPortfolioId) return;
    setPageError(null);
    try {
      await portfolioService.deleteHolding(selectedPortfolioId, holding.id);
      setFeedbackMessage(`Removed ${holding.symbol} from portfolio.`);
      await loadHoldings(selectedPortfolioId);
    } catch (err) {
      setPageError(extractMessage(err, `Failed to remove ${holding.symbol}.`));
    }
  };

  const freshnessLabel = holdingsView?.summary.priceStale
    ? 'Fallback seed prices (stale)'
    : 'Live M1 prices';

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-gray-900 tracking-tight">Portfolio Management</h1>
          <p className="text-xs text-gray-500 mt-1">
            Manage portfolios, record existing holdings, and monitor backend-calculated valuation
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" onClick={openCreatePortfolio} variant="outline" size="sm">
            <FolderPlus className="w-4 h-4 mr-1.5" aria-hidden="true" />
            New Portfolio
          </Button>
          {selectedPortfolio && (
            <Button
              type="button"
              onClick={() => {
                setHoldingFormError(null);
                setHoldingFieldErrors({});
                setIsAddHoldingOpen(true);
              }}
              variant="primary"
              size="sm"
            >
              <Plus className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Add Holding
            </Button>
          )}
        </div>
      </div>

      {/* Status & Error Banners */}
      {feedbackMessage && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 font-medium"
        >
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" aria-hidden="true" />
            {feedbackMessage}
          </span>
          <button
            type="button"
            onClick={() => setFeedbackMessage(null)}
            className="text-emerald-700 hover:underline font-semibold"
          >
            Dismiss
          </button>
        </div>
      )}

      {pageError && (
        <div
          role="alert"
          className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800"
        >
          <span className="inline-flex items-center gap-2 font-medium">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" aria-hidden="true" />
            {pageError}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadPortfolios(selectedPortfolioId)}
          >
            <RefreshCw className="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
            Retry
          </Button>
        </div>
      )}

      {/* Initial Loading Skeleton */}
      {isLoadingPortfolios ? (
        <div role="status" aria-label="Loading portfolios" className="space-y-4">
          <div className="h-14 rounded-xl bg-gray-100 animate-pulse" />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((key) => (
              <div key={key} className="h-28 rounded-xl bg-gray-100 animate-pulse" />
            ))}
          </div>
          <div className="h-64 rounded-xl bg-gray-100 animate-pulse" />
        </div>
      ) : portfolios.length === 0 && !pageError ? (
        /* Empty State: No Portfolio */
        <div className="bg-white rounded-2xl border border-gray-200 p-12 text-center space-y-3 shadow-xs">
          <h2 className="text-lg font-bold text-gray-900">No portfolios yet</h2>
          <p className="text-xs text-gray-500 max-w-md mx-auto">
            Create your first portfolio to enter existing stock holdings and track live market value
            and unrealized returns.
          </p>
          <div className="pt-2">
            <Button type="button" variant="primary" size="sm" onClick={openCreatePortfolio}>
              <FolderPlus className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Create Portfolio
            </Button>
          </div>
        </div>
      ) : selectedPortfolio ? (
        <>
          {/* Portfolio Selector & Actions Bar */}
          <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="portfolio-selector" className="text-xs font-semibold text-gray-600">
                Active Portfolio
              </label>
              <select
                id="portfolio-selector"
                value={selectedPortfolio.id}
                onChange={(e) => handleSelectPortfolio(e.target.value)}
                className="border border-gray-300 rounded-lg px-3 py-1.5 text-sm font-semibold text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {portfolios.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.currency})
                  </option>
                ))}
              </select>
              {selectedPortfolio.description && (
                <span className="text-xs text-gray-500">{selectedPortfolio.description}</span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {lastUpdatedAt && (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-1 rounded-full bg-gray-100 text-gray-700">
                  <Clock className="w-3 h-3 text-gray-500" aria-hidden="true" />
                  <span>{freshnessLabel}</span>
                </span>
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void loadHoldings(selectedPortfolio.id)}
                disabled={isLoadingHoldings}
              >
                <RefreshCw className="w-3.5 h-3.5 mr-1" aria-hidden="true" />
                Refresh
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={openRenamePortfolio}>
                <Pencil className="w-3.5 h-3.5 mr-1" aria-hidden="true" />
                Rename
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setPortfolioFormError(null);
                  setIsDeletePortfolioOpen(true);
                }}
                className="text-rose-600 border-rose-200 hover:bg-rose-50"
              >
                <Trash2 className="w-3.5 h-3.5 mr-1" aria-hidden="true" />
                Delete
              </Button>
            </div>
          </div>

          {isLoadingHoldings ? (
            <div role="status" aria-label="Loading holdings" className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {[1, 2, 3, 4].map((key) => (
                  <div key={key} className="h-28 rounded-xl bg-gray-100 animate-pulse" />
                ))}
              </div>
              <div className="h-56 rounded-xl bg-gray-100 animate-pulse" />
            </div>
          ) : (
            holdingsView && (
              <>
                <PortfolioMetricsGrid
                  summary={holdingsView.summary}
                  currency={holdingsView.currency}
                />
                <HoldingsTable
                  holdings={holdingsView.holdings}
                  currency={holdingsView.currency}
                  onOpenEdit={(holding) => {
                    setHoldingFormError(null);
                    setEditingHolding(holding);
                  }}
                  onRemoveHolding={(holding) => void handleRemoveHolding(holding)}
                  onNavigateStock={(sym) => navigate(`/markets/${sym}`)}
                  onOpenAdd={() => {
                    setHoldingFormError(null);
                    setHoldingFieldErrors({});
                    setIsAddHoldingOpen(true);
                  }}
                />
              </>
            )
          )}
        </>
      ) : null}

      {/* Create Portfolio Modal */}
      <Modal
        isOpen={isCreatePortfolioOpen}
        onClose={() => setIsCreatePortfolioOpen(false)}
        title="Create Portfolio"
      >
        <form onSubmit={handleCreatePortfolio} noValidate className="space-y-4">
          {portfolioFormError && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
            >
              {portfolioFormError}
            </div>
          )}
          <div>
            <label htmlFor="create-portfolio-name" className="block text-xs font-semibold text-gray-700 mb-1">
              Portfolio Name <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="create-portfolio-name"
              name="name"
              type="text"
              required
              maxLength={100}
              value={portfolioNameInput}
              onChange={(e) => setPortfolioNameInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              placeholder="e.g. Core CSE Equity"
            />
          </div>
          <div>
            <label htmlFor="create-portfolio-currency" className="block text-xs font-semibold text-gray-700 mb-1">
              Currency
            </label>
            <select
              id="create-portfolio-currency"
              name="currency"
              value={portfolioCurrencyInput}
              onChange={(e) => setPortfolioCurrencyInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            >
              <option value="USD">USD — US Dollar</option>
              <option value="LKR">LKR — Sri Lankan Rupee</option>
            </select>
          </div>
          <div>
            <label htmlFor="create-portfolio-desc" className="block text-xs font-semibold text-gray-700 mb-1">
              Description (Optional)
            </label>
            <textarea
              id="create-portfolio-desc"
              name="description"
              rows={2}
              maxLength={500}
              value={portfolioDescInput}
              onChange={(e) => setPortfolioDescInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              placeholder="Optional investment objective"
            />
          </div>
          <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsCreatePortfolioOpen(false)}
              disabled={isMutatingPortfolio}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={isMutatingPortfolio}>
              {isMutatingPortfolio ? 'Creating...' : 'Create Portfolio'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Rename Portfolio Modal */}
      <Modal
        isOpen={isRenamePortfolioOpen}
        onClose={() => setIsRenamePortfolioOpen(false)}
        title="Rename Portfolio"
      >
        <form onSubmit={handleRenamePortfolio} noValidate className="space-y-4">
          {portfolioFormError && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
            >
              {portfolioFormError}
            </div>
          )}
          <div>
            <label htmlFor="rename-portfolio-name" className="block text-xs font-semibold text-gray-700 mb-1">
              Portfolio Name <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="rename-portfolio-name"
              name="name"
              type="text"
              required
              maxLength={100}
              value={portfolioNameInput}
              onChange={(e) => setPortfolioNameInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="rename-portfolio-desc" className="block text-xs font-semibold text-gray-700 mb-1">
              Description
            </label>
            <textarea
              id="rename-portfolio-desc"
              name="description"
              rows={2}
              maxLength={500}
              value={portfolioDescInput}
              onChange={(e) => setPortfolioDescInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>
          <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsRenamePortfolioOpen(false)}
              disabled={isMutatingPortfolio}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={isMutatingPortfolio}>
              {isMutatingPortfolio ? 'Saving...' : 'Save Changes'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Portfolio Confirmation Modal */}
      <Modal
        isOpen={isDeletePortfolioOpen}
        onClose={() => setIsDeletePortfolioOpen(false)}
        title="Delete Portfolio"
        subtitle="This action permanently deletes the portfolio and all of its holdings."
      >
        <div className="space-y-4">
          {portfolioFormError && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
            >
              {portfolioFormError}
            </div>
          )}
          <p className="text-sm text-gray-700">
            Are you sure you want to delete{' '}
            <span className="font-bold text-gray-900">{selectedPortfolio?.name}</span>?
          </p>
          <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsDeletePortfolioOpen(false)}
              disabled={isMutatingPortfolio}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => void handleDeletePortfolio()}
              disabled={isMutatingPortfolio}
              className="bg-rose-600 hover:bg-rose-700"
            >
              {isMutatingPortfolio ? 'Deleting...' : 'Confirm Delete'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Holding Modals */}
      <AddHoldingModal
        isOpen={isAddHoldingOpen}
        onClose={() => setIsAddHoldingOpen(false)}
        onSubmit={handleAddHolding}
        serverError={holdingFormError}
        fieldErrors={holdingFieldErrors}
        isSubmitting={isMutatingHolding}
      />

      <EditHoldingModal
        holding={editingHolding}
        onClose={() => setEditingHolding(null)}
        onSubmit={handleUpdateHolding}
        serverError={holdingFormError}
        isSubmitting={isMutatingHolding}
      />
    </div>
  );
};
