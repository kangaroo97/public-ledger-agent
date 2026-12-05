#!/usr/bin/env python3
"""
ENSv2 Sepolia registration for ETHGlobal Agentic Markets (item 10).

Flow (verified against ensdomains/contracts-v2 @ 5026725, deployed Sepolia ABIs):
  1. Mint MockUSDC to wallet.
  2. Deploy per-name PermissionedResolver proxy via VerifiableFactory
     (deployProxy(impl, salt, initialize(grants, calls=[]))).
  3. Approve MockUSDC -> ETHRegistrar.
  4. makeCommitment + commit, wait >= MIN_COMMITMENT_AGE (60s).
  5. register(label, owner, secret, subregistry=0x0, resolver=proxy,
     duration=1y, paymentToken=MockUSDC, referrer=0x0).
     NOTE: ENSv2 register() has NO data[] param (unlike ENSv1); records are
     set on the resolver afterwards.
  6. setAddress(dnsName, 60, wallet) + setText(dnsName, key, value) x3.
  7. Verify via UniversalResolverV2.resolve() + registry reads.

Private key is read from a local wallet JSON file whose path comes from the
SEPOLIA_WALLET_FILE environment variable (default ~/.sepolia-wallet.json),
and is NEVER printed or logged. Sepolia testnet only. Zero spend.
Sanitized copy of the script that ran on 2026-12-05 (registered
publicledger.eth); the only changes from the original are the wallet-file
path (now env-driven) and this note.
"""
import json
import os
import sys
import time

from eth_abi import encode as abi_encode
from eth_account import Account
from web3 import Web3

HERE = os.path.dirname(os.path.abspath(__file__))
ABI_DIR = os.path.join(HERE, "abi")
WALLET_FILE = os.environ.get(
    "SEPOLIA_WALLET_FILE", os.path.expanduser("~/.sepolia-wallet.json")
)
RESULT_JSON = os.path.join(HERE, "ens-run-result.json")

RPCS = [
    "https://ethereum-sepolia-rpc.publicnode.com",
    "https://ethereum-sepolia.publicnode.com",
    "https://gateway.tenderly.co/public/sepolia",
]

ETH_REGISTRAR = Web3.to_checksum_address("0xf633e7fc17e2bbe0d0965d18ec1821dcb754a3d3")
ETH_REGISTRY = Web3.to_checksum_address("0xd4ebcbbdf463c9c45784603db0ddd499bc44a8b4")
UNIVERSAL_RESOLVER_V2 = Web3.to_checksum_address("0x24e1d8e068620b647ca097f961a61055f4f42d72")
MOCK_USDC = Web3.to_checksum_address("0x240b0316df57887dbbe58b586508b19e633a14aa")
PERMISSIONED_RESOLVER_IMPL = Web3.to_checksum_address("0x115eb53f0c60696633855f90b138178fb40b2b2c")
VERIFIABLE_FACTORY = Web3.to_checksum_address("0xda70306c98e97ece36f997a21368e53298572991")
ZERO_ADDR = "0x0000000000000000000000000000000000000000"
ZERO32 = b"\x00" * 32

LABELS = ["publicledger", "ledgeragent", "abstainagent", "publicledgeragent"]
DURATION_1Y = 31536000  # 365 days
MINT_AMOUNT = 1000 * 10**6  # 1000 MockUSDC (6 decimals)

# PermissionedResolverLib role bits (deployed version @5026725)
ROLE_BITS = [0, 4, 8, 12, 16, 20, 24, 28, 120, 124]  # SET_ADDRESS, SET_TEXT, SET_CONTENTHASH, SET_ABI, SET_INTERFACE, SET_NAME, SET_DATA, LINK, CAN_NAME, UPGRADE
FULL_ROLE_BITMAP = sum((1 << b) | (1 << (b + 128)) for b in ROLE_BITS)

AGENT_CONTEXT = json.dumps(
    {
        "name": "The Public Ledger",
        "description": "Calibrated abstention agent (ETHGlobal Agentic Markets). Acts only when the full 80% interval clears a pre-registered threshold; otherwise abstains and publishes the refusal. Swaps via Uniswap on Sepolia; reputation via ENS text records.",
        "chains": ["Sepolia (11155111)"],
        "demo": "https://kangaroo97.github.io/ (demo link to be finalized; see README)",
        "ens_name": "publicledger.eth",
    },
    separators=(",", ":"),
)
AGENT_ENDPOINT_WEB = "https://kangaroo97.github.io/"
# Real values verified 2026-12-05 from repo/results/RESULTS.md + repo/decisions.jsonl + uniswap/swap-result-2026-12-05.json
AGENT_SCORECARD = json.dumps(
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
)

