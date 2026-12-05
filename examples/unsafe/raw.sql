-- fictional
ALTER TABLE accounts ADD COLUMN plan text NOT NULL;
CREATE INDEX idx_accounts_plan ON accounts (plan);
