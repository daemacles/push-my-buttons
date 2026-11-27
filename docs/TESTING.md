# How the orchestrator writes tests, and where they leaked

Written by the orchestrator on 2026-11-26 at Jim's request, after milestone 4 of the first project. It describes the process as it was practised, the defects that passed the supplied tests, and why the reasoning behind those tests did not foresee them. The last section says what changes from milestone 5 on.

**Sources.** The review records (`lw reviews` in `turtle/`), the supplied tests under `turtle/.lw/tasks/*.files/tests/`, the task files beside them, `turtle/DECISIONS.md`, `MEASUREMENTS.md` and this chat's transcript. The tests of milestones 1 to 3 were written by earlier orchestrator chats. Their reasoning is on record only as far as the test files and the review notes state it, so for those milestones this document says what each test checked and why the defect passed it, and does not claim to know what its author was thinking. The reasoning for milestone 4 is my own.

## 1. The size of the problem

- 23 tasks are merged and reviewed. 15 of them had at least one defect that every check passed.
- Not every such defect is a test's fault. Of the 14 defects of milestone 4, ten are untrue or empty comments and two are code the task did not need. No test reads a comment, and no test sees code that changes nothing. Review is the only check for those.
- The test leaks proper are wrong behaviours and wrong interfaces. Section 3 lists them: 14 in merged code over four milestones, one of which the records count as a gap in the task text, and 13 more in the measurement runs of milestone 4, where a second implementation of the same task met the same tests.
- The second number matters more than the first. In milestone 4 the large model's merged code for the error box had no wrong behaviour, so the tests looked sound. The fast model's code for the same task passed the same 14 tests with six wrong behaviours, one of them a panic. A suite that has met one good implementation has not been tested.

## 2. The process as practised

This is what I did in milestone 4. Milestones 1 to 3 followed the same outline, as far as the records show; steps 4 and 5 were added by CHK-10 after milestone 3.

1. **Read the requirement and the code it touches.** The section of `turtle/SPEC.md`, the modules the milestone changes and their tests.
2. **Search the existing tests for behaviour the milestone changes** and name them in the task text (CHK-10).
3. **Fix the interface.** One file per task. The task text gives every public type, function and constant, so that tests compile against the work of a worker who has not started. The task text states the behaviour as numbered points.
4. **Write a reference solution of my own** in a scratch clone, outside the project. Workers never see it.
5. **Write the acceptance tests beside the reference** and run them against it. A test that fails on the reference is examined. In milestone 4 the test was wrong and the reference right more than once, and the test was corrected; the transcript names two such cases, a frame index off by one and a phrase that folding can split. This proves that a correct solution can pass.
6. **Run the tests under the worker's conditions.** Inside the sandbox, with a long and a short temporary path, and the timing tests 20 times in a row to see whether they flake.
7. **Lint the tests** with the project's gate, because a worker may not edit a supplied test.
8. **Add an end-to-end check where a module test cannot reach.** `tests/pty_check.py` runs the binary in a pseudo-terminal and saves a script the way neovim does. I also ran real headless neovim saves against the reference once.
9. **After a worker passes: review.** Read the diff against the task's points, probe the behaviours I suspect the tests do not cover, fix what I find, and add a test for each wrong behaviour found.

**How the cases were chosen.** One test per numbered point of the task text, with one to three examples each. The examples were the ones that came to mind while writing the reference: its branches became the test cases.

**How long it took.** By the transcript's time stamps, the reference solutions and acceptance tests for all six tasks of milestone 4 were written in 17 minutes, from 22:15 to 22:32 PST on 2026-11-25. Nothing in those 17 minutes was spent trying to break the tests.

## 3. The leaks

### 3.1 Merged code, milestones 1 to 3

For these I give the nearest supplied test and the reason the defect passed it. The reasoning of the earlier chats is not recorded beyond that.

