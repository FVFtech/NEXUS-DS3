"""Real HTTP parsing with optional in-memory transport for restricted runners.

The default uses a loopback HTTP server. NEXUS_TEST_TRANSPORT=memory only
replaces the socket: the application request/response parser and handlers run
unchanged, including authentication, persistence and authorization.
"""
import asyncio
from http.client import HTTPResponse
from http.server import ThreadingHTTPServer
from io import BytesIO
import os
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import urlopen


class MemoryConnection:
    def __init__(self, incoming):
        self.incoming = incoming
        self.outgoing = bytearray()

    def makefile(self, mode, *args):
        return BytesIO(self.incoming)

    def sendall(self, payload):
        self.outgoing.extend(payload)


def run_async(coroutine):
    """Run real ASGI/thread dispatch even where socketpair wakeups are denied."""
    async def bounded():
        loop = asyncio.get_running_loop()
        def heartbeat():
            loop.call_later(0.01, heartbeat)
        if os.getenv('NEXUS_TEST_TRANSPORT') == 'memory':
            heartbeat()
        # Keep ticking through asyncio.run's executor shutdown as well. Closing
        # the loop disposes of the final scheduled timer.
        return await asyncio.wait_for(coroutine, timeout=10)
    return asyncio.run(bounded())


def memory_request(handler, method, path, body=b'', headers=None):
    headers = {'Host': 'localhost', 'Connection': 'close', 'Content-Length': str(len(body)), **(headers or {})}
    raw = f'{method} {path} HTTP/1.1\r\n' + ''.join(f'{k}: {v}\r\n' for k, v in headers.items()) + '\r\n'
    connection = MemoryConnection(raw.encode('latin-1') + body)
    handler(connection, ('127.0.0.1', 0), SimpleNamespace())
    response = HTTPResponse(MemoryConnection(bytes(connection.outgoing)))
    response.begin()
    response.code = response.status
    return response


def start_http(test, handler):
    if os.getenv('NEXUS_TEST_TRANSPORT') == 'memory':
        def open_request(request, timeout=None):
            parsed = urlsplit(request.full_url)
            path = parsed.path + ('?' + parsed.query if parsed.query else '')
            response = memory_request(handler, request.get_method(), path, request.data or b'', dict(request.header_items()))
            if response.status >= 400:
                raise HTTPError(request.full_url, response.status, response.reason, response.headers, response)
            return response
        return 'http://localhost', open_request
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def cleanup():
        server.shutdown()
        server.server_close()
        thread.join()
    test.addCleanup(cleanup)
    return f'http://127.0.0.1:{server.server_port}', urlopen
