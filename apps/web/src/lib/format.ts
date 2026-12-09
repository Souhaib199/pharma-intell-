/**
 * Money and dates. Algeria uses Western digits and DZD.
 * Never format money with toFixed on a float coming from the API: the
 * backend sends Numeric(18,2) as a string, and it stays a string here.
 */
export function money(amount: string | number | null | undefined, currency = 'DZD') {
  if (amount === null || amount === undefined || amount === '') return '—';
  const n = typeof amount === 'string' ? Number(amount) : amount;
  if (Number.isNaN(n)) return '—';
  return `${new Intl.NumberFormat('fr-DZ', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n)} ${currency}`;
}

export function qty(n: number | null | undefined) {
  if (n === null || n === undefined) return '—';
  return new Intl.NumberFormat('fr-DZ').format(n);
}

/** Business dates are dates, not timestamps. Render them as such. */
export function isoDate(value: string | null | undefined) {
  if (!value) return '—';
  return value.slice(0, 10);
}

/** Days until an expiry date. Negative means already expired. */
export function daysUntil(isoDay: string | null | undefined): number | null {
  if (!isoDay) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(`${isoDay.slice(0, 10)}T00:00:00`);
  return Math.round((target.getTime() - today.getTime()) / 86_400_000);
}
