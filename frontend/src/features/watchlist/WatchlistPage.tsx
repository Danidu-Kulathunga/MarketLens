import React, { useCallback, useEffect, useState } from 'react';
import {
  Plus,
  Search,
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
  AddWatchlistItemPayload,
  portfolioService,
  WatchlistDto,
} from '@/services/portfolioService';
import { WatchlistTable } from './components/WatchlistTable';
import { AddAssetModal } from './components/AddAssetModal';

function extractErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export const WatchlistPage: React.FC = () => {
  const [watchlists, setWatchlists] = useState<WatchlistDto[]>([]);
  const [selectedWatchlistId, setSelectedWatchlistId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [pageError, setPageError] = useState<string | null>(null);
  const [feedbackMessage, setFeedbackMessage] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [sortOption, setSortOption] = useState<'change' | 'price' | 'symbol'>('change');

  // Watchlist modals
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isRenameOpen, setIsRenameOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [watchlistNameInput, setWatchlistNameInput] = useState('');
  const [modalError, setModalError] = useState<string | null>(null);
  const [isMutating, setIsMutating] = useState(false);

  // Add item modal
  const [isAddAssetOpen, setIsAddAssetOpen] = useState(false);
  const [addItemError, setAddItemError] = useState<string | null>(null);

  const activeWatchlist = watchlists.find((w) => w.id === selectedWatchlistId) || null;

  const loadWatchlists = useCallback(async (preferredId?: string | null) => {
    setIsLoading(true);
    setPageError(null);
    try {
      const list = await portfolioService.listWatchlists();
      setWatchlists(list);
      setLastUpdatedAt(new Date().toISOString());
      if (list.length === 0) {
        setSelectedWatchlistId(null);
        return;
      }
      const nextId =
        preferredId && list.some((w) => w.id === preferredId) ? preferredId : list[0].id;
      setSelectedWatchlistId(nextId);
    } catch (err) {
      setPageError(extractErrorMessage(err, 'Unable to load watchlists.'));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadWatchlists();
  }, [loadWatchlists]);

  const handleCreateWatchlist = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = watchlistNameInput.trim();
    if (!trimmed) {
      setModalError('Watchlist name is required.');
      return;
    }
    setIsMutating(true);
    setModalError(null);
    try {
      const created = await portfolioService.createWatchlist({ name: trimmed });
      setIsCreateOpen(false);
      setFeedbackMessage(`Created watchlist "${created.name}".`);
      await loadWatchlists(created.id);
    } catch (err) {
      setModalError(extractErrorMessage(err, 'Failed to create watchlist.'));
    } finally {
      setIsMutating(false);
    }
  };

  const handleRenameWatchlist = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWatchlist) return;
    const trimmed = watchlistNameInput.trim();
    if (!trimmed) {
      setModalError('Watchlist name is required.');
      return;
    }
    setIsMutating(true);
    setModalError(null);
    try {
      const updated = await portfolioService.updateWatchlist(activeWatchlist.id, { name: trimmed });
      setIsRenameOpen(false);
      setFeedbackMessage(`Renamed watchlist to "${updated.name}".`);
      await loadWatchlists(updated.id);
    } catch (err) {
      setModalError(extractErrorMessage(err, 'Failed to rename watchlist.'));
    } finally {
      setIsMutating(false);
    }
  };

  const handleDeleteWatchlist = async () => {
    if (!activeWatchlist) return;
    setIsMutating(true);
    setModalError(null);
    try {
      const deleted = await portfolioService.deleteWatchlist(activeWatchlist.id);
      setIsDeleteOpen(false);
      setFeedbackMessage(`Deleted watchlist "${deleted.name}".`);
      await loadWatchlists(null);
    } catch (err) {
      setModalError(extractErrorMessage(err, 'Failed to delete watchlist.'));
    } finally {
      setIsMutating(false);
    }
  };

  const handleAddItem = async (payload: AddWatchlistItemPayload) => {
    if (!activeWatchlist) return;
    setIsMutating(true);
    setAddItemError(null);
    try {
      const added = await portfolioService.addWatchlistItem(activeWatchlist.id, payload);
      setIsAddAssetOpen(false);
      setFeedbackMessage(`Added ${added.symbol} to "${activeWatchlist.name}".`);
      await loadWatchlists(activeWatchlist.id);
    } catch (err) {
      setAddItemError(extractErrorMessage(err, 'Failed to add instrument to watchlist.'));
    } finally {
      setIsMutating(false);
    }
  };

  const handleRemoveItem = async (symbol: string) => {
    if (!activeWatchlist) return;
    setPageError(null);
    try {
      await portfolioService.removeWatchlistItem(activeWatchlist.id, symbol);
      setFeedbackMessage(`Removed ${symbol} from "${activeWatchlist.name}".`);
      await loadWatchlists(activeWatchlist.id);
    } catch (err) {
      setPageError(extractErrorMessage(err, `Failed to remove ${symbol}.`));
    }
  };

  const filteredItems = (activeWatchlist?.items || [])
    .filter((item) => {
      const q = search.trim().toLowerCase();
      if (!q) return true;
      return (
        item.symbol.toLowerCase().includes(q) ||
        item.companyName.toLowerCase().includes(q)
      );
    })
    .sort((a, b) => {
      if (sortOption === 'change') return (b.changePercent ?? -Infinity) - (a.changePercent ?? -Infinity);
      if (sortOption === 'price') return (b.currentPrice ?? -Infinity) - (a.currentPrice ?? -Infinity);
      return a.symbol.localeCompare(b.symbol);
    });

  const hasStalePrices = (activeWatchlist?.items || []).some((item) => item.priceStale);
  const freshnessLabel = hasStalePrices ? 'Fallback seed prices (stale)' : 'Live M1 prices';

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-gray-900 tracking-tight">Watchlists</h1>
          <p className="text-xs text-gray-500 mt-1">
            Track instruments with current prices, daily % changes, and quick asset navigation
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            onClick={() => {
              setWatchlistNameInput('');
              setModalError(null);
              setIsCreateOpen(true);
            }}
            variant="outline"
            size="sm"
          >
            <FolderPlus className="w-4 h-4 mr-1.5" aria-hidden="true" />
            New Watchlist
          </Button>
          {activeWatchlist && (
            <Button
              type="button"
              onClick={() => {
                setAddItemError(null);
                setIsAddAssetOpen(true);
              }}
              variant="primary"
              size="sm"
            >
              <Plus className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Add Instrument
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
            onClick={() => void loadWatchlists(selectedWatchlistId)}
          >
            <RefreshCw className="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
            Retry
          </Button>
        </div>
      )}

      {/* Loading / Empty / Loaded Content */}
      {isLoading ? (
        <div role="status" aria-label="Loading watchlists" className="space-y-4">
          <div className="h-14 rounded-xl bg-gray-100 animate-pulse" />
          <div className="h-64 rounded-xl bg-gray-100 animate-pulse" />
        </div>
      ) : watchlists.length === 0 && !pageError ? (
        <div className="bg-white rounded-2xl border border-gray-200 p-12 text-center space-y-3 shadow-xs">
          <h2 className="text-lg font-bold text-gray-900">No watchlists yet</h2>
          <p className="text-xs text-gray-500 max-w-md mx-auto">
            Create your first watchlist to monitor stocks, view latest prices and daily percentage
            changes, and jump directly to Asset Detail pages.
          </p>
          <div className="pt-2">
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => {
                setWatchlistNameInput('');
                setModalError(null);
                setIsCreateOpen(true);
              }}
            >
              <FolderPlus className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Create Watchlist
            </Button>
          </div>
        </div>
      ) : activeWatchlist ? (
        <>
          {/* Watchlist Selector & Actions Bar */}
          <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="watchlist-selector" className="text-xs font-semibold text-gray-600">
                Active Watchlist
              </label>
              <select
                id="watchlist-selector"
                value={activeWatchlist.id}
                onChange={(e) => {
                  setSelectedWatchlistId(e.target.value);
                  setFeedbackMessage(null);
                }}
                className="border border-gray-300 rounded-lg px-3 py-1.5 text-sm font-semibold text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {watchlists.map((wl) => (
                  <option key={wl.id} value={wl.id}>
                    {wl.name} ({wl.itemsCount})
                  </option>
                ))}
              </select>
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
                onClick={() => void loadWatchlists(activeWatchlist.id)}
              >
                <RefreshCw className="w-3.5 h-3.5 mr-1" aria-hidden="true" />
                Refresh
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setWatchlistNameInput(activeWatchlist.name);
                  setModalError(null);
                  setIsRenameOpen(true);
                }}
              >
                <Pencil className="w-3.5 h-3.5 mr-1" aria-hidden="true" />
                Rename
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setModalError(null);
                  setIsDeleteOpen(true);
                }}
                className="text-rose-600 border-rose-200 hover:bg-rose-50"
              >
                <Trash2 className="w-3.5 h-3.5 mr-1" aria-hidden="true" />
                Delete
              </Button>
            </div>
          </div>

          {/* Search & Sort Bar */}
          <div
            role="search"
            className="flex flex-col sm:flex-row items-center justify-between gap-3 bg-white p-3 rounded-xl border border-gray-200"
          >
            <div className="relative w-full sm:w-72">
              <label htmlFor="watchlist-search" className="sr-only">
                Filter watchlist by symbol or company name
              </label>
              <Search
                className="w-4 h-4 text-gray-400 absolute left-3 top-2.5 pointer-events-none"
                aria-hidden="true"
              />
              <input
                id="watchlist-search"
                type="search"
                spellCheck={false}
                placeholder="Filter by symbol or company..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-9 pr-3 py-1.5 text-xs border border-gray-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div className="flex items-center gap-2 w-full sm:w-auto justify-end text-xs">
              <label htmlFor="watchlist-sort" className="text-gray-500 font-medium">
                Sort by:
              </label>
              <select
                id="watchlist-sort"
                value={sortOption}
                onChange={(e) => setSortOption(e.target.value as 'change' | 'price' | 'symbol')}
                className="border border-gray-200 rounded-lg px-2.5 py-1 text-xs bg-white text-gray-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="change">Highest Daily Change %</option>
                <option value="price">Highest Price</option>
                <option value="symbol">Ticker (A-Z)</option>
              </select>
            </div>
          </div>

          {/* Main Watchlist Table */}
          <WatchlistTable
            items={filteredItems}
            onRemoveItem={(sym) => void handleRemoveItem(sym)}
            onOpenAdd={() => {
              setAddItemError(null);
              setIsAddAssetOpen(true);
            }}
          />
        </>
      ) : null}

      {/* Create Watchlist Modal */}
      <Modal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        title="Create Watchlist"
      >
        <form onSubmit={handleCreateWatchlist} noValidate className="space-y-4">
          {modalError && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
            >
              {modalError}
            </div>
          )}
          <div>
            <label htmlFor="create-watchlist-name" className="block text-xs font-semibold text-gray-700 mb-1">
              Watchlist Name <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="create-watchlist-name"
              name="name"
              type="text"
              required
              maxLength={100}
              value={watchlistNameInput}
              onChange={(e) => setWatchlistNameInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              placeholder="e.g. CSE Blue Chips"
            />
          </div>
          <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
            <Button type="button" variant="outline" size="sm" onClick={() => setIsCreateOpen(false)} disabled={isMutating}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={isMutating}>
              {isMutating ? 'Creating...' : 'Create Watchlist'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Rename Watchlist Modal */}
      <Modal
        isOpen={isRenameOpen}
        onClose={() => setIsRenameOpen(false)}
        title="Rename Watchlist"
      >
        <form onSubmit={handleRenameWatchlist} noValidate className="space-y-4">
          {modalError && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
            >
              {modalError}
            </div>
          )}
          <div>
            <label htmlFor="rename-watchlist-name" className="block text-xs font-semibold text-gray-700 mb-1">
              Watchlist Name <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="rename-watchlist-name"
              name="name"
              type="text"
              required
              maxLength={100}
              value={watchlistNameInput}
              onChange={(e) => setWatchlistNameInput(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>
          <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
            <Button type="button" variant="outline" size="sm" onClick={() => setIsRenameOpen(false)} disabled={isMutating}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={isMutating}>
              {isMutating ? 'Saving...' : 'Save Changes'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Watchlist Confirmation Modal */}
      <Modal
        isOpen={isDeleteOpen}
        onClose={() => setIsDeleteOpen(false)}
        title="Delete Watchlist"
        subtitle="This removes the watchlist and all tracked symbols inside it."
      >
        <div className="space-y-4">
          {modalError && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
            >
              {modalError}
            </div>
          )}
          <p className="text-sm text-gray-700">
            Are you sure you want to delete{' '}
            <span className="font-bold text-gray-900">{activeWatchlist?.name}</span>?
          </p>
          <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
            <Button type="button" variant="outline" size="sm" onClick={() => setIsDeleteOpen(false)} disabled={isMutating}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => void handleDeleteWatchlist()}
              disabled={isMutating}
              className="bg-rose-600 hover:bg-rose-700"
            >
              {isMutating ? 'Deleting...' : 'Confirm Delete'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Add Instrument Modal */}
      <AddAssetModal
        isOpen={isAddAssetOpen}
        onClose={() => setIsAddAssetOpen(false)}
        onSubmit={handleAddItem}
        serverError={addItemError}
        isSubmitting={isMutating}
      />
    </div>
  );
};
