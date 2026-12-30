"""Priority rules that decide which waiting patient is served next (Task 3).

To add a new rule, inherit from PriorityRule and override priority().
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from entities import Patient

# Stops of a route, see Registration.route_map in entities.py
CASUALTY_WARD, XRAY, PLASTER = 1, 2, 3

# Mean service times. The mean of a triangular distribution is (min + mode + max) / 3
XRAY_TIME = (2 + 2.8 + 4.1) / 3
PLASTER_TIME = (3 + 3.8 + 4.7) / 3


def expected_remaining_service_time(patient: Patient) -> float:
    """Return the mean service time of all stops the patient still has to visit, without waiting."""
    ward_time = sum(patient.assigned_ward.service_time_params) / 3
    service_times = {CASUALTY_WARD: ward_time, XRAY: XRAY_TIME, PLASTER: PLASTER_TIME}
    return sum(service_times[stop] for stop in patient.route)


class PriorityRule:
    """Base rule: every patient has the same priority, so it is first come, first served."""

    def priority(self, patient: Patient) -> float:
        """Return the patient's current priority. Higher = served earlier."""
        return 0


@dataclass
class TreatedAndAgingFirst(PriorityRule):
    """Prefer patients who were already treated and patients who have waited for long (by Elias)."""
    # +1 as soon as the patient has already been in a treatment room
    room_bonus: bool = True
    # +1 for every aging_time minutes the patient has already waited (None = no aging)
    aging_time: float | None = 30

    def priority(self, patient: Patient) -> float:
        priority = 1
        if self.room_bonus and patient.visited_treatment_room():
            priority += 1
        if self.aging_time is not None:
            priority += int(patient.get_waiting_time() // self.aging_time)
        return priority


class LongestWaitFirst(PriorityRule):
    """Prefer the patient who has waited the longest in total, over all stations (by Jakob)."""

    def priority(self, patient: Patient) -> float:
        return patient.get_waiting_time()


class LongestExpectedTotalFirst(PriorityRule):
    """Prefer the patient with the longest expected overall treatment time.

    This is the time since the arrival plus the expected remaining service time. The rule was
    written as a benchmark for the learned rule in rl_experiment.ipynb, which performs about the same.
    """

    def priority(self, patient: Patient) -> float:
        time_since_arrival = patient.env.now - patient.arrival_time
        return time_since_arrival + expected_remaining_service_time(patient)
