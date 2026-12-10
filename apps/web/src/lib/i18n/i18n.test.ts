import { describe, expect, it } from 'vitest';

import ar from './ar.json';
import en from './en.json';
import fr from './fr.json';

type Tree = { [key: string]: string | Tree };

function flatten(tree: Tree, prefix = ''): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === 'string' ? [`${prefix}${key}`] : flatten(value, `${prefix}${key}.`),
  );
}

const CATALOGUES = { ar, fr, en } as unknown as Record<string, Tree>;

describe('translation catalogues', () => {
  it('carry the same keys in every language', () => {
    // A key present in Arabic but missing in French does not fall back to
    // anything readable: the screen shows "actions.col_due" to the user. This
    // is the only test that catches it, because nothing else reads French.
    const base = flatten(CATALOGUES.ar).sort();
    for (const [lang, tree] of Object.entries(CATALOGUES)) {
      const keys = flatten(tree).sort();
      const missing = base.filter((key) => !keys.includes(key));
      const extra = keys.filter((key) => !base.includes(key));
      expect({ lang, missing, extra }).toEqual({ lang, missing: [], extra: [] });
    }
  });

  it('have no empty strings', () => {
    for (const [lang, tree] of Object.entries(CATALOGUES)) {
      const blanks = flatten(tree).filter((key) => {
        const value = key
          .split('.')
          .reduce<string | Tree>((node, part) => (node as Tree)[part], tree);
        return typeof value === 'string' && value.trim() === '';
      });
      expect({ lang, blanks }).toEqual({ lang, blanks: [] });
    }
  });

  it('keep interpolation placeholders consistent across languages', () => {
    // {{value}} renamed in one language silently renders the literal braces.
    const placeholders = (text: string) => (text.match(/\{\{(\w+)\}\}/g) ?? []).sort();
    const read = (tree: Tree, key: string) =>
      key.split('.').reduce<string | Tree>((node, part) => (node as Tree)[part], tree) as string;

    for (const key of flatten(CATALOGUES.ar)) {
      const expected = placeholders(read(CATALOGUES.ar, key));
      for (const lang of ['fr', 'en']) {
        expect({ key, lang, placeholders: placeholders(read(CATALOGUES[lang], key)) }).toEqual({
          key,
          lang,
          placeholders: expected,
        });
      }
    }
  });
});
