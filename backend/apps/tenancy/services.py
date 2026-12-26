from apps.accounts.models import User

from .context import tenant_context
from .models import Membership, Organisation, Role


def create_organisation(*, name: str, owner: User) -> Membership:
    """Create an organisation and make its creator the first owner."""
    organisation = Organisation(name=name)
    # The id is generated in Python, so the context can be set before the insert.
    # The database would otherwise reject the new row.
    with tenant_context(organisation.id):
        organisation.save(force_insert=True)
        return Membership.objects.create(organisation=organisation, user=owner, role=Role.OWNER)
