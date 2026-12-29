"""Public status regression: bounded read, valid chain, cache freshness and failure."""
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

import beta
import web3_read


class StatusTests(unittest.TestCase):
    def setUp(self):
        beta.cache.update(until=0, data=None)
        self.client = TestClient(beta.app)
        self.addCleanup(beta.cache.update, until=0, data=None)

    def test_status_and_cache_preserve_observation_time(self):
        with patch.object(web3_read, "read", new_callable=AsyncMock, return_value="0x2a") as read:
            first = self.client.get("/sepolia/status")
            second = self.client.get("/sepolia/status")
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json(), second.json())
            self.assertEqual(first.json()["chain_id"], 11155111)
            self.assertEqual(first.json()["block_number"], 42)
            self.assertGreater(first.json()["checked_at"], 0)
            self.assertTrue(first.json()["connected"])
            read.assert_awaited_once_with("eth_blockNumber", [])
            self.assertEqual(first.headers["cache-control"], "no-store")

    def test_malformed_or_zero_block_rejected(self):
        for value in ("0x0", "0x00", True, "invalid", None):
            with self.subTest(value=value):
                beta.cache.update(until=0, data=None)
                with patch.object(web3_read, "read", new_callable=AsyncMock, return_value=value):
                    self.assertEqual(self.client.get("/sepolia/status").status_code, 503)

    def test_failure_cached_then_recovers(self):
        with patch.object(web3_read, "read", new_callable=AsyncMock,
                          side_effect=[HTTPException(503, "Wrong chain"), "0x2a"]) as read:
            self.assertEqual(self.client.get("/sepolia/status").status_code, 503)
            self.assertEqual(self.client.get("/sepolia/status").status_code, 503)
            self.assertEqual(read.await_count, 1)
            beta.cache.update(until=0, data=None)
            self.assertEqual(self.client.get("/sepolia/status").status_code, 200)
            self.assertEqual(read.await_count, 2)

    def test_block_method_is_read_only(self):
        self.assertIn("eth_blockNumber", web3_read.READ_METHODS)
        self.assertNotIn("eth_sendRawTransaction", web3_read.READ_METHODS)

    def test_oversized_post_is_not_cacheable(self):
        response = self.client.post("/auth/nonce", json={"address": "x" * 9000})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.headers["cache-control"], "no-store")
