CHAINS = {
    "Solana": {
        "short": "SOL",
        "badge": "🟣 SOL",
        "dexscreener_id": "solana",
        "gecko_network": "solana",
        "gmgn_chain": "sol",
        "nansen_chain": "solana",
        "native_wrapped": "So11111111111111111111111111111111111111112",
        "explorer_token": "https://solscan.io/token/{ca}",
    },
    "Binance (BSC)": {
        "short": "BSC",
        "badge": "🟡 BSC",
        "dexscreener_id": "bsc",
        "gecko_network": "bsc",
        "gmgn_chain": "bsc",
        "nansen_chain": "bnb",
        "native_wrapped": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
        "explorer_token": "https://bscscan.com/token/{ca}",
    },
    "Robinhood Chain": {
        "short": "HOOD",
        "badge": "🟢 ROBINHOOD",
        "dexscreener_id": "robinhood",
        "gecko_network": "robinhood",
        "gmgn_chain": "robinhood",
        "nansen_chain": "robinhood",
        "native_wrapped": "",
        "explorer_token": "https://robinhoodchain.blockscout.com/token/{ca}",
    },
}

DEXSCREENER_TO_CHAIN_NAME = {v["dexscreener_id"]: k for k, v in CHAINS.items()}

# Verified historic 100x-1000x & $100M-$1B+ runners so 2022-2026 Backtests actually scan the real legends!
HISTORIC_RUNNERS = {
    "Solana": [
        "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK (2022-2026, $4B+ peak)
        "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",  # WIF ($4.8B peak)
        "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",  # POPCAT ($2B peak)
        "9BB6NFEcjBCtnNLFko2FqVQBq8HHM13kCyYcdQbgpump",  # FARTCOIN ($2.5B+ peak)
        "2qEHjDLDLbuBgRYvsxhc5D6uDWAivNFZGan56P1tpump",  # PNUT ($2.4B peak)
        "63LfDmNb3MQ8mw9MtZ2To9bEA2M71kZUUGq5tiJxcqj9",  # GIGA ($800M+ peak)
        "ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY",  # MOODENG ($600M+ peak)
        "CzLSujWBLFsSjncfkh59rUFqvafWcY5tzedWJSuypump",  # GOAT ($1.3B peak)
        "2zMMhcVQEXDtdEjfvsFS7S7D5oUodfJHE8vd1gnBouau",  # PENGU ($3B+ peak)
        "J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr",  # SPX (Solana bridge, $1B+)
        "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk",  # USELESS ($230M+ runner)
    ],
    "Binance (BSC)": [
        "0x0e09fabb73bd3ade0a17ecc321fd13a19e81ce82",  # CAKE (2022-2026)
        "0xfb5b838b6cfeedc2873ab27866079ac55363d37e",  # FLOKI (2022-2026, $3B+ peak)
        "0xc748673057861a797275cd8a068abb95a902e8de",  # BABYDOGE (2022-2026)
        "0x0df0587216a4a1bb7d5082fdc491d93d2dd4b413",  # CHEEMS ($300M+ BSC runner)
    ],
    "Robinhood Chain": [],
}
