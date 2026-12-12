from time import monotonic, sleep


def await_run(client, session, response):
    assert response.status_code == 202, response.text
    project = session.split("/", 3)[:3]
    url = "/".join(project) + f"/runs/{response.json()['id']}"
    deadline = monotonic() + 10
    while monotonic() < deadline:
        result = client.get(url)
        assert result.status_code == 200, result.text
        run = result.json()
        if run["status"] not in ("queued", "running", "publishing"):
            return run
        sleep(.02)
    raise AssertionError(f"Run did not finish: {url}")
