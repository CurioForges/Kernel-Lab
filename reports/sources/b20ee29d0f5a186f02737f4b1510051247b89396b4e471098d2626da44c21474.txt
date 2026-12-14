def require(result, status):
    rc, reply = result
    assert reply.get("status") == status and (rc == 0) == (status == "completed"), result
    return reply

