from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    bot_token: str
    database_url: str
    admin_ids: str = ""
    owner_id: int | None = None
    official_contract: str | None = None
    solana_rpc_url: str = "https://api.mainnet-beta.solana.com"
    official_domains: str = "t.me,telegram.org"
    captcha_enabled: bool = True
    raid_join_threshold: int = 8
    raid_window_seconds: int = 30
    raid_lockdown_seconds: int = 300
    max_messages_per_10s: int = 6
    log_level: str = "INFO"

    @property
    def admins(self):
        ids = {int(x.strip()) for x in self.admin_ids.split(",") if x.strip().isdigit()}
        if self.owner_id:
            ids.add(self.owner_id)
        return ids

    @property
    def domains(self):
        return {x.strip().lower() for x in self.official_domains.split(",") if x.strip()}

settings = Settings()
