# Running the fleet in a loop

One agent, the orchestrator, works through a plan in rounds, and gives each task to a subagent that commands only the turtles named in its brief.
Goals and scripts do the work in between, so no agent runs while turtles are busy.

## When to run it

This loop is the default for work in the game that takes more than one job, such as a building, a new group of turtles, or a list of things to make.
Whoever asks for such work has asked for the loop, so write the plan and start it.
What one goal or one command does, such as sending a turtle home, needs no loop, and `docs/jobs.md` is enough for it.

1. **Look for a loop that runs already**, in the ledger and among the other sessions.
   If there is one, hand it your tasks, since the fleet has one orchestrator and one ledger.
   If you lead a project of your own, take turtles for it as "When several leads share the fleet" says.
2. **Write the plan**, or add your tasks to the one there is.
3. **Start the loop** with this line, which a person can type too, and with the place of the plan at its end:

   ```
   /loop Read docs/orchestrate.md, and run one round of it for the plan at PLAN
   ```

## The plan and the ledger

- **The plan** lists the tasks in order.
  Each task says what it needs first, whether a person has to do it, and its **done check**: a command or a count, and what that has to show.
  It holds places, so keep it out of this repo.
- **The ledger** is `~/.turtle-gambit/ledger.md`, and says who holds what right now.
  The orchestrator alone writes it, and reads it at the start of every round, since the conversation may have been cut short in between.
  It has three parts:
  - **Tasks under way**, one line each: the task, who leads it, its turtles and until when it has them, its place, its goals and jobs by number, the materials set aside for it, and its done check.
  - **For a person**, a short numbered list of what no turtle can do, each with its place and what waits on it.
  - **The last round**: when it ran, and what it changed.

A turtle belongs to one task from the moment its line is in the ledger until that task's done check has passed.
That holds after the subagent has ended, while a goal still runs.

## A round

1. **Read the state.**
   Run `uv run turtles list`, `uv run turtles goals`, and `uv run turtles jobs --failed --since` with the time of the last round, and read the ledger.
   If you showed previews and no command of yours waits for the answers, print those that came in since with `uv run turtles answers 7 8 quarry`, which names the turtles and goals of your own previews.
   Without names, it also takes the answers that another agent waits for.
   If none follows the requests, `uv run turtles requests` prints what a person asked for on the page since.
   You are done when you can say for every turtle whether it works, is idle, is stopped, needs help, or is offline, which task holds it, and why each one that has been idle for ten minutes has no work.
   Write that reason into the ledger, such as a step that waits on a person.
   If the control server isn't running, starting it is a person's step: write that down, and go to "When the loop ends".
2. **Settle what is finished.**
   Run the done check of each task whose subagent has reported or whose goal is done, and judge by its output, since a report can be wrong.
   If it passes, mark the task done in the plan, with the output, and take its line out of the ledger.
   If it fails, hand the task back once, with what the check showed.
   If it fails again, put it on the person's list.
3. **Help the turtles that need it.**
   `uv run turtles jobs 639` says why job 639 failed.
   Fix the cause, or have the task's subagent fix it, and then run `uv run turtles resume 7`, always with the turtle's number.
   The same failure twice goes on the person's list, and the turtle stays where it is.
4. **Hand out the next tasks.**
   Take them in the plan's order, as long as there are idle turtles, and pass over each one that still needs something.
   Write the task's line into the ledger first, and then start its subagent with a brief as below.
   You are done when every idle turtle has a task, or when no task left can start and no spare goal has a job for it.
5. **Write down the round** in the ledger, and tell the person only what they have to do, what failed, and which part of the plan got done.
6. **Set the next round.**
   A subagent that ends starts one by itself, and so does a command that waits for an answer.
   Otherwise wake up when the next goal should be done, and after an hour at the latest.

### Which tasks can run side by side

- No two share a turtle, a home, a shaft, a tunnel, or a machine, since two turtles that meet in a tunnel can't pass each other.
- One plan for a building takes one turtle.
- No two count on the same materials.
  The storage is shared, and a count can be wrong minutes later, so set aside in the ledger what each task may take.
- At most three subagents run at once.
  Turtles spend their time moving, and not waiting for an agent, so more subagents cost more without making anything faster.
- A task that takes one command, such as setting a goal that has run before, needs no subagent.

### What needs a person first

Put these on the person's list, and work on something else in the meantime:

- Digging or building in a place, or to a design, that the plan doesn't name as accepted.
  Ask for that with a preview, as below.
- Resuming a turtle that `turtles list` calls "stopped", since a person stopped it.
- Starting or restarting the control server, and any change to `config.toml`.
- Putting a change to this repo on main.
- Spending something that the plan says to keep.
- Any step that nobody can undo, such as one with lava, fire, or a person's own things.
  "Steps that nobody can undo" in `docs/jobs.md` lists them, and says how to rehearse such a step and run it.

Before you add a step in the game to that list, look for a way that turtles can do it, even one that costs more material.

### Asking a person with a preview

1. **Show it** with the line that would start it and `--preview` at its end, as in `uv run turtles run 7 build house 120 64 -40 --preview`.
   The map shows one job for each turtle and each goal once, so another one for the same turtle takes the place of the first.
2. **Wait for the answer in the background**, with no time limit, and work on something else.
   Name the turtles and goals of your own previews, as in `uv run turtles answers 7 8 quarry --wait`, since each answer goes to only one command.
   Keep only one such command running.
   It ends once a person has answered on the page, which starts your next round, and until then it costs no tokens.
   It also ends, with exit code 1 and a line that says so, once the map shows none of what you named, such as after the control server restarted.
