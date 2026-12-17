"""
agents/commuter.py   (Urban Mobility domain)

Commuters with a home, a workplace, a value of time, a compliance level and
learned expectations of how long each mode takes. One cycle is one day of
`cycle_ticks` ticks with a morning peak (home to work) and an evening peak
(work to home).

Each tick:
  1. Trips start. At the start of a cycle every commuter draws that day's two
     departure ticks and two mode-choice numbers. The draws are made for every
     commuter whatever the levers are, so paired runs share the same random
     numbers (common random numbers, DEC-032). The off-peak campaign moves a
     departure away from its peak when a draw falls below
     campaign x compliance.
  2. Mode choice compares expected car time plus any charge (divided by the
     commuter's value of time) with expected transit time plus the fare, by a
     logit rule. A mode that cannot make the trip (no road route, or a closed
     station) is not offered; if neither can, the trip fails and is counted.
  3. Transit boards up to its capacity from the station queue.
  4. Cars move one cell along the cached shortest route, in a seeded shuffled
     order. Each road cell has one lane per direction of travel, each holding up to
     the cell's capacity (DEC-035). Capacity is counted at entry, so the first to
     move takes a free place; a car whose next lane is full waits and is counted as
     waiting. A car whose
     route is cut while it is on the road fails and returns to its origin.

Events (dicts):
  every change of state   {"agent_id", "tick", "commuter_state"}  home | work | travelling | waiting
  a completed trip         adds trip_time, trip_mode and car_trip_time or transit_trip_time,
                           plus free_flow_time (route length when it set off) for car trips
  a failed trip            adds trip_failed = 1 and trip_mode (the mode chosen, or "none")
"""
import math
import random
from typing import Dict, List, Optional

from environment.road_network import RoadNetwork, UNREACHABLE
from environment.transit import Transit

HOME, WORK, TRAVELLING, QUEUED = "home", "work", "travelling", "waiting"
NEVER = 10 ** 9


def _stream(seed, name: str) -> random.Random:
    """An independent, platform-stable random stream per purpose."""
    return random.Random(f"urban-mobility/{seed}/{name}")


class Commuter:
    __slots__ = ("id", "home", "work", "vot", "compliance", "exp_car_delay", "exp_transit",
                 "place", "state", "next_dep", "dep_m", "dep_e", "u_m", "u_e", "m_done",
                 "trip_mode", "trip_from", "trip_to", "trip_start", "trip_cycle", "trip_free_flow",
                 "pos", "lane", "arrive_at")

    def __init__(self, i, home, work, vot, compliance, exp_transit):
        self.id, self.home, self.work, self.vot, self.compliance = i, home, work, vot, compliance
        self.exp_car_delay = 0.0          # learned: car trip time minus route length
        self.exp_transit = exp_transit    # learned: transit trip time
        self.place, self.state = HOME, HOME
        self.next_dep = NEVER
        self.dep_m = self.dep_e = NEVER
        self.u_m = self.u_e = 0.5
        self.m_done = False
        self.trip_mode = None
        self.trip_from = self.trip_to = None
        self.trip_start = self.trip_cycle = 0
        self.trip_free_flow = 0
        self.pos = None                   # road cell, or None when waiting to enter
        self.lane = None                  # occupancy slot: cell * 4 + heading
        self.arrive_at = NEVER            # transit arrival tick


def build_commuters(cfg: dict, net: RoadNetwork, transit: Transit, seed) -> List[Commuter]:
    """Homes and workplaces on open road cells. Most homes are on the south bank and most
    workplaces in the central business district on the north bank, so most commutes cross
    the river."""
    p, t = cfg["population"], cfg["travel"]
    rng = _stream(seed, "population")
    w = net.width
    zs = net.zone_size
    cbd = {tuple(z) for z in cfg["city"]["cbd_zones"]}
    south = [c for c in range(net.n_cells) if net.passable[c] and net.bank(c) == "south"]
    north = [c for c in range(net.n_cells) if net.passable[c] and net.bank(c) == "north"]
    north_res = [c for c in north if net.zone_of_cell[c] not in cbd]
    cbd_cells = [c for c in north if net.zone_of_cell[c] in cbd]
    out = []
    for i in range(p["n_agents"]):
        home = rng.choice(south) if rng.random() < p["share_homes_south"] else rng.choice(north_res)
        work = rng.choice(cbd_cells) if rng.random() < p["share_jobs_cbd"] else rng.choice(north_res)
        while work == home:
            work = rng.choice(cbd_cells)
        vot = math.exp(rng.gauss(math.log(p["value_of_time_median"]), p["value_of_time_sigma"]))
        compliance = rng.random()
        in_vehicle = transit.in_vehicle_ticks(net.xy(home), net.xy(work))
        out.append(Commuter(i, home, work, vot, compliance, in_vehicle + t["initial_transit_wait"]))
    return out


