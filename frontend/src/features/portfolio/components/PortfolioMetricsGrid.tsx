import React from 'react';
import { DollarSign, Wallet, TrendingUp, TrendingDown, Percent } from 'lucide-react';
import { StatCard } from '@/components/ui/StatCard';
import { formatCurrency, formatPercent } from '@/utils/formatters';
import { PortfolioValuationSummaryDto } from '@/services/portfolioService';

interface PortfolioMetricsGridProps {
  summary: PortfolioValuationSummaryDto;
  currency?: string;
}

export const PortfolioMetricsGrid: React.FC<PortfolioMetricsGridProps> = ({
  summary,
  currency = 'USD',
}) => {
  const isGain = summary.unrealizedGainLoss > 0;
  const isLoss = summary.unrealizedGainLoss < 0;
  const gainTrend: 'up' | 'down' | 'neutral' = isGain ? 'up' : isLoss ? 'down' : 'neutral';
  const gainSign = summary.unrealizedGainLoss > 0 ? '+' : '';
  const directionLabel = isGain ? 'Gain' : isLoss ? 'Loss' : 'Flat';

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <StatCard
        title="Current Value"
        value={formatCurrency(summary.currentValue, currency)}
        icon={<DollarSign className="w-5 h-5 text-emerald-600" aria-hidden="true" />}
        subtext={`${summary.holdingsCount} ${summary.holdingsCount === 1 ? 'holding' : 'holdings'} valued`}
      />
      <StatCard
        title="Total Investment"
        value={formatCurrency(summary.totalInvestment, currency)}
        icon={<Wallet className="w-5 h-5 text-blue-600" aria-hidden="true" />}
        subtext="Total acquisition cost basis"
      />
      <StatCard
        title="Unrealized Gain / Loss"
        value={`${gainSign}${formatCurrency(summary.unrealizedGainLoss, currency)}`}
        change={directionLabel}
        trend={gainTrend}
        icon={
          isLoss ? (
            <TrendingDown className="w-5 h-5 text-rose-600" aria-hidden="true" />
          ) : (
            <TrendingUp className="w-5 h-5 text-emerald-600" aria-hidden="true" />
          )
        }
        subtext={summary.priceStale ? 'Based on fallback prices' : 'Live market valuation'}
      />
      <StatCard
        title="Total Return %"
        value={formatPercent(summary.returnPercent)}
        change={directionLabel}
        trend={gainTrend}
        icon={<Percent className="w-5 h-5 text-indigo-600" aria-hidden="true" />}
        subtext="Cumulative unrealized return"
      />
    </div>
  );
};
