from __future__ import annotations
from dataclasses import dataclass, field
import random
import names
import simpy


# 0 - no additional logs
# 1 - more details
# 2 - movement of every patient
LOG_MODE = 2

# priority rules (every patient starts with priority 1, higher = served earlier)
# +1 as soon as the patient has already been in a treatment room
ROOM_BONUS = True
# +1 for every AGING_TIME minutes the patient is already in the emergency room (None = no aging)
AGING_TIME = 30

# simpy sorts a PriorityResource queue only once, when the request is made.
# for aging we recalculate the priorities of all waiting patients and sort again.
# this is called right before a place gets free, so the next patient is chosen with the current priorities
def resort_queue(resource: simpy.PriorityResource, station: str):
    for req in resource.queue:
        req.priority = req.patient.update_priority(station)
        req.key = (req.priority, req.time, not req.preempt)
    resource.queue.sort(key=lambda req: req.key)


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
    arrival_time: int = 0
    ptype: int = 0
    priority: int = 1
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
        if LOG_MODE == 2:
            print(log)
    
    def resolve_stop(self, stop_nr):
        route_map = {
            0: self.register,
            1: self.get_treatment,
            2: self.get_xray,
            3: self.get_plaster
        }
        # only creates the generator that is actually needed
        return route_map[stop_nr]()
        
    def print_info(self, station: str):
        print(f"{self.name} starts {station} at {self.env.now}")

    # True if the patient already finished a treatment room (cw, xray or plaster)
    def visited_room(self) -> bool:
        return any(log.mode == "end" and log.station != "Registration" for log in self.logs)

    # this is the ONLY place where the priority is calculated
    def update_priority(self, station: str) -> int:
        old_priority = self.priority
        self.priority = 1
        if ROOM_BONUS and self.visited_room():
            self.priority += 1
        if AGING_TIME is not None:
            self.priority += int((self.get_waiting_time()) // AGING_TIME)
        if LOG_MODE >= 1 and self.priority != old_priority:
            print(f"{self.name} has priority {self.priority} in queue {station} at {round(self.env.now, 2)}")
        # simpy serves the SMALLEST number first, so we turn the priority around
        return -self.priority
    
    # logs always consist of start and end pairs
    # defining the both start and end of a session, e.g. casualty ward
    # to calculate the waiting time, we subtract the time spent in treatment rooms
    # from the total time spent in the er
    def get_waiting_time(self):
        total_time = self.env.now - self.arrival_time
        i = 0
        while i < len(self.logs):
            total_time -= (self.logs[i+1].timestamp - self.logs[i].timestamp)
            i+=2
            
        return total_time
        
    def start(self):
        # make patients start queueing for registration at 30min earliest
        # patients can't register before that, DON'T implement this anywhere else
        if self.env.now < 30:
            yield self.env.timeout(30-self.env.now)
           
        yield self.env.process(self.register())  
        # executes the patients route step by step
        for stop in self.route:
            yield self.env.process(self.resolve_stop(stop))
            self.route = self.route[1::]
        self.waiting_time = self.get_waiting_time()
        self.total_time_spent = self.env.now - self.arrival_time
        self.general_logs.append([str(self.ptype), self.logs, self.waiting_time, self.total_time_spent])
        print(f"{self.name} was waiting for {self.waiting_time} minutes")
        
    
    def register(self):
        self.print_info("register")
        self.arrival_time = self.env.now
        yield self.env.process(self.emergency_room.registration.register_patient(self))

    def get_treatment(self):
        self.print_info("ward")
        assert self.assigned_ward != None
        yield self.env.process(self.assigned_ward.treat_patient(self))

    def get_xray(self):
        self.print_info("xray")
        yield self.env.process(self.emergency_room.xray_room.xray_patient(self))

    def get_plaster(self):
        self.print_info("plaster")
        yield self.env.process(self.emergency_room.plaster_room.plaster_patient(self))
        
    def __str__(self):
        return f"Patient {self.name} (Type {self.ptype}) - Arrival: {self.arrival_time}, Waiting: {self.waiting_time}, Total Time: {self.total_time_spent}, Route: {self.route}, Assigned Ward: {self.assigned_ward}, Priority: {self.priority}" 
    
@dataclass 
class Doctor:
    env: simpy.Environment
    name: str
    pace: float = 1.0
    
@dataclass
class Registration:
    env: simpy.Environment
    resource: simpy.PriorityResource = field(init=False, repr=False)
    # 1 - cw, 2 - xray, 3 - plaster
    route_map = {
        1: [1, 2, 1],
        2: [1, 3],
        3: [1, 2, 3, 2, 1],
        4: [1]
    }

    def __post_init__(self) -> None:
        self.resource = simpy.PriorityResource(self.env, capacity=1)


    def register_patient(self, patient: Patient):
        with self.resource.request() as req:
            req.patient = patient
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
            print(f"{patient.name} is assigned casualty warden {1 if x <= 6 else 2} and route {patient.route}")
    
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
    resource: simpy.PriorityResource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.PriorityResource(self.env, capacity=len(self.doctors))

    def treat_patient(self, patient: Patient):
        priority = patient.update_priority("Casualty Ward")
        with self.resource.request(priority=priority) as req:
            req.patient = patient
            yield req  # <-- ERST warten bis ein Arzt frei ist!
            patient.log_event(Log("Casualty Ward", "start", self.env.now))
            low, mode, high = self.service_time_params
            service_time = random.triangular(low, high, mode)
            yield self.env.timeout(service_time)
            resort_queue(self.resource, "Casualty Ward")  # <-- sort the queue again before the next patient is served

            patient.log_event(Log("Casualty Ward", "end", self.env.now))
        
    def __str__(self):
        return f"Casualty Ward {self.name} - Doctors: {[doc.name for doc in self.doctors]}, Service Time Params: {self.service_time_params}, Open Time: {self.open_time}"
    
@dataclass
class XRayRoom:
    env: simpy.Environment
    resource: simpy.PriorityResource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.PriorityResource(self.env, capacity=2)

    def xray_patient(self, patient: Patient):
        priority = patient.update_priority("XRay")
        with self.resource.request(priority=priority) as req:
            req.patient = patient
            yield req  # <-- ERST warten bis 1 der 2 Geräte frei ist!
            patient.log_event(Log("XRay", "start", self.env.now))
            yield self.env.timeout(random.triangular(2, 4.1, 2.8))
            resort_queue(self.resource, "XRay")  # <-- sort the queue again before the next patient is served
            patient.log_event(Log("XRay", "end", self.env.now))
    
@dataclass
class PlasterRoom:
    env: simpy.Environment
    resource: simpy.PriorityResource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.PriorityResource(self.env, capacity=1)

    def plaster_patient(self, patient: Patient):
        priority = patient.update_priority("Plaster")
        with self.resource.request(priority=priority) as req:
            req.patient = patient
            yield req  # <-- ERST warten bis das Gipszimmer frei ist!
            patient.log_event(Log("Plaster", "start", self.env.now))
            yield self.env.timeout(random.triangular(3, 4.7, 3.8))
            resort_queue(self.resource, "Plaster")  # <-- sort the queue again before the next patient is served
            patient.log_event(Log("Plaster", "end", self.env.now))
