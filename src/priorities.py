"""Priority rules that decide which waiting patient is served next (Task 3).

To add a new rule, inherit from PriorityRule and override priority().
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from entities import Patient


class PriorityRule:
    """Base rule: every patient has the same priority, so it is first come, first served."""
    # True: priorities are updated while patients wait. False: they are fixed when joining a queue
    update_while_waiting = True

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


@dataclass
class LongestWaitFirst(PriorityRule):
    """Prefer the patient who has waited the longest in total, over all stations (by Jakob)."""
    # Jakob's version only counts the waiting time up to the moment the patient joins the queue
    update_while_waiting: bool = True

    def priority(self, patient: Patient) -> float:
        return patient.get_waiting_time()
