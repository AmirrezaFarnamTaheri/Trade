//! Version-separated isolated margin review v3 wire (`TGREVW03` / `TGREPLY3`),
//! strictly independent from spot `TGREVW02` and always refusing uncertified live margin authority.

use std::convert::TryInto;

pub const REQUEST_SIZE_V3: usize = 128;
pub const REPLY_SIZE_V3: usize = 64;
const REQUEST_MAGIC: [u8; 8] = *b"TGREVW03";
const REPLY_MAGIC: [u8; 8] = *b"TGREPLY3";

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct MarginRequestV3 {
    pub correlation: u64,
    pub client_id: String,
    pub isolated_collateral_usdt_quanta: u64,
    pub max_liability_usdt_quanta: u64,
    pub shock_999_4h_bps: u32,
    pub spot_stage_h_certified: bool,
    pub owner_margin_authorized: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct MarginReplyV3 {
    pub correlation: u64,
    pub admitted: bool,
    pub reason_code: u16,
    pub required_adr0009_buffer_bps: u32,
}

fn validate_client_id(client_id: &str) -> Result<(), &'static str> {
    if !client_id.is_empty()
        && client_id.len() <= 64
        && client_id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_')
    {
        Ok(())
    } else {
        Err("invalid v3 margin client_id")
    }
}

impl MarginRequestV3 {
    pub fn encode(&self) -> Result<[u8; REQUEST_SIZE_V3], &'static str> {
        validate_client_id(&self.client_id)?;
        let mut buf = [0_u8; REQUEST_SIZE_V3];
        buf[0..8].copy_from_slice(&REQUEST_MAGIC);
        buf[8..16].copy_from_slice(&self.correlation.to_le_bytes());
        buf[16..24].copy_from_slice(&self.isolated_collateral_usdt_quanta.to_le_bytes());
        buf[24..32].copy_from_slice(&self.max_liability_usdt_quanta.to_le_bytes());
        buf[32..36].copy_from_slice(&self.shock_999_4h_bps.to_le_bytes());
        buf[36] = u8::from(self.spot_stage_h_certified);
        buf[37] = u8::from(self.owner_margin_authorized);
        let id_bytes = self.client_id.as_bytes();
        buf[38] = id_bytes.len() as u8;
        buf[39..39 + id_bytes.len()].copy_from_slice(id_bytes);
        Ok(buf)
    }

    pub fn decode(raw: &[u8]) -> Result<Self, &'static str> {
        if raw.len() != REQUEST_SIZE_V3 || raw[0..8] != REQUEST_MAGIC {
            return Err("invalid v3 margin request magic or length");
        }
        let correlation = u64::from_le_bytes(raw[8..16].try_into().unwrap());
        let collateral = u64::from_le_bytes(raw[16..24].try_into().unwrap());
        let liability = u64::from_le_bytes(raw[24..32].try_into().unwrap());
        let shock = u32::from_le_bytes(raw[32..36].try_into().unwrap());
        let spot_certified = match raw[36] {
            0 => false,
            1 => true,
            _ => return Err("noncanonical v3 certified flag"),
        };
        let owner_authorized = match raw[37] {
            0 => false,
            1 => true,
            _ => return Err("noncanonical v3 owner flag"),
        };
        let id_len = usize::from(raw[38]);
        if id_len == 0 || id_len > 64 {
            return Err("invalid v3 client_id length");
        }
        if raw[39 + id_len..].iter().any(|&b| b != 0) {
            return Err("non-zero trailing padding in v3 margin frame");
        }
        let client_id =
            std::str::from_utf8(&raw[39..39 + id_len]).map_err(|_| "invalid utf8 client_id")?;
        validate_client_id(client_id)?;
        Ok(Self {
            correlation,
            client_id: client_id.to_string(),
            isolated_collateral_usdt_quanta: collateral,
            max_liability_usdt_quanta: liability,
            shock_999_4h_bps: shock,
            spot_stage_h_certified: spot_certified,
            owner_margin_authorized: owner_authorized,
        })
    }
}

impl MarginReplyV3 {
    pub fn encode_for(
        &self,
        request: &MarginRequestV3,
    ) -> Result<[u8; REPLY_SIZE_V3], &'static str> {
        if self.correlation != request.correlation {
            return Err("v3 margin reply correlation mismatch");
        }
        let mut buf = [0_u8; REPLY_SIZE_V3];
        buf[0..8].copy_from_slice(&REPLY_MAGIC);
        buf[8..16].copy_from_slice(&self.correlation.to_le_bytes());
        buf[16] = u8::from(self.admitted);
        buf[17..19].copy_from_slice(&self.reason_code.to_le_bytes());
        buf[19..23].copy_from_slice(&self.required_adr0009_buffer_bps.to_le_bytes());
        Ok(buf)
    }

    pub fn decode_for(raw: &[u8], request: &MarginRequestV3) -> Result<Self, &'static str> {
        if raw.len() != REPLY_SIZE_V3 || raw[0..8] != REPLY_MAGIC {
            return Err("invalid v3 margin reply magic or length");
        }
        let correlation = u64::from_le_bytes(raw[8..16].try_into().unwrap());
        if correlation != request.correlation {
            return Err("v3 margin reply correlation mismatch");
        }
        let admitted = match raw[16] {
            0 => false,
            1 => true,
            _ => return Err("noncanonical v3 admitted flag"),
        };
        if raw[23..].iter().any(|&b| b != 0) {
            return Err("non-zero trailing padding in v3 margin reply");
        }
        Ok(Self {
            correlation,
            admitted,
            reason_code: u16::from_le_bytes(raw[17..19].try_into().unwrap()),
            required_adr0009_buffer_bps: u32::from_le_bytes(raw[19..23].try_into().unwrap()),
        })
    }
}
