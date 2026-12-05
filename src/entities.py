from __future__ import annotations
from dataclasses import dataclass, field
import random
import names
import simpy

@dataclass
class Patient:
    env: simpy.Environment
    name: str
    arrival_time: int = 0
    ptype: int = 0
    waiting_time: float = 0
    total_time_spent: float = 0
    # logs: list[str] = []
    route: list[int] = field(default_factory=list)
    registration: Registration | None = None
    
    def __post_init__(self):
        self.env.process(self.register())
    
    def register(self):
        self.arrival_time = self.env.now
        yield self.env.process(self.registration.register_patient(self))
        print(self.route, self.env.now - self.arrival_time)
    
@dataclass 
class Doctor:
    env: simpy.Environment
    name: str
    pace: float = 1.0
    
@dataclass
class Registration:
    env: simpy.Environment
    def register_patient(self, patient: Patient):
        if patient.ptype == 1:
            patient.route = [1]
        yield self.env.timeout(10)
    
@dataclass
class WaitingArea:
    env: simpy.Environment   


@dataclass
class CasualtyWard:
    env: simpy.Environment
    name: str
    doctors: list[Doctor]
    service_time_params: tuple[float, float, float] = (1.5, 3.2, 5.0)  # (min, mode, max)
    open_time: float = 30.0  # doctors start at 08:00 (30 min after 07:30)
    resource: simpy.Resource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.Resource(self.env, capacity=len(self.doctors))

    def treat_patient(self, patient: Patient):
        enqueue_time = self.env.now

        # Doctors start work at 08:00 a.m.
        if self.env.now < self.open_time:
            yield self.env.timeout(self.open_time - self.env.now)

        with self.resource.request() as req:
            yield req
            patient.waiting_time += self.env.now - enqueue_time

            low, mode, high = self.service_time_params
            service_time = random.triangular(low, high, mode)
            yield self.env.timeout(service_time)

        patient.total_time_spent = self.env.now - patient.arrival_time
    
@dataclass
class XRayRoom:
    env: simpy.Environment
    def xray_patient(env, _patient):
        del env, _patient
        return 0
    
@dataclass
class PlasterRoom:
    env: simpy.Environment
    def plaster_patient(env, _patient):
        del env, _patient
        return 0