| Task | Defect that passed | Nearest supplied test | Why it passed |
| --- | --- | --- | --- |
| t01-geom | Arithmetic overflowed at the limits of `i64` | None at the limits | The task text did not state the behaviour there, so neither did a test. Counted as a gap in the task text. |
| t05-cli | `--help` printed implementer notes and rustdoc link markup | `help_is_returned_not_printed` | It asserts that three words occur in the help text. Text that should not occur is not checked, and the whole text is not compared. |
| t06-entity | Id zero made `move_to` and `set_kind` panic on underflow | `move_and_set_kind_update_or_report_unknown` | The unknown id it tries is 7, above the ids in use. No id below them is tried. |
| t06-entity | Two stores with the same entities compared unequal when entities had arrived on a cell in a different order | `equality_includes_the_next_id` | The only equality test is about the id counter. No test builds one state by two routes. |
| t09-script | `meta.tiles` of a wrong type took the default silently; `meta.pacing` of a wrong type was reported as missing | `meta_faults_name_the_field` | Its bad values are of the right type: a string that is not a density, a string that is not a pacing. It asserts only that the message contains the field's name, which the wrong message also does. |
| t11-session | `view` accepted extra rows, extra keys and numbers as keys | `view_faults_are_errors_not_panics` | It tries a view that raises and a view that returns too little. Too much is not tried. |
| t11-session | `init` returning nil was made an error, a rule the contract does not have | None | The test world's `init` returns a table. No test exercises what the contract allows but an implementer might forbid. |
| t12-smoke | The report printed the script's `meta.seed` or 0, not the seed the world ran on | `report_has_the_documented_lines` and two more | Every test script sets `meta.seed`, so the two values are equal in every test. |
| t12-smoke | A failed write was ignored and the binary exited 0 | `binary_runs_a_world_with_piped_output` | The pipe in the test stays open. No test closes the reader. |
| t13-simple-room | The guard skipped its step on a turn that began with the hero on its tile | `the_guard_sends_the_hero_back_to_the_start` | It checks where the hero ends and that the bump is logged. The guard's own position after the bump is not checked. |
| t16-screen | The legend was cut off before the quit key on terminals narrower than the legend | Nine tests | One test composes at five sizes and asserts only the frame's size. Every test that reads the legend composes at 80 by 24. |
| t18-run | An interactive run with piped output would have drawn into the pipe | `the_binary_restores_the_terminal_however_it_ends` and the smoke tests | Piped output was tested in smoke mode only. The combination of interactive mode and a pipe was not. |

### 3.2 Milestone 4, t19-watch: my tests and my reasoning

**What I supplied.** `tests/watch.rs`, 12 tests. Three drive the settle time with a clock the test sets. Nine save real files in a temporary directory and ask the watcher on the real clock.

**What I was guarding against.** The ways editors save: in place, by writing a new file and renaming it over the old one, and neovim's way, which renames the old file to a backup first. I expected the failures to be a missed save or a save reported twice, and a test that passes on one run and fails on the next. So the cases are the three save styles, other files in the directory, a deleted script, and two long constants for waiting. I ran the file 20 times in the sandbox against my reference.

**What passed them.**

| Defect | Found by | Why my tests passed it | What my reasoning missed |
| --- | --- | --- | --- |
| The script's existence was checked when an event arrived, not when the change is reported, as the task asks | My review, by probe | `a_deleted_script_is_reported_only_when_it_is_back` deletes the script and then waits the whole quiet time. Both orders of checking give the same answer there. | I thought of deletion as a state the file is in. The task's point is about an order of events: a save followed by a deletion inside the settle time. I wrote no case in which two events race the settle time, except two writes. |
| `ScriptWatcher::new` accepted a path whose parent is a regular file, and the watcher never reported | The large model's review of the rerun; then confirmed in the merged code | `a_directory_that_is_not_there_cannot_be_watched` tries a missing directory only | The task says the script's directory must exist. I tested the literal negation of that sentence and no other way a parent can fail to be a directory. My own reference had the same hole, so a test proven against it could not show it. |
| A second watch on the script file itself, with a comment giving an untrue reason | My review | The extra watch changes no result | No test can see this. I saw it because my reference passed the same tests with one watch. |

### 3.3 Milestone 4, t21-overlay: my tests and my reasoning

**What I supplied.** `tests/overlay.rs`, 14 tests for two functions: `wrap`, which folds text into lines, and `draw`, which draws the box.

**What I was guarding against.** Each numbered point of the task got a test: folding at spaces, newlines, a word longer than a line, the box's position and height, its colours, the middle row kept clear, the mark on a cut line, the footer's rows, a low region, a region too small, the title, and a box with no text. I chose each example to show its rule alone, as cleanly as I could. One test folds a diagnostic with non-ASCII letters at 29 widths and asserts that no line is ever too long.

