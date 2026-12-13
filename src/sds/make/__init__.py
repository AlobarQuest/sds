"""Make.

Takes in: For a dependency update, the approved proposal version's dependency, the member's
footprint Make part, and the default branch's head, read at Make in each round, a round rebuilt
because the default branch moved included. Make for a change isn't built.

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
"""
