"""baseline schema

Squashed baseline. Replaces the original 40 migrations, which could not run:
migration 0030 put CREATE FUNCTION and CREATE TRIGGER in one prepared
statement and asyncpg rejects that, so the chain never reached head.

DDL is emitted by SQLAlchemy from the model metadata, which orders tables
topologically and resolves circular foreign keys with deferred ALTER TABLE.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        r"""
        CREATE TABLE tenants (
            legal_name VARCHAR(255) NOT NULL, 
            display_name VARCHAR(255) NOT NULL, 
            slug VARCHAR(80) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            country_code VARCHAR(2) DEFAULT 'DZ' NOT NULL, 
            default_currency_code VARCHAR(3) DEFAULT 'DZD' NOT NULL, 
            default_timezone VARCHAR(64) DEFAULT 'Africa/Algiers' NOT NULL, 
            default_payment_term_days INTEGER DEFAULT '45' NOT NULL, 
            default_grace_period_days INTEGER DEFAULT '10' NOT NULL, 
            payment_terms_enabled BOOLEAN DEFAULT 'true' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_tenants_slug_format CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'), 
            CONSTRAINT ck_tenants_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_tenants_country_code_format CHECK (country_code = upper(country_code) and length(country_code) = 2), 
            CONSTRAINT ck_tenants_currency_code_format CHECK (default_currency_code = upper(default_currency_code) and length(default_currency_code) = 3), 
            CONSTRAINT ck_tenants_payment_term_nonnegative CHECK (default_payment_term_days >= 0), 
            CONSTRAINT ck_tenants_grace_period_nonnegative CHECK (default_grace_period_days >= 0)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_tenants_status ON tenants (status)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_tenants_slug ON tenants (slug)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_stock_movements (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            direction VARCHAR(4) NOT NULL, 
            movement_type VARCHAR(32) NOT NULL, 
            reference VARCHAR(180), 
            reason VARCHAR(500), 
            actor_portal_user_id UUID NOT NULL, 
            retail_sale_id UUID, 
            retail_sale_line_id UUID, 
            retail_return_id UUID, 
            retail_return_line_id UUID, 
            stock_count_line_id UUID, 
            occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_movements_positive CHECK (quantity > 0), 
            CONSTRAINT ck_pharmacy_movements_direction CHECK (direction in ('in', 'out')), 
            CONSTRAINT ck_pharmacy_movements_type CHECK (movement_type in ('opening_balance', 'receipt', 'delivery_import', 'sale', 'manual_out', 'damaged', 'expired', 'return_to_supplier', 'adjustment_in', 'adjustment_out')), 
            CONSTRAINT uq_pharmacy_movements_tenant_id_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_movements_scope_product ON pharmacy_stock_movements (tenant_id, pharmacy_id, pharmacy_product_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_movements_scope_created ON pharmacy_stock_movements (tenant_id, pharmacy_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_stock_count_lines (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            count_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            system_quantity_snapshot INTEGER NOT NULL, 
            system_quantity_at_completion INTEGER, 
            counted_quantity INTEGER, 
            variance INTEGER, 
            reason VARCHAR(500), 
            adjustment_movement_id UUID, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_stock_count_snapshot_nonnegative CHECK (system_quantity_snapshot >= 0), 
            CONSTRAINT ck_stock_count_counted_nonnegative CHECK (counted_quantity is null or counted_quantity >= 0), 
            CONSTRAINT uq_pharmacy_stock_count_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacy_stock_count_lines_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            CONSTRAINT uq_pharmacy_stock_count_line_position UNIQUE (tenant_id, pharmacy_id, count_id, pharmacy_product_id, batch_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_stock_count_lines_count ON pharmacy_stock_count_lines (tenant_id, pharmacy_id, count_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE permissions (
            code VARCHAR(120) NOT NULL, 
            description VARCHAR(500), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_permissions_code_format CHECK (code ~ '^[a-z]+(\.[a-z][a-z0-9_]*)+$')
        )
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_permissions_code ON permissions (code)
        """
    )
    op.execute(
        r"""
        CREATE TABLE audit_events (
            tenant_id UUID NOT NULL, 
            actor_user_id UUID NOT NULL, 
            action_code VARCHAR(64) NOT NULL, 
            target_type VARCHAR(64) NOT NULL, 
            target_id UUID, 
            request_id VARCHAR(128) NOT NULL, 
            occurred_at TIMESTAMP WITH TIME ZONE DEFAULT 'now()' NOT NULL, 
            metadata JSONB DEFAULT '{}' NOT NULL, 
            id UUID NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_audit_events_action_code_format CHECK (action_code ~ '^[a-z][a-z_]*(\.[a-z][a-z_]*)+$'), 
            CONSTRAINT ck_audit_events_target_type_format CHECK (target_type ~ '^[a-z][a-z_]*(\.[a-z][a-z_]*)*$'), 
            CONSTRAINT fk_audit_events_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_audit_events_tenant_action_occurred_at ON audit_events (tenant_id, action_code, occurred_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_audit_events_tenant_occurred_at ON audit_events (tenant_id, occurred_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_audit_events_tenant_target_occurred_at ON audit_events (tenant_id, target_type, target_id, occurred_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_audit_events_tenant_actor_occurred_at ON audit_events (tenant_id, actor_user_id, occurred_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE manufacturers (
            tenant_id UUID NOT NULL, 
            name VARCHAR(255) NOT NULL, 
            country_code VARCHAR(2) DEFAULT 'DZ' NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_manufacturers_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_manufacturers_country_code_format CHECK (country_code = upper(country_code) and length(country_code) = 2), 
            CONSTRAINT uq_manufacturers_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_manufacturers_tenant_id_name UNIQUE (tenant_id, name), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_manufacturers_tenant_id_status ON manufacturers (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_manufacturers_tenant_id_name ON manufacturers (tenant_id, name)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_manufacturers_tenant_id ON manufacturers (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE suppliers (
            tenant_id UUID NOT NULL, 
            supplier_code VARCHAR(32) NOT NULL, 
            legal_name VARCHAR(255) NOT NULL, 
            display_name VARCHAR(255), 
            country_code VARCHAR(2) DEFAULT 'DZ' NOT NULL, 
            business_phone VARCHAR(32), 
            business_email VARCHAR(320), 
            address VARCHAR(500), 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_suppliers_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_suppliers_country_code_format CHECK (country_code = upper(country_code) and length(country_code) = 2), 
            CONSTRAINT ck_suppliers_code_format CHECK (supplier_code = upper(supplier_code) and supplier_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'), 
            CONSTRAINT uq_suppliers_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_suppliers_tenant_id_code UNIQUE (tenant_id, supplier_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_suppliers_tenant_id_status ON suppliers (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_suppliers_tenant_id ON suppliers (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_suppliers_tenant_id_name ON suppliers (tenant_id, legal_name)
        """
    )
    op.execute(
        r"""
        CREATE TABLE communication_deliveries (
            tenant_id UUID, 
            recipient_type VARCHAR(32) NOT NULL, 
            recipient_id UUID NOT NULL, 
            template_key VARCHAR(80) NOT NULL, 
            deduplication_key VARCHAR(180) NOT NULL, 
            channel VARCHAR(16) DEFAULT 'email' NOT NULL, 
            provider VARCHAR(32) DEFAULT 'disabled' NOT NULL, 
            status VARCHAR(16) DEFAULT 'pending' NOT NULL, 
            attempt_count INTEGER DEFAULT '0' NOT NULL, 
            last_error_code VARCHAR(80), 
            next_attempt_at TIMESTAMP WITH TIME ZONE, 
            sent_at TIMESTAMP WITH TIME ZONE, 
            last_attempt_at TIMESTAMP WITH TIME ZONE, 
            processing_started_at TIMESTAMP WITH TIME ZONE, 
            lease_expires_at TIMESTAMP WITH TIME ZONE, 
            provider_message_id VARCHAR(255), 
            encrypted_payload TEXT, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_communication_delivery_status CHECK (status in ('pending', 'processing', 'retry_pending', 'sent', 'failed', 'dead_letter')), 
            CONSTRAINT ck_communication_delivery_channel CHECK (channel in ('email')), 
            CONSTRAINT ck_communication_delivery_attempts CHECK (attempt_count >= 0), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_communication_deliveries_recipient ON communication_deliveries (recipient_type, recipient_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_communication_deliveries_deduplication ON communication_deliveries (deduplication_key)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_communication_deliveries_lease ON communication_deliveries (status, lease_expires_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_communication_deliveries_status_next ON communication_deliveries (status, next_attempt_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE entitlement_rules (
            tenant_id UUID NOT NULL, 
            workspace_type VARCHAR(32) NOT NULL, 
            feature_code VARCHAR(120) NOT NULL, 
            metric VARCHAR(32) NOT NULL, 
            threshold_value NUMERIC(18, 2), 
            enabled BOOLEAN DEFAULT 'true' NOT NULL, 
            created_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_entitlement_rules_metric CHECK (metric in ('fulfilled_order_count', 'fulfilled_order_value', 'manual')), 
            CONSTRAINT ck_entitlement_rules_threshold CHECK (threshold_value is null or threshold_value >= 0), 
            CONSTRAINT uq_entitlement_rules_feature UNIQUE (tenant_id, workspace_type, feature_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_entitlement_rules_tenant_type ON entitlement_rules (tenant_id, workspace_type)
        """
    )
    op.execute(
        r"""
        CREATE TABLE warehouses (
            tenant_id UUID NOT NULL, 
            warehouse_code VARCHAR(32) NOT NULL, 
            name VARCHAR(255) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            country_code VARCHAR(2) DEFAULT 'DZ' NOT NULL, 
            region_code VARCHAR(32), 
            city VARCHAR(120), 
            address VARCHAR(500), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_warehouses_code_format CHECK (warehouse_code = upper(warehouse_code) and warehouse_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'), 
            CONSTRAINT ck_warehouses_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_warehouses_country_code_format CHECK (country_code = upper(country_code) and length(country_code) = 2), 
            CONSTRAINT uq_warehouses_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_warehouses_tenant_id_code UNIQUE (tenant_id, warehouse_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_warehouses_tenant_id_status ON warehouses (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_warehouses_tenant_id ON warehouses (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_warehouses_tenant_id_region ON warehouses (tenant_id, region_code)
        """
    )
    op.execute(
        r"""
        CREATE TABLE delivery_number_counters (
            tenant_id UUID NOT NULL, 
            counter_year INTEGER NOT NULL, 
            next_value INTEGER DEFAULT '0' NOT NULL, 
            PRIMARY KEY (tenant_id, counter_year), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE vehicles (
            tenant_id UUID NOT NULL, 
            vehicle_code VARCHAR(32) NOT NULL, 
            registration_plate VARCHAR(32) NOT NULL, 
            vehicle_type VARCHAR(80) NOT NULL, 
            capacity_notes VARCHAR(255), 
            status VARCHAR(16) DEFAULT 'available' NOT NULL, 
            maintenance_state VARCHAR(16) DEFAULT 'current' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_vehicles_code_format CHECK (vehicle_code = upper(vehicle_code) and vehicle_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'), 
            CONSTRAINT ck_vehicles_status CHECK (status in ('available', 'on_mission', 'maintenance', 'unavailable')), 
            CONSTRAINT ck_vehicles_maintenance_state CHECK (maintenance_state in ('current', 'due', 'overdue')), 
            CONSTRAINT uq_vehicles_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_vehicles_tenant_code UNIQUE (tenant_id, vehicle_code), 
            CONSTRAINT uq_vehicles_tenant_plate UNIQUE (tenant_id, registration_plate), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_vehicles_tenant_status ON vehicles (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE application_events (
            tenant_id UUID NOT NULL, 
            event_type VARCHAR(120) NOT NULL, 
            aggregate_type VARCHAR(64) NOT NULL, 
            aggregate_id UUID, 
            occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            deduplication_key VARCHAR(180) NOT NULL, 
            metadata JSONB DEFAULT '{}' NOT NULL, 
            status VARCHAR(16) DEFAULT 'pending' NOT NULL, 
            processed_at TIMESTAMP WITH TIME ZONE, 
            attempts INTEGER DEFAULT '0' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_application_events_type CHECK (length(event_type) between 1 and 120), 
            CONSTRAINT ck_application_events_aggregate_type CHECK (length(aggregate_type) between 1 and 64), 
            CONSTRAINT ck_application_events_status CHECK (status in ('pending', 'processed')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_application_events_tenant_dedup UNIQUE (tenant_id, deduplication_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_application_events_tenant_status ON application_events (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_application_events_tenant_occurred ON application_events (tenant_id, occurred_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE order_number_counters (
            tenant_id UUID NOT NULL, 
            counter_year INTEGER NOT NULL, 
            next_value BIGINT DEFAULT '0' NOT NULL, 
            PRIMARY KEY (tenant_id, counter_year), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacies (
            tenant_id UUID NOT NULL, 
            legal_name VARCHAR(255) NOT NULL, 
            trade_name VARCHAR(255), 
            customer_code VARCHAR(32) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            country_code VARCHAR(2) DEFAULT 'DZ' NOT NULL, 
            region_code VARCHAR(32), 
            region_name VARCHAR(120), 
            locality VARCHAR(120), 
            postal_address VARCHAR(500), 
            latitude NUMERIC(9, 6), 
            longitude NUMERIC(9, 6), 
            business_phone VARCHAR(32), 
            business_email VARCHAR(320), 
            payment_term_days INTEGER, 
            grace_period_days INTEGER, 
            payment_terms_enabled BOOLEAN, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacies_customer_code_format CHECK (customer_code = upper(customer_code) and customer_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'), 
            CONSTRAINT ck_pharmacies_status CHECK (status in ('active', 'inactive', 'suspended')), 
            CONSTRAINT ck_pharmacies_country_code_format CHECK (country_code = upper(country_code) and length(country_code) = 2), 
            CONSTRAINT ck_pharmacies_coordinates_pair CHECK ((latitude is null and longitude is null) or (latitude is not null and longitude is not null)), 
            CONSTRAINT ck_pharmacies_latitude_range CHECK (latitude between -90 and 90), 
            CONSTRAINT ck_pharmacies_longitude_range CHECK (longitude between -180 and 180), 
            CONSTRAINT ck_pharmacies_payment_term_nonnegative CHECK (payment_term_days is null or payment_term_days >= 0), 
            CONSTRAINT ck_pharmacies_grace_period_nonnegative CHECK (grace_period_days is null or grace_period_days >= 0), 
            CONSTRAINT uq_pharmacies_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacies_tenant_id_customer_code UNIQUE (tenant_id, customer_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacies_tenant_id_locality ON pharmacies (tenant_id, locality)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacies_tenant_id_region ON pharmacies (tenant_id, region_code)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacies_tenant_id_status ON pharmacies (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacies_tenant_id ON pharmacies (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_sale_sequences (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            business_year INTEGER NOT NULL, 
            next_number INTEGER DEFAULT '1' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT uq_retail_sale_sequence_scope UNIQUE (tenant_id, pharmacy_id, business_year), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE portal_users (
            tenant_id UUID NOT NULL, 
            email VARCHAR(320) NOT NULL, 
            normalized_email VARCHAR(320) NOT NULL, 
            password_hash VARCHAR(512) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_portal_users_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_portal_users_email_lowercase CHECK (normalized_email = lower(normalized_email)), 
            CONSTRAINT uq_portal_users_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_users_tenant_status ON portal_users (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_portal_users_email ON portal_users (normalized_email)
        """
    )
    op.execute(
        r"""
        CREATE TABLE users (
            tenant_id UUID NOT NULL, 
            email VARCHAR(320) NOT NULL, 
            normalized_email VARCHAR(320) NOT NULL, 
            first_name VARCHAR(100) NOT NULL, 
            last_name VARCHAR(100) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_users_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_users_normalized_email_lowercase CHECK (normalized_email = lower(normalized_email)), 
            CONSTRAINT uq_users_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_users_tenant_id ON users (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_users_normalized_email ON users (normalized_email)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_users_tenant_id_status ON users (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE roles (
            tenant_id UUID NOT NULL, 
            name VARCHAR(100) NOT NULL, 
            key VARCHAR(80) NOT NULL, 
            description VARCHAR(500), 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_roles_key_format CHECK (key ~ '^[a-z0-9]+(_[a-z0-9]+)*$'), 
            CONSTRAINT ck_roles_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT uq_roles_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_roles_tenant_id_key UNIQUE (tenant_id, key), 
            CONSTRAINT uq_roles_tenant_id_name UNIQUE (tenant_id, name), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_roles_tenant_id ON roles (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_roles_tenant_id_status ON roles (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_cases (
            tenant_id UUID NOT NULL, 
            reference VARCHAR(64) NOT NULL, 
            status VARCHAR(20) DEFAULT 'draft' NOT NULL, 
            source_authority VARCHAR(255) NOT NULL, 
            official_reference VARCHAR(160) NOT NULL, 
            notice_received_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            effective_at TIMESTAMP WITH TIME ZONE, 
            target_action_deadline TIMESTAMP WITH TIME ZONE, 
            reason TEXT NOT NULL, 
            instructions TEXT NOT NULL, 
            created_by UUID NOT NULL, 
            reviewed_by UUID, 
            approved_by UUID, 
            activated_by UUID, 
            activated_at TIMESTAMP WITH TIME ZONE, 
            closed_at TIMESTAMP WITH TIME ZONE, 
            closure_notes TEXT, 
            financial_status VARCHAR(24) DEFAULT 'none' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_medicine_recall_cases_status CHECK (status in ('draft', 'under_review', 'active', 'closing', 'closed', 'cancelled')), 
            CONSTRAINT ck_medicine_recall_cases_financial_status CHECK (financial_status in ('none', 'pending_review', 'credit_note_pending', 'credit_note_issued', 'refund_external', 'resolved')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_medicine_recall_cases_reference UNIQUE (tenant_id, reference), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_cases_tenant_status ON medicine_recall_cases (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_cases_tenant_deadline ON medicine_recall_cases (tenant_id, target_action_deadline)
        """
    )
    op.execute(
        r"""
        CREATE TABLE document_number_counters (
            tenant_id UUID NOT NULL, 
            counter_year INTEGER NOT NULL, 
            document_type VARCHAR(16) NOT NULL, 
            next_value INTEGER DEFAULT '0' NOT NULL, 
            PRIMARY KEY (tenant_id, counter_year, document_type), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE user_credentials (
            user_id UUID NOT NULL, 
            password_hash VARCHAR(512) NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (user_id), 
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE auth_sessions (
            user_id UUID NOT NULL, 
            token_hash VARCHAR(64) NOT NULL, 
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            revoked_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_auth_sessions_user_id_revoked_at ON auth_sessions (user_id, revoked_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_auth_sessions_expires_at ON auth_sessions (expires_at)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_auth_sessions_token_hash ON auth_sessions (token_hash)
        """
    )
    op.execute(
        r"""
        CREATE TABLE products (
            tenant_id UUID NOT NULL, 
            manufacturer_id UUID, 
            product_code VARCHAR(64) NOT NULL, 
            commercial_name VARCHAR(255) NOT NULL, 
            generic_name VARCHAR(255), 
            category VARCHAR(32) NOT NULL, 
            strength VARCHAR(120), 
            dosage_form VARCHAR(32), 
            presentation VARCHAR(255), 
            country_of_manufacture VARCHAR(2), 
            barcode_gtin VARCHAR(14), 
            registration_reference VARCHAR(120), 
            storage_class VARCHAR(24) DEFAULT 'ambient' NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_products_status CHECK (status in ('active', 'inactive', 'discontinued')), 
            CONSTRAINT ck_products_category CHECK (category in ('medicine', 'medical_device', 'consumable', 'para_pharmaceutical')), 
            CONSTRAINT ck_products_dosage_form CHECK (dosage_form in ('tablet', 'capsule', 'syrup', 'solution', 'injection', 'cream', 'ointment', 'drops', 'inhalation', 'powder')), 
            CONSTRAINT ck_products_storage_class CHECK (storage_class in ('ambient', 'refrigerated', 'frozen', 'controlled')), 
            CONSTRAINT ck_products_country_of_manufacture_format CHECK (country_of_manufacture is null or (country_of_manufacture = upper(country_of_manufacture) and length(country_of_manufacture) = 2)), 
            CONSTRAINT ck_products_barcode_format CHECK (barcode_gtin is null or barcode_gtin ~ '^[0-9]{8,14}$'), 
            CONSTRAINT fk_products_tenant_manufacturer FOREIGN KEY(tenant_id, manufacturer_id) REFERENCES manufacturers (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_products_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_products_tenant_id_code UNIQUE (tenant_id, product_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_products_tenant_id_barcode ON products (tenant_id, barcode_gtin)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_products_tenant_id_status ON products (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_products_tenant_id ON products (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_products_tenant_id_manufacturer ON products (tenant_id, manufacturer_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_products_tenant_id_category ON products (tenant_id, category)
        """
    )
    op.execute(
        r"""
        CREATE TABLE customer_credit_holds (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            reason VARCHAR(32) NOT NULL, 
            notes VARCHAR(1000), 
            effective_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            expires_at TIMESTAMP WITH TIME ZONE, 
            placed_by UUID NOT NULL, 
            released_at TIMESTAMP WITH TIME ZONE, 
            released_by UUID, 
            release_reason VARCHAR(500), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, placed_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, released_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_customer_credit_hold_status CHECK (status in ('active', 'released')), 
            CONSTRAINT ck_customer_credit_hold_reason CHECK (reason in ('overdue_payment', 'manual_finance_review', 'credit_limit_review', 'commercial_review', 'other')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX uq_credit_holds_active ON customer_credit_holds (tenant_id, pharmacy_id) WHERE status = 'active'
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_credit_holds_tenant_pharmacy ON customer_credit_holds (tenant_id, pharmacy_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE customer_workspaces (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID, 
            workspace_type VARCHAR(32) NOT NULL, 
            display_name VARCHAR(255) NOT NULL, 
            legal_name VARCHAR(255), 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_customer_workspaces_type CHECK (workspace_type in ('pharmacy', 'medical_practice', 'clinic', 'hospital')), 
            CONSTRAINT ck_customer_workspaces_status CHECK (status in ('active', 'inactive', 'suspended')), 
            CONSTRAINT fk_customer_workspaces_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_customer_workspaces_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_customer_workspaces_pharmacy UNIQUE (tenant_id, pharmacy_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_customer_workspaces_tenant_type_status ON customer_workspaces (tenant_id, workspace_type, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE stock_locations (
            tenant_id UUID NOT NULL, 
            warehouse_id UUID NOT NULL, 
            location_code VARCHAR(32) NOT NULL, 
            name VARCHAR(255) NOT NULL, 
            location_type VARCHAR(24) DEFAULT 'storage' NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_stock_locations_status CHECK (status in ('active', 'inactive')), 
            CONSTRAINT ck_stock_locations_type CHECK (location_type in ('storage', 'cold_room', 'quarantine', 'returns', 'staging')), 
            CONSTRAINT fk_stock_locations_tenant_warehouse FOREIGN KEY(tenant_id, warehouse_id) REFERENCES warehouses (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_stock_locations_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_stock_locations_warehouse_code UNIQUE (tenant_id, warehouse_id, location_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_stock_locations_tenant_status ON stock_locations (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_stock_locations_tenant_warehouse ON stock_locations (tenant_id, warehouse_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_stock_locations_tenant_id ON stock_locations (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_inventory_settings (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            expiry_warning_days INTEGER DEFAULT '30' NOT NULL, 
            market_visibility VARCHAR(32) DEFAULT 'private' NOT NULL, 
            slow_moving_days INTEGER DEFAULT '30' NOT NULL, 
            dead_stock_days INTEGER DEFAULT '90' NOT NULL, 
            replenishment_days INTEGER DEFAULT '14' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_settings_expiry_days CHECK (expiry_warning_days between 1 and 365), 
            CONSTRAINT fk_pharmacy_settings_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_pharmacy_inventory_settings_scope UNIQUE (tenant_id, pharmacy_id), 
            CONSTRAINT ck_pharmacy_settings_market_visibility CHECK (market_visibility in ('private', 'market_availability_only')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_stock_counts (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            status VARCHAR(16) DEFAULT 'draft' NOT NULL, 
            count_type VARCHAR(12) DEFAULT 'cycle' NOT NULL, 
            created_by UUID NOT NULL, 
            started_at TIMESTAMP WITH TIME ZONE, 
            completed_at TIMESTAMP WITH TIME ZONE, 
            notes VARCHAR(500), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_stock_counts_status CHECK (status in ('draft', 'in_progress', 'review', 'completed', 'cancelled')), 
            CONSTRAINT ck_pharmacy_stock_counts_type CHECK (count_type in ('full', 'cycle')), 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_pharmacy_stock_counts_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_stock_counts_scope_status ON pharmacy_stock_counts (tenant_id, pharmacy_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_sales (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            sale_number VARCHAR(40) NOT NULL, 
            source VARCHAR(24) DEFAULT 'walk_in' NOT NULL, 
            status VARCHAR(16) DEFAULT 'draft' NOT NULL, 
            subtotal NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            discount_total NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            total NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            payment_status VARCHAR(16) DEFAULT 'unpaid' NOT NULL, 
            idempotency_key VARCHAR(180) NOT NULL, 
            created_by_portal_user_id UUID NOT NULL, 
            completed_at TIMESTAMP WITH TIME ZONE, 
            voided_at TIMESTAMP WITH TIME ZONE, 
            void_reason VARCHAR(500), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_sales_status CHECK (status in ('draft', 'completed', 'voided')), 
            CONSTRAINT ck_retail_sales_source CHECK (source in ('walk_in')), 
            CONSTRAINT ck_retail_sales_amounts CHECK (subtotal >= 0 and discount_total >= 0 and total >= 0), 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_sales_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_retail_sales_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            CONSTRAINT uq_retail_sales_number UNIQUE (tenant_id, pharmacy_id, sale_number), 
            CONSTRAINT uq_retail_sales_idempotency UNIQUE (tenant_id, pharmacy_id, idempotency_key), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_retail_sales_scope_created ON pharmacy_retail_sales (tenant_id, pharmacy_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_closings (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            business_date DATE NOT NULL, 
            sales_count INTEGER DEFAULT '0' NOT NULL, 
            gross_sales NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            discounts NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            voids NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            cash_expected NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            card_recorded NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            actual_cash NUMERIC(18, 2), 
            variance NUMERIC(18, 2), 
            closed_by_portal_user_id UUID NOT NULL, 
            closed_at TIMESTAMP WITH TIME ZONE DEFAULT 'now()' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_closings_amounts CHECK (gross_sales >= 0 and discounts >= 0 and voids >= 0 and cash_expected >= 0 and card_recorded >= 0), 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_closing_period UNIQUE (tenant_id, pharmacy_id, business_date), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_memberships (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            portal_user_id UUID NOT NULL, 
            role VARCHAR(24) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            activated_at TIMESTAMP WITH TIME ZONE, 
            disabled_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_memberships_role CHECK (role in ('pharmacy_admin', 'cashier', 'buyer', 'viewer')), 
            CONSTRAINT ck_pharmacy_memberships_status CHECK (status in ('active', 'disabled')), 
            CONSTRAINT fk_pharmacy_memberships_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_pharmacy_memberships_tenant_portal_user FOREIGN KEY(tenant_id, portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_pharmacy_memberships_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacy_memberships_user UNIQUE (tenant_id, portal_user_id), 
            CONSTRAINT uq_pharmacy_memberships_pharmacy_user UNIQUE (tenant_id, pharmacy_id, portal_user_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_memberships_tenant_pharmacy_status ON pharmacy_memberships (tenant_id, pharmacy_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE portal_invitations (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            email VARCHAR(320) NOT NULL, 
            normalized_email VARCHAR(320) NOT NULL, 
            role VARCHAR(24) NOT NULL, 
            token_hash VARCHAR(64) NOT NULL, 
            created_by UUID NOT NULL, 
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            accepted_at TIMESTAMP WITH TIME ZONE, 
            revoked_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_portal_invitations_email CHECK (length(email) between 3 and 320), 
            CONSTRAINT ck_portal_invitations_role CHECK (role in ('pharmacy_admin', 'cashier', 'buyer', 'viewer')), 
            CONSTRAINT fk_portal_invitations_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_portal_invitations_tenant_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_portal_invitations_token_hash UNIQUE (token_hash)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_invitations_email ON portal_invitations (normalized_email, expires_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_invitations_tenant_pharmacy ON portal_invitations (tenant_id, pharmacy_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE portal_sessions (
            tenant_id UUID NOT NULL, 
            portal_user_id UUID NOT NULL, 
            token_hash VARCHAR(64) NOT NULL, 
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            revoked_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_portal_sessions_tenant_user FOREIGN KEY(tenant_id, portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_sessions_user_revoked ON portal_sessions (portal_user_id, revoked_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_sessions_expires_at ON portal_sessions (expires_at)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX ix_portal_sessions_token_hash ON portal_sessions (token_hash)
        """
    )
    op.execute(
        r"""
        CREATE TABLE portal_password_reset_tokens (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            portal_user_id UUID NOT NULL, 
            token_hash VARCHAR(64) NOT NULL, 
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            created_by UUID, 
            used_at TIMESTAMP WITH TIME ZONE, 
            revoked_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_portal_password_reset_tenant_user FOREIGN KEY(tenant_id, portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_portal_password_reset_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_portal_password_reset_tenant_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_portal_password_reset_token_hash UNIQUE (token_hash)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_password_reset_user_expiry ON portal_password_reset_tokens (tenant_id, portal_user_id, expires_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_password_reset_pharmacy_created ON portal_password_reset_tokens (tenant_id, pharmacy_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE purchase_orders (
            tenant_id UUID NOT NULL, 
            po_number VARCHAR(32) NOT NULL, 
            supplier_id UUID NOT NULL, 
            status VARCHAR(24) DEFAULT 'draft' NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            subtotal NUMERIC(18, 2) NOT NULL, 
            expected_delivery_date DATE, 
            supplier_reference VARCHAR(120), 
            internal_note VARCHAR(1000), 
            created_by UUID NOT NULL, 
            approved_by UUID, 
            submitted_at TIMESTAMP WITH TIME ZONE, 
            approved_at TIMESTAMP WITH TIME ZONE, 
            cancelled_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_purchase_orders_status CHECK (status in ('draft', 'submitted', 'approved', 'partially_received', 'received', 'cancelled')), 
            CONSTRAINT ck_purchase_orders_currency_code_format CHECK (currency_code = upper(currency_code) and length(currency_code) = 3), 
            CONSTRAINT ck_purchase_orders_subtotal_nonnegative CHECK (subtotal >= 0), 
            CONSTRAINT fk_purchase_orders_tenant_supplier FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_purchase_orders_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_purchase_orders_tenant_number UNIQUE (tenant_id, po_number), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_orders_tenant_supplier ON purchase_orders (tenant_id, supplier_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_orders_tenant_status ON purchase_orders (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_orders_tenant_created ON purchase_orders (tenant_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE user_roles (
            tenant_id UUID NOT NULL, 
            user_id UUID NOT NULL, 
            role_id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (tenant_id, user_id, role_id), 
            CONSTRAINT fk_user_roles_tenant_user FOREIGN KEY(tenant_id, user_id) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_user_roles_tenant_role FOREIGN KEY(tenant_id, role_id) REFERENCES roles (tenant_id, id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_user_roles_user_id ON user_roles (user_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_user_roles_tenant_id ON user_roles (tenant_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_user_roles_role_id ON user_roles (role_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE role_permissions (
            role_id UUID NOT NULL, 
            permission_id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (role_id, permission_id), 
            FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT, 
            FOREIGN KEY(permission_id) REFERENCES permissions (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_role_permissions_role_id ON role_permissions (role_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_role_permissions_permission_id ON role_permissions (permission_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_timeline (
            tenant_id UUID NOT NULL, 
            recall_case_id UUID NOT NULL, 
            event_type VARCHAR(64) NOT NULL, 
            actor_user_id UUID, 
            details JSONB DEFAULT '{}' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recall_case_id) REFERENCES medicine_recall_cases (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_timeline_tenant_case ON medicine_recall_timeline (tenant_id, recall_case_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE product_suppliers (
            tenant_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            supplier_id UUID NOT NULL, 
            supplier_product_code VARCHAR(100), 
            is_preferred BOOLEAN DEFAULT 'false' NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (tenant_id, product_id, supplier_id), 
            CONSTRAINT fk_product_suppliers_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_product_suppliers_tenant_supplier FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_product_suppliers_tenant_supplier ON product_suppliers (tenant_id, supplier_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_product_suppliers_tenant_product ON product_suppliers (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE workspace_memberships (
            tenant_id UUID NOT NULL, 
            workspace_id UUID NOT NULL, 
            portal_user_id UUID NOT NULL, 
            role VARCHAR(64) NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_workspace_memberships_status CHECK (status in ('active', 'invited', 'disabled')), 
            CONSTRAINT fk_workspace_memberships_workspace FOREIGN KEY(tenant_id, workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_workspace_memberships_portal_user FOREIGN KEY(tenant_id, portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_workspace_memberships_member UNIQUE (tenant_id, workspace_id, portal_user_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_workspace_memberships_tenant_workspace_status ON workspace_memberships (tenant_id, workspace_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE workspace_entitlements (
            tenant_id UUID NOT NULL, 
            workspace_id UUID NOT NULL, 
            feature_code VARCHAR(120) NOT NULL, 
            state VARCHAR(16) DEFAULT 'locked' NOT NULL, 
            source VARCHAR(16) DEFAULT 'manual' NOT NULL, 
            granted_by UUID, 
            granted_at TIMESTAMP WITH TIME ZONE, 
            revoked_at TIMESTAMP WITH TIME ZONE, 
            reason VARCHAR(255), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_workspace_entitlements_state CHECK (state in ('locked', 'unlocked')), 
            CONSTRAINT ck_workspace_entitlements_source CHECK (source in ('manual', 'automatic')), 
            CONSTRAINT fk_workspace_entitlements_workspace FOREIGN KEY(tenant_id, workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_workspace_entitlements_feature UNIQUE (tenant_id, workspace_id, feature_code), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_workspace_entitlements_tenant_state ON workspace_entitlements (tenant_id, state)
        """
    )
    op.execute(
        r"""
        CREATE TABLE batches (
            tenant_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_number VARCHAR(120) NOT NULL, 
            manufacture_date DATE, 
            expiry_date DATE NOT NULL, 
            supplier_id UUID, 
            received_date DATE, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            quality_status VARCHAR(20) DEFAULT 'quarantined' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_batches_status CHECK (status in ('active', 'blocked')), 
            CONSTRAINT ck_batches_quality_status CHECK (quality_status in ('quarantined', 'under_review', 'released', 'rejected')), 
            CONSTRAINT ck_batches_manufacture_before_expiry CHECK (manufacture_date is null or manufacture_date <= expiry_date), 
            CONSTRAINT fk_batches_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_batches_tenant_supplier FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_batches_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_batches_tenant_product_id UNIQUE (tenant_id, product_id, id), 
            CONSTRAINT uq_batches_tenant_product_number UNIQUE (tenant_id, product_id, batch_number), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_batches_tenant_product ON batches (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_batches_tenant_expiry ON batches (tenant_id, expiry_date)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_batches_tenant_status ON batches (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE notifications (
            tenant_id UUID NOT NULL, 
            user_id UUID, 
            notification_type VARCHAR(120) NOT NULL, 
            title VARCHAR(160) NOT NULL, 
            message VARCHAR(500) NOT NULL, 
            severity VARCHAR(16) DEFAULT 'info' NOT NULL, 
            audience VARCHAR(16) DEFAULT 'internal' NOT NULL, 
            required_permission VARCHAR(120) NOT NULL, 
            portal_user_id UUID, 
            pharmacy_id UUID, 
            institution_workspace_id UUID, 
            entity_type VARCHAR(64), 
            entity_id UUID, 
            deduplication_key VARCHAR(180) NOT NULL, 
            read_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_notifications_type CHECK (length(notification_type) between 1 and 120), 
            CONSTRAINT ck_notifications_title CHECK (length(title) between 1 and 160), 
            CONSTRAINT ck_notifications_message CHECK (length(message) between 1 and 500), 
            CONSTRAINT ck_notifications_severity CHECK (severity in ('info', 'success', 'warning', 'critical')), 
            CONSTRAINT ck_notifications_audience CHECK (audience in ('internal', 'portal')), 
            CONSTRAINT ck_notifications_audience_scope CHECK (audience = 'internal' or (audience = 'portal' and portal_user_id is not null and ((pharmacy_id is not null and institution_workspace_id is null) or (pharmacy_id is null and institution_workspace_id is not null)))), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, user_id) REFERENCES users (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_notifications_tenant_portal_user FOREIGN KEY(tenant_id, portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_notifications_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_notifications_tenant_institution_workspace FOREIGN KEY(tenant_id, institution_workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_notifications_tenant_dedup UNIQUE (tenant_id, deduplication_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_notifications_tenant_user_created ON notifications (tenant_id, user_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_notifications_tenant_created ON notifications (tenant_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_notifications_portal_scope ON notifications (tenant_id, institution_workspace_id, pharmacy_id, portal_user_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_notifications_tenant_read ON notifications (tenant_id, read_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE product_prices (
            tenant_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            unit_price NUMERIC(18, 2) NOT NULL, 
            effective_from DATE NOT NULL, 
            effective_to DATE, 
            active BOOLEAN DEFAULT 'true' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_product_prices_currency_code_format CHECK (currency_code = upper(currency_code) and length(currency_code) = 3), 
            CONSTRAINT ck_product_prices_unit_price_nonnegative CHECK (unit_price >= 0), 
            CONSTRAINT ck_product_prices_effective_dates CHECK (effective_to is null or effective_to >= effective_from), 
            CONSTRAINT fk_product_prices_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_product_prices_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_product_prices_tenant_product_effective ON product_prices (tenant_id, product_id, effective_from)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_product_prices_tenant_product ON product_prices (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_product_prices_tenant_active ON product_prices (tenant_id, active)
        """
    )
    op.execute(
        r"""
        CREATE TABLE sales_orders (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID, 
            customer_workspace_id UUID, 
            order_number VARCHAR(32) NOT NULL, 
            status VARCHAR(16) DEFAULT 'draft' NOT NULL, 
            allocation_status VARCHAR(16) DEFAULT 'unallocated' NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            subtotal NUMERIC(18, 2) NOT NULL, 
            grand_total NUMERIC(18, 2) NOT NULL, 
            customer_reference VARCHAR(120), 
            notes VARCHAR(1000), 
            created_by UUID NOT NULL, 
            submitted_at TIMESTAMP WITH TIME ZONE, 
            confirmed_at TIMESTAMP WITH TIME ZONE, 
            cancelled_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_sales_orders_order_number_format CHECK (order_number ~ '^ORD-[0-9]{4}-[0-9]{6,}$'), 
            CONSTRAINT ck_sales_orders_status CHECK (status in ('draft', 'submitted', 'confirmed', 'preparing', 'partially_fulfilled', 'ready', 'dispatched', 'delivered', 'cancelled')), 
            CONSTRAINT ck_sales_orders_allocation_status CHECK (allocation_status in ('unallocated', 'allocated')), 
            CONSTRAINT ck_sales_orders_currency_code_format CHECK (currency_code = upper(currency_code) and length(currency_code) = 3), 
            CONSTRAINT ck_sales_orders_totals_nonnegative CHECK (subtotal >= 0 and grand_total >= 0), 
            CONSTRAINT fk_sales_orders_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_sales_orders_tenant_workspace FOREIGN KEY(tenant_id, customer_workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_sales_orders_single_customer_owner CHECK ((pharmacy_id is not null and customer_workspace_id is null) or (pharmacy_id is null and customer_workspace_id is not null)), 
            CONSTRAINT uq_sales_orders_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_sales_orders_tenant_order_number UNIQUE (tenant_id, order_number), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_sales_orders_tenant_pharmacy ON sales_orders (tenant_id, pharmacy_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_sales_orders_tenant_status ON sales_orders (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_sales_orders_tenant_created ON sales_orders (tenant_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_products (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            catalog_product_id UUID, 
            name VARCHAR(255) NOT NULL, 
            barcode_gtin VARCHAR(14), 
            manufacturer VARCHAR(255), 
            dosage_form VARCHAR(80), 
            pack_size VARCHAR(120), 
            stock_unit VARCHAR(32) DEFAULT 'unit' NOT NULL, 
            active BOOLEAN DEFAULT 'true' NOT NULL, 
            retail_price NUMERIC(18, 2), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_pharmacy_products_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_pharmacy_products_catalog FOREIGN KEY(tenant_id, catalog_product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_pharmacy_products_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacy_products_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            CONSTRAINT uq_pharmacy_products_catalog_link UNIQUE (tenant_id, pharmacy_id, catalog_product_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_products_scope_name ON pharmacy_products (tenant_id, pharmacy_id, name)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_products_scope_barcode ON pharmacy_products (tenant_id, pharmacy_id, barcode_gtin)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_sale_payments (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            sale_id UUID NOT NULL, 
            method VARCHAR(12) NOT NULL, 
            amount NUMERIC(18, 2) NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_sale_payments_method CHECK (method in ('cash', 'card', 'other')), 
            CONSTRAINT ck_retail_sale_payments_amount CHECK (amount > 0), 
            FOREIGN KEY(tenant_id, pharmacy_id, sale_id) REFERENCES pharmacy_retail_sales (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_sale_one_payment UNIQUE (tenant_id, pharmacy_id, sale_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_returns (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            sale_id UUID NOT NULL, 
            status VARCHAR(24) DEFAULT 'requested' NOT NULL, 
            reason VARCHAR(500) NOT NULL, 
            idempotency_key VARCHAR(180) NOT NULL, 
            refund_method VARCHAR(20), 
            refund_status VARCHAR(20) DEFAULT 'not_recorded' NOT NULL, 
            created_by_portal_user_id UUID NOT NULL, 
            approved_by_portal_user_id UUID, 
            approved_at TIMESTAMP WITH TIME ZONE, 
            completed_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_returns_status CHECK (status in ('requested', 'quarantined', 'restock_approved', 'rejected', 'disposal_required')), 
            CONSTRAINT ck_retail_returns_refund_method CHECK (refund_method is null or refund_method in ('cash', 'card_external', 'other')), 
            FOREIGN KEY(tenant_id, pharmacy_id, sale_id) REFERENCES pharmacy_retail_sales (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_returns_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            CONSTRAINT uq_retail_returns_idempotency UNIQUE (tenant_id, pharmacy_id, idempotency_key), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_retail_returns_scope_created ON pharmacy_retail_returns (tenant_id, pharmacy_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE purchase_order_lines (
            tenant_id UUID NOT NULL, 
            purchase_order_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            supplier_id UUID NOT NULL, 
            product_code_snapshot VARCHAR(64) NOT NULL, 
            product_name_snapshot VARCHAR(255) NOT NULL, 
            ordered_quantity INTEGER NOT NULL, 
            unit_cost NUMERIC(18, 2) NOT NULL, 
            line_subtotal NUMERIC(18, 2) NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_purchase_order_lines_quantity_positive CHECK (ordered_quantity > 0), 
            CONSTRAINT ck_purchase_order_lines_costs_nonnegative CHECK (unit_cost >= 0 and line_subtotal >= 0), 
            CONSTRAINT ck_purchase_order_lines_total_matches_quantity CHECK (line_subtotal = ordered_quantity * unit_cost), 
            CONSTRAINT fk_purchase_order_lines_tenant_order FOREIGN KEY(tenant_id, purchase_order_id) REFERENCES purchase_orders (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_purchase_order_lines_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_purchase_order_lines_tenant_supplier FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_purchase_order_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_purchase_order_lines_order_product UNIQUE (tenant_id, purchase_order_id, product_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_order_lines_tenant_product ON purchase_order_lines (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_order_lines_tenant_order ON purchase_order_lines (tenant_id, purchase_order_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE purchase_receipts (
            tenant_id UUID NOT NULL, 
            receipt_number VARCHAR(32) NOT NULL, 
            purchase_order_id UUID NOT NULL, 
            supplier_id UUID NOT NULL, 
            warehouse_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            received_date DATE NOT NULL, 
            supplier_document_reference VARCHAR(120), 
            idempotency_key VARCHAR(128) NOT NULL, 
            received_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_purchase_receipts_tenant_order FOREIGN KEY(tenant_id, purchase_order_id) REFERENCES purchase_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_purchase_receipts_tenant_supplier FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_purchase_receipts_tenant_warehouse FOREIGN KEY(tenant_id, warehouse_id) REFERENCES warehouses (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_purchase_receipts_tenant_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_purchase_receipts_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_purchase_receipts_tenant_number UNIQUE (tenant_id, receipt_number), 
            CONSTRAINT uq_purchase_receipts_idempotency UNIQUE (tenant_id, idempotency_key), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_receipts_tenant_received ON purchase_receipts (tenant_id, received_date)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_receipts_tenant_order ON purchase_receipts (tenant_id, purchase_order_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE payments (
            tenant_id UUID NOT NULL, 
            payment_number VARCHAR(32) NOT NULL, 
            pharmacy_id UUID, 
            customer_workspace_id UUID, 
            amount NUMERIC(18, 2) NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            payment_method VARCHAR(20) NOT NULL, 
            payment_date DATE NOT NULL, 
            external_reference VARCHAR(120), 
            note VARCHAR(1000), 
            received_by UUID NOT NULL, 
            status VARCHAR(16) DEFAULT 'recorded' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_payments_method CHECK (payment_method in ('cash', 'bank_transfer', 'cheque', 'other')), 
            CONSTRAINT ck_payments_status CHECK (status in ('recorded', 'void')), 
            CONSTRAINT ck_payments_currency_code_format CHECK (currency_code = upper(currency_code) and length(currency_code) = 3), 
            CONSTRAINT ck_payments_amount_positive CHECK (amount > 0), 
            CONSTRAINT fk_payments_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_payments_tenant_workspace FOREIGN KEY(tenant_id, customer_workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_payments_single_customer_owner CHECK ((pharmacy_id is not null and customer_workspace_id is null) or (pharmacy_id is null and customer_workspace_id is not null)), 
            CONSTRAINT uq_payments_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_payments_tenant_number UNIQUE (tenant_id, payment_number), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_payments_tenant_date ON payments (tenant_id, payment_date)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_payments_tenant_pharmacy ON payments (tenant_id, pharmacy_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE credit_order_overrides (
            tenant_id UUID NOT NULL, 
            order_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            actor_user_id UUID NOT NULL, 
            reason VARCHAR(500) NOT NULL, 
            idempotency_key VARCHAR(128) NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, actor_user_id) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_credit_order_override_order UNIQUE (tenant_id, order_id), 
            CONSTRAINT uq_credit_order_override_idempotency UNIQUE (tenant_id, idempotency_key), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE fulfillments (
            tenant_id UUID NOT NULL, 
            order_id UUID NOT NULL, 
            warehouse_id UUID NOT NULL, 
            status VARCHAR(16) DEFAULT 'pending' NOT NULL, 
            created_by UUID NOT NULL, 
            prepared_by UUID, 
            prepared_at TIMESTAMP WITH TIME ZONE, 
            dispatched_at TIMESTAMP WITH TIME ZONE, 
            delivered_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_fulfillments_status CHECK (status in ('pending', 'prepared', 'dispatched', 'delivered', 'cancelled')), 
            CONSTRAINT fk_fulfillments_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_fulfillments_tenant_warehouse FOREIGN KEY(tenant_id, warehouse_id) REFERENCES warehouses (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_fulfillments_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_fulfillments_tenant_created ON fulfillments (tenant_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_fulfillments_tenant_status ON fulfillments (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE inventory_balances (
            tenant_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity INTEGER DEFAULT '0' NOT NULL, 
            available_quantity INTEGER DEFAULT '0' NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (tenant_id, location_id, product_id, batch_id), 
            CONSTRAINT ck_inventory_balances_quantity_nonnegative CHECK (quantity >= 0), 
            CONSTRAINT ck_inventory_balances_available_quantity_valid CHECK (available_quantity >= 0 and available_quantity <= quantity), 
            CONSTRAINT fk_inventory_balances_tenant_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_inventory_balances_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_inventory_balances_tenant_product_batch FOREIGN KEY(tenant_id, product_id, batch_id) REFERENCES batches (tenant_id, product_id, id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_inventory_balances_tenant_location_product ON inventory_balances (tenant_id, location_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_inventory_balances_tenant_batch ON inventory_balances (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_inventory_balances_tenant_product ON inventory_balances (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE stock_movements (
            tenant_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            source_location_id UUID, 
            destination_location_id UUID, 
            quantity INTEGER NOT NULL, 
            movement_type VARCHAR(24) NOT NULL, 
            movement_group_id UUID, 
            reference VARCHAR(120), 
            reason VARCHAR(255), 
            actor_user_id UUID NOT NULL, 
            occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_stock_movements_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT ck_stock_movements_type CHECK (movement_type in ('receipt', 'adjustment_in', 'adjustment_out', 'transfer_in', 'transfer_out', 'order_fulfillment', 'return_receipt', 'return_restock_out', 'return_restock_in', 'supplier_quality_return')), 
            CONSTRAINT ck_stock_movements_location_direction CHECK (((movement_type in ('receipt', 'adjustment_in', 'transfer_in', 'return_receipt', 'return_restock_in') and source_location_id is null and destination_location_id is not null) or (movement_type in ('adjustment_out', 'transfer_out', 'order_fulfillment', 'return_restock_out', 'supplier_quality_return') and source_location_id is not null and destination_location_id is null))), 
            CONSTRAINT ck_stock_movements_distinct_locations CHECK (source_location_id is null or destination_location_id is null or source_location_id <> destination_location_id), 
            CONSTRAINT fk_stock_movements_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_stock_movements_tenant_product_batch FOREIGN KEY(tenant_id, product_id, batch_id) REFERENCES batches (tenant_id, product_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_stock_movements_tenant_source_location FOREIGN KEY(tenant_id, source_location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_stock_movements_tenant_destination_location FOREIGN KEY(tenant_id, destination_location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_stock_movements_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_stock_movements_tenant_reference ON stock_movements (tenant_id, reference)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_stock_movements_tenant_occurred ON stock_movements (tenant_id, occurred_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_stock_movements_tenant_product_batch ON stock_movements (tenant_id, product_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE sales_order_lines (
            tenant_id UUID NOT NULL, 
            order_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            requested_quantity INTEGER NOT NULL, 
            unit_price NUMERIC(18, 2) NOT NULL, 
            line_subtotal NUMERIC(18, 2) NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_sales_order_lines_quantity_positive CHECK (requested_quantity > 0), 
            CONSTRAINT ck_sales_order_lines_unit_price_nonnegative CHECK (unit_price >= 0), 
            CONSTRAINT ck_sales_order_lines_subtotal_nonnegative CHECK (line_subtotal >= 0), 
            CONSTRAINT fk_sales_order_lines_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_sales_order_lines_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_sales_order_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_sales_order_lines_tenant_order_id UNIQUE (tenant_id, order_id, id), 
            CONSTRAINT uq_sales_order_lines_order_product UNIQUE (tenant_id, order_id, product_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_sales_order_lines_tenant_product ON sales_order_lines (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_sales_order_lines_tenant_order ON sales_order_lines (tenant_id, order_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_inventory_batches (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            lot_number VARCHAR(120) NOT NULL, 
            batch_key VARCHAR(180) NOT NULL, 
            manufacture_date DATE, 
            expiry_date DATE NOT NULL, 
            received_date DATE NOT NULL, 
            source_reference VARCHAR(180), 
            unit_cost NUMERIC(18, 4), 
            disposed_at TIMESTAMP WITH TIME ZONE, 
            disposed_quantity INTEGER DEFAULT '0' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_pharmacy_batches_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_pharmacy_batches_product FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_pharmacy_batches_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacy_batches_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            CONSTRAINT uq_pharmacy_batches_product_scope_id UNIQUE (tenant_id, pharmacy_id, pharmacy_product_id, id), 
            CONSTRAINT uq_pharmacy_batches_key UNIQUE (tenant_id, pharmacy_id, pharmacy_product_id, batch_key), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_batches_scope_expiry ON pharmacy_inventory_batches (tenant_id, pharmacy_id, expiry_date)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_reorder_policies (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            reorder_point INTEGER DEFAULT '0' NOT NULL, 
            target_stock INTEGER DEFAULT '0' NOT NULL, 
            enabled BOOLEAN DEFAULT 'true' NOT NULL, 
            created_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_reorder_policy_values CHECK (reorder_point >= 0 and target_stock >= reorder_point), 
            CONSTRAINT fk_pharmacy_reorder_policy_product FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_pharmacy_reorder_policy_product UNIQUE (tenant_id, pharmacy_id, pharmacy_product_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_inventory_conditions (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            condition_type VARCHAR(24) NOT NULL, 
            active BOOLEAN DEFAULT 'false' NOT NULL, 
            cycle INTEGER DEFAULT '0' NOT NULL, 
            triggered_at TIMESTAMP WITH TIME ZONE, 
            resolved_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_conditions_type CHECK (condition_type in ('low_stock', 'out_of_stock')), 
            CONSTRAINT fk_pharmacy_conditions_product FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_pharmacy_condition_product UNIQUE (tenant_id, pharmacy_id, pharmacy_product_id, condition_type), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_sale_lines (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            sale_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            product_name_snapshot VARCHAR(255) NOT NULL, 
            barcode_snapshot VARCHAR(14), 
            quantity INTEGER NOT NULL, 
            unit_price NUMERIC(18, 2) NOT NULL, 
            discount NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            line_total NUMERIC(18, 2) NOT NULL, 
            cost_total_snapshot NUMERIC(18, 4), 
            cost_complete BOOLEAN DEFAULT 'false' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_sale_lines_amounts CHECK (quantity > 0 and unit_price >= 0 and discount >= 0 and line_total >= 0), 
            FOREIGN KEY(tenant_id, pharmacy_id, sale_id) REFERENCES pharmacy_retail_sales (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_sale_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_retail_sale_lines_scope_id UNIQUE (tenant_id, pharmacy_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_retail_sale_lines_sale ON pharmacy_retail_sale_lines (tenant_id, pharmacy_id, sale_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE portal_order_idempotency (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            portal_user_id UUID NOT NULL, 
            idempotency_key VARCHAR(120) NOT NULL, 
            order_id UUID NOT NULL, 
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_portal_idempotency_tenant_user FOREIGN KEY(tenant_id, portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_portal_idempotency_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_portal_idempotency_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_portal_order_idempotency_scope_key UNIQUE (tenant_id, pharmacy_id, portal_user_id, idempotency_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_portal_order_idempotency_expiry ON portal_order_idempotency (expires_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE purchase_receipt_lines (
            tenant_id UUID NOT NULL, 
            receipt_id UUID NOT NULL, 
            purchase_order_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_purchase_receipt_lines_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT fk_purchase_receipt_lines_tenant_receipt FOREIGN KEY(tenant_id, receipt_id) REFERENCES purchase_receipts (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_purchase_receipt_lines_tenant_order_line FOREIGN KEY(tenant_id, purchase_order_line_id) REFERENCES purchase_order_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_purchase_receipt_lines_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_purchase_receipt_lines_tenant_batch FOREIGN KEY(tenant_id, product_id, batch_id) REFERENCES batches (tenant_id, product_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_purchase_receipt_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_purchase_receipt_lines_receipt_order_line UNIQUE (tenant_id, receipt_id, purchase_order_line_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_receipt_lines_tenant_receipt ON purchase_receipt_lines (tenant_id, receipt_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_purchase_receipt_lines_tenant_order_line ON purchase_receipt_lines (tenant_id, purchase_order_line_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE quality_inspections (
            tenant_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            test_type VARCHAR(80) NOT NULL, 
            status VARCHAR(16) DEFAULT 'pending' NOT NULL, 
            laboratory_reference VARCHAR(120), 
            test_date DATE NOT NULL, 
            result_summary VARCHAR(1000), 
            created_by UUID NOT NULL, 
            reviewed_by UUID, 
            reviewed_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_quality_inspections_status CHECK (status in ('pending', 'passed', 'failed')), 
            CONSTRAINT fk_quality_inspections_tenant_batch FOREIGN KEY(tenant_id, batch_id) REFERENCES batches (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_quality_inspections_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_quality_inspections_tenant_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_quality_inspections_tenant_reviewer FOREIGN KEY(tenant_id, reviewed_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_quality_inspections_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_quality_inspections_tenant_status ON quality_inspections (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_quality_inspections_tenant_batch ON quality_inspections (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_batches (
            tenant_id UUID NOT NULL, 
            recall_case_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            lot_number_snapshot VARCHAR(120) NOT NULL, 
            expiry_snapshot DATE NOT NULL, 
            quantity_on_hand_at_activation INTEGER, 
            status VARCHAR(16) DEFAULT 'scoped' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_medicine_recall_batches_status CHECK (status in ('scoped', 'blocked')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recall_case_id) REFERENCES medicine_recall_cases (id) ON DELETE CASCADE, 
            FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT, 
            FOREIGN KEY(batch_id) REFERENCES batches (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_medicine_recall_batches_case_batch UNIQUE (tenant_id, recall_case_id, batch_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_batches_tenant_batch ON medicine_recall_batches (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_batches_tenant_product ON medicine_recall_batches (tenant_id, product_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_recipients (
            tenant_id UUID NOT NULL, 
            recall_case_id UUID NOT NULL, 
            pharmacy_id UUID, 
            workspace_id UUID, 
            order_id UUID NOT NULL, 
            delivery_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity_delivered INTEGER NOT NULL, 
            reported_remaining INTEGER, 
            quantity_returned INTEGER DEFAULT '0' NOT NULL, 
            contact_status VARCHAR(28) DEFAULT 'pending_contact' NOT NULL, 
            acknowledgement_status VARCHAR(28) DEFAULT 'pending' NOT NULL, 
            first_notified_at TIMESTAMP WITH TIME ZONE, 
            acknowledged_at TIMESTAMP WITH TIME ZONE, 
            contact_notes TEXT, 
            assigned_to UUID, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_medicine_recall_recipients_contact_status CHECK (contact_status in ('pending_contact', 'contacted', 'acknowledged', 'return_in_progress', 'reconciled', 'no_stock_remaining', 'unreachable')), 
            CONSTRAINT ck_medicine_recall_recipients_ack_status CHECK (acknowledgement_status in ('pending', 'acknowledged', 'stop_sale_acknowledged')), 
            CONSTRAINT ck_medicine_recall_recipients_quantities CHECK (quantity_delivered >= 0 and (reported_remaining is null or reported_remaining >= 0)), 
            CONSTRAINT ck_medicine_recall_recipients_returned CHECK (quantity_returned >= 0), 
            CONSTRAINT ck_medicine_recall_recipients_customer_owner CHECK ((pharmacy_id is not null and workspace_id is null) or (pharmacy_id is null and workspace_id is not null)), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recall_case_id) REFERENCES medicine_recall_cases (id) ON DELETE CASCADE, 
            FOREIGN KEY(batch_id) REFERENCES batches (id) ON DELETE RESTRICT, 
            FOREIGN KEY(pharmacy_id) REFERENCES pharmacies (id) ON DELETE RESTRICT, 
            FOREIGN KEY(workspace_id) REFERENCES customer_workspaces (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_medicine_recall_recipients_delivery UNIQUE (tenant_id, recall_case_id, batch_id, delivery_id, pharmacy_id, workspace_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_recipients_tenant_customer ON medicine_recall_recipients (tenant_id, pharmacy_id, workspace_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_recipients_tenant_delivery ON medicine_recall_recipients (tenant_id, delivery_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_recipients_tenant_ack ON medicine_recall_recipients (tenant_id, acknowledgement_status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE invoices (
            tenant_id UUID NOT NULL, 
            invoice_number VARCHAR(32) NOT NULL, 
            order_id UUID NOT NULL, 
            pharmacy_id UUID, 
            customer_workspace_id UUID, 
            pharmacy_code_snapshot VARCHAR(32) NOT NULL, 
            pharmacy_name_snapshot VARCHAR(255) NOT NULL, 
            pharmacy_address_snapshot VARCHAR(500), 
            status VARCHAR(16) DEFAULT 'draft' NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            subtotal NUMERIC(18, 2) NOT NULL, 
            grand_total NUMERIC(18, 2) NOT NULL, 
            issue_date DATE, 
            due_date DATE NOT NULL, 
            payment_term_days_snapshot INTEGER, 
            issued_at TIMESTAMP WITH TIME ZONE, 
            voided_at TIMESTAMP WITH TIME ZONE, 
            created_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_invoices_status CHECK (status in ('draft', 'issued', 'partially_paid', 'paid', 'void')), 
            CONSTRAINT ck_invoices_currency_code_format CHECK (currency_code = upper(currency_code) and length(currency_code) = 3), 
            CONSTRAINT ck_invoices_totals_nonnegative CHECK (subtotal >= 0 and grand_total >= 0 and grand_total = subtotal), 
            CONSTRAINT fk_invoices_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_invoices_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_invoices_tenant_workspace FOREIGN KEY(tenant_id, customer_workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_invoices_single_customer_owner CHECK ((pharmacy_id is not null and customer_workspace_id is null) or (pharmacy_id is null and customer_workspace_id is not null)), 
            CONSTRAINT uq_invoices_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_invoices_tenant_number UNIQUE (tenant_id, invoice_number), 
            CONSTRAINT uq_invoices_tenant_order UNIQUE (tenant_id, order_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_invoices_tenant_pharmacy ON invoices (tenant_id, pharmacy_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_invoices_tenant_due_date ON invoices (tenant_id, due_date)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_invoices_tenant_status ON invoices (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE customer_returns (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID, 
            customer_workspace_id UUID, 
            order_id UUID NOT NULL, 
            category VARCHAR(16) NOT NULL, 
            status VARCHAR(24) NOT NULL, 
            reason VARCHAR(500) NOT NULL, 
            requested_by_portal_user_id UUID, 
            idempotency_key VARCHAR(120), 
            created_by_user_id UUID, 
            authorized_by UUID, 
            received_by UUID, 
            approved_by UUID, 
            rejected_reason VARCHAR(500), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_customer_returns_status CHECK (status in ('requested', 'authorized', 'received', 'quarantined', 'restock_approved', 'rejected', 'disposition_required')), 
            CONSTRAINT ck_customer_returns_category CHECK (category in ('medicine', 'equipment')), 
            CONSTRAINT fk_customer_returns_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_customer_returns_tenant_workspace FOREIGN KEY(tenant_id, customer_workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_customer_returns_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_customer_returns_portal_user FOREIGN KEY(tenant_id, requested_by_portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_customer_returns_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_customer_returns_workspace_idempotency UNIQUE (tenant_id, customer_workspace_id, idempotency_key), 
            CONSTRAINT ck_customer_returns_single_customer_owner CHECK ((pharmacy_id is not null and customer_workspace_id is null) or (pharmacy_id is null and customer_workspace_id is not null)), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_customer_returns_tenant_workspace_status ON customer_returns (tenant_id, customer_workspace_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_customer_returns_tenant_pharmacy_status ON customer_returns (tenant_id, pharmacy_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_customer_returns_tenant_order ON customer_returns (tenant_id, order_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE supplier_quality_returns (
            tenant_id UUID NOT NULL, 
            reference VARCHAR(40) NOT NULL, 
            status VARCHAR(24) DEFAULT 'draft' NOT NULL, 
            supplier_id UUID NOT NULL, 
            purchase_order_id UUID NOT NULL, 
            receipt_id UUID NOT NULL, 
            notes TEXT, 
            creation_idempotency_key VARCHAR(128) NOT NULL, 
            approval_idempotency_key VARCHAR(128), 
            supplier_received_idempotency_key VARCHAR(128), 
            close_idempotency_key VARCHAR(128), 
            created_by UUID NOT NULL, 
            approved_by UUID, 
            approved_at TIMESTAMP WITH TIME ZONE, 
            dispatched_at TIMESTAMP WITH TIME ZONE, 
            supplier_received_at TIMESTAMP WITH TIME ZONE, 
            closed_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_supplier_quality_returns_supplier FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_returns_order FOREIGN KEY(tenant_id, purchase_order_id) REFERENCES purchase_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_returns_receipt FOREIGN KEY(tenant_id, receipt_id) REFERENCES purchase_receipts (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_returns_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_returns_approver FOREIGN KEY(tenant_id, approved_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_supplier_quality_returns_tenant_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_supplier_quality_returns_reference UNIQUE (tenant_id, reference), 
            CONSTRAINT uq_supplier_quality_returns_creation_idempotency UNIQUE (tenant_id, creation_idempotency_key), 
            CONSTRAINT ck_supplier_quality_returns_status CHECK (status in ('draft','under_review','approved','ready_to_return','dispatched','supplier_received','reconciling','closed','cancelled')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_supplier_quality_returns_tenant_supplier ON supplier_quality_returns (tenant_id, supplier_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_supplier_quality_returns_tenant_status ON supplier_quality_returns (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE receivable_contact_attempts (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            invoice_id UUID, 
            actor_user_id UUID NOT NULL, 
            channel VARCHAR(16) NOT NULL, 
            outcome VARCHAR(120) NOT NULL, 
            notes VARCHAR(1000), 
            promised_payment_date DATE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, invoice_id) REFERENCES invoices (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, actor_user_id) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_contact_attempt_channel CHECK (channel in ('phone', 'email', 'in_person', 'other')), 
            CONSTRAINT uq_contact_attempts_tenant_id_id UNIQUE (tenant_id, id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_contact_attempts_tenant_invoice ON receivable_contact_attempts (tenant_id, invoice_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_contact_attempts_tenant_pharmacy ON receivable_contact_attempts (tenant_id, pharmacy_id, created_at)
        """
    )
    op.execute(
        r"""
        CREATE TABLE deliveries (
            tenant_id UUID NOT NULL, 
            delivery_number VARCHAR(32) NOT NULL, 
            fulfillment_id UUID NOT NULL, 
            order_id UUID NOT NULL, 
            pharmacy_id UUID, 
            customer_workspace_id UUID, 
            vehicle_id UUID, 
            status VARCHAR(16) DEFAULT 'planned' NOT NULL, 
            planned_date DATE, 
            assigned_at TIMESTAMP WITH TIME ZONE, 
            dispatched_at TIMESTAMP WITH TIME ZONE, 
            delivered_at TIMESTAMP WITH TIME ZONE, 
            delivery_notes VARCHAR(1000), 
            created_by UUID NOT NULL, 
            delivered_by UUID, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_deliveries_status CHECK (status in ('planned', 'ready', 'dispatched', 'delivered', 'cancelled')), 
            CONSTRAINT fk_deliveries_tenant_fulfillment FOREIGN KEY(tenant_id, fulfillment_id) REFERENCES fulfillments (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_deliveries_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_deliveries_tenant_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_deliveries_tenant_workspace FOREIGN KEY(tenant_id, customer_workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_deliveries_single_customer_owner CHECK ((pharmacy_id is not null and customer_workspace_id is null) or (pharmacy_id is null and customer_workspace_id is not null)), 
            CONSTRAINT fk_deliveries_tenant_vehicle FOREIGN KEY(tenant_id, vehicle_id) REFERENCES vehicles (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_deliveries_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_deliveries_tenant_fulfillment UNIQUE (tenant_id, fulfillment_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_deliveries_tenant_status ON deliveries (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_deliveries_tenant_planned ON deliveries (tenant_id, planned_date)
        """
    )
    op.execute(
        r"""
        CREATE UNIQUE INDEX uq_deliveries_tenant_active_vehicle ON deliveries (tenant_id, vehicle_id) WHERE vehicle_id is not null and status in ('planned', 'ready', 'dispatched')
        """
    )
    op.execute(
        r"""
        CREATE TABLE inventory_reservations (
            tenant_id UUID NOT NULL, 
            order_id UUID NOT NULL, 
            order_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            status VARCHAR(16) DEFAULT 'active' NOT NULL, 
            released_at TIMESTAMP WITH TIME ZONE, 
            consumed_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_inventory_reservations_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT ck_inventory_reservations_status CHECK (status in ('active', 'released', 'consumed')), 
            CONSTRAINT fk_inventory_reservations_tenant_order FOREIGN KEY(tenant_id, order_id) REFERENCES sales_orders (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_inventory_reservations_tenant_order_line FOREIGN KEY(tenant_id, order_id, order_line_id) REFERENCES sales_order_lines (tenant_id, order_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_inventory_reservations_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_inventory_reservations_tenant_batch FOREIGN KEY(tenant_id, product_id, batch_id) REFERENCES batches (tenant_id, product_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_inventory_reservations_tenant_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_inventory_reservations_tenant_id_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_inventory_reservations_tenant_product_status ON inventory_reservations (tenant_id, product_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_inventory_reservations_tenant_order ON inventory_reservations (tenant_id, order_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_inventory_reservations_tenant_batch_location_status ON inventory_reservations (tenant_id, batch_id, location_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_inventory_balances (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity INTEGER DEFAULT '0' NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (tenant_id, pharmacy_id, pharmacy_product_id, batch_id), 
            CONSTRAINT ck_pharmacy_balances_nonnegative CHECK (quantity >= 0), 
            CONSTRAINT fk_pharmacy_balances_product FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_pharmacy_balances_batch FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id, batch_id) REFERENCES pharmacy_inventory_batches (tenant_id, pharmacy_id, pharmacy_product_id, id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_pharmacy_balances_scope_product ON pharmacy_inventory_balances (tenant_id, pharmacy_id, pharmacy_product_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_stock_receipts (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            source_type VARCHAR(32) NOT NULL, 
            idempotency_key VARCHAR(180) NOT NULL, 
            source_fulfillment_id UUID, 
            purchase_reference VARCHAR(120), 
            created_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_pharmacy_receipts_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_pharmacy_receipts_fulfillment FOREIGN KEY(tenant_id, source_fulfillment_id) REFERENCES fulfillments (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_pharmacy_receipts_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacy_receipts_scope_id UNIQUE (tenant_id, pharmacy_id, id), 
            CONSTRAINT uq_pharmacy_receipts_idempotency UNIQUE (tenant_id, idempotency_key), 
            CONSTRAINT uq_pharmacy_receipts_fulfillment UNIQUE (tenant_id, pharmacy_id, source_fulfillment_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_sale_allocations (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            sale_id UUID NOT NULL, 
            sale_line_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            unit_cost_snapshot NUMERIC(18, 4), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_sale_allocations_quantity CHECK (quantity > 0), 
            FOREIGN KEY(tenant_id, pharmacy_id, sale_id) REFERENCES pharmacy_retail_sales (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, pharmacy_id, sale_line_id) REFERENCES pharmacy_retail_sale_lines (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id, batch_id) REFERENCES pharmacy_inventory_batches (tenant_id, pharmacy_id, pharmacy_product_id, id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_retail_sale_allocations_sale ON pharmacy_retail_sale_allocations (tenant_id, pharmacy_id, sale_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_return_lines (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            sale_line_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            product_name_snapshot VARCHAR(255) NOT NULL, 
            quantity INTEGER NOT NULL, 
            unit_price NUMERIC(18, 2) NOT NULL, 
            refund_amount NUMERIC(18, 2) NOT NULL, 
            cost_total_snapshot NUMERIC(18, 4), 
            cost_complete BOOLEAN DEFAULT 'false' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_return_lines_amounts CHECK (quantity > 0 and refund_amount >= 0 and (cost_total_snapshot is null or cost_total_snapshot >= 0)), 
            FOREIGN KEY(tenant_id, pharmacy_id, return_id) REFERENCES pharmacy_retail_returns (tenant_id, pharmacy_id, id) ON DELETE CASCADE, 
            FOREIGN KEY(tenant_id, pharmacy_id, sale_line_id) REFERENCES pharmacy_retail_sale_lines (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_return_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_retail_return_lines_scope_id UNIQUE (tenant_id, pharmacy_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_retail_return_lines_return ON pharmacy_retail_return_lines (tenant_id, pharmacy_id, return_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE quality_certificates (
            tenant_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            inspection_id UUID, 
            certificate_type VARCHAR(80) NOT NULL, 
            certificate_number VARCHAR(120), 
            issuing_entity VARCHAR(255) NOT NULL, 
            issue_date DATE NOT NULL, 
            expiry_date DATE, 
            original_filename VARCHAR(255) NOT NULL, 
            storage_id VARCHAR(64), 
            content_type VARCHAR(80), 
            size_bytes INTEGER, 
            uploaded_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_quality_certificates_tenant_batch FOREIGN KEY(tenant_id, batch_id) REFERENCES batches (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_quality_certificates_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_quality_certificates_tenant_inspection FOREIGN KEY(tenant_id, inspection_id) REFERENCES quality_inspections (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_quality_certificates_tenant_uploader FOREIGN KEY(tenant_id, uploaded_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_quality_certificates_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_quality_certificates_tenant_storage UNIQUE (tenant_id, storage_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_quality_certificates_tenant_batch ON quality_certificates (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_acknowledgements (
            tenant_id UUID NOT NULL, 
            recipient_id UUID NOT NULL, 
            acknowledged_by_user_id UUID, 
            acknowledged_by_portal_user_id UUID, 
            channel VARCHAR(16) NOT NULL, 
            remaining_quantity INTEGER, 
            notes TEXT, 
            idempotency_key VARCHAR(120), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_medicine_recall_ack_channel CHECK (channel in ('portal', 'phone', 'manual')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recipient_id) REFERENCES medicine_recall_recipients (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_medicine_recall_ack_idempotency UNIQUE (tenant_id, recipient_id, idempotency_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_ack_tenant_recipient ON medicine_recall_acknowledgements (tenant_id, recipient_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_returns (
            tenant_id UUID NOT NULL, 
            recall_case_id UUID NOT NULL, 
            recipient_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            location_id UUID NOT NULL, 
            status VARCHAR(16) DEFAULT 'quarantined' NOT NULL, 
            received_by UUID NOT NULL, 
            received_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            idempotency_key VARCHAR(120), 
            notes TEXT, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_medicine_recall_returns_quantity CHECK (quantity > 0), 
            CONSTRAINT ck_medicine_recall_returns_status CHECK (status in ('received', 'quarantined')), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recall_case_id) REFERENCES medicine_recall_cases (id) ON DELETE RESTRICT, 
            FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recipient_id) REFERENCES medicine_recall_recipients (id) ON DELETE RESTRICT, 
            FOREIGN KEY(batch_id) REFERENCES batches (id) ON DELETE RESTRICT, 
            FOREIGN KEY(location_id) REFERENCES stock_locations (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_medicine_recall_returns_idempotency UNIQUE (tenant_id, recipient_id, idempotency_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_returns_tenant_batch ON medicine_recall_returns (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_returns_tenant_case ON medicine_recall_returns (tenant_id, recall_case_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE invoice_lines (
            tenant_id UUID NOT NULL, 
            invoice_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            product_code_snapshot VARCHAR(64) NOT NULL, 
            product_name_snapshot VARCHAR(255) NOT NULL, 
            strength_snapshot VARCHAR(120), 
            presentation_snapshot VARCHAR(255), 
            quantity INTEGER NOT NULL, 
            unit_price NUMERIC(18, 2) NOT NULL, 
            line_total NUMERIC(18, 2) NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_invoice_lines_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT ck_invoice_lines_totals_nonnegative CHECK (unit_price >= 0 and line_total >= 0), 
            CONSTRAINT ck_invoice_lines_total_matches_quantity CHECK (line_total = quantity * unit_price), 
            CONSTRAINT fk_invoice_lines_tenant_invoice FOREIGN KEY(tenant_id, invoice_id) REFERENCES invoices (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT uq_invoice_lines_tenant_id_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_invoice_lines_tenant_invoice ON invoice_lines (tenant_id, invoice_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE credit_notes (
            tenant_id UUID NOT NULL, 
            workspace_id UUID NOT NULL, 
            invoice_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            credit_note_number VARCHAR(32) NOT NULL, 
            issue_date DATE, 
            status VARCHAR(16) DEFAULT 'draft' NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            subtotal NUMERIC(18, 2) NOT NULL, 
            total NUMERIC(18, 2) NOT NULL, 
            reason VARCHAR(500) NOT NULL, 
            created_by UUID NOT NULL, 
            issued_at TIMESTAMP WITH TIME ZONE, 
            voided_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_credit_notes_status CHECK (status in ('draft', 'issued', 'void')), 
            CONSTRAINT ck_credit_notes_totals_nonnegative CHECK (subtotal >= 0 and total >= 0 and total = subtotal), 
            CONSTRAINT fk_credit_notes_workspace FOREIGN KEY(tenant_id, workspace_id) REFERENCES customer_workspaces (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_credit_notes_invoice FOREIGN KEY(tenant_id, invoice_id) REFERENCES invoices (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_credit_notes_return FOREIGN KEY(tenant_id, return_id) REFERENCES customer_returns (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_credit_notes_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_credit_notes_number UNIQUE (tenant_id, credit_note_number), 
            CONSTRAINT uq_credit_notes_return UNIQUE (tenant_id, return_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_credit_notes_tenant_workspace_status ON credit_notes (tenant_id, workspace_id, status)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_credit_notes_tenant_invoice ON credit_notes (tenant_id, invoice_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE payment_allocations (
            tenant_id UUID NOT NULL, 
            payment_id UUID NOT NULL, 
            invoice_id UUID NOT NULL, 
            amount NUMERIC(18, 2) NOT NULL, 
            created_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_payment_allocations_amount_positive CHECK (amount > 0), 
            CONSTRAINT fk_payment_allocations_tenant_payment FOREIGN KEY(tenant_id, payment_id) REFERENCES payments (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_payment_allocations_tenant_invoice FOREIGN KEY(tenant_id, invoice_id) REFERENCES invoices (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_payment_allocations_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_payment_allocations_payment_invoice UNIQUE (tenant_id, payment_id, invoice_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_payment_allocations_tenant_payment ON payment_allocations (tenant_id, payment_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_payment_allocations_tenant_invoice ON payment_allocations (tenant_id, invoice_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE return_lines (
            tenant_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            order_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            source_inventory_location_id UUID, 
            source_inventory_batch_id UUID, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_return_lines_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT fk_return_lines_return FOREIGN KEY(tenant_id, return_id) REFERENCES customer_returns (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_return_lines_order_line FOREIGN KEY(tenant_id, order_line_id) REFERENCES sales_order_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_return_lines_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_return_lines_tenant_id_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_return_lines_tenant_return ON return_lines (tenant_id, return_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE supplier_quality_dispositions (
            tenant_id UUID NOT NULL, 
            receipt_line_id UUID NOT NULL, 
            inspection_id UUID, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            warehouse_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            received_quantity INTEGER NOT NULL, 
            accepted_quantity INTEGER NOT NULL, 
            rejected_quantity INTEGER NOT NULL, 
            status VARCHAR(24) NOT NULL, 
            rejection_reason VARCHAR(32), 
            rejection_notes TEXT, 
            evidence_reference VARCHAR(500), 
            original_acquisition_unit_cost NUMERIC(18, 2), 
            currency_code VARCHAR(3), 
            created_by UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_supplier_quality_dispositions_received CHECK (received_quantity > 0), 
            CONSTRAINT ck_supplier_quality_dispositions_reconcile CHECK (accepted_quantity >= 0 and rejected_quantity >= 0 and accepted_quantity + rejected_quantity = received_quantity), 
            CONSTRAINT ck_supplier_quality_dispositions_rejection_reason CHECK (rejected_quantity = 0 or (rejection_reason is not null and (rejection_reason <> 'other' or rejection_notes is not null))), 
            CONSTRAINT fk_supplier_quality_dispositions_receipt_line FOREIGN KEY(tenant_id, receipt_line_id) REFERENCES purchase_receipt_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_dispositions_inspection FOREIGN KEY(tenant_id, inspection_id) REFERENCES quality_inspections (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_dispositions_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_dispositions_batch FOREIGN KEY(tenant_id, batch_id) REFERENCES batches (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_dispositions_warehouse FOREIGN KEY(tenant_id, warehouse_id) REFERENCES warehouses (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_dispositions_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_dispositions_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_supplier_quality_dispositions_tenant_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_supplier_quality_dispositions_receipt_line UNIQUE (tenant_id, receipt_line_id), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_supplier_quality_dispositions_tenant_batch ON supplier_quality_dispositions (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_supplier_quality_dispositions_tenant_status ON supplier_quality_dispositions (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE supplier_quality_return_shipments (
            tenant_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            shipment_reference VARCHAR(80) NOT NULL, 
            status VARCHAR(24) DEFAULT 'dispatched' NOT NULL, 
            idempotency_key VARCHAR(128) NOT NULL, 
            created_by UUID NOT NULL, 
            received_by UUID, 
            dispatched_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            supplier_received_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_supplier_quality_return_shipments_return FOREIGN KEY(tenant_id, return_id) REFERENCES supplier_quality_returns (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_shipments_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_shipments_receiver FOREIGN KEY(tenant_id, received_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_supplier_quality_return_shipments_tenant_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_supplier_quality_return_shipments_idempotency UNIQUE (tenant_id, idempotency_key), 
            CONSTRAINT ck_supplier_quality_return_shipments_status CHECK (status in ('dispatched','supplier_received'))
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE supplier_claims (
            tenant_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            reference VARCHAR(40) NOT NULL, 
            status VARCHAR(24) DEFAULT 'open' NOT NULL, 
            claimed_quantity INTEGER NOT NULL, 
            claim_value NUMERIC(18, 2), 
            currency_code VARCHAR(3), 
            resolution_type VARCHAR(24), 
            resolution_reference VARCHAR(160), 
            resolution_notes TEXT, 
            replacement_expected_quantity INTEGER DEFAULT '0' NOT NULL, 
            replacement_received_quantity INTEGER DEFAULT '0' NOT NULL, 
            replacement_receipt_id UUID, 
            created_by UUID NOT NULL, 
            submitted_by UUID, 
            resolved_by UUID, 
            submit_idempotency_key VARCHAR(128), 
            resolution_idempotency_key VARCHAR(128), 
            replacement_idempotency_key VARCHAR(128), 
            submitted_at TIMESTAMP WITH TIME ZONE, 
            resolved_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT fk_supplier_claims_return FOREIGN KEY(tenant_id, return_id) REFERENCES supplier_quality_returns (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_claims_creator FOREIGN KEY(tenant_id, created_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_claims_submitter FOREIGN KEY(tenant_id, submitted_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_claims_resolver FOREIGN KEY(tenant_id, resolved_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_claims_replacement_receipt FOREIGN KEY(tenant_id, replacement_receipt_id) REFERENCES purchase_receipts (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_supplier_claims_return UNIQUE (tenant_id, return_id), 
            CONSTRAINT uq_supplier_claims_reference UNIQUE (tenant_id, reference), 
            CONSTRAINT ck_supplier_claims_status CHECK (status in ('open','submitted','supplier_acknowledged','under_review','resolution_agreed','resolved','rejected','cancelled')), 
            CONSTRAINT ck_supplier_claims_resolution CHECK (resolution_type is null or resolution_type in ('credit_note','replacement','refund_external','partial_credit','partial_replacement','other')), 
            CONSTRAINT ck_supplier_claims_quantity CHECK (claimed_quantity > 0), 
            CONSTRAINT ck_supplier_claims_replacement_quantities CHECK (replacement_expected_quantity >= 0 and replacement_received_quantity >= 0 and replacement_received_quantity <= replacement_expected_quantity)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_supplier_claims_tenant_status ON supplier_claims (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE receivable_grace_periods (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            invoice_id UUID NOT NULL, 
            contact_attempt_id UUID NOT NULL, 
            granted_by UUID NOT NULL, 
            granted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
            grace_days_snapshot INTEGER NOT NULL, 
            grace_until DATE NOT NULL, 
            reason VARCHAR(500) NOT NULL, 
            is_extension BOOLEAN DEFAULT 'false' NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, invoice_id) REFERENCES invoices (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, contact_attempt_id) REFERENCES receivable_contact_attempts (tenant_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, granted_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT ck_grace_days_nonnegative CHECK (grace_days_snapshot >= 0), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_grace_periods_tenant_invoice ON receivable_grace_periods (tenant_id, invoice_id, grace_until)
        """
    )
    op.execute(
        r"""
        CREATE TABLE fulfillment_lines (
            tenant_id UUID NOT NULL, 
            fulfillment_id UUID NOT NULL, 
            reservation_id UUID NOT NULL, 
            order_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_fulfillment_lines_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT fk_fulfillment_lines_tenant_fulfillment FOREIGN KEY(tenant_id, fulfillment_id) REFERENCES fulfillments (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_fulfillment_lines_tenant_reservation FOREIGN KEY(tenant_id, reservation_id) REFERENCES inventory_reservations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_fulfillment_lines_tenant_order_line FOREIGN KEY(tenant_id, order_line_id) REFERENCES sales_order_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_fulfillment_lines_tenant_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_fulfillment_lines_tenant_batch FOREIGN KEY(tenant_id, product_id, batch_id) REFERENCES batches (tenant_id, product_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_fulfillment_lines_tenant_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_fulfillment_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_fulfillment_lines_reservation UNIQUE (tenant_id, reservation_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_fulfillment_lines_tenant_fulfillment ON fulfillment_lines (tenant_id, fulfillment_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_stock_receipt_lines (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            receipt_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            movement_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_pharmacy_receipt_lines_positive CHECK (quantity > 0), 
            CONSTRAINT fk_pharmacy_receipt_lines_receipt FOREIGN KEY(tenant_id, receipt_id) REFERENCES pharmacy_stock_receipts (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_pharmacy_receipt_lines_product FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_pharmacy_receipt_lines_batch FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id, batch_id) REFERENCES pharmacy_inventory_batches (tenant_id, pharmacy_id, pharmacy_product_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, movement_id) REFERENCES pharmacy_stock_movements (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_pharmacy_receipt_lines_tenant_id_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_pharmacy_receipt_lines_movement UNIQUE (tenant_id, movement_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE TABLE pharmacy_retail_return_restocks (
            tenant_id UUID NOT NULL, 
            pharmacy_id UUID NOT NULL, 
            return_line_id UUID NOT NULL, 
            pharmacy_product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            movement_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            condition VARCHAR(120) NOT NULL, 
            idempotency_key VARCHAR(180) NOT NULL, 
            approved_by_portal_user_id UUID NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_retail_return_restocks_quantity CHECK (quantity > 0), 
            FOREIGN KEY(tenant_id, pharmacy_id, return_line_id) REFERENCES pharmacy_retail_return_lines (tenant_id, pharmacy_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id, batch_id) REFERENCES pharmacy_inventory_batches (tenant_id, pharmacy_id, pharmacy_product_id, id) ON DELETE RESTRICT, 
            FOREIGN KEY(tenant_id, movement_id) REFERENCES pharmacy_stock_movements (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_retail_return_restock_idempotency UNIQUE (tenant_id, idempotency_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_retail_return_restocks_line ON pharmacy_retail_return_restocks (tenant_id, pharmacy_id, return_line_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE medicine_recall_financial_links (
            tenant_id UUID NOT NULL, 
            recall_case_id UUID NOT NULL, 
            recipient_id UUID, 
            credit_note_id UUID, 
            status VARCHAR(24) NOT NULL, 
            amount NUMERIC(18, 2) DEFAULT '0' NOT NULL, 
            currency_code VARCHAR(3) NOT NULL, 
            external_reference VARCHAR(160), 
            notes TEXT, 
            linked_by UUID NOT NULL, 
            idempotency_key VARCHAR(120), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_medicine_recall_financial_status CHECK (status in ('none', 'pending_review', 'credit_note_pending', 'credit_note_issued', 'refund_external', 'resolved')), 
            CONSTRAINT ck_medicine_recall_financial_amount CHECK (amount >= 0), 
            FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recall_case_id) REFERENCES medicine_recall_cases (id) ON DELETE RESTRICT, 
            FOREIGN KEY(recipient_id) REFERENCES medicine_recall_recipients (id) ON DELETE RESTRICT, 
            FOREIGN KEY(credit_note_id) REFERENCES credit_notes (id) ON DELETE RESTRICT, 
            CONSTRAINT uq_medicine_recall_financial_recipient UNIQUE (tenant_id, recall_case_id, recipient_id), 
            CONSTRAINT uq_medicine_recall_financial_idempotency UNIQUE (tenant_id, recall_case_id, idempotency_key)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_medicine_recall_financial_tenant_status ON medicine_recall_financial_links (tenant_id, status)
        """
    )
    op.execute(
        r"""
        CREATE TABLE credit_note_lines (
            tenant_id UUID NOT NULL, 
            credit_note_id UUID NOT NULL, 
            invoice_line_id UUID NOT NULL, 
            return_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            unit_price NUMERIC(18, 2) NOT NULL, 
            amount NUMERIC(18, 2) NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_credit_note_lines_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT ck_credit_note_lines_amounts CHECK (unit_price >= 0 and amount >= 0 and amount = quantity * unit_price), 
            CONSTRAINT fk_credit_note_lines_note FOREIGN KEY(tenant_id, credit_note_id) REFERENCES credit_notes (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_credit_note_lines_invoice_line FOREIGN KEY(tenant_id, invoice_line_id) REFERENCES invoice_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_credit_note_lines_return_line FOREIGN KEY(tenant_id, return_line_id) REFERENCES return_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_credit_note_lines_tenant_id_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_credit_note_lines_tenant_note ON credit_note_lines (tenant_id, credit_note_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE return_receipts (
            tenant_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            return_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            idempotency_key VARCHAR(120), 
            quality_status VARCHAR(24) NOT NULL, 
            sellable_quantity INTEGER DEFAULT '0' NOT NULL, 
            received_by UUID NOT NULL, 
            restocked_at TIMESTAMP WITH TIME ZONE, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_return_receipts_quantity_positive CHECK (quantity > 0), 
            CONSTRAINT ck_return_receipts_sellable_quantity CHECK (sellable_quantity >= 0 and sellable_quantity <= quantity), 
            CONSTRAINT ck_return_receipts_quality_status CHECK (quality_status in ('return_quarantine', 'released', 'rejected')), 
            CONSTRAINT fk_return_receipts_return FOREIGN KEY(tenant_id, return_id) REFERENCES customer_returns (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_return_receipts_line FOREIGN KEY(tenant_id, return_line_id) REFERENCES return_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_return_receipts_batch FOREIGN KEY(tenant_id, product_id, batch_id) REFERENCES batches (tenant_id, product_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_return_receipts_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_return_receipts_idempotency UNIQUE (tenant_id, return_id, idempotency_key), 
            CONSTRAINT uq_return_receipts_tenant_id_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_return_receipts_tenant_return ON return_receipts (tenant_id, return_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE supplier_quality_return_lines (
            tenant_id UUID NOT NULL, 
            return_id UUID NOT NULL, 
            disposition_id UUID NOT NULL, 
            receipt_line_id UUID NOT NULL, 
            product_id UUID NOT NULL, 
            batch_id UUID NOT NULL, 
            warehouse_id UUID NOT NULL, 
            location_id UUID NOT NULL, 
            rejected_quantity INTEGER NOT NULL, 
            returned_quantity INTEGER DEFAULT '0' NOT NULL, 
            rejection_reason VARCHAR(32) NOT NULL, 
            inspection_id UUID, 
            original_acquisition_unit_cost NUMERIC(18, 2), 
            currency_code VARCHAR(3), 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_supplier_quality_return_lines_rejected CHECK (rejected_quantity > 0), 
            CONSTRAINT ck_supplier_quality_return_lines_returned CHECK (returned_quantity >= 0 and returned_quantity <= rejected_quantity), 
            CONSTRAINT fk_supplier_quality_return_lines_return FOREIGN KEY(tenant_id, return_id) REFERENCES supplier_quality_returns (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_supplier_quality_return_lines_disposition FOREIGN KEY(tenant_id, disposition_id) REFERENCES supplier_quality_dispositions (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_lines_receipt_line FOREIGN KEY(tenant_id, receipt_line_id) REFERENCES purchase_receipt_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_lines_product FOREIGN KEY(tenant_id, product_id) REFERENCES products (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_lines_batch FOREIGN KEY(tenant_id, batch_id) REFERENCES batches (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_lines_warehouse FOREIGN KEY(tenant_id, warehouse_id) REFERENCES warehouses (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT fk_supplier_quality_return_lines_location FOREIGN KEY(tenant_id, location_id) REFERENCES stock_locations (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_supplier_quality_return_lines_tenant_id UNIQUE (tenant_id, id), 
            CONSTRAINT uq_supplier_quality_return_lines_disposition UNIQUE (tenant_id, return_id, disposition_id)
        )
        """
    )
    op.execute(
        r"""
        CREATE INDEX ix_supplier_quality_return_lines_tenant_batch ON supplier_quality_return_lines (tenant_id, batch_id)
        """
    )
    op.execute(
        r"""
        CREATE TABLE supplier_quality_return_shipment_lines (
            tenant_id UUID NOT NULL, 
            shipment_id UUID NOT NULL, 
            return_line_id UUID NOT NULL, 
            quantity INTEGER NOT NULL, 
            id UUID NOT NULL, 
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
            PRIMARY KEY (id), 
            CONSTRAINT ck_supplier_quality_return_shipment_lines_quantity CHECK (quantity > 0), 
            CONSTRAINT fk_supplier_quality_return_shipment_lines_shipment FOREIGN KEY(tenant_id, shipment_id) REFERENCES supplier_quality_return_shipments (tenant_id, id) ON DELETE CASCADE, 
            CONSTRAINT fk_supplier_quality_return_shipment_lines_return_line FOREIGN KEY(tenant_id, return_line_id) REFERENCES supplier_quality_return_lines (tenant_id, id) ON DELETE RESTRICT, 
            CONSTRAINT uq_supplier_quality_return_shipment_lines_line UNIQUE (tenant_id, shipment_id, return_line_id)
        )
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD CONSTRAINT fk_pharmacy_movements_batch FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id, batch_id) REFERENCES pharmacy_inventory_batches (tenant_id, pharmacy_id, pharmacy_product_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_count_lines ADD FOREIGN KEY(tenant_id, pharmacy_id, count_id) REFERENCES pharmacy_stock_counts (tenant_id, pharmacy_id, id) ON DELETE CASCADE
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD CONSTRAINT fk_pharmacy_movements_pharmacy FOREIGN KEY(tenant_id, pharmacy_id) REFERENCES pharmacies (tenant_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_count_lines ADD FOREIGN KEY(tenant_id, adjustment_movement_id) REFERENCES pharmacy_stock_movements (tenant_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD CONSTRAINT fk_pharmacy_movements_stock_count_line FOREIGN KEY(tenant_id, pharmacy_id, stock_count_line_id) REFERENCES pharmacy_stock_count_lines (tenant_id, pharmacy_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD CONSTRAINT fk_pharmacy_movements_product FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD CONSTRAINT fk_pharmacy_movements_retail_return FOREIGN KEY(tenant_id, pharmacy_id, retail_return_id) REFERENCES pharmacy_retail_returns (tenant_id, pharmacy_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_count_lines ADD FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id) REFERENCES pharmacy_products (tenant_id, pharmacy_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_count_lines ADD FOREIGN KEY(tenant_id, pharmacy_id, pharmacy_product_id, batch_id) REFERENCES pharmacy_inventory_batches (tenant_id, pharmacy_id, pharmacy_product_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD FOREIGN KEY(tenant_id, actor_portal_user_id) REFERENCES portal_users (tenant_id, id) ON DELETE RESTRICT
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements ADD CONSTRAINT fk_pharmacy_movements_retail_return_line FOREIGN KEY(tenant_id, pharmacy_id, retail_return_line_id) REFERENCES pharmacy_retail_return_lines (tenant_id, pharmacy_id, id) ON DELETE RESTRICT
        """
    )

    # Audit events are append-only. Two separate statements on purpose:
    # asyncpg rejects multiple commands in a single prepared statement.
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION prevent_audit_event_mutation() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit events are append-only';
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER audit_events_append_only
            BEFORE UPDATE OR DELETE ON audit_events
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_audit_event_mutation()"))
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements DROP CONSTRAINT fk_pharmacy_movements_batch
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements DROP CONSTRAINT fk_pharmacy_movements_pharmacy
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements DROP CONSTRAINT fk_pharmacy_movements_stock_count_line
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements DROP CONSTRAINT fk_pharmacy_movements_product
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements DROP CONSTRAINT fk_pharmacy_movements_retail_return
        """
    )
    op.execute(
        r"""
        ALTER TABLE pharmacy_stock_movements DROP CONSTRAINT fk_pharmacy_movements_retail_return_line
        """
    )
    op.execute(
        r"""
        DROP TABLE supplier_quality_return_shipment_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE supplier_quality_return_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE return_receipts
        """
    )
    op.execute(
        r"""
        DROP TABLE credit_note_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_financial_links
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_return_restocks
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_stock_receipt_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE fulfillment_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE receivable_grace_periods
        """
    )
    op.execute(
        r"""
        DROP TABLE supplier_claims
        """
    )
    op.execute(
        r"""
        DROP TABLE supplier_quality_return_shipments
        """
    )
    op.execute(
        r"""
        DROP TABLE supplier_quality_dispositions
        """
    )
    op.execute(
        r"""
        DROP TABLE return_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE payment_allocations
        """
    )
    op.execute(
        r"""
        DROP TABLE credit_notes
        """
    )
    op.execute(
        r"""
        DROP TABLE invoice_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_returns
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_acknowledgements
        """
    )
    op.execute(
        r"""
        DROP TABLE quality_certificates
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_return_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_sale_allocations
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_stock_count_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_stock_receipts
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_inventory_balances
        """
    )
    op.execute(
        r"""
        DROP TABLE inventory_reservations
        """
    )
    op.execute(
        r"""
        DROP TABLE deliveries
        """
    )
    op.execute(
        r"""
        DROP TABLE receivable_contact_attempts
        """
    )
    op.execute(
        r"""
        DROP TABLE supplier_quality_returns
        """
    )
    op.execute(
        r"""
        DROP TABLE customer_returns
        """
    )
    op.execute(
        r"""
        DROP TABLE invoices
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_recipients
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_batches
        """
    )
    op.execute(
        r"""
        DROP TABLE quality_inspections
        """
    )
    op.execute(
        r"""
        DROP TABLE purchase_receipt_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE portal_order_idempotency
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_sale_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_inventory_conditions
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_reorder_policies
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_inventory_batches
        """
    )
    op.execute(
        r"""
        DROP TABLE sales_order_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE stock_movements
        """
    )
    op.execute(
        r"""
        DROP TABLE inventory_balances
        """
    )
    op.execute(
        r"""
        DROP TABLE fulfillments
        """
    )
    op.execute(
        r"""
        DROP TABLE credit_order_overrides
        """
    )
    op.execute(
        r"""
        DROP TABLE payments
        """
    )
    op.execute(
        r"""
        DROP TABLE purchase_receipts
        """
    )
    op.execute(
        r"""
        DROP TABLE purchase_order_lines
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_returns
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_sale_payments
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_products
        """
    )
    op.execute(
        r"""
        DROP TABLE sales_orders
        """
    )
    op.execute(
        r"""
        DROP TABLE product_prices
        """
    )
    op.execute(
        r"""
        DROP TABLE notifications
        """
    )
    op.execute(
        r"""
        DROP TABLE batches
        """
    )
    op.execute(
        r"""
        DROP TABLE workspace_entitlements
        """
    )
    op.execute(
        r"""
        DROP TABLE workspace_memberships
        """
    )
    op.execute(
        r"""
        DROP TABLE product_suppliers
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_timeline
        """
    )
    op.execute(
        r"""
        DROP TABLE role_permissions
        """
    )
    op.execute(
        r"""
        DROP TABLE user_roles
        """
    )
    op.execute(
        r"""
        DROP TABLE purchase_orders
        """
    )
    op.execute(
        r"""
        DROP TABLE portal_password_reset_tokens
        """
    )
    op.execute(
        r"""
        DROP TABLE portal_sessions
        """
    )
    op.execute(
        r"""
        DROP TABLE portal_invitations
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_memberships
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_closings
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_sales
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_stock_counts
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_inventory_settings
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_stock_movements
        """
    )
    op.execute(
        r"""
        DROP TABLE stock_locations
        """
    )
    op.execute(
        r"""
        DROP TABLE customer_workspaces
        """
    )
    op.execute(
        r"""
        DROP TABLE customer_credit_holds
        """
    )
    op.execute(
        r"""
        DROP TABLE products
        """
    )
    op.execute(
        r"""
        DROP TABLE auth_sessions
        """
    )
    op.execute(
        r"""
        DROP TABLE user_credentials
        """
    )
    op.execute(
        r"""
        DROP TABLE document_number_counters
        """
    )
    op.execute(
        r"""
        DROP TABLE medicine_recall_cases
        """
    )
    op.execute(
        r"""
        DROP TABLE roles
        """
    )
    op.execute(
        r"""
        DROP TABLE users
        """
    )
    op.execute(
        r"""
        DROP TABLE portal_users
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacy_retail_sale_sequences
        """
    )
    op.execute(
        r"""
        DROP TABLE pharmacies
        """
    )
    op.execute(
        r"""
        DROP TABLE order_number_counters
        """
    )
    op.execute(
        r"""
        DROP TABLE application_events
        """
    )
    op.execute(
        r"""
        DROP TABLE vehicles
        """
    )
    op.execute(
        r"""
        DROP TABLE delivery_number_counters
        """
    )
    op.execute(
        r"""
        DROP TABLE warehouses
        """
    )
    op.execute(
        r"""
        DROP TABLE entitlement_rules
        """
    )
    op.execute(
        r"""
        DROP TABLE communication_deliveries
        """
    )
    op.execute(
        r"""
        DROP TABLE suppliers
        """
    )
    op.execute(
        r"""
        DROP TABLE manufacturers
        """
    )
    op.execute(
        r"""
        DROP TABLE audit_events
        """
    )
    op.execute(
        r"""
        DROP TABLE permissions
        """
    )
    op.execute(
        r"""
        DROP TABLE tenants
        """
    )