**What passed them.** The large model's merged code had no wrong behaviour. The fast model's rerun at temperature 1.0 passed all 14 tests with these:

| Defect | Why my tests passed it | What my reasoning missed |
| --- | --- | --- |
| The last piece of a cut word was closed as a line of its own, so the words after it could not join it | My examples of a cut word are `abcdefghij` at width 4, where the last piece ends the text, and `ab cdefghij k` at width 4, where the piece before `k` fills its line exactly | I chose widths that divide the word evenly because they make a tidy expected value. The untidy case, a short last piece followed by a word, is where two rules meet: cutting and folding. I tested each rule alone. |
| A stretch of spaces between two newlines gave no empty line | `a\n\nb` is tested; `a\n \nb` is not | My reference splits at newlines first, so a line of spaces is an empty line with no extra code. I had no branch there, so no case came to mind. |
| A title with a non-ASCII character panicked: it was cut by bytes | The title test uses 60 times `T` | The task says all lengths count characters. I tested that in `wrap`, where I had written the counting with care, and not at each other place where a length is taken. |
| With an empty footer the mark replaced the last character even of a short line | The mark is tested on a full line and on a short line, both with a footer | In my reference the mark does not depend on the footer. I could not picture a branch I had not written. |
| A title of only spaces was drawn as no title | Titles tried: long, with control characters, empty | An input class I did not list: a text that is empty after cleaning. |
| Adding the region's top to its height overflowed `u16` and panicked | Every region is near the origin | I listed no extreme values for the numeric parameters. |

The fast model's run at 0.6 had the title and overflow defects again, in other code. Four cases were added to `tests/overlay.rs` on `integration`.

### 3.4 Milestone 4, t23-screen: my tests and my reasoning

**What I supplied.** `tests/screen_reload.rs`, eight tests that compose a whole screen from an app in each trouble state and read the frame back as text.

**What I was guarding against.** That the box appears in the right states and not in others, that the world stays drawn under it, that `Esc` hides it and leaves the error in the HUD, and that no traceback reaches the screen. Every test but one reads the box at 80 by 24. That one composes a failed step at the smallest layout.

**What passed them.** The large model's merged code had no wrong behaviour. The fast model's run at 0.6 passed all eight with these:

| Defect | Why my tests passed it | What my reasoning missed |
| --- | --- | --- |
| The line naming the kept copy was appended to the box's body, not put first in the footer, so a low box loses it | The test joins every row inside the box and asserts that the line occurs somewhere. At 80 by 24 the box has room for everything. | The task's reason for the footer is that the footer survives when the body is cut. I tested the content and not the reason: no failed reload was composed in a low terminal. The one test at the smallest layout uses a failed step and checks the title and the row count. |
| The `error: ` line and the `view error: ` line were not cut before the traceback | The assertion is that the frame's text does not contain `traceback`. At 80 columns the line is cut by the screen's edge before that word. | A check that something is absent passes whenever the thing is hidden for another reason. I did not ask at what size the forbidden text would fit on the screen. |
| `Composed` and `Composer` lacked derives the task gives | No test formats, compares or copies them | I took the interface block of the task text as checked by compilation. Compilation checks only what a test uses. |
| Two public methods were added to `Frame` | They were added in the task's own file, so the allowed-paths check passed | Nothing checks that the public surface is no larger than the task gives. |

Two cases were added to `tests/screen_reload.rs` on `integration`: a failed reload in a low terminal, and a failed step composed 250 columns wide.

### 3.5 Milestone 4, t22-app

The large model's rerun put the slug at the end of a file name that is not UTF-8. `tests/lastgood.rs` tries six paths, all ASCII. I did not consider that a file name on Linux is bytes. No case was added: the merged code does not have the defect, and Jim has not been asked whether such names are in scope.

### 3.6 Milestone 5, t26-world-terrain: the first leak under the new process

