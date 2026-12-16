from __future__ import annotations
from dataclasses import dataclass, field
import random
import names
import simpy


# 0 - no additional logs
# 1 - more details
# 2 - movement of every patient
LOG_MODE = 0

@dataclass
class EmergencyRoom:
    registration: Registration
    waiting_area: WaitingArea
    cw1: CasualtyWard
    cw2: CasualtyWard
    xray_room: XRayRoom
    plaster_room: PlasterRoom
    
# the class log is used to unify the logs stored in the patient, which keep track of the patients stop:
# example log: {station: "casualty ward", mode: "start", timestamp: 34.92}
@dataclass
class Log:
    station: str
    # mode start or end
    mode: str
    timestamp: float
    
    def __str__(self):
        return f"Log - Station: {self.station}, Mode: {self.mode}, Timestamp: {round(self.timestamp, 2)}"

@dataclass
class Patient:
    env: simpy.Environment
    name: str
    arrival_time: float = 0
    ptype: int = 0
    waiting_time: float = 0
    total_time_spent: float = 0
    logs: list[Log] = field(default_factory=list)
    route: list[int] = field(default_factory=list)
    emergency_room: EmergencyRoom | None = None
    assigned_ward: CasualtyWard | None = None
    general_logs: list = field(default_factory=list)

    def __post_init__(self):
        self.route = [0] 
        self.env.process(self.start())
        
    def log_event(self, log: Log):
        self.logs.append(log)
        if LOG_MODE >= 1:
            print(log)
    
    def resolve_stop(self, stop_nr):
        route_map = {
            0: self.register(),
            1: self.get_treatment(),
            2: self.get_xray(),
            3: self.get_plaster()
        }
        return route_map[stop_nr]
        
    def print_info(self, station: str):
        if LOG_MODE >= 1:
            print(f"{self.name} starts {station} at {self.env.now}")
    
    # logs always consist of start and end pairs
    # defining the both start and end of a session, e.g. casualty ward
    # to calculate the waiting time, we subtract the time spent in treatment rooms
    # from the total time spent in the er
    def get_waiting_time(self):
        total_time = self.env.now - self.arrival_time
        start_logs = list(filter(lambda x: x.mode == 'start', self.logs))
        end_logs = list(filter(lambda x: x.mode == 'end', self.logs))
        for starting_log in start_logs:
            end = list(filter(lambda x: x.station == starting_log.station, end_logs))[0]
            total_time -= (end.timestamp - starting_log.timestamp)
            end_logs.remove(end)
                
        return total_time
        
    def start(self):
        self.arrival_time = self.env.now
        yield self.env.process(self.register())  
        
        # executes the patients route step by step
        # make patients start queueing for registration at 30min earliest
        # patients can't register before that, DON'T implement this anywhere else
        if self.env.now < 30:
            yield self.env.timeout(30-self.env.now)
            
        for stop in self.route:
            yield self.env.process(self.resolve_stop(stop))
            self.route = self.route[1::]
            
        self.waiting_time = self.get_waiting_time()
        self.total_time_spent = self.env.now - self.arrival_time
        self.general_logs.append([f"{self.ptype}", self.logs, self.waiting_time, self.total_time_spent])
        if LOG_MODE >= 1:
            print(f"{self.name} was waiting for {self.waiting_time} minutes")
        
    
    def register(self):
        yield self.env.process(self.emergency_room.registration.register_patient(self))

    # Send the patient to their assigned casualty ward.
    # For Task 2: if the patient is assigned to CW2 and CW2's queue has reached its limit,
    # redirect this visit to CW1 without permanently overwriting assigned_ward.
    def get_treatment(self):
        assert self.assigned_ward != None
        assert self.emergency_room != None
        target_ward = self.assigned_ward

        # Task 2: Wenn CW2-Warteschlange voll ist, Patient zu CW1 umleiten
        if target_ward == self.emergency_room.cw2 and target_ward.is_queue_full():
            target_ward.redirected_count += 1
            target_ward = self.emergency_room.cw1
            if LOG_MODE >= 1:
                print(f"{self.name} redirected from CW2 to CW1 at {self.env.now}")

        yield self.env.process(target_ward.treat_patient(self))


    def get_xray(self):
        yield self.env.process(self.emergency_room.xray_room.xray_patient(self))

    def get_plaster(self):
        yield self.env.process(self.emergency_room.plaster_room.plaster_patient(self))
        
    def __str__(self):
        return f"Patient {self.name} (Type {self.ptype}) - Arrival: {self.arrival_time}, Waiting: {self.waiting_time}, Total Time: {self.total_time_spent}, Route: {self.route}, Assigned Ward: {self.assigned_ward}"
    
    
