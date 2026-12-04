use exec_core::fencing::{
    sign_anchor_payload, verify_anchor_and_fencing, AnchorRecord, DbCustodyHead, FencingVerdict,
};
use exec_core::spot_lifecycle::{
    evaluate_cancel_transport, evaluate_spot_submission, verify_restricted_custody_acl,
    CancelAttempt, CancelDecision, CancelWireState, CredentialGeneration, ServiceIdentityAcl,
    SpotAdmissionVerdict,
};
use exec_core::stop_modes::{
    CustodyAuthorityState, CustodyOperatingMode, CustodyPosture, StopProgress, StopStage,
    StopStageError,
};

#[test]
fn disarmed_plus_emergency_cancel_never_grants_write_or_cancel_authority() {
    let mut posture = CustodyPosture::disarmed_initial(7);
    assert!(!posture.can_submit_entry());
    assert!(!posture.can_submit_protective_exit());
    assert!(!posture.can_dispatch_venue_cancel());

    posture = posture.apply_operating_mode(CustodyOperatingMode::EmergencyCancel);
    assert_eq!(posture.authority, CustodyAuthorityState::Disarmed);
    assert_eq!(posture.mode, CustodyOperatingMode::EmergencyCancel);
    assert!(!posture.can_submit_entry());
    assert!(!posture.can_submit_protective_exit());
    assert!(!posture.can_dispatch_venue_cancel());
}

#[test]
fn seven_stage_stop_progress_enforces_exact_monotonic_sequence() {
    let mut progress = StopProgress::initiate("stop-01", CustodyAuthorityState::Disarmed);
    assert!(progress.disarmed_during_stop);
    assert_eq!(
        progress.advance(StopStage::QueueDrained),
        Err(StopStageError::OutOfOrderStage)
    );
    for stage in [
        StopStage::LocalGateFrozen,
        StopStage::QueueDrained,
        StopStage::CancelDispatched,
        StopStage::ExchangeAcked,
        StopStage::FlatConfirmed,
        StopStage::ReconcileVerified,
    ] {
        assert!(progress.advance(stage).is_ok());
    }
    assert!(progress.is_complete());
    assert_eq!(
        progress.advance(StopStage::ReconcileVerified),
        Err(StopStageError::DuplicateStage)
    );
}

#[test]
fn external_anchor_detects_stale_co_rollback_and_epoch_regression() {
    let key = b"isolated-hardware-fencing-key";
    let head = DbCustodyHead {
        db_seq: 15,
        authority_epoch: 4,
        head_sha256: [0xAB; 32],
    };
    let anchor = AnchorRecord {
        anchor_seq: 15,
        authority_epoch: 4,
        db_head_sha256: [0xAB; 32],
        signed_at_ms: 1_000_000,
        hmac_or_sig: sign_anchor_payload(15, 4, [0xAB; 32], 1_000_000, key),
    };
    assert_eq!(
        verify_anchor_and_fencing(Some(&anchor), &head, 4, 1_005_000, 10_000, key),
        FencingVerdict::Fresh
    );
    assert_eq!(
        verify_anchor_and_fencing(Some(&anchor), &head, 4, 1_020_000, 10_000, key),
        FencingVerdict::StaleAnchorTooOld
    );
    assert_eq!(
        verify_anchor_and_fencing(Some(&anchor), &head, 5, 1_005_000, 10_000, key),
        FencingVerdict::AuthorityEpochRegression
    );
    let rolled_back_head = DbCustodyHead {
        db_seq: 14,
        authority_epoch: 4,
        head_sha256: [0x01; 32],
    };
    assert_eq!(
        verify_anchor_and_fencing(Some(&anchor), &rolled_back_head, 4, 1_005_000, 10_000, key),
        FencingVerdict::AnchorDbMismatchCoRollback
    );
}