Task: the land and sea of `world.lua`, a map computed from the seed and a tile's coordinates. The fast model passed at its first attempt. The tests were written by the process of section 5: a reference of mine, ten tests, and a wrong-solution check of 74 variants, all caught. Three things I counted as wrong behaviours still passed. Jim's reading on 2026-11-27 takes the first out of the count: the task asked for a number that "looks random" and said nothing of a map that repeats, so the fault there is the task's, which is mine, and not the worker's. The row stays as a record of what an under-defined point lets through.

| Defect | Why my tests passed it | What my reasoning missed |
| --- | --- | --- |
| The worker's hash only added the seed and the two coordinates, each times a constant. The heights then form a lattice, and the map is one small motif repeated: a 48 by 48 field agrees with itself, moved by 8 to 24 tiles, on 93% of its tiles. My reference reaches 66 to 72%. | The tests ask for islands of every kind of ground near the camp, a view that agrees with itself, and seeds that differ. A repeated motif has all three. No test compares the map with itself at another place. | I tested the properties the task names and not the reason for them, which is a map worth exploring. My 74 variants each broke one rule of the task in my own design. None replaced a part of the design with a weaker one that keeps every rule, and a hash is exactly such a part. The task text asked for a number that "looks random" and gave no test of it. |
| Another seed gives the same map moved, and seeds 13 apart give nearly one map in place: seeds 1 and 14 differ on 822 of 5,600 outer tiles, where the task asks for a fifth. | The seed test compares seeds 1 to 5, in place. | I took five seeds as a sample of all seeds. With a weak hash the seeds that collide are a fixed distance apart, and that distance was outside my sample. The task states the rule for any two seeds; my test stated it for ten pairs. |
| Stone was decided from the height value alone, so it lies in dotted lines of equal height, not in clumps, and does not depend on the seed. | The test counts stone tiles. | "In small clumps" is a statement about shape, and I wrote a test about quantity. |

Two tests were added: the map laid over itself and over another seed's map at every shift up to 24 tiles, and the comparison in place over twenty seeds. Two adding-only hashes were added to the variants. The large model reviewed the same code twice. Its first run was stopped at the time limit before it wrote a report; its notes show that it had compared every pair of sixteen seeds and found the ones that collide, where I had found only that a second seed is the first one moved. Its second run, from a fresh context, compared seeds 1 to 8, found no pair too alike and passed the point: the same sampling error as mine. That review did report something I had not seen, as part of the first defect: the worker's waves stood on every other tile of the deep water, a checkerboard, because the same hash decides them.

Before the second task of the world ran, I built a reference for it on the merged map and not on my own. One of its tests failed there: it expected no crab in a world that is all sea, which holds on my map and not on the worker's, where the highest ground is still shoal. The task does not ask for it. That test would have failed a correct solution.

### 3.7 Milestone 5, t27-world-play: a variant caught by the wrong test

Task: the crates, gems and crabs of `world.lua`. The fast model was stopped for repeating one call; the large model passed at its second attempt. The tests were fifteen, checked first on a reference built on the merged map, with a wrong-solution check of 76 variants. One wrong behaviour passed.

| Defect | Why my tests passed it | What my reasoning missed |
| --- | --- | --- |
| A crab steps onto another crab. The worker's turn of the crabs listed the tiles held by crates and gems and left out the crabs' own. With twelve crabs that all see the hero, two stood on one tile in 19 of 30 worlds. | One test counts the tiles against the things after every step, on five seeds, with the four crabs of the default world wandering over a square of 61 by 61 tiles. Four such crabs hardly ever come beside each other in 150 steps. | Two things. The first is item 9 again: the check was there and its sample never made the condition. I had written tests that crowd twelve crabs together for two other rules and did not ask the tile count of them. The second is new. The task says a tile is free when it holds "no crate, no gem and no other crab". My check had two variants for that sentence, "crabs step onto anything" and "crabs step onto gems and crates", and both were caught. I read "caught" and went on. Both were caught by the test of the start, not by a test of the crabs' turn: my reference uses one function for the tiles a crab may start on and the tiles it may step onto, so breaking it broke the start. A worker who writes two functions, as this one did, has a turn that no variant ever tested. And the third variant of the three, a crab onto a crab alone, I did not write. |

One test was added: twelve crabs that all see the hero, at two sea levels and ten seeds, with the tiles counted after every step, and a count of the worlds in which crabs stood side by side, so that the test cannot pass for want of a meeting. The worker's file fails it at the fourth step. The missing variant was added to the list; the new test catches all three.

