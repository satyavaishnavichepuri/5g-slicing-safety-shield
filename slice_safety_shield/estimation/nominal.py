"""Nominal (shield-side) model, fitted from logged clean telemetry.

The shield never uses the simulator's internal equations directly.  It uses
this structurally simpler model whose parameters are estimated from logs
(PC4 in h1-protocol.md):

  r_k      = eta_cqi_k * prb_bw * eff_nom_k             (Mbit/s per PRB)
  q'_k     = max(0, q_k + A_k * g_k * dt - r_k * n_k * dt)
  d_k      = q'_k / (r_k * n_k) + d0_k                  (seconds)

Unknown to the model: the per-slot hidden efficiency, intra-slot queueing,
HARQ jitter, device signalling overhead beyond a nominal value.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from ..config import Config


@dataclass
class NominalModel:
    eff_nom: list = field(default_factory=lambda: [0.9, 0.9, 0.9])
    eff_tol: float = 0.06                 # relative tolerance on eff_nom (covers hidden BLER range)
    eta_drift: float = 0.05               # assumption A5: max relative change of slice eta per slot
    level_lambda: float = 0.6             # EWMA factor of the arrival level used for one-step prediction
    d0_ms: list = field(default_factory=lambda: [1.5, 2.5, 5.5])
    growth: list = field(default_factory=lambda: [1.3, 1.15, 1.15])
    margin_s: list = field(default_factory=lambda: [0.0, 0.0, 0.0])
    overhead_prb: list = field(default_factory=lambda: [0.0, 0.0, 4.0])
    iso_factor: float = 1.0               # S-1 iso-overhead variant only
    fitted_from: str = "defaults"
    clean_mae_delay_ms: list = field(default_factory=lambda: [0.0, 0.0, 0.0])
    clean_p95_err_ms: list = field(default_factory=lambda: [0.0, 0.0, 0.0])

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2)

    @classmethod
    def load(cls, path: str | Path) -> "NominalModel":
        with open(path, "r", encoding="utf-8") as fh:
            return cls(**json.load(fh))

    # ----------------------------------------------------------------- model
    def required_prbs(self, cfg: Config, k: int, A_hi: float, q_hi: float, r_lo: float,
                      use_margin: bool = True) -> float:
        """Minimum PRBs so that the worst-case state satisfies slice k's delay and buffer SLA."""
        s = cfg.slices[k]
        dt = cfg.sim.dt
        A_next = max(A_hi, 0.0) * self.growth[k]
        total = max(q_hi, 0.0) + A_next * dt
        r = max(r_lo, 1e-6)
        dprime = s.delay_sla_ms / 1000.0 - self.d0_ms[k] / 1000.0 - (self.margin_s[k] if use_margin else 0.0)
        if dprime <= 0:
            return float("inf")
        n_delay = total / (r * (dprime + dt)) if total > 0 else 0.0
        n_buf = max(total - s.buffer_mbit, 0.0) / (r * dt)
        return max(n_delay, n_buf) + self.overhead_prb[k]

    def predict_delay_ms(self, cfg: Config, k: int, A: float, q: float, r: float, n: float) -> float:
        dt = cfg.sim.dt
        cap = max(n - self.overhead_prb[k], 1e-6) * max(r, 1e-6)
        qn = max(0.0, q + A * self.growth[k] * dt - cap * dt)
        return 1000.0 * qn / cap + self.d0_ms[k]
