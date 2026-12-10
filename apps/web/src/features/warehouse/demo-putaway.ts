import type { Location, ScannedBatch } from './putaway-data';

export const LOCATIONS: Location[] = [
  {
    id: 'l1',
    code: 'A-03',
    name: 'Allée A-03',
    purpose: 'storage',
    temperature: 'ambient',
    secure: false,
    freeSlots: 42,
  },
  {
    id: 'l2',
    code: 'CF-2',
    name: 'Chambre froide 2',
    purpose: 'cold_room',
    temperature: 'refrigerated',
    secure: false,
    freeSlots: 18,
  },
  {
    id: 'l3',
    code: 'S-01',
    name: 'Local stupéfiants',
    purpose: 'storage',
    temperature: 'ambient',
    secure: true,
    freeSlots: 6,
  },
  {
    id: 'l4',
    code: 'C-04',
    name: 'Allée C-04',
    purpose: 'storage',
    temperature: 'ambient',
    secure: false,
    freeSlots: 0,
  },
  {
    id: 'l5',
    code: 'Q-01',
    name: 'Quarantaine',
    purpose: 'quarantine',
    temperature: 'ambient',
    secure: false,
    freeSlots: 30,
  },
  {
    id: 'l6',
    code: 'CFQ-1',
    name: 'Quarantaine froide',
    purpose: 'quarantine',
    temperature: 'refrigerated',
    secure: false,
    freeSlots: 12,
  },
];

const DOCK = LOCATIONS[4];

/** Three cartons on the dock, each one a different decision. */
export const SCANNED: ScannedBatch[] = [
  {
    batchNumber: 'VEN-2208',
    productName: 'Ventoline 100 µg',
    productCode: 'GSK-VEN-100',
    storageClass: 'refrigerated',
    quantity: 60,
    expiryDate: '2027-09-30',
    released: true,
    fromLocation: DOCK,
  },
  {
    batchNumber: 'AMX-4471',
    productName: 'Amoxicilline 500 mg',
    productCode: 'SAI-AMX-500',
    storageClass: 'ambient',
    quantity: 240,
    expiryDate: '2028-06-30',
    released: false,
    fromLocation: DOCK,
  },
  {
    batchNumber: 'RIV-0092',
    productName: 'Rivotril 2 mg',
    productCode: 'ROC-RIV-2',
    storageClass: 'controlled',
    quantity: 30,
    expiryDate: '2028-02-28',
    released: true,
    fromLocation: DOCK,
  },
];
