"""Build the same signed approval envelope required by the public API."""


def approve_bound(
    service,
    institution_id,
    transfer_id,
    approver_id,
    decision,
    reason,
    snapshot_id,
    correlation_id,
):
    envelope = service.build_approval_envelope(
        institution_id, transfer_id, snapshot_id, approver_id, decision.value, reason
    )
    return service.approve(
        institution_id,
        transfer_id,
        approver_id,
        decision,
        reason,
        snapshot_id,
        correlation_id,
        approval_digest=envelope["approval_digest"],
        approval_expires_at=envelope["expires_at"],
    )
