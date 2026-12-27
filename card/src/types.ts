// Shapes the card receives from Home Assistant.

export type Status = "waiting" | "heating" | "ready" | "fault" | "manual";

export interface ReadyTimeSnapshot {
  id: string;
  /** "HH:MM", the house's wall-clock time. */
  time: string;
  /** Monday 0 to Sunday 6. */
  weekdays: number[];
  enabled: boolean;
}

export interface MemberSnapshot {
  id: string;
  name: string;
  colour: string;
  /** Whether the viewer may change this member's ready times (checked again on the server). */
  can_edit: boolean;
  /** A member with no person behind it, such as Global or Guests. */
  virtual: boolean;
  /** `until` is the last day away, "YYYY-MM-DD". */
  away: { on: boolean; until: string | null };
  /** ISO datetime of this member's next ready time. */
  next_ready: string | null;
  ready_times: ReadyTimeSnapshot[];
  /** Public or private (decision 15); null when the viewer is not told, as others are not. */
  visibility: "public" | "private" | null;
  /** Whether the viewer may make this member private: the member themselves, an admin for a virtual one. */
  can_set_visibility: boolean;
}

/** The heating rate in use and how it was found (spec 4.2), for the settings sheet. */
export interface RateInfo {
  /** Minutes per degree the lead is worked out with. */
  used: number;
  /** Fixed by hand, learned from clean runs, or the starting value while too few runs. */
  source: "manual" | "learned" | "default";
  manual: number | null;
  learned: number | null;
  default: number;
  /** The whole tank heated by the element, nothing lost; null without the tank's size. */
  physics: number | null;
  /** Only the water above the element heated: the fast end; equal to `physics` with it at the bottom. */
  physics_fast: number | null;
  tank_litres: number | null;
  /** The clean runs of the learning window: when each ended, and its minutes per degree. */
  runs: { at: string; rate: number }[];
  window_days: number;
  /** How many runs the window needs before the rate is learned. */
  min_runs: number;
  lead_margin_minutes: number;
  lead_cap_minutes: number;
}

/** Resting a hot relay (decision 18), for the settings sheet. */
export interface RelayCooldownInfo {
  /** The relay's temperature sensor, picked in the integration's settings; null without one. */
  sensor: string | null;
  enabled: boolean;
  pause: number;
  resume: number;
  /** The relay's temperature now; null when unknown. */
  relay_temperature: number | null;
  resting: boolean;
}

/** The settings sheet, sent to administrators only. */
export interface AdminSettings {
  /** The person entities who, besides admins, may switch the heater off for everyone. */
  switch_off_people: string[];
  /** Whether the solar-aware rule is applied; off, it is only recorded (spec 4.3). */
  solar_aware: boolean;
  rate: RateInfo;
  /** Absent from a server older than 0.1.19. */
  relay_cooldown?: RelayCooldownInfo;
  /**
   * The last 30 days (spec 7). `kwh` is null without a measure of energy; `solar_windows` are
   * the windows the rule was applied to, and `solar_on_time` how many of them were on time.
   */
  solar: {
    windows: number;
    on_time: number;
    minutes_saved: number;
    kwh: number | null;
    solar_windows: number;
    solar_on_time: number;
  };
}

