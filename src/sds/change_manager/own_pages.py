"""The pages of each way in, the client's and the Warden's, by their addresses: which of them a
sign-in may return to (rule 30), and the links to them.

A page's address holds a name, such as a work's, percent-escaped whole (`link_under`), so any name
goes into one path segment; a route undoes the escapes. A name that's empty, `.`, or `..` would be
undone by the browser as a dot segment, or name no page, and a name UTF-8 can't encode can't be
escaped, so it has no link.

A link to sign in carries the address of the page the person was on, as `BACK`. `OwnPages.kept` is
the one check of it: it gives the address only when it's exactly one of the same way in's own pages,
spelled as `link_under` spells it, of at most `MOST_CHARACTERS`, so the sealed sign-in that holds it
fits a browser's cookie. Anything else, such as another host's address, one with a query, or the
other way in's page, is the home page. The sign-in's routes ask it when a sign-in starts and again
when it comes back (`sign_in_routes`).
"""

from dataclasses import dataclass
from typing import Final
from urllib.parse import quote, unquote

from sds.change_manager import page_text as text
from sds.change_manager.shown import escaped, shown_text
from sds.change_manager.sign_in_parts import (
    DIRECTIVES_PATH,
    HOME_PATH,
    ONBOARDING_PATH,
    SIGN_IN_PATH,
    WARDENS_DIRECTIVES_PATH,
    WARDENS_ONBOARDING_PATH,
    WARDENS_PATH,
    WARDENS_SIGN_IN_PATH,
    WARDENS_WORKS_PATH,
    WORKS_PATH,
)

# The field of a sign-in's start that holds the address to return to.
BACK: Final = "back"
MOST_CHARACTERS: Final = 2_000
NO_LINK_NAMES: Final = frozenset({"", ".", ".."})


def link_to(work: str) -> str | None:
    """The path of `work`'s page, or None for a name no link can hold."""
    return link_under(WORKS_PATH, work)


def link_under(path: str, name: str) -> str | None:
    """`path` and `name`, percent-escaped whole, or None for a name no link can hold."""
    if name in NO_LINK_NAMES or shown_text(name) != name:
        return None
    return f"{path}/{quote(name, safe='')}"


@dataclass(frozen=True)
class OwnPages:
    """One way in's pages: its title, the home page and the words of the link there, where its
    sign-in starts and the words of that link, its other pages, and the paths that each name's page
    is under."""

    title: str
    home: str
    back_text: str
    sign_in: str
    sign_in_text: str
    others: frozenset[str]
    under: tuple[str, ...]

    def kept(self, address: str | None) -> str:
        """`address`, when it's one of these pages; otherwise the home page."""
        if address is None or len(address) > MOST_CHARACTERS:
            return self.home
        named = any(
            address.startswith(f"{path}/")
            and link_under(path, unquote(address.removeprefix(f"{path}/"))) == address
            for path in self.under
        )
        return address if named or address in self.others else self.home

    def home_link(self) -> str:
        return f'<a href="{self.home}">{self.back_text}</a>'

    def sign_in_link(self, back: str | None = None) -> str:
        """The link to sign in and return to `back`."""
        return f'<a href="{self._start(back)}">{self.sign_in_text}</a>'

    def sign_in_beside(self, back: str | None) -> str:
        """The same link, opened beside the page it's on, which stays as it is."""
        return (
            f'<a href="{self._start(back)}" target="_blank" rel="noopener">'
            f"{self.sign_in_text} {text.IN_A_NEW_TAB}</a>"
        )

    def _start(self, back: str | None) -> str:
        kept = self.kept(back)
        return (
            self.sign_in if kept == self.home else escaped(f"{self.sign_in}?{BACK}={quote(kept)}")
        )


CLIENTS_PAGES: Final = OwnPages(
    title=text.TITLE,
    home=HOME_PATH,
    back_text=text.BACK,
    sign_in=SIGN_IN_PATH,
    sign_in_text=text.SIGN_IN,
    others=frozenset({DIRECTIVES_PATH}),
    under=(WORKS_PATH, ONBOARDING_PATH),
)
WARDENS_PAGES: Final = OwnPages(
    title=text.WARDENS_TITLE,
    home=WARDENS_PATH,
    back_text=text.WARDENS_BACK,
    sign_in=WARDENS_SIGN_IN_PATH,
    sign_in_text=text.WARDENS_SIGN_IN,
    others=frozenset({WARDENS_DIRECTIVES_PATH}),
    under=(WARDENS_WORKS_PATH, WARDENS_ONBOARDING_PATH),
)


def pages_at(path: str) -> OwnPages:
    """Whose address `path` is: the Warden's, or the client's for any other."""
    wardens = path == WARDENS_PATH or path.startswith(f"{WARDENS_PATH}/")
    return WARDENS_PAGES if wardens else CLIENTS_PAGES
