import random
import simpy
import scipy
import numpy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from entities import *
n_patients = 250
arrival_rate = 0.3


random.seed(42)
env = simpy.Environment()



reg = Registration(env)
waiting_area = WaitingArea(env)
xray = XRayRoom(env)
plaster_room = PlasterRoom(env)
cw1 = CasualtyWard(
    env,
    name="CW1",
    doctors=[Doctor(env, "CW1-Doc-1"), Doctor(env, "CW1-Doc-2")],
    service_time_params=(1.5, 3.2, 5.0),
)
cw2 = CasualtyWard(
    env,
    name="CW2",
    doctors=[Doctor(env, "CW2-Doc-1"), Doctor(env, "CW2-Doc-2")],
    service_time_params=(2.8, 4.1, 6.3),
)

logs = []

er = EmergencyRoom(reg, waiting_area, cw1, cw2, xray, plaster_room)

#patients = [
    #Patient(env, "Justus Becker", ptype=3, route=[], emergency_room=er),
    # Patient(env, "Jakob Orlik", ptype=2, route=[], emergency_room=er),
    # Patient(env, "Elias Steininger", ptype=3, route=[], emergency_room=er),
#]

def patient_generator(env:simpy.Environment, er: EmergencyRoom, n_patients: int, arrival_rate : float, patients: list[Patient], use_random_names: bool = False):
    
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

def run_simulation(n_patients: int, arrival_rate: float):
    random.seed(42)
    env = simpy.Environment()

    reg = Registration(env)
    waiting_area = WaitingArea(env)
    xray = XRayRoom(env)
    plaster_room = PlasterRoom(env)
    cw1 = CasualtyWard(
        env,
        name="CW1",
        doctors=[Doctor(env, "CW1-Doc-1"), Doctor(env, "CW1-Doc-2")],
        service_time_params=(1.5, 3.2, 5.0),
    )
    cw2 = CasualtyWard(
        env,
        name="CW2",
        doctors=[Doctor(env, "CW2-Doc-1"), Doctor(env, "CW2-Doc-2")],
        service_time_params=(2.8, 4.1, 6.3),
    )

    logs = []

    er = EmergencyRoom(reg, waiting_area, cw1, cw2, xray, plaster_room)

    patients = []
    env.process(patient_generator(env, er, n_patients, arrival_rate, patients))
    env.run()

    return patients, logs

