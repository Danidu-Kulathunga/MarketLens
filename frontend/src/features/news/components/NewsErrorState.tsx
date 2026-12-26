import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { Badge, Button, Card } from '@/components/ui';

interface NewsErrorStateProps {
  title?: string;
  message: string;
  code?: string;
  onRetry?: () => void;
}

export const NewsErrorState: React.FC<NewsErrorStateProps> = ({
  title = 'Unable to load news',
  message,
  code,
  onRetry,
}) => {
  return (
    <Card
      role="alert"
      className="p-6 border-rose-200 bg-rose-50/40 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
    >
      <div className="flex items-start gap-3">
        <div className="p-2 rounded-lg bg-rose-100 text-rose-600 flex-shrink-0">
          <AlertCircle className="w-5 h-5" />
        </div>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-gray-900">{title}</h3>
            {code && (
              <Badge variant="error" size="sm">
                {code}
              </Badge>
            )}
          </div>
          <p className="text-xs text-gray-600">{message}</p>
        </div>
      </div>

      {onRetry && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          icon={<RefreshCw className="w-3.5 h-3.5" />}
          onClick={onRetry}
          className="self-start sm:self-center flex-shrink-0"
        >
          Retry
        </Button>
      )}
    </Card>
  );
};
