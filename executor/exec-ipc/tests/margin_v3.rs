use exec_ipc::margin_v3::{MarginReplyV3, MarginRequestV3, REPLY_SIZE_V3, REQUEST_SIZE_V3};
use exec_ipc::review_v2::RequestV2;

#[test]
fn tgrevw03_roundtrips_and_never_decodes_spot_v2_or_noncanonical() {
    let req = MarginRequestV3 {
        correlation: 99123,
        client_id: "margin_short_btc_01".to_string(),
        isolated_collateral_usdt_quanta: 500_000_000,
        max_liability_usdt_quanta: 400_000_000,
        shock_999_4h_bps: 2500,
        spot_stage_h_certified: false,
        owner_margin_authorized: false,
    };
    let wire = req.encode().unwrap();
    assert_eq!(wire.len(), REQUEST_SIZE_V3);
    assert_eq!(&wire[0..8], b"TGREVW03");
    assert_eq!(MarginRequestV3::decode(&wire), Ok(req.clone()));

    // Spot RequestV2 must refuse TGREVW03 frames
    assert!(RequestV2::decode(&wire).is_err());

    // Tampered padding rejected
    let mut dirty = wire;
    dirty[REQUEST_SIZE_V3 - 1] = 1;
    assert!(MarginRequestV3::decode(&dirty).is_err());

    let reply = MarginReplyV3 {
        correlation: 99123,
        admitted: false,
        reason_code: 403,
        required_adr0009_buffer_bps: 5000,
    };
    let reply_wire = reply.encode_for(&req).unwrap();
    assert_eq!(reply_wire.len(), REPLY_SIZE_V3);
    assert_eq!(MarginReplyV3::decode_for(&reply_wire, &req), Ok(reply));
}
