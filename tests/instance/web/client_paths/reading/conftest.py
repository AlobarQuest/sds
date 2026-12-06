"""`place_of`, the read route's place for one work, for the tests of whether it may be accepted."""


def place_of(read, work):
    response = read()
    assert response.status_code == 200
    [shown] = [one for one in response.json()["works"] if one["work"] == work]
    return shown["place"]
