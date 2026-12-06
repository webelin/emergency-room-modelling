import random
import simpy
from entities import *

random.seed(42)
env = simpy.Environment()

reg = Registration(env)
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

patients = [
    Patient(env, "Justus Becker", ptype=1, route=[], registration=reg),
    Patient(env, "Jakob Orlik", ptype=1, route=[], registration=reg),
    Patient(env, "Elias Steininger", ptype=1, route=[], registration=reg),
]


def send_to_ward(patient: Patient, ward: CasualtyWard):
    # Wait until registration (10 min) has finished, then enter the ward
    yield env.timeout(10)
    yield env.process(ward.treat_patient(patient))
    print(
        f"{patient.name:<17} | {ward.name} | "
        f"waiting_time = {patient.waiting_time:5.2f} min | "
        f"total_time_spent = {patient.total_time_spent:5.2f} min"
    )


for p in patients:
    env.process(send_to_ward(p, cw1))

env.run()
