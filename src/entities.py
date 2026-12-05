from __future__ import annotations
from dataclasses import dataclass, field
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
    pace: float
    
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
    doctors: list[Doctor]
    def treat_patient(env, patient, doc):
        return 0
    
@dataclass
class XRayRoom:
    env: simpy.Environment
    def xray_patient(env, patient):
        return 0
    
@dataclass
class PlasterRoom:
    env: simpy.Environment
    def plaster_patient(env, patient):
        return 0