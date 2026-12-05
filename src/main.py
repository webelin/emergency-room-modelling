import simpy
from entities import *

env = simpy.Environment()

reg = Registration(env)
cas = CasualtyWard(env, [Doctor(env, "Dr. Smith", pace=1), Doctor(env, "Dr. Jones", pace=2)])
xray = XRayRoom(env)
plaster = PlasterRoom(env)
p = Patient(env, "Justus Becker", ptype=1, route=[], registration=reg, casualty_ward=cas, xray_room=xray, plaster_room=plaster)
env.run()




