"""Who may talk to the server: only this machine, and no foreign web pages."""

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1"}


def host_of_address(address):
    """'127.0.0.1:5123' -> '127.0.0.1'; '[::1]:5123' -> '::1'; '::1' -> '::1'."""
    if not address:
        return ""
    address = str(address).strip()
    if address.startswith("["):
        return address[1:address.find("]")] if "]" in address else address.strip("[]")
    if address.count(":") == 1:
        return address.split(":", 1)[0]
    return address  # bare IPv6 without a port, or a bare host


def host_of_origin(origin):
    """'http://localhost:3000' -> 'localhost'."""
    if not origin:
        return ""
    rest = origin.split("://", 1)[-1]
    rest = rest.split("/", 1)[0]
    return host_of_address(rest).lower()


def is_local_client(address):
    return host_of_address(address).lower() in LOCAL_HOSTS


def origin_allowed(origin):
    """Requests without Origin come from CLI clients; browsers always send it."""
    if not origin:
        return True
    if origin == "null":  # sandboxed iframe or file:// page
        return False
    return host_of_origin(origin) in LOCAL_HOSTS
