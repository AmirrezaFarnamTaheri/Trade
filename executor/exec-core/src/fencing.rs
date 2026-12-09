//! External rollback-proof signed anchor freshness & off-DB authority_epoch fencing (C01-C03).

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct AnchorRecord {
    pub anchor_seq: u64,
    pub authority_epoch: u64,
    pub db_head_sha256: [u8; 32],
    pub signed_at_ms: i64,
    pub hmac_or_sig: [u8; 32],
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DbCustodyHead {
    pub db_seq: u64,
    pub authority_epoch: u64,
    pub head_sha256: [u8; 32],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum FencingVerdict {
    Fresh,
    StaleAnchorTooOld,
    InvalidClock,
    FutureDatedAnchor,
    AuthorityEpochRegression,
    AnchorDbMismatchCoRollback,
    InvalidSignature,
    MissingAnchor,
}

pub fn sign_anchor_payload(
    anchor_seq: u64,
    authority_epoch: u64,
    db_head_sha256: [u8; 32],
    signed_at_ms: i64,
    fencing_key: &[u8],
) -> [u8; 32] {
    let mut hasher = Sha256::new();
    hasher.update(b"TRADINGGYM-FENCE-V1:");
    hasher.update(anchor_seq.to_le_bytes());
    hasher.update(authority_epoch.to_le_bytes());
    hasher.update(db_head_sha256);
    hasher.update(signed_at_ms.to_le_bytes());
    hasher.update(fencing_key);
    hasher.finalize().into()
}

pub fn verify_anchor_and_fencing(
    external_anchor: Option<&AnchorRecord>,
    db_head: &DbCustodyHead,
    off_db_min_epoch: u64,
    now_ms: i64,
    max_anchor_age_ms: i64,
    fencing_key: &[u8],
) -> FencingVerdict {
    if db_head.authority_epoch < off_db_min_epoch {
        return FencingVerdict::AuthorityEpochRegression;
    }
    let Some(anchor) = external_anchor else {
        return FencingVerdict::MissingAnchor;
    };
    // An empty key makes the anchor digest publicly reproducible.
    if fencing_key.is_empty() {
        return FencingVerdict::InvalidSignature;
    }
    let expected_sig = sign_anchor_payload(
        anchor.anchor_seq,
        anchor.authority_epoch,
        anchor.db_head_sha256,
        anchor.signed_at_ms,
        fencing_key,
    );
    if anchor.hmac_or_sig != expected_sig {
        return FencingVerdict::InvalidSignature;
    }
    if anchor.authority_epoch != db_head.authority_epoch
        || anchor.db_head_sha256 != db_head.head_sha256
    {
        return FencingVerdict::AnchorDbMismatchCoRollback;
    }
    if now_ms < 0 || anchor.signed_at_ms < 0 || max_anchor_age_ms < 0 {
        return FencingVerdict::InvalidClock;
    }
    if anchor.signed_at_ms > now_ms {
        return FencingVerdict::FutureDatedAnchor;
    }
    // Both timestamps are nonnegative and ordered, so subtraction cannot overflow.
    if now_ms - anchor.signed_at_ms > max_anchor_age_ms {
        return FencingVerdict::StaleAnchorTooOld;
    }
    FencingVerdict::Fresh
}
