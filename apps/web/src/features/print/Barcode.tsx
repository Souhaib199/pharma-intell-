/** A Code 128 barcode, drawn by JsBarcode.
 *
 * Not hand-rolled. An encoder with one wrong entry in its pattern table
 * produces a barcode that either fails to scan — visible, harmless — or
 * scans as a different lot, which in a pharmacy is the kind of invisible
 * failure that ends up in somebody's prescription. This is the library
 * every supermarket checkout's worth of scanning has already tested.
 *
 * Code 128 rather than a 2D symbology: it reads on the cheap 1D scanners a
 * depot already owns, and it encodes the batch number, which is the key the
 * put-away and picking screens look a lot up by.
 */

import JsBarcode from 'jsbarcode';
import { useEffect, useRef } from 'react';

export function Barcode({ value }: { value: string }) {
  const node = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!node.current) return;
    try {
      JsBarcode(node.current, value, {
        format: 'CODE128',
        displayValue: false,
        margin: 0,
        // Module width and height in CSS pixels; the SVG is then scaled to
        // the label by the stylesheet. 2px keeps the narrow bar wide enough
        // to survive a 300dpi laser printer.
        width: 2,
        height: 60,
      });
    } catch {
      // An unencodable value leaves the printed lot number as the only
      // reference, which is still a usable label.
      node.current.replaceChildren();
    }
  }, [value]);

  return <svg ref={node} role="img" aria-label={value} />;
}
