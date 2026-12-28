import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { Button } from '@/components/ui';
import { NewsPagination as NewsPaginationMeta } from '@/types';

interface NewsPaginationProps {
  pagination: NewsPaginationMeta;
  onPageChange: (page: number) => void;
  disabled?: boolean;
}

export const NewsPagination: React.FC<NewsPaginationProps> = ({
  pagination,
  onPageChange,
  disabled = false,
}) => {
  const { page, pageSize, totalItems, totalPages } = pagination;
  if (totalItems === 0 || totalPages <= 1) {
    return null;
  }

  const startItem = (page - 1) * pageSize + 1;
  const endItem = Math.min(page * pageSize, totalItems);
  const canGoPrev = page > 1 && !disabled;
  const canGoNext = page < totalPages && !disabled;

  return (
    <nav
      aria-label="News pagination"
      className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-2"
    >
      <p className="text-xs text-gray-500">
        Showing <span className="font-semibold text-gray-900">{startItem}</span>–
        <span className="font-semibold text-gray-900">{endItem}</span> of{' '}
        <span className="font-semibold text-gray-900">{totalItems}</span> articles
      </p>

      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          icon={<ChevronLeft className="w-3.5 h-3.5" />}
          disabled={!canGoPrev}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </Button>

        <span className="text-xs font-semibold text-gray-700 px-2">
          Page {page} of {totalPages}
        </span>

        <Button
          type="button"
          variant="outline"
          size="sm"
          icon={<ChevronRight className="w-3.5 h-3.5" />}
          iconPosition="right"
          disabled={!canGoNext}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </Button>
      </div>
    </nav>
  );
};
