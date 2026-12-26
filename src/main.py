import random
import simpy
import numpy
from statistics import mean, pstdev
from entities import *
n_patients = 250
arrival_rate = 0.3

def patient_generator(env:simpy.Environment, er: EmergencyRoom, n_patients: int, arrival_rate : float, patients: list[Patient], use_random_names: bool = False, logs: list = []):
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

def run_simulation(
    n_patients: int,
    arrival_rate: float,
    silent: bool = True,
    use_ai: bool = True,
    seed: int = 42,
):
    random.seed(seed)
    numpy.random.seed(seed)
    env = simpy.Environment()

    priority_policy = WaitingTimeAI() if use_ai else None
    reg = Registration(env, priority_policy=priority_policy)
    waiting_area = WaitingArea(env)
    xray = XRayRoom(env, priority_policy=priority_policy)
    plaster_room = PlasterRoom(env, priority_policy=priority_policy)
    cw1 = CasualtyWard(
        env,
        name="CW1",
        doctors=[Doctor(env, "CW1-Doc-1"), Doctor(env, "CW1-Doc-2")],
        service_time_params=(1.5, 3.2, 5.0),
        priority_policy=priority_policy,
    )
    cw2 = CasualtyWard(
        env,
        name="CW2",
        doctors=[Doctor(env, "CW2-Doc-1"), Doctor(env, "CW2-Doc-2")],
        service_time_params=(2.8, 4.1, 6.3),
        priority_policy=priority_policy,
    )

    logs = []

    er = EmergencyRoom(reg, waiting_area, cw1, cw2, xray, plaster_room)

    patients = []
    env.process(patient_generator(env, er, n_patients, arrival_rate, patients, logs=logs))
    env.run()
        
    if not silent:
        print(f"Simulation finished at time {round((env.now + 7*60+30)//60)}:{round((env.now + 7*60+30)%60)}, processed {len(patients)} patients.")
        waiting_times = [waiting_time for _, _, waiting_time, _ in logs]
        print(f"Waiting-time policy: {'Longest waiting first' if use_ai else 'FIFO'}")
        print(f"Mean waiting time: {mean(waiting_times):.2f} min")
        print(f"Waiting-time standard deviation: {pstdev(waiting_times):.2f} min")
    
    return logs


if __name__ == "__main__":
    run_simulation(n_patients, arrival_rate, silent=False)

