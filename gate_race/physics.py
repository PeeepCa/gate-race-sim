"""RotorPy behind our own types. The only place that converts axes."""

import numpy as np
from rotorpy.vehicles.multirotor import Multirotor
from scipy.spatial.transform import Rotation

from gate_race.types import Command, ExactState, Observation

DT = 1 / 120
MAX_THRUST_TO_WEIGHT = 4.0

# A 5-inch racing drone; docs/PHYSICS.md tells where each number comes from.
MASS = 0.87  # kg
ARM = 0.076  # m from the centre to a rotor, along each axis
FULL_SPEED = 3295.0  # rad/s of a rotor at full power and full battery
IDLE_SPEED = 238.0  # rad/s; the rotors never stop in flight
# Forces per mass, for all rotors together; "speed" is the rotor speed as a part of FULL_SPEED.
THRUST = 91.4  # m/s^2 at speed 1, grows with its square
ROTOR_DRAG = 0.97  # 1/s at speed 1, forward and right
INFLOW = 1.13  # 1/s at speed 1: thrust lost when climbing
LIFT = 0.0173  # 1/m: thrust gained from the square of the level airspeed
ROTOR_LAG = 0.04  # s
TURN = np.array([26.2, 22.0])  # rad/s^2 in roll and pitch per m/s^2 of one rotor's thrust
YAW_ARM = 0.0134  # m: a rotor's yaw torque per thrust
# The flight controller on board
DELAY = 1  # physics steps from a command to the controller
RATE_P, RATE_D = 230.0, 3.0  # 1/s^2, 1/s
SUBSTEPS = 2  # controller runs in one physics step
# Battery of six cells
FULL_VOLTAGE = 24.8  # V
SAG = 8.0  # V lost while all rotors turn at FULL_SPEED
USE = 0.5  # V lost for good in each second of that

# NED from RotorPy and back, for world and body vectors alike
FLIP = np.array([1.0, -1.0, -1.0])


def _params(mass_factor, drag_factor):
    inertia = MASS * ARM / TURN
    arms = ARM * np.array([[1, 1, 0], [1, -1, 0], [-1, -1, 0], [-1, 1, 0]])
    per_rotor = MASS / 4
    thrust = THRUST * per_rotor / FULL_SPEED**2
    return {
        "mass": MASS * mass_factor,
        "Ixx": inertia[0], "Iyy": inertia[1], "Izz": 0.9 * inertia.sum(),
        "Ixy": 0.0, "Ixz": 0.0, "Iyz": 0.0,
        "num_rotors": 4,
        "rotor_pos": {f"r{i + 1}": arm for i, arm in enumerate(arms)},
        "rotor_directions": np.array([1, -1, 1, -1]),
        "k_eta": thrust,
        "k_m": YAW_ARM * thrust,
        "k_d": ROTOR_DRAG * per_rotor / FULL_SPEED * drag_factor,
        "k_z": INFLOW * per_rotor / FULL_SPEED * drag_factor,
        "k_h": LIFT * per_rotor,
        "tau_m": ROTOR_LAG,
        "rotor_speed_min": IDLE_SPEED,
        "rotor_speed_max": FULL_SPEED,
    }


class RotorpyLink:
    """One drone, starting at rest at a NED position and yaw."""

    def __init__(self, position, yaw, seed=None, factors=None, exact=True):
        """`factors` scales (mass, thrust, drag); a seed draws them, else all 1."""
        if factors is None:
            factors = (1.0, 1.0, 1.0)
            if seed is not None:
                factors = np.random.default_rng(seed).uniform(0.9, 1.1, 3).tolist()
        self.mass_factor, self.thrust_factor, self.drag_factor = factors
        self.exact = exact

        self.max_thrust = MAX_THRUST_TO_WEIGHT * MASS * 9.81 * self.thrust_factor
        # One Runge-Kutta step for each run of the controller is exact enough.
        self.drone = Multirotor(_params(self.mass_factor, self.drag_factor),
                                control_abstraction="cmd_ctbm",
                                integrator_kwargs={"method": "RK45", "first_step": DT / SUBSTEPS})
        self.full_speed = np.sqrt(self.max_thrust / 4 / self.drone.k_eta)

        hover = np.sqrt(self.drone.mass * 9.81 / 4 / self.drone.k_eta)
        self.state = {
            "x": FLIP * position,
            "v": np.zeros(3),
            "q": Rotation.from_euler("z", -yaw).as_quat(),
            "w": np.zeros(3),
            "wind": np.zeros(3),
            "rotor_speeds": np.full(4, hover),
        }
        self.control = {"cmd_thrust": self.drone.mass * 9.81, "cmd_moment": np.zeros(3)}
        self.waiting = [(self.control["cmd_thrust"], np.zeros(3))] * DELAY
        self.last_rates = np.zeros(3)
        self.used = 0.0  # V
        self.steps = 0

    def step(self, command: Command) -> Observation:
        """Hold the command for DT."""
        self.waiting.append((command.thrust * self.max_thrust, FLIP * command.body_rates))
        thrust, wanted = self.waiting.pop(0)
        self._drain()
        for _ in range(SUBSTEPS):
            rates = self.state["w"]
            slowing = RATE_D * (rates - self.last_rates) / (DT / SUBSTEPS)
            self.last_rates = rates
            moment = self.drone.inertia @ (RATE_P * (wanted - rates) - slowing)
            self.control = {"cmd_thrust": thrust, "cmd_moment": moment}
            self.state = self.drone.step(self.state, self.control, DT / SUBSTEPS)
        self.steps += 1
        return self.observe()

    def _drain(self):
        """A weaker battery lowers the speed that the rotors can reach."""
        power = np.mean((self.state["rotor_speeds"] / FULL_SPEED) ** 3)
        self.used += USE * power * DT
        voltage = FULL_VOLTAGE - SAG * power - self.used
        self.drone.rotor_speed_max = self.full_speed * np.sqrt(voltage / FULL_VOLTAGE)

    def observe(self) -> Observation:
        """The current state, with noise-free IMU."""
        state = self.state
        vdot = self.drone.statedot(state, self.control, DT)["vdot"]
        to_body = Rotation.from_quat(state["q"]).inv()
        x, y, z, w = state["q"]
        exact = None
        if self.exact:
            exact = ExactState(FLIP * state["x"], FLIP * state["v"])
        return Observation(
            time=self.steps * DT,
            gyro=FLIP * state["w"],
            accel=FLIP * to_body.apply(vdot + [0, 0, self.drone.g]),
            attitude=np.array([w, x, -y, -z]),
            exact=exact,
        )


def link(seed, course):
    """The drone of one race at the start of the course; the seed draws its factors."""
    # Not the course seed itself, or the factors would repeat the course's draws.
    physics_seed = int(np.random.SeedSequence([seed, 1]).generate_state(1)[0])
    return RotorpyLink(course.start, course.start_yaw, seed=physics_seed)