#[test]
fn cancel_transport_exit_only_c07_reconcile_and_c13_rotation_acl() {
    let armed_normal = CustodyPosture {
        authority: CustodyAuthorityState::ArmedSpotOnly,
        mode: CustodyOperatingMode::NormalEntries,
        authority_epoch: 1,
    };
    let req_ok = CancelAttempt {
        order_id: "ord-1".to_string(),
        pinned_origin: "https://api.wallex.ir".to_string(),
        target_origin: "https://api.wallex.ir".to_string(),
        http_method: "DELETE".to_string(),
        wire_state: CancelWireState::BeforeFirstByte,
    };
    assert_eq!(
        evaluate_cancel_transport(armed_normal, &req_ok),
        CancelDecision::RetryAllowedAfterBeforeFirstByte
    );
    let req_after_byte = CancelAttempt {
        wire_state: CancelWireState::AfterFirstByte,
        ..req_ok.clone()
    };
    assert_eq!(
        evaluate_cancel_transport(armed_normal, &req_after_byte),
        CancelDecision::BlockDuplicateEnterReconcile
    );
    let req_bad_origin = CancelAttempt {
        target_origin: "https://evil.example".to_string(),
        ..req_ok
    };
    assert_eq!(
        evaluate_cancel_transport(armed_normal, &req_bad_origin),
        CancelDecision::RejectOriginMismatch
    );

    let armed_exit_only = armed_normal.apply_operating_mode(CustodyOperatingMode::ExitOnly);
    let (_, entry_verdict) = evaluate_spot_submission(armed_exit_only, true, 0, 100, false);
    assert_eq!(
        entry_verdict,
        SpotAdmissionVerdict::RejectedExitOnlyForEntry
    );
    let (_, exit_verdict) = evaluate_spot_submission(armed_exit_only, false, 40, 100, false);
    assert_eq!(exit_verdict, SpotAdmissionVerdict::AdmittedProtectiveExit);

    let (locked_posture, reconcile_verdict) =
        evaluate_spot_submission(armed_normal, false, 40, 100, true);
    assert_eq!(locked_posture.mode, CustodyOperatingMode::ReconcileLock);
    assert_eq!(
        reconcile_verdict,
        SpotAdmissionVerdict::RejectedReconcileLock
    );

    let mut creds = CredentialGeneration {
        active_generation: 1,
        revoked_generations: vec![],
    };
    assert!(creds.is_valid(1));
    let next_gen = creds.rotate();
    assert_eq!(next_gen, 2);
    assert!(!creds.is_valid(1));
    assert!(creds.is_valid(2));

    let good_acl = ServiceIdentityAcl {
        process_user_sid: "S-1-5-19".to_string(),
        restricted_service_sid: "S-1-5-80-123".to_string(),
        service_sid_enabled: true,
        interactive_logon_group_present: false,
    };
    assert!(verify_restricted_custody_acl(&good_acl, "S-1-5-80-123"));
    let bad_acl = ServiceIdentityAcl {
        interactive_logon_group_present: true,
        ..good_acl
    };
    assert!(!verify_restricted_custody_acl(&bad_acl, "S-1-5-80-123"));
}

fn armed_posture() -> CustodyPosture {
    CustodyPosture {
        authority: CustodyAuthorityState::ArmedSpotOnly,
        mode: CustodyOperatingMode::NormalEntries,
        authority_epoch: 4,
    }
}

fn cancel_attempt(wire_state: CancelWireState) -> CancelAttempt {
    CancelAttempt {
        order_id: "o-1".to_string(),
        pinned_origin: "wallex".to_string(),
        target_origin: "wallex".to_string(),
        http_method: "DELETE".to_string(),
        wire_state,
    }
}

#[test]
fn a_confirmed_exchange_cancel_is_terminal_and_never_dispatches_twice() {
    let posture = armed_posture();
    assert_eq!(
        evaluate_cancel_transport(posture, &cancel_attempt(CancelWireState::NotDispatched)),
        CancelDecision::DispatchDelete
    );
    assert_eq!(
        evaluate_cancel_transport(posture, &cancel_attempt(CancelWireState::ExchangeCancelled)),
        CancelDecision::TerminalNoDispatch,
        "a venue-confirmed cancel has no remaining dispatch and must not be re-sent"
    );
}

#[test]
fn an_unknown_cancel_or_send_outcome_stays_a_reconciliation_case() {
    let posture = armed_posture();
    for state in [
        CancelWireState::AfterFirstByte,
        CancelWireState::UnknownRequiresReconcile,
    ] {
        assert_eq!(
            evaluate_cancel_transport(posture, &cancel_attempt(state)),
            CancelDecision::BlockDuplicateEnterReconcile,
            "an unknown outcome blocks a duplicate and requires reconciliation"
        );
    }
    assert_eq!(
        evaluate_cancel_transport(posture, &cancel_attempt(CancelWireState::BeforeFirstByte)),
        CancelDecision::RetryAllowedAfterBeforeFirstByte
    );
    let mut disarmed = posture;
    disarmed.authority = CustodyAuthorityState::Disarmed;
    assert_eq!(
        evaluate_cancel_transport(disarmed, &cancel_attempt(CancelWireState::NotDispatched)),
        CancelDecision::RejectDisarmedOrHalted
    );
}
