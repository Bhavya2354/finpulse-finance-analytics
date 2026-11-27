from dataclasses import dataclass
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def load_local_env() -> None:
    """Load simple KEY=VALUE entries from the repo .env without overriding shell vars."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value[:1] == value[-1:] and value.startswith(("'", '"')):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Paths:
    root: Path = ROOT
    database_override: Path | None = None
    output_override: Path | None = None

    @property
    def raw(self) -> Path:
        return self.root / "data" / "raw"

    @property
    def output(self) -> Path:
        if self.output_override is None:
            return self.root / "output"
        return self.output_override if self.output_override.is_absolute() else self.root / self.output_override

    @property
    def sql(self) -> Path:
        return self.root / "sql"

    @property
    def database(self) -> Path:
        configured = self.database_override or (Path(os.environ["FINPULSE_DB_PATH"]) if os.getenv("FINPULSE_DB_PATH") else None)
        if configured is None:
            return self.output / "finpulse.duckdb"
        return configured if configured.is_absolute() else self.root / configured
