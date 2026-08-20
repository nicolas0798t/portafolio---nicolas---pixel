"""License evaluation. A license is never inferred, only recognized."""

from dataclasses import dataclass

from app.models.enums import IngestionPolicy

REUSE_ALLOWED_LICENSES = {
    "CC0",
    "CC BY",
    "CC BY-SA",
    "PUBLIC DOMAIN",
    "SYNTHETIC-FIXTURE",
}

TEXT_MINING_ONLY_LICENSES = {
    "CC BY-NC",
    "CC BY-NC-SA",
    "CC BY-NC-ND",
    "CC BY-ND",
}


@dataclass(frozen=True)
class LicenseDecision:
    license: str | None
    reuse_allowed: bool
    policy: IngestionPolicy
    reason: str


def evaluate_license(
    license_label: str | None, *, provider_reuse_flag: bool = False
) -> LicenseDecision:
    if not license_label:
        return LicenseDecision(
            license=None,
            reuse_allowed=False,
            policy=IngestionPolicy.STORE_METADATA_ONLY,
            reason="No license reported by the provider; full text is not stored.",
        )

    normalized = license_label.strip().upper()
    if normalized in REUSE_ALLOWED_LICENSES:
        return LicenseDecision(
            license=normalized,
            reuse_allowed=True,
            policy=IngestionPolicy.STORE_FULL_TEXT,
            reason=f"License {normalized} permits storage and processing.",
        )
    if normalized in TEXT_MINING_ONLY_LICENSES:
        return LicenseDecision(
            license=normalized,
            reuse_allowed=provider_reuse_flag,
            policy=IngestionPolicy.STORE_METADATA_ONLY,
            reason=(
                f"License {normalized} restricts redistribution; "
                "only metadata and short excerpts are stored."
            ),
        )
    return LicenseDecision(
        license=normalized,
        reuse_allowed=False,
        policy=IngestionPolicy.REFERENCE_ONLY,
        reason=f"Unrecognized license {normalized}; document is reference-only.",
    )
