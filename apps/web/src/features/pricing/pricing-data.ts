/**
 * Pricing vocabulary, and nothing more.
 *
 * The margin bands of décret exécutif 98-44, the handling criteria, the
 * dormancy cut and the near-expiry floor all live in
 * `app/domains/pricing/` on the server. They were duplicated here, and a
 * second implementation of a rule that decides what the depot may legally
 * charge is a liability: the two drift, and the browser's copy is the one
 * nobody tests against a real invoice.
 *
 * What is left is the two words the screen needs to name a choice.
 */

/** How a rate is applied: cost x (1 + rate), or rate as a share of the sale. */
export type MarginBasis = 'cost_markup' | 'sale_margin';

/** Imported lines carry a different ceiling from locally made ones. */
export type Origin = 'imported' | 'local';
