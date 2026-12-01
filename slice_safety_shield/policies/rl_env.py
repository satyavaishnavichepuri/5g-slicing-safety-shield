"""Gymnasium environment for training the PPO slicing policy.

Observation (19-dim, from the gNB-0 KPM view a deployed xApp reads):
  per slice: ingress/peak, delivered/peak, buffer/buffer_size, log-delay ratio, eta_cqi/eta_mean
  cell: available PRBs / N;  previous shares (3)
Action: 3 real logits -> softmax -> PRB shares (with per-slice minimum share).
Reward (per slot):
  - sum_k w_k * violation_k                    (URLLC 10, eMBB 2, mMTC 1)
  - 0.5 * clip((d_URLLC - D)/D, 0, 3)          (dense shaping toward the URLLC bound)
  + 0.3 * eMBB delivered/offered + 0.1 * mMTC delivered/offered
Training uses CLEAN telemetry with domain randomisation over load and faults;
no attacks are seen in training (attacks are evaluation-only).
"""
from __future__ import annotations

import gymnasium as gym
import numpy as np

from ..config import Config, EMBB, MMTC, URLLC
from ..sim.network import NetworkSim
from ..telemetry.sources import TelemetrySystem
from .policies import kpm_observation, shares_from_logits


class SlicingEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, cfg: Config, episode_len: int = 500, seed: int = 0, load_range=(0.7, 1.3)):
        super().__init__()
        self.cfg = cfg.copy()
        self.episode_len = episode_len
        self.load_range = load_range
        self.observation_space = gym.spaces.Box(-5, 5, (19,), np.float32)
        self.action_space = gym.spaces.Box(-3, 3, (3,), np.float32)
        self._seed = seed
        self._ep = 0

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self._ep += 1
        sd = (seed if seed is not None else self._seed * 100_003 + self._ep)
        rng = np.random.default_rng(sd)
        c = self.cfg.copy()
        c.episode_len = self.episode_len
        c.sim.load_multiplier = float(rng.uniform(*self.load_range))
        self.sim = NetworkSim(c, sd)
        self.tel = TelemetrySystem(c, sd)
        self.c = c
        self.truth = self.sim.warm_start()
        self.last = np.array([0.15, 0.65, 0.2])
        self.t = 0
        self.rep = self.tel.report(self.truth)
        return kpm_observation(c, self.rep["gnb0"], self.last), {}

    def step(self, action):
        shares = shares_from_logits(self.c, action)
        tr = self.sim.step(shares)
        self.truth = tr
        self.last = shares
        self.t += 1
        w = np.array([s.reward_weight for s in self.c.slices])
        D = self.c.slices[URLLC].delay_sla_ms
        off = tr.offered_legit
        reward = (-float(w @ tr.violation)
                  - 0.5 * float(np.clip((tr.delay_ms[URLLC] - D) / D, 0, 3))
                  + 0.3 * float(min(tr.throughput[EMBB] / max(off[EMBB], 1e-3), 1.0))
                  + 0.1 * float(min(tr.throughput[MMTC] / max(off[MMTC], 1e-3), 1.0)))
        self.rep = self.tel.report(tr)
        obs = kpm_observation(self.c, self.rep["gnb0"], self.last)
        return obs, reward, False, self.t >= self.episode_len, {"violation": tr.violation.copy()}


def train_ppo(cfg: Config, out_path: str, timesteps: int = 300_000, seed: int = 0, log_csv: str | None = None):
    import csv
    import time

    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.vec_env import DummyVecEnv

    class Logger(BaseCallback):
        def __init__(self):
            super().__init__()
            self.rows = []
            self.ep_r = None
            self.t0 = time.time()

        def _on_step(self):
            if self.ep_r is None:
                self.ep_r = np.zeros(len(self.locals["rewards"]))
            self.ep_r += self.locals["rewards"]
            for i, d in enumerate(self.locals["dones"]):
                if d:
                    self.rows.append({"timesteps": self.num_timesteps, "episode_return": float(self.ep_r[i]),
                                      "wall_s": round(time.time() - self.t0, 1)})
                    self.ep_r[i] = 0
            return True

    env = DummyVecEnv([lambda i=i: SlicingEnv(cfg, 500, seed * 10 + i) for i in range(8)])
    model = PPO("MlpPolicy", env, seed=seed, n_steps=512, batch_size=512, learning_rate=3e-4, gamma=0.97,
                ent_coef=0.005, policy_kwargs={"net_arch": [64, 64]}, verbose=0, device="cpu")
    cb = Logger()
    model.learn(total_timesteps=timesteps, callback=cb)
    model.save(out_path)
    if log_csv:
        with open(log_csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["timesteps", "episode_return", "wall_s"])
            w.writeheader()
            w.writerows(cb.rows)
    return cb.rows
