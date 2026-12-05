# Uniswap Trading API feedback — The Public Ledger (ETHGlobal Agentic Markets)

## What we built

An agent that publishes a calibrated probability with an 80% interval every cycle and acts only when the whole interval clears a pre-registered threshold. When it acts, it executes a real swap on Sepolia through the Uniswap Trading API and publishes the transaction hash as proof. The agent's track record (including its refusals) is published as ENS text records under `publicledger.eth` on Sepolia.

## How we used the Trading API

- Quote on Sepolia (chainId 11155111) for native ETH to USDC, then executed the returned swap transaction with a dedicated testnet wallet.
- Quote (2026-12-05): HTTP 200, CLASSIC routing, requestId `b52f215032e9f651f73a1ecdafdcd264`. 0.001 ETH quoted to 46.862489 USDC (minimumAmount 46.628176).
- Execution: tx `0xc9a2dcbbeec7452ee6967370e11ac0be36e11c199706b29effa7e9b6af389e10`, block 12274121, receipt status success, gasUsed 363,071. Executed amountOut was 46,862,489 — exactly the quoted amount.

## What worked well

- Sepolia support through the same API surface as mainnet (chainId switch) meant one integration path for testnet proof and a future mainnet version.
- Quote accuracy: executed output matched the quote to the unit on our run, which made the quoted-vs-executed proof panel trivial to present honestly.
- The native-coin zero-address convention is documented, and the quote response echoed token symbol and decimals, which let us cross-check the Sepolia USDC address (Circle's published list) against the API's own view before signing.

## Friction we hit

- Testnet liquidity is thin: our Sepolia quote routed through a single Uniswap v4 pool (fee tier 0.002%). The swap worked, but testnet pool depth is not representative of mainnet execution, and there was no obvious way in the response to judge how deep the route was.
- Finding canonical testnet token addresses still means leaving the Uniswap docs: we pinned Sepolia USDC from Circle's contract list and corroborated it from multiple sources. A Uniswap-maintained testnet token list (or token metadata in the quote response beyond symbol/decimals, such as the token address source) would shorten this step.
- The full swap response is large. Our first client truncated it and cut the swap transaction data; we had to call the API helper directly. Not an API fault, but worth knowing for anyone building a thin client: budget for the full payload.

## What we would use next

- Approval/permit flow for ERC-20-in swaps (our proof swap was native-ETH-in, so approval was not exercised).
- More cycles: the agent abstains most of the time by design, so swap volume stays low; the API's role is proof of execution when evidence clears the bar, not throughput.
