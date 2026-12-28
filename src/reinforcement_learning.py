"""Experiment: a priority rule for Task 3 that is learned with reinforcement learning.

- State: what is known about a waiting patient and the current queues (see patient_features)
- Action: which waiting patient is served next, i.e. the one with the highest score of the policy
- Policy: a small neural network that gives every waiting patient a score
- Reward: minus the standard deviation of the overall treatment time, given at the end of a day

The reward belongs to a whole day, not to a single decision. The policy is therefore trained with
evolution strategies: try random changes of the weights in both directions, simulate some days with
them and move the weights towards the changes with the higher reward.
"""
from __future__ import annotations
from concurrent.futures import ProcessPoolExecutor
from typing import TYPE_CHECKING

import numpy as np

from analysis import total_times
from main import run_simulation
from priorities import PriorityRule

if TYPE_CHECKING:
    from entities import Patient

FEATURES = [
    "Time since arrival",
    "Waiting time so far",
    "Expected remaining service time",
    "Remaining stops",
    "Already treated",
    "Queue at CW1",
    "Queue at CW2",
    "Queue at X-ray",
    "Queue at plaster room",
]
HIDDEN_UNITS = 8
N_WEIGHTS = (len(FEATURES) + 1) * HIDDEN_UNITS + HIDDEN_UNITS

CASUALTY_WARD, XRAY, PLASTER = 1, 2, 3  # stops of a route, see Registration.route_map
XRAY_TIME = (2 + 2.8 + 4.1) / 3  # mean service times of the triangular distributions
PLASTER_TIME = (3 + 3.8 + 4.7) / 3


def patient_features(patient: Patient) -> list[float]:
    """Describe a waiting patient and the queues, scaled to values of roughly 0 to 1."""
    er = patient.emergency_room
    ward_time = sum(patient.assigned_ward.service_time_params) / 3
    service_times = {CASUALTY_WARD: ward_time, XRAY: XRAY_TIME, PLASTER: PLASTER_TIME}
    return [
        (patient.env.now - patient.arrival_time) / 30,
        patient.get_waiting_time() / 30,
        sum(service_times[stop] for stop in patient.route) / 15,
        len(patient.route) / 5,
        float(patient.visited_treatment_room()),
        *(len(station.resource.queue) / 10 for station in (er.cw1, er.cw2, er.xray_room, er.plaster_room)),
    ]


class LearnedRule(PriorityRule):
    """Prefer the patient with the highest score of a neural network with one hidden layer."""

    def __init__(self, weights: np.ndarray):
        self.weights = np.asarray(weights, dtype=float)
        n_hidden_weights = (len(FEATURES) + 1) * HIDDEN_UNITS
        self.hidden_weights = self.weights[:n_hidden_weights].reshape(HIDDEN_UNITS, len(FEATURES) + 1)
        self.output_weights = self.weights[n_hidden_weights:]

    def score(self, features: list[float]) -> float:
        hidden = np.tanh(self.hidden_weights @ np.array([*features, 1.0]))
        return float(self.output_weights @ hidden)

    def priority(self, patient: Patient) -> float:
        return self.score(patient_features(patient))


def day_reward(weights, seed, n_patients, arrival_rate) -> float:
    """Simulate one day with the policy and return its reward."""
    logs = run_simulation(n_patients, arrival_rate, seed=seed, priority_rule=LearnedRule(weights))
    return -np.std(total_times(logs), ddof=1)


def mean_rewards(pool, policies, seeds, n_patients, arrival_rate):
    """Return the mean reward of every policy. All policies are tested on the same days."""
    jobs = [(weights, seed, n_patients, arrival_rate) for weights in policies for seed in seeds]
    rewards = list(pool.map(day_reward, *zip(*jobs), chunksize=8))
    return np.reshape(rewards, (len(policies), len(seeds))).mean(axis=1)


def train(
    n_patients,
    arrival_rate,
    n_iterations=60,
    n_directions=16,
    days_per_policy=8,
    noise=0.1,
    learning_rate=0.05,
    first_training_seed=100_000,
    n_validation_days=200,
    validate_every=10,
    seed=0,
):
    """Train the policy. Return the best weights and the history as (iteration, validation std).

    The best weights are chosen with separate validation days, so that they are not just the ones
    that were lucky in training.
    """
    rng = np.random.default_rng(seed)
    weights = rng.normal(0, 0.3, N_WEIGHTS)
    momentum, squares = np.zeros(N_WEIGHTS), np.zeros(N_WEIGHTS)
    validation_seeds = range(first_training_seed - n_validation_days, first_training_seed)
    best_weights, best_reward, history = weights, -np.inf, []

    with ProcessPoolExecutor() as pool:
        for iteration in range(n_iterations + 1):
            if iteration % validate_every == 0:
                [reward] = mean_rewards(pool, [weights], validation_seeds, n_patients, arrival_rate)
                history.append((iteration, -reward))
                if reward > best_reward:
                    best_weights, best_reward = weights, reward

            # Test every random change in both directions on the same new days
            first_seed = first_training_seed + iteration * days_per_policy
            days = range(first_seed, first_seed + days_per_policy)
            changes = rng.normal(size=(n_directions, N_WEIGHTS))
            policies = [*(weights + noise * changes), *(weights - noise * changes)]
            rewards = mean_rewards(pool, policies, days, n_patients, arrival_rate)
            advantages = rewards[:n_directions] - rewards[n_directions:]
            gradient = advantages @ changes / (2 * noise * n_directions)

            # Adam: step size adapted to every weight
            momentum = 0.9 * momentum + 0.1 * gradient
            squares = 0.99 * squares + 0.01 * gradient**2
            step = momentum / (1 - 0.9 ** (iteration + 1))
            scale = np.sqrt(squares / (1 - 0.99 ** (iteration + 1))) + 1e-8
            weights = weights + learning_rate * step / scale

    return best_weights, history