class CommuterPopulation:
    def __init__(self, cfg: dict, net: RoadNetwork, transit: Transit, seed):
        self.cfg, self.net, self.transit = cfg, net, transit
        r, t, d = cfg["run"], cfg["travel"], cfg["departures"]
        self.cycle = r["cycle_ticks"]
        self.dep, self.t = d, t
        self.charged = {tuple(z) for z in cfg["city"]["charged_zones"]}
        self.agents = build_commuters(cfg, net, transit, seed)
        self.rng_day = _stream(seed, "day")
        self.rng_order = _stream(seed, "order")
        self.order = list(range(len(self.agents)))
        self.occ = [0] * (net.n_cells * 4)            # per lane: cell * 4 + heading
        self.on_road: Dict[int, Commuter] = {}       # cars on or waiting to enter the road, by id
        self.riding: Dict[int, Commuter] = {}        # transit riders in a vehicle
        self.road_queued = 0
        self._started = False

    # -- helpers --------------------------------------------------------------------
    def _set_state(self, a: Commuter, s: str, tick: int, events: list, extra=None):
        if a.state != s or extra:
            a.state = s
            e = {"agent_id": a.id, "tick": tick, "commuter_state": s}
            if extra:
                e.update(extra)
            events.append(e)

    def _draw_day(self, cycle_start: int, campaign: float):
        """Every commuter's departures and mode-choice numbers for this cycle. A fixed number of
        draws per commuter, whatever the levers, so paired runs stay aligned (DEC-032)."""
        d, rng = self.dep, self.rng_day
        last = self.cycle - 1
        for a in self.agents:
            m = rng.gauss(d["morning_mean"], d["sd"]); e = rng.gauss(d["evening_mean"], d["sd"])
            shift_m, shift_e = rng.random(), rng.random()
            sign_m, sign_e = rng.random(), rng.random()
            a.u_m, a.u_e = rng.random(), rng.random()
            p = campaign * a.compliance
            if shift_m < p:
                m += d["offpeak_shift"] if sign_m < 0.5 else -d["offpeak_shift"]
            if shift_e < p:
                e += d["offpeak_shift"] if sign_e < 0.5 else -d["offpeak_shift"]
            m = min(max(int(round(m)), 0), last); e = min(max(int(round(e)), 0), last)
            a.dep_m, a.dep_e = cycle_start + m, cycle_start + max(e, m + 1)
            a.m_done = False
            if a.trip_mode is None:
                a.next_dep = a.dep_m if a.place == HOME else a.dep_e

    # -- one tick -------------------------------------------------------------------
    def step_all(self, state, tick: int) -> list:
        events: list = []
        net, transit = self.net, self.transit
        closed = state.closed_zones
        if tick % self.cycle == 0:
            self._draw_day(tick, state.offpeak_campaign)
        if not self._started:
            self._started = True
            for a in self.agents:
                events.append({"agent_id": a.id, "tick": tick, "commuter_state": HOME})

        # 1-2. trips start
        for a in self.agents:
            if a.trip_mode is None and a.next_dep <= tick:
                self._start_trip(a, state, tick, events)

        # 3. transit boards; riders whose ride ends arrive
        for a in transit.board(state.transit_capacity):
            a.arrive_at = tick + transit.in_vehicle_ticks(net.xy(a.trip_from), net.xy(a.trip_to))
            self.riding[a.id] = a
            self._set_state(a, TRAVELLING, tick, events)
        for a in [r for r in self.riding.values() if r.arrive_at <= tick]:
            del self.riding[a.id]
            self._arrive(a, tick, events)

        # 4. cars move in a seeded shuffled order (one shuffle of all commuters per tick)
        self.rng_order.shuffle(self.order)
        occ, cap, on_road, agents = self.occ, net.capacity, self.on_road, self.agents
        queued = 0
        for i in self.order:
            a = on_road.get(i)
            if a is None:
                continue
            dist = net.distances_to(a.trip_to, closed)
            if a.pos is None:                                   # waiting to enter at the origin
                o = a.trip_from
                if dist[o] == UNREACHABLE:
                    self._fail_on_road(a, tick, events); continue
                # enter the origin cell in the lane of the first move
                ln = o * 4 + (net.lane(o, net.next_hop(o, dist, a.id)) % 4)
                if occ[ln] < cap[o]:
                    occ[ln] += 1; a.pos, a.lane = o, ln
                    self._set_state(a, TRAVELLING, tick, events)
                else:
                    queued += 1; self._set_state(a, QUEUED, tick, events)
                continue
            if dist[a.pos] == UNREACHABLE:
                self._fail_on_road(a, tick, events); continue
            nxt = net.next_hop(a.pos, dist, a.id)
            if nxt == a.trip_to:
                occ[a.lane] -= 1; a.pos = a.lane = None
                del on_road[a.id]
                self._arrive(a, tick, events)
                continue
            ln = net.lane(a.pos, nxt)
            if occ[ln] < cap[nxt]:
                occ[a.lane] -= 1; occ[ln] += 1; a.pos, a.lane = nxt, ln
                self._set_state(a, TRAVELLING, tick, events)
            else:
                queued += 1; self._set_state(a, QUEUED, tick, events)
        self.road_queued = queued
        return events

    def _start_trip(self, a: Commuter, state, tick: int, events: list):
        net, transit, t = self.net, self.transit, self.t
        closed = state.closed_zones
        morning = a.place == HOME
        a.trip_from, a.trip_to = (a.home, a.work) if morning else (a.work, a.home)
        a.trip_start, a.trip_cycle = tick, tick // self.cycle
        u = a.u_m if morning else a.u_e
        if morning:
            a.m_done = True
        a.next_dep = NEVER
        route = net.route_length(a.trip_from, a.trip_to, closed)
        car_ok = route is not None and net.is_cell_open(a.trip_from, closed)
        z_from, z_to = net.zone_of_cell[a.trip_from], net.zone_of_cell[a.trip_to]
        transit_ok = z_from not in closed and z_to not in closed
        if not car_ok and not transit_ok:
            self._set_state(a, a.place, tick, events, {"trip_failed": 1, "trip_mode": "none"})
            return
        if car_ok and transit_ok:
            charge = state.congestion_charge if z_to in self.charged else 0.0
            car = route + a.exp_car_delay + charge / a.vot
            tr = a.exp_transit + t["transit_fare"] / a.vot
            x = (car - tr) / t["choice_scale"]
            p_car = 1.0 / (1.0 + math.exp(min(x, 50.0)))
            mode = "car" if u < p_car else "transit"
        else:
            mode = "car" if car_ok else "transit"
        a.trip_mode = mode
        if mode == "car":
            a.trip_free_flow = route
            a.pos = None
            self.on_road[a.id] = a
        else:
            transit.queue.append(a)
        self._set_state(a, QUEUED, tick, events)

    def _arrive(self, a: Commuter, tick: int, events: list):
        tt = tick - a.trip_start
        alpha = self.t["learning_rate"]
        extra = {"trip_time": tt, "trip_mode": a.trip_mode}
        if a.trip_mode == "car":
            extra["car_trip_time"] = tt
            extra["free_flow_time"] = a.trip_free_flow
            a.exp_car_delay += alpha * ((tt - a.trip_free_flow) - a.exp_car_delay)
        else:
            extra["transit_trip_time"] = tt
            a.exp_transit += alpha * (tt - a.exp_transit)
        arrived_home = a.trip_to == a.home
        a.place = HOME if arrived_home else WORK
        a.trip_mode = None
        if arrived_home:
            # Home after the evening: no more trips this cycle, unless the evening trip ran
            # into the next cycle and that cycle's morning trip is still to make.
            a.next_dep = a.dep_m if (tick // self.cycle != a.trip_cycle and not a.m_done) else NEVER
        else:
            a.next_dep = a.dep_e
        self._set_state(a, a.place, tick, events, extra)

    def _fail_on_road(self, a: Commuter, tick: int, events: list):
        """The route was cut during the trip: the car leaves the road and the commuter stays where
        the trip began. Counted as a failed trip."""
        if a.pos is not None:
            self.occ[a.lane] -= 1
            a.pos = a.lane = None
        del self.on_road[a.id]
        mode = a.trip_mode
        a.trip_mode = None
        a.next_dep = NEVER          # no retry this cycle; the next cycle's draw sets the next departure
        self._set_state(a, a.place, tick, events, {"trip_failed": 1, "trip_mode": mode})

    def counts(self) -> Dict[str, int]:
        c = {HOME: 0, WORK: 0, TRAVELLING: 0, QUEUED: 0}
        for a in self.agents:
            c[a.state] += 1
        return c
