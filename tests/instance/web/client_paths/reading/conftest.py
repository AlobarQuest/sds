"""`place_of`, the read route's place for one work, for the tests of whether it may be accepted."""


def place_of(read_one, work):
    return read_one(work)["place"]
