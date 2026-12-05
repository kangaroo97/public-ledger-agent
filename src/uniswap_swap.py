#!/usr/bin/env python3
"""Uniswap Trading API swap execution on Sepolia (The Public Ledger).

Recreation of the execution path used for the 2026-12-05 proof run:
  1. POST /v1/quote to trade-api.gateway.uniswap.org (x-api-key header).
  2. Sign the returned swapTransaction with a dedicated testnet wallet.
  3. Broadcast via a public Sepolia RPC and wait for the receipt.
  4. Record quoted vs executed amounts (USDC balance before/after).

Proof run (2026-12-05, recorded in the build log):
  quote requestId b52f215032e9f651f73a1ecdafdcd264, CLASSIC routing,
  0.001 ETH -> quoted 46.862489 USDC (minimumAmount 46.628176),
  tx 0xc9a2dcbbeec7452ee6967370e11ac0be36e11c199706b29effa7e9b6af389e10,
  block 12274121, gasUsed 363071, executed exactly as quoted.

Credentials come from the environment only:
  UNISWAP_API_KEY     Uniswap Trading API key (never committed, never logged)
  SEPOLIA_WALLET_FILE path to a wallet JSON {"address": ..., "private_key": ...}
                      (default ~/.sepolia-wallet.json; key never printed)

Sepolia testnet only (chainId 11155111 enforced). Zero spend.

Usage:
  python3 src/uniswap_swap.py quote          # read-only quote, signs nothing
  python3 src/uniswap_swap.py swap [amountWei]  # quote + sign + broadcast
"""
import json
import os
import sys
import urllib.error
import urllib.request

from eth_account import Account
from web3 import Web3

BASE = "https://trade-api.gateway.uniswap.org/v1"
CHAIN_ID = 11155111  # Sepolia
NATIVE = "0x0000000000000000000000000000000000000000"
USDC_SEPOLIA = "0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238"  # Circle USDC on Sepolia
DEFAULT_AMOUNT_WEI = "1000000000000000"  # 0.001 ETH
RPCS = [
    "https://ethereum-sepolia-rpc.publicnode.com",
    "https://ethereum-sepolia.publicnode.com",
    "https://gateway.tenderly.co/public/sepolia",
]
BALANCE_OF = "0x70a08231"  # balanceOf(address) selector


def post_quote(payload):
    api_key = os.environ.get("UNISWAP_API_KEY")
    if not api_key:
        raise SystemExit("UNISWAP_API_KEY env var is required (never hard-code it)")
    request = urllib.request.Request(
        BASE + "/quote",
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-api-key": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8", "replace"))


def load_account():
    path = os.environ.get(
        "SEPOLIA_WALLET_FILE", os.path.expanduser("~/.sepolia-wallet.json")
    )
    with open(path) as f:
        wdata = json.load(f)
    acct = Account.from_key(wdata["private_key"])  # never printed
    assert acct.address == Web3.to_checksum_address(wdata["address"])
    return acct


def connect():
    for rpc in RPCS:
        w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 30}))
        try:
            if w3.is_connected() and w3.eth.chain_id == CHAIN_ID:
                return w3
        except Exception:
            continue
    raise RuntimeError("No Sepolia RPC reachable")


def usdc_balance(w3, wallet):
    data = BALANCE_OF + wallet[2:].lower().rjust(64, "0")
    out = w3.eth.call({"to": Web3.to_checksum_address(USDC_SEPOLIA), "data": data})
    return int.from_bytes(out, "big")


def get_quote(wallet, amount_wei):
    payload = {
        "type": "EXACT_INPUT",
        "amount": amount_wei,
        "tokenInChainId": CHAIN_ID,
        "tokenOutChainId": CHAIN_ID,
        "tokenIn": NATIVE,
        "tokenOut": USDC_SEPOLIA,
        "swapper": wallet,
        "slippageTolerance": 0.5,
    }
    status, body = post_quote(payload)
    if status != 200:
        raise RuntimeError(f"quote HTTP {status}: {json.dumps(body)[:400]}")
    return body


def main(argv):
    mode = argv[1] if len(argv) > 1 else "quote"
    amount_wei = argv[2] if len(argv) > 2 else DEFAULT_AMOUNT_WEI
    acct = load_account()
    wallet = acct.address

    body = get_quote(wallet, amount_wei)
    quote = body["quote"]
    print(f"[quote] requestId={body.get('requestId')} routing={body.get('routing')}")
    print(f"[quote] {amount_wei} wei ETH -> {quote['output']['amount']} USDC units "
          f"(minimum {quote['output']['minimumAmount']})")
    if mode == "quote":
        print("[quote] read-only; nothing signed or broadcast")
        return 0
    if mode != "swap":
        print(__doc__)
        return 2

    w3 = connect()
    before = usdc_balance(w3, wallet)
    stx = body["swapTransaction"]
    tx = {
        "to": Web3.to_checksum_address(stx["to"]),
        "from": wallet,
        "data": stx["data"],
        "value": int(stx["value"], 16),
        "chainId": CHAIN_ID,
        "nonce": w3.eth.get_transaction_count(wallet, "pending"),
        "gas": int(stx["gasLimit"]),
        "maxFeePerGas": int(stx["maxFeePerGas"]),
        "maxPriorityFeePerGas": int(stx["maxPriorityFeePerGas"]),
    }
    signed = acct.sign_transaction(tx)
    txhash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f"[swap] broadcast {txhash.hex()}")
    receipt = w3.eth.wait_for_transaction_receipt(txhash, timeout=300)
    after = usdc_balance(w3, wallet)
    result = {
        "requestId": body.get("requestId"),
        "txHash": txhash.hex(),
        "quotedAmountOut": quote["output"]["amount"],
        "executedAmountOut": str(after - before),
        "usdcBefore": str(before),
        "usdcAfter": str(after),
        "receiptStatus": hex(receipt["status"]),
        "blockNumber": receipt["blockNumber"],
        "gasUsed": receipt["gasUsed"],
        "amountInWei": amount_wei,
        "chainId": CHAIN_ID,
        "explorer": f"https://sepolia.etherscan.io/tx/{txhash.hex()}",
    }
    print(json.dumps(result, indent=2))
    if receipt["status"] != 1:
        raise RuntimeError(f"swap reverted: {txhash.hex()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
