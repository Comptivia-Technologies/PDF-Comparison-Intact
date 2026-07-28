"""Azure credential helpers — subscription key or Microsoft Entra ID (App Registration)."""

from __future__ import annotations

from azure.core.credentials import AzureKeyCredential, TokenCredential
from azure.identity import ClientSecretCredential, DefaultAzureCredential
from fastapi import HTTPException

from app.core.config import settings

COGNITIVE_SERVICES_SCOPE = "https://cognitiveservices.azure.com/.default"

_credential: TokenCredential | None = None


def uses_entra_auth() -> bool:
    return settings.azure_auth_mode.strip().lower() == "entra"


def entra_configured() -> bool:
    return bool(settings.azure_tenant_id.strip() and settings.azure_client_id.strip())


def get_azure_credential() -> TokenCredential:
    global _credential
    if _credential is not None:
        return _credential

    if not entra_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Entra ID auth requires AZURE_TENANT_ID and AZURE_CLIENT_ID "
                "(set AZURE_AUTH_MODE=entra)."
            ),
        )

    if settings.azure_client_secret.strip():
        _credential = ClientSecretCredential(
            tenant_id=settings.azure_tenant_id.strip(),
            client_id=settings.azure_client_id.strip(),
            client_secret=settings.azure_client_secret.strip(),
        )
    else:
        # Managed Identity (Azure hosting) or az login locally
        _credential = DefaultAzureCredential()

    return _credential


def get_bearer_token() -> str:
    credential = get_azure_credential()
    return credential.get_token(COGNITIVE_SERVICES_SCOPE).token


def get_di_credential() -> AzureKeyCredential | TokenCredential:
    if not settings.azure_di_endpoint.strip():
        raise HTTPException(
            status_code=503,
            detail="Azure Document Intelligence is not configured. Set AZURE_DI_ENDPOINT.",
        )

    if uses_entra_auth():
        return get_azure_credential()

    if not settings.azure_di_key.strip():
        raise HTTPException(
            status_code=503,
            detail="Set AZURE_DI_KEY or switch to AZURE_AUTH_MODE=entra.",
        )
    return AzureKeyCredential(settings.azure_di_key.strip())
