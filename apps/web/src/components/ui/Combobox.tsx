import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Loader2, Search, X } from 'lucide-react';

import { cn } from '../../lib/cn';

/**
 * Async searchable combobox.
 *
 * This replaces every `<select>` in the application. The old frontend loaded
 * `getPharmacies(1, 100)` into a plain select; with 200+ pharmacies it was
 * silently truncating, and with thousands of products it would be unusable.
 *
 * Searching happens on the server. The component never assumes the full list
 * fits in memory.
 */

export interface ComboOption {
  value: string;
  label: string;
  hint?: string;
}

export function Combobox({
  value,
  onChange,
  onSearch,
  placeholder,
  emptyLabel,
  clearable = true,
  disabled,
  className,
}: {
  value: ComboOption | null;
  onChange: (option: ComboOption | null) => void;
  onSearch: (query: string) => Promise<ComboOption[]>;
  placeholder: string;
  emptyLabel: string;
  clearable?: boolean;
  disabled?: boolean;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [options, setOptions] = useState<ComboOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);
  const listId = useId();

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      onSearch(query)
        .then((result) => {
          if (!cancelled) {
            setOptions(result);
            setActive(0);
          }
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [open, query, onSearch]);

  useEffect(() => {
    if (!open) return;
    function onDocPointerDown(event: PointerEvent) {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener('pointerdown', onDocPointerDown);
    return () => document.removeEventListener('pointerdown', onDocPointerDown);
  }, [open]);

  const display = useMemo(() => value?.label ?? '', [value]);

  return (
    <div ref={boxRef} className={cn('relative', className)}>
      <div
        className={cn(
          'flex h-9 items-center gap-2 rounded-lg bg-white px-3 ring-1 transition-shadow',
          disabled ? 'bg-ink-50 ring-ink-200' : 'ring-ink-200',
          open && 'ring-2 ring-brand-600',
        )}
      >
        <Search className="size-4 shrink-0 text-ink-400" aria-hidden />
        <input
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          disabled={disabled}
          value={open ? query : display}
          placeholder={placeholder}
          onFocus={() => setOpen(true)}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
          }}
          onKeyDown={(event) => {
            if (event.key === 'ArrowDown') {
              event.preventDefault();
              setActive((index) => Math.min(index + 1, options.length - 1));
            } else if (event.key === 'ArrowUp') {
              event.preventDefault();
              setActive((index) => Math.max(index - 1, 0));
            } else if (event.key === 'Enter' && open && options[active]) {
              event.preventDefault();
              onChange(options[active]);
              setOpen(false);
              setQuery('');
            } else if (event.key === 'Escape') {
              setOpen(false);
            }
          }}
          className="min-w-0 flex-1 bg-transparent text-sm text-ink-900 placeholder:text-ink-400 focus:outline-none"
        />
        {clearable && value && !disabled ? (
          <button
            type="button"
            aria-label="clear"
            onClick={() => {
              onChange(null);
              setQuery('');
            }}
            className="rounded p-0.5 text-ink-400 hover:bg-ink-100 hover:text-ink-600"
          >
            <X className="size-3.5" aria-hidden />
          </button>
        ) : null}
        <ChevronDown className="size-4 shrink-0 text-ink-400" aria-hidden />
      </div>

      {open ? (
        <ul
          id={listId}
          role="listbox"
          className={cn(
            'absolute z-30 mt-1 max-h-72 w-full overflow-auto rounded-lg bg-white py-1',
            'shadow-(--shadow-raise) ring-1 ring-ink-200',
          )}
        >
          {loading ? (
            <li className="flex items-center gap-2 px-3 py-3 text-xs text-ink-500">
              <Loader2 className="size-3.5 animate-spin" aria-hidden />
            </li>
          ) : options.length === 0 ? (
            <li className="px-3 py-3 text-xs text-ink-500">{emptyLabel}</li>
          ) : (
            options.map((option, index) => (
              <li key={option.value}>
                <button
                  type="button"
                  role="option"
                  aria-selected={value?.value === option.value}
                  onMouseEnter={() => setActive(index)}
                  onClick={() => {
                    onChange(option);
                    setOpen(false);
                    setQuery('');
                  }}
                  className={cn(
                    'flex w-full items-center gap-2 px-3 py-2 text-start text-sm',
                    index === active ? 'bg-brand-50' : 'bg-transparent',
                  )}
                >
                  <span className="min-w-0 flex-1 truncate text-ink-900">{option.label}</span>
                  {option.hint ? (
                    <span className="shrink-0 text-xs text-ink-400">{option.hint}</span>
                  ) : null}
                  {value?.value === option.value ? (
                    <Check className="size-3.5 shrink-0 text-brand-600" aria-hidden />
                  ) : null}
                </button>
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  );
}
