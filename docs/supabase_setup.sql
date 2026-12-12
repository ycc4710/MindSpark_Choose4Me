-- Run once in Supabase: Dashboard -> SQL Editor -> New query -> paste -> Run.
create table if not exists polls (
  poll_id    text primary key,
  result_id  text not null unique,
  brief      text not null,
  products   text not null,
  created_at timestamptz not null default now()
);
create table if not exists comments (
  id         bigint generated always as identity primary key,
  poll_id    text not null references polls(poll_id) on delete cascade,
  payload    text not null,
  created_at timestamptz not null default now()
);
create table if not exists submissions (
  poll_id  text not null references polls(poll_id) on delete cascade,
  voter_id text not null,
  primary key (poll_id, voter_id)
);
create index if not exists comments_poll_idx on comments(poll_id);

-- Row Level Security on, with no policies: the public (anon/publishable) key can read nothing.
-- Only the app's secret key, kept in Streamlit Secrets, can read and write.
alter table polls       enable row level security;
alter table comments    enable row level security;
alter table submissions enable row level security;
