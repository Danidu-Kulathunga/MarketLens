import React from 'react';
import { Edit2, Trash2, ArrowUpRight, TrendingUp, TrendingDown, Minus, Plus } from 'lucide-react';
import { HoldingDto } from '@/services/portfolioService';
import { formatCurrency, formatPercent, formatDate } from '@/utils/formatters';
import { Button } from '@/components/ui/Button';

interface HoldingsTableProps {
  holdings: HoldingDto[];
  currency?: string;
  onOpenEdit: (holding: HoldingDto) => void;
  onRemoveHolding: (holding: HoldingDto) => void;
  onNavigateStock: (symbol: string) => void;
  onOpenAdd: () => void;
}

export const HoldingsTable: React.FC<HoldingsTableProps> = ({
  holdings,
  currency = 'USD',
  onOpenEdit,
  onRemoveHolding,
  onNavigateStock,
  onOpenAdd,
}) => {
  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <div className="p-5 border-b border-gray-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h2 id="holdings-table-heading" className="font-bold text-gray-900 text-base">
            Portfolio Holdings
          </h2>
          <p className="text-xs text-gray-500">
            Backend-calculated market value, unrealized gain/loss, and % return
          </p>
        </div>
        <span className="text-xs font-medium text-gray-500">
          {holdings.length} {holdings.length === 1 ? 'position' : 'positions'}
        </span>
      </div>

      {holdings.length === 0 ? (
        <div className="p-10 text-center space-y-3">
          <p className="text-sm font-semibold text-gray-900">No holdings in this portfolio yet</p>
          <p className="text-xs text-gray-500 max-w-md mx-auto">
            Add an existing equity holding with its purchase price and date to start tracking
            unrealized gain/loss and percentage returns.
          </p>
          <div className="pt-1">
            <Button type="button" variant="primary" size="sm" onClick={onOpenAdd}>
              <Plus className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Add Existing Holding
            </Button>
          </div>
        </div>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby="holdings-table-heading"
          className="overflow-x-auto focus-visible:outline-2 focus-visible:outline-indigo-600"
        >
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-gray-50/80 text-gray-600 border-b border-gray-200 font-semibold uppercase tracking-wider">
                <th scope="col" className="py-3 px-4">Asset</th>
                <th scope="col" className="py-3 px-4 text-right">Quantity</th>
                <th scope="col" className="py-3 px-4 text-right">Avg Purchase Price</th>
                <th scope="col" className="py-3 px-4 text-right">Current Price</th>
                <th scope="col" className="py-3 px-4 text-right">Market Value</th>
                <th scope="col" className="py-3 px-4 text-right">Gain / Loss</th>
                <th scope="col" className="py-3 px-4 text-right">Return %</th>
                <th scope="col" className="py-3 px-4 text-center">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 font-medium">
              {holdings.map((h) => {
                const isGain = h.gainLoss > 0;
                const isLoss = h.gainLoss < 0;
                const toneClass = isGain
                  ? 'text-emerald-700 bg-emerald-50'
                  : isLoss
                  ? 'text-rose-700 bg-rose-50'
                  : 'text-gray-700 bg-gray-100';
                const trendText = isGain ? 'Gain' : isLoss ? 'Loss' : 'Flat';

                return (
                  <tr key={h.id} className="hover:bg-gray-50/70 transition-colors">
                    <td className="py-3 px-4">
                      <button
                        type="button"
                        onClick={() => onNavigateStock(h.symbol)}
                        className="group inline-flex items-center gap-1.5 text-left focus-visible:outline-2 focus-visible:outline-indigo-600 rounded"
                      >
                        <span className="font-extrabold text-gray-900 group-hover:text-indigo-600 transition-colors font-mono">
                          {h.symbol}
                        </span>
                        <span className="text-gray-500 font-normal truncate max-w-[180px]">
                          {h.companyName}
                        </span>
                        <ArrowUpRight
                          className="w-3 h-3 text-gray-400 group-hover:text-indigo-600 transition-colors"
                          aria-hidden="true"
                        />
                      </button>
                      <div className="text-[11px] text-gray-400 mt-0.5">
                        Bought {formatDate(h.purchaseDate)}
                        {h.notes ? ` · ${h.notes}` : ''}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-semibold text-gray-800">
                      {Number(h.quantity).toLocaleString('en-US', { maximumFractionDigits: 4 })}
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-gray-700">
                      {formatCurrency(h.avgPurchasePrice, currency)}
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-gray-900">
                      <span>{formatCurrency(h.currentPrice, currency)}</span>
                      {h.priceStale && (
                        <span className="block text-[10px] font-sans font-medium text-amber-700">
                          Fallback
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-gray-900">
                      {formatCurrency(h.marketValue, currency)}
                    </td>
                    <td className="py-3 px-4 text-right font-mono">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded font-bold ${toneClass}`}
                      >
                        {isGain && <TrendingUp className="w-3 h-3" aria-hidden="true" />}
                        {isLoss && <TrendingDown className="w-3 h-3" aria-hidden="true" />}
                        {!isGain && !isLoss && <Minus className="w-3 h-3" aria-hidden="true" />}
                        <span>
                          {isGain ? '+' : ''}
                          {formatCurrency(h.gainLoss, currency)}
                        </span>
                        <span className="sr-only">{trendText}</span>
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right font-mono">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded font-bold ${toneClass}`}
                      >
                        <span>
                          {isGain ? '↑ ' : isLoss ? '↓ ' : '— '}
                          {formatPercent(h.returnPercent)}
                        </span>
                      </span>
                    </td>
                    <td className="py-3 px-4 text-center">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => onOpenEdit(h)}
                          className="text-gray-500 hover:text-indigo-600 transition-colors p-1.5 rounded hover:bg-gray-100"
                          aria-label={`Edit ${h.symbol} holding`}
                          title="Edit holding"
                        >
                          <Edit2 className="w-3.5 h-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => onRemoveHolding(h)}
                          className="text-gray-500 hover:text-rose-600 transition-colors p-1.5 rounded hover:bg-gray-100"
                          aria-label={`Remove ${h.symbol} holding`}
                          title="Remove holding"
                        >
                          <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
