"""tenant isolation via row level security

Enables and FORCEs row level security on all 90 tenant-scoped
tables, with a policy that admits a row only when its tenant_id matches the
transaction-local `app.current_tenant` setting.

Isolation previously rested on 90 tables' worth of hand-written
predicates. One forgotten WHERE clause was a cross-tenant leak that nothing
in CI would catch. Now the database filters regardless.

FORCE matters: without it the table owner — which is what the application
usually connects as — is exempt from its own policies.

Fail-closed: with the setting unset, NULLIF returns NULL, the comparison is
NULL, and no rows are visible. Forgetting to establish tenant context
returns nothing rather than everything.

`app.platform_scope` is the deliberate escape hatch for provisioning and
cross-tenant analytics. It is set only by app.db.tenancy.platform_scope().

Revision ID: 0002_tenant_rls
Revises: 0001_baseline
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_tenant_rls"
down_revision: str | Sequence[str] | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE application_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE application_events FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON application_events
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_events FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON audit_events
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE batches ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE batches FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON batches
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE communication_deliveries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE communication_deliveries FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON communication_deliveries
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE credit_note_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_note_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON credit_note_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE credit_notes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_notes FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON credit_notes
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE credit_order_overrides ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_order_overrides FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON credit_order_overrides
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE customer_credit_holds ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE customer_credit_holds FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON customer_credit_holds
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE customer_returns ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE customer_returns FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON customer_returns
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE customer_workspaces ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE customer_workspaces FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON customer_workspaces
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE deliveries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE deliveries FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON deliveries
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE delivery_number_counters ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE delivery_number_counters FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON delivery_number_counters
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE document_number_counters ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_number_counters FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON document_number_counters
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE entitlement_rules ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE entitlement_rules FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON entitlement_rules
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE fulfillment_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fulfillment_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON fulfillment_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE fulfillments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fulfillments FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON fulfillments
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE inventory_balances ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE inventory_balances FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON inventory_balances
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE inventory_reservations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE inventory_reservations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON inventory_reservations
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE invoice_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE invoice_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON invoice_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE invoices ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE invoices FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON invoices
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE manufacturers ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE manufacturers FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON manufacturers
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_acknowledgements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_acknowledgements FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_acknowledgements
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_batches ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_batches FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_batches
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_cases ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_cases FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_cases
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_financial_links ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_financial_links FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_financial_links
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_recipients ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_recipients FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_recipients
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_returns ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_returns FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_returns
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE medicine_recall_timeline ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_timeline FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON medicine_recall_timeline
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE notifications ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON notifications
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE order_number_counters ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE order_number_counters FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON order_number_counters
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE payment_allocations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payment_allocations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON payment_allocations
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE payments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payments FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON payments
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacies FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacies
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_inventory_balances ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_balances FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_inventory_balances
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_inventory_batches ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_batches FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_inventory_batches
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_inventory_conditions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_conditions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_inventory_conditions
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_inventory_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_inventory_settings
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_memberships
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_products ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_products FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_products
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_reorder_policies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_reorder_policies FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_reorder_policies
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_closings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_closings FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_closings
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_return_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_return_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_return_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_return_restocks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_return_restocks FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_return_restocks
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_returns ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_returns FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_returns
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_sale_allocations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_allocations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_sale_allocations
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_sale_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_sale_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_sale_payments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_payments FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_sale_payments
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_sale_sequences ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_sequences FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_sale_sequences
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_retail_sales ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sales FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_retail_sales
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_stock_count_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_count_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_stock_count_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_stock_counts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_counts FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_stock_counts
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_stock_movements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_movements FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_stock_movements
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_stock_receipt_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_receipt_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_stock_receipt_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE pharmacy_stock_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_receipts FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON pharmacy_stock_receipts
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE portal_invitations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_invitations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON portal_invitations
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE portal_order_idempotency ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_order_idempotency FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON portal_order_idempotency
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE portal_password_reset_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_password_reset_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON portal_password_reset_tokens
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE portal_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_sessions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON portal_sessions
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE portal_users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_users FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON portal_users
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE product_prices ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE product_prices FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON product_prices
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE product_suppliers ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE product_suppliers FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON product_suppliers
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE products ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE products FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON products
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE purchase_order_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_order_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON purchase_order_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE purchase_orders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_orders FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON purchase_orders
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE purchase_receipt_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_receipt_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON purchase_receipt_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE purchase_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_receipts FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON purchase_receipts
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE quality_certificates ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE quality_certificates FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON quality_certificates
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE quality_inspections ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE quality_inspections FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON quality_inspections
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE receivable_contact_attempts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE receivable_contact_attempts FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON receivable_contact_attempts
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE receivable_grace_periods ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE receivable_grace_periods FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON receivable_grace_periods
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE return_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE return_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON return_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE return_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE return_receipts FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON return_receipts
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE roles ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON roles
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE sales_order_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sales_order_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON sales_order_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE sales_orders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sales_orders FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON sales_orders
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE stock_locations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE stock_locations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON stock_locations
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE stock_movements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE stock_movements FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON stock_movements
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE supplier_claims ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_claims FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON supplier_claims
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE supplier_quality_dispositions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_dispositions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON supplier_quality_dispositions
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE supplier_quality_return_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_return_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON supplier_quality_return_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE supplier_quality_return_shipment_lines ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_return_shipment_lines FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON supplier_quality_return_shipment_lines
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE supplier_quality_return_shipments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_return_shipments FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON supplier_quality_return_shipments
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE supplier_quality_returns ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_returns FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON supplier_quality_returns
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE suppliers ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE suppliers FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON suppliers
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE user_roles ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE user_roles FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON user_roles
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON users
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE vehicles ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vehicles FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON vehicles
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE warehouses ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE warehouses FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON warehouses
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE workspace_entitlements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE workspace_entitlements FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON workspace_entitlements
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )
    op.execute("ALTER TABLE workspace_memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE workspace_memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON workspace_memberships
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
            OR current_setting('app.platform_scope', true) = 'on'
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON workspace_memberships")
    op.execute("ALTER TABLE workspace_memberships NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE workspace_memberships DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON workspace_entitlements")
    op.execute("ALTER TABLE workspace_entitlements NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE workspace_entitlements DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON warehouses")
    op.execute("ALTER TABLE warehouses NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE warehouses DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON vehicles")
    op.execute("ALTER TABLE vehicles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vehicles DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON users")
    op.execute("ALTER TABLE users NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON user_roles")
    op.execute("ALTER TABLE user_roles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE user_roles DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON suppliers")
    op.execute("ALTER TABLE suppliers NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE suppliers DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON supplier_quality_returns")
    op.execute("ALTER TABLE supplier_quality_returns NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_returns DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON supplier_quality_return_shipments")
    op.execute("ALTER TABLE supplier_quality_return_shipments NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_return_shipments DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON supplier_quality_return_shipment_lines")
    op.execute("ALTER TABLE supplier_quality_return_shipment_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_return_shipment_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON supplier_quality_return_lines")
    op.execute("ALTER TABLE supplier_quality_return_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_return_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON supplier_quality_dispositions")
    op.execute("ALTER TABLE supplier_quality_dispositions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_quality_dispositions DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON supplier_claims")
    op.execute("ALTER TABLE supplier_claims NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE supplier_claims DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON stock_movements")
    op.execute("ALTER TABLE stock_movements NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE stock_movements DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON stock_locations")
    op.execute("ALTER TABLE stock_locations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE stock_locations DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON sales_orders")
    op.execute("ALTER TABLE sales_orders NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sales_orders DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON sales_order_lines")
    op.execute("ALTER TABLE sales_order_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sales_order_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON roles")
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON return_receipts")
    op.execute("ALTER TABLE return_receipts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE return_receipts DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON return_lines")
    op.execute("ALTER TABLE return_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE return_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON receivable_grace_periods")
    op.execute("ALTER TABLE receivable_grace_periods NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE receivable_grace_periods DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON receivable_contact_attempts")
    op.execute("ALTER TABLE receivable_contact_attempts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE receivable_contact_attempts DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON quality_inspections")
    op.execute("ALTER TABLE quality_inspections NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE quality_inspections DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON quality_certificates")
    op.execute("ALTER TABLE quality_certificates NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE quality_certificates DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON purchase_receipts")
    op.execute("ALTER TABLE purchase_receipts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_receipts DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON purchase_receipt_lines")
    op.execute("ALTER TABLE purchase_receipt_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_receipt_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON purchase_orders")
    op.execute("ALTER TABLE purchase_orders NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_orders DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON purchase_order_lines")
    op.execute("ALTER TABLE purchase_order_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE purchase_order_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON products")
    op.execute("ALTER TABLE products NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE products DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON product_suppliers")
    op.execute("ALTER TABLE product_suppliers NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE product_suppliers DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON product_prices")
    op.execute("ALTER TABLE product_prices NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE product_prices DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON portal_users")
    op.execute("ALTER TABLE portal_users NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_users DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON portal_sessions")
    op.execute("ALTER TABLE portal_sessions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_sessions DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON portal_password_reset_tokens")
    op.execute("ALTER TABLE portal_password_reset_tokens NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_password_reset_tokens DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON portal_order_idempotency")
    op.execute("ALTER TABLE portal_order_idempotency NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_order_idempotency DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON portal_invitations")
    op.execute("ALTER TABLE portal_invitations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE portal_invitations DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_stock_receipts")
    op.execute("ALTER TABLE pharmacy_stock_receipts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_receipts DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_stock_receipt_lines")
    op.execute("ALTER TABLE pharmacy_stock_receipt_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_receipt_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_stock_movements")
    op.execute("ALTER TABLE pharmacy_stock_movements NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_movements DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_stock_counts")
    op.execute("ALTER TABLE pharmacy_stock_counts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_counts DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_stock_count_lines")
    op.execute("ALTER TABLE pharmacy_stock_count_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_stock_count_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_sales")
    op.execute("ALTER TABLE pharmacy_retail_sales NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sales DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_sale_sequences")
    op.execute("ALTER TABLE pharmacy_retail_sale_sequences NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_sequences DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_sale_payments")
    op.execute("ALTER TABLE pharmacy_retail_sale_payments NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_payments DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_sale_lines")
    op.execute("ALTER TABLE pharmacy_retail_sale_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_sale_allocations")
    op.execute("ALTER TABLE pharmacy_retail_sale_allocations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_sale_allocations DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_returns")
    op.execute("ALTER TABLE pharmacy_retail_returns NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_returns DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_return_restocks")
    op.execute("ALTER TABLE pharmacy_retail_return_restocks NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_return_restocks DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_return_lines")
    op.execute("ALTER TABLE pharmacy_retail_return_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_return_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_retail_closings")
    op.execute("ALTER TABLE pharmacy_retail_closings NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_retail_closings DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_reorder_policies")
    op.execute("ALTER TABLE pharmacy_reorder_policies NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_reorder_policies DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_products")
    op.execute("ALTER TABLE pharmacy_products NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_products DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_memberships")
    op.execute("ALTER TABLE pharmacy_memberships NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_memberships DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_inventory_settings")
    op.execute("ALTER TABLE pharmacy_inventory_settings NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_settings DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_inventory_conditions")
    op.execute("ALTER TABLE pharmacy_inventory_conditions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_conditions DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_inventory_batches")
    op.execute("ALTER TABLE pharmacy_inventory_batches NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_batches DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacy_inventory_balances")
    op.execute("ALTER TABLE pharmacy_inventory_balances NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacy_inventory_balances DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON pharmacies")
    op.execute("ALTER TABLE pharmacies NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pharmacies DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON payments")
    op.execute("ALTER TABLE payments NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payments DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON payment_allocations")
    op.execute("ALTER TABLE payment_allocations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payment_allocations DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON order_number_counters")
    op.execute("ALTER TABLE order_number_counters NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE order_number_counters DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON notifications")
    op.execute("ALTER TABLE notifications NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_timeline")
    op.execute("ALTER TABLE medicine_recall_timeline NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_timeline DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_returns")
    op.execute("ALTER TABLE medicine_recall_returns NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_returns DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_recipients")
    op.execute("ALTER TABLE medicine_recall_recipients NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_recipients DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_financial_links")
    op.execute("ALTER TABLE medicine_recall_financial_links NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_financial_links DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_cases")
    op.execute("ALTER TABLE medicine_recall_cases NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_cases DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_batches")
    op.execute("ALTER TABLE medicine_recall_batches NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_batches DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON medicine_recall_acknowledgements")
    op.execute("ALTER TABLE medicine_recall_acknowledgements NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicine_recall_acknowledgements DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON manufacturers")
    op.execute("ALTER TABLE manufacturers NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE manufacturers DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON invoices")
    op.execute("ALTER TABLE invoices NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE invoices DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON invoice_lines")
    op.execute("ALTER TABLE invoice_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE invoice_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON inventory_reservations")
    op.execute("ALTER TABLE inventory_reservations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE inventory_reservations DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON inventory_balances")
    op.execute("ALTER TABLE inventory_balances NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE inventory_balances DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON fulfillments")
    op.execute("ALTER TABLE fulfillments NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fulfillments DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON fulfillment_lines")
    op.execute("ALTER TABLE fulfillment_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fulfillment_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON entitlement_rules")
    op.execute("ALTER TABLE entitlement_rules NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE entitlement_rules DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON document_number_counters")
    op.execute("ALTER TABLE document_number_counters NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_number_counters DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON delivery_number_counters")
    op.execute("ALTER TABLE delivery_number_counters NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE delivery_number_counters DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON deliveries")
    op.execute("ALTER TABLE deliveries NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE deliveries DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON customer_workspaces")
    op.execute("ALTER TABLE customer_workspaces NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE customer_workspaces DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON customer_returns")
    op.execute("ALTER TABLE customer_returns NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE customer_returns DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON customer_credit_holds")
    op.execute("ALTER TABLE customer_credit_holds NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE customer_credit_holds DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON credit_order_overrides")
    op.execute("ALTER TABLE credit_order_overrides NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_order_overrides DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON credit_notes")
    op.execute("ALTER TABLE credit_notes NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_notes DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON credit_note_lines")
    op.execute("ALTER TABLE credit_note_lines NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_note_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON communication_deliveries")
    op.execute("ALTER TABLE communication_deliveries NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE communication_deliveries DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON batches")
    op.execute("ALTER TABLE batches NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE batches DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON audit_events")
    op.execute("ALTER TABLE audit_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_events DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON application_events")
    op.execute("ALTER TABLE application_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE application_events DISABLE ROW LEVEL SECURITY")
