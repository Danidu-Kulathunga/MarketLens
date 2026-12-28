import React from 'react';
import { Database, AlertTriangle, ShieldCheck, Activity } from 'lucide-react';
import { DataSourceItem } from '@/types';

interface DataSourceHealthCardsProps {
  sources: DataSourceItem[];
  onRetrySource: (sourceId: string) => void;
}

const getRoleBadgeStyle = (role?: DataSourceItem['role']) => {
  switch (role) {
    case 'Silent Primary':
      return 'bg-indigo-50 text-indigo-700 border border-indigo-200';
    case 'Backup':
      return 'bg-cyan-50 text-cyan-700 border border-cyan-200';
    case 'Universal':
      return 'bg-blue-50 text-blue-700 border border-blue-200';
    case 'News':
      return 'bg-amber-50 text-amber-700 border border-amber-200';
    default:
      return 'bg-gray-100 text-gray-600 border border-gray-200';
  }
};

const getStatusBadgeStyle = (status: DataSourceItem['status']) => {
  switch (status) {
    case 'Active':
      return 'bg-emerald-50 text-emerald-700';
    case 'Standby':
      return 'bg-slate-100 text-slate-700';
    case 'Failover Active':
      return 'bg-amber-100 text-amber-800';
    case 'Degraded':
      return 'bg-rose-50 text-rose-700';
    default:
      return 'bg-blue-50 text-blue-700';
  }
};

export const DataSourceHealthCards: React.FC<DataSourceHealthCardsProps> = ({
  sources,
  onRetrySource,
}) => {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5 shadow-sm space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-gray-100">
        <div>
          <h3 className="font-bold text-gray-900 text-sm">Data Ingestion Providers & API Health</h3>
          <p className="text-xs text-gray-400">
            Universal multi-market feed, silent CSE primary/backup failover routing, news APIs, and batch uploads
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-indigo-700 bg-indigo-50 border border-indigo-100 px-2.5 py-1 rounded-full self-start sm:self-auto">
          <ShieldCheck className="w-3.5 h-3.5" />
          CSE Auto-Failover Armed
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {sources.map((s) => (
          <div
            key={s.id}
            className={`p-4 rounded-xl border ${
              s.hasAlert
                ? 'bg-amber-50/50 border-amber-200 text-amber-900'
                : 'bg-white border-gray-200 text-gray-900'
            } shadow-xs space-y-3`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <div className="flex items-center flex-wrap gap-1.5">
                  <Database className="w-4 h-4 text-indigo-600 flex-shrink-0" />
                  <span className="font-bold text-sm text-gray-900">{s.source}</span>
                  <span className="text-[10px] font-mono font-bold bg-gray-100 px-1.5 py-0.5 rounded text-gray-600">
                    {s.type}
                  </span>
                  {s.role && (
                    <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${getRoleBadgeStyle(s.role)}`}>
                      {s.role}
                    </span>
                  )}
                </div>
                {s.routingNote && (
                  <p className="text-[11px] text-gray-500">{s.routingNote}</p>
                )}
              </div>
              <span
                className={`px-2 py-0.5 rounded text-[10px] font-bold whitespace-nowrap ${getStatusBadgeStyle(
                  s.status
                )}`}
              >
                {s.status}
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500 pt-2 border-t border-gray-100">
              <span>Synced Today: <strong className="text-gray-900">{s.records}</strong></span>
              <div className="flex items-center gap-3">
                {typeof s.latencyMs === 'number' && (
                  <span className="inline-flex items-center gap-1 text-[11px] text-gray-600">
                    <Activity className="w-3 h-3 text-emerald-600" />
                    {s.latencyMs}ms
                  </span>
                )}
                <span>Updated: {s.lastUpdated}</span>
              </div>
            </div>

            {s.failoverTarget && (
              <div className="text-[11px] text-gray-500 bg-gray-50 border border-gray-100 rounded-lg px-2.5 py-1.5 flex items-center justify-between">
                <span>Failover Backup:</span>
                <span className="font-semibold text-gray-700">{s.failoverTarget}</span>
              </div>
            )}

            {s.hasAlert && (
              <div className="p-2.5 rounded-lg bg-amber-100/70 text-amber-900 text-xs flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600 flex-shrink-0 mt-0.5" />
                  <div>
                    <p className="font-semibold">{s.alertTitle || 'API Rate Limit Threshold Reached'}</p>
                    {s.alertMessage && <p className="text-[11px] text-amber-800 mt-0.5">{s.alertMessage}</p>}
                  </div>
                </div>
                <button
                  onClick={() => onRetrySource(s.id)}
                  className="font-bold underline text-amber-950 hover:text-black ml-2 whitespace-nowrap"
                >
                  Retry Sync
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
