/**
 * Who is signed in on the pharmacy side.
 *
 * A separate realm from depot staff, not a role within it: a pharmacy holds
 * portal capabilities and a different session cookie, so these screens cannot
 * reach warehouse or finance data even by mistake. It is also why an
 * administrator cannot order medicines — ordering lives behind a login they do
 * not have, rather than behind a permission someone could grant by accident.
 */

export type PortalSession = {
  portalUserId: string;
  tenantId: string;
  pharmacyId: string;
  pharmacyName: string;
  customerCode: string;
  pharmacyStatus: string;
  email: string;
  role: string;
  capabilities: readonly string[];
};

type PortalMeRead = {
  portal_user_id: string;
  tenant_id: string;
  pharmacy_id: string;
  pharmacy_name: string;
  customer_code: string;
  pharmacy_status: string;
  email: string;
  role: string;
  capabilities?: string[] | null;
  csrf_token?: string | null;
};

export function toPortalSession(payload: PortalMeRead): PortalSession {
  return {
    portalUserId: payload.portal_user_id,
    tenantId: payload.tenant_id,
    pharmacyId: payload.pharmacy_id,
    pharmacyName: payload.pharmacy_name,
    customerCode: payload.customer_code,
    pharmacyStatus: payload.pharmacy_status,
    email: payload.email,
    role: payload.role,
    capabilities: payload.capabilities ?? [],
  };
}

export function hasCapability(session: PortalSession | null, capability: string): boolean {
  return session ? session.capabilities.includes(capability) : false;
}

/**
 * A pharmacy that is suspended can sign in and read, but must not be allowed
 * to place an order that will be refused downstream. Saying so at the door is
 * kinder than failing at checkout.
 */
export function canOrder(session: PortalSession | null): boolean {
  return session !== null && session.pharmacyStatus === 'active';
}
