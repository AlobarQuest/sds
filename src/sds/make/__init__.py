"""Make.

Takes in: For a dependency update, the approved proposal version's dependency, the member's
footprint Make part, and the default branch's head, read at Make in each round, a round rebuilt
because the default branch moved included. For a change, the approved proposal version's content
(what it restates, what would change, and the file paths it may touch), the commands the member's
footprint Make part picks, and the head; and a model, through the model loop (`model_loop`), held
to rule 37's budget.

Gives out: A candidate that isn't live (`candidate.Candidate`): its commit and the base it's built
on, its statement of each act Release will do that isn't a file, or both. The module that made it
writes it to the record as a `Made`: the stage gives back `Outcome.MADE`, naming that module's
reply, and the conveyor records the `Made` from it. For a dependency update, that's the GitHub
module's write of the round's commit from the launch, at the head read; then the launch is removed,
and Make's done line names the candidate's commit and base and says the launch was removed or was
already gone. A removal refused, or couldn't check in every try, gives the done line too, saying the
launch was left for the landlord's time limit; the conveyor records a `LaunchLeft` from it, the work
goes on to Verify, and the alarm raises it. An install that changed nothing, at a head whose lock
file already holds exactly the approved version, makes no candidate: the launch is removed in the
same way, and Make's "nothing was needed" line says the dependency was already at the approved
version, which ends the work with no alert about the ending; a launch left is raised as above. Work
Make can't finish, such an install at a head whose lock file doesn't hold that version included, is
given out as stuck at Make (`stuck`).

For a change (`change`), each attempt runs the model loop in a launch of its own; when the model
says it's done, the GitHub module writes the round's commit from that launch, and the candidate,
the launch's removal, and the done line follow as for a dependency update. An attempt that made
nothing has its launch removed, and the next attempt follows, until the budget stops the work.

For a rotation of one of SDS's own secrets (`rotation`): the secret store module makes the new
value and holds it in the work's temporary secret; nothing live changes. Its candidate's statement
is the one secret, resting on the module's reply, which holds the temporary secret's ID; the store's
refusal gives the work out as stuck at Make.

For a restart of a member's app (house rule 4), or a backup of its databases (house rule 5): nothing
is made, and the line says so.
"""
