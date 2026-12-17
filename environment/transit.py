"""
environment/transit.py   (Urban Mobility domain)

Transit on its own lanes (DEC-031): a single first-come, first-served station
queue and a boarding capacity per tick. Riders then spend a fixed in-vehicle
time that depends only on the distance between their stations, so transit never
occupies road cells and road congestion reaches it only through mode choice.

A station is closed when its zone is closed; a trip to or from a closed station
cannot be made by transit.
"""
import math
from collections import deque


class Transit:
    def __init__(self, base_capacity: float, speed: float, access_ticks: int):
        self.base_capacity = base_capacity
        self.speed = speed
        self.access_ticks = access_ticks
        self.queue = deque()               # riders waiting to board, oldest first

    def capacity(self, multiplier: float) -> int:
        """Boardings this tick: the base capacity scaled by the lever, at least one."""
        return max(1, int(round(self.base_capacity * multiplier)))

    def in_vehicle_ticks(self, origin_xy, dest_xy) -> int:
        d = abs(origin_xy[0] - dest_xy[0]) + abs(origin_xy[1] - dest_xy[1])
        return self.access_ticks + int(math.ceil(d / self.speed))

    def board(self, multiplier: float):
        """Remove and return the riders who board this tick."""
        n = min(self.capacity(multiplier), len(self.queue))
        return [self.queue.popleft() for _ in range(n)]
