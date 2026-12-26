import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import {
  CreateHoldingPayload,
  InstrumentSearchResult,
  portfolioService,
} from '@/services/portfolioService';

interface AddHoldingModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (payload: CreateHoldingPayload) => Promise<void>;
  serverError: string | null;
  fieldErrors: Record<string, string>;
  isSubmitting: boolean;
}

export const AddHoldingModal: React.FC<AddHoldingModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  serverError,
  fieldErrors,
  isSubmitting,
}) => {
  const today = new Date().toISOString().split('T')[0];

  const [symbol, setSymbol] = useState('');
  const [quantity, setQuantity] = useState('');
  const [avgPurchasePrice, setAvgPurchasePrice] = useState('');
  const [purchaseDate, setPurchaseDate] = useState(today);
  const [notes, setNotes] = useState('');
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});
  const [suggestions, setSuggestions] = useState<InstrumentSearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);

  useEffect(() => {
    if (!isOpen) {
      setSymbol('');
      setQuantity('');
      setAvgPurchasePrice('');
      setPurchaseDate(today);
      setNotes('');
      setClientErrors({});
      setSuggestions([]);
    }
  }, [isOpen, today]);

  useEffect(() => {
    const query = symbol.trim();
    if (!isOpen || query.length < 2) {
      setSuggestions([]);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setIsSearching(true);
      try {
        const results = await portfolioService.searchInstruments(query);
        if (!cancelled) {
          setSuggestions(results);
        }
      } finally {
        if (!cancelled) {
          setIsSearching(false);
        }
      }
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [symbol, isOpen]);

  const mergedErrors = { ...fieldErrors, ...clientErrors };

  const clearError = (field: string) => {
    setClientErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  };

  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const nextErrors: Record<string, string> = {};
    const trimmedSymbol = symbol.trim().toUpperCase();
    const parsedQty = Number(quantity);
    const parsedPrice = Number(avgPurchasePrice);

    if (!trimmedSymbol) {
      nextErrors.symbol = 'Ticker symbol is required.';
    }
    if (!quantity.trim() || Number.isNaN(parsedQty) || parsedQty <= 0) {
      nextErrors.quantity = 'Quantity must be greater than 0.';
    }
    if (!avgPurchasePrice.trim() || Number.isNaN(parsedPrice) || parsedPrice < 0) {
      nextErrors.avgPurchasePrice = 'Purchase price must be 0 or greater.';
    }
    if (!purchaseDate) {
      nextErrors.purchaseDate = 'Purchase date is required.';
    } else if (purchaseDate > today) {
      nextErrors.purchaseDate = 'Purchase date cannot be in the future.';
    }
    if (notes.length > 500) {
      nextErrors.notes = 'Notes must be at most 500 characters.';
    }

    if (Object.keys(nextErrors).length > 0) {
      setClientErrors(nextErrors);
      return;
    }

    setClientErrors({});
    await onSubmit({
      symbol: trimmedSymbol,
      quantity: parsedQty,
      avgPurchasePrice: parsedPrice,
      purchaseDate,
      notes: notes.trim() || undefined,
    });
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Add Existing Holding"
      subtitle="Enter an existing position to track valuation and unrealized return"
    >
      <form onSubmit={handleFormSubmit} noValidate className="space-y-4">
        {serverError && (
          <div
            role="alert"
            className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
          >
            {serverError}
          </div>
        )}

        <div>
          <label htmlFor="holding-symbol" className="block text-xs font-semibold text-gray-700 mb-1">
            Instrument Symbol <span aria-hidden="true" className="text-rose-600">*</span>
          </label>
          <div className="relative">
            <Search
              className="w-4 h-4 text-gray-400 absolute left-3 top-2.5 pointer-events-none"
              aria-hidden="true"
            />
            <input
              id="holding-symbol"
              name="symbol"
              type="text"
              required
              spellCheck={false}
              autoCapitalize="characters"
              autoComplete="off"
              value={symbol}
              onChange={(e) => {
                setSymbol(e.target.value);
                clearError('symbol');
              }}
              aria-invalid={Boolean(mergedErrors.symbol)}
              aria-describedby={mergedErrors.symbol ? 'holding-symbol-error' : 'holding-symbol-help'}
              className={`w-full pl-9 pr-3 py-2 border rounded-lg text-sm font-mono uppercase focus:ring-2 focus:ring-indigo-500 focus:outline-none ${
                mergedErrors.symbol ? 'border-rose-400 bg-rose-50/40' : 'border-gray-300'
              }`}
              placeholder="e.g. AAPL or JKH.N0000"
            />
          </div>
          {mergedErrors.symbol ? (
            <p id="holding-symbol-error" className="text-xs text-rose-600 mt-1">
              {mergedErrors.symbol}
            </p>
          ) : (
            <p id="holding-symbol-help" className="text-[11px] text-gray-500 mt-1">
              {isSearching
                ? 'Searching MarketLens instruments...'
                : 'Search via Market Data service or enter a canonical ticker.'}
            </p>
          )}
          {suggestions.length > 0 && (
            <ul
              aria-label="Matching instruments"
              className="mt-1.5 border border-gray-200 rounded-lg divide-y divide-gray-100 max-h-36 overflow-y-auto bg-white shadow-xs"
            >
              {suggestions.map((item) => (
                <li key={item.symbol}>
                  <button
                    type="button"
                    onClick={() => {
                      setSymbol(item.symbol);
                      setSuggestions([]);
                      clearError('symbol');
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

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="holding-quantity" className="block text-xs font-semibold text-gray-700 mb-1">
              Quantity <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="holding-quantity"
              name="quantity"
              type="number"
              inputMode="decimal"
              step="any"
              min="0.000001"
              required
              value={quantity}
              onChange={(e) => {
                setQuantity(e.target.value);
                clearError('quantity');
              }}
              aria-invalid={Boolean(mergedErrors.quantity)}
              aria-describedby={mergedErrors.quantity ? 'holding-quantity-error' : undefined}
              className={`w-full px-3 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none ${
                mergedErrors.quantity ? 'border-rose-400 bg-rose-50/40' : 'border-gray-300'
              }`}
              placeholder="e.g. 25"
            />
            {mergedErrors.quantity && (
              <p id="holding-quantity-error" className="text-xs text-rose-600 mt-1">
                {mergedErrors.quantity}
              </p>
            )}
          </div>

          <div>
            <label htmlFor="holding-price" className="block text-xs font-semibold text-gray-700 mb-1">
              Avg Purchase Price <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="holding-price"
              name="avgPurchasePrice"
              type="number"
              inputMode="decimal"
              step="any"
              min="0"
              required
              value={avgPurchasePrice}
              onChange={(e) => {
                setAvgPurchasePrice(e.target.value);
                clearError('avgPurchasePrice');
              }}
              aria-invalid={Boolean(mergedErrors.avgPurchasePrice)}
              aria-describedby={mergedErrors.avgPurchasePrice ? 'holding-price-error' : undefined}
              className={`w-full px-3 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none ${
                mergedErrors.avgPurchasePrice ? 'border-rose-400 bg-rose-50/40' : 'border-gray-300'
              }`}
              placeholder="e.g. 185.00"
            />
            {mergedErrors.avgPurchasePrice && (
              <p id="holding-price-error" className="text-xs text-rose-600 mt-1">
                {mergedErrors.avgPurchasePrice}
              </p>
            )}
          </div>
        </div>

        <div>
          <label htmlFor="holding-date" className="block text-xs font-semibold text-gray-700 mb-1">
            Purchase Date <span aria-hidden="true" className="text-rose-600">*</span>
          </label>
          <input
            id="holding-date"
            name="purchaseDate"
            type="date"
            max={today}
            required
            value={purchaseDate}
            onChange={(e) => {
              setPurchaseDate(e.target.value);
              clearError('purchaseDate');
            }}
            aria-invalid={Boolean(mergedErrors.purchaseDate)}
            aria-describedby={mergedErrors.purchaseDate ? 'holding-date-error' : undefined}
            className={`w-full px-3 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none ${
              mergedErrors.purchaseDate ? 'border-rose-400 bg-rose-50/40' : 'border-gray-300'
            }`}
          />
          {mergedErrors.purchaseDate && (
            <p id="holding-date-error" className="text-xs text-rose-600 mt-1">
              {mergedErrors.purchaseDate}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="holding-notes" className="block text-xs font-semibold text-gray-700 mb-1">
            Acquisition Notes (Optional)
          </label>
          <textarea
            id="holding-notes"
            name="notes"
            rows={2}
            maxLength={500}
            value={notes}
            onChange={(e) => {
              setNotes(e.target.value);
              clearError('notes');
            }}
            aria-invalid={Boolean(mergedErrors.notes)}
            aria-describedby={mergedErrors.notes ? 'holding-notes-error' : undefined}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            placeholder="e.g. Core long-term position"
          />
          {mergedErrors.notes && (
            <p id="holding-notes-error" className="text-xs text-rose-600 mt-1">
              {mergedErrors.notes}
            </p>
          )}
        </div>

        <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
          <Button type="button" variant="outline" size="sm" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" size="sm" disabled={isSubmitting}>
            {isSubmitting ? 'Saving...' : 'Add Holding'}
          </Button>
        </div>
      </form>
    </Modal>
  );
};
