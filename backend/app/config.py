from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'pharmacy.db').as_posix()}")
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "dev-insecure-change-me-in-production")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
    ML_ARTIFACTS_DIR: str = os.getenv(
        "ML_ARTIFACTS_DIR",
        str((BASE_DIR.parent / "ml" / "artifacts").resolve()),
    )
    ML_PACKAGE_DIR: str = os.getenv(
        "ML_PACKAGE_DIR",
        str((BASE_DIR.parent / "ml").resolve()),
    )
    FRONTEND_DIST_DIR: str = os.getenv(
        "FRONTEND_DIST_DIR",
        str((BASE_DIR.parent / "frontend" / "dist").resolve()),
    )
    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS",
            "*",
        ).split(",")
        if o.strip()
    ]
    ENABLE_SCHEDULER: bool = os.getenv("ENABLE_SCHEDULER", "true").lower() in ("1", "true", "yes")
    AUTO_SEED_ON_STARTUP: bool = os.getenv("AUTO_SEED_ON_STARTUP", "true").lower() in ("1", "true", "yes")


settings = Settings()
