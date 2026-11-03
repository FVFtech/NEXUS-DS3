CREATE TABLE IF NOT EXISTS legal_entities (
  entity_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS accounts (
  account_id TEXT PRIMARY KEY,
  entity_id TEXT REFERENCES legal_entities(entity_id),
  owner TEXT NOT NULL,
  asset TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ledger_journal (
  entry_id TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  counterparty_id TEXT,
  entry_type TEXT NOT NULL,
  asset TEXT NOT NULL,
  amount NUMERIC(28, 8) NOT NULL,
  reference_id TEXT NOT NULL,
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS balances (
  account_id TEXT NOT NULL,
  asset TEXT NOT NULL,
  available NUMERIC(28, 8) NOT NULL DEFAULT 0,
  held NUMERIC(28, 8) NOT NULL DEFAULT 0,
  settled NUMERIC(28, 8) NOT NULL DEFAULT 0,
  PRIMARY KEY (account_id, asset)
);

CREATE TABLE IF NOT EXISTS transfer_intents (
  intent_id TEXT PRIMARY KEY,
  source_account_id TEXT NOT NULL,
  destination_account_id TEXT NOT NULL,
  asset TEXT NOT NULL,
  amount NUMERIC(28, 8) NOT NULL,
  rail_preference TEXT NOT NULL,
  memo TEXT,
  jurisdiction TEXT NOT NULL,
  state TEXT NOT NULL,
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS policy_decisions (
  decision_id TEXT PRIMARY KEY,
  intent_id TEXT NOT NULL,
  decision TEXT NOT NULL,
  rail_hint TEXT NOT NULL,
  reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
