import React, { useEffect, useState } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { HoldingDto, UpdateHoldingPayload } from '@/services/portfolioService';

interface EditHoldingModalProps {
  holding: HoldingDto | null;
  onClose: () => void;
  onSubmit: (holdingId: string, payload: UpdateHoldingPayload) => Promise<void>;
  serverError: string | null;
  isSubmitting: boolean;
}

export const EditHoldingModal: React.FC<EditHoldingModalProps> = ({
  holding,
  onClose,
  onSubmit,
  serverError,
  isSubmitting,
}) => {
  const today = new Date().toISOString().split('T')[0];

  const [quantity, setQuantity] = useState('');
  const [avgPurchasePrice, setAvgPurchasePrice] = useState('');
  const [purchaseDate, setPurchaseDate] = useState(today);
  const [notes, setNotes] = useState('');
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (holding) {
      setQuantity(String(holding.quantity));
      setAvgPurchasePrice(String(holding.avgPurchasePrice));
      setPurchaseDate(holding.purchaseDate);
      setNotes(holding.notes || '');
      setClientErrors({});
    }
  }, [holding]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!holding) return;

    const nextErrors: Record<string, string> = {};
    const parsedQty = Number(quantity);
    const parsedPrice = Number(avgPurchasePrice);

    if (!quantity.trim() || Number.isNaN(parsedQty) || parsedQty <= 0) {
      nextErrors.quantity = 'Quantity must be greater than 0.';
    }
    if (!avgPurchasePrice.trim() || Number.isNaN(parsedPrice) || parsedPrice < 0) {
      nextErrors.avgPurchasePrice = 'Purchase price must be 0 or greater.';
    }
    if (!purchaseDate || purchaseDate > today) {
      nextErrors.purchaseDate = 'Purchase date cannot be in the future.';
    }

    if (Object.keys(nextErrors).length > 0) {
      setClientErrors(nextErrors);
      return;
    }

    setClientErrors({});
    await onSubmit(holding.id, {
      quantity: parsedQty,
      avgPurchasePrice: parsedPrice,
      purchaseDate,
      notes: notes.trim() || undefined,
    });
  };

  return (
    <Modal
      isOpen={Boolean(holding)}
      onClose={onClose}
      title={holding ? `Edit ${holding.symbol} Holding` : 'Edit Holding'}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {serverError && (
          <div
            role="alert"
            className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium"
          >
            {serverError}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="edit-holding-quantity" className="block text-xs font-semibold text-gray-700 mb-1">
              Quantity <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="edit-holding-quantity"
              name="quantity"
              type="number"
              inputMode="decimal"
              step="any"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              aria-invalid={Boolean(clientErrors.quantity)}
              aria-describedby={clientErrors.quantity ? 'edit-holding-quantity-error' : undefined}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
            {clientErrors.quantity && (
              <p id="edit-holding-quantity-error" className="text-xs text-rose-600 mt-1">
                {clientErrors.quantity}
              </p>
            )}
          </div>

          <div>
            <label htmlFor="edit-holding-price" className="block text-xs font-semibold text-gray-700 mb-1">
              Avg Purchase Price <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="edit-holding-price"
              name="avgPurchasePrice"
              type="number"
              inputMode="decimal"
              step="any"
              required
              value={avgPurchasePrice}
              onChange={(e) => setAvgPurchasePrice(e.target.value)}
              aria-invalid={Boolean(clientErrors.avgPurchasePrice)}
              aria-describedby={clientErrors.avgPurchasePrice ? 'edit-holding-price-error' : undefined}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
            {clientErrors.avgPurchasePrice && (
              <p id="edit-holding-price-error" className="text-xs text-rose-600 mt-1">
                {clientErrors.avgPurchasePrice}
              </p>
            )}
          </div>
        </div>

        <div>
          <label htmlFor="edit-holding-date" className="block text-xs font-semibold text-gray-700 mb-1">
            Purchase Date <span aria-hidden="true" className="text-rose-600">*</span>
          </label>
          <input
            id="edit-holding-date"
            name="purchaseDate"
            type="date"
            max={today}
            required
            value={purchaseDate}
            onChange={(e) => setPurchaseDate(e.target.value)}
            aria-invalid={Boolean(clientErrors.purchaseDate)}
            aria-describedby={clientErrors.purchaseDate ? 'edit-holding-date-error' : undefined}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          />
          {clientErrors.purchaseDate && (
            <p id="edit-holding-date-error" className="text-xs text-rose-600 mt-1">
              {clientErrors.purchaseDate}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="edit-holding-notes" className="block text-xs font-semibold text-gray-700 mb-1">
            Notes
          </label>
          <textarea
            id="edit-holding-notes"
            name="notes"
            rows={2}
            maxLength={500}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          />
        </div>

        <div className="flex justify-end gap-2 pt-4 border-t border-gray-100">
          <Button type="button" variant="outline" size="sm" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" size="sm" disabled={isSubmitting}>
            {isSubmitting ? 'Saving...' : 'Save Changes'}
          </Button>
        </div>
      </form>
    </Modal>
  );
};