TEXT_RECORDS = [
    ("agent-context", AGENT_CONTEXT),
    ("agent-endpoint[web]", AGENT_ENDPOINT_WEB),
    ("agent-scorecard", AGENT_SCORECARD),
]

RESULT = {"txs": {}, "gas": {}, "resolution": {}, "errors": []}


def load_abi(name):
    with open(os.path.join(ABI_DIR, f"{name}.json")) as f:
        return json.load(f)["abi"]


def dns_encode(name: str) -> bytes:
    out = b""
    for part in name.split("."):
        b = part.encode()
        out += bytes([len(b)]) + b
    return out + b"\x00"


def namehash(name: str) -> bytes:
    node = b"\x00" * 32
    if name:
        for part in reversed(name.split(".")):
            node = Web3.keccak(node + Web3.keccak(part.encode()))
    return node


def connect():
    for rpc in RPCS:
        w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 30}))
        try:
            if w3.is_connected() and w3.eth.chain_id == 11155111:
                print(f"[rpc] {rpc} block={w3.eth.block_number}")
                RESULT["rpc"] = rpc
                return w3
        except Exception as e:
            print(f"[rpc] FAIL {rpc}: {e}")
    raise RuntimeError("No Sepolia RPC reachable")


def fee_params(w3):
    block = w3.eth.get_block("latest")
    base = block.get("baseFeePerGas")
    if base is None:
        return {"gasPrice": w3.eth.gas_price}
    priority = w3.to_wei(1.5, "gwei")
    return {"maxFeePerGas": base * 2 + priority, "maxPriorityFeePerGas": priority}


def send(w3, acct, fn, label, value=0):
    """Build, sign, send, wait receipt. Records hash + gas. Raises on revert."""
    tx = fn.build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
            "value": value,
            "chainId": 11155111,
            **fee_params(w3),
        }
    )
    est = w3.eth.estimate_gas(tx)
    tx["gas"] = int(est * 1.3)
    signed = acct.sign_transaction(tx)
    txhash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f"[tx] {label}: {txhash.hex()} (gas est {est})")
    receipt = w3.eth.wait_for_transaction_receipt(txhash, timeout=300)
    gas_cost = receipt["gasUsed"] * receipt["effectiveGasPrice"]
    RESULT["txs"][label] = txhash.hex()
    RESULT["gas"][label] = {
        "gasUsed": receipt["gasUsed"],
        "effectiveGasPrice": receipt["effectiveGasPrice"],
        "costWei": gas_cost,
        "blockNumber": receipt["blockNumber"],
        "status": receipt["status"],
    }
    print(f"[tx] {label} status={receipt['status']} block={receipt['blockNumber']} gasUsed={receipt['gasUsed']} cost={w3.from_wei(gas_cost, 'ether')} ETH")
    if receipt["status"] != 1:
        raise RuntimeError(f"TX REVERTED: {label} {txhash.hex()}")
    return receipt


def simulate(w3, fn, from_addr, label):
    try:
        out = fn.call({"from": from_addr})
        print(f"[sim] {label} OK -> {out}")
        return out
    except Exception as e:
        print(f"[sim] {label} REVERT: {e}")
        raise


