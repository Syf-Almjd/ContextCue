import { ContextCueError } from "./errors.js";
import type {
  Context,
  ContextChanges,
  Decision,
  ExperienceInput,
  ExperienceRecorded,
  Explanation,
  Health,
  Robot,
  RobotStateResult,
  Schema,
  WhatIf,
} from "./types.js";

export interface ClientOptions {
  /** Server URL, e.g. "http://127.0.0.1:8000". */
  baseUrl: string;
  /** Bearer token, when the server sets CONTEXTCUE_API_TOKEN. */
  token?: string;
  /** Per-request timeout in milliseconds (default 10 000). */
  timeoutMs?: number;
  /** A fetch implementation (default: the global fetch, Node 18+). */
  fetch?: typeof fetch;
}

/** Client for the ContextCue HTTP API. Every method returns the server's JSON as typed data. */
export class ContextCueClient {
  readonly baseUrl: string;
  private readonly token: string | undefined;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;

  constructor(options: ClientOptions) {
    if (!options.baseUrl) throw new TypeError("baseUrl is required");
    this.baseUrl = options.baseUrl.replace(/\/+$/, "");
    this.token = options.token;
    this.timeoutMs = options.timeoutMs ?? 10_000;
    const f = options.fetch ?? globalThis.fetch;
    if (typeof f !== "function") throw new TypeError("no fetch implementation: pass options.fetch");
    this.fetchImpl = f;
  }

  /** Liveness of the server. */
  health(): Promise<Health> {
    return this.request("GET", "/health");
  }

  /** Choose a communication strategy for the context, with the full explanation trace. */
  decide(context: Context): Promise<Decision> {
    return this.request("POST", "/v1/decide", context);
  }

  /** Why (or why not) one strategy for the context. */
  explain(context: Context, strategyId: string): Promise<Explanation> {
    return this.request("POST", "/v1/explain", { context, strategy_id: strategyId });
  }

  /** The decision for the context and for the context with `changes`. Writes nothing. */
  whatIf(context: Context, changes: ContextChanges): Promise<WhatIf> {
    return this.request("POST", "/v1/what-if", { context, changes });
  }

  /** Archive a finished interaction as an Experience. `created` is false when it already existed. */
  recordExperience(experience: ExperienceInput): Promise<ExperienceRecorded> {
    return this.request("POST", "/v1/experiences", experience);
  }

  /** Replace the robot's active states. */
  updateRobotState(robotId: string, states: string[]): Promise<RobotStateResult> {
    return this.request("PUT", `/v1/robots/${encodeURIComponent(robotId)}/state`, { states });
  }

  /** The robot's identity, capabilities and current states. */
  getRobot(robotId: string): Promise<Robot> {
    return this.request("GET", `/v1/robots/${encodeURIComponent(robotId)}`);
  }

  /** The ontology: classes, attributes with admissible values, relationships. */
  schema(): Promise<Schema> {
    return this.request("GET", "/v1/schema");
  }

  private async request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = { accept: "application/json" };
    if (body !== undefined) headers["content-type"] = "application/json";
    if (this.token) headers.authorization = `Bearer ${this.token}`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    let response: Response;
    try {
      const init: RequestInit = { method, headers, signal: controller.signal };
      if (body !== undefined) init.body = JSON.stringify(body);
      response = await this.fetchImpl(`${this.baseUrl}${path}`, init);
    } catch (err) {
      const reason = controller.signal.aborted ? `timed out after ${this.timeoutMs} ms` : String(err);
      throw new ContextCueError(`${method} ${path} failed: ${reason}`, 0);
    } finally {
      clearTimeout(timer);
    }

    const text = await response.text();
    let parsed: unknown = undefined;
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = text;
      }
    }
    if (!response.ok) {
      const detail = (parsed as { detail?: unknown } | undefined)?.detail;
      const message = typeof detail === "string" ? detail : `HTTP ${response.status}`;
      throw new ContextCueError(`${method} ${path}: ${message}`, response.status, parsed);
    }
    return parsed as T;
  }
}
