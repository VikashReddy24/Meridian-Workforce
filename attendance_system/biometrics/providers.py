from abc import ABC, abstractmethod
from dataclasses import dataclass
import uuid


@dataclass
class BiometricVerificationResult:
    verified: bool
    provider_name: str
    is_simulated: bool
    external_event_id: str
    message: str


class BiometricProviderError(Exception):
    """Raised when an external biometric hardware SDK or API fails."""


class BaseBiometricProvider(ABC):
    provider_name: str = "BaseProvider"
    is_simulated: bool = False

    @abstractmethod
    def verify(self, *, employee_id: str, external_subject_id: str, device_reference: str, modality: str, assertion_payload: dict) -> BiometricVerificationResult:
        """Verify biometric event via trusted device SDK or external vendor API."""


class SimulatedDevBiometricProvider(BaseBiometricProvider):
    """
    Development-only simulated provider.
    Clearly labeled as simulated so normal browsers/webcams are never misrepresented as fingerprint hardware.
    """

    provider_name = "SimulatedDevBiometricProvider"
    is_simulated = True

    def verify(self, *, employee_id: str, external_subject_id: str, device_reference: str, modality: str, assertion_payload: dict) -> BiometricVerificationResult:
        simulate_outcome = assertion_payload.get("simulate_outcome", "success")
        if simulate_outcome == "provider_error":
            raise BiometricProviderError("Simulated hardware timeout while contacting biometric terminal.")
        if simulate_outcome == "mismatch":
            return BiometricVerificationResult(
                verified=False,
                provider_name=self.provider_name,
                is_simulated=True,
                external_event_id=f"SIM-{uuid.uuid4().hex[:12].upper()}",
                message="SIMULATED: Biometric match rejected by mock terminal.",
            )
        return BiometricVerificationResult(
            verified=True,
            provider_name=self.provider_name,
            is_simulated=True,
            external_event_id=f"SIM-{uuid.uuid4().hex[:12].upper()}",
            message=f"SIMULATED: {modality} verification approved for development testing ({employee_id}).",
        )


class ExternalHardwareSDKProvider(BaseBiometricProvider):
    """
    Integration point for real physical fingerprint / face recognition vendor SDKs (e.g., ZKTeco, Suprema, Hikvision).
    Requires vendor gateway URL and signed webhook/SDK credentials configured on the server.
    """

    provider_name = "ExternalHardwareSDKProvider"
    is_simulated = False

    def verify(self, *, employee_id: str, external_subject_id: str, device_reference: str, modality: str, assertion_payload: dict) -> BiometricVerificationResult:
        signed_device_token = assertion_payload.get("device_assertion_token")
        if not signed_device_token:
            raise BiometricProviderError(
                "Hardware SDK verification requires a signed assertion token from a registered physical terminal."
            )
        # Integration hook: validate vendor HMAC/mTLS payload or query vendor SDK gateway here.
        raise BiometricProviderError(
            "External hardware SDK gateway is not configured in this environment. Connect a physical vendor SDK endpoint."
        )


def get_biometric_provider(device) -> BaseBiometricProvider:
    if device.is_simulated:
        return SimulatedDevBiometricProvider()
    return ExternalHardwareSDKProvider()
