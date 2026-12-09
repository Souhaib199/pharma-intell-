import { describe, expect, it } from 'vitest';

import { parseScan } from './ScannerInput';

const GS = '\u001d';

describe('parseScan', () => {
  it('reads a plain linear barcode without inventing structure', () => {
    const result = parseScan('3400930000000');
    expect(result.structured).toBe(false);
    expect(result.raw).toBe('3400930000000');
    expect(result.gtin).toBeUndefined();
    expect(result.batch).toBeUndefined();
  });

  it('reads GTIN, expiry and batch from a GS1 DataMatrix', () => {
    // 01 GTIN(14) 17 YYMMDD 10 batch
    const result = parseScan('010340093000001217270430' + '10LOT24C451');
    expect(result.structured).toBe(true);
    expect(result.gtin).toBe('03400930000012');
    expect(result.expiry).toBe('2027-04-30');
    expect(result.batch).toBe('LOT24C451');
  });

  it('terminates a variable-length field at the group separator', () => {
    const result = parseScan(`10LOT24C451${GS}17271130`);
    expect(result.batch).toBe('LOT24C451');
    expect(result.expiry).toBe('2027-11-30');
  });

  it('reads a serial number when the pack is serialised', () => {
    //            01 GTIN(14)        21 serial    GS  10 batch
    const result = parseScan(`010340093000001221ABC123456${GS}10LOT9`);
    expect(result.serial).toBe('ABC123456');
    expect(result.batch).toBe('LOT9');
  });

  it('expands day 00 to the last day of the month, as GS1 specifies', () => {
    // 2027-02 is not a leap year: 28 days.
    expect(parseScan('17270200').expiry).toBe('2027-02-28');
    // 2028-02 is a leap year: 29 days.
    expect(parseScan('17280200').expiry).toBe('2028-02-29');
  });

  it('reads a two-digit year below 51 as 20xx and above as 19xx', () => {
    expect(parseScan('17300115').expiry).toBe('2030-01-15');
    expect(parseScan('17990115').expiry).toBe('1999-01-15');
  });

  it('strips the symbology identifier some scanners prefix', () => {
    const result = parseScan(']d2' + '0103400930000012');
    expect(result.gtin).toBe('03400930000012');
  });

  it('stops rather than guessing when it meets an unknown identifier', () => {
    const result = parseScan('0103400930000012' + '99SOMETHINGELSE');
    expect(result.gtin).toBe('03400930000012');
    expect(result.batch).toBeUndefined();
    expect(result.structured).toBe(true);
  });

  it('rejects a malformed date instead of producing a wrong one', () => {
    expect(parseScan('1727AB30').expiry).toBeUndefined();
  });
});
