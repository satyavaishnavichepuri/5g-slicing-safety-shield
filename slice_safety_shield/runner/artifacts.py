"""Loading of trained / calibrated artefacts (cached per process)."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from ..estimation.kpm_filter import KPMFilter
from ..estimation.nominal import NominalModel
from ..security.ids import LogReg

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = Path(os.environ.get("SLICE_SAFETY_SHIELD_MODELS", ROOT / "models"))


class FaultModelWrapper:
    def __init__(self, lr: LogReg):
        self.lr = lr

    def predict_proba(self, x):
        return self.lr.predict_proba(x)


@lru_cache(maxsize=None)
def nominal() -> NominalModel:
    p = MODEL_DIR / "nominal.json"
    return NominalModel.load(p) if p.exists() else NominalModel()


@lru_cache(maxsize=None)
def iso_factor() -> float:
    p = MODEL_DIR / "iso.json"
    if p.exists():
        return float(json.loads(p.read_text())["iso_factor"])
    return 1.0


@lru_cache(maxsize=None)
def ids_model(name: str = "ids_central.json"):
    p = MODEL_DIR / name
    return LogReg.from_dict(json.loads(p.read_text())) if p.exists() else None


@lru_cache(maxsize=None)
def fault_model():
    p = MODEL_DIR / "fault_predictor.json"
    return FaultModelWrapper(LogReg.from_dict(json.loads(p.read_text()))) if p.exists() else None


def kpm_filter():
    p = MODEL_DIR / "kpm_filter.pt"
    return KPMFilter.load(p) if p.exists() else None


def ppo_path() -> str | None:
    p = MODEL_DIR / "ppo_slicing.zip"
    return str(p) if p.exists() else None
