import { CompanyOption } from '@/types';

/** Fixed pagination constants (Sprint 1: no user-configurable page size selector) */
export const NEWS_FEED_PAGE_SIZE = 12;
export const COMPANY_NEWS_PAGE_SIZE = 5;

/** Matches backend CSE_SYMBOL_PATTERN in backend/news-service/app/routes.py */
export const CSE_SYMBOL_REGEX = /^[A-Z0-9]{1,12}\.[A-Z][0-9]{4}$/;

export function isValidCseSymbol(symbol: string): boolean {
  return CSE_SYMBOL_REGEX.test(symbol.trim().toUpperCase());
}

/** Exact news_articles.source strings persisted by backend/news-service/app/ingestion/collector.py */
export const NEWS_SOURCE_OPTIONS: readonly { value: string; label: string }[] = [
  { value: 'EconomyNext', label: 'EconomyNext' },
];

/**
 * Exact news_articles.category strings emitted by
 * backend/news-service/app/intelligence/classifier.py::derive_primary_category
 */
export const NEWS_CATEGORY_OPTIONS: readonly { value: string; label: string }[] = [
  { value: 'Sri Lanka Macro', label: 'Sri Lanka Macro' },
  { value: 'Global Macro', label: 'Global Macro' },
  { value: 'Banking', label: 'Banking' },
  { value: 'Diversified Financials', label: 'Diversified Financials' },
  { value: 'Insurance', label: 'Insurance' },
  { value: 'Capital Goods', label: 'Capital Goods' },
  { value: 'Energy', label: 'Energy' },
  { value: 'Utilities', label: 'Utilities' },
  { value: 'Materials', label: 'Materials' },
  { value: 'Transportation', label: 'Transportation' },
  { value: 'Consumer Services', label: 'Consumer Services' },
  { value: 'Consumer Durables & Apparel', label: 'Consumer Durables & Apparel' },
  { value: 'Food, Beverage & Tobacco', label: 'Food, Beverage & Tobacco' },
  { value: 'Food & Staples Retailing', label: 'Food & Staples Retailing' },
  { value: 'Automobiles & Components', label: 'Automobiles & Components' },
  { value: 'Healthcare', label: 'Healthcare' },
  { value: 'Software & Services', label: 'Software & Services' },
  { value: 'Telecommunications', label: 'Telecommunications' },
  { value: 'Real Estate', label: 'Real Estate' },
  { value: 'Corporate', label: 'Corporate' },
  { value: 'Markets', label: 'Markets' },
];

/** Curated CSE equities merged with any valid CSE instruments returned by M1 marketService */
export const CURATED_CSE_COMPANIES: readonly CompanyOption[] = [
  { symbol: 'ACL.N0000', name: 'ACL Cables PLC' },
  { symbol: 'AEL.N0000', name: 'Access Engineering PLC' },
  { symbol: 'AHUN.N0000', name: 'Aitken Spence Hotel Holdings PLC' },
  { symbol: 'ASIR.N0000', name: 'Asiri Hospital Holdings PLC' },
  { symbol: 'BIL.N0000', name: 'Browns Investments PLC' },
  { symbol: 'BRWN.N0000', name: 'Brown & Company PLC' },
  { symbol: 'CALT.N0000', name: 'Capital Alliance PLC' },
  { symbol: 'CARG.N0000', name: 'Cargills (Ceylon) PLC' },
  { symbol: 'CBNK.N0000', name: 'Cargills Bank PLC' },
  { symbol: 'CCS.N0000', name: 'Ceylon Cold Stores PLC' },
  { symbol: 'CFIN.N0000', name: 'Central Finance Company PLC' },
  { symbol: 'CIC.N0000', name: 'CIC Holdings PLC' },
  { symbol: 'CINS.N0000', name: 'Ceylinco Holdings PLC' },
  { symbol: 'COMB.N0000', name: 'Commercial Bank of Ceylon PLC' },
  { symbol: 'CTC.N0000', name: 'Ceylon Tobacco Company PLC' },
  { symbol: 'DFCC.N0000', name: 'DFCC Bank PLC' },
  { symbol: 'DIAL.N0000', name: 'Dialog Axiata PLC' },
  { symbol: 'DIPD.N0000', name: 'Dipped Products PLC' },
  { symbol: 'DIST.N0000', name: 'Distilleries Company of Sri Lanka PLC' },
  { symbol: 'DOCK.N0000', name: 'Colombo Dockyard PLC' },
  { symbol: 'HAYL.N0000', name: 'Hayleys PLC' },
  { symbol: 'HHL.N0000', name: 'Hemas Holdings PLC' },
  { symbol: 'HNB.N0000', name: 'Hatton National Bank PLC' },
  { symbol: 'JKH.N0000', name: 'John Keells Holdings PLC' },
  { symbol: 'LFIN.N0000', name: 'LB Finance PLC' },
  { symbol: 'LGL.N0000', name: 'LAUGFS Gas PLC' },
  { symbol: 'LHCL.N0000', name: 'Lanka Hospitals Corporation PLC' },
  { symbol: 'LIOC.N0000', name: 'Lanka IOC PLC' },
  { symbol: 'LION.N0000', name: 'Lion Brewery (Ceylon) PLC' },
  { symbol: 'LLUB.N0000', name: 'Chevron Lubricants Lanka PLC' },
  { symbol: 'LOFC.N0000', name: 'LOLC Finance PLC' },
  { symbol: 'LOLC.N0000', name: 'LOLC Holdings PLC' },
  { symbol: 'LWL.N0000', name: 'Lanka Walltile PLC' },
  { symbol: 'MELS.N0000', name: 'Melstacorp PLC' },
  { symbol: 'NDB.N0000', name: 'National Development Bank PLC' },
  { symbol: 'NTB.N0000', name: 'Nations Trust Bank PLC' },
  { symbol: 'PKME.N0000', name: 'Digital Mobility Solutions Lanka PLC' },
  { symbol: 'PLC.N0000', name: "People's Leasing & Finance PLC" },
  { symbol: 'RCL.N0000', name: 'Royal Ceramics Lanka PLC' },
  { symbol: 'RICH.N0000', name: 'Richard Pieris and Company PLC' },
  { symbol: 'SAMP.N0000', name: 'Sampath Bank PLC' },
  { symbol: 'SEYB.N0000', name: 'Seylan Bank PLC' },
  { symbol: 'SLTL.N0000', name: 'Sri Lanka Telecom PLC' },
  { symbol: 'SPEN.N0000', name: 'Aitken Spence PLC' },
  { symbol: 'SUN.N0000', name: 'Sunshine Holdings PLC' },
  { symbol: 'TILE.N0000', name: 'Lanka Tiles PLC' },
  { symbol: 'TJL.N0000', name: 'Teejay Lanka PLC' },
  { symbol: 'TKYO.N0000', name: 'Tokyo Cement Company (Lanka) PLC' },
  { symbol: 'VONE.N0000', name: 'Vallibel One PLC' },
  { symbol: 'WIND.N0000', name: 'WindForce PLC' },
];
