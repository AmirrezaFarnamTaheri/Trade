//! Spot custody lifecycle C01-C15 contracts: fixed-origin DELETE cancel, ExitOnly, C07 reconcile, C13 rotation/ACL.

use crate::stop_modes::{CustodyOperatingMode, CustodyPosture};
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum CancelWireState {
    NotDispatched,
    BeforeFirstByte,
    AfterFirstByte,
    ExchangeCancelled,
    UnknownRequiresReconcile,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CancelAttempt {
    pub order_id: String,
    pub pinned_origin: String,
    pub target_origin: String,
    pub http_method: String,
    pub wire_state: CancelWireState,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum CancelDecision {
    DispatchDelete,
    /// The venue already confirmed the cancel: there is nothing left to dispatch.
    TerminalNoDispatch,
    RejectOriginMismatch,
    RejectNonDeleteMethod,
    RejectDisarmedOrHalted,
    RetryAllowedAfterBeforeFirstByte,
    BlockDuplicateEnterReconcile,
}

pub fn evaluate_cancel_transport(posture: CustodyPosture, req: &CancelAttempt) -> CancelDecision {
    if !posture.can_dispatch_venue_cancel() {
        return CancelDecision::RejectDisarmedOrHalted;
    }
    if req.pinned_origin != req.target_origin {
        return CancelDecision::RejectOriginMismatch;
    }
    if req.http_method != "DELETE" {
        return CancelDecision::RejectNonDeleteMethod;
    }
    match req.wire_state {
        CancelWireState::NotDispatched => CancelDecision::DispatchDelete,
        CancelWireState::BeforeFirstByte => CancelDecision::RetryAllowedAfterBeforeFirstByte,
        CancelWireState::AfterFirstByte | CancelWireState::UnknownRequiresReconcile => {
            CancelDecision::BlockDuplicateEnterReconcile
        }
        CancelWireState::ExchangeCancelled => CancelDecision::TerminalNoDispatch,
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SpotAdmissionVerdict {
    AdmittedEntry,
    AdmittedProtectiveExit,
    RejectedDisarmed,
    RejectedExitOnlyForEntry,
    RejectedOverPositionExit,
    RejectedReconcileLock,
}

/// Evaluate spot submission under ExitOnly / C07 ReconcileLock / held inventory bounds (C04, C07).
pub fn evaluate_spot_submission(
    posture: CustodyPosture,
    is_entry_increase: bool,
    requested_exit_quanta: u64,
    held_unencumbered_quanta: u64,
    external_unknown_order_detected: bool,
) -> (CustodyPosture, SpotAdmissionVerdict) {
    if external_unknown_order_detected {
        let locked = posture.apply_operating_mode(CustodyOperatingMode::ReconcileLock);
        return (locked, SpotAdmissionVerdict::RejectedReconcileLock);
    }
    if matches!(posture.mode, CustodyOperatingMode::ReconcileLock) {
        return (posture, SpotAdmissionVerdict::RejectedReconcileLock);
    }
    if is_entry_increase {
        if !posture.is_armed() {
            return (posture, SpotAdmissionVerdict::RejectedDisarmed);
        }
        if !posture.can_submit_entry() {
            return (posture, SpotAdmissionVerdict::RejectedExitOnlyForEntry);
        }
        return (posture, SpotAdmissionVerdict::AdmittedEntry);
    }
    if !posture.can_submit_protective_exit() {
        return (posture, SpotAdmissionVerdict::RejectedDisarmed);
    }
    if requested_exit_quanta == 0 || requested_exit_quanta > held_unencumbered_quanta {
        return (posture, SpotAdmissionVerdict::RejectedOverPositionExit);
    }
    (posture, SpotAdmissionVerdict::AdmittedProtectiveExit)
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CredentialGeneration {
    pub active_generation: u64,
    pub revoked_generations: Vec<u64>,
}

impl CredentialGeneration {
    pub fn rotate(&mut self) -> u64 {
        self.revoked_generations.push(self.active_generation);
        self.active_generation += 1;
        self.active_generation
    }

    pub fn is_valid(&self, presented_generation: u64) -> bool {
        presented_generation == self.active_generation
            && !self.revoked_generations.contains(&presented_generation)
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ServiceIdentityAcl {
    pub process_user_sid: String,
    pub restricted_service_sid: String,
    pub service_sid_enabled: bool,
    pub interactive_logon_group_present: bool,
}

pub fn verify_restricted_custody_acl(acl: &ServiceIdentityAcl, expected_service_sid: &str) -> bool {
    acl.process_user_sid == "S-1-5-19"
        && acl.restricted_service_sid == expected_service_sid
        && acl.service_sid_enabled
        && !acl.interactive_logon_group_present
}
