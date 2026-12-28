import React from 'react';
import { Card, Skeleton } from '@/components/ui';

interface NewsCardSkeletonProps {
  count?: number;
  compact?: boolean;
}

export const NewsCardSkeleton: React.FC<NewsCardSkeletonProps> = ({
  count = 4,
  compact = false,
}) => {
  return (
    <div className="space-y-4" aria-label="Loading articles" role="status">
      {Array.from({ length: count }).map((_, idx) => (
        <Card key={idx} className={compact ? 'p-4 space-y-2.5' : 'p-5 space-y-3'}>
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Skeleton className="h-3.5 w-24" />
              <Skeleton className="h-3.5 w-20" />
            </div>
            <Skeleton className="h-5 w-20 rounded-full" />
          </div>
          <div className="space-y-2">
            <Skeleton className={compact ? 'h-4 w-4/5' : 'h-5 w-5/6'} />
            <Skeleton className="h-3.5 w-full" />
            {!compact && <Skeleton className="h-3.5 w-2/3" />}
          </div>
          <div className="flex items-center justify-between pt-3 border-t border-gray-100">
            <div className="flex items-center gap-2">
              <Skeleton className="h-5 w-20" />
              <Skeleton className="h-5 w-20" />
            </div>
            <Skeleton className="h-4 w-28" />
          </div>
        </Card>
      ))}
    </div>
  );
};
