"""Security orchestration: per-slice admission (rate-limiting) decisions.

modes
  none         : never rate-limit
  ids_only     : rate-limit slice k when the IDS says P(attack) > 0.8
  corroborated : additionally require that the attack hypothesis holds across
                 the whole plausible set (A_lo > contract peak, i.e. offered
                 load above what policed legitimate traffic can produce) or
                 that the IDS is trusted AND A_lo exceeds 0.8 * peak.
URLLC is never rate-limited (its loss SLA makes rate-limiting a violation).
"""
from __future__ import annotations

import numpy as np

from ..config import Config, URLLC

RHO_LIMIT = 0.5


class SecurityOrchestrator:
    def __init__(self, cfg: Config, mode: str = "none"):
        self.cfg = cfg
        self.mode = mode

    def decide(self, reports: dict, st=None, ids_trusted: bool = True):
        K = len(self.cfg.slices)
        rho = np.ones(K)
        why = []
        if self.mode == "none":
            return rho, why
        ids = reports.get("ids")
        if ids is None or ids.missing:
            return rho, why
        p = np.asarray(ids.fields["p_attack"])
        peaks = np.array([s.contract_peak_mbps for s in self.cfg.slices])
        for k in range(K):
            if k == URLLC or p[k] <= 0.8:
                continue
            if self.mode == "ids_only":
                rho[k] = RHO_LIMIT
                why.append(f"{self.cfg.slices[k].name}: IDS alert p={p[k]:.2f}")
            elif st is not None:
                A_lo = st.A[k, 0]
                if A_lo > peaks[k] or (ids_trusted and A_lo > 0.8 * peaks[k]):
                    rho[k] = RHO_LIMIT
                    why.append(f"{self.cfg.slices[k].name}: IDS alert corroborated (A_lo={A_lo:.1f} Mbps)")
                else:
                    why.append(f"{self.cfg.slices[k].name}: IDS alert NOT corroborated by plausible load set")
        return rho, why
