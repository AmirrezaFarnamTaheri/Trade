use exec_core::fencing::{
    sign_anchor_payload, verify_anchor_and_fencing, AnchorRecord, DbCustodyHead, FencingVerdict,
};

#[test]
fn empty_fencing_key_cannot_authenticate_an_anchor() {
    let head = DbCustodyHead {
        db_seq: 15,
        authority_epoch: 4,
        head_sha256: [0xAB; 32],
    };
    let key = b"";
    let anchor = AnchorRecord {
        anchor_seq: 15,
        authority_epoch: 4,
        db_head_sha256: head.head_sha256,
        signed_at_ms: 1_000,
        hmac_or_sig: sign_anchor_payload(15, 4, head.head_sha256, 1_000, key),
    };
    assert_eq!(
        verify_anchor_and_fencing(Some(&anchor), &head, 4, 1_001, 100, key),
        FencingVerdict::InvalidSignature
    );
}
