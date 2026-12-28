import React from 'react';
import { Search, RotateCcw, X, ArrowUpDown } from 'lucide-react';
import { Button, Card, Input } from '@/components/ui';
import { CompanyOption, NewsSortBy, NewsSortOrder } from '@/types';
import {
  NEWS_CATEGORY_OPTIONS,
  NEWS_SOURCE_OPTIONS,
} from '../constants/newsOptions';
import { NewsQueryState } from '../hooks/useNewsQueryState';

interface NewsFilterBarProps {
  keywordInput: string;
  onKeywordInputChange: (value: string) => void;
  state: NewsQueryState;
  companyOptions: CompanyOption[];
  dateRangeError: string | null;
  hasActiveFilters: boolean;
  onUpdateFilters: (patch: Partial<Omit<NewsQueryState, 'page'>>) => void;
  onResetFilters: () => void;
}

const SELECT_CLASSES =
  'w-full bg-white border border-[#E5E7EB] text-xs text-[#111827] rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-black focus:border-black transition-colors';

export const NewsFilterBar: React.FC<NewsFilterBarProps> = ({
  keywordInput,
  onKeywordInputChange,
  state,
  companyOptions,
  dateRangeError,
  hasActiveFilters,
  onUpdateFilters,
  onResetFilters,
}) => {
  const effectiveCompanies = React.useMemo(() => {
    if (
      !state.symbol ||
      companyOptions.some((c) => c.symbol === state.symbol)
    ) {
      return companyOptions;
    }
    return [{ symbol: state.symbol, name: state.symbol }, ...companyOptions];
  }, [companyOptions, state.symbol]);

  return (
    <Card className="p-4 space-y-4">
      {/* Row 1: Keyword search + Sort + Reset */}
      <div className="flex flex-col lg:flex-row lg:items-center gap-3">
        <div className="flex-1">
          <Input
            type="text"
            aria-label="Search news"
            placeholder="Search headlines or summaries (e.g. banking, dividend, CBSL)..."
            value={keywordInput}
            onChange={(e) => onKeywordInputChange(e.target.value)}
            startIcon={<Search className="w-4 h-4" />}
            endIcon={
              keywordInput ? (
                <button
                  type="button"
                  aria-label="Clear search"
                  onClick={() => onKeywordInputChange('')}
                  className="text-gray-400 hover:text-gray-700 transition-colors"
                >
                  <X className="w-4 h-4" />
                </button>
              ) : undefined
            }
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5">
            <ArrowUpDown className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
            <select
              aria-label="Sort by"
              value={state.sortBy}
              onChange={(e) =>
                onUpdateFilters({ sortBy: e.target.value as NewsSortBy })
              }
              className="bg-white border border-[#E5E7EB] text-xs text-[#111827] rounded-lg px-2.5 py-2 focus:outline-none focus:ring-1 focus:ring-black focus:border-black"
            >
              <option value="publishedAt">Sort: Published Date</option>
              <option value="title">Sort: Title</option>
            </select>
          </div>

          <select
            aria-label="Sort order"
            value={state.sortOrder}
            onChange={(e) =>
              onUpdateFilters({ sortOrder: e.target.value as NewsSortOrder })
            }
            className="bg-white border border-[#E5E7EB] text-xs text-[#111827] rounded-lg px-2.5 py-2 focus:outline-none focus:ring-1 focus:ring-black focus:border-black"
          >
            <option value="desc">
              {state.sortBy === 'title' ? 'Z to A' : 'Newest First'}
            </option>
            <option value="asc">
              {state.sortBy === 'title' ? 'A to Z' : 'Oldest First'}
            </option>
          </select>

          {hasActiveFilters && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              icon={<RotateCcw className="w-3.5 h-3.5" />}
              onClick={onResetFilters}
            >
              Reset Filters
            </Button>
          )}
        </div>
      </div>

      {/* Row 2: Company, Source, Category, Date Range */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div>
          <label
            htmlFor="news-filter-company"
            className="block text-[11px] font-semibold text-gray-500 uppercase tracking-wide mb-1"
          >
            Company
          </label>
          <select
            id="news-filter-company"
            aria-label="Filter by company"
            value={state.symbol}
            onChange={(e) => onUpdateFilters({ symbol: e.target.value })}
            className={SELECT_CLASSES}
          >
            <option value="">All Companies</option>
            {effectiveCompanies.map((company) => (
              <option key={company.symbol} value={company.symbol}>
                {company.symbol} — {company.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="news-filter-source"
            className="block text-[11px] font-semibold text-gray-500 uppercase tracking-wide mb-1"
          >
            Source
          </label>
          <select
            id="news-filter-source"
            aria-label="Filter by source"
            value={state.source}
            onChange={(e) => onUpdateFilters({ source: e.target.value })}
            className={SELECT_CLASSES}
          >
            <option value="">All Sources</option>
            {NEWS_SOURCE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="news-filter-category"
            className="block text-[11px] font-semibold text-gray-500 uppercase tracking-wide mb-1"
          >
            Category
          </label>
          <select
            id="news-filter-category"
            aria-label="Filter by category"
            value={state.category}
            onChange={(e) => onUpdateFilters({ category: e.target.value })}
            className={SELECT_CLASSES}
          >
            <option value="">All Categories</option>
            {NEWS_CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="news-filter-from"
            className="block text-[11px] font-semibold text-gray-500 uppercase tracking-wide mb-1"
          >
            From Date
          </label>
          <input
            id="news-filter-from"
            type="date"
            aria-label="From date"
            value={state.from}
            onChange={(e) => onUpdateFilters({ from: e.target.value })}
            className={SELECT_CLASSES}
          />
        </div>

        <div>
          <label
            htmlFor="news-filter-to"
            className="block text-[11px] font-semibold text-gray-500 uppercase tracking-wide mb-1"
          >
            To Date
          </label>
          <input
            id="news-filter-to"
            type="date"
            aria-label="To date"
            value={state.to}
            onChange={(e) => onUpdateFilters({ to: e.target.value })}
            className={SELECT_CLASSES}
          />
        </div>
      </div>

      {dateRangeError && (
        <p role="alert" className="text-xs font-medium text-rose-600">
          {dateRangeError}
        </p>
      )}
    </Card>
  );
};
