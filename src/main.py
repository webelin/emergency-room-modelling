import random
import simpy
from entities import *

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

er = EmergencyRoom(reg, waiting_area, cw1, cw2, xray, plaster_room)

patients = [
    Patient(env, "Justus Becker", ptype=2, route=[], emergency_room=er),
    # Patient(env, "Jakob Orlik", ptype=2, route=[], emergency_room=er),
    # Patient(env, "Elias Steininger", ptype=3, route=[], emergency_room=er),
]

env.run()