@dataclass 
class Doctor:
    env: simpy.Environment
    name: str
    pace: float = 1.0
    
@dataclass
class Registration:
    env: simpy.Environment
    resource: simpy.Resource = field(init=False, repr=False)
    # 1 - cw, 2 - xray, 3 - plaster
    route_map = {
        1: [1, 2, 1],
        2: [1, 3],
        3: [1, 2, 3, 2, 1],
        4: [1]
    }

    def __post_init__(self) -> None:
        self.resource = simpy.Resource(self.env, capacity=1)


    def register_patient(self, patient: Patient):
        with self.resource.request() as req:
            yield req  # <-- ERST warten bis der Schalter frei ist!
            patient.log_event(Log("Registration", "start", self.env.now))

            x = random.randint(1, 10)

            if x <= 6:  # <-- 1..6 = 60% CW1, 7..10 = 40% CW2
                patient.assigned_ward = patient.emergency_room.cw1
            else:
                patient.assigned_ward = patient.emergency_room.cw2
            patient.route = self.route_map[patient.ptype]
            yield self.env.timeout(random.triangular(0.2, 1, 0.5))
            patient.log_event(Log("Registration", "end", self.env.now))
            if LOG_MODE >= 1:
                print(f"{patient.name} is assigned casualty warden {1 if x <= 6 else 2} and route {patient.route}")
    
@dataclass
class WaitingArea:
    env: simpy.Environment   


# Models a casualty ward (CW1 or CW2) with parallel doctors, an optional queue limit (Task 2),
# and counters for treated visits, redirected arrivals, and peak queue length.

@dataclass
class CasualtyWard:
    env: simpy.Environment
    name: str
    doctors: list[Doctor]
    service_time_params: tuple[float, float, float] = (1.5, 3.2, 5.0)  # (min, mode, max)
    open_time: float = 30.0  # doctors start at 08:00 (30 min after 07:30)
    queue_limit: int | None = None  # None = unbegrenzte Warteschlange (Baseline)
    resource: simpy.Resource = field(init=False, repr=False)
    patients_treated: int = field(default=0, init=False)
    redirected_count: int = field(default=0, init=False) #how many patients were redirected from CW2 to CW1
    max_queue_length: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.resource = simpy.Resource(self.env, capacity=len(self.doctors))


    #geändert für aufgabe 2: 
    # Return True if all doctors are currently busy and the waiting queue has reached queue_limit.
    # Checking resource.count >= capacity ensures limit=0 still uses free doctors before redirecting.
    def is_queue_full(self) -> bool:
        if self.queue_limit is None:
            return False
        return self.resource.count >= self.resource.capacity and len(self.resource.queue) >= self.queue_limit
    
    # Request a free doctor, record peak queue length before waiting, sample triangular service time,
    # and log exact start/end timestamps so queueing time is excluded from treatment duration.
    def treat_patient(self, patient: Patient):
        with self.resource.request() as req:
            if len(self.resource.queue) > self.max_queue_length:
                self.max_queue_length = len(self.resource.queue)
            yield req  # <-- ERST warten bis ein Arzt frei ist!
            self.patients_treated += 1
            patient.log_event(Log("Casualty Ward", "start", self.env.now))
            low, mode, high = self.service_time_params
            service_time = random.triangular(low, high, mode)
            yield self.env.timeout(service_time)
            patient.log_event(Log("Casualty Ward", "end", self.env.now))

    def __str__(self):
        return f"Casualty Ward {self.name} - Doctors: {[doc.name for doc in self.doctors]}, Service Time Params: {self.service_time_params}, Open Time: {self.open_time}, Queue Limit: {self.queue_limit}"
    
@dataclass
class XRayRoom:
    env: simpy.Environment
    resource: simpy.Resource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.Resource(self.env, capacity=2)

    def xray_patient(self, patient: Patient):
        with self.resource.request() as req:
            yield req  # <-- ERST warten bis 1 der 2 Geräte frei ist!
            patient.log_event(Log("XRay", "start", self.env.now))
            yield self.env.timeout(random.triangular(2, 4.1, 2.8))
            patient.log_event(Log("XRay", "end", self.env.now))
    
@dataclass
class PlasterRoom:
    env: simpy.Environment
    resource: simpy.Resource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.Resource(self.env, capacity=1)

    def plaster_patient(self, patient: Patient):
        with self.resource.request() as req:
            yield req  # <-- ERST warten bis das Gipszimmer frei ist!
            patient.log_event(Log("Plaster", "start", self.env.now))
            yield self.env.timeout(random.triangular(3, 4.7, 3.8))
            patient.log_event(Log("Plaster", "end", self.env.now))
