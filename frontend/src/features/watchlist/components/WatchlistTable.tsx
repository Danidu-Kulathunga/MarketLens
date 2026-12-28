import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Trash2, ArrowUpRight, TrendingUp, TrendingDown, Minus, Plus } from 'lucide-react';
import { WatchlistItemDto } from '@/services/portfolioService';
import { formatCurrency, formatPercent } from '@/utils/formatters';
import { Button } from '@/components/ui/Button';

interface WatchlistTableProps {
  items: WatchlistItemDto[];
  onRemoveItem: (symbol: string) => void;
  onOpenAdd: () => void;
}

export const WatchlistTable: React.FC<WatchlistTableProps> = ({
  items,
  onRemoveItem,
  onOpenAdd,
}) => {
  const navigate = useNavigate();

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <div className="p-5 border-b border-gray-100 flex items-center justify-between">
        <div>
          <h2 id="watchlist-table-heading" className="font-bold text-gray-900 text-base">
            Tracked Instruments
          </h2>
          <p className="text-xs text-gray-500">
            Select any symbol to open its full Asset Detail view
          </p>
        </div>
        <span className="text-xs font-medium text-gray-500">
          {items.length} {items.length === 1 ? 'symbol' : 'symbols'}
        </span>
      </div>

      {items.length === 0 ? (
        <div className="p-10 text-center space-y-3">
          <p className="text-sm font-semibold text-gray-900">No instruments in this watchlist</p>
          <p className="text-xs text-gray-500 max-w-md mx-auto">
            Add ticker symbols to monitor live prices and daily percentage changes in one place.
          </p>
          <div className="pt-1">
            <Button type="button" variant="primary" size="sm" onClick={onOpenAdd}>
              <Plus className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Add Instrument
            </Button>
          </div>
        </div>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby="watchlist-table-heading"
          className="overflow-x-auto focus-visible:outline-2 focus-visible:outline-indigo-600"
        >
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-gray-50/80 text-gray-600 uppercase tracking-wider font-semibold border-b border-gray-200">
                <th scope="col" className="py-3.5 px-6">Symbol</th>
                <th scope="col" className="py-3.5 px-4">Company</th>
                <th scope="col" className="py-3.5 px-4 text-right">Current Price</th>
                <th scope="col" className="py-3.5 px-4 text-right">Daily Change</th>
                <th scope="col" className="py-3.5 px-4 text-right">Change %</th>
                <th scope="col" className="py-3.5 px-4">Notes</th>
                <th scope="col" className="py-3.5 px-6 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {items.map((item) => {
                const changePct = item.changePercent ?? 0;
                const changeVal = item.change ?? 0;
                const isUp = changePct > 0;
                const isDown = changePct < 0;
                const toneClass = isUp
                  ? 'text-emerald-700 bg-emerald-50'
                  : isDown
                  ? 'text-rose-700 bg-rose-50'
                  : 'text-gray-700 bg-gray-100';

                return (
                  <tr key={item.id} className="hover:bg-gray-50/80 transition-colors">
                    <td className="py-3.5 px-6">
                      <button
                        type="button"
                        onClick={() => navigate(`/markets/${item.symbol}`)}
                        className="group inline-flex items-center gap-1.5 font-mono font-bold text-gray-900 hover:text-indigo-600 focus-visible:outline-2 focus-visible:outline-indigo-600 rounded"
                      >
                        <span>{item.symbol}</span>
                        <ArrowUpRight
                          className="w-3.5 h-3.5 text-gray-400 group-hover:text-indigo-600"
                          aria-hidden="true"
                        />
                      </button>
                    </td>
                    <td className="py-3.5 px-4 font-medium text-gray-800">{item.companyName}</td>
                    <td className="py-3.5 px-4 text-right font-mono font-bold text-gray-900">
                      {item.currentPrice !== null ? (
                        <>
                          <span>{formatCurrency(item.currentPrice)}</span>
                          {item.priceStale && (
                            <span className="block text-[10px] font-sans font-medium text-amber-700">
                              Fallback
                            </span>
                          )}
                        </>
                      ) : (
                        <span className="text-gray-400">Unavailable</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-semibold text-gray-700">
                      {item.change !== null
                        ? `${changeVal > 0 ? '+' : ''}${formatCurrency(changeVal)}`
                        : '—'}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono">
                      {item.changePercent !== null ? (
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded font-bold ${toneClass}`}
                        >
                          {isUp && <TrendingUp className="w-3 h-3" aria-hidden="true" />}
                          {isDown && <TrendingDown className="w-3 h-3" aria-hidden="true" />}
                          {!isUp && !isDown && <Minus className="w-3 h-3" aria-hidden="true" />}
                          <span>
                            {isUp ? '↑ ' : isDown ? '↓ ' : '— '}
                            {formatPercent(changePct)}
                          </span>
                        </span>
                      ) : (
                        <span className="text-gray-400">—</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-gray-500 max-w-[200px] truncate">
                      {item.notes || '—'}
                    </td>
                    <td className="py-3.5 px-6 text-right">
                      <button
                        type="button"
                        onClick={() => onRemoveItem(item.symbol)}
                        className="p-1.5 rounded text-gray-500 hover:text-rose-600 hover:bg-gray-100"
                        aria-label={`Remove ${item.symbol} from watchlist`}
                        title="Remove from watchlist"
                      >
                        <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                      </button>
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
