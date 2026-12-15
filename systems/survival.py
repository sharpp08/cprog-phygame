"""Survival resources: stamina, finite flashlight cells and scavenging."""
from __future__ import annotations


class SurvivalSystem:
    def __init__(self) -> None:
        self.stamina = 100.0
        self.max_stamina = 100.0
        self.flashlight_battery = 100.0
        self.flashlight_on = True
        self.sanity = 100.0
        self.max_sanity = 100.0
        self.low_battery_warned = False
        self.battery_cells = 2
        self.scrap = 0
        self.medkits = 1
        self.grenades = 2
        self.hunger = 100.0
        self.thirst = 100.0
        self.food = 2
        self.water = 2
        self._deprivation_tick = 0.0
        # Hysteresis prevents sprint from flickering at empty stamina.
        self._sprint_locked = False

    def toggle_flashlight(self) -> bool:
        if self.flashlight_on:
            self.flashlight_on = False
        elif self.flashlight_battery > 1.0:
            self.flashlight_on = True
        return self.flashlight_on

    def replace_battery(self) -> bool:
        """Install one spare cell; returns False when none are available."""
        if self.battery_cells <= 0 or self.flashlight_battery >= 98.0:
            return False
        self.battery_cells -= 1
        self.flashlight_battery = 100.0
        self.flashlight_on = True
        self.low_battery_warned = False
        return True

    def add_battery_cells(self, amount: int = 1) -> None:
        self.battery_cells = max(0, min(9, self.battery_cells + int(amount)))

    def update(self, dt: float, running: bool, player=None) -> bool:
        """Update resources; return whether the player may sprint this frame."""
        dt = max(0.0, min(float(dt), 0.25))
        self.hunger = max(0.0, self.hunger - 0.025 * dt)
        self.thirst = max(0.0, self.thirst - 0.04 * dt)
        deprived = self.hunger <= 0.0 or self.thirst <= 0.0
        if deprived and player is not None and not getattr(player, "dead", False):
            self._deprivation_tick += dt
            if self._deprivation_tick >= 1.0:
                whole_seconds = int(self._deprivation_tick)
                self._deprivation_tick -= whole_seconds
                player.take_damage(0.8 * whole_seconds)
        else:
            self._deprivation_tick = 0.0
        if self.flashlight_on:
            self.flashlight_battery = max(
                0.0, self.flashlight_battery - 1.15 * dt)
            if self.flashlight_battery <= 0:
                self.flashlight_on = False
        # Darkness wears down the survivor's sanity; a working flashlight
        # with battery power slowly steadies them. Sanity is strictly clamped
        # between 0% and 100%.
        if self.flashlight_on and self.flashlight_battery > 0.0:
            self.sanity = min(self.max_sanity, self.sanity + 1.0 * dt)
        else:
            self.sanity = max(0.0, self.sanity - 1.6 * dt)
        self.sanity = max(0.0, min(self.max_sanity, self.sanity))

        if running:
            if not self._sprint_locked:
                drain = 27.0 * (1.25 if self.hunger < 20.0 or self.thirst < 20.0 else 1.0)
                self.stamina = max(0.0, self.stamina - drain * dt)
                if self.stamina <= 5.0:
                    self._sprint_locked = True
        else:
            recovery = 18.0 * (0.55 if self.hunger < 20.0 or self.thirst < 20.0 else 1.0)
            self.stamina = min(100.0, self.stamina + recovery * dt)
            if self._sprint_locked and self.stamina >= 25.0:
                self._sprint_locked = False
        return not self._sprint_locked and self.stamina > 0.0

    def add_scrap(self, amount: int = 1) -> None:
        self.scrap = max(0, self.scrap + int(amount))

    def craft_medkit(self, player, cost: int = 3, healing: float = 35.0) -> bool:
        """Craft a field dressing from scavenged zombie scrap."""
        if self.scrap < cost or self.medkits >= 9:
            return False
        self.scrap -= cost
        self.medkits = min(9, self.medkits + 1)
        player.hp = min(player.max_hp, player.hp + healing)
        return True

    def craft_ammo(self, weapon, cost: int = 4) -> bool:
        """Press loose scavenged casings into reserve rounds for a weapon."""
        if weapon is None or self.scrap < cost:
            return False
        if weapon.reserve >= weapon.spec["reserve_max"]:
            return False
        self.scrap -= cost
        amount = max(2, int(round(weapon.mag_size * 0.5)))
        weapon.add_reserve(amount)
        return True

    def craft_grenade(self, cost: int = 5) -> bool:
        """Assemble a crude fragmentation charge from scavenged scrap."""
        if self.scrap < cost or self.grenades >= 9:
            return False
        self.scrap -= cost
        self.grenades = min(9, self.grenades + 1)
        return True

    def use_medkit(self, player, healing: float = 40.0) -> bool:
        if self.medkits <= 0 or player.hp >= player.max_hp:
            return False
        healing *= max(1.0, float(getattr(player, "heal_multiplier", 1.0)))
        self.medkits -= 1
        player.hp = min(player.max_hp, player.hp + healing)
        return True

    def add_grenades(self, amount: int = 1) -> None:
        self.grenades = max(0, min(9, self.grenades + int(amount)))

    def add_food(self, amount: int = 1) -> None:
        self.food = max(0, min(9, self.food + int(amount)))

    def add_water(self, amount: int = 1) -> None:
        self.water = max(0, min(9, self.water + int(amount)))

    def eat_food(self) -> bool:
        if self.food <= 0 or self.hunger >= 98.0:
            return False
        self.food -= 1
        self.hunger = min(100.0, self.hunger + 45.0)
        return True

    def drink_water(self) -> bool:
        if self.water <= 0 or self.thirst >= 98.0:
            return False
        self.water -= 1
        self.thirst = min(100.0, self.thirst + 55.0)
        return True

    @property
    def battery_percent(self) -> int:
        return int(round(self.flashlight_battery))

    @property
    def stamina_percent(self) -> int:
        return int(round(self.stamina))

    @property
    def hunger_percent(self) -> int:
        return int(round(self.hunger))

    @property
    def thirst_percent(self) -> int:
        return int(round(self.thirst))
