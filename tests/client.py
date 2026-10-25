"""Existing workflow tests act like a UI that opens current versions before edits.

Concurrency/precondition tests disable automatic_headers and provide explicit stale
or missing headers. Creation keys default to new logical actions, never retries.
"""
import re
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient


class AppClient(TestClient):
    automatic_headers = True

    def request(self, method, url, **kwargs):
        headers = httpx.Headers(kwargs.pop('headers', None))
        path = str(url).split('?')[0]
        if self.automatic_headers:
            if method.upper() == 'POST' and re.fullmatch(r'/api/projects/\d+/issues(?:/\d+/comments)?', path):
                if 'Idempotency-Key' not in headers and 'Idempotency-Key' not in self.headers:
                    headers['Idempotency-Key'] = uuid4().hex
            if method.upper() in {'PUT', 'DELETE'} and re.fullmatch(r'/api/(?:workspaces/\d+|projects/\d+(?:/issues/\d+(?:/comments/\d+)?)?)', path):
                if 'If-Match' not in headers and 'If-Match' not in self.headers:
                    response = super().request('GET', url)
                    if response.status_code == 200 and 'version' in response.json():
                        headers['If-Match'] = f'"{response.json()["version"]}"'
        return super().request(method, url, headers=headers, **kwargs)
