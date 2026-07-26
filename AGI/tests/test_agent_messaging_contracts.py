import unittest
from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from Sophie.contracts.agent_messaging import (
    AGENT_MESSAGING_PROTOCOL_VERSION,
    AgentAddress,
    AgentCapability,
    AgentEnvelope,
    AgentManifest,
    AgentMessageKind,
    CapabilityTransport,
    DeliveryReceipt,
    DeliveryStatus,
)
from Sophie.ports.agent_messaging import AgentDirectoryPort, AgentTransportPort


class AgentMessagingContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sender = AgentAddress(owner_id="user-1", agent_id="desktop-assistant", device_id="mac-1")
        self.recipient = AgentAddress(owner_id="user-2", agent_id="travel-assistant", device_id="phone-1")

    def test_text_envelope_is_versioned_and_round_trips(self) -> None:
        envelope = AgentEnvelope(
            conversation_id="conversation-1",
            sender=self.sender,
            recipients=(self.recipient,),
            kind=AgentMessageKind.TEXT,
            idempotency_key="send-1",
            payload={"text": "你好"},
        )

        restored = AgentEnvelope.model_validate_json(envelope.model_dump_json())

        self.assertEqual(restored, envelope)
        self.assertEqual(restored.protocol_version, AGENT_MESSAGING_PROTOCOL_VERSION)
        self.assertIsNotNone(restored.created_at.tzinfo)

    def test_capability_messages_require_a_versioned_descriptor(self) -> None:
        with self.assertRaisesRegex(ValidationError, "capability descriptor"):
            AgentEnvelope(
                conversation_id="conversation-1",
                sender=self.sender,
                recipients=(self.recipient,),
                kind=AgentMessageKind.CAPABILITY_REQUEST,
                idempotency_key="invoke-1",
                payload={"city": "Shanghai"},
            )

        capability = AgentCapability(
            capability_uri="sophie://capabilities/weather",
            version="1.0.0",
            display_name="天气查询",
            transport=CapabilityTransport.MCP,
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        envelope = AgentEnvelope(
            conversation_id="conversation-1",
            sender=self.sender,
            recipients=(self.recipient,),
            kind=AgentMessageKind.CAPABILITY_REQUEST,
            idempotency_key="invoke-1",
            capability=capability,
            payload={"city": "Shanghai"},
        )

        self.assertEqual(envelope.capability, capability)

    def test_envelope_rejects_duplicates_naive_time_and_unknown_fields(self) -> None:
        with self.assertRaisesRegex(ValidationError, "recipients must be unique"):
            AgentEnvelope(
                conversation_id="conversation-1",
                sender=self.sender,
                recipients=(self.recipient, self.recipient),
                kind=AgentMessageKind.TEXT,
                idempotency_key="send-1",
            )

        with self.assertRaisesRegex(ValidationError, "timezone"):
            AgentEnvelope(
                conversation_id="conversation-1",
                sender=self.sender,
                recipients=(self.recipient,),
                kind=AgentMessageKind.TEXT,
                idempotency_key="send-2",
                created_at=datetime(2026, 7, 24),
            )

        with self.assertRaisesRegex(ValidationError, "Extra inputs"):
            AgentAddress(owner_id="user-1", agent_id="assistant", endpoint="https://example.com")

    def test_expiry_manifest_and_receipt_invariants(self) -> None:
        now = datetime.now(timezone.utc)
        with self.assertRaisesRegex(ValidationError, "later than"):
            AgentEnvelope(
                conversation_id="conversation-1",
                sender=self.sender,
                recipients=(self.recipient,),
                kind=AgentMessageKind.TEXT,
                idempotency_key="send-1",
                created_at=now,
                expires_at=now - timedelta(seconds=1),
            )

        capability = AgentCapability(
            capability_uri="sophie://capabilities/calendar",
            version="1",
            display_name="日历",
            transport=CapabilityTransport.LOCAL,
        )
        with self.assertRaisesRegex(ValidationError, "must be unique"):
            AgentManifest(
                address=self.sender,
                display_name="Sophie",
                capabilities=(capability, capability),
            )

        receipt = DeliveryReceipt(
            message_id="message-1",
            recipient=self.recipient,
            status=DeliveryStatus.DELIVERED,
        )
        self.assertEqual(receipt.status, DeliveryStatus.DELIVERED)

    def test_ports_accept_replaceable_adapters(self) -> None:
        manifest = AgentManifest(address=self.recipient, display_name="旅行助手")

        class Directory:
            def get(self, address):
                return manifest if address == self_address else None

        class Transport:
            def deliver(self, envelope):
                return tuple(
                    DeliveryReceipt(
                        message_id=envelope.message_id,
                        recipient=recipient,
                        status=DeliveryStatus.ACCEPTED,
                    )
                    for recipient in envelope.recipients
                )

        self_address = self.recipient
        self.assertIsInstance(Directory(), AgentDirectoryPort)
        self.assertIsInstance(Transport(), AgentTransportPort)


if __name__ == "__main__":
    unittest.main()