At review I played the corrected world and my reference with random moves, 24,048 steps each over 24 worlds with ten crabs, thirty crates and twenty gems, and checked the task's rules after every step. Both kept them. I compared the numbers of things placed over 504 worlds of seven sea levels: equal in 503, and the one difference is a matter of which tiles the random gems took.

## 4. What the leaks have in common

1. **The tests were proven against one implementation, mine.** Steps 4 and 5 show that a correct solution passes. Nothing showed that a wrong one fails. CHK-10 asked for the first after milestone 3 and I stopped there.
2. **The cases mirror my reference's branches.** Where my solution needed no special code, I wrote no case, and a worker's solution with a different structure had its faults exactly there. The line of spaces and the mark with an empty footer are of this kind.
3. **One rule, one example.** Each point of a task was tested alone and at its centre. The defects sat where two rules meet (a cut word and a following word; an empty footer and a cut body; a low box and a footer line) and at the edges of the inputs (id zero, the top of `u16`, a non-ASCII title, a parent that is a file, a wrong type as against a wrong value).
4. **Assertions too weak to fail.** `contains` where the whole text was known (t05, t09, t23), and a check for absence at a size where the text could not show (t23).
5. **One screen size.** t16 and t23 both leaked at a size no test composed.
6. **A hole shared with the reference.** The watcher's parent that is a file was wrong in my reference too. A test derived from the reference cannot find what the reference lacks.
7. **Outside what a test sees.** Untrue comments, unneeded code, a larger public surface. These were 12 of milestone 4's 14 defects.

The large model, reviewing the fast model's error box, found all six wrong behaviours by a method I had not used: it wrote its own reference and compared the two on 500,000 random calls.

Milestone 5 added three more:

8. **Variants that break a rule, and none that weaken the design.** The wrong-solution check of section 5 broke each stated rule once. A solution can keep every stated rule and still be poor in a part the task leaves to the worker, as a hash that does not mix. The check needs variants of that kind too: for each part the task leaves open, the cheapest thing a worker might write.
9. **A sample taken for the whole.** Five seeds, one field, one seed for the counts. Where the task states a rule for any input, the test should take enough inputs that a regular fault cannot fall between them, or take them at random from a wide range. In t27 the sample was of states and not of inputs: four crabs that never met.
10. **A variant caught by a test of something else.** The wrong-solution check reported which tests failed and I counted only that one did. A break in a function my reference shares between two points of the task was caught at one point and proved nothing about the other.

## 5. What changes from milestone 5

These are within my own latitude, since the tests are mine. None is measured yet; the escaped-defect count of milestone 5 will say whether they help.

1. **A wrong-solution check before a worker starts.** For each numbered point of a task I break my reference in one way that violates the point, and a test must fail. A point with no failing test gets a case. The count of such variants and how many were caught goes into the task's record.
2. **Cases for pairs of rules.** After the one-per-point tests, I list the pairs of points that can act on the same input and write a case for each pair that does.
3. **An input checklist per parameter.** Empty, empty after cleaning, zero, the type's limits, non-ASCII, a wrong type as well as a wrong value, and for a path: missing, a file where a directory is expected, relative, not UTF-8 where in scope.
4. **Whole values, not `contains`**, wherever the expected text is known. A check for absence is made at a size or state in which the forbidden thing would be visible, and that is shown first on a broken reference.
5. **Three screen sizes** for anything drawn: the smallest layout, 80 by 24 and one much wider.
6. **A random comparison with my reference at review**, for pure functions. It cannot be an acceptance test, because it would hand the worker the solution.
7. **The interface checked both ways.** A test that uses every derive the task gives, and at review a listing of the file's public items against the task's block.
8. **The large model reviews what the fast model passes** (ROLE-5), before my own review.
9. **Since t26: variants that weaken the design**, as item 8 of section 4 says, and **the reference for a later task is built on the merged code**, not on my own earlier reference, before the task runs.
10. **Since t27: each variant is read with the test that caught it.** A variant counts for a point of the task only when a test of that point fails. A sentence of the task that joins several conditions gets one variant for each. A rule about things meeting is tested in a world built to make them meet, and the test counts the meetings.

Comments stay with review. No test will find an untrue one.
