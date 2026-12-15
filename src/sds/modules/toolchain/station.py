"""The toolchain module's station: what a module call to the toolchain module reaches (D-125, D-130,
D-165; rules 11, 23, 25, 30).

The wiring builds it as `ToolchainStation(actor, outbound, repository, *, timeout)`: the module's
actor; the outbound guard; the member's `RepositoryToken`, which asks the landlord caller for a
GitHub token at each call; and each request's timeout. It keys it by `MODULE`.

Make asks it one thing: the form of a dependency's spec in npm's manifest at a commit. The station
reads the ask with `spec_form_call.asked` (rule 30), reads the manifest once through a GitHub reader
built for that call, and replies with the form, the refusal, no manifest, or couldn't check, never
the manifest's text (rule 23). With no token, it replies couldn't check and sends nothing. Any
other call, an ask of another shape, or a call that names something to delete is refused with
`ValueError` before a token is asked for or anything is sent, in words that don't repeat the ask.

The read acts on nothing, so the same call again is a fresh read. npm itself runs in a launch, which
Make asks of the secret store module with the command `npm.install_command` gives, never here.
"""

from sds.identity_and_secrets.outbound import Outbound, seconds
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository_token import RepositoryToken
from sds.modules.toolchain.spec_form_call import MODULE, asked, reply
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead, spec_form_at
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply


class ToolchainStation:
    def __init__(
        self, actor: Actor, outbound: Outbound, repository: RepositoryToken, *, timeout: float
    ) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODULE:
            raise ValueError("the toolchain station replies as a module")
        if type(repository) is not RepositoryToken:
            raise ValueError("the toolchain station takes a repository's token")
        self._actor = actor
        self._outbound = outbound
        self._repository = repository
        self._timeout = seconds(timeout)

    def call(self, asking: Asked, /) -> Reply:
        """Read the asked dependency's spec form at the asked commit once, and reply with it."""
        call = asking.call
        if not isinstance(call, ModuleCall) or call.module != MODULE:
            raise ValueError("the toolchain station takes only a call to the toolchain module")
        if call.may_delete:
            raise ValueError("the toolchain module's read deletes nothing")
        name, commit = asked(call.ask)
        token = self._repository.token()
        if token is None:
            answer = SpecFormAnswer(SpecFormRead.COULDNT_CHECK)
        else:
            repository = self._repository.repository
            reader = GitHubReader(repository, token, self._outbound, timeout=self._timeout)
            answer = spec_form_at(name, commit, reader)
        return Reply(by=self._actor, data=reply(name, commit, answer))
