import type { PortalOrder } from './orders-data';

const ago = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString();
const today = () => new Date().toISOString().slice(0, 10);

/** One order at each stage, including a short delivery waiting to be confirmed. */
export const PORTAL_ORDERS: PortalOrder[] = [
  {
    id: 'o1',
    orderNumber: 'ORD-2026-004471',
    placedAt: ago(5),
    status: 'dispatched',
    deliveryNumber: 'LIV-2026-8812',
    plannedDate: today(),
    receivedBy: null,
    lines: [
      {
        productName: 'Amoxicilline 500 mg',
        ordered: 90,
        shipped: 90,
        received: null,
        unitPrice: 1840,
      },
      {
        productName: 'Doliprane 1000 mg',
        ordered: 60,
        shipped: 60,
        received: null,
        unitPrice: 640,
      },
    ],
  },
  {
    id: 'o2',
    orderNumber: 'ORD-2026-004468',
    placedAt: ago(26),
    status: 'preparing',
    deliveryNumber: null,
    plannedDate: null,
    receivedBy: null,
    lines: [
      {
        productName: 'Ventoline 100 µg',
        ordered: 40,
        shipped: 24,
        received: null,
        unitPrice: 1120,
      },
      {
        productName: 'Insuline Lantus SoloStar',
        ordered: 30,
        shipped: 30,
        received: null,
        unitPrice: 2280,
      },
    ],
  },
  {
    id: 'o3',
    orderNumber: 'ORD-2026-004452',
    placedAt: ago(74),
    status: 'delivered',
    deliveryNumber: 'LIV-2026-8790',
    plannedDate: today(),
    receivedBy: 'Dr. Leïla Ait Saada',
    lines: [
      {
        productName: 'Paracétamol 1000 mg',
        ordered: 120,
        shipped: 120,
        received: 109,
        unitPrice: 640,
      },
      {
        productName: 'Amoxicilline 500 mg',
        ordered: 48,
        shipped: 48,
        received: 48,
        unitPrice: 1840,
      },
    ],
  },
  {
    id: 'o4',
    orderNumber: 'ORD-2026-004474',
    placedAt: ago(1),
    status: 'confirmed',
    deliveryNumber: null,
    plannedDate: null,
    receivedBy: null,
    lines: [
      {
        productName: 'Rivotril 2 mg',
        ordered: 10,
        shipped: null,
        received: null,
        unitPrice: 980,
      },
    ],
  },
];
