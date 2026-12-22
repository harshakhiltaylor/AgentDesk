-- AgentDesk schema. Safe to run more than once.

CREATE TABLE IF NOT EXISTS plans (
    name            text PRIMARY KEY,
    features        jsonb NOT NULL,          -- {"sso": true, ...}
    api_rate_limit  integer,                 -- calls per month; NULL = no limit set
    seats_limit     integer                  -- NULL = unlimited
);

CREATE TABLE IF NOT EXISTS feature_docs (
    feature      text PRIMARY KEY,
    name         text NOT NULL,
    description  text NOT NULL,
    setup        text NOT NULL,
    plans        text[] NOT NULL,
    note         text
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id       text PRIMARY KEY,
    name              text NOT NULL,
    email             text NOT NULL,
    company           text NOT NULL,
    industry          text,
    plan              text NOT NULL REFERENCES plans(name),
    seats             integer NOT NULL CHECK (seats >= 0),
    seats_used        integer NOT NULL CHECK (seats_used >= 0),
    account_status    text NOT NULL CHECK (account_status IN ('active', 'suspended', 'cancelled')),
    features_enabled  text[] NOT NULL DEFAULT '{}',
    mrr               numeric(12, 2) NOT NULL DEFAULT 0,
    created_at        date NOT NULL
);

CREATE TABLE IF NOT EXISTS contracts (
    contract_id            text PRIMARY KEY,
    customer_id            text NOT NULL UNIQUE REFERENCES customers(customer_id) ON DELETE CASCADE,
    plan                   text NOT NULL REFERENCES plans(name),
    start_date             date NOT NULL,
    end_date               date NOT NULL,
    sla_response_hours     integer NOT NULL CHECK (sla_response_hours > 0),
    included_features      text[] NOT NULL DEFAULT '{}',
    seats                  integer NOT NULL,
    special_terms          text,
    sla_violation_penalty  text
);

CREATE TABLE IF NOT EXISTS billing_history (
    invoice      text PRIMARY KEY,
    customer_id  text NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    date         date NOT NULL,
    amount       numeric(12, 2) NOT NULL,
    status       text NOT NULL
);
CREATE INDEX IF NOT EXISTS billing_by_customer ON billing_history (customer_id, date DESC);

CREATE TABLE IF NOT EXISTS support_tickets (
    ticket_id         text PRIMARY KEY,
    customer_id       text NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    contract_id       text REFERENCES contracts(contract_id) ON DELETE SET NULL,
    created_at        timestamp NOT NULL,
    issue             text NOT NULL,
    priority          text NOT NULL,
    status            text NOT NULL,
    last_response_at  timestamp
);
CREATE INDEX IF NOT EXISTS tickets_by_customer ON support_tickets (customer_id, created_at);

-- Written while the app runs. customer_id has no foreign key here, because a
-- caller can send an ID that does not exist and that case must still be recorded.
CREATE TABLE IF NOT EXISTS escalation_tickets (
    ticket_id   text PRIMARY KEY,
    reason      text NOT NULL,
    priority    text NOT NULL CHECK (priority IN ('P1', 'P2', 'P3')),
    team        text NOT NULL,
    status      text NOT NULL,
    context     jsonb NOT NULL DEFAULT '{}',
    created_at  timestamp NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_turns (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id  text NOT NULL,
    customer_id      text,
    query            text NOT NULL,
    response         text NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS turns_by_conversation ON conversation_turns (conversation_id, id DESC);

CREATE TABLE IF NOT EXISTS trace_events (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts       timestamptz NOT NULL DEFAULT now(),
    session  text NOT NULL,
    event    text NOT NULL,
    data     jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS events_by_session ON trace_events (session, id);