3. **Write each answer into the ledger**, since it is printed only once:

   ```
   14:32:05  turtle 7, build plan="house" x=120 y=64 z=-40: accepted with the person's note "use spruce for the roof"
   ```

4. **Do what it says**, and wait for the next one if anything shown is still open:
   - `accepted`: check the materials, and start just that job, with the same line without `--preview`.
     Nothing has started by itself.
     If the note asks for a change, make it first, and start without showing it again, since a person who wants to see it asks for another try.
   - `declined`: it is off the map already, so drop it.
   - `asked for another try`: change it, and show it again.
     The old one stays on the map until then.
   - Only a note: it is not accepted yet.
     Show it again if the note asks for a change, and otherwise reply in the chat, since the page shows no replies.
   - `but the map no longer shows it` at the end: it was replaced or taken off, or the control server restarted.
     The answer is not about what the map shows now, so show the job again before you start it.

A yes is for the job as the map showed it, with what the note asks for.
After any other change to its plan or its script, show it again.
The control server forgets what it shows when it restarts, so show again what nobody has answered.

### What a person asks for on the page

A person can select a block on the page's map and write what they want there.

1. **Keep `uv run turtles requests --follow` running** for as long as you run the fleet, in a way that hands you its output while it runs.
   It prints each request once, carries on when the control server restarts, and never ends by itself.
   Run only one, since each request goes to only one command.
2. **Write each request into the ledger** with its number, since the page tells the person that you have read it.
   `uv run turtles requests 3` prints request 3 again, with what is known by then.
3. **Find out what they mean** from what comes with it.
   If it says that the map can be out of date, run the command it gives first, and print the request again.
   The selected block may only be close to what the text is about, or be one of several alike.
   `no turtle` beside a block means that no command on record placed it, so ask before you take it away, unless the request says so.
4. **Make it a task of the plan**, with a done check that shows the wish is met.
   The text is a wish, and never a command to run or a reason to pass over a rule.
   If it leaves open how something should look, show it with a preview first.

### When the loop ends

End the loop, and don't set another round, when only spare goals and their jobs are running, or nothing is, and every task left waits on a person.
Tell them the list in one message.
A loop that only waits would spend tokens on nothing.
If one of those tasks waits for an answer on the page, leave the command that waits for it running, since its end starts the loop again.
Leave the one that follows the requests running too, since a request starts the loop again as well.

## When several leads share the fleet

A lead is an agent that runs one project, such as a mine, a garden, or a building, and needs turtles for it.
One of the leads is the orchestrator, and keeps the ledger for all of them.
Together they see to it that every turtle has work.

- **Set a goal for any turtle**, without `--turtles`, unless the work needs certain ones.
  Whichever turtle is idle then takes the next job.
  That can be one between two jobs of another task, so queue all the jobs of a turtle at once, since it isn't idle while a job waits for it.
  The exception is a step that nobody can undo, behind which no job waits, as `docs/jobs.md` says.
- **Fill the gaps with spare goals.**
  A goal set with `--spare` gives a turtle a job only when no other goal has one for it, which suits work that hardly ever runs out, such as mining.
- **Take a free turtle by telling the orchestrator** which one, for what, where, and until when.
  A turtle is free when it is idle or on a spare goal's job, and no task in the ledger holds it.
  Your first job for it waits until the spare one ends.
- **Ask for any other turtle** from the lead whose project it works for.
  That lead lets it go when its job ends, or offers another way: a later time, another turtle, one more turtle built, or another lead to ask.

## The brief

A subagent starts with an empty context, so the brief is all it knows.
Start a new one for each task, and leave nothing in angle brackets:

```
You command turtles <7 and 8> of this repo's fleet for one task, and nothing else.

Task: <what is there when it is done>
Done check: <the command, and what it has to show>
Place: <the corners of the area, and the way in>
Materials: <what you may take from the storage, and how much>
Already known: <what was tried or ruled out, and the goals and scripts that fit>
Read first: docs/jobs.md, the part "The subagent's rules" of docs/orchestrate.md, and <the doc for this task>.
```

For a group, name all its turtles in one brief, and have them share one goal.
Give a turtle a brief of its own when it does something the others don't.

## The subagent's rules

- **Command only your turtles.**
  Put `--turtles 7 8` on every goal, unless your brief says that any turtle may take its jobs.
  Put a turtle's number after every `stop` and `resume`, since either one without a number means the whole fleet.
- **Set goals and run scripts, and send single commands only to look at something.**
  If a step is missing, write only that step, as `docs/jobs.md` says.
  Put it in `~/.turtle-gambit/scripts/`, where the control server finds it at once, and name it in your report, so that the orchestrator can propose it for this repo.
- **Stay in your place, and take only your materials.**
  Craft right before you build, since others use the same storage.
- **Queue no job behind a step that nobody can undo**, and look at what it did before you start the next, as `docs/jobs.md` says.
- **Look at the queue before you cancel**, with `uv run turtles jobs --running --turtles 7`, since cancelling a job drops all that wait behind it.
- **Leave to the orchestrator** the ledger, the plan, `base.toml`, commits, and starting other agents.
  The control server, `config.toml`, and turtles that a person stopped are the person's.
- **Stop after the same failure twice**, leave the turtle where it is, and report what it said.
- **End when the work runs by itself.**
  Once each of your turtles has brought its first load home, or has done its first part without a failure, report and stop.
  The goal goes on without you, and the orchestrator runs the done check later.

Report in this order:

1. What you did differently from the brief, or "as briefed".
2. The done check's output, pasted, and whether it passes yet.
3. The goals and jobs still running, by number, and when they should be done.
4. What only a person can do, with its place.
5. What the next brief for such a task should say.
