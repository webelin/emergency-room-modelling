import random
import simpy
from entities import *

random.seed(42)
env = simpy.Environment()

reg = Registration(env)
xray = XRayRoom(env)
plaster = PlasterRoom(env)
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

env.run()
