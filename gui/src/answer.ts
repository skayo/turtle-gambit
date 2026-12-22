/** What somebody decided about work that's only shown. */
export type Verdict = "accept" | "decline" | "retry";

/** What somebody said about work that's only shown, for an agent to read. */
export type Answer = {
  /** The ID of the preview that was on the map. */
  preview: string;
  /** Null for a note alone, which leaves the verdict open. */
  verdict: Verdict | null;
  /** Empty if there is none. */
  note: string;
  /** Whether an agent has read it. */
  heard: boolean;
};

/**
 * Passes on what somebody just said, and returns why it was refused, if it was.
 * Throws if it didn't get to the control server.
 */
export type SendAnswer = (
  answer: Omit<Answer, "heard">,
) => Promise<string | undefined>;
