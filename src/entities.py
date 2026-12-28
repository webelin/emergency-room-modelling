from __future__ import annotations
from dataclasses import dataclass, field
import random
import names
import simpy

from priorities import PriorityRule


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
    # only set for casualty wards: "CW1" or "CW2"
    ward: str | None = None
    
    def __str__(self):
        return f"Log - Station: {self.station}, Mode: {self.mode}, Timestamp: {round(self.timestamp, 2)}"


def service_intervals(logs: list[Log]):
    """Yield (station, start time, end time) for every service in a patient's logs.

    A patient is only ever at one station at a time, so logs alternate start, end, start, end, ...
    """
    for start_log, end_log in zip(logs[::2], logs[1::2]):
        yield start_log.station, start_log.timestamp, end_log.timestamp


def sample_service_time(low: float, mode: float, high: float) -> float:
    """Draw a triangular service time. Note: random.triangular expects (low, high, mode)."""
    return random.triangular(low, high, mode)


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
            0: self.register,
            1: self.get_treatment,
            2: self.get_xray,
            3: self.get_plaster,
        }
        return route_map[stop_nr]()

    def receive_service(self, station: str, service_time: float, ward: str | None = None):
        """Spend service_time at a station and log its start and end."""
        self.log_event(Log(station, "start", self.env.now, ward))
        yield self.env.timeout(service_time)
        self.log_event(Log(station, "end", self.env.now, ward))
        
    def print_info(self, station: str):
        if LOG_MODE >= 1:
            print(f"{self.name} starts {station} at {self.env.now}")
    
    # logs always consist of start and end pairs
    # defining the both start and end of a session, e.g. casualty ward
    # to calculate the waiting time, we subtract the time spent in treatment rooms
    # from the total time spent in the er
    def get_waiting_time(self):
        total_time = self.env.now - self.arrival_time
        for _, start, end in service_intervals(self.logs):
            total_time -= (end - start)

        return total_time

    def visited_treatment_room(self) -> bool:
        """Return True if the patient has finished a treatment (casualty ward, X-ray or plaster)."""
        return any(station != "Registration" for station, _, _ in service_intervals(self.logs))
        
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
class Station:
    """Base class of all stations: a number of places with one queue, sorted by a priority rule."""
    env: simpy.Environment
    priority_rule: PriorityRule = field(default_factory=PriorityRule, kw_only=True)
    resource: simpy.PriorityResource = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.resource = simpy.PriorityResource(self.env, capacity=self.get_capacity())

    def get_capacity(self) -> int:
        """Return how many patients can be served at the same time."""
        return 1

    def queue_priority(self, patient: Patient) -> float:
        # simpy serves the SMALLEST number first, so we turn the priority around
        return -self.priority_rule.priority(patient)

    def request_place(self, patient: Patient):
        """Put the patient into the queue."""
        request = self.resource.request(priority=self.queue_priority(patient))
        request.patient = patient
        return request

    def serve(self, patient: Patient, station_name: str, service_time: float, ward: str | None = None):
        """Serve the patient and update the queue right before the place gets free."""
        yield from patient.receive_service(station_name, service_time, ward)
        self.resort_queue()

    def resort_queue(self):
        """Sort the queue by the current priorities.

        simpy calculates the priority only once, when the request is made. Priorities can change
        while patients are waiting, so they have to be updated before the next patient is chosen.
        """
        for request in self.resource.queue:
            request.priority = self.queue_priority(request.patient)
            request.key = (request.priority, request.time, not request.preempt)
        self.resource.queue.sort(key=lambda request: request.key)


@dataclass
class Registration(Station):
    # 1 - cw, 2 - xray, 3 - plaster
    route_map = {
        1: [1, 2, 1],
        2: [1, 3],
        3: [1, 2, 3, 2, 1],
        4: [1]
    }

    def register_patient(self, patient: Patient):
        with self.request_place(patient) as req:
            yield req  # <-- ERST warten bis der Schalter frei ist!

            assigned_to_cw1 = random.randint(1, 10) <= 6  # <-- 1..6 = 60% CW1, 7..10 = 40% CW2
            er = patient.emergency_room
            patient.assigned_ward = er.cw1 if assigned_to_cw1 else er.cw2
            patient.route = self.route_map[patient.ptype]

            yield from self.serve(patient, "Registration", sample_service_time(0.2, 0.5, 1))
            if LOG_MODE >= 1:
                print(f"{patient.name} is assigned casualty warden {1 if assigned_to_cw1 else 2} and route {patient.route}")
    
@dataclass
class WaitingArea:
    env: simpy.Environment   


# Models a casualty ward (CW1 or CW2) with parallel doctors, an optional queue limit (Task 2),
# and counters for treated visits, redirected arrivals, and peak queue length.

@dataclass
class CasualtyWard(Station):
    name: str
    doctors: list[Doctor]
    service_time_params: tuple[float, float, float] = (1.5, 3.2, 5.0)  # (min, mode, max)
    queue_limit: int | None = None  # None = unbegrenzte Warteschlange (Baseline)
    patients_treated: int = field(default=0, init=False)
    redirected_count: int = field(default=0, init=False) #how many patients were redirected from CW2 to CW1
    max_queue_length: int = field(default=0, init=False)

    def get_capacity(self) -> int:
        return len(self.doctors)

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
        with self.request_place(patient) as req:
            self.max_queue_length = max(self.max_queue_length, len(self.resource.queue))
            yield req  # <-- ERST warten bis ein Arzt frei ist!
            self.patients_treated += 1
            service_time = sample_service_time(*self.service_time_params)
            yield from self.serve(patient, "Casualty Ward", service_time, ward=self.name)

    def __str__(self):
        return f"Casualty Ward {self.name} - Doctors: {[doc.name for doc in self.doctors]}, Service Time Params: {self.service_time_params}, Queue Limit: {self.queue_limit}"
    
@dataclass
class XRayRoom(Station):
    def get_capacity(self) -> int:
        return 2

    def xray_patient(self, patient: Patient):
        with self.request_place(patient) as req:
            yield req  # <-- ERST warten bis 1 der 2 Geräte frei ist!
            yield from self.serve(patient, "XRay", sample_service_time(2, 2.8, 4.1))
    
@dataclass
class PlasterRoom(Station):
    def plaster_patient(self, patient: Patient):
        with self.request_place(patient) as req:
            yield req  # <-- ERST warten bis das Gipszimmer frei ist!
            yield from self.serve(patient, "Plaster", sample_service_time(3, 3.8, 4.7))
