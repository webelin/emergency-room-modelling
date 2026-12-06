from __future__ import annotations
from dataclasses import dataclass, field
import random
import names
import simpy
import random

@dataclass
class Patient:
    env: simpy.Environment
    name: str
    arrival_time: int = 0
    ptype: int = 0
    waiting_time: float = 0
    total_time_spent: float = 0
    logs: dict[str, float] = field(default_factory=dict)
    route: list[int] = field(default_factory=list)
    registration: Registration | None = None
    casualty_ward: CasualtyWard | None = None
    xray_room: XRayRoom | None = None
    plaster_room: PlasterRoom | None = None

    def __post_init__(self):
        self.env.process(self.register())
        self.env.process(self.get_treatment())
        self.env.process(self.get_xray())
        self.env.process(self.get_plaster())
    
    def register(self):
        self.arrival_time = self.env.now
        yield self.env.process(self.registration.register_patient(self))
        print(self.route, self.env.now - self.arrival_time)

    def get_treatment(self):
        yield self.env.process(self.casualty_ward.treat_patient(self, self.casualty_ward.doctors[0]))
        print(self.logs)

    def get_xray(self):
        yield self.env.process(self.xray_room.xray_patient(self))
        print(self.logs)

    def get_plaster(self):
        yield self.env.process(self.plaster_room.plaster_patient(self))
        print(self.logs)
    
    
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
        yield self.env.timeout(random.triangular(0.2, 1, 0.5))
    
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

        patient.logs["Casualty Ward"] = self.env.now - patient.arrival_time
    
@dataclass
class XRayRoom:
    env: simpy.Environment
    def xray_patient(self, patient: Patient):
        yield self.env.timeout(random.triangular(2, 4.1, 2.8))
        patient.logs["X-Ray Room"] = self.env.now - patient.arrival_time
    
@dataclass
class PlasterRoom:
    env: simpy.Environment
    def plaster_patient(self, patient: Patient):
        yield self.env.timeout(random.triangular(3, 4.7, 3.8))
        patient.logs["Plaster Room"] = self.env.now - patient.arrival_time
