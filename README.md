# TRONKEY GUARDIAN

Telegram moderation bot for The Riders. Python 3.12, aiogram 3, PostgreSQL, Docker and Railway.

## Features
- New-member welcome and emoji CAPTCHA.
- Anti-flood and repeated-message filtering.
- Unapproved link and unknown Solana-address filtering.
- Join-burst raid alerts.
- Admin warn, mute, ban, unban, lockdown and stats.
- Member reports and moderation audit log.
- Owner-only official contract and social-link configuration.
- Solana RPC lookup for standard SPL mint account fields.
- No wallet connection, private-key handling or trading.

## Important operational limits
- Run one replica only: polling, CAPTCHA, rate-limit and raid state are in memory.
- PostgreSQL is required. Redis is not wired into this release.
- CAPTCHA is a friction check, not protection against sophisticated bot farms.
- Raid detection alerts admins; it does not mass-ban.
- RPC lookup confirms an account/mint layout, not project ownership or token authenticity.
- Link filtering may have false positives; configure OFFICIAL_DOMAINS.
- Bot admin permissions: delete messages, restrict members, ban users, and receive chat-member updates.

## Setup
1. Create the bot with @BotFather.
2. Add it to your Telegram group and promote it to admin.
3. Set Railway variables: BOT_TOKEN, DATABASE_URL, ADMIN_IDS, OWNER_ID, OFFICIAL_DOMAINS.
4. Add a Railway PostgreSQL service and reference its DATABASE_URL.
5. Keep service replicas at one; deploy from this repository.
6. Test CAPTCHA, link filtering and moderation in a private group before public launch.

## Commands
/start /help /rules /links /contract /status /report
Admin: /warn /mute /ban /unban /lockdown /unlock /guardianstats
Owner: /setcontract /setlinks

Example:
`/setcontract YOUR_VERIFIED_SOLANA_MINT`
`/setlinks website=https://your-site.example x=https://x.com/yourhandle telegram=https://t.me/yourgroup`

Never put bot tokens or database credentials in GitHub. Configure secrets in Railway Variables. Publish a privacy notice and retention policy because the bot stores Telegram identifiers, reports and moderation events.

**THE STABLE IS PROTECTED.**