/** What `hot_water_ready/subscribe` sends for one heater, as seen by the viewer. */
export interface HeaterSnapshot {
  entry_id: string;
  name: string;
  temperature: number | null;
  target: number;
  margin: number;
  status: Status;
  ready_in_minutes: number | null;
  /** When heating is planned to start next, within two days; null when nothing is planned. */
  next_heat_start: string | null;
  /** Whether the solar-aware rule is applied (spec 4.3). */
  solar_aware: boolean;
  next_ready: { at: string; members: string[] } | null;
  is_admin: boolean;
  /** The viewer's own member id, if the viewer is a member. */
  me: string | null;
  /** Active faults (spec 4.8); the card shows them in a red banner. */
  faults: ("sensor_unavailable" | "not_rising" | "no_consumption" | "relay_stuck")[];
  /** False for a thermostat without a heating indication: "not rising" is not checked. */
  not_rising_checked: boolean;
  /** A fault stops heating, so heat now is refused. */
  heat_now_blocked: boolean;
  /** Whether the relay or thermostat says the element is heating; null when it cannot tell. */
  element_on: boolean | null;
  /** The element is off only so a hot relay can cool down (decision 18); null when hidden. */
  relay_resting?: boolean | null;
  circuit_paused?: boolean | null;
  /** What the element draws now, from the power sensor; null without one. */
  power_w: number | null;
  /** Off: the heater is run by hand. */
  automatic: boolean;
  /** How long heat now keeps the water hot after the message unless the asker picks a time. */
  keep_hot_minutes: number;
  /** Whether this viewer may ask for heat now (members and admins). */
  can_ask_heat_now: boolean;
  /** Whether this viewer may ask heat now for a temperature of their own (admins, decision 16). */
  can_choose_heat_now_target: boolean;
  /**
   * The heat-now request, if one is running. `requesters` are member ids or person entities;
   * `asked` is whether the viewer is one of them; `unnamed` whether an automation asked too,
   * which keeps it heating after the last person leaves. `keep_until` is when it stops keeping
   * the water hot: the viewer's own time when they asked, once they have been told; null before.
   * `target` is the temperature the viewer's own request heats to; null when they did not ask.
   */
  heat_now: {
    requesters: string[];
    asked: boolean;
    unnamed: boolean;
    keep_until: string | null;
    target: number | null;
  } | null;
  /** The viewer as the heater knows them: their member id, else their person; null for neither. */
  viewer: string | null;
  /** Whether this viewer may switch the heater off for everyone (admins and the people listed). */
  can_switch_off: boolean;
  /** The members, and their ready times, the open window is heating for; earliest first. */
  heating_for: { member: string; at: string }[];
  /** The settings sheet; null unless the viewer is an administrator. */
  settings: AdminSettings | null;
  /** This week, Monday to Sunday, for the Semana tab; null unless the viewer is an administrator. */
  week: {
    /** "YYYY-MM-DD" of this week's Monday and of today, in the house's time zone. */
    monday: string;
    today: string;
    /** When the heater may heat. */
    windows: TimeSpan[];
  } | null;
  /**
   * The next cluster, within a day, that even the maximum temperature cannot carry (spec 4.5):
   * when it starts, the store temperature it needs, and the cap.
   */
  cluster_warning: { at: string; needed: number; cap: number } | null;
  /** Everyone's ready times today, earliest first. */
  today: { member: string; at: string }[];
  members: MemberSnapshot[];
}

/** A span of time, ISO datetimes. */
export interface TimeSpan {
  start: string;
  end: string;
}

export interface HeaterSummary {
  entry_id: string;
  name: string;
}

/** Home Assistant's action config (`tap_action`), passed on to the frontend as it is. */
export interface ActionConfig {
  action: string;
  navigation_path?: string;
  [key: string]: unknown;
}

export interface CardConfig {
  type: string;
  entry_id?: string;
  /** Only the top block, read-only: the ring, the name, the status and its lines. */
  compact?: boolean;
  /** What a tap on the compact card does; nothing unless set. */
  tap_action?: ActionConfig;
}

/** The part of Home Assistant's `hass` object the card uses. */
export interface Hass {
  /** `time_format` is the profile's choice: "language", "system", "12" or "24". */
  locale?: { language: string; time_format?: string };
  language?: string;
  config?: { time_zone?: string };
  states?: Record<string, { attributes: { friendly_name?: string } }>;
  connection: {
    subscribeMessage<T>(
      callback: (message: T) => void,
      message: Record<string, unknown>,
    ): Promise<() => Promise<void>>;
  };
  callWS<T>(message: Record<string, unknown>): Promise<T>;
}
