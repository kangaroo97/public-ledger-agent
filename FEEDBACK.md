# Uniswap Trading API feedback — The Public Ledger (ETHGlobal Agentic Markets)

## What we built

An agent that publishes a calibrated probability with an 80% interval every cycle and acts only when the whole interval clears a pre-registered threshold. When evidence clears the bar, the agent can execute a real swap on Sepolia through the Uniswap Trading API and publish the transaction hash as proof (our submission includes one manual proof run). The agent's track record (including its refusals) is published as ENS text records under `publicledger.eth` on Sepolia.

## How we used the Trading API

- Quote on Sepolia (chainId 11155111) for native ETH to USDC, then executed the returned swap transaction with a dedicated testnet wallet.
- Quote (2026-12-05): HTTP 200, CLASSIC routing, requestId `b52f215032e9f651f73a1ecdafdcd264`. 0.001 ETH quoted to 46.862489 USDC (minimumAmount 46.628176).
- Execution: tx `0xc9a2dcbbeec7452ee6967370e11ac0be36e11c199706b29effa7e9b6af389e10`, block 12274121, receipt status success, gasUsed 363,071. Executed amountOut was 46,862,489 — exactly the quoted amount.

## Environment

- API: Uniswap Trading API v1 — `POST https://trade-api.gateway.uniswap.org/v1/quote`, used 2026-12-05.
- Gas: `quote.gasUseEstimate` 360,734 vs actual `gasUsed` 363,071 (estimate 0.64% below actual); `swapTransaction.gasLimit` was 468,954.
- Rate limits: none encountered (two quote calls on 2026-12-05).
- Errors: none from the API (HTTP 200 on both calls). One client-side issue — our CLI wrapper truncated the first response (see Friction) — handled by calling the API helper directly.

## What worked well

- Sepolia support through the same API surface as mainnet (chainId switch) meant one integration path for testnet proof and a future mainnet version.
- Quote accuracy: executed output matched the quote to the unit on our run, which made the quoted-vs-executed proof panel trivial to present honestly. Caveat: quote equaled execution on this run, but the trade was small (0.001 ETH) routed through thin testnet v4 pools, so this may not represent mainnet accuracy.
- The native-coin zero-address convention is documented, and the quote response echoed token symbol and decimals, which let us cross-check the Sepolia USDC address (Circle's published list) against the API's own view before signing.

## Friction we hit

1. **Route depth is hard to judge from the response.**
   - Observation: `POST /v1/quote` (EXACT_INPUT, 0.001 ETH → USDC, chainId 11155111) returned CLASSIC routing split 25%/75% across three v4 pools (per `quote.routeString`: WETH→MUSD at 0.05%, MUSD→USDC at 0%, WETH→USDC at 0.3%). The response includes `quote.priceImpact` (0.3 on our run; the OpenAPI schema documents it as a percent, 0–100, though the response itself carries no unit label) and a raw `liquidity` integer per hop in `quote.route` with no decimals or normalization. The 0.3 value coincides with the 0.3% fee tier of the pool carrying 75% of the route, and the response does not decompose fee from depth impact.
   - Impact: from the response alone we could not judge how much more size the route could absorb before the price moved materially — the key question on thin testnet pools. We had to inspect `quote.routeString` and `quote.routeGraph` manually.
   - Suggested fix: add a normalized per-pool depth field (e.g., `poolLiquidity` in token units with decimals, or `liquidityUSD`), ideally with estimated slippage at larger input sizes, and state whether `priceImpact` includes pool fees (on our run it coincided with the dominant pool's fee tier).

2. **Canonical testnet token addresses require leaving the Uniswap docs.**
   - Observation: before signing, we pinned Sepolia USDC (`0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238`) from sources outside the Uniswap docs: Circle's published contract list, cross-checked against the quote response's own token metadata (`symbol`/`decimals` on each hop's token objects in `quote.route`). The token objects carry `address`/`chainId`/`symbol`/`decimals`, but nothing indicating the address is the canonical one.
   - Impact: an extra manual verification step before signing, with the risk of pinning a look-alike testnet token if a source is wrong.
   - Suggested fix: publish an official Uniswap token list for testnets (Sepolia), or add a canonical-address indicator/source field to the token objects in the quote response.

3. **The quote response is large for thin clients.**
   - Observation: the full `POST /v1/quote` response body was 10,496 bytes as minified JSON (our saved copy is 13,039 bytes including a small wrapper); `swapTransaction.data` alone is 5,558 characters, 53% of the minified payload. Our first client (a CLI wrapper) capped output at 8,000 characters; the cut landed inside `quote.route` (mid-field at `route[0][1].amountOut`), so the document no longer parsed as JSON and `quote.routeString`, `quote.routeGraph`, `quote.gasEstimates`, and `quote.aggregatedOutputs` were lost.
   - Impact: any client with an output cap silently loses route and gas detail and receives unparseable JSON; the `swapTransaction` block cannot be consumed programmatically from truncated output. We had to bypass the CLI and call the API helper directly to obtain the full response.
   - Suggested fix: document typical response sizes per endpoint (noting that `swapTransaction.data` dominates), and/or offer a compact response option (e.g., omit `routeGraph`/`gasEstimates`) for thin clients.

## What we would use next

Feature requests, in the order we would adopt them:

- A Permit2/approval flow example for ERC-20-in swaps on Sepolia. Our proof swap was native-ETH-in (`isTokenApprovalApplicable: false`, `permitData`/`permitTransaction` null in the response), so the approval path is unexercised; a worked testnet example would de-risk our first ERC-20-in cycle.
- A normalized per-pool depth field (`poolLiquidity` with decimals, or `liquidityUSD`) in the quote response, and a statement of whether `priceImpact` includes pool fees (see Friction 1).
- An official Uniswap token list for testnets (Sepolia) (see Friction 2).
- A compact quote-response option, or documented typical response sizes per endpoint (see Friction 3).
- UniswapX routing on testnet: our quote returned CLASSIC routing; UniswapX was not exercised on Sepolia in our run.

Context: the agent abstains in most cycles by design (ACT in 9 of 395 walk-forward cycles), and swap execution is a separate, deliberate step rather than an automatic consequence of an ACT verdict — the single executed swap was a manual proof run. The API's role is proof of execution, not throughput.
