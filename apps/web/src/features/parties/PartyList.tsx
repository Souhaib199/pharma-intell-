import { useState } from 'react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import type { UseQueryResult } from '@tanstack/react-query';
import { Search } from 'lucide-react';

import { cn } from '../../lib/cn';
import {
  Button,
  EmptyState,
  ErrorState,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import type { Page } from '../admin/admin-data';
import { SELECT } from '../products/ProductForm';
import { searchTerm } from './party-data';

const PAGE_SIZE = 25;

export type SearchState = {
  term: string;
  status: string;
  page: number;
  pageSize: number;
  setTerm: (term: string) => void;
  setStatus: (status: string) => void;
  setPage: (page: number) => void;
};

export function useSearchState(): SearchState {
  const [term, setTermState] = useState('');
  const [status, setStatusState] = useState('');
  const [page, setPage] = useState(1);
  return {
    term,
    status,
    page,
    pageSize: PAGE_SIZE,
    setTerm: (next) => {
      setTermState(next);
      setPage(1);
    },
    setStatus: (next) => {
      setStatusState(next);
      setPage(1);
    },
    setPage,
  };
}

export function SearchBar({
  search,
  statuses,
  placeholder,
}: {
  search: SearchState;
  statuses: readonly string[];
  placeholder: string;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState(search.term);
  return (
    <div className="flex flex-col gap-2 border-b border-ink-100 p-4 sm:flex-row">
      <form
        className="flex min-w-0 flex-1 gap-2"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          const term = searchTerm(text);
          setText(term);
          search.setTerm(term);
        }}
      >
        <Input
          type="search"
          dir="auto"
          className="min-w-0 flex-1"
          aria-label={placeholder}
          placeholder={placeholder}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            if (event.target.value === '') search.setTerm('');
          }}
        />
        <Button type="submit" size="sm" variant="secondary" aria-label={t('parties.search_go')}>
          <Search className="size-3.5" aria-hidden />
        </Button>
      </form>
      <select
        aria-label={t('parties.status_all')}
        className={cn(SELECT, 'sm:w-auto')}
        value={search.status}
        onChange={(event) => search.setStatus(event.target.value)}
      >
        <option value="">{t('parties.status_all')}</option>
        {statuses.map((status) => (
          <option key={status} value={status}>
            {t(`parties.status_${status}`)}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Loading, error, empty, the rows and the pager: the same for both lists. */
export function PartyList<T extends { id: string }>({
  query,
  search,
  empty,
  emptyHint,
  errorMessage,
  render,
}: {
  query: UseQueryResult<Page<T>>;
  search: SearchState;
  empty: string;
  emptyHint?: string;
  errorMessage: (error: unknown) => string;
  render: (item: T) => ReactNode;
}) {
  const { t } = useTranslation();
  const filtered = search.term !== '' || search.status !== '';
  if (query.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (query.isError) {
    return (
      <ErrorState
        title={t('common.error_title')}
        message={errorMessage(query.error)}
        onRetry={() => void query.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  }
  if (query.data.items.length === 0) {
    return (
      <EmptyState
        title={filtered ? t('parties.none_match') : empty}
        hint={filtered ? undefined : emptyHint}
      />
    );
  }
  const pages = Math.max(1, Math.ceil(query.data.total / search.pageSize));
  return (
    <>
      <ul className="divide-y divide-ink-100">
        {query.data.items.map((item) => (
          <li key={item.id}>{render(item)}</li>
        ))}
      </ul>
      {pages > 1 ? (
        <div className="flex items-center justify-between border-t border-ink-100 px-4 py-2 text-xs text-ink-600">
          <Button
            size="sm"
            variant="ghost"
            disabled={search.page <= 1}
            onClick={() => search.setPage(search.page - 1)}
          >
            {t('products.previous')}
          </Button>
          <span>{t('products.page_of', { page: search.page, pages })}</span>
          <Button
            size="sm"
            variant="ghost"
            disabled={search.page >= pages}
            onClick={() => search.setPage(search.page + 1)}
          >
            {t('products.next')}
          </Button>
        </div>
      ) : null}
    </>
  );
}
