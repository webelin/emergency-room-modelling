import simpy
from entities import *

env = simpy.Environment()

reg = Registration(env)
p = Patient(env, "Justus Becker", ptype=1, route=[], registration=reg)
# env.process(p.register())
env.run()