def main():
    # --- wallet (never print key) ---
    with open(WALLET_FILE) as f:
        wdata = json.load(f)
    acct = Account.from_key(wdata["private_key"])
    assert acct.address == Web3.to_checksum_address(wdata["address"]), "address mismatch in wallet file"
    wallet = acct.address
    print(f"[wallet] {wallet}")

    w3 = connect()
    eth_before = w3.eth.get_balance(wallet)
    RESULT["eth_balance_before_wei"] = eth_before
    print(f"[wallet] ETH before: {w3.from_wei(eth_before, 'ether')}")

    registrar = w3.eth.contract(address=ETH_REGISTRAR, abi=load_abi("ETHRegistrar"))
    registry = w3.eth.contract(address=ETH_REGISTRY, abi=load_abi("ETHRegistry"))
    usdc = w3.eth.contract(address=MOCK_USDC, abi=load_abi("MockUSDC"))
    factory = w3.eth.contract(address=VERIFIABLE_FACTORY, abi=load_abi("VerifiableFactory"))
    resolver_abi = load_abi("PermissionedResolverImpl")
    universal = w3.eth.contract(address=UNIVERSAL_RESOLVER_V2, abi=load_abi("UniversalResolverV2"))

    min_age = registrar.functions.MIN_COMMITMENT_AGE().call()
    max_age = registrar.functions.MAX_COMMITMENT_AGE().call()
    min_dur = registrar.functions.MIN_REGISTER_DURATION().call()
    print(f"[registrar] MIN_COMMITMENT_AGE={min_age} MAX={max_age} MIN_REGISTER_DURATION={min_dur}")
    assert DURATION_1Y >= min_dur

    # --- pick label ---
    label = None
    for cand in LABELS:
        avail = registrar.functions.isAvailable(cand).call()
        print(f"[avail] {cand}: {avail}")
        if avail:
            label = cand
            break
    if label is None:
        raise RuntimeError("No candidate label available")
    full_name = f"{label}.eth"
    RESULT["label"] = label
    RESULT["full_name"] = full_name
    print(f"[pick] {full_name}")

    # Idempotency: already registered to us?
    try:
        cur_resolver = registry.functions.getResolver(label).call()
        if cur_resolver != ZERO_ADDR:
            print(f"[warn] {full_name} already has resolver {cur_resolver}; checking owner")
            lid = int.from_bytes(Web3.keccak(label.encode()), "big")
            owner = registry.functions.getOwner(lid).call()
            print(f"[warn] owner={owner}")
            if owner == wallet:
                raise RuntimeError(f"{full_name} already registered to wallet; refusing to re-register (manual review needed)")
    except RuntimeError:
        raise
    except Exception as e:
        print(f"[info] registry pre-check: {e}")

    base, premium = registrar.functions.getRegisterPrice(label, DURATION_1Y, MOCK_USDC).call()
    total = base + premium
    RESULT["price"] = {"base": base, "premium": premium, "total": total, "duration": DURATION_1Y}
    print(f"[price] base={base} premium={premium} total={total} ({total / 1e6} MockUSDC)")

    # --- 1. mint MockUSDC ---
    bal0 = usdc.functions.balanceOf(wallet).call()
    print(f"[usdc] balance before mint: {bal0}")
    if bal0 < total:
        simulate(w3, usdc.functions.mint(wallet, MINT_AMOUNT), wallet, "mint")
        send(w3, acct, usdc.functions.mint(wallet, MINT_AMOUNT), "mint")
    bal1 = usdc.functions.balanceOf(wallet).call()
    RESULT["usdc_balance_after_mint"] = bal1
    print(f"[usdc] balance after mint: {bal1} ({bal1 / 1e6} USDC)")
    assert bal1 >= total, "insufficient MockUSDC after mint"

    # --- 2. deploy resolver proxy ---
    salt = int.from_bytes(Web3.keccak(f"{full_name}:resolver:1".encode()), "big")
    predicted = factory.functions.predictProxyAddress(wallet, salt).call()
    print(f"[resolver] predicted proxy: {predicted}")
    code = w3.eth.get_code(predicted)
    if len(code) > 0:
        impl = factory.functions.verifyContract(predicted).call()
        print(f"[resolver] proxy already exists, impl={impl}")
        assert impl == PERMISSIONED_RESOLVER_IMPL
        proxy_addr = predicted
        RESULT["txs"]["deployProxy"] = "(already deployed, reused)"
    else:
        proxy_tmp = w3.eth.contract(address=PERMISSIONED_RESOLVER_IMPL, abi=resolver_abi)
        init_data = proxy_tmp.encode_abi("initialize", args=[[(wallet, FULL_ROLE_BITMAP)], []])
        simulate(w3, factory.functions.deployProxy(PERMISSIONED_RESOLVER_IMPL, salt, init_data), wallet, "deployProxy")
        receipt = send(w3, acct, factory.functions.deployProxy(PERMISSIONED_RESOLVER_IMPL, salt, init_data), "deployProxy")
        # extract ProxyDeployed
        evs = factory.events.ProxyDeployed().process_receipt(receipt) if hasattr(factory.events, "ProxyDeployed") else []
        if evs:
            proxy_addr = evs[0]["args"]["proxyAddress"]
        else:
            proxy_addr = predicted
        print(f"[resolver] deployed proxy: {proxy_addr}")
    RESULT["resolver_proxy"] = proxy_addr
    assert w3.eth.get_code(proxy_addr) != b"", "proxy has no code"
    impl_check = factory.functions.verifyContract(proxy_addr).call()
    print(f"[resolver] verifyContract -> {impl_check}")
    assert impl_check == PERMISSIONED_RESOLVER_IMPL
    proxy = w3.eth.contract(address=proxy_addr, abi=resolver_abi)
    has_text_role = proxy.functions.hasRootRoles(1 << 4, wallet).call()
    print(f"[resolver] wallet has ROLE_SET_TEXT (root): {has_text_role}")
    assert has_text_role, "wallet lacks ROLE_SET_TEXT on proxy"

    # --- 3. approve ---
    allowance = usdc.functions.allowance(wallet, ETH_REGISTRAR).call()
    print(f"[usdc] allowance before: {allowance}")
    if allowance < total:
        simulate(w3, usdc.functions.approve(ETH_REGISTRAR, total), wallet, "approve")
        send(w3, acct, usdc.functions.approve(ETH_REGISTRAR, total), "approve")
    print(f"[usdc] allowance after: {usdc.functions.allowance(wallet, ETH_REGISTRAR).call()}")

    # --- 4. commit ---
    secret = os.urandom(32)
    RESULT["secret_note"] = "random 32 bytes, not stored (commitment consumed at register)"
    commitment = registrar.functions.makeCommitment(
        label, wallet, secret, ZERO_ADDR, proxy_addr, DURATION_1Y, ZERO32
    ).call()
    # cross-check local computation: keccak256(abi.encode(label, owner, secret, subregistry, resolver, duration, referrer))
    local = Web3.keccak(
        abi_encode(
            ["string", "address", "bytes32", "address", "address", "uint64", "bytes32"],
            [label, wallet, secret, ZERO_ADDR, proxy_addr, DURATION_1Y, ZERO32],
        )
    )
    assert commitment == local, f"commitment mismatch: onchain={commitment.hex()} local={local.hex()}"
    print(f"[commit] commitment={commitment.hex()} (local cross-check OK)")
    existing = registrar.functions.commitmentAt(commitment).call()
    if existing == 0:
        simulate(w3, registrar.functions.commit(commitment), wallet, "commit")
        send(w3, acct, registrar.functions.commit(commitment), "commit")
    else:
        print(f"[commit] already committed at {existing}, reusing")
    commit_time = registrar.functions.commitmentAt(commitment).call()
    print(f"[commit] commitmentAt={commit_time}")
    assert commit_time > 0

    # --- wait for MIN_COMMITMENT_AGE ---
    while True:
        now = w3.eth.get_block("latest")["timestamp"]
        wait = commit_time + min_age + 5 - now
        print(f"[wait] block_ts={now} commit_time={commit_time} min_age={min_age} wait={wait}s")
        if wait <= 0:
            break
        assert now < commit_time + max_age, "commitment expired while waiting"
        time.sleep(min(wait, 15))

    # re-quote price right before register (oracle may drift); top up approval if needed
    base2, premium2 = registrar.functions.getRegisterPrice(label, DURATION_1Y, MOCK_USDC).call()
    total2 = base2 + premium2
    print(f"[price] re-quote base={base2} premium={premium2} total={total2}")
    RESULT["price_at_register"] = {"base": base2, "premium": premium2, "total": total2}
    if usdc.functions.allowance(wallet, ETH_REGISTRAR).call() < total2:
        send(w3, acct, usdc.functions.approve(ETH_REGISTRAR, total2), "approve_topup")
    assert usdc.functions.balanceOf(wallet).call() >= total2

    # --- 5. register (simulate first) ---
    reg_fn = registrar.functions.register(
        label, wallet, secret, ZERO_ADDR, proxy_addr, DURATION_1Y, MOCK_USDC, ZERO32
    )
    token_id_sim = simulate(w3, reg_fn, wallet, "register")
    print(f"[register] simulated tokenId={token_id_sim}")
    receipt = send(w3, acct, reg_fn, "register")
    evs = registrar.events.NameRegistered().process_receipt(receipt)
    assert evs, "NameRegistered event missing"
    a = evs[0]["args"]
    RESULT["token_id"] = a["tokenId"]
    print(f"[register] tokenId={a['tokenId']} label={a['label']} owner={a['owner']} resolver={a['resolver']} subregistry={a['subregistry']} duration={a['duration']} base={a['base']} premium={a['premium']}")
    assert a["label"] == label and a["owner"] == wallet and a["resolver"] == proxy_addr

    # --- 6. records: addr + texts ---
    dns = dns_encode(full_name)
    node = namehash(full_name)
    print(f"[records] dns={dns.hex()} node={node.hex()}")
    simulate(w3, proxy.functions.setAddress(dns, 60, bytes.fromhex(wallet[2:])), wallet, "setAddress")
    send(w3, acct, proxy.functions.setAddress(dns, 60, bytes.fromhex(wallet[2:])), "setAddress")
    for i, (key, value) in enumerate(TEXT_RECORDS, 1):
        lbl = f"setText_{i}_{key}"
        simulate(w3, proxy.functions.setText(dns, key, value), wallet, lbl)
        send(w3, acct, proxy.functions.setText(dns, key, value), lbl)

    # --- 7. verify resolution ---
    print("\n== Resolution verification ==")
    reg_resolver = registry.functions.getResolver(label).call()
    lid = int.from_bytes(Web3.keccak(label.encode()), "big")
    owner = registry.functions.getOwner(lid).call()
    expiry = registry.functions.getExpiry(lid).call()
    print(f"[registry] resolver={reg_resolver} owner={owner} expiry={expiry}")
    RESULT["registry"] = {"resolver": reg_resolver, "owner": owner, "expiry": expiry}

    found_resolver, found_node, offset = universal.functions.findResolver(dns).call()
    found_owner = universal.functions.findOwner(dns).call()
    print(f"[universal] findResolver={found_resolver} node={found_node.hex()} offset={offset} findOwner={found_owner}")
    RESULT["universal_find"] = {"resolver": found_resolver, "node": found_node.hex(), "offset": offset, "owner": found_owner}

    text_sel = Web3.keccak(text="text(bytes32,string)")[:4]
    addr_sel = Web3.keccak(text="addr(bytes32)")[:4]
    # addr
    inner = addr_sel + abi_encode(["bytes32"], [node])
    res, res_addr = universal.functions.resolve(dns, inner).call()
    got_addr = "0x" + res[-20:].hex() if len(res) >= 20 else res.hex()
    print(f"[universal] addr() via {res_addr} -> {got_addr}")
    RESULT["resolution"]["addr"] = {"resolver": res_addr, "value": got_addr, "raw": res.hex()}
    # texts
    for key, expected in TEXT_RECORDS:
        inner = text_sel + abi_encode(["bytes32", "string"], [node, key])
        res, res_addr = universal.functions.resolve(dns, inner).call()
        # result is abi.encode(string)
        from eth_abi import decode as abi_decode

        (got,) = abi_decode(["string"], res)
        ok = got == expected
        print(f"[universal] text({key!r}) via {res_addr} -> {got!r} match={ok}")
        RESULT["resolution"][key] = {"resolver": res_addr, "value": got, "match": ok}
        assert ok, f"text record mismatch for {key}"
        # cross-check direct proxy resolve()
        direct = proxy.functions.resolve(dns, inner).call()
        (got2,) = abi_decode(["string"], direct)
        print(f"[proxy-direct] text({key!r}) -> {got2!r} match={got2 == expected}")
        assert got2 == expected

    eth_after = w3.eth.get_balance(wallet)
    usdc_after = usdc.functions.balanceOf(wallet).call()
    total_gas_wei = sum(v["costWei"] for v in RESULT["gas"].values())
    RESULT["eth_balance_after_wei"] = eth_after
    RESULT["usdc_balance_after"] = usdc_after
    RESULT["total_gas_wei"] = total_gas_wei
    RESULT["total_gas_eth"] = str(w3.from_wei(total_gas_wei, "ether"))
    print(f"\n[done] ETH before={w3.from_wei(eth_before, 'ether')} after={w3.from_wei(eth_after, 'ether')} gas_total={w3.from_wei(total_gas_wei, 'ether')} ETH")
    print(f"[done] MockUSDC after={usdc_after} ({usdc_after / 1e6} USDC)")

    with open(RESULT_JSON, "w") as f:
        json.dump(RESULT, f, indent=2, default=str)
    print(f"[done] wrote {RESULT_JSON}")
    print("SUCCESS")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback

        traceback.print_exc()
        RESULT["errors"].append(str(e))
        with open(RESULT_JSON, "w") as f:
            json.dump(RESULT, f, indent=2, default=str)
        print(f"FAILED: {e}")
        sys.exit(1)
