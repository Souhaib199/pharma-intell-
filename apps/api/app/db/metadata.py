from app.db.base import Base
from app.domains.actions import models as action_models  # noqa: F401
from app.domains.audit import models as audit_models  # noqa: F401
from app.domains.auth import mfa_models as auth_mfa_models  # noqa: F401
from app.domains.auth import models as auth_models  # noqa: F401
from app.domains.catalog import models as catalog_models  # noqa: F401
from app.domains.communications import models as communications_models  # noqa: F401
from app.domains.compliance import models as compliance_models  # noqa: F401
from app.domains.credit_control import models as credit_control_models  # noqa: F401
from app.domains.customer_segments import models as customer_segment_models  # noqa: F401
from app.domains.fulfillment import models as fulfillment_models  # noqa: F401
from app.domains.imports import models as import_models  # noqa: F401
from app.domains.inventory import models as inventory_models  # noqa: F401
from app.domains.logistics import models as logistics_models  # noqa: F401
from app.domains.logistics import proof_models as logistics_proof_models  # noqa: F401
from app.domains.notifications import models as notification_models  # noqa: F401
from app.domains.orders import models as order_models  # noqa: F401
from app.domains.pharmacies import models as pharmacy_models  # noqa: F401
from app.domains.pharmacy_inventory import models as pharmacy_inventory_models  # noqa: F401
from app.domains.pharmacy_pos import models as pharmacy_pos_models  # noqa: F401
from app.domains.portal import models as portal_models  # noqa: F401
from app.domains.purchasing import models as purchasing_models  # noqa: F401
from app.domains.quality import models as quality_models  # noqa: F401
from app.domains.rbac import models as rbac_models  # noqa: F401
from app.domains.recalls import models as recall_models  # noqa: F401
from app.domains.receivables import models as receivables_models  # noqa: F401
from app.domains.returns import models as return_models  # noqa: F401
from app.domains.supplier_quality import models as supplier_quality_models  # noqa: F401
from app.domains.tenants import models as tenant_models  # noqa: F401
from app.domains.users import models as user_models  # noqa: F401

# Model modules are imported here so Alembic can discover them.
target_metadata = Base.metadata
