"""Portal organization facts exactly as Portal reports them in portals/self.

Only allowlisted fields are carried. A missing or malformed field stays unknown; it is
never replaced by an invented value, and absence is never reported as "no identity
provider is configured" -- Portal may simply not report it to the signed-in identity.
"""

from app.directory.mapping import MAX_DISPLAY, MAX_IDENTIFIER, MAX_TEXT, _display, _identifier, _visibility
from app.directory.models import OrganizationIdentityProvider


def project_identity_provider(body: dict) -> tuple[OrganizationIdentityProvider | None, str | None]:
    """The single identity provider Portal reports in portals/self, if it reports one."""
    raw = body.get("idp")
    if raw is None:
        return None, (
            "Portal did not report an identity provider to this identity; "
            "this does not mean none is configured."
        )
    if not isinstance(raw, dict):
        return None, "Portal reported an identity provider in an unsupported form; it was withheld."
    name = _display(raw.get("name"), MAX_DISPLAY)
    provider_type = _identifier(raw.get("idpType"), MAX_IDENTIFIER)
    if name is None and provider_type is None:
        return None, ("Portal reported an identity provider without a usable name or type; it was withheld.")
    return OrganizationIdentityProvider(name=name, type=provider_type), None


def project_organization(body: dict) -> dict:
    """Allowlisted organization facts plus any identity-provider note."""
    provider, provider_note = project_identity_provider(body)
    notes = [
        "Organization facts are reported by Portal to the signed-in identity; "
        "they are not an effective-access or configuration-completeness test."
    ]
    if provider_note:
        notes.append(provider_note)
    return {
        "org_id": _identifier(body.get("id"), MAX_IDENTIFIER),
        "name": _display(body.get("name"), MAX_DISPLAY),
        "description": _display(body.get("description"), MAX_TEXT),
        "access": _visibility(body.get("access")),
        "identity_provider": provider,
        "notes": notes,
    }
