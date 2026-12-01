//! Orthogonal CustodyAuthorityState x CustodyOperatingMode & 7-stage STOP progress.

use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum CustodyAuthorityState {
    Disarmed,
    PaperOnly,
    ArmedSpotOnly,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum CustodyOperatingMode {
    PassiveObserve,
    NormalEntries,
    PauseEntries,
    ExitOnly,
    EmergencyCancel,
    Halted,
    ReconcileLock,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CustodyPosture {
    pub authority: CustodyAuthorityState,
    pub mode: CustodyOperatingMode,
    pub authority_epoch: u64,
}

impl CustodyPosture {
    pub const fn disarmed_initial(authority_epoch: u64) -> Self {
        Self {
            authority: CustodyAuthorityState::Disarmed,
            mode: CustodyOperatingMode::PassiveObserve,
            authority_epoch,
        }
    }

    pub const fn is_armed(self) -> bool {
        matches!(self.authority, CustodyAuthorityState::ArmedSpotOnly)
    }

    /// Disarmed + EmergencyCancel never grants implicit write or cancel authority.
    pub const fn can_submit_entry(self) -> bool {
        matches!(self.authority, CustodyAuthorityState::ArmedSpotOnly)
            && matches!(self.mode, CustodyOperatingMode::NormalEntries)
    }

    pub const fn can_submit_protective_exit(self) -> bool {
        matches!(self.authority, CustodyAuthorityState::ArmedSpotOnly)
            && matches!(
                self.mode,
                CustodyOperatingMode::NormalEntries
                    | CustodyOperatingMode::PauseEntries
                    | CustodyOperatingMode::ExitOnly
            )
    }

    pub const fn can_dispatch_venue_cancel(self) -> bool {
        matches!(self.authority, CustodyAuthorityState::ArmedSpotOnly)
            && !matches!(self.mode, CustodyOperatingMode::Halted)
    }

    /// Transitions may change operating mode via stop commands, never escalate authority.
    pub fn apply_operating_mode(self, next_mode: CustodyOperatingMode) -> Self {
        let next_rank = mode_severity(next_mode);
        let cur_rank = mode_severity(self.mode);
        let mode = if next_rank > cur_rank {
            next_mode
        } else {
            self.mode
        };
        Self {
            authority: self.authority,
            mode,
            authority_epoch: self.authority_epoch,
        }
    }
}

const fn mode_severity(mode: CustodyOperatingMode) -> u8 {
    match mode {
        CustodyOperatingMode::PassiveObserve => 0,
        CustodyOperatingMode::NormalEntries => 1,
        CustodyOperatingMode::PauseEntries => 2,
        CustodyOperatingMode::ExitOnly => 3,
        CustodyOperatingMode::EmergencyCancel => 4,
        CustodyOperatingMode::ReconcileLock => 5,
        CustodyOperatingMode::Halted => 6,
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[repr(u8)]
pub enum StopStage {
    Requested = 1,
    LocalGateFrozen = 2,
    QueueDrained = 3,
    CancelDispatched = 4,
    ExchangeAcked = 5,
    FlatConfirmed = 6,
    ReconcileVerified = 7,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StopProgress {
    pub stop_id: String,
    pub completed_stages: Vec<StopStage>,
    pub current_stage: StopStage,
    pub disarmed_during_stop: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StopStageError {
    OutOfOrderStage,
    DuplicateStage,
}

impl StopProgress {
    pub fn initiate(stop_id: impl Into<String>, authority: CustodyAuthorityState) -> Self {
        Self {
            stop_id: stop_id.into(),
            completed_stages: vec![StopStage::Requested],
            current_stage: StopStage::Requested,
            disarmed_during_stop: !matches!(authority, CustodyAuthorityState::ArmedSpotOnly),
        }
    }

    pub fn advance(&mut self, next: StopStage) -> Result<(), StopStageError> {
        if self.completed_stages.contains(&next) {
            return Err(StopStageError::DuplicateStage);
        }
        let expected = self.current_stage as u8 + 1;
        if next as u8 != expected {
            return Err(StopStageError::OutOfOrderStage);
        }
        self.completed_stages.push(next);
        self.current_stage = next;
        Ok(())
    }

    pub fn is_complete(&self) -> bool {
        self.current_stage == StopStage::ReconcileVerified && self.completed_stages.len() == 7
    }
}
