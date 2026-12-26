import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import {
  AddWatchlistItemPayload,
  InstrumentSearchResult,
  portfolioService,
} from '@/services/portfolioService';

interface AddAssetModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (payload: AddWatchlistItemPayload) => Promise<void>;
  serverError: string | null;
  isSubmitting: boolean;
}

export const AddAssetModal: React.FC<AddAssetModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  serverError,
  isSubmitting,
}) => {
  const [symbol, setSymbol] = useState('');
  const [notes, setNotes] = useState('');
  const [clientError, setClientError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<InstrumentSearchResult[]>([]);

  useEffect(() => {
    if (!isOpen) {
      setSymbol('');
      setNotes('');
      setClientError(null);
      setSuggestions([]);
    }
  }, [isOpen]);

  useEffect(() => {
    const query = symbol.trim();
    if (!isOpen || query.length < 2) {
      setSuggestions([]);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      const results = await portfolioService.searchInstruments(query);
      if (!cancelled) {
        setSuggestions(results);
      }
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [symbol, isOpen]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = symbol.trim().toUpperCase();
    if (!trimmed) {
      setClientError('Ticker symbol is required.');
      return;
    }
    setClientError(null);
    await onSubmit({
      symbol: trimmed,
      notes: notes.trim() || undefined,
    });
  };

  const displayError = clientError || serverError;

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Add Instrument to Watchlist">
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {displayError && (
          <div
            role="alert"
            className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
          >
            {displayError}
          </div>
        )}

        <div>
          <label htmlFor="watchlist-symbol" className="block text-xs font-semibold text-gray-700 mb-1">
            Instrument Symbol <span aria-hidden="true" className="text-rose-600">*</span>
          </label>
          <div className="relative">
            <Search
              className="w-4 h-4 text-gray-400 absolute left-3 top-2.5 pointer-events-none"
              aria-hidden="true"
            />
            <input
              id="watchlist-symbol"
              name="symbol"
              type="text"
              required
              spellCheck={false}
              autoCapitalize="characters"
              autoComplete="off"
              value={symbol}
              onChange={(e) => {
                setSymbol(e.target.value);
                setClientError(null);
              }}
              aria-invalid={Boolean(displayError)}
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm font-mono uppercase focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              placeholder="e.g. AAPL or COMB.N0000"
            />
          </div>
          {suggestions.length > 0 && (
            <ul
              aria-label="Matching instruments"
              className="mt-1.5 border border-gray-200 rounded-lg divide-y divide-gray-100 max-h-36 overflow-y-auto bg-white"
            >
              {suggestions.map((item) => (
                <li key={item.symbol}>
                  <button
                    type="button"
                    onClick={() => {
                      setSymbol(item.symbol);
                      setSuggestions([]);
                    }}
                    className="w-full px-3 py-2 text-left text-xs hover:bg-indigo-50 flex items-center justify-between"
                  >
                    <span className="font-mono font-bold text-gray-900">{item.symbol}</span>
                    <span className="text-gray-500 truncate ml-2">{item.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div>
          <label htmlFor="watchlist-item-notes" className="block text-xs font-semibold text-gray-700 mb-1">
            Notes (Optional)
          </label>
          <input
            id="watchlist-item-notes"
            name="notes"
            type="text"
            maxLength={300}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            placeholder="e.g. Earnings watch"
          />
        </div>

        <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
          <Button type="button" variant="outline" size="sm" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" size="sm" disabled={isSubmitting}>
            {isSubmitting ? 'Adding...' : 'Add Instrument'}
          </Button>
        </div>
      </form>
    </Modal>
  );
};
