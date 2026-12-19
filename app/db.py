import asyncpg

pool_ref = None
SCHEMA = """
CREATE TABLE IF NOT EXISTS members(user_id BIGINT PRIMARY KEY, username TEXT, first_name TEXT, joined_at TIMESTAMPTZ DEFAULT now(), verified BOOLEAN DEFAULT FALSE, warnings INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS moderation_log(id BIGSERIAL PRIMARY KEY, actor_id BIGINT, target_id BIGINT, action TEXT NOT NULL, reason TEXT, created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports(id BIGSERIAL PRIMARY KEY, reporter_id BIGINT, target_id BIGINT, message_id BIGINT, reason TEXT, status TEXT DEFAULT 'open', created_at TIMESTAMPTZ DEFAULT now());
"""

async def init_db(url):
    global pool_ref
    pool_ref = await asyncpg.create_pool(url, min_size=1, max_size=5)
    async with pool_ref.acquire() as c:
        await c.execute(SCHEMA)

def pool():
    if pool_ref is None:
        raise RuntimeError("Database not initialized")
    return pool_ref

async def close_db():
    global pool_ref
    if pool_ref:
        await pool_ref.close()
        pool_ref = None

async def log_action(actor, target, action, reason=None):
    async with pool().acquire() as c:
        await c.execute(
            "INSERT INTO moderation_log(actor_id,target_id,action,reason) VALUES($1,$2,$3,$4)",
            actor, target, action, reason
        )

async def get_setting(key, default=None):
    async with pool().acquire() as c:
        r = await c.fetchrow("SELECT value FROM settings WHERE key=$1", key)
        return r["value"] if r else default

async def set_setting(key, value):
    async with pool().acquire() as c:
        await c.execute(
            "INSERT INTO settings(key,value) VALUES($1,$2) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",
            key, str(value)
        )
