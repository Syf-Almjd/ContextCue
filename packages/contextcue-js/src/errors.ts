/** An error answer from the ContextCue server, or a transport failure (status 0). */
export class ContextCueError extends Error {
  readonly status: number;
  /** For 404s: the kind of entity that was not found, e.g. "Emotion". */
  readonly label: string | undefined;
  /** For 404s: the id that was not found. */
  readonly id: string | undefined;
  /** The parsed response body, when there was one. */
  readonly body: unknown;

  constructor(message: string, status: number, body?: unknown) {
    super(message);
    this.name = "ContextCueError";
    this.status = status;
    this.body = body;
    const b = (body ?? {}) as { label?: unknown; id?: unknown };
    this.label = typeof b.label === "string" ? b.label : undefined;
    this.id = typeof b.id === "string" ? b.id : undefined;
  }
}
