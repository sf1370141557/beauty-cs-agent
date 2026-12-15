# -*- coding: utf-8 -*-
"""src/config.py —— 读 config.yaml，路径转绝对，补 .env"""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _abs(p: str) -> str:
    path = Path(p)
    return str(path if path.is_absolute() else (ROOT / path).resolve())


def load_config(path: str | None = None) -> dict:
    cfg_path = Path(path) if path else ROOT / "config.yaml"
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    cfg["data"]["chroma_dir"] = _abs(cfg["data"]["chroma_dir"])
    # 模型路径：允许环境变量覆盖（换机器/换模型时不用改 yaml）
    if os.getenv("EMBED_PATH"):
        cfg["models"]["embed"] = os.getenv("EMBED_PATH")
    if os.getenv("RERANK_PATH"):
        cfg["models"]["rerank"] = os.getenv("RERANK_PATH")
    cfg["models"]["embed"] = _abs(cfg["models"]["embed"])
    cfg["data"]["demo_file"] = _abs(cfg["data"]["demo_file"])
    cfg["models"]["rerank"] = _abs(cfg["models"]["rerank"])
    cfg["eval"]["testset"] = _abs(cfg["eval"]["testset"])
    cfg["eval"]["output_dir"] = _abs(cfg["eval"]["output_dir"])
    return cfg


def pg_dsn() -> dict:
    return {
        "host": os.getenv("PGHOST", "localhost"),
        "port": os.getenv("PGPORT", "5432"),
        "dbname": os.getenv("PGDATABASE", "shop"),
        "user": os.getenv("PGUSER", "postgres"),
        "password": os.getenv("PGPASSWORD", ""),
    }


CFG = load_config()
