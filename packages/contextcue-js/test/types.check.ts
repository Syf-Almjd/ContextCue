// Compile-time checks (npm run typecheck): misuse must not type-check.
import { ContextCueClient, type Context, type Decision } from "../src/index.js";

const client = new ContextCueClient({ baseUrl: "http://127.0.0.1:8000" });

const ok: Context = {
  robot_id: "aria",
  event: { type: "user_declines_activity", target_activity: "gardening" },
  declined_activities: ["walk"],
  user_preferences: [{ activity: "music", strength: "dislike" }, { strategy_kind: "reminder", strength: "avoid" }],
};

export async function usage(): Promise<string | undefined> {
  const d: Decision = await client.decide(ok);
  return d.chosen?.id;
}

// @ts-expect-error: not an admissible activity
const badActivity: Context = { robot_id: "aria", event: { type: "x" }, declined_activities: ["skydiving"] };

// @ts-expect-error: a preference needs exactly one target
const badPref: Context = { robot_id: "aria", event: { type: "x" }, user_preferences: [{ strength: "avoid" }] };

void badActivity;
void badPref;
