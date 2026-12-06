import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import URLError

from fastapi import HTTPException

from backend import model_client as mc

SAMPLE = {
    "Recency": 325,
    "Frequency": 2,
    "CancelledValueRate": 1,
    "UnitReturnRate": 1,
    "CancellationInvoiceRate": 0.5,
    "RapidPairs": 1,
}


class ModelClientTests(unittest.TestCase):
    def remote(self, payload):
        return patch(
            "backend.model_client.urlopen",
            return_value=io.BytesIO(
                json.dumps(
                    {
                        "contract": mc.CONTRACT,
                        "model_version": mc.VERSION,
                        "algorithm": "KMeans",
                        **payload,
                    }
                ).encode()
            ),
        )

    def test_host_failure_without_fallback(self):
        with (
            patch.dict(
                os.environ, {"FASTAPI_ML_URL": "https://example.invalid", "MODEL_FALLBACK": "none"}
            ),
            patch("backend.model_client.urlopen", side_effect=URLError("offline")),
        ):
            with self.assertRaises(HTTPException) as caught:
                mc.predict(SAMPLE)
        self.assertEqual(caught.exception.status_code, 502)

    def test_bad_cluster_range(self):
        with (
            patch.dict(
                os.environ, {"FASTAPI_ML_URL": "https://example.invalid", "MODEL_FALLBACK": "none"}
            ),
            self.remote({"predicted_cluster": 7}),
        ):
            with self.assertRaises(HTTPException) as caught:
                mc.predict(SAMPLE)
        self.assertEqual(caught.exception.status_code, 502)

    def test_bad_cluster_type(self):
        with (
            patch.dict(
                os.environ, {"FASTAPI_ML_URL": "https://example.invalid", "MODEL_FALLBACK": "none"}
            ),
            self.remote({"predicted_cluster": "1"}),
        ):
            with self.assertRaises(HTTPException) as caught:
                mc.predict(SAMPLE)
        self.assertEqual(caught.exception.status_code, 502)

    def test_valid_remote(self):
        with (
            patch.dict(
                os.environ, {"FASTAPI_ML_URL": "https://example.invalid", "MODEL_FALLBACK": "none"}
            ),
            self.remote({"predicted_cluster": 2}),
        ):
            label, method, version = mc.predict(SAMPLE)
        self.assertEqual((label, method), (2, "Hosted model"))

    def test_failed_host_local_fallback(self):
        with (
            patch.dict(
                os.environ, {"FASTAPI_ML_URL": "https://example.invalid", "MODEL_FALLBACK": "local"}
            ),
            patch("backend.model_client.urlopen", side_effect=URLError("offline")),
        ):
            label, _, version = mc.predict(SAMPLE)
        self.assertEqual(label, 0)
        self.assertTrue(version.startswith("Hosted unavailable"))

    def test_local_sample(self):
        with patch.dict(os.environ, {"FASTAPI_ML_URL": ""}):
            label, method, _ = mc.predict(SAMPLE)
        self.assertEqual((label, method), (0, "Local model"))

    def test_incompatible_host_does_not_mix_versions(self):
        with (
            patch.dict(
                os.environ, {"FASTAPI_ML_URL": "https://example.invalid", "MODEL_FALLBACK": "local"}
            ),
            self.remote({"predicted_cluster": 0, "model_version": "old"}),
        ):
            with self.assertRaises(HTTPException) as caught:
                mc.predict(SAMPLE)
        self.assertEqual(caught.exception.status_code, 502)
