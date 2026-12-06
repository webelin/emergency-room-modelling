from __future__ import annotations
from dataclasses import dataclass, field
import random
import names
import simpy
import random

@dataclass
class EmergencyRoom:
    registration: Registration
    waiting_area: WaitingArea
    cw1: CasualtyWard
    cw2: CasualtyWard
    xray_room: XRayRoom
    plaster_room: PlasterRoom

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
    emergency_room: EmergencyRoom | None = None
    assigned_ward: CasualtyWard | None = None
    
    def resolve_stop(self, stop_nr):
        route_map = {
            0: self.register(),
            1: self.get_treatment(),
            2: self.get_xray(),
            3: self.get_plaster()
        }
        return route_map[stop_nr]

    def __post_init__(self):
        self.route = [0] 
        self.env.process(self.start())
        
    def print_info(self, station: str):
        print(f"{self.name} starts {station} at {self.env.now}")
        
    def start(self):
        # make patients start queueing for registration at 30min earliest
        if self.env.now < 30:
            yield self.env.timeout(30-self.env.now)
           
        yield self.env.process(self.register())  
        for stop in self.route:
            yield self.env.process(self.resolve_stop(stop))
            self.route = self.route[1::]
            print(self.route)
    
    def register(self):
        self.print_info("register")
        self.arrival_time = self.env.now
        yield self.env.process(self.emergency_room.registration.register_patient(self))

    def get_treatment(self):
        self.print_info("ward")
        assert self.assigned_ward != None
        yield self.env.process(self.assigned_ward.treat_patient(self))
        print(self.logs)

    def get_xray(self):
        self.print_info("xray")
        yield self.env.process(self.xray_room.xray_patient(self))
        print(self.logs)

    def get_plaster(self):
        self.print_info("plaster")
        yield self.env.process(self.emergency_room.plaster_room.plaster_patient(self))
        print(self.logs)
        
    def __str__(self):
        return f"Patient {self.name} (Type {self.ptype}) - Arrival: {self.arrival_time}, Waiting: {self.waiting_time}, Total Time: {self.total_time_spent}, Logs: {self.logs}, Route: {self.route}, Assigned Ward: {self.assigned_ward}"
    
    
@dataclass 
class Doctor:
    env: simpy.Environment
    name: str
    pace: float = 1.0
    
@dataclass
class Registration:
    env: simpy.Environment
    # 1 - cw, 2 - xray, 3 - plaster
    route_map = {
        1: [1, 2, 1],
        2: [1, 3],
        3: [1, 2, 3, 2, 1],
        4: [1]
    }
    
    def register_patient(self, patient: Patient):
        x = random.randint(1, 10)
        if x < 6:
            patient.assigned_ward = patient.emergency_room.cw1
        else: 
            patient.assigned_ward = patient.emergency_room.cw2
            
        patient.route = self.route_map[patient.ptype]
        yield self.env.timeout(random.triangular(0.2, 1, 0.5))
        print(f"{patient.name} is assigned casualty warden {1 if x<6 else 2} and route {patient.route}")
    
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
        
    def __str__(self):
        return f"Casualty Ward {self.name} - Doctors: {[doc.name for doc in self.doctors]}, Service Time Params: {self.service_time_params}, Open Time: {self.open_time}"
    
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
