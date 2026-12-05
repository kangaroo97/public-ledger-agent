#!/usr/bin/env python3
"""Read-only resolution verification for publicledger.eth (Sepolia ENSv2)."""
import json
import os

from eth_abi import decode as abi_decode
from eth_abi import encode as abi_encode
from web3 import Web3

HERE = os.path.dirname(os.path.abspath(__file__))
ABI_DIR = os.path.join(HERE, "abi")
RESULT_JSON = os.path.join(HERE, "ens-run-result.json")

ETH_REGISTRY = Web3.to_checksum_address("0xd4ebcbbdf463c9c45784603db0ddd499bc44a8b4")
UNIVERSAL_RESOLVER_V2 = Web3.to_checksum_address("0x24e1d8e068620b647ca097f961a61055f4f42d72")
MOCK_USDC = Web3.to_checksum_address("0x240b0316df57887dbbe58b586508b19e633a14aa")
WALLET = Web3.to_checksum_address("0xE013Edba92a787c32536F32fE224A6Cbd950234d")
FULL_NAME = "publicledger.eth"
LABEL = "publicledger"

EXPECTED = {
    "agent-context": json.dumps(
        {
            "name": "The Public Ledger",
            "description": "Calibrated abstention agent (ETHGlobal Agentic Markets). Acts only when the full 80% interval clears a pre-registered threshold; otherwise abstains and publishes the refusal. Swaps via Uniswap on Sepolia; reputation via ENS text records.",
            "chains": ["Sepolia (11155111)"],
            "demo": "https://kangaroo97.github.io/ (demo link to be finalized; see README)",
            "ens_name": "publicledger.eth",
        },
        separators=(",", ":"),
    ),
    "agent-endpoint[web]": "https://kangaroo97.github.io/",
    "agent-scorecard": json.dumps(
        {
            "brier_model": 0.2518,
            "brier_baseline": 0.2470,
            "walkforward_bars": 395,
            "act_count": 9,
            "abstain_count": 386,
            "act_hit_rate": "2/9",
            "last_decision": {
                "at": "2026-12-05T05:38:42.172893+00:00",
                "p_up": 0.517399702667198,
                "interval_80": [0.4050537513309763, 0.6171116293033942],
                "verdict": "ABSTAIN",
            },
            "last_swap_tx": "0xc9a2dcbbeec7452ee6967370e11ac0be36e11c199706b29effa7e9b6af389e10",
            "note": "Model has no demonstrated skill on this window (Brier worse than base rate); pre-registered policy refused 386/395 cycles. Source: repo/results/RESULTS.md, repo/decisions.jsonl (2026-12-05).",
        },
        separators=(",", ":"),
    ),
}


def load_abi(name):
    with open(os.path.join(ABI_DIR, f"{name}.json")) as f:
        return json.load(f)["abi"]


def dns_encode(name):
    out = b""
    for part in name.split("."):
        b = part.encode()
        out += bytes([len(b)]) + b
    return out + b"\x00"


def namehash(name):
    node = b"\x00" * 32
    for part in reversed(name.split(".")):
        node = Web3.keccak(node + Web3.keccak(part.encode()))
    return node


def main():
    with open(RESULT_JSON) as f:
        result = json.load(f)
    proxy_addr = result["resolver_proxy"]
    print(f"resolver proxy: {proxy_addr}")

    w3 = None
    for rpc in ["https://ethereum-sepolia-rpc.publicnode.com", "https://ethereum-sepolia.publicnode.com"]:
        c = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 30}))
        if c.is_connected():
            w3 = c
            print(f"RPC {rpc} block={w3.eth.block_number}")
            break
    assert w3 is not None

    registry = w3.eth.contract(address=ETH_REGISTRY, abi=load_abi("ETHRegistry"))
    universal = w3.eth.contract(address=UNIVERSAL_RESOLVER_V2, abi=load_abi("UniversalResolverV2"))
    proxy = w3.eth.contract(address=Web3.to_checksum_address(proxy_addr), abi=load_abi("PermissionedResolverImpl"))
    usdc = w3.eth.contract(address=MOCK_USDC, abi=load_abi("MockUSDC"))

    dns = dns_encode(FULL_NAME)
    node = namehash(FULL_NAME)
    lid = int.from_bytes(Web3.keccak(LABEL.encode()), "big")

    reg_resolver = registry.functions.getResolver(LABEL).call()
    owner = registry.functions.getOwner(lid).call()
    expiry = registry.functions.getExpiry(lid).call()
    print(f"[registry] resolver={reg_resolver} owner={owner} expiry={expiry}")
    result["registry"] = {"resolver": reg_resolver, "owner": owner, "expiry": expiry}

    found_resolver, found_node, offset = universal.functions.findResolver(dns).call()
    print(f"[universal] findResolver={found_resolver} node={found_node.hex()} offset={offset}")
    result["universal_find"] = {"resolver": found_resolver, "node": found_node.hex(), "offset": offset}

    text_sel = Web3.keccak(text="text(bytes32,string)")[:4]
    addr_sel = Web3.keccak(text="addr(bytes32)")[:4]

    inner = addr_sel + abi_encode(["bytes32"], [node])
    res, res_addr = universal.functions.resolve(dns, inner).call()
    got_addr = Web3.to_checksum_address("0x" + res[-20:].hex())
    print(f"[universal] addr() via {res_addr} -> {got_addr} match_wallet={got_addr == WALLET}")
    result["resolution"]["addr"] = {"resolver": res_addr, "value": got_addr, "raw": res.hex()}

    for key, expected in EXPECTED.items():
        inner = text_sel + abi_encode(["bytes32", "string"], [node, key])
        res, res_addr = universal.functions.resolve(dns, inner).call()
        (got,) = abi_decode(["string"], res)
        ok = got == expected
        print(f"[universal] text({key!r}) via {res_addr} match={ok}")
        print(f"  value: {got}")
        direct = proxy.functions.resolve(dns, inner).call()
        (got2,) = abi_decode(["string"], direct)
        print(f"[proxy-direct] match={got2 == expected}")
        result["resolution"][key] = {"resolver": res_addr, "value": got, "match": ok, "proxy_direct_match": got2 == expected}
        assert ok and got2 == expected, f"MISMATCH {key}"

    eth_after = w3.eth.get_balance(WALLET)
    usdc_after = usdc.functions.balanceOf(WALLET).call()
    total_gas_wei = sum(v["costWei"] for v in result["gas"].values())
    result["eth_balance_after_wei"] = eth_after
    result["usdc_balance_after"] = usdc_after
    result["total_gas_wei"] = total_gas_wei
    result["total_gas_eth"] = str(w3.from_wei(total_gas_wei, "ether"))
    result["errors"] = []
    result["verified"] = True
    print(f"[balances] ETH after={w3.from_wei(eth_after, 'ether')} MockUSDC after={usdc_after} ({usdc_after / 1e6})")
    print(f"[gas] total={w3.from_wei(total_gas_wei, 'ether')} ETH across {len(result['gas'])} txs")

    with open(RESULT_JSON, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"wrote {RESULT_JSON}")
    print("VERIFY SUCCESS")


if __name__ == "__main__":
    main()
