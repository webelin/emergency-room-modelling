import random
import simpy
import numpy

from entities import (
    CasualtyWard,
    Doctor,
    EmergencyRoom,
    Patient,
    PlasterRoom,
    Registration,
    WaitingArea,
    XRayRoom,
)
from priorities import PriorityRule


def patient_generator(
    env: simpy.Environment,
    er: EmergencyRoom,
    n_patients: int,
    arrival_rate: float,
    patients: list[Patient],
    use_random_names: bool = False,
    logs: list = [],
):
    """Create n_patients one after another with exponentially distributed interarrival times."""
    for i in range(n_patients):
        patient = Patient(
            env,
            f"{i}",
            ptype=numpy.random.choice(numpy.arange(1, 5), p=[0.35, 0.2, 0.05, 0.4]),
            route=[],
            emergency_room=er,
            general_logs=logs,
        )
        patients.append(patient)

        yield env.timeout(random.expovariate(arrival_rate))


def create_ward(
    env: simpy.Environment,
    name: str,
    service_time_params: tuple[float, float, float],
    priority_rule: PriorityRule,
    queue_limit: int | None = None,
) -> CasualtyWard:
    """Create a casualty ward with two doctors."""
    return CasualtyWard(
        env,
        name=name,
        doctors=[Doctor(env, f"{name}-Doc-{i}") for i in (1, 2)],
        service_time_params=service_time_params,
        queue_limit=queue_limit,
        priority_rule=priority_rule,
    )


def create_emergency_room(
    env: simpy.Environment,
    cw2_queue_limit: int | None = None,
    priority_rule: PriorityRule | None = None,
) -> EmergencyRoom:
    """Create all stations.

    Only CW2 receives the optional queue limit for Task 2. The optional priority rule for Task 3
    applies to all treatment rooms, registration is always first come, first served.
    """
    if priority_rule is None:
        priority_rule = PriorityRule()
    return EmergencyRoom(
        registration=Registration(env),
        waiting_area=WaitingArea(env),
        cw1=create_ward(env, "CW1", (1.5, 3.2, 5.0), priority_rule),
        cw2=create_ward(env, "CW2", (2.8, 4.1, 6.3), priority_rule, queue_limit=cw2_queue_limit),
        xray_room=XRayRoom(env, priority_rule=priority_rule),
        plaster_room=PlasterRoom(env, priority_rule=priority_rule),
    )


def run_simulation(
    n_patients: int,
    arrival_rate: float,
    silent: bool = True,
    cw2_queue_limit: int | None = None,
    seed: int | None = None,
    return_stats: bool = False,
    priority_rule: PriorityRule | None = None,
):
    if seed is not None:
        random.seed(seed)
        numpy.random.seed(seed)
    env = simpy.Environment()
    er = create_emergency_room(env, cw2_queue_limit, priority_rule)

    # Start the arrival process and run until all generated patients have left the system.
    logs = []
    patients = []
    env.process(patient_generator(env, er, n_patients, arrival_rate, patients, logs=logs))
    env.run()

    if not silent:
        print(f"Simulation finished at time {round((env.now + 7*60+30)//60)}:{round((env.now + 7*60+30)%60)}, processed {len(patients)} patients.")
        print(sorted([waiting_time for _, _, waiting_time, _ in logs]))

    # Optionally return redirection counts, visit counts, and peak queue lengths for Task 2 analysis.
    if return_stats:
        stats = {
            "redirected_to_cw1": er.cw2.redirected_count,
            "cw1_patients": er.cw1.patients_treated,
            "cw2_patients": er.cw2.patients_treated,
            "cw1_max_queue": er.cw1.max_queue_length,
            "cw2_max_queue": er.cw2.max_queue_length,
        }
        return logs, stats

    return logs
