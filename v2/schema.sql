CREATE TABLE sessions (
 venue VARCHAR, session_date DATE, open_min SMALLINT NOT NULL, close_min SMALLINT NOT NULL,
 is_open BOOLEAN NOT NULL, source_sha256 VARCHAR NOT NULL,
 PRIMARY KEY(venue,session_date), CHECK(NOT is_open OR open_min < close_min)
);
CREATE TABLE contracts (
 venue VARCHAR, symbol VARCHAR, session_date DATE, contract_id VARCHAR,
 kind VARCHAR NOT NULL CHECK(kind IN ('SPOT','FUT','CE','PE')),
 expiry DATE, strike_paise BIGINT, is_monthly BOOLEAN NOT NULL,
 lot_size INTEGER NOT NULL CHECK(lot_size>0), tick_paise INTEGER NOT NULL CHECK(tick_paise>0),
 known_min SMALLINT NOT NULL, last_min SMALLINT NOT NULL, source_sha256 VARCHAR NOT NULL,
 PRIMARY KEY(venue,symbol,session_date,contract_id),
 CHECK(known_min<=last_min AND last_min<1440),
 CHECK((kind='SPOT' AND expiry IS NULL) OR (kind<>'SPOT' AND expiry IS NOT NULL AND expiry>=session_date)),
 CHECK((kind IN ('CE','PE') AND strike_paise IS NOT NULL AND strike_paise>0) OR (kind IN ('SPOT','FUT') AND strike_paise IS NULL))
);
CREATE TABLE bars (
 venue VARCHAR, symbol VARCHAR, session_date DATE, contract_id VARCHAR,
 minute_ist SMALLINT CHECK(minute_ist BETWEEN 0 AND 1439),
 open_paise BIGINT NOT NULL, high_paise BIGINT NOT NULL,
 low_paise BIGINT NOT NULL, close_paise BIGINT NOT NULL,
 volume BIGINT CHECK(volume>=0), open_interest BIGINT CHECK(open_interest>=0),
 events INTEGER NOT NULL CHECK(events>0), source_sha256 VARCHAR NOT NULL,
 PRIMARY KEY(venue,symbol,session_date,contract_id,minute_ist),
 FOREIGN KEY(venue,symbol,session_date,contract_id) REFERENCES contracts(venue,symbol,session_date,contract_id),
 CHECK(low_paise>0 AND low_paise<=least(open_paise,close_paise) AND high_paise>=greatest(open_paise,close_paise))
);
CREATE TABLE fee_rules (
 schedule VARCHAR, venue VARCHAR, valid_from DATE, valid_until DATE NOT NULL,
 brokerage_paise BIGINT NOT NULL, brokerage_cap_paise BIGINT NOT NULL,
 brokerage_ppb BIGINT NOT NULL, stt_sell_ppb BIGINT NOT NULL,
 exchange_ppb BIGINT NOT NULL, gst_ppb BIGINT NOT NULL, sebi_ppb BIGINT NOT NULL, stamp_buy_ppb BIGINT NOT NULL,
 stt_unit_paise INTEGER NOT NULL, source VARCHAR NOT NULL,
 PRIMARY KEY(schedule,venue,valid_from), CHECK(valid_from<=valid_until AND stt_unit_paise>0)
);
