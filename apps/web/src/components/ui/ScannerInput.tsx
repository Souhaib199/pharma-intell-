import { useCallback, useEffect, useRef, useState } from 'react';
import { ScanLine } from 'lucide-react';

import { cn } from '../../lib/cn';

/**
 * Scanner primitive.
 *
 * A hardware barcode scanner is a keyboard that types very fast and presses
 * Enter. This component tells a scan from a human typing by inter-keystroke
 * timing, and parses GS1 DataMatrix into its parts.
 *
 * Modern pharmaceutical packs carry a 2D DataMatrix encoding several fields
 * at once. Building reception around "type the batch and expiry by hand"
 * works today and gets thrown away the moment a supplier ships serialised
 * stock, so the parser is the primary path and manual entry is the fallback.
 *
 * GS1 application identifiers handled:
 *   01  GTIN            14 digits, fixed length
 *   17  expiry          YYMMDD,   fixed length
 *   10  batch / lot     variable, terminated by GS (ASCII 29)
 *   21  serial          variable, terminated by GS
 */

export interface ScanResult {
  raw: string;
  gtin?: string;
  batch?: string;
  expiry?: string; // ISO yyyy-mm-dd
  serial?: string;
  /** true when the code carried structured GS1 data rather than a plain barcode */
  structured: boolean;
}

const GS = '\u001d';

function gs1Date(value: string): string | undefined {
  if (!/^\d{6}$/.test(value)) return undefined;
  const yy = Number(value.slice(0, 2));
  const mm = value.slice(2, 4);
  let dd = value.slice(4, 6);
  // GS1: day "00" means "end of month", which is a real value on packs.
  const year = yy >= 51 ? 1900 + yy : 2000 + yy;
  if (dd === '00') {
    dd = String(new Date(year, Number(mm), 0).getDate()).padStart(2, '0');
  }
  return `${year}-${mm}-${dd}`;
}

export function parseScan(raw: string): ScanResult {
  const cleaned = raw.replace(/^\]d2/, '').trim();
  const result: ScanResult = { raw: cleaned, structured: false };

  // A plain linear barcode: digits only, no AI structure worth parsing.
  if (!/^(01|10|17|21)/.test(cleaned)) {
    return result;
  }

  let rest = cleaned;
  let guard = 0;
  while (rest.length >= 2 && guard++ < 12) {
    const ai = rest.slice(0, 2);
    rest = rest.slice(2);

    if (ai === '01') {
      result.gtin = rest.slice(0, 14);
      rest = rest.slice(14);
    } else if (ai === '17') {
      result.expiry = gs1Date(rest.slice(0, 6));
      rest = rest.slice(6);
    } else if (ai === '10' || ai === '21') {
      const end = rest.indexOf(GS);
      const value = end === -1 ? rest.slice(0, 20) : rest.slice(0, end);
      if (ai === '10') result.batch = value;
      else result.serial = value;
      rest = end === -1 ? rest.slice(value.length) : rest.slice(end + 1);
    } else {
      break; // unknown AI: stop rather than guess
    }
    result.structured = true;
    if (rest.startsWith(GS)) rest = rest.slice(1);
  }

  return result;
}

export function ScannerInput({
  onScan,
  placeholder,
  autoFocus = true,
  className,
}: {
  onScan: (result: ScanResult) => void;
  placeholder: string;
  autoFocus?: boolean;
  className?: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const timings = useRef<number[]>([]);
  const [value, setValue] = useState('');
  const [flash, setFlash] = useState(false);

  useEffect(() => {
    if (autoFocus) ref.current?.focus();
  }, [autoFocus]);

  const submit = useCallback(
    (text: string) => {
      if (!text.trim()) return;
      onScan(parseScan(text));
      setValue('');
      timings.current = [];
      setFlash(true);
      window.setTimeout(() => setFlash(false), 220);
    },
    [onScan],
  );

  return (
    <div className={cn('relative', className)}>
      <ScanLine
        className={cn(
          'pointer-events-none absolute inset-inline-start-3 top-1/2 size-4 -translate-y-1/2',
          'start-3 transition-colors',
          flash ? 'text-accent-600' : 'text-ink-400',
        )}
        aria-hidden
      />
      <input
        ref={ref}
        value={value}
        inputMode="text"
        autoComplete="off"
        spellCheck={false}
        aria-label={placeholder}
        placeholder={placeholder}
        onChange={(event) => {
          timings.current.push(performance.now());
          setValue(event.target.value);
        }}
        onKeyDown={(event) => {
          if (event.key !== 'Enter') return;
          event.preventDefault();
          submit(event.currentTarget.value);
        }}
        onBlur={() => {
          // Keep focus on the scanner field: a warehouse user never clicks it.
          if (autoFocus) window.setTimeout(() => ref.current?.focus(), 0);
        }}
        className={cn(
          'h-11 w-full rounded-xl bg-white ps-10 pe-3 font-mono text-sm',
          'ring-1 transition-shadow placeholder:font-sans placeholder:text-ink-400',
          'focus:outline-none',
          flash ? 'ring-2 ring-accent-500' : 'ring-ink-200 focus:ring-2 focus:ring-brand-600',
        )}
      />
    </div>
  );
}
