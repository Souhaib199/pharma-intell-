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

export type DurationUnits = { min: string; hour: string; day: string };

const DEFAULT_UNITS: DurationUnits = { min: 'min', hour: 'h', day: 'd' };

/**
 * A duration in whole hours and days, for an SLA clock.
 *
 * Deliberately coarse: "3 h" and "2 d 4 h" are what someone working a
 * queue acts on. Minutes invite a false sense of precision about a target
 * that is itself a business guess.
 *
 * The units are passed in rather than hard-coded, because "52 j" is a
 * French abbreviation and it was appearing in the middle of Arabic
 * sentences.
 */
export function duration(ms: number, units: DurationUnits = DEFAULT_UNITS): string {
  const totalMinutes = Math.max(1, Math.round(Math.abs(ms) / 60_000));
  if (totalMinutes < 60) return `${totalMinutes} ${units.min}`;
  const hours = Math.floor(totalMinutes / 60);
  if (hours < 48) {
    const minutes = totalMinutes % 60;
    return `${minutes >= 30 ? hours + 1 : hours} ${units.hour}`;
  }
  const days = Math.floor(hours / 24);
  const rest = hours % 24;
  return rest === 0 ? `${days} ${units.day}` : `${days} ${units.day} ${rest} ${units.hour}`;
}

/**
 * A timestamp for a log line: `2026-12-09 17:23`, in every language.
 *
 * Localising this was the wrong instinct. `Intl.DateTimeFormat('ar-DZ')`
 * separates date from time with U+060C, the Arabic comma, which is a
 * strong right-to-left character sitting in the middle of the string: the
 * bidi algorithm then splits the stamp around it and renders
 * "0917:23 ،2026/12/" no matter what isolation wraps it.
 *
 * So the format is fixed and locale-independent. It is also the better
 * choice on its own merits for an audit trail: unambiguous about which
 * number is the day, no AM/PM, sorts as it reads, and consistent with
 * isoDate() elsewhere in this app. Only the time zone is the reader's.
 */
export function dateTime(value: string): string {
  const at = new Date(value);
  const date = new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(at);
  const time = new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(at);
  return `${date} ${time}`;
}

/** Just the clock, for a log whose rows are already grouped by day. */
export function clockTime(value: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value));
}

/** The calendar day, for the heading above a group of log rows. */
export function dayKey(value: string): string {
  return new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(value));
}

/**
 * A rate as a percentage, for a margin or a discount.
 *
 * One decimal place: 11% and 11.5% are different commercial decisions, and
 * 11.004% is noise from a multiplication nobody asked to see.
 */
export function pct(rate: number): string {
  return `${(rate * 100).toFixed(1).replace(/\.0$/, '')}%`;
}
