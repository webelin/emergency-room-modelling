from __future__ import annotations
import simpy 
import statistics
from dataclasses import dataclass
import random
import names

wait_times = []

@dataclass
class Patient:
    env: simpy.Environment
    room: Room | None = None
    complexity_of_treatment: int = 0
    name: str = None
    # wait_time: float = 0
    
    def __post_init__(self):
        if self.name == None: 
            self.name = names.get_full_name()
            
        if self.complexity_of_treatment == 0:
            self.complexity_of_treatment = random.randrange(10)
        print("Initialised Patient:", self)
    
    def __str__(self):
        return (f"Patient: {self.name}, Complexity of treatment: {self.complexity_of_treatment}")
    
    def enter(self):
        print(f"{self.name} has entered the room")
        entering_time = self.env.now 
        yield self.env.process(room.get_medical_help(self))
        wait_times.append(self.env.now - entering_time)

@dataclass
class Doctor(object):
    env: simpy.Env
    name: str = None
    pace: float = 0
    
    def __post_init__(self):
        if self.name == None: 
            self.name = names.get_full_name()
            
        if self.pace == 0:
            self.pace = random.randint(1,10)/10
            
    def __repr__(self):
        return (f"Doctor: {self.name}, Pace: {self.pace}")

@dataclass
class Room(object):
    env: simpy.Env
    doctors: list[Doctor]
    patients: list[Patient] = None
    
    def __post_init__(self):
        self.available_doctors = simpy.Store(env)
        self.available_doctors.items = self.doctors
    
    def get_medical_help(self, patient):
        arrival = self.env.now
        doc = yield self.available_doctors.get()
        print(f"{patient.name} gets help by {doc.name} at {self.env.now}")
        #patient.wait_time = self.env.now - arrival
        wait_times.append(self.env.now - arrival)
        yield self.env.timeout(patient.complexity_of_treatment * random.randrange(10) * doc.pace)
        yield self.available_doctors.put(doc)
    
    def get_info(self):
        print(f"Doctors: {self.available_doctors.items}")
    
if __name__ == "__main__":
    env = simpy.Environment()
    # doctor = Doctor(env, 1)
    room = Room(env, doctors=[Doctor(env), Doctor(env)])
    room.get_info() 
    for _ in range(10):
        env.process(Patient(env, room, 10).enter())
    env.run()
    print(wait_times)
    print(f"Average waiting times: {sum(wait_times)/len(wait_times)}")
    print(f"Median waiting times: {statistics.median(wait_times)}")
    # complexities = room.patients.
    # print(f"Complexities: {complexities}")
    # print(f"Average complexity: {sum(complexities)/len(complexities)}")
    
    
        
