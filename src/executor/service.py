#!/usr/bin/env python3
"""
Kory Executor - minimal service that polls G.I.L. pending executions,
verifies HSM signature (mockable), and calls the apply endpoint.
"""
import os
import time
import json
import logging
import requests
from typing import Dict

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("executor")

GIL_BASE = os.environ.get("GIL_BASE", "http://gil:3000")
POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL", "10"))
APPLY_ENDPOINT = os.environ.get("EXECUTOR_BINDING", "http://mock-apply:4000/apply")
HSM_MODE = os.environ.get("HSM_MODE", "mock")  # 'azure' or 'mock'

def fetch_pending():
    url = f"{GIL_BASE}/admin/pending-executions"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logger.error("Failed to fetch pending executions: %s", e)
        return []

def verify_signature(execution: Dict) -> bool:
    # In production, call Azure Key Vault CryptographyClient or HSM API.
    # Here we support a mock signature check for local dev.
    sig = execution.get("signature")
    if HSM_MODE == "mock":
        logger.debug("Mock verify signature for %s", execution.get("requestId"))
        return bool(sig)
    # TODO: implement Azure Key Vault verification
    logger.warning("HSM_MODE=%s but no verifier implemented", HSM_MODE)
    return False

def apply_action(execution: Dict) -> bool:
    payload = {
        "requestId": execution.get("requestId"),
        "action": execution.get("action"),
        "target": execution.get("target"),
        "metadata": execution.get("metadata", {})
    }
    try:
        r = requests.post(APPLY_ENDPOINT, json=payload, timeout=15)
        r.raise_for_status()
        logger.info("Applied request %s: %s", execution.get("requestId"), r.text)
        return True
    except Exception as e:
        logger.error("Failed to apply request %s: %s", execution.get("requestId"), e)
        return False

def main():
    logger.info("Starting executor (HSM_MODE=%s) - polling %s", HSM_MODE, GIL_BASE)
    while True:
        pending = fetch_pending()
        for ex in pending:
            req_id = ex.get("requestId")
            logger.info("Processing pending request %s", req_id)
            if not verify_signature(ex):
                logger.warning("Signature verification failed for %s", req_id)
                continue
            if apply_action(ex):
                logger.info("Execution %s applied successfully", req_id)
            else:
                logger.error("Execution %s failed to apply", req_id)
        time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    main()